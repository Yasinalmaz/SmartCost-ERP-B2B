"""Sipariş belgeleri (FPDF2): müşteri ve yönetici için iki ayrı, sipariş durumuna göre değişen tasarım.

* Müşteri kopyası  – "Sipariş Onayı": fiyatlara operasyon/hizmet bedelleri dahil satış fiyatları, durum çizelgesi,
  durum açıklaması, özel ölçü özeti ve yapay zekâ destekli teklif mektubu. İç maliyet kırılımı gösterilmez.
* Yönetici kopyası – "İç Sipariş ve Maliyet Raporu": malzeme / operasyon / kâr kırılımı, marj çubuğu, stok durumu,
  sipariş kaynağı (ör. satış asistanı onay kaydı), özel üretim teknik detayları ve teklif doğrulama özeti.

Durum etkisi: İptal → kırmızı filigran ve uyarı; Teslim Edildi → yeşil damga; diğerlerinde çizelgede ilgili adım vurgulanır.
"""
import json
from pathlib import Path

from fpdf import FPDF

# (normal, kalın) font çiftleri – ilk bulunan kullanılır
FONT_ADAYLARI = [
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]

LACIVERT = (20, 33, 61)
LACIVERT_ACIK = (36, 59, 102)
VURGU = (224, 122, 31)
ZEMIN = (244, 246, 250)
CIZGI = (227, 230, 238)
GRI = (107, 114, 128)
KOYU = (31, 41, 55)
YESIL = (22, 163, 74)
KIRMIZI = (220, 38, 38)
DURUM_RENK = {"Onaylandı": (37, 99, 235), "Hazırlanıyor": (217, 119, 6), "Kargoda": (124, 58, 237),
              "Teslim Edildi": YESIL, "İptal": KIRMIZI}
ADIMLAR = ["Onaylandı", "Hazırlanıyor", "Kargoda", "Teslim Edildi"]
DURUM_ACIKLAMA = {
    "Onaylandı": "Siparişiniz onaylandı ve stoktan ayrıldı. Hazırlık planına alınmak üzere sırada.",
    "Hazırlanıyor": "Siparişiniz hazırlanıyor. Özel üretim kalemleri üretim hattında, stoklu ürünler paketleniyor.",
    "Kargoda": "Siparişiniz yola çıktı. Teslimat sırasında ürünleri kontrol etmenizi öneririz.",
    "Teslim Edildi": "Siparişiniz teslim edildi. Bizi tercih ettiğiniz için teşekkür ederiz.",
    "İptal": "Bu sipariş iptal edilmiştir. Belge yalnızca bilgi amaçlıdır; ödeme veya sevkiyat için geçerli değildir.",
}
SONRAKI_ADIM = {"Onaylandı": "Hazırlığa al (durum: Hazırlanıyor)", "Hazırlanıyor": "Sevkiyatı başlat (durum: Kargoda)",
                "Kargoda": "Teslimatı onayla (durum: Teslim Edildi)", "Teslim Edildi": "Sipariş tamamlandı",
                "İptal": "İptal edildi – stok iadesi kontrol edilmeli"}


def _tl(x: float) -> str:
    return f"{x:,.2f} TL".replace(",", "#").replace(".", ",").replace("#", ".")


