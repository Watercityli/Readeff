"""Build test fixtures from scratch (stdlib only) so the repo holds no binary files.
Each fixture contains content a careless reader loses: headers/footers, text boxes in mc:AlternateContent,
charts, comments, footnotes, quoted e-mail history, forwarded mail, html-only notebook outputs,
non-UTF-8 bytes at the end of a file, repeated PDF footers, hyphenated line breaks."""
import json, os, struct, zipfile, zlib

W_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"')
P_NS = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"')
S_NS = ('xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
CT = '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'


def rels(items):
    return ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="{i}" Type="x" Target="{t}"/>' for i, t in items) + "</Relationships>")


def chart_xml(title, series):
    """series: [(name, [(category, value), ...])]"""
    sers = ""
    for name, pts in series:
        cats = "".join(f'<c:pt idx="{i}"><c:v>{c}</c:v></c:pt>' for i, (c, _) in enumerate(pts))
        vals = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, (_, v) in enumerate(pts))
        sers += (f'<c:ser><c:tx><c:strRef><c:strCache><c:pt idx="0"><c:v>{name}</c:v></c:pt></c:strCache></c:strRef></c:tx>'
                 f'<c:cat><c:strRef><c:strCache>{cats}</c:strCache></c:strRef></c:cat>'
                 f'<c:val><c:numRef><c:numCache>{vals}</c:numCache></c:numRef></c:val></c:ser>')
    return ('<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><c:chart><c:title><c:tx><c:rich>'
            f'<a:p><a:r><a:t>{title}</a:t></a:r></a:p></c:rich></c:tx></c:title><c:plotArea><c:barChart>{sers}'
            '</c:barChart></c:plotArea></c:chart></c:chartSpace>')


def wp(text, style=None):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


def make_docx(path):
    box = wp("Metin kutusu icerigi zebra")
    body = (wp("Kirmizi Baslik Bir", "Heading1")
            + '<w:p><w:r><w:t>Par</w:t></w:r><w:r><w:t>cali kelime ve </w:t></w:r><w:r><w:tab/><w:t>sekmeli</w:t></w:r></w:p>'
            + '<w:p><w:r><w:t>Dipnotlu cumle</w:t></w:r><w:r><w:footnoteReference w:id="1"/></w:r></w:p>'
            + '<w:p><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wp:anchor><wp:docPr id="1" name="Kutu"/>'
              '<a:graphic><a:graphicData><wps:wsp><wps:txbx><w:txbxContent>' + box
            + '</w:txbxContent></wps:txbx></wps:wsp></a:graphicData></a:graphic></wp:anchor></w:drawing></mc:Choice>'
              '<mc:Fallback><w:pict><w:txbxContent>' + box + '</w:txbxContent></w:pict></mc:Fallback>'
              '</mc:AlternateContent></w:r></w:p>'
            + '<w:p><w:r><w:drawing><wp:inline><wp:docPr id="2" name="Grafik 1"/><a:graphic><a:graphicData>'
              '<c:chart r:id="rIdC1"/></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
            + '<w:tbl><w:tr><w:tc>' + wp("Hucre A1 kaplan") + '</w:tc><w:tc>' + wp("Hucre B1 aslan") + '</w:tc></w:tr></w:tbl>'
            + '<w:customXml><w:p><w:r><w:t>Ozel XML icindeki paragraf leopar</w:t></w:r></w:p></w:customXml>'
            + '<w:p><w:ins><w:r><w:t>eklenmis metin</w:t></w:r></w:ins></w:p>'
            + wp("Ikinci Bolum", "Heading1") + wp("Son paragraf penguen") + '<w:sectPr/>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", CT)
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {W_NS}><w:body>{body}</w:body></w:document>')
        z.writestr("word/styles.xml", f'<w:styles {W_NS}><w:style w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>')
        z.writestr("word/_rels/document.xml.rels", rels([("rIdC1", "charts/chart1.xml")]))
        z.writestr("word/charts/chart1.xml", chart_xml("Aylik Satis", [("Satis", [("Ocak", 10), ("Subat", 25)])]))
        z.writestr("word/header1.xml", f'<w:hdr {W_NS}>{wp("Ust bilgi gizli sirket")}</w:hdr>')
        z.writestr("word/footer1.xml", f'<w:ftr {W_NS}>{wp("Alt bilgi gizli adres")}</w:ftr>')
        z.writestr("word/footnotes.xml", f'<w:footnotes {W_NS}><w:footnote w:id="1">{wp("Dipnot metni flamingo")}</w:footnote></w:footnotes>')
        z.writestr("word/comments.xml", f'<w:comments {W_NS}><w:comment w:id="0" w:author="Ayse">{wp("Yorum metni papagan")}</w:comment></w:comments>')


def sp(text, ph=None):
    nvpr = f'<p:nvPr><p:ph type="{ph}"/></p:nvPr>' if ph else '<p:nvPr/>'
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="1" name="s"/><p:cNvSpPr/>{nvpr}</p:nvSpPr>'
            f'<p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>')


