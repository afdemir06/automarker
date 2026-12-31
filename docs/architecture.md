# Mimari ve çalışma mekanizması

Bu belge, diskteki güncel `pastal/` kodunun davranışını anlatır. Bağlayıcı gelecek çalışma kuralları [AGENTS.md](../AGENTS.md), kararların gerekçesi [technical_decisions.md](technical_decisions.md) içindedir.

## Çalışma zamanı ve bileşen ilişkileri

`run_windows.bat` → `assyst_marker_prototype.py` → `pastal.cli.main` → Tkinter `MarkerApp`. `MarkerApp`, `SourceDialogsMixin`, `PieceEditorMixin`, `WorkspaceCanvasMixin`, `RenderingMixin` ve `SearchDialogMixin` sınıflarını birleştirir. Mixin'ler aynı `self` üzerindeki `pieces`, `included_rows`, `workspace`, `links`, `locked` ve `reference` durumunu paylaşır. Ayrı durum deposu, olay otobüsü veya kalıcı kayıt katmanı yoktur.

| Katman | Kullandığı başlıca katmanlar | Neden var |
| --- | --- | --- |
| `sources` | `models`, `geometry` | Tekil dosya biçimlerini uygulama içi modellere çevirmek; `dxf_rul.py` içinde DXF/RUL çiftini doğrulamak ve `dpe.py` içinde desteklenen yedek önizleme yolunu seçmek. |
| `geometry` | `models` (dönüşüm/çakışma sırasında) | Yerleşim doğruluğunu arayüzden ayrı hesaplamak. `models` ayrıca alan hesabı için `geometry.polygons` kullanır; sınır bugün tam tek yönlü değildir. |
| `placement` | `models`, `geometry`, `svg.reference` | Geçerli başlangıç düzeni ve süreli iyileştirme üretmek. |
| `workspace` | `models`, `geometry`, `placement` | Kullanıcının elle kurduğu kopya ve bağlı grup düzenini, kaynak yeniden açıldığında seçimleri ve örnek SVG'den gelen başlangıç adetlerini yönetmek. |
| `svg` | `models`, `geometry`, `visuals` | Örnekle karşılaştırma ve görsel aktarım sağlamak. |
| `ui` | Yukarıdaki katmanların çoğu | Dosya seçimi, başarılı yükleme sonucunu ekran durumuna uygulama, düzenleme, çizim ve kullanıcı geri bildirimini bağlamak. |

Yeni kodun `ui` bağımlılığını çekirdek modüllere taşımaması bir **onaylanmış çalışma kuralıdır**; yukarıdaki tablo mevcut kodda kusursuz bir katman ayrımı olduğunu iddia etmez.

## Kaynaktan yerleşime

### DXF/RUL

`SourceDialogsMixin.load_sources`, `sources.dxf_rul.load_dxf_rul` çağırır. Bu yükleyici `parse_dxf` → `unfold_piece` → `parse_rul` sırasını ve dosyalar arası eşleşme kontrolünü yürütür; `DxfRulLoad` ile parçaları, RUL verisini, etiketleri ve tanılama bilgisini döndürür. DXF okuyucu blok başına tam bir kapalı, basit katman 1 `POLYLINE` bekler; desteklenmeyen bulge/yay veya belirsiz kontur sayısında işlemi durdurur. RUL okuyucu `METRIC`, beden listesi, her kuralın delta sayısı ve numune bedenindeki sıfır deltaları doğrular. Yükleyici DXF bedenini RUL numune bedeniyle, metin etiket kimliklerini RUL kural kimlikleriyle karşılaştırır. `workspace.inventory.restore_source_selection`, aynı DXF yeniden açıldığında adet, dönüş ve seçili satırları korur. Arayüz, okuma ve doğrulama başarılı olunca yeni dosya yollarını ve durumu uygular; hatalı seçilen dosya önceki başarılı yüklemeyi korur. **Bu kontroller serileme değildir:** yerleşimde yalnız DXF numune bedeni geometrisi kullanılır. Ayrıntılı dosya varsayımları [file_formats.md](file_formats.md) içinde.

### DPE ve örnek SVG

