#!/usr/bin/env python3
"""Claude Code PreToolUse hook for Read: stop whole-file reads of big files and point to readeff.

Install:  python -P readeff.py install-hook            (user settings)
          python -P readeff.py install-hook --project .  (this project only)
Allowed untouched: small files, images, any Read that already has offset/limit/pages.
Blocked (with the exact readeff command in the reason):
  text/code/log/data > READEFF_GUARD_KB (default 48 KB, ~13k tokens), PDF > 200 KB without `pages`,
  ipynb > 100 KB, Office/zip/sqlite/other binaries (Read cannot show them faithfully anyway).
Escape hatches: READEFF_GUARD=off, or call Read with offset/limit (e.g. limit=2000) when the whole file is truly needed.
Never fails the tool call on its own errors (exit 0 = allow).
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
OFFICE = {".docx", ".docm", ".pptx", ".pptm", ".xlsx", ".xlsm", ".odt", ".odp", ".ods", ".epub", ".zip", ".jar", ".whl",
          ".tar", ".gz", ".tgz", ".7z", ".rar", ".sqlite", ".sqlite3", ".db", ".parquet", ".doc", ".xls", ".ppt", ".msg"}


def decide(inp, env=os.environ):
    """Return None to allow, or a reason string to deny."""
    if env.get("READEFF_GUARD", "").lower() in ("off", "0", "false"):
        return None
    ti = inp.get("tool_input") or {}
    path = ti.get("file_path") or ""
    if not path or not os.path.isfile(path):
        return None
    if ti.get("offset") or ti.get("limit") or ti.get("pages"):
        return None
    ext = os.path.splitext(path)[1].lower()
    if ext in IMG:
        return None
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError:
        return None
    kb = int(env.get("READEFF_GUARD_KB", "48") or 48)
    py = "python" if os.name == "nt" else "python3"
    probe = f'{py} -P "{os.path.join(HERE, "readeff.py")}" "{path}"'
    why = None
    if head[:5] == b"%PDF-":
        if size > 200 * 1024:
            why = f"PDF {size // 1024} KB, `pages` verilmemis"
    elif ext in OFFICE or head[:2] == b"PK" or head[:16] == b"SQLite format 3\x00":
        why = "Office/arsiv/veritabani dosyasi; Read bunu dogru gosteremez"
    elif ext == ".ipynb" and size > 100 * 1024:
        why = f"notebook {size // 1024} KB (base64 ciktilar)"
    elif size > kb * 1024:
        why = f"{size // 1024} KB > {kb} KB"
    if not why:
        return None
    return (f"[readeff] Tam dosya Read'i durduruldu ({why}). Once harita cikar:\n  {probe}\n"
            f"sonra yalnizca gereken parcayi oku (readeff ciktisindaki 'sonraki:' komutlari; kod icin Read offset/limit). "
            f"Dosyayi DUZENLEYECEKSEN ya da tamami gercekten gerekiyorsa Read'i offset/limit ile cagir (or. offset=1, limit=2000). "
            f"Kapatmak: READEFF_GUARD=off.")


def main():
    try:
        inp = json.load(sys.stdin)
        if inp.get("tool_name") not in (None, "Read"):
            return
        reason = decide(inp)
    except Exception:
        return
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
