#!/usr/bin/env python3
"""Inspect archives (zip/jar/docx/xlsx/whl/tar/tar.gz) without extracting. Stdlib only.

  ls      <arc> [--depth 2] [--files] [-g glob]  summary: counts, sizes, ext stats, dir tree, warnings
  cat     <arc> <member> [-r 1:200]              print one member (text) with line numbers
  grep    <arc> <regex> [-g '*.py'] [-m 5]       search text members, without extracting
  extract <arc> <outdir> [-g pattern ...]        safe extract (blocks ../ and absolute paths) into a NEW dir
"""
import argparse, fnmatch, os, re, sys, tarfile, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import run as _run  # noqa: E402
from collections import Counter, defaultdict

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ARCH_EXT = (".zip", ".jar", ".war", ".whl", ".apk", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".nupkg")
MAX_READ = 5 * 1024 * 1024
MAX_EXTRACT = 512 * 1024 * 1024


class Arc:
    def __init__(self, path):
        self.path = path
        if zipfile.is_zipfile(path):
            self.z, self.kind = zipfile.ZipFile(path), "zip"
        elif tarfile.is_tarfile(path):
            self.z, self.kind = tarfile.open(path), "tar"
        else:
            sys.exit("Desteklenmeyen arsiv (zip/tar degil). 7z/rar icin 7-Zip gerekir: 7z l <dosya>")

    def entries(self):
        """yield (name, size, compressed_size, is_dir, encrypted)"""
        if self.kind == "zip":
            for i in self.z.infolist():
                yield i.filename, i.file_size, i.compress_size, i.is_dir(), bool(i.flag_bits & 1)
        else:
            for m in self.z.getmembers():
                if m.isdir() or m.isfile():
                    yield m.name + ("/" if m.isdir() else ""), m.size, m.size, m.isdir(), False

    def read(self, name, limit=MAX_READ):
        if self.kind == "zip":
            with self.z.open(name) as f:
                return f.read(limit)
        f = self.z.extractfile(name)
        return f.read(limit) if f else b""


def is_binary(b):
    return b"\0" in b[:4096] and not (b[:2] in (b"\xff\xfe", b"\xfe\xff"))


