"""켜기 묶음(OPEN C1, 결정 D-950에서 D-952)의 **켠 판 호출 표** — 스위치 조합 × 사용자 동작 → 화면이 서비스(공급자)를 정확히 어디서 몇 번 부르는가.

독립 검증(UI1C-PAGES·UI1C-BLOGGER 의 안전·시험 렌즈)이 '코드는 맞는데 시험이 못 잡는 곳' 을 적었다 — 병합 기다리는 글을 연 채 설정에서 글 검토로 다시 들어올 때 병합 확인이 저절로 도는지·사이트만 열린 판에서 공개 확인이 시작하는지·올리기 스위치가
닫힌 판에서 표식이 남아 있어도 서비스를 부르는지 같은 것. 이 모듈은 **진짜 `read_open_state()`**(상수 아홉을 `capability_support.only_open` 으로 패치한 합성 판)를 쓰는 컨트롤러에 기록하는 가짜 공급자를 꽂고 사용자 동작마다 호출 목록을 표로 못박는다:
  1) 화면을 그리거나 여는 일(뷰모델 만들기)은 어느 조합에서도 공급자를 한 번도 부르지 않는다. 화면을 열 때 읽기는 `load_connection`(Pages)·`load_state`·`load_post_state`(Blogger) 하나씩뿐이다.
  2) 쓰기 동작은 그 동작이 기대는 스위치(`pages_push` = 외부 쓰기 ∧ 가지 올리기, `pages_site` = 외부 쓰기 ∧ 사이트 확인 …)가 열렸을 때만 공급자를 정확히 한 번 부르고 닫혔으면 `off` 로 끝나 0 번이다 — 확인 표식이 남아 있어도.
  3) 켜진 조합(출하 모양)의 한 행은 단계의 표(`capability_support.SHIPPED_ON`)에서 나온다.
Qt 없이 돈다. 소스 규칙(`ui/qt/pages_actions.py` 의 열 때 읽기가 `start_load` 하나뿐)은 문법 나무로 본다.
"""
import ast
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
from chanceblog_desktop.ui.core.jobs import JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.pages import Connection  # noqa: E402
from chanceblog_desktop.ui.core.pages_fake import FAKE_BRANCH, FakePagesProvider  # noqa: E402
from chanceblog_desktop.ui.core.pages import PlanInfo  # noqa: E402
from chanceblog_desktop.ui.core.pages_view import PagesController  # noqa: E402
from chanceblog_desktop.ui.core.posts import PAGES, PlatformStatus, PostDetail, PostPreview, PostRow, PreviewBlock  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

UI = ROOT / "src" / "chanceblog_desktop" / "ui"
PAGES_SWITCHES = ("EXTERNAL_WRITE", "PAGES_BRANCH_PUSH", "NET_PAGES_SITE")
PROJECT = "p1"
FOLDER = "C:/chanceblog"


def detail_of(status, revision=3):
    blocks = (PreviewBlock("paragraph", "첫 문단입니다."), PreviewBlock("paragraph", "둘째 문단입니다."))
    return PostDetail(PROJECT, "글 제목", revision, "2026-11-01T00:00:00Z", "2026-11-02T00:00:00Z", (PlatformStatus(PAGES, status, revision, True, "", "", ""),), PostPreview(blocks, len(blocks), 30, 0, 0, False))


def rows_of(*pairs):
    return [PostRow(project_id, f"제목 {project_id}", 1, "2026-11-02T00:00:00Z", ((PAGES, status),)) for project_id, status in pairs]


def make(connected=True):
    """진짜 `read_open_state` 를 읽는 컨트롤러(열림 값을 갈아 끼우지 않는다) + 호출을 기록하는 가짜 공급자 — 연결 정보는 읽은 것으로 놓는다(이 표는 스위치의 효과만 본다)."""
    provider = FakePagesProvider(connected=connected)
    controller = PagesController(provider, JobRunner())
    controller.connection = Connection("connected", FOLDER, "main", sample=True)
    controller.conn_state = "ready"
    return provider, controller


def finish(started):
    """`(상태, 작업)` 또는 작업만 돌려주는 시작 함수의 결과 → 상태. 작업이 있으면 끝날 때까지 기다린다."""
    status, job = started if isinstance(started, tuple) else (("started" if started is not None else "none"), started)
    if job is not None:
        job.join(10)
    return status


