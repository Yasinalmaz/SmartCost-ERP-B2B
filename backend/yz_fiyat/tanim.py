"""Yapay zekâ destekli fiyat tahmini: ürün tanımı (özellik şeması) ve mevcut kural/formül tabanlı fiyat.

Kapsam: yatak grubu (yatak, yatak pedi, baza, başlık) ve tekstil grubu (yorgan, yastık, nevresim, alez, minder).
Hocanın istediği alanların bu ürünlerdeki karşılıkları:
  ölçü (en-boy-derinlik)  -> en_cm, boy_cm, yukseklik_cm
  malzeme                 -> kumas, dolgu (sünger türü ya da yorgan/yastık dolgusu), yay
  kapak / çekmece sayısı  -> baza: havuz kapağı + çekmece sayısı; başlık: kapitone düğme sayısı; yatak: konfor katmanı
  işçilik seviyesi        -> iscilik (standart / orta / el işçiliği)
  aksesuarlar             -> fermuar, tutamak, havalandırma, biye, USB/LED, metal ayak, amortisör
  üretim süresi           -> hedef değişken (gün)
"""
from __future__ import annotations

import math

# ---------------------------------------------------------------- seçenekler
TIPLER = {
    "yatak":      {"ad": "Yatak", "grup": "Yatak", "en": (70, 220), "boy": (150, 220), "h": (14, 40), "std": (160, 200, 26)},
    "yatak_pedi": {"ad": "Yatak Pedi (Topper)", "grup": "Yatak", "en": (70, 220), "boy": (150, 220), "h": (3, 12), "std": (160, 200, 6)},
    "baza":       {"ad": "Baza", "grup": "Yatak", "en": (70, 220), "boy": (150, 220), "h": (28, 50), "std": (160, 200, 38)},
    "baslik":     {"ad": "Başlık", "grup": "Yatak", "en": (70, 240), "boy": (90, 160), "h": (6, 20), "std": (160, 120, 10)},
    "yorgan":     {"ad": "Yorgan", "grup": "Tekstil", "en": (90, 280), "boy": (130, 280), "h": (1, 8), "std": (195, 215, 3)},
    "yastik":     {"ad": "Yastık", "grup": "Tekstil", "en": (30, 80), "boy": (40, 100), "h": (8, 20), "std": (50, 70, 14)},
    "nevresim":   {"ad": "Nevresim Takımı", "grup": "Tekstil", "en": (90, 280), "boy": (130, 280), "h": (0, 0), "std": (200, 220, 0)},
    "alez":       {"ad": "Alez", "grup": "Tekstil", "en": (60, 220), "boy": (120, 220), "h": (10, 40), "std": (160, 200, 25)},
    "minder":     {"ad": "Minder", "grup": "Tekstil", "en": (30, 250), "boy": (30, 250), "h": (2, 30), "std": (60, 60, 8)},
}
KUMASLAR = {"pamuk": "Pamuklu", "mikrofiber": "Mikrofiber", "saten": "Saten", "kadife": "Kadife", "keten": "Keten",
            "jakar": "Jakar", "su_gecirmez": "Sıvı geçirmez"}
DOLGULAR = {  # sünger (yatak, ped, minder, başlık döşemesi) ya da elyaf dolgu (yorgan, yastık)
    "yok": "Yok", "standart": "Standart sünger", "yuksek_yogunluk": "Ortopedik sünger", "visco": "Visco", "lateks": "Lateks",
    "elyaf": "Elyaf", "mikrofiber": "Mikrofiber dolgu", "pamuk": "Pamuk dolgu", "yun": "Yün", "bambu": "Bambu",
    "kapok": "Kapok", "kaz_tuyu": "Kaz tüyü"}
