"""'사진으로 글감 만들기'(① 주제·레퍼런스)의 화면 쪽 규칙 — 순수 파이썬(파일·서비스·시계·네트워크·무작위 없음).

`PhotoDraftBoard` 가 이 창의 사진 글감 요청 상태와 확인 창의 고르기(사진 1~8장·순서·제목·메모·말투 참고 ≤2편)를 들고, 화면이 그대로 그릴 뷰모델을 만든다.
  · 상태 — `idle` · `queued`(요청 보냄) · `in_progress`(크루가 쓰는 중) · `completed`(도착해 ② 초안 작성과 사진 정리에 넣음) · `failed`(만들지 못함·거절) · `timeout`(10분 지남) · `invalid`(받은 결과를 확인할 수 없음).
    대기·진행 중에는 새 요청을 막고(단추 꺼짐·`요청 그만두기` 로 취소), 완료·실패·시간 초과·확인 불가일 때만 `다시 요청`(늘 새 요청 번호 = 새 폴더, 앞 폴더는 보존)을 연다.
  · 확인 창 고르기 — 사진 1~8장(순서 ↑↓·빼기), 제목(필수, 80자 이하), 메모(선택, 300자·두 줄), 말투 참고 글 최대 2편(참고 글 보관함의 본문이 있는 글만).
    고른 사진의 경로는 뷰모델에 없다 — 목록 줄에는 파일 이름만 보인다.
  · 뷰모델에는 경로·요청 번호·파일 이름(사진 목록 줄의 파일 이름만)이 없다. 상태 한 줄·단추 글·꺼진 까닭·확인 창의 고르기뿐이다.
"""
from __future__ import annotations

from .text import T

STATE_TONES = {"idle": "slate", "queued": "blue", "in_progress": "blue", "completed": "green", "failed": "orange", "timeout": "orange", "invalid": "orange"}
ACTIVE_STATES = ("queued", "in_progress")
RETRY_STATES = ("completed", "failed", "timeout", "invalid")
KNOWABLE_STATES = ("idle",) + ACTIVE_STATES + RETRY_STATES
MAX_PHOTOS = 8
MAX_REFS = 2
MAX_TITLE = 80
MAX_MEMO = 300
MEMO_LINES = 2
MAX_REJECTED_ROWS = 10


