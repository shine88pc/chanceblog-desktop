"""블로그 추가 단계 상태 기계의 **전수·무작위·있을 법한 행동** 시험(UXREG-A 2-3, 결정 D-1150 이후).

세 가지로 나뉜다(접속·파일·창 없이 돈다 — 가짜 공급자와 스레드 없는 실행기만 쓴다).
  1) `ReachabilityTest` — 순수 규칙 `reduce` 를 **너비 우선으로 전수** 훑는다. 처음 상태에서 시작해 '지금 상태에서 일어날 수 있는 모든 사건'(모든 누름 × 값 묶음 + 도는 일의 모든 가능한 결과 + 낡은·엉뚱한 사건)을
     넣어 보고 나온 새 상태를 다시 훑는다. 모든 (상태, 사건) 짝에서 불변식(① 할 일은 많아야 하나 ② 단계가 바뀌면 다시 읽기 ③ 다시 읽기 결과는 새 할 일을 만들지 않는다 ④ 받을 수 없는 사건은 아무것도 안 바꾼다
     ⑤ 일하는 중이 아니면 누를 수 있는 단추가 있다 ⑥ 현재 단계는 단계 목록 안 ⑦ 보이는 단추는 실제로 받는다 ⑧ 친 글은 사라지지 않는다 + 요청의 모양)를 확인하고, 훑은 곳이 모든 단계·누름·실패 이유·갈래를 덮었는지
     (덮지 못한 이름이 있으면 시험이 빨갛다) 센다.
  2) `RandomWalkTest` — 진짜 컨트롤러(`BlogWizard` + 수동 실행기 + 가짜 공급자) 위에서 **씨앗이 정해진 무작위 사건** 3,000개 이상(누름·일감 끝내기·세상이 바뀜·다음 결과 줄 세우기)을 넣고 매번 불변식을 확인한다.
  3) `ProbableBehaviorTest` — 사람이 할 법한 행동(두 번 누르기·같은 메뉴 다시 누르기·뒤로 갔다 오기·이름 고쳤다 되돌리기·같은 블로그 두 번·화면 닫았다 열기·중간에 세상이 바뀜)을 단계마다 해 본다.
"""
import collections
import dataclasses
import json
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import blog_form as bf  # noqa: E402
from chanceblog_desktop.ui.core import blog_wizard as bw  # noqa: E402
from chanceblog_desktop.ui.core import blog_wizard_ctl as ctl  # noqa: E402
from chanceblog_desktop.ui.core import blog_wizard_fake as fake  # noqa: E402
from chanceblog_desktop.ui.core.blog_address import resolve  # noqa: E402
from chanceblog_desktop.ui.core.blogger import BlogChoice, BlogInfo, BlogList  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

REDUCE = bw.reduce                                                                    # 진짜 규칙 — 걸음 도중에 `bw.reduce` 를 감싸도(`Walker`) 시험 쪽 호출은 감싸지 않은 이것을 쓴다
KO, EN = "blogger_ko", "blogger_en"
ONE, TWO = "1234567890", "2345678901"
FREE = {"naver": "naver_a", "blogger": KO, "github": "github_pages"}
OPENER = "opener"                                                                     # 브라우저 여는 함수 대신 — 상태에는 담기지 않는다
ADDRESSES = (fake.SAMPLE_ADDRESS, fake.NOT_FOUND_ADDRESS, "https://example-user.github.io/example-repo/", "https://blog.naver.com/example_id", "http://127.0.0.1/")
JUNK_VALUES = (None, "", "x", "blogger", "naver", "github", "key", "login", "fill", 0, 1, 2, -1, True, 3.5, [], {}, ("a",), b"x", object(), "가" * 3000)


def world(**kw):
    base = dict(free=dict(FREE), free_slots=frozenset({KO, EN, "naver_a", "naver_b", "github_pages"}), keys=frozenset(), logins=frozenset(), refs={}, store_ok=True, connect_open=True, input_open=True, version="1", sample=True)
    base.update(kw)
    return bw.WizardWorld(**base)


WORLDS = (
    world(),                                                                                                                             # 처음 — 키도 로그인도 없다
    world(keys=frozenset({KO}), logins=frozenset({KO})),                                                                                 # 키·로그인이 있다
    world(keys=frozenset({KO})),                                                                                                         # 키만 있다
    world(keys=frozenset({KO}), logins=frozenset({KO}), store_ok=False),                                                                 # 키 보관소를 열 수 없다
    world(keys=frozenset({KO}), logins=frozenset({KO}), connect_open=False),                                                             # Blogger 연결이 꺼졌다
    world(keys=frozenset({KO}), logins=frozenset({KO}), free={"naver": "", "blogger": "", "github": ""}, free_slots=frozenset()),                                # 자리가 모두 찼다
    world(input_open=False),                                                                                                             # 키 입력이 닫혔고 키도 없다
    world(keys=frozenset({KO, EN}), logins=frozenset({KO, EN}), free={**FREE, "blogger": EN}, free_slots=frozenset({EN, "naver_a", "naver_b", "github_pages"}), refs={KO: "5555555555"}, version="2"),     # 그 사이 첫 자리에 다른 블로그가 들어왔다
    world(keys=frozenset({KO}), logins=frozenset({KO}), free={**FREE, "blogger": KO}, free_slots=frozenset({KO, "naver_a", "github_pages"}), refs={EN: ONE, "naver_b": "example_id"}),         # 같은 블로그가 이미 있다(다른 자리에)
    world(keys=frozenset({KO, EN}), logins=frozenset({KO, EN}), free={**FREE, "blogger": EN}, refs={KO: ONE}, version="3"),              # 첫 자리에 같은 블로그가 들어 있다(내 저장이 닿았다)
)
FAILURES_SAVE = (("STORE_CONFLICT", ""), ("STORE_LOCKED", ""), ("DISK_FULL", ""), ("FILE_WRITE_FAILED", ""), ("STORE_CORRUPT", ""), ("CONTENT_INVALID", ""), ("WHATEVER", ""), ("", "taken"), ("", "conflict"), ("", "invalid"))
FAILURES_CHECK = ("BLOGGER_AUTH_EXPIRED", "BLOGGER_NOT_CONNECTED", "BLOGGER_PERMISSION_DENIED", "BLOGGER_NOT_FOUND", "NETWORK_OFFLINE", "NET_TLS_FAILED", "BLOGGER_SERVER_ERROR", "WHATEVER")


# ---- 상태를 같은 것끼리 묶는 열쇠(세대 번호는 뺀다 — 처음으로를 누를 때마다 오르니까) -----------------------------------------------------------
def canon(value):
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return (type(value).__name__,) + tuple((item.name, canon(getattr(value, item.name))) for item in dataclasses.fields(value))
    if isinstance(value, dict):
        return tuple(sorted(((canon(key), canon(item)) for key, item in value.items()), key=repr))
    if isinstance(value, (set, frozenset)):
        return tuple(sorted((canon(item) for item in value), key=repr))
    if isinstance(value, (list, tuple)):
        return tuple(canon(item) for item in value)
    return value