SUNGERLER = ["standart", "yuksek_yogunluk", "visco", "lateks"]
ELYAFLAR = ["elyaf", "mikrofiber", "pamuk", "yun", "bambu", "kapok", "kaz_tuyu"]
YAYLAR = {"yok": "Yaysız", "bonel": "Bonel yay", "paket": "Paket yay", "cift_paket": "Çift paket yay"}
ISCILIK = {1: "Standart", 2: "Orta (kapitoneli)", 3: "El işçiliği"}
ISCILIK_METIN = {1: "standart işçilik", 2: "kapitoneli işçilik", 3: "el işçiliği"}
AKSESUARLAR = {"fermuar": "Gizli fermuar", "tutamak": "Tutamak", "havalandirma": "Havalandırma peteği",
               "biye": "Biye / şerit", "usb_led": "USB + LED aydınlatma", "metal_ayak": "Metal ayak", "amortisor": "Amortisör"}
MUSTERI = {"bayi": "Bayi", "otel": "Otel / kurumsal", "perakende": "Perakende"}

# hangi alan hangi tipte anlamlı (form ve veri üretimi için)
UYGUN = {
    "yatak":      {"kumas": ["jakar", "pamuk", "saten", "kadife", "keten"], "dolgu": SUNGERLER, "yay": list(YAYLAR),
                   "aksesuar": ["fermuar", "tutamak", "havalandirma", "biye"]},
    "yatak_pedi": {"kumas": ["jakar", "pamuk", "saten"], "dolgu": SUNGERLER, "yay": ["yok"], "aksesuar": ["fermuar", "biye"]},
    "baza":       {"kumas": ["jakar", "kadife", "keten", "pamuk"], "dolgu": ["yok", "standart"], "yay": ["yok"],
                   "aksesuar": ["amortisor", "metal_ayak", "tutamak"]},
    "baslik":     {"kumas": ["kadife", "keten", "jakar", "pamuk"], "dolgu": ["standart", "yuksek_yogunluk"], "yay": ["yok"],
                   "aksesuar": ["usb_led", "metal_ayak", "biye"]},
    "yorgan":     {"kumas": ["pamuk", "mikrofiber", "saten"], "dolgu": ELYAFLAR, "yay": ["yok"], "aksesuar": ["biye"]},
    "yastik":     {"kumas": ["pamuk", "mikrofiber", "saten"], "dolgu": ELYAFLAR + ["visco", "lateks"], "yay": ["yok"],
                   "aksesuar": ["fermuar", "biye"]},
    "nevresim":   {"kumas": ["pamuk", "saten", "mikrofiber", "keten"], "dolgu": ["yok"], "yay": ["yok"], "aksesuar": ["fermuar", "biye"]},
    "alez":       {"kumas": ["su_gecirmez", "pamuk", "mikrofiber"], "dolgu": ["yok", "elyaf"], "yay": ["yok"], "aksesuar": ["biye"]},
    "minder":     {"kumas": ["pamuk", "kadife", "keten", "mikrofiber"], "dolgu": SUNGERLER, "yay": ["yok"], "aksesuar": ["fermuar", "biye"]},
}

# ---------------------------------------------------------------- birim fiyatlar (formülün kullandığı liste fiyatları)
FIYAT = {
    "kumas": {"pamuk": 90, "mikrofiber": 55, "saten": 120, "kadife": 140, "keten": 130, "jakar": 110, "su_gecirmez": 100},  # ₺/m²
    "sunger": {"standart": 3500, "yuksek_yogunluk": 5500, "visco": 12000, "lateks": 20000},                                 # ₺/m³
    "elyaf": {"elyaf": 120, "mikrofiber": 280, "pamuk": 520, "yun": 640, "bambu": 850, "kapok": 1510, "kaz_tuyu": 1150},     # ₺/kg
    "gramaj": {"elyaf": 0.40, "mikrofiber": 0.40, "pamuk": 1.20, "yun": 1.00, "bambu": 0.60, "kapok": 0.50, "kaz_tuyu": 0.45},
    "yay": {"yok": 0, "bonel": 950, "paket": 1700, "cift_paket": 2900},                                                       # ₺/m²
    "baza_iskelet": 800,       # ₺/m² (sunta-kontrplak gövde + kapak)
    "baslik_panel": 1100,      # ₺/m² (MDF panel)
    "aksesuar": {"fermuar": 25, "tutamak": 45, "havalandirma": 18, "biye": 9, "usb_led": 650, "metal_ayak": 140, "amortisor": 480},
    "iscilik_saat": 260,       # ₺/saat (standart işçilik)
    "dugme": 7,                # ₺/adet malzeme
    "cekmece": 750,            # ₺/adet (ray + kutu)
}
# Katalog kalibrasyonu: formülün malzeme + aksesuar + işçilik bedeli, aynı ölçüdeki katalog (Bambi liste) fiyatlarının
# düzeyine bu katsayıyla taşınır (marka, kalite ve satış kanalı farkı). Hesap: python -m yz_fiyat.kalibre
# (Minderin katalogda karşılığı yok; özel ölçü modülünün kataloğa kalibre malzeme listesi fiyatıyla zaten uyumlu: 1,0.)
KATALOG_KATSAYI = {"yatak": 1.736, "yatak_pedi": 2.413, "baza": 2.667, "baslik": 2.27, "yorgan": 0.75, "yastik": 2.029,
                   "nevresim": 0.978, "alez": 2.078, "minder": 1.0}
