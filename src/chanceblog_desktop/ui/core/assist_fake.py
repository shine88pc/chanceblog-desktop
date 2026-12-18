"""가짜 AI 글쓰기 공급자 — 시험과 예시 화면용(접속·파일·AI 가 없다). 진짜 공급자(`ui/assist_adapter.py` 의 `ServiceAssistProvider`)와 같은 겉모양(값 셋 + 호출 열 개)을 가진다.

겉모양(보드 `assist_view.AssistBoard` 가 읽는 것):
  · 값 셋(함수가 아니다) — `available`(앱이 AI 를 직접 부르는 길이 있나; 이 판의 진짜 공급자는 늘 거짓이라 복사 길이다)·`constants`(`ask_limit`·`max_rounds`·`label_first`·`label_extra`·`modes` 의 `(열쇠, 이름)` 다섯)·
    `actions`(단추 열쇠 열여덟 → 이름)·`sentences`(보드가 직접 찾는 상황 문장 여섯: 코드 → `{text, actions}`).
  · 호출 열 개 — 모두 **작업 스레드에서만** 불린다(`(…, progress, cancelled)`): `load_prefs`·`save_prefs`·`sync_ask`·`assess`·`prepare`·`recheck`·`read`·`ask`·`check_merged`·`summarize`.
    결과는 모두 사전(vm)이다 — 모양은 `ui/assist_adapter.py` 와 같다(어댑터 시험이 가짜와 모양을 견준다).

시험 도구: `calls`(불린 호출 기록 `FakeCall(이름, 스레드, 일감)`)·`script`(이름 → 일감을 받아 결과를 돌려주는 함수; 기본 동작을 바꾼다)·`errors`(이름 → 던질 예외)·`holds`(이름 → `threading.Event`; 켜질 때까지 기다린다, 취소되면 멈춘다).
글(제목·본문·요청서·붙인 답)은 `calls` 의 일감 안에만 있고 `repr` 에는 없다.
"""
from __future__ import annotations

import threading
from typing import NamedTuple

from . import assist_merge as am
from .jobs import JobCancelled
from .text import T

ASK_LIMIT = 300
MAX_ROUNDS = 4
LABEL_FIRST, LABEL_EXTRA = "보완하기", "추가 보완"
MODE_KEYS = ("auto", "length", "structure", "intro", "title")
ENOUGH_CHARS = 600                                          # 가짜 점검표가 '분량이 모자라다' 고 보는 경계(글자 수)

ACTIONS = {
    "copy": "복사", "edit": "직접 고치기", "settings": "설정으로", "place": "위치로 이동", "prompt": "프롬프트에 적기", "keep": "그대로 두기", "shorten": "줄여 쓰기", "later": "나중에 다시 보완하기",
    "paste": "답을 붙여 넣기", "recopy": "요청서 다시 복사", "view": "참고용으로만 보기", "extra": LABEL_EXTRA, "undo": "되돌리기", "save": "저장", "leave": "저장 안 하고 나가기", "continue": "계속 쓰기",
    "again": "다시 누르기", "retry": "다시 부탁",
}
SENTENCES = {
    "no_connection": {"text": "AI 연결 없이도 쓸 수 있어요. 요청서를 복사해서 쓰는 AI 에 붙여 넣으세요. AI 를 안 써도 아래 '직접 고치기' 로 계속할 수 있어요.", "actions": ("copy", "edit")},
    "nothing_to_improve": {"text": "지금은 보완할 곳이 눈에 띄지 않아요. 부탁할 말을 프롬프트에 적으면 그 말로 요청서를 만들어요.", "actions": ("prompt", "keep")},
    "empty_paste": {"text": "붙여 넣은 글이 비어 있어요. 글은 바뀌지 않았어요.", "actions": ("paste", "edit")},
    "cancelled": {"text": "취소했어요. 글은 바뀌지 않았어요.", "actions": ("retry", "edit")},
    "rounds_exhausted": {"text": "이 글은 추가 보완을 세 번 모두 썼어요. 직접 고치거나 '되돌리기' 로 돌아갈 수 있어요.", "actions": ("edit", "undo")},
    "save_confirm": {"text": "저장하면 AI 반영 전으로 되돌릴 수 없어요.", "actions": ("save", "leave", "continue")},
}
VERDICT_LABELS = {"pass": "통과", "review": "확인 권장", "block": "막힘"}          # 진짜 공급자가 싣는 판정 이름(`content/quality_rules.VERDICT_LABELS`)과 같다 — 어댑터 시험이 견준다(가짜로만 보던 화면이 진짜와 다른 말을 보이지 않게)


class FakeCall(NamedTuple):
    """불린 호출 하나 — 이름·불린 스레드·일감 값(시험이 본다). 글은 `repr` 에 없다."""
    name: str
    thread: object
    spec: object

    def __repr__(self):
        return f"FakeCall({self.name}, thread={getattr(self.thread, 'name', '?')})"


