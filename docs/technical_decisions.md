# Teknik karar kaydı

Bu kayıt, kullanıcının 21 Kasım 2026 tarihinde verdiği kararları içerir. Kararlar **gelecekteki çalışma politikasıdır**; kodda zaten uygulanmış özellik oldukları anlamına gelmez. Uygulamanın gerçek durumu [PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md) ve [development_status.md](development_status.md) içindedir. Yeni kararlar aynı başlık düzeniyle ve karar tarihiyle eklenir; geçmiş karar sessizce yeniden yazılmaz.

## K01 — Prototip kapsamı

- **Durum:** Mevcut kod yerel yerleşim ve görsel SVG sağlar; üretim uygunluğu teyitsizdir.
- **Karar:** Proje şimdilik prototip olarak ele alınır.
- **Gerekçe:** Kodun açık uyarıları ve doğrulama kapsamı bu hedefle tutarlıdır.
- **Alternatif:** Üretime hazırlık hedefi, dosya uyumluluğu ve kabul ölçütleri için daha sıkı sözleşme ve doğrulama gerektirirdi.
- **Teknik sonuç:** Üretim uygunluğu veya Assyst'e geri aktarım iddiası yazılmaz. Üretime geçiş ayrı kullanıcı kararı gerektirir.

## K02 — Yeni kodda modül sınırları

- **Durum:** Kod modüllere ayrılmıştır; arayüz mixin'leri ortak değişebilir durum kullanır.
- **Karar:** Yeni `sources`, `geometry`, `placement` ve `workspace` kodu `ui` katmanına bağımlı olmayacak; iş kuralları arayüz olaylarına gömülmeyecek.
- **Gerekçe:** Hesaplama ve dosya işleme arayüzden ayrı incelenebilir ve test edilebilir kalır.
- **Alternatif:** Mevcut doğrudan erişim tarzını sınırsız genişletmek daha hızlı küçük değişiklik sağlar, fakat bağımlılıkları artırır.
- **Teknik sonuç:** Sınırı zorlayan değişiklik için önce öneri sunulur. Mevcut mixin'lerin toplu yeniden yapılandırılması bu kararla otomatik olarak onaylanmış değildir.

## K03 — Yeni ve değişen kodun standardı

- **Durum:** Adlandırma ve tür ipuçları kodda kısmen kullanılır; geometri kurallarının bir kısmı örtüktür.
- **Karar:** Açıklayıcı adlar, yararlı tür ipuçları ve karmaşık geometrik varsayımlarda kısa gerekçe kullanılır.
- **Gerekçe:** Değişikliğin nedenini ve sınırını incelemeyi kolaylaştırır.
- **Alternatif:** Yalnız mevcut yerel üslubu izlemek daha az ek iş gerektirir, fakat tutarlılığı kişisel yoruma bırakır.
- **Teknik sonuç:** Bu kural yeni veya değişen koda uygulanır; biçim amacıyla tüm kodu yeniden yazma görevi yaratmaz.

## K04 — Kontrollü bağımlılık ekleme

- **Durum:** `requirements.txt` üçüncü taraf paket içermez.
- **Karar:** Yararı ve dağıtım/bakım etkisi açıklanan bağımlılık, kullanıcı kararından sonra eklenebilir.
- **Gerekçe:** Gerekli teknik araçları tümden dışlamadan mevcut basit kurulum korunur.
- **Alternatif:** Kesin standart kütüphane sınırı kurulumu basitleştirir, fakat bazı işleri elle çözmeye zorlar.
- **Teknik sonuç:** Yeni paket kendiliğinden yüklenmez; gerekçe ve alternatifler önce sunulur.

## K05 — Hata ve tanılama yaklaşımı

- **Durum:** `ParseError`/`ValueError`, ileti kutuları ve bazı geniş istisna yakalamaları vardır. Beklenmeyen arayüz ve arama hataları standart `logging` ile `logs/pastal.log` dosyasına yazılır; yapılandırılmış (alanlara ayrılmış) loglama yoktur.
- **Karar:** Yeni hata yollarında kaynak/hesaplama hatası ayırt edilir, kullanıcı açıklaması arayüz sınırında üretilir; tanılama kaydı gerektiren işlerde kayıt yaklaşımı önerilir.
- **Gerekçe:** Dosya biçimi ve yerleşim hatasının nedenini izlemek kolaylaşır.
- **Alternatif:** Mevcut genel ileti kutusu akışı daha az kod gerektirir, ancak sorun ayıklama bilgisini sınırlar.
- **Teknik sonuç:** Kullanıcı konsol yerine boyutu sınırlı yerel dosyayı seçti (31 Aralık 2026). Log, açılan dosyaların yollarını ve parça adlarını içerebilir; `logs/` Git'e eklenmez. Beklenen dosya hataları loglanmaz. `--check` ve `--dpe-style` bu kaydı kullanmaz.