OPERASYON_ORANI = 0.15   # mevcut sistemdeki standart operasyon (genel gider) oranı
KAR_ORANI = 0.20         # mevcut sistemdeki standart kâr marjı


def parametreleri_uygula(p: dict) -> None:
    """Yönetici panelindeki özel üretim parametrelerini (kumaş ₺/m², sünger ₺/m³, dolgu ₺/kg, gramaj) formüle uygular;
    böylece özel ölçü modülü ile yapay zekâ ekranındaki formül aynı birim fiyatları kullanır."""
    for grup, onek in (("kumas", "kumas_"), ("sunger", "sunger_"), ("elyaf", "dolgu_"), ("gramaj", "gramaj_")):
        for k in FIYAT[grup]:
            if onek + k in p:
                FIYAT[grup][k] = float(p[onek + k])


def varsayilan(tip: str) -> dict:
    """Bir tip için eksiksiz, geçerli bir ürün tanımı."""
    t = TIPLER[tip]
    u = UYGUN[tip]
    en, boy, h = t["std"]
    return {"tip": tip, "en_cm": en, "boy_cm": boy, "yukseklik_cm": h, "kumas": u["kumas"][0], "dolgu": u["dolgu"][0],
            "yay": "paket" if tip == "yatak" else "yok", "katman": 2 if tip in ("yatak", "yatak_pedi") else 1,
            "cekmece": 0, "havuz": tip == "baza", "dugme": 0, "iscilik": 1, "aksesuar": [], "adet": 1,
            "acil": False, "musteri": "bayi"}


def tamamla(spec: dict) -> dict:
    """Eksik alanları tipin varsayılanlarıyla doldurur, değerleri sınırlara çeker."""
    tip = spec.get("tip")
    if tip not in TIPLER:
        raise ValueError("Bilinmeyen ürün tipi")
    s = varsayilan(tip)
    s.update({k: v for k, v in spec.items() if v is not None})
    t, u = TIPLER[tip], UYGUN[tip]
    s["en_cm"] = float(min(max(float(s["en_cm"]), t["en"][0]), t["en"][1]))
    s["boy_cm"] = float(min(max(float(s["boy_cm"]), t["boy"][0]), t["boy"][1]))
    s["yukseklik_cm"] = float(min(max(float(s["yukseklik_cm"]), t["h"][0]), t["h"][1]))
    if s["kumas"] not in KUMASLAR:
        s["kumas"] = u["kumas"][0]
    if s["dolgu"] not in DOLGULAR:
        s["dolgu"] = u["dolgu"][0]
    if s["yay"] not in YAYLAR or tip != "yatak":
        s["yay"] = s["yay"] if (tip == "yatak" and s["yay"] in YAYLAR) else "yok"
    s["aksesuar"] = sorted({a for a in (s.get("aksesuar") or []) if a in AKSESUARLAR})
    s["iscilik"] = int(min(max(int(s["iscilik"]), 1), 3))
    s["adet"] = int(min(max(int(s["adet"]), 1), 500))
    s["katman"] = int(min(max(int(s["katman"]), 1), 5))
    s["cekmece"] = int(min(max(int(s["cekmece"]), 0), 4)) if tip == "baza" else 0
    s["havuz"] = bool(s["havuz"]) if tip == "baza" else False
    s["dugme"] = int(min(max(int(s["dugme"]), 0), 120)) if tip in ("baslik", "baza", "yatak") else 0
    s["acil"] = bool(s["acil"])
    if s["musteri"] not in MUSTERI:
        s["musteri"] = "bayi"
    return s


