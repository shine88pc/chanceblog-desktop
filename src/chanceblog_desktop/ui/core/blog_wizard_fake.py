"""블로그 추가 단계 상태 기계의 **가짜 포트 모음**(UXREG-A 2-3, 결정 D-1150 이후) — 시험과 화면 시험(B 갈래)이 진짜 서비스·접속·파일 없이 흐름을 끝까지 돌려 보는 데 쓴다.

`FakeWizardProvider` 는 메모리에서만 일한다(파일·보관소·네트워크를 부르지 않는다 — 소스를 훑는 시험이 가져오기를 못박는다). 이름·번호는 모두 지어낸 예시다.
각 포트의 다음 결과를 `script(포트, 결과…)` 로 줄 세울 수 있다(결과가 예외 객체면 그것을 낸다 — 실패 시험). 줄이 비면 기본 동작을 한다: 키 고르기 성공(키가 저장된 것으로 친다) · 로그인 성공(로그인된 것으로 친다) ·
내 블로그 목록(예시 둘) · 저장 성공(판 번호가 오른다 — 판이 다르거나 자리가 이미 찼으면 `conflict`) · 연결 확인 성공. `calls` 에 불린 포트 이름이 순서대로 쌓인다(시험이 '한 번 누름에 한 번' 을 센다).
실행기 둘: `InlineRunner` 는 스레드 없이 그 자리에서 일감을 돌린다(`JobRunner` 와 같은 메서드 — 콜백도 그 자리에서 불린다, 시험이 결정적으로 돈다). `ManualRunner` 는 일감을 받아 두었다가
시험이 `finish()` 로 하나씩 끝낸다 — '도는 중' 모습을 붙잡아 취소·처음으로·두 번 누름·낡은 결과를 시험한다.
`sample_views()` 는 화면 시험이 단계마다 그릴 뷰모델을 한 번에 받는 도우미다(`SAMPLE_VIEWS` 로도 읽힌다 — 읽을 때마다 새로 만든다).
"""
from __future__ import annotations

from . import blog_form as bf
from . import blog_wizard as bw
from .blog_wizard_ctl import BlogWizard
from .blogger import BlogChoice, BlogInfo, BlogList
from .jobs import JobCancelled, JobFailure
from .text import T

SAMPLE_BLOGS = (("1234567890", "예시 블로그", "example-one.blogspot.com"), ("2345678901", "예시 블로그 둘", "example-two.example.org"))      # (번호, 이름, 정규화한 주소 호스트)
SAMPLE_ADDRESS = "https://example-one.blogspot.com/"                                                                                     # 위 첫 블로그의 공개 주소
NOT_FOUND_ADDRESS = "https://nobody-here.blogspot.com/"                                                                                  # 위 목록에 없는 주소


class FakeFailure(JobFailure):
    """가짜 공급자가 내는 실패 — 진짜 `BlogFailure`·`BloggerFailure` 처럼 `.kind`·`.reason` 을 가진다(상태 기계는 이 값과 `.code` 만 읽는다)."""

    def __init__(self, user_message="예시 실패예요. 잠시 뒤 다시 해 주세요.", code="", *, kind="", reason=""):
        super().__init__(user_message, code)
        self.kind, self.reason = kind, reason


def _outcome(work, cancelled):
    """`jobs.Job._run` 과 같은 규칙으로 일감 하나를 돌린다 → `("done", 값)` · `("error", 실패)` · `("cancel", None)`."""
    try:
        result = work(lambda fraction, text="": None, cancelled)
    except JobCancelled:
        return "cancel", None
    except JobFailure as failure:
        return "error", failure
    except BaseException as error:                            # `JobRunner` 와 같다 — 기술 문구를 그대로 내보내지 않는다
        return "error", JobFailure(T["job_failed"], code=type(error).__name__)
    return ("cancel", None) if cancelled() else ("done", result)


def _call_back(callbacks, outcome):
    name, value = outcome
    payload = callbacks.get("payload")
    if name == "done" and callbacks.get("on_done"):
        callbacks["on_done"](value, payload)
    elif name == "error" and callbacks.get("on_error"):
        callbacks["on_error"](value, payload)
    elif name == "cancel" and callbacks.get("on_cancel"):
        callbacks["on_cancel"](payload)