## K06 — Davranışa uygun doğrulama

- **Durum:** `unittest` testleri, GUI kontrolü ve örnek öz denetim vardır.
- **Karar:** Davranış değişikliğinde anlamlı test; arayüz değişikliğinde ilgili GUI kontrolü; biçim değişikliğinde ilgili dosya doğrulaması beklenir.
- **Gerekçe:** Var olan regresyon temelini korur ve değişen sınırın gerçekten denendiğini gösterir.
- **Alternatif:** Yalnız mevcut testleri çalıştırmak daha hızlıdır, fakat yeni davranışın korunmasını garanti etmez.
- **Teknik sonuç:** Doğrulama sonuçları ve çalıştırılamayan kontroller kullanıcıya bildirilir. Otomatik test üretim kabulü olarak sunulmaz.

## K07 — Güvenilir yerel dosya kapsamı

- **Durum:** Kullanıcı dosya seçiciden yerel DXF/RUL/DPE/SVG/PLT seçer; bazı ayrıştırıcı boyut ve yapı kontrolleri vardır.
- **Karar:** Destek kapsamı kullanıcı tarafından seçilen güvenilir yerel dosyalardır.
- **Gerekçe:** Prototipin mevcut girdi modeli ve doğrulama kapsamıyla uyumludur.
- **Alternatif:** Güvenilmeyen dosya desteği, arşiv kaynak tüketimi, XML ve bozuk girdi davranışının ayrıca incelenmesini gerektirirdi.
- **Teknik sonuç:** Mevcut girdi kontrolleri gevşetilmez. Güvenilmeyen dosya güvenliği iddia edilmez.

## K08 — Doğruluk ve arayüz tepkisi önceliği

- **Durum:** Kod 2.000 kopya üst sınırı koyar; süreli arama ve arka plan iş parçacığı kullanır.
- **Karar:** Mevcut sınır korunarak doğruluk ve arayüz tepkisi öncelenir; daha büyük iş hedefi ölçüm ve kullanıcı kararı gerektirir.
- **Gerekçe:** Gerçek iş yükü bilinmeden ölçek hedefi veya algoritma değişikliği belirlenmez.
- **Alternatif:** Daha büyük iş desteği yeni veri yapıları, performans ölçümü ve arama stratejisi çalışması gerektirir.
- **Teknik sonuç:** Geçerli kontur/sınır kontrolü hız uğruna atlanmaz; yeni ölçek iddiası ölçümsüz yazılmaz.

## K09 — Eş zamanlı dokümantasyon güncellemesi

- **Durum:** Önceki belgeler sürüm açıklaması ve test raporu düzeyindedir.
- **Karar:** Davranış, destek sınırı, mimari karar veya doğrulama durumu değiştiği görevde ilgili belge güncellenir.
- **Gerekçe:** Kod ve belge arasındaki gecikmeyi azaltır.
- **Alternatif:** Yalnız sürüm sonunda toplu güncelleme daha az anlık iş gerektirir, fakat ara dönemde yanlış yönlendirebilir.
- **Teknik sonuç:** Aynı bilgi birden çok dosyaya kopyalanmaz; ilgili kanonik belge güncellenir ve diğerlerinden bağlantı verilir.

## K10 — Çalışma özerkliği ve öğrenme odaklı açıklama

