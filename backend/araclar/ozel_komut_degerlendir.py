"""Özel ölçü komut ayrıştırıcısının alan düzeyinde doğruluğunu ölçer.

300 etiketli sentetik komut üretilir (sabit tohum). Komutlar; farklı ölçü yazımları (175x210, 175 x 210 cm,
1,75 x 2,10 m, eni/boyu, çap), yükseklik ifadeleri (x10, 10 cm kalınlığında, yüksekliği 10 cm),
malzeme sözcükleri, adet kalıpları ve sözcük sıraları içerir.
Kullanım (backend klasöründe):  python araclar/ozel_komut_degerlendir.py [tohum]   (30, 31: geliştirme; 2026: bekletilmiş test)
"""
import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
from ozel_olcu import VARSAYILAN_PARAMETRELER, OzelOlcuMotoru  # noqa: E402

random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 30)   # 30 ve 31: geliştirme kümeleri (hata ayıklamada kullanıldı), 2026: bekletilmiş son test kümesi


class U:
    def __init__(s, r):
        s.id, s.kategori, s.model, s.ebat, s.urun_adi = int(r["id"]), r["kategori"], r["model"], r["ebat"], r["urun_adi"]
        s.gecerli_fiyat = float(r["indirimli_fiyat"] or r["fiyat"])


motor = OzelOlcuMotoru([U(r) for r in csv.DictReader(open(BACKEND / "veri/urunler.csv", encoding="utf-8"))],
                       {k: v for k, v, *_ in VARSAYILAN_PARAMETRELER})

TIPLER = {
    "yatak": (["yatak", "yatağı"], (80, 200), (180, 220), (18, 32), "sunger", ["visco", "lateks", "ortopedik"]),
    "minder": (["minder", "sedir minderi", "oturak minderi"], (30, 200), (30, 120), (4, 15), "kumas", ["kadife", "keten", "saten", "pamuklu"]),
    "yorgan": (["yorgan"], (140, 240), (190, 250), None, "dolgu", ["kaz tüyü", "yün", "bambu", "pamuk"]),
    "carsaf": (["lastikli çarşaf", "çarşaf"], (90, 200), (190, 210), (20, 35), None, []),
    "pike": (["pike"], (150, 240), (200, 250), None, None, []),
    "nevresim": (["nevresim"], (150, 240), (200, 240), None, None, []),
    "yatak_pedi": (["topper", "yatak pedi"], (90, 200), (190, 210), (4, 10), None, []),
    "alez": (["alez", "sıvı geçirmez alez"], (90, 200), (190, 210), None, None, []),
}
MALZEME_KOD = {"visco": "visco", "lateks": "lateks", "ortopedik": "yuksek_yogunluk", "kadife": "kadife", "keten": "keten",
               "saten": "saten", "pamuklu": "pamuk", "kaz tüyü": "kaz_tuyu", "yün": "yun", "bambu": "bambu", "pamuk": "pamuk"}


def olcu_yaz(en, boy):
    return random.choice([f"{en}x{boy}", f"{en} x {boy} cm", f"{en}X{boy}", f"{en}*{boy}",
                          f"{en/100:.2f} x {boy/100:.2f} m".replace(".", ","), f"eni {en} boyu {boy}"])


def h_yaz(h):
    return random.choice([f"{h} cm kalınlığında", f"yüksekliği {h} cm", f"{h} cm yüksekliğinde", f"kalınlık {h}"])


