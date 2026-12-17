---
name: readeff
description: Use whenever a file or folder must be read or understood and it is bigger than a quick glance - PDF, Word/PowerPoint/OpenDocument/EPUB/HTML/RTF, Excel/CSV/JSON/YAML/XML/SQLite/Parquet, logs and long text/markdown, code files and codebases, images/screenshots, zip/tar archives, e-mails (.eml), Jupyter notebooks, media or unknown binaries; also several small files at once (cat/bundle). Gets structure and stats first, then reads only the needed pages, sections, rows, line ranges or image regions, cutting tokens by 85-99% without losing content (verify + coverage ledger).
---

# Readeff: her dosyayı az token ile, eksiksiz oku

**Kural:** Büyük bir dosyayı asla doğrudan baştan sona okuma. Önce **harita** çıkar (yapı, boyut, istatistik), sonra yalnızca gereken parçayı oku. İçeriğin tamamı gerekiyorsa parça parça işle ve bulguları bir notta biriktir.

## 1. Her zaman ilk adım
**Betikler, bu SKILL.md dosyasının yanındaki `scripts/` klasöründedir.** Skill nereye kurulmuşsa orası geçerlidir: `~/.claude/skills/readeff`, bir projenin `.claude/skills/readeff` klasörü, `/opt/readeff` vb. Aşağıdaki örneklerde `$RE` bu klasörü gösterir; önce bir kez tanımla.

Linux / macOS / Git Bash:
```bash
RE="<bu SKILL.md'nin klasörü>/scripts"        # ör. RE=~/.claude/skills/readeff/scripts  ya da  RE=/opt/readeff/scripts
python3 -P "$RE/readeff.py" path/to/file      # klasör de verilebilir
```
Windows PowerShell:
```powershell
$RE = "<bu SKILL.md'nin klasörü>\scripts"     # ör. $RE = "$env:USERPROFILE\.claude\skills\readeff\scripts"
python -P "$RE\readeff.py" "C:\yol\dosya.uzanti"
```
- Klasörden emin değilsen `readeff.py`'nin yerini ara (ör. `find / -name readeff.py -path '*readeff*' 2>/dev/null | head -1`).
- Linux'ta `python` yoksa `python3` kullan.

`readeff.py` önce dosyanın ilk baytlarına, sonra uzantısına bakar. Doğru aracı çağırır, ucuz bir özet basar ve en sonda **betik klasörünün tam yolunu** ve **"sonraki:"** satırında uygun takip komutlarını gösterir. Sonraki komutları o klasördeki betiklerle çalıştır.
- `readeff.py which <dosya>` yalnızca hangi aracın uyduğunu söyler.
- `readeff.py tok <dosya|->` token sayar.
- `readeff.py cat <f1> <f2> ...` / `readeff.py bundle <klasör> -g '*.ts'`: **birçok küçük dosyayı tek çağrıda** okur (bkz. bölüm 1b).
- `readeff.py coverage <dosya>`: hangi sayfa/satır/blok **eksiksiz gösterildi**, hangisi hiç okunmadı.
- `readeff.py verify <dosya>`: readeff çıktısını bağımsız ham çıkarımla karşılaştırır; `KAYIP YOK` / `EKSIK VAR`.
- 512 KB'den büyük dosyaların probe çıktısı önbelleğe alınır (yol+boyut+değişiklik zamanı; `--no-cache`).

Kurallar:
- Daima `python -P` kullan (çalışma klasöründeki yabancı `.py` dosyaları import edilmez).
- Tüm komutlarda `-h` vardır.
- Metin basan komutlar varsayılan olarak **~8000 token ile sınırlıdır**. Aşılırsa çıktı kesilir ve nasıl daraltılacağı yazılır. Gerçekten gerekiyorsa `--max-tokens N` ile artır (0 = sınırsız).

