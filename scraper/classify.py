# -*- coding: utf-8 -*-
"""Deterministic province and group normalization + story inference rules."""
from __future__ import annotations

import re
import unicodedata

GROUPS: dict[str, str] = {
    "Mo coi": "Mồ côi",
    "Mồ côi": "Mồ côi",
    "Benh hiem ngheo": "Bệnh hiểm nghèo",
    "Bệnh hiểm nghèo": "Bệnh hiểm nghèo",
    "Khuyet tat": "Khuyết tật",
    "Khuyết tật": "Khuyết tật",
    "Ngheo kho": "Nghèo khó",
    "Nghèo khó": "Nghèo khó",
    "Tai nan": "Tai nạn",
    "Tai nạn": "Tai nạn",
    "Khac": "Khác",
    "Khác": "Khác",
}

PROVINCES: dict[str, str] = {
    "TP. Hồ Chí Minh": "Hồ Chí Minh",
    "Thành phố Hồ Chí Minh": "Hồ Chí Minh",
    "TP Hồ Chí Minh": "Hồ Chí Minh",
    "TPHCM": "Hồ Chí Minh",
    "TP.HCM": "Hồ Chí Minh",
    "TP. Hà Nội": "Hà Nội",
    "Thành phố Hà Nội": "Hà Nội",
    "TP. Đà Nẵng": "Đà Nẵng",
    "Thành phố Đà Nẵng": "Đà Nẵng",
    "TP. Cần Thơ": "Cần Thơ",
    "Thành phố Cần Thơ": "Cần Thơ",
    "TP. Hải Phòng": "Hải Phòng",
    "Thành phố Hải Phòng": "Hải Phòng",
    "TP. Huế": "Huế",
    "Thành phố Huế": "Huế",
    "Thừa Thiên Huế": "Huế",
    "Thừa Thiên - Huế": "Huế",
    "Đăk Nông": "Đắk Nông",
    "Đăk Lăk": "Đắk Lắk",
    "Bà Rịa – Vũng Tàu": "Bà Rịa - Vũng Tàu",
    "Bà Rịa — Vũng Tàu": "Bà Rịa - Vũng Tàu",
    "Hoà Bình": "Hòa Bình",
    "Khánh Hoà": "Khánh Hòa",
    "Thanh Hoá": "Thanh Hóa",
}

# Canonical province/city names (both pre- and post-July-2025 names preserved by article era).
_CANONICAL_PROVINCES: tuple[str, ...] = (
    "An Giang",
    "Bà Rịa - Vũng Tàu",
    "Bắc Giang",
    "Bắc Kạn",
    "Bạc Liêu",
    "Bắc Ninh",
    "Bến Tre",
    "Bình Định",
    "Bình Dương",
    "Bình Phước",
    "Bình Thuận",
    "Cà Mau",
    "Cần Thơ",
    "Cao Bằng",
    "Đà Nẵng",
    "Đắk Lắk",
    "Đắk Nông",
    "Điện Biên",
    "Đồng Nai",
    "Đồng Tháp",
    "Gia Lai",
    "Hà Giang",
    "Hà Nam",
    "Hà Nội",
    "Hà Tĩnh",
    "Hải Dương",
    "Hải Phòng",
    "Hậu Giang",
    "Hòa Bình",
    "Hồ Chí Minh",
    "Huế",
    "Hưng Yên",
    "Khánh Hòa",
    "Kiên Giang",
    "Kon Tum",
    "Lai Châu",
    "Lâm Đồng",
    "Lạng Sơn",
    "Lào Cai",
    "Long An",
    "Nam Định",
    "Nghệ An",
    "Ninh Bình",
    "Ninh Thuận",
    "Phú Thọ",
    "Phú Yên",
    "Quảng Bình",
    "Quảng Nam",
    "Quảng Ngãi",
    "Quảng Ninh",
    "Quảng Trị",
    "Sóc Trăng",
    "Sơn La",
    "Tây Ninh",
    "Thái Bình",
    "Thái Nguyên",
    "Thanh Hóa",
    "Tiền Giang",
    "Trà Vinh",
    "Tuyên Quang",
    "Vĩnh Long",
    "Vĩnh Phúc",
    "Yên Bái",
)

