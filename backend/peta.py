"""Pemetaan hasil cluster ke batas kab/kota (static/geo/kabkota.geojson)."""
import difflib
import json
import re
from pathlib import Path

from .preprocessing import match_key

GEO_PATH = Path(__file__).resolve().parent.parent / "static" / "geo" / "kabkota.geojson"
FUZZY_MIN = 0.92
ALIAS_PETA = {       # koreksi manual nama data -> nama pada file peta
    "KAB. LIMA PULUH KOTA": "KAB. LIMA PULUH KOTO", "KAB. PANGKAJENE DAN KEPULAUAN": "KAB. PANGKAJENE KEPULAUAN",
    "KAB. PASER": "KAB. PASIR", "KAB. POLEWALI MANDAR": "KAB. POLEWALI MAMASA",
    "KAB. ADM. KEP. SERIBU": "KAB. ADMIN. KEPULAUAN SERIBU",
}

_geo = None
KANDIDAT_NAMA = ["nama", "WADMKK", "NAMOBJ", "NAMA_KAB", "NAME_2", "KAB_KOTA", "KABKOT", "NAME", "NAMA"]
KANDIDAT_TIPE = ["TYPE_2", "TIPE", "JENIS", "TYPE"]


def _cari_kolom(props, kandidat):
    low = {k.lower(): k for k in props}
    return next((low[c.lower()] for c in kandidat if c.lower() in low), None)


def geojson():
    """Muat batas kab/kota dari static/geo/kabkota*.json(geojson) dan beri tiap poligon properti 'key' (dicache).
    Untuk batas yang lebih baru cukup ganti file di static/geo/; kolom nama dideteksi otomatis."""
    global _geo
    if _geo is not None:
        return _geo
    _geo = {"type": "FeatureCollection", "features": []}
    for p in sorted(GEO_PATH.parent.glob("kabkota*.*json")):
        try:
            with open(p, encoding="utf-8") as f:
                g = json.load(f)
        except (OSError, ValueError):
            continue
        feats = [ft for ft in g.get("features", []) if ft.get("geometry")]
        if not feats:
            continue
        props0 = feats[0]["properties"]
        kol_nama, kol_tipe = _cari_kolom(props0, KANDIDAT_NAMA), _cari_kolom(props0, KANDIDAT_TIPE)
        for ft in feats:
            pr = ft["properties"]
            if kol_nama:
                nama = str(pr.get(kol_nama, "")).strip()
                tipe = str(pr.get(kol_tipe, "")).lower() if kol_tipe else ""
                if not re.match(r"^(KAB\.?|KABUPATEN|KOTA)\b", nama.upper()):
                    nama = ("KOTA " if "kota" in tipe else "KAB. ") + nama
                ft["properties"] = {"key": match_key(nama), "nama": nama}
            elif "key" not in pr:
                continue
            _geo["features"].append(ft)
        break
    return _geo


def kunci_peta():
    return {ft["properties"]["key"] for ft in geojson()["features"]}


def data_peta(label, siswa, provinsi):
    """label: Series Cluster (indeks Kota_Kab); siswa: Series rata-rata siswa; provinsi: Series nama provinsi.
    Mengembalikan (daftar wilayah yang tampil di peta, jumlah wilayah yang tidak ditemukan di peta)."""
    geo = kunci_peta()
    if not geo:
        return [], 0
    alias = {match_key(a): match_key(b) for a, b in ALIAS_PETA.items()}
    baris = {nm: alias.get(match_key(nm), match_key(nm)) for nm in label.index}
    sisa_geo = sorted(geo - set(baris.values()))
    for nm, k in list(baris.items()):
        if k in geo:
            continue
        calon = [g for g in sisa_geo if g[:3] == k[:3]]
        hit = difflib.get_close_matches(k, calon, n=1, cutoff=FUZZY_MIN)
        if hit:
            baris[nm] = hit[0]
            sisa_geo.remove(hit[0])
    out, tak_cocok = [], 0
    for nm, c in label.items():
        if baris[nm] not in geo:
            tak_cocok += 1
            continue
        p = provinsi.get(nm, "-")
        out.append({"key": baris[nm], "nama": nm, "provinsi": p if isinstance(p, str) else "-",
                    "cluster": int(c), "siswa": round(float(siswa[nm]))})
    return out, tak_cocok
