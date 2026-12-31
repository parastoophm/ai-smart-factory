# Akıllı Fabrika Simülatörü

Otomobil koltuk mekanizması montaj hattının benzetimi. Python ile geliştirilmiş, Simülasyon dersi için hazırlanmış bir öğrenci projesidir.

**Canlı site:** https://ai-smart-factoryy.streamlit.app

## Projenin amacı

Makine arızası, hammadde eksikliği, kalite hataları, mola ve vardiya devri üretimi nasıl etkiliyor? Hangi iyileştirme daha çok ürün ve kâr sağlıyor? Simülatör bu soruları gerçek bir hatta dokunmadan denemek için kullanılır.

## Üretim hattı

Hammadde Kabul → Parça Hazırlama → Mekanik Montaj (darboğaz, 60 adet/saat) → Kalite Kontrol → Paketleme → Mamül Deposu

## Neler yapılabilir?

- Hattı saat saat veya otomatik çalıştırmak, hızı ve çalışma süresini seçmek
- Üretimi takip etmek: plan, üretilen, geride kalan, depo ve teslimat
- Çalışanları makine başında görmek, kimin boşta olduğunu izlemek
- Arıza, elektrik kesintisi, voltaj düşüklüğü, devamsızlık gibi sorunlar oluşturmak
- Vardiya devri ve molanın etkisini görmek
- Elektrik ve işçilik giderini izlemek
- Stok, satın alma, sevkiyat ve kalite kontrolü yönetmek
- Senaryoları tekrarlarla ve %95 güven aralığıyla karşılaştırmak
- Histogram ve uyum testleriyle girdi analizi yapmak

## Kurulum

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Masaüstü sürümü için: `python run.py` (web sürümündeki bazı yeni özellikler masaüstünde yoktur).

## Proje deneyleri

```bash
python proje_deneyleri.py
```

Beş senaryo 160 tekrarla çalıştırılır ve sonuçlar `proje_sonuclari.json` dosyasına yazılır.

| Senaryo | Sağlam adet/gün |
|---|---|
| S0 Mevcut durum | 705 |
| S1 Örtüşmeli vardiya devri | 729 |
| S2 Paralel montaj makinesi | 775 |
| S3 Ek bakım teknisyeni | 755 |
| S4 Örtüşmeli devir + teknisyen | 781 |

## Klasör yapısı

| Klasör / dosya | İçerik |
|---|---|
| `app/simulation` | Benzetim mantığı |
| `app/data` | Veri modelleri ve SQLite kayıtları |
| `app/web` | Streamlit arayüzü |
| `app/dashboard` | Masaüstü arayüzü |
| `tests` | Otomatik testler |

## Sınırlar

- Tüm veriler, süreler ve fiyatlar varsayımdır; gerçek bir fabrikadan alınmamıştır.
- Ana model saatlik adımlarla ilerler; parçaların tek tek kuyruğunu izlemez.
- Model gerçek sistem verisiyle geçerlenmemiştir.

## Kullanılan araçlar

Python, Streamlit, SimPy, Matplotlib, SciPy, SQLite. Geliştirme sırasında yapay zekâ desteğinden yararlanılmıştır.

## Geliştiren

Parastoo SHABANI
