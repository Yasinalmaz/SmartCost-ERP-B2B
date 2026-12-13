"""Yatak / baza / başlık / set / yatak pedi kayıtlarını malzeme_bilgisi.json'a ekler.

Yapı bilgisi: SmartCost bileşen reçetesi (urun_bilesenleri.csv – segment bazlı TAHMİNİ reçete) + ürün adındaki
ipuçları (bamboo, thermo, kapok, visco, lateks, havuzlu...). Üretici teknik föyüyle doğrulanmalıdır.
"""
import csv
import json
import sys

KB = sys.argv[1]
URUNLER = sys.argv[2]
kb = json.load(open(KB, encoding="utf-8"))
kb["urunler"] = [u for u in kb["urunler"] if u["kategori"] not in ("YATAK", "BAZA", "BASLIK", "SET", "YATAK PEDI")]
kb["kaynak_yatak"] = ("Yatak/baza/başlık yapı bilgileri SmartCost bileşen reçetesinden (segment bazlı tahmin) ve ürün adından "
                      "türetilmiştir; kesin yapı için üretici teknik föyü doğrulanmalıdır.")

modeller = {}
for r in csv.DictReader(open(URUNLER, encoding="utf-8")):
    if r["kategori"] in ("YATAK", "BAZA", "BASLIK", "SET", "YATAK PEDI"):
        modeller.setdefault((r["kategori"], r["model"]), r)

BONEL = {"FORNEA", "PINEDA", "OVIEDO", "GOLDEN", "COMFORT BALANCE", "DOZY", "SILVER VOYAGE", "BAMBOO SLEEP",
         "THERMO CONTROL BEYAZ/ANTRASIT", "FRESH CELL PRIME"}
VISCO = {"BORJEN", "MAGNASAND THERAPY", "NIRVANA ZEN", "COTTON MASTER", "BIOSALT - LAMBA HEDIYELI", "VANILLA DREAM",
         "VISCOFRESH EXCLUSIVE", "COMFIZONE", "LATEX MASTER", "BIOSALT"}
# isimden çıkarılan işlevsel özellikler (aile adına göre; yatak, baza, başlık ve sette ortak)
ISIM = [
    ("BAMBOO", ["antibakteriyel", "nem_ceker", "serin"], "bambu katkılı yüzey: antibakteriyel, nem çeker"),
    ("THERMO", ["isi_dengeleyici", "terletmez"], "ısı düzenleyici (termo) kumaş"),
    ("CLIMEXTRA", ["isi_dengeleyici", "terletmez", "serin"], "ısı düzenleyici yüzey, terletmez"),
    ("THERM-ALL", ["isi_dengeleyici"], "ısı dengeleyici yüzey"),
    ("CLIMA", ["isi_dengeleyici", "dogal"], "doğal ve ısı dengeleyici yüzey"),
    ("FRESH", ["nefes_alir", "serin"], "hava kanallı, nefes alan yapı"),
    ("KAPOK", ["dogal", "alerji_dostu"], "kapok lifi: doğal, alerjiye dost"),
    ("NATURA", ["dogal", "alerji_dostu"], "doğal içerikli yüzey"),
    ("COTTON", ["dogal", "nefes_alir"], "pamuk ağırlıklı yüzey"),
    ("SILVER", ["antibakteriyel", "hijyen"], "gümüş iyonlu (antibakteriyel) yüzey"),
    ("BLACKSAND", ["terapi", "isi_dengeleyici"], "volkanik kum mineralli yüzey"),
    ("BIOSALT", ["terapi", "nem_ceker"], "tuz mineralli yüzey"),
    ("MAGNASAND", ["terapi"], "mineral/manyetik terapi yüzeyi"),
    ("BORJEN", ["antibakteriyel", "hijyen", "terapi"], "bor mineralli, antibakteriyel yüzey"),
    ("SERENITY", ["rahatlatici"], "rahatlatıcı konfor serisi"),
    ("NIRVANA", ["rahatlatici"], "rahatlatıcı konfor serisi"),
    ("VISCOFRESH", ["serin"], "serin tutan visco serisi"),
    ("GOLDEN", ["otel_tipi", "dayanikli"], "yoğun kullanıma uygun (otel tipi)"),
    ("DOZY", ["genc_odasi"], "küçük ebatlar: genç/çocuk odası"),
    ("LATEX", ["lateks", "nefes_alir", "esnek"], "lateks konfor katmanı"),
]
RENKLER = ["#4B5563", "#B8A58C", "#9CA3AF", "#D6CFC4", "#6B7280", "#8B7E74", "#CBB89D", "#374151"]


