"""Bambi sitesindeki ürün fotoğraflarını indirip SmartCost kataloğuyla eşleştirir.

Kullanım (SmartCost klasöründe, venv açıkken):
    python backend/araclar/gorsel/bambi_gorsel_indir.py          # indir + kur
    python backend/araclar/gorsel/bambi_gorsel_indir.py --dene   # sadece eşleşmeleri göster, indirme

Ne yapar:
  1. bambi.com.tr kategori sayfalarındaki ürün adlarını ve vitrin fotoğraflarını okur.
  2. Her SmartCost görsel anahtarını (ör. 'set-nirvana-zen-hvz-set') en uygun Bambi ürünüyle eşleştirir.
  3. Fotoğrafı indirir, en fazla 1200 px genişliğe küçültüp JPEG yapar ve
     backend/veri/gorseller/gercek/<anahtar>.jpg olarak kaydeder (sistem gerçek fotoğrafı otomatik kullanır).
  4. Eşleşmeyenler 3B çizimle kalır; rapor: backend/araclar/gorsel/bambi_rapor.txt

Not: Fotoğrafların hakları Bambi Yatak'a aittir; yalnızca kapalı proje sunumu içindir, kaynağı belirtin.
"""
import argparse, difflib, io, json, re, sys, time, urllib.request
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

BACKEND = Path(__file__).resolve().parents[2]
GERCEK = BACKEND / "veri" / "gorseller" / "gercek"
RAPOR = Path(__file__).resolve().parent / "bambi_rapor.txt"
SITE = "https://www.bambi.com.tr/"
SAYFALAR = ["yatak", "baza", "baslik", "set", "yastik", "yorgan", "alez", "nevresim-takimi", "pike",
            "pike-ve-yatak-ortusu", "battaniye", "carsaf-takimi", "yastik-kilifi", "uyku-paketi", "ev-tekstili",
            "tamamlayici-urunler", "koltuk-kanepe", "tv-koltugu-2", "puflar-2", "abajur", "aydinlatma",
            "sarkit-lamba", "bahce-oturma-seti", "salincak", "bambi-garden", "komodinler", "otel-urunleri"]

# SmartCost kategorisi → hangi Bambi sayfalarında aranacağı
KATEGORI = {
    "YATAK": ["yatak", "otel-urunleri"], "BEBEK YATAGI": ["yatak"], "YATAK PEDI": ["yatak"],
    "BAZA": ["baza"], "BASLIK": ["baslik"], "SET": ["set"], "YASTIK": ["yastik"],
    "YORGAN": ["yorgan", "uyku-paketi"], "ALEZ": ["alez", "ev-tekstili"], "UYKU SETI": ["uyku-paketi", "alez", "yorgan"],
    "NEVRESIM": ["nevresim-takimi"], "PIKE": ["pike", "pike-ve-yatak-ortusu"],
    "YATAK ORTUSU": ["pike-ve-yatak-ortusu"], "BATTANIYE": ["battaniye"], "CARSAF": ["carsaf-takimi"],
    "YASTIK KILIFI": ["yastik-kilifi"],
    "AYDINLATMA": ["tamamlayici-urunler", "abajur", "aydinlatma", "sarkit-lamba"],
    "AKSESUAR": ["tamamlayici-urunler", "koltuk-kanepe", "tv-koltugu-2", "puflar-2", "yatak", "baslik"],
    "KOMODIN": ["tamamlayici-urunler", "komodinler"],
    "BAHCE MOBILYASI": ["bahce-oturma-seti", "salincak", "bambi-garden"],
}

_TR = str.maketrans("çğıöşüÇĞİÖŞÜâÂ", "cgiosuCGIOSUaA")
ES = [("FRESH CELL", "FRESHCELL"), ("VISCO FRESH", "VISCOFRESH"), ("THERM ALL", "THERMALL"),
      ("ANTI STRES", "ANTISTRES"), ("ANTISTRESS", "ANTISTRES"), (" PMK ", " PAMUKLU "), (" 4 ", " DORT "),
      (" DOSEMELI ", " "), (" PANEL ", " ")]
DUR = set("""YATAK YATAGI BEBEK BAZA BASLIK SET SETI YASTIK YORGAN NEVRESIM TAKIMI TKM PIKE BATTANIYE CARSAF ALEZ
KILIFI UYKU UYK PAKETI ORTUSU HVZ S CK TK BT BATTAL LI 2LI AD VE ABAJUR KOMODIN SAG SOL LAMBA HEDIYELI TUZ LAMBASI
BAMBI SEHPA2 ANTRASIT BEJ HARDAL INDIGO BEYAZ GRI EKRU KREM PUDRA SOMON MAVI KAHVE ZEYTIN GUL CINAR YESIL
MOBILYASI BAHCE OTURMA ALEZI YOR NEVRSM""".split())
ZAYIF = set("""DORT MEVSIM RANFORCE TENCEL SATEN PAMUK PAMUKLU ARMURLU POLY COTTON RATTAN SIVI GECIRMEZ KAPITONELI
KOLTUK IKILI UCLU TEKLI MASA SEHPA MAXI MIDI MINI PRIME SOFT AKRILIK WELLSOFT CIZGILI PENYE""".split())


def jetonlar(s: str, tut: frozenset = frozenset()) -> list[str]:
    s = " " + re.sub(r"[^A-Z0-9]+", " ", s.translate(_TR).upper()) + " "
    s = re.sub(r"\b\d{2,3}X\d{2,3}\b", " ", s)
    for a, b in ES:
        s = s.replace(a, b)
    return [t for t in s.split() if (t in tut or t not in DUR) and len(t) > 1 and not (t.isdigit() and t != "4")]


def ayni(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a))) \
        or difflib.SequenceMatcher(None, a, b).ratio() >= 0.88


def puan(biz: list[str], o: list[str]):
    if not biz:
        return 0, 0
    w = {t: (0.3 if t in ZAYIF else 1.0) for t in biz}
    es = sum(w[t] for t in biz if any(ayni(t, x) for x in o))
    if es < 1.0 and any(v == 1.0 for v in w.values()):   # en az bir ayırt edici kelime tutmalı
        return 0, 0
    fazla = sum(1 for x in o if not any(ayni(t, x) for t in biz))
    return es / sum(w.values()), -fazla


