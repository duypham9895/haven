# -*- coding: utf-8 -*-
"""Cloud Gemini Interactions API enricher with OpenAI Responses API fallback (`store=False`)."""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import classify

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OPENAI_MODEL = "gpt-4.1-mini"
OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"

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
            "description": "Tóm tắt 2-3 câu khách quan, mộc mạc, nêu rõ nhân thân, sinh kế, biến cố và nhu cầu (tối đa 340 ký tự). Tránh khuôn sáo ('hoàn cảnh đặc biệt khó khăn', 'rất hiểu chuyện'), không ghi tên chủ TK hay STK.",
        },
        "story_points": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 2,
            "maxItems": 4,
            "description": "3-4 gạch đầu dòng súc tích, không lặp lại nguyên câu của summary, theo 4 khía cạnh: (1) Nhân thân & học vấn, (2) Sinh kế người chăm sóc, (3) Sức khỏe & chỗ ở, (4) Nhu cầu & ước mơ.",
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


def _build_openai_strict_schema() -> dict[str, Any]:
    props = copy.deepcopy(ENRICH_JSON_SCHEMA["properties"])
    if isinstance(props.get("story_points"), dict):
        props["story_points"].pop("minItems", None)
        props["story_points"].pop("maxItems", None)
    return {
        "type": "object",
        "properties": props,
        "required": list(props.keys()),
        "additionalProperties": False,
    }


_OPENAI_STRICT_SCHEMA: dict[str, Any] = _build_openai_strict_schema()

SYSTEM_INSTRUCTION = (
    "Bạn là biên tập viên tóm tắt hồ sơ nhân đạo bằng tiếng Việt tự nhiên, trực diện, có dấu chuẩn xác. "
    "Từ văn bản hoàn cảnh đã lọc thông tin ngân hàng, hãy trích xuất JSON cấu trúc theo đúng schema.\n"
    "Quy tắc văn phong & riêng tư bắt buộc:\n"
    "1. KHÔNG nhắc số tài khoản, tên ngân hàng, số điện thoại hay tên chủ tài khoản.\n"
    "2. KHÔNG chép nguyên văn cả bài; dùng câu ngắn rõ chủ ngữ-vị ngữ, giữ đúng con số thực tế (tuổi, thu nhập, chi phí), tránh từ sáo rỗng ('hoàn cảnh đặc biệt khó khăn', 'vượt lên số phận', 'rất hiểu chuyện').\n"
    "3. Địa chỉ chỉ lấy cấp Xã/Phường, Quận/Huyện, Tỉnh/Thành phố; loại bỏ số nhà, thôn, xóm, ấp, tổ dân phố.\n"
    "4. Đánh giá priority đủ dải 1-5: 5=bệnh nặng/đột biến nguy kịch/mồ côi không nơi nương tựa; 4=khó khăn nặng đa tầng; "
    "3=khó khăn trung bình nhưng có điểm tựa một phần; 2=nhu cầu học tập/sinh kế nhẹ hơn; 1=tạm ổn hơn mức chung."
)


class _HttpStatusError(RuntimeError):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"HTTP_{status_code}")
        self.status_code = status_code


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