def state_key(state):
    return canon(dataclasses.replace(state, generation=0))


def short(state):
    return (f"kind={state.kind!r} step={state.step} working={state.working!r} failure={state.failure!r} saved={state.saved} checked={state.checked} chosen={state.chosen!r} branch={state.branch!r} "
            f"forced={state.forced!r} retry={state.retry_port!r} slot={state.slot!r} cancelling={state.cancelling} refresh={state.refresh}")


class Violations:
    """어긴 것을 모아 둔다(처음 몇 개만 자세히) — 수십만 번의 검사가 첫 위반에서 멈추지 않고 한꺼번에 보이게. 훑기에서는 처음부터 그 상태까지 온 사건의 길도 적는다."""

    def __init__(self, limit=25):
        self.items, self.limit, self.checks, self.total = [], limit, 0, 0
        self.labels = collections.Counter()                           # 어긴 불변식 이름 → 횟수
        self.trail, self.context = None, None

    def path(self):
        if self.trail is None or self.context is None:
            return ""
        state, event = self.context
        steps, key = [describe(event)], state_key(state)
        while self.trail.get(key):
            key, last = self.trail[key]
            steps.append(describe(last))
        return " <= " + " < ".join(steps[:14])

    def check(self, condition, label, state, event=None):
        self.checks += 1
        if not condition:
            self.total += 1
            self.labels[label] += 1
            if self.labels[label] <= 2 and len(self.items) < self.limit:                                  # 이름마다 처음 둘만 자세히
                self.items.append(f"{label} | {short(state)} | event={event!r}{self.path()}"[:1500])


def describe(event):
    if isinstance(event, bw.Press):
        return f"Press({event.name},{event.value!r})"[:50]
    if isinstance(event, bw.Result):
        what = "cancel" if event.cancelled else f"fail:{getattr(event.failure, 'code', '')}{getattr(event.failure, 'kind', '')}{getattr(event.failure, 'reason', '')}" if event.failure is not None else type(event.value).__name__
        detail = getattr(event.value, "kind", "") or getattr(event.value, "branch", "") or ""
        return f"Result({event.port},{what},{detail})"[:60]
    return repr(event)[:30]


# ---- 불변식 ----------------------------------------------------------------------------------------------------------------------------
def sample_value(item):
    """뷰모델의 단추 하나를 누를 때 화면이 보내는 값."""
    if item["value"] is not None:
        return item["value"]
    return {"open_url": OPENER, "text": ADDRESSES[0]}.get(item["needs"])


def check_address(bad, state, event=None):
    """풀어낸 주소 불변식 — 대표 상태(`check_state`)뿐 아니라 전이 결과 상태(`check_transition`)에도 적용한다.

    훑기 큐에는 같은 모습(`signature`)마다 대표 몇 개만 들어가므로, 큐에 안 들어간 결과 상태는 `check_state` 를 거치지 않는다.
    목록 실패 뒤 주소 글을 고쳐 만드는 위반처럼 대표 밖 전이에서만 생기는 상태도 잡으려면 전이마다 결과 상태를 봐야 한다.
    """
    bad.check(state.address is None or resolve(state.address_text, want=state.kind) == state.address, "resolved address matches the field text (8)", state, event)   # 칸 글을 고치면 풀어낸 주소를 거둔다(결정 D-1161 보완) — 보이는 주소와 다른 블로그가 채워지면 안 된다
    bad.check(state.retry_port != bw.PORT_BLOGS or state.address is not None, "list retry keeps its resolved address", state, event)


def check_state(bad, state):
    """상태 한 장이 지켜야 할 것 — 뷰모델의 모양·막다른 곳 0·보이는 단추는 실제로 받는다."""
    view = bw.view_of(state)
    blank = bw.blank_view()
    bad.check(set(view) == set(blank) and all(set(view["fields"][key]) == set(spec) for key, spec in blank["fields"].items()), "view keys", state)
    try:
        bad.check(json.loads(json.dumps(view, ensure_ascii=False)) == view, "view json round trip", state)
    except (TypeError, ValueError):
        bad.check(False, "view not json", state)
    order = bw.STEPS.get(state.kind, (bw.STEP_KIND,))
    bad.check(state.step in order, "step in list (6)", state)
    bad.check(state.kind in ("",) + tuple(bw.KINDS) and state.branch in ("",) + tuple(bw.BRANCHES) and state.exit in bw.EXITS, "enum fields", state)
    bad.check(state.working in ("",) + tuple(bw.PORTS) and state.retry_port in ("",) + tuple(bw.PORTS), "port fields", state)
    bad.check(state.forced in ("", bw.STEP_KEY, bw.STEP_LOGIN) and state.acted <= {bw.STEP_KEY, bw.STEP_LOGIN} and state.return_to in ("", bw.STEP_SAVE), "forced/acted/return_to", state)
    bad.check(not state.confirming or state.working == bw.PORT_CHECK, "confirming only while checking", state)
    bad.check(not state.cancelling or bool(state.working), "cancelling only while working", state)
    bad.check(not state.refresh or state.working == bw.PORT_REREAD, "refresh only while rereading", state)
    bad.check(not state.checked or state.saved, "checked implies saved", state)
    bad.check(not state.saved or (bool(state.ref) and bool(state.chosen) and bool(state.slot) and state.kind != ""), "a saved state keeps the number and slot the check needs", state)
    bad.check(state.step != bw.STEP_DONE or state.saved, "done implies saved", state)
    bad.check(not state.chosen or bool(state.kind), "chosen implies kind", state)
    check_address(bad, state)
    steps = view["steps"]
    bad.check([item["state"] for item in steps].count("current") == 1 and [item["number"] for item in steps] == list(range(1, len(steps) + 1)) and view["current"] == state.step, "steps list", state)
    bad.check(all(item["state"] in bw.STEP_STATES for item in steps) and (not steps or steps[-1]["id"] == bw.STEP_DONE or state.kind == ""), "steps states", state)
    bad.check(all(not item["can_redo"] for item in steps) or (not state.working and not state.saved), "redo only before saving and when idle", state)
    if state.working:
        expected = ["cancel"] if bw._cancellable(state) and not state.cancelling else []
        bad.check([item["id"] for item in view["actions"]] == expected and view["notice"] is None and view["working"] == state.working and view["working_text"], "working view", state)
        return
    actions = view["actions"]
    bad.check(any(item["enabled"] for item in actions), "dead end (5)", state)
    for item in actions:
        verdict = bw.classify_press(state, bw.Press(item["id"], sample_value(item)))
        if item["enabled"]:
            bad.check(verdict == "ok", f"visible enabled button is accepted (7): {item['id']}", state)
        else:
            bad.check(bool(item["why"]) and verdict != "ok", f"disabled button has a reason and is refused: {item['id']}", state)
        bad.check(item["style"] in bw.STYLES and item["needs"] in bw.NEEDS and item["id"] in bw.PRESSES and item["text"] and item["a11y"], f"button shape: {item['id']}", state)
    for item in view["choices"]:
        bad.check(bw.classify_press(state, bw.Press(bw.PRESS_PICK_BLOG, item["index"])) == "ok", "listed choice is accepted (7)", state)
    name, number = view["fields"]["name"], view["fields"]["number"]
    for field_, press in ((name, bw.PRESS_EDIT_NAME), (number, bw.PRESS_EDIT_NUMBER)):
        if field_["visible"]:
            bad.check(bw.classify_press(state, bw.Press(press, "x")) == ("ok" if field_["editable"] else "ignored"), f"field editable matches the press: {press}", state)
    if view["fields"]["address"]["visible"]:
        bad.check(bw.classify_press(state, bw.Press(bw.PRESS_SUBMIT_ADDRESS, "x")) == "ok", "address field is accepted", state)


