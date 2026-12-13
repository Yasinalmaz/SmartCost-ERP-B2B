# SmartCost ERP & B2B Portalı

Bambi Yatak 07.10.2026 tavsiye edilen perakende fiyat listeleri (yatak/baza/başlık/set + ev tekstili, 1.434 ürün-ebat satırı, 291 model) ile çalışan B2B sipariş ve teklif sistemi. **v3:** müşterinin istediği ölçüde yatak, minder, yorgan ve tekstil ürünü tasarlayabildiği, yapay zekâ destekli özel ölçü fiyatlama modülü.

## Çalıştırma

**1. Backend** (VS Code terminali, venv açık):
```powershell
cd backend
python -m uvicorn main:app --reload
```
API dokümantasyonu: http://127.0.0.1:8000/docs

**2. Arayüz** (ikinci terminal):
```powershell
cd syntax_mobile
flutter run -d chrome
```

## Demo hesaplar
| Rol | E-posta | Şifre |
|---|---|---|
| Yönetici | admin@smartcost.com | admin123 |
| Müşteri | satinalma@yildizotel.com | 123456 |
| Müşteri | info@egeyurt.com | 123456 |

## Ekranlar
**Müşteri portalı:** ürün kataloğu (kategori menüsü, arama, sıralama, ebat seçimi), Akıllı Sipariş (serbest metinden ürün/ebat/adet tanıma), sepet, iki aşamalı teklif → onay, PDF teklif, Siparişlerim.

**Yönetici paneli:** gösterge paneli (ciro, sipariş, ortalama sepet, kritik stok, kategori bazlı satış, en çok satanlar), sipariş yönetimi (durum: Onaylandı → Hazırlanıyor → Kargoda → Teslim Edildi / İptal; iptalde stok geri eklenir), ürün & stok yönetimi (fiyat/stok düzenleme, kritik stok filtresi).

## Özel Ölçü Tasarla (v3)
Müşteri komut yazar ya da formu doldurur: *"175x210 cm, 25 cm yüksekliğinde golden yatak"*, *"60x60x10 kadife minder 4 adet"*, *"220x240 kaz tüyü yorgan"*.

1. **Anlama** – ürün tipi, en/boy/yükseklik/çap (cm veya m), malzeme (kumaş, sünger, dolgu), katalog serisi ve adet metinden çıkarılır.
2. **Ölçüp biçme** – kumaş parçaları dikiş paylarıyla çıkarılır, 150/220/280 cm rulolara yerleştirilir (kesim planı), metraj ve fire hesaplanır; sünger hacmi, dolgu ağırlığı, fermuar ve dikiş uzunluğu bulunur.
3. **Fiyatlama**
   - *Katalog ölçek modeli (makine öğrenmesi):* `fiyat = e^(seri seviyesi) × boyut^β`; β, katalogdaki aynı serinin ebatlarından öğrenilir. Dışarıda bırakmalı doğrulamada ortalama hata ana kategorilerde %2–4. Standart dışı ölçüye %15 özel üretim farkı eklenir.
   - *Malzeme listesi (BOM):* katalogda karşılığı olmayan ürünler (minder, özel dolgulu yorgan, yastık) kumaş + sünger/dolgu + aksesuar + işçilikten fiyatlanır. Dolgu maliyetleri 21 standart ürüne göre kalibre edilmiştir (sapma %30,8 → %7,8).
   - Teklifte standart %15 operasyon ve %20 kâr uygulanır; PDF'te kesim planı ve fiyat gerekçesi yer alır.

Yönetici, **Özel Üretim** ekranından kumaş/sünger/dolgu birim maliyetlerini ve oranları değiştirebilir; modelin kategori bazlı başarımını görür.

Araçlar (backend klasöründe): `python araclar/ozel_komut_degerlendir.py 2026` (komut anlama doğruluğu), `python araclar/kalibrasyon.py` (dolgu maliyeti kalibrasyonu).

## Müşteri ve Personel Yönetimi (v3.4)
Yönetim panelinde iki yeni ekran:
- **Müşteriler:** kayıtlı müşteri sayısı, son 30 günde kayıt, sipariş veren müşteri ve toplam ciro kartları; her müşteri için sipariş sayısı, ciro, son sipariş ve hesap durumu. Hesap özeti penceresinde en çok alınan ürünler ve sipariş geçmişi. Müşteri hesabı askıya alınabilir (giriş yapamaz, siparişleri korunur).
- **Personel:** yönetim paneline erişebilen yöneticilerin listesi; yeni yönetici ekleme (geçici şifreyle), yetki kaldırma / yeniden verme. Kişi kendi hesabını pasifleştiremez, sistemde her zaman en az bir aktif yönetici kalır, pasifleştirilen hesabın açık oturumu hemen sonlanır.
- Uç noktalar: `GET /admin/musteriler`, `GET/PATCH /admin/musteriler/{id}`, `GET/POST /admin/personel`, `PATCH /admin/personel/{id}`.
- `kullanicilar` tablosuna `aktif` ve `kayit_tarihi` sütunları eklendi; eski veritabanı ilk açılışta veri kaybı olmadan güncellenir.

