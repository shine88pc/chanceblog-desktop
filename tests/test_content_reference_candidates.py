"""글감 레퍼런스 후보 고르기(순수 규칙) 시험 — D-1221. 네트워크·파일 없음."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from chanceblog_desktop.content import reference_candidates as rc  # noqa: E402


class TermsTest(unittest.TestCase):
    def test_topic_and_keywords_become_terms_without_duplicates_or_short_words(self):
        terms = rc.terms_of("에너지 절약 팁", ("전기요금", "절약"))
        self.assertEqual(terms, ("에너지 절약 팁", "에너지", "절약", "전기요금"))

    def test_terms_fold_compatibility_characters_case_and_spaces(self):
        terms = rc.terms_of("ＡＩ 활용", ("Energy Saving",))
        self.assertEqual(terms, ("ai 활용", "ai", "활용", "energy saving", "energy", "saving"))

    def test_only_two_char_terms_and_a_bounded_count(self):
        self.assertEqual(rc.terms_of("집", ("a", "집밥")), ("집밥",))
        words = tuple(f"낱말{i:02d}" for i in range(30))
        self.assertEqual(len(rc.terms_of("주제없음", words)), rc.MAX_TERMS)

    def test_non_text_and_missing_values_are_ignored(self):
        self.assertEqual(rc.terms_of(None, (None, 3, "전기요금")), ("전기요금",))
        self.assertEqual(rc.terms_of("", ()), ())


class SuggestTest(unittest.TestCase):
    def refs(self):
        return (rc.ReferenceText("bbbbbbbb", "전기요금 줄이는 생활 습관", "전기요금과 에너지 절약 이야기입니다."),
                rc.ReferenceText("aaaaaaaa", "여름철 건강", "물을 많이 마시고 에너지 절약을 실천하세요."),
                rc.ReferenceText("cccccccc", "요리 레시피", "간단한 저녁 메뉴입니다."))

    def links(self):
        return (rc.ReferenceLink("dddddddd", "전기요금 계산", "https://example.com/bill"),
                rc.ReferenceLink("eeeeeeee", "회사 안내", "https://example.com/energy/guide"),
                rc.ReferenceLink("ffffffff", "관계없는 링크", "https://example.org/other"))

    def test_matching_references_and_links_are_ranked_by_score(self):
        found = rc.suggest("전기요금 절약", (), self.refs(), self.links())
        self.assertEqual([(item.kind, item.item_id) for item in found],
                         [("reference", "bbbbbbbb"), ("link", "dddddddd"), ("reference", "aaaaaaaa")])
        self.assertEqual(found[0].reasons, (rc.REASON_TITLE, rc.REASON_BODY))
        self.assertIn(rc.REASON_ALIAS, found[1].reasons)
        self.assertEqual(found[2].reasons, (rc.REASON_BODY,))

    def test_url_matches_when_alias_does_not_and_bad_links_are_skipped(self):
        links = (rc.ReferenceLink("11111111", "안내", "https://example.com/energy/guide"),
                 rc.ReferenceLink("22222222", "위험", "http://127.0.0.1/energy"))
        found = rc.suggest("energy", (), (), links)
        self.assertEqual([(item.item_id, item.reasons) for item in found], [("11111111", (rc.REASON_URL,))])

    def test_limit_dedupe_and_order_are_stable(self):
        found = rc.suggest("전기요금 절약", (), self.refs(), self.links(), limit=2)
        self.assertEqual(len(found), 2)
        first = rc.suggest("전기요금 절약", (), self.refs(), self.links(), limit=2)
        self.assertEqual(found, first)
        with self.assertRaises(ValueError):
            rc.suggest("전기요금", (), self.refs(), (), limit=0)
        with self.assertRaises(ValueError):
            rc.suggest("전기요금", (), self.refs(), (), limit=True)

    def test_nothing_matches_or_no_terms_gives_no_candidates(self):
        self.assertEqual(rc.suggest("전기요금", (), self.refs(), self.links(), limit=1)[0].item_id, "bbbbbbbb")
        self.assertEqual(rc.suggest("우주 여행", (), self.refs(), self.links()), ())
        self.assertEqual(rc.suggest("", (), self.refs(), self.links()), ())

    def test_candidate_does_not_expose_body_or_title_in_repr_and_dict_has_no_body(self):
        found = rc.suggest("전기요금 절약", (), self.refs(), self.links())
        shown = repr(found[0]) + repr(rc.ReferenceText("aaaaaaaa", "비밀 제목", "비밀 본문"))
        self.assertNotIn("비밀", shown)
        self.assertNotIn("전기요금과", shown)
        self.assertNotIn("body", found[0].to_dict())

    def test_urls_of_returns_https_link_urls_only_without_duplicates(self):
        candidates = (rc.Candidate(rc.KIND_LINK, "aaaaaaaa", "하나", "https://example.com/a", 5, ("x",), ()),
                      rc.Candidate(rc.KIND_LINK, "bbbbbbbb", "둘", "http://example.com/b", 5, ("x",), ()),
                      rc.Candidate(rc.KIND_LINK, "cccccccc", "셋", "https://example.com/a", 5, ("x",), ()),
                      rc.Candidate(rc.KIND_REFERENCE, "dddddddd", "참고", "", 5, ("x",), ()))
        self.assertEqual(rc.urls_of(candidates), ("https://example.com/a",))


if __name__ == "__main__":
    unittest.main()
