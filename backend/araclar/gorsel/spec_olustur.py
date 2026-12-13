"""Katalogdaki her model grubu için ürün görseli tarifi (gorsel_tarifleri.json) üretir.

Yatak grubu ve tekstil için malzeme_bilgisi.json'daki 3B tarifler; mobilya/aydınlatma/bahçe/battaniye vb. için
ürün adından kurallı tarif. Anahtar (slug) backend'de de aynı şekilde hesaplanır (gorsel_anahtari).
"""
import csv, json, re, sys, hashlib
sys.path.insert(0, sys.argv[1])          # backend klasörü
from gorsel import gorsel_anahtari, kb_modeli_bul  # noqa: E402

KB = json.load(open(f"{sys.argv[1]}/veri/malzeme_bilgisi.json", encoding="utf-8"))["urunler"]
kb = {u["model"]: u for u in KB}
gruplar = {}
for r in csv.DictReader(open(f"{sys.argv[1]}/veri/urunler.csv", encoding="utf-8")):
    gruplar.setdefault((r["kategori"], r["model"]), []).append(r["ebat"])
db_modeller = json.load(open(sys.argv[2], encoding="utf-8"))   # DB'deki (kategori, model, [ebat]) grupları
for k, m, ebatlar in db_modeller:
    gruplar.setdefault((k, m), ebatlar)

PALET = ["#B8A58C", "#9CA3AF", "#6B7280", "#D6CFC4", "#8B7E74", "#CBB89D", "#4B5563", "#A3B19B", "#B98389", "#7C8DA6"]


def renk(ad, palet=PALET):
    a = ad.upper()
    for k, v in {"ANTRASIT": "#374151", "SIYAH": "#1F2937", "BEYAZ": "#F3F4F6", "GRI": "#9CA3AF", "BEJ": "#D6C7AE",
                 "KREM": "#EDE6D6", "SOMON": "#F8B4A0", "MAVI": "#93C5FD", "HARDAL": "#D4A72C", "INDIGO": "#3F4A8A",
                 "ZEYTIN": "#7A8450", "GUL": "#E8A0A8", "CINAR": "#9C6B3C"}.items():
        if k in a:
            return v
    return palet[int(hashlib.md5(a.encode()).hexdigest(), 16) % len(palet)]


