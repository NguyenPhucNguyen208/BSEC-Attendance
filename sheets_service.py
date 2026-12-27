from datetime import datetime
import re
import gspread
from google.oauth2.service_account import Credentials
import streamlit as st

from config import (
    CANONICAL_COLUMNS,
    COLUMN_ALIASES,
    COOLDOWN_SECONDS,
    CREDENTIALS_FILE,
    HEADER_ROW_INDEX,
    SCOPES,
    SPREADSHEET_ID,
)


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


def append_attendance_and_update_homework(
    attendance_ws,
    hw_ws,
    row_to_append,
    prepared_items,
):
    """Ghi 1 dòng điểm danh mới và cập nhật trạng thái các mục có lộ trình trên Homework_State."""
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
    