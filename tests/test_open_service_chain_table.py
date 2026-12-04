"""켜기 묶음(OPENR R2) — 새 길 ② '내 블로그 가져오기' **서비스 길**(`service/blogger_blogs.py` → `publish/blogger_blogs.py` → 접속 틀)의 켠 판 호출 표.

진짜 보관소 틀·진짜 항목·진짜 한도 장부·진짜 접속 틀을 쓰되 구글은 요청 모양을 엄격히 검사하는 **가짜**(`blogger_blogs_support.BlogsGoogle`)다 — 소켓은 루프백 말고는 열리지 않는다(`Tripwire` 가 센다).
세계는 출하 모양 표(`capability_support.SHIPPED_ON`)대로 연 합성 판이다(옛 세계 틀 `test_service_blogger_blogs.BlogsCase` 를 그대로 쓰고 켜는 스위치만 출하 표로 맞춘다 — 되돌린 판에서 표에 로그인·입력 스위치가 없으면 이 표는 표에 빠진 그 스위치들만 더 연 세계(`ALL_TRUE_WORLD`)로 돈다):
  1) '다른 조건은 모두 참, 정확히 하나만 거짓' 표 — 로그인 스위치·슬롯 이름·항목·로그인·한도·어댑터 꽂힘 가운데 하나만 거짓이어도 **접속 0건**(가짜 서버에 닿은 요청 0, 접속 시도 0, 어댑터 만들기 0)이다.
     모두 참이면 정확히 읽기 한 번(`GET …/users/self/blogs`)이다.
  2) 읽기는 **로그인 스위치 하나**로 열린다 — 출하 판에서 나머지 다섯(외부 쓰기·입력·초안·Pages 둘)을 하나씩 닫아도 읽기는 그대로 한 번이고, 로그인 스위치만 닫으면 나머지 아홉이 열려 있어도 읽지 않는다.
  3) 이중 관문 — 접속 부품(`publish/blogger_blogs.list_my_blogs`)을 직접 불러도 로그인 스위치가 닫혀 있으면 접속 클라이언트를 한 번도 부르지 않는다(첫 문장이 관문).
네트워크·실제 시크릿 없이 돈다(가짜 값은 `CANARY_` 로 이어 붙여 만든다).
"""
import contextlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402
import service_support as ss  # noqa: E402
from test_service_blogger_blogs import EXPECTED, LIST_GET, BlogsCase  # noqa: E402,I001

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.publish import blogger_blogs as blogs_api  # noqa: E402
from chanceblog_desktop.service import blogger_blogs, connections, external, quota  # noqa: E402
from chanceblog_desktop.service import blogger_flow as flow  # noqa: E402

LOGIN = "NET_BLOGGER_OAUTH"
INPUT = "BLOGGER_OAUTH_INPUT"
OTHERS_OF_TEN = tuple(name for name in capabilities.SWITCH_NAMES if name != LOGIN)
# '모두 참' 행의 세계 — 출하 표 그대로. 되돌린 판(로그인·입력 스위치가 출하 표에 없음)에서는 표에 빠진 그 둘만 더한 세계다(이 표는 로그인 스위치가 열린 읽기 길을 세고, 옛 세계 틀 `FlowCase` 는 입력 스위치를 늘 열어 둔다). 켠 판에서는 출하 표와 같다
ALL_TRUE_WORLD = tuple(cs.SHIPPED_ON) + tuple(name for name in (LOGIN, INPUT) if name not in cs.SHIPPED_ON)


@contextlib.contextmanager
def constants(*names):
    """상수 열 개를 모두 패치해 `names` 만 `True` 로 둔다 — `capability_support.only_open` 과 달리 어댑터 등록부는 건드리지 않는다(이 세계는 `blogger` 어댑터가 꽂힌 채여야 한다)."""
    with contextlib.ExitStack() as stack:
        for name in capabilities.SWITCH_NAMES:
            stack.enter_context(mock.patch.object(capabilities, name, name in names))
        yield