def called(provider):
    return [name for name, _thread in provider.calls]


def plan_of(controller, detail):
    """올리기 확인창을 보였다는 표식까지 갖춘 상태 — 닫힌 판에서는 이 표식이 남아 있는 것조차 가짜로 만든 것이다(방어 한 겹 더)."""
    controller.plan = PlanInfo(detail.project_id, "글 제목", st.APPROVED, "branch", "경제·일", "ko", 4096, "f.md", FAKE_BRANCH)
    controller.plan_for = (detail.project_id, "publish")
    controller.plan_state = "ready"
    controller.publish_asked = (detail.project_id, detail.revision, FAKE_BRANCH)


# 사용자 동작 → (필요한 열림 이름, 부르는 공급자 메서드, 시작 함수). 열림 이름은 `PagesController.opened()` 의 `pages_push`·`pages_site` 다.
def act_open(provider, controller):
    return controller.start_load()


def act_plan(provider, controller):
    return controller.start_plan(detail_of(st.APPROVED), "publish")


def act_details(provider, controller):
    return controller.start_plan(detail_of(st.MERGE_PENDING), "details")


def act_publish(provider, controller):
    detail = detail_of(st.APPROVED)
    plan_of(controller, detail)
    return controller.start_publish(detail)


def act_merge_check(provider, controller):
    return controller.start_merge_check(detail_of(st.MERGE_PENDING))


def act_abandon(provider, controller):
    detail = detail_of(st.MERGE_PENDING)
    controller.abandon_asked = (detail.project_id, detail.revision)
    return controller.start_abandon(detail)


def act_deploy(provider, controller):
    return controller.start_deploy(detail_of(st.PUSHED))


def act_legacy(provider, controller):
    detail = detail_of(st.COMMITTED)
    controller.legacy_asked = (detail.project_id, detail.revision)
    return controller.start_legacy(detail)


def act_connect(provider, controller):
    return controller.start_connect(FOLDER)


def act_access(provider, controller):
    return controller.start_check_access()


def act_disconnect(provider, controller):
    controller.disconnect_asked = True
    return controller.start_disconnect()


ACTIONS = (("화면 열기(연결 읽기)", "pages_push", "load_connection", act_open), ("올리기 확인창 앞의 계획 읽기", "pages_push", "plan_publish", act_plan), ("병합 기다리는 글 자세히 보기(계획 읽기)", "pages_push", "plan_publish", act_details),
           ("올리기(표식이 있어도)", "pages_push", "publish", act_publish), ("병합했는지 확인", "pages_push", "merge_check", act_merge_check), ("병합하지 않기로 했어요(표식이 있어도)", "pages_push", "abandon", act_abandon),
           ("공개 주소 확인", "pages_site", "check_deploy", act_deploy), ("이 PC 의 기록만 되돌리기(표식이 있어도)", "pages_push", "cancel_legacy", act_legacy), ("폴더 연결", "pages_push", "connect", act_connect),
           ("올리기 권한 확인", "pages_push", "check_access", act_access), ("연결 끊기(표식이 있어도)", "pages_push", "disconnect", act_disconnect))


def expected_open(bits):
    """코드와 따로 적은 진리표 — `pages_push` = 외부 쓰기 ∧ 가지 올리기, `pages_site` = 외부 쓰기 ∧ 사이트 확인."""
    external, push, site = bits
    return {"pages_push": external and push, "pages_site": external and site}


