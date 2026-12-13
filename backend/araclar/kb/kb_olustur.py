"""Bambi Ev Tekstili Malzeme Analizi (PDF) -> backend/veri/malzeme_bilgisi.json

Her kayıt katalogdaki model adıyla birebir eşleşir. Etiketler, asistanın müşteri ihtiyacını
ürünle eşleştirmek için kullandığı özelliklerdir (PDF'teki kumaş, dolgu ve özellik sütunlarından).
"""
import json

K = []
def e(kat, model, kumas, dolgu, alt, ozellik, etiket, ad=None):
    K.append({"kategori": kat, "model": model, "ad": ad or model.title(), "kumas": kumas, "dolgu": dolgu,
              "alt_katman": alt, "ozellikler": ozellik, "etiketler": etiket})

# ---------------------------------------------------------------- ALEZ
A = "ALEZ"
e(A, "COVERLAY FITTED ALEZ SIVI GECIRMEZ", "Pamuk-polyester örme (frotte/jarse) üst yüzey", "Dolgusuz, tek katlı",
  "TPU su geçirmez membran; çevresi lastikli kenar bandı", "Sıvı geçirmez, nefes alır, hışırtısız, yatağı tamamen sarar, makinede yıkanır",
  ["sivi_gecirmez", "nefes_alir", "sessiz", "kolay_bakim", "hijyen"], "Coverlay Fitted Alez (Sıvı Geçirmez)")
e(A, "FITTED ALEZ", "Polyester/pamuk karışım kumaş", "İnce elyaf kapitone", "Lastikli etek (çevre bandı)",
  "Su geçirmez değil; toz-leke koruması, yumuşak, kaymaz", ["yumusak", "ekonomik", "leke_koruma"], "Fitted Alez")
e(A, "PAMUK ALEZ", "%100 pamuk kumaş", "Pamuk dolgu, kapitone dikiş", "Köşe lastikleri",
  "Doğal, nefes alır, teri emer, alerjiye dost; sıvı geçirmez değil", ["dogal", "nefes_alir", "alerji_dostu", "ter_emer"], "Pamuk Alez")
e(A, "YUN ALEZ", "Pamuk kumaş", "Yün dolgu, kapitone", "Köşe lastikleri",
  "Isı dengeleyici (kış sıcak / yaz serin), nem çeker, doğal; hassas yıkama ister", ["isi_dengeleyici", "dogal", "nem_ceker", "sicak"], "Yün Alez")
e(A, "PROFERA FITTED ALEZ SIVI GECIRMEZ", "Pamuk-polyester örme yüzey", "Dolgusuz", "TPU su geçirmez membran; lastikli etek",
  "Sıvı geçirmez, hijyenik, sessiz, nefes alır", ["sivi_gecirmez", "hijyen", "sessiz", "nefes_alir"], "Profera Fitted Alez (Sıvı Geçirmez)")
e(A, "PROFERA KAPITONELI YASTIK ALEZI (1 CIFT)", "Polyester/pamuk kumaş", "Elyaf kapitone", "Fermuarlı/zarf kapama",
  "Yastığı leke ve terden korur, yumuşak", ["yastik_koruma", "yumusak", "leke_koruma"], "Profera Kapitoneli Yastık Alezi (1 çift)")
e(A, "YASTIK ALEZ (KAPITONELI)", "Polyester/pamuk kumaş", "Elyaf kapitone", "Zarf kapama",
  "Yumuşak koruma, su geçirmez değil", ["yastik_koruma", "yumusak", "ekonomik"], "Yastık Alezi (Kapitoneli)")
e(A, "YASTIK ALEZ (SIVI GECIRMEZ)", "Örme yüzey", "Dolgusuz", "TPU su geçirmez membran",
  "Sıvı ve ter geçirmez, yastığı hijyenik tutar", ["yastik_koruma", "sivi_gecirmez", "hijyen"], "Yastık Alezi (Sıvı Geçirmez)")
e(A, "PED ALEZ", "Polyester kumaş", "İnce elyaf kapitone", "Köşe lastikleri", "Ekonomik, ince, hafif koruma",
  ["ekonomik", "hafif"], "Ped Alez")
e(A, "PED ALEZ (SIVI GECIRMEZ)", "Polyester kumaş", "İnce elyaf", "TPU su geçirmez membran; köşe lastikleri",
  "Ekonomik sıvı geçirmez koruma", ["ekonomik", "sivi_gecirmez"], "Ped Alez (Sıvı Geçirmez)")

