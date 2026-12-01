"""설정의 'Blogger 연결 구역'과 글 상세의 'Blogger 초안' 카드의 규칙 — 순수 함수(PySide6·서비스·시각을 모른다, 결정 D-935에서 D-940).

규칙 전부가 여기 한 곳이다(컨트롤러는 이 함수들만 부른다 — 그래서 가짜 공급자와 진짜 어댑터가 같은 규칙을 쓴다):
  · 단추 켜짐: 검토·승인·승인 취소·초안 저장은 서비스의 Blogger 전이표(`content/status.py` 의 `FLOWS`)와 **정확히 같다** — 시험이 표에서 읽어 견준다. 전이 없는 단추는 없고 단추 없는 전이는 `직접 공개함` 하나뿐이다.
  · 24시간: 이 파일은 **시각을 계산하지 않는다**. 저장 단추는 서비스가 준 슬롯 상태가 '연결됨' 일 때만 켜진다(화면 시계는 지역 시각이고 서비스 기록은 UTC 글이라 섞으면 어긋난다, DQ-41).
  · 막힘: 건강 효과 단정·키·토큰 모양은 글 검토와 **같은 함수**(`post_rules.health_of`·`secret_spots`)로 정한다. 발행 전 검사 층은 서비스(`request_review`)가 하고 걸리면 검토가 오류로 끝난다.
  · 라벨: 쉼표로 나눠 10개·각 40자까지(서비스 `render` 의 한도와 같다 — 시험이 견준다). 키·토큰 모양이 든 라벨은 서비스를 부르기 전에 막는다.
  · 언어 경고: 슬롯이 영문인데 글에 한글이 많거나 그 반대일 때 저장 확인창에 막지 않는 한 줄을 더한다(추정 규칙 — 자를 수 있는 것이다).
"""
from __future__ import annotations

import re

from ...content import status as st
from . import post_rules as rules
from .blogger import STATE_CONNECTED
from .text import T

MAX_LABELS = 10                                                 # 서비스 `render.MAX_LABELS` 와 같다(시험이 견준다)
MAX_LABEL = 40                                                  # 서비스 `render.MAX_LABEL` 과 같다
REVIEWABLE = frozenset({st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.APPROVED, st.PUBLISH_FAILED})     # `검토 시작`·`다시 검토` 가 켜지는 상태 — 초안 저장됨·직접 공개함은 서비스가 거절한다(원고를 고치면 처음으로 돌아간다)
APPROVABLE = frozenset({st.REVIEW_REQUIRED})                    # `승인하기`
APPROVED_NOW = frozenset({st.APPROVED})                         # `승인 취소`
SAVEABLE = frozenset({st.APPROVED})                             # `Blogger 에 초안으로 저장`
SUMMARY_STATES = frozenset({st.REVIEW_REQUIRED, st.APPROVED, st.DRAFT_SAVED})      # 저장된 요약을 읽을 수 있는 상태 — 서비스 `blogger_review.READABLE_STATES` 와 같다(시험이 견준다)
FIRST_TIME = frozenset({st.NOT_STARTED, st.DRAFT_GENERATED})    # 아직 Blogger 용으로 검토하지 않은 상태 — 단추 글이 `Blogger 용으로 검토 시작` 이다
MIN_LETTERS = 20                                                # 한글·영문 글자가 이보다 적으면 언어를 짐작하지 않는다
KO_SHARE_IN_EN = 30                                             # 영문 칸인데 한글이 이 비율(%) 이상이면 경고
KO_SHARE_FLOOR_IN_KO = 5                                        # 한글 칸인데 한글이 이 비율(%) 이하면 경고
LABEL_PROBLEMS = {"many": "bg_label_p_many", "long": "bg_label_p_long", "secret": "bg_label_p_secret", "empty": "bg_label_p_empty"}
_HANGUL = re.compile("[가-힣ㄱ-ㆎ]")
_LATIN = re.compile("[A-Za-z]")


def slot_label(slot):
    return T.get("bg_slot_en" if slot == "blogger_en" else "bg_slot_ko" if slot == "blogger_ko" else "", "")


