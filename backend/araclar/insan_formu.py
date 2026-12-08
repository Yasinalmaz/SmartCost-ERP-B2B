"""İnsan değerlendirmesi formu: rubrik + 20 örnek teklif + 3 değerlendirici için puan tablosu (Excel)."""
import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

KLASOR = Path(__file__).resolve().parent
RUBRIK = [
    ("Doğruluk", "Ürünler, adetler, tutarlar ve koşullar maliyet hesabı ve bilgi bankasıyla birebir uyumlu mu?",
     "Birden çok hatalı/uydurma bilgi", "Bir önemli hata", "Küçük biçim hatası, içerik doğru", "Hata yok, bir ifade belirsiz", "Tamamen doğru ve kaynağı belli"),
    ("Eksiksizlik", "Müşterinin karar vermesi için gereken tüm bilgiler (kalemler, döküm, teslim, ödeme, geçerlilik, KDV) var mı?",
     "Birden çok temel bilgi eksik", "Bir temel bilgi eksik", "Temel bilgiler var, ayrıntı eksik", "Neredeyse eksiksiz", "Eksiksiz"),
    ("Açıklanabilirlik", "Fiyatların nasıl oluştuğu (katalog, ölçek modeli, malzeme listesi) müşteriye anlaşılır biçimde açıklanmış mı?",
     "Hiç açıklanmamış", "Yalnızca bazı kalemler için", "Açıklama var ama teknik/anlaşılması zor", "Anlaşılır, küçük eksikler", "Her kalem için açık ve anlaşılır"),
    ("Dil ve profesyonellik", "Metin kurumsal yazışma standardında, akıcı ve yazım hatasız mı?",
     "Gönderilemez", "Ciddi düzeltme gerekir", "Kabul edilebilir, mekanik", "İyi, küçük üslup sorunları", "Doğrudan gönderilebilir"),
    ("Kullanılabilirlik", "Satış temsilcisi bu teklifi düzeltmeden müşteriye gönderir miydi?",
     "Baştan yazılmalı", "Çok düzeltme gerekir", "Birkaç düzeltmeyle", "Tek küçük düzeltmeyle", "Olduğu gibi gönderilir"),
]
ince = Side(style="thin", color="999999")
kenar = Border(left=ince, right=ince, top=ince, bottom=ince)
baslik_dolgu = PatternFill("solid", fgColor="F2F2F2")


def main(cikti: Path):
    ornekler = json.loads((KLASOR / "insan_degerlendirme_ornekleri.json").read_text(encoding="utf-8"))
    wb = Workbook()
    ws = wb.active
    ws.title = "Rubrik"
    ws.append(["Ölçüt", "Soru", "1", "2", "3", "4", "5"])
    for r in RUBRIK:
        ws.append(list(r))
    ws.append([])
    ws.append(["Yönerge", "Her değerlendirici 20 teklifi birbirinden bağımsız puanlar; diğer değerlendiricilerin puanlarını görmez. "
               "Teklifin otomatik doğrulama sonucunu bilmeden puanlama yapılır. Kabul ölçütü: her ölçütte ortalama ≥ 4,0."])
    for i, w in enumerate([18, 60, 22, 22, 22, 22, 22], 1):
        ws.column_dimensions[chr(64 + i)].width = w
    for row in ws.iter_rows(min_row=1, max_row=len(RUBRIK) + 1):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = kenar
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = baslik_dolgu

    pt = wb.create_sheet("Puanlar")
    olcutler = [r[0] for r in RUBRIK]
    pt.append(["Teklif No", "Değerlendirici"] + olcutler + ["Not"])
    dv = DataValidation(type="whole", operator="between", formula1=1, formula2=5, showErrorMessage=True,
                        error="1 ile 5 arasında tam sayı girin.")
    pt.add_data_validation(dv)
    for o in ornekler:
        for d in ("D1", "D2", "D3"):
            pt.append([o["teklif_no"], d] + [None] * len(olcutler) + [None])
    son = pt.max_row
    for col in range(3, 3 + len(olcutler)):
        harf = chr(64 + col)
        dv.add(f"{harf}2:{harf}{son}")
    pt.append([])
    pt.append(["Ortalama", ""] + [f"=IFERROR(AVERAGE({chr(64 + c)}2:{chr(64 + c)}{son}),\"\")" for c in range(3, 3 + len(olcutler))])
    for c in pt[1]:
        c.font = Font(bold=True)
        c.fill = baslik_dolgu
    for i, w in enumerate([16, 14, 12, 12, 16, 20, 16, 40], 1):
        pt.column_dimensions[chr(64 + i)].width = w
    pt.freeze_panes = "C2"

    tk = wb.create_sheet("Teklifler")
    tk.append(["Teklif No", "Özel ölçü içeriyor", "Teklif metni"])
    for o in ornekler:
        tk.append([o["teklif_no"], "Evet" if o["ozel"] else "Hayır", o["metin"]])
    tk.column_dimensions["A"].width = 16
    tk.column_dimensions["B"].width = 12
    tk.column_dimensions["C"].width = 120
    for row in tk.iter_rows(min_row=2):
        row[2].alignment = Alignment(wrap_text=True, vertical="top")
    for c in tk[1]:
        c.font = Font(bold=True)
        c.fill = baslik_dolgu
    wb.save(cikti)
    print("yazıldı:", cikti)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else KLASOR / "insan_degerlendirme_formu.xlsx")
