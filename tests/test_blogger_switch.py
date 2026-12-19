"""Blogger 앱 토글(결정 D-1176) 시험 — 기본 꺼짐, 운영자 확인 뒤에만 켜짐, 손상 파일은 꺼짐(fail-closed), 초안 저장까지만.

지키는 것:
  1) Blogger 소스 상수는 False 그대로이고, 출하 표에는 D-1179 로 켜진 셋만 있다. 앱 토글 기본값도 꺼짐이다.
  2) 켜고 끄기는 확인(`confirmed is True`)이 있어야만 파일(`blogger_switch.json`, 두 칸뿐)에 쓰고, 확인이 없거나 값이 참/거짓이 아니면 아무것도 바꾸지 않는다.
  3) 파일 없음·깨짐·모양 틀림·너무 큼·`on` 이 1 같은 참 비슷한 값은 모두 꺼짐으로 읽고 파일을 고치지 않는다.
  4) 켜면 Blogger 입력·로그인·읽기·초안 저장 관문이 열리고, 전역 외부 쓰기·Pages·공개 주소·업데이트는 그대로 막힌다(D-1179 셋은 Blogger 토글과 무관하게 켜져 있다).
  5) 컨텍스트를 만들 때 저장 값을 읽어 옮기고, 깨진 파일이면 꺼짐으로 되돌린다(이전 값이 새지 않는다).
  6) 실행 중 값을 옮기는 함수(`capabilities.set_blogger_app_enabled`)를 부르는 곳은 `service/blogger_switch.py` 한 곳뿐이다.
  7) 설정 화면 연결 구역은 꺼져 있어도 토글 단추가 보이고, 확인창은 초안까지만·공개와 자동 발행은 켜지지 않음을 말한다. 예시 화면에서는 단추가 꺼져 있다.
네트워크 없이 돈다.
"""
import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE.parent / "packaging"))

import pkgcommon  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import blogger_switch, external  # noqa: E402
from chanceblog_desktop.service.context import make_context  # noqa: E402
from chanceblog_desktop.ui.core import blogger_view, jobs  # noqa: E402
from chanceblog_desktop.ui.core.blogger import BloggerOutcome, SwitchRequest  # noqa: E402
from chanceblog_desktop.ui.core.blogger_fake import FakeBloggerProvider  # noqa: E402

ROOT = HERE.parent
SRC = ROOT / "src" / "chanceblog_desktop"


class SwitchCase(unittest.TestCase):
    def setUp(self):
        self.addCleanup(capabilities.set_blogger_app_enabled, False)
        self.addCleanup(external.unregister, external.KIND_BLOGGER)
        capabilities.set_blogger_app_enabled(False)
        external.unregister(external.KIND_BLOGGER)
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "data"
        self.ctx = make_context(data_dir=str(self.data), env={})
        self.path = blogger_switch.switch_path(self.ctx.workspace)

    def write_raw(self, text):
        self.data.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8")


class DefaultOffTest(SwitchCase):
    def test_source_constants_and_shipped_table_stay_off(self):
        opened = {"NET_AI_ASSIST", "NET_TELEGRAM", "NET_NAVER_APIHUB"}   # D-1179 연결 시험 셋
        for name in capabilities.SWITCH_NAMES:
            self.assertIs(getattr(capabilities, name), name in opened, name)
        self.assertEqual(set(pkgcommon.SHIPPED_OPEN_SWITCHES), opened)
        self.assertFalse(capabilities.blogger_app_enabled())
        self.assertEqual(set(capabilities.open_switch_names()), opened)

    def test_every_net_use_is_refused_while_off(self):
        opened = {"ai_assist", "telegram", "naver_apihub"}              # D-1179 연결 시험 셋만 열려 있다
        for use in capabilities.NET_USES:
            if use in opened:
                capabilities.require_net(use, "시험")
            else:
                with self.subTest(use=use), self.assertRaises(AppError):
                    capabilities.require_net(use, "시험")


