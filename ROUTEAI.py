import json
import math
import time
from datetime import datetime, timedelta
import folium
import pandas as pd
import requests
import streamlit as st
from google import genai
from streamlit_folium import st_folium
st.set_page_config(page_title="RouteAI Enterprise", page_icon="🚚", layout="wide"); S = st.session_state
GEMINI_MODEL = "gemini-3.5-flash-lite"
# nama: (kapasitas kg, km/liter, mode rute, mode navigasi, kg CO2/liter)
VEHICLES = {"🏍 Motor": (20, 40, "motorcycle", "two-wheeler", 2.31),
    "🚐 Blind van": (700, 11, "van", "driving", 2.31), "🛻 Pickup": (1000, 10, "van", "driving", 2.31),
    "🚚 Truk engkel": (2200, 8, "truck", "driving", 2.68), "🚛 Truk double": (4500, 6, "truck", "driving", 2.68), }
COLORS = {"Shortest Distance": "blue", "Fastest Delivery": "green", "Balanced Route": "orange"}
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;700;800&display=swap');html,body,[class*="css"]{font-family:'Manrope',sans-serif;}.stApp{background:radial-gradient(circle at 12% 18%,#BEE3FF 0%,transparent 22%),radial-gradient(circle at 88% 12%,#D7C5FF 0%,transparent 24%),radial-gradient(circle at 78% 82%,#FFD8F4 0%,transparent 20%),radial-gradient(circle at 20% 88%,#D8F5FF 0%,transparent 22%),linear-gradient(135deg,#FCFDFF,#F5F8FF,#FFF9FF);}.stApp:before{content:"";position:fixed;inset:0;background-image:radial-gradient(rgba(120,120,160,.05) 1px,transparent 1px);background-size:24px 24px;pointer-events:none;}.block-container{max-width:1460px;padding-top:20px;}section[data-testid="stSidebar"]{background:linear-gradient(180deg,#FFFFFF,#EEF5FF);border-right:1px solid rgba(180,200,255,.45);box-shadow:10px 0 35px rgba(80,120,255,.06);}section[data-testid="stSidebar"] *{color:#254AA5;}
.hero{background:linear-gradient(135deg,#5CAEFF,#7D88FF,#B276FF);border-radius:34px;padding:46px;position:relative;overflow:hidden;box-shadow:0 30px 70px rgba(93,130,255,.28);color:white;}.hero:before{content:"";position:absolute;width:300px;height:300px;right:-80px;top:-100px;background:rgba(255,255,255,.18);border-radius:42% 58% 65% 35%;transform:rotate(20deg);}.hero:after{content:"";position:absolute;width:180px;height:180px;left:-50px;bottom:-60px;background:rgba(255,255,255,.12);border-radius:60% 40% 35% 65%;}.hero h1{color:white!important;}.hero-popup{background:rgba(255,255,255,.16);backdrop-filter:blur(22px);border:1px solid rgba(255,255,255,.35);padding:30px;border-radius:24px;max-width:560px;box-shadow:0 15px 40px rgba(30,60,180,.18);position:relative;z-index:1;}.hero-popup h1{margin:0;font-size:48px;font-weight:800;}.hero-popup p{margin-top:12px;color:white!important;opacity:.95;font-size:18px;line-height:1.6;}
.card{background:rgba(255,255,255,.84);backdrop-filter:blur(20px);border:1px solid rgba(255,255,255,.9);border-radius:26px;padding:22px;box-shadow:0 12px 35px rgba(120,140,255,.08),0 2px 8px rgba(255,255,255,.7) inset;transition:.28s;}.card:hover{transform:translateY(-6px);box-shadow:0 22px 45px rgba(120,140,255,.18);}[data-testid="metric-container"]{background:white;border:none;border-radius:22px;padding:18px;box-shadow:0 15px 28px rgba(100,120,255,.08),0 3px 8px rgba(255,255,255,.9) inset;}[data-testid="metric-container"] label{color:#7286B7;}[data-testid="stMetricValue"]{color:#2445A8;font-weight:800;}
.stButton>button{height:50px;border:none;border-radius:16px;font-weight:700;background:linear-gradient(90deg,#43B0FF,#8C6BFF);color:white;box-shadow:0 10px 22px rgba(100,120,255,.22);transition:.25s;}.stButton>button:hover{transform:translateY(-3px);box-shadow:0 18px 32px rgba(100,120,255,.32);color:white;}.stTextInput input,.stNumberInput input{background:white!important;border:2px solid #E1E9FF!important;border-radius:15px!important;}.stTextInput input:focus,.stNumberInput input:focus{border-color:#79A8FF!important;box-shadow:0 0 0 4px rgba(120,160,255,.18)!important;}div[data-baseweb="select"]>div{background:white!important;border:2px solid #E1E9FF!important;border-radius:15px!important;}
.stTabs [role="tab"]{background:white;border-radius:14px;padding:10px 18px;margin-right:8px;box-shadow:0 6px 12px rgba(120,140,255,.06);}
.stTabs [aria-selected="true"]{background:linear-gradient(90deg,#6EA8FF,#A47CFF);color:white;}.stProgress>div>div>div{background:linear-gradient(90deg,#5CAEFF,#A47CFF);}.capacity-warning{background:linear-gradient(135deg,#FFF1F2,#FFE4E6);border-left:6px solid #EF4444;border-radius:22px;padding:22px;margin:15px 0;box-shadow:0 12px 28px rgba(239,68,68,.12);}footer{visibility:hidden;}
</style>
""", unsafe_allow_html=True)
def html(x):
    st.markdown(x, unsafe_allow_html=True)
HELLO = "Halo! Saya RouteAI Copilot. Saya siap membantu menganalisis beberapa alternatif rute."
for k, v in {"page": "Dashboard", "depot": None, "customers": [], "results": None, "trip": None,
             "stop": 0, "vehicle": "🛻 Pickup", "capacity": 1000, "fuel_eff": 10,
             "fuel_price": 13500, "ferry_fee": 0, "updated": 0, "geo_cache": {}, "sig": "", "chat": [{"role": "assistant", "content": HELLO}]}.items():
    S.setdefault(k, v)
def signature():
    return str((S.depot, S.customers, S.vehicle, S.fuel_price, S.fuel_eff, S.ferry_fee))
def drop_stale():
    if S.results and signature() != S.sig: S.results, S.trip = None, None
def tt_key():
    return st.secrets["TOMTOM_API_KEY"]
def place_picker(label, key):
    q = st.text_input(label, key=f"{key}_q", placeholder="Ketik nama tempat lalu klik Cari")
    if st.button("🔍 Cari", key=f"{key}_btn") and q.strip():
        try:
            r = requests.get(f"https://api.tomtom.com/search/2/search/{requests.utils.quote(q, safe='')}.json",
                             params={"key": tt_key(), "countrySet": "ID", "limit": 8}, timeout=10)
            r.raise_for_status()
            opts = []
            for f in r.json().get("results", []):
                parts = [f.get("poi", {}).get("name"), f.get("address", {}).get("freeformAddress")]
                lab = ", ".join(x for x in parts if x)
                S.geo_cache[lab] = {"name": lab, "lat": f["position"]["lat"], "lon": f["position"]["lon"]}
                opts.append(lab)
            S[f"{key}_opts"] = opts
            if not opts: st.warning("Lokasi tidak ditemukan. Coba pilih lewat peta.")
        except Exception as e:
            st.error(f"Pencarian gagal: {e}")
    with st.expander("📌 Atau pilih titik di peta (blok / rumah / gang)"):
        base = S.depot or {"lat": 0.5071, "lon": 101.4478}
        m = folium.Map([base["lat"], base["lon"]], zoom_start=16)
        m.add_child(folium.LatLngPopup())
        click = st_folium(m, height=300, width=None, key=f"{key}_map").get("last_clicked")
        if click and st.button("Pakai titik ini", key=f"{key}_pin"):
            lab = f"Pin {click['lat']:.6f}, {click['lng']:.6f}"
            S.geo_cache[lab] = {"name": lab, "lat": click["lat"], "lon": click["lng"]}
            S[f"{key}_opts"] = [lab]
    opts = S.get(f"{key}_opts", [])
    return st.selectbox("Pilih hasil", opts, key=f"{key}_sel") if opts else None
def gmap(stops, path=(), color="blue", height=450):
    m = folium.Map([S.depot["lat"], S.depot["lon"]], zoom_start=12)
    for i, p in enumerate([S.depot] + stops):
        folium.Marker([p["lat"], p["lon"]], tooltip=f"{i}. {p['customer']}" if i else "Depot", icon=folium.Icon(color=color if i else "red")).add_to(m)
    folium.TileLayer("https://api.tomtom.com/traffic/map/4/tile/flow/relative0/{z}/{x}/{y}.png?key=" + tt_key(),
                     attr="Lalu lintas © TomTom", name="Lalu lintas", overlay=True).add_to(m)
    if path:
        folium.PolyLine(path, color=color, weight=6).add_to(m)
        m.fit_bounds(path)
    st_folium(m, height=height, width=None, key=f"map_{color}_{height}", returned_objects=[])
def rain_mm(points):
    try:
        data = requests.get("https://api.open-meteo.com/v1/forecast", timeout=10, params={"latitude": ",".join(str(p[0]) for p in points),
            "longitude": ",".join(str(p[1]) for p in points), "current": "precipitation"}).json()
        return max(d["current"]["precipitation"] for d in (data if isinstance(data, list) else [data]))
    except Exception:
        return None
def haversine(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))
def nearest_neighbor(cur, customers):
    rem, out = customers.copy(), []
    while rem:
        nxt = min(rem, key=lambda x: haversine(*cur, x["lat"], x["lon"]))
        out.append(nxt)
        cur = (nxt["lat"], nxt["lon"])
        rem.remove(nxt)
    return out
@st.cache_data(show_spinner=False, ttl=240)
def road_route(points, mode, weight, optimize):
    locs = ":".join(f"{a},{b}" for a, b in points)
    params = {"key": tt_key(), "traffic": "true", "travelMode": mode, "sectionType": "ferry", "computeBestOrder": str(optimize and len(points) > 3).lower()}
    if weight:
        params.update(vehicleWeight=weight, vehicleCommercial="true")
    r = requests.get(f"https://api.tomtom.com/routing/1/calculateRoute/{locs}/json", params=params, timeout=20)
    if r.status_code == 400 and "NO_ROUTE" in r.text: return None
    if not r.ok:  # jangan tampilkan URL karena berisi API key
        raise RuntimeError(f"TomTom {r.status_code}: cek API key, kuota, atau titik lokasi")
    data = r.json()
    rt = data["routes"][0]
    order = [w["providedIndex"] for w in sorted(data.get("optimizedWaypoints", []), key=lambda w: w["optimizedIndex"])]
    legs = [{"duration": f"{x['summary']['travelTimeInSeconds']}s", "distanceMeters": x["summary"]["lengthInMeters"]} for x in rt["legs"]]
    return {"distanceMeters": rt["summary"]["lengthInMeters"], "legs": legs,
            "duration": f"{rt['summary']['travelTimeInSeconds']}s", "delay": rt["summary"].get("trafficDelayInSeconds", 0),
            "ferry": any(x["sectionType"] == "FERRY" for x in rt.get("sections", [])), "polyline": {"geoJsonLinestring": {"coordinates": [
                [p["longitude"], p["latitude"]] for leg in rt["legs"] for p in leg["points"]]}},
            "optimizedIntermediateWaypointIndex": order or list(range(len(points) - 2))}
def calculate_route(start, order, rain, optimize=False):
    _, _, mode, _, co2 = VEHICLES[S.vehicle]
    weight = {2200: 5500, 4500: 8000}.get(VEHICLES[S.vehicle][0], 0) if mode == "truck" else 0
    rt = road_route([start] + [(c["lat"], c["lon"]) for c in order] + [start], mode, weight, optimize)
    if not rt:
        return None
    if optimize and len(order) > 1:
        order = [order[i] for i in rt["optimizedIntermediateWaypointIndex"]]
    # asumsi perlambatan karena hujan
    slow = 1.0 if not rain else 1.25 if rain > 7 or mode == "motorcycle" else 1.1
    load, load_km = sum(c["demand"] for c in order), 0
    for leg, c in zip(rt["legs"], order + [{"demand": 0}]):
        load_km += load * leg.get("distanceMeters", 0) / 1000
        load -= c["demand"]
    distance = rt["distanceMeters"] / 1000
    fuel = distance / S.fuel_eff
    return {"order": order, "geometry": [[a, b] for b, a in rt["polyline"]["geoJsonLinestring"]["coordinates"]],
        "distance": distance, "eta": float(rt["duration"][:-1]) / 60 * slow,
        "legs": [float(x["duration"][:-1]) / 60 * slow for x in rt["legs"]], "load_km": load_km, "ferry": rt["ferry"], "delay": rt["delay"] / 60,
        "fuel_used": fuel, "fuel_cost": fuel * S.fuel_price + (S.ferry_fee if rt["ferry"] else 0), "co2": fuel * co2, }
@st.cache_data(show_spinner=False, ttl=86400)
def is_island(d, c, mode):
    r = road_route((d, c, d), mode, 0, False)
    return r is None or r["ferry"]
def split():
    if not S.depot:
        return S.customers, []
    d, mode = (S.depot["lat"], S.depot["lon"]), VEHICLES[S.vehicle][2]
    try:
        flags = [is_island(d, (c["lat"], c["lon"]), mode) for c in S.customers]
    except Exception as e:
        st.error(f"Gagal cek antarpulau: {e}")
        return S.customers, []
    return ([c for c, f in zip(S.customers, flags) if not f], [c for c, f in zip(S.customers, flags) if f])
def build_results():
    d, cs = (S.depot["lat"], S.depot["lon"]), split()[0]
    if not cs:
        return False
    balanced = sorted(cs, key=lambda x: haversine(*d, x["lat"], x["lon"]) + x["demand"] * 0.3)
    try:
        rain = rain_mm([d] + [(c["lat"], c["lon"]) for c in cs])
        res = {"Shortest Distance": calculate_route(d, nearest_neighbor(d, cs), rain),
               "Fastest Delivery": calculate_route(d, cs, rain, optimize=True), "Balanced Route": calculate_route(d, balanced, rain)}
    except Exception as e:
        st.error(f"Pembuatan rute gagal: {e}")
        return False
    if not all(res.values()):
        st.error("Tidak ada jalur darat/feri (kemungkinan beda pulau). Kirim antarpulau lewat kargo laut/udara, "
                 "lalu pakai depot di pulau tujuan. Hapus customer di pulau lain dari rute ini.")
        return False
    S.results, S.sig, S.updated = res, signature(), time.time()
    S.rain = "data tidak tersedia" if rain is None else f"{rain} mm"
    return True
def best_route():
    res = S.results
    weights = {"eta": 0.5, "fuel_cost": 0.3, "load_km": 0.2}
    name = min(res, key=lambda n: sum(w * res[n][k] / max(min(r[k] for r in res.values()), 0.1) for k, w in weights.items()))
    return name, res[name]
def island_section(island):
    st.divider(); st.header("⛴ Pengiriman Antarpulau")
    a, b = st.columns(2)
    air = a.number_input("Tarif kargo udara (Rp/kg), isi sesuai ekspedisi", 0, value=35000, step=1000)
    sea = b.number_input("Tarif kargo laut (Rp/kg), isi sesuai ekspedisi", 0, value=8000, step=500)
    d, total, longest = (S.depot["lat"], S.depot["lon"]), 0, 0
    for i, c in enumerate(island):
        try:
            r = road_route([d, (c["lat"], c["lon"]), d], VEHICLES[S.vehicle][2], 0, False)
        except Exception as e:
            st.error(f"Gagal cek {c['customer']}: {e}"); continue
        km = haversine(*d, c["lat"], c["lon"])
        opts = {"Kargo udara": (km / 600 + 8, c["demand"] * air), "Kargo laut": (km * 1.3 / 25 + 48, c["demand"] * sea)}
        if r:
            leg = r["legs"][0]
            cost = leg["distanceMeters"] / 1000 / S.fuel_eff * S.fuel_price + S.ferry_fee
            opts["Darat + feri"] = (float(leg["duration"][:-1]) / 3600, cost)
        names = sorted(opts, key=lambda n: opts[n][1])  # termurah dipilih lebih dulu
        with st.container(border=True):
            st.write(f"**{c['customer']}**, {c['demand']} kg, {c['address']}")
            st.dataframe(pd.DataFrame([{"Cara kirim": n, "Perkiraan jam": round(opts[n][0], 1),
                                        "Perkiraan biaya (Rp)": round(opts[n][1])} for n in names]), hide_index=True)
            pick = st.radio("Pilih cara kirim", names, horizontal=True, key=f"ship_{i}_{c['customer']}")
        total += opts[pick][1]; longest = max(longest, opts[pick][0])
    route = best_route()[1] if S.results else {"fuel_cost": 0, "eta": 0}
    st.subheader("🧾 Ringkasan Gabungan")
    x, y, z = st.columns(3)
    x.metric("Biaya sepulau", f"Rp{route['fuel_cost']:,.0f}"); y.metric("Biaya antarpulau", f"Rp{total:,.0f}")
    z.metric("Total biaya", f"Rp{route['fuel_cost'] + total:,.0f}")
    st.write(f"Rute sepulau {route['eta']:.0f} menit. Kiriman antarpulau terlama sekitar {longest:.0f} jam.")
    st.caption("Kargo udara/laut adalah perkiraan kasar dari jarak garis lurus dan waktu proses asumsi, bukan jadwal asli.")
def ai_analysis(question):
    data = "".join(f"\n{n}: {d['distance']:.2f} km, {d['eta']:.0f} menit, Rp{d['fuel_cost']:,.0f}" for n, d in S.results.items())
    try:
        client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
        return client.models.generate_content(model=GEMINI_MODEL, contents=(
            "Kamu adalah RouteAI Copilot. Jawab dalam Bahasa Indonesia. Bandingkan ketiga rute "
            f"bila relevan.\nRekomendasi sistem: {best_route()[0]}\nData:{data}\n" f"Pertanyaan: {question}")).text
    except Exception as e:
        q = question.lower()
        if "hemat" in q:
            return f"Rute paling hemat adalah **{min(S.results, key=lambda n: S.results[n]['fuel_cost'])}**."
        if "cepat" in q:
            return f"Rute tercepat adalah **{min(S.results, key=lambda n: S.results[n]['eta'])}**."
        if "banding" in q:
            return "## Perbandingan\n" + data.replace("\n", "\n- ")
        return "Kuota Gemini sedang habis." if "429" in str(e) else "AI sementara tidak tersedia."
def ask_copilot(prompt):
    S.chat.append({"role": "user", "content": prompt})
    with st.spinner("AI sedang berpikir..."):
        S.chat.append({"role": "assistant", "content": ai_analysis(prompt)})
    st.rerun()
PAGES = ["Dashboard", "Planner", "AI Copilot"]
with st.sidebar:
    st.title("🚚 RouteAI"); st.caption("Enterprise Dashboard"); st.divider(); st.radio("Menu", PAGES, key="page"); st.divider()
    if st.button("🗑 Reset"):
        S.depot, S.customers, S.results, S.trip = None, [], None, None
        S.chat = [{"role": "assistant", "content": "Halo! Saya siap membantu lagi."}]
        for k in ("depot_opts", "cust_opts"):
            S.pop(k, None)
        st.rerun()
page = S.page
drop_stale()
if page == "Dashboard":
    html("""<div class="hero"><div class="hero-popup"><h1>🚚 RouteAI Enterprise</h1>
<p>AI-powered delivery decision support dengan visual premium, real road routing, dan analisis cerdas dalam satu dashboard.</p></div></div>""")
    st.write("")
    b = best_route()[1] if S.results else {"distance": 0, "eta": 0, "fuel_cost": 0}
    cards = [("👥", "Customers", len(S.customers)), ("📍", "Distance", f"{b['distance']:.1f} km"),
             ("⛽", "Fuel Cost", f"Rp {b['fuel_cost']:,.0f}"), ("⏱", "ETA", f"{b['eta']:.0f} min")]
    for col, (icon, title, val) in zip(st.columns(4), cards):
        col.markdown(f"""<div class="card" style="text-align:left;"><div style="font-size:32px;">{icon}</div>
<div style="font-size:13px;color:#8090BF;margin-top:8px;">{title}</div>
<div style="font-size:30px;font-weight:800;color:#2445A8;margin-top:6px;">{val}</div></div>""",
                     unsafe_allow_html=True)
elif page == "Planner":
    st.title("🗺 Route Planner"); st.caption("Rancang pengiriman dan biarkan AI membandingkan beberapa alternatif rute.")
    left, right = st.columns([1, 1.4])
    with left:
        with st.container(border=True):
            st.subheader("📍 Depot")
            choice = place_picker("Cari depot", "depot")
            if choice:
                S.depot = S.geo_cache[choice]
            if S.depot:
                st.success("Depot berhasil dipilih."); st.caption(S.depot["name"])
        st.write("")
        with st.container(border=True):
            st.subheader("🚚 Kendaraan")
            v = st.selectbox("Jenis kendaraan", list(VEHICLES), index=list(VEHICLES).index(S.vehicle))
            if v != S.vehicle:
                S.vehicle = v
                S.capacity, S.fuel_eff = VEHICLES[v][:2]
            S.capacity = st.number_input("Kapasitas (kg)", min_value=1, value=S.capacity, step=10)
        st.write("")
        with st.container(border=True):
            st.subheader("⛽ BBM"); S.fuel_price = st.number_input("Harga BBM (Rp/L)", min_value=5000, value=S.fuel_price, step=500)
            S.fuel_eff = st.slider("Efisiensi BBM (km/L)", 3, 60, S.fuel_eff)
            S.ferry_fee = st.number_input("Tarif feri total (Rp), jika menyeberang", min_value=0, value=S.ferry_fee, step=10000)
        st.write("")
        with st.container(border=True):
            st.subheader("🌦 Kondisi"); st.info("Lalu lintas (TomTom) dan cuaca (Open-Meteo) terisi otomatis, diperbarui tiap 5 menit.")
    with right:
        with st.container(border=True):
            st.subheader("📦 Tambah Customer")
            cname = st.text_input("Nama Customer")
            choice = place_picker("Alamat customer", "cust")
            demand = st.number_input("Demand (kg)", min_value=1, value=5)
            note = st.text_input("Patokan (blok, no. rumah, warna pagar)")
            if st.button("➕ Tambah Customer"):
                if cname and choice and len(S.customers) < 25:
                    loc = S.geo_cache[choice]
                    S.customers.append({"customer": cname, "address": f"{loc['name']} {note}".strip(), "lat": loc["lat"], "lon": loc["lon"], "demand": demand})
                    st.rerun()
                else:
                    st.error("Lengkapi nama dan alamat (maksimal 25 customer).")
        st.write(""); st.subheader("📋 Customer List")
        for i, c in enumerate(S.customers):
            with st.container(border=True):
                a, b = st.columns([5, 1])
                a.write(f"**{c['customer']}**"); a.caption(c["address"]); a.caption(f"Demand: {c['demand']} kg")
                if b.button("🗑", key=f"delete_{i}"):
                    S.customers.pop(i); st.rerun()
        if not S.customers:
            st.info("Belum ada customer.")
        st.write(""); st.subheader("🛰 Live Preview")
        if S.depot:
            gmap(S.customers, height=350)
        else:
            st.info("Pilih depot terlebih dahulu.")
    st.divider()
    local, island = split()
    if island:
        st.info(f"{len(island)} customer antarpulau dipisahkan, lihat bagian Pengiriman Antarpulau di bawah.")
    used, cap = sum(c["demand"] for c in local), S.capacity
    if used > cap:
        over, trips = used - cap, math.ceil(used / cap)
        html(f"""<div class="capacity-warning"><h3>⚠️ Capacity Exceeded</h3>
<p>Total muatan <b>{used} kg</b> melebihi kapasitas kendaraan <b>{cap} kg</b>.</p>
<p>Muatan berlebih: <b>{over} kg</b></p></div>""")
        html(f"""<div class="card">

## 🤖 RouteAI Recommendation

- **Minimal {trips} trip** atau **{trips} kendaraan** diperlukan.
- Muatan berlebih sebesar **{over} kg**.
- Prioritaskan skenario **Balanced Route** agar distribusi beban lebih merata.
- Pertimbangkan membagi pengiriman menjadi beberapa perjalanan.

</div>""")
    else:
        st.success(f"✅ Kapasitas masih aman. Sisa kapasitas: **{cap - used} kg**.")
    st.write("")
    if st.button("🚀 Generate Route", type="primary", disabled=used > cap):
        if not S.depot:
            st.error("Pilih depot terlebih dahulu.")
        elif not local:
            st.error("Tambahkan minimal satu customer.")
        else:
            with st.spinner("🤖 AI sedang membandingkan seluruh alternatif rute..."):
                ok = build_results()
            if ok:
                S.trip = None; st.rerun()
    drop_stale()
    if S.results and S.depot:
        st.success("Tiga skenario berhasil dibuat."); st.divider(); st.header("🗺 Route Comparison")
        name, best = best_route()
        sea = " Ada penyeberangan feri: cek jadwal dan tarifnya." if best["ferry"] else ""
        html(f"""<div class="card"><h3>🏆 Rekomendasi Terbaik: {name}</h3>
<p>{best['eta']:.0f} menit, {best['distance']:.1f} km, Rp{best['fuel_cost']:,.0f}, hujan: {S.rain}, tambahan macet {best['delay']:.0f} menit.{sea}</p>
<p>Pertimbangan: waktu 50%, biaya 30%, muatan yang dibawa 20%.</p></div>""")
        st.write("")
        @st.fragment(run_every="300s")
        def auto_refresh():
            if time.time() - S.updated > 290:
                road_route.clear()
                if build_results():
                    st.rerun()
            st.caption(f"Terakhir diperbarui {datetime.fromtimestamp(S.updated):%H:%M} (waktu server)")
        auto_refresh()
        if st.button("🔄 Perbarui rute & cuaca"):
            road_route.clear()
            if build_results():
                st.rerun()
        if not S.trip:
            if st.button("▶ Mulai Rute", type="primary"):
                S.trip = best["order"] + [{**S.depot, "customer": "Kembali ke depot"}]
                S.stop = 0; st.rerun()
        else:
            with st.container(border=True):
                if S.stop < len(S.trip):
                    t = S.trip[S.stop]
                    st.subheader(f"🧭 Tujuan {S.stop + 1}/{len(S.trip)}: {t['customer']}"); st.caption(t.get("address", t.get("name", "")))
                    st.link_button("Buka navigasi Google Maps", "https://www.google.com/maps/dir/?api=1&dir_action=navigate"
                                   f"&destination={t['lat']},{t['lon']}&travelmode={VEHICLES[S.vehicle][3]}")
                    if st.button("✅ Sudah sampai, lanjut"):
                        S.stop += 1; st.rerun()
                else:
                    st.success("Semua pengiriman selesai.")
                if st.button("Akhiri perjalanan"):
                    S.trip = None; st.rerun()
        why = [(st.success, "- Jarak paling pendek.\n- Biaya BBM paling rendah.\n- Cocok untuk efisiensi operasional."),
               (st.info, "- ETA tercepat.\n- Cocok untuk pesanan prioritas."),
               (st.warning, "- Menyeimbangkan jarak dan distribusi beban.\n- Cocok untuk operasional harian.")]
        summary = []
        tabs = st.tabs(["🔵 Shortest Distance", "🟢 Fastest Delivery", "🟠 Balanced Route"], on_change="rerun", key="route_tabs")
        for tab, (n, color), (box, text) in zip(tabs, COLORS.items(), why):
            with tab:
                r = S.results[n]
                if tab.open:
                    gmap(r["order"], r["geometry"], color)
                cols = st.columns(4)
                cols[0].metric("Distance", f"{r['distance']:.2f} km")
                cols[1].metric("ETA", f"{r['eta']:.0f} min")
                cols[2].metric("Fuel", f"{r['fuel_used']:.2f} L")
                cols[3].metric("Cost", f"Rp{r['fuel_cost']:,.0f}")
                st.metric("CO₂", f"{r['co2']:.2f} kg")
                box("**Mengapa dipilih?**\n\n" + text)
                st.write("### 📦 Delivery Timeline")
                now, timeline = datetime.strptime("08:00", "%H:%M"), []
                for c, minutes in zip(r["order"], r["legs"]):
                    now += timedelta(minutes=minutes)
                    timeline.append({"Customer": c["customer"], "ETA": now.strftime("%H:%M")})
                st.dataframe(pd.DataFrame(timeline), use_container_width=True)
                summary.append({"Scenario": n, "Distance": round(r["distance"], 2),
                                "ETA": round(r["eta"], 1), "Fuel Cost": round(r["fuel_cost"]), "CO₂": round(r["co2"], 2)})
        st.divider(); st.header("📊 Route Analytics")
        df = pd.DataFrame(summary)
        st.dataframe(df, use_container_width=True)
        for col, metric, title in zip(st.columns(2), ["Distance", "Fuel Cost"], ["Distance Comparison", "Fuel Cost Comparison"]):
            col.subheader(title); col.bar_chart(df.set_index("Scenario")[metric])
        short = df.loc[df["Distance"].idxmin()]
        fast = df.loc[df["ETA"].idxmin()]
        far = df["Distance"].max()
        saving = (far - short["Distance"]) / far * 100 if far else 0
        html(f"""<div class="card">

## 🤖 AI Insight

- Rute paling efisien adalah **{short['Scenario']}**.
- Rute tercepat adalah **{fast['Scenario']}**.
- Potensi penghematan mencapai **{saving:.1f}%** dibanding rute terpanjang.

</div>""")
        st.divider(); st.header("⚖ Before vs After")
        pts = [(p["lat"], p["lon"]) for p in [S.depot] + local + [S.depot]]
        before = sum(haversine(*a, *b) for a, b in zip(pts, pts[1:]))
        a, b = st.columns(2)
        a.metric("Before (Urutan Input, garis lurus)", f"{before:.2f} km"); a.metric("Fuel Cost", f"Rp{before / S.fuel_eff * S.fuel_price:,.0f}")
        b.metric("After AI (jalan raya)", f"{short['Distance']:.2f} km"); b.metric("Fuel Cost", f"Rp{short['Fuel Cost']:,.0f}")
        st.caption("Catatan: 'Before' dihitung dengan jarak garis lurus, 'After' dengan rute jalan raya, "
                   "sehingga angkanya tidak sepenuhnya sebanding.")
        st.divider(); st.header("🚚 Vehicle Utilization")
        util = min(used / cap * 100, 100)
        st.metric("Capacity Usage", f"{util:.1f}%"); st.progress(util / 100); st.subheader("Distribusi Kapasitas")
        st.bar_chart(pd.DataFrame({"Status": ["Terpakai", "Sisa"], "Value": [used, max(cap - used, 0)]}).set_index("Status"))
        st.divider(); st.header("📄 Export Report")
        report = "\n\n".join(["ROUTEAI ENTERPRISE REPORT\n=========================",
            f"Tanggal:\n{datetime.now():%d/%m/%Y %H:%M}", f"Depot:\n{S.depot['name']}",
            f"Customer sepulau:\n{len(local)}\n\nCustomer antarpulau:\n{len(island)}", f"REKOMENDASI AI\n--------------\n{name}",
            f"Distance:\n{best['distance']:.2f} km", f"ETA:\n{best['eta']:.0f} menit",
            f"Fuel Used:\n{best['fuel_used']:.2f} L", f"Fuel Cost:\nRp{best['fuel_cost']:,.0f}",
            f"CO₂:\n{best['co2']:.2f} kg", "Generated by RouteAI Enterprise"])
        a, b = st.columns(2)
        a.download_button("📥 Download TXT Report", report, "RouteAI_Report.txt", mime="text/plain")
        b.download_button("📊 Download CSV Summary", df.to_csv(index=False), "RouteAI_Summary.csv", mime="text/csv")
        st.divider(); st.header("🌱 Sustainability Score")
        co2 = best["co2"]
        score, label = ((95, "Excellent") if co2 < 5 else (82, "Good") if co2 < 10 else (68, "Moderate") if co2 < 20 else (50, "Needs Improvement"))
        st.metric("Sustainability Score", f"{score}/100"); st.progress(score / 100); st.caption(f"Kategori: **{label}**")
        html(f"""<div class="card">

### 🌍 AI Environmental Insight

Estimasi emisi perjalanan sekitar **{co2:.2f} kg CO₂**.

Dengan memilih rute **{name}**, perusahaan dapat menyeimbangkan waktu tempuh,
konsumsi bahan bakar, dan muatan sehingga operasional lebih efisien.

</div>""")
    if island and S.depot:
        island_section(island)
else:
    st.title("🤖 RouteAI Copilot"); st.caption("AI Decision Support untuk membantu memilih strategi pengiriman terbaik.")
    if not S.results:
        st.info("Silakan Generate Route terlebih dahulu di menu Planner.")
    else:
        badges = "".join(f'<div style="background:rgba(255,255,255,.15);padding:12px 18px;border-radius:14px;"><b>{a}</b><br>{b}</div>'
            for a, b in [(len(S.customers), "Customers"), (3, "Route Scenarios"), ("AI", "Gemini Copilot"), ("TomTom", "Live Traffic Routing")])
        html(f"""<div class="hero"><h1>🚚 RouteAI Enterprise</h1>
<p style="font-size:20px;">AI-Powered Delivery Decision Support System</p>
<p>Optimize delivery routes, fuel costs, ETA, and operational decisions through intelligent route comparison.</p>
<div style="display:flex;gap:18px;margin-top:20px;flex-wrap:wrap;position:relative;z-index:1;">{badges}</div></div>""")
        st.write(""); st.subheader("⚡ Quick Action")
        quick = [("💰 Rute Paling Hemat", "Rute mana yang paling hemat?"), ("⚡ Rute Tercepat", "Rute mana yang paling cepat?"),
                 ("📊 Bandingkan Semua Rute", "Bandingkan ketiga rute.")]
        for col, (label, prompt) in zip(st.columns(3), quick):
            if col.button(label):
                ask_copilot(prompt)
        st.divider(); st.subheader("💬 Chat")
        for msg in S.chat:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
        question = st.chat_input("Contoh: Mana rute terbaik kalau prioritasnya hemat BBM?")
        if question:
            ask_copilot(question)
        st.divider(); st.subheader("💡 Pertanyaan yang Bisa Dicoba")
        questions = ["Mana rute yang paling hemat biaya BBM?", "Apa perbedaan Shortest Distance dan Fastest Delivery?",
                     "Kenapa Balanced Route dipilih?", "Customer mana yang paling jauh dari depot?",
                     "Berapa potensi penghematan dibanding rute biasa?", "Jika hujan, strategi mana yang lebih cocok?", "Bagaimana mengurangi emisi CO₂?"]
        st.markdown("\n".join(f"- {x}" for x in questions)); st.divider()
        st.subheader("🧠 AI Decision Support")
        st.dataframe(pd.DataFrame({"Skenario": list(COLORS), "Kelebihan": ["Hemat BBM", "ETA Tercepat", "Seimbang"],
            "Cocok": ["Biaya Operasional", "Deadline Ketat", "Distribusi Harian"], }), use_container_width=True, hide_index=True)
        html("""<div class="card">

### Mengapa AI memberikan beberapa alternatif?

RouteAI tidak hanya mencari satu rute terbaik. Sistem membandingkan beberapa skenario sehingga
pengguna dapat memilih strategi sesuai prioritas operasional, apakah ingin menghemat biaya,
mengejar waktu, atau menjaga keseimbangan distribusi.

</div>""")
st.divider()
html("""<div style="text-align:center;padding:30px;background:linear-gradient(135deg,#0B5FFF,#60A5FA);border-radius:22px;color:white;"><h2 style="color:white;">🚚 RouteAI Enterprise</h2><p>AI-Powered Delivery Decision Support System</p>
<p>Built with Streamlit • OpenStreetMap • TomTom • Gemini AI</p><p>© 2026 RouteAI Enterprise</p></div>""")
