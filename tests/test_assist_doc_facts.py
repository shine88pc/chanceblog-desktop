"""문서 사실 시험(AI-1b — 독립 검증 시험 Q 최종 R4·R3·R5) — D-1118 행·`docs/AI_REQUEST.md`·`docs/ARCHITECTURE.md` 가 `assist/` 소스에 대해 하는 말(숫자·글자 표·개수·파일 이름·상태)이 운영 경로의 상수와 맞는다.
네트워크·시크릿·Qt 없이 돈다. 소스만 바꾸거나 문장만 바꾸면 빨개진다 — 둘을 함께 고친다.

왜 따로 두나: `tests/test_ai_writing_docs.py` 는 AI-0·AI-4 가 쌓은 경보 시험(D-1100–D-1109 범위)이라 거기에 더하지 않았고, 이 갈래가 새로 쓴 D-1118 행의 숫자·표는 이 모듈이 소스와 글자 그대로 견준다.
(이름·경로 점검 범위는 `test_ai_writing_docs.py` 쪽에서 D-1118 행과 ARCHITECTURE 의 `assist/` 말까지 넓혔다.)

지키는 것:
  1) D-1118 행의 글자 표(기관 접미사 17·직함 접미사 13·성씨 61자·일반 낱말 16·조사 글자)가 소스의 표와 글자 그대로 같고, 표 이름 옆의 개수 말도 표 길이와 같다.
  2) 행이 말하는 한도(800조각·400자·16단·10자·2글자·12글자·한글 4글자·72,000자·8,000자·300자·3번·100건)가 소스의 상수와 같다.
  3) 행이 말하는 개수(문장 스물세 가지·재료 열한 가지·코드가 넣는 셋·여덟·이름표 13+2·assist 여섯 파일)가 소스와 같고, 문서가 인용한 `assist/…` 파일은 모두 있는 파일이다.
  4) `docs/AI_REQUEST.md` 의 상태 줄·요청서 길이 예시·프롬프트 상한·`추가 보완` 횟수·계획 행(프롬프트가 비었을 때 고르는 일은 호출하는 쪽)이 소스와 맞는다.
  5) 이 갈래가 기대는 이웃 결정 문장(D-1101·D-1116)이 그대로이고, 답 쪽 관문의 알려진 한계(경로 모양)가 문서가 말하는 그대로다.
"""
import re
import sys
import unittest
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "chanceblog_desktop"
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import messages as M  # noqa: E402
from chanceblog_desktop.assist import reply as RP  # noqa: E402
from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.assist import session as S  # noqa: E402
from chanceblog_desktop.content import quality_rules as rules  # noqa: E402

ASSIST_FILES = ("__init__.py", "messages.py", "provider.py", "reply.py", "request.py", "session.py")
ASSIST_HEADING = "## 7. 선택 보조 AI"
FULL = {code: code + 0xFEE0 for code in range(0x21, 0x7F)}                 # 반각 → 전각 변환표(시험에서만 쓴다)
BACKSLASH = chr(92)
# 시험용 가짜 번호·경로 — 소스에 모양이 그대로 남지 않게 실행할 때 이어 붙인다(저장소 훑기 시험이 모양을 본다)
WIN_PATH_SENTENCE = "파일은 C:" + BACKSLASH + "Users" + BACKSLASH + "someone" + BACKSLASH + "Desktop 에 있어요."
POSIX_PATH_SENTENCE = "파일은 /home/someone/private/notes.txt 에 있어요."
CARD_SENTENCE = "카드는 " + "4111" + " 1111" * 3 + " 이에요."
RESIDENT_SENTENCE = "번호는 " + "900101" + "-" + "1234567" + " 이에요."


@lru_cache(maxsize=None)
def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


@lru_cache(maxsize=None)
def row(number):
    rows = [line for line in read("docs/DECISIONS.md").splitlines() if line.startswith(f"| {number} | ")]
    assert len(rows) == 1, f"docs/DECISIONS.md 에 {number} 행이 {len(rows)}개다"
    return rows[0]


def section(text, heading):
    start = text.find("\n" + heading)
    assert start != -1, f"절이 없다: {heading}"
    body = text[start + 1:]
    end = body.find("\n## ", len(heading))
    return body if end == -1 else body[:end]


def architecture_assist_text():
    """ARCHITECTURE 에서 `assist/` 를 말하는 곳 — §7 전체와 다른 절의 `assist/` 줄."""
    architecture = read("docs/ARCHITECTURE.md")
    return section(architecture, ASSIST_HEADING) + "\n" + "\n".join(line for line in architecture.splitlines() if "assist/" in line)


