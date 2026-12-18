"""블로그 관리의 '내 블로그 가져오기' 상자(INPUTS-2 B, 운영자 확인 073 ①, 결정 D-1129)의 순수 시험(PySide6·서비스 없이 돈다 — CI 와 같은 조건).

지키는 것:
  1) **가짜 단추가 없다** — 로그인 스위치가 닫혀 있으면(꺼진 판) 상자도 호출도 0이고, 연결 상태를 아직 못 읽었으면 상자가 없고, 로그인 전·키 보관소 문제에는 단추 없이 이유 한 줄뿐이다. 단추는 로그인한 Blogger 슬롯에만 있다.
  2) **누를 때만, 읽기 하나** — 화면을 그리거나 고르거나 쓰는 것만으로는 공급자를 부르지 않고, 단추 한 번은 작업 스레드의 `list_blogs` 한 번이며 도는 동안·복원 중에는 다시 시작하지 않는다.
  3) 결과는 그 슬롯에만, 연결 쓰기(로그인·확인·끊기)가 있기 전까지만 보인다. 번호가 규칙에 맞는 블로그만 50개까지, 이름은 가린 뒤 줄여 칩에 그린다. 실패는 쉬운 고정 문장이고 서버가 보낸 글이 없다.
  4) **고르면 칸을 채울 뿐 저장하지 않는다** — 번호는 늘 채우고, 이름은 비었거나 앱이 넣어 둔 제안일 때만(사용자가 쓴 이름은 덮어쓰지 않는다). 칸 규칙을 지나지 못하는 이름은 채우지 않는다. 저장은 사용자가 '저장' 을 눌러야 한다.
  5) 소스 규칙 — 순수 층은 서비스·스위치 읽는 모듈·접속 도구·어댑터를 가져오지 않고, 공급자 호출은 작업 스레드로 넘기는 일감 안의 한 곳뿐이다. 새 Qt 파일 둘(상자·앱 틀 쪽 동작)도 서비스·접속·파일 도구를 가져오거나 부르지 않는다(`QtSourceTest` — 구문 트리로 읽으니 Qt 없이 돈다).
실제 계정·블로그 이름은 이 시험에 없다(가짜 예시 이름뿐이다).
"""
import ast
import dataclasses
import re
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import key_leak_support as kls  # noqa: E402,I001
from test_ui_blogs_core import SAFE, drive, load, start_new  # noqa: E402,I001

from chanceblog_desktop.ui.core import blog_form as bf, blog_import, blogger, blogger_fake, blogger_view, blogs, blogs_view, jobs, open_state, posts_view  # noqa: E402
from chanceblog_desktop.ui.core.text import FORBIDDEN, T  # noqa: E402

UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
QT_DIR = UI_DIR / "qt"
CORE = UI_DIR / "core"
EN, KO = "blogger_en", "blogger_ko"
LOGIN_OPEN = open_state.OpenState(blogger_input=True, blogger_login=True)
CLOSED = open_state.OpenState()
CANARY_NAME = "CANARY_" + "BLOG_" + "NAME_" + "zyxwvu"


def opened(state=LOGIN_OPEN):
    """`open_state.read_open_state` 를 임시로 바꿔 스위치 조합을 만든다(스위치 상수는 건드리지 않는다)."""
    return mock.patch.object(open_state, "read_open_state", return_value=state)


class World:
    """화면 한 벌 — 가짜 Blogger 공급자·진짜 `JobRunner`·연결 컨트롤러·상자 컨트롤러·블로그 관리 컨트롤러(예시 자료: 네이버 둘·Blogger 한글이 등록됐고 Blogger 영문이 비어 있다)."""

    def __init__(self, *, logged_in=(EN, KO), entries=blogger.SLOTS, blogs_scenario="normal"):
        self.provider = blogger_fake.FakeBloggerProvider(logged_in=logged_in, entries=entries)
        self.runner = jobs.JobRunner()
        self.blogger = blogger_view.BloggerController(self.provider, self.runner)
        self.importer = blog_import.BlogImportController(self.provider, self.runner)
        self.blogs_provider = blogs.FakeBlogsProvider(blogs_scenario)
        self.blogs = blogs_view.BlogsController(self.blogs_provider, self.runner)
        self.blogs.import_view = lambda slot, ref=None: self.importer.view(slot, self.blogger, ref)
        self.blogs.import_forget = self.importer.forget                                    # 앱 상태가 잇는 길 그대로(`AppState` — 시험 `test_the_app_state_wires_the_forget_hook` 가 같은 줄을 본다)
        load(self.blogs)

    def read_state(self):
        results = {}
        job = self.blogger.start_load_state(on_done=lambda result, _payload: results.setdefault("ok", result))
        job.join(10)
        assert self.blogger.apply_loaded(results["ok"])

    def press(self, slot=EN):
        """단추를 눌러 끝까지 기다리고 결과를 컨트롤러에 넘긴다 → (시작 상태, 끝난 일)."""
        results = {}
        out = self.importer.start(slot, self.blogger, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure),
                                  on_cancel=lambda _payload: results.setdefault("cancelled", True))
        status, job = out
        if job is not None:
            job.join(10)
        if "ok" in results:
            self.importer.apply_done(results["ok"])
        elif "failed" in results:
            self.importer.apply_failed(results["failed"])
        elif "cancelled" in results:
            self.importer.apply_cancelled()
        return status, next(iter(results), None)

    def view(self, slot=EN):
        return self.importer.view(slot, self.blogger)

    def calls(self, name="list_blogs"):
        return [call for call in self.provider.calls if call[0] == name]


def ready(**kwargs):
    world = World(**kwargs)
    world.read_state()
    return world


def chosen_line(tail=""):
    """고른 뒤 한 줄 — 번호 문장 · (이름 문장) · 저장 문장 순서."""
    return " ".join(part for part in (T["bgi_chosen"], tail, T["bgi_chosen_save"]) if part)


class GateTest(unittest.TestCase):
    """가짜 단추가 없다 — 스위치·읽은 상태·로그인·보관소·바쁨·복원에 따른 모습."""

    def test_with_every_switch_closed_there_is_no_box_and_no_call_at_all(self):
        with opened(CLOSED):
            world = World()
            self.assertFalse(world.blogger.wants_state())
            self.assertEqual(world.view(), {"visible": False})
            self.assertEqual(world.importer.start(EN, world.blogger), ("off", None))
            self.assertEqual(world.provider.calls, [])
            self.assertEqual(world.importer.started, 0)

    def test_the_input_switch_alone_does_not_open_the_box(self):
        with opened(open_state.OpenState(blogger_input=True)):
            world = World()
            self.assertEqual(world.view(), {"visible": False})
            self.assertEqual(world.importer.start(EN, world.blogger), ("off", None))
            self.assertEqual(world.provider.calls, [])

    def test_before_the_connection_state_is_read_the_box_is_not_there(self):
        with opened():
            world = World()
            self.assertEqual(world.view(), {"visible": False})
            self.assertEqual(world.importer.start(EN, world.blogger), ("login", None))
            self.assertEqual(world.provider.calls, [])

    def test_not_logged_in_shows_one_reason_line_and_no_button(self):
        with opened():
            for options in ({"logged_in": ()}, {"logged_in": (), "entries": ()}, {"logged_in": (KO,), "entries": (KO,)}):
                with self.subTest(**{key: value for key, value in options.items()}):
                    world = ready(**options)
                    view = world.view(EN)
                    self.assertEqual((view["visible"], view["mode"], view["button"], view["chips"]), (True, blog_import.LOGIN, None, []))
                    self.assertEqual(view["line"], {"tone": "muted", "text": T["bgi_login_needed"]})
                    self.assertEqual(view["desc"], "", "단추가 없는 모습은 '단추를 누르면 …' 같은 설명도 하지 않는다")
                    self.assertEqual(world.importer.start(EN, world.blogger), ("login", None))
                    self.assertEqual(world.calls(), [])

    def test_a_key_store_that_cannot_be_opened_shows_the_reason_and_no_button(self):
        with opened():
            world = World()
            world.provider.slots[EN]["store_ok"] = False
            world.read_state()
            view = world.view(EN)
            self.assertEqual((view["mode"], view["button"], view["line"]), (blog_import.STORE, None, {"tone": "muted", "text": T["bgi_why_store"]}))
            self.assertEqual(world.importer.start(EN, world.blogger), ("login", None))
            self.assertEqual(world.calls(), [])

    def test_a_key_store_problem_is_the_reason_even_when_the_slot_is_also_not_logged_in(self):
        """검증 Q-C(QP01) — 키 보관소를 열 수 없으면 로그인했는지도 알 수 없다. 이유는 '로그인 전' 이 아니라 보관소 문제가 먼저다(둘이 겹친 모습 — 로그인한 슬롯이 없거나 등록이 없는데 보관소도 막힌 것). 위 시험은 로그인한 슬롯만 써서 두 검사의 차례가 바뀌어도 그대로 통과한다."""
        with opened():
            for options in ({"logged_in": ()}, {"logged_in": (), "entries": ()}, {"logged_in": (KO,), "entries": (KO,)}):
                with self.subTest(**{key: value for key, value in options.items()}):
                    world = World(**options)
                    world.provider.slots[EN]["store_ok"] = False
                    world.read_state()
                    self.assertEqual(world.importer.gate(EN, world.blogger), (blog_import.STORE, "bgi_why_store"))
                    view = world.view(EN)
                    self.assertEqual((view["mode"], view["button"], view["chips"], view["line"]), (blog_import.STORE, None, [], {"tone": "muted", "text": T["bgi_why_store"]}))
                    self.assertNotEqual(T["bgi_why_store"], T["bgi_login_needed"])
                    self.assertEqual(world.importer.start(EN, world.blogger), ("login", None))
                    self.assertEqual(world.calls(), [])
            world = World(logged_in=())                                                    # 보관소가 멀쩡하면 같은 슬롯의 이유는 '로그인 전' 이다 — 위 시험들과 맞서는 짝
            world.read_state()
            self.assertEqual(world.importer.gate(EN, world.blogger), (blog_import.LOGIN, "bgi_login_needed"))

    def test_logged_in_gives_an_enabled_button_and_drawing_it_calls_nothing(self):
        with opened():
            world = ready()
            for _ in range(3):
                view = world.view(EN)
            self.assertEqual((view["mode"], view["button"]["enabled"], view["button"]["text"], view["button"]["why"], view["line"], view["chips"]), (blog_import.READY, True, T["bgi_button"], "", None, []))
            self.assertEqual(view["desc"], T["bgi_desc"])
            self.assertEqual(world.calls(), [])
            self.assertEqual(world.importer.started, 0)

    def test_the_slots_are_independent(self):
        with opened():
            world = ready(logged_in=(KO,))
            self.assertEqual(world.view(KO)["mode"], blog_import.READY)
            self.assertEqual(world.view(EN)["mode"], blog_import.LOGIN)

    def test_a_slot_that_is_not_blogger_has_no_box(self):
        with opened():
            world = ready()
            for slot in ("naver_a", "github_pages", "", None, "blogger", 3):
                with self.subTest(slot=slot):
                    self.assertEqual(world.view(slot), {"visible": False})
                    self.assertEqual(world.importer.start(slot, world.blogger), ("login", None))
            self.assertEqual(world.calls(), [])

    def test_busy_and_restoring_keep_the_button_but_turn_it_off_with_a_reason(self):
        with opened():
            world = ready()
            gate, release = threading.Event(), threading.Event()
            job = world.runner.start(posts_view.WRITE_KEY, lambda progress, cancelled: (gate.set(), release.wait(5)))
            self.assertTrue(gate.wait(5))
            view = world.view(EN)
            self.assertEqual((view["mode"], view["button"]["enabled"], view["button"]["why"]), (blog_import.BLOCKED, False, T["bgi_why_busy"]))
            self.assertEqual(world.importer.start(EN, world.blogger), ("busy", None))
            release.set()
            job.join(5)
            world.importer.save_gate = lambda: True
            view = world.view(EN)
            self.assertEqual((view["mode"], view["button"]["enabled"], view["button"]["why"]), (blog_import.BLOCKED, False, T["bgi_why_restoring"]))
            self.assertEqual(world.importer.start(EN, world.blogger), ("restoring", None))
            self.assertEqual(world.calls(), [])

    def test_a_blocked_box_says_the_reason_in_a_line_too_not_only_in_the_button_tooltip(self):
        """검증 Q QP17 — 단추가 꺼진 모습(다른 일을 하는 중·복원 중)의 이유는 단추 툴팁에만 있지 않고 한 줄로도 보인다 — 툴팁은 눈으로 보는 사람만 읽는다. 위 시험은 단추의 이유만 본다."""
        with opened():
            world = ready()
            gate, release = threading.Event(), threading.Event()
            self.addCleanup(release.set)
            job = world.runner.start(posts_view.WRITE_KEY, lambda progress, cancelled: (gate.set(), release.wait(5)))
            self.assertTrue(gate.wait(5))
            self.assertEqual(world.view(EN)["line"], {"tone": "muted", "text": T["bgi_why_busy"]}, "다른 일을 하는 중이라는 이유가 줄로도 보인다")
            release.set()
            job.join(5)
            world.importer.save_gate = lambda: True
            self.assertEqual(world.view(EN)["line"], {"tone": "muted", "text": T["bgi_why_restoring"]}, "복원 중이라는 이유가 줄로도 보인다")

    def test_the_gate_itself_closes_the_box_when_a_switch_is_closed_even_after_the_state_was_read(self):
        """연결 상태를 이미 읽어 둔 뒤에도 스위치가 닫혀 있으면 상자는 없다 — 규칙은 `gate` 한 곳이라 그곳에서 스스로 스위치를 본다."""
        with opened():
            world = ready()
            self.assertEqual(world.view(EN)["mode"], blog_import.READY)
        for label, state in (("everything closed", CLOSED), ("input switch only", open_state.OpenState(blogger_input=True))):
            with self.subTest(label), opened(state):
                self.assertEqual(world.importer.gate(EN, world.blogger), (blog_import.HIDDEN, ""))
                self.assertEqual(world.view(EN), {"visible": False})
                self.assertEqual(world.importer.start(EN, world.blogger), ("off", None))
        with opened():
            self.assertEqual(world.view(EN)["mode"], blog_import.READY, "스위치가 다시 열리면 상자도 돌아온다")
        self.assertEqual(world.calls(), [])

    def test_while_the_connection_state_is_loading_or_failed_the_box_is_hidden_even_with_old_data(self):
        """연결 상태를 다시 읽는 중이거나 읽기가 실패했으면(예전에 읽은 값이 남아 있어도) 로그인했는지 모르므로 단추도 이유도 없다."""
        with opened():
            world = ready()
            self.assertEqual(world.view(EN)["mode"], blog_import.READY)
            for state in ("loading", "error"):
                with self.subTest(state=state):
                    world.blogger.state = state
                    self.assertEqual(world.importer.gate(EN, world.blogger), (blog_import.HIDDEN, ""))
                    self.assertEqual(world.view(EN), {"visible": False})
                    self.assertEqual(world.importer.start(EN, world.blogger), ("login", None))
            world.blogger.state = "normal"
            self.assertEqual(world.view(EN)["mode"], blog_import.READY, "다시 읽어 정상이 되면 상자가 돌아온다")
            self.assertEqual(world.calls(), [])


