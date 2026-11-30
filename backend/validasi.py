"""Validasi format file yang diunggah.

Setiap fungsi mengembalikan (ok, pesan, info):
  ok    -> True jika format sesuai
  pesan -> list kalimat masalah (kosong jika ok)
  info  -> ringkasan isi file (jumlah wilayah, rentang periode) jika ok
Tidak ada batasan tahun: rentang periode dibaca langsung dari isi file.
"""
import numpy as np
import pandas as pd

from . import preprocessing as pre

MIN_WILAYAH = 10  # di bawah ini clustering tidak bermakna
MAKS_KOSONG = 0.2  # indikator struktural yang kosong lebih dari ini dianggap file bermasalah

NAMA_ASLI = {  # nama kolom di file Excel (setelah rename) -> nama yang ditampilkan ke pengguna
    "Periode": "Periode", "Provinsi": "Provinsi (atau Wilayah)", "Kota_Kab": "Kota/Kab",
    "Status_Sekolah": "Status Sekolah", "Sekolah": "Sekolah", "Siswa": "Siswa",
    "Mengulang": "Mengulang", "Putus_Sekolah": "Putus Sekolah", "Guru": "Kepala Sekolah dan Guru",
    "Tendik": "Tenaga Kependidikan", "Rombel": "Rombel", "Ruang_Kelas": "Ruang Kelas",
}
PENANDA_JENJANG = {
    "SD": ("SEKOLAH DASAR", "(SD)"),
    "SMP": ("MENENGAH PERTAMA", "(SMP)"),
    "SMA": ("MENENGAH ATAS", "(SMA)"),
}


def _rentang(tahun):
    tahun = sorted(int(t) for t in tahun)
    return f"{tahun[0]}–{tahun[-1]}" if tahun[0] != tahun[-1] else str(tahun[0])


def validasi_pendidikan(path, jenjang):
    try:
        prev = pd.read_excel(path, header=None, nrows=15)
    except Exception:
        return False, ["File tidak dapat dibaca sebagai Excel. Pastikan file tidak rusak dan berformat .xlsx / .xls."], {}

    # 1. judul file harus cocok dengan jenjang kartu tempat file diunggah
    judul = " ".join(str(v).upper() for v in prev.head(5).to_numpy().ravel() if pd.notna(v))
    cocok = {j: any(m in judul for m in ms) for j, ms in PENANDA_JENJANG.items()}
    if not cocok.get(jenjang) and any(v for j, v in cocok.items() if j != jenjang):
        lain = [j for j, v in cocok.items() if v and j != jenjang][0]
        return False, [f"File ini tampaknya data {lain}, bukan data {jenjang}. Unggah file yang sesuai dengan jenjangnya."], {}

    # 2. baris header
    daftar = ", ".join(NAMA_ASLI.values())
    try:
        df = pre.load_raw(path).rename(columns=pre.RENAME_MAP)
    except ValueError:
        return False, [f"Baris header tidak ditemukan. File harus memiliki kolom: {daftar}."], {}
    except Exception:
        return False, ["Isi file tidak dapat dibaca. Periksa kembali format Excel-nya."], {}

    # 3. kolom wajib
    hilang = [NAMA_ASLI[k] for k in NAMA_ASLI if k not in df.columns]
    if hilang:
        return False, ["Kolom wajib tidak ditemukan: " + ", ".join(hilang) + "."], {}
    if df.empty:
        return False, ["File tidak berisi baris data."], {}

    masalah = []

    # 4. periode berupa tahun
    per = pd.to_numeric(df["Periode"], errors="coerce")
    salah = per.isna() | ~per.between(1900, 2100)
    if salah.any():
        masalah.append(f"Kolom Periode harus berisi tahun (contoh 2021). Ada {int(salah.sum())} baris yang tidak valid.")

    # 5. kolom angka (kolom kejadian boleh kosong = 0; indikator struktural tidak boleh banyak yang kosong)
    for c in pre.RAW_COLS:
        asli = NAMA_ASLI[c]
        num = pd.to_numeric(df[c], errors="coerce")
        bukan_angka = num.isna() & df[c].notna()
        if bukan_angka.any():
            contoh = int(bukan_angka.idxmax()) + 1
            masalah.append(f"Kolom {asli} berisi {int(bukan_angka.sum())} nilai bukan angka (contoh pada data ke-{contoh}).")
        elif (num < 0).any():
            masalah.append(f"Kolom {asli} berisi nilai negatif.")
        elif c not in pre.KOLOM_KEJADIAN and num.isna().mean() > MAKS_KOSONG:
            masalah.append(f"Kolom {asli} terlalu banyak yang kosong ({num.isna().mean():.0%}).")

    # 6. nama kab/kota
    n_wil = df["Kota_Kab"].dropna().nunique()
    if n_wil < MIN_WILAYAH:
        masalah.append(f"Hanya ada {n_wil} kabupaten/kota; minimal {MIN_WILAYAH} diperlukan agar clustering bermakna.")

    if masalah:
        return False, masalah, {}
    tahun = per.dropna().astype(int).unique()
    return True, [], {"n_wilayah": int(n_wil), "tahun": sorted(int(t) for t in tahun), "periode": _rentang(tahun)}


