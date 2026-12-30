import streamlit as st
from supabase import create_client
from PIL import Image, ImageDraw, ImageOps
from streamlit_image_coordinates import streamlit_image_coordinates
import io, time, math, requests
import cv2
import numpy as np

st.set_page_config(page_title="Body Measure App", layout="centered")

url = st.secrets["SUPABASE_URL"].rstrip("/")
key = st.secrets["SUPABASE_KEY"]
supabase = create_client(url, key)

def upload_to_supabase(bucket: str, path: str, file_bytes: bytes, mime_type: str):
    upload_url = f"{url}/storage/v1/object/{bucket}/{path}"
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": mime_type or "image/jpeg",
        "x-upsert": "true"
    }
    resp = requests.post(upload_url, headers=headers, data=file_bytes)
    if resp.status_code not in (200, 201):
        raise Exception(f"Σφάλμα Storage ({resp.status_code}): {resp.text}")

def download_from_supabase(bucket: str, path: str) -> bytes:
    dl_url = f"{url}/storage/v1/object/{bucket}/{path}"
    headers = {"Authorization": f"Bearer {key}", "apikey": key}
    resp = requests.get(dl_url, headers=headers)
    if resp.status_code != 200:
        raise Exception(f"Σφάλμα Λήψης ({resp.status_code}): {resp.text}")
    return resp.content

def generate_a4_marker_sheet() -> bytes:
    """Δημιουργεί έτοιμη σελίδα Α4 (300 DPI) με ArUco Marker ακριβώς 15x15 cm στο κέντρο"""
    a4_w, a4_h = 2480, 3508  # A4 σε 300 DPI (21.0 x 29.7 cm)
    marker_px = 1772         # Ακριβώς 15.0 cm σε 300 DPI

    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    marker_img = cv2.aruco.generateImageMarker(aruco_dict, 0, marker_px)

    sheet = np.ones((a4_h, a4_w), dtype=np.uint8) * 255
    x_off = (a4_w - marker_px) // 2
    y_off = (a4_h - marker_px) // 2
    sheet[y_off:y_off + marker_px, x_off:x_off + marker_px] = marker_img

    pil_sheet = Image.fromarray(sheet).convert("RGB")
    draw = ImageDraw.Draw(pil_sheet)
    draw.rectangle([(15, 15), (a4_w - 15, a4_h - 15)], outline=(180, 180, 180), width=4)

    buf = io.BytesIO()
    pil_sheet.save(buf, format="PNG")
    return buf.getvalue()

def detect_aruco_marker(pil_img: Image.Image):
    """Εντοπίζει αυτόματα το ArUco Marker (15.0 cm) και επιστρέφει (px_size, box_points)"""
    img_np = np.array(pil_img)
    gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)

    aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    parameters = cv2.aruco.DetectorParameters()
    detector = cv2.aruco.ArucoDetector(aruco_dict, parameters)

    corners, ids, _ = detector.detectMarkers(gray)
    if ids is not None and len(corners) > 0:
        pts = corners[0][0]  # 4 γωνίες του τετραγώνου
        # Μέσος όρος των 4 πλευρών του τετραγώνου σε pixels
        side1 = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        side2 = math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
        side3 = math.hypot(pts[3][0] - pts[2][0], pts[3][1] - pts[2][1])
        side4 = math.hypot(pts[0][0] - pts[3][0], pts[0][1] - pts[3][1])
        avg_side_px = (side1 + side2 + side3 + side4) / 4.0
        return avg_side_px, np.int32(pts)

    return None, None

if "admin_mode" not in st.session_state:
    st.session_state.admin_mode = st.query_params.get("admin") == "1"

if st.button("🔒" if not st.session_state.admin_mode else "⬅️ Επιστροφή"):
    st.session_state.admin_mode = not st.session_state.admin_mode
    st.rerun()

is_admin_route = st.session_state.admin_mode