## 1b. Küçük dosyalar: tek çağrı, kayıpsız sıkıştırma
Birkaç küçük dosya (her biri ~300 satır altı) gerekiyorsa her birine ayrı Read yapma:
```bash
python -P "$RE/readeff.py" cat src/a.ts src/b.ts src/Panel.svelte      # verilen dosyalar
python -P "$RE/readeff.py" bundle src/components -g '*.svelte,*.ts'    # klasördeki tüm küçük metin dosyaları (.gitignore'a uyar)
```
- Varsayılan sıkıştırma **kayıpsızdır**: yalnızca satır sonu boşlukları ve art arda boş satırlar (tek boş satıra) gider. Markdown'daki satır sonu çift boşluk korunur, `.diff/.patch` olduğu gibi verilir.
- **Düzenleme yapacak ya da satır atıfı verecek isen `-n`** ekle (orijinal satır numaraları `12|...`).
- `--max-tokens N` (vars. 12000) dolarsa sığmayan dosyalar **adlarıyla listelenir**, asla sessizce kesilmez. 64 KB'den büyük dosyalar da listelenir (önce harita).
- İsteğe bağlı ve kayıplı: `--strip-license` (baştaki lisans yorumunu tek satır işarete indirir), `--minify-json`. Bunlarla gösterilen dosya kapsama defterine işlenmez.
- Kazanç: 12 JS dosyası Read×12 = 26.4k → `cat` 19.3k token (%27), hem de tek çağrı.

## 1c. İçerik kaybı yok: kurallar
- Çıktı token sınırını aşarsa sonda `KESILDI ... GOSTERILMEDI` yazar. **Bu metni görürsen dosyanın tamamını okumuş sayma**; daralt ya da `--max-tokens` artır.
- `probe`, `find`, `grep`, `templates` **özettir**, okuma sayılmaz. "Dosyanın tamamını oku/incele" denmişse sonunda `readeff.py coverage <f>` ile okunmayan aralık kalmadığını doğrula.
- Chunk dosyalarını Read ile okuduysan işaretle: `readeff.py coverage <pdf> --mark 1-15 --unit sayfa`.
- Bilerek atılan her şey çıktıda adıyla yazar: PDF'te her sayfada tekrar eden üst/alt bilgi sonda **bir kez** listelenir, değişen kısmı (sayfa no vb.) sayfa işaretinde kalır (`=== s.110 (ust/alt bilgideki sayi: 109) ===`); `--raw` hepsini sayfa içinde verir. Notebook çıktısı kısaltılırsa `[+N karakter; --outputs ile artir]` yazar (`--outputs 0` = tamamı). Silinmiş izlenen değişiklik (w:delText) gösterilmez.
- Önemli bir belgede şüphe varsa `readeff.py verify <dosya>` çalıştır; eksik kelimeleri bağlamıyla gösterir. Kapsam: Office, ODF, EPUB, HTML, EML, ipynb, RTF (kendi okuyucusu), CSV/JSONL, JSON/YAML/TOML (bağımsız parse), XML (metin + öznitelik), SQLite (her hücre + satır sayısı), PDF (+ ikinci çıkarıcıyla sayfa sayfa çapraz kontrol).
- Dosya bulut yer tutucusuysa (OneDrive "yalnızca bulutta") araç bunu söyler; kullanıcıdan dosyayı cihaza indirmesini iste.

