"""글 품질 점검표(`content/quality.py`)의 화면 문구 — 쉬운 한국어로 새로 썼다(AI-1a, 결정 D-1117). Qt 가 없다.

이 파일은 **점검 결과를 말로 바꾸는 일만** 한다 — 상태·단계·지표 이름·`AI 도움` 표지·재지 못한 이유·알림·보완 방식 항목과 그 회색 이유·보완 요약 문장. 화면에 얹는 일(단추·카드)과 AI 를 부르는 일은 이 파일의 일이 아니다.

규칙(시험이 모든 문구에 대어 본다 — `test_ui_quality_text`):
  · 결과를 약속하는 표현(`text.FORBIDDEN`)·영문 오류 코드·예외 글·물결표·웹 주소가 없다. 개발 용어(함수·변수·정규식 …)와 점수·등급·합격 같은 판정 말이 없다.
  · 'AI 에 자동으로 보낸다' 같은 약속이 없다 — 이 문구는 호출을 모른다(호출은 `보완하기` 단추를 눌렀을 때뿐이다, 설계서 K-5).
  · **보완 요약 문장은 지표 이름·숫자·'늘었어요/줄었어요' 같은 고정 말로만 만든다.** 글 문장·사용자가 적은 문장은 재료에 들어오지도 않는다(`content/quality.Comparison` 은 숫자·짧은 이름뿐이다) — 시험이 CANARY 문장으로 확인한다.
    AI 의 자기 설명도 쓰지 않는다: 요약의 재료는 앱이 보완 전·후 점검표를 견준 결과(`quality.compare`) 하나다(설계서 K-5-1 3번).
  · 숫자는 천 단위 쉼표로 쓴다('1,420자').

문구 표 `QUALITY_T` 는 열쇠가 모두 `quality_` 로 시작한다 — 화면 문구 표(`text.T`)에 합칠 때(`T.update(QUALITY_T)`) 겹치지 않는다. 합치는 일은 화면 갈래가 한다(이 파일은 `text.T` 를 가져오지 않는다 — 순환 없이 혼자 쓰인다).
함수는 모르는 코드가 오면 ValueError(고정 문구)를 낸다. 같은 입력은 늘 같은 글을 돌려준다(시계·무작위·파일 없음).
"""
from __future__ import annotations

from typing import NamedTuple

from ...content import quality as _q

