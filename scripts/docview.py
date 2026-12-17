#!/usr/bin/env python3
"""Token-friendly reader for documents. Stdlib only.
Formats: docx/docm/dotx, pptx/pptm, odt, odp, epub, html/htm/xhtml, rtf, eml, ipynb

  probe <file>                       stats + outline (headings / slide titles / cells) with indexes and sizes
  text  <file> [-r 3-7] [-s REGEX]   markdown text; -r = unit range (block/slide/chapter/cell), -s = section by heading
  find  <file> REGEX [-C 0]          matching blocks with indexes
  media <file> <newdir>              extract embedded images (docx/pptx/odt/epub) for visual reading
Options: --outputs N (ipynb: chars kept per output, default 300, 0 = all), --links (keep URLs), --max-tokens N
Nothing is dropped silently: headers/footers, footnotes, comments, text boxes, chart values, SmartArt text,
quoted e-mail history, forwarded messages and text attachments are all included; `readeff.py verify` checks it.
"""
import argparse, json, os, re, sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import emit, est_tokens, human, md_table, parse_range, read_text, decode_bytes, add_common_args, compress, record, ranges_of, run as _run, collapse_runs, lazy  # noqa: E402
email, policy = lazy("email"), lazy("email.policy")       # .eml only
zipfile, ET = lazy("zipfile"), lazy("xml.etree.ElementTree")   # office/epub only, not html/txt

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
TX = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
TB = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
DR = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
OF = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
SV = "{urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0}"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
DGM = "{http://schemas.openxmlformats.org/drawingml/2006/diagram}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"


def iter_nofb(el):
    """Descendants of el, skipping mc:Fallback copies (they duplicate the mc:Choice content)."""
    for ch in el:
        if ch.tag == MC + "Fallback":
            continue
        yield ch
        yield from iter_nofb(ch)


def chart_block(z, part):
    """Chart part -> ('table', 0, 'Grafik: ...' + series x categories table) so chart numbers are not lost."""
    try:
        root = ET.fromstring(z.read(part))
    except Exception:
        return ("img", 0, "grafik (okunamadi)")
    title = " ".join(t.text or "" for t in root.iter(A + "t") if t.text and t.text.strip())[:120]
    series, cats = [], []

    def pts(el):
        return {int(p.get("idx", i)): (p.findtext(C + "v") or "") for i, p in enumerate(el.iter(C + "pt"))} if el is not None else {}
    for ser in root.iter(C + "ser"):
        tx = ser.find(C + "tx")
        name = " ".join(v.text or "" for v in tx.iter(C + "v")) if tx is not None else ""
        name = name or " ".join(t.text or "" for t in tx.iter(A + "t")) if tx is not None else name
        cat = pts(ser.find(C + "cat") if ser.find(C + "cat") is not None else ser.find(C + "xVal"))
        val = pts(ser.find(C + "val") if ser.find(C + "val") is not None else ser.find(C + "yVal"))
        series.append((name or f"seri{len(series)+1}", cat, val))
        if len(cat) > len(cats):
            cats = [cat.get(i, "") for i in range(max(cat) + 1)] if cat else cats
    if not series:
        return ("img", 0, f"grafik{': ' + title if title else ''} (seri verisi yok)")
    n = max([len(cats)] + [max(v) + 1 for _, _, v in series if v])
    rows = [["kategori"] + [s[0] for s in series]]
    for i in range(n):
        rows.append([cats[i] if i < len(cats) else i + 1] + [s[2].get(i, "") for s in series])
    return ("table", 0, f"Grafik{': ' + title if title else ''}\n\n" + md_table(rows))


def diagram_text(z, part):
    try:
        return [t.text.strip() for t in ET.fromstring(z.read(part)).iter(A + "t") if t.text and t.text.strip()]
    except Exception:
        return []


def graphic_extras(z, el, relmap):
    """Charts and SmartArt inside a drawing/graphicFrame -> blocks."""
    out = []
    for ch in el.iter(C + "chart"):
        tgt = relmap.get(ch.get(R + "id"))
        if tgt and tgt in z.namelist():
            out.append(chart_block(z, tgt))
    for ri in el.iter(DGM + "relIds"):
        tgt = relmap.get(ri.get(R + "dm"))
        if tgt and tgt in z.namelist():
            txt = diagram_text(z, tgt)
            if txt:
                out.append(("li", 0, "SmartArt: " + " | ".join(txt)))
    return out


class Doc:
    def __init__(self, unit_name="blok"):
        self.unit_name = unit_name   # blok | slayt | bolum | hucre
        self.units = []              # [{"title": str, "blocks": [(kind, lvl, text)]}]
        self.meta = {}
        self.notes = []

    def unit(self, title=None):
        self.units.append({"title": title, "blocks": []})
        return self.units[-1]["blocks"]


def clean_ws(s):
    return re.sub(r"[ \t\u00a0]+", " ", s).strip()


# ---------------------------------------------------------------- DOCX
def docx_par_text(p):
    out = []
    for el in iter_nofb(p):
        t = el.tag
        if t == W + "p":                     # nested paragraph (text box / shape text)
            out.append(" ⏎ ")
        elif t == W + "t":
            out.append(el.text or "")
        elif t == W + "tab":
            out.append("\t")
        elif t in (W + "br", W + "cr"):
            out.append(" ⏎ ")
        elif t == W + "footnoteReference":
            out.append(f"[^{el.get(W + 'id')}]")
        elif t == W + "noBreakHyphen":
            out.append("-")
    return clean_ws("".join(out))