- **Durum:** Projenin mimari ve akış kararlarını kullanıcı kendisi belirlemek istiyor.
- **Karar (26 Aralık 2026'da güncellendi):** Küçük tercihler dahil hiçbir değişiklik kullanıcının `uygulayabilirsin` talimatından önce yapılmaz; global talimatlar proje kurallarından önceliklidir. Mimari, veri akışı, bağımlılık veya kapsamı etkileyen tercihlerde önce alternatifler, teknik sonuçlar ve öneri kullanıcıya sunulur; kullanıcı ekleme/değişiklik yapıp uygulamayı yönlendirir. Kod değişikliği neden, veri akışı, doğrulama ve kalan sınırla açıklanır.
- **Gerekçe:** Karar yetkisi tümüyle kullanıcıda kalır; açıklama öğrenmeyi destekler.
- **Alternatif:** Küçük tercihleri bağımsız çözmek (önceki karar) ilerlemeyi hızlandırır, fakat global talimatla çelişir.
- **Teknik sonuç:** Büyük kararlar sessizce kural haline getirilmez. Öğretici açıklama somut kod noktalarına bağlanır.

## K11 — Kaynak yükleme ile arayüz sorumluluklarının ayrılması (22 Kasım 2026)

- **Durum:** `ui/source_dialogs.py` dosya pencerelerinin yanında DXF/RUL eşleşmesini, yeniden yükleme seçimini ve DPE yedek yolunu yönetiyordu.
- **Karar:** DXF/RUL okuma ve çapraz doğrulama `sources/dxf_rul.py` modülüne, DPE stil/önizleme seçimi `sources/dpe.py` içine, kullanıcı seçimlerini geri yükleme `workspace/inventory.py` içine alındı. `ui/source_dialogs.py` dosya seçimi, sonuçların arayüz durumuna uygulanması, çizim yenilemesi ve kullanıcı mesajlarını yönetir.
- **Gerekçe:** Dosya biçimi ve seçim kuralları Tkinter olmadan incelenip test edilebilir; `sources` katmanı `ui` bağımlılığı almaz.
- **Alternatif:** Tüm `source_dialogs.py` dosyasını `sources` altına taşımak Tkinter ve `MarkerApp` durumunu kaynak katmanına sokardı. Mevcut karışık yapıyı sürdürmek ise sınırı belirsiz bırakırdı.
- **Teknik sonuç:** DXF/RUL yükleme sonucu bir veri nesnesiyle döner; başarılı doğrulama sonrasında arayüz durumu değiştirilir. Aynı kaynak seçimleri, DPE yedek yolu ve örnek SVG davranışı korunur. Yeni modül için regresyon testleri eklenmiştir.

## K12 — Alan danışmanlığı ve yazılım kararlarının paylaşımı (22 Kasım 2026)

- **Durum:** Kullanıcı yazılım geliştirmeye odaklanmak istiyor; tekstil terimlerinin ayrıntılı açıklamaları mevcut öğrenme hedefine yardımcı olmuyor.
- **Karar:** Asistan tekstil kavramlarını, dosyalardaki alan anlamını ve kod üzerindeki etkilerini araştırıp yazılım diliyle açıklar. Kullanıcı mimari, arayüz deneyimi ve donanım kaynaklarının kullanımıyla ilgili kararları yönlendirir. Mimari, veri akışı, bağımlılık ve kapsamı etkileyen seçenekler K10 uyarınca kullanıcıya sunulur.
- **Gerekçe:** Kullanıcı kodun girdileri, dönüşümleri ve çıktıları hakkında karar verebilirken alan terminolojisini ayrıca öğrenmek zorunda kalmaz; yazılımsal karar yetkisi kullanıcıda kalır.
- **Alternatifler:** Her alan terimini önce kullanıcıya öğretmek ilerlemeyi yavaşlatır; alan ve yazılım kararlarının tamamını asistana bırakmak kullanıcı kontrolünü azaltır.
- **Teknik sonuç:** Kod davranışı koddan; tekstil alanına ilişkin iddialar güvenilir kaynak veya gerçek örnekle doğrulanır. Belirsiz yorum `[VERIFICATION REQUIRED]` olarak işaretlenir. Asistan üretim uygunluğu veya mesleki doğrulama iddiasında bulunmaz. Donanım ve performans önerileri ölçümle desteklenir; kod değişikliği kullanıcıya veri akışı ve davranış üzerinden açıklanır.

## K13 — Başka Windows cihazda yerel masaüstü arayüzü (22 Kasım 2026)

- **Durum:** Uygulama Tkinter penceresi açar; `run_windows.bat` kurulu Python ile çalışır. Python kurulu olmayan cihaz için paket bulunmaz.
- **Karar:** Başka Windows cihazdaki kullanıcı deneyimi normal masaüstü penceresi olmalıdır. Tarayıcı üzerinden VNC gösterimi bu amaç için seçilmedi. Python gerektirmeyen dağıtım çalışması sonraki işe bırakıldı; paketleme aracı henüz kararlaştırılmadı.
- **Gerekçe:** Kullanıcı mevcut Tkinter arayüzünü masaüstü uygulaması olarak kullanmak istiyor.
- **Alternatifler:** Kaynak klasörü ve BAT dosyası hedefte Python/Tkinter kurulumu gerektirir. Çalıştırılabilir paket bunu hedefte gerektirmeyebilir, ancak ayrı oluşturma ve temiz cihaz doğrulaması ister. Docker ile görüntü aktarımı tarayıcı veya ek ekran köprüsü gerektirir.
- **Teknik sonuç:** Paketleme işi başladığında dosya yolu, örnek veri, açılış ve SVG kaydı hedef cihazda doğrulanır. PyInstaller öneri olarak kalır; bağımlılık veya dağıtım dosyası kullanıcı kararı olmadan eklenmez.
