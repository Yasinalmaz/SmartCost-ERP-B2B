"""Her ürün modeline ayrı tanım: baza/başlık/set için kumaş-renk-stil, tekstil ürünleri için 3B görünüm tarifi.

kb_olustur.py (tekstil, PDF) ve kb_yatak.py (yatak grubu) çıktısı olan malzeme_bilgisi.json'u zenginleştirir.
Baza/başlık kumaş, renk ve stil bilgileri katalog serisine göre TEMSİLİ olarak atanmıştır (üretici kataloğuyla doğrulanmalı).
"""
import json
import sys

KB = sys.argv[1]
kb = json.load(open(KB, encoding="utf-8"))

# aile: (kumaş, renk adı, renk, başlık stili, başlık yüksekliği cm, baza ayağı, baza yüksekliği cm, biye)
AILE = {
    "FORNEA": ("Keten görünümlü döşemelik", "Bej", "#C8B79E", "duz", 110, "plastik", 30, False),
    "PINEDA": ("Keten görünümlü döşemelik", "Gri", "#9CA3AF", "yatay_serit", 115, "plastik", 30, False),
    "OVIEDO": ("Şönil kumaş", "Antrasit", "#4B5563", "dikey_serit", 115, "ahsap", 32, False),
    "GOLDEN": ("Dayanıklı döşemelik (otel tipi)", "Kahve", "#7C5E46", "cerceveli", 115, "ahsap", 33, False),
    "COMFORT BALANCE": ("Kadife", "Lacivert", "#1E3A5F", "dikey_serit", 120, "metal", 33, False),
    "DOZY": ("Pamuklu döşemelik", "Pudra", "#E3BDBD", "yuvarlak", 105, "ahsap", 28, False),
    "THERM-ALL": ("Keten görünümlü döşemelik", "Taş gri", "#A8A29E", "panel3", 120, "metal", 34, False),
    "BOHEMELA": ("Bukle kumaş", "Krem", "#E8DFCC", "kanatli", 125, "ahsap", 34, True),
    "FRESH CELL PRIME": ("Hava dokulu kumaş", "Açık gri", "#CBD0D8", "yatay_serit", 120, "metal", 33, False),
    "SERENITY": ("Kadife", "Gül kurusu", "#B98389", "kapitone", 125, "ahsap", 34, True),
    "SILVER VOYAGE": ("Gümüş tonlu kadife", "Gümüş", "#BFC4CC", "dikey_serit", 120, "metal", 33, False),
    "SLEEPURE": ("Keten görünümlü döşemelik", "Vizon", "#A89A8A", "panel3", 120, "ahsap", 34, False),
    "COTTON MASTER": ("Pamuk dokulu döşemelik", "Ekru", "#EAE2CF", "cerceveli", 125, "ahsap", 35, True),
    "CLIMEXTRA": ("Şönil kumaş", "Petrol mavisi", "#2F5D6B", "yatay_serit", 125, "metal", 35, False),
    "THERMO CONTROL BEYAZ/ANTRASIT": ("Kadife", "Antrasit", "#374151", "dikey_serit", 125, "metal", 35, True),
    "CLIMA NATUREL": ("Keten", "Doğal bej", "#D6C7AE", "cerceveli", 125, "ahsap", 35, False),
    "NIRVANA ZEN": ("Kadife", "Adaçayı yeşili", "#8DA78E", "kanatli", 125, "ahsap", 35, True),
    "MAGNASAND THERAPY": ("Nubuk deri görünümlü", "Mürdüm", "#5B3A55", "kapitone", 130, "metal", 36, True),
    "KAPOK NATUREL": ("Organik pamuk döşemelik", "Kum", "#E0D2B4", "panel3", 125, "ahsap", 35, False),
    "BAMBOO SLEEP": ("Bambu dokulu kumaş", "Yeşil-gri", "#A3B19B", "dikey_serit", 125, "ahsap", 35, False),
    "VISCOFRESH EXCLUSIVE": ("Kadife", "Buz mavisi", "#A9C4D6", "kanatli", 130, "metal", 36, True),
    "BORJEN": ("Şönil kumaş", "Lavanta", "#9C8DB5", "kapitone", 130, "metal", 36, True),
    "BLACKSAND": ("Deri görünümlü döşemelik", "Siyah", "#1F2937", "yatay_serit", 130, "metal", 36, True),
    "CAPPADOCIA NATURA": ("Keten", "Toprak", "#B07D5B", "cerceveli", 130, "ahsap", 36, False),
    "BIOSALT": ("Bukle kumaş", "Tuz beyazı", "#F1EEE8", "kapitone", 135, "ahsap", 36, True),
    "VANILLA DREAM": ("Kadife", "Vanilya", "#F0E2C3", "kanatli", 140, "gizli", 38, True),
    "COMFIZONE": ("Kadife", "Gece mavisi", "#1E2A4A", "kapitone", 140, "gizli", 38, True),
    "LATEX MASTER": ("Nubuk deri görünümlü", "Konyak", "#8B5A2B", "cerceveli", 140, "gizli", 38, True),
    "KAPALI": ("Döşemelik kumaş", "Gri", "#9CA3AF", None, None, "gizli", 36, False),
    "HAVUZLU": ("Döşemelik kumaş", "Antrasit", "#4B5563", None, None, "gizli", 38, False),
}
STIL_AD = {"duz": "düz dolgulu panel", "yatay_serit": "yatay dikişli şerit panel", "dikey_serit": "dikey dikişli şerit panel",
           "kapitone": "düğmeli kapitone (chesterfield) panel", "kanatli": "yanları kanatlı, saran form",
           "cerceveli": "çerçeveli dolgulu panel", "panel3": "üç parçalı dolgulu panel", "yuvarlak": "üstü oval, yumuşak hatlı panel"}
