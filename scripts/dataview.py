#!/usr/bin/env python3
"""Token-friendly reader for data files: profile/schema first, then query only what you need. Stdlib only.
Tabular: csv tsv psv tab xlsx xlsm ods jsonl/ndjson, json (array of objects), sqlite/db, parquet/feather (pyarrow)
Tree:    json yaml/yml toml xml (non-office)

  probe <file> [--sheet S]           tabular: rows, columns, per-column profile, 3 sample rows; tree: schema
  head  <file> [-n 10] [--cols a,b]  first rows as markdown table
  rows  <file> 100:120               row range (1-based, data rows)
  grep  <file> REGEX [--cols a,b]    rows whose cells match
  sql   <file> "SELECT ... FROM t"   in-memory SQLite over the data (table t; xlsx: every sheet also by name)
  get   <file> PATH                  tree path: a.b[0].c | items[*].name | items[0:5]  (xml: ElementTree path)
"""
import argparse, csv, datetime as dt, json, os, re, sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import emit, est_tokens, human, md_table, decode_bytes, add_common_args, detect_encoding, run as _run, lazy  # noqa: E402
sqlite3, zipfile, ET = lazy("sqlite3"), lazy("zipfile"), lazy("xml.etree.ElementTree")   # loaded on first use

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
MAX_ROWS = 2_000_000
S_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
TREE_EXT = {".json", ".geojson", ".yaml", ".yml", ".toml", ".xml", ".plist", ".kml", ".gpx", ".xsd", ".resx",
            ".csproj", ".config", ".rss", ".atom"}

# ------------------------------------------------------------- value typing
NUM_TR = re.compile(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$|^-?\d+,\d+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2})?)?|^\d{1,2}[./]\d{1,2}[./]\d{2,4}( \d{1,2}:\d{2})?$")


def to_num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    s = str(v).strip()
    if not s or len(s) > 30:
        return None
    try:
        if re.fullmatch(r"-?\d+", s):
            return None if (len(s.lstrip("-")) > 1 and s.lstrip("-").startswith("0")) else int(s)
        return float(s)
    except ValueError:
        if NUM_TR.match(s):
            try:
                return float(s.replace(".", "").replace(",", "."))
            except ValueError:
                return None
    return None


def vtype(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, bool) or (isinstance(v, str) and v.strip().lower() in ("true", "false", "evet", "hayir", "hayır")):
        return "bool"
    if isinstance(v, (dt.date, dt.datetime)):
        return "date"
    if isinstance(v, (list, dict)):
        return "json"
    n = to_num(v)
    if n is not None:
        return "int" if isinstance(n, int) else "float"
    if isinstance(v, str) and DATE_RE.match(v.strip()):
        return "date"
    return "str"


# ------------------------------------------------------------- loaders -> (header, rows, info)
def load_csv(path, a):
    with open(path, "rb") as f:
        sample = f.read(65536)
    text_sample, enc = decode_bytes(sample)
    ext = os.path.splitext(path)[1].lower()
    delim = {".tsv": "\t", ".tab": "\t", ".psv": "|"}.get(ext)
    if not delim:
        try:
            delim = csv.Sniffer().sniff(text_sample[:20000], delimiters=",;\t|").delimiter
        except csv.Error:
            first = text_sample.splitlines()[0] if text_sample else ""
            delim = max(",;\t|", key=first.count)
    enc = detect_encoding(path)
    enc = "utf-8-sig" if enc == "utf-8" else enc
    with open(path, encoding=enc, errors="replace", newline="") as f:
        rd = csv.reader(f, delimiter=delim)
        header = next(rd, [])
        rows = []
        for i, r in enumerate(rd):
            if i >= MAX_ROWS:
                break
            rows.append(r)
    return header, rows, {"ayirici": repr(delim), "kodlama": enc}


def col_index(ref):
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + (ord(ch.upper()) - 64)
        else:
            break
    return n - 1