# ---------------------------------------------------------------- ÇARŞAF
C = "CARSAF"
e(C, "PMK FITTED CARSAF TKM", "Pamuk dokuma (ranforce)", "—", "Çevre lastikli", "Yatağa tam oturur, nefes alır, dayanıklı",
  ["dogal", "nefes_alir", "dayanikli", "lastikli"], "PMK Fitted Çarşaf Takımı")
e(C, "PMK FITTED PENYE CARSAF TKM", "Pamuk penye (örme)", "—", "Çevre lastikli", "Esnek, yumuşak, ütü istemez, ekonomik",
  ["esnek", "yumusak", "utu_istemez", "ekonomik", "lastikli"], "PMK Fitted Penye Çarşaf Takımı")
e(C, "LASTIKLI CARSAF (PAMUK)", "%100 pamuk dokuma", "—", "Çevre lastikli", "Doğal, ter emer, dayanıklı, renk haslığı iyi",
  ["dogal", "ter_emer", "dayanikli", "lastikli"], "Lastikli Çarşaf (Pamuk)")

# ---------------------------------------------------------------- PİKE
P = "PIKE"
e(P, "PIKE WAFFLE", "Petek (waffle) dokulu %100 pamuk", "Dolgusuz", "—", "Hafif, havadar, emici; yaz için ideal",
  ["hafif", "serin", "yazlik", "dogal", "ekonomik"], "Pike Waffle")
e(P, "PIKE BOEMO", "Pamuk/pamuk karışım jakarlı", "Dolgusuz", "—", "Desenli, hafif, yıkanabilir", ["hafif", "desenli", "kolay_bakim"], "Pike Boemo")
e(P, "PIKE DAZZLE", "Pamuk karışım jakarlı", "Dolgusuz", "—", "Dokulu yüzey, hafif", ["hafif", "dokulu"], "Pike Dazzle")
e(P, "PIKE FARINA", "Kalın pamuk dokuma (muhtemelen muslin/gofre)", "Dolgusuz", "—", "Büyük ebat, premium, kalın ve yumuşak",
  ["premium", "kalin", "yumusak", "buyuk_ebat"], "Pike Farina")
e(P, "PIKE LORIS", "Pamuk karışım", "Dolgusuz", "—", "Hafif, ekonomik", ["hafif", "ekonomik"], "Pike Loris")
e(P, "PIKE REMUS", "Pamuk karışım", "Dolgusuz", "—", "Hafif, ekonomik", ["hafif", "ekonomik"], "Pike Remus")
e(P, "PIKE TKM (SOLVE)", "Pamuk pike + yastık kılıfı takımı", "Dolgusuz", "Takım (kılıflar)", "Set halinde, premium dokuma",
  ["premium", "takim"], "Pike Takımı Solve")

# ---------------------------------------------------------------- YASTIK
Y = "YASTIK"
def y(model, kumas, dolgu, oz, et, ad):
    e(Y, f"YASTIK ({model})", kumas, dolgu, "—", oz, et, ad)
