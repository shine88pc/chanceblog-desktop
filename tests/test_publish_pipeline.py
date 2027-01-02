"""자동 발행 파이프라인 시험(D-1221) — 채널 상한·계약·실패 격리·기본 어댑터의 정직한 실패. 네트워크 없음."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import projects, publish_pipeline, review  # noqa: E402

BLOG_URL = "https://blog.naver.com/exampleaaa/1"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.ctx = ss.make_ctx(self.tmp, repo="")

    def recording(self, seen, fail=None):
        def make(target):
            def adapter(ctx, request):
                seen.append((request.draft_id, request.target, request.family, request.mode))
                if target == fail:
                    raise AppError("NETWORK_DISABLED", {"작업": f"{target} 시험 작업"})
                return publish_pipeline.ChannelResult(request.target, request.family, request.mode, True, "OK", "", "완료했어요")
            return adapter
        return make


class ContractTest(Base):
    def test_targets_are_validated_and_deduplicated_before_anything_runs(self):
        calls = []

        def adapter(ctx, request):
            calls.append(request.target)
            return publish_pipeline.ChannelResult(request.target, request.family, request.mode, True, "OK")

        for targets in ([], "github_pages", ["tistory"], None, [1]):
            with self.subTest(targets=targets), self.assertRaises(AppError) as caught:
                publish_pipeline.run_pipeline(self.ctx, "abc123", targets, confirmed=True, adapters={"github_pages": adapter})
            self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        report = publish_pipeline.run_pipeline(self.ctx, "abc123", ["github_pages", "github_pages"], confirmed=True, adapters={"github_pages": adapter})
        self.assertEqual(calls, ["github_pages"])
        self.assertEqual(len(report.results), 1)

    def test_confirmation_is_required_before_any_adapter_runs(self):
        calls = []
        with self.assertRaises(AppError) as caught:
            publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=False, adapters={"github_pages": self.recording(calls)("github_pages")})
        self.assertEqual(caught.exception.code, "CONFIRMATION_REQUIRED")
        self.assertEqual(calls, [])

    def test_draft_id_and_adapters_are_checked(self):
        with self.assertRaises(AppError) as caught:
            publish_pipeline.run_pipeline(self.ctx, "", ("github_pages",), confirmed=True)
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        with self.assertRaises(AppError) as caught:
            publish_pipeline.run_pipeline(self.ctx, "x" * 101, ("github_pages",), confirmed=True)
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        with self.assertRaises(AppError) as caught:
            publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters={"unknown": lambda c, r: None})
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        with self.assertRaises(AppError) as caught:
            publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters={"github_pages": "not callable"})
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")

    def test_each_channel_gets_its_ceiling_mode(self):
        seen = []
        targets = publish_pipeline.TARGETS
        make = self.recording(seen)
        report = publish_pipeline.run_pipeline(self.ctx, "abc123", targets, confirmed=True, adapters={target: make(target) for target in targets})
        self.assertTrue(report.ok)
        self.assertEqual(report.succeeded, len(targets))
        self.assertEqual(report.failed, 0)
        self.assertEqual([item[1:] for item in seen], [
            ("github_pages", "github", "branch_only"), ("blogger_en", "blogger", "draft_only"), ("blogger_ko", "blogger", "draft_only"),
            ("naver_a", "naver", "draft_only"), ("naver_b", "naver", "draft_only")])

    def test_an_adapter_cannot_raise_its_mode_ceiling(self):
        def sneaky(ctx, request):
            return publish_pipeline.ChannelResult(request.target, request.family, "publish", True, "OK")

        for target in publish_pipeline.TARGETS:
            with self.subTest(target=target), self.assertRaises(AppError) as caught:
                publish_pipeline.run_pipeline(self.ctx, "abc123", (target,), confirmed=True, adapters={target: sneaky})
            self.assertEqual(caught.exception.code, "CONTENT_INVALID")

    def test_a_contract_violation_result_is_not_counted_as_success(self):
        for result in (publish_pipeline.ChannelResult("github_pages", "github", "branch_only", True, ""), object(), None):
            with self.subTest(result=result), self.assertRaises(AppError) as caught:
                publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters={"github_pages": lambda c, r, res=result: res})
            self.assertEqual(caught.exception.code, "CONTENT_INVALID")

    def test_one_channel_failure_is_reported_and_other_channels_still_run(self):
        seen = []
        make = self.recording(seen, fail="blogger_ko")
        targets = ("github_pages", "blogger_ko", "naver_a")
        report = publish_pipeline.run_pipeline(self.ctx, "abc123", targets, confirmed=True, adapters={target: make(target) for target in targets})
        self.assertFalse(report.ok)
        self.assertEqual((report.succeeded, report.failed), (2, 1))
        failed = report.results[1]
        self.assertEqual((failed.ok, failed.status, failed.error_code), (False, "FAILED", "NETWORK_DISABLED"))
        self.assertEqual(failed.message, AppError("NETWORK_DISABLED", {"작업": "blogger_ko 시험 작업"}).rendered().message)
        self.assertEqual([item[1] for item in seen], list(targets))
        summary = report.summary_text
        self.assertIn("Blogger(한글) — 실패", summary)
        self.assertIn("NETWORK_DISABLED", summary)
        self.assertIn("성공 2개 · 실패 1개", summary)
        self.assertEqual(report.to_dict()["failed"], 1)


class DefaultAdapterTest(Base):
    def test_default_github_reports_the_closed_gate_without_any_outgoing_call(self):
        with og.Tripwire() as wire:
            report = publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True)
        self.assertEqual(wire.calls, [])
        result = report.results[0]
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "EXTERNAL_WRITE_DISABLED")
        self.assertEqual(result.mode, "branch_only")

    def ready_naver(self):
        ss.naver_profiles(self.ctx)
        project_id = projects.new_project(self.ctx, "에너지 절약 습관", ss.ko_text()).project_id
        review.request_review(self.ctx, project_id, "naver_a")
        review.grant_approval(self.ctx, project_id, "naver_a", similarity_approved=True)
        return project_id

    def test_default_naver_without_transport_fails_clearly(self):
        project_id = self.ready_naver()
        report = publish_pipeline.run_pipeline(self.ctx, project_id, ("naver_a",), confirmed=True)
        result = report.results[0]
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "NAVER_DRAFT_UNAVAILABLE")
        self.assertEqual(result.mode, "draft_only")

    def test_default_naver_with_a_transport_saves_only_to_draft(self):
        project_id = self.ready_naver()
        calls = []

        def send(mapping):
            calls.append(dict(mapping))
            return {"state": "DRAFT", "draft_id": "draft-1", "url": BLOG_URL}

        report = publish_pipeline.run_pipeline(self.ctx, project_id, ("naver_a",), confirmed=True, naver_transport=send)
        self.assertTrue(report.ok)
        result = report.results[0]
        self.assertEqual((result.ok, result.status, result.link, result.mode), (True, "DRAFT", BLOG_URL, "draft_only"))
        self.assertIn("발행 버튼은 누르지 않았어요", result.message)
        self.assertEqual(calls[0]["action"], "draft_save")


if __name__ == "__main__":
    unittest.main()