def make_pptx(path):
    pres = f'<p:presentation {P_NS}><p:sldIdLst><p:sldId id="256" r:id="rId1"/><p:sldId id="257" r:id="rId2"/></p:sldIdLst></p:presentation>'
    alt = sp("Alternatif sekil metni baykus")
    s1 = (f'<p:sld {P_NS}><p:cSld><p:spTree>' + sp("Acilis Slayti", "title") + sp("Madde bir kartal")
          + f'<mc:AlternateContent><mc:Choice Requires="x">{alt}</mc:Choice><mc:Fallback>{alt}</mc:Fallback></mc:AlternateContent>'
          + sp("Altbilgi metni yunus", "ftr")
          + '<p:graphicFrame><a:graphic><a:graphicData><a:tbl><a:tr><a:tc><a:txBody><a:p><a:r><a:t>Tablo hucresi ahtapot</a:t>'
            '</a:r></a:p></a:txBody></a:tc></a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>'
          + '</p:spTree></p:cSld></p:sld>')
    s2 = (f'<p:sld {P_NS}><p:cSld><p:spTree>' + sp("Grafik Slayti", "title")
          + '<p:graphicFrame><a:graphic><a:graphicData><c:chart r:id="rIdC"/></a:graphicData></a:graphic></p:graphicFrame>'
          + '</p:spTree></p:cSld></p:sld>')
    notes = f'<p:notes {P_NS}><p:cSld><p:spTree>' + sp("Konusmaci notu karinca", "body") + '</p:spTree></p:cSld></p:notes>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", CT)
        z.writestr("ppt/presentation.xml", pres)
        z.writestr("ppt/_rels/presentation.xml.rels", rels([("rId1", "slides/slide1.xml"), ("rId2", "slides/slide2.xml")]))
        z.writestr("ppt/slides/slide1.xml", s1)
        z.writestr("ppt/slides/_rels/slide1.xml.rels", rels([("rIdN", "../notesSlides/notesSlide1.xml")]))
        z.writestr("ppt/notesSlides/notesSlide1.xml", notes)
        z.writestr("ppt/slides/slide2.xml", s2)
        z.writestr("ppt/slides/_rels/slide2.xml.rels", rels([("rIdC", "../charts/chart2.xml")]))
        z.writestr("ppt/charts/chart2.xml", chart_xml("Bolge Gelir", [("Gelir", [("Kuzey", 7), ("Guney", 13)]),
                                                                      ("Gider", [("Kuzey", 3), ("Guney", 4)])]))