REQUEST_TYPES = {bw.PORT_REREAD: bw.ReadStateRequest, bw.PORT_LOGIN: bw.WizardLoginRequest, bw.PORT_SAVE: bw.SaveBlogRequest, bw.PORT_CHECK: bw.WizardCheckRequest}


def check_request(bad, new, effect):
    request, port = effect.request, effect.port
    from chanceblog_desktop.ui.core.blogger import ListBlogsRequest
    bad.check(isinstance(request, ListBlogsRequest if port == bw.PORT_BLOGS else REQUEST_TYPES[port]), f"request type: {port}", new, effect)
    if port != bw.PORT_REREAD:
        bad.check(bool(request.slot), f"request has a slot: {port}", new, effect)
    if port == bw.PORT_SAVE:
        problem = bf.problem_of(bf.SPEC["display_name"], request.display_name)
        bad.check(request.display_name == bf.clean_line(request.display_name) and not problem and bool(request.blog_ref) and isinstance(request.version, str), "save request is clean", new, effect)
        other = new.world.refs.get(request.slot) if new.world is not None else None
        bad.check(not other or bw._same_ref(new.kind, request.blog_ref, other), "never asks to overwrite another blog's slot", new, effect)
    if port == bw.PORT_CHECK:
        bad.check(new.saved and new.kind == "blogger", "check only after saving a Blogger blog", new, effect)
    if port in (bw.PORT_LOGIN, bw.PORT_BLOGS):
        bad.check(new.kind == "blogger", f"{port} is Blogger only", new, effect)


def is_reset_all(event, old, new):
    """'친 글을 지워도 되는' 사건 — 처음으로·하나 더 추가·다른 종류 고르기·세상이 종류 고르기로 되돌림."""
    if isinstance(event, bw.Press):
        if event.name in (bw.PRESS_RESTART, bw.PRESS_ADD_ANOTHER):
            return True
        if event.name == bw.PRESS_CHOOSE_KIND:
            return event.value not in (old.kind, old.prev_kind)
        return False
    return isinstance(event, bw.Result) and new.kind == "" and new.prev_kind == "" and new.step == bw.STEP_KIND and new.address_text == ""


def check_transition(bad, old, event, new, effect):
    """사건 하나가 상태를 바꾸는 방식이 지켜야 할 것(바꾸지 않는 사건은 값싸게 — 순수성 재확인은 상태를 바꾸거나 할 일을 만든 사건에만)."""
    check_address(bad, new, event)   # 결과 상태가 큐에 안 들어가 대표 검사를 못 받아도 풀어낸 주소 불변식은 전이마다 본다
    if new is old:
        bad.check(effect is None, "an unchanged state carries no task", old, event)
        if isinstance(event, bw.Press):
            bad.check(bw.classify_press(old, event) != "ok", "an accepted press builds a new state", old, event)
        elif isinstance(event, bw.Result):
            bad.check(not (bool(old.working) and event.generation == old.generation and event.port == old.working), "a valid result always moves the state", old, event)
        return
    again_state, again_effect = REDUCE(old, event)
    bad.check(canon(again_state) == canon(new) and again_effect == effect, "reduce is a pure function", old, event)
    if effect is not None:
        bad.check(isinstance(effect, bw.Effect) and effect.port in bw.PORTS and effect.generation == new.generation and new.working == effect.port, "effect shape", new, effect)
        check_request(bad, new, effect)
    else:
        bad.check(new.working in ("", old.working), "working changes only with a task (1)", old, event)
    if isinstance(event, bw.Press):
        verdict = bw.classify_press(old, event)
        if verdict != "ok":
            bad.check(new is old and effect is None, "a refused press changes nothing (4)", old, event)
        if new.step != old.step:
            bad.check(effect is not None and (effect.port == bw.PORT_REREAD or (event.name == bw.PRESS_REGISTER and effect.port == bw.PORT_SAVE)), "step change comes with a reread (2)", old, event)
    elif isinstance(event, bw.Result):
        valid = bool(old.working) and event.generation == old.generation and event.port == old.working
        if not valid:
            bad.check(new is old and effect is None, "a stale or stray result changes nothing (4)", old, event)
        if valid and event.port == bw.PORT_REREAD:
            bad.check(effect is None, "a reread result makes no new task (3)", old, event)
        if new.step != old.step and effect is None:
            bad.check(valid and event.port == bw.PORT_REREAD, "step change by a result is a reread settle or comes with a reread (2)", old, event)
        if new.step != old.step and effect is not None:
            bad.check(effect.port == bw.PORT_REREAD, "step change by a result starts a reread (2)", old, event)
    else:
        bad.check(new is old and effect is None, "a garbage event changes nothing (4)", old, event)
    ok_press = isinstance(event, bw.Press) and bw.classify_press(old, event) == "ok"
    if new.address_text != old.address_text:
        typed = ok_press and event.name in (bw.PRESS_EDIT_ADDRESS, bw.PRESS_SUBMIT_ADDRESS) and new.address_text == event.value[:bw.TEXT_CAP]
        bad.check(typed or is_reset_all(event, old, new), "typed address is never lost silently (8)", old, event)
    if old.remembered and not new.remembered:
        bad.check((ok_press and event.name == bw.PRESS_EDIT_NAME) or is_reset_all(event, old, new), "an edited name is remembered until typed back (8)", old, event)
    if old.saved and not new.saved:
        bad.check(is_reset_all(event, old, new) or (isinstance(event, bw.Press) and event.name == bw.PRESS_LEAVE), "a saved blog stays saved until a restart (8)", old, event)


