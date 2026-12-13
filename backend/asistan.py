"""SmartCost Satış Asistanı – müşteriyle sohbet ederek ihtiyacı anlayan, ürün öneren ve
müşterinin sözlü (sohbetteki açık) onayıyla siparişi oluşturan yapay zekâ ajanı.

Katmanlar
---------
1. Dil anlama (NLU)
   * Niyet sınıflandırıcı: kelime + karakter n-gram özellikli Multinomial Naive Bayes.
     Eğitim verisi veri/asistan_niyet_verisi.json; sunucu açılışında eğitilir, birini-dışarıda-bırak
     (LOO) doğruluğu /asistan/model ucundan raporlanır.
   * Bilgi çıkarımı: kategori, ihtiyaç etiketleri (olumsuzlama dahil), ebat, adet, bütçe, seçim.
   * İsteğe bağlı LLM: ANTHROPIC_API_KEY tanımlıysa dil modeli aynı alanları JSON olarak çıkarır,
     yerel çıkarımla birleştirilir. Dil modeli asla fiyat/tutar üretmez.
2. Bilgi bankası: Bambi Ev Tekstili Malzeme Analizi (veri/malzeme_bilgisi.json) – kumaş, dolgu,
   alt katman, özellik ve etiketler.
3. Öneri modeli: ihtiyaç-etiket eşleşmesi + TF-IDF metin benzerliği + bütçe uyumu + kaçınma cezası.
4. Diyalog yöneticisi: durum makinesi (keşif → öneri → seçim → ebat/adet → sepet → onay → sipariş).
5. Araçlar: fiyatlar ve toplamlar yalnızca sistemin hesap motorundan (_hesapla) gelir, sipariş
   _siparis_olustur ile yazılır (stok düşülür, seri numarası verilir).
"""
from __future__ import annotations

import json
import math
import os
import re
import secrets
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from nlp import normalize, tr_kucuk
from gorsel import gorsel_yolu, kb_modeli_bul
from yz_fiyat.ayristir import ayristir as yz_ayristir, ozel_mi as yz_ozel_mi
from yz_fiyat.tanim import TIPLER as YZ_TIPLER, formul_fiyati, ozet_metni as yz_ozet, tamamla as yz_tamamla

VERI = Path(__file__).parent / "veri"
LLM_MODELI = os.environ.get("SMARTCOST_LLM_MODELI", "claude-haiku-5-5")


def tl(x: float) -> str:
    s = f"{x:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")
    return f"{s} ₺"


# ====================================================================== sözlükler
KATEGORI_AD = {"ALEZ": "alez", "CARSAF": "çarşaf", "PIKE": "pike", "YASTIK": "yastık", "YASTIK KILIFI": "yastık kılıfı",
               "YORGAN": "yorgan", "NEVRESIM": "nevresim takımı", "YATAK": "yatak", "BAZA": "baza", "BASLIK": "başlık",
               "SET": "yatak-baza-başlık seti", "YATAK PEDI": "yatak pedi (topper)"}
YATAK_GRUBU = {"YATAK", "BAZA", "BASLIK", "SET", "YATAK PEDI"}
KATEGORI_DESEN = [   # sıra önemli: daha özel olan önce
    (r"yatak ortu|bebek yatag", None),          # kapsam dışı ürünler (aşağıdaki desenler bu kısmı yakalamasın)
    (r"yatak pedi|topper|yatak ustu ped", "YATAK PEDI"),
    (r"yastik alez|yastik koruyucu", "ALEZ"),
    (r"yatag\w* koru|yatak koru", "ALEZ"),
    (r"yastik kilif|\bkilif", "YASTIK KILIFI"),
    (r"\balez|yatak koruyucu|yatak koru|\bkoruyucu", "ALEZ"),
    (r"\byastik", "YASTIK"),
    (r"\byorgan", "YORGAN"),
    (r"nevresim|\bnevrisim", "NEVRESIM"),
    (r"\bcarsaf", "CARSAF"),
    (r"\bpike|yazlik ortu|ince ortu", "PIKE"),
    (r"yatak baza baslik|yatak seti|komple set|uclu set|yatak takimi|baza baslik set|\bset\b(?! .*(nevresim|yorgan))", "SET"),
    (r"\byatak(lar\w*|imiz|im)?\b", "YATAK"),
    (r"\bbaza\w*", "BAZA"),
    (r"\bbasli[kg]\w*", "BASLIK"),
]
CIKARMA = re.compile(r"cikar|\bsil|kaldir|\bat\b|istemiyorum|vazgec|iptal|olmasin")
_KATEGORI_SOZLUK = ["yatak", "yorgan", "yastik", "baza", "baslik", "nevresim", "carsaf", "pike", "alez", "topper", "kilif"]


def _yazim_duzelt(n: str) -> str:
    """Kategori adı bulunamadıysa 4+ harfli kelimeleri kategori sözlüğüyle benzerlik oranına göre düzeltir."""
    import difflib
    kel = []
    for w in n.split():
        if len(w) >= 4 and w not in _KATEGORI_SOZLUK:
            yakin = difflib.get_close_matches(w, _KATEGORI_SOZLUK, n=1, cutoff=0.8)
            w = yakin[0] if yakin else w
        kel.append(w)
    return " ".join(kel)


KAPSAM_DISI = r"\b(battaniye|komodin|abajur|puf|kirlent|bahce|yatak ortu\w*|bebek yatag\w*)\b"

ETIKET_AD = {
    "sivi_gecirmez": "sıvı geçirmez", "nefes_alir": "nefes alır", "sessiz": "hışırtısız", "kolay_bakim": "kolay bakım",
    "hijyen": "hijyenik", "yumusak": "yumuşak", "ekonomik": "ekonomik", "leke_koruma": "leke koruması", "dogal": "doğal",
    "alerji_dostu": "alerjiye dost", "ter_emer": "teri emer", "isi_dengeleyici": "ısı dengeleyici", "nem_ceker": "nem çeker",
    "sicak": "sıcak tutar", "yastik_koruma": "yastık koruma", "hafif": "hafif", "dayanikli": "dayanıklı",
    "lastikli": "lastikli", "esnek": "esnek", "utu_istemez": "ütü istemez", "serin": "serin tutar", "yazlik": "yazlık",
    "desenli": "desenli", "dokulu": "dokulu", "premium": "premium", "kalin": "kalın", "buyuk_ebat": "büyük ebat",
    "takim": "set", "terletmez": "terletmez", "antistatik": "antistatik", "rahatlatici": "rahatlatıcı",
    "antibakteriyel": "antibakteriyel", "visco": "visco (hafızalı)", "terapi": "terapi amaçlı", "kabarik": "kabarık",
    "alerji_riski": "alerji riski", "ortopedik": "ortopedik", "boyun_destegi": "boyun desteği", "sert": "sert",
    "orta_sert": "orta sertlik", "nem_iter": "nem iter", "otel_tipi": "otel tipi", "sik": "şık", "dekoratif": "dekoratif",
    "agir": "ağır", "renkli": "renk seçenekli", "komple_set": "komple set", "dort_mevsim": "4 mevsim", "saten": "saten",
    "parlak": "parlak", "gunluk": "günlük kullanım", "cevre_dostu": "çevre dostu",
    "hareket_izolasyonu": "eşin hareketini hissettirmez", "vucuda_uyum": "vücuda uyum", "cift_tarafli": "çift taraflı",
    "depolama": "depolamalı (havuzlu)", "iki_parca": "iki parça", "lateks": "lateks", "esnek": "esnek",
    "yay_bonel": "bonel yay", "yay_paket": "paket yay", "genc_odasi": "genç/çocuk odası", "kapali": "kapalı gövde",
    "seri_uyumu": "seri uyumu",
}
# (desen, etiketler, kategori ipucu, bağlam) – normalize edilmiş metinde aranır
IHTIYAC_DESEN = [
    (r"sivi gecirmez|su gecirmez|islat|idrar|sizdir|sivi dokul|dokulme|kaza olursa", ["sivi_gecirmez"], "ALEZ", None),
    (r"alerji|astim|hassas cilt|hapsir|egzama", ["alerji_dostu"], None, "alerji"),
    (r"terli|terle|sicak bas|bunal|serin|yazin|yaz icin|yazlik|sicakta|terletme", ["serin", "terletmez"], None, None),
    (r"usu|soguk|kisin|kis icin|sicak tut|isitsin|sicacik", ["sicak"], None, None),
    (r"boyun|omuz|tutulma|basim agri", ["ortopedik", "boyun_destegi"], "YASTIK", None),
    (r"bel agri|belim|sirt agri|sirtim|bel fitig|ortoped|destekli", ["ortopedik"], None, None),
    (r"esim|partner|hareket|kipirda|uyaniyor|uyandiri", ["hareket_izolasyonu"], "YATAK", None),
    (r"depola|esya|sandik|havuzlu|hvz|saklama", ["depolama"], "BAZA", None),
    (r"asansor|dar merdiven|iki parca|tasima", ["iki_parca"], "BAZA", None),
    (r"ayni seri|yatagimla ayni|yatakla ayni|uyumlu|takim olsun", ["seri_uyumu"], None, None),
    (r"\blateks|latex", ["lateks"], None, None),
    (r"\bvisco|hafizali", ["visco"], None, None),
    (r"yumusak|puf puf|bulut gibi", ["yumusak"], None, None),
    (r"orta sert|orta sertlik", ["orta_sert"], None, None),
    (r"\bsert\b|sert olsun|sikica", ["sert"], None, None),
    (r"hafif|agir olmasin", ["hafif"], None, None),
    (r"ucuz|ekonomik|uygun fiyat|butce dostu|hesapli|fiyat performans", ["ekonomik"], None, None),
    (r"luks|premium|kaliteli|en iyi|ozel bir|hediye", ["premium"], None, None),
    (r"\botel|pansiyon|apart|misafirhane|hostel|yurt", ["otel_tipi", "dayanikli"], None, "otel"),
    (r"bakteri|mikrop|hijyen", ["antibakteriyel", "hijyen"], None, None),
    (r"dogal|pamuk|organik|kimyasal", ["dogal"], None, None),
    (r"utu|burusma|kolay bakim|makinede|cabuk kuru|kolay yika", ["utu_istemez", "kolay_bakim"], None, None),
    (r"saten|parlak|ipeksi|kaygan", ["saten"], "NEVRESIM", None),
    (r"4 mevsim|dort mevsim|her mevsim|yaz kis", ["dort_mevsim", "isi_dengeleyici"], None, None),
    (r"sessiz|hisirti", ["sessiz"], None, None),
    (r"cevre dostu|cevreci|surdurulebilir", ["cevre_dostu"], None, None),
    (r"\bnem|rutubet", ["nem_ceker"], None, None),
    (r"statik|stres|rahatla", ["antistatik", "rahatlatici"], None, None),
    (r"dayanikli|sik yika|uzun omur|cok yikan", ["dayanikli"], None, None),
    (r"\bleke", ["leke_koruma"], None, None),
    (r"kabarik|dolgun", ["kabarik"], None, None),
    (r"bebek|cocug|cocuk", ["alerji_dostu", "dogal"], None, "bebek/çocuk"),
    (r"yasli|hasta|yatalak", ["sivi_gecirmez", "hijyen"], None, "yaşlı/hasta bakımı"),
    (r"kaz tuyu|kus tuyu|tuy\b", ["kabarik", "yumusak"], None, None),
]
OLUMSUZ = re.compile(r"^\W{0,3}(\w+\s){0,2}?(olmasin|istemem|istemiyorum|yok|degil|sevmem|sevmiyorum|olmamali)\b")
# İhtiyaç → kategori öncelikleri (kategori söylenmediyse tahmin için)
ETIKET_KATEGORI = {"sivi_gecirmez": "ALEZ", "boyun_destegi": "YASTIK", "ortopedik": "YASTIK", "saten": "NEVRESIM",
                   "sicak": "YORGAN", "dort_mevsim": "YORGAN"}
