"""켜기 묶음(OPENR R2) — 새 길 ① '내 블로그 가져오기' 상자(INPUTS-2 B, `ui/core/blog_import.py`)의 **켠 판 호출 표**.

옛 켜기 묶음의 호출 표(`test_open_call_table`·`test_open_blogger_call_table`)는 이 상자가 생기기 전의 길만 안다. 이 표는 새 바탕에서 생긴 길을 같은 틀로 못박는다 —
**진짜 `read_open_state()`**(상수 열 개를 `capability_support.only_open` 으로 패치한 합성 판, 또는 소스에 적힌 진짜 출하 상수 그대로)를 읽는 컨트롤러에 호출을 기록하는 가짜 공급자를 꽂고 센다
(`test_blog_import` 는 열림 값 자체를 가짜로 바꿔 끼운다 — 이 표는 그렇게 하지 않는다):
  1) 상수 열 개의 1,024가지 조합 어디서든 상자의 모습·단추·호출 수가 **`NET_BLOGGER_OAUTH` 하나**로만 정해진다(읽기 하나는 로그인 스위치 하나로 열린다 — 외부 쓰기·입력·초안·Pages 둘·AI 보조는 상관없다).
  2) 출하 판에서 '다른 조건은 모두 참이고 정확히 하나만 거짓' 인 표 — 슬롯 이름·연결 상태 읽기·그 슬롯의 상태·키 보관소·항목·로그인·복원 중·다른 쓰기가 도는 중·로그인 스위치 — 어느 하나만 거짓이어도 공급자는 0 번 불린다.
     모두 참이면 정확히 한 번, 그 슬롯의 `list_blogs` 만 부른다.
  3) 그리기·고르기는 어느 판에서도 공급자를 부르지 않고, 로그인 스위치가 닫히면 낡은 목록이 남아 있어도 상자는 없고 시작은 `off` 다.
  4) 출하 판의 정상 길 — 한 번 눌러 목록을 읽고 칩을 고르면 칸만 채워지고 저장 호출은 한 번도 없다.
Qt 없이 돈다. 실제 계정·블로그 이름은 없다(가짜 예시 이름뿐이다).
"""
import contextlib
import itertools
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402
from test_blog_import import ready  # noqa: E402,I001
from test_ui_blogs_core import start_new  # noqa: E402,I001

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.ui.core import blog_import, blogger, blogger_fake, blogger_view, jobs  # noqa: E402
from chanceblog_desktop.ui.core.posts_view import WRITE_KEY  # noqa: E402

EN, KO = "blogger_en", "blogger_ko"
TEN = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "LOCAL_OCR", "NET_UPDATE_CHECK", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "UPDATE_APPLY", "NET_AI_ASSIST")      # 코드의 표를 읽지 않고 따로 적은 열
LOGIN = "NET_BLOGGER_OAUTH"
# '모두 참' 행의 세계 — 출하 표 그대로. 되돌린 판(로그인 스위치가 출하 표에 없음)에서는 표에 그 스위치 하나만 더한 세계다(이 표는 로그인 스위치가 열린 길을 세므로). 켠 판에서는 출하 표와 같다
ALL_TRUE_WORLD = tuple(cs.SHIPPED_ON) if LOGIN in cs.SHIPPED_ON else tuple(cs.SHIPPED_ON) + (LOGIN,)


def shipped_constants_or_login_open():
    """켠 판(`LOGIN` 이 출하 표에 있음)에서는 소스의 진짜 출하 상수 그대로(아무것도 바꾸지 않는다), 되돌린 판에서는 로그인 스위치만 더 연 합성 판."""
    return contextlib.nullcontext() if LOGIN in cs.SHIPPED_ON else cs.only_open(*ALL_TRUE_WORLD)