class PhotoDraftBoard:
    """이 창의 사진 글감 요청 상태·확인 창 고르기 — 저장하지 않는다(상태는 메모리에만 있다)."""

    def __init__(self):
        self.clear()

    def clear(self):
        """새 화면·화면 떠남 — 요청 상태와 확인 창 고르기를 모두 비운다."""
        self.state = "idle"
        self.request_id = ""
        self.request = None
        self.requested_at = ""
        self.imported = 0
        self.refused = 0
        self.missing = 0
        self.ask = None
        self.pending_import = None

    # ---- 확인 창 고르기 ----
    def reset_ask(self, references=()):
        """확인 창을 연다 — 참고 글 보관함의 글 목록(`(번호, 제목)` 나열)으로 말투 참고 고르기 칸을 새로 만든다."""
        found = []
        for item in references or ():
            if isinstance(item, (tuple, list)) and len(item) == 2 and isinstance(item[0], str) and isinstance(item[1], str):
                ref_id, title = item
                if ref_id and title.strip() and ref_id not in [entry["ref_id"] for entry in found] and len(found) < 50:
                    found.append({"ref_id": ref_id, "title": title.strip()[:MAX_TITLE]})
            if len(found) >= 50:
                break
        self.ask = {"photos": [], "title": "", "memo": "", "refs": found, "chosen": [], "rejected": [], "rejected_more": 0}
        return self.ask

    def close_ask(self):
        self.ask = None

    @property
    def asking(self):
        return self.ask is not None

    def count(self):
        return len(self.ask["photos"]) if self.ask is not None else 0

    def full(self):
        return self.count() >= MAX_PHOTOS

    def add_photos(self, accepted, rejected=()):
        """검사를 통과한 사진(`(경로, 파일 이름)` 나열)을 더하고 못 넣은 사진(`(이름, 이유)` 나열)을 기억한다 → 더한 수.

        사진이 8장에 차면 남은 것은 더하지 않는다. 경로는 내부에만 두고 뷰모델에는 파일 이름만 보인다.
        """
        if self.ask is None:
            return 0
        added = 0
        for entry in accepted or ():
            if self.full():
                break
            if isinstance(entry, (tuple, list)) and len(entry) == 2 and isinstance(entry[0], str) and entry[0] and isinstance(entry[1], str):
                if any(item["path"] == entry[0] for item in self.ask["photos"]):
                    continue
                self.ask["photos"].append({"path": entry[0], "name": entry[1]})
                added += 1
        rows = [(name, reason) for name, reason in (rejected or ()) if isinstance(name, str) and isinstance(reason, str)]
        self.ask["rejected"] = rows[:MAX_REJECTED_ROWS]
        self.ask["rejected_more"] = max(0, len(rows) - MAX_REJECTED_ROWS)
        return added

    def move_photo(self, index, delta):
        """고른 사진 하나를 위(-1)·아래(+1)로 옮긴다 → `ok`·`edge`·`refused`."""
        if self.ask is None or not isinstance(index, int) or isinstance(index, bool) or delta not in (-1, 1):
            return "refused"
        photos = self.ask["photos"]
        if not 0 <= index < len(photos):
            return "refused"
        target = index + delta
        if not 0 <= target < len(photos):
            return "edge"
        photos[index], photos[target] = photos[target], photos[index]
        return "ok"

    def remove_photo(self, index):
        """고른 사진 하나를 뺀다 → `ok`·`refused`."""
        if self.ask is None or not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(self.ask["photos"]):
            return "refused"
        self.ask["photos"].pop(index)
        return "ok"

    def set_title(self, text):
        if self.ask is None:
            return "refused"
        self.ask["title"] = text if isinstance(text, str) else ""
        return "ok"

    def set_memo(self, text):
        """메모 — 두 줄까지, 300자까지로 다듬어 둔다(넘는 줄·글자는 버린다)."""
        if self.ask is None:
            return "refused"
        value = text if isinstance(text, str) else ""
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        lines = value.split("\n")[:MEMO_LINES]
        self.ask["memo"] = "\n".join(lines)[:MAX_MEMO]
        return self.ask["memo"]

    def toggle_ref(self, ref_id):
        """말투 참고 글 하나를 고르거나 푼다 → `ok`·`full`(이미 2편)·`refused`."""
        if self.ask is None or not isinstance(ref_id, str):
            return "refused"
        if not any(item["ref_id"] == ref_id for item in self.ask["refs"]):
            return "refused"
        if ref_id in self.ask["chosen"]:
            self.ask["chosen"].remove(ref_id)
            return "ok"
        if len(self.ask["chosen"]) >= MAX_REFS:
            return "full"
        self.ask["chosen"].append(ref_id)
        return "ok"

    def selection(self):
        """지금 고른 값 — `(제목, 메모, 사진 경로들, 말투 참고 글 번호들·제목)`(확인 창이 닫혀 있으면 빈 값)."""
        if self.ask is None:
            return "", "", (), ()
        refs = tuple((item["ref_id"], item["title"]) for item in self.ask["refs"] if item["ref_id"] in self.ask["chosen"])
        return self.ask["title"], self.ask["memo"], tuple(item["path"] for item in self.ask["photos"]), refs

    def ready(self):
        """요청을 보낼 수 있나 — 사진 1장 이상, 제목이 비어 있지 않다."""
        if self.ask is None:
            return False
        return bool(self.ask["photos"]) and bool(" ".join(self.ask["title"].split()))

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
        self.missing = 0
        self.state = "queued"
        self.ask = None
        self.pending_import = None
        return "ok"

    def apply_state(self, state):
        """공급자가 본 상태로 바꾼다 → `ok`·`refused`(모르는 상태). 결과가 `rejected` 면 `failed` 로 본다(둘 다 '만들지 못했어요 · 다시 요청')."""
        if state == "rejected":
            state = "failed"
        if state not in KNOWABLE_STATES:
            return "refused"
        self.state = state
        return "ok"

    def apply_import(self, added, refused, missing=0):
        """완료된 결과를 불러온 결과 — `added`(넣은 사진 수)·`refused`(검증·검사에 걸려 못 넣은 수)·`missing`(요청 뒤 파일이 달라져 넣지 못한 수)."""
        self.imported = max(0, int(added))
        self.refused = max(0, int(refused))
        self.missing = max(0, int(missing))
        if self.imported > 0:
            self.state = "completed"
        else:
            self.state = "invalid"
        return "ok"

    def send_failed(self):
        """요청을 보내지 못했다 — 다시 `idle`(요청 번호 없음)로 되돌려 바로 다시 보낼 수 있게 한다."""
        self.state = "idle"
        self.request_id = ""
        self.request = None
        self.requested_at = ""
        self.imported = 0
        self.refused = 0
        self.missing = 0
        self.pending_import = None

    def discard_pending(self):
        """덮어쓰기 확인에서 그만뒀다 — 받아 둔 결과를 버리고 `idle` 로 돌아간다."""
        self.pending_import = None
        self.send_failed()

    # ---- 뷰모델 ----
    def status_text(self):
        """지금 상태를 사용자에게 보일 한 줄(모르는 상태는 빈 글)."""
        state = self.state
        if state == "queued":
            return T["pdr_queued"]
        if state == "in_progress":
            return T["pdr_in_progress"]
        if state == "completed":
            if self.pending_import is not None:                       # 받은 글감을 ②에 넣을지 묻는 중(곧 바꾸거나 버린다)
                return T["pdr_confirm_wait"]
            if self.missing:
                return T["pdr_completed_partial"].format(n=self.imported, m=self.missing)
            return T["pdr_completed"].format(n=self.imported)
        if state == "failed":
            return T["pdr_failed"]
        if state == "timeout":
            return T["pdr_timeout"]
        if state == "invalid":
            return T["pdr_unverified"]
        return ""

    def card(self, *, allow=True):
        """① 화면의 `사진으로 글감 만들기` 카드 뷰모델 — 상태 한 줄·단추·꺼진 까닭·취소 단추·안내."""
        text = self.status_text()
        retry = self.state in RETRY_STATES
        active = self.active
        enabled = bool(allow) and not active
        return {"title": T["pdr_card_title"], "desc": T["pdr_card_desc"], "a11y": T["pdr_card_a11y"], "state": self.state, "text": text, "tone": STATE_TONES.get(self.state, "slate"),
                "state_a11y": T["pdr_state_a11y"].format(text=text) if text else "",
                "button": T["pdr_btn_again"] if retry else T["pdr_btn"], "button_a11y": T["pdr_again_a11y"] if retry else T["pdr_btn_a11y"],
                "enabled": enabled, "why": T["pdr_waiting_why"] if active and allow else ("" if allow else T["pdr_waiting_why"]), "note": T["pdr_card_note"], "active": active,
                "cancel": ({"text": T["pdr_close_btn"], "a11y": T["pdr_close_a11y"], "visible": True} if self.state == "timeout" else
                           {"text": T["pdr_cancel_request"], "a11y": T["pdr_cancel_request_a11y"], "visible": active})}          # 시간 초과 때는 퇴근길 `닫기` 로 상태를 치운다(D-1206)

    def dialog(self):
        """확인 창의 뷰모델 — 열려 있지 않으면 None. 사진 목록(1~8장)·제목·메모·말투 참고(≤2편)·안내 문구·단추 글."""
        if self.ask is None:
            return None
        ask = self.ask
        photos = [{"index": index, "name": item["name"], "a11y": T["pdr_photo_row_a11y"].format(n=index + 1, name=item["name"]),
                   "up": {"text": T["pdr_up"], "a11y": T["pdr_up_a11y"].format(n=index + 1), "enabled": index > 0},
                   "down": {"text": T["pdr_down"], "a11y": T["pdr_down_a11y"].format(n=index + 1), "enabled": index < len(ask["photos"]) - 1},
                   "remove": {"text": T["pdr_remove"], "a11y": T["pdr_remove_a11y"].format(n=index + 1)}}
                  for index, item in enumerate(ask["photos"])]
        room = len(ask["chosen"]) < MAX_REFS
        refs = [{"ref_id": item["ref_id"], "title": item["title"], "selected": item["ref_id"] in ask["chosen"], "enabled": item["ref_id"] in ask["chosen"] or room,
                 "a11y": T["pdr_ref_a11y"].format(title=item["title"])} for item in ask["refs"]]
        ready = self.ready()
        return {"title": T["pdr_dialog_title"], "intro": T["pdr_intro"], "rules": (T["pdr_rule_style"], T["pdr_rule_truth"]),
                "photos": {"title": T["pdr_photos_title"], "note": T["pdr_photos_note"], "items": photos, "empty": T["pdr_photos_empty"] if not photos else "",
                           "full": T["pdr_photos_full"] if self.full() else "", "count": T["pdr_photos_count"].format(n=len(photos)),
                           "pick": {"text": T["pdr_photos_pick"], "a11y": T["pdr_photos_pick_a11y"], "enabled": not self.full()},
                           "rejected": {"title": T["pdr_rejected_title"], "rows": [T["pdr_rejected_row"].format(name=name, reason=reason) for name, reason in ask["rejected"]],
                                        "more": ask.get("rejected_more", 0)}},
                "title_field": {"label": T["pdr_title_label"], "value": ask["title"], "a11y": T["pdr_title_a11y"], "placeholder": T["pdr_title_placeholder"],
                                "count": T["pdr_title_count"].format(n=len(ask["title"])), "limit": MAX_TITLE},
                "memo_field": {"label": T["pdr_memo_label"], "value": ask["memo"], "a11y": T["pdr_memo_a11y"], "hint": T["pdr_memo_hint"],
                               "count": T["pdr_memo_count"].format(n=len(ask["memo"])), "limit": MAX_MEMO, "lines": MEMO_LINES},
                "refs": {"title": T["pdr_refs_title"], "note": T["pdr_refs_note"], "fixed_note": T["pdr_refs_fixed_note"], "empty": T["pdr_refs_empty"] if not refs else "",
                         "items": refs, "full": T["pdr_refs_full"] if not room else ""},
                "ok": T["pdr_ok"], "cancel": T["pdr_cancel"], "ok_enabled": ready, "why": "" if ready else T["pdr_photos_need"]}


__all__ = ["ACTIVE_STATES", "KNOWABLE_STATES", "MAX_MEMO", "MAX_PHOTOS", "MAX_REFS", "MAX_TITLE", "PhotoDraftBoard", "RETRY_STATES", "STATE_TONES"]
