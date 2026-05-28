"""
텔레그램 자동 발송 스킬 — 인스타 Graph API 없이 폰으로 릴스 패키지 배달.

[무료 텔레그램 봇 연동 가이드]

1) BotFather에서 봇 만들기
   - 텔레그램에서 @BotFather 검색 → /newbot
   - 봇 이름·username 입력 후 발급되는 **Bot Token** 복사 (예: 123456:ABC-DEF...)

2) Chat ID 확인 (내 폰으로 받기)
   - 만든 봇과 1:1 대화 시작 → 아무 메시지나 전송 (예: /start)
   - 브라우저에서 열기:
     https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates
   - 응답 JSON의 message.chat.id 값이 **Chat ID** (개인 채팅은 양수)

3) 채널로 받고 싶다면
   - 채널 생성 → 봇을 관리자로 추가
   - 채널에 메시지 1개 게시 후 getUpdates에서 chat.id 확인 (채널은 -100... 형태)

4) .env 또는 Streamlit 사이드바에 입력
   TELEGRAM_BOT_TOKEN=...
   TELEGRAM_CHAT_ID=...

5) 앱에서 [내 폰(텔레그램)으로 최종 전송] 버튼 클릭 → 폰 알림 확인 → 인스타에 복붙
"""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

load_dotenv()

TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}/{method}"
MAX_MESSAGE_LEN = 4090
IMAGE_CACHE_DIR = Path(__file__).resolve().parent / "outputs" / "telegram_cache"

TELEGRAM_SETUP_GUIDE = """
### 텔레그램 봇 무료 발급 · 폰 연동 (5분)

1. **봇 만들기** — 텔레그램에서 `@BotFather` → `/newbot` → 안내에 따라 이름 설정 → **Bot Token** 저장
2. **대화 시작** — 내가 만든 봇 검색 → **시작(Start)** 또는 `/start` 메시지 전송
3. **Chat ID 확인** — 브라우저 주소창에 입력 (토큰 교체):
   `https://api.telegram.org/bot<봇토큰>/getUpdates`
   → `"chat":{"id": 123456789}` 숫자가 Chat ID
4. **앱에 입력** — 사이드바 또는 `.env`에 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` 저장
5. **전송 테스트** — 콘텐츠 생성 후 **[내 폰(텔레그램)으로 최종 전송]** 클릭

채널 사용 시: 채널에 봇을 **관리자**로 추가한 뒤, 채널에 글 1개 올리고 `getUpdates`에서 `id`(보통 `-100...`) 확인.
""".strip()


def get_telegram_config_from_env() -> tuple[str, str]:
    return (
        os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        os.getenv("TELEGRAM_CHAT_ID", "").strip(),
    )


def extract_package(result: dict[str, Any]) -> dict[str, Any]:
    """파이프라인 결과에서 인스타 업로드용 핵심 필드 추출."""
    pm = result.get("pm", {})
    pkg = pm.get("final_package", {})
    planner = result.get("planner", {})
    designer = result.get("designer", {})

    hook = pkg.get("hook") or planner.get("hook", "")
    script = pkg.get("script") or planner.get("script", "")
    caption = pkg.get("caption") or planner.get("caption", "")
    hashtags = pkg.get("hashtags") or planner.get("hashtags", [])
    cta = planner.get("cta", "")
    scenes = pkg.get("image_prompts") or designer.get("scenes", [])
    topic = result.get("topic", "")

    return {
        "topic": topic,
        "hook": hook,
        "script": script,
        "caption": caption,
        "hashtags": hashtags,
        "cta": cta,
        "scenes": scenes,
        "pm_status": pm.get("status", ""),
        "pm_score": pm.get("quality_score", ""),
    }