class SetSwitchTest(SwitchCase):
    def test_turning_on_needs_confirmation_and_writes_only_two_fields(self):
        with self.assertRaises(AppError) as caught:
            blogger_switch.set_switch(self.ctx, True, confirmed=False)
        self.assertEqual(caught.exception.code, "CONFIRMATION_REQUIRED")
        self.assertFalse(self.path.exists(), "확인 없이는 파일을 만들지 않는다")
        self.assertFalse(capabilities.blogger_app_enabled())

        self.assertTrue(blogger_switch.set_switch(self.ctx, True, confirmed=True))
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"schema": 1, "on": True})
        self.assertTrue(capabilities.blogger_app_enabled())
        self.assertIn("blogger", external.registered_kinds())

        self.assertFalse(blogger_switch.set_switch(self.ctx, False, confirmed=True))
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"schema": 1, "on": False})
        self.assertFalse(capabilities.blogger_app_enabled())
        self.assertNotIn("blogger", external.registered_kinds(), "끄면 Blogger 어댑터 등록도 거둔다")

    def test_non_bool_values_are_refused_without_writing(self):
        for value in (1, "yes", None, [True]):
            with self.subTest(value=repr(value)), self.assertRaises(AppError):
                blogger_switch.set_switch(self.ctx, value, confirmed=True)
        self.assertFalse(self.path.exists())
        self.assertFalse(capabilities.blogger_app_enabled())

    def test_only_blogger_gates_open_while_on(self):
        blogger_switch.set_switch(self.ctx, True, confirmed=True)
        for use in ("blogger_oauth", "blogger_read", "blogger_draft"):
            capabilities.require_net(use, "시험")                        # 예외 없음 — 초안 저장까지만
        for use in ("update_check", "pages_site", "pages_branch"):
            with self.subTest(use=use), self.assertRaises(AppError):
                capabilities.require_net(use, "시험")
        self.assertFalse(capabilities.external_write_enabled(), "전역 외부 쓰기는 열리지 않는다")
        self.assertTrue(capabilities.net_ai_assist_enabled(), "D-1179 셋은 Blogger 토글과 무관하다")
        self.assertTrue(capabilities.net_telegram_enabled(), "D-1179 셋은 Blogger 토글과 무관하다")
        self.assertFalse(capabilities.pages_branch_push_enabled())
        self.assertEqual(set(capabilities.open_switch_names()),
                         {"NET_AI_ASSIST", "NET_TELEGRAM", "NET_NAVER_APIHUB"} | set(capabilities.blogger_app_switch_names()))
        with self.assertRaises(AppError):
            capabilities.require_external_write("시험")

    def test_saved_value_is_loaded_by_a_new_context(self):
        blogger_switch.set_switch(self.ctx, True, confirmed=True)
        capabilities.set_blogger_app_enabled(False)
        make_context(data_dir=str(self.data), env={})
        self.assertTrue(capabilities.blogger_app_enabled(), "다시 열면 저장된 켜짐을 읽는다")


class FailClosedTest(SwitchCase):
    def test_missing_corrupt_and_wrong_shape_files_read_as_off_and_are_untouched(self):
        cases = ("{깨짐", "[]", '{"schema": 2, "on": true}', '{"schema": 1, "on": 1}', '{"schema": 1, "on": "yes"}',
                 '{"schema": 1, "on": true, "extra": 1}', '{"on": true}', "x" * (blogger_switch.MAX_FILE_BYTES + 1))
        for text in cases:
            with self.subTest(text=text[:30]):
                self.write_raw(text)
                self.assertFalse(blogger_switch.read_on(self.path))
                make_context(data_dir=str(self.data), env={})
                self.assertFalse(capabilities.blogger_app_enabled())
                self.assertEqual(self.path.read_text(encoding="utf-8"), text, "읽기는 파일을 고치지 않는다")

    def test_corrupt_file_does_not_keep_a_previous_on_value(self):
        blogger_switch.set_switch(self.ctx, True, confirmed=True)
        self.assertTrue(capabilities.blogger_app_enabled())
        self.write_raw("{깨짐")
        make_context(data_dir=str(self.data), env={})
        self.assertFalse(capabilities.blogger_app_enabled(), "깨진 파일이면 이전 켜짐이 남지 않는다")

    def test_setting_after_corruption_keeps_a_backup_copy(self):
        self.write_raw("{깨짐")
        self.assertTrue(blogger_switch.set_switch(self.ctx, True, confirmed=True))
        backup = self.path.with_name(self.path.name + ".bak")
        self.assertEqual(backup.read_text(encoding="utf-8"), "{깨짐")
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"schema": 1, "on": True})


