"""Özel ölçü tasarım ve fiyatlama modülü.

Müşteri, istediği ölçülerde yatak, minder, yorgan veya tekstil ürünü için doğal dille komut verir:
    "175x210 cm, 25 cm yüksekliğinde golden yatak"
    "60x60x10 kadife minder 4 adet"
    "220x240 kaz tüyü yorgan"
Modül üç adımda çalışır:
  1) ANLAMA   - komut_ayristir(): ürün tipi, ölçüler (en/boy/yükseklik/çap), malzeme, model ve adet çıkarılır.
  2) ÖLÇÜP BİÇME - kesim_plani(): kumaş parçaları dikiş paylarıyla çıkarılır, rulo enlerine yerleştirilir,
                 metraj ve fire hesaplanır; sünger hacmi, dolgu ağırlığı, fermuar ve dikiş uzunluğu bulunur.
  3) FİYATLAMA - fiyatla(): iki yöntemden biri seçilir:
       a) Katalog ölçek modeli (makine öğrenmesi): katalogdaki aynı modelin farklı ebatlarından öğrenilen
          fiyat = e^a_model * alan^beta_kategori ilişkisiyle yeni ölçünün fiyatı tahmin edilir.
       b) Malzeme listesi (BOM): katalogda karşılığı olmayan ürünlerde (minder, özel dolgulu yorgan, yastık)
          kumaş + sünger/dolgu + aksesuar + işçilik maliyetleri toplanır.
     Sonuca özel üretim farkı eklenir; teklif aşamasında standart %15 operasyon ve %20 kâr uygulanır.
"""
from __future__ import annotations

import math
import re
import statistics as st
from collections import defaultdict

# ======================================================================= parametreler
# Yönetici panelinden değiştirilebilir. (anahtar, varsayılan, birim, grup, açıklama)
# Dolgu birim maliyetleri ve yastık dolgu yoğunluğu, katalogdaki 21 standart ebatlı yorgan/yastığa göre
# kalibre edilmiştir (kalibrasyon.py): malzeme listesi fiyatının katalogdan sapması %30,8 -> %7,8.
VARSAYILAN_PARAMETRELER = [
    ("ozel_uretim_farki", 15.0, "%", "Genel", "Standart dışı ölçüde üretim farkı (katalog modeliyle fiyatlanan ürünler)"),
    ("dikis_payi_cm", 1.5, "cm", "Genel", "Her kumaş parçasının her kenarına eklenen dikiş payı"),
    ("sunger_kesim_firesi", 8.0, "%", "Genel", "Sünger bloktan kesimde oluşan fire"),
    ("yukseklik_esnekligi", 0.6, "katsayı", "Genel", "Yatak/ped yüksekliği standarttan saptığında fiyatın değişim oranı"),
    ("kumas_pamuk", 90.0, "₺/m²", "Kumaş", "Pamuklu / penye kumaş"),
    ("kumas_mikrofiber", 55.0, "₺/m²", "Kumaş", "Mikrofiber kumaş"),
    ("kumas_saten", 120.0, "₺/m²", "Kumaş", "Saten kumaş"),
    ("kumas_kadife", 140.0, "₺/m²", "Kumaş", "Kadife döşemelik kumaş"),
    ("kumas_keten", 130.0, "₺/m²", "Kumaş", "Keten kumaş"),
    ("kumas_jakar", 110.0, "₺/m²", "Kumaş", "Yatak kılıfı jakar kumaşı"),
    ("kumas_su_gecirmez", 100.0, "₺/m²", "Kumaş", "Sıvı geçirmez alez kumaşı"),
    ("sunger_standart", 3500.0, "₺/m³", "Sünger", "Standart sünger (DNS 25-28)"),
    ("sunger_yuksek_yogunluk", 5500.0, "₺/m³", "Sünger", "Yüksek yoğunluklu / ortopedik sünger (DNS 35)"),
    ("sunger_visco", 12000.0, "₺/m³", "Sünger", "Visco (hafızalı) sünger"),
    ("sunger_lateks", 20000.0, "₺/m³", "Sünger", "Doğal lateks"),
    ("dolgu_mikrofiber", 280.0, "₺/kg", "Dolgu", "Mikrofiber / silikon elyaf dolgu"),
    ("dolgu_elyaf", 120.0, "₺/kg", "Dolgu", "Standart elyaf dolgu"),
    ("dolgu_pamuk", 520.0, "₺/kg", "Dolgu", "Pamuk dolgu"),
    ("dolgu_yun", 640.0, "₺/kg", "Dolgu", "Yün dolgu"),
    ("dolgu_bambu", 850.0, "₺/kg", "Dolgu", "Bambu lifi dolgu"),
    ("dolgu_kapok", 1510.0, "₺/kg", "Dolgu", "Kapok dolgu"),
    ("dolgu_kaz_tuyu", 1150.0, "₺/kg", "Dolgu", "Kaz tüyü dolgu"),
    ("gramaj_mikrofiber", 0.40, "kg/m²", "Dolgu gramajı", "Yorgan dolgu gramajı – mikrofiber"),
    ("gramaj_elyaf", 0.40, "kg/m²", "Dolgu gramajı", "Yorgan dolgu gramajı – elyaf"),
    ("gramaj_pamuk", 1.20, "kg/m²", "Dolgu gramajı", "Yorgan dolgu gramajı – pamuk"),
    ("gramaj_yun", 1.00, "kg/m²", "Dolgu gramajı", "Yorgan dolgu gramajı – yün"),
    ("gramaj_bambu", 0.60, "kg/m²", "Dolgu gramajı", "Yorgan dolgu gramajı – bambu"),
    ("gramaj_kapok", 0.50, "kg/m²", "Dolgu gramajı", "Yorgan dolgu gramajı – kapok"),
    ("gramaj_kaz_tuyu", 0.45, "kg/m²", "Dolgu gramajı", "Yorgan dolgu gramajı – kaz tüyü"),
    ("yastik_dolgu_kg_m2", 3.4, "kg/m²", "Dolgu gramajı", "Yastık dolgusu (yüzey alanı başına)"),
    ("iscilik_hazirlik", 60.0, "₺/adet", "İşçilik", "Kesim ve hazırlık (ürün başına sabit)"),
    ("iscilik_dikis", 6.0, "₺/m", "İşçilik", "Dikiş işçiliği (dikiş metresi başına)"),
    ("iscilik_kapitone", 25.0, "₺/m²", "İşçilik", "Yorgan kapitone dikişi"),
    ("fermuar", 25.0, "₺/m", "İşçilik", "Gizli fermuar"),
]
RULO_ENLERI = [150, 220, 280]