def _extract_openai_text(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    outputs = payload.get("output")
    if isinstance(outputs, list):
        parts: list[str] = []
        for item in outputs:
            if not isinstance(item, dict):
                continue
            for block in item.get("content") or []:
                if (
                    isinstance(block, dict)
                    and block.get("type") in ("output_text", "text")
                    and isinstance(block.get("text"), str)
                    and block["text"].strip()
                ):
                    parts.append(block["text"])
        if parts:
            return "\n".join(parts)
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
    """Stateless Gemini primary -> OpenAI Responses fallback (`store=False`) with strict scrubbing."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        client_fn: Callable[[str, dict[str, Any]], str] | None = None,
        min_interval_sec: float = 0.25,
        openai_api_key: str | None = None,
        openai_model: str | None = None,
        openai_client_fn: Callable[[str, dict[str, Any]], str] | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")).strip()
        self.model = (model or os.environ.get("GEMINI_MODEL", "")).strip() or DEFAULT_MODEL
        self.openai_api_key = (
            openai_api_key
            if openai_api_key is not None
            else (os.environ.get("OPEN_AI_API") or os.environ.get("OPENAI_API_KEY") or "")
        ).strip()
        self.openai_model = (openai_model or os.environ.get("OPENAI_MODEL", "")).strip() or DEFAULT_OPENAI_MODEL
        self._client_fn = client_fn
        self._openai_client_fn = openai_client_fn
        self._sdk_client: Any = None
        self.min_interval_sec = max(0.0, min_interval_sec)
        self._last_call = 0.0
        self._gemini_disabled = False
        self._openai_disabled = False

    def has_gemini(self) -> bool:
        return not self._gemini_disabled and (self._client_fn is not None or bool(self.api_key))

    def has_openai(self) -> bool:
        return not self._openai_disabled and (self._openai_client_fn is not None or bool(self.openai_api_key))

    def available(self) -> bool:
        return self.has_gemini() or self.has_openai()

    def _pace(self) -> None:
        elapsed = time.monotonic() - self._last_call
        if self.min_interval_sec > 0 and elapsed < self.min_interval_sec:
            time.sleep(self.min_interval_sec - elapsed)
        self._last_call = time.monotonic()

    def _call_sdk(self, prompt_text: str, schema: dict[str, Any]) -> str:
        if self._client_fn is not None:
            return self._client_fn(prompt_text, schema)
        if not self.api_key:
            raise RuntimeError("Gemini API configuration is missing.")
        from google import genai  # lazy import so rule-only or OpenAI-only sync works without SDK

        if self._sdk_client is None:
            self._sdk_client = genai.Client(api_key=self.api_key)

        last_err: Exception | None = None
        for attempt in range(3):
            self._pace()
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

    def _call_openai(self, prompt_text: str, schema: dict[str, Any]) -> str:
        if self._openai_client_fn is not None:
            return self._openai_client_fn(prompt_text, schema)
        if not self.openai_api_key:
            raise RuntimeError("OpenAI API configuration is missing.")

        payload = json.dumps(
            {
                "model": self.openai_model,
                "instructions": SYSTEM_INSTRUCTION,
                "input": prompt_text,
                "store": False,
                "text": {
                    "format": {
                        "type": "json_schema",
                        "name": "case_enrichment",
                        "strict": True,
                        "schema": schema,
                    }
                },
            },
            ensure_ascii=False,
        ).encode("utf-8")

        last_err: Exception | None = None
        for attempt in range(3):
            self._pace()
            req = urllib.request.Request(
                OPENAI_RESPONSES_URL,
                data=payload,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self.openai_api_key}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    parsed = json.loads(resp.read().decode("utf-8"))
                text = _extract_openai_text(parsed)
                if not text:
                    raise RuntimeError("Empty output from OpenAI Responses API")
                return text
            except urllib.error.HTTPError as exc:
                if exc.code in (400, 401, 403, 404):
                    raise _HttpStatusError(exc.code) from None
                last_err = _HttpStatusError(exc.code)
                if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < 3:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    wait = int(retry_after) if (retry_after and retry_after.isdigit()) else int(1.5 * (2**attempt))
                    time.sleep(min(max(wait, 1), 15))
                    continue
                raise last_err from None
            except Exception as exc:
                last_err = exc
                if attempt + 1 < 3:
                    time.sleep(1.5 * (2**attempt))
                    continue
                raise
        assert last_err is not None
        raise last_err

    def _validate_and_scrub(self, parsed: object) -> dict[str, Any] | None:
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

    def _try_provider(self, provider: str, prompt: str) -> dict[str, Any] | None:
        try:
            raw_out = (
                self._call_sdk(prompt, ENRICH_JSON_SCHEMA)
                if provider == "gemini"
                else self._call_openai(prompt, _OPENAI_STRICT_SCHEMA)
            )
        except Exception as exc:
            code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
            label = f"{type(exc).__name__}:{code}" if code is not None else type(exc).__name__
            print(f"[enrich_cloud] warn: {provider} failed ({label})", file=sys.stderr)
            if provider == "gemini":
                self._gemini_disabled = True
            elif code in (401, 403, 429):
                self._openai_disabled = True
            return None

        try:
            parsed = json.loads(_strip_json_fences(raw_out))
        except Exception as exc:
            print(f"[enrich_cloud] warn: {provider} invalid json ({type(exc).__name__})", file=sys.stderr)
            return None

        result = self._validate_and_scrub(parsed)
        if result is None:
            print(f"[enrich_cloud] warn: {provider} schema mismatch", file=sys.stderr)
        return result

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
        """Try Gemini first and automatically fall back to OpenAI on failure/quota/invalid output."""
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

        if self.has_gemini():
            res = self._try_provider("gemini", prompt)
            if res is not None:
                return res
        if self.has_openai():
            return self._try_provider("openai", prompt)
        return None


CloudEnricher = GeminiEnricher

_SMOKE_SAMPLE: dict[str, Any] = {
    "name": "Em Linh Đan (mẫu kiểm thử)",
    "episode": 214,
    "published_date": "2026-11-27",
    "province_hint": "Phú Thọ",
    "group_hint": "Nghèo khó",
    "holder_relation_hint": "Cha",
    "story": (
        "Em sinh năm 2014, đang học lớp 7 tại xã Cao Phong, tỉnh Phú Thọ, sống cùng bố bị dị tật tay chân "
        "sau nhiều tai nạn và em nhỏ 5 tuổi; mẹ phải đi làm phụ hồ xa nhà. Bà nội gần 65 tuổi mang khối bướu lớn "
        "trên mặt vẫn đi bán rau củ kiếm 20-30 nghìn đồng mỗi ngày. Bản thân em bị thoát vị bẹn chưa có tiền mổ, "
        "nhà chưa có nhà tắm và nhà vệ sinh, em ước mơ học giỏi để sau này làm bác sĩ."
    ),
}


def _assert_smoke_result(label: str, res: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(res, dict):
        raise AssertionError(f"{label}: returned None")
    points = res.get("story_points")
    if not isinstance(points, list) or len(points) < 2:
        raise AssertionError(f"{label}: expected >=2 story_points, got {points!r}")
    prio = res.get("priority")
    if not isinstance(prio, int) or not (1 <= prio <= 5):
        raise AssertionError(f"{label}: invalid priority {prio!r}")
    if not res.get("summary") or not res.get("priority_reason"):
        raise AssertionError(f"{label}: missing summary or priority_reason")
    if not res.get("coarsened_address"):
        raise AssertionError(f"{label}: missing coarsened_address")
    return res


def run_smoke_test(
    gemini_enricher: GeminiEnricher | None = None,
    openai_enricher: GeminiEnricher | None = None,
    fallback_enricher: GeminiEnricher | None = None,
) -> int:
    """Verify Gemini live, OpenAI live, and automatic 429 fallback on one sanitized case sample."""

    def _raise_429(_prompt: str, _schema: dict[str, Any]) -> str:
        raise _HttpStatusError(429)

    gem = gemini_enricher or GeminiEnricher(openai_api_key="", min_interval_sec=0.0)
    oai = openai_enricher or GeminiEnricher(api_key="", min_interval_sec=0.0)
    fb = fallback_enricher or GeminiEnricher(
        api_key="forced-429-test",
        client_fn=_raise_429,
        openai_api_key=oai.openai_api_key,
        openai_model=oai.openai_model,
        openai_client_fn=oai._openai_client_fn,
        min_interval_sec=0.0,
    )

    checks = [
        ("gemini_live", gem, gem.model),
        ("openai_live", oai, oai.openai_model),
        ("gemini_429_fallback_to_openai", fb, f"{fb.model}->{fb.openai_model}"),
    ]

    failures: list[str] = []
    for label, runner, model_label in checks:
        t0 = time.monotonic()
        try:
            if not runner.available():
                raise AssertionError(f"{label}: provider not configured")
            res = _assert_smoke_result(label, runner.enrich_case(**_SMOKE_SAMPLE))
            ms = round((time.monotonic() - t0) * 1000)
            print(
                json.dumps(
                    {
                        "check": label,
                        "status": "ok",
                        "model": model_label,
                        "elapsed_ms": ms,
                        "result": res,
                    },
                    ensure_ascii=False,
                )
            )
        except Exception as exc:
            ms = round((time.monotonic() - t0) * 1000)
            failures.append(f"{label}: {exc}")
            print(
                json.dumps(
                    {
                        "check": label,
                        "status": "fail",
                        "model": model_label,
                        "elapsed_ms": ms,
                        "error": str(exc),
                    },
                    ensure_ascii=False,
                )
            )
    return 0 if not failures else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cloud AI enricher utilities")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Verify live Gemini, OpenAI, and 429 fallback on one synthetic case without writing to D1",
    )
    args = parser.parse_args(argv)
    if args.smoke_test:
        return run_smoke_test()
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
