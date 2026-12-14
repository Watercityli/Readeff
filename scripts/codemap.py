#!/usr/bin/env python3
"""Compact outline of code so you can Read only the needed line ranges. Stdlib only.

  codemap.py <file>                 symbols with line ranges (Python: exact via ast; others: regex)
  codemap.py <dir> [-g '*.ts']      per-file line counts + top-level symbols (respects .gitignore via git)
Options: --depth N (nesting shown, default 2), --max-files N, --no-symbols, --imports
"""
import argparse, ast, fnmatch, os, re, subprocess, sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SKIP_DIRS = {".git", "node_modules", "dist", "build", "out", "target", "bin", "obj", ".venv", "venv", "env",
             "__pycache__", ".next", ".nuxt", ".idea", ".vscode", "coverage", ".gradle", "vendor", ".mypy_cache",
             ".pytest_cache", ".tox", "Pods", ".dart_tool"}
SKIP_FILES = re.compile(r"(\.min\.(js|css)$|\.map$|-lock\.json$|\.lock$|lock\.ya?ml$|\.pb\.go$|_pb2\.py$|\.generated\.)", re.I)
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".kts", ".cs", ".c", ".h",
            ".cpp", ".cc", ".hpp", ".hh", ".php", ".rb", ".swift", ".scala", ".dart", ".lua", ".sh", ".ps1", ".psm1",
            ".vue", ".svelte", ".sql", ".gd", ".fs", ".ex", ".exs", ".r", ".m", ".pl"}

# language-agnostic-ish definition patterns (group 'n' = name)
PATTERNS = [
    re.compile(r"^(?P<i>\s*)(export\s+)?(default\s+)?(abstract\s+)?(async\s+)?(function\*?|class|interface|enum|type|namespace|module)\s+(?P<n>[\w$.]+)"),
    re.compile(r"^(?P<i>\s*)(export\s+)?(const|let|var)\s+(?P<n>[\w$]+)\s*(:[^=]+)?=\s*(async\s*)?(\([^)]*\)|[\w$]+)\s*(:[^=]+)?=>"),
    re.compile(r"^(?P<i>\s*)func\s+(\([^)]*\)\s*)?(?P<n>\w+)"),                                   # go
    re.compile(r"^(?P<i>\s*)(pub(\([^)]*\))?\s+)?(async\s+)?(unsafe\s+)?(fn|struct|enum|trait|impl|mod|type)\s+(?P<n>[\w<>:, ]+?)\s*[({<;:]"),  # rust
    re.compile(r"^(?P<i>\s*)((public|private|protected|internal|static|final|abstract|sealed|partial|override|virtual|async|readonly|open|data|suspend|inline)\s+)*(class|interface|struct|record|enum|object|fun|def)\s+(?P<n>\w+)"),
    re.compile(r"^(?P<i>\s*)((public|private|protected|internal|static|final|abstract|override|virtual|async|synchronized)\s+)+[\w<>\[\],.? ]+\s+(?P<n>\w+)\s*\([^;]*$"),  # java/c# methods
    re.compile(r"^(?P<i>)(?!(if|for|while|switch|return|else|do)\b)[A-Za-z_][\w:<>*&\s]*?\b(?P<n>[A-Za-z_]\w*(::\w+)?)\s*\([^;]*\)\s*(const\s*)?\{?\s*$"),  # c/c++ top-level fn
    re.compile(r"^(?P<i>\s+)(static\s+)?(async\s+)?(get\s+|set\s+)?\*?(?!(if|for|while|switch|catch|function|return)\b)(?P<n>#?[\w$]+)\s*\([^)]*\)\s*(:\s*[^{]+)?\{\s*$"),  # js/ts class methods
    re.compile(r"^(?P<i>\s*)(function|filter)\s+(?P<n>[\w-]+)", re.I),                             # powershell
    re.compile(r"^(?P<i>\s*)(?P<n>[\w-]+)\s*\(\)\s*\{"),                                            # sh
    re.compile(r"^(?P<i>\s*)def\s+(?P<n>[\w?!.]+)"),                                                 # ruby
    re.compile(r"^(?P<i>\s*)CREATE\s+(OR\s+REPLACE\s+)?(TABLE|VIEW|FUNCTION|PROCEDURE|INDEX|TRIGGER)\s+(IF\s+NOT\s+EXISTS\s+)?(?P<n>[\w.\"]+)", re.I),
]