# ======================================================================= ürün tipleri
# Standart kişilik ölçüleri (cm) – katalogda "TK/ÇK/BATTAL" olarak listelenen ürünlerin ölçüye çevrilmesi
KISILIK_OLCULERI = {
    "YORGAN": {"TEK KISILIK": (155, 215), "CIFT KISILIK": (195, 215), "BATTAL": (215, 235)},
    "UYKU SETI": {"TEK KISILIK": (155, 215), "CIFT KISILIK": (195, 215), "BATTAL": (215, 235)},
    "NEVRESIM": {"TEK KISILIK": (160, 220), "CIFT KISILIK": (200, 220), "BATTAL": (220, 240)},
    "PIKE": {"TEK KISILIK": (160, 220), "CIFT KISILIK": (200, 220), "BATTAL": (220, 240)},
    "YATAK ORTUSU": {"TEK KISILIK": (160, 220), "CIFT KISILIK": (200, 220), "BATTAL": (220, 240)},
}

TIPLER = {
    # anahtar: ad, katalog kategorisi, ölçü sınırları (en, boy, yükseklik), standart yükseklik, varsayılan malzemeler
    "yatak": dict(ad="Yatak", kategori="YATAK", sinir=((60, 220), (120, 240), (10, 40)), std_h=25, kumas="jakar", sunger="standart"),
    "yatak_pedi": dict(ad="Yatak Pedi (Topper)", kategori="YATAK PEDI", sinir=((60, 220), (120, 240), (3, 12)), std_h=6, kumas="jakar", sunger="visco"),
    "bebek_yatagi": dict(ad="Bebek Yatağı", kategori="BEBEK YATAGI", sinir=((40, 100), (80, 160), (5, 20)), std_h=10, kumas="pamuk", sunger="standart"),
    "baza": dict(ad="Baza", kategori="BAZA", sinir=((60, 220), (120, 240), None), std_h=None),
    "baslik": dict(ad="Başlık", kategori="BASLIK", sinir=((60, 240), None, None), std_h=None),
    "yorgan": dict(ad="Yorgan", kategori="YORGAN", sinir=((90, 280), (130, 280), None), std_h=None, kumas="pamuk", dolgu="mikrofiber"),
    "nevresim": dict(ad="Nevresim (yorgan kılıfı)", kategori="NEVRESIM", sinir=((90, 280), (130, 280), None), std_h=None, kumas="pamuk"),
    "carsaf": dict(ad="Lastikli Çarşaf", kategori="CARSAF", sinir=((60, 220), (120, 240), (10, 40)), std_h=25, kumas="pamuk"),
    "alez": dict(ad="Alez", kategori="ALEZ", sinir=((60, 220), (120, 240), (10, 40)), std_h=25, kumas="su_gecirmez"),
    "pike": dict(ad="Pike", kategori="PIKE", sinir=((90, 280), (130, 280), None), std_h=None, kumas="pamuk"),
    "battaniye": dict(ad="Battaniye", kategori="BATTANIYE", sinir=((70, 280), (100, 280), None), std_h=None, kumas="mikrofiber"),
    "minder": dict(ad="Minder", kategori=None, sinir=((20, 250), (20, 250), (2, 30)), std_h=8, kumas="pamuk", sunger="standart"),
    "yastik": dict(ad="Yastık", kategori=None, sinir=((30, 100), (30, 120), None), std_h=None, kumas="pamuk", dolgu="mikrofiber"),
}

# Müşteri kelimeleri -> tip (uzun ifadeler önce denenir)
TIP_KELIMELERI = [
    (r"yatak pedi|topper|\bped\b(?!\s+alez)", "yatak_pedi"),           # "ped alez" bir alezdir
    (r"bebek yatag\w*|\bbebe\w*\b[^,;]{0,30}\b(yatak|yatag)\w*|\b(yatak|yatag)\w*\s+bebe\w*", "bebek_yatagi"),
    (r"yatak ortusu", None),
    (r"yastik kilif\w*", None),
    (r"\bminder\w*|\boturak\w*|\bsedir\w*|\bpuf minder\w*", "minder"),
    (r"\bbaza\w*", "baza"),
    (r"\bbaslik\w*", "baslik"),
    (r"\byorgan\w*", "yorgan"),
    (r"\bnevresim\w*", "nevresim"),
    (r"\bcarsaf\w*", "carsaf"),
    (r"\balez\w*", "alez"),
    (r"\bpike\w*", "pike"),
    (r"\bbattaniye\w*", "battaniye"),
    (r"\byastik\w*", "yastik"),
    (r"\byatag\w*|\byatak\w*", "yatak"),
]

