"""AI-4 관문 강화 — 기존 흐름의 판정이 **같은 입력에서 같은 결과**인가(새 표가 기존 판정을 하나도 바꾸지 않았는가).

지키는 것:
  1) `tests/quality_rules_baseline.collect()` 가 지금 나무에서 모은 판정 — Pages 발행 전 검사(`service.gate`)·제목 검사·네이버 복사 패키지의 경고(`render.naver`·`check.profile_options`)·지어내지 않기(`check.claims`)·글 모양 점검(`check.garbage`) —
     이 갈래를 시작한 앱 main `a8001c39` 에서 같은 입력으로 모아 박제한 것(`tests/fixtures/existing_verdicts_a8001c3.json`)과 **글자 그대로** 같다. 이유 코드·경고 문장·글자 수 하나라도 달라지면 빨갛다.
  2) 박제한 입력에는 새 표가 거르는 말('죄송'·'**'·'# '·'후기'·'대박'·코드 블록 …)이 일부러 들어 있다 — 기존 흐름은 그 말에 **여전히 아무 말도 하지 않는다**(새 표는 'AI 결과 검사'에서만 막는다).
  3) 판정을 내는 기존 모듈은 새 모듈(`content/quality_rules`·`service/reply_gate`)을 가져오지 않는다 — 기존 흐름에 새 표를 거는 일은 이 시험과 박제본을 함께 고치는 눈에 띄는 결정이어야 한다.
  4) 이 갈래가 소스를 훑는 시험 둘(`tests/test_service_photo_manifest.py` 의 `MODULE_USERS`·`tests/test_ui_photo_core.py` 의 `PHOTO_FILES`)의 허용 목록에 얹은 한 줄씩(`service/reply_gate.py`)과 결정 D-1116 행의 문장이 서로 어긋나지 않는다 —
     행은 제목에 '허용 목록 0줄'이라 적지 않고 '하지 않은 것' 끝에 두 줄을 사실대로 적는다.
  5) 금지 표현 길이 상한을 '정규화 뒤 글자 수'로 센다는 것과 그 결과(원문이 60자 안이어도 `…`·`㈜`·`ﬁ`·`㎏` 처럼 정규화로 둘 이상의 글자가 되는 글자가 들어 정규화 뒤 60자를 넘으면 버려진다)를
     결정 D-1116 행·`accepted_phrases` 설명·상수 `MAX_FORBIDDEN_PHRASE_CHARS` 의 주석 셋이 같은 말과 코드가 내는 같은 숫자(`…` 는 62자·58자·60자, `ﬁ`·`㎏` 은 61자·59자·60자)로 적는다 —
     실제 동작은 `test_quality_rules_tables`(경계 시험)·`test_service_reply_gate`(진짜 프로필)가 지킨다.
  6) 위 세 곳이 하는 숫자 아닌 말도 코드와 맞는다 — `accepted_phrases` 는 버린 까닭을 알려 주지 않고 경고도 내지 않는다(설명의 '왜 버렸는지까지는 알려 주지 않는다'·행의 '알 수 없고'),
     행(D-1116 ①)은 '버린 수를 알리는' 새 공개 이름만 없다고 적고(`leak_scan`·`MAX_FORBIDDEN_PHRASE_CHARS` 같은 새 공개 이름은 있다) 상수 주석의 비용 말은 '수 초에서 십수 초'다.
"""
import contextlib
import io
import json
import re
import sys
import unittest
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality_rules_baseline as baseline  # noqa: E402

