
SPREADSHEET_ID = "1D-TkL4sFY6Rn9zSoJiE3vZdG6w_EQP2pkjBxEAtsUMs"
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