class SourceRuleTest(unittest.TestCase):
    def test_only_the_switch_service_moves_the_runtime_value(self):
        callers = []
        for path in sorted(SRC.rglob("*.py")):
            rel = path.relative_to(SRC).as_posix()
            if rel == "capabilities.py":
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and ast.unparse(node.func) == "capabilities.set_blogger_app_enabled":
                    callers.append(rel)
        self.assertEqual(callers, ["service/blogger_switch.py"], "실행 중 값을 옮기는 곳은 한 곳뿐이다")

    def test_capabilities_reads_nothing_from_outside(self):
        text = (SRC / "capabilities.py").read_text(encoding="utf-8")
        tree = ast.parse(text)
        body = "\n".join(ast.unparse(node) for node in tree.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)))
        for word in ("environ", "getenv", "open(", "read_text", "read_bytes", "argv", "input("):
            self.assertNotIn(word, body, word)


class StubProvider:
    sample = False

    def __init__(self):
        self.calls = []

    def set_switch(self, request, progress, cancelled):
        self.calls.append(request)
        return BloggerOutcome("switched", "", flags=(("on",) if request.on else ()))


class ControllerTest(SwitchCase):
    def controller(self, provider=None):
        return blogger_view.BloggerController(provider or StubProvider(), jobs.JobRunner())

    def test_off_view_shows_the_toggle_and_the_dialog_says_draft_only(self):
        controller = self.controller()
        view = controller.connection_view()
        self.assertTrue(view["visible"], "꺼져 있어도 연결 구역과 토글 단추가 보인다")
        self.assertEqual(view["state"], "off")
        self.assertFalse(view["switch"]["on"])
        self.assertTrue(view["switch"]["button"]["enabled"])
        self.assertIn("켜기", view["switch"]["button"]["text"])
        dialog = controller.switch_dialog()
        self.assertIn("초안으로만", dialog["body"])
        self.assertIn("공개 발행과 자동 발행은 켜지지 않아요", dialog["body"])
        self.assertIn("AI 가 직접 부르는 기능도 켜지지 않아요", dialog["body"])

    def test_start_without_the_dialog_does_not_call_the_provider(self):
        provider = StubProvider()
        controller = self.controller(provider)
        status, _job = controller.start_switch()
        self.assertEqual(status, "unconfirmed")
        self.assertEqual(provider.calls, [])

    def test_sample_screen_toggle_is_disabled(self):
        controller = self.controller(FakeBloggerProvider())
        view = controller.connection_view()
        self.assertFalse(view["switch"]["button"]["enabled"])
        self.assertIn("예시 화면", view["switch"]["button"]["why"])
        self.assertIsNone(controller.switch_dialog())

    def test_adapter_refuses_an_unconfirmed_request(self):
        from chanceblog_desktop.ui.blogger_adapter import ServiceBloggerProvider
        from chanceblog_desktop.ui.core.blogger import BloggerFailure
        self.data.mkdir(parents=True, exist_ok=True)
        provider = ServiceBloggerProvider(str(self.data))
        with self.assertRaises(BloggerFailure):
            provider.set_switch(SwitchRequest(True, False), lambda *_: None, lambda: False)
        self.assertFalse(self.path.exists(), "확인 없이는 저장하지 않는다")
        outcome = provider.set_switch(SwitchRequest(True, True), lambda *_: None, lambda: False)
        self.assertEqual(outcome.kind, "switched")
        self.assertTrue(capabilities.blogger_app_enabled())
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"schema": 1, "on": True})


if __name__ == "__main__":
    unittest.main()