_PROVINCE_ALIASES: list[tuple[str, str]] = [
    ("tp. ho chi minh", "Hồ Chí Minh"),
    ("tp ho chi minh", "Hồ Chí Minh"),
    ("thanh pho ho chi minh", "Hồ Chí Minh"),
    ("tphcm", "Hồ Chí Minh"),
    ("tp.hcm", "Hồ Chí Minh"),
    ("sai gon", "Hồ Chí Minh"),
    ("thua thien hue", "Huế"),
    ("thua thien - hue", "Huế"),
    ("ba ria - vung tau", "Bà Rịa - Vũng Tàu"),
    ("ba ria vung tau", "Bà Rịa - Vũng Tàu"),
]


def strip_accents(value: str) -> str:
    text = (value or "").replace("Đ", "D").replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def normalize_province(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = re.sub(r"\s+", " ", raw).strip()
    if not cleaned:
        return None
    return PROVINCES.get(cleaned, cleaned)


def normalize_group(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = re.sub(r"\s+", " ", raw).strip()
    if not cleaned:
        return None
    return GROUPS.get(cleaned, cleaned)


_PROVINCE_MATCHERS: list[tuple[re.Pattern[str], str]] = []
for _alias, _canon in _PROVINCE_ALIASES:
    _PROVINCE_MATCHERS.append((
        re.compile(r"(?<!\w)" + re.escape(_alias) + r"(?!\w)"),
        _canon,
    ))
for _name in sorted(_CANONICAL_PROVINCES, key=len, reverse=True):
    _folded = strip_accents(_name).lower()
    _PROVINCE_MATCHERS.append((
        re.compile(r"(?:tinh|thanh pho|tp\.?|que o|ngu tai|song tai|hien o|o|tai)\s+" + re.escape(_folded) + r"(?!\w)"),
        _name,
    ))


def infer_province(story: str) -> str | None:
    """Conservatively infer province near explicit location phrases; return None when uncertain."""
    if not story or not story.strip():
        return None
    folded = re.sub(r"\s+", " ", strip_accents(story).lower())
    hits: list[tuple[int, str]] = []
    for pattern, canon in _PROVINCE_MATCHERS:
        m = pattern.search(folded)
        if m:
            hits.append((m.start(), canon))
    if not hits:
        return None
    hits.sort(key=lambda item: item[0])
    # Only emit when there is a single unambiguous canonical province or a clear first residence mention.
    unique = []
    for _, canon in hits:
        if canon not in unique:
            unique.append(canon)
    if len(unique) == 1:
        return unique[0]
    # Multiple different provinces mentioned (e.g., hospital vs hometown): stay conservative.
    return None


_GROUP_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Mồ côi", re.compile(r"\b(mo coi|cha mat|me mat|bo mat|ma mat|mat cha|mat me|mat ca cha lan me|cha qua doi|me qua doi|bo qua doi|cha bo di|me bo di)\b")),
    ("Bệnh hiểm nghèo", re.compile(r"\b(ung thu|chay than|suy than|suy tim|tim bam sinh|benh hiem ngheo|u nao|bach cau|tan mau bam sinh|xo gan|liet giuong|tai bien|dot quy)\b")),
    ("Khuyết tật", re.compile(r"\b(khuyet tat|bai nao|khiem thi|mu loa|cam diec|cut chan|cut tay|tam than|down|tu ky|khong the di lai)\b")),
    ("Tai nạn", re.compile(r"\b(tai nan giao thong|tai nan lao dong|dien giat|bong nang|hoa hoan|duoi nuoc)\b")),
    ("Nghèo khó", re.compile(r"\b(ho ngheo|can ngheo|ngheo kho|gia canh kho khan|nhat ve chai|ban ve so|o tro|lam thue|phu ho)\b")),
)


def infer_group(story: str) -> str | None:
    """Infer circumstance group from story keywords; returns None if ambiguous."""
    if not story or not story.strip():
        return None
    folded = re.sub(r"\s+", " ", strip_accents(story).lower())
    for label, pattern in _GROUP_RULES:
        if pattern.search(folded):
            return label
    return None


_LABELLED_ACCT_RE = re.compile(
    r"(?i)\b(?:chủ\s*(?:tài\s*khoản|tk)|số\s*tài\s*khoản|số\s*tk|tài\s*khoản|s\s*t\s*k|stk|tk)\b\s*[:\-–—]?\s*(?:\d[\s.\-]?){6,}"
)
_ACCT_LIKE_RE = re.compile(r"(?:\d[\s.\-]?){8,}")
_BANK_WORD_RE = re.compile(
    r"(?i)\b(?:stk|số\s*tài\s*khoản|số\s*tk|chủ\s*tài\s*khoản|chủ\s*tk|tài\s*khoản|chuyển\s*khoản|ngân\s*hàng|"
    r"vietcombank|vcb|agribank|agri\s*bank|vietinbank|viettinbank|vietin\s*bank|bidv|techcombank|sacombank|"
    r"mbbank|mb\s*bank|acb|vib|scb|ncb|bvbank|vietcapital|vpbank|tpbank|hdbank|shb|ocb|msb|seabank|abbank|"
    r"eximbank|lpbank|lienvietpostbank|pvcombank|pvcom|kienlongbank|vietabank|gpbank|pgbank|oceanbank|"
    r"baovietbank|namabank|nam\s*a|bacabank|saigonbank|vietbank|woori|shinhan|hsbc|dong\s*a|donga|vikki|"
    r"vbsp|vrb|coopbank|co.?op\s*bank|standard\s*chartered|public\s*bank|indovina|ivb|"
    r"momo|zalopay|viettel\s*money|viettelpay|vnpt\s*money|timo|cake|ubank)\b"
)


_PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:[\s.\-]?\d){8,10}(?!\d)")


