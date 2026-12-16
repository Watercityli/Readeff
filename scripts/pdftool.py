#!/usr/bin/env python3
"""Token-friendly PDF reader. Stdlib only; uses pdftotext (poppler) and,
if installed, PyMuPDF (fitz) or pypdf for outline/rendering.

Subcommands:
  probe  <pdf>                       page count, chars/page, low-text pages, outline
  text   <pdf> [-p 3-7,10] [--raw]   cleaned text of pages (page markers, no headers/footers)
  find   <pdf> <regex> [-C 1]        which pages match, with short context
  chunk  <pdf> <outdir> [-n 15]      write cleaned text in N-page chunk files (for sub-agents)
  render <pdf> <page> <out.png> [--clip x0,y0,x1,y1] [--zoom 1.5]   page (region) -> PNG for visual reading
                                     (PyMuPDF, else poppler pdftoppm)
  ocr    <pdf> [-p 3-5] [-l tur+eng]  text of scanned pages via tesseract (needs a renderer + tesseract)
  text   ... --tables                 also PyMuPDF table detection -> markdown tables (if PyMuPDF installed)
Nothing is dropped silently: repeated header/footer lines are listed by `probe` and kept with --raw.
"""
import argparse, os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import run as _run, emit, record, ranges_of, add_common_args  # noqa: E402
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


SPACED = re.compile(r"(?:\b\w ){5,}\w\b")      # "s t a t i c" : letter-spaced text from code listings


def spaced_pages(pages):
    return [i for i, p in enumerate(pages, 1) if len(SPACED.findall(p)) >= 2]


def pdf_page_count(exe, pdf):
    info = os.path.join(os.path.dirname(exe), "pdfinfo" + (".exe" if exe.lower().endswith(".exe") else ""))
    if not os.path.exists(info):
        import shutil
        info = shutil.which("pdfinfo")
    if info:
        r = subprocess.run([info, pdf], capture_output=True)
        m = re.search(rb"^Pages:\s+(\d+)", r.stdout, re.M)
        if m:
            return int(m.group(1))
    with open(pdf, "rb") as f:                      # page-tree root /Count (absent if inside object streams)
        counts = [int(x) for x in re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)|/Count\s+(\d+)[^>]*?/Type\s*/Pages\b",
                                             f.read()) for x in x if x]
    return max(counts) if counts else 0


def _beyond_last(cmd, n):
    """True if the PDF really has no page n+1 (guards a wrong page count before trusting a split)."""
    r = subprocess.run(cmd[:-2] + ["-f", str(n + 1), "-l", str(n + 1)] + cmd[-2:], capture_output=True)
    return not r.stdout.strip(b"\f \r\n")


