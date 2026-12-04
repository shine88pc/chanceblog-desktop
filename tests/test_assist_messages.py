"""실패·빈 결과·한도·키 없음 문장 시험(AI-1b — 설계서 C 표·`docs/AI_REQUEST.md` 9절) — 순수 계산이라 네트워크·시크릿·Qt 없이 돈다.

지키는 것:
  1) 모든 상황 코드의 **문장·다음 행동 단추 이름·카드 코드**를 한 줄씩 못박는다 — 문구를 다듬을 때는 이 표를 같은 고침에서 바꾼다(뜻 — 글은 그대로이고 다음 행동은 이것 — 은 아래 시험이 지킨다).
  2) 실패 종류·거절 종류·읽기 상태·막힘 이유 코드 **어느 것도 문장 없이 비지 않는다**(빠진 짝이 있으면 시험이 먼저 실패한다).
  3) 문장은 쉬운 말('-요' 문체)이고 개발 말투가 없다. 걸린 글의 값은 어느 문장에도 들어가지 않는다(번호·개수·고정 이름만).
  4) 빈칸 값은 형이 정해져 있다 — 틀리면 `ValueError`, 이유 칸의 허용 밖 글자는 일반 문구로 바뀐다.
"""
import dataclasses
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import messages as M  # noqa: E402
from chanceblog_desktop.assist import provider as P  # noqa: E402
from chanceblog_desktop.assist import reply as RP  # noqa: E402
from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.assist import session as S  # noqa: E402
from chanceblog_desktop.content import quality_rules as rules  # noqa: E402
from chanceblog_desktop.errors import CATALOG  # noqa: E402

EDIT, COPY, GO = "직접 고치기", "복사", "위치로 이동"