def komut_uret():
    tip = random.choice(list(TIPLER))
    kelimeler, en_s, boy_s, h_s, mal_alan, mal_liste = TIPLER[tip]
    en = random.randrange(en_s[0], en_s[1] + 1, 5)
    boy = random.randrange(boy_s[0], boy_s[1] + 1, 5)
    h = random.randrange(h_s[0], h_s[1] + 1) if h_s and random.random() < 0.7 else None
    mal = random.choice(mal_liste) if mal_liste and random.random() < 0.7 else None
    adet = random.choice([1, 1, 2, 3, 4, 5, 6, 8, 10, 12, 20])
    sekil = "dikdortgen"
    parcalar = []
    if tip == "minder" and random.random() < 0.2:
        sekil, boy = "yuvarlak", en
        olcu = random.choice([f"çapı {en} cm", f"{en} cm çapında"])
        parcalar.append("yuvarlak")
    else:
        olcu = olcu_yaz(en, boy)
    urun = random.choice(kelimeler)
    if mal:
        urun = f"{mal} {urun}" if random.random() < 0.6 else f"{urun}, {mal}" + (" kumaş" if mal_alan == "kumas" else "")
    govde = [olcu, urun] if random.random() < 0.6 else [urun, olcu]
    if h:
        govde.insert(random.randint(1, len(govde)), h_yaz(h))
    adet_s = random.choice([f"{adet} adet", f"{adet} tane", f"x{adet}"]) if adet > 1 or random.random() < 0.5 else ""
    if adet_s:
        govde = [adet_s] + govde if random.random() < 0.5 else govde + [adet_s]
    metin = random.choice(["", "", "Merhaba ", "Özel ölçü istiyoruz: ", "Firmamız için "]) + " ".join(parcalar + govde)
    etiket = {"tip": tip, "en_cm": float(en), "boy_cm": float(boy), "yukseklik_cm": float(h) if h else None,
              "sekil": sekil, "malzeme": MALZEME_KOD.get(mal) if mal else None, "malzeme_alani": mal_alan, "adet": adet}
    return metin, etiket


dogru = Counter()
toplam = Counter()
hatalar = []
BAGLACLAR = [", ", "; ", " ve ", "\n", " ile "]
for _ in range(300):
    n = random.choices([1, 2, 3], weights=[6, 3, 1])[0]          # komutların %40'ı çok kalemli
    parcalar = [komut_uret() for _ in range(n)]
    metin = parcalar[0][0]
    for p, _e in parcalar[1:]:
        metin += random.choice(BAGLACLAR) + p
    etiketler = [e for _m, e in parcalar]
    sonuc = motor.komut_ayristir(metin)["kalemler"]
    sayi_dogru = len(sonuc) == len(etiketler)
    toplam["kalem_sayisi"] += 1
    dogru["kalem_sayisi"] += int(sayi_dogru)
    cumle_tam = sayi_dogru
    for i, e in enumerate(etiketler):
        s = sonuc[i] if sayi_dogru else None
        kontroller = {
            "tip": s is not None and s["tip"] == e["tip"],
            "olcu": s is not None and s["en_cm"] == e["en_cm"] and (s["boy_cm"] or s["en_cm"]) == e["boy_cm"],
            "yukseklik": (s is not None and s["yukseklik_cm"] == e["yukseklik_cm"]) if e["yukseklik_cm"] is not None else None,
            "malzeme": (s is not None and s.get(e["malzeme_alani"]) == e["malzeme"]) if e["malzeme"] else None,
            "adet": s is not None and s["adet"] == e["adet"],
        }
        for k, v in kontroller.items():
            if v is None:
                continue
            toplam[k] += 1
            dogru[k] += int(v)
        kalem_tam = all(v for v in kontroller.values() if v is not None)
        toplam["kalem_tam_dogru"] += 1
        dogru["kalem_tam_dogru"] += int(kalem_tam)
        cumle_tam = cumle_tam and kalem_tam
    toplam["komut_tam_dogru"] += 1
    dogru["komut_tam_dogru"] += int(cumle_tam)
    if not cumle_tam and len(hatalar) < 25:
        hatalar.append({"metin": metin, "beklenen": etiketler,
                        "bulunan": [{k: x[k] for k in ("tip", "en_cm", "boy_cm", "yukseklik_cm", "kumas", "dolgu", "sunger", "adet")} for x in sonuc]})

sonuc = {k: {"dogru": dogru[k], "toplam": toplam[k], "oran": round(100 * dogru[k] / toplam[k], 1)} for k in toplam}
print(json.dumps(sonuc, ensure_ascii=False, indent=1))
for h in hatalar[:12]:
    print(h["metin"], "|", h["beklenen"], "|", h["bulunan"])
json.dump({"tohum": int(sys.argv[1]) if len(sys.argv) > 1 else 30, "sonuc": sonuc, "ornek_hatalar": hatalar}, open(Path(__file__).with_name(f"ozel_komut_sonuc_{sys.argv[1] if len(sys.argv) > 1 else 30}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
