"""Sentetik geçmiş iş (sipariş) veri seti üretimi.

Gerçek geçmiş üretim kaydı olmadığı için veri seti simülasyonla üretilir. Her kayıt bir "geçmiş iş"tir:
ürün tanımı (tip, ölçü, malzeme, işçilik, aksesuar, adet, teslim, müşteri, sipariş dönemi) ve
o işte GERÇEKLEŞEN maliyet bileşenleri, üretim süresi ve satış fiyatı.

Gerçekleşen değerler, mevcut formülün bilmediği ama gerçek üretimde görülen etkilerle üretilir
(formülü kopyalasaydık model yalnızca formülü ezberlerdi):
  1. Malzeme fiyat endeksi: geçmiş aylarda malzeme daha ucuzdu (aylık ~%1,8 artış, pamukta son 6 ayda ek şok).
  2. Kumaş firesi: rulo enini aşan geniş ürünlerde ve desen eşleştirmeli kadifede fire artar.
  3. Toplu alım: 20+ ve 100+ adette malzeme indirimi.
  4. Öğrenme eğrisi ve hazırlık süresi: adet arttıkça birim işçilik düşer, sabit kurulum süresi adede bölünür.
  5. Zor kumaşlar (kadife, saten, keten) ve düğme sayısı işçiliği doğrusal olmayan biçimde uzatır.
  6. Acil teslim: fazla mesai (+%25 işçilik), hızlı tedarik (+%4 malzeme), süre kısalır.
  7. Genel gider sabit %15 değil: üretim saati başına gider + malzeme finansmanı.
  8. Satış marjı müşteri tipine, premium malzemeye, adede ve aciliyete göre değişir.
  9. Her bileşende ölçüm gürültüsü (log-normal, ~%4).
Bu etkiler sunumda açıkça anlatılmalıdır: veri sentetiktir, nasıl üretildiği bu dosyadadır.
"""
from __future__ import annotations

import csv
import math
import random
from pathlib import Path

from .tanim import (FIYAT, KATALOG_KATSAYI, TIPLER, UYGUN, _aksesuar_adedi, formul_fiyati, miktarlar, tamamla)

STANDART_EN = [80, 90, 100, 120, 140, 150, 160, 180, 200]
STANDART_BOY = [190, 200]
TIP_AGIRLIK = {"yatak": .22, "baza": .14, "baslik": .12, "yatak_pedi": .08, "yorgan": .12, "yastik": .12,
               "nevresim": .08, "alez": .06, "minder": .06}
PREMIUM = {"lateks", "kaz_tuyu", "kapok", "kadife", "cift_paket", "visco", "yun"}