def office_meta(z):
    m = {}
    for part in ("docProps/core.xml", "docProps/app.xml"):
        if part in z.namelist():
            for el in ET.fromstring(z.read(part)):
                tag = el.tag.split("}")[-1]
                if tag in ("title", "creator", "lastModifiedBy", "modified", "Pages", "Words", "Slides") and (el.text or "").strip():
                    m[tag] = el.text.strip()
    return m


def read_docx(path):
    z = zipfile.ZipFile(path)
    d = Doc("blok")
    styles = {}
    if "word/styles.xml" in z.namelist():
        for s in ET.fromstring(z.read("word/styles.xml")).iter(W + "style"):
            sid = s.get(W + "styleId")
            nm = s.find(W + "name")
            name = (nm.get(W + "val") if nm is not None else sid or "").lower()
            ol = s.find(f"{W}pPr/{W}outlineLvl")
            lvl = None
            m = re.search(r"(heading|başlık|baslik)\s*(\d)", name)
            if m:
                lvl = int(m.group(2))
            elif name in ("title", "konu başlığı", "başlık"):
                lvl = 1
            elif ol is not None and int(ol.get(W + "val")) < 9:
                lvl = int(ol.get(W + "val")) + 1
            styles[sid] = lvl
    blocks = d.unit()
    docxml = z.read("word/document.xml")
    body = ET.fromstring(docxml).find(W + "body")
    cnt = {"img": 0, "tbl": 0, "chart": 0}
    drel = rels(z, "word/document.xml")

    def walk(parent):
        for el in parent:
            if el.tag == W + "p":
                ppr = el.find(W + "pPr")
                lvl = li = None
                if ppr is not None:
                    ps = ppr.find(W + "pStyle")
                    if ps is not None:
                        lvl = styles.get(ps.get(W + "val"))
                    ol = ppr.find(W + "outlineLvl")
                    if ol is not None and lvl is None and int(ol.get(W + "val")) < 9:
                        lvl = int(ol.get(W + "val")) + 1
                    np_ = ppr.find(W + "numPr")
                    if np_ is not None:
                        il = np_.find(W + "ilvl")
                        li = int(il.get(W + "val")) if il is not None else 0
                extras = graphic_extras(z, el, drel)
                cnt["chart"] += sum(1 for b in extras if b[0] == "table")
                if not extras:
                    for dp in iter_nofb(el):
                        if dp.tag == WP + "docPr":
                            cnt["img"] += 1
                            blocks.append(("img", 0, dp.get("descr") or dp.get("title") or dp.get("name") or ""))
                blocks.extend(extras)
                txt = docx_par_text(el)
                if not txt:
                    continue
                if lvl:
                    blocks.append(("h", min(lvl, 6), txt))
                elif li is not None:
                    blocks.append(("li", li, txt))
                else:
                    blocks.append(("p", 0, txt))
            elif el.tag == W + "tbl":
                cnt["tbl"] += 1
                rows = []
                for tr in el.iter(W + "tr"):
                    rows.append([" / ".join(filter(None, (docx_par_text(p) for p in tc.iter(W + "p"))))
                                 for tc in tr.findall(W + "tc")])
                if rows:
                    blocks.append(("table", 0, md_table(rows)))
            elif el.tag == W + "sdt":
                c = el.find(W + "sdtContent")
                if c is not None:
                    walk(c)
            elif el.tag == MC + "AlternateContent":
                c = el.find(MC + "Choice")
                if c is not None:
                    walk(c)
            elif el.tag != W + "sectPr" and len(el):
                walk(el)                     # customXml, smartTag, ins/moveTo ... never drop unknown containers
    walk(body)
    hf = []
    for part in sorted(n for n in z.namelist() if re.match(r"word/(header|footer)\d*\.xml$", n)):
        for p in ET.fromstring(z.read(part)).iter(W + "p"):
            t = docx_par_text(p)
            if t and t not in hf:
                hf.append(t)
    if hf:
        blocks.append(("h", 2, "Ust/alt bilgi")); blocks.extend(("li", 0, t) for t in hf)
    for part, label in (("word/footnotes.xml", "Dipnotlar"), ("word/endnotes.xml", "Sonnotlar")):
        if part in z.namelist():
            notes = []
            for fn in ET.fromstring(z.read(part)):
                fid = fn.get(W + "id")
                if fid and fid.lstrip("-").isdigit() and int(fid) > 0:
                    t = " ".join(filter(None, (docx_par_text(p) for p in fn.iter(W + "p"))))
                    if t:
                        notes.append(("li", 0, f"[^{fid}] {t}"))
            if notes:
                blocks.append(("h", 2, label)); blocks.extend(notes)
    if "word/comments.xml" in z.namelist():
        cs = []
        for c in ET.fromstring(z.read("word/comments.xml")):
            t = " ".join(filter(None, (docx_par_text(p) for p in c.iter(W + "p"))))
            if t:
                cs.append(("li", 0, f"{c.get(W + 'author', '?')}: {t}"))
        if cs:
            blocks.append(("h", 2, "Yorumlar")); blocks.extend(cs)
    d.meta.update(office_meta(z))
    d.notes.append(f"tablo={cnt['tbl']} gorsel={cnt['img']} grafik={cnt['chart']} "
                   f"izlenen-silme={'var (silinen metin gosterilmez)' if b'<w:del ' in docxml else 'yok'}")
    return d