y("AIRSMART", "Örme kumaş kılıf", "Hava kanallı (delikli) köpük/elyaf", "Yüksek hava sirkülasyonu, terletmez", ["serin", "terletmez", "nefes_alir"], "Airsmart Yastık")
y("ANTI STRES", "Karbon iplikli kumaş", "Silikonlu elyaf", "Statik elektriği azaltır, rahatlatıcı", ["antistatik", "rahatlatici", "yumusak"], "Anti Stres Yastık")
y("BAMBU", "Bambu viskon karışımlı kumaş", "Silikonlu elyaf", "Antibakteriyel, nem çeker, serin, yumuşak", ["antibakteriyel", "nem_ceker", "serin", "yumusak", "hijyen"], "Bambu Yastık")
y("BIOSALT", "Tuz mineralli kumaş", "Elyaf/visco", "Nem dengeleme, antibakteriyel iddiası", ["nem_ceker", "antibakteriyel", "premium", "visco"], "Biosalt Yastık")
y("BLACKSAND", "Volkanik kum mineralli kumaş", "Visco/elyaf", "Isı düzenleme, terapi amaçlı", ["isi_dengeleyici", "terapi", "premium", "visco"], "Blacksand Yastık")
y("BORJEN", "Bor mineralli kumaş", "Elyaf/visco", "Antibakteriyel, antifungal iddiası", ["antibakteriyel", "hijyen", "premium", "visco"], "Borjen Yastık")
y("CAPPADOCIA NATURA", "Doğal mineral/kil katkılı kumaş", "Doğal karışım dolgu", "Doğal içerik, nefes alır", ["dogal", "nefes_alir", "premium"], "Cappadocia Natura Yastık")
y("CLIMEXTRA", "Isı düzenleyici (PCM) kumaş", "Visco/elyaf", "Isı dengeleyici, terletmez", ["isi_dengeleyici", "terletmez", "serin", "premium", "visco"], "Climextra Yastık")
y("KAPOK", "Pamuk kumaş", "Kapok ağacı lifi", "Çok hafif, doğal, nem iter, alerjiye dost", ["hafif", "dogal", "alerji_dostu", "nem_iter"], "Kapok Yastık")
y("KAZ TUYU", "Tüy geçirmez sık pamuk kumaş", "Kaz tüyü/kuş tüyü", "Çok yumuşak, kabarık; alerji riski", ["yumusak", "kabarik", "alerji_riski", "premium"], "Kaz Tüyü Yastık")
y("MAGNASAND THERAPY", "Mineral/manyetik katkılı kumaş", "Visco", "Terapi amaçlı, boyun desteği", ["ortopedik", "boyun_destegi", "terapi", "premium", "visco"], "Magnasand Therapy Yastık")
y("MICROFIBER", "Polyester kumaş", "Polyester mikrolif", "Ekonomik, hafif, yıkanabilir, alerji yapmaz", ["ekonomik", "hafif", "kolay_bakim", "alerji_dostu"], "Microfiber Yastık")
y("MORBIDO", "Polyester kumaş", "Polyester elyaf", "En ekonomik, yumuşak", ["ekonomik", "yumusak"], "Morbido Yastık")
y("NORA", "Premium örme kumaş", "Visco/özel elyaf", "Konfor ve destek", ["premium", "boyun_destegi", "visco"], "Nora Yastık")
y("PAMUK", "%100 pamuk kumaş", "Pamuk dolgu", "Doğal, sert-sıkı, nefes alır", ["dogal", "sert", "nefes_alir"], "Pamuk Yastık")
y("PROFERA MICROFIBER", "Polyester kumaş", "Mikrolif", "Hafif, kabarık, kolay bakım", ["hafif", "kabarik", "kolay_bakim", "yumusak"], "Profera Microfiber Yastık")
y("ROOZY", "Örme kumaş", "Visco/elyaf", "Konfor yastığı", ["boyun_destegi", "visco"], "Roozy Yastık")
y("SLEEPGEL", "Serin tutan örme kumaş", "Jel katmanlı visco", "Soğutucu, ortopedik destek", ["serin", "terletmez", "ortopedik", "boyun_destegi", "premium", "visco"], "Sleepgel Yastık")
y("VISCOLORA", "Örme kılıf", "Visco (memory foam)", "Vücudun şeklini alır, boyun desteği", ["ortopedik", "boyun_destegi", "visco"], "Viscolora Yastık")
y("VISCOVERA", "Örme kılıf", "Visco (memory foam)", "Ortopedik, yavaş geri dönen yapı", ["ortopedik", "boyun_destegi", "visco", "sert"], "Viscovera Yastık")
y("YUN", "Pamuk kumaş", "Yün dolgu", "Isı dengeleyici, nem çeker", ["isi_dengeleyici", "dogal", "nem_ceker"], "Yün Yastık")
y("DOVIS", "Polyester/pamuk kumaş", "Elyaf", "Orta segment konfor", ["yumusak"], "Dovis Yastık")
y("MAYA GOLD", "Premium kumaş", "Visco/özel dolgu", "Premium konfor", ["premium", "visco", "boyun_destegi"], "Maya Gold Yastık")
y("VISCOBALANCE", "Örme kılıf", "Visco", "Dengeli sertlikte ortopedik destek", ["ortopedik", "boyun_destegi", "visco", "orta_sert"], "Viscobalance Yastık")

# ---------------------------------------------------------------- YASTIK KILIFI
YK = "YASTIK KILIFI"
e(YK, "YASTIK KILIFI PAMUK 2LI", "%100 pamuk", "—", "Zarf kapama", "Nefes alır, ekonomik", ["dogal", "nefes_alir", "ekonomik"], "Pamuk Yastık Kılıfı (2'li)")
e(YK, "YASTIK KILIFI PAMUK OXFORD 2LI", "%100 pamuk", "—", "Biyeli (çerçeveli) kenar", "Otel tipi şık görünüm", ["dogal", "otel_tipi", "sik"], "Pamuk Oxford Yastık Kılıfı (2'li)")
e(YK, "YASTIK KILIFI PAMUK BAGCIKLI 2LI", "%100 pamuk", "—", "Bağcık kapama", "Dekoratif kapanış", ["dogal", "dekoratif"], "Pamuk Bağcıklı Yastık Kılıfı (2'li)")

