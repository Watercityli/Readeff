#!/usr/bin/env python3
"""Per-language code-map benchmark: symbol errors, address loss, reading loss and map size.

    python docs/bench/lang_eval.py            # prints the table, writes docs/bench/lang_eval.json

For each of 12 languages it writes the same synthetic file (6 classes x [1 one-line member, 4 getters,
10 multi-line methods with long signatures]), so the exact set of definition lines is known, then checks:
  missed     definition lines absent from the full map (codemap --detail 0)
  false      map entries that are not definition lines
  addr_lost  line addresses of the full map missing from the adaptive (default) map
  lossless   verify.py on the file says KAYIP YOK
  full_pct / auto_pct  map size as % of the file (characters; the token ratio is the same to within ~1 pt)
Stdlib only."""
import json, os, random, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "scripts")
NAMES = ["load", "save", "parse", "render", "update", "compute", "validate", "flush", "resolve", "dispatch"]
LANGS = [".cpp", ".cs", ".go", ".java", ".js", ".kt", ".php", ".py", ".rb", ".rs", ".swift", ".ts"]

ONE = {".cpp": "    int size() const { return n_; }\n", ".cs": "    public int Size() => n;\n",
       ".java": "    public int size() { return n; }\n", ".ts": "  size(): number { return this.n; }\n",
       ".js": "  size() { return this.n; }\n", ".kt": "    fun size(): Int = n\n",
       ".swift": "    func size() -> Int { return n }\n", ".php": "    public function size(): int { return $this->n; }\n",
       ".rs": "    pub fn size(&self) -> usize { self.n }\n", ".go": "func (s *ServiceX) Size() int { return s.n }\n",
       ".py": "    def size(self): return self.n\n", ".rb": "  def size; @n; end\n"}


def body(n, ind, c="//"):
    return "".join(f"{ind}    {c} step {k}: process item and update state accordingly\n" for k in range(n))


def cap(s):
    return s[:1].upper() + s[1:]


SPEC = {   # ext: (class header, method, getter, class end)
    ".cpp": (lambda c: f"class {c} {{\npublic:\n",
             lambda m, n: f"    std::optional<Response> {m}(const RequestContext& context, std::vector<Item>& items, int limit = 100)\n    {{\n{body(n, '    ')}        return std::nullopt;\n    }}\n\n",
             lambda g: f"    int get_{g}() const {{ return {g}_; }}\n", "};\n"),
    ".cs": (lambda c: f"public class {c}\n{{\n",
            lambda m, n: f"    public async Task<Response> {cap(m)}Async(RequestContext context, IReadOnlyList<Item> items, CancellationToken token = default)\n    {{\n{body(n, '    ')}        return null;\n    }}\n\n",
            lambda g: f"    public int Get{cap(g)}() {{ return {g}; }}\n", "}\n"),
    ".go": (lambda c: f"type {c} struct {{\n    db *sql.DB\n}}\n\n",
            lambda m, n: f"func (s *ServiceX) {cap(m)}(ctx context.Context, req *Request, opts ...Option) (*Response, error) {{\n{body(n, '')}    return nil, nil\n}}\n\n",
            lambda g: f"func (s *ServiceX) Get{cap(g)}() int {{ return s.{g} }}\n", ""),
    ".java": (lambda c: f"public class {c} {{\n",
              lambda m, n: f"    public Optional<Response> {m}(final RequestContext context, @NonNull Map<String, List<Item>> items, int limit) {{\n{body(n, '    ')}        return Optional.empty();\n    }}\n\n",
              lambda g: f"    public int get{cap(g)}() {{\n        return {g};\n    }}\n", "}\n"),
    ".js": (lambda c: f"export class {c} {{\n",
            lambda m, n: f"  async {m}(context, items, limit = 100) {{\n{body(n, '  ')}    return null;\n  }}\n\n",
            lambda g: f"  get{cap(g)}() {{\n    return this.{g};\n  }}\n", "}\n"),
    ".kt": (lambda c: f"class {c}(private val repo: Repository) {{\n",
            lambda m, n: f"    suspend fun {m}(context: RequestContext, items: List<Item>, limit: Int = 100): Result<Response> {{\n{body(n, '    ')}        return Result.success(Response())\n    }}\n\n",
            lambda g: f"    fun get{cap(g)}(): Int {{\n        return {g}\n    }}\n", "}\n"),
    ".php": (lambda c: f"class {c}\n{{\n",
             lambda m, n: f"    public function {m}(RequestContext $context, array $items, int $limit = 100): ?Response\n    {{\n{body(n, '    ')}        return null;\n    }}\n\n",
             lambda g: f"    public function get{cap(g)}(): int\n    {{\n        return $this->{g};\n    }}\n", "}\n"),
    ".py": (lambda c: f"class {c}:\n",
            lambda m, n: f"    def {m}(self, context: RequestContext, items: list[Item], limit: int = 100) -> Response:\n{body(n, '    ', '#')}        return Response()\n\n",
            lambda g: f"    def get_{g}(self) -> int:\n        return self.{g}\n\n", ""),
    ".rb": (lambda c: f"class {c}\n",
            lambda m, n: f"  def {m}(context, items, limit: 100)\n{body(n, '  ', '#')}    nil\n  end\n\n",
            lambda g: f"  def {g}\n    @{g}\n  end\n", "end\n"),
    ".rs": (lambda c: f"pub struct {c} {{\n    db: Db,\n}}\n\nimpl {c} {{\n",
            lambda m, n: f"    pub async fn {m}(&mut self, context: &RequestContext, items: Vec<Item>, limit: usize) -> Result<Response, Error> {{\n{body(n, '    ')}        Ok(Response::default())\n    }}\n\n",
            lambda g: f"    pub fn {g}(&self) -> i32 {{\n        self.{g}\n    }}\n", "}\n"),
    ".swift": (lambda c: f"final class {c} {{\n",
               lambda m, n: f"    func {m}(with context: RequestContext, items: [Item], limit: Int = 100) async throws -> Response {{\n{body(n, '    ')}        return Response()\n    }}\n\n",
               lambda g: f"    func get{cap(g)}() -> Int {{\n        return {g}\n    }}\n", "}\n"),
    ".ts": (lambda c: f"export class {c} {{\n",
            lambda m, n: f"  async {m}(context: RequestContext, items: Item[], limit: number = 100): Promise<Response> {{\n{body(n, '  ')}    return new Response();\n  }}\n\n",
            lambda g: f"  get{cap(g)}(): number {{\n    return this.{g};\n  }}\n", "}\n"),
}