def _ornek_spec(r: random.Random) -> dict:
    tip = r.choices(list(TIP_AGIRLIK), weights=list(TIP_AGIRLIK.values()))[0]
    t, u = TIPLER[tip], UYGUN[tip]
    if tip in ("yatak", "yatak_pedi", "baza", "alez") and r.random() < .7:
        en, boy = r.choice(STANDART_EN), r.choice(STANDART_BOY)
    elif tip == "baslik" and r.random() < .7:
        en, boy = r.choice(STANDART_EN) + r.choice([0, 10, 20]), r.choice([100, 110, 120, 130, 140])
    elif tip == "yastik" and r.random() < .7:
        en, boy = r.choice([(50, 70), (40, 60), (60, 80), (35, 50)])
    elif tip in ("yorgan", "nevresim") and r.random() < .7:
        en, boy = r.choice([(155, 215), (195, 215), (215, 235), (160, 220), (200, 220), (220, 240)])
    else:
        en = round(r.uniform(*t["en"]))
        boy = round(r.uniform(*t["boy"]))
    h = round(r.uniform(*t["h"])) if t["h"][1] else 0
    if tip == "yatak" and r.random() < .6:
        h = r.choice([22, 24, 26, 28, 30, 32])
    musteri = r.choices(["bayi", "otel", "perakende"], weights=[.5, .25, .25])[0]
    adet_dilim = r.choices([(1, 5), (6, 30), (31, 120), (121, 300)],
                           weights=[.6, .3, .08, .02] if musteri == "perakende" else
                           ([.15, .35, .35, .15] if musteri == "otel" else [.35, .4, .2, .05]))[0]
    adet = int(round(math.exp(r.uniform(math.log(adet_dilim[0]), math.log(adet_dilim[1])))))
    aksesuar = [a for a in u["aksesuar"] if r.random() < .35]
    spec = {"tip": tip, "en_cm": en, "boy_cm": boy, "yukseklik_cm": h,
            "kumas": r.choice(u["kumas"]), "dolgu": r.choice(u["dolgu"]),
            "yay": r.choices(u["yay"], weights=[.1, .25, .45, .2] if tip == "yatak" else None)[0] if tip == "yatak" else "yok",
            "katman": r.randint(1, 4) if tip in ("yatak", "yatak_pedi") else 1,
            "cekmece": r.choices([0, 1, 2, 4], weights=[.75, .05, .15, .05])[0] if tip == "baza" else 0,
            "havuz": r.random() < .6 if tip == "baza" else False,
            "dugme": (r.choice([0, 0, 24, 36, 48, 60, 72, 90]) if tip == "baslik" else
                      (r.choice([0, 0, 0, 12, 24]) if tip == "baza" else 0)),
            "iscilik": r.choices([1, 2, 3], weights=[.5, .35, .15])[0],
            "aksesuar": aksesuar, "adet": adet, "acil": r.random() < .15, "musteri": musteri}
    return tamamla(spec)


def gerceklesen(s: dict, ay_once: int, r: random.Random) -> dict:
    """Bir işin gerçekte oluşan maliyet bileşenleri, süresi ve satış fiyatı (simülasyon)."""
    m = miktarlar(s)
    F = FIYAT
    g = lambda: math.exp(r.gauss(0, .04))                              # ölçüm/piyasa gürültüsü
    endeks = 1.018 ** (-ay_once)                                        # geçmişte malzeme daha ucuz
    pamuk_sok = 1.12 if (s["kumas"] == "pamuk" or s["dolgu"] == "pamuk") and ay_once <= 6 else 1.0
    genis = max(0.0, s["en_cm"] - 180) / 100
    fire = 1.06 + 0.22 * genis + (0.07 if s["kumas"] == "kadife" else 0)
    toplu = 0.89 if s["adet"] >= 100 else (0.94 if s["adet"] >= 20 else 1.0)

    kumas = m["kumas_m2"] * F["kumas"][s["kumas"]] * fire
    sunger = m["sunger_m3"] * F["sunger"].get(s["dolgu"], F["sunger"]["standart"]) * 1.08 if m["sunger_m3"] else 0
    if s["dolgu"] in ("visco", "lateks") and m["sunger_m3"] > 0.15:
        sunger *= 0.93                                                  # blok kesimde hacim avantajı
    dolgu = m["dolgu_kg"] * F["elyaf"].get(s["dolgu"], 0)
    diger = (m["yay_m2"] * F["yay"][s["yay"]] + m["iskelet_m2"] * F["baza_iskelet"] + m["panel_m2"] * F["baslik_panel"]
             + s["dugme"] * F["dugme"] + s["cekmece"] * F["cekmece"] * 1.1)
    malzeme = (kumas + sunger + dolgu + diger) * endeks * pamuk_sok * toplu * (1.04 if s["acil"] else 1) * g()

    aksesuar = sum(F["aksesuar"][a] * _aksesuar_adedi(a, s) for a in s["aksesuar"]) * endeks * g()
    if "usb_led" in s["aksesuar"]:
        aksesuar += 120                                                 # elektrik montajı
    aksesuar = aksesuar * (0.93 if s["adet"] >= 50 else 1)

    zor = {"kadife": 1.2, "saten": 1.15, "keten": 1.1}.get(s["kumas"], 1.0)
    saat = m["saat"] - s["dugme"] * 0.04 + 0.04 * s["dugme"] + 0.0007 * s["dugme"] ** 2
    if s["iscilik"] == 3:
        saat += 0.5 * m["alan_m2"]
    hazirlik = 1.5 if s["tip"] in ("yatak", "baza", "baslik") else 0.3  # kesim/makine hazırlığı (saat, iş başına)
    saat_birim = saat * zor * s["adet"] ** -0.12 + hazirlik / s["adet"]  # öğrenme eğrisi + hazırlık
    if s["acil"]:
        saat_birim *= 1.0                                               # süre aynı, saat ücreti farklı
    iscilik = saat_birim * F["iscilik_saat"] * endeks ** 0.5 * (1.25 if s["acil"] else 1) * g()

    genel = (saat_birim * 95 + 0.04 * malzeme) * g()                    # saat başı gider + finansman
    k = KATALOG_KATSAYI.get(s["tip"], 1.0)                              # katalog fiyat düzeyi (tanim.py, kalibre.py)
    malzeme, aksesuar, iscilik, genel = malzeme * k, aksesuar * k, iscilik * k, genel * k
    maliyet = malzeme + aksesuar + iscilik + genel

    kapasite = 16 if s["adet"] > 10 else 8
    sure = 3 + r.uniform(0, 5) + saat_birim * s["adet"] / kapasite + (2 if s["iscilik"] == 3 else 0)
    if s["tip"] in ("baza", "baslik"):
        sure += 2                                                       # boya/kurutma, döşeme
    if s["acil"]:
        sure *= 0.6
    marj = 0.22 + {"otel": -0.04, "bayi": 0.0, "perakende": 0.10}[s["musteri"]]
    if PREMIUM & {s["kumas"], s["dolgu"], s["yay"]}:
        marj += 0.05
    if s["adet"] >= 50:
        marj -= 0.05
    if s["acil"]:
        marj += 0.08
    satis = maliyet * (1 + marj + r.gauss(0, 0.02))
    return {"g_malzeme": malzeme, "g_iscilik": iscilik, "g_aksesuar": aksesuar, "g_genel_gider": genel,
            "g_maliyet": maliyet, "g_uretim_suresi_gun": sure, "g_satis_fiyati": satis}


