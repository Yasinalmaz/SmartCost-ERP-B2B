"""Yapay zekâ destekli satış teklifi metni üretimi ve doğrulaması.

Akış:
  1. Olgu tablosu  : maliyet motorunun çıktısından (hesap) teklifte geçebilecek tüm sayılar ve adlar çıkarılır.
  2. Erişim (RAG)  : bilgi bankasından (veri/bilgi_bankasi.json) yalnızca doğrulanmış ve bu teklife uyan kayıtlar seçilir.
  3. Üretim        : metin, yapılandırılmış bölümler halinde kurulur. Giriş ve kapanış paragrafı isteğe bağlı olarak
                     bir büyük dil modeline (LLM) yazdırılabilir; LLM'e hiçbir sayı yazdırılmaz, yalnızca {YER_TUTUCU}
                     kullanmasına izin verilir ve sayıları sistem yerleştirir. LLM yoksa ya da çıktısı kuralları
                     ihlal ederse şablon metni kullanılır.
  4. Doğrulama     : üretilen metin; alan eksiksizliği, sayısal tutarlılık, kaynak doğruluğu ve açıklanabilirlik
                     açısından otomatik denetlenir. Denetimden geçmeyen teklif müşteriye gönderilmez.
"""
import json
import math
import os
import re
import urllib.request
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
BILGI_BANKASI_YOLU = KLASOR / "veri" / "bilgi_bankasi.json"
LLM_MODELI = os.environ.get("SMARTCOST_LLM_MODELI", "claude-haiku-5-5")


# ------------------------------------------------------------------ biçimlendirme
def tl(x: float) -> str:
    return f"{x:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".") + " ₺"


def tarih_yaz(t: datetime) -> str:
    return t.strftime("%d.%m.%Y")


TUTAR_RE = re.compile(r"(\d{1,3}(?:\.\d{3})*,\d{2}) ₺")
YUZDE_RE = re.compile(r"%(\d+(?:,\d+)?)")
KAYNAK_RE = re.compile(r"\[(K-[A-Z]{3}-\d{2})\]")
TARIH_RE = re.compile(r"\b(\d{2}\.\d{2}\.\d{4})\b")
POLITIKA_SOZCUKLERI = ("garanti", "iade", "değişim", "sevk", "teslim", "vade", "peşin", "geçerli", "kdv", "ödeme", "taksit", "indirim")


