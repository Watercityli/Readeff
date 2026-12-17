"""Shared helpers for readeff scripts (stdlib only)."""
import os, re, sys

def _parent_is_powershell():
    """Windows: is our parent process PowerShell? (toolhelp snapshot, ~1 ms; any failure -> False)"""
    try:
        import ctypes
        from ctypes import wintypes

        class PE(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
        k = ctypes.windll.kernel32
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        snap = k.CreateToolhelp32Snapshot(2, 0)
        names, parents, e = {}, {}, PE()
        e.dwSize = ctypes.sizeof(PE)
        ok = k.Process32FirstW(wintypes.HANDLE(snap), ctypes.byref(e))
        while ok:
            names[e.th32ProcessID], parents[e.th32ProcessID] = e.szExeFile.lower(), e.th32ParentProcessID
            ok = k.Process32NextW(wintypes.HANDLE(snap), ctypes.byref(e))
        k.CloseHandle(wintypes.HANDLE(snap))
        return names.get(parents.get(os.getpid()), "") in ("powershell.exe", "pwsh.exe")
    except Exception:
        return False


def _out_encoding():
    """UTF-8, except when PowerShell reads our pipe with a non-UTF-8 console code page (857, 1254 ...): it would
    decode UTF-8 as that code page and turn every Turkish letter into two junk characters. Then write in its code
    page; characters it lacks become \\uXXXX (visible, not lost). READEFF_ENCODING overrides."""
    enc = os.environ.get("READEFF_ENCODING")
    if enc:
        return enc
    if os.name != "nt" or "SHLVL" in os.environ or sys.stdout.isatty():
        return "utf-8"          # SHLVL: started from bash/sh, which reads UTF-8 bytes (skips ~25 ms of ctypes work)
    try:
        import ctypes
        cp = ctypes.windll.kernel32.GetConsoleOutputCP()
    except Exception:
        return "utf-8"
    if cp in (0, 65001) or not _parent_is_powershell():
        return "utf-8"
    return f"cp{cp}"


if hasattr(sys.stdout, "reconfigure"):
    _enc = _out_encoding()
    try:
        sys.stdout.reconfigure(encoding=_enc, errors="replace" if _enc == "utf-8" else "backslashreplace")
    except LookupError:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _ensure_bytecode():
    """Claude Code runs Python with PYTHONDONTWRITEBYTECODE=1, so every call recompiled every script (~20 ms).
    Python still READS valid .pyc files under that flag: compile ours once (and again when a script changes)."""
    if not sys.dont_write_bytecode or not sys.implementation.cache_tag or os.environ.get("READEFF_NO_PYC"):
        return
    try:
        d = os.path.dirname(os.path.abspath(__file__))
        pc = os.path.join(d, "__pycache__")
        tag = sys.implementation.cache_tag
        for fn in os.listdir(d):
            if not fn.endswith(".py"):
                continue
            src, pyc = os.path.join(d, fn), os.path.join(pc, f"{fn[:-3]}.{tag}.pyc")
            try:
                if os.stat(pyc).st_mtime >= os.stat(src).st_mtime:
                    continue
            except OSError:
                pass
            import py_compile
            py_compile.compile(src, cfile=pyc, doraise=False, quiet=2)
    except OSError:
        pass


_ensure_bytecode()

DEFAULT_MAX_TOKENS = 8000


def lazy(name):
    """Import `name` now, execute it on first attribute use. Every call is a new process, so a heavy module a
    command never touches (email 46 ms, zipfile 30, tarfile 19, xml 15, subprocess 11, sqlite3 8) is pure cost."""
    if name in sys.modules:
        return sys.modules[name]
    import importlib.util
    spec = importlib.util.find_spec(name)
    if spec is None or spec.loader is None:
        return __import__(name, fromlist=["_"])
    spec.loader = importlib.util.LazyLoader(spec.loader)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def est_tokens(s):
    """Rough Claude token estimate (~3.5 chars/token, conservative for TR/code)."""
    return int(len(s) / 3.5)


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{u}"
        n /= 1024
    return f"{n:.1f}TB"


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


def parse_range(spec, n):
    """'3-7,10' or '3:7' style (1-based, inclusive) -> sorted list within 1..n."""
    if not spec:
        return list(range(1, n + 1))
    res = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        sep = ":" if ":" in part else ("-" if "-" in part else None)
        if sep:
            a, b = part.split(sep, 1)
            a = int(a) if a else 1
            b = int(b) if b else n
            res.extend(range(a, min(b, n) + 1))
        else:
            res.append(int(part))
    return sorted(set(p for p in res if 1 <= p <= n))


def decode_bytes(b):
    if b[:3] == b"\xef\xbb\xbf":
        return b[3:].decode("utf-8", "replace"), "utf-8-sig"
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace"), "utf-16"
    try:
        return b.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return b.decode("cp1254", "replace"), "cp1254"


def detect_encoding(path):
    """Encoding valid for the WHOLE file (not just its head): BOM, else utf-8 if every byte decodes, else cp1254."""
    import codecs
    with open(path, "rb") as f:
        head = f.read(4)
        if head[:3] == b"\xef\xbb\xbf":
            return "utf-8-sig"
        if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
            return "utf-16"
        f.seek(0)
        dec = codecs.getincrementaldecoder("utf-8")()
        try:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    dec.decode(b"", final=True)
                    return "utf-8"
                dec.decode(chunk)
        except UnicodeDecodeError:
            return "cp1254"


def read_text(path, limit=None):
    with open(path, "rb") as f:
        b = f.read(limit) if limit else f.read()
    return decode_bytes(b)[0]


def is_binary_bytes(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return False
    return b"\0" in b[:8192]


def emit(text, max_tokens=DEFAULT_MAX_TOKENS, hint="daha fazlasi icin --max-tokens artir veya araligi daralt"):
    """Print text but cap at ~max_tokens; always report size. Returns True if everything was shown."""
    t = est_tokens(text)
    if max_tokens and t > max_tokens:
        cut = int(max_tokens * 3.5)
        nl = text.rfind("\n", 0, cut)
        cut = nl if nl > cut * 0.8 else cut
        print(text[:cut])
        shown = text[:cut].count("\n") + 1
        print(f"\n[KESILDI: ~{max_tokens}/{t} token gosterildi ({shown}/{text.count(chr(10)) + 1} cikti satiri); "
              f"geri kalan GOSTERILMEDI, kapsama defterine islenmedi; {hint}]")
        return False
    print(text)
    sys.stdout.flush()
    print(f"[~{t} token]", file=sys.stderr)
    return True


def md_table(rows, max_cell=60):
    """rows: list of lists -> markdown table string (first row = header)."""
    if not rows:
        return ""
    w = max(len(r) for r in rows)

    def cell(c):
        s = "" if c is None else str(c)
        s = re.sub(r"\s+", " ", s).replace("|", "\\|").strip()
        return s if len(s) <= max_cell else s[: max_cell - 1] + "…"
    out = []
    for i, r in enumerate(rows):
        r = list(r) + [""] * (w - len(r))
        out.append("| " + " | ".join(cell(c) for c in r) + " |")
        if i == 0:
            out.append("|" + "---|" * w)
    return "\n".join(out)


# ---------- state: coverage ledger ----------
def state_dir(sub=""):
    d = os.environ.get("READEFF_STATE") or os.path.join(os.path.expanduser("~"), ".cache", "readeff")
    d = os.path.join(d, sub) if sub else d
    os.makedirs(d, exist_ok=True)
    return d


CACHE_MB = int(os.environ.get("READEFF_CACHE_MB", "300"))


def prune_cache(sub, limit_mb=None):
    """Keep a cache folder under its size budget: delete least recently used files first."""
    limit = (limit_mb if limit_mb is not None else CACHE_MB) * 1024 * 1024
    d = state_dir(sub)
    try:
        fs = [(e.stat().st_atime, e.stat().st_size, e.path) for e in os.scandir(d) if e.is_file()]
    except OSError:
        return
    total = sum(s for _, s, _ in fs)
    for _, size, path in sorted(fs):
        if total <= limit:
            break
        try:
            os.remove(path)
            total -= size
        except OSError:
            pass


def cache_get(sub, key):
    import gzip, json
    fn = os.path.join(state_dir(sub), key + ".json.gz")
    try:
        with gzip.open(fn, "rt", encoding="utf-8") as f:
            v = json.load(f)
        os.utime(fn)
        return v
    except (OSError, ValueError, EOFError):
        return None


def cache_put(sub, key, value):
    import gzip, json
    if os.environ.get("READEFF_NO_CACHE"):
        return
    fn = os.path.join(state_dir(sub), key + ".json.gz")
    try:
        with gzip.open(fn + ".tmp", "wt", encoding="utf-8", compresslevel=3) as f:
            json.dump(value, f, ensure_ascii=False)
        os.replace(fn + ".tmp", fn)
        prune_cache(sub)
    except OSError:
        pass


def file_key(path, *extra):
    """Stable id of a file *version* (path + size + mtime): edits invalidate coverage and cache."""
    import hashlib
    ap = os.path.abspath(path)
    st = os.stat(ap)
    raw = "|".join([os.path.normcase(ap), str(st.st_size), str(int(st.st_mtime))] + [str(x) for x in extra])
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:20]


def merge_ranges(rs):
    out = []
    for a, b in sorted((int(a), int(b)) for a, b in rs):
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def ranges_of(nums):
    return merge_ranges((n, n) for n in nums)


def record(path, unit, ranges, total=None):
    """Remember which parts of a file were shown in full (for `readeff.py coverage`). Never fails the caller."""
    if os.environ.get("READEFF_NO_LEDGER") or not ranges:
        return
    try:
        import json
        fn = os.path.join(state_dir("coverage"), file_key(path) + ".json")
        d = {"path": os.path.abspath(path), "units": {}}
        if os.path.exists(fn):
            with open(fn, encoding="utf-8") as f:
                d = json.load(f)
        u = d["units"].setdefault(unit, {"read": [], "total": None})
        u["read"] = merge_ranges(u["read"] + [list(r) for r in ranges])
        if total:
            u["total"] = total
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass


def load_coverage(path):
    import json
    fn = os.path.join(state_dir("coverage"), file_key(path) + ".json")
    if not os.path.exists(fn):
        return None, fn
    with open(fn, encoding="utf-8") as f:
        return json.load(f), fn


def unread(read, total):
    gaps, nxt = [], 1
    for a, b in merge_ranges(read):
        if a > nxt:
            gaps.append([nxt, min(a - 1, total)])
        nxt = max(nxt, b + 1)
    if total and nxt <= total:
        gaps.append([nxt, total])
    return gaps


def fmt_ranges(rs):
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in rs) or "-"


