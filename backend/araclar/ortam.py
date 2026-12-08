"""Değerlendirme betikleri için veritabanısız ortam: katalog, özel ölçü motoru ve main._hesapla ile aynı hesap."""
import csv
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
from ozel_olcu import VARSAYILAN_PARAMETRELER, OzelOlcuMotoru  # noqa: E402

OPERASYON_ORANI, KAR_ORANI = 0.15, 0.20


class Urun:
    def __init__(s, r):
        s.id, s.kategori, s.model, s.ebat, s.urun_adi = int(r["id"]), r["kategori"], r["model"], r["ebat"], r["urun_adi"]
        s.birim_fiyati = float(r["fiyat"])
        s.indirimli_fiyat = float(r["indirimli_fiyat"]) if r["indirimli_fiyat"] else None
        s.gecerli_fiyat = s.indirimli_fiyat or s.birim_fiyati


URUNLER = [Urun(r) for r in csv.DictReader(open(BACKEND / "veri/urunler.csv", encoding="utf-8"))]
URUN = {u.id: u for u in URUNLER}
PARAMETRELER = {k: v for k, v, *_ in VARSAYILAN_PARAMETRELER}


def motor_kur(urunler=None):
    return OzelOlcuMotoru(urunler if urunler is not None else URUNLER, PARAMETRELER)


def hesapla(kalemler, motor):
    """main._hesapla ile aynı kurallar: (urun_id, adet) veya {'ozel': spec, 'adet': n}."""
    birlesik, ozel = {}, []
    for k in kalemler:
        if isinstance(k, dict):
            d = motor.fiyatla({**k["ozel"], "adet": k["adet"]})
            if not d["gecerli"]:
                raise ValueError(d["hatalar"])
            if d.get("standart_urun"):
                birlesik[d["katalog_urun_id"]] = birlesik.get(d["katalog_urun_id"], 0) + k["adet"]
                continue
            b = d["fiyat"]["birim_fiyat"]
            ozel.append({"ozel": True, "kategori": "OZEL URETIM", "urun_adi": d["urun_adi"], "adet": k["adet"],
                         "birim_fiyat": b, "tutar": round(b * k["adet"], 2), "ozel_detay": d})
        else:
            birlesik[k[0]] = birlesik.get(k[0], 0) + k[1]
    satirlar = []
    for uid, adet in birlesik.items():
        u = URUN[uid]
        satirlar.append({"urun_id": uid, "kategori": u.kategori, "urun_adi": u.urun_adi, "adet": adet,
                         "indirimli_fiyat": u.indirimli_fiyat, "birim_fiyat": u.gecerli_fiyat,
                         "tutar": round(u.gecerli_fiyat * adet, 2)})
    satirlar += ozel
    malzeme = round(sum(s["tutar"] for s in satirlar), 2)
    operasyon = round(malzeme * OPERASYON_ORANI, 2)
    ara = round(malzeme + operasyon, 2)
    kar = round(ara * KAR_ORANI, 2)
    return {"kalemler": satirlar, "malzeme_toplami": malzeme, "operasyon_gideri": operasyon, "ara_toplam": ara,
            "kar_marji": kar, "genel_toplam": round(ara + kar, 2), "operasyon_orani": OPERASYON_ORANI, "kar_orani": KAR_ORANI}