AYAK_AD = {"plastik": "plastik ayak", "ahsap": "ahşap konik ayak", "metal": "metal ayak", "gizli": "gizli (içe çekik) ayak"}

for u in kb["urunler"]:
    kat, m = u["kategori"], u["model"]
    a = AILE.get(u.get("aile", ""))
    if kat in ("BAZA", "BASLIK", "SET") and a:
        kumas, rad, renk, stil, bh, ayak, zh, biye = a
        if kat == "BASLIK":
            stil = stil or "duz"
            u["kumas"] = f"{kumas}, {rad.lower()}"
            u["dolgu"] = f"18 mm MDF gövde + 4 cm sünger + elyaf vatka; {STIL_AD[stil]}"
            u["alt_katman"] = f"Yükseklik ~{bh} cm; duvar/baza bağlantı aparatı" + ("; kontrast biye" if biye else "")
            u["ozellikler"] = f"{STIL_AD[stil].capitalize()}; {rad.lower()} {kumas.lower()}; {u['aile'].title()} serisiyle uyumlu"
            u["etiketler"] = list(dict.fromkeys(u["etiketler"] + (["premium"] if bh >= 130 else [])))
            u["onizleme"] = {"tur": "baslik", "yukseklik": bh, "renk": renk, "stil": stil, "biye": biye, "renk_adi": rad}
        elif kat == "BAZA":
            havuz = u["onizleme"].get("havuzlu", False)
            iki = "CIFT PARCA" in m
            u["kumas"] = f"{kumas}, {rad.lower()}"
            u["dolgu"] = ("Ahşap karkas + MDF taban, amortisörlü (pistonlu) kaldırma kapağı, ~22 cm derin depolama havuzu"
                          if havuz else "Ahşap karkas + ızgaralı üst tabla, kapalı gövde")
            u["alt_katman"] = f"{AYAK_AD[ayak].capitalize()}; yükseklik {zh} cm" + ("; iki parça" if iki else "") + \
                              ("; kontrast biye" if biye else "")
            u["ozellikler"] = (("Havuzlu: altında geniş eşya saklama alanı; " if havuz else "Sağlam taban; ") +
                               f"{rad.lower()} {kumas.lower()}" +
                               (f"; {u['aile'].title()} yatağıyla aynı seri" if u["aile"] not in ("KAPALI", "HAVUZLU") else ""))
            u["onizleme"] = {"tur": "baza", "yukseklik": zh, "renk": renk, "havuzlu": havuz, "ayak": ayak, "biye": biye,
                             "iki_parca": iki, "renk_adi": rad}
        else:  # SET
            u["onizleme"].update({"renk": renk, "stil": stil or "duz", "baslik_yukseklik": bh or 120, "ayak": ayak,
                                  "baza_yukseklik": zh, "biye": biye, "renk_adi": rad})
            u["kumas"] = u["kumas"] + f" ({rad.lower()})"
            u["ozellikler"] = u["ozellikler"] + f"; başlık: {STIL_AD[stil or 'duz']}"

