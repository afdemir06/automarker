# Pastal · Varyant C v0.16

Windows üzerinde çalışan, DXF/RUL veya desteklenen DPE verilerinden kalıp konturları okuyup kumaş üzerinde yerleşim hazırlayan Tkinter prototipi. Sonuç görsel SVG olarak kaydedilebilir; üretim uygunluğu ve Assyst'e geri aktarım doğrulanmış değildir.

## Başlatma ve kontrol

Python 3.10 veya üstü ile Tkinter gerekir. Windows'ta `run_windows.bat` dosyasını çalıştırın. Proje kökünden şu komutlar da kullanılabilir:

```text
python assyst_marker_prototype.py
python assyst_marker_prototype.py --check
python -m unittest discover -s tests -q
python -m tools.check_gui
```

`requirements.txt` üçüncü taraf paket tanımlamaz. Uygulama başlangıçta `sample_data/` içindeki örnek DXF/RUL çiftini okur; hangi kalıpların kullanılacağı arayüzde seçilir.

## Kod ve belgeler

`assyst_marker_prototype.py` mevcut giriş ve içe aktarma adını korur. Uygulama kodu `pastal/` paketindedir: `sources/` dosya okuma, `geometry/` kontur hesapları, `placement/` yerleşim, `workspace/` kullanıcı düzeni, `svg/` referans ve görsel çıktı, `ui/` Tkinter etkileşimleri için kullanılır.

- [Proje bağlamı](PROJECT_CONTEXT.md): amaç, bileşenler ve temel veri akışları.
- [Mimari](docs/architecture.md): bileşen ilişkileri ve yerleşim mekanizması.
- [Geliştirme durumu](docs/development_status.md): uygulanmış işlevler ve doğrulama sınırları.
- [Dosya biçimleri](docs/file_formats.md): desteklenen DXF/RUL, DPE, PLT ve SVG yapıları.
- [Teknik kararlar](docs/technical_decisions.md): alınan kararlar ve gerekçeleri.
- [Geliştirme akışı](docs/development_workflow.md): uygulama, doğrulama ve belge güncelleme adımları.
- [Çalışma kuralları](AGENTS.md): bu depoda kod değiştirirken izlenecek talimatlar.
