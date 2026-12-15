#!/usr/bin/env python3
"""Cut image token cost before visual Read. Needs Pillow for edits (probe works without it for png/jpg/gif/bmp/webp).

  probe  <img>                                  size, pixels, frames, estimated Claude image tokens
  thumb  <img> <out.png> [--w 480] [--grid 4]   tiny preview with labelled grid (~150-300 tok) to decide what to crop
  crop   <img> <out.png> --box x0,y0,x1,y1 [--zoom 1]   region only (fractions 0..1 or pixels); much cheaper than full image
  shrink <img> <out> [--max 1024] [--gray] [--quality 70]   downscale / grayscale / jpeg for photos & simple screenshots
  tiles  <img> <newdir> [--h 1400]              split tall screenshots/long pages into readable tiles (downscale would blur text)
Token rule (Anthropic): tokens ~= w*h/750 after auto-resize (long edge <= 1568 px, <= ~1.15 MP) -> max ~1600/image.
"""
import argparse, math, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import human, run as _run  # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageOps
except ImportError:
    Image = None


def est_img_tokens(w, h):
    """-> (tokens, (resized_w, resized_h))"""
    if not w or not h:
        return 0, (0, 0)
    s = min(1.0, 1568 / max(w, h), math.sqrt(1.15e6 / (w * h)))
    return math.ceil((w * s) * (h * s) / 750), (round(w * s), round(h * s))


