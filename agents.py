"""Claude 단일 패스(Single-pass) 멀티 에이전트 파이프라인."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any

import anthropic
from dotenv import load_dotenv

load_dotenv()

# 가성비 최적 모델 고정
CLAUDE_MODEL = "claude-haiku-4-5-20251001"
DEFAULT_MAX_TOKENS = 4096


@dataclass(frozen=True)
class AgentPersona:
    """에이전트 역할·페르소나 (문서·UI 표시용)."""

    name: str
    role: str
    goal: str


PLANNER_PERSONA = AgentPersona(
    name="기획자",
    role="인스타그램 숏폼 콘텐츠 기획",
    goal="알고리즘 최적화 3초 후킹 대본·해시태그",
)

DESIGNER_PERSONA = AgentPersona(
    name="디자이너",
    role="비주얼 프롬프트 엔지니어",
    goal="Midjourney/Stable Diffusion 영문 이미지 프롬프트",
)

PM_PERSONA = AgentPersona(
    name="PM",
    role="품질 검수·최종 패키징",
    goal="산출물 검수 및 납품 데이터 정리",
)

# 통합 System Prompt: 1회 호출로 3단계 수행
UNIFIED_SYSTEM_PROMPT = """당신은 인스타그램 릴스 제작 가상 회사다. 내부적으로만 다음 순서로 작업한다:
1) 기획자: 주제→3초 후킹·15~30초 한국어 대본·캡션·해시태그 10~15개·CTA
2) 디자이너: 대본 기반 장면 3~5개, 각각 영문 prompt_en·negative_prompt·9:16
3) PM: 후킹·대본·태그·프롬프트 일관성 검수, status(approved|needs_revision), quality_score(0-100), 최종본 정리

[출력 규칙 — 반드시 준수]
- 인사·설명·미사여구·서두 금지. 아래 마크다운 템플릿만 출력.
- 섹션 제목(# HOOK 등)은 그대로 유지. 내용만 채운다.
- 빈 섹션 금지.

# HOOK

# SCRIPT

# CAPTION

# HASHTAGS

# CTA

# VISUAL_CONCEPT

# STYLE_NOTES

# SCENE_1
description_ko:
prompt_en:
negative_prompt:

# SCENE_2
description_ko:
prompt_en:
negative_prompt:

# SCENE_3
description_ko:
prompt_en:
negative_prompt:

# PM_STATUS

# PM_SCORE

# PM_REVIEW

# PM_ISSUES
- 

# PM_RECOMMENDATIONS
- 

# FINAL_HOOK

# FINAL_SCRIPT

# FINAL_CAPTION

# FINAL_HASHTAGS

# FINAL_SCENES
scene_1_prompt:
scene_1_negative:
scene_2_prompt:
scene_2_negative:
scene_3_prompt:
scene_3_negative:"""


@dataclass
class PipelineResult:
    """단일 패스 파이프라인 결과."""

    topic: str
    raw_markdown: str
    planner: dict[str, Any] = field(default_factory=dict)
    designer: dict[str, Any] = field(default_factory=dict)
    pm: dict[str, Any] = field(default_factory=dict)


class ClaudeClient:
    """Anthropic Claude API 클라이언트."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = CLAUDE_MODEL,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> None:
        key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        if not key or key in ("your_api_key_here", ""):
            raise ValueError(
                "ANTHROPIC_API_KEY가 없습니다. .env에 키를 넣거나 UI/CLI에서 입력하세요."
            )
        self.client = anthropic.Anthropic(api_key=key)
        self.model = model
        self.max_tokens = max_tokens

    def generate(self, topic: str) -> str:
        user_prompt = f"주제: {topic}\n위 주제로 릴스 숏폼 패키지를 생성하라."
        message = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=UNIFIED_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
            temperature=0.6,
        )
        blocks = [block.text for block in message.content if block.type == "text"]
        if not blocks:
            raise RuntimeError("Claude 응답에 텍스트가 없습니다.")
        return "\n".join(blocks).strip()


def _section(text: str, header: str) -> str:
    """# HEADER 와 다음 # HEADER 사이 본문 추출."""
    pattern = rf"^#\s*{re.escape(header)}\s*$"
    match = re.search(pattern, text, flags=re.MULTILINE | re.IGNORECASE)
    if not match:
        return ""
    start = match.end()
    rest = text[start:]
    next_header = re.search(r"^#\s+[A-Z0-9_]+", rest, flags=re.MULTILINE)
    body = rest[: next_header.start()] if next_header else rest
    return body.strip()


