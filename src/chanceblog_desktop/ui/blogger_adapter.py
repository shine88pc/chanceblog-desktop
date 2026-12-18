"""설정의 Blogger 연결 구역과 글 상세의 'Blogger 초안' 카드(UI1C-BLOGGER, 결정 D-935에서 D-940)의 실제 공급자 — 서비스를 화면이 아는 모양(`ui/core/blogger.py`)으로 맞추는 얇은 어댑터다.
**화면 층이 Blogger 서비스를 부르는 곳은 이 파일 한 곳뿐**이고(글 흐름 어댑터 `posts_adapter.py` 는 한 줄도 바꾸지 않았다 — 그 파일의 규칙이 접속·스위치·`capabilities` 를 가져오지 않는다고 못박는다) 부르는 서비스 함수는 정확히 열둘이다:
  · 읽기 셋 — `projects.show_project`(읽기 전용 컨텍스트)·`blogger_review.read_review`(저장된 요약 — 접속·쓰기 없음)·`blogger_flow.status`(보관소의 칸 이름만 본다 — 값을 꺼내지 않고 접속하지 않는다)
  · 읽기 하나 더 — `blogger_blogs.list_blogs`(내 블로그 가져오기, INPUTS-2 B: 로그인한 계정의 블로그 이름·번호·공개 주소 호스트를 구글에 한 번 물어 목록으로 — 읽기 전용이고 스위치가 꺼졌거나 로그인 전이면 서비스 관문이 접속 없이 멈춘다)
  · 쓰기 여섯 — `blogger_flow.login`·`check`·`disconnect`·`save_draft` 와 `blogger_review.request_review`·`grant_approval`·`revoke_approval`(셋 모두 글 저장소 한 곳에만 쓰고 접속하지 않는다).
  · 쓰기 하나 더 — `blogger_switch.set_switch`(앱 토글 D-1176 — 확인창을 거친 켜기·끄기 값 하나를 데이터 폴더 파일에 쓰고 접속하지 않는다).
(`preview_blogger` 는 부르지 않는다 — 검토 결과가 같은 요약을 돌려준다, DQ-25.) 읽기 넷과 쓰기 여덟을 합쳐 정확히 열둘이다 — 시험이 소스를 훑어 이 목록과 같음을 못박는다.
서비스 모듈은 **함수 안에서만** 가져온다(`_flow`·`_review`·`_project` 한 곳씩) — `blogger_flow` 가 맨 위에서 `net.loopback`(→ `socket`)을 가져오므로 앱을 시작할 때 접속 부품이 불리지 않게 한다. 이 모듈은 스위치(`capabilities`)도 비밀(`keystore`·`connections`·`SecretFields`)도 가져오지 않는다 —
스위치는 서비스 관문이 읽고(어댑터는 오류 코드만 본다), 키는 서비스가 스스로 `ctx.get_keystore()` 로 쓴다.
**비밀을 받지 않는다**: 클라이언트 ID·시크릿은 기존 키 등록 대화상자가 맡는다. 이 모듈의 값 어디에도 로그인 값·클라이언트 값이 없다.
**대표 사진(`hero`)을 주지 않는다**: 승인한 요약에는 대표 사진이 없어 화면이 주면 승인한 글과 다른 글이 나간다(A4 한계). 저장 때 라벨은 **검토 때 라벨 그대로**(`read_review` 가 돌려준 값) 넘긴다.
서비스 오류(`AppError`)는 **종류**로만 나눠 고정 문장으로 알린다 — 서비스의 `notes`·`detail`·글 속 값은 화면에 나가지 않는다(DQ-12). 모든 공개 메서드는 작업 스레드에서만 불리고 끝 두 인자는 `progress, cancelled` 다.
브라우저를 여는 함수는 로그인 요청에 담겨 오고 기본값이 없다(없으면 열기를 시도하지 않고 서비스가 로그인 실패로 끝낸다 — DQ-40). 받은 열기 함수는 한 번 감싼다: 거짓을 돌려주면 예외를 내어 3분을 헛되이 기다리지 않게 한다(F-23).
이 모듈은 PySide6 도 스위치도 파일도 모른다.
"""
from __future__ import annotations