class SentencePinsTest(unittest.TestCase):
    # (코드, 빈칸 값, 문장, 다음 행동 단추들, 카드 코드) — 설계서 C 표·AI_REQUEST.md 9절의 문장을 옮긴 것(9절이 더 새롭다. 앱이 직접 보내는 길의 문장은 C 표 그대로)
    PINS = (
        (M.NO_CONNECTION, {}, "AI 연결 없이도 쓸 수 있어요. 요청서를 복사해서 쓰는 AI 에 붙여 넣으세요. AI 를 안 써도 아래 '직접 고치기' 로 계속할 수 있어요.", (COPY, EDIT), "ASSIST_UNAVAILABLE"),
        (M.NO_KEY, {}, "앱이 직접 부르려면 키가 필요해요. 설정에서 키를 등록하거나 요청서를 복사해서 쓰세요.", ("설정으로", COPY), ""),
        (M.PRECHECK_BLOCKED, {"n": 3}, "요청서에 비밀번호·키·번호처럼 보이는 글이 3곳 있어서 요청서를 만들지 않았어요(종류와 위치만 알려 드려요). 그 부분을 고친 뒤 다시 해 주세요.", (GO, EDIT), ""),
        (M.SEND_BLOCKED, {"n": 3}, "보낼 내용에 비밀번호·키·번호처럼 보이는 글이 3곳 있어서 보내지 않았어요(종류와 위치만 알려 드려요). 그 부분을 고친 뒤 다시 눌러 주세요.", (GO, EDIT), ""),
        (M.PRECHECK_HIDDEN, {"n": 2}, "프롬프트나 적어 둔 사실에 눈에 보이지 않는 글자나 답 표시 모양이 2곳 있어서 요청서를 만들지 않았어요. 그 부분을 지운 뒤 다시 해 주세요.", (GO, EDIT), ""),
        (M.PRECHECK_SAFETY, {}, "이 글감은 안전 점검에서 멈춘 주제라 AI 요청서를 만들지 않았어요. 글은 그대로예요.", (EDIT,), ""),
        (M.PRECHECK_TOO_LONG, {}, "요청서가 너무 길어서 만들지 않았어요(8,000자까지 쓸 수 있어요). 적어 둔 사실이나 프롬프트를 줄여 주세요.", ("줄여 쓰기", EDIT), ""),
        (M.PRECHECK_MISSING, {}, "요청서를 만들 재료가 모자라요. 주제와 핵심 키워드가 있는지 확인해 주세요. 글은 그대로예요.", (EDIT,), ""),
        (M.ASK_TOO_LONG, {"n": 412}, "프롬프트는 300자까지 쓸 수 있어요(지금 412자).", ("줄여 쓰기",), ""),
        (M.NOTHING_TO_IMPROVE, {}, "지금은 보완할 곳이 눈에 띄지 않아요. 부탁할 말을 프롬프트에 적으면 그 말로 요청서를 만들어요.", ("프롬프트에 적기", "그대로 두기"), ""),
        (M.QUOTA_EXHAUSTED, {}, "오늘 AI 에 부탁할 수 있는 횟수를 다 썼어요. 내일 다시 열려요. 지금은 요청서를 복사해 쓰시거나 직접 고쳐 주세요.", (COPY, EDIT), ""),
        (M.BUSY, {}, "AI 가 지금 바빠요. 글은 그대로예요. 잠시 뒤 다시 누르거나 직접 고쳐 주세요.", ("다시 누르기", EDIT), ""),
        (M.OFFLINE, {}, "인터넷에 연결되지 않아 보내지 못했어요. 글은 그대로예요.", (COPY, EDIT), ""),
        (M.EMPTY_RESULT, {}, "AI 가 답을 주지 않았어요. 글은 바뀌지 않았어요.", ("다시 부탁", EDIT), ""),
        (M.CANCELLED, {}, "취소했어요. 글은 바뀌지 않았어요.", ("다시 부탁", EDIT), ""),
        (M.EMPTY_PASTE, {}, "붙여 넣은 글이 비어 있어요. 글은 바뀌지 않았어요.", ("답을 붙여 넣기", EDIT), ""),
        (M.NO_ANSWER_FROM_AI, {}, "AI 에서 답을 받지 못했다면 글은 그대로예요. 칸을 비워 두고 직접 고치거나 나중에 다시 해 보세요.", (EDIT, "나중에 다시 보완하기"), ""),
        (M.FORMAT_UNREADABLE, {}, "AI 의 답에서 보완 내용을 찾지 못했어요. 요청서 끝의 '형식' 대로 쓰라고 AI 에게 다시 부탁해 보세요.", ("요청서 다시 복사", "참고용으로만 보기"), ""),
        (M.PASTE_TOO_LONG, {}, "붙여 넣은 글이 너무 길어서 읽지 못했어요. 요청서 끝의 '형식' 안의 글만 쓰라고 AI 에게 다시 부탁해 보세요.", ("요청서 다시 복사", "참고용으로만 보기"), ""),
        (M.GATE_BLOCKED, {"reasons": "직접 써 본 것처럼 쓴 문장 1곳(문장 보기)"}, "이 제안은 글에 넣을 수 없어요: 직접 써 본 것처럼 쓴 문장 1곳(문장 보기).", ("추가 보완", "되돌리기"), ""),
        (M.ROUNDS_EXHAUSTED, {}, "이 글은 추가 보완을 세 번 모두 썼어요. 직접 고치거나 '되돌리기' 로 돌아갈 수 있어요.", (EDIT, "되돌리기"), ""),
        (M.MERGE_BLOCKED, {"reason": "분량 초과"}, "합쳐 보니 '분량 초과' 때문에 다음 단계로 갈 수 없어요.", (EDIT, "되돌리기"), ""),
        (M.SAVE_CONFIRM, {}, "저장하면 AI 반영 전으로 되돌릴 수 없어요.", ("저장", "저장 안 하고 나가기", "계속 쓰기"), ""),
    )

    def test_every_code_is_pinned_exactly_once(self):
        pinned = [code for code, *_rest in self.PINS]
        self.assertEqual(len(pinned), len(set(pinned)))
        self.assertEqual(set(pinned), set(M.CODES))
        self.assertEqual(len(M.CODES), len(set(M.CODES)))

    def test_sentence_actions_and_card_code_of_every_code(self):
        for code, slots, text, actions, catalog in self.PINS:
            made = M.message(code, **slots)
            self.assertEqual((made.code, made.text, made.actions, made.catalog_code), (code, text, actions, catalog), code)

    def test_action_names_are_the_known_buttons_and_every_known_button_is_used(self):
        used = {action for _code, _slots, _text, actions, _catalog in self.PINS for action in actions}
        self.assertEqual(used, set(M.ACTIONS))
        self.assertEqual(M.ACT_EXTRA, S.LABEL_EXTRA)
        for code in M.CODES:
            self.assertTrue(M.message(code, **{name: value for _code, slots, *_r in self.PINS if _code == code for name, value in slots.items()}).actions, code)

    def test_the_card_code_exists_in_the_error_catalog(self):
        self.assertIn("ASSIST_UNAVAILABLE", CATALOG)
        self.assertEqual(M.message(M.NO_CONNECTION).catalog_code, P.ERROR_CODE_UNAVAILABLE)
        self.assertEqual({code for code, slots, text, actions, catalog in self.PINS if catalog}, {M.NO_CONNECTION})