def make_xlsx(path):
    shared = ["Sehir", "Tutar", "Tarih", "Ankara", "Izmir", "Not"]
    sst = f'<sst {S_NS}>' + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>"
    rows = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c><c r="D1" t="s"><v>5</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2"><v>150.5</v></c><c r="C2" s="1"><v>45292</v></c>'
            '<c r="D2" t="inlineStr"><is><t>satir ici metin vasak</t></is></c></row>'
            '<row r="3"><c r="A3" t="s"><v>4</v></c><c r="B3"><f>B2*2</f><v>301</v></c><c r="C3" s="1"><v>45292.5</v></c>'
            '<c r="D3" t="str"><f>"a"&amp;"b"</f><v>formul metni sincap</v></c></row>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", CT)
        z.writestr("xl/workbook.xml", f'<workbook {S_NS}><sheets><sheet name="Satislar" sheetId="1" r:id="rId1"/>'
                                      f'<sheet name="Gizli" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", rels([("rId1", "worksheets/sheet1.xml"), ("rId2", "worksheets/sheet2.xml")]))
        z.writestr("xl/sharedStrings.xml", sst)
        z.writestr("xl/styles.xml", f'<styleSheet {S_NS}><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {S_NS}><dimension ref="A1:D3"/><sheetData>{rows}</sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", f'<worksheet {S_NS}><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>gizli sayfa verisi</t>'
                                               f'</is></c></row></sheetData></worksheet>')
        z.writestr("xl/worksheets/_rels/sheet1.xml.rels", rels([("rIdCm", "../comments1.xml")]))
        z.writestr("xl/comments1.xml", f'<comments {S_NS}><commentList><comment ref="B2"><text><t>hucre yorumu kunduz</t>'
                                       f'</text></comment></commentList></comments>')


def make_eml(path):
    inner = ("From: eski@example.com\r\nTo: ben@example.com\r\nSubject: Ilk ileti\r\n"
             "Content-Type: text/plain; charset=utf-8\r\n\r\nIletilen govde metni gergedan\r\n")
    msg = ("From: Ali <ali@example.com>\r\nTo: veli@example.com\r\nSubject: Rapor hakkinda\r\n"
           "Date: Mon, 14 Dec 2026 10:00:00 +0300\r\nMIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=\"B\"\r\n\r\n"
           "--B\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nMerhaba, yeni govde metni.\r\n\r\n"
           "> Eski alinti satiri kanguru\r\n> devam eden alinti\r\n\r\n"
           "--B\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Disposition: attachment; filename=\"notlar.txt\"\r\n\r\n"
           "Ek dosya icerigi koala\r\n"
           "--B\r\nContent-Type: message/rfc822\r\n\r\n" + inner + "\r\n--B--\r\n")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(msg)


def make_ipynb(path):
    nb = {"metadata": {"kernelspec": {"language": "python"}}, "nbformat": 4, "nbformat_minor": 5, "cells": [
        {"cell_type": "markdown", "metadata": {}, "source": ["# Analiz\n", "    girintili markdown satiri\n"]},
        {"cell_type": "code", "metadata": {}, "execution_count": 1, "source": ["print('x')"], "outputs": [
            {"output_type": "stream", "name": "stdout", "text": ["uzun cikti " * 100 + "sonu yarasa"]}]},
        {"cell_type": "code", "metadata": {}, "execution_count": 2, "source": ["df"], "outputs": [
            {"output_type": "display_data", "metadata": {},
             "data": {"text/html": ["<table><tr><td>yalnizca html cikti tavuskusu</td></tr></table>"]}}]}]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(nb, f)


def make_pdf(path, pages=6):
    """Minimal valid PDF: each page has body lines, a hyphenated line break and the same footer line."""
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}

    def add(num, body):
        offsets[num] = len(out)
        out.extend(f"{num} 0 obj\n".encode() + body + b"\nendobj\n")
    page_ids = [4 + 2 * k for k in range(pages)]
    add(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    add(2, f"<< /Type /Pages /Kids [{' '.join(f'{x} 0 R' for x in page_ids)}] /Count {pages} >>".encode())
    add(3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for k in range(pages):
        i = k + 1
        lines = ["Readeff Test Kilavuzu", f"Bolum {i} govde metni ornek{i}", "Bu satir uzun bir kelimeyi bol-",
                 f"uyor ve devam ediyor {i}", "Ortadaki govde satiri ayni", "Ortadaki govde satiri ayni ikinci",
                 f"Govde sonu {i} kelebek", f"Sayfa {i + 10}"]
        ys = [760] + [700 - 40 * j for j in range(len(lines) - 2)] + [40]       # header at top, footer at bottom
        stream = " ".join(f"BT /F1 11 Tf 72 {y} Td ({t}) Tj ET" for t, y in zip(lines, ys)).encode("latin-1")
        pid = page_ids[k]
        add(pid, f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {pid + 1} 0 R "
                 f"/Resources << /Font << /F1 3 0 R >> >> >>".encode())
        add(pid + 1, f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    total = max(offsets) + 1
    xref = len(out)
    out.extend(f"xref\n0 {total}\n0000000000 65535 f \n".encode())
    for num in range(1, total):
        out.extend(f"{offsets[num]:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {total} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    with open(path, "wb") as f:
        f.write(out)


def make_png(path, w=64, h=32):
    raw = b"".join(b"\x00" + bytes(v for x in range(w) for v in (x * 4 % 256, y * 8 % 256, 128)) for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


TEXTS = {
    "guide.md": "# Kurulum\n\nAdim bir.  \nSatir sonu kirilimi.\n\n\n\n## Ayarlar\n\nAyar metni lama.\n\n# Kullanim\n\nKullanim metni tapir.\n",
    "app.log": "".join(f"2026-12-14 10:00:{i % 60:02d} INFO istek tamam id={i} sure={i * 3}ms\n" for i in range(300))
               + "2026-12-14 10:05:00 ERROR veritabani zaman asimi baglanti=db1\n",
    "engine.rs": ("use std::fmt;\n\npub struct ChatDto {\n    pub id: u64,\n    pub title: String,\n}\n\npub enum State {\n    Idle,\n"
                  "    Paused(u64),\n}\n\nimpl Engine {\n    pub fn pause(&mut self) {\n        self.state = State::Paused(0);\n"
                  "        log(\"paused\");\n    }\n\n    fn resume(&mut self) {\n    }\n}\n"),
    "Sohbet.svelte": ("<script lang=\"ts\">\n  let x = 1;\n  function yukle() {\n    x = 2;\n  }\n</script>\n\n<section class=\"sohbet\">\n"
                      "  {#if x > 1}\n    <p>Bir</p>\n  {:else}\n    <ul class=\"liste\">\n      {#each [1,2] as m}\n        <li>{m}</li>\n"
                      "      {/each}\n    </ul>\n  {/if}\n</section>\n\n<style>\n  .sohbet { color: red; }\n</style>\n"),
    "types.ts": "export type User = {\n  id: number;\n  name?: string;\n};\n\nexport interface Repo {\n  find(id: number): User;\n}\n",
    "api.proto": "syntax = \"proto3\";\nmessage User {\n  string name = 1;\n}\nservice Api {\n  rpc Get(User) returns (User);\n}\n",
    "page.html": ("<html><head><title>Sayfa Basligi Ornek</title><style>.x{}</style><script>var gizli=1</script></head><body>"
                  "<h1>Ana Baslik</h1><p>Paragraf <b>kalin</b> metin ve <a href='https://e.com'>baglanti</a>.</p>"
                  "<table><tr><td>t1 hucre</td><td>t2 hucre</td></tr></table></body></html>"),
    "data.csv": "ad;sehir;tutar\nAli;Ankara;10\nVeli;Izmir;20\n",
    "lic.c": "/*\n * Copyright (c) 2026 Ornek\n * Licensed under the MIT License.\n * Ek satir.\n */\n#include <stdio.h>\n\n\n\nint main(void) {   \n    return 0;\n}\n",
}


RTF = (r"{\rtf1\ansi\ansicpg1254\deff0{\fonttbl{\f0 Calibri;}}{\colortbl;\red255\green0\blue0;}"
       r"{\*\generator Gizli Uretici;}{\info{\author Yazar Adi}}"
       r"{\header \pard Ust bilgi metni sincap\par}"
       r"\pard\b Baslik Rtf\b0\par "
       r"T\'fcrk\'e7e karakter \u351?eker ve \u305?\u351?\u305?k\par "
       r'{\field{\*\fldinst HYPERLINK "https://e.com"}{\fldrslt Baglanti metni}}\par '
       r"Tablo hucre\cell ikinci hucre\cell\row "
       r"Son paragraf ayi\par}")


def make_sqlite(path):
    import sqlite3
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE musteri (id INTEGER, ad TEXT, sehir TEXT)")
    con.executemany("INSERT INTO musteri VALUES (?,?,?)", [(i, f"musteri{i}", ["Ankara", "Izmir", None][i % 3]) for i in range(120)])
    con.execute("CREATE TABLE siparis (id INTEGER, tutar REAL)")
    con.executemany("INSERT INTO siparis VALUES (?,?)", [(i, i * 1.5) for i in range(300)])
    con.commit()
    con.close()


def build(d):
    os.makedirs(d, exist_ok=True)
    for name, txt in TEXTS.items():
        with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(txt)
    # 100 KB of ASCII, then cp1254 bytes at the very end: head-only encoding detection would turn them into U+FFFD
    with open(os.path.join(d, "mixed.txt"), "wb") as f:
        f.write(("ascii satir\n" * 9000).encode() + "Şişli Çarşı ğüı\n".encode("cp1254"))
    make_docx(os.path.join(d, "rapor.docx"))
    make_pptx(os.path.join(d, "sunum.pptx"))
    make_xlsx(os.path.join(d, "tablo.xlsx"))
    make_eml(os.path.join(d, "mail.eml"))
    make_ipynb(os.path.join(d, "analiz.ipynb"))
    make_pdf(os.path.join(d, "kilavuz.pdf"))
    make_png(os.path.join(d, "resim.png"))
    make_sqlite(os.path.join(d, "dukkan.sqlite"))
    with open(os.path.join(d, "belge.rtf"), "w", encoding="latin-1", newline="") as f:
        f.write(RTF)
    with open(os.path.join(d, "ayar.json"), "w", encoding="utf-8") as f:
        json.dump({"sunucu": {"host": "0.0.0.0", "port": 8080}, "kullanicilar": [{"ad": f"kisi{i}", "rol": "admin" if i % 7 == 0
                                                                                   else "uye"} for i in range(80)]}, f, indent=1)
    with open(os.path.join(d, "ayar.toml"), "w", encoding="utf-8") as f:
        f.write('baslik = "Ornek ayar toml"\n[veritabani]\nsunucu = "db1"\nportlar = [8001, 8002]\n')
    with open(os.path.join(d, "veri.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?><katalog surum="2"><kitap id="k1" dil="tr"><ad>Uzun Kitap</ad><ozet>'
                + "cok uzun ozet metni " * 40 + 'sonu baykus</ozet></kitap><kitap id="k2"><ad>Ikinci</ad></kitap></katalog>')
    with zipfile.ZipFile(os.path.join(d, "paket.zip"), "w") as z:
        z.writestr("src/a.py", "def f():\n    return 'zip icinde'\n")
        z.writestr("README.md", "# Paket\n")
    return d


if __name__ == "__main__":
    import sys
    print(build(sys.argv[1] if len(sys.argv) > 1 else "fixtures_out"))