def aile_bul(model: str) -> str:
    a = model.replace(" HAVUZLU BAZA", "").replace(" HVZ SOFT BAZA", "").replace(" HVZ LOOP BAZA", "")
    for e in [" BAZA CIFT PARCA", " HVZ SOFT SET", " HVZ LOOP SET", " HVZ SET", "-S BAZA", " BAZA", "-S SET", " SET",
              " BASLIK", " 2022"]:
        a = a.replace(e, "")
    a = a.replace(" - LAMBA HEDIYELI", "").replace(" LAMBA HEDIYELI", "").replace(" PRIME", "") if "FRESH" not in a else a
    a = a.strip()
    return a[:-2] if a.endswith("-S") else a


def isim_ozellik(model: str):
    et, ac = [], []
    for k, e, a in ISIM:
        if k in model:
            et += [x for x in e if x not in et]
            ac.append(a)
    return et, ac


def renk(aile: str) -> str:
    if "ANTRASIT" in aile:
        return "#374151"
    return RENKLER[sum(map(ord, aile)) % len(RENKLER)]


def baslik_ad(s: str) -> str:
    t = s.title().replace("Hvz", "HVZ")
    for a, b in [("Baslik", "Başlık"), ("Cift Parca", "Çift Parça"), ("Kapali", "Kapalı")]:
        t = t.replace(a, b)
    return t


# ---- model bazlı yapı (üstten alta katmanlar). Segment reçetesi + ürün adı/fiyat seviyesine göre TEMSİLİ yapı.
KE = ("Keçe", 1, "#9CA3AF")
def _alt(kumas):          # çift taraflı modellerde alt yüz üst yüzle aynı kumaş
    return [KE, ] , kumas
