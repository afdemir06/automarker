# v0.16 doğrulama raporu

46 otomatik test geçti. Yeni kontroller kopya başına kart sütununu, yıldızın yalnız ilgili grup üyelerinde görünmesini, sol tıklamanın açıyı değiştirmemesini, ortak grup açısını ve aday yayımlama davranışını kapsadı. Bağlı ve beden gruplu aramaların yayımladığı sonuçlarda eksik parça veya yer tutucu sınır kutusu olmaması doğrulandı.

19 parçalı DPE örneğinin beş saniyelik motor denemesinde (1.470 mm en, 5 mm aralık) dört geçerli sonuç yayımlandı:

| Aday | Boy (mm) | Verim |
| --- | ---: | ---: |
| 1 | 1.719,839 | %65,7887 |
| 2 | 1.556,695 | %72,6835 |
| 3 | 1.523,392 | %74,2724 |
| 4 | 1.515,314 | %74,6683 |

Her adayda 19 parça ve geçerli kumaş sınırları doğrulandı. Beş saniye yalnız bu motor testine aittir. Programın dakika ayarı 1–60 arasındadır. Canlı Windows arayüzü bu oturumdaki Tcl/Tk init.tcl başlangıç hatası nedeniyle doğrulanamadı. Gerçek klavye ve sağ tık menüsüyle yapılan görsel doğrulama bekliyor.