BUILTIN_DATE = set(range(14, 23)) | {45, 46, 47}


def xlsx_sheets(path):
    z = zipfile.ZipFile(path)
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rel = {}
    for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")):
        t = r.get("Target")
        rel[r.get("Id")] = t.lstrip("/") if t.startswith("/") else "xl/" + t
    sheets = [(s.get("name"), rel.get(s.get(R_NS + "id")), s.get("state", "visible")) for s in wb.iter(S_NS + "sheet")]
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(S_NS + "si"):
            shared.append("".join(t.text or "" for t in si.iter(S_NS + "t")))
    datefmt = []
    if "xl/styles.xml" in z.namelist():
        st = ET.fromstring(z.read("xl/styles.xml"))
        custom = {int(n.get("numFmtId")): n.get("formatCode", "") for n in st.iter(S_NS + "numFmt")}
        cx = st.find(S_NS + "cellXfs")
        if cx is not None:
            for xf in cx.findall(S_NS + "xf"):
                fid = int(xf.get("numFmtId", 0))
                code = re.sub(r'"[^"]*"|\[[^\]]*\]', "", custom.get(fid, ""))
                datefmt.append(fid in BUILTIN_DATE or (fid >= 164 and bool(re.search(r"[dmyhs]", code, re.I))))
    return z, sheets, shared, datefmt


def xlsx_rows(z, part, shared, datefmt, info):
    rows, formulas, merged, dates = [], 0, 0, 0
    epoch = dt.datetime(1899, 12, 30)
    with z.open(part) as f:
        for ev, el in ET.iterparse(f, events=("end",)):
            tag = el.tag
            if tag == S_NS + "row":
                r = {}
                for c in el.findall(S_NS + "c"):
                    ref = c.get("r", "")
                    ci = col_index(ref) if ref else len(r)
                    t = c.get("t")
                    v = c.find(S_NS + "v")
                    if c.find(S_NS + "f") is not None:
                        formulas += 1
                    val = None
                    if t == "s" and v is not None:
                        val = shared[int(v.text)]
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(S_NS + "t"))
                    elif t == "b" and v is not None:
                        val = v.text == "1"
                    elif v is not None and v.text is not None:
                        val = v.text
                        if t in (None, "n"):
                            num = to_num(val)
                            si = int(c.get("s", 0))
                            if num is not None and si < len(datefmt) and datefmt[si] and 0 < num < 2958466:
                                d = epoch + dt.timedelta(days=float(num))
                                val = d.strftime("%Y-%m-%d" if d.time() == dt.time() else "%Y-%m-%d %H:%M:%S")
                                dates += 1
                            elif num is not None:
                                val = num
                    if val is not None and val != "":
                        r[ci] = val
                rn = int(el.get("r", len(rows) + 1))
                while len(rows) < rn - 1:
                    rows.append([])
                rows.append([r.get(i) for i in range(max(r) + 1)] if r else [])
                el.clear()
                if len(rows) > MAX_ROWS:
                    break
            elif tag == S_NS + "mergeCell":
                merged += 1
    while rows and not rows[-1]:
        rows.pop()
    info["formul"] = formulas
    if dates:
        info["tarih-hucre"] = dates
    if merged:
        info["birlesik-hucre"] = merged
    return rows


def split_header(rows):
    i = 0
    while i < len(rows) and not any(c not in (None, "") for c in rows[i]):
        i += 1
    if i >= len(rows):
        return [], []
    header = [("" if c is None else str(c)) for c in rows[i]]
    body = rows[i + 1:]
    w = max([len(header)] + [len(r) for r in body[:1000]])
    header += [""] * (w - len(header))
    return header, body