class ReadTest(unittest.TestCase):
    """단추 한 번 = 작업 스레드의 읽기 한 번."""

    def test_one_press_is_one_read_on_a_worker_thread_and_shows_the_chips(self):
        with opened():
            world = ready()
            status, ended = world.press(EN)
            self.assertEqual((status, ended), ("started", "ok"))
            self.assertEqual(world.calls(), [("list_blogs", EN)])
            self.assertNotIn(threading.current_thread(), world.provider.threads["list_blogs"], "공급자는 작업 스레드에서만 불린다")
            view = world.view(EN)
            self.assertEqual([(chip["index"], chip["text"], chip["chosen"]) for chip in view["chips"]], [(0, "예시 블로그", False), (1, "예시 블로그 둘", False)])
            self.assertEqual(view["line"], {"tone": "info", "text": T["bgi_found"].format(n=2)})
            self.assertEqual(view["button"]["text"], T["bgi_button_again"])
            self.assertEqual(world.importer.started, 1)
            self.assertEqual(world.calls("load_state"), [("load_state",)], "연결 상태 읽기는 따로다 — 단추가 다시 읽지 않는다")

    def test_a_second_press_while_one_is_running_starts_nothing(self):
        with opened():
            world = ready()
            gate, release = threading.Event(), threading.Event()
            original = world.provider.list_blogs
            world.provider.list_blogs = lambda request, progress, cancelled: (gate.set(), release.wait(5), original(request, progress, cancelled))[2]
            first = world.importer.start(EN, world.blogger, on_done=lambda result, _payload: world.importer.apply_done(result))
            self.assertEqual(first[0], "started")
            self.assertTrue(gate.wait(5))
            view = world.view(EN)
            self.assertEqual((view["working"], view["button"]["enabled"], view["line"]), (True, False, {"tone": "info", "text": T["bgi_working"]}))
            self.assertEqual(world.importer.start(EN, world.blogger), ("busy", None))
            self.assertEqual(world.importer.start(KO, world.blogger), ("busy", None), "슬롯이 달라도 한 번에 하나다")
            release.set()
            first[1].join(5)
            self.assertEqual(world.calls(), [("list_blogs", EN)])

    def test_while_one_slot_reads_only_that_slot_shows_the_reading_state_and_its_button_has_no_busy_tooltip(self):
        """검증 Q QP04·QP18 — 읽는 중인 슬롯의 단추는 꺼져 있어도 '다른 일을 하는 중이라 꺼져 있어요' 툴팁이 없다(지금 하는 일이 바로 이 읽기다). 다른 슬롯은 읽는 중 모습이 아니라 막힌 모습(이유 한 줄과 툴팁)이다 — 읽는 중 모습은 읽고 있는 슬롯에만 나온다."""
        with opened():
            world = ready()
            gate, release = threading.Event(), threading.Event()
            self.addCleanup(release.set)
            original = world.provider.list_blogs
            world.provider.list_blogs = lambda request, progress, cancelled: (gate.set(), release.wait(5), original(request, progress, cancelled))[2]
            started = world.importer.start(EN, world.blogger, on_done=lambda result, _payload: world.importer.apply_done(result))
            self.assertEqual(started[0], "started")
            self.assertTrue(gate.wait(5))
            reading, other = world.view(EN), world.view(KO)
            self.assertEqual((reading["working"], reading["button"]["enabled"], reading["button"]["why"], reading["line"]), (True, False, "", {"tone": "info", "text": T["bgi_working"]}), "읽는 슬롯: 읽는 중 모습이고 단추의 이유 툴팁은 비어 있다")
            self.assertEqual((other["working"], other["mode"], other["button"]["enabled"], other["button"]["why"], other["line"]),
                             (False, blog_import.BLOCKED, False, T["bgi_why_busy"], {"tone": "muted", "text": T["bgi_why_busy"]}), "다른 슬롯: 읽는 중 모습이 아니라 막힌 모습이다")
            release.set()
            started[1].join(5)

    def test_the_result_belongs_to_its_slot_only(self):
        with opened():
            world = ready()
            world.press(EN)
            self.assertEqual(len(world.view(EN)["chips"]), 2)
            self.assertEqual((world.view(KO)["chips"], world.view(KO)["button"]["text"]), ([], T["bgi_button"]))

    def test_a_result_that_is_not_the_list_of_the_slot_being_read_is_dropped(self):
        """읽는 도중이던 슬롯의 목록이 아닌 결과(다른 슬롯의 것·목록이 아닌 것)는 받지 않는다 — 다른 계정의 목록이 이 슬롯에 붙지 않는다."""
        with opened():
            world = ready()
            other = blogger.BlogList(KO, (blogger.BlogChoice("1234567890", "예시 블로그"),), False)
            for label, wrong in (("another slot", other), ("nothing", None), ("not a list", object())):
                with self.subTest(label):
                    status, job = world.importer.start(EN, world.blogger)
                    self.assertEqual(status, "started")
                    job.join(10)
                    self.assertFalse(world.importer.apply_done(wrong))
                    self.assertIsNone(world.importer.working)
                    self.assertEqual(world.importer.results, {})
                    view = world.view(EN)
                    self.assertEqual((view["chips"], view["line"]), ([], None))
            status, ended = world.press(EN)
            self.assertEqual((status, ended), ("started", "ok"))
            self.assertEqual(len(world.view(EN)["chips"]), 2, "맞는 결과는 그대로 받는다")

    def test_a_connection_write_makes_the_old_list_disappear(self):
        with opened():
            world = ready()
            world.press(EN)
            self.assertTrue(world.view(EN)["chips"])
            world.blogger.epoch += 1                                                     # 로그인·연결 확인·연결 끊기 같은 쓰기가 끝날 때마다 오른다
            view = world.view(EN)
            self.assertEqual((view["chips"], view["button"]["text"]), ([], T["bgi_button"]))
            self.assertFalse(world.importer.pick(EN, 0, world.blogs, world.blogger), "낡은 목록으로는 고를 수 없다")

    def test_pressing_again_replaces_the_list_and_clears_the_choice_and_the_failure(self):
        with opened():
            world = ready()
            world.press(EN)
            start_new(world.blogs, "blogger")
            self.assertTrue(world.importer.pick(EN, 1, world.blogs, world.blogger))
            self.assertEqual(world.importer.chosen[EN][0], "2345678901")
            world.provider.blogs[EN] = (("3456789012", "예시 블로그 셋"),)
            world.press(EN)
            self.assertEqual(([chip["text"] for chip in world.view(EN)["chips"]], world.importer.chosen), (["예시 블로그 셋"], {}))
            world.provider.fail_next["list_blogs"] = blogger.BloggerFailure(T["bgi_fail_server"], "BLOGGER_SERVER_ERROR", kind="retry")
            world.press(EN)
            self.assertEqual(world.view(EN)["line"], {"tone": "error", "text": T["bgi_fail_server"]})
            self.assertEqual(world.view(EN)["chips"], [])
            world.press(EN)
            self.assertEqual(world.view(EN)["line"]["tone"], "info", "다시 누르면 실패 문장이 사라진다")

    def test_an_old_failure_sentence_does_not_come_back_after_a_cancelled_read_or_a_stale_list(self):
        """다시 읽기를 시작하면 지난 실패 문장은 거둔다 — 읽다가 취소돼도, 읽기에 성공한 목록이 연결 쓰기로 낡아도 되살아나지 않는다."""
        with opened():
            world = ready()
            world.provider.fail_next["list_blogs"] = blogger.BloggerFailure(T["bgi_fail_server"], "BLOGGER_SERVER_ERROR", kind="retry")
            world.press(EN)
            self.assertEqual(world.view(EN)["line"], {"tone": "error", "text": T["bgi_fail_server"]})
            status, job = world.importer.start(EN, world.blogger)                         # 다시 눌렀는데 도중에 취소됐다
            self.assertEqual(status, "started")
            job.join(10)
            world.importer.apply_cancelled()
            view = world.view(EN)
            self.assertEqual((view["line"], view["chips"], view["button"]["enabled"]), (None, [], True), "지난 실패 문장이 남아 있지 않다")
            world.press(EN)                                                                # 이번에는 성공
            self.assertEqual(world.view(EN)["line"]["tone"], "info")
            world.blogger.epoch += 1                                                       # 연결 쓰기로 목록이 낡았다
            view = world.view(EN)
            self.assertEqual((view["line"], view["chips"]), (None, []), "낡은 목록 자리에 지난 실패 문장이 나오지 않는다")

    def test_a_failure_is_one_easy_sentence_and_the_provider_text_never_reaches_the_screen(self):
        with opened():
            world = ready()
            leak = "sk-" + "a" * 40
            world.provider.fail_next["list_blogs"] = blogger.BloggerFailure(T["bgi_fail_denied"] + " " + leak, "BLOGGER_PERMISSION_DENIED", kind="fix_setup")
            status, ended = world.press(EN)
            self.assertEqual((status, ended), ("started", "failed"))
            line = world.view(EN)["line"]
            self.assertEqual(line["tone"], "error")
            self.assertNotIn(leak, line["text"], "키 모양은 가린 뒤에 나간다")
            self.assertTrue(line["text"].startswith(T["bgi_fail_denied"]))
            self.assertEqual(world.view(EN)["chips"], [])
            self.assertEqual(world.view(EN)["button"]["enabled"], True, "다시 누를 수 있다")

    def test_an_unexpected_error_and_a_cancel_leave_the_box_usable(self):
        with opened():
            world = ready()
            world.importer.working = EN
            world.importer.apply_unexpected(RuntimeError(CANARY_NAME))
            view = world.view(EN)
            self.assertEqual(view["line"], {"tone": "error", "text": T["bgi_fail_other"]})
            self.assertNotIn(CANARY_NAME, repr(view))
            world.importer.working = EN
            world.importer.apply_cancelled()
            self.assertEqual((world.importer.working, world.view(EN)["button"]["enabled"]), (None, True))

    def test_a_result_or_a_failure_of_an_unexpected_shape_never_crashes_and_never_reaches_the_screen(self):
        """방어 줄(검증 Q 의 '방어 절 못박기' 권고를 구현자가 스스로 훑어 찾은 곳) — 공급자의 결과는 믿지 않는다. 칩이 `BlogChoice` 가 아니거나 번호가 글이 아니거나 이름이 글이 아니어도 앱은 죽지 않고, 쓸 수 없는 칩은 빼며, 이름이 글이 아니면 '이름 없는 블로그' 로 그린다. 실패 내용이 비어 있어도 쉬운 고정 문장이다. 정상 공급자는 이런 모양을 내지 않으므로 결과를 직접 만들어 넘긴다(읽는 중 표시도 시험이 심는다 — `test_an_unexpected_error…` 와 같은 길)."""
        good = blogger.BlogChoice("111", "예시 블로그")
        junk = (good, {"blog_id": "222", "name": "사전"}, None, "333", ("444", "튜플"), blogger.BlogChoice(555, "숫자 번호"), blogger.BlogChoice(None, "번호 없음"), blogger.BlogChoice("666", 12345), blogger.BlogChoice("777", None))
        with opened():
            world = ready()
            world.importer.working = EN
            world.importer.stamps[EN] = world.blogger.epoch
            self.assertTrue(world.importer.apply_done(SimpleNamespace(slot=EN, blogs=junk, more=False)))
            found = world.importer.fresh(EN, world.blogger)
            self.assertEqual([(item.blog_id, item.name) for item in found.blogs], [("111", "예시 블로그"), ("666", 12345), ("777", None)], "`BlogChoice` 이고 번호가 맞는 것만 남는다")
            chips = world.view(EN)["chips"]
            self.assertEqual([chip["text"] for chip in chips], ["예시 블로그", T["bgi_unnamed"], T["bgi_unnamed"]], "글이 아닌 이름은 '이름 없는 블로그' 다 — 숫자 12345 를 이름으로 그리지 않는다")
            self.assertEqual([chip["full"] for chip in chips], ["", "", ""])
            self.assertEqual([chip["a11y"] for chip in chips], [T["bgi_chip_a11y"].format(name=name, blog_id=blog_id) for name, blog_id in (("예시 블로그", "111"), (T["bgi_unnamed"], "666"), (T["bgi_unnamed"], "777"))])
            world.importer.working = EN
            world.importer.apply_failed(None)
            self.assertEqual(world.importer.failures[EN], T["bgi_fail_other"], "실패 내용이 없어도 쉬운 고정 문장이다")

    def test_the_view_prefers_the_working_line_to_a_planted_failure_and_has_no_chosen_line_for_a_blog_that_is_not_in_the_list(self):
        """방어 줄 — 공개 흐름으로는 읽는 중에 실패 문장이 있을 수 없고(시작할 때 거둔다) 고른 표시는 목록에 있는 블로그뿐이다(시작할 때 거둔다). 그래도 화면 쪽 규칙이 그렇게 정해져 있다는 것을 내부 상태를 심어 못박는다: 읽는 중이면 '묻고 있어요' 가 실패 문장보다 앞이고, 목록에 없는 번호의 고른 표시는 '고른 뒤' 문장도 칩 표시도 만들지 않는다."""
        with opened():
            world = ready()
            gate, release = threading.Event(), threading.Event()
            original = world.provider.list_blogs
            world.provider.list_blogs = lambda request, progress, cancelled: (gate.set(), release.wait(5), original(request, progress, cancelled))[2]
            first = world.importer.start(EN, world.blogger, on_done=lambda result, _payload: world.importer.apply_done(result))
            self.assertEqual(first[0], "started")
            self.assertTrue(gate.wait(5))
            world.importer.failures[EN] = T["bgi_fail_other"]                              # 읽는 중에 남아 있는 실패 문장을 심는다
            view = world.view(EN)
            self.assertEqual((view["working"], view["line"]), (True, {"tone": "info", "text": T["bgi_working"]}), "읽는 중에는 '묻고 있어요' 가 앞이다")
            release.set()
            first[1].join(5)
            world.importer.failures.pop(EN, None)
            world.importer.chosen[EN] = ("999", "filled")                                  # 목록에 없는 번호를 골랐다고 심는다
            view = world.view(EN)
            self.assertEqual(len(view["chips"]), 2)
            self.assertEqual(([chip["chosen"] for chip in view["chips"]], view["line"]), ([False, False], {"tone": "info", "text": T["bgi_found"].format(n=2)}), "목록에 없는 번호의 고른 표시는 문장도 칩 표시도 만들지 않는다")

    def test_only_blogs_with_a_proper_number_are_kept_and_at_most_fifty(self):
        with opened():
            world = ready()
            many = tuple((str(1000 + number), f"예시 블로그 {number}") for number in range(60))
            world.provider.blogs[EN] = (("12ab", "번호에 글자"), ("", "빈 번호"), ("1" * 26, "너무 긴 번호"), ("007", "앞이 0인 번호")) + many
            world.press(EN)
            found = world.importer.fresh(EN, world.blogger)
            self.assertEqual(len(found.blogs), blog_import.MAX_CHIPS)
            self.assertEqual(blog_import.MAX_CHIPS, 50)
            self.assertEqual([item.blog_id for item in found.blogs][:2], ["007", "1000"], "번호가 맞지 않는 셋은 빠지고 순서는 그대로")
            self.assertTrue(all(bf.BLOGGER_NUMBER.fullmatch(item.blog_id) for item in found.blogs))
            self.assertTrue(found.more, "맞는 블로그가 50개를 넘어 잘렸으면 '더 있음' 으로 알린다")
            self.assertEqual(world.view(EN)["line"], {"tone": "info", "text": T["bgi_found_more"].format(n=50)})

    def test_more_than_fifty_says_so_and_an_empty_list_says_so(self):
        with opened():
            world = ready()
            world.provider.blogs_more = True
            world.press(EN)
            self.assertEqual(world.view(EN)["line"], {"tone": "info", "text": T["bgi_found_more"].format(n=2)})
            world.provider.blogs[EN] = ()
            world.provider.blogs_more = False
            world.press(EN)
            view = world.view(EN)
            self.assertEqual((view["chips"], view["line"]), ([], {"tone": "info", "text": T["bgi_none"]}))

    def test_a_name_is_masked_then_cut_and_a_missing_name_gets_a_fixed_word(self):
        with opened():
            world = ready()
            key_shaped = "sk-" + "b" * 40
            world.provider.blogs[EN] = (("111", key_shaped), ("222", ""), ("333", "가" * 90), ("444", CANARY_NAME))
            world.press(EN)
            chips = world.view(EN)["chips"]
            self.assertNotIn(key_shaped, repr(chips))
            self.assertEqual(chips[1]["text"], T["bgi_unnamed"])
            self.assertEqual((len(chips[2]["text"]), chips[2]["text"][-1]), (blog_import.NAME_SHOWN, "…"), "줄인 이름은 한도 안에서 말줄임표로 끝난다")
            self.assertEqual((len(chips[2]["full"]), chips[2]["full"][-1]), (blog_import.FULL_SHOWN, "…"), "툴팁에는 더 긴 이름(그래도 한도 안)이 간다")
            self.assertIn(chips[2]["full"], chips[2]["a11y"], "접근 이름에는 줄이지 않은(한도 안의) 이름이 있다")
            self.assertEqual((chips[3]["full"], chips[0]["full"]), ("", ""), "줄이지 않았으면 툴팁 글이 따로 없다")
            self.assertEqual(chips[3]["text"], CANARY_NAME)
            self.assertEqual(chips[3]["a11y"], T["bgi_chip_a11y"].format(name=CANARY_NAME, blog_id="444"))
            self.assertNotIn(CANARY_NAME, repr(world.importer.fresh(EN, world.blogger)), "이름은 `repr` 에 나오지 않는다")

    def test_a_key_shaped_part_of_a_name_is_masked_before_the_name_is_cut_whichever_side_of_the_limit_it_falls_on(self):
        """검증 Q-B(QP05) — 가리기가 먼저, 자르기가 나중이다. 자른 뒤에 가리면 한도(칩 24자·툴팁 80자)에 걸쳐 잘린 열쇠 조각은 모양이 깨져 가려지지 않은 채 화면에 나간다. 열쇠 모양이 한도 앞·걸침·뒤에 오는 이름(앞에 붙인 글자 수 0~81)을 만들어 ① 칩 글·툴팁·접근 이름이 '가린 글을 한도로 줄인 것' 과 글자 그대로 같은지 ② 열쇠의 다섯 글자 조각이 어디에도 없는지 본다. 위 시험의 이름은 열쇠 모양이 한도 앞에 통째로 있어 순서가 바뀌어도 통과한다."""
        def cut(text, limit):
            return text if len(text) <= limit else text[:limit - 1] + "…"

        shapes = (("Google API key", "AIza" + kls.make_key("a", 35).replace("+", "q")), ("Google OAuth client secret", "GOCSPX-" + kls.make_key("b", 28).replace("+", "q")))
        lengths = (0, 10, 20, 22, 23, 24, 25, 40, 41, 42, 47, 48, 49, 60, 70, 74, 75, 76, 77, 78, 79, 80, 81)
        with opened():
            for label, key in shapes:
                with self.subTest(label):
                    probes = kls.needles(key, size=5)
                    marker = bf.shown(key, 200)                                            # 열쇠 모양만 있는 이름을 가린 글 — 가린 글의 모양은 이 시험이 정하지 않는다
                    self.assertEqual((marker != key, kls.text_hits(marker, probes)), (True, []), "가렸고 가린 글에 열쇠 조각이 없다")
                    world = ready()
                    world.provider.blogs[EN] = tuple((str(1000 + index), "x" * length + key) for index, length in enumerate(lengths))
                    world.press(EN)
                    chips = world.view(EN)["chips"]
                    self.assertEqual(len(chips), len(lengths))
                    for index, (length, chip) in enumerate(zip(lengths, chips)):
                        masked = "x" * length + marker                                     # 가리기가 먼저
                        text, tip = cut(masked, blog_import.NAME_SHOWN), cut(masked, blog_import.FULL_SHOWN)                      # 자르기가 나중
                        self.assertEqual((chip["text"], chip["full"]), (text, tip if tip != text else ""), f"앞에 {length}자")
                        self.assertEqual(chip["a11y"], T["bgi_chip_a11y"].format(name=tip, blog_id=str(1000 + index)), f"앞에 {length}자")
                        for part in ("text", "full", "a11y"):
                            self.assertEqual(kls.text_hits(chip[part], probes), [], f"앞에 {length}자 · {part} 에 열쇠 조각")
            self.assertEqual((blog_import.NAME_SHOWN, blog_import.FULL_SHOWN), (24, 80), "경계의 숫자는 글자 그대로 24·80 이다 — 위 경계 목록(22~25·77~81)이 이 한도 둘에 걸쳐 있다")

    def test_two_literal_names_whose_key_starts_inside_the_limit_and_ends_outside_it_show_no_key_fragment(self):
        """검증 Q(QP05 보강) — 글자 그대로의 이름 둘. ① 구글 API 키 모양이 12자 뒤에서 시작해 칩 한도(24자) 안에서 시작하고 밖에서 끝난다(51자) ② 305자 JWT 모양이 맨 앞에서 시작해 칩 한도·툴팁 한도(80자)를 모두 넘어선다. 가리기 전에 자르면 칩에 `AIzaxxxx…`·`eyJaaaa…` 조각이 그대로 나가고, 가린 뒤에 자르면 가림 표시만 나간다."""
        google = "가" * 12 + "AIza" + "x" * 35
        jwt = "eyJ" + "a" * 100 + "." + "b" * 100 + "." + "c" * 100
        self.assertEqual((len(google), len(jwt)), (51, 305))
        with opened():
            world = ready()
            world.provider.blogs[EN] = (("1001", google), ("1002", jwt))
            world.press(EN)
            google_chip, jwt_chip = world.view(EN)["chips"]
            for label, chip, fragments in (("구글 API 키 모양", google_chip, ("AIza", "xxxxx")), ("긴 JWT 모양", jwt_chip, ("eyJ", "aaaaa", "bbbbb", "ccccc"))):
                for part in ("text", "full", "a11y"):
                    for fragment in fragments:
                        self.assertNotIn(fragment, chip[part], f"{label} · {part} 에 열쇠 조각 {fragment!r}")
            self.assertTrue(google_chip["text"].startswith("가" * 12 + "[가림"), "앞의 글은 남고 열쇠 자리는 가림 표시다")
            self.assertEqual(google_chip["full"], "가" * 12 + bf.shown(google[12:], 200), "툴팁에는 가린 이름 전체가 간다")
            self.assertEqual((jwt_chip["text"], jwt_chip["full"]), (bf.shown(jwt, 200), ""), "JWT 모양은 통째로 가려져 가림 표시만 남고, 줄일 것이 없으니 툴팁 글도 따로 없다")
            self.assertIn("[가림", jwt_chip["text"])
            self.assertIn("[가림", jwt_chip["a11y"])

    def test_a_chip_name_of_twenty_four_characters_is_shown_whole_and_twenty_five_is_cut(self):
        """경계는 상수 이름이 아니라 글자 그대로의 숫자로 본다(상수를 바꿔도 시험이 같이 따라 바뀌지 않게) — 칩 이름 24자."""
        with opened():
            world = ready()
            world.provider.blogs[EN] = (("1001", "가" * 24), ("1002", "가" * 25))
            world.press(EN)
            whole, cut = world.view(EN)["chips"]
            self.assertEqual((whole["text"], whole["full"]), ("가" * 24, ""), "24자는 그대로이고 줄이지 않았으니 툴팁 글도 따로 없다")
            self.assertNotIn("…", whole["a11y"])
            self.assertEqual((cut["text"], len(cut["text"])), ("가" * 23 + "…", 24), "25자는 23자 + 말줄임표(24자)로 줄인다")
            self.assertEqual(cut["full"], "가" * 25, "줄인 칩의 툴팁에는 전체 이름이 간다")
            self.assertIn("가" * 25, cut["a11y"])

    def test_a_tooltip_name_of_eighty_characters_is_whole_and_eighty_one_is_cut(self):
        """툴팁·접근 이름의 이름 80자."""
        with opened():
            world = ready()
            world.provider.blogs[EN] = (("1001", "나" * 80), ("1002", "나" * 81))
            world.press(EN)
            at_limit, over = world.view(EN)["chips"]
            self.assertEqual((at_limit["text"], at_limit["full"]), ("나" * 23 + "…", "나" * 80), "80자 이름은 툴팁에 줄이지 않고 간다")
            self.assertIn("나" * 80, at_limit["a11y"])
            self.assertEqual((over["full"], len(over["full"])), ("나" * 79 + "…", 80), "81자 이름은 툴팁에서 79자 + 말줄임표(80자)로 줄인다")
            self.assertIn("나" * 79 + "…", over["a11y"])
            self.assertNotIn("나" * 80, over["a11y"])

    def test_exactly_fifty_chips_are_all_shown_and_the_fifty_first_makes_it_a_cut_list(self):
        """칩 50개 — 49·50개는 다 보이고 '더 있음' 이 아니며, 51개째부터는 50개만 보이고 '더 있음' 이다."""
        with opened():
            for count, shown, more in ((49, 49, False), (50, 50, False), (51, 50, True)):
                with self.subTest(count=count):
                    world = ready()
                    world.provider.blogs[EN] = tuple((str(1000 + index), f"예시 블로그 {index}") for index in range(count))
                    world.press(EN)
                    found = world.importer.fresh(EN, world.blogger)
                    self.assertEqual((len(found.blogs), found.more), (shown, more))
                    view = world.view(EN)
                    self.assertEqual(len(view["chips"]), shown)
                    self.assertEqual(view["chips"][-1]["text"], f"예시 블로그 {shown - 1}", "잘리는 것은 뒤쪽이다")
                    self.assertEqual(view["line"], {"tone": "info", "text": (T["bgi_found_more"] if more else T["bgi_found"]).format(n=shown)})

    def test_a_blog_number_of_twenty_five_digits_is_kept_and_twenty_six_is_dropped(self):
        with opened():
            world = ready()
            world.provider.blogs[EN] = (("7" * 25, "스물다섯 자리"), ("7" * 26, "스물여섯 자리"), ("7", "한 자리"), ("", "빈 번호"))
            world.press(EN)
            self.assertEqual([item.blog_id for item in world.importer.fresh(EN, world.blogger).blogs], ["7" * 25, "7"])

    def test_the_provider_is_called_only_by_the_press_and_never_by_drawing_choosing_or_saving(self):
        with opened():
            world = ready()
            world.press(EN)
            start_new(world.blogs, "blogger")
            for _ in range(2):
                world.blogs.view()
            world.importer.pick(EN, 0, world.blogs, world.blogger)
            world.blogs.view()
            self.assertEqual(world.calls(), [("list_blogs", EN)])
            self.assertEqual(world.blogs_provider.calls, ["load"], "블로그 프로필 공급자는 읽기 한 번뿐 — 고르는 것만으로는 저장하지 않는다")