class _Belge(FPDF):
    def __init__(self, gorunum: str, seri_no: str):
        super().__init__(format="A4")
        self.gorunum = gorunum
        self.seri_no = seri_no
        self.set_auto_page_break(True, margin=22)
        self.set_margins(16, 16, 16)
        self.alias_nb_pages()
        cift = next(((n, b) for n, b in FONT_ADAYLARI if Path(n).exists() and Path(b).exists()), None)
        if cift:
            self.add_font("TR", "", cift[0])
            self.add_font("TR", "B", cift[1])
            self.aile = "TR"
            self.yaz = lambda s: str(s)
        else:   # font yoksa Türkçe harfler sadeleştirilir
            self.aile = "Helvetica"
            self.yaz = lambda s: str(s).translate(str.maketrans("çğıöşüÇĞİÖŞÜ₺–•×∝β", "cgiosuCGIOSUT-*x~b"))

    # ---------------------------------------------------------------- yardımcılar
    def f(self, boyut: float, kalin: bool = False, renk=KOYU):
        self.set_font(self.aile, "B" if kalin else "", boyut)
        self.set_text_color(*renk)

    def metin(self, x, y, w, h, s, align="L", **kw):
        self.set_xy(x, y)
        self.cell(w, h, self.yaz(s), align=align, **kw)

    def kutu(self, x, y, w, h, dolgu, kenar=None, r=2.5):
        self.set_fill_color(*dolgu)
        if kenar:
            self.set_draw_color(*kenar)
            self.set_line_width(0.25)
        self.rect(x, y, w, h, style="DF" if kenar else "F", round_corners=True, corner_radius=r)

    def footer(self):
        self.set_y(-14)
        self.set_draw_color(*CIZGI)
        self.set_line_width(0.2)
        self.line(16, self.get_y() - 2, 194, self.get_y() - 2)
        self.f(7.5, renk=GRI)
        sol = ("SmartCost B2B · Bu belge sistem tarafından elektronik olarak oluşturulmuştur."
               if self.gorunum == "musteri" else "SmartCost ERP · YÖNETİCİ KOPYASI · Şirket içi kullanım, müşteriyle paylaşılmaz.")
        self.cell(140, 5, self.yaz(sol))
        self.cell(0, 5, self.yaz(f"{self.seri_no} · Sayfa {self.page_no()}/{{nb}}"), align="R")

    def tik(self, cx, cy, s, renk=(255, 255, 255)):
        """Onay işareti (fontta ✓ karakteri olmayabileceği için çizilir)."""
        self.set_draw_color(*renk)
        self.set_line_width(0.6)
        self.line(cx - s * 0.75, cy, cx - s * 0.2, cy + s * 0.55)
        self.line(cx - s * 0.2, cy + s * 0.55, cx + s * 0.8, cy - s * 0.6)

    def logo(self, x, y, s=11):
        self.kutu(x, y, s, s, VURGU, r=2.6)
        self.set_fill_color(255, 255, 255)
        k = s / 24     # şimşek simgesi (24'lük ızgara)
        pts = [(13, 2), (4, 14), (11, 14), (10, 22), (19, 10), (12, 10)]
        self.polygon([(x + px * k, y + py * k) for px, py in pts], style="F")


# ====================================================================== ana giriş
def teklif_pdf(t, mektup: dict | None = None, gorunum: str = "musteri", ek: dict | None = None) -> bytes:
    """t: TeklifArsivi. gorunum: 'musteri' | 'yonetici'. ek: {"musteri": {...}, "kalem": {urun_id: {kategori, stok}}}"""
    ek = ek or {}
    pdf = _Belge(gorunum, t.seri_no)
    pdf.add_page()
    durum = t.durum or "Onaylandı"
    _baslik(pdf, t, gorunum, durum)
    _bilgi_kartlari(pdf, t, gorunum, durum, ek.get("musteri") or {})
    _cizelge(pdf, durum)
    if gorunum == "musteri":
        _durum_notu(pdf, durum)
        _musteri_kalemleri(pdf, t)
        _musteri_toplam(pdf, t)
        ozel = [k for k in t.kalemler if getattr(k, "ozel_detay", None)]
        if ozel:
            _ozel_ozet(pdf, ozel)
        _musteri_notlar(pdf, durum)
        if mektup and durum != "İptal":
            _mektup(pdf, mektup, t)
    else:
        _yonetici_kalemleri(pdf, t, ek.get("kalem") or {})
        _maliyet(pdf, t)
        _kaynak(pdf, t)
        ozel = [k for k in t.kalemler if getattr(k, "ozel_detay", None)]
        if ozel:
            _ozel_teknik(pdf, ozel)
        if mektup:
            _dogrulama(pdf, mektup)
    _durum_isareti(pdf, durum)
    return bytes(pdf.output())


# ---------------------------------------------------------------------- üst bölüm
def _baslik(pdf: _Belge, t, gorunum, durum):
    yon = gorunum == "yonetici"
    pdf.set_fill_color(*(LACIVERT if not yon else (15, 23, 42)))
    pdf.rect(0, 0, 210, 44, style="F")
    pdf.set_fill_color(*VURGU)
    pdf.rect(0, 44, 210, 1.2, style="F")
    pdf.logo(16, 13, 12)
    pdf.f(15, True, (255, 255, 255))
    pdf.metin(31, 12.5, 80, 7, "SmartCost")
    pdf.f(8.5, renk=(203, 213, 225))
    pdf.metin(31, 19.5, 80, 5, "ERP & B2B Portalı")
    baslik = "İç Sipariş ve Maliyet Raporu" if yon else ("Sipariş Onayı" if durum != "İptal" else "İptal Edilen Sipariş")
    pdf.f(17, True, (255, 255, 255))
    pdf.metin(90, 11, 104, 8, baslik, align="R")
    pdf.f(9, renk=(203, 213, 225))
    pdf.metin(90, 19.5, 104, 5, f"No: {t.seri_no}  ·  {t.tarih:%d.%m.%Y %H:%M}", align="R")
    # durum hapı
    renk = DURUM_RENK.get(durum, GRI)
    pdf.f(8.5, True, (255, 255, 255))
    etiket = durum.upper()
    w = pdf.get_string_width(pdf.yaz(etiket)) + 10
    pdf.kutu(194 - w, 27, w, 7, renk, r=3.5)
    pdf.metin(194 - w, 27, w, 7, etiket, align="C")
    if yon:
        pdf.f(7.5, True, VURGU)
        g = "GİZLİ · YÖNETİCİ KOPYASI"
        w2 = pdf.get_string_width(pdf.yaz(g)) + 8
        pdf.set_draw_color(*VURGU)
        pdf.set_line_width(0.35)
        pdf.rect(194 - w - 4 - w2, 27, w2, 7, style="D", round_corners=True, corner_radius=3.5)
        pdf.metin(194 - w - 4 - w2, 27, w2, 7, g, align="C")
    pdf.set_y(52)