# ---------------------------------------------------------------- PPTX
def rels(z, part):
    d, f = os.path.split(part)
    rp = f"{d}/_rels/{f}.rels"
    res = {}
    if rp in z.namelist():
        for r in ET.fromstring(z.read(rp)):
            if r.get("TargetMode") == "External":
                continue
            res[r.get("Id")] = os.path.normpath(os.path.join(d, r.get("Target"))).replace("\\", "/")
    return res


def a_par_text(p):
    out = []
    for el in p.iter():
        if el.tag == A + "t":
            out.append(el.text or "")
        elif el.tag == A + "br":
            out.append(" ⏎ ")
    return clean_ws("".join(out))


def read_pptx(path):
    z = zipfile.ZipFile(path)
    d = Doc("slayt")
    pres = "ppt/presentation.xml"
    prels = rels(z, pres)
    order = [prels[s.get(R + "id")] for s in ET.fromstring(z.read(pres)).iter(P + "sldId") if s.get(R + "id") in prels]
    cnt = {"img": 0, "chart": 0, "tbl": 0}
    for sp in order:
        root = ET.fromstring(z.read(sp))
        srel = rels(z, sp)
        state = {"title": None}
        blocks = []

        def walk(tree):
            for el in tree:
                tag = el.tag
                if tag == P + "sp":
                    ph = el.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
                    phtype = ph.get("type") if ph is not None else None
                    if phtype in ("sldNum", "dt"):
                        continue
                    paras = []
                    for p in el.iter(A + "p"):
                        t = a_par_text(p)
                        if t:
                            ppr = p.find(A + "pPr")
                            paras.append((int(ppr.get("lvl", 0)) if ppr is not None else 0, t))
                    if not paras:
                        continue
                    if phtype in ("title", "ctrTitle") and state["title"] is None:
                        state["title"] = " ".join(t for _, t in paras)
                    else:
                        blocks.extend(("li", lvl, t) for lvl, t in paras)
                elif tag == P + "graphicFrame":
                    tbl = el.find(f".//{A}tbl")
                    if tbl is not None:
                        cnt["tbl"] += 1
                        rows = [[" ".join(filter(None, (a_par_text(p) for p in tc.iter(A + "p")))) for tc in tr.findall(A + "tc")]
                                for tr in tbl.findall(A + "tr")]
                        blocks.append(("table", 0, md_table(rows)))
                    else:
                        extras = graphic_extras(z, el, srel)
                        cnt["chart"] += sum(1 for b in extras if b[0] == "table")
                        blocks.extend(extras)
                elif tag == MC + "AlternateContent":
                    c = el.find(MC + "Choice")
                    if c is not None:
                        walk(c)
                elif tag == P + "pic":
                    cnt["img"] += 1
                    c = el.find(f"{P}nvPicPr/{P}cNvPr")
                    blocks.append(("img", 0, (c.get("descr") or c.get("name") or "") if c is not None else ""))
                elif tag == P + "grpSp":
                    walk(el)
        tree = root.find(f"{P}cSld/{P}spTree")
        if tree is not None:
            walk(tree)
        for tgt in rels(z, sp).values():
            if "notesSlide" in tgt and tgt in z.namelist():
                nt = []
                for s in ET.fromstring(z.read(tgt)).iter(P + "sp"):
                    ph = s.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
                    if ph is not None and ph.get("type") == "body":
                        nt += [a_par_text(p) for p in s.iter(A + "p")]
                nt = " ".join(filter(None, nt))
                if nt:
                    blocks.append(("note", 0, nt))
        d.units.append({"title": state["title"] or "(basliksiz)", "blocks": blocks})
    d.meta.update(office_meta(z))
    d.notes.append(f"tablo={cnt['tbl']} gorsel={cnt['img']} grafik={cnt['chart']}")
    return d


# ---------------------------------------------------------------- ODF
def odf_text(el):
    out = []

    def rec(e):
        if e.text:
            out.append(e.text)
        for c in e:
            t = c.tag
            if t == TX + "s":
                out.append(" " * int(c.get(TX + "c", 1)))
            elif t == TX + "tab":
                out.append("\t")
            elif t == TX + "line-break":
                out.append(" ⏎ ")
            elif t == TX + "note":
                body = c.find(TX + "note-body")
                if body is not None:
                    out.append(" [dipnot: " + " ".join(odf_text(p) for p in body) + "]")
            else:
                rec(c)
            if c.tail:
                out.append(c.tail)
    rec(el)
    return clean_ws("".join(out))