class ChoiceTest(unittest.TestCase):
    """칩을 고르면 칸을 채울 뿐 저장하지 않는다."""

    def new_form(self, **kwargs):
        world = ready(**kwargs)
        world.press(EN)
        key = start_new(world.blogs, "blogger")
        self.assertEqual(key, EN, "예시 자료에서 비어 있는 Blogger 슬롯은 영문이다")
        return world

    def field(self, world, name):
        return next(item for section in world.blogs.view()["form"]["sections"] for item in section["fields"] if item["name"] == name)

    def test_a_new_form_gets_the_number_and_replaces_the_suggested_name(self):
        with opened():
            world = self.new_form()
            self.assertEqual(self.field(world, "display_name")["value"], bf.suggest_alias(EN))
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("1234567890", "예시 블로그"))
            self.assertEqual(world.importer.chosen[EN], ("1234567890", "filled"))
            view = world.view(EN)
            self.assertEqual(view["line"], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name"])})
            self.assertEqual([chip["chosen"] for chip in view["chips"]], [True, False])
            self.assertTrue(world.blogs.has_unsaved(), "채운 값은 사용자가 고른 입력이다 — 앱을 닫기 전에 물어야 한다")

    def test_choosing_never_saves_and_the_user_saves_with_the_normal_button(self):
        with opened():
            world = self.new_form()
            world.importer.pick(EN, 1, world.blogs, world.blogger)
            self.assertEqual(world.blogs_provider.calls, ["load"])
            self.assertEqual(world.blogs.base_raw(EN)["blog_ref"], "", "저장 전에는 저장된 값이 그대로다")
            status, ended, _ = drive(world.blogs, world.blogs.start_save)
            self.assertEqual((status, ended), ("started", "ok"))
            saved = world.blogs.base_raw(EN)
            self.assertEqual((saved["blog_ref"], saved["display_name"]), ("2345678901", "예시 블로그 둘"))
            self.assertEqual(world.blogs_provider.calls, ["load", "save"])

    def test_a_name_the_user_typed_is_kept(self):
        with opened():
            world = self.new_form()
            world.blogs.edit("display_name", "내가 정한 이름")
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("1234567890", "내가 정한 이름"))
            self.assertEqual(world.importer.chosen[EN][1], "kept")
            self.assertEqual(world.view(EN)["line"], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name_kept"])})

    def test_pressing_the_same_chip_again_changes_nothing_and_keeps_the_first_outcome(self):
        """더블클릭 — 두 번째 누름이 '이름은 직접 적은 그대로 두었어요' 로 바꾸지 않는다."""
        with opened():
            world = self.new_form()
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            first = (world.importer.chosen[EN], self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"])
            with mock.patch.object(world.blogs, "apply_import_choice", wraps=world.blogs.apply_import_choice) as spy:      # 앞 칩이 넣은 이름을 다음 칩이 바꿔 넣게 된 뒤로는 다시 채워도 같은 결과라, 결과만 봐서는 '다시 채우지 않았다' 를 못 본다 — 칸 채우기를 부르는지 센다
                self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                self.assertEqual(spy.call_count, 0, "같은 칩을 다시 누르면 칸을 다시 채우려 들지도 않는다(더블클릭은 아무 일도 하지 않는다)")
                self.assertEqual((world.importer.chosen[EN], self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), first)
                self.assertEqual(world.importer.chosen[EN][1], "filled")
                world.blogs.edit("blog_ref", "999")                                          # 번호를 고친 뒤에 같은 칩을 다시 누르면 번호를 다시 채운다
                self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                self.assertEqual(spy.call_count, 1, "번호를 고친 뒤에는 같은 칩이 칸을 다시 채운다")
            self.assertEqual(self.field(world, "blog_ref")["value"], "1234567890")

    def test_a_name_the_user_cleared_is_filled_when_the_same_chip_is_pressed_again(self):
        """검증 Q 탐침 H(운영자가 12-02 에 지적한 '같은 것을 다시 눌러도 무반응' 과 같은 갈래) — 이름을 직접 쓰고 칩을 누름 → 이름 칸을 지움 → 같은 칩을 다시 누르면 아무 일도 없고 안내 줄이 '이름은 직접 적은 그대로 두었어요' 로 남던 것. 이름 칸이 비어 있으면 같은 칩을 다시 누른 것은 더블클릭이 아니라 이름을 채우러 누른 것이다 — 이름을 채우고(`filled`) 안내 줄도 '이름도 함께 채웠어요' 로 바뀐다."""
        with opened():
            for label, slot, own, emptied in (("own name, then emptied", EN, "내가 정한 이름", ""), ("own name, then only spaces left", EN, "내가 정한 이름", "   "),
                                              ("name the chip filled, then emptied", EN, None, ""), ("saved blog, then emptied", KO, None, ""),
                                              ("saved blog, then only spaces left", KO, None, "   ")):                          # 새 폼에서는 공백뿐인 글이 바탕값(빈 글)과 같아 초안에서 빠지지만 저장된 블로그에서는 공백이 그대로 남는다 — 비었는지 '다듬은 글' 로 봐야 하는 갈래는 이쪽이다(RP03)
                with self.subTest(label):
                    world = ready()
                    world.press(slot)
                    if slot == EN:
                        self.assertEqual(start_new(world.blogs, "blogger"), EN)
                    else:
                        self.assertTrue(world.blogs.select(slot))
                    if own is not None:
                        world.blogs.edit("display_name", own)
                    self.assertTrue(world.importer.pick(slot, 0, world.blogs, world.blogger))
                    self.assertEqual(world.importer.chosen[slot], ("1234567890", "filled" if own is None and slot == EN else "kept"), "처음 누른 결과")
                    world.blogs.edit("display_name", emptied)
                    self.assertEqual(bf.clean_line(world.blogs.values(slot)["display_name"]), "", "이름 칸이 비었다")
                    self.assertTrue(world.importer.pick(slot, 0, world.blogs, world.blogger))
                    self.assertEqual(world.importer.chosen[slot], ("1234567890", "filled"), "같은 칩을 다시 누르면 이름을 채운다")
                    self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("1234567890", "예시 블로그"))
                    self.assertEqual(world.view(slot)["line"], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name"])}, "안내 줄이 '이름도 함께 채웠어요' 로 바뀐다 — '직접 적은 그대로' 가 아니다")
                    self.assertEqual(world.blogs.imported_name, {slot: "예시 블로그"}, "채운 이름은 앱이 넣은 이름으로 기억한다")
                    self.assertTrue(world.importer.pick(slot, 1, world.blogs, world.blogger))
                    self.assertEqual(self.field(world, "display_name")["value"], "예시 블로그 둘", "다시 채운 이름도 다음 칩이 바꿔 넣는다")

    def test_a_name_the_user_wrote_is_not_overwritten_when_the_same_chip_is_pressed_again_and_a_double_click_still_does_nothing(self):
        """위 시험의 맞짝 — 이름 칸에 글이 있으면(사용자가 쓴 이름이든 칩이 채운 이름이든) 같은 칩을 다시 눌러도 아무 일도 하지 않는다: 칸을 다시 채우려 들지도 않고(더블클릭의 두 번째 누름이 두 번 일하지 않는다) 사용자가 쓴 이름을 덮지도 않고 안내 줄도 처음 결과 그대로다. 이름을 지워 채운 뒤의 더블클릭도 같다."""
        with opened():
            world = self.new_form()
            world.blogs.edit("display_name", "내가 정한 이름")
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            kept = (world.importer.chosen[EN], self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"])
            self.assertEqual(kept, (("1234567890", "kept"), "1234567890", "내가 정한 이름"))
            with mock.patch.object(world.blogs, "apply_import_choice", wraps=world.blogs.apply_import_choice) as spy:
                self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                self.assertEqual(spy.call_count, 0, "사용자가 쓴 이름이 있으면 같은 칩을 다시 눌러도 칸을 다시 채우려 들지 않는다(더블클릭)")
                self.assertEqual((world.importer.chosen[EN], self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), kept)
                self.assertEqual(world.view(EN)["line"], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name_kept"])}, "안내 줄도 처음 결과 그대로다")
                world.blogs.edit("display_name", "")
                self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                self.assertEqual((spy.call_count, world.importer.chosen[EN]), (1, ("1234567890", "filled")), "이름을 지운 뒤에는 한 번 채운다")
                self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                self.assertEqual(spy.call_count, 1, "채운 직후의 더블클릭은 아무 일도 하지 않는다")
                world.blogs.edit("display_name", "내가 다시 쓴 이름")
                self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                self.assertEqual(spy.call_count, 1, "사용자가 다시 쓴 이름이 있으면 같은 칩은 또 아무 일도 하지 않는다")
            self.assertEqual(self.field(world, "display_name")["value"], "내가 다시 쓴 이름")

    def test_the_same_chip_pressed_again_with_a_cleared_name_does_nothing_when_its_name_could_never_be_used(self):
        """이름이 칸 규칙을 못 지나는 칩(`number`)은 이름 칸이 비어 있어도 다시 눌러 채울 이름이 없다 — 같은 칩을 곧바로 또 누르면(더블클릭) 아무 일도 하지 않는다."""
        with opened():
            world = ready()
            world.provider.blogs[EN] = (("555", "가" * 31),)
            world.press(EN)
            self.assertEqual(start_new(world.blogs, "blogger"), EN)
            world.blogs.edit("display_name", "")
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertEqual((world.importer.chosen[EN], self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), (("555", "number"), "555", ""), "이름을 못 쓰는 칩은 번호만 채운다")
            with mock.patch.object(world.blogs, "apply_import_choice", wraps=world.blogs.apply_import_choice) as spy:
                self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                self.assertEqual(spy.call_count, 0, "채울 이름이 없으니 다시 채우려 들지 않는다")
            self.assertEqual((world.importer.chosen[EN], self.field(world, "display_name")["value"]), (("555", "number"), ""))

    def test_a_chip_whose_number_was_written_by_hand_after_another_chip_was_chosen_is_a_new_choice_and_not_a_second_press(self):
        """안전 S X07·검증 Q QR09(같은 틈) — '같은 칩을 다시 눌렀다' 는 **앞서 고른 칩이 이 칩일 때만**이다. 칩 하나를 고른 뒤 사용자가 다른 칩의 번호를 번호 칸에 손으로 써 넣고 그 칩을 누르면 번호는 이미 같아도 새로 고른 것이다 — 앱이 넣어 둔 앞 칩의 이름은 이 칩의 이름으로 바뀌고 고른 표시도 이 칩으로 옮겨 간다(지름길이 '칸의 번호가 이 칩의 것이다' 만 보면 다른 칩의 번호 옆에 앞 칩의 이름이 남고 고른 표시도 앞 칩에 남는다). 사용자가 쓴 이름은 이 경우에도 덮지 않는다."""
        with opened():
            for label, chips, own, written, name, state, imported in (
                    ("the first chip filled its name", None, None, "2345678901", "예시 블로그 둘", ("2345678901", "filled"), {EN: "예시 블로그 둘"}),
                    ("the first chip could only fill the number", (("555", "가" * 31), ("666", "여섯 블로그")), None, "666", "여섯 블로그", ("666", "filled"), {EN: "여섯 블로그"}),
                    ("the first chip could only fill the number and the name is empty", (("555", "가" * 31), ("666", "여섯 블로그")), "", "666", "여섯 블로그", ("666", "filled"), {EN: "여섯 블로그"}),
                    ("the user wrote the name", None, "내가 정한 이름", "2345678901", "내가 정한 이름", ("2345678901", "kept"), {})):
                with self.subTest(label):
                    world = ready()
                    if chips is not None:
                        world.provider.blogs[EN] = chips
                    world.press(EN)
                    self.assertEqual(start_new(world.blogs, "blogger"), EN)
                    if own is not None:
                        world.blogs.edit("display_name", own)
                    self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                    first = world.importer.chosen[EN]
                    self.assertNotEqual(first[0], written, "앞서 고른 칩은 이 칩이 아니다")
                    world.blogs.edit("blog_ref", written)                                     # 번호 칸에 다른 칩의 번호를 손으로 써 넣는다
                    self.assertEqual(self.field(world, "blog_ref")["value"], written)
                    with mock.patch.object(world.blogs, "apply_import_choice", wraps=world.blogs.apply_import_choice) as spy:
                        self.assertTrue(world.importer.pick(EN, 1, world.blogs, world.blogger))
                        self.assertEqual(spy.call_count, 1, "다른 칩을 눌렀으니 번호가 이미 같아도 칸을 채운다 — 더블클릭이 아니다")
                    self.assertEqual(world.importer.chosen[EN], state, "고른 칩이 이 칩으로 옮겨 간다")
                    self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), (written, name))
                    self.assertEqual(world.blogs.imported_name, imported, "앱이 넣은 이름은 이 칩의 이름이다(사용자가 쓴 이름이면 없다)")
                    self.assertEqual([chip["chosen"] for chip in world.view(EN)["chips"]], [False, True], "고른 표시는 이 칩에 있다")

    def test_editing_the_number_after_choosing_takes_back_the_mark_and_the_filled_sentence(self):
        with opened():
            world = self.new_form()
            world.importer.pick(EN, 1, world.blogs, world.blogger)
            self.assertEqual([chip["chosen"] for chip in world.blogs.view()["form"]["import"]["chips"]], [False, True])
            world.blogs.edit("blog_ref", "5550001")
            shown = world.blogs.view()["form"]["import"]
            self.assertEqual([chip["chosen"] for chip in shown["chips"]], [False, False], "번호 칸을 고쳤으니 고른 블로그가 아니다")
            self.assertEqual(shown["line"], {"tone": "info", "text": T["bgi_found"].format(n=2)})
            world.blogs.edit("blog_ref", "2345678901")                                    # 같은 번호로 되돌리면 다시 고른 모습
            self.assertEqual([chip["chosen"] for chip in world.blogs.view()["form"]["import"]["chips"]], [False, True])

    def test_a_cleared_name_field_is_filled(self):
        with opened():
            world = self.new_form()
            world.blogs.edit("display_name", "")
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertEqual(self.field(world, "display_name")["value"], "예시 블로그")

    def test_a_saved_blog_keeps_its_name_and_takes_the_number(self):
        with opened():
            world = ready()
            world.press(KO)
            self.assertTrue(world.blogs.select(KO))
            before = self.field(world, "display_name")["value"]
            self.assertTrue(before)
            self.assertTrue(world.importer.pick(KO, 1, world.blogs, world.blogger))
            self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("2345678901", before))
            self.assertEqual(world.importer.chosen[KO][1], "kept")

    def test_a_name_that_fails_the_field_rules_is_not_written_but_the_number_is(self):
        with opened():
            for label, name in (("too long", "가" * 31), ("markup", "<b>굵게</b>"), ("key shaped", "sk-" + "c" * 30), ("only spaces", "   "),
                                ("short key shaped", "GOCSPX-" + "a" * 20), ("short secret assignment", "client_secret=abcdef"),
                                ("an AWS key id", "AKIA" + "IOSFODNN7EXAMPLE"), ("a token assignment", "token=abcd1234efgh5678"), ("another secret assignment", "client_secret=abc123def456"), ("a spoken token", "auth token Zq8abcd1234efgh5")):         # 뒤의 여섯은 30자 이하라 칸 규칙(`problem_of`)은 지나가지만 가리면 글이 바뀌는 이름이다(검증 Q-A·QP09)
                with self.subTest(label):
                    world = ready()
                    world.provider.blogs[EN] = (("555", name),)
                    world.press(EN)
                    start_new(world.blogs, "blogger")
                    self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                    self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("555", bf.suggest_alias(EN)))
                    self.assertEqual(world.importer.chosen[EN], ("555", "number"))
                    self.assertEqual(world.view(EN)["line"], {"tone": "ok", "text": chosen_line()})

    def test_a_short_name_that_the_field_rules_accept_but_the_mask_changes_is_not_written(self):
        """검증 Q-A(QP09) — 칸 규칙(`problem_of`)은 30자 이하의 열쇠 모양 이름을 지나가게 둔다. 그래도 화면에 낼 때 가리면 글이 바뀌는 이름은 칸에 쓰지 않는다 — 가린 글이 원래 글과 같은지가 칸 규칙과 따로 걸러 준다. 위 시험의 33자 `sk-` 이름은 '너무 길어서' 먼저 걸러지므로 이 두 번째 검사를 거치는 이름이 아니다. 이름 칸이 제안 이름·비어 있음·사용자가 쓴 이름이어도 결과는 같다(번호만 채운다)."""
        spec = bf.SPEC["display_name"]
        with opened():
            for label, name in (("Google OAuth client secret shape", "GOCSPX-" + "a" * 20), ("a secret assignment", "client_secret=abcdef"),
                                ("an AWS key id", "AKIA" + "IOSFODNN7EXAMPLE"), ("a token assignment", "token=abcd1234efgh5678"), ("another secret assignment", "client_secret=abc123def456"), ("a spoken token", "auth token Zq8abcd1234efgh5")):      # 뒤의 넷은 검증 Q 가 더 짚은 짧은 이름들(QP09) — 30자 이하이고 칸 규칙은 지나가며 가리면 글이 바뀐다
                with self.subTest(label):
                    self.assertEqual((len(name), bf.problem_of(spec, name)), (len(name), ""), "칸 규칙만으로는 거르지 못한다")
                    self.assertLessEqual(len(name), 30)
                    self.assertNotEqual(bf.shown(name, spec.limit), name, "가리면 글이 바뀐다")
                    world = self.new_form()
                    for state, expected in (("suggested name", bf.suggest_alias(EN)), ("emptied name", ""), ("name the user wrote", "내가 정한 이름")):
                        world.blogs.revert()
                        start_new(world.blogs, "blogger")
                        if state != "suggested name":
                            world.blogs.edit("display_name", expected)
                        self.assertEqual(world.blogs.apply_import_choice(EN, "555", name), "number", state)
                        self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("555", expected), state)
                        self.assertNotIn(EN, world.blogs.imported_name, f"{state}: 쓰지 않은 이름은 앱이 넣은 이름으로 기억하지도 않는다")

    def test_the_choice_is_refused_when_the_form_is_not_that_blogger_form(self):
        with opened():
            world = self.new_form()
            blogs_ = world.blogs
            self.assertIsNone(blogs_.apply_import_choice(KO, "123", "예시"), "열려 있는 폼의 슬롯이 아니다")
            self.assertIsNone(blogs_.apply_import_choice(EN, "12ab", "예시"))
            self.assertIsNone(blogs_.apply_import_choice(EN, "", "예시"))
            self.assertIsNone(blogs_.apply_import_choice(EN, 123, "예시"))
            self.assertIsNone(blogs_.apply_import_choice(EN, "1" * 26, "예시"))
            self.assertEqual(self.field(world, "blog_ref")["value"], "")
            world.blogs.revert()
            for other in ("naver_a", "github_pages"):
                with self.subTest(other):
                    self.assertTrue(world.blogs.select(other))
                    before = dict(world.blogs.values(other))
                    self.assertIsNone(blogs_.apply_import_choice(other, "123", "예시"), "Blogger 가 아닌 블로그 폼에는 채우지 않는다")
                    self.assertEqual(world.blogs.values(other), before, "그 폼의 칸은 한 칸도 바뀌지 않는다")
                    self.assertEqual(world.blogs.drafts.get(other, {}), {}, "초안도 만들지 않는다")

    def test_the_choice_is_refused_while_a_blogs_write_runs_and_for_a_form_that_is_not_listed(self):
        with opened():
            world = self.new_form()
            world.blogs.edit("blog_ref", "999")
            gate, release = threading.Event(), threading.Event()
            original = world.blogs_provider.save_blog
            world.blogs_provider.save_blog = lambda *args: (gate.set(), release.wait(5), original(*args))[2]
            status, job = world.blogs.start_save(on_done=SAFE, on_error=SAFE)
            self.assertEqual(status, "started")
            self.assertTrue(gate.wait(5))
            self.assertIsNone(world.blogs.apply_import_choice(EN, "123", "예시"), "저장이 도는 동안은 칸을 바꾸지 않는다")
            release.set()
            job.join(5)
            other = ready()                                                                # 이 시험의 이름이 약속한 둘째 절반 — 카드로 보이지 않는 폼(검증 Q 방어 줄 훑기에서 이 절반이 비어 있던 것을 찾았다)
            other.press(EN)
            self.assertNotIn(EN, other.blogs.listed_keys(), "영문 슬롯은 비어 있고 새로 연결하는 중도 아니라 카드로 보이지 않는다")
            other.blogs.selected = EN                                                      # 공개 흐름으로는 카드가 아닌 슬롯이 선택될 수 없다(선택하면 새로 연결하는 중이 된다) — 선택만 남은 모습을 심는다
            self.assertIsNone(other.blogs.apply_import_choice(EN, "123", "예시"), "카드로 보이지 않는 폼에는 채우지 않는다")
            self.assertEqual((other.blogs.drafts, other.blogs.touched), ({}, {}), "초안도 고친 칸 표시도 만들지 않는다")

    def test_a_chip_the_form_would_not_take_is_not_remembered_as_chosen_so_the_box_never_claims_it_filled_the_form(self):
        """검증 Q QP20 — 칩을 눌렀는데 폼이 받지 않았으면(다른 폼이 열려 있다·저장이 도는 중이다) `pick` 은 False 이고 그 칩을 '고른 블로그' 로 기억하지 않는다. 기억하면(`outcome or 'filled'`) 번호도 이름도 안 채웠는데 칩에 고른 표시와 '번호를 칸에 채웠어요' 문장이 나온다."""
        with opened():
            for label, other in (("another saved form is open", KO), ("a form of another kind is open", "naver_a")):
                with self.subTest(label):
                    world = self.new_form()
                    self.assertTrue(world.blogs.select(other))
                    self.assertFalse(world.importer.pick(EN, 0, world.blogs, world.blogger), "열려 있는 폼의 슬롯이 아니라 채우지 못했다")
                    self.assertEqual((world.importer.chosen, world.blogs.imported_name), ({}, {}))
                    view = world.view(EN)
                    self.assertEqual(([chip["chosen"] for chip in view["chips"]], view["line"]), ([False, False], {"tone": "info", "text": T["bgi_found"].format(n=2)}), "채우지 않았으니 고른 표시도 '채웠어요' 문장도 없다")
            with self.subTest("a save is running"):
                world = self.new_form()
                world.blogs.edit("blog_ref", "999")
                gate, release = threading.Event(), threading.Event()
                self.addCleanup(release.set)                                                # 정리: 기다리는 저장 일감이 풀리게
                original = world.blogs_provider.save_blog
                world.blogs_provider.save_blog = lambda *args: (gate.set(), release.wait(5), original(*args))[2]
                status, job = world.blogs.start_save(on_done=SAFE, on_error=SAFE)
                self.assertEqual(status, "started")
                self.assertTrue(gate.wait(5))
                self.assertFalse(world.importer.pick(EN, 0, world.blogs, world.blogger), "저장이 도는 동안은 칸을 바꾸지 않는다")
                self.assertEqual(world.importer.chosen, {})
                self.assertEqual([chip["chosen"] for chip in world.view(EN)["chips"]], [False, False])
                release.set()
                job.join(5)

    def test_a_name_field_that_is_empty_once_tidied_is_filled_by_the_chip_and_a_name_the_user_wrote_is_kept_with_its_spaces(self):
        """안전 S W20 — 칸의 지금 이름은 '다듬은 글' 로 견준다. 공백뿐인 이름과 그 슬롯의 기본 이름(`Blogger 한글` — 옛 화면에서 안 고치고 등록한 이름)은 사용자가 정한 이름이 아니라 칩이 채우고, 앞뒤 공백이 붙은 사용자의 이름은 지킨다(칸의 글은 그대로 둔다). 다듬지 않고 견주면 공백뿐인 칸을 '사용자가 쓴 이름' 으로 보고 번호만 채운다 — 저장된 블로그의 칸에서는 공백이 초안에 그대로 남아 이 차이가 보인다(새 폼은 공백뿐인 글이 바탕값과 같아 초안에서 빠진다)."""
        with opened():
            for label, typed, outcome, name_after in (("only white space", "   ", "filled", "예시 블로그"), ("the default name of the slot", bf.default_values(KO)["display_name"], "filled", "예시 블로그"),
                                                      ("a name the user wrote with spaces around it", "  내 이름  ", "kept", "  내 이름  ")):
                with self.subTest(label):
                    world = ready()
                    world.press(KO)
                    self.assertTrue(world.blogs.select(KO))
                    self.assertTrue(world.blogs.edit("display_name", typed))
                    self.assertTrue(world.importer.pick(KO, 0, world.blogs, world.blogger))
                    self.assertEqual(world.importer.chosen[KO], ("1234567890", outcome))
                    self.assertEqual((self.field(world, "blog_ref")["value"], world.blogs.values(KO)["display_name"]), ("1234567890", name_after))

    def test_pick_refuses_a_number_out_of_range_and_a_missing_list(self):
        with opened():
            world = self.new_form()
            for index in (-1, 2, 99, "0", None, True, 1.0):
                with self.subTest(index=index):
                    self.assertFalse(world.importer.pick(EN, index, world.blogs, world.blogger))
            self.assertFalse(world.importer.pick(KO, 0, world.blogs, world.blogger), "그 슬롯의 목록이 없다")
            self.assertEqual(self.field(world, "blog_ref")["value"], "")

    def test_pick_itself_refuses_a_list_made_stale_by_a_connection_write_and_the_form_stays_as_it_was(self):
        """검증 S P28 — 연결 쓰기(로그인·연결 확인·끊기, 세대 번호가 오른다) 뒤에는 읽어 둔 목록이 낡았다. 화면(`view`)이 낡은 칩을 이미 숨겨 정상 길에서는 닿지 않으므로 `pick` 을 직접 불러 스스로 거절하는지 본다 — 폼이 열려 있는 상태에서(안 열려 있어서 거절되는 것이 아니다)."""
        with opened():
            world = self.new_form()
            self.assertEqual(world.blogs.selected, EN)
            before = (self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"], dict(world.blogs.drafts), dict(world.blogs.touched))
            world.blogger.epoch += 1
            self.assertFalse(world.importer.pick(EN, 0, world.blogs, world.blogger), "낡은 목록으로는 고를 수 없다")
            self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"], dict(world.blogs.drafts), dict(world.blogs.touched)), before, "폼의 칸·초안·고친 칸 표시가 그대로다")
            self.assertEqual((world.importer.chosen, world.blogs.imported_name), ({}, {}))
            world.press(EN)                                                                # 다시 읽으면 새 목록이라 고를 수 있다
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertEqual(self.field(world, "blog_ref")["value"], "1234567890")

    def test_a_direct_call_tidies_the_name_into_one_line_before_judging_and_filling_it(self):
        """검증 S P51 — 이름은 상류(`apply_done`)에서 그대로 오고(칩에 그릴 때만 가린다) 칸에 넣기 전에 이 함수가 한 줄로 다듬는다: 제어·서식 문자는 지우고 공백은 하나로 접는다. 상류를 거치지 않고 단독으로 불러 본다."""
        with opened():
            world = self.new_form()
            blogs_ = world.blogs
            self.assertEqual(blogs_.apply_import_choice(EN, "2345678901", "  예시​\t블로그\n 둘 ‮"), "filled")
            self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("2345678901", "예시 블로그 둘"), "다듬은 글이 칸에 들어간다 — 보이지 않는 글자·탭·줄바꿈이 칸에 남지 않는다")
            for label, name in (("only invisible characters", "​‮\x00"), ("only white space", " \t \n "), ("not a string", None), ("a number", 123), ("key shaped once tidied", "sk-​" + "c" * 30)):
                with self.subTest(label):
                    blogs_.revert()
                    start_new(blogs_, "blogger")                                           # 칸을 처음 모습(앱이 넣은 제안 이름)으로
                    self.assertEqual(blogs_.apply_import_choice(EN, "999", name), "number", "다듬은 뒤 쓸 이름이 없거나 칸 규칙을 못 지나면 번호만 채운다")
                    self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("999", bf.suggest_alias(EN)), "이름 칸은 건드리지 않는다")

    def test_choosing_drops_a_failure_sentence_left_over_in_the_slot(self):
        """방어 줄 — 공개 흐름으로는 목록과 실패 문장이 한 슬롯에 함께 있을 수 없다(읽기를 시작할 때 둘 다 거둔다). 그래서 내부 상태를 직접 심어 '고르면 남은 실패 문장도 거둔다' 를 못박는다."""
        with opened():
            world = self.new_form()
            world.importer.failures[EN] = T["bgi_fail_other"]
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertNotIn(EN, world.importer.failures)
            world.blogger.epoch += 1                                                       # 목록이 낡아도 남았던 실패 문장이 되살아나지 않는다
            view = world.view(EN)
            self.assertEqual((view["line"], view["chips"]), (None, []))