def pair_text(slot):
    """슬롯 제목 옆의 고정 짝 안내 — 한글 = 블로그 관리의 첫째 Blogger 카드, 영문 = 둘째(순서 규칙이라 별명을 바꿔도 맞다, DQ-14)."""
    return T.get("bg_pair_en" if slot == "blogger_en" else "bg_pair_ko" if slot == "blogger_ko" else "", "")


def state_text(state):
    return T.get(f"bg_state_{state}", "") if isinstance(state, str) else ""


def split_labels(text):
    """라벨 칸의 글 → (라벨 튜플, 문제 열쇠 '') 또는 ((), 문제). 쉼표로 나누고 앞뒤 공백을 떼며 같은 라벨은 한 번만 둔다. 비어 있는 칸은 라벨 없음이다. 빈 조각(쉼표가 연달아)은 문제다.
    글은 이 함수가 돌려주는 튜플 밖에 어디에도 남지 않는다(컨트롤러는 입력이 있는지와 문제 열쇠만 안다 — DQ-17)."""
    if not isinstance(text, str) or not text.strip():
        return (), ""
    pieces = [piece.strip() for piece in text.replace("，", ",").split(",")]
    if any(not piece for piece in pieces):
        return (), "empty"
    labels = tuple(dict.fromkeys(pieces))
    joined = ", ".join(labels)
    if rules.secret_spots("", joined) or rules.would_be_masked(joined):
        return (), "secret"                                     # 키·토큰 모양이 먼저다 — 길이 문제로 보이는 것보다 더 알려 줄 일이다(글은 되풀이하지 않는다)
    if len(labels) > MAX_LABELS:
        return (), "many"
    if any(len(label) > MAX_LABEL for label in labels):
        return (), "long"
    return labels, ""


def hangul_share(text):
    """글에서 한글이 차지하는 비율(%) — 한글·영문 글자만 센다. 글자가 `MIN_LETTERS` 보다 적으면 -1(짐작하지 않는다)."""
    if not isinstance(text, str):
        return -1
    hangul, latin = len(_HANGUL.findall(text)), len(_LATIN.findall(text))
    total = hangul + latin
    return -1 if total < MIN_LETTERS else round(hangul * 100 / total)


def language_mismatch(slot, share):
    """저장 확인창의 언어 경고 — 열쇠(`bg_save_lang_ko`: 영문 칸인데 한글이 많다 · `bg_save_lang_en`: 한글 칸인데 영문이 많다) 또는 ''. 막지 않는다."""
    if not isinstance(share, int) or share < 0:
        return ""
    if slot == "blogger_en" and share >= KO_SHARE_IN_EN:
        return "bg_save_lang_ko"
    if slot == "blogger_ko" and share <= KO_SHARE_FLOOR_IN_KO:
        return "bg_save_lang_en"
    return ""


def health_blocks(post):
    """글 자신이 승인을 막는 이유들 — 건강 효과 단정이 멈춤 단계이거나 키·토큰 모양이 있을 때(글 검토와 같은 기준)."""
    found = []
    health = getattr(post, "health", None)
    if health is not None and getattr(health, "stage", "") == rules.HEALTH_STOP:
        found.append("health")
    if getattr(post, "spots", ()):
        found.append("secret")
    return tuple(found)


def review_state(slot_post, *, busy, restoring):
    """`검토 시작`·`다시 검토` 를 켤 수 있나 → (가능한가, 이유 열쇠 — 가능하면 빈 글)."""
    if restoring:
        return False, "bg_approve_why_restoring"
    if busy:
        return False, "bg_approve_why_busy"
    if slot_post is None or slot_post.status not in REVIEWABLE:
        return False, "bg_approve_why_state"
    return True, ""