def validasi_pendukung(path, prefix, label):
    """prefix: 'IPM_' atau 'Kemiskinan_'. Kolom tahun boleh '2021' atau '<prefix>2021'."""
    lain_prefix = "Kemiskinan_" if prefix == "IPM_" else "IPM_"
    try:
        df, kol_nama, kol_tahun, lain = pre.baca_wide(path, prefix)
    except ValueError:
        return False, ["Baris header tidak ditemukan. Kolom pertama harus berisi nama kabupaten/kota, "
                       f"diikuti kolom tahun (contoh: 2021, 2022 atau {prefix}2021, {prefix}2022)."], {}
    except Exception:
        return False, ["File tidak dapat dibaca sebagai Excel. Pastikan file tidak rusak dan berformat .xlsx / .xls."], {}

    if not kol_tahun:
        if lain:
            return False, [f"File ini berisi kolom {lain_prefix}…, bukan {prefix}…. Sepertinya salah menaruh file {label}."], {}
        return False, [f"Kolom tahun tidak ditemukan (contoh: 2021, 2022 atau {prefix}2021, {prefix}2022)."], {}
    if lain:
        return False, [f"Kolom {', '.join(lain[:3])} bukan kolom data {label}. Sepertinya salah menaruh file."], {}

    d = df[df[kol_nama].notna()].copy()
    d[kol_nama] = d[kol_nama].astype(str).str.strip()
    kapital = d[kol_nama].str.upper() == d[kol_nama]
    prefix_kk = d[kol_nama].str.upper().str.match(r"^(KAB\.|KOTA |KABUPATEN )")
    d = d[~(kapital & ~prefix_kk)]            # sama dengan loader: buang baris provinsi / nasional

    masalah = []
    if len(d) < MIN_WILAYAH:
        masalah.append(f"Hanya ada {len(d)} baris kabupaten/kota; minimal {MIN_WILAYAH} diperlukan.")

    semua = []
    for c in kol_tahun:
        mentah = d[c].replace("-", np.nan)
        num = pd.to_numeric(mentah, errors="coerce")
        bukan_angka = num.isna() & mentah.notna()
        if bukan_angka.any():
            masalah.append(f"Kolom {c} berisi {int(bukan_angka.sum())} nilai bukan angka.")
        elif (num < 0).any() or (num > 100).any():
            if prefix == "Kemiskinan_":
                masalah.append(f"Kolom {c} berisi nilai di luar 0–100. Data kemiskinan harus berupa persentase (%), bukan jumlah penduduk miskin.")
            else:
                masalah.append(f"Kolom {c} berisi nilai di luar rentang 0–100.")
        elif num.notna().sum() == 0:
            masalah.append(f"Kolom {c} tidak berisi data sama sekali.")
        else:
            semua.append(num.dropna())

    # deteksi file tertukar bila kolom tahun tidak berawalan (IPM ~ 60-85, kemiskinan ~ 2-30)
    if not masalah and semua:
        med = float(pd.concat(semua).median())
        if prefix == "IPM_" and med < 30:
            masalah.append(f"Nilai rata-rata kolom tahun sangat rendah (median {med:.1f}); sepertinya ini data Kemiskinan, bukan IPM.")
        if prefix == "Kemiskinan_" and med > 45:
            masalah.append(f"Nilai kolom tahun sangat tinggi (median {med:.1f}); sepertinya ini data IPM, bukan Kemiskinan.")

    if masalah:
        return False, masalah, {}
    tahun = sorted(kol_tahun.values())
    return True, [], {"n_wilayah": int(len(d)), "tahun": tahun, "periode": _rentang(tahun)}