def read_odf(path):
    z = zipfile.ZipFile(path)
    body = ET.fromstring(z.read("content.xml")).find(OF + "body")
    pres = body.find(OF + "presentation")
    if pres is not None:
        d = Doc("slayt")
        for pg in pres.iter(DR + "page"):
            paras = [x for x in (odf_text(p) for p in pg.iter(TX + "p")) if x]
            d.units.append({"title": paras[0] if paras else pg.get(DR + "name"), "blocks": [("li", 0, p) for p in paras[1:]]})
        return d
    d = Doc("blok")
    blocks = d.unit()
    textroot = body.find(OF + "text")

    def walk(parent, list_lvl=None):
        for el in parent:
            t = el.tag
            if t == TX + "h":
                s = odf_text(el)
                if s:
                    blocks.append(("h", min(int(el.get(TX + "outline-level", 1)), 6), s))
            elif t == TX + "p":
                for fr in el.iter(DR + "frame"):
                    tt = fr.find(SV + "title")
                    if tt is None:
                        tt = fr.find(SV + "desc")
                    blocks.append(("img", 0, (tt.text if tt is not None else fr.get(DR + "name")) or ""))
                s = odf_text(el)
                if s:
                    blocks.append(("li", list_lvl, s) if list_lvl is not None else ("p", 0, s))
            elif t == TX + "list":
                for it in el.findall(TX + "list-item"):
                    walk(it, 0 if list_lvl is None else list_lvl + 1)
            elif t == TB + "table":
                rows = [[" / ".join(filter(None, (odf_text(p) for p in c.iter(TX + "p")))) for c in r.findall(TB + "table-cell")]
                        for r in el.iter(TB + "table-row")]
                if rows:
                    blocks.append(("table", 0, md_table(rows)))
            elif t in (TX + "section", TX + "list-item"):
                walk(el, list_lvl)
    walk(textroot if textroot is not None else body)
    return d


# ---------------------------------------------------------------- HTML
BLOCK_TAGS = {"p", "div", "section", "article", "main", "header", "footer", "aside", "blockquote", "li", "dt", "dd",
              "pre", "h1", "h2", "h3", "h4", "h5", "h6", "figcaption", "caption", "address", "form", "nav", "ul", "ol",
              "dl", "hr", "br", "figure", "summary", "details"}
SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "head", "iframe", "object", "canvas", "math"}


class H2B(HTMLParser):
    def __init__(self, links=False):
        super().__init__(convert_charrefs=True)
        self.blocks, self.cur, self.kind = [], [], ("p", 0)
        self.skip = 0
        self.tables = []
        self.pre = 0
        self.list_depth = 0
        self.title = None
        self._in_title = False
        self.links = links
        self.href = None

    def flush(self):
        txt = "".join(self.cur)
        txt = txt.strip("\n") if self.pre else re.sub(r"\s+", " ", txt).strip()
        if txt:
            self.blocks.append((self.kind[0], self.kind[1], txt))
        self.cur = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "table":
            if not self.tables:
                self.flush()
            self.tables.append({"rows": [], "row": None, "cell": None})
            return
        if self.tables:
            T = self.tables[-1]
            if tag == "tr":
                T["row"] = []
            elif tag in ("td", "th"):
                T["cell"] = []
            elif tag == "br" and T["cell"] is not None:
                T["cell"].append(" ")
            elif tag == "img" and T["cell"] is not None:
                T["cell"].append(f"[gorsel: {a.get('alt', '')}]")
            return
        if tag in ("ul", "ol"):
            self.list_depth += 1
        if tag in BLOCK_TAGS:
            self.flush()
            if tag[0] == "h" and len(tag) == 2 and tag[1].isdigit():
                self.kind = ("h", int(tag[1]))
            elif tag == "li":
                self.kind = ("li", max(self.list_depth - 1, 0))
            elif tag == "pre":
                self.pre += 1; self.kind = ("pre", 0)
            elif tag == "blockquote":
                self.kind = ("quote", 0)
            elif tag == "hr":
                self.blocks.append(("hr", 0, "---"))
            else:
                self.kind = ("p", 0)
        if tag == "img":
            self.flush()
            self.blocks.append(("img", 0, a.get("alt") or a.get("title") or ""))
        if tag == "a" and self.links:
            self.href = a.get("href")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if self.tables:
            T = self.tables[-1]
            if tag in ("td", "th") and T["cell"] is not None and T["row"] is not None:
                T["row"].append(clean_ws("".join(T["cell"]))); T["cell"] = None
            elif tag == "tr" and T["row"] is not None:
                if any(T["row"]):
                    T["rows"].append(T["row"])
                T["row"] = None
            elif tag == "table":
                done = self.tables.pop()
                if self.tables and self.tables[-1]["cell"] is not None:
                    self.tables[-1]["cell"].append(" ; ".join(" / ".join(r) for r in done["rows"]))
                elif done["rows"]:
                    self.blocks.append(("table", 0, md_table(done["rows"])))
            return
        if tag == "a" and self.links and self.href and not self.href.startswith(("#", "javascript")):
            self.cur.append(f" <{self.href}>")
            self.href = None
        if tag in ("ul", "ol"):
            self.list_depth = max(0, self.list_depth - 1)
        if tag in BLOCK_TAGS:
            self.flush()
            if tag == "pre":
                self.pre = max(0, self.pre - 1)
            self.kind = ("p", 0)

    def handle_data(self, data):
        if self._in_title and not self.title:
            self.title = data.strip()
        if self.skip:
            return
        if self.tables:
            T = self.tables[-1]
            if T["cell"] is not None:
                T["cell"].append(data)
            return
        self.cur.append(data)

    def close(self):
        super().close()
        self.flush()


