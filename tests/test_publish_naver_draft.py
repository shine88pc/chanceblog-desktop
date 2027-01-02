"""네이버 초안 임시저장 — 요청·응답 안전 가드와 서비스 흐름 시험(D-1220). 네트워크·브라우저 없음."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import service_support as ss  # noqa: E402

from chanceblog_desktop.content.profiles import NaverProfile  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.publish import naver_draft as contract  # noqa: E402
from chanceblog_desktop.render.naver import build_package  # noqa: E402
from chanceblog_desktop.service import naver_draft, projects, review  # noqa: E402

BLOG_URL = "https://blog.naver.com/exampleaaa/1"


def snapshot(root):
    root = Path(root)
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(root.rglob("*")) if path.is_file()}


def a_package(body="### 전기요금 줄이기\n\n전기요금을 아끼는 방법입니다."):
    profile = NaverProfile("naver_a", "블로그 에이", "https://blog.naver.com/exampleaaa", default_tags=("생활",), min_chars=10, max_chars=20000)
    return build_package(profile, title="에너지 절약 5가지", body=body, tags=("에너지",))


class ContractTest(unittest.TestCase):
    def test_only_the_draft_save_action_is_allowed(self):
        self.assertEqual(contract.guard_action("draft_save"), "draft_save")
        for action in ("publish", "publish_now", "save_and_publish", "submit", "", None, 1):
            with self.subTest(action=action), self.assertRaises(AppError) as caught:
                contract.guard_action(action)
            self.assertEqual(caught.exception.code, "NAVER_DRAFT_BLOCKED")

    def test_request_from_package_has_only_draft_save_keys_and_no_publish_flag(self):
        request = contract.from_package(a_package())
        mapping = request.to_mapping()
        self.assertEqual(set(mapping), contract.REQUEST_KEYS)
        self.assertEqual(mapping["action"], "draft_save")
        self.assertEqual(mapping["blog_key"], "naver_a")
        self.assertEqual(mapping["tags"], ("생활", "에너지"))
        self.assertNotIn("publish", mapping)
        self.assertNotIn("에너지 절약", repr(request), "제목은 repr 에 나오지 않는다")

    def test_request_rejects_wrong_package_and_empty_values(self):
        with self.assertRaises(AppError) as caught:
            contract.from_package(object())
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        for args in (("naver_c", "제목", "<p>본</p>", "본", (), ""), ("naver_a", "", "<p>본</p>", "본", (), ""), ("naver_a", "제목", "", "본", (), ""),
                     ("naver_a", "제목", "<p>본</p>", "본", "태그", ""), ("naver_a", "제목", "<p>본</p>", "본", (1,), "")):
            with self.subTest(args=args), self.assertRaises(AppError) as caught:
                contract.DraftRequest(*args)
            self.assertEqual(caught.exception.code, "CONTENT_INVALID")

    def test_a_secret_shape_in_the_package_stops_before_sending(self):
        with self.assertRaises(AppError) as caught:
            contract.from_package(a_package(body=f"### 전기요금\n\n{ss.KEY} 를 넣었습니다."))
        self.assertEqual(caught.exception.code, "DRAFT_SECRET_FOUND")
        self.assertNotIn(ss.KEY, repr(caught.exception))
        self.assertNotIn(ss.KEY, caught.exception.rendered().message)

    def test_receipt_accepts_only_draft_state_and_safe_url(self):
        receipt = contract.validate_receipt({"state": "draft", "draft_id": "draft-1", "url": BLOG_URL})
        self.assertEqual((receipt.state, receipt.draft_id, receipt.url), ("DRAFT", "draft-1", BLOG_URL))
        without_url = contract.validate_receipt({"state": "DRAFT", "draft_id": "draft_2"})
        self.assertEqual(without_url.url, "")
        odd_url = contract.validate_receipt({"state": "DRAFT", "draft_id": "draft_2", "url": "http://example.com/x"})
        self.assertEqual(odd_url.url, "", "안전하지 않은 주소는 담지 않는다")

    def test_receipt_refuses_published_unknown_and_malformed_answers(self):
        cases = ({"state": "LIVE", "draft_id": "draft-1"}, {"state": "PUBLISHED", "draft_id": "draft-1"}, {"state": "SCHEDULED", "draft_id": "draft-1"},
                 {"state": "UNKNOWN", "draft_id": "draft-1"}, {"state": "DRAFT"}, {"state": "DRAFT", "draft_id": "draft 1"},
                 {"state": "DRAFT", "draft_id": "draft-1", "extra": 1}, {"draft_id": "draft-1"}, {"state": 1, "draft_id": "draft-1"}, ["DRAFT"], None)
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(AppError) as caught:
                contract.validate_receipt(raw)
            self.assertEqual(caught.exception.code, "NAVER_DRAFT_BLOCKED")

    def test_receipt_repr_hides_the_url(self):
        receipt = contract.validate_receipt({"state": "DRAFT", "draft_id": "draft-1", "url": BLOG_URL})
        self.assertNotIn(BLOG_URL, repr(receipt))


class ServiceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.ctx = ss.make_ctx(self.tmp, repo="")
        ss.naver_profiles(self.ctx)
        self.project_id = projects.new_project(self.ctx, "에너지 절약 습관", ss.ko_text()).project_id

    def ready(self):
        review.request_review(self.ctx, self.project_id, "naver_a")
        review.grant_approval(self.ctx, self.project_id, "naver_a", similarity_approved=True)

    def transport_with(self, raw, calls=None):
        def send(mapping):
            if calls is not None:
                calls.append(dict(mapping))
            return raw
        return send

    def test_approved_package_is_sent_as_draft_only_and_nothing_else_is_written(self):
        self.ready()
        calls = []
        before = snapshot(self.ctx.workspace.root)
        result = naver_draft.save_draft(self.ctx, self.project_id, "naver_a", confirmed=True,
                                        transport=self.transport_with({"state": "DRAFT", "draft_id": "draft-1", "url": BLOG_URL}, calls))
        self.assertEqual((result.state, result.draft_id, result.url, result.blog), ("DRAFT", "draft-1", BLOG_URL, "naver_a"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["action"], "draft_save")
        self.assertEqual(set(calls[0]), contract.REQUEST_KEYS)
        self.assertNotIn("publish", calls[0])
        self.assertEqual(snapshot(self.ctx.workspace.root), before, "임시저장 흐름은 이 PC 의 글 상태·파일을 바꾸지 않는다")

    def test_missing_transport_fails_clearly_without_sending_anything(self):
        self.ready()
        for transport in (None, object(), 3):
            with self.subTest(transport=transport), self.assertRaises(AppError) as caught:
                naver_draft.save_draft(self.ctx, self.project_id, "naver_a", confirmed=True, transport=transport)
            self.assertEqual(caught.exception.code, "NAVER_DRAFT_UNAVAILABLE")

    def test_an_adapter_object_with_save_draft_method_is_accepted(self):
        self.ready()

        class Adapter:
            def __init__(self):
                self.seen = []

            def save_draft(self, mapping):
                self.seen.append(mapping)
                return {"state": "DRAFT", "draft_id": "draft-9", "url": ""}

        adapter = Adapter()
        result = naver_draft.save_draft(self.ctx, self.project_id, "naver_a", confirmed=True, transport=adapter)
        self.assertEqual(result.draft_id, "draft-9")
        self.assertEqual(adapter.seen[0]["action"], "draft_save")

    def test_confirmation_and_review_approval_are_required_before_calling_transport(self):
        calls = []
        sender = self.transport_with({"state": "DRAFT", "draft_id": "draft-1"}, calls)
        with self.assertRaises(AppError) as caught:
            naver_draft.save_draft(self.ctx, self.project_id, "naver_a", confirmed=False, transport=sender)
        self.assertEqual(caught.exception.code, "CONFIRMATION_REQUIRED")
        review.request_review(self.ctx, self.project_id, "naver_a")                   # 검토 중 — 승인 전
        with self.assertRaises(AppError) as caught:
            naver_draft.save_draft(self.ctx, self.project_id, "naver_a", confirmed=True, transport=sender)
        self.assertEqual(caught.exception.code, "STATUS_TRANSITION_INVALID")
        self.assertEqual(calls, [])

    def test_published_or_malformed_receipt_is_not_counted_as_success(self):
        self.ready()
        for raw in ({"state": "LIVE", "draft_id": "draft-1"}, {"state": "DRAFT", "draft_id": "bad id"}, {}):
            with self.subTest(raw=raw), self.assertRaises(AppError) as caught:
                naver_draft.save_draft(self.ctx, self.project_id, "naver_a", confirmed=True, transport=self.transport_with(raw))
            self.assertEqual(caught.exception.code, "NAVER_DRAFT_BLOCKED")

    def test_transport_app_errors_pass_through_and_other_errors_become_unavailable(self):
        self.ready()

        def refused(_mapping):
            raise AppError("NETWORK_DISABLED", {"작업": "시험 연결"})

        with self.assertRaises(AppError) as caught:
            naver_draft.save_draft(self.ctx, self.project_id, "naver_a", confirmed=True, transport=refused)
        self.assertEqual(caught.exception.code, "NETWORK_DISABLED")

        def broken(_mapping):
            raise RuntimeError("C:\\비밀경로")

        with self.assertRaises(AppError) as caught:
            naver_draft.save_draft(self.ctx, self.project_id, "naver_a", confirmed=True, transport=broken)
        self.assertEqual(caught.exception.code, "NAVER_DRAFT_UNAVAILABLE")
        self.assertIn("RuntimeError", caught.exception.detail)
        self.assertNotIn("비밀경로", caught.exception.detail)
        self.assertNotIn("비밀경로", caught.exception.rendered().message)

    def test_wrong_blog_is_refused(self):
        with self.assertRaises(AppError) as caught:
            naver_draft.save_draft(self.ctx, self.project_id, "blogger_ko", confirmed=True, transport=self.transport_with({}))
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")


if __name__ == "__main__":
    unittest.main()