def make(*, logged_in=(EN, KO), entries=blogger.SLOTS, store_ok=True):
    """연결 상태를 읽어 둔 컨트롤러 한 벌 → (가짜 공급자, 일 돌리개, 연결 컨트롤러, 상자 컨트롤러). 읽은 상태는 컨트롤러에 **직접** 넣는다(스위치가 닫힌 판에서도 낡은 상태가 남아 있는 장면을 만들려고)."""
    provider = blogger_fake.FakeBloggerProvider(logged_in=logged_in, entries=entries)
    if not store_ok:
        provider.slots[EN]["store_ok"] = False
    runner = jobs.JobRunner()
    connection = blogger_view.BloggerController(provider, runner)
    connection.data = blogger.BloggerData(tuple(provider._state(key) for key in blogger.SLOTS), sample=True)
    connection.state = "normal"
    importer = blog_import.BlogImportController(provider, runner)
    return provider, runner, connection, importer


def press(importer, connection, slot=EN):
    """단추 한 번 → 시작 상태. 일이 시작됐으면 끝날 때까지 기다린다."""
    status, job = importer.start(slot, connection)
    if job is not None:
        job.join(10)
    return status


def read_list(importer, connection, slot=EN):
    """단추 한 번 → 읽은 목록을 컨트롤러에 넘기기까지(셸이 하는 일과 같다) → 시작 상태."""
    results = {}
    status, job = importer.start(slot, connection, on_done=lambda result, _payload: results.setdefault("ok", result))
    if job is not None:
        job.join(10)
    if "ok" in results:
        importer.apply_done(results["ok"])
    return status


def list_calls(provider):
    return [call for call in provider.calls if call[0] == "list_blogs"]


def expected_gate(on):
    """코드와 따로 적은 진리표 — 상자가 있는가는 로그인 스위치 하나다."""
    return LOGIN in on


class TenConstantTruthTest(unittest.TestCase):
    def test_the_box_and_the_call_follow_the_login_switch_alone_in_every_one_of_the_1024_combinations(self):
        self.assertEqual(sorted(TEN), sorted(capabilities.SWITCH_NAMES), "이 표가 따로 적은 열 개와 `SWITCH_NAMES` 가 다르다 — 새 상수를 표에 알린다")
        ran = 0
        for bits in itertools.product((False, True), repeat=len(TEN)):
            on = {name for name, bit in zip(TEN, bits) if bit}
            with self.subTest(on=sorted(on)), cs.only_open(*on):
                provider, _runner, connection, importer = make()
                wants = expected_gate(on)
                mode, _why = importer.gate(EN, connection)
                self.assertEqual(mode, blog_import.READY if wants else blog_import.HIDDEN)
                view = importer.view(EN, connection)
                self.assertIs(view["visible"], wants)
                if wants:
                    self.assertTrue(view["button"]["enabled"])
                self.assertEqual(provider.calls, [], "그리기만으로는 공급자를 부르지 않는다")
                status = press(importer, connection)
                if wants:
                    self.assertEqual((status, list_calls(provider), importer.started), ("started", [("list_blogs", EN)], 1), "열린 판은 정확히 한 번")
                else:
                    self.assertEqual((status, list_calls(provider), importer.started), ("off", [], 0), "닫힌 판은 시작하지 않고 0 번이다")
                ran += 1
        self.assertEqual(ran, 1024)

    def test_the_other_slot_and_a_second_press_follow_the_same_rule(self):
        with cs.only_open(LOGIN):
            provider, _runner, connection, importer = make()
            self.assertEqual(press(importer, connection, KO), "started")
            self.assertEqual(press(importer, connection, EN), "started")
            self.assertEqual(list_calls(provider), [("list_blogs", KO), ("list_blogs", EN)], "누를 때마다 그 슬롯만 한 번씩")