def load_xlsx(path, a, all_sheets=False):
    z, sheets, shared, datefmt = xlsx_sheets(path)
    names = [s[0] for s in sheets]
    pick = getattr(a, "sheet", None)
    if pick and pick not in names:
        if pick.isdigit() and 1 <= int(pick) <= len(names):
            pick = names[int(pick) - 1]
        else:
            sys.exit(f"Sayfa yok: {pick}. Sayfalar: {names}")
    pick = pick or names[0]
    out = {}
    for name, part, state in sheets:
        if not all_sheets and name != pick:
            continue
        info = {}
        h, b = split_header(xlsx_rows(z, part, shared, datefmt, info))
        out[name] = (h, b, info)
    summary, comments = [], []
    for name, part, state in sheets:
        try:
            with z.open(part) as f:
                head = f.read(4096).decode("utf-8", "replace")
            m = re.search(r'<dimension ref="([^"]+)"', head)
            dim = m.group(1) if m else "?"
        except KeyError:
            dim = "?"
        d_, f_ = part.rsplit("/", 1)
        relp = f"{d_}/_rels/{f_}.rels"
        extras = ""
        if relp in z.namelist():
            rr = z.read(relp).decode("utf-8", "replace")
            extras += " [cizim/grafik]" if "drawing" in rr else ""
            extras += " [pivot]" if "pivotTable" in rr else ""
            for tgt in re.findall(r'Target="([^"]*comments[^"]*)"', rr):
                cp = os.path.normpath(os.path.join(d_, tgt)).replace("\\", "/")
                if cp in z.namelist():
                    for cm in ET.fromstring(z.read(cp)).iter(S_NS + "comment"):
                        comments.append([name, cm.get("ref"), "".join(t.text or "" for t in cm.iter(S_NS + "t")).strip()])
        summary.append(f"{name} ({dim}){' gizli' if state != 'visible' else ''}{extras}")
    if comments:
        out["_yorumlar"] = (["sayfa", "hucre", "yorum"], comments, {})
    h, b, info = out[pick]
    if comments:
        info["hucre-yorumu"] = f"{len(comments)} (sql: SELECT * FROM yorumlar)"
    info["sayfalar"] = "; ".join(summary)
    info["secili-sayfa"] = pick
    return h, b, info, out


ODS_T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
ODS_O = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
ODS_X = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def load_ods(path, a):
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read("content.xml"))
    tables = list(root.iter(ODS_T + "table"))
    names = [t.get(ODS_T + "name") for t in tables]
    pick = getattr(a, "sheet", None) or names[0]
    t = tables[names.index(pick)] if pick in names else tables[0]
    rows = []
    for r in t.iter(ODS_T + "table-row"):
        rep_r = min(int(r.get(ODS_T + "number-rows-repeated", 1)), 1000)
        row = []
        for c in r:
            if not c.tag.endswith("table-cell"):
                continue
            rep = min(int(c.get(ODS_T + "number-columns-repeated", 1)), 200)
            v = c.get(ODS_O + "value") or c.get(ODS_O + "date-value") or " ".join("".join(p.itertext()) for p in c.iter(ODS_X + "p")) or None
            row.extend([v] * rep)
        while row and row[-1] in (None, ""):
            row.pop()
        rows.extend([row] * rep_r)
    while rows and not rows[-1]:
        rows.pop()
    h, b = split_header(rows)
    return h, b, {"sayfalar": ", ".join(names), "secili-sayfa": pick}


def flatten(d, prefix="", out=None, depth=0):
    out = {} if out is None else out
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict) and depth < 2:
            flatten(v, key + ".", out, depth + 1)
        else:
            out[key] = json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
    return out


def records_to_table(recs):
    flat = [flatten(r) if isinstance(r, dict) else {"value": r} for r in recs]
    cols = list(dict.fromkeys(k for r in flat[:5000] for k in r))
    return cols, [[r.get(c) for c in cols] for r in flat]


def load_jsonl(path, a):
    recs, bad = [], 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                recs.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
            if len(recs) >= MAX_ROWS:
                break
    h, b = records_to_table(recs)
    return h, b, ({"hatali-satir": bad} if bad else {})


