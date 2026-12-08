"""Onaylanan sipariş için PDF teklif belgesi (FPDF2)."""
import json
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

# Türkçe karakterler için sistemdeki bir Unicode font aranır.
FONT_ADAYLARI = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",          # macOS
    "C:/Windows/Fonts/arial.ttf",                            # Windows
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",       # Linux
]


def _tl(x: float) -> str:
    return f"{x:,.2f} TL".replace(",", "#").replace(".", ",").replace("#", ".")


def teklif_pdf(t, mektup: dict | None = None) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    font = next((f for f in FONT_ADAYLARI if Path(f).exists()), None)
    if font:
        pdf.add_font("TR", "", font)
        pdf.set_font("TR", size=11)
        yaz = lambda s: s
    else:  # font yoksa Türkçe harfleri sadeleştir
        pdf.set_font("Helvetica", size=11)
        yaz = lambda s: s.translate(str.maketrans("çğıöşüÇĞİÖŞÜ₺", "cgiosuCGIOSUT"))

    pdf.set_font_size(18)
    pdf.cell(0, 12, yaz("SmartCost ERP - Satış Teklifi"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font_size(11)
    pdf.cell(0, 7, yaz(f"Seri No: {t.seri_no}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 7, yaz(f"Müşteri: {t.musteri_adi}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 7, yaz(f"Onay Tarihi: {t.tarih:%d.%m.%Y %H:%M}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    with pdf.table(col_widths=(95, 20, 35, 40), text_align=("LEFT", "CENTER", "RIGHT", "RIGHT"),
                   headings_style=FontFace(emphasis="", fill_color=(230, 230, 230))) as tablo:
        tablo.row([yaz("Ürün"), "Adet", "Birim Fiyat", "Tutar"])
        for k in t.kalemler:
            tablo.row([yaz(k.urun_adi), str(k.adet), _tl(k.birim_fiyat), _tl(k.tutar)])

    pdf.ln(4)
    for etiket, deger in [("Malzeme Toplamı", t.malzeme_toplami),
                          ("Operasyon Gideri (%15)", t.operasyon_gideri),
                          ("Kâr Marjı (%20)", t.kar_marji),
                          ("GENEL TOPLAM", t.toplam_tutar)]:
        pdf.cell(140, 8, yaz(etiket), align="R")
        pdf.cell(50, 8, _tl(deger), align="R", new_x="LMARGIN", new_y="NEXT")

    ozel = [k for k in t.kalemler if getattr(k, "ozel_detay", None)]
    if ozel:
        _ozel_bolum(pdf, ozel, yaz)
    if mektup:
        _mektup_bolum(pdf, mektup, yaz)
    return bytes(pdf.output())


def _mektup_bolum(pdf, mektup, yaz):
    """Yapay zekâ destekli teklif metni ve otomatik doğrulama özeti."""
    pdf.add_page()
    for satir in mektup["metin"].split("\n"):
        baslik = satir.isupper() and len(satir) > 3
        pdf.set_font_size(13 if baslik else 10)
        if not satir.strip():
            pdf.ln(3)
            continue
        pdf.multi_cell(0, 6 if baslik else 5, yaz(satir), new_x="LMARGIN", new_y="NEXT")
    d = mektup["dogrulama"]
    pdf.ln(4)
    pdf.set_font_size(8)
    durum = "GEÇTİ" if d["gecti"] else "KALDI"
    pdf.multi_cell(0, 4, yaz(f"Otomatik doğrulama: {durum} | alan eksiksizliği %{d['alan_eksiksizligi'] * 100:.0f} | "
                             f"{d['tutar_sayisi']} tutar maliyet hesabıyla eşleşti | {d['kaynakli_cumle']} koşul cümlesi doğrulanmış kaynaktan | "
                             f"bilgi bankası sürümü {mektup.get('bilgi_bankasi_surumu')}"), new_x="LMARGIN", new_y="NEXT")


def _ozel_bolum(pdf, kalemler, yaz):
    """Özel ölçü kalemleri için ölçü, kesim planı ve fiyatlama gerekçesi."""
    temiz = lambda s: yaz(str(s).replace("∝", "~").replace("β", "beta"))
    pdf.ln(6)
    pdf.set_font_size(14)
    pdf.cell(0, 10, yaz("Özel Üretim Detayları"), new_x="LMARGIN", new_y="NEXT")
    for k in kalemler:
        d = json.loads(k.ozel_detay)
        f, o = d["fiyat"], d.get("olcum", {})
        pdf.set_font_size(11)
        pdf.multi_cell(0, 6, temiz(f"{k.urun_adi}  ×{k.adet}"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font_size(9)
        satirlar = []
        olcu = ", ".join(f"{a}: {o[b]} {c}" for a, b, c in
                         [("Alan", "alan_m2", "m²"), ("Hacim", "hacim_m3", "m³"), ("Çevre", "cevre_m", "m"), ("Genişlik", "genislik_cm", "cm")] if b in o)
        if olcu:
            satirlar.append(f"Ölçüm – {olcu}")
        plan = d.get("kesim_plani")
        if plan:
            satirlar.append(f"Kesim planı – {plan['rulo_eni_cm']} cm rulo, {plan['uzunluk_m']} m kumaş, {plan['parca_sayisi']} parça, "
                            f"fire %{plan['fire_yuzde']}" + (f", {plan['ek_dikis']} ek dikiş" if plan["ek_dikis"] else ""))
        satirlar.append(f"Fiyatlama – {d['yontem_adi']}: {f['baz_aciklama']}")
        if d["yontem"] == "katalog_olcek":
            ek = f"Baz fiyat {_tl(f['baz_fiyat'])}"
            if f["yukseklik_carpani"] != 1:
                ek += f" × yükseklik çarpanı {f['yukseklik_carpani']}"
            if f["ozel_uretim_farki"]:
                ek += f" + özel üretim farkı {_tl(f['ozel_uretim_farki'])}"
            if f.get("beklenen_hata_yuzde") is not None:
                ek += f" (modelin ortalama hatası %{f['beklenen_hata_yuzde']})"
            satirlar.append(ek)
        else:
            for m in d.get("malzeme_listesi", []):
                satirlar.append(f"   • {m['kalem']}: {m['miktar']} {m['birim']} × {_tl(m['birim_fiyat'])} = {_tl(m['tutar'])}")
        satirlar.append(f"Birim fiyat (malzeme bedeli): {_tl(f['birim_fiyat'])}")
        for satir in satirlar:
            pdf.multi_cell(0, 5, temiz(satir), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