class PagesCallTableTest(unittest.TestCase):
    def test_every_user_action_calls_the_service_exactly_once_when_its_switch_is_open_and_never_when_it_is_closed(self):
        """8가지 조합 × 열한 동작 — 열렸으면 정확히 한 번(그 메서드 하나), 닫혔으면 `off`·0 번. 표식이 남아 있어도 닫힌 판은 서비스를 부르지 않는다."""
        ran = 0
        for bits in itertools.product((False, True), repeat=3):
            names = [name for name, bit in zip(PAGES_SWITCHES, bits) if bit]
            opened = expected_open(bits)
            for label, need, method, action in ACTIONS:
                with self.subTest(open=names, action=label), cs.only_open(*names):
                    provider, controller = make()
                    self.assertEqual(controller.opened(), {"pages_push": opened["pages_push"], "pages_site": opened["pages_site"]})
                    status = finish(action(provider, controller))
                    if opened[need]:
                        self.assertEqual((status, called(provider)), ("started", [method]), f"{label}: 열린 판에서 정확히 한 번")
                    else:
                        self.assertIn(status, ("off", "none"), f"{label}: 닫힌 판은 시작하지 않는다")
                        self.assertEqual(called(provider), [], f"{label}: 닫힌 판은 공급자를 부르지 않는다")
                    ran += 1
        self.assertEqual(ran, 8 * len(ACTIONS))

    def test_drawing_the_screen_never_calls_the_service_in_any_combination_and_every_dialog_is_closed_when_the_switch_is_closed(self):
        rows = rows_of(("p1", st.MERGE_PENDING), ("p2", st.APPROVED), ("p3", st.PUSHED), ("p4", st.PUBLISHED))
        for bits in itertools.product((False, True), repeat=3):
            names = [name for name, bit in zip(PAGES_SWITCHES, bits) if bit]
            opened = expected_open(bits)
            with self.subTest(open=names), cs.only_open(*names):
                provider, controller = make()
                controller.connection_view()
                for status in (st.NOT_STARTED, st.APPROVED, st.MERGE_PENDING, st.PUSHED, st.PUBLISHED, st.COMMITTED, st.PUBLISH_FAILED):
                    controller.area_view(detail_of(status), rows)
                controller.band_view(rows)
                self.assertEqual(called(provider), [], "그리기만으로는 공급자를 부르지 않는다")
                detail = detail_of(st.MERGE_PENDING)
                if not opened["pages_push"]:
                    for dialog in (controller.disconnect_dialog(), controller.abandon_dialog(detail), controller.legacy_dialog(detail_of(st.COMMITTED)), controller.publish_dialog(detail_of(st.APPROVED), rows)):
                        self.assertIsNone(dialog, "올리기 스위치가 닫힌 판은 확인창도 없다")
                self.assertEqual(called(provider), [])

    def test_opening_a_waiting_post_again_reads_the_connection_only_and_never_checks_the_merge_by_itself(self):
        """독립 검증 R-3 ① — 병합 기다리는 글을 연 채 설정에서 글 검토로 다시 들어와도(화면을 여는 읽기를 여러 번 부른다) 읽는 것은 `load_connection` 뿐이고 `merge_check`·`check_deploy`·`plan_publish` 는 0 번이다."""
        for bits in ((True, True, True), (True, True, False), (True, False, True)):
            names = [name for name, bit in zip(PAGES_SWITCHES, bits) if bit]
            with self.subTest(open=names), cs.only_open(*names):
                provider, controller = make()
                waiting = detail_of(st.MERGE_PENDING)
                for _ in range(3):
                    finish(controller.start_load())
                    controller.area_view(waiting, rows_of((PROJECT, st.MERGE_PENDING)))
                    controller.band_view(rows_of((PROJECT, st.MERGE_PENDING)))
                self.assertEqual(set(called(provider)) - {"load_connection"}, set(), "화면을 여는 것만으로는 읽기(`load_connection`) 하나뿐이다")
                self.assertEqual(called(provider).count("load_connection"), 3 if expected_open(bits)["pages_push"] else 0)

    def test_a_site_only_build_never_starts_the_publish_chain_and_a_push_only_build_never_checks_the_public_address(self):
        """부분 열림 두 조합 — 서로의 동작을 시작하지 못한다. 올리기만 열린 판의 '올림' 글은 '공개 주소 확인이 꺼져 있어요' 라고 말하고(사실이다) 공개 확인 단추를 보이지 않는다. 사이트만 열린 판(`EXTERNAL_WRITE`+`NET_PAGES_SITE`)은
        독립 검증 R-1(연결 정보를 읽는 길이 올리기 스위치에 묶여 '올림' 글의 공개 확인 단추가 읽는 중 문장과 함께 꺼진 채 보이는 알려진 한계)의 그 조합이다 — 출하의 어느 단계에도 없다(O1 은 셋을 함께 켠다). 여기서는 호출만 못박는다."""
        with cs.only_open("EXTERNAL_WRITE", "NET_PAGES_SITE"):                       # 사이트만 열림(올리기 닫힘)
            provider, controller = make()
            for action in (act_open, act_plan, act_publish, act_merge_check, act_connect, act_access, act_abandon, act_legacy, act_disconnect):
                self.assertIn(finish(action(provider, controller)), ("off", "none"))
            self.assertEqual(called(provider), [], "올리기 길의 어느 동작도 공급자를 부르지 않는다")
        with cs.only_open("EXTERNAL_WRITE", "PAGES_BRANCH_PUSH"):                    # 올리기만 열림(사이트 닫힘)
            provider, controller = make()
            self.assertIn(finish(act_deploy(provider, controller)), ("off", "none"))
            self.assertEqual(called(provider), [])
            view = controller.area_view(detail_of(st.PUSHED), rows_of((PROJECT, st.PUSHED)))
            self.assertEqual(view["lines"], [T["pg_deploy_off"]])
            self.assertEqual([button["name"] for button in view["buttons"]], [], "공개 확인이 닫힌 판은 단추를 만들지 않는다")

    def test_the_shipped_row_of_the_table_comes_from_the_stage_table(self):
        """출하 모양 한 행 — 합성 판 없이 진짜 상수로: 열린 동작은 단계의 표(`SHIPPED_ON`)가 말하는 것과 같다."""
        bits = tuple(name in cs.SHIPPED_ON for name in PAGES_SWITCHES)
        opened = expected_open(bits)
        provider, controller = make()
        self.assertEqual(controller.opened(), {"pages_push": opened["pages_push"], "pages_site": opened["pages_site"]})
        for label, need, method, action in ACTIONS:
            with self.subTest(action=label):
                provider, controller = make()
                status = finish(action(provider, controller))
                self.assertEqual(called(provider), [method] if opened[need] else [], f"{label}: {status}")


