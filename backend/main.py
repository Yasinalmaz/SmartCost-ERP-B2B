"""SmartCost ERP & B2B Portalı - FastAPI sunucusu.

Çalıştırma (backend klasöründeyken):  python -m uvicorn main:app --reload
Dokümantasyon / test ekranı:          http://127.0.0.1:8000/docs

Demo hesaplar:
    Yönetici : admin@smartcost.com       / admin123
    Müşteri  : satinalma@yildizotel.com  / 123456
"""
import hashlib
import hmac
import json
import re
import secrets
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import (SIPARIS_DURUMLARI, KayitDogrulama, Kullanici, OzelParametre, SessionLocal, TeklifArsivi,
                      TeklifKalemi, Urun, get_db, sifre_ozeti, veritabanini_hazirla)
from eposta import EpostaHatasi, demo_modu, dogrulama_kodu_gonder
from nlp import Ayristirici
from asistan import SatisAsistani
from gorsel import GERCEK_KLASORU, GORSEL_KLASORU, gorsel_yolu
from teklif_metni import BilgiBankasi, teklif_uret
import yz_fiyat
from yz_fiyat.tanim import (AKSESUARLAR as YZ_AKSESUAR, DOLGULAR as YZ_DOLGU, ISCILIK as YZ_ISCILIK, KUMASLAR as YZ_KUMAS,
                            MUSTERI as YZ_MUSTERI, TIPLER as YZ_TIPLER, UYGUN as YZ_UYGUN, YAYLAR as YZ_YAY,
                            formul_fiyati, ozet_metni as yz_ozet, parametreleri_uygula as yz_parametre_uygula,
                            tamamla as yz_tamamla)
from ozel_olcu import (DOLGU_KELIMELERI, KUMAS_KELIMELERI, MALZEME_ADLARI, SUNGER_KELIMELERI, TIPLER,
                       OzelOlcuMotoru)

# ------------------------------------------------------------------ iş kuralları
OPERASYON_ORANI = 0.15   # işçilik / operasyon gideri
KAR_ORANI = 0.20         # şirket kâr marjı
KRITIK_STOK = 20
GIZLI_ANAHTAR = b"smartcost-gedik-2026"   # oturum anahtarlarını imzalamak için