def scrub_text(val: object, max_len: int = 260) -> str | None:
    """Normalize whitespace, strip any account-number, bank, or phone mentions, and cap length."""
    if not isinstance(val, str):
        return None
    cleaned = re.sub(r"\s+", " ", val).strip()
    if not cleaned:
        return None
    cleaned = _LABELLED_ACCT_RE.sub("[đã ẩn]", cleaned)
    cleaned = _ACCT_LIKE_RE.sub("[đã ẩn]", cleaned)
    cleaned = _BANK_WORD_RE.sub("[đã ẩn]", cleaned)
    cleaned = _PHONE_RE.sub("[đã ẩn]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;-–—")
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        cut = cleaned[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;.")
        cleaned = (cut or cleaned[: max_len - 1]) + "…"
    return cleaned


_STREET_HAMLET_PREFIX_RE = re.compile(
    r"(?i)^(?:số\s+nhà|số|tổ(?:\s+dân\s+phố)?|kp\.?|khu\s+phố|khu\s+vực|kv\.?|thôn|xóm|ấp|khóm|"
    r"làng|bản|buôn|bon|phum|sóc|đội|cụm|ngõ|ngách|hẻm|kiệt|đường|phố|kdc|khu\s+tái\s+định\s+cư)\b"
)
_ADMIN_KEEP_RE = re.compile(
    r"(?i)\b(?:xã|phường|thị\s*trấn|đặc\s*khu|huyện|quận|thị\s*xã|tp\.?|thành\s*phố|tỉnh)\b"
)


_CANONICAL_PROVINCE_FOLDED: dict[str, str] = {
    strip_accents(name).lower(): name for name in _CANONICAL_PROVINCES
}


_ADMIN_START_RE = re.compile(
    r"(?i)^(?:xã|phường|thị\s*trấn|đặc\s*khu|huyện|quận|thị\s*xã|tp\.?|thành\s*phố|tỉnh)\b"
)


def coarsen_address(raw: object) -> str | None:
    """Drop street numbers, hamlets, and villages; keep commune/ward/district/province only."""
    cleaned = scrub_text(raw, max_len=180)
    if not cleaned:
        return None
    parts = [p.strip(" .") for p in re.split(r"\s*[,;/–]\s*", cleaned) if p.strip(" .")]
    kept: list[str] = []
    for part in parts:
        if _STREET_HAMLET_PREFIX_RE.match(part):
            continue
        stripped_tinh = re.sub(r"(?i)^tỉnh\s+", "", part).strip()
        prov_fold = strip_accents(PROVINCES.get(stripped_tinh, stripped_tinh)).lower()
        canon_prov = _CANONICAL_PROVINCE_FOLDED.get(prov_fold) or PROVINCES.get(part)
        if canon_prov is not None:
            kept.append(canon_prov)
        elif _ADMIN_START_RE.match(part):
            kept.append(part[:1].upper() + part[1:] if part else part)
    if not kept:
        return None
    # Deduplicate consecutive identical segments (case/accent insensitive)
    deduped: list[str] = []
    for seg in kept:
        if not deduped or strip_accents(deduped[-1]).lower() != strip_accents(seg).lower():
            deduped.append(seg)
    result = ", ".join(deduped)
    return scrub_text(result, max_len=120)


_STORY_ADDR_RE = re.compile(
    r"(?i)\b((?:xã|phường|thị\s*trấn|đặc\s*khu)\s+[^,.\n()]{2,45}"
    r"(?:,\s*(?:huyện|quận|thị\s*xã|tp\.?|thành\s*phố)\s+[^,.\n()]{2,45})?"
    r"(?:,\s*(?:tỉnh|tp\.?|thành\s*phố)\s+[^,.\n()]{2,45})?)"
)


def infer_coarsened_address(story: str) -> str | None:
    """Extract first commune/ward/district/province mention from story without street or hamlet details."""
    if not story or not story.strip():
        return None
    m = _STORY_ADDR_RE.search(story)
    if not m:
        return None
    return coarsen_address(m.group(1))


_HOLDER_RELATION_MAP: dict[str, str] = {
    "nhan vat": "Nhân vật",
    "ban than": "Nhân vật",
    "chinh chu": "Nhân vật",
    "em": "Nhân vật",
    "me": "Mẹ",
    "ma": "Mẹ",
    "me ruot": "Mẹ",
    "me de": "Mẹ",
    "cha": "Cha",
    "bo": "Cha",
    "ba": "Cha",
    "cha ruot": "Cha",
    "bo ruot": "Cha",
    "ba ruot": "Cha",
    "me ke": "Mẹ kế",
    "cha duong": "Cha dượng",
    "bo duong": "Cha dượng",
    "ba noi": "Bà nội",
    "ong noi": "Ông nội",
    "ba ngoai": "Bà ngoại",
    "ong ngoai": "Ông ngoại",
    "ong": "Ông",
    "duong": "Dượng",
    "ong ba noi": "Ông bà nội",
    "ong ba ngoai": "Ông bà ngoại",
    "chinh quyen dia phuong": "Chính quyền địa phương",
    "dai dien chinh quyen dia phuong": "Đại diện chính quyền địa phương",
    "anh": "Anh trai",
    "anh trai": "Anh trai",
    "anh ruot": "Anh trai",
    "chi": "Chị gái",
    "chi gai": "Chị gái",
    "chi ruot": "Chị gái",
    "em trai": "Em ruột",
    "em gai": "Em ruột",
    "em ruot": "Em ruột",
    "co": "Cô",
    "co ruot": "Cô",
    "di": "Dì",
    "di ruot": "Dì",
    "chu": "Chú",
    "chu ruot": "Chú",
    "bac": "Bác",
    "bac ruot": "Bác",
    "cau": "Cậu",
    "cau ruot": "Cậu",
    "mo": "Mợ",
    "thim": "Thím",
    "nguoi giam ho": "Người giám hộ",
    "giam ho": "Người giám hộ",
    "nguoi than": "Người thân",
}


def normalize_holder_relation(raw: object) -> str | None:
    """Normalize account holder's kinship role without retaining any personal name."""
    cleaned = scrub_text(raw, max_len=60)
    if not cleaned:
        return None
    cleaned = re.sub(r"^[\(\[\s]+|[\)\]\s.,;:]+$", "", cleaned).strip()
    if not cleaned:
        return None
    folded = re.sub(r"\s+", " ", strip_accents(cleaned).lower())
    if folded in ("khong ro", "chua ro", "khac"):
        return None
    if folded in _HOLDER_RELATION_MAP:
        return _HOLDER_RELATION_MAP[folded]
    # Check longest prefix/token match for phrasing like "Mẹ ruột của em"
    for key in sorted(_HOLDER_RELATION_MAP.keys(), key=len, reverse=True):
        if re.search(rf"(?:^|\b){re.escape(key)}(?:\b|$)", folded):
            return _HOLDER_RELATION_MAP[key]
    return None


_PARENT_STATUS_MAP: dict[str, str | None] = {
    "mo coi ca cha lan me": "Mồ côi cả cha lẫn mẹ",
    "mo coi cha": "Mồ côi cha",
    "mo coi me": "Mồ côi mẹ",
    "cha me ly hon hoac bo di": "Cha mẹ ly hôn / bỏ đi",
    "cha me ly hon / bo di": "Cha mẹ ly hôn / bỏ đi",
    "con ca cha me": "Còn cả cha mẹ",
    "khong ro": None,
}


def normalize_parent_status(raw: object) -> str | None:
    """Normalize accented and unaccented parent-status labels to 5 canonical values."""
    if not isinstance(raw, str):
        return None
    cleaned = re.sub(r"\s+", " ", raw).strip()
    if not cleaned:
        return None
    folded = strip_accents(cleaned).lower()
    return _PARENT_STATUS_MAP.get(folded)


_NEED_CLEAN_MAP: dict[str, str] = {
    "hoc phi": "Học phí",
    "sinh hoat phi": "Sinh hoạt phí",
    "sua nha": "Sửa nhà",
    "vien phi": "Viện phí",
    "xe dap di hoc": "Xe đạp đi học",
    "xe dap dien": "Xe đạp điện",
    "xay nha": "Xây nhà",
    "tra no": "Trả nợ",
    "von buon ban": "Vốn buôn bán",
}

_NEED_BUCKET_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Viện phí", re.compile(r"\b(vien phi|chua benh|dieu tri|thuoc|tai kham|phau thuat|benh vien|mo tim|xa tri|hoa tri)\b")),
    ("Sửa nhà", re.compile(r"\b(sua nha|nha o|xay nha|nha ve sinh|cho o|mai ton|dot nat|dung nha)\b")),
    ("Học phí", re.compile(r"\b(hoc phi|hoc tap|xe dap|den truong|di hoc|sach vo|dong phuc|hoc bong)\b")),
    ("Sinh hoạt phí", re.compile(r"\b(sinh hoat|thieu an|bua com|gao|luong thuc|trang trai)\b")),
    ("Vốn / trả nợ", re.compile(r"\b(von|buon ban|lam an|tra no|ganh no|sinh ke|chan nuoi)\b")),
)


