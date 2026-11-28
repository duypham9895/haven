# -*- coding: utf-8 -*-
"""Cloud-only catalog scraper & one-time state.json seeder for Cloudflare D1.

Privacy invariant: bank account numbers, holders, bank names, and full story
text are NEVER persisted, logged, or transmitted. The `review` boolean flag
(including duplicate-account detection via an ephemeral per-run HMAC key) and
rule-based `province`/`group` inference are computed transiently in memory and
all raw sensitive strings are immediately discarded.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import gzip
import hashlib
import hmac
import html
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import classify
import enrich_cloud

UA = (
    "MaiAmGiaDinhVietCatalogSync/1.0 "
    "(personal charity tracker; contact: duy.pham@ringkas.homes)"
)
SITEMAP_INDEX = "https://maiamgiadinhviet.vn/sitemap_index.xml"
CASE_URL_RE = re.compile(
    r"^https://maiamgiadinhviet\.vn/(?:hoan-canh|hoancanh)/[a-zA-Z0-9-]+/?$"
)
CASE_MARKERS = (
    re.compile(r"postid-(\d+)"),
    re.compile(r"(?i)hoàn cảnh|chủ tài khoản|mái ấm gia đình việt"),
)
MAX_WORKERS = 4
READ_TIMEOUT = 20
WALL_BUDGET_S = 15 * 60
FETCH_FAIL_PCT = 0.02
SITEMAP_FLOOR = 0.98
D1_MAX_PARAMS = 100
D1_BATCH_SIZE = 50

ALLOWED_CASE_KEYS = frozenset({
    "id",
    "slug",
    "name",
    "episode",
    "date",
    "province",
    "province_source",
    "group_name",
    "group_source",
    "age",
    "birth_year",
    "address",
    "parent_status",
    "illness",
    "need",
    "need_detail",
    "summary",
    "priority",
    "context_source",
    "has_bank_info",
    "review_reason",
    "shared_case_note",
    "account_count",
    "status",
    "review",
    "url",
    "verified",
    "lastmod",
})

ALLOWED_REVIEW_REASONS = frozenset({
    "no_account",
    "trung_stk",
    "acct_unverified",
    "multi_acct_annot",
    "no_story",
})

# Transient in-memory account checks (mirrors parse.py + verify_acct.py parity).
_STK_LABEL = r"(?:số\s*tài\s*khoản|số\s*tk|stk|tài\s*khoản|tk)"
_COMPETING = (
    r"(?:điện\s*thoại|đt|sđt|s\.đ\.t|zalo|hotline|liên\s*hệ|"
    r"cmnd|cccd|căn\s*cước|mã\s*số|mst|số\s*nhà|ngày\s*sinh|sinh\s*năm)"
)
_ANNOT = re.compile(
    r"(?i)\b(cũ|mới|đã\s*đóng|ngừng|không\s*còn\s*s[ửư]\s*d[ụu]ng|thay\s*thế)\b"
)
_SKIP_LINE = r"(?i)^\s*(stk|số\s*tk|số tài khoản|tài khoản|ngân hàng|mọi sự|xem |liên hệ)"
_KIN_PAREN = (
    r"[\(\[]\s*(mẹ|má|cha|bố|ba|bà|ông|dì|cậu|cô|chú|bác|anh|chị|em|vợ|chồng|"
    r"con|cháu|dượng|thím|mợ|nhân vật|người giám hộ|giám hộ|hàng xóm)"
)
_BANK_PATTERNS = (
    r"agribank|agri ?bank|agirbank|agribak|nong nghiep",
    r"vietcombank|vcb\b|ngoai thuong",
    r"vietinbank|viettinbank|vietin bank|cong thuong|ctg\b",
    r"\bbidv\b|dau tu va phat trien",
    r"techcombank|techcom bank|\btcb\b",
    r"\bmb\s*bank\b|\bmbbank\b|\bmb\b|quan doi|military",
    r"sacombank|sacom bank|\bstb\b",
    r"\bacb\b|a chau|asia commercial",
    r"\bvpbank\b|vp bank|viet nam thinh vuong",
    r"\btpbank\b|tp bank|tien phong",
    r"\bhdbank\b|hd bank",
    r"\bvib\b",
    r"\bshb\b|sai gon ha noi",
    r"\bscb\b|sai gon thuong tin|sai gon commercial",
    r"\bocb\b|phuong dong",
    r"\bmsb\b|maritime|hang hai",
    r"\bseabank\b|sea bank",
    r"\bnam a\b|namabank|nam a bank",
    r"\babbank\b|an binh",
    r"\beximbank\b|xuat nhap khau",
    r"lienvietpostbank|lp ?bank|lien ?viet|buu dien lien viet",
    r"\bbac a\b|bacabank",
    r"pv ?com ?bank|pvcom",
    r"\bkienlongbank\b|kien long",
    r"\bvietcapital\b|ban viet|bvbank",
    r"\bvietabank\b|viet a",
    r"\bbaovietbank\b|bao viet",
    r"\bgpbank\b|dau khi toan cau",
    r"\bpgbank\b|xang dau",
    r"\bocean\b|oceanbank|dai duong",
    r"\bvrb\b|viet nga",
    r"\bcake\b",
    r"\btimo\b",
    r"\bubank\b",
    r"\bviettel\s*money\b|viettelpay|viettel pay",
    r"\bmomo\b",
    r"\bzalopay\b",
    r"\bvnpt\s*money\b",
    r"\bco.?op\s*bank\b|hop tac xa",
    r"\bwoori\b",
    r"\bshinhan\b",
    r"\bvietbank\b",
    r"\bsaigonbank\b|sai gon cong thuong|sgb\b",
    r"\bncb\b|quoc dan",
    r"dong ?a ?bank|\bdong a\b|\bvikki\b",
    r"\bhsbc\b",
    r"\bstandard\s*chartered\b",
    r"\bpublic\s*bank\b",
    r"\bindovina\b|\bivb\b",
    r"chinh sach xa hoi|\bvbsp\b|chinh sach",
)


def log(msg: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[{stamp}] {msg}", flush=True)


def _clean_html_text(frag: str) -> str:
    frag = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", frag)
    frag = re.sub(r"(?i)<br\s*/?>", "\n", frag)
    frag = re.sub(r"(?i)</(p|div|li|h[1-6])>", "\n", frag)
    frag = re.sub(r"<[^>]+>", "", frag)
    return html.unescape(frag).replace("\xa0", " ")


def _known_bank(raw: str) -> bool:
    if not raw:
        return False
    t = classify.strip_accents(raw).lower()
    t = re.sub(r"ngan hang\s*(tmcp|thuong mai co phan)?", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return any(re.search(pat, t) for pat in _BANK_PATTERNS)


def _verify_acct_provenance(number: str, flat_text: str, holder: str = "", window: int = 160) -> bool:
    if not number or not number.isdigit() or not (8 <= len(number) <= 19):
        return False
    flat = re.sub(r"[ \t]+", " ", flat_text)
    for m in re.finditer(_STK_LABEL, flat, re.I):
        seg = flat[m.end() : m.end() + window]
        d = re.search(r"(\d[\d\s\.]{4,28}\d)", seg)
        if not d:
            continue
        if re.search(_COMPETING, seg[: d.start()], re.I):
            continue
        runs = re.findall(r"\d+", d.group(1))
        digits = "".join(runs)
        if sum(1 for r in runs if len(r) >= 8) > 1:
            continue
        if digits.startswith(number) or number == digits:
            return True
    if holder and holder not in flat:
        return False
    return False


def _find_holder(lines: list[str], idx: int, total: int) -> str:
    seen = 0
    for k in range(idx, max(-1, idx - 16), -1):
        ln = lines[k].strip()
        if not ln:
            continue
        hm = re.match(r"(?i)^\s*chủ\s*(?:tài\s*khoản|tk)\s*[:\-–—]?\s*(.*)$", ln)
        if hm:
            val = hm.group(1).strip()
            if val:
                return val
            for q in range(k + 1, min(k + 6, total)):
                cand = lines[q].strip()
                if not cand or re.match(_SKIP_LINE, cand) or re.search(r"\d{6,}", cand):
                    continue
                return cand
            return ""
        seen += 1
        if seen > 8 or len(ln) > 200:
            break
    seen = 0
    for k in range(idx - 1, max(-1, idx - 10), -1):
        ln = lines[k].strip()
        if not ln:
            continue
        if (
            len(ln) <= 100
            and not re.search(r"\d{6,}", ln)
            and not re.match(_SKIP_LINE, ln)
            and re.search(_KIN_PAREN, ln, re.I)
        ):
            return ln
        seen += 1
        if seen >= 3:
            break
    return ""


def _extract_transient_accounts(body_text: str) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    lines = [ln.strip() for ln in body_text.split("\n")]
    total = len(lines)
    for i, ln in enumerate(lines):
        m = re.match(
            r"(?i)^\s*(?:số\s*tài\s*khoản|số\s*tk|stk|s\s*t\s*k|tài\s*khoản|tk)\s*[:\-–—]?\s*(.*)$",
            ln,
        )
        if not m:
            continue
        probe = m.group(1).strip()
        j = i
        while not re.search(r"\d{6,}", probe) and j + 1 < total and j - i < 3:
            j += 1
            probe = (probe + " " + lines[j]).strip()
        num_m = re.search(r"(\d[\d\s\.]{5,25}\d)", probe)
        if not num_m:
            continue
        number = re.sub(r"[\s\.]", "", num_m.group(1))
        tail = re.sub(r"^\s*[–—\-−]\s*", "", probe[num_m.end() :]).strip(" -–—:.,")
        bank_raw = re.split(r"(?i)\[/?caption\]|\bTập\s*\d|\bMái ấm\b|\bXem các\b|\bNguồn\b", tail)[0].strip()
        if not bank_raw:
            for k in range(j + 1, min(j + 3, total)):
                if lines[k] and re.search(r"(?i)ngân hàng|bank", lines[k]):
                    bank_raw = lines[k]
                    break
        holder_raw = _find_holder(lines, i, total)
        out.append((holder_raw, number, bank_raw))
    return out


_OG_IMAGE_META_RE = re.compile(
    r'<meta[^>]+(?:property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']|content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\'])',
    re.I,
)
_YOUTUBE_ID_RE = re.compile(
    r"(?:youtube\.com/(?:embed/|watch\?v=)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
_EPISODE_LINK_RE = re.compile(
    r'<a[^>]+href=["\'](https://maiamgiadinhviet\.vn/(?:tap|tap-phat-song)/[^"\'#?]+/?)["\']',
    re.I,
)
_FIGCAPTION_RE = re.compile(r"<figcaption[^>]*>(.*?)</figcaption>", re.I | re.S)
_CAST_LINE_RE = re.compile(
    r"(?i)\b(?:mc|nghệ sĩ|ca sĩ|diễn viên|khách mời|cùng với|dẫn chương trình)\b"
)


def _sanitize_source_media_url(raw: str | None, *, require_image: bool = False) -> str | None:
    if not raw:
        return None
    cleaned = html.unescape(raw).strip()
    if not cleaned.startswith("https://maiamgiadinhviet.vn/"):
        return None
    if require_image and re.search(r"TRUY-CAP-HOA-SEN-HOME|thumb-magdv", cleaned, re.I):
        return None
    return cleaned


_CAST_TAIL_TRIM_RE = re.compile(
    r"(?i)(?:\.\s*)?(?:hai\s+khách\s+mời\s+đã|đã\s+cùng\s+nhau|cùng\s+nhau\s+vượt\s+qua|để\s+giúp\s+đỡ\s+(?:cho\s+)?\d+\s+hoàn\s+cảnh).*$"
)


def _trim_episode_cast(raw: str | None) -> str | None:
    cleaned = classify.scrub_text(raw, max_len=320)
    if not cleaned:
        return None
    trimmed = _CAST_TAIL_TRIM_RE.sub("", cleaned).strip(" ,;.-–—")
    if not trimmed:
        return None
    if len(trimmed) > 220:
        return classify.scrub_text(trimmed, max_len=220)
    return trimmed + "."


def extract_html_media_and_cast(raw_html: str) -> dict[str, str | None]:
    """Extract safe source og:image, YouTube video ID, episode archive URL, and MC/guest caption."""
    image_url: str | None = None
    og_m = _OG_IMAGE_META_RE.search(raw_html)
    if og_m:
        image_url = _sanitize_source_media_url(og_m.group(1) or og_m.group(2), require_image=True)

    youtube_id: str | None = None
    yt_m = _YOUTUBE_ID_RE.search(raw_html)
    if yt_m:
        youtube_id = yt_m.group(1)

    episode_url: str | None = None
    ep_m = _EPISODE_LINK_RE.search(raw_html)
    if ep_m:
        episode_url = _sanitize_source_media_url(ep_m.group(1), require_image=False)

    episode_cast: str | None = None
    for cap_m in _FIGCAPTION_RE.finditer(raw_html):
        text = re.sub(r"<[^>]+>", " ", cap_m.group(1))
        text = html.unescape(text)
        if text and _CAST_LINE_RE.search(text):
            episode_cast = _trim_episode_cast(text)
            if episode_cast:
                break

    if not episode_cast:
        cleaned_text = _clean_html_text(raw_html)
        for ln in cleaned_text.split("\n"):
            if _CAST_LINE_RE.search(ln) and len(ln.strip()) >= 12:
                cand = _trim_episode_cast(ln)
                if cand:
                    episode_cast = cand
                    break

    return {
        "image_url": image_url,
        "youtube_id": youtube_id,
        "episode_url": episode_url,
        "episode_cast": episode_cast,
    }


def parse_case_html_full(
    raw_html: str,
    url: str,
    lastmod: str,
    verified_iso: str,
    ephemeral_key: bytes,
) -> tuple[dict[str, object], dict[str, object], str | None, str]:
    """Extract allowlisted public record, case_details payload, transient account HMAC, and scrubbed story."""
    slug = url.rstrip("/").split("/")[-1]
    pid_m = re.search(r"postid-(\d+)", raw_html)
    case_id = pid_m.group(1) if pid_m else f"slug:{slug}"

    t_m = re.search(r"<title>(.*?)</title>", raw_html, re.S)
    name = ""
    if t_m:
        name = (
            html.unescape(t_m.group(1))
            .replace("– Mái ấm gia đình Việt", "")
            .replace("- Mái ấm gia đình Việt", "")
            .strip()
        )
    if not name:
        name = f"Hồ sơ {case_id}"

    body = _clean_html_text(raw_html)
    ep_m = re.search(r"(?i)Tập\s*(\d{1,4})", body)
    episode = int(ep_m.group(1)) if ep_m else None

    lines = [ln.strip() for ln in body.split("\n") if ln.strip()]
    limit = len(lines)
    for idx, ln in enumerate(lines):
        if re.search(r"(?i)xem các hoàn cảnh khác", ln):
            limit = idx
            break

    iso_date: str | None = None
    date_idx = -1
    for idx in range(limit):
        if re.fullmatch(r"\d{2}-\d{2}-\d{4}", lines[idx]):
            try:
                iso_date = datetime.strptime(lines[idx], "%d-%m-%Y").date().isoformat()
                date_idx = idx
            except ValueError:
                iso_date = None
            break

    if not iso_date:
        md = (
            re.search(r'"datePublished"\s*:\s*"([^"]+)"', raw_html)
            or re.search(r'property="article:published_time"\s+content="([^"]+)"', raw_html)
        )
        if md:
            cand = md.group(1)[:10]
            try:
                iso_date = date.fromisoformat(cand).isoformat()
            except ValueError:
                iso_date = None

    st = date_idx + 1 if date_idx >= 0 else 0
    if date_idx < 0 and name:
        for idx in range(limit - 1, -1, -1):
            if lines[idx] == name:
                st = idx + 1
                break
    en = limit
    for idx in range(st, limit):
        if re.search(r"(?i)^(chủ\s*(?:tài\s*khoản|tk)|số\s*tài\s*khoản|số\s*tk|stk|s\s*t\s*k|tài\s*khoản|tk)\b", lines[idx]):
            en = idx
            break
    story = "\n".join(ln for ln in lines[st:en] if len(ln) > 25).strip()

    # Transient in-memory review calculation (mirrors parse.py + verify_acct.py + sync.py)
    accts = _extract_transient_accounts(body)
    best: dict[str, tuple[int, str, str]] = {}
    for h, num, b in accts:
        cur = best.get(num)
        score = (1 if h else 0) + (1 if b else 0)
        if cur is None or score > cur[0]:
            best[num] = (score, h, b)
    uniq = [(v[1], k, v[2]) for k, v in best.items()]

    needs_review = False
    reasons: list[str] = []
    acct_hmac: str | None = None
    flat = re.sub(r"\s+", " ", body)

    def add_reason(code: str) -> None:
        if code in ALLOWED_REVIEW_REASONS and code not in reasons:
            reasons.append(code)

    holder_relation_hint: str | None = None
    if uniq:
        holder_raw, primary_num, bank_raw = uniq[0]
        rel_paren = re.search(r"[\(\[]([^)\]]+)[\)\]]", holder_raw)
        if rel_paren:
            holder_relation_hint = classify.normalize_holder_relation(rel_paren.group(1))
        if not holder_relation_hint:
            holder_relation_hint = classify.normalize_holder_relation(holder_raw)
        holder_clean = re.sub(r"[\(\[][^)\]]*[\)\]]", "", holder_raw).strip()
        if not holder_clean or not _known_bank(bank_raw) or not (6 <= len(primary_num) <= 20):
            needs_review = True
            add_reason("acct_unverified")
        if not _verify_acct_provenance(primary_num, flat, holder_clean):
            needs_review = True
            add_reason("acct_unverified")
        else:
            acct_hmac = hmac.new(ephemeral_key, primary_num.encode("utf-8"), "sha256").hexdigest()
        if len(uniq) > 1:
            for m in re.finditer(r"(?i)(?:stk|số\s*tài\s*khoản|chủ\s*tài\s*khoản)", flat):
                if _ANNOT.search(flat[max(0, m.start() - 60) : m.end() + 120]):
                    needs_review = True
                    add_reason("multi_acct_annot")
                    break
    else:
        needs_review = True
        add_reason("no_account")

    if not story:
        needs_review = True
        add_reason("no_story")

    province = classify.infer_province(story)
    group_name = classify.infer_group(story)
    age, birth_year = classify.infer_age(story, iso_date)
    address = classify.infer_coarsened_address(story)
    parent_status = classify.infer_parent_status(story)
    illness = classify.infer_illness(story)
    need = classify.infer_need(story)
    summary = classify.infer_summary(story)
    story_points = classify.infer_story_points(story, exclude_text=summary)
    media = extract_html_media_and_cast(raw_html)
    story_sha1 = hashlib.sha1(story.encode("utf-8")).hexdigest() if story else None
    has_context = any(
        v is not None for v in (age, birth_year, address, parent_status, illness, need, summary)
    )
    has_bank_info = 1 if (uniq and "no_account" not in reasons) else 0
    safe_url = url.strip() if CASE_URL_RE.fullmatch(url.strip()) else None

    record: dict[str, object] = {
        "id": case_id,
        "slug": slug,
        "name": name,
        "episode": episode,
        "date": iso_date,
        "province": province,
        "province_source": "rule" if province is not None else None,
        "group_name": group_name,
        "group_source": "rule" if group_name is not None else None,
        "age": age,
        "birth_year": birth_year,
        "address": address,
        "parent_status": parent_status,
        "illness": illness,
        "need": need,
        "need_detail": None,
        "summary": summary,
        "priority": None,
        "context_source": "rule" if has_context else None,
        "has_bank_info": has_bank_info,
        "review_reason": ", ".join(reasons) if reasons else None,
        "shared_case_note": None,
        "account_count": len(uniq),
        "status": "active",
        "review": 1 if needs_review else 0,
        "url": safe_url,
        "verified": verified_iso,
        "lastmod": lastmod or None,
    }
    assert set(record.keys()) == ALLOWED_CASE_KEYS

    detail: dict[str, object] = {
        "case_id": case_id,
        "story_sha1": story_sha1,
        "story_points": story_points,
        "priority_reason": None,
        "holder_relation": holder_relation_hint,
        "coarsened_address": address,
        "episode_cast": media["episode_cast"],
        "episode_url": media["episode_url"],
        "youtube_id": media["youtube_id"],
        "image_url": media["image_url"],
        "detail_source": "rule" if (story_points or media["image_url"] or holder_relation_hint) else None,
    }
    story_for_ai = story
    for h_raw, _, _ in uniq:
        h_name = re.sub(r"[\(\[][^)\]]*[\)\]]", "", h_raw).strip()
        if len(h_name) >= 4:
            story_for_ai = re.sub(re.escape(h_name), "[đã ẩn]", story_for_ai, flags=re.I)
    scrubbed_story = classify.scrub_text(story_for_ai, max_len=8000) or ""
    return record, detail, acct_hmac, scrubbed_story


def parse_case_html(
    raw_html: str,
    url: str,
    lastmod: str,
    verified_iso: str,
    ephemeral_key: bytes,
) -> tuple[dict[str, object], str | None]:
    """Backwards-compatible public record parser returning (record_dict, primary_account_hmac)."""
    record, _, acct_hmac, _ = parse_case_html_full(raw_html, url, lastmod, verified_iso, ephemeral_key)
    return record, acct_hmac


def page_is_plausible(body: str) -> tuple[bool, str]:
    if len(body) < 8000:
        return False, "too_small"
    if not CASE_MARKERS[0].search(body):
        return False, "no_postid"
    if not CASE_MARKERS[1].search(body):
        return False, "no_case_markers"
    return True, ""


def http_get(url: str, timeout: int = READ_TIMEOUT) -> tuple[str, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept-Encoding": "gzip",
            "Accept-Language": "vi,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return resp.geturl(), raw.decode("utf-8", "replace")


def fetch_retry(url: str, tries: int = 3) -> tuple[str, str]:
    last: Exception | None = None
    for i in range(tries):
        try:
            return http_get(url)
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503):
                wait = int(exc.headers.get("Retry-After") or (5 * (i + 1)))
                time.sleep(min(max(wait, 1), 60))
            last = exc
        except Exception as exc:
            last = exc
            time.sleep(2 * (i + 1))
    assert last is not None
    raise last


def discover_sitemaps(fetcher=fetch_retry) -> list[str]:
    try:
        _, index_xml = fetcher(SITEMAP_INDEX)
        found = re.findall(
            r"<loc>\s*(https://maiamgiadinhviet\.vn/hoancanh-sitemap\d*\.xml)\s*</loc>",
            index_xml,
        )
        if found:
            return sorted(set(found))
    except Exception as exc:
        log(f"sitemap index fallback ({type(exc).__name__})")

    fallback: list[str] = []
    for n in range(1, 15):
        sm_url = f"https://maiamgiadinhviet.vn/hoancanh-sitemap{n}.xml"
        try:
            _, xml_body = fetcher(sm_url)
            if "<url>" in xml_body:
                fallback.append(sm_url)
            else:
                break
        except Exception:
            break
    if not fallback:
        raise RuntimeError("No hoancanh sitemaps discovered")
    return fallback


def load_sitemap_urls(fetcher=fetch_retry) -> tuple[list[str], dict[str, str]]:
    sitemaps = discover_sitemaps(fetcher=fetcher)
    urls: list[str] = []
    lastmod: dict[str, str] = {}
    for sm in sitemaps:
        _, body = fetcher(sm)
        blocks = re.findall(r"<url>(.*?)</url>", body, re.S)
        if not blocks:
            raise RuntimeError(f"Empty sitemap: {sm}")
        for block in blocks:
            loc_m = re.search(r"<loc>\s*([^<\s]+)\s*</loc>", block)
            if not loc_m:
                continue
            u = loc_m.group(1).strip()
            if "__trashed" in u or u.rstrip("/").endswith("/hoancanh"):
                continue
            if not CASE_URL_RE.fullmatch(u):
                continue
            lm_m = re.search(r"<lastmod>\s*([^<\s]+)\s*</lastmod>", block)
            urls.append(u)
            lastmod[u] = lm_m.group(1).strip() if lm_m else ""
    return sorted(set(urls)), lastmod


def _utc_iso(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        stamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if stamp.tzinfo:
            return stamp.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    except ValueError:
        pass
    return None


def _source_date_iso(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        return datetime.strptime(text, "%d-%m-%Y").date().isoformat()
    except ValueError:
        try:
            return date.fromisoformat(text).isoformat()
        except ValueError:
            return None


def _parse_int_in_range(raw: object, low: int, high: int) -> int | None:
    s = str(raw or "").strip()
    if not (s.isascii() and s.isdigit()):
        return None
    val = int(s)
    return val if low <= val <= high else None


def _clean_review_reasons(raw: object) -> str | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    parts = [p.strip() for p in re.split(r"[,;\s]+", raw.strip()) if p.strip() in ALLOWED_REVIEW_REASONS]
    unique: list[str] = []
    for p in parts:
        if p not in unique:
            unique.append(p)
    return ", ".join(unique) if unique else None


def _index_local_pages(pages_dir: Path) -> dict[str, Path]:
    """Map post IDs and slugs from cached HTML files in pages/ when present."""
    if not pages_dir.is_dir():
        return {}
    mapping: dict[str, Path] = {}
    for p in pages_dir.glob("*.html"):
        mapping[p.stem] = p
        try:
            head = p.read_text(encoding="utf-8", errors="replace")[:12000]
            pid_m = re.search(r"postid-(\d+)", head)
            if pid_m:
                mapping.setdefault(pid_m.group(1), p)
        except OSError:
            continue
    return mapping


def records_from_state(
    state_path: Path,
    collect_details: dict[str, tuple[dict[str, object], str]] | None = None,
) -> tuple[list[dict[str, object]], str]:
    """Project ONLY allowlisted fields from local state.json (+ sibling pages/ HTML if present)."""
    state = json.loads(state_path.read_text(encoding="utf-8"))
    entries = state.get("entries")
    as_of = _utc_iso(state.get("last_success_utc"))
    if not isinstance(entries, dict) or not entries or not as_of:
        raise ValueError("Incomplete state.json")

    page_map = _index_local_pages(state_path.parent / "pages")
    records: list[dict[str, object]] = []
    for key, entry in entries.items():
        if not isinstance(entry, dict):
            raise ValueError("Invalid entry in state.json")
        status = entry.get("status")
        if status not in ("active", "vanished"):
            raise ValueError(f"Invalid status for {key}")
        render = entry.get("render") or {}
        story_text = str(render.get("story") or "")
        iso_date = _source_date_iso(entry.get("published_date"))
        province = classify.normalize_province(render.get("tinh_thanh"))
        province_source = "seed" if province is not None else None
        if province is None and story_text:
            province = classify.infer_province(story_text)
            if province is not None:
                province_source = "rule"

        group_name = classify.normalize_group(render.get("nhom_hoan_canh"))
        group_source = "seed" if group_name is not None else None
        if group_name is None and story_text:
            group_name = classify.infer_group(story_text)
            if group_name is not None:
                group_source = "rule"

        ep_raw = str(entry.get("episode_no") or "").strip()
        episode = int(ep_raw) if ep_raw.isascii() and ep_raw.isdigit() else None
        raw_url = str(entry.get("url") or "").strip()
        safe_url = raw_url if CASE_URL_RE.fullmatch(raw_url) else None
        slug = str(entry.get("slug") or "").strip() or (safe_url.rstrip("/").split("/")[-1] if safe_url else None)

        age = _parse_int_in_range(render.get("tuoi"), 1, 100)
        birth_year = _parse_int_in_range(render.get("nam_sinh"), 1950, 2030)
        address = classify.coarsen_address(render.get("dia_chi"))
        parent_status = classify.normalize_parent_status(render.get("tinh_trang_cha_me"))
        illness = classify.scrub_text(render.get("benh_tat"), max_len=200)
        need, need_detail = classify.normalize_need(render.get("nhu_cau"))
        summary = classify.scrub_text(render.get("tom_tat"), max_len=260)
        priority = _parse_int_in_range(render.get("muc_do"), 1, 5)
        has_seed_context = bool(render.get("tom_tat") or render.get("muc_do"))
        used_rule_context = False
        if story_text:
            if address is None:
                inf_addr = classify.infer_coarsened_address(story_text)
                if inf_addr is not None:
                    address = inf_addr
                    used_rule_context = True
            if age is None or birth_year is None:
                inf_age, inf_by = classify.infer_age(story_text, iso_date)
                if age is None and inf_age is not None:
                    age = inf_age
                    used_rule_context = True
                if birth_year is None and inf_by is not None:
                    birth_year = inf_by
                    used_rule_context = True
            if parent_status is None:
                inf_parent = classify.infer_parent_status(story_text)
                if inf_parent is not None:
                    parent_status = inf_parent
                    used_rule_context = True
            if illness is None:
                inf_illness = classify.infer_illness(story_text)
                if inf_illness is not None:
                    illness = inf_illness
                    used_rule_context = True
            if need is None:
                inf_need = classify.infer_need(story_text)
                if inf_need is not None:
                    need = inf_need
                    used_rule_context = True
            if summary is None:
                inf_summary = classify.infer_summary(story_text)
                if inf_summary is not None:
                    summary = inf_summary
                    used_rule_context = True

        context_source = "seed" if has_seed_context else ("rule" if used_rule_context else None)
        raw_acct_cnt = entry.get("account_count")
        acct_cnt = int(raw_acct_cnt) if isinstance(raw_acct_cnt, int) and raw_acct_cnt >= 0 else 0
        has_bank = 1 if (render.get("has_bank_info") == "Y" or acct_cnt > 0) else 0
        if has_bank and acct_cnt == 0:
            acct_cnt = 1
        review_reason = _clean_review_reasons(render.get("needs_review"))
        shared_note = classify.scrub_text(render.get("trung_stk"), max_len=160)

        rec: dict[str, object] = {
            "id": str(key),
            "slug": slug,
            "name": str(entry.get("name") or "").strip() or f"Hồ sơ {key}",
            "episode": episode,
            "date": iso_date,
            "province": province,
            "province_source": province_source,
            "group_name": group_name,
            "group_source": group_source,
            "age": age,
            "birth_year": birth_year,
            "address": address,
            "parent_status": parent_status,
            "illness": illness,
            "need": need,
            "need_detail": need_detail,
            "summary": summary,
            "priority": priority,
            "context_source": context_source,
            "has_bank_info": has_bank,
            "review_reason": review_reason,
            "shared_case_note": shared_note,
            "account_count": acct_cnt,
            "status": status,
            "review": 1 if (render.get("needs_review") or review_reason) else 0,
            "url": safe_url,
            "verified": _utc_iso(entry.get("last_fetched_ok")),
            "lastmod": str(entry.get("lastmod") or "").strip() or None,
        }
        assert set(rec.keys()) == ALLOWED_CASE_KEYS
        records.append(rec)

        if collect_details is not None:
            media: dict[str, str | None] = {
                "image_url": None,
                "youtube_id": None,
                "episode_url": _sanitize_source_media_url(render.get("episode_url") if isinstance(render.get("episode_url"), str) else None),
                "episode_cast": None,
            }
            page_path = page_map.get(str(key)) or (page_map.get(slug) if slug else None)
            if page_path is not None:
                try:
                    raw_html = page_path.read_text(encoding="utf-8", errors="replace")
                    extracted = extract_html_media_and_cast(raw_html)
                    media["image_url"] = extracted["image_url"]
                    media["youtube_id"] = extracted["youtube_id"]
                    media["episode_url"] = extracted["episode_url"] or media["episode_url"]
                    media["episode_cast"] = extracted["episode_cast"]
                except OSError:
                    pass
            story_points = classify.infer_story_points(story_text, exclude_text=summary)
            holder_relation = classify.normalize_holder_relation(render.get("holder_relation"))
            story_sha1 = str(entry.get("story_sha1") or "").strip() or (
                hashlib.sha1(story_text.encode("utf-8")).hexdigest() if story_text else None
            )
            detail_src = "seed" if (has_seed_context and render.get("tom_tat")) else ("rule" if (story_points or media["image_url"] or holder_relation) else None)
            detail: dict[str, object] = {
                "case_id": str(key),
                "story_sha1": story_sha1,
                "story_points": story_points,
                "priority_reason": None,
                "holder_relation": holder_relation,
                "coarsened_address": address,
                "episode_cast": media["episode_cast"],
                "episode_url": media["episode_url"],
                "youtube_id": media["youtube_id"],
                "image_url": media["image_url"],
                "detail_source": detail_src,
            }
            collect_details[str(key)] = (detail, classify.scrub_text(story_text, max_len=8000) or "")
    return records, as_of


UPSERT_CASE_SQL = """INSERT INTO cases (
  id, slug, name, episode, date, province, province_source,
  group_name, group_source,
  age, birth_year, address, parent_status, illness, need, need_detail, summary, priority, context_source,
  has_bank_info, review_reason, shared_case_note, account_count,
  status, review, url, verified, lastmod,
  last_seen_run, updated_at
) VALUES (
  ?, NULLIF(?, ''), ?, CAST(NULLIF(?, '') AS INTEGER), NULLIF(?, ''),
  NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''),
  CAST(NULLIF(?, '') AS INTEGER), CAST(NULLIF(?, '') AS INTEGER),
  NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''),
  CAST(NULLIF(?, '') AS INTEGER), NULLIF(?, ''),
  CAST(? AS INTEGER), NULLIF(?, ''), NULLIF(?, ''), CAST(? AS INTEGER),
  ?, CAST(? AS INTEGER), NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''),
  ?, ?
)
ON CONFLICT(id) DO UPDATE SET
  slug = excluded.slug,
  name = excluded.name,
  episode = excluded.episode,
  date = excluded.date,
  province = CASE
    WHEN cases.province_source = 'seed' AND NULLIF(cases.province, '') IS NOT NULL THEN cases.province
    ELSE COALESCE(excluded.province, NULLIF(cases.province, ''))
  END,
  province_source = CASE
    WHEN cases.province_source = 'seed' AND NULLIF(cases.province, '') IS NOT NULL THEN 'seed'
    WHEN excluded.province IS NOT NULL THEN excluded.province_source
    ELSE cases.province_source
  END,
  group_name = CASE
    WHEN cases.group_source = 'seed' AND NULLIF(cases.group_name, '') IS NOT NULL THEN cases.group_name
    ELSE COALESCE(excluded.group_name, NULLIF(cases.group_name, ''))
  END,
  group_source = CASE
    WHEN cases.group_source = 'seed' AND NULLIF(cases.group_name, '') IS NOT NULL THEN 'seed'
    WHEN excluded.group_name IS NOT NULL THEN excluded.group_source
    ELSE cases.group_source
  END,
  age = CASE
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND cases.age IS NOT NULL THEN cases.age
    ELSE COALESCE(excluded.age, cases.age)
  END,
  birth_year = CASE
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND cases.birth_year IS NOT NULL THEN cases.birth_year
    ELSE COALESCE(excluded.birth_year, cases.birth_year)
  END,
  address = CASE
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND NULLIF(cases.address, '') IS NOT NULL THEN cases.address
    ELSE COALESCE(excluded.address, NULLIF(cases.address, ''))
  END,
  parent_status = CASE
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND NULLIF(cases.parent_status, '') IS NOT NULL THEN cases.parent_status
    ELSE COALESCE(excluded.parent_status, NULLIF(cases.parent_status, ''))
  END,
  illness = CASE
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND NULLIF(cases.illness, '') IS NOT NULL THEN cases.illness
    ELSE COALESCE(excluded.illness, NULLIF(cases.illness, ''))
  END,
  need = CASE
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND NULLIF(cases.need, '') IS NOT NULL THEN cases.need
    ELSE COALESCE(excluded.need, NULLIF(cases.need, ''))
  END,
  need_detail = CASE
    WHEN excluded.context_source = 'ai' THEN excluded.need_detail
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND NULLIF(cases.need_detail, '') IS NOT NULL THEN cases.need_detail
    ELSE COALESCE(excluded.need_detail, NULLIF(cases.need_detail, ''))
  END,
  summary = CASE
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND NULLIF(cases.summary, '') IS NOT NULL THEN cases.summary
    ELSE COALESCE(excluded.summary, NULLIF(cases.summary, ''))
  END,
  priority = CASE
    WHEN cases.context_source IN ('seed', 'ai') AND COALESCE(excluded.context_source, '') != 'ai' AND cases.priority IS NOT NULL THEN cases.priority
    ELSE COALESCE(excluded.priority, cases.priority)
  END,
  context_source = CASE
    WHEN excluded.context_source = 'ai' THEN 'ai'
    WHEN cases.context_source IN ('seed', 'ai') THEN cases.context_source
    WHEN excluded.context_source IS NOT NULL THEN excluded.context_source
    ELSE cases.context_source
  END,
  has_bank_info = excluded.has_bank_info,
  review_reason = excluded.review_reason,
  shared_case_note = excluded.shared_case_note,
  account_count = excluded.account_count,
  status = excluded.status,
  review = excluded.review,
  url = excluded.url,
  verified = excluded.verified,
  lastmod = excluded.lastmod,
  last_seen_run = excluded.last_seen_run,
  updated_at = excluded.updated_at"""

VANISH_MISSING_SQL = """UPDATE cases
SET status = 'vanished', updated_at = ?
WHERE status = 'active' AND (last_seen_run IS NULL OR last_seen_run != ?)"""

UPSERT_META_SQL = """INSERT INTO sync_meta (
  id, as_of, catalog_version, active_count, vanished_count, updated_at
) VALUES (1, ?, ?, CAST(? AS INTEGER), CAST(? AS INTEGER), ?)
ON CONFLICT(id) DO UPDATE SET
  as_of = excluded.as_of,
  catalog_version = excluded.catalog_version,
  active_count = excluded.active_count,
  vanished_count = excluded.vanished_count,
  updated_at = excluded.updated_at"""

UPSERT_CASE_DETAIL_SQL = """INSERT INTO case_details (
  case_id, story_sha1, story_points_json, priority_reason,
  holder_relation, coarsened_address, episode_cast, episode_url,
  youtube_id, image_url, detail_source, last_seen_run, updated_at
) VALUES (
  ?, NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''),
  NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''),
  NULLIF(?, ''), NULLIF(?, ''), NULLIF(?, ''), ?, ?
)
ON CONFLICT(case_id) DO UPDATE SET
  story_sha1 = COALESCE(NULLIF(excluded.story_sha1, ''), case_details.story_sha1),
  story_points_json = CASE
    WHEN case_details.detail_source IN ('seed', 'ai')
      AND COALESCE(case_details.story_sha1, '') = COALESCE(NULLIF(excluded.story_sha1, ''), '')
      AND COALESCE(excluded.detail_source, '') != 'ai'
      AND NULLIF(case_details.story_points_json, '') IS NOT NULL
    THEN case_details.story_points_json
    ELSE COALESCE(NULLIF(excluded.story_points_json, ''), case_details.story_points_json)
  END,
  priority_reason = CASE
    WHEN case_details.detail_source IN ('seed', 'ai')
      AND COALESCE(case_details.story_sha1, '') = COALESCE(NULLIF(excluded.story_sha1, ''), '')
      AND COALESCE(excluded.detail_source, '') != 'ai'
      AND NULLIF(case_details.priority_reason, '') IS NOT NULL
    THEN case_details.priority_reason
    WHEN COALESCE(excluded.detail_source, '') != 'ai'
      AND COALESCE(case_details.story_sha1, '') != COALESCE(NULLIF(excluded.story_sha1, ''), '')
    THEN NULLIF(excluded.priority_reason, '')
    ELSE COALESCE(NULLIF(excluded.priority_reason, ''), case_details.priority_reason)
  END,
  holder_relation = CASE
    WHEN case_details.detail_source IN ('seed', 'ai')
      AND COALESCE(case_details.story_sha1, '') = COALESCE(NULLIF(excluded.story_sha1, ''), '')
      AND COALESCE(excluded.detail_source, '') != 'ai'
      AND NULLIF(case_details.holder_relation, '') IS NOT NULL
    THEN case_details.holder_relation
    ELSE COALESCE(NULLIF(excluded.holder_relation, ''), case_details.holder_relation)
  END,
  coarsened_address = CASE
    WHEN case_details.detail_source IN ('seed', 'ai')
      AND COALESCE(case_details.story_sha1, '') = COALESCE(NULLIF(excluded.story_sha1, ''), '')
      AND COALESCE(excluded.detail_source, '') != 'ai'
      AND NULLIF(case_details.coarsened_address, '') IS NOT NULL
    THEN case_details.coarsened_address
    ELSE COALESCE(NULLIF(excluded.coarsened_address, ''), case_details.coarsened_address)
  END,
  episode_cast = COALESCE(NULLIF(excluded.episode_cast, ''), case_details.episode_cast),
  episode_url = COALESCE(NULLIF(excluded.episode_url, ''), case_details.episode_url),
  youtube_id = COALESCE(NULLIF(excluded.youtube_id, ''), case_details.youtube_id),
  image_url = COALESCE(NULLIF(excluded.image_url, ''), case_details.image_url),
  detail_source = CASE
    WHEN excluded.detail_source = 'ai' THEN 'ai'
    WHEN case_details.detail_source IN ('seed', 'ai')
      AND COALESCE(case_details.story_sha1, '') = COALESCE(NULLIF(excluded.story_sha1, ''), '')
    THEN case_details.detail_source
    ELSE COALESCE(NULLIF(excluded.detail_source, ''), case_details.detail_source)
  END,
  last_seen_run = excluded.last_seen_run,
  updated_at = excluded.updated_at"""


def _assert_d1_params(params: list[object]) -> list[str]:
    if len(params) > D1_MAX_PARAMS:
        raise ValueError(f"Query exceeds D1 limit: {len(params)} > {D1_MAX_PARAMS}")
    out: list[str] = []
    for val in params:
        if isinstance(val, bool):
            raise TypeError("D1 REST params must use '0'/'1' string instead of bool")
        if val is None:
            raise TypeError("D1 REST params schema requires string items, not null")
        if not isinstance(val, str):
            raise TypeError(f"D1 REST params schema requires string items, got {type(val).__name__}")
        out.append(val)
    return out


def _as_param(val: object) -> str:
    return "" if val is None else str(val)


def build_upsert_statement(
    rec: dict[str, object],
    run_id: str,
    updated_at: str,
) -> dict[str, object]:
    params: list[object] = [
        _as_param(rec["id"]),
        _as_param(rec["slug"]),
        _as_param(rec["name"]),
        _as_param(rec["episode"]),
        _as_param(rec["date"]),
        _as_param(rec["province"]),
        _as_param(rec["province_source"]),
        _as_param(rec["group_name"]),
        _as_param(rec["group_source"]),
        _as_param(rec.get("age")),
        _as_param(rec.get("birth_year")),
        _as_param(rec.get("address")),
        _as_param(rec.get("parent_status")),
        _as_param(rec.get("illness")),
        _as_param(rec.get("need")),
        _as_param(rec.get("need_detail")),
        _as_param(rec.get("summary")),
        _as_param(rec.get("priority")),
        _as_param(rec.get("context_source")),
        str(int(rec.get("has_bank_info", 1))),  # type: ignore[arg-type]
        _as_param(rec.get("review_reason")),
        _as_param(rec.get("shared_case_note")),
        str(int(rec.get("account_count", 0))),  # type: ignore[arg-type]
        _as_param(rec["status"]),
        str(int(rec["review"])),  # type: ignore[arg-type]
        _as_param(rec["url"]),
        _as_param(rec["verified"]),
        _as_param(rec["lastmod"]),
        run_id,
        updated_at,
    ]
    checked = _assert_d1_params(params)
    return {"sql": UPSERT_CASE_SQL, "params": checked}


def build_detail_upsert_statement(
    detail: dict[str, object],
    run_id: str,
    updated_at: str,
) -> dict[str, object]:
    raw_points = detail.get("story_points")
    points_json = ""
    if isinstance(raw_points, list) and raw_points:
        clean_pts = [str(p).strip() for p in raw_points if isinstance(p, str) and p.strip()]
        if clean_pts:
            points_json = json.dumps(clean_pts[:6], ensure_ascii=False)
    params: list[object] = [
        _as_param(detail["case_id"]),
        _as_param(detail.get("story_sha1")),
        points_json,
        _as_param(detail.get("priority_reason")),
        _as_param(detail.get("holder_relation")),
        _as_param(detail.get("coarsened_address")),
        _as_param(detail.get("episode_cast")),
        _as_param(detail.get("episode_url")),
        _as_param(detail.get("youtube_id")),
        _as_param(detail.get("image_url")),
        _as_param(detail.get("detail_source")),
        run_id,
        updated_at,
    ]
    checked = _assert_d1_params(params)
    return {"sql": UPSERT_CASE_DETAIL_SQL, "params": checked}


class D1RestClient:
    def __init__(self, account_id: str, database_id: str, api_token: str) -> None:
        self.endpoint = (
            f"https://api.cloudflare.com/client/v4/accounts/{account_id}"
            f"/d1/database/{database_id}/query"
        )
        self.api_token = api_token

    def execute_batch(self, statements: list[dict[str, object]], tries: int = 4) -> list[dict[str, object]]:
        for stmt in statements:
            _assert_d1_params(stmt.get("params", []))  # type: ignore[arg-type]
        payload = (
            json.dumps(statements[0], ensure_ascii=False).encode("utf-8")
            if len(statements) == 1
            else json.dumps({"batch": statements}, ensure_ascii=False).encode("utf-8")
        )
        last_err: Exception | None = None
        for attempt in range(tries):
            req = urllib.request.Request(
                self.endpoint,
                data=payload,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.api_token}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw = resp.read().decode("utf-8")
                parsed = json.loads(raw)
                if not parsed.get("success"):
                    raise RuntimeError(f"D1 API returned success=false: {parsed.get('errors')}")
                results = parsed.get("result") or []
                for item in results:
                    if not item.get("success", True):
                        raise RuntimeError(f"D1 statement failed: {item}")
                return results
            except urllib.error.HTTPError as exc:
                body_preview = exc.read().decode("utf-8", "replace")[:200]
                last_err = RuntimeError(f"D1 HTTP {exc.code}: {body_preview}")
                if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < tries:
                    wait = int(exc.headers.get("Retry-After") or (2 ** attempt))
                    time.sleep(min(max(wait, 1), 30))
                    continue
                raise last_err from exc
            except Exception as exc:
                last_err = exc
                if attempt + 1 < tries:
                    time.sleep(2 ** attempt)
                    continue
                raise
        assert last_err is not None
        raise last_err

    def active_count(self) -> int:
        res = self.execute_batch([{"sql": "SELECT COUNT(*) AS cnt FROM cases WHERE status = 'active'", "params": []}])
        rows = res[0].get("results") or []
        return int(rows[0]["cnt"]) if rows else 0

    def vanished_count(self) -> int:
        res = self.execute_batch([{"sql": "SELECT COUNT(*) AS cnt FROM cases WHERE status = 'vanished'", "params": []}])
        rows = res[0].get("results") or []
        return int(rows[0]["cnt"]) if rows else 0

    def existing_detail_states(self) -> dict[str, tuple[str | None, str | None]]:
        res = self.execute_batch([{
            "sql": "SELECT case_id, story_sha1, detail_source FROM case_details",
            "params": [],
        }])
        rows = res[0].get("results") or []
        return {
            str(r["case_id"]): (
                str(r["story_sha1"]) if r.get("story_sha1") else None,
                str(r["detail_source"]) if r.get("detail_source") else None,
            )
            for r in rows
            if r.get("case_id")
        }


class SqliteClient:
    def __init__(self, db_path: Path) -> None:
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")

    def execute_batch(self, statements: list[dict[str, object]]) -> None:
        with self.conn:
            for stmt in statements:
                params = _assert_d1_params(list(stmt.get("params", [])))  # type: ignore[arg-type]
                self.conn.execute(str(stmt["sql"]), params)

    def active_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) FROM cases WHERE status = 'active'").fetchone()
        return int(row[0]) if row else 0

    def vanished_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) FROM cases WHERE status = 'vanished'").fetchone()
        return int(row[0]) if row else 0

    def existing_detail_states(self) -> dict[str, tuple[str | None, str | None]]:
        rows = self.conn.execute("SELECT case_id, story_sha1, detail_source FROM case_details").fetchall()
        return {
            str(row["case_id"]): (row["story_sha1"], row["detail_source"])
            for row in rows
        }

    def close(self) -> None:
        self.conn.close()


def crawl_live_records(
    prev_active: int,
    bootstrap: bool = False,
    fetcher=fetch_retry,
    collect_details: dict[str, tuple[dict[str, object], str]] | None = None,
) -> tuple[list[dict[str, object]], str, list[str]]:
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    urls, lastmod = load_sitemap_urls(fetcher=fetcher)
    log(f"discovered {len(urls)} case URLs")
    if prev_active > 0 and not bootstrap and len(urls) < prev_active * SITEMAP_FLOOR:
        raise SystemExit(
            f"sitemap shrank {prev_active} -> {len(urls)} (<{SITEMAP_FLOOR:.0%}); aborting"
        )

    ephemeral_key = os.urandom(32)
    started = time.time()

    def fetch_and_parse(
        u: str,
    ) -> tuple[str, dict[str, object] | None, dict[str, object] | None, str | None, str, str]:
        slug = u.rstrip("/").split("/")[-1]
        if time.time() - started > WALL_BUDGET_S:
            return slug, None, None, None, "", "budget_exhausted"
        try:
            final_url, html_body = fetcher(u)
            if final_url.rstrip("/") != u.rstrip("/"):
                return slug, None, None, None, "", "redirected"
            ok, why = page_is_plausible(html_body)
            if not ok:
                return slug, None, None, None, "", why
            rec, detail, acct_hmac, scrubbed_story = parse_case_html_full(
                html_body,
                u,
                lastmod.get(u, ""),
                now_iso,
                ephemeral_key,
            )
            time.sleep(0.25)
            return slug, rec, detail, acct_hmac, scrubbed_story, "ok"
        except Exception as exc:
            return slug, None, None, None, "", type(exc).__name__

    records: list[dict[str, object]] = []
    hmacs: list[str | None] = []
    problems: list[tuple[str, str]] = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        for slug, rec, detail, acct_hmac, scrubbed_story, status in pool.map(fetch_and_parse, urls):
            if status == "ok" and rec is not None:
                records.append(rec)
                hmacs.append(acct_hmac)
                if collect_details is not None and detail is not None:
                    collect_details[str(rec["id"])] = (detail, scrubbed_story)
            else:
                problems.append((slug, status))

    fail_rate = len(problems) / max(1, len(urls))
    for slug, status in problems[:15]:
        log(f"  PROBLEM {status}: {slug}")
    if fail_rate > FETCH_FAIL_PCT:
        raise SystemExit(
            f"{len(problems)}/{len(urls)} pages failed ({fail_rate:.1%} > {FETCH_FAIL_PCT:.0%}); aborting"
        )

    # Mark duplicate account numbers across active cases without retaining any account data.
    hmac_groups: dict[str, list[dict[str, object]]] = {}
    for rec, h in zip(records, hmacs):
        if h:
            hmac_groups.setdefault(h, []).append(rec)
    for rec, h in zip(records, hmacs):
        if h and len(hmac_groups.get(h, [])) > 1:
            rec["review"] = 1
            existing_reasons = [
                p.strip()
                for p in str(rec.get("review_reason") or "").split(",")
                if p.strip() in ALLOWED_REVIEW_REASONS
            ]
            if "trung_stk" not in existing_reasons:
                existing_reasons.append("trung_stk")
            rec["review_reason"] = ", ".join(existing_reasons)
            peers = [
                f"{p['name']} (tập {p['episode']})" if p.get("episode") is not None else str(p["name"])
                for p in hmac_groups[h]
                if p["id"] != rec["id"]
            ]
            rec["shared_case_note"] = classify.scrub_text("; ".join(peers), max_len=160)

    failed_slugs = [slug for slug, _ in problems]
    return records, now_iso, failed_slugs


def apply_ai_enrichment(
    client: D1RestClient | SqliteClient,
    records: list[dict[str, object]],
    details_map: dict[str, tuple[dict[str, object], str]],
    enricher: enrich_cloud.GeminiEnricher | None = None,
    limit: int = 0,
) -> int:
    """Enrich new, non-AI, or story-changed active cases via Gemini Interactions API."""
    runner = enricher or enrich_cloud.GeminiEnricher()
    if not runner.available():
        log("AI enrichment skipped: Gemini API configuration unavailable; using rule fallback.")
        return 0

    existing = client.existing_detail_states()
    candidates: list[tuple[int, dict[str, object], dict[str, object], str]] = []
    for rec in records:
        if rec.get("status") != "active":
            continue
        cid = str(rec["id"])
        pair = details_map.get(cid)
        if not pair:
            continue
        detail, scrubbed_story = pair
        if not scrubbed_story:
            continue
        sha1 = str(detail.get("story_sha1") or "") or None
        prev = existing.get(cid)
        if prev is not None and prev[1] == "ai" and prev[0] == sha1:
            continue
        ep_sort = int(rec["episode"]) if isinstance(rec.get("episode"), int) else -1
        is_missing_ai = 1 if (prev is None or prev[1] != "ai") else 0
        candidates.append((is_missing_ai * 100000 + ep_sort, rec, detail, scrubbed_story))

    candidates.sort(key=lambda item: item[0], reverse=True)
    if limit > 0:
        candidates = candidates[:limit]

    enriched_count = 0
    for _, rec, detail, scrubbed_story in candidates:
        res = runner.enrich_case(
            name=str(rec.get("name") or ""),
            episode=rec.get("episode") if isinstance(rec.get("episode"), int) else None,
            published_date=str(rec.get("date")) if rec.get("date") else None,
            story=scrubbed_story,
            province_hint=str(rec.get("province")) if rec.get("province") else None,
            group_hint=str(rec.get("group_name")) if rec.get("group_name") else None,
            holder_relation_hint=str(detail.get("holder_relation")) if detail.get("holder_relation") else None,
        )
        if not res:
            continue

        if rec.get("age") is None and res.get("age") is not None:
            rec["age"] = res["age"]
        if rec.get("birth_year") is None and res.get("birth_year") is not None:
            rec["birth_year"] = res["birth_year"]
        if res.get("coarsened_address"):
            rec["address"] = res["coarsened_address"]
            detail["coarsened_address"] = res["coarsened_address"]
        if res.get("parent_status"):
            rec["parent_status"] = res["parent_status"]
        if res.get("illness"):
            rec["illness"] = res["illness"]
        if res.get("need"):
            rec["need"] = res["need"]
        if res.get("need_detail"):
            rec["need_detail"] = res["need_detail"]
        rec["summary"] = res["summary"]
        rec["priority"] = res["priority"]
        rec["context_source"] = "ai"

        detail["story_points"] = res["story_points"]
        detail["priority_reason"] = res["priority_reason"]
        if res.get("holder_relation"):
            detail["holder_relation"] = res["holder_relation"]
        detail["detail_source"] = "ai"
        enriched_count += 1

    log(f"AI enrichment finished: enriched={enriched_count}/{len(candidates)}")
    return enriched_count


def sync_records(
    client: D1RestClient | SqliteClient,
    records: list[dict[str, object]],
    as_of_iso: str,
    mark_missing_vanished: bool,
    seen_failed_slugs: list[str] | None = None,
    details: list[dict[str, object]] | None = None,
) -> dict[str, int]:
    run_id = as_of_iso + "-" + os.urandom(4).hex()
    updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    statements = [build_upsert_statement(rec, run_id, updated_at) for rec in records]

    for i in range(0, len(statements), D1_BATCH_SIZE):
        client.execute_batch(statements[i : i + D1_BATCH_SIZE])

    if details:
        detail_stmts = [build_detail_upsert_statement(d, run_id, updated_at) for d in details]
        for i in range(0, len(detail_stmts), D1_BATCH_SIZE):
            client.execute_batch(detail_stmts[i : i + D1_BATCH_SIZE])

    if seen_failed_slugs:
        keep_stmts = [
            {
                "sql": "UPDATE cases SET last_seen_run = ?, updated_at = ? WHERE slug = ? AND status = 'active'",
                "params": _assert_d1_params([run_id, updated_at, slug]),
            }
            for slug in seen_failed_slugs
            if slug
        ]
        for i in range(0, len(keep_stmts), D1_BATCH_SIZE):
            client.execute_batch(keep_stmts[i : i + D1_BATCH_SIZE])

    # Only after ALL upsert batches succeed do we mark vanished cases and advance sync_meta.
    if mark_missing_vanished:
        client.execute_batch([{
            "sql": VANISH_MISSING_SQL,
            "params": _assert_d1_params([updated_at, run_id]),
        }])

    active_total = client.active_count()
    vanished_total = client.vanished_count()
    version = hashlib.sha256(
        f"{as_of_iso}:{active_total}:{vanished_total}".encode("utf-8")
    ).hexdigest()[:16]
    client.execute_batch([{
        "sql": UPSERT_META_SQL,
        "params": _assert_d1_params([as_of_iso, version, str(active_total), str(vanished_total), updated_at]),
    }])
    return {"upserted": len(records), "details_upserted": len(details or []), "active": active_total, "vanished": vanished_total}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync MaiAmGiaDinhViet catalog to Cloudflare D1 or SQLite.")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--d1", action="store_true", help="Write directly to Cloudflare D1 REST API")
    target.add_argument("--sqlite", type=Path, help="Write to a local SQLite database file")
    parser.add_argument("--from-state", type=Path, help="One-time seed from local state.json (no crawl)")
    parser.add_argument("--bootstrap", action="store_true", help="Allow initial empty-DB crawl")
    parser.add_argument("--enrich-ai", action="store_true", help="Run Gemini AI enrichment for new/changed/non-AI cases")
    parser.add_argument("--enrich-limit", type=int, default=0, help="Max AI enrichments per run (0 = no limit)")
    args = parser.parse_args(argv)

    if args.d1:
        account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
        database_id = os.environ.get("CLOUDFLARE_D1_DATABASE_ID", "").strip()
        api_token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
        if not account_id or not database_id or not api_token:
            raise SystemExit("Missing required Cloudflare D1 environment configuration.")
        client: D1RestClient | SqliteClient = D1RestClient(account_id, database_id, api_token)
    else:
        client = SqliteClient(args.sqlite)

    try:
        details_map: dict[str, tuple[dict[str, object], str]] = {}
        if args.from_state:
            records, as_of = records_from_state(args.from_state, collect_details=details_map)
            if args.enrich_ai:
                apply_ai_enrichment(client, records, details_map, limit=max(0, args.enrich_limit))
            details_list = [pair[0] for pair in details_map.values()]
            summary = sync_records(client, records, as_of, mark_missing_vanished=False, details=details_list)
            log(
                f"seeded from state: upserted={summary['upserted']} "
                f"details={summary['details_upserted']} "
                f"active={summary['active']} vanished={summary['vanished']}"
            )
            return 0

        prev_active = client.active_count()
        records, as_of, failed_slugs = crawl_live_records(
            prev_active=prev_active,
            bootstrap=args.bootstrap,
            collect_details=details_map,
        )
        if args.enrich_ai:
            apply_ai_enrichment(client, records, details_map, limit=max(0, args.enrich_limit))
        details_list = [pair[0] for pair in details_map.values()]
        summary = sync_records(
            client,
            records,
            as_of,
            mark_missing_vanished=True,
            seen_failed_slugs=failed_slugs,
            details=details_list,
        )
        log(
            f"crawl sync ok: upserted={summary['upserted']} "
            f"details={summary['details_upserted']} "
            f"active={summary['active']} vanished={summary['vanished']}"
        )
        return 0
    finally:
        if isinstance(client, SqliteClient):
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