def site_urunleri(log):
    urunler = []
    for s in SAYFALAR:
        try:
            req = urllib.request.Request(SITE + s, headers={"User-Agent": "Mozilla/5.0"})
            html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            log(f"! {s} okunamadı: {e}")
            continue
        n = 0
        for kutu in html.split('class="product-name-desc-property-box"')[1:]:
            ad = re.search(r"<h2>(.*?)</h2>", kutu, re.S)
            img = re.search(r'product-image-box".*?<img[^>]*?\s(?:data-src|src)="([^"]+)"', kutu, re.S)
            if ad and img:
                urunler.append({"sayfa": s, "ad": unescape(ad.group(1)).strip(), "src": urljoin(SITE + s, img.group(1))})
                n += 1
        log(f"  {s}: {n} ürün")
        time.sleep(0.3)
    return urunler


def eslestir(liste, urunler):
    sonuc, yok = {}, []
    for kat, model, anahtar in liste:
        tut = frozenset({"YASTIK"}) if kat == "ALEZ" else frozenset()   # yastık alezi ≠ yatak alezi
        biz = jetonlar(model, tut)
        adaylar = [u for u in urunler if u["sayfa"] in KATEGORI.get(kat, [])]
        en, en_p = None, (0, 0)
        for u in adaylar:
            p = puan(biz, jetonlar(u["ad"], tut))
            if p > en_p:
                en, en_p = u, p
        if en and en_p[0] >= 0.6:
            sonuc[anahtar] = (kat, model, en, en_p[0])
        else:
            yok.append((kat, model, anahtar))
    return sonuc, yok


