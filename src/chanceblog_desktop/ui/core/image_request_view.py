"""'크루에 이미지 요청'(2단계 초안 작성)의 화면 쪽 규칙 — 순수 파이썬(파일·서비스·시계·네트워크·무작위 없음).

`ImageRequestBoard` 가 이 초안의 크루 이미지 요청 상태와 확인 창의 고르기(스타일·소제목)를 들고, 화면이 그대로 그릴 뷰모델을 만든다.
  · 상태 — `idle` · `queued`(요청 보냄) · `in_progress`(크루가 만드는 중) · `completed`(도착해 사진 정리에 넣음) · `failed`(만들지 못함) · `timeout`(10분 지남) · `invalid`(받은 결과·파일을 확인할 수 없음).
    대기·진행 중에는 새 요청을 막고, 완료·실패·시간 초과·확인 불가일 때만 `다시 요청`(늘 새 요청 번호 = 새 폴더, 앞 폴더는 보존)을 연다.
  · 실패 원인 — 실패하면 단계(`경로 검증`·`요청 내용 검사`·`요청 저장`·`응답 대기`·`결과 읽기`·`이미지 생성`)와 오류 종류·시각만 기억한다(닫힌 목록의 값 — 문장·경로·요청 글·비밀값은 없다). `cause` 한 줄로 보이고, 같은 초안이면 `바로 다시 시도` 로 확인 창 없이 다시 보낸다(늘 새 요청 번호).
  · 확인 창 고르기 — 스타일 넷 중 하나(기본 `clean-info`), 소제목 그림은 최대 2장(`MAX_SECTIONS`)까지 고르고 나머지는 대표(썸네일) 1장이다. 모두 1~3장.
  · 뷰모델에는 경로·요청 번호·파일 이름이 없다 — 상태 한 줄·단추 글·꺼진 까닭·확인 창의 고르기뿐이다. 크루가 보낸 대체 글(alt)은 화면이 아니라 사진 정리로만 간다.
"""
from __future__ import annotations

from ...content import image_request as ir
from .text import T

PRESET_TEXT_KEYS = {ir.PRESET_NATURAL: "pho_crew_preset_natural_snapshot", ir.PRESET_EDITORIAL: "pho_crew_preset_editorial_photo", ir.PRESET_DIAGRAM: "pho_crew_preset_simple_diagram",
                    ir.PRESET_MINIMAL: "pho_crew_preset_minimal_illustration"}
PRESET_DESC_KEYS = {ir.PRESET_NATURAL: "pho_crew_preset_desc_natural_snapshot", ir.PRESET_EDITORIAL: "pho_crew_preset_desc_editorial_photo", ir.PRESET_DIAGRAM: "pho_crew_preset_desc_simple_diagram",
                    ir.PRESET_MINIMAL: "pho_crew_preset_desc_minimal_illustration"}
STATE_TONES = {"idle": "slate", "queued": "blue", "in_progress": "blue", "completed": "green", "failed": "orange", "timeout": "orange", "invalid": "orange"}
ACTIVE_STATES = ("queued", "in_progress")
RETRY_STATES = ("completed", "failed", "timeout", "invalid")
RETRY_DIRECT_STATES = ("failed", "timeout", "invalid")                # `바로 다시 시도` 를 보이는 상태(실패 원인이 남은 유휴 상태도 포함한다 — `retry_shown`)
KNOWABLE_STATES = ("idle",) + ACTIVE_STATES + RETRY_STATES


def preset_label(preset):
    """그림 스타일 열쇠 → 보이는 이름(모르는 값은 빈 글)."""
    key = PRESET_TEXT_KEYS.get(preset)
    return T[key] if key else ""


def preset_description(preset):
    """그림 스타일 열쇠 → 한 줄 설명(모르는 값은 빈 글)."""
    key = PRESET_DESC_KEYS.get(preset)
    return T[key] if key else ""