def tutar_oku(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


# ------------------------------------------------------------------ bilgi bankası ve erişim
class BilgiBankasi:
    def __init__(self, yol: Path = BILGI_BANKASI_YOLU):
        veri = json.loads(Path(yol).read_text(encoding="utf-8"))
        self.surum = veri.get("surum")
        self.tum = {k["id"]: k for k in veri["kayitlar"]}
        self.kayitlar = [k for k in veri["kayitlar"] if k.get("dogrulandi")]   # doğrulanmamış kayıt hiç kullanılmaz
        self._idf = self._idf_hesapla()

    @staticmethod
    def _sozcukler(s: str) -> list[str]:
        return re.findall(r"[a-zçğıöşü]{3,}", s.lower().replace("İ", "i").replace("I", "ı"))

    def _idf_hesapla(self):
        df = Counter(w for k in self.kayitlar for w in set(self._sozcukler(k["metin"])))
        n = len(self.kayitlar)
        return {w: math.log((n + 1) / (c + 0.5)) for w, c in df.items()}

    def _benzerlik(self, sorgu: str, metin: str) -> float:
        s, m = Counter(self._sozcukler(sorgu)), Counter(self._sozcukler(metin))
        ortak = set(s) & set(m)
        pay = sum(s[w] * m[w] * self._idf.get(w, 0) ** 2 for w in ortak)
        nor = math.sqrt(sum((c * self._idf.get(w, 0)) ** 2 for w, c in s.items())) * \
            math.sqrt(sum((c * self._idf.get(w, 0)) ** 2 for w, c in m.items()))
        return pay / nor if nor else 0.0

    def eris(self, hesap: dict, en_fazla_bakim: int = 2) -> list[dict]:
        """Teklife uygun doğrulanmış kayıtları koşul filtresi + sözcüksel benzerlikle seçer."""
        kalemler = hesap["kalemler"]
        kategoriler = {k.get("kategori", "") for k in kalemler if not k.get("ozel")}
        ozel_tipler = {k["ozel_detay"]["spec"]["tip"] for k in kalemler if k.get("ozel")}
        kategoriler |= {_TIP_KATEGORI.get(t, "") for t in ozel_tipler}
        toplam_adet = sum(k["adet"] for k in kalemler)
        sorgu = " ".join(k["urun_adi"] for k in kalemler).lower()
        secilen = []
        for k in self.kayitlar:
            kosul = k["kosul"]
            uygun = (kosul == "her_zaman"
                     or (kosul == "katalog_kalemi" and any(not x.get("ozel") for x in kalemler))
                     or (kosul == "ozel_kalem" and any(x.get("ozel") for x in kalemler))
                     or (kosul == "toplu" and toplam_adet >= k.get("parametre", {}).get("esik_adet", 10 ** 9))
                     or (kosul == "kategori" and kategoriler & set(k["kategoriler"])))
            if uygun:
                secilen.append({**k, "benzerlik": round(self._benzerlik(sorgu + " " + " ".join(kategoriler).lower(), k["metin"]), 3)})
        # aynı türden birden çok garanti/bakım kaydı çıkarsa en ilgilileri tutulur
        bakim = sorted([k for k in secilen if k["tur"] == "bakim"], key=lambda k: -k["benzerlik"])[:en_fazla_bakim]
        secilen = [k for k in secilen if k["tur"] != "bakim"] + bakim
        sira = ["gecerlilik", "vergi", "fiyat_yapisi", "odeme", "teslim", "ozel_uretim", "iade", "toplu", "garanti", "bakim", "sistem"]
        return sorted(secilen, key=lambda k: (sira.index(k["tur"]) if k["tur"] in sira else 99, k["id"]))


_TIP_KATEGORI = {"yatak": "YATAK", "yatak_pedi": "YATAK PEDI", "bebek_yatagi": "BEBEK YATAGI", "baza": "BAZA", "baslik": "BASLIK",
                 "yorgan": "YORGAN", "nevresim": "NEVRESIM", "carsaf": "CARSAF", "alez": "ALEZ", "pike": "PIKE",
                 "battaniye": "BATTANIYE", "minder": "MINDER", "yastik": "YASTIK"}


# ------------------------------------------------------------------ olgu tablosu
def olgu_tablosu(hesap: dict, musteri: str, teklif_no: str, tarih: datetime, gecerlilik_gun: int) -> dict:
    return {
        "TEKLIF_NO": teklif_no, "MUSTERI": musteri, "TARIH": tarih_yaz(tarih),
        "GECERLILIK_TARIHI": tarih_yaz(tarih + timedelta(days=gecerlilik_gun)),
        "KALEM_SAYISI": str(len(hesap["kalemler"])), "URUN_ADEDI": str(sum(k["adet"] for k in hesap["kalemler"])),
        "MALZEME": tl(hesap["malzeme_toplami"]), "OPERASYON": tl(hesap["operasyon_gideri"]),
        "KAR": tl(hesap["kar_marji"]), "GENEL_TOPLAM": tl(hesap["genel_toplam"]),
        "OPERASYON_ORANI": f"%{round(hesap['operasyon_orani'] * 100):d}", "KAR_ORANI": f"%{round(hesap['kar_orani'] * 100):d}",
    }


def _dayanak(k: dict) -> str:
    """Kalemin fiyatının nereden geldiğini açıklayan cümle (açıklanabilirlik)."""
    if not k.get("ozel"):
        return "Fiyat dayanağı: katalog liste fiyatı" + (" (kampanyalı fiyat uygulanmıştır)." if k.get("indirimli_fiyat") else ".")
    d = k["ozel_detay"]
    f = d["fiyat"]
    if d.get("yz"):
        y = d["yz"]
        if y["kaynak"] == "ai" and y.get("ai"):
            s = (f"Fiyat dayanağı: yapay zekâ fiyat tahmini ({y['ai']['model']}, geçmiş işlerden öğrenilmiş model); "
                 f"tahmini birim satış {tl(y['satis_fiyati'])}, formül fiyatı {tl(y['formul']['satis_fiyati'])}")
            if y.get("guven"):
                s += f", tahmin güveni %{y['guven']['puan']}"
            return s + "."
        return f"Fiyat dayanağı: formül (malzeme listesi + standart işçilik), birim satış {tl(y['formul']['satis_fiyati'])}."
    if d["yontem"] == "katalog_olcek":
        s = (f"Fiyat dayanağı: katalog ölçek modeli; {d['model']} serisinin katalog ebatlarından öğrenilen modelle "
             f"baz fiyat {tl(f['baz_fiyat'])}")
        if f.get("yukseklik_carpani", 1) != 1:
            s += f", yükseklik çarpanı {str(f['yukseklik_carpani']).replace('.', ',')}"
        s += f", özel üretim farkı {tl(f['ozel_uretim_farki'])}."
    else:
        s = f"Fiyat dayanağı: malzeme listesi hesabı ({len(d.get('malzeme_listesi', []))} kalem malzeme ve işçilik)."
    plan = d.get("kesim_plani")
    if plan:
        s += f" Kesim planı: {plan['rulo_eni_cm']:g} cm rulo, {str(plan['uzunluk_m']).replace('.', ',')} m kumaş, {plan['parca_sayisi']} parça."
    return s


# ------------------------------------------------------------------ üretim
def _sablon_giris(o: dict) -> str:
    return (f"Talebiniz doğrultusunda hazırlanan {o['KALEM_SAYISI']} kalem, toplam {o['URUN_ADEDI']} adet üründen oluşan "
            f"teklifimizi bilgilerinize sunarız. Teklifin genel toplamı {o['GENEL_TOPLAM']} olup ayrıntılı döküm aşağıdadır.")


def _sablon_kapanis(o: dict) -> str:
    return ("Teklifimizle ilgili her türlü sorunuz için satış ekibimizle iletişime geçebilirsiniz. "
            "İş birliğimizin devamını dileriz.")


YER_TUTUCU_RE = re.compile(r"\{([A-Z_]+)\}")
LLM_IZINLI = {"MUSTERI", "KALEM_SAYISI", "URUN_ADEDI", "GENEL_TOPLAM", "TEKLIF_NO"}


def _llm_paragraflari(o: dict, kalemler: list[str]) -> dict | None:
    """LLM'den yalnızca giriş ve kapanış paragrafı ister. Sayı yazması yasaktır; yer tutucu kullanır."""
    anahtar = os.environ.get("ANTHROPIC_API_KEY")
    if not anahtar:
        return None
    istem = (
        "Bir üretim firmasının B2B satış teklifi için Türkçe, kurumsal ve kısa iki paragraf yaz.\n"
        "KURALLAR: Hiçbir rakam, tutar, yüzde, tarih, süre veya garanti/ödeme/teslim koşulu yazma. "
        "Sayı gerekiyorsa yalnızca şu yer tutucuları kullan: {MUSTERI}, {KALEM_SAYISI}, {URUN_ADEDI}, {GENEL_TOPLAM}, {TEKLIF_NO}. "
        "Ürün özelliği uydurma. Yalnızca JSON döndür: {\"giris\": \"...\", \"kapanis\": \"...\"}\n"
        f"Ürünler: {'; '.join(kalemler)}"
    )
    govde = json.dumps({"model": LLM_MODELI, "max_tokens": 400, "messages": [{"role": "user", "content": istem}]}).encode()
    istek = urllib.request.Request("https://api.anthropic.com/v1/messages", data=govde, headers={
        "x-api-key": anahtar, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(istek, timeout=20) as r:
            yanit = json.loads(r.read())
        metin = "".join(p.get("text", "") for p in yanit.get("content", []))
        return json.loads(metin[metin.find("{"): metin.rfind("}") + 1])
    except Exception:
        return None


def _llm_kurallari(paragraf: str) -> list[str]:
    ihlal = []
    yalin = YER_TUTUCU_RE.sub("", paragraf)
    if re.search(r"\d", yalin):
        ihlal.append("LLM paragrafında yer tutucu dışında rakam var")
    if any(s in yalin.lower() for s in POLITIKA_SOZCUKLERI):
        ihlal.append("LLM paragrafında kaynaksız koşul/taahhüt ifadesi var")
    if set(YER_TUTUCU_RE.findall(paragraf)) - LLM_IZINLI:
        ihlal.append("LLM izin verilmeyen yer tutucu kullandı")
    return ihlal


def teklif_uret(hesap: dict, musteri: str, teklif_no: str = "TASLAK", tarih: datetime | None = None,
                bilgi: "BilgiBankasi | None" = None, mod: str = "otomatik") -> dict:
    """mod: 'sablon' (yalnızca şablon), 'llm' ya da 'otomatik' (LLM varsa dener, kuralları ihlal ederse şablona döner)."""
    bilgi = bilgi or BilgiBankasi()
    tarih = tarih or datetime.now()
    kaynaklar = bilgi.eris(hesap)
    gun = next((k["parametre"]["gun"] for k in kaynaklar if k["tur"] == "gecerlilik"), 15)
    o = olgu_tablosu(hesap, musteri, teklif_no, tarih, gun)

    giris, kapanis, kullanilan_mod, notlar = _sablon_giris(o), _sablon_kapanis(o), "sablon", []
    if mod in ("llm", "otomatik"):
        llm = _llm_paragraflari(o, [k["urun_adi"] for k in hesap["kalemler"]])
        if llm is None:
            notlar.append("LLM kullanılamadı (anahtar yok ya da yanıt alınamadı); şablon kullanıldı.")
        else:
            ihlaller = _llm_kurallari(llm.get("giris", "")) + _llm_kurallari(llm.get("kapanis", ""))
            if ihlaller:
                notlar.append("LLM çıktısı reddedildi: " + "; ".join(ihlaller))
            else:
                doldur = lambda s: YER_TUTUCU_RE.sub(lambda m: o[m.group(1)], s)
                giris, kapanis, kullanilan_mod = doldur(llm["giris"]), doldur(llm["kapanis"]), "llm"

    satirlar = [
        "SATIŞ TEKLİFİ",
        f"Teklif No: {o['TEKLIF_NO']}",
        f"Teklif Tarihi: {o['TARIH']}",
        f"Geçerlilik Tarihi: {o['GECERLILIK_TARIHI']}",
        f"Müşteri: {o['MUSTERI']}",
        "",
        f"Sayın {o['MUSTERI']},",
        giris,
        "",
        "TEKLİF KALEMLERİ",
    ]
    for i, k in enumerate(hesap["kalemler"], 1):
        satirlar.append(f"{i}. {k['urun_adi']} — {k['adet']} adet × {tl(k['birim_fiyat'])} = {tl(k['tutar'])}")
        satirlar.append(f"   {_dayanak(k)}")
    satirlar += [
        "",
        "FİYAT DÖKÜMÜ",
        f"Malzeme toplamı: {o['MALZEME']}",
        f"Operasyon gideri ({o['OPERASYON_ORANI']}): {o['OPERASYON']}",
        f"Kâr marjı ({o['KAR_ORANI']}): {o['KAR']}",
        f"Genel toplam: {o['GENEL_TOPLAM']}",
        "",
        "KOŞULLAR",
    ]
    satirlar += [f"- {k['metin']} [{k['id']}]" for k in kaynaklar]
    satirlar += ["", kapanis, "", "Saygılarımızla,", "SmartCost Satış Ekibi"]
    metin = "\n".join(satirlar)
    sonuc = {"metin": metin, "mod": kullanilan_mod, "notlar": notlar, "olgular": o,
             "kaynaklar": [{"id": k["id"], "tur": k["tur"], "metin": k["metin"], "onaylayan": k.get("onaylayan"),
                            "benzerlik": k["benzerlik"]} for k in kaynaklar],
             "bilgi_bankasi_surumu": bilgi.surum}
    sonuc["dogrulama"] = dogrula(metin, hesap, bilgi, tarih, gun)
    return sonuc


# ------------------------------------------------------------------ doğrulama
def dogrula(metin: str, hesap: dict, bilgi: BilgiBankasi, tarih: datetime, gecerlilik_gun: int) -> dict:
    satirlar = metin.split("\n")
    hatalar: dict[str, list[str]] = {"eksiksizlik": [], "sayisal": [], "kaynak": [], "aciklanabilirlik": []}

    # --- 1. alan eksiksizliği
    gerekli = {
        "Teklif numarası": r"^Teklif No: \S+",
        "Teklif tarihi": rf"^Teklif Tarihi: {re.escape(tarih_yaz(tarih))}$",
        "Geçerlilik tarihi": rf"^Geçerlilik Tarihi: {re.escape(tarih_yaz(tarih + timedelta(days=gecerlilik_gun)))}$",
        "Müşteri": r"^Müşteri: .+",
        "Malzeme toplamı": r"^Malzeme toplamı: " + TUTAR_RE.pattern,
        "Operasyon gideri": r"^Operasyon gideri \(%\d+\): " + TUTAR_RE.pattern,
        "Kâr marjı": r"^Kâr marjı \(%\d+\): " + TUTAR_RE.pattern,
        "Genel toplam": r"^Genel toplam: " + TUTAR_RE.pattern,
    }
    alan_say, alan_bulunan = 0, 0
    for ad, desen in gerekli.items():
        alan_say += 1
        if any(re.search(desen, s) for s in satirlar):
            alan_bulunan += 1
        else:
            hatalar["eksiksizlik"].append(f"Eksik ya da hatalı alan: {ad}")
    for k in hesap["kalemler"]:
        alan_say += 1
        if any(k["urun_adi"] in s and f"{k['adet']} adet" in s for s in satirlar):
            alan_bulunan += 1
        else:
            hatalar["eksiksizlik"].append(f"Kalem eksik ya da adedi hatalı: {k['urun_adi']}")
    musteri = next((s[len("Müşteri: "):].strip() for s in satirlar if s.startswith("Müşteri: ")), None)
    hitap = next((s for s in satirlar if s.startswith("Sayın ")), None)
    if musteri and hitap and hitap != f"Sayın {musteri},":
        hatalar["eksiksizlik"].append("Hitaptaki müşteri adı teklif başlığıyla uyuşmuyor")
    kullanilan = KAYNAK_RE.findall(metin)
    turler = {bilgi.tum[x]["tur"] for x in kullanilan if x in bilgi.tum}
    for tur, ad in [("gecerlilik", "Geçerlilik koşulu"), ("vergi", "KDV bilgisi"), ("odeme", "Ödeme koşulu"), ("teslim", "Teslim süresi")]:
        alan_say += 1
        if tur in turler:
            alan_bulunan += 1
        else:
            hatalar["eksiksizlik"].append(f"Eksik koşul: {ad}")

    # --- 2. sayısal tutarlılık
    izinli_tutar = {round(hesap[a], 2) for a in ("malzeme_toplami", "operasyon_gideri", "kar_marji", "genel_toplam")}
    for k in hesap["kalemler"]:
        izinli_tutar |= {round(k["birim_fiyat"], 2), round(k["tutar"], 2)}
        if k.get("ozel"):
            f = k["ozel_detay"]["fiyat"]
            izinli_tutar |= {round(f["baz_fiyat"], 2), round(f.get("ozel_uretim_farki", 0), 2)}
    izinli_yuzde = {round(hesap["operasyon_orani"] * 100, 2), round(hesap["kar_orani"] * 100, 2)}
    for k in hesap["kalemler"]:            # yapay zekâ ile fiyatlanan kalem: tahmin, formül fiyatı ve güven puanı
        y = (k.get("ozel_detay") or {}).get("yz") if k.get("ozel") else None
        if y:
            izinli_tutar |= {round(y["satis_fiyati"], 2), round(y["formul"]["satis_fiyati"], 2)}
            if y.get("guven"):
                izinli_yuzde.add(round(float(y["guven"]["puan"]), 2))
    tutar_sayisi = 0
    for s in satirlar:
        kaynakli = bool(KAYNAK_RE.search(s))
        for m in TUTAR_RE.finditer(s):
            tutar_sayisi += 1
            if round(tutar_oku(m.group(1)), 2) not in izinli_tutar:
                hatalar["sayisal"].append(f"Maliyet hesabında karşılığı olmayan tutar: {m.group(0)}")
        if not kaynakli:
            for m in YUZDE_RE.finditer(s):
                if round(float(m.group(1).replace(",", ".")), 2) not in izinli_yuzde:
                    hatalar["sayisal"].append(f"Tanımsız oran: %{m.group(1)}")
        for m in TARIH_RE.finditer(s):
            if m.group(1) not in (tarih_yaz(tarih), tarih_yaz(tarih + timedelta(days=gecerlilik_gun))):
                hatalar["sayisal"].append(f"Tanımsız tarih: {m.group(1)}")
    # metindeki değerlerle aritmetik
    kalem_re = re.compile(r"— (\d+) adet × " + TUTAR_RE.pattern + " = " + TUTAR_RE.pattern)
    toplam_kalem = 0.0
    for s in satirlar:
        m = kalem_re.search(s)
        if m:
            adet, birim, tutar = int(m.group(1)), tutar_oku(m.group(2)), tutar_oku(m.group(3))
            toplam_kalem += tutar
            if abs(adet * birim - tutar) > 0.011 * max(1, adet):
                hatalar["sayisal"].append(f"Adet × birim fiyat ≠ tutar: {s.strip()[:60]}")

    def oku(desen):
        for s in satirlar:
            m = re.search(desen + TUTAR_RE.pattern, s)
            if m:
                return tutar_oku(m.groups()[-1])
        return None
    for etiket, oran in (("Operasyon gideri", hesap["operasyon_orani"]), ("Kâr marjı", hesap["kar_orani"])):
        for s in satirlar:
            m = re.match(rf"^{etiket} \(%(\d+(?:,\d+)?)\)", s)
            if m and abs(float(m.group(1).replace(",", ".")) - oran * 100) > 1e-6:
                hatalar["sayisal"].append(f"{etiket} oranı tanımlı orandan farklı: %{m.group(1)}")
    mal, op, kar, gen = oku(r"^Malzeme toplamı: "), oku(r"^Operasyon gideri \(%\d+\): "), oku(r"^Kâr marjı \(%\d+\): "), oku(r"^Genel toplam: ")
    if None not in (mal, op, kar, gen):
        kontroller = [
            (abs(toplam_kalem - mal) <= 0.01 * len(hesap["kalemler"]) + 0.01, "Kalem tutarlarının toplamı malzeme toplamına eşit değil"),
            (abs(round(mal * hesap["operasyon_orani"], 2) - op) <= 0.011, "Operasyon gideri oranla tutarsız"),
            (abs(round((mal + op) * hesap["kar_orani"], 2) - kar) <= 0.011, "Kâr marjı oranla tutarsız"),
            (abs(mal + op + kar - gen) <= 0.02, "Genel toplam bileşenlerin toplamına eşit değil"),
            (abs(gen - hesap["genel_toplam"]) <= 0.01, "Genel toplam maliyet motorunun sonucundan farklı"),
        ]
        hatalar["sayisal"] += [mesaj for gecti, mesaj in kontroller if not gecti]

    # --- 3. kaynak doğruluğu
    kaynakli_cumle = 0
    for s in satirlar:
        idler = KAYNAK_RE.findall(s)
        govde = KAYNAK_RE.sub("", s).strip().lstrip("- ").strip()
        if idler:
            for x in idler:
                kaynakli_cumle += 1
                k = bilgi.tum.get(x)
                if k is None:
                    hatalar["kaynak"].append(f"Bilgi bankasında olmayan kaynak: {x}")
                elif not k.get("dogrulandi"):
                    hatalar["kaynak"].append(f"Doğrulanmamış kaynak kullanıldı: {x}")
                elif " ".join(govde.split()) != " ".join(k["metin"].split()):
                    hatalar["kaynak"].append(f"Cümle kaynağıyla uyuşmuyor: {x}")
        elif any(w in s.lower() for w in POLITIKA_SOZCUKLERI) and not s.startswith(("Teklif No", "Geçerlilik Tarihi", "Teklif Tarihi")):
            hatalar["kaynak"].append(f"Kaynaksız koşul/taahhüt ifadesi: {s.strip()[:70]}")

    # --- 4. açıklanabilirlik
    for i, s in enumerate(satirlar):
        if kalem_re.search(s):
            sonraki = satirlar[i + 1].strip() if i + 1 < len(satirlar) else ""
            if not sonraki.startswith("Fiyat dayanağı:"):
                hatalar["aciklanabilirlik"].append(f"Fiyat dayanağı açıklanmamış: {s.strip()[:50]}")

    sert = sum(len(v) for v in hatalar.values())
    return {
        "gecti": sert == 0,
        "alan_eksiksizligi": round(alan_bulunan / alan_say, 4) if alan_say else 1.0,
        "tutar_sayisi": tutar_sayisi, "kaynakli_cumle": kaynakli_cumle,
        "hatalar": hatalar,
    }