def header_size(path):
    """(fmt, w, h) from file header, stdlib only."""
    with open(path, "rb") as f:
        b = f.read(64 * 1024)
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", b[16:24]); return "PNG", w, h
    if b[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", b[6:10]); return "GIF", w, h
    if b[:2] == b"BM":
        w, h = struct.unpack("<ii", b[18:26]); return "BMP", w, abs(h)
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        if b[12:16] == b"VP8X":
            return "WEBP", 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
        if b[12:16] == b"VP8 ":
            w, h = struct.unpack("<HH", b[26:30]); return "WEBP", w & 0x3FFF, h & 0x3FFF
    if b[:2] == b"\xff\xd8":
        i = 2
        while i < len(b) - 9:
            if b[i] != 0xFF:
                i += 1; continue
            m = b[i + 1]
            if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", b[i + 5:i + 9]); return "JPEG", w, h
            i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return None, 0, 0


def open_img(path):
    if Image is None:
        sys.exit("Pillow gerekli: python -m pip install --user pillow (kullaniciya sormadan kurma)")
    return ImageOps.exif_transpose(Image.open(path))


def save(im, out, quality=80):
    if os.path.splitext(out)[1].lower() in (".jpg", ".jpeg"):
        im.convert("RGB").save(out, quality=quality, optimize=True)
    else:
        if im.mode not in ("RGB", "RGBA", "L", "P", "LA"):
            im = im.convert("RGBA")
        im.save(out, optimize=True)


def report(out, im):
    print(f"{out}  {im.size[0]}x{im.size[1]}  {human(os.path.getsize(out))}  ~{est_img_tokens(*im.size)[0]} goruntu tokeni")


def cmd_probe(a):
    fmt, w, h = header_size(a.file)
    frames, mode = 1, "?"
    if Image is not None:
        try:
            im = Image.open(a.file)
            fmt, (w, h), mode = im.format, im.size, im.mode
            frames = getattr(im, "n_frames", 1)
        except Exception as e:
            if not w:
                sys.exit(f"Acilamadi: {e}. (svg -> textview; heic -> pillow-heif; emf/wmf -> yalnizca Windows'ta Pillow)")
    if not w:
        sys.exit("Bicim taninmadi; Pillow kurulu degilse yalnizca png/jpg/gif/bmp/webp desteklenir.")
    t, (rw, rh) = est_img_tokens(w, h)
    print(f"{os.path.basename(a.file)}  {fmt} {w}x{h} mod={mode} kare={frames}  {human(os.path.getsize(a.file))}")
    print(f"Read ile tamami: ~{t} token (Claude {rw}x{rh}'e kucultur)")
    ratio = max(w, h) / max(1, min(w, h))
    if ratio > 2.5 and max(w, h) > 2000:
        print(f"!! Cok uzun gorsel (oran {ratio:.1f}): kucultulunce yazi okunmaz -> tiles ile parcala")
    elif t > 800:
        print("Ipucu: yalnizca bir bolge gerekiyorsa once thumb --grid, sonra crop (bolge basina ~100-600 tok)")
    if frames > 1:
        print(f"Animasyon/cok sayfali: {frames} kare; Read yalnizca ilkini gorur. Belirli kare: shrink --frame N")


def cmd_thumb(a):
    im = open_img(a.file).convert("RGB")
    w, h = im.size
    th = im.resize((a.w, max(1, round(h * a.w / w))), Image.LANCZOS)
    if a.grid:
        d = ImageDraw.Draw(th)
        for i in range(1, a.grid):
            x, y = round(th.width * i / a.grid), round(th.height * i / a.grid)
            d.line([(x, 0), (x, th.height)], fill=(255, 0, 0), width=1)
            d.line([(0, y), (th.width, y)], fill=(255, 0, 0), width=1)
        for i in range(a.grid):
            for j in range(a.grid):
                d.text((round(th.width * j / a.grid) + 2, round(th.height * i / a.grid) + 1), f"{i},{j}", fill=(255, 0, 0))
        g = 1 / a.grid
        print(f"Izgara {a.grid}x{a.grid}: hucre (satir r, sutun c) -> crop --box {g:.3f}*c,{g:.3f}*r,{g:.3f}*(c+1),{g:.3f}*(r+1)")
    save(th, a.out)
    report(a.out, th)


def parse_box(spec, w, h):
    x0, y0, x1, y1 = [float(v) for v in spec.split(",")]
    if max(x0, y0, x1, y1) <= 1.0:
        x0, x1, y0, y1 = x0 * w, x1 * w, y0 * h, y1 * h
    return tuple(int(round(v)) for v in (x0, y0, x1, y1))


def cmd_crop(a):
    im = open_img(a.file)
    c = im.crop(parse_box(a.box, *im.size))
    if a.zoom != 1:
        c = c.resize((max(1, round(c.width * a.zoom)), max(1, round(c.height * a.zoom))), Image.LANCZOS)
    save(c, a.out)
    report(a.out, c)


def cmd_shrink(a):
    im = open_img(a.file)
    if a.frame:
        im.seek(a.frame)
    if a.gray:
        im = im.convert("L")
    im.thumbnail((a.max, a.max), Image.LANCZOS)
    save(im, a.out, a.quality)
    report(a.out, im)


def cmd_tiles(a):
    im = open_img(a.file)
    if os.path.exists(a.outdir) and os.listdir(a.outdir):
        sys.exit("Hedef klasor bos olmali.")
    os.makedirs(a.outdir, exist_ok=True)
    w, h = im.size
    if w > 1568:  # keep text legible: scale width to 1568 first
        im = im.resize((1568, round(h * 1568 / w)), Image.LANCZOS)
        w, h = im.size
    total, y, k = 0, 0, 0
    while True:
        k += 1
        t = im.crop((0, y, w, min(h, y + a.h)))
        out = os.path.join(a.outdir, f"tile{k:02d}.png")
        save(t, out)
        tok = est_img_tokens(*t.size)[0]
        total += tok
        print(f"{out}  y={y}-{min(h, y + a.h)}  ~{tok} tok")
        if y + a.h >= h:
            break
        y += a.h - a.overlap
    print(f"[toplam ~{total} tok; yalnizca gereken parcalari Read ile ac]")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("probe"); p.add_argument("file"); p.set_defaults(f=cmd_probe)
    p = sp.add_parser("thumb"); p.add_argument("file"); p.add_argument("out"); p.add_argument("--w", type=int, default=480)
    p.add_argument("--grid", type=int, default=4); p.set_defaults(f=cmd_thumb)
    p = sp.add_parser("crop"); p.add_argument("file"); p.add_argument("out"); p.add_argument("--box", required=True)
    p.add_argument("--zoom", type=float, default=1.0); p.set_defaults(f=cmd_crop)
    p = sp.add_parser("shrink"); p.add_argument("file"); p.add_argument("out"); p.add_argument("--max", type=int, default=1024)
    p.add_argument("--gray", action="store_true"); p.add_argument("--quality", type=int, default=70)
    p.add_argument("--frame", type=int, default=0); p.set_defaults(f=cmd_shrink)
    p = sp.add_parser("tiles"); p.add_argument("file"); p.add_argument("outdir"); p.add_argument("--h", type=int, default=1400)
    p.add_argument("--overlap", type=int, default=80); p.set_defaults(f=cmd_tiles)
    a = ap.parse_args()
    _run(a.f, a)


if __name__ == "__main__":
    main()