def normalize_need(raw: object) -> tuple[str | None, str | None]:
    """Normalize need into (bucket, detail), keeping detail only when more specific than bucket."""
    cleaned = scrub_text(raw, max_len=120)
    if not cleaned:
        return None, None
    folded = strip_accents(cleaned).lower()
    if folded in ("khong ro", "khac"):
        return ("Khác", None) if folded == "khac" else (None, None)
    display = _NEED_CLEAN_MAP.get(folded, cleaned)
    bucket = "Khác"
    for label, pattern in _NEED_BUCKET_RULES:
        if pattern.search(folded):
            bucket = label
            break
    detail = None if strip_accents(display).lower() == strip_accents(bucket).lower() else display
    return bucket, detail


_AGE_RE = re.compile(r"(?i)(?:em|bé|cháu|hiện)[^.\n]{0,40}?\b(\d{1,2})\s*tuổi\b")
_BIRTH_YEAR_RE = re.compile(r"(?i)sinh\s*năm\s*(199\d|20[0-2]\d)\b")


def infer_age(story: str, pub_date: str | None = None) -> tuple[int | None, int | None]:
    """Extract child age (1..25) or derive from birth year and publish date."""
    if not story or not story.strip():
        return None, None
    m_age = _AGE_RE.search(story)
    if m_age:
        age_val = int(m_age.group(1))
        if 1 <= age_val <= 25:
            return age_val, None
    m_by = _BIRTH_YEAR_RE.search(story)
    if m_by:
        by = int(m_by.group(1))
        if pub_date and len(pub_date) >= 4 and pub_date[:4].isdigit():
            age_val = int(pub_date[:4]) - by
            if 1 <= age_val <= 25:
                return age_val, by
        return None, by
    return None, None