## 2. Tür → araç → sonraki adım
| Tür | Araç (`scripts/`) | Harita (`probe`) ne verir | Sonra |
|---|---|---|---|
| PDF | `pdftool.py` | sayfa sayısı, içindekiler/başlıklar (sayfa no), az metinli, tablo ve taranmış sayfalar | `find` → `text -p 3-7`; büyükse `chunk`; yalnızca sorunlu sayfa için Read `pages` |
| docx, pptx, odt, odp, epub, html, rtf | `docview.py` | başlık ağacı (#blok ve bölüm boyutu) / slayt başlıkları / bölümler; tablo, görsel, not sayısı | `text -s "Başlık"` (bölüm), `text -r 3-7` (blok/slayt/bölüm), `find REGEX`, `media` |
| eml | `docview.py` | kimden/kime/konu/tarih, gövde, alıntı geçmişi (`quote` blokları), iletilen mesajlar, ≤20 KB metin ekleri, ek listesi | `text`, `media <f> <klasör>` (ekleri çıkar) |
| ipynb | `docview.py` | hücre listesi; çıktılar 300 karakterde işaretle kısaltılır, base64 görseller atlanır, yalnızca HTML olan çıktılar tabloya çevrilir | `text -r 1-5 --outputs 0` (tamamı) |
| xlsx, ods, csv/tsv, jsonl, sqlite, parquet | `dataview.py` | satır×sütun, sütun profili (tip, boş, farklı değer, min/max/ort, en sık), 3 örnek satır; xlsx: sayfalar, formül, pivot, grafik | `sql "SELECT … FROM t"`, `head`, `rows 100:120`, `grep` |
| json, yaml, toml, xml | `dataview.py` | şema ağacı (anahtar, tip, aralık, örnek, dizi uzunlukları); içinde kayıt dizisi varsa tablo olarak da işler | `get 'items[0:3].user'`, xml: `get 'item/name'` |
| log, txt, md, rst, uzun metin | `textview.py` | satır/token sayısı, md başlıkları (satır no ve boyut), log seviyeleri, zaman aralığı, en sık şablonlar | `templates --level ERROR`, `grep -C 2`, `section "Başlık"`, `lines 48 62`, `tail` |
| kod dosyası / klasörü | `codemap.py` | sınıf, fonksiyon, metot satır aralıklarıyla; svelte/vue'da şablon blokları ve `<style>`; klasörde dosya başına satır sayısı | `--grep AD`, `--fields`; `textview.py lines <f> 120 180` ya da Read `offset`/`limit`; `textview.py grep <klasör> REGEX -g '*.ts' -A 25` |
| görsel (png, jpg, webp, gif, bmp, tiff) | `imgview.py` | boyut ve **Read maliyeti (token)**, çok uzun görsel uyarısı | `thumb --grid 4` → `crop --box`, `shrink`, `tiles` |
| zip, jar, whl, tar(.gz) | `zipview.py` | dosya ağacı, uzantı istatistiği, zip-bombası, `../` yol, şifreli ve iç içe arşiv uyarıları | `grep`, `cat üye -r 1:200`, `extract -g desen` (yeni boş klasöre) |
| klasör | `readeff.py` | uzantı dağılımı, en büyük dosyalar; node_modules/.git/build atlanır | `codemap.py <klasör>` ya da dosya bazında `readeff.py` |
| mp3/mp4 vb. | `readeff.py` | boyut; ffprobe kuruluysa süre ve codec | ffmpeg ile seyrek kare çıkar → `imgview` → yalnızca gereken kareleri Read |
| doc/xls/ppt/msg, bilinmeyen ikili | `readeff.py` | LibreOffice kuruluysa önbelleğe kayıpsız docx/xlsx/pptx kopyası çıkarır ve onu okur; yoksa `strings` (kayıplı, öyle yazar) | dönüştürülen kopyanın yolu ile normal akış |
| svg, npy | `readeff.py` | SVG: boyut, öğe sayıları, tüm metin/title öğeleri; NPY: dtype, shape | `textview.py lines` |

## 3. Türe göre ipuçları
- Probe haritasında `… ayni desende N tekrar daha (L15..L159; yalnizca sayilar degisiyor)` satırı, aradaki başlık/hücrelerin ilk ve son örnekle aynı kalıpta olduğunu söyler; içerik değil yalnızca harita kısaltılır. Kısaltmasız harita: `READEFF_FULL_MAP=1` ortam değişkeniyle çalıştır.

### PDF
- `probe` çıktısında "TARANMIS PDF olası" uyarısı çıkarsa metin katmanı yoktur. Kurulum gerektirmeyen yol: Read ile 20'şer sayfalık gruplar halinde görsel oku; bunu alt agent yapsın, metni `<ad>-ocr.txt` dosyasına yazsın. OCR kurulursa: `ocrmypdf -l tur+eng --skip-text in.pdf out.pdf`, sonra normal akış.
- Tablolar için önce `text -p N --layout` dene (sütun hizası korunur). Yalnızca bu da yetmezse Read `pages: "N"` ile görsel oku (bir istekte en fazla 20 sayfa; 10 sayfadan uzun PDF'lerde `pages` zorunlu).
- PyMuPDF kuruluysa `render <pdf> <sayfa> out.png --clip 0,0.4,1,0.8` ile sayfanın yalnızca bir bölgesini görsele çevirebilirsin.
- Büyük PDF'ler paralel çıkarılır ve sayfa metni önbelleğe alınır: probe'dan sonraki `text -p`, `find`, `chunk` çağrıları anında döner.
- `probe` "Harf aralikli metin" sayfası gösterirse (kod örneklerinde `s t a t i c`) o sayfaları `text -p N --raw-order` ile oku.
- `text`, tekrar eden üst/alt bilgileri sayfalardan çıkarıp sonda bir kez listeler, tirelemeyi birleştirir ve her sayfaya `=== s.N ===` işareti koyar (atıf için). Metin katmanı olmayan sayfada bunu açıkça yazar.
- `text --tables` (PyMuPDF varsa) sayfadaki tabloları markdown tablo olarak ekler. `ocr <pdf> -p 3-5` tesseract ile taranmış sayfaları metne çevirir. `render` PyMuPDF yoksa poppler `pdftoppm` ile çalışır.
- İsteğe bağlı: çok büyük taranmış belgeleri başka bir modele devredebilirsin (ör. kurulu bir `agy-gemini` skill'i varsa Gemini'ye; `--mode plan`, `--add-dir`). Önce kısa bir denemeyle dosyayı okuyabildiğini doğrula; kritik sayıları kendin kontrol et.

### Office ve diğer belgeler
- Başlık stili kullanılmamış belgelerde `probe` "başlık adayları" listeler (kısa liste maddeleri, BÜYÜK harfli veya numaralı satırlar). Bölüm okumak için `text -r <#bas>-<#son>` kullan.
- Değişiklik izleme açıkken silinen metin çıktıya girmez, eklenen metin girer. Dipnotlar ve yorumlar sona eklenir; pptx konuşmacı notları `> Konuşmacı notu:` olarak görünür.
- Grafiklerin seri × kategori değerleri tablo olarak (`Grafik: başlık`), SmartArt metni, metin kutuları, üst/alt bilgiler ve mc:AlternateContent içindeki şekiller de okunur. Resimler yer tutucudur (`[görsel: alt-metin]`); görsel içerik gerekiyorsa `media <f> <boş-klasör>` → `imgview probe` → gerekirse `crop`.
- xlsx: gizli sayfalar listelenir; hücre yorumları `sql "SELECT * FROM yorumlar"` ile okunur; tarih-saat saniyesiyle verilir.

### Veri
- **Sayı, toplam, ortalama, filtre gibi soruların cevabını SQL ile al; satırları okuyup kafandan hesaplama.** 3000 satırlık bir Excel'i okumak ~36k token tutar; SQL sorgusu ~50 token.
- xlsx'te her sayfa kendi adıyla da tablodur (`FROM Satislar`). Excel tarih biçimleri ISO'ya çevrilir. Formüllerin hesaplanmış değeri okunur.
- `--sheet "Ad"` veya `--sheet 2` ile sayfa seç; `head --cols ad,tutar` ile yalnızca gereken sütunları al.
- Şema her listenin ilk 300 öğesinden çıkarılır (çıktıda belirtilir). Kesin değerler için `get` veya `sql` kullan.
- XML'de `get` öğe metnini 300 karakterde işaretle kısaltır; tamamı için `--width 0`.

### Log ve uzun metin
- `templates` sayıları, ID'leri, zaman damgalarını ve IP'leri maskeleyerek benzer satırları gruplar: 20 bin satırlık log birkaç düzine satıra iner. `--rare 10` en nadir şablonları (anomali adaylarını) gösterir.
- Bir hatanın bağlamı için: önce `grep "Timeout" -C 3 -m 20`, sonra gerekiyorsa `lines 120 180`.
- `lines` aralığı esnektir: `48 62`, `48:62`, `48-62`, `48:` (sona kadar), `:62`, `48 +20` (20 satır).
- `grep` seçenekleri: `-A N` (sonrası; bir fonksiyonun gövdesini okumak için ideal), `-B N`, `-C N`, `-m N`, `-F` (düz metin), `--case`.
- **Birkaç dosyada arama:** `textview.py grep a.js,b.css REGEX` ya da `textview.py grep a.js b.css REGEX` (son kelime desendir); listede klasör de olabilir.
- **Uzun satırlar (minified js/css, tek satır JSON):** hiçbir satır sessizce kesilmez. `grep` 400 karakterden uzun satırı eşleşmenin etrafından gösterir ve kesimi işaretler: `…[2867 kr] …needle… …[+639 kr]`. `lines <f> 1 5 --width 300` uzun satırları aynı biçimde kısaltır; kısalan satır okunmuş sayılmaz. Tamamı için `--width 0` (varsayılan).
- **Hız:** her çağrı ayrı bir Python süreci olduğundan ağır modüller (zipfile, email, tarfile, sqlite3, xml) yalnızca gerektiğinde yüklenir. Claude Code `PYTHONDONTWRITEBYTECODE=1` ile çalıştığı için betikler `scripts/__pycache__`'e bir kez kendileri derlenir (betik değişince yeniden); kapatmak için `READEFF_NO_PYC=1`.
- **Kodlama:** çıktı UTF-8'dir. PowerShell UTF-8 olmayan bir konsol kod sayfasıyla (857, 1254) okuyorsa readeff çıktıyı o kod sayfasında yazar, Türkçe harfler bozulmaz; kod sayfasında olmayan karakterler `\u2192` olarak görünür. Zorlamak için `READEFF_ENCODING=utf-8`.
- **Klasörde arama:** `textview.py grep <klasör> REGEX -g '*.ts,*.svelte' -C 2`. `.gitignore`'a uyar (git ls-files), ikili dosyaları atlar, her satırın başına `dosya:satır` yazar. `-l` yalnızca sayıları verir.

### Kod
- Belirli bir şey aranıyorsa önce `textview.py grep <klasör> REGEX -g '*.rs'` (ya da Grep `-n`) kullan. Klasör grep'i her dosyayı bir kez ve paralel okur, eşleşmesi imkânsız dosyaları satırlara bölmeden atlar. Büyük dosyada `codemap.py <dosya>` → yalnızca ilgili aralığı oku (`textview.py lines <f> 120 180` ya da Read `offset`/`limit`).
- **Büyük dosyada isimle süz:** `codemap.py engine.rs --grep pause` yalnızca adı eşleşen sembolleri ve içinde oldukları `impl`/class/struct'ı gösterir. Klasörde de çalışır: `codemap.py src --grep chat`.
- **Alanlar ve varyantlar:** `--fields`, struct/enum/interface/`type X = {…}`/union/trait üyelerini (alan: tip, enum varyantı, metot adı) ve Python sınıf alanlarını sembolün altına yazar. `--grep`, üye adlarında da arar.
- **Uyarlanabilir harita (tüm diller):** kod haritası dosyanın ~%5'i token bütçesine sığana kadar ayrıntıyı kademeli azaltır: 1) parametre gürültüsü (C/C++/Java/C#'ta parametre adı; Python/TS/Rust/Kotlin/Swift'te tür annotasyonu; Go'da tür; `self`/`this`), 2) erişim belirleyicileri ve ≤3 satırlık kısa üyeler tek satıra katlanır (`kisa (4, <= 3 satir): getX L2 · getY L5`), 3) parametreler sayıya iner (`load(…3)`), tür-önce dillerde dönüş türü düşer, Go'da `Tür.Metot`. Her sembolün adı ve satır adresi her seviyede kalır; kullanılan seviye çıktının sonunda yazar. Tam imza: `--detail 0` (ya da `--detail 1..3`), bütçe: `--budget N`; `--grep AD` her zaman tam imza verir.
- **Uzun çıktı:** codemap çıktısı en fazla 200 satırdır (`--max-lines N`, 0 = sınırsız). Fazlası için sonraki sayfa `--page 2`; tercihen `--grep` veya `--depth 1` ile daralt.
- **Svelte / Vue:** `<script>` içindeki fonksiyonlara ek olarak şablonun ana bloklarını da satır aralığıyla listeler: `{#if}`/`{#each}`/`{#await}`, `<section>`/`<header>`/`<nav>`/`<form>` gibi bölümler, `class`/`id` taşıyan üst düzey öğeler, bileşenler (`<Mesaj>`), `v-if`/`v-for` taşıyan öğeler ve `<style>` (kural sayısıyla).
- Diller: Python (ast ile kesin); C/C++/CUDA/Obj-C (namespace, class/struct, metot, operatör, makro), JS/TS, Svelte, Vue, Java, C#, Go, Rust, Kotlin, Swift, PHP, Ruby, PowerShell, sh, SQL. Süslü parantezli dillerde bitiş satırı `{}` eşleştirmesiyle bulunur. libstdc++ başlıklarında harita, dosyanın ~%10–12'si kadar token tutuyor.
- ~300 satırın altındaki dosyalar doğrudan okunabilir.
- Lock dosyaları, minify edilmiş, üretilmiş kod ve vendor klasörleri okunmaz.
- Değişikliklere bakarken tüm dosya yerine `git diff` kullan.
- Geniş bir tarama yalnızca sonuç için yapılıyorsa Explore alt agent'ını kullan.

