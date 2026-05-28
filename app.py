"""Streamlit 모바일 친화형 숏폼 생성 웹 UI + 주제 추천 + 텔레그램 발송."""

from __future__ import annotations

import os

import streamlit as st
from dotenv import load_dotenv

from main import run_pipeline
from storage import OUTPUT_DIR
from topic_generator import TopicIdea, format_topics_for_display, generate_topic_ideas
from upload_skill import (
    TELEGRAM_SETUP_GUIDE,
    get_telegram_config_from_env,
    send_to_telegram,
    send_topic_ideas_to_telegram,
)

load_dotenv()

st.set_page_config(
    page_title="Louis Reels Studio",
    page_icon="🎬",
    layout="centered",
    initial_sidebar_state="expanded",
)

MOBILE_CSS = """
<style>
    .block-container { padding-top: 1.2rem; padding-bottom: 2rem; max-width: 720px; }
    h1 { font-size: 1.6rem !important; line-height: 1.3; }
    h2, h3 { font-size: 1.15rem !important; }
    .stButton > button {
        width: 100%;
        min-height: 3rem;
        font-size: 1.05rem;
        font-weight: 600;
        border-radius: 12px;
    }
    .topic-card {
        background: #1e1e2e;
        border: 1px solid #45475a;
        border-radius: 12px;
        padding: 0.6rem 0.2rem;
        margin-bottom: 0.4rem;
    }
    .topic-card-selected {
        border-color: #a6e3a1 !important;
        background: #1e2e24 !important;
    }
    .result-card {
        background: #1e1e2e;
        border-radius: 12px;
        padding: 1rem 1.1rem;
        margin-bottom: 0.8rem;
        border: 1px solid #313244;
    }
    .tag-chip { display: inline-block; background: #45475a; padding: 0.2rem 0.5rem;
                border-radius: 8px; margin: 0.15rem; font-size: 0.85rem; }
    div[data-testid="stSidebar"] { min-width: 280px; }
    @media (max-width: 640px) {
        .block-container { padding-left: 0.8rem; padding-right: 0.8rem; }
    }
</style>
"""
st.markdown(MOBILE_CSS, unsafe_allow_html=True)