KUMAS_KELIMELERI = [
    (r"su gecirmez|sivi gecirmez", "su_gecirmez"), (r"kadife", "kadife"), (r"keten", "keten"),
    (r"saten", "saten"), (r"jakar", "jakar"), (r"mikro ?fiber|micro ?fiber", "mikrofiber"),
    (r"pamuk\w*|penye|koton", "pamuk"),
]
DOLGU_KELIMELERI = [
    (r"kaz tuy\w*|\bkaz\b|tuy dolgu|kus tuyu", "kaz_tuyu"), (r"\byun\w*", "yun"), (r"bambu", "bambu"),
    (r"kapok", "kapok"), (r"mikro ?fiber|micro ?fiber|silikon", "mikrofiber"), (r"elyaf", "elyaf"),
    (r"pamuk\w*", "pamuk"),
]
SUNGER_KELIMELERI = [
    (r"visco|visko|hafizali", "visco"), (r"lateks|latex", "lateks"),
    (r"yuksek yogunluk\w*|ortopedik|\bsert\b|dns ?3[2-9]", "yuksek_yogunluk"), (r"sunger|standart", "standart"),
]
MALZEME_ADLARI = {
    "pamuk": "Pamuklu", "mikrofiber": "Mikrofiber", "saten": "Saten", "kadife": "Kadife", "keten": "Keten",
    "jakar": "Jakar", "su_gecirmez": "Sıvı geçirmez", "standart": "Standart sünger", "yuksek_yogunluk": "Yüksek yoğunluklu sünger",
    "visco": "Visco", "lateks": "Lateks", "elyaf": "Elyaf", "yun": "Yün", "bambu": "Bambu", "kapok": "Kapok", "kaz_tuyu": "Kaz tüyü",
}
# Katalogdaki yorgan modelleri -> dolgu (dolgu belirtilince doğru modeli seçmek için)
YORGAN_DOLGU_MODEL = {"yun": "YORGAN (YUN)", "bambu": "YORGAN (BAMBU)", "kapok": "YORGAN (KAPOK)",
                      "mikrofiber": "YORGAN (MICROFIBER)", "pamuk": "YORGAN (PAMUK)"}

_TR = str.maketrans({"I": "ı", "İ": "i"})
_ASCII = str.maketrans("çğıöşüâî", "cgiosuai")


def _norm(metin: str) -> str:
    m = metin.translate(_TR).lower().translate(_ASCII)
    m = re.sub(r"(\d),(\d)", r"\1.\2", m)                 # 1,75 -> 1.75
    # "90x210 x3" / "40*40 x1": ölçüden boşlukla ayrılmış ve bitişik yazılmış "xN" adettir, yükseklik değil
    m = re.sub(r"(?<=\d)[ \t]+[x×*](\d{1,3})\b(?![ \t]*(?:cm|mm|[x×*]))", r" qadet\1 ", m)
    m = re.sub(r"(?<=\d)[ \t]*[x×*][ \t]*(\d{1,3})[ \t]+(?:adet|tane|ad)\b", r" qadet\1 ", m)   # "160x200x3 adet"
    m = re.sub(r"(\d)[ \t]*[x×*][ \t]*(?=\d)", r"\1x", m)   # 175 X 210 -> 175x210
    m = re.sub(r"(\d)\s*['’]\s*(?:y?[ea])\b", r"\1 e", m)   # 175'e 210 -> 175 e 210
    m = re.sub(r"[^a-z0-9x.+/,;\n ]", " ", m)            # kalem ayırıcıları (, ; satır sonu) korunur
    m = re.sub(r"[ \t]+", " ", m)
    return re.sub(r" *\n *", "\n", m).strip()


def _model_kelimeleri(model: str) -> set[str]:
    genel = {"s", "set", "seti", "baza", "baslik", "yatak", "tkm", "tk", "ck", "bt", "battal", "yorgan", "nevresim",
             "pike", "alez", "carsaf", "battaniye", "fitted", "pmk", "uyku"}
    k = _norm(model).replace("(", " ").replace(")", " ").split()
    return {x for x in k if x not in genel and not re.fullmatch(r"[\dx.]+", x)}


