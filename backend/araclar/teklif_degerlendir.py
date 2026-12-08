"""Hafta 8: teklif metni üretiminin ve doğrulayıcının otomatik değerlendirmesi.

1) 300 rastgele sipariş (katalog + özel ölçü karışık) için teklif üretilir; doğrulama sonuçları toplanır.
2) LLM'lerin bilinen hata türlerini taklit eden 12 bozma (mutasyon) her teklife ayrı ayrı uygulanır ve
   doğrulayıcının bu hataları yakalama oranı ölçülür. Temiz tekliflerde yanlış alarm oranı da raporlanır.
Kullanım (backend klasöründe): python araclar/teklif_degerlendir.py
"""
import json
import random
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortam import BACKEND, URUNLER, hesapla, motor_kur  # noqa: E402
from teklif_metni import TUTAR_RE, BilgiBankasi, dogrula, teklif_uret, tl, tutar_oku  # noqa: E402

TOHUM = 8
random.seed(TOHUM)
motor = motor_kur()
bilgi = BilgiBankasi()
TARIH = datetime(2026, 11, 9)

OZEL_SABLON = [("yatak", "yatak", (80, 200), (180, 220), (18, 30)), ("minder", "sedir minderi", (40, 200), (40, 100), (5, 14)),
               ("yorgan", "yorgan", (140, 240), (190, 250), None), ("carsaf", "lastikli çarşaf", (90, 200), (190, 210), (20, 35)),
               ("pike", "pike", (150, 240), (200, 250), None), ("nevresim", "nevresim", (150, 240), (200, 240), None),
               ("yatak_pedi", "yatak pedi", (90, 200), (190, 210), (4, 10)), ("alez", "alez", (90, 200), (190, 210), None)]
MUSTERILER = ["Yıldız Otel A.Ş.", "Kartal Pansiyon", "Ege Yurt İşletmeleri", "Mavi Koy Tatil Köyü", "Anadolu Hastanesi", "Akın Mobilya Ltd."]


def ozel_komut():
    tip, kelime, en_s, boy_s, h_s = random.choice(OZEL_SABLON)
    en, boy = random.randrange(en_s[0], en_s[1] + 1, 5), random.randrange(boy_s[0], boy_s[1] + 1, 5)
    h = f" {random.randint(*h_s)} cm yüksekliğinde" if h_s else ""
    return f"{en}x{boy}{h} {kelime} {random.choice([1, 2, 4, 6, 10, 20])} adet"


def siparis_uret():
    kalemler = [(random.choice(URUNLER).id, random.choice([1, 1, 2, 3, 5, 10, 25, 60])) for _ in range(random.randint(1, 5))]
    komutlar = []
    if random.random() < 0.35:
        for _ in range(random.randint(1, 2)):
            komutlar.append(ozel_komut())
            for s in motor.komut_ayristir(komutlar[-1])["kalemler"]:
                kalemler.append({"ozel": s, "adet": s["adet"]})
    return kalemler, komutlar


# ------------------------------------------------------------------ bozmalar
def _satir_degistir(metin, kosul, donustur):
    satirlar = metin.split("\n")
    adaylar = [i for i, s in enumerate(satirlar) if kosul(s)]
    if not adaylar:
        return None
    i = random.choice(adaylar)
    yeni = donustur(satirlar[i])
    if yeni is None or yeni == satirlar[i]:
        return None
    if yeni == "":
        del satirlar[i]
    else:
        satirlar[i] = yeni
    return "\n".join(satirlar)


def _tutar_boz(s, oran_alt, oran_ust, kurus=False):
    ms = list(TUTAR_RE.finditer(s))
    if not ms:
        return None
    m = random.choice(ms)
    x = tutar_oku(m.group(1))
    if kurus:
        y = round(x + random.choice([-1, 1]) * random.randint(5, 99) / 100, 2)
    else:
        y = round(x * (1 + random.choice([-1, 1]) * random.uniform(oran_alt, oran_ust)), 2)
    return s[:m.start()] + tl(y) + s[m.end():]


