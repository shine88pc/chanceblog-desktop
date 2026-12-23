"""설정의 'Blogger 연결 구역'과 글 상세의 'Blogger 초안' 카드의 상태·동작·뷰모델 — 순수 파이썬(화면 도구를 모른다, 결정 D-935에서 D-940). Qt 화면은 `connection_view()`·`post_card_view()` 가 만든 딕셔너리를 그리기만 한다.

흐름과 규칙:
  · **읽기와 쓰기를 가른다**: 연결 상태 읽기(`start_load_state`)와 글의 Blogger 모습 읽기(`start_load_post`)는 파일만 읽고 접속하지 않는다. 쓰기(로그인·연결 확인·연결 끊기·검토·승인·승인 취소·초안 저장)는 사용자가 단추를 눌렀을 때만 시작하고
    한 번에 하나다 — 글 흐름과 **같은 작업 열쇠**(`posts-write`)를 쓰고 복원이 도는 동안은 시작하지 않는다(`save_gate.py`). 모든 공급자 호출은 작업 스레드로 넘기는 일감 안에서만 일어난다(시험이 소스를 훑는다).
  · **꺼진 판은 호출 0**: 스위치는 `open_state` 하나로만 읽는다. 로그인 스위치가 닫혀 있으면 단추를 만들지 않고 공급자를 부르지 않는다(꺼짐 한 줄). 초안 저장 스위치만 닫혀 있으면 검토·승인까지는 되고 저장 단추 자리에 한 줄 안내가 보인다.
  · **확인창을 먼저 본다**: 로그인·연결 확인의 `맞아요`·연결 끊기·승인·초안 저장은 확인창을 보였다는 표식(`*_asked`)이 있어야만 시작한다(`unconfirmed`). 표식은 한 번 쓰면 사라지고 확인창을 취소하면 거둔다.
  · **24시간은 서비스가 준 상태만 믿는다**(`SlotState.state == '연결됨'`) — 이 파일은 시각을 계산하지 않는다(DQ-41).
  · **늦게 닿은 취소는 문장을 추측하지 않는다**(DQ-42): 취소로 끝난 일은 고정 문장을 보이고 슬롯 상태를 반드시 다시 읽는다. 로그인의 브라우저 열기 함수는 호출 때 요청에 담아 넘기고 기본값이 없다(DQ-40).
  · 라벨 칸의 글은 칸에만 있고 컨트롤러는 입력이 있는지와 문제 열쇠만 안다. 화면에 나가는 모든 동적 글(제목·블로그 이름·주소)은 **가린 뒤에 줄인다**.
"""
from __future__ import annotations

from dataclasses import replace

from ...content import status as st
from . import blogger_rules as br
from . import open_state
from . import post_rules as rules
from .blogger import (LOGIN_SECONDS, SLOT_NAMES, SLOTS, STATE_CONNECTED, ApproveRequest, CheckRequest, DisconnectRequest, LoginRequest, ReviewRequest, RevokeRequest, SaveRequest, SwitchRequest)
from .jobs import JobFailure
from .posts_view import HEALTH_BADGE, HEALTH_TEXT, WRITE_KEY
from .save_gate import blocked_while_restoring
from .photo_text import PHOTO_PLATFORM_GUIDE
from .text import T

STATE_KEY = "blogger-load"                                   # 두 슬롯의 연결 상태를 읽는 작업의 이름
POST_KEY = "blogger-post"                                    # 글 하나의 Blogger 모습을 읽는 작업의 이름
CANCELLABLE = ("login",)                                     # 취소 신호를 받는 일 — 서비스가 취소를 보는 것은 로그인뿐이다
RELOAD_KINDS = ("state", "notfound")                         # 이 실패 뒤에는 화면이 상태를 다시 읽는다
TITLE_SHOWN = 120
NAME_SHOWN = 80
URL_SHOWN = 160


def _failure_text(failure):
    """실패의 문장 — 어댑터·가짜가 종류별로 만든 고정 문장이고, 어떤 값이 와도 비밀 모양을 가린 뒤 줄여 낸다."""
    from .app_state import clean_failure
    return clean_failure(failure).user_message


def _stamped(item, epoch):
    return replace(item, epoch=epoch) if hasattr(item, "epoch") else item


