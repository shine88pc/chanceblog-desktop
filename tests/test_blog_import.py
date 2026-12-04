"""블로그 관리의 '내 블로그 가져오기' 상자(INPUTS-2 B, 운영자 확인 073 ①, 결정 D-1129)의 순수 시험(PySide6·서비스 없이 돈다 — CI 와 같은 조건).

지키는 것:
  1) **가짜 단추가 없다** — 로그인 스위치가 닫혀 있으면(꺼진 판) 상자도 호출도 0이고, 연결 상태를 아직 못 읽었으면 상자가 없고, 로그인 전·키 보관소 문제에는 단추 없이 이유 한 줄뿐이다. 단추는 로그인한 Blogger 슬롯에만 있다.
  2) **누를 때만, 읽기 하나** — 화면을 그리거나 고르거나 쓰는 것만으로는 공급자를 부르지 않고, 단추 한 번은 작업 스레드의 `list_blogs` 한 번이며 도는 동안·복원 중에는 다시 시작하지 않는다.
  3) 결과는 그 슬롯에만, 연결 쓰기(로그인·확인·끊기)가 있기 전까지만 보인다. 번호가 규칙에 맞는 블로그만 50개까지, 이름은 가린 뒤 줄여 칩에 그린다. 실패는 쉬운 고정 문장이고 서버가 보낸 글이 없다.
  4) **고르면 칸을 채울 뿐 저장하지 않는다** — 번호는 늘 채우고, 이름은 비었거나 앱이 넣어 둔 제안일 때만(사용자가 쓴 이름은 덮어쓰지 않는다). 칸 규칙을 지나지 못하는 이름은 채우지 않는다. 저장은 사용자가 '저장' 을 눌러야 한다.
  5) 소스 규칙 — 순수 층은 서비스·스위치 읽는 모듈·접속 도구를 가져오지 않고, 공급자 호출은 작업 스레드로 넘기는 일감 안의 한 곳뿐이다.
실제 계정·블로그 이름은 이 시험에 없다(가짜 예시 이름뿐이다).
"""
import ast
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
from test_ui_blogs_core import SAFE, drive, load, start_new  # noqa: E402,I001

from chanceblog_desktop.ui.core import blog_form as bf, blog_import, blogger, blogger_fake, blogger_view, blogs, blogs_view, jobs, open_state, posts_view  # noqa: E402
from chanceblog_desktop.ui.core.text import FORBIDDEN, T  # noqa: E402

CORE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core"
EN, KO = "blogger_en", "blogger_ko"
LOGIN_OPEN = open_state.OpenState(blogger_input=True, blogger_login=True)
CLOSED = open_state.OpenState()
CANARY_NAME = "CANARY_" + "BLOG_" + "NAME_" + "zyxwvu"


def opened(state=LOGIN_OPEN):
    """`open_state.read_open_state` 를 임시로 바꿔 스위치 조합을 만든다(스위치 상수는 건드리지 않는다)."""
    return mock.patch.object(open_state, "read_open_state", return_value=state)


class World:
    """화면 한 벌 — 가짜 Blogger 공급자·진짜 `JobRunner`·연결 컨트롤러·상자 컨트롤러·블로그 관리 컨트롤러(예시 자료: 네이버 둘·Blogger 한글이 등록됐고 Blogger 영문이 비어 있다)."""

    def __init__(self, *, logged_in=(EN, KO), entries=blogger.SLOTS):
        self.provider = blogger_fake.FakeBloggerProvider(logged_in=logged_in, entries=entries)
        self.runner = jobs.JobRunner()
        self.blogger = blogger_view.BloggerController(self.provider, self.runner)
        self.importer = blog_import.BlogImportController(self.provider, self.runner)
        self.blogs_provider = blogs.FakeBlogsProvider("normal")
        self.blogs = blogs_view.BlogsController(self.blogs_provider, self.runner)
        self.blogs.import_view = lambda slot, ref=None: self.importer.view(slot, self.blogger, ref)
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
            self.assertEqual(world.field_value if False else self.field(world, "display_name")["value"], bf.suggest_alias(EN))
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
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertEqual((world.importer.chosen[EN], self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), first)
            self.assertEqual(world.importer.chosen[EN][1], "filled")
            world.blogs.edit("blog_ref", "999")                                          # 번호를 고친 뒤에 같은 칩을 다시 누르면 번호를 다시 채운다
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertEqual(self.field(world, "blog_ref")["value"], "1234567890")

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
            for label, name in (("too long", "가" * 31), ("markup", "<b>굵게</b>"), ("key shaped", "sk-" + "c" * 30), ("only spaces", "   ")):
                with self.subTest(label):
                    world = ready()
                    world.provider.blogs[EN] = (("555", name),)
                    world.press(EN)
                    start_new(world.blogs, "blogger")
                    self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
                    self.assertEqual((self.field(world, "blog_ref")["value"], self.field(world, "display_name")["value"]), ("555", bf.suggest_alias(EN)))
                    self.assertEqual(world.importer.chosen[EN], ("555", "number"))
                    self.assertEqual(world.view(EN)["line"], {"tone": "ok", "text": chosen_line()})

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
            start_new(world.blogs, "naver") if world.blogs.kind_free("naver") else None
            self.assertTrue(world.blogs.select("naver_a"))
            self.assertIsNone(blogs_.apply_import_choice("naver_a", "123", "예시"), "네이버 블로그 폼에는 채우지 않는다")
            self.assertTrue(world.blogs.select("github_pages") or True)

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

    def test_pick_refuses_a_number_out_of_range_and_a_missing_list(self):
        with opened():
            world = self.new_form()
            for index in (-1, 2, 99, "0", None, True, 1.0):
                with self.subTest(index=index):
                    self.assertFalse(world.importer.pick(EN, index, world.blogs, world.blogger))
            self.assertFalse(world.importer.pick(KO, 0, world.blogs, world.blogger), "그 슬롯의 목록이 없다")
            self.assertEqual(self.field(world, "blog_ref")["value"], "")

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
        self.assertFalse(parts & {"service", "capabilities", "net", "publish", "socket", "subprocess", "urllib", "http", "ssl", "webbrowser", "PySide6", "time", "threading", "pathlib", "os"}, parts)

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


if __name__ == "__main__":
    unittest.main()