import time

from ..errors import AppError
from ..safe_host import AddressError, parse as parse_host
from ..service.context import make_context
from .adapters import is_folder
from .core import blogger_rules as br
from .core import post_rules as rules
from .core.blogger import (LOGIN_SECONDS, SLOTS, STATE_CONNECTED, BlogChoice, BlogInfo, BlogList, BloggerData, BloggerFailure, BloggerOutcome, BloggerPost, BloggerProvider, ReviewSummary, SlotPost, SlotState)
from .core.jobs import JobCancelled
from .core.text import T

KIND_OF_CODE = {"BLOGGER_NOT_CONNECTED": "fix_setup", "BLOGGER_LOGIN_FAILED": "fix_setup", "BLOGGER_AUTH_EXPIRED": "fix_setup", "BLOGGER_PERMISSION_DENIED": "fix_setup", "BLOGGER_NOT_FOUND": "fix_setup",
                "BLOGGER_SERVER_ERROR": "retry", "BLOGGER_API_NOT_ENABLED": "operator", "BLOGGER_NOT_DRAFT": "operator", "BLOGGER_DRAFT_UNKNOWN": "operator", "BLOGGER_IMAGE_UNSUPPORTED": "image",
                "CHECK_FAILED": "check", "SECRET_SHAPE_FOUND": "secret", "SECRET_IN_TEXT_BLOCKED": "secret", "CONTENT_INVALID": "internal", "CONTENT_NOT_FOUND": "notfound", "STATUS_TRANSITION_INVALID": "state",
                "STORE_CONFLICT": "state", "KEY_STORE_UNAVAILABLE": "fix_setup", "PUBLISH_IN_PROGRESS": "retry", "API_RATE_LIMITED": "wait", "NET_COOLDOWN": "wait", "NETWORK_OFFLINE": "retry", "NETWORK_TIMEOUT": "retry",
                "NET_TLS_FAILED": "fix_setup", "NET_RESPONSE_INVALID": "retry", "EXTERNAL_WRITE_DISABLED": "off", "NETWORK_DISABLED": "off", "CONFIRMATION_REQUIRED": "internal",
                "STORE_LOCKED": "locked", "DISK_FULL": "disk", "FILE_WRITE_FAILED": "io", "FILE_IN_USE": "io", "FILE_PATH_TOO_LONG": "io", "DATA_DIR_UNSAFE": "io", "STORE_RECOVERY_PENDING": "io", "MIGRATION_BLOCKED": "io",
                "MIGRATION_FAILED": "io", "STORE_CORRUPT": "corrupt", "SETTINGS_INVALID": "corrupt", "STORE_VERSION_UNSUPPORTED": "newer"}                  # 서비스 오류 코드 → 화면이 다르게 다룰 종류(나머지는 `internal`)
