"""AI 글쓰기 길의 '점검표 → 보완 항목' 접착제(AI-1c, 순수 계산) — 점검표(`content/quality.py`)의 결과를 요청서의 보완 항목(`assist/request.py` 의 `Improvement`)과 화면의 점검표 카드 값으로 바꾼다.

이 파일은 파일·접속·시계·스레드가 없는 **계산뿐**이다. `assist/` 를 가져오는 `assist/` 밖 소스 둘 가운데 하나다(다른 하나는 `ui/assist_adapter.py` — 문서 알람 (b), `tests/test_ai_writing_docs.py`).
점검표·요청서 규칙·숫자·문장은 고치지 않는다 — 불러 쓰기만 한다(문장은 `quality_text`·`assist/messages.py`·`assist_text` 가 가진 것 그대로).

규칙:
  · **항목 칸 값은 점검표가 잰 값에서만 온다**(`FIELD_SOURCES` 표가 칸마다 출처를 적는다). 점검표 결과에서 읽지 못한 칸·값의 범위가 요청서 쪽(`_render_item`)이 받는 범위를 벗어나는 칸은 항목을 **만들지 않는다**(만들었다가 요청서가 '보완 항목 값' 으로 거절하게 두지 않는다).
  · 자동 방식은 `shortfall_order` 가 준 차례에서 요청서가 줄로 만들 수 있는 지표(`FORMABLE` 분량·구조·도입부·제목)만 차례로 고른다. 개별 방식은 그 지표 하나다. 사용자 부탁(`free`)은 요청서 쪽이 더한다 — 이 파일은 더하지 않는다.
  · 핵심 키워드는 항목에 싣지 않는다(비워 두면 요청서가 글 정보의 첫 핵심 키워드를 쓴다 — 같은 값이 두 곳에서 어긋나지 않게). 핵심 키워드가 하나도 없으면 요청서 전체가 '재료가 모자라요' 로 거절된다.
  · 못 잰 지표(`재지 못함`)는 '충분' 이 되지 않는다 — 점검표 그대로 '재지 못함' 으로 보이고 방식은 회색이다.
  · '고칠 곳 없음' 은 둘이다: 부족이 **전혀 없으면** 기존 `NOTHING_TO_IMPROVE` 문장, 부족은 있으나 AI 가 더하거나 새로 써서 고칠 수 있는 것이 없으면(줄이기만 하면 풀리거나 요청서 줄이 없는 지표뿐) `assist_nothing_fixable`.
"""
from __future__ import annotations

from typing import NamedTuple

from ..assist import messages as _messages
from ..assist import request as _req
from ..content import quality as _q
from ..content import quality_rules as _rules
from .core import quality_text as _qt
from .core.text import T

# 읽기 전용(mappingproxy)인 점검표 표는 복사해서 쓴다 — `dict(표)` 만 되고 `json`·`deepcopy` 는 TypeError 다(AI-1a WIP7 호출 규칙)
METRIC_KEYS = dict(_q.METRIC_KEYS)
MODE_METRIC = dict(_q.MODE_METRIC)
REDUCE_ONLY = dict(_q.REDUCE_ONLY_SIGNALS)

FORMABLE = (_q.LENGTH, _q.STRUCTURE, _q.INTRO, _q.TITLE)           # 요청서가 줄로 만들 수 있는 보완 종류에 짝이 있는 지표 넷 — 9·12·13 은 보완 종류가 없다(`assist_not_wired`)
KIND_OF = {_q.LENGTH: _req.IMP_LENGTH, _q.STRUCTURE: _req.IMP_STRUCTURE, _q.INTRO: _req.IMP_INTRO, _q.TITLE: _req.IMP_TITLE}
TITLE_COUNT = 3                                                    # 제목 후보 수 — 초안이 만드는 제목 후보 수와 같다(`DraftBody.titles` 3개)

FORMED, NOTHING, NOT_FIXABLE, MODE_OFF, NOT_WIRED = "formed", "nothing", "not_fixable", "mode_off", "not_wired"
STATUSES = (FORMED, NOTHING, NOT_FIXABLE, MODE_OFF, NOT_WIRED)

