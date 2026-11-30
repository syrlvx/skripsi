import json
import os
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.utils import secure_filename

from backend.analisis import jalankan_analisis, batas_k, K_DEFAULT
from backend.peta import geojson
from backend.profiling import fid
from backend.validasi import validasi_pendidikan, validasi_pendukung

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_EXTENSIONS = {"xlsx", "xls"}

app = Flask(__name__)
app.secret_key = "educluster-v5-secret"
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

def fp(p):
    """Format p-value: <0,001 atau tiga desimal dengan koma."""
    if p is None or p != p:
        return "n/a"
    return "<0,001" if p < 0.001 else fid(p, 3)


app.jinja_env.filters["fid"] = fid
app.jinja_env.filters["fp"] = fp

JENJANG_NAMA = {"SD": "Sekolah Dasar", "SMP": "Sekolah Menengah Pertama", "SMA": "Sekolah Menengah Atas"}
# jenis data pendukung -> (prefix kolom, label)
PENDUKUNG = {"ipm": ("IPM_", "IPM"), "kemiskinan": ("Kemiskinan_", "Kemiskinan")}

# state: nama file + ringkasan isi (untuk ditampilkan); paths: lokasi file di server
state = {}
paths = {}


def reset_state():
    state.clear()
    state.update(jenjang=[], pendidikan={"SD": None, "SMP": None, "SMA": None},
                 ipm=None, kemiskinan=None,
                 info={"SD": None, "SMP": None, "SMA": None, "ipm": None, "kemiskinan": None})
    paths.clear()
    paths.update({"SD": None, "SMP": None, "SMA": None, "ipm": None, "kemiskinan": None})


reset_state()


def simpan_tervalidasi(file, prefix, validator):
    """Simpan file hanya jika formatnya sesuai.
    Mengembalikan (nama_asli, path, info, daftar_masalah). File lama tidak tertimpa bila yang baru gagal."""
    if not file or not file.filename:
        return None, None, None, ["Silakan pilih file terlebih dahulu."]
    if file.filename.rsplit(".", 1)[-1].lower() not in ALLOWED_EXTENSIONS:
        return None, None, None, ["File harus berformat .xlsx atau .xls."]
    original = secure_filename(file.filename) or "data.xlsx"
    final = UPLOAD_DIR / f"{prefix}_{original}"
    tmp = UPLOAD_DIR / f"_tmp_{prefix}_{original}"
    file.save(tmp)
    try:
        ok, masalah, info = validator(str(tmp))
    except Exception:
        app.logger.exception("Validasi gagal")
        ok, masalah, info = False, ["File tidak dapat diperiksa. Pastikan formatnya sesuai template."], {}
    if not ok:
        tmp.unlink(missing_ok=True)
        return None, None, None, masalah
    os.replace(tmp, final)
    return original, str(final), info, []


def periode_txt(info):
    return info["periode"] if info else ""


def status_data():
    """Mengembalikan (lengkap, daftar_masalah) untuk halaman review."""
    masalah = []
    for j in state["jenjang"]:
        if not paths[j]:
            masalah.append(f"Data pendidikan {j} belum diunggah")
    for k, (_, label) in PENDUKUNG.items():
        if not paths[k]:
            masalah.append(f"Data {label} belum diunggah")
    if not masalah:  # semua file ada: cek tahun yang beririsan
        tahun_pend = set()
        for j in state["jenjang"]:
            tahun_pend |= set(state["info"][j]["tahun"])
        for k, (_, label) in PENDUKUNG.items():
            if not tahun_pend & set(state["info"][k]["tahun"]):
                masalah.append(f"Tahun data {label} ({state['info'][k]['periode']}) tidak beririsan dengan tahun data pendidikan")
    return (not masalah), masalah


@app.context_processor
def common():
    return {"state": state, "jenjang_nama": JENJANG_NAMA}


@app.route("/")
def dashboard():
    # Kembali ke Dashboard mengatur ulang semua pilihan dan upload
    reset_state()
    return render_template("dashboard.html", title="Dashboard", step=0)


@app.route("/jenjang", methods=["GET", "POST"])
def jenjang():
    if request.method == "POST":
        selected = [j for j in request.form.getlist("jenjang") if j in JENJANG_NAMA]
        if not selected:
            flash("Pilih minimal satu jenjang pendidikan.", "error")
            return redirect(url_for("jenjang"))
        state["jenjang"] = selected
        return redirect(url_for("data_pendidikan"))
    return render_template("jenjang.html", title="Pilih Jenjang Pendidikan", step=1)