_PARENT_INFER_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Mồ côi cả cha lẫn mẹ", re.compile(r"\b(mo coi ca cha lan me|mo coi ca bo lan me|mat ca cha lan me|mat ca bo lan me|cha me deu mat|bo me deu mat)\b")),
    ("Mồ côi cha", re.compile(r"\b(mo coi cha|mo coi bo|mo coi ba|cha mat|bo mat|ba mat|cha qua doi|bo qua doi|ba qua doi)\b")),
    ("Mồ côi mẹ", re.compile(r"\b(mo coi me|mo coi ma|me mat|ma mat|me qua doi|ma qua doi)\b")),
    ("Cha mẹ ly hôn / bỏ đi", re.compile(r"\b(ly hon|ly di|cha bo di|bo bo di|me bo di|bo me chia tay|cha me chia tay)\b")),
)


_BOTH_PARENTS_FATHER_RE = re.compile(
    r"\b(?:cha|bo|ba)\b[^.\n]{0,50}?\b(?:tuoi|lam|benh|di tat|khuyet tat|phu ho|lam thue|hien|o nha|nuoi|xa nha|suc khoe)\b"
)
_BOTH_PARENTS_MOTHER_RE = re.compile(
    r"\b(?:me|ma)\b[^.\n]{0,50}?\b(?:tuoi|lam|benh|di tat|khuyet tat|phu ho|lam thue|hien|o nha|nuoi|xa nha|suc khoe)\b"
)
_BOTH_PARENTS_PHRASE_RE = re.compile(
    r"\b(?:song cung|song voi|o cung|o voi)\s+(?:ca\s+)?(?:cha|bo|ba)\s+(?:va\s+)?(?:me|ma)\b|\b(?:cha me|bo me|ba ma)\s+(?:deu|hien|cung)\b"
)