def indir_kaydet(url, hedef):
    from PIL import Image
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": SITE})
    veri = urllib.request.urlopen(req, timeout=60).read()
    im = Image.open(io.BytesIO(veri))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        zemin = Image.new("RGB", im.size, (255, 255, 255))
        zemin.paste(im, mask=im.split()[-1])
        im = zemin
    else:
        im = im.convert("RGB")
    if im.width > 1200:
        im = im.resize((1200, round(im.height * 1200 / im.width)), Image.LANCZOS)
    im.save(hedef, "JPEG", quality=85, optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dene", action="store_true", help="indirmeden sadece eşleşmeleri göster")
    ap.add_argument("--uzerine-yaz", action="store_true", help="gercek/ içinde zaten olanları da yeniden indir")
    ap.add_argument("--site-json", help=argparse.SUPPRESS)
    a = ap.parse_args()
    satirlar = []

    def log(s=""):
        print(s)
        satirlar.append(s)

    log("Bambi ürünleri okunuyor...")
    urunler = json.load(open(a.site_json, encoding="utf-8")) if a.site_json else site_urunleri(log)
    log(f"Toplam {len(urunler)} Bambi ürünü bulundu.\n")
    sonuc, yok = eslestir(LISTE, urunler)
    GERCEK.mkdir(parents=True, exist_ok=True)
    indirilen = hata = atlanan = 0
    log(f"EŞLEŞEN ({len(sonuc)}):")
    for anahtar, (kat, model, u, p) in sorted(sonuc.items()):
        log(f"  [{kat}] {model}  →  {u['ad']}  (%{p*100:.0f})")
        if a.dene:
            continue
        hedef = GERCEK / f"{anahtar}.jpg"
        if hedef.exists() and not a.uzerine_yaz:
            atlanan += 1
            continue
        try:
            indir_kaydet(u["src"], hedef)
            indirilen += 1
        except Exception as e:  # noqa: BLE001
            hata += 1
            log(f"     ! indirilemedi: {e}")
    log(f"\nEŞLEŞMEYEN – 3B çizimle kalacak ({len(yok)}):")
    for kat, model, anahtar in yok:
        log(f"  [{kat}] {model}   (elle eklemek için: gercek/{anahtar}.jpg)")
    if not a.dene:
        log(f"\nİndirilen: {indirilen}  |  zaten vardı: {atlanan}  |  hata: {hata}")
        log("Backend'i yeniden başlatıp tarayıcıda Ctrl+F5 yapın.")
    RAPOR.write_text("\n".join(satirlar), encoding="utf-8")
    print(f"\nRapor: {RAPOR}")


LISTE = json.loads(r'''[["AKSESUAR", "BOX PUF SANDIKLI", "aksesuar-box-puf-sandikli"], ["AKSESUAR", "CARIO PUF", "aksesuar-cario-puf"], ["AKSESUAR", "DOSEMELI YAN PANEL DOZY", "aksesuar-dosemeli-yan-panel-dozy"], ["AKSESUAR", "DOSEMELI YAN PANEL FRESH CELL", "aksesuar-dosemeli-yan-panel-fresh-cell"], ["AKSESUAR", "DOSEMELI YAN PANEL GOLDEN", "aksesuar-dosemeli-yan-panel-golden"], ["AKSESUAR", "LILY PUF", "aksesuar-lily-puf"], ["AKSESUAR", "LOREN JOSEPHIN", "aksesuar-loren-josephin"], ["AKSESUAR", "NOVERA HAREKETLI SEHPA", "aksesuar-novera-hareketli-sehpa"], ["AKSESUAR", "NOVERA KANEPE & YATAK 090x200", "aksesuar-novera-kanepe-yatak-090x200"], ["AKSESUAR", "ROLI PUF", "aksesuar-roli-puf"], ["AKSESUAR", "SOPHIA JOSEPHIN", "aksesuar-sophia-josephin"], ["AKSESUAR", "TRESSI PUF", "aksesuar-tressi-puf"], ["AKSESUAR", "TV KOLTUGU (MAGNUS)", "aksesuar-tv-koltugu-magnus"], ["AKSESUAR", "TV KOLTUGU (RELAX)", "aksesuar-tv-koltugu-relax"], ["ALEZ", "COVERLAY FITTED ALEZ SIVI GECIRMEZ", "alez-coverlay-fitted-alez-sivi-gecirmez"], ["ALEZ", "FITTED ALEZ", "alez-fitted-alez"], ["ALEZ", "PAMUK ALEZ", "alez-pamuk-alez"], ["ALEZ", "PED ALEZ", "alez-ped-alez"], ["ALEZ", "PED ALEZ (SIVI GECIRMEZ)", "alez-ped-alez-sivi-gecirmez"], ["ALEZ", "PROFERA FITTED ALEZ SIVI GECIRMEZ", "alez-profera-fitted-alez-sivi-gecirmez"], ["ALEZ", "PROFERA KAPITONELI YASTIK ALEZI (1 CIFT)", "alez-profera-kapitoneli-yastik-alezi-1-cift"], ["ALEZ", "YASTIK ALEZ (KAPITONELI)", "alez-yastik-alez-kapitoneli"], ["ALEZ", "YASTIK ALEZ (SIVI GECIRMEZ)", "alez-yastik-alez-sivi-gecirmez"], ["ALEZ", "YUN ALEZ", "alez-yun-alez"], ["AYDINLATMA", "BELTRA ABAJUR", "aydinlatma-beltra-abajur"], ["AYDINLATMA", "BRESTON ABAJUR", "aydinlatma-breston-abajur"], ["AYDINLATMA", "BUVVIKA ABAJUR", "aydinlatma-buvvika-abajur"], ["AYDINLATMA", "CAMASAS SARKIT LAMBA", "aydinlatma-camasas-sarkit-lamba"], ["AYDINLATMA", "COLONAS ABAJUR", "aydinlatma-colonas-abajur"], ["AYDINLATMA", "DAHME ABAJUR", "aydinlatma-dahme-abajur"], ["AYDINLATMA", "GOSLAR ABAJUR", "aydinlatma-goslar-abajur"], ["AYDINLATMA", "GREGES ABAJUR", "aydinlatma-greges-abajur"], ["AYDINLATMA", "KELLS ABAJUR", "aydinlatma-kells-abajur"], ["AYDINLATMA", "LUJAN ABAJUR", "aydinlatma-lujan-abajur"], ["AYDINLATMA", "SALTARA ABAJUR", "aydinlatma-saltara-abajur"], ["AYDINLATMA", "SORSELA ABAJUR", "aydinlatma-sorsela-abajur"], ["AYDINLATMA", "TARVEN ABAJUR", "aydinlatma-tarven-abajur"], ["AYDINLATMA", "ZINTRA ABAJUR", "aydinlatma-zintra-abajur"], ["BAHCE MOBILYASI", "BAHAMA RATTAN KOLTUK TEKLI", "bahce-mobilyasi-bahama-rattan-koltuk-tekli"], ["BAHCE MOBILYASI", "BAHAMA RATTAN MINI SET", "bahce-mobilyasi-bahama-rattan-mini-set"], ["BAHCE MOBILYASI", "BAHAMA RATTAN SET", "bahce-mobilyasi-bahama-rattan-set"], ["BAHCE MOBILYASI", "DOMINIC SET", "bahce-mobilyasi-dominic-set"], ["BAHCE MOBILYASI", "FORNELLI SALINCAK", "bahce-mobilyasi-fornelli-salincak"], ["BAHCE MOBILYASI", "MINOA RATTAN KOLTUK IKILI", "bahce-mobilyasi-minoa-rattan-koltuk-ikili"], ["BAHCE MOBILYASI", "MINOA RATTAN KOLTUK TEKLI", "bahce-mobilyasi-minoa-rattan-koltuk-tekli"], ["BAHCE MOBILYASI", "MINOA RATTAN KOLTUK UCLU", "bahce-mobilyasi-minoa-rattan-koltuk-uclu"], ["BAHCE MOBILYASI", "MINOA RATTAN MASA", "bahce-mobilyasi-minoa-rattan-masa"], ["BAHCE MOBILYASI", "MINOA RATTAN MAXI SET (3+1+1+MASA)", "bahce-mobilyasi-minoa-rattan-maxi-set-3-1-1-masa"], ["BAHCE MOBILYASI", "MINOA RATTAN MIDI SET (2+1+1+SEHPA)", "bahce-mobilyasi-minoa-rattan-midi-set-2-1-1-sehpa"], ["BAHCE MOBILYASI", "MINOA RATTAN MINI SET (1+1+SEHPA)", "bahce-mobilyasi-minoa-rattan-mini-set-1-1-sehpa"], ["BAHCE MOBILYASI", "MINOA RATTAN SEHPA", "bahce-mobilyasi-minoa-rattan-sehpa"], ["BAHCE MOBILYASI", "ORLINO SALINCAK", "bahce-mobilyasi-orlino-salincak"], ["BAHCE MOBILYASI", "PANERA RATTAN KOLTUK IKILI", "bahce-mobilyasi-panera-rattan-koltuk-ikili"], ["BAHCE MOBILYASI", "PANERA RATTAN KOLTUK TEKLI", "bahce-mobilyasi-panera-rattan-koltuk-tekli"], ["BAHCE MOBILYASI", "PANERA RATTAN KOLTUK UCLU", "bahce-mobilyasi-panera-rattan-koltuk-uclu"], ["BAHCE MOBILYASI", "PANERA RATTAN MASA", "bahce-mobilyasi-panera-rattan-masa"], ["BAHCE MOBILYASI", "PANERA RATTAN MAXI SET (3+1+1+MASA)", "bahce-mobilyasi-panera-rattan-maxi-set-3-1-1-masa"], ["BAHCE MOBILYASI", "PANERA RATTAN MIDI SET (2+1+1+SEHPA)", "bahce-mobilyasi-panera-rattan-midi-set-2-1-1-sehpa"], ["BAHCE MOBILYASI", "PANERA RATTAN MINI SET (1+1+SEHPA)", "bahce-mobilyasi-panera-rattan-mini-set-1-1-sehpa"], ["BAHCE MOBILYASI", "PANERA RATTAN SEHPA", "bahce-mobilyasi-panera-rattan-sehpa"], ["BASLIK", "BAMBOO SLEEP BASLIK", "baslik-bamboo-sleep-baslik"], ["BASLIK", "BIOSALT BASLIK", "baslik-biosalt-baslik"], ["BASLIK", "BLACKSAND BASLIK", "baslik-blacksand-baslik"], ["BASLIK", "BOHEMELA BASLIK", "baslik-bohemela-baslik"], ["BASLIK", "BORJEN BASLIK", "baslik-borjen-baslik"], ["BASLIK", "CAPPADOCIA NATURA BASLIK", "baslik-cappadocia-natura-baslik"], ["BASLIK", "CLIMA NATUREL BASLIK", "baslik-clima-naturel-baslik"], ["BASLIK", "CLIMEXTRA BASLIK", "baslik-climextra-baslik"], ["BASLIK", "COMFIZONE BASLIK", "baslik-comfizone-baslik"], ["BASLIK", "COMFORT BALANCE 2022 BASLIK", "baslik-comfort-balance-2022-baslik"], ["BASLIK", "COTTON MASTER BASLIK", "baslik-cotton-master-baslik"], ["BASLIK", "DOZY BASLIK", "baslik-dozy-baslik"], ["BASLIK", "FORNEA BASLIK", "baslik-fornea-baslik"], ["BASLIK", "FRESH CELL PRIME BASLIK", "baslik-fresh-cell-prime-baslik"], ["BASLIK", "GOLDEN PRIME BASLIK", "baslik-golden-prime-baslik"], ["BASLIK", "KAPOK NATUREL BASLIK", "baslik-kapok-naturel-baslik"], ["BASLIK", "LATEX MASTER BASLIK", "baslik-latex-master-baslik"], ["BASLIK", "MAGNASAND THERAPY BASLIK", "baslik-magnasand-therapy-baslik"], ["BASLIK", "NIRVANA ZEN BASLIK", "baslik-nirvana-zen-baslik"], ["BASLIK", "OVIEDO BASLIK", "baslik-oviedo-baslik"], ["BASLIK", "PINEDA BASLIK", "baslik-pineda-baslik"], ["BASLIK", "SERENITY BASLIK", "baslik-serenity-baslik"], ["BASLIK", "SILVER VOYAGE BASLIK", "baslik-silver-voyage-baslik"], ["BASLIK", "SLEEPURE BASLIK", "baslik-sleepure-baslik"], ["BASLIK", "THERM-ALL BASLIK", "baslik-therm-all-baslik"], ["BASLIK", "THERMO CONTROL BEYAZ/ANTRASIT BASLIK", "baslik-thermo-control-beyaz-antrasit-baslik"], ["BASLIK", "VANILLA DREAM BASLIK", "baslik-vanilla-dream-baslik"], ["BASLIK", "VISCOFRESH EXCLUSIVE BASLIK", "baslik-viscofresh-exclusive-baslik"], ["BATTANIYE", "BATTANIYE AKRILIK COSWELL", "battaniye-battaniye-akrilik-coswell"], ["BATTANIYE", "BATTANIYE AKRILIK COSWELL (200x220)", "battaniye-battaniye-akrilik-coswell-200x220"], ["BATTANIYE", "BATTANIYE AKRILIK RENNA", "battaniye-battaniye-akrilik-renna"], ["BATTANIYE", "BATTANIYE AKRILIK RENNA (130x170)", "battaniye-battaniye-akrilik-renna-130x170"], ["BATTANIYE", "BATTANIYE EMBOSLINE", "battaniye-battaniye-embosline"], ["BATTANIYE", "BATTANIYE EMBOSLINE (220x240)", "battaniye-battaniye-embosline-220x240"], ["BATTANIYE", "BATTANIYE MODERLINE", "battaniye-battaniye-moderline"], ["BATTANIYE", "BATTANIYE MODERLINE (150x220)", "battaniye-battaniye-moderline-150x220"], ["BATTANIYE", "BATTANIYE MODERLINE (220x240)", "battaniye-battaniye-moderline-220x240"], ["BATTANIYE", "BATTANIYE NORESTA", "battaniye-battaniye-noresta"], ["BATTANIYE", "BATTANIYE NORESTA (150x200)", "battaniye-battaniye-noresta-150x200"], ["BATTANIYE", "BATTANIYE NORESTA (200x220)", "battaniye-battaniye-noresta-200x220"], ["BATTANIYE", "BATTANIYE PAMUKLU", "battaniye-battaniye-pamuklu"], ["BATTANIYE", "BATTANIYE PAMUKLU (150x200)", "battaniye-battaniye-pamuklu-150x200"], ["BATTANIYE", "BATTANIYE PAMUKLU (200x220)", "battaniye-battaniye-pamuklu-200x220"], ["BATTANIYE", "BATTANIYE PAMUKLU GRONDA", "battaniye-battaniye-pamuklu-gronda"], ["BATTANIYE", "BATTANIYE PAMUKLU GRONDA (200x220)", "battaniye-battaniye-pamuklu-gronda-200x220"], ["BATTANIYE", "BATTANIYE PAMUKLU PULEDRO", "battaniye-battaniye-pamuklu-puledro"], ["BATTANIYE", "BATTANIYE PAMUKLU PULEDRO (150x200)", "battaniye-battaniye-pamuklu-puledro-150x200"], ["BATTANIYE", "BATTANIYE PAMUKLU PULEDRO (200x220)", "battaniye-battaniye-pamuklu-puledro-200x220"], ["BATTANIYE", "BATTANIYE PAMUKLU VISBY", "battaniye-battaniye-pamuklu-visby"], ["BATTANIYE", "BATTANIYE PAMUKLU VISBY (200x220)", "battaniye-battaniye-pamuklu-visby-200x220"], ["BATTANIYE", "BATTANIYE PAMUKLU-2 (150x200) (BOLDESS-FRAMESS)", "battaniye-battaniye-pamuklu-2-150x200-boldess-framess"], ["BATTANIYE", "BATTANIYE PAMUKLU-2 (200x220) (BOLDESS-FRAMESS)", "battaniye-battaniye-pamuklu-2-200x220-boldess-framess"], ["BATTANIYE", "BATTANIYE PAMUKLU-2 (BOLDESS-FRAMESS)", "battaniye-battaniye-pamuklu-2-boldess-framess"], ["BATTANIYE", "BATTANIYE TKM NAKISLI-2 (200x220) (CINAR-GUL-ZEYTIN)", "battaniye-battaniye-tkm-nakisli-2-200x220-cinar-gul-zeytin"], ["BATTANIYE", "BATTANIYE TKM NAKISLI-2 (CINAR-GUL-ZEYTIN)", "battaniye-battaniye-tkm-nakisli-2-cinar-gul-zeytin"], ["BATTANIYE", "BATTANIYE WELLSOFT LUNIVA", "battaniye-battaniye-wellsoft-luniva"], ["BATTANIYE", "BATTANIYE WELLSOFT LUNIVA (160x220)", "battaniye-battaniye-wellsoft-luniva-160x220"], ["BATTANIYE", "BATTANIYE WELLSOFT LUNIVA (200x220)", "battaniye-battaniye-wellsoft-luniva-200x220"], ["BATTANIYE", "BATTANIYE WELLSOFT VARENA", "battaniye-battaniye-wellsoft-varena"], ["BATTANIYE", "BATTANIYE WELLSOFT VARENA (160x220)", "battaniye-battaniye-wellsoft-varena-160x220"], ["BATTANIYE", "BATTANIYE WELLSOFT VARENA (200x220)", "battaniye-battaniye-wellsoft-varena-200x220"], ["BAZA", "BAMBOO SLEEP BAZA", "baza-bamboo-sleep-baza"], ["BAZA", "BIOSALT BAZA", "baza-biosalt-baza"], ["BAZA", "BLACKSAND BAZA", "baza-blacksand-baza"], ["BAZA", "BOHEMELA BAZA", "baza-bohemela-baza"], ["BAZA", "BORJEN BAZA", "baza-borjen-baza"], ["BAZA", "CAPPADOCIA NATURA BAZA", "baza-cappadocia-natura-baza"], ["BAZA", "CLIMA NATUREL BAZA", "baza-clima-naturel-baza"], ["BAZA", "CLIMEXTRA BAZA", "baza-climextra-baza"], ["BAZA", "COMFIZONE BAZA", "baza-comfizone-baza"], ["BAZA", "COMFORT BALANCE-S BAZA", "baza-comfort-balance-s-baza"], ["BAZA", "COTTON MASTER BAZA", "baza-cotton-master-baza"], ["BAZA", "DOZY BAZA", "baza-dozy-baza"], ["BAZA", "FORNEA-S BAZA", "baza-fornea-s-baza"], ["BAZA", "FRESH CELL PRIME BAZA", "baza-fresh-cell-prime-baza"], ["BAZA", "GOLDEN PRIME-S BAZA", "baza-golden-prime-s-baza"], ["BAZA", "GOLDEN PRIME-S BAZA CIFT PARCA", "baza-golden-prime-s-baza-cift-parca"], ["BAZA", "HAVUZLU BAZA", "baza-havuzlu-baza"], ["BAZA", "KAPALI BAZA", "baza-kapali-baza"], ["BAZA", "KAPOK NATUREL BAZA", "baza-kapok-naturel-baza"], ["BAZA", "LATEX MASTER HAVUZLU BAZA", "baza-latex-master-havuzlu-baza"], ["BAZA", "MAGNASAND THERAPY BAZA", "baza-magnasand-therapy-baza"], ["BAZA", "NIRVANA ZEN BAZA", "baza-nirvana-zen-baza"], ["BAZA", "OVIEDO-S BAZA", "baza-oviedo-s-baza"], ["BAZA", "PINEDA-S BAZA", "baza-pineda-s-baza"], ["BAZA", "SERENITY BAZA", "baza-serenity-baza"], ["BAZA", "SILVER VOYAGE-S BAZA", "baza-silver-voyage-s-baza"], ["BAZA", "SLEEPURE BAZA", "baza-sleepure-baza"], ["BAZA", "THERM-ALL BAZA", "baza-therm-all-baza"], ["BAZA", "THERMO CONTROL BEYAZ/ANTRASIT BAZA", "baza-thermo-control-beyaz-antrasit-baza"], ["BAZA", "VANILLA DREAM HVZ LOOP BAZA", "baza-vanilla-dream-hvz-loop-baza"], ["BAZA", "VANILLA DREAM HVZ SOFT BAZA", "baza-vanilla-dream-hvz-soft-baza"], ["BAZA", "VISCOFRESH EXCLUSIVE BAZA", "baza-viscofresh-exclusive-baza"], ["BEBEK YATAGI", "JUNIOR BEBEK YATAGI", "bebek-yatagi-junior-bebek-yatagi"], ["BEBEK YATAGI", "LUNA BEBEK YATAGI", "bebek-yatagi-luna-bebek-yatagi"], ["BEBEK YATAGI", "MAGIC BEBEK YATAGI", "bebek-yatagi-magic-bebek-yatagi"], ["BEBEK YATAGI", "MINI BEBEK YATAGI", "bebek-yatagi-mini-bebek-yatagi"], ["CARSAF", "LASTIKLI CARSAF (PAMUK)", "carsaf-lastikli-carsaf-pamuk"], ["CARSAF", "PMK FITTED CARSAF TKM", "carsaf-pmk-fitted-carsaf-tkm"], ["CARSAF", "PMK FITTED PENYE CARSAF TKM", "carsaf-pmk-fitted-penye-carsaf-tkm"], ["KIRLENT", "DEKORATIF KIRLENT / YATAK SANATI", "kirlent-dekoratif-kirlent-yatak-sanati"], ["KOMODIN", "CAPPADOCIA NATURA KOMODIN", "komodin-cappadocia-natura-komodin"], ["KOMODIN", "LATEX MASTER SMART KOMODIN SAG/SOL", "komodin-latex-master-smart-komodin-sag-sol"], ["KOMODIN", "MULTI SMART KOMODIN SAG/SOL", "komodin-multi-smart-komodin-sag-sol"], ["NEVRESIM", "NEVRESIM SETI (COMO)", "nevresim-nevresim-seti-como"], ["NEVRESIM", "NEVRESIM SETI (MUSLIN)", "nevresim-nevresim-seti-muslin"], ["NEVRESIM", "NEVRESIM SETI (NUVELLA)", "nevresim-nevresim-seti-nuvella"], ["NEVRESIM", "NEVRESIM SETI (ORLINA)", "nevresim-nevresim-seti-orlina"], ["NEVRESIM", "NEVRESIM SETI (PAMUK TENCEL) CIRCLE", "nevresim-nevresim-seti-pamuk-tencel-circle"], ["NEVRESIM", "NEVRESIM SETI (PAMUK TENCEL) STRAIGHT", "nevresim-nevresim-seti-pamuk-tencel-straight"], ["NEVRESIM", "NEVRESIM SETI (PAMUK TENCEL) STRIPE", "nevresim-nevresim-seti-pamuk-tencel-stripe"], ["NEVRESIM", "NEVRESIM SETI (RANFORCE) ADISA", "nevresim-nevresim-seti-ranforce-adisa"], ["NEVRESIM", "NEVRESIM SETI (RANFORCE) ANETTA", "nevresim-nevresim-seti-ranforce-anetta"], ["NEVRESIM", "NEVRESIM SETI (RANFORCE) RAVELLA", "nevresim-nevresim-seti-ranforce-ravella"], ["NEVRESIM", "NEVRESIM SETI (RANFORCE) TESSA", "nevresim-nevresim-seti-ranforce-tessa"], ["NEVRESIM", "NEVRESIM SETI (RANFORCE) UMORA", "nevresim-nevresim-seti-ranforce-umora"], ["NEVRESIM", "NEVRESIM SETI (VENTANA)", "nevresim-nevresim-seti-ventana"], ["NEVRESIM", "NEVRESIM TKM (ARMURLU) (ANTRASIT-BEJ-HARDAL-INDIGO)", "nevresim-nevresim-tkm-armurlu-antrasit-bej-hardal-indigo"], ["NEVRESIM", "NEVRESIM TKM (DUANO SOFT)", "nevresim-nevresim-tkm-duano-soft"], ["NEVRESIM", "NEVRESIM TKM (ELY SATEN)", "nevresim-nevresim-tkm-ely-saten"], ["NEVRESIM", "NEVRESIM TKM (ESPIGA)", "nevresim-nevresim-tkm-espiga"], ["NEVRESIM", "NEVRESIM TKM (JOVELYN)", "nevresim-nevresim-tkm-jovelyn"], ["NEVRESIM", "NEVRESIM TKM (MARINE)", "nevresim-nevresim-tkm-marine"], ["NEVRESIM", "NEVRESIM TKM (PAMUK TENCEL) ARIUS", "nevresim-nevresim-tkm-pamuk-tencel-arius"], ["NEVRESIM", "NEVRESIM TKM (POLY-COTTON-2) (MIRA) TRIPOLI-ORBITAL", "nevresim-nevresim-tkm-poly-cotton-2-mira-tripoli-orbital"], ["NEVRESIM", "NEVRESIM TKM (RANFORCE-3) (LUMI) SAWON-SUNLIGHT-TROSIA", "nevresim-nevresim-tkm-ranforce-3-lumi-sawon-sunlight-trosia"], ["NEVRESIM", "NEVRESIM TKM (SATEN)", "nevresim-nevresim-tkm-saten"], ["NEVRESIM", "NEVRESIM TKM (VENTRA SOFT)", "nevresim-nevresim-tkm-ventra-soft"], ["PIKE", "PIKE BOEMO", "pike-pike-boemo"], ["PIKE", "PIKE DAZZLE", "pike-pike-dazzle"], ["PIKE", "PIKE FARINA", "pike-pike-farina"], ["PIKE", "PIKE LORIS", "pike-pike-loris"], ["PIKE", "PIKE REMUS", "pike-pike-remus"], ["PIKE", "PIKE TKM (SOLVE)", "pike-pike-tkm-solve"], ["PIKE", "PIKE WAFFLE", "pike-pike-waffle"], ["SET", "BAMBOO SLEEP SET", "set-bamboo-sleep-set"], ["SET", "BIOSALT LAMBA HEDIYELI SET", "set-biosalt-lamba-hediyeli-set"], ["SET", "BLACKSAND SET", "set-blacksand-set"], ["SET", "BOHEMELA SET", "set-bohemela-set"], ["SET", "BORJEN HVZ SET", "set-borjen-hvz-set"], ["SET", "BORJEN SET", "set-borjen-set"], ["SET", "CAPPADOCIA NATURA SET", "set-cappadocia-natura-set"], ["SET", "CLIMA NATUREL PRIME HVZ SET", "set-clima-naturel-prime-hvz-set"], ["SET", "CLIMA NATUREL PRIME SET", "set-clima-naturel-prime-set"], ["SET", "CLIMEXTRA SET", "set-climextra-set"], ["SET", "COMFIZONE HVZ SET", "set-comfizone-hvz-set"], ["SET", "COMFIZONE SET", "set-comfizone-set"], ["SET", "COMFORT BALANCE-S SET", "set-comfort-balance-s-set"], ["SET", "COTTON MASTER HVZ SET", "set-cotton-master-hvz-set"], ["SET", "COTTON MASTER SET", "set-cotton-master-set"], ["SET", "DOZY SET", "set-dozy-set"], ["SET", "FORNEA-S SET", "set-fornea-s-set"], ["SET", "FRESH CELL PRIME SET", "set-fresh-cell-prime-set"], ["SET", "GOLDEN PRIME-S SET", "set-golden-prime-s-set"], ["SET", "KAPOK NATUREL SET", "set-kapok-naturel-set"], ["SET", "LATEX MASTER HVZ SET", "set-latex-master-hvz-set"], ["SET", "MAGNASAND THERAPY HVZ SET", "set-magnasand-therapy-hvz-set"], ["SET", "MAGNASAND THERAPY SET", "set-magnasand-therapy-set"], ["SET", "NIRVANA ZEN HVZ SET", "set-nirvana-zen-hvz-set"], ["SET", "NIRVANA ZEN SET", "set-nirvana-zen-set"], ["SET", "OVIEDO-S SET", "set-oviedo-s-set"], ["SET", "PINEDA-S SET", "set-pineda-s-set"], ["SET", "SERENITY SET", "set-serenity-set"], ["SET", "SILVER VOYAGE SET", "set-silver-voyage-set"], ["SET", "SLEEPURE SET", "set-sleepure-set"], ["SET", "THERM-ALL SET", "set-therm-all-set"], ["SET", "THERMO CONTROL BEYAZ/ANTRASIT SET", "set-thermo-control-beyaz-antrasit-set"], ["SET", "VANILLA DREAM HVZ LOOP SET", "set-vanilla-dream-hvz-loop-set"], ["SET", "VANILLA DREAM HVZ SOFT SET", "set-vanilla-dream-hvz-soft-set"], ["SET", "VISCOFRESH EXCLUSIVE SET", "set-viscofresh-exclusive-set"], ["UYKU SETI", "BOUFY UYKU SETI", "uyku-seti-boufy-uyku-seti"], ["UYKU SETI", "BOUFY UYKU SETI (100x200)", "uyku-seti-boufy-uyku-seti-100x200"], ["UYKU SETI", "BOUFY UYKU SETI (120x200)", "uyku-seti-boufy-uyku-seti-120x200"], ["UYKU SETI", "CAPPADOCIA NATURA 4 MEVSIM UYK SET", "uyku-seti-cappadocia-natura-4-mevsim-uyk-set"], ["UYKU SETI", "CAPPADOCIA NATURA 4 MEVSIM UYK SET BT", "uyku-seti-cappadocia-natura-4-mevsim-uyk-set-bt"], ["UYKU SETI", "CAPPADOCIA NATURA 4 MEVSIM UYK SET CK", "uyku-seti-cappadocia-natura-4-mevsim-uyk-set-ck"], ["UYKU SETI", "DOZY UYKU SETI", "uyku-seti-dozy-uyku-seti"], ["UYKU SETI", "DOZY UYKU SETI TK", "uyku-seti-dozy-uyku-seti-tk"], ["UYKU SETI", "ELARIN DOGAL UYKU PAKETI", "uyku-seti-elarin-dogal-uyku-paketi"], ["UYKU SETI", "ELARIN DOGAL UYKU PAKETI CK", "uyku-seti-elarin-dogal-uyku-paketi-ck"], ["UYKU SETI", "ELARIN DOĞAL UYKU PAKETİ BATTAL", "uyku-seti-elarin-dogal-uyku-paketi-battal"], ["UYKU SETI", "ELARIN DOĞAL UYKU PAKETİ TK", "uyku-seti-elarin-dogal-uyku-paketi-tk"], ["UYKU SETI", "PROVIS KONFOR SET (VISCO YASTIK 2 AD+ALEZ)", "uyku-seti-provis-konfor-set-visco-yastik-2-ad-alez"], ["UYKU SETI", "UYKU SETI MOGY SOFT", "uyku-seti-uyku-seti-mogy-soft"], ["UYKU SETI", "UYKU SETI MOGY SOFT BT", "uyku-seti-uyku-seti-mogy-soft-bt"], ["UYKU SETI", "UYKU SETI MOGY SOFT CK", "uyku-seti-uyku-seti-mogy-soft-ck"], ["YASTIK", "YASTIK (AIRSMART)", "yastik-yastik-airsmart"], ["YASTIK", "YASTIK (ANTI STRES)", "yastik-yastik-anti-stres"], ["YASTIK", "YASTIK (BAMBU)", "yastik-yastik-bambu"], ["YASTIK", "YASTIK (BIOSALT)", "yastik-yastik-biosalt"], ["YASTIK", "YASTIK (BLACKSAND)", "yastik-yastik-blacksand"], ["YASTIK", "YASTIK (BORJEN)", "yastik-yastik-borjen"], ["YASTIK", "YASTIK (CAPPADOCIA NATURA)", "yastik-yastik-cappadocia-natura"], ["YASTIK", "YASTIK (CLIMEXTRA)", "yastik-yastik-climextra"], ["YASTIK", "YASTIK (DOVIS)", "yastik-yastik-dovis"], ["YASTIK", "YASTIK (KAPOK)", "yastik-yastik-kapok"], ["YASTIK", "YASTIK (KAZ TUYU)", "yastik-yastik-kaz-tuyu"], ["YASTIK", "YASTIK (MAGNASAND THERAPY)", "yastik-yastik-magnasand-therapy"], ["YASTIK", "YASTIK (MAYA GOLD)", "yastik-yastik-maya-gold"], ["YASTIK", "YASTIK (MICROFIBER)", "yastik-yastik-microfiber"], ["YASTIK", "YASTIK (MORBIDO)", "yastik-yastik-morbido"], ["YASTIK", "YASTIK (NORA)", "yastik-yastik-nora"], ["YASTIK", "YASTIK (PAMUK)", "yastik-yastik-pamuk"], ["YASTIK", "YASTIK (PROFERA MICROFIBER)", "yastik-yastik-profera-microfiber"], ["YASTIK", "YASTIK (ROOZY)", "yastik-yastik-roozy"], ["YASTIK", "YASTIK (SLEEPGEL)", "yastik-yastik-sleepgel"], ["YASTIK", "YASTIK (VISCOBALANCE)", "yastik-yastik-viscobalance"], ["YASTIK", "YASTIK (VISCOLORA)", "yastik-yastik-viscolora"], ["YASTIK", "YASTIK (VISCOVERA)", "yastik-yastik-viscovera"], ["YASTIK", "YASTIK (YUN)", "yastik-yastik-yun"], ["YASTIK KILIFI", "YASTIK KILIFI PAMUK 2LI", "yastik-kilifi-yastik-kilifi-pamuk-2li"], ["YASTIK KILIFI", "YASTIK KILIFI PAMUK BAGCIKLI 2LI", "yastik-kilifi-yastik-kilifi-pamuk-bagcikli-2li"], ["YASTIK KILIFI", "YASTIK KILIFI PAMUK OXFORD 2LI", "yastik-kilifi-yastik-kilifi-pamuk-oxford-2li"], ["YATAK", "BAMBOO SLEEP", "yatak-bamboo-sleep"], ["YATAK", "BIOSALT - LAMBA HEDIYELI", "yatak-biosalt-lamba-hediyeli"], ["YATAK", "BLACKSAND", "yatak-blacksand"], ["YATAK", "BOHEMELA", "yatak-bohemela"], ["YATAK", "BORJEN", "yatak-borjen"], ["YATAK", "CAPPADOCIA NATURA", "yatak-cappadocia-natura"], ["YATAK", "CLIMA NATUREL", "yatak-clima-naturel"], ["YATAK", "CLIMEXTRA", "yatak-climextra"], ["YATAK", "COMFIZONE", "yatak-comfizone"], ["YATAK", "COMFORT BALANCE", "yatak-comfort-balance"], ["YATAK", "COTTON MASTER", "yatak-cotton-master"], ["YATAK", "DOZY", "yatak-dozy"], ["YATAK", "FORNEA", "yatak-fornea"], ["YATAK", "FRESH CELL PRIME", "yatak-fresh-cell-prime"], ["YATAK", "GOLDEN", "yatak-golden"], ["YATAK", "KAPOK NATUREL", "yatak-kapok-naturel"], ["YATAK", "KATLANIR YATAK VE SOMYA", "yatak-katlanir-yatak-ve-somya"], ["YATAK", "LATEX MASTER", "yatak-latex-master"], ["YATAK", "MAGNASAND THERAPY", "yatak-magnasand-therapy"], ["YATAK", "NIRVANA ZEN", "yatak-nirvana-zen"], ["YATAK", "OVIEDO", "yatak-oviedo"], ["YATAK", "PINEDA", "yatak-pineda"], ["YATAK", "SERENITY", "yatak-serenity"], ["YATAK", "SILVER VOYAGE", "yatak-silver-voyage"], ["YATAK", "SLEEPURE", "yatak-sleepure"], ["YATAK", "THERM-ALL", "yatak-therm-all"], ["YATAK", "THERMO CONTROL BEYAZ/ANTRASIT", "yatak-thermo-control-beyaz-antrasit"], ["YATAK", "VANILLA DREAM", "yatak-vanilla-dream"], ["YATAK", "VISCOFRESH EXCLUSIVE", "yatak-viscofresh-exclusive"], ["YATAK ORTUSU", "YATAK ORTUSU SETI TIVANA", "yatak-ortusu-yatak-ortusu-seti-tivana"], ["YATAK ORTUSU", "YATAK ORTUSU SETI TIVANA CK", "yatak-ortusu-yatak-ortusu-seti-tivana-ck"], ["YATAK ORTUSU", "YATAK ORTUSU SETI VELLORA", "yatak-ortusu-yatak-ortusu-seti-vellora"], ["YATAK ORTUSU", "YATAK ORTUSU SETI VELLORA CK", "yatak-ortusu-yatak-ortusu-seti-vellora-ck"], ["YATAK ORTUSU", "YATAK ORTUSU SETI VELLORA TK", "yatak-ortusu-yatak-ortusu-seti-vellora-tk"], ["YATAK ORTUSU", "YATAK ORTUSU SETI VELLUTI", "yatak-ortusu-yatak-ortusu-seti-velluti"], ["YATAK ORTUSU", "YATAK ORTUSU SETI VELLUTI CK", "yatak-ortusu-yatak-ortusu-seti-velluti-ck"], ["YATAK ORTUSU", "YATAK ORTUSU SETI VELLUTI TK", "yatak-ortusu-yatak-ortusu-seti-velluti-tk"], ["YATAK ORTUSU", "YATAK ORTUSU SETI VIVORA", "yatak-ortusu-yatak-ortusu-seti-vivora"], ["YATAK ORTUSU", "YATAK ORTUSU SETI VIVORA CK", "yatak-ortusu-yatak-ortusu-seti-vivora-ck"], ["YATAK PEDI", "LATEX TOPPER", "yatak-pedi-latex-topper"], ["YATAK PEDI", "VISCO TOPPER", "yatak-pedi-visco-topper"], ["YORGAN", "UYKU SETI 4 MEVSIM KILIS", "yorgan-uyku-seti-4-mevsim-kilis"], ["YORGAN", "YORGAN (ANTI STRES)", "yorgan-yorgan-anti-stres"], ["YORGAN", "YORGAN (BAMBU)", "yorgan-yorgan-bambu"], ["YORGAN", "YORGAN (KAPOK)", "yorgan-yorgan-kapok"], ["YORGAN", "YORGAN (MICROFIBER)", "yorgan-yorgan-microfiber"], ["YORGAN", "YORGAN (MICROLINE CIZGILI)", "yorgan-yorgan-microline-cizgili"], ["YORGAN", "YORGAN (PAMUK)", "yorgan-yorgan-pamuk"], ["YORGAN", "YORGAN (PROFERA MICROFIBER)", "yorgan-yorgan-profera-microfiber"], ["YORGAN", "YORGAN (YUN)", "yorgan-yorgan-yun"], ["YORGAN", "YORGAN SET DOWNY (YORGAN+YASTIK KILIFI) CK (SOMON-MAVI-ANTRASIT-EKRU)", "yorgan-yorgan-set-downy-yorgan-yastik-kilifi-ck-somon-mavi-antrasit-ekru"], ["YORGAN", "YORGAN SET KILIS", "yorgan-yorgan-set-kilis"], ["YORGAN", "YORGAN SET MARIS (YOR+NEVRSM+Y.KILIFI)", "yorgan-yorgan-set-maris-yor-nevrsm-y-kilifi"], ["YORGAN", "YORGAN SET SLEEPSOFT (YORGAN+YASTIK KILIFI)", "yorgan-yorgan-set-sleepsoft-yorgan-yastik-kilifi"]]''')

if __name__ == "__main__":
    main()