@app.route("/data-pendidikan", methods=["GET", "POST"])
def data_pendidikan():
    if not state["jenjang"]:
        return redirect(url_for("jenjang"))
    if request.method == "POST":
        j = request.form.get("jenjang")
        if j not in state["pendidikan"] or j not in state["jenjang"]:
            flash("Jenjang tidak valid.", "error")
            return redirect(url_for("data_pendidikan"))
        nama, path, info, masalah = simpan_tervalidasi(
            request.files.get("file"), j.lower(), lambda p: validasi_pendidikan(p, j))
        if masalah:
            sisa = " File sebelumnya tetap digunakan." if paths[j] else ""
            flash("\n".join(masalah) + ("\n" + sisa.strip() if sisa else ""), f"card-error:{j}")
        else:
            state["pendidikan"][j], paths[j], state["info"][j] = nama, path, info
            flash(f"Data {j} berhasil diunggah.", f"card-success:{j}")
        return redirect(url_for("data_pendidikan"))
    return render_template("data_pendidikan.html", title="Data Pendidikan", step=2)


@app.route("/ipm-kemiskinan", methods=["GET", "POST"])
def ipm_kemiskinan():
    if not state["jenjang"]:
        return redirect(url_for("jenjang"))
    if request.method == "POST":
        jenis = request.form.get("jenis")
        if jenis not in PENDUKUNG:
            flash("Jenis data tidak valid.", "error")
            return redirect(url_for("ipm_kemiskinan"))
        prefix, label = PENDUKUNG[jenis]
        nama, path, info, masalah = simpan_tervalidasi(
            request.files.get("file"), jenis, lambda p: validasi_pendukung(p, prefix, label))
        if masalah:
            sisa = "File sebelumnya tetap digunakan." if paths[jenis] else ""
            flash("\n".join(masalah) + ("\n" + sisa if sisa else ""), f"card-error:{jenis}")
        else:
            state[jenis], paths[jenis], state["info"][jenis] = nama, path, info
            flash(f"Data {label} berhasil diunggah.", f"card-success:{jenis}")
        return redirect(url_for("ipm_kemiskinan"))
    return render_template("ipm_kemiskinan.html", title="IPM & Kemiskinan", step=3)


@app.route("/review")
def review():
    if not state["jenjang"]:
        return redirect(url_for("jenjang"))
    lengkap, masalah = status_data()
    return render_template("review.html", title="Review Data", step=4, lengkap=lengkap, masalah=masalah)


@app.route("/mulai-analisis")
def mulai_analisis():
    return redirect(url_for("hasil"))


@app.route("/hasil")
def hasil():
    if not state["jenjang"]:
        return redirect(url_for("jenjang"))
    lengkap, masalah = status_data()
    if not lengkap:
        flash("Data belum lengkap: " + "; ".join(masalah), "error")
        return redirect(url_for("review"))
    # jumlah cluster dipilih pengguna per jenjang (?k_SD=4&k_SMP=3 ...); bawaan K_DEFAULT
    ks = {j: batas_k(request.args.get(f"k_{j}", K_DEFAULT)) for j in state["jenjang"]}
    aktif = request.args.get("tab") if request.args.get("tab") in state["jenjang"] else state["jenjang"][0]
    try:
        hasil_ = jalankan_analisis({j: paths[j] for j in state["jenjang"]}, paths["ipm"], paths["kemiskinan"], ks)
    except Exception as e:  # tampilkan pesan error ke pengguna
        app.logger.exception("Analisis gagal")
        flash(f"Analisis gagal: {e}", "error")
        return redirect(url_for("review"))
    return render_template("hasil.html", title="Hasil Analisis", step=5, hasil=hasil_, aktif=aktif)


@app.route("/peta/kabkota.json")
def peta_geojson():
    return app.response_class(json.dumps(geojson(), separators=(",", ":")), mimetype="application/json",
                              headers={"Cache-Control": "public, max-age=86400"})


@app.route("/back/<page>")
def back(page):
    routes = {"jenjang": "jenjang", "pendidikan": "data_pendidikan", "pendukung": "ipm_kemiskinan", "review": "review"}
    return redirect(url_for(routes.get(page, "dashboard")))


@app.route("/reset")
def reset():
    reset_state()
    session.clear()
    flash("Data prototype telah direset.", "success")
    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
