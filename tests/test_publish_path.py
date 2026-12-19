"""발행 경로(결정 D-1177) 시험 — 승인 전 실행 0, 네이버 반자동, Blogger·Pages 초안/새 가지까지만. 네트워크 없음(가짜 핸들러)."""
import json
import sys
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import publish_path, telegram  # noqa: E402
from chanceblog_desktop.telegram import core  # noqa: E402


def decision(target, mode="", approved=True, draft="abc123"):
    plan = publish_path.plan_publish(draft, target, mode)
    return core.Decision("0" * 16, "publish_prepare", plan.summary, approved, plan.payload)


class PlanTest(unittest.TestCase):
    def test_naver_is_always_semi_auto(self):
        for mode in ("", "semi_auto", "draft_only", "approve_then_publish"):
            plan = publish_path.plan_publish("abc123", "naver_a", mode)
            self.assertEqual(plan.publish_mode, "semi_auto")
            self.assertIn("직접 누르셔야", plan.summary)
        self.assertTrue(publish_path.plan_publish("abc123", "naver_b", "approve_then_publish").downgraded)

    def test_blogger_and_pages_are_draft_only(self):
        for target in ("blogger_en", "blogger_ko", "github_pages"):
            plan = publish_path.plan_publish("abc123", target, "approve_then_publish")
            self.assertEqual(plan.publish_mode, "draft_only", target)
            self.assertTrue(plan.downgraded, target)
            self.assertIn("공개", plan.summary)

    def test_invalid_target_mode_and_id_refused(self):
        for args in (("abc123", "tistory"), ("abc123", "naver_a", "auto"), ("", "naver_a"), ("a b", "naver_a")):
            with self.assertRaises(AppError):
                publish_path.plan_publish(*args)

    def test_switches_stay_off(self):
        opened = {"NET_AI_ASSIST", "NET_TELEGRAM", "NET_NAVER_APIHUB"}   # D-1179 연결 시험 셋만 켜져 있다
        for name in capabilities.SWITCH_NAMES:
            self.assertIs(getattr(capabilities, name), name in opened, name)


class ExecuteTest(unittest.TestCase):
    def handlers(self, calls):
        def make(target):
            def handler(ctx, plan):
                calls.append((target, plan.publish_mode))
                return publish_path.PublishResult(True, target, plan.publish_mode, "READY", plan.next_step,
                                                  copy_text="본문 비밀 아님")
            return handler
        return {target: make(target) for target in publish_path.TARGETS}

    def test_approved_decision_executes_once_with_normalized_mode(self):
        calls = []
        result = publish_path.execute_decision(None, decision("naver_a", "approve_then_publish"),
                                               handlers=self.handlers(calls))
        self.assertTrue(result.executed)
        self.assertEqual(calls, [("naver_a", "semi_auto")])          # 승인 있어도 자동 게재 아님

    def test_tampered_payload_cannot_raise_the_ceiling(self):
        calls = []
        raw = core.Decision("1" * 16, "publish_prepare", "x", True,
                            (("intent", "publish_prepare"), ("draft_id", "abc123"),
                             ("target_blog", "blogger_ko"), ("publish_mode", "approve_then_publish")))
        publish_path.execute_decision(None, raw, handlers=self.handlers(calls))
        self.assertEqual(calls, [("blogger_ko", "draft_only")])     # 공개 발행으로 부풀릴 수 없음

    def test_rejected_and_other_kinds_execute_nothing(self):
        calls = []
        rejected = publish_path.execute_decision(None, decision("github_pages", approved=False),
                                                 handlers=self.handlers(calls))
        other = publish_path.execute_decision(
            None, core.Decision("2" * 16, "draft_create", "x", True, (("intent", "draft_create"),)),
            handlers=self.handlers(calls))
        self.assertFalse(rejected.executed)
        self.assertFalse(other.executed)
        self.assertEqual(calls, [])                                  # 승인 전·반려 시 쓰기 0건

    def test_execute_decisions_skips_other_kinds(self):
        calls = []
        results = publish_path.execute_decisions(
            None, [core.Decision("3" * 16, "draft_create", "x", True, ()),
                   decision("blogger_en")], handlers=self.handlers(calls))
        self.assertEqual(len(results), 1)
        self.assertEqual(calls, [("blogger_en", "draft_only")])

    def test_result_text_has_no_copy_body(self):
        result = publish_path.PublishResult(True, "naver_a", "semi_auto", "READY_TO_COPY",
                                            publish_path.plan_publish("abc123", "naver_a").next_step,
                                            copy_text="복사용 본문")
        text = publish_path.result_text(result)
        self.assertNotIn("복사용 본문", text)
        self.assertIn("직접 눌러", text)


class TelegramLinkTest(unittest.TestCase):
    def test_natural_publish_prepare_pending_is_normalized_and_not_executed(self):
        state = core.State(allowed_chat_ids=(111,))
        raw = json.dumps({"intent": "publish_prepare", "confidence": 0.9,
                          "params": {"draft_id": "abc123", "target_blog": "naver_a",
                                     "publish_mode": "approve_then_publish"},
                          "missing": [], "summary_ko": "발행해 줘"}, ensure_ascii=False)
        update = core.Update(1, 111, "private", text="이 글 네이버에 발행해줘", date=1000.0)
        actions, decisions = telegram._handle(None, state, update, 1000.0,
                                              lambda prompt: raw, publish_path.TARGETS, publish_path.NAVER_TARGETS)
        self.assertEqual(decisions, [])                              # 승인 전 실행 없음
        pending = next(iter(state.pending.values()))
        self.assertEqual(dict(pending.payload)["publish_mode"], "semi_auto")
        self.assertIn("직접 누르셔야", pending.summary)
        self.assertTrue(actions[0].command_id)

    def test_request_approval_refused_while_telegram_switch_off(self):
        with mock.patch.object(capabilities, "NET_TELEGRAM", False), self.assertRaises(AppError):
            publish_path.request_publish_approval(None, "abc123", "blogger_ko")


if __name__ == "__main__":
    unittest.main()
