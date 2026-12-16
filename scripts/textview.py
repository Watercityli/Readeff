#!/usr/bin/env python3
"""Token-friendly reader for plain text, markdown/rst, logs and other big text files. Stdlib only, streaming.

  probe     <file>                    size, lines, tokens, line stats, heading outline (md/rst), log levels/time span, top templates
  lines     <file> 120 180            line range with numbers (also 120:180, 120-180, 120:, :180, 120 +20)
  head|tail <file> [-n 40]
  grep      <file|dir> REGEX [-A 25] [-B 3] [-C 2] [-m 50] [-g '*.ts'] [-F]
                                      matches with context; on a dir: 'file:line' prefix, respects .gitignore
  templates <file> [--level ERROR] [--top 30] [--rare 10]   collapse repeated log lines (numbers/ids/times masked)
  section   <file> REGEX              markdown/rst section under matching heading
  strings   <file> [--min 6]          printable text runs from a binary file (old .doc/.xls, exe, unknown)
"""
import argparse, os, re, sys
from collections import Counter, deque, OrderedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import emit, human, decode_bytes, add_common_args, record, detect_encoding, run as _run, collapse_runs, merge_ranges  # noqa: E402

LEVEL_RE = re.compile(r"\b(FATAL|CRITICAL|CRIT|ERROR|ERR|SEVERE|WARNING|WARN|NOTICE|INFO|DEBUG|TRACE|VERBOSE)\b|level=(\w+)", re.I)
LEVEL_NORM = {"WARNING": "WARN", "ERR": "ERROR", "CRIT": "CRITICAL", "SEVERE": "ERROR"}
TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}|\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2}|\b\w{3} +\d{1,2} \d{2}:\d{2}:\d{2}|\d{2}[./]\d{2}[./]\d{4} \d{2}:\d{2}:\d{2}")
MASKS = [
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), "<TS>"),
    (re.compile(r"\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2}(?: [+-]\d{4})?"), "<TS>"),
    (re.compile(r"\b\w{3} +\d{1,2} \d{2}:\d{2}:\d{2}\b"), "<TS>"),
    (re.compile(r"\b\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?\b"), "<T>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<UUID>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b"), "<IP>"),
    (re.compile(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{12,}\b", re.I), "<HEX>"),
    (re.compile(r"\"[^\"]{20,}\"|'[^']{20,}'"), "<STR>"),
    (re.compile(r"(?<![A-Za-z_])\d+(?:[.,]\d+)?"), "<N>"),
]
MD_H = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
RST_UL = re.compile(r"^([=\-~^\"'`#*+])\1{2,}\s*$")


def open_text(path):
    enc = detect_encoding(path)          # whole-file check: no silent U+FFFD replacement
    return open(path, encoding=enc, errors="replace", newline=None), enc


def iter_lines(path):
    f, _ = open_text(path)
    with f:
        for i, l in enumerate(f, 1):
            yield i, l.rstrip("\n")


def mask(l):
    for rx, rep in MASKS:
        l = rx.sub(rep, l)
    return l


def headings(path):
    """[(line_no, level, text)] for markdown (#) and rst/setext (underline) headings; skips fenced code."""
    res, prev, fence, levels = [], None, False, {}
    for i, l in iter_lines(path):
        s = l.rstrip()
        if s.startswith(("```", "~~~")):
            fence = not fence
        elif not fence:
            m = MD_H.match(s)
            if m:
                res.append((i, len(m.group(1)), m.group(2)))
            elif (prev and prev[1].strip() and RST_UL.match(s) and len(s) >= len(prev[1].strip()) * 0.6
                  and not prev[1].startswith((" ", "-", "*", "|"))):
                ch = s[0]
                levels.setdefault(ch, len(levels) + 1)
                res.append((prev[0], levels[ch], prev[1].strip()))
        prev = (i, s)
    return res


def cmd_probe(a):
    size = os.path.getsize(a.file)
    _, enc = open_text(a.file)
    n = blank = maxlen = total_chars = long_lines = 0
    levels, tmpl, tmpl_first = Counter(), Counter(), {}
    first_ts = last_ts = None
    for i, l in iter_lines(a.file):
        n += 1
        L = len(l)
        total_chars += L + 1
        maxlen = max(maxlen, L)
        if not l.strip():
            blank += 1
            continue
        long_lines += L > 1000
        m = LEVEL_RE.search(l[:200])
        if m:
            lv = (m.group(1) or m.group(2)).upper()
            levels[LEVEL_NORM.get(lv, lv)] += 1
        t = TS_RE.search(l[:80])
        if t:
            first_ts = first_ts or t.group(0)
            last_ts = t.group(0)
        if len(tmpl) < 200000:
            k = mask(l[:300])
            tmpl[k] += 1
            tmpl_first.setdefault(k, i)
    print(f"{os.path.basename(a.file)}  {human(size)}  {n} satir  kodlama={enc}  ~{int(total_chars/3.5)} token")
    if n:
        print(f"satir uzunlugu: ort={total_chars//n} max={maxlen}  bos={blank}" + (f"  >1000 karakterlik satir={long_lines}" if long_lines else ""))
    if n <= 3 and maxlen > 5000:
        print("!! Tek/az satirli dev dosya (minify/serialize?). JSON ise dataview.py; degilse grep ile parca al.")
    ext = os.path.splitext(a.file)[1].lower()
    if ext in (".csv", ".tsv", ".json", ".jsonl", ".xml", ".yaml", ".yml", ".toml"):
        print(f"Not: {ext} icin dataview.py daha verimli.")
    hs = [h for h in (headings(a.file) if n < 200000 else []) if h[1] <= a.depth]
    if hs:
        print(f"\nBasliklar (satir no; boyut = sonraki basliga kadar; derinlik<={a.depth}):")
        bounds = [h[0] for h in hs] + [n + 1]
        avg = total_chars / max(n, 1)
        lines = collapse_runs([f"{'  '*(lv-1)}L{ln} {t[:90]}  (~{int((bounds[k+1]-ln)*avg/3.5)} tok)"
                               for k, (ln, lv, t) in enumerate(hs)])
        print("\n".join(lines[: a.max_outline]))
        if len(lines) > a.max_outline:
            print(f"... (+{len(lines)-a.max_outline} satir; --max-outline)")
    if sum(levels.values()) > max(5, n * 0.2):
        print("\nLog seviyeleri: " + ", ".join(f"{k}={v}" for k, v in levels.most_common()))
        if first_ts:
            print(f"Zaman araligi: {first_ts} .. {last_ts}")
    if tmpl and n > 50:
        uniq = len(tmpl)
        print(f"\nFarkli satir sablonu: {uniq} (%{100*uniq//max(n-blank,1)} cesitlilik; dusukse `templates` cok tasarruf saglar)")
        for k, c in tmpl.most_common(5):
            if c > 1:
                print(f"  x{c} (ilk L{tmpl_first[k]}): {k[:160]}")


def parse_line_range(parts):
    """'48 62' | '48:62' | '48-62' | '48,62' | '48..62' | '48:' | ':62' | '48' | '48 +20' -> (start, end|None)."""
    txt = " ".join(parts).strip()
    if re.fullmatch(r"\d+", txt):
        return int(txt), int(txt)
    m = re.fullmatch(r"(\d*)\s*(?::|-|,|\.\.|\s)\s*(\+?)(\d*)", txt)
    if not m or not (m.group(1) or m.group(3)):
        sys.exit(f"Aralik anlasilmadi: '{txt}'. Ornekler: 48 62 | 48:62 | 48-62 | 48: | :62 | 48 +20")
    s = int(m.group(1) or 1)
    if not m.group(3):
        return s, None
    e = s + int(m.group(3)) - 1 if m.group(2) else int(m.group(3))
    return (e, s) if e < s else (s, e)


def cmd_lines(a):
    s, e = parse_line_range(a.range)
    out, full = [], []
    for i, l in iter_lines(a.file):
        if i < s:
            continue
        if e and i > e:
            break
        c = clip(l, a.width)
        out.append(f"{i}\t{c}")
        if c is l:
            full.append((i, i))
    note = clip_note(f"lines {s} {s + len(out) - 1} (--width olmadan)")
    if emit("\n".join(out) + (f"\n[{note[2:]}]" if note else ""), a.max_tokens) and out:
        record(a.file, "satir", merge_ranges(full))      # shortened lines are not counted as read


def cmd_head(a):
    out = []
    for i, l in iter_lines(a.file):
        if i > a.n:
            break
        out.append(f"{i}\t{l}")
    if emit("\n".join(out), a.max_tokens) and out:
        record(a.file, "satir", [(1, len(out))])


def cmd_tail(a):
    dq = deque(maxlen=a.n)
    for i, l in iter_lines(a.file):
        dq.append(f"{i}\t{l}")
    if emit("\n".join(dq), a.max_tokens) and dq:
        record(a.file, "satir", [(int(dq[0].split("\t", 1)[0]), int(dq[-1].split("\t", 1)[0]))])


def text_lines(text):
    """Same numbering as reading the file in text mode (universal newlines), i.e. as Read and `lines` number it."""
    ls = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if ls and ls[-1] == "":
        ls.pop()
    return enumerate(ls, 1)


def prefilter(rx):
    """Whole-text pre-check: a file whose text does not match it cannot have a matching line (no false negatives:
    ^/$ match at line ends under re.M, '.' never crosses a newline). Lookarounds could see past a line end -> none."""
    if "(?" in rx.pattern.replace("(?:", "").replace("(?i", "").replace("(?P<", ""):
        return None
    try:
        str_rx = re.compile(rx.pattern, rx.flags | re.M)
    except re.error:
        return None
    byte_rx = None
    pat = rx.pattern
    # bytes pre-check without decoding: only for ASCII patterns whose meaning is the same on UTF-8/cp1254 bytes
    if pat.isascii() and not re.search(r"\\[wWbBsSdD]|\.|\[\^|\\[pPN]", pat.replace("\\.", "")):
        try:
            byte_rx = re.compile(pat.encode(), (rx.flags & re.I) | re.M)
        except re.error:
            byte_rx = None
    lit = None
    if pat.isascii() and re.fullmatch(r"[A-Za-z0-9_ \-:/@#=<>]+", pat):       # plain literal: substring test
        lit = pat.lower().encode() if rx.flags & re.I else pat.encode()
    return str_rx, byte_rx, lit, bool(rx.flags & re.I)


CLIPPED = [0]   # lines shortened by clip() in this run (for the footer hint)


def clip(l, width, at=None):
    """Shorten a long line VISIBLY: the cut is marked with its size, never silent. With `at` (match offset) the
    window is centred on the match, so a hit deep inside a minified line is still shown."""
    if not width or len(l) <= width:
        return l
    CLIPPED[0] += 1
    s = 0 if at is None or at < width * 2 // 3 else min(at - width // 3, len(l) - width)
    head = f"…[{s} kr] " if s else ""
    rest = len(l) - s - width
    return head + l[s:s + width] + (f" …[+{rest} kr]" if rest > 0 else "")


def clip_note(how):
    return f"; {CLIPPED[0]} uzun satir kisaltildi (…[+N kr]), tamami: {how}" if CLIPPED[0] else ""


def grep_file(path, rx, A, B, limit, width, prefix="", text=None):
    """Matches with -A/-B context. Returns (output lines, total hits in file). Stops printing after `limit` hits."""
    before = deque(maxlen=B)
    out, hits, after, last = [], 0, 0, 0
    for i, l in (text_lines(text) if text is not None else iter_lines(path)):
        m = rx.search(l)
        if m:
            hits += 1
            if hits <= limit:
                first = before[0][0] if before else i
                if (A or B) and last and first > last + 1:
                    out.append("--")
                out.extend(f"{prefix}{j}-\t{clip(t, width)}" for j, t in before)
                before.clear()
                out.append(f"{prefix}{i}:\t{clip(l, width, m.start())}")
                last, after = i, A
            continue
        if after and hits <= limit:
            out.append(f"{prefix}{i}-\t{clip(l, width)}")
            last, after = i, after - 1
        elif B:
            before.append((i, l))
    return out, hits


def text_files(root, glob):
    """Files under root (git ls-files when possible, so .gitignore is respected), filtered by -g, minus binaries."""
    import fnmatch
    from codemap import list_files, SKIP_FILES
    files, how = list_files(root)
    res = []
    for f in files:
        rel = os.path.relpath(f, root).replace("\\", "/")
        if glob and not any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(os.path.basename(rel), g) for g in glob.split(",")):
            continue
        if SKIP_FILES.search(rel):
            continue
        res.append((rel, f))
    return res, how