class InlineRunner:
    """스레드 없는 실행기 — `JobRunner` 와 같은 메서드. 일감과 콜백이 `start` 안에서 차례로 끝난다."""

    def __init__(self):
        self.started = []                                     # 시작한 일감 열쇠들(순서대로)
        self.cancelled = []                                   # 취소를 알린 열쇠들
        self._running = set()

    def start(self, key, work, **callbacks):
        if key in self._running:
            return None
        self.started.append(key)
        self._running.add(key)
        try:
            outcome = _outcome(work, lambda: False)
        finally:
            self._running.discard(key)
        _call_back(callbacks, outcome)
        return object()

    def running(self, key=None):
        return bool(self._running) if key is None else key in self._running

    def cancel(self, key):
        self.cancelled.append(key)

    def cancel_all(self):
        return None

    def join_all(self, timeout=2.0):
        return True


class ManualRunner:
    """일감을 받아 두었다가 시험이 하나씩 끝내는 실행기 — 스레드 없이 '도는 중' 을 붙잡는다. 일감은 `finish()` 를 부를 때 비로소 돌고(공급자가 그때 불린다) 콜백도 그때 불린다."""

    def __init__(self):
        self.jobs = []                                        # 받은 일감들(순서대로) — 사전: key·work·callbacks·cancelled(참이면 취소 알림을 받았다)·done
        self.started = []                                     # 시작한 일감 열쇠들(순서대로)
        self.cancelled = []                                   # 취소를 알린 열쇠들

    def start(self, key, work, **callbacks):
        if self.running(key):
            return None
        job = {"key": key, "work": work, "callbacks": callbacks, "cancelled": False, "done": False}
        self.jobs.append(job)
        self.started.append(key)
        return job

    def running(self, key=None):
        return any(not job["done"] and (key is None or job["key"] == key) for job in self.jobs)

    def pending(self):
        return [job for job in self.jobs if not job["done"]]

    def cancel(self, key):
        self.cancelled.append(key)
        for job in self.jobs:
            if job["key"] == key and not job["done"]:
                job["cancelled"] = True

    def cancel_all(self):
        for job in self.pending():
            job["cancelled"] = True

    def join_all(self, timeout=2.0):
        return not self.pending()

    def finish(self, job=None):
        """돌고 있는 일감 하나를 끝낸다(안 주면 가장 먼저 받은 것) — 일감을 돌려 콜백을 부른다. 끝낼 일감이 없으면 False."""
        job = job if job is not None else next(iter(self.pending()), None)
        if job is None or job["done"]:
            return False
        outcome = _outcome(job["work"], lambda: job["cancelled"])
        job["done"] = True                                    # `Job` 처럼 콜백이 불리기 전에 '더 이상 돌지 않음' 으로 — 콜백 안에서 같은 열쇠로 다시 시작할 수 있다
        _call_back(job["callbacks"], outcome)
        return True

    def finish_all(self, limit=60):
        """도는 일감이 없을 때까지 끝낸다 → 끝낸 수(한도를 넘으면 멈춘다 — 끝나지 않는 연쇄를 시험이 알아차리게)."""
        count = 0
        while count < limit and self.finish():
            count += 1
        return count