def _bilgi_kartlari(pdf: _Belge, t, gorunum, durum, musteri: dict):
    y = pdf.get_y()
    kartlar = [
        ("MÜŞTERİ", t.musteri_adi, musteri.get("eposta") or musteri.get("ad_soyad") or ""),
        ("SİPARİŞ NO", t.seri_no, f"{len(t.kalemler)} kalem · {sum(k.adet for k in t.kalemler)} ürün"),
        ("TARİH", f"{t.tarih:%d.%m.%Y}", f"Saat {t.tarih:%H:%M}"),
        ("GENEL TOPLAM", _tl(t.toplam_tutar), "Hizmet bedelleri dahil" if gorunum == "musteri" else
         f"Kâr payı %{t.kar_marji / t.toplam_tutar * 100:.1f}" if t.toplam_tutar else ""),
    ]
    w = (178 - 3 * 4) / 4
    for i, (bas, deger, alt) in enumerate(kartlar):
        x = 16 + i * (w + 4)
        son = i == 3
        pdf.kutu(x, y, w, 22, LACIVERT if son else ZEMIN, None if son else CIZGI)
        pdf.f(7, True, (203, 213, 225) if son else GRI)
        pdf.metin(x + 4, y + 3, w - 8, 4, bas)
        pdf.f(10.5 if len(deger) < 20 else 9, True, (255, 255, 255) if son else LACIVERT)
        pdf.set_xy(x + 4, y + 8)
        deger_s = pdf.yaz(deger)
        while pdf.get_string_width(deger_s) > w - 8 and len(deger_s) > 4:
            deger_s = deger_s[:-2]
        pdf.cell(w - 8, 6, deger_s if deger_s == pdf.yaz(deger) else deger_s[:-1] + "…")
        pdf.f(7.5, renk=(203, 213, 225) if son else GRI)
        alt_s = pdf.yaz(alt)
        while pdf.get_string_width(alt_s) > w - 8 and len(alt_s) > 4:
            alt_s = alt_s[:-2]
        pdf.metin(x + 4, y + 15, w - 8, 4, alt_s)
    pdf.set_y(y + 28)


def _cizelge(pdf: _Belge, durum):
    """Sipariş durumu çizelgesi: Onaylandı → Hazırlanıyor → Kargoda → Teslim Edildi."""
    y = pdf.get_y()
    iptal = durum == "İptal"
    aktif = ADIMLAR.index(durum) if durum in ADIMLAR else -1
    pdf.kutu(16, y, 178, 24, (255, 255, 255), CIZGI)
    x0, x1 = 34, 176
    adim = (x1 - x0) / (len(ADIMLAR) - 1)
    cy = y + 9
    for i in range(len(ADIMLAR) - 1):
        tamam = not iptal and i < aktif
        pdf.set_draw_color(*(YESIL if tamam else CIZGI))
        pdf.set_line_width(1.1)
        pdf.line(x0 + i * adim + 3.5, cy, x0 + (i + 1) * adim - 3.5, cy)
    for i, ad in enumerate(ADIMLAR):
        cx = x0 + i * adim
        if iptal:
            renk = (209, 213, 219)
        elif i < aktif:
            renk = YESIL
        elif i == aktif:
            renk = DURUM_RENK[ad]
        else:
            renk = (209, 213, 219)
        if i == aktif and not iptal:
            with pdf.local_context(fill_opacity=0.18):
                pdf.set_fill_color(*renk)
                pdf.ellipse(cx - 5.2, cy - 5.2, 10.4, 10.4, style="F")
        pdf.set_fill_color(*renk)
        pdf.ellipse(cx - 3.3, cy - 3.3, 6.6, 6.6, style="F")
        if i < aktif and not iptal:
            pdf.tik(cx, cy, 2.2)
        else:
            pdf.f(7, True, (255, 255, 255))
            pdf.metin(cx - 3.3, cy - 3.3, 6.6, 6.6, str(i + 1), align="C")
        pdf.f(8, i == aktif and not iptal, KOYU if (i <= aktif and not iptal) else GRI)
        pdf.metin(cx - 20, cy + 5, 40, 5, ad, align="C")
    if iptal:
        pdf.f(8, True, KIRMIZI)
        pdf.metin(16, y + 18.5, 178, 4, "Sipariş iptal edildi", align="C")
    pdf.set_y(y + 30)