def format_instagram_copy_text(pkg: dict[str, Any]) -> str:
    """
    텔레그램·인스타 복붙용 포맷.
    섹션별 구분선으로 폰에서 길게 눌러 부분 복사하기 쉽게 구성.
    """
    hashtag_line = " ".join(pkg.get("hashtags", []))
    lines = [
        "📱 INSTA REELS — 원클릭 복붙 패키지",
        "━━━━━━━━━━━━━━━━━━━━",
        f"📌 주제: {pkg.get('topic', '')}",
        "",
        "🎬 [3초 후킹] ← 릴스 첫 멘트",
        "────────────────",
        pkg.get("hook", ""),
        "",
        "📝 [대본 전체]",
        "────────────────",
        pkg.get("script", ""),
        "",
        "✍️ [캡션] ← 게시물 본문에 붙여넣기",
        "────────────────",
        pkg.get("caption", ""),
    ]

    if pkg.get("cta"):
        lines.extend(["", "👉 [CTA]", "────────────────", pkg["cta"]])

    lines.extend(
        [
            "",
            "#️⃣ [해시태그] ← 한 번에 복사",
            "────────────────",
            hashtag_line,
            "",
            "🖼 [이미지 프롬프트 — Midjourney/SD]",
            "━━━━━━━━━━━━━━━━━━━━",
        ]
    )

    for scene in pkg.get("scenes", []):
        n = scene.get("scene_number", "?")
        desc = scene.get("description_ko", "")
        prompt = scene.get("prompt_en", "")
        neg = scene.get("negative_prompt", "")
        lines.append(f"▶ Scene {n}")
        if desc:
            lines.append(f"  설명: {desc}")
        lines.append(f"  Prompt: {prompt}")
        if neg:
            lines.append(f"  Negative: {neg}")
        lines.append("")

    lines.extend(
        [
            "━━━━━━━━━━━━━━━━━━━━",
            "✅ 인스타 업로드 순서: 후킹 촬영 → 대본 참고 → 캡션+해시태그 붙여넣기",
        ]
    )
    return "\n".join(lines)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf" if bold else "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _draw_vertical_gradient(img: Image.Image, top: tuple[int, ...], bottom: tuple[int, ...]) -> None:
    draw = ImageDraw.Draw(img)
    w, h = img.size
    for y in range(h):
        ratio = y / max(h - 1, 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
        draw.line([(0, y), (w, y)], fill=color)


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.replace("\n", " ").split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        test = f"{current} {word}"
        if draw.textlength(test, font=font) <= max_width:
            current = test
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def create_subtitle_card(
    title: str,
    body: str = "",
    footer: str = "",
    size: tuple[int, int] = (1080, 1920),
) -> bytes:
    """9:16 자막 합성 이미지 생성 (JPEG bytes)."""
    img = Image.new("RGB", size, (30, 30, 46))
    _draw_vertical_gradient(img, (45, 45, 80), (20, 20, 35))
    draw = ImageDraw.Draw(img)
    w, h = size

    title_font = _load_font(72, bold=True)
    body_font = _load_font(48)
    footer_font = _load_font(36)

    margin = 80
    y = 200

    for line in _wrap_text(draw, title, title_font, w - margin * 2):
        draw.text((margin, y), line, fill=(255, 220, 120), font=title_font)
        y += 90

    if body:
        y += 40
        for paragraph in body.split("\n"):
            for line in _wrap_text(draw, paragraph, body_font, w - margin * 2):
                draw.text((margin, y), line, fill=(230, 230, 240), font=body_font)
                y += 64
            y += 20

    if footer:
        draw.text((margin, h - 120), footer[:80], fill=(160, 160, 180), font=footer_font)

    draw.rectangle([(margin - 10, 180), (w - margin + 10, y + 20)], outline=(255, 220, 120), width=2)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def generate_preview_images(pkg: dict[str, Any]) -> list[tuple[str, bytes]]:
    """후킹 카드 + 장면별 미리보기 이미지 생성."""
    images: list[tuple[str, bytes]] = []

    hook = pkg.get("hook", "릴스 후킹")
    topic = pkg.get("topic", "")[:40]
    hook_bytes = create_subtitle_card(
        title=hook,
        body="",
        footer=f"Louis Reels · {topic}",
    )
    images.append(("01_hook.jpg", hook_bytes))

    script_preview = pkg.get("script", "")[:200]
    if script_preview:
        script_bytes = create_subtitle_card(
            title="대본 미리보기",
            body=script_preview + ("..." if len(pkg.get("script", "")) > 200 else ""),
            footer="스크립트 참고용",
        )
        images.append(("02_script.jpg", script_bytes))

    for scene in pkg.get("scenes", [])[:3]:
        n = scene.get("scene_number", 0)
        desc = scene.get("description_ko") or scene.get("prompt_en", "")[:120]
        prompt_short = (scene.get("prompt_en", "") or "")[:100]
        scene_bytes = create_subtitle_card(
            title=f"Scene {n}",
            body=desc or prompt_short,
            footer=(scene.get("prompt_en", "") or "")[:60],
        )
        images.append((f"03_scene_{n}.jpg", scene_bytes))

    return images


class TelegramUploadSkill:
    """텔레그램 Bot API로 릴스 패키지 무선 배달."""

    def __init__(self, bot_token: str, chat_id: str) -> None:
        self.bot_token = bot_token.strip()
        self.chat_id = chat_id.strip()
        if not self.bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN이 비어 있습니다.")
        if not self.chat_id:
            raise ValueError("TELEGRAM_CHAT_ID가 비어 있습니다.")

    def _api_url(self, method: str) -> str:
        return TELEGRAM_API_BASE.format(token=self.bot_token, method=method)

    def _post(self, method: str, data: dict | None = None, files: dict | None = None) -> dict:
        resp = requests.post(self._api_url(method), data=data, files=files, timeout=60)
        resp.raise_for_status()
        payload = resp.json()
        if not payload.get("ok"):
            raise RuntimeError(payload.get("description", "Telegram API 오류"))
        return payload

    def send_text(self, text: str, parse_mode: str | None = None) -> int:
        """긴 텍스트는 자동 분할 전송. 전송된 메시지 수 반환."""
        chunks = _split_message(text)
        sent = 0
        for chunk in chunks:
            data: dict[str, Any] = {"chat_id": self.chat_id, "text": chunk}
            if parse_mode:
                data["parse_mode"] = parse_mode
            self._post("sendMessage", data=data)
            sent += 1
        return sent

    def send_photo(self, image_bytes: bytes, caption: str = "", filename: str = "card.jpg") -> None:
        data = {"chat_id": self.chat_id}
        if caption:
            data["caption"] = caption[:1024]
        files = {"photo": (filename, image_bytes, "image/jpeg")}
        self._post("sendPhoto", data=data, files=files)

    def deliver(
        self,
        result: dict[str, Any],
        include_images: bool = True,
    ) -> dict[str, Any]:
        """
        최종 패키지를 텔레그램으로 배달.
        Returns: {text_messages, images_sent, success}
        """
        pkg = extract_package(result)
        copy_text = format_instagram_copy_text(pkg)
        skill = self

        text_count = skill.send_text(
            "🚀 Louis Reels — 인스타 업로드 패키지 도착!\n아래 메시지를 길게 눌러 복사하세요.\n"
        )
        text_count += skill.send_text(copy_text)

        images_sent = 0
        if include_images:
            for filename, img_bytes in generate_preview_images(pkg):
                cap = filename.replace("_", " ").replace(".jpg", "")
                skill.send_photo(img_bytes, caption=cap, filename=filename)
                images_sent += 1

        hashtag_line = " ".join(pkg.get("hashtags", []))
        if hashtag_line:
            skill.send_text(f"📋 [해시태그만 복사]\n{hashtag_line}")

        return {
            "success": True,
            "text_messages": text_count + (1 if hashtag_line else 0),
            "images_sent": images_sent,
        }


def _split_message(text: str, limit: int = MAX_MESSAGE_LEN) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        split_at = text.rfind("\n", 0, limit)
        if split_at < limit // 2:
            split_at = limit
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")
    return chunks


def send_to_telegram(
    result: dict[str, Any],
    bot_token: str | None = None,
    chat_id: str | None = None,
    include_images: bool = True,
) -> dict[str, Any]:
    """환경변수 또는 인자로 텔레그램 발송 (앱/CLI 공용)."""
    token = (bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
    cid = (chat_id or os.getenv("TELEGRAM_CHAT_ID", "")).strip()
    skill = TelegramUploadSkill(token, cid)
    return skill.deliver(result, include_images=include_images)


def send_topic_ideas_to_telegram(
    formatted_text: str,
    bot_token: str | None = None,
    chat_id: str | None = None,
) -> dict[str, Any]:
    """추천 주제 리스트만 텔레그램으로 발송 (아침 아이디어 브리핑용)."""
    token = (bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
    cid = (chat_id or os.getenv("TELEGRAM_CHAT_ID", "")).strip()
    skill = TelegramUploadSkill(token, cid)
    count = skill.send_text("☀️ 오늘의 릴스 주제 브리핑이 도착했습니다!")
    count += skill.send_text(formatted_text)
    return {"success": True, "text_messages": count}
