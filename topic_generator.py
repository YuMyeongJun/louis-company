"""인스타 릴스 떡상 주제 추천 엔진 (Claude Haiku · 1회 호출)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime

import anthropic
from dotenv import load_dotenv

from agents import CLAUDE_MODEL

load_dotenv()

TOPIC_MAX_TOKENS = 1200

TOPIC_SYSTEM_PROMPT = """당신은 인스타그램 릴스 알고리즘·수익화 전문 기획자다.
2024~2026 릴스에서 조회수·저장·공유가 높은 '치트키 포맷'만 활용해 한국어 주제 5개를 제안한다.

[치트키 포맷 예시 — 반드시 섞어서 사용]
- "~하는 방법 TOP 3" 리스트형
- "모르면 손해 보는 ~ 비밀" 정보격차형
- "직장인/대학생 필수 ~ 꿀팁" 타깃 고정형
- "99%가 틀리는 ~ 상식" 반전형
- "POV: ~한 사람의 하루" 공감 스토리형
- "~ vs ~ 비교" 대비형
- "30초 만에 끝내는 ~" 속도형
- "이거 하나로 ~ 바뀜" 결과 증명형

[출력 규칙]
- 인사·설명 금지. 아래 마크다운만 출력.
- 정확히 5개. 제목은 클릭하고 싶게 자극적이고 구체적으로.

# TOPIC_1
title:
format:
hook_angle:
revenue_tip:

# TOPIC_2
title:
format:
hook_angle:
revenue_tip:

# TOPIC_3
title:
format:
hook_angle:
revenue_tip:

# TOPIC_4
title:
format:
hook_angle:
revenue_tip:

# TOPIC_5
title:
format:
hook_angle:
revenue_tip:"""


@dataclass
class TopicIdea:
    """추천 릴스 주제 1건."""

    title: str
    format_type: str
    hook_angle: str
    revenue_tip: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "title": self.title,
            "format_type": self.format_type,
            "hook_angle": self.hook_angle,
            "revenue_tip": self.revenue_tip,
        }


def _section(text: str, header: str) -> str:
    pattern = rf"^#\s*{re.escape(header)}\s*$"
    match = re.search(pattern, text, flags=re.MULTILINE | re.IGNORECASE)
    if not match:
        return ""
    start = match.end()
    rest = text[start:]
    next_header = re.search(r"^#\s+TOPIC_\d+", rest, flags=re.MULTILINE | re.IGNORECASE)
    body = rest[: next_header.start()] if next_header else rest
    return body.strip()


def _field(block: str, name: str) -> str:
    m = re.search(rf"^{name}:\s*(.+)$", block, flags=re.MULTILINE | re.IGNORECASE)
    return m.group(1).strip() if m else ""


def parse_topic_ideas(raw: str) -> list[TopicIdea]:
    ideas: list[TopicIdea] = []
    for i in range(1, 6):
        block = _section(raw, f"TOPIC_{i}")
        if not block:
            continue
        title = _field(block, "title")
        if title:
            ideas.append(
                TopicIdea(
                    title=title,
                    format_type=_field(block, "format"),
                    hook_angle=_field(block, "hook_angle"),
                    revenue_tip=_field(block, "revenue_tip"),
                )
            )
    return ideas


def generate_topic_ideas(
    api_key: str | None = None,
    niche: str = "",
) -> list[TopicIdea]:
    """
    Claude Haiku로 릴스 주제 5개 생성.
    niche: 선택적 타깃/카테고리 힌트 (예: 재테크, 뷰티)
    """
    key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
    if not key or key == "your_api_key_here":
        raise ValueError("ANTHROPIC_API_KEY가 필요합니다.")

    user_parts = ["오늘 업로드용으로 조회수·저장률이 높을 릴스 주제 5개를 생성하라."]
    if niche.strip():
        user_parts.append(f"카테고리/타깃 힌트: {niche.strip()}")

    client = anthropic.Anthropic(api_key=key)
    message = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=TOPIC_MAX_TOKENS,
        system=TOPIC_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": "\n".join(user_parts)}],
        temperature=0.85,
    )
    blocks = [b.text for b in message.content if b.type == "text"]
    if not blocks:
        raise RuntimeError("주제 추천 응답이 비어 있습니다.")

    ideas = parse_topic_ideas("\n".join(blocks).strip())
    if len(ideas) < 3:
        raise RuntimeError("주제 파싱에 실패했습니다. 다시 시도해 주세요.")
    return ideas[:5]


def format_topics_for_display(ideas: list[TopicIdea]) -> str:
    """UI·텔레그램용 가독성 포맷."""
    today = datetime.now().strftime("%Y-%m-%d")
    lines = [
        f"🎲 Louis Reels — AI 추천 주제 ({today})",
        "━━━━━━━━━━━━━━━━━━━━",
        "",
    ]
    for i, idea in enumerate(ideas, start=1):
        lines.extend(
            [
                f"{i}. {idea.title}",
                f"   📐 포맷: {idea.format_type}",
                f"   🔥 후킹: {idea.hook_angle}",
            ]
        )
        if idea.revenue_tip:
            lines.append(f"   💰 수익팁: {idea.revenue_tip}")
        lines.append("")
    lines.extend(
        [
            "━━━━━━━━━━━━━━━━━━━━",
            "👆 마음에 드는 번호를 앱에서 선택 → 릴스 생성",
        ]
    )
    return "\n".join(lines)
