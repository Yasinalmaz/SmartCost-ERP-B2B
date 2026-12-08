"""E-posta doğrulama kodu gönderimi (EmailJS REST API).

Ayarlar backend/eposta_ayar.json dosyasından okunur (bu dosya GitHub'a yüklenmemelidir):
{
  "service_id":  "service_xxxxxxx",
  "template_id": "template_xxxxxxx",
  "public_key":  "xxxxxxxxxxxxxxxx",
  "private_key": "xxxxxxxxxxxxxxxxxxxxxx"
}
Dosya yoksa ya da eksikse sistem DEMO modunda çalışır: kod e-postayla gönderilmez, backend terminaline yazılır.
EmailJS panelinde Account > Security altında "Allow EmailJS API for non-browser applications" açık olmalıdır.
"""
import json
import urllib.error
import urllib.request
from pathlib import Path

AYAR_YOLU = Path(__file__).resolve().parent / "eposta_ayar.json"
EMAILJS_ADRESI = "https://api.emailjs.com/api/v1.0/email/send"
GEREKLI = ("service_id", "template_id", "public_key", "private_key")


class EpostaHatasi(Exception):
    pass


def ayarlar() -> dict | None:
    try:
        a = json.loads(AYAR_YOLU.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not all(str(a.get(k, "")).strip() and "xxx" not in str(a.get(k)) for k in GEREKLI):
        return None
    return a


def demo_modu() -> bool:
    return ayarlar() is None


def dogrulama_kodu_gonder(eposta: str, ad_soyad: str, kod: str, gecerlilik_dk: int) -> bool:
    """Kodu gönderir. E-posta gerçekten gönderildiyse True, demo modunda (terminale yazıldıysa) False döner."""
    a = ayarlar()
    if a is None:
        print(f"\n[DEMO E-POSTA] {eposta} adresine doğrulama kodu: {kod}  ({gecerlilik_dk} dk geçerli)\n", flush=True)
        return False
    govde = {
        "service_id": a["service_id"],
        "template_id": a["template_id"],
        "user_id": a["public_key"],
        "accessToken": a["private_key"],
        "template_params": {"to_email": eposta, "ad_soyad": ad_soyad, "kod": kod, "gecerlilik_dk": gecerlilik_dk,
                            # İngilizce adlı şablonlarla da çalışsın diye aynı değerler
                            "user_name": ad_soyad, "otp_code": kod},
    }
    istek = urllib.request.Request(EMAILJS_ADRESI, data=json.dumps(govde).encode("utf-8"),
                                   headers={
                                       "Content-Type": "application/json",
                                       # EmailJS, Cloudflare üzerinden "Python-urllib" imzalı istekleri engeller (hata 1010)
                                       "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SmartCost-B2B/3.3",
                                   }, method="POST")
    try:
        with urllib.request.urlopen(istek, timeout=15) as r:
            if r.status != 200:
                raise EpostaHatasi(f"EmailJS yanıtı: {r.status}")
    except urllib.error.HTTPError as e:
        ayrinti = e.read().decode("utf-8", "replace")[:200]
        print(f"[E-POSTA HATASI] EmailJS {e.code}: {ayrinti}", flush=True)
        raise EpostaHatasi("Doğrulama e-postası gönderilemedi. Lütfen daha sonra tekrar deneyin.") from e
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"[E-POSTA HATASI] EmailJS'e ulaşılamadı: {e}", flush=True)
        raise EpostaHatasi("E-posta servisine ulaşılamadı. İnternet bağlantınızı kontrol edin.") from e
    return True