TEXT_OF_CODE = {"BLOGGER_NOT_CONNECTED": "bg_fail_not_connected", "BLOGGER_AUTH_EXPIRED": "bg_fail_auth_expired", "BLOGGER_PERMISSION_DENIED": "bg_fail_permission_denied", "BLOGGER_NOT_FOUND": "bg_fail_not_found",
                "BLOGGER_SERVER_ERROR": "bg_fail_server_error", "BLOGGER_API_NOT_ENABLED": "bg_fail_api_not_enabled", "BLOGGER_NOT_DRAFT": "bg_fail_not_draft", "BLOGGER_DRAFT_UNKNOWN": "bg_fail_draft_unknown",
                "CHECK_FAILED": "bg_fail_check", "SECRET_IN_TEXT_BLOCKED": "bg_fail_secret_plain", "STATUS_TRANSITION_INVALID": "bg_fail_state", "STORE_CONFLICT": "bg_fail_state", "KEY_STORE_UNAVAILABLE": "bg_fail_store",
                "PUBLISH_IN_PROGRESS": "bg_fail_in_progress", "NET_COOLDOWN": "bg_fail_rate_plain", "NETWORK_OFFLINE": "bg_fail_offline", "NETWORK_TIMEOUT": "bg_fail_offline", "NET_TLS_FAILED": "bg_fail_tls",
                "NET_RESPONSE_INVALID": "bg_fail_response", "EXTERNAL_WRITE_DISABLED": "bg_fail_off", "NETWORK_DISABLED": "bg_fail_off", "CONFIRMATION_REQUIRED": "bg_fail_unconfirmed", "CONTENT_NOT_FOUND": "post_fail_notfound",
                "STORE_LOCKED": "post_fail_locked", "DISK_FULL": "post_fail_disk", "FILE_WRITE_FAILED": "post_fail_io", "FILE_IN_USE": "post_fail_io", "FILE_PATH_TOO_LONG": "post_fail_io", "DATA_DIR_UNSAFE": "post_fail_io",
                "STORE_RECOVERY_PENDING": "post_fail_io", "MIGRATION_BLOCKED": "post_fail_io", "MIGRATION_FAILED": "post_fail_io", "STORE_CORRUPT": "post_fail_corrupt", "SETTINGS_INVALID": "post_fail_corrupt",
                "STORE_VERSION_UNSUPPORTED": "post_fail_newer"}
LOGIN_REASON_KEY = {"로그인 창구를 열 수 없어요": "bg_reason_no_window", "로그인을 허용하지 않았어요": "bg_reason_denied", "시간이 지났거나 취소했어요": "bg_reason_timeout", "로그인과 상관없는 요청이 너무 많이 왔어요": "bg_reason_flood",
                    "로그인 코드가 맞지 않아요": "bg_reason_bad_code", "로그인 값을 받지 못했어요": "bg_reason_no_value", "허용한 범위가 달라요": "bg_reason_scope", "다른 로그인이 아직 끝나지 않았어요": "bg_reason_busy"}      # 서비스의 이유 낱말 여덟 → 화면 낱말(시험이 열쇠가 `auth.REASONS` 와 같음을 본다)
IMPORT_TEXT_OF_CODE = {"BLOGGER_NOT_CONNECTED": "bgi_login_needed", "BLOGGER_PERMISSION_DENIED": "bgi_fail_denied", "BLOGGER_NOT_FOUND": "bgi_fail_not_found", "BLOGGER_SERVER_ERROR": "bgi_fail_server"}      # 내 블로그 가져오기만의 쉬운 문장 — 글 쓰기 문장("이 블로그에 글을 쓸 수 없어요")이 목록 읽기에 나가지 않게(나머지 코드는 위 표 그대로)
FIELD_BLOG_NUMBER = "블로그 번호(숫자)"                                      # 서비스가 블로그 번호 문제를 알리는 항목 이름(`blogger_flow._blog_id`)


def failure_of(error, *, action="read"):
    """서비스 오류 → 화면용 실패(종류 + 고정 문장 + 진단 코드). 문장에 들어가는 값은 **고정 이름**(칸 이름·위치·유형·사진 수·재시도 시각)뿐이고 입력한 글·블로그 이름·계정은 없다."""
    code = error.code
    kind = KIND_OF_CODE.get(code, "internal")
    slots = error.slots or {}
    if code == "BLOGGER_LOGIN_FAILED":
        reason = T[LOGIN_REASON_KEY.get(slots.get("이유"), "bg_reason_no_value")]
        text = T["bg_login_fail"].format(reason=reason)
    elif code == "BLOGGER_IMAGE_UNSUPPORTED":
        count = rules.shown(slots.get("사진 수"), 6)
        text = T["bg_fail_image"].format(n=count) if count.isdigit() else T["bg_fail_image_plain"]
    elif code == "SECRET_SHAPE_FOUND":
        where, kinds = slots.get("위치"), slots.get("유형")
        text = T["bg_fail_secret"].format(where=rules.shown(where, 80), kinds=rules.shown(kinds, 80)) if where and kinds else T["bg_fail_secret_plain"]
    elif code == "CONTENT_INVALID":
        kind, text = ("fix_setup", T["bg_fail_blog_number"]) if slots.get("항목") == FIELD_BLOG_NUMBER else ("internal", T["bg_fail_other"])
    elif code == "API_RATE_LIMITED":
        when = rules.shown(slots.get("재시도 가능 시각"), 40)
        text = T["bg_fail_rate"].format(when=when) if when else T["bg_fail_rate_plain"]
    elif action == "import" and code in IMPORT_TEXT_OF_CODE:
        text = T[IMPORT_TEXT_OF_CODE[code]]
    else:
        text = T[TEXT_OF_CODE.get(code, "bg_fail_other")]
    return BloggerFailure(text, code=code, kind=kind)