def html_blocks(text, links=False):
    p = H2B(links)
    p.feed(text)
    p.close()
    return p.blocks, p.title


def read_html(path, links=False):
    d = Doc("blok")
    blocks, title = html_blocks(read_text(path), links)
    if title:
        blocks = [("p", 0, f"Sayfa basligi (title): {title}")] + blocks
    d.units.append({"title": title, "blocks": blocks})
    if title:
        d.meta["title"] = title
    return d


# ---------------------------------------------------------------- EPUB
def read_epub(path, links=False):
    z = zipfile.ZipFile(path)
    cont = ET.fromstring(z.read("META-INF/container.xml"))
    opf = next(el.get("full-path") for el in cont.iter() if el.tag.endswith("rootfile"))
    base = os.path.dirname(opf)
    root = ET.fromstring(z.read(opf))
    man = {el.get("id"): (el.get("href"), el.get("media-type")) for el in root.iter() if el.tag.endswith("}item")}
    d = Doc("bolum")
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag in ("title", "creator", "language", "date") and el.text and tag not in d.meta:
            d.meta[tag] = el.text.strip()
    for el in root.iter():
        if el.tag.endswith("}itemref"):
            href, mt = man.get(el.get("idref"), (None, None))
            if not href or "html" not in (mt or ""):
                continue
            fp = (base + "/" + href if base else href).replace("%20", " ")
            try:
                txt, _ = decode_bytes(z.read(fp))
            except KeyError:
                continue
            blocks, title = html_blocks(txt, links)
            if blocks:
                h = next((t for k, l, t in blocks if k == "h"), None)
                d.units.append({"title": h or title or href, "blocks": blocks})
    return d


# ---------------------------------------------------------------- RTF
RTF_DEST = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "objdata", "themedata", "colorschememapping", "latentstyles", "datastore", "listtable",
            "listoverridetable", "rsidtbl", "generator", "xmlnstbl", "mmathPr", "filetbl", "revtbl", "pgdsctbl"}
RTF_TOK = re.compile(r"\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|[\r\n]+|(.)", re.S)


CHARSET_CP = {0: "cp1252", 162: "cp1254", 161: "cp1253", 204: "cp1251", 238: "cp1250", 186: "cp1257", 177: "cp1255",
              178: "cp1256", 222: "cp874", 163: "cp1258", 128: "cp932", 134: "gbk", 129: "cp949", 136: "cp950"}


def rtf_to_text(s):
    m = re.search(r"\\ansicpg(\d+)", s)
    enc = f"cp{m.group(1)}" if m else "cp1252"
    fonts = {}
    for fm in re.finditer(r"\\f(\d+)[^;{}]*?\\fcharset(\d+)", s[:200000]):
        fonts.setdefault(fm.group(1), CHARSET_CP.get(int(fm.group(2)), enc))
    dm = re.search(r"\\deff(\d+)", s)
    font_enc = fonts.get(dm.group(1), enc) if dm else enc
    out, stack, ignorable, ucskip, curskip = [], [], False, 1, 0
    for mt in RTF_TOK.finditer(s):
        word, arg, hexc, char, brace, tchar = mt.groups()
        if brace:
            curskip = 0
            if brace == "{":
                stack.append((ucskip, ignorable, font_enc))
            elif stack:
                ucskip, ignorable, font_enc = stack.pop()
        elif char:
            curskip = 0
            if char == "*":
                ignorable = True
            elif not ignorable:
                out.append({"~": "\u00a0", "\n": "\n", "\r": "\n"}.get(char, char if char in "{}\\" else ""))
        elif word:
            curskip = 0
            if word in RTF_DEST:
                ignorable = True
            elif ignorable:
                pass
            elif word in ("par", "line", "sect", "page", "row"):
                out.append("\n")
            elif word == "tab":
                out.append("\t")
            elif word == "cell":
                out.append(" | ")
            elif word == "f" and arg is not None:
                font_enc = fonts.get(arg, enc)
            elif word == "uc":
                ucskip = int(arg or 1)
            elif word == "u":
                c = int(arg or 0)
                out.append(chr(c + 65536 if c < 0 else c))
                curskip = ucskip
            else:
                out.append({"emdash": "—", "endash": "–", "bullet": "•", "lquote": "‘", "rquote": "’",
                            "ldblquote": "“", "rdblquote": "”"}.get(word, ""))
        elif hexc:
            if curskip > 0:
                curskip -= 1
            elif not ignorable:
                out.append(bytes([int(hexc, 16)]).decode(font_enc, "replace"))
        elif tchar:
            if curskip > 0:
                curskip -= 1
            elif not ignorable:
                out.append(tchar)
    return "".join(out)


def read_rtf(path):
    d = Doc("blok")
    txt = rtf_to_text(read_text(path))
    d.units.append({"title": None, "blocks": [("p", 0, clean_ws(l)) for l in txt.split("\n") if clean_ws(l)]})
    return d


