"""Alur analisis per jenjang. Jumlah cluster (K) dipilih pengguna; pra-pemrosesan dan panel regression tidak bergantung pada K sehingga hasilnya disimpan di cache."""
import os

from . import preprocessing as pre
from .preprocessing import RAW_COLS
from .clustering import hierarchical
from .peta import data_peta
from .profiling import profil_cluster, tabel_tren, gambar_tren, analisis_indikator, narasi_jenjang, STAT, fid
from .regresi import analisis_panel

K_DEFAULT, K_MIN, K_MAX = 3, 2, 10
_dasar = {}   # jenjang -> {"key": ..., "data": ...}


def _periode(agg):
    t = sorted(int(x) for x in agg["Periode"].dropna().unique())
    return f"{t[0]}–{t[-1]}" if t[0] != t[-1] else str(t[0])


LABEL_IND = {"Sekolah": "Sekolah", "Siswa": "Siswa", "Mengulang": "Mengulang", "Putus_Sekolah": "Putus Sekolah",
             "Guru": "Kepala Sekolah & Guru", "Tendik": "Tenaga Kependidikan", "Rombel": "Rombel", "Ruang_Kelas": "Ruang Kelas"}


def karakter_cluster(c, K, rata, n):
    """Ringkasan karakteristik satu cluster (teks pendek) dari rata-rata indikator antar cluster."""
    skala = "terkecil" if c == 1 else ("terbesar" if c == K else "menengah")
    tinggi = [LABEL_IND[i] for i in rata.columns if K > 1 and rata[i].idxmax() == c]
    rendah = [LABEL_IND[i] for i in rata.columns if K > 1 and rata[i].idxmin() == c]
    r = rata.loc[c]
    teks = (f"Cluster {c} berisi {int(n[c])} wilayah dengan skala sistem pendidikan {skala} di antara {K} cluster. "
            f"Rata-rata per kab/kota: {fid(r['Siswa'])} siswa, {fid(r['Sekolah'])} sekolah, {fid(r['Guru'])} guru, "
            f"{fid(r['Rombel'])} rombel.")
    n_ind = len(rata.columns)
    if tinggi: teks += " Nilai tertinggi antar cluster pada " + ("seluruh indikator." if len(tinggi) == n_ind else ", ".join(tinggi) + ".")
    if rendah: teks += " Nilai terendah antar cluster pada " + ("seluruh indikator." if len(rendah) == n_ind else ", ".join(rendah) + ".")
    return teks


def karakter_singkat(c, K, rata):
    """Karakteristik singkat cluster untuk kartu ringkasan, mis. 'Skala terkecil'."""
    skala = "terkecil" if c == 1 else ("terbesar" if c == K else "menengah")
    n_ind = len(rata.columns)
    tinggi = [LABEL_IND[i] for i in rata.columns if K > 1 and rata[i].idxmax() == c]
    rendah = [LABEL_IND[i] for i in rata.columns if K > 1 and rata[i].idxmin() == c]
    teks = f"Skala {skala}"
    if len(tinggi) == n_ind: teks += " · semua indikator tertinggi"
    elif len(rendah) == n_ind: teks += " · semua indikator terendah"
    elif tinggi: teks += " · tertinggi: " + ", ".join(tinggi[:2]) + (" dll." if len(tinggi) > 2 else "")
    elif rendah: teks += " · terendah: " + ", ".join(rendah[:2]) + (" dll." if len(rendah) > 2 else "")
    return teks


def batas_k(k, n_wilayah=None):
    try:
        k = int(k)
    except (TypeError, ValueError):
        k = K_DEFAULT
    atas = K_MAX if n_wilayah is None else min(K_MAX, max(K_MIN, n_wilayah - 1))
    return max(K_MIN, min(atas, k))