# 칸마다 출처 — 시험이 이 표의 칸 이름이 `Improvement` 의 칸과 같음을 본다(보고서의 '칸마다 근거' 표가 이 글을 옮긴다)
FIELD_SOURCES = {
    _req.IMP_LENGTH: {
        "measured": "점검표 분량(1)이 잰 값 `chars`(공백 뺀 글자 수)",
        "target_low": "점검표 분량(1)의 기준 값 가운데 큰 쪽 — `max(profile.min_chars, draft_body.LOW_CHARS)`(점검표가 '충분' 을 가르는 바닥과 같다)",
        "target_high": "점검표 분량(1)의 기준 값 `profile.max_chars`",
        "add": "`target_low − measured`(1 미만이면 항목을 만들지 않는다)",
        "paragraph_max": "점검표 구조(2)의 기준 값 `profile.paragraph_max_chars`(구조를 못 쟀거나 네이버가 아니면 항목을 만들지 않는다)",
        "headings": "지금 글의 소제목 이름들 — `assist_merge.headings_of`(점검표의 소제목 수와 개수·순서가 같다는 일치 시험이 있다)",
    },
    _req.IMP_STRUCTURE: {
        "measured": "점검표 구조(2)가 잰 값 `headings`(지금 소제목 수)",
        "target_low": "점검표 구조(2)의 기준 값 `profile.subheading_min`",
        "add": "`min(target_low − measured, MAX_HEADINGS)`(신호 `headings_few` 일 때만 항목을 만든다)",
    },
    _req.IMP_INTRO: {
        "keyword": "비워 둔다 — 요청서가 글 정보의 첫 핵심 키워드로 채운다(`PostInfo.keywords` 가 유일한 출처)",
    },
    _req.IMP_TITLE: {
        "count": f"고정 {TITLE_COUNT}(초안이 만드는 제목 후보 수)",
        "title_max": "점검표 제목(10)의 기준 값 `profile.max_title_chars`",
        "keyword": "비워 둔다 — 요청서가 글 정보의 첫 핵심 키워드로 채운다",
    },
}


def _in(value, low, high):
    """정확한 `int`(참/거짓 아님)이고 `low` 이상 `high` 이하면 그 값, 아니면 None — 요청서(`_render_item`)가 받는 범위와 같은 모양으로 걸러 낸다(만들었다가 요청서가 거절하게 두지 않는다)."""
    return value if type(value) is int and low <= value <= high else None


# ---- 보완 항목 -----------------------------------------------------------------------------------------------------------------------
BIG = 1_000_000                                                    # 요청서가 받는 글자 수 칸의 상한(`assist/request.py` `_render_item`)


def _length_item(report, headings):
    result = report.result(_q.LENGTH)
    measured = _in(result.measure("chars"), 0, BIG)
    minimum, maximum, goal = (_in(result.basis_value(name), 0, BIG) for name in ("profile.min_chars", "profile.max_chars", "draft_body.LOW_CHARS"))
    cap = _in(report.result(_q.STRUCTURE).basis_value("profile.paragraph_max_chars"), 40, 2_000)
    if None in (measured, minimum, maximum, goal, cap):                    # 네이버 기준이 아니거나(Pages·Blogger) 분량·구조를 못 쟀다
        return None
    low = max(minimum, goal)
    add = _in(low - measured, 1, BIG)                                      # 이미 충분하면 더할 글자가 없다(1 미만)
    if add is None or maximum < low:
        return None
    return _req.Improvement(_req.IMP_LENGTH, metric=METRIC_KEYS[_q.LENGTH], measured=measured, target_low=low, target_high=maximum, add=add, headings=tuple(headings), paragraph_max=cap)


def _structure_item(report):
    result = report.result(_q.STRUCTURE)
    if _rules.STRUCT_HEADINGS_FEW not in result.signals:               # 목록·문단 길이 걸림은 요청서에 줄이 없다
        return None
    measured, low = _in(result.measure("headings"), 0, 1_000), _in(result.basis_value("profile.subheading_min"), 1, 1_000)
    if None in (measured, low):
        return None
    add = _in(min(low - measured, _req.MAX_HEADINGS), 1, _req.MAX_HEADINGS)
    if add is None:
        return None
    return _req.Improvement(_req.IMP_STRUCTURE, metric=METRIC_KEYS[_q.STRUCTURE], measured=measured, target_low=low, add=add)


