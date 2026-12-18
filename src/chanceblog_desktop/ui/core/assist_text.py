"""AI 글쓰기 길 화면(구현 갈래 AI-1c)의 문구 — 점검표 카드·`보완 방식`·프롬프트·미리 보기·붙여 넣기·좌우 비교·`이대로 사용`·`되돌리기` 가 쓰는 **화면 자신의 말**만이다. Qt 가 없다.

이미 있는 글은 다시 만들지 않는다:
  · 점검표의 상태·지표 이름·재지 못한 이유·알림·보완 방식 항목과 회색 이유·요약 문장은 `quality_text.QUALITY_T`(AI-1a)가 가진 것을 그대로 쓴다. 요약 제목('이런 부분이 보완됐어요')도 `quality_text.summarize(…).title` 이다.
  · 실패·빈 결과·한도·저장 확인 같은 상황 문장 23개와 단추 이름 18개는 `assist/messages.py`(AI-1b)가 가진 것을 어댑터가 `messages.message(code)` 그대로 vm 에 싣는다(여기서 다시 쓰지 않는다).

규칙(시험이 모든 문구에 대어 본다 — `test_ui_assist_text`): 열쇠는 모두 `assist_` 로 시작한다. 결과를 약속하는 표현(`text.FORBIDDEN`)·영문 오류 코드·예외 글·물결표·웹 주소·점수·등급·합격 같은 판정 말과 개발 용어가 없다.
'AI' 를 말하는 문구는 허용 목록에 있는 것뿐이다 — AI 는 `보완하기`·`추가 보완` 단추를 눌렀을 때만 돈다(설계서 K-5)는 약속과 어긋나는 문구('AI 가 바로 채워요' 류)를 막는다. 스스로 한다는 말('자동으로'·'알아서')과 보낸다는 말('보내'·'전송'·'호출')은
정해 둔 열쇠에서만 쓴다(`assist_ask_hint` 의 '자동으로' 는 설계서 C ③ 이 정한 글이다). 요청서에 글 원문이 들어간다는 뜻으로 읽힐 말은 어디에도 없다(요청서는 글 원문을 싣지 않는다).

`DISPLAY_ALIASES` 는 **미리 보기 줄에만** 쓰는 표시용 별칭이다 — 요청서 재료 이름(`assist/request.py` 의 `MATERIAL_NAMES`)과 칸 이름(`assist/messages.py` 의 `_WHERE_NAMES`)에 남은 '관문' 이라는 낱말을 쉬운 말로 바꿔 보여 준다.
그 파일들(AI-1b)과 요청서 글자(`Request.text`)는 바꾸지 않는다(시험이 둘이 달라지지 않음을 확인한다).
"""
from __future__ import annotations