class BloggerController:
    save_gate = None                                         # 복원이 도는 중이면 참을 돌려주는 함수 — `AppState` 가 이어 준다(복원 중에는 쓰기를 시작하지 않는다)
    write_started = None                                     # 글에 대한 쓰기(검토·승인·승인 취소·저장)를 시작할 때 부르는 함수 — 진행 안내가 세 곳의 지난 알림을 거두게 이어 준다(FLOW, D-1080)
    touched = None                                           # 카드(칸 고르기·글 쓰기 단추)를 만졌을 때 부르는 함수 — 진행 안내 줄이 이 칸을 따라가게 한다(FLOW)
    notice_guard = None                                      # 카드 알림을 그리기 전에 부르는 함수 `(알림, 칸의 상태) → 알림 또는 None` — 지금 상태에서 참이 아닌 문장을 거른다(FLOW)

    def __init__(self, provider, runner):
        self.provider, self.runner = provider, runner
        self.open_url = None                                 # 브라우저 열기 함수 — 셸이 화면 스레드 이음으로 감싸 건넨다. 비어 있으면 로그인 요청의 칸이 비고 서비스가 곧바로 로그인 실패로 끝낸다(기본값 없음)
        # 연결 상태(설정의 연결 구역)
        self.state = "loading"
        self.data = None
        self.failure = None
        self.failed_at = None
        self.epoch = 0                                       # 쓰기가 끝날 때마다 오른다 — 그 전에 시작한 읽기 결과는 낡은 것이라 받지 않는다
        self.load_count = 0
        self.requested = False                               # 연결 상태 읽기를 한 번 시작했나(화면이 열릴 때 한 번만 읽고 자동으로 되풀이하지 않는다)
        self.notice = None                                   # (수준, 글) — 연결 구역의 마지막 동작 결과
        self.pending = None                                  # 돌고 있는 쓰기: {"kind", "slot"|"project", …}
        self.login_asked = None                              # 로그인 설명 상자를 보인 슬롯
        self.login_fraction = 0.0                            # 로그인 기다림이 얼마나 지났나(0에서 1) — 어댑터가 취소를 확인할 때마다 알린다
        self.login_cancel = False                            # `취소` 를 눌렀다
        self.check_info = None                               # 첫 읽기가 돌려준 블로그(확인창에 보이는 중) — BlogInfo
        self.check_asked = None                              # 확인창을 보인 (슬롯, 블로그 번호)
        self.disconnect_asked = None                         # ("first" 또는 "local", 슬롯) — 확인창을 보였다
        self.disconnect_failed = None                        # 구글 취소가 안 되어 두 단추를 보이는 슬롯
        self.switch_asked = None                             # 앱 토글(D-1176) 확인창을 보인 값(켜기 True·끄기 False) — 표식이 없으면 시작하지 않는다
        # 글 상세의 카드
        self.post = None
        self.post_state = "none"
        self.post_failure = None
        self.post_failed_at = None
        self.post_requested = None                           # (글 번호, 판) — 같은 글·판의 읽기를 두 번 시작하지 않는다(읽은 결과가 판과 달라도 되풀이하지 않는다)
        self.slot = SLOTS[1]
        self.slot_for = None
        self.post_notice = None
        self.label_problem = ""
        self.approve_asked = None                            # 확인창을 보인 승인 (글 번호, 슬롯, 판)
        self.save_asked = None                               # 확인창을 보인 저장 (글 번호, 슬롯, 판)
        self.blocking = None                                 # 한 단추 확인창으로 막아 세운 실패(공개로 샐 수 있거나 저장 여부를 모를 때) — `알겠어요` 를 누를 때까지 다른 쓰기 단추가 꺼진다

    # ---- 읽기(파일·폴더를 만들지 않는다, 접속하지 않는다) ----
    @property
    def busy(self):
        return self.runner.running(WRITE_KEY)

    @property
    def loading(self):
        return self.runner.running(STATE_KEY)

    @property
    def post_loading(self):
        return self.runner.running(POST_KEY)

    @property
    def cancellable_running(self):
        """지금 도는 일이 취소 신호를 받는 일인가 — 앱을 닫을 때 취소 신호는 이런 일에만 보낸다(끝난 일이 '취소' 로 바뀌지 않게, DQ-44)."""
        return bool(self.busy and self.pending is not None and self.pending.get("kind") in CANCELLABLE)

    def restoring(self):
        return self.save_gate is not None and bool(self.save_gate())

    def opens(self):
        return open_state.read_open_state()

    def start_load_state(self, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """두 슬롯의 연결 상태를 작업 스레드에서 읽는다 — 로그인 스위치가 닫혀 있거나 이미 읽는 중·쓰는 중이면 None(서비스를 부르지 않는다)."""
        if not self.opens().blogger_login or self.busy:
            return None
        epoch = self.epoch
        job = self.runner.start(STATE_KEY, lambda progress, cancelled: _stamped(self.provider.load_state(progress, cancelled), epoch), on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return None
        self.requested = True
        self.load_count += 1
        if self.data is None or self.state == "error":
            self.state = "loading"
        return job

    def wants_state(self):
        """화면이 연결 상태 읽기를 시작해야 하나 — 로그인 스위치가 열려 있고 아직 한 번도 읽지 않았고 읽는 중도 아닐 때만(되풀이하지 않는다)."""
        return bool(self.opens().blogger_login and not self.requested and not self.loading and not self.busy)

    def is_stale(self, item):
        stamp = getattr(item, "epoch", None)
        return stamp is not None and stamp != self.epoch

    def apply_loaded(self, data):
        """읽은 연결 상태를 받는다 → 받았으면 True. 읽는 동안 쓰기가 끝났으면(쓰기 전 모습이라) 버리고 False — 셸이 다시 읽는다."""
        if self.is_stale(data):
            return False
        self.data, self.failure, self.state = data, None, "normal"
        return True

    def apply_load_failed(self, failure, when=None):
        from .app_state import clean_failure
        self.failure, self.failed_at, self.state = clean_failure(failure), when, "error"

    def apply_cancelled(self):
        self.state = "normal" if self.data is not None else "error"

    def apply_unexpected(self, error, when=None):
        from .app_state import clean_failure
        self.data, self.pending = None, None
        self.epoch += 1
        self.failure, self.failed_at, self.state = clean_failure(JobFailure(T["job_failed"], code=type(error).__name__)), when, "error"

    def slot_state(self, slot):
        return self.data.slot(slot) if self.data is not None else None

    def _button(self, slot, name):
        """연결 구역 단추 하나의 (켜짐, 이유 열쇠) — 규칙은 `blogger_rules.connection_buttons` 한 곳이다."""
        opens = self.opens()
        found = br.connection_buttons(self.slot_state(slot), busy=self.busy, restoring=self.restoring(), login_open=opens.blogger_login)
        enabled, why = found[name]
        if enabled and (self.data is None or self.state != "normal"):
            return False, "bg_why_busy"
        return enabled, why

    # ---- 로그인 ----
    def login_dialog(self, slot):
        """`로그인` 설명 상자의 글 — 켤 수 있을 때만 있고(아니면 None) 이 설명 상자를 **보였다는 표식**을 남긴다. 이 표식이 없으면 `start_login` 은 시작하지 않는다."""
        if slot not in SLOTS or not self._button(slot, "login")[0]:
            return None
        self.login_asked = slot
        return {"title": T["bg_login_dialog_title"], "body": T["bg_login_dialog_body"], "ok": T["bg_login_start"], "cancel": T["bg_login_cancel_dialog"]}

    def discard_login(self):
        self.login_asked = None

    @blocked_while_restoring
    def start_login(self, slot, **callbacks):
        """설명 상자의 `시작` — `(상태, 작업)`: `("off", None)` 로그인 스위치가 닫혀 있다 · `("unconfirmed", None)` 설명 상자를 보이지 않았다 · `("busy", None)` · `("started", 작업)`.
        열기 함수는 지금 컨트롤러가 가진 것을 요청에 담는다 — 비어 있으면 빈 채로 간다(어댑터가 열지 않고 서비스가 로그인 실패로 끝낸다)."""
        if not self.opens().blogger_login:
            return "off", None
        if slot not in SLOTS or self.login_asked != slot:
            return "unconfirmed", None
        self.login_asked = None
        if not self._button(slot, "login")[0]:
            return "busy", None
        request = LoginRequest(slot, self.open_url, True)
        self.login_fraction, self.login_cancel = 0.0, False
        return self._start("login", {"slot": slot}, lambda progress, cancelled: self.provider.login(request, progress, cancelled), callbacks)

    def cancel_login(self):
        """`취소` — 도는 로그인에 취소 신호를 보낸다 → 보냈으면 True. 서비스는 창구 대기 틱(0.5초)마다 취소를 본다."""
        if not self.cancellable_running or self.login_cancel:
            return False
        self.login_cancel = True
        self.runner.cancel(WRITE_KEY)
        return True

    def apply_progress(self, fraction):
        """어댑터가 취소를 확인할 때마다 알리는 경과(0에서 1) — 남은 시간 글에만 쓰인다."""
        try:
            self.login_fraction = min(1.0, max(0.0, float(fraction)))
        except (TypeError, ValueError):
            pass

    def login_wait_text(self):
        left = max(0, round(LOGIN_SECONDS * (1.0 - self.login_fraction)))
        return T["bg_login_wait"].format(m=left // 60, s=f"{left % 60:02d}")

    # ---- 연결 확인 ----
    @blocked_while_restoring
    def start_check(self, slot, **callbacks):
        """`연결 확인` — 첫 읽기를 시작한다(블로그 이름·주소·번호를 읽어 확인창에 보이기만 한다 — 아직 '연결됨' 을 적지 않는다). `(상태, 작업)`: `("off", None)` · `("busy", None)` · `("started", 작업)`."""
        if not self.opens().blogger_login:
            return "off", None
        if slot not in SLOTS or not self._button(slot, "check")[0]:
            return "busy", None
        self.check_info, self.check_asked = None, None
        request = CheckRequest(slot, False)
        return self._start("check", {"slot": slot, "step": 1}, lambda progress, cancelled: self.provider.check_blog(request, progress, cancelled), callbacks)

    def check_dialog(self):
        """'이 블로그가 맞나요?' 확인창의 글 — 첫 읽기가 돌려준 블로그가 있을 때만(아니면 None). 이 확인창을 **보였다는 표식**을 남긴다. 이름·주소는 응답 글이라 가린 뒤 줄이고 글자로만 보인다."""
        info = self.check_info
        if info is None:
            return None
        self.check_asked = (info.slot, info.blog_id)
        lines = [T["bg_check_slot"].format(slot=SLOT_NAMES.get(info.slot, "")), T["bg_check_name"].format(name=rules.shown(info.name, NAME_SHOWN) or "-"), T["bg_check_url"].format(url=rules.shown(info.url, URL_SHOWN) or "-"),
                 T["bg_check_id"].format(blog_id=rules.shown(info.blog_id, 30) or "-")]
        return {"title": T["bg_check_title"], "body": "\n".join(lines) + "\n\n" + T["bg_check_note"], "ok": T["bg_check_yes"], "cancel": T["bg_check_no"], "slot": SLOT_NAMES.get(info.slot, "")}

    def discard_check(self):
        """`아니에요`·Esc — 확인창을 거두고 읽은 블로그를 버린다(저장된 것은 없다)."""
        self.check_asked, self.check_info = None, None

    @blocked_while_restoring
    def start_check_confirm(self, **callbacks):
        """확인창의 `맞아요` — 두 번째 읽기(`confirmed=True`)를 시작한다. 확인창을 보이지 않았으면 시작하지 않는다(`unconfirmed`)."""
        info = self.check_info
        if info is None or self.check_asked != (info.slot, info.blog_id):
            return "unconfirmed", None
        if not self.opens().blogger_login:
            return "off", None
        self.check_asked = None
        request = CheckRequest(info.slot, True)
        return self._start("check", {"slot": info.slot, "step": 2}, lambda progress, cancelled: self.provider.check_blog(request, progress, cancelled), callbacks)

    # ---- 연결 끊기 ----
    def disconnect_dialog(self, slot):
        """`연결 끊기` 확인창의 글 — 켤 수 있을 때만(아니면 None). **보였다는 표식**을 남긴다."""
        if slot not in SLOTS or not self._button(slot, "disconnect")[0]:
            return None
        self.disconnect_asked = ("first", slot)
        return {"title": T["bg_disc_title"], "body": T["bg_disc_body"], "ok": T["bg_disc_ok"], "cancel": T["bg_disc_cancel"]}

    def local_dialog(self, slot):
        """`이 PC 의 값만 지우기` 센 확인창의 글 — 구글 취소가 안 된 슬롯에서만 있다(아니면 None). 처음 포커스는 취소다."""
        if slot not in SLOTS or self.disconnect_failed != slot or not self._button(slot, "disconnect")[0]:
            return None
        self.disconnect_asked = ("local", slot)
        return {"title": T["bg_disc_local_title"], "body": T["bg_disc_local_body"], "ok": T["bg_disc_local_ok"], "cancel": T["bg_disc_cancel"]}

    def discard_disconnect(self):
        self.disconnect_asked = None

    @blocked_while_restoring
    def start_disconnect(self, slot, local=False, **callbacks):
        """확인창의 `끊기`·`이 PC 의 값만 지우기` — 확인창을 보인 것과 같은 종류일 때만 시작한다. 첫 호출은 `confirmed` 만 보내고(구글 취소가 먼저), 이 PC 의 값만 지우기는 두 확인 인자를 함께 보낸다(센 확인창 뒤에만)."""
        if not self.opens().blogger_login:
            return "off", None
        wanted = ("local" if local else "first", slot)
        if self.disconnect_asked != wanted:
            return "unconfirmed", None
        self.disconnect_asked = None
        if self.busy:
            return "busy", None
        request = DisconnectRequest(slot, bool(local), bool(local), True)
        return self._start("disconnect", {"slot": slot, "local": bool(local)}, lambda progress, cancelled: self.provider.disconnect(request, progress, cancelled), callbacks)

    # ---- 앱 토글(D-1176) ----
    def switch_state(self):
        """토글 단추를 켤 수 있나 → (가능한가, 이유 열쇠, 켜려는 값). 예시 화면과 소스 상수로 이미 켜진 빌드에서는 단추를 켜지 않는다(앱 값으로 끌 수 없는 것을 끌 수 있다고 말하지 않는다)."""
        opens = self.opens()
        if getattr(self.provider, "sample", False):
            return False, "bg_switch_why_sample", not opens.blogger_app
        if opens.blogger_login and not opens.blogger_app:
            return False, "bg_switch_why_built", True
        if self.busy or self.restoring():
            return False, "bg_why_busy" if self.busy else "bg_why_restoring", not opens.blogger_app
        return True, "", not opens.blogger_app

    def switch_dialog(self):
        """토글 확인창의 글 — 켤 수 있을 때만 있고(아니면 None), 이 창을 **보였다는 표식**을 남긴다. 켜기 확인창은 초안까지만·공개와 자동 발행은 켜지지 않음을 말한다."""
        ok, _why, on = self.switch_state()
        if not ok:
            return None
        self.switch_asked = on
        if on:
            return {"title": T["bg_switch_on_title"], "body": T["bg_switch_on_body"], "ok": T["bg_switch_on_ok"], "cancel": T["bg_switch_cancel"]}
        return {"title": T["bg_switch_off_title"], "body": T["bg_switch_off_body"], "ok": T["bg_switch_off_ok"], "cancel": T["bg_switch_cancel"]}

    def discard_switch(self):
        self.switch_asked = None

    @blocked_while_restoring
    def start_switch(self, **callbacks):
        """확인창의 `켜기`·`끄기` — 확인창을 보인 값과 지금 값이 같을 때만 시작한다. 켜진 뒤에는 연결 상태를 다시 읽을 수 있게 표시를 거둔다."""
        ok, _why, on = self.switch_state()
        if self.switch_asked is None or self.switch_asked is not on:
            return "unconfirmed", None
        self.switch_asked = None
        if not ok:
            return "busy", None
        request = SwitchRequest(on, True)
        return self._start("switch", {"on": on}, lambda progress, cancelled: self.provider.set_switch(request, progress, cancelled), callbacks)

    # ---- 글 상세의 카드(읽기) ----
    def needs_post(self, project_id, revision):
        """화면이 이 글의 Blogger 모습을 읽어야 하나 — 로그인 스위치가 열려 있고 같은 글·판을 아직 읽으려 하지 않았을 때만(읽은 결과가 판과 달라도 되풀이하지 않는다)."""
        return bool(self.opens().blogger_login and not self.post_loading and not self.busy and self.post_requested != (project_id, revision))

    def start_load_post(self, project_id, revision=None, on_progress=None, on_done=None, on_error=None, on_cancel=None):
        """글 하나의 Blogger 모습(슬롯 둘의 상태·저장된 요약·두 점검)을 작업 스레드에서 읽는다 — 읽기뿐이다. 스위치가 닫혀 있거나 이미 읽는 중이면 None."""
        if not self.opens().blogger_login or self.post_loading:
            return None
        epoch = self.epoch
        job = self.runner.start(POST_KEY, lambda progress, cancelled: _stamped(self.provider.load_post_state(project_id, progress, cancelled), epoch), on_progress=on_progress, on_done=on_done, on_error=on_error, on_cancel=on_cancel)
        if job is None:
            return None
        self.post_requested = (project_id, revision)
        if self.post is not None and self.post.project_id != project_id:
            self.post = None
        if self.post is None or self.post_state == "error":
            self.post_state = "loading"
        return job

    def apply_post(self, post):
        """읽은 글의 모습을 받는다 → 받았으면 True. 읽는 동안 쓰기가 끝났거나(쓰기 전 모습) 다른 글을 읽으려는 중이면 버린다."""
        if post is None or self.is_stale(post):
            return False
        if self.post_requested is not None and self.post_requested[0] != post.project_id:
            return False
        self.post, self.post_state, self.post_failure = post, "normal", None
        if self.slot_for != post.project_id:
            self.slot_for = post.project_id
            self.slot = next((item.slot for item in post.slots if item.status != st.NOT_STARTED), SLOTS[1])
        return True

    def apply_post_failed(self, failure, when=None):
        from .app_state import clean_failure
        self.post_failure, self.post_failed_at, self.post_state = clean_failure(failure), when, "error"

    def apply_post_cancelled(self):
        self.post_state = "normal" if self.post is not None else "error"

    def reload_post_wanted(self):
        """`다시 읽기` — 같은 글을 다시 읽을 수 있게 표시를 거둔다."""
        self.post_requested = None

    def close_post(self):
        """글을 닫았다 — 읽어 둔 모습과 확인 표식을 버린다."""
        self.post, self.post_state, self.post_failure, self.post_requested = None, "none", None, None
        self.approve_asked = self.save_asked = None
        self.post_notice, self.label_problem = None, ""

    def select_slot(self, key):
        if key not in SLOTS:
            return False
        self.slot, self.approve_asked, self.save_asked, self.label_problem = key, None, None, ""
        if self.touched is not None:
            self.touched()
        return True

    # ---- 검토·승인·승인 취소·초안 저장(쓰기) ----
    def _slot_post(self, slot=None):
        return self.post.slot(slot or self.slot) if self.post is not None else None

    @blocked_while_restoring
    def start_review(self, labels_text="", **callbacks):
        """`Blogger 용으로 검토 시작`·`다시 검토` — `(상태, 내용)`: `("off", None)` · `("busy", None)` · `("state", None)` 이 상태에서는 시작하지 않는다 · `("invalid", 문제 열쇠)` 라벨 칸에 문제가 있어 서비스를 부르지 않음 · `("started", 작업)`.
        라벨 칸의 글은 이때 한 번 읽어 정리하고(쉼표로 나누기) 요청에만 담는다 — 컨트롤러는 문제 열쇠만 안다. 라벨은 검토 때 정한 것이 저장 때도 그대로 간다."""
        if not self.opens().blogger_login:
            return "off", None
        post, slot_post = self.post, self._slot_post()
        if post is None or self.blocking is not None:
            return "busy", None
        ok, _why = br.review_state(slot_post, busy=self.busy, restoring=False)
        if not ok:
            return ("busy" if self.busy else "state"), None
        labels, problem = br.split_labels(labels_text)
        self.label_problem = problem
        if problem:
            return "invalid", problem
        request = ReviewRequest(post.project_id, self.slot, labels)
        self.approve_asked = self.save_asked = None
        return self._start("review", {"project": post.project_id, "slot": self.slot}, lambda progress, cancelled: self.provider.review(request, progress, cancelled), callbacks)

    def approval(self):
        """지금 고른 슬롯의 `승인하기` 를 켤 수 있나 → (가능한가, 이유 열쇠). 규칙은 `blogger_rules.approval_state` 한 곳이다."""
        return br.approval_state(self.post, self._slot_post(), busy=self.busy or self.blocking is not None, restoring=self.restoring())

    def approve_dialog(self):
        """승인 확인창의 글 — 승인할 수 있을 때만 있고(아니면 None), 이 글을 **보였다는 표식**을 남긴다. 이 표식이 없으면 `start_approve` 는 시작하지 않는다."""
        ok, _why = self.approval()
        if not ok:
            return None
        post = self.post
        self.approve_asked = (post.project_id, self.slot, post.revision)
        return {"title": T["bg_approve_title"], "body": T["bg_approve_body"].format(slot=SLOT_NAMES[self.slot], revision=post.revision), "ok": T["bg_approve_ok"], "cancel": T["bg_approve_cancel"]}

    def discard_approve(self):
        self.approve_asked = None

    @blocked_while_restoring
    def start_approve(self, **callbacks):
        """확인창의 `승인` — `(상태, 내용)`: `("refused", 이유 열쇠)` 승인할 수 없다 · `("unconfirmed", None)` 확인창을 보이지 않았다 · `("started", 작업)`."""
        ok, why = self.approval()
        if not ok:
            self.approve_asked = None
            return "refused", why
        post = self.post
        asked = (post.project_id, self.slot, post.revision)
        if self.approve_asked != asked:
            return "unconfirmed", None
        self.approve_asked = None
        request = ApproveRequest(asked[0], asked[1], asked[2], True)
        return self._start("approve", {"project": asked[0], "slot": asked[1]}, lambda progress, cancelled: self.provider.approve(request, progress, cancelled), callbacks)

    @blocked_while_restoring
    def start_revoke(self, **callbacks):
        """`승인 취소` — `(상태, 내용)`: `("busy", None)` · `("state", None)` 승인된 상태가 아니다 · `("started", 작업)`. 되돌릴 수 있는 일이라 확인창은 없다."""
        ok, why = br.revoke_state(self._slot_post(), busy=self.busy or self.blocking is not None, restoring=False)
        if not ok:
            return ("busy" if why == "bg_approve_why_busy" else "state"), None
        request = RevokeRequest(self.post.project_id, self.slot)
        return self._start("revoke", {"project": self.post.project_id, "slot": self.slot}, lambda progress, cancelled: self.provider.revoke(request, progress, cancelled), callbacks)

    def save_state(self):
        """지금 고른 슬롯의 `Blogger 에 초안으로 저장` 을 켤 수 있나 → (가능한가, 이유 열쇠). 규칙은 `blogger_rules.save_state` 한 곳이다."""
        return br.save_state(self.post, self._slot_post(), self.slot_state(self.slot), busy=self.busy or self.blocking is not None, restoring=self.restoring(), draft_open=self.opens().blogger_draft)

    def save_dialog(self):
        """저장 확인창의 글 — 저장할 수 있을 때만 있고(아니면 None), 이 글을 **보였다는 표식**을 남긴다. 줄: 칸(영문·한글)·글 제목(가린 뒤 줄임)·라벨과 본문 크기, 고정 문장 셋, 언어 경고(막지 않는다)."""
        ok, _why = self.save_state()
        if not ok:
            return None
        post, slot_post = self.post, self._slot_post()
        summary = slot_post.summary
        self.save_asked = (post.project_id, self.slot, post.revision)
        lines = [T["bg_save_slot"].format(slot=SLOT_NAMES[self.slot]), T["bg_save_post"].format(title=rules.shown(summary.title, TITLE_SHOWN) or T["post_untitled"]),
                 T["bg_save_size"].format(labels=len(summary.labels), chars=f"{summary.html_chars:,}"), "", T["bg_save_warn1"], T["bg_save_warn2"], T["bg_save_warn3"]]
        warning = br.language_mismatch(self.slot, post.hangul)
        if warning:
            lines += ["", T[warning]]
        warn = T["post_try_warn_blogger"] if rules.is_try_title(summary.title) else ""                       # 앱 안 연습용 글(`[시험]` 제목 — BRIDGE, D-1070)이면 맨 위에 경고 한 줄만 더한다. 보통 글의 확인창은 그대로다
        if warn:
            lines = [warn, ""] + lines
        return {"title": T["bg_save_title"], "body": "\n".join(lines), "ok": T["bg_save_ok"], "cancel": T["bg_save_cancel"], "warning": T[warning] if warning else "", "try_warn": warn, "slot": SLOT_NAMES[self.slot]}

    def discard_save(self):
        self.save_asked = None

    @blocked_while_restoring
    def start_save(self, **callbacks):
        """확인창의 `초안으로 저장` — `(상태, 내용)`: `("refused", 이유 열쇠)` · `("unconfirmed", None)` 확인창을 보이지 않았다 · `("started", 작업)`. 요청에는 대표 사진도 라벨도 없다 —
        어댑터가 저장 직전에 슬롯 상태를 다시 읽고 검토 때의 라벨을 그대로 넘긴다."""
        ok, why = self.save_state()
        if not ok:
            self.save_asked = None
            return "refused", why
        post = self.post
        asked = (post.project_id, self.slot, post.revision)
        if self.save_asked != asked:
            return "unconfirmed", None
        self.save_asked = None
        request = SaveRequest(asked[0], asked[1], asked[2], True)
        return self._start("save", {"project": asked[0], "slot": asked[1]}, lambda progress, cancelled: self.provider.save_draft(request, progress, cancelled), callbacks)

    def ack_blocking(self):
        """`알겠어요` — 한 단추 확인창을 닫는다. 이때부터 다른 쓰기 단추가 다시 켜진다."""
        found, self.blocking = self.blocking, None
        return found is not None

    # ---- 쓰기의 시작과 끝 ----
    def _start(self, kind, payload, work, callbacks):
        job = self.runner.start(WRITE_KEY, work, **callbacks)
        if job is None:
            return "busy", None
        self.pending = {"kind": kind, **payload}
        if kind in ("review", "approve", "revoke", "save"):
            self.post_notice = None
            if self.write_started is not None:
                self.write_started()
            if self.touched is not None:
                self.touched()
        else:
            self.notice = None
        return "started", job

    def _merge_state(self, state):
        """쓴 뒤에 어댑터가 다시 읽은 슬롯 상태를 연결 상태에 합친다."""
        if state is None or self.data is None:
            return
        slots = tuple(state if item.slot == state.slot else item for item in self.data.slots)
        self.data = replace(self.data, slots=slots)

    def apply_write_ok(self, outcome):
        """쓰기가 끝났다 — 새 모습을 받는다 → 셸이 할 일 `{"check_dialog": 참}`(첫 읽기가 끝났다 — 확인창을 보인다) · `{"reload_state": 참}`."""
        work, self.pending = self.pending or {"kind": ""}, None
        self.epoch += 1
        kind, flags = outcome.kind, tuple(outcome.flags)
        actions = {}
        if kind == "switched":
            on = bool(work.get("on"))
            self.notice = ("ok", T["bg_switch_on_done"] if on else T["bg_switch_off_done"])
            self.requested = False                                                  # 켜졌으면 연결 상태를 처음부터 다시 읽고, 꺼졌으면 읽지 않는다
            self.data, self.state = (None, "loading") if on else (None, "off")
            actions["reload_state"] = on
            actions["reload_connections"] = True                                    # 키 입력 칸·카드 설명도 함께 바뀌므로 설정 연결 정보를 다시 읽는다
        elif kind == "logged_in":
            self._merge_state(outcome.state)
            self.disconnect_failed = None
            self.notice = ("ok", T["bg_login_done"] + ((" " + T["bg_login_notes"]) if "notes" in flags else ""))
        elif kind == "checked":
            blog = outcome.blog
            if blog is not None and not blog.confirmed:
                self.check_info = blog
                actions["check_dialog"] = True
                return actions
            first, self.check_info = self.check_info, None
            self._merge_state(outcome.state)
            same = first is not None and blog is not None and (first.blog_id, first.name, first.url) == (blog.blog_id, blog.name, blog.url)
            self.notice = ("ok", T["bg_check_done"]) if same else ("warning", T["bg_check_changed"])
            actions["reload_state"] = outcome.state is None  # 서비스는 두 번째 읽기에서 이미 '연결됨' 을 적었다 — 어댑터가 쓴 뒤 상태를 다시 읽어 주므로 그 값을 쓰고, 없을 때만 셸이 다시 읽는다(표시만 거절한 경우에도 사실이 보인다 — 알려진 한계)
        elif kind == "disconnected":
            self._merge_state(outcome.state)
            self.disconnect_failed = None
            self.notice = ("ok", T["bg_disc_done_local"] if work.get("local") else T["bg_disc_done"])
        else:
            if outcome.post is not None and (self.post is None or outcome.post.project_id == self.post.project_id):
                self.post, self.post_state = outcome.post, "normal"
            text = {"reviewed": "bg_review_done", "approved": "bg_approve_done", "revoked": "bg_revoke_done"}.get(kind)
            if kind == "saved":
                parts = [T["bg_saved_done"]]
                parts += [T[key] for flag, key in (("adopted", "bg_saved_adopted"), ("unverified", "bg_saved_unverified"), ("notes", "bg_saved_notes")) if flag in flags]
                self.post_notice = ("ok" if "unverified" not in flags else "warning", " ".join(parts))
            elif kind == "revoked":
                # 승인 취소 뒤에는 어댑터가 `read_review`·글 상태를 **다시 읽은** 모습을 준다 — 취소했다는 문장은 그 모습이 '승인 아님' 일 때만 낸다. 영문·한글 쓰기가 부딪쳐 승인이 되살아났으면
                # (안전하지 않은 방향 — 취소했다고 믿은 승인이 남아 초안 저장이 통과) 단정하지 않고 사실을 알린다. 다시 읽은 모습이 없으면 문장 없이 글 상태를 다시 읽는다(A4 검증의 사실 1, DQ-42 와 같은 방향).
                again = outcome.post.slot(outcome.slot) if outcome.post is not None else None
                if again is None:
                    actions["reload_post"] = True
                else:
                    self.post_notice = ("warning", T["bg_revoke_still"]) if again.status in br.APPROVED_NOW else ("ok", T["bg_revoke_done"])
            elif text:
                self.post_notice = ("ok", T[text])
            if kind == "reviewed":
                self.label_problem = ""
        return actions

    def apply_write_failed(self, failure):
        """쓰기가 실패했다 — 입력은 그대로다. 상태가 바뀌었거나 글이 사라졌으면 `{"reload_post": 참}`, 연결 계열은 슬롯 상태를 다시 읽는다(`{"reload_state": 참}`)."""
        work, self.pending = self.pending or {"kind": ""}, None
        self.epoch += 1
        kind = getattr(failure, "kind", "internal")
        text = _failure_text(failure) if failure is not None else T["bg_fail_other"]
        actions = {}
        if work["kind"] in ("login", "check", "disconnect", "switch"):
            self.notice = ("error", text)
            self.check_info = None if work.get("step") != 2 else self.check_info
            if work["kind"] == "disconnect" and not work.get("local") and kind not in ("internal", "off", "state"):
                self.disconnect_failed = work.get("slot")
            actions["reload_state"] = work["kind"] != "switch"
            return actions
        if getattr(failure, "blocking", False):
            self.blocking = failure
        self.post_notice = ("error", text)
        if kind in RELOAD_KINDS or work["kind"] in ("save", "revoke"):                       # 승인 취소가 실패했어도(서비스가 취소는 했는데 다시 읽기만 실패했을 수 있다) 상태를 다시 읽어 그린다 — 취소했다는 말을 하지 않고 읽은 상태가 말한다
            actions["reload_post"] = True
        return actions

    def apply_write_cancelled(self):
        """취소로 끝났다(일이 이미 끝났어도 작업 틀이 결과를 버리고 취소로 알린다) — 문장을 추측하지 않는다: 고정 문장 하나만 보이고 슬롯 상태를 **반드시 다시 읽는다**(DQ-42)."""
        work, self.pending = self.pending or {"kind": ""}, None
        self.epoch += 1
        self.login_cancel = False
        if work["kind"] in ("login", "check", "disconnect", "switch"):
            self.notice = ("info", T["bg_login_cancel_sent"] if work["kind"] == "login" else T["bg_fail_other"])
            return {"reload_state": work["kind"] != "switch"}
        self.post_notice = ("info", T["bg_fail_other"])
        return {"reload_post": True}

    def apply_write_unexpected(self, error):
        self.pending = None
        self.epoch += 1
        self.check_info = None
        self.notice = ("error", T["bg_fail_other"])
        self.post_notice = ("error", T["bg_fail_other"])

    def clear_notice(self):
        self.notice = None

    # ---- 뷰모델 ----
    @staticmethod
    def _button_vm(text, a11y, enabled, why, primary=False):
        return {"text": text, "a11y": a11y, "enabled": bool(enabled), "why": T[why] if why else "", "primary": bool(primary)}

    def _slot_view(self, key):
        found = self.slot_state(key)
        name = SLOT_NAMES[key]
        buttons = br.connection_buttons(found, busy=self.busy, restoring=self.restoring(), login_open=True)
        if self.data is None or self.state != "normal":
            buttons = {item: (False, "bg_why_busy") for item in buttons}
        state = found.state if found is not None else "not_connected"
        state_text = br.state_text(state)
        waiting = self.pending is not None and self.pending.get("kind") == "login" and self.pending.get("slot") == key and self.busy
        working = ""
        if self.pending is not None and self.pending.get("slot") == key and self.busy:
            working = {"check": T["bg_check_working"], "disconnect": T["bg_disc_working"]}.get(self.pending.get("kind"), "")
        login_text = T["bg_login"] if state in ("login_needed", "not_connected") else T["bg_login_again"]
        login_a11y = T["bg_login_a11y" if login_text == T["bg_login"] else "bg_login_again_a11y"].format(slot=name)
        l_ok, l_why = buttons["login"]
        c_ok, c_why = buttons["check"]
        d_ok, d_why = buttons["disconnect"]
        retry = self.disconnect_failed == key
        return {
            "slot": key, "name": name, "pair": br.pair_text(key), "state": state, "state_text": state_text, "a11y": T["bg_slot_a11y"].format(slot=name, state=state_text),
            "note": T["bg_connected_note"] if state == STATE_CONNECTED else T["bg_state_not_connected_why"] if (found is None or not found.has_entry) else "",
            "blog_missing": T["bg_blog_missing"] if found is not None and found.has_entry and not found.blog_id_ok else "", "store": T["bg_store_closed"] if found is not None and not found.store_ok else "",
            "login": self._button_vm(login_text, login_a11y, l_ok and not waiting, l_why, primary=state == "login_needed"),
            "check": self._button_vm(T["bg_check"], T["bg_check_a11y"].format(slot=name), c_ok, c_why, primary=state == "needs_check"),
            "disconnect": self._button_vm(T["bg_disconnect"], T["bg_disconnect_a11y"].format(slot=name), d_ok, d_why),
            "retry": {"visible": retry, "again": self._button_vm(T["bg_disc_retry"], T["bg_disc_retry_a11y"].format(slot=name), d_ok, d_why, primary=True),
                      "local": self._button_vm(T["bg_disc_local"], T["bg_disc_local_a11y"].format(slot=name), d_ok, d_why)},
            "wait": {"visible": bool(waiting), "text": T["bg_login_cancel_sent"] if self.login_cancel else self.login_wait_text(), "cancel": self._button_vm(T["bg_login_cancel"], T["bg_login_cancel_a11y"].format(slot=name), waiting and not self.login_cancel, "")},
            "working": working,
        }

    def _switch_vm(self):
        """앱 토글(D-1176) 단추 하나의 뷰모델 — 지금 값과 반대 동작을 보인다(꺼짐이면 `Blogger 연결 켜기`, 켜짐이면 `끄기`)."""
        ok, why, on = self.switch_state()
        text = T["bg_switch_on"] if on else T["bg_switch_off"]
        a11y = T["bg_switch_on_a11y"] if on else T["bg_switch_off_a11y"]
        return {"on": bool(self.opens().blogger_app), "state_text": T["bg_switch_on_state"] if self.opens().blogger_app else T["bg_off_login"],
                "button": self._button_vm(text, a11y, ok, why, primary=on)}

    def connection_view(self):
        """설정의 Blogger 연결 구역 뷰모델 — 구역은 늘 보이고 맨 위에 앱 토글(D-1176) 단추가 있다. 꺼져 있으면 로그인 단추 없이 꺼짐 안내와 켜기 단추만 보인다."""
        opens = self.opens()
        base = {"title": T["bg_sec_title"], "desc": T["bg_sec_desc"], "a11y": T["bg_sec_a11y"], "pair_note": T["bg_pair_note"], "disc_note": T["bg_disc_note"], "busy": self.busy, "switch": self._switch_vm()}
        if not opens.blogger_login:
            return {**base, "visible": True, "off": T["bg_off_login"], "state": "off", "slots": [],
                    "notice": {"level": self.notice[0], "text": self.notice[1]} if self.notice else None}
        failure = getattr(self.failure, "user_message", "") if self.failure is not None else ""
        return {**base, "visible": True, "off": "", "state": self.state, "notice": {"level": self.notice[0], "text": self.notice[1]} if self.notice else None,
                "loading": {"text": T["bg_loading"], "a11y": T["bg_loading_a11y"]}, "error": {"text": failure or T["bg_load_failed"]},
                "reload": {"text": T["bg_reload"], "a11y": T["bg_reload_a11y"], "enabled": self.state != "loading" and not self.busy and not self.loading},
                "slots": [self._slot_view(key) for key in SLOTS] if self.state == "normal" and self.data is not None else []}

    def _summary_view(self, post, slot_post):
        summary = slot_post.summary
        if summary is None:
            return None
        lines = [T["bg_sum_title"].format(title=rules.shown(summary.title, TITLE_SHOWN) or T["post_untitled"]), T["bg_sum_labels"].format(n=len(summary.labels)), T["bg_sum_size"].format(n=f"{summary.html_chars:,}")]
        if summary.labels:
            lines.append(T["bg_sum_labels_list"].format(labels=rules.shown(", ".join(summary.labels), 200)))
        if summary.notes:
            lines.append(T["bg_sum_notes"].format(n=summary.notes))
        return lines

    def _layers(self, post):
        """두 층의 글자 배지 — 건강 효과 단정·키·토큰 모양(글 검토와 같은 함수). 막힘이 하나라도 있으면 `승인하기` 가 꺼진다."""
        health = post.health
        stage = getattr(health, "stage", "general") if health is not None else "general"
        badge = HEALTH_BADGE.get(stage, "check")
        health_line = T[HEALTH_TEXT.get(stage, "post_health_general")]
        names = {"pass": T["post_badge_pass"], "block": T["post_badge_block"], "check": T["post_badge_check"], "info": T["post_badge_info"]}
        layers = [{"key": "health", "title": T["bg_layer_health"], "badge": badge, "badge_text": names[badge], "lines": [health_line], "a11y": T["bg_layer_a11y"].format(title=T["bg_layer_health"], badge=names[badge])}]
        if post.spots:
            where = ", ".join(f"{name} {line}번째 줄" for name, line, _kind in post.spots[:3]) + (f" 외 {len(post.spots) - 3}건" if len(post.spots) > 3 else "")
            kinds = "·".join(dict.fromkeys(kind for _name, _line, kind in post.spots))
            layers.append({"key": "secret", "title": T["bg_layer_secret"], "badge": "block", "badge_text": names["block"], "lines": [T["post_secret_found"].format(where=where, kinds=kinds)],
                           "a11y": T["bg_layer_a11y"].format(title=T["bg_layer_secret"], badge=names["block"])})
        else:
            layers.append({"key": "secret", "title": T["bg_layer_secret"], "badge": "pass", "badge_text": names["pass"], "lines": [T["post_secret_none"]], "a11y": T["bg_layer_a11y"].format(title=T["bg_layer_secret"], badge=names["pass"])})
        return layers

    def _panel_view(self, post):
        slot = self.slot
        name = SLOT_NAMES[slot]
        slot_post = self._slot_post(slot)
        status = slot_post.status if slot_post is not None else st.NOT_STARTED
        restoring, busy = self.restoring(), self.busy or self.blocking is not None
        review_ok, review_why = br.review_state(slot_post, busy=busy, restoring=restoring)
        first = status in br.FIRST_TIME
        review_text = T["bg_review_start"] if first else T["bg_review_again"]
        approve_ok, approve_why = self.approval()
        revoke_ok, _revoke_why = br.revoke_state(slot_post, busy=busy, restoring=restoring)
        save_ok, save_why = self.save_state()
        opens = self.opens()
        approve_visible, revoke_visible, save_visible = status in br.APPROVABLE, status in br.APPROVED_NOW, status in br.SAVEABLE
        primary = "approve" if (approve_visible and approve_ok) else "save" if (save_visible and save_ok) else "review" if (review_ok and (first or status == st.PUBLISH_FAILED)) else ""
        if status in br.FIRST_TIME:
            info = T["bg_p_none"]
        elif status == st.REVIEW_REQUIRED:
            info = T["bg_p_review"]
        elif status == st.APPROVED:
            info = T["bg_p_approved"]
        elif status == st.DRAFT_SAVED:
            info = T["bg_p_saved"]
        elif status == st.PUBLISH_FAILED:
            info = T["bg_p_failed"]
        elif status == st.PUBLISHED_MANUAL:
            info = T["bg_p_direct"]
        else:
            info = ""
        summary = self._summary_view(post, slot_post) if slot_post is not None and status in br.SUMMARY_STATES else None
        stale = slot_post is not None and status in br.SUMMARY_STATES and slot_post.rendered_revision != post.revision
        layers = self._layers(post) if status in (st.REVIEW_REQUIRED, st.APPROVED) else []
        save_off = T["bg_save_off"] if (save_visible and not opens.blogger_draft) else ""
        found = self.slot_state(slot)
        blog_missing = bool(found is not None and found.has_entry and not found.blog_id_ok)          # 설정 카드의 `blog_missing` 과 같은 조건 — 고정 줄이 블로그 관리 단추를 고르는 데 쓴다(D1-3)
        return {
            "slot": slot, "name": name, "status": status, "status_line": T["post_status_line"].format(status=rules.status_text(status)), "info": info,
            "labels": {"visible": status in br.REVIEWABLE, "label": T["bg_labels_label"], "a11y": T["bg_labels_a11y"], "hint": T["bg_labels_hint"], "initial": ", ".join(slot_post.summary.labels) if (slot_post is not None and slot_post.summary is not None) else "",
                       "problem": T[br.LABEL_PROBLEMS[self.label_problem]] if self.label_problem in br.LABEL_PROBLEMS else ""},
            "review": {"visible": status in br.REVIEWABLE, "enabled": review_ok, "text": review_text, "a11y": T["bg_review_a11y"].format(slot=name, action=review_text), "why": T[review_why] if (review_why and status in br.REVIEWABLE) else "", "primary": primary == "review"},
            "approve": {"visible": approve_visible, "enabled": approve_ok, "text": T["bg_approve"], "a11y": T["bg_approve_a11y"].format(slot=name), "why": T[approve_why] if (approve_why and approve_visible) else "", "primary": primary == "approve"},
            "revoke": {"visible": revoke_visible, "enabled": revoke_ok, "text": T["bg_revoke"], "a11y": T["bg_revoke_a11y"].format(slot=name)},
            "save": {"visible": save_visible and opens.blogger_draft, "enabled": save_ok, "text": T["bg_save"], "a11y": T["bg_save_a11y"].format(slot=name), "why": T[save_why] if (save_why and save_visible) else "", "primary": primary == "save"},
            "save_off": save_off, "blog_missing": blog_missing, "summary": summary, "stale": T["bg_approve_why_stale"] if stale else "", "layers": layers,
            "working": {"review": T["bg_review_running"], "save": T["bg_save_working"]}.get(self.pending.get("kind", ""), "") if (self.pending is not None and self.busy and self.pending.get("slot") == slot) else "",
        }

    def post_card_view(self, project_id, revision):
        """글 상세의 'Blogger 초안' 카드 뷰모델 — 로그인 스위치가 닫혀 있으면 None(카드를 그리지 않는다). `wanted` 가 참이면 셸이 읽기를 시작한다(같은 글·판은 한 번만)."""
        if not self.opens().blogger_login:
            return None
        base = {"title": T["bg_post_title"], "head": T["bg_post_head"], "a11y": T["bg_post_a11y"], "summary_none": T["bg_sum_none"], "project_id": project_id, "wanted": self.needs_post(project_id, revision),
                "photo_title": T["pho_platform_title"], "photo_lines": [T[key] for key in PHOTO_PLATFORM_GUIDE["blogger"]],
                "notice": {"level": self.post_notice[0], "text": self.post_notice[1]} if self.post_notice else None, "blocking": self.blocking_view()}
        mine = self.post is not None and self.post.project_id == project_id
        if self.post_state == "error" and self.post_requested is not None and self.post_requested[0] == project_id:
            failure = getattr(self.post_failure, "user_message", "") if self.post_failure is not None else ""
            return {**base, "state": "error", "error": {"text": failure or T["bg_post_failed"], "button": T["bg_post_retry"]}, "chips": [], "panel": None}
        if not mine:
            return {**base, "state": "loading", "loading": {"text": T["bg_post_loading"], "a11y": T["bg_post_loading_a11y"]}, "chips": [], "panel": None}
        post = self.post
        chips = []
        for key in SLOTS:
            slot_post = post.slot(key)
            name = SLOT_NAMES[key]
            status = rules.status_text(slot_post.status if slot_post is not None else st.NOT_STARTED)
            chips.append({"key": key, "name": name, "text": T["bg_chip"].format(slot=name, status=status), "a11y": T["bg_chip_a11y"].format(slot=name, status=status), "selected": key == self.slot})
        panel = self._panel_view(post)
        if self.notice_guard is not None:
            base = {**base, "notice": self.notice_guard(base["notice"], panel["status"])}                    # 지금 상태에서 참이 아닌 문장은 내지 않는다(FLOW, 상태 × 문장 표)
        return {**base, "state": "normal", "chips": chips, "chips_a11y": T["bg_chip_pick_a11y"], "panel": panel}

    def blocking_view(self):
        failure = self.blocking
        if failure is None:
            return None
        key = "not_draft" if failure.code == "BLOGGER_NOT_DRAFT" else "unknown"
        return {"code_kind": key, "title": T[f"bg_block_{key}_title"], "body": T[f"bg_block_{key}_body"], "ok": T["bg_block_ok"], "a11y": T["bg_block_a11y"]}


__all__ = ["BloggerController", "CANCELLABLE", "LOGIN_SECONDS", "POST_KEY", "STATE_KEY"]
