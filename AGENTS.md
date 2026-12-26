# Pastal çalışma kuralları

Bu dosya çalışma talimatıdır. Mevcut sistemin açıklaması için [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) ve [mimari belge](docs/architecture.md) kullanılır.

## Komutlar

- Çalıştırma: `run_windows.bat` veya `python assyst_marker_prototype.py`
- Testler: `python -m unittest discover -s tests -q`
- GUI kontrolü: `python -m tools.check_gui`
- Örnek dosya öz denetimi: `python assyst_marker_prototype.py --check`

## Kurallar

- Kullanıcının global talimatları (`~/.claude/CLAUDE.md`) bu dosyadan önceliklidir; çelişki durumunda global talimat geçerlidir. Öğrenme sürecindeki problemlerde global dosyadaki öğrenme yöntemi uygulanır.
- Projeyi şu aşamada yerel bir **prototip** olarak ele al. Üretim uygunluğu, Assyst'e geri aktarım veya genel dosya biçimi desteği iddia etme.
- Kullanıcıya sunulan arayüzü yerel Tkinter masaüstü penceresi olarak koru. Başka Windows cihazda Python kurmadan çalıştırma konusu ertelenmiştir; tarayıcı/VNC arayüzünü veya belirli bir paketleme aracını onaylanmış çözüm sayma.
- Tekstil alanı kavramlarını, kaynak biçimlerinin anlamını ve bunların kod davranışına etkisini danışman titizliğiyle araştırıp üstlen. Kullanıcıdan tekstil terimlerini öğrenmesini bekleme; açıklamaları girdi, dönüşüm, kural ve çıktı üzerinden, yazılım diliyle yap. Alan yorumunu kanıtlanmış kod davranışından ayır; doğrulanmamış iddiayı kesinleştirme.
- Kullanıcının önceliği yazılım mimarisi, arayüz deneyimi ve donanım kaynaklarının verimli kullanımıdır. Bu alanlarda karar verebilmesi için seçenekleri, ölçümleri ve teknik etkileri sun; onun seçimini `uygulayabilirsin` talimatından sonra uygula. Tekstil kavramı içeriyor diye mimari, veri akışı, bağımlılık veya kapsam kararını kendiliğinden alma.
- Kod değişikliğinden önce ilgili veri akışını ve etkilenen modülleri incele. Mevcut giriş adı `assyst_marker_prototype.py` ve `run_windows.bat` çalışma yolunu gözet.
- Yeni kodda `sources`, `geometry`, `placement` ve `workspace` modüllerini `ui` katmanına bağımlı kılma. İş kurallarını arayüz olaylarına gömme. Mevcut mixin yapısını değiştirmek gerekiyorsa önce gerekçeli öneri sun.
- Açıklayıcı adlar ve yeni veya değişen fonksiyonlarda yararlı tür ipuçları kullan. Karmaşık geometri varsayımlarının nedenini kısa yorumla açıkla. Sırf biçim için geniş çaplı yeniden yazım yapma.
- Yeni bağımlılığı kendiliğinden ekleme; yararını, dağıtım ve bakım etkisini kullanıcıya önerip kararını bekle.
- Kaynak ve hesaplama hatalarını ayırt edilebilir biçimde ilet; kullanıcıya yönelik açıklamayı arayüz sınırında üret. Tanılama kaydı gerektiren değişikliklerde kayıt yaklaşımını öner. Mevcut kodda yapılandırılmış loglama bulunduğunu varsayma.
- Davranış değişikliğini ilgili anlamlı testle doğrula. Arayüz davranışında GUI kontrolünü, dosya biçimi davranışında örnek dosya doğrulamasını değerlendir. Çalıştırılan ve çalıştırılamayan kontrolleri açıkça bildir.
- Destek kapsamını kullanıcı tarafından seçilen güvenilir yerel dosyalarla sınırla. Dosya biçimi, sayısal sınır ve kontur doğrulamalarını gevşetme. 2.000 parça sınırını ve arayüz tepkisini gözet; daha büyük iş desteği için ölçüm ve kullanıcı kararı iste.
- `AGENTS.md` içine kural eklemeden, mevcut kuralı değiştirmeden veya silmeden önce önerilen metni ve gerekçesini kullanıcıya sun; `uygulayabilirsin` talimatı almadan dosyayı değiştirme. Genel dokümantasyon güncelleme kuralı bu onayın yerine geçmez.
- Davranış, mimari sınır, dosya desteği veya doğrulama durumu değiştiği görevde ilgili belge güncellemesini de öneriye dahil et ve onayla birlikte uygula. Gerçekleşen davranışla gelecekteki öneriyi ayır; belirsizlikte `[VERIFICATION REQUIRED]`, eksikte `[NOT YET IMPLEMENTED]`, kararda `[NEEDS USER DECISION]` kullan.
- Büyük ya da küçük hiçbir ekleme, çıkarma veya değişikliği `uygulayabilirsin` talimatından önce yapma; talimatın dışına çıkma. Mimariyi, veri akışını, bağımlılık politikasını veya proje kapsamını etkileyen kararlarda önce alternatifleri, sonuçları ve önerini sun; kullanıcının kararını bekle.
- Kod değişikliğini kullanıcıya neden yapıldığını, veri akışına etkisini, nasıl doğrulandığını ve kalan sınırlarını anlaşılır dille açıkla. Tekstil terimi gerekiyorsa hemen yazılımsal karşılığını ver; öğrenmeye yarayan mekanizmayı somut kod bağlantılarıyla göster.