# ---------------------------------------------------------------------- müşteri kopyası
def _satis_satirlari(t):
    """Operasyon ve hizmet bedellerini kalemlere oransal dağıtır; satırların toplamı genel toplama eşittir."""
    oran = t.toplam_tutar / t.malzeme_toplami if t.malzeme_toplami else 1
    satirlar = []
    for k in t.kalemler:
        tutar = round(k.tutar * oran, 2)
        satirlar.append([k, tutar])
    if satirlar:
        fark = round(t.toplam_tutar - sum(s[1] for s in satirlar), 2)
        satirlar[-1][1] = round(satirlar[-1][1] + fark, 2)
    return [(k, tutar / k.adet if k.adet else tutar, tutar) for k, tutar in satirlar]


def _tablo_baslik(pdf: _Belge, kolonlar):
    y = pdf.get_y()
    pdf.kutu(16, y, 178, 8, LACIVERT, r=2)
    pdf.f(8, True, (255, 255, 255))
    x = 16
    for ad, w, hiza in kolonlar:
        pdf.metin(x + 3 if hiza == "L" else x, y, w - (3 if hiza != "R" else 3), 8, ad, align=hiza)
        x += w
    pdf.set_y(y + 9)


def _satir(pdf: _Belge, kolonlar, degerler, zebra, alt_metin=None, kolon_ilk_kalin=True):
    w0 = kolonlar[0][1] - 6
    pdf.f(9, kolon_ilk_kalin)
    satirlar = pdf.multi_cell(w0, 5, pdf.yaz(degerler[0]), dry_run=True, output="LINES")
    h = max(9, 5 * len(satirlar) + (4.5 if alt_metin else 0) + 4)
    if pdf.get_y() + h > 297 - 24:
        pdf.add_page()
        _tablo_baslik(pdf, kolonlar)
    y = pdf.get_y()
    if zebra:
        pdf.set_fill_color(*ZEMIN)
        pdf.rect(16, y, 178, h, style="F")
    pdf.set_xy(19, y + 2)
    pdf.f(9, kolon_ilk_kalin)
    pdf.multi_cell(w0, 5, pdf.yaz(degerler[0]), align="L")
    if alt_metin:
        pdf.f(7.5, renk=GRI)
        pdf.set_x(19)
        pdf.cell(w0, 4.5, pdf.yaz(alt_metin))
    x = 16 + kolonlar[0][1]
    for (ad, w, hiza), d in zip(kolonlar[1:], degerler[1:]):
        if isinstance(d, tuple):    # (metin, renk, kalın)
            pdf.f(9, d[2], d[1])
            d = d[0]
        else:
            pdf.f(9)
        pdf.metin(x, y, w - 3, h, d, align=hiza)
        x += w
    pdf.set_draw_color(*CIZGI)
    pdf.set_line_width(0.15)
    pdf.line(16, y + h, 194, y + h)
    pdf.set_y(y + h)


def _bolum(pdf: _Belge, baslik, alt=None, bosluk=50):
    if pdf.get_y() > 297 - bosluk:
        pdf.add_page()
    y = pdf.get_y() + 3
    pdf.set_fill_color(*VURGU)
    pdf.rect(16, y + 1, 1.2, 5, style="F")
    pdf.f(11.5, True, LACIVERT)
    pdf.metin(20, y, 120, 7, baslik)
    if alt:
        pdf.f(8, renk=GRI)
        pdf.metin(100, y + 1, 94, 6, alt, align="R")
    pdf.set_y(y + 10)


def _musteri_kalemleri(pdf: _Belge, t):
    _bolum(pdf, "Sipariş kalemleri", "Birim fiyatlara operasyon ve hizmet bedelleri dahildir")
    kol = [("Ürün", 96, "L"), ("Adet", 18, "C"), ("Birim fiyat", 30, "R"), ("Tutar", 34, "R")]
    _tablo_baslik(pdf, kol)
    for i, (k, birim, tutar) in enumerate(_satis_satirlari(t)):
        alt = "Özel ölçü üretimi" if getattr(k, "ozel_detay", None) else None
        _satir(pdf, kol, [k.urun_adi, str(k.adet), _tl(birim), (_tl(tutar), LACIVERT, True)], i % 2 == 1, alt)