class ShippedChainCase(BlogsCase):
    """출하 모양 표대로 연 세계(되돌린 판에서는 표에 빠진 로그인·입력 스위치만 더한 세계 — `ALL_TRUE_WORLD`) + 어댑터 만들기를 세는 눈."""

    switches = ALL_TRUE_WORLD

    def setUp(self):
        super().setUp()
        self.adapter_calls = []
        real = external.blogger_adapter

        def spy(**parts):
            self.adapter_calls.append(1)
            return real(**parts)

        patcher = mock.patch.object(external, "blogger_adapter", spy)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ready(self, slot="blogger_en"):
        """그 슬롯의 로그인을 끝내고 센 것을 모두 지운다 — 이 뒤로 세는 것은 읽기 한 번의 몫이다."""
        self.login(slot)
        self.reset_counts()

    def reset_counts(self):
        self.cool()
        self.advance(minutes=2)                                           # 1분 창(앱이 스스로 두는 한도)을 비운다
        self.google.requests.clear()
        self.adapter_calls.clear()
        self.dials_before = len(self.env.dials)

    def refused(self, label, code, call, adapters=0):
        """`call` 이 `code` 로 거절되고 **아무것도 나가지 않았음**을 본다(`adapters` 는 어댑터 만들기를 시도한 횟수 — 꽂힌 어댑터가 없는 행만 시도하고 곧바로 거절된다)."""
        with self.assertRaises(AppError) as caught:
            call()
        self.assertEqual(caught.exception.code, code, label)
        self.assertEqual(self.google.requests, [], f"{label}: 가짜 서버에 닿은 요청이 없다")
        self.assertEqual((len(self.env.dials), len(self.adapter_calls)), (self.dials_before, adapters), f"{label}: 접속 시도가 없고 어댑터 만들기는 {adapters}번이다")
        self.assertClean()


class OneConditionFalseTest(ShippedChainCase):
    def test_the_world_is_the_shipped_one_and_the_all_true_row_reads_exactly_once(self):
        opened = sorted(name for name in capabilities.SWITCH_NAMES if getattr(capabilities, name) is True)
        self.assertEqual(opened, sorted(ALL_TRUE_WORLD), "이 세계는 출하 모양 표 그대로다(되돌린 판에서는 표에 로그인·입력 스위치만 더한 것)")
        self.assertIn(LOGIN, opened, "이 표의 '모두 참' 행은 로그인 스위치가 열린 세계다")
        if LOGIN in cs.SHIPPED_ON:                                        # 켠 판 — 예전과 같다
            self.assertEqual(opened, sorted(cs.SHIPPED_ON), "이 세계는 출하 모양 표 그대로다")
        self.ready()
        found = self.listed()
        self.assertEqual(found.to_dict(), EXPECTED)
        self.assertEqual((self.google.summaries(), len(self.adapter_calls)), ([LIST_GET], 1), "모두 참이면 정확히 읽기 한 번")
        self.assertClean()

    def test_false_condition_1_the_login_switch_is_closed(self):
        self.ready()
        with mock.patch.object(capabilities, LOGIN, False):
            self.refused("로그인 스위치가 닫힘", "NETWORK_DISABLED", self.listed)
        self.assertEqual(self.listed().to_dict(), EXPECTED, "대조 — 되돌리면 같은 세계에서 정확히 한 번 읽는다")
        self.assertEqual(self.google.summaries(), [LIST_GET])

    def test_false_condition_2_the_slot_name_is_wrong(self):
        self.ready()
        self.refused("슬롯 이름이 틀림", "CONTENT_INVALID", lambda: self.listed("blogger_fr"))
        self.assertEqual(self.listed().to_dict(), EXPECTED)

    def test_false_condition_3_the_slot_has_no_entry(self):
        """같은 세계(같은 스위치·같은 가짜 서버)에서 항목이 하나도 없는 데이터 폴더로 읽는다."""
        self.ready()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            empty = ss.make_ctx(Path(folder), repo=None, clock=ss.Clock())
            self.refused("그 슬롯에 항목이 없음", "BLOGGER_NOT_CONNECTED", lambda: blogger_blogs.list_blogs(empty, "blogger_en"))

    def test_false_condition_4_the_slot_has_not_logged_in(self):
        self.ready("blogger_en")                                          # 영문만 로그인했고 한글은 아직 — 한글로 읽는다(영문의 로그인을 빌려 쓰지 않는다)
        self.refused("그 슬롯이 아직 로그인하지 않음", "BLOGGER_NOT_CONNECTED", lambda: self.listed("blogger_ko"))
        self.assertEqual(self.listed("blogger_en").slot, "blogger_en", "대조 — 로그인한 슬롯은 읽는다")

    def test_false_condition_5_the_apps_own_per_minute_limit_is_used_up(self):
        self.ready()
        guard = quota.QuotaGuard(self.ctx)
        entry = self.entry("blogger_en")
        for _ in range(connections.BLOGGER_MINUTE_LIMIT):
            self.assertTrue(hasattr(guard.acquire_entry(entry, calls=1, priority=quota.CRITICAL, kind="blogger_fill"), "entry_id"))
        self.refused("1분 한도를 다 씀", "API_RATE_LIMITED", self.listed, adapters=1)                       # 한도는 어댑터를 만든 다음 요청 하나하나가 지날 때 본다 — 만들기는 한 번, 접속은 0
        self.advance(minutes=2)
        self.assertEqual(self.listed().to_dict(), EXPECTED, "대조 — 창이 지나면 정확히 한 번 읽는다")

    def test_false_condition_6_no_blogger_adapter_is_plugged_in(self):
        self.ready()
        external.unregister(external.KIND_BLOGGER)
        try:
            self.refused("어댑터가 꽂혀 있지 않음", "NETWORK_DISABLED", self.listed, adapters=1)
        finally:
            external.register(external.KIND_BLOGGER, flow.make_blogger_adapter)
        self.assertEqual(self.listed().to_dict(), EXPECTED, "대조 — 다시 꽂으면 정확히 한 번 읽는다")


