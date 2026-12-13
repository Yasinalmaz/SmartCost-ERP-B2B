"""Yapay zekâ destekli fiyat tahmini (veri seti, modeller, açıklanabilirlik). Ayrıntı: model.py, veri_uret.py."""
import threading

from .model import FiyatMotoru

motor = FiyatMotoru()
_kilit = threading.Lock()
_yukleniyor = False


def _yukle():
    global _yukleniyor
    try:
        motor.yukle()
    finally:
        _yukleniyor = False


def baslat():
    """Modeli arka planda yükler (yoksa bir kez eğitir); sunucu açılışını bekletmez.
    Model hazır değilse (ör. kütüphaneler sonradan kuruldu) her çağrıda yeniden dener."""
    global _yukleniyor
    with _kilit:
        if motor.hazir or _yukleniyor:
            return
        _yukleniyor = True          # son hata, yeni deneme başarılı olana kadar gösterilmeye devam eder
    threading.Thread(target=_yukle, daemon=True, name="yz-fiyat-yukle").start()
