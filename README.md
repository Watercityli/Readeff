<div align="center">

# 📖 Readeff

**Read every file with far fewer tokens — without losing content.**
**Her dosyayı çok daha az token ile, içerik kaybetmeden oku.**

A [Claude Code](https://claude.com/claude-code) skill · Bir Claude Code skill'i

[![tests](https://github.com/Watercityli/Readeff/actions/workflows/tests.yml/badge.svg)](https://github.com/Watercityli/Readeff/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-success)
![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-D97757)
![Savings](https://img.shields.io/badge/token%20savings-90--99%25-brightgreen)
![Lossless](https://img.shields.io/badge/verify-lossless-8A2BE2)
![License](https://img.shields.io/badge/license-MIT-blue)

[🇹🇷 Türkçe](#-türkçe) · [🇬🇧 English](#-english)

</div>

---

## 🇹🇷 Türkçe

### Nedir?

Claude Code büyük bir PDF'i, Excel'i, log dosyasını veya kod dosyasını doğrudan okuduğunda yüz binlerce token harcayabilir. **Readeff** önce dosyanın **haritasını** çıkarır (yapı, boyut, istatistik), sonra yalnızca gereken sayfayı, bölümü, satırı ya da görsel bölgesini okutur. Küçük dosyalarda ise birçoğunu **tek çağrıda, kayıpsız sıkıştırarak** okur.

```
dosya ──► readeff.py ──► tür tespiti ──► ucuz harita (probe) ──► hedefli okuma ──► coverage: neresi okunmadı?
                                                          └──► büyükse: parçala → alt agent özetleri
küçük dosyalar ──► readeff.py cat / bundle ──► tek çağrı, kayıpsız sıkıştırma
```

### 📊 Karşılaştırma: doğrudan okuma ve Readeff

Ölçüm gerçek dosyalarla, tiktoken `cl100k` ile yapıldı. "Doğrudan" değeri, Claude'un `Read` ile göreceği tam içeriktir: satır numaralı metin, PDF'in tüm metni, DOCX'in ham XML'i, Excel'in tüm satırları. "Readeff" değeri ise harita ile bir hedefli adımın toplamıdır.

```mermaid
---
config:
  themeVariables:
    xyChart:
      plotColorPalette: "#e5534b, #2ea043"
---
xychart-beta
    title "Harcanan token (bin) — kırmızı: doğrudan, yeşil: Readeff"
    x-axis ["PDF 169 s.", "DOCX", "Excel 3000 satır", "C++ header", "12 JS dosyası"]
    y-axis "bin token" 0 --> 100
    bar [74.9, 95.1, 97.6, 32.2, 26.4]
    bar [2.9, 3.4, 0.7, 3.0, 19.3]
```

```mermaid
---
config:
  themeVariables:
    xyChart:
      plotColorPalette: "#2ea043"
---
xychart-beta
    title "Token tasarrufu (%)"
    x-axis ["Log 680k", "Excel", "SQLite", "Notebook", "JSON", "E-posta", "PDF", "DOCX", "Sunum", "C++", "Markdown", "12 küçük dosya"]
    y-axis "%" 0 --> 100
    bar [99.6, 99.3, 99.9, 99.8, 99.6, 99.7, 96.2, 96.5, 93, 90.6, 87, 26.6]
```

| Senaryo | Doğrudan | Readeff | Kazanç |
|---|---:|---:|---:|
| 📜 Log dosyası (680k token), hataları bul | 680.8k | 2.4k | **%99.6** |
| 📊 3000 satırlık Excel, bölge toplamı (`sql`) | 97.6k | 0.7k | **%99.3** |
| 🗄️ 10.5k satırlı SQLite, sayım | 313k | 0.2k | **%99.9** |
| 📓 Jupyter notebook (görsel çıktılı) | 456k | 0.9k | **%99.8** |
| 🌳 2000 kayıtlı JSON API yanıtı | 136k | 0.5k | **%99.6** |
| ✉️ E-posta (alıntı geçmişi + ek) | 72k | 0.2k | **%99.7** |
| 📄 169 sayfalık PDF, bir bölüm | 74.9k | 2.9k | **%96.2** |
| 📝 DOCX sözleşme, tamamı (ham XML'e karşı) | 95.1k | 3.4k | **%96.5** |
| 🖥️ 12 slaytlık sunum, tek slayt | 8k | 0.6k | **%93** |
| 💻 C++ header 2.6k satır, bir fonksiyon | 32.2k | 3.0k | **%90.6** |
| 📘 Markdown / EPUB, tek bölüm | 11k / 15k | 1.5k / 1.6k | **%86–89** |
| 📦 12 küçük JS dosyası, **hepsi** (`cat`) | 26.4k | 19.3k | **%26.6** |

#### Küçük dosyalar: tek tek `Read` ve tek `cat` çağrısı

Küçük dosyada harita çıkarmanın anlamı yoktur; asıl kazanç tek çağrı ve kayıpsız sıkıştırmadır. Sondaki boşluklar ve art arda boş satırlar atılır, `Read`'in satır numarası öneki kalkar. İçerik değişmez.

```mermaid
---
config:
  themeVariables:
    xyChart:
      plotColorPalette: "#e5534b, #d29922, #2ea043"
---
xychart-beta
    title "Küçük dosya setleri (bin token) — kırmızı: Read×N, sarı: cat -n, yeşil: cat"
    x-axis ["12 JS dosyası", "6 Python betiği", "3 C++ header"]
    y-axis "bin token" 0 --> 45
    bar [26.4, 43.4, 39.3]
    bar [24.0, 40.1, 35.0]
    bar [19.3, 34.6, 27.2]
```

### 🛡️ İçerik kaybı yok: nasıl garanti ediliyor?

| Koruma | Ne yapar |
|---|---|
| `readeff.py verify <dosya>` | Readeff çıktısını **bağımsız bir ham çıkarımla** kelime kelime karşılaştırır ve eksik kelimeyi bağlamıyla gösterir. Kayıp yoksa çıkış kodu 0, varsa 1 olur. |
| Kapsama defteri | Bir parça yalnızca **eksiksiz basıldıysa** "okundu" sayılır. `readeff.py coverage <dosya>` okunmayan sayfa, satır ya da blok aralıklarını listeler. |
| Kesme uyarısı | Çıktı token sınırını aşarsa sona `KESILDI … GOSTERILMEDI` yazılır ve o çıktı okundu sayılmaz. |
| Sessiz atma yok | PDF'te her sayfada tekrar eden üst/alt bilgi bir kez listelenir, sayfa numaraları sayfa başlığında kalır. Notebook çıktısı kısaltılırsa kaç karakter kaldığı yazılır. |
| Testler + CI | Her formatın sorunlu yerlerine (metin kutusu, `mc:AlternateContent`, grafik, yorum, dipnot, üst/alt bilgi, alıntılanmış e-posta, iletilen e-posta, yalnızca HTML çıktısı, dosya sonundaki cp1254 baytları) işaret kelimeleri gömülür; her push'ta Ubuntu ve Windows'ta test edilir. |

Gerçek dosyalarda `verify` sonucu, ham kelimelerin bulunma oranı:

| Dosya | Ham kelime | Sonuç |
|---|---:|---|
| 169 sayfalık PDF kılavuz | 46,847 | ✅ %100 |
| Chromium lisans HTML'i | 1,348,204 | ✅ %100 |
| Jupyter notebook | 12,093 | ✅ %100 |
| DOCX sözleşme | 2,755 | ✅ %100 |
| Excel 3000 satır | 9000 sayı + 3000 tarih | ✅ %100 |
| PPTX, EPUB, EML, CSV, JSONL, log, Markdown | — | ✅ %100 |

### Desteklenen dosya türleri

| Tür | Araç | Harita ne gösterir | Hedefli okuma |
|---|---|---|---|
| 📄 PDF | `pdftool.py` | sayfa sayısı, içindekiler, az metinli, tablo ve taranmış sayfalar | `find`, `text -p 3-7`, `chunk`, `--tables`, `ocr`, `render` |
| 📝 Word, PowerPoint, ODT/ODP, EPUB, HTML, RTF | `docview.py` | başlık ağacı ve bölüm boyutları, slayt başlıkları; grafik, SmartArt, metin kutusu ve üst/alt bilgi dahil | `text -s "Başlık"`, `text -r 3-7`, `find` |
| ✉️ E-posta (.eml) | `docview.py` | başlıklar, gövde, alıntı geçmişi, iletilen mesajlar, metin ekleri | `text`, `media` (ekleri çıkar) |
| 📓 Jupyter (.ipynb) | `docview.py` | hücreler ve çıktılar (yalnızca HTML olan çıktılar dahil) | `text -r 1-5 --outputs 0` |
| 📊 Excel, CSV, ODS, JSONL, SQLite, Parquet | `dataview.py` | sütun profili, gizli sayfalar, hücre yorumları, tarih-saat | **`sql "SELECT … FROM t"`**, `head`, `rows`, `grep` |
| 🌳 JSON, YAML, TOML, XML, HAR | `dataview.py` | şema ağacı (anahtar, tip, aralık, örnek) | `get 'items[0:3].user'` |
| 📜 Log, TXT, Markdown | `textview.py` | başlıklar (satır no), log seviyeleri, zaman aralığı, şablonlar | `templates`, `grep -C 2`, `section`, `lines 48 62` |
| 💻 Kod (Python, C/C++, JS/TS, Svelte, Vue, Java, C#, Go, Rust, Proto, GraphQL, Terraform…) | `codemap.py` | sınıf, fonksiyon ve metotlar satır aralıklarıyla; struct alanları; Svelte/Vue şablon blokları | `--grep AD`, `--fields`, klasörde `grep -A 25 -g '*.ts'` |
| 🗂️ Birçok küçük dosya | `bundle.py` | — | `cat a.ts b.ts`, `bundle src -g '*.svelte'` |
| 🖼️ Görseller, SVG | `imgview.py` / `readeff.py` | boyut ve Read maliyeti; SVG öğeleri ve metinleri | `thumb --grid`, `crop`, `shrink`, `tiles` |
| 📦 Zip, Tar, Jar, Whl | `zipview.py` | ağaç, istatistik, güvenlik uyarıları | `grep`, `cat`, güvenli `extract` |
| 🎬 Medya, NumPy, eski doc/xls/ppt | `readeff.py` | temel bilgi; LibreOffice kuruluysa eski Office dosyası otomatik ve kayıpsız dönüştürülür | `strings` |

### Kurulum

```powershell
# Windows (PowerShell)
git clone https://github.com/Watercityli/Readeff "$env:USERPROFILE\.claude\skills\readeff"
```

```bash
# macOS / Linux
git clone https://github.com/Watercityli/Readeff ~/.claude/skills/readeff
```

Claude Code yeniden başlatıldığında skill otomatik olarak listelenir.

**İsteğe bağlı Read koruması:** Büyük bir dosyayı offset/limit vermeden doğrudan okumaya kalkan `Read` çağrısını durdurur ve yerine uygun readeff komutunu önerir. Eşikler: metin için 48 KB, PDF için 200 KB; Office ve arşiv dosyaları her zaman.

```powershell
python -P "$env:USERPROFILE\.claude\skills\readeff\scripts\readeff.py" install-hook   # kaldır: --uninstall
```

### Gereksinimler

| | Gerekli mi? | Not |
|---|---|---|
| Python 3.11+ | ✅ Evet | Betikler yalnızca standart kütüphaneyi kullanır |
| `pdftotext` (poppler) | PDF için | Windows'ta Git for Windows ile gelir |
| Pillow, PyYAML, tiktoken | İsteğe bağlı | Görsel düzenleme, YAML, kesin token sayımı |
| PyMuPDF, tesseract, LibreOffice, pyarrow, ffmpeg | İsteğe bağlı | PDF tablo/render, OCR, eski Office dosyaları, Parquet, medya |

Skill, Claude'a kullanıcıya sormadan hiçbir şey kurmamasını söyler; eksik bir araç olduğunda kurulum komutunu yalnızca önerir.

### Elle kullanım

```powershell
$RE = "$env:USERPROFILE\.claude\skills\readeff\scripts"
python -P "$RE\readeff.py" rapor.pdf                          # otomatik harita (büyük dosyada önbellekli)
python -P "$RE\readeff.py" cat a.ts b.ts c.svelte -n          # küçük dosyalar tek çağrıda
python -P "$RE\readeff.py" bundle src -g "*.ts,*.svelte"      # klasördeki küçük dosyalar
python -P "$RE\dataview.py" sql satis.xlsx "SELECT Sehir, SUM(Tutar) FROM t GROUP BY 1"
python -P "$RE\textview.py" grep src "fn pause" -A 25 -g "*.rs"
python -P "$RE\readeff.py" coverage rapor.pdf                 # hangi sayfalar okunmadı?
python -P "$RE\readeff.py" verify rapor.docx                  # kayıpsızlık kontrolü
```

Tüm komutlarda `-h` vardır. Testleri çalıştırmak için: `python -m unittest discover -s tests -v`

### Lisans

[MIT](LICENSE) © Eren Gün

---

## 🇬🇧 English

### What is it?

When Claude Code reads a large PDF, spreadsheet, log or source file directly, it can burn hundreds of thousands of tokens. **Readeff** first builds a cheap **map** of the file (structure, size, stats) and then reads only the page, section, rows, line range or image region that is needed. Many small files are read in **one call, compacted losslessly**.

```
file ──► readeff.py ──► type detection ──► cheap map (probe) ──► targeted read ──► coverage: what is still unread?
                                                         └──► if huge: chunk → sub-agent summaries
small files ──► readeff.py cat / bundle ──► one call, lossless compaction
```

### 📊 Comparison: direct read vs Readeff

Measured on real files with tiktoken `cl100k`. "Direct" is the full content Claude would see with `Read`: numbered text lines, the PDF's whole text, the DOCX's raw XML, every spreadsheet row. "Readeff" is the map plus one targeted step.

```mermaid
---
config:
  themeVariables:
    xyChart:
      plotColorPalette: "#e5534b, #2ea043"
---
xychart-beta
    title "Tokens spent (thousands) — red: direct, green: Readeff"
    x-axis ["PDF 169 p.", "DOCX", "Excel 3000 rows", "C++ header", "12 JS files"]
    y-axis "k tokens" 0 --> 100
    bar [74.9, 95.1, 97.6, 32.2, 26.4]
    bar [2.9, 3.4, 0.7, 3.0, 19.3]
```

```mermaid
---
config:
  themeVariables:
    xyChart:
      plotColorPalette: "#2ea043"
---
xychart-beta
    title "Token savings (%)"
    x-axis ["Log 680k", "Excel", "SQLite", "Notebook", "JSON", "E-mail", "PDF", "DOCX", "Slides", "C++", "Markdown", "12 small files"]
    y-axis "%" 0 --> 100
    bar [99.6, 99.3, 99.9, 99.8, 99.6, 99.7, 96.2, 96.5, 93, 90.6, 87, 26.6]
```

| Scenario | Direct | Readeff | Saved |
|---|---:|---:|---:|
| 📜 Log file (680k tokens), find errors | 680.8k | 2.4k | **99.6%** |
| 📊 3,000-row Excel, totals per region (`sql`) | 97.6k | 0.7k | **99.3%** |
| 🗄️ SQLite with 10.5k rows, count | 313k | 0.2k | **99.9%** |
| 📓 Jupyter notebook with image outputs | 456k | 0.9k | **99.8%** |
| 🌳 JSON API response, 2,000 records | 136k | 0.5k | **99.6%** |
| ✉️ E-mail with quoted history + attachment | 72k | 0.2k | **99.7%** |
| 📄 169-page PDF, one chapter | 74.9k | 2.9k | **96.2%** |
| 📝 DOCX contract, whole (vs raw XML) | 95.1k | 3.4k | **96.5%** |
| 🖥️ 12-slide deck, one slide | 8k | 0.6k | **93%** |
| 💻 2.6k-line C++ header, one function | 32.2k | 3.0k | **90.6%** |
| 📘 Markdown / EPUB, one section | 11k / 15k | 1.5k / 1.6k | **86–89%** |
| 📦 12 small JS files, **all of them** (`cat`) | 26.4k | 19.3k | **26.6%** |

#### Small files: `Read` one by one vs one `cat` call

Mapping a small file is pointless; the gain is one call plus lossless compaction. Trailing whitespace and runs of blank lines are removed, and `Read`'s line-number prefix is dropped. The content itself is unchanged.

```mermaid
---
config:
  themeVariables:
    xyChart:
      plotColorPalette: "#e5534b, #d29922, #2ea043"
---
xychart-beta
    title "Small-file sets (k tokens) — red: Read×N, yellow: cat -n, green: cat"
    x-axis ["12 JS files", "6 Python scripts", "3 C++ headers"]
    y-axis "k tokens" 0 --> 45
    bar [26.4, 43.4, 39.3]
    bar [24.0, 40.1, 35.0]
    bar [19.3, 34.6, 27.2]
```

### 🛡️ No content loss: how it is guaranteed

| Safeguard | What it does |
|---|---|
| `readeff.py verify <file>` | Compares Readeff's output word by word with an **independent raw extraction** and shows any missing word in context. Exits 0 when nothing is lost, 1 otherwise. |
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
| PPTX, EPUB, EML, CSV, JSONL, log, Markdown | — | ✅ 100% |

### Supported formats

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

### Installation

```powershell
# Windows (PowerShell)
git clone https://github.com/Watercityli/Readeff "$env:USERPROFILE\.claude\skills\readeff"
```

```bash
# macOS / Linux
git clone https://github.com/Watercityli/Readeff ~/.claude/skills/readeff
```

After restarting Claude Code the skill is listed automatically.

**Optional Read guard:** stops a `Read` call that would load a big file whole without offset/limit, and suggests the matching readeff command instead. Thresholds: 48 KB for text, 200 KB for PDF; Office and archive files always.

```bash
python3 -P ~/.claude/skills/readeff/scripts/readeff.py install-hook   # remove: --uninstall
```

### Requirements

| | Required? | Note |
|---|---|---|
| Python 3.11+ | ✅ Yes | Scripts use the standard library only |
| `pdftotext` (poppler) | For PDFs | Ships with Git for Windows |
| Pillow, PyYAML, tiktoken | Optional | Image editing, YAML, exact token counts |
| PyMuPDF, tesseract, LibreOffice, pyarrow, ffmpeg | Optional | PDF tables/render, OCR, legacy Office, Parquet, media |

The skill tells Claude never to install anything without asking the user; when a tool is missing it only suggests the install command.

### Manual use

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