def decode(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("cp1254", "replace")


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{u}"
        n /= 1024
    return f"{n:.1f}TB"


def unsafe(name):
    n = name.replace("\\", "/")
    return n.startswith("/") or bool(re.match(r"^[A-Za-z]:", n)) or ".." in n.split("/")


def cmd_ls(a):
    ar = Arc(a.arc)
    files = [(n, s, c, enc) for n, s, c, d, enc in ar.entries() if not d]
    tot = sum(s for _, s, _, _ in files)
    comp = sum(c for _, _, c, _ in files)
    print(f"{os.path.basename(a.arc)} [{ar.kind}]  {len(files)} dosya  acik={human(tot)}  sikistirilmis={human(comp)}")
    ext, extsize = Counter(), Counter()
    for n, s, _, _ in files:
        e = os.path.splitext(n)[1].lower() or "(uzantisiz)"
        ext[e] += 1; extsize[e] += s
    print("Uzantilar: " + ", ".join(f"{e}:{c}({human(extsize[e])})" for e, c in ext.most_common(12)))
    warn = []
    if ar.kind == "zip" and comp and tot / comp > 100:
        warn.append(f"sikistirma orani {tot/comp:.0f}x (zip bombasi olabilir; extract etme)")
    bad = [n for n, *_ in files if unsafe(n)]
    if bad:
        warn.append(f"guvensiz yol ({len(bad)}): {bad[:3]}")
    encr = [n for n, _, _, e in files if e]
    if encr:
        warn.append(f"sifreli uye: {len(encr)}")
    nested = [n for n, *_ in files if n.lower().endswith(ARCH_EXT)]
    if nested:
        warn.append(f"ic ice arsiv ({len(nested)}): {nested[:5]}")
    for w in warn:
        print("!! " + w)
    big = sorted(((s, n) for n, s, _, _ in files), reverse=True)[:5]
    print("En buyukler: " + ", ".join(f"{n} ({human(s)})" for s, n in big))
    if a.files or a.glob:
        sel = [(n, s) for n, s, _, _ in files if not a.glob or fnmatch.fnmatch(n, a.glob)]
        for n, s in sel[: a.max]:
            print(f"{human(s):>7}  {n}")
        if len(sel) > a.max:
            print(f"... (+{len(sel)-a.max}; --max ile artir)")
        return
    tree = defaultdict(lambda: [0, 0])
    for n, s, _, _ in files:
        parts = n.strip("/").split("/")
        key = "/".join(parts[: a.depth]) + ("/" if len(parts) > a.depth else "")
        tree[key][0] += 1; tree[key][1] += s
    print(f"\nAgac (derinlik {a.depth}; '/' ile bitenler klasor ozeti):")
    for k in sorted(tree)[: a.max]:
        c, s = tree[k]
        print(f"  {k}" + (f"  [{c} dosya, {human(s)}]" if k.endswith("/") else f"  ({human(s)})"))
    if len(tree) > a.max:
        print(f"  ... (+{len(tree)-a.max}; --depth azalt veya -g ile filtrele)")


def cmd_cat(a):
    ar = Arc(a.arc)
    b = ar.read(a.member)
    if is_binary(b):
        sys.exit(f"{a.member}: ikili dosya. Gorselse extract edip Read ile ac; docx/xlsx ise icindeki XML'i oku.")
    lines = decode(b).splitlines()
    s, e = 1, len(lines)
    if a.r:
        x, y = a.r.split(":")
        s = int(x or 1); e = min(int(y or len(lines)), len(lines))
    w = len(str(e))
    for i in range(s, e + 1):
        print(f"{i:>{w}}\t{lines[i-1]}")
    print(f"[{s}-{e} / {len(lines)} satir]", file=sys.stderr)


def cmd_grep(a):
    ar = Arc(a.arc)
    rx = re.compile(a.regex, 0 if a.case else re.I)
    total = nfiles = 0
    for n, s, _, d, enc in ar.entries():
        if d or enc or (a.glob and not fnmatch.fnmatch(n, a.glob)) or s > MAX_READ:
            continue
        b = ar.read(n)
        if is_binary(b):
            continue
        hits = [(i, l) for i, l in enumerate(decode(b).splitlines(), 1) if rx.search(l)]
        if hits:
            total += len(hits); nfiles += 1
            print(f"--- {n} ({len(hits)})")
            for i, l in hits[: a.m]:
                print(f"  {i}: {l.strip()[:200]}")
    print(f"[toplam {total} eslesme, {nfiles} dosya]")


def cmd_extract(a):
    ar = Arc(a.arc)
    if os.path.exists(a.outdir) and os.listdir(a.outdir):
        sys.exit("Hedef klasor bos degil; guvenlik icin yeni/bos bir klasor ver.")
    os.makedirs(a.outdir, exist_ok=True)
    root = os.path.realpath(a.outdir)
    ok = 0
    for n, s, _, d, enc in ar.entries():
        if d or (a.glob and not any(fnmatch.fnmatch(n, g) for g in a.glob)):
            continue
        dest = os.path.realpath(os.path.join(root, n))
        if unsafe(n) or not dest.startswith(root + os.sep):
            print(f"ATLANDI (guvensiz yol): {n}"); continue
        if s > MAX_EXTRACT:
            print(f"ATLANDI (>{human(MAX_EXTRACT)}): {n}"); continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(ar.read(n, limit=MAX_EXTRACT))
        ok += 1
    print(f"{ok} dosya -> {a.outdir}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("ls"); p.add_argument("arc"); p.add_argument("--depth", type=int, default=2)
    p.add_argument("--max", type=int, default=80); p.add_argument("--files", action="store_true")
    p.add_argument("-g", "--glob"); p.set_defaults(f=cmd_ls)
    p = sp.add_parser("cat"); p.add_argument("arc"); p.add_argument("member"); p.add_argument("-r")
    p.set_defaults(f=cmd_cat)
    p = sp.add_parser("grep"); p.add_argument("arc"); p.add_argument("regex"); p.add_argument("-g", "--glob")
    p.add_argument("-m", type=int, default=5); p.add_argument("--case", action="store_true"); p.set_defaults(f=cmd_grep)
    p = sp.add_parser("extract"); p.add_argument("arc"); p.add_argument("outdir"); p.add_argument("-g", "--glob", nargs="*")
    p.set_defaults(f=cmd_extract)
    a = ap.parse_args()
    _run(a.f, a)


if __name__ == "__main__":
    main()