class FakeWizardProvider(bw.WizardProvider):
    """메모리에서만 일하는 가짜 공급자."""
    sample = True

    def __init__(self, *, keys=(), logins=(), blogs=SAMPLE_BLOGS, more=False, refs=None, free=None, connect_open=True, input_open=True, store_ok=True):
        self.keys, self.logins, self.blogs, self.more = set(keys), set(logins), tuple(blogs), more
        self.refs = dict(refs or {})
        self._free = None if free is None else dict(free)
        self.connect_open, self.input_open, self.store_ok = connect_open, input_open, store_ok
        self.version = 1
        self.names = {}                                       # 슬롯 → 저장한 이름(시험이 저장된 모양을 본다)
        self.calls = []                                       # 불린 포트 이름들(순서대로)
        self.requests = []                                    # (포트 이름, 요청) — 시험이 요청 내용을 본다
        self._scripts = {}

    def script(self, port, *outcomes):
        """그 포트의 다음 결과들을 줄 세운다(예외 객체는 그대로 낸다)."""
        self._scripts.setdefault(port, []).extend(outcomes)
        return self

    def free(self):
        """종류 → 비어 있는 슬롯(채우는 순서대로 첫 빈 슬롯, 없으면 빈 글). `free=` 로 고정했으면 그 값."""
        if self._free is not None:
            return dict(self._free)
        return {kind: next((slot for slot in bf.KIND_SLOTS[kind] if slot not in self.refs), "") for kind in bf.KINDS}

    def _next(self, port, request, cancelled):
        self.calls.append(port)
        self.requests.append((port, request))
        if cancelled():                                       # 협조적 취소 — 진짜 포트는 일하는 도중에 `cancelled()` 를 본다
            raise JobCancelled()
        queue = self._scripts.get(port)
        if queue:
            outcome = queue.pop(0)
            if isinstance(outcome, BaseException):
                raise outcome
            return True, outcome
        return False, None

    def reread_state(self, request, progress, cancelled):
        found, outcome = self._next(bw.PORT_REREAD, request, cancelled)
        if found:
            return outcome
        return bw.WizardWorld(free=self.free(), keys=frozenset(self.keys), logins=frozenset(self.logins), refs=dict(self.refs), store_ok=self.store_ok, connect_open=self.connect_open,
                              input_open=self.input_open, version=str(self.version), sample=True)

    def register_key(self, request, progress, cancelled):
        found, outcome = self._next(bw.PORT_KEY, request, cancelled)
        if found:
            if getattr(outcome, "kind", "") == "ok":
                self.keys.add(request.slot)
            return outcome
        self.keys.add(request.slot)
        return bw.KeyResult("ok")

    def login(self, request, progress, cancelled):
        found, outcome = self._next(bw.PORT_LOGIN, request, cancelled)
        if found:
            if getattr(outcome, "kind", "") == "ok":
                self.logins.add(request.slot)
            return outcome
        self.logins.add(request.slot)
        return bw.LoginResult("ok")

    def list_blogs(self, request, progress, cancelled):
        found, outcome = self._next(bw.PORT_BLOGS, request, cancelled)
        if found:
            return outcome
        return BlogList(request.slot, tuple(BlogChoice(blog_id, name, host) for blog_id, name, host in self.blogs), self.more)

    def save_blog(self, request, progress, cancelled):
        found, outcome = self._next(bw.PORT_SAVE, request, cancelled)
        if found:
            if getattr(outcome, "kind", "") in ("saved", "unchanged"):
                self.refs[request.slot] = request.blog_ref
                self.names[request.slot] = request.display_name
            return outcome
        if request.version != str(self.version) or request.slot in self.refs:
            raise FakeFailure(code="STORE_CONFLICT", kind="conflict")
        self.refs[request.slot] = request.blog_ref
        self.names[request.slot] = request.display_name
        self.version += 1
        return bw.SaveResult("saved", str(self.version))

    def check_blog(self, request, progress, cancelled):
        found, outcome = self._next(bw.PORT_CHECK, request, cancelled)
        if found:
            return outcome
        ref = self.refs.get(request.slot, "")
        name, host = next(((item[1], item[2]) for item in self.blogs if item[0] == ref), ("", ""))
        return BlogInfo(request.slot, ref, name, f"https://{host}/" if host else "", bool(request.confirmed))


# ---- 시험·화면 시험용 도우미 -------------------------------------------------------------------------------------------------------------
def make_wizard(provider=None, runner=None, *, notify=None, start=True):
    """가짜 공급자·스레드 없는 실행기로 `BlogWizard` 를 만든다(`start` 면 첫 `reread` 까지 누른다)."""
    wizard = BlogWizard(provider if provider is not None else FakeWizardProvider(), runner if runner is not None else InlineRunner(), notify=notify)
    if start:
        wizard.send(bw.PRESS_REREAD)
        if isinstance(wizard.runner, ManualRunner):
            wizard.runner.finish_all()
    return wizard


def play(wizard, *steps):
    """누름을 차례로 넣는다 — 각 걸음은 `이름` 또는 `(이름, 값)`. 가짜 실행기(`ManualRunner`)면 누를 때마다 도는 일감을 모두 끝낸다. 마지막 `send` 결과를 돌려준다."""
    verdict = "ok"
    for step in steps:
        name, value = (step, None) if isinstance(step, str) else step
        verdict = wizard.send(name, value)
        if isinstance(wizard.runner, ManualRunner):
            wizard.runner.finish_all()
    return verdict


def _to_login(wizard):
    play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_PICK_KEY_FILE, "키 파일.json"))


def _to_address(wizard):
    _to_login(wizard)
    play(wizard, bw.PRESS_LOGIN)


def _to_fill(wizard, address=SAMPLE_ADDRESS):
    _to_address(wizard)
    play(wizard, (bw.PRESS_SUBMIT_ADDRESS, address))


def _to_confirm(wizard):
    _to_fill(wizard)
    play(wizard, bw.PRESS_REGISTER)


def _fail(**kw):
    return FakeFailure(**kw)