def _intro_item(report):
    if report.result(_q.INTRO).state not in (_q.STATE_HINT, _q.STATE_LACKING):
        return None
    return _req.Improvement(_req.IMP_INTRO, metric=METRIC_KEYS[_q.INTRO])


def _title_item(report):
    result = report.result(_q.TITLE)
    if result.state != _q.STATE_LACKING:
        return None
    limit = _in(result.basis_value("profile.max_title_chars"), 10, 200)
    if limit is None:
        return None
    return _req.Improvement(_req.IMP_TITLE, metric=METRIC_KEYS[_q.TITLE], count=TITLE_COUNT, title_max=limit)


def item_for(report, metric, *, headings=()):
    """지표 하나의 보완 항목 — 만들 수 없으면 None. 칸 값은 `report`(점검표)가 잰 값에서만 읽는다(출처는 `FIELD_SOURCES`)."""
    if metric == _q.LENGTH:
        return _length_item(report, headings)
    if metric == _q.STRUCTURE:
        return _structure_item(report)
    if metric == _q.INTRO:
        return _intro_item(report)
    if metric == _q.TITLE:
        return _title_item(report)
    return None


# ---- 방식과 계획 ---------------------------------------------------------------------------------------------------------------------
class ModeState(NamedTuple):
    mode: str                # `quality.MODES` 중 하나
    enabled: bool            # 이 방식으로 보완 항목을 만들 수 있다
    status: str              # `FORMED`(만들 수 있다)·`NOTHING`·`NOT_FIXABLE`·`MODE_OFF`·`NOT_WIRED`
    reason: str              # 쓸 수 없을 때 이유 글(드롭다운 옆·눌리지 않는 단추 아래에 보인다), 쓸 수 있으면 ''
    items: tuple             # 만든 `Improvement` 들(차례 = 요청서의 보완 번호)
    metrics: tuple           # 항목마다의 지표 번호(같은 차례)


class Plan(NamedTuple):
    items: tuple
    metrics: tuple
    status: str              # `STATUSES`
    reason: str


def _nothing_text():
    return _messages.message(_messages.NOTHING_TO_IMPROVE).text


def _lacking_anywhere(report):
    return bool(report.with_state(_q.STATE_LACKING))


def mode_states(report, *, headings=()):
    """다섯 방식(`quality.MODES` 순서)의 쓸 수 있음·이유·항목 — 점검표의 `mode_availability` 에 '요청서가 줄로 만들 수 있나' 를 더한 것이다. 점검표 카드의 `modes` 와 `보완하기` 의 계획이 이 한 곳에서 나온다."""
    available = {item.mode: item for item in _q.mode_availability(report)}
    formed = {}
    for metric in FORMABLE:
        item = item_for(report, metric, headings=headings)
        if item is not None:
            formed[metric] = item
    states = []
    for mode in _q.MODES:
        avail = available[mode]
        if mode == _q.MODE_AUTO:
            chosen = tuple(metric for metric in avail.order if metric in formed)[:_req.MAX_ITEMS]
            if avail.available and chosen:
                states.append(ModeState(mode, True, FORMED, "", tuple(formed[metric] for metric in chosen), chosen))
            elif avail.reason in (_q.MODE_REASON_UNMEASURED, _q.MODE_REASON_TOO_MUCH):
                states.append(ModeState(mode, False, MODE_OFF, _qt.mode_reason_text(avail), (), ()))
            elif _lacking_anywhere(report):
                states.append(ModeState(mode, False, NOT_FIXABLE, T["assist_nothing_fixable"], (), ()))
            else:
                states.append(ModeState(mode, False, NOTHING, _nothing_text(), (), ()))
            continue
        metric = MODE_METRIC[mode]
        if avail.available and metric in formed:
            states.append(ModeState(mode, True, FORMED, "", (formed[metric],), (metric,)))
        elif avail.available:
            states.append(ModeState(mode, False, NOT_WIRED, T["assist_not_wired"], (), ()))
        else:
            states.append(ModeState(mode, False, MODE_OFF, _qt.mode_reason_text(avail), (), ()))
    return tuple(states)


