"""Hierarchical Clustering (Ward). Jumlah cluster (K) dipilih pengguna."""
import base64, io
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score, davies_bouldin_score
from scipy.cluster.hierarchy import dendrogram, linkage, fcluster


def png_b64(fig, dpi=110):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def label_urut(Z, k, ukuran):
    """Potong dendrogram pada k cluster; beri label 1..k berurutan menurut rata-rata 'ukuran'
    (Cluster 1 = rata-rata jumlah siswa terkecil)."""
    lab = fcluster(Z, k, criterion="maxclust")
    urutan = pd.Series(np.asarray(ukuran, dtype=float)).groupby(lab).mean().sort_values().index
    peta = {lama: baru for baru, lama in enumerate(urutan, start=1)}
    return np.array([peta[l] for l in lab])


def gambar_dendrogram(Z, jenjang, n, k):
    fig, ax = plt.subplots(figsize=(12, 4))
    dendrogram(Z, no_labels=True, color_threshold=Z[-(k - 1), 2], ax=ax)
    ax.axhline(Z[-(k - 1), 2], color="red", ls="--", lw=1, label=f"Garis potong K={k}")
    ax.set_title(f"Dendrogram Ward - {jenjang} (n={n})")
    ax.set_xlabel("Kab/kota"); ax.set_ylabel("Jarak Ward")
    ax.plot([], [], color="gray", lw=2, label="Cabang berwarna = kelompok pada K terpilih")
    ax.legend(fontsize=8, loc="upper right")
    fig.tight_layout()
    return png_b64(fig)


def evaluasi_k(Xz, Z, kmax):
    """Silhouette dan Davies-Bouldin untuk K = 2..kmax pada hasil Ward yang sama."""
    ev = []
    for kk in range(2, kmax + 1):
        lab = fcluster(Z, kk, criterion="maxclust")
        if len(set(lab)) < 2:
            continue
        ev.append({"K": kk, "Silhouette": float(silhouette_score(Xz, lab)),
                   "Davies_Bouldin": float(davies_bouldin_score(Xz, lab))})
    return pd.DataFrame(ev)


def gambar_evaluasi(ev, jenjang, k):
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.4))
    spesifik = [("Silhouette", "tab:blue", "Silhouette (makin tinggi makin baik)"),
                ("Davies_Bouldin", "tab:red", "Davies-Bouldin (makin rendah makin baik)")]
    for ax, (kol, warna, label) in zip(axes, spesifik):
        ax.plot(ev["K"], ev[kol], "o-", color=warna, label=label)
        if k in set(ev["K"]):
            ax.plot([k], [float(ev.loc[ev["K"] == k, kol].iloc[0])], "o", ms=12, mfc="none", mec="black", mew=1.8)
        ax.axvline(k, color="gray", ls=":", label=f"K terpilih = {k}")
        ax.set_xlabel("Jumlah cluster (K)"); ax.set_ylabel(kol.replace("_", "-"))
        ax.set_xticks(list(ev["K"])); ax.grid(alpha=0.3); ax.legend(fontsize=8, loc="best")
    fig.suptitle(f"Evaluasi jumlah cluster - {jenjang}", fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    return png_b64(fig)


def hierarchical(base, jenjang, k, kmax=10):
    """base: DataFrame rata-rata indikator (indeks = Kota_Kab). Z-score + Ward/Euclidean, dipotong pada k cluster."""
    Xz = StandardScaler().fit_transform(base.values)
    Z = linkage(Xz, method="ward", metric="euclidean")
    lab = pd.Series(label_urut(Z, k, base["Siswa"].values), index=base.index, name="Cluster")
    ev = evaluasi_k(Xz, Z, min(kmax, len(base) - 1))
    return {"Z": Z, "label": lab, "silhouette": float(silhouette_score(Xz, lab.values)),
            "davies_bouldin": float(davies_bouldin_score(Xz, lab.values)),
            "img_dendro": gambar_dendrogram(Z, jenjang, len(base), k),
            "img_evaluasi": gambar_evaluasi(ev, jenjang, k)}