# ======================================================================= 1) ölçek modeli (ML)
class OlcekModeli:
    """log(fiyat) = a_model + beta_kategori * log(boyut)

    boyut = alan (m²); başlıklarda genişlik (cm). beta, aynı modelin farklı ebatlarından (model içi)
    havuzlanmış en küçük kareler ile öğrenilir; a_model her modelin kendi fiyat seviyesidir.
    Doğrulama: her ebat sırayla dışarıda bırakılıp diğerlerinden tahmin edilir (LOO-MAPE).
    """

    def __init__(self, urunler):
        self.modeller: dict[tuple, list] = defaultdict(list)     # (kategori, model) -> [(boyut, fiyat, en, boy, urun)]
        for u in urunler:
            olcu = self.urun_olcusu(u.kategori, u.ebat)
            if olcu is None:
                continue
            en, boy = olcu
            boyut = en if u.kategori == "BASLIK" else en * boy / 1e4
            self.modeller[(u.kategori, u.model)].append((boyut, u.gecerli_fiyat, en, boy, u))
        self.beta, self.seviye, self.hata = {}, {}, {}
        kat_modeller = defaultdict(list)
        for anahtar, v in self.modeller.items():
            if len({b for b, *_ in v}) >= 2:
                kat_modeller[anahtar[0]].append(v)
        for kat, liste in kat_modeller.items():
            self.beta[kat] = self._beta(liste)
        for (kat, model), v in self.modeller.items():
            if kat in self.beta:
                b = self.beta[kat]
                self.seviye[(kat, model)] = st.mean(math.log(p) - b * math.log(x) for x, p, *_ in v)
        for kat, liste in kat_modeller.items():
            self.hata[kat] = self._loo(liste, self.beta[kat])

    @staticmethod
    def urun_olcusu(kategori, ebat):
        m = re.fullmatch(r"(\d+)x(\d+)", ebat or "")
        if m:
            return int(m[1]), int(m[2])
        if kategori == "BASLIK" and re.fullmatch(r"\d+", ebat or ""):
            return int(ebat), None
        if ebat in KISILIK_OLCULERI.get(kategori, {}):
            return KISILIK_OLCULERI[kategori][ebat]
        return None

    @staticmethod
    def _beta(liste):
        pay = payda = 0.0
        for v in liste:
            lx = [math.log(x) for x, *_ in v]
            lp = [math.log(p) for _, p, *_ in v]
            mx, mp = st.mean(lx), st.mean(lp)
            pay += sum((a - mx) * (b - mp) for a, b in zip(lx, lp))
            payda += sum((a - mx) ** 2 for a in lx)
        return pay / payda if payda else 0.0

    @staticmethod
    def _loo(liste, b):
        hatalar = []
        for v in liste:
            for i, (x, p, *_) in enumerate(v):
                diger = [w for j, w in enumerate(v) if j != i]
                a = st.mean(math.log(q) - b * math.log(y) for y, q, *_ in diger)
                hatalar.append(abs(math.exp(a + b * math.log(x)) - p) / p)
        return round(100 * st.mean(hatalar), 2) if hatalar else None

    def kategori_modelleri(self, kategori):
        return sorted(m for (k, m) in self.seviye if k == kategori)

    def varsayilan_model(self, kategori):
        """Model belirtilmezse kategorinin orta segment (medyan seviye) modeli."""
        aday = sorted(((s, m) for (k, m), s in self.seviye.items() if k == kategori))
        return aday[len(aday) // 2][1] if aday else None

    def tahmin(self, kategori, model, boyut):
        b = self.beta[kategori]
        return math.exp(self.seviye[(kategori, model)] + b * math.log(boyut))

    def ozet(self):
        return [{"kategori": k, "beta": round(self.beta[k], 3), "model_sayisi": len(self.kategori_modelleri(k)),
                 "loo_mape": self.hata[k]} for k in sorted(self.beta, key=lambda k: -len(self.kategori_modelleri(k)))]


# ======================================================================= 2) kesim planı (ölçüp biçme)
def kesim_plani(parcalar, rulo_enleri=RULO_ENLERI, dikis=1.5):
    """Kumaş parçalarını (ad, en, boy, adet) rulo enine raf (shelf) yöntemiyle yerleştirir.

    Her rulo eni için gereken uzunluk hesaplanır, en az kumaş alanı harcayan rulo seçilir.
    Ruloya sığmayan geniş parçalar şeritlere bölünüp ek dikişle birleştirilir.
    """
    tum = []
    for ad, en, boy, adet in parcalar:
        for _ in range(adet):
            tum.append((ad, en + 2 * dikis, boy + 2 * dikis))
    net_alan = sum(e * b for _, e, b in tum) / 1e4
    en_iyi = None
    for rulo in rulo_enleri:
        for strateji in ("uzun_kenar_boy", "uzun_kenar_en"):
            yer, ekler = [], 0
            for ad, e, b in tum:
                # yön seçimi
                a, c = (min(e, b), max(e, b)) if strateji == "uzun_kenar_boy" else (max(e, b), min(e, b))
                if a > rulo and c <= rulo:
                    a, c = c, a
                if a > rulo:                       # iki yönde de sığmıyor -> şeritlere böl
                    sayi = math.ceil(a / (rulo - 2 * dikis))
                    ekler += sayi - 1
                    parca_en = a / sayi + 2 * dikis
                    yer += [(f"{ad} (şerit {i + 1}/{sayi})", min(parca_en, rulo), c) for i in range(sayi)]
                else:
                    yer.append((ad, a, c))
            # raf yerleşimi: boya göre azalan
            yer.sort(key=lambda t: -t[2])
            raflar, konum = [], []
            for ad, a, c in yer:
                for r in raflar:
                    if r["dolu"] + a <= rulo + 1e-9 and c <= r["h"]:
                        konum.append({"ad": ad, "x": r["dolu"], "y": r["y"], "en": a, "boy": c})
                        r["dolu"] += a
                        break
                else:
                    y = sum(r["h"] for r in raflar)
                    raflar.append({"y": y, "h": c, "dolu": a})
                    konum.append({"ad": ad, "x": 0.0, "y": y, "en": a, "boy": c})
            uzunluk = sum(r["h"] for r in raflar)
            harcanan = rulo * uzunluk / 1e4
            if en_iyi is None or harcanan < en_iyi["harcanan_alan_m2"] - 1e-9:
                en_iyi = {"rulo_eni_cm": rulo, "uzunluk_m": round(uzunluk / 100, 2), "harcanan_alan_m2": round(harcanan, 3),
                          "net_alan_m2": round(net_alan, 3), "fire_yuzde": round(100 * (1 - net_alan / harcanan), 1) if harcanan else 0,
                          "ek_dikis": ekler, "parca_sayisi": len(konum), "yerlesim": konum}
    return en_iyi


def _parcalar(tip, en, boy, h, sekil):
    """Ürün tipine göre kesilecek kumaş parçaları (cm)."""
    if tip in ("yatak", "yatak_pedi", "bebek_yatagi", "minder"):
        if sekil == "yuvarlak":
            cevre = math.pi * en
            return [("Üst panel", en, en, 1), ("Alt panel", en, en, 1), ("Kenar şeridi", cevre, h, 1)]
        return [("Üst panel", en, boy, 1), ("Alt panel", en, boy, 1),
                ("Uzun kenar şeridi", boy, h, 2), ("Kısa kenar şeridi", en, h, 2)]
    if tip in ("yorgan", "nevresim"):
        return [("Ön yüz", en, boy, 1), ("Arka yüz", en, boy, 1)]
    if tip == "carsaf":
        etek = (h or 25) + 8
        return [("Lastikli çarşaf", en + 2 * etek, boy + 2 * etek, 1)]
    if tip == "alez":
        etek = (h or 25) + 8
        return [("Alez yüzeyi", en, boy, 1), ("Etek", 2 * (en + boy), etek, 1)]
    if tip in ("pike", "battaniye"):
        return [("Gövde", en, boy, 1)]
    if tip == "yastik":
        return [("Ön yüz", en, boy, 1), ("Arka yüz", en, boy, 1)]
    return []


# ======================================================================= 3) komut ayrıştırma (anlama)
def _ilk(desenler, metin):
    for desen, deger in desenler:
        if re.search(desen, metin):
            return deger
    return None


def _sayi(s):
    return float(s)


def olculeri_bul(n: str):
    """Normalleştirilmiş metinden en, boy, yükseklik, çap ve şekil çıkarır."""
    en = boy = h = None
    sekil = "dikdortgen"
    kalan = n
    metre = bool(re.search(r"\b(metre|mt)\b|\d\s*m\b", n))

    m = re.search(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)", kalan)
    if m:
        en, boy, h = _sayi(m[1]), _sayi(m[2]), _sayi(m[3])
        kalan = kalan.replace(m[0], " ")
    else:
        m = re.search(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)", kalan) or re.search(r"\b(\d{2,3}(?:\.\d+)?) e (\d{2,3}(?:\.\d+)?)\b", kalan)
        if m:
            en, boy = _sayi(m[1]), _sayi(m[2])
            kalan = kalan.replace(m[0], " ")
    # "eni 175 boyu 210" / "175 cm eninde"
    # "eni 175" biçimi "175 eninde" biçimine göre önceliklidir
    if en is None:
        a = re.search(r"\beni?\s*:?\s*(\d+(?:\.\d+)?)", kalan) or re.search(r"\b(\d{2,3}(?:\.\d+)?)\s*(?:cm)?\s*enin\w*", kalan)
        if a:
            en = _sayi(a[1])
            kalan = kalan.replace(a[0], " ")
    if boy is None:
        a = re.search(r"\bboyu?\s*:?\s*(\d+(?:\.\d+)?)", kalan) or re.search(r"\b(\d{2,3}(?:\.\d+)?)\s*(?:cm)?\s*boy\w*", kalan)
        if a:
            boy = _sayi(a[1])
            kalan = kalan.replace(a[0], " ")
    # çap -> yuvarlak
    c = re.search(r"\bcapi?\s*:?\s*(\d+(?:\.\d+)?)", kalan) or re.search(r"\b(\d+(?:\.\d+)?)\s*(?:cm)?\s*cap\w*", kalan)
    if c:
        en = boy = _sayi(c[1])
        sekil = "yuvarlak"
        kalan = kalan.replace(c[0], " ")
    if re.search(r"yuvarlak|daire", n):
        sekil = "yuvarlak"
    # yükseklik / kalınlık
    if h is None:
        y = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:cm)?\s*(?:kalinlig\w*|kalin\w*|yuksekli\w*|yukseklig\w*|derinlig\w*)"
                      r"|(?:kalinlig\w*|kalinlik|yuksekli\w*|yukseklik)\s*(\d+(?:\.\d+)?)", kalan)
        if y:
            h = _sayi(y[1] or y[2])
            kalan = kalan.replace(y[0], " ")
    # tek sayı (başlık genişliği, kare minder vb.)
    tek = None
    if en is None:
        t = re.search(r"\b(\d{2,3})\s*(?:cm|luk|lik)\b", kalan)
        if t:
            tek = _sayi(t[1])
            kalan = kalan.replace(t[0], " ")
    # metre ile yazılmışsa santime çevir
    def cm(v):
        return None if v is None else round(v * 100 if (metre or v < 5) else v, 1)
    return cm(en), cm(boy), (None if h is None else (h * 100 if h < 0.5 else h)), sekil, cm(tek), kalan