# ==========================================
# 1. ΟΘΟΝΗ ΧΡΗΣΤΩΝ (PUBLIC LINK)
# ==========================================
if not is_admin_route:
    st.title("📤 Αποστολή Φωτογραφιών")
    st.info(
        "📌 **Οδηγία Λήψης:**\n"
        "1. Κατεβάστε και εκτυπώστε τη **Σελίδα Αναφοράς Α4** παρακάτω (χωρίς αλλαγή κλίμακας / 100%).\n"
        "2. Κολλήστε τη σελίδα στον τοίχο δίπλα σας, σταθείτε ίσια με την πλάτη στον ίδιο τοίχο και βγάλτε **2 ολόσωμες φωτογραφίες** (ανφάς & προφίλ)."
    )

    st.download_button(
        label="🖨️ Κατέβασμα Σελίδας Αναφοράς Α4 (Έτοιμη για εκτύπωση)",
        data=generate_a4_marker_sheet(),
        file_name="A4_Calibration_Sheet.png",
        mime="image/png"
    )

    with st.form("upload_form"):
        user_id = st.text_input("Όνομα ή Κωδικός Χρήστη *")
        known_height = st.number_input("Γνωστό Ύψος σε cm (Προαιρετικό - για 1η φορά)", min_value=0.0, max_value=250.0, step=0.5)
        front_img = st.file_uploader("1. Φωτογραφία Ανφάς (Μπροστά) *", type=("jpg", "jpeg", "png"))
        side_img = st.file_uploader("2. Φωτογραφία Προφίλ (Πλάγια) *", type=("jpg", "jpeg", "png"))
        submitted = st.form_submit_button("Αποστολή Φωτογραφιών")

        if submitted:
            if not user_id or not front_img or not side_img:
                st.error("⚠️ Παρακαλώ συμπληρώστε το όνομα/κωδικό και ανεβάστε και τις 2 φωτογραφίες.")
            else:
                try:
                    with st.spinner("Γίνεται ασφαλής αποστολή..."):
                        ts = int(time.time())
                        clean_id = "".join(c for c in user_id.strip().lower() if c.isalnum() or c in "_-") or "user"
                        front_path = f"{clean_id}/{ts}_front.jpg"
                        side_path = f"{clean_id}/{ts}_side.jpg"

                        upload_to_supabase("photos", front_path, front_img.getvalue(), front_img.type)
                        upload_to_supabase("photos", side_path, side_img.getvalue(), side_img.type)

                        supabase.table("submissions").insert({
                            "user_identifier": user_id.strip(),
                            "known_height_cm": known_height if known_height > 0 else None,
                            "front_image_path": front_path,
                            "side_image_path": side_path
                        }).execute()

                    st.success("✅ Επιτυχής αποστολή! Οι φωτογραφίες σας καταχωρήθηκαν.")
                except Exception as e:
                    st.error(f"Αποτυχία αποστολής: {e}")

