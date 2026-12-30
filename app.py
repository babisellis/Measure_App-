import streamlit as st
from supabase import create_client
from streamlit_drawable_canvas import st_canvas
from PIL import Image
import io, time, math, requests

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
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key
    }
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
        "2. Σταθείτε ίσια δίπλα στο χαρτί και βγάλτε **2 ολόσωμες φωτογραφίες** (μία ανφάς και μία προφίλ)."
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
# 2. PRIVATE ADMIN DASHBOARD (/?admin=1)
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
    img_path = sub["front_image_path"] if "Ανφάς" in view else sub["side_image_path"]

    img_bytes = download_from_supabase("photos", img_path)
    image = Image.open(io.BytesIO(img_bytes))
    
    max_w = 500
    ratio = max_w / float(image.size[0])
    new_h = int(float(image.size[1]) * ratio)
    image = image.resize((max_w, new_h))

    st.markdown(
        "**Οδηγία Μέτρησης:**\n"
        "1. Τραβήξτε **1η γραμμή** πάνω στο ύψος του χαρτιού Α4 (`29,7 cm`).\n"
        "2. Τραβήξτε **2η γραμμή** πάνω στο σώμα (ύψος, ώμους ή βάθος)."
    )
    
    canvas_result = st_canvas(
        fill_color="rgba(255, 0, 0, 0.3)",
        stroke_width=3,
        stroke_color="#00FF00",
        background_image=image,
        update_streamlit=True,
        height=new_h,
        width=max_w,
        drawing_mode="line",
        key=f"canvas_{img_path}",
    )

    if canvas_result.json_data is not None:
        objects = canvas_result.json_data["objects"]
        if len(objects) >= 2:
            def line_len(obj):
                return math.hypot(obj["x2"] - obj["x1"], obj["y2"] - obj["y1"])
            
            a4_px = line_len(objects[0])
            body_px = line_len(objects[1])
            
            if a4_px > 0:
                cm_val = round((body_px / a4_px) * 29.7, 1)
                st.success(f"📏 Υπολογισμένη Διάσταση: **{cm_val} cm**")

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