# ---------------------------------------------------------------------- tekstil 3B tarifleri
YASTIK = {  # model: (stil, yükseklik, renk, üst katman (ad, renk) | None)
    "AIRSMART": ("delikli", 13, "#F8FAFC", None), "ANTI STRES": ("standart", 14, "#E5E7EB", None),
    "BAMBU": ("standart", 15, "#E7F3E4", None), "BIOSALT": ("kontur", 11, "#F5F3EE", None),
    "BLACKSAND": ("kontur", 11, "#3F3F46", None), "BORJEN": ("kontur", 11, "#E5E0F0", None),
    "CAPPADOCIA NATURA": ("standart", 14, "#E7D3BE", None), "CLIMEXTRA": ("kontur", 11, "#DBEAFE", None),
    "KAPOK": ("standart", 14, "#FBF3DB", None), "KAZ TUYU": ("kabarik", 19, "#FFFFFF", None),
    "MAGNASAND THERAPY": ("kontur", 11, "#D9D3E8", None), "MICROFIBER": ("standart", 15, "#FFFFFF", None),
    "MORBIDO": ("standart", 13, "#F3F4F6", None), "NORA": ("kontur", 12, "#EDE9FE", None),
    "PAMUK": ("standart", 11, "#FFFDF7", None), "PROFERA MICROFIBER": ("kabarik", 16, "#F8FAFC", None),
    "ROOZY": ("kontur", 12, "#FCE7F3", None), "SLEEPGEL": ("kontur", 12, "#E0F2FE", ("Jel katman", "#60A5FA")),
    "VISCOLORA": ("kontur", 11, "#EDE9FE", None), "VISCOVERA": ("kontur", 10, "#E0E7FF", None),
    "YUN": ("standart", 14, "#F5F0E1", None), "DOVIS": ("standart", 14, "#EEF2F7", None),
    "MAYA GOLD": ("kontur", 12, "#F3E2B3", None), "VISCOBALANCE": ("kontur", 11, "#E9E5F5", None),
}
YORGAN = {  # model: (kalınlık cm, renk, desen, desen rengi, ek)
    "YORGAN (ANTI STRES)": (4, "#E5E7EB", "kapitone", "#9CA3AF", None),
    "YORGAN (BAMBU)": (4, "#E7F3E4", "kapitone", "#86A884", None),
    "YORGAN (KAPOK)": (3.5, "#FBF3DB", "kapitone", "#C9B27C", None),
    "YORGAN (MICROFIBER)": (4.5, "#FFFFFF", "kapitone", "#CBD5E1", None),
    "YORGAN (PAMUK)": (7, "#FFFDF7", "kapitone", "#D6CBB0", None),
    "YORGAN (PROFERA MICROFIBER)": (5.5, "#F8FAFC", "kapitone", "#CBD5E1", None),
    "YORGAN (YUN)": (6, "#F5F0E1", "kapitone", "#CDBF9C", None),
    "YORGAN (MICROLINE CIZGILI)": (4, "#F1F5F9", "cizgili", "#94A3B8", None),
    "YORGAN SET SLEEPSOFT (YORGAN+YASTIK KILIFI)": (4.5, "#E9D5FF", "kapitone", "#C4B5FD", "kilif"),
    "YORGAN SET DOWNY (YORGAN+YASTIK KILIFI) CK (SOMON-MAVI-ANTRASIT-EKRU)": (5, "#F8B4A0", "kapitone", "#E8806A", "kilif"),
    "YORGAN SET MARIS (YOR+NEVRSM+Y.KILIFI)": (5, "#BFD7EA", "serit", "#5B8DB8", "kilif"),
    "YORGAN SET KILIS": (7, "#8B1E3F", "karo", "#E9C46A", "kilif"),
    "UYKU SETI 4 MEVSIM KILIS": (6, "#F5F0E1", "karo", "#B08D57", "iki_kat"),
}
NEVRESIM = {  # model anahtar kelimesi: (renk, desen, desen rengi)
    "ESPIGA": ("#E8E2D6", "cizgili", "#B9AE98"), "VENTRA SOFT": ("#C9D6E3", "duz", None),
    "ARMURLU": ("#4B5563", "karo", "#6B7280"), "MIRA": ("#F1F5F9", "daire", "#94A3B8"),
    "LUMI": ("#FFF7E6", "serit", "#F2C14E"), "JOVELYN": ("#E9D8C4", "duz", None), "ELY SATEN": ("#F4F1EA", "duz", None),
    "MARINE": ("#1E3A5F", "duz", None), "(SATEN)": ("#F6EFE3", "duz", None), "COMO": ("#E2E8F0", "serit", "#64748B"),
    "MUSLIN": ("#E7C8C8", "kapitone", "#D4A5A5"), "NUVELLA": ("#FDF2F8", "daire", "#DB98B5"),
    "ORLINA": ("#C9D8C5", "duz", None), "ADISA": ("#FFFFFF", "cizgili", "#60A5FA"), "ANETTA": ("#FEF3C7", "daire", "#F59E0B"),
    "RAVELLA": ("#E0E7FF", "serit", "#6366F1"), "TESSA": ("#F5F5F4", "karo", "#A8A29E"), "UMORA": ("#ECFCCB", "cizgili", "#65A30D"),
    "VENTANA": ("#E0F2FE", "karo", "#0EA5E9"), "DUANO SOFT": ("#D1D5DB", "duz", None),
    "STRAIGHT": ("#F8FAFC", "cizgili", "#94A3B8"), "CIRCLE": ("#F8FAFC", "daire", "#94A3B8"),
    "STRIPE": ("#F8FAFC", "serit", "#94A3B8"), "ARIUS": ("#B7C9B5", "duz", None),
}
PIKE = {"PIKE WAFFLE": ("#F5F0E6", "waffle", "#D6CDBB"), "PIKE BOEMO": ("#F8E1C8", "karo", "#E07A5F"),
        "PIKE DAZZLE": ("#E0F2FE", "daire", "#38BDF8"), "PIKE FARINA": ("#EDE6D6", "kapitone", "#C9BBA0"),
        "PIKE LORIS": ("#FDE2E4", "serit", "#F4A6B0"), "PIKE REMUS": ("#E5E7EB", "cizgili", "#9CA3AF"),
        "PIKE TKM (SOLVE)": ("#DCE6E9", "waffle", "#9FB4BB")}
