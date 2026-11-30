function toggleSidebar(){
    document.getElementById("sidebar").classList.toggle("open");
}

function showFileName(input){
    const zone = input.closest(".dropzone");
    const target = zone.querySelector(".file-name");
    const hasFile = !!(input.files && input.files.length);
    target.textContent = hasFile ? "Dipilih: " + input.files[0].name : "";
    // tombol Upload baru aktif setelah ada file yang dipilih (tidak auto-submit)
    const btn = input.closest("form").querySelector('button[type="submit"]');
    if(btn) btn.disabled = !hasFile;
}

function updateSelection(){
    const cards = document.querySelectorAll(".level-card");
    const selected = [];

    cards.forEach(card => {
        const input = card.querySelector('input[type="checkbox"]');
        const isSelected = input.checked;

        card.classList.toggle("selected", isSelected);
        card.setAttribute("aria-pressed", isSelected ? "true" : "false");

        if(isSelected) selected.push(input.value);
    });

    const target = document.getElementById("selectedJenjang");
    if(target){
        target.innerHTML = selected.length
            ? selected.map(x => `<b>${x}</b>`).join("")
            : "<em>Belum ada jenjang yang dipilih</em>";
    }
}

document.addEventListener("DOMContentLoaded", () => {
    // kartu berupa div (bukan label), sehingga pilihan dikendalikan sepenuhnya oleh JS
    document.querySelectorAll(".level-card").forEach(card => {
        const input = card.querySelector('input[type="checkbox"]');

        const toggleCard = () => {
            input.checked = !input.checked;
            updateSelection();
        };

        card.addEventListener("click", toggleCard);

        card.addEventListener("keydown", (e) => {
            if(e.key === "Enter" || e.key === " "){
                e.preventDefault();
                toggleCard();
            }
        });
    });

    updateSelection();

    const sidebar = document.getElementById("sidebar");
    if(sidebar){
        document.querySelectorAll(".nav-item").forEach(link => {
            link.addEventListener("click", () => {
                if(window.innerWidth <= 760) sidebar.classList.remove("open");
            });
        });
    }

    const form = document.getElementById("jenjangForm");
    if(form){
        form.addEventListener("submit", (e) => {
            const selected = form.querySelectorAll('input[name="jenjang"]:checked');
            if(selected.length === 0){
                e.preventDefault();
                alert("Pilih minimal satu jenjang.");
            }
        });
    }
});

/* Hasil Analisis: pencarian wilayah dan ringkasan cluster */
function bersihNama(n){ return n.replace(/^(KAB\.|KOTA)\s+/i, ""); }
function jenisWilayah(n){ return /^KOTA\s/i.test(n) ? "Kota" : "Kabupaten"; }
function norm(s){ return s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim(); }
function esc(s){ return s.replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }

/* Peta cluster */
const WARNA_CLUSTER = ["#2f73c9", "#e0961a", "#1f9d68", "#8e5bd6", "#e0434f", "#16a2b8", "#c9772f", "#6b7c93", "#d6559b", "#7a9a1f"];
let geoPromise = null;
function muatGeo(){
    if(!geoPromise) geoPromise = fetch("/peta/kabkota.json").then(r => r.json());
    return geoPromise;
}
function bboxGeo(geom){
    let w = 180, e = -180, so = 90, n = -90;
    (function jalan(c){
        if(typeof c[0] === "number"){ w = Math.min(w, c[0]); e = Math.max(e, c[0]); so = Math.min(so, c[1]); n = Math.max(n, c[1]); }
        else c.forEach(jalan);
    })(geom.coordinates);
    return {w, e, s: so, n};
}
const BATAS_INDONESIA = {west: 94, east: 142, south: -11.5, north: 6.5};

/* Ubah geometri GeoJSON (Polygon/MultiPolygon) menjadi larik x (longitude) dan y (latitude);
   tiap cincin dipisah null agar satu trace bisa menggambar beberapa poligon. */
