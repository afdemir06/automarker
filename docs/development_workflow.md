# Geliştirme akışı

Bu akış [AGENTS.md](../AGENTS.md) kurallarını görev adımlarına çevirir. Mevcut işlevler ve eksikler [development_status.md](development_status.md) içindedir.

1. **Görevi tanımla.** İstenen kullanıcı davranışını, etkilenen kaynak biçimini, kabul ölçütünü ve bugünkü davranışı belirle. Belirsiz gereksinimi icat etme; gerekiyorsa `[NEEDS USER DECISION]` olarak sun.
2. **Akışı izle.** İlgili `sources` → `models`/`geometry` → `placement`/`workspace` → `ui`/`svg` çağrılarını incele. Girdi sınırlarını ve mevcut testleri kontrol et. Değişiklik mimariyi, veri akışını, bağımlılığı veya kapsamı etkiliyorsa alternatifleri, teknik sonuçları ve öneriyi kullanıcıya sunup kararını bekle.
3. **Uygula.** Mevcut çalışma yollarını gözet. Yeni çekirdek kodunu `ui` bağımlılığına bağlama; kullanıcıya gösterilecek hata metnini arayüz sınırında tut. Yararlı tür ipuçları ve karmaşık geometri için kısa gerekçe kullan. Yeni bağımlılık veya büyük yeniden düzenleme ayrıca karar gerektirir.
4. **Doğrula.** Davranış değişikliğini anlamlı regresyon testiyle sınırla. İlgili durumda `python -m unittest discover -s tests -q`, `python -m tools.check_gui` ve `python assyst_marker_prototype.py --check` çalıştır. Dosya desteği değiştiyse ilgili örnek veya yeni onaylı örnekle doğrula. Gerçek kullanıcı/üretim kabulü ile otomatik testi karıştırma.
5. **İncele.** Farkı okuyup istemsiz kaynak, veri veya API değişikliği olup olmadığını; hata yollarını; performans üst sınırını; aynı bilginin belgelerde çelişip çelişmediğini kontrol et.
6. **Belgele ve açıkla.** Davranış veya destek sınırı değiştiyse `development_status.md` ve gerekirse `file_formats.md`/`architecture.md` güncelle. Onaylanmış mimari ya da politika kararını `technical_decisions.md` içine bağlam ve sonuçlarıyla kaydet. Kullanıcıya değişikliğin nedenini, ilgili veri akışını, doğrulamayı ve kalan sınırı somut kod bağlantılarıyla anlat.

Belgelerde uygulanmış davranış, kabul edilmiş gelecek kuralı ve öneri birbirinden ayrı yazılır. Güncellenmemiş veya kanıtlanmamış iddia `[VERIFICATION REQUIRED]`; olmayan işlev `[NOT YET IMPLEMENTED]` olarak işaretlenir. Özellikle kapsamı veya kabul ölçütü henüz belirlenmemiş yeni işleri tamamlanacak görev gibi yazma.
