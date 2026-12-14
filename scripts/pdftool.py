#!/usr/bin/env python3
"""Token-friendly PDF reader. Stdlib only; uses pdftotext (poppler) and,
if installed, PyMuPDF (fitz) or pypdf for outline/rendering.

Subcommands:
  probe  <pdf>                       page count, chars/page, low-text pages, outline
  text   <pdf> [-p 3-7,10] [--raw]   cleaned text of pages (page markers, no headers/footers)
  find   <pdf> <regex> [-C 1]        which pages match, with short context
  chunk  <pdf> <outdir> [-n 15]      write cleaned text in N-page chunk files (for sub-agents)
  render <pdf> <page> <out.png> [--clip x0,y0,x1,y1] [--zoom 1.5]   (PyMuPDF only)
"""
import argparse, os, re, shutil, subprocess, sys
from collections import Counter

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

GIT_PDFTOTEXT = [r"C:\Program Files\Git\mingw64\bin\pdftotext.exe",
                 r"C:\Program Files (x86)\Git\mingw64\bin\pdftotext.exe"]


def find_pdftotext():
    p = shutil.which("pdftotext")
    if p:
        return p
    for c in GIT_PDFTOTEXT:
        if os.path.exists(c):
            return c
    return None


def try_import(name):
    try:
        return __import__(name)
    except Exception:
        return None


def est_tokens(s):
    # rough: ~4 chars/token English, ~3 Turkish/code; use 3.5
    return int(len(s) / 3.5)


def extract_pages(pdf, layout=False):
    """Return list of page texts (index 0 = page 1)."""
    exe = find_pdftotext()
    if exe:
        cmd = [exe, "-enc", "UTF-8"] + (["-layout"] if layout else []) + [pdf, "-"]
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode != 0 and not r.stdout:
            sys.exit("pdftotext hata: " + r.stderr.decode("utf-8", "replace")[:500])
        pages = r.stdout.decode("utf-8", "replace").split("\f")
        if pages and not pages[-1].strip():
            pages = pages[:-1]
        return pages
    fitz = try_import("fitz")
    if fitz:
        with fitz.open(pdf) as d:
            return [pg.get_text() for pg in d]
    pypdf = try_import("pypdf")
    if pypdf:
        r = pypdf.PdfReader(pdf)
        return [(pg.extract_text() or "") for pg in r.pages]
    sys.exit("Metin cikarici yok: pdftotext, PyMuPDF veya pypdf gerekli (bkz. SKILL.md Kurulum).")


def norm_line(l):
    return re.sub(r"\d+", "#", l.strip().lower())


def repeated_lines(pages):
    """Header/footer lines: digit-normalized lines in first/last 3 lines of >=40% of pages."""
    if len(pages) < 4:
        return frozenset()
    c = Counter()
    for p in pages:
        ls = [l for l in p.splitlines() if l.strip()]
        for l in set(norm_line(x) for x in ls[:3] + ls[-3:]):
            c[l] += 1
    th = max(3, int(len(pages) * 0.4))
    return frozenset(k for k, v in c.items() if v >= th and len(k) < 120)


def clean(text, drop=frozenset()):
    lines = []
    for l in text.splitlines():
        l = l.rstrip()
        if drop and norm_line(l) in drop:
            continue
        lines.append(l)
    t = "\n".join(lines)
    t = re.sub(r"(\w)-\n(\w)", r"\1\2", t)      # de-hyphenate line breaks
    t = re.sub(r"[ \t]{2,}", " ", t)              # collapse runs of spaces
    t = re.sub(r"\n{3,}", "\n\n", t)              # collapse blank lines
    t = re.sub(r"(\s?\.){4,}", " … ", t)         # TOC dot leaders
    return t.strip()


def parse_range(spec, n):
    if not spec:
        return list(range(1, n + 1))
    res = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            a = int(a) if a else 1
            b = int(b) if b else n
            res.extend(range(a, min(b, n) + 1))
        elif part:
            res.append(int(part))
    return [p for p in res if 1 <= p <= n]


def outline(pdf):
    fitz = try_import("fitz")
    if fitz:
        with fitz.open(pdf) as d:
            return [(lvl, title, page) for lvl, title, page in d.get_toc()], "PyMuPDF"
    pypdf = try_import("pypdf")
    if pypdf:
        r = pypdf.PdfReader(pdf)
        res = []

        def walk(items, lvl):
            for it in items:
                if isinstance(it, list):
                    walk(it, lvl + 1)
                else:
                    try:
                        res.append((lvl, it.title, r.get_destination_page_number(it) + 1))
                    except Exception:
                        pass
        walk(r.outline, 1)
        return res, "pypdf"
    return None, None


HEAD_RE = re.compile(r"^\s*((\d+(\.\d+){0,3})\.?|[A-Z]\.|Chapter \d+|CHAPTER \d+|Bölüm \d+|BÖLÜM \d+)\s+\S.{2,80}$")


