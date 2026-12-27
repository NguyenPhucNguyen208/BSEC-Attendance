from config import ESSAY_COUNT_SUFFIX, FREE_TEXT_COLUMNS
from sheets_service import canonicalize_column_name, normalize_text, read_records_safe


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