"""Ürün görselleri: her katalog modeli için bir görsel dosyası.

veri/gorseller/<anahtar>.jpg        – SmartCost'un ürün tanımlarından ürettiği 3B stüdyo görseli (araclar/gorsel/)
veri/gorseller/gercek/<anahtar>.jpg – varsa GERÇEK ürün fotoğrafı; her zaman önceliklidir (.jpg / .jpeg / .png / .webp)

Anahtar, kategori + model adından türetilir; ebatı adında taşıyan eski kayıtlar ('PAMUK ALEZ (100x200)') bilgi
bankasındaki ana modele ('PAMUK ALEZ') indirgenir, böylece aynı ürünün tüm ebatları tek görseli paylaşır.
"""
import re
from pathlib import Path

GORSEL_KLASORU = Path(__file__).parent / "veri" / "gorseller"
GERCEK_KLASORU = GORSEL_KLASORU / "gercek"
_TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.translate(_TR).lower()).strip("-")


def _sade(model: str) -> str:
    """Ebat/kişilik ifadelerini atar: 'NEVRESIM TKM (ARMURLU) CK (ANTRASIT...)' → 'NEVRESIM TKM (ARMURLU) (ANTRASIT...)'."""
    m = re.sub(r"\(?\b\d{2,3}X\d{2,3}\b\)?|\b(TK|CK|BT|BATTAL)\b", " ", model.translate(_TR).upper())
    return re.sub(r"\s+", " ", m).strip()


def kb_modeli_bul(kb: dict, kategori: str, model: str) -> str | None:
    """Veritabanı model adını bilgi bankası modeline eşler (birebir → ön ek → ebatsız karşılaştırma)."""
    if model in kb:
        return model
    ayni = [k for k, b in kb.items() if b["kategori"] == kategori]
    adaylar = [k for k in ayni if model.startswith(k)]
    if adaylar:
        return max(adaylar, key=len)
    sade = _sade(model)
    adaylar = [k for k in ayni if sade == _sade(k) or sade.startswith(_sade(k) + " ")]
    return max(adaylar, key=len) if adaylar else None


def gorsel_anahtari(kategori: str, model: str, kb: dict | None = None) -> str:
    if kb:
        model = kb_modeli_bul(kb, kategori, model) or model
    return _slug(f"{kategori} {model}")


_onbellek: dict[str, str | None] = {}


def gorsel_yolu(kategori: str, model: str, kb: dict | None = None) -> str | None:
    """İstemcinin kullanacağı URL yolu (/gorseller/...). Gerçek fotoğraf varsa o döner."""
    anahtar = gorsel_anahtari(kategori, model, kb)
    if anahtar not in _onbellek:
        yol = None
        for uz in (".jpg", ".jpeg", ".png", ".webp"):
            if (GERCEK_KLASORU / f"{anahtar}{uz}").exists():
                yol = f"/gorseller/gercek/{anahtar}{uz}"
                break
        if not yol:   # gercek/ yerine doğrudan gorseller/ içine konmuş fotoğraflar da kabul edilir
            for uz in (".png", ".webp", ".jpeg", ".jpg"):
                if (GORSEL_KLASORU / f"{anahtar}{uz}").exists():
                    yol = f"/gorseller/{anahtar}{uz}"
                    break
        _onbellek[anahtar] = yol
    return _onbellek[anahtar]


def onbellegi_temizle():
    _onbellek.clear()