class ReadNeedsTheLoginSwitchAloneTest(ShippedChainCase):
    def test_closing_any_one_of_the_other_five_shipped_switches_still_reads_exactly_once(self):
        opened = sorted(name for name in capabilities.SWITCH_NAMES if getattr(capabilities, name) is True)    # 이 세계에서 실제로 글자 그대로 True 인 상수 — 닫아 볼 대상이 표 계산이 아니라 진짜 열린 상수와 같은지 본다(WIP 9: 예전 단언은 길이를 자기 자신과 견주는 항진이었다)
        others = [name for name in ALL_TRUE_WORLD if name != LOGIN]
        self.assertEqual(sorted(others), [name for name in opened if name != LOGIN], "닫아 볼 상수는 이 세계에서 실제로 열려 있는 상수에서 로그인 스위치만 뺀 전부다")
        if set(cs.SHIPPED_ON) == set(cs.APPROVED_OPEN):                   # 켠 판(승인한 여섯이 모두 열림) — 예전과 같다: 나머지 다섯
            self.assertEqual(len(others), 5)
        self.ready()
        for name in others:
            with self.subTest(closed=name), mock.patch.object(capabilities, name, False):
                self.reset_counts()
                self.assertEqual(self.listed().to_dict(), EXPECTED)
                self.assertEqual((self.google.summaries(), len(self.adapter_calls)), ([LIST_GET], 1), f"{name} 이 닫혀도 읽기는 로그인 스위치 하나로 열린다")
        self.assertClean()

    def test_the_login_switch_alone_is_enough_and_nine_open_switches_without_it_do_not_read(self):
        self.ready()
        with constants(LOGIN):
            self.reset_counts()
            self.assertEqual(self.listed().to_dict(), EXPECTED)
            self.assertEqual(self.google.summaries(), [LIST_GET])
        with constants(*OTHERS_OF_TEN):
            self.reset_counts()
            self.refused("나머지 아홉이 열려 있어도 로그인 스위치가 닫힘", "NETWORK_DISABLED", self.listed)


class SecondGateTest(unittest.TestCase):
    """접속 부품은 서비스를 거치지 않고 불러도 첫 문장이 관문이다 — 로그인 스위치가 닫히면 접속 클라이언트를 한 번도 부르지 않는다."""

    class Spy:
        def __init__(self):
            self.calls = []

        def __getattr__(self, name):
            self.calls.append(name)
            raise AssertionError("접속 클라이언트를 건드렸다: " + name)

    def test_the_connection_part_refuses_before_touching_the_client_when_the_login_switch_is_closed(self):
        for label, world in (("모두 닫힘", cs.closed_world()), ("로그인만 닫힘(나머지 아홉 열림)", cs.only_open(*OTHERS_OF_TEN))):
            with self.subTest(world=label), world:
                spy = self.Spy()
                with self.assertRaises(AppError) as caught:
                    blogs_api.list_my_blogs(spy, "CANARY_" + "TOKEN_" + "abcdef")
                self.assertEqual(caught.exception.code, "NETWORK_DISABLED")
                self.assertEqual(spy.calls, [], "접속 클라이언트를 한 번도 부르지 않았다")

    def test_the_gate_in_the_connection_part_is_the_read_use_that_needs_no_write_switch(self):
        self.assertEqual(blogs_api.USE, "blogger_read")
        with cs.only_open(LOGIN):
            capabilities.require_net(blogs_api.USE, "시험")                  # 예외 없이 지난다
        with cs.only_open("EXTERNAL_WRITE", "NET_BLOGGER_DRAFT"):
            with self.assertRaises(AppError) as caught:
                capabilities.require_net(blogs_api.USE, "시험")
            self.assertEqual(caught.exception.code, "NETWORK_DISABLED")


if __name__ == "__main__":
    unittest.main()
