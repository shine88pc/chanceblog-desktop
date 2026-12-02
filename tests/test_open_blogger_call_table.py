"""켜기 묶음(OPEN C1, 결정 D-950에서 D-952)의 **Blogger 켠 판 호출 표** — 스위치 조합 16가지(외부 쓰기·입력·로그인·초안 쓰기) × 사용자 동작 열 가지 → 화면이 공급자(서비스)를 정확히 어디서 몇 번 부르는가.
(Pages 쪽 표는 `test_open_call_table.py` 다 — 같은 틀이다.)

진짜 `read_open_state()`(상수 아홉을 `capability_support.only_open` 으로 패치한 합성 판)를 읽는 컨트롤러에 호출을 기록하는 가짜 공급자를 꽂고, 동작마다 필요한 상태를 **직접 만든다**(확인창을 보였다는 표식이 남아 있어도, 닫힌 판이면 서비스를 부르지 않아야 한다 — 방어 한 겹 더):
  1) 로그인 스위치(`blogger_login` = `NET_BLOGGER_OAUTH`)에 기대는 동작(화면 열기·글 읽기·로그인·연결 확인 둘·연결 끊기·검토 시작)은 열렸을 때만 공급자를 정확히 한 번 부르고 닫혔으면 0 번이다.
  2) 초안 저장(`blogger_draft` = 외부 쓰기 ∧ 로그인 ∧ 초안 쓰기)은 셋이 모두 켜진 조합에서만 공급자를 부른다. 하나라도 빠지면 `bg_save_off` 로 거절하고 0 번이다.
  3) 승인·승인 취소는 이 PC 안의 기록만 바꾸는 길이라(접속 0) 스위치를 읽지 않는다 — 카드가 보일 때(로그인 열림)만 화면에 닿고, 컨트롤러에 상태를 억지로 만들어 주면 닫힌 판에서도 한 번 부른다는 사실을 표로 못박는다.
  4) 화면을 그리는 일(연결 구역·글 카드)은 어느 조합에서도 공급자를 한 번도 부르지 않고, 글 카드는 로그인이 닫히면 없다(`None`), 초안 저장 단추는 `blogger_draft` 가 열려야 보인다.
  5) 입력 스위치(`BLOGGER_OAUTH_INPUT`)는 키 입력 칸만 연다 — 입력만 켜진 판에서 로그인 길은 닫힌 채다.
Qt 없이 돈다.
"""
import itertools
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.service import connections  # noqa: E402
from chanceblog_desktop.ui.core import blogger, blogger_view  # noqa: E402
from chanceblog_desktop.ui.core.blogger_fake import FakeBloggerProvider  # noqa: E402
from chanceblog_desktop.ui.core.jobs import Job, JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

BLOGGER_SWITCHES = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")
EN = "blogger_en"
REVISION = 3
NOP = lambda *args: None  # noqa: E731
NEVER = lambda: False  # noqa: E731


def make(status):
    """연결된 영문 칸 + 그 칸의 글 한 편(`status`)을 읽어 둔 컨트롤러 — 읽는 데 쓴 호출은 지우고 시작한다."""
    provider = FakeBloggerProvider(connected=(EN,))
    controller = blogger_view.BloggerController(provider, JobRunner())
    controller.open_url = lambda url: True
    controller.apply_loaded(provider.load_state(NOP, NEVER))
    project = provider.add_post(revision=REVISION)
    provider.set_slot_status(project, EN, status)
    controller.apply_post(provider.load_post_state(project, NOP, NEVER))
    controller.select_slot(EN)
    provider.calls.clear()
    return provider, controller, project


def finish(started):
    """`(상태, 내용)` 또는 작업만(또는 None)을 돌려주는 시작 함수의 결과 → 상태. 작업이 있으면 끝날 때까지 기다린다."""
    if isinstance(started, tuple):
        status, job = started
    else:
        status, job = ("started" if started is not None else "none"), started
    if isinstance(job, Job):                                        # 둘째 값이 이유 열쇠(글)일 때도 있다
        job.join(10)
    return status


def called(provider):
    return [call[0] for call in provider.calls]


def act_open(provider, controller, project):
    controller.requested = False
    return controller.start_load_state()