def load_for_grep(f, pre):
    """Read a file once: None if too big/binary/unreadable, "" if the pre-check rules out any match, else its text."""
    from _common import decode_bytes
    try:
        if os.path.getsize(f) > 20 * 1024 * 1024:
            return None
        with open(f, "rb") as fh:
            b = fh.read()
    except OSError:
        return None
    utf16 = b[:2] in (b"\xff\xfe", b"\xfe\xff")
    if b"\0" in b[:4096] and not utf16:
        return None
    if pre is not None and not utf16:
        if pre[2] is not None:
            if pre[2] not in (b.lower() if pre[3] else b):
                return ""
        elif pre[1] is not None and not pre[1].search(b):
            return ""
    t = decode_bytes(b)[0]
    return "" if pre is not None and not pre[0].search(t) else t


def cmd_grep(a):
    try:
        rx = re.compile(a.regex, 0 if a.case else re.I)
    except re.error as e:
        sys.exit(f"Gecersiz regex '{a.regex}': {e}. Duz metin icin --fixed kullan.")
    A = a.A if a.A is not None else a.C
    B = a.B if a.B is not None else a.C
    if not a.paths and not os.path.isdir(a.file):
        out, hits = grep_file(a.file, rx, A, B, a.m, a.width)
        emit("\n".join(out) + f"\n[toplam {hits} eslesme" + (f"; ilk {a.m} gosterildi, -m ile artir" if hits > a.m else "")
             + clip_note("--width 0 ya da lines N N") + "]", a.max_tokens)
        return
    if a.paths:                       # several files/folders: 'a.js,b.css' or a.js b.css
        files, how = [], "liste"
        for p in a.paths:
            if os.path.isdir(p):
                sub, _ = text_files(p, a.glob)
                files += [(os.path.join(p, r).replace("\\", "/"), f) for r, f in sub]
            else:
                files.append((p.replace("\\", "/"), p))
    else:
        files, how = text_files(a.file, a.glob)
    pre = prefilter(rx)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(min(16, (os.cpu_count() or 2) * 2)) as ex:
        texts = list(ex.map(lambda rf: load_for_grep(rf[1], pre), files))
    files = [(rf, t) for rf, t in zip(files, texts) if t is not None]
    out, hits, nfiles, left, per_file = [], 0, 0, a.m, []
    for (rel, f), t in files:
        if not t:
            continue
        o, h = grep_file(f, rx, A, B, 0 if a.files_only else max(left, 0), a.width, prefix=f"{rel}:", text=t)
        if h:
            per_file.append(f"{rel} ({h})")
            nfiles += 1
            hits += h
            if o:
                if out and (A or B):
                    out.append("--")
                out.extend(o)
            left -= h
    if a.files_only:
        out = per_file
    emit("\n".join(out) + f"\n[toplam {hits} eslesme, {nfiles}/{len(files)} dosyada ({how})"
         + (f"; ilk {a.m} gosterildi, -m ile artir ya da -g ile daralt" if hits > a.m and not a.files_only else "")
         + clip_note("--width 0 ya da lines N N") + "]", a.max_tokens)


