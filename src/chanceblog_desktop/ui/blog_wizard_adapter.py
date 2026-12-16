"""블로그 추가 단계(UXREG-B)의 실제 공급자 — 단계 상태 기계의 포트(`ui/core/blog_wizard.WizardProvider`)를 기존 공급자 셋에 위임하는 얇은 어댑터다.

  · `reread_state` — 블로그 프로필(`ServiceBlogsProvider.load_blogs`)과 Blogger 연결 상태(`ServiceBloggerProvider.load_state`, 보관소의 칸 이름만 본다)와 스위치 열림(`ui/core/open_state`)을 **접속 없이** 읽어 `WizardWorld` 로 바꾼다. 키·토큰 값은 없고 있는지 없는지만 담는다.
  · `register_key` — 사용자가 고른 구글 JSON 파일 하나를 `ui/core/key_file.fill_from_file` 로 읽어, 검사를 지난 두 값을 `SecretBox` 에 담아 기존 키 등록 길(`ServiceKeysProvider.add_key`, 용도 `blogger`·별칭은 슬롯 이름 영문/한글)로 저장한다. 비밀 값은 이 경계를 넘지 않고 결과에는 종류만 있다. 이미 그 별칭의 키가 있으면 기존 길은 중복으로 거절하므로 `store_failed` 로 알린다(설정에서 지우거나 바꾸는 기존 길은 그대로다 — 여기서 지우고 다시 넣지 않는다).
  · `login`·`list_blogs`·`check_blog` — 기존 Blogger 공급자에 그대로 위임한다(새 접속 호스트·새 권한·스위치 활성화 없음. 스위치가 닫혀 있으면 서비스 관문이 접속 없이 멈춘다). 블로그 사이트에 직접 접속해 주소를 확인하는 길은 없다.
  · `save_blog` — 기존 블로그 저장(`ServiceBlogsProvider.save_blog`)으로 이름·`blog_ref` 만 채우고 나머지는 그 슬롯의 기본값이다. 저장 직전에 다시 읽어 카드로 보이는 자리이면 기본값으로 덮어쓰지 않고 `conflict` 로 끝낸다(상태 기계가 새로 읽어 자리를 다시 정한다).

기존 공급자 객체를 주입하면 그대로 쓰고(시험·같은 데이터 폴더를 쓰는 셸), 주입이 없으면 데이터 폴더로 만들되 **만드는 일은 메서드가 불릴 때** 한다 — 이 모듈을 가져오기만 해도 접속 부품(`net`·`service.blogger_flow`)이 불려 오지 않는다(`tests/test_ui_import_time.py`).
모든 메서드는 작업 스레드에서만 불리고 끝 두 인자는 `progress, cancelled` 다. 이 모듈은 PySide6 를 모른다.
"""
from __future__ import annotations

from .core import blog_form as bf
from .core import blog_wizard as bw
from .core.blogger import SLOT_NAMES, BloggerFailure, CheckRequest, ListBlogsRequest, LoginRequest
from .core.blogs import BlogFailure
from .core.jobs import JobCancelled, JobFailure
from .core.key_file import fill_from_file
from .core.keys import SecretBox
from .core.open_state import read_open_state
from .core.text import T

# 로그인 실패 문장(`blogger_adapter.LOGIN_REASON_KEY` 가 만든 것) → 단계 상태 기계의 이유 이름표.
# 어댑터가 서비스 이유 낱말을 고정 문장으로 바꿔 두었으므로, 그 문장에 든 이유 한 줄로 되짚는다(서버 글은 없다).
LOGIN_REASON_OF_TEXT = (("bg_reason_no_window", "no_window"), ("bg_reason_denied", "denied"), ("bg_reason_timeout", "timeout"),
                        ("bg_reason_scope", "scope"), ("bg_reason_busy", "busy"))


def _login_reason(failure):
    code = str(getattr(failure, "code", "") or "")
    if code in ("KEY_AUTH_FAILED", "BLOGGER_NOT_CONNECTED"):
        return "key_wrong"                                                   # 키가 없거나 구글이 키를 받아 주지 않았다 — 키 다시 고르기가 첫째 길이다
    if code in ("NETWORK_TIMEOUT", "LOGIN_TIMEOUT"):
        return "timeout"
    message = str(getattr(failure, "user_message", "") or "")
    for key, reason in LOGIN_REASON_OF_TEXT:
        if T[key] in message:
            return reason
    return "other"