def _adet_bul(kalan: str):
    a = (re.search(r"\bqadet(\d+)\b", kalan) or re.search(r"\b(\d+)\s*(?:adet|tane|ad|tn)\b", kalan)
         or re.search(r"\bx\s*(\d+)\b", kalan))
    return int(a[1]) if a else 1


def _parcalara_bol(n: str):
    """Kalemlere böler; ürün tipi içermeyen parçaları (ör. 'kadife kumaş', '10 cm kalınlığında') önceki kaleme ekler."""
    parcalar = [p.strip() for p in re.split(r"\s*(?:;|\n| ve | ile | bir de |\.\s)\s*|,\s*", " " + n + " ") if p.strip()]
    kalemler = []
    for p in parcalar:
        tip_var = any(t and re.search(d, p) for d, t in TIP_KELIMELERI)
        if tip_var or not kalemler:
            kalemler.append(p)
        else:
            kalemler[-1] += " " + p
    # tipsiz ilk parça varsa sonrakine birleştir
    if len(kalemler) > 1 and not any(t and re.search(d, kalemler[0]) for d, t in TIP_KELIMELERI):
        kalemler[1] = kalemler[0] + " " + kalemler[1]
        kalemler = kalemler[1:]
    return kalemler


class OzelOlcuMotoru:
    def __init__(self, urunler, parametreler: dict):
        self.urunler = list(urunler)
        self.model = OlcekModeli(self.urunler)
        self.p = parametreler
        self._model_kelime = {(k, m): _model_kelimeleri(m) for (k, m) in self.model.seviye}

    # ------------------------------------------------------------ anlama
    def komut_ayristir(self, metin: str) -> dict:
        n = _norm(metin)
        kalemler, anlasilmayan = [], []
        for parca in _parcalara_bol(n):
            spec = self._parca_coz(parca)
            if spec:
                kalemler.append(spec)
            elif re.search(r"[a-z]{3,}", parca):
                anlasilmayan.append(parca)
        return {"kalemler": kalemler, "anlasilmayan": anlasilmayan}

    def _parca_coz(self, parca: str):
        tip = None
        for desen, t in TIP_KELIMELERI:
            if re.search(desen, parca):
                tip = t
                break
        if tip is None:
            return None
        en, boy, h, sekil, tek, kalan = olculeri_bul(parca)
        if tip == "baslik" and en is None:
            en = tek
        if h is None and TIPLER[tip]["sinir"][2] is not None:
            y = re.search(r"\b(\d{1,2}(?:\.\d)?)\s*cm\b", kalan)     # "135x190 8 cm"
            if y:
                h = float(y[1])
                kalan = kalan.replace(y[0], " ", 1)
        elif en is None and tek is not None and tip == "minder":
            en = boy = tek                                      # "50 cm kare minder"
        if en is None:                                          # "çift kişilik yorgan", "battal nevresim"
            standart = KISILIK_OLCULERI.get(TIPLER[tip]["kategori"] or "", {})
            for desen, sinif in ((r"\b(cift|iki)\s*kisilik\b|\bck\b", "CIFT KISILIK"),
                                 (r"\b(tek)\s*kisilik\b|\btk\b", "TEK KISILIK"),
                                 (r"\bbattal\b|\bbt\b", "BATTAL")):
                if sinif in standart and re.search(desen, parca):
                    en, boy = map(float, standart[sinif])
                    break
        spec = {"tip": tip, "en_cm": en, "boy_cm": boy, "yukseklik_cm": h, "sekil": sekil,
                "kumas": None, "dolgu": None, "sunger": None, "model": None, "adet": _adet_bul(kalan), "kaynak_metin": parca}
        t = TIPLER[tip]
        if "dolgu" in t:
            spec["dolgu"] = _ilk(DOLGU_KELIMELERI, parca)
            kumas_metni = re.sub(r"pamuk\w*", "", parca) if spec["dolgu"] == "pamuk" else parca
            spec["kumas"] = _ilk(KUMAS_KELIMELERI, kumas_metni)
        else:
            spec["kumas"] = _ilk(KUMAS_KELIMELERI, parca)
        if "sunger" in t:
            spec["sunger"] = _ilk(SUNGER_KELIMELERI, parca)
        # katalog modeli (ör. "golden", "blacksand", "yün yorgan")
        if t["kategori"] and t["kategori"] in self.model.beta:
            kelimeler = set(parca.split())
            en_iyi, puan = None, 0
            for (k, m), mk in self._model_kelime.items():
                if k != t["kategori"] or not mk:
                    continue
                ortak = len(mk & kelimeler)
                if ortak:
                    s = ortak + ortak / len(mk)
                    if s > puan:
                        en_iyi, puan = m, s
            if tip == "yorgan" and spec["dolgu"] and en_iyi is None:   # seri adı verilmediyse dolgu seriyi belirler
                en_iyi = YORGAN_DOLGU_MODEL.get(spec["dolgu"])  # dolgu modeli belirler; katalogda yoksa malzeme listesi
            spec["model"] = en_iyi
        return spec

    # ------------------------------------------------------------ doğrulama
    def dogrula(self, spec: dict) -> list[str]:
        t = TIPLER.get(spec.get("tip"))
        if not t:
            return ["Ürün tipi tanınmadı."]
        hatalar = []
        adlar = ("en", "boy", "yükseklik")
        degerler = (spec.get("en_cm"), spec.get("boy_cm"), spec.get("yukseklik_cm"))
        for i, sinir in enumerate(t["sinir"]):
            if sinir is None:
                continue
            v = degerler[i]
            if v is None:
                if i == 2:
                    continue                                    # yükseklik verilmezse standart kullanılır
                if i == 1 and spec.get("sekil") == "yuvarlak":
                    continue
                hatalar.append(f"{t['ad']} için {adlar[i]} ölçüsü gerekli.")
            elif not (sinir[0] <= v <= sinir[1]):
                hatalar.append(f"{t['ad']} {adlar[i]} ölçüsü {sinir[0]}–{sinir[1]} cm arasında olmalı (verilen: {v:g} cm).")
        if not (1 <= int(spec.get("adet") or 1) <= 500):
            hatalar.append("Adet 1–500 arasında olmalı.")
        return hatalar

    # ------------------------------------------------------------ fiyatlama
    def fiyatla(self, spec: dict) -> dict:
        spec = dict(spec)
        tip = spec["tip"]
        t = TIPLER[tip]
        hatalar = self.dogrula(spec)
        if hatalar:
            return {"spec": spec, "gecerli": False, "hatalar": hatalar}
        en = float(spec["en_cm"])
        boy = float(spec.get("boy_cm") or en)
        if tip == "baslik":
            boy = None
        h = spec.get("yukseklik_cm") or t.get("std_h")
        sekil = spec.get("sekil") or "dikdortgen"
        for alan_adi in ("kumas", "sunger", "dolgu"):
            if alan_adi in t and not spec.get(alan_adi):
                spec[alan_adi] = t[alan_adi]
        spec["yukseklik_cm"] = h
        uyarilar = []

        # ölçüm
        if tip == "baslik":
            olcum = {"genislik_cm": en}
        else:
            alan = (math.pi * (en / 2) ** 2 if sekil == "yuvarlak" else en * boy) / 1e4
            cevre = (math.pi * en if sekil == "yuvarlak" else 2 * (en + boy)) / 100
            olcum = {"alan_m2": round(alan, 3), "cevre_m": round(cevre, 2)}
            if h and tip in ("yatak", "yatak_pedi", "bebek_yatagi", "minder"):
                olcum["hacim_m3"] = round(alan * h / 100, 4)

        # kesim planı
        parcalar = _parcalar(tip, en, boy, h, sekil) if boy else []
        plan = kesim_plani(parcalar, dikis=self.p["dikis_payi_cm"]) if parcalar else None
        if plan:
            plan["kumas"] = spec.get("kumas")

        # yöntem seçimi
        kategori = t["kategori"]
        if tip == "yorgan" and not spec.get("model") and spec.get("dolgu") in YORGAN_DOLGU_MODEL:
            spec["model"] = YORGAN_DOLGU_MODEL[spec["dolgu"]]
        model = spec.get("model")
        katalog_uygun = kategori in self.model.beta and (model is None or (kategori, model) in self.model.seviye)
        if tip == "yorgan" and spec.get("dolgu") and spec["dolgu"] not in YORGAN_DOLGU_MODEL:
            katalog_uygun = False
        if katalog_uygun:
            sonuc = self._katalog_fiyati(spec, kategori, model, en, boy, h, uyarilar)
        else:
            sonuc = self._bom_fiyati(spec, tip, en, boy, h, sekil, olcum, plan, uyarilar)

        # malzeme ihtiyaç listesi (katalog yönteminde maliyet dökümü olarak bilgi amaçlı, BOM yönteminde fiyatın kendisi)
        if sonuc["yontem"] == "katalog_olcek":
            sonuc["malzeme_listesi"] = (self._bom_kalemleri(spec, tip, en, boy, h, sekil, olcum, plan, fiyatli=True)
                                        if plan else [])
        liste = sonuc.get("malzeme_listesi") or []
        if liste:
            mal = round(sum(x["tutar"] for x in liste if x["tur"] == "malzeme"), 2)
            isc = round(sum(x["tutar"] for x in liste if x["tur"] == "iscilik"), 2)
            sonuc["maliyet_ozeti"] = {"malzeme": mal, "iscilik": isc, "toplam": round(mal + isc, 2)}

        ad = self._urun_adi(spec, tip, en, boy, h, sekil, sonuc.get("model"))
        return {"spec": spec, "gecerli": True, "urun_adi": ad, "tip_adi": t["ad"], "olcum": olcum,
                "kesim_plani": plan, "uyarilar": uyarilar, **sonuc}

    def _katalog_fiyati(self, spec, kategori, model, en, boy, h, uyarilar):
        if model is None:
            model = self.model.varsayilan_model(kategori)
            uyarilar.append(f"Model belirtilmediği için orta segment {model} serisi baz alındı.")
        boyut = en if kategori == "BASLIK" else en * boy / 1e4
        kayitlar = self.model.modeller[(kategori, model)]
        # birebir katalog ölçüsü var mı?
        tam = next((r for r in kayitlar if abs(r[2] - en) < 0.5 and (r[3] is None or abs(r[3] - boy) < 0.5)), None)
        boyutlar = [r[0] for r in kayitlar]
        if tam:
            baz = tam[1]
            aciklama = f"Katalogda birebir ölçü bulundu: {tam[4].urun_adi}"
        else:
            baz = self.model.tahmin(kategori, model, boyut)
            aciklama = (f"{model} serisinin {len(kayitlar)} katalog ebadından öğrenilen ölçek modeli: "
                        f"fiyat ∝ boyut^{self.model.beta[kategori]:.3f}")
            if boyut < 0.8 * min(boyutlar) or boyut > 1.2 * max(boyutlar):
                uyarilar.append("İstenen ölçü katalog aralığının dışında; tahmin belirsizliği yüksek, yönetici onayı önerilir.")
        carpani = 1.0
        if h and TIPLER[spec["tip"]].get("std_h") and kategori in ("YATAK", "YATAK PEDI", "BEBEK YATAGI"):
            std_h = TIPLER[spec["tip"]]["std_h"]
            carpani = max(0.6, 1 + self.p["yukseklik_esnekligi"] * (h - std_h) / std_h)
        fark = 0.0 if (tam and carpani == 1.0) else baz * carpani * self.p["ozel_uretim_farki"] / 100
        birim = baz * carpani + fark
        yakin = sorted(kayitlar, key=lambda r: abs(r[0] - boyut))[:3]
        return {
            "yontem": "katalog_olcek", "yontem_adi": "Katalog ölçek modeli (makine öğrenmesi)", "model": model,
            "standart_urun": bool(tam and carpani == 1.0), "katalog_urun_id": tam[4].id if tam else None,
            "fiyat": {"baz_fiyat": round(baz, 2), "baz_aciklama": aciklama, "yukseklik_carpani": round(carpani, 3),
                      "ozel_uretim_farki": round(fark, 2), "birim_fiyat": round(birim, 2),
                      "beklenen_hata_yuzde": self.model.hata.get(kategori), "beta": round(self.model.beta[kategori], 3)},
            "referanslar": [{"urun_adi": r[4].urun_adi, "fiyat": r[1]} for r in yakin],
        }

    def _bom_kalemleri(self, spec, tip, en, boy, h, sekil, olcum, plan, fiyatli=True):
        p = self.p
        k = []

        def ekle(kalem, miktar, birim, birim_fiyat, tur="malzeme"):
            k.append({"kalem": kalem, "tur": tur, "miktar": round(miktar, 3), "birim": birim,
                      "birim_fiyat": round(birim_fiyat, 2) if fiyatli else None,
                      "tutar": round(miktar * birim_fiyat, 2) if fiyatli else None})

        if plan:
            kumas = spec.get("kumas") or "pamuk"
            ekle(f"Kumaş – {MALZEME_ADLARI.get(kumas, kumas)} ({plan['rulo_eni_cm']} cm rulo, {plan['uzunluk_m']} m, fire %{plan['fire_yuzde']})",
                 plan["harcanan_alan_m2"], "m²", p[f"kumas_{kumas}"])
        if "hacim_m3" in olcum and spec.get("sunger"):
            hacim = olcum["hacim_m3"] * (1 + p["sunger_kesim_firesi"] / 100)
            ekle(f"Sünger – {MALZEME_ADLARI[spec['sunger']]} (kesim firesi dahil)", hacim, "m³", p[f"sunger_{spec['sunger']}"])
        if tip == "yorgan" and spec.get("dolgu"):
            kg = olcum["alan_m2"] * p[f"gramaj_{spec['dolgu']}"]
            gramaj = p[f"gramaj_{spec['dolgu']}"]
            ekle(f"Dolgu – {MALZEME_ADLARI[spec['dolgu']]} ({gramaj:g} kg/m²)", kg, "kg", p[f"dolgu_{spec['dolgu']}"])
            ekle("Kapitone dikişi", olcum["alan_m2"], "m²", p["iscilik_kapitone"], "iscilik")
        if tip == "yastik":
            kg = olcum["alan_m2"] * p["yastik_dolgu_kg_m2"]
            ekle(f"Dolgu – {MALZEME_ADLARI[spec.get('dolgu') or 'mikrofiber']}", kg, "kg", p[f"dolgu_{spec.get('dolgu') or 'mikrofiber'}"])
        if tip in ("minder", "yastik", "yatak", "yatak_pedi", "bebek_yatagi"):
            ekle("Gizli fermuar", (en if sekil == "dikdortgen" else en * 0.8) / 100, "m", p["fermuar"])
        if plan:
            dikis_m = olcum.get("cevre_m", 0) * (2 if tip in ("minder", "yatak", "yatak_pedi", "bebek_yatagi") else 1) + plan["ek_dikis"] * (boy or en) / 100
            ekle("Dikiş işçiliği", dikis_m, "m", p["iscilik_dikis"], "iscilik")
        ekle("Kesim ve hazırlık", 1, "adet", p["iscilik_hazirlik"], "iscilik")
        return k

    def _bom_fiyati(self, spec, tip, en, boy, h, sekil, olcum, plan, uyarilar):
        kalemler = self._bom_kalemleri(spec, tip, en, boy, h, sekil, olcum, plan)
        toplam = sum(k["tutar"] for k in kalemler)
        if TIPLER[tip]["kategori"]:
            uyarilar.append("Seçilen malzemeyle katalogda eşleşen model yok; fiyat malzeme listesinden hesaplandı.")
        return {"yontem": "malzeme_listesi", "yontem_adi": "Malzeme listesi (BOM) hesabı", "model": None,
                "standart_urun": False, "katalog_urun_id": None, "malzeme_listesi": kalemler,
                "fiyat": {"baz_fiyat": round(toplam, 2), "baz_aciklama": "Kumaş + sünger/dolgu + aksesuar + işçilik toplamı",
                          "yukseklik_carpani": 1.0, "ozel_uretim_farki": 0.0, "birim_fiyat": round(toplam, 2),
                          "beklenen_hata_yuzde": None, "beta": None},
                "referanslar": []}

    @staticmethod
    def _urun_adi(spec, tip, en, boy, h, sekil, model):
        t = TIPLER[tip]
        if tip == "baslik":
            olcu = f"{en:g} cm"
        elif sekil == "yuvarlak":
            olcu = f"Ø{en:g}" + (f"x{h:g}" if h and tip in ("minder", "yatak", "yatak_pedi") else "") + " cm"
        else:
            olcu = f"{en:g}x{boy:g}" + (f"x{h:g}" if h and tip in ("minder", "yatak", "yatak_pedi", "bebek_yatagi") else "") + " cm"
        ek = []
        for alan_adi in ("dolgu", "sunger", "kumas"):
            v = spec.get(alan_adi)
            if v and not (model and alan_adi == "dolgu"):
                ek.append(MALZEME_ADLARI.get(v, v))
        ad = f"ÖZEL ÖLÇÜ {t['ad'].upper()}"
        if model:
            ad += f" – {model}"
        ad += f" {olcu}"
        if ek and not model:
            ad += " (" + ", ".join(ek) + ")"
        return ad
