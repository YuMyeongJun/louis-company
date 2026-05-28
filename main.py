"""인스타그램 숏폼 멀티 에이전트 메인 파이프라인 (Claude Single-pass)."""

from __future__ import annotations

import argparse
import json
import os
import sys

from agents import SinglePassPipeline
from storage import append_to_log, save_result


def run_pipeline(topic: str, api_key: str | None = None, verbose: bool = True) -> dict:
    """단일 API 호출로 기획·디자인·PM 검수를 한 번에 수행."""
    key = api_key or os.getenv("ANTHROPIC_API_KEY")

    if verbose:
        print(f"\n{'=' * 60}")
        print(f"  주제: {topic}")
        print(f"  모드: Single-pass (Claude Haiku, 1회 API 호출)")
        print(f"{'=' * 60}\n")
        print("Claude API 호출 중... (기획→디자인→PM 통합 처리)")

    pipeline = SinglePassPipeline(api_key=key)
    result = pipeline.run(topic)

    if verbose:
        hook = result.pm.get("final_package", {}).get("hook") or result.planner.get("hook", "")
        status = result.pm.get("status", "unknown")
        score = result.pm.get("quality_score", "N/A")
        scene_count = len(result.designer.get("scenes", []))
        print(f"  ✓ 후킹: {str(hook)[:60]}...")
        print(f"  ✓ 장면: {scene_count}개 | PM: {status} ({score}점)")

    saved_path = save_result(
        topic=topic,
        planner_data=result.planner,
        designer_data=result.designer,
        pm_data=result.pm,
    )
    append_to_log(topic, saved_path)

    if verbose:
        print(f"\n{'=' * 60}")
        print(f"  저장 완료: {saved_path}")
        print(f"{'=' * 60}\n")

    return {
        "topic": topic,
        "raw_markdown": result.raw_markdown,
        "planner": result.planner,
        "designer": result.designer,
        "pm": result.pm,
        "saved_to": str(saved_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="오픈소스 멀티 에이전트 인스타그램 숏폼 생성 시스템 (Claude Single-pass)"
    )
    parser.add_argument("topic", nargs="?", help="숏폼 콘텐츠 주제")
    parser.add_argument("--json", action="store_true", help="결과를 JSON으로 출력")
    args = parser.parse_args()

    topic = args.topic
    if not topic:
        print("=" * 60)
        print("  Louis Company — 인스타그램 숏폼 생성 시스템")
        print("=" * 60)
        topic = input("\n사장님, 오늘의 숏폼 주제를 입력해 주세요: ").strip()

    if not topic:
        print("오류: 주제가 비어 있습니다.", file=sys.stderr)
        sys.exit(1)

    try:
        result = run_pipeline(topic, verbose=not args.json)
    except ValueError as exc:
        print(f"\n설정 오류: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"\n실행 오류: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
