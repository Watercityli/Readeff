#!/usr/bin/env python3
"""README banner (light + dark, Turkish + English) and the GitHub social preview.

    python docs/charts/make_hero.py

Same palette as make_charts.py. The social preview SVG (1280x640) is rendered to docs/social-preview.png by
any headless browser, e.g.:  msedge --headless=new --window-size=1280,640 --screenshot=docs/social-preview.png <svg>"""
import os

from make_charts import THEME, FONT, esc

OUT = os.path.dirname(os.path.abspath(__file__))

TXT = {
    "tr": dict(tag="Her dosyayı çok daha az token ile, içerik kaybetmeden oku.", pill="Claude Code skill'i",
               doc="dosya", map="harita", part="gereken parça",
               stats=[("%90–99", "daha az token"), ("0", "kayıp kelime"), ("12 dil", "20+ biçim")]),
    "en": dict(tag="Read any file with far fewer tokens, without losing content.", pill="a Claude Code skill",
               doc="file", map="map", part="only what's needed",
               stats=[("90–99%", "fewer tokens"), ("0", "words lost"), ("12 langs", "20+ formats")]),
}


def doc_icon(c, x, y, w, h, lines, hi=None, accent=None, fold=14):
    """A page: folded corner, gray text lines; lines in `hi` drawn in the accent colour."""
    out = [f'<path d="M{x},{y} H{x + w - fold} L{x + w},{y + fold} V{y + h} H{x} Z" fill="{c["surface"]}" '
           f'stroke="{c["border"]}" stroke-width="1.5"/>',
           f'<path d="M{x + w - fold},{y} V{y + fold} H{x + w}" fill="none" stroke="{c["border"]}" stroke-width="1.5"/>']
    for k in range(lines):
        ly = y + 18 + k * ((h - 30) / max(lines - 1, 1))
        lw = (w - 28) * (0.55 + 0.45 * ((k * 37) % 10) / 10)
        col = accent if hi and k in hi else c["base"]
        out.append(f'<rect x="{x + 12}" y="{ly:.1f}" width="{lw:.1f}" height="4" rx="2" fill="{col}"/>')
    return "".join(out)


def arrow(c, x1, y, x2, col):
    return (f'<path d="M{x1},{y} H{x2 - 7}" stroke="{col}" stroke-width="2" fill="none"/>'
            f'<path d="M{x2 - 9},{y - 5} L{x2},{y} L{x2 - 9},{y + 5} Z" fill="{col}"/>')


def flow(c, t, x, y, s=1.0):
    """file -> map -> needed part, scaled by s."""
    blue = c["s1"]
    g = [f'<g transform="translate({x},{y}) scale({s})">']
    g.append(doc_icon(c, 0, 0, 96, 124, 12))
    g.append(arrow(c, 106, 62, 146, c["ink2"]))
    g.append(f'<rect x="150" y="26" width="92" height="72" rx="10" fill="{c["surface"]}" stroke="{blue}" stroke-width="1.5"/>')
    for k, (ind, ww) in enumerate(((0, 52), (10, 44), (10, 58), (0, 40))):
        col = blue if k == 2 else c["base"]
        g.append(f'<rect x="{162 + ind}" y="{40 + k * 13}" width="{ww}" height="4" rx="2" fill="{col}"/>')
    g.append(arrow(c, 252, 62, 292, c["ink2"]))
    g.append(doc_icon(c, 296, 30, 72, 64, 4, hi={1, 2}, accent=blue, fold=10))
    for lx, label in ((48, t["doc"]), (196, t["map"]), (332, t["part"])):
        g.append(f'<text x="{lx}" y="146" font-size="12" text-anchor="middle" fill="{c["ink2"]}">{esc(label)}</text>')
    g.append("</g>")
    return "".join(g)