from chanceblog_desktop.content import quality_rules as qr  # noqa: E402
from chanceblog_desktop.content.profiles import NaverProfile  # noqa: E402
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
        self.assertNotIn("선" + "형", row)                                      # 걸리는 시간이 글 길이에 비례한다는 사실이 아닌 옛 말(낱말을 쪼개 적은 것)은 이 행에도 없다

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
    """금지 표현 길이 상한을 '정규화 뒤 글자 수'로 센다는 것과 그 결과(원문이 60자 안이어도 `…`·`㈜`·`ﬁ`·`㎏` 이 들어 정규화 뒤 60자를 넘으면 버려진다)를 결정 행(D-1116)·`accepted_phrases` 설명·상수 주석이 같은 말과 같은 숫자로 적는다."""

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
                  f"정규화 뒤 {limit}자를 넘으면", f"원문이 {limit}자 안이어도", "`…`·`㈜`·`ﬁ`·`㎏` 처럼 NFKC 로 둘 이상의 글자가 되는 글자")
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

    def test_the_three_places_name_every_example_character_and_say_the_two_letter_case_with_the_numbers_the_code_gives(self):
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        norm = qr.normalize_for_rules
        examples = ("…", "㈜", "ﬁ", "㎏")                                                        # 문장이 드는 글자 — 모두 NFKC 로 둘 이상의 글자가 된다(`…`·`㈜` 는 셋, `ﬁ`·`㎏` 은 둘)
        self.assertEqual([len(norm(char)) for char in examples], [3, 3, 2, 2])
        two_letter = set()
        for char in ("ﬁ", "㎏"):
            over, fits = "a" * (limit - 1) + char, "a" * (limit - 2) + char                    # 원문 60자 → 정규화 뒤 61자 · 원문 59자 → 정규화 뒤 60자
            two_letter.add((len(over), len(norm(over)), len(fits), len(norm(fits))))
            with self.subTest(char=char):
                self.assertEqual(qr.accepted_phrases([over]), ())                                  # 61자는 버린다
                self.assertEqual(qr.accepted_phrases([fits]), (norm(fits),))                       # 60자는 쓴다
        self.assertEqual(two_letter, {(limit, limit + 1, limit - 1, limit)})                       # 두 글자 둘이 같은 숫자를 낸다
        raw_over, grown_over, raw_fits, grown_fits = two_letter.pop()
        shared = ("`" + "`·`".join(examples) + "` 처럼 NFKC 로 둘 이상의 글자가 되는 글자", f"`ﬁ`·`㎏` 은 원문 {raw_over}자에 하나만 있어도 {grown_over}자라 버려지고 {raw_fits}자까지는 쓰인다")
        self.assertEqual(grown_fits, limit)
        for place, text in self.places().items():
            for needle in shared:
                with self.subTest(place=place, needle=needle[:16]):
                    self.assertIn(needle, text)

    def test_a_dropped_phrase_leaves_no_signal_and_comparing_the_two_lengths_counts_the_unused_ones_as_the_sentences_say(self):
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        listed = ("가나다", "a" * (limit - 1) + "ﬁ", "라마바", "a" * (limit - 1) + "…")             # 진짜 프로필이 넷 모두 받는다(원문은 모두 상한 안) — 가운데 둘은 정규화 뒤 61자·62자
        profile = NaverProfile(key="naver_a", display_name="블로그 A", blog_url="https://blog.naver.com/example_a", forbidden_phrases=listed)
        self.assertEqual(profile.forbidden_phrases, listed)
        kept = qr.accepted_phrases(profile.forbidden_phrases)
        self.assertEqual(kept, ("가나다", "라마바"))                                                # 신호 없이(예외·경고·바뀐 반환 모양 없이) 튜플만 짧아진다
        self.assertEqual(len(profile.forbidden_phrases) - len(kept), 2)                            # 길이를 견주면 안 쓰인 표현의 수
        places = self.places()
        for place in ("accepted_phrases 설명", "D-1116 행"):
            for needle in ("아무 신호 없이 사라진다", "프로필의 금지 표현 목록 길이", "튜플의 길이를 견주면"):
                with self.subTest(place=place, needle=needle):
                    self.assertIn(needle, places[place])
        self.assertIn("새 공개 이름은 만들지 않았다", places["D-1116 행"])

    def test_the_texts_say_the_reason_a_phrase_was_dropped_is_not_told_and_the_return_value_carries_none(self):
        # T2 — 설명의 '왜 버렸는지까지는 알려 주지 않는다'·행의 '알 수 없고': 길이·줄바꿈·글이 아님·빈 것·되풀이 어느 까닭으로 버려도 돌려주는 것은 쓰인 표현의 튜플 하나뿐이라 까닭이 남지 않는다
        places = self.places()
        self.assertIn("왜 버렸는지까지는 알려 주지 않는다", " ".join(places["accepted_phrases 설명"].split()))
        self.assertIn("왜 버렸는지까지는 알 수 없고", places["D-1116 행"])
        for reason, dropped in (("너무 김", "a" * (qr.MAX_FORBIDDEN_PHRASE_CHARS + 1)), ("줄바꿈", "가\n나"), ("글이 아님", 5), ("빈 것", "  "), ("되풀이", "가나다")):
            with self.subTest(reason=reason):
                kept = qr.accepted_phrases(["가나다", dropped])
                self.assertEqual((type(kept), kept), (tuple, ("가나다",)))                          # 까닭이 달라도 같은 모양·같은 값 — 까닭을 담을 자리가 없다

    def test_a_dropped_phrase_raises_no_warning_and_changes_no_return_shape(self):
        # T7 — 위 시험의 '신호 없이(예외·경고·바뀐 반환 모양 없이)' 가운데 경고를 실제로 모아 본다: 버린 까닭이 여럿이어도 경고가 하나도 없다(표준 출력·표준 오류·로그도 모아 본다 — Q4-3)
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        listed = ("가나다", "a" * (limit - 1) + "ﬁ", "라마바", "a" * (limit - 1) + "…", "가\n나", 5, None, "  ", "가나다")
        out, err = io.StringIO(), io.StringIO()
        with warnings.catch_warnings(record=True) as caught, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertNoLogs(level="DEBUG"):
            warnings.simplefilter("always")
            kept = qr.accepted_phrases(listed)
        self.assertEqual(([str(item.message) for item in caught], type(kept), kept), ([], tuple, ("가나다", "라마바")))
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))                               # 경고만이 아니라 표준 출력·표준 오류도 비어 있고 로그도 없다(위 `assertNoLogs`)

    def test_the_decision_row_says_only_the_dropped_count_has_no_new_public_name_and_the_constant_comment_gives_the_measured_range(self):
        # S3-1 — 행 ① 의 '새 공개 이름은 만들지 않았다' 는 너무 넓었다(이 갈래는 `leak_scan`·`MAX_FORBIDDEN_PHRASE_CHARS` 같은 새 공개 이름을 만들었다) — 만들지 않은 것은 '버린 수를 알리는' 이름이다.
        # Q3-4 — 상수 주석의 비용 말은 '수십 초' 가 아니라 '수 초에서 십수 초'
        places = self.places()
        self.assertIn("왜 버렸는지까지는 알 수 없고 버린 수를 알리는 새 공개 이름은 만들지 않았다", places["D-1116 행"])
        for name in ("leak_scan", "MAX_FORBIDDEN_PHRASE_CHARS"):
            self.assertIn(name, qr.__all__)                                                          # 새 공개 이름이 아주 없다는 말이 아니다 — 이 둘은 이 갈래가 새로 만든 공개 이름이다
        counting = [name for name in qr.__all__ if any(word in name.lower() for word in ("drop", "discard", "skip", "unused", "reject", "omit", "ignore"))]
        self.assertEqual(counting, [])                                                               # 버린 수를 알리는 공개 이름은 정말 없다 — 생기면 이 시험과 행 ① 을 함께 고친다
        self.assertIn("긴 표현 200개를 한 줄에 걸면 수 초에서 십수 초가 걸려서 둔다", places["상수 주석"])
        self.assertNotIn("수십 초", places["상수 주석"])


class DocumentedRuleLineCountsTest(unittest.TestCase):
    """문서가 말하는 표 줄 수가 표와 같다 — `docs/PLATFORM_POLICY.md` 의 'AI 흘림 N줄과 제목 금칙 M줄'(Q4-2: 숫자가 문서에만 있어 표가 바뀌어도 모르던 문장)."""

    def test_platform_policy_counts_the_leak_and_title_ban_lines_the_tables_have(self):
        policy = (ROOT / "docs" / "PLATFORM_POLICY.md").read_text(encoding="utf-8")
        said = re.findall(r"AI 흘림 (\d+)줄과 제목 금칙 (\d+)줄", policy)
        self.assertEqual(said, [(str(len(qr.AI_LEAK_RULES)), str(len(qr.TITLE_BAN_RULES)))], "docs/PLATFORM_POLICY.md 의 'AI 흘림 N줄과 제목 금칙 M줄' 이 표(`AI_LEAK_RULES`·`TITLE_BAN_RULES`)의 줄 수와 다르다 — 표를 고쳤다면 문장도 함께 고친다")


if __name__ == "__main__":
    unittest.main()
