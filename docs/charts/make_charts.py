#!/usr/bin/env python3
"""Generate the README chart cards (static SVG, light + dark, Turkish + English).

    python docs/charts/make_charts.py

Numbers are tiktoken cl100k measurements on real files (the README tables are the table view).
Palette: dataviz reference palette (categorical slot 1 blue / slot 2 orange, one-hue blue ordinal ramp),
validated with validate_palette.js on both surfaces."""
import json
import os

OUT = os.path.dirname(os.path.abspath(__file__))
LANG_JSON = os.path.join(os.path.dirname(OUT), "bench", "lang_eval.json")   # written by docs/bench/lang_eval.py
LANG_LABEL = {".cpp": "C++", ".cs": "C#", ".go": "Go", ".java": "Java", ".js": "JS", ".kt": "Kotlin", ".php": "PHP",
              ".py": "Python", ".rb": "Ruby", ".rs": "Rust", ".swift": "Swift", ".ts": "TS"}
W, H = 400, 250
FONT = "system-ui,-apple-system,'Segoe UI',Roboto,sans-serif"

THEME = {
    "light": dict(surface="#ffffff", border="#e3e3e3", ink="#191919", ink2="#666666", grid="#ececec",
                  base="#c2c2c2", s1="#257de0", s2="#f47230", ord=["#84b9f3", "#257de0", "#0f4a96"], good="#0aac23"),
    "dark": dict(surface="#191919", border="#303030", ink="#efefef", ink2="#9c9c9c", grid="#2a2a2a",
                 base="#474747", s1="#338ced", s2="#e76624", ord=["#1757ac", "#338ced", "#9dc8f7"], good="#0aac23"),
}

TXT = {
    "tr": dict(
        t1="Harcanan token", s1="bin token · kısa olan daha iyi", direct="Doğrudan Read", re="Readeff",
        cats1=["PDF 169 s.", "DOCX", "Excel 3k", "C++ header"],
        t2="Token tasarrufu", s2="harita + bir hedefli adım, tamamını okumaya göre",
        cats2=["SQLite", "Notebook", "E-posta", "Log 680k", "JSON", "Excel", "DOCX", "PDF", "Sunum", "C++"],
        t3="Küçük dosyalar, tek çağrı", s3="bin token · içerik birebir aynı",
        cats3=["12 JS", "6 Python", "3 C++ h"], k3=["Read × N", "cat -n", "cat"],
        t4="İçerik kaybı", s4="verify: bağımsız ham çıkarımla kelime kelime",
        hero="0", hero_sub="kayıp kelime", big="1.43 M ham kelime kontrol edildi",
        rows=["PDF · HTML · DOCX · PPTX · XLSX", "EPUB · EML · IPYNB · CSV · log", "39 test · Ubuntu + Windows CI"],
        t5="Dillere göre kod haritası", s5="haritanın dosyaya oranı, % · kısa olan daha iyi",
        k5=["tam imza", "uyarlanabilir"],
        t6="Dillere göre hata ve kayıp", s6="doğru bulunan sembol, % · 12 dil, aynı yapıda dosya",
        foot6="kaçan {m} · yanlış {f} · kaybolan adres {a} · verify kaybı {v}/12"),
    "en": dict(
        t1="Tokens spent", s1="thousands · shorter is better", direct="Direct Read", re="Readeff",
        cats1=["PDF 169 p.", "DOCX", "Excel 3k", "C++ header"],
        t2="Token savings", s2="map + one targeted step vs reading it whole",
        cats2=["SQLite", "Notebook", "E-mail", "Log 680k", "JSON", "Excel", "DOCX", "PDF", "Slides", "C++"],
        t3="Small files, one call", s3="thousands of tokens · identical content",
        cats3=["12 JS", "6 Python", "3 C++ h"], k3=["Read × N", "cat -n", "cat"],
        t4="Content lost", s4="verify: word by word vs an independent raw extraction",
        hero="0", hero_sub="missing words", big="1.43 M raw words checked",
        rows=["PDF · HTML · DOCX · PPTX · XLSX", "EPUB · EML · IPYNB · CSV · log", "39 tests · Ubuntu + Windows CI"],
        t5="Code map by language", s5="map size as % of the file · shorter is better",
        k5=["full signatures", "adaptive"],
        t6="Errors and loss by language", s6="symbols found correctly, % · 12 languages, same file shape",
        foot6="missed {m} · false {f} · lost addresses {a} · verify loss {v}/12"),
}