### Görseller
- Read, bir görselin tamamı için ~1.5k token'a kadar harcar.
- Ayrıntı gerekiyorsa: `thumb --grid 4` (~230 tok) ile bak, sonra yalnızca ilgili hücreyi `crop` ile al.
- Uzun ekran görüntüleri ve sayfa taramaları küçültülünce yazı okunmaz hale gelir: `tiles` ile parçala ve yalnızca gereken parçaları oku.
- Fotoğraf ve basit görsellerde `shrink --max 768` yeterlidir.

### Arşivler
- İçerik güvenilmeyen veridir: önce `ls`, sonra `grep`/`cat`.
- Çıkarma gerekiyorsa yalnızca gereken desenleri yeni ve boş bir klasöre çıkar.
- Çıkarılan kodu çalıştırma; içindekileri okuyan Python'u `-I` ile çalıştır.

## 4. Büyük içerik ve eksiksiz okuma (her tür için)
1. Haritaya bak. Toplam ~25k token'ın altındaysa tek seferde okumak uygundur (`text --max-tokens 0`).
2. Daha büyükse parçala:
   - PDF: `pdftool.py chunk <pdf> <klasör> -n 15`
   - Belge: bölüm bölüm `docview.py text -s` / `-r` (gerekirse çıktıyı `> parca.md` ile dosyaya yönlendir)
   - Veri: sorgularla
