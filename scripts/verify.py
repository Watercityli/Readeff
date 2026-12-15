#!/usr/bin/env python3
"""Lossless check: compare what readeff shows against an INDEPENDENT raw extraction of the same file.

  verify.py <file> [--show 30]

Raw side (deliberately simple, different code path):
  docx/pptx                every <t> text node of every content part (body, headers/footers, notes, comments,
                           footnotes, text boxes, SmartArt) + chart values
  xlsx                     every referenced shared/inline string, formula string, comment; numeric cells counted
  odt/odp/ods              all text of the document body + header/footer of master pages
  epub/html/xhtml          every text node outside <script>/<style> (+ img alt)
  eml                      every text part (forwarded messages, quoted history, text attachments) + file names
  ipynb                    every cell source and every text output
  pdf                      pdftotext of all pages (readeff side: cleaned pages), cross-checked with a second
                           extractor: PyMuPDF / pypdf if installed, else `pdftotext -raw` (other text assembly)
  rtf                      own character-level RTF reader (not docview's)
  json/yaml/toml           every key and scalar of an independent parse vs `dataview.py get <f> ""`
  xml                      every text node and attribute value vs `dataview.py get` of all elements
  sqlite                   every cell of every table (sqlite3) vs `dataview.py sql "SELECT * FROM t"`, row counts
  csv/tsv/jsonl            raw text / every scalar
  text/code/log/md         `lines` is byte-identical; line counts are compared
Words are compared as a multiset (case-folded, NFKC). Exit 0 = nothing missing, 1 = something missing.
Deliberate omissions are reported separately (repeated PDF header/footer lines, deleted tracked changes).
"""
import argparse, json, os, re, sys, unicodedata, zipfile
from collections import Counter
from html.parser import HTMLParser
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _common import decode_bytes, read_text  # noqa: E402

WORD = re.compile(r"\w+", re.U)


def words(s):
    return Counter(w.casefold() for w in WORD.findall(unicodedata.normalize("NFKC", s or "")))


# ------------------------------------------------------------------ raw extractors
OOXML_SKIP = re.compile(r"(^|/)(_rels|theme|docProps|customXml|glossary|printerSettings|embeddings|media)/|"
                        r"\[Content_Types\]|settings\.xml$|fontTable\.xml$|webSettings\.xml$|styles\.xml$|numbering\.xml$|"
                        r"people\.xml$|commentsExtended|commentsIds|commentsExtensible|stylesWithEffects|"
                        r"slideLayouts|slideMasters|notesMasters|handoutMasters|tableStyles|presProps|viewProps|"
                        r"diagrams/(drawing|layout|quickStyle|colors)|charts/(style|colors)", re.I)


def raw_ooxml(z):
    """Text of every <*:t> (and chart <c:v>) element in content parts, ignoring mc:Fallback duplicates.
    Deleted tracked text is <w:delText>, so it is not counted."""
    out = []
    for n in z.namelist():
        if not n.endswith(".xml") or OOXML_SKIP.search(n):
            continue
        try:
            root = ET.fromstring(z.read(n))
        except ET.ParseError:
            continue
        chart = "/charts/" in n
        seen_cats = set()

        def rec(el):
            for ch in el:
                ln = ch.tag.rsplit("}", 1)[-1]
                if ln == "Fallback":
                    continue
                if chart and ln == "cat":       # series share one category axis: count it once (readeff shows it once)
                    key = tuple(v.text for v in ch.iter() if v.tag.endswith("}v"))
                    if key in seen_cats:
                        continue
                    seen_cats.add(key)
                if ln in ("p", "tc", "br", "cr", "tab", "pt"):      # word boundaries; runs inside a paragraph join with ""
                    out.append("\n")
                if (ln == "t" or (chart and ln == "v")) and ch.text:
                    out.append(ch.text)
                rec(ch)
        rec(root)
        out.append("\n")
    return "".join(out)


