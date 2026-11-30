"""Pra-pemrosesan data pendidikan, IPM, dan Kemiskinan."""
import re
import numpy as np
import pandas as pd

# Konfigurasi
RAW_COLS = ["Sekolah", "Siswa", "Mengulang", "Putus_Sekolah", "Guru", "Tendik", "Rombel", "Ruang_Kelas"]
KOLOM_KEJADIAN = ["Mengulang", "Putus_Sekolah"]          # kosong = 0 kejadian
GROUP_COLS = ["Periode", "Provinsi", "Kota_Kab"]
RENAME_MAP = {
    "Periode": "Periode",
    "Provinsi": "Provinsi",
    "Wilayah": "Provinsi",                               # format data lama memakai nama kolom 'Wilayah'
    "Kota/Kab": "Kota_Kab",
    "Status Sekolah": "Status_Sekolah",
    "Sekolah": "Sekolah",
    "Siswa": "Siswa",
    "Mengulang": "Mengulang",
    "Putus Sekolah": "Putus_Sekolah",
    "Kepala Sekolah dan Guru": "Guru",
    "Tenaga Kependidikan": "Tendik",
    "Rombel": "Rombel",
    "Ruang Kelas": "Ruang_Kelas",
}
ALIAS_WILAYAH = {                                       # perbaikan penulisan nama antar sumber data (nama variasi -> nama data pendidikan)
    "KOTA BARU": "KAB. KOTABARU",
    "KAB. KEP. SERIBU": "KAB. ADM. KEP. SERIBU", "KAB. KEPULAUAN SERIBU": "KAB. ADM. KEP. SERIBU",
    "KAB. TOBA SAMOSIR": "KAB. TOBA", "KAB. MAMUJU UTARA": "KAB. PASANGKAYU",
    "KAB. MALUKU TENGGARA BARAT": "KAB. KEPULAUAN TANIMBAR",
    "KAB. SIAU TAGULANDANG BIARO": "KAB. KEP. SIAU TAGULANDANG BIARO",
    "KOTA JAKARTA BARAT": "KOTA ADM. JAKARTA BARAT", "KOTA JAKARTA PUSAT": "KOTA ADM. JAKARTA PUSAT",
    "KOTA JAKARTA SELATAN": "KOTA ADM. JAKARTA SELATAN", "KOTA JAKARTA TIMUR": "KOTA ADM. JAKARTA TIMUR",
    "KOTA JAKARTA UTARA": "KOTA ADM. JAKARTA UTARA",
    "KOTA MAKASAR": "KOTA MAKASSAR", "KOTA PADANGSIDIMPUAN": "KOTA PADANG SIDEMPUAN",
}
KATA_HEADER = ("Periode", "Provinsi|Wilayah", "Kota/Kab", "Sekolah", "Siswa")


# Pembacaan file
def load_raw(path, max_baris=15, min_cocok=3):
    """Baca Excel; baris header dideteksi otomatis (baris dengan paling banyak kolom wajib)."""
    prev = pd.read_excel(path, header=None, nrows=max_baris)
    header = None
    for i in range(len(prev)):
        baris = prev.iloc[i].astype(str)
        cocok = sum(baris.str.contains(k, case=False, na=False).any() for k in KATA_HEADER)
        if cocok >= min_cocok:
            header = i
            break
    if header is None:
        raise ValueError("Baris header tidak ditemukan")
    df = pd.read_excel(path, header=header)
    df.columns = [str(c).strip() for c in df.columns]
    return df.loc[:, ~df.columns.str.startswith("Unnamed")]


def to_kab_kota_format(s):
    s = str(s).strip().upper()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"^KABUPATEN\s+", "KAB. ", s)
    s = re.sub(r"^KAB\s+", "KAB. ", s)
    if not (s.startswith("KAB.") or s.startswith("KOTA ")):
        s = "KAB. " + s
    return s


def match_key(s):
    s = to_kab_kota_format(s)
    s = ALIAS_WILAYAH.get(s, s)
    return re.sub(r"[^A-Z0-9]", "", s)


def nama_provinsi(w):
    """'PROV. ACEH' -> 'Aceh', 'PROV. DKI JAKARTA' -> 'DKI Jakarta'."""
    n = re.sub(r"^PROV(INSI)?\.?\s*", "", str(w).strip(), flags=re.I)
    n = n.title().replace("Di ", "DI ").replace("Dki ", "DKI ").replace("Dki", "DKI") if n else n
    return n


