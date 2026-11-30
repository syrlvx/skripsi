"""Panel regression: satu model gabungan per Y (IPM atau Kemiskinan) dengan delapan indikator pendidikan (Z-score) sebagai X,
efek tetap tahun, dan SE cluster-robust per kab/kota. Pemilihan FEM/REM memakai uji Hausman klasik; bila tidak valid
(selisih matriks kovarians tidak definit positif) dipakai uji Mundlak. Signifikansi: p < 0,05."""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from linearmodels.panel import PanelOLS, RandomEffects

from .preprocessing import RAW_COLS

ALPHA = 0.05
EFEK_TAHUN = True


def siapkan_xy(panel, y_col, x_cols):
    p = panel.dropna(subset=[y_col] + list(x_cols)).copy()
    p = p.set_index(["Kota_Kab", "Periode"])
    X = (p[x_cols] - p[x_cols].mean()) / p[x_cols].std(ddof=0)
    return p[y_col], X


def tambah_tahun(Z, idx):
    if EFEK_TAHUN:
        thn = pd.get_dummies(idx.get_level_values(1), prefix="th", drop_first=True).astype(float)
        thn.index = idx
        return pd.concat([Z, thn], axis=1)
    return Z


def hausman_klasik(fem, rem, nama_var):
    """Hausman klasik; bila selisih V_FE - V_RE tidak definit positif, hasil tidak bermakna (NaN, valid=False)."""
    b = fem.params[nama_var] - rem.params[nama_var]
    V = (fem.cov.loc[nama_var, nama_var] - rem.cov.loc[nama_var, nama_var]).values
    V = (V + V.T) / 2
    if not bool(np.all(np.linalg.eigvalsh(V) > 0)):
        return np.nan, np.nan, False
    stat = float(b.values @ np.linalg.inv(V) @ b.values)
    return stat, float(1 - stats.chi2.cdf(stat, df=len(nama_var))), True


def mundlak_p(y, X):
    """Uji Wald within = between pada model random effects within-between (setara uji Mundlak, cluster-robust)."""
    rata = X.groupby(level=0).transform("mean")
    W = (X - rata).add_suffix("_W")
    B = rata.add_suffix("_B")
    Z = tambah_tahun(sm.add_constant(pd.concat([W, B], axis=1)), X.index)
    res = RandomEffects(y, Z).fit(cov_type="clustered", cluster_entity=True)
    wn, bn = list(W.columns), list(B.columns)
    d = res.params[wn].values - res.params[bn].values
    V = (res.cov.loc[wn, wn].values + res.cov.loc[bn, bn].values
         - res.cov.loc[wn, bn].values - res.cov.loc[bn, wn].values)
    stat = float(d @ np.linalg.pinv(V) @ d)
    return stat, float(1 - stats.chi2.cdf(stat, len(wn)))


def r2_dalam(model, pilih):
    if pilih == "FEM":
        return float(model.rsquared)
    return float(getattr(model, "rsquared_within", np.nan))


def model_gabungan(panel, y_col, x_cols):
    y, X = siapkan_xy(panel, y_col, x_cols)
    fem_u = PanelOLS(y, X, entity_effects=True, time_effects=EFEK_TAHUN).fit()
    fem = PanelOLS(y, X, entity_effects=True, time_effects=EFEK_TAHUN).fit(cov_type="clustered", cluster_entity=True)
    Xr = tambah_tahun(sm.add_constant(X), X.index)
    rem_u = RandomEffects(y, Xr).fit()
    rem = RandomEffects(y, Xr).fit(cov_type="clustered", cluster_entity=True)
    h_stat, h_p, h_valid = hausman_klasik(fem_u, rem_u, list(X.columns))
    m_stat, m_p = mundlak_p(y, X)
    pilih = "FEM" if m_p < ALPHA else "REM"
    mdl = fem if pilih == "FEM" else rem
    baris = []
    for v in x_cols:
        k, p = float(mdl.params[v]), float(mdl.pvalues[v])
        sig = bool(p < ALPHA)
        baris.append({"indikator": v.replace("_", " "), "koef": k, "se": float(mdl.std_errors[v]), "p": p, "sig": sig,
                      "hubungan": ("Positif" if k > 0 else "Negatif") + " signifikan" if sig else "Tidak signifikan"})
    return {"Y": y_col, "model": pilih, "n_obs": int(mdl.nobs),
            "n_wilayah": int(X.index.get_level_values(0).nunique()),
            "r2_within": r2_dalam(mdl, pilih), "hausman_p": h_p, "hausman_valid": h_valid,
            "mundlak_p": m_p, "baris": baris}


def analisis_panel(panel):
    """Mengembalikan {"model": [{Y, model, n_obs, n_wilayah, r2_within, mundlak_p, baris, ringkas}], "galat": [...]}."""
    hasil = {"model": [], "galat": []}
    for y_col in ("IPM", "Kemiskinan"):
        try:
            m = model_gabungan(panel, y_col, list(RAW_COLS))
        except Exception as e:
            hasil["galat"].append(f"{y_col}: model tidak dapat dihitung ({type(e).__name__}).")
            continue
        pos = [b["indikator"] for b in m["baris"] if b["sig"] and b["koef"] > 0]
        neg = [b["indikator"] for b in m["baris"] if b["sig"] and b["koef"] < 0]
        if not pos and not neg:
            m["ringkas"] = f"Tidak ada indikator pendidikan yang berhubungan signifikan dengan {y_col} pada model gabungan."
        else:
            bagian = []
            if pos: bagian.append("hubungan positif: " + ", ".join(pos))
            if neg: bagian.append("hubungan negatif: " + ", ".join(neg))
            m["ringkas"] = f"Indikator signifikan terhadap {y_col} pada model gabungan: " + "; ".join(bagian) + "."
        hasil["model"].append(m)
    return hasil