class ServiceWizardProvider(bw.WizardProvider):
    """기존 공급자 셋(블로그·Blogger·키) 위의 단계 포트. 주입한 공급자의 `sample` 을 그대로 따른다."""

    def __init__(self, data_dir=None, *, blogs=None, blogger=None, keys=None, context_factory=None, open_state_reader=None):
        self._data_dir, self._factory = data_dir, context_factory
        self._blogs, self._blogger, self._keys = blogs, blogger, keys
        self._open_state = open_state_reader or read_open_state
        self.sample = bool(getattr(blogs, "sample", False)) if blogs is not None else False

    # ---- 기존 공급자 — 주입이 없으면 불릴 때 만든다(가져오기만으로는 접속 부품이 오지 않게) ----
    def _blogs_provider(self):
        if self._blogs is None:
            from .blogs_adapter import ServiceBlogsProvider
            self._blogs = ServiceBlogsProvider(self._data_dir, context_factory=self._factory)
        return self._blogs

    def _blogger_provider(self):
        if self._blogger is None:
            from .blogger_adapter import ServiceBloggerProvider
            self._blogger = ServiceBloggerProvider(self._data_dir, context_factory=self._factory)
        return self._blogger

    def _keys_provider(self):
        if self._keys is None:
            from .keys_adapter import ServiceKeysProvider
            self._keys = ServiceKeysProvider(self._data_dir, context_factory=self._factory)
        return self._keys

    # ---- 상태 다시 읽기(접속 없음) ----
    def reread_state(self, request, progress, cancelled):
        data = self._blogs_provider().load_blogs(progress, cancelled)
        if cancelled():
            raise JobCancelled()
        raws = {slot.key: slot.raw() for slot in data.slots}
        free = {kind: (bf.free_slot(kind, raws) or "") for kind in bf.KINDS}
        refs = {slot.key: slot.blog_ref for slot in data.slots if slot.blog_ref}
        state = self._blogger_provider().load_state(progress, cancelled)
        if cancelled():
            raise JobCancelled()
        slots = tuple(getattr(state, "slots", ()) or ())
        opened = self._open_state()
        return bw.WizardWorld(free=free,
                              keys=frozenset(slot.slot for slot in slots if slot.has_entry),
                              logins=frozenset(slot.slot for slot in slots if slot.logged_in),
                              refs=refs,
                              store_ok=all(slot.store_ok for slot in slots),
                              connect_open=bool(opened.blogger_login),
                              input_open=bool(opened.blogger_input),
                              version=str(data.version),
                              sample=bool(getattr(data, "sample", False)))

    # ---- 구글 앱 키 파일 → 기존 키 등록 길 ----
    def register_key(self, request, progress, cancelled):
        alias = SLOT_NAMES.get(request.slot)
        if alias is None:
            return bw.KeyResult("store_failed")
        keys = self._keys_provider()
        outcome = {}

        def fill(client_id, client_secret):
            box = SecretBox().put("client_id", client_id).put("client_secret", client_secret)
            try:
                keys.add_key("blogger", "", alias, box, False, progress, cancelled)
            except JobCancelled:
                outcome["cancelled"] = True
                raise
            except Exception:                                                # 중복 별칭·보관소 실패 등 — 값·예외 글은 남기지 않고 종류만 알린다
                outcome["store_failed"] = True
                raise
            finally:
                box.discard()

        result = fill_from_file(lambda: request.path, fill)
        if outcome.get("cancelled"):
            raise JobCancelled()
        if outcome.get("store_failed"):
            return bw.KeyResult("store_failed")
        return bw.KeyResult("ok" if result.kind == "filled" else result.kind if result.kind in bw.KEY_KINDS else "store_failed")

    # ---- Blogger 위임(로그인·목록·연결 확인) ----
    def login(self, request, progress, cancelled):
        try:
            self._blogger_provider().login(LoginRequest(request.slot, request.open_url, True), progress, cancelled)
        except JobCancelled:
            raise
        except JobFailure as failure:
            if cancelled():
                raise JobCancelled() from None
            return bw.LoginResult("failed", _login_reason(failure))
        return bw.LoginResult("ok")

    def list_blogs(self, request, progress, cancelled):
        return self._blogger_provider().list_blogs(ListBlogsRequest(request.slot), progress, cancelled)

    def check_blog(self, request, progress, cancelled):
        outcome = self._blogger_provider().check_blog(CheckRequest(request.slot, bool(request.confirmed)), progress, cancelled)
        blog = getattr(outcome, "blog", None)
        if blog is None:
            raise BloggerFailure(T["bg_fail_other"], code="NET_RESPONSE_INVALID", kind="retry")
        return blog

    # ---- 블로그 저장(기존 저장 길 — 이름·blog_ref 만, 나머지는 기본값) ----
    def save_blog(self, request, progress, cancelled):
        if request.slot not in bf.SLOTS:
            raise BlogFailure(T["blogs_fail_invalid"], code="CONTENT_INVALID", kind="invalid")
        blogs = self._blogs_provider()
        current = blogs.load_blogs(progress, cancelled)                      # 덮어쓰기 방지 — 카드로 보이는 자리(is_listed)는 기본값으로 덮지 않는다
        slot = current.by_key().get(request.slot)
        if slot is not None and bf.is_listed(request.slot, slot.raw()):
            raw_now, defaults = slot.raw(), bf.default_values(request.slot)
            rich = any(raw_now.get(name) != defaults.get(name) for name in defaults if name not in ("display_name", "alias", "blog_ref"))
            same_retry = slot.blog_ref == request.blog_ref and not rich      # 같은 블로그를 단계가 방금 저장한 모양 그대로 다시 저장하는 재시도만 예외다
            if not same_retry:
                raise BlogFailure(T["blogs_fail_conflict"], code="STORE_CONFLICT", kind="conflict")
        if cancelled():
            raise JobCancelled()
        raw = {**bf.default_values(request.slot), "display_name": request.display_name, "alias": request.display_name, "blog_ref": request.blog_ref}
        outcome = blogs.save_blog(request.slot, bf.typed_values(request.slot, raw), request.version, progress, cancelled)
        return bw.SaveResult(outcome.kind, str(outcome.data.version))


__all__ = ["ServiceWizardProvider"]