# ---------------------------------------------------------------- EML
def read_eml(path, links=False):
    with open(path, "rb") as f:
        msg = email.message_from_binary_file(f, policy=policy.default)
    d = Doc("blok")
    for h in ("From", "To", "Cc", "Date", "Subject"):
        if msg[h]:
            d.meta[h] = str(msg[h])
    blocks = d.unit("E-posta")
    for h, lab in (("From", "Kimden"), ("To", "Kime"), ("Cc", "Bilgi"), ("Date", "Tarih"), ("Subject", "Konu")):
        if msg[h]:
            blocks.append(("p", 0, f"{lab}: {msg[h]}"))
    eml_body(msg, blocks, d, links)
    att = []
    for part in msg.iter_attachments():
        ct = part.get_content_type()
        if ct == "message/rfc822":
            inner = part.get_payload()[0] if isinstance(part.get_payload(), list) else part.get_payload()
            blocks.append(("h", 2, f"Iletilen ileti: {inner.get('Subject', '')} ({inner.get('From', '')} -> {inner.get('To', '')}, {inner.get('Date', '')})"))
            eml_body(inner, blocks, d, links)
            continue
        data = part.get_payload(decode=True) or b""
        att.append((part.get_filename(), ct, len(data)))
        if ct.startswith("text/") and len(data) <= 20000:
            txt = decode_bytes(data)[0]
            blocks.append(("h", 3, f"Ek icerigi: {part.get_filename()}"))
            if ct == "text/html":
                blocks.extend(html_blocks(txt, links)[0])
            else:
                blocks.append(("pre", 0, "```\n" + txt.strip() + "\n```"))
    if att:
        blocks.append(("h", 2, "Ekler"))
        blocks.extend(("li", 0, f"{n} ({t}, {human(s)})") for n, t, s in att)
        d.notes.append("ekleri kaydetmek icin: docview.py media <eml> <bos-klasor>")
    return d


def eml_body(msg, blocks, d, links):
    body = msg.get_body(preferencelist=("plain", "html"))
    if body is None:
        return
    content = body.get_content()
    if body.get_content_subtype() == "html":
        blocks.extend(html_blocks(content, links)[0])
        return
    quoted = 0
    for para in re.split(r"\n\s*\n", content):
        ls = [l for l in para.splitlines() if l.strip()]
        if not ls:
            continue
        if all(l.lstrip().startswith(">") for l in ls):
            quoted += len(ls)
            blocks.append(("quote", 0, clean_ws(" ".join(re.sub(r"^\s*(>\s?)+", "", l) for l in ls))))
        else:
            blocks.append(("p", 0, clean_ws(" ".join(ls))))
    if quoted:
        d.notes.append(f"alinti gecmisi: {quoted} satir ('>' bloklari olarak dahil)")


# ---------------------------------------------------------------- IPYNB
def read_ipynb(path, outlen=300):
    nb = json.loads(read_text(path))
    lang = (nb.get("metadata", {}).get("kernelspec", {}) or {}).get("language", "python")
    d = Doc("hucre")
    img_out = big_out = 0
    for c in nb.get("cells", []):
        src = c.get("source", [])
        src = "".join(src) if isinstance(src, list) else src
        ct = c.get("cell_type")
        blocks, title = [], None
        if ct == "markdown":
            for line in src.splitlines():
                m = re.match(r"^(#{1,6})\s+(.*)", line)
                if m:
                    blocks.append(("h", len(m.group(1)), m.group(2).strip()))
                    title = title or m.group(2).strip()
                elif line.strip():
                    blocks.append(("p", 0, line.rstrip()))
        elif ct == "code":
            blocks.append(("pre", 0, f"```{lang}\n{src}\n```"))
            title = (src.strip().splitlines() or [""])[0][:60]
            for o in c.get("outputs", []):
                ot, t = o.get("output_type"), ""
                if ot == "stream":
                    t = "".join(o.get("text", []))
                elif ot in ("execute_result", "display_data"):
                    data = o.get("data", {})
                    imgs = [k for k in data if k.startswith("image/")]
                    if imgs:
                        img_out += 1
                        blocks.append(("img", 0, f"cikti gorseli {imgs[0]} ({human(len(str(data[imgs[0]])))})"))
                    tp = data.get("text/plain") or data.get("text/markdown") or data.get("application/json") or ""
                    if not tp and data.get("text/html"):
                        h = data["text/html"]
                        tp = "\n".join(b[2] for b in html_blocks("".join(h) if isinstance(h, list) else h, False)[0])
                    t = "".join(tp) if isinstance(tp, list) else (tp if isinstance(tp, str) else json.dumps(tp, ensure_ascii=False))
                elif ot == "error":
                    t = f"{o.get('ename')}: {o.get('evalue')}"
                if t.strip():
                    if outlen and len(t) > outlen:
                        big_out += 1
                        t = t[:outlen] + f" … [+{len(t)-outlen} karakter; --outputs ile artir]"
                    blocks.append(("out", 0, t.rstrip()))
        else:
            blocks.append(("p", 0, src))
        d.units.append({"title": f"[{ct}] {title or ''}".strip(), "blocks": blocks})
    d.notes.append(f"gorsel cikti={img_out} kirpilan uzun cikti={big_out}")
    return d