def plan_for(report, mode, *, headings=()):
    """고른 방식의 계획 — 항목이 있으면 `FORMED`, 없으면 왜 없는지(`NOTHING`·`NOT_FIXABLE`·`MODE_OFF`·`NOT_WIRED`)와 이유 글. 모르는 방식은 ValueError."""
    if mode not in _q.MODES:
        raise ValueError("모르는 보완 방식이다")
    state = next(item for item in mode_states(report, headings=headings) if item.mode == mode)
    return Plan(state.items, state.metrics, state.status, state.reason)


# ---- 점검표 카드 ---------------------------------------------------------------------------------------------------------------------
def _line(result):
    if result.state == _q.STATE_UNKNOWN:
        return _qt.unknown_reason_text(result.reason)
    if result.state == _q.STATE_NA:
        return _qt.na_text(result.metric)
    return _qt.state_line(result.state)


def _hint(result, formed):
    """줄 아래 덧붙는 말 — 줄이기만 하면 풀리는 부족은 `assist_reduce_only`, AI 가 도울 수 있다는 표지인데 요청서 줄이 없는(또는 이 글에선 못 만드는) 부족·참고 신호는 `assist_not_wired`."""
    if result.ai_help not in (_q.AI_YES, _q.AI_CONDITIONAL):
        return ""
    if result.state == _q.STATE_LACKING:
        reduce_only = REDUCE_ONLY.get(result.metric, ())
        if result.signals and all(signal in reduce_only for signal in result.signals):
            return T["assist_reduce_only"]
    if result.state in (_q.STATE_LACKING, _q.STATE_HINT) and result.metric not in formed:
        return T["assist_not_wired"]
    return ""


def card_of(report, *, headings=()):
    """점검표 카드의 값 — `{counts, rows, notes, modes}`(보드가 읽는 모양). 호출하는 쪽이 `report`(손잡이)를 덧붙인다. 줄은 지표 번호 순이고 **줄마다 문장**(`state_line` 등)이 있어 배지만 붙지 않는다.
    알림 문구(`NOTE_…`)는 상태가 '충분' 이어도 줄에 싣는다(일부 규칙만 재는 지표를 '충분' 으로만 보이면 안 잰 규칙이 괜찮다고 읽힌다). 기본 기준 알림은 모든 줄에 같은 말이라 카드에 한 번만 싣는다."""
    formed = {metric for metric in FORMABLE if item_for(report, metric, headings=headings) is not None}
    rows, default_profile = [], False
    for result in report.results:
        default_profile = default_profile or _q.NOTE_DEFAULT_PROFILE in result.notes
        rows.append({
            "key": result.key, "number": result.metric, "name": _qt.metric_name(result.metric), "state": result.state, "state_label": _qt.state_label(result.state), "line": _line(result),
            "level": result.level, "level_label": _qt.level_label(result.level), "level_line": _qt.level_label(result.level, line=True),
            "help": _qt.ai_help_label(result.ai_help), "help_long": _qt.ai_help_label(result.ai_help, long=True),
            "notes": [_qt.note_text(code) for code in result.notes if code != _q.NOTE_DEFAULT_PROFILE], "hint": _hint(result, formed),
        })
    counts = {state: len(report.with_state(state)) for state in (_q.STATE_LACKING, _q.STATE_UNKNOWN, _q.STATE_OK, _q.STATE_HINT, _q.STATE_NA)}
    modes = [{"key": item.mode, "label": _qt.mode_label(item.mode), "enabled": item.enabled, "reason": item.reason} for item in mode_states(report, headings=headings)]
    return {"counts": counts, "rows": rows, "notes": [_qt.note_text(_q.NOTE_DEFAULT_PROFILE)] if default_profile else [], "modes": modes}


__all__ = ["FIELD_SOURCES", "FORMABLE", "FORMED", "KIND_OF", "METRIC_KEYS", "MODE_METRIC", "MODE_OFF", "ModeState", "NOTHING", "NOT_FIXABLE", "NOT_WIRED", "Plan", "REDUCE_ONLY", "STATUSES", "TITLE_COUNT", "card_of",
           "item_for", "mode_states", "plan_for"]