def act_load_post(provider, controller, project):
    controller.post_requested = None
    return controller.start_load_post(project, REVISION)


def act_login(provider, controller, project):
    controller.login_asked = EN                                     # 설명 상자를 보였다는 표식이 남아 있어도
    return controller.start_login(EN)


def act_check(provider, controller, project):
    return controller.start_check(EN)


def act_check_confirm(provider, controller, project):
    controller.check_info = blogger.BlogInfo(EN, "1234567890", "이름", "주소", False)
    controller.check_asked = (EN, "1234567890")                     # 확인창을 보였다는 표식이 남아 있어도
    return controller.start_check_confirm()


def act_disconnect(provider, controller, project):
    controller.disconnect_asked = ("first", EN)
    return controller.start_disconnect(EN)


def act_review(provider, controller, project):
    return controller.start_review("")


def act_approve(provider, controller, project):
    controller.approve_asked = (project, EN, REVISION)
    return controller.start_approve()


def act_revoke(provider, controller, project):
    return controller.start_revoke()


def act_save(provider, controller, project):
    controller.save_asked = (project, EN, REVISION)
    return controller.start_save()


# (동작, 필요한 열림 — `login`·`draft`·None(스위치를 읽지 않음), 그 동작을 시작하는 글 칸의 상태, 부르는 공급자 메서드, 시작 함수)
ACTIONS = (("화면 열기(연결 상태 읽기)", "login", st.NOT_STARTED, "load_state", act_open), ("글 카드 읽기", "login", st.NOT_STARTED, "load_post_state", act_load_post),
           ("로그인(표식이 있어도)", "login", st.NOT_STARTED, "login", act_login), ("연결 확인 첫 읽기", "login", st.NOT_STARTED, "check_blog", act_check),
           ("연결 확인 둘째 읽기(표식이 있어도)", "login", st.NOT_STARTED, "check_blog", act_check_confirm), ("연결 끊기(표식이 있어도)", "login", st.NOT_STARTED, "disconnect", act_disconnect),
           ("검토 시작", "login", st.NOT_STARTED, "review", act_review), ("승인(표식이 있어도 — 이 PC 안의 기록)", None, st.REVIEW_REQUIRED, "approve", act_approve),
           ("승인 취소(이 PC 안의 기록)", None, st.APPROVED, "revoke", act_revoke), ("초안 저장(표식이 있어도)", "draft", st.APPROVED, "save_draft", act_save))


def expected_open(bits):
    """코드와 따로 적은 진리표 — 로그인 = `NET_BLOGGER_OAUTH`, 초안 = 외부 쓰기 ∧ 로그인 ∧ 초안 쓰기, 입력 = `BLOGGER_OAUTH_INPUT`."""
    external, entry, login, draft = bits
    return {"login": login, "draft": external and login and draft, "input": entry}


def names_of(bits):
    return [name for name, bit in zip(BLOGGER_SWITCHES, bits) if bit]