def cmd_templates(a):
    lvl = re.compile(rf"\b({a.level})\b", re.I) if a.level else None
    cnt, first, ex = Counter(), {}, {}
    total = 0
    for i, l in iter_lines(a.file):
        if not l.strip() or (lvl and not lvl.search(l)):
            continue
        total += 1
        k = mask(l[:400])
        cnt[k] += 1
        if k not in first:
            first[k], ex[k] = i, l[:400]
    out = [f"{total} satir -> {len(cnt)} sablon" + (f" (filtre: {a.level})" if a.level else "") + "  [x adet, ilk satir no, ornek]"]
    for k, c in cnt.most_common(a.top):
        out.append(f"x{c:<6} L{first[k]:<7} {ex[k][:a.width]}")
    if len(cnt) > a.top:
        rest = sum(c for _, c in cnt.most_common()[a.top:])
        out.append(f"... +{len(cnt)-a.top} sablon ({rest} satir); --top ile artir")
    if a.rare:
        out.append("\nEn nadir sablonlar (anomali adayi):")
        for k, c in sorted(cnt.items(), key=lambda kv: kv[1])[: a.rare]:
            out.append(f"x{c:<6} L{first[k]:<7} {ex[k][:a.width]}")
    emit("\n".join(out), a.max_tokens)