ALEZ = {  # model: (katmanlar üstten alta [(ad, cm, renk)], etek: 'tam' | 'kose', yastık mı)
    "COVERLAY FITTED ALEZ SIVI GECIRMEZ": ([("Örme frotte yüzey", 0.8, "#FFFFFF"), ("TPU su geçirmez membran", 0.3, "#60A5FA")], "tam", False),
    "FITTED ALEZ": ([("Kapitoneli polyester yüzey", 1.5, "#F8FAFC")], "tam", False),
    "PAMUK ALEZ": ([("Pamuk kumaş + pamuk dolgu", 2, "#FFFBEB")], "kose", False),
    "YUN ALEZ": ([("Pamuk kumaş + yün dolgu", 2.5, "#F5F0E1")], "kose", False),
    "PROFERA FITTED ALEZ SIVI GECIRMEZ": ([("Örme yüzey", 0.8, "#F1F5F9"), ("TPU su geçirmez membran", 0.3, "#3B82F6")], "tam", False),
    "PROFERA KAPITONELI YASTIK ALEZI (1 CIFT)": ([("Kapitoneli kılıf", 1.2, "#F8FAFC")], "yastik", True),
    "YASTIK ALEZ (KAPITONELI)": ([("Kapitoneli kılıf", 1.2, "#FFFFFF")], "yastik", True),
    "YASTIK ALEZ (SIVI GECIRMEZ)": ([("Örme yüzey + TPU membran", 0.8, "#DBEAFE")], "yastik", True),
    "PED ALEZ": ([("İnce kapitoneli ped", 1, "#FFFFFF")], "kose", False),
    "PED ALEZ (SIVI GECIRMEZ)": ([("İnce ped", 0.8, "#FFFFFF"), ("TPU su geçirmez membran", 0.3, "#93C5FD")], "kose", False),
}
CARSAF = {"PMK FITTED CARSAF TKM": "#DBEAFE", "PMK FITTED PENYE CARSAF TKM": "#FCE7F3", "LASTIKLI CARSAF (PAMUK)": "#FFFFFF"}
KILIF = {"YASTIK KILIFI PAMUK 2LI": ("duz", "#FFFFFF"), "YASTIK KILIFI PAMUK OXFORD 2LI": ("oxford", "#F8FAFC"),
         "YASTIK KILIFI PAMUK BAGCIKLI 2LI": ("bagcikli", "#FFF7ED")}