QUALITY_T = {
    # 상태 — 작은 이름표(배지)와 한 문장
    "quality_state_ok": "충분", "quality_state_lacking": "부족", "quality_state_hint": "참고 신호", "quality_state_unknown": "재지 못함", "quality_state_na": "해당 없음",
    "quality_state_ok_line": "문제 없어요", "quality_state_lacking_line": "보완이 필요해요", "quality_state_hint_line": "참고해 보세요. 막는 것은 아니에요", "quality_state_unknown_line": "재지 못했어요",
    "quality_state_na_line": "이 글에는 해당하지 않아요",
    # 부족의 단계
    "quality_level_warn": "경고", "quality_level_advise": "권장",
    "quality_level_warn_line": "이 블로그의 기준에 못 미쳐요", "quality_level_advise_line": "기준은 지켰지만 권장에는 못 미쳐요",
    # 지표 이름(번호 순)
    "quality_metric_length": "분량", "quality_metric_structure": "소제목·문단 짜임", "quality_metric_intro": "도입부(첫 문단)", "quality_metric_repeat": "같은 말 반복", "quality_metric_shape": "글 모양(깨진 표시·빈 자리)",
    "quality_metric_ai_leak": "AI 말투 흔적", "quality_metric_no_invent": "지어낸 내용", "quality_metric_advice": "건강·금융·법률 단정", "quality_metric_similar": "다른 글과 닮은 정도", "quality_metric_title": "제목",
    "quality_metric_voice": "말투(내 글과 같은지)", "quality_metric_season": "글의 시기", "quality_metric_user_facts": "내가 넣기로 한 문장", "quality_metric_privacy": "비밀·개인 정보", "quality_metric_ai_notice": "AI 활용 표시",
    # AI 도움 표지 — 짧은 이름표와 긴 설명(설명도 '무엇을 도울 수 있나'만 말한다)
    "quality_ai_yes": "AI 도움 가능", "quality_ai_conditional": "AI 도움 일부", "quality_ai_no": "AI 에 맡기지 않음", "quality_ai_na": "AI 해당 없음",
    "quality_ai_yes_long": "이 항목은 AI 가 보완을 도울 수 있어요", "quality_ai_conditional_long": "정해 둔 재료 안에서만 AI 가 도울 수 있어요", "quality_ai_no_long": "이 항목은 AI 에 맡기지 않고 직접 고쳐요",
    "quality_ai_na_long": "AI 가 쓴 답을 거르거나 표시하는 쪽 항목이라 AI 에 맡기는 일이 아니에요",
    # 재지 못한 이유 — 이유 코드마다 한 문장
    "quality_unknown_EMPTY": "글이 비어 있어서 재지 못했어요.", "quality_unknown_TOO_LONG": "글이 너무 길어서 이 항목은 재지 못했어요.",
    "quality_unknown_NO_CRITERION": "이 글 종류는 분량 기준이 정해져 있지 않아서 재지 못했어요.", "quality_unknown_NO_RULE": "이 글 종류에는 이 항목의 기준이 없어요.",
    "quality_unknown_NO_PARAGRAPH": "첫 문단을 찾지 못했어요. 소제목이나 목록만 있는 글이에요.", "quality_unknown_NO_OTHER_POSTS": "견줄 다른 글이 없어서 재지 못했어요.",
    "quality_unknown_NO_OWN_STYLES": "내 글의 말투 숫자가 없어서 재지 못했어요.", "quality_unknown_OWN_STYLES_FEW": "말투를 견줄 만한 내 글이 둘 이상 있어야 해요. 아직 모자라서 재지 못했어요.",
    "quality_unknown_POST_SHORT": "이 글이 짧아서 말투 숫자가 흔들려요. 재지 못했어요.", "quality_unknown_NO_SEASON_INFO": "이 주제가 어느 철의 글인지 몰라서 재지 못했어요.",
    "quality_unknown_NO_TODAY": "오늘 날짜를 몰라서 재지 못했어요.", "quality_unknown_NO_USER_FACTS": "직접 넣기로 한 문장이 없어서 재지 못했어요.",
    "quality_unknown_NO_SLOT": "AI 를 반영했는지 남기는 칸이 아직 없어서 재지 못했어요.",
    # 해당 없음의 이유 — 사계절 내내 쓰는 주제는 시기를 따지지 않는다
    "quality_na_season": "사계절 내내 쓰는 주제라 시기를 따지지 않아요.",
    # 알림 — 알려진 한계·건너뛴 점검(점검표 옆에 작게 보인다)
    "quality_note_HEADINGS_ESTIMATED": "소제목 표시가 없어서 한 줄짜리 문단을 소제목으로 어림해 셌어요.", "quality_note_DEFAULT_PROFILE": "이 블로그의 기준이 없어서 기본 기준으로 쟀어요.",
    "quality_note_KEYWORD_RULE_SKIPPED": "핵심 키워드가 없어서 키워드 확인은 건너뛰었어요.", "quality_note_PARAGRAPH_LIMIT_SKIPPED": "문단 길이 기준이 없어서 너무 긴 문단 확인은 건너뛰었어요.",
    "quality_note_LIMIT_PHONE_EMAIL_NAME_ADDRESS": "전화번호·이메일·실명·주소는 아직 찾지 못해요. 직접 확인해 주세요.", "quality_note_LOCAL_PATH_UNCHECKED": "이 컴퓨터의 폴더 경로가 들어 있는지는 확인하지 않았어요.",
    "quality_note_STOP_STAGE_UNCHECKED": "주제 점검에서 중지로 정해지는 경우는 이 점검에 넣지 않았어요.", "quality_note_CONSULT_DENIAL_UNCHECKED": "상담이 필요 없다는 식의 표현은 아직 찾지 않아요.",
    "quality_note_TITLE_PROMISE_UNCHECKED": "제목이 약속한 내용이 본문에 있는지는 재지 않아요.", "quality_note_SEASON_PREPARING_UNCHECKED": "철이 오기 전 준비 시기는 보지 않고, 달이 맞는지만 봐요.",
    "quality_note_OTHER_POSTS_TRIMMED": "다른 글이 많아서 최근 글만 견줬어요.", "quality_note_OTHER_POSTS_SKIPPED": "문단이 너무 많거나 글이 너무 긴 다른 글은 견주지 않았어요.",
    "quality_note_USER_SENTENCES_TRIMMED": "넣기로 한 문장이 많아서 일부만 확인했어요.", "quality_note_TITLE_TABLE_SKIPPED": "제목이 너무 길어서 금지 표현 확인은 건너뛰었어요.",
    # 보완 방식 드롭다운 항목(설계서 K-1 3번) — 이름과, 쓸 수 없을 때(회색)의 이유
    "quality_mode_auto": "자동 — 부족한 곳부터", "quality_mode_length": "분량 채우기", "quality_mode_structure": "소제목·구조 잡기", "quality_mode_intro": "도입부 쓰기", "quality_mode_title": "제목 후보",
    "quality_mode_none_auto": "AI 가 고칠 수 있는 부족한 곳은 없어요.", "quality_mode_none_length": "분량은 이미 충분해요.", "quality_mode_none_structure": "소제목·문단 짜임은 이미 충분해요.",
    "quality_mode_none_intro": "도입부는 이미 괜찮아요.", "quality_mode_none_title": "제목은 이미 괜찮아요.",
    "quality_mode_unmeasured": "아직 재지 못해서 고를 수 없어요.", "quality_mode_unmeasured_why": "고를 수 없어요. {why}", "quality_mode_na": "이 항목은 AI 로 보완하는 일이 아니에요.",
    # 넘침 — 부족은 있지만 줄이거나 합쳐야만 풀려서(AI 보완은 더하거나 새로 쓰는 일만 한다) 고를 수 없을 때
    "quality_mode_toomuch_auto": "더해서 채울 곳은 없어요. 넘치는 부분은 직접 줄여 주세요.", "quality_mode_toomuch_length": "분량이 이미 충분히 많아요.", "quality_mode_toomuch_structure": "소제목이 이미 충분히 많아요.",
    # 보완 요약 — 제목과 한 줄의 틀
    "quality_summary_title_some": "이런 부분이 보완됐어요", "quality_summary_title_none": "점검표에서 달라진 곳을 찾지 못했어요", "quality_summary_worse_title": "이런 부분은 더 부족해졌어요",
    "quality_summary_state": "{name}: {before} → {after}", "quality_summary_skipped": "재지 못해서 견주지 못한 항목이 {n}개 있어요.",
    "quality_verb_up": "늘었어요", "quality_verb_down": "줄었어요",
    # 숫자가 달라진 곳의 말 — 개수·길이 꼴(앞뒤 값과 늘었어요/줄었어요가 들어간다)
    "quality_delta_chars": "분량 {before}자 → {after}자 {verb}", "quality_delta_headings": "소제목 {before}개 → {after}개 {verb}", "quality_delta_paragraphs": "문단 {before}개 → {after}개 {verb}",
    "quality_delta_longest_paragraph": "가장 긴 문단 {before}자 → {after}자 {verb}", "quality_delta_first_chars": "첫 문단 {before}자 → {after}자 {verb}",
    "quality_delta_cliche_hits": "상투적인 시작 표현 {before}곳 → {after}곳 {verb}", "quality_delta_dup_word": "같은 낱말 반복 {before}곳 → {after}곳 {verb}",
    "quality_delta_dup_sentence": "같은 문장 반복 {before}곳 → {after}곳 {verb}", "quality_delta_broken": "깨진 문자 {before}곳 → {after}곳 {verb}",
    "quality_delta_invisible": "보이지 않는 글자 {before}곳 → {after}곳 {verb}", "quality_delta_control": "제어 문자 {before}곳 → {after}곳 {verb}", "quality_delta_entity": "HTML 표시 {before}곳 → {after}곳 {verb}",
    "quality_delta_fence": "코드 블록 표시 {before}곳 → {after}곳 {verb}", "quality_delta_placeholder": "자리표시 {before}곳 → {after}곳 {verb}", "quality_delta_leak_hits": "AI 말투 흔적 {before}곳 → {after}곳 {verb}",
    "quality_delta_violations": "지어낸 것으로 보이는 표현 {before}곳 → {after}곳 {verb}", "quality_delta_reviews": "확인이 필요한 표현 {before}곳 → {after}곳 {verb}",
    "quality_delta_flagged_sentences": "단정하는 문장 {before}곳 → {after}곳 {verb}", "quality_delta_title_chars": "제목 길이 {before}자 → {after}자 {verb}",
    "quality_delta_ban_hits": "제목의 금지 표현 {before}곳 → {after}곳 {verb}", "quality_delta_forbidden_hits": "이 블로그에서 쓰지 않기로 한 제목 표현 {before}곳 → {after}곳 {verb}",
    "quality_delta_items_outside": "내 글과 다른 말투 항목 {before}개 → {after}개 {verb}", "quality_delta_missing": "넣기로 한 문장 중 빠진 것 {before}개 → {after}개 {verb}",
    "quality_delta_secret_findings": "비밀 값으로 보이는 것 {before}곳 → {after}곳 {verb}", "quality_delta_personal_numbers": "주민·카드 번호처럼 보이는 숫자 {before}곳 → {after}곳 {verb}",
    # 닮은 정도 — 천분율을 백분율 정수로 보여 준다
    "quality_delta_overall_permille": "다른 글과 닮은 정도 {before}% → {after}% {verb}", "quality_delta_body_permille": "본문 닮은 정도 {before}% → {after}% {verb}",
    "quality_delta_title_permille": "제목 닮은 정도 {before}% → {after}% {verb}", "quality_delta_intro_permille": "도입부 닮은 정도 {before}% → {after}% {verb}",
    # 있다/없다 꼴(0 에서 1 로, 1 에서 0 으로)
    "quality_delta_lists_up": "목록이 생겼어요", "quality_delta_lists_down": "목록이 없어졌어요", "quality_delta_keyword_in_head_up": "핵심 키워드가 앞부분에 들어갔어요",
    "quality_delta_keyword_in_head_down": "핵심 키워드가 앞부분에서 빠졌어요", "quality_delta_in_season_up": "글의 시기가 맞아졌어요", "quality_delta_in_season_down": "글의 시기가 맞지 않게 됐어요",
    "quality_delta_local_path_up": "이 컴퓨터의 폴더 경로가 들어갔어요", "quality_delta_local_path_down": "이 컴퓨터의 폴더 경로가 없어졌어요",
}

