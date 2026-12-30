import base64, json, math, urllib.parse, urllib.request
import pandas as pd
import streamlit as st
from streamlit_js_eval import get_geolocation

AGENT = {"User-Agent": "AI-SmartCare-student-project/1.0"}

def fetch(url, data=None):
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=AGENT), timeout=30) as r:
        return json.load(r)

@st.cache_data(ttl=86400, show_spinner=False)
def locate(place):
    q = urllib.parse.urlencode({"q": place, "format": "json", "limit": 1})
    found = fetch("https://nominatim.openstreetmap.org/search?" + q)
    return (float(found[0]["lat"]), float(found[0]["lon"])) if found else None

@st.cache_data(ttl=3600, show_spinner="Finding doctors nearby...")
def nearby(lat, lon):
    query = f'[out:json][timeout:25];nwr["amenity"~"^(doctors|clinic|hospital)$"](around:15000,{lat},{lon});out center 200;'
    result = fetch("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": query}).encode())
    places = []
    for e in result["elements"]:
        tags, pos = e.get("tags", {}), e.get("center", e)
        if "name" not in tags:
            continue
        km = 111 * math.hypot(pos["lat"] - lat, (pos["lon"] - lon) * math.cos(math.radians(lat)))
        places.append({"name": tags["name"], "lat": pos["lat"], "lon": pos["lon"], "km": km,
                       "type": tags["amenity"], "phone": tags.get("phone") or tags.get("contact:phone"),
                       "speciality": tags.get("healthcare:speciality", "")})
    return sorted(places, key=lambda p: p["km"])

AUTO, OTHER = "My current location (auto)", "Other (type below)"
TOWNS = ["Cuddalore", "Manjakuppam, Cuddalore", "Pachayankuppam, Cuddalore", "Nellikuppam", "Panruti",
         "Chidambaram", "Virudhachalam", "Neyveli", "Villupuram", "Puducherry", "Chennai"]

def sidebar_map():
    with open("assets/pin.png", "rb") as f:
        pin = base64.b64encode(f.read()).decode()
    st.markdown(f"<img src='data:image/png;base64,{pin}' style='height:24px;vertical-align:middle;margin-right:8px'><b>Select location</b>", unsafe_allow_html=True)
    pick = st.selectbox("Select location", [AUTO, *TOWNS, OTHER], key="pick", label_visibility="collapsed")
    typed = st.text_input("Town or area", key="typed").strip() if pick == OTHER else ""
    st.session_state.city = typed or (pick if pick in TOWNS else "Cuddalore, Tamil Nadu")

def find_position():
    """Returns (latitude, longitude, label), or None while we still need the location."""
    manual = st.text_input("Wrong location? Type your town or area", key="override").strip()
    pick = st.session_state.get("pick", AUTO)
    if not manual and pick == AUTO:
        if "gps" not in st.session_state:
            if not st.checkbox("📍 Allow location to find doctors near me", key="allow"):
                return None
            data = get_geolocation()
            if data is None:
                st.info("Choose Allow when your browser asks for location.")
                return None
            if "coords" not in data:
                st.warning("Location was not shared. Type your town above, or pick it in the sidebar.")
                return None
            c = data["coords"]
            st.session_state.gps = (round(c["latitude"], 3), round(c["longitude"], 3))
        return (*st.session_state.gps, "your current location")
    place = manual or st.session_state.city
    here = locate(f"{place}, India")
    if not here:
        st.warning("Place not found. Try a nearby town name.")
        return None
    return (*here, place)

@st.fragment  # keeps the prediction on screen while the location is chosen
def show(specialist="General Physician"):
    st.subheader("Suggested doctors")
    st.write(f"Based on your result, see a **{specialist}**.")
    try:
        found = find_position()
        if not found:
            return
        lat, lon, label = found
        places = nearby(lat, lon)
    except Exception:
        st.warning("The map service is busy. Please try again in a minute.")
        return
    st.caption(f"Showing results near {label}.")
    if not places:
        st.info("No listed doctors within 15 km. Visit your nearest government hospital.")
        return
    word = specialist.split()[0].lower()[:6]  # e.g. "dermat", "cardio"
    top = sorted(places, key=lambda p: word not in p["speciality"].lower())[:8]
    st.caption("Call first to confirm one is available. Source: OpenStreetMap, which may be incomplete.")
    st.map(pd.DataFrame(top)[["lat", "lon"]], height=300)
    for p in top:
        phone = f" · 📞 {p['phone']}" if p["phone"] else ""
        st.markdown(f"**{p['name']}**  \n{p['type'].title()} · {p['km']:.1f} km{phone}")
    st.caption("In an emergency, call 108.")