class FakeRequest:
    """가짜 요청서 손잡이 — 보드는 안을 모른다(어댑터의 진짜 손잡이도 같다). `text` 는 복사해 갈 글이고 글 원문은 싣지 않는다."""
    __slots__ = ("text", "round", "headings", "mode")

    def __init__(self, text, round_, headings, mode):
        self.text, self.round, self.headings, self.mode = text, round_, tuple(headings), mode

    def __repr__(self):
        return f"FakeRequest(round={self.round}, chars={len(self.text)})"


def make_item(number, label="분량 채우기", *, verdict="pass", selectable=True, blocked_text="", short=(), reasons=(), preview=(), titles=()):
    """읽은 결과의 항목 하나(vm) — 제안 하나의 카드가 그릴 값."""
    return {"number": number, "label": label, "verdict": verdict, "verdict_label": VERDICT_LABELS.get(verdict, ""), "selectable": selectable, "blocked_text": blocked_text,
            "short": list(short), "reasons": list(reasons), "preview": list(preview), "titles": list(titles)}


def make_piece(number, kind=am.PIECE_LENGTH, heading="", lines=("AI 가 더한 문단입니다.",), titles=(), problems=()):
    """합치기 조각 하나 — `heading` 아래에 `lines` 를 더한다(제목 후보면 `titles`)."""
    sections = () if titles else (am.Section(heading, tuple(am.Line(text) for text in lines)),)
    return am.Piece(number, kind, sections, tuple(titles), tuple(problems))


def reading_of(*parts, kind=am.KIND_NAVER, title_limit=40, block_codes=(), counts_line="", notes=(), cleaned=""):
    """읽은 결과(vm) — `parts` 는 `(조각, 항목)` 짝들. 조각은 `make_piece`, 항목은 `make_item`."""
    pieces = tuple(part[0] for part in parts)
    items = [part[1] for part in parts]
    return {"kind": kind, "title_limit": title_limit if kind == am.KIND_NAVER else None, "pieces": pieces, "items": items, "block_codes": tuple(block_codes), "counts_line": counts_line,
            "notes": list(notes), "cleaned": cleaned}


def default_reading(request):
    """요청서 손잡이에서 만든 기본 읽기 결과 — 첫 소제목(없으면 맨 앞) 아래에 문단 하나를 더하는 분량 제안 하나."""
    heading = request.headings[0] if getattr(request, "headings", ()) else ""
    piece = make_piece(1, am.PIECE_LENGTH, heading, ("AI 가 더한 문단입니다. 같은 이야기를 한 번 더 풀어 씁니다.",))
    return reading_of((piece, make_item(1, "분량 채우기", preview=("AI 가 더한 문단입니다.",))), counts_line="통과 1 · 막힘 0 · 확인 권장 0")