def cmd_section(a):
    rx = re.compile(a.regex, re.I)
    hs = headings(a.file)
    tgt = next(((ln, lv) for ln, lv, t in hs if rx.search(t)), None)
    if not tgt:
        sys.exit("Baslik bulunamadi; probe ile basliklara bak.")
    end = next((ln for ln, lv, t in hs if ln > tgt[0] and lv <= tgt[1]), None)
    out, last = [], tgt[0]
    for i, l in iter_lines(a.file):
        if i < tgt[0]:
            continue
        if end and i >= end:
            break
        out.append(l)
        last = i
    if emit(f"[L{tgt[0]}-{last}]\n" + "\n".join(out), a.max_tokens):
        record(a.file, "satir", [(tgt[0], last)])


def cmd_strings(a):
    with open(a.file, "rb") as f:
        b = f.read(64 * 1024 * 1024)
    runs = OrderedDict()
    for m in re.finditer(rb"[\x20-\x7e\xc0-\xff\t]{%d,}" % a.min, b):
        s = m.group().decode("cp1254", "replace").strip()
        if s:
            runs.setdefault(s, None)
    for m in re.finditer(rb"(?:[\x20-\x7e\xc0-\xff\t]\x00){%d,}" % a.min, b):
        s = m.group().decode("utf-16-le", "replace").strip()
        if s:
            runs.setdefault(s, None)
    emit("\n".join(runs), a.max_tokens, hint="--min artir veya grep ile filtrele")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)

    def P(name, fn):
        p = sp.add_parser(name); p.add_argument("file"); add_common_args(p); p.set_defaults(f=fn)
        return p
    p = P("probe", cmd_probe); p.add_argument("--depth", type=int, default=3); p.add_argument("--max-outline", type=int, default=60)
    p = P("lines", cmd_lines)
    p.add_argument("range", nargs="+", help="satir araligi: 48 62 | 48:62 | 48-62 | 48: | :62 | 48 +20")
    p.add_argument("--width", type=int, default=0,
                   help="N karakterden uzun satirlari isaretleyerek kisalt (minified dosyalar); kisalan satir okunmus sayilmaz")
    p.epilog = "ornek: textview.py lines app.rs 48 62   (ya da 48:62 / 48-62)   minified: lines app.min.js 1 5 --width 300"
    p = P("head", cmd_head); p.add_argument("-n", type=int, default=40)
    p = P("tail", cmd_tail); p.add_argument("-n", type=int, default=40)
    p = P("grep", cmd_grep); p.add_argument("regex"); p.add_argument("more", nargs="*", help=argparse.SUPPRESS)
    p.add_argument("-C", type=int, default=0, help="eslesmenin oncesi ve sonrasi N satir")
    p.add_argument("-A", type=int, help="eslesmeden sonra N satir (fonksiyon govdesi icin)")
    p.add_argument("-B", type=int, help="eslesmeden once N satir")
    p.add_argument("-m", type=int, default=50, help="en fazla gosterilecek eslesme (klasorde toplam)")
    p.add_argument("-g", "--glob", help="klasorde dosya suzgeci, virgulle: '*.ts,*.svelte'")
    p.add_argument("-F", "--fixed", action="store_true", help="REGEX'i duz metin olarak ara")
    p.add_argument("-l", "--files-only", action="store_true", help="klasorde yalnizca eslesen dosyalar ve eslesme sayilari")
    p.add_argument("--case", action="store_true"); p.add_argument("--width", type=int, default=400)
    p.epilog = ("ornekler: grep engine.rs 'fn pause' -A 25 | grep src 'requestUserAttention' -g '*.ts,*.svelte' -C 2\n"
                "klasorde .gitignore'a uyulur (git ls-files); her satir 'dosya:satir' ile baslar")
    p.formatter_class = argparse.RawDescriptionHelpFormatter
    p = P("templates", cmd_templates); p.add_argument("--level"); p.add_argument("--top", type=int, default=30)
    p.add_argument("--rare", type=int, default=0); p.add_argument("--width", type=int, default=220)
    p = P("section", cmd_section); p.add_argument("regex")
    p = P("strings", cmd_strings); p.add_argument("--min", type=int, default=6)
    a = ap.parse_args()
    a.paths = None
    if a.cmd == "grep":
        # several targets: 'a.js,b.css' REGEX, or a.js b.css ... REGEX (the last word is the regex)
        parts = [p for p in a.file.split(",") if p] if "," in a.file and not os.path.exists(a.file) else [a.file]
        if a.more:
            parts, a.regex = parts + [a.regex] + a.more[:-1], a.more[-1]
        if len(parts) > 1:
            miss = [p for p in parts if not os.path.exists(p)]
            if miss:
                sys.exit(f"Bulunamadi: {', '.join(miss)}")
            a.paths, a.file = parts, parts[0]
    if getattr(a, "fixed", False):
        a.regex = re.escape(a.regex)
    if not os.path.exists(a.file):
        sys.exit(f"Bulunamadi: {a.file}")
    if os.path.isdir(a.file) and a.cmd != "grep":
        sys.exit(f"'{a.file}' bir klasor; '{a.cmd}' dosya ister. Klasorde arama: textview.py grep <klasor> REGEX [-g '*.ts']; "
                 f"genel bakis: readeff.py <klasor> ya da codemap.py <klasor>")
    try:
        _run(a.f, a)
    except (OSError, UnicodeError) as e:
        sys.exit(f"Okunamadi: {a.file}: {e}")


if __name__ == "__main__":
    main()