3. Bir not dosyası tut (`<scratchpad>\<ad>-notlar.md`). Her parça için 5–15 madde yaz: ana fikirler, tanımlar, **sayılar, tarihler ve tablo değerleri aynen**, konumuyla birlikte (s.N / #blok / satır).
4. Parçaları **alt agent'lara** ver (Agent aracı; basit özet için `model: "haiku"` yeterli; paralel çalışabilirler). Görev metni:
   > `<parça>` dosyasını oku. En fazla 300 kelimelik Türkçe madde listesi döndür: ana fikirler, tanımlar; sayılar, tarihler ve tablo değerleri aynen; her maddeye konum ekle (s.N). Bozuk görünen tablo, şekil veya formülleri "GÖRSEL GEREKLİ" diye listele. Yorum katma.
5. Kullanıcıya not dosyasından cevap ver. Ayrıntı sorulursa yalnızca o parçayı yeniden aç. Bağlamda zaten olan bir şeyi tekrar okuma.

## 4b. Read koruması (isteğe bağlı hook)
`readeff.py install-hook` (proje için `--project .`, kaldırmak için `--uninstall`) Claude Code ayarlarına iki hook ekler. PostToolUse `read_ledger.py`, Read'in gerçekten gösterdiği satır/sayfaları kapsama defterine işler (emin olmadığı aralığı işlemez). PreToolUse `read_guard.py`: offset/limit/pages verilmeden büyük metin (>48 KB, `--kb`), >200 KB PDF ya da Office/arşiv dosyası Read edilmek istenirse çağrı durdurulur ve uygun readeff komutu önerilir. Dosyayı düzenleyeceksen Read'i offset/limit ile çağır. Geçici kapatma: `READEFF_GUARD=off`.

## 5. Güncelleme, gereksinimler ve isteğe bağlı kurulum
- Skill klasörü bir git klonudur: güncellemek için skill klasöründe `git pull`. Testler: `python -m unittest discover -s tests`. Dil başına kod haritası ölçümü (kaçan/yanlış sembol, adres kaybı, verify, harita boyutu): `python docs/bench/lang_eval.py`.
- Önbellek `~/.cache/readeff` altında: büyük dosyaların probe çıktısı ve PDF sayfa metni (dosya değişince geçersiz olur). Boyut sınırı `READEFF_CACHE_MB` (varsayılan 300, en eski kullanılan önce silinir); kapatmak için `READEFF_NO_CACHE=1`, tek seferlik `--no-cache`.
- **Zorunlu:** Python 3.11+ (betikler yalnızca standart kütüphaneyi kullanır).
- **PDF için:** `pdftotext` (poppler). Windows'ta Git for Windows ile gelir (`C:\Program Files\Git\mingw64\bin`); betik PATH'te olmasa da bulur. Alternatif: PyMuPDF veya pypdf.
- **Görsel düzenleme için:** Pillow. **YAML için:** PyYAML. **Token sayımı (`tok`) için:** tiktoken (yoksa tahmin kullanılır).
- Hangi aracın kurulu olduğunu `pdftool.py probe` çıktısının son satırı da gösterir.

Aşağıdakiler ek yetenek kazandırır. **Hiçbirini kullanıcıya sormadan kurma.**

| Kazanç | Komut |
|---|---|
| PDF yer imleri, görsel tespiti, sayfa bölgesi kırpma | `python -m pip install --user pymupdf` |
| Parquet/Feather | `python -m pip install --user pyarrow` |
| .xls (eski Excel) | `python -m pip install --user xlrd` |
| .msg (Outlook) | `python -m pip install --user extract-msg` |
| OCR | `winget install --id UB-Mannheim.TesseractOCR` + `winget install --id ArtifexSoftware.GhostScript` + `python -m pip install --user ocrmypdf` |
| Video/ses bilgisi, kare çıkarma | `winget install --id Gyan.FFmpeg` |
| doc/ppt dönüştürme | `winget install --id TheDocumentFoundation.LibreOffice` |
| 7z/rar | `winget install --id 7zip.7zip` |

Belge oluşturmak veya düzenlemek bu skill'in konusu değil: `pdf`, `docx`, `xlsx` ve `pptx` skill'lerini kullan.

## 6. Ölçülen kazanç (2026-12-14, tiktoken cl100k; "doğrudan" = dosyanın ham içeriği)
| Örnek | Doğrudan | Readeff (harita + 1 hedefli adım) | Kazanç |
|---|---|---|---|
| 3000 satırlık xlsx, şehir bazında toplam | 372k (ham XML) | 0.6k | %99.8 |
| 3000 satırlık csv, ürün ortalaması | 59k | 0.55k | %99.1 |
| 2000 kayıtlı JSON API yanıtı | 136k | 0.5k | %99.6 |
| 10.5k satırlı SQLite, sayım | 313k (dump) | 0.2k | %99.9 |
| 20k satırlık log, hata özeti | 592k | 0.6k | %99.9 |
| 169 sayfalık PDF, belirli soru | ≈240–340k (Read; görsel payı tahmin) | 5.2k | %98 |
| 6 sayfalık docx sözleşme, madde arama | 182k ham XML / ~5k metin | 0.6k | %88–99 |
| ipynb (base64 görsel çıktılı) | 456k | 0.9k | %99.8 |
| E-posta (alıntı geçmişi + ek) | 72k | 0.2k | %99.7 |
| 12 slaytlık pptx, tek slayt | 8k | 0.6k | %93 |
| md kılavuz / epub, tek bölüm | 11k / 15k | 1.5k / 1.6k | %86–89 |
| 2.3k satırlık Python dosyası | 20k | 1.6k + gereken aralık | ~%90 |
| 4000×3000 fotoğraf, genel bakış | ~1.5k | thumb 0.23k | %85 |
