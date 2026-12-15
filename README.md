<div align="center">

# 📖 Readeff

**Read every file with far fewer tokens — without losing content.**
**Her dosyayı çok daha az token ile, içerik kaybetmeden oku.**

A [Claude Code](https://claude.com/claude-code) skill · Bir Claude Code skill'i

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-success)
![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-D97757)
![Savings](https://img.shields.io/badge/token%20savings-85--99%25-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

[🇹🇷 Türkçe](#-türkçe) · [🇬🇧 English](#-english)

</div>

---

## 🇹🇷 Türkçe

### Nedir?

Claude Code büyük bir PDF'i, Excel'i, log dosyasını veya kod dosyasını doğrudan okuduğunda yüz binlerce token harcayabilir. **Readeff**, önce dosyanın **haritasını** çıkarır (yapı, boyut, istatistik), sonra yalnızca gereken sayfayı, bölümü, satırı ya da görsel bölgesini okutur.

```
dosya ──► readeff.py ──► tür tespiti ──► ucuz harita (probe) ──► hedefli okuma
                                                          └──► büyükse: parçala → alt agent özetleri → not dosyası
```

### Desteklenen dosya türleri

| Tür | Araç | Harita ne gösterir | Hedefli okuma |
|---|---|---|---|
| 📄 PDF | `pdftool.py` | sayfa sayısı, içindekiler, az metinli, tablo ve taranmış sayfalar | `find`, `text -p 3-7`, `chunk` |
| 📝 Word, PowerPoint, ODT/ODP, EPUB, HTML, RTF | `docview.py` | başlık ağacı ve bölüm boyutları, slayt başlıkları, tablo/görsel/not sayıları | `text -s "Başlık"`, `text -r 3-7`, `find` |
| ✉️ E-posta (.eml) | `docview.py` | başlıklar, gövde (alıntı geçmişi atılır), ekler | `text` |
| 📓 Jupyter (.ipynb) | `docview.py` | hücre listesi; uzun çıktılar kırpılır, base64 görseller atlanır | `text -r 1-5` |
| 📊 Excel, CSV, ODS, JSONL, SQLite, Parquet | `dataview.py` | sütun profili (tip, boş, min/max/ort, en sık değerler), örnek satırlar | **`sql "SELECT … FROM t"`**, `head`, `rows`, `grep` |
| 🌳 JSON, YAML, TOML, XML | `dataview.py` | şema ağacı (anahtar, tip, aralık, örnek) | `get 'items[0:3].user'` |
| 📜 Log, TXT, Markdown | `textview.py` | başlıklar (satır no), log seviyeleri, zaman aralığı, şablonlar | `templates`, `grep -C 2`, `section` |
| 💻 Kod (Python, C/C++, JS/TS, Svelte, Vue, Java, C#, Go, Rust…) | `codemap.py` | sınıf, fonksiyon, metot ve satır aralıkları; struct alanları (`--fields`); Svelte/Vue şablon blokları | `--grep AD`, `lines 48 62`, klasörde `grep -A 25 -g '*.ts'` |
| 🖼️ Görseller | `imgview.py` | boyut ve Read maliyeti (token) | `thumb --grid`, `crop`, `shrink`, `tiles` |
| 📦 Zip, Tar, Jar, Whl | `zipview.py` | ağaç, istatistik, güvenlik uyarıları | `grep`, `cat`, güvenli `extract` |
| 🎬 Medya, eski doc/ppt, bilinmeyen ikili | `readeff.py` / `textview.py` | temel bilgi, okunabilir metin parçaları | `strings` |

### Ölçülen kazanç

Ölçüm tiktoken cl100k ile yapıldı. "Doğrudan" sütunu dosyanın ham içeriğinin token sayısı; "Readeff" sütunu harita + bir hedefli adımın toplamı.

| Örnek | Doğrudan | Readeff | Kazanç |
|---|---:|---:|---:|
| 3000 satırlık Excel, şehir bazında toplam | 372k | 0.6k | **%99.8** |
| 20 bin satırlık log, hata özeti | 592k | 0.6k | **%99.9** |
| 10.5k satırlı SQLite, sayım | 313k | 0.2k | **%99.9** |
| Jupyter notebook (görsel çıktılı) | 456k | 0.9k | **%99.8** |
| 2000 kayıtlı JSON API yanıtı | 136k | 0.5k | **%99.6** |
| E-posta (alıntı geçmişi + ek) | 72k | 0.2k | **%99.7** |
| 3000 satırlık CSV, ortalama | 59k | 0.55k | **%99.1** |
| 169 sayfalık PDF, belirli bir soru | ≈240–340k* | 5.2k | **~%98** |
| 12 slaytlık sunum, tek slayt | 8k | 0.6k | **%93** |
| C++ başlık dosyası (stl_vector.h) | 18.8k | 1.8k | **%90** |
| Markdown / EPUB, tek bölüm | 11k / 15k | 1.5k / 1.6k | **%86–89** |

\* PDF sayfalarının görsel maliyeti tahmindir.

### Kurulum

Repo'yu doğrudan kişisel skill klasörüne klonla:

```powershell
# Windows (PowerShell)
git clone https://github.com/Watercityli/Readeff "$env:USERPROFILE\.claude\skills\readeff"
```

```bash
# macOS / Linux
git clone https://github.com/Watercityli/Readeff ~/.claude/skills/readeff
```

Claude Code yeniden başladığında skill otomatik olarak listelenir. Büyük bir dosya okunacağında Claude onu kendisi kullanır; istersen "readeff ile oku" diyerek açıkça da isteyebilirsin.

### Gereksinimler

| | Gerekli mi? | Not |
|---|---|---|
| Python 3.11+ | ✅ Evet | Betikler yalnızca standart kütüphaneyi kullanır |
| `pdftotext` (poppler) | PDF için | Windows'ta Git for Windows ile gelir |
| Pillow | Görsel düzenleme için | `pip install pillow` |
| PyYAML | YAML için | `pip install pyyaml` |
| tiktoken | İsteğe bağlı | Kesin token sayımı için |
| PyMuPDF, pyarrow, tesseract, ffmpeg… | İsteğe bağlı | Ek yetenekler; ayrıntılar `SKILL.md` içinde |

Skill, Claude'a hiçbir şeyi kullanıcıya sormadan kurmamasını söyler.

### Elle kullanım

```powershell
$RE = "$env:USERPROFILE\.claude\skills\readeff\scripts"
python -P "$RE\readeff.py" rapor.pdf                                # otomatik harita
python -P "$RE\dataview.py" sql satis.xlsx "SELECT Sehir, SUM(Tutar) FROM t GROUP BY 1"
python -P "$RE\textview.py" templates app.log --level ERROR         # 20k satır → birkaç düzine şablon
python -P "$RE\codemap.py" src\ --grep pause                         # kod haritası, isimle süzülmüş
python -P "$RE\textview.py" grep src "fn pause" -A 25 -g "*.rs"     # klasörde arama + fonksiyon gövdesi
python -P "$RE\readeff.py" tok dosya.txt                            # token say
```

Tüm komutlarda `-h` vardır. Metin basan komutların çıktısı varsayılan olarak ~8000 token ile sınırlıdır (`--max-tokens` ile değiştirilebilir).

### Lisans

[MIT](LICENSE) © Eren Gün

---

## 🇬🇧 English

### What is it?

When Claude Code reads a large PDF, spreadsheet, log or source file directly, it can burn hundreds of thousands of tokens. **Readeff** first builds a cheap **map** of the file (structure, size, stats) and then reads only the page, section, rows, line range or image region that is actually needed.

```
file ──► readeff.py ──► type detection ──► cheap map (probe) ──► targeted read
                                                         └──► if huge: chunk → sub-agent summaries → notes file
```

### Supported formats

| Type | Tool | Map shows | Targeted read |
|---|---|---|---|
| 📄 PDF | `pdftool.py` | page count, outline, low-text, table and scanned pages | `find`, `text -p 3-7`, `chunk` |
| 📝 Word, PowerPoint, ODT/ODP, EPUB, HTML, RTF | `docview.py` | heading tree with section sizes, slide titles, table/image/note counts | `text -s "Heading"`, `text -r 3-7`, `find` |
| ✉️ E-mail (.eml) | `docview.py` | headers, body (quoted history dropped), attachments | `text` |
| 📓 Jupyter (.ipynb) | `docview.py` | cell list; long outputs trimmed, base64 images skipped | `text -r 1-5` |
| 📊 Excel, CSV, ODS, JSONL, SQLite, Parquet | `dataview.py` | column profile (type, nulls, min/max/mean, top values), sample rows | **`sql "SELECT … FROM t"`**, `head`, `rows`, `grep` |
| 🌳 JSON, YAML, TOML, XML | `dataview.py` | schema tree (keys, types, ranges, examples) | `get 'items[0:3].user'` |
| 📜 Logs, TXT, Markdown | `textview.py` | headings with line numbers, log levels, time span, templates | `templates`, `grep -C 2`, `section` |
| 💻 Code (Python, C/C++, JS/TS, Svelte, Vue, Java, C#, Go, Rust…) | `codemap.py` | classes, functions, methods with line ranges; struct fields (`--fields`); Svelte/Vue template blocks | `--grep NAME`, `lines 48 62`, folder-wide `grep -A 25 -g '*.ts'` |
| 🖼️ Images | `imgview.py` | size and Read cost in tokens | `thumb --grid`, `crop`, `shrink`, `tiles` |
| 📦 Zip, Tar, Jar, Whl | `zipview.py` | tree, stats, safety warnings | `grep`, `cat`, safe `extract` |
| 🎬 Media, legacy doc/ppt, unknown binaries | `readeff.py` / `textview.py` | basic info, readable text runs | `strings` |

### Measured savings

Measured with tiktoken cl100k. "Direct" is the token count of the file's raw content; "Readeff" is the map plus one targeted step.

| Example | Direct | Readeff | Saved |
|---|---:|---:|---:|
| 3,000-row Excel, totals per city | 372k | 0.6k | **99.8%** |
| 20k-line log, error summary | 592k | 0.6k | **99.9%** |
| SQLite with 10.5k rows, count | 313k | 0.2k | **99.9%** |
| Jupyter notebook with image outputs | 456k | 0.9k | **99.8%** |
| JSON API response, 2,000 records | 136k | 0.5k | **99.6%** |
| E-mail with quoted history + attachment | 72k | 0.2k | **99.7%** |
| 3,000-row CSV, average | 59k | 0.55k | **99.1%** |
| 169-page PDF, one specific question | ≈240–340k* | 5.2k | **~98%** |
| 12-slide deck, one slide | 8k | 0.6k | **93%** |
| C++ header (stl_vector.h) | 18.8k | 1.8k | **90%** |
| Markdown / EPUB, one section | 11k / 15k | 1.5k / 1.6k | **86–89%** |

\* Image cost of PDF pages is an estimate.

### Installation

Clone the repo straight into your personal skills folder:

```powershell
# Windows (PowerShell)
git clone https://github.com/Watercityli/Readeff "$env:USERPROFILE\.claude\skills\readeff"
```

```bash
# macOS / Linux
git clone https://github.com/Watercityli/Readeff ~/.claude/skills/readeff
```

After restarting Claude Code the skill is listed automatically. Claude uses it on its own whenever a large file must be read; you can also ask explicitly ("read it with readeff").

### Requirements

| | Required? | Note |
|---|---|---|
| Python 3.11+ | ✅ Yes | Scripts use the standard library only |
| `pdftotext` (poppler) | For PDFs | Ships with Git for Windows |
| Pillow | For image editing | `pip install pillow` |
| PyYAML | For YAML | `pip install pyyaml` |
| tiktoken | Optional | Exact token counts |
| PyMuPDF, pyarrow, tesseract, ffmpeg… | Optional | Extra capabilities; see `SKILL.md` |

The skill tells Claude never to install anything without asking the user.

### Manual use

```bash
RE=~/.claude/skills/readeff/scripts
python -P $RE/readeff.py report.pdf                                 # automatic map
python -P $RE/dataview.py sql sales.xlsx "SELECT City, SUM(Total) FROM t GROUP BY 1"
python -P $RE/textview.py templates app.log --level ERROR           # 20k lines → a few dozen templates
python -P $RE/codemap.py src/ --grep pause                          # code map filtered by name
python -P $RE/textview.py grep src "fn pause" -A 25 -g "*.rs"       # folder-wide search + function body
python -P $RE/readeff.py tok file.txt                               # count tokens
```

Every command has `-h`. Text output is capped at ~8,000 tokens by default (change with `--max-tokens`).

### License

[MIT](LICENSE) © Eren Gün

> ℹ️ The skill's instructions (`SKILL.md`) and script messages are in Turkish; Claude understands them regardless of the language you chat in.

---

<div align="center">

### ☕ Destek ol · Support

Readeff işine yaradıysa bir kahve ısmarlayabilirsin!
If Readeff saves you tokens, consider buying me a coffee!

[![Support me on Patreon](https://img.shields.io/badge/Patreon-Support%20me-F96854?style=for-the-badge&logo=patreon&logoColor=white)](https://www.patreon.com/c/erengun/membership)

</div>