def _on_inline(builder):
    """표준 가짜(가짜 공급자 + 스레드 없는 실행기) 위에서 `builder(wizard)` 로 한 모습을 만드는 함수로 감싼다."""
    def make():
        wizard = make_wizard(FakeWizardProvider(), InlineRunner())
        builder(wizard)
        return wizard
    return make


def _builders():
    """샘플 이름 → 그 모습의 마법사를 만드는 함수(인자 없음). 이름은 화면 시험이 그대로 쓴다(`SAMPLE_VIEW_NAMES`)."""
    more_blogs = tuple((str(1000000000 + number), f"예시 블로그 {number}", f"example-{number}.example.org") for number in range(50))
    twin_blogs = (("1234567890", "예시 블로그", "example-one.blogspot.com"), ("2345678901", "같은 주소 둘째", "example-one.blogspot.com"))

    def kind(wizard):
        return None

    def kind_blocked(wizard):
        wizard.provider.connect_open = False
        wizard.provider._free = {"naver": "", "blogger": "blogger_ko", "github": "github_pages"}
        play(wizard, bw.PRESS_REREAD)

    def kind_working():
        runner = ManualRunner()
        wizard = make_wizard(FakeWizardProvider(), runner, start=False)
        wizard.send(bw.PRESS_REREAD)
        return wizard

    def key(wizard):
        play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"))

    def key_failed(wizard):
        wizard.provider.script(bw.PORT_KEY, bw.KeyResult("web_app"))
        play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_PICK_KEY_FILE, "키 파일.json"))

    def login(wizard):
        _to_login(wizard)

    def login_working():
        runner = ManualRunner()
        wizard = make_wizard(FakeWizardProvider(), runner)
        play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_PICK_KEY_FILE, "키 파일.json"))
        wizard.send(bw.PRESS_LOGIN)
        return wizard

    def login_denied(wizard):
        wizard.provider.script(bw.PORT_LOGIN, bw.LoginResult("failed", "denied"))
        _to_address(wizard)

    def login_key_wrong(wizard):
        wizard.provider.script(bw.PORT_LOGIN, bw.LoginResult("failed", "key_wrong"))
        _to_address(wizard)

    def address(wizard):
        _to_address(wizard)

    def address_problem(wizard):
        _to_address(wizard)
        play(wizard, (bw.PRESS_SUBMIT_ADDRESS, "http://192.168.0.1/"))

    def address_working():
        runner = ManualRunner()
        wizard = make_wizard(FakeWizardProvider(), runner)
        _to_address(wizard)
        wizard.send(bw.PRESS_SUBMIT_ADDRESS, SAMPLE_ADDRESS)
        return wizard

    def fill_found(wizard):
        _to_fill(wizard)

    def fill_several(wizard):
        wizard.provider.blogs = twin_blogs
        _to_fill(wizard)

    def fill_none(wizard):
        _to_fill(wizard, NOT_FOUND_ADDRESS)

    def fill_none_more(wizard):
        wizard.provider.blogs, wizard.provider.more = more_blogs, True
        _to_fill(wizard, NOT_FOUND_ADDRESS)

    def fill_empty(wizard):
        wizard.provider.blogs = ()
        _to_fill(wizard)

    def fill_dup(wizard):
        wizard.provider.refs = {"blogger_en": "1234567890"}
        _to_fill(wizard)

    def fill_name_error(wizard):
        _to_fill(wizard)
        play(wizard, (bw.PRESS_EDIT_NAME, "   "))

    def fill_number_error(wizard):
        _to_fill(wizard)
        play(wizard, (bw.PRESS_EDIT_NUMBER, "12a"))

    def fill_github(wizard):
        play(wizard, (bw.PRESS_CHOOSE_KIND, "github"), (bw.PRESS_SUBMIT_ADDRESS, "https://example-user.github.io/example-repo/"))

    def fill_naver(wizard):
        play(wizard, (bw.PRESS_CHOOSE_KIND, "naver"), (bw.PRESS_SUBMIT_ADDRESS, "https://blog.naver.com/example_id"))

    def save_working():
        runner = ManualRunner()
        wizard = make_wizard(FakeWizardProvider(), runner)
        _to_fill(wizard)
        wizard.send(bw.PRESS_REGISTER)
        return wizard

    def save_conflict(wizard):
        wizard.provider.script(bw.PORT_SAVE, _fail(code="STORE_CONFLICT", kind="conflict"))
        _to_fill(wizard)
        play(wizard, bw.PRESS_REGISTER)

    def save_disk(wizard):
        wizard.provider.script(bw.PORT_SAVE, _fail(code="DISK_FULL", kind="disk"))
        _to_fill(wizard)
        play(wizard, bw.PRESS_REGISTER)

    def confirm(wizard):
        _to_confirm(wizard)

    def check_auth(wizard):
        wizard.provider.script(bw.PORT_CHECK, _fail(code="BLOGGER_AUTH_EXPIRED", kind="check"))
        _to_confirm(wizard)

    def check_offline(wizard):
        wizard.provider.script(bw.PORT_CHECK, _fail(code="NETWORK_OFFLINE", kind="retry"))
        _to_confirm(wizard)

    def done_checked(wizard):
        _to_confirm(wizard)
        play(wizard, bw.PRESS_CONFIRM_BLOG)

    def done_unchecked(wizard):
        _to_confirm(wizard)
        play(wizard, bw.PRESS_LATER_CHECK)

    def done_github(wizard):
        fill_github(wizard)
        play(wizard, bw.PRESS_REGISTER)

    def cancelled():
        runner = ManualRunner()
        wizard = make_wizard(FakeWizardProvider(), runner)
        play(wizard, (bw.PRESS_CHOOSE_KIND, "blogger"), (bw.PRESS_PICK_KEY_FILE, "키 파일.json"))
        wizard.send(bw.PRESS_LOGIN)
        wizard.send(bw.PRESS_CANCEL)
        runner.finish_all()
        return wizard

    def reread_failed(wizard):
        wizard.provider.script(bw.PORT_REREAD, _fail(code="STORE_CORRUPT"))
        play(wizard, bw.PRESS_REREAD)

    def redo_key(wizard):
        _to_address(wizard)
        play(wizard, (bw.PRESS_REDO, bw.STEP_KEY))

    settled = {"kind": kind, "kind_blocked": kind_blocked, "key": key, "key_failed": key_failed, "login": login, "login_denied": login_denied, "login_key_wrong": login_key_wrong, "address": address,
               "address_problem": address_problem, "fill_found": fill_found, "fill_several": fill_several, "fill_none": fill_none, "fill_none_more": fill_none_more, "fill_empty": fill_empty,
               "fill_dup": fill_dup, "fill_name_error": fill_name_error, "fill_number_error": fill_number_error, "fill_github": fill_github, "fill_naver": fill_naver, "save_conflict": save_conflict,
               "save_disk": save_disk, "confirm": confirm, "check_auth": check_auth, "check_offline": check_offline, "done_checked": done_checked, "done_unchecked": done_unchecked,
               "done_github": done_github, "reread_failed": reread_failed, "redo_key": redo_key}
    standalone = {"kind_working": kind_working, "login_working": login_working, "address_working": address_working, "save_working": save_working, "cancelled": cancelled}
    return {**{name: _on_inline(builder) for name, builder in settled.items()}, **standalone}


