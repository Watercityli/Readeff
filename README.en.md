<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/hero-en-dark.svg"><img src="docs/charts/hero-en-light.svg" width="100%" alt="Readeff: read any file with far fewer tokens, without losing content"></picture>

[![tests](https://github.com/Watercityli/Readeff/actions/workflows/tests.yml/badge.svg)](https://github.com/Watercityli/Readeff/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-success)
![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-D97757)
![Savings](https://img.shields.io/badge/token%20savings-90--99%25-brightgreen)
![Lossless](https://img.shields.io/badge/verify-lossless-8A2BE2)
![License](https://img.shields.io/badge/license-MIT-blue)

[Türkçe](README.md) · **English**

<a href="#how">How it works</a> · <a href="#compare">Comparison</a> · <a href="#lossless">Lossless</a> · <a href="#formats">Formats</a> · <a href="#install">Install</a> · <a href="#manual">Manual use</a>

</div>

> [!TIP]
> **Start in 30 seconds.** Clone, restart Claude Code, then ask as usual: "find the cancellation terms in this PDF". The skill kicks in by itself on big files.
>
> ```powershell
> git clone https://github.com/Watercityli/Readeff "$env:USERPROFILE\.claude\skills\readeff"
> ```
> macOS / Linux: `git clone https://github.com/Watercityli/Readeff ~/.claude/skills/readeff` · Details: [Installation](#install)

---

<a id="how"></a>

## What is it?

When Claude Code reads a large PDF, spreadsheet, log or source file directly, it can burn hundreds of thousands of tokens. **Readeff** first builds a cheap **map** of the file (structure, size, stats) and then reads only the page, section, rows, line range or image region that is needed. Many small files are read in **one call, compacted losslessly**.

### 🗺️ The mapping system

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/mapping-en-dark.svg"><img src="docs/charts/mapping-en-light.svg" width="100%" alt="Mapping system: file, router, seven type tools, map, targeted read, coverage ledger and verify"></picture>

1. **Router** (`readeff.py`) detects the type from the extension and the first bytes, converts legacy formats (`.doc`, `.ppt`) with LibreOffice when present, and hands the file to one of seven tools.
2. **Map** (probe) shows the skeleton, not the content. For code one algorithm serves every language: signature detail is lowered step by step until the map fits ~5% of the file (parameter noise → fold short members → parameter counts); symbol names and line addresses survive every level. For other types: headings and sections with line/page addresses, the approximate token size of each part, table/image/code pages, column statistics. Repeats where only numbers change (`Section 1…15`, `df0…df14`) fold into one line. A map is usually **1–5%** of the file.
3. **Targeted read** fetches only the needed part by its address: `text -p 47`, `section 'Title'`, `sql "SELECT …"`, `lines 120 180`.
4. **Coverage ledger** marks every part shown in full; the unread range decides the next step. **verify** compares the output word by word with an independent extraction.
5. **Cache** keeps the map of big files and PDF page text, so later steps on the same file return instantly. **Read hooks** stop whole reads of big files and record what Read showed.

Small files skip the map: `readeff.py cat` / `bundle` reads many of them in one call, compacted losslessly.

<details>
<summary>Example map: 30 KB markdown (~8.8k tokens) → 11 lines</summary>

```
guide.md  30KB  182 satir  kodlama=utf-8  ~8832 token
Basliklar (satir no; boyut = sonraki basliga kadar; derinlik<=3):
L1 Proje Kilavuzu  (~97 tok)
  L3 Bolum 1  (~194 tok)
    L7 Alt bolum 1.1  (~388 tok)
  … ayni desende 13 tekrar daha (L15..L159; yalnizca sayilar degisiyor)
  L171 Bolum 15  (~194 tok)
    L175 Alt bolum 15.1  (~388 tok)
[readeff] sonraki: textview.py grep <f> RX -C 2 | section <f> 'BASLIK' | lines <f> a b
```

(The tool output is in Turkish; the structure is the point.)

</details>


### Example code map

A real file: GCC's `stl_tree.h` header (2.6k lines, **21.8k tokens**). The first lines of its map, first with full signatures (`--detail 0`), then in the default adaptive form:

**Full signatures** · whole map 2.6k tokens

```
L75-2617  namespace std _GLIBCXX_VISIBILITY(default)
  L97-134  struct _Rb_tree_node_base
  L138-161  struct _Rb_tree_key_compare
    L142-146  _Rb_tree_key_compare()
    L148-150  _Rb_tree_key_compare(const _Key_compare& __comp)
    L156-159  _Rb_tree_key_compare(_Rb_tree_key_compare&& __x)
  L164-209  struct _Rb_tree_header
    L176-185  _Rb_tree_header(_Rb_tree_header&& __x) noexcept
    L189-199  _M_move_data(_Rb_tree_header& __from)
    L202-208  _M_reset()
  L212-237  struct _Rb_tree_node : public _Rb_tree_node_base
    L220-221  _M_valptr()
    L224-225  _M_valptr() const
    L230-231  _M_valptr()
```

**Adaptive (level 3)** · whole map 1.8k tokens, 8% of the file

```
L75-2617  namespace std _GLIBCXX_VISIBILITY(default)
  L97-134  struct _Rb_tree_node_base
  L138-161  struct _Rb_tree_key_compare
    L142-146  _Rb_tree_key_compare()
    L148-150, L156-159  _Rb_tree_key_compare(…1)
  L164-209  struct _Rb_tree_header
    L176-185  _Rb_tree_header(…1) noexcept
    L189-199  _M_move_data(…1)
    L202-208  _M_reset()
  L212-237  struct _Rb_tree_node : public _Rb_tree_node_base
    kisa (4, <= 3 satir): _M_valptr L220,224,230,234
  L252-321  struct _Rb_tree_iterator
```

Every symbol keeps its name and line address: the four `_M_valptr` overloads fold into one line and parameter lists become counts. To read a function, use its address (`textview.py lines stl_tree.h 189 199`) or ask for the full signature (`codemap.py stl_tree.h --grep _M_move_data`). (The tool's own words, like `kisa … satir` = "short … lines", are Turkish.)

<a id="compare"></a>

## 📊 Comparison: direct read vs Readeff

Measured on real files with tiktoken `cl100k`. "Direct" is the full content Claude would see with `Read`: numbered text lines, the PDF's whole text, the DOCX's raw XML, every spreadsheet row. "Readeff" is the map plus one targeted step.

<table>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/tokens-en-dark.svg"><img src="docs/charts/tokens-en-light.svg" width="100%" alt="tokens"></picture></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/savings-en-dark.svg"><img src="docs/charts/savings-en-light.svg" width="100%" alt="savings"></picture></td>
</tr>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/small-en-dark.svg"><img src="docs/charts/small-en-light.svg" width="100%" alt="small"></picture></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/lossless-en-dark.svg"><img src="docs/charts/lossless-en-light.svg" width="100%" alt="lossless"></picture></td>
</tr>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/langsize-en-dark.svg"><img src="docs/charts/langsize-en-light.svg" width="100%" alt="code map size by language"></picture></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/langerr-en-dark.svg"><img src="docs/charts/langerr-en-light.svg" width="100%" alt="errors and loss by language"></picture></td>
</tr>
</table>

The language charts come from `docs/bench/lang_eval.py`: it writes a file of the same shape in 12 languages (6 classes, 96 symbols) and counts missed and false symbols in the map, addresses lost by compaction, and the `verify` result. It also runs in the tests on every push.

<details>
<summary>📋 All measurements (table)</summary>

| Scenario | Direct | Readeff | Saved |
|---|---:|---:|---:|
| 📜 Log file (680k tokens), find errors | 680.8k | 2.3k | **99.7%** |
| 📊 3,000-row Excel, totals per region (`sql`) | 97.6k | 0.6k | **99.4%** |
| 🗄️ SQLite with 10.5k rows, count | 313k | 0.2k | **99.9%** |
| 📓 Jupyter notebook with image outputs | 456k | 0.9k | **99.8%** |
| 🌳 JSON API response, 2,000 records | 136k | 0.5k | **99.6%** |
| ✉️ E-mail with quoted history + attachment | 72k | 0.2k | **99.7%** |
| 📄 169-page PDF, one chapter | 74.9k | 2.8k | **96.3%** |
| 📝 DOCX contract, whole (vs raw XML) | 95.1k | 3.4k | **96.5%** |
| 🖥️ 12-slide deck, one slide | 8k | 0.6k | **93%** |
| 💻 2.6k-line C++ header, one function | 32.2k | 2.3k | **92.9%** |
| 📘 Markdown / EPUB, one section | 11k / 15k | 1.5k / 1.6k | **86–89%** |
| 📦 12 small JS files, **all of them** (`cat`) | 26.4k | 19.3k | **26.6%** |

</details>

### Small files: `Read` one by one vs one `cat` call

Mapping a small file is pointless; the gain is one call plus lossless compaction. Trailing whitespace and runs of blank lines are removed, and `Read`'s line-number prefix is dropped. The content itself is unchanged.

<a id="lossless"></a>

## 🛡️ No content loss: how it is guaranteed

| Safeguard | What it does |
|---|---|
| `readeff.py verify <file>` | Compares Readeff's output word by word with an **independent raw extraction** and shows any missing word in context. Exits 0 when nothing is lost, 1 otherwise. RTF gets its own reader, JSON/YAML/TOML/XML an independent parse, SQLite a cell-by-cell comparison plus row counts, and PDF a page-by-page cross-check with a second extractor. |
| Coverage ledger | A part counts as "read" only if it was **printed in full**. `readeff.py coverage <file>` lists the unread page, line or block ranges. |
| Truncation notice | Output over the token cap ends with `KESILDI … GOSTERILMEDI` ("cut … not shown") and is not counted as read. |
| Nothing dropped silently | PDF headers/footers repeated on every page are listed once, and printed page numbers stay in each page marker. A trimmed notebook output says how many characters were left out. |
| Tests + CI | Marker words are planted in the tricky spots of each format: text boxes, `mc:AlternateContent`, charts, comments, footnotes, headers/footers, quoted and forwarded mail, HTML-only outputs, cp1254 bytes at the end of a file. Every push is tested on Ubuntu and Windows. |

`verify` on real files (share of raw words found):

| File | Raw words | Result |
|---|---:|---|
| 169-page PDF manual | 46,847 | ✅ 100% |
| Chromium licenses HTML | 1,348,204 | ✅ 100% |
| Jupyter notebook | 12,093 | ✅ 100% |
| DOCX contract | 2,755 | ✅ 100% |
| Excel, 3,000 rows | 9,000 numbers + 3,000 dates | ✅ 100% |
| SQLite (2 tables, 10.5k rows) | 71,500 | ✅ 100% |
| JSON API response | 30,008 | ✅ 100% |
| PPTX, EPUB, EML, CSV, JSONL, YAML, log, Markdown | — | ✅ 100% |

<a id="formats"></a>

## Supported formats

| Type | Tool | Map shows | Targeted read |
|---|---|---|---|
| 📄 PDF | `pdftool.py` | page count, outline, low-text, table and scanned pages | `find`, `text -p 3-7`, `chunk`, `--tables`, `ocr`, `render` |
| 📝 Word, PowerPoint, ODT/ODP, EPUB, HTML, RTF | `docview.py` | heading tree with sizes, slide titles; charts, SmartArt, text boxes, headers/footers included | `text -s "Heading"`, `text -r 3-7`, `find` |
| ✉️ E-mail (.eml) | `docview.py` | headers, body, quoted history, forwarded messages, text attachments | `text`, `media` (extract attachments) |
| 📓 Jupyter (.ipynb) | `docview.py` | cells and outputs (HTML-only outputs included) | `text -r 1-5 --outputs 0` |
| 📊 Excel, CSV, ODS, JSONL, SQLite, Parquet | `dataview.py` | column profile, hidden sheets, cell comments, date-times | **`sql "SELECT … FROM t"`**, `head`, `rows`, `grep` |
| 🌳 JSON, YAML, TOML, XML, HAR | `dataview.py` | schema tree (keys, types, ranges, examples) | `get 'items[0:3].user'` |
| 📜 Logs, TXT, Markdown | `textview.py` | headings with line numbers, log levels, time span, templates | `templates`, `grep -C 2`, `section`, `lines 48 62` |
| 💻 Code (Python, C/C++, JS/TS, Svelte, Vue, Java, C#, Go, Rust, Proto, GraphQL, Terraform…) | `codemap.py` | classes, functions, methods with line ranges; struct fields; Svelte/Vue template blocks | `--grep NAME`, `--fields`, folder-wide `grep -A 25 -g '*.ts'` |
| 🗂️ Many small files | `bundle.py` | — | `cat a.ts b.ts`, `bundle src -g '*.svelte'` |
| 🖼️ Images, SVG | `imgview.py` / `readeff.py` | size and Read cost; SVG elements and texts | `thumb --grid`, `crop`, `shrink`, `tiles` |
| 📦 Zip, Tar, Jar, Whl | `zipview.py` | tree, stats, safety warnings | `grep`, `cat`, safe `extract` |
| 🎬 Media, NumPy, legacy doc/xls/ppt | `readeff.py` | basic info; with LibreOffice installed, legacy Office files are converted automatically and losslessly | `strings` |

<a id="install"></a>

## Installation

```powershell
# Windows (PowerShell)
git clone https://github.com/Watercityli/Readeff "$env:USERPROFILE\.claude\skills\readeff"
```

```bash
# macOS / Linux
git clone https://github.com/Watercityli/Readeff ~/.claude/skills/readeff
```

After restarting Claude Code the skill is listed automatically. To update, run `git pull` in the skill folder.

**Optional Read hooks:** stop a `Read` call that would load a big file whole without offset/limit and suggest the matching readeff command instead, and record the lines and pages `Read` showed in the coverage ledger. Thresholds: 48 KB for text, 200 KB for PDF; Office and archive files always.

```bash
python3 -P ~/.claude/skills/readeff/scripts/readeff.py install-hook   # remove: --uninstall
```

## Requirements

| | Required? | Note |
|---|---|---|
| Python 3.11+ | ✅ Yes | Scripts use the standard library only |
| `pdftotext` (poppler) | For PDFs | Ships with Git for Windows |
| Pillow, PyYAML, tiktoken | Optional | Image editing, YAML, exact token counts |
| PyMuPDF, tesseract, LibreOffice, pyarrow, ffmpeg | Optional | PDF tables/render, OCR, legacy Office, Parquet, media |

The skill tells Claude never to install anything without asking the user; when a tool is missing it only suggests the install command.

<a id="manual"></a>

## Manual use

```bash
RE=~/.claude/skills/readeff/scripts
python3 -P $RE/readeff.py report.pdf                         # automatic map (cached for big files)
python3 -P $RE/readeff.py cat a.ts b.ts c.svelte -n          # small files in one call
python3 -P $RE/readeff.py bundle src -g "*.ts,*.svelte"      # every small file under a folder
python3 -P $RE/dataview.py sql sales.xlsx "SELECT City, SUM(Total) FROM t GROUP BY 1"
python3 -P $RE/textview.py grep src "fn pause" -A 25 -g "*.rs"
python3 -P $RE/readeff.py coverage report.pdf                # which pages are still unread?
python3 -P $RE/readeff.py verify report.docx                 # lossless check
```

Every command has `-h`. Run the tests with `python -m unittest discover -s tests -v`.

## License

[MIT](LICENSE) © Eren Gün

> ℹ️ The skill's instructions (`SKILL.md`) and script messages are in Turkish; Claude understands them regardless of the language you chat in.

---

<div align="center">

### ☕ Support

If Readeff saves you tokens, consider buying me a coffee!

[![Support me on Patreon](https://img.shields.io/badge/Patreon-Support%20me-F96854?style=for-the-badge&logo=patreon&logoColor=white)](https://www.patreon.com/c/erengun/membership)

</div>