# ---------------------------------------------------------------- YORGAN
YO = "YORGAN"
e(YO, "YORGAN (ANTI STRES)", "Karbon iplikli kumaş", "Silikonlu elyaf", "Kapitone dikiş", "Antistatik, hafif", ["antistatik", "hafif"], "Anti Stres Yorgan")
e(YO, "YORGAN (BAMBU)", "Bambu viskon karışımlı kumaş", "Bambu lifi/elyaf", "Kapitone", "Antibakteriyel, serin, nem çeker", ["antibakteriyel", "serin", "nem_ceker", "hijyen"], "Bambu Yorgan")
e(YO, "YORGAN (KAPOK)", "Pamuk kumaş", "Kapok lifi", "Kapitone", "Çok hafif, doğal, alerjiye dost", ["hafif", "dogal", "alerji_dostu", "premium"], "Kapok Yorgan")
e(YO, "YORGAN (MICROFIBER)", "Polyester kumaş", "Mikrolif", "Kapitone", "Ekonomik, hafif, makinede yıkanır", ["ekonomik", "hafif", "kolay_bakim"], "Microfiber Yorgan")
e(YO, "YORGAN (PAMUK)", "%100 pamuk kumaş", "Pamuk dolgu", "Kapitone", "Ağır, çok sıcak tutar, doğal", ["sicak", "dogal", "agir"], "Pamuk Yorgan")
e(YO, "YORGAN (PROFERA MICROFIBER)", "Polyester/pamuk kumaş", "Mikrolif", "Kapitone", "Kabarık, kolay bakım", ["kabarik", "kolay_bakim", "yumusak"], "Profera Microfiber Yorgan")
e(YO, "YORGAN (YUN)", "Pamuk kumaş", "Yün dolgu", "Kapitone", "Isı dengeleyici, nem çeker", ["isi_dengeleyici", "dogal", "nem_ceker", "sicak"], "Yün Yorgan")
e(YO, "YORGAN (MICROLINE CIZGILI)", "Polyester kumaş", "Mikrolif", "Çizgili dikiş (dolgu kaymaz)", "Hafif, ekonomik", ["hafif", "ekonomik"], "Microline Çizgili Yorgan")
e(YO, "YORGAN SET SLEEPSOFT (YORGAN+YASTIK KILIFI)", "Polyester yumuşak kumaş", "Mikrolif yorgan", "+ yastık kılıfı", "Set, yumuşak tuşe", ["takim", "yumusak"], "Sleepsoft Yorgan Seti")
e(YO, "YORGAN SET DOWNY (YORGAN+YASTIK KILIFI) CK (SOMON-MAVI-ANTRASIT-EKRU)", "Polyester kumaş (renkli)", "Mikrolif", "+ yastık kılıfı", "Kabarık, renk seçenekli", ["takim", "kabarik", "renkli"], "Downy Yorgan Seti")
e(YO, "YORGAN SET MARIS (YOR+NEVRSM+Y.KILIFI)", "Pamuklu nevresim + yorgan", "Mikrolif", "+ nevresim + yastık kılıfı", "Komple set", ["takim", "komple_set"], "Maris Yorgan Seti")
e(YO, "YORGAN SET KILIS", "Pamuk/saten kumaş", "Yün/pamuk (geleneksel)", "Set", "Geleneksel el işi tarzı, ağır, çok sıcak", ["takim", "sicak", "agir", "dogal", "premium"], "Kilis Yorgan Seti")
e(YO, "UYKU SETI 4 MEVSIM KILIS", "Pamuk kumaş", "Yün/pamuk, iki katlı", "Çıtçıtla birleşen katlar", "Yaz-kış kullanım, katmanlı", ["dort_mevsim", "isi_dengeleyici", "dogal", "premium"], "4 Mevsim Kilis Uyku Seti")

