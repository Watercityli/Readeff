#!/usr/bin/env python3
"""readeff entry point: detect file type, run the cheapest overview, suggest next commands.

  readeff.py <file|dir> [extra args]   auto probe (pdf, office, data, code, text/log, image, archive, media, binary)
  readeff.py which <file>              only print which tool/commands fit
  readeff.py tok <file|-> [...]        count tokens of files or stdin (tiktoken cl100k if present, else estimate)
  readeff.py cat <f1> <f2> ...         several small files in one call, lossless compaction (bundle.py cat)
  readeff.py bundle <dir> [-g '*.ts']  every small text file under a folder in one call (bundle.py dir)
  readeff.py coverage <file> [--mark 1-15 --unit sayfa] [--reset]   which parts were shown in full / still unread
  readeff.py verify <file>             lossless check against an independent raw extraction
  readeff.py install-hook [--project DIR] [--kb 48] [--uninstall]  Read guard hook into Claude Code settings
Probe results of files >512 KB are cached by path+size+mtime (--no-cache to bypass).
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _common import human, est_tokens, lazy  # noqa: E402
subprocess = lazy("subprocess")      # media/LibreOffice/verify only


def __getattr__(name):            # CODE_EXT / SKIP_DIRS: import codemap only when a code path needs it
    if name in ("CODE_EXT", "SKIP_DIRS"):
        import codemap
        return getattr(codemap, name)
    raise AttributeError(name)



DOC_EXT = {".docx", ".docm", ".dotx", ".pptx", ".pptm", ".ppsx", ".odt", ".odp", ".epub", ".html", ".htm",
           ".xhtml", ".rtf", ".eml", ".ipynb"}
DATA_EXT = {".csv", ".tsv", ".psv", ".tab", ".xlsx", ".xlsm", ".ods", ".jsonl", ".ndjson", ".json", ".geojson",
            ".yaml", ".yml", ".toml", ".xml", ".sqlite", ".sqlite3", ".db", ".parquet", ".feather", ".arrow",
            ".plist", ".kml", ".gpx", ".resx", ".csproj", ".xls"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico", ".heic", ".emf", ".wmf"}
DATA_EXT |= {".har", ".webmanifest", ".jsonc"}
ARC_EXT = {".zip", ".jar", ".war", ".whl", ".apk", ".nupkg", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".vsix", ".xpi"}
MEDIA_EXT = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv"}
LEGACY = {".doc", ".ppt", ".msg", ".pages", ".key", ".wpd", ".pub", ".vsd"}

NEXT = {
    "pdftool": "find <f> RX | text <f> -p 3-7 | chunk <f> <dir> -n 15",
    "docview": "text <f> -s 'BASLIK' | text <f> -r 3-7 | find <f> RX",
    "dataview": "sql <f> \"SELECT .. FROM t\" | head <f> -n 10 | grep <f> RX | get <f> a.b[0]",
    "codemap": "<f> --grep AD | --fields; aralik: textview.py lines <f> a b",
    "textview": "grep <f> RX -C 2 | templates <f> --level ERROR | section <f> 'BASLIK' | lines <f> a b",
    "imgview": "thumb <f> o.png --grid 4 | crop <f> o.png --box x0,y0,x1,y1",
    "zipview": "grep <f> RX | cat <f> <uye> | extract <f> <bosdir> -g desen",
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
    if ext in (".svg", ".npy"):
        return ext[1:], None
    from codemap import CODE_EXT
    if ext in CODE_EXT:
        return "codemap", None
    if b"\0" in b[:4096] and b[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        return "binary", None
    return "textview", "probe"


def survey_dir(path):
    from collections import Counter
    cnt, size, big, files = Counter(), Counter(), [], 0
    for dp, dn, fn in os.walk(path):
        from codemap import SKIP_DIRS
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
    from codemap import CODE_EXT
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


def svg_info(path):
    import xml.etree.ElementTree as ET
    from collections import Counter
    root = ET.parse(path).getroot()
    tag = lambda e: e.tag.rsplit("}", 1)[-1]  # noqa: E731
    cnt = Counter(tag(e) for e in root.iter())
    texts = [" ".join("".join(e.itertext()).split()) for e in root.iter() if tag(e) in ("text", "title", "desc")]
    print(f"[readeff] SVG {human(os.path.getsize(path))}  boyut={root.get('width', '?')}x{root.get('height', '?')} "
          f"viewBox={root.get('viewBox', '-')}  oge={sum(cnt.values())}")
    print("Ogeler: " + ", ".join(f"{k}:{v}" for k, v in cnt.most_common(12)))
    gom = cnt.get("image", 0)
    if gom:
        print(f"Gomulu raster gorsel: {gom}")
    print(f"Metin ogeleri ({len(texts)}):" + ("".join(f"\n  {t}" for t in texts if t) or " yok"))
    print("Gorsel olarak gormek icin: Pillow SVG cizemez; tarayici/inkscape ile PNG'ye cevir ya da kaynagi textview.py lines ile oku.")


def npy_info(path):
    import ast
    with open(path, "rb") as f:
        magic_ = f.read(6)
        if magic_ != b"\x93NUMPY":
            sys.exit("gecersiz .npy")
        major = f.read(2)[0]
        hl = int.from_bytes(f.read(2 if major == 1 else 4), "little")
        hdr = ast.literal_eval(f.read(hl).decode("latin-1"))
    print(f"[readeff] NumPy dizi {human(os.path.getsize(path))}  dtype={hdr['descr']} shape={hdr['shape']} "
          f"fortran_order={hdr['fortran_order']}")
    print("Degerler icin numpy gerekir: python -c \"import numpy as n; a=n.load(r'<f>'); print(a[:5], a.mean())\"")


def soffice():
    import shutil
    for c in ("soffice", "libreoffice"):
        p = shutil.which(c)
        if p:
            return p
    for c in (r"C:\Program Files\LibreOffice\program\soffice.exe", r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
              "/Applications/LibreOffice.app/Contents/MacOS/soffice"):
        if os.path.exists(c):
            return c
    return None


def convert_legacy(path):
    """.doc/.ppt/.xls/... -> modern copy in the readeff cache via LibreOffice (original untouched). None if unavailable."""
    exe = soffice()
    ext = os.path.splitext(path)[1].lower()
    target = {".doc": "docx", ".wpd": "docx", ".pages": "docx", ".rtf": "docx", ".ppt": "pptx", ".key": "pptx",
              ".xls": "xlsx", ".pub": "pdf", ".vsd": "pdf"}.get(ext)
    if not exe or not target:
        return None
    from _common import state_dir, file_key
    out_dir = os.path.join(state_dir("converted"), file_key(path))
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(path))[0] + "." + target)
    if not os.path.exists(out):
        os.makedirs(out_dir, exist_ok=True)
        subprocess.run([exe, "--headless", "--convert-to", target, "--outdir", out_dir, path],
                       capture_output=True, timeout=180)
    return out if os.path.exists(out) else None


def coverage_cmd(args):
    import argparse
    from _common import load_coverage, record, unread, fmt_ranges, merge_ranges
    ap = argparse.ArgumentParser(prog="readeff.py coverage")
    ap.add_argument("file"); ap.add_argument("--mark"); ap.add_argument("--unit")
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args(args)
    if a.mark:
        rs = [[int(x) for x in (p.split("-") + [p])[:2]] for p in a.mark.split(",")]
        record(a.file, a.unit or "sayfa", merge_ranges(rs))
        print(f"isaretlendi: {a.unit or 'sayfa'} {a.mark} (or. chunk dosyalarini Read ile okuduktan sonra)")
    d, fn = load_coverage(a.file)
    if a.reset:
        if d:
            os.remove(fn)
        print("kapsama sifirlandi")
        return
    if not d:
        print("Bu dosyanin (bu surumunun) hicbir bolumu readeff ile tam gosterilmedi. probe/find/grep/templates ozettir, "
              "okuma sayilmaz.")
        sys.exit(1)
    complete = True
    for unit, u in d["units"].items():
        total = u.get("total")
        if not total and unit == "sayfa":
            try:
                import pdftool
                total = len(pdftool.extract_pages(a.file))
            except BaseException:
                total = None
        if not total and unit == "satir":
            from _common import detect_encoding
            with open(a.file, encoding=detect_encoding(a.file), errors="replace") as f:
                total = sum(1 for _ in f)
        read_n = sum(b - a_ + 1 for a_, b in u["read"])
        gaps = unread(u["read"], total) if total else []
        complete &= bool(total) and not gaps
        print(f"{unit}: okunan {fmt_ranges(u['read'])}" + (f" / {total}  (%{100 * read_n // total})" if total else "")
              + (f"\n  OKUNMAYAN: {fmt_ranges(gaps)}" if gaps else ("  -> TAMAMI okundu" if total else "")))
    print("Not: yalnizca eksiksiz basilan ciktilar sayilir (KESILDI olanlar sayilmaz).")
    sys.exit(0 if complete else 1)


def install_hook(args):
    import argparse, json, shutil
    ap = argparse.ArgumentParser(prog="readeff.py install-hook")
    ap.add_argument("--project", help="proje klasoru (.claude/settings.json); yoksa ~/.claude/settings.json")
    ap.add_argument("--kb", type=int, default=48, help="bu boyuttan buyuk metin dosyalarinda Read'i durdur")
    ap.add_argument("--uninstall", action="store_true")
    a = ap.parse_args(args)
    base = os.path.join(a.project, ".claude") if a.project else os.path.join(os.path.expanduser("~"), ".claude")
    fn = os.path.join(base, "settings.json")
    os.makedirs(base, exist_ok=True)
    data = {}
    if os.path.exists(fn):
        with open(fn, encoding="utf-8") as f:
            data = json.load(f)
        shutil.copy2(fn, fn + ".readeff.bak")
    hooks = data.setdefault("hooks", {})
    py = "python" if os.name == "nt" else "python3"
    for event, script in (("PreToolUse", "read_guard.py"), ("PostToolUse", "read_ledger.py")):
        lst = hooks.setdefault(event, [])
        lst[:] = [m for m in lst if not any(script in h.get("command", "") for h in m.get("hooks", []))]
        if not a.uninstall:
            cmd = f'{py} -P "{os.path.join(HERE, script)}"'
            lst.append({"matcher": "Read", "hooks": [{"type": "command", "command": cmd, "timeout": 10}]})
        if not lst:
            hooks.pop(event)
    if not a.uninstall:
        data.setdefault("env", {})["READEFF_GUARD_KB"] = str(a.kb)
    elif "env" in data:
        data["env"].pop("READEFF_GUARD_KB", None)
        if not data["env"]:
            data.pop("env")
    if not data["hooks"]:
        data.pop("hooks")
    with open(fn, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(("kaldirildi: " if a.uninstall else "kuruldu: ") + fn + ("  (yedek: settings.json.readeff.bak)" if os.path.exists(fn + ".readeff.bak") else ""))
    if not a.uninstall:
        print(f"Read, >{a.kb} KB metin / >200 KB PDF / Office-arsiv-ikili dosyalarda offset/limit/pages verilmeden "
              f"cagrilirsa durdurulur ve readeff komutu onerilir (read_guard.py). Read'in gosterdigi satir/sayfalar kapsama defterine "
              f"islenir (read_ledger.py). Gecici kapatma: READEFF_GUARD=off. Claude Code'u yeniden baslat.")


def run_tool(tool, argv):
    """Run scripts/<tool>.py main() in this process (saves a second interpreter start). -> (exit code, stdout bytes|None)."""
    import importlib
    mod = importlib.import_module(tool)
    old = sys.argv
    sys.argv = [os.path.join(HERE, tool + ".py")] + argv
    try:
        mod.main()
        return 0
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            return 1
        return e.code or 0
    finally:
        sys.argv = old


def cached_run(tool, argv, key_parts, path, no_cache):
    """Run a probe in-process; cache stdout for big files so repeated probes are instant."""
    import io
    from _common import state_dir, file_key
    big = os.path.getsize(path) > 512 * 1024
    fn = os.path.join(state_dir("probe"), file_key(path, *key_parts) + ".txt") if big and not no_cache else None
    if fn and os.path.exists(fn):
        with open(fn, "rb") as f:
            sys.stdout.flush()
            sys.stdout.buffer.write(f.read())
        print("[readeff] (onbellekten; --no-cache ile yenile)")
        return 0
    if not fn:
        sys.stdout.flush()
        return run_tool(tool, argv)
    real = sys.stdout
    buf = io.BytesIO()
    tmp = io.TextIOWrapper(buf, encoding="utf-8", errors="replace", write_through=True)
    sys.stdout = tmp
    try:
        rc = run_tool(tool, argv)
        tmp.flush()
    finally:
        sys.stdout = real
        tmp.detach()                      # keep buf open (the wrapper would close it when collected)
    data = buf.getvalue()
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    sys.stdout.flush()
    if rc == 0:
        with open(fn, "wb") as f:
            f.write(data)
    return rc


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
    if sys.argv[1] in ("cat", "bundle"):
        import bundle
        bundle.main(["cat" if sys.argv[1] == "cat" else "dir"] + sys.argv[2:])
        return
    if sys.argv[1] == "coverage":
        coverage_cmd(sys.argv[2:])
        return
    if sys.argv[1] == "verify":
        sys.exit(subprocess.run([sys.executable, "-P", os.path.join(HERE, "verify.py")] + sys.argv[2:]).returncode)
    if sys.argv[1] == "install-hook":
        install_hook(sys.argv[2:])
        return
    no_cache = "--no-cache" in sys.argv
    sys.argv = [x for x in sys.argv if x != "--no-cache"]
    only_which = sys.argv[1] == "which"
    args = sys.argv[2:] if only_which else sys.argv[1:]
    path, extra = args[0], args[1:]
    if os.path.isdir(path):
        survey_dir(path)
        return
    if not os.path.exists(path):
        sys.exit(f"Bulunamadi: {path}")
    try:
        tool, cmd = route(path)
    except OSError as e:
        sys.exit(f"[readeff] okunamadi: {path}: {e}" + (" (OneDrive/iCloud 'yalnizca bulutta' dosyasi olabilir: once cihaza indir)"
                                                       if getattr(e, "errno", None) == 22 else ""))
    if tool == "media":
        media_info(path)
        return
    if tool in ("svg", "npy"):
        (svg_info if tool == "svg" else npy_info)(path)
        print(f"\n[readeff] kaynak metin: python -P \"{os.path.join(HERE, 'textview.py')}\" lines \"{path}\" 1 200" if tool == "svg" else "")
        return
    if tool == "binary":
        print(f"[readeff] bilinmeyen ikili: {human(os.path.getsize(path))}, ilk baytlar: {magic(path)[:16].hex(' ')}")
        print(f"Metin parcalari icin: python -P \"{os.path.join(HERE, 'textview.py')}\" strings \"{path}\"")
        return
    if tool == "legacy" or os.path.splitext(path)[1].lower() == ".xls":
        conv = convert_legacy(path)
        if conv:
            print(f"[readeff] {os.path.splitext(path)[1]} LibreOffice ile kayipsiz kopyaya cevrildi (asil dosyaya dokunulmadi):\n  {conv}\n"
                  f"Sonraki komutlarda bu yolu kullan.")
            path = conv
            tool, cmd = route(conv)
        else:
            print(f"[readeff] {os.path.splitext(path)[1]} eski/kapali ikili bicim ({human(os.path.getsize(path))}). "
                  "Asagidaki `strings` ciktisi KAYIPLI (tablo/bicim yok).")
            print("Kayipsiz okuma (kullaniciya sor, sormadan kurma): LibreOffice kur -> readeff.py otomatik cevirir "
                  "(winget install --id TheDocumentFoundation.LibreOffice | apt install libreoffice-core | brew install --cask libreoffice); "
                  ".msg: python -m pip install --user extract-msg; .xls: python -m pip install --user xlrd.")
            tool, cmd = "textview", "strings"
    script = os.path.join(HERE, tool + ".py")
    print(f"[readeff] tur -> {tool}.py {cmd or ''}".rstrip())
    if only_which:
        print("Sonraki komutlar: " + NEXT.get(tool, "-"))
        return
    try:
        rc = cached_run(tool, ([cmd] if cmd else []) + [path] + extra, [tool, cmd or ""] + extra, path, no_cache)
        print(f"\n[readeff] sonraki: python -P \"{script}\" " + NEXT.get(tool, ""))
        sys.stdout.flush()
    except (BrokenPipeError, OSError) as e:
        if isinstance(e, BrokenPipeError) or getattr(e, "filename", None) is None:
            from _common import quiet_broken_pipe
            quiet_broken_pipe()
        raise
    sys.exit(rc)


if __name__ == "__main__":
    main()