# 숫자가 달라진 곳을 말로 바꾸는 이름 — 이름이 여기 없는 잰 값(문맥용 숫자)은 요약에 쓰지 않는다. 종류: count 는 개수·길이, permille 는 천분율(백분율 정수로), flag 는 0/1
DELTA_KINDS = {
    "chars": "count", "headings": "count", "paragraphs": "count", "longest_paragraph": "count", "first_chars": "count", "cliche_hits": "count", "dup_word": "count", "dup_sentence": "count", "broken": "count",
    "invisible": "count", "control": "count", "entity": "count", "fence": "count", "placeholder": "count", "leak_hits": "count", "violations": "count", "reviews": "count", "flagged_sentences": "count",
    "title_chars": "count", "ban_hits": "count", "forbidden_hits": "count", "items_outside": "count", "missing": "count", "secret_findings": "count", "personal_numbers": "count",
    "overall_permille": "permille", "body_permille": "permille", "title_permille": "permille", "intro_permille": "permille",
    "lists": "flag", "keyword_in_head": "flag", "in_season": "flag", "local_path": "flag",
}
# 요약에 쓰지 않는 잰 값(문맥용 — 달라져도 '보완'이 아니다): 점검표가 담지만 말로 바꾸지 않는 이름
UNTOLD_MEASURES = ("sensitive_sentences", "compared", "skipped", "today_month", "given", "included", "items_compared")
MAX_PARTS = 4                    # 한 지표 줄에 붙는 숫자 말의 수(길어지지 않게 — 잰 값 순서로 앞에서부터)