def _parse_scene_block(block: str, scene_number: int) -> dict[str, str]:
    def field(name: str) -> str:
        m = re.search(rf"^{name}:\s*(.*)$", block, flags=re.MULTILINE | re.IGNORECASE)
        return m.group(1).strip() if m else ""

    return {
        "scene_number": scene_number,
        "description_ko": field("description_ko"),
        "prompt_en": field("prompt_en"),
        "negative_prompt": field("negative_prompt"),
        "aspect_ratio": "9:16",
    }


def _parse_list_section(text: str) -> list[str]:
    items = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("- "):
            val = line[2:].strip()
            if val:
                items.append(val)
    if not items and text.strip():
        # 해시태그 한 줄 나열
        items = [t.strip() for t in re.split(r"[\s,]+", text.strip()) if t.strip()]
    return items


def parse_unified_markdown(raw: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """통합 마크다운 응답 → storage 호환 planner/designer/pm dict."""
    hook = _section(raw, "HOOK")
    script = _section(raw, "SCRIPT")
    caption = _section(raw, "CAPTION")
    hashtags_raw = _section(raw, "HASHTAGS")
    cta = _section(raw, "CTA")
    visual_concept = _section(raw, "VISUAL_CONCEPT")
    style_notes = _section(raw, "STYLE_NOTES")

    hashtags = _parse_list_section(hashtags_raw)
    if hashtags and not hashtags[0].startswith("#"):
        hashtags = [f"#{t.lstrip('#')}" for t in hashtags]

    scenes: list[dict[str, Any]] = []
    for i in range(1, 6):
        block = _section(raw, f"SCENE_{i}")
        if block:
            scenes.append(_parse_scene_block(block, i))

    final_hook = _section(raw, "FINAL_HOOK") or hook
    final_script = _section(raw, "FINAL_SCRIPT") or script
    final_caption = _section(raw, "FINAL_CAPTION") or caption
    final_hashtags_raw = _section(raw, "FINAL_HASHTAGS") or hashtags_raw
    final_hashtags = _parse_list_section(final_hashtags_raw)
    if final_hashtags and not final_hashtags[0].startswith("#"):
        final_hashtags = [f"#{t.lstrip('#')}" for t in final_hashtags]

    final_scenes_block = _section(raw, "FINAL_SCENES")
    image_prompts: list[dict[str, Any]] = []
    if final_scenes_block:
        for i in range(1, 6):
            prompt = re.search(rf"scene_{i}_prompt:\s*(.+)", final_scenes_block, re.I)
            negative = re.search(rf"scene_{i}_negative:\s*(.+)", final_scenes_block, re.I)
            if prompt:
                image_prompts.append(
                    {
                        "scene_number": i,
                        "prompt_en": prompt.group(1).strip(),
                        "negative_prompt": negative.group(1).strip() if negative else "",
                        "aspect_ratio": "9:16",
                    }
                )
    if not image_prompts:
        image_prompts = [
            {
                "scene_number": s["scene_number"],
                "prompt_en": s["prompt_en"],
                "negative_prompt": s["negative_prompt"],
                "description_ko": s.get("description_ko", ""),
                "aspect_ratio": "9:16",
            }
            for s in scenes
        ]

    pm_status = _section(raw, "PM_STATUS") or "approved"
    pm_score_raw = _section(raw, "PM_SCORE")
    try:
        pm_score = int(re.search(r"\d+", pm_score_raw).group()) if pm_score_raw else 85
    except (ValueError, AttributeError):
        pm_score = 85

    planner = {
        "hook": hook,
        "script": script,
        "caption": caption,
        "hashtags": hashtags,
        "cta": cta,
    }
    designer = {
        "visual_concept": visual_concept,
        "scenes": scenes,
        "style_notes": style_notes,
    }
    pm = {
        "status": pm_status.strip().lower(),
        "quality_score": pm_score,
        "review_summary": _section(raw, "PM_REVIEW"),
        "issues": _parse_list_section(_section(raw, "PM_ISSUES")),
        "recommendations": _parse_list_section(_section(raw, "PM_RECOMMENDATIONS")),
        "final_package": {
            "hook": final_hook,
            "script": final_script,
            "caption": final_caption,
            "hashtags": final_hashtags or hashtags,
            "image_prompts": image_prompts,
        },
    }
    return planner, designer, pm


class SinglePassPipeline:
    """기획자→디자이너→PM을 단 1회 Claude API 호출로 처리."""

    def __init__(self, api_key: str | None = None) -> None:
        self.client = ClaudeClient(api_key=api_key)

    def run(self, topic: str) -> PipelineResult:
        raw = self.client.generate(topic)
        planner, designer, pm = parse_unified_markdown(raw)
        return PipelineResult(
            topic=topic,
            raw_markdown=raw,
            planner=planner,
            designer=designer,
            pm=pm,
        )