# Pendidikan
def praproses_pendidikan(df, nama):
    """Mengembalikan (agg per Periode-Provinsi-Kab/Kota, log_langkah, log_missing)."""
    log, miss = [], []

    def catat(langkah, sebelum, sesudah, ket=""):
        log.append({"Jenjang": nama, "Langkah": langkah, "Baris_Sebelum": sebelum,
                    "Baris_Sesudah": sesudah, "Keterangan": ket})

    d = df.rename(columns=RENAME_MAP).copy()
    wajib = RAW_COLS + GROUP_COLS + ["Status_Sekolah"]
    hilang = [c for c in wajib if c not in d.columns]
    if hilang:
        raise KeyError(f"[{nama}] kolom tidak ditemukan: {hilang}. Kolom tersedia: {list(d.columns)}")

    n0 = len(d)
    for c in RAW_COLS:
        d[c] = pd.to_numeric(d[c], errors="coerce")

    luar = d["Provinsi"].astype(str).str.contains("LUAR NEGERI", case=False, na=False)
    kosong = d["Kota_Kab"].isna()
    d = d[~luar & ~kosong].copy()
    catat("Hapus baris luar negeri / tanpa nama kab-kota", n0, len(d),
          f"{int(luar.sum())} baris luar negeri, {int(kosong.sum())} baris tanpa nama")

    for c in RAW_COLS:
        miss.append({"Jenjang": nama, "Indikator": c,
                     "Missing_sebelum_pengisian": int(d[c].isna().sum()),
                     "Nilai_nol": int((d[c] == 0).sum()),
                     "Persen_nol": round(100 * (d[c] == 0).mean(), 2) if len(d) else 0.0})

    n1 = len(d)
    total = d["Status_Sekolah"].astype(str).str.contains("Negeri dan Swasta", case=False, na=False)
    if total.any():
        d = d[total].copy()
        catat("Ambil status 'Negeri dan Swasta'", n1, len(d), "data sudah gabungan, tidak dijumlah ulang")
    else:
        catat("Tidak ada status gabungan", n1, len(d), "dijumlahkan antar status pada langkah agregasi")

    n2 = len(d)
    agg = d.groupby(GROUP_COLS, as_index=False)[RAW_COLS].sum(min_count=1)
    catat("Agregasi per Periode-Provinsi-Kab/Kota", n2, len(agg), "jumlah indikator per wilayah per tahun")

    n3 = len(agg)
    agg[KOLOM_KEJADIAN] = agg[KOLOM_KEJADIAN].fillna(0)
    struktural = [c for c in RAW_COLS if c not in KOLOM_KEJADIAN]
    ada_kosong = agg[struktural].isna().any(axis=1)
    agg = agg[~ada_kosong].copy()
    catat("Isi 0 pada kolom kejadian, buang baris struktural kosong", n3, len(agg),
          f"{int(ada_kosong.sum())} baris dibuang karena indikator struktural kosong")

    n4 = len(agg)
    agg["Kota_Kab"] = agg["Kota_Kab"].map(to_kab_kota_format).map(lambda s: ALIAS_WILAYAH.get(s, s))
    agg = agg.drop_duplicates(subset=["Periode", "Kota_Kab"], keep="first")
    catat("Seragamkan nama kab/kota, hapus duplikat", n4, len(agg),
          f"{agg['Kota_Kab'].nunique()} kab/kota unik, {agg['Periode'].nunique()} tahun")
    agg["Periode"] = agg["Periode"].astype(int)
    agg = agg.sort_values(["Kota_Kab", "Periode"]).reset_index(drop=True)
    return agg, log, miss


def fitur_rata_rata(agg):
    """Rata-rata seluruh tahun per kab/kota (1 baris per wilayah, 8 indikator)."""
    return agg.groupby("Kota_Kab")[RAW_COLS].mean()


def provinsi_per_wilayah(agg):
    """Kab/kota -> nama provinsi (nilai terbanyak) untuk pencarian wilayah di halaman hasil."""
    p = agg.dropna(subset=["Provinsi"]).groupby("Kota_Kab")["Provinsi"].agg(lambda s: s.mode().iat[0])
    return p.map(nama_provinsi)


def panel_seimbang(agg):
    n_tahun = agg["Periode"].nunique()
    cnt = agg.groupby("Kota_Kab")["Periode"].nunique()
    return bool((cnt == n_tahun).all()), int((cnt != n_tahun).sum())