# ---- 사건 알파벳(전수 훑기) ------------------------------------------------------------------------------------------------------------
def presses():
    out = [bw.Press(name) for name in bw.PRESSES if name not in (bw.PRESS_CHOOSE_KIND, bw.PRESS_REDO, bw.PRESS_CHOOSE_KEY_CARD, bw.PRESS_LOGIN, bw.PRESS_EDIT_ADDRESS, bw.PRESS_SUBMIT_ADDRESS, bw.PRESS_PICK_BLOG, bw.PRESS_EDIT_NAME,
                                                  bw.PRESS_EDIT_NUMBER)]
    out += [bw.Press(bw.PRESS_CHOOSE_KIND, value) for value in (*bw.KINDS, "bogus")]
    out += [bw.Press(bw.PRESS_REDO, value) for value in (*bw.STEPS["blogger"], "bogus")]
    out += [bw.Press(bw.PRESS_CHOOSE_KEY_CARD, value) for value in (KO, EN, "bogus", "")]
    out += [bw.Press(bw.PRESS_LOGIN, value) for value in (OPENER, None)]
    out += [bw.Press(bw.PRESS_EDIT_ADDRESS, value) for value in (*ADDRESSES, "")]
    out += [bw.Press(bw.PRESS_SUBMIT_ADDRESS, value) for value in (*ADDRESSES, "")]
    out += [bw.Press(bw.PRESS_PICK_BLOG, value) for value in (0, 1, 2, -1, 99)]
    out += [bw.Press(bw.PRESS_EDIT_NAME, value) for value in ("새 이름", "", "가" * 31, "<b>")]
    out += [bw.Press(bw.PRESS_EDIT_NUMBER, value) for value in (TWO, "12a")]
    return out


PRESS_EVENTS = presses()
JUNK_EVENTS = (None, "restart", 5, ["reread"], object(), bw.Effect(bw.PORT_REREAD, None), bw.Press("no_such_press"), bw.Press(None), bw.Press(["restart"]))


def blog_lists(slot):
    one = BlogChoice(ONE, "예시 블로그", "example-one.blogspot.com")
    two = BlogChoice(TWO, "예시 블로그 둘", "example-two.example.org")
    twin = BlogChoice(TWO, "같은 주소 둘째", "example-one.blogspot.com")
    many = tuple(BlogChoice(str(1000000000 + number), f"블로그 {number}", f"many-{number}.example.org") for number in range(60))
    return (BlogList(slot, (one, two)), BlogList(slot, (one, twin)), BlogList(slot, (two,)), BlogList(slot, ()), BlogList(slot, many), BlogList(slot, many[:3], True), BlogList("other_slot", (one,)), None, "oops")


def results_for(state):
    """도는 일의 가능한 모든 결과(+ 낡은·엉뚱한 결과) — 값은 지금 상태에서 만든다(슬롯·번호가 맞아야 받아들여지는 것들)."""
    port, generation = state.working, state.generation
    out = [bw.Result(port, cancelled=True, generation=generation), bw.Result(port, value=None, generation=generation)]
    failure = lambda **kw: bw.Result(port, failure=fake.FakeFailure(**kw), generation=generation)               # noqa: E731
    value = lambda item: bw.Result(port, value=item, generation=generation)                                      # noqa: E731
    if port == bw.PORT_REREAD:
        out += [value(item) for item in WORLDS] + [failure(code="STORE_CORRUPT")]
    elif port == bw.PORT_LOGIN:
        out += [value(bw.LoginResult("ok"))] + [value(bw.LoginResult("failed", reason)) for reason in (*bw.LOGIN_REASONS, "bogus")] + [value(bw.LoginResult("weird")), failure(code="KEY_AUTH_FAILED"), failure(reason="denied"),
                                                                                                                                      failure(code="NETWORK_TIMEOUT")]
    elif port == bw.PORT_BLOGS:
        out += [value(item) for item in blog_lists(state.slot)] + [failure(code="BLOGGER_SERVER_ERROR"), failure(code="BLOGGER_AUTH_EXPIRED")]
    elif port == bw.PORT_SAVE:
        out += [value(bw.SaveResult("saved", "2")), value(bw.SaveResult("unchanged", "")), value(bw.SaveResult("weird")), value("saved")]
        out += [failure(code=code, kind=kind) for code, kind in FAILURES_SAVE]
    else:
        info = BlogInfo(state.slot, state.ref, "예시 블로그", "https://example-one.blogspot.com/", state.confirming)
        out += [value(info), value(BlogInfo(state.slot, "5555555555", "다른 블로그", "https://other.example.org/")), value(BlogInfo(state.slot, "", "번호 없음", "")), value("info")]
        out += [failure(code=code) for code in FAILURES_CHECK]
    out += [bw.Result(port, value=None, generation=generation + 1), bw.Result("login" if port != bw.PORT_LOGIN else "save_blog", value=None, generation=generation)]
    return out


def events_for(state):
    out = list(PRESS_EVENTS)
    if state.working:
        out += results_for(state)
    out += list(JUNK_EVENTS)
    return out


class Stats:
    def __init__(self):
        self.states, self.pairs = 0, 0
        self.accepted = collections.Counter()                         # 받아들인 누름 이름 → 횟수
        self.refused = collections.Counter()
        self.positions = set()                                        # (종류, 단계)
        self.failures, self.branches, self.notes, self.exits = set(), set(), set(), set()
        self.flags = set()                                            # 도달한 특별한 모습들
        self.effects = collections.Counter()
        self.signatures = 0

    def observe(self, state):
        """훑은 상태와 사건이 만들어 낸 상태(큐에 안 넣은 것도) 모두에서 '이런 모습에 닿았다' 를 적는다."""
        self.positions.add((state.kind, state.step))
        if state.failure:
            self.failures.add(state.failure)
        if state.branch:
            self.branches.add(state.branch)
        if state.note:
            self.notes.add(state.note)
        if state.exit:
            self.exits.add(state.exit)
        flags = self.flags
        for name, on in (("saved", state.saved), ("checked", state.checked), ("forced", bool(state.forced)), ("other_account", state.other_account), ("return_to", bool(state.return_to)), ("refresh", state.refresh),
                         ("cancelling", state.cancelling), ("confirming", state.confirming), ("working", bool(state.working)), ("more", state.more), ("name_edited", state.name_edited),
                         ("remembered", bool(state.remembered)), ("problem", state.problem is not None), ("ref_error", bool(state.ref_error)), ("generation", state.generation > 0), ("several", state.branch == "several"),
                         ("failure_text", bool(state.failure_text)), ("saved_taken", state.failure == "save:taken")):
            if on:
                flags.add(name)

    def visit(self, state):
        self.states += 1
        self.observe(state)

    def transition(self, state, event, new, effect):
        self.pairs += 1
        if isinstance(event, bw.Press) and isinstance(event.name, str):
            (self.accepted if bw.classify_press(state, event) == "ok" else self.refused)[event.name] += 1
        if effect is not None:
            self.effects[effect.port] += 1
        if new is not state:
            self.observe(new)


def signature(state):
    """상태를 '같은 모습' 으로 묶는 이름표 — 같은 모습 상태는 몇 개(`QUOTA`)만 대표로 훑는다(친 글·세상 값이 조금씩 다른 것까지 다 훑으면 끝없이 늘어난다)."""
    return (state.kind, state.step, state.working, state.confirming, state.cancelling, state.refresh, state.failure, state.retry_port, state.branch, state.saved, state.checked, state.forced,
            state.other_account, state.return_to, bool(state.chosen), state.exit, bool(state.note))


