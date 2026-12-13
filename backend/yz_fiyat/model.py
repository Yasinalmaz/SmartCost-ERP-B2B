"""Yapay zekâ fiyat motoru: eğitim, değerlendirme ve tahmin.

- Fiyat tahmini: Random Forest, XGBoost ve LightGBM regresyonu karşılaştırılır; en düşük test hatalı model kullanılır.
- Maliyet kırılımı: malzeme, işçilik, aksesuar, genel gider ve üretim süresi için ayrı modeller.
- Benzer geçmiş işler: ölçeklenmiş özellik uzayında en yakın komşu (kNN) araması.
- Tahmin güveni: kantil regresyonla tahmin aralığı + en yakın işlere uzaklık + eğitim aralığı dışı kontrolü.
- Fiyat senaryoları: ekonomik / standart / premium ve normal / acil teslim için yeniden tahmin.
- Açıklanabilirlik: SHAP (TreeExplainer, aynı ürün tipinin geçmiş işleri referans alınarak).
- Başarı: ayrılmış test kümesinde MAE, MAPE, RMSE; 5 katlı çapraz doğrulama.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import tanim
from .tanim import (AKSESUARLAR, DOLGULAR, ISCILIK, KUMASLAR, MUSTERI, TIPLER, UYGUN, YAYLAR, formul_fiyati,
                    ozet_metni, tamamla)

KLASOR = Path(__file__).resolve().parent.parent / "veri" / "yz_fiyat"
VERI = KLASOR / "veriseti.csv"
MODEL_DOSYASI = KLASOR / "modeller.joblib"
KART = KLASOR / "model_karti.json"
SURUM = 5

SAYISAL = ["en_cm", "boy_cm", "yukseklik_cm", "alan_m2", "katman", "cekmece", "havuz", "dugme", "iscilik", "adet",
           "log_adet", "acil", "ay_once"]
KATEGORIK = {"tip": list(TIPLER), "kumas": list(KUMASLAR), "dolgu": list(DOLGULAR), "yay": list(YAYLAR),
             "musteri": list(MUSTERI)}
BILESENLER = ["malzeme", "iscilik", "aksesuar", "genel_gider"]
OZELLIK_ADI = {"en_cm": "En", "boy_cm": "Boy", "yukseklik_cm": "Yükseklik / kalınlık", "alan_m2": "Ölçü (alan)",
               "katman": "Konfor katmanı", "cekmece": "Çekmece sayısı", "havuz": "Havuzlu kapak", "dugme": "Kapitone düğme",
               "iscilik": "İşçilik seviyesi", "adet": "Adet", "acil": "Acil teslim", "ay_once": "Sipariş dönemi",
               "tip": "Ürün tipi", "kumas": "Kumaş", "dolgu": "Dolgu / sünger", "yay": "Yay sistemi", "musteri": "Müşteri tipi",
               "aksesuar": "Aksesuarlar"}


# =================================================================== özellik kodlama
def kodla(kayitlar: list[dict] | pd.DataFrame) -> pd.DataFrame:
    d = pd.DataFrame(kayitlar).copy()
    X = pd.DataFrame(index=d.index)
    for c in ["en_cm", "boy_cm", "yukseklik_cm", "katman", "cekmece", "dugme", "iscilik", "adet", "ay_once"]:
        X[c] = pd.to_numeric(d.get(c, 0), errors="coerce").fillna(0).astype(float)
    X["havuz"] = d["havuz"].map(lambda v: 1.0 if str(v).lower() in ("1", "true") else 0.0)
    X["acil"] = d["acil"].map(lambda v: 1.0 if str(v).lower() in ("1", "true") else 0.0)
    X["alan_m2"] = X["en_cm"] * X["boy_cm"] / 1e4
    X["log_adet"] = np.log(X["adet"].clip(lower=1))
    for alan, secenek in KATEGORIK.items():
        for s in secenek:
            X[f"{alan}={s}"] = (d[alan] == s).astype(float)
    aks = d["aksesuar"].map(lambda v: set(v) if isinstance(v, (list, set, tuple)) else set(str(v).split("+")) - {"", "nan"})
    for a in AKSESUARLAR:
        X[f"aksesuar={a}"] = aks.map(lambda s, a=a: 1.0 if a in s else 0.0)
    return X


def grup(kolon: str) -> str:
    return kolon.split("=")[0] if "=" in kolon else ("adet" if kolon == "log_adet" else ("alan_m2" if kolon in ("en_cm", "boy_cm") else kolon))


def metrikler(y, t) -> dict:
    y, t = np.asarray(y, float), np.asarray(t, float)
    e = t - y
    return {"MAE": round(float(np.mean(np.abs(e))), 2), "RMSE": round(float(np.sqrt(np.mean(e ** 2))), 2),
            "MAPE": round(float(np.mean(np.abs(e) / np.abs(y)) * 100), 2), "n": int(len(y))}


# =================================================================== eğitim
def _modeller():
    from lightgbm import LGBMRegressor
    from sklearn.ensemble import RandomForestRegressor
    from xgboost import XGBRegressor
    return {
        "Random Forest": lambda: RandomForestRegressor(n_estimators=300, min_samples_leaf=2, n_jobs=-1, random_state=7),
        "XGBoost": lambda: XGBRegressor(n_estimators=600, learning_rate=0.05, max_depth=6, subsample=0.85,
                                        colsample_bytree=0.85, random_state=7, n_jobs=4, verbosity=0),
        "LightGBM": lambda: LGBMRegressor(n_estimators=700, learning_rate=0.04, num_leaves=31, subsample=0.85,
                                          subsample_freq=1, colsample_bytree=0.85, random_state=7, verbose=-1),
    }


def egit(n: int = 5000, kaydet: bool = True, log=print) -> dict:
    import joblib
    from lightgbm import LGBMRegressor
    from sklearn.model_selection import KFold, train_test_split
    from sklearn.neighbors import NearestNeighbors
    from sklearn.preprocessing import StandardScaler

    from .veri_uret import kaydet as veri_kaydet

    t0 = time.time()
    damga = VERI.with_suffix(".surum")
    if VERI.exists() and (not damga.exists() or damga.read_text().strip() != str(SURUM)):
        VERI.unlink()                                   # fiyat tanımları değişti: veri seti yeniden üretilir
    if not VERI.exists():
        log("Veri seti üretiliyor...")
        veri_kaydet(VERI, n)
    damga.write_text(str(SURUM))
    d = pd.read_csv(VERI, keep_default_na=False)
    X = kodla(d)
    y = np.log(d["g_satis_fiyati"].values)
    tr, te = train_test_split(np.arange(len(d)), test_size=0.2, random_state=42)
    log(f"Veri: {len(d)} geçmiş iş · eğitim {len(tr)} · test {len(te)} · {X.shape[1]} özellik")

    # ---- 1) satış fiyatı: formül vs üç model
    karsilastirma = {"Formül (mevcut sistem)": metrikler(d["g_satis_fiyati"].values[te], d["f_satis_fiyati"].values[te])}
    egitilmis = {}
    for ad, yap in _modeller().items():
        m = yap().fit(X.iloc[tr], y[tr])
        tahmin = np.exp(m.predict(X.iloc[te]))
        karsilastirma[ad] = metrikler(d["g_satis_fiyati"].values[te], tahmin)
        egitilmis[ad] = m
        log(f"  {ad:<22} MAPE %{karsilastirma[ad]['MAPE']:.2f}")
    en_iyi = min(egitilmis, key=lambda a: karsilastirma[a]["MAPE"])
    log(f"Seçilen model: {en_iyi}")

    # 5 katlı çapraz doğrulama (seçilen model)
    cv = []
    for k_tr, k_te in KFold(5, shuffle=True, random_state=1).split(X):
        m = _modeller()[en_iyi]().fit(X.iloc[k_tr], y[k_tr])
        cv.append(metrikler(d["g_satis_fiyati"].values[k_te], np.exp(m.predict(X.iloc[k_te])))["MAPE"])

    # ürün tipine göre hata
    tahmin_te = np.exp(egitilmis[en_iyi].predict(X.iloc[te]))
    tip_hata = {}
    for tip in TIPLER:
        mask = d["tip"].values[te] == tip
        if mask.sum():
            tip_hata[tip] = {"ad": TIPLER[tip]["ad"], "n": int(mask.sum()),
                             "ai_MAPE": metrikler(d["g_satis_fiyati"].values[te][mask], tahmin_te[mask])["MAPE"],
                             "formul_MAPE": metrikler(d["g_satis_fiyati"].values[te][mask], d["f_satis_fiyati"].values[te][mask])["MAPE"]}

    # ---- 2) maliyet bileşenleri ve süre (LightGBM, log hedef)
    bilesen_model, bilesen_metrik = {}, {}
    for b in BILESENLER + ["uretim_suresi_gun"]:
        hedef = np.log1p(d[f"g_{b}"].values)
        m = LGBMRegressor(n_estimators=500, learning_rate=0.05, num_leaves=31, random_state=7, verbose=-1).fit(X.iloc[tr], hedef[tr])
        p = np.expm1(m.predict(X.iloc[te]))
        bilesen_model[b] = m
        gercek = d[f"g_{b}"].values[te]
        maske = gercek > 1   # aksesuarsız işlerde 0 TL'lik hedefin yüzde hatası tanımsız
        bilesen_metrik[b] = {"AI": metrikler(gercek[maske], p[maske]),
                             "Formül": metrikler(gercek[maske], d[f"f_{b}"].values[te][maske])}
    mal_ai = sum(np.expm1(bilesen_model[b].predict(X.iloc[te])) for b in BILESENLER)
    bilesen_metrik["maliyet"] = {"AI": metrikler(d["g_maliyet"].values[te], mal_ai),
                                 "Formül": metrikler(d["g_maliyet"].values[te], d["f_maliyet"].values[te])}

    # ---- 3) tahmin aralığı (kantil LightGBM) ve güven kalibrasyonu
    # konformal kantil regresyon (CQR): eğitimin %15'i aralığı kalibre etmek için ayrılır
    rng = np.random.RandomState(11)
    kal = rng.rand(len(tr)) < 0.15
    kantil = {q: LGBMRegressor(objective="quantile", alpha=q, n_estimators=400, learning_rate=0.05, verbose=-1,
                               random_state=7).fit(X.iloc[tr[~kal]], y[tr[~kal]]) for q in (0.1, 0.9)}
    e_kal = np.maximum(kantil[0.1].predict(X.iloc[tr[kal]]) - y[tr[kal]], y[tr[kal]] - kantil[0.9].predict(X.iloc[tr[kal]]))
    konformal = float(np.quantile(e_kal, min(1.0, 0.8 * (1 + 1 / kal.sum()))))
    olcek = StandardScaler().fit(X.iloc[tr])
    Z = olcek.transform(X)
    agirlik = _agirliklar(X.columns)
    Zw = Z * agirlik
    nn = NearestNeighbors(n_neighbors=6).fit(Zw[tr])
    uz_tr = nn.kneighbors(Zw[tr], 6)[0][:, 1:].mean(1)        # kendisi hariç
    ref_uzaklik = float(np.median(uz_tr))
    motor_gecici = {"kantil": kantil, "konformal": konformal, "nn": nn, "Zw_tr": Zw[tr], "ref_uzaklik": ref_uzaklik,
                    "sinirlar": {c: (float(X[c].iloc[tr].min()), float(X[c].iloc[tr].max())) for c in SAYISAL}}
    guven_te = np.array([_guven_hesapla(motor_gecici, X.iloc[[i]], Zw[[i]])["puan"] for i in te])
    hata_te = np.abs(tahmin_te - d["g_satis_fiyati"].values[te]) / d["g_satis_fiyati"].values[te] * 100
    kalibrasyon = []
    for ad, alt, ust in (("Yüksek (≥75)", 75, 101), ("Orta (50–75)", 50, 75), ("Düşük (<50)", 0, 50)):
        mk = (guven_te >= alt) & (guven_te < ust)
        kalibrasyon.append({"seviye": ad, "n": int(mk.sum()),
                            "MAPE": round(float(hata_te[mk].mean()), 2) if mk.sum() else None})
    q_lo = np.exp(kantil[0.1].predict(X.iloc[te]) - konformal)
    q_hi = np.exp(kantil[0.9].predict(X.iloc[te]) + konformal)
    kapsama = float(np.mean((d["g_satis_fiyati"].values[te] >= q_lo) & (d["g_satis_fiyati"].values[te] <= q_hi)) * 100)

    # ---- 4) SHAP: genel önem (test kümesi)
    import shap
    ornek = X.iloc[te].sample(min(400, len(te)), random_state=3)
    sv = shap.TreeExplainer(egitilmis["LightGBM"]).shap_values(ornek)
    onem = pd.Series(np.abs(sv).mean(0), index=X.columns).groupby(grup).sum().sort_values(ascending=False)
    genel_onem = [{"ozellik": OZELLIK_ADI.get(k, k), "deger": round(float(v), 4)} for k, v in onem.items() if k != "tip"][:10]

    kart = {
        "surum": SURUM, "egitim_tarihi": time.strftime("%Y-%m-%d %H:%M"), "sure_sn": round(time.time() - t0, 1),
        "veri": {"kayit": len(d), "egitim": len(tr), "test": len(te), "ozellik": int(X.shape[1]),
                 "kaynak": "Sentetik geçmiş iş simülasyonu (yz_fiyat/veri_uret.py)",
                 "tipler": {t: int((d['tip'] == t).sum()) for t in TIPLER},
                 "alanlar": ["ürün tipi", "en-boy-yükseklik", "kumaş", "dolgu/sünger", "yay", "konfor katmanı",
                             "çekmece / havuz kapağı", "kapitone düğme", "işçilik seviyesi", "aksesuarlar", "adet",
                             "acil teslim", "müşteri tipi", "sipariş dönemi", "gerçekleşen maliyet bileşenleri",
                             "üretim süresi", "satış fiyatı"]},
        "secilen_model": en_iyi, "hedef": "Birim satış fiyatı (₺, log dönüşümlü regresyon)",
        "karsilastirma": karsilastirma,
        "iyilesme_yuzde": round((1 - karsilastirma[en_iyi]["MAPE"] / karsilastirma["Formül (mevcut sistem)"]["MAPE"]) * 100, 1),
        "capraz_dogrulama": {"MAPE_ort": round(float(np.mean(cv)), 2), "MAPE_std": round(float(np.std(cv)), 2), "katlar": cv},
        "tip_bazinda": tip_hata, "bilesenler": bilesen_metrik,
        "guven": {"kalibrasyon": kalibrasyon, "aralik_kapsama_yuzde": round(kapsama, 1),
                  "aralik": "%80 tahmin aralığı (konformal kantil regresyon)",
                  "aciklama": "Güven puanı; %10–%90 kantil aralığının genişliği, en yakın 5 geçmiş işe uzaklık ve eğitim "
                              "aralığı dışında kalan değerlerden hesaplanır. 50'nin altında manuel kontrol önerilir."},
        "shap_genel_onem": genel_onem,
    }
    if kaydet:
        KLASOR.mkdir(parents=True, exist_ok=True)
        # çıkarım için yalnızca gereken modeller (Random Forest ve XGBoost sadece karşılaştırma içindir)
        joblib.dump({"surum": SURUM, "satis": egitilmis[en_iyi], "satis_ad": en_iyi, "lgbm": egitilmis["LightGBM"],
                     "bilesen": bilesen_model, "kantil": kantil, "konformal": konformal, "olcek": olcek, "agirlik": agirlik,
                     "kolonlar": list(X.columns), "nn": nn, "Zw_tr": Zw[tr], "ref_uzaklik": ref_uzaklik,
                     "sinirlar": motor_gecici["sinirlar"], "egitim_idx": tr}, MODEL_DOSYASI, compress=3)
        KART.write_text(json.dumps(kart, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"Bitti ({kart['sure_sn']} sn). Formül MAPE %{karsilastirma['Formül (mevcut sistem)']['MAPE']} → "
        f"{en_iyi} MAPE %{karsilastirma[en_iyi]['MAPE']}")
    return kart


def _agirliklar(kolonlar) -> np.ndarray:
    """Benzerlik aramasında ürün tipi ve ölçü daha belirleyici olsun."""
    w = []
    for c in kolonlar:
        g = grup(c)
        w.append({"tip": 3.0, "alan_m2": 1.5, "kumas": 1.2, "dolgu": 1.2, "yay": 1.2, "ay_once": 0.4,
                  "musteri": 0.6, "adet": 0.8}.get(g, 1.0))
    return np.array(w)


def _guven_hesapla(M, x: pd.DataFrame, zw: np.ndarray) -> dict:
    lo = float(M["kantil"][0.1].predict(x)[0]) - M.get("konformal", 0.0)
    hi = float(M["kantil"][0.9].predict(x)[0]) + M.get("konformal", 0.0)
    genislik = max(0.0, math.exp(hi) / math.exp(lo) - 1)               # göreli aralık genişliği
    uz = float(M["nn"].kneighbors(zw, 5)[0].mean())
    goreli_uz = uz / M["ref_uzaklik"]
    disarida = [c for c, (a, b) in M["sinirlar"].items() if c in x.columns and not (a - 1e-9 <= float(x[c].iloc[0]) <= b + 1e-9)]
    puan = 112 - 70 * min(genislik, 1.0) - 22 * max(0.0, goreli_uz - 1.0) - 25 * len(disarida)
    puan = float(min(98, max(3, puan)))
    return {"puan": round(puan), "aralik_genislik": genislik, "goreli_uzaklik": goreli_uz, "disarida": disarida,
            "alt": math.exp(lo), "ust": math.exp(hi)}


# =================================================================== çıkarım motoru
class FiyatMotoru:
    def __init__(self, log=print):
        self.log = log
        self.M = None
        self.kart = None
        self.veri = None
        self.hata = None

    def yukle(self, egit_gerekirse: bool = True) -> bool:
        try:
            import joblib
            if MODEL_DOSYASI.exists():
                M = joblib.load(MODEL_DOSYASI)
                if M.get("surum") == SURUM:
                    self.M = M
            if self.M is None and egit_gerekirse:
                self.log("Yapay zekâ fiyat modeli bulunamadı, eğitiliyor (bir kez, ~1 dk)...")
                egit(log=self.log)
                self.M = joblib.load(MODEL_DOSYASI)
            self.kart = json.loads(KART.read_text(encoding="utf-8"))
            self.veri = pd.read_csv(VERI, keep_default_na=False)
            self._shap = None
            self.hata = None
            return True
        except Exception as e:  # kütüphane eksik ya da sürüm uyumsuz: sistem formülle çalışmaya devam eder
            self.hata = f"{type(e).__name__}: {e}"
            self.log(f"Yapay zekâ fiyat motoru yüklenemedi: {self.hata}")
            self.M = None
            return False

    @property
    def hazir(self) -> bool:
        return self.M is not None

    # ------------------------------------------------------------------ temel tahmin
    def _x(self, s: dict) -> pd.DataFrame:
        k = dict(s)
        k.setdefault("ay_once", 0)
        X = kodla([k])
        return X[self.M["kolonlar"]]

    def _tahmin(self, s: dict) -> dict:
        x = self._x(s)
        satis = float(np.exp(self.M["satis"].predict(x)[0]))
        bil = {b: max(0.0, float(np.expm1(self.M["bilesen"][b].predict(x)[0]))) for b in BILESENLER}
        if not s.get("aksesuar"):
            bil["aksesuar"] = 0.0
        sure = max(1.0, float(np.expm1(self.M["bilesen"]["uretim_suresi_gun"].predict(x)[0])))
        return {"satis": satis, "bilesen": bil, "maliyet": sum(bil.values()), "sure": sure, "x": x}

    # ------------------------------------------------------------------ tam analiz
    def analiz(self, spec: dict, senaryo: bool = True, benzer: bool = True, aciklama: bool = True) -> dict:
        s = tamamla(spec)
        f = formul_fiyati(s)
        t = self._tahmin(s)
        zw = self.M["olcek"].transform(t["x"]) * self.M["agirlik"]
        g = _guven_hesapla(self.M, t["x"], zw)
        seviye = "yuksek" if g["puan"] >= 75 else ("orta" if g["puan"] >= 50 else "dusuk")
        uyarilar = []
        if seviye == "dusuk":
            uyarilar.append("Bu ürün için yeterli geçmiş veri yok, manuel kontrol önerilir.")
        if g["disarida"]:
            uyarilar.append("Eğitim verisinin dışında kalan değer: " +
                            ", ".join(OZELLIK_ADI.get(c, c) for c in g["disarida"]) + ".")
        fark = t["satis"] - f["satis_fiyati"]
        sonuc = {
            "spec": s, "ozet": ozet_metni(s), "adet": s["adet"],
            "formul": f,
            "ai": {"model": self.M["satis_ad"], "satis_fiyati": round(t["satis"], 2), "maliyet": round(t["maliyet"], 2),
                   "bilesenler": {b: round(v, 2) for b, v in t["bilesen"].items()},
                   "uretim_suresi_gun": round(t["sure"], 1),
                   "tahmini_marj_yuzde": round((t["satis"] / t["maliyet"] - 1) * 100, 1) if t["maliyet"] else None,
                   "aralik": {"alt": round(g["alt"], 2), "ust": round(g["ust"], 2)}},
            "fark": {"tutar": round(fark, 2), "yuzde": round(fark / f["satis_fiyati"] * 100, 1)},
            "guven": {"puan": g["puan"], "seviye": seviye, "uyarilar": uyarilar,
                      "goreli_uzaklik": round(g["goreli_uzaklik"], 2)},
            "toplam": {"formul": round(f["satis_fiyati"] * s["adet"], 2), "ai": round(t["satis"] * s["adet"], 2)},
            "model_ozet": self.model_ozeti(),
        }
        if benzer:
            sonuc["benzer_isler"] = self.benzer_isler(s, zw)
        if aciklama:
            sonuc["aciklama"] = self.acikla(s, t)
        if senaryo:
            sonuc["senaryolar"] = self.senaryolar(s)
        return sonuc

    def model_ozeti(self) -> dict:
        k = self.kart or {}
        sec = k.get("secilen_model")
        kar = k.get("karsilastirma", {})
        return {"model": sec, "ai_MAPE": kar.get(sec, {}).get("MAPE"),
                "formul_MAPE": kar.get("Formül (mevcut sistem)", {}).get("MAPE"), "kayit": k.get("veri", {}).get("kayit")}

    # ------------------------------------------------------------------ benzer geçmiş işler
    def benzer_isler(self, s: dict, zw: np.ndarray, k: int = 5) -> list[dict]:
        uz, idx = self.M["nn"].kneighbors(zw, 40)
        tr = self.M["egitim_idx"]
        sonuc = []
        for u, i in zip(uz[0], idx[0]):
            r = self.veri.iloc[int(tr[i])]
            if r["tip"] != s["tip"]:
                continue
            benzerlik = max(0.0, 100 * math.exp(-u / (2.5 * self.M["ref_uzaklik"])))
            spec = {c: r[c] for c in ("tip", "en_cm", "boy_cm", "yukseklik_cm", "kumas", "dolgu", "yay", "katman",
                                      "cekmece", "dugme", "iscilik", "adet", "musteri")}
            spec["havuz"] = str(r["havuz"]).lower() == "true"
            spec["acil"] = str(r["acil"]).lower() == "true"
            spec["aksesuar"] = [a for a in str(r["aksesuar"]).split("+") if a]
            sonuc.append({"is_no": r["is_no"], "ozet": ozet_metni(spec), "adet": int(r["adet"]),
                          "ay_once": int(r["ay_once"]), "musteri": MUSTERI[r["musteri"]],
                          "acil": spec["acil"], "satis_fiyati": round(float(r["g_satis_fiyati"]), 2),
                          "maliyet": round(float(r["g_maliyet"]), 2),
                          "uretim_suresi_gun": round(float(r["g_uretim_suresi_gun"]), 1),
                          "benzerlik": round(benzerlik)})
            if len(sonuc) >= k:
                break
        return sonuc

    # ------------------------------------------------------------------ SHAP açıklaması
    def acikla(self, s: dict, t: dict | None = None, en_fazla: int = 5) -> dict:
        import shap
        t = t or self._tahmin(s)
        if self._shap is None:
            self._shap = {}
        if s["tip"] not in self._shap:
            tr = self.M["egitim_idx"]
            ayni = self.veri.iloc[tr]
            ayni = ayni[ayni["tip"] == s["tip"]].sample(min(100, int((ayni["tip"] == s["tip"]).sum())), random_state=5)
            arka = kodla(ayni)[self.M["kolonlar"]]
            self._shap[s["tip"]] = (shap.TreeExplainer(self.M["lgbm"], data=arka, feature_perturbation="interventional"),
                                    float(np.exp(np.mean(self.M["lgbm"].predict(arka)))))
        exp, taban = self._shap[s["tip"]]
        sv = exp.shap_values(t["x"])[0]
        gruplu = pd.Series(sv, index=self.M["kolonlar"]).groupby(grup).sum()
        fiyat = t["satis"]
        etkiler = []
        for g_ad, phi in gruplu.items():
            if g_ad == "tip" or abs(phi) < 0.01:
                continue
            tl = fiyat - fiyat * math.exp(-phi)     # bu özellik ortalama değerinde olsaydı fiyat ne kadar değişirdi
            etkiler.append({"ozellik": OZELLIK_ADI.get(g_ad, g_ad), "deger": self._deger_metni(g_ad, s),
                            "etki_tl": round(tl, 2), "etki_yuzde": round((math.exp(phi) - 1) * 100, 1)})
        etkiler.sort(key=lambda e: -abs(e["etki_tl"]))
        artiran = [e for e in etkiler if e["etki_tl"] > 0][:3]
        azaltan = [e for e in etkiler if e["etki_tl"] < 0][:3]
        cumle = ""
        if artiran:
            cumle = "Fiyatı en çok artıran faktörler: " + ", ".join(f"{e['deger']}" for e in artiran) + "."
        if azaltan:
            cumle += (" " if cumle else "") + "Fiyatı düşüren: " + ", ".join(f"{e['deger']}" for e in azaltan) + "."
        return {"yontem": "SHAP (TreeExplainer)", "referans": f"Geçmiş {TIPLER[s['tip']]['ad'].lower()} işlerinin ortalaması",
                "referans_fiyat": round(taban, 2), "etkiler": etkiler[:en_fazla * 2], "cumle": cumle}

    @staticmethod
    def _deger_metni(g: str, s: dict) -> str:
        if g == "kumas":
            return f"{KUMASLAR[s['kumas']].lower()} kumaş"
        if g == "dolgu":
            return DOLGULAR[s["dolgu"]].lower()
        if g == "yay":
            return YAYLAR[s["yay"]].lower()
        if g == "alan_m2":
            return f"{s['en_cm']:g}x{s['boy_cm']:g} cm ölçü"
        if g == "yukseklik_cm":
            return f"{s['yukseklik_cm']:g} cm yükseklik"
        if g == "adet":
            return f"{s['adet']} adet"
        if g == "iscilik":
            return tanim.ISCILIK_METIN[s["iscilik"]]
        if g == "aksesuar":
            return ("aksesuarlar (" + ", ".join(AKSESUARLAR[a].lower() for a in s["aksesuar"]) + ")") if s["aksesuar"] else "aksesuarsız"
        if g == "dugme":
            return f"{s['dugme']} kapitone düğme" if s["dugme"] else "düğmesiz"
        if g == "cekmece":
            return f"{s['cekmece']} çekmece" if s["cekmece"] else "çekmecesiz"
        if g == "havuz":
            return "havuzlu kapak" if s["havuz"] else "havuzsuz"
        if g == "acil":
            return "acil teslim" if s["acil"] else "normal teslim"
        if g == "musteri":
            return f"{MUSTERI[s['musteri']].lower()} müşterisi"
        if g == "katman":
            return f"{s['katman']} konfor katmanı"
        if g == "ay_once":
            return "güncel malzeme fiyatları (geçmiş işlere göre)"
        return g

    # ------------------------------------------------------------------ senaryolar
    def senaryolar(self, s: dict) -> list[dict]:
        u = UYGUN[s["tip"]]
        ucuz_kumas = min(u["kumas"], key=lambda k: tanim.FIYAT["kumas"][k])
        pahali_kumas = max(u["kumas"], key=lambda k: tanim.FIYAT["kumas"][k])

        def dolgu_fiyat(d):
            return tanim.FIYAT["sunger"].get(d) or tanim.FIYAT["elyaf"].get(d, 0) * 10

        dolgular = [d for d in u["dolgu"] if d != "yok"] or ["yok"]
        ucuz_dolgu, pahali_dolgu = min(dolgular, key=dolgu_fiyat), max(dolgular, key=dolgu_fiyat)
        ekonomik = dict(s, kumas=ucuz_kumas, dolgu=ucuz_dolgu if s["dolgu"] != "yok" else "yok", iscilik=1,
                        aksesuar=[a for a in s["aksesuar"] if a in ("fermuar", "amortisor")],
                        yay="bonel" if s["tip"] == "yatak" else "yok", dugme=min(s["dugme"], 24), acil=False)
        premium = dict(s, kumas=pahali_kumas, dolgu=pahali_dolgu if s["dolgu"] != "yok" else "yok", iscilik=3,
                       aksesuar=sorted(set(s["aksesuar"]) | set(u["aksesuar"][:2])),
                       yay="cift_paket" if s["tip"] == "yatak" else "yok",
                       dugme=max(s["dugme"], 60) if s["tip"] == "baslik" else s["dugme"])
        liste = [("Ekonomik", ekonomik), ("Standart (sizin seçiminiz)", s), ("Premium", premium)]
        if not s["acil"]:
            liste.append(("Acil teslim", dict(s, acil=True)))
        else:
            liste.append(("Normal teslim", dict(s, acil=False)))
        sonuc = []
        for ad, sp in liste:
            sp = tamamla(sp)
            t = self._tahmin(sp)
            sonuc.append({"ad": ad, "ozet": ozet_metni(sp), "spec": sp, "satis_fiyati": round(t["satis"], 2),
                          "maliyet": round(t["maliyet"], 2), "uretim_suresi_gun": round(t["sure"], 1),
                          "formul_fiyati": formul_fiyati(sp)["satis_fiyati"], "toplam": round(t["satis"] * sp["adet"], 2)})
        return sonuc


if __name__ == "__main__":   # python -m yz_fiyat.model  -> veri setini (yoksa) üretir, modelleri eğitir, model kartını yazar
    egit()
