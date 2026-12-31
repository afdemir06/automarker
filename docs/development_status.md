# Geliştirme durumu

Bu kayıt, 29 Kasım 2026 tarihinde diskteki çalışma ağacına göre güncellenmiştir. Durum değiştikçe aynı görevde bu dosya güncellenmelidir; öneriler gerçekleşmiş özellik sayılmaz.

## Uygulanmış işlevler

- DXF bloklarından katman 1 dış kontur adayı, metin bilgisi, çizgiler ve bazı iç işaretlerin okunması; RUL biçimi ve numune beden eşleşmesi kontrolü; desteklenen katlı parçanın açılması.
- DXF/RUL çiftinin `sources.dxf_rul` içinde birlikte doğrulanması; kaynak yüklemesi başarısızsa önceki arayüz durumunun korunması; aynı DXF yeniden açıldığında seçimlerin `workspace.inventory` üzerinden geri yüklenmesi.
- DPE ZIP içindeki desteklenen stil ve `layY` önizleme düzeninin okunması, stil eşleştirmesi ve beden asortisiyle parça üretimi; stil eşleşmezse tek önizleme konturlarının ayrı seçimi.
- Kalıp kartında kopya başına sütun, kaynak tabanlı beden filtresi, yerleşen/toplam sayısı, S/X/Y adedi ve izinli dönüş açıları. Karttan tek tıkla elle ekleme, taşıma, döndürme, geri gönderme, bağlı gruplar ve kilitler.
- Başlangıç yerleşimi, süreli bağımsız ve gruplu arama, geçerli iyileşen adayların ilerleme penceresinde gösterilmesi.
- Uyumlu örnek SVG'nin referans olarak okunması; yerleşimin görsel SVG olarak kaydedilmesi; PLT dosyasının komut ve koordinat özetinin gösterilmesi.
- Komut satırında `--check` ve `--dpe-style`; `py -3` kullanılabilir değilse `python` komutuna geçen Windows başlatma betiği ve VS Code çalıştırma ayarı.
- Python fonksiyonlarının parametre ve dönüş türleri kodda belirtilmiştir. Ana ekran Türkçedir. Bazı diyalog alanları, hata iletileri ve kod içi değerler İngilizce kalır. Kaynak dosyalardaki örnek adlar ve eşleştirme değerleri korunmuştur. Önceki SVG çıktılarındaki dönmeme değeri referans okuyucuda kabul edilir.

## 13 Aralık 2026 · Tkinter ana ekranı

- Ana pencere Windows'ta ekranı kaplayarak açılır. Pencere önceki boyuta geri alındığında başlangıç ölçüsü 1380 × 900'dür.
- `new_ui_plan.html` görsel referansıyla Türkçe menüler, üst ikon şeridi, kaynak bedenlerinden üretilen filtreler, solda tuval araçları, cm cetvelleri ve alt metrik çubuğu kuruldu. Tkinter bileşenleri HTML dosyasını çalışma zamanında okumaz. Dosya, kontur ve yerleştirme modülleri bu geçişte değiştirilmedi.
- Kumaş alanları ve arama seçenekleri Pastal Kurulumu penceresinde. Kartı sağ tıklayıp aşağı oku kullanmak seçilen kopyayı ekler. Masadaki çift tıklama kopyayı geri gönderir. Kilitsiz toplu kaldırma, kilitli üyeli bağlı grupları korur. Sabit açı araçları mevcut kalıp ve grup izinlerini uygular.
- Taslak Yerleşim mevcut başlangıç düzeni yolunu süreli iyileştirme bütçesi olmadan çalıştırır. Tam Yerleşim ve Mevcut Yerleşimi İyileştir mevcut aramayı kullanır. Alt çubuk geçen arama süresine göre ilerler. Arama penceresinde süreler ve durdurup en iyi sonucu gösterme komutu bulunur.
- `[NOT YET IMPLEMENTED]` `.pt` proje kaydı, şablondaki diğer CAD/plotter aktarımları, PDF ve yazdırma, geri al/ileri al, masada envanteri değiştirerek aynalama, hizalama ve yeni büyük/küçük toplu yerleştirme komutları. Bu komutlar ilgili menülerde veya araç şeridinde pasiftir.
- Bu geçişte 52 birim testi ve Tk 9.0.4 GUI kontrolü geçti. GUI kontrolü beden filtresi, karttan ekleme, açı izinleri, sürükleme, kilitli grup iadesi, taslak ve süreli yerleşim, kumaş sınırı doğrulaması ve SVG kaydını kapsadı. Python ve `run_windows.bat` üzerinden örnek öz denetim 17 kopyalı, çakışmasız düzen üretti. `[VERIFICATION REQUIRED]` HTML taslağına karşı görsel kabul.

## 31 Aralık 2026 · Beklenmeyen hatalar ve log