SUTUNLAR = ["is_no", "ay_once", "tip", "en_cm", "boy_cm", "yukseklik_cm", "kumas", "dolgu", "yay", "katman", "cekmece",
            "havuz", "dugme", "iscilik", "aksesuar", "adet", "acil", "musteri",
            "f_malzeme", "f_iscilik", "f_aksesuar", "f_genel_gider", "f_maliyet", "f_satis_fiyati", "f_uretim_suresi_gun",
            "g_malzeme", "g_iscilik", "g_aksesuar", "g_genel_gider", "g_maliyet", "g_uretim_suresi_gun", "g_satis_fiyati"]


def uret(n: int = 5000, tohum: int = 42) -> list[dict]:
    """n adet geçmiş iş. Değerler BİRİM (adet başına) maliyet ve fiyattır; süre işin tamamı içindir."""
    r = random.Random(tohum)
    kayitlar = []
    for i in range(n):
        s = _ornek_spec(r)
        ay = r.randint(0, 23)
        f = formul_fiyati(s)
        gr = gerceklesen(s, ay, r)
        k = {"is_no": f"GI-{i + 1:05d}", "ay_once": ay, **{c: s[c] for c in SUTUNLAR[2:18]}}
        k["aksesuar"] = "+".join(s["aksesuar"])
        k.update({f"f_{a}": f[a] for a in ("malzeme", "iscilik", "aksesuar", "genel_gider", "maliyet", "satis_fiyati",
                                            "uretim_suresi_gun")})
        k.update({a: round(v, 2) for a, v in gr.items()})
        kayitlar.append(k)
    return kayitlar


def kaydet(yol: Path, n: int = 5000, tohum: int = 42) -> Path:
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SUTUNLAR)
        w.writeheader()
        w.writerows(uret(n, tohum))
    return yol