def _musteri_toplam(pdf: _Belge, t):
    if pdf.get_y() > 297 - 60:
        pdf.add_page()
    y = pdf.get_y() + 5
    adet = sum(k.adet for k in t.kalemler)
    pdf.kutu(16, y, 84, 26, ZEMIN, CIZGI)
    pdf.f(8, True, GRI)
    pdf.metin(20, y + 3, 76, 4, "ÖZET")
    pdf.f(9)
    pdf.metin(20, y + 9, 76, 5, f"{len(t.kalemler)} kalem, toplam {adet} ürün")
    pdf.metin(20, y + 15, 76, 5, "Fiyatlar sipariş anındaki katalog fiyatlarıdır.")
    pdf.kutu(108, y, 86, 26, LACIVERT)
    pdf.f(8, True, (203, 213, 225))
    pdf.metin(114, y + 4, 74, 4, "ÖDENECEK TUTAR")
    pdf.f(18, True, (255, 255, 255))
    pdf.metin(114, y + 10, 74, 10, _tl(t.toplam_tutar), align="R")
    pdf.set_y(y + 32)


def _ozel_ozet(pdf: _Belge, kalemler):
    _bolum(pdf, "Özel ölçü ürünleriniz")
    for k in kalemler:
        d = json.loads(k.ozel_detay)
        o = d.get("olcum", {})
        y = pdf.get_y()
        satirlar = [f"{k.urun_adi}  ×{k.adet}"]
        bilgi = ", ".join(f"{a} {o[b]} {c}" for a, b, c in [("alan", "alan_m2", "m²"), ("hacim", "hacim_m3", "m³"),
                                                            ("çevre", "cevre_m", "m")] if b in o)
        if bilgi:
            satirlar.append("Ölçüler: " + bilgi)
        satirlar.append("Siparişinize özel üretilir; üretim sonrası ölçü değişikliği yapılamaz.")
        h = 6 + 5 * len(satirlar)
        if y + h > 297 - 24:
            pdf.add_page()
            y = pdf.get_y()
        pdf.kutu(16, y, 178, h, (255, 247, 239), (253, 215, 170))
        pdf.set_xy(20, y + 3)
        for i, s in enumerate(satirlar):
            pdf.f(9.5 if i == 0 else 8.5, i == 0, KOYU if i == 0 else GRI)
            pdf.set_x(20)
            pdf.multi_cell(170, 5, pdf.yaz(s))
        pdf.set_y(y + h + 3)


def _durum_notu(pdf: _Belge, durum):
    y = pdf.get_y() - 2
    renk = DURUM_RENK.get(durum, GRI)
    pdf.set_fill_color(*renk)
    with pdf.local_context(fill_opacity=0.08):
        pdf.rect(16, y, 178, 13, style="F", round_corners=True, corner_radius=2.5)
    pdf.rect(16, y, 1.5, 13, style="F")
    pdf.f(8.5, True, renk)
    pdf.metin(21, y + 1.8, 170, 4.5, f"Durum: {durum}")
    pdf.f(8.3, renk=KOYU)
    pdf.metin(21, y + 6.6, 170, 4.5, DURUM_ACIKLAMA.get(durum, ""))
    pdf.set_y(y + 17)


def _musteri_notlar(pdf: _Belge, durum):
    if pdf.get_y() > 297 - 36:
        pdf.add_page()
    pdf.ln(2)
    pdf.f(7.5, renk=GRI)
    pdf.set_x(16)
    pdf.multi_cell(178, 4, pdf.yaz("Sorularınız için SmartCost B2B portalındaki Satış Asistanı'na yazabilir ya da sipariş numaranızla "
                                   "satış ekibimize ulaşabilirsiniz. Teslimat süresi stok ve özel üretim planına göre ayrıca bildirilir."),
                   align="L")