# ---------------------------------------------------------------- miktarlar (formül ve veri üretimi ortak kullanır)
def miktarlar(s: dict) -> dict:
    """Ürün tanımından fiziksel miktarlar: kumaş m², sünger m³, dolgu kg, dikiş m, işçilik saati."""
    tip, en, boy, h = s["tip"], s["en_cm"] / 100, s["boy_cm"] / 100, s["yukseklik_cm"] / 100
    alan = en * boy
    cevre = 2 * (en + boy)
    m = {"alan_m2": alan, "kumas_m2": 0.0, "sunger_m3": 0.0, "dolgu_kg": 0.0, "yay_m2": 0.0, "panel_m2": 0.0,
         "iskelet_m2": 0.0, "dikis_m": 0.0, "saat": 0.0}
    if tip in ("yatak", "yatak_pedi", "minder"):
        m["kumas_m2"] = 2 * alan + cevre * h
        sunger_kalinlik = h * (0.45 if tip == "yatak" and s["yay"] != "yok" else 0.9)
        m["sunger_m3"] = alan * sunger_kalinlik
        m["yay_m2"] = alan if tip == "yatak" else 0
        m["dikis_m"] = 2 * cevre + (alan * 6 if s["iscilik"] >= 2 else 0)
        m["saat"] = {"yatak": 2.2, "yatak_pedi": 0.9, "minder": 0.5}[tip] + 0.35 * alan + 0.25 * s["katman"]
    elif tip == "baza":
        m["iskelet_m2"] = alan + cevre * h
        m["kumas_m2"] = alan + cevre * h * 1.1
        m["sunger_m3"] = cevre * h * 0.02 if s["dolgu"] != "yok" else 0
        m["dikis_m"] = cevre * 1.2
        m["saat"] = 2.0 + 0.4 * alan + (1.0 if s["havuz"] else 0) + 0.6 * s["cekmece"]
    elif tip == "baslik":
        yuz = en * boy
        m["panel_m2"] = yuz
        m["kumas_m2"] = yuz * 1.35
        m["sunger_m3"] = yuz * h * 0.8
        m["dikis_m"] = 2 * (en + boy)
        m["saat"] = 1.5 + 0.8 * yuz
    elif tip == "yorgan":
        m["kumas_m2"] = 2 * alan
        m["dolgu_kg"] = alan * FIYAT["gramaj"].get(s["dolgu"], 0.4) * max(h / 0.03, 0.5)
        m["dikis_m"] = cevre + alan * 4
        m["saat"] = 0.8 + 0.25 * alan
    elif tip == "yastik":
        m["kumas_m2"] = 2 * alan + cevre * h * 0.5
        m["dolgu_kg"] = alan * 3.4 * (h / 0.14)
        if s["dolgu"] in ("visco", "lateks"):
            m["sunger_m3"], m["dolgu_kg"] = alan * h, 0.0
        m["dikis_m"] = cevre
        m["saat"] = 0.35
    elif tip == "nevresim":
        m["kumas_m2"] = 2 * alan + 2 * (alan + 0.5) * 1.1 + 2 * 0.5 * 0.7 * 2    # yorgan kılıfı + çarşaf + 2 yastık kılıfı
        m["dikis_m"] = cevre * 3 + 6
        m["saat"] = 0.9
    elif tip == "alez":
        m["kumas_m2"] = alan + cevre * h
        m["dolgu_kg"] = alan * 0.25 if s["dolgu"] == "elyaf" else 0
        m["dikis_m"] = cevre * 2
        m["saat"] = 0.4 + 0.1 * alan
    m["saat"] *= {1: 1.0, 2: 1.35, 3: 1.9}[s["iscilik"]]
    m["saat"] += s["dugme"] * 0.04
    return m


