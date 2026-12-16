#!/usr/bin/env python3
"""Generate the README diagram of Readeff's mapping system (static SVG, light + dark, Turkish + English).

    python docs/charts/make_diagram.py

Same palette and card style as make_charts.py: blue = the reading path, orange = the loss guards."""
import os

from make_charts import THEME, FONT, esc

OUT = os.path.dirname(os.path.abspath(__file__))
W, H = 900, 430
MONO = "ui-monospace,SFMono-Regular,Consolas,monospace"

TXT = {
    "tr": dict(
        title="Haritalama sistemi", sub="önce harita, sonra yalnızca gereken parça; her adım kayıp için denetlenir",
        a=("Dosya / klasör", ["PDF · Office · veri", "kod · log · görsel", "arşiv · e-posta"]),
        b=("Yönlendirici", ["readeff.py", "uzantı + imza baytı", "eski biçim → çevir"]),
        tools=[("pdftool", "PDF"), ("docview", "Office · EPUB · HTML"), ("dataview", "CSV · Excel · JSON · SQL"),
               ("codemap", "kod · semboller"), ("textview", "metin · log"), ("imgview", "görsel"),
               ("zipview", "arşiv")],
        d=("Harita (probe)", ["yapı + adresler", "bölüm başına token", "tekrarlar katlanır", "tablo / kod sayfaları"]),
        d_badge="tamamının ~%1–5'i",
        e=("Hedefli okuma", ["text -p 47", "section 'Başlık'", "sql \"SELECT …\"", "lines 120 180"]),
        f=("Kapsama defteri", ["okunan sayfa / satır", "okunmayan aralık", "→ sonraki adım"]),
        g=("verify", ["bağımsız ham çıkarımla", "kelime kelime karşılaştır"]),
        h=("Önbellek", ["probe + PDF sayfa metni", "dosya değişince yenilenir"]),
        i=("Read hook'ları", ["guard: büyük dosyanın tamamını okumayı durdurur", "ledger: Read'in gösterdiğini deftere işler"]),
        loop="eksik kaldıysa", legend_a="okuma yolu", legend_b="kayıp denetimi"),
    "en": dict(
        title="The mapping system", sub="map first, then only the part you need; every step is checked for loss",
        a=("File / folder", ["PDF · Office · data", "code · logs · images", "archives · e-mail"]),
        b=("Router", ["readeff.py", "extension + magic bytes", "legacy format → convert"]),
        tools=[("pdftool", "PDF"), ("docview", "Office · EPUB · HTML"), ("dataview", "CSV · Excel · JSON · SQL"),
               ("codemap", "code · symbols"), ("textview", "text · logs"), ("imgview", "images"),
               ("zipview", "archives")],
        d=("Map (probe)", ["structure + addresses", "tokens per section", "repeats folded", "table / code pages"]),
        d_badge="~1–5% of the whole",
        e=("Targeted read", ["text -p 47", "section 'Title'", "sql \"SELECT …\"", "lines 120 180"]),
        f=("Coverage ledger", ["pages / lines read", "unread range", "→ next step"]),
        g=("verify", ["vs an independent raw", "extraction, word by word"]),
        h=("Cache", ["probe + PDF page text", "refreshed when file changes"]),
        i=("Read hooks", ["guard: stops whole reads of big files", "ledger: records what Read showed"]),
        loop="if anything is left", legend_a="reading path", legend_b="loss guards"),
}


def box(c, x, y, w, h, title, lines, accent, mono=False):
    fam = f' font-family="{MONO}"' if mono else ""
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{c["surface"]}" stroke="{c["border"]}"/>',
           f'<rect x="{x}" y="{y + 10}" width="3" height="{h - 20}" rx="1.5" fill="{accent}"/>',
           f'<text x="{x + 14}" y="{y + 22}" font-size="12.5" font-weight="600" fill="{c["ink"]}">{esc(title)}</text>']
    for k, l in enumerate(lines):
        out.append(f'<text x="{x + 14}" y="{y + 40 + k * 15}" font-size="10.5"{fam} fill="{c["ink2"]}">{esc(l)}</text>')
    return "".join(out)


def marker(col):
    return (f'<marker id="ah-{col[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{col}"/></marker>')


def arrow(col, d, dash=False):
    da = ' stroke-dasharray="4 4"' if dash else ""
    return f'<path d="{d}" fill="none" stroke="{col}" stroke-width="1.6"{da} marker-end="url(#ah-{col[1:]})"/>'