# ==========================================
# 2. PRIVATE ADMIN DASHBOARD (AUTO MARKER)
# ==========================================
else:
    st.title("🔒 Private Admin Μέτρηση")
    pwd = st.text_input("Κωδικός Πρόσβασης Admin", type="password")
    
    if pwd != st.secrets["ADMIN_PASSWORD"]:
        st.warning("Εισάγετε τον μυστικό κωδικό Admin για να δείτε τις υποβολές.")
        st.stop()

    res = supabase.table("submissions").select("*").order("created_at", desc=True).execute()
    subs = res.data

    if not subs:
        st.info("Δεν υπάρχουν ακόμα υποβολές χρηστών.")
        st.stop()

    options = {f"{s['user_identifier']} | {s['created_at'][:10]} (ID: {s['id'][:4]})": s for s in subs}
    selected_label = st.selectbox("Επιλέξτε Υποβολή Χρήστη:", list(options.keys()))
    sub = options[selected_label]

    user_history = [s for s in subs if s["user_identifier"] == sub["user_identifier"]]
    user_history.sort(key=lambda x: x["created_at"])
    first_sub = user_history[0]
    base_height = first_sub.get("measured_height_cm") or first_sub.get("known_height_cm")

    col_info1, col_info2, col_info3 = st.columns(3)
    col_info1.metric("Αρχικό Ύψος", f"{base_height} cm" if base_height else "-")
    col_info2.metric("Μετρηθέν Ύψος", f"{sub['measured_height_cm']} cm" if sub['measured_height_cm'] else "-")
    
    if base_height and sub["measured_height_cm"]:
        diff = round(float(sub["measured_height_cm"]) - float(base_height), 1)
        col_info3.metric("Διαφορά Ύψους", f"{diff:+} cm")
    else:
        col_info3.metric("Διαφορά Ύψους", "-")

    st.write(f"**Ώμοι:** {sub['measured_shoulders_cm'] or '-'} cm | **Βάθος (Προφίλ):** {sub['measured_depth_cm'] or '-'} cm")
    st.divider()

    view = st.radio("Επιλογή Φωτογραφίας:", ("Ανφάς (Front)", "Προφίλ (Side)"), horizontal=True)
    img_path = sub["front_image_path"] if "Ανφάς" in view else sub["side_image_path"]

    if st.session_state.get("current_img") != img_path:
        st.session_state.current_img = img_path
        st.session_state.clicks = []
        st.session_state.last_raw_click = None

    with st.expander("⚙️ Διόρθωση Απόστασης (Προοπτικής)", expanded=False):
        c1, c2 = st.columns(2)
        cam_dist = c1.number_input("Απόσταση Κάμερας (cm)", min_value=50.0, max_value=1000.0, value=250.0, step=10.0)
        offset_cm = c2.number_input("Θέση Ατόμου vs Σελίδα (cm)", min_value=-150.0, max_value=150.0, value=0.0, step=5.0)

    img_bytes = download_from_supabase("photos", img_path)
    raw_image = Image.open(io.BytesIO(img_bytes))
    image = ImageOps.exif_transpose(raw_image).convert("RGB")
    
    max_w = 700
    ratio = max_w / float(image.size[0])
    new_h = int(float(image.size[1]) * ratio)
    image = image.resize((max_w, new_h))

    # Αυτόματος εντοπισμός του ArUco Marker (15.0 cm)
    marker_px, marker_box = detect_aruco_marker(image)

    if marker_px is not None:
        st.success("✅ **Η σελίδα αναφοράς εντοπίστηκε αυτόματα!** (Πράσινο πλαίσιο)")
        required_clicks = 2
        steps_guide = [
            "🔴 **1ο Άγγιγμα:** Πατήστε στην **ΑΡΧΗ** της μέτρησης (π.χ. Κορυφή Κεφαλιού)",
            "🔴 **2ο Άγγιγμα:** Πατήστε στο **ΤΕΛΟΣ** της μέτρησης (π.χ. Πατούσες)",
            "✅ **Ολοκληρώθηκε!** Δείτε το αποτέλεσμα κάτω."
        ]
    else:
        st.warning("⚠️ Δεν βρέθηκε ο κωδικός εκτύπωσης (παλιά φωτό). Ενεργοποιήθηκε εφεδρική μέτρηση 4 σημείων:")
        required_clicks = 4
        steps_guide = [
            "🔵 **1ο Άγγιγμα:** Πάνω άκρη χαρτιού Α4 (29,7 cm)",
            "🔵 **2ο Άγγιγμα:** Κάτω άκρη χαρτιού Α4",
            "🔴 **3ο Άγγιγμα:** Κορυφή Κεφαλιού / Αρχή μέτρησης",
            "🔴 **4ο Άγγιγμα:** Πατούσες / Τέλος μέτρησης",
            "✅ **Ολοκληρώθηκε!**"
        ]

    clicks = st.session_state.clicks
    st.info(steps_guide[min(len(clicks), len(steps_guide) - 1)])

        b_undo, b_clear = st.columns(2)
    if b_undo.button("↩️ Αναίρεση") and clicks:
        st.session_state.clicks.pop()
        st.rerun()
    if b_clear.button("🗑️ Καθαρισμός"):
        st.session_state.clicks = list()
        st.rerun()

    draw = ImageDraw.Draw(image)

    if marker_box is not None:
        pts = tuple(tuple(p) for p in marker_box)
        draw.polygon(pts, outline=(0, 230, 80), width=4)

    for i, pt in enumerate(clicks):
        color = (255, 40, 40) if (marker_px is not None or i >= 2) else (0, 120, 255)
        draw.ellipse((pt[0]-7, pt[1]-7, pt[0]+7, pt[1]+7), fill=color, outline=(255, 255, 255), width=2)

    if marker_px is not None and len(clicks) == 2:
        draw.line((clicks[0], clicks[1]), fill=(255, 40, 40), width=4)
    elif marker_px is None:
        if len(clicks) >= 2:
            draw.line((clicks[0], clicks[1]), fill=(0, 120, 255), width=4)
        if len(clicks) >= 4:
            draw.line((clicks[2], clicks[3]), fill=(255, 40, 40), width=4)

    coords = streamlit_image_coordinates(image, key=f"coord_{img_path}")

    if coords is not None:
        pt = (coords["x"], coords["y"])
        if pt != st.session_state.get("last_raw_click") and len(st.session_state.clicks) < required_clicks:
            st.session_state.last_raw_click = pt
            st.session_state.clicks.append(pt)
            st.rerun()

    if len(clicks) == required_clicks:
        if marker_px is not None:
            ref_px = marker_px
            ref_cm = 15.0
            body_px = math.hypot(clicks[1][0] - clicks[0][0], clicks[1][1] - clicks[0][1])
        else:
            ref_px = math.hypot(clicks[1][0] - clicks[0][0], clicks[1][1] - clicks[0][1])
            ref_cm = 29.7
            body_px = math.hypot(clicks[3][0] - clicks[2][0], clicks[3][1] - clicks[2][1])

        if ref_px > 0:
            raw_cm = (body_px / ref_px) * ref_cm
            perspective_factor = max(0.1, (cam_dist - offset_cm) / cam_dist)
            cm_val = round(raw_cm * perspective_factor, 1)

            st.success(f"📏 Υπολογισμένη Διάσταση: **{cm_val} cm**")

            s1, s2, s3 = st.columns(3)
            if s1.button("💾 Αποθήκευση Ύψους"):
                supabase.table("submissions").update({"measured_height_cm": cm_val}).eq("id", sub["id"]).execute()
                st.rerun()
            if s2.button("💾 Αποθήκευση Ώμων"):
                supabase.table("submissions").update({"measured_shoulders_cm": cm_val}).eq("id", sub["id"]).execute()
                st.rerun()
            if s3.button("💾 Αποθήκευση Βάθους"):
                supabase.table("submissions").update({"measured_depth_cm": cm_val}).eq("id", sub["id"]).execute()
                st.rerun()
