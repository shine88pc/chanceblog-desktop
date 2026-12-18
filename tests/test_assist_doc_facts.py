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
  6) 12차(S 권고 가) 문서 문장 다섯 곳(근거 확인의 등급·발행 전 검사 이중 방어 없음·'요청서 쪽은 둘 다 막는다'·이름표 개수·근거 확인은 막지 않는다)과 12차에 더한 알려진 한계(거꾸로 쓴 짝·낫표 구멍·탭·U+2800 번호·U+2028 바로 뒤 라벨·걸림 100건 한도)가 소스의 동작 그대로다.
  7) 12차 구조 문장(D-1118 ⑭ — 따옴표 점검을 읽기 둘로 따로 지어 각자 끝까지 돌리고 마지막에 합친다)이 말하는 함수 역할(`quoted_texts`·`_quote_findings`·`_joined_findings`·`_extra_findings`·`_unite_findings`)이 소스의 서명·호출과 같다.
  8) 13차 — 12차 문장 가운데 못박히지 않았던 곳(소스 파일 수·동작이 바뀐 곳의 수·AI_REQUEST 의 두 읽기 문장)과, 검증이 '이 입력에서만 맞다' 고 밝힌 곳(덮음 등식·같은 읽기끼리의 겹침·두 인용 잇기·이어 본 글의 새 막힘)의 범위 문장,
     시간 문단이 좁은 띠 대신 약 ±30% 를 쓰고 '시간 값은 시험으로 못박지 않는다' 고 적은 것(못박는 것은 띠 표기와 단서 문구·옛 좁은 띠가 돌아오지 않는 것이고, 배율의 숫자 자체 — 검증 S 의 E06 — 는 부하에 흔들리는 값이라 일부러 못박지 않는다). 문서가 든 예는 소스의 읽기 둘로 직접 돌려 문서가 말한 대로 나오는지 본다.
