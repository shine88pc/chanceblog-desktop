"""'쇼츠로 보내기'(② 초안 작성 화면)의 화면 쪽 규칙 — 순수 파이썬(파일·서비스·시계·네트워크·무작위 없음).

`ShortsBoard` 가 이 초안의 쇼츠 요청 상태와 확인 창의 요약을 들고, 화면이 그대로 그릴 뷰모델을 만든다.
  · 상태 — `idle` · `queued`(요청 보냄) · `in_progress`(크루가 만드는 중) · `completed`(영상 완성) · `failed`(만들지 못함) · `timeout`(10분 지남) · `invalid`(받은 결과를 확인할 수 없음).
    완료(`completed`)는 `apply_output_ready(True)` 로 파일 다시 검증을 통과했을 때만 `완성 영상 열기` 가 켜진다(D-1206). 끝난 상태(완료·실패·시간 초과·확인 불가)는 `dismiss()` 로 상태와 pending.json 을 지운다.
    대기·진행 중에는 새 요청을 막고, 완료·실패·시간 초과·확인 불가일 때만 `다시 보내기`(늘 새 요청 번호 = 새 폴더, 앞 폴더는 보존)를 연다.
  · 확인 창 — 보낼 문장 수와 함께 보낼 사진 수를 보이고, 초안에서 추출한 대본 문장마다 체크 상자로 포함/제외를 고른다(기본은 전부 선택).
    고른 문장이 확인한 사진과 어떤 순서·배치로 붙을지 미리 보여 준다(1번 문장 ↔ 사진 1 …, 사진이 모자라면 이미지 없음 · 자동 장면).
    고른 문장이 세 개보다 적으면 `보내기` 를 끄고 쉬운 말로 안내한다(크루 규격 `crew.video-request/1` 은 대본 3~14문장).
  · 뷰모델에는 경로·요청 번호·파일 이름이 없다 — 상태 한 줄·단추 글·꺼진 까닭·확인 창의 요약뿐이다.
"""
from __future__ import annotations

from ...content.shorts_request import SCRIPT_MAX, SCRIPT_MIN
from .text import T

STATE_TONES = {"idle": "slate", "queued": "blue", "in_progress": "blue", "completed": "green", "failed": "orange", "timeout": "orange", "invalid": "orange"}
ACTIVE_STATES = ("queued", "in_progress")
RETRY_STATES = ("completed", "failed", "timeout", "invalid")
KNOWABLE_STATES = ("idle",) + ACTIVE_STATES + RETRY_STATES


