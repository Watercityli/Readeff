#!/usr/bin/env python3
"""Compact outline of code so you can Read only the needed line ranges. Stdlib only.

  codemap.py <file>                 symbols with line ranges (Python: exact via ast; others: regex)
  codemap.py <dir> [-g '*.ts']      per-file line counts + top-level symbols (respects .gitignore via git)
  codemap.py <file|dir> --grep pause      only symbols whose name matches (+ enclosing impl/class)
  codemap.py engine.rs --fields           also struct/enum/interface/type members and enum variants
  .svelte/.vue: <script> symbols + template blocks ({#if}/{#each}, landmarks, classed elements, components) + <style>
Options: --depth N (nesting shown, default 2), --max-files N, --no-symbols, --imports,
         --max-lines N (default 200, 0 = all) --page N
"""
import argparse, fnmatch, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402  (also sets the stdout encoding)
ast, subprocess = _common.lazy("ast"), _common.lazy("subprocess")    # python files / git folders only

SKIP_DIRS = {".git", "node_modules", "dist", "build", "out", "target", "bin", "obj", ".venv", "venv", "env",
             "__pycache__", ".next", ".nuxt", ".idea", ".vscode", "coverage", ".gradle", "vendor", ".mypy_cache",
             ".pytest_cache", ".tox", "Pods", ".dart_tool"}
SKIP_FILES = re.compile(r"(\.min\.(js|css)$|\.map$|-lock\.json$|\.lock$|lock\.ya?ml$|\.pb\.go$|_pb2\.py$|\.generated\.)", re.I)
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".kts", ".cs", ".c", ".h",
            ".cpp", ".cc", ".hpp", ".hh", ".php", ".rb", ".swift", ".scala", ".dart", ".lua", ".sh", ".ps1", ".psm1",
            ".vue", ".svelte", ".sql", ".gd", ".fs", ".ex", ".exs", ".r", ".m", ".pl",
            ".proto", ".graphql", ".gql", ".tf", ".hcl", ".zig", ".nim", ".jl", ".cxx", ".hxx", ".cu", ".mm", ".astro"}
DSL_PATTERNS = {   # schema / config languages: blocks with braces
    ".proto": [re.compile(r"^(?P<i>\s*)(message|service|enum|oneof|extend|rpc)\s+(?P<n>\w+)")],
    ".graphql": [re.compile(r"^(?P<i>\s*)(extend\s+)?(type|interface|input|enum|union|scalar|schema|directive|fragment|query|mutation|subscription)\b\s*(?P<n>[@\w]*)")],
    ".tf": [re.compile(r'^(?P<i>\s*)(resource|data|module|variable|output|provider|locals|terraform)\b\s*(?P<n>("[^"]*"\s*)*)')],
}
DSL_PATTERNS[".gql"] = DSL_PATTERNS[".graphql"]
DSL_PATTERNS[".hcl"] = DSL_PATTERNS[".tf"]