"""
import inspect
import re
import sys
import types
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
from chanceblog_desktop.topics import safety  # noqa: E402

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
        self.assertEqual((len(M.CODES), len(R.MaterialKind), len(R.CODE_OWNED), len(R.MaterialKind) - len(R.CODE_OWNED), len(rules.BLOCK_CODES), len(R.EXTRA_BLOCK_CODES), len(R.REASON_NAMES), R.MAX_ITEMS), (23, 12, 3, 9, 13, 2, 15, 6))   # 의도적 갱신(D-1173): 재료 열두 가지(말투 프로필 숫자 더함)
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


@lru_cache(maxsize=None)
def nail_request(wide=False):
    """문단 하나를 읽는 시험용 요청서 — `wide` 는 분량 보완(한 제안 9,000자 상한)이라 줄이 많은 답도 '너무 길어요' 로 닫히지 않는다."""
    item = R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=100, target_low=3000, target_high=6000, add=3000, paragraph_max=300) if wide else R.Improvement(R.IMP_INTRO, metric="intro_keyword")
    result = R.build_request([R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불",), sub_keywords=("보관",)), R.Improvements((item,))])
    assert isinstance(result, R.Request)
    return result


def reading_of(*lines, wide=False):
    """`문단: …` 줄들을 가짜 AI 답으로 읽어 (판정, 선택 가능, 이유 코드 집합, 걸림 수, 잘림) 을 돌려준다."""
    text = "[[보완 1]]\n소제목: (없음)\n" + "\n".join(lines) + "\n[[끝 1]]\n"
    proposal = RP.read_answer(text, nail_request(wide)).proposals[0]
    return proposal.verdict.verdict, proposal.selectable, {finding.code for finding in proposal.verdict.findings}, len(proposal.verdict.findings), proposal.verdict.truncated


def reading_of_paragraph(sentence):
    verdict, selectable, codes, _count, _truncated = reading_of("문단: " + sentence)
    return verdict, selectable, codes


def three_layers(text):
    """(10차 걸림, 11차의 길 걸림, 12차 걸림) — 읽기 둘은 소스의 `_OLD_READING`·`_NEW_READING` 이다: 10차는 줄마다 본 옛 읽기, 11차는 새 읽기가 줄마다 본 것과 이어 본 것, 12차는 실제 합친 길(`_extra_findings`)."""
    view = rules.TextView(text)
    tenth = RP._quote_findings(view, "", RP._OLD_READING)
    eleventh = RP._quote_findings(view, "", RP._NEW_READING) + RP._joined_findings(view, "", rules.KIND_BODY, RP._NEW_READING, False)
    twelfth = [item for item in RP._extra_findings(text, types.SimpleNamespace(materials_text="")) if item.code == R.CODE_UNGROUNDED_QUOTE]
    return tenth, eleventh, twelfth


class SentenceNailsTest(unittest.TestCase):
    """12차(독립 검증 S 권고 가) — 문서가 코드에 대해 하는 말 다섯 곳을 문장 통째로(또는 말 속의 등급·단계 이름·개수를 뽑아 코드와 견주어) 못박는다.
    S 가 문서를 틀리게 고쳐 본 다섯 곳(D02 근거 확인의 등급·D03 '발행 전 검사가 같은 문장을 다시 잡는다' 는 거짓 문장·D05 '요청서 쪽은 둘 다 막는다'·D06 이름표 개수·D07 근거 확인을 '막는다' 고 적기)을 기존 시험은 하나도 못 잡았다."""
    CHECKS = (("건강 효과 단정", R.CODE_HEALTH_CLAIM), ("건강 효과 말의 근거 확인", R.CODE_HEALTH_EVIDENCE), ("요청서에 없던 인용", R.CODE_UNGROUNDED_QUOTE), ("이름 같은 말", R.CODE_UNGROUNDED_NAME))
    NUMBER_WORDS = {"하나": 1, "둘": 2, "셋": 3}
    PUBLISH_CHECK = re.compile(r"service/gate\.py|run_gates|발행 전 검사")
    HEALTH_CONTEXT = re.compile(r"건강|같은 문장|HEALTH_|단정")
    RE_CATCH = re.compile(r"다시 (?:잡|막|걸)|한 번 더 (?:잡|막|걸)|이중|중복 방어|겹쳐 (?:잡|막)")
    NEGATION = re.compile(r"없|않|못|아니")

    def test_the_request_doc_gives_each_added_check_the_level_the_source_gives_it(self):                  # D02
        line = request_doc_line("- **다시 검사**")
        pattern = "·".join(rf"{name}\((막힘|확인 권장)\)" for name, _code in self.CHECKS) + r" 검사는 구현 갈래 AI-1b 에서 그 위에 얹혔다\(D-1116·D-1118 ⑫\)"
        match = re.search(pattern, line)
        self.assertIsNotNone(match, "docs/AI_REQUEST.md 8절 '다시 검사' 줄에 '건강 효과 단정(막힘)·건강 효과 말의 근거 확인(확인 권장)·요청서에 없던 인용(막힘)·이름 같은 말(확인 권장) 검사는 구현 갈래 AI-1b 에서 그 위에 얹혔다' 문장이 없다")
        self.assertEqual(len(R.EXTRA_BLOCK_CODES) + len(R.EXTRA_REVIEW_CODES), len(self.CHECKS), "더한 코드가 문서의 네 검사와 다르다 — 문서와 이 시험을 함께 고친다")
        expected = tuple("막힘" if code in R.EXTRA_BLOCK_CODES else "확인 권장" for _name, code in self.CHECKS)
        self.assertEqual(match.groups(), expected, "AI_REQUEST 8절이 말하는 등급이 소스(`EXTRA_BLOCK_CODES`·`EXTRA_REVIEW_CODES`)가 주는 등급과 다르다")
        self.assertEqual(expected, ("막힘", "확인 권장", "막힘", "확인 권장"))
        self.assertIn(f"건강 효과 말의 근거 확인({expected[1]})", line)

    def test_the_row_says_the_stop_stage_blocks_and_the_evidence_stage_only_asks_for_a_check_and_the_gate_does_exactly_that(self):          # D07
        clause = f"단계가 중지(`{safety.STAGE_STOP}`)이면 막고(`{R.CODE_HEALTH_CLAIM}`), '근거 확인 필요'(`{safety.STAGE_EVIDENCE}`)이면 막지 않고 확인 권장 하나(`{R.CODE_HEALTH_EVIDENCE}`"
        self.assertIn(clause, row("D-1118"), "D-1118 ⑫ (가) 의 '단계가 중지이면 막고 … 근거 확인 필요이면 막지 않고 확인 권장 하나' 문장이 소스와 어긋난다")
        self.assertIn(R.CODE_HEALTH_CLAIM, R.EXTRA_BLOCK_CODES)
        self.assertIn(R.CODE_HEALTH_EVIDENCE, R.EXTRA_REVIEW_CODES)
        self.assertEqual(reading_of_paragraph("이 영양제를 먹으면 암이 완치됩니다."), ("block", False, {R.CODE_HEALTH_CLAIM}))
        self.assertEqual(reading_of_paragraph("하루 세 번 이 차를 마시면 혈압이 내려갑니다."), ("review", True, {R.CODE_HEALTH_EVIDENCE}))

    def test_no_doc_sentence_says_the_publish_check_catches_the_health_sentence_again(self):                # D03
        texts = (("docs/AI_REQUEST.md", read("docs/AI_REQUEST.md")), ("docs/AI_QUALITY.md", read("docs/AI_QUALITY.md")), ("docs/DECISIONS.md D-1118", row("D-1118")), ("docs/ARCHITECTURE.md assist/ 말", architecture_assist_text()))
        checked = 0
        for place, text in texts:
            for sentence in re.split(r"(?<=\.)\s+|\n", text):
                if not (self.PUBLISH_CHECK.search(sentence) and self.HEALTH_CONTEXT.search(sentence)):
                    continue
                checked += 1
                for match in self.RE_CATCH.finditer(sentence):
                    self.assertTrue(self.NEGATION.search(sentence[match.end():match.end() + 14]), f"{place}: 발행 전 검사(`service/gate.py`)가 같은 건강 문장을 다시 잡는다고 적었다 — 사실이 아니다(그 검사에는 건강 판정이 없다): {sentence[:90]}")
        self.assertGreaterEqual(checked, 2, "발행 전 검사와 건강을 함께 말하는 문장을 두 곳(AI_REQUEST 8절·D-1118 ⑫)에서 찾지 못했다 — 이 시험이 아무것도 훑지 않은 채 통과하지 않게 한다")
        self.assertIn("같은 문장을 그 검사가 다시 잡는다고 믿지 않는다", row("D-1118"))

    def test_the_docs_say_the_request_side_blocks_both_path_shapes_the_reply_gate_misses(self):               # D05
        self.assertIn("막지 못한다(요청서 쪽은 둘 다 막는다)", read("docs/AI_REQUEST.md"))
        self.assertIn("막지 못하고(요청서 쪽 P2 는 둘 다 막고 평범한 윈도 경로는 답 쪽도 막는다)", row("D-1118"))
        for sentence in (POSIX_PATH_SENTENCE, WIN_PATH_SENTENCE.translate(FULL)):
            self.assertIn(R.KIND_LOCAL_PATH, {item.kind for item in R.check_user_text("user_facts", sentence)}, sentence[:12])            # 요청서 쪽(P2)은 둘 다 막는다
            self.assertEqual(reading_of_paragraph(sentence), ("pass", True, set()), sentence[:12])                                         # 답 쪽 관문은 둘 다 못 막는다
        self.assertEqual(reading_of_paragraph(WIN_PATH_SENTENCE)[0], "block")                                                              # 평범한 윈도 경로는 답 쪽도 막는다

    def test_the_numbers_item_thirteen_gives_for_the_codes_and_the_name_table_are_the_source_counts(self):       # D06
        match = re.search(r"코드는 막힘 (하나|둘|셋)·확인 권장 (하나|둘|셋)이 되었고 이유 이름표는 막힘뿐이라 (\d+)개 그대로다", row("D-1118"))
        self.assertIsNotNone(match, "D-1118 ⑬ 에 '코드는 막힘 N·확인 권장 N이 되었고 이유 이름표는 막힘뿐이라 N개 그대로다' 문장이 없다")
        said = (self.NUMBER_WORDS[match.group(1)], self.NUMBER_WORDS[match.group(2)], int(match.group(3)))
        self.assertEqual(said, (len(R.EXTRA_BLOCK_CODES), len(R.EXTRA_REVIEW_CODES), len(R.REASON_NAMES)), "D-1118 ⑬ 이 말하는 코드·이름표 개수가 소스와 다르다")
        self.assertEqual(said, (2, 2, 15))

    def test_the_timing_sentence_names_its_source_and_makes_no_worst_case_or_no_growth_claim(self):          # S 권고 나 — 값은 못박지 않고 낱말만 못박는다
        text = row("D-1118")
        start = text.index("(사) **잰 값 — 11차**")
        timing = text[start:text.index("⑬ **11차", start)]
        self.assertIn("'S 측정 재현'", timing)
        for word in ("가장 나쁜 경우", "최악", "거의 늘지 않는다"):
            self.assertNotIn(word, timing, f"D-1118 (사) 의 시간 문장에 과한 말 '{word}' 이 다시 들어갔다 — S 측정 재현 값으로만 쓴다")

    def test_item_thirteen_gives_the_real_number_of_changed_existing_tests_and_item_fourteen_names_the_two_readings(self):
        text = row("D-1118")
        self.assertNotIn("기존 시험의 기대가 달라진 곳은 하나다", text, "⑬ 의 '기대가 달라진 곳은 하나다' 는 사실과 다르다(바뀐 기존 시험 17개)")
        self.assertIn("11차에 본문이 바뀐 기존 시험은 17개다", text)
        self.assertIn("단정을 약하게 하거나 지운 시험은 없다", text)
        legacy, current = RP._MARKS_LEGACY.pattern[1:-1], RP._MARKS.pattern[1:-1]
        added = [char for char in current if char not in legacy]
        self.assertEqual((len(legacy), len(added)), (6, 7), "옛 표지 여섯·새 표지 일곱 이 달라졌다 — D-1118 (나) 의 '표지 여섯'·'새 표지 일곱' 을 고친다")
        self.assertIn("옛 읽기(11차 이전의 읽기 — 표지 여섯 `" + legacy + "`)", text)
        self.assertIn("새 표지 일곱 `" + "".join(added) + "` 를 더한 것", text)
        self.assertIn("(10차의 덮음 ⊆ 12차의 덮음", text)

    def test_item_fourteen_describes_the_structure_the_functions_really_have(self):                      # 12차 구조 문장
        text = row("D-1118")
        sentence = "구조는 이렇다 — `quoted_texts` 는 읽기(표·fold)를 인자로 받고(기본은 새 읽기 — 11차와 글자까지 같고 옛 읽기를 주면 10차와 같다), `_quote_findings` 는 읽기 하나가 줄마다 읽은 걸림을(읽기를 주지 않으면 두 읽기를 줄마다 읽어 합친 걸림을), `_joined_findings` 는 읽기 하나가 줄 바꿈으로 쪼갠 글을 이어 읽은 걸림을 만들고, `_extra_findings` 는 읽기마다 둘을 합친 길"
        self.assertIn(sentence, text, "D-1118 ⑭ 의 구조 문장이 소스의 함수 역할과 어긋난다 — 문서와 이 시험을 함께 고친다")
        self.assertIn("`_unite_findings` 로 두 길의 걸림을 합친다", text)
        self.assertEqual(inspect.signature(RP.quoted_texts).parameters["reading"].default, RP._NEW_READING)                 # 기본은 새 읽기
        quote = inspect.signature(RP._quote_findings).parameters
        self.assertIsNone(quote["reading"].default)                                                                         # 읽기를 주지 않으면 두 읽기를 합친다
        self.assertIn("legacy_grounds", quote)
        self.assertIn("reading", inspect.signature(RP._joined_findings).parameters)
        extra = inspect.getsource(RP._extra_findings)
        self.assertIn("_joined_findings(", extra)
        self.assertIn("_unite_findings(runs[0], runs[1], view)", extra)
        view = rules.TextView('"앞말 «' + "침구는계절마다바꿔덮는편이좋다" + '" 뒷말')                                           # 새 여는 표지가 곧은 인용을 가린 줄
        self.assertEqual(RP._quote_findings(view, "", RP._NEW_READING), [])                                                 # 읽기를 정하면 그 읽기 하나
        self.assertEqual(len(RP._quote_findings(view, "")), 1)                                                              # 읽기를 주지 않으면 옛 읽기가 되살린 걸림이 더해진다

    def test_item_fourteen_names_the_one_source_file_and_the_one_changed_behavior_and_the_request_doc_names_the_two_readings(self):          # 13차 — 검증 S12-5·Q12-4 (DM10·DM13·DA05·E07)
        text = row("D-1118")
        self.assertIn("소스는 `assist/reply.py` 한 파일뿐이다(`assist/request.py`·AI-4 관문 파일·`topics/`·`check/`·`service/`·`ui/`·스위치·`.github`·`vendor/` 는 한 줄도 바꾸지 않았다)", text)
        self.assertIn("동작이 바뀐 곳은 하나다 — 인용 점검의 읽기를 옛 읽기와 새 읽기로 나눠 각자 끝까지(줄마다 본 것·이어 본 것·합치기) 돌리고 마지막에 걸림을 합친다((나))", text)
        for name in ("_OLD_READING", "_NEW_READING", "_legacy_fold", "_legacy_grounds", "_unite_findings", "_unite_spans"):                    # 12차가 더한 읽기 둘·합치기의 이름은 한 파일에만 있다
            owners = [file for file in ASSIST_FILES if re.search(rf"\b{name}\b", (SRC / "assist" / file).read_text(encoding="utf-8"))]
            self.assertEqual(owners, ["reply.py"], f"{name} 이 reply.py 밖에도 있다 — '소스는 reply.py 한 파일뿐이다' 를 고친다")
        sentence = "인용 점검은 옛 표지만 아는 읽기와 새 표지까지 아는 읽기를 각자 끝까지(줄마다 본 것·이어 본 것) 돌려 마지막에 걸림을 합치므로 새 표지가 옛 읽기의 걸림을 가리지 못한다 — 옛 읽기도 이어 본 글에 돌아 10차에도 11차에도 통과하던 줄 바꿈으로 쪼갠 글이 막힐 수 있고 막는 쪽으로만 틀린다(D-1118 ⑭)."
        self.assertIn(sentence, request_doc_line("- **다시 검사**"), "docs/AI_REQUEST.md 8절 '다시 검사' 줄의 두 읽기 문장이 바뀌었다 — 문서와 이 시험을 함께 고친다")
        self.assertNotEqual(RP._OLD_READING, RP._NEW_READING)                                                                                # 읽기 둘이 정말 다르다

    def test_item_fourteen_says_where_the_cover_equation_the_same_reading_overlaps_and_the_united_span_do_not_hold(self):                  # 13차 — 검증 S12-1·S12-2·S12-3·Q12-1
        text = row("D-1118")
        for sentence in (
            "12차의 덮음 = 10차의 덮음 ∪ 11차의 덮음 — 이 등식은 이어 볼 줄이 없는 글, 곧 한 줄이거나 줄 바꿈마다 라벨이 이어지는 글에서만 성립하고",
            "여러 줄 답의 덮음은 12차의 덮음 = 11차의 덮음 ∪ (옛 읽기를 11차와 같은 길 — 줄마다 본 것과 이어 본 것 — 로 돌린 덮음)이고",
            "이어 본 글에서 옛 읽기가 더 잡는 막힘 가운데에는 10차도 11차도 통과시키던 글이 있다",
            "12차가 새로 더한 막힘이고, 막는 쪽으로만 틀린다",
            "두 읽기의 걸림 자리가 겹치면 대개 같은 인용을 두 가지로 읽은 것이라",
            "그 겹침 사슬에 다른 읽기의 걸림이 하나라도 겹치면 같은 읽기끼리의 걸림도 합친 자리 하나에 든다(덮는 자리는 줄지 않고 걸림의 개수가 줄 수 있다",
            "옛 읽기의 어긋난 짝이 서로 다른 두 인용에 걸치면 합친 자리 하나가 두 인용과 그 사이 글을 모두 덮는다 — 판정과 이유 코드는 같고 덮는 글자만 늘 뿐이다",
            "걸림 자리로 글자를 칠하는 화면이 있다면 칸이 줄고 사이 글자까지 칠할 수 있다는 것은 추정이다",
        ):
            self.assertIn(sentence, text, f"D-1118 (나)·⑭ 의 범위 문장이 바뀌었거나 사라졌다: {sentence[:44]}")
        for old_claim in ("(되살린 옛 막힘)", "설명하는 되살린 옛 막힘이고", "두 읽기의 걸림 자리가 겹치면 같은 인용을 두 가지로 읽은 것이라"):
            self.assertNotIn(old_claim, text, f"범위를 밝히지 않은 옛 문장이 되돌아왔다: {old_claim}")
        self.assertIn("검증자 S 의 무작위 표본(실제 AI 답의 비율이 아니다)", text)                                                                # 숫자는 지어낸 표본이라는 단서가 붙어 있다

    def test_the_timing_paragraph_gives_ratios_within_thirty_percent_and_says_no_test_pins_the_time_values(self):                       # 13차 — 검증 S12-7·Q12-6·S12-5 의 E06
        text = row("D-1118")
        start = text.index("(사) **잰 값 — 11차**")
        timing = text[start:text.index("⑬ **11차", start)]
        for narrow in ("0.98배에서 1.02배 안이고", "인용 훑기만 따로 재면", "시간이 1.9배에서 2.1배다", "모두 0.8초 안이며", "새 표지만 있는 글은 1.0배("):
            self.assertNotIn(narrow, timing, f"(사) 에 좁은 띠의 배율 '{narrow}' 이 되돌아왔다 — 검증자 재측정은 약 ±30% 안에서만 재현됐다")
        for needed in ("말하는 것은 11차 소스와의 배율(약 ±30%", "(구현자가 11차에 잰 값은", "12차에는 다시 재지 않았다", "`TextView` 만들기를 빼고 훑기만 재면", "시간 값과 배율은 부하에 흔들려 시험으로 못박지 않는다"):
            self.assertIn(needed, timing, f"(사) 에 '{needed}' 가 없다")
        monotone = read("tests/test_assist_quote_monotone.py")
        self.assertIn("class LinearTest", monotone)                                                                                          # 문장이 가리키는 선형 시간 시험이 있고
        self.assertIn("def executed_steps", monotone)                                                                                        # 시간이 아니라 실행한 줄 수를 센다
        self.assertNotIn("perf_counter", monotone)


class QuoteAndLineKnownLimitsTest(unittest.TestCase):
    """12차 — D-1118 (라)·(바)·AI_REQUEST 10절이 알려진 한계로 적은 따옴표·번호·줄 이어 보기의 빈틈이 지금 소스의 동작 그대로다(통과하는 모양을 실제로 넣어 본다). 관문이 달라지면 이 시험이 문장을 고치게 한다."""
    Q = "침구는계절마다바꿔덮는편이좋다"            # 재료에 없는 15자 — 읽히기만 하면 막힌다
    REVERSED = ("»{q}«", "›{q}‹", "‚{q}‘", "‟{q}”", "〝{q}〟")

    def test_reversed_pairs_are_not_read_as_quotes_and_pass(self):
        for shape in self.REVERSED:
            sentence = "앞말 " + shape.format(q=self.Q) + " 뒷말"
            self.assertEqual(reading_of_paragraph(sentence), ("pass", True, set()), shape)
        self.assertEqual(reading_of_paragraph("앞말 «" + self.Q + "» 뒷말"), ("block", False, {R.CODE_UNGROUNDED_QUOTE}))           # 맞게 쓴 짝은 막는다
        self.assertIn("거꾸로 쓴 짝(`»…«`·`›…‹`·`‚…‘`·`‟…”`·`〝…〟`)은 여는 표지와 닫는 표지가 서로 맞지 않아 짝으로 읽지 않으므로 통과한다(10차에도 같다", row("D-1118"))
        self.assertIn("닫는 표지가 먼저 오는 거꾸로 쓴 짝(`»…«` 같은 모양)", read("docs/AI_REQUEST.md"))

    def test_an_unclosed_corner_bracket_inside_a_straight_quote_hides_that_quote_from_both_readings(self):
        for opener in ("「", "『"):
            sentence = '앞말 "앞말 ' + opener + self.Q + '" 뒷말'
            self.assertEqual(reading_of_paragraph(sentence), ("pass", True, set()), opener)                    # 10차부터 있던 구멍 — 합쳐도 그대로다
        self.assertEqual(reading_of_paragraph('「앞말 "' + self.Q + '" 뒷말'), ("block", False, {R.CODE_UNGROUNDED_QUOTE}))        # 낫표가 곧은 인용 앞에 있으면 읽힌다
        for opener in ("«", "‹", "„", "〝"):
            sentence = '앞말 "앞말 ' + opener + self.Q + '" 뒷말'
            self.assertEqual(reading_of_paragraph(sentence), ("block", False, {R.CODE_UNGROUNDED_QUOTE}), opener)                     # 새 표지는 12차가 이 구멍을 만들지 않는다
        self.assertIn('(`"앞말 「…" 뒷말`·`"앞말 『…" 뒷말`) 낫표가 곧은 따옴표의 닫힘을 막아 그 인용을 읽지 못한다', row("D-1118"))
        self.assertIn("곧은 따옴표 안쪽에 닫히지 않은 낫표 `「`·`『` 가 열려 있으면 그 곧은 따옴표 인용은 짝이 되지 못해 읽지 못한다((라) 알려진 한계)", row("D-1118"))
        self.assertIn("곧은 따옴표 안쪽에 닫히지 않고 열린 낫표(`「`·`『`)가 낀 인용은 읽지 못하고(둘 다 10차부터 같다)", read("docs/AI_REQUEST.md"))

    def test_a_number_split_by_a_tab_or_u2800_is_not_seen_by_the_request_side_and_is_blocked_only_as_an_ungrounded_number(self):
        shapes = ("카드는 4111{s}1111{s}1111{s}1111 이에요.", "번호는 900101{s}1234567 이에요.")
        for separator in ("\t", chr(0x2800)):
            for shape in shapes:
                sentence = shape.format(s=separator)
                self.assertNotIn(R.KIND_PERSONAL_NUMBER, {item.kind for item in R.check_user_text("user_facts", sentence)}, repr(separator))
                self.assertEqual(reading_of_paragraph(sentence), ("block", False, {rules.CODE_UNGROUNDED_NUMBER}), repr(separator))
        for sentence in (CARD_SENTENCE, RESIDENT_SENTENCE):
            self.assertIn(R.KIND_PERSONAL_NUMBER, {item.kind for item in R.check_user_text("user_facts", sentence)})                    # 공백으로 나눈 번호는 요청서 쪽도 번호로 본다
        self.assertIn("탭이나 점자 공백(U+2800)처럼 접는 공백(U+00A0·U+1680·U+2000–U+200A·U+202F·U+205F·U+3000) 밖의 글자로 나눠 쓴 카드·주민 번호는 요청서 쪽 점검이 번호로 보지 않고(10차에도 같다)", row("D-1118"))

    def test_a_line_break_that_is_u2028_or_u2029_followed_by_a_label_word_is_not_joined(self):
        first, second = "이 영양제를 먹으면 당뇨가", "완치됩니다."
        for separator in (chr(0x2028), chr(0x2029)):
            joined = reading_of("문단: " + first + separator + second)
            self.assertEqual((joined[0], joined[1], joined[2]), ("block", False, {R.CODE_HEALTH_CLAIM}), repr(separator))             # 라벨 글자가 없으면 이어 본다
            for label_part in ("문단: " + second, " 문단: " + second):
                split = reading_of("문단: " + first + separator + label_part)
                self.assertEqual((split[0], split[1], split[2]), ("review", True, {R.CODE_HEALTH_EVIDENCE}), repr(separator))          # 라벨 글자가 바로 오면 이어 보지 못한다
        newline = reading_of("문단: " + first, "문단: " + second)
        self.assertEqual((newline[0], newline[2]), ("review", {R.CODE_HEALTH_EVIDENCE}))                                                # 줄 바꿈 다음 줄이 라벨이면 새 줄이다(설계)
        self.assertIn("반대로 줄 바꿈이 U+2028·U+2029 이고 그 바로 뒤(공백·탭은 건너뛴다)에 라벨 낱말과 콜론(`문단:`)이 글자 그대로 오면 이어 보지 않는다", row("D-1118"))

    def test_more_than_a_hundred_evidence_findings_push_a_later_name_review_out_of_the_hundred_cap(self):
        name_line = "문단: 이 차는 서울대학교 김민준 교수가 권했어요."
        evidence = [f"문단: {chr(0xAC00 + index * 7)}마을 분들은 하루 세 번 이 차를 마시면 혈압이 내려갑니다." for index in range(120)]
        alone = reading_of(name_line, wide=True)
        self.assertEqual((alone[0], alone[2], alone[4]), ("review", {R.CODE_UNGROUNDED_NAME}, False))
        before_cap = reading_of(*evidence[:98], name_line, wide=True)
        self.assertEqual((before_cap[0], before_cap[2], before_cap[3]), ("review", {R.CODE_HEALTH_EVIDENCE, R.CODE_UNGROUNDED_NAME}, rules.MAX_FINDINGS))        # 걸림이 100건에 닿아도 이름이 아직 들어 있다
        at_cap = reading_of(*evidence[:100], name_line, wide=True)
        self.assertEqual((at_cap[0], at_cap[1], at_cap[2], at_cap[3], at_cap[4]), ("review", True, {R.CODE_HEALTH_EVIDENCE}, rules.MAX_FINDINGS, True))                  # 이름 확인이 한도에 밀려 안 보이고 잘렸다는 표시만 남는다
        blocked = reading_of(*evidence[:100], name_line, "문단: 이 영양제를 먹으면 암이 완치됩니다.", wide=True)
        self.assertEqual((blocked[0], blocked[1], blocked[3]), ("block", False, rules.MAX_FINDINGS))
        self.assertIn(R.CODE_HEALTH_CLAIM, blocked[2])                                                                                            # 막힘 걸림은 정렬이 먼저라 판정은 막힘 그대로다
        self.assertIn("한 답의 걸림은 최대 100건이라 건강 근거 확인이 100건에 이르면 그 뒤의 확인 권장(이름 확인 등)은 한도에 밀려 보이지 않을 수 있다", row("D-1118"))
        self.assertIn("한 답의 걸림은 최대 100건이라 건강 근거 확인이 100건에 이르면 뒤쪽 확인 권장(이름 확인 등)이 밀려 보이지 않을 수 있다", read("docs/AI_REQUEST.md"))
        self.assertEqual(rules.MAX_FINDINGS, 100)

    def test_the_examples_item_fourteen_gives_for_the_joined_text_the_same_reading_chain_and_the_two_quote_union_behave_as_the_row_says(self):        # 13차
        text = row("D-1118")
        one_line, first, second = '전문가는 "가나다라마바사 아자»" 라고 말합니다.', '전문가는 "가나다라마바사', ' 아자»" 라고 말합니다.'
        chain, two_quotes = '"„침구는계절마다바꿔덮는편이좋다”“""', "„침구는계절마다바꿔덮는편이좋다“ „다른 문장은 이것입니다 길게“"
        for example in (one_line, first, second, chain, two_quotes):
            self.assertIn(f"`{example}`", text, f"D-1118 에 예 `{example}` 가 없다 — 문서와 이 시험을 함께 고친다")
        tenth, eleventh, twelfth = three_layers("문단: " + one_line)
        self.assertEqual((bool(tenth), bool(eleventh), bool(twelfth)), (True, False, True))                                    # 한 줄은 10차 막힘 · 11차 통과 · 12차 막힘
        tenth, eleventh, twelfth = three_layers("문단: " + first + "\n" + second)
        self.assertEqual((bool(tenth), bool(eleventh), bool(twelfth)), (False, False, True))                                   # 둘로 쪼개면 10차 통과 · 11차 통과 · 12차 막힘
        tenth, eleventh, twelfth = three_layers("문단: " + first + "\n" + second.replace("»", ""))
        self.assertEqual((bool(tenth), bool(eleventh), bool(twelfth)), (False, False, False))                                  # 닫는 » 를 빼면 9자라 셋 다 통과(대조)
        tenth, eleventh, twelfth = three_layers(chain)
        self.assertEqual((len(eleventh), len(twelfth)), (2, 1))                                                                # 같은 읽기끼리 겹친 둘이 다른 읽기의 걸림이 닿으면 하나로 든다
        tenth, eleventh, twelfth = three_layers(two_quotes)
        self.assertEqual((len(eleventh), len(twelfth)), (2, 1))                                                                # 옛 읽기의 어긋난 짝이 두 인용에 걸치면 둘과 그 사이 글을 덮는 하나가 된다
        self.assertEqual([(item.start, item.end) for item in twelfth], [(0, len(two_quotes))])
        self.assertEqual({item.level for item in twelfth + eleventh}, {rules.VERDICT_BLOCK})                                   # 판정은 막힘 그대로


if __name__ == "__main__":
    unittest.main()