def explore(quota, cap):
    """너비 우선 훑기 — 새 모습(`signature`)마다 `quota` 개까지 대표를 큐에 넣고, 모든 (상태, 사건) 짝은 훑은 상태에서 전수로 만든다. 한 상태에서 나온 새 상태가 한도 밖이어도 그 짝의 검사는 이미 했다."""
    start = bw.new_state()
    seen, per_signature = {state_key(start)}, collections.Counter({signature(start): 1})
    queue = collections.deque([start])
    bad, stats = Violations(), Stats()
    bad.trail = {state_key(start): None}
    while queue:
        state = queue.popleft()
        bad.context = (state, None)
        check_state(bad, state)
        stats.visit(state)
        for event in events_for(state):
            new, effect = REDUCE(state, event)
            bad.context = (state, event)
            check_transition(bad, state, event, new, effect)
            stats.transition(state, event, new, effect)
            if new is state:
                continue
            key = state_key(new)
            if key in seen or len(seen) >= cap:
                continue
            mark = signature(new)
            if per_signature[mark] < quota:
                per_signature[mark] += 1
                seen.add(key)
                bad.trail[key] = (state_key(state), event)
                queue.append(new)
    stats.signatures = len(per_signature)
    return bad, stats, len(seen), bool(queue)


QUOTA, CAP = 2, 4000
_EXPLORED = {}


def explored():
    if "result" not in _EXPLORED:
        _EXPLORED["result"] = explore(QUOTA, CAP)
    return _EXPLORED["result"]


# ================================================================================================================================
class ReachabilityTest(unittest.TestCase):
    def test_no_invariant_is_broken_in_any_reachable_state_and_transition(self):
        bad, stats, count, _truncated = explored()
        self.assertEqual(bad.items, [], f"{bad.total}건 위반(검사 {bad.checks}번, 상태 {count}개)")
        self.assertGreater(bad.checks, 100000)

    def test_the_walk_is_big_enough_and_ended_by_running_out_of_new_shapes_not_by_the_cap(self):
        _bad, stats, count, leftover = explored()
        self.assertEqual(stats.states, count)
        self.assertFalse(leftover, "큐가 비어야 훑기가 끝난 것이다")
        self.assertLess(count, CAP, "한도에 걸려 멈췄다 — 새 모습을 다 훑지 못했다")
        self.assertGreater(stats.signatures, 250, "서로 다른 모습의 수가 너무 적다 — 사건 알파벳이 막혔다")
        self.assertGreater(count, 500)
        self.assertGreater(stats.pairs, 40000)

    def test_every_step_of_every_kind_was_reached(self):
        _bad, stats, _count, _truncated = explored()
        expected = {("", bw.STEP_KIND)} | {(kind, step) for kind, order in bw.STEPS.items() for step in order}
        self.assertEqual(sorted(expected - stats.positions), [])

    def test_every_press_name_was_accepted_somewhere_and_refused_somewhere(self):
        _bad, stats, _count, _truncated = explored()
        self.assertEqual(sorted(set(bw.PRESSES) - set(stats.accepted)), [], "한 번도 받아들여지지 않은 누름이 있다")
        self.assertEqual(sorted(set(bw.PRESSES) - set(stats.refused) - {bw.PRESS_RESTART, bw.PRESS_REREAD, bw.PRESS_LEAVE}), [], "한 번도 거절되지 않은 누름이 있다 — 알파벳이 부족하다")

    def test_every_failure_label_branch_and_special_shape_was_reached(self):
        _bad, stats, _count, _truncated = explored()
        expected = {"reread", "list:failed", "save:taken", "address:ip", "address:wrong_kind", "address:empty"}
        expected |= {"login:" + reason for reason in bw.LOGIN_REASONS}
        expected |= {"save:" + kind for kind in bw.SAVE_FAILURES}
        expected |= {"check:" + kind for kind in bw.CHECK_FAILURES}
        self.assertEqual(sorted(expected - stats.failures), [])
        self.assertEqual(set(bw.BRANCHES) - stats.branches, set())
        self.assertEqual(stats.exits, {"write", "blogs"})
        self.assertEqual(set(bw.NOTES) - stats.notes, set(), "한 번도 안 보인 알림 이름표가 있다")
        needed = {"saved", "checked", "forced", "other_account", "return_to", "refresh", "cancelling", "confirming", "working", "more", "name_edited", "remembered", "problem", "ref_error", "generation", "several",
                  "failure_text", "saved_taken"}
        self.assertEqual(sorted(needed - stats.flags), [])

    def test_every_port_was_started_and_only_one_task_per_event(self):
        _bad, stats, _count, _truncated = explored()
        self.assertEqual(set(stats.effects), set(bw.PORTS))

    def test_a_garbage_value_in_any_press_never_raises_in_a_sample_of_states(self):
        """알파벳 밖의 값(자료형이 다른 것·너무 긴 글·객체)을 모든 누름에 넣어도 예외가 나지 않고 거절된 것은 상태를 안 바꾼다."""
        wizards = [fake.sample_wizard(name) for name in fake.SAMPLE_VIEW_NAMES]
        count = 0
        for wizard in wizards:
            state = wizard.state
            for name in bw.PRESSES:
                for value in JUNK_VALUES:
                    event = bw.Press(name, value)
                    new, effect = REDUCE(state, event)
                    count += 1
                    if bw.classify_press(state, event) != "ok":
                        self.assertIs(new, state, (name, value, short(state)))
                    else:
                        self.assertTrue(effect is None or effect.port in bw.PORTS)
                    self.assertIn(bw.classify_press(state, event), ctl.SEND_RESULTS)
        self.assertGreater(count, 10000)