def infer_parent_status(story: str) -> str | None:
    """Conservatively infer parent status from explicit story phrases."""
    if not story or not story.strip():
        return None
    folded = re.sub(r"\s+", " ", strip_accents(story).lower())
    for label, pattern in _PARENT_INFER_RULES:
        if pattern.search(folded):
            return label
    if _BOTH_PARENTS_PHRASE_RE.search(folded) or (
        _BOTH_PARENTS_FATHER_RE.search(folded) and _BOTH_PARENTS_MOTHER_RE.search(folded)
    ):
        return "Còn cả cha mẹ"
    return None


def infer_need(story: str) -> str | None:
    """Infer primary need bucket from story keywords."""
    if not story or not story.strip():
        return None
    folded = re.sub(r"\s+", " ", strip_accents(story).lower())
    for label, pattern in _NEED_BUCKET_RULES:
        if pattern.search(folded):
            return label
    return None


_ILLNESS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Ung thư", re.compile(r"\bung thu\b")),
    ("Bệnh bạch cầu", re.compile(r"\b(?:bach cau|ung thu mau)\b")),
    ("U não", re.compile(r"\bu nao\b")),
    ("Khối u / bướu", re.compile(r"\b(?:khoi u|buou)\b")),
    ("Tim bẩm sinh / suy tim", re.compile(r"\b(?:tim bam sinh|suy tim|benh tim)\b")),
    ("Suy thận / chạy thận", re.compile(r"\b(?:chay than|suy than)\b")),
    ("Tan máu bẩm sinh", re.compile(r"\btan mau bam sinh\b")),
    ("Thoát vị bẹn", re.compile(r"\bthoat vi ben\b")),
    ("Bại não / tai biến / đột quỵ", re.compile(r"\b(?:bai nao|tai bien|dot quy)\b")),
    ("Dị tật / khuyết tật vận động", re.compile(r"\b(?:di tat|cut ng[oó]n|cut chan|cut tay|liet)\b")),
    ("Khiếm thị / khiếm thính", re.compile(r"\b(?:khiem thi|mu loa|khiem thinh|cam diec)\b")),
    ("Viêm phổi / hen suyễn", re.compile(r"\b(?:viem phoi|viem phe quan|hen suyen|suyen nang)\b")),
    ("Xơ gan / bệnh mãn tính", re.compile(r"\b(?:xo gan|lupus|tieu duong)\b")),
)