function koordinatGeo(geom){
    const x = [], y = [];
    const cincin = geom.type === "MultiPolygon" ? geom.coordinates.flat() : geom.coordinates;
    cincin.forEach((ring, i) => {
        if(i > 0){ x.push(null); y.push(null); }
        ring.forEach(pt => { x.push(pt[0]); y.push(pt[1]); });
    });
    return {x, y};
}

function gambarPeta(panel){
    const el = panel.querySelector(".peta-canvas"), raw = panel.querySelector(".peta-data");
    if(!el || !raw || typeof Plotly === "undefined") return;
    if(el.dataset.ready){ Plotly.Plots.resize(el); return; }
    el.dataset.ready = "1";
    const data = JSON.parse(raw.textContent);
    muatGeo().then(geo => {
        const fitur = {}; geo.features.forEach(f => { fitur[f.properties.key] = f; });
        const warna = c => WARNA_CLUSTER[(c - 1) % 10];
        const klaster = [...new Set(data.map(d => d.cluster))].sort((a, b) => a - b);
        const sudahLegenda = new Set(), wilayahTrace = [null];
        // lapisan dasar: semua batas kab/kota (abu-abu), selalu tampil walau cluster dimatikan lewat legend
        const dasar = {x: [], y: []};
        geo.features.forEach((f, i) => {
            const k = koordinatGeo(f.geometry);
            if(i > 0){ dasar.x.push(null); dasar.y.push(null); }
            k.x.forEach(v => dasar.x.push(v)); k.y.forEach(v => dasar.y.push(v));
        });
        const traces = [{type: "scatter", mode: "lines", x: dasar.x, y: dasar.y, fill: "toself", hoverinfo: "skip",
                         showlegend: false, line: {width: 0.4, color: "#9aa7b8"}, fillcolor: "#e3e8ef"}];
        // satu trace per wilayah (sumbu x = Longitude, y = Latitude), dikelompokkan per cluster lewat legendgroup
        klaster.forEach(c => {
            data.filter(d => d.cluster === c).forEach(d => {
                const f = fitur[d.key]; if(!f) return;
                const k = koordinatGeo(f.geometry);
                traces.push({
                    type: "scatter", mode: "lines", x: k.x, y: k.y, fill: "toself", hoveron: "fills",
                    name: "Cluster " + c, legendgroup: "c" + c, showlegend: !sudahLegenda.has(c),
                    line: {width: 0.4, color: "white"}, fillcolor: warna(c), opacity: 0.85,
                    text: d.nama,
                    hovertemplate: "<b>" + esc(d.nama) + "</b><br>Provinsi: " + esc(d.provinsi) + "<br>Cluster " + c +
                                   "<br>Rata-rata siswa: " + d.siswa.toLocaleString("id-ID") + "<extra></extra>"
                });
                sudahLegenda.add(c); wilayahTrace.push(d.nama);
            });
        });
        // lapisan sorotan untuk wilayah yang sedang dipilih/dicari
        traces.push({type: "scatter", mode: "lines", x: [], y: [], fill: "toself", showlegend: false, hoverinfo: "skip",
                     line: {width: 3, color: "#0b1f3a"}, fillcolor: "#ffffff"});
        const idxSorot = traces.length - 1;
        const rentangAwal = {"xaxis.range": [BATAS_INDONESIA.west, BATAS_INDONESIA.east],
                             "yaxis.range": [BATAS_INDONESIA.south, BATAS_INDONESIA.north]};
        Plotly.newPlot(el, traces, {
            xaxis: {title: {text: "Longitude (x)"}, range: rentangAwal["xaxis.range"], ticksuffix: "°", showgrid: true, gridcolor: "#e6ebf2", zeroline: false},
            yaxis: {title: {text: "Latitude (y)"}, range: rentangAwal["yaxis.range"], ticksuffix: "°", showgrid: true, gridcolor: "#e6ebf2", zeroline: false,
                    scaleanchor: "x", scaleratio: 1},
            dragmode: "pan", plot_bgcolor: "#f7f9fc",
            // penunjuk arah utara (kompas): panah ke atas + huruf N, posisi tetap di pojok kanan atas
            annotations: [
                {xref: "paper", yref: "paper", x: 0.965, y: 0.86, axref: "pixel", ayref: "pixel", ax: 0, ay: 46,
                 showarrow: true, arrowhead: 2, arrowsize: 1.3, arrowwidth: 3, arrowcolor: "#0b1f3a", text: ""},
                {xref: "paper", yref: "paper", x: 0.965, y: 0.86, yshift: 12, xanchor: "center", yanchor: "bottom",
                 showarrow: false, text: "<b>N</b>", font: {size: 18, color: "#0b1f3a"}}
            ],
            margin: {l: 64, r: 16, t: 8, b: 92},
            legend: {orientation: "h", title: {text: "Cluster", side: "left"}, x: 0.5, xanchor: "center", y: -0.2, yanchor: "top", font: {size: 13}}
        }, {responsive: true, displaylogo: false, scrollZoom: true});

        const kunciPeta = {}; data.forEach(d => { kunciPeta[d.nama] = d.key; });
        panel._peta = {
            sorot(w){
                const key = kunciPeta[w.nama], f = key && fitur[key];
                if(!f){ this.reset(); return; }
                const k = koordinatGeo(f.geometry), b = bboxGeo(f.geometry);
                const lebar = Math.max(b.e - b.w, 0.6), tinggi = Math.max(b.n - b.s, 0.6);
                Plotly.restyle(el, {x: [k.x], y: [k.y], fillcolor: warna(w.cluster)}, [idxSorot]);
                Plotly.relayout(el, {"xaxis.range": [b.w - lebar * 0.6, b.e + lebar * 0.6],
                                     "yaxis.range": [b.s - tinggi * 0.6, b.n + tinggi * 0.6]});
            },
            reset(){
                Plotly.restyle(el, {x: [[]], y: [[]]}, [idxSorot]);
                Plotly.relayout(el, rentangAwal);
            }
        };
        if(panel._tertunda){ panel._peta.sorot(panel._tertunda); panel._tertunda = null; }

        el.on("plotly_click", ev => {
            const pt = ev.points && ev.points[0]; if(!pt) return;
            const nama = wilayahTrace[pt.curveNumber];
            const w = nama && panel._wilayah && panel._wilayah.find(x => x.nama === nama);
            if(w && panel._tampilkan) panel._tampilkan(w);
        });
    }).catch(() => { el.innerHTML = "<p class='muted' style='padding:20px'>Peta tidak dapat dimuat.</p>"; });
}