# ================================================================================================================================
class Walker:
    """진짜 컨트롤러 + 수동 실행기 + 가짜 공급자 위의 무작위 걸음."""

    def __init__(self, seed, *, keys=(), logins=()):
        self.rng = random.Random(seed)
        self.provider = fake.FakeWizardProvider(keys=keys, logins=logins)
        self.runner = fake.ManualRunner()
        self.wizard = fake.make_wizard(self.provider, self.runner)
        self.bad = Violations()
        self.events, self.transitions = 0, 0
        self.accepted = collections.Counter()
        self.positions = set()

    # ---- 사건 만들기 ----
    def plausible_press(self):
        """화면이 보여 주는 것 중에서 누른다 — 앞으로 가는 단추를 더 자주(그래야 깊은 단계까지 간다), 가끔 아무 단추·입력 칸·목록 고르기."""
        view, rng = self.wizard.view(), self.rng
        enabled = [item for item in view["actions"] if item["enabled"]]
        forward = [item for item in enabled if item["style"] == "primary" or item["id"] in (bw.PRESS_CHOOSE_KIND, bw.PRESS_CONFIRM_BLOG)]
        fields, roll = view["fields"], rng.random()
        if roll < 0.55 and forward:
            chips = [item for item in forward if item["id"] == bw.PRESS_CHOOSE_KIND]
            item = next((chip for chip in chips if chip["value"] == "blogger"), None) if chips and rng.random() < 0.6 else None       # Blogger 가 가장 긴 길이라 더 자주 간다
            item = item or rng.choice(forward)
            if item["id"] == bw.PRESS_SUBMIT_ADDRESS and rng.random() < 0.35:
                return item["id"], rng.choice(ADDRESSES)
            return item["id"], sample_value(item)
        if roll < 0.67 and view["choices"]:
            return bw.PRESS_PICK_BLOG, rng.choice(view["choices"])["index"]
        if roll < 0.77 and fields["name"]["visible"]:
            return bw.PRESS_EDIT_NAME, rng.choice(("새 이름", "", "가" * 31, "<b>", "예시 블로그", "내 이름"))
        if roll < 0.80 and fields["number"]["visible"]:
            return bw.PRESS_EDIT_NUMBER, rng.choice((TWO, "12a", ONE))
        if roll < 0.86 and fields["address"]["visible"]:
            return bw.PRESS_SUBMIT_ADDRESS, rng.choice(ADDRESSES)
        if enabled:
            item = rng.choice(enabled)
            return item["id"], sample_value(item)
        return bw.PRESS_REREAD, None

    def junk_press(self):
        name = self.rng.choice((*bw.PRESSES, "no_such_press", None, 5))
        values = (*JUNK_VALUES, *ADDRESSES, TWO, ONE, "key.json", OPENER, *bw.STEPS["blogger"])
        return name, self.rng.choice(values)

    def mutate_world(self):
        provider, rng = self.provider, self.rng
        action = rng.choice(("drop_key", "drop_login", "add_key", "add_login", "other_blog", "free_slot", "same_blog", "connect", "store", "input", "version"))
        slot = rng.choice((KO, EN))
        if action == "drop_key":
            provider.keys.discard(slot)
        elif action == "drop_login":
            provider.logins.discard(slot)
        elif action == "add_key":
            provider.keys.add(slot)
        elif action == "add_login":
            provider.logins.add(slot)
        elif action == "other_blog":
            provider.refs[slot] = "5555555555"
        elif action == "free_slot":
            provider.refs.pop(slot, None)
        elif action == "same_blog":
            provider.refs[slot] = rng.choice((ONE, TWO))
        elif action == "connect":
            provider.connect_open = not provider.connect_open
        elif action == "store":
            provider.store_ok = not provider.store_ok
        elif action == "input":
            provider.input_open = not provider.input_open
        else:
            provider.version += 1

    def script_outcome(self):
        provider, rng, state = self.provider, self.rng, self.wizard.state
        port = rng.choice(bw.PORTS)
        slot = state.slot or KO
        pool = {bw.PORT_REREAD: [fake.FakeFailure(code="STORE_CORRUPT"), None, "oops"],
                bw.PORT_LOGIN: [bw.LoginResult("failed", reason) for reason in bw.LOGIN_REASONS] + [fake.FakeFailure(code="KEY_AUTH_FAILED"), RuntimeError("boom"), None],
                bw.PORT_BLOGS: [BlogList(slot, ()), BlogList(slot, (BlogChoice(ONE, "예시 블로그", "example-one.blogspot.com"), BlogChoice(TWO, "둘째", "example-one.blogspot.com"))), fake.FakeFailure(code="BLOGGER_AUTH_EXPIRED"),
                                fake.FakeFailure(), None, BlogList("other_slot", ())],
                bw.PORT_SAVE: [fake.FakeFailure(code=code, kind=kind) for code, kind in FAILURES_SAVE] + [bw.SaveResult("unchanged", ""), None],
                bw.PORT_CHECK: [fake.FakeFailure(code=code) for code in FAILURES_CHECK] + [BlogInfo(slot, state.ref, "예시", "https://example-one.blogspot.com/"), BlogInfo(slot, "5555555555", "다른"), None]}[port]
        provider.script(port, rng.choice(pool))

    # ---- 한 걸음 ----
    def step(self):
        """무작위 사건 하나 — 누름(일하는 중이면 대개 일감이 끝나기를 기다리고 가끔 취소·성급한 누름) · 아무 글이나 · 일감 끝내기 · 세상이 바뀜 · 다음 결과 줄 세우기."""
        rng, wizard, runner = self.rng, self.wizard, self.runner
        roll = rng.random()
        before_state, before_started = wizard.state, len(runner.started)
        label, event_name, event_value, verdict = "", None, None, None
        busy = bool(before_state.working)
        if roll < 0.46 and busy:                                                               # 일하는 중 — 사람은 대개 기다린다(그 시간에 일감이 끝난다)
            roll = 0.60 if rng.random() < 0.7 else roll
        if roll < 0.46:
            if busy:
                event_name, event_value = (bw.PRESS_CANCEL, None) if rng.random() < 0.4 else (rng.choice(bw.PRESSES), rng.choice((None, "blogger", ADDRESSES[0], 0)))        # 성급한 누름
            else:
                event_name, event_value = self.plausible_press()
            label = "press"
        elif roll < 0.52:
            event_name, event_value = self.junk_press()
            label = "junk"
        elif roll < 0.88:
            pending = runner.pending()
            if not pending:
                return
            runner.finish(pending[0] if rng.random() < 0.7 else rng.choice(pending))
            label = "finish"
        elif roll < 0.93:
            self.mutate_world()
            label = "world"
        else:
            self.script_outcome()
            label = "script"
        if label in ("press", "junk"):
            verdict = wizard.send(event_name, event_value)
            self.bad.check(verdict in ctl.SEND_RESULTS, f"send verdict: {verdict!r}", wizard.state, event_name)
            expected = bw.classify_press(before_state, bw.Press(event_name, event_value)) if isinstance(event_name, str) else "unknown"
            self.bad.check(verdict == expected, "send verdict matches classify_press", before_state, (event_name, event_value))
            if verdict != "ok":
                self.bad.check(wizard.state is before_state and len(runner.started) == before_started, "a refused press changes nothing", before_state, (event_name, verdict))
            else:
                self.accepted[event_name] += 1
        self.events += 1
        self.after(before_state, label, event_name, event_value, verdict, before_started)

    def recording_reduce(self, state, event):
        """컨트롤러가 부르는 `bw.reduce` 를 감싼다 — 누름뿐 아니라 포트 결과까지 컨트롤러가 규칙에 넣는 모든 사건에서 전이 불변식을 확인한다."""
        new, effect = REDUCE(state, event)
        self.bad.context = (state, event)
        check_transition(self.bad, state, event, new, effect)
        self.transitions += 1
        return new, effect

    def after(self, before_state, label, event_name, event_value, verdict, before_started):
        wizard, runner, bad = self.wizard, self.runner, self.bad
        state = wizard.state
        self.positions.add((state.kind, state.step))
        bad.context = (before_state, bw.Press(event_name, event_value) if label in ("press", "junk") else None)
        bad.check(wizard.internal_errors == 0, "no internal error", state, (label, event_name))
        bad.check(len(runner.started) - before_started <= 1, "at most one task per event (1)", state, (label, event_name))
        live = [job for job in runner.pending() if job["key"] == wizard._key(state.generation)]
        bad.check(len(live) <= 1 and bool(state.working) == bool(live), "working matches a live task of this generation", state, (label, event_name))
        check_state(bad, state)