class SummaryLine(NamedTuple):
    metric: int                      # 이 줄이 말하는 지표 번호(화면이 그 줄을 강조하는 데 쓴다)
    text: str                        # 지표 이름·숫자·고정 말뿐인 한 줄 — '분량 1,420자 → 1,910자 늘었어요 · 소제목 2개 → 4개 늘었어요'


class ChangeSummary(NamedTuple):
    """보완 요약 — `title` 아래 `improved` 줄들, 더 나빠진 곳이 있으면 `worse_title` 아래 `worse` 줄들. 모두 지표 이름·숫자·고정 말뿐이다(줄 하나가 지표 하나)."""
    title: str                       # 나아진 곳이 있으면 '이런 부분이 보완됐어요', 없으면 '점검표에서 달라진 곳을 찾지 못했어요'
    improved: tuple                  # `SummaryLine` 들 — 지표 번호 순
    worse_title: str                 # 더 나빠지거나 새로 생긴 곳이 없으면 ''
    worse: tuple                     # `SummaryLine` 들
    skipped: str                     # 재지 못해서 견주지 못한 지표가 있으면 그 알림 한 줄, 없으면 ''


def _need(table_key):
    try:
        return QUALITY_T[table_key]
    except KeyError:
        raise ValueError("모르는 코드라 문구를 찾지 못했다") from None