def quiet_broken_pipe():
    """Reader closed our stdout (e.g. `| head`): stop silently instead of printing an exception."""
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
    except Exception:
        pass
    os._exit(0)


def collapse_runs(lines, min_rep=4):
    """Map lines that repeat one pattern (digits masked; period 1-3) -> first block, one summary line, last block.
    Used only for maps/outlines (probe), never for content. READEFF_FULL_MAP=1 turns it off."""
    if os.environ.get("READEFF_FULL_MAP"):
        return list(lines)
    key = [re.sub(r" *\d+", " #", l) for l in lines]           # right-aligned numbers ("   9." / "  10.") match
    out, i, n = [], 0, len(lines)
    while i < n:
        best = None
        for p in (1, 2, 3):
            r = 1
            while i + (r + 1) * p <= n and key[i + r * p:i + (r + 1) * p] == key[i:i + p]:
                r += 1
            if r >= min_rep and (best is None or r * p > best[0] * best[1]):
                best = (r, p)
        if not best:
            out.append(lines[i])
            i += 1
            continue
        r, p = best
        hid = [lines[i + k * p] for k in range(1, r - 1)]
        ids = [m.group(0) for m in (re.search(r"[L#]?\d+", h.strip()) for h in hid) if m]
        ind = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
        span = f"{ids[0]}..{ids[-1]}; " if ids else ""
        out += lines[i:i + p]
        out.append(f"{ind}… ayni desende {r - 2} tekrar daha ({span}yalnizca sayilar degisiyor)")
        out += lines[i + (r - 1) * p:i + r * p]
        i += r * p
    return out