def _mektup(pdf: _Belge, mektup: dict, t):
    pdf.add_page()
    pdf.set_fill_color(*LACIVERT)
    pdf.rect(0, 0, 210, 26, style="F")
    pdf.logo(16, 8, 10)
    pdf.f(12.5, True, (255, 255, 255))
    pdf.metin(30, 9.5, 120, 7, "Teklif mektubu")
    pdf.f(8, renk=(203, 213, 225))
    pdf.metin(110, 10, 84, 6, t.seri_no, align="R")
    pdf.set_y(36)
    for satir in mektup["metin"].split("\n"):
        if not satir.strip():
            pdf.ln(2.5)
            continue
        baslik = satir.isupper() and len(satir) > 3
        if baslik:
            pdf.f(10.5, True, LACIVERT)
            pdf.set_x(16)
            pdf.multi_cell(178, 6, pdf.yaz(satir.title()))
        else:
            pdf.f(9.5)
            pdf.set_x(16)
            pdf.multi_cell(178, 5.2, pdf.yaz(satir))
    d = mektup["dogrulama"]
    pdf.ln(4)
    y = pdf.get_y()
    pdf.kutu(16, y, 178, 12, (236, 253, 243) if d["gecti"] else (254, 242, 242))
    pdf.f(7.5, True, YESIL if d["gecti"] else KIRMIZI)
    pdf.set_xy(20, y + 2.5)
    pdf.multi_cell(170, 3.8, pdf.yaz(f"Otomatik doğrulama {'geçti' if d['gecti'] else 'kaldı'}: "
                                     f"metindeki {d['tutar_sayisi']} tutar sistemin hesabıyla eşleşti, koşul cümleleri "
                                     f"doğrulanmış bilgi bankasından alındı."))


# ---------------------------------------------------------------------- yönetici kopyası
def _yonetici_kalemleri(pdf: _Belge, t, kalem_bilgi: dict):
    _bolum(pdf, "Kalemler ve stok etkisi", "Birim fiyat = malzeme / katalog bedeli")
    kol = [("Ürün", 74, "L"), ("Tür", 22, "C"), ("Adet", 14, "C"), ("Kalan stok", 20, "C"), ("Birim", 24, "R"), ("Tutar", 24, "R")]
    _tablo_baslik(pdf, kol)
    for i, k in enumerate(t.kalemler):
        ozel = bool(getattr(k, "ozel_detay", None))
        b = kalem_bilgi.get(k.urun_id) or {}
        stok = b.get("stok")
        if ozel:
            tur, stok_s = ("Özel üretim", VURGU, True), ("—", GRI, False)
        else:
            tur = ("Stok", GRI, False)
            stok_s = ("?", GRI, False) if stok is None else (str(stok), KIRMIZI if stok < 20 else YESIL, True)
        _satir(pdf, kol, [k.urun_adi, tur, str(k.adet), stok_s, _tl(k.birim_fiyat), (_tl(k.tutar), LACIVERT, True)],
               i % 2 == 1, b.get("kategori"))
    pdf.f(7, renk=GRI)
    pdf.set_x(16)
    pdf.cell(0, 6, pdf.yaz("Kalan stok 20'nin altındaysa kırmızı gösterilir (kritik stok)."))
    pdf.ln(6)


def _maliyet(pdf: _Belge, t):
    _bolum(pdf, "Maliyet ve kârlılık")
    if pdf.get_y() > 297 - 62:
        pdf.add_page()
    y = pdf.get_y()
    parcalar = [("Malzeme / ürün bedeli", t.malzeme_toplami, (100, 116, 139)),
                ("Operasyon gideri (%15)", t.operasyon_gideri, VURGU),
                ("Kâr marjı (%20)", t.kar_marji, YESIL)]
    top = t.toplam_tutar or 1
    # yığılmış çubuk
    x = 16
    for i, (_, deger, renk) in enumerate(parcalar):
        w = 178 * deger / top
        pdf.set_fill_color(*renk)
        pdf.rect(x, y, w, 7, style="F", round_corners=i in (0, 2), corner_radius=1.5)
        if w > 18:
            pdf.f(7.5, True, (255, 255, 255))
            pdf.metin(x, y, w, 7, f"%{deger / top * 100:.1f}", align="C")
        x += w
    y += 11
    for i, (ad, deger, renk) in enumerate(parcalar):
        yy = y + i * 7
        pdf.set_fill_color(*renk)
        pdf.rect(16, yy + 1.8, 3, 3, style="F", round_corners=True, corner_radius=0.8)
        pdf.f(9)
        pdf.metin(21, yy, 70, 6.5, ad)
        pdf.metin(70, yy, 34, 6.5, _tl(deger), align="R")
    pdf.kutu(112, y - 1, 82, 23, LACIVERT)
    pdf.f(8, True, (203, 213, 225))
    pdf.metin(117, y + 1, 72, 4, "MÜŞTERİYE FATURALANAN")
    pdf.f(16, True, (255, 255, 255))
    pdf.metin(117, y + 6, 72, 9, _tl(t.toplam_tutar), align="R")
    pdf.f(8, renk=(203, 213, 225))
    marj = t.kar_marji / top * 100
    pdf.metin(117, y + 15, 72, 5, f"Net kâr payı %{marj:.1f} · maliyet katsayısı {top / (t.malzeme_toplami or 1):.2f}",
              align="R")
    pdf.set_y(y + 27)