class SwitchChipTest(unittest.TestCase):
    """칩을 바꿔 누르기와 고른 표시의 수명(INPUTS-2 B 고침 1회 — 검증 S C2·C3). 앱이 이름 칸에 넣은 이름은 사용자가 쓴 이름이 아니라서 다른 칩이 바꿔 넣고, 폼의 입력이 사라지면 '고른 블로그' 표시도 사라진다."""

    def new_form(self, **kwargs):
        world = ready(**kwargs)
        world.press(EN)
        self.assertEqual(start_new(world.blogs, "blogger"), EN)
        return world

    def field(self, world, name):
        return next(item for section in world.blogs.view()["form"]["sections"] for item in section["fields"] if item["name"] == name)

    def choose(self, world, index, slot=EN):
        """칩 하나를 눌러 → (번호 칸, 이름 칸)의 지금 글."""
        self.assertTrue(world.importer.pick(slot, index, world.blogs, world.blogger))
        return self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]

    def box(self, world):
        view = world.blogs.view()["form"]["import"]
        return view["line"], [chip["chosen"] for chip in view["chips"]]

    def test_choosing_another_chip_replaces_the_name_the_first_chip_put_there_and_the_sentence_stays_true(self):
        """C2 — 칩 A 를 누른 뒤 칩 B 를 누르면 번호는 B 인데 이름은 A 로 남고 '이름은 직접 적은 그대로 두었어요' 라는 거짓 문장이 나왔다."""
        with opened():
            world = self.new_form()
            self.assertEqual(self.choose(world, 0), ("1234567890", "예시 블로그"))
            self.assertEqual(self.choose(world, 1), ("2345678901", "예시 블로그 둘"), "번호와 이름이 같은 블로그의 것이다")
            self.assertEqual(world.importer.chosen[EN], ("2345678901", "filled"))
            self.assertEqual(self.box(world), ({"tone": "ok", "text": chosen_line(T["bgi_chosen_name"])}, [False, True]), "이름을 채웠다는 문장이다 — '직접 적은 그대로' 가 아니다")
            self.assertEqual(self.choose(world, 0), ("1234567890", "예시 블로그"), "다시 앞 칩으로 돌아가도 이름이 따라간다")
            self.assertEqual(world.importer.chosen[EN], ("1234567890", "filled"))
            self.assertTrue(world.blogs.has_unsaved())

    def test_a_name_the_user_edits_after_the_first_chip_is_kept_by_the_next_chip(self):
        with opened():
            for label, edited in (("a new name", "내가 고친 이름"), ("a suffix on the filled name", "예시 블로그!"), ("the very same text typed again (QP26)", "예시 블로그")):
                with self.subTest(label):
                    world = self.new_form()
                    self.assertEqual(self.choose(world, 0), ("1234567890", "예시 블로그"))
                    self.assertEqual(world.blogs.imported_name, {EN: "예시 블로그"}, "고치기 전에는 앱이 넣은 이름이다")
                    world.blogs.edit("display_name", edited)
                    self.assertEqual(world.blogs.imported_name, {}, "이름 칸을 고치는 순간 앱이 넣었다는 기억을 거둔다 — 앞 칩의 이름과 똑같은 글을 쳤어도 같다")
                    self.assertEqual(self.choose(world, 1), ("2345678901", edited), "사용자가 고친 이름은 지킨다")
                    self.assertEqual(world.importer.chosen[EN], ("2345678901", "kept"))
                    self.assertEqual(self.box(world), ({"tone": "ok", "text": chosen_line(T["bgi_chosen_name_kept"])}, [False, True]))

    def test_a_name_the_user_typed_equal_to_the_suggested_name_is_the_users_name_and_the_chip_keeps_it(self):
        """검증 Q QP26 — 칸의 글만으로는 앱이 넣은 이름과 사용자가 친 이름을 가를 수 없다. 앱이 미리 넣은 제안 이름과 똑같은 글을 사용자가 직접 쳤다면 그 이름은 사용자의 것이다 — 칩이 바꿔 넣지 않는다(고친 칸 표시로 가른다). 쳐 넣지 않았다면 같은 칩이 제안 이름을 바꿔 넣는다(위 '제안 이름을 바꿔 넣는다' 시험)."""
        with opened():
            world = self.new_form()
            suggestion = bf.suggest_alias(EN)
            self.assertEqual(self.field(world, "display_name")["value"], suggestion)
            self.assertTrue(world.blogs.edit("display_name", suggestion))                 # 제안 이름과 똑같은 글을 사용자가 쳤다
            self.assertEqual(self.choose(world, 0), ("1234567890", suggestion), "사용자가 친 이름이라 지킨다")
            self.assertEqual(world.importer.chosen[EN], ("1234567890", "kept"))
            self.assertEqual(self.box(world), ({"tone": "ok", "text": chosen_line(T["bgi_chosen_name_kept"])}, [True, False]))
            self.assertEqual(self.choose(world, 1), ("2345678901", suggestion), "다음 칩도 같다")
            self.assertEqual(world.blogs.imported_name, {}, "쓰지 않은 이름은 앱이 넣은 이름으로 기억하지도 않는다")

    def test_a_chip_whose_name_fails_the_field_rules_takes_back_the_name_of_the_chip_before_it(self):
        """이름이 칸 규칙을 못 지나는 칩을 앞 칩 다음에 누르면 앞 칩의 이름을 새 번호 옆에 남기지 않는다 — 칸은 칩을 고르기 전(앱이 넣은 제안 이름)으로 돌아가고, 그다음 칩이 다시 이름을 바꿔 넣는다."""
        with opened():
            for label, bad in (("too long", "가" * 31), ("no name", ""), ("markup", "<b>굵게</b>"), ("key shaped", "sk-" + "c" * 30), ("short key shaped", "GOCSPX-" + "a" * 20), ("short secret assignment", "client_secret=abcdef")):
                with self.subTest(label):
                    world = ready()
                    world.provider.blogs[EN] = (("111", "첫째 블로그"), ("222", bad), ("333", "셋째 블로그"))
                    world.press(EN)
                    self.assertEqual(start_new(world.blogs, "blogger"), EN)
                    suggestion = bf.suggest_alias(EN)
                    self.assertEqual(self.choose(world, 0), ("111", "첫째 블로그"))
                    self.assertEqual(self.choose(world, 1), ("222", suggestion), "앞 칩의 이름이 남지 않는다")
                    self.assertEqual(world.importer.chosen[EN], ("222", "number"))
                    self.assertEqual(self.box(world), ({"tone": "ok", "text": chosen_line()}, [False, True, False]), "이름을 채웠다는 말도 직접 적은 그대로라는 말도 없다")
                    self.assertEqual(self.choose(world, 2), ("333", "셋째 블로그"), "되돌린 제안 이름도 앱이 넣은 이름이라 다음 칩이 바꿔 넣는다")
                    self.assertEqual(world.importer.chosen[EN], ("333", "filled"))

    def test_a_chip_whose_name_fails_the_rules_leaves_a_name_the_user_wrote_alone(self):
        with opened():
            world = ready()
            world.provider.blogs[EN] = (("111", "첫째 블로그"), ("222", "가" * 31), ("333", "셋째 블로그"))
            world.press(EN)
            start_new(world.blogs, "blogger")
            world.blogs.edit("display_name", "내가 정한 이름")
            self.assertEqual(self.choose(world, 0), ("111", "내가 정한 이름"))
            self.assertEqual(self.choose(world, 1), ("222", "내가 정한 이름"), "이름을 못 채우는 칩이어도 사용자가 쓴 이름은 지운다거나 바꾸지 않는다")
            self.assertEqual(world.importer.chosen[EN], ("222", "number"))
            self.assertEqual(self.choose(world, 2), ("333", "내가 정한 이름"))
            world.blogs.revert()
            start_new(world.blogs, "blogger")                                              # 같은 길로, 이번에는 앞 칩이 이름을 채운 뒤 사용자가 고친다
            self.assertEqual(self.choose(world, 0), ("111", "첫째 블로그"))
            world.blogs.edit("display_name", "내가 고친 이름")
            self.assertEqual(self.choose(world, 1), ("222", "내가 고친 이름"), "앞 칩이 채운 이름이어도 사용자가 고친 뒤에는 그 이름을 지킨다")

    def test_the_take_back_without_a_suggested_name_leaves_the_name_field_empty(self):
        """제안 이름이 없는 길(`select` — 시험·도구용)에서는 되돌린 칸이 비어 있다. 비어 있어도 다음 칩이 이름을 채운다."""
        with opened():
            world = ready()
            world.provider.blogs[EN] = (("111", "첫째 블로그"), ("222", "가" * 31), ("333", "셋째 블로그"))
            world.press(EN)
            self.assertTrue(world.blogs.select(EN))
            self.assertNotIn(EN, world.blogs.seeded)
            self.assertEqual(self.choose(world, 0), ("111", "첫째 블로그"))
            self.assertEqual(self.choose(world, 1), ("222", ""))
            self.assertNotIn(EN, world.blogs.imported_name, "비워 둔 칸에는 기억할 이름이 없다")
            self.assertEqual(self.choose(world, 2), ("333", "셋째 블로그"))

    def test_the_take_back_without_a_suggested_name_puts_the_saved_name_back_instead_of_emptying_the_field(self):
        """검증 Q QW18 — 제안 이름이 없는 폼(저장된 폼)에서 이름을 못 쓰는 칩이 앞 칩의 이름을 거둘 때 칸은 '저장된 이름' 으로 돌아간다 — 빈 글로 가면(`restored = ""`) 저장돼 있던 이름이 말없이 칸에서 사라진다. 저장된 이름이 슬롯 기본 이름이면(옛 화면에서 이름 칸을 안 고치고 등록한 파일) 사용자가 쓴 이름이 아니라서 칩이 채우고, 되돌릴 때는 그 저장된 글로 돌아간다."""
        with opened():
            world = ready()
            default_name = bf.default_values(KO)["display_name"]
            provider = world.blogs_provider
            provider.slots[KO] = dataclasses.replace(provider.slots[KO], display_name=default_name)        # 옛 화면에서 이름 칸을 안 고치고 등록한 파일 — 슬롯 기본 이름이 그대로 저장돼 있다
            load(world.blogs)
            world.provider.blogs[KO] = (("111", "첫째 블로그"), ("222", "가" * 31), ("333", "셋째 블로그"))
            world.press(KO)
            self.assertTrue(world.blogs.select(KO))
            self.assertNotIn(KO, world.blogs.seeded, "저장된 폼에는 앱이 미리 넣은 제안 이름이 없다")
            self.assertEqual(self.field(world, "display_name")["value"], default_name, "저장된 이름이 칸에 그대로 보인다")
            self.assertEqual(self.choose(world, 0, KO), ("111", "첫째 블로그"), "슬롯 기본 이름은 사용자가 쓴 이름이 아니라서 칩이 채운다")
            self.assertEqual(world.importer.chosen[KO], ("111", "filled"))
            self.assertEqual(self.choose(world, 1, KO), ("222", default_name), "이름을 못 쓰는 칩은 앞 칩의 이름을 거두고 저장돼 있던 이름을 되돌린다 — 칸을 비우지 않는다")
            self.assertEqual(world.importer.chosen[KO], ("222", "number"))
            self.assertEqual(self.choose(world, 2, KO), ("333", "셋째 블로그"), "되돌린 이름도 앱이 넣은 이름이라 다음 칩이 바꿔 넣는다")

    def test_saving_takes_the_chosen_mark_away_and_the_saved_name_belongs_to_the_user(self):
        """C3 — 저장이 끝나도 '고른 블로그' 표시가 남아, 같은 번호로 폼을 다시 열면 '고른 블로그의 번호를 칸에 채웠어요 … 저장은 ‘저장’ 을 눌러야 해요' 가 되살아났다."""
        with opened():
            world = self.new_form()
            self.choose(world, 1)
            self.assertEqual(self.box(world)[1], [False, True])
            status, ended, _stale = drive(world.blogs, world.blogs.start_save)
            self.assertEqual((status, ended), ("started", "ok"))
            self.assertEqual(world.blogs.base_raw(EN)["blog_ref"], "2345678901", "저장된 번호는 그대로다")
            self.assertNotIn(EN, world.importer.chosen)
            self.assertEqual(self.box(world), ({"tone": "info", "text": T["bgi_found"].format(n=2)}, [False, False]), "저장한 뒤 같은 번호의 폼에는 고르던 때의 줄이 없다")
            self.assertEqual(world.blogs.imported_name, {}, "저장한 이름은 앱이 넣은 이름이 아니다")
            self.assertEqual(self.choose(world, 0), ("1234567890", "예시 블로그 둘"), "저장한 이름은 사용자의 이름이다 — 다른 칩이 덮어쓰지 않는다")
            self.assertEqual(world.importer.chosen[EN], ("1234567890", "kept"))

    def test_cancelling_the_new_form_takes_the_chosen_mark_away(self):
        with opened():
            world = self.new_form()
            self.choose(world, 0)
            world.blogs.revert()                                                            # 새 블로그 연결을 그만둔다 — 입력과 함께 고른 표시도 사라진다
            self.assertEqual((world.importer.chosen, world.blogs.imported_name), ({}, {}))
            self.assertEqual(start_new(world.blogs, "blogger"), EN)
            world.blogs.edit("blog_ref", "1234567890")                                      # 같은 번호를 손으로 적었다 — 칩을 고른 것이 아니다
            self.assertEqual(self.box(world), ({"tone": "info", "text": T["bgi_found"].format(n=2)}, [False, False]))

    def test_a_form_moved_to_the_next_free_slot_keeps_the_memory_of_the_name_the_app_put_there(self):
        """같은 칸을 다른 곳이 먼저 채워 새 블로그 폼이 같은 종류의 다음 빈 슬롯으로 옮겨 가도(`_adopt`) 앱이 넣은 이름이라는 기억은 따라간다 — 옮긴 폼에서 다른 칩을 누르면 이름을 바꿔 넣는다. 옛 슬롯의 고른 표시는 거둔다."""
        with opened():
            world = ready(blogs_scenario="empty")
            first = start_new(world.blogs, "blogger")
            world.press(first)
            self.assertTrue(world.importer.pick(first, 0, world.blogs, world.blogger))
            self.assertEqual(world.blogs.imported_name, {first: "예시 블로그"})
            provider = world.blogs_provider
            provider.slots[first] = dataclasses.replace(provider.slots[first], display_name="다른 쪽 블로그", blog_ref="9990001", alias="다른 쪽 별명")        # 다른 곳(손으로 고친 파일·두 번째 프로세스)이 그 슬롯을 먼저 채웠다
            provider.revision += 1
            self.assertEqual(drive(world.blogs, world.blogs.start_save), ("started", "failed", True), "낡은 판이라 저장이 거절된다")
            load(world.blogs)                                                               # 셸이 하듯 최신 내용을 다시 읽는다
            second = world.blogs.selected
            self.assertNotEqual(second, first)
            self.assertEqual((world.blogs.notice, world.blogs.imported_name), (("warning", T["blogs_taken_moved"]), {second: "예시 블로그"}), "기억이 새 슬롯으로 따라간다")
            self.assertEqual(world.importer.chosen, {}, "옛 슬롯의 고른 표시는 거둔다")
            world.press(second)
            self.assertEqual(self.choose(world, 1, second), ("2345678901", "예시 블로그 둘"), "옮긴 폼에서도 다른 칩이 앱이 넣은 이름을 바꿔 넣는다")
            self.assertEqual(world.importer.chosen[second], ("2345678901", "filled"))

    def test_the_app_state_wires_the_forget_hook_the_way_the_world_does(self):
        """시험의 `World` 가 잇는 줄(`import_forget`)이 진짜 앱 상태의 것과 같다 — 앱 상태가 이 줄을 빠뜨리면 순수 시험은 초록인데 진짜 앱에서만 고른 표시가 남는다."""
        from chanceblog_desktop.ui.core import app_state, services
        state = app_state.AppState(services.FakeHomeProvider())
        self.assertEqual(state.blogs.import_forget, state.blog_import.forget)
        state.blog_import.chosen[EN] = ("1234567890", "filled")
        state.blogs.import_forget(EN)
        self.assertEqual(state.blog_import.chosen, {})
        tree = ast.parse((CORE / "app_state.py").read_text(encoding="utf-8"))
        wires = [node for node in ast.walk(tree) if isinstance(node, ast.Assign) and any(isinstance(target, ast.Attribute) and target.attr == "import_forget" for target in node.targets)]
        self.assertEqual(len(wires), 1)
        self.assertEqual(ast.unparse(wires[0].value), "self.blog_import.forget")

    def test_the_real_app_state_hands_the_box_the_text_of_the_number_field_so_hand_editing_the_number_takes_the_mark_back(self):
        """검증 Q QP35 — '번호 칸을 고치면 고른 표시를 거둔다' 는 앱 상태가 상자에 번호 칸의 지금 글(`ref`)을 넘겨 줄 때만 참이다. `World` 는 그 줄(`import_view`)을 시험이 손으로 이어 주므로 앱 상태의 줄이 `ref` 를 빠뜨려도(`None` 을 넘겨도) 다른 순수 시험은 초록이었다 — 진짜 앱 상태로 본다."""
        from chanceblog_desktop.ui.core import app_state, services
        with opened():
            state = app_state.AppState(services.FakeHomeProvider(), blogger=blogger_fake.FakeBloggerProvider(logged_in=(EN, KO), entries=blogger.SLOTS))
            load(state.blogs)
            results = {}
            state.blogger.start_load_state(on_done=lambda result, _payload: results.setdefault("state", result)).join(10)
            self.assertTrue(state.blogger.apply_loaded(results["state"]))
            self.assertEqual(start_new(state.blogs, "blogger"), EN)
            status, job = state.blog_import.start(EN, state.blogger, on_done=lambda result, _payload: results.setdefault("list", result))
            self.assertEqual(status, "started")
            job.join(10)
            self.assertTrue(state.blog_import.apply_done(results["list"]))
            self.assertTrue(state.blog_import.pick(EN, 0, state.blogs, state.blogger))
            box = state.blogs.view()["form"]["import"]
            self.assertTrue(box["visible"], "진짜 앱 상태가 블로그 폼에 상자를 이어 준다(안전 S P79) — 이어 주지 않으면 폼에 상자가 아예 없다")
            self.assertEqual(([chip["chosen"] for chip in box["chips"]], box["line"]), ([True, False], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name"])}), "고른 직후에는 고른 표시와 '채웠어요' 문장이 있다")
            self.assertTrue(state.blogs.edit("blog_ref", "777"))
            box = state.blogs.view()["form"]["import"]
            self.assertEqual(([chip["chosen"] for chip in box["chips"]], box["line"]), ([False, False], {"tone": "info", "text": T["bgi_found"].format(n=2)}), "번호 칸을 손으로 고쳤으니 더 이상 '고른 블로그' 가 아니다 — 표시와 문장을 거둔다")

    def test_forgetting_one_slot_takes_only_its_chosen_mark_and_leaves_the_other_slots(self):
        """검증 Q QW13 — '고른 블로그' 표시는 슬롯마다다. 한 슬롯의 입력이 사라질 때(폼을 취소하거나 저장이 끝날 때) 그 슬롯의 표시만 거둔다 — 다른 슬롯에서 고른 표시까지 지우면(`chosen.clear()`) 다른 폼에서 고르던 칩의 표시와 '채웠어요' 줄이 말없이 사라진다. 슬롯 하나만 쓰는 시험은 이 틈을 못 본다."""
        with opened():
            world = ready()
            world.importer.chosen.update({EN: ("1234567890", "filled"), KO: ("2345678901", "kept")})
            world.importer.forget(EN)
            self.assertEqual(world.importer.chosen, {KO: ("2345678901", "kept")}, "그 슬롯의 표시만 거둔다")
            world.importer.forget(EN)
            self.assertEqual(world.importer.chosen, {KO: ("2345678901", "kept")}, "이미 없는 슬롯을 다시 거두어도 다른 슬롯은 그대로다")
            for label in ("cancelling the new form", "saving the saved form"):
                with self.subTest(label):
                    world = ready()
                    world.press(EN)
                    world.press(KO)
                    self.assertEqual(start_new(world.blogs, "blogger"), EN)
                    self.choose(world, 0, EN)
                    self.assertTrue(world.blogs.select(KO))
                    self.choose(world, 1, KO)
                    both = {EN: ("1234567890", "filled"), KO: ("2345678901", "kept")}
                    self.assertEqual(world.importer.chosen, both, "두 폼에서 각각 칩을 골랐다")
                    if label.startswith("cancelling"):
                        self.assertTrue(world.blogs.select(EN))
                        world.blogs.revert()                                                # 새 블로그 연결을 그만둔다 — EN 의 입력과 표시만 사라진다
                        gone, left = EN, KO
                    else:
                        status, ended, _stale = drive(world.blogs, world.blogs.start_save)   # 저장된 KO 폼을 저장한다 — KO 의 입력과 표시만 사라진다
                        self.assertEqual((status, ended), ("started", "ok"))
                        gone, left = KO, EN
                    self.assertEqual(world.importer.chosen, {left: both[left]}, f"{gone} 의 표시만 거두고 {left} 의 표시는 그대로다")
                    self.assertEqual([chip["chosen"] for chip in world.view(left)["chips"]], {KO: [False, True], EN: [True, False]}[left], f"{left} 의 칩에 고른 표시도 그대로 남는다")
                    self.assertEqual(world.view(left)["line"], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name_kept"] if left == KO else T["bgi_chosen_name"])}, f"{left} 의 '고른 블로그…' 문장도 그대로 남는다")

    def test_the_name_the_app_put_in_another_form_does_not_make_the_saved_name_of_this_form_the_apps(self):
        """검증 Q QW14 — '앱이 넣은 이름' 기억도 슬롯마다다(`imported_name[슬롯]`). 한 슬롯의 새 폼에서 칩을 눌러 기억이 생겼다고 저장된 다른 폼의 이름까지 앱이 넣은 이름으로 보면(`bool(imported_name)`), 그 폼에서 칩을 누를 때 사용자가 저장해 둔 이름이 덮인다."""
        with opened():
            world = ready()
            world.press(EN)
            world.press(KO)
            self.assertEqual(start_new(world.blogs, "blogger"), EN)
            self.assertEqual(self.choose(world, 0, EN), ("1234567890", "예시 블로그"))
            self.assertEqual(world.blogs.imported_name, {EN: "예시 블로그"})
            self.assertTrue(world.blogs.select(KO))
            saved = self.field(world, "display_name")["value"]
            self.assertTrue(saved)
            self.assertNotIn(saved, ("예시 블로그", "예시 블로그 둘"), "저장해 둔 이름은 칩의 이름과 다르다")
            self.assertEqual(self.choose(world, 1, KO), ("2345678901", saved), "저장해 둔 이름은 사용자의 이름이다 — 번호만 채운다")
            self.assertEqual(world.importer.chosen[KO], ("2345678901", "kept"))
            self.assertEqual(world.blogs.imported_name, {EN: "예시 블로그"}, "다른 폼의 기억은 그대로이고 이 폼에는 기억이 생기지 않는다")
            self.assertEqual(self.choose(world, 0, KO), ("1234567890", saved), "다음 칩도 같다")
            self.assertEqual(world.importer.chosen[KO], ("1234567890", "kept"))

    def test_editing_only_the_number_by_hand_leaves_the_filled_name_the_apps_so_the_next_chip_replaces_it(self):
        """검증 Q QW15·안전 S W05 — '앱이 넣은 이름' 기억은 이름 칸을 사용자가 고칠 때만 거둔다. 번호 칸만 손으로 고쳐도 거두면(`blog_ref` 까지 거둠) 다음 칩이 앞 칩의 이름을 그대로 두어 번호와 이름이 어긋난다 — 칩 A 다음에 칩 B 를 눌렀을 때 이름이 A 로 남던 C2 와 같은 모양이다."""
        with opened():
            world = self.new_form()
            self.assertEqual(self.choose(world, 0), ("1234567890", "예시 블로그"))
            self.assertTrue(world.blogs.edit("blog_ref", "777"))
            self.assertEqual(world.blogs.imported_name, {EN: "예시 블로그"}, "번호 칸을 고쳤어도 이름 칸의 이름은 아직 앱이 넣은 이름이다")
            self.assertEqual(self.choose(world, 1), ("2345678901", "예시 블로그 둘"), "번호도 이름도 새 칩의 것이다 — 앞 칩의 이름이 남지 않는다")
            self.assertEqual(world.importer.chosen[EN], ("2345678901", "filled"))
            self.assertEqual(self.box(world), ({"tone": "ok", "text": chosen_line(T["bgi_chosen_name"])}, [False, True]), "이름을 채웠다는 문장이다 — '직접 적은 그대로' 가 아니다")
            self.assertEqual(world.blogs.imported_name, {EN: "예시 블로그 둘"})

    def test_two_new_forms_each_keep_their_own_chosen_mark_and_name_memory_when_the_other_one_is_cancelled_or_saved(self):
        """안전 S W10(= 검증 Q QW13 의 새 폼 둘 모양) — 새 블로그 폼 둘(Blogger 한글이·영문이)에서 각각 칩을 고른 뒤 한쪽을 그만두거나(되돌리기) 저장해도 다른 쪽의 '고른 블로그' 표시(`chosen`)와 '앱이 넣은 이름' 기억(`imported_name`)은 그대로다 — 한 슬롯의 입력이 사라질 때 모든 슬롯의 표시나 기억을 지우면(`chosen.clear()`·`imported_name.clear()`) 다른 폼의 '채웠어요' 줄과 이름 바꿔 넣기가 말없이 사라진다. 저장된 폼에서 고른 표시가 새 폼을 저장한 뒤에도 남는 갈래도 함께 본다."""
        with opened():
            for label, leaves, how in (("cancel the first form", 0, "cancel"), ("cancel the second form", 1, "cancel"), ("save the first form", 0, "save"), ("save the second form", 1, "save")):
                with self.subTest(label):
                    world = ready(blogs_scenario="empty")
                    slots = [start_new(world.blogs, "blogger")]
                    world.press(slots[0])
                    self.choose(world, 0, slots[0])
                    slots.append(start_new(world.blogs, "blogger"))
                    world.press(slots[1])
                    self.choose(world, 1, slots[1])
                    self.assertEqual(slots, [KO, EN], "새 블로그 폼 둘은 한글이가 먼저, 영문이가 다음에 열린다")
                    marks = {KO: ("1234567890", "filled"), EN: ("2345678901", "filled")}
                    names = {KO: "예시 블로그", EN: "예시 블로그 둘"}
                    self.assertEqual((world.importer.chosen, world.blogs.imported_name), (marks, names), "두 폼에서 각각 칩을 골랐다")
                    gone, left = slots[leaves], slots[1 - leaves]
                    self.assertTrue(world.blogs.select(gone))
                    if how == "cancel":
                        self.assertTrue(world.blogs.revert())                                  # 새 블로그 연결을 그만둔다 — 그 폼의 입력과 표시와 기억만 사라진다
                    else:
                        self.assertEqual(drive(world.blogs, world.blogs.start_save)[:2], ("started", "ok"))        # 그 폼을 저장한다 — 저장이 끝나면 그 폼의 입력 상태가 사라진다
                    self.assertEqual(world.importer.chosen, {left: marks[left]}, f"{gone} 의 표시만 거두고 {left} 의 표시는 그대로다")
                    self.assertEqual(world.blogs.imported_name, {left: names[left]}, f"{gone} 의 이름 기억만 거두고 {left} 의 기억은 그대로다")
                    self.assertEqual([chip["chosen"] for chip in world.view(left)["chips"]], {KO: [True, False], EN: [False, True]}[left], f"{left} 의 칩에 고른 표시도 그대로 남는다")
                    self.assertEqual(world.view(left)["line"], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name"])}, f"{left} 의 '고른 블로그…' 문장도 그대로 남는다")
            with self.subTest("a saved form keeps the mark chosen in it when another slot's new form is saved"):
                world = ready()
                world.press(EN)
                world.press(KO)
                self.assertEqual(start_new(world.blogs, "blogger"), EN)
                self.choose(world, 0, EN)
                self.assertTrue(world.blogs.select(KO))
                self.choose(world, 1, KO)
                self.assertTrue(world.blogs.select(EN))
                self.assertEqual(drive(world.blogs, world.blogs.start_save)[:2], ("started", "ok"), "새 폼을 저장한다")
                self.assertEqual(world.importer.chosen, {KO: ("2345678901", "kept")}, "새 폼의 표시만 거두고 저장된 폼에서 고른 표시는 그대로다")
                self.assertEqual(world.blogs.imported_name, {}, "저장된 폼은 이름을 덮지 않았으니 기억이 없고 저장한 새 폼의 기억은 거두었다")
                self.assertEqual(world.view(KO)["line"], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name_kept"])}, "저장된 폼의 '고른 블로그…' 문장도 그대로 남는다")

    def test_editing_any_other_field_by_hand_leaves_the_filled_name_the_apps_and_only_typing_the_name_itself_takes_the_memory_back(self):
        """안전 S W05·S9(= 검증 Q QW15 의 다른 칸 모양) — '앱이 넣은 이름' 기억은 이름 칸을 사용자가 고칠 때만 거둔다. 번호 칸이든 글감·소개·말투 같은 다른 칸이든 고쳐도 이름 칸의 이름은 아직 앱이 넣은 이름이라 다음 칩이 바꿔 넣고, 같은 글을 이름 칸에 직접 다시 치면 그때는 사용자가 쓴 이름이라 다음 칩이 지킨다 — `edit` 가 어느 칸을 고쳐도 기억을 거두면(`if True`) 번호는 새 칩인데 이름이 앞 칩 것으로 남는다."""
        with opened():
            for field, value in (("blog_ref", "999"), ("main_topics", "가나, 다라"), ("categories", "여행, 맛집"), ("priority_keywords", "새 단어"), ("intro", "고친 소개"), ("tone", "새 문체"), ("audience", "새 독자"), ("channel_role", "새 역할")):
                with self.subTest(field):
                    world = self.new_form()
                    self.assertEqual(self.choose(world, 0), ("1234567890", "예시 블로그"))
                    self.assertTrue(world.blogs.edit(field, value))
                    self.assertEqual(world.blogs.imported_name, {EN: "예시 블로그"}, f"{field} 칸을 고쳐도 이름 칸의 이름은 아직 앱이 넣은 이름이다")
                    self.assertEqual(self.choose(world, 1), ("2345678901", "예시 블로그 둘"), "번호도 이름도 새 칩의 것이다 — 앞 칩의 이름이 남지 않는다")
                    self.assertEqual(world.importer.chosen[EN], ("2345678901", "filled"))
                    self.assertEqual(world.blogs.imported_name, {EN: "예시 블로그 둘"}, "바꿔 넣은 이름이 새 기억이다")
                    self.assertTrue(world.blogs.edit("display_name", "예시 블로그 둘"))        # 같은 글을 이름 칸에 직접 다시 쳤다 — 이제는 사용자가 쓴 이름이다
                    self.assertEqual(world.blogs.imported_name, {}, "이름 칸을 고치면 기억을 거둔다(같은 글이어도)")
                    self.assertEqual(self.choose(world, 0), ("1234567890", "예시 블로그 둘"), "사용자가 쓴 이름은 지킨다")
                    self.assertEqual(world.importer.chosen[EN], ("1234567890", "kept"))

    def test_opening_a_new_form_clears_only_the_input_of_the_slot_it_opens_and_leaves_the_chosen_mark_of_the_form_that_was_open(self):
        """안전 S W22 의 한 길 — 입력 상태를 지우는 곳(`_pop_input`)은 지우는 슬롯(`key`)의 표시를 거둬야 하고 '지금 선택된 슬롯' 의 것이 아니다. '블로그 추가' 로 새 폼을 열 때는 그 자리의 낡은 입력을 치우는데 그때 선택된 것은 아직 열려 있던 저장된 폼이다 — 선택된 쪽의 표시를 거두면 그 폼의 입력은 남았는데 '고른 블로그' 표시와 문장만 말없이 사라진다."""
        with opened():
            world = ready()
            world.press(KO)
            self.assertTrue(world.blogs.select(KO))
            self.assertEqual(self.choose(world, 1, KO)[0], "2345678901")
            self.assertEqual(world.importer.chosen, {KO: ("2345678901", "kept")})
            self.assertEqual(start_new(world.blogs, "blogger"), EN, "'블로그 추가' → 영문 새 폼")
            self.assertEqual(world.importer.chosen, {KO: ("2345678901", "kept")}, "새 폼을 여는 자리(영문)의 낡은 입력만 치운다 — 열려 있던 한글 폼의 표시는 그대로다")
            self.assertTrue(world.blogs.select(KO))
            box = world.blogs.view()["form"]["import"]
            self.assertEqual(([chip["chosen"] for chip in box["chips"]], box["line"]), ([False, True], {"tone": "ok", "text": chosen_line(T["bgi_chosen_name_kept"])}), "한글 폼에 돌아오면 고른 표시와 문장이 그대로다")

    def test_when_the_form_not_on_screen_is_taken_elsewhere_only_its_chosen_mark_and_memory_go_and_the_form_on_screen_keeps_its_own(self):
        """안전 S W22 의 다른 길 — 새 폼을 열어 둔 사이 화면에 없는 쪽 슬롯을 다른 곳이 먼저 채워 그 입력을 정리할 때(`_adopt`), 버려지거나 옮겨 가는 것은 그 슬롯의 표시·기억이고 눈앞에 선택된 폼의 것은 남는다. 두 갈래 — 같은 종류의 새 폼 둘(옮길 빈 슬롯이 없어 버려진다)·다른 종류의 새 폼이 눈앞에 있을 때(같은 종류의 다음 빈 슬롯으로 옮겨 간다)."""
        with opened():
            for label in ("dropped: two new blogger forms", "moved: a new form of another kind is on screen"):
                with self.subTest(label):
                    world = ready(blogs_scenario="empty")
                    first = start_new(world.blogs, "blogger")
                    world.press(first)
                    self.choose(world, 0, first)
                    second = start_new(world.blogs, "blogger" if label.startswith("dropped") else "github")
                    if label.startswith("dropped"):
                        world.press(second)
                        self.choose(world, 1, second)
                        self.assertEqual((first, second, world.blogs.selected), (KO, EN, EN), "눈앞에 선택된 것은 나중에 연 영문 폼이다")
                        self.assertEqual((world.importer.chosen, world.blogs.imported_name), ({KO: ("1234567890", "filled"), EN: ("2345678901", "filled")}, {KO: "예시 블로그", EN: "예시 블로그 둘"}))
                    else:
                        self.assertEqual((first, world.blogs.selected), (KO, second), "눈앞에 선택된 것은 나중에 연 깃허브 폼이다")
                        self.assertEqual((world.importer.chosen, world.blogs.imported_name), ({KO: ("1234567890", "filled")}, {KO: "예시 블로그"}))
                    provider = world.blogs_provider
                    provider.slots[first] = dataclasses.replace(provider.slots[first], display_name="다른 쪽 블로그", blog_ref="9990001", alias="다른 쪽 별명")        # 다른 곳(손으로 고친 파일·두 번째 프로세스)이 화면에 없는 한글 슬롯을 먼저 채웠다
                    provider.revision += 1
                    load(world.blogs)                                                       # 셸이 하듯 최신 내용을 다시 읽는다 — 낡은 입력을 정리한다
                    self.assertEqual(world.blogs.selected, second, "눈앞의 폼은 그대로다")
                    if label.startswith("dropped"):
                        self.assertEqual(world.importer.chosen, {second: ("2345678901", "filled")}, "버려진 한글 폼의 표시만 거두고 눈앞 영문 폼의 표시는 남는다")
                        self.assertEqual(world.blogs.imported_name, {second: "예시 블로그 둘"}, "이름 기억도 같다")
                        box = world.blogs.view()["form"]["import"]
                        self.assertEqual([chip["chosen"] for chip in box["chips"]], [False, True])
                    else:
                        self.assertEqual(world.importer.chosen, {}, "옛 한글 슬롯의 표시는 거둔다 — 눈앞에 선택된 폼이 다른 종류라 거둘 표시가 없어도 낡은 표시가 남지 않는다")
                        self.assertEqual(world.blogs.imported_name, {EN: "예시 블로그"}, "이름 기억은 입력이 옮겨 간 영문 슬롯으로 따라간다")

    def test_a_saved_form_loses_the_chosen_mark_and_its_line_when_it_is_saved_or_reverted_just_like_a_new_form(self):
        """안전 S W23 — '고른 블로그' 표시를 거두는 일은 새 블로그 폼만의 일이 아니다. 저장된 Blogger 폼(예시 자료의 한글)에서 칩을 고른 뒤 저장하면 번호가 칩의 번호와 같아진 채 표시와 '고른 블로그의 번호를 칸에 채웠어요' 줄이 되살아나고, 되돌려도 입력은 버려졌는데 표시만 남는다."""
        with opened():
            for how in ("saved", "reverted"):
                with self.subTest(how):
                    world = ready()
                    world.press(KO)
                    self.assertTrue(world.blogs.select(KO))
                    self.choose(world, 1, KO)
                    self.assertEqual(world.importer.chosen, {KO: ("2345678901", "kept")})
                    self.assertEqual(self.box(world), ({"tone": "ok", "text": chosen_line(T["bgi_chosen_name_kept"])}, [False, True]))
                    if how == "saved":
                        self.assertEqual(drive(world.blogs, world.blogs.start_save)[:2], ("started", "ok"))
                    else:
                        self.assertTrue(world.blogs.revert())
                    self.assertTrue(world.blogs.select(KO))
                    self.assertEqual(world.importer.chosen, {}, "입력이 사라지면 표시도 사라진다")
                    self.assertEqual(self.box(world), ({"tone": "info", "text": T["bgi_found"].format(n=2)}, [False, False]), "저장한 번호가 칩의 번호와 같아도 '고른 블로그' 줄이 되살아나지 않는다")

    def test_the_app_state_gives_the_box_the_one_shared_runner_and_the_restore_gate_so_it_never_runs_beside_a_write_or_a_restore(self):
        """검증 Q(QP03·QP02) — '한 번에 하나' 와 '복원 중에는 시작하지 않는다' 는 상자 컨트롤러가 앱의 공용 실행기(`state.runner`)를 쓰고 앱 상태가 '복원 중' 줄(`save_gate`)을 이어 줄 때만 참이다. 앱 상태가 상자에 새 `JobRunner()` 를 주면 쓰기가 도는 중에도 읽기가 시작되고 읽기가 도는 중에도 쓰기가 시작되는데, `World` 가 공용 실행기를 손으로 이어 주는 시험들은 그것을 못 본다 — 진짜 앱 상태로 본다."""
        from chanceblog_desktop.ui.core import app_state, backup_view, backups, services
        gate, release, reading, free = (threading.Event() for _ in range(4))
        with opened():
            state = app_state.AppState(services.FakeHomeProvider(), blogger=blogger_fake.FakeBloggerProvider(logged_in=(EN, KO), entries=blogger.SLOTS), backups=backups.FakeBackupsProvider())
            for event in (release, free):
                self.addCleanup(event.set)                                                  # 정리: 기다리는 일감이 풀리게(거꾸로 도는 정리의 마지막)
            results = {}
            state.blogger.start_load_state(on_done=lambda result, _payload: results.setdefault("ok", result)).join(10)
            self.assertTrue(state.blogger.apply_loaded(results["ok"]))
            importer, provider = state.blog_import, state.blogger_provider
            self.assertIs(importer.runner, state.runner, "상자는 앱의 공용 실행기를 쓴다")
            self.assertIsNotNone(state.backups)
            self.assertEqual(importer.gate(EN, state.blogger), (blog_import.READY, ""), "아무 일도 안 도는 때는 단추가 켜져 있다")
            writer = state.runner.start(posts_view.WRITE_KEY, lambda progress, cancelled: (gate.set(), release.wait(10)))      # 같은 작업 열쇠의 쓰기 하나가 도는 중이다
            self.assertTrue(gate.wait(5))
            self.assertEqual(importer.gate(EN, state.blogger), (blog_import.BLOCKED, "bgi_why_busy"), "쓰기가 도는 동안 읽기는 시작하지 않는다")
            self.assertEqual(importer.start(EN, state.blogger), ("busy", None))
            release.set()
            writer.join(5)
            restore_gate, restore_release = threading.Event(), threading.Event()
            self.addCleanup(restore_release.set)
            restorer = state.runner.start(backup_view.WRITE_KEY, lambda progress, cancelled: (restore_gate.set(), restore_release.wait(10)))      # 복원이 도는 중이다(백업·복원은 다른 작업 열쇠를 쓴다)
            self.assertTrue(restore_gate.wait(5))
            state.backups.pending = {"kind": "restore"}
            self.assertTrue(state.backups.restoring)
            self.assertEqual(importer.gate(EN, state.blogger), (blog_import.BLOCKED, "bgi_why_restoring"), "복원 중이라는 이유는 앱 상태가 `save_gate` 를 이어 줘서 나온다(복원은 상자의 작업 열쇠가 아니라 `busy` 로는 안 걸린다)")
            self.assertEqual(importer.start(EN, state.blogger), ("restoring", None))
            self.assertEqual([call for call in provider.calls if call[0] == "list_blogs"], [], "어느 경우에도 구글에 묻지 않았다")
            state.backups.pending = None
            restore_release.set()
            restorer.join(5)
            original = provider.list_blogs
            provider.list_blogs = lambda request, progress, cancelled: (reading.set(), free.wait(10), original(request, progress, cancelled))[2]
            status, read_job = importer.start(EN, state.blogger, on_done=lambda result, _payload: importer.apply_done(result))
            self.assertEqual(status, "started")
            self.assertTrue(reading.wait(5))
            self.assertTrue(state.runner.running(posts_view.WRITE_KEY), "공용 실행기가 그 읽기를 안다")
            self.assertIsNone(state.runner.start(posts_view.WRITE_KEY, lambda progress, cancelled: None), "읽기가 도는 동안 같은 열쇠의 쓰기는 시작하지 못한다")
            free.set()
            read_job.join(5)


class ReadOnlyContextTest(unittest.TestCase):
    def test_the_address_suggestion_is_read_through_the_read_only_copy_of_the_service_context(self):
        """검증 Q QP08 — 새 GitHub 폼이 미리 채울 주소 제안(결정 D-1128)을 읽을 때 어댑터는 서비스 맥락의 읽기 전용 사본(`ctx.reading_only()`)만 읽기 함수에 넘긴다. 맥락 그대로 넘기면 지금의 읽기 함수는 파일만 읽어 눈에 띄는 차이가 없지만, 화면을 여는 읽기가 훗날 쓰기가 될 길이 열린다 — 방어선을 시험이 지킨다(읽기 함수를 가짜로 바꿔 무엇을 받았는지 본다)."""
        from chanceblog_desktop.service import pages_connect
        from chanceblog_desktop.ui import blogs_adapter
        received = []
        copy = SimpleNamespace(label="읽기 전용 사본")
        ctx = SimpleNamespace(label="원래 맥락", reading_only=lambda: copy)
        with mock.patch.object(pages_connect, "read_connection", side_effect=lambda given: received.append(given)):      # 아무것도 돌려주지 않는다 — 연결이 없는 것과 같다
            self.assertEqual(blogs_adapter.site_address_of(ctx), "", "연결이 없으면 빈 글이다")
        self.assertEqual(len(received), 1, "읽기 함수는 한 번 불린다")
        self.assertIs(received[0], copy, "읽기 함수는 읽기 전용 사본만 받는다")
        self.assertIsNot(received[0], ctx, "원래 맥락을 그대로 넘기지 않는다")


class UnsavedChipTest(unittest.TestCase):
    """검증 Q QZ01 — 칩이 채운 번호는 사용자가 고른 입력이라, 저장하기 전에 앱을 닫거나 첫 화면으로 가면 확인을 묻는다(말없이 사라지면 안 된다). '앱이 미리 넣은 주소 제안'(`seeded_ref`)으로 기억하는 것은 저장소 연결에서 온 GitHub 주소 제안 하나뿐이다 — 칩이 채운 번호를 거기에 적으면 닫기 확인이 번호를 세지 않는다.
    이 클래스가 오기 전에는 `has_unsaved` 단언이 모두 '새 폼에서 이름이 바뀌는' 흐름이라(이름이 바뀌면 번호와 상관없이 센다) 번호만 채운 경우를 가리지 못했다."""
    ADDRESS = "https://example-owner.github.io/example-repo/"                          # 예시 주소(실제 이름 아님)

    def counted(self, world):
        """저장 전 입력을 세는 세 질문의 답 — (앱 닫기·카드 모두, 눈앞의 폼 하나, 앱 닫기 확인창이 뜨나). 셋은 늘 같은 답이어야 한다."""
        return world.blogs.has_unsaved(), world.blogs.surface_unsaved(), world.blogs.close_dialog() is not None

    def test_a_number_a_chip_fills_into_a_saved_form_keeps_the_name_and_is_unsaved_input(self):
        with opened():
            world = ready()
            self.assertTrue(world.blogs.select(KO))
            saved = {name: world.blogs.base_raw(KO)[name] for name in ("blog_ref", "display_name")}
            self.assertNotEqual(saved["blog_ref"], "1234567890", "저장해 둔 번호는 첫 칩의 번호와 다르다")
            world.press(KO)
            self.assertEqual(self.counted(world), (False, False, False), "누르기 전에는 저장 전 입력이 없다")
            self.assertTrue(world.importer.pick(KO, 0, world.blogs, world.blogger))
            self.assertEqual(world.importer.chosen[KO], ("1234567890", "kept"), "이름은 사용자가 저장해 둔 그대로이고 번호만 채웠다")
            values = world.blogs.values(KO)
            self.assertEqual((values["blog_ref"], values["display_name"]), ("1234567890", saved["display_name"]))
            self.assertEqual(world.blogs.dirty_names(KO), ("blog_ref",), "고친 칸은 번호 칸 하나다 — 앱 닫기 확인이 세는 칸도 이 칸이다")
            self.assertEqual(self.counted(world), (True, True, True), "번호 하나만 바뀌었어도 앱을 닫기 전에 물어야 한다 — 말없이 사라지면 안 된다")
            self.assertEqual(world.blogs.seeded_ref, {}, "칩이 채운 번호는 '앱이 미리 넣은 주소 제안' 으로 기억하지 않는다")

    def test_a_number_alone_a_chip_fills_into_a_new_form_is_unsaved_input_though_the_name_is_the_suggested_one(self):
        with opened():
            for label, bad in (("too long", "가" * 31), ("no name", ""), ("key shaped", "sk-" + "c" * 30)):
                with self.subTest(label):
                    world = ready()
                    world.provider.blogs[EN] = (("111", bad), ("222", "둘째 블로그"))
                    world.press(EN)
                    self.assertEqual(start_new(world.blogs, "blogger"), EN)
                    self.assertEqual(self.counted(world), (False, False, False), "열자마자는 앱이 미리 넣은 제안 이름뿐이라 저장 전 입력이 아니다")
                    self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                    self.assertEqual(world.importer.chosen[EN], ("111", "number"), "이름은 칸 규칙을 못 지나 번호만 채웠다")
                    self.assertEqual(world.blogs.values(EN)["display_name"], bf.suggest_alias(EN), "이름 칸은 앱이 미리 넣은 제안 이름 그대로다 — 이름은 세지 않는다")
                    self.assertEqual(self.counted(world), (True, True, True), "번호만 채워도 저장 전 입력이다 — 앱을 닫기 전에 물어야 한다")
                    self.assertEqual(world.blogs.seeded_ref, {})

    def test_the_address_the_app_prefilled_is_not_counted_but_the_number_a_chip_filled_beside_it_is(self):
        """맞댄 시험 — 같은 화면 상태 안에서 앱이 미리 채운 GitHub 주소 제안은 세지 않고(열어 둔 것만으로는 묻지 않는다) 칩이 채운 번호는 센다. '앱이 미리 넣은 주소' 기억을 어느 쪽으로 틀리게 바꿔도 둘 중 한 단언이 깨진다."""
        with opened():
            world = ready()
            load(world.blogs, blogs.FakeBlogsProvider("normal", site_address=self.ADDRESS))          # 저장소 연결에서 만든 주소 제안이 있는 읽기 — 새 GitHub 폼이 열릴 때 한 번 미리 채운다
            github = start_new(world.blogs, "github")
            self.assertEqual(world.blogs.seeded_ref, {github: self.ADDRESS}, "앱이 미리 채운 주소는 '앱이 넣은 주소' 로 기억한다")
            self.assertEqual(world.blogs.values(github)["blog_ref"], self.ADDRESS)
            self.assertEqual(self.counted(world), (False, False, False), "앱이 미리 채운 주소는 사용자가 친 입력이 아니다 — 열어 둔 것만으로는 묻지 않는다")
            self.assertTrue(world.blogs.select(KO))
            world.press(KO)
            self.assertTrue(world.importer.pick(KO, 0, world.blogs, world.blogger))
            self.assertEqual(world.blogs.seeded_ref, {github: self.ADDRESS}, "칩이 채운 번호는 '앱이 넣은 주소' 가 아니다 — 기억은 주소 제안 하나뿐이다")
            self.assertEqual(self.counted(world), (True, True, True), "미리 채운 주소 옆에서도 칩이 채운 번호는 센다")
            self.assertTrue(world.blogs.select(github))
            self.assertEqual(self.counted(world), (True, False, True), "앱 닫기 확인은 카드 모두를 세고 눈앞 폼 확인은 폼 하나만 센다 — 눈앞이 미리 채운 주소의 폼이면 그 폼에는 사용자가 친 입력이 없다")


class FormViewTest(unittest.TestCase):
    def test_the_box_rides_in_the_blogger_form_only(self):
        with opened():
            world = ready()
            world.press(EN)
            start_new(world.blogs, "blogger")
            form = world.blogs.view()["form"]
            self.assertEqual(form["import"], world.view(EN))
            self.assertTrue(form["import"]["visible"])
            world.blogs.revert()
            for kind in ("github",):
                start_new(world.blogs, kind)
                self.assertEqual(world.blogs.view()["form"]["import"], {"visible": False})
                world.blogs.revert()
            self.assertTrue(world.blogs.select("naver_a"))
            self.assertEqual(world.blogs.view()["form"]["import"], {"visible": False})

    def test_without_the_wire_there_is_no_box(self):
        with opened():
            world = ready()
            world.blogs.import_view = None
            start_new(world.blogs, "blogger")
            self.assertEqual(world.blogs.view()["form"]["import"], {"visible": False})

    def test_with_the_switch_closed_the_form_has_no_box(self):
        with opened(CLOSED):
            world = World()
            start_new(world.blogs, "blogger")
            self.assertEqual(world.blogs.view()["form"]["import"], {"visible": False})


class WordingTest(unittest.TestCase):
    KEYS = sorted(key for key in T if key.startswith("bgi_"))

    def test_the_box_has_its_texts_and_none_of_them_promises_a_result(self):
        self.assertEqual(len(self.KEYS), 25)
        for key in self.KEYS:
            with self.subTest(key=key):
                self.assertFalse([word for word in FORBIDDEN if word in T[key]], f"{key}: 결과를 약속하는 낱말")
                self.assertNotIn("PIPELINE", T[key])
                self.assertFalse(any(token in T[key] for token in ("Traceback", "Error", "None", "{}", "{{")), key)

    def test_the_save_button_is_named_as_the_real_one(self):
        quoted = f"‘{T['blogs_save']}’"
        for key in ("bgi_desc", "bgi_chosen_save"):
            self.assertIn(quoted, T[key], key)

    def test_the_failure_sentences_say_nothing_changed_and_carry_no_values(self):
        for key in ("bgi_fail_denied", "bgi_fail_not_found", "bgi_fail_server", "bgi_fail_other"):
            self.assertIn("아무것도 바뀌지 않았어요", T[key], key)
            self.assertNotIn("{", T[key], key)

    def test_the_placeholders_are_exactly_the_ones_the_view_fills(self):
        self.assertEqual(T["bgi_found"].format(n=3), "블로그 3개를 찾았어요. 쓸 블로그를 눌러 주세요.")
        self.assertEqual(T["bgi_found_more"].format(n=50), "블로그를 50개까지만 보여 드려요. 더 있는 블로그는 번호를 직접 적어 주세요.")
        self.assertEqual(T["bgi_chip_a11y"].format(name="가", blog_id="1"), "가 (번호 1) 고르기")

    def test_the_limit_in_the_sentence_is_the_service_limit(self):
        from chanceblog_desktop.publish import blogger_blogs as api
        self.assertEqual(blog_import.MAX_CHIPS, api.MAX_BLOGS)
        self.assertIn(str(api.MAX_BLOGS), T["bgi_found_more"].format(n=blog_import.MAX_CHIPS))
        self.assertEqual(bf.BLOGGER_NUMBER.pattern, "[0-9]{1,25}")


class SourceTest(unittest.TestCase):
    SOURCE = (CORE / "blog_import.py").read_text(encoding="utf-8")
    TREE = ast.parse(SOURCE)

    def test_the_pure_layer_imports_no_service_switch_reader_or_connection_tool(self):
        parts = set()
        for node in ast.walk(self.TREE):
            if isinstance(node, ast.Import):
                parts |= {piece for alias in node.names for piece in alias.name.split(".")}
            elif isinstance(node, ast.ImportFrom):
                parts |= set((node.module or "").split(".")) | {alias.name for alias in node.names}
        adapters = {path.stem for path in UI_DIR.glob("*.py") if path.stem != "__init__"}        # `ui/` 바로 아래 모듈들 — 어댑터(`blogger_adapter`·`adapters` …)와 실행 틀. 서비스를 부르는 쪽이라 코어가 가져오면 층이 뒤집힌다(검증 S P91: 금지 집합에 어댑터 이름이 없어 코어가 어댑터를 가져와도 지나갔다)
        self.assertTrue({"adapters", "blogger_adapter", "keys_adapter", "launcher"} <= adapters, adapters)  # 빈 목록으로 시험이 빈 껍데기가 되지 않게
        self.assertFalse(parts & ({"service", "capabilities", "net", "publish", "socket", "subprocess", "urllib", "http", "ssl", "webbrowser", "PySide6", "time", "threading", "pathlib", "os"} | adapters), parts)

    def test_the_only_provider_call_is_inside_the_job_handed_to_the_runner(self):
        calls = [node for node in ast.walk(self.TREE) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "provider"]
        self.assertEqual([node.func.attr for node in calls], ["list_blogs"])
        starts = [node for node in ast.walk(self.TREE) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "start" and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "runner"]
        self.assertEqual(len(starts), 1)
        lambdas = [node for node in ast.walk(starts[0]) if isinstance(node, ast.Lambda)]
        self.assertTrue(any(call in list(ast.walk(item)) for item in lambdas for call in calls), "호출은 일감(람다) 안에서만 일어난다")
        self.assertEqual(self.SOURCE.count("self.provider"), 2, "공급자는 만들 때 받고 일감 안에서 한 번만 쓴다")

    def test_the_request_has_the_slot_only_and_the_work_is_called_with_progress_and_cancelled(self):
        work = [node for node in ast.walk(self.TREE) if isinstance(node, ast.Lambda)]
        self.assertEqual([arg.arg for arg in work[0].args.args], ["progress", "cancelled"])
        self.assertEqual([field for field in blogger.ListBlogsRequest.__dataclass_fields__], ["slot"])

    def test_no_write_call_no_timer_no_builtin_io(self):
        names = {node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id for node in ast.walk(self.TREE) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))}
        self.assertFalse(names & {"save_blog", "save_slot", "write", "write_text", "open", "print", "exec", "eval", "sleep", "save_draft", "login", "check_blog", "disconnect", "start_save"}, names)
        self.assertFalse([node for node in ast.walk(self.TREE) if isinstance(node, ast.While)])

    def test_the_controller_never_edits_the_form_itself(self):
        self.assertNotIn(".edit(", self.SOURCE)
        self.assertIn("apply_import_choice", self.SOURCE)


class QtSourceTest(unittest.TestCase):
    """새 Qt 파일 둘 — 상자(`ui/qt/blog_import.py`)와 앱 틀 쪽 동작(`ui/qt/blog_import_actions.py`) — 은 서비스·네트워크·파일을 직접 쓰지 않는다(검증 S P84: 코어의 `SourceTest` 같은 소스 시험이 이 두 파일에는 없어 Qt 파일이 서비스를 직접 가져와도 지나갔다).
    코어의 `SourceTest` 와 같은 길로 소스를 구문 트리로 읽어 못박는다 — Qt 를 가져오지 않고 파일만 읽으니 CI 에서도 돈다(진짜 Qt 시험은 CI 가 건너뛴다). 값은 코어(앱 상태·뷰모델)를 통해서만 오고, 어댑터는 앱을 띄울 때 코어에 이어 주는 쪽이라 이 두 파일은 어댑터도 모른다."""
    NAMES = ("blog_import.py", "blog_import_actions.py")
    QT_MODULES = ("PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets")                                           # 이 층이 가져올 수 있는 PySide6 는 이 셋뿐이다(검증 S T2 — 접속 쪽 모듈 QtNetwork·QtWebSockets 로 돌아가는 길을 막는다)
    KNOWN = {"blog_import.py": (0, "PySide6.QtWidgets"), "blog_import_actions.py": (2, "core.app_state")}          # 읽은 가져오기에 반드시 들어 있는 것 하나씩 — 훑기가 빈 껍데기가 아니라는 증거
    CALLS = {"open", "read_text", "read_bytes", "write_text", "write_bytes", "unlink", "mkdir", "rmdir", "rename", "iterdir", "scandir", "listdir", "rglob", "startfile", "QFile", "QFileDialog", "QDir", "QSaveFile", "QTemporaryFile", "QStandardPaths", "QSettings",
             "system", "popen", "Popen", "socket", "create_connection", "urlopen", "urlretrieve", "getaddrinfo", "QProcess", "QTcpSocket", "QUdpSocket", "QNetworkAccessManager", "QDesktopServices", "openUrl", "eval", "exec", "__import__"}

    @classmethod
    def setUpClass(cls):
        cls.TREES = {name: ast.parse((QT_DIR / name).read_text(encoding="utf-8")) for name in cls.NAMES}

    def imports(self, tree):
        """(점 개수, 모듈, 가져온 이름들) — 함수 안의 가져오기도 센다."""
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found += [(0, alias.name, ()) for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                found.append((node.level, node.module or "", tuple(alias.name for alias in node.names)))
        return found

    def test_the_two_qt_files_import_only_the_gui_toolkit_the_screen_core_and_their_qt_siblings(self):
        for name, tree in self.TREES.items():
            found = self.imports(tree)
            self.assertIn(self.KNOWN[name], [(level, module) for level, module, _names in found], f"{name}: 가져오기를 실제로 읽었다(빈 껍데기가 아니다)")
            for level, module, names in found:
                top = module.split(".")[0]
                allowed = {0: top in ("__future__", "PySide6"), 1: True, 2: top == "core"}.get(level, False)       # 점 하나 = 같은 `ui/qt` 의 형제, 점 둘 = `ui` 아래에서는 `core` 만, 점 셋 이상 = `ui` 밖(서비스·네트워크·발행·보안 …), 점 없음 = PySide6 뿐
                self.assertTrue(allowed, f"{name}: '{'.' * level}{module}' 가져오기({', '.join(names)})는 이 층에서 허용되지 않는다 — 허용: PySide6·같은 qt 폴더의 형제·`..core` 뿐")
                if level == 0 and top == "PySide6":
                    self.assertIn(module, self.QT_MODULES, f"{name}: '{module}' 가져오기는 허용되지 않는다 — 이 층의 PySide6 는 QtCore·QtGui·QtWidgets 뿐이다")
                self.assertEqual(sorted(set(names) & self.CALLS), [], f"{name}: '{module}' 에서 파일·네트워크·프로세스 도구 이름을 가져온다")

    def test_the_two_qt_files_call_no_file_network_or_process_tool(self):
        for name, tree in self.TREES.items():
            names = [part.attr if isinstance(part, ast.Attribute) else part.id                                         # 호출의 점으로 이어진 이름 모두 — `QFileDialog.getOpenFileName(...)` 은 `getOpenFileName` 만이 아니라 `QFileDialog` 도 센다(검증 S T2: 마지막 이름만 보면 클래스 이름으로 부르는 정적 호출이 지나갔다)
                     for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))
                     for part in ast.walk(node.func) if isinstance(part, (ast.Attribute, ast.Name))]
            self.assertGreaterEqual(len(names), 10, f"{name}: 호출을 실제로 읽었다(빈 껍데기가 아니다)")
            self.assertEqual(sorted(set(names) & self.CALLS), [], f"{name}: 파일·네트워크·프로세스 도구를 부른다 — 이 두 파일은 값을 코어를 통해서만 받는다")

    def test_every_qt_file_named_for_the_box_is_read_by_these_rules(self):
        self.assertEqual(sorted(path.name for path in QT_DIR.glob("blog_import*.py")), sorted(self.NAMES), "상자에 새 Qt 파일을 더하면 이 시험의 목록에도 더한다 — 목록에 없는 파일은 위 두 규칙이 읽지 않는다")


class DocsFactTest(unittest.TestCase):
    """문서가 말하는 숫자·낱말이 소스·시험과 같다(INPUTS-2 B 고침 1회 — 검증 S·Q 가 짚은 문서 사실 D1·D2) — 시험 수를 센 결정 행·한도·화면 모습·문장·서비스 함수 수·보안 문서의 읽기 설명이 실제와 어긋나는 일을 막는다.
    `test_key_file.DocsFactTest` 와 같은 길이다: 소스를 바꾸고 문서를 두거나 문서만 바꾸면 이 시험이 빨개진다."""

    def line(self, name, start):
        found = [line for line in (ROOT / "docs" / name).read_text(encoding="utf-8").splitlines() if line.startswith(start)]
        self.assertEqual(len(found), 1, f"{name}: '{start[:24]}' 로 시작하는 줄은 하나뿐이다")
        return found[0]

    def decision(self, number):
        return self.line("DECISIONS.md", f"| {number} |")

    def count_tests(self, name):
        tree = ast.parse((HERE / f"{name}.py").read_text(encoding="utf-8"))
        return sum(1 for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"))

    def test_the_test_counts_the_decision_rows_give_are_the_real_counts(self):
        """D-1129 ⑧ 이 파일마다 적은 시험 수(21 이라 적었는데 실제는 23 이던 틈)와 D-1128 ⑥ 의 순수 시험 수 — 시험을 더하거나 빼면 결정 행의 수도 같은 커밋에서 고친다."""
        names = ("test_blog_import", "test_ui_blog_import_adapter", "test_ui_blogs_prefill", "test_ui_qt_key_file", "test_ui_qt_blog_import")
        given = re.findall(r"`tests/(test_[a-z0-9_]+)\.py` (\d+)(?=[·)])", self.decision("D-1129"))
        self.assertEqual(given, [(name, str(self.count_tests(name))) for name in names], "결정 D-1129 ⑧ 의 시험 수는 파일마다 하나이고 실제 시험 수와 같다")
        self.assertEqual(re.findall(r"`tests/test_ui_blogs_prefill\.py`\(순수 (\d+)개", self.decision("D-1128")), [str(self.count_tests("test_ui_blogs_prefill"))], "결정 D-1128 ⑥ 의 순수 시험 수")

    def test_the_limits_the_docs_give_are_the_constants_in_the_source(self):
        """칩 50개·칩 이름 24자·툴팁과 접근 이름 80자(화면 층)와 서비스가 보이는 이름 80자·블로그 50개(서비스 층) — 문서마다 한 번씩 적힌 숫자가 상수와 같다."""
        from chanceblog_desktop.publish import blogger_blogs as api
        chips, name, tip = str(blog_import.MAX_CHIPS), str(blog_import.NAME_SHOWN), str(blog_import.FULL_SHOWN)
        self.assertEqual(re.findall(r"칩은 (\d+)개까지이며\(서비스 한도와 같은 상수", self.decision("D-1129")), [chips])
        self.assertEqual(re.findall(r"\(칩 (\d+)자·툴팁과 접근 이름 (\d+)자\)", self.decision("D-1129")), [(name, tip)])
        inputs = (ROOT / "docs" / "UI_INPUTS.md").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\(칩 (\d+)자·툴팁 (\d+)자\) 칩은 (\d+)개까지이며", inputs), [(name, tip, chips)])
        self.assertEqual(re.findall(r"걷어 내 (\d+)자까지만 보이며, 블로그는 (\d+)개까지만 보이고", inputs), [(str(api.MAX_SHOWN_NAME), str(api.MAX_BLOGS))], "4-3절(서비스 층)의 숫자")
        self.assertEqual(re.findall(r"칩 목록\((\d+)개까지이고", self.line("UI_STATES.md", "**Blogger 블로그 폼의 `내 블로그 가져오기` 상자")), [chips])
        self.assertEqual(re.findall(r"블로그가 (\d+)개를 넘으면 앞의 (\d+)개 안에서만 고를 수 있다", self.decision("D-1129")), [(chips, chips)], "결정 행의 '50개를 넘으면 앞의 50개 안에서만' (검증 Q 의 문서 숫자 변이 QD02 가 지나가던 곳)")
        self.assertEqual(re.findall(r"블로그가 (\d+)개를 넘으면 앞의 (\d+)개 안에서만 고를 수 있다", inputs), [(chips, chips)], "4-3절의 '50개를 넘으면 앞의 50개 안에서만'")
        self.assertEqual(re.findall(r"③ 블로그가 (\d+)개를 넘으면 앞의 (\d+)개 안에서만 고를 수 있다\(`more`\)", self.decision("D-1126")), [(str(api.MAX_BLOGS), str(api.MAX_BLOGS))], "서비스 쪽 결정 행(D-1126 ③)도 같은 한도를 적는다")
        self.assertEqual(re.findall(r"\((\d+)자 이하의 키 모양 이름은", self.decision("D-1129")), [str(bf.SPEC["display_name"].limit)], "이름 칸의 한도(30자) — 길이 규칙만으로는 안 걸러지는 짧은 키 모양 이름의 기준")
        self.assertEqual((blog_import.MAX_CHIPS, blog_import.NAME_SHOWN, blog_import.FULL_SHOWN), (api.MAX_BLOGS, 24, api.MAX_SHOWN_NAME))
        self.assertEqual((api.MAX_BLOGS, bf.SPEC["display_name"].limit), (50, 30), "문서의 숫자를 상수와 견주는 위 줄들이 상수 둘 다 글자 그대로의 값(50·30)에 걸려 있다")

    def test_the_looks_and_the_sentences_the_state_doc_names_are_the_ones_in_the_source(self):
        """화면 상태 문서의 '모습은 다섯' 과 다섯 모습의 이름, 따옴표·백틱으로 옮겨 적은 문장이 소스의 모습 상수·문구 표와 같다."""
        row = self.line("UI_STATES.md", "**Blogger 블로그 폼의 `내 블로그 가져오기` 상자")
        looks = {blog_import.HIDDEN, blog_import.LOGIN, blog_import.STORE, blog_import.BLOCKED, blog_import.READY}
        self.assertEqual(len(looks), 5)
        self.assertIn("모습은 다섯이다", row)
        labels = ("① **없음**", "② **로그인 전**", "③ **키 보관소를 열 수 없음**", "④ **단추는 있지만 꺼짐**", "⑤ **단추 켜짐**")
        self.assertEqual([row.index(label) for label in labels], sorted(row.index(label) for label in labels), "다섯 모습은 번호 차례대로 적혀 있다")
        quoted = ("`" + T["bgi_login_needed"].split(" 내 블로그")[0] + " …`", f"`{T['bgi_working']}`", f"`{T['bgi_button_again']}`", f"`{T['blogs_save']}`", f"‘{T['bgi_none'].split('.')[0]}’", "‘…" + T["bgi_found_more"].split("{n}")[1].split(".")[0] + "’")
        for sentence in quoted:
            self.assertIn(sentence, row, "상태 문서가 옮겨 적은 문장이 소스의 문구 표와 같다")
        self.assertIn(f"‘{T['bgi_chosen_name_kept'].rstrip('.')}’", self.decision("D-1129"), "결정 행이 옮겨 적은 '직접 적은 그대로' 문장")
        self.assertIn(f"‘{T['bgi_chosen_name'].rstrip('.')}’", self.decision("D-1129"), "결정 행이 옮겨 적은 '이름도 함께 채웠어요' 문장(이름 칸을 지우고 같은 칩을 다시 눌렀을 때 바뀌는 줄)")

    def test_the_service_function_count_the_docs_give_is_the_adapters(self):
        """어댑터가 부르는 서비스 함수의 수 — 결정 D-1127 ③·D-1129 ②가 '열에서 열하나', D-1176이 '열하나에서 열둘'이라 적었다. 시험이 못박은 허용 목록(`USES`)의 수와 같다."""
        import test_ui_blogger_adapter_surface as surface
        word = {10: "열", 11: "열하나", 12: "열둘"}[len(surface.USES)]
        self.assertEqual(word, "열둘")
        self.assertIn("열에서 열하나로 늘었", self.decision("D-1127"))
        self.assertIn("열에서 열하나로 늘었", self.decision("D-1129"))
        self.assertIn(f"열하나에서 {word}로 늘었", self.decision("D-1176"))
        self.assertIn(f"정확히 {word}**", self.line("SECURITY.md", "- **서비스로 가는 문은 한 곳"))

    def test_the_security_doc_names_the_one_connection_the_box_makes_and_when(self):
        """보안 문서 한 줄(꺼진 판은 호출 0)이 '읽기는 파일만 읽는다' 로만 끝나면 단추를 누를 때 구글에 묻는 목록 읽기와 어긋난다(D2) — 예외 하나와 그 조건을 같은 줄이 말한다."""
        row = self.line("SECURITY.md", "- **꺼진 판은 호출 0**")
        self.assertIn("화면이 여는 읽기는 파일만 읽는다", row)
        for part in ("‘내 블로그 가져오기’(INPUTS-2 B, 결정 D-1129)의 목록 읽기 하나뿐", "읽기 전용 접속", "접속이 0건", "누를 때만 한 번"):
            self.assertIn(part, row)


if __name__ == "__main__":
    unittest.main()