class MeaningTest(unittest.TestCase):
    """문구는 다듬어질 수 있어도 뜻은 그대로다 — 글은 바뀌지 않았다는 말·다음 행동·쉬운 말·개발 말투 없음."""

    BANNED = ("API", "HTTP", "JSON", "token", "Exception", "Traceback", "None", "null", "undefined", "provider", "request", "예외", "스택", "에러", "서버", "소켓", "프로바이더", "객체")
    FORMAL = re.compile(r"(?:합니다|입니다|됩니다|한다|된다|있다|없다|않는다)[.:]")

    def messages(self):
        for code, slots, *_rest in SentencePinsTest.PINS:
            yield code, M.message(code, **slots)

    def test_failure_rows_say_the_text_is_unchanged(self):
        for code in (M.BUSY, M.OFFLINE, M.EMPTY_RESULT, M.CANCELLED, M.EMPTY_PASTE, M.NO_ANSWER_FROM_AI, M.PRECHECK_SAFETY, M.PRECHECK_MISSING):
            text = M.message(code).text
            self.assertIn("글은", text, code)
            self.assertTrue("그대로" in text or "바뀌지 않" in text, code)

    def test_no_row_claims_something_was_published_saved_or_sent_to_an_ai(self):
        for code, made in self.messages():
            for word in ("게시했", "올렸", "발행했", "저장했", "전송했", "보냈어요"):
                self.assertNotIn(word, made.text, code)

    def test_no_developer_words_and_a_polite_style(self):
        for code, made in self.messages():
            for word in self.BANNED:
                self.assertNotIn(word, made.text, code)
            self.assertIsNone(self.FORMAL.search(made.text), code)
            self.assertRegex(made.text, r"요[.:)(\s]", code)

    def test_the_prompt_box_is_called_prompt_the_way_the_screen_does(self):
        self.assertIn("프롬프트", M.message(M.NOTHING_TO_IMPROVE).text)
        self.assertIn("프롬프트", M.message(M.ASK_TOO_LONG, n=1).text)

    def test_the_numbers_in_the_sentences_come_from_the_constants(self):
        self.assertIn(f"{R.MAX_ASK_CHARS}자까지", M.message(M.ASK_TOO_LONG, n=1).text)
        self.assertIn(f"{R.MAX_REQUEST_CHARS:,}자까지", M.message(M.PRECHECK_TOO_LONG).text)

    def test_the_two_precheck_wordings_differ_by_path(self):
        """요청서를 만드는 길('만들지 않았어요')과 앱이 직접 보내는 길('보내지 않았어요')은 문장이 다르다."""
        self.assertIn("만들지 않았어요", M.message(M.PRECHECK_BLOCKED, n=1).text)
        self.assertNotIn("보내지 않았어요", M.message(M.PRECHECK_BLOCKED, n=1).text)
        self.assertIn("보내지 않았어요", M.message(M.SEND_BLOCKED, n=1).text)