def walk(seed, events, **kw):
    walker = Walker(seed, **kw)
    with mock.patch.object(bw, "reduce", walker.recording_reduce):
        for _ in range(events * 3):
            walker.step()
            if walker.events >= events:
                break
    return walker


class RandomWalkTest(unittest.TestCase):
    SEEDS = tuple(range(1, 17))
    EVENTS = 260

    def test_random_events_through_the_real_controller_never_break_an_invariant(self):
        total, accepted, positions = 0, collections.Counter(), set()
        for seed in self.SEEDS:
            walker = walk(seed, self.EVENTS, keys=(KO,) if seed % 3 == 0 else (), logins=(KO,) if seed % 6 == 0 else ())
            with self.subTest(seed=seed):
                self.assertEqual(walker.bad.items, [], f"{walker.bad.total}건 위반")
            total += walker.events
            accepted.update(walker.accepted)
            positions |= walker.positions
        self.assertGreaterEqual(total, 3000)
        self.assertGreaterEqual(len(accepted), 14, sorted(accepted))
        self.assertGreaterEqual(sum(accepted.values()), 600)
        self.assertEqual({step for _kind, step in positions if _kind == "blogger"}, set(bw.STEPS["blogger"]), sorted(positions))

    def test_when_every_job_is_finished_the_wizard_is_quiet_and_has_a_next_action(self):
        for seed in range(100, 108):
            walker = walk(seed, 150)
            runner = walker.runner
            for _ in range(80):
                if not runner.finish():
                    break
            state = walker.wizard.state
            self.assertEqual((state.working, runner.pending() == []), ("", True), seed)
            self.assertTrue(any(item["enabled"] for item in walker.wizard.view()["actions"]), seed)
            self.assertEqual(walker.wizard.internal_errors, 0)

    def test_closing_the_screen_at_a_random_moment_leaves_nothing_running_that_can_change_the_state(self):
        for seed in range(200, 212):
            walker = walk(seed, 60 + seed % 7 * 20)
            wizard = walker.wizard
            wizard.close()
            frozen = wizard.state
            walker.runner.finish_all()
            self.assertIs(wizard.state, frozen, seed)
            self.assertEqual(wizard.send(bw.PRESS_REREAD), "ignored")
            self.assertEqual(wizard.internal_errors, 0)

    def test_the_same_seed_gives_the_same_walk(self):
        first, second = walk(7, 120), walk(7, 120)
        self.assertEqual(canon(first.wizard.state), canon(second.wizard.state))
        self.assertEqual(first.provider.calls, second.provider.calls)
        self.assertNotEqual(first.provider.calls, walk(8, 120).provider.calls)


# ================================================================================================================================
def setup_step(step):
    """그 단계에 선 (마법사, 공급자, 실행기) — 일감은 모두 끝낸 모습."""
    provider = fake.FakeWizardProvider()
    runner = fake.ManualRunner()
    wizard = fake.make_wizard(provider, runner)
    path = {"kind": [], "key": [(bw.PRESS_CHOOSE_KIND, "blogger")], "login": [(bw.PRESS_CHOOSE_KIND, "blogger"), bw.PRESS_MAKE_KEY_CARD],
            "address": [(bw.PRESS_CHOOSE_KIND, "blogger"), bw.PRESS_MAKE_KEY_CARD, bw.PRESS_LOGIN],
            "fill": [(bw.PRESS_CHOOSE_KIND, "blogger"), bw.PRESS_MAKE_KEY_CARD, bw.PRESS_LOGIN, (bw.PRESS_SUBMIT_ADDRESS, fake.SAMPLE_ADDRESS)],
            "save": [(bw.PRESS_CHOOSE_KIND, "blogger"), bw.PRESS_MAKE_KEY_CARD, bw.PRESS_LOGIN, (bw.PRESS_SUBMIT_ADDRESS, fake.SAMPLE_ADDRESS), bw.PRESS_REGISTER],
            "done": [(bw.PRESS_CHOOSE_KIND, "blogger"), bw.PRESS_MAKE_KEY_CARD, bw.PRESS_LOGIN, (bw.PRESS_SUBMIT_ADDRESS, fake.SAMPLE_ADDRESS), bw.PRESS_REGISTER, bw.PRESS_CONFIRM_BLOG]}[step]
    for item in path:
        fake.play(wizard, item)
        if item == bw.PRESS_MAKE_KEY_CARD:                                                    # 카드 입력 창에서 저장한 것으로 친다
            provider.keys.add(wizard.state.slot)
            fake.play(wizard, bw.PRESS_REREAD)
    assert wizard.step == step, (step, wizard.step)
    return wizard, provider, runner


def primary(wizard):
    """그 단계에서 사람이 가장 먼저 누를 단추(첫째로 켜진 것)."""
    item = next(item for item in wizard.view()["actions"] if item["enabled"])
    return item["id"], sample_value(item)


