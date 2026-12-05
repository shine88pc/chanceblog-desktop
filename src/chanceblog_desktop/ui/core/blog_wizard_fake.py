"""블로그 추가 단계 상태 기계의 **가짜 포트 모음**(UXREG-A 2-3, 결정 D-1150 이후) — 시험과 화면 시험(B 갈래)이 진짜 서비스·접속·파일 없이 흐름을 끝까지 돌려 보는 데 쓴다.

`FakeWizardProvider` 는 메모리에서만 일한다(파일·보관소·네트워크를 부르지 않는다 — 소스를 훑는 시험이 가져오기를 못박는다). 이름·번호는 모두 지어낸 예시다.
각 포트의 다음 결과를 `script(포트, 결과…)` 로 줄 세울 수 있다(결과가 예외 객체면 그것을 낸다 — 실패 시험). 줄이 비면 기본 동작을 한다: 키 고르기 성공(키가 저장된 것으로 친다) · 로그인 성공(로그인된 것으로 친다) ·
내 블로그 목록(예시 둘) · 저장 성공(판 번호가 오른다) · 연결 확인 성공. `calls` 에 불린 포트 이름이 순서대로 쌓인다(시험이 '한 번 누름에 한 번' 을 센다).
`InlineRunner` 는 스레드 없이 그 자리에서 일감을 돌리는 실행기다(`JobRunner` 와 같은 메서드 — 콜백도 그 자리에서 불린다). 시험이 결정적으로 돈다.
본문은 WIP 4 에서 규칙에 맞게 다듬는다 — WIP 1 은 공개 이름과 기본 동작만 있다.
"""
from __future__ import annotations

from .blogger import BlogChoice, BlogInfo, BlogList
from .blog_wizard import KeyResult, LoginResult, SaveResult, WizardProvider, WizardWorld
from .jobs import JobCancelled, JobFailure
from .text import T

SAMPLE_BLOGS = (("1234567890", "예시 블로그", "example-one.blogspot.com"), ("2345678901", "예시 블로그 둘", "example-two.example.org"))      # (번호, 이름, 정규화한 주소 호스트)


class InlineRunner:
    """스레드 없는 실행기 — `JobRunner` 와 같은 메서드. 일감과 콜백이 `start` 안에서 차례로 끝난다."""

    def __init__(self):
        self.started = []                                     # 시작한 일감 열쇠들(순서대로)
        self._running = set()

    def start(self, key, work, **callbacks):
        if key in self._running:
            return None
        self.started.append(key)
        self._running.add(key)
        outcome = None
        try:
            outcome = ("done", work(lambda fraction, text="": None, lambda: False))
        except JobCancelled:
            outcome = ("cancel", None)
        except JobFailure as failure:
            outcome = ("error", failure)
        except BaseException as error:                        # `JobRunner` 와 같다 — 기술 문구를 그대로 내보내지 않는다
            outcome = ("error", JobFailure(T["job_failed"], code=type(error).__name__))
        finally:
            self._running.discard(key)
        payload = callbacks.get("payload")
        name, value = outcome
        if name == "done" and callbacks.get("on_done"):
            callbacks["on_done"](value, payload)
        elif name == "error" and callbacks.get("on_error"):
            callbacks["on_error"](value, payload)
        elif name == "cancel" and callbacks.get("on_cancel"):
            callbacks["on_cancel"](payload)
        return object()

    def running(self, key=None):
        return bool(self._running) if key is None else key in self._running

    def cancel(self, key):
        return None

    def cancel_all(self):
        return None

    def join_all(self, timeout=2.0):
        return True


class FakeWizardProvider(WizardProvider):
    """메모리에서만 일하는 가짜 공급자."""
    sample = True

    def __init__(self, *, keys=(), logins=(), blogs=SAMPLE_BLOGS, more=False, refs=None, free=None, connect_open=True, store_ok=True):
        self.keys, self.logins, self.blogs, self.more = set(keys), set(logins), tuple(blogs), more
        self.refs = dict(refs or {})
        self.free = dict(free if free is not None else {"naver": "naver_a", "blogger": "blogger_ko", "github": "github_pages"})
        self.connect_open, self.store_ok = connect_open, store_ok
        self.version = 1
        self.calls = []                                       # 불린 포트 이름들(순서대로)
        self.requests = []                                    # (포트 이름, 요청) — 시험이 요청 내용을 본다
        self._scripts = {}

    def script(self, port, *outcomes):
        """그 포트의 다음 결과들을 줄 세운다(예외 객체는 그대로 낸다)."""
        self._scripts.setdefault(port, []).extend(outcomes)
        return self

    def _next(self, port, request):
        self.calls.append(port)
        self.requests.append((port, request))
        queue = self._scripts.get(port)
        if queue:
            outcome = queue.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return True, outcome
        return False, None

    def reread_state(self, request, progress, cancelled):
        found, outcome = self._next("reread_state", request)
        if found:
            return outcome
        return WizardWorld(free=dict(self.free), keys=frozenset(self.keys), logins=frozenset(self.logins), refs=dict(self.refs), store_ok=self.store_ok, connect_open=self.connect_open, version=str(self.version), sample=True)

    def register_key(self, request, progress, cancelled):
        found, outcome = self._next("register_key", request)
        if found:
            if getattr(outcome, "kind", "") == "ok":
                self.keys.add(request.slot)
            return outcome
        self.keys.add(request.slot)
        return KeyResult("ok")

    def login(self, request, progress, cancelled):
        found, outcome = self._next("login", request)
        if found:
            if getattr(outcome, "kind", "") == "ok":
                self.logins.add(request.slot)
            return outcome
        self.logins.add(request.slot)
        return LoginResult("ok")

    def list_blogs(self, request, progress, cancelled):
        found, outcome = self._next("list_blogs", request)
        if found:
            return outcome
        return BlogList(request.slot, tuple(BlogChoice(blog_id, name) for blog_id, name, _host in self.blogs), self.more)

    def save_blog(self, request, progress, cancelled):
        found, outcome = self._next("save_blog", request)
        if found:
            return outcome
        self.refs[request.slot] = request.blog_ref
        self.version += 1
        return SaveResult("saved", str(self.version))

    def check_blog(self, request, progress, cancelled):
        found, outcome = self._next("check_blog", request)
        if found:
            return outcome
        ref = self.refs.get(request.slot, "")
        name, host = next(((item[1], item[2]) for item in self.blogs if item[0] == ref), ("", ""))
        return BlogInfo(request.slot, ref, name, f"https://{host}/" if host else "", bool(request.confirmed))


__all__ = ["FakeWizardProvider", "InlineRunner", "SAMPLE_BLOGS"]