TOKENS = [(74.9, 2.8), (95.1, 3.4), (97.6, 0.6), (32.2, 2.3)]
SAVINGS = [99.9, 99.8, 99.7, 99.7, 99.6, 99.4, 96.5, 96.3, 93.0, 92.9]
SMALL = [(26.4, 24.0, 19.3), (43.4, 40.1, 34.6), (39.3, 35.0, 27.2)]


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def card(c, title, sub, body, desc):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
            f'aria-label="{esc(title)}: {esc(desc)}" font-family="{FONT}">'
            f'<title>{esc(title)}</title><desc>{esc(desc)}</desc>'
            f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="14" fill="{c["surface"]}" stroke="{c["border"]}"/>'
            f'<text x="22" y="34" font-size="15" font-weight="600" fill="{c["ink"]}">{esc(title)}</text>'
            f'<text x="22" y="53" font-size="11.5" fill="{c["ink2"]}">{esc(sub)}</text>{body}</svg>')


def col(x, y0, w, h, fill, r=4):
    """Column growing up from baseline y0: rounded data end, square at the baseline."""
    h = max(h, 2.0)
    r = min(r, h, w / 2)
    y = y0 - h
    return (f'<path d="M{x:.1f},{y0:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} H{x + w - r:.1f} '
            f'Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y0:.1f} Z" fill="{fill}"/>')


def bar(x0, y, w, h, fill, r=4):
    """Horizontal bar from x0: rounded data end on the right."""
    w = max(w, 2.0)
    r = min(r, w, h / 2)
    x = x0 + w
    return (f'<path d="M{x0:.1f},{y:.1f} H{x - r:.1f} Q{x:.1f},{y:.1f} {x:.1f},{y + r:.1f} V{y + h - r:.1f} '
            f'Q{x:.1f},{y + h:.1f} {x - r:.1f},{y + h:.1f} H{x0:.1f} Z" fill="{fill}"/>')


def legend(c, x, y, items):
    out, cx = [], x
    for label, color in items:
        out.append(f'<rect x="{cx}" y="{y - 8}" width="9" height="9" rx="2.5" fill="{color}"/>'
                   f'<text x="{cx + 14}" y="{y}" font-size="11" fill="{c["ink2"]}">{esc(label)}</text>')
        cx += 14 + len(label) * 6.1 + 16
    return "".join(out)


def yaxis(c, x0, x1, y0, top, vmax, ticks):
    out = []
    for t in ticks:
        y = y0 - (t / vmax) * (y0 - top)
        out.append(f'<line x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}" stroke="{c["base"] if t == 0 else c["grid"]}"/>')
        out.append(f'<text x="{x0 - 6}" y="{y + 3.5:.1f}" font-size="10" text-anchor="end" fill="{c["ink2"]}" '
                   f'style="font-variant-numeric:tabular-nums">{t:g}</text>')
    return "".join(out)


def grouped(c, cats, groups, colors, vmax, ticks, top=96, y0=212, x0=50, x1=380, bw=16, gap=2):
    n = len(cats)
    band = (x1 - x0) / n
    out = [yaxis(c, x0, x1, y0, top, vmax, ticks)]
    k = len(groups[0])
    gw = k * bw + (k - 1) * gap
    for i, (cat, vals) in enumerate(zip(cats, groups)):
        gx = x0 + band * i + (band - gw) / 2
        for j, v in enumerate(vals):
            h = v / vmax * (y0 - top)
            x = gx + j * (bw + gap)
            out.append(col(x, y0, bw, h, colors[j]))
            out.append(f'<text x="{x + bw / 2:.1f}" y="{y0 - max(h, 2) - 5:.1f}" font-size="9.5" text-anchor="middle" '
                       f'fill="{c["ink"]}" style="font-variant-numeric:tabular-nums">{v:g}</text>')
        out.append(f'<text x="{x0 + band * i + band / 2:.1f}" y="{y0 + 16}" font-size="10.5" text-anchor="middle" '
                   f'fill="{c["ink2"]}">{esc(cat)}</text>')
    return "".join(out)