class BloggerCallTableTest(unittest.TestCase):
    def test_every_user_action_calls_the_service_exactly_once_when_its_switch_is_open_and_never_when_it_is_closed(self):
        ran = 0
        for bits in itertools.product((False, True), repeat=4):
            opened = expected_open(bits)
            for label, need, status, method, action in ACTIONS:
                with self.subTest(open=names_of(bits), action=label), cs.only_open(*names_of(bits)):
                    provider, controller, project = make(status)
                    self.assertEqual({"login": controller.opens().blogger_login, "draft": controller.opens().blogger_draft, "input": controller.opens().blogger_input}, opened)
                    result = finish(action(provider, controller, project))
                    if need is None or opened[need]:
                        self.assertEqual((result, called(provider)), ("started", [method]), f"{label}: 열린 판(또는 스위치를 읽지 않는 동작)은 정확히 한 번")
                    else:
                        self.assertIn(result, ("off", "refused", "none"), f"{label}: 닫힌 판은 시작하지 않는다 — {result}")
                        self.assertEqual(called(provider), [], f"{label}: 닫힌 판은 공급자를 부르지 않는다")
                    ran += 1
        self.assertEqual(ran, 16 * len(ACTIONS))

    def test_a_save_that_is_refused_for_the_closed_draft_switch_says_the_fixed_closed_reason(self):
        """로그인까지만 열린 조합(외부 쓰기만 빠졌거나 초안 스위치만 빠진 것 포함)에서 저장은 '이 버전은 초안 저장이 꺼져 있어요' 계열의 고정 이유로 거절한다."""
        for bits in itertools.product((False, True), repeat=4):
            opened = expected_open(bits)
            if not opened["login"] or opened["draft"]:
                continue
            with self.subTest(open=names_of(bits)), cs.only_open(*names_of(bits)):
                provider, controller, project = make(st.APPROVED)
                controller.save_asked = (project, EN, REVISION)
                self.assertEqual(controller.start_save(), ("refused", "bg_save_off"))
                self.assertIsNone(controller.save_dialog(), "초안 저장이 닫힌 판은 확인창도 없다")
                self.assertEqual(called(provider), [])
                card = controller.post_card_view(project, REVISION)
                self.assertFalse(card["panel"]["save"]["visible"], "단추가 보이지 않는다")
                self.assertEqual(card["panel"]["save_off"], T["bg_save_off"], "대신 꺼짐 안내 한 줄이 있다")

    def test_drawing_never_calls_the_service_in_any_combination_and_the_card_and_buttons_follow_the_open_switches(self):
        for bits in itertools.product((False, True), repeat=4):
            opened = expected_open(bits)
            with self.subTest(open=names_of(bits)), cs.only_open(*names_of(bits)):
                provider, controller, project = make(st.APPROVED)
                section = controller.connection_view()
                card = controller.post_card_view(project, REVISION)
                self.assertEqual(called(provider), [], "그리기만으로는 공급자를 부르지 않는다")
                if opened["login"]:
                    self.assertTrue(section["visible"])
                    self.assertEqual(section["state"], "normal")
                    self.assertIsNotNone(card)
                    self.assertIs(card["panel"]["save"]["visible"], opened["draft"])
                else:
                    self.assertEqual((section["state"], section["slots"], section["visible"]), ("off", [], opened["input"]), "로그인이 닫히면 구역은 꺼짐 한 줄이고 입력 스위치가 열려 있을 때만 구역이 보인다")
                    self.assertEqual(section["off"], T["bg_off_login"])
                    self.assertIsNone(card, "로그인이 닫히면 글 카드가 없다")
                for slot in section["slots"]:
                    for name in ("login", "check", "disconnect"):
                        self.assertIn("enabled", slot[name])

    def test_the_input_switch_alone_opens_the_key_entry_and_leaves_the_login_path_closed(self):
        spec = connections.PURPOSES["blogger"]
        for bits in itertools.product((False, True), repeat=4):
            opened = expected_open(bits)
            with self.subTest(open=names_of(bits)), cs.only_open(*names_of(bits)):
                self.assertIs(connections.accepts_input(spec), opened["input"], "키 입력 칸은 입력 스위치 하나가 연다")
        with cs.only_open("BLOGGER_OAUTH_INPUT"):
            provider, controller, project = make(st.NOT_STARTED)
            for action in (act_open, act_load_post, act_login, act_check, act_check_confirm, act_disconnect, act_review):
                self.assertIn(finish(action(provider, controller, project)), ("off", "none"))
            self.assertEqual(called(provider), [], "입력만 켜진 판은 키를 받을 뿐 로그인 길의 어느 동작도 공급자를 부르지 않는다")

    def test_the_shipped_row_of_the_table_comes_from_the_stage_table(self):
        """출하 모양(합성 판 없이 진짜 상수) — 열린 동작은 단계의 표(`SHIPPED_ON`)가 말하는 것과 같다."""
        bits = tuple(name in cs.SHIPPED_ON for name in BLOGGER_SWITCHES)
        opened = expected_open(bits)
        for label, need, status, method, action in ACTIONS:
            with self.subTest(action=label):
                provider, controller, project = make(status)
                result = finish(action(provider, controller, project))
                self.assertEqual(called(provider), [method] if (need is None or opened[need]) else [], f"{label}: {result}")


if __name__ == "__main__":
    unittest.main()
