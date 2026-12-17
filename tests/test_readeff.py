"""Readeff regression tests. Stdlib only:  python -m unittest discover -s tests -v

The central guarantee is tested per format: `verify.py` (readeff output vs an independent raw extraction)
must report no missing words, and marker words hidden in places careless readers skip must appear."""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, HERE)
import fixtures  # noqa: E402

PDFTOTEXT = shutil.which("pdftotext") or next(
    (p for p in (r"C:\Program Files\Git\mingw64\bin\pdftotext.exe", r"C:\Program Files\Git\usr\bin\pdftotext.exe")
     if os.path.exists(p)), None)


def run(script, *args, ok=True):
    env = {**os.environ, "READEFF_STATE": T.state, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-P", os.path.join(SCRIPTS, script), *args], capture_output=True, env=env)
    out = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    if ok and r.returncode != 0:
        raise AssertionError(f"{script} {args} -> exit {r.returncode}\n{out[-3000:]}")
    return out, r.returncode


class T(unittest.TestCase):
    tmp = state = fx = None

    @classmethod
    def setUpClass(cls):
        T.tmp = tempfile.mkdtemp(prefix="readeff_test_")
        T.state = os.path.join(T.tmp, "state")
        T.fx = fixtures.build(os.path.join(T.tmp, "fx"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(T.tmp, ignore_errors=True)

    def f(self, name):
        return os.path.join(T.fx, name)

    # ------------------------------------------------------------ lossless
    def assert_lossless(self, name):
        out, rc = run("verify.py", self.f(name), ok=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("KAYIP YOK", out)

    def test_verify_every_format(self):
        names = ["rapor.docx", "sunum.pptx", "tablo.xlsx", "mail.eml", "analiz.ipynb", "page.html", "guide.md",
                 "app.log", "data.csv", "engine.rs", "types.ts", "Sohbet.svelte", "mixed.txt", "lic.c", "api.proto",
                 "belge.rtf", "ayar.json", "ayar.toml", "veri.xml", "dukkan.sqlite"]
        if PDFTOTEXT:
            names.append("kilavuz.pdf")
        for n in names:
            with self.subTest(n):
                self.assert_lossless(n)

    def assert_markers(self, out, words, name):
        low = out.lower()
        missing = [w for w in words if w.lower() not in low]
        self.assertFalse(missing, f"{name}: readeff ciktisinda yok: {missing}")

    def test_docx_hidden_places(self):
        out, _ = run("docview.py", "text", self.f("rapor.docx"), "--max-tokens", "0")
        self.assert_markers(out, ["zebra", "kaplan", "aslan", "leopar", "penguen", "flamingo", "papagan", "gizli sirket",
                                  "gizli adres", "Subat", "eklenmis", "Parcali kelime"], "docx")
        self.assertEqual(out.lower().count("zebra"), 1, "mc:Fallback kopyasi tekrar edilmemeli")

    def test_pptx_hidden_places(self):
        out, _ = run("docview.py", "text", self.f("sunum.pptx"), "--max-tokens", "0")
        self.assert_markers(out, ["kartal", "baykus", "yunus", "ahtapot", "karinca", "Guney", "13", "Gider"], "pptx")
        self.assertEqual(out.lower().count("baykus"), 1)

    def test_eml_quotes_attachments_forwarded(self):
        out, _ = run("docview.py", "text", self.f("mail.eml"), "--max-tokens", "0")
        self.assert_markers(out, ["kanguru", "koala", "gergedan", "Rapor hakkinda", "ali@example.com"], "eml")

    def test_ipynb_outputs(self):
        out, _ = run("docview.py", "text", self.f("analiz.ipynb"), "--max-tokens", "0")
        self.assert_markers(out, ["    girintili", "tavuskusu", "--outputs ile artir"], "ipynb")
        out, _ = run("docview.py", "text", self.f("analiz.ipynb"), "--max-tokens", "0", "--outputs", "0")
        self.assert_markers(out, ["yarasa"], "ipynb --outputs 0")

    def test_verify_catches_loss(self):
        """verify must FAIL when content really is missing (guards against a verify that always passes)."""
        sys.path.insert(0, SCRIPTS)
        import verify
        self.assertFalse(verify.compare("alpha beta gamma", "alpha gamma", 3))
        self.assertTrue(verify.compare("alpha beta", "beta alpha extra", 3))

    def test_rtf_reader(self):
        out, _ = run("docview.py", "text", self.f("belge.rtf"), "--max-tokens", "0")
        self.assert_markers(out, ["Türkçe", "şeker", "ışık", "Baglanti metni", "ikinci hucre", "ayi", "sincap"], "rtf")
        self.assertNotIn("Calibri", out)
        self.assertNotIn("Gizli Uretici", out)

    def test_xml_get_width_signposted(self):
        out, _ = run("dataview.py", "get", self.f("veri.xml"), "ozet")
        self.assertIn("--width 0", out)
        self.assertNotIn("baykus", out)
        out, _ = run("dataview.py", "get", self.f("veri.xml"), "ozet", "--width", "0")
        self.assertIn("baykus", out)

    @unittest.skipUnless(PDFTOTEXT, "pdftotext yok")
    def test_pdf_verify_cross_check(self):
        out, rc = run("verify.py", self.f("kilavuz.pdf"), ok=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("ikinci cikarici", out)

    def test_read_ledger_hook(self):
        def hook(inp):
            subprocess.run([sys.executable, "-P", os.path.join(SCRIPTS, "read_ledger.py")], input=json.dumps(inp).encode(),
                           capture_output=True, env={**os.environ, "READEFF_STATE": T.state})
        f = self.f("types.ts")
        run("readeff.py", "coverage", f, "--reset", ok=False)
        hook({"tool_name": "Read", "tool_input": {"file_path": f}})
        out, rc = run("readeff.py", "coverage", f, ok=False)
        self.assertEqual(rc, 0, out)
        big = self.f("mixed.txt")
        run("readeff.py", "coverage", big, "--reset", ok=False)
        hook({"tool_name": "Read", "tool_input": {"file_path": big}})                       # may be cut by Read: not claimed
        hook({"tool_name": "Read", "tool_input": {"file_path": big, "offset": 5, "limit": 10}})
        hook({"tool_name": "Read", "tool_input": {"file_path": big, "offset": 100, "limit": 50},
              "tool_response": {"type": "text", "file": {"startLine": 100, "numLines": 50, "totalLines": 9001}}})
        out, rc = run("readeff.py", "coverage", big, ok=False)
        self.assertEqual(rc, 1)
        self.assertIn("okunan 5-14,100-149", out)

    def test_collapse_runs_map_only(self):
        sys.path.insert(0, SCRIPTS)
        from _common import collapse_runs
        lines = ["L1 Giris"] + [f"  L{3+i*4} Bolum {i}  (~19{i} tok)" for i in range(1, 11)] + ["L99 Son"]
        out = collapse_runs(lines)
        self.assertEqual(out[0], "L1 Giris")
        self.assertEqual(out[-1], "L99 Son")
        self.assertIn("Bolum 1 ", out[1] + " ")
        self.assertIn("Bolum 10", out[-2])
        self.assertTrue(any("8 tekrar" in l for l in out), out)
        self.assertEqual(collapse_runs(["a", "b", "c"]), ["a", "b", "c"])

    def test_codemap_ctor_names_and_overloads(self):
        src = ("struct It {\n  It() noexcept\n  : _M_node() { }\n\n  int f(int a)\n  { return a; }\n"
               "  int f(int a)\n  { return -a; }\n};\n")
        p = os.path.join(T.tmp, "ctor.cpp")
        with open(p, "w") as f:
            f.write(src)
        out, _ = run("codemap.py", p)
        self.assertIn("It() noexcept", out)
        self.assertNotIn(": _M_node()", out)
        self.assertRegex(out, r"L5-6, L7-8\s+int f\(int a\)")

    @unittest.skipUnless(PDFTOTEXT, "pdftotext yok")
    def test_pdf_page_cache(self):
        sys.path.insert(0, SCRIPTS)
        os.environ["READEFF_STATE"] = T.state
        import pdftool
        a = pdftool.extract_pages(self.f("kilavuz.pdf"))
        b = pdftool.extract_pages(self.f("kilavuz.pdf"))          # from cache
        self.assertEqual(a, b)
        self.assertTrue(os.listdir(os.path.join(T.state, "pdf")))

    def test_probe_pipe_closed_quietly(self):
        r = subprocess.run(f'"{sys.executable}" -P "{os.path.join(SCRIPTS, "readeff.py")}" "{self.f("guide.md")}" | '
                           f'"{sys.executable}" -c "import sys; sys.stdin.readline()"', shell=True, capture_output=True,
                           env={**os.environ, "READEFF_STATE": T.state})
        self.assertNotIn(b"Traceback", r.stderr)
        self.assertNotIn(b"Exception ignored", r.stderr)

    def test_big_file_probe_cache(self):
        p = os.path.join(T.tmp, "buyuk.log")
        with open(p, "w") as f:
            f.writelines(f"2024-01-01 10:00:{i % 60:02d} INFO istek {i} tamam\n" for i in range(20000))
        out1, _ = run("readeff.py", p)
        out2, _ = run("readeff.py", p)
        self.assertNotIn("Traceback", out1 + out2)
        self.assertIn("onbellekten", out2)
        self.assertEqual(out1.split("[readeff] sonraki")[0].strip(),
                         out2.split("[readeff] (onbellekten")[0].strip())

    def test_pdf_heading_tidy(self):
        sys.path.insert(0, SCRIPTS)
        import pdftool
        hs = [(8, "1 Giris"), (9, "1.1 Kapsam"), (10, "1.2 Kurulum"), (10, "1.3 Ayarlar"), (11, "1. Dosyayi ac"),
              (12, "1.4 Ipuclari"), (13, "2 Eklentiler"), (14, "2.1 Genel"), (30, "2 Eklentiler  Arac3")]
        out = pdftool.tidy_headings(hs)
        self.assertNotIn((11, "1. Dosyayi ac"), out)
        self.assertNotIn((30, "2 Eklentiler  Arac3"), out)
        self.assertIn((14, "2.1 Genel"), out)
        self.assertIn("s.10: 1.2 Kurulum · 1.3 Ayarlar", pdftool.fmt_headings(out))
        # documents without "1.2"-style numbering keep "1." headings
        self.assertEqual(pdftool.tidy_headings([(1, "1. Giris"), (2, "2. Yontem")]), [(1, "1. Giris"), (2, "2. Yontem")])

    def test_diagram_builds(self):
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "charts"))
        import make_diagram
        for lang in make_diagram.TXT:
            svg = make_diagram.diagram("dark", lang)
            self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))
            self.assertIn("codemap", svg)

    def test_signature_shrink_all_languages(self):
        sys.path.insert(0, SCRIPTS)
        from codemap import shrink_sig as f
        cases = {
            (".cpp", "_M_insert(_Base_ptr __x, const T& __v = T())", 1): "_M_insert(_Base_ptr, const T&=T())",
            (".cpp", "p(char buf[10])", 1): "p(char[10])",
            (".py", "def f(self, path, depth=2)", 1): "def f(path, depth=2)",
            (".ts", "async load(id: string, opts?: Options): Promise<User>", 1): "async load(id, opts?): Promise<User>",
            (".rs", "pub fn new(&mut self, name: &str, cap: usize) -> Self", 1): "pub fn new(name, cap) -> Self",
            (".go", "func (s *Server) Handle(w http.ResponseWriter, r *http.Request) error", 1): "func (s *Server) Handle(w, r) error",
            (".go", "func (s *Server) Handle(w http.ResponseWriter, r *http.Request) error", 3): "Server.Handle(…2) error",
            (".java", "public List<String> find(@NonNull String query, final int limit)", 1): "public List<String> find(String, int)",
            (".java", "public List<String> find(@NonNull String query, final int limit)", 3): "find(…2)",
            (".kt", "fun render(vararg items: Item, scale: Float = 1f): View", 1): "fun render(items, scale=1f): View",
            (".swift", "func move(_ from: Int, to dest: Int) -> Bool", 1): "func move(from, to) -> Bool",
            (".php", "public function save(?User $user, array &$opts = []): bool", 1): "public function save($user, &$opts=[]): bool",
            (".rb", "def initialize(name, opts = {}, *rest, key:)", 1): "def initialize(name, opts={}, *rest, key:)",
            (".py", "class Foo(Base, Mixin)", 3): "class Foo(Base, Mixin)",
        }
        for (ext, sig, lv), want in cases.items():
            self.assertEqual(f(sig, ext, lv), want, (ext, sig, lv))

    def test_map_compaction_keeps_every_address(self):
        src = "".join(f"class S{c} {{\n" + "".join(f"  public int get{g}() {{\n    return {g};\n  }}\n" for g in range(5))
                      + "".join(f"  public Optional<Response> run{m}(final RequestContext context, Map<String, List<Item>> items, int limit) {{\n"
                                + "    // body line\n" * 12 + "  }\n" for m in range(8)) + "}\n" for c in range(6))
        p = os.path.join(T.tmp, "Big.java")
        with open(p, "w") as fh:
            fh.write(src)
        full, _ = run("codemap.py", p, "--detail", "0", "--max-lines", "0")
        auto, _ = run("codemap.py", p, "--max-lines", "0")
        self.assertIn("harita sikistirildi", auto)
        self.assertLess(len(auto), len(full) * 0.7)
        for ln in set(re.findall(r"L(\d+)", full)):
            self.assertRegex(auto, rf"(L|,){ln}\b")

    def test_folder_grep_prefilter_exact(self):
        sys.path.insert(0, SCRIPTS)
        import textview
        files, _ = textview.text_files(T.tmp, None)
        for pat in (r"^##", r"bolum$", r"Ornek(?= metin)", "TODO", r"ş|ç", r"a.b"):
            rx = re.compile(pat, re.I)
            pre = textview.prefilter(rx)
            for rel, f in files:
                slow = textview.grep_file(f, rx, 0, 0, 10 ** 6, 400)
                t = textview.load_for_grep(f, pre)
                if t is None:
                    continue
                fast = textview.grep_file(f, rx, 0, 0, 10 ** 6, 400, text=t) if t else ([], 0)
                self.assertEqual(slow, fast, (pat, rel))

    def test_long_lines_clipped_visibly(self):
        """A long line is never cut silently: the cut is marked, a match deep inside is shown, and a shortened
        line is not booked as read in the coverage ledger."""
        d = tempfile.mkdtemp(dir=T.tmp)
        f = os.path.join(d, "app.min.js")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("x" * 3000 + "needle" + "y" * 900 + "\nshort line\n")
        out = run("textview.py", "grep", f, "needle")[0]
        self.assertIn("needle", out)
        self.assertRegex(out, r"…\[\d+ kr\].*needle.*…\[\+\d+ kr\]")
        out = run("textview.py", "lines", f, "1", "2", "--width", "100")[0]
        self.assertIn("…[+3806 kr]", out)
        self.assertIn("2\tshort line", out)
        self.assertNotIn("needle", out)
        self.assertEqual(run("textview.py", "lines", f, "1", "1")[0].count("y"), 900)      # default: full line

    def test_grep_several_files(self):
        d = tempfile.mkdtemp(dir=T.tmp)
        for n, t in (("a.js", "function hdr(){}\n"), ("b.css", ".hdr-hidden{}\n"), ("c.txt", "hdr\n")):
            with open(os.path.join(d, n), "w", encoding="utf-8") as fh:
                fh.write(t)
        a, b = os.path.join(d, "a.js"), os.path.join(d, "b.css")
        for args in ((a + "," + b, "hdr"), (a, b, "hdr")):
            out = run("textview.py", "grep", *args)[0]
            self.assertIn("a.js:1:", out)
            self.assertIn("b.css:1:", out)
            self.assertNotIn("c.txt", out)
        self.assertIn("toplam 1 eslesme", run("textview.py", "grep", a, b, "hdr()", "-F")[0])
        self.assertIn("Bulunamadi", run("textview.py", "grep", a + ",yok.css", "hdr", ok=False)[0])

    def test_output_encoding_override(self):
        """READEFF_ENCODING (and the PowerShell code-page path) writes a non-UTF-8 code page; letters it lacks
        stay visible as \\uXXXX instead of being lost."""
        d = tempfile.mkdtemp(dir=T.tmp)
        f = os.path.join(d, "tr.txt")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("Aydınlatma şöyle → tamam\n")
        env = dict(os.environ, READEFF_ENCODING="cp857", READEFF_NO_LEDGER="1")
        r = subprocess.run([sys.executable, "-P", os.path.join(SCRIPTS, "textview.py"), "lines", f, "1", "1"],
                           capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.decode("cp857").split("\t", 1)[1].strip(), "Aydınlatma şöyle \\u2192 tamam")

    def test_startup_stays_lean(self):
        """Heavy modules are loaded only when used: a plain `lines` call must not import zipfile/email/tarfile/
        sqlite3, and a broken office file still gets the friendly BadZipFile message (lazy zipfile)."""
        code = ("import sys, runpy; sys.argv=['textview.py','lines',sys.argv[1],'1','2']\n"
                "try:\n runpy.run_path(sys.argv[0] if False else %r, run_name='__main__')\n"
                "except SystemExit: pass\n"
                "import importlib.util as u\n"
                "print('LOADED', [m for m in ('zipfile','email.policy','tarfile','sqlite3','xml.etree.ElementTree') "
                "if m in sys.modules and not isinstance(sys.modules[m].__spec__.loader, u.LazyLoader)])"
                % os.path.join(SCRIPTS, "textview.py"))
        f = os.path.join(T.tmp, "k.txt")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("a\nb\n")
        r = subprocess.run([sys.executable, "-P", "-c", code, f], capture_output=True,
                           env=dict(os.environ, READEFF_NO_LEDGER="1", PYTHONIOENCODING="utf-8"))
        self.assertIn("LOADED []", r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace"))
        bad = os.path.join(T.tmp, "bozuk.docx")
        with open(bad, "wb") as fh:
            fh.write(b"PK\x03\x04bozuk")
        out, rc = run("docview.py", "probe", bad, ok=False)
        self.assertNotEqual(rc, 0)
        self.assertIn("BadZipFile", out)
        self.assertNotIn("Traceback", out)

    def test_language_benchmark(self):
        """docs/bench/lang_eval.py: in all 12 languages no missed/false symbol, no lost address, verify lossless."""
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "bench"))
        import lang_eval
        d = tempfile.mkdtemp(dir=T.tmp)
        for ext in lang_eval.LANGS:
            r = lang_eval.evaluate(ext, d)
            self.assertEqual((r["missed"], r["false"], r["addr_lost"], r["lossless"]), (0, 0, 0, True), (ext, r))
            self.assertLess(r["auto_pct"], r["full_pct"], ext)

    def test_html_title(self):
        out, _ = run("docview.py", "text", self.f("page.html"), "--max-tokens", "0")
        self.assert_markers(out, ["Sayfa Basligi Ornek", "t2 hucre"], "html")
        self.assertNotIn("var gizli", out)

    def test_xlsx_dates_comments_hidden_sheet(self):
        out, _ = run("dataview.py", "probe", self.f("tablo.xlsx"))
        self.assert_markers(out, ["2024-01-01 12:00:00", "hucre-yorumu: 1", "Gizli", "gizli"], "xlsx probe")
        out, _ = run("dataview.py", "sql", self.f("tablo.xlsx"), "SELECT * FROM yorumlar")
        self.assertIn("kunduz", out)
        out, _ = run("dataview.py", "head", self.f("tablo.xlsx"), "--sheet", "Gizli")
        self.assertIn("gizli sayfa verisi", out)

    def test_encoding_whole_file(self):
        out, _ = run("textview.py", "tail", self.f("mixed.txt"), "-n", "1")
        self.assertIn("Şişli Çarşı", out)
        self.assertNotIn("\ufffd", out)

    def test_pdf_header_footer_logic(self):
        """Pure-function test (no pdftotext needed): only short repeated lines at page edges go, they are
        listed once, printed page numbers stay, body lines that differ only by numbers are kept."""
        sys.path.insert(0, SCRIPTS)
        import pdftool
        pages = []
        for i in range(1, 9):
            body = [f"Bolum {i} govde metni ornek{i}", "Bu satir uzun bir kelimeyi bol-", f"uyor ve devam ediyor {i}",
                    "Ortadaki govde satiri ayni", f"Govde sonu {i} kelebek", "Son govde satiri"]
            pages.append("\n".join(["Readeff Test Kilavuzu", "Surum V2.1.16"] + body + [f"Sayfa {i + 10}"]) + "\n")
        drop = pdftool.repeated_lines(pages)
        ex = pdftool.dropped_examples(pages, drop)
        self.assertIn("Readeff Test Kilavuzu", ex)
        exm = pdftool.example_map(pages, drop)
        head = pdftool.page_head(2, pages[1], drop, exm)
        t = head + "\n" + pdftool.clean(pages[1], drop)
        self.assertNotIn("Readeff Test Kilavuzu", t)             # constant header: listed once, not per page
        self.assertNotIn("V2.1.16", head)
        for keep in ("Bolum 2 govde metni ornek2", "Govde sonu 2 kelebek", "Sayfa 12", "kelimeyi boluyor",
                     "Ortadaki govde satiri ayni"):
            self.assertIn(keep, t)                               # varying edge lines go to the page head, never lost
        self.assertIn("Son govde satiri", ex)                    # identical on every page: listed once
        one = ["\n".join([f"Uzun govde satiri numara {i} burada"] * 3) for i in range(8)]   # too short to have a zone
        self.assertEqual(pdftool.repeated_lines(one), frozenset())

    @unittest.skipUnless(PDFTOTEXT, "pdftotext yok")
    def test_pdf_text_and_raw(self):
        out, _ = run("pdftool.py", "text", self.f("kilavuz.pdf"), "-p", "2")
        self.assertIn("kelebek", out)
        out, _ = run("pdftool.py", "text", self.f("kilavuz.pdf"), "-p", "2", "--raw")
        self.assertIn("Sayfa 12", out)

    # ------------------------------------------------------------ text tools
    def test_lines_range_forms(self):
        for args in (["3", "5"], ["3:5"], ["3-5"], ["3,5"], ["3..5"], ["3", "+2"]):
            with self.subTest(args):
                out, _ = run("textview.py", "lines", self.f("engine.rs"), *args)
                self.assertIn("pub struct ChatDto", out)
                self.assertIn("pub id: u64", out)
                self.assertNotIn("pub enum State", out)

    def test_grep_context_and_dir(self):
        out, _ = run("textview.py", "grep", self.f("app.log"), "ERROR", "-B", "1")
        self.assertIn("id=299", out)
        self.assertIn("zaman asimi", out)
        out, _ = run("textview.py", "grep", T.fx, "ChatDto|User", "-l")
        self.assertIn("engine.rs", out)
        self.assertIn("types.ts", out)

    def test_emit_cap_is_announced(self):
        out, _ = run("textview.py", "lines", self.f("mixed.txt"), "1", "9001", "--max-tokens", "200")
        self.assertIn("KESILDI", out)
        self.assertIn("GOSTERILMEDI", out)

    # ------------------------------------------------------------ code
    def test_codemap_symbols(self):
        out, _ = run("codemap.py", self.f("engine.rs"), "--fields")
        self.assert_markers(out, ["struct ChatDto", "enum State", "fn pause", "fn resume", "id", "title"], "rust")
        out, _ = run("codemap.py", self.f("Sohbet.svelte"))
        self.assert_markers(out, ["yukle", "{#if", "{#each", "style"], "svelte")
        out, _ = run("codemap.py", self.f("api.proto"))
        self.assert_markers(out, ["message User", "service Api", "rpc Get"], "proto")
        out, _ = run("codemap.py", T.fx, "--grep", "pause")
        self.assertIn("pause", out)

    # ------------------------------------------------------------ bundle / coverage
    def test_bundle_lossless_compaction(self):
        out, _ = run("bundle.py", "cat", self.f("guide.md"), self.f("lic.c"), "-n")
        self.assertIn("3|Adim bir.  ", out)                    # markdown hard break kept
        self.assertNotIn("\n8|\n9|", out)                      # blank run collapsed
        self.assertIn("10|int main(void) {", out)               # original line numbers
        self.assertNotIn("int main(void) {   ", out)             # trailing spaces trimmed
        out, _ = run("bundle.py", "cat", self.f("lic.c"), "--strip-license")
        self.assertIn("lisans/telif yorumu L1-5 atlandi", out)
        self.assertIn("#include <stdio.h>", out)

    def test_bundle_budget_lists_skipped(self):
        out, _ = run("bundle.py", "dir", T.fx, "-g", "*.rs,*.ts,*.log", "--max-tokens", "200")
        self.assertIn("GOSTERILMEYEN", out)
        self.assertIn("app.log", out)

    def test_coverage_ledger(self):
        f = self.f("Sohbet.svelte")
        run("readeff.py", "coverage", f, "--reset", ok=False)
        run("textview.py", "lines", f, "1", "5")
        out, rc = run("readeff.py", "coverage", f, ok=False)
        self.assertEqual(rc, 1)
        self.assertIn("OKUNMAYAN: 6-", out)
        run("bundle.py", "cat", f)
        out, rc = run("readeff.py", "coverage", f, ok=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("TAMAMI", out)

    def test_coverage_not_recorded_when_cut(self):
        f = self.f("mixed.txt")
        run("readeff.py", "coverage", f, "--reset", ok=False)
        run("textview.py", "lines", f, "1", "9001", "--max-tokens", "100")
        out, rc = run("readeff.py", "coverage", f, ok=False)
        self.assertEqual(rc, 1)
        self.assertNotIn("TAMAMI", out)

    # ------------------------------------------------------------ router, hook, misc
    def test_router_every_fixture(self):
        for n in sorted(os.listdir(T.fx)):
            if n.endswith(".pdf") and not PDFTOTEXT:
                continue
            with self.subTest(n):
                out, rc = run("readeff.py", self.f(n), ok=False)
                self.assertNotIn("Traceback", out)
                self.assertEqual(rc, 0, out[-1500:])

    def test_bad_file_is_one_clear_line(self):
        bad = os.path.join(T.tmp, "bozuk.docx")
        with open(bad, "wb") as fh:
            fh.write(b"not a zip at all")
        out, rc = run("docview.py", "probe", bad, ok=False)
        self.assertNotEqual(rc, 0)
        self.assertNotIn("Traceback", out)
        self.assertIn("okunamadi", out)

    def test_read_guard(self):
        def guard(path, **extra):
            inp = json.dumps({"tool_name": "Read", "tool_input": {"file_path": path, **extra}})
            r = subprocess.run([sys.executable, "-P", os.path.join(SCRIPTS, "read_guard.py")], input=inp.encode(),
                               capture_output=True, env={**os.environ, "READEFF_GUARD_KB": "48"})
            return r.stdout.decode()
        self.assertIn('"deny"', guard(self.f("mixed.txt")))           # 100 KB text
        self.assertEqual(guard(self.f("mixed.txt"), offset=1, limit=50), "")
        self.assertEqual(guard(self.f("engine.rs")), "")               # small
        self.assertEqual(guard(self.f("resim.png")), "")               # image
        self.assertIn('"deny"', guard(self.f("rapor.docx")))           # office
        self.assertIn("readeff.py", guard(self.f("rapor.docx")))

    def test_install_hook_roundtrip(self):
        proj = os.path.join(T.tmp, "proj")
        os.makedirs(os.path.join(proj, ".claude"))
        with open(os.path.join(proj, ".claude", "settings.json"), "w") as fh:
            json.dump({"theme": "dark", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": []}]}}, fh)
        run("readeff.py", "install-hook", "--project", proj)
        run("readeff.py", "install-hook", "--project", proj)            # idempotent
        with open(os.path.join(proj, ".claude", "settings.json")) as fh:
            d = json.load(fh)
        self.assertEqual(d["theme"], "dark")
        pre = d["hooks"]["PreToolUse"]
        self.assertEqual(sum("read_guard.py" in json.dumps(m) for m in pre), 1)
        self.assertEqual(sum("read_ledger.py" in json.dumps(m) for m in d["hooks"]["PostToolUse"]), 1)
        self.assertTrue(any(m["matcher"] == "Bash" for m in pre))
        run("readeff.py", "install-hook", "--project", proj, "--uninstall")
        with open(os.path.join(proj, ".claude", "settings.json")) as fh:
            d = json.load(fh)
        self.assertNotIn("read_guard.py", json.dumps(d))
        self.assertEqual(d["hooks"]["PreToolUse"][0]["matcher"], "Bash")

    def test_svg_and_zip(self):
        svg = os.path.join(T.tmp, "logo.svg")
        with open(svg, "w") as fh:
            fh.write('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="5"><title>Logo</title>'
                     '<text x="1" y="1">Merhaba SVG</text></svg>')
        out, _ = run("readeff.py", svg)
        self.assertIn("Merhaba SVG", out)
        out, _ = run("readeff.py", self.f("paket.zip"))
        self.assertIn("src/a.py", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