def _unconfirmed():
    return BloggerFailure(T["bg_fail_unconfirmed"], code="CONFIRMATION_REQUIRED", kind="internal")


# ---- 서비스 모듈 — 함수 안에서만 가져온다(한 모듈에 한 곳, 속성 접근으로만 쓴다) ----
def _flow(action, ctx, *args, **kwargs):
    from ..service import blogger_flow                                                  # 늦게 가져온다 — 맨 위 가져오기는 `net.loopback`(→ `socket`)을 앱 시작 때 불러온다
    if action == "status":
        return blogger_flow.status(ctx, *args, **kwargs)
    if action == "login":
        return blogger_flow.login(ctx, *args, **kwargs)
    if action == "check":
        return blogger_flow.check(ctx, *args, **kwargs)
    if action == "disconnect":
        return blogger_flow.disconnect(ctx, *args, **kwargs)
    return blogger_flow.save_draft(ctx, *args, **kwargs)


def _review(action, ctx, *args, **kwargs):
    from ..service import blogger_review
    if action == "read":
        return blogger_review.read_review(ctx, *args, **kwargs)
    if action == "request":
        return blogger_review.request_review(ctx, *args, **kwargs)
    if action == "grant":
        return blogger_review.grant_approval(ctx, *args, **kwargs)
    return blogger_review.revoke_approval(ctx, *args, **kwargs)


def _project(ctx, project_id):
    from ..service import projects
    return projects.show_project(ctx, project_id)


def _host_or_none(value):
    """서비스가 준 호스트 한 칸을 다시 본다 — 맨 호스트 모양이 아니면 None(원래 주소·자격증명이 화면 모양에 실리지 않게)."""
    if not isinstance(value, str):
        return None
    try:
        parsed = parse_host(value)
    except AddressError:
        return None
    return parsed.host if parsed.host == value and parsed.notices == ("scheme_added",) else None


def _switch(ctx, on):
    from ..service import blogger_switch                                               # 늦게 가져온다 — 다른 서비스 모듈과 같은 모양(한 모듈에 한 곳)
    return blogger_switch.set_switch(ctx, on, confirmed=True)


def _blogs(ctx, slot):
    from ..service import blogger_blogs                                                  # 늦게 가져온다 — `blogger_flow` 와 같은 이유(접속 부품을 앱 시작 때 불러오지 않는다)
    return blogger_blogs.list_blogs(ctx, slot)


def slot_state_of(found):
    """서비스의 슬롯 상태(`SlotStatus`) → 화면의 슬롯 상태 — 상태 글자와 켜짐 여부만 옮긴다(값·시각·갱신용 값은 없다)."""
    return SlotState(found.slot, found.state, bool(found.has_entry), bool(found.logged_in), bool(found.blog_id_ok), bool(found.store_ok))


