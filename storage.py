"""산출물 로컬 저장 모듈."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"


def _ensure_output_dir() -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR


def _slugify(text: str, max_length: int = 40) -> str:
    slug = "".join(ch if ch.isalnum() else "-" for ch in text.strip())
    while "--" in slug:
        slug = slug.replace("--", "-")
    slug = slug.strip("-")[:max_length] or "untitled"
    return slug


def save_result(
    topic: str,
    planner_data: dict[str, Any],
    designer_data: dict[str, Any],
    pm_data: dict[str, Any],
) -> Path:
    """완성된 대본·이미지 프롬프트를 outputs/ 에 마크다운으로 저장."""
    output_dir = _ensure_output_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{_slugify(topic)}.md"
    filepath = output_dir / filename

    final_package = pm_data.get("final_package", {})
    hook = final_package.get("hook") or planner_data.get("hook", "")
    script = final_package.get("script") or planner_data.get("script", "")
    caption = final_package.get("caption") or planner_data.get("caption", "")
    hashtags = final_package.get("hashtags") or planner_data.get("hashtags", [])
    cta = planner_data.get("cta", "")

    image_prompts = final_package.get("image_prompts")
    if not image_prompts:
        image_prompts = designer_data.get("scenes", [])

    lines: list[str] = [
        f"# 인스타그램 숏폼 산출물: {topic}",
        "",
        f"- 생성 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- PM 검수 상태: {pm_data.get('status', 'unknown')}",
        f"- 품질 점수: {pm_data.get('quality_score', 'N/A')}",
        "",
        "## PM 검수 요약",
        "",
        pm_data.get("review_summary", "(요약 없음)"),
        "",
    ]

    issues = pm_data.get("issues") or []
    if issues:
        lines.extend(["### 발견 이슈", ""])
        lines.extend(f"- {issue}" for issue in issues)
        lines.append("")

    recommendations = pm_data.get("recommendations") or []
    if recommendations:
        lines.extend(["### 개선 권장", ""])
        lines.extend(f"- {rec}" for rec in recommendations)
        lines.append("")

    lines.extend(
        [
            "## 후킹 (3초)",
            "",
            hook,
            "",
            "## 대본",
            "",
            script,
            "",
            "## 캡션",
            "",
            caption,
            "",
            "## CTA",
            "",
            cta,
            "",
            "## 해시태그",
            "",
            " ".join(hashtags),
            "",
            "## 이미지 프롬프트",
            "",
        ]
    )

    for idx, scene in enumerate(image_prompts, start=1):
        scene_no = scene.get("scene_number", idx)
        desc = scene.get("description_ko", "")
        prompt_en = scene.get("prompt_en", "")
        negative = scene.get("negative_prompt", "")
        ratio = scene.get("aspect_ratio", "9:16")

        lines.extend(
            [
                f"### Scene {scene_no}",
                "",
            ]
        )
        if desc:
            lines.extend([f"**설명:** {desc}", ""])
        lines.extend(
            [
                f"**Aspect Ratio:** {ratio}",
                "",
                "**Prompt (EN):**",
                "",
                f"```",
                prompt_en,
                "```",
                "",
                "**Negative Prompt:**",
                "",
                f"```",
                negative,
                "```",
                "",
            ]
        )

    visual_concept = designer_data.get("visual_concept")
    if visual_concept:
        lines.extend(["## 비주얼 컨셉", "", visual_concept, ""])

    style_notes = designer_data.get("style_notes")
    if style_notes:
        lines.extend(["## 스타일 노트", "", style_notes, ""])

    lines.extend(
        [
            "---",
            "",
            "<details>",
            "<summary>원본 JSON 데이터</summary>",
            "",
            "```json",
            json.dumps(
                {
                    "topic": topic,
                    "planner": planner_data,
                    "designer": designer_data,
                    "pm": pm_data,
                },
                ensure_ascii=False,
                indent=2,
            ),
            "```",
            "",
            "</details>",
            "",
        ]
    )

    filepath.write_text("\n".join(lines), encoding="utf-8")
    return filepath


def append_to_log(topic: str, filepath: Path) -> Path:
    """누적 로그 파일에 실행 기록 추가."""
    output_dir = _ensure_output_dir()
    log_path = output_dir / "history.log"
    entry = f"[{datetime.now().isoformat()}] topic={topic!r} -> {filepath.name}\n"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(entry)
    return log_path
