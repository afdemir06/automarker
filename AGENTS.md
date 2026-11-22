# Pastal çalışma kuralları

Bu dosya çalışma talimatıdır. Mevcut sistemin açıklaması için [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) ve [mimari belge](docs/architecture.md) kullanılır.

- Projeyi şu aşamada yerel bir **prototip** olarak ele al. Üretim uygunluğu, Assyst'e geri aktarım veya genel dosya biçimi desteği iddia etme.
- Kod değişikliğinden önce ilgili veri akışını ve etkilenen modülleri incele. Mevcut giriş adı `assyst_marker_prototype.py` ve `run_windows.bat` çalışma yolunu gözet.
- Yeni kodda `sources`, `geometry`, `placement` ve `workspace` modüllerini `ui` katmanına bağımlı kılma. İş kurallarını arayüz olaylarına gömme. Mevcut mixin yapısını değiştirmek gerekiyorsa önce gerekçeli öneri sun.
- Açıklayıcı adlar ve yeni veya değişen fonksiyonlarda yararlı tür ipuçları kullan. Karmaşık geometri varsayımlarının nedenini kısa yorumla açıkla. Sırf biçim için geniş çaplı yeniden yazım yapma.
- Yeni bağımlılığı kendiliğinden ekleme; yararını, dağıtım ve bakım etkisini kullanıcıya önerip kararını bekle.
- Kaynak ve hesaplama hatalarını ayırt edilebilir biçimde ilet; kullanıcıya yönelik açıklamayı arayüz sınırında üret. Tanılama kaydı gerektiren değişikliklerde kayıt yaklaşımını öner. Mevcut kodda yapılandırılmış loglama bulunduğunu varsayma.
- Davranış değişikliğini ilgili anlamlı testle doğrula. Arayüz davranışında GUI kontrolünü, dosya biçimi davranışında örnek dosya doğrulamasını değerlendir. Çalıştırılan ve çalıştırılamayan kontrolleri açıkça bildir.
- Destek kapsamını kullanıcı tarafından seçilen güvenilir yerel dosyalarla sınırla. Dosya biçimi, sayısal sınır ve kontur doğrulamalarını gevşetme. 2.000 parça sınırını ve arayüz tepkisini gözet; daha büyük iş desteği için ölçüm ve kullanıcı kararı iste.
- Davranış, mimari sınır, dosya desteği veya doğrulama durumu değiştiği görevde ilgili belgeyi güncelle. Gerçekleşen davranışla gelecekteki öneriyi ayır; belirsizlikte `[VERIFICATION REQUIRED]`, eksikte `[NOT YET IMPLEMENTED]`, kararda `[NEEDS USER DECISION]` kullan.
- Mevcut kurallar içindeki küçük uygulama tercihlerini çözebilirsin. Mimariyi, veri akışını, bağımlılık politikasını veya proje kapsamını etkileyen kararlarda önce alternatifleri, sonuçları ve önerini sun; kullanıcının kararını bekle.
- Kod değişikliğini kullanıcıya neden yapıldığını, veri akışına etkisini, nasıl doğrulandığını ve kalan sınırlarını anlaşılır dille açıkla. Öğrenmeye yarayan mekanizmayı somut kod bağlantılarıyla göster.
