from datetime import datetime, timedelta
import re
import gspread
from google.oauth2.service_account import Credentials
import streamlit as st

# --- Cấu hình ---
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]
SPREADSHEET_ID = "1D-TkL4sFY6Rn9zSoJiE3vZdG6w_EQP2pkjBxEAtsUMs"
CREDENTIALS_FILE = "credentials.json"

HEADER_ROW_INDEX = 3  # Tên các cột của Daily_Attendance nằm ở hàng 3
COOLDOWN_SECONDS = 180  # Chống học viên bấm trùng trong 3 phút

# Danh sách tên cột chuẩn theo bảng 29 cột (A -> AC)
CANONICAL_COLUMNS = [
    "Dấu thời gian",
    "Vui lòng ghi rõ giờ về/kết thúc ca học của bạn là khi nào ?(Một buổi ...",
    "Bạn có phụ huynh đến đón sau buổi ...",
    "Full Name",
    "Bạn có lưu ý / nhu cầu gì trong ca học của mình ?",
    "Vocab OWS",
    "E4B",
    "Speaking",
    "Gram Basic/ Upper Inter",
    "Gram Advanced",
    "3-Step",
    "Mov - Sta (Foundation)",
    "Mov - Sta (Revision)",
    "IP (Sentence building)",
    "Task 1",
    "Task 2",
    "Reading Basic",
    "Vocab Key",
    "(STRA) Speaking Training",
    "(W1TRA) Writing Training Task 1",
    "(W2TRA) Writing Training Task 2",
    "(RTRA) Reading Training",
    "(LTRA) Listening Training",
    "Revision",
    "Practical skills",
    "Test READING",
    "Listening",
    "Test LISTENING",
    "NOTE",
]

NON_HW_COLUMNS = {
    "Dấu thời gian",
    "Vui lòng ghi rõ giờ về/kết thúc ca học của bạn là khi nào ?(Một buổi ...",
    "Bạn có phụ huynh đến đón sau buổi ...",
    "Full Name",
    "Bạn có lưu ý / nhu cầu gì trong ca học của mình ?",
    "NOTE",
}

# Các cột không chạy chuỗi định mức mà cho học viên tự nhập tự do
FREE_TEXT_COLUMNS = {
    "Speaking",
}

# Các cột nhập số lượng essay n để sinh chuỗi "nes1" hoặc "nes2"
ESSAY_COUNT_SUFFIX = {
    "Task 1": "es1",
    "Task 2": "es2",
}

# Ánh xạ các cách viết biến thể/viết tắt phổ biến về tên cột chuẩn
COLUMN_ALIASES = {
    "gram basic/upper inter": "Gram Basic/ Upper Inter",
    "gram basic / upper inter": "Gram Basic/ Upper Inter",
    "gram advanced": "Gram Advanced",
    "gram adv": "Gram Advanced",
    "3 - step": "3-Step",
    "3 step": "3-Step",
    "3-step": "3-Step",
    "mvo - sta (foudation)": "Mov - Sta (Foundation)",
    "mov - sta (foudation)": "Mov - Sta (Foundation)",
    "mov - sta (foundation)": "Mov - Sta (Foundation)",
    "mov-sta (foundation)": "Mov - Sta (Foundation)",
    "mov - sta (revision)": "Mov - Sta (Revision)",
    "mov-sta (revision)": "Mov - Sta (Revision)",
    "ip": "IP (Sentence building)",
    "ip (sentence building)": "IP (Sentence building)",
    "task 1": "Task 1",
    "task 2": "Task 2",
    "rtra": "(RTRA) Reading Training",
    "ltra": "(LTRA) Listening Training",
    "stra": "(STRA) Speaking Training",
    "w1tra": "(W1TRA) Writing Training Task 1",
    "w2tra": "(W2TRA) Writing Training Task 2",
    "note": "NOTE",
}


def normalize_text(val):
    return " ".join(str(val or "").strip().split())


def canonicalize_column_name(raw_name):
    """Chuẩn hóa tên cột để khớp với Hàng 3 của Daily_Attendance dù có viết lệch nhẹ."""
    cleaned = normalize_text(raw_name)
    if not cleaned:
        return ""

    key = re.sub(r"\s+", " ", cleaned.lower())
    if key in COLUMN_ALIASES:
        return COLUMN_ALIASES[key]

    for col in CANONICAL_COLUMNS:
        if re.sub(r"\s+", " ", col.lower()) == key:
            return col

    return cleaned