# language-agnostic-ish definition patterns (group 'n' = name)
PATTERNS = [
    re.compile(r"^(?P<i>\s*)(export\s+)?(default\s+)?(abstract\s+)?(async\s+)?(function\*?|class|interface|enum|type|namespace|module)\s+(?P<n>[\w$.]+)"),
    re.compile(r"^(?P<i>\s*)(export\s+)?(const|let|var)\s+(?P<n>[\w$]+)\s*(:[^=]+)?=\s*(async\s*)?(\([^)]*\)|[\w$]+)\s*(:[^=]+)?=>"),
    re.compile(r"^(?P<i>\s*)func\s+(\([^)]*\)\s*)?(?P<n>\w+)"),                                   # go
    re.compile(r"^(?P<i>\s*)(pub(\([^)]*\))?\s+)?(async\s+)?(unsafe\s+)?(fn|struct|enum|trait|impl|mod|type)\s+(?P<n>[\w<>:, ]+?)\s*[({<;:]"),  # rust
    re.compile(r"^(?P<i>\s*)((public|private|protected|internal|static|final|abstract|sealed|partial|override|virtual|async|readonly|open|data|suspend|inline)\s+)*(class|interface|struct|record|enum|object|fun|def)\s+(?P<n>\w+)"),
    re.compile(r"^(?P<i>\s*)((public|private|protected|internal|static|final|abstract|override|virtual|async|synchronized)\s+)+[\w<>\[\],.? ]+\s+(?P<n>\w+)\s*\((?:[^;]*$|[^)]*\)[^;{]*(?:\{.*\}|=>.*;)\s*$)"),  # java/c# methods (+ one-line bodies)
    re.compile(r"^(?P<i>)(?!(if|for|while|switch|return|else|do)\b)[A-Za-z_][\w:<>*&\s]*?\b(?P<n>[A-Za-z_]\w*(::\w+)?)\s*\([^;]*\)\s*(const\s*)?\{?\s*$"),  # c/c++ top-level fn
    re.compile(r"^(?P<i>\s+)(static\s+)?(async\s+)?(get\s+|set\s+)?\*?(?!(if|for|while|switch|catch|function|return)\b)(?P<n>#?[\w$]+)\s*\([^)]*\)\s*(:\s*[^{]+)?\{(\s*|.*\}\s*;?\s*)$"),  # js/ts class methods (+ one-line bodies)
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
    return nest(rx_spans(src, ext), depth)


def nest(spans, depth):
    """[(start, end, label)] -> [(indent, start, end, label)] nested by line containment, cut at `depth`."""
    spans = sorted(spans, key=lambda x: (x[0], -x[1]))
    out, stack = [], []
    for ln, end, s in spans:
        while stack and ln > stack[-1]:
            stack.pop()
        lvl = len(stack)
        if lvl < depth:
            out.append(("  " * lvl, ln, end, s))
        if end > ln:
            stack.append(end)
    return out


# ---------- adaptive map compaction (all languages) ----------
# The map is built at full detail; if it is over its token budget, detail is lowered step by step and the first
# level that fits is used. Levels: 0 full | 1 parameter noise out | 2 short leaf members folded | 3 parameter counts.
# Every symbol keeps its name and line range at every level: only signature detail is traded for tokens.
TYPE_FIRST = C_FAMILY | {".java", ".cs", ".dart", ".groovy"}            # `Type name`
NAME_FIRST = {".go"}                                                   # `name Type`
SELF_PARAMS = {"self", "&self", "&mut self", "mut self", "cls", "this", "&'a self", "&'a mut self"}
_C_PARAM = re.compile(r"^(?P<t>.*?[\w>\]\)*&.?])\s*(?<![\w])(?P<n>[*&]*\s*[A-Za-z_]\w*)(?P<a>\s*\[[^\]]*\])?$")
_C_WORDS = {"const", "volatile", "unsigned", "signed", "long", "short", "int", "char", "double", "float", "bool", "void",
            "auto", "struct", "class", "enum", "typename", "string", "object", "var", "dynamic"}


def _split_top(s, sep=","):
    parts, cur, d = [], "", 0
    for ch in s:
        d += ch in "([<{"
        d -= ch in ")]>}"
        if ch == sep and d == 0:
            parts.append(cur); cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [x.strip() for x in parts if x.strip()]


def _param_span(sig, ext=""):
    """(start, end) of the real parameter list: the '(' after the symbol name, skipping 'operator()' and a Go
    method receiver 'func (s *T) Name(...)'."""
    i = sig.find("(")
    if ext == ".go" and re.match(r"\s*func\s*\(", sig):
        k = sig.find(")", i)
        i = sig.find("(", k + 1) if k > 0 else -1
    while i >= 0 and sig[i:i + 2] == "()" and sig[i + 2:i + 3] == "(":
        i += 2
    if i < 0:
        return None
    d = 0
    for j in range(i, len(sig)):
        d += sig[j] in "([<{"
        d -= sig[j] in ")]>}"
        if d == 0:
            return i, j
    return None


def _top_colon(p):
    d = 0
    for k, ch in enumerate(p):
        d += ch in "([<{"
        d -= ch in ")]>}"
        if ch == ":" and d == 0 and p[k + 1:k + 2] != ":" and p[k - 1:k] != ":":
            return k
    return -1


def _short_param(p, ext):
    """One parameter without its noise; None drops it (self/this)."""
    if p.strip() in SELF_PARAMS or re.fullmatch(r"&?('\w+\s+)?(mut\s+)?self(\s*:.*)?", p.strip()):
        return None
    dflt = ""
    eq = _split_top(p, "=")
    if len(eq) > 1 and "=>" not in p and not p.strip().startswith("="):
        p, d = eq[0], "=".join(eq[1:]).strip()
        dflt = "=" + (d if len(d) <= 12 else "…")
    p = re.sub(r"^(@\w+(\([^)]*\))?\s+)+", "", p.strip())              # Java/Kotlin/TS decorators
    if re.fullmatch(r"\w+:", p):                                          # Ruby keyword arg `key:`
        return p + dflt
    k = _top_colon(p)
    if k > 0 and ext not in TYPE_FIRST:                                   # name: Type  (py, ts, rs, kt, swift, scala)
        words = p[:k].split()
        if ext == ".swift" and len(words) >= 2:                           # Swift: external label is what callers see
            return (words[-1] if words[-2] == "_" else words[-2]) + dflt
        return words[-1] + dflt
    if ext == ".php" or "$" in p:                                         # PHP: ?Type $name
        m = re.search(r"&?\.{0,3}\$\w+", p)
        return (m.group(0) if m else p) + dflt
    if ext in NAME_FIRST:                                                 # Go: name Type / variadic ...Type
        return p.split()[0] + dflt
    if ext in TYPE_FIRST:                                                 # Type name -> Type
        m = _C_PARAM.match(p)
        nm = m.group("n").lstrip("*& ") if m else ""
        if m and len(p.split()) >= 2 or (m and nm != p):
            if nm not in _C_WORDS and "(" not in m.group("n"):
                star = re.match(r"[*&]*", m.group("n").strip()).group(0)
                p = (m.group("t") + star).rstrip() + (m.group("a") or "").strip()
                p = re.sub(r"^(final|ref|in|out|params|readonly|scoped)\s+", lambda x: "" if x.group(1) in ("final", "readonly", "scoped") else x.group(0), p)
        return p + dflt
    return p + dflt


MODIFIERS = re.compile(r"\b(public|private|protected|internal|static|final|abstract|override|virtual|async|suspend|open|"
                       r"sealed|inline|export|default|pub(\([\w:]+\))?|unsafe|extern|readonly|synchronized|"
                       r"function|func|fun|fn|def|operator|constexpr|noexcept|explicit|_GLIBCXX\w*)\s+")


def shrink_sig(sig, ext, level):
    sp = _param_span(sig, ext)
    if not sp:
        return sig
    i, j = sp
    if KIND_RE.search(sig[:i]) or re.match(r"\s*(class|struct|enum|interface|record)\b", sig):
        return MODIFIERS.sub("", sig) if level >= 2 else sig      # class X(Base) / record R(int a): bases, not params
    params = _split_top(sig[i + 1:j])
    if level >= 2:
        head = MODIFIERS.sub("", sig[:i])
        if ext == ".go":                                              # (s *T) Name -> T.Name
            head = re.sub(r"^\s*\(\s*\w*\s*\*?\s*([\w.\[\]]+)\s*\)\s*", r"\1.", head)
        if level >= 3 and ext in TYPE_FIRST:                          # Optional<R> load( -> load(
            m = re.search(r"(~?[\w$]+(?:::~?[\w$]+)*|operator\s*\S+)\s*$", head)
            if m and m.start() > 0 and not KIND_RE.search(head):
                head = head[m.start():]
        sig, j, i = head + sig[i:], j - (i - len(head)), len(head)
        tail = re.sub(r"(\s+[A-Z_][A-Z0-9_]{3,}(\([^)]*\))?)+\s*$", "", sig[j + 1:])  # trailing macros
        sig = sig[:j + 1] + tail
    if level >= 3:
        params = [x for x in (_short_param(p, ext) for p in params) if x is not None]
        inner = f"…{len(params)}" if params else ""
    else:
        inner = ", ".join(x for x in (_short_param(p, ext) for p in params) if x is not None)
    return sig[:i + 1] + inner + sig[j:]


def strip_param_names(sig):
    """C/C++ helper kept for callers/tests: 'f(const T& __x, int __n = 0)' -> 'f(const T&, int=0)'."""
    return shrink_sig(sig, ".cpp", 1)


KIND_RE = re.compile(r"\b(?:class|struct|enum|interface|trait|type|impl|record|object|module|protocol|extension|"
                     r"namespace|union|typedef)\s+([\w$.:<>]+)")


def _name(s):
    if "(" not in s:
        m = KIND_RE.search(s)
        if m:
            return m.group(1)
    m = re.search(r"([~\w$.:<>-]+?)\s*\(", s) or re.search(r"([~\w$.:<>-]+)\s*$", s)
    nm = m.group(1) if m else (s.split() or [s])[0]
    return nm.split("::")[-1] if "::" in nm and not nm.endswith("::") else nm


def fold_short(syms, max_lines=3):
    """Consecutive short leaf members (<= max_lines lines, no children) at one indent -> one line, names + lines."""
    out, i, n = [], 0, len(syms)
    leaf = lambda k: k + 1 >= n or len(syms[k + 1][0]) <= len(syms[k][0])  # noqa: E731
    short = lambda k: syms[k][1] and (syms[k][2] or syms[k][1]) - syms[k][1] + 1 <= max_lines and leaf(k)  # noqa: E731
    while i < n:
        if not short(i):
            out.append(syms[i]); i += 1; continue
        j = i
        while j < n and short(j) and syms[j][0] == syms[i][0]:
            j += 1
        if j - i < 3:
            out += syms[i:j]; i = j; continue
        groups = {}
        for ind, a, b, s in syms[i:j]:
            groups.setdefault(_name(s), []).append(a)
        txt = " · ".join(f"{k} L{','.join(map(str, v))}" for k, v in groups.items())
        out.append((syms[i][0], 0, 0, f"kisa ({j - i}, <= {max_lines} satir): {txt}"))
        i = j
    return out


def compact(syms, ext, budget, level=None):
    """Lowest detail loss that fits the token budget. -> (syms, level used)."""
    cost = lambda ss: sum(len(x[0]) + len(x[3]) + 12 for x in ss) / 3.5  # noqa: E731
    levels = [level] if level is not None else [0, 1, 2, 3]
    best = syms
    for lv in levels:
        ss = syms
        if lv >= 1:
            ss = [(ind, a, b, shrink_sig(s, ext, lv) if a else s) for ind, a, b, s in ss]
        if lv >= 2:
            ss = fold_short(ss)
        best = ss
        if cost(ss) <= budget:
            return ss, lv
    return best, levels[-1]


def rx_spans(src, ext=""):
    lines = src.splitlines()
    cfam = ext in C_FAMILY
    patterns = C_PATTERNS if cfam else DSL_PATTERNS.get(ext, PATTERNS)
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
                start = i
                if cfam and s.startswith(":"):        # ctor init list: the name is on the line(s) above
                    k = i - 2
                    while k >= 0 and not lines[k].strip():
                        k -= 1
                    prev = lines[k].strip() if k >= 0 else ""
                    if "(" not in prev or prev.endswith((";", "}")):
                        break
                    s, start = prev, k + 1
                k, sig = i, s                         # signature spread over lines: join until parens balance
                while sig.count("(") > sig.count(")") and k < min(len(lines), i + 8):
                    sig += " " + lines[k].strip()
                    k += 1
                found.append((len(m.group("i").expandtabs(4)), start, sig[:400]))
                break
    if not found:
        return []
    braces = ext not in INDENT_LANGS
    clean = strip_code(lines) if braces else None
    spans = []
    for idx, (ind, ln, s) in enumerate(found):
        end = brace_end(clean, ln - 1) if braces else None
        if end is not None and end < 0:    # body-less declaration ending with ';' at line -end
            if cfam:                       # C/C++: prototypes/forward decls are noise
                continue
            end = -end                     # rust `struct X(u32);`, trait `fn f();`, multi-line `type X = ...;`
        if end is None:                    # fallback: until next symbol of same-or-lower indent
            end = len(lines)
            for ind2, ln2, _ in found[idx + 1:]:
                if ind2 <= ind:
                    end = ln2 - 1
                    break
            while end > ln and not lines[end - 1].strip():
                end -= 1
        spans.append((ln, end, s.rstrip("{ ").rstrip()))
    return spans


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
                return i + 1 if j == i else -(j + 1)   # one-liner (e.g. arrow fn) vs. multi-line declaration
        if not seen and j - i >= lookahead:
            return None
    return None


def symbols(path, src, depth, imports):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".py":
        r = py_symbols(src, depth, imports)
        if r is not None:
            return r
    if ext in (".svelte", ".vue"):
        return nest(sfc_spans(src, ext), depth)
    return rx_symbols(src, depth, ext)


# ---------- Svelte / Vue single-file components ----------
SFC_LANDMARKS = {"template", "section", "header", "footer", "main", "nav", "aside", "article", "form", "dialog",
                 "table", "ul", "ol", "details", "menu", "slot"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SFC_ATTRS = re.compile(r"""\s((?:class|id|v-if|v-else-if|v-else|v-for|v-show|slot|name|bind:this|use:\w+)(?:=(?:"[^"]*"|'[^']*'|\{[^}]*\}|[^\s>]+))?)""")
SFC_BLOCK = re.compile(r"<(script|style)\b([^>]*)>(.*?)</\1\s*>", re.S | re.I)


def sfc_spans(src, ext):
    """<script>/<style> blocks, script symbols (TS/JS rules) and the template's main blocks, all with line ranges."""
    import bisect
    starts = [0] + [m.end() for m in re.finditer(r"\n", src)]
    line_of = lambda off: bisect.bisect_right(starts, off)            # noqa: E731  1-based
    spans, tmpl = [], list(src)
    for m in SFC_BLOCK.finditer(src):
        kind, attrs, body = m.group(1).lower(), m.group(2), m.group(3)
        a, b = line_of(m.start()), line_of(m.end() - 1)
        attrs = " ".join(attrs.split())
        if kind == "style":
            spans.append((a, b, f"<style{(' ' + attrs) if attrs else ''}>  ({body.count('{')} kural)"))
        else:
            spans.append((a, b, f"<script{(' ' + attrs) if attrs else ''}>"))
            masked = "\n".join(l if a < i < b else "" for i, l in enumerate(src.splitlines(), 1))
            spans.extend(rx_spans(masked, ".ts"))
        for k in range(m.start(), m.end()):                           # blank out for the template scan
            if tmpl[k] != "\n":
                tmpl[k] = " "
    spans.extend(template_spans("".join(tmpl), line_of, ext == ".svelte"))
    return spans


def template_spans(t, line_of, svelte):
    out, stack, i, n = [], [], 0, len(t)   # stack: [kind, name, start_line, label, notable]

    def close(idx, end_off):
        for k in range(len(stack) - 1, idx - 1, -1):
            kind, name, ln, label, notable = stack.pop()
            if notable:
                out.append((ln, line_of(end_off), label))

    def el_depth():
        return sum(1 for s in stack if s[0] == "el" and s[1] != "template")

    while i < n:
        c = t[i]
        if c == "<":
            if t.startswith("<!--", i):
                j = t.find("-->", i)
                i = n if j < 0 else j + 3
                continue
            m = re.match(r"<(/?)([A-Za-z][\w.:-]*)", t[i:i + 120])
            if not m:
                i += 1
                continue
            j, depth, q = i + m.end(), 0, None
            while j < n:                                              # tag end: skip > inside quotes / {expr}
                ch = t[j]
                if q:
                    q = None if ch == q else q
                elif ch in "\"'`":
                    q = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                elif ch == ">" and depth <= 0:
                    break
                j += 1
            tag, closing, name = t[i:j + 1], m.group(1), m.group(2)
            if closing:
                idx = next((k for k in range(len(stack) - 1, -1, -1) if stack[k][0] == "el" and stack[k][1] == name), None)
                if idx is not None:
                    close(idx, j)
            else:
                attrs = " ".join(a for a in SFC_ATTRS.findall(" ".join(tag.split())))
                label = f"<{name}{(' ' + attrs[:90]) if attrs else ''}>"
                comp = name[0].isupper() or "-" in name or "." in name
                d = el_depth()
                notable = (name.lower() in SFC_LANDMARKS or (comp and d <= 3) or ("v-if" in attrs or "v-for" in attrs)
                           or (("class=" in attrs or "id=" in attrs) and d <= 2))
                if tag.rstrip(">").rstrip().endswith("/") or name.lower() in VOID_TAGS:
                    if notable and (comp or d <= 1):
                        out.append((line_of(i), line_of(j), label))
                else:
                    stack.append(["el", name, line_of(i), label, notable])
            i = j + 1
        elif c == "{" and svelte:
            m = re.match(r"\{([#:/@])(\w+)([^}]*)\}", t[i:i + 300])
            if m and m.group(1) == "#":
                stack.append(["blk", m.group(2), line_of(i), " ".join(m.group(0).split())[:100], True])
            elif m and m.group(1) == "/":
                idx = next((k for k in range(len(stack) - 1, -1, -1) if stack[k][0] == "blk" and stack[k][1] == m.group(2)), None)
                if idx is not None:
                    close(idx, i + m.end() - 1)
            i += m.end() if m else 1
        else:
            i += 1
    close(0, n - 1)
    return out


# ---------- struct / enum / interface fields ----------
FIELD_OWNER = re.compile(r"\b(struct|enum|interface|union|trait)\b|\btype\s+[\w$]+(<[^=]*>)?\s*=\s*\{?\s*$")
FIELD_RX = re.compile(r"^(?:(?:pub(?:\([^)]*\))?|readonly|public|private|protected|static|declare)\s+)*([\w$]+\??)\s*:\s*(.+?)[,;]?$")
VARIANT_RX = re.compile(r"^([A-Za-z_]\w*)\s*(\(|\{|=|,|$)")
CFIELD_RX = re.compile(r"^(?:[\w:<>,\s*&]+?)\s+\**([A-Za-z_]\w*)\s*(\[[^\]]*\])?\s*(?::\s*\d+)?\s*;$")
METHOD_RX = re.compile(r"^(?:(?:pub|async|readonly|static)\s+)*(?:fn\s+)?([\w$]+)\??\s*[(<]")


def fields_of(clean, a, b, label, maxn=40):
    """Members one brace-level inside lines a..b (1-based): 'name: type', enum variants, C fields, method names."""
    depth, items = 0, []
    is_enum = re.search(r"\benum\b", label) is not None
    for k in range(a - 1, min(b, len(clean))):
        l = clean[k]
        s = l.strip()
        if depth == 1 and s and not s.startswith(("#[", "@", "}", "#")):
            m = FIELD_RX.match(s)
            if m and not is_enum:
                items.append(f"{m.group(1)}: {' '.join(m.group(2).split())[:40]}")
            elif is_enum and VARIANT_RX.match(s):
                v = VARIANT_RX.match(s)
                items.append(v.group(1) + {"(": "(..)", "{": "{..}"}.get(v.group(2), ""))
            elif CFIELD_RX.match(s):
                items.append(CFIELD_RX.match(s).group(1))
            elif METHOD_RX.match(s):
                items.append(METHOD_RX.match(s).group(1) + "()")
        depth += l.count("{") - l.count("}")
        if k > a - 1 and depth <= 0:
            break
    if not items:
        return None
    more = f" … +{len(items) - maxn}" if len(items) > maxn else ""
    return f"{len(items)} uye: " + ", ".join(items[:maxn]) + more


def py_fields(src):
    """{class start line: 'a: int, b, ...'} for Python classes (annotated / assigned class attributes)."""
    res = {}
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return res
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef):
            items = []
            for s in n.body:
                if isinstance(s, ast.AnnAssign):
                    items.append(f"{ast.unparse(s.target)}: {ast.unparse(s.annotation)[:40]}")
                elif isinstance(s, ast.Assign):
                    items += [ast.unparse(t) for t in s.targets]
            if items:
                res[n.decorator_list[0].lineno if n.decorator_list else n.lineno] = f"{len(items)} uye: " + ", ".join(items[:40])
    return res


def fmt(syms, extra=None):
    """One line per symbol; consecutive siblings with the identical signature (overloads, #if branches)
    share one line listing every range."""
    out, i = [], 0
    rng = lambda a, b: f"L{a}" + (f"-{b}" if b and b != a else "")  # noqa: E731
    while i < len(syms):
        ind, a, b, s = syms[i]
        if a == 0:
            out.append(f"  {ind}{s[:400]}")
            i += 1
            continue
        if len(s) > 150:
            s = s[:149] + "…"
        group = [(a, b)]
        j = i + 1
        while (j < len(syms) and syms[j][0] == ind and syms[j][3] == s and syms[j][1]
               and not (extra and (a in extra or syms[j][1] in extra))):
            group.append((syms[j][1], syms[j][2]))
            j += 1
        out.append(f"  {ind}" + ", ".join(rng(x, y) for x, y in group) + f"  {s}")
        if extra and a in extra:
            out.append(f"  {ind}    ↳ {extra[a]}")
        i = j
    return out


def filter_syms(syms, rx, extra=None):
    """Keep symbols whose label (or member list) matches rx, plus their enclosing symbols."""
    keep, anc, by_member = [], [], {}
    for sym in syms:
        lvl = len(sym[0]) // 2
        anc = anc[:lvl]
        hit_name = rx.search(sym[3])
        hit_member = extra and rx.search(extra.get(sym[1], ""))
        if hit_name or hit_member:
            for p in anc:
                if p not in keep:
                    keep.append(p)
            keep.append(sym)
            if hit_member and not hit_name:
                by_member[sym[1]] = extra[sym[1]]
        anc.append(sym)
    return keep, by_member


def member_map(path, src, syms):
    if path.endswith(".py"):
        return py_fields(src)
    clean = strip_code(src.splitlines())
    res = {}
    for ind, a, b, s in syms:
        if a and b and b > a and FIELD_OWNER.search(s):
            f = fields_of(clean, a, b, s)
            if f:
                res[a] = f
    return res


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
    ap.add_argument("--grep", "--name", dest="grep", metavar="REGEX",
                    help="yalnizca adi eslesen semboller (+ icinde olduklari class/impl/struct); klasorde yalnizca eslesen dosyalar")
    ap.add_argument("--fields", action="store_true", help="struct/enum/interface/type/class uyelerini (alan, varyant) de listele")
    ap.add_argument("--max-lines", type=int, default=200, help="cikti satir siniri (0 = sinirsiz)")
    ap.add_argument("--page", type=int, default=1, help="--max-lines'lik sayfa no")
    ap.add_argument("--detail", type=int, choices=range(0, 4), help="0=tam imza ... 3=en kisa (varsayilan: butceye gore otomatik)")
    ap.add_argument("--budget", type=int, help="harita token butcesi (varsayilan: dosyanin %%5'i, en az 400)")
    a = ap.parse_args()
    if not os.path.exists(a.path):
        sys.exit(f"Bulunamadi: {a.path}")
    rx = None
    if a.grep:
        try:
            rx = re.compile(a.grep, re.I)
        except re.error as e:
            sys.exit(f"Gecersiz --grep regex: {e}")
    out = []

    levels_used = []

    def one(path, src, depth, imports):
        syms = symbols(path, src, depth, imports)
        extra = member_map(path, src, syms) if a.fields or rx else None
        shown = extra if a.fields else None
        if rx:
            syms, by_member = filter_syms(syms, rx, extra)
            shown = shown or by_member
        n = len(syms)
        if not rx and not a.fields and a.detail != 0:
            budget = a.budget if a.budget else max(400, len(src) / 3.5 * 0.05)
            syms, lv = compact(syms, os.path.splitext(path)[1].lower(), budget, None if a.detail is None else 4 - a.detail)
            levels_used.append(lv)
        return fmt(syms, shown), n

    if os.path.isfile(a.path):
        src = read_text(a.path)
        if src is None:
            sys.exit("ikili dosya")
        out.append(f"{a.path} ({len(src.splitlines())} satir, ~{int(len(src)/3.5)} token)"
                   + (f"  [--grep {a.grep}]" if rx else ""))
        sfc = a.path.lower().endswith((".svelte", ".vue"))
        lines, n = one(a.path, src, 12 if rx else max(a.depth, 6 if sfc else 3), True)
        out += lines if n else ["  (eslesen sembol yok; textview.py grep ile metinde ara)" if rx else "  (sembol bulunamadi)"]
        if levels_used and levels_used[0]:
            out.append(f"[harita sikistirildi, seviye {levels_used[0]}: "
                       + ["", "parametre turu/adi gurultusu atildi", "+ kisa uyeler katlandi", "+ parametreler sayiya indi"][levels_used[0]]
                       + "; tam imza: --detail 0 ya da --grep AD]")
        page_out(out, a)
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
    total_lines = total_tok = matched = 0
    for rel, f in (sel if rx else sel[: a.max_files]):
        src = read_text(f)
        if src is None:
            continue
        n = len(src.splitlines())
        total_lines += n; total_tok += int(len(src) / 3.5)
        if rx:
            lines, k = one(rel, src, 12, False)
            if k:
                matched += 1
                out.append(f"{rel} ({n})")
                out += lines
            continue
        out.append(f"{rel} ({n})")
        if not a.no_symbols:
            out += one(rel, src, 1 if len(sel) > 40 else a.depth, a.imports)[0]
    out.append(f"\n[{len(sel)} kod dosyasi ({how}), {total_lines} satir, tamami okunursa ~{total_tok} token; "
               f"atlanan uretilmis/kilit: {skipped}; kod disi: {other} (--all ile goster)]"
               + (f"\n[--grep {a.grep}: {matched} dosyada eslesme]" if rx else "")
               + (f"\n[ilk {a.max_files} dosya gosterildi; -g ya da --grep ile daralt]" if not rx and len(sel) > a.max_files else ""))
    page_out(out, a)


def page_out(out, a):
    if a.max_lines <= 0 or len(out) <= a.max_lines:
        print("\n".join(out))
        return
    pages = (len(out) + a.max_lines - 1) // a.max_lines
    p = min(max(a.page, 1), pages)
    s = (p - 1) * a.max_lines
    print("\n".join(out[s:s + a.max_lines]))
    print(f"\n[sayfa {p}/{pages}: satir {s + 1}-{min(s + a.max_lines, len(out))} / {len(out)}"
          + (f"; sonraki: --page {p + 1}" if p < pages else "")
          + "; daraltmak icin --grep AD, --depth 1 ya da -g]")


if __name__ == "__main__":
    main()
