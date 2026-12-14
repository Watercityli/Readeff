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


def read_text(path, limit=None):
    with open(path, "rb") as f:
        b = f.read(limit) if limit else f.read()
    return decode_bytes(b)[0]


def is_binary_bytes(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return False
    return b"\0" in b[:8192]


def emit(text, max_tokens=DEFAULT_MAX_TOKENS, hint="daha fazlasi icin --max-tokens artir veya araligi daralt"):
    """Print text but cap at ~max_tokens; always report size."""
    t = est_tokens(text)
    if max_tokens and t > max_tokens:
        cut = int(max_tokens * 3.5)
        nl = text.rfind("\n", 0, cut)
        cut = nl if nl > cut * 0.8 else cut
        print(text[:cut])
        print(f"\n[KESILDI: ~{max_tokens}/{t} token gosterildi; {hint}]")
    else:
        print(text)
        sys.stdout.flush()
        print(f"[~{t} token]", file=sys.stderr)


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


def add_common_args(p):
    p.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS,
                   help=f"cikti siniri (varsayilan {DEFAULT_MAX_TOKENS}; 0 = sinirsiz)")