def _init_session() -> None:
    env_token, env_chat = get_telegram_config_from_env()
    defaults = {
        "api_key": os.getenv("ANTHROPIC_API_KEY", ""),
        "telegram_bot_token": env_token,
        "telegram_chat_id": env_chat,
        "telegram_include_images": True,
        "topic_input": "",
        "topic_niche": "",
        "recommended_topics": None,
        "selected_topic_index": None,
        "last_result": None,
        "last_md_path": None,
        "telegram_sent": False,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _render_sidebar_settings() -> None:
    with st.sidebar:
        st.header("⚙️ 설정")

        with st.expander("📲 텔레그램 봇 (폰 자동 배달)", expanded=True):
            st.markdown(TELEGRAM_SETUP_GUIDE)
            bot = st.text_input(
                "Bot Token",
                value=st.session_state.telegram_bot_token,
                type="password",
                placeholder="123456789:AAH...",
            )
            chat = st.text_input(
                "Chat ID",
                value=st.session_state.telegram_chat_id,
                placeholder="123456789 또는 -100...",
            )
            include_img = st.checkbox(
                "자막 합성 이미지도 함께 전송",
                value=st.session_state.telegram_include_images,
            )
            if bot:
                st.session_state.telegram_bot_token = bot.strip()
            if chat:
                st.session_state.telegram_chat_id = chat.strip()
            st.session_state.telegram_include_images = include_img

        with st.expander("🔑 Claude API Key", expanded=False):
            api_input = st.text_input(
                "Anthropic API Key",
                type="password",
                value=st.session_state.api_key,
                placeholder="sk-ant-...",
            )
            if api_input:
                st.session_state.api_key = api_input.strip()

        st.text_input(
            "주제 추천 카테고리 (선택)",
            key="topic_niche",
            placeholder="예: 재테크, 다이어트, AI 툴",
            help="비우면 AI가 트렌드 전반에서 추천합니다.",
        )


def _render_topic_recommendations() -> None:
    """AI 주제 추천 UI."""
    col_btn, col_tg = st.columns(2)
    with col_btn:
        suggest = st.button("🎲 AI 추천 주제 받아보기", use_container_width=True)
    with col_tg:
        send_topics_tg = st.button(
            "📱 추천 주제 5개를 텔레그램으로 받기",
            use_container_width=True,
            disabled=not st.session_state.recommended_topics,
        )

    if suggest:
        if not st.session_state.api_key:
            st.error("사이드바에서 Claude API Key를 입력해 주세요.")
        else:
            with st.spinner("트렌디한 릴스 주제 5개 생성 중..."):
                try:
                    ideas = generate_topic_ideas(
                        api_key=st.session_state.api_key,
                        niche=st.session_state.topic_niche,
                    )
                    st.session_state.recommended_topics = ideas
                    st.session_state.selected_topic_index = None
                    st.success("추천 주제 5개가 준비되었습니다! 아래에서 하나를 선택하세요.")
                except Exception as exc:
                    st.error(f"주제 추천 실패: {exc}")

    ideas: list[TopicIdea] | None = st.session_state.recommended_topics
    if ideas:
        st.markdown("##### ✨ 오늘의 추천 주제 — 클릭하면 입력창에 자동 반영")
        for idx, idea in enumerate(ideas):
            selected = st.session_state.selected_topic_index == idx
            label = f"**{idx + 1}.** {idea.title}"
            sub = f"📐 {idea.format_type} · 🔥 {idea.hook_angle}"
            with st.container():
                st.markdown(
                    f'<div class="topic-card{" topic-card-selected" if selected else ""}"></div>',
                    unsafe_allow_html=True,
                )
                if st.button(
                    label,
                    key=f"pick_topic_{idx}",
                    help=sub,
                    use_container_width=True,
                ):
                    st.session_state.topic_input = idea.title
                    st.session_state.selected_topic_index = idx
                    st.rerun()
                st.caption(sub)
                if idea.revenue_tip:
                    st.caption(f"💰 {idea.revenue_tip}")

    if send_topics_tg and ideas:
        token = st.session_state.telegram_bot_token
        chat_id = st.session_state.telegram_chat_id
        if not token or not chat_id:
            st.error("사이드바에서 텔레그램 Bot Token과 Chat ID를 입력해 주세요.")
        else:
            with st.spinner("텔레그램으로 주제 리스트 전송 중..."):
                try:
                    text = format_topics_for_display(ideas)
                    send_topic_ideas_to_telegram(text, bot_token=token, chat_id=chat_id)
                    st.success("추천 주제 5개를 텔레그램으로 보냈습니다! 폰을 확인하세요.")
                except Exception as exc:
                    st.error(f"전송 실패: {exc}")


def _render_tags(tags: list[str]) -> None:
    if not tags:
        st.caption("태그 없음")
        return
    chips = " ".join(f'<span class="tag-chip">{t}</span>' for t in tags)
    st.markdown(f'<div>{chips}</div>', unsafe_allow_html=True)


def _build_copy_text(result: dict) -> str:
    from upload_skill import extract_package, format_instagram_copy_text

    return format_instagram_copy_text(extract_package(result))


def _render_generation_results(result: dict) -> None:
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

    st.divider()
    st.subheader("📦 생성 결과")
    col_a, col_b = st.columns(2)
    with col_a:
        st.metric("PM 상태", pm.get("status", "-"))
    with col_b:
        st.metric("품질 점수", pm.get("quality_score", "-"))

    copy_all = _build_copy_text(result)
    st.download_button(
        "📥 마크다운 파일 다운로드",
        data=result.get("raw_markdown", copy_all),
        file_name=f"reels_{result.get('topic', 'output')[:30]}.md",
        mime="text/markdown",
        use_container_width=True,
    )

    st.subheader("3초 후킹")
    st.code(hook, language=None)

    st.subheader("대본")
    st.markdown(f'<div class="result-card">{script.replace(chr(10), "<br>")}</div>', unsafe_allow_html=True)

    st.subheader("캡션 · CTA")
    st.markdown(caption)
    if cta:
        st.caption(f"CTA: {cta}")

    st.subheader("해시태그")
    _render_tags(hashtags)
    st.code(" ".join(hashtags), language=None)

    st.subheader("이미지 프롬프트")
    for scene in scenes:
        n = scene.get("scene_number", "?")
        with st.expander(f"Scene {n}", expanded=(n == 1)):
            if scene.get("description_ko"):
                st.caption(scene["description_ko"])
            st.markdown("**Prompt (EN)**")
            st.code(scene.get("prompt_en", ""), language=None)
            st.markdown("**Negative**")
            st.code(scene.get("negative_prompt", ""), language=None)

    if pm.get("review_summary"):
        with st.expander("PM 검수 요약"):
            st.write(pm.get("review_summary"))

    if st.session_state.last_md_path:
        st.caption(f"로컬 저장: `{st.session_state.last_md_path}` · 폴더: `{OUTPUT_DIR}`")

    with st.expander("원본 마크다운 (LLM 출력)"):
        st.markdown(result.get("raw_markdown", ""))

    st.divider()
    st.subheader("📲 폰으로 배달")
    st.caption("텔레그램 알림 → 길게 눌러 복사 → 인스타 릴스/피드에 붙여넣기")

    send_tg = st.button(
        "📱 내 폰(텔레그램)으로 최종 전송",
        type="primary",
        use_container_width=True,
        key="btn_telegram_send",
    )

    if send_tg:
        token = st.session_state.telegram_bot_token
        chat_id = st.session_state.telegram_chat_id
        if not token or not chat_id:
            st.error("사이드바에서 텔레그램 Bot Token과 Chat ID를 입력해 주세요.")
        else:
            with st.spinner("텔레그램으로 패키지 전송 중..."):
                try:
                    delivery = send_to_telegram(
                        result,
                        bot_token=token,
                        chat_id=chat_id,
                        include_images=st.session_state.telegram_include_images,
                    )
                    st.session_state.telegram_sent = True
                    st.success(
                        f"전송 완료! 텍스트 {delivery['text_messages']}건 · "
                        f"이미지 {delivery['images_sent']}장"
                    )
                except Exception as exc:
                    st.error(f"텔레그램 전송 실패: {exc}")

    if st.session_state.telegram_sent:
        st.info("💡 텔레그램에서 섹션별로 복사해 인스타에 붙여넣으세요.")


def main() -> None:
    _init_session()
    _render_sidebar_settings()

    st.title("🎬 Louis Reels Studio")
    st.caption("AI 주제 추천 · Single-pass 생성 · 텔레그램 폰 배달")

    _render_topic_recommendations()

    st.text_area(
        "숏폼 주제",
        key="topic_input",
        placeholder="직접 입력하거나, 위 AI 추천 주제를 클릭해 채우세요",
        height=100,
    )

    generate = st.button("릴스 콘텐츠 생성", type="primary", use_container_width=True)

    if generate:
        topic = st.session_state.topic_input.strip()
        if not st.session_state.api_key:
            st.error("사이드바에서 Claude API Key를 입력해 주세요.")
            st.stop()
        if not topic:
            st.warning("주제를 입력하거나 AI 추천 주제를 선택해 주세요.")
            st.stop()

        with st.spinner("Claude가 통합 파이프라인 처리 중... (1회 API 호출)"):
            try:
                result = run_pipeline(
                    topic,
                    api_key=st.session_state.api_key,
                    verbose=False,
                )
                st.session_state.last_result = result
                st.session_state.last_md_path = result.get("saved_to")
                st.session_state.telegram_sent = False
                st.success("생성 완료!")
            except Exception as exc:
                st.error(f"생성 실패: {exc}")
                st.stop()

    result = st.session_state.last_result
    if result:
        _render_generation_results(result)
    elif not st.session_state.recommended_topics:
        st.info("🎲 **AI 추천 주제 받아보기**로 아이디어부터 받거나, 주제를 직접 입력하세요.")


if __name__ == "__main__":
    main()
