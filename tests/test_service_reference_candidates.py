"""글감 레퍼런스 후보 제안(서비스) 시험 — D-1221. 네트워크 없음, 임시 저장소."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import service_support as ss  # noqa: E402

from chanceblog_desktop.content import draft_options  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import reference_candidates, reference_links, references  # noqa: E402


def snapshot(root):
    root = Path(root)
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(root.rglob("*")) if path.is_file()}


class ReferenceCandidateServiceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.ctx = ss.make_ctx(self.tmp, repo="")

    def add_samples(self):
        first = references.add_reference(self.ctx, title="전기요금 줄이는 생활 습관", body="전기요금과 에너지 절약 이야기입니다.")
        references.add_reference(self.ctx, title="여름철 건강", body="물을 많이 마시고 에너지 절약을 실천하세요.")
        references.add_reference(self.ctx, title="요리 레시피", body="간단한 저녁 메뉴입니다.")
        link = reference_links.add_link(self.ctx, alias="전기요금 계산", url="https://example.com/bill")
        reference_links.add_link(self.ctx, alias="에너지 안내", url="http://example.com/energy")
        return first.ref_id, link.link_id

    def test_suggest_reads_local_stores_without_writing_and_returns_ranked_candidates(self):
        ref_id, link_id = self.add_samples()
        before = snapshot(self.ctx.workspace.root)
        found = reference_candidates.suggest(self.ctx, "전기요금 절약")
        self.assertEqual(snapshot(self.ctx.workspace.root), before, "제안은 읽기만 한다")
        self.assertEqual(found.reference_count, 3)
        self.assertEqual(found.link_count, 2)
        ids = [(item.kind, item.item_id) for item in found.candidates]
        self.assertIn(("reference", ref_id), ids)
        self.assertIn(("link", link_id), ids)
        self.assertEqual(found.urls, ("https://example.com/bill",), "초안 참고 URL 에는 공개 https 주소만 담는다")

    def test_suggest_for_draft_fills_reference_urls_and_keeps_existing_ones_first(self):
        self.add_samples()
        existing = draft_options.DraftOptions(urls=("https://already.example.com/a",))
        result = reference_candidates.suggest_for_draft(self.ctx, "전기요금 절약", options=existing)
        self.assertEqual(result.options.urls[0], "https://already.example.com/a")
        self.assertIn("https://example.com/bill", result.options.urls)
        self.assertEqual(existing.urls, ("https://already.example.com/a",), "원래 선택 입력은 그대로다")

    def test_apply_to_options_merges_without_duplicates_or_over_limit(self):
        urls = tuple(f"https://example.com/{index}" for index in range(draft_options.MAX_URLS + 2))
        suggestion = reference_candidates.Suggestion(urls=urls)
        options = reference_candidates.apply_to_options(draft_options.DraftOptions(urls=("https://example.com/0",)), suggestion)
        self.assertEqual(len(options.urls), draft_options.MAX_URLS)
        self.assertEqual(len(set(options.urls)), draft_options.MAX_URLS)
        self.assertEqual(options.urls[0], "https://example.com/0")

    def test_apply_to_options_refuses_other_types(self):
        with self.assertRaises(AppError) as caught:
            reference_candidates.apply_to_options(object(), reference_candidates.Suggestion())
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")

    def test_broken_link_file_is_reported_as_a_note_and_references_still_work(self):
        self.add_samples()
        path = self.ctx.workspace.root / reference_links.FILENAME
        path.write_text("{broken", encoding="utf-8")
        before = snapshot(self.ctx.workspace.root)
        found = reference_candidates.suggest(self.ctx, "전기요금 절약")
        self.assertEqual(snapshot(self.ctx.workspace.root), before)
        self.assertTrue(any("고정 레퍼런스를 읽지 못해" in note for note in found.notes))
        self.assertTrue(found.candidates)
        self.assertTrue(all(item.kind == "reference" for item in found.candidates))
        self.assertEqual(found.urls, ())

    def test_no_reference_at_all_explains_itself_without_creating_files(self):
        before = snapshot(self.ctx.workspace.root)
        found = reference_candidates.suggest(self.ctx, "전기요금 절약")
        self.assertEqual(snapshot(self.ctx.workspace.root), before)
        self.assertEqual(found.candidates, ())
        self.assertTrue(any("등록된 레퍼런스가 아직 없어요" in note for note in found.notes))

    def test_topic_and_keywords_are_checked(self):
        for topic, keywords in (("", ()), ("x" * 201, ()), (None, ()), ("주제", 7), ("주제", tuple("가" for _ in range(21)))):
            with self.subTest(topic=topic, keywords=keywords), self.assertRaises(AppError) as caught:
                reference_candidates.suggest(self.ctx, topic, keywords)
            self.assertEqual(caught.exception.code, "CONTENT_INVALID")

    def test_suggestion_repr_hides_reference_text(self):
        self.add_samples()
        found = reference_candidates.suggest(self.ctx, "전기요금 절약")
        self.assertNotIn("전기요금과 에너지", repr(found))
        self.assertNotIn("https://example.com/bill", repr(found))


if __name__ == "__main__":
    unittest.main()