def _siapkan_dasar(jenjang, path, path_ipm, path_kem):
    """Bagian yang tidak bergantung pada K: pra-pemrosesan + panel regression (dihitung sekali per set file)."""
    key = (path, os.path.getmtime(path), path_ipm, os.path.getmtime(path_ipm), path_kem, os.path.getmtime(path_kem))
    if _dasar.get(jenjang, {}).get("key") == key:
        return _dasar[jenjang]["data"]
    raw = pre.load_raw(path)
    agg, _, _ = pre.praproses_pendidikan(raw, jenjang)
    seimbang, n_tdk_lengkap = pre.panel_seimbang(agg)
    valid_keys = set(agg["Kota_Kab"].map(pre.match_key))
    ipm = pre.load_ipm_kemiskinan(path_ipm, "IPM", valid_keys, jenjang)
    kem = pre.load_ipm_kemiskinan(path_kem, "Kemiskinan", valid_keys, jenjang)
    panel = pre.susun_data_panel(agg, ipm, kem)
    data = {"agg": agg, "base": pre.fitur_rata_rata(agg), "prov": pre.provinsi_per_wilayah(agg),
            "seimbang": seimbang, "n_tdk_lengkap": n_tdk_lengkap, "regresi": analisis_panel(panel)}
    _dasar[jenjang] = {"key": key, "data": data}
    return data


def jalankan_analisis(jenjang_files, path_ipm, path_kem, ks=None):
    """jenjang_files: {"SD": path, ...}; ks: {"SD": 3, ...} (opsional). Mengembalikan {jenjang: hasil}."""
    ks = ks or {}
    hasil = {}
    for jenjang, path in jenjang_files.items():
        d = _siapkan_dasar(jenjang, path, path_ipm, path_kem)
        agg, base = d["agg"], d["base"]
        k = batas_k(ks.get(jenjang), len(base))

        cl = hierarchical(base, jenjang, k)
        label = cl["label"]

        _, n, rata = profil_cluster(base, label)
        tren = tabel_tren(agg, label, jenjang)
        narasi = narasi_jenjang(jenjang, n, analisis_indikator(tren))

        profil_tbl = rata.round(1).copy()
        profil_tbl.insert(0, "N_wilayah", n)
        ringkas = [{"cluster": int(c), "n": int(n[c]), "sekolah": float(rata.loc[c, "Sekolah"]),
                    "siswa": float(rata.loc[c, "Siswa"]),
                    "singkat": karakter_singkat(c, k, rata)} for c in n.index]
        tahun_list = sorted(int(t) for t in agg["Periode"].unique())
        per_tahun = {nm: g.set_index("Periode") for nm, g in agg.groupby("Kota_Kab")}
        wilayah = []
        for nm, c in label.sort_index().items():
            pr = d["prov"].get(nm, "-")
            g = per_tahun[nm]
            wilayah.append({"nama": nm, "provinsi": pr if isinstance(pr, str) else "-", "cluster": int(c),
                            "nilai": [float(base.loc[nm, i]) for i in RAW_COLS],
                            "tahun": [[None if t not in g.index else float(g.loc[t, i]) for t in tahun_list] for i in RAW_COLS]})
        klaster = {int(c): {"n": int(n[c]), "rata": [float(rata.loc[c, i]) for i in RAW_COLS],
                            "karakter": karakter_cluster(c, k, rata, n)} for c in n.index}
        info_ind = {"kode": RAW_COLS, "label": [LABEL_IND[i] for i in RAW_COLS], "tahun": tahun_list}
        peta, peta_tak_cocok = data_peta(label, base["Siswa"], d["prov"])

        hasil[jenjang] = {
            "davies_bouldin": cl["davies_bouldin"], "img_evaluasi": cl["img_evaluasi"],
            "klaster": klaster, "info_ind": info_ind,
            "k": k, "k_min": K_MIN, "k_max": batas_k(K_MAX, len(base)), "n_wilayah": len(base),
            "periode": _periode(agg), "seimbang": d["seimbang"], "n_tdk_lengkap": d["n_tdk_lengkap"],
            "silhouette": cl["silhouette"], "img_dendro": cl["img_dendro"],
            "img_tren": gambar_tren(tren, f"Tren indikator pendidikan per cluster - {jenjang} "
                                          f"(garis = {STAT}, pita = Q1–Q3)"),
            "profil": profil_tbl.reset_index().to_dict("records"),
            "ringkas": ringkas, "wilayah": wilayah, "narasi": narasi,
            "peta": peta, "peta_tak_cocok": peta_tak_cocok,
            "regresi": d["regresi"],
        }
    return hasil