def find_records(obj, path="$"):
    """Largest list of dicts inside a JSON tree -> (path, list)."""
    best = (path, obj) if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj[:50]) else (None, [])
    if isinstance(obj, dict):
        for k, v in obj.items():
            p, l = find_records(v, f"{path}.{k}")
            if len(l) > len(best[1]):
                best = (p, l)
    return best


def load_parquet(path, a):
    try:
        import pyarrow.parquet as pq
        import pyarrow.feather as pf
    except ImportError:
        sys.exit("parquet/feather icin pyarrow gerekli: python -m pip install --user pyarrow (kullaniciya sormadan kurma)")
    tbl = pq.read_table(path) if path.lower().endswith(".parquet") else pf.read_table(path)
    cols = tbl.column_names
    data = tbl.slice(0, MAX_ROWS).to_pylist()
    return cols, [[r.get(c) for c in cols] for r in data], {"sema": str(tbl.schema).replace("\n", "; ")[:500]}


def load_tree(path):
    ext = os.path.splitext(path)[1].lower()
    with open(path, "rb") as f:
        txt, _ = decode_bytes(f.read())
    if ext in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError:
            sys.exit("PyYAML yok: python -m pip install --user pyyaml (sormadan kurma); simdilik textview.py kullan")
        docs = list(yaml.safe_load_all(txt))
        return docs[0] if len(docs) == 1 else docs
    if ext == ".toml":
        import tomllib
        return tomllib.loads(txt)
    if ext in (".json", ".geojson") or txt.lstrip()[:1] in ("[", "{"):
        return json.loads(txt)
    raise ValueError("xml")


def load_tab(path, a, all_sheets=False):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm", ".xltx"):
        return load_xlsx(path, a, all_sheets)
    if ext == ".ods":
        h, b, info = load_ods(path, a)
    elif ext in (".jsonl", ".ndjson"):
        h, b, info = load_jsonl(path, a)
    elif ext in (".parquet", ".feather", ".arrow"):
        h, b, info = load_parquet(path, a)
    elif ext in (".json", ".geojson"):
        p, recs = find_records(load_tree(path))
        if not recs:
            sys.exit("JSON icinde nesne dizisi yok; probe/get kullan.")
        h, b = records_to_table(recs)
        info = {"kayit-yolu": p}
    elif ext == ".xls":
        sys.exit(".xls (eski Excel): `python -m pip install --user xlrd` veya LibreOffice ile xlsx'e donustur (sormadan kurma)")
    else:
        h, b, info = load_csv(path, a)
    return h, b, info, None


# ------------------------------------------------------------- profiling
def profile(header, rows, max_cols=80):
    n = len(rows)
    lines = []
    for ci, name in enumerate(header[:max_cols]):
        types, top = Counter(), Counter()
        nulls, maxlen = 0, 0
        distinct, dcap = set(), False
        nums, smin, smax = [], None, None
        for r in rows:
            v = r[ci] if ci < len(r) else None
            t = vtype(v)
            if t is None:
                nulls += 1
                continue
            types[t] += 1
            sv = str(v)
            maxlen = max(maxlen, len(sv))
            if not dcap:
                distinct.add(sv)
                dcap = len(distinct) > 5000
            if len(top) < 20000:
                top[sv] += 1
            if t in ("int", "float"):
                nums.append(to_num(v))
            elif t in ("str", "date"):
                smin = sv if smin is None or sv < smin else smin
                smax = sv if smax is None or sv > smax else smax
        main = types.most_common(1)[0][0] if types else "bos"
        mix = "" if len(types) <= 1 else "(" + ",".join(f"{k}:{v}" for k, v in types.most_common(3)) + ")"
        desc = f"{ci+1:>3}. {name or '(adsiz)'} : {main}{mix} bos={nulls} farkli={'>5000' if dcap else len(distinct)}"
        if nums and main in ("int", "float"):
            desc += f" min={min(nums):g} max={max(nums):g} ort={sum(nums)/len(nums):.4g}"
        elif smin is not None and main == "date":
            desc += f" aralik={smin}..{smax}"
        elif main == "str":
            desc += f" maxuzun={maxlen}"
        nn = n - nulls
        if not dcap and distinct and (len(distinct) <= 12 or len(distinct) / max(nn, 1) < 0.05):
            desc += " en-sik: " + ", ".join(f"{k[:25]}({c})" for k, c in top.most_common(4))
        elif not dcap and len(distinct) == nn and nn > 20:
            desc += " [benzersiz/anahtar?]"
        lines.append(desc)
    if len(header) > max_cols:
        lines.append(f"... (+{len(header)-max_cols} sutun; --max-cols)")
    return "\n".join(lines)