KATEGORI_SORUSU = {
    "YATAK": ("Nasıl bir yatak istersiniz? Sertlik tercihiniz, bel/sırt ağrısı, eşinizin hareketlerinden uyanma ya da terleme gibi "
              "durumlar varsa yazın; ölçüyü de (ör. 160x200) belirtebilirsiniz.",
              ["Sert olsun", "Orta-sert", "Yumuşak, visco", "Bel ağrım var", "Eşimin hareketini hissetmeyeyim", "Otel için, dayanıklı"]),
    "BAZA": ("Bazada depolama alanı (havuzlu) ister misiniz, yoksa kapalı bir baza mı? Yatağınızla aynı seriden de önerebilirim.",
             ["Havuzlu, depolamalı", "Kapalı baza", "Ekonomik olsun", "Asansöre sığmalı (iki parça)"]),
    "BASLIK": ("Başlıkta ekonomik mi yoksa premium bir model mi tercih edersiniz? Yatağınızın serisiyle eşleştirebilirim.",
               ["Ekonomik olsun", "Premium olsun", "Yatağımla aynı seri"]),
    "SET": ("Yatak + baza + başlık setinde yatak sertliği ve depolama tercihiniz nedir?",
            ["Sert, ekonomik set", "Ortopedik/visco set", "Havuzlu set", "Eşimin hareketini hissetmeyeyim"]),
    "YATAK PEDI": ("Pedi yatağınızı yumuşatmak için mi, ortopedik destek için mi kullanacaksınız?",
                   ["Visco, ortopedik", "Lateks, esnek"]),
    "YASTIK": ("Size en uygun yastığı bulalım. Uyurken en çok neye dikkat ediyorsunuz? Boyun/omuz ağrısı, terleme, alerji gibi "
               "durumlar varsa yazmanız yeterli.", ["Boyun desteği", "Serin tutsun", "Alerjim var", "Yumuşak olsun", "Ekonomik olsun"]),
    "YORGAN": ("Yorganı hangi mevsimde kullanacaksınız, sıcak mı yoksa hafif mi olsun?",
               ["Kışın üşüyorum, sıcak olsun", "Hafif ve serin", "4 mevsim", "Alerjim var", "Ekonomik olsun"]),
    "ALEZ": ("Alezi ne için kullanacaksınız? Sıvı geçirmezlik mi önemli, yoksa nefes alan doğal bir koruma mı?",
             ["Sıvı geçirmez olsun", "Doğal pamuk", "Hışırtı yapmasın", "Ekonomik olsun"]),
    "NEVRESIM": ("Nevresimde nasıl bir doku seversiniz? Parlak-lüks saten, dayanıklı ranforce ya da serin tutan müslin/Tencel gibi.",
                 ["Saten, lüks olsun", "Dayanıklı, sık yıkanacak", "Serin tutsun", "Ütü istemesin", "Ekonomik olsun"]),
    "PIKE": ("Pikeyi daha çok yaz için mi kullanacaksınız, yoksa dekoratif bir örtü mü istiyorsunuz?",
             ["Yazlık, hafif", "Desenli/dekoratif", "Premium, kalın", "Ekonomik olsun"]),
    "CARSAF": ("Çarşafta esneyen penye mi, yoksa klasik pamuk dokuma mı tercih edersiniz?",
               ["Esnek penye", "Klasik pamuk", "Ütü istemesin"]),
    "YASTIK KILIFI": ("Yastık kılıfında sade mi, yoksa otel tipi biyeli şık bir görünüm mü istersiniz?",
                      ["Otel tipi", "Sade pamuk", "Dekoratif bağcıklı"]),
}
TAMAMLAYICI_YATAK = {"YATAK": ["BAZA", "BASLIK", "ALEZ", "YASTIK"], "BAZA": ["BASLIK", "YATAK"], "BASLIK": ["BAZA", "YATAK"],
                     "SET": ["ALEZ", "YASTIK", "NEVRESIM"], "YATAK PEDI": ["ALEZ", "YASTIK"]}
TAMAMLAYICI = {**TAMAMLAYICI_YATAK, "YASTIK": ["YASTIK KILIFI", "ALEZ"], "YORGAN": ["NEVRESIM", "YASTIK"], "NEVRESIM": ["YORGAN", "YASTIK"],
               "ALEZ": ["CARSAF", "NEVRESIM"], "CARSAF": ["ALEZ", "NEVRESIM"], "PIKE": ["NEVRESIM", "YASTIK"],
               "YASTIK KILIFI": ["YASTIK", "NEVRESIM"]}
KATEGORIYE_OZEL = {"boyun_destegi", "ortopedik", "sivi_gecirmez", "saten", "yastik_koruma", "sert", "orta_sert", "kabarik",
                   "depolama", "iki_parca", "hareket_izolasyonu", "lateks", "visco", "yumusak", "seri_uyumu"}
SAYI_KELIME = {"bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10,
               "yirmi": 20, "otuz": 30, "kirk": 40, "elli": 50, "yuz": 100}
SIRA = [(r"\b(ilk|birinci|1\.|bir numara|1 numara)", 0), (r"\b(ikinci|2\.|iki numara|2 numara)", 1),
        (r"\b(ucuncu|3\.|uc numara|3 numara)", 2), (r"\b(sonuncu|en son|son secenek)", -1)]


def _bas(s: str) -> str:
    """Türkçe doğru ilk harf büyütme (i → İ)."""
    return (s[:1].replace("i", "İ").upper() + s[1:]) if s else s


def _kucuk(s: str) -> str:
    """Türkçe doğru küçük harf (İnce → ince, IŞIK → ışık)."""
    return s.replace("İ", "i").replace("I", "ı").lower()


def _gov(s: str) -> list[str]:
    """Basit Türkçe gövdeleme: kelimenin ilk 5 harfi (yastığı, yastıklar -> yasti)."""
    return [w[:5] for w in normalize(s).split() if len(w) > 1]


# ====================================================================== niyet modeli
class NiyetModeli:
    """Kelime + karakter (3,4)-gram özellikli Multinomial Naive Bayes (Laplace yumuşatma)."""

    def __init__(self, ornekler: dict[str, list[str]]):
        self.ornekler = ornekler
        self._egit([(n, m) for n, ms in ornekler.items() for m in ms])
        self.loo_dogruluk = self._loo()

    @staticmethod
    def ozellikler(metin: str) -> list[str]:
        n = normalize(metin)
        f = ["w:" + w for w in n.split()]
        s = f" {n} "
        f += ["c:" + s[i:i + k] for k in (3, 4) for i in range(len(s) - k + 1)]
        return f

    def _egit(self, veri):
        self.sinif_say = Counter(n for n, _ in veri)
        self.kelime = defaultdict(Counter)
        for n, m in veri:
            self.kelime[n].update(self.ozellikler(m))
        self.sozluk = {f for c in self.kelime.values() for f in c}
        self.toplam = {n: sum(c.values()) for n, c in self.kelime.items()}
        self.n = len(veri)

    def olasiliklar(self, metin: str) -> list[tuple[str, float]]:
        f = [o for o in self.ozellikler(metin) if o in self.sozluk]   # eğitimde hiç görülmeyen özellikler yok sayılır
        V = len(self.sozluk) + 1
        log = {}
        for n in self.sinif_say:
            lp = math.log(self.sinif_say[n] / self.n)
            for o in f:
                lp += math.log((self.kelime[n][o] + 1) / (self.toplam[n] + V))
            log[n] = lp
        sicaklik = max(1.0, len(f) / 6)            # uzun metinlerde aşırı kesin olasılıkları yumuşatır
        mx = max(log.values())
        e = {n: math.exp((v - mx) / sicaklik) for n, v in log.items()}
        z = sum(e.values())
        return sorted(((n, v / z) for n, v in e.items()), key=lambda x: -x[1])

    def _loo(self) -> float:
        veri = [(n, m) for n, ms in self.ornekler.items() for m in ms]
        dogru = 0
        for i, (n, m) in enumerate(veri):
            gecici = NiyetModeli.__new__(NiyetModeli)
            gecici._egit(veri[:i] + veri[i + 1:])
            dogru += gecici.olasiliklar(m)[0][0] == n
        return round(dogru / len(veri), 3)


# ====================================================================== öneri modeli (TF-IDF)
class TfIdf:
    def __init__(self, belgeler: dict[str, str]):
        self.belgeler = {k: Counter(_gov(v)) for k, v in belgeler.items()}
        df = Counter(t for c in self.belgeler.values() for t in c)
        N = len(self.belgeler)
        self.idf = {t: math.log((N + 1) / (d + 1)) + 1 for t, d in df.items()}
        self.vek = {k: self._vek(c) for k, c in self.belgeler.items()}

    def _vek(self, c: Counter) -> dict:
        v = {t: (1 + math.log(n)) * self.idf.get(t, 0) for t, n in c.items()}
        z = math.sqrt(sum(x * x for x in v.values())) or 1
        return {t: x / z for t, x in v.items()}

    def benzerlik(self, sorgu: str, anahtar: str) -> float:
        q = self._vek(Counter(_gov(sorgu)))
        d = self.vek[anahtar]
        return sum(x * d.get(t, 0) for t, x in q.items())