`choose_dpe`, `sources.dpe.load_dpe_source` çağırır. Bu fonksiyon DPE stil kayıtlarını ve `layY` önizlemelerini eşleştirmeyi dener; stil doğrulanırsa kullanıcı kalıp adetlerini ve beden asortisini seçer, `build_style_pieces` mevcut kontur şablonlarını kopyalar. Stil eşleşmezse okunabilir tek bir `layY` önizlemesinin konturları ayrı seçilebilir. `read_reference`, uygulamanın beklediği SVG grup başlıklarını ve noktalarını yüklü `Piece` geometrisiyle karşılaştırır; `workspace.inventory.restore_reference_selection` yalnız henüz seçim yoksa örnek adetlerini uygular. Eşleşen referans ancak mevcut adet, açı, kumaş ve boşluk ayarlarına uyarsa arama adayı olur.

### Yerleşim ve arama

`Piece.counts`, S (normal), X (x aynası), Y (y aynası) kopya sayısıdır; DXF `Quantity` üretim adedine otomatik aktarılmaz. `Placement` tek kopyanın türünü, konumunu ve açısını tutar. `RotatedContour` dönmüş sınırları hesaplar; `Placement.contour` gerçek yerleşmiş noktaları üretir. `can_place`, kumaş sınırını, pozitif alanlı kontur örtüşmesini ve istenen boşluğu denetler.

`create_layout` alan/yükseklik/genişlik sıralamaları ve sütun biçimlerini karşılaştırır. Küçük düzende kontur bantlarıyla sıkıştırma dener. `create_benchmarked_layout`, uyumlu SVG referansı ve ilk düzen arasından aday seçip `search_independent` ile süre içinde iyileştirir. Rastgele arama sabit tohum kullanır, ancak çalışma süresi ve makine farklılıkları aynı sonucun garantisi değildir. Grup etiketleri için `create_grouped_layout` ayrı bloklar üretip bunları kumaş boyu boyunca birleştirir. Elle bağlanan gruplar `compound_search` içinde geçici dikdörtgen temsille taşınır; sonuç gerçek üyelerle yeniden doğrulanır. Algoritma küresel optimum garantisi vermez.

### Arayüz ve eşzamanlılık

Otomatik arama `Thread` içinde çalışır. `SearchControl` durdurma olayı, son süre, deneme sayısı ve en iyi adayı tutar. Tkinter tarafı `after` ile sonucu ve sayaçları yoklar; görünen metrikler değiştiğinde doğrulanmış adayın önizlemesini yeniler. Elle düzenleme `workspace`, `links`, `locked` ve geri dönen gruplar üzerinde işler. Kaynak değişimi bazı durumları temizler; arayüz durumu dosyaya kalıcı olarak yazılmaz. SVG dışa aktarmadan önce çalışma alanı güncel kumaş sınırlarına göre yeniden kontrol edilir.

### Beklenmeyen hatalar ve log

- Tkinter olaylarından kaçan hatalar `MarkerApp.report_unexpected_error` içinde loglanır ve genel bir hata penceresiyle bildirilir. Pencere açıkken gelen yeni hatalar yalnız loglanır.
- Arama iş parçacığındaki her hata iziyle loglanır. `ValueError` beklenen sonuç sayılır ve metni gösterilir; diğer türlerde genel ileti çıkar.
- `load_sources` açılışta Tkinter olayı dışında da çağrıldığı için `ParseError` dışındaki hataları kendisi loglar ve genel ileti gösterir. `inspect_plt` yalnız `OSError` yakalar; diğerleri `report_unexpected_error` yoluna gider.
- Arama önizlemesi çizilemezse hata loglanır, arama sürer. İlerleme penceresinin başka bir güncellemesi başarısız olursa arama durdurulur, pencere kapanır ve hata bildirilir; o ana kadarki en iyi aday gösterilmez.
- `pastal.cli.configure_logging`, arayüz açılırken konsola ve proje klasöründeki `logs/pastal.log` dosyasına yazan loglamayı kurar. Dosya 1 MB sınırına yaklaşınca yenisi açılır, üç eski kopya tutulur. Klasör veya dosya açılamazsa yalnız konsol kullanılır.

## Sınırlar ve açık noktalar

- `[VERIFICATION REQUIRED]` Katman 1'in gerçek kesim hattı ve RUL numaralarının bütün dış köşelere eşlenebilirliği. Örnek öz denetimde 313 köşenin 16'sı etiketsizdir.
- `[NOT YET IMPLEMENTED]` Farklı beden geometrisi üretimi, bulge/yay desteği, Assyst'e geri aktarım, kalıcı çalışma alanı kaydı.
- Mevcut ortak mixin durumu ve bazı genel istisna yakalamaları bakım ve hata tanılama yükü doğurabilir. Bunları değiştirmek ayrıca mimari öneri ve kullanıcı kararı gerektirir.
