<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/hero-tr-dark.svg"><img src="docs/charts/hero-tr-light.svg" width="100%" alt="Readeff: her dosyayı çok daha az token ile, içerik kaybetmeden oku"></picture>

[![tests](https://github.com/Watercityli/Readeff/actions/workflows/tests.yml/badge.svg)](https://github.com/Watercityli/Readeff/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-success)
![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-D97757)
![Savings](https://img.shields.io/badge/token%20savings-90--99%25-brightgreen)
![Lossless](https://img.shields.io/badge/verify-lossless-8A2BE2)
![License](https://img.shields.io/badge/license-MIT-blue)

**Türkçe** · [English](README.en.md)

<a href="#nasil">Nasıl çalışır</a> · <a href="#karsilastirma">Karşılaştırma</a> · <a href="#kayipsiz">Kayıpsızlık</a> · <a href="#bicimler">Biçimler</a> · <a href="#kurulum">Kurulum</a> · <a href="#kullanim">Elle kullanım</a>

</div>

> [!TIP]
> **30 saniyede başla.** Klonla, Claude Code'u yeniden başlat, sonra her zamanki gibi "şu PDF'te iptal koşullarını bul" de. Skill büyük dosyada kendiliğinden devreye girer.
>
> ```powershell
> git clone https://github.com/Watercityli/Readeff "$env:USERPROFILE\.claude\skills\readeff"
> ```
> macOS / Linux: `git clone https://github.com/Watercityli/Readeff ~/.claude/skills/readeff` · Ayrıntılar: [Kurulum](#kurulum)

---

<a id="nasil"></a>

## Nedir?

Claude Code büyük bir PDF'i, Excel'i, log dosyasını veya kod dosyasını doğrudan okuduğunda yüz binlerce token harcayabilir. **Readeff** önce dosyanın **haritasını** çıkarır (yapı, boyut, istatistik), sonra yalnızca gereken sayfayı, bölümü, satırı ya da görsel bölgesini okutur. Küçük dosyalarda ise birçoğunu **tek çağrıda, kayıpsız sıkıştırarak** okur.

### 🗺️ Haritalama sistemi

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/mapping-tr-dark.svg"><img src="docs/charts/mapping-tr-light.svg" width="100%" alt="Haritalama sistemi: dosya, yönlendirici, yedi tür aracı, harita, hedefli okuma, kapsama defteri ve verify"></picture>

1. **Yönlendirici** (`readeff.py`) türü uzantıdan ve dosyanın ilk baytlarından bulur, eski biçimleri (`.doc`, `.ppt`) varsa LibreOffice ile çevirir ve dosyayı yedi araçtan birine verir.
2. **Harita** (probe) dosyanın tamamını değil, iskeletini gösterir. Kodda bütün diller için aynı algoritma çalışır: harita dosyanın ~%5'ine sığana kadar imza ayrıntısı kademeli azaltılır (parametre gürültüsü → kısa üyeleri katlama → parametre sayısı); sembol adları ve satır adresleri hiçbir seviyede kaybolmaz. Diğer türlerde: başlıklar ve bölümler satır/sayfa adresiyle, her bölümün yaklaşık token boyutu, tablo/görsel/kod sayfaları, sütun istatistikleri. Yalnızca sayıları değişen tekrarlar (`Bölüm 1…15`, `df0…df14`) tek satıra katlanır. Harita genelde dosyanın **%1–5'i** kadardır.
3. **Hedefli okuma** haritadaki adresle yalnızca gereken parçayı getirir: `text -p 47`, `section 'Başlık'`, `sql "SELECT …"`, `lines 120 180`.
4. **Kapsama defteri** eksiksiz gösterilen her parçayı işaretler; okunmayan aralık bir sonraki adımı belirler. **verify** çıktıyı bağımsız bir çıkarımla kelime kelime karşılaştırır.
5. **Önbellek** büyük dosyanın haritasını ve PDF sayfa metnini saklar; aynı dosyada sonraki adımlar anında döner. **Read hook'ları** büyük dosyanın tamamen okunmasını durdurur ve Read'in gösterdiklerini deftere işler.

Küçük dosyalarda harita yerine `readeff.py cat` / `bundle` kullanılır: birçok dosya tek çağrıda, kayıpsız sıkıştırılarak okunur.

<details>
<summary>Örnek harita: 30 KB markdown (~8.8k token) → 11 satır</summary>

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

</details>


### Örnek kod haritası

Gerçek bir dosya: GCC'nin `stl_tree.h` başlığı (2.6k satır, **21.8k token**). Aynı haritanın ilk satırları, önce tam imzayla (`--detail 0`), sonra varsayılan uyarlanabilir hâliyle:

**Tam imza** · bütün harita 2.6k token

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

**Uyarlanabilir (seviye 3)** · bütün harita 1.8k token, dosyanın %8'i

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

Her sembolün adı ve satır adresi duruyor: `_M_valptr`'ın dört aşırı yüklemesi tek satıra katlandı, parametre listeleri sayıya indi. Bir fonksiyonu okumak için adresini kullan (`textview.py lines stl_tree.h 189 199`) ya da tam imzayı iste (`codemap.py stl_tree.h --grep _M_move_data`).

<a id="karsilastirma"></a>

## 📊 Karşılaştırma: doğrudan okuma ve Readeff

Ölçüm gerçek dosyalarla, tiktoken `cl100k` ile yapıldı. "Doğrudan" değeri, Claude'un `Read` ile göreceği tam içeriktir: satır numaralı metin, PDF'in tüm metni, DOCX'in ham XML'i, Excel'in tüm satırları. "Readeff" değeri ise harita ile bir hedefli adımın toplamıdır.

<table>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/tokens-tr-dark.svg"><img src="docs/charts/tokens-tr-light.svg" width="100%" alt="tokens"></picture></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/savings-tr-dark.svg"><img src="docs/charts/savings-tr-light.svg" width="100%" alt="savings"></picture></td>
</tr>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/small-tr-dark.svg"><img src="docs/charts/small-tr-light.svg" width="100%" alt="small"></picture></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/lossless-tr-dark.svg"><img src="docs/charts/lossless-tr-light.svg" width="100%" alt="lossless"></picture></td>
</tr>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/langsize-tr-dark.svg"><img src="docs/charts/langsize-tr-light.svg" width="100%" alt="code map size by language"></picture></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/charts/langerr-tr-dark.svg"><img src="docs/charts/langerr-tr-light.svg" width="100%" alt="errors and loss by language"></picture></td>
</tr>
</table>

Dil grafikleri `docs/bench/lang_eval.py` ile üretilir: 12 dilde aynı yapıda bir dosya (6 sınıf, 96 sembol) yazar, haritada kaçan ve yanlış sembolleri, sıkıştırmada kaybolan adresleri ve `verify` sonucunu sayar. Her push'ta testlerde de çalışır.

<details>
<summary>📋 Tüm ölçümler (tablo)</summary>

| Senaryo | Doğrudan | Readeff | Kazanç |
|---|---:|---:|---:|
| 📜 Log dosyası (680k token), hataları bul | 680.8k | 2.3k | **%99.7** |
| 📊 3000 satırlık Excel, bölge toplamı (`sql`) | 97.6k | 0.6k | **%99.4** |
| 🗄️ 10.5k satırlı SQLite, sayım | 313k | 0.2k | **%99.9** |
| 📓 Jupyter notebook (görsel çıktılı) | 456k | 0.9k | **%99.8** |
| 🌳 2000 kayıtlı JSON API yanıtı | 136k | 0.5k | **%99.6** |
| ✉️ E-posta (alıntı geçmişi + ek) | 72k | 0.2k | **%99.7** |
| 📄 169 sayfalık PDF, bir bölüm | 74.9k | 2.8k | **%96.3** |
| 📝 DOCX sözleşme, tamamı (ham XML'e karşı) | 95.1k | 3.4k | **%96.5** |
| 🖥️ 12 slaytlık sunum, tek slayt | 8k | 0.6k | **%93** |
| 💻 C++ header 2.6k satır, bir fonksiyon | 32.2k | 2.3k | **%92.9** |
| 📘 Markdown / EPUB, tek bölüm | 11k / 15k | 1.5k / 1.6k | **%86–89** |
| 📦 12 küçük JS dosyası, **hepsi** (`cat`) | 26.4k | 19.3k | **%26.6** |

</details>

### Küçük dosyalar: tek tek `Read` ve tek `cat` çağrısı

Küçük dosyada harita çıkarmanın anlamı yoktur; asıl kazanç tek çağrı ve kayıpsız sıkıştırmadır. Sondaki boşluklar ve art arda boş satırlar atılır, `Read`'in satır numarası öneki kalkar. İçerik değişmez.

<a id="kayipsiz"></a>

## 🛡️ İçerik kaybı yok: nasıl garanti ediliyor?

| Koruma | Ne yapar |
|---|---|
| `readeff.py verify <dosya>` | Readeff çıktısını **bağımsız bir ham çıkarımla** kelime kelime karşılaştırır ve eksik kelimeyi bağlamıyla gösterir. Kayıp yoksa çıkış kodu 0, varsa 1 olur. RTF için ayrı bir okuyucu, JSON/YAML/TOML/XML için bağımsız parse, SQLite için hücre hücre karşılaştırma ve satır sayısı, PDF için ikinci bir çıkarıcıyla sayfa sayfa çapraz kontrol kullanır. |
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
| SQLite (2 tablo, 10.5k satır) | 71,500 | ✅ %100 |
| JSON API yanıtı | 30,008 | ✅ %100 |
| PPTX, EPUB, EML, CSV, JSONL, YAML, log, Markdown | — | ✅ %100 |

<a id="bicimler"></a>

## Desteklenen dosya türleri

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

<a id="kurulum"></a>

## Kurulum

```powershell
# Windows (PowerShell)
git clone https://github.com/Watercityli/Readeff "$env:USERPROFILE\.claude\skills\readeff"
```

```bash
# macOS / Linux
git clone https://github.com/Watercityli/Readeff ~/.claude/skills/readeff
```

Claude Code yeniden başlatıldığında skill otomatik olarak listelenir. Güncellemek için skill klasöründe `git pull` yeterli.

**İsteğe bağlı Read hook'ları:** Büyük bir dosyayı offset/limit vermeden doğrudan okumaya kalkan `Read` çağrısını durdurur ve yerine uygun readeff komutunu önerir. Ayrıca `Read`'in gösterdiği satır ve sayfaları kapsama defterine işler. Eşikler: metin için 48 KB, PDF için 200 KB; Office ve arşiv dosyaları her zaman.

```powershell
python -P "$env:USERPROFILE\.claude\skills\readeff\scripts\readeff.py" install-hook   # kaldır: --uninstall
```

## Gereksinimler

| | Gerekli mi? | Not |
|---|---|---|
| Python 3.11+ | ✅ Evet | Betikler yalnızca standart kütüphaneyi kullanır |
| `pdftotext` (poppler) | PDF için | Windows'ta Git for Windows ile gelir |
| Pillow, PyYAML, tiktoken | İsteğe bağlı | Görsel düzenleme, YAML, kesin token sayımı |
| PyMuPDF, tesseract, LibreOffice, pyarrow, ffmpeg | İsteğe bağlı | PDF tablo/render, OCR, eski Office dosyaları, Parquet, medya |

Skill, Claude'a kullanıcıya sormadan hiçbir şey kurmamasını söyler; eksik bir araç olduğunda kurulum komutunu yalnızca önerir.

<a id="kullanim"></a>

## Elle kullanım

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

## Lisans

[MIT](LICENSE) © Eren Gün

---

<div align="center">

### ☕ Destek ol

Readeff işine yaradıysa bir kahve ısmarlayabilirsin!

[![Support me on Patreon](https://img.shields.io/badge/Patreon-Support%20me-F96854?style=for-the-badge&logo=patreon&logoColor=white)](https://www.patreon.com/c/erengun/membership)

</div>
