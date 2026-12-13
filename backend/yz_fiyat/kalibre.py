"""Formül birim fiyatlarının katalog fiyat düzeyine kalibrasyonu.

Sorun: yz_fiyat formülü malzeme listesi ve standart işçilikle maliyet hesaplar; Bambi katalog fiyatları ise markanın
liste fiyatlarıdır (marka, kalite, satış kanalı farkları dahil). Teklifte katalog ürünleri ile yapay zekâ ile fiyatlanan
özel üretim ürünleri aynı satırlarda yer aldığı için ikisinin aynı fiyat düzeyinde olması gerekir.

Yöntem: her ürün tipi için standart ölçüde, veri üreticisinin tipik malzeme karışımından 3000 örnek üretilir; bunların
formül ürün bedeli (malzeme + aksesuar + işçilik, teklifin baz bedeli) medyanı, aynı ölçüdeki katalog ürünlerinin
fiyat medyanıyla karşılaştırılır. Oran, o tipin katalog katsayısıdır (tanim.KATALOG_KATSAYI).
Çalıştırma:  python -m yz_fiyat.kalibre   (backend klasöründe)
"""
import random
import sqlite3
import statistics as st
from pathlib import Path

from . import tanim
from .veri_uret import _ornek_spec

HEDEF = {   # tip: (katalog kategorisi, katalog ebadı, örnek ölçü)
    "yatak": ("YATAK", "160x200", (160, 200)), "baza": ("BAZA", "160x200", (160, 200)),
    "baslik": ("BASLIK", "160", (160, None)), "yatak_pedi": ("YATAK PEDI", "160x200", (160, 200)),
    "yorgan": ("YORGAN", "CIFT KISILIK", (195, 215)), "nevresim": ("NEVRESIM", "CIFT KISILIK", (200, 220)),
    "alez": ("ALEZ", "160x200", (160, 200)), "yastik": ("YASTIK", "", (50, 70)),
}


def hesapla(db=Path(__file__).resolve().parent.parent / "smartcost.db", n=3000):
    c = sqlite3.connect(db)
    eski = dict(tanim.KATALOG_KATSAYI)
    tanim.KATALOG_KATSAYI.update({k: 1.0 for k in tanim.KATALOG_KATSAYI})
    sonuc = {}
    try:
        for tip, (kat, ebat, (en, boy)) in HEDEF.items():
            fiyatlar = [r[0] for r in c.execute("select birim_fiyati from urunler where kategori=? and ebat=?", (kat, ebat))]
            if not fiyatlar:
                continue
            r = random.Random(3)
            bedel = []
            while len(bedel) < n:
                s = _ornek_spec(r)
                if s["tip"] != tip or (tip == "yatak_pedi" and s["dolgu"] not in ("visco", "lateks")):
                    continue        # katalogdaki pedlerin tamamı visco/lateks topper'dır
                s.update(en_cm=float(en), boy_cm=float(boy or s["boy_cm"]), adet=1, acil=False)
                f = tanim.formul_fiyati(s)
                bedel.append(f["malzeme"] + f["aksesuar"] + f["iscilik"])
            hedef, model = st.median(fiyatlar), st.median(bedel)
            sonuc[tip] = {"katalog_medyan": round(hedef), "formul_medyan": round(model), "katsayi": round(hedef / model, 3),
                          "katalog_urun": len(fiyatlar)}
    finally:
        tanim.KATALOG_KATSAYI.update(eski)
    return sonuc


if __name__ == "__main__":
    for k, v in hesapla().items():
        print(f"{k:11} {v}")