def request_doc_line(start):
    lines = [line for line in read("docs/AI_REQUEST.md").splitlines() if line.startswith(start)]
    assert len(lines) == 1, f"docs/AI_REQUEST.md 에 '{start}' 로 시작하는 줄이 {len(lines)}개다"
    return lines[0]


class RowLiteralsTest(unittest.TestCase):
    """D-1118 행의 글자 표·한도·개수가 소스와 같다 — 숫자는 상수에서 만든 말로 견주므로 소스를 바꾸면 이 시험이 문서를 고치게 한다."""

    @property
    def text(self):
        return row("D-1118")

    def test_the_name_tables_are_the_source_tables_letter_for_letter_with_their_counts(self):
        tables = (("기관 접미사", "·".join(RP.ORG_SUFFIXES), len(RP.ORG_SUFFIXES), "기관 접미사 {n}:", 17), ("직함 접미사", "·".join(RP.TITLE_SUFFIXES), len(RP.TITLE_SUFFIXES), "직함 접미사 {n}:", 13),
                  ("일반 낱말", "·".join(RP.GENERIC_ORG_PREFIXES), len(RP.GENERIC_ORG_PREFIXES), "일반 낱말 {n}개", 16), ("성씨", RP.SURNAMES, len(RP.SURNAMES), "성씨 {n}자", 61))
        for label, joined, count, phrase, expected in tables:
            self.assertEqual(count, expected, f"{label} 표의 길이가 달라졌다 — 문서와 이 시험을 함께 고친다")
            self.assertIn(joined, self.text, f"D-1118 행의 {label} 글자 목록이 소스의 표와 다르다")
            self.assertIn(phrase.format(n=count), self.text, f"D-1118 행이 말하는 {label} 개수가 소스 표의 길이({count})와 다르다")
        self.assertIn(RP._JOSA_END, self.text, "D-1118 행의 조사 글자 목록이 소스의 `_JOSA_END` 와 다르다")

    def test_the_limits_the_row_names_are_the_source_limits(self):
        limits = (f"{RP.MAX_HEALTH_UNITS}조각까지 본다", f"한 조각 {RP.HEALTH_UNIT_MAX}자까지", f"겹침 {RP.MAX_QUOTE_DEPTH}단까지", f"뺀 {RP.MIN_QUOTE_CHARS}자 이상", f"이름이 {RP.MIN_NAME_PREFIX}글자 이상", f"붙여 쓴 {RP.MAX_NAME_PREFIX}글자까지",
                  f"직함은 한글 {RP.MAX_TITLE_PREFIX}글자까지", f"읽을 수 있는 답은 {RP.MAX_ANSWER_CHARS:,}자까지다", f"요청서 길이 {R.MAX_REQUEST_CHARS:,}자·사용자 부탁 {R.MAX_ASK_CHARS}자까지", f"`추가 보완` 최대 {S.MAX_EXTRA_ROUNDS}번",
                  f"최대 {rules.MAX_FINDINGS}건")
        for phrase in limits:
            self.assertIn(phrase, self.text, f"D-1118 행에 '{phrase}' 가 없다 — 소스의 한도와 문장을 함께 고친다")
        self.assertEqual((RP.MAX_HEALTH_UNITS, RP.HEALTH_UNIT_MAX, RP.MAX_QUOTE_DEPTH, RP.MIN_QUOTE_CHARS, RP.MIN_NAME_PREFIX, RP.MAX_NAME_PREFIX, RP.MAX_TITLE_PREFIX), (800, 400, 16, 10, 2, 12, 4))
        self.assertEqual((RP.MAX_ANSWER_CHARS, R.MAX_REQUEST_CHARS, R.MAX_ASK_CHARS, S.MAX_EXTRA_ROUNDS, rules.MAX_FINDINGS), (72_000, 8_000, 300, 3, 100))

    def test_the_counts_the_row_names_are_the_source_counts(self):
        self.assertEqual((len(M.CODES), len(R.MaterialKind), len(R.CODE_OWNED), len(R.MaterialKind) - len(R.CODE_OWNED), len(rules.BLOCK_CODES), len(R.EXTRA_BLOCK_CODES), len(R.REASON_NAMES), R.MAX_ITEMS), (23, 11, 3, 8, 13, 2, 15, 6))
        for phrase in ("문장 스물세 가지", "열거형 열한 가지", "코드가 넣는 셋(", "건네는 여덟(", "AI-4 막힘 13 + 더한 막힘 둘", "새 순수 패키지 여섯 파일"):
            self.assertIn(phrase, self.text, f"D-1118 행에 '{phrase}' 가 없다 — 소스의 개수와 문장을 함께 고친다")
        self.assertEqual(set(R.REASON_NAMES), set(rules.BLOCK_CODES) | set(R.EXTRA_BLOCK_CODES))                  # 이름표 15 = AI-4 막힘 13 + 더한 막힘 둘

    def test_the_assist_folder_has_exactly_the_six_files_and_the_row_names_the_five_modules(self):
        self.assertEqual(sorted(path.name for path in (SRC / "assist").glob("*.py")), list(ASSIST_FILES))
        for name in ASSIST_FILES[1:]:
            self.assertIn(f"`{name}`", self.text, f"D-1118 행이 `{name}` 을 말하지 않는다")

    def test_every_assist_file_the_docs_cite_is_one_of_the_six(self):
        texts = (("docs/DECISIONS.md D-1118", self.text), ("docs/AI_REQUEST.md", read("docs/AI_REQUEST.md")), ("docs/ARCHITECTURE.md §7 와 assist/ 줄", architecture_assist_text()))
        for place, text in texts:
            cited = set(re.findall(r"assist/([A-Za-z_]+\.py)", text))
            self.assertTrue(cited, place)
            self.assertLessEqual(cited, set(ASSIST_FILES), f"{place}: 없는 assist 파일을 인용했다 — {sorted(cited - set(ASSIST_FILES))}")
        self.assertTrue({"request.py", "reply.py"} <= set(re.findall(r"assist/([A-Za-z_]+\.py)", self.text)))