def schema(obj, max_depth=6, sample=300, key_cap=40):
    lines = []

    def scalars(vals):
        ts = Counter(vtype(v) or "null" for v in vals)
        s = "|".join(k for k, _ in ts.most_common())
        nums = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if nums:
            return s + f" {min(nums):g}..{max(nums):g}"
        strs = list(dict.fromkeys(str(v) for v in vals if isinstance(v, str)))
        if strs:
            s += " ör: " + ", ".join(json.dumps(x[:40], ensure_ascii=False) for x in strs[:3])
            s += f" (+{len(strs)-3} farkli)" if len(strs) > 3 else ""
        return s

    def walk(vals, path, depth):
        ind = "  " * depth
        dicts = [v for v in vals if isinstance(v, dict)]
        lists = [v for v in vals if isinstance(v, list)]
        others = [v for v in vals if not isinstance(v, (dict, list))]
        if dicts:
            keys = Counter(k for d in dicts for k in d)
            lines.append(f"{ind}{path}: object ({len(keys)} anahtar)")
            if depth >= max_depth:
                lines.append(f"{ind}  … (--depth)")
            else:
                for k, c in list(keys.items())[:key_cap]:
                    opt = "" if c == len(dicts) else f" [%{100*c//len(dicts)}]"
                    walk([d[k] for d in dicts if k in d], f".{k}{opt}", depth + 1)
                if len(keys) > key_cap:
                    lines.append(f"{ind}  … +{len(keys)-key_cap} anahtar")
        if lists:
            lens = [len(l) for l in lists]
            items = [x for l in lists for x in l[:sample]][: sample * 3]
            rng = f"{min(lens)}..{max(lens)}" if min(lens) != max(lens) else str(lens[0])
            if max(lens) > sample:
                rng += f"; alt alanlar ilk {sample} ogeden"
            if items and all(not isinstance(x, (dict, list)) for x in items):
                lines.append(f"{ind}{path}: array[{rng}] of {scalars(items)}")
            else:
                lines.append(f"{ind}{path}: array[{rng}]")
                if items and depth < max_depth:
                    walk(items, "[*]", depth + 1)
        if others:
            lines.append(f"{ind}{path}: {scalars(others)}")
    walk([obj], "$", 0)
    return lines


def tree_get(obj, path):
    toks = re.findall(r"\[(\*|-?\d+|-?\d*:-?\d*)\]|\.?([^.\[\]]+)", path.strip().lstrip("$"))
    cur = [obj]
    for idx, key in toks:
        nxt = []
        for c in cur:
            if key:
                if isinstance(c, dict) and key in c:
                    nxt.append(c[key])
                elif isinstance(c, list):
                    nxt.extend(x[key] for x in c if isinstance(x, dict) and key in x)
            elif idx == "*":
                nxt.extend(c if isinstance(c, list) else c.values() if isinstance(c, dict) else [])
            elif ":" in idx:
                a, b = idx.split(":")
                if isinstance(c, list):
                    nxt.extend(c[int(a) if a else None: int(b) if b else None])
            elif isinstance(c, list) and -len(c) <= int(idx) < len(c):
                nxt.append(c[int(idx)])
        cur = nxt
    return cur[0] if len(cur) == 1 else cur