class ImageRequestBoard:
    """이 초안의 크루 이미지 요청 상태·확인 창 고르기 — 저장하지 않는다(상태는 메모리에만 있다)."""

    def __init__(self):
        self.clear()

    def clear(self):
        """새 초안·화면 떠남·저장한 초안 열기 — 요청 상태와 확인 창 고르기를 모두 비운다."""
        self.state = "idle"
        self.request_id = ""
        self.request = None
        self.requested_at = ""
        self.imported = 0
        self.refused = 0
        self.ask = None
        self.root_fix = ""
        self.root_note = ""
        self.failure = None                                  # 마지막 실패 기록(`stage`·`kind`·`at` — 닫힌 목록의 값과 시각뿐)

    # ---- 실패 원인 ----
    def note_failure(self, record):
        """실패 기록(`stage`·`kind`·`at`)을 기억한다 — 닫힌 목록의 값과 시간대 있는 시각만 받는다 → `ok`·`refused`."""
        if not isinstance(record, dict):
            return "refused"
        checked = ir.failure_record(record.get("stage"), record.get("kind"), record.get("at"))
        if checked is None:
            return "refused"
        self.failure = checked
        return "ok"

    def clear_failure(self):
        """실패 원인을 지운다 — 새 요청을 보내거나 상자가 다시 돌기 시작했을 때."""
        self.failure = None

    def cause_text(self):
        """실패 원인 한 줄(`실패 단계: 요청 저장 · 오류 종류: 파일 쓰기 실패 · 시각: 2027-01-02 23:58:12`) — 없으면 빈 글."""
        return ir.failure_text(self.failure) if self.failure else ""

    def retry_shown(self):
        """`바로 다시 시도` 단추를 보이는가 — 실패·시간 초과·확인 불가 상태이거나, 보내다 실패해 실패 원인이 남은 유휴 상태다."""
        return self.state in RETRY_DIRECT_STATES or (self.state == "idle" and self.failure is not None)

    # ---- 확인 창 고르기 ----
    def reset_ask(self, headings=()):
        """확인 창을 연다 — 이 초안의 소제목 목록(최대 12개)으로 고르기 칸을 새로 만든다(기본 스타일 `clean-info`, 고른 소제목 없음)."""
        found = []
        for value in (headings or ()):
            if isinstance(value, str) and value.strip() and value not in found and len(value) <= ir.MAX_HEADING:
                found.append(value.strip())
            if len(found) >= ir.MAX_HEADINGS:
                break
        self.ask = {"preset": ir.DEFAULT_PRESET, "headings": found, "selected": []}
        return self.ask

    def close_ask(self):
        self.ask = None

    @property
    def asking(self):
        return self.ask is not None

    def set_preset(self, preset):
        if self.ask is None or preset not in ir.PRESETS:
            return "refused"
        self.ask["preset"] = preset
        return "ok"

    def toggle_heading(self, index):
        """소제목 그림 하나를 고르거나 푼다 → `ok`·`unchanged`·`full`(이미 2장)·`refused`."""
        if self.ask is None or not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(self.ask["headings"]):
            return "refused"
        if index in self.ask["selected"]:
            self.ask["selected"].remove(index)
            return "ok"
        if len(self.ask["selected"]) >= ir.MAX_SECTIONS:
            return "full"
        self.ask["selected"].append(index)
        return "ok"

    def selection(self):
        """지금 고른 값 — `(그림 스타일, 고른 소제목 글들)`(확인 창이 닫혀 있으면 `(None, ())`)."""
        if self.ask is None:
            return None, ()
        return self.ask["preset"], tuple(self.ask["headings"][index] for index in sorted(self.ask["selected"]))

    def count(self):
        _style, chosen = self.selection()
        return 1 + len(chosen)

    # ---- 상태 ----
    @property
    def active(self):
        """아직 끝나지 않아 더 기다리는 중인가(대기·진행)."""
        return self.state in ACTIVE_STATES

    def remember(self, request):
        """보낸 요청(또는 복원한 요청)을 기억한다 — 상태는 요청 시각 기준 `queued` 로 시작한다(복원은 `apply_state` 가 바로 맞춘다)."""
        if not isinstance(request, dict):
            return "refused"
        self.request_id = str(request.get("request_id", ""))
        self.request = dict(request)
        self.requested_at = str(request.get("requested_at", ""))
        self.imported = 0
        self.refused = 0
        self.state = "queued"
        self.ask = None
        self.clear_root_fix()
        self.clear_failure()
        return "ok"

    def apply_state(self, state, failure=None):
        """공급자가 본 상태로 바꾼다 → `ok`·`stale`(다른 요청)·`refused`(모르는 상태). `failure` 가 오면 실패 원인으로 기억한다(대기·진행·완료로 바뀌면 지운다)."""
        if state not in KNOWABLE_STATES:
            return "refused"
        self.state = state
        if failure is not None:
            self.note_failure(failure)
        elif state in ("queued", "in_progress", "completed"):
            self.clear_failure()
        return "ok"

    def apply_import(self, added, refused):
        """완료된 그림 파일을 사진 정리에 넣은 결과 — `added`(넣은 수)·`refused`(검증·검사에 걸려 못 넣은 수)."""
        self.imported = max(0, int(added))
        self.refused = max(0, int(refused))
        if self.imported > 0:
            self.state = "completed"
        elif self.refused > 0:
            self.state = "invalid"
        return "ok"

    def send_failed(self):
        """요청을 보내지 못했다 — 다시 `idle`(요청 번호 없음)로 되돌려 바로 다시 보낼 수 있게 한다. 실패 원인도 지운다(부른 쪽이 그 경우 `note_failure` 로 다시 적는다)."""
        self.state = "idle"
        self.request_id = ""
        self.request = None
        self.requested_at = ""
        self.imported = 0
        self.refused = 0
        self.clear_root_fix()
        self.clear_failure()

    def offer_root_fix(self, path, message=""):
        """요청 폴더를 쓸 수 없어 실패했다 — 사용자가 눌러 바꿀 수 있는 대체 폴더와 안내를 기억한다(설정 파일은 아직 그대로다)."""
        text = path.strip() if isinstance(path, str) else ""
        self.root_fix = text
        self.root_note = message.strip() if isinstance(message, str) else ""
        return "ok" if text else "refused"

    def clear_root_fix(self):
        """대체 폴더 제안·안내를 지운다 — 요청을 보내거나 사용자가 폴더를 바꿨을 때."""
        self.root_fix = ""
        self.root_note = ""
        return "ok"

    # ---- 뷰모델 ----
    def status_text(self):
        """지금 상태를 사용자에게 보일 한 줄(모르는 상태는 빈 글)."""
        state = self.state
        if state == "queued":
            return T["pho_crew_queued"]
        if state == "in_progress":
            return T["pho_crew_in_progress"]
        if state == "completed":
            if self.refused:
                return T["pho_crew_completed_partial"].format(n=self.imported, m=self.refused)
            return T["pho_crew_completed"].format(n=self.imported)
        if state == "failed":
            return T["pho_crew_failed"]
        if state == "timeout":
            return T["pho_crew_timeout"]
        if state == "invalid":
            return T["pho_crew_unverified"]
        return ""

    def card(self, *, allow=True, retry_ready=False):
        """'사진' 카드 안의 크루 요청 뷰모델 — 상태 한 줄·실패 원인·단추·꺼진 까닭·안내. `allow` 는 지금 요청 창을 열 수 있는가(초안이 있고 만드는 중이 아닐 때), `retry_ready` 는 같은 초안을 바로 다시 보낼 수 있는가다(단추를 켤지 정한다).
        폴더를 쓸 수 없어 실패했으면 시도한 경로·이유(`text`)와 바꿀 수 있는 폴더(`fix_note`)·`이 폴더로 바꾸기` 단추(`fix`)를 보인다."""
        text = self.status_text()
        tone = STATE_TONES.get(self.state, "slate")
        if not text and self.state == "idle" and (self.root_note or self.cause_text()):
            text = self.root_note or self.cause_text()
            tone = "orange"
        retry = self.state in RETRY_STATES
        enabled = bool(allow) and self.state not in ACTIVE_STATES
        fix_visible = bool(self.root_fix)
        cause = self.cause_text()
        shown = self.retry_shown() and bool(allow)
        return {"state": self.state, "text": text, "tone": tone, "a11y": T["pho_crew_state_a11y"].format(text=text) if text else "",
                "button": T["pho_crew_btn_again"] if retry else T["pho_crew_btn"], "button_a11y": T["pho_crew_again_a11y"] if retry else T["pho_crew_btn_a11y"],
                "enabled": enabled, "why": T["pho_crew_waiting_why"] if self.state in ACTIVE_STATES else ("" if allow else T["pho_crew_need_draft"]), "note": T["pho_crew_note"],
                "active": self.active, "dismiss": {"text": T["pho_crew_close_btn"], "a11y": T["pho_crew_close_a11y"], "visible": self.state == "timeout"},
                "fix": {"visible": fix_visible, "text": T["pho_crew_fix_btn"], "enabled": fix_visible and self.state not in ACTIVE_STATES,
                        "a11y": T["pho_crew_fix_a11y"].format(path=self.root_fix) if fix_visible else ""},
                "fix_note": T["pho_crew_fix_note"].format(path=self.root_fix) if fix_visible else "",
                "cause": cause, "cause_a11y": T["pho_crew_state_a11y"].format(text=cause) if cause else "",
                "retry": {"visible": shown, "enabled": shown and bool(retry_ready) and self.state not in ACTIVE_STATES, "text": T["pho_crew_retry_btn"], "a11y": T["pho_crew_retry_a11y"]}}      # 시간 초과 때만 `닫기`(D-1206)

    def dialog(self):
        """확인 창의 뷰모델 — 열려 있지 않으면 None. 스타일 칩 넷·소제목 고르기(최대 2장)·요청할 장수·단추 글."""
        if self.ask is None:
            return None
        preset, chosen = self.selection()
        room = len(self.ask["selected"]) < ir.MAX_SECTIONS
        items = [{"index": index, "text": heading, "selected": index in self.ask["selected"], "enabled": index in self.ask["selected"] or room,
                  "a11y": T["pho_crew_heading_a11y"].format(heading=heading)} for index, heading in enumerate(self.ask["headings"])]
        return {"title": T["pho_crew_dialog_title"], "intro": T["pho_crew_intro"], "style_title": T["pho_crew_style_title"],
                "styles": [{"id": name, "label": preset_label(name), "active": name == preset, "a11y": T["pho_crew_style_a11y"].format(name=preset_label(name))} for name in ir.PRESETS],
                "format_note": T["pho_crew_format_note"], "style_desc": preset_description(preset), "negative_note": T["pho_crew_negative_note"],
                "headings": {"title": T["pho_crew_headings_title"], "note": T["pho_crew_headings_note"] if items else T["pho_crew_headings_empty"], "items": items,
                             "full": T["pho_crew_heading_full"] if not room else ""},
                "count_text": T["pho_crew_count"].format(n=1 + len(chosen)), "ok": T["pho_crew_ok"], "cancel": T["pho_crew_cancel"]}


__all__ = ["ACTIVE_STATES", "ImageRequestBoard", "PRESET_DESC_KEYS", "PRESET_TEXT_KEYS", "RETRY_DIRECT_STATES", "RETRY_STATES", "STATE_TONES", "preset_description", "preset_label"]