function fnum(v){
    if(v === null || v === undefined) return "n/a";
    return v.toLocaleString("id-ID", {maximumFractionDigits: Math.abs(v) < 100 ? 1 : 0});
}

function kartuIndikator(w, data, klaster, ind){
    const rataC = klaster[w.cluster].rata;
    const anggota = data.filter(x => x.cluster === w.cluster);
    return ind.label.map((lab, i) => {
        const v = w.nilai[i], r = rataC[i];
        const selisih = r > 0 ? (v / r - 1) * 100 : null;
        const vs = selisih === null ? "" :
            Math.abs(selisih) < 1 ? "≈ sama dengan rata-rata cluster" :
            `${selisih > 0 ? "▲" : "▼"} ${fnum(Math.abs(selisih))}% ${selisih > 0 ? "di atas" : "di bawah"} rata-rata cluster (${fnum(r)})`;
        const peringkat = anggota.filter(x => x.nilai[i] > v).length + 1;
        const thn = ind.tahun.map((t, k) => `${t}: ${fnum(w.tahun[i][k])}`).join(" · ");
        return `<div class="ind-card">
            <div class="ic-name">${esc(lab)}</div>
            <strong>${fnum(v)}</strong>
            <div class="ic-vs">${vs}</div>
            <div class="ic-rank">Peringkat ${peringkat} dari ${anggota.length} wilayah di Cluster ${w.cluster}</div>
            <div class="ic-thn">${thn}</div>
          </div>`;
    }).join("");
}