def _check(value, allowed):
    if not isinstance(value, str) or value not in allowed:
        raise ValueError("모르는 코드라 문구를 찾지 못했다")
    return value


def metric_name(metric):
    """지표 번호(1에서 15) → 이름."""
    if not isinstance(metric, int) or isinstance(metric, bool) or metric not in _q.METRICS:
        raise ValueError("지표 번호는 1에서 15 사이여야 한다")
    return QUALITY_T["quality_metric_" + _q.METRIC_KEYS[metric]]


def state_label(state):
    """상태 코드 → 작은 이름표('충분'·'부족'·'참고 신호'·'재지 못함'·'해당 없음')."""
    return QUALITY_T["quality_state_" + _check(state, _q.STATES)]


def state_line(state):
    """상태 코드 → 한 문장('문제 없어요' …)."""
    return QUALITY_T["quality_state_" + _check(state, _q.STATES) + "_line"]


def level_label(level, *, line=False):
    """부족의 단계 → '경고'·'권장'(`line=True` 면 한 문장). 단계가 없으면(`''`) 빈 글."""
    if _check(level, _q.LEVELS) == _q.LEVEL_NONE:
        return ""
    return QUALITY_T["quality_level_" + level + ("_line" if line else "")]


def ai_help_label(mark, *, long=False):
    """`AI 도움` 표지 → 짧은 이름표(`long=True` 면 긴 설명)."""
    return QUALITY_T["quality_ai_" + _check(mark, _q.AI_VALUES) + ("_long" if long else "")]


def unknown_reason_text(reason):
    """재지 못한 이유 코드 → 한 문장."""
    return QUALITY_T["quality_unknown_" + _check(reason, _q.REASONS)]


def na_text(metric):
    """'해당 없음' 인 지표의 한 문장 — 시기 맞음은 사계절 주제라서라고 말하고, 나머지는 일반 문장."""
    if not isinstance(metric, int) or isinstance(metric, bool) or metric not in _q.METRICS:
        raise ValueError("지표 번호는 1에서 15 사이여야 한다")
    return QUALITY_T["quality_na_season"] if metric == _q.SEASON else QUALITY_T["quality_state_na_line"]


def note_text(code):
    """알림 코드 → 한 문장(알려진 한계·건너뛴 점검)."""
    return QUALITY_T["quality_note_" + _check(code, _q.NOTES)]


def mode_label(mode):
    """보완 방식 항목 키 → 이름."""
    return QUALITY_T["quality_mode_" + _check(mode, _q.MODES)]


def mode_reason_text(availability):
    """`quality.ModeAvailability` → 쓸 수 없을 때(회색)의 이유 한 문장. 쓸 수 있으면 빈 글."""
    if not isinstance(availability, _q.ModeAvailability):
        raise ValueError("보완 방식 가능 여부(ModeAvailability)여야 한다")
    mode, reason = _check(availability.mode, _q.MODES), _check(availability.reason, _q.MODE_REASONS)
    if reason == _q.MODE_REASON_NONE:
        return ""
    if reason == _q.MODE_REASON_NO_SHORTFALL:
        return QUALITY_T["quality_mode_none_" + mode]
    if reason == _q.MODE_REASON_NOT_APPLICABLE:
        return QUALITY_T["quality_mode_na"]
    if reason == _q.MODE_REASON_TOO_MUCH:
        return _need("quality_mode_toomuch_" + mode)
    if _check(availability.detail, ("", *_q.REASONS)):
        return QUALITY_T["quality_mode_unmeasured_why"].format(why=unknown_reason_text(availability.detail))
    return QUALITY_T["quality_mode_unmeasured"]


