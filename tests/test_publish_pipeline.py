"""자동 발행 파이프라인 시험(D-1221) + 글 번호·채널별 발행 이력 원장(중복 발행 방지) — 채널 상한·계약·실패 격리·기본 어댑터의 정직한 실패. 네트워크 없음."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import projects, publish_ledger, publish_pipeline, review  # noqa: E402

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


class LedgerTest(Base):
    """발행 이력 원장 — `글 번호 + 채널` 성공 키로 건너뛰기·실패만 재시도·`force` 명시 시에만 재발행."""

    def ledger_file(self):
        return self.ctx.workspace.journal_dir / publish_ledger.FILE_NAME

    def ledger_data(self):
        return json.loads(self.ledger_file().read_text(encoding="utf-8"))

    def counting(self, seen, fail=None):
        """부른 채널을 `seen` 에 남기고, `fail` 채널은 매번 `NETWORK_DISABLED` 로 실패하는 가짜 어댑터 묶음."""
        def make(target):
            def adapter(ctx, request):
                seen.append(request.target)
                if target == fail:
                    raise AppError("NETWORK_DISABLED", {"작업": f"{target} 시험 작업"})
                return publish_pipeline.ChannelResult(request.target, request.family, request.mode, True, "OK", f"https://example.com/{target}", "완료했어요")
            return adapter
        return {target: make(target) for target in publish_pipeline.TARGETS}

    def test_rerun_after_one_failure_skips_the_two_succeeded_and_retries_only_the_failed(self):
        targets = ("github_pages", "blogger_ko", "naver_a")
        first_seen, second_seen = [], []
        first = publish_pipeline.run_pipeline(self.ctx, "abc123", targets, confirmed=True, adapters=self.counting(first_seen, fail="blogger_ko"))
        self.assertEqual((first.ok, first.succeeded, first.failed, first.skipped), (False, 2, 1, 0))
        self.assertEqual(first_seen, list(targets))
        data = self.ledger_data()
        self.assertEqual(data["schema"], publish_ledger.SCHEMA)
        records = data["entries"]["abc123"]
        self.assertEqual(records["github_pages"]["status"], "published")
        self.assertEqual(records["naver_a"]["status"], "published")
        self.assertEqual(records["blogger_ko"]["status"], "failed", "실패는 성공 키로 적지 않는다")
        self.assertEqual(records["blogger_ko"]["published_at"], "")
        self.assertEqual(records["blogger_ko"]["last_failure"]["error_code"], "NETWORK_DISABLED")
        self.assertTrue(records["blogger_ko"]["last_failure"]["message"])
        self.assertIsNone(records["github_pages"]["last_failure"], "성공만 한 채널에는 실패 이력이 없다")
        # 재실행 — 성공한 둘은 건너뛰고 실패한 하나만 다시 시도한다
        second = publish_pipeline.run_pipeline(self.ctx, "abc123", targets, confirmed=True, adapters=self.counting(second_seen))
        self.assertEqual(second_seen, ["blogger_ko"], "성공한 채널은 어댑터를 다시 부르지 않는다")
        self.assertEqual((second.ok, second.succeeded, second.failed, second.skipped), (True, 1, 0, 2))
        by_target = {item.target: item for item in second.results}
        for skipped in ("github_pages", "naver_a"):
            self.assertEqual((by_target[skipped].ok, by_target[skipped].status, by_target[skipped].skipped), (True, "SKIPPED_ALREADY_PUBLISHED", True))
            self.assertEqual(by_target[skipped].link, f"https://example.com/{skipped}", "성공 때 남긴 안전한 주소를 그대로 보인다")
            self.assertIn("건너뜀", second.summary_text)
        self.assertEqual((by_target["blogger_ko"].ok, by_target["blogger_ko"].status, by_target["blogger_ko"].skipped), (True, "OK", False))
        self.assertEqual(second.to_dict()["skipped"], 2)
        after = self.ledger_data()["entries"]["abc123"]["blogger_ko"]
        self.assertEqual(after["status"], "published")
        self.assertEqual(after["last_failure"]["error_code"], "NETWORK_DISABLED", "앞선 실패 이력은 성공 뒤에도 남는다")
        self.assertIn("성공 1개 · 실패 0개 · 건너뜀 2개", second.summary_text)

    def test_an_already_published_channel_is_skipped_on_rerun(self):
        seen = []
        adapters = self.counting(seen)
        first = publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters=adapters)
        self.assertEqual((first.ok, first.succeeded, first.skipped), (True, 1, 0))
        second = publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters=adapters)
        self.assertEqual(seen, ["github_pages"], "두 번째 실행에서는 어댑터를 부르지 않는다")
        self.assertEqual((second.ok, second.succeeded, second.failed, second.skipped), (True, 0, 0, 1))
        self.assertEqual(second.results[0].status, publish_pipeline.STATUS_SKIPPED)
        self.assertTrue(second.results[0].to_dict()["skipped"])

    def test_a_failed_channel_is_retried_on_rerun_until_it_succeeds(self):
        seen = []
        adapters = self.counting(seen, fail="blogger_en")
        for expected in ("failed", "failed"):
            report = publish_pipeline.run_pipeline(self.ctx, "abc123", ("blogger_en",), confirmed=True, adapters=adapters)
            self.assertEqual(report.results[0].error_code, "NETWORK_DISABLED")
            self.assertEqual(self.ledger_data()["entries"]["abc123"]["blogger_en"]["status"], expected)
        self.assertEqual(seen, ["blogger_en", "blogger_en"], "실패한 채널은 다시 시도한다")
        good_seen = []
        final = publish_pipeline.run_pipeline(self.ctx, "abc123", ("blogger_en",), confirmed=True, adapters=self.counting(good_seen))
        self.assertEqual((final.ok, final.succeeded, final.skipped), (True, 1, 0))
        self.assertEqual(good_seen, ["blogger_en"], "실패 뒤 다시 시도해 성공한다")
        self.assertEqual(publish_pipeline.run_pipeline(self.ctx, "abc123", ("blogger_en",), confirmed=True, adapters=self.counting(good_seen)).skipped, 1)
        self.assertEqual(good_seen, ["blogger_en"], "성공한 뒤에는 다시 보내지 않는다")

    def test_force_true_republishes_while_other_truthy_values_keep_the_duplicate_guard(self):
        seen = []
        adapters = self.counting(seen)
        publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters=adapters)
        for truthy in (1, "yes", "true", [1]):
            with self.subTest(force=truthy):
                report = publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters=adapters, force=truthy)
                self.assertEqual(report.skipped, 1, "`force` 는 정확히 True 일 때만 허용한다")
        self.assertEqual(seen, ["github_pages"])
        forced = publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters=adapters, force=True)
        self.assertEqual((forced.succeeded, forced.skipped), (1, 0))
        self.assertEqual(seen, ["github_pages", "github_pages"])

    def test_a_different_draft_id_or_channel_is_treated_independently(self):
        seen = []
        adapters = self.counting(seen)
        publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters=adapters)
        publish_pipeline.run_pipeline(self.ctx, "def456", ("github_pages",), confirmed=True, adapters=adapters)
        publish_pipeline.run_pipeline(self.ctx, "abc123", ("blogger_ko",), confirmed=True, adapters=adapters)
        self.assertEqual(seen, ["github_pages", "github_pages", "blogger_ko"], "글 번호나 채널이 다르면 독립이다")
        again = publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters=adapters)
        self.assertEqual(again.skipped, 1)
        self.assertEqual(seen, ["github_pages", "github_pages", "blogger_ko"])
        entries = self.ledger_data()["entries"]
        self.assertEqual(set(entries["abc123"]), {"github_pages", "blogger_ko"})
        self.assertEqual(set(entries["def456"]), {"github_pages"})

    def test_a_corrupt_or_wrong_ledger_stops_before_any_channel_is_called(self):
        path = self.ledger_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        good = json.dumps({"schema": 1, "entries": {"abc123": {"github_pages": {"status": "published", "published_at": "", "result_status": "OK", "link": "", "last_failure": None}}}})
        for raw in ("{ not json", json.dumps(["x"]), json.dumps({"schema": 2, "entries": {}}), json.dumps({"schema": 1, "entries": []}), good,
                    json.dumps({"schema": 1, "entries": {"abc123": {"github_pages": {"status": "ok"}}}})):
            with self.subTest(raw=raw[:40]):
                path.write_text(raw, encoding="utf-8")
                seen = []
                with self.assertRaises(AppError) as caught:
                    publish_pipeline.run_pipeline(self.ctx, "abc123", ("github_pages",), confirmed=True, adapters=self.counting(seen))
                self.assertEqual(caught.exception.code, "SETTINGS_INVALID")
                self.assertEqual(seen, [], "원장이 이상하면 아무것도 보내지 않는다")
                self.assertEqual(path.read_text(encoding="utf-8"), raw, "원장 파일은 고치지 않는다")

    def test_ledger_keeps_failure_reason_but_never_the_body_or_success_key_for_failures(self):
        def adapter(ctx, request):
            return publish_pipeline.ChannelResult(request.target, request.family, request.mode, False, "FAILED", "", "보내지 못했어요", "CHECK_FAILED")
        report = publish_pipeline.run_pipeline(self.ctx, "abc123", ("naver_b",), confirmed=True, adapters={"naver_b": adapter})
        self.assertFalse(report.ok)
        text = self.ledger_file().read_text(encoding="utf-8")
        record = json.loads(text)["entries"]["abc123"]["naver_b"]
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["published_at"], "")
        self.assertEqual(record["last_failure"]["error_code"], "CHECK_FAILED")
        self.assertEqual(record["last_failure"]["message"], "보내지 못했어요")
        self.assertNotIn("published", text.replace("\"published_at\"", ""), "실패만 있는 기록에는 성공 키가 없다")


class NaverGuardWithLedgerTest(Base):
    def ready_naver(self):
        ss.naver_profiles(self.ctx)
        project_id = projects.new_project(self.ctx, "에너지 절약 습관", ss.ko_text()).project_id
        review.request_review(self.ctx, project_id, "naver_a")
        review.grant_approval(self.ctx, project_id, "naver_a", similarity_approved=True)
        return project_id

    def test_naver_real_publish_is_still_blocked_and_not_recorded_as_a_success(self):
        project_id = self.ready_naver()
        calls = []

        def published_answer(mapping):
            calls.append(dict(mapping))
            return {"state": "PUBLISHED", "draft_id": "draft-1"}

        report = publish_pipeline.run_pipeline(self.ctx, project_id, ("naver_a",), confirmed=True, naver_transport=published_answer)
        result = report.results[0]
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, "NAVER_DRAFT_BLOCKED")
        self.assertEqual(result.mode, "draft_only")
        self.assertEqual(calls[0]["action"], "draft_save", "네이버는 임시저장 요청 하나뿐이다")
        ledger = json.loads((self.ctx.workspace.journal_dir / publish_ledger.FILE_NAME).read_text(encoding="utf-8"))
        self.assertEqual(ledger["entries"][project_id]["naver_a"]["status"], "failed", "발행 응답을 성공 키로 적지 않는다")
        # 실패로 남았으니 다음 실행에서 다시 시도한다 — 이번에는 초안으로 저장돼 성공
        good_calls = []

        def draft_answer(mapping):
            good_calls.append(dict(mapping))
            return {"state": "DRAFT", "draft_id": "draft-1", "url": BLOG_URL}

        retried = publish_pipeline.run_pipeline(self.ctx, project_id, ("naver_a",), confirmed=True, naver_transport=draft_answer)
        self.assertTrue(retried.ok)
        self.assertEqual((retried.results[0].status, retried.results[0].mode), ("DRAFT", "draft_only"))
        self.assertEqual(good_calls[0]["action"], "draft_save")
        self.assertNotIn("publish", good_calls[0])
        # 성공한 뒤에는 다시 보내지 않는다
        third_calls = []
        third = publish_pipeline.run_pipeline(self.ctx, project_id, ("naver_a",), confirmed=True, naver_transport=lambda m: third_calls.append(dict(m)) or {"state": "DRAFT", "draft_id": "draft-1"})
        self.assertEqual((third.skipped, third_calls), (1, []))
        self.assertEqual(third.results[0].status, publish_pipeline.STATUS_SKIPPED)


if __name__ == "__main__":
    unittest.main()