C_FAMILY = {".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx", ".ino", ".cu", ".m", ".mm"}
_C_KW = r"(?!(if|for|while|switch|return|else|do|case|catch|sizeof|new|delete|throw|using|typedef|goto|static_assert|decltype|alignof)\b)"
C_PATTERNS = [
    re.compile(r"^(?P<i>\s*)(template\s*<.*>\s*)?(typedef\s+)?(class|struct|union|enum(\s+class)?|namespace)\s+(\w+\s+)?(?P<n>[\w:]+)"),
    # functions / methods (also indented, return type optional so 'size() const' on its own line matches)
    re.compile(r"^(?P<i>[ \t]*+)" + _C_KW + r"(?:[\w:<>,*&~ \t]+?[ \t]+[*&]*)?" + _C_KW +
               r"(?P<n>~?[A-Za-z_]\w*(?:::~?\w+)*|operator\s*[^\s(]+)\s*"
               r"\([^;]*\)\s*(?:const|noexcept(?:\([^)]*\))?|override|final|volatile|&&?|->\s*[\w:<>*&]+|\s)*\s*(?:\{.*)?$"),
    re.compile(r"^(?P<i>\s*)#\s*define\s+(?P<n>\w+)\("),
]


def read_text(path):
    with open(path, "rb") as f:
        b = f.read(8 * 1024 * 1024)
    if b"\0" in b[:4096]:
        return None
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("cp1254", "replace")