def parse_bool(val):
    return normalize_text(val).upper() in {"TRUE", "1", "YES", "CÓ", "CO"}


def parse_int(val, default=0):
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def format_essay_count_label(column_name, count_val):
    """Chuyển số lượng essay n thành chuỗi 'nes1' hoặc 'nes2'."""
    suffix = ESSAY_COUNT_SUFFIX.get(column_name)
    if not suffix or not count_val or count_val <= 0:
        return ""
    return f"{int(count_val)}{suffix}"


def read_records_safe(ws):
    """Đọc dữ liệu từ hàng 1 làm tiêu đề, bỏ qua các cột trống thừa bên phải."""
    all_rows = ws.get_all_values()
    if len(all_rows) < 2:
        return []

    raw_headers = all_rows[0]
    valid_cols = [
        (i, normalize_text(h))
        for i, h in enumerate(raw_headers)
        if normalize_text(h)
    ]

    records = []
    for row in all_rows[1:]:
        if not any(normalize_text(cell) for cell in row):
            continue
        item = {}
        for col_idx, col_name in valid_cols:
            item[col_name] = row[col_idx] if col_idx < len(row) else ""
        records.append(item)

    return records


@st.cache_resource
def get_gspread_client():
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=SCOPES)
    return gspread.authorize(creds)


def open_worksheets():
    client = get_gspread_client()
    spreadsheet = client.open_by_key(SPREADSHEET_ID)
    return (
        spreadsheet.worksheet("Daily_Attendance"),
        spreadsheet.worksheet("Students_Master"),
        spreadsheet.worksheet("Homework_State"),
        spreadsheet.worksheet("Material_Sequences"),
    )


def load_sequences(seq_ws):
    """Đọc toàn bộ chuỗi tài liệu theo Column_Name chuẩn, sắp xếp theo Sequence_Order."""
    rows = read_records_safe(seq_ws)
    sequences = {}
    for r in rows:
        col_name = canonicalize_column_name(r.get("Column_Name"))
        if col_name in FREE_TEXT_COLUMNS or col_name in ESSAY_COUNT_SUFFIX:
            continue
        order = parse_int(r.get("Sequence_Order"), default=-1)
        title = normalize_text(r.get("Item_Title"))
        if not col_name or order <= 0 or not title:
            continue
        sequences.setdefault(col_name, []).append({"order": order, "title": title})

    for col_name in sequences:
        sequences[col_name].sort(key=lambda x: x["order"])

    return sequences


def resolve_today_assignment(
    seq_items, current_idx, last_outcome, needs_rev, rev_item, max_order
):
    if not seq_items:
        return "", current_idx, rev_item, needs_rev, "Không dùng chuỗi cố định"

    valid_items = (
        [x for x in seq_items if x["order"] <= max_order]
        if max_order and max_order > 0
        else seq_items
    )
    if not valid_items:
        valid_items = seq_items

    outcome = normalize_text(last_outcome).upper()
    idx = current_idx if current_idx > 0 else valid_items[0]["order"]

    pos_map = {x["order"]: i for i, x in enumerate(valid_items)}
    cur_pos = pos_map.get(idx, 0)

    effective_needs_rev = needs_rev
    effective_rev_item = rev_item

    if outcome == "DONE":
        if cur_pos + 1 < len(valid_items):
            next_entry = valid_items[cur_pos + 1]
            return (
                next_entry["title"],
                next_entry["order"],
                effective_rev_item,
                effective_needs_rev,
                f"Buổi trước DONE → Tự chuyển sang bài #{next_entry['order']}",
            )
        last_entry = valid_items[-1]
        return (
            last_entry["title"],
            last_entry["order"],
            effective_rev_item,
            effective_needs_rev,
            "Đã chạm cuối chuỗi lộ trình của học viên",
        )

    if outcome == "NEEDS_REVISION":
        cur_entry = valid_items[cur_pos]
        if not effective_rev_item:
            effective_rev_item = cur_entry["title"]
        effective_needs_rev = True

        if cur_pos + 1 < len(valid_items):
            next_entry = valid_items[cur_pos + 1]
            return (
                next_entry["title"],
                next_entry["order"],
                effective_rev_item,
                effective_needs_rev,
                f"Buổi trước cần sửa '{effective_rev_item}' → Gợi ý bài mới #{next_entry['order']}",
            )
        return (
            cur_entry["title"],
            cur_entry["order"],
            effective_rev_item,
            effective_needs_rev,
            f"Buổi trước cần sửa '{effective_rev_item}' → Giữ bài #{cur_entry['order']}",
        )

    cur_entry = valid_items[cur_pos]
    return (
        cur_entry["title"],
        cur_entry["order"],
        effective_rev_item,
        effective_needs_rev,
        f"Giữ nguyên bài #{cur_entry['order']} theo trạng thái hiện tại",
    )