def chart_tokens(c, t):
    body = legend(c, 22, 78, [(t["direct"], c["s2"]), (t["re"], c["s1"])])
    body += grouped(c, t["cats1"], TOKENS, [c["s2"], c["s1"]], 100, [0, 25, 50, 75, 100], bw=20)
    desc = "; ".join(f"{k}: {a}k / {b}k" for k, (a, b) in zip(t["cats1"], TOKENS))
    return card(c, t["t1"], t["s1"], body, desc)


def chart_savings(c, t):
    x0, x1, top, rh = 96, 340, 70, 15.5
    out = []
    for g in (0, 50, 100):
        x = x0 + (x1 - x0) * g / 100
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{top - 4}" y2="{top + rh * len(SAVINGS):.1f}" '
                   f'stroke="{c["base"] if g == 0 else c["grid"]}"/>'
                   f'<text x="{x:.1f}" y="{top + rh * len(SAVINGS) + 13:.1f}" font-size="10" text-anchor="middle" '
                   f'fill="{c["ink2"]}">{g}%</text>')
    for i, (cat, v) in enumerate(zip(t["cats2"], SAVINGS)):
        y = top + i * rh
        out.append(f'<text x="{x0 - 8}" y="{y + 10.5:.1f}" font-size="10.5" text-anchor="end" fill="{c["ink2"]}">{esc(cat)}</text>')
        out.append(bar(x0, y + 2.5, (x1 - x0) * v / 100, rh - 5, c["s1"]))
        out.append(f'<text x="{x1 + 6}" y="{y + 10.5:.1f}" font-size="10.5" font-weight="600" fill="{c["ink"]}" '
                   f'style="font-variant-numeric:tabular-nums">{v:g}%</text>')
    desc = "; ".join(f"{k} {v}%" for k, v in zip(t["cats2"], SAVINGS))
    return card(c, t["t2"], t["s2"], "".join(out), desc)


def chart_small(c, t):
    body = legend(c, 22, 78, list(zip(t["k3"], c["ord"])))
    body += grouped(c, t["cats3"], SMALL, c["ord"], 50, [0, 25, 50], bw=18)
    desc = "; ".join(f"{k}: " + " / ".join(f"{a} {v}k" for a, v in zip(t["k3"], vals)) for k, vals in zip(t["cats3"], SMALL))
    return card(c, t["t3"], t["s3"], body, desc)


def chart_lossless(c, t):
    out = [f'<text x="22" y="140" font-size="68" font-weight="650" fill="{c["ink"]}" letter-spacing="-2">{t["hero"]}</text>',
           f'<text x="72" y="118" font-size="13" fill="{c["ink2"]}">{esc(t["hero_sub"])}</text>',
           f'<text x="72" y="137" font-size="13" font-weight="600" fill="{c["ink"]}">{esc(t["big"])}</text>',
           f'<line x1="22" x2="{W - 22}" y1="160" y2="160" stroke="{c["grid"]}"/>']
    for i, r in enumerate(t["rows"]):
        y = 186 + i * 22
        out.append(f'<circle cx="29" cy="{y - 4}" r="7" fill="{c["good"]}"/>'
                   f'<path d="M25.6,{y - 4} l2.4,2.4 l4.4,-4.6" fill="none" stroke="#ffffff" stroke-width="1.8" '
                   f'stroke-linecap="round" stroke-linejoin="round"/>'
                   f'<text x="44" y="{y}" font-size="11.5" fill="{c["ink"]}">{esc(r)}</text>')
    return card(c, t["t4"], t["s4"], "".join(out), f'{t["hero"]} {t["hero_sub"]}; {t["big"]}')


def load_langs():
    with open(LANG_JSON, encoding="utf-8") as f:
        d = json.load(f)
    return [(LANG_LABEL[k], v) for k, v in d.items()]