# ---- 보완 요약 -----------------------------------------------------------------------------------------------------------------
def _number(value):
    return format(value, ",")


def _percent(permille):
    return (permille + 5) // 10                       # 천분율 → 백분율 정수(반올림) — 시험이 경계로 못박는다


def delta_text(delta):
    """`quality.Delta`(이름·전·후) → 숫자 말 한 줄 — 요약에 쓰지 않는 이름이거나 보이는 숫자가 같으면(백분율로 줄였더니 같은 경우 포함) 빈 글. 글 문장이 아니라 이름·숫자만 받는다."""
    if not isinstance(delta, _q.Delta) or not isinstance(delta.name, str) or not all(isinstance(number, int) and not isinstance(number, bool) for number in (delta.before, delta.after)):
        raise ValueError("숫자가 달라진 곳(Delta)이어야 한다")
    kind = DELTA_KINDS.get(delta.name)
    if kind is None or delta.before == delta.after:
        return ""
    if kind == "flag":
        if delta.before not in (0, 1) or delta.after not in (0, 1):
            return ""
        return QUALITY_T["quality_delta_" + delta.name + ("_up" if delta.after > delta.before else "_down")]
    before, after = (delta.before, delta.after) if kind == "count" else (_percent(delta.before), _percent(delta.after))
    if before == after:                                   # 천분율이 달라도 백분율 정수가 같으면 '70% → 70% 늘었어요' 가 되므로 말하지 않는다
        return ""
    verb = QUALITY_T["quality_verb_up" if delta.after > delta.before else "quality_verb_down"]
    return QUALITY_T["quality_delta_" + delta.name].format(before=_number(before), after=_number(after), verb=verb)


def change_line(change):
    """`quality.MetricChange` → 요약 한 줄(숫자 말들을 ' · ' 로 이은 글) — 숫자 말이 하나도 없으면 상태 이름표가 어떻게 달라졌는지만 말한다(앞에 지표 이름). 비교 못함·그대로면 빈 글."""
    if not isinstance(change, _q.MetricChange):
        raise ValueError("지표 변화(MetricChange)여야 한다")
    if change.kind not in (_q.CHANGE_IMPROVED, _q.CHANGE_WORSE, _q.CHANGE_NEW):
        return ""
    parts = [text for text in (delta_text(delta) for delta in change.deltas) if text][:MAX_PARTS]
    if not parts:
        return QUALITY_T["quality_summary_state"].format(name=metric_name(change.metric), before=state_label(change.before_state), after=state_label(change.after_state))
    return " · ".join(parts)


def _lines(changes):
    return tuple(SummaryLine(item.metric, text) for item, text in ((item, change_line(item)) for item in changes) if text)


def summarize(comparison):
    """`quality.Comparison`(보완 전·후 점검표를 견준 것) → `ChangeSummary` — '이런 부분이 보완됐어요' 문장들의 **유일한 재료**."""
    if not isinstance(comparison, _q.Comparison) or not isinstance(comparison.changes, tuple) or not all(isinstance(item, _q.MetricChange) for item in comparison.changes):
        raise ValueError("점검표 비교(Comparison)여야 한다")
    improved = _lines(item for item in comparison.changes if item.kind == _q.CHANGE_IMPROVED)
    worse = _lines(item for item in comparison.changes if item.kind in (_q.CHANGE_WORSE, _q.CHANGE_NEW))
    unknown = sum(1 for item in comparison.changes if item.kind == _q.CHANGE_UNKNOWN)
    return ChangeSummary(QUALITY_T["quality_summary_title_some" if improved else "quality_summary_title_none"], improved, QUALITY_T["quality_summary_worse_title"] if worse else "", worse,
                         QUALITY_T["quality_summary_skipped"].format(n=unknown) if unknown else "")


__all__ = ["ChangeSummary", "DELTA_KINDS", "MAX_PARTS", "QUALITY_T", "SummaryLine", "UNTOLD_MEASURES", "ai_help_label", "change_line", "delta_text", "level_label", "metric_name", "mode_label", "mode_reason_text", "na_text", "note_text",
           "state_label", "state_line", "summarize", "unknown_reason_text"]