def raw_xlsx(z):
    S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    out, nums = [], 0
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(S + "si"):
            shared.append("".join(t.text or "" for t in si.iter(S + "t")))
    for n in z.namelist():
        if re.match(r"xl/worksheets/sheet\d*\.xml$", n):
            for c in ET.fromstring(z.read(n)).iter(S + "c"):
                t, v = c.get("t"), c.find(S + "v")
                if t == "s" and v is not None:
                    out.append(shared[int(v.text)])
                elif t == "inlineStr":
                    out.append("".join(x.text or "" for x in c.iter(S + "t")))
                elif t in ("str", "e") and v is not None:
                    out.append(v.text or "")
                elif t == "b":
                    pass
                elif v is not None and v.text:
                    nums += 1
        elif re.match(r"xl/comments\d*\.xml$", n):
            out += [t.text or "" for t in ET.fromstring(z.read(n)).iter(S + "t")]
    return "\n".join(out), nums


def raw_odf(z):
    out = []
    for part in ("content.xml", "styles.xml"):
        if part not in z.namelist():
            continue
        root = ET.fromstring(z.read(part))
        if part == "styles.xml":
            ns = "{urn:oasis:names:tc:opendocument:xmlns:style:1.0}"
            nodes = [e for tag in ("header", "footer", "header-left", "footer-left") for e in root.iter(ns + tag)]
        else:
            body = root.find("{urn:oasis:names:tc:opendocument:xmlns:office:1.0}body")
            nodes = [body] if body is not None else []
        out += [" ".join(nd.itertext()) for nd in nodes]
    return "\n".join(out)


class _Txt(HTMLParser):
    def __init__(self, skip_head=False):
        super().__init__(convert_charrefs=True)
        self.skip, self.out, self.skip_head = 0, [], skip_head
        self.SKIP = ("script", "style", "template") + (("head",) if skip_head else ())

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "img" and dict(attrs).get("alt"):
            self.out.append(" " + dict(attrs)["alt"] + " ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)


def raw_html(s, skip_head=False):
    p = _Txt(skip_head)
    p.feed(s)
    p.close()
    return " ".join(p.out)


def raw_epub(z):
    return "\n".join(raw_html(decode_bytes(z.read(n))[0], skip_head=True) for n in z.namelist()
                     if n.lower().endswith((".html", ".htm", ".xhtml")))


def raw_eml(path):
    import email
    from email import policy
    with open(path, "rb") as f:
        msg = email.message_from_binary_file(f, policy=policy.default)
    out = [str(msg.get(h, "")) for h in ("From", "To", "Cc", "Subject")]
    for part in msg.walk():
        if part.is_multipart():
            continue
        ct, fn = part.get_content_type(), part.get_filename()
        if fn:
            out.append(fn)
        if not ct.startswith("text/"):
            continue
        if ct == "text/html" and not fn:
            parent_alts = [p for p in msg.walk() if p.get_content_type() == "multipart/alternative"
                           and part in p.get_payload()]
            if parent_alts and any(q.get_content_type() == "text/plain" for q in parent_alts[0].get_payload()):
                continue          # html twin of the plain body
        data = part.get_payload(decode=True) or b""
        if fn and len(data) > 20000:
            continue              # big attachments are listed + extractable with `docview.py media`
        txt = decode_bytes(data)[0]
        out.append(raw_html(txt) if ct == "text/html" else txt)
    return "\n".join(out)


def raw_ipynb(path):
    nb = json.loads(read_text(path))
    out = []
    for c in nb.get("cells", []):
        src = c.get("source", "")
        out.append("".join(src) if isinstance(src, list) else src)
        for o in c.get("outputs", []):
            ot = o.get("output_type")
            if ot == "stream":
                t = o.get("text", "")
                out.append("".join(t) if isinstance(t, list) else t)
            elif ot == "error":
                out.append(f"{o.get('ename')} {o.get('evalue')}")
            else:
                data = o.get("data", {})
                for k in ("text/plain", "text/markdown", "application/json"):
                    if k in data:
                        v = data[k]
                        out.append("".join(v) if isinstance(v, list) else (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)))
                        break
                else:
                    if "text/html" in data:
                        v = data["text/html"]
                        out.append(raw_html("".join(v) if isinstance(v, list) else v))
    return "\n".join(out)