SPEC = {
 # model: (yüzey kumaşı adı, yüzey rengi, [konfor katmanları (ad, cm, renk)], (yay adı, cm, renk), sertlik, alt yüz (None=aynı, "tek"=tek taraflı, (ad,renk)), ek etiketler)
 "FORNEA": ("Örme jakar kumaş", "#EDE9DF", [], ("Bonel yay", 16, "#94A3B8"), "Sert", None, ["sert"]),
 "PINEDA": ("Örme jakar kumaş", "#EEE7DA", [("Standart sünger", 2, "#FDE68A")], ("Bonel yay", 15, "#94A3B8"), "Sert", None, ["sert"]),
 "OVIEDO": ("Örme jakar kumaş", "#E7E5E4", [("Ortopedik sert sünger", 3, "#FDBA74")], ("Bonel yay", 15, "#94A3B8"), "Sert (ortopedik)", None, ["sert", "ortopedik"]),
 "GOLDEN": ("Dayanıklı jakar kumaş", "#F1E3C6", [("Sert destek süngeri", 3, "#FB923C")], ("Güçlendirilmiş bonel yay", 16, "#78716C"), "Sert", None, ["sert", "otel_tipi", "dayanikli"]),
 "COMFORT BALANCE": ("Örme jakar kumaş", "#E9E4F0", [("HR sünger", 3, "#FCD34D")], ("Bonel yay", 15, "#94A3B8"), "Orta-sert", None, ["orta_sert"]),
 "DOZY": ("Yumuşak örme kumaş", "#FCE7F3", [("Standart sünger", 2, "#FDE68A")], ("Bonel yay", 13, "#94A3B8"), "Orta-sert", None, ["orta_sert", "genc_odasi"]),
 "SILVER VOYAGE": ("Gümüş iyonlu kumaş", "#D1D5DB", [("Konfor süngeri", 3, "#FDE68A")], ("Bonel yay", 15, "#94A3B8"), "Orta-sert", None, ["orta_sert", "antibakteriyel"]),
 "BAMBOO SLEEP": ("Bambu katkılı kumaş", "#DCFCE7", [("Bambu elyaf vatka", 2, "#BBF7D0"), ("HR sünger", 3, "#FCD34D")], ("Bonel yay", 15, "#94A3B8"), "Orta-sert", None, ["orta_sert", "antibakteriyel", "serin"]),
 "THERMO CONTROL BEYAZ/ANTRASIT": ("Termo kumaş (beyaz yüz: yaz)", "#F8FAFC", [("HR sünger", 3, "#FCD34D")], ("Bonel yay", 15, "#94A3B8"), "Orta-sert", ("Termo kumaş (antrasit yüz: kış)", "#374151"), ["orta_sert", "isi_dengeleyici", "dort_mevsim"]),
 "FRESH CELL PRIME": ("Hava kanallı kumaş", "#E0F2FE", [("Delikli (hava kanallı) sünger", 4, "#A7F3D0")], ("Bonel yay", 15, "#94A3B8"), "Orta-sert", None, ["orta_sert", "nefes_alir", "serin"]),
 "KATLANIR YATAK VE SOMYA": ("Örme kumaş", "#E5E7EB", [("Yüksek dansiteli sünger", 12, "#FCD34D")], ("Metal somya", 6, "#6B7280"), "Orta-sert", "tek", ["orta_sert"]),
 "SLEEPURE": ("Örme jakar kumaş", "#EDE9FE", [("HR sünger", 3, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta-sert", None, ["orta_sert"]),
 "KAPOK NATUREL": ("Kapok elyaflı doğal kumaş", "#FBF3DB", [("Kapok elyaf katmanı", 3, "#FEF3C7"), ("HR sünger", 3, "#FCD34D")], ("Paket yay", 15, "#64748B"), "Orta", None, ["orta_sert", "dogal", "alerji_dostu"]),
 "CLIMEXTRA": ("PCM ısı düzenleyici kumaş", "#DBEAFE", [("Jel sünger", 3, "#93C5FD"), ("HR sünger", 2, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta", None, ["orta_sert", "serin", "isi_dengeleyici", "terletmez"]),
 "THERM-ALL": ("Termo kumaş", "#E0E7FF", [("HR sünger", 4, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta-sert", None, ["orta_sert", "isi_dengeleyici"]),
 "CLIMA NATUREL": ("Pamuk-yün doğal kumaş", "#F5F5DC", [("Yün vatka", 2, "#FAFAF0"), ("HR sünger", 3, "#FCD34D")], ("Paket yay", 15, "#64748B"), "Orta", None, ["orta_sert", "dogal", "isi_dengeleyici"]),
 "BOHEMELA": ("Desenli jakar kumaş", "#F3E8FF", [("HR sünger", 4, "#FCD34D"), ("Konfor süngeri", 2, "#FDE68A")], ("Paket yay", 16, "#64748B"), "Orta", None, ["orta_sert"]),
 "BLACKSAND": ("Volkanik kum mineralli kumaş", "#3F3F46", [("HR sünger", 4, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta-sert", None, ["orta_sert", "terapi"]),
 "SERENITY": ("Yumuşak dokulu kumaş", "#FDE2E4", [("Yumuşak konfor süngeri", 4, "#FBCFE8")], ("Paket yay", 16, "#64748B"), "Orta-yumuşak", None, ["yumusak", "rahatlatici"]),
 "CAPPADOCIA NATURA": ("Doğal kil katkılı kumaş", "#E7D3BE", [("Doğal lateks", 3, "#FEF08A"), ("HR sünger", 3, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta", None, ["orta_sert", "dogal", "lateks"]),
 "BORJEN": ("Bor mineralli kumaş", "#E8E4F3", [("Visco", 4, "#C4B5FD"), ("HR sünger", 3, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta-yumuşak", None, ["yumusak", "visco", "antibakteriyel"]),
 "MAGNASAND THERAPY": ("Manyetik mineralli kumaş", "#D9D3E8", [("Visco", 5, "#A78BFA"), ("HR sünger", 3, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta-yumuşak", None, ["yumusak", "visco", "terapi", "ortopedik"]),
 "NIRVANA ZEN": ("Yumuşak örme kumaş", "#ECFDF5", [("Visco", 3, "#C4B5FD"), ("Yumuşak konfor süngeri", 3, "#FBCFE8")], ("Paket yay", 16, "#64748B"), "Yumuşak", None, ["yumusak", "visco", "rahatlatici"]),
 "COTTON MASTER": ("Organik pamuk kumaş", "#FFFBEB", [("Pamuk vatka", 2, "#FEF9C3"), ("Visco", 3, "#C4B5FD"), ("HR sünger", 3, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta", None, ["orta_sert", "visco", "dogal", "nefes_alir"]),
 "BIOSALT": ("Tuz mineralli kumaş", "#F1EEE9", [("Visco", 4, "#C4B5FD"), ("HR sünger", 4, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta-yumuşak", None, ["yumusak", "visco", "terapi", "nem_ceker"]),
 "VANILLA DREAM": ("Kaşmir dokulu soft kumaş", "#FDF2F8", [("Pillow-top yastık katmanı", 5, "#FCE7F3"), ("Visco", 4, "#C4B5FD"), ("HR sünger", 3, "#FCD34D"), ("Mikro paket yay", 3, "#A1A1AA")], ("Paket yay", 15, "#64748B"), "Yumuşak", "tek", ["yumusak", "visco", "premium"]),
 "VISCOFRESH EXCLUSIVE": ("Serin Tencel kumaş", "#CFFAFE", [("Jel visco", 5, "#93C5FD"), ("HR sünger", 3, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta-yumuşak", None, ["yumusak", "visco", "serin", "terletmez"]),
 "COMFIZONE": ("Örme jakar kumaş", "#E0F2FE", [("Visco", 4, "#C4B5FD"), ("HR sünger", 3, "#FCD34D"), ("Mikro paket yay", 3, "#A1A1AA")], ("7 bölgeli paket yay", 16, "#475569"), "Orta (bölgesel destek)", "tek", ["orta_sert", "visco", "ortopedik"]),
 "LATEX MASTER": ("Lateks uyumlu örme kumaş", "#FEFCE8", [("Doğal lateks", 6, "#FEF08A"), ("HR sünger", 3, "#FCD34D")], ("Paket yay", 16, "#64748B"), "Orta (esnek)", None, ["lateks", "esnek", "nefes_alir", "ortopedik"]),
}


def ozel_yapi(aile):
    """Model bazlı katmanlar (üstten alta), kumaş, iç yapı metni, sertlik ve etiketler."""
    sp = SPEC.get(aile)
    if not sp:
        return None
    kumas, renk, konfor, yay, sertlik, alt, ek = sp
    ust = [(f"{kumas} + kapitone", 3, renk)]
    if alt == "tek":
        alt_k = [("Alt kumaş (tek taraflı)", 1, "#9CA3AF")]
    elif isinstance(alt, tuple):
        alt_k = [KE, (f"{alt[0]} + kapitone", 3, alt[1])]
    else:
        alt_k = [KE, (f"{kumas} + kapitone", 3, renk)]
    if aile == "KATLANIR YATAK VE SOMYA":
        katman = [(f"{kumas}", 2, renk), konfor[0], (f"{kumas}", 2, renk), (yay[0], yay[1], yay[2])]
    else:
        katman = ust + konfor + [KE, yay] + alt_k
    dolgu = " + ".join(f"{a} {c} cm" for a, c, _ in konfor + [yay])
    return {"katman": katman, "kumas": kumas + (" (çift taraflı)" if alt is None else
                                                  " / " + alt[0] if isinstance(alt, tuple) else " (tek taraflı)"),
            "dolgu": dolgu, "sertlik": sertlik, "ek": ek, "tek": alt == "tek"}

eklenen = []
segment = {}
for r in csv.DictReader(open("/mnt/user-data/outputs/bilesen_veri_seti/urun_maliyetleri.csv", encoding="utf-8-sig")):
    segment[(r["kategori"], r["seri"])] = r["segment"]

for (kat, model), r in modeller.items():
    aile = aile_bul(model)
    et, ac = isim_ozellik(model)
    seg = segment.get((kat, model), "Orta")
    seg_et = {"Ekonomik": ["ekonomik"], "Üst": ["premium"]}.get(seg, [])
    d = {"kategori": kat, "model": model, "aile": aile, "segment": seg}
    if kat == "YATAK":
        ad = baslik_ad(aile.replace("BIOSALT - LAMBA HEDIYELI", "BIOSALT")) + " Yatak"
        if model == "KATLANIR YATAK VE SOMYA":
            ad = "Katlanır Yatak ve Somya"
        if aile in BONEL:
            yapi = "bonel"
            d.update(kumas="Örme jakar yüzey kumaşı (çift taraflı)",
                     dolgu="Bonel yay ünitesi + yay üstü/altı keçe + 2 cm kapitone sünger",
                     alt_katman="8 cm sert sünger kenar desteği; çift taraflı kullanım",
                     ozellikler="Sert/orta-sert, sağlam ve dayanıklı yapı; ekonomik")
            et = ["sert", "orta_sert", "dayanikli", "cift_tarafli", "yay_bonel"] + et
            katman = [("Kumaş + kapitone", 3, "#EDE9DF"), ("Keçe", 1, "#9CA3AF"), ("Bonel yay", 16, "#94A3B8"),
                      ("Keçe", 1, "#9CA3AF"), ("Kumaş + kapitone", 3, "#EDE9DF")]
        elif aile in VISCO:
            yapi = "visco"
            konfor = ("Lateks 4 cm", "#FDE68A") if "LATEX" in aile else ("Visco 4 cm", "#C4B5FD")
            d.update(kumas="Fonksiyonel yüzey kumaşı (çift taraflı)",
                     dolgu=f"Paket (cep) yay + 3 cm HR sünger + {konfor[0].lower()} konfor katmanı",
                     alt_katman="8 cm sert sünger kenar desteği",
                     ozellikler="Orta-yumuşak; vücudu saran ortopedik konfor, eşin hareketini hissettirmez")
            et = ["ortopedik", "yumusak", "visco" if "LATEX" not in aile else "lateks", "hareket_izolasyonu",
                  "vucuda_uyum", "yay_paket"] + et
            katman = [("Kumaş + kapitone", 3, "#E0F2FE"), (konfor[0].split()[0], 4, konfor[1]), ("HR sünger", 3, "#FCD34D"),
                      ("Keçe", 1, "#9CA3AF"), ("Paket yay", 13, "#64748B"), ("Keçe", 1, "#9CA3AF"),
                      ("Kumaş + kapitone", 3, "#E0F2FE")]
        else:
            yapi = "paket"
            d.update(kumas="Örme jakar yüzey kumaşı (çift taraflı)",
                     dolgu="Paket (cep) yay + 3 cm HR (yüksek esneklikli) konfor süngeri",
                     alt_katman="8 cm sert sünger kenar desteği",
                     ozellikler="Orta-sert; her yay ayrı çalışır, vücuda uyum sağlar ve eşin hareketini azaltır")
            et = ["orta_sert", "hareket_izolasyonu", "vucuda_uyum", "yay_paket"] + et
            katman = [("Kumaş + kapitone", 3, "#EDE9DF"), ("HR sünger", 3, "#FCD34D"), ("Keçe", 1, "#9CA3AF"),
                      ("Paket yay", 15, "#64748B"), ("Keçe", 1, "#9CA3AF"), ("Kumaş + kapitone", 3, "#EDE9DF")]
        oy = ozel_yapi(aile if aile != "BIOSALT - LAMBA HEDIYELI" else "BIOSALT")
        if oy:
            katman = oy["katman"]
            h = sum(k[1] for k in katman)
            temel = {"bonel": "Sağlam bonel yay gövdesi, dayanıklı ve ekonomik",
                     "paket": "Her yay ayrı çalışır; vücuda uyum sağlar, eşin hareketini azaltır",
                     "visco": "Visco/lateks konfor katmanı vücudu sarar; ortopedik destek, hareket yalıtımı"}[yapi]
            d.update(kumas=oy["kumas"], dolgu=oy["dolgu"],
                     alt_katman=f"Toplam yükseklik {h} cm; 8 cm sert sünger kenar desteği" +
                                ("; tek taraflı kullanım" if oy["tek"] else "; çift taraflı kullanım"),
                     ozellikler=f"Sertlik: {oy['sertlik']}. {temel}")
            et = [e for e in et if e not in ("sert", "orta_sert", "yumusak", "ortopedik", "visco", "lateks")] + oy["ek"]
            if aile == "KATLANIR YATAK VE SOMYA":
                et = [e for e in et if e not in ("yay_paket", "hareket_izolasyonu", "vucuda_uyum")]
                d["ozellikler"] = f"Sertlik: {oy['sertlik']}. Katlanabilir metal somya üzerinde süngerli yatak; misafir ve dar alanlar için"
            elif yapi != "bonel" and "hareket_izolasyonu" not in et:
                et.append("hareket_izolasyonu")
            if not oy["tek"] and "cift_tarafli" not in et:
                et.append("cift_tarafli")
        d["onizleme"] = {"tur": "yatak", "yukseklik": sum(k[1] for k in katman), "renk": katman[0][2],
                         "katmanlar": [{"ad": a, "cm": c, "renk": rk} for a, c, rk in katman], "yapi": yapi}
    elif kat == "BAZA":
        ad = baslik_ad(model).replace(" Baza", " Baza")
        havuz = "HAVUZ" in model or "HVZ" in model
        et = ["depolama"] if havuz else []
        if "CIFT PARCA" in model:
            et.append("iki_parca")
        if model == "KAPALI BAZA":
            et.append("kapali")
        et += [e for e in isim_ozellik(model)[0] if e in ("otel_tipi", "dayanikli", "genc_odasi")]
        d.update(kumas="Döşemelik kumaş (kadife/keten görünümlü)",
                 dolgu="Ahşap/MDF karkas" + (", amortisörlü kaldırma kapağı + geniş depolama havuzu" if havuz else ", kapalı gövde"),
                 alt_katman="Plastik/ahşap ayak ve köşe koruma" + ("; iki parça (dar merdiven/asansör için)" if "CIFT PARCA" in model else ""),
                 ozellikler=("Havuzlu: altı eşya saklama alanı" if havuz else "Sağlam taban, yatağı doğru yükseklikte taşır") +
                            (f"; {aile.title()} yatağıyla aynı seri" if aile not in ("KAPALI", "HAVUZLU") else ""))
        d["onizleme"] = {"tur": "baza", "yukseklik": 38, "renk": renk(aile), "havuzlu": havuz}
    elif kat == "BASLIK":
        ad = baslik_ad(model.replace(" 2022", ""))
        et = ["dekoratif", "yumusak"] + [e for e in isim_ozellik(model)[0] if e in ("genc_odasi",)]
        d.update(kumas="Döşemelik kumaş (kadife/keten görünümlü)", dolgu="18 mm MDF gövde + 4 cm sünger + elyaf vatka",
                 alt_katman="Duvar/baza bağlantı aparatı", ozellikler=f"Dolgulu, yaslanmaya uygun yüzey; {aile.title()} serisiyle uyumlu")
        d["onizleme"] = {"tur": "baslik", "yukseklik": 120, "renk": renk(aile)}
    elif kat == "SET":
        ad = baslik_ad(model.replace(" LAMBA HEDIYELI", "")) + " (yatak + baza + başlık)"
        havuz = "HVZ" in model
        y_aile = aile
        et = ["takim", "komple_set"] + (["depolama"] if havuz else []) + et
        if y_aile in BONEL:
            et += ["sert", "orta_sert", "dayanikli"]
            ic = "bonel yaylı yatak"
        elif y_aile in VISCO or "VANILLA" in y_aile or "LATEX" in y_aile:
            et += ["ortopedik", "yumusak", "hareket_izolasyonu"]
            ic = "paket yay + visco/lateks konforlu yatak"
        else:
            et += ["orta_sert", "hareket_izolasyonu"]
            ic = "paket yaylı yatak"
        d.update(kumas="Yatak: jakar/fonksiyonel kumaş; baza ve başlık: döşemelik kumaş",
                 dolgu=f"{ic} + {'havuzlu (depolamalı) baza' if havuz else 'baza'} + dolgulu başlık",
                 alt_katman="Aynı seriden üç parça", ozellikler="Yatak, baza ve başlık tek seferde; renk ve ölçü uyumu hazır")
        d["onizleme"] = {"tur": "set", "yukseklik": 26, "renk": renk(y_aile), "havuzlu": havuz}
    else:  # YATAK PEDI
        lat = "LATEX" in model
        ad = "Lateks Yatak Pedi (Topper)" if lat else "Visco Yatak Pedi (Topper)"
        et = (["lateks", "esnek", "nefes_alir", "yumusak"] if lat else ["visco", "ortopedik", "yumusak", "vucuda_uyum"])
        d.update(kumas="Fermuarlı, yıkanabilir örme kılıf", dolgu="Lateks katman" if lat else "Visco (hafızalı) sünger",
                 alt_katman="Köşe lastikleri", ozellikler="Mevcut yatağın üstüne serilir; sert yatağı yumuşatır, konforu artırır")
        d["onizleme"] = {"tur": "ped", "yukseklik": 5, "renk": "#FDE68A" if lat else "#C4B5FD"}
    seen = []
    for e in et + seg_et:
        if e not in seen:
            seen.append(e)
    d["etiketler"] = seen
    if ac and kat in ("YATAK", "SET"):
        d["ozellikler"] += "; " + "; ".join(ac)
    d["ad"] = ad
    eklenen.append(d)

kb["urunler"] += eklenen
json.dump(kb, open(KB, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(eklenen), "kayıt eklendi; toplam", len(kb["urunler"]))
for d in eklenen[:3] + eklenen[-3:]:
    print(d["kategori"], d["ad"], d["etiketler"])