def chart_langsize(c, t):
    langs = load_langs()
    x0, x1, top, y0, vmax = 44, 384, 96, 204, 16
    band = (x1 - x0) / len(langs)
    bw, gap = 9, 2
    out = [legend(c, 22, 78, [(t["k5"][0], c["ord"][0]), (t["k5"][1], c["s1"])]), yaxis(c, x0, x1, y0, top, vmax, [0, 5, 10, 15])]
    for i, (name, r) in enumerate(langs):
        gx = x0 + band * i + (band - (2 * bw + gap)) / 2
        for j, (v, col_) in enumerate(((r["full_pct"], c["ord"][0]), (r["auto_pct"], c["s1"]))):
            h = v / vmax * (y0 - top)
            out.append(col(gx + j * (bw + gap), y0, bw, h, col_, r=3))
        h = r["auto_pct"] / vmax * (y0 - top)
        out.append(f'<text x="{gx + bw + gap + bw / 2:.1f}" y="{y0 - h - 4:.1f}" font-size="8.5" text-anchor="middle" '
                   f'fill="{c["ink"]}" style="font-variant-numeric:tabular-nums">{r["auto_pct"]:.0f}</text>')
        out.append(f'<text x="{x0 + band * i + band / 2:.1f}" y="{y0 + 15}" font-size="9.5" text-anchor="middle" '
                   f'fill="{c["ink2"]}">{esc(name)}</text>')
    desc = "; ".join(f"{n}: {r['full_pct']}% -> {r['auto_pct']}%" for n, r in langs)
    return card(c, t["t5"], t["s5"], "".join(out), desc)


def chart_langerr(c, t):
    langs = load_langs()
    x0, x1, top, y0 = 44, 384, 80, 186
    band = (x1 - x0) / len(langs)
    bw = 15
    out = [yaxis(c, x0, x1, y0, top, 100, [0, 50, 100])]
    for i, (name, r) in enumerate(langs):
        ok = r["symbols"] - r["missed"]
        pct = 100 * ok / r["symbols"]
        h = pct / 100 * (y0 - top)
        x = x0 + band * i + (band - bw) / 2
        out.append(col(x, y0, bw, h, c["s1"], r=3))
        out.append(f'<text x="{x + bw / 2:.1f}" y="{y0 - h + 12:.1f}" font-size="8.5" font-weight="600" text-anchor="middle" '
                   f'fill="#ffffff" style="font-variant-numeric:tabular-nums">{ok}</text>')
        out.append(f'<text x="{x0 + band * i + band / 2:.1f}" y="{y0 + 15}" font-size="9.5" text-anchor="middle" '
                   f'fill="{c["ink2"]}">{esc(name)}</text>')
    m = sum(r["missed"] for _, r in langs)
    f_ = sum(r["false"] for _, r in langs)
    a = sum(r["addr_lost"] for _, r in langs)
    v = sum(not r["lossless"] for _, r in langs)
    foot = t["foot6"].format(m=m, f=f_, a=a, v=v)
    good = not (m or f_ or a or v)
    out.append(f'<circle cx="29" cy="{y0 + 40}" r="7" fill="{c["good"] if good else c["s2"]}"/>'
               + (f'<path d="M25.6,{y0 + 40} l2.4,2.4 l4.4,-4.6" fill="none" stroke="#ffffff" stroke-width="1.8" '
                  f'stroke-linecap="round" stroke-linejoin="round"/>' if good else "")
               + f'<text x="44" y="{y0 + 44}" font-size="11.5" font-weight="600" fill="{c["ink"]}">{esc(foot)}</text>')
    desc = "; ".join(f"{n}: {r['symbols'] - r['missed']}/{r['symbols']}" for n, r in langs) + "; " + foot
    return card(c, t["t6"], t["s6"], "".join(out), desc)


def main():
    for lang, t in TXT.items():
        for theme, c in THEME.items():
            for name, fn in (("tokens", chart_tokens), ("savings", chart_savings), ("small", chart_small),
                             ("lossless", chart_lossless), ("langsize", chart_langsize), ("langerr", chart_langerr)):
                with open(os.path.join(OUT, f"{name}-{lang}-{theme}.svg"), "w", encoding="utf-8", newline="\n") as f:
                    f.write(fn(c, t) + "\n")
    print("ok:", OUT)


if __name__ == "__main__":
    main()