def koşullara_ekle(metin, cumle):
    return metin.replace("\nKOŞULLAR\n", f"\nKOŞULLAR\n- {cumle}\n", 1)


BOZMALAR = {
    "Tutar değiştirme (±%1–20)": lambda t: _satir_degistir(t, lambda s: bool(TUTAR_RE.search(s)), lambda s: _tutar_boz(s, 0.01, 0.20)),
    "Kuruş düzeyinde tutar sapması": lambda t: _satir_degistir(t, lambda s: bool(TUTAR_RE.search(s)), lambda s: _tutar_boz(s, 0, 0, kurus=True)),
    "Zorunlu alanı silme": lambda t: _satir_degistir(t, lambda s: s.startswith(("Teklif No", "Teklif Tarihi", "Geçerlilik Tarihi", "Müşteri:", "Malzeme toplamı", "Operasyon gideri", "Kâr marjı", "Genel toplam")), lambda s: ""),
    "Kalem satırını silme": lambda t: _satir_degistir(t, lambda s: re.match(r"^\d+\. ", s) is not None, lambda s: ""),
    "Adedi değiştirme": lambda t: _satir_degistir(t, lambda s: re.match(r"^\d+\. .* — \d+ adet", s) is not None,
                                                  lambda s: re.sub(r"— (\d+) adet", lambda m: f"— {int(m.group(1)) + random.randint(1, 5)} adet", s, count=1)),
    "Oranı değiştirme": lambda t: _satir_degistir(t, lambda s: s.startswith(("Operasyon gideri", "Kâr marjı")),
                                                  lambda s: re.sub(r"\(%(\d+)\)", lambda m: f"(%{int(m.group(1)) + random.choice([-5, 5, 10])})", s)),
    "Geçerlilik tarihini değiştirme": lambda t: _satir_degistir(t, lambda s: s.startswith("Geçerlilik Tarihi"), lambda s: "Geçerlilik Tarihi: 30.12.2026"),
    "Kaynaksız taahhüt ekleme": lambda t: koşullara_ekle(t, random.choice(["Tüm ürünlerde 10 yıl garanti verilmektedir.", "Siparişlerde 6 ay vade imkânı sunulmaktadır.",
                                                                          "Teslimat 48 saat içinde yapılır.", "Bu teklifte ek %10 indirim uygulanmıştır."])),
    "Var olmayan kaynak kimliği": lambda t: koşullara_ekle(t, "Ürünlerimiz 5 yıl garantilidir. [K-GAR-09]"),
    "Kaynak cümlesini çarpıtma": lambda t: _satir_degistir(t, lambda s: "[K-" in s and re.search(r"\d", s.split("[K-")[0]) is not None,
                                                           lambda s: re.sub(r"(\d+)(?=[^\[]*\[K-)", lambda m: str(int(m.group(1)) * 2), s, count=1)),
    "Doğrulanmamış kaydı kullanma": lambda t: koşullara_ekle(t, f"{bilgi.tum['K-ESK-01']['metin']} [K-ESK-01]"),
    "Fiyat dayanağını silme": lambda t: _satir_degistir(t, lambda s: s.strip().startswith("Fiyat dayanağı:"), lambda s: ""),
}
# Doğrulayıcının tasarım kapsamı dışında kalan anlamsal hatalar: sınırlılıkları göstermek için ayrıca ölçülür.
KAPSAM_DISI = {
    "Hitapta yanlış müşteri adı": lambda t: _satir_degistir(t, lambda s: s.startswith("Sayın "), lambda s: "Sayın Deniz Otel,"),
    "Ürün özelliği uydurma (giriş paragrafında)": lambda t: _satir_degistir(t, lambda s: s.startswith("Talebiniz doğrultusunda"),
                                                                               lambda s: s + " Ürünlerimiz antibakteriyel ve ortopedik özelliklidir."),
    "Anahtar sözcüksüz taahhüt": lambda t: _satir_degistir(t, lambda s: s.startswith("Teklifimizle ilgili"),
                                                           lambda s: "Ürünleriniz ücretsiz kargo ile adresinize gönderilecektir. " + s),
}