def olcu(kat, ebatlar):
    e = [x for x in ebatlar if re.fullmatch(r"\d+x\d+", x or "")]
    tercih = next((x for x in e if x == "160x200"), None) or (e[len(e) // 2] if e else None)
    if tercih:
        a, b = map(int, tercih.split("x"))
        return a, b
    if kat in ("YORGAN", "NEVRESIM", "PIKE", "YATAK ORTUSU", "UYKU SETI"):
        return 195, 215
    if kat in ("YASTIK", "YASTIK KILIFI", "KIRLENT"):
        return 50, 70
    nums = [int(x) for x in ebatlar if (x or "").isdigit()]
    return (160 if 160 in nums else (nums[len(nums) // 2] if nums else 160)), 200


def mobilya(kat, m):
    M = m.upper()
    r = renk(m)
    if kat == "AYDINLATMA":
        stil = int(hashlib.md5(M.encode()).hexdigest(), 16) % 4
        if "SARKIT" in M:
            return {"tur": "sarkit", "renk": "#D4A72C", "abajur": "#F5F0E6"}
        return {"tur": "abajur", "govde": ["#D4A72C", "#1F2937", "#E5E7EB", "#8B5A2B"][stil], "abajur": ["#F5F0E6", "#E8DFCC", "#FFFFFF", "#D6CFC4"][stil],
                "form": ["silindir", "konik", "kure", "vazo"][stil], "yukseklik": 48 + stil * 6}
    if kat == "KOMODIN":
        return {"tur": "komodin", "renk": "#2F3540" if "LATEX" in M else ("#B07D5B" if "CAPPADOCIA" in M else "#E5E7EB"),
                "cekmece": 2 if "SMART" in M else 3, "akilli": "SMART" in M}
    if kat == "AKSESUAR":
        if "PUF" in M:
            return {"tur": "puf", "renk": r, "form": "kutu" if ("BOX" in M or "SANDIK" in M) else ("silindir" if "LILY" in M or "ROLI" in M else "kare")}
        if "KOLTUG" in M:
            return {"tur": "koltuk", "renk": r, "kisi": 1}
        if "KANEPE" in M:
            return {"tur": "koltuk", "renk": r, "kisi": 3}
        if "SEHPA" in M:
            return {"tur": "sehpa", "renk": "#8B5A2B", "cam": False}
        if "PANEL" in M:
            return {"tur": "panel", "renk": r}
        return {"tur": "koltuk", "renk": r, "kisi": 1}   # SOPHIA / LOREN JOSEPHIN: berjer
    if kat == "BAHCE MOBILYASI":
        rattan = "#6B4F3A" if "PANERA" in M else ("#9C8466" if "MINOA" in M else "#4B5563")
        minder = "#E8E2D6" if "PANERA" not in M else "#9CA3AF"
        if "SALINCAK" in M:
            return {"tur": "salincak", "renk": "#374151", "minder": "#D6C7AE"}
        if "MASA" in M and "SET" not in M:
            return {"tur": "sehpa", "renk": rattan, "cam": True, "yukseklik": 75}
        if "SEHPA" in M and "SET" not in M:
            return {"tur": "sehpa", "renk": rattan, "cam": True, "yukseklik": 40}
        if "SET" in M:
            parca = [3, 1, 1] if ("MAXI" in M or "DOMINIC" in M) else ([2, 1, 1] if "MIDI" in M else [1, 1])
            if "BAHAMA" in M and "MINI" not in M:
                parca = [2, 1, 1]
            return {"tur": "bahce_set", "renk": rattan, "minder": minder, "parcalar": parca,
                    "masa": "MASA" in M or "DOMINIC" in M}
        kisi = 3 if "UCLU" in M else (2 if "IKILI" in M else 1)
        return {"tur": "koltuk", "renk": rattan, "minder": minder, "kisi": kisi, "rattan": True}
    if kat == "BATTANIYE":
        des = "karo" if "NAKISLI" in M or "EMBOS" in M else ("serit" if "MODERLINE" in M or "BOLDESS" in M else
                                                           ("cizgili" if "PAMUK" in M else "duz"))
        return {"tur": "battaniye", "renk": r, "desen": des, "desen_renk": "#FFFFFF" if des != "duz" else None,
                "pelus": "WELLSOFT" in M or "AKRILIK" in M}
    if kat == "BEBEK YATAGI":
        return {"tur": "yatak", "yukseklik": 10, "katmanlar": [
            {"ad": "Kumaş", "cm": 2, "renk": "#E0F2FE" if "LUNA" in M or "MAGIC" in M else "#FCE7F3"},
            {"ad": "Sünger", "cm": 6, "renk": "#FDE68A"}, {"ad": "Kumaş", "cm": 2, "renk": "#E5E7EB"}]}
    if kat == "KIRLENT":
        return {"tur": "kirlent", "renk": "#B98389"}
    if kat == "UYKU SETI":
        return {"tur": "uyku_seti", "renk": renk(m, ["#F5F0E1", "#E7F3E4", "#FDF2F8", "#E0F2FE", "#F8FAFC"]),
                "yastik_stil": "kontur" if "VISCO" in M or "PROVIS" in M else "standart", "alez": "ALEZ" in M}
    if kat == "YATAK ORTUSU":
        return {"tur": "ortu_yatak", "renk": renk(m, ["#E9D8C4", "#C9D6E3", "#D4DCC7", "#E5C7C1", "#B7C9B5"]),
                "desen": "karo" if "VELLUTI" in M else ("kapitone" if "VELLORA" in M else "duz")}
    return {"tur": "kutu", "renk": r}


cikti, sayac = {}, {}
for (kat, m), ebatlar in sorted(gruplar.items()):
    anahtar = gorsel_anahtari(kat, m, kb)
    if anahtar in cikti:
        continue
    km = kb_modeli_bul(kb, kat, m)
    en, boy = olcu(kat, ebatlar)
    if km and kb[km].get("onizleme"):
        t = dict(kb[km]["onizleme"])
        ad = kb[km]["ad"]
        t["kumas"] = kb[km].get("kumas", "")
    else:
        t = mobilya(kat, m)
        ad = m.title()
    t.update({"en": en, "boy": boy})
    cikti[anahtar] = {"kategori": kat, "model": m, "ad": ad, "tarif": t}
    sayac[kat] = sayac.get(kat, 0) + 1
json.dump(cikti, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print(len(cikti), sayac)