def logo(c, x, y, size=44):
    """Mark: a page with a highlighted line and a lens (the part that gets read)."""
    s = size / 44
    return (f'<g transform="translate({x},{y}) scale({s:.3f})">'
            f'<rect x="0" y="0" width="44" height="44" rx="11" fill="{c["s1"]}"/>'
            f'<rect x="10" y="11" width="18" height="3.6" rx="1.8" fill="#ffffff" fill-opacity="0.55"/>'
            f'<rect x="10" y="19" width="24" height="3.6" rx="1.8" fill="#ffffff"/>'
            f'<rect x="10" y="27" width="14" height="3.6" rx="1.8" fill="#ffffff" fill-opacity="0.55"/>'
            f'<circle cx="33" cy="31" r="4.2" fill="none" stroke="#ffffff" stroke-width="2.2"/>'
            f'<path d="M36,34 L39,37" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round"/></g>')


def stats(c, t, x, y, gap, big=30, small=12.5):
    out = []
    for k, (num, label) in enumerate(t["stats"]):
        sx = x + k * gap
        if k:
            out.append(f'<line x1="{sx - 22}" x2="{sx - 22}" y1="{y - big + 2}" y2="{y + 18}" stroke="{c["grid"]}" stroke-width="1.5"/>')
        out.append(f'<text x="{sx}" y="{y}" font-size="{big}" font-weight="700" letter-spacing="-0.5" fill="{c["ink"]}" '
                   f'style="font-variant-numeric:tabular-nums">{esc(num)}</text>'
                   f'<text x="{sx}" y="{y + 20 * big / 30}" font-size="{small}" fill="{c["ink2"]}">{esc(label)}</text>')
    return "".join(out)


def hero(theme, lang):
    c, t = THEME[theme], TXT[lang]
    W, H = 900, 280
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
         f'aria-label="Readeff: {esc(t["tag"])}" font-family="{FONT}">',
         f'<title>Readeff</title><desc>{esc(t["tag"])}</desc>',
         f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="18" fill="{c["surface"]}" stroke="{c["border"]}"/>',
         logo(c, 40, 42, 48),
         f'<text x="102" y="80" font-size="44" font-weight="700" letter-spacing="-1" fill="{c["ink"]}">Readeff</text>',
         f'<text x="42" y="128" font-size="15.5" fill="{c["ink"]}">{esc(t["tag"])}</text>']
    pw = 18 + 6.6 * len(t["pill"])
    p.append(f'<rect x="282" y="56" width="{pw:.0f}" height="26" rx="13" fill="{c["s2"]}" fill-opacity="0.14"/>'
             f'<text x="{282 + pw / 2:.0f}" y="73.5" font-size="12" font-weight="600" text-anchor="middle" '
             f'fill="{c["ink"]}">{esc(t["pill"])}</text>')
    p.append(stats(c, t, 42, 206, 150))
    p.append(flow(c, t, 512, 64, 0.98))
    p.append("</svg>")
    return "".join(p)


def social(theme="light", lang="en"):
    """1280x640 GitHub social preview (the important part stays inside the central safe area)."""
    c, t = THEME[theme], TXT[lang]
    W, H = 1280, 640
    return "".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
        f'<rect width="{W}" height="{H}" fill="{c["surface"]}"/>',
        f'<rect x="0" y="{H - 10}" width="{W}" height="10" fill="{c["s1"]}"/>',
        logo(c, 96, 118, 84),
        f'<text x="204" y="186" font-size="84" font-weight="700" letter-spacing="-2" fill="{c["ink"]}">Readeff</text>',
        f'<text x="100" y="262" font-size="31" fill="{c["ink"]}">{esc(t["tag"])}</text>',
        f'<text x="100" y="306" font-size="22" fill="{c["ink2"]}">PDF · Office · data · logs · code · images · archives — {esc(t["pill"])}</text>',
        stats(c, t, 100, 470, 280, big=58, small=22),
        flow(c, t, 820, 56, 1.0),
        "</svg>"])


if __name__ == "__main__":
    for lang in TXT:
        for theme in THEME:
            with open(os.path.join(OUT, f"hero-{lang}-{theme}.svg"), "w", encoding="utf-8", newline="\n") as f:
                f.write(hero(theme, lang))
    with open(os.path.join(OUT, "social-preview.svg"), "w", encoding="utf-8", newline="\n") as f:
        f.write(social())
    print("ok:", OUT)
