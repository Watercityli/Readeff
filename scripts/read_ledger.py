#!/usr/bin/env python3
"""Claude Code PostToolUse hook for Read: write what Read actually showed into the readeff coverage ledger,
so `readeff.py coverage <file>` also counts lines/pages read with the built-in Read tool.

Installed together with read_guard.py by `readeff.py install-hook`. Conservative by design: a range is
recorded only when it is certain it was shown in full.
  - tool_response with startLine/numLines (Claude Code's Read result) -> exactly those lines
  - otherwise a small file read whole, or an offset/limit slice that is clearly small enough
  - PDF with `pages` -> unit "sayfa"; images and notebooks are not recorded
Never blocks or fails the tool call (always exit 0, prints nothing).
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SMALL_BYTES = 48 * 1024
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ipynb"}


def find_file_info(resp):
    """Pull {startLine, numLines, totalLines} out of the Read tool response, whatever its exact shape."""
    if isinstance(resp, dict):
        if "numLines" in resp and "startLine" in resp:
            return resp
        for v in resp.values():
            r = find_file_info(v)
            if r:
                return r
    elif isinstance(resp, list):
        for v in resp:
            r = find_file_info(v)
            if r:
                return r
    return None


def pages_of(spec, n=None):
    out = []
    for part in str(spec).split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.append((int(a), int(b)))
        elif part:
            out.append((int(part), int(part)))
    return out


def ranges_for(inp):
    """-> (unit, ranges, total) or None."""
    ti = inp.get("tool_input") or {}
    path = ti.get("file_path") or ""
    if not path or not os.path.isfile(path):
        return None
    ext = os.path.splitext(path)[1].lower()
    if ext in SKIP_EXT:
        return None
    with open(path, "rb") as f:
        head = f.read(5)
    if head == b"%PDF-":
        if ti.get("pages"):
            return "sayfa", pages_of(ti["pages"]), None
        return None                                   # whole small PDF read as images: page count unknown here
    info = find_file_info(inp.get("tool_response"))
    if info:
        s, n = int(info.get("startLine") or 1), int(info.get("numLines") or 0)
        total = int(info.get("totalLines") or 0) or None
        return ("satir", [(s, s + n - 1)], total) if n > 0 else None
    from _common import detect_encoding
    with open(path, encoding=detect_encoding(path), errors="replace") as f:
        lines = f.readlines()
    total = len(lines)
    offset = int(ti.get("offset") or 1)
    limit = ti.get("limit")
    end = total if limit is None else min(total, offset + int(limit) - 1)
    if end < offset:
        return None
    chunk = sum(len(l.encode("utf-8", "replace")) for l in lines[offset - 1:end])
    if chunk > SMALL_BYTES or (limit is None and offset == 1 and total > 2000):
        return None                                   # might have been cut by Read's own limits: do not claim it
    return "satir", [(offset, end)], total


def main():
    try:
        inp = json.load(sys.stdin)
        if inp.get("tool_name") not in (None, "Read"):
            return
        r = ranges_for(inp)
        if r:
            from _common import record
            unit, ranges, total = r
            record(inp["tool_input"]["file_path"], unit, ranges, total)
    except Exception:
        pass


if __name__ == "__main__":
    main()