class QtEntrySourceRulesTest(unittest.TestCase):
    """독립 검증 R-3 ① 의 소스 쪽 — 화면을 열 때 도는 함수는 연결 읽기 하나만 시작한다(병합 확인·공개 확인·올리기 같은 쓰기 동작을 한 줄이라도 더하면 빨개진다). Qt 없이 문법 나무로 본다."""

    def method_calls(self, path, name):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                body = [item for item in node.body if not (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant))]
                return [ast.unparse(item) for item in body]
        self.fail(f"{name} 이 {path.name} 에 없다")

    def test_the_pages_screen_open_hook_starts_the_connection_read_and_nothing_else(self):
        body = self.method_calls(UI / "qt" / "pages_actions.py", "_pages_opened")
        self.assertEqual(len(body), 1, body)
        self.assertTrue(body[0].startswith("self.state.pages.start_load("), body[0])
        for word in ("merge", "deploy", "publish", "abandon", "access", "connect", "legacy", "plan"):
            self.assertNotIn(word, body[0])

    def test_the_pages_controller_reads_start_only_the_two_read_methods_of_the_provider(self):
        """컨트롤러가 공급자를 읽기로 부르는 곳은 `load_connection`(`start_load`)과 `plan_publish`(`start_plan`) 둘뿐이고 나머지 여덟은 모두 쓰기 시작 함수 안(`self._start(...)` 의 일감)에 있다."""
        tree = ast.parse((UI / "core" / "pages_view.py").read_text(encoding="utf-8"))
        owners = {}
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef):
                for node in ast.walk(function):
                    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) and node.value.attr == "provider" and isinstance(node.value.value, ast.Name) and node.value.value.id == "self":
                        owners.setdefault(node.attr, set()).add(function.name)
        self.assertEqual({name: sorted(found) for name, found in owners.items() if name in ("load_connection", "plan_publish")}, {"load_connection": ["start_load"], "plan_publish": ["start_plan"]})
        writes = {"connect": "start_connect", "disconnect": "start_disconnect", "check_access": "start_check_access", "publish": "start_publish", "merge_check": "start_merge_check", "abandon": "start_abandon",
                  "check_deploy": "start_deploy", "cancel_legacy": "start_legacy"}
        self.assertEqual({name: sorted(found) for name, found in owners.items() if name in writes}, {name: [start] for name, start in writes.items()})


if __name__ == "__main__":
    unittest.main()