class OneConditionFalseTest(unittest.TestCase):
    """출하 판(출하 모양 표 `SHIPPED_ON` 그대로의 합성 판 — 소스 상수와 같음은 `test_open_shipped_shape` 가 지킨다)에서 '다른 조건은 모두 참, 정확히 하나만 거짓' — 어느 행에서도 공급자는 한 번도 불리지 않는다.
    표를 따라간다: 로그인 스위치가 출하 표에 없는 판(되돌린 판)에서는 출하 판의 상자가 없다는 것을 단언하고, '모두 참' 행은 그 스위치만 명시로 더 연 세계(`ALL_TRUE_WORLD`)에서 같은 모양으로 센다."""

    def test_the_shipped_row_is_the_all_true_row(self):
        if LOGIN in cs.SHIPPED_ON:                                        # 켠 판 — 아래는 예전과 같다(소스의 진짜 출하 상수 그대로)
            self.assertIn(LOGIN, cs.SHIPPED_ON, "출하 판은 Blogger 로그인이 열린 판이다 — 이 표의 '모두 참' 행이 성립한다")
        else:                                                             # 되돌린 판 — 출하 판에서는 로그인 스위치가 닫혀 상자가 없고 시작은 off, 공급자는 0 번
            provider, _runner, connection, importer = make()
            self.assertEqual((importer.gate(EN, connection)[0], press(importer, connection)), (blog_import.HIDDEN, "off"))
            self.assertEqual((list_calls(provider), importer.started), ([], 0), "출하 판에서 로그인 스위치가 닫혀 있으면 공급자는 한 번도 불리지 않는다")
        with shipped_constants_or_login_open():
            provider, _runner, connection, importer = make()
            self.assertEqual(importer.gate(EN, connection), (blog_import.READY, ""))
            self.assertEqual(press(importer, connection), "started")
            self.assertEqual((list_calls(provider), importer.started), ([("list_blogs", EN)], 1))

    def test_each_single_false_condition_keeps_the_provider_at_zero_calls(self):
        rows = []

        def row(label, mode, status, build=None, slot=EN, world=None, tweak=None):
            rows.append((label, mode, status, build or {}, slot, world, tweak))

        def busy(runner):
            gate = threading.Event()
            runner.start(WRITE_KEY, lambda progress, cancelled: gate.wait(10))
            return gate

        row("슬롯 이름이 틀림", blog_import.HIDDEN, "login", slot="blogger_fr")
        row("연결 상태를 아직 못 읽음", blog_import.HIDDEN, "login", tweak=lambda ctx: setattr(ctx[2], "data", None))
        row("연결 상태 읽기가 오류로 끝남", blog_import.HIDDEN, "login", tweak=lambda ctx: setattr(ctx[2], "state", "error"))
        row("읽은 상태에 그 슬롯이 없음", blog_import.HIDDEN, "login", tweak=lambda ctx: setattr(ctx[2], "data", blogger.BloggerData((), sample=True)))
        row("키 보관소를 열 수 없음", blog_import.STORE, "login", build={"store_ok": False})
        row("항목이 없음", blog_import.LOGIN, "login", build={"logged_in": (KO,), "entries": (KO,)})
        row("로그인 전", blog_import.LOGIN, "login", build={"logged_in": (KO,)})
        row("복원이 도는 중", blog_import.BLOCKED, "restoring", tweak=lambda ctx: setattr(ctx[3], "save_gate", lambda: True))
        row("다른 쓰기가 도는 중", blog_import.BLOCKED, "busy", tweak=lambda ctx: ctx.append(busy(ctx[1])))
        row("로그인 스위치가 닫힘", blog_import.HIDDEN, "off", world=tuple(name for name in ALL_TRUE_WORLD if name != LOGIN))
        self.assertEqual(len(rows), 10, "조건 열 가지가 모두 한 행씩 있다")
        for label, mode, status, build, slot, world, tweak in rows:
            with self.subTest(false_condition=label):
                holders = []
                manager = cs.only_open(*world) if world is not None else cs.only_open(*ALL_TRUE_WORLD)
                with manager:
                    provider, runner, connection, importer = make(**build)
                    ctx = [provider, runner, connection, importer]
                    if tweak is not None:
                        tweak(ctx)
                        holders = [item for item in ctx[4:] if isinstance(item, threading.Event)]
                    try:
                        self.assertEqual(importer.gate(slot, connection)[0], mode, label)
                        view = importer.view(slot, connection)
                        button = view.get("button")
                        self.assertTrue(button is None or button["enabled"] is False, f"{label}: 켜진 단추가 있으면 안 된다")
                        result, job = importer.start(slot, connection)
                        self.assertEqual((result, job), (status, None), label)
                        self.assertEqual((list_calls(provider), importer.started), ([], 0), f"{label}: 공급자는 한 번도 불리지 않는다")
                    finally:
                        for gate in holders:
                            gate.set()
                        runner.join_all(5)

    def test_undoing_the_one_false_condition_brings_the_box_back_so_each_row_is_that_one_condition(self):
        """대조 — 행마다 거짓이던 그 조건 하나만 되돌리면 상자는 열리고 정확히 한 번 부른다(다른 조건이 몰래 닫혀 있던 것이 아니다)."""
        with shipped_constants_or_login_open():
            provider, _runner, connection, importer = make(logged_in=(KO,))
            self.assertEqual((importer.gate(EN, connection)[0], press(importer, connection)), (blog_import.LOGIN, "login"))
            provider.slots[EN]["logged_in"] = True
            connection.data = blogger.BloggerData(tuple(provider._state(key) for key in blogger.SLOTS), sample=True)
            self.assertEqual((importer.gate(EN, connection)[0], press(importer, connection)), (blog_import.READY, "started"))
            self.assertEqual(list_calls(provider), [("list_blogs", EN)])
            importer.save_gate = lambda: True
            self.assertEqual(press(importer, connection), "restoring")
            importer.save_gate = None
            with cs.only_open(*[name for name in ALL_TRUE_WORLD if name != LOGIN]):
                self.assertEqual(press(importer, connection), "off")
            self.assertEqual(press(importer, connection), "started")
            self.assertEqual(len(list_calls(provider)), 2)