# ====================================================================== asistan
class SatisAsistani:
    def __init__(self, kb_yolu: Path = VERI / "malzeme_bilgisi.json", niyet_yolu: Path = VERI / "asistan_niyet_verisi.json"):
        kb = json.loads(kb_yolu.read_text(encoding="utf-8"))
        self.kaynak = kb["kaynak"]
        self.kb = {u["model"]: u for u in kb["urunler"]}
        self.niyet = NiyetModeli(json.loads(niyet_yolu.read_text(encoding="utf-8"))["niyetler"])
        self.tfidf = TfIdf({m: " ".join([u["ad"], u["kumas"], u["dolgu"], u["alt_katman"], u["ozellikler"],
                                          " ".join(ETIKET_AD.get(e, e) for e in u["etiketler"])]) for m, u in self.kb.items()})
        # model adı anahtar kelimeleri (bambu, kapok, sleepgel...) – soru/seçimde ürünü tanımak için
        genel = {"yastik", "yorgan", "alez", "nevresim", "seti", "set", "tkm", "pike", "carsaf", "kilifi", "kilif",
                 "fitted", "pamuk", "2li", "sivi", "gecirmez", "yorgan+yastik", "ck", "tk", "ve", "cift", "tek", "kisilik",
                 "alezi", "battal", "soft", "natura", "yatak", "baza", "baslik", "visco", "latex", "topper", "pedi",
                 "havuzlu", "hvz"}
        say = Counter()
        kel = {}
        for m in self.kb:
            k = {w for w in normalize(m).split() if len(w) > 2 and w not in genel and not w.isdigit()}
            kel[m] = k
            say.update(k)
        self.model_kelime = {}
        for m, k in kel.items():
            secili = {w for w in k if say[w] <= 3}
            if not secili and k:                     # hepsi yaygınsa en ayırt edici (en seyrek) kelime(ler)
                en_az = min(say[w] for w in k)
                secili = {w for w in k if say[w] == en_az}
            self.model_kelime[m] = secili
        self.sohbetler: dict[str, dict] = {}
        self._eslesme: dict = {}
        self.yz_motor = None        # yapay zekâ fiyat motoru (main.py bağlar; yz_fiyat/model.py)

    # ------------------------------------------------------------------ bilgi
    def model_bilgisi(self) -> dict:
        return {"niyet_modeli": "Multinomial Naive Bayes (kelime + karakter 3/4-gram)",
                "niyet_sayisi": len(self.niyet.ornekler), "egitim_ornegi": self.niyet.n,
                "loo_dogruluk": self.niyet.loo_dogruluk, "bilgi_bankasi_urun": len(self.kb), "kaynak": self.kaynak,
                "oneri_modeli": "etiket eşleşmesi + TF-IDF benzerliği + bütçe uyumu",
                "llm": bool(os.environ.get("ANTHROPIC_API_KEY")), "llm_modeli": LLM_MODELI,
                "fiyat_modeli": self.yz_motor.model_ozeti() if self.yz_motor and self.yz_motor.hazir else None}

    def yeni_durum(self) -> dict:
        return {"asama": "kesif", "kategori": None, "kuyruk": [], "ihtiyac": [], "kacin": [], "baglam": [],
                "ebat": None, "adet": None, "butce": None, "metin": "", "oneriler": [], "gosterilen": [],
                "secili": None, "sepet": [], "sorulan": [], "ilk_talep": None, "son_adet": None}

    # ------------------------------------------------------------------ çıkarım
    def cikar(self, metin: str, durum: dict) -> dict:
        n = normalize(metin)
        ham = tr_kucuk(metin)
        s: dict = {"ihtiyac": [], "kacin": [], "baglam": []}
        # kategori
        kats = []
        if not any(re.search(desen, n) for desen, _ in KATEGORI_DESEN):
            n = _yazim_duzelt(n)     # "yatk", "yorgn", "baslk" gibi yazım hataları
        for desen, kat in KATEGORI_DESEN:
            for m in re.finditer(desen, n):
                if not any(a <= m.start() < b for a, b in s.get("_kat_span", [])):
                    s.setdefault("_kat_span", []).append(m.span())
                    if kat and kat not in kats:
                        kats.append(kat)
        if {"YATAK", "BAZA", "BASLIK"} <= set(kats):          # üçü birlikte istendiyse set olarak ele al
            kats = ["SET"] + [k for k in kats if k not in ("YATAK", "BAZA", "BASLIK", "SET")]
        s["kategoriler"] = kats
        s["kapsam_disi"] = bool(re.search(KAPSAM_DISI, n)) and not kats
        # ihtiyaç etiketleri (olumsuzlama ile)
        for desen, etiketler, ipucu, baglam in IHTIYAC_DESEN:
            m = re.search(desen, n)
            if not m:
                continue
            olumsuz = bool(OLUMSUZ.search(n[m.end():m.end() + 25])) or bool(re.search(r"\b(alerjim|alerji) (yok|yoktur)", n) and desen.startswith("alerji"))
            hedef = s["kacin"] if olumsuz else s["ihtiyac"]
            for e in etiketler:
                if e not in hedef:
                    hedef.append(e)
            if baglam and not olumsuz:
                s["baglam"].append(baglam)
            if ipucu and not olumsuz:
                s.setdefault("ipucu", ipucu)
        if "kaz tuyu" in n and re.search(r"kaz tuyu\W+(\w+\s)?(olmasin|istemem|istemiyorum)", n):
            s["kacin"].append("alerji_riski")
        if "alerji_dostu" in s["ihtiyac"]:
            s["kacin"].append("alerji_riski")
        # bütçe (ham metin: ₺ ve noktalar korunur)
        b = None
        bm = re.search(r"(\d{1,3}(?:[.\s]\d{3})+|\d+(?:,\d+)?)\s*(bin|k)?\s*(?:tl|₺|lira)", ham)
        if not bm:
            bm = re.search(r"(?:butce\w*|en fazla|maksimum|max|ust limit)\D{0,20}?(\d{1,3}(?:[.\s]\d{3})+|\d+(?:,\d+)?)\s*(bin|k)?", ham)
        if not bm:
            bm = re.search(r"(\d+(?:,\d+)?)\s*(bin)\b", ham)
        if bm:
            sayi = float(re.sub(r"[.\s]", "", bm.group(1)).replace(",", "."))
            if bm.group(2):
                sayi *= 1000
            if sayi >= 50:
                b = sayi
                if re.search(r"toplam|hepsi|tamami|toplamda", ham) and (durum.get("adet") or 0) > 1:
                    b = b / durum["adet"]
        s["butce"] = b
        # ebat
        temiz = n
        if bm:
            temiz = normalize(ham[:bm.start()] + " " + ham[bm.end():])
        em = re.search(r"\b(\d{2,3})x(\d{2,3})\b", temiz)
        if em:
            s["ebat"] = f"{em.group(1)}x{em.group(2)}"
            temiz = temiz.replace(em.group(0), " ")
        elif re.search(r"\btek kisilik|\btek kisi\b", temiz):
            s["ebat"] = "TEK KISILIK"
        elif re.search(r"cift kisilik|iki kisilik|2 kisilik|cift kisi\b", temiz):
            s["ebat"] = "CIFT KISILIK"
        elif re.search(r"\bbattal|\bking\b|genis", temiz):
            s["ebat"] = "BATTAL"
        if not s.get("ebat") and durum.get("asama") == "ebat":
            if re.search(r"\bcift\b|\biki\b", temiz):
                s["ebat"] = "CIFT KISILIK"
            elif re.search(r"\btek\b", temiz):
                s["ebat"] = "TEK KISILIK"
        temiz = re.sub(r"\b(2|iki|tek|cift) kisilik", " ", temiz)
        # adet
        # ebat yalnızca sayı olarak verildiyse ("160 lık", "180 başlık")
        if not s.get("ebat"):
            gm = re.search(r"\b(80|90|100|120|140|150|160|170|180|190|200|210)\s*(lik|luk|lık|cm|basli\w*|\b(?=\s*(baza|yatak|set))|$)", temiz)
            if gm and (durum.get("asama") == "ebat" or gm.group(2)):
                s["ebat"] = gm.group(1)
                temiz = temiz.replace(gm.group(0), " ")
        a = None
        am = re.search(r"\b(\d+)\s*(?:adet|tane|tn|ad\b|parca|oda|takim|kisilik oda|yatak icin|misafir)", temiz)
        if not am:
            am = re.search(r"\b(\d+)\s+(?:yastik|yorgan|nevresim|alez|carsaf|pike|kilif)", temiz)
        if am:
            a = int(am.group(1))
        else:
            wm = re.search(r"\b(" + "|".join(SAYI_KELIME) + r")\s+(?:adet|tane|parca|takim|yastik|yorgan|nevresim|alez|carsaf|pike|kilif)", temiz)
            if wm and wm.group(1) != "bir" or (wm and re.search(r"\bbir (adet|tane)", temiz)):
                a = SAYI_KELIME[wm.group(1)]
            elif re.search(r"\bbir cift\b", temiz):
                a = 2
            elif durum.get("asama") == "adet" and re.fullmatch(r"\s*(\d+)\s*", temiz):
                a = int(temiz)
            elif durum.get("asama") == "adet" and temiz.strip() in SAYI_KELIME:
                a = SAYI_KELIME[temiz.strip()]
        if a is not None and 0 < a <= 5000:
            s["adet"] = a
        # seçim (sıra / en ucuz / model adı)
        if durum.get("asama") == "oneri" and re.fullmatch(r"\s*([1-3])\s*\.?\s*", n):
            s["sira"] = int(n.strip(" .")) - 1
        for desen, i in SIRA:
            if "sira" not in s and re.search(desen, n):
                s["sira"] = i
                break
        if re.search(r"en ucuz|en uygun|en hesapli", n):
            s["en_ucuz"] = True
        s["_n"] = n
        s["modeller"] = [m for m, k in self.model_kelime.items() if any(re.search(rf"\b{re.escape(w)}", n) for w in k)]
        s.pop("_kat_span", None)
        return s

    def llm_cikar(self, metin: str, durum: dict) -> dict | None:
        anahtar = os.environ.get("ANTHROPIC_API_KEY")
        if not anahtar:
            return None
        istem = (
            "Bir ev tekstili satış asistanının dil anlama modülüsün. Müşteri mesajından yalnızca aşağıdaki alanları çıkar ve "
            "SADECE JSON döndür. Bilmediğin alanı null bırak, uydurma.\n"
            f"kategori: {list(KATEGORI_AD)} içinden biri veya null\n"
            f"ihtiyac: şu etiketlerin alt kümesi {sorted(ETIKET_AD)}\n"
            "kacin: müşterinin istemediği etiketler (aynı listeden)\n"
            "ebat: '160x200' biçiminde ya da TEK KISILIK / CIFT KISILIK / BATTAL veya null\n"
            "adet: tam sayı veya null; butce: adet başı TL (sayı) veya null\n"
            f"Önceki konuşma durumu: kategori={durum.get('kategori')}, aşama={durum.get('asama')}\n"
            f"Mesaj: {metin}"
        )
        govde = json.dumps({"model": LLM_MODELI, "max_tokens": 300, "messages": [{"role": "user", "content": istem}]}).encode()
        istek = urllib.request.Request("https://api.anthropic.com/v1/messages", data=govde, headers={
            "x-api-key": anahtar, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        try:
            with urllib.request.urlopen(istek, timeout=15) as r:
                yanit = json.loads(r.read())
            t = "".join(p.get("text", "") for p in yanit.get("content", []))
            d = json.loads(t[t.find("{"): t.rfind("}") + 1])
            return {"kategori": d.get("kategori") if d.get("kategori") in KATEGORI_AD else None,
                    "ihtiyac": [e for e in d.get("ihtiyac") or [] if e in ETIKET_AD],
                    "kacin": [e for e in d.get("kacin") or [] if e in ETIKET_AD],
                    "ebat": d.get("ebat") if isinstance(d.get("ebat"), str) else None,
                    "adet": int(d["adet"]) if isinstance(d.get("adet"), (int, float)) and d["adet"] > 0 else None,
                    "butce": float(d["butce"]) if isinstance(d.get("butce"), (int, float)) and d["butce"] > 0 else None}
        except Exception:
            return None

    # ------------------------------------------------------------------ ürün yardımcıları
    def kb_modeli(self, u) -> str | None:
        """Veritabanı satırını bilgi bankası modeline eşler. Eski kayıtlarda model alanı ebatla birlikte tutulmuş
        olabilir ('PAMUK ALEZ (100x200)', 'YORGAN (KAPOK) TK'); aynı kategorideki en uzun ön ek eşleşmesi alınır."""
        anahtar = (u.kategori, u.model)
        if anahtar not in self._eslesme:
            m = kb_modeli_bul(self.kb, u.kategori, u.model)
            self._eslesme[anahtar] = m
        return self._eslesme[anahtar]

    def _katalog(self, urunler) -> dict[str, list]:
        g = defaultdict(list)
        for u in urunler:
            m = self.kb_modeli(u)
            if m and (u.stok_adedi or 0) > 0:
                g[m].append(u)
        return g

    @staticmethod
    def _ebat_ad(e: str) -> str:
        return {"TEK KISILIK": "Tek kişilik", "CIFT KISILIK": "Çift kişilik", "BATTAL": "Battal", "": "Standart"}.get(e, e)

    @staticmethod
    def _varyant_sec(varyantlar: list, istek: str | None):
        if len(varyantlar) == 1:
            return varyantlar[0]
        if not istek:
            return None
        for v in varyantlar:
            if v.ebat == istek:
                return v
        kisilik_gen = {"TEK KISILIK": 100, "CIFT KISILIK": 160, "BATTAL": 200}

        def genislik(e):
            m = re.match(r"(\d+)(?:x(\d+))?$", e or "")   # 160x200 ya da başlıkta yalnız genişlik (160)
            return int(m.group(1)) if m else kisilik_gen.get(e)
        hedef = genislik(istek)
        adaylar = [(abs(genislik(v.ebat) - hedef), v) for v in varyantlar if genislik(v.ebat) is not None] if hedef else []
        if not adaylar:
            return None
        fark, v = min(adaylar, key=lambda x: x[0])
        if fark == 0 and re.fullmatch(r"\d+x\d+", istek):
            # aynı genişlikte birden fazla boy varsa (160x190 / 160x200) boy farkı en küçük olanı seç
            boy = int(istek.split("x")[1])
            ayni = [u for u in varyantlar if genislik(u.ebat) == hedef and re.fullmatch(r"\d+x\d+", u.ebat or "")]
            if ayni:
                return min(ayni, key=lambda u: abs(int(u.ebat.split("x")[1]) - boy))
        return v if fark <= (10 if re.fullmatch(r"\d+(x\d+)?", istek) and any(re.fullmatch(r"\d+(x\d+)?", u.ebat or "") for u in varyantlar) else 45) else None

    def _puanla(self, durum: dict, katalog: dict) -> list[dict]:
        kat = durum["kategori"]
        ihtiyac = [e for e in durum["ihtiyac"] if e not in ("dayanikli",) or kat in ("NEVRESIM", "CARSAF", "YASTIK KILIFI", "YATAK", "BAZA", "SET")]
        if kat in ("BAZA", "BASLIK"):    # yatağa ait konfor ihtiyaçları baza/başlık seçiminde aranmaz
            ihtiyac = [e for e in ihtiyac if e in ("depolama", "iki_parca", "ekonomik", "premium", "otel_tipi", "dayanikli", "kapali",
                                                   "seri_uyumu")]
        d = durum
        kacin = set(durum["kacin"])
        modeller = [m for m in katalog if self.kb[m]["kategori"] == kat]
        if not modeller:
            return []
        fiyatlar = {}
        for m in modeller:
            v = self._varyant_sec(katalog[m], durum["ebat"])
            fiyatlar[m] = (v or min(katalog[m], key=lambda u: u.gecerli_fiyat)).gecerli_fiyat
        pmin, pmax = min(fiyatlar.values()), max(fiyatlar.values())
        sonuc = []
        for m in modeller:
            bilgi = self.kb[m]
            et = set(bilgi["etiketler"])
            eslesen = [e for e in ihtiyac if e in et]
            # eş anlamlı yakın etiketler kısmi puan alır
            yakin = {"serin": {"terletmez", "nefes_alir", "nem_ceker"}, "terletmez": {"serin", "nefes_alir"},
                     "alerji_dostu": {"antibakteriyel", "hijyen", "dogal"}, "hijyen": {"antibakteriyel"},
                     "sicak": {"isi_dengeleyici", "agir"}, "dort_mevsim": {"isi_dengeleyici"},
                     "otel_tipi": {"dayanikli", "kolay_bakim", "premium"}, "premium": {"otel_tipi"},
                     "ortopedik": {"visco", "vucuda_uyum", "orta_sert"}, "kolay_bakim": {"utu_istemez"},
                     "utu_istemez": {"kolay_bakim"}, "orta_sert": {"sert", "vucuda_uyum"}, "sert": {"orta_sert"},
                     "yumusak": {"visco", "lateks", "vucuda_uyum"}, "visco": {"lateks"}, "lateks": {"visco"},
                     "serin": {"isi_dengeleyici", "terletmez", "nefes_alir", "nem_ceker"},
                     "dayanikli": {"cift_tarafli", "yay_bonel"}}
            kismi = [e for e in ihtiyac if e not in et and yakin.get(e, set()) & et]
            ih_puan = (len(eslesen) + 0.5 * len(kismi)) / len(ihtiyac) if ihtiyac else 0.5
            metin_puan = min(1.0, self.tfidf.benzerlik(durum["metin"], m) * 2.2)
            fiyat = fiyatlar[m]
            oran = (fiyat - pmin) / (pmax - pmin) if pmax > pmin else 0.5
            if durum["butce"]:
                butce_puan = 1.0 if fiyat <= durum["butce"] else max(0.0, 1 - (fiyat - durum["butce"]) / durum["butce"] * 2)
            elif "ekonomik" in ihtiyac:
                butce_puan = 1 - oran
            elif "premium" in ihtiyac:
                butce_puan = oran
            else:
                butce_puan = 0.7
            ceza = 0.35 * len(kacin & et)
            if "sert" in ihtiyac and "yumusak" in et and "sert" not in et:
                ceza += 0.1
            if "yumusak" in ihtiyac and "sert" in et:
                ceza += 0.15
            if "sicak" in ihtiyac and "serin" in et:
                ceza += 0.15
            if "serin" in ihtiyac and ("sicak" in et or "agir" in et):
                ceza += 0.2
            # seri uyumu: sepetteki yatağın serisinden baza/başlık
            seri = 0.0
            aileler = {self.kb[k["model"]].get("aile") for k in d["sepet"] if self.kb.get(k["model"], {}).get("aile")}
            if kat in YATAK_GRUBU and bilgi.get("aile") and bilgi["aile"] in aileler:
                seri = 0.3
                if "seri_uyumu" in ihtiyac:
                    eslesen.append("seri_uyumu")
                    ih_puan = (len(eslesen) + 0.5 * len(kismi)) / len(ihtiyac)
            # istenen ölçüsü olmayan model geri sıraya
            if durum["ebat"]:
                vv = self._varyant_sec(katalog[m], durum["ebat"])
                olc = r"(\d+)x\d+"
                if vv is None or (re.fullmatch(olc, vv.ebat or "") and re.fullmatch(olc, durum["ebat"]) and
                                  abs(int(vv.ebat.split("x")[0]) - int(durum["ebat"].split("x")[0])) > 30):
                    ceza += 0.25
            puan = max(0.0, 0.6 * ih_puan + 0.15 * metin_puan + 0.25 * butce_puan - ceza + seri)
            nedenler = [ETIKET_AD[e] for e in eslesen if e != "seri_uyumu"]
            if seri:
                nedenler.insert(0, "sepetteki ürünle aynı seri")
            if durum["butce"] and fiyat <= durum["butce"]:
                nedenler.append("bütçenize uygun")
            elif durum["butce"]:
                nedenler.append(f"bütçeyi %{round((fiyat / durum['butce'] - 1) * 100)} aşıyor")
            if kacin & et:
                nedenler.append("dikkat: " + ", ".join(ETIKET_AD[e] for e in kacin & et))
            sonuc.append({"model": m, "puan": puan, "uyum": int(round(min(0.99, puan) * 100)), "nedenler": nedenler,
                          "fiyat": fiyat, "eslesen": eslesen})
        sonuc.sort(key=lambda x: (-x["puan"], x["fiyat"]))
        return sonuc

    def _kart(self, o: dict, katalog: dict, durum: dict) -> dict:
        bilgi = self.kb[o["model"]]
        vars_ = katalog[o["model"]]
        v = self._varyant_sec(vars_, durum["ebat"])
        fiyat_metni = tl(v.gecerli_fiyat) if v else tl(min(u.gecerli_fiyat for u in vars_)) + "'den başlayan"
        return {"model": o["model"], "ad": bilgi["ad"], "kategori": bilgi["kategori"], "uyum": o["uyum"],
                "nedenler": o["nedenler"], "kumas": bilgi["kumas"], "dolgu": bilgi["dolgu"], "alt_katman": bilgi["alt_katman"],
                "ozellikler": bilgi["ozellikler"], "etiketler": [ETIKET_AD.get(e, e) for e in bilgi["etiketler"]],
                "fiyat": v.gecerli_fiyat if v else min(u.gecerli_fiyat for u in vars_), "fiyat_metni": fiyat_metni,
                "urun_id": v.id if v else None, "ebat": self._ebat_ad(v.ebat) if v else None,
                "varyantlar": [self._ebat_ad(u.ebat) for u in vars_],
                "sekil": bilgi.get("sekil", ""),
                "gorsel": gorsel_yolu(bilgi["kategori"], o["model"], self.kb),
                "onizleme": self._onizleme(o["model"], v or min(vars_, key=lambda u: u.gecerli_fiyat))}

    # ------------------------------------------------------------------ 3B önizleme verisi
    def _sepet_ebati(self, d: dict, kat: str) -> str | None:
        """Yeni kategori yatak ölçüsüne bağlıysa (baza, başlık, alez, çarşaf...) sepetteki yatağın ölçüsünü devralır."""
        if kat not in YATAK_GRUBU | {"ALEZ", "CARSAF"}:
            return None
        for k in d["sepet"]:
            if self.kb.get(k["model"], {}).get("kategori") in ("YATAK", "SET", "BAZA") and re.fullmatch(r"\d+x\d+", k.get("ebat") or ""):
                return k["ebat"]
        return None

    @staticmethod
    def _olcu(kat: str, ebat: str) -> tuple[int, int]:
        m = re.fullmatch(r"(\d+)x(\d+)", ebat or "")
        if m:
            return int(m.group(1)), int(m.group(2))
        if re.fullmatch(r"\d+", ebat or ""):
            return int(ebat), 200
        if kat in ("YORGAN", "NEVRESIM", "PIKE"):
            return {"TEK KISILIK": (155, 215), "CIFT KISILIK": (195, 215), "BATTAL": (215, 235)}.get(ebat, (195, 215))
        if kat in ("YASTIK", "YASTIK KILIFI"):
            return 50, 70
        return 160, 200

    @staticmethod
    def _tekstil_rengi(model: str) -> str:
        palet = ["#E8DCCB", "#C9D6E3", "#E5C7C1", "#D4DCC7", "#F1E7D0", "#CBD2DD", "#E9D5E0", "#DCE6E9"]
        if "SATEN" in model or "JOVELYN" in model:
            return "#E9D8C4"
        if "ANTRASIT" in model:
            return "#4B5563"
        return palet[sum(map(ord, model)) % len(palet)]

    def _onizleme(self, model: str, v) -> dict:
        b = self.kb[model]
        kat = b["kategori"]
        en, boy = self._olcu(kat, v.ebat if v else "")
        o = dict(b.get("onizleme") or {})
        if not o:
            tur = {"YASTIK": "yastik", "YASTIK KILIFI": "yastik", "YORGAN": "yorgan", "NEVRESIM": "nevresim", "PIKE": "pike",
                   "ALEZ": "alez", "CARSAF": "carsaf"}.get(kat, "yorgan")
            kalinlik = {"yastik": 14, "yorgan": 5, "nevresim": 4, "pike": 1.5, "alez": 1.5, "carsaf": 1}[tur]
            if "ALEZ" in model and ("YASTIK" in model or en <= 70):
                tur, kalinlik = "yastik", 10
            renk = "#FFFFFF" if tur in ("alez", "carsaf") or kat == "YASTIK" else self._tekstil_rengi(model)
            o = {"tur": tur, "yukseklik": kalinlik, "renk": renk}
        o.update({"en": en, "boy": boy, "ad": b["ad"]})
        return o

    def _sahne(self, d: dict) -> dict | None:
        """Sepetteki ürünlerden birleşik oda önizlemesi: baza + yatak + başlık + ped/alez/çarşaf + örtü + yastıklar.
        Her parça ürünün kendi 3B tarifini taşır (ayak tipi, başlık stili, desen, yastık formu...)."""
        if not d["sepet"]:
            return None
        p: dict = {}
        en, boy = None, None
        yastik_adet = 0
        for k in d["sepet"]:
            b = self.kb.get(k["model"])
            if not b:
                continue
            kat, o = b["kategori"], dict(b.get("onizleme") or {})
            o["ad"] = b["ad"]
            if kat in ("YATAK", "BAZA", "SET") and en is None and re.fullmatch(r"\d+x\d+", k.get("ebat") or ""):
                en, boy = self._olcu(kat, k["ebat"])
            if kat == "YATAK":
                p["yatak"] = o
            elif kat == "BAZA":
                p["baza"] = o
            elif kat == "BASLIK":
                p["baslik"] = o
            elif kat == "SET":
                p["yatak"] = {"katmanlar": o.get("katmanlar"), "yukseklik": o.get("yatak_yukseklik", 26),
                              "ad": o.get("yatak_ad", b["ad"])}
                p["baza"] = {"renk": o["renk"], "havuzlu": o.get("havuzlu"), "ayak": o.get("ayak"),
                             "yukseklik": o.get("baza_yukseklik", 35), "biye": o.get("biye"), "ad": b["ad"]}
                p["baslik"] = {"renk": o["renk"], "stil": o.get("stil"), "yukseklik": o.get("baslik_yukseklik", 120),
                               "biye": o.get("biye"), "ad": b["ad"]}
            elif kat == "YATAK PEDI":
                p["ped"] = o
            elif kat == "ALEZ" and o.get("tur") == "alez":
                p["alez"] = o
            elif kat == "CARSAF":
                p["carsaf"] = o
            elif kat in ("NEVRESIM", "YORGAN", "PIKE"):
                if kat == "NEVRESIM" or "ortu" not in p:
                    p["ortu"] = o
            elif kat == "YASTIK":
                yastik_adet += k["adet"]
                p["yastik"] = {**o, **({"kilif": p["yastik"]["kilif"]} if "yastik" in p and "kilif" in p["yastik"] else {})}
            elif kat == "YASTIK KILIFI":
                p.setdefault("yastik", {"tur": "yastik", "stil": "standart", "yukseklik": 14, "renk": "#FFFFFF"})["kilif"] = o
        if en is None:
            en, boy = 160, 200
            for k in d["sepet"]:
                if self.kb.get(k["model"], {}).get("kategori") in ("ALEZ", "CARSAF") and re.fullmatch(r"\d+x\d+", k.get("ebat") or ""):
                    en, boy = self._olcu("ALEZ", k["ebat"])
                    break
        if not p:
            return None
        if "yastik" in p:
            p["yastik"]["adet"] = max(1, min(2 if en >= 140 else 1, yastik_adet or 2))
        return {"tur": "sahne", "en": en, "boy": boy, "parcalar": p,
                "baslik": "Siparişinizin 3B önizlemesi" if d["asama"] == "onay" else "Sepetinizin 3B önizlemesi"}

    # ------------------------------------------------------------------ ana giriş
    def mesaj(self, sohbet_id: str | None, kullanici_id: int, metin: str, urunler, hesapla, siparis_ver) -> dict:
        anahtar = f"{kullanici_id}:{sohbet_id}" if sohbet_id else None
        if not anahtar or anahtar not in self.sohbetler:
            sohbet_id = secrets.token_hex(6)
            anahtar = f"{kullanici_id}:{sohbet_id}"
            self.sohbetler[anahtar] = self.yeni_durum()
        d = self.sohbetler[anahtar]
        metin = (metin or "").strip()[:600]
        log: list[str] = []
        cevap = self._isle(d, metin, urunler, hesapla, siparis_ver, log)
        cevap.setdefault("hizli", [])
        cevap.setdefault("kartlar", [])
        cevap.setdefault("siparis", None)
        if "sepet" not in cevap:
            cevap["sepet"] = self._sepet_ozet(d, hesapla) if d["sepet"] else None
        cevap["sohbet_id"] = sohbet_id
        cevap["asama"] = d["asama"]
        cevap["analiz"]["adimlar"] = log
        cevap["analiz"]["slotlar"] = {
            "Kategori": KATEGORI_AD.get(d["kategori"], "—") if d["kategori"] else "—",
            "İhtiyaçlar": ", ".join(ETIKET_AD.get(e, e) for e in d["ihtiyac"]) or "—",
            "Kaçınılacak": ", ".join(ETIKET_AD.get(e, e) for e in d["kacin"] if e != "alerji_riski") or
                           ("alerji riski" if "alerji_riski" in d["kacin"] else "—"),
            "Bağlam": ", ".join(d["baglam"]) or "—",
            "Ebat": self._ebat_ad(d["ebat"]) if d["ebat"] else "—",
            "Adet": str(d["adet"]) if d["adet"] else "—",
            "Bütçe (adet başı)": tl(d["butce"]) if d["butce"] else "—",
            "Seçili ürün": self.kb[d["secili"]]["ad"] if d["secili"] else "—",
            "Sepet": f"{len(d['sepet'])} kalem" if d["sepet"] else "boş",
        }
        if d.get("yz"):
            cevap["analiz"]["slotlar"]["Özel üretim"] = yz_ozet(d["yz"]["spec"])
        return cevap

    def sifirla(self, sohbet_id: str | None, kullanici_id: int):
        self.sohbetler.pop(f"{kullanici_id}:{sohbet_id}", None)

    # ------------------------------------------------------------------
    def _sepet_ozet(self, d: dict, hesapla) -> dict | None:
        try:
            h = hesapla(self._kalemler(d))
        except Exception:
            return None
        adlar = {k["urun_id"]: k["ad"] for k in d["sepet"] if k.get("urun_id")}
        return {"kalemler": [{"urun_id": k["urun_id"], "urun_adi": adlar.get(k["urun_id"], k["urun_adi"]), "adet": k["adet"],
                              "birim_fiyat": k["birim_fiyat"], "tutar": k["tutar"]} for k in h["kalemler"]],
                "malzeme_toplami": h["malzeme_toplami"], "operasyon_gideri": h["operasyon_gideri"],
                "kar_marji": h["kar_marji"], "genel_toplam": h["genel_toplam"], "stok_hatalari": h["stok_hatalari"]}

    def _isle(self, d, metin, urunler, hesapla, siparis_ver, log) -> dict:
        olas = self.niyet.olasiliklar(metin) if metin else [("selam", 1.0)]
        niyet, guven = olas[0]
        s = self.cikar(metin, d)
        nlu = "yerel model"
        llm = self.llm_cikar(metin, d) if metin and os.environ.get("ANTHROPIC_API_KEY") else None
        if llm:
            nlu = f"yerel model + LLM ({LLM_MODELI})"
            if llm["kategori"] and not s["kategoriler"]:
                s["kategoriler"] = [llm["kategori"]]
            for alan in ("ihtiyac", "kacin"):
                s[alan] += [e for e in llm[alan] if e not in s[alan]]
            for alan in ("ebat", "adet", "butce"):
                if s.get(alan) is None and llm[alan] is not None:
                    s[alan] = llm[alan]
        analiz = {"niyet": niyet, "guven": round(guven, 2), "olasiliklar": [[n, round(p, 2)] for n, p in olas[:3]], "nlu": nlu}
        log.append(f"niyet = {niyet} (%{round(guven * 100)})")
        bulunan = {k: v for k, v in s.items() if v and k not in ("modeller", "_n")}
        if bulunan:
            log.append("çıkarım: " + "; ".join(f"{k}={v}" for k, v in bulunan.items()))
        katalog = self._katalog(urunler)

        def yanit(cevap, **kw):
            return {"cevap": cevap, "analiz": analiz, **kw}

        if d["ilk_talep"] is None and metin and niyet not in ("selam",):
            d["ilk_talep"] = metin

        # ---------------- küresel niyetler
        if niyet == "sifirla" and guven > 0.4 and not s["kategoriler"]:
            d.clear()
            d.update(self.yeni_durum())
            log.append("durum sıfırlandı")
            return yanit("Baştan başlayalım. Bugün ne arıyorsunuz?", hizli=["Yatak", "Yastık", "Yorgan", "Nevresim takımı", "Alez"])

        # ---------------- onay aşaması: sipariş yalnızca açık onayla verilir
        if d["asama"] == "onay":
            olumlu = re.search(r"\b(evet|onayl|onay ver|tamam|olur|kabul|siparisi ver|siparisi olustur|ver gitsin|aynen|kesinlikle)", normalize(metin))
            olumsuz = re.search(r"\b(hayir|degil|istemiyorum|onaylamiyorum|vazgec|iptal|bekle|dur)\b", normalize(metin))
            if olumlu and not olumsuz and not s["kategoriler"]:
                log.append(f"açık onay alındı: \"{metin}\"")
                ozet = self._sepet_ozet(d, hesapla)
                if ozet and ozet["stok_hatalari"]:
                    d["asama"] = "sepet"
                    return yanit("Üzgünüm, onay sırasında stok değişmiş: " + "; ".join(ozet["stok_hatalari"]) +
                                 ". Adetleri düşürmemi ister misiniz?", hizli=["Sepeti göster"])
                talep = (f"Satış Asistanı sohbeti · ilk talep: \"{d['ilk_talep'] or '-'}\" · müşteri onayı: \"{metin}\" "
                         f"({datetime.now().strftime('%d.%m.%Y %H:%M')})")
                try:
                    siparis = siparis_ver(self._kalemler(d), talep)
                except Exception as hata:
                    detay = getattr(hata, "detail", str(hata))
                    log.append(f"sipariş hatası: {detay}")
                    d["asama"] = "sepet"
                    return yanit(f"Siparişi oluştururken bir sorun çıktı: {detay}. Sepeti düzenleyip tekrar deneyebiliriz.",
                                 hizli=["Sepeti göster"])
                log.append(f"siparis_olustur() → {siparis['seri_no']} · stok düşüldü")
                d["sepet"] = []
                d["asama"] = "tamam"
                d["secili"] = None
                return yanit(f"Siparişiniz oluşturuldu ✓\nSipariş no: {siparis['seri_no']}\nGenel toplam: "
                             f"{tl(siparis['toplam_tutar'])}\nÜrünler stoktan ayrıldı; teklif PDF'ini aşağıdan indirebilir, "
                             f"durumunu \"Siparişlerim\" sayfasından takip edebilirsiniz. Başka bir ihtiyacınız var mı?",
                             siparis=siparis, sepet=None, hizli=["Yeni ürün bak", "Teşekkürler"])
            if olumsuz or niyet == "red":
                d["asama"] = "sepet"
                log.append("onay verilmedi → sepet düzenleme")
                return yanit("Tamam, siparişi oluşturmadım. Sepette neyi değiştirmek istersiniz? Ürün çıkarabilir, adet "
                             "değiştirebilir ya da yeni ürün ekleyebiliriz.", hizli=["Sepeti göster", "Son ekleneni çıkar", "Yeni ürün ekle"])
            if not s["kategoriler"] and niyet not in ("sepet", "cikar", "soru"):
                return yanit("Siparişi oluşturmam için açık onayınız gerekiyor. \"Evet, onaylıyorum\" demeniz yeterli; "
                             "vazgeçtiyseniz \"hayır\" diyebilirsiniz.", hizli=["Evet, onaylıyorum", "Hayır, düzenleyelim"])
            d["asama"] = "sepet"

        # ---------------- özel üretim: yapay zekâ fiyat analizi (yz_fiyat)
        yz = self._yz_isle(d, metin, analiz, log, hesapla)
        if yz:
            return yz

        if niyet == "tesekkur" and guven > 0.5 and not s["kategoriler"]:
            if d["sepet"]:
                return yanit("Rica ederim. Sepetinizde ürünler bekliyor; isterseniz siparişi şimdi tamamlayabiliriz.",
                             hizli=["Siparişi tamamla", "Sepeti göster"])
            return yanit("Rica ederim, her zaman buradayım. Başka bir ürüne bakmak isterseniz yazmanız yeterli.",
                         hizli=["Yatak", "Yastık", "Yorgan", "Nevresim takımı", "Alez"])

        if niyet == "sepet" and guven > 0.4 and not (s["kategoriler"] and "sepet" not in normalize(metin)):
            if not d["sepet"]:
                return yanit("Sepetiniz şu an boş. Ne arıyorsunuz?", hizli=["Yatak", "Yastık", "Yorgan", "Nevresim takımı", "Alez"])
            return self._sepet_mesaji(d, hesapla, analiz, log, "Sepetinizin güncel durumu:")

        # "yeni ürün ekle" / "başka ürün bakalım": sepet korunur, hangi ürüne bakılacağı sorulur
        if re.search(r"\b(yeni|baska|bir) (bir )?urun|urun daha|bir sey daha|urune bakalim|urun ekle", normalize(metin)) \
                and not s["kategoriler"] and not s["modeller"] and not CIKARMA.search(normalize(metin)):
            d["kategori"], d["oneriler"], d["gosterilen"], d["secili"], d["asama"] = None, [], [], None, "kesif"
            d["ihtiyac"], d["kacin"], d["metin"] = [], [], ""
            log.append("yeni ürün isteği → sepet korundu, kategori soruldu")
            on = f"Tabii. Sepetinizdeki {len(d['sepet'])} ürün yerinde duruyor. " if d["sepet"] else "Tabii. "
            return yanit(on + "Hangi ürüne bakalım?", hizli=["Yatak", "Baza", "Başlık", "Yastık", "Yorgan", "Nevresim takımı", "Alez"])

        # sepetten çıkarma geri alınamaz bir işlem: model "çıkar" dese bile metinde açık bir çıkarma fiili aranır
        if niyet == "cikar" and d["sepet"] and not CIKARMA.search(normalize(metin)):
            log.append(f"niyet=çıkar (%{round(guven * 100)}) ama metinde çıkarma fiili yok → işlem yapılmadı")
            niyet = "belirsiz"
        if niyet == "cikar" and d["sepet"]:
            hedef = None
            for i in range(len(d["sepet"]) - 1, -1, -1):
                k = d["sepet"][i]
                if (s["kategoriler"] and k["kategori"] in s["kategoriler"]) or (s["modeller"] and k["model"] in s["modeller"]):
                    hedef = i
                    break
            hedef = len(d["sepet"]) - 1 if hedef is None else hedef
            cikan = d["sepet"].pop(hedef)
            log.append(f"sepetten çıkarıldı: {cikan['ad']}")
            if not d["sepet"]:
                d["asama"] = "kesif"
                return yanit(f"{cikan['ad']} sepetten çıkarıldı; sepetiniz boş. Başka bir ürüne bakalım mı?",
                             hizli=["Yatak", "Yastık", "Yorgan", "Nevresim takımı", "Alez"])
            return self._sepet_mesaji(d, hesapla, analiz, log, f"{cikan['ad']} sepetten çıkarıldı.")

        if niyet == "onay" and guven > 0.5 and d["asama"] == "sepet" and d["sepet"] and not s["kategoriler"]:
            log.append("onay niyeti → önce sipariş özeti gösterilir (iki adımlı onay)")
            return self._onay_iste(d, hesapla, analiz, log)
        if (niyet == "bitir" and guven > 0.35) or (niyet == "red" and d["asama"] == "sepet" and not s["kategoriler"]):
            if not d["sepet"]:
                return yanit("Sepetinizde henüz ürün yok. Size bir ürün bulalım mı?", hizli=["Yatak", "Yastık", "Yorgan", "Nevresim takımı", "Alez"])
            return self._onay_iste(d, hesapla, analiz, log)

        # ---------------- bilgi güncelleme
        if s["kapsam_disi"]:
            log.append("kapsam dışı kategori")
            return yanit("Bu ürün grubu (battaniye, yatak örtüsü, bebek yatağı, mobilya) için şimdilik \"Ürünler\" sayfasını "
                         "kullanabilirsiniz. Ben yatak, baza, başlık, set, yatak pedi ve ev tekstili (yastık, yorgan, nevresim, alez, "
                         "çarşaf, pike) konusunda yardımcı olabilirim.", hizli=["Yatak", "Baza", "Yastık", "Nevresim takımı"])
        if s["kategoriler"]:
            yeni = s["kategoriler"][0]
            if yeni != d["kategori"]:
                if d["kategori"] and d["secili"] is None and d["asama"] in ("oneri", "kesif"):
                    log.append(f"kategori değişti: {d['kategori']} → {yeni}")
                d["kategori"] = yeni
                d["ihtiyac"] = [e for e in d["ihtiyac"] if e not in KATEGORIYE_OZEL]
                d["kacin"] = [e for e in d["kacin"] if e not in KATEGORIYE_OZEL]
                d["oneriler"], d["gosterilen"], d["secili"] = [], [], None
                d["ebat"] = self._sepet_ebati(d, yeni) if d["sepet"] else d["ebat"]
                d["metin"] = ""
            for k in s["kategoriler"][1:]:
                if k not in d["kuyruk"] and k != d["kategori"]:
                    d["kuyruk"].append(k)
        degisti = False
        for e in s["ihtiyac"]:
            if e not in d["ihtiyac"]:
                d["ihtiyac"].append(e)
                degisti = True
            if e in d["kacin"]:
                d["kacin"].remove(e)
        for e in s["kacin"]:
            if e not in d["kacin"]:
                d["kacin"].append(e)
                degisti = True
            if e in d["ihtiyac"]:
                d["ihtiyac"].remove(e)
        for b in s["baglam"]:
            if b not in d["baglam"]:
                d["baglam"].append(b)
        if s.get("ebat"):
            d["ebat"] = s["ebat"]
        if s.get("adet"):
            d["adet"] = s["adet"]
        if s.get("butce"):
            d["butce"] = s["butce"]
            degisti = True
        if metin and niyet not in ("secim", "onay", "red", "selam"):
            d["metin"] += " " + metin
        if not d["kategori"]:
            ipucu = s.get("ipucu") or next((ETIKET_KATEGORI[e] for e in d["ihtiyac"] if e in ETIKET_KATEGORI), None)
            if ipucu:
                d["kategori"] = ipucu
                log.append(f"kategori ihtiyaçtan çıkarıldı → {ipucu}")

        if niyet == "selam" and guven > 0.5 and not d["kategori"] and not d["ihtiyac"]:
            return yanit("Merhaba, ben SmartCost satış asistanıyım. İhtiyacınızı anlatın; size uygun yatak, baza, başlık ya da "
                         "yastık, yorgan, nevresim gibi ürünleri yapı ve malzeme bilgisiyle önereyim, 3B önizlemesini göstereyim; "
                         "isterseniz siparişinizi de buradan oluşturayım.",
                         hizli=["Bel ağrım var, 160x200 yatak", "Yatak + baza + başlık seti", "Boyun ağrım var, yastık lazım", "Kışın üşüyorum, yorgan", "180x130 kadife başlık, 72 düğme, el işçiliği, 10 adet",
                                "Otel için 40 nevresim takımı"])

        # ---------------- "fark etmez, öner": doğrudan öneri
        if d["kategori"] and re.search(r"fark etmez|farketmez|siz secin|sen sec|\boner(in|ir misin|i)?\b|hepsi olur", normalize(metin)) \
                and not s["modeller"] and s.get("sira") is None:
            return self._oner(d, katalog, analiz, log)

        # ---------------- ürün sorusu (bilgi bankasından)
        soru_bicimi = "?" in metin or re.search(r"\b(nedir|ne demek|farki|fark ne|icinde ne|ici ne|neden|nasil)\b|\b(mi|mu|mı|mü)\b|\b\w+ (yapar|tutar|ister|eder) mi", normalize(metin))
        if (niyet == "soru" and guven > 0.3 and not (degisti and not soru_bicimi)) or (soru_bicimi and niyet not in ("ucuz", "baska", "sepet")):
            cvp = self._soru_cevapla(metin, s, d, katalog, log)
            if cvp:
                return yanit(cvp[0], hizli=cvp[1], kartlar=cvp[2])

        # ---------------- seçim
        secim = self._secimi_bul(d, s, katalog)
        if secim and secim not in [o["model"] for o in d["oneriler"]] and not (niyet == "secim" and guven > 0.5 and not degisti):
            log.append(f"model adı geçti ({self.kb[secim]['ad']}) ama seçim olarak alınmadı")
            secim = None
        if secim and (d["asama"] in ("oneri", "ebat", "adet") or s["modeller"]):
            if d["secili"] != secim:
                d["secili"] = secim
                log.append(f"seçim → {self.kb[secim]['ad']}")
                if not s.get("ebat") and self.kb[secim]["kategori"] != self.kb.get(d.get("son_model") or "", {}).get("kategori"):
                    pass
            if self.kb[secim]["kategori"] != d["kategori"]:
                d["kategori"] = self.kb[secim]["kategori"]
        if d["secili"]:
            return self._secimi_tamamla(d, katalog, analiz, log, hesapla)

        # ---------------- daha ucuz / başka seçenekler
        if niyet in ("ucuz", "baska") and d["kategori"] and d["oneriler"]:
            if niyet == "ucuz":
                ref = min(o["fiyat"] for o in d["oneriler"][:3])
                d["butce"] = d["butce"] or ref
                d["ihtiyac"] = [e for e in d["ihtiyac"] if e != "premium"]
                if "ekonomik" not in d["ihtiyac"]:
                    d["ihtiyac"].append("ekonomik")
                log.append("fiyat hassasiyeti → ekonomik etiketi")
            return self._oner(d, katalog, analiz, log, haric=d["gosterilen"] if niyet == "baska" else [])

        # ---------------- keşif: kategori / ihtiyaç sorusu
        if not d["kategori"]:
            if d["ihtiyac"]:
                return yanit("Anladım, " + ", ".join(ETIKET_AD[e] for e in d["ihtiyac"][:3]) +
                             " bir ürün arıyorsunuz. Hangi ürün için bakalım?",
                             hizli=["Yatak", "Baza", "Başlık", "Yastık", "Yorgan", "Nevresim takımı", "Alez"])
            return yanit("Size yardımcı olabilmem için biraz daha bilgi verir misiniz? Hangi ürünü arıyorsunuz ya da nasıl bir "
                         "sorununuz var (boyun ağrısı, terleme, üşüme, alerji, yatağa sıvı dökülmesi gibi)?",
                         hizli=["Yatak", "Baza", "Başlık", "Yastık", "Yorgan", "Nevresim takımı", "Alez"])
        if not [e for e in d["ihtiyac"] if e not in ("otel_tipi", "dayanikli")] and not d["butce"] \
                and d["kategori"] not in d["sorulan"]:
            d["sorulan"].append(d["kategori"])
            d["asama"] = "kesif"
            soru, hizli = KATEGORI_SORUSU[d["kategori"]]
            log.append(f"eksik bilgi: ihtiyaç → soru soruldu ({KATEGORI_AD[d['kategori']]})")
            on = ""
            if d["baglam"]:
                on = f"{_bas(', '.join(d['baglam']))} için not aldım. "
            vitrin = self._vitrin(d, katalog, analiz, log, on, soru, hizli)
            return vitrin or yanit(on + soru, hizli=hizli + ["Fark etmez, öner"])
        return self._oner(d, katalog, analiz, log)

    # ------------------------------------------------------------------ özel üretim (yapay zekâ fiyat analizi)
    @staticmethod
    def _kalemler(d: dict) -> list:
        """Hesap motoruna giden kalemler: katalog ürünü (urun_id, adet) ya da özel üretim {"yz": tanım, ...}."""
        return [{"yz": k["yz"], "adet": k["adet"], "kaynak": k.get("kaynak", "ai")} if k.get("yz") else (k["urun_id"], k["adet"])
                for k in d["sepet"]]

    def _yz_isle(self, d, metin, analiz, log, hesapla):
        """Ölçüsü/özelliği verilmiş özel üretim talebini yapay zekâ fiyat motoruyla analiz eder; müşteri bir senaryo
        seçince kalemi sepete ekler. Akış: talep -> analiz kartı -> senaryo seçimi -> sepet -> (mevcut) iki adımlı onay."""
        n = normalize(metin)
        yeni = yz_ayristir(metin) if metin else {}
        aktif = d.get("yz")
        if aktif and d["asama"] == "yz":
            if re.search(r"vazgec|iptal|gerek yok|istemiyorum|katalog", n) and not yeni.get("tip"):
                d.pop("yz", None)
                d["asama"] = "kesif"
                log.append("özel üretim analizi kapatıldı")
                return {"cevap": "Tamam, özel üretim teklifini eklemedim. Katalogdaki ürünlere bakalım mı?", "analiz": analiz,
                        "hizli": ["Yatak", "Baza", "Başlık", "Yastık", "Yorgan"]}
            degisiklik = {k for k in yeni if k not in ("tip", "adet")}
            secim = None if (degisiklik or "?" in metin or re.search(r"\b(mi|mu|mı|mü)\b", n)) else self._yz_secim(n, aktif)
            if secim:
                return self._yz_sepete(d, secim, analiz, log, hesapla)
            if yeni and (not yeni.get("tip") or yeni["tip"] == aktif["spec"]["tip"]):
                spec = dict(aktif["spec"], **{k: v for k, v in yeni.items() if k != "aksesuar"})
                if yeni.get("aksesuar"):
                    spec["aksesuar"] = sorted(set(spec.get("aksesuar") or []) | set(yeni["aksesuar"]))
                log.append("özel üretim tanımı güncellendi: " + ", ".join(f"{k}={v}" for k, v in yeni.items()))
                return self._yz_analiz(d, spec, analiz, log, "Güncellenmiş fiyat analizi")
        if not yeni.get("tip") or not yz_ozel_mi(metin, yeni):
            return None
        tip = yeni["tip"]
        if not yeni.get("en_cm") or (tip != "baslik" and not yeni.get("boy_cm")):
            t = YZ_TIPLER[tip]
            d["yz"] = {"spec": dict(yeni), "sonuc": None}
            d["asama"] = "yz"
            log.append(f"özel üretim talebi ({t['ad']}) · ölçü eksik → soruldu")
            ornek = f"{t['std'][0]}x{t['std'][1]}" + (f"x{t['std'][2]}" if t["std"][2] else "")
            return {"cevap": f"Özel üretim {t['ad'].lower()} için fiyatı yapay zekâ modeliyle çıkarabilirim. Ölçüleri yazar mısınız? "
                             f"(örn. {ornek} cm; kumaş, dolgu, işçilik ve adet de ekleyebilirsiniz)", "analiz": analiz,
                    "hizli": [f"{ornek} cm", "Vazgeç"]}
        base = (d.get("yz") or {}).get("spec") or {}
        spec = dict(base if base.get("tip") == tip else {}, **yeni)
        return self._yz_analiz(d, spec, analiz, log, "Özel üretim fiyat analizi")

    @staticmethod
    def _yz_secim(n: str, aktif: dict):
        senaryolar = (aktif.get("sonuc") or {}).get("senaryolar") or []
        if not senaryolar:
            return None
        kaynak = "formul" if re.search(r"formul", n) else "ai"
        ad = None
        if re.search(r"ekonomik|ucuz", n):
            ad = "Ekonomik"
        elif re.search(r"premium|en iyi|kaliteli", n):
            ad = "Premium"
        elif re.search(r"acil", n) and re.search(r"ekle|teklif|sec|olsun|al\b", n):
            ad = "Acil teslim"
        elif re.search(r"normal teslim", n) and re.search(r"ekle|teklif|sec|olsun", n):
            ad = "Normal teslim"
        elif re.search(r"standart|benim sec|sizin sec|oldugu gibi|bu haliyle", n) or kaynak == "formul" or \
                re.search(r"teklife ekle|sepete ekle|\bekle\b|bunu al|onayla|tamam|uygun", n):
            ad = "Standart"
        if not ad or not (kaynak == "formul" or re.search(r"ekle|teklif|sec|\bal\b|alalim|olsun|istiyorum|onay|tamam|uygun", n)):
            return None
        sec = next((x for x in senaryolar if x["ad"].startswith(ad)), None)
        return {"senaryo": sec, "kaynak": kaynak} if sec else None

    def _yz_analiz(self, d, spec, analiz, log, baslik):
        spec = yz_tamamla(spec)
        motor = self.yz_motor
        if not (motor and motor.hazir):
            f = formul_fiyati(spec)
            d["yz"] = {"spec": spec, "sonuc": {"senaryolar": [{"ad": "Standart (sizin seçiminiz)", "spec": spec,
                                                                "satis_fiyati": f["satis_fiyati"]}]}}
            d["asama"] = "yz"
            log.append("yapay zekâ fiyat modeli hazır değil → yalnızca formül fiyatı")
            return {"cevap": f"{yz_ozet(spec)}\nFormül fiyatı: {tl(f['satis_fiyati'])} / adet. Yapay zekâ fiyat modeli şu an "
                             f"hazırlanıyor; birkaç saniye sonra tekrar sorarsanız karşılaştırmalı analizi de gösteririm.",
                    "analiz": analiz, "hizli": ["Formül fiyatıyla teklife ekle", "Vazgeç"]}
        r = motor.analiz(spec)
        d["yz"] = {"spec": r["spec"], "sonuc": {"senaryolar": r["senaryolar"]}}
        d["asama"] = "yz"
        ai, f, g = r["ai"], r["formul"], r["guven"]
        log.append(f"yz_fiyat.analiz() → formül {tl(f['satis_fiyati'])} · {ai['model']} {tl(ai['satis_fiyati'])} · güven %{g['puan']}")
        log.append(f"benzer geçmiş işler (kNN): {len(r.get('benzer_isler', []))} · SHAP açıklaması · {len(r['senaryolar'])} senaryo")
        seviye = {"yuksek": "yüksek", "orta": "orta", "dusuk": "düşük"}[g["seviye"]]
        b = ai["bilesenler"]
        satir = [f"{baslik} – {r['ozet']}" + (f", {r['adet']} adet" if r["adet"] > 1 else ""),
                 f"• Formül (mevcut sistem): {tl(f['satis_fiyati'])} / adet",
                 f"• Yapay zekâ tahmini ({ai['model']}): {tl(ai['satis_fiyati'])} / adet "
                 f"({'+' if r['fark']['yuzde'] >= 0 else ''}{str(r['fark']['yuzde']).replace('.', ',')}%) · güven: {seviye} %{g['puan']}",
                 f"• Tahmini maliyet: malzeme {tl(b['malzeme'])}, işçilik {tl(b['iscilik'])}, aksesuar {tl(b['aksesuar'])}, "
                 f"genel gider {tl(b['genel_gider'])} · üretim ~{round(ai['uretim_suresi_gun'])} gün"]
        if r.get("aciklama", {}).get("cumle"):
            satir.append("• " + r["aciklama"]["cumle"])
        if r.get("benzer_isler"):
            bi = r["benzer_isler"][0]
            satir.append(f"• En benzer geçmiş iş: {bi['is_no']} – {tl(bi['satis_fiyati'])} (benzerlik %{bi['benzerlik']})")
        for u in g["uyarilar"]:
            satir.append("⚠ " + u)
        satir.append("\nHangi seçenekle teklife ekleyeyim? Kumaş, dolgu, işçilik ya da adedi değiştirmek için yazmanız yeterli.")
        kart = {"tur": "yz_analiz", **{k: v for k, v in r.items() if k != "model_ozet"}, "model_ozet": r["model_ozet"]}
        senaryo_hizli = [f"{x['ad'].split(' (')[0]} ile teklife ekle" for x in r["senaryolar"]]
        return {"cevap": "\n".join(satir), "analiz": analiz, "kartlar": [kart],
                "hizli": senaryo_hizli + ["Formül fiyatıyla teklife ekle", "Vazgeç"]}

    def _yz_sepete(self, d, secim, analiz, log, hesapla):
        sen = secim["senaryo"]
        spec = sen["spec"]
        kaynak = secim["kaynak"]
        t = YZ_TIPLER[spec["tip"]]
        ad = f"ÖZEL ÜRETİM {t['ad'].upper()} {spec['en_cm']:g}x{spec['boy_cm']:g}" + \
             (f"x{spec['yukseklik_cm']:g}" if spec["yukseklik_cm"] else "") + " cm"
        d["sepet"].append({"urun_id": None, "model": None, "kategori": "OZEL URETIM", "ad": ad, "ebat": "",
                           "adet": spec["adet"], "yz": spec, "kaynak": kaynak})
        d.pop("yz", None)
        log.append(f"sepete_ekle(özel üretim · {sen['ad']} · fiyat kaynağı: {'formül' if kaynak == 'formul' else 'yapay zekâ'})")
        return self._sepet_mesaji(d, hesapla, analiz, log,
                                  f"{sen['ad'].split(' (')[0]} seçenek {'formül' if kaynak == 'formul' else 'yapay zekâ'} "
                                  f"fiyatıyla teklife eklendi ✓")

    # ------------------------------------------------------------------
    def _vitrin(self, d, katalog, analiz, log, on, soru, hizli):
        """Sadece kategori yazıldığında ('yatak', 'yorgan') boş soru yerine hemen 3 seçenek gösterir:
        fiyat aralığının alt, orta ve üst bölümünden birer model (ekonomik / fiyat-performans / premium);
        ardından ihtiyacı sorarak öneriyi daraltmayı teklif eder."""
        sirali = self._puanla(d, katalog)
        if not sirali:
            return None
        fiyat_sirali = sorted(sirali, key=lambda o: o["fiyat"])
        n = len(fiyat_sirali)
        secim, etiketler = [], (["Ekonomik seçenek", "Fiyat/performans", "Premium seçenek"] if n >= 3 else
                                ["Ekonomik seçenek", "Premium seçenek"] if n == 2 else ["Önerilen model"])
        for oran in ((0.15, 0.5, 0.85) if n >= 3 else (0, 1) if n == 2 else (0,)):
            i = min(n - 1, int(round(oran * (n - 1))))
            # aynı dilimde metin/ceza puanı en iyi olanı al, tekrar etme
            dilim = [o for o in fiyat_sirali[max(0, i - 1):i + 2] if o["model"] not in [x["model"] for x in secim]]
            if dilim:
                secim.append(max(dilim, key=lambda o: o["puan"]))
        sec = [dict(o, uyum=0, nedenler=[etiketler[k]]) for k, o in enumerate(secim)]
        d["oneriler"] = sec
        d["gosterilen"] = [o["model"] for o in sec]
        d["asama"] = "oneri"
        kartlar = [self._kart(o, katalog, d) for o in sec]
        kat_ad = KATEGORI_AD[d["kategori"]]
        log.append(f"kategori tek başına geldi → vitrin: {', '.join(k['ad'] for k in kartlar)}; ardından ihtiyaç sorusu")
        metin = ((f"{on}{_bas(kat_ad)} için farklı fiyat seviyelerinden {len(kartlar)} seçenek:\n\n" if len(kartlar) > 1 else
                  f"{on}{_bas(kat_ad)} için önerim:\n\n")
                 + "\n".join(f"• {k['nedenler'][0]}: {k['ad']} – {k['fiyat_metni']}" for k in kartlar)
                 + f"\n\nBirini seçebilir ya da ihtiyacınızı yazabilirsiniz, ona göre daraltayım. {soru}")
        return {"cevap": metin, "analiz": analiz, "kartlar": kartlar,
                "hizli": [f"{i + 1}. {k['ad']}" for i, k in enumerate(kartlar)] + hizli[:4]}

    # ------------------------------------------------------------------
    def _oner(self, d, katalog, analiz, log, haric=()):
        sirali = self._puanla(d, katalog)
        log.append(f"urun_oner({KATEGORI_AD[d['kategori']]}, ihtiyaç={len(d['ihtiyac'])}, bütçe={'var' if d['butce'] else 'yok'}) "
                   f"→ {len(sirali)} model puanlandı")
        sec = [o for o in sirali if o["model"] not in haric][:3] or sirali[:3]
        d["oneriler"] = sec
        d["gosterilen"] = list(dict.fromkeys(list(haric) + [o["model"] for o in sec]))
        d["asama"] = "oneri"
        if not sec:
            return {"cevap": "Bu kategoride şu an stokta ürün bulamadım. Başka bir ürüne bakalım mı?", "analiz": analiz,
                    "hizli": ["Yastık", "Yorgan", "Nevresim takımı"]}
        kartlar = [self._kart(o, katalog, d) for o in sec]
        ilk = kartlar[0]
        acik = []
        if d["ihtiyac"]:
            acik.append("ihtiyaçlarınıza (" + ", ".join(ETIKET_AD[e] for e in d["ihtiyac"][-4:]) + ")")
        if d["butce"]:
            acik.append(f"adet başı {tl(d['butce'])} bütçenize")
        sayi = f"{len(kartlar)} " if len(kartlar) > 1 else ""
        giris = (f"{_bas(' ve '.join(acik))} göre en uygun {sayi}{KATEGORI_AD[d['kategori']]} seçeneği:" if acik else
                 f"Sizin için en çok tercih edilebilecek {sayi}{KATEGORI_AD[d['kategori']]} seçeneği:")
        neden = ", ".join(ilk["nedenler"][:3]) or _kucuk(ilk["ozellikler"].split(",")[0])
        yapi = f"Dış kumaşı {_kucuk(ilk['kumas'])}" + (f", dolgusu/iç yapısı {_kucuk(ilk['dolgu'])}" if ilk["dolgu"] != "—" else "")
        metin = (f"{giris}\n\nEn yüksek uyum: {ilk['ad']} (%{ilk['uyum']}) – {neden}. {yapi}.\n\nBirini seçebilir, "
                 f"ürünler hakkında soru sorabilir ya da \"daha ucuz var mı\" diyebilirsiniz.")
        if "alerji_dostu" in d["ihtiyac"] and any("alerji_riski" in self.kb[o["model"]]["etiketler"] for o in sirali):
            metin += "\nNot: Alerji belirttiğiniz için kaz tüyü dolgulu modelleri geri sıraya aldım."
        log.append("ilk 3: " + ", ".join(f"{k['ad']} %{k['uyum']}" for k in kartlar))
        return {"cevap": metin, "analiz": analiz, "kartlar": kartlar,
                "hizli": [f"{i + 1}. {k['ad']}" for i, k in enumerate(kartlar)] + ["Daha ucuz var mı?", "Başka seçenek"]}

    def _secimi_bul(self, d, s, katalog):
        adaylar = [o["model"] for o in d["oneriler"]]
        ms = [m for m in s["modeller"] if m in katalog]
        if ms and s.get("sira") is None:
            if s["kategoriler"]:
                ms = [m for m in ms if self.kb[m]["kategori"] in s["kategoriler"]] or ms
            oncelik = ([m for m in ms if m in adaylar] or [m for m in ms if self.kb[m]["kategori"] == d["kategori"]] or ms)
            # en çok kelimesi eşleşen model (ör. "vanilla dream loop")
            n = s.get("_n", "")
            return max(oncelik, key=lambda m: sum(1 for w in normalize(m).split() if re.search(rf"\b{re.escape(w)}", n)))
        if adaylar and s.get("en_ucuz"):
            return min(d["oneriler"], key=lambda o: o["fiyat"])["model"]
        if adaylar and s.get("sira") is not None:
            i = s["sira"]
            if -len(adaylar) <= i < len(adaylar):
                return adaylar[i]
        return None

    def _secimi_tamamla(self, d, katalog, analiz, log, hesapla):
        m = d["secili"]
        bilgi = self.kb[m]
        vars_ = katalog.get(m, [])
        if not vars_:
            d["secili"] = None
            return {"cevap": f"{bilgi['ad']} şu an stokta yok. Başka bir seçeneğe bakalım mı?", "analiz": analiz,
                    "hizli": ["Başka seçenek"]}
        v = self._varyant_sec(vars_, d["ebat"])
        if v is None:
            d["asama"] = "ebat"
            log.append("eksik bilgi: ebat → soru soruldu")
            secenek = [f"{self._ebat_ad(u.ebat)} – {tl(u.gecerli_fiyat)}" for u in sorted(vars_, key=lambda u: u.gecerli_fiyat)]
            return {"cevap": f"{bilgi['ad']} güzel bir seçim. Hangi ebatta olsun?\n" + "\n".join("• " + x for x in secenek),
                    "analiz": analiz, "hizli": [self._ebat_ad(u.ebat) for u in sorted(vars_, key=lambda u: u.gecerli_fiyat)]}
        if not d["adet"]:
            d["asama"] = "adet"
            log.append("eksik bilgi: adet → soru soruldu")
            oneriler = ["1", "2", "4", "10"]
            if d["son_adet"] and str(d["son_adet"]) not in oneriler:
                oneriler.insert(0, str(d["son_adet"]))
            return {"cevap": f"{bilgi['ad']} ({self._ebat_ad(v.ebat)}) – birim fiyat {tl(v.gecerli_fiyat)}. Kaç adet istiyorsunuz?",
                    "analiz": analiz, "hizli": oneriler}
        adet = d["adet"]
        if adet > v.stok_adedi:
            d["asama"] = "adet"
            log.append(f"stok kontrolü: istenen {adet}, stokta {v.stok_adedi}")
            d["adet"] = None
            return {"cevap": f"{bilgi['ad']} ({self._ebat_ad(v.ebat)}) için stokta {v.stok_adedi} adet var. Kaç adet ekleyeyim?",
                    "analiz": analiz, "hizli": [str(v.stok_adedi), str(max(1, v.stok_adedi // 2))]}
        mevcut = next((k for k in d["sepet"] if k["urun_id"] == v.id), None)
        if mevcut:
            mevcut["adet"] = adet
        else:
            d["sepet"].append({"urun_id": v.id, "model": m, "ad": f"{bilgi['ad']} ({self._ebat_ad(v.ebat)})", "ebat": v.ebat,
                               "kategori": bilgi["kategori"], "adet": adet})
        log.append(f"sepete_ekle({v.urun_adi}, {adet}) → hesap motoru")
        kat = bilgi["kategori"]
        d["son_adet"] = adet
        d["secili"], d["adet"], d["oneriler"], d["gosterilen"] = None, None, [], []
        d["asama"] = "sepet"
        ozet = self._sepet_ozet(d, hesapla)
        # sıradaki kategori (müşteri baştan birden fazla ürün istediyse) ya da tamamlayıcı ürün
        if d["kuyruk"]:
            sonraki = d["kuyruk"].pop(0)
            d["kategori"] = sonraki
            d["ihtiyac"] = [e for e in d["ihtiyac"] if e not in KATEGORIYE_OZEL]
            d["metin"] = ""
            log.append(f"sıradaki talep: {KATEGORI_AD[sonraki]}")
            soru, hizli = KATEGORI_SORUSU[sonraki]
            d["sorulan"].append(sonraki)
            return {"cevap": f"{adet} adet {bilgi['ad']} sepete eklendi ✓ (sepet ara toplamı {tl(ozet['genel_toplam'])}).\n\n"
                             f"Şimdi istediğiniz {KATEGORI_AD[sonraki]} için: {soru}",
                    "analiz": analiz, "sepet": ozet, "sahne": self._sahne(d), "hizli": hizli + ["Fark etmez, öner"]}
        oneri = [k for k in TAMAMLAYICI.get(kat, []) if k not in {x["kategori"] for x in d["sepet"]}]
        d["kategori"] = None
        hizli = ["Siparişi tamamla"] + [f"{_bas(KATEGORI_AD[k])} da bakalım" for k in oneri[:2]] + ["Sepeti göster"]
        ek = f" {_bas(KATEGORI_AD[oneri[0]])} ile tamamlamak isterseniz önerebilirim." if oneri else ""
        return {"cevap": f"{adet} adet {bilgi['ad']} ({self._ebat_ad(v.ebat)}) sepete eklendi ✓\nSepet genel toplamı: "
                         f"{tl(ozet['genel_toplam'])}.{ek}\nBaşka bir ürün ister misiniz, yoksa siparişi tamamlayalım mı?",
                "analiz": analiz, "sepet": ozet, "sahne": self._sahne(d), "hizli": hizli}

    def _sepet_mesaji(self, d, hesapla, analiz, log, baslik):
        ozet = self._sepet_ozet(d, hesapla)
        log.append("hesapla(sepet) → hesap motoru")
        satirlar = "\n".join(f"• {k['adet']} × {k['urun_adi']} – {tl(k['tutar'])}" for k in ozet["kalemler"])
        d["asama"] = "sepet"
        return {"cevap": f"{baslik}\n{satirlar}\nGenel toplam: {tl(ozet['genel_toplam'])}", "analiz": analiz, "sepet": ozet,
                "hizli": ["Siparişi tamamla", "Son ekleneni çıkar", "Yeni ürün ekle"]}

    def _onay_iste(self, d, hesapla, analiz, log):
        d["secili"], d["adet"] = None, None
        ozet = self._sepet_ozet(d, hesapla)
        log.append("hesapla(sepet) → teklif özeti · onay bekleniyor")
        if ozet["stok_hatalari"]:
            d["asama"] = "sepet"
            return {"cevap": "Stok yetersiz: " + "; ".join(ozet["stok_hatalari"]) + ". Adetleri düzenleyelim.",
                    "analiz": analiz, "sepet": ozet, "hizli": ["Son ekleneni çıkar"]}
        d["asama"] = "onay"
        sahne = self._sahne(d)
        satirlar = "\n".join(f"• {k['adet']} × {k['urun_adi']} ({tl(k['birim_fiyat'])}) = {tl(k['tutar'])}" for k in ozet["kalemler"])
        return {"cevap": f"Sipariş özetiniz:\n{satirlar}\n\nÜrün toplamı: {tl(ozet['malzeme_toplami'])}\n"
                         f"Operasyon gideri: {tl(ozet['operasyon_gideri'])}\nKâr payı: {tl(ozet['kar_marji'])}\n"
                         f"GENEL TOPLAM: {tl(ozet['genel_toplam'])}\n\nOnaylıyor musunuz? \"Evet, onaylıyorum\" demeniz "
                         f"yeterli; siparişiniz oluşturulur ve ürünler stoktan ayrılır.",
                "analiz": analiz, "sepet": ozet, "onay_bekliyor": True, "sahne": sahne,
                "hizli": ["Evet, onaylıyorum", "Hayır, düzenleyelim"]}

    def _soru_cevapla(self, metin, s, d, katalog, log):
        n = normalize(metin)
        hedefler = [m for m in s["modeller"] if m in self.kb]
        if s["kategoriler"]:
            hedefler = [m for m in hedefler if self.kb[m]["kategori"] in s["kategoriler"]] or hedefler
        if not hedefler and d["secili"]:
            hedefler = [d["secili"]]
        if not hedefler and d["oneriler"]:
            i = s.get("sira")
            hedefler = [d["oneriler"][i]["model"]] if i is not None and -len(d["oneriler"]) <= i < len(d["oneriler"]) else \
                [o["model"] for o in d["oneriler"]]
        # genel malzeme terimleri
        terim = {"tencel": "Tencel (lyocell), okaliptüs ağacı selülozundan üretilen bir liftir: çok yumuşaktır, nemi iyi çeker ve serin tutar; çevre dostudur.",
                 "kapok": "Kapok, kapok ağacının meyvesinden elde edilen doğal bir liftir: çok hafiftir, nem iter ve alerjiye dosttur.",
                 "visco": "Visco (hafızalı köpük) vücut ısısıyla yumuşayıp başın ve boynun şeklini alır; yavaş geri döner, ortopedik destek sağlar.",
                 "muslin": "Müslin çok katlı, gevşek dokunmuş pamuk kumaştır: havadar ve hafiftir, yıkandıkça yumuşar.",
                 "ranforce": "Ranforce sık dokunmuş %100 pamuk kumaştır: mat görünümlüdür, dayanıklıdır ve sık yıkamaya uygundur.",
                 "saten": "Pamuk saten, özel dokuma tekniğiyle parlak ve kaygan bir yüzey kazanır: lüks görünür, pürüzsüz ve serin bir his verir.",
                 "tpu": "TPU membran, alezin altındaki ince su geçirmez katmandır: sıvıyı geçirmez ama nefes alır ve hışırtı yapmaz.",
                 "penye": "Penye örme bir kumaştır: esner, yumuşaktır ve ütü istemez.",
                 "waffle": "Waffle (petek) dokulu pamuk; hafif, havadar ve emicidir, yaz için idealdir.",
                 "bonel": "Bonel yay, birbirine bağlı yaylardan oluşan klasik yay ünitesidir: sağlam, sert-orta sert ve ekonomiktir.",
                 "paket yay": "Paket (cep) yayda her yay ayrı bir kumaş cebin içindedir; bağımsız çalışır, vücuda uyum sağlar ve eşin hareketini daha az hissettirir.",
                 "havuzlu": "Havuzlu baza, amortisörlü kapağı kaldırıldığında altında eşya saklama alanı (havuz) olan bazadır.",
                 "lateks": "Lateks esnek, nefes alan ve hızlı geri dönen bir konfor katmanıdır; vücudu destekler.",
                 "hr sunger": "HR (yüksek esneklikli) sünger, standart süngere göre daha dayanıklı ve esnek konfor katmanıdır.",
                 "baza": "Baza, yatağı taşıyan alt gövdedir; havuzlu modellerde altında depolama alanı bulunur.",
                 "poly cotton": "Poly-cotton polyester-pamuk karışımıdır: az buruşur, çabuk kurur ve ekonomiktir."}
        genel = [v for k, v in terim.items() if k in n]
        if genel and (not hedefler or not s["modeller"] or re.search(r"\b(nedir|ne demek|ne demektir)\b", n)):
            log.append("bilgi_bankasi.terim → yanıt")
            return " ".join(genel), ["Bu özellikte ürün öner"], []
        if not hedefler:
            return None
        log.append("bilgi_bankasi.ara(" + ", ".join(self.kb[m]["ad"] for m in hedefler[:3]) + ")")
        soru_et = None
        for desen, et in [(r"sivi|su gecir|islan", "sivi_gecirmez"), (r"alerji", "alerji"), (r"terlet|serin|sicak bas", "serin"),
                          (r"sicak tut|isit|usut", "sicak"), (r"yikan|makine|bakim|utu", "kolay_bakim"), (r"hisirti|ses", "sessiz"),
                          (r"boyun|ortoped|destek", "boyun_destegi"), (r"agir|hafif", "hafif"), (r"dayanik", "dayanikli")]:
            if re.search(desen, n):
                soru_et = et
                break
        cevaplar = []
        for m in hedefler[:3]:
            b = self.kb[m]
            et = set(b["etiketler"])
            if soru_et == "alerji":
                if "alerji_riski" in et:
                    c = f"{b['ad']}: {_kucuk(b['dolgu'])} dolgulu olduğu için alerji riski taşır; alerjiniz varsa önermem."
                elif "alerji_dostu" in et or "antibakteriyel" in et:
                    c = f"{b['ad']}: alerjiye dost/antibakteriyel yapıdadır ({_kucuk(b['dolgu'])})."
                else:
                    c = f"{b['ad']}: bilinen bir alerji riski yok; dolgusu {_kucuk(b['dolgu'])}."
            elif soru_et:
                var = soru_et in et or (soru_et == "serin" and "terletmez" in et) or (soru_et == "kolay_bakim" and "utu_istemez" in et)
                c = f"{b['ad']}: {'evet, ' + ETIKET_AD.get(soru_et, soru_et) if var else 'hayır, bu özellik öne çıkmıyor'}. {b['ozellikler']}."
            else:
                c = (f"{b['ad']} – kumaş: {b['kumas']}; dolgu/iç yapı: {b['dolgu']}; ek: {b['alt_katman']}. "
                     f"Öne çıkan: {b['ozellikler']}." + (f" Form: {b['sekil']}." if b.get("sekil") else ""))
            cevaplar.append(c)
        kartlar = [self._kart({"model": m, "uyum": next((o["uyum"] for o in d["oneriler"] if o["model"] == m), 0),
                               "nedenler": []}, katalog, d) for m in hedefler[:3] if m in katalog] if s["modeller"] else []
        not_ = "\n(Bilgiler ürün adı ve malzemenin genel özelliklerine dayanır; kesin içerik üretici etiketinde doğrulanmalıdır.)"
        hizli = [f"{self.kb[m]['ad']} olsun" for m in hedefler[:2]] + ["Daha ucuz var mı?"]
        return "\n".join(cevaplar) + not_, hizli, kartlar