ASSIST_T = {
    # 체크박스 이름표(초안 글 바로 아래 — D-1109)와 그 아래 안내·보완 방식·프롬프트
    "assist_check_label": "AI 자동 보완",
    "assist_check_hint": "켜 두어도 보완하기를 누를 때만 AI 를 써요.",
    "assist_mode_label": "보완 방식", "assist_mode_hint": "고른 방식은 보완하기를 누를 때만 쓰여요.",
    "assist_tone_label": "말투 프로필", "assist_tone_none": "적용 안 함",
    "assist_tone_hint": "고른 프로필의 숫자만 새로 만드는 규칙 초안과 보완 요청에 넣어요. 참고 글 원문은 넣지 않아요.",
    "assist_tone_empty": "참고 글로 만든 말투 프로필이 아직 없어요.",
    "assist_tone_broken": "읽지 못한 말투 프로필이 있어요. 고른 프로필이 보이지 않으면 적용 안 함으로 두세요.",
    "assist_ask_label": "프롬프트", "assist_ask_hint": "비워 두면 자동으로 보완해요.", "assist_ask_warn": "개인 정보나 글 문장은 적지 마세요.", "assist_ask_count": "{count}자 · {limit}자까지예요.",
    # 점검표 카드 — 항상 보이는 접힌 한 줄(제목·요약·펼치기)과 줄마다 덧붙는 말
    "assist_card_title": "글 점검표", "assist_card_open": "펼쳐 보기", "assist_card_close": "접기", "assist_recheck": "다시 점검",
    "assist_summary_some": "보완이 필요한 곳이 {count}곳 있어요.", "assist_summary_none": "재 본 곳은 모두 괜찮아요.", "assist_summary_unknown": "재지 못한 곳이 {count}곳 있어요.",
    "assist_checking": "점검하는 중이에요.", "assist_check_stale": "글이 바뀌었어요. 다시 점검을 누르면 새로 재요.", "assist_check_failed": "점검하지 못했어요. 글은 그대로예요.",
    "assist_reduce_only": "줄이기만 하면 풀려요. AI 는 더하는 보완만 해요.", "assist_not_wired": "이 항목은 아직 이 화면에서 AI 로 보완하지 않아요.",
    "assist_nothing_fixable": "지금 AI 가 고칠 수 있는 부족한 곳은 없어요. 다른 부족한 곳은 위 점검에서 직접 고쳐 주세요.",
    # 미리 보기(접힘이 기본)·약관·복사·붙여 넣기·직접 부탁하는 중
    "assist_preview_title": "AI 에게 이렇게 부탁해요", "assist_preview_open": "펼쳐 보기", "assist_preview_close": "접기",
    "assist_preview_included": "넣은 것: {names}", "assist_preview_excluded": "뺀 것: {names}", "assist_preview_check": "비밀 점검: 이 점검이 아는 모양은 없었어요(다 아는 건 아니에요)",
    "assist_terms": "무료 AI 는 보낸 내용이 서비스 개선에 쓰이고 사람이 읽을 수 있어요. 개인 정보는 넣지 마세요.",
    "assist_copied": "복사했어요. 쓰는 AI 에 붙여 넣으세요.", "assist_copy_failed": "복사하지 못했어요. 요청서를 직접 선택해서 복사해 주세요.",
    "assist_paste_label": "AI 가 준 답을 여기에 붙여 넣으세요", "assist_paste_read": "답 읽기", "assist_calling": "AI 에게 부탁하는 중이에요… {seconds}초",
    # 결과 — 좌우 비교·고르기
    "assist_left_title": "지금 글", "assist_right_title": "보완한 글", "assist_original_open": "원래 글 펼치기", "assist_original_close": "원래 글 접기",
    "assist_pick": "반영", "assist_pick_blocked": "막혀서 넣을 수 없어요",
    "assist_tag_added": "더함", "assist_tag_new": "새로 씀", "assist_tag_before": "바뀌기 전", "assist_tag_proposal": "보완 {number}", "assist_folded_line": "… 달라지지 않은 {count}문단 …",
    # 적용·되돌리기·저장
    "assist_use": "이대로 사용", "assist_use_none": "반영할 제안을 하나 이상 골라 주세요.",
    "assist_stale": "글이 바뀌어서 이 보완을 넣지 않았어요. 다시 보완하기를 눌러 주세요.", "assist_applied": "AI 가 고친 곳을 글에 넣었어요. 마음에 들지 않으면 되돌리기를 눌러 주세요.", "assist_undone": "AI 반영 전 글로 되돌렸어요.",
    "assist_badge": "AI 반영함", "assist_undo_hint": "AI 반영 전으로 되돌려요. 저장하기 전까지만 할 수 있어요.",
    "assist_undo_confirm_title": "되돌릴까요?", "assist_undo_confirm_body": "AI 를 반영한 뒤에 직접 고친 부분도 함께 사라져요.", "assist_save_confirm_title": "저장할까요?",
    # 화면이 한 번 더 막는 이유·합치기
    "assist_block_markup": "링크나 HTML 모양이 들어 있어서 넣을 수 없어요.", "assist_block_secret": "비밀번호·경로·번호처럼 보이는 글이 있어서 넣을 수 없어요.",
    "assist_merge_nowhere": "합칠 자리를 찾지 못해서 넣을 수 없어요.", "assist_unsupported_kind": "이 제안은 아직 글에 넣지 않고 참고용으로만 보여 드려요.",
    "assist_merge_conflict": "같은 자리를 고치는 다른 제안과 함께 넣을 수 없어요.",
    # 일하는 중(보드 컨트롤러가 단계마다 보이는 진행 문장·취소 단추)·초안을 새로 만드는 중
    "assist_cancel": "취소", "assist_preparing": "요청서를 만드는 중이에요.", "assist_applying": "합친 글을 확인하는 중이에요.", "assist_locked": "글을 새로 만드는 중이라 지금은 넣을 수 없어요.",
    "assist_locked_post": "글을 저장하는 중이거나 제목이 너무 길어서 지금은 넣을 수 없어요.",           # 글 고치기 화면의 짝(`PostHost.locked_key`) — 초안 화면의 문장은 '새로 만드는 중' 이라 저장 중인 글에는 맞지 않는다
    # 요청서를 만들기 전 이름 칸 점검(주제·키워드·소제목·대상 독자·말투·글 종류)에 걸렸을 때 — 이 걸림은 프롬프트 안의 자리가 없어 문장표(AI-1b)의 '종류와 위치만 알려 드려요' 가 맞지 않는다. 칸 이름만 말한다
    "assist_name_blocked": "{names}에 비밀번호·키·번호처럼 보이는 글이 있어서 요청서를 만들지 않았어요. 그 부분을 고친 뒤 다시 해 주세요.",
}

# 미리 보기 줄에만 쓰는 표시용 별칭 — 이름표에 남은 '관문' 낱말을 쉬운 말로(앞 보완이 막힌 이유를 다음 요청서에 이름으로만 넣는다는 뜻). 요청서 글자는 그대로다.
DISPLAY_ALIASES = {
    "관문에 걸린 이유의 이름": "앞 제안이 막힌 이유의 이름",
    "관문에 걸린 이유": "앞 제안이 막힌 이유",
}


def display_name(name):
    """미리 보기 줄(`넣은 것`·`뺀 것`)에 보일 이름 — 별칭표에 있으면 쉬운 말로, 없으면 그대로. 글이 아니면 ValueError."""
    if not isinstance(name, str):
        raise ValueError("이름은 글이어야 한다")
    return DISPLAY_ALIASES.get(name, name)


def display_names(names):
    """이름 여러 개 → 별칭을 적용한 튜플(차례 그대로)."""
    return tuple(display_name(name) for name in names)


__all__ = ["ASSIST_T", "DISPLAY_ALIASES", "display_name", "display_names"]