def _pdftotext(cmd, first=None, last=None):
    rng = ["-f", str(first), "-l", str(last)] if first else []
    r = subprocess.run(cmd[:-2] + rng + cmd[-2:], capture_output=True)
    if r.returncode != 0 and not r.stdout:
        sys.exit("pdftotext hata: " + r.stderr.decode("utf-8", "replace")[:500])
    pages = r.stdout.decode("utf-8", "replace").split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def extract_pages(pdf, layout=False, raw_order=False):
    """Return list of page texts (index 0 = page 1). Cached per file version; big PDFs are split across
    parallel pdftotext processes (identical per-page output)."""
    from _common import cache_get, cache_put, file_key
    key = file_key(pdf, "pages", layout, raw_order)
    hit = cache_get("pdf", key)
    if hit is not None:
        return hit
    exe = find_pdftotext()
    if exe:
        cmd = [exe, "-enc", "UTF-8"] + (["-layout"] if layout else []) + (["-raw"] if raw_order else []) + [pdf, "-"]
        n = pdf_page_count(exe, pdf) if os.path.getsize(pdf) > 1024 * 1024 else 0
        workers = min(os.cpu_count() or 1, 8, n // 20)
        if workers >= 2:
            from concurrent.futures import ThreadPoolExecutor
            step = -(-n // workers)
            parts = [(a, min(a + step - 1, n)) for a in range(1, n + 1, step)]
            with ThreadPoolExecutor(workers) as ex:
                chunks = list(ex.map(lambda r: _pdftotext(cmd, *r), parts))
            if all(len(c) == b - a + 1 for c, (a, b) in zip(chunks, parts)) and _beyond_last(cmd, n):
                pages = [p for c in chunks for p in c]
            else:                                   # page split disagreed (odd PDF): one sequential pass
                pages = _pdftotext(cmd)
        else:
            pages = _pdftotext(cmd)
        cache_put("pdf", key, pages)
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


ZONE = 3   # header/footer zone: first/last N non-empty lines of a page


def zone_idx(lines):
    ne = [i for i, l in enumerate(lines) if l.strip()]
    return set(ne[:ZONE] + ne[-ZONE:]) if len(ne) > 2 * ZONE else set()


def repeated_lines(pages):
    """Header/footer lines: short digit-normalized lines found in the first/last 3 lines of >=40% of pages.
    Pages with too few lines to tell header from body never vote, and long lines are never candidates,
    so body text that only differs by numbers is not mistaken for a footer."""
    if len(pages) < 4:
        return frozenset()
    c = Counter()
    for p in pages:
        ls = p.splitlines()
        for l in set(norm_line(ls[i]) for i in zone_idx(ls)):
            if l and len(l) <= 80 and len(l.split()) <= 12:
                c[l] += 1
    th = max(3, int(len(pages) * 0.4))
    return frozenset(k for k, v in c.items() if v >= th)


def example_map(pages, drop):
    """normalized key -> first real text of each dropped header/footer line."""
    ex = {}
    for p in pages:
        ls = p.splitlines()
        for i in sorted(zone_idx(ls)):
            k = norm_line(ls[i])
            if k in drop and k not in ex:
                ex[k] = ls[i].strip()
    return ex


def dropped_examples(pages, drop):
    """Dropped header/footer lines, each listed once instead of lost."""
    ex = example_map(pages, drop)
    return [ex[k] for k in sorted(ex)]


def page_head(p, text, drop, ex=None):
    """Page marker. A dropped header/footer line that is not exactly the listed example (page number,
    chapter number, date...) is written here in full, so removing it from the body loses nothing."""
    var = []
    if drop:
        ls = text.splitlines()
        for i in sorted(zone_idx(ls)):
            k = norm_line(ls[i])
            if k in drop and (ex or {}).get(k) != ls[i].strip():
                t = ls[i].strip()
                var.append(t)
    if not var:
        return f"=== s.{p} ==="
    if all(v.isdigit() for v in var):
        return f"=== s.{p} (ust/alt bilgideki sayi: {', '.join(var)}) ==="
    return f"=== s.{p} (ust/alt bilgi: {' | '.join(var)}) ==="


def clean(text, drop=frozenset()):
    lines = []
    src = text.splitlines()
    zone = zone_idx(src) if drop else set()
    for i, l in enumerate(src):
        l = l.rstrip()
        if i in zone and norm_line(l) in drop:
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
    return tidy_headings(res)


def tidy_headings(res):
    """Drop numbered list items ("1. Set ...") when the document numbers its sections "1.2 Title", and a section
    number seen again later (running chapter headers like "2 Plugins  Tool3")."""
    num = lambda s: (re.match(r"(\d+(?:\.\d+)*)(\.?)\s", s) or [None, None, None])  # noqa: E731
    section_style = sum(1 for _, s in res if num(s)[1] and "." in num(s)[1] and not num(s)[2]) >= 5
    out, nums = [], set()
    for p, s in res:
        m = num(s)
        if m[1]:
            if section_style and m[2] and "." not in m[1]:
                continue
            if m[1] in nums:
                continue
            nums.add(m[1])
        out.append((p, s))
    return out


def fmt_headings(hs):
    """'s.N: a · b' - headings on the same page share one line."""
    out = []
    for p, s in hs:
        if out and out[-1][0] == p:
            out[-1][1].append(s)
        else:
            out.append((p, [s]))
    return [f"s.{p}: " + " · ".join(ss) for p, ss in out]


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
        print(f"Ust/alt bilgi olarak atilacak tekrar eden satir: {len(drop)}: " + " | ".join(dropped_examples(pages, drop)))
    tp = toc_pages(pages)
    if tp:
        print(f"Basili icindekiler sayfalari: {compress(tp)}  (gerekirse: text -p {compress(tp)})")
    sp = spaced_pages(pages)
    if sp:
        print(f"Harf aralikli metin (kod ornekleri vb.; 's t a t i c'): {compress(sp)}  -> bu sayfalari `text -p N --raw-order` ile oku")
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
        print("\n".join(fmt_headings(hs[: a.max_toc])))
        if len(hs) > a.max_toc:
            print(f"... (+{len(hs)-a.max_toc}; --max-toc / --depth ile ayarla)")
    miss = [n for n, ok in (("pdftotext", find_pdftotext()), ("PyMuPDF", try_import("fitz")), ("pypdf", try_import("pypdf")),
                            ("tesseract", shutil.which("tesseract"))) if not ok]
    if miss:
        print(f"\nEksik istege bagli araclar: {', '.join(miss)} (kurulum: SKILL.md 5; sormadan kurma)")


def cmd_text(a):
    pages = extract_pages(a.pdf, layout=a.layout, raw_order=a.raw_order)
    drop = frozenset() if a.raw else repeated_lines(pages)
    sel = parse_range(a.pages, len(pages))
    tables = pdf_tables(a.pdf, sel) if a.tables else {}
    exm = example_map(pages, drop)
    buf = []
    for p in sel:
        t = pages[p - 1].rstrip() if (a.raw or a.layout) else clean(pages[p - 1], drop)
        if not t.strip():
            t = "[bu sayfada metin katmani yok: taranmis/gorsel olabilir -> ocr ya da render + Read]"
        buf.append(f"{page_head(p, pages[p - 1], drop, exm)}\n{t}" + ("".join("\n\n" + m for m in tables.get(p, []))))
    out = "\n\n".join(buf)
    if drop:
        keys = {norm_line(l) for p in sel for l in pages[p - 1].splitlines()} & set(exm)
        ex = [exm[k] for k in sorted(keys)]
        if ex:
            out += (f"\n\n[her sayfada tekrar eden {len(ex)} ust/alt bilgi satiri sayfalardan cikarildi (rakamlar sayfaya gore degisir); "
                    f"bir kez burada: " + " | ".join(ex) + "; sayfa ici hali icin --raw]")
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"{len(sel)} sayfa -> {a.out}  (~{est_tokens(out)} token)")
    elif emit(out, a.max_tokens, hint="-p ile daha az sayfa sec ya da chunk kullan"):
        record(a.pdf, "sayfa", ranges_of(sel), len(pages))


def pdf_tables(pdf, sel):
    fitz = try_import("fitz")
    if not fitz:
        print("[--tables icin PyMuPDF gerekli (sormadan kurma): python -m pip install --user pymupdf; "
              "simdilik --layout dene]", file=sys.stderr)
        return {}
    res = {}
    with fitz.open(pdf) as d:
        for p in sel:
            try:
                for i, t in enumerate(d[p - 1].find_tables().tables, 1):
                    res.setdefault(p, []).append(f"[tablo {i}, s.{p}]\n" + t.to_markdown())
            except Exception as e:      # older PyMuPDF
                res.setdefault(p, []).append(f"[tablo tespiti yapilamadi: {e}]")
    return res


def find_pdftoppm():
    p = shutil.which("pdftoppm")
    if p:
        return p
    for c in GIT_PDFTOTEXT:
        c = c.replace("pdftotext", "pdftoppm")
        if os.path.exists(c):
            return c
    return None


def render_page(pdf, page, out, zoom=1.5, clip=None):
    """Render one page (optionally a fractional clip x0,y0,x1,y1) to PNG. Returns (w, h)."""
    fitz = try_import("fitz")
    if fitz:
        with fitz.open(pdf) as d:
            pg = d[page - 1]
            rect = None
            if clip:
                x0, y0, x1, y1 = clip
                r = pg.rect
                rect = fitz.Rect(r.x0 + x0 * r.width, r.y0 + y0 * r.height, r.x0 + x1 * r.width, r.y0 + y1 * r.height)
            pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=rect)
            pix.save(out)
            return pix.width, pix.height
    exe = find_pdftoppm()
    if not exe:
        sys.exit("render icin PyMuPDF ya da poppler pdftoppm gerekli (sormadan kurma): python -m pip install --user pymupdf "
                 "| apt install poppler-utils | brew install poppler. Kurulum yoksa: Read pages=N ile sayfayi gorsel oku.")
    base = os.path.splitext(out)[0]
    subprocess.run([exe, "-png", "-r", str(int(72 * zoom)), "-f", str(page), "-l", str(page), "-singlefile", pdf, base], check=True)
    if clip:
        try:
            from PIL import Image
            im = Image.open(base + ".png")
            w, h = im.size
            x0, y0, x1, y1 = clip
            im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))).save(out)
        except ImportError:
            print("[--clip icin Pillow gerekli; tam sayfa kaydedildi]", file=sys.stderr)
    elif base + ".png" != out:
        os.replace(base + ".png", out)
    try:
        from PIL import Image
        return Image.open(out).size
    except Exception:
        return 0, 0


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
    exm = example_map(pages, drop)
    n = len(pages)
    for s in range(1, n + 1, a.n):
        e = min(s + a.n - 1, n)
        txt = "\n\n".join(f"{page_head(p, pages[p-1], drop, exm)}\n{clean(pages[p-1], drop)}" for p in range(s, e + 1))
        keys = {norm_line(l) for p in range(s, e + 1) for l in pages[p - 1].splitlines()} & set(exm)
        ex = [exm[k] for k in sorted(keys)]
        if ex:
            txt += "\n\n[sayfalardan cikarilan tekrar eden ust/alt bilgi, bir kez: " + " | ".join(ex) + "]"
        fn = os.path.join(a.outdir, f"p{s:04d}-{e:04d}.txt")
        with open(fn, "w", encoding="utf-8") as f:
            f.write(txt)
        print(f"{fn}  ~{est_tokens(txt)} token")