- Tkinter olaylarından ve arama iş parçacığından gelen beklenmeyen hatalar loglanır ve kullanıcıya bildirilir. Önizleme çizim hatası aramayı durdurmaz; diğer ilerleme hataları arama penceresini kilitli bırakmadan kapatır. Davranış [mimari belgede](architecture.md#beklenmeyen-hatalar-ve-log), dosya kodlaması hataları [dosya biçimlerinde](file_formats.md) anlatılır.
- DXF/RUL yüklemesindeki beklenmeyen hatalar da loglanır; PLT incelemesinde yalnız dosya erişim hataları yerinde gösterilir.
- 65 birim testi, Tk 9.0.4 GUI kontrolü ve `--check` geçti. Bozuk SVG/DPE ile enjekte edilen arama hataları gerçek pencerede ileti kutuları kaydedilerek denendi; kutuların görünümü elle doğrulanmadı.

## 27 Aralık 2026 · Bozuk DXF sayıları

- DXF okuyucudaki sayısal alan hataları `KeyError`, `ValueError` veya `OverflowError` yerine blok ve alan bilgisi taşıyan `ParseError` olarak iletilir. Ayrıntı ve sınırlar [dosya biçimleri](file_formats.md#dxf-ve-rul) içinde.
- İki yeni test bozuk ve taşan değerleri dener. 57 birim testi ve `--check` geçti; GUI kontrolü bu değişiklikte çalıştırılmadı, hata penceresi elle doğrulanmadı.

## 27 Aralık 2026 · Bozuk LZMA kaydı

- DPE okuma noktalarında `lzma.LZMAError` da `ParseError`'a çevrilir. Yeni test, LZMA ile yeniden paketlenmiş örnek arşivin üç kaydını ayrı ayrı bozar. 55 birim testi geçti; GUI kontrolü bu değişiklikte çalıştırılmadı.

## 26 Aralık 2026 · Bozuk DPE kaydı

- DPE arşiv kayıtlarındaki `zlib.error` artık `ParseError` olarak ele alınır; önizleme yedek yoluna her düşüşte uyarı penceresi gösterilir. Ayrıntı ve sınırlar [dosya biçimleri](file_formats.md#dpe) içinde.
- Bu değişiklikte 54 birim testi ve Tk 9.0.4 GUI kontrolü geçti. Yeni testlerden biri okuyucu katmanını üç bozuk kayıtla, diğeri uyarının yalnız önizleme yedek yolunda istendiğini sahte pencere çağrılarıyla doğrular. Uyarının metni ve çizime göre sırası test edilmez. Uyarının bozuk bir örnek dosyayla açıldığı kullanıcı tarafından elle doğrulandı.

## Doğrulama kaydı

| Kontrol | Bu incelemedeki sonuç | Sınır |
| --- | --- | --- |
| `python -m unittest discover -s tests -q` | 65 test geçti. | Örnek dosyalar ve kodla tanımlanmış durumlar kapsamındadır. |
| `python -m tools.check_gui` | `Tk 9.0.4: GUI OK`. | Otomatik GUI etkileşimi; gerçek kullanıcı ve görsel kabul testi değildir. |
| `python assyst_marker_prototype.py --check` | 12 DXF parçası, 337 RUL kuralı, 17 kopyalı çakışmasız düzen. | 313 dış köşenin 297'si eşleşti, 16'sı eşleşmedi. |
| `run_windows.bat --check` | Aynı öz denetim bu cihazda `python` geri dönüşüyle geçti. | Hedef Windows cihazda ayrıca doğrulanmadı. |

## Doğrulama bekleyenler

- `[VERIFICATION REQUIRED]` DXF katman 1'in Assyst içindeki gerçek kesim hattı olduğu.
- `[VERIFICATION REQUIRED]` RUL kuralının her dış kontur köşesine güvenilir eşlenmesi ve farklı Assyst dosya varyantlarıyla uyumluluk.
- `[VERIFICATION REQUIRED]` Gerçek klavye, sağ tık menüsü, görsel sonuç ve üretim kullanımına ilişkin kullanıcı kabulü.

## Uygulanmamış işlevler

- `[NOT YET IMPLEMENTED]` RUL deltalarıyla beden serilemesi; yalnız numune beden geometrisi yerleştirilir.
- `[NOT YET IMPLEMENTED]` DXF bulge/yay konturu işleme ve Assyst'e üretim dosyası geri aktarımı.
- `[NOT YET IMPLEMENTED]` Veritabanı, HTTP API, kullanıcı hesabı, kalıcı düzen kaydı, kurulum paketi ve otomatik dağıtım hattı.
- `[NOT YET IMPLEMENTED]` Yapılandırılmış (alanlara ayrılmış) tanılama kaydı ve CI. Bunlar kabul edilmiş uygulama görevi olarak işaretlenmemiştir.

## Bakım riski ve teknik borç gözlemleri

- `MarkerApp` mixin'leri çok sayıda ortak, değişebilir alana dayanır; davranışın sınırı her zaman tek modülde görünmez.
- `load_sources` ve arama sınırlarında genel `Exception` yakalanır. Beklenmeyen türler loglanır; `ValueError` olarak çıkan bir kod kusuru aramada beklenen sonuç gibi gösterilir.
- Dosya okuyucular desteklenen örnek yapılara özeldir. Güvenilir yerel dosya kapsamı dışındaki davranış için güvenlik incelemesi yapılmamıştır.
- Testler güçlü bir örnek regresyon temeli sağlar; genel Assyst uyumluluğu veya küresel en iyi yerleşim kanıtı değildir.

## Aktif iş ve görev havuzu

Kod deposunda güvenilir biçimde tanımlanmış aktif geliştirme listesi veya onaylı yol haritası bulunmuyor. Yukarıdaki eksikler kendiliğinden planlanmış görev sayılmaz. `[NEEDS USER DECISION]` Öncelikli bir görev havuzu tutulacaksa sahibi, öncelik sırası ve kabul ölçütü kullanıcı tarafından belirlenmelidir.

## Ertelenen dağıtım konusu

Kullanıcı, Python kurulu olmayan başka bir Windows cihazda uygulamayı tarayıcı yerine normal Tkinter masaüstü penceresiyle çalıştırmak istiyor. `[NOT YET IMPLEMENTED]` Bu cihaz için çalıştırılabilir uygulama paketi yoktur. `[NEEDS USER DECISION]` Paketleme aracı, paket biçimi ve uygulama zamanı sonraki dağıtım görevinde kararlaştırılacaktır; PyInstaller yalnızca önerilmiştir. Mevcut `run_windows.bat`, hedef cihazda Python ve Tkinter kuruluysa proje klasöründen uygulamayı başlatır.