# ------------------------------------------------------------- xml (generic)
def strip_ns(t):
    return t.split("}", 1)[-1]


def xml_probe(path, max_paths=60):
    counts, attrs, sample, stack = Counter(), {}, {}, []
    for ev, el in ET.iterparse(path, events=("start", "end")):
        if ev == "start":
            stack.append(strip_ns(el.tag))
            p = "/" + "/".join(stack)
            counts[p] += 1
            if el.attrib and p not in attrs:
                attrs[p] = [strip_ns(k) for k in el.attrib][:8]
        else:
            p = "/" + "/".join(stack)
            if p not in sample and el.text and el.text.strip():
                sample[p] = el.text.strip()[:60]
            stack.pop()
            if len(stack) > 2:
                el.clear()
    out = [f"{len(counts)} farkli eleman yolu"]
    for p, c in list(counts.items())[:max_paths]:
        s = f"{p}  x{c}"
        if p in attrs:
            s += f"  @{','.join(attrs[p])}"
        if p in sample:
            s += f"  ör: {json.dumps(sample[p], ensure_ascii=False)}"
        out.append(s)
    if len(counts) > max_paths:
        out.append(f"... (+{len(counts)-max_paths} yol)")
    return "\n".join(out)


def xml_get(path, xp, limit, width=300):
    root = ET.parse(path).getroot()
    xp2 = xp if "{" in xp else re.sub(r"(?<![{@\w=\"'])([A-Za-z_][\w.-]*)(?=(/|\[|$))", r"{*}\1", xp)
    try:
        res = root.findall(xp2 if xp2.startswith(".") else ".//" + xp2.lstrip("/"))
    except SyntaxError as e:
        return f"Gecersiz yol: {e}"
    out = []
    for el in res[:limit]:
        txt = " ".join(t.strip() for t in el.itertext() if t.strip())
        at = " ".join(f'{strip_ns(k)}="{v}"' for k, v in el.attrib.items())
        if width and len(txt) > width:
            txt = txt[:width] + f" … [+{len(txt) - width} karakter; --width 0 ile tamami]"
        out.append(f"<{strip_ns(el.tag)}{' ' + at if at else ''}> {txt}")
    return f"{len(res)} eslesme\n" + "\n".join(out)


# ------------------------------------------------------------- sqlite
def is_sqlite(path):
    with open(path, "rb") as f:
        return f.read(16) == b"SQLite format 3\x00"


def sqlite_conn(path):
    return sqlite3.connect(f"file:{os.path.abspath(path)}?mode=ro", uri=True)


def sqlite_probe(path):
    con = sqlite_conn(path)
    out = []
    for name, typ in con.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY type, name"):
        try:
            n = con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
        except sqlite3.Error:
            n = "?"
        cols = con.execute(f'PRAGMA table_info("{name}")').fetchall()
        cs = ", ".join(f"{c[1]} {c[2]}{' PK' if c[5] else ''}" for c in cols)
        fks = con.execute(f'PRAGMA foreign_key_list("{name}")').fetchall()
        fk = ("  FK: " + ", ".join(f"{f[3]}->{f[2]}.{f[4]}" for f in fks)) if fks else ""
        out.append(f"{typ} {name} ({n} satir): {cs}{fk}")
    idx = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index'").fetchone()[0]
    out.append(f"[index sayisi: {idx}]  sorgu: sql <dosya> \"SELECT ...\" (salt-okunur)")
    return "\n".join(out)


def run_sql(con, q, limit):
    cur = con.execute(q)
    cols = [d[0] for d in cur.description] if cur.description else []
    rows = cur.fetchmany(limit + 1)
    more = len(rows) > limit
    rows = rows[:limit]
    s = md_table([cols] + [list(r) for r in rows]) if cols else "(sonuc yok)"
    return s + (f"\n[ilk {limit} satir; --limit ile artir veya LIMIT/aggregate kullan]" if more else f"\n[{len(rows)} satir]")