for u in kb["urunler"]:
    kat, m = u["kategori"], u["model"]
    if kat == "YASTIK":
        anahtar = m[m.find("(") + 1:m.rfind(")")]
        st, h, r, ust = YASTIK.get(anahtar, ("standart", 14, "#FFFFFF", None))
        u["onizleme"] = {"tur": "yastik", "stil": st, "yukseklik": h, "renk": r}
        if ust:
            u["onizleme"]["ust_katman"] = {"ad": ust[0], "renk": ust[1]}
        u["sekil"] = {"kontur": "Dalgalı (kontur) ortopedik form", "kabarik": "Kabarık, yumuşak form",
                      "delikli": "Hava kanallı (delikli) form", "standart": "Klasik dikdörtgen form"}[st] + f", ~{h} cm"
    elif kat == "YORGAN" and m in YORGAN:
        h, r, des, dr, ek = YORGAN[m]
        u["onizleme"] = {"tur": "yorgan", "yukseklik": h, "renk": r, "desen": des, "desen_renk": dr}
        if ek:
            u["onizleme"]["ek"] = ek
        u["sekil"] = f"Kalınlık ~{h} cm; " + {"kapitone": "kare kapitone dikiş", "cizgili": "çizgi dikiş (dolgu kaymaz)",
                                             "serit": "şeritli nevresimli set", "karo": "geleneksel karo kapitone"}[des]
    elif kat == "NEVRESIM":
        r, des, dr = next((v for k, v in NEVRESIM.items() if k in m), ("#F1F5F9", "duz", None))
        u["onizleme"] = {"tur": "nevresim", "yukseklik": 4, "renk": r, "desen": des, "desen_renk": dr}
        u["sekil"] = {"duz": "Düz renk", "cizgili": "İnce çizgili", "serit": "Geniş şeritli", "daire": "Daire/puantiye desenli",
                      "karo": "Kareli/jakar desenli", "kapitone": "Kabarık dokulu"}[des]
    elif kat == "PIKE" and m in PIKE:
        r, des, dr = PIKE[m]
        u["onizleme"] = {"tur": "pike", "yukseklik": 1.5 if des != "kapitone" else 2.5, "renk": r, "desen": des, "desen_renk": dr}
        if "TKM" in m:
            u["onizleme"]["ek"] = "kilif"
        u["sekil"] = {"waffle": "Petek (waffle) dokulu", "karo": "Desenli jakar", "daire": "Daire desenli",
                      "kapitone": "Kalın dokulu", "serit": "Şeritli", "cizgili": "Çizgili"}[des]
    elif kat == "ALEZ" and m in ALEZ:
        kats, etek, yas = ALEZ[m]
        u["onizleme"] = {"tur": "yastik_alez" if yas else "alez", "katmanlar": [{"ad": a, "cm": c, "renk": r} for a, c, r in kats],
                         "etek": etek, "yukseklik": sum(c for _, c, _ in kats), "renk": kats[0][2]}
        u["sekil"] = " + ".join(a for a, _, _ in kats) + ({"tam": "; çevresi lastikli etek", "kose": "; köşe lastikleri",
                                                           "yastik": "; yastığı saran kılıf"}[etek])
    elif kat == "CARSAF" and m in CARSAF:
        u["onizleme"] = {"tur": "carsaf", "yukseklik": 0.6, "renk": CARSAF[m], "etek": "tam"}
        u["sekil"] = "Lastikli (fitted), yatağı tamamen saran"
    elif kat == "YASTIK KILIFI" and m in KILIF:
        st, r = KILIF[m]
        u["onizleme"] = {"tur": "kilif", "stil": st, "yukseklik": 14, "renk": r}
        u["sekil"] = {"duz": "Zarf kapamalı sade kılıf", "oxford": "Oxford: çevresi 5 cm biyeli (otel tipi)",
                      "bagcikli": "Uçları bağcıklı dekoratif kılıf"}[st]
    # yatak grubu: yükseklik bilgisi şekil satırına
    if kat == "YATAK":
        o = u["onizleme"]
        u["sekil"] = f"Toplam {o['yukseklik']} cm; {len(o['katmanlar'])} katman"
    elif kat in ("BAZA", "BASLIK"):
        o = u["onizleme"]
        u["sekil"] = (f"{STIL_AD.get(o.get('stil'), '')}, ~{o['yukseklik']} cm" if kat == "BASLIK" else
                      f"{AYAK_AD.get(o.get('ayak'), '')}, {o['yukseklik']} cm" + (", havuzlu" if o.get("havuzlu") else ""))