def run(fn, a, path=None):
    """Call a sub-command; turn I/O and format errors into one clear line instead of a traceback."""
    try:
        return fn(a)
    except BrokenPipeError:
        quiet_broken_pipe()
    except OSError as e:
        if getattr(e, "filename", None) is None and getattr(e, "errno", None) in (22, 32):
            try:
                sys.stdout.flush()
            except OSError:
                quiet_broken_pipe()                  # stdout itself is gone
        return _fail(a, path, e)
    except (UnicodeError, ValueError, KeyError) as e:
        return _fail(a, path, e)
    except Exception as e:
        zf = sys.modules.get("zipfile")      # BadZipFile can only come from an already imported zipfile:
        if zf and isinstance(e, zf.BadZipFile):   # importing it up front cost ~25 ms (zipfile+shutil) per call
            return _fail(a, path, e)
        raise


def _fail(a, path, e):
    zf = sys.modules.get("zipfile")
    if True:
        p = path or getattr(a, "file", None) or getattr(a, "pdf", None) or getattr(a, "path", None) or ""
        extra = ""
        einval = any(isinstance(x, OSError) and getattr(x, "errno", None) == 22 for x in (e, e.__context__))
        if einval:
            extra = (" (dosyanin icerigi diskte yok: OneDrive/iCloud 'yalnizca bulutta' yer tutucusu olabilir -> "
                     "once cihaza indir, ornegin sag tik > 'Bu cihazda her zaman tut')")
        elif zf and isinstance(e, zf.BadZipFile):
            extra = " (zip tabanli bir Office/epub dosyasi degil ya da bozuk/sifreli; readeff.py which ile turune bak)"
        sys.exit(f"[readeff] okunamadi: {p}: {type(e).__name__}: {e}{extra}")


def add_common_args(p):
    p.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS,
                   help=f"cikti siniri (varsayilan {DEFAULT_MAX_TOKENS}; 0 = sinirsiz)")
