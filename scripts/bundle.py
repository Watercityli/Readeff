#!/usr/bin/env python3
"""Read several small files in ONE call, compactly and without losing content.

  bundle.py cat <file> [<file> ...]                 given files
  bundle.py dir <dir> [-g '*.ts,*.svelte']          every text file under dir (.gitignore respected)
Options:
  -n / --numbers        prefix original line numbers (when you will cite or edit lines)
  --max-tokens N        total budget (default 12000); files that do not fit are LISTED, never cut silently
  --max-file-kb N       bigger files are listed with a hint to map them first (default 64)
  --strip-license       replace a leading license/copyright comment block by a one-line marker (opt-in)
  --minify-json         re-serialize .json compactly (opt-in; values unchanged, layout lost)
Default compaction is lossless: only trailing whitespace and runs of blank lines (-> one blank line) go.
Markdown keeps trailing double spaces (hard line breaks); .diff/.patch files are never touched.
"""
import argparse, fnmatch, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _common import est_tokens, detect_encoding, is_binary_bytes, record, run as _run  # noqa: E402

LICENSE_RX = re.compile(r"licen[cs]e|copyright|spdx-license|all rights reserved|\(c\)\s*\d{4}", re.I)
RAW_EXT = {".diff", ".patch"}
BLOCKS = (("/*", "*/"), ("<!--", "-->"), ('"""', '"""'), ("'''", "'''"))


def read(path):
    with open(path, "rb") as f:
        b = f.read()
    if is_binary_bytes(b[:8192]):
        return None
    return b.decode(detect_encoding(path), "replace").lstrip("﻿")


def license_block(lines):
    """(start, end) 0-based inclusive of a leading comment block that mentions a license, else None."""
    i = 1 if lines and lines[0].startswith("#!") else 0
    if i >= len(lines):
        return None
    s0 = lines[i].lstrip()
    for op, cl in BLOCKS:
        if s0.startswith(op):
            if cl in s0[len(op):]:
                end = i
            else:
                end = i + 1
                while end < len(lines) and cl not in lines[end]:
                    end += 1
                end = min(end, len(lines) - 1)
            break
    else:
        end = i
        while end < len(lines) and (lines[end].lstrip().startswith(("//", "#", "--", ";", "%")) or not lines[end].strip()):
            if lines[end].lstrip().startswith("#") and re.match(r"\s*#\s*(include|define|if|pragma|import)\b", lines[end]):
                break                                   # C preprocessor / not a comment
            end += 1
        end -= 1
        while end > i and not lines[end].strip():
            end -= 1
    if end - i < 2:
        return None
    return (i, end) if LICENSE_RX.search("\n".join(lines[i:end + 1])) else None


def compact(path, text, numbers, strip_license, minify_json):
    """-> (rendered text, original line count, notes)."""
    ext = os.path.splitext(path)[1].lower()
    lines = text.splitlines()
    n = len(lines)
    if ext in RAW_EXT:
        return "\n".join((f"{i}|{l}" if numbers else l) for i, l in enumerate(lines, 1)), n, ["ham (diff)"]
    if minify_json and ext == ".json" and not numbers:
        try:
            return json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":")), n, ["json kucultuldu"]
        except ValueError:
            pass
    skip = license_block(lines) if strip_license else None
    out, notes, blank = [], [], False
    for i, l in enumerate(lines):
        if skip and skip[0] <= i <= skip[1]:
            if i == skip[0]:
                out.append(f"[lisans/telif yorumu L{skip[0]+1}-{skip[1]+1} atlandi (--strip-license)]")
                notes.append(f"lisans L{skip[0]+1}-{skip[1]+1} atlandi")
            continue
        r = l.rstrip()
        if ext in (".md", ".markdown") and r and l.endswith("  "):
            r += "  "                                   # markdown hard line break
        if not r:
            if blank:
                continue                                # run of blank lines -> one
            blank = True
        else:
            blank = False
        out.append(f"{i + 1}|{r}" if numbers else r)
    while out and not out[-1].split("|", 1)[-1].strip():
        out.pop()
    return "\n".join(out), n, notes


def files_of(a):
    if a.mode == "cat":
        return [(p, p) for p in a.paths]
    from codemap import list_files, SKIP_FILES
    root = a.paths[0]
    files, _ = list_files(root)
    res = []
    for f in files:
        rel = os.path.relpath(f, root).replace("\\", "/")
        if a.glob and not any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(os.path.basename(rel), g) for g in a.glob.split(",")):
            continue
        if SKIP_FILES.search(rel):
            continue
        res.append((rel, f))
    return res


def main_args(a):
    budget = a.max_tokens or 10 ** 12
    used, shown, listed, out = 0, 0, [], []
    for rel, f in files_of(a):
        if not os.path.isfile(f):
            listed.append(f"{rel} (bulunamadi)")
            continue
        size = os.path.getsize(f)
        if size > a.max_file_kb * 1024:
            listed.append(f"{rel} ({size // 1024} KB > --max-file-kb; once: readeff.py {rel})")
            continue
        text = read(f)
        if text is None:
            listed.append(f"{rel} (ikili; readeff.py ile bak)")
            continue
        body, n, notes = compact(rel, text, a.numbers, a.strip_license, a.minify_json)
        block = f"===== {rel} ({n} satir{'; ' + ', '.join(notes) if notes else ''})\n{body}\n"
        t = est_tokens(block)
        if used + t > budget:
            listed.append(f"{rel} (~{t} tok; butce doldu, --max-tokens artir ya da ayri cagir)")
            continue
        out.append(block)
        used += t
        shown += 1
        if not any("atlandi" in x or "kucult" in x for x in notes):
            record(f, "satir", [(1, max(n, 1))], max(n, 1))
    sys.stdout.write("\n".join(out))
    if listed:
        print(f"\n[GOSTERILMEYEN {len(listed)} dosya (icerikleri bu ciktida YOK):]")
        print("\n".join("  " + x for x in listed))
    print(f"\n[{shown} dosya, ~{used} token" + ("" if a.numbers else "; satir numarasi yok, -n ile eklenir") + "]")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["cat", "dir"])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("-g", "--glob")
    ap.add_argument("-n", "--numbers", action="store_true")
    ap.add_argument("--max-tokens", type=int, default=12000)
    ap.add_argument("--max-file-kb", type=int, default=64)
    ap.add_argument("--strip-license", action="store_true")
    ap.add_argument("--minify-json", action="store_true")
    a = ap.parse_args(argv)
    if a.mode == "dir" and not os.path.isdir(a.paths[0]):
        sys.exit(f"Klasor degil: {a.paths[0]}")
    _run(main_args, a, a.paths[0])


if __name__ == "__main__":
    main()