def _kaynak(pdf: _Belge, t):
    _bolum(pdf, "Sipariş kaynağı ve müşteri notu")
    talep = (t.talep or "").strip() or "—"
    kaynak = "Satış Asistanı (sohbetle sipariş)" if talep.startswith("Satış Asistanı") else \
        ("Sepet / portal" if talep.startswith("Sepet") else "Serbest metin / Akıllı sipariş")
    pdf.f(8.5)
    satirlar = pdf.multi_cell(170, 4.5, pdf.yaz(talep), dry_run=True, output="LINES")
    h = 12 + 4.5 * len(satirlar)
    if pdf.get_y() + h > 297 - 24:
        pdf.add_page()
    y = pdf.get_y()
    pdf.kutu(16, y, 178, h, ZEMIN, CIZGI)
    pdf.f(8, True, LACIVERT)
    pdf.metin(20, y + 2.5, 170, 5, f"Kaynak: {kaynak}")
    pdf.f(8.5, renk=KOYU)
    pdf.set_xy(20, y + 8.5)
    pdf.multi_cell(170, 4.5, pdf.yaz(talep))
    pdf.set_y(y + h + 3)
    pdf.f(8, True, LACIVERT)
    pdf.set_x(16)
    pdf.cell(0, 5, pdf.yaz(f"Sonraki adım: {SONRAKI_ADIM.get(t.durum or 'Onaylandı', '')}"))
    pdf.ln(7)


def _ozel_teknik(pdf: _Belge, kalemler):
    _bolum(pdf, "Özel üretim teknik detayları", bosluk=80)
    temiz = lambda s: str(s).replace("∝", "~").replace("β", "beta")
    for k in kalemler:
        d = json.loads(k.ozel_detay)
        f, o = d["fiyat"], d.get("olcum", {})
        satirlar = []
        olcu = ", ".join(f"{a}: {o[b]} {c}" for a, b, c in
                         [("Alan", "alan_m2", "m²"), ("Hacim", "hacim_m3", "m³"), ("Çevre", "cevre_m", "m"), ("Genişlik", "genislik_cm", "cm")] if b in o)
        if olcu:
            satirlar.append(("Ölçüm", olcu))
        plan = d.get("kesim_plani")
        if plan:
            satirlar.append(("Kesim planı", f"{plan['rulo_eni_cm']} cm rulo, {plan['uzunluk_m']} m kumaş, {plan['parca_sayisi']} parça, "
                                            f"fire %{plan['fire_yuzde']}" + (f", {plan['ek_dikis']} ek dikiş" if plan.get("ek_dikis") else "")))
        satirlar.append(("Yöntem", f"{d['yontem_adi']}: {f['baz_aciklama']}"))
        if d.get("yz"):
            y = d["yz"]
            if d.get("ozet"):
                satirlar.append(("Tanım", d["ozet"]))
            if y.get("ai"):
                b = y["ai"]["bilesenler"]
                satirlar.append(("Maliyet", f"Tahmini: malzeme {_tl(b['malzeme'])}, işçilik {_tl(b['iscilik'])}, aksesuar "
                                                     f"{_tl(b['aksesuar'])}, genel gider {_tl(b['genel_gider'])} · üretim ~"
                                                     f"{round(y['ai']['uretim_suresi_gun'])} gün"))
                satirlar.append(("Karşılaştırma", f"Formül {_tl(y['formul']['satis_fiyati'])} / yapay zekâ {_tl(y['ai']['satis_fiyati'])}"
                                                   + (f" · güven %{y['guven']['puan']}" if y.get("guven") else "")))
            if y.get("aciklama"):
                satirlar.append(("Açıklama", y["aciklama"]))
        if d["yontem"] == "katalog_olcek":
            ek = f"Baz fiyat {_tl(f['baz_fiyat'])}"
            if f.get("yukseklik_carpani", 1) != 1:
                ek += f" × yükseklik çarpanı {f['yukseklik_carpani']}"
            if f.get("ozel_uretim_farki"):
                ek += f" + özel üretim farkı {_tl(f['ozel_uretim_farki'])}"
            if f.get("beklenen_hata_yuzde") is not None:
                ek += f" (modelin ortalama hatası %{f['beklenen_hata_yuzde']})"
            satirlar.append(("Hesap", ek))
        satirlar.append(("Birim bedel", _tl(f["birim_fiyat"])))
        liste = [m for m in d.get("malzeme_listesi", []) if m.get("birim_fiyat") is not None]
        h = 9 + 5 * len(satirlar) + (5 + 4.4 * len(liste) if liste else 0)
        if pdf.get_y() + min(h, 120) > 297 - 24:
            pdf.add_page()
        y = pdf.get_y()
        pdf.set_draw_color(*CIZGI)
        pdf.set_line_width(0.25)
        pdf.set_fill_color(*VURGU)
        pdf.rect(16, y, 1.2, 7, style="F")
        pdf.f(9.5, True, LACIVERT)
        pdf.metin(20, y, 174, 7, temiz(f"{k.urun_adi}  ×{k.adet}"))
        pdf.set_y(y + 8)
        for bas, deger in satirlar:
            pdf.f(8, True, GRI)
            pdf.set_x(20)
            pdf.cell(24, 4.8, pdf.yaz(bas))
            pdf.f(8.5)
            pdf.multi_cell(150, 4.8, pdf.yaz(temiz(deger)))
        if liste:
            pdf.ln(1.5)
            pdf.f(7.5, True, GRI)
            pdf.set_x(20)
            pdf.cell(90, 4.4, pdf.yaz("MALZEME VE İŞÇİLİK"))
            pdf.cell(30, 4.4, pdf.yaz("MİKTAR"), align="R")
            pdf.cell(26, 4.4, pdf.yaz("BİRİM"), align="R")
            pdf.cell(28, 4.4, pdf.yaz("TUTAR"), align="R", new_x="LMARGIN", new_y="NEXT")
            for m in liste:
                pdf.f(8)
                pdf.set_x(20)
                pdf.cell(90, 4.4, pdf.yaz(temiz(m["kalem"]))[:60])
                pdf.cell(30, 4.4, pdf.yaz(f"{m['miktar']} {m['birim']}"), align="R")
                pdf.cell(26, 4.4, _tl(m["birim_fiyat"]), align="R")
                pdf.cell(28, 4.4, _tl(m["tutar"]), align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)