def approval_state(post, slot_post, *, busy, restoring):
    """`승인하기` 를 켤 수 있나 → (가능한가, 이유 열쇠). ① 복원 중이 아니다 ② 쓰기가 돌고 있지 않다 ③ 그 슬롯의 상태가 '검토 중' ④ 지금 판의 저장된 요약이 있다 ⑤ 글이 막힘 없이 통과했다."""
    if restoring:
        return False, "bg_approve_why_restoring"
    if busy:
        return False, "bg_approve_why_busy"
    if post is None or slot_post is None or slot_post.status not in APPROVABLE:
        return False, "bg_approve_why_none" if slot_post is None or slot_post.status in FIRST_TIME or slot_post.status == st.PUBLISH_FAILED else "bg_approve_why_state"
    if slot_post.summary is None:
        return False, "bg_approve_why_none"
    if slot_post.rendered_revision != post.revision:
        return False, "bg_approve_why_stale"
    if health_blocks(post):
        return False, "bg_approve_why_blocked"
    return True, ""


def revoke_state(slot_post, *, busy, restoring):
    """`승인 취소` — 승인됨에서만이다(저장 중에는 작업 열쇠가 쓰이는 중이라 꺼진다)."""
    if restoring:
        return False, "bg_approve_why_restoring"
    if busy:
        return False, "bg_approve_why_busy"
    if slot_post is None or slot_post.status not in APPROVED_NOW:
        return False, "bg_approve_why_state"
    return True, ""


def save_state(post, slot_post, slot_state, *, busy, restoring, draft_open):
    """`Blogger 에 초안으로 저장` 을 켤 수 있나 → (가능한가, 이유 열쇠). 규칙: ① 복원 중이 아니다 ② 쓰기가 돌고 있지 않다 ③ 그 슬롯의 상태가 '승인됨' ④ 지금 판의 요약이 있다 ⑤ 쓰기 스위치가 열려 있다
    ⑥ 슬롯이 '연결됨'(서비스가 준 상태 — 연결 확인 성공 뒤 24시간 안) ⑦ 블로그 번호가 있다. 시각은 계산하지 않는다(DQ-41)."""
    if restoring:
        return False, "bg_approve_why_restoring"
    if busy:
        return False, "bg_approve_why_busy"
    if slot_post is None or slot_post.status not in SAVEABLE:
        return False, "bg_approve_why_state"
    if post is None or slot_post.summary is None or slot_post.rendered_revision != post.revision:
        return False, "bg_approve_why_stale"
    if not draft_open:
        return False, "bg_save_off"
    if slot_state is None or slot_state.state != STATE_CONNECTED:
        return False, "bg_save_need_check"
    if not slot_state.blog_id_ok:
        return False, "bg_why_no_blog_id"
    return True, ""


def connection_buttons(slot_state, *, busy, restoring, login_open):
    """설정의 연결 구역 단추 셋(`로그인`·`연결 확인`·`연결 끊기`)의 켜짐과 이유 → {단추: (켜짐, 이유 열쇠)}. 로그인 스위치가 닫혀 있으면 구역 자체가 없다(이 함수는 열린 판에서만 부른다)."""
    reasons = {}

    def common():
        if not login_open:
            return "bg_off_login"
        if restoring:
            return "bg_why_restoring"
        if busy:
            return "bg_why_busy"
        if slot_state is None or not slot_state.has_entry:
            return "bg_why_no_entry"
        if not slot_state.store_ok:
            return "bg_why_store"
        return ""

    base = common()
    reasons["login"] = base
    reasons["check"] = base or ("" if slot_state.logged_in else "bg_why_no_login")
    if reasons["check"] == "" and not slot_state.blog_id_ok:
        reasons["check"] = "bg_why_no_blog_id"
    reasons["disconnect"] = base or ("" if slot_state.logged_in else "bg_why_no_login")
    return {name: (not why, why) for name, why in reasons.items()}


__all__ = ["APPROVABLE", "APPROVED_NOW", "FIRST_TIME", "LABEL_PROBLEMS", "MAX_LABEL", "MAX_LABELS", "REVIEWABLE", "SAVEABLE", "SUMMARY_STATES", "approval_state", "connection_buttons", "hangul_share",
           "health_blocks", "language_mismatch", "pair_text", "review_state", "revoke_state", "save_state", "slot_label", "split_labels", "state_text"]