def infer_illness(story: str) -> str | None:
    """Extract concise non-identifying health conditions mentioned in the story."""
    if not story or not story.strip():
        return None
    folded = re.sub(r"\s+", " ", strip_accents(story).lower())
    found: list[str] = []
    for label, pattern in _ILLNESS_PATTERNS:
        if pattern.search(folded) and label not in found:
            found.append(label)
        if len(found) >= 2:
            break
    if not found:
        return None
    return "; ".join(found)


_STORY_FACETS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("family", re.compile(r"\b(?:sinh nam|hoc sinh|truong|lop|dan toc|song cung|song voi|ba noi|ba ngoai|mo coi)\b")),
    ("livelihood", re.compile(r"\b(?:lam thue|phu ho|ban ve so|ve chai|thu nhap|trieu dong|nghin dong|ngheo|muu sinh|dong ruong|cong nhan)\b")),
    ("health", re.compile(r"\b(?:benh|ung thu|phau thuat|mo|vien phi|dieu tri|tai nan|di tat|khuyet tat|buou|thoat vi|qua doi|mat som)\b")),
    ("living_dream", re.compile(r"\b(?:nha ve sinh|nha tam|nha dot|mai ton|o tro|uoc mo|mong muon|nguyen vong|co nguy co nghi hoc)\b")),
)


def infer_story_points(
    story: str,
    max_points: int = 4,
    exclude_text: str | None = None,
) -> list[str]:
    """Extract 2-4 scrubbed highlight points spanning family, livelihood, hardship, and dreams."""
    if not story or not story.strip():
        return []
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+|\n+", story.strip())
        if len(s.strip()) >= 20
    ]
    if not sentences:
        one = scrub_text(story, max_len=240)
        return [one] if one else []

    excl_norm = re.sub(r"\s+", " ", strip_accents(exclude_text or "").lower())

    def _is_dup(sent: str) -> bool:
        if not excl_norm:
            return False
        head = re.sub(r"\s+", " ", strip_accents(sent).lower())[:45].strip()
        return bool(head) and head in excl_norm

    chosen: list[str] = []
    used_idx: set[int] = set()
    for _, pattern in _STORY_FACETS:
        for idx, sent in enumerate(sentences):
            if idx in used_idx or _is_dup(sent):
                continue
            folded = strip_accents(sent).lower()
            if pattern.search(folded):
                cleaned = scrub_text(sent, max_len=220)
                if cleaned and cleaned not in chosen:
                    chosen.append(cleaned)
                    used_idx.add(idx)
                    break
        if len(chosen) >= max_points:
            break

    # Ensure at least 2 distinct points when multi-sentence story is available
    for allow_dup in (False, True):
        if len(chosen) >= max(2, min(max_points, len(sentences))):
            break
        for idx, sent in enumerate(sentences):
            if len(chosen) >= max(2, min(max_points, len(sentences))):
                break
            if idx in used_idx or (not allow_dup and _is_dup(sent)):
                continue
            cleaned = scrub_text(sent, max_len=220)
            if cleaned and cleaned not in chosen:
                chosen.append(cleaned)
                used_idx.add(idx)

    return chosen[:max_points]


def infer_summary(story: str, max_len: int = 240) -> str | None:
    """Build a short safe summary from the opening 1-2 sentences of the story."""
    if not story or not story.strip():
        return None
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", story.strip()) if len(s.strip()) > 15]
    if not sentences:
        return scrub_text(story, max_len=max_len)
    combined = sentences[0]
    if len(combined) < 110 and len(sentences) > 1:
        combined = f"{combined} {sentences[1]}"
    return scrub_text(combined, max_len=max_len)