class StaleStateTest(unittest.TestCase):
    def test_a_list_read_before_the_login_switch_closed_leaves_no_box_and_no_call_after_it(self):
        """표식(읽어 둔 목록)이 남아 있어도 — 로그인 스위치가 닫히면 상자는 없고 시작은 `off` 이며 공급자는 더 불리지 않는다."""
        with cs.only_open(*ALL_TRUE_WORLD):
            provider, _runner, connection, importer = make()
            self.assertEqual(read_list(importer, connection), "started")
            self.assertIsNotNone(importer.fresh(EN, connection), "열린 판에서 읽은 목록이 남아 있다")
            before = len(list_calls(provider))
        with cs.only_open(*[name for name in ALL_TRUE_WORLD if name != LOGIN]):
            self.assertEqual(importer.view(EN, connection), {"visible": False})
            self.assertEqual(importer.start(EN, connection), ("off", None))
            self.assertEqual(len(list_calls(provider)), before, "닫힌 판은 공급자를 더 부르지 않는다")


class ShippedNormalPathTest(unittest.TestCase):
    def test_one_press_reads_the_list_once_and_picking_a_chip_fills_the_fields_but_never_saves(self):
        # 표를 따라간다 — 출하 판의 상자는 로그인 스위치가 출하 표에 있을 때만 보인다(켠 판에서는 '출하 판은 로그인이 열린 판이다' 와 같은 말이고, 읽은 값까지 본다)
        _provider, _runner, connection, importer = make()
        self.assertIs(importer.view(EN, connection)["visible"], LOGIN in cs.SHIPPED_ON, "출하 판의 상자는 로그인 스위치가 출하 표에 있을 때만 보인다")
        with shipped_constants_or_login_open():                           # 켠 판은 소스의 진짜 출하 상수 그대로, 되돌린 판은 로그인 스위치가 열린 합성 판 — 아래 정상 길은 같은 길이다
            world = ready()
            status, kind = world.press(EN)
            self.assertEqual((status, kind), ("started", "ok"))
            self.assertEqual(world.calls(), [("list_blogs", EN)], "한 번 눌러 읽기 한 번")
            view = world.view(EN)
            self.assertTrue(view["visible"])
            self.assertEqual(len(view["chips"]), len(blogger_fake.SAMPLE_BLOGS))
            start_new(world.blogs, "blogger")
            self.assertTrue(world.importer.pick(EN, 0, world.blogs, world.blogger))
            self.assertEqual(world.calls(), [("list_blogs", EN)], "고르는 것만으로는 공급자를 다시 부르지 않는다")
            self.assertEqual(world.blogs_provider.calls, ["load"], "고르면 칸만 채운다 — 저장·복제·삭제 호출이 없다")


if __name__ == "__main__":
    unittest.main()