# ---------------------------------------------------------------- dispatch / render
def load(path, a):
    ext = os.path.splitext(path)[1].lower()
    links = getattr(a, "links", False)
    if ext in (".docx", ".docm", ".dotx", ".dotm"):
        return read_docx(path)
    if ext in (".pptx", ".pptm", ".ppsx", ".potx"):
        return read_pptx(path)
    if ext in (".odt", ".odp", ".ott", ".otp"):
        return read_odf(path)
    if ext == ".epub":
        return read_epub(path, links)
    if ext in (".html", ".htm", ".xhtml", ".shtml"):
        return read_html(path, links)
    if ext == ".rtf":
        return read_rtf(path)
    if ext == ".eml":
        return read_eml(path, links)
    if ext == ".ipynb":
        return read_ipynb(path, getattr(a, "outputs", 300))
    if ext in (".doc", ".ppt", ".msg", ".pages", ".key", ".wpd"):
        sys.exit(f"{ext}: eski/kapali ikili bicim. Secenekler: LibreOffice ile donustur "
                 f"(soffice --headless --convert-to docx|pptx <dosya>); .msg icin `python -m pip install --user extract-msg`; "
                 f"hizli bakis: textview.py strings <dosya>")
    sys.exit(f"docview desteklemiyor: {ext}")


def render_block(k, l, t):
    if k == "h":
        return "#" * l + " " + t
    if k == "li":
        return "  " * (l or 0) + "- " + t
    if k == "img":
        return f"[gorsel{': ' + t if t else ''}]"
    if k == "note":
        return f"> Konusmaci notu: {t}"
    if k == "quote":
        return "> " + t
    if k == "out":
        return "```text\n" + t + "\n```"
    return t


def flat(doc):
    res, g = [], 0
    for ui, u in enumerate(doc.units, 1):
        for k, l, t in u["blocks"]:
            g += 1
            res.append((ui, g, k, l, t))
    return res


def render(doc, units=None, blocks=None):
    if blocks is not None:
        return "\n".join(render_block(k, l, t) for (_, g, k, l, t) in flat(doc) if g in blocks).strip()
    out = []
    for ui, u in enumerate(doc.units, 1):
        if units and ui not in units:
            continue
        if doc.unit_name != "blok":
            out.append(f"\n## {doc.unit_name.capitalize()} {ui}: {u['title'] or ''}".rstrip())
        out.extend(render_block(k, l, t) for k, l, t in u["blocks"])
    return "\n".join(out).strip()


def cmd_probe(a):
    doc = load(a.file, a)
    fl = flat(doc)
    full = render(doc)
    n_units = len(doc.units) if doc.unit_name != "blok" else len(fl)
    words = len(re.findall(r"\w+", full))
    print(f"{os.path.basename(a.file)}  {human(os.path.getsize(a.file))}  {doc.unit_name}={n_units}  "
          f"kelime={words}  tam metin ~{est_tokens(full)} token")
    if doc.meta:
        print("Meta: " + "; ".join(f"{k}={v}" for k, v in doc.meta.items()))
    for n in doc.notes:
        print(n)
    print()
    if doc.unit_name != "blok":
        lines = []
        for ui, u in enumerate(doc.units, 1):
            kinds = {k for k, _, _ in u["blocks"]}
            extra = "".join(f" [{x}]" for x, k in (("tablo", "table"), ("gorsel", "img"), ("not", "note"), ("cikti", "out")) if k in kinds)
            size = est_tokens("\n".join(t for _, _, t in u["blocks"]))
            lines.append(f"{ui:>4}. {(u['title'] or '')[:80]}  (~{size} tok){extra}")
        lines = collapse_runs(lines)
        print("\n".join(lines[: a.max_outline]))
        if len(lines) > a.max_outline:
            print(f"... (+{len(lines)-a.max_outline} satir; --max-outline)")
        return
    heads = [(i, g, l, t) for i, (_, g, k, l, t) in enumerate(fl) if k == "h" and l <= a.depth]
    if heads:
        print(f"Basliklar (#blok, derinlik<={a.depth}; boyut = sonraki basliga kadar):")
        lines = []
        for n, (i, g, l, t) in enumerate(heads):
            j = heads[n + 1][0] if n + 1 < len(heads) else len(fl)
            size = est_tokens("\n".join(x[4] for x in fl[i:j]))
            lines.append(f"{'  '*(l-1)}#{g} {t[:90]}  (~{size} tok)")
        lines = collapse_runs(lines)
        print("\n".join(lines[: a.max_outline]))
        if len(lines) > a.max_outline:
            print(f"... (+{len(lines)-a.max_outline} satir; --max-outline)")
    else:
        cand = [(g, t) for (_, g, k, l, t) in fl
                if k in ("li", "p") and (l or 0) == 0 and len(t.split()) <= 7 and len(t) > 2
                and (k == "li" or t.isupper() or re.match(r"^(\d+(\.\d+)*\.?|[IVX]+\.|[A-Z]\.)\s+\S", t))]
        if len(cand) >= 3:
            print(f"Baslik stili yok; baslik adaylari (kisa liste maddeleri / BUYUK harf / numarali; {len(cand)}):")
            for g, t in cand[: a.max_outline]:
                print(f"#{g} {t[:90]}")
            if len(cand) > a.max_outline:
                print(f"... (+{len(cand)-a.max_outline})")
            print("Bolum okuma: text <f> -r <#bas>-<#son>")
        else:
            print("Baslik yok. Ilk bloklar:")
            for (_, g, k, l, t) in fl[:8]:
                print(f"#{g} [{k}] {t[:100]}")
    tbl = [g for (_, g, k, _, _) in fl if k == "table"]
    img = [g for (_, g, k, _, _) in fl if k == "img"]
    if tbl:
        print(f"Tablo bloklari: {compress(tbl)}")
    if img:
        print(f"Gorsel bloklari: {compress(img)}")


