"""BOM dolgu birim maliyetlerini katalogdaki standart ebatlı yorgan ve yastıklara göre kalibre eder.

Kullanım (backend klasöründe):  python araclar/kalibrasyon.py
Çıktı: önerilen dolgu ₺/kg değerleri ve kalibrasyon öncesi/sonrası ortalama sapma (MAPE).
"""
import csv, sys, statistics as st
from pathlib import Path
BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
import ozel_olcu as O
class U:
    def __init__(s, r):
        s.id=int(r['id']); s.kategori=r['kategori']; s.model=r['model']; s.ebat=r['ebat']; s.urun_adi=r['urun_adi']
        s.gecerli_fiyat=float(r['indirimli_fiyat'] or r['fiyat'])
us=[U(r) for r in csv.DictReader(open(BACKEND / 'veri/urunler.csv', encoding='utf-8'))]
P={k:v for k,v,*_ in O.VARSAYILAN_PARAMETRELER}
# kalibrasyon öncesi (ilk tahmin) değerler
P.update({"dolgu_mikrofiber":160,"dolgu_pamuk":380,"dolgu_yun":600,"dolgu_bambu":450,"dolgu_kapok":700,"dolgu_kaz_tuyu":2500,"yastik_dolgu_kg_m2":2.0})
hedef=[]
for u in us:
    if u.kategori=="YORGAN" and u.model in O.YORGAN_DOLGU_MODEL.values():
        d=[k for k,v in O.YORGAN_DOLGU_MODEL.items() if v==u.model][0]
        en,boy=O.KISILIK_OLCULERI["YORGAN"][u.ebat]; hedef.append(("yorgan",d,en,boy,u.gecerli_fiyat,u.urun_adi))
for ad,d in [("YASTIK (MICROFIBER)","mikrofiber"),("YASTIK (KAZ TUYU)","kaz_tuyu"),("YASTIK (YUN)","yun"),("YASTIK (PAMUK)","pamuk"),("YASTIK (BAMBU)","bambu"),("YASTIK (KAPOK)","kapok")]:
    u=[x for x in us if x.urun_adi==ad][0]; hedef.append(("yastik",d,50,70,u.gecerli_fiyat,ad))
def bom(P,tip,d,en,boy):
    m=O.OzelOlcuMotoru.__new__(O.OzelOlcuMotoru); m.p=P
    spec={"tip":tip,"en_cm":en,"boy_cm":boy,"dolgu":d,"kumas":"pamuk","adet":1}
    olcum={"alan_m2":en*boy/1e4,"cevre_m":2*(en+boy)/100}
    plan=O.kesim_plani(O._parcalar(tip,en,boy,None,"dikdortgen"),dikis=P["dikis_payi_cm"])
    return sum(k["tutar"] for k in m._bom_kalemleri(spec,tip,en,boy,None,"dikdortgen",olcum,plan))
def hata(P,sec=None):
    e=[abs(bom(P,*h[:4])-h[4])/h[4] for h in hedef if sec is None or h[1]==sec]
    return st.mean(e)
print("önce MAPE %", round(100*hata(P),1))
# 1) yastık dolgu yoğunluğu + 2) her dolgu için ₺/kg (koordinat arama)
for tur in range(4):
    best=min([x/10 for x in range(10,41)], key=lambda v: hata({**P,"yastik_dolgu_kg_m2":v})); P["yastik_dolgu_kg_m2"]=best
    for d in ["mikrofiber","pamuk","yun","bambu","kapok","kaz_tuyu"]:
        anah=f"dolgu_{d}"
        P[anah]=min(range(50,6001,10), key=lambda v: hata({**P,anah:v},d))
print("sonra MAPE %", round(100*hata(P),1))
for k in ["yastik_dolgu_kg_m2"]+[f"dolgu_{d}" for d in ["mikrofiber","pamuk","yun","bambu","kapok","kaz_tuyu"]]: print(k,P[k])
for h in hedef: print(f"  {h[5]:28s} katalog {h[4]:8.0f} BOM {bom(P,*h[:4]):8.0f} fark %{100*(bom(P,*h[:4])-h[4])/h[4]:+.1f}")