class ProbableBehaviorTest(unittest.TestCase):
    STEPS = tuple(bw.STEPS["blogger"])

    def test_pressing_the_main_button_three_times_in_a_row_does_what_pressing_it_once_does_at_every_step(self):
        for step in self.STEPS:
            with self.subTest(step=step):
                once, once_provider, once_runner = setup_step(step)
                name, value = primary(once)
                before = len(once_provider.calls)
                self.assertEqual(once.send(name, value), "ok")
                once_runner.finish_all()
                expected_calls, expected_state = once_provider.calls[before:], canon(once.state)
                wizard, provider, runner = setup_step(step)
                before = len(provider.calls)
                self.assertEqual(wizard.send(name, value), "ok")
                for _ in range(2):
                    self.assertIn(wizard.send(name, value), ("busy", "ignored", "ok"))
                runner.finish_all()
                self.assertEqual(provider.calls[before:], expected_calls, "두 번째·세 번째 누름이 포트를 더 불렀다")
                self.assertEqual(canon(wizard.state), expected_state)
                self.assertEqual(wizard.internal_errors, 0)

    def test_clicking_the_same_menu_again_goes_back_to_the_first_step_from_any_step_and_forgets_what_was_typed(self):
        for step in self.STEPS:
            with self.subTest(step=step):
                wizard, provider, runner = setup_step(step)
                generation = wizard.state.generation
                wizard.send(bw.PRESS_RESTART)
                runner.finish_all()
                state = wizard.state
                self.assertEqual((state.step, state.kind, state.address_text, state.chosen, state.saved, state.generation), ("kind", "", "", "", False, generation + 1))
                self.assertEqual([item["value"] for item in wizard.view()["actions"] if item["id"] == "choose_kind"], list(bw.KINDS))

    def test_going_back_and_coming_forward_again_shows_the_same_screen(self):
        for step, forward in (("login", (bw.PRESS_LOGIN, None)), ("address", (bw.PRESS_SUBMIT_ADDRESS, fake.SAMPLE_ADDRESS))):
            with self.subTest(step=step):
                wizard, _provider, runner = setup_step(step)
                before = wizard.view()
                fake.play(wizard, bw.PRESS_BACK)
                self.assertNotEqual(wizard.step, step)
                fake.play(wizard, bw.PRESS_KEEP) if wizard.step in bw.SKIPPABLE else fake.play(wizard, forward)
                if wizard.step != step:
                    fake.play(wizard, forward)
                self.assertEqual(wizard.step, step)
                self.assertEqual(wizard.view()["fields"], before["fields"])

    def test_a_typed_name_survives_back_and_forward_and_the_same_blog_twice_is_refused(self):
        wizard, provider, runner = setup_step("fill")
        fake.play(wizard, (bw.PRESS_EDIT_NAME, "내가 쓴 이름"), bw.PRESS_BACK, (bw.PRESS_SUBMIT_ADDRESS, fake.SAMPLE_ADDRESS))
        self.assertEqual(wizard.view()["fields"]["name"]["text"], "내가 쓴 이름")
        fake.play(wizard, bw.PRESS_REGISTER, bw.PRESS_CONFIRM_BLOG, bw.PRESS_ADD_ANOTHER, (bw.PRESS_CHOOSE_KIND, "blogger"))
        self.assertEqual(provider.names[KO], "내가 쓴 이름")
        fake.play(wizard, bw.PRESS_MAKE_KEY_CARD)
        provider.keys.add(EN)                                                                 # 카드 입력 창에서 저장한 것으로 친다
        fake.play(wizard, bw.PRESS_REREAD, bw.PRESS_LOGIN, (bw.PRESS_SUBMIT_ADDRESS, fake.SAMPLE_ADDRESS))
        register = next(item for item in wizard.view()["actions"] if item["id"] == "register")
        self.assertEqual((register["enabled"], register["why"]), (False, T["blogwiz_fill_dup"]))

    def test_closing_and_reopening_the_screen_in_the_middle_of_each_step_starts_a_fresh_wizard_that_reads_the_world_again(self):
        for step in self.STEPS:
            with self.subTest(step=step):
                wizard, provider, runner = setup_step(step)
                wizard.close()
                again = fake.make_wizard(provider, fake.ManualRunner())                               # 같은 공급자(같은 세상) 위의 새 화면
                self.assertEqual(again.step, "kind" if step != "done" else "kind")
                self.assertEqual(provider.calls[-1], "reread_state")
                self.assertNotEqual(again._id, wizard._id)
                before = len(provider.calls)
                self.assertEqual(wizard.send(bw.PRESS_REREAD), "ignored")
                self.assertEqual(len(provider.calls), before)                                         # 닫힌 마법사는 공급자를 부르지 않는다

    def test_the_world_changing_at_each_step_never_leaves_the_user_without_a_next_action(self):
        changes = (("drop_key", lambda provider: provider.keys.clear()), ("drop_login", lambda provider: provider.logins.clear()), ("switch_off", lambda provider: setattr(provider, "connect_open", False)),
                   ("store_down", lambda provider: setattr(provider, "store_ok", False)), ("slot_taken", lambda provider: provider.refs.update({KO: "5555555555"})),
                   ("all_taken", lambda provider: provider.refs.update({KO: "5555555555", EN: "6666666666"})))
        for step in self.STEPS:
            for label, change in changes:
                with self.subTest(step=step, change=label):
                    wizard, provider, runner = setup_step(step)
                    change(provider)
                    fake.play(wizard, bw.PRESS_REREAD)
                    state = wizard.state
                    self.assertEqual(state.working, "")
                    self.assertTrue(any(item["enabled"] for item in wizard.view()["actions"]), (step, label, short(state)))
                    self.assertEqual(wizard.internal_errors, 0)
                    if step in ("save", "done"):
                        self.assertTrue(state.saved, "저장한 뒤에는 앞 단계 조건을 다시 따지지 않는다")

    def test_each_failure_of_each_port_can_be_recovered_with_the_buttons_the_screen_shows(self):
        """화면이 보여 주는 단추만 눌러서 실패에서 빠져나와 끝까지 갈 수 있다(막다른 길이 없다)."""
        scripted = (("reread_state", fake.FakeFailure(code="STORE_CORRUPT")), ("login", bw.LoginResult("failed", "denied")), ("list_blogs", fake.FakeFailure()),
                    ("save_blog", fake.FakeFailure(code="DISK_FULL", kind="disk")), ("check_blog", fake.FakeFailure(code="NETWORK_OFFLINE")))
        for port, outcome in scripted:
            with self.subTest(port=port):
                provider = fake.FakeWizardProvider()
                provider.script(port, outcome)
                wizard = fake.make_wizard(provider, fake.InlineRunner())
                for _ in range(40):
                    view = wizard.view()
                    if view["current"] == "done":
                        break
                    options = [item for item in view["actions"] if item["enabled"] and item["id"] not in (bw.PRESS_RESTART, bw.PRESS_LEAVE, bw.PRESS_BACK, bw.PRESS_CANCEL, bw.PRESS_LATER_CHECK)]
                    kind_chips = [item for item in options if item["id"] == bw.PRESS_CHOOSE_KIND]
                    pick = next((item for item in kind_chips if item["value"] == "blogger"), None) or (options[0] if options else None)
                    if pick is None:
                        break
                    wizard.send(pick["id"], sample_value(pick))
                    if pick["id"] == bw.PRESS_MAKE_KEY_CARD:                                  # 카드 입력 창에서 저장하고 돌아온 것으로 친다
                        provider.keys.add(wizard.state.slot)
                        wizard.send(bw.PRESS_REREAD)
                self.assertEqual(wizard.step, "done", (port, short(wizard.state)))

    def test_leaving_at_any_step_sets_the_exit_and_a_second_leave_changes_nothing(self):
        for step in self.STEPS:
            with self.subTest(step=step):
                wizard, _provider, runner = setup_step(step)
                self.assertEqual(wizard.send(bw.PRESS_LEAVE), "ok")
                self.assertEqual(wizard.view()["exit"], "blogs")
                state = wizard.state
                self.assertEqual(wizard.send(bw.PRESS_LEAVE), "ok")
                self.assertEqual(canon(wizard.state), canon(state))

    def test_pressing_something_the_screen_does_not_offer_is_refused_without_a_side_effect_at_every_step(self):
        for step in self.STEPS:
            with self.subTest(step=step):
                wizard, provider, runner = setup_step(step)
                offered = {item["id"] for item in wizard.view()["actions"] if item["enabled"]} | {"reread", "restart", "leave"}
                calls, state = list(provider.calls), wizard.state
                for name in bw.PRESSES:
                    if name in offered or name in (bw.PRESS_PICK_BLOG, bw.PRESS_EDIT_ADDRESS, bw.PRESS_EDIT_NAME, bw.PRESS_EDIT_NUMBER, bw.PRESS_SUBMIT_ADDRESS, bw.PRESS_REDO):
                        continue
                    verdict = wizard.send(name, "x")
                    self.assertEqual(verdict, "ignored", (step, name))
                self.assertEqual((provider.calls, wizard.state), (calls, state))


if __name__ == "__main__":
    unittest.main()