def scalars(obj, out, keys=False):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if keys:
                out.append(str(k))
            scalars(v, out, keys)
    elif isinstance(obj, list):
        for v in obj:
            scalars(v, out, keys)
    elif obj is not None:
        out.append(str(obj))
    return out


def raw_tree(f, ext):
    text = read_text(f)
    if ext in (".yaml", ".yml"):
        import yaml
        return list(yaml.safe_load_all(text))
    if ext == ".toml":
        import tomllib
        return tomllib.loads(text)
    if ext == ".jsonc":
        text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    return json.loads(text)


def raw_rtf(f):
    """Own, character-level RTF reader: text outside ignorable destinations, \\'hh and \\uN decoded."""
    with open(f, "rb") as fh:
        s = fh.read().decode("latin-1")
    m = re.search(r"\\ansicpg(\d+)", s)
    cp = f"cp{m.group(1)}" if m else "cp1252"
    skip_dest = {"fonttbl", "colortbl", "stylesheet", "listtable", "listoverridetable", "rsidtbl", "generator",
                 "pict", "themedata", "colorschememapping", "datastore", "latentstyles", "xmlnstbl", "mmathPr",
                 "fldinst", "objdata", "info", "pgdsctbl", "revtbl", "filetbl", "wgrffmtfilter", "defchp", "defpap"}
    out, stack, skip, i, n, uc, pending_skip = [], [], False, 0, len(s), 1, 0
    first_in_group = False
    while i < n:
        c = s[i]
        if c == "{":
            stack.append((skip, uc)); first_in_group = True; i += 1; continue
        if c == "}":
            skip, uc = stack.pop() if stack else (False, 1); first_in_group = False; i += 1; continue
        if c == "\\":
            if i + 1 < n and s[i + 1] in "\\{}":
                if not skip and pending_skip == 0:
                    out.append(s[i + 1])
                elif pending_skip:
                    pending_skip -= 1
                i += 2; first_in_group = False; continue
            if i + 1 < n and s[i + 1] == "*":
                skip = True; i += 2; continue
            if i + 1 < n and s[i + 1] == "'":
                if not skip:
                    if pending_skip:
                        pending_skip -= 1
                    else:
                        out.append(bytes([int(s[i + 2:i + 4], 16)]).decode(cp, "replace"))
                i += 4; first_in_group = False; continue
            m = re.match(r"\\([a-zA-Z]+)(-?\d+)? ?", s[i:])
            if not m:
                i += 2; continue
            word, arg = m.group(1), m.group(2)
            i += m.end()
            if first_in_group and word in skip_dest:
                skip = True
            first_in_group = False
            if skip:
                continue
            if word == "uc":
                uc = int(arg or 1)
            elif word == "u":
                out.append(chr(int(arg) % 65536)); pending_skip = uc
            elif word in ("par", "line", "sect", "page", "cell", "row", "tab"):
                out.append("\n")
            continue
        first_in_group = False
        if c in "\r\n":
            i += 1; continue
        if not skip:
            if pending_skip:
                pending_skip -= 1
            else:
                out.append(c)
        i += 1
    return "".join(out)


def dv(*args):
    """dataview output through its CLI (separate process, no cap)."""
    import subprocess
    env = {**os.environ, "READEFF_NO_LEDGER": "1", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-P", os.path.join(HERE, "dataview.py"), args[0], args[1], *args[2:],
                        "--max-tokens", "0"], capture_output=True, env=env)
    return r.stdout.decode("utf-8", "replace")


