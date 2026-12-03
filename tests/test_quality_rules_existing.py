"""AI-4 관문 강화 — 기존 흐름의 판정이 **같은 입력에서 같은 결과**인가(새 표가 기존 판정을 하나도 바꾸지 않았는가).

지키는 것:
  1) `tests/quality_rules_baseline.collect()` 가 지금 나무에서 모은 판정 — Pages 발행 전 검사(`service.gate`)·제목 검사·네이버 복사 패키지의 경고(`render.naver`·`check.profile_options`)·지어내지 않기(`check.claims`)·글 모양 점검(`check.garbage`) —
     이 갈래를 시작한 앱 main `a8001c39` 에서 같은 입력으로 모아 박제한 것(`tests/fixtures/existing_verdicts_a8001c3.json`)과 **글자 그대로** 같다. 이유 코드·경고 문장·글자 수 하나라도 달라지면 빨갛다.
  2) 박제한 입력에는 새 표가 거르는 말('죄송'·'**'·'# '·'후기'·'대박'·코드 블록 …)이 일부러 들어 있다 — 기존 흐름은 그 말에 **여전히 아무 말도 하지 않는다**(새 표는 'AI 결과 검사'에서만 막는다).
  3) 판정을 내는 기존 모듈은 새 모듈(`content/quality_rules`·`service/reply_gate`)을 가져오지 않는다 — 기존 흐름에 새 표를 거는 일은 이 시험과 박제본을 함께 고치는 눈에 띄는 결정이어야 한다.
  4) 이 갈래가 소스를 훑는 시험 둘(`tests/test_service_photo_manifest.py` 의 `MODULE_USERS`·`tests/test_ui_photo_core.py` 의 `PHOTO_FILES`)의 허용 목록에 얹은 한 줄씩(`service/reply_gate.py`)과 결정 D-1116 행의 문장이 서로 어긋나지 않는다 —
     행은 제목에 '허용 목록 0줄'이라 적지 않고 '하지 않은 것' 끝에 두 줄을 사실대로 적는다.
  5) 금지 표현 길이 상한을 '정규화 뒤 글자 수'로 센다는 것과 그 결과(원문이 60자 안이어도 `…`·`㈜` 처럼 정규화로 세 글자가 되는 글자가 들어 정규화 뒤 60자를 넘으면 버려진다)를
     결정 D-1116 행·`accepted_phrases` 설명·상수 `MAX_FORBIDDEN_PHRASE_CHARS` 의 주석 셋이 같은 말과 코드가 내는 같은 숫자(62자·58자·60자)로 적는다 —
     실제 동작은 `test_quality_rules_tables`(경계 시험)·`test_service_reply_gate`(진짜 프로필)가 지킨다.
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality_rules_baseline as baseline  # noqa: E402

from chanceblog_desktop.content import quality_rules as qr  # noqa: E402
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


class AllowlistLinesTest(unittest.TestCase):
    """소스를 훑는 시험 둘의 허용 목록에 이 갈래가 얹은 한 줄씩 — 결정 문장(D-1116 행)과 시험 파일이 어긋나지 않게 묶는다."""
    ALLOWLISTS = (("tests/test_service_photo_manifest.py", "MODULE_USERS"), ("tests/test_ui_photo_core.py", "PHOTO_FILES"))

    @staticmethod
    def decision_row():
        text = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
        rows = [line for line in text.split("\n") if line.startswith("| D-1116 |")]
        assert len(rows) == 1, "결정 D-1116 행은 하나여야 한다"
        return rows[0]

    def test_the_decision_row_does_not_claim_zero_allowlist_lines_in_its_title_but_tells_the_two_lines_at_the_end(self):
        row = self.decision_row()
        title = row.split("**")[1]
        self.assertIn("0줄", title)
        self.assertNotIn("허용 목록", title)                                   # '허용 목록 0줄' 이라 적던 것은 시험 둘의 허용 목록에 한 줄씩 얹은 것과 어긋나는 사실이 아닌 말이었다
        not_done = row.split("⑥ 하지 않은 것")[1]
        for needle in ("`MODULE_USERS`", "`PHOTO_FILES`", "`service/reply_gate.py`", "한 줄씩", "`personal_number_problem`", "재사용"):
            with self.subTest(needle=needle):
                self.assertIn(needle, not_done)
        self.assertNotIn("선" + "형", row)                                      # '길이에 선형' 같은 사실이 아닌 말은 이 행에도 없다

    def test_each_of_the_two_tests_has_exactly_one_reply_gate_line_inside_its_allowlist(self):
        for relative, name in self.ALLOWLISTS:
            text = (ROOT / relative).read_text(encoding="utf-8")
            with self.subTest(file=relative, allowlist=name):
                self.assertEqual(text.count("service/reply_gate.py"), 1)
                opened = text.index(name + " = {")
                at = text.index("service/reply_gate.py")
                self.assertGreater(at, opened)
                line = text[text.rfind("\n", 0, at) + 1:text.find("\n", at)]
                self.assertIn("D-1116", line)                                   # 줄에는 이유가 있다 — 결정 번호와 번호 모양 검사 재사용
                self.assertIn("personal_number_problem", line)


class PhraseCapSentenceTest(unittest.TestCase):
    """금지 표현 길이 상한을 '정규화 뒤 글자 수'로 센다는 것과 그 결과(원문이 60자 안이어도 `…`·`㈜` 이 들어 정규화 뒤 60자를 넘으면 버려진다)를 결정 행(D-1116)·`accepted_phrases` 설명·상수 주석이 같은 말과 같은 숫자로 적는다."""

    @staticmethod
    def places():
        row = AllowlistLinesTest.decision_row()
        code = (ROOT / "src" / "chanceblog_desktop" / "content" / "quality_rules.py").read_text(encoding="utf-8")
        return {
            "D-1116 행": row.split("제목 금칙은 프로필의 금지 표현과 합쳐 건다(")[1].split("② 판정")[0],
            "accepted_phrases 설명": qr.accepted_phrases.__doc__,
            "상수 주석": next(line for line in code.split("\n") if line.startswith("MAX_FORBIDDEN_PHRASE_CHARS = ")),
        }

    def test_the_three_places_say_the_same_rule_with_the_numbers_the_code_gives(self):
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        over, fits = "a" * (limit - 1) + "…", "a" * (limit - 3) + "…"                    # `…` 하나가 든 표현: 원문 60자는 정규화 뒤 62자 · 원문 58자는 정규화 뒤 60자
        shared = (f"원문 {len(over)}자에 `…` 하나만 있어도 {len(qr.normalize_for_rules(over))}자", f"원문 {len(fits)}자까지는 하나 들어도 {len(qr.normalize_for_rules(fits))}자",
                  f"정규화 뒤 {limit}자를 넘으면", f"원문이 {limit}자 안이어도", "`…`·`㈜` 처럼 NFKC 로 세 글자가 되는 글자")
        for place, text in self.places().items():
            for needle in shared:
                with self.subTest(place=place, needle=needle):
                    self.assertIn(needle, text)
            for narrow in ("뿐인", "스무 개", "안팎 든", "글자뿐"):                         # '`…` 뿐인 표현만' 이라는 좁히는 말은 없다 — `…` 하나만 있어도 넘을 수 있다
                with self.subTest(place=place, narrow=narrow):
                    self.assertNotIn(narrow, text)
        self.assertIn("200개", self.places()["D-1116 행"])
        self.assertIn("정규화 뒤 길이", self.places()["D-1116 행"])                       # 비용이 정규화 뒤 길이에 달려 있어 그 길이로 센다는 이유

    def test_the_example_numbers_in_the_sentences_are_the_real_normalized_lengths(self):
        self.assertEqual(qr.normalize_for_rules("…"), "...")                             # `…` 는 NFKC 로 세 글자
        self.assertEqual(qr.normalize_for_rules("㈜"), "(주)")                            # `㈜` 도 세 글자
        for text, raw, grown in (("a" * 57 + "…", 58, 60), ("a" * 59 + "…", 60, 62), ("a" * 59 + "㈜", 60, 62), ("…" * 20, 20, 60), ("…" * 21, 21, 63)):
            with self.subTest(raw=raw, grown=grown):
                self.assertEqual((len(text), len(qr.normalize_for_rules(text))), (raw, grown))
        self.assertEqual(qr.MAX_FORBIDDEN_PHRASE_CHARS, 60)


if __name__ == "__main__":
    unittest.main()
