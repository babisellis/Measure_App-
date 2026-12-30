import streamlit as st
from supabase import create_client
from PIL import Image, ImageDraw
import io, time, requests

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
        "1. Κολλήστε ένα λευκό χαρτί **Α4 κάθετα** στον τοίχο δίπλα σας.\n"
        "2. Σταθείτε ίσια δίπλα στο χαρτί (κατά προτίμηση με την πλάτη στον ίδιο τοίχο) και βγάλτε **2 ολόσωμες φωτογραφίες** (ανφάς & προφίλ)."
    )

    with st.form("upload_form"):
        user_id = st.text_input("Όνομα ή Κωδικός Χρήστη *")
        known_height = st.number_input("Γνωστό Ύψος σε cm (Προαιρετικό - για 1η φορά)", min_value=0.0, max_value=250.0, step=0.5)
        front_img = st.file_uploader("1. Φωτογραφία Ανφάς (Μπροστά) *", type=["jpg", "jpeg", "png"])
        side_img = st.file_uploader("2. Φωτογραφία Προφίλ (Πλάγια) *", type=["jpg", "jpeg", "png"])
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
# 2. PRIVATE ADMIN DASHBOARD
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

    view = st.radio("Επιλογή Φωτογραφίας:", ["Ανφάς (Front)", "Προφίλ (Side)"], horizontal=True)
    axis = st.radio("Τι μετράτε;", ["Κάθετα (Ύψος)", "Οριζόντια (Ώμοι / Βάθος)"], horizontal=True)
    img_path = sub["front_image_path"] if "Ανφάς" in view else sub["side_image_path"]

    img_bytes = download_from_supabase("photos", img_path)
    image = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    
    # Υψηλότερη ανάλυση καμβά (800px) για μεγαλύτερη ακρίβεια ανά pixel
    max_w = 800
    ratio = max_w / float(image.size[0])
    new_h = int(float(image.size[1]) * ratio)
    image = image.resize((max_w, new_h))

    # Ρυθμίσεις Αναφοράς & Διόρθωσης Βάθους (Προοπτικής)
    with st.expander("⚙️ Ρυθμίσεις Κλίμακας & Απόστασης (Διόρθωση Προοπτικής)", expanded=True):
        c_ref1, c_ref2, c_ref3 = st.columns(3)
        ref_cm = c_ref1.number_input("Ύψος Αναφοράς (cm)", value=29.7, step=0.1, help="29.7 cm για κάθετο Α4, 21.0 cm για οριζόντιο Α4")
        cam_dist = c_ref2.number_input("Απόσταση Κάμερας (cm)", min_value=50.0, max_value=1000.0, value=250.0, step=10.0, help="Πόσο μακριά ήταν το κινητό από το χαρτί Α4")
        offset_cm = c_ref3.number_input(
            "Θέση Ατόμου vs Α4 (cm)",
            min_value=-150.0,
            max_value=150.0,
            value=0.0,
            step=5.0,
            help="Θετικό (+) αν το άτομο είναι ΠΙΟ ΜΠΡΟΣΤΑ από το Α4 (προς την κάμερα). Αρνητικό (-) αν είναι ΠΙΟ ΠΙΣΩ."
        )

    st.markdown("🔵 **Μπλε γραμμές:** Πάνω & Κάτω άκρο Α4 | 🔴 **Κόκκινες γραμμές:** Όρια Σώματος")

    col_s1, col_s2 = st.columns(2)
    with col_s1:
        a4_start = st.number_input("🔵 Α4 Πάνω (px)", 0, new_h, int(new_h * 0.30), step=1)
        a4_end = st.number_input("🔵 Α4 Κάτω (px)", 0, new_h, int(new_h * 0.45), step=1)
    with col_s2:
        if "Κάθετα" in axis:
            body_start = st.number_input("🔴 Σώμα Πάνω / Κεφάλι (px)", 0, new_h, int(new_h * 0.10), step=1)
            body_end = st.number_input("🔴 Σώμα Κάτω / Πατούσες (px)", 0, new_h, int(new_h * 0.90), step=1)
        else:
            body_start = st.number_input("🔴 Σώμα Αριστερά (px)", 0, max_w, int(max_w * 0.30), step=1)
            body_end = st.number_input("🔴 Σώμα Δεξιά (px)", 0, max_w, int(max_w * 0.70), step=1)

    # Σχεδίαση γραμμών-οδηγών πάνω στην εικόνα
    draw = ImageDraw.Draw(image)
    draw.line([(0, a4_start), (max_w, a4_start)], fill=(0, 120, 255), width=3)
    draw.line([(0, a4_end), (max_w, a4_end)], fill=(0, 120, 255), width=3)

    if "Κάθετα" in axis:
        draw.line([(0, body_start), (max_w, body_start)], fill=(255, 40, 40), width=3)
        draw.line([(0, body_end), (max_w, body_end)], fill=(255, 40, 40), width=3)
    else:
        draw.line([(body_start, 0), (body_start, new_h)], fill=(255, 40, 40), width=3)
        draw.line([(body_end, 0), (body_end, new_h)], fill=(255, 40, 40), width=3)

    st.image(image, use_container_width=True)

    a4_px = abs(a4_end - a4_start)
    body_px = abs(body_end - body_start)

    if a4_px > 0 and body_px > 0:
        raw_cm = (body_px / a4_px) * ref_cm
        # Εφαρμογή διόρθωσης βάθους (προοπτικής)
        perspective_factor = max(0.1, (cam_dist - offset_cm) / cam_dist)
        cm_val = round(raw_cm * perspective_factor, 1)

        st.success(f"📏 Υπολογισμένη Διάσταση: **{cm_val} cm** *(χωρίς διόρθωση βάθους: {round(raw_cm, 1)} cm)*")

        c1, c2, c3 = st.columns(3)
        if c1.button("💾 Αποθήκευση Ύψους"):
            supabase.table("submissions").update({"measured_height_cm": cm_val}).eq("id", sub["id"]).execute()
            st.rerun()
        if c2.button("💾 Αποθήκευση Ώμων"):
            supabase.table("submissions").update({"measured_shoulders_cm": cm_val}).eq("id", sub["id"]).execute()
            st.rerun()
        if c3.button("💾 Αποθήκευση Βάθους"):
            supabase.table("submissions").update({"measured_depth_cm": cm_val}).eq("id", sub["id"]).execute()
            st.rerun()