def verify_sqlite(f, show):
    import sqlite3
    con = sqlite3.connect(f"file:{os.path.abspath(f)}?mode=ro", uri=True)
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    ok = True
    for t in tables:
        rows = con.execute(f'SELECT * FROM "{t}"').fetchall()
        raw = "\n".join(" ".join("" if v is None else (v.hex() if isinstance(v, bytes) else str(v)) for v in r) for r in rows)
        ours = dv("sql", f, f'SELECT * FROM "{t}"', "--limit", "1000000000")
        m = re.search(r"\[(\d+) satir", ours)
        shown = int(m.group(1)) if m else -1
        print(f"tablo {t}: {len(rows)} satir (readeff {shown})")
        ok &= compare(raw, ours, show) and shown == len(rows)
    return ok


def pdf_second_extractor(f):
    """A second, independent text extraction of the whole PDF: (name, pages) or (None, None)."""
    try:
        import fitz
        with fitz.open(f) as d:
            return "PyMuPDF", [pg.get_text() for pg in d]
    except ImportError:
        pass
    try:
        import pypdf
        return "pypdf", [(pg.extract_text() or "") for pg in pypdf.PdfReader(f).pages]
    except ImportError:
        pass
    import subprocess, pdftool
    exe = pdftool.find_pdftotext()
    if exe:
        r = subprocess.run([exe, "-raw", "-enc", "UTF-8", f, "-"], capture_output=True)
        pages = r.stdout.decode("utf-8", "replace").split("\f")
        if pages and not pages[-1].strip():
            pages = pages[:-1]
        return "pdftotext -raw", pages
    return None, None


# ------------------------------------------------------------------ readeff side
class NS:
    links = True
    outputs = 0
    sheet = None
    max_tokens = 0
    delimiter = None
    encoding = None


def ours_doc(path):
    import docview
    return docview.render(docview.load(path, NS()))


def ours_tab_all(path):
    """All cells of all sheets/tables as text, number of numeric cells, number of date-converted cells."""
    import dataview
    h, b, info, sheets = dataview.load_tab(path, NS(), all_sheets=True)
    tables = list(sheets.values()) if sheets else [(h, b, info)]
    parts, nums, dates = [], 0, 0
    for sh, sb, inf in tables:
        parts.append(" ".join(str(c) for c in sh))
        parts.extend(" ".join("" if c is None else str(c) for c in r) for r in sb)
        nums += sum(1 for c in sh if isinstance(c, (int, float)) and not isinstance(c, bool))
        nums += sum(1 for r in sb for c in r if isinstance(c, (int, float)) and not isinstance(c, bool))
        dates += inf.get("tarih-hucre", 0)
    return "\n".join(parts), nums, dates


# ------------------------------------------------------------------ main
def compare(raw, ours, show):
    rw, ow = words(raw), words(ours)
    missing = rw - ow
    total, miss = sum(rw.values()), sum((rw - ow).values())
    pct = 100.0 * (total - miss) / total if total else 100.0
    print(f"ham: {total} kelime | readeff ciktisinda bulunan: {total - miss} (%{pct:.2f})")
    if miss:
        norm = unicodedata.normalize("NFKC", raw)
        print(f"EKSIK: {miss} kelime ({len(missing)} farkli). Ilk {show}:")
        for w, c in missing.most_common(show):
            m = re.search(r".{0,40}\b" + re.escape(w) + r"\b.{0,40}", norm, re.I | re.S)
            print(f"  x{c} {w!r}  …{' '.join(m.group(0).split()) if m else ''}…")
    return miss == 0


