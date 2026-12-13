"""Satış asistanı değerlendirmesi (backend klasöründeyken):  python araclar/asistan_degerlendir.py

1. Niyet modeli: birini-dışarıda-bırak doğruluğu ve niyet bazında doğruluk.
2. Görev tamamlama: örnek müşteri senaryoları uçtan uca oynatılır (veritabanı DEĞİŞMEZ: sipariş adımı taklit edilir),
   her senaryoda beklenen ürün sepete girdi mi ve onaydan sonra sipariş adımına ulaşıldı mı kontrol edilir.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from asistan import NiyetModeli, SatisAsistani  # noqa: E402
from database import SessionLocal, Urun  # noqa: E402

SENARYOLAR = [
    ("Boyun ağrısı + terleme", ["boyun ağrım var ve geceleri terliyorum, yastık lazım", "ilkini alayım", "2 adet",
                               "siparişi tamamla", "evet onaylıyorum"], "YASTIK (SLEEPGEL)"),
    ("Bebek için sıvı geçirmez alez", ["bebeğim için sıvı geçirmez alez lazım 120x200", "hışırtı yapmasın", "1", "3 tane",
                                      "bu kadar", "onaylıyorum"], "SIVI GECIRMEZ"),
    ("Otel, kışlık yorgan", ["otelimiz için 40 adet çift kişilik yorgan lazım, kış için sıcak olsun, tanesi 4000 tl",
                            "en uygununu alayım", "siparişi tamamla", "evet"], "YORGAN"),
    ("Alerjik müşteri", ["alerjim var, yumuşak bir yastık istiyorum", "1", "1 adet", "bitirelim", "evet onaylıyorum"], "YASTIK"),
    ("Serin nevresim", ["yazın sıcak basıyor serin tutan çift kişilik nevresim takımı", "ikincisi", "1", "hepsi bu", "evet"], "NEVRESIM"),
    ("Ekonomik yorgan", ["ucuz bir yorgan lazım tek kişilik", "en ucuzunu alayım", "5", "siparişe geçelim", "tamam onay"], "YORGAN"),
    ("Bel ağrısı + eş hareketi, yatak", ["belim ağrıyor eşim de çok hareket ediyor 160x200 yatak lazım", "ilkini alayım", "1",
                                        "bitir", "evet onaylıyorum"], "YATAK"),
    ("Otel, sert yatak 40 adet", ["otel için 40 adet 90x200 sert yatak, tanesi 8000 tl", "en ucuzunu alayım", "siparişi tamamla",
                                 "evet"], "YATAK"),
    ("Yatak + aynı seri baza", ["160x200 ortopedik yatak", "1", "1", "baza da bakalım", "yatağımla aynı seri olsun", "1", "1",
                               "bitir", "onaylıyorum"], "BAZA"),
    ("Yatak-baza-başlık seti", ["yatak baza başlık seti istiyorum 180x200", "havuzlu olsun", "1", "1", "bu kadar", "evet"], "SET"),
    ("Başlık 180", ["180 lik başlık arıyorum", "premium olsun", "1", "1", "siparişi tamamla", "evet"], "BASLIK"),
    ("Tek kelime: yatak", ["yatak", "1", "160x200", "1", "bitir", "evet onaylıyorum"], "YATAK"),
    ("Tek kelime + ihtiyaç: yastık", ["yastık", "boyun desteği", "1", "2", "bitir", "evet"], "YASTIK"),
    ("Yazım hatası: yorgn", ["yorgn", "2", "çift kişilik", "1", "bitir", "evet"], "YORGAN"),
    ("'Yeni ürün ekle' sepeti korur", ["yastık", "1", "1", "Yeni ürün ekle", "yorgan", "1", "tek kişilik", "1", "bitir", "evet"],
     "YASTIK"),
]


def niyet_raporu(a: SatisAsistani):
    veri = [(n, m) for n, ms in a.niyet.ornekler.items() for m in ms]
    dogru, toplam = Counter(), Counter()
    for i, (n, m) in enumerate(veri):
        g = NiyetModeli.__new__(NiyetModeli)
        g._egit(veri[:i] + veri[i + 1:])
        toplam[n] += 1
        dogru[n] += g.olasiliklar(m)[0][0] == n
    print(f"Niyet modeli · {len(veri)} örnek · LOO doğruluk %{a.niyet.loo_dogruluk * 100:.1f}")
    for n in sorted(toplam):
        print(f"  {n:12} %{dogru[n] / toplam[n] * 100:5.1f}  ({dogru[n]}/{toplam[n]})")


def senaryo_raporu(a: SatisAsistani):
    db = SessionLocal()
    try:
        urunler = db.query(Urun).filter(Urun.kategori.in_(["ALEZ", "CARSAF", "PIKE", "YASTIK", "YASTIK KILIFI", "YORGAN",
                                                             "NEVRESIM", "YATAK", "BAZA", "BASLIK", "SET", "YATAK PEDI"])).all()
        fiyat = {u.id: u for u in urunler}

        def hesapla(kalemler):
            satir = [{"urun_id": i, "urun_adi": fiyat[i].urun_adi, "adet": n, "birim_fiyat": fiyat[i].gecerli_fiyat,
                      "tutar": round(fiyat[i].gecerli_fiyat * n, 2)} for i, n in kalemler]
            m = round(sum(s["tutar"] for s in satir), 2)
            o = round(m * 0.15, 2)
            k = round((m + o) * 0.2, 2)
            return {"kalemler": satir, "stok_hatalari": [], "malzeme_toplami": m, "operasyon_gideri": o, "kar_marji": k,
                    "genel_toplam": round(m + o + k, 2)}

        basarili = 0
        print("\nGörev tamamlama (uçtan uca senaryolar)")
        for ad, mesajlar, beklenen in SENARYOLAR:
            alinan = {}

            def siparis_ver(kalemler, talep):
                alinan["kalemler"] = kalemler
                return {"id": 0, "seri_no": "TEST", "toplam_tutar": hesapla(kalemler)["genel_toplam"]}

            sid = None
            for m in mesajlar:
                c = a.mesaj(sid, -1, m, urunler, hesapla, siparis_ver)
                sid = c["sohbet_id"]
            ok = bool(alinan) and any(beklenen in fiyat[i].urun_adi for i, _ in alinan["kalemler"])
            basarili += ok
            urun = ", ".join(f"{n}× {fiyat[i].urun_adi}" for i, n in alinan.get("kalemler", [])) or "sipariş oluşmadı"
            print(f"  {'✓' if ok else '✗'} {ad:32} {len(mesajlar)} mesaj · {urun}")
        print(f"Başarı: {basarili}/{len(SENARYOLAR)}")
    finally:
        db.close()


if __name__ == "__main__":
    asistan = SatisAsistani()
    niyet_raporu(asistan)
    senaryo_raporu(asistan)