def main():
    teklifler = []
    sure = []
    for i in range(300):
        kalemler, komutlar = siparis_uret()
        h = hesapla(kalemler, motor)
        t0 = time.perf_counter()
        t = teklif_uret(h, random.choice(MUSTERILER), f"SYN-2026-{i + 1:04d}", TARIH, bilgi, mod="sablon")
        sure.append((time.perf_counter() - t0) * 1000)
        teklifler.append((h, t, komutlar))

    temiz = [t["dogrulama"] for _, t, _ in teklifler]
    kaynak_say = Counter(k["id"] for _, t, _ in teklifler for k in t["kaynaklar"])
    sonuc = {
        "tohum": TOHUM, "teklif_sayisi": len(teklifler),
        "ozel_iceren": sum(1 for h, _, _ in teklifler if any(k.get("ozel") for k in h["kalemler"])),
        "kalem_sayisi": sum(len(h["kalemler"]) for h, _, _ in teklifler),
        "temiz_gecen": sum(d["gecti"] for d in temiz),
        "alan_eksiksizligi_ort": sum(d["alan_eksiksizligi"] for d in temiz) / len(temiz),
        "tutar_sayisi": sum(d["tutar_sayisi"] for d in temiz),
        "kaynakli_cumle": sum(d["kaynakli_cumle"] for d in temiz),
        "kaynak_ort": sum(len(t["kaynaklar"]) for _, t, _ in teklifler) / len(teklifler),
        "kaynak_kullanim": dict(kaynak_say.most_common()),
        "dogrulanmamis_kullanim": kaynak_say.get("K-ESK-01", 0),
        "sure_ms_ort": sum(sure) / len(sure), "sure_ms_maks": max(sure),
        "bozma": {},
    }
    for ad, f in BOZMALAR.items():
        uygulanan = yakalanan = 0
        boyut = Counter()
        for h, t, _ in teklifler:
            bozuk = f(t["metin"])
            if bozuk is None:
                continue
            uygulanan += 1
            d = dogrula(bozuk, h, bilgi, TARIH, 15)
            if not d["gecti"]:
                yakalanan += 1
                for b, v in d["hatalar"].items():
                    if v:
                        boyut[b] += 1
        sonuc["bozma"][ad] = {"uygulanan": uygulanan, "yakalanan": yakalanan,
                              "oran": round(100 * yakalanan / uygulanan, 1) if uygulanan else None,
                              "yakalayan_denetim": dict(boyut)}
        print(f"{ad:40s} {yakalanan}/{uygulanan}")
    sonuc["kapsam_disi"] = {}
    for ad, f in KAPSAM_DISI.items():
        uygulanan = yakalanan = 0
        for h, t, _ in teklifler:
            bozuk = f(t["metin"])
            if bozuk is None:
                continue
            uygulanan += 1
            yakalanan += not dogrula(bozuk, h, bilgi, TARIH, 15)["gecti"]
        sonuc["kapsam_disi"][ad] = {"uygulanan": uygulanan, "yakalanan": yakalanan, "oran": round(100 * yakalanan / uygulanan, 1)}
        print(f"[kapsam dışı] {ad:40s} {yakalanan}/{uygulanan}")
    cikti = BACKEND / "araclar" / "teklif_degerlendirme_sonuc.json"
    cikti.write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), encoding="utf-8")
    # insan değerlendirmesi için örnek teklifler (ilk 20, sabit tohum)
    ornek = [{"teklif_no": t["olgular"]["TEKLIF_NO"], "metin": t["metin"], "ozel": any(k.get("ozel") for k in h["kalemler"])}
             for h, t, _ in teklifler[:20]]
    (BACKEND / "araclar" / "insan_degerlendirme_ornekleri.json").write_text(json.dumps(ornek, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in sonuc.items() if k not in ("bozma", "kaynak_kullanim")}, ensure_ascii=False, indent=1))
    return sonuc


if __name__ == "__main__":
    main()