def sql_name(s, used):
    n = re.sub(r"\W+", "_", str(s or "").strip()).strip("_") or "c"
    base, i = n, 2
    while n.lower() in used:
        n = f"{base}_{i}"; i += 1
    used.add(n.lower())
    return n


def load_into(con, table, header, rows):
    used = set()
    cols = [sql_name(h, used) for h in header]
    kinds = []
    for ci in range(len(cols)):
        ts = Counter(vtype(r[ci]) for r in rows[:5000] if ci < len(r) and vtype(r[ci]))
        if ts and set(ts) == {"int"}:
            kinds.append("INTEGER")
        elif ts and set(ts) <= {"int", "float"}:
            kinds.append("REAL")
        else:
            kinds.append("TEXT")
    con.execute(f'CREATE TABLE "{table}" (' + ", ".join(f'"{c}" {k}' for c, k in zip(cols, kinds)) + ")")

    def conv(v, k):
        if v is None or v == "":
            return None
        if k != "TEXT":
            n = to_num(v)
            return n if n is not None else v
        return v if isinstance(v, (int, float, str)) else str(v)
    con.executemany(f'INSERT INTO "{table}" VALUES (' + ",".join("?" * len(cols)) + ")",
                    ([conv(r[i] if i < len(r) else None, kinds[i]) for i in range(len(cols))] for r in rows))
    return cols


# ------------------------------------------------------------- commands
def kind(path):
    if is_sqlite(path):
        return "sqlite"
    ext = os.path.splitext(path)[1].lower()
    if ext in (".json", ".geojson"):
        return "json"
    return "tree" if ext in TREE_EXT else "tab"


def sel_cols(header, spec):
    if not spec:
        return list(range(len(header)))
    out = []
    for s in spec.split(","):
        s = s.strip()
        if s.isdigit():
            out.append(int(s) - 1)
        elif s in header:
            out.append(header.index(s))
    return out


def show_rows(header, rows, cols, start):
    tbl = [["#"] + [header[c] for c in cols]]
    tbl += [[start + i] + [r[c] if c < len(r) else None for c in cols] for i, r in enumerate(rows)]
    return md_table(tbl)


def cmd_probe(a):
    k = kind(a.file)
    size = human(os.path.getsize(a.file))
    if k == "sqlite":
        print(f"{os.path.basename(a.file)}  {size}  SQLite")
        print(sqlite_probe(a.file))
        return
    if k in ("json", "tree"):
        try:
            obj = load_tree(a.file)
        except ValueError:
            print(f"{os.path.basename(a.file)}  {size}  XML")
            print(xml_probe(a.file))
            return
        print(f"{os.path.basename(a.file)}  {size}  agac; tamami ~{est_tokens(json.dumps(obj, ensure_ascii=False, default=str))} token (sikistirilmis JSON olarak)")
        emit("\n".join(schema(obj, max_depth=a.depth)), a.max_tokens, hint="--depth azalt veya get ile alt dala in")
        p, recs = find_records(obj)
        if recs and len(recs) >= 5:
            print(f"\nTablo olarak islenebilir: {p} ({len(recs)} kayit) -> head/rows/grep/sql calisir")
        return
    h, b, info, _ = load_tab(a.file, a)
    print(f"{os.path.basename(a.file)}  {size}  {len(b)} satir x {len(h)} sutun"
          + (f"  (ilk {MAX_ROWS} satir okundu)" if len(b) >= MAX_ROWS else ""))
    for kk, v in info.items():
        print(f"{kk}: {v}")
    full = "\n".join(",".join("" if c is None else str(c) for c in r) for r in b)
    print(f"Tum veri metin olarak ~{est_tokens(full)} token\n")
    print(profile(h, b, a.max_cols))
    if b:
        print("\nOrnek satirlar:")
        print(show_rows(h, b[:3], list(range(min(len(h), 12))), 1))
        if len(h) > 12:
            print("[ilk 12 sutun; head --cols ile sec]")