def formul_fiyati(spec: dict) -> dict:
    """MEVCUT SİSTEM: kural/formül tabanlı fiyat. Malzeme listesi × liste fiyatları + standart işçilik,
    üstüne sabit %15 operasyon ve %20 kâr. Adet, teslim süresi, müşteri ve dönem fiyatı etkilemez."""
    s = tamamla(spec)
    m = miktarlar(s)
    F = FIYAT
    malzeme = m["kumas_m2"] * F["kumas"][s["kumas"]]
    if s["dolgu"] in F["sunger"]:
        malzeme += m["sunger_m3"] * F["sunger"][s["dolgu"]]
    elif m["sunger_m3"]:
        malzeme += m["sunger_m3"] * F["sunger"]["standart"]
    if s["dolgu"] in F["elyaf"]:
        malzeme += m["dolgu_kg"] * F["elyaf"][s["dolgu"]]
    malzeme += m["yay_m2"] * F["yay"][s["yay"]]
    malzeme += m["iskelet_m2"] * F["baza_iskelet"] + m["panel_m2"] * F["baslik_panel"]
    malzeme += s["dugme"] * F["dugme"] + s["cekmece"] * F["cekmece"]
    aksesuar = sum(F["aksesuar"][a] * _aksesuar_adedi(a, s) for a in s["aksesuar"])
    iscilik = m["saat"] * F["iscilik_saat"]
    k = KATALOG_KATSAYI.get(s["tip"], 1.0)
    malzeme, aksesuar, iscilik = malzeme * k, aksesuar * k, iscilik * k
    uretim = malzeme + aksesuar + iscilik
    genel = uretim * OPERASYON_ORANI
    maliyet = uretim + genel
    satis = maliyet * (1 + KAR_ORANI)
    return {"malzeme": round(malzeme, 2), "iscilik": round(iscilik, 2), "aksesuar": round(aksesuar, 2),
            "genel_gider": round(genel, 2), "maliyet": round(maliyet, 2), "satis_fiyati": round(satis, 2),
            "uretim_suresi_gun": round(_formul_sure(s, m), 1)}


def _aksesuar_adedi(a: str, s: dict) -> float:
    cevre = 2 * (s["en_cm"] + s["boy_cm"]) / 100
    return {"fermuar": s["en_cm"] / 100 * 1.6, "tutamak": 4, "havalandirma": 4, "biye": cevre,
            "usb_led": 1, "metal_ayak": 4 if s["tip"] == "baza" else 2, "amortisor": 2}[a]


def _formul_sure(s: dict, m: dict) -> float:
    """Formülün varsaydığı üretim süresi: sabit 5 gün + toplam iş saati / günlük 8 saat."""
    return 5 + m["saat"] * s["adet"] / 8


def ozet_metni(s: dict) -> str:
    s = tamamla(s)
    t = TIPLER[s["tip"]]
    olcu = f"{s['en_cm']:g}x{s['boy_cm']:g}" + (f"x{s['yukseklik_cm']:g}" if s["yukseklik_cm"] else "") + " cm"
    parca = [t["ad"], olcu, KUMASLAR[s["kumas"]]]
    if s["dolgu"] != "yok":
        parca.append(DOLGULAR[s["dolgu"]])
    if s["yay"] != "yok":
        parca.append(YAYLAR[s["yay"]])
    if s["havuz"]:
        parca.append("havuzlu")
    if s["cekmece"]:
        parca.append(f"{s['cekmece']} çekmece")
    if s["dugme"]:
        parca.append(f"{s['dugme']} düğme kapitone")
    parca.append(ISCILIK_METIN[s["iscilik"]])
    if s["aksesuar"]:
        parca.append(", ".join(AKSESUARLAR[a].lower() for a in s["aksesuar"]))
    return " · ".join(parca)


def alan(s: dict) -> float:
    return s["en_cm"] * s["boy_cm"] / 1e4 if s["boy_cm"] else s["en_cm"] / 100


_ = math  # (ileride yuvarlak ölçüler için)