DATE_RE = re.compile(r"^\d{1,2}\.?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|oca|şub|nis|haz|tem|ağu|eyl|eki|kas|ara)", re.I)


def heuristic_headings(pages, depth, skip=()):
    """Numbered heading candidates outside TOC pages: list of (page, text)."""
    res, seen = [], set()
    for i, p in enumerate(pages, 1):
        if i in skip:
            continue
        if p.count("…") + len(re.findall(r"\.{4,}", p)) > 5:   # skip TOC-like pages
            continue
        for l in p.splitlines():
            s = l.strip()
            m = HEAD_RE.match(s)
            if not m or len(s.split()) > 12 or s.endswith((".", ",", ";", ":")) or DATE_RE.match(s):
                continue
            num = m.group(2)
            if num and num.count(".") + 1 > depth:
                continue
            if num and float(num.split(".")[0]) > 60:    # likely a measurement, not a heading
                continue
            if s not in seen:
                res.append((i, s)); seen.add(s)
    return res


def toc_pages(pages, limit=8):
    """Pages that look like a printed table of contents (many dot leaders / trailing page numbers)."""
    res = []
    for i, p in enumerate(pages[: max(20, len(pages) // 10)], 1):
        ls = [l for l in p.splitlines() if l.strip()]
        if not ls:
            continue
        hits = sum(1 for l in ls if re.search(r"(\.{3,}|\s\.\s\.|…)\s*\d+\s*$", l) or re.search(r"\s{3,}\d+\s*$", l))
        if hits >= 5 and hits / len(ls) > 0.3:
            res.append(i)
    return res[:limit]


def image_pages(pdf):
    fitz = try_import("fitz")
    if not fitz:
        return None
    res = {}
    with fitz.open(pdf) as d:
        for i, pg in enumerate(d, 1):
            n = len(pg.get_images(full=False))
            dr = len(pg.get_drawings()) if hasattr(pg, "get_drawings") else 0
            if n or dr > 50:
                res[i] = (n, dr)
    return res


def table_like(p):
    ls = [l for l in p.splitlines() if l.strip()]
    if len(ls) < 6:
        return False
    numeric = sum(1 for l in ls if len(re.findall(r"\d+[.,]?\d*", l)) >= 3)
    return numeric / len(ls) > 0.4


def compress(nums):
    nums = sorted(set(nums))
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ",".join(out)


def cmd_probe(a):
    pages = extract_pages(a.pdf)
    n = len(pages)
    chars = [len(p.strip()) for p in pages]
    drop = repeated_lines(pages)
    cleaned_all = "\n".join(clean(p, drop) for p in pages)
    print(f"Dosya: {os.path.basename(a.pdf)}  boyut={os.path.getsize(a.pdf)/1024:.0f} KB  sayfa={n}")
    print(f"Metin: ~{est_tokens(cleaned_all)} token temizlenmis ({sum(chars)} ham karakter)")
    if n:
        print(f"Sayfa basina karakter: min={min(chars)} medyan={sorted(chars)[n//2]} max={max(chars)}")
    low = [i for i, c in enumerate(chars, 1) if c < a.low]
    if n and len(low) >= max(1, int(n * 0.8)):
        print(f"!! TARANMIS PDF olasi: {len(low)}/{n} sayfada <{a.low} karakter -> OCR veya Read(pages) gerekli")
    elif low:
        print(f"Az metinli sayfalar (<{a.low} kar.; sekil/tablo/tarama/bos olabilir): {compress(low)}")
    imgs = image_pages(a.pdf)
    if imgs is not None:
        print(f"Gorsel/cizim iceren sayfalar (PyMuPDF): {compress(sorted(imgs)) or '-'}")
    tables = [i for i, p in enumerate(pages, 1) if table_like(p)]
    if tables:
        print(f"Tablo benzeri sayfalar (sezgisel): {compress(tables)}")
    if drop:
        print(f"Ust/alt bilgi olarak atilacak tekrar eden satir: {len(drop)}")
    tp = toc_pages(pages)
    if tp:
        print(f"Basili icindekiler sayfalari: {compress(tp)}  (gerekirse: text -p {compress(tp)})")
    toc, src = outline(a.pdf)
    if toc:
        shown = [(l, t, p) for l, t, p in toc if l <= a.depth]
        print(f"\nYer imleri ({src}, {len(toc)} girdi, derinlik<={a.depth}):")
        for lvl, t, p in shown[: a.max_toc]:
            print(f"{'  '*(lvl-1)}{t}  ..s.{p}")
        if len(shown) > a.max_toc:
            print(f"... (+{len(shown)-a.max_toc}; --max-toc ile artir)")
    else:
        hs = heuristic_headings(pages, a.depth, set(tp))
        print(f"\nBaslik adaylari (sezgisel, numarali, derinlik<={a.depth}; {len(hs)} aday):")
        for p, s in hs[: a.max_toc]:
            print(f"s.{p}: {s}")
        if len(hs) > a.max_toc:
            print(f"... (+{len(hs)-a.max_toc}; --max-toc / --depth ile ayarla)")
    print(f"\nAraclar: pdftotext={'var' if find_pdftotext() else 'YOK'}  PyMuPDF={'var' if try_import('fitz') else 'yok'}  "
          f"pypdf={'var' if try_import('pypdf') else 'yok'}  tesseract={'var' if shutil.which('tesseract') else 'yok'}")


def cmd_text(a):
    pages = extract_pages(a.pdf, layout=a.layout)
    drop = frozenset() if a.raw else repeated_lines(pages)
    sel = parse_range(a.pages, len(pages))
    buf = []
    for p in sel:
        t = pages[p - 1].rstrip() if (a.raw or a.layout) else clean(pages[p - 1], drop)
        buf.append(f"=== s.{p} ===\n{t}")
    out = "\n\n".join(buf)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"{len(sel)} sayfa -> {a.out}  (~{est_tokens(out)} token)")
    else:
        print(out)
        print(f"\n[~{est_tokens(out)} token, {len(sel)} sayfa]", file=sys.stderr)


def cmd_find(a):
    pages = extract_pages(a.pdf)
    rx = re.compile(a.regex, re.I)
    hits, hp = 0, []
    for i, p in enumerate(pages, 1):
        ls = p.splitlines()
        idx = [k for k, l in enumerate(ls) if rx.search(l)]
        if not idx:
            continue
        hits += len(idx); hp.append(i)
        print(f"--- s.{i} ({len(idx)} eslesme)")
        for k in idx[: a.max_per_page]:
            ctx = " ⏎ ".join(x.strip() for x in ls[max(0, k - a.C): k + a.C + 1] if x.strip())
            print(f"  {ctx[:300]}")
    print(f"[toplam {hits} eslesme, sayfalar: {compress(hp) or '-'}]")


def cmd_chunk(a):
    pages = extract_pages(a.pdf)
    drop = repeated_lines(pages)
    os.makedirs(a.outdir, exist_ok=True)
    n = len(pages)
    for s in range(1, n + 1, a.n):
        e = min(s + a.n - 1, n)
        txt = "\n\n".join(f"=== s.{p} ===\n{clean(pages[p-1], drop)}" for p in range(s, e + 1))
        fn = os.path.join(a.outdir, f"p{s:04d}-{e:04d}.txt")
        with open(fn, "w", encoding="utf-8") as f:
            f.write(txt)
        print(f"{fn}  ~{est_tokens(txt)} token")


def cmd_render(a):
    fitz = try_import("fitz")
    if not fitz:
        sys.exit("render icin PyMuPDF gerekli: python -m pip install --user pymupdf (kullaniciya sormadan kurma)")
    with fitz.open(a.pdf) as d:
        pg = d[a.page - 1]
        clip = None
        if a.clip:  # fractions 0..1 of page: x0,y0,x1,y1
            x0, y0, x1, y1 = map(float, a.clip.split(","))
            r = pg.rect
            clip = fitz.Rect(r.x0 + x0 * r.width, r.y0 + y0 * r.height, r.x0 + x1 * r.width, r.y0 + y1 * r.height)
        pix = pg.get_pixmap(matrix=fitz.Matrix(a.zoom, a.zoom), clip=clip)
        pix.save(a.out)
        print(f"{a.out}  {pix.width}x{pix.height}px  (~{pix.width*pix.height//750} goruntu tokeni)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("probe"); p.add_argument("pdf"); p.add_argument("--low", type=int, default=200)
    p.add_argument("--depth", type=int, default=2); p.add_argument("--max-toc", type=int, default=60)
    p.set_defaults(f=cmd_probe)
    p = sp.add_parser("text"); p.add_argument("pdf"); p.add_argument("-p", "--pages")
    p.add_argument("--raw", action="store_true"); p.add_argument("--layout", action="store_true",
                   help="sutun hizasini koru (tablolar icin)")
    p.add_argument("-o", "--out"); p.set_defaults(f=cmd_text)
    p = sp.add_parser("find"); p.add_argument("pdf"); p.add_argument("regex")
    p.add_argument("-C", type=int, default=1); p.add_argument("--max-per-page", type=int, default=3)
    p.set_defaults(f=cmd_find)
    p = sp.add_parser("chunk"); p.add_argument("pdf"); p.add_argument("outdir"); p.add_argument("-n", type=int, default=15)
    p.set_defaults(f=cmd_chunk)
    p = sp.add_parser("render"); p.add_argument("pdf"); p.add_argument("page", type=int); p.add_argument("out")
    p.add_argument("--clip"); p.add_argument("--zoom", type=float, default=1.5); p.set_defaults(f=cmd_render)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