def cmd_head(a):
    h, b, info, _ = load_tab(a.file, a)
    emit(show_rows(h, b[: a.n], sel_cols(h, a.cols), 1), a.max_tokens)


def cmd_rows(a):
    h, b, info, _ = load_tab(a.file, a)
    x, y = (a.range.replace("-", ":").split(":") + [""])[:2]
    s, e = int(x or 1), int(y or len(b))
    emit(show_rows(h, b[s - 1: e], sel_cols(h, a.cols), s), a.max_tokens)


def cmd_grep(a):
    h, b, info, _ = load_tab(a.file, a)
    rx = re.compile(a.regex, re.I)
    cols = sel_cols(h, a.cols)
    hits = [(i, r) for i, r in enumerate(b, 1) if any(c < len(r) and r[c] is not None and rx.search(str(r[c])) for c in cols)]
    out = md_table([["#"] + h] + [[i] + list(r) for i, r in hits[: a.limit]])
    emit(out + f"\n[{len(hits)} eslesen satir" + (f"; ilk {a.limit}" if len(hits) > a.limit else "") + "]", a.max_tokens)


def cmd_sql(a):
    if kind(a.file) == "sqlite":
        print(run_sql(sqlite_conn(a.file), a.query, a.limit))
        return
    con = sqlite3.connect(":memory:")
    h, b, info, sheets = load_tab(a.file, a, all_sheets=True)
    cols = load_into(con, "t", h, b)
    names = ["t"]
    if sheets:
        used = {"t"}
        for name, (sh, sb, _) in sheets.items():
            tn = sql_name(name, used)
            load_into(con, tn, sh, sb)
            names.append(tn)
    try:
        emit(run_sql(con, a.query, a.limit), a.max_tokens)
    except sqlite3.Error as e:
        print(f"SQL hata: {e}\nTablolar: {names}\nt sutunlari: {cols}")


def cmd_get(a):
    if kind(a.file) == "sqlite":
        sys.exit("sqlite icin sql kullan")
    try:
        obj = load_tree(a.file)
    except ValueError:
        emit(xml_get(a.file, a.path, a.limit, a.width), a.max_tokens)
        return
    res = tree_get(obj, a.path)
    if isinstance(res, list) and len(res) > a.limit:
        s = json.dumps(res[: a.limit], ensure_ascii=False, indent=1, default=str) + f"\n[{len(res)} ogeden ilk {a.limit}; --limit]"
    else:
        s = json.dumps(res, ensure_ascii=False, indent=1, default=str)
    emit(s, a.max_tokens, hint="daha dar yol ver veya [0:5] gibi dilimle")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)

    def P(name, fn):
        p = sp.add_parser(name); p.add_argument("file"); p.add_argument("--sheet"); add_common_args(p)
        p.set_defaults(f=fn)
        return p
    p = P("probe", cmd_probe); p.add_argument("--depth", type=int, default=6); p.add_argument("--max-cols", type=int, default=80)
    p = P("head", cmd_head); p.add_argument("-n", type=int, default=10); p.add_argument("--cols")
    p = P("rows", cmd_rows); p.add_argument("range"); p.add_argument("--cols")
    p = P("grep", cmd_grep); p.add_argument("regex"); p.add_argument("--cols"); p.add_argument("--limit", type=int, default=50)
    p = P("sql", cmd_sql); p.add_argument("query"); p.add_argument("--limit", type=int, default=50)
    p = P("get", cmd_get); p.add_argument("path"); p.add_argument("--limit", type=int, default=50)
    p.add_argument("--width", type=int, default=300, help="xml: oge metni karakter siniri (0 = tamami)")
    a = ap.parse_args()
    _run(a.f, a)


if __name__ == "__main__":
    main()
