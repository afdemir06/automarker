# Pastal · proje bağlamı

Bu belge mevcut prototipe hızlı giriş sağlar. Ayrıntılar için [mimari](docs/architecture.md), [dosya biçimleri](docs/file_formats.md), [geliştirme durumu](docs/development_status.md) ve [teknik kararlar](docs/technical_decisions.md) belgelerine bakın.

## Amaç ve kapsam

Pastal Varyant C v0.16, yerel Assyst örneklerinden kalıp konturları alıp kumaş üzerinde elle veya süreli aramayla yerleştirmeyi sağlayan Windows/Tkinter prototipidir. Sonuç arayüzde görülebilir ve görsel kontrol için SVG olarak kaydedilebilir. Assyst'e üretim dosyası geri aktarımı yoktur. Üretim uygunluğu doğrulanmış sayılmaz.

## Çalıştırma ve teknoloji

- `run_windows.bat`, proje kökünde `assyst_marker_prototype.py` dosyasını Python 3 ile çalıştırır. Giriş dosyası uyumluluk amacıyla `pastal.cli.main()` çağırır.
- `pastal/` Python paketidir. Standart kütüphane, Tkinter/ttk, `unittest`, `zipfile` ve `xml.etree.ElementTree` kullanılır. `requirements.txt` üçüncü taraf paket tanımlamaz. [README](README.md) Python 3.10+ ve Tkinter gereksinimini belirtir.
- `--check` örnek DXF/RUL/PLT öz denetimini, `--dpe-style DOSYA` DPE stil ve adet özetini çalıştırır. Varsayılan yol GUI'dir.
- Kurulum paketi, sunucu, HTTP API, veritabanı ve hesap sistemi bulunmaz. Çalışma durumu bellekte tutulur; girdi dosyaları okunur, SVG kullanıcı seçtiği yola yazılır. Ortam değişkeni konfigürasyonu yoktur.

## Ana bileşenler

| Bileşen | Görev |
| --- | --- |
| `pastal/sources/` | Tekil DXF/RUL ayrıştırıcıları ile bunları birlikte doğrulayan `dxf_rul.py` yükleyicisini barındırır; DPE'den parça verisi çıkarır, PLT'yi yalnız özetler. |
| `pastal/models.py` | `Piece` (kaynak kalıp ve adet), `Placement` (tek kopyanın konum/açısı) ve `Layout` (yerleşim sonucu) modellerini sağlar. |
| `pastal/geometry/` | Kontur geçerliliği, kat açma, dönüşüm, ayna, çakışma ve boşluk kontrolünü yapar. |
| `pastal/placement/` | Girdiyi doğrular, ilk düzeni kurar, gruplu ve bağımsız aramayı yürütür. |
| `pastal/workspace/` | Kart envanteri, elle taşıma, bağlantı ve geri dönen gruplarla çalışır. |
| `pastal/svg/` | Uyumlu örnek SVG'yi yerleşim referansı olarak okur; görsel sonuç üretir. |
| `pastal/ui/` | Tkinter etkileşimleri, kullanıcı durumu, arama ilerlemesi ve çizimi yönetir. |

## Temel veri akışları

1. DXF/RUL yolunda `sources.dxf_rul.load_dxf_rul`, `parse_dxf` ile katman 1 dış kontur adaylarını `Piece` nesnelerine dönüştürür; `unfold_piece` desteklenen katlı parçayı açar; `parse_rul` numune bedeni ve kuralları okur. Yükleyici beden ve kural kimliklerini karşılaştırır. `workspace.inventory` aynı DXF yeniden açıldığında kullanıcı seçimlerini korur. RUL deltaları farklı beden geometrisi üretmek için kullanılmaz.
2. DPE yolunda ZIP içindeki stil kayıtları, `layY` veri ve SVG önizlemesi eşleştirilir. `sources.dpe.load_dpe_source`, stil eşleştirmesi başarısız fakat tek önizleme okunabilir olduğunda konturları tek tek seçme yolunu açar. Kullanıcı stil, beden asortisi ve adetleri onayladığında `Piece` listesi hazırlanır.
3. Seçilen `Piece` adetleri `Placement` kopyalarına dönüşür. `create_layout` ilk adayları üretir; süreli arama izinli açılarla daha kısa düzen arar. `can_place` sınır, çakışma ve boşluk koşullarını doğrular. Gruplar aramada geçici temsille taşınır, yayımdan önce gerçek kopyalara açılır.
4. `MarkerApp` yerleşimi bellekte saklar ve çizdirir. `save_svg` geçerli çalışma alanını görsel SVG'ye dönüştürür. PLT geometri kaynağı değil, inceleme girdisidir.

## Mevcut durumun sınırı

Otomatik testler ve GUI kontrolü çalışmaktadır; güncel sonuçlar [geliştirme durumu](docs/development_status.md) içinde. `[VERIFICATION REQUIRED]` DXF katman 1'in Assyst kesim hattı olduğu ve RUL kuralının her kontur köşesine güvenilir eşlemesi. `[NOT YET IMPLEMENTED]` beden serilemesi, DXF yay/bulge işleme ve Assyst'e geri aktarım. Planlanmış iş olarak kabul edilmiş bir yol haritası bulunmuyor.
