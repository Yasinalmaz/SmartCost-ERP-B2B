"""Doğal dilden özel üretim ürün tanımı çıkarma (asistan için).

"180x130 kadife başlık, 72 düğme kapitone, el işçiliği, usb led'li, 10 adet"
  -> {tip: baslik, en_cm: 180, boy_cm: 130, kumas: kadife, dugme: 72, iscilik: 3, aksesuar: [usb_led], adet: 10}
Mevcut ölçü ayrıştırıcısı (ozel_olcu.olculeri_bul) yeniden kullanılır.
"""
from __future__ import annotations

import re

from ozel_olcu import _adet_bul, _norm, olculeri_bul

TIP_DESEN = [
    (r"yatak pedi|topper|\bped\b(?!\s+alez)", "yatak_pedi"), (r"\bbaza\w*", "baza"), (r"\bbaslik\w*", "baslik"),
    (r"\byorgan\w*", "yorgan"), (r"\bnevresim\w*", "nevresim"), (r"\balez\w*", "alez"), (r"\bminder\w*|\boturak\w*|\bsedir\w*", "minder"),
    (r"\byastik\w*", "yastik"), (r"\byatag\w*|\byatak\w*", "yatak"),
]
KUMAS_DESEN = [(r"su gecirmez|sivi gecirmez", "su_gecirmez"), (r"kadife", "kadife"), (r"keten", "keten"), (r"saten", "saten"),
               (r"jakar", "jakar"), (r"mikro ?fiber kumas|micro ?fiber kumas", "mikrofiber"), (r"pamuklu|penye|koton|pamuk kumas", "pamuk")]
DOLGU_DESEN = [(r"kaz tuy\w*|\bkaz\b|kus tuyu", "kaz_tuyu"), (r"\byun\w*", "yun"), (r"bambu", "bambu"), (r"kapok", "kapok"),
               (r"visco|visko|hafizali", "visco"), (r"lateks|latex", "lateks"),
               (r"ortopedik|yuksek yogunluk\w*|\bsert\b|dns ?3[2-9]", "yuksek_yogunluk"),
               (r"mikro ?fiber(?! kumas)|micro ?fiber(?! kumas)|silikon", "mikrofiber"), (r"elyaf", "elyaf"),
               (r"pamuk dolgu\w*|pamuk yorgan|pamuk yastik", "pamuk"), (r"sunger\w*", "standart")]
YAY_DESEN = [(r"cift paket|cift katli paket|2 kat paket", "cift_paket"), (r"paket yay\w*|cep yay\w*|pocket", "paket"),
             (r"bonel\w*", "bonel"), (r"yaysiz|yay yok|tam sunger", "yok")]
AKSESUAR_DESEN = [(r"usb|\bled\b|isikli|aydinlatma", "usb_led"), (r"metal ayak|krom ayak", "metal_ayak"),
                  (r"amortisor\w*|amartisor\w*", "amortisor"), (r"fermuar\w*", "fermuar"), (r"tutamak\w*|kulp\w*", "tutamak"),
                  (r"biye\w*|serit\w*", "biye"), (r"havalandirma\w*|petek\w*", "havalandirma")]
OZEL_ISARET = re.compile(r"ozel (olcu|uretim|siparis|tasarim)|maliyet|fiyat (cikar|hesapla|tahmin|ver|ne olur)|kaca (cikar|mal)|"
                         r"yapay zeka|tahmini fiyat|uretim suresi|el iscilig|dugme|cekmece|usb|\bled\b|cift paket|bonel|"
                         r"\d+ ?katman|kapitone")
STANDART_EN = {70, 80, 90, 100, 120, 140, 150, 160, 180, 200}
STANDART_BOY = {190, 200}


def _ilk(desenler, metin):
    for d, v in desenler:
        if re.search(d, metin):
            return v
    return None


def ayristir(metin: str) -> dict:
    """Metinde bulunan alanları döndürür (bulunmayanlar yok). 'tip' bulunamazsa tip anahtarı olmaz."""
    n = _norm(metin)
    s: dict = {}
    tip = _ilk(TIP_DESEN, n)
    if tip:
        s["tip"] = tip
    en, boy, h, _sekil, tek, kalan = olculeri_bul(n)
    if tip == "baslik" and en is None and tek:
        en = tek
    if en:
        s["en_cm"] = en
    if boy:
        s["boy_cm"] = boy
    if h is None:
        y = re.search(r"\b(\d{1,2}(?:\.\d)?)\s*cm\b", kalan)
        if y and en:
            h = float(y[1])
    if h:
        s["yukseklik_cm"] = h
    k = _ilk(KUMAS_DESEN, n)
    if k:
        s["kumas"] = k
    dg = _ilk(DOLGU_DESEN, n)
    if dg:
        s["dolgu"] = dg
    y = _ilk(YAY_DESEN, n)
    if y:
        s["yay"] = y
    aks = [v for d, v in AKSESUAR_DESEN if re.search(d, n)]
    if aks:
        s["aksesuar"] = aks
    m = re.search(r"(\d{1,3})\s*(?:adet\s*)?(?:dugme|dugmeli)", n)
    if m:
        s["dugme"] = int(m[1])
    elif re.search(r"dugmeli|kapitone", n) and tip == "baslik":
        s["dugme"] = 48
    m = re.search(r"(\d)\s*(?:adet\s*)?cekmece", n)
    if m:
        s["cekmece"] = int(m[1])
    elif re.search(r"cekmeceli", n):
        s["cekmece"] = 2
    if re.search(r"havuzlu|sandikli|depolamali", n):
        s["havuz"] = True
    elif re.search(r"havuzsuz|kapali baza", n):
        s["havuz"] = False
    m = re.search(r"(\d)\s*katman", n)
    if m:
        s["katman"] = int(m[1])
    if re.search(r"el iscilig\w*|el yapimi|el dikis\w*", n):
        s["iscilik"] = 3
    elif re.search(r"kapitone\w*|kapitoneli", n):
        s["iscilik"] = 2
    elif re.search(r"standart iscilik|seri uretim", n):
        s["iscilik"] = 1
    if re.search(r"\bacil\b|ekspres|hizli teslim|en kisa surede|bu hafta", n):
        s["acil"] = True
    elif re.search(r"normal teslim|acele yok|acil degil", n):
        s["acil"] = False
    if re.search(r"\botel|kurumsal|hastane|yurt\b", n):
        s["musteri"] = "otel"
    adet = _adet_bul(kalan)
    if re.search(r"\b\d+\s*(adet|tane|ad)\b|qadet", n):
        s["adet"] = adet
    return s


def ozel_mi(metin: str, s: dict) -> bool:
    """Bu mesaj katalog önerisi değil, özel üretim fiyat analizi mi istiyor?"""
    n = _norm(metin)
    if not s.get("tip"):
        return False
    if OZEL_ISARET.search(n):
        return True
    en, boy = s.get("en_cm"), s.get("boy_cm")
    if s["tip"] in ("yatak", "yatak_pedi", "baza", "alez") and en and boy:
        return int(en) not in STANDART_EN or int(boy) not in STANDART_BOY
    if s["tip"] == "baslik" and en and boy:
        return True
    if s["tip"] == "minder" and en:
        return True
    return False