def section_blocks(doc, rx):
    fl = flat(doc)
    r = re.compile(rx, re.I)
    sel, i = set(), 0
    while i < len(fl):
        _, g, k, l, t = fl[i]
        if k == "h" and r.search(t):
            sel.add(g)
            j = i + 1
            while j < len(fl) and not (fl[j][2] == "h" and fl[j][3] <= l):
                sel.add(fl[j][1]); j += 1
            i = j
        else:
            i += 1
    return sel


def cmd_text(a):
    doc = load(a.file, a)
    fl = flat(doc)
    if a.section:
        sel = section_blocks(doc, a.section)
        if not sel:
            sys.exit("Bolum bulunamadi; basliklar icin probe kullan.")
        out = render(doc, blocks=sel)
        blocks = sel
    elif a.range:
        unitwise = doc.unit_name != "blok"
        sel = set(parse_range(a.range, len(doc.units) if unitwise else len(fl)))
        out = render(doc, units=sel) if unitwise else render(doc, blocks=sel)
        blocks = {g for ui, g, *_ in fl if ui in sel} if unitwise else sel
    else:
        out = render(doc)
        blocks = {g for _, g, *_ in fl}
    if emit(out, a.max_tokens, hint="-r ile aralik ya da -s ile bolum sec") and "--outputs ile artir]" not in out:
        if doc.unit_name != "blok":
            units = {ui for ui, g, *_ in fl if g in blocks}
            full = {ui for ui in units if all(g in blocks for u2, g, *_ in fl if u2 == ui)}
            record(a.file, doc.unit_name, ranges_of(full), len(doc.units))
        else:
            record(a.file, "blok", ranges_of(blocks), len(fl))


def cmd_find(a):
    doc = load(a.file, a)
    r = re.compile(a.regex, re.I)
    fl = flat(doc)
    hits = 0
    for i, (ui, g, k, l, t) in enumerate(fl):
        if not r.search(t):
            continue
        hits += 1
        loc = f"{doc.unit_name} {ui} / #{g}" if doc.unit_name != "blok" else f"#{g}"
        s = " ⏎ ".join(fl[j][4] for j in range(max(0, i - a.C), min(len(fl), i + a.C + 1)))
        m = r.search(s)
        st = max(0, m.start() - 150) if m else 0
        print(f"[{loc}] [{k}] {'…' if st else ''}{s[st:st+350]}")
        if hits >= a.max_hits:
            print("... (--max-hits)")
            break
    print(f"[toplam {hits} eslesen blok]")


def cmd_media(a):
    if os.path.exists(a.outdir) and os.listdir(a.outdir):
        sys.exit("Hedef klasor bos olmali.")
    if a.file.lower().endswith(".eml"):
        with open(a.file, "rb") as f:
            msg = email.message_from_binary_file(f, policy=policy.default)
        os.makedirs(a.outdir, exist_ok=True)
        n = 0
        for part in msg.walk():
            fn = part.get_filename()
            if not fn or part.is_multipart():
                continue
            n += 1
            dest = os.path.join(a.outdir, f"{n:02d}_" + re.sub(r"[^\w.-]", "_", os.path.basename(fn)))
            with open(dest, "wb") as f:
                f.write(part.get_payload(decode=True) or b"")
            print(f"{dest}  {human(os.path.getsize(dest))}  {part.get_content_type()}")
        print(f"[{n} ek kaydedildi; her biri icin readeff.py <dosya>]")
        return
    if not zipfile.is_zipfile(a.file):
        sys.exit("Bu bicimde gomulu medya yok (zip tabanli degil).")
    os.makedirs(a.outdir, exist_ok=True)
    z = zipfile.ZipFile(a.file)
    n = 0
    for nm in z.namelist():
        if re.search(r"(media|Pictures|images?)/[^/]+\.(png|jpe?g|gif|bmp|emf|wmf|svg|tiff?|webp)$", nm, re.I):
            dest = os.path.join(a.outdir, re.sub(r"[^\w.-]", "_", nm))
            with open(dest, "wb") as f:
                f.write(z.read(nm))
            print(f"{dest}  {human(z.getinfo(nm).file_size)}")
            n += 1
    print(f"[{n} gorsel; once imgview.py probe ile boyut/token bak; emf/wmf Read ile acilmaz]")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("probe", cmd_probe), ("text", cmd_text), ("find", cmd_find)):
        p = sp.add_parser(name); p.add_argument("file")
        if name == "find":
            p.add_argument("regex"); p.add_argument("-C", type=int, default=0); p.add_argument("--max-hits", type=int, default=40)
        if name == "text":
            p.add_argument("-r", "--range"); p.add_argument("-s", "--section")
            add_common_args(p)
        if name == "probe":
            p.add_argument("--depth", type=int, default=3); p.add_argument("--max-outline", type=int, default=60)
        p.add_argument("--outputs", type=int, default=300); p.add_argument("--links", action="store_true")
        p.set_defaults(f=fn)
    p = sp.add_parser("media"); p.add_argument("file"); p.add_argument("outdir"); p.set_defaults(f=cmd_media)
    a = ap.parse_args()
    _run(a.f, a)


if __name__ == "__main__":
    main()