# IPM dan Kemiskinan
def baca_wide(path, prefix):
    """Baca file IPM/Kemiskinan format lebar. Kolom tahun boleh '2021' atau '<prefix>2021'.
    Mengembalikan (df, kolom_nama, {kolom_asli: tahun}, kolom_prefix_lain)."""
    df = pd.read_excel(path, header=None)
    hdr = None
    for i in range(min(15, len(df))):
        baris = df.iloc[i].astype(str)
        if baris.str.contains("Kabupaten|Kota|Wilayah", case=False).any() and baris.str.contains(r"20\d\d").any():
            hdr = i
            break
    if hdr is None:
        raise ValueError("Baris header tidak ditemukan")
    df = pd.read_excel(path, header=hdr)
    df.columns = [str(c).strip() for c in df.columns]
    pola = re.compile(rf"^(?:{re.escape(prefix)})?(20\d\d)(?:\.0)?$", re.I)
    kol_tahun = {c: int(pola.match(c).group(1)) for c in df.columns[1:] if pola.match(c)}
    lain = [c for c in df.columns if re.match(r"^(IPM_|Kemiskinan_)20\d\d", c, re.I)
            and not c.upper().startswith(prefix.upper())]
    return df, df.columns[0], kol_tahun, lain


def load_ipm_kemiskinan(path, nama_var, valid_keys, jenjang, log=None):
    """Format lebar -> format panjang (key, Periode, nama_var), hanya wilayah yang cocok dengan data pendidikan."""
    prefix = "IPM_" if nama_var == "IPM" else "Kemiskinan_"
    df, kol_nama, kol_tahun, _ = baca_wide(path, prefix)
    d = df[[kol_nama] + list(kol_tahun)].copy()
    d.columns = ["Kota_Kab"] + [kol_tahun[c] for c in kol_tahun]
    n_awal = len(d)

    d = d[d["Kota_Kab"].notna()].copy()
    d["Kota_Kab"] = d["Kota_Kab"].astype(str).str.strip()
    # baris provinsi / nasional (seluruhnya huruf kapital, bukan KAB./KOTA) dibuang
    kapital = d["Kota_Kab"].str.upper() == d["Kota_Kab"]
    prefix_kk = d["Kota_Kab"].str.upper().str.match(r"^(KAB\.|KOTA |KABUPATEN )")
    d = d[~(kapital & ~prefix_kk)].copy()
    n_non_wilayah = n_awal - len(d)

    def kunci(nama):
        """Nama bergaya 'Toba Samosir / Toba' (nama lama / nama baru): pakai bagian yang cocok dengan data pendidikan."""
        for bagian in str(nama).split("/"):
            k = match_key(bagian)
            if k in valid_keys:
                return k
        return match_key(str(nama).split("/")[0])

    d["key"] = d["Kota_Kab"].map(kunci)
    cocok = d["key"].isin(valid_keys)
    n_tidak_cocok = int((~cocok).sum())
    d = d[cocok].copy()
    n_cocok = len(d)

    panjang = d.melt(id_vars=["key"], value_vars=[c for c in d.columns if isinstance(c, int)],
                     var_name="Periode", value_name=nama_var)
    panjang[nama_var] = pd.to_numeric(panjang[nama_var].replace("-", np.nan), errors="coerce")
    n_dup = int(d["key"].duplicated().sum())
    panjang = panjang.groupby(["key", "Periode"], as_index=False)[nama_var].first()   # gabung duplikat
    if log is not None:
        log.append({"Jenjang": jenjang, "Variabel": nama_var, "Baris_awal": n_awal,
                    "Baris_provinsi_nasional_dibuang": n_non_wilayah,
                    "Baris_tidak_cocok_dibuang": n_tidak_cocok, "Baris_cocok": n_cocok,
                    "Duplikat_digabung": n_dup, "Kab_kota_akhir": int(panjang["key"].nunique()),
                    "Sel_kosong_tersisa": int(panjang[nama_var].isna().sum())})
    return panjang


def susun_data_panel(agg, ipm_long, kem_long):
    """Data panel kab/kota x tahun: delapan indikator pendidikan + IPM + Kemiskinan."""
    a = agg.copy()
    a["key"] = a["Kota_Kab"].map(match_key)
    return (a.merge(ipm_long, on=["key", "Periode"], how="left")
             .merge(kem_long, on=["key", "Periode"], how="left"))