app = FastAPI(title="SmartCost ERP & B2B Portalı", version="3.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
GERCEK_KLASORU.mkdir(parents=True, exist_ok=True)
# ürün görselleri: üretilmiş 3B stüdyo görselleri + (varsa) gerçek fotoğraflar (gorsel.py)
app.mount("/gorseller", StaticFiles(directory=GORSEL_KLASORU), name="gorseller")
# etkileşimli 3B önizleme (three.js): Flutter web bunu iframe olarak gömer (web3d/onizleme.html)
# Windows kayıt defteri .js dosyalarını text/plain bildirebilir; tarayıcı ES modüllerini o zaman yüklemez.
import mimetypes  # noqa: E402
mimetypes.add_type("text/javascript", ".js")
app.mount("/3b", StaticFiles(directory=GORSEL_KLASORU.parent.parent / "web3d"), name="web3d")

veritabanini_hazirla()
_db = SessionLocal()
ayristirici = Ayristirici(_db.query(Urun).all())
_db.close()


def _motor_kur() -> OzelOlcuMotoru:
    """Özel ölçü motorunu güncel katalog fiyatları ve parametrelerle (yeniden) kurar."""
    db = SessionLocal()
    try:
        parametreler = {p.anahtar: p.deger for p in db.query(OzelParametre).all()}
        yz_parametre_uygula(parametreler)      # yapay zekâ ekranındaki formül de aynı birim fiyatları kullanır
        return OzelOlcuMotoru(db.query(Urun).all(), parametreler)
    finally:
        db.close()


ozel_motor = _motor_kur()
satis_asistani = SatisAsistani()   # sohbetle ihtiyaç analizi, öneri ve sözlü onayla sipariş (asistan.py)
yz_fiyat.baslat()                  # yapay zekâ fiyat motoru arka planda yüklenir (model yoksa bir kez eğitilir)
satis_asistani.yz_motor = yz_fiyat.motor
bilgi_bankasi = BilgiBankasi()   # teklif metninde kullanılabilecek doğrulanmış kurumsal bilgiler (veri/bilgi_bankasi.json)


# ------------------------------------------------------------------ şemalar
class GirisIstegi(BaseModel):
    eposta: str
    sifre: str


class KayitIstegi(BaseModel):
    eposta: str
    sifre: str = Field(min_length=6)
    ad_soyad: str
    firma: str


class KodDogrulamaIstegi(BaseModel):
    eposta: str
    kod: str


class MetinIstegi(BaseModel):
    talep: str


class OzelOlcuSpec(BaseModel):
    """Özel ölçü ürün tanımı (formdan ya da komut ayrıştırmadan gelir)."""
    tip: str
    en_cm: Optional[float] = None
    boy_cm: Optional[float] = None
    yukseklik_cm: Optional[float] = None
    sekil: str = "dikdortgen"
    kumas: Optional[str] = None
    dolgu: Optional[str] = None
    sunger: Optional[str] = None
    model: Optional[str] = None
    adet: int = Field(default=1, gt=0)


class YzSpec(BaseModel):
    """Yapay zekâ fiyat analizi için özel üretim ürün tanımı (yz_fiyat/tanim.py)."""
    tip: str
    en_cm: Optional[float] = None
    boy_cm: Optional[float] = None
    yukseklik_cm: Optional[float] = None
    kumas: Optional[str] = None
    dolgu: Optional[str] = None
    yay: Optional[str] = None
    katman: Optional[int] = None
    cekmece: Optional[int] = None
    havuz: Optional[bool] = None
    dugme: Optional[int] = None
    iscilik: Optional[int] = None
    aksesuar: Optional[list[str]] = None
    adet: int = Field(default=1, gt=0)
    acil: Optional[bool] = None
    musteri: Optional[str] = None


class SepetKalemi(BaseModel):
    urun_id: Optional[int] = None          # katalog ürünü
    ozel: Optional[OzelOlcuSpec] = None    # ya da özel ölçü ürünü
    yz: Optional[YzSpec] = None            # ya da yapay zekâ ile fiyatlanan özel üretim
    kaynak: str = "ai"                     # yz kaleminde fiyat kaynağı: ai | formul
    adet: int = Field(gt=0)


class ParametreGuncelle(BaseModel):
    degerler: dict[str, float]


class SepetIstegi(BaseModel):
    kalemler: list[SepetKalemi]
    talep: str = ""          # akıllı siparişten geldiyse orijinal metin


class TeklifMetniIstegi(SepetIstegi):
    musteri_adi: str = ""
    mod: str = "otomatik"    # sablon | llm | otomatik


class UrunGuncelle(BaseModel):
    birim_fiyati: Optional[float] = Field(default=None, gt=0)
    stok_adedi: Optional[int] = Field(default=None, ge=0)


class DurumGuncelle(BaseModel):
    durum: str


class PersonelIstegi(BaseModel):
    eposta: str
    ad_soyad: str
    sifre: str = Field(min_length=8)


class HesapDurumu(BaseModel):
    aktif: bool


class TalepIstegi(BaseModel):     # eski (tek adımlı) uç noktalar için
    musteri_adi: str
    talep: str


# ------------------------------------------------------------------ oturum
def _imza(kullanici_id: int) -> str:
    return hmac.new(GIZLI_ANAHTAR, str(kullanici_id).encode(), hashlib.sha256).hexdigest()[:32]


def _token(k: Kullanici) -> str:
    return f"{k.id}.{_imza(k.id)}"


def aktif_kullanici(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> Kullanici:
    try:
        kid, imza = authorization.removeprefix("Bearer ").split(".")
        assert hmac.compare_digest(imza, _imza(int(kid)))
        k = db.get(Kullanici, int(kid))
        assert k is not None and k.aktif     # pasifleştirilen hesabın oturumu da hemen geçersiz olur
        return k
    except Exception:
        raise HTTPException(401, "Oturum geçersiz, lütfen tekrar giriş yapın.")


def yonetici(k: Kullanici = Depends(aktif_kullanici)) -> Kullanici:
    if k.rol != "yonetici":
        raise HTTPException(403, "Bu işlem için yönetici yetkisi gerekir.")
    return k


def _kullanici_json(k: Kullanici) -> dict:
    return {"id": k.id, "eposta": k.eposta, "ad_soyad": k.ad_soyad, "firma": k.firma, "rol": k.rol}


# ------------------------------------------------------------------ yardımcılar
def _urun_json(u: Urun) -> dict:
    return {"id": u.id, "kategori": u.kategori, "model": u.model, "ebat": u.ebat,
            "urun_adi": u.urun_adi, "liste_fiyati": u.birim_fiyati,
            "indirimli_fiyat": u.indirimli_fiyat, "fiyat": u.gecerli_fiyat, "stok": u.stok_adedi,
            "gorsel": gorsel_yolu(u.kategori, u.model, satis_asistani.kb)}


def _ozel_satir(spec: dict, adet: int) -> dict:
    """Özel ölçü kalemini sunucuda yeniden fiyatlar (istemciden gelen fiyata güvenilmez)."""
    sonuc = ozel_motor.fiyatla({**spec, "adet": adet})
    if not sonuc["gecerli"]:
        raise HTTPException(422, {"mesaj": "Özel ölçü geçersiz", "detay": sonuc["hatalar"]})
    birim = sonuc["fiyat"]["birim_fiyat"]
    return {"id": None, "urun_id": None, "ozel": True, "kategori": "OZEL URETIM", "model": sonuc.get("model"),
            "ebat": "", "urun_adi": sonuc["urun_adi"], "liste_fiyati": birim, "indirimli_fiyat": None,
            "fiyat": birim, "stok": None, "adet": adet, "birim_fiyat": birim, "tutar": round(birim * adet, 2),
            "ozel_detay": sonuc}


def _yz_satir(spec: dict, adet: int, kaynak: str = "ai") -> dict:
    """Yapay zekâ ile fiyatlanan özel üretim kalemi. Fiyat sunucuda yeniden hesaplanır (istemciye güvenilmez).
    Seçilen satış fiyatı (yapay zekâ ya da formül) teklif hesabında %15 operasyon + %20 kâr eklendikten sonra
    aynı tutara ulaşacak şekilde baz bedele çevrilir."""
    s = yz_tamamla({**spec, "adet": adet})
    f = formul_fiyati(s)
    r = None
    if kaynak != "formul" and yz_fiyat.motor.hazir:
        r = yz_fiyat.motor.analiz(s, senaryo=False, benzer=False)
    satis = r["ai"]["satis_fiyati"] if r else f["satis_fiyati"]
    baz = round(satis / ((1 + OPERASYON_ORANI) * (1 + KAR_ORANI)), 2)
    t = YZ_TIPLER[s["tip"]]
    ad = f"ÖZEL ÜRETİM {t['ad'].upper()} {s['en_cm']:g}x{s['boy_cm']:g}" + (f"x{s['yukseklik_cm']:g}" if s["yukseklik_cm"] else "") + " cm"
    yontem_adi = f"Yapay zekâ fiyat tahmini ({r['ai']['model']})" if r else "Formül (malzeme listesi + standart işçilik)"
    def para(x):
        return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " TL"
    aciklama = (f"birim satış {para(satis)} (formül {para(f['satis_fiyati'])}), tahmin güveni %{r['guven']['puan']}"
                if r else f"birim satış {para(f['satis_fiyati'])}")
    detay = {"spec": {**s, "tip": s["tip"]}, "yontem": "yapay_zeka" if r else "formul", "yontem_adi": yontem_adi,
             "model": None, "standart_urun": False, "olcum": {"alan_m2": round(s["en_cm"] * s["boy_cm"] / 1e4, 3)},
             "kesim_plani": None, "malzeme_listesi": [], "ozet": yz_ozet(s),
             "fiyat": {"baz_fiyat": baz, "baz_aciklama": aciklama, "yukseklik_carpani": 1.0, "ozel_uretim_farki": 0.0,
                       "birim_fiyat": baz, "beklenen_hata_yuzde": (r or {}).get("model_ozet", {}).get("ai_MAPE"), "beta": None},
             "yz": {"kaynak": "ai" if r else "formul", "formul": f, "satis_fiyati": satis,
                    "ai": r["ai"] if r else None, "guven": r["guven"] if r else None,
                    "aciklama": (r.get("aciklama") or {}).get("cumle") if r else None}}
    return {"id": None, "urun_id": None, "ozel": True, "kategori": "OZEL URETIM", "model": None, "ebat": "",
            "urun_adi": ad, "liste_fiyati": baz, "indirimli_fiyat": None, "fiyat": baz, "stok": None, "adet": adet,
            "birim_fiyat": baz, "tutar": round(baz * adet, 2), "ozel_detay": detay}


def _hesapla(kalemler: list, db: Session) -> dict:
    """Maliyet dökümü üretir. Veritabanını değiştirmez.

    kalemler: (urun_id, adet) demetleri ya da {"ozel": spec, "adet": n} sözlükleri.
    """
    birlesik: dict[int, int] = defaultdict(int)
    ozel_satirlar = []
    for k in kalemler:
        if isinstance(k, dict) and k.get("yz"):
            ozel_satirlar.append(_yz_satir(k["yz"], k["adet"], k.get("kaynak", "ai")))
            continue
        if isinstance(k, dict):
            satir = _ozel_satir(k["ozel"], k["adet"])
            if satir["ozel_detay"].get("standart_urun"):        # istenen ölçü katalogda birebir var -> stoklu ürün
                birlesik[satir["ozel_detay"]["katalog_urun_id"]] += k["adet"]
            else:
                ozel_satirlar.append(satir)
        else:
            birlesik[k[0]] += k[1]

    satirlar, stok_hatalari = [], []
    for urun_id, adet in birlesik.items():
        u = db.get(Urun, urun_id)
        if not u:
            raise HTTPException(404, f"Ürün bulunamadı: {urun_id}")
        tutar = round(u.gecerli_fiyat * adet, 2)
        satirlar.append({**_urun_json(u), "urun_id": u.id, "adet": adet,
                         "birim_fiyat": u.gecerli_fiyat, "tutar": tutar})
        if adet > u.stok_adedi:
            stok_hatalari.append(f"{u.urun_adi}: istenen {adet}, stokta {u.stok_adedi}")
    satirlar += ozel_satirlar                      # özel üretim siparişe göre yapılır, stok kontrolü yok

    malzeme = round(sum(s["tutar"] for s in satirlar), 2)
    operasyon = round(malzeme * OPERASYON_ORANI, 2)
    ara_toplam = round(malzeme + operasyon, 2)
    kar = round(ara_toplam * KAR_ORANI, 2)
    return {
        "kalemler": satirlar, "stok_hatalari": stok_hatalari,
        "malzeme_toplami": malzeme, "operasyon_gideri": operasyon, "ara_toplam": ara_toplam,
        "kar_marji": kar, "genel_toplam": round(ara_toplam + kar, 2),
        "operasyon_orani": OPERASYON_ORANI, "kar_orani": KAR_ORANI,
    }


def _siparis_olustur(hesap: dict, musteri_adi: str, talep: str, kullanici_id, db: Session) -> TeklifArsivi:
    if not hesap["kalemler"]:
        raise HTTPException(422, "Sepet boş.")
    if hesap["stok_hatalari"]:
        raise HTTPException(409, {"mesaj": "Yetersiz stok", "detay": hesap["stok_hatalari"]})
    t = TeklifArsivi(
        kullanici_id=kullanici_id, musteri_adi=musteri_adi, talep=talep or "Sepet siparişi",
        malzeme_toplami=hesap["malzeme_toplami"], operasyon_gideri=hesap["operasyon_gideri"],
        kar_marji=hesap["kar_marji"], toplam_tutar=hesap["genel_toplam"],
    )
    for k in hesap["kalemler"]:
        if k.get("ozel"):
            t.kalemler.append(TeklifKalemi(urun_id=None, urun_adi=k["urun_adi"], adet=k["adet"], birim_fiyat=k["birim_fiyat"],
                                           tutar=k["tutar"], ozel_detay=json.dumps(k["ozel_detay"], ensure_ascii=False)))
            continue
        db.get(Urun, k["urun_id"]).stok_adedi -= k["adet"]
        t.kalemler.append(TeklifKalemi(urun_id=k["urun_id"], urun_adi=k["urun_adi"], adet=k["adet"],
                                       birim_fiyat=k["birim_fiyat"], tutar=k["tutar"]))
    db.add(t)
    db.flush()
    t.seri_no = f"SYN-{datetime.now().year}-{t.id:04d}"
    db.commit()
    return t


def _siparis_json(t: TeklifArsivi, detay: bool = False) -> dict:
    d = {"id": t.id, "seri_no": t.seri_no, "musteri_adi": t.musteri_adi, "durum": t.durum,
         "toplam_tutar": t.toplam_tutar, "kalem_sayisi": len(t.kalemler),
         "urun_adedi": sum(k.adet for k in t.kalemler),
         "tarih": t.tarih.isoformat(timespec="seconds")}
    if detay:
        d.update({
            "talep": t.talep, "malzeme_toplami": t.malzeme_toplami,
            "operasyon_gideri": t.operasyon_gideri, "kar_marji": t.kar_marji,
            "kalemler": [{"urun_id": k.urun_id, "urun_adi": k.urun_adi, "adet": k.adet,
                          "birim_fiyat": k.birim_fiyat, "tutar": k.tutar, "ozel": k.ozel_detay is not None,
                          "ozel_detay": json.loads(k.ozel_detay) if k.ozel_detay else None} for k in t.kalemler],
        })
    return d


# ================================================================== GENEL
@app.get("/")
def ana_sayfa():
    return {"mesaj": "SmartCost ERP çalışıyor. Test için /docs adresine gidin."}


# Müşteri ve yönetici girişleri ayrı uç noktalardan yapılır (rol bazlı erişim).
# Yönetici girişinde art arda 5 hatalı denemede hesap 15 dakika kilitlenir.
YONETICI_DENEME_SINIRI = 5
YONETICI_KILIT_SURESI = timedelta(minutes=15)
_hatali_denemeler: dict[str, list] = {}       # e-posta -> [hatalı deneme sayısı, kilit bitiş zamanı]


def _giris_yap(istek: GirisIstegi, rol: str, db: Session) -> dict:
    eposta = istek.eposta.strip().lower()
    simdi = datetime.now()
    kayit = _hatali_denemeler.get(eposta) if rol == "yonetici" else None
    if kayit and kayit[1] and kayit[1] > simdi:
        dakika = max(1, int((kayit[1] - simdi).total_seconds() // 60) + 1)
        raise HTTPException(423, f"Çok sayıda hatalı deneme nedeniyle giriş {dakika} dakika kilitlendi.")

    k = db.query(Kullanici).filter(Kullanici.eposta == eposta).first()
    if not k or k.sifre_hash != sifre_ozeti(istek.sifre):
        if rol == "yonetici":
            kayit = _hatali_denemeler.setdefault(eposta, [0, None])
            if kayit[1] and kayit[1] <= simdi:            # süresi dolmuş kilit: sayaç sıfırdan başlar
                kayit[:] = [0, None]
            kayit[0] += 1
            kalan = YONETICI_DENEME_SINIRI - kayit[0]
            if kalan <= 0:
                kayit[1] = simdi + YONETICI_KILIT_SURESI
                raise HTTPException(423, "Çok sayıda hatalı deneme nedeniyle giriş 15 dakika kilitlendi.")
            raise HTTPException(401, f"E-posta veya şifre hatalı. Kalan deneme hakkı: {kalan}.")
        raise HTTPException(401, "E-posta veya şifre hatalı.")
    if k.rol != rol:
        # şifre doğru ama yanlış giriş sayfası: hesap türü yalnızca doğru şifreyle öğrenilebilir
        hedef = "yönetim paneli girişini" if k.rol == "yonetici" else "müşteri portalı girişini"
        raise HTTPException(403, f"Bu hesap bu giriş sayfasından kullanılamaz. Lütfen {hedef} kullanın.")
    if not k.aktif:
        raise HTTPException(403, "Bu hesap pasif durumda. Lütfen yöneticinizle iletişime geçin.")
    _hatali_denemeler.pop(eposta, None)
    return {"token": _token(k), "kullanici": _kullanici_json(k)}


@app.post("/giris/musteri")
def musteri_girisi(istek: GirisIstegi, db: Session = Depends(get_db)):
    """Müşteri portalı girişi: yalnızca müşteri hesaplarını kabul eder."""
    return _giris_yap(istek, "musteri", db)


@app.post("/giris/yonetici")
def yonetici_girisi(istek: GirisIstegi, db: Session = Depends(get_db)):
    """Yönetim paneli girişi: yalnızca yönetici hesaplarını kabul eder; 5 hatalı denemede 15 dakika kilit."""
    return _giris_yap(istek, "yonetici", db)


# Müşteri kaydı iki adımlıdır: 1) e-postaya 6 haneli kod gönderilir, 2) kod doğrulanınca hesap oluşur.
KOD_GECERLILIK = timedelta(minutes=10)
KOD_TEKRAR_BEKLEME = timedelta(seconds=60)
KOD_DENEME_SINIRI = 5


def _kod_ozeti(eposta: str, kod: str) -> str:
    return hmac.new(GIZLI_ANAHTAR, f"{eposta}:{kod}".encode(), hashlib.sha256).hexdigest()


@app.post("/kayit/kod-gonder")
def kayit_kod_gonder(istek: KayitIstegi, db: Session = Depends(get_db)):
    """Kayıt bilgilerini geçici olarak saklar ve e-posta adresine 6 haneli doğrulama kodu gönderir."""
    eposta = istek.eposta.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", eposta):
        raise HTTPException(422, "Geçerli bir e-posta adresi girin.")
    if not istek.ad_soyad.strip() or not istek.firma.strip():
        raise HTTPException(422, "Ad soyad ve firma unvanı gerekli.")
    if db.query(Kullanici).filter(Kullanici.eposta == eposta).first():
        raise HTTPException(409, "Bu e-posta ile kayıtlı bir hesap var.")
    simdi = datetime.now()
    bekleyen = db.get(KayitDogrulama, eposta)
    if bekleyen and simdi - bekleyen.son_gonderim < KOD_TEKRAR_BEKLEME:
        kalan = int((KOD_TEKRAR_BEKLEME - (simdi - bekleyen.son_gonderim)).total_seconds()) + 1
        raise HTTPException(429, f"Yeni kod istemek için {kalan} saniye bekleyin.")
    kod = f"{secrets.randbelow(10 ** 6):06d}"
    if bekleyen is None:
        bekleyen = KayitDogrulama(eposta=eposta)
        db.add(bekleyen)
    bekleyen.kod_ozeti = _kod_ozeti(eposta, kod)
    bekleyen.sifre_hash = sifre_ozeti(istek.sifre)
    bekleyen.ad_soyad = istek.ad_soyad.strip()
    bekleyen.firma = istek.firma.strip()
    bekleyen.son_gecerlilik = simdi + KOD_GECERLILIK
    bekleyen.son_gonderim = simdi
    bekleyen.hatali_deneme = 0
    try:
        gonderildi = dogrulama_kodu_gonder(eposta, bekleyen.ad_soyad, kod, int(KOD_GECERLILIK.total_seconds() // 60))
    except EpostaHatasi as e:
        db.rollback()
        raise HTTPException(502, str(e))
    db.commit()
    return {"eposta": eposta, "demo": not gonderildi, "gecerlilik_dk": int(KOD_GECERLILIK.total_seconds() // 60),
            "tekrar_bekleme_sn": int(KOD_TEKRAR_BEKLEME.total_seconds())}


@app.post("/kayit/dogrula")
def kayit_dogrula(istek: KodDogrulamaIstegi, db: Session = Depends(get_db)):
    """Kod doğruysa müşteri hesabını oluşturur ve oturum açar."""
    eposta = istek.eposta.strip().lower()
    bekleyen = db.get(KayitDogrulama, eposta)
    if bekleyen is None:
        raise HTTPException(404, "Bu e-posta için bekleyen bir kayıt yok. Lütfen yeniden kod isteyin.")
    if datetime.now() > bekleyen.son_gecerlilik:
        raise HTTPException(410, "Kodun süresi doldu. Lütfen yeni kod isteyin.")
    if bekleyen.hatali_deneme >= KOD_DENEME_SINIRI:
        raise HTTPException(429, "Çok sayıda hatalı deneme yapıldı. Lütfen yeni kod isteyin.")
    if not hmac.compare_digest(bekleyen.kod_ozeti, _kod_ozeti(eposta, istek.kod.strip())):
        bekleyen.hatali_deneme += 1
        db.commit()
        kalan = KOD_DENEME_SINIRI - bekleyen.hatali_deneme
        if kalan <= 0:
            raise HTTPException(429, "Çok sayıda hatalı deneme yapıldı. Lütfen yeni kod isteyin.")
        raise HTTPException(400, f"Kod hatalı. Kalan deneme hakkı: {kalan}.")
    if db.query(Kullanici).filter(Kullanici.eposta == eposta).first():
        db.delete(bekleyen)
        db.commit()
        raise HTTPException(409, "Bu e-posta ile kayıtlı bir hesap var.")
    k = Kullanici(eposta=eposta, sifre_hash=bekleyen.sifre_hash, ad_soyad=bekleyen.ad_soyad,
                  firma=bekleyen.firma, rol="musteri", aktif=True, kayit_tarihi=datetime.now())
    db.add(k)
    db.delete(bekleyen)
    db.commit()
    return {"token": _token(k), "kullanici": _kullanici_json(k)}


@app.get("/kayit/eposta-durumu")
def eposta_durumu():
    """E-posta servisi yapılandırılmış mı (demo modunda kod terminale yazılır)."""
    return {"demo": demo_modu()}


@app.get("/kategoriler")
def kategoriler(db: Session = Depends(get_db)):
    rows = db.query(Urun.kategori, func.count(func.distinct(Urun.model))).group_by(Urun.kategori).all()
    return sorted([{"kategori": k, "model_sayisi": n} for k, n in rows], key=lambda x: -x["model_sayisi"])


@app.get("/katalog")
def katalog(kategori: str = "", q: str = "", siralama: str = "onerilen", db: Session = Depends(get_db)):
    """Ürünleri model bazında gruplar; her modelin ebat seçenekleri 'varyantlar' içindedir."""
    sorgu = db.query(Urun)
    if kategori:
        sorgu = sorgu.filter(Urun.kategori == kategori.upper())
    if q:
        for kelime in q.upper().split():
            sorgu = sorgu.filter(Urun.urun_adi.like(f"%{kelime}%"))

    gruplar: dict[tuple, dict] = {}
    for u in sorgu.order_by(Urun.id).all():
        anahtar = (u.kategori, u.model)
        g = gruplar.setdefault(anahtar, {"anahtar": f"{u.kategori}|{u.model}", "kategori": u.kategori,
                                         "model": u.model, "varyantlar": [],
                                         "gorsel": gorsel_yolu(u.kategori, u.model, satis_asistani.kb)})
        g["varyantlar"].append({"id": u.id, "ebat": u.ebat, "urun_adi": u.urun_adi,
                                "liste_fiyati": u.birim_fiyati, "indirimli_fiyat": u.indirimli_fiyat,
                                "fiyat": u.gecerli_fiyat, "stok": u.stok_adedi})
    sonuc = []
    for g in gruplar.values():
        fiyatlar = [v["fiyat"] for v in g["varyantlar"]]
        g["min_fiyat"], g["max_fiyat"] = min(fiyatlar), max(fiyatlar)
        g["kampanyali"] = any(v["indirimli_fiyat"] for v in g["varyantlar"])
        g["toplam_stok"] = sum(v["stok"] for v in g["varyantlar"])
        sonuc.append(g)
    if siralama == "artan":
        sonuc.sort(key=lambda g: g["min_fiyat"])
    elif siralama == "azalan":
        sonuc.sort(key=lambda g: -g["min_fiyat"])
    elif siralama == "ad":
        sonuc.sort(key=lambda g: g["model"])
    return sonuc


@app.get("/urunler")
def urunler(q: str = "", kategori: str = "", limit: int = 50, db: Session = Depends(get_db)):
    sorgu = db.query(Urun)
    if kategori:
        sorgu = sorgu.filter(Urun.kategori == kategori.upper())
    if q:
        sorgu = sorgu.filter(Urun.urun_adi.like(f"%{q.upper()}%"))
    return [_urun_json(u) for u in sorgu.limit(limit).all()]


# ================================================================== MÜŞTERİ
@app.post("/metin-ayristir")
def metin_ayristir(istek: MetinIstegi, db: Session = Depends(get_db)):
    """Akıllı sipariş: serbest metni sepete eklenebilir kalemlere çevirir."""
    sonuc = ayristirici.ayristir(istek.talep)
    kalemler = []
    for k in sonuc["kalemler"]:
        u = db.get(Urun, k["urun_id"])
        kalemler.append({**_urun_json(u), "adet": k["adet"], "kaynak_metin": k["kaynak_metin"]})
    # katalogda olmayan ölçüler özel ölçü motoruna yönlendirilir (ör. "golden yatak 175x210")
    ozel_kalemler, anlasilmayan = [], []
    for parca in sonuc["anlasilmayan"]:
        ozel = [ozel_motor.fiyatla(s) for s in ozel_motor.komut_ayristir(parca)["kalemler"]]
        ozel = [o for o in ozel if o["gecerli"] and o["spec"].get("en_cm")]
        if ozel:
            ozel_kalemler += [{**o, "adet": o["spec"]["adet"], "kaynak_metin": parca} for o in ozel]
        else:
            anlasilmayan.append(parca)
    return {"kalemler": kalemler, "ozel_kalemler": ozel_kalemler, "anlasilmayan": anlasilmayan}


def _istek_kalemleri(kalemler: list[SepetKalemi]) -> list:
    sonuc = []
    for k in kalemler:
        if k.yz is not None:
            sonuc.append({"yz": k.yz.model_dump(exclude={"adet"}, exclude_none=True), "adet": k.adet, "kaynak": k.kaynak})
        elif k.ozel is not None:
            sonuc.append({"ozel": k.ozel.model_dump(exclude={"adet"}), "adet": k.adet})
        elif k.urun_id is not None:
            sonuc.append((k.urun_id, k.adet))
        else:
            raise HTTPException(422, "Her kalemde urun_id ya da ozel tanımı olmalı.")
    return sonuc


@app.post("/sepet/teklif")
def sepet_teklif(istek: SepetIstegi, db: Session = Depends(get_db)):
    """1. aşama: ön izleme. Stoktan hiçbir şey düşmez."""
    return _hesapla(_istek_kalemleri(istek.kalemler), db)


@app.post("/sepet/onayla")
def sepet_onayla(istek: SepetIstegi, k: Kullanici = Depends(aktif_kullanici), db: Session = Depends(get_db)):
    """2. aşama: stok düşülür, sipariş arşive yazılır."""
    hesap = _hesapla(_istek_kalemleri(istek.kalemler), db)
    t = _siparis_olustur(hesap, k.firma or k.ad_soyad, istek.talep, k.id, db)
    return _siparis_json(t, detay=True)


# ================================================================== SATIŞ ASİSTANI (sohbet)
class AsistanMesaji(BaseModel):
    sohbet_id: Optional[str] = None
    mesaj: str = Field(default="", max_length=600)


@app.post("/asistan/mesaj")
def asistan_mesaj(istek: AsistanMesaji, k: Kullanici = Depends(aktif_kullanici), db: Session = Depends(get_db)):
    """Satış asistanına bir mesaj gönderir. Asistan ihtiyacı çıkarır, ürün önerir; müşteri açıkça onay verdiğinde
    siparişi oluşturur (fiyat/toplam yalnızca _hesapla'dan, kayıt _siparis_olustur ile)."""
    yz_fiyat.baslat()   # yapay zekâ fiyat motoru hazır değilse yeniden yüklemeyi dener
    urunler = db.query(Urun).filter(Urun.kategori.in_(["ALEZ", "CARSAF", "PIKE", "YASTIK", "YASTIK KILIFI", "YORGAN",
                                                         "NEVRESIM", "YATAK", "BAZA", "BASLIK", "SET", "YATAK PEDI"])).all()

    def hesapla(kalemler):
        return _hesapla(kalemler, db)

    def siparis_ver(kalemler, talep):
        t = _siparis_olustur(_hesapla(kalemler, db), k.firma or k.ad_soyad, talep, k.id, db)
        return _siparis_json(t, detay=True)

    return satis_asistani.mesaj(istek.sohbet_id, k.id, istek.mesaj, urunler, hesapla, siparis_ver)


@app.post("/asistan/sifirla")
def asistan_sifirla(istek: AsistanMesaji, k: Kullanici = Depends(aktif_kullanici)):
    satis_asistani.sifirla(istek.sohbet_id, k.id)
    return {"tamam": True}


@app.get("/asistan/model")
def asistan_model():
    """Asistanın kullandığı modellerin özeti (niyet sınıflandırıcı doğruluğu, bilgi bankası boyutu, LLM durumu)."""
    return satis_asistani.model_bilgisi()


def _arsiv_hesap(t: TeklifArsivi, db: Session) -> dict:
    """Arşivdeki siparişten teklif metni üretimi için hesap sözlüğünü yeniden kurar (fiyatlar sipariş anındaki gibi)."""
    kalemler = []
    for k in t.kalemler:
        satir = {"urun_id": k.urun_id, "urun_adi": k.urun_adi, "adet": k.adet, "birim_fiyat": k.birim_fiyat, "tutar": k.tutar}
        if k.ozel_detay:
            satir.update({"ozel": True, "kategori": "OZEL URETIM", "ozel_detay": json.loads(k.ozel_detay)})
        else:
            u = db.get(Urun, k.urun_id) if k.urun_id else None
            satir.update({"kategori": u.kategori if u else "", "indirimli_fiyat": None})
        kalemler.append(satir)
    return {"kalemler": kalemler, "malzeme_toplami": t.malzeme_toplami, "operasyon_gideri": t.operasyon_gideri,
            "ara_toplam": round(t.malzeme_toplami + t.operasyon_gideri, 2), "kar_marji": t.kar_marji,
            "genel_toplam": t.toplam_tutar, "operasyon_orani": OPERASYON_ORANI, "kar_orani": KAR_ORANI}


@app.post("/teklif-metni")
def teklif_metni(istek: TeklifMetniIstegi, db: Session = Depends(get_db)):
    """Sepetteki kalemler için yapay zekâ destekli teklif metni üretir ve otomatik doğrular (veritabanını değiştirmez)."""
    hesap = _hesapla(_istek_kalemleri(istek.kalemler), db)
    if not hesap["kalemler"]:
        raise HTTPException(422, "Sepet boş.")
    return teklif_uret(hesap, istek.musteri_adi or "Değerli Müşterimiz", "TASLAK", bilgi=bilgi_bankasi, mod=istek.mod)


@app.get("/teklif-metni/{siparis_id}")
def arsiv_teklif_metni(siparis_id: int, k: Kullanici = Depends(aktif_kullanici), db: Session = Depends(get_db)):
    t = db.get(TeklifArsivi, siparis_id)
    if not t:
        raise HTTPException(404, "Sipariş bulunamadı")
    if k.rol != "yonetici" and t.kullanici_id != k.id:
        raise HTTPException(403, "Bu siparişi görüntüleme yetkiniz yok.")
    return teklif_uret(_arsiv_hesap(t, db), t.musteri_adi, t.seri_no, t.tarih, bilgi=bilgi_bankasi, mod="sablon")


@app.get("/admin/bilgi-bankasi")
def admin_bilgi_bankasi(_: Kullanici = Depends(yonetici)):
    return {"surum": bilgi_bankasi.surum, "kayitlar": list(bilgi_bankasi.tum.values())}


# ================================================================== ÖZEL ÖLÇÜ
@app.get("/ozel-olcu/secenekler")
def ozel_secenekler():
    """Form için ürün tipleri, ölçü sınırları, malzeme seçenekleri ve katalog modelleri."""
    tipler = []
    for anahtar, t in TIPLER.items():
        sinir = t["sinir"]
        tipler.append({
            "tip": anahtar, "ad": t["ad"], "kategori": t["kategori"],
            "en": sinir[0], "boy": sinir[1], "yukseklik": sinir[2], "std_yukseklik": t.get("std_h"),
            "malzemeler": {alan: t.get(alan) for alan in ("kumas", "sunger", "dolgu") if alan in t},
            "modeller": ozel_motor.model.kategori_modelleri(t["kategori"]) if t["kategori"] in ozel_motor.model.beta else [],
            "yontem": "katalog_olcek" if t["kategori"] in ozel_motor.model.beta else "malzeme_listesi",
        })
    secenek = lambda liste: [{"kod": k, "ad": MALZEME_ADLARI[k]} for k in dict.fromkeys(v for _, v in liste)]
    return {"tipler": tipler, "kumaslar": secenek(KUMAS_KELIMELERI), "sungerler": secenek(SUNGER_KELIMELERI),
            "dolgular": secenek(DOLGU_KELIMELERI), "model_basarimi": ozel_motor.model.ozet()}


@app.post("/ozel-olcu/analiz")
def ozel_analiz(istek: MetinIstegi):
    """Müşteri komutunu anlar, ölçüp biçer ve her kalemi fiyatlar."""
    ayr = ozel_motor.komut_ayristir(istek.talep)
    kalemler = [ozel_motor.fiyatla(s) for s in ayr["kalemler"]]
    return {"kalemler": kalemler, "anlasilmayan": ayr["anlasilmayan"]}


@app.post("/ozel-olcu/fiyatla")
def ozel_fiyatla(spec: OzelOlcuSpec):
    """Formdan gelen yapılandırılmış tanımı fiyatlar."""
    if spec.tip not in TIPLER:
        raise HTTPException(422, "Bilinmeyen ürün tipi.")
    return ozel_motor.fiyatla(spec.model_dump())


# ================================================================== YAPAY ZEKÂ FİYAT TAHMİNİ (yz_fiyat/)
@app.get("/yz-fiyat/secenekler")
def yz_secenekler():
    """Özel üretim formu için ürün tipleri, ölçü sınırları ve her tipe uygun malzeme/aksesuar seçenekleri."""
    return {"tipler": [{"tip": k, "ad": t["ad"], "grup": t["grup"], "en": t["en"], "boy": t["boy"], "yukseklik": t["h"],
                        "varsayilan": t["std"], "uygun": YZ_UYGUN[k]} for k, t in YZ_TIPLER.items()],
            "kumaslar": YZ_KUMAS, "dolgular": YZ_DOLGU, "yaylar": YZ_YAY, "iscilik": {str(k): v for k, v in YZ_ISCILIK.items()},
            "aksesuarlar": YZ_AKSESUAR, "musteri": YZ_MUSTERI, "durum": _yz_durum()}


def _yz_durum() -> dict:
    yz_fiyat.baslat()          # hazır değilse yeniden yüklemeyi dener
    m = yz_fiyat.motor
    return {"hazir": m.hazir, "hata": m.hata, "model": m.model_ozeti() if m.hazir else None}


@app.post("/yz-fiyat/analiz")
def yz_analiz(spec: YzSpec):
    """Formül fiyatı + yapay zekâ tahmini, maliyet kırılımı, güven, benzer geçmiş işler, SHAP açıklaması ve senaryolar."""
    try:
        s = yz_tamamla(spec.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not yz_fiyat.motor.hazir:
        return {"hazir": False, "durum": _yz_durum(), "spec": s, "ozet": yz_ozet(s), "formul": formul_fiyati(s)}
    return {"hazir": True, **yz_fiyat.motor.analiz(s)}


@app.get("/yz-fiyat/model-karti")
def yz_model_karti():
    """Veri seti, model karşılaştırması (MAE/MAPE/RMSE), çapraz doğrulama, güven kalibrasyonu ve SHAP önemleri."""
    return {"durum": _yz_durum(), "kart": yz_fiyat.motor.kart}


@app.post("/yz-fiyat/yeniden-egit")
def yz_yeniden_egit(_: Kullanici = Depends(yonetici)):
    """Geçmiş iş veri setini güncel birim fiyatlarla (yönetici parametreleri) yeniden üretir ve modelleri yeniden eğitir."""
    from yz_fiyat.model import VERI, egit
    from yz_fiyat.veri_uret import kaydet as veri_kaydet
    veri_kaydet(VERI)
    kart = egit(log=lambda *a: None)
    yz_fiyat.motor.M = None
    yz_fiyat.motor.yukle(egit_gerekirse=False)
    return {"tamam": True, "kart": kart}


@app.get("/siparislerim")
def siparislerim(k: Kullanici = Depends(aktif_kullanici), db: Session = Depends(get_db)):
    q = db.query(TeklifArsivi).filter(TeklifArsivi.kullanici_id == k.id).order_by(TeklifArsivi.id.desc())
    return [_siparis_json(t, detay=True) for t in q.all()]


# ---- eski tek adımlı uç noktalar (Swagger testleri ve rapordaki tanımlar için korunuyor)
@app.post("/teklif-hazirla/")
def teklif_hazirla(istek: TalepIstegi, db: Session = Depends(get_db)):
    sonuc = ayristirici.ayristir(istek.talep)
    if not sonuc["kalemler"]:
        raise HTTPException(422, "Metinde tanınan ürün bulunamadı.")
    hesap = _hesapla([(k["urun_id"], k["adet"]) for k in sonuc["kalemler"]], db)
    return {**hesap, "anlasilmayan": sonuc["anlasilmayan"], "musteri_adi": istek.musteri_adi}


@app.post("/siparis-onayla/")
def siparis_onayla(istek: TalepIstegi, db: Session = Depends(get_db)):
    sonuc = ayristirici.ayristir(istek.talep)
    if not sonuc["kalemler"]:
        raise HTTPException(422, "Metinde tanınan ürün bulunamadı.")
    hesap = _hesapla([(k["urun_id"], k["adet"]) for k in sonuc["kalemler"]], db)
    t = _siparis_olustur(hesap, istek.musteri_adi, istek.talep, None, db)
    return {"mesaj": "Sipariş onaylandı", "siparis_id": t.id, "seri_no": t.seri_no,
            "genel_toplam": t.toplam_tutar}


@app.get("/arsiv-pdf-indir/{siparis_id}")
def arsiv_pdf_indir(siparis_id: int, token: str = "", kopya: str = "", db: Session = Depends(get_db)):
    """PDF tarayıcıda yeni sekmede açıldığı için oturum anahtarı ?token= ile gelir.

    Müşteri kendi siparişinin müşteri kopyasını alır. Yönetici varsayılan olarak iç maliyet raporunu alır;
    ?kopya=musteri ile müşteriye gönderilecek kopyayı da indirebilir. Tasarım sipariş durumuna göre değişir.
    """
    from pdf_olustur import teklif_pdf
    k = aktif_kullanici(f"Bearer {token}", db)
    t = db.get(TeklifArsivi, siparis_id)
    if not t:
        raise HTTPException(404, "Sipariş bulunamadı")
    if k.rol != "yonetici" and t.kullanici_id != k.id:
        raise HTTPException(403, "Bu siparişi görüntüleme yetkiniz yok.")
    gorunum = "yonetici" if k.rol == "yonetici" and kopya != "musteri" else "musteri"
    mektup = teklif_uret(_arsiv_hesap(t, db), t.musteri_adi, t.seri_no, t.tarih, bilgi=bilgi_bankasi, mod="sablon")
    sahip = db.get(Kullanici, t.kullanici_id) if t.kullanici_id else None
    ek = {"musteri": {"eposta": sahip.eposta, "ad_soyad": sahip.ad_soyad} if sahip else {},
          "kalem": {u.id: {"kategori": u.kategori, "stok": u.stok_adedi}
                    for u in db.query(Urun).filter(Urun.id.in_([x.urun_id for x in t.kalemler if x.urun_id])).all()}}
    ad = f"{t.seri_no}{'-ic-rapor' if gorunum == 'yonetici' else ''}.pdf"
    return Response(teklif_pdf(t, mektup, gorunum=gorunum, ek=ek), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{ad}"'})


# ================================================================== YÖNETİCİ
# ------------------------------------------------------------------ personel (yönetici hesapları)
def _tarih(t) -> Optional[str]:
    return t.isoformat(timespec="seconds") if t else None


def _personel_json(k: Kullanici, ben: Kullanici) -> dict:
    return {"id": k.id, "eposta": k.eposta, "ad_soyad": k.ad_soyad, "aktif": bool(k.aktif),
            "kayit_tarihi": _tarih(k.kayit_tarihi), "ben": k.id == ben.id}


@app.get("/admin/personel")
def admin_personel(ben: Kullanici = Depends(yonetici), db: Session = Depends(get_db)):
    """Yönetim paneline erişebilen personel (yönetici rolündeki hesaplar)."""
    liste = db.query(Kullanici).filter(Kullanici.rol == "yonetici").order_by(Kullanici.id).all()
    return [_personel_json(k, ben) for k in liste]


@app.post("/admin/personel")
def admin_personel_ekle(istek: PersonelIstegi, ben: Kullanici = Depends(yonetici), db: Session = Depends(get_db)):
    """Yeni yetkili personel ekler. Hesap yönetim paneli girişinden (/#/yonetim) kullanılır."""
    eposta = istek.eposta.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", eposta):
        raise HTTPException(422, "Geçerli bir e-posta adresi girin.")
    if not istek.ad_soyad.strip():
        raise HTTPException(422, "Ad soyad gerekli.")
    mevcut = db.query(Kullanici).filter(Kullanici.eposta == eposta).first()
    if mevcut:
        tur = "bir yönetici" if mevcut.rol == "yonetici" else "bir müşteri"
        raise HTTPException(409, f"Bu e-posta zaten {tur} hesabına ait.")
    k = Kullanici(eposta=eposta, sifre_hash=sifre_ozeti(istek.sifre), ad_soyad=istek.ad_soyad.strip(),
                  firma="SmartCost", rol="yonetici", aktif=True, kayit_tarihi=datetime.now())
    db.add(k)
    db.commit()
    return _personel_json(k, ben)


@app.patch("/admin/personel/{kullanici_id}")
def admin_personel_durum(kullanici_id: int, istek: HesapDurumu, ben: Kullanici = Depends(yonetici),
                         db: Session = Depends(get_db)):
    k = db.get(Kullanici, kullanici_id)
    if not k or k.rol != "yonetici":
        raise HTTPException(404, "Personel bulunamadı.")
    if not istek.aktif:
        if k.id == ben.id:
            raise HTTPException(409, "Kendi hesabınızı pasifleştiremezsiniz.")
        aktif_sayisi = db.query(Kullanici).filter(Kullanici.rol == "yonetici", Kullanici.aktif.is_(True)).count()
        if k.aktif and aktif_sayisi <= 1:
            raise HTTPException(409, "Sistemde en az bir aktif yönetici kalmalıdır.")
    k.aktif = istek.aktif
    db.commit()
    return _personel_json(k, ben)


# ------------------------------------------------------------------ müşteri hesapları
def _musteri_ozeti(k: Kullanici, siparisler: list) -> dict:
    gecerli = [t for t in siparisler if t.durum != "İptal"]
    ciro = round(sum(t.toplam_tutar for t in gecerli), 2)
    son = max((t.tarih for t in siparisler), default=None)
    return {"id": k.id, "eposta": k.eposta, "ad_soyad": k.ad_soyad, "firma": k.firma, "aktif": bool(k.aktif),
            "kayit_tarihi": _tarih(k.kayit_tarihi), "siparis_sayisi": len(gecerli), "iptal_sayisi": len(siparisler) - len(gecerli),
            "toplam_ciro": ciro, "ortalama_sepet": round(ciro / len(gecerli), 2) if gecerli else 0.0,
            "son_siparis": _tarih(son)}


@app.get("/admin/musteriler")
def admin_musteriler(q: str = "", _: Kullanici = Depends(yonetici), db: Session = Depends(get_db)):
    """Kayıtlı müşteri hesaplarının özeti: sipariş sayısı, ciro, ortalama sepet, son sipariş."""
    sorgu = db.query(Kullanici).filter(Kullanici.rol == "musteri")
    if q.strip():
        a = f"%{q.strip()}%"
        sorgu = sorgu.filter(Kullanici.firma.like(a) | Kullanici.ad_soyad.like(a) | Kullanici.eposta.like(a))
    musteriler = sorgu.all()
    siparisler = defaultdict(list)
    for t in db.query(TeklifArsivi).filter(TeklifArsivi.kullanici_id.in_([k.id for k in musteriler])).all():
        siparisler[t.kullanici_id].append(t)
    liste = sorted((_musteri_ozeti(k, siparisler[k.id]) for k in musteriler), key=lambda m: -m["toplam_ciro"])
    tum = db.query(Kullanici).filter(Kullanici.rol == "musteri").all()
    otuz_gun = datetime.now() - timedelta(days=30)
    return {
        "ozet": {
            "toplam": len(tum),
            "aktif": sum(1 for k in tum if k.aktif),
            "son_30_gun": sum(1 for k in tum if k.kayit_tarihi and k.kayit_tarihi >= otuz_gun),
            "siparis_veren": sum(1 for m in liste if m["siparis_sayisi"] > 0),
            "toplam_ciro": round(sum(m["toplam_ciro"] for m in liste), 2),
        },
        "musteriler": liste,
    }


@app.get("/admin/musteriler/{kullanici_id}")
def admin_musteri_detay(kullanici_id: int, _: Kullanici = Depends(yonetici), db: Session = Depends(get_db)):
    k = db.get(Kullanici, kullanici_id)
    if not k or k.rol != "musteri":
        raise HTTPException(404, "Müşteri bulunamadı.")
    siparisler = db.query(TeklifArsivi).filter(TeklifArsivi.kullanici_id == k.id).order_by(TeklifArsivi.id.desc()).all()
    urunler = defaultdict(lambda: [0, 0.0])
    for t in siparisler:
        if t.durum == "İptal":
            continue
        for kalem in t.kalemler:
            urunler[kalem.urun_adi][0] += kalem.adet
            urunler[kalem.urun_adi][1] += kalem.tutar
    en_cok = sorted(urunler.items(), key=lambda x: -x[1][1])[:5]
    return {**_musteri_ozeti(k, siparisler),
            "siparisler": [_siparis_json(t) for t in siparisler],
            "en_cok_alinanlar": [{"urun_adi": a, "adet": v[0], "tutar": round(v[1], 2)} for a, v in en_cok]}


@app.patch("/admin/musteriler/{kullanici_id}")
def admin_musteri_durum(kullanici_id: int, istek: HesapDurumu, _: Kullanici = Depends(yonetici),
                        db: Session = Depends(get_db)):
    """Müşteri hesabını askıya alır ya da yeniden etkinleştirir (pasif hesap giriş yapamaz)."""
    k = db.get(Kullanici, kullanici_id)
    if not k or k.rol != "musteri":
        raise HTTPException(404, "Müşteri bulunamadı.")
    k.aktif = istek.aktif
    db.commit()
    return {"id": k.id, "aktif": bool(k.aktif)}


@app.get("/admin/ozet")
def admin_ozet(_: Kullanici = Depends(yonetici), db: Session = Depends(get_db)):
    siparisler = db.query(TeklifArsivi).filter(TeklifArsivi.durum != "İptal").all()
    ciro = round(sum(t.toplam_tutar for t in siparisler), 2)

    kategori_satis: dict[str, float] = defaultdict(float)
    urun_satis: dict[str, int] = defaultdict(int)
    gunluk: dict[str, float] = defaultdict(float)
    for t in siparisler:
        gunluk[t.tarih.strftime("%Y-%m-%d")] += t.toplam_tutar
        for k in t.kalemler:
            u = db.get(Urun, k.urun_id) if k.urun_id else None
            kategori_satis[u.kategori if u else "OZEL URETIM"] += k.tutar
            urun_satis[k.urun_adi] += k.adet

    kritik = db.query(Urun).filter(Urun.stok_adedi < KRITIK_STOK).order_by(Urun.stok_adedi).all()
    son = db.query(TeklifArsivi).order_by(TeklifArsivi.id.desc()).limit(8).all()
    stok_degeri = db.query(func.sum(Urun.birim_fiyati * Urun.stok_adedi)).scalar() or 0
    return {
        "toplam_ciro": ciro,
        "siparis_sayisi": len(siparisler),
        "ortalama_sepet": round(ciro / len(siparisler), 2) if siparisler else 0,
        "musteri_sayisi": db.query(Kullanici).filter(Kullanici.rol == "musteri").count(),
        "urun_sayisi": db.query(Urun).count(),
        "stok_degeri": round(stok_degeri, 2),
        "bekleyen_siparis": sum(1 for t in siparisler if t.durum in ("Onaylandı", "Hazırlanıyor")),
        "kritik_stok": [_urun_json(u) for u in kritik[:50]],
        "kritik_stok_sayisi": len(kritik),
        "kategori_satis": sorted([{"kategori": k, "tutar": round(v, 2)} for k, v in kategori_satis.items()],
                                 key=lambda x: -x["tutar"]),
        "en_cok_satan": sorted([{"urun_adi": k, "adet": v} for k, v in urun_satis.items()],
                               key=lambda x: -x["adet"])[:5],
        "gunluk_ciro": [{"gun": g, "tutar": round(v, 2)} for g, v in sorted(gunluk.items())][-14:],
        "son_siparisler": [_siparis_json(t) for t in son],
        "ozel_uretim_kalemi": sum(1 for t in siparisler for k in t.kalemler if k.ozel_detay),
    }


@app.get("/admin/siparisler")
def admin_siparisler(durum: str = "", q: str = "", _: Kullanici = Depends(yonetici), db: Session = Depends(get_db)):
    sorgu = db.query(TeklifArsivi)
    if durum:
        sorgu = sorgu.filter(TeklifArsivi.durum == durum)
    if q:
        sorgu = sorgu.filter((TeklifArsivi.musteri_adi.like(f"%{q}%")) | (TeklifArsivi.seri_no.like(f"%{q}%")))
    return [_siparis_json(t, detay=True) for t in sorgu.order_by(TeklifArsivi.id.desc()).all()]


@app.patch("/admin/siparisler/{siparis_id}")
def admin_siparis_durum(siparis_id: int, istek: DurumGuncelle, _: Kullanici = Depends(yonetici),
                        db: Session = Depends(get_db)):
    if istek.durum not in SIPARIS_DURUMLARI:
        raise HTTPException(422, f"Geçerli durumlar: {', '.join(SIPARIS_DURUMLARI)}")
    t = db.get(TeklifArsivi, siparis_id)
    if not t:
        raise HTTPException(404, "Sipariş bulunamadı")
    if istek.durum == "İptal" and t.durum != "İptal":          # iptalde stok geri eklenir
        for k in t.kalemler:
            if k.urun_id:                                     # özel üretim kalemlerinin stoğu yoktur
                db.get(Urun, k.urun_id).stok_adedi += k.adet
    t.durum = istek.durum
    db.commit()
    return _siparis_json(t, detay=True)


@app.get("/admin/siparis-durumlari")
def siparis_durumlari():
    return SIPARIS_DURUMLARI


@app.get("/admin/urunler")
def admin_urunler(q: str = "", kategori: str = "", sadece_kritik: bool = False, sayfa: int = 1,
                  boyut: int = 25, _: Kullanici = Depends(yonetici), db: Session = Depends(get_db)):
    sorgu = db.query(Urun)
    if kategori:
        sorgu = sorgu.filter(Urun.kategori == kategori.upper())
    if q:
        for kelime in q.upper().split():
            sorgu = sorgu.filter(Urun.urun_adi.like(f"%{kelime}%"))
    if sadece_kritik:
        sorgu = sorgu.filter(Urun.stok_adedi < KRITIK_STOK)
    toplam = sorgu.count()
    satirlar = sorgu.order_by(Urun.kategori, Urun.model, Urun.id).offset((sayfa - 1) * boyut).limit(boyut).all()
    return {"toplam": toplam, "sayfa": sayfa, "boyut": boyut, "urunler": [_urun_json(u) for u in satirlar]}


@app.patch("/admin/urunler/{urun_id}")
def admin_urun_guncelle(urun_id: int, istek: UrunGuncelle, _: Kullanici = Depends(yonetici),
                        db: Session = Depends(get_db)):
    u = db.get(Urun, urun_id)
    if not u:
        raise HTTPException(404, "Ürün bulunamadı")
    if istek.birim_fiyati is not None:
        u.birim_fiyati = istek.birim_fiyati
        u.indirimli_fiyat = None
    if istek.stok_adedi is not None:
        u.stok_adedi = istek.stok_adedi
    db.commit()
    if istek.birim_fiyati is not None:
        global ozel_motor
        ozel_motor = _motor_kur()                             # ölçek modeli yeni fiyatlarla yeniden öğrenilir
    return _urun_json(u)


@app.get("/admin/ozel-parametreler")
def admin_ozel_parametreler(_: Kullanici = Depends(yonetici), db: Session = Depends(get_db)):
    return {
        "parametreler": [{"anahtar": p.anahtar, "deger": p.deger, "birim": p.birim, "grup": p.grup, "aciklama": p.aciklama}
                         for p in db.query(OzelParametre).all()],
        "model_basarimi": ozel_motor.model.ozet(),
    }


@app.patch("/admin/ozel-parametreler")
def admin_ozel_parametre_guncelle(istek: ParametreGuncelle, _: Kullanici = Depends(yonetici),
                                  db: Session = Depends(get_db)):
    for anahtar, deger in istek.degerler.items():
        p = db.get(OzelParametre, anahtar)
        if not p:
            raise HTTPException(404, f"Parametre bulunamadı: {anahtar}")
        if deger < 0:
            raise HTTPException(422, f"{anahtar} negatif olamaz.")
        p.deger = deger
    db.commit()
    global ozel_motor
    ozel_motor = _motor_kur()
    return admin_ozel_parametreler(_, db)