class FakeAssistProvider:
    """가짜 공급자 — 기본은 복사 길(`available` 거짓)이다. 모든 호출은 작업 스레드에서만 불려야 한다(기록이 스레드를 남긴다)."""
    constants = {"ask_limit": ASK_LIMIT, "max_rounds": MAX_ROUNDS, "label_first": LABEL_FIRST, "label_extra": LABEL_EXTRA, "modes": tuple((key, T["quality_mode_" + key]) for key in MODE_KEYS)}
    actions = ACTIONS
    sentences = SENTENCES

    def __init__(self, *, available=False):
        self.available = bool(available)
        self.calls = []
        self.script = {}
        self.errors = {}
        self.holds = {}
        self.prefs = {"on": False, "mode": MODE_KEYS[0], "ask": "", "tone_profile": "", "tone_profiles": [], "tone_profiles_broken": 0}
        self.saved = []                                    # `save_prefs` 로 받은 바뀐 칸들(시험이 본다)
        self._lock = threading.Lock()

    def __repr__(self):
        return f"FakeAssistProvider(available={self.available}, calls={len(self.calls)})"

    # ---- 시험 도구 ----
    def names(self, *wanted):
        """불린 호출 이름들(차례대로) — `wanted` 를 주면 그 이름만."""
        with self._lock:
            found = [call.name for call in self.calls]
        return [name for name in found if not wanted or name in wanted]

    def count(self, name):
        return self.names().count(name)

    def last(self, name):
        with self._lock:
            matching = [call for call in self.calls if call.name == name]
        return matching[-1] if matching else None

    def _call(self, name, spec, cancelled, default):
        with self._lock:
            self.calls.append(FakeCall(name, threading.current_thread(), spec))
        hold = self.holds.get(name)
        if hold is not None:
            while not hold.wait(0.005):
                if cancelled():
                    raise JobCancelled()
        error = self.errors.get(name)
        if error is not None:
            raise error
        script = self.script.get(name)
        return script(spec) if script is not None else default()

    # ---- 설정 값 넷 ----
    def load_prefs(self, progress, cancelled):
        return self._call("load_prefs", None, cancelled, lambda: dict(self.prefs))

    def save_prefs(self, change, progress, cancelled):
        def save():
            self.prefs.update(change)
            self.saved.append(dict(change))
            return dict(self.prefs)
        return self._call("save_prefs", dict(change), cancelled, save)

    def sync_ask(self, text, progress, cancelled):
        def check():
            if len(text) > ASK_LIMIT:
                return {"text": text, "problem": {"code": "ask_too_long", "text": f"프롬프트는 {ASK_LIMIT}자까지 쓸 수 있어요(지금 {len(text)}자).", "actions": [{"key": "shorten", "text": ACTIONS["shorten"]}], "where": None}}
            self.prefs["ask"] = text
            return {"text": text, "problem": None}
        return self._call("sync_ask", text, cancelled, check)

    # ---- 점검표 ----
    def _card(self, snap):
        body = snap.get("body", "") if isinstance(snap, dict) else ""
        short = len(body) < ENOUGH_CHARS
        rows = [{"key": "length", "number": 1, "name": "분량", "state": "lacking" if short else "ok", "state_label": "부족" if short else "충분", "line": "보완이 필요해요" if short else "문제 없어요",
                 "level": "warn" if short else "", "level_label": "경고" if short else "", "level_line": "이 블로그의 기준에 못 미쳐요" if short else "", "help": "AI 도움 일부", "help_long": "정해 둔 재료 안에서만 AI 가 도울 수 있어요",
                 "notes": [], "hint": ""}]          # 진짜 점검표 카드의 줄(`assist_plan.card_of`)과 같은 열세 칸 — 어댑터 시험이 칸 이름을 견준다
        modes = [{"key": key, "label": label, "enabled": True, "reason": ""} for key, label in self.constants["modes"]]
        for mode in modes:
            if mode["key"] == "length" and not short:
                mode["enabled"], mode["reason"] = False, T["quality_mode_none_length"]
        return {"counts": {"lacking": 1 if short else 0, "unknown": 0, "ok": 0 if short else 1, "hint": 0, "na": 0}, "rows": rows, "notes": [], "modes": modes, "report": ("fake-report", len(body))}

    def assess(self, spec, progress, cancelled):
        return self._call("assess", spec, cancelled, lambda: self._card(spec.get("snapshot")))

    # ---- 요청서 ----
    def prepare(self, spec, progress, cancelled):
        def make():
            snap = spec["snapshot"]
            headings = tuple(line.lstrip("# ").strip() for line in str(snap.get("body", "")).splitlines() if line.startswith("#"))
            ask = spec.get("ask", "")
            text = f"[가짜 요청서] 방식 {spec.get('mode')} · {spec.get('round')} 차" + (f" · 부탁: {ask}" if ask else "")
            request = FakeRequest(text, spec.get("round"), headings, spec.get("mode"))
            found = {"request": request, "preview": {"included": ("글 정보", "점검표"), "excluded": ("글 원문",), "text": text}}
            if spec.get("report") is None:                           # 진짜 공급자도 이 호출 안에서 새로 쟀을 때만 카드를 싣는다
                found["card"] = self._card(snap)
            return found
        return self._call("prepare", spec, cancelled, make)

    def recheck(self, spec, progress, cancelled):
        return self._call("recheck", spec, cancelled, lambda: {"ok": True, "text": spec["request"].text})

    def read(self, spec, progress, cancelled):
        def reading():
            if not str(spec.get("text", "")).strip():
                return {"message": {"code": "empty_paste", "text": SENTENCES["empty_paste"]["text"], "actions": [{"key": "paste", "text": ACTIONS["paste"]}], "where": None}}
            return {"reading": default_reading(spec["request"])}
        return self._call("read", spec, cancelled, reading)

    def ask(self, spec, progress, cancelled):
        return self._call("ask", spec, cancelled, lambda: {"reading": default_reading(spec["request"])})

    def check_merged(self, spec, progress, cancelled):
        return self._call("check_merged", spec, cancelled, lambda: {"ok": True})

    def summarize(self, spec, progress, cancelled):
        return self._call("summarize", spec, cancelled, lambda: {"title": "이런 부분이 보완됐어요", "lines": [{"metric": 1, "text": "분량이 늘었어요.", "kind": "up"}], "worse_title": "", "worse": [], "skipped": "", "none": False})


__all__ = ["ACTIONS", "ASK_LIMIT", "ENOUGH_CHARS", "FakeAssistProvider", "FakeCall", "FakeRequest", "LABEL_EXTRA", "LABEL_FIRST", "MAX_ROUNDS", "MODE_KEYS", "SENTENCES", "VERDICT_LABELS", "default_reading",
           "make_item", "make_piece", "reading_of"]
