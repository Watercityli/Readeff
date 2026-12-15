#!/usr/bin/env python3
"""readeff entry point: detect file type, run the cheapest overview, suggest next commands.

  readeff.py <file|dir> [extra args]   auto probe (pdf, office, data, code, text/log, image, archive, media, binary)
  readeff.py which <file>              only print which tool/commands fit
  readeff.py tok <file|-> [...]        count tokens of files or stdin (tiktoken cl100k if present, else estimate)
"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _common import human, est_tokens  # noqa: E402
from codemap import CODE_EXT, SKIP_DIRS  # noqa: E402

DOC_EXT = {".docx", ".docm", ".dotx", ".pptx", ".pptm", ".ppsx", ".odt", ".odp", ".epub", ".html", ".htm",
           ".xhtml", ".rtf", ".eml", ".ipynb"}
DATA_EXT = {".csv", ".tsv", ".psv", ".tab", ".xlsx", ".xlsm", ".ods", ".jsonl", ".ndjson", ".json", ".geojson",
            ".yaml", ".yml", ".toml", ".xml", ".sqlite", ".sqlite3", ".db", ".parquet", ".feather", ".arrow",
            ".plist", ".kml", ".gpx", ".resx", ".csproj", ".xls"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico", ".heic", ".emf", ".wmf"}
ARC_EXT = {".zip", ".jar", ".war", ".whl", ".apk", ".nupkg", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".vsix", ".xpi"}
MEDIA_EXT = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv"}
LEGACY = {".doc", ".ppt", ".msg", ".pages", ".key", ".wpd", ".pub", ".vsd"}

NEXT = {
    "pdftool": "find <pdf> REGEX | text <pdf> -p 3-7 | chunk <pdf> <dir> -n 15 | Read pages=N (yalnizca az-metinli/tablo sayfasi)",
    "docview": "text <f> -s 'BASLIK' | text <f> -r 3-7 | find <f> REGEX | media <f> <bosdir>",
    "dataview": "head <f> -n 10 | sql <f> \"SELECT ... FROM t\" | grep <f> REGEX | get <f> a.b[0]",
    "codemap": "Read offset/limit (ya da textview lines <f> a b) ile gereken aralik | codemap <f> --grep AD | --fields | textview grep <f|dir> REGEX -A 25",
    "textview": "grep <f|dir> REGEX -C 2 (-A/-B, -g '*.ts') | templates <f> --level ERROR | section <f> 'BASLIK' | lines <f> a b | tail <f>",
    "imgview": "thumb <img> out.png --grid 4 -> crop <img> out.png --box x0,y0,x1,y1 | shrink | tiles",
    "zipview": "grep <arc> REGEX -g '*.py' | cat <arc> <uye> -r 1:200 | extract <arc> <bosdir> -g 'desen'",
}


def magic(path):
    with open(path, "rb") as f:
        return f.read(4096)


def zip_kind(path):
    import zipfile
    try:
        z = zipfile.ZipFile(path)
        names = set(z.namelist())
    except Exception:
        return "zipview"
    if "word/document.xml" in names or "ppt/presentation.xml" in names:
        return "docview"
    if "xl/workbook.xml" in names:
        return "dataview"
    if "mimetype" in names:
        mt = z.read("mimetype").decode("ascii", "ignore")
        if "spreadsheet" in mt:
            return "dataview"
        if "epub" in mt or "opendocument.text" in mt or "presentation" in mt:
            return "docview"
    return "zipview"


def is_image(b, ext):
    return (ext in IMG_EXT or b[:8] == b"\x89PNG\r\n\x1a\n" or b[:3] == b"\xff\xd8\xff" or b[:4] == b"GIF8"
            or (b[:4] == b"RIFF" and b[8:12] == b"WEBP"))


def route(path):
    ext = os.path.splitext(path)[1].lower()
    b = magic(path)
    if b[:5] == b"%PDF-":
        return "pdftool", "probe"
    if b[:16] == b"SQLite format 3\x00":
        return "dataview", "probe"
    if b[:2] == b"PK" and ext not in (".jar", ".whl", ".apk", ".nupkg", ".vsix", ".xpi", ".war"):
        k = zip_kind(path)
        return k, ("ls" if k == "zipview" else "probe")
    if ext in ARC_EXT or b[:2] == b"\x1f\x8b" or b[257:262] == b"ustar":
        return "zipview", "ls"
    if is_image(b, ext):
        return "imgview", "probe"
    if ext in MEDIA_EXT:
        return "media", None
    if ext in LEGACY:
        return "legacy", None
    if ext in DOC_EXT:
        return "docview", "probe"
    if ext in DATA_EXT:
        return "dataview", "probe"
    if ext == ".svg":
        return "textview", "probe"
    if ext in CODE_EXT:
        return "codemap", None
    if b"\0" in b[:4096] and b[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        return "binary", None
    return "textview", "probe"


def survey_dir(path):
    from collections import Counter
    cnt, size, big, files = Counter(), Counter(), [], 0
    for dp, dn, fn in os.walk(path):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and not d.startswith(".")]
        for f in fn:
            p = os.path.join(dp, f)
            try:
                s = os.path.getsize(p)
            except OSError:
                continue
            e = os.path.splitext(f)[1].lower() or "(yok)"
            cnt[e] += 1; size[e] += s; files += 1
            big.append((s, os.path.relpath(p, path)))
    big.sort(reverse=True)
    print(f"[readeff] klasor: {path}  {files} dosya (node_modules/.git/build vb. haric)")
    print("Uzantilar: " + ", ".join(f"{e}:{c}({human(size[e])})" for e, c in cnt.most_common(15)))
    print("En buyukler: " + ", ".join(f"{n} ({human(s)})" for s, n in big[:8]))
    code = sum(c for e, c in cnt.items() if e in CODE_EXT)
    if code:
        print(f"\nKod dosyasi: {code} -> python -P \"{os.path.join(HERE, 'codemap.py')}\" \"{path}\" [-g '*.py'] [--depth 1] [--grep AD]; metin aramasi: textview.py grep <klasor> REGEX -g '*.py'")
    docs = [e for e in cnt if e in DOC_EXT | DATA_EXT | {".pdf"}]
    if docs:
        print(f"Belge/veri turleri: {', '.join(docs)} -> her dosya icin readeff.py <dosya>")


def media_info(path):
    import shutil
    print(f"[readeff] medya: {os.path.basename(path)}  {human(os.path.getsize(path))}")
    ff = shutil.which("ffprobe")
    if ff:
        r = subprocess.run([ff, "-v", "error", "-show_entries",
                            "format=duration,bit_rate:stream=codec_type,codec_name,width,height,channels,sample_rate",
                            "-of", "compact", path], capture_output=True, text=True)
        print(r.stdout.strip())
        print("Video icerigi: ffmpeg -i <f> -vf fps=1/30,scale=768:-1 kare%03d.jpg -> imgview probe -> gereken kareleri Read")
    else:
        print("ffprobe yok. Sure/codec ve video karesi cikarma icin (sormadan kurma): winget install --id Gyan.FFmpeg")
        print("Konusma dokumu Claude Code'da dogrudan yok; whisper vb. ayri kurulum ister.")


def count_tokens(paths):
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        f = lambda s: len(enc.encode(s, disallowed_special=()))  # noqa: E731
        how = "tiktoken cl100k (Claude tokenizer'i genelde biraz daha fazla sayar)"
    except Exception:
        f, how = est_tokens, "tahmin (karakter/3.5)"
    tot = 0
    for p in paths:
        if p == "-":
            s = sys.stdin.buffer.read().decode("utf-8", "replace")
        else:
            with open(p, "rb") as fh:
                s = fh.read().decode("utf-8", "replace")
        n = f(s)
        tot += n
        print(f"{n:>9}  {p}")
    if len(paths) > 1:
        print(f"{tot:>9}  TOPLAM")
    print(f"[{how}]")


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return
    if sys.argv[1] == "tok":
        count_tokens(sys.argv[2:] or ["-"])
        return
    only_which = sys.argv[1] == "which"
    args = sys.argv[2:] if only_which else sys.argv[1:]
    path, extra = args[0], args[1:]
    if os.path.isdir(path):
        survey_dir(path)
        return
    if not os.path.exists(path):
        sys.exit(f"Bulunamadi: {path}")
    tool, cmd = route(path)
    if tool == "media":
        media_info(path)
        return
    if tool == "binary":
        print(f"[readeff] bilinmeyen ikili: {human(os.path.getsize(path))}, ilk baytlar: {magic(path)[:16].hex(' ')}")
        print(f"Metin parcalari icin: python -P \"{os.path.join(HERE, 'textview.py')}\" strings \"{path}\"")
        return
    if tool == "legacy":
        print(f"[readeff] {os.path.splitext(path)[1]} eski/kapali ikili bicim ({human(os.path.getsize(path))}).")
        print("Tam donusum (kullaniciya sor): LibreOffice `soffice --headless --convert-to docx|pptx|xlsx <f>`; "
              ".msg: python -m pip install --user extract-msg. Asagida hizli metin parcalari:")
        tool, cmd = "textview", "strings"
    script = os.path.join(HERE, tool + ".py")
    print(f"[readeff] tur -> {tool}.py {cmd or ''}".rstrip())
    if only_which:
        print("Sonraki komutlar: " + NEXT.get(tool, "-"))
        return
    sys.stdout.flush()
    r = subprocess.run([sys.executable, "-P", script] + ([cmd] if cmd else []) + [path] + extra)
    print(f"\n[readeff] betik klasoru: {HERE}   (calistir: python -P \"{script}\" ...)"
          f"\n[readeff] sonraki: " + NEXT.get(tool, ""))
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
