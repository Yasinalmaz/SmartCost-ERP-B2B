"""Hafta 9: maliyet tahmini + teklif üretimi uçtan uca entegrasyon testi (gerçek fiyatlı, sızıntısız).

Her katalog ürünü (serisinin en az bir başka ebadı varsa) sırayla katalogdan ÇIKARILIR ve müşteri o ürünü
özel ölçü komutuyla istiyormuş gibi tüm akış çalıştırılır:
    komut → anlama → ölçüp biçme → fiyatlama → maliyet dökümü → teklif metni → doğrulama → PDF
Tahmin edilen baz fiyat, katalogdaki gerçek fiyatla karşılaştırılır (özel üretim farkı hariç).
Aynı ürün için kural tabanlı 'en yakın ebat × boyut oranı' fiyatı da hesaplanır.
Kullanım (backend klasöründe): python araclar/uctan_uca_ozel.py
"""
import json
import random
import statistics as st
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortam import BACKEND, URUNLER, hesapla, motor_kur  # noqa: E402
from ozel_olcu import OlcekModeli  # noqa: E402
from pdf_olustur import teklif_pdf  # noqa: E402
from teklif_metni import BilgiBankasi, teklif_uret  # noqa: E402

random.seed(9)
TIP = {"YATAK": ("yatak", "yatak"), "BAZA": ("baza", "baza"), "BASLIK": ("baslik", "başlık"), "YORGAN": ("yorgan", "yorgan"),
       "NEVRESIM": ("nevresim", "nevresim"), "CARSAF": ("carsaf", "lastikli çarşaf"), "ALEZ": ("alez", "alez"),
       "PIKE": ("pike", "pike"), "BATTANIYE": ("battaniye", "battaniye"), "YATAK PEDI": ("yatak_pedi", "yatak pedi"),
       "BEBEK YATAGI": ("bebek_yatagi", "bebek yatağı")}
KISILIK_SOZ = {"TEK KISILIK": "tek kişilik", "CIFT KISILIK": "çift kişilik", "BATTAL": "battal"}
bilgi = BilgiBankasi()


def komut(u, adet):
    tip, kelime = TIP[u.kategori]
    model = u.model.lower().replace("i̇", "i")
    if u.ebat in KISILIK_SOZ:
        return f"{KISILIK_SOZ[u.ebat]} {model} {kelime} {adet} adet"
    if u.kategori == "BASLIK":
        return f"{model} {kelime} {u.ebat} cm {adet} adet"
    return f"{u.ebat} {model} {kelime} {adet} adet"


