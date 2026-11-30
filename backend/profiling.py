"""Profil cluster, tren per tahun per cluster, dan narasi profiling."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .clustering import png_b64
from .preprocessing import RAW_COLS

STAT = "median"          # statistik garis pada grafik tren: "median" atau "mean"
AMBANG_STABIL = 2.0      # |perubahan %| di bawah ini dianggap relatif stabil


def fid(x, d=0):
    """Format angka gaya Indonesia (titik ribuan, koma desimal)."""
    if x is None or (isinstance(x, (float, np.floating)) and np.isnan(x)):
        return "n/a"
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def profil_cluster(base, label):
    d = base.join(label)
    n = d.groupby("Cluster").size().rename("N_wilayah")
    rata = d.groupby("Cluster")[RAW_COLS].mean()
    return d, n, rata


def tabel_tren(agg, label, jenjang):
    d = agg.merge(label.rename("Cluster").reset_index(), on="Kota_Kab", how="inner")
    out = []
    for c, g in d.groupby("Cluster"):
        for t, gg in g.groupby("Periode"):
            for ind in RAW_COLS:
                s = gg[ind]
                out.append({"Jenjang": jenjang, "Cluster": c, "Periode": t, "Indikator": ind,
                            "Mean": s.mean(), "Median": s.median(),
                            "Q1": s.quantile(.25), "Q3": s.quantile(.75), "N": len(s)})
    return pd.DataFrame(out)


def gambar_tren(tab, judul, stat=STAT, ncols=4):
    col = "Median" if stat == "median" else "Mean"
    n = len(RAW_COLS); nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(4.2 * ncols, 3.4 * nrows), squeeze=False)
    warna = plt.cm.tab10.colors
    for ax, kol in zip(axes.ravel(), RAW_COLS):
        sub = tab[tab["Indikator"] == kol]
        for i, (c, g) in enumerate(sub.groupby("Cluster")):
            g = g.sort_values("Periode")
            ax.plot(g["Periode"], g[col], marker="o", color=warna[i % 10], label=f"Cluster {c}")
            ax.fill_between(g["Periode"], g["Q1"], g["Q3"], color=warna[i % 10], alpha=0.12)
        ax.set_title(kol, fontsize=10)
        ax.set_xlabel("Tahun", fontsize=8); ax.set_ylabel(stat.capitalize(), fontsize=8)
        ax.set_xticks(sorted(sub["Periode"].unique())); ax.tick_params(labelsize=8)
        ax.grid(alpha=0.3)
    for ax in axes.ravel()[:n]:                      # legend di tiap subplot
        handles, _ = ax.get_legend_handles_labels()
        if handles:
            ax.legend(fontsize=7, title="Cluster", title_fontsize=7, loc="best")
    for ax in axes.ravel()[n:]:
        ax.set_visible(False)
    fig.suptitle(judul, fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    return png_b64(fig, dpi=100)


def arah_tren(serie, ambang=AMBANG_STABIL):
    """Kembalikan (arah, pola, persen perubahan) dari deret nilai per tahun."""
    v = np.asarray(serie, dtype=float)
    if np.isnan(v).any() or len(v) < 2:
        return "tidak tersedia", "-", np.nan
    d = np.diff(v)
    pola = "naik setiap tahun" if (d > 0).all() else "turun setiap tahun" if (d < 0).all() else "berfluktuasi"
    if v[0] == 0:
        return ("naik (dari 0)" if v[-1] > 0 else "tetap 0"), pola, np.nan
    pct = (v[-1] / v[0] - 1) * 100
    arah = "relatif stabil" if abs(pct) < ambang else ("naik" if pct > 0 else "turun")
    return arah, pola, pct


def analisis_indikator(tab, stat=STAT):
    col = "Median" if stat == "median" else "Mean"
    rows = []
    for ind in RAW_COLS:
        w = tab[tab["Indikator"] == ind].pivot(index="Periode", columns="Cluster", values=col).sort_index()
        rata = w.mean()
        urut = rata.sort_values(ascending=False).index.tolist()
        K = len(urut); t0, t1 = w.index.min(), w.index.max()
        konsisten = bool((w.idxmax(axis=1) == urut[0]).all() and (w.idxmin(axis=1) == urut[-1]).all())
        for c in w.columns:
            arah, pola, pct = arah_tren(w[c])
            peringkat = urut.index(c) + 1
            kali = rata[c] / rata.min() if rata.min() > 0 else np.nan
            rows.append({"Indikator": ind, "Cluster": c, "Peringkat_level": peringkat, "Jumlah_cluster": K,
                         "Level_rata2": rata[c], "Kali_terhadap_cluster_terendah": kali,
                         "Tahun_awal": t0, "Nilai_awal": w.loc[t0, c], "Tahun_akhir": t1, "Nilai_akhir": w.loc[t1, c],
                         "Perubahan_persen": pct, "Arah": arah, "Pola": pola,
                         "Urutan_antar_cluster_konsisten": "Ya" if konsisten else "Tidak"})
    return pd.DataFrame(rows)


def narasi_jenjang(jenjang, n, ai):
    """Paragraf profiling per cluster (teks biasa, tanpa markdown)."""
    K = len(n); total = int(n.sum()); paragraf = []
    for c in sorted(n.index):
        a = ai[ai.Cluster == c]
        tinggi = a[a.Peringkat_level == 1]["Indikator"].tolist()
        rendah = a[a.Peringkat_level == K]["Indikator"].tolist()
        level = []
        if tinggi: level.append("level tertinggi pada " + ", ".join(tinggi))
        if rendah: level.append("level terendah pada " + ", ".join(rendah))
        level_txt = (("memiliki " + "; ".join(level)) if level
                     else "berada di posisi menengah pada seluruh indikator (tidak ada yang tertinggi atau terendah)")
        ada = a.dropna(subset=["Perubahan_persen"]).copy()
        ada["abs"] = ada["Perubahan_persen"].abs()
        besar = ada.sort_values("abs", ascending=False).head(3)
        besar_txt = ", ".join(f"{r.Indikator} {r.Arah.replace('relatif ', '')} {fid(abs(r.Perubahan_persen), 1)}%"
                              for r in besar.itertuples())
        stabil = ada[ada["Arah"] == "relatif stabil"]["Indikator"].tolist()
        dari_nol = a[a["Arah"].str.contains("dari 0")]["Indikator"].tolist()
        tren_txt = f"Perubahan terbesar: {besar_txt}."
        if stabil: tren_txt += f" Relatif stabil (<{AMBANG_STABIL:g}%): {', '.join(stabil)}."
        if dari_nol: tren_txt += f" {', '.join(dari_nol)} tercatat 0 pada tahun awal sehingga persen perubahan tidak dihitung."
        paragraf.append({"judul": f"Cluster {c} ({jenjang}; {int(n[c])} wilayah, {100 * n[c] / total:.1f}%)",
                         "isi": f"Cluster ini {level_txt}. {tren_txt}"})
    return paragraf