function initPanel(panel){
    const jenjang = panel.dataset.jenjang, periode = panel.dataset.periode;
    const payload = JSON.parse(panel.querySelector(".wilayah-data").textContent);
    const data = payload.wilayah, klaster = payload.klaster, ind = payload.ind;
    const input = panel.querySelector(".cari-input");
    const list = panel.querySelector(".suggest");
    const result = panel.querySelector(".wilayah-result");
    const members = panel.querySelector(".cluster-members");
    let aktif = -1, hasil = [];

    const tampilkan = (w) => {
        list.hidden = true;
        input.value = bersihNama(w.nama);
        result.innerHTML = `
          <div class="wilayah-card c${w.cluster}">
            <div class="wc-head"><h3>${esc(bersihNama(w.nama).toUpperCase())}</h3><span class="wc-tag">${jenisWilayah(w.nama)}</span></div>
            <div class="wc-cluster"><span class="dot"></span>Cluster ${w.cluster}</div>
            <dl>
              <div><dt>Provinsi</dt><dd>${esc(w.provinsi)}</dd></div>
              <div><dt>Jenjang</dt><dd>${esc(jenjang)}</dd></div>
              <div><dt>Periode</dt><dd>${esc(periode)}</dd></div>
            </dl>
            <div class="wc-karakter">
              <h4>Karakteristik Cluster ${w.cluster}</h4>
              <p>${esc(klaster[w.cluster].karakter)}</p>
            </div>
            <button type="button" class="btn-detail">Lihat detail indikator</button>
            <div class="ind-grid" hidden>
              <p class="muted small" style="grid-column:1/-1;margin:0">Nilai = rata-rata ${esc(periode)} untuk ${esc(bersihNama(w.nama))}, dibandingkan dengan rata-rata cluster-nya.</p>
              ${kartuIndikator(w, data, klaster, ind)}
            </div>
          </div>`;
        const tombol = result.querySelector(".btn-detail"), grid = result.querySelector(".ind-grid");
        tombol.addEventListener("click", () => {
            grid.hidden = !grid.hidden;
            tombol.textContent = grid.hidden ? "Lihat detail indikator" : "Sembunyikan detail indikator";
        });
        result.hidden = false;
        if(panel._peta) panel._peta.sorot(w); else panel._tertunda = w;
    };
    panel._wilayah = data;
    panel._tampilkan = tampilkan;
    const kosongkan = () => {
        result.hidden = true; panel._tertunda = null;
        if(panel._peta) panel._peta.reset();
    };

    // filter manual: provinsi, cluster, jenis, dan daftar pilihan
    const fProv = panel.querySelector(".f-prov"), fCl = panel.querySelector(".f-cluster"),
          fJenis = panel.querySelector(".f-jenis"), fList = panel.querySelector(".f-wilayah"),
          fCount = panel.querySelector(".f-count");
    [...new Set(data.map(w => w.provinsi))].sort((a, b) => a.localeCompare(b))
        .forEach(p => fProv.insertAdjacentHTML("beforeend", `<option value="${esc(p)}">${esc(p)}</option>`));
    const terfilter = () => data.filter(w =>
        (!fProv.value || w.provinsi === fProv.value) &&
        (!fCl.value || String(w.cluster) === fCl.value) &&
        (!fJenis.value || jenisWilayah(w.nama) === fJenis.value));
    let daftar = [];
    const isiDaftar = () => {
        daftar = terfilter().sort((a, b) => a.nama.localeCompare(b.nama));
        fCount.textContent = `(${daftar.length} wilayah)`;
        fList.innerHTML = `<option value="">Pilih wilayah</option>` + daftar.map((w, i) =>
            `<option value="${i}">${esc(w.nama)} · Cluster ${w.cluster}</option>`).join("");
    };
    [fProv, fCl, fJenis].forEach(el => el.addEventListener("change", () => {
        isiDaftar(); kosongkan(); if(input.value) cari();
    }));
    fList.addEventListener("change", () => { if(fList.value !== "") tampilkan(daftar[+fList.value]); });
    isiDaftar();

    const cari = () => {
        const q = norm(input.value);
        if(!q){ list.hidden = true; kosongkan(); return; }
        hasil = terfilter().filter(w => norm(bersihNama(w.nama)).includes(q))
                    .sort((a, b) => {
                        const sa = norm(bersihNama(a.nama)).startsWith(q) ? 0 : 1;
                        const sb = norm(bersihNama(b.nama)).startsWith(q) ? 0 : 1;
                        return sa - sb || a.nama.localeCompare(b.nama);
                    }).slice(0, 8);
        aktif = -1;
        if(!hasil.length){
            list.innerHTML = `<li class="empty">Wilayah tidak ditemukan</li>`;
            list.hidden = false; result.hidden = true; return;
        }
        // satu hasil yang namanya persis sama -> langsung tampilkan
        const persis = hasil.filter(w => norm(bersihNama(w.nama)) === q);
        if(persis.length === 1 && hasil.length === 1){ tampilkan(persis[0]); return; }
        list.innerHTML = hasil.map((w, i) =>
            `<li data-i="${i}"><span>${esc(w.nama)}</span><small>Cluster ${w.cluster} · ${esc(w.provinsi)}</small></li>`).join("");
        list.hidden = false;
    };

    input.addEventListener("input", cari);
    input.addEventListener("keydown", e => {
        const items = list.querySelectorAll("li[data-i]");
        if(e.key === "ArrowDown" && items.length){ e.preventDefault(); aktif = (aktif + 1) % items.length; }
        else if(e.key === "ArrowUp" && items.length){ e.preventDefault(); aktif = (aktif - 1 + items.length) % items.length; }
        else if(e.key === "Enter"){ e.preventDefault(); if(hasil.length) tampilkan(hasil[Math.max(aktif, 0)]); return; }
        else if(e.key === "Escape"){ list.hidden = true; return; }
        else return;
        items.forEach((li, i) => li.classList.toggle("on", i === aktif));
    });
    list.addEventListener("mousedown", e => {
        const li = e.target.closest("li[data-i]");
        if(li){ e.preventDefault(); tampilkan(hasil[+li.dataset.i]); }
    });
    input.addEventListener("blur", () => setTimeout(() => list.hidden = true, 120));

    // ringkasan cluster: klik untuk melihat anggota
    panel.querySelectorAll(".cluster-tile").forEach(tile => {
        tile.addEventListener("click", () => {
            const c = +tile.dataset.cluster;
            const sudahAktif = tile.classList.contains("active");
            panel.querySelectorAll(".cluster-tile").forEach(t => t.classList.remove("active"));
            if(sudahAktif){ members.hidden = true; return; }
            tile.classList.add("active");
            const anggota = data.filter(w => w.cluster === c);
            members.innerHTML = `<div class="cm-head">Cluster ${c} · ${anggota.length} wilayah</div>` +
                `<div class="cm-chips">` + anggota.map((w, i) =>
                    `<button type="button" class="chip" data-i="${i}">${esc(bersihNama(w.nama))}</button>`).join("") + `</div>`;
            members.hidden = false;
            members.querySelectorAll(".chip").forEach(ch => ch.addEventListener("click", () => {
                tampilkan(anggota[+ch.dataset.i]);
                panel.querySelector(".search-box").scrollIntoView({behavior: "smooth", block: "nearest"});
            }));
        });
    });
}

document.addEventListener("DOMContentLoaded", () => {
    const panels = document.querySelectorAll(".jenjang-panel");
    panels.forEach(initPanel);
    panels.forEach(p => { if(!p.hidden) gambarPeta(p); });

    // tab antar jenjang (hanya muncul bila lebih dari satu jenjang dianalisis)
    const judul = document.getElementById("hasilJudul");
    document.querySelectorAll(".tabs .tab").forEach(tab => tab.addEventListener("click", () => {
        document.querySelectorAll(".tabs .tab").forEach(t => t.classList.toggle("active", t === tab));
        panels.forEach(p => {
            const on = p.dataset.jenjang === tab.dataset.jenjang;
            p.hidden = !on;
            if(on && judul) judul.innerHTML = `${esc(p.dataset.jenjang)} <span class="sep">|</span> ${esc(p.dataset.periode)}`;
            if(on) gambarPeta(p);
        });
    }));
});