## E-posta Doğrulamalı Müşteri Kaydı (v3.3)
Kayıt iki adımlıdır: müşteri bilgilerini girer → backend 6 haneli kodu üretir ve EmailJS ile e-postaya gönderir → kod doğrulanınca hesap oluşur.
- Kod sunucuda üretilir ve yalnızca HMAC özeti saklanır (`kayit_dogrulamalari` tablosu); 10 dakika geçerli, en fazla 5 hatalı deneme, yeni kod için 60 sn bekleme.
- Uç noktalar: `POST /kayit/kod-gonder`, `POST /kayit/dogrula`, `GET /kayit/eposta-durumu`.
- EmailJS ayarları `backend/eposta_ayar.json` dosyasındadır (GitHub'a yüklenmez). Dosya doldurulmamışsa **demo modu**: kod backend terminaline yazılır.

## Ayrı Giriş Sayfaları (v3.2)
- **Müşteri portalı:** `http://localhost:5000/` – müşteri girişi ve kurumsal kayıt.
- **Yönetim paneli:** `http://localhost:5000/#/yonetim` – koyu temalı ayrı giriş sayfası; müşteri sayfasında bu adrese bağlantı yoktur.
- Sunucuda iki ayrı uç nokta vardır: `POST /giris/musteri` yalnızca müşteri, `POST /giris/yonetici` yalnızca yönetici hesabını kabul eder; yanlış sayfadan giriş 403 ile reddedilir.
- Yönetici girişinde art arda 5 hatalı denemede giriş 15 dakika kilitlenir (HTTP 423).

## Yapay Zekâ Destekli Teklif Metni (v3.1)
Maliyet dökümü, müşteriye gönderilecek teklif metnine dönüştürülür (`teklif_metni.py`):
- **Olgu tablosu:** metindeki her tutar, adet ve tarih maliyet motorundan gelir.
- **Bilgi bankası (RAG):** geçerlilik, KDV, ödeme, teslim, iade, garanti ve bakım koşulları `veri/bilgi_bankasi.json` dosyasındaki **doğrulanmış** kayıtlardan seçilir; her cümle kaynak kimliğiyle yazılır (ör. `[K-GEC-01]`). Kayıtlar örnek politikalardır, firma onayıyla güncellenmelidir.
- **İsteğe bağlı LLM:** `ANTHROPIC_API_KEY` tanımlıysa giriş/kapanış paragrafları dil modeline yazdırılır; modelin rakam yazması yasaktır, kural ihlalinde şablona dönülür.
- **Otomatik doğrulama:** alan eksiksizliği, sayısal tutarlılık, kaynak doğruluğu, açıklanabilirlik. Sonuç PDF'in son sayfasında görünür.

Uç noktalar: `POST /teklif-metni` (sepet için taslak), `GET /teklif-metni/{siparis_id}`, `GET /admin/bilgi-bankasi`.

Değerlendirme araçları: `python araclar/teklif_degerlendir.py` (300 teklif + hata enjeksiyonu), `python araclar/uctan_uca_ozel.py` (komuttan PDF'e uçtan uca test), `python araclar/insan_formu.py` (insan değerlendirme formu).

## Backend dosyaları
| Dosya | Görev |
|---|---|
| `database.py` | SQLite (`smartcost.db`): urunler, kullanicilar, teklif_arsivi, teklif_kalemleri, ozel_parametreler; CSV'den ilk yükleme, eski veritabanını otomatik günceller |
| `nlp.py` | Türkçe normalizasyon (`tr_kucuk`) + çoklu ürün/ebat/adet ayrıştırma motoru |
| `main.py` | FastAPI uç noktaları, %15 operasyon + %20 kâr hesabı, oturum, yönetici işlemleri |
| `ozel_olcu.py` | Özel ölçü motoru: komut ayrıştırma, kesim planı, ölçek modeli, malzeme listesi |
| `teklif_metni.py` | Teklif metni üretimi (olgu tablosu + bilgi bankası + isteğe bağlı LLM) ve doğrulama |
| `veri/bilgi_bankasi.json` | Teklifte kullanılabilecek doğrulanmış kurumsal bilgiler |
| `pdf_olustur.py` | FPDF2 ile SYN-2026-XXXX numaralı teklif PDF'i (özel üretim detaylarıyla) |
| `veri/urunler.csv` | Fiyat listelerinden çıkarılan ürün kataloğu (başlangıç stoku 50) |

Veritabanını sıfırlamak için: sunucuyu durdur, `backend/smartcost.db` dosyasını sil, tekrar başlat.