def load_system_data(students_ws, hw_ws, seq_ws, attendance_ws):
    students_raw = read_records_safe(students_ws)
    students = {}
    for row in students_raw:
        code = normalize_text(row.get("Student_Code")).upper()
        name = normalize_text(row.get("Full_Name"))
        active_raw = normalize_text(row.get("Active"))
        active = True if active_raw == "" else parse_bool(active_raw)
        if not code or not name or not active:
            continue

        try:
            end_hours = float(row.get("Default_End_Hours") or 2.0)
        except ValueError:
            end_hours = 2.0

        pickup_raw = normalize_text(row.get("Parent_Pickup") or "Không")
        pickup = (
            "Có"
            if parse_bool(pickup_raw)
            else ("Không" if not pickup_raw else pickup_raw)
        )

        students[code] = {
            "student_code": code,
            "full_name": name,
            "default_end_hours": end_hours,
            "parent_pickup": pickup,
        }

    sequences = load_sequences(seq_ws)

    hw_raw = read_records_safe(hw_ws)
    hw_by_student = {}
    for idx, row in enumerate(hw_raw, start=2):
        code = normalize_text(row.get("Student_Code")).upper()
        col_name = canonicalize_column_name(row.get("Column_Name"))
        if not code or not col_name:
            continue

        cur_idx = parse_int(row.get("Current_Index"), default=1)
        last_outcome = normalize_text(row.get("Last_Outcome") or "PARTIAL").upper()
        needs_rev = parse_bool(row.get("Needs_Revision"))
        rev_item = normalize_text(row.get("Revision_Item"))
        max_order = parse_int(row.get("Custom_Max_Order"), default=0)

        is_special_mode = (col_name in FREE_TEXT_COLUMNS) or (
            col_name in ESSAY_COUNT_SUFFIX
        )
        seq_items = [] if is_special_mode else sequences.get(col_name, [])

        if is_special_mode:
            assigned_title = ""
            active_idx = cur_idx
            eff_rev_item = rev_item
            eff_needs_rev = needs_rev
            hint = (
                "Học viên tự nhập số lượng essay (sinh dạng nes1 / nes2)"
                if col_name in ESSAY_COUNT_SUFFIX
                else "Học viên tự nhập nội dung Speaking buổi hôm nay"
            )
        else:
            assigned_title, active_idx, eff_rev_item, eff_needs_rev, hint = (
                resolve_today_assignment(
                    seq_items=seq_items,
                    current_idx=cur_idx,
                    last_outcome=last_outcome,
                    needs_rev=needs_rev,
                    rev_item=rev_item,
                    max_order=max_order,
                )
            )

        hw_by_student.setdefault(code, []).append(
            {
                "sheet_row": idx,
                "column_name": col_name,
                "seq_items": seq_items,
                "current_idx": cur_idx,
                "active_idx": active_idx,
                "last_outcome": last_outcome,
                "assigned_title": assigned_title,
                "needs_revision": eff_needs_rev,
                "revision_item": eff_rev_item,
                "hint": hint,
            }
        )

    all_values = attendance_ws.get_all_values()
    headers = (
        all_values[HEADER_ROW_INDEX - 1]
        if len(all_values) >= HEADER_ROW_INDEX
        else []
    )
    col_index_map = {}
    for i, h in enumerate(headers):
        canon = canonicalize_column_name(h)
        if canon:
            col_index_map[canon] = i

    return students, hw_by_student, col_index_map, headers, sequences


def has_recent_checkin(attendance_ws, student_name, now_dt):
    rows = attendance_ws.get_all_values()
    if len(rows) <= HEADER_ROW_INDEX:
        return False, 0

    target_name_lower = normalize_text(student_name).lower()
    for row in reversed(rows[HEADER_ROW_INDEX:]):
        ts_str = normalize_text(row[0]) if len(row) > 0 else ""
        name_val = normalize_text(row[3]).lower() if len(row) > 3 else ""
        if name_val != target_name_lower or not ts_str:
            continue

        for fmt in ("%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"):
            try:
                prev_dt = datetime.strptime(ts_str, fmt)
                diff = (now_dt - prev_dt).total_seconds()
                if 0 <= diff < COOLDOWN_SECONDS:
                    return True, int(COOLDOWN_SECONDS - diff)
                break
            except ValueError:
                continue
        break

    return False, 0