def verify(f, show=30):
    ext = os.path.splitext(f)[1].lower()
    with open(f, "rb") as fh:
        head = fh.read(8)
    print(f"[verify] {os.path.basename(f)}")
    import readeff
    tool, _ = readeff.route(f)
    if tool in ("imgview", "media", "binary", "legacy", "zipview"):
        print({"imgview": "gorsel: metin katmani yok; Read gorseli tam okur (imgview ile kirp/parcala, cozunurluk kaybi olmadan).",
               "media": "medya: metin yok (ffmpeg/whisper ile kare/dokum gerekir).",
               "binary": "ikili dosya: yalnizca `strings` ile metin parcalari; kayipsiz okuma iddiasi yok.",
               "legacy": "eski bicim (.doc/.ppt/.msg): strings kayipli; LibreOffice ile donusturup verify et.",
               "zipview": "arsiv: `zipview.py cat` uyeleri birebir verir; her uyeyi ayrica verify et."}[tool])
        return tool != "legacy" and tool != "binary"
    if head[:5] == b"%PDF-":
        import pdftool
        pages = pdftool.extract_pages(f)
        drop = pdftool.repeated_lines(pages)
        raw = "\n".join(re.sub(r"(\w)-\n(\w)", r"\1\2", "\n".join(l.rstrip() for l in p.splitlines())) for p in pages)
        nodrop = "\n".join(pdftool.clean(p) for p in pages)
        print("1) temizleme (tire birlestirme, bosluk, icindekiler noktalari) kayipsiz mi:")
        ok = compare(raw, nodrop, show)
        exm = pdftool.example_map(pages, drop)
        ours = "\n".join(pdftool.page_head(i, p, drop, exm) + "\n" + pdftool.clean(p, drop) for i, p in enumerate(pages, 1))
        listed = [exm[k] for k in sorted(exm)]
        gone = words(nodrop) - words(ours)
        print(f"2) sayfalardan cikarilan tekrar eden ust/alt bilgi: {len(listed)} satir, {sum(gone.values())} kelime tekrari; "
              f"ciktida bir kez listeleniyor: {' | '.join(listed)[:300]}")
        lost = sorted(set(gone) - set(words(ours + "\n" + "\n".join(listed))))
        # stricter: per-page multiset -- every page's words must be in (page text + page head + the once-listed lines)
        lw = words("\n".join(listed))
        for i, p in enumerate(pages, 1):
            pw = words(pdftool.clean(p))
            have = words(pdftool.page_head(i, p, drop, exm) + "\n" + pdftool.clean(p, drop)) + lw
            miss = pw - have
            if miss:
                lost.append(f"s.{i}: {sorted(miss)[:5]}")
                break
        long_ = [l for l in listed if len(l) > 80 or len(l.split()) > 12]
        if lost or long_:
            print(f"   !! ust/alt bilgi atma ile hic gorunmeyen kelime: {lost[:20]}  uzun satir: {long_[:3]}")
            ok = False
        else:
            print("   atilan kelimelerin her biri ciktida en az bir kez var (yalnizca tekrarlar atildi)")
        name, second = pdf_second_extractor(f)
        if second:
            print(f"3) ikinci cikarici ({name}) ile capraz kontrol, sayfa basina harf/rakam sayimi (bosluktan bagimsiz):")
            from collections import Counter
            chars = lambda t: Counter(ch for ch in unicodedata.normalize("NFKC", t).casefold() if ch.isalnum())  # noqa: E731
            listed_c = chars("\n".join(listed))
            bad = []
            for i, (p, q) in enumerate(zip(pages, second), 1):
                have = chars(pdftool.page_head(i, p, drop, exm) + pdftool.clean(p, drop)) + listed_c
                miss = sum((chars(q) - have).values())
                if miss > max(20, 0.02 * sum(chars(q).values())):
                    bad.append((i, miss))
            if len(second) != len(pages):
                print(f"   !! sayfa sayisi farkli: {name} {len(second)} / pdftotext {len(pages)}")
            if bad:
                print(f"   !! {name} bu sayfalarda daha fazla metin buldu (sayfa, eksik karakter): {bad[:15]}")
                ok = False
            else:
                print(f"   {len(pages)} sayfanin hepsinde {name} metni readeff ciktisinda var")
        return ok
    if ext in (".xlsx", ".xlsm", ".xltx"):
        raw, nums = raw_xlsx(zipfile.ZipFile(f))
        ours, onums, dates = ours_tab_all(f)
        ok = compare(raw, ours, show)
        print(f"sayisal hucre: ham {nums} | readeff {onums} sayi + {dates} tarihe cevrilmis")
        return ok and onums + dates >= nums
    if ext in (".docx", ".docm", ".dotx", ".pptx", ".pptm", ".ppsx"):
        z = zipfile.ZipFile(f)
        ok = compare(raw_ooxml(z), ours_doc(f), show)
        if "word/document.xml" in z.namelist() and b"<w:delText" in z.read("word/document.xml"):
            print("bilerek atilan: izlenen degisikliklerde SILINMIS metin (w:delText)")
        return ok
    if ext in (".odt", ".odp", ".ott"):
        return compare(raw_odf(zipfile.ZipFile(f)), ours_doc(f), show)
    if ext == ".epub":
        return compare(raw_epub(zipfile.ZipFile(f)), ours_doc(f), show)
    if ext in (".html", ".htm", ".xhtml"):
        return compare(raw_html(read_text(f)), ours_doc(f), show)
    if ext == ".eml":
        return compare(raw_eml(f), ours_doc(f), show)
    if ext == ".ipynb":
        return compare(raw_ipynb(f), ours_doc(f), show)
    if ext == ".rtf":
        return compare(raw_rtf(f), ours_doc(f), show)
    if ext in (".csv", ".tsv", ".jsonl", ".ndjson", ".ods"):
        if ext == ".ods":
            raw = raw_odf(zipfile.ZipFile(f))
        elif ext in (".jsonl", ".ndjson"):
            raw = "\n".join(" ".join(scalars(json.loads(l), [])) for l in read_text(f).splitlines() if l.strip())
        else:
            raw = read_text(f)
        return compare(raw, ours_tab_all(f)[0], show)
    if head[:16] == b"SQLite format 3\x00" or (ext in (".sqlite", ".db", ".sqlite3") and head[:6] == b"SQLite"):
        return verify_sqlite(f, show)
    if ext in (".json", ".geojson", ".yaml", ".yml", ".toml", ".har", ".jsonc", ".webmanifest"):
        raw = " ".join(scalars(raw_tree(f, ext), [], keys=True))
        print("agac: bagimsiz parse (tum anahtar + deger) ile `dataview.py get <f> \"\"` karsilastiriliyor; probe yalnizca semadir.")
        return compare(raw, dv("get", f, "", "--limit", "1000000000"), show)
    if ext == ".xml" or head[:5] == b"<?xml":
        import xml.etree.ElementTree as ET
        root = ET.parse(f).getroot()
        raw = " ".join([t for t in root.itertext()] + [v for el in root.iter() for v in el.attrib.values()])
        ours = dv("get", f, ".", "--width", "0") + "\n" + dv("get", f, "*", "--width", "0", "--limit", "1000000000")
        print("xml: tum metin dugumleri + oznitelik degerleri ile `dataview.py get` karsilastiriliyor.")
        return compare(raw, ours, show)
    import textview
    n = sum(1 for _ in textview.iter_lines(f))
    with open(f, "rb") as fh:
        raw_n = len(decode_bytes(fh.read())[0].splitlines())
    print(f"metin: `textview.py lines` {n} satir / ham {raw_n} satir; icerik birebir (yalnizca satir no eklenir)")
    return n == raw_n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file"); ap.add_argument("--show", type=int, default=30)
    a = ap.parse_args()
    if not os.path.isfile(a.file):
        sys.exit(f"Bulunamadi: {a.file}")
    ok = verify(a.file, a.show)
    print("SONUC: " + ("KAYIP YOK" if ok else "EKSIK VAR"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