# ---------------------------------------------------------------- NEVRESİM
N = "NEVRESIM"
e(N, "NEVRESIM TKM (ESPIGA)", "Pamuk dokuma (balıksırtı desen)", "—", "Nevresim + çarşaf + kılıf", "Dokulu, dayanıklı", ["dogal", "dayanikli", "dokulu"], "Espiga Nevresim Takımı")
e(N, "NEVRESIM TKM (VENTRA SOFT)", "Yumuşak tuşeli pamuk/mikro karışım", "—", "Takım", "Çok yumuşak, az buruşur", ["yumusak", "utu_istemez"], "Ventra Soft Nevresim Takımı")
e(N, "NEVRESIM TKM (ARMURLU) (ANTRASIT-BEJ-HARDAL-INDIGO)", "Armür dokuma pamuk", "—", "Takım", "Kabartma dokulu, kalın", ["dogal", "kalin", "dokulu"], "Armürlü Nevresim Takımı")
e(N, "NEVRESIM TKM (POLY-COTTON-2) (MIRA) TRIPOLI-ORBITAL", "Polyester-pamuk karışım", "—", "Takım", "Az buruşur, çabuk kurur, ekonomik", ["utu_istemez", "kolay_bakim", "ekonomik"], "Mira Poly-Cotton Nevresim Takımı")
e(N, "NEVRESIM TKM (RANFORCE-3) (LUMI) SAWON-SUNLIGHT-TROSIA", "%100 pamuk ranforce", "—", "Takım", "Sıkı dokuma, mat, dayanıklı", ["dogal", "dayanikli", "nefes_alir"], "Lumi Ranforce Nevresim Takımı")
e(N, "NEVRESIM TKM (JOVELYN)", "Pamuk saten (premium)", "—", "Takım", "Parlak, kaygan, lüks", ["saten", "premium", "parlak"], "Jovelyn Saten Nevresim Takımı")
e(N, "NEVRESIM TKM (ELY SATEN)", "Pamuk saten", "—", "Takım", "Parlak, yumuşak", ["saten", "parlak", "yumusak", "premium"], "Ely Saten Nevresim Takımı")
e(N, "NEVRESIM TKM (MARINE)", "Pamuk saten", "—", "Takım", "Premium, parlak", ["saten", "premium", "parlak"], "Marine Saten Nevresim Takımı")
e(N, "NEVRESIM TKM (SATEN)", "Pamuk saten", "—", "Takım", "Pürüzsüz, serin", ["saten", "serin", "premium"], "Saten Nevresim Takımı")
e(N, "NEVRESIM SETI (COMO)", "Pamuk/ranforce", "—", "Set", "Günlük kullanım", ["dogal", "gunluk"], "Como Nevresim Seti")
e(N, "NEVRESIM SETI (MUSLIN)", "Çok katlı pamuk müslin", "—", "Set", "Havadar, yıkandıkça yumuşar", ["dogal", "nefes_alir", "serin", "yumusak"], "Müslin Nevresim Seti")
e(N, "NEVRESIM SETI (NUVELLA)", "Pamuk karışım", "—", "Set", "Ekonomik", ["ekonomik"], "Nuvella Nevresim Seti")
e(N, "NEVRESIM SETI (ORLINA)", "Pamuk", "—", "Set", "Orta segment", ["dogal"], "Orlina Nevresim Seti")
for m in ["ADISA", "ANETTA", "RAVELLA", "TESSA", "UMORA"]:
    e(N, f"NEVRESIM SETI (RANFORCE) {m}", "%100 pamuk ranforce", "—", "Set", "Dayanıklı, nefes alır, ekonomik; desen farkı",
      ["dogal", "dayanikli", "nefes_alir", "ekonomik"], f"Ranforce Nevresim Seti {m.title()}")
e(N, "NEVRESIM SETI (VENTANA)", "Pamuk karışım", "—", "Set", "Desenli", ["desenli"], "Ventana Nevresim Seti")
e(N, "NEVRESIM TKM (DUANO SOFT)", "Yumuşak tuşeli pamuk karışım", "—", "Takım", "Yumuşak, az buruşur", ["yumusak", "utu_istemez"], "Duano Soft Nevresim Takımı")
for m in ["STRAIGHT", "CIRCLE", "STRIPE"]:
    e(N, f"NEVRESIM SETI (PAMUK TENCEL) {m}", "Pamuk + Tencel (lyocell)", "—", "Set", "Çok yumuşak, nem çeker, serin, çevre dostu",
      ["yumusak", "nem_ceker", "serin", "cevre_dostu", "dogal"], f"Pamuk Tencel Nevresim Seti {m.title()}")
e(N, "NEVRESIM TKM (PAMUK TENCEL) ARIUS", "Pamuk + Tencel (lyocell)", "—", "Takım", "Premium, ipeksi tuşe",
  ["premium", "yumusak", "serin", "cevre_dostu"], "Pamuk Tencel Arius Nevresim Takımı")

json.dump({"kaynak": "Bambi / Yataş Ev Tekstili – Ürün Malzeme Analizi (07.10.2026 fiyat listesi). Malzeme bilgileri ürün adlarına ve "
                     "malzemelerin genel özelliklerine dayanır; kesin içerik için üretici etiketi doğrulanmalıdır.",
           "urunler": K}, open("malzeme_bilgisi.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(K))
