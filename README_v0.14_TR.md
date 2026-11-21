# Pastal · Varyant C v0.14

ZIP'i çıkarıp Windows'ta **run_windows.bat** dosyasını çalıştırın. Python 3.10 veya üstü ile Tkinter gerekir. Uygulama kendi penceresinde açılır.

## Bağımsız gruplar

Önizlemede Ctrl+sol tık ile iki veya daha fazla kalıp seçin. Sağ tıklayıp **Grup kur** deyin. Seçim temizlenir. Sonraki Ctrl+sol tıklamalarınız yeni bir grup oluşturur. G1, G2, G3 bağımsız taşınır. Bir gruptaki kalıbı başka bir gruba almak için önce sağ tık menüsünden **Grubu kaldır** seçin. Grup üyelerinin birbirine göre konum ve açıları otomatik yerleştirme ve sürüklemede korunur.

## Süreli otomatik yerleştirme

Yerleştirme ve kontrol bölümündeki **Yerleştirme süresi (dakika)** alanına 1–60 arasında tam sayı girin. Varsayılan 1 dakikadır. **En iyi pastalı oluştur** düğmesi önce geçerli bir taslak arar. Ardından farklı sıralamaları, kontur kenar konumlarını ve açık olan dönüş adımlarını dener. Küçük ve orta işlerde mevcut en iyi düzeni ayrıca sıkıştırır. Yalnızca daha kısa ve geçerli bir sonuç bulunduğunda önceki adayın yerini alır.

İşlem penceresinde kalan süre ve deneme sayısı görünür. **Durdur ve en iyi sonucu göster** düğmesi aramayı erken bitirir. Ölçüler sabitken kullanılan kumaş boyunu kısaltmak verimi artırır. Süre dolduğunda bulunan en iyi sonuç gösterilir. Basit bir alt sınıra ulaşılırsa arama erken bitebilir. Genel optimum garanti edilmez.

Kalıp konturları ve seçilen adet, dönüş, ayna ve boşluk kuralları korunur. **Mevcut pastalı iyileştir** kullanılırken kilitli parçalar sabittir. Kısmen yerleştirilmiş veya asorti gruplu bir pastalda kilitler yeni otomatik yerleşimi engelliyorsa uygulama uyarır ve mevcut çalışmayı korur.

## Örnek

**Assyst DPE seç…** ile sample_data/assyst-19.dpe dosyasını açın. **Kalıpları seç…**, **Uygula** ve **En iyi pastalı oluştur** adımlarını izleyin. Karşılaştırma için 1.470 mm en, 5 mm aralık ve dönüş Yok kullanıldı. Örnek sonuç SVG dosyası pakette yer alır.

Bu prototipte üretim uygunluğu ve Assyst'e geri aktarım doğrulanmadı.