class AiRequestDocTest(unittest.TestCase):
    """`docs/AI_REQUEST.md` — 상태 줄·요청서 길이 예시·프롬프트 상한·횟수·계획 행."""

    def test_the_status_line_says_the_request_builder_and_reader_are_built_while_their_files_exist(self):
        status = next(line for line in read("docs/AI_REQUEST.md").splitlines() if line.startswith("상태:"))
        for lane in ("request.py", "reply.py"):
            self.assertTrue((SRC / "assist" / lane).is_file(), lane)
        self.assertIn("요청서 만들기·답 읽기(구현 갈래 AI-1b)는 구현됨", status)
        self.assertNotIn("AI-1b)는 구현 전", status)

    def test_the_numbers_the_doc_names_are_the_source_numbers(self):
        document = read("docs/AI_REQUEST.md")
        self.assertIn(f"(예시 {R.MAX_REQUEST_CHARS:,}자)", request_doc_line("| P5 |"))
        self.assertIn(f"`프롬프트` 가 {R.MAX_ASK_CHARS}자를 넘음", document)
        self.assertIn(f"프롬프트는 {R.MAX_ASK_CHARS}자까지 쓸 수 있어요", document)
        self.assertIn(f"글 하나당 최대 {S.MAX_EXTRA_ROUNDS}번", document)
        self.assertIn(f"{R.MAX_ASK_CHARS}자 이하", request_doc_line("| 7 |"))

    def test_the_plan_rows_give_the_empty_prompt_rule_to_the_caller_as_decision_item_ten_says(self):
        one, two = request_doc_line("| AI-1b |"), request_doc_line("| AI-1c |")
        rule = "부족한 지표 순으로 보완할 곳을 고르는 규칙"
        self.assertNotIn(rule, one, "AI-1b 계획 행이 호출하는 쪽(AI-1c)의 일을 이 갈래의 일로 적었다 — D-1118 ⑩ 과 어긋난다")
        self.assertIn(rule, two)
        self.assertIn("목록도 부탁도 비면 거절", one)
        self.assertIn("호출하는 쪽 AI-1c — 이 갈래는 받은 목록만 쓰고 목록도 부탁도 비면 거절한다", row("D-1118"))
        self.assertEqual(R.build_request([R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불",))]).kinds, (R.KIND_NOTHING,))      # 코드도 받은 목록만 쓴다 — 목록도 부탁도 없으면 거절


class NeighborDecisionsTest(unittest.TestCase):
    """이 갈래의 결정(D-1118)이 기대는 이웃 결정의 문장 — 다른 갈래의 행이라 이 갈래가 고치지 않는다. 문장이 달라지면 D-1118 의 근거 문장도 함께 본다."""
    SENTENCES = (
        ("D-1101", "글에 들어가는 길은 사람이 `이대로 사용` 을 누르는 한 가지뿐이다", "D-1118 ② 가 `selectable` 을 그때그때 계산하는 값으로 두고 이 층이 글을 쓰지 않는다고 말하는 근거"),
        ("D-1116", "AI 결과 검사 묶음과 글 품질 규칙 표를 앱이 소유한다", "D-1118 ⑫ 가 AI-4 관문 파일을 이 갈래가 바꾸지 않는다고 말하는 근거"),
    )

    def test_the_neighbor_decisions_keep_the_sentences_decision_1118_leans_on(self):
        for number, sentence, why in self.SENTENCES:
            with self.subTest(row=number):
                self.assertIn(sentence, row(number), f"{number} 행의 문장이 달라졌다 — {why}")
                self.assertIn(number, row("D-1118"), f"D-1118 행이 {number} 을 인용하지 않는다")


class ReplyGateKnownLimitTest(unittest.TestCase):
    """문서가 알려진 한계로 적은 '답 쪽 관문은 `/home/…` 경로와 전각 윈도 경로를 못 막는다'(D-1118 (라)·AI_REQUEST 10절) 가 지금 소스의 동작 그대로다 — 관문이 달라지면 이 시험이 문장을 고치게 한다."""

    @classmethod
    def setUpClass(cls):
        result = R.build_request([R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불",), sub_keywords=("보관",)), R.Improvements((R.Improvement(R.IMP_INTRO, metric="intro_keyword"),))])
        assert isinstance(result, R.Request)
        cls.request = result

    def reading(self, sentence):
        text = "[[보완 1]]\n소제목: (없음)\n문단: " + sentence + "\n[[끝 1]]\n"
        proposal = RP.read_answer(text, self.request).proposals[0]
        return proposal.verdict.verdict, proposal.selectable, {finding.code for finding in proposal.verdict.findings}

    @staticmethod
    def request_side(sentence):
        return {item.kind for item in R.check_user_text("user_facts", sentence)}

    def test_a_plain_windows_path_is_blocked_but_a_posix_path_and_a_wide_windows_path_pass_the_reply_gate(self):
        self.assertEqual(self.reading(WIN_PATH_SENTENCE), ("block", False, {rules.CODE_LOCAL_PATH}))
        for sentence in (POSIX_PATH_SENTENCE, POSIX_PATH_SENTENCE.translate(FULL), WIN_PATH_SENTENCE.translate(FULL)):
            self.assertEqual(self.reading(sentence), ("pass", True, set()), sentence[:12])
        for sentence in (WIN_PATH_SENTENCE, WIN_PATH_SENTENCE.translate(FULL), POSIX_PATH_SENTENCE, POSIX_PATH_SENTENCE.translate(FULL)):
            self.assertIn(R.KIND_LOCAL_PATH, self.request_side(sentence), sentence[:12])                       # 요청서 쪽(P2)은 넷 다 막는다
        self.assertIn("POSIX 경로와 전각 문자로 쓴 윈도 경로를 막지 못하고", row("D-1118"))                         # 문서가 이 한계를 사실대로 적었다(두 곳)
        self.assertIn("POSIX 경로와 전각 문자로 쓴 윈도 경로를 막지 못한다", read("docs/AI_REQUEST.md"))

    def test_a_wide_card_or_resident_number_is_blocked_only_as_a_number_the_materials_did_not_have(self):
        for sentence in (CARD_SENTENCE, RESIDENT_SENTENCE):
            verdict, selectable, found = self.reading(sentence)
            self.assertEqual((verdict, selectable), ("block", False), sentence[:5])
            self.assertIn(rules.CODE_PERSONAL_NUMBER, found, sentence[:5])
            wide = self.reading(sentence.translate(FULL))
            self.assertEqual(wide, ("block", False, {rules.CODE_UNGROUNDED_NUMBER}), sentence[:5])               # 전각은 각자의 이유 없이 '재료에 없던 숫자' 로만 막힌다
            self.assertIn(R.KIND_PERSONAL_NUMBER, self.request_side(sentence.translate(FULL)), sentence[:5])    # 요청서 쪽은 전각도 번호로 본다
        self.assertIn("각자의 이유 없이 '재료에 없던 숫자'(`UNGROUNDED_NUMBER`)로만 막힌다", row("D-1118"))


if __name__ == "__main__":
    unittest.main()