NRX = re.compile(r"\b(Service\d|ServiceX|" + "|".join(NAMES + [cap(n) for n in NAMES]) + r"|\w*[Ff]ield\d|[Ss]ize)(Async)?\b")
BODY = ("//", "#", "return", "@", "self.", "Ok(", "nil", "db", "}", "end", "{", "public:", "$this")


def write_sample(ext, d):
    rnd = random.Random(1)
    head, meth, getter, end = SPEC[ext]
    out = []
    for c in range(6):
        out.append(head(f"Service{c}"))
        out.append(ONE[ext])
        out += [getter(f"field{g}") for g in range(4)]
        out += [meth(m, rnd.randint(6, 25)) for m in NAMES]
        out.append(end)
    path = os.path.join(d, "sample" + ext)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(out))
    return path


def run(script, *args):
    env = {**os.environ, "READEFF_NO_LEDGER": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, "-P", os.path.join(SCRIPTS, script), *args],
                          capture_output=True, env=env).stdout.decode("utf-8", "replace")


def map_starts(m):
    out = set()
    for l in m.splitlines()[1:]:
        for first, rest in re.findall(r"L(\d+)(?:-\d+)?((?:,\s*L?\d+(?:-\d+)?)*)", l):
            out.add(int(first))
            out |= {int(x) for x in re.findall(r"(\d+)(?:-\d+)?", rest)}
    return out


def evaluate(ext, d):
    path = write_sample(ext, d)
    src = open(path, encoding="utf-8").read()
    want = {i for i, l in enumerate(src.splitlines(), 1)
            if l.strip() and not l.strip().startswith(BODY) and NRX.search(l)}
    full, auto = run("codemap.py", path, "--detail", "0", "--max-lines", "0"), run("codemap.py", path, "--max-lines", "0")
    got, kept = map_starts(full), map_starts(auto)
    lv = re.search(r"seviye (\d)", auto)
    body_len = lambda m: len("\n".join(m.splitlines()[1:]))  # noqa: E731  (without the file-name header line)
    return dict(symbols=len(want), missed=len(want - got), false=len(got - want), addr_lost=len(got - kept),
                lossless="KAYIP YOK" in run("verify.py", path),
                full_pct=round(100 * body_len(full) / len(src), 1), auto_pct=round(100 * body_len(auto) / len(src), 1),
                level=int(lv.group(1)) if lv else 0)


def main():
    res = {}
    with tempfile.TemporaryDirectory() as d:
        for ext in LANGS:
            r = res[ext] = evaluate(ext, d)
            print(f"{ext:7} sembol {r['symbols']:3}  kacan {r['missed']}  yanlis {r['false']}  adres-kaybi {r['addr_lost']}  "
                  f"verify {'KAYIP YOK' if r['lossless'] else 'EKSIK'}  harita %{r['full_pct']} -> %{r['auto_pct']} (seviye {r['level']})")
    with open(os.path.join(HERE, "lang_eval.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
    bad = sum(r["missed"] + r["false"] + r["addr_lost"] + (not r["lossless"]) for r in res.values())
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