def _dogrulama(pdf: _Belge, mektup):
    d = mektup["dogrulama"]
    _bolum(pdf, "Teklif metni doğrulaması (yapay zekâ çıktısı denetimi)")
    y = pdf.get_y()
    olcutler = [("Sonuç", "GEÇTİ" if d["gecti"] else "KALDI"), ("Alan eksiksizliği", f"%{d['alan_eksiksizligi'] * 100:.0f}"),
                ("Tutar eşleşmesi", f"{d['tutar_sayisi']} tutar"), ("Kaynaklı koşul cümlesi", str(d["kaynakli_cumle"]))]
    w = (178 - 3 * 3) / 4
    for i, (a, b) in enumerate(olcutler):
        x = 16 + i * (w + 3)
        ok = i != 0 or d["gecti"]
        pdf.kutu(x, y, w, 15, ZEMIN, CIZGI)
        pdf.f(7, True, GRI)
        pdf.metin(x + 3, y + 2, w - 6, 4, a.upper())
        pdf.f(10.5, True, (YESIL if ok else KIRMIZI) if i == 0 else LACIVERT)
        pdf.metin(x + 3, y + 7, w - 6, 6, b)
    pdf.set_y(y + 19)
    pdf.f(7.5, renk=GRI)
    pdf.multi_cell(178, 4, pdf.yaz(f"Müşteri kopyasındaki teklif mektubu bilgi bankası sürümü {mektup.get('bilgi_bankasi_surumu', '-')} ile "
                                   "üretildi; mektuptaki her tutar hesap motoruyla karşılaştırılır."))


# ---------------------------------------------------------------------- durum işaretleri
def _durum_isareti(pdf: _Belge, durum):
    if durum not in ("İptal", "Teslim Edildi"):
        return
    son = pdf.page
    for sayfa in range(1, son + 1):
        pdf.page = sayfa
        if durum == "İptal":
            with pdf.local_context(fill_opacity=0.10):
                pdf.f(64, True, KIRMIZI)
                with pdf.rotation(32, 105, 160):
                    pdf.metin(5, 150, 200, 25, "İPTAL EDİLDİ", align="C")
        elif sayfa == 1:
            x, y = 150, 238
            with pdf.rotation(-12, x + 22, y + 9):
                pdf.set_draw_color(*YESIL)
                pdf.set_line_width(0.9)
                pdf.rect(x, y, 44, 18, style="D", round_corners=True, corner_radius=3)
                pdf.f(11, True, YESIL)
                pdf.metin(x, y + 2, 44, 8, "TESLİM EDİLDİ", align="C")
                pdf.f(7, renk=YESIL)
                pdf.metin(x, y + 10, 44, 5, "SmartCost lojistik", align="C")
    pdf.page = son