def diagram(theme, lang):
    c, t = THEME[theme], TXT[lang]
    blue, orange, gray = c["s1"], c["s2"], c["ink2"]
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
         f'aria-label="{esc(t["title"])}: {esc(t["sub"])}" font-family="{FONT}">',
         f'<title>{esc(t["title"])}</title><desc>{esc(t["sub"])}</desc>',
         "<defs>" + marker(gray) + marker(blue) + marker(orange) + "</defs>",
         f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="14" fill="{c["surface"]}" stroke="{c["border"]}"/>',
         f'<text x="24" y="36" font-size="16" font-weight="600" fill="{c["ink"]}">{esc(t["title"])}</text>',
         f'<text x="24" y="56" font-size="11.5" fill="{c["ink2"]}">{esc(t["sub"])}</text>']
    lx = W - 236                                                      # legend
    p.append(f'<rect x="{lx}" y="29" width="16" height="4" rx="2" fill="{blue}"/>'
             f'<text x="{lx + 22}" y="35" font-size="11" fill="{c["ink2"]}">{esc(t["legend_a"])}</text>'
             f'<rect x="{lx + 112}" y="29" width="16" height="4" rx="2" fill="{orange}"/>'
             f'<text x="{lx + 134}" y="35" font-size="11" fill="{c["ink2"]}">{esc(t["legend_b"])}</text>')

    top = 80
    ax, aw = 24, 138
    bx, bw = 186, 144
    cx, cw = 354, 194
    dx, dw = 572, 150
    ex, ew = 746, 130
    mid = top + 106

    # input -> router
    p.append(box(c, ax, mid - 46, aw, 92, t["a"][0], t["a"][1], gray))
    p.append(box(c, bx, mid - 46, bw, 92, t["b"][0], t["b"][1], blue))
    p.append(arrow(gray, f"M{ax + aw},{mid} L{bx - 3},{mid}"))

    # router -> 7 tools (fan)
    th, gap = 26, 5
    for k, (name, what) in enumerate(t["tools"]):
        y = top + k * (th + gap)
        p.append(f'<path d="M{bx + bw},{mid} C{bx + bw + 14},{mid} {cx - 14},{y + th / 2} {cx - 1},{y + th / 2}" '
                 f'fill="none" stroke="{c["base"]}" stroke-width="1.2"/>')
        p.append(f'<rect x="{cx}" y="{y}" width="{cw}" height="{th}" rx="7" fill="{c["surface"]}" stroke="{c["border"]}"/>'
                 f'<text x="{cx + 10}" y="{y + 17}" font-size="11" font-weight="600" font-family="{MONO}" '
                 f'fill="{c["ink"]}">{name}</text>'
                 f'<text x="{cx + 74}" y="{y + 17}" font-size="10" fill="{c["ink2"]}">{esc(what)}</text>')
    tools_bottom = top + len(t["tools"]) * (th + gap) - gap

    # tools -> map -> targeted read
    p.append(box(c, dx, mid - 62, dw, 124, t["d"][0], t["d"][1], blue))
    badge_w = 12 + 6.0 * len(t["d_badge"])
    p.append(f'<rect x="{dx + (dw - badge_w) / 2}" y="{mid + 70}" width="{badge_w}" height="20" rx="10" '
             f'fill="{blue}" fill-opacity="0.15"/>'
             f'<text x="{dx + dw / 2}" y="{mid + 84}" font-size="10.5" font-weight="600" text-anchor="middle" '
             f'fill="{c["ink"]}">{esc(t["d_badge"])}</text>')
    p.append(arrow(blue, f"M{cx + cw},{mid} L{dx - 3},{mid}"))
    p.append(box(c, ex, mid - 62, ew, 124, t["e"][0], t["e"][1], blue, mono=True))
    p.append(arrow(blue, f"M{dx + dw},{mid} L{ex - 3},{mid}"))

    # bottom band
    by, bh = 334, 72
    p.append(box(c, ax, by, bx + bw - ax, bh, t["i"][0], t["i"][1], orange))
    p.append(box(c, cx, by, cw, bh, t["h"][0], t["h"][1], gray))
    p.append(box(c, dx, by, dw, bh, t["g"][0], t["g"][1], orange))
    p.append(box(c, ex, by - 14, ew, bh + 14, t["f"][0], t["f"][1], orange))

    # targeted read -> ledger ; ledger -> map (loop) ; verify checks map ; cache serves tools ; hooks guard input
    p.append(arrow(orange, f"M{ex + ew / 2},{mid + 62} L{ex + ew / 2},{by - 17}"))
    p.append(arrow(orange, f"M{ex},{by + 6} C{ex - 26},{by - 10} {dx + dw + 22},{mid + 40} {dx + dw + 3},{mid + 34}", dash=True))
    p.append(f'<text x="{ex - 16}" y="{by - 30}" font-size="10" text-anchor="end" fill="{c["ink2"]}">{esc(t["loop"])}</text>')
    p.append(arrow(orange, f"M{dx + dw / 2},{by - 2} L{dx + dw / 2},{mid + 93}", dash=True))
    p.append(arrow(gray, f"M{cx + cw / 2},{by - 2} L{cx + cw / 2},{tools_bottom + 4}", dash=True))
    p.append(arrow(orange, f"M{ax + aw / 2},{by - 2} L{ax + aw / 2},{mid + 49}", dash=True))
    p.append("</svg>")
    return "".join(p)


if __name__ == "__main__":
    for lang in TXT:
        for theme in THEME:
            with open(os.path.join(OUT, f"mapping-{lang}-{theme}.svg"), "w", encoding="utf-8", newline="\n") as f:
                f.write(diagram(theme, lang))
    print("ok:", OUT)
