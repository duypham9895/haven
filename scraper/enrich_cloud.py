# -*- coding: utf-8 -*-
"""Cloud Gemini Interactions API enricher for public charity case contexts."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any, Callable

import classify

DEFAULT_MODEL = "gemini-3.5-flash-lite"

ENRICH_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "age": {
            "type": "integer",
            "description": "Tuổi hiện tại của nhân vật chính (1-25), trả 0 nếu không rõ.",
        },
        "birth_year": {
            "type": "integer",
            "description": "Năm sinh của nhân vật chính (ví dụ 2014), trả 0 nếu không rõ.",
        },
        "coarsened_address": {
            "type": "string",
            "description": "Địa bàn khái quát chỉ tới Xã/Phường, Huyện/Quận và Tỉnh/TP; KHÔNG ghi số nhà, thôn, xóm, ấp. Trả chuỗi rỗng nếu không rõ.",
        },
        "parent_status": {
            "type": "string",
            "description": "Chọn 1 trong: Mồ côi cả cha lẫn mẹ | Mồ côi cha | Mồ côi mẹ | Cha mẹ ly hôn / bỏ đi | Còn cả cha mẹ | Không rõ.",
        },
        "illness": {
            "type": "string",
            "description": "Bệnh tật hoặc thương tật đáng chú ý (mức khái quát, không mã bệnh án), trả chuỗi rỗng nếu không có.",
        },
        "need": {
            "type": "string",
            "description": "Chọn 1 nhu cầu chính: Viện phí | Học phí | Sửa nhà | Sinh hoạt phí | Vốn / trả nợ | Khác.",
        },
        "need_detail": {
            "type": "string",
            "description": "Nhu cầu hỗ trợ cụ thể ngắn gọn (ví dụ: Phẫu thuật thoát vị bẹn, Xây nhà vệ sinh), trả chuỗi rỗng nếu trùng need.",
        },
        "summary": {
            "type": "string",
            "description": "Tóm tắt 2-3 câu khách quan, giàu ngữ cảnh về nhân thân, sinh kế, biến cố và nhu cầu (tối đa 340 ký tự), không tên chủ TK hay STK.",
        },
        "story_points": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 2,
            "maxItems": 4,
            "description": "3-4 gạch đầu dòng súc tích theo 4 khía cạnh: (1) Nhân thân & học vấn, (2) Sinh kế người chăm sóc, (3) Bệnh tật & điều kiện sống, (4) Nhu cầu & ước mơ.",
        },
        "priority": {
            "type": "integer",
            "description": "Mức độ cấp thiết từ 1 (ổn định tương đối) đến 5 (nguy kịch / bệnh hiểm nghèo / nguy cơ nghỉ học ngay).",
        },
        "priority_reason": {
            "type": "string",
            "description": "1 câu ngắn giải thích lý do chấm mức độ ưu tiên này.",
        },
        "holder_relation": {
            "type": "string",
            "description": "Vai trò quan hệ của người đứng tên nhận hỗ trợ nếu có nêu (Cha, Mẹ, Bà nội, Nhân vật...), tuyệt đối KHÔNG ghi họ tên riêng.",
        },
    },
    "required": ["summary", "story_points", "priority", "priority_reason"],
    "additionalProperties": False,
}

SYSTEM_INSTRUCTION = (
    "Bạn là biên tập viên tóm tắt hồ sơ nhân đạo bằng tiếng Việt có dấu chuẩn xác. "
    "Từ văn bản hoàn cảnh đã lọc thông tin ngân hàng, hãy trích xuất JSON cấu trúc theo đúng schema.\n"
    "Quy tắc an toàn & riêng tư bắt buộc:\n"
    "1. KHÔNG nhắc số tài khoản, tên ngân hàng, số điện thoại hay tên chủ tài khoản.\n"
    "2. KHÔNG chép nguyên văn cả bài; viết lại mạch lạc, trung lập, giữ đúng con số thực tế (tuổi, thu nhập, chi phí).\n"
    "3. Địa chỉ chỉ lấy cấp Xã/Phường, Quận/Huyện, Tỉnh/Thành phố; loại bỏ số nhà, thôn, xóm, ấp, tổ dân phố.\n"
    "4. Đánh giá priority đủ dải 1-5: 5=bệnh nặng/đột biến nguy kịch/mồ côi không nơi nương tựa; 4=khó khăn nặng đa tầng; "
    "3=khó khăn trung bình nhưng có điểm tựa một phần; 2=nhu cầu học tập/sinh kế nhẹ hơn; 1=tạm ổn hơn mức chung."
)


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_interaction_text(interaction: object) -> str:
    direct = getattr(interaction, "output_text", None)
    if isinstance(direct, str) and direct.strip():
        return direct
    outputs = getattr(interaction, "outputs", None)
    if isinstance(outputs, (list, tuple)):
        parts: list[str] = []
        for item in outputs:
            txt = getattr(item, "text", None)
            if isinstance(txt, str) and txt.strip():
                parts.append(txt)
        if parts:
            return "\n".join(parts)
    if isinstance(interaction, dict):
        if isinstance(interaction.get("output_text"), str):
            return str(interaction["output_text"])
    return ""


def _parse_int_opt(val: object, low: int, high: int) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int) and low <= val <= high:
        return val
    if isinstance(val, str) and val.strip().isascii() and val.strip().isdigit():
        num = int(val.strip())
        if low <= num <= high:
            return num
    return None


class GeminiEnricher:
    """Stateless Gemini Interactions API wrapper (`store=False`) with strict output scrubbing."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        client_fn: Callable[[str, dict[str, Any]], str] | None = None,
        min_interval_sec: float = 0.25,
    ) -> None:
        self.api_key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
        self.model = (model or os.environ.get("GEMINI_MODEL", "")).strip() or DEFAULT_MODEL
        self._client_fn = client_fn
        self._sdk_client: Any = None
        self.min_interval_sec = max(0.0, min_interval_sec)
        self._last_call = 0.0

    def available(self) -> bool:
        return self._client_fn is not None or bool(self.api_key)

    def _call_sdk(self, prompt_text: str, schema: dict[str, Any]) -> str:
        if self._client_fn is not None:
            return self._client_fn(prompt_text, schema)
        if not self.api_key:
            raise RuntimeError("Gemini API configuration is missing.")
        from google import genai  # lazy import so rule-only sync works without SDK

        if self._sdk_client is None:
            self._sdk_client = genai.Client(api_key=self.api_key)

        last_err: Exception | None = None
        for attempt in range(3):
            elapsed = time.monotonic() - self._last_call
            if self.min_interval_sec > 0 and elapsed < self.min_interval_sec:
                time.sleep(self.min_interval_sec - elapsed)
            self._last_call = time.monotonic()
            try:
                interaction = self._sdk_client.interactions.create(
                    model=self.model,
                    system_instruction=SYSTEM_INSTRUCTION,
                    input=prompt_text,
                    store=False,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": schema,
                    },
                )
                text = _extract_interaction_text(interaction)
                if not text:
                    raise RuntimeError("Empty output from Gemini Interactions API")
                return text
            except (ImportError, ValueError, TypeError):
                raise
            except Exception as exc:
                code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                if code in (400, 401, 403, 404):
                    raise
                last_err = exc
                if attempt + 1 < 3:
                    time.sleep(1.5 * (2**attempt))
                    continue
                raise
        assert last_err is not None
        raise last_err

    def enrich_case(
        self,
        *,
        name: str,
        episode: int | None,
        published_date: str | None,
        story: str,
        province_hint: str | None = None,
        group_hint: str | None = None,
        holder_relation_hint: str | None = None,
    ) -> dict[str, Any] | None:
        """Analyze scrubbed case story and return validated structured fields, or None on invalid output."""
        scrubbed_story = classify.scrub_text(story, max_len=8000)
        if not scrubbed_story:
            return None

        meta_bits = [f"Tên nhân vật: {classify.scrub_text(name, max_len=100) or 'Không rõ'}"]
        if episode is not None:
            meta_bits.append(f"Tập phát sóng: {episode}")
        if published_date:
            meta_bits.append(f"Ngày đăng: {published_date}")
        if province_hint:
            meta_bits.append(f"Tỉnh/TP gợi ý: {province_hint}")
        if group_hint:
            meta_bits.append(f"Nhóm gợi ý: {group_hint}")
        if holder_relation_hint:
            meta_bits.append(f"Quan hệ người nhận (gợi ý): {holder_relation_hint}")

        prompt = "\n".join(meta_bits) + "\n\nNội dung hoàn cảnh (đã lọc dữ liệu ngân hàng):\n" + scrubbed_story

        try:
            raw_out = self._call_sdk(prompt, ENRICH_JSON_SCHEMA)
            parsed = json.loads(_strip_json_fences(raw_out))
        except Exception as exc:
            print(f"[enrich_cloud] warn: skip case ({type(exc).__name__})", file=sys.stderr)
            return None

        if not isinstance(parsed, dict):
            return None

        summary = classify.scrub_text(parsed.get("summary"), max_len=360)
        raw_points = parsed.get("story_points")
        points: list[str] = []
        if isinstance(raw_points, list):
            for item in raw_points:
                cleaned_item = classify.scrub_text(item, max_len=240)
                if cleaned_item and cleaned_item not in points:
                    points.append(cleaned_item)
                if len(points) >= 4:
                    break

        priority = _parse_int_opt(parsed.get("priority"), 1, 5)
        priority_reason = classify.scrub_text(parsed.get("priority_reason"), max_len=220)
        if not summary or len(points) < 2 or priority is None or not priority_reason:
            return None

        need, need_detail = classify.normalize_need(parsed.get("need"))
        raw_detail = classify.scrub_text(parsed.get("need_detail"), max_len=120)
        if raw_detail and (need is None or classify.strip_accents(raw_detail).lower() != classify.strip_accents(need).lower()):
            need_detail = raw_detail

        return {
            "age": _parse_int_opt(parsed.get("age"), 1, 25),
            "birth_year": _parse_int_opt(parsed.get("birth_year"), 1990, 2030),
            "coarsened_address": classify.coarsen_address(parsed.get("coarsened_address")),
            "parent_status": classify.normalize_parent_status(parsed.get("parent_status")),
            "illness": classify.scrub_text(parsed.get("illness"), max_len=200),
            "need": need,
            "need_detail": need_detail,
            "summary": summary,
            "story_points": points,
            "priority": priority,
            "priority_reason": priority_reason,
            "holder_relation": classify.normalize_holder_relation(parsed.get("holder_relation")),
            "detail_source": "ai",
        }