def cmd_render(a):
    clip = tuple(map(float, a.clip.split(","))) if a.clip else None   # fractions 0..1 of page: x0,y0,x1,y1
    w, h = render_page(a.pdf, a.page, a.out, a.zoom, clip)
    print(f"{a.out}  {w}x{h}px  (~{w*h//750 if w else '?'} goruntu tokeni; imgview.py probe ile kontrol et)")


def cmd_ocr(a):
    tess = shutil.which("tesseract") or next((c for c in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",) if os.path.exists(c)), None)
    if not tess:
        sys.exit("OCR icin tesseract gerekli (sormadan kurma): winget install --id UB-Mannheim.TesseractOCR | "
                 "apt install tesseract-ocr tesseract-ocr-tur | brew install tesseract tesseract-lang. "
                 "Kurulum yoksa: Read pages=N ile sayfalari gorsel oku (alt agent'a ver).")
    import tempfile
    n = len(extract_pages(a.pdf))
    sel = parse_range(a.pages, n)
    buf = []
    with tempfile.TemporaryDirectory() as td:
        for p in sel:
            img = os.path.join(td, f"p{p}.png")
            render_page(a.pdf, p, img, zoom=300 / 72)
            r = subprocess.run([tess, img, "-", "-l", a.lang], capture_output=True)
            buf.append(f"=== s.{p} (OCR) ===\n" + r.stdout.decode("utf-8", "replace").strip())
    out = "\n\n".join(buf)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"{len(sel)} sayfa OCR -> {a.out}")
    elif emit(out, a.max_tokens):
        record(a.pdf, "sayfa", ranges_of(sel), n)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("probe"); p.add_argument("pdf"); p.add_argument("--low", type=int, default=200)
    p.add_argument("--depth", type=int, default=2); p.add_argument("--max-toc", type=int, default=60)
    p.set_defaults(f=cmd_probe)
    p = sp.add_parser("text"); p.add_argument("pdf"); p.add_argument("-p", "--pages")
    p.add_argument("--raw-order", action="store_true", help="pdftotext -raw: icerik akis sirasi; harf aralikli kod orneklerini duzeltir"); p.add_argument("--raw", action="store_true"); p.add_argument("--layout", action="store_true",
                   help="sutun hizasini koru (tablolar icin)")
    p.add_argument("--tables", action="store_true", help="PyMuPDF ile tablo tespiti (kuruluysa)")
    p.add_argument("-o", "--out"); add_common_args(p); p.set_defaults(f=cmd_text)
    p = sp.add_parser("find"); p.add_argument("pdf"); p.add_argument("regex")
    p.add_argument("-C", type=int, default=1); p.add_argument("--max-per-page", type=int, default=3)
    p.set_defaults(f=cmd_find)
    p = sp.add_parser("chunk"); p.add_argument("pdf"); p.add_argument("outdir"); p.add_argument("-n", type=int, default=15)
    p.set_defaults(f=cmd_chunk)
    p = sp.add_parser("render"); p.add_argument("pdf"); p.add_argument("page", type=int); p.add_argument("out")
    p.add_argument("--clip"); p.add_argument("--zoom", type=float, default=1.5); p.set_defaults(f=cmd_render)
    p = sp.add_parser("ocr"); p.add_argument("pdf"); p.add_argument("-p", "--pages"); p.add_argument("-l", "--lang", default="tur+eng")
    p.add_argument("-o", "--out"); add_common_args(p); p.set_defaults(f=cmd_ocr)
    a = ap.parse_args()
    _run(a.f, a)


if __name__ == "__main__":
    main()