def format_cell_content(assigned_item, needs_rev, rev_item, rev_done):
    parts = []
    if assigned_item:
        parts.append(assigned_item)

    if needs_rev and rev_item:
        if rev_done:
            parts.append(f"[Đã sửa: {rev_item}]")
        else:
            parts.append(f"Sửa: {rev_item}")
    elif needs_rev and not rev_done:
        parts.append("Sửa bài cũ")

    return " | ".join(parts)


def build_attendance_row(
    headers,
    col_index_map,
    now_dt,
    end_dt,
    pickup,
    full_name,
    student_note,
    selected_items,
):
    total_cols = max(len(headers), 29)
    row = [""] * total_cols

    row[0] = now_dt.strftime("%d/%m/%Y %H:%M:%S")
    row[1] = f"{end_dt.hour}h{end_dt.strftime('%M')}"
    row[2] = pickup
    row[3] = full_name
    row[4] = student_note

    for item in selected_items:
        cell_text = item["final_cell_text"]
        if not cell_text:
            continue
        col_idx = col_index_map.get(item["column_name"])
        if col_idx is not None and col_idx < len(row):
            existing = row[col_idx]
            row[col_idx] = f"{existing} ; {cell_text}" if existing else cell_text

    return row


def main():
    st.set_page_config(page_title="Điểm Danh Theo Chuỗi Bài Tập", layout="centered")
    st.title("Điểm Danh & Tự Động Chỉ Định Bài Theo Chuỗi")
    st.caption(
        "Tự tính giờ về (+2h), chọn phụ huynh đón hôm nay, tự nhập Speaking và nhập số lượng essay cho Task 1/Task 2."
    )

    try:
        attendance_ws, students_ws, hw_ws, seq_ws = open_worksheets()
        students, hw_by_student, col_index_map, headers, sequences = load_system_data(
            students_ws, hw_ws, seq_ws, attendance_ws
        )
    except Exception as err:
        st.error(f"Không thể kết nối Google Sheets: {err}")
        st.stop()

    if st.button("Làm mới dữ liệu từ Sheet"):
        st.cache_resource.clear()
        st.rerun()

    code_input = (
        st.text_input(
            "Nhập Mã học viên (VD: HV001):", placeholder="Gõ mã và nhấn Enter..."
        )
        .strip()
        .upper()
    )

    if not code_input:
        st.info("Vui lòng nhập Mã học viên để tải thông tin buổi học.")
        return

    student = students.get(code_input)
    if not student:
        st.error(f"Không tìm thấy học viên '{code_input}' hoặc tài khoản đang tắt.")
        return

    now_dt = datetime.now()
    default_end_dt = now_dt + timedelta(hours=student["default_end_hours"])
    pickup_options = ["Không", "Có"]
    default_pickup = (
        student["parent_pickup"]
        if student["parent_pickup"] in pickup_options
        else "Không"
    )

    st.success(f"**Học viên:** {student['full_name']} (`{student['student_code']}`)")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("Giờ vào lớp", now_dt.strftime("%H:%M:%S"))
    with c2:
        st.metric(
            "Giờ về dự kiến",
            f"{default_end_dt.hour}h{default_end_dt.strftime('%M')}",
            delta=f"+{student['default_end_hours']:.0f}h",
        )
    with c3:
        pickup_today = st.selectbox(
            "Phụ huynh đón hôm nay?",
            options=pickup_options,
            index=pickup_options.index(default_pickup),
            key=f"pickup_{code_input}",
        )

    study_hours = st.number_input(
        "Số giờ học buổi này:",
        min_value=0.5,
        max_value=8.0,
        value=float(student["default_end_hours"]),
        step=0.5,
    )
    final_end_dt = now_dt + timedelta(hours=study_hours)

    student_note = st.text_input(
        "Lưu ý / nhu cầu trong ca học (tùy chọn):",
        placeholder="VD: Xin giảng Writing, xin nợ câu 4...",
    ).strip()

    st.subheader("Bài tập hôm nay")
    student_hw_list = hw_by_student.get(code_input, [])

    if not student_hw_list:
        st.warning(
            "Chưa có lộ trình cố định trên `Homework_State` cho học viên này. Bạn có thể chọn thêm mục bài tập bên dưới."
        )

    prepared_items = []
    outcome_options = ["DONE", "PARTIAL", "NEEDS_REVISION"]

    for i, item in enumerate(student_hw_list):
        col_name = item["column_name"]
        is_free_text = col_name in FREE_TEXT_COLUMNS
        essay_suffix = ESSAY_COUNT_SUFFIX.get(col_name)

        with st.container(border=True):
            st.markdown(f"**Mục / Cột:** `{col_name}`")
            st.caption(item["hint"])

            seq_titles = [x["title"] for x in item["seq_items"]]
            default_item = item["assigned_title"]

            left_col, right_col = st.columns([2, 2])

            with left_col:
                essay_qty = 0
                if essay_suffix:
                    essay_qty = st.number_input(
                        f"Số lượng essay muốn chấm ({col_name})",
                        min_value=0,
                        max_value=20,
                        value=0,
                        step=1,
                        key=f"essay_{code_input}_{i}",
                    )
                    selected_item_title = format_essay_count_label(col_name, essay_qty)
                    default_include = (essay_qty > 0) or bool(item["needs_revision"])
                elif is_free_text:
                    selected_item_title = st.text_input(
                        f"Nội dung {col_name} hôm nay (tự nhập)",
                        value="",
                        placeholder="VD: Sp2 topic 3, Part 1 & 2...",
                        key=f"free_txt_{code_input}_{i}",
                    ).strip()
                    default_include = bool(selected_item_title) or bool(
                        item["needs_revision"]
                    )
                elif seq_titles:
                    chosen_idx = (
                        seq_titles.index(default_item)
                        if default_item in seq_titles
                        else 0
                    )
                    selected_item_title = st.selectbox(
                        "Bài được chỉ định hôm nay (từ chuỗi)",
                        options=seq_titles,
                        index=chosen_idx,
                        key=f"sel_{code_input}_{i}",
                    )
                    default_include = bool(default_item or item["needs_revision"])
                else:
                    selected_item_title = st.text_input(
                        "Bài được chỉ định hôm nay",
                        value=default_item,
                        key=f"txt_{code_input}_{i}",
                    ).strip()
                    default_include = bool(default_item or item["needs_revision"])

                include_today = st.checkbox(
                    "Ghi mục này vào bảng điểm danh hôm nay",
                    value=default_include,
                    key=f"inc_{code_input}_{i}",
                )

                next_outcome = st.selectbox(
                    "Kết quả của mục này sau buổi hôm nay (cho lần sau)",
                    options=outcome_options,
                    index=outcome_options.index(item["last_outcome"])
                    if item["last_outcome"] in outcome_options
                    else 1,
                    key=f"out_{code_input}_{i}",
                )

            with right_col:
                rev_item_val = st.text_input(
                    "Bài cũ cần sửa lại",
                    value=item["revision_item"],
                    placeholder="VD: Sp2 topic 2 hoặc 1es1",
                    key=f"rev_txt_{code_input}_{i}",
                ).strip()

                needs_rev_now = st.checkbox(
                    "Đang có bài cũ cần sửa lại",
                    value=item["needs_revision"],
                    key=f"rev_chk_{code_input}_{i}",
                )

                rev_done = False
                if needs_rev_now or rev_item_val:
                    rev_done = st.checkbox(
                        "Đã sửa xong bài cũ này",
                        value=False,
                        key=f"rev_done_{code_input}_{i}",
                    )

            active_assigned = selected_item_title if include_today else ""
            active_rev_item = rev_item_val if (needs_rev_now or rev_done) else ""
            cell_text = format_cell_content(
                active_assigned, needs_rev_now, active_rev_item, rev_done
            )

            st.caption(f"→ Nội dung ô trên Sheet: **{cell_text or '(Trống)'}**")

            if is_free_text or essay_suffix:
                matched_order = item["current_idx"]
                final_next_outcome = item["last_outcome"]
            else:
                matched_order = next(
                    (
                        x["order"]
                        for x in item["seq_items"]
                        if x["title"] == selected_item_title
                    ),
                    item["active_idx"],
                )
                final_next_outcome = next_outcome

            final_needs_rev = False if rev_done else needs_rev_now
            final_rev_item = "" if rev_done else rev_item_val
            if (not is_free_text and not essay_suffix) and (
                final_next_outcome == "NEEDS_REVISION" and not rev_done
            ):
                final_needs_rev = True
                if not final_rev_item and selected_item_title:
                    final_rev_item = selected_item_title

            prepared_items.append(
                {
                    "sheet_row": item["sheet_row"],
                    "column_name": col_name,
                    "final_cell_text": cell_text,
                    "new_current_index": matched_order,
                    "new_last_outcome": final_next_outcome,
                    "new_needs_revision": final_needs_rev,
                    "new_revision_item": final_rev_item,
                }
            )

    # Thêm nhanh các mục bài tập khác cho buổi hôm nay
    existing_cols = {x["column_name"] for x in student_hw_list}
    extra_col_options = [
        c
        for c in CANONICAL_COLUMNS
        if c not in NON_HW_COLUMNS and c not in existing_cols
    ]

    selected_extra_cols = st.multiselect(
        "Thêm mục bài tập khác cho buổi hôm nay:",
        options=extra_col_options,
        key=f"extra_cols_{code_input}",
    )

    for idx_extra, extra_col in enumerate(selected_extra_cols):
        with st.container(border=True):
            st.markdown(f"**Mục bổ sung:** `{extra_col}`")
            extra_essay_suffix = ESSAY_COUNT_SUFFIX.get(extra_col)
            extra_seq = (
                []
                if (extra_col in FREE_TEXT_COLUMNS or extra_essay_suffix)
                else sequences.get(extra_col, [])
            )

            if extra_essay_suffix:
                extra_qty = st.number_input(
                    f"Số lượng essay muốn chấm ({extra_col})",
                    min_value=0,
                    max_value=20,
                    value=1,
                    step=1,
                    key=f"extra_essay_{code_input}_{idx_extra}",
                )
                extra_text = format_essay_count_label(extra_col, extra_qty)
            elif extra_seq:
                extra_titles = [x["title"] for x in extra_seq]
                extra_text = st.selectbox(
                    "Chọn bài từ chuỗi tài liệu",
                    options=extra_titles,
                    key=f"extra_sel_{code_input}_{idx_extra}",
                )
            else:
                extra_text = st.text_input(
                    "Nhập nội dung bài tập / kiểm tra",
                    placeholder="VD: Topic Speaking hoặc GA U1...",
                    key=f"extra_txt_{code_input}_{idx_extra}",
                ).strip()

            if extra_text:
                prepared_items.append(
                    {
                        "sheet_row": None,
                        "column_name": extra_col,
                        "final_cell_text": extra_text,
                        "new_current_index": None,
                        "new_last_outcome": None,
                        "new_needs_revision": None,
                        "new_revision_item": None,
                    }
                )

    if st.button("Xác nhận điểm danh", type="primary", use_container_width=True):
        is_dup, wait_sec = has_recent_checkin(
            attendance_ws, student["full_name"], now_dt
        )
        if is_dup:
            st.warning(
                f"{student['full_name']} vừa điểm danh gần đây. Vui lòng thử lại sau {wait_sec} giây."
            )
            return

        try:
            row_to_append = build_attendance_row(
                headers=headers,
                col_index_map=col_index_map,
                now_dt=now_dt,
                end_dt=final_end_dt,
                pickup=pickup_today,
                full_name=student["full_name"],
                student_note=student_note,
                selected_items=prepared_items,
            )
            attendance_ws.append_row(row_to_append, value_input_option="USER_ENTERED")

            for p in prepared_items:
                if not p.get("sheet_row"):
                    continue
                r_idx = p["sheet_row"]
                hw_ws.update_cell(r_idx, 3, p["new_current_index"])
                hw_ws.update_cell(r_idx, 4, p["new_last_outcome"])
                hw_ws.update_cell(
                    r_idx, 5, "TRUE" if p["new_needs_revision"] else "FALSE"
                )
                hw_ws.update_cell(r_idx, 6, p["new_revision_item"])

            st.balloons()
            st.success(
                f"Đã ghi nhận điểm danh cho **{student['full_name']}** lúc **{now_dt.strftime('%H:%M:%S')}** | Giờ về dự kiến: **{final_end_dt.hour}h{final_end_dt.strftime('%M')}** | Phụ huynh đón: **{pickup_today}**."
            )
        except Exception as err:
            st.error(f"Lỗi khi ghi Google Sheets: {err}")


if __name__ == "__main__":
    main()