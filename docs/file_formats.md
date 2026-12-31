# Dosya biçimleri ve gerçek destek sınırları

Bu belge bir genel Assyst biçim sözleşmesi değil, mevcut okuyucuların kabul ettiği alt kümeyi anlatır. Akışın bütünü için [architecture.md](architecture.md), durum için [development_status.md](development_status.md) kullanılır.

| Biçim | Okuyucu/yazıcı | Mevcut kullanım |
| --- | --- | --- |
| DXF | `pastal.sources.dxf.parse_dxf` | Kalıp konturu ve bazı yardımcı çizimler için girdi. |
| RUL | `pastal.sources.rul.parse_rul` | Beden ve kural kimliği doğrulaması için girdi. |
| DPE | `pastal.sources.dpe` | Desteklenen ZIP stil ve `layY` önizleme verisinden kontur/iş girdisi. |
| PLT | `pastal.sources.plt.parse_plt_summary` | Çizici komutu ve koordinat özeti; kalıp geometri kaynağı değil. |
| SVG | `pastal.svg.reference` / `pastal.svg.export` | Uyumlu örnek yerleşim ve görsel sonuç. Assyst'e geri aktarım değil. |

## DXF ve RUL

DXF okuyucu grup kodu/değer satır çiftlerini işler. Blok başına **tam bir** katman `1` `POLYLINE` dış kontur adayı bekler. Kontur kapalı, basit, pozitif alanlı ve düz 2B olmalıdır; bulge/yay reddedilir. Kaynak metnindeki `Piece Name`, `Size`, `Quantity` alanları okunur; `Quantity` yalnız kaynak bilgisidir, seçilen S/X/Y üretim adedine aktarılmaz. Katman `6` katlama çizgisi, `7` düz iplik adayı, `11` iç yol, `13` delme noktası, `15` yazı için kullanılan örnek yapılardır. Kat açma yalnız tek ve dış kenarla eşleşen kat çizgisinde çalışır.

Köşe, çizgi, delme noktası ve katman `15` yazılarındaki sayısal alan eksik, sayı dışı veya sonsuzsa okuyucu `ParseError` üretir. İleti blok adını, kayıt türünü, katmanı ve grup kodunu içerir; dosyadaki satır numarasını içermez. Bozuk `Size` veya `Quantity` değeri blok adıyla bildirilir. Bozuk koordinatlı `#-` etiket metinleri hata üretmez, konum eşleşmesine katılmaz.

RUL okuyucu `METRIC` birimi, `SAMPLE SIZE`, `SIZE LIST`, `NUMBER OF SIZES` ve `RULE: DELTA` kayıtlarını ister. Numune bedeninin deltaları sıfır olmalıdır. `sources.dxf_rul.load_dxf_rul`, DXF parça bedenini numune bedeniyle ve DXF etiket kimlikleri kümesini RUL kural kimlikleriyle karşılaştırır. Bu eşitlik, her kontur köşesinin etiketli olduğunu kanıtlamaz. `[VERIFICATION REQUIRED]` Örnek `--check` çıktısında 313 dış köşenin 16'sı etiketsizdir. `[NOT YET IMPLEMENTED]` RUL ile diğer bedenlerin geometrisini üretme.

## DPE

DPE, ZIP arşivi olarak okunur. Stil yolu `styles/data/` altında `%22` kayıtları bekler; metin `cp1254` çözülür. Yerleşim önizlemesi `layY/preview/` içindeki SVG'den gelir; stil eşleştirmesi için karşılık gelen `layY/data/` kaydı aranır. Okuyucu belirli grup sınıflarını (`cpc`, `csz`, `cbu`, `cst`), tek kapalı `polyline` konturunu ve bildirilen parça adediyle uyumu denetler. Stil eşleştirme başarısızsa, okunabilir tek bir önizleme varsa parça konturları tek tek seçilebilir. Stil varsayılan adetlerindeki ilk değer S, ikinci değer Y olarak yorumlanır; X kullanıcı tarafından ayarlanabilir. `[VERIFICATION REQUIRED]` Farklı DPE sürümlerinin veya arşiv düzenlerinin uyumluluğu.

Bir arşiv kaydının sıkıştırılmış verisi açılırken oluşan `zlib.error` veya `lzma.LZMAError`, okuma noktasında `ParseError`'a çevrilir. `styles/data/` veya `layY/data/` kaydı okunamazsa, önizleme okunabilir ve tek ise yükleme onunla sürer; arayüz, stil bilgisinin kullanılamadığını ve eksikleri uyarı penceresinde bildirir. Bu uyarı, stil eşleştirmesi başarısız olduğunda da çıkar ve iki nedeni ayırt etmez. `layY/preview/` kaydı okunamazsa hata penceresi gösterilir ve önceki yükleme korunur. Önizleme XML'inin kullanılamayan bir metin kodlaması bildirmesi de `ParseError` olur. `[NOT YET IMPLEMENTED]` `EOFError` gibi diğer açma hataları çevrilmez.

## PLT ve SVG

PLT okuyucu `PU`/`PD` koordinat çiftleri, komut sayıları, bayt miktarı ve sınırları raporlar. PLT'den `Piece` üretilmez.

Referans SVG okuyucu uygulamanın beklediği grup başlığı, `polygon` noktaları ve mm cinsinden kumaş enini ister. Konturu yüklü `Piece` ile sayısal tolerans içinde karşılaştırır; mevcut adet, izinli açı, kumaş boyu ve boşlukla eşleşmeyen referans kullanılmaz. Tanınmayan bir metin kodlaması bildiren SVG `ValueError` ile reddedilir. Dışa aktarılan SVG görsel kontur, işaret, grup meta verisi ve kumaş sınırı çizgisi içerir. `[NOT YET IMPLEMENTED]` Assyst'e doğrudan geri aktarım.