class MessageFunctionTest(unittest.TestCase):
    def test_unknown_missing_extra_and_misplaced_slots_are_errors(self):
        for call in (lambda: M.message("nope"), lambda: M.message(""), lambda: M.message(None), lambda: M.message(M.PRECHECK_BLOCKED), lambda: M.message(M.PRECHECK_BLOCKED, n=1, extra=2),
                     lambda: M.message(M.NO_KEY, n=1), lambda: M.message(M.ASK_TOO_LONG, n=1, limit=5), lambda: M.message(M.ASK_TOO_LONG), lambda: M.message(M.GATE_BLOCKED, reason="x"),
                     lambda: M.message(M.MERGE_BLOCKED, reasons="x")):
            with self.assertRaises((ValueError, TypeError)):
                call()

    def test_number_slots_take_plain_non_negative_ints_only(self):
        for bad in ("3", 3.0, -1, True, None, [3], 10 ** 9 + 1):
            with self.assertRaises(ValueError, msg=repr(bad)):
                M.message(M.PRECHECK_BLOCKED, n=bad)
        self.assertIn("0곳", M.message(M.PRECHECK_BLOCKED, n=0).text)
        self.assertIn("1,234곳", M.message(M.PRECHECK_BLOCKED, n=1234).text)

    def test_reason_slots_take_text_only_and_replace_odd_characters_with_a_general_phrase(self):
        for bad in (5, None, b"x", ["a"]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                M.message(M.MERGE_BLOCKED, reason=bad)
        for odd in ("{n}", "a\nb", "<b>", "'; drop", "x" * 41, "", "한글" + chr(0x200B), "A" + chr(92) + "B", "100%"):
            made = M.message(M.MERGE_BLOCKED, reason=odd)
            self.assertEqual(made.text, "합쳐 보니 '확인할 것' 때문에 다음 단계로 갈 수 없어요.", repr(odd))
        self.assertIn("'분량 초과'", M.message(M.MERGE_BLOCKED, reason="분량 초과").text)
        self.assertIn("확인할 것", M.message(M.GATE_BLOCKED, reasons="가" * 301).text)
        self.assertIn("확인할 것", M.message(M.GATE_BLOCKED, reasons="a\nb").text)

    def test_the_message_is_frozen(self):
        made = M.message(M.BUSY)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            made.text = "다른 문장"


def refusal(*kinds, number=0):
    return R.Refusal(tuple(R.Problem(kind, "user_facts", 0, 1, number) for kind in kinds))


class ForRefusalTest(unittest.TestCase):
    def test_every_single_problem_kind_has_a_sentence(self):
        for kind in R.PROBLEM_KINDS:
            number = 412 if kind == R.KIND_ASK_TOO_LONG else 0
            made = M.for_refusal(refusal(kind, number=number))
            self.assertIn(made.code, M.CODES, kind)
            self.assertTrue(made.text and made.actions, kind)

    def test_every_pair_of_problem_kinds_has_a_sentence(self):
        for first in R.PROBLEM_KINDS:
            for second in R.PROBLEM_KINDS:
                made = M.for_refusal(refusal(first, second, number=7))
                self.assertIn(made.code, M.CODES, (first, second))

    def test_the_kind_to_sentence_map(self):
        expected = {R.KIND_SECRET: M.PRECHECK_BLOCKED, R.KIND_LOCAL_PATH: M.PRECHECK_BLOCKED, R.KIND_PERSONAL_NUMBER: M.PRECHECK_BLOCKED, R.KIND_CONTACT: M.PRECHECK_BLOCKED,
                    R.KIND_INVISIBLE: M.PRECHECK_HIDDEN, R.KIND_MARKER: M.PRECHECK_HIDDEN, R.KIND_TOO_LONG: M.PRECHECK_TOO_LONG, R.KIND_TEXT_TOO_LONG: M.PRECHECK_TOO_LONG,
                    R.KIND_ASK_TOO_LONG: M.ASK_TOO_LONG, R.KIND_SAFETY_STOP: M.PRECHECK_SAFETY, R.KIND_NOTHING: M.NOTHING_TO_IMPROVE, R.KIND_MATERIAL: M.PRECHECK_MISSING,
                    R.KIND_MISSING: M.PRECHECK_MISSING, R.KIND_ITEM: M.PRECHECK_MISSING, R.KIND_DROPPED: M.PRECHECK_MISSING}
        self.assertEqual(set(expected), set(R.PROBLEM_KINDS))
        for kind, code in expected.items():
            self.assertEqual(M.for_refusal(refusal(kind, number=412)).code, code, kind)

    def test_priority_when_several_kinds_are_present(self):
        every = [R.KIND_SECRET, R.KIND_INVISIBLE, R.KIND_TOO_LONG, R.KIND_MISSING, R.KIND_NOTHING]
        self.assertEqual(M.for_refusal(refusal(R.KIND_SAFETY_STOP, R.KIND_ASK_TOO_LONG, *every, number=412)).code, M.PRECHECK_SAFETY)
        self.assertEqual(M.for_refusal(refusal(R.KIND_ASK_TOO_LONG, *every, number=412)).code, M.ASK_TOO_LONG)
        self.assertEqual(M.for_refusal(refusal(*every)).code, M.PRECHECK_BLOCKED)
        self.assertEqual(M.for_refusal(refusal(*every[1:])).code, M.PRECHECK_HIDDEN)
        self.assertEqual(M.for_refusal(refusal(*every[2:])).code, M.PRECHECK_TOO_LONG)
        self.assertEqual(M.for_refusal(refusal(*every[3:])).code, M.PRECHECK_MISSING)                     # 재료가 모자라면 '보완할 곳 없음' 보다 먼저 말한다
        self.assertEqual(M.for_refusal(refusal(R.KIND_NOTHING, R.KIND_MATERIAL)).code, M.PRECHECK_MISSING)
        self.assertEqual(M.for_refusal(refusal(R.KIND_NOTHING, R.KIND_ITEM)).code, M.PRECHECK_MISSING)
        self.assertEqual(M.for_refusal(refusal(R.KIND_NOTHING)).code, M.NOTHING_TO_IMPROVE)

    def test_counts_are_the_places_of_the_counted_kinds_only(self):
        found = R.Refusal((R.Problem(R.KIND_SECRET, "user_facts", 0, 5), R.Problem(R.KIND_SECRET, "user_ask", 0, 5), R.Problem(R.KIND_CONTACT, "user_facts", 9, 20), R.Problem(R.KIND_INVISIBLE, "user_ask", 3, 4),
                           R.Problem(R.KIND_TOO_LONG, "request", 8000, 9000, 9000)))
        self.assertEqual(M.for_refusal(found).text, M.message(M.PRECHECK_BLOCKED, n=3).text)
        hidden = R.Refusal((R.Problem(R.KIND_INVISIBLE, "user_ask", 3, 4), R.Problem(R.KIND_MARKER, "user_facts", 0, 9), R.Problem(R.KIND_INVISIBLE, "user_facts", 12, 13)))
        self.assertEqual(M.for_refusal(hidden).text, M.message(M.PRECHECK_HIDDEN, n=3).text)
        ask = R.Refusal((R.Problem(R.KIND_ASK_TOO_LONG, "user_ask", 300, 1234, 1234),))
        self.assertIn("(지금 1,234자)", M.for_refusal(ask).text)

    def test_a_real_refusal_from_the_builder_gets_its_sentence(self):
        info = R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불",))
        item = R.Improvements((R.Improvement(R.IMP_INTRO, metric="intro_keyword"),))
        key = "AIza" + "Xy" * 18
        found = R.build_request([info, item, R.UserFacts("메모 " + key)])
        self.assertIsInstance(found, R.Refusal)
        made = M.for_refusal(found)
        self.assertEqual((made.code, made.text), (M.PRECHECK_BLOCKED, M.message(M.PRECHECK_BLOCKED, n=found.count(R.KIND_SECRET)).text))
        self.assertNotIn(key, made.text)
        self.assertEqual(M.for_refusal(R.build_request([info])).code, M.NOTHING_TO_IMPROVE)
        self.assertEqual(M.for_refusal(R.build_request([])).code, M.PRECHECK_MISSING)               # 글 정보가 없으면 보완할 곳이 없어도 '재료가 모자라요'
        self.assertEqual(M.for_refusal(R.build_request([item])).code, M.PRECHECK_MISSING)
        self.assertEqual(M.for_refusal(R.build_request([info, item], safety_stop=True)).code, M.PRECHECK_SAFETY)
        self.assertEqual(M.for_refusal(R.build_request([info, item, R.UserAsk("가" * 301)])).code, M.ASK_TOO_LONG)

    def test_only_a_refusal_is_accepted(self):
        for odd in (None, "거절", [], R.Problem(R.KIND_SECRET, "x"), object()):
            with self.assertRaises(TypeError):
                M.for_refusal(odd)


class ForFailureTest(unittest.TestCase):
    EXPECTED = {P.FAIL_UNAVAILABLE: M.NO_CONNECTION, P.FAIL_NO_KEY: M.NO_KEY, P.FAIL_QUOTA: M.QUOTA_EXHAUSTED, P.FAIL_BUSY: M.BUSY, P.FAIL_TIMEOUT: M.BUSY, P.FAIL_OFFLINE: M.OFFLINE,
                P.FAIL_EMPTY: M.EMPTY_RESULT, P.FAIL_CANCELLED: M.CANCELLED, P.FAIL_ERROR: M.BUSY}

    def test_every_failure_kind_has_a_sentence(self):
        self.assertEqual(set(self.EXPECTED) | {P.FAIL_PRECHECK}, set(P.FAILURE_KINDS))
        for kind, code in self.EXPECTED.items():
            self.assertEqual(M.for_failure(P.Failure(kind)).code, code, kind)

    def test_precheck_counts_the_places_and_never_says_zero(self):
        for number, shown in ((0, 1), (1, 1), (2, 2), (17, 17)):
            made = M.for_failure(P.Failure(P.FAIL_PRECHECK, number=number))
            self.assertEqual((made.code, made.text), (M.SEND_BLOCKED, M.message(M.SEND_BLOCKED, n=shown).text))
        odd = dataclasses.replace(P.Failure(P.FAIL_PRECHECK), number="3")
        self.assertEqual(M.for_failure(odd).code, M.SEND_BLOCKED)

    def test_the_catalog_code_follows_the_failure_only_for_the_unavailable_one(self):
        self.assertEqual(M.for_failure(P.NullAssistant().ask(None)).catalog_code, "ASSIST_UNAVAILABLE")
        self.assertEqual(M.for_failure(P.Failure(P.FAIL_BUSY)).catalog_code, "")
        self.assertEqual(M.for_failure(P.Failure(P.FAIL_NO_KEY, error_code="ASSIST_UNAVAILABLE")).catalog_code, "ASSIST_UNAVAILABLE")
        self.assertEqual(M.for_failure(P.Failure(P.FAIL_BUSY, error_code="OTHER_CODE")).catalog_code, "")

    def test_the_failure_code_text_never_reaches_the_sentence(self):
        made = M.for_failure(P.Failure(P.FAIL_QUOTA, code="exhausted", retry_at="2026-12-04T00:00:00Z"))
        self.assertEqual(made.text, M.message(M.QUOTA_EXHAUSTED).text)
        self.assertNotIn("exhausted", made.text)
        self.assertNotIn("2026", made.text)

    def test_only_a_failure_is_accepted(self):
        for odd in (None, "실패", P.Answer("글"), object()):
            with self.assertRaises(TypeError):
                M.for_failure(odd)


def make_request(*, ask=""):
    pieces = [R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불", "극세사")), R.Structure(("고르는 기준", "관리 방법")),
              R.Improvements((R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300, headings=("고르는 기준", "관리 방법")),
                              R.Improvement(R.IMP_INTRO, metric="intro_keyword")))]
    if ask:
        pieces.append(R.UserAsk(ask))
    result = R.build_request(pieces)
    assert isinstance(result, R.Request)
    return result