class ShortsBoard:
    """이 초안의 쇼츠 요청 상태·확인 창 요약 — 저장하지 않는다(상태는 메모리에만 있다)."""

    def __init__(self):
        self.clear()

    def clear(self):
        """새 초안·화면 떠남·저장한 초안 열기 — 요청 상태와 확인 창 요약을 모두 비운다(진행 중이 아닐 때만 부른다 — `DraftsController._clear_draft`)."""
        self.state = "idle"
        self.request_id = ""
        self.request = None
        self.requested_at = ""
        self.output_ready = False
        self.ask = None

    # ---- 확인 창 ----
    def reset_ask(self, preview):
        """확인 창을 연다 — 추출한 대본 문장 목록과 확인한 사진 수로 고르기·배치 미리보기 칸을 새로 만든다(기본은 모든 문장 선택 — 기존과 같은 요청)."""
        found = preview if isinstance(preview, dict) else {}
        raw = found.get("texts")
        if isinstance(raw, (list, tuple)):
            texts = [str(item) for item in raw][:SCRIPT_MAX]
        else:
            texts = [""] * max(0, int(found.get("sentences", 0) or 0))
        self.ask = {"sentences": len(texts), "assets": max(0, int(found.get("assets", 0) or 0)), "texts": texts,
                    "selected": [True] * len(texts)}
        return self.ask

    def toggle_ask(self, index, checked):
        """확인 창의 문장 하나를 포함(`True`)·제외(`False`)로 바꾼다 → 지금 확인 창 뷰모델(창이 닫혀 있거나 번호가 틀리면 None)."""
        if self.ask is None or type(index) is not int or not 0 <= index < len(self.ask["selected"]):
            return None
        self.ask["selected"][index] = bool(checked)
        return self.dialog()

    def ask_selected(self):
        """확인 창에서 고른 문장 번호들을 원문 순서대로 → tuple(창이 닫혀 있으면 빈 튜플)."""
        if self.ask is None:
            return ()
        return tuple(index for index, on in enumerate(self.ask["selected"]) if on)

    def can_send(self):
        """지금 고른 문장으로 보낼 수 있는가 — 크루 규격처럼 세 문장 이상이어야 한다."""
        return self.ask is not None and len(self.ask_selected()) >= SCRIPT_MIN

    def close_ask(self):
        self.ask = None

    @property
    def asking(self):
        return self.ask is not None

    # ---- 상태 ----
    @property
    def active(self):
        """아직 끝나지 않아 더 기다리는 중인가(대기·진행)."""
        return self.state in ACTIVE_STATES

    def remember(self, request):
        """보낸 요청을 기억한다 — 상태는 요청 시각 기준 `queued` 로 시작한다."""
        if not isinstance(request, dict):
            return "refused"
        self.request_id = str(request.get("request_id", ""))
        self.request = dict(request)
        self.requested_at = str(request.get("requested_at", ""))
        self.state = "queued"
        self.output_ready = False
        self.ask = None
        return "ok"

    def apply_state(self, state):
        """공급자가 본 상태로 바꾼다 → `ok`·`refused`(모르는 상태). 완료가 아닌 상태가 되면 영상 파일 검증 표시를 건다(D-1206)."""
        if state not in KNOWABLE_STATES:
            return "refused"
        if state != "completed":
            self.output_ready = False
        self.state = state
        return "ok"

    def apply_output_ready(self, ready):
        """다시 검증을 통과한 완성 영상 파일이 있는가(`completed_output`) — `완성 영상 열기` 단추를 여닫는다(D-1206)."""
        self.output_ready = bool(ready) and self.state == "completed"
        return "ok"

    def dismiss(self):
        """`닫기` — 끝난 요청 상태를 치우고 `idle` 로 돌아간다(요청 폴더는 남긴다, D-1206)."""
        self.send_failed()
        return "ok"

    def send_failed(self):
        """요청을 보내지 못했다 — 다시 `idle`(요청 번호 없음)로 되돌려 바로 다시 보낼 수 있게 한다."""
        self.state = "idle"
        self.request_id = ""
        self.request = None
        self.requested_at = ""
        self.ask = None

    # ---- 뷰모델 ----
    def status_text(self):
        """지금 상태를 사용자에게 보일 한 줄(모르는 상태는 빈 글)."""
        state = self.state
        if state == "queued":
            return T["shorts_queued"]
        if state == "in_progress":
            return T["shorts_in_progress"]
        if state == "completed":
            return T["shorts_completed_ready"] if self.output_ready else T["shorts_completed"]
        if state == "failed":
            return T["shorts_failed"]
        if state == "timeout":
            return T["shorts_timeout"]
        if state == "invalid":
            return T["shorts_unverified"]
        return ""

    def card(self, *, allow=True, ready=True):
        """오른쪽 `쇼츠로 보내기` 카드 뷰모델 — 상태 한 줄·단추·꺼진 까닭·안내. `allow` 는 지금 초안 화면인가, `ready` 는 본문이 대본이 될 만큼 긴가."""
        text = self.status_text()
        retry = self.state in RETRY_STATES
        active = self.active
        enabled = bool(allow) and bool(ready) and not active
        why = T["shorts_waiting_why"] if active else ("" if (allow and ready) else (T["shorts_need_more"] if allow else T["shorts_need_draft"]))
        completed = self.state == "completed"
        return {"title": T["shorts_card_title"], "note": T["shorts_card_note"], "state": self.state, "text": text, "tone": STATE_TONES.get(self.state, "slate"),
                "a11y": T["shorts_state_a11y"].format(text=text) if text else "",
                "button": T["shorts_btn_again"] if retry else T["shorts_btn"], "button_a11y": T["shorts_again_a11y"] if retry else T["shorts_btn_a11y"],
                "enabled": enabled, "why": why, "active": active,
                "open": {"text": T["shorts_open_btn"], "a11y": T["shorts_open_a11y"], "visible": completed, "enabled": completed and self.output_ready},
                "dismiss": {"text": T["shorts_close_btn"], "a11y": T["shorts_close_a11y"], "visible": retry}}

    def dialog(self):
        """확인 창의 뷰모델 — 열려 있지 않으면 None. 제목·본문 요약, 문장마다 체크 상자(`sentences`), 고른 문장과 사진의 순서 배치(`preview`), `보내기` 가능 여부(`can_send`·`why`)와 `보내기`/`그만두기`(취소가 기본 초점)."""
        if self.ask is None:
            return None
        texts, assets = self.ask["texts"], self.ask["assets"]
        picked = [index for index, on in enumerate(self.ask["selected"]) if on]
        count = len(picked)
        body = T["shorts_dialog_body_with"].format(n=count, m=assets) if assets else T["shorts_dialog_body_plain"].format(n=count)
        sentences = [{"i": index, "text": f"{index + 1}. {text}" if text else "", "checked": bool(self.ask["selected"][index]),
                      "a11y": T["shorts_sentence_a11y"].format(n=index + 1, text=text)} for index, text in enumerate(texts)]
        preview = []
        for position, index in enumerate(picked):
            number = position + 1
            text = texts[index]
            photo = T["shorts_photo_slot"].format(n=number) if number <= assets else T["shorts_no_photo"]
            preview.append({"number": number, "i": index, "sentence": f"{number}. {text}" if text else "", "photo": photo,
                            "line": f"{number}. {text} ↔ {photo}" if text else f"{number}. {photo}"})
        can_send = count >= SCRIPT_MIN
        return {"title": T["shorts_dialog_title"], "body": body, "ok": T["shorts_ok"], "cancel": T["shorts_cancel"],
                "list_title": T["shorts_list_title"], "preview_title": T["shorts_preview_title"], "preview_note": T["shorts_preview_note"],
                "sentences": sentences, "preview": preview, "selected": count, "total": len(texts), "assets": assets,
                "can_send": can_send, "why": "" if can_send else T["shorts_select_min"]}


__all__ = ["ACTIVE_STATES", "KNOWABLE_STATES", "RETRY_STATES", "STATE_TONES", "ShortsBoard"]
