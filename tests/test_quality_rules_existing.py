"""AI-4 관문 강화 — 기존 흐름의 판정이 **같은 입력에서 같은 결과**인가(새 표가 기존 판정을 하나도 바꾸지 않았는가).

지키는 것:
  1) `tests/quality_rules_baseline.collect()` 가 지금 나무에서 모은 판정 — Pages 발행 전 검사(`service.gate`)·제목 검사·네이버 복사 패키지의 경고(`render.naver`·`check.profile_options`)·지어내지 않기(`check.claims`)·글 모양 점검(`check.garbage`) —
     이 갈래를 시작한 앱 main `a8001c39` 에서 같은 입력으로 모아 박제한 것(`tests/fixtures/existing_verdicts_a8001c3.json`)과 **글자 그대로** 같다. 이유 코드·경고 문장·글자 수 하나라도 달라지면 빨갛다.
  2) 박제한 입력에는 새 표가 거르는 말('죄송'·'**'·'# '·'후기'·'대박'·코드 블록 …)이 일부러 들어 있다 — 기존 흐름은 그 말에 **여전히 아무 말도 하지 않는다**(새 표는 'AI 결과 검사'에서만 막는다).
  3) 판정을 내는 기존 모듈은 새 모듈(`content/quality_rules`·`service/reply_gate`)을 가져오지 않는다 — 기존 흐름에 새 표를 거는 일은 이 시험과 박제본을 함께 고치는 눈에 띄는 결정이어야 한다.
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality_rules_baseline as baseline  # noqa: E402

from chanceblog_desktop.service import gate  # noqa: E402

ROOT = baseline.ROOT
FROZEN = json.loads((baseline.FIXTURES / "existing_verdicts_a8001c3.json").read_text(encoding="utf-8"))
CURRENT = {}


def setUpModule():
    CURRENT.update(json.loads(json.dumps(baseline.collect())))                # 지금 나무에서 같은 입력으로 다시 모은다(가져올 때가 아니라 시험을 돌릴 때)

# 새 표가 거르지만 기존 Pages 발행 전 검사는 지금도 통과시키는 말(박제본에서 `ok` 가 참인 것)
ONLY_NEW_TABLES_CATCH = ("sorry", "polite_opening", "requested_blog", "next_is_draft", "todo", "bold", "heading_line", "fence")
EXISTING_VERDICT_MODULES = ("service/gate.py", "check/claims.py", "check/garbage.py", "check/profile_options.py", "render/naver.py", "render/pages.py")


class ExistingVerdictsUnchangedTest(unittest.TestCase):
    def test_the_frozen_snapshot_is_the_base_commit_one(self):
        self.assertEqual(FROZEN["_source"], baseline.BASE_COMMIT)
        self.assertRegex(baseline.BASE_COMMIT, r"^[0-9a-f]{40}$")

    def test_both_collect_the_same_sections(self):
        self.assertEqual(set(CURRENT), set(FROZEN))
        self.assertEqual({"constants", "pages", "titles", "naver", "claims", "garbage"}, set(FROZEN) - {"_source"})

    def test_every_section_equals_the_frozen_base_verdicts(self):
        for section in sorted(FROZEN):
            with self.subTest(section=section):
                self.assertEqual(CURRENT[section], FROZEN[section])

    def test_every_single_case_equals_the_frozen_one(self):
        for section in ("pages", "titles", "naver", "claims", "garbage"):
            self.assertEqual(set(CURRENT[section]), set(FROZEN[section]))
            for name in sorted(FROZEN[section]):
                with self.subTest(section=section, case=name):
                    self.assertEqual(CURRENT[section][name], FROZEN[section][name])

    def test_the_corpus_is_big_enough_to_mean_something(self):
        sizes = {section: len(FROZEN[section]) for section in ("pages", "titles", "naver", "claims", "garbage")}
        self.assertGreaterEqual(sizes["pages"], 18)
        self.assertGreaterEqual(sizes["titles"], 7)
        self.assertGreaterEqual(sizes["naver"], 8)
        self.assertGreaterEqual(sizes["claims"], 14)
        self.assertGreaterEqual(sizes["garbage"], 10)


class NothingNewlyBlockedTest(unittest.TestCase):
    def test_the_pages_gate_keeps_its_six_leak_patterns(self):
        self.assertEqual(len(gate.LEAK_PATTERNS), 6)
        self.assertEqual(list(gate.LEAK_PATTERNS), FROZEN["constants"]["pages_leak_patterns"])

    def test_phrases_only_the_new_tables_catch_still_pass_the_existing_pages_gate(self):
        for name in ONLY_NEW_TABLES_CATCH:
            with self.subTest(case=name):
                self.assertTrue(FROZEN["pages"]["extra_" + name]["ok"], "기준 나무에서도 통과였다")
                self.assertTrue(CURRENT["pages"]["extra_" + name]["ok"], "새 표가 기존 Pages 검사를 막게 되었다")
                self.assertEqual(CURRENT["pages"]["extra_" + name]["codes"], [])

    def test_titles_the_new_title_table_dislikes_are_still_fine_for_the_existing_title_check(self):
        for title in ("대박 사건!!", "충격 후기", "최고의 순위 TOP 10", "절대 놓치지 마세요"):
            with self.subTest(title=title):
                self.assertEqual(CURRENT["titles"][title], FROZEN["titles"][title])

    def test_naver_packages_for_leaky_text_give_the_same_warnings(self):
        for name in ("leaky_body", "banned_looking_title"):
            with self.subTest(case=name):
                self.assertEqual(CURRENT["naver"][name], FROZEN["naver"][name])
                self.assertEqual(CURRENT["naver"][name]["options"], FROZEN["naver"][name]["options"])

    def test_the_existing_verdict_producers_do_not_import_the_new_modules(self):
        for relative in EXISTING_VERDICT_MODULES:
            with self.subTest(module=relative):
                source = (ROOT / "src" / "chanceblog_desktop" / relative).read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"quality_rules|reply_gate", source), "기존 판정 모듈이 새 표·새 묶음을 가져오면 판정이 바뀐다 — 박제본과 이 시험을 함께 고쳐야 한다")


if __name__ == "__main__":
    unittest.main()