def main():
    seri_boyut = defaultdict(set)
    for u in URUNLER:
        o = OlcekModeli.urun_olcusu(u.kategori, u.ebat)
        if o and u.kategori in TIP:
            seri_boyut[(u.kategori, u.model)].add(o)
    adaylar = [u for u in URUNLER if u.kategori in TIP and OlcekModeli.urun_olcusu(u.kategori, u.ebat)
               and len(seri_boyut[(u.kategori, u.model)]) >= 2]
    kayitlar = []
    for u in adaylar:
        motor = motor_kur([x for x in URUNLER if x.id != u.id])
        adet = random.choice([1, 2, 4, 10, 25, 60])
        metin = komut(u, adet)
        t0 = time.perf_counter()
        ayr = motor.komut_ayristir(metin)
        t1 = time.perf_counter()
        k = {"id": u.id, "kategori": u.kategori, "seri": u.model, "ebat": u.ebat, "komut": metin, "adet": adet,
             "gercek": u.gecerli_fiyat, "kalem_sayisi": len(ayr["kalemler"])}
        if len(ayr["kalemler"]) != 1:
            k["durum"] = "anlaşılamadı"
            kayitlar.append(k)
            continue
        spec = ayr["kalemler"][0]
        en, boy = OlcekModeli.urun_olcusu(u.kategori, u.ebat)
        k.update({"tip_dogru": spec["tip"] == TIP[u.kategori][0], "olcu_dogru": spec["en_cm"] == en and (boy is None or spec["boy_cm"] == boy),
                  "seri_dogru": spec.get("model") == u.model, "adet_dogru": spec["adet"] == adet, "bulunan_seri": spec.get("model")})
        f = motor.fiyatla(spec)
        t2 = time.perf_counter()
        if not f["gecerli"]:
            k["durum"] = "geçersiz: " + "; ".join(f["hatalar"])
            kayitlar.append(k)
            continue
        plan = f.get("kesim_plani") or {}
        k.update({"yontem": f["yontem"], "baz": f["fiyat"]["baz_fiyat"], "birim": f["fiyat"]["birim_fiyat"],
                  "parca_sayisi": plan.get("parca_sayisi"), "ek_dikis": plan.get("ek_dikis"),
                  "aralik_disi": any("aralığının dışında" in x for x in f["uyarilar"]),
                  "katalogda_esdeger": bool(f.get("standart_urun"))})
        # kural tabanlı: aynı serinin (ürün çıkarılmış) en yakın ebadı × boyut oranı
        seri = motor.model.modeller.get((u.kategori, spec.get("model") or u.model)) or []
        boyut = en if u.kategori == "BASLIK" else en * boy / 1e4
        if seri:
            yak = min(seri, key=lambda r: abs(r[0] - boyut))
            k["kural"] = yak[1] * boyut / yak[0]
        h = hesapla([{"ozel": spec, "adet": spec["adet"]}], motor)
        t3 = time.perf_counter()
        tk = teklif_uret(h, "Test Müşterisi A.Ş.", f"E2E-{u.id}", datetime(2026, 11, 9), bilgi, mod="sablon")
        t4 = time.perf_counter()
        arsiv = SimpleNamespace(seri_no=f"E2E-{u.id}", musteri_adi="Test Müşterisi A.Ş.", tarih=datetime(2026, 11, 9),
                                malzeme_toplami=h["malzeme_toplami"], operasyon_gideri=h["operasyon_gideri"],
                                kar_marji=h["kar_marji"], toplam_tutar=h["genel_toplam"],
                                kalemler=[SimpleNamespace(urun_adi=x["urun_adi"], adet=x["adet"], birim_fiyat=x["birim_fiyat"], tutar=x["tutar"],
                                                          ozel_detay=json.dumps(x["ozel_detay"], ensure_ascii=False) if x.get("ozel") else None)
                                          for x in h["kalemler"]])
        pdf = teklif_pdf(arsiv, tk)
        t5 = time.perf_counter()
        k.update({"durum": "tamam", "teklif_gecti": tk["dogrulama"]["gecti"], "pdf_bayt": len(pdf),
                  "sure_ms": {"anlama": (t1 - t0) * 1e3, "olcup_bicme_fiyatlama": (t2 - t1) * 1e3, "maliyet_dokumu": (t3 - t2) * 1e3,
                              "teklif_metni_dogrulama": (t4 - t3) * 1e3, "pdf": (t5 - t4) * 1e3}})
        kayitlar.append(k)

    tamam = [k for k in kayitlar if k["durum"] == "tamam"]
    ape = lambda k, a: abs(k[a] / k["gercek"] - 1) * 100
    sonuc = {
        "aday": len(adaylar), "tamamlanan": len(tamam),
        "anlama": {a: sum(k.get(a, False) for k in kayitlar) for a in ("tip_dogru", "olcu_dogru", "seri_dogru", "adet_dogru")},
        "teklif_gecti": sum(k["teklif_gecti"] for k in tamam),
        "katalogda_esdeger": sum(k["katalogda_esdeger"] for k in tamam),
        "mape_model": st.mean(ape(k, "baz") for k in tamam),
        "mdape_model": st.median(ape(k, "baz") for k in tamam),
        "mape_kural": st.mean(ape(k, "kural") for k in tamam if "kural" in k),
        "mdape_kural": st.median(ape(k, "kural") for k in tamam if "kural" in k),
        "ilk10_model": 100 * sum(ape(k, "baz") <= 10 for k in tamam) / len(tamam),
        "ilk10_kural": 100 * sum(ape(k, "kural") <= 10 for k in tamam if "kural" in k) / len(tamam),
        "sure_ms_ort": {a: st.mean(k["sure_ms"][a] for k in tamam) for a in tamam[0]["sure_ms"]},
        "sure_ms_toplam_ort": st.mean(sum(k["sure_ms"].values()) for k in tamam),
        "sure_ms_toplam_p95": sorted(sum(k["sure_ms"].values()) for k in tamam)[int(0.95 * len(tamam))],
        "basarisiz": [{a: k[a] for a in ("komut", "durum")} for k in kayitlar if k["durum"] != "tamam"][:20],
        "seri_hatalari": [{a: k.get(a) for a in ("komut", "seri", "bulunan_seri")} for k in tamam if not k["seri_dogru"]][:20],
    }
    (BACKEND / "araclar" / "uctan_uca_ozel_sonuc.json").write_text(json.dumps(sonuc, ensure_ascii=False, indent=1), encoding="utf-8")
    (BACKEND / "araclar" / "uctan_uca_ozel_kayitlar.json").write_text(json.dumps(kayitlar, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({a: b for a, b in sonuc.items() if a not in ("basarisiz", "seri_hatalari")}, ensure_ascii=False, indent=1))
    print("başarısız örnekler:", sonuc["basarisiz"][:8])
    print("seri hataları:", sonuc["seri_hatalari"][:8])


if __name__ == "__main__":
    main()
