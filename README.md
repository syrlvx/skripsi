# EduCluster Dashboard

Aplikasi web untuk segmentasi kabupaten/kota berdasarkan indikator pendidikan (SD, SMP, SMA) dan keterkaitannya dengan IPM dan Kemiskinan.
Metode: Hierarchical Clustering (Ward) dan Panel Regression (FEM/REM).

## Menjalankan

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Buka `http://127.0.0.1:5000`.

## Alur penggunaan

1. **Pilih Jenjang**: SD, SMP, SMA (boleh lebih dari satu).
2. **Data Pendidikan**: upload satu file Excel per jenjang.
3. **IPM & Kemiskinan**: upload file IPM dan file Kemiskinan.
4. **Review Data**: cek kelengkapan sebelum analisis.
5. **Hasil Analisis**: kartu ringkasan, pencarian wilayah, peta, ringkasan cluster, dan detail analisis.

Membuka Dashboard mengatur ulang semua pilihan dan file yang sudah diunggah.

## Format data

- **Data pendidikan**: kolom Periode, Provinsi, Kota/Kab, Status Sekolah, Sekolah, Siswa, Mengulang, Putus Sekolah, Kepala Sekolah dan Guru, Tenaga Kependidikan, Rombel, Ruang Kelas. Kolom Kode Provinsi dan Kode Kota/Kab bersifat opsional. Satu baris adalah satu kab/kota per tahun.
- **IPM dan Kemiskinan**: kolom pertama `Kabupaten_Kota`, lalu satu kolom per tahun (`2021`, `2022`, ... atau `IPM_2021`, `Kemiskinan_2021`, ...). Nilai berupa angka 0-100; data Kemiskinan dalam persentase.

File dengan format yang tidak sesuai ditolak dan alasannya ditampilkan (`backend/validasi.py`). Rentang tahun dibaca dari isi file.

## Metode

- **Pra-pemrosesan** (`backend/preprocessing.py`): penyeragaman nama kolom dan nama kab/kota, agregasi per kab/kota per tahun, penggabungan dengan IPM dan Kemiskinan. Koreksi nama antar sumber data ada di `ALIAS_WILAYAH`.
- **Clustering** (`backend/clustering.py`): rata-rata indikator per kab/kota, Z-score, Ward dengan jarak Euclidean. Jumlah cluster (2-10) dipilih di halaman hasil; evaluasi dengan Silhouette dan Davies-Bouldin.
- **Profiling** (`backend/profiling.py`): profil dan tren indikator per cluster.
- **Panel regression** (`backend/regresi.py`): satu model per Y (IPM, Kemiskinan) dengan delapan indikator pendidikan (Z-score) sebagai X, efek tahun, dan SE cluster-robust. Model FEM atau REM dipilih dengan uji Hausman klasik, atau uji Mundlak bila Hausman tidak valid.
- **Peta** (`backend/peta.py`): batas kab/kota dari `static/geo/kabkota.geojson`. Untuk batas yang lebih baru, ganti file tersebut dengan GeoJSON kab/kota yang lebih baru; koreksi nama manual lewat `ALIAS_PETA`. Peta digambar dengan Plotly sebagai plot koordinat (sumbu x = Longitude, y = Latitude, dengan penunjuk arah utara) dari GeoJSON lokal, tanpa tile peta online; Plotly dimuat dari CDN.

## Struktur

```
app.py                  rute dan alur halaman
backend/                pra-pemrosesan, validasi, clustering, profiling, regresi, peta
templates/              halaman HTML
static/                 app.js, style.css, geo/kabkota.geojson
uploads/                file unggahan sementara
```