SAMPLE_VIEW_NAMES = ("kind", "kind_blocked", "kind_working", "key", "key_failed", "login", "login_working", "login_denied", "login_key_wrong", "address", "address_problem", "address_working", "fill_found",
                     "fill_several", "fill_none", "fill_none_more", "fill_empty", "fill_dup", "fill_name_error", "fill_number_error", "fill_github", "fill_naver", "save_working", "save_conflict", "save_disk",
                     "confirm", "check_auth", "check_offline", "done_checked", "done_unchecked", "done_github", "cancelled", "reread_failed", "redo_key")


def sample_wizard(name):
    """그 이름의 모습에 선 `BlogWizard`(가짜 공급자) — 도는 중 모습(`*_working`)은 `ManualRunner` 위에서 일감이 돌기 직전에 멈춰 있다."""
    return _builders()[name]()


def sample_views():
    """단계·모습마다 그릴 뷰모델 → `{이름: 뷰모델}`(`SAMPLE_VIEW_NAMES` 순서). 불러 올 때마다 새로 만든다."""
    return {name: sample_wizard(name).view() for name in SAMPLE_VIEW_NAMES}


def __getattr__(name):                                        # `from .blog_wizard_fake import SAMPLE_VIEWS` — 가져올 때 새로 만든다(모듈을 불러오는 것만으로는 규칙을 돌리지 않는다)
    if name == "SAMPLE_VIEWS":
        return sample_views()
    raise AttributeError(name)


__all__ = ["FakeFailure", "FakeWizardProvider", "InlineRunner", "ManualRunner", "NOT_FOUND_ADDRESS", "SAMPLE_ADDRESS", "SAMPLE_BLOGS", "SAMPLE_VIEW_NAMES", "make_wizard", "play", "sample_views", "sample_wizard"]
