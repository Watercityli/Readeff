"""Shared helpers for readeff scripts (stdlib only)."""
import os, re, sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_MAX_TOKENS = 8000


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


def run(fn, a, path=None):
    """Call a sub-command; turn I/O and format errors into one clear line instead of a traceback."""
    import zipfile
    try:
        return fn(a)
    except BrokenPipeError:
        pass
    except (zipfile.BadZipFile, OSError, UnicodeError, ValueError, KeyError) as e:
        p = path or getattr(a, "file", None) or getattr(a, "pdf", None) or getattr(a, "path", None) or ""
        extra = ""
        einval = any(isinstance(x, OSError) and getattr(x, "errno", None) == 22 for x in (e, e.__context__))
        if einval:
            extra = (" (dosyanin icerigi diskte yok: OneDrive/iCloud 'yalnizca bulutta' yer tutucusu olabilir -> "
                     "once cihaza indir, ornegin sag tik > 'Bu cihazda her zaman tut')")
        elif isinstance(e, zipfile.BadZipFile):
            extra = " (zip tabanli bir Office/epub dosyasi degil ya da bozuk/sifreli; readeff.py which ile turune bak)"
        sys.exit(f"[readeff] okunamadi: {p}: {type(e).__name__}: {e}{extra}")


def add_common_args(p):
    p.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS,
                   help=f"cikti siniri (varsayilan {DEFAULT_MAX_TOKENS}; 0 = sinirsiz)")