class ServiceBloggerProvider(BloggerProvider):
    sample = False

    def __init__(self, data_dir=None, *, context_factory=None):
        self._data_dir, self._factory = data_dir, context_factory or make_context

    def _context(self, action):
        """서비스 컨텍스트 — 직접 정한 데이터 폴더가 없거나 파일이면 빈 화면이 아니라 쉬운 안내(홈·설정·글 검토와 같다). 만드는 것은 일할 때다(여는 것만으로는 아무것도 만들지 않는다)."""
        if self._data_dir is not None and not is_folder(self._data_dir):
            raise BloggerFailure(T["data_dir_missing"], code="DATA_DIR_NOT_FOUND", kind="io")
        try:
            return self._factory(data_dir=self._data_dir)
        except AppError as error:
            raise failure_of(error, action=action) from None

    # ---- 읽기(파일도 폴더도 만들지 않는다, 접속하지 않는다) ----
    def _read_slot(self, ctx, slot, action="read"):
        try:
            return slot_state_of(_flow("status", ctx.reading_only(), slot))
        except AppError as error:
            raise failure_of(error, action=action) from None

    def load_state(self, progress, cancelled):
        ctx = self._context("read")
        slots = []
        for key in SLOTS:
            if cancelled():
                raise JobCancelled()
            slots.append(self._read_slot(ctx, key))
        return BloggerData(tuple(slots))

    def _read_post(self, ctx, project_id, action="read"):
        """글 하나의 Blogger 모습 — 슬롯 둘의 상태·저장된 요약, 검토 중·승인됨 슬롯이 있으면 글 검토와 **같은 함수**(`post_rules`)의 두 점검(건강 효과 단정·키·토큰 모양)."""
        try:
            view = _project(ctx.reading_only(), project_id)
        except AppError as error:
            raise failure_of(error, action=action) from None
        slots = []
        for key in SLOTS:
            variant = view.variant(key)
            summary = None
            if variant.status in br.SUMMARY_STATES and variant.has_rendering and variant.rendered_revision == view.revision:
                try:
                    found = _review("read", ctx.reading_only(), project_id, key)
                    summary = ReviewSummary(found.summary.title, tuple(found.summary.labels), int(found.summary.html_chars), len(found.summary.notes))
                except AppError:
                    summary = None                                                         # 요약을 읽지 못한 글(손으로 고친 렌더링 …)은 요약 없음 — 화면이 '다시 검토해 주세요' 를 말하고 `승인하기` 는 꺼진다
            slots.append(SlotPost(key, variant.status, variant.rendered_revision, variant.error_code or "", summary))
        reviewing = any(item.status in (br.APPROVABLE | br.APPROVED_NOW) for item in slots)
        health = rules.health_of(view.title, view.source_content) if reviewing else None
        spots = rules.secret_spots(view.title, view.source_content, view.references, view.assets) if reviewing else ()
        return BloggerPost(view.project_id, view.title, view.revision, tuple(slots), health, spots, len(view.assets), br.hangul_share(view.source_content))

    def load_post_state(self, project_id, progress, cancelled):
        ctx = self._context("read")
        post = self._read_post(ctx, project_id)
        if cancelled():
            raise JobCancelled()
        return post

    # ---- 연결 쓰기(사용자가 눌렀을 때만) ----
    def login(self, request, progress, cancelled):
        """구글 로그인 한 번 — 브라우저 열기 함수는 요청에 담겨 온다(없으면 열기를 시도하지 않고 서비스가 로그인 실패로 끝낸다). 서비스가 창구 대기 틱(0.5초)마다 부르는 취소 확인에 경과를 실어 보낸다."""
        if request.confirmed is not True:
            raise _unconfirmed()
        ctx = self._context("login")
        opener, began = request.open_url, time.monotonic()

        def open_checked(url):
            if opener is None:
                raise RuntimeError("열기 함수가 없다")                                     # 서비스는 어떤 예외든 '브라우저 로그인 창을 못 엶' 이유 하나로 바꾼다(예외 문장은 버린다)
            if not opener(url):
                raise RuntimeError("브라우저가 열리지 않았다")                               # 운영체제가 못 열었다 — 서비스는 반환값을 보지 않으므로 예외로 바꿔 곧바로 끝내게 한다(F-23)

        def watch():
            progress(min(1.0, (time.monotonic() - began) / LOGIN_SECONDS), "")
            return cancelled()

        try:
            result = _flow("login", ctx, request.slot, open_url=open_checked, cancelled=watch)
        except AppError as error:
            if cancelled():
                raise JobCancelled() from None                                                  # 사용자가 취소했다 — 서비스의 '시간이 지났거나 취소했어요' 대신 취소로 알리고 화면이 상태를 다시 읽는다(DQ-42)
            raise failure_of(error, action="login") from None
        flags = (("replaced",) if result.replaced else ()) + (("notes",) if result.notes else ())
        return BloggerOutcome("logged_in", request.slot, state=self._read_slot(ctx, request.slot), flags=flags)

    def check_blog(self, request, progress, cancelled):
        """연결 확인 한 번 — `confirmed` 가 거짓이면 이름·주소·번호를 읽기만 하고(아직 '연결됨' 을 적지 않는다), 참이면 사람이 확인한 뒤의 두 번째 읽기다."""
        ctx = self._context("check")
        try:
            result = _flow("check", ctx, request.slot, confirmed=request.confirmed is True)
        except AppError as error:
            raise failure_of(error, action="check") from None
        blog = BlogInfo(request.slot, str(result.blog_id), str(result.name), str(result.url), bool(result.confirmed))
        return BloggerOutcome("checked", request.slot, state=self._read_slot(ctx, request.slot), blog=blog)

    def list_blogs(self, request, progress, cancelled):
        """내 블로그 가져오기 — 로그인한 계정의 블로그 이름·번호·공개 주소 호스트를 구글에 한 번 묻는 **읽기 전용** 호출이다(아무것도 쓰지 않고 연결 상태도 바꾸지 않는다). 슬롯이 맞지 않으면 서비스를 부르지 않는다.
        스위치가 꺼졌거나 로그인 전이면 서비스 관문이 접속 없이 멈춘다(어댑터는 오류 코드만 본다). 실패 문장은 목록을 읽는 일에 맞는 쉬운 말뿐이고 서버가 보낸 글은 없다."""
        if request.slot not in SLOTS:
            raise BloggerFailure(T["bg_fail_other"], code="CONTENT_INVALID", kind="internal")
        if cancelled():
            raise JobCancelled()
        ctx = self._context("import")
        try:
            result = _blogs(ctx, request.slot)
        except AppError as error:
            raise failure_of(error, action="import") from None
        if cancelled():
            raise JobCancelled()
        return BlogList(request.slot, tuple(BlogChoice(str(item.blog_id), str(item.name), _host_or_none(item.host)) for item in result.blogs), bool(result.more))

    def disconnect(self, request, progress, cancelled):
        """연결 끊기 — 확인(`confirmed`)이 없으면 서비스를 부르지 않는다. 이 PC 의 값만 지우기는 `this_pc_only` 와 `understood` 가 **둘 다** 참일 때만 그대로 넘긴다(서비스도 둘을 요구한다)."""
        if request.confirmed is not True:
            raise _unconfirmed()
        if request.this_pc_only is True and request.understood is not True:
            raise _unconfirmed()                                                                  # 이 PC 의 값만 지우기는 '이해했음' 까지 있어야 한다 — 하나만 오면 일반 끊기로 낮추지 않고 멈춘다(자동 실행보다 수동)
        ctx = self._context("disconnect")
        local = request.this_pc_only is True
        try:
            result = _flow("disconnect", ctx, request.slot, confirmed=True, this_pc_only=local, understood=local)
        except AppError as error:
            raise failure_of(error, action="disconnect") from None
        return BloggerOutcome("disconnected", request.slot, state=self._read_slot(ctx, request.slot), flags=("revoked",) if result.revoked else ())

    # ---- 글 쓰기(검토·승인·승인 취소는 글 저장소 한 곳, 초안 저장은 Blogger 쓰기) ----
    def review(self, request, progress, cancelled):
        ctx = self._context("review")
        try:
            _review("request", ctx, request.project_id, request.slot, tags=tuple(request.tags))
        except AppError as error:
            raise failure_of(error, action="review") from None
        return BloggerOutcome("reviewed", request.slot, post=self._read_post(ctx, request.project_id))

    def approve(self, request, progress, cancelled):
        """승인 — 확인창을 본 판과 지금 판이 같고 상태가 '검토 중' 이고 글 자신에 막힘이 없을 때만 서비스를 부른다(서비스도 승인 순간에 지금 원고로 다시 만들어 견주고 관문을 한 번 더 건다)."""
        if request.confirmed is not True:
            raise _unconfirmed()
        ctx = self._context("approve")
        try:
            current = _project(ctx.reading_only(), request.project_id)
        except AppError as error:
            raise failure_of(error, action="approve") from None
        if request.slot not in SLOTS or current.revision != request.revision or current.variant(request.slot).status not in br.APPROVABLE:
            raise BloggerFailure(T["bg_fail_state"], code="STATUS_TRANSITION_INVALID", kind="state")
        if rules.text_blocks(current.title, current.source_content, current.references, current.assets):
            raise BloggerFailure(T["bg_approve_why_blocked"], code="REVIEW_BLOCKED", kind="fix_post")
        try:
            _review("grant", ctx, request.project_id, request.slot)
        except AppError as error:
            raise failure_of(error, action="approve") from None
        return BloggerOutcome("approved", request.slot, post=self._read_post(ctx, request.project_id))

    def revoke(self, request, progress, cancelled):
        ctx = self._context("revoke")
        try:
            _review("revoke", ctx, request.project_id, request.slot)
        except AppError as error:
            raise failure_of(error, action="revoke") from None
        return BloggerOutcome("revoked", request.slot, post=self._read_post(ctx, request.project_id))

    def set_switch(self, request, progress, cancelled):
        """앱 토글(D-1176) — 확인(`confirmed`)이 없으면 서비스를 부르지 않는다. 켜는 것만으로는 접속하지 않고 아무것도 보내지 않는다."""
        if request.confirmed is not True or type(request.on) is not bool:
            raise _unconfirmed()
        ctx = self._context("switch")
        try:
            on = _switch(ctx, request.on)
        except AppError as error:
            raise failure_of(error, action="switch") from None
        return BloggerOutcome("switched", "", flags=(("on",) if on else ()))

    def save_draft(self, request, progress, cancelled):
        """초안 저장 — 확인(`confirmed`)이 없거나 저장 직전에 다시 읽은 슬롯 상태가 '연결됨' 이 아니면 서비스를 부르지 않는다(DQ-13 — 24시간 규칙의 둘째 방어). 라벨은 검토 때 저장된 것을 그대로 넘기고
        대표 사진(`hero`)은 주지 않는다(요약에 없어 주면 승인한 글과 다른 글이 나간다)."""
        if request.confirmed is not True:
            raise _unconfirmed()
        ctx = self._context("save")
        if self._read_slot(ctx, request.slot, "save").state != STATE_CONNECTED:
            raise BloggerFailure(T["bg_fail_needs_check"], code="BLOGGER_NOT_CONNECTED", kind="needs_check")
        try:
            reviewed = _review("read", ctx.reading_only(), request.project_id, request.slot)
        except AppError as error:
            raise failure_of(error, action="save") from None
        if reviewed.revision != request.revision:
            raise BloggerFailure(T["bg_approve_why_stale"], code="STATUS_TRANSITION_INVALID", kind="state")
        try:
            result = _flow("save_draft", ctx, request.project_id, request.slot, confirmed=True, tags=tuple(reviewed.tags))
        except AppError as error:
            raise failure_of(error, action="save") from None
        flags = (("adopted",) if result.adopted else ()) + (("unverified",) if not result.verified else ()) + (("notes",) if result.notes else ())
        return BloggerOutcome("saved", request.slot, post=self._read_post(ctx, request.project_id), flags=flags)


__all__ = ["ServiceBloggerProvider", "failure_of", "slot_state_of"]