class ForReadingAndProposalTest(unittest.TestCase):
    def setUp(self):
        self.request = make_request()
        self.good = RP.read_answer(P.FakeAssistant("ok").ask(self.request).text, self.request)

    def test_every_reading_status_has_its_sentence(self):
        by_status = {RP.STATUS_EMPTY: RP.read_answer("", self.request), RP.STATUS_NOT_TEXT: RP.read_answer(None, self.request), RP.STATUS_TOO_LONG: RP.read_answer("가" * (RP.MAX_ANSWER_CHARS + 1), self.request),
                     RP.STATUS_UNREADABLE: RP.read_answer("표지가 없는 글입니다.", self.request), RP.STATUS_OK: self.good}
        self.assertEqual(set(by_status), set(RP.STATUSES))
        expected = {RP.STATUS_EMPTY: M.EMPTY_PASTE, RP.STATUS_NOT_TEXT: M.EMPTY_PASTE, RP.STATUS_TOO_LONG: M.PASTE_TOO_LONG, RP.STATUS_UNREADABLE: M.FORMAT_UNREADABLE}
        for status, reading in by_status.items():
            self.assertEqual(reading.status, status)
            made = M.for_reading(reading)
            if status == RP.STATUS_OK:
                self.assertIsNone(made)
            else:
                self.assertEqual(made.code, expected[status], status)
        for odd in (None, "읽기", RP.Cleaned()):
            with self.assertRaises(TypeError):
                M.for_reading(odd)

    @staticmethod
    def finding(code, start, end):
        if code in R.EXTRA_BLOCK_CODES:                      # AI-1b 가 더한 이유 코드(D-1118 ⑫) — AI-4 `make_finding` 은 모르는 코드라 이 패키지의 걸림 값으로 만든다
            return RP.GateFinding(code, rules.VERDICT_BLOCK, "x", "라벨", "라벨", start, end, 1)
        return rules.make_finding(code, "x", "라벨", start, end, 1)

    def blocked_proposal(self, *codes_and_counts):
        base = self.good.proposals[0]
        findings = []
        for code, count in codes_and_counts:
            findings += [self.finding(code, 10 * index, 10 * index + 5) for index in range(count)]
        verdict = rules.make_verdict(findings, chars=len(base.text), limit=rules.REPLY_LIMIT_MAX)
        return dataclasses.replace(base, verdict=verdict)

    def test_a_blocked_proposal_names_its_reason_and_count_and_a_clean_one_has_no_sentence(self):
        self.assertIsNone(M.for_proposal(self.good.proposals[0]))
        made = M.for_proposal(self.blocked_proposal((rules.CODE_EXPERIENCE, 1)))
        self.assertEqual(made.text, "이 제안은 글에 넣을 수 없어요: 직접 써 본 것처럼 쓴 문장 1곳(문장 보기).")
        self.assertEqual((made.code, made.actions), (M.GATE_BLOCKED, ("추가 보완", "되돌리기")))
        made = M.for_proposal(self.blocked_proposal((rules.CODE_EXPERIENCE, 2), (rules.CODE_FORBIDDEN, 1)))
        self.assertEqual(made.text, "이 제안은 글에 넣을 수 없어요: 직접 써 본 것처럼 쓴 문장 2곳(문장 보기), 블로그에서 금지한 표현 1곳(문장 보기).")

    def test_a_review_only_proposal_has_no_blocking_sentence(self):
        base = self.good.proposals[0]
        verdict = rules.make_verdict([rules.make_finding(rules.CODE_FACT_CHECK, "date", "라벨", 0, 5, 1)], chars=len(base.text), limit=rules.REPLY_LIMIT_MAX)
        self.assertIsNone(M.for_proposal(dataclasses.replace(base, verdict=verdict)))

    def test_every_block_reason_has_a_readable_name_that_passes_the_reason_filter(self):
        ai4_block, ai1b_extra = set(rules.BLOCK_CODES), {"HEALTH_CLAIM", "UNGROUNDED_QUOTE"}                 # AI-4 의 13개 + AI-1b 가 더한 둘(D-1118 ⑫) — 더한 둘은 이름으로 못박는다
        self.assertEqual(set(R.REASON_NAMES), ai4_block | ai1b_extra)
        self.assertEqual(ai1b_extra, set(R.EXTRA_BLOCK_CODES))
        for code in rules.BLOCK_CODES + R.EXTRA_BLOCK_CODES:
            made = M.for_proposal(self.blocked_proposal((code, 1)))
            self.assertIn(R.REASON_NAMES[code], made.text, code)
            self.assertNotIn("확인할 것", made.text, code)
            self.assertNotIn(code, made.text)                                                      # 코드 이름(영문)은 화면에 없다

    def test_the_reasons_of_the_request_line_and_the_sentence_share_one_name_table(self):
        request = R.build_request([R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불",)), R.Improvements((R.Improvement(R.IMP_INTRO),)), R.BlockedKinds((rules.CODE_EXPERIENCE,))])
        self.assertIsInstance(request, R.Request)
        self.assertIn(R.REASON_NAMES[rules.CODE_EXPERIENCE], request.text)
        self.assertIn(R.REASON_NAMES[rules.CODE_EXPERIENCE], M.for_proposal(self.blocked_proposal((rules.CODE_EXPERIENCE, 1))).text)

    def test_only_a_proposal_is_accepted(self):
        for odd in (None, "제안", self.good, self.good.proposals):
            with self.assertRaises(TypeError):
                M.for_proposal(odd)


class ForRoundsTest(unittest.TestCase):
    def test_only_an_exhausted_value_has_a_sentence(self):
        for made in (0, 1, 2, 3):
            self.assertIsNone(M.for_rounds(S.Rounds(made)))
        self.assertEqual(M.for_rounds(S.Rounds(4)), M.message(M.ROUNDS_EXHAUSTED))
        for odd in (None, 4, "4", object()):
            with self.assertRaises(TypeError):
                M.for_rounds(odd)


class NoteAndLabelTextTest(unittest.TestCase):
    def test_every_note_kind_has_a_sentence_and_only_numbers_are_in_it(self):
        for kind in RP.NOTE_KINDS:
            text = M.note_text(RP.Note(kind, 7))
            self.assertTrue(text.endswith("."), kind)
            self.assertNotIn("{", text)
        self.assertIn("7", M.note_text(RP.Note(RP.NOTE_UNEXPECTED, 7)))
        self.assertNotIn("7", M.note_text(RP.Note(RP.NOTE_STRAY_END, 7)))
        self.assertEqual(M.note_text(RP.Note(RP.NOTE_TRUNCATED, 2)), "보완 2 은 끝 표시가 없어 참고용으로만 보여 드려요(글에 넣을 수 없어요).")
        for number in (-3, "4", None, True, 2.0):
            self.assertIn("0", M.note_text(RP.Note(RP.NOTE_ECHO, number)), repr(number))
        for odd in (None, "알림", RP.Cleaned()):
            with self.assertRaises(TypeError):
                M.note_text(odd)

    def test_missing_text(self):
        self.assertEqual(M.missing_text(3), "보완 3 은 답에 없었어요.")
        for bad in (-1, "3", None, 2.5):
            with self.assertRaises(ValueError):
                M.missing_text(bad)

    def test_every_shape_issue_has_a_sentence(self):
        for kind in RP.SHAPE_KINDS:
            text = M.issue_text(RP.ShapeIssue(kind, 3))
            self.assertTrue(text and text.endswith("."), kind)
        for odd in (None, "문제", RP.Note(RP.NOTE_ECHO)):
            with self.assertRaises(TypeError):
                M.issue_text(odd)

    def test_cleaned_text_lists_only_what_was_removed_in_a_fixed_order(self):
        self.assertEqual(M.cleaned_text(RP.Cleaned()), "")
        self.assertEqual(M.cleaned_text(RP.Cleaned(fences=1, bold=3)), "정리한 것: 코드 블록 표시 1, 굵은 표시 3")
        self.assertEqual(M.cleaned_text(RP.Cleaned(1, 2, 3, 4, 5, 6)), "정리한 것: 코드 블록 표시 1, 굵은 표시 2, 제목 기호 3, 빈 라벨 줄 4, 앞뒤 인사 줄 5, 표지 밖 글 6")
        with self.assertRaises(TypeError):
            M.cleaned_text(None)

    def test_where_label_names_every_place_the_request_code_can_report_without_a_number(self):
        for place, name in (("keyword:2", "핵심 키워드"), ("keyword", "핵심 키워드"), ("sub_keyword:1", "보조 키워드"), ("heading:12", "소제목"), ("timing:3", "시기 신호"), ("taboo:4", "금지 표현"),
                            ("excluded:1", "다루지 않을 주제"), ("user_facts", "내가 적은 사실"), ("user_ask", "프롬프트"), ("topic", "주제"), ("blog", "블로그"), ("audience", "대상 독자"), ("tone", "말투"),
                            ("post_type", "글 종류"), ("request", "요청서"), ("post_info", "글 정보"), ("structure", "소제목 이름"), ("blocked_kinds", "관문에 걸린 이유"), ("blocked:2", "관문에 걸린 이유")):
            self.assertEqual(M.where_label(place), name, place)
        for odd in ("", "unknown:1", None, 5, "한글"):
            self.assertEqual(M.where_label(odd), "요청서", repr(odd))

    def test_every_place_a_real_refusal_or_drop_reports_has_a_name(self):
        info = R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불",))
        item = R.Improvements((R.Improvement(R.IMP_INTRO),))
        key = "AIza" + "Xy" * 18
        found = []
        for materials in ([info, item, R.UserFacts(key), R.UserAsk(key)], [info, item, R.Structure((key,)), R.TimingSignals((key,))], [info, info, item], [item], [info, item, R.UserAsk("가" * 9000)],
                          [R.PostInfo(topic="🙂", keywords=("[x]", "y", "z" * 41), sub_keywords=("<a>",), blog="<b>", audience="<c>", tone="<d>", post_type="<e>"), item, R.Taboo(("<f>",), ("<g>",)),
                           R.Structure(("<h>",)), R.TimingSignals(("<i>",)), R.BlockedKinds(("nope",))], [info, item, 5, object()], [info, R.Improvements((R.Improvement("nope"), R.Improvement(R.IMP_LENGTH)))]):
            result = R.build_request(materials)
            if isinstance(result, R.Refusal):
                found += [problem.where for problem in result.problems + result.dropped]
        self.assertGreater(len(found), 15)
        for place in found:
            if place.split(":", 1)[0] in ("improvement", "improvements"):                       # 이 둘만은 '보완할 부분' 이라는 이름이 맞다
                self.assertEqual(M.where_label(place), "보완할 부분", place)
                continue
            if place.split(":", 1)[0] in ("material", "materials"):
                self.assertEqual(M.where_label(place), "재료", place)
                continue
            self.assertNotEqual(M.where_label(place), "요청서" if place != "request" else "", place)


if __name__ == "__main__":
    unittest.main()