yataklar = {u["aile"]: u for u in kb["urunler"] if u["kategori"] == "YATAK"}
for u in kb["urunler"]:
    if u["kategori"] == "SET":
        y = yataklar.get(u["aile"])
        o = u["onizleme"]
        if y:
            o["katmanlar"] = y["onizleme"]["katmanlar"]
            o["yatak_yukseklik"] = y["onizleme"]["yukseklik"]
            o["yatak_ad"] = y["ad"]
        u["sekil"] = (f"{o.get('yatak_ad', 'Yatak')} ({o.get('yatak_yukseklik', 26)} cm) + "
                      f"{'havuzlu ' if o.get('havuzlu') else ''}baza ({o.get('baza_yukseklik', 35)} cm, {AYAK_AD.get(o.get('ayak'), '')}) + "
                      f"{STIL_AD.get(o.get('stil'), 'panel')} başlık (~{o.get('baslik_yukseklik', 120)} cm), {o.get('renk_adi', '').lower()}")
    elif u["kategori"] == "YATAK PEDI":
        u["sekil"] = f"{u['onizleme']['yukseklik']} cm kalınlık; fermuarlı, yıkanabilir kılıf"

json.dump(kb, open(KB, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
eksik = [u["model"] for u in kb["urunler"] if "sekil" not in u]
print("toplam", len(kb["urunler"]), "şekil tanımı olmayan:", eksik)
