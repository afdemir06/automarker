# Geliştirme durumu

Bu kayıt, 29 Kasım 2026 tarihinde diskteki çalışma ağacına göre güncellenmiştir. Durum değiştikçe aynı görevde bu dosya güncellenmelidir; öneriler gerçekleşmiş özellik sayılmaz.

## Uygulanmış işlevler

- DXF bloklarından katman 1 dış kontur adayı, metin bilgisi, çizgiler ve bazı iç işaretlerin okunması; RUL biçimi ve numune beden eşleşmesi kontrolü; desteklenen katlı parçanın açılması.
- DXF/RUL çiftinin `sources.dxf_rul` içinde birlikte doğrulanması; kaynak yüklemesi başarısızsa önceki arayüz durumunun korunması; aynı DXF yeniden açıldığında seçimlerin `workspace.inventory` üzerinden geri yüklenmesi.
- DPE ZIP içindeki desteklenen stil ve `layY` önizleme düzeninin okunması, stil eşleştirmesi ve beden asortisiyle parça üretimi; stil eşleşmezse tek önizleme konturlarının ayrı seçimi.
- Kalıp kartında kopya başına sütun, S/X/Y adedi, izinli dönüş açıları, elle ekleme/taşıma/döndürme/geri gönderme, bağımsız bağlı gruplar ve kilitler.
- Başlangıç yerleşimi, süreli bağımsız ve gruplu arama, geçerli iyileşen adayların ilerleme penceresinde gösterilmesi.
- Uyumlu örnek SVG'nin referans olarak okunması; yerleşimin görsel SVG olarak kaydedilmesi; PLT dosyasının komut ve koordinat özetinin gösterilmesi.
- Komut satırında `--check` ve `--dpe-style`; `py -3` kullanılabilir değilse `python` komutuna geçen Windows başlatma betiği ve VS Code çalıştırma ayarı.
- Python fonksiyonlarının parametre ve dönüş türleri kodda belirtilmiştir. Arayüz etiketleri, hata iletileri ve kod içi seçenek değerleri İngilizcedir; kaynak dosyalardaki örnek adlar ve bu adları eşleştiren kaynak değerleri korunmuştur. Önceki SVG çıktılarındaki dönmeme değeri referans okuyucuda kabul edilir.

## Doğrulama kaydı

| Kontrol | Bu incelemedeki sonuç | Sınır |
| --- | --- | --- |
| `python -m unittest discover -s tests -q` | 52 test geçti. | Örnek dosyalar ve kodla tanımlanmış durumlar kapsamındadır. |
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
- `[NOT YET IMPLEMENTED]` Yapılandırılmış tanılama/loglama ve CI. Bunlar kabul edilmiş uygulama görevi olarak işaretlenmemiştir.

## Bakım riski ve teknik borç gözlemleri

- `MarkerApp` mixin'leri çok sayıda ortak, değişebilir alana dayanır; davranışın sınırı her zaman tek modülde görünmez.
- Bazı dosya ve arama sınırlarında genel `Exception` yakalanır; nedenin izlenmesi güçleşebilir.
- Dosya okuyucular desteklenen örnek yapılara özeldir. Güvenilir yerel dosya kapsamı dışındaki davranış için güvenlik incelemesi yapılmamıştır.
- Testler güçlü bir örnek regresyon temeli sağlar; genel Assyst uyumluluğu veya küresel en iyi yerleşim kanıtı değildir.

## Aktif iş ve görev havuzu

Kod deposunda güvenilir biçimde tanımlanmış aktif geliştirme listesi veya onaylı yol haritası bulunmuyor. Yukarıdaki eksikler kendiliğinden planlanmış görev sayılmaz. `[NEEDS USER DECISION]` Öncelikli bir görev havuzu tutulacaksa sahibi, öncelik sırası ve kabul ölçütü kullanıcı tarafından belirlenmelidir.