def py_symbols(src, depth, imports):
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    out = []
    if imports:
        mods = []
        for n in tree.body:
            if isinstance(n, ast.Import):
                mods += [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                mods.append(("." * n.level) + (n.module or ""))
        if mods:
            out.append(("", 0, 0, "import " + ", ".join(dict.fromkeys(mods))))

    def walk(body, lvl):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                kind = "class" if isinstance(n, ast.ClassDef) else ("async def" if isinstance(n, ast.AsyncFunctionDef) else "def")
                if kind != "class":
                    args = [a.arg for a in n.args.args]
                    if n.args.vararg: args.append("*" + n.args.vararg.arg)
                    if n.args.kwarg: args.append("**" + n.args.kwarg.arg)
                    sig = "(" + ", ".join(args) + ")"
                else:
                    bases = [ast.unparse(b) for b in n.bases]
                    sig = "(" + ", ".join(bases) + ")" if bases else ""
                start = n.decorator_list[0].lineno if n.decorator_list else n.lineno
                out.append(("  " * lvl, start, n.end_lineno, f"{kind} {n.name}{sig}"))
                if lvl + 1 < depth:
                    walk(n.body, lvl + 1)
            elif lvl == 0 and isinstance(n, (ast.Assign, ast.AnnAssign)) and n.end_lineno - n.lineno >= 5:
                tgt = n.targets[0] if isinstance(n, ast.Assign) else n.target
                out.append(("", n.lineno, n.end_lineno, f"{ast.unparse(tgt)} = …"))
            elif lvl == 0 and isinstance(n, ast.If) and "__name__" in ast.unparse(n.test):
                out.append(("", n.lineno, n.end_lineno, "if __name__ == '__main__'"))
    walk(tree.body, 0)
    return out


def rx_symbols(src, depth, ext=""):
    lines = src.splitlines()
    cfam = ext in C_FAMILY
    patterns = C_PATTERNS if cfam else PATTERNS
    found = []
    in_block_comment = False
    for i, l in enumerate(lines, 1):
        s = l.strip()
        if in_block_comment:
            if "*/" in s: in_block_comment = False
            continue
        if s.startswith("/*") and "*/" not in s:
            in_block_comment = True; continue
        if not s or s.startswith(("//", "*", "--", "<!--")) or s.startswith(("return ", "else", "if ", "if(")):
            continue
        if s.startswith("#") and not (cfam and re.match(r"#\s*define\s+\w+\(", s)):
            continue
        if cfam and (s.endswith((";", ",", ">")) or s.startswith(("__catch", "__try", "template"))):
            continue                          # declarations, template parameter lines, try/catch macros
        for p in patterns:
            m = p.match(l)
            if m:
                found.append((len(m.group("i").expandtabs(4)), i, s[:110]))
                break
    if not found:
        return []
    braces = ext not in INDENT_LANGS
    clean = strip_code(lines) if braces else None
    spans = []
    for idx, (ind, ln, s) in enumerate(found):
        end = brace_end(clean, ln - 1) if braces else None
        if end == -1:                      # declaration only (no body) -> skip noise
            continue
        if end is None:                    # fallback: until next symbol of same-or-lower indent
            end = len(lines)
            for ind2, ln2, _ in found[idx + 1:]:
                if ind2 <= ind:
                    end = ln2 - 1
                    break
            while end > ln and not lines[end - 1].strip():
                end -= 1
        spans.append((ln, end, ind, s))
    out, stack = [], []                   # nesting by containment
    for ln, end, ind, s in spans:
        while stack and ln > stack[-1]:
            stack.pop()
        lvl = len(stack)
        if lvl < depth:
            out.append(("  " * lvl, ln, end, s.rstrip("{ ").rstrip()))
        if end > ln:
            stack.append(end)
    return out


INDENT_LANGS = {".py", ".rb", ".sh", ".lua", ".ex", ".exs", ".fs", ".r", ".sql", ".gd", ".pl"}
_STR_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`')


def strip_code(lines):
    """Remove strings and comments so braces can be counted."""
    out, block = [], False
    for l in lines:
        if block:
            k = l.find("*/")
            if k < 0:
                out.append(""); continue
            l, block = l[k + 2:], False
        l = _STR_RE.sub('""', l)
        l = re.sub(r"/\*.*?\*/", "", l)
        k = l.find("/*")
        if k >= 0:
            l, block = l[:k], True
        k = l.find("//")
        if k >= 0:
            l = l[:k]
        out.append(l)
    return out


def brace_end(clean, i, lookahead=8):
    """1-based end line of the {...} block starting at/after line i; -1 if a ';' comes first; None if unknown."""
    depth, seen = 0, False
    for j in range(i, len(clean)):
        for ch in clean[j]:
            if ch == "{":
                depth += 1; seen = True
            elif ch == "}":
                depth -= 1
                if seen and depth <= 0:
                    return j + 1
            elif ch == ";" and not seen:
                return i + 1 if j == i else -1   # one-liner (e.g. arrow fn) vs. multi-line declaration
        if not seen and j - i >= lookahead:
            return None
    return None


def symbols(path, src, depth, imports):
    if path.endswith(".py"):
        r = py_symbols(src, depth, imports)
        if r is not None:
            return r
    return rx_symbols(src, depth, os.path.splitext(path)[1].lower())


def fmt(syms):
    for ind, a, b, s in syms:
        if a == 0:
            print(f"  {s[:160]}")
        else:
            print(f"  {ind}L{a}" + (f"-{b}" if b and b != a else "") + f"  {s}")


def list_files(root):
    try:
        r = subprocess.run(["git", "-C", root, "ls-files", "-co", "--exclude-standard"], capture_output=True, timeout=20)
        if r.returncode == 0 and r.stdout.strip():
            files = [os.path.join(root, f) for f in r.stdout.decode("utf-8", "replace").splitlines()]
            files = [f for f in files if not (set(f.replace("\\", "/").split("/")) & SKIP_DIRS)]
            return sorted(f for f in files if os.path.isfile(f)), "git"
    except Exception:
        pass
    res = []
    for dp, dn, fn in os.walk(root):
        dn[:] = sorted(d for d in dn if d not in SKIP_DIRS and not d.startswith("."))
        res.extend(os.path.join(dp, f) for f in sorted(fn))
    return res, "walk"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path"); ap.add_argument("-g", "--glob"); ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--max-files", type=int, default=150); ap.add_argument("--no-symbols", action="store_true")
    ap.add_argument("--imports", action="store_true"); ap.add_argument("--all", action="store_true", help="kod olmayan dosyalari da listele")
    a = ap.parse_args()

    if os.path.isfile(a.path):
        src = read_text(a.path)
        if src is None:
            sys.exit("ikili dosya")
        print(f"{a.path} ({len(src.splitlines())} satir, ~{int(len(src)/3.5)} token)")
        fmt(symbols(a.path, src, max(a.depth, 3), True))
        return

    files, how = list_files(a.path)
    sel, skipped, other = [], 0, 0
    for f in files:
        rel = os.path.relpath(f, a.path).replace("\\", "/")
        if a.glob and not fnmatch.fnmatch(rel, a.glob) and not fnmatch.fnmatch(os.path.basename(rel), a.glob):
            continue
        if SKIP_FILES.search(rel):
            skipped += 1; continue
        if not a.all and os.path.splitext(rel)[1].lower() not in CODE_EXT:
            other += 1; continue
        sel.append((rel, f))
    total_lines = total_tok = 0
    for rel, f in sel[: a.max_files]:
        src = read_text(f)
        if src is None:
            continue
        n = len(src.splitlines())
        total_lines += n; total_tok += int(len(src) / 3.5)
        print(f"{rel} ({n})")
        if not a.no_symbols:
            fmt(symbols(rel, src, 1 if len(sel) > 40 else a.depth, a.imports))
    print(f"\n[{len(sel)} kod dosyasi ({how}), {total_lines} satir, tamami okunursa ~{total_tok} token; "
          f"atlanan uretilmis/kilit: {skipped}; kod disi: {other} (--all ile goster)]"
          + (f"\n[ilk {a.max_files} gosterildi; -g ile daralt]" if len(sel) > a.max_files else ""))


if __name__ == "__main__":
    main()
