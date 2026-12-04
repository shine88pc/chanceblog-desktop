"""AI 보완 한 바퀴 시험(AI-1b — 결정 D-1100·D-1102·D-1105·D-1107·D-1118) — 요청서 → (공급자 또는 복사·붙여 넣기) → 답 읽기 → 문장. 네트워크·시크릿·Qt 없이 돈다.

지키는 것:
  1) **공급자 없이도 한 바퀴가 돈다** — 요청서를 복사해 쓰는 AI 에 붙이고 받은 답을 붙여 넣어 읽는다. 앱이 AI 를 부르지 않고 바깥을 건드리지도 않는다.
  2) `FakeAssistant("ok")` 한 바퀴 — 항목마다 통과한 제안이 하나씩 나온다. 공급자는 한 번만 불린다(재시도 0).
  3) 실패는 모두 문장 하나로 끝나고(다음 행동 단추 포함) 글은 그대로다 — `NullAssistant` 는 '연결 없이도 쓸 수 있어요'(카드 코드 `ASSIST_UNAVAILABLE`).
  4) **`추가 보완` 요청서에는 막힌 *종류*만 간다** — 걸린 문장·앞 제안의 글은 가지 않는다. 횟수는 `보완하기` 1 + `추가 보완` 3 에서 멈춘다.
  5) 단추를 누르기 전에는 요청서를 준비하지도 AI 를 부르지도 않는다(설계서 K-5).
  6) 비밀·번호·연락처·경로·원고 표지가 한 바퀴 어디에서도(거절·실패·문장·`repr`·예외·로그·출력) 되풀이되지 않는다.
"""
import dataclasses
import io
import socket
import subprocess
import sys
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import messages as M  # noqa: E402
from chanceblog_desktop.assist import provider as P  # noqa: E402
from chanceblog_desktop.assist import reply as RP  # noqa: E402
from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.assist import session as S  # noqa: E402
from chanceblog_desktop.content import quality_rules as rules  # noqa: E402

PARAS = (                                                  # 서로 다른 문단(관문이 되풀이로 보지 않게) — 숫자·경험담·인사가 없다
    "이 부분은 읽는 분이 알아 두면 좋은 일반적인 안내를 차분하게 정리한 문단이에요. 상황에 따라 다를 수 있으니 필요한 만큼만 참고하시면 충분해요.",
    "처음 고를 때는 사용하는 공간과 계절을 먼저 떠올려 보면 선택이 한결 쉬워져요. 식구마다 편안하게 느끼는 정도가 달라서 천천히 비교해 보는 것이 좋아요.",
    "관리할 때는 제품에 붙은 안내 문구를 먼저 확인하는 습관이 도움이 돼요. 세탁이나 건조는 제품마다 방법이 다르니 안내를 따르는 쪽이 안전해요.",
    "보관하는 곳은 통풍이 잘 되고 습기가 적은 곳이 무난해요. 오래 두었던 것은 꺼내서 한 번 털어 주고 환기시키면 훨씬 산뜻해져요.",
    "소재마다 촉감과 무게감이 달라서 취향에 맞는 쪽을 고르면 만족하기 쉬워요. 가볍게 덮는 것을 좋아하는 분도 있고 묵직한 느낌을 좋아하는 분도 있어요.",
    "계절이 바뀔 때는 두께를 조절할 수 있는 구성을 생각해 보는 것도 방법이에요. 한 가지로 모든 계절을 나기보다 나누어 쓰면 관리가 편해요.",
)
HEADINGS = ("고르는 기준", "관리 방법")
BLOCKED_SENTENCE = "직접 써 보니 정말 만족스러웠어요."          # `FakeAssistant("blocked")` 가 첫 덩어리에 넣는 문장 — 관문이 막는 경험 단정
ASK = "가격을 비교하는 말투는 조심해 주세요"
LENGTH = R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300, headings=HEADINGS)
INTRO = R.Improvement(R.IMP_INTRO, metric="intro_keyword")
STRUCTURE = R.Improvement(R.IMP_STRUCTURE, metric="heading_count", measured=2, target_low=4, add=2)
TITLE = R.Improvement(R.IMP_TITLE, metric="title_count", count=3, title_max=40)
TIMING = R.Improvement(R.IMP_TIMING, metric="timing")
ALL_ITEMS = (LENGTH, INTRO, STRUCTURE, TITLE, TIMING)

# 어디에도 되풀이되면 안 되는 값 — 열쇠·번호·연락처·경로는 시험 소스에 통째로 두지 않고 실행할 때 조립한다(저장소 점검의 열쇠 모양 검사에 걸리지 않게).
SECRET = "AIza" + "Xy" * 18
GITHUB = "gh" + "p_" + "a1B2" * 9
PHONE = "010" + "-" + "7391" + "-" + "6482"
EMAIL = "canary.person" + "@" + "example" + ".com"
WIN_PATH = "C:" + chr(92) + "Users" + chr(92) + "canaryperson" + chr(92) + "Desktop" + chr(92) + "secret.txt"
FORBIDDEN = {"secret": SECRET, "github": GITHUB, "phone": PHONE, "email": EMAIL, "win_path": WIN_PATH}


def make_info():
    return R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불", "극세사"), sub_keywords=("보관", "세탁"), blog="네이버 블로그", audience="30대 직장인", tone="친근한 존댓말", post_type="정보형")


def make_pieces(*items, ask="", facts="", extra=()):
    pieces = [make_info(), R.Structure(HEADINGS), R.TimingSignals(("지금은 12월 초(겨울 시작)",)), R.Improvements(tuple(items or (LENGTH, INTRO))), *extra]
    if ask:
        pieces.append(R.UserAsk(ask))
    if facts:
        pieces.append(R.UserFacts(facts))
    return pieces


def make_request(*items, ask="", facts="", extra=()):
    result = R.build_request(make_pieces(*items, ask=ask, facts=facts, extra=extra))
    assert isinstance(result, R.Request), getattr(result, "problems", None)
    return result


def hand_answer(request):
    """사용자가 요청서를 복사해 쓰는 AI 에 붙이고 받은 답을 손으로 흉내 낸다 — 항목마다 표지·라벨을 지킨 글(공급자 코드를 쓰지 않는다)."""
    lines, used = [], 0

    def paragraph():
        nonlocal used
        used += 1
        return "문단: " + PARAS[(used - 1) % len(PARAS)]

    for spec in request.items:
        lines.append(f"[[보완 {spec.number}]]")
        if spec.kind == R.IMP_TITLE:
            lines += ["목록: 차근차근 알아보는 선택 기준", "목록: 처음이라면 이것부터 살펴보세요"]
        elif spec.kind == R.IMP_STRUCTURE:
            lines += ["소제목: 먼저 알아 둘 점", paragraph(), "소제목: 마무리 정리", paragraph()]
        elif spec.headings:
            for heading in spec.headings[:2]:
                lines += [f"소제목: {heading}", paragraph()]
        else:
            lines += ["소제목: " + R.NO_HEADING_TEXT, paragraph()]
        lines.append(f"[[끝 {spec.number}]]")
    return "\n".join(lines)


class NothingMayHappen:
    """부르면 시험이 실패하는 장치들을 한꺼번에 덮어쓴다 — 접속·스레드·하위 프로세스·시계 기다림·파일 열기."""

    def __enter__(self):
        def boom(*args, **kwargs):
            raise AssertionError("한 바퀴 코드가 바깥을 건드렸다")

        self.patches = [mock.patch.object(socket, "socket", boom), mock.patch.object(socket, "create_connection", boom), mock.patch.object(socket, "getaddrinfo", boom),
                        mock.patch.object(threading.Thread, "start", boom), mock.patch.object(threading, "Timer", boom), mock.patch.object(subprocess, "Popen", boom),
                        mock.patch.object(time, "sleep", boom), mock.patch("builtins.open", boom)]
        for patch in self.patches:
            patch.start()
        return self

    def __exit__(self, *exc):
        for patch in reversed(self.patches):
            patch.stop()
        return False


class CopyPasteLapTest(unittest.TestCase):
    def test_a_lap_without_any_provider_reads_every_item(self):
        request = make_request(ask=ASK)
        self.assertEqual([spec.kind for spec in request.items], [R.IMP_LENGTH, R.IMP_INTRO, R.IMP_FREE])
        reading = RP.read_answer(hand_answer(request), request)
        self.assertTrue(reading.ok)
        self.assertEqual([item.number for item in reading.proposals], [1, 2, 3])
        self.assertEqual([item.number for item in reading.selectable], [1, 2, 3])
        self.assertEqual(reading.missing_numbers, ())
        self.assertEqual(reading.block_codes, ())
        self.assertEqual(reading.counts.selectable, 3)
        self.assertEqual(reading.counts.blocked, 0)
        self.assertIsNone(M.for_reading(reading))

    def test_the_whole_lap_touches_nothing_outside(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), self.assertNoLogs(), NothingMayHappen():
            request = make_request(*ALL_ITEMS, ask=ASK, facts="우리 집은 거실이 좁아요")
            reading = RP.read_answer(hand_answer(request), request)
            for proposal in reading.proposals:
                M.for_proposal(proposal)
            M.for_reading(reading)
            S.Rounds().next_round()
        self.assertTrue(reading.ok)
        self.assertEqual(out.getvalue() + err.getvalue(), "")

    def test_the_copied_text_is_exactly_the_request_text(self):
        request = make_request(ask=ASK)
        self.assertIs(type(request.text), str)
        self.assertIn(ASK, request.text)
        self.assertEqual(request.chars, len(request.text))
        self.assertLessEqual(request.chars, R.MAX_REQUEST_CHARS)
        self.assertEqual(R.build_request(make_pieces(ask=ASK)).text, request.text)         # 같은 재료 → 같은 글

    def test_pasting_the_request_back_instead_of_an_answer_is_not_taken_as_one(self):
        request = make_request(ask=ASK)
        reading = RP.read_answer(request.text, request)
        self.assertEqual(reading.selectable, ())
        self.assertEqual(reading.counts.selectable, 0)

    def test_a_partial_answer_keeps_what_it_read_and_names_what_is_missing(self):
        request = make_request(ask=ASK)
        lines = hand_answer(request).split("\n")
        cut = lines.index("[[보완 3]]")
        reading = RP.read_answer("\n".join(lines[:cut]), request)
        self.assertTrue(reading.ok)
        self.assertEqual([item.number for item in reading.selectable], [1, 2])
        self.assertEqual(reading.missing_numbers, (3,))
        self.assertEqual(M.missing_text(3), "보완 3 은 답에 없었어요.")

    def test_an_answer_with_no_marker_is_unreadable_and_says_what_to_do(self):
        request = make_request(ask=ASK)
        reading = RP.read_answer("알겠습니다. 위 재료로 이렇게 쓰면 됩니다.", request)
        self.assertEqual(reading.status, RP.STATUS_UNREADABLE)
        self.assertEqual(reading.selectable, ())
        sentence = M.for_reading(reading)
        self.assertEqual(sentence.code, M.FORMAT_UNREADABLE)
        self.assertEqual(sentence.actions, (M.ACT_RECOPY, M.ACT_VIEW_ONLY))

    def test_an_empty_paste_is_a_sentence_and_not_an_error(self):
        request = make_request(ask=ASK)
        for text in ("", "   \n\n\t  "):
            with self.subTest(text=repr(text)):
                reading = RP.read_answer(text, request)
                self.assertEqual(M.for_reading(reading).code, M.EMPTY_PASTE)
                self.assertEqual(reading.selectable, ())


class FakeProviderLapTest(unittest.TestCase):
    def test_an_ok_lap_gives_one_passing_proposal_per_item(self):
        request = make_request(*ALL_ITEMS, ask=ASK)
        self.assertEqual(len(request.items), 6)
        provider = P.FakeAssistant("ok")
        result = P.ask_once(provider, request)
        self.assertIsInstance(result, P.Answer)
        self.assertEqual(provider.calls, 1)
        self.assertIs(provider.last_request, request)
        reading = RP.read_answer(result.text, request)
        self.assertTrue(reading.ok)
        self.assertEqual([item.number for item in reading.selectable], [1, 2, 3, 4, 5, 6])
        self.assertEqual(reading.counts.blocked, 0)
        self.assertEqual(reading.counts.truncated, 0)
        self.assertEqual(reading.counts.shape, 0)
        self.assertEqual(reading.missing_numbers, ())
        self.assertEqual([item.kind for item in reading.proposals], [R.IMP_LENGTH, R.IMP_INTRO, R.IMP_STRUCTURE, R.IMP_TITLE, R.IMP_TIMING, R.IMP_FREE])
        self.assertEqual([item.metric for item in reading.proposals][:5], ["length_chars", "intro_keyword", "heading_count", "title_count", "timing"])

    def test_an_ok_lap_for_items_that_name_no_headings_takes_the_front_heading_line(self):
        """소제목 이름을 하나도 모르는 요청서(분량 보완·사용자 부탁만 있는 경우)에서는 가짜 AI 도 `소제목: (없음)` 앞머리 줄로 쓰고, 읽는 쪽도 그 모양을 받아들인다."""
        bare = R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300)
        request = R.build_request([make_info(), R.Improvements((bare, INTRO)), R.UserAsk(ASK)])
        self.assertIsInstance(request, R.Request, getattr(request, "problems", None))
        self.assertEqual([spec.headings for spec in request.items], [(), (), ()])
        result = P.ask_once(P.FakeAssistant("ok"), request)
        self.assertIsInstance(result, P.Answer)
        self.assertEqual(result.text.count("소제목: " + R.NO_HEADING_TEXT), 3)
        reading = RP.read_answer(result.text, request)
        self.assertEqual([(item.kind, item.selectable, item.issues) for item in reading.proposals], [(R.IMP_LENGTH, True, ()), (R.IMP_INTRO, True, ()), (R.IMP_FREE, True, ())])

    def test_the_provider_is_asked_once_even_when_the_answer_is_bad(self):
        for mode in ("ok", "truncated", "blocked", "malformed", "empty", "raise"):
            with self.subTest(mode=mode):
                provider = P.FakeAssistant(mode)
                P.ask_once(provider, make_request(ask=ASK))
                self.assertEqual(provider.calls, 1)

    def test_every_failure_mode_ends_in_one_sentence_with_next_buttons(self):
        expected = {"quota": M.QUOTA_EXHAUSTED, "denied": M.QUOTA_EXHAUSTED, "timeout": M.BUSY, "busy": M.BUSY, "raise": M.BUSY, "offline": M.OFFLINE, "no_key": M.NO_KEY, "empty": M.EMPTY_RESULT}
        request = make_request(ask=ASK)
        for mode, code in expected.items():
            with self.subTest(mode=mode):
                result = P.ask_once(P.FakeAssistant(mode), request)
                self.assertIsInstance(result, P.Failure)
                sentence = M.for_failure(result)
                self.assertEqual(sentence.code, code)
                self.assertTrue(sentence.text)
                self.assertTrue(sentence.actions)
                self.assertTrue(set(sentence.actions) <= M.ACTIONS)
                self.assertNotIn("Traceback", sentence.text)
                self.assertNotIn("fake provider failure", sentence.text)

    def test_a_truncated_answer_shows_the_last_proposal_but_will_not_let_it_in(self):
        request = make_request(*ALL_ITEMS, ask=ASK)
        reading = RP.read_answer(P.ask_once(P.FakeAssistant("truncated"), request).text, request)
        self.assertEqual([item.number for item in reading.selectable], [1, 2, 3, 4, 5])
        last = reading.proposals[-1]
        self.assertTrue(last.truncated)
        self.assertFalse(last.selectable)
        self.assertEqual(reading.counts.truncated, 1)
        self.assertEqual([note.kind for note in reading.notes], [RP.NOTE_TRUNCATED])
        self.assertEqual(M.note_text(reading.notes[0]), "보완 6 은 끝 표시가 없어 참고용으로만 보여 드려요(글에 넣을 수 없어요).")

    def test_a_blocked_answer_blocks_only_the_proposal_with_the_forbidden_sentence(self):
        request = make_request(*ALL_ITEMS, ask=ASK)
        reading = RP.read_answer(P.ask_once(P.FakeAssistant("blocked"), request).text, request)
        self.assertTrue(reading.ok)
        self.assertEqual([item.number for item in reading.selectable], [2, 3, 4, 5, 6])
        first = reading.proposals[0]
        self.assertTrue(first.verdict.blocked)
        self.assertFalse(first.selectable)
        self.assertTrue(first.block_codes)
        sentence = M.for_proposal(first)
        self.assertEqual(sentence.code, M.GATE_BLOCKED)
        self.assertNotIn(BLOCKED_SENTENCE, sentence.text)
        self.assertIn(M.ACT_EXTRA, sentence.actions)
        for item in reading.proposals[1:]:
            self.assertIsNone(M.for_proposal(item))

    def test_a_malformed_answer_ends_in_the_unreadable_sentence(self):
        request = make_request(ask=ASK)
        reading = RP.read_answer(P.ask_once(P.FakeAssistant("malformed"), request).text, request)
        self.assertEqual(M.for_reading(reading).code, M.FORMAT_UNREADABLE)


class NullLapTest(unittest.TestCase):
    def test_the_null_assistant_lap_ends_in_the_no_connection_sentence(self):
        request = make_request(ask=ASK)
        with NothingMayHappen():
            result = P.ask_once(P.NullAssistant(), request)
        self.assertIsInstance(result, P.Failure)
        self.assertEqual(result.kind, P.FAIL_UNAVAILABLE)
        sentence = M.for_failure(result)
        self.assertEqual(sentence.code, M.NO_CONNECTION)
        self.assertEqual(sentence.catalog_code, P.ERROR_CODE_UNAVAILABLE)
        self.assertEqual(sentence.actions, (M.ACT_COPY, M.ACT_EDIT))
        self.assertIn("AI 연결 없이도 쓸 수 있어요", sentence.text)

    def test_after_the_null_failure_the_copy_and_paste_lap_still_works(self):
        request = make_request(ask=ASK)
        self.assertIsInstance(P.ask_once(P.NullAssistant(), request), P.Failure)
        reading = RP.read_answer(hand_answer(request), request)
        self.assertEqual(len(reading.selectable), len(request.items))


class SecondRoundTest(unittest.TestCase):
    def test_the_second_request_carries_the_blocked_kinds_and_nothing_of_the_first_answer(self):
        first = make_request(*ALL_ITEMS, ask=ASK)
        answer = P.ask_once(P.FakeAssistant("blocked"), first).text
        reading = RP.read_answer(answer, first)
        self.assertTrue(reading.block_codes)
        second = make_request(*ALL_ITEMS, ask=ASK, extra=(R.BlockedKinds(reading.block_codes),))
        for code in reading.block_codes:
            self.assertIn(R.REASON_NAMES[code], second.text)
        self.assertIn(R.REASON_NAMES[reading.block_codes[0]], second.text)
        self.assertNotIn(BLOCKED_SENTENCE, second.text)
        self.assertNotIn("만족스러웠어요", second.text)
        for paragraph in PARAS:
            self.assertNotIn(paragraph, second.text)
        for line in answer.split("\n"):
            if line.startswith("문단: "):
                self.assertNotIn(line[len("문단: "):], second.text)
        self.assertNotEqual(first.text, second.text)
        self.assertEqual(R.BlockedKinds(reading.block_codes).kind, R.MaterialKind.BLOCKED_KINDS)

    def test_the_second_lap_reads_with_the_same_gate_and_the_blocked_one_stays_blocked_everywhere(self):
        first = make_request(*ALL_ITEMS, ask=ASK)
        reading = RP.read_answer(P.ask_once(P.FakeAssistant("blocked"), first).text, first)
        second = make_request(*ALL_ITEMS, ask=ASK, extra=(R.BlockedKinds(reading.block_codes),))
        again = RP.read_answer(P.ask_once(P.FakeAssistant("blocked"), second).text, second)
        self.assertEqual([item.number for item in again.selectable], [2, 3, 4, 5, 6])
        self.assertTrue(again.proposals[0].verdict.blocked)
        for item in (reading.proposals[0], again.proposals[0]):
            self.assertFalse(item.selectable)
            self.assertFalse(dataclasses.replace(item).selectable)                      # 복사해 다시 만들어도 같다

    def test_the_rounds_end_after_the_first_lap_and_three_extras(self):
        rounds, labels, requests = S.Rounds(), [], []
        reading = None
        while not rounds.exhausted:
            labels.append(rounds.next_label)
            extra = (R.BlockedKinds(reading.block_codes),) if reading is not None and reading.block_codes else ()
            request = make_request(*ALL_ITEMS, ask=ASK, extra=extra)
            requests.append(request)
            reading = RP.read_answer(P.ask_once(P.FakeAssistant("blocked"), request).text, request)
            rounds = rounds.next_round()
        self.assertEqual(labels, [S.LABEL_FIRST, S.LABEL_EXTRA, S.LABEL_EXTRA, S.LABEL_EXTRA])
        self.assertEqual(len(requests), 4)
        self.assertEqual(rounds.next_label, "")
        self.assertEqual(M.for_rounds(rounds).code, M.ROUNDS_EXHAUSTED)
        with self.assertRaises(S.RoundsExhausted):
            rounds.next_round()
        self.assertIsNone(M.for_rounds(S.Rounds(3)))

    def test_the_second_request_has_the_same_items_and_the_same_order(self):
        first = make_request(*ALL_ITEMS, ask=ASK)
        second = make_request(*ALL_ITEMS, ask=ASK, extra=(R.BlockedKinds((rules.CODE_EXPERIENCE,)),))
        self.assertEqual([(item.number, item.kind, item.metric) for item in first.items], [(item.number, item.kind, item.metric) for item in second.items])


class ButtonOnlyTest(unittest.TestCase):
    def test_nothing_prepares_a_request_or_calls_a_provider_before_the_button(self):
        def boom(*args, **kwargs):
            raise AssertionError("단추를 누르기 전에 요청서를 준비하거나 공급자를 불렀다")

        with mock.patch.object(R, "build_request", boom), mock.patch.object(R, "assemble_prompt", boom), mock.patch.object(R, "recheck", boom), \
                mock.patch.object(P, "ask_once", boom), mock.patch.object(RP, "read_answer", boom):
            pieces = make_pieces(*ALL_ITEMS, ask=ASK, facts="사실", extra=(R.BlockedKinds(tuple(R.REASON_NAMES)),))
            rounds = S.Rounds()
            providers = (P.FakeAssistant("ok"), P.NullAssistant())
            for item in pieces:
                repr(item)
            repr(rounds), repr(providers)
            M.message(M.NO_CONNECTION)
            M.message(M.SAVE_CONFIRM)
            self.assertEqual(rounds.next_label, S.LABEL_FIRST)
        self.assertEqual(providers[0].calls, 0)
        self.assertIsNone(providers[0].last_request)

    def test_the_buttons_names_in_the_sentences_exist(self):
        for code in M.CODES:
            sentence = M.message(code, **{name: (1 if name in ("n", "limit") else "확인할 것") for name in ("n", "reasons", "reason") if "{" + name + "}" in M._TABLE[code][0]})
            self.assertTrue(set(sentence.actions) <= M.ACTIONS, code)
        self.assertIn(S.LABEL_EXTRA, M.ACTIONS)


class NoLeakTest(unittest.TestCase):
    def build(self, place, value):
        pieces = [make_info(), R.Structure(HEADINGS), R.Improvements((INTRO,))]
        pieces.append(R.UserAsk(f"앞 문장 {value} 뒤 문장") if place == "ask" else R.UserFacts(f"앞 사실 {value} 뒤 사실"))
        return R.build_request(pieces)

    def test_a_forbidden_value_in_a_user_place_is_refused_and_never_repeated(self):
        for name, value in FORBIDDEN.items():
            for place in ("ask", "facts"):
                with self.subTest(name=name, place=place):
                    out, err = io.StringIO(), io.StringIO()
                    with redirect_stdout(out), redirect_stderr(err), self.assertNoLogs():
                        refusal = self.build(place, value)
                        self.assertIsInstance(refusal, R.Refusal)
                        sentence = M.for_refusal(refusal)
                        carriers = [repr(refusal), str(refusal.problems), repr(refusal.problems), repr(refusal.dropped), sentence.text, repr(sentence), str(refusal.kinds), M.where_label(refusal.problems[0].where)]
                    for carrier in carriers:
                        self.assertNotIn(value, carrier)
                    self.assertEqual(out.getvalue() + err.getvalue(), "")
                    self.assertEqual(sentence.code, M.PRECHECK_BLOCKED)
                    self.assertGreaterEqual(refusal.count(), 1)

    def test_a_forbidden_value_added_after_the_request_was_made_stops_before_the_provider(self):
        for name, value in FORBIDDEN.items():
            with self.subTest(name=name):
                request = make_request(ask=ASK)
                forged = dataclasses.replace(request, text=request.text + "\n" + value)
                provider = P.FakeAssistant("ok")
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err), self.assertNoLogs():
                    result = P.ask_once(provider, forged)
                    sentence = M.for_failure(result) if isinstance(result, P.Failure) else None
                self.assertIsInstance(result, P.Failure)
                self.assertEqual(result.kind, P.FAIL_PRECHECK)
                self.assertEqual(provider.calls, 0)
                self.assertEqual(sentence.code, M.SEND_BLOCKED)
                for carrier in (repr(result), str(result), sentence.text, repr(sentence), out.getvalue(), err.getvalue()):
                    self.assertNotIn(value, carrier)

    def test_a_paragraph_body_cannot_ride_along_as_any_kind_of_material(self):
        body = "CANARY원고본문문장표지는이렇게길게이어지는문단입니다"
        for odd in (body, [body], (body,), {"body": body}, b"x", None, 7):
            with self.subTest(kind=type(odd).__name__):
                refusal = R.build_request(make_pieces(ask=ASK) + [odd])
                self.assertIsInstance(refusal, R.Refusal)
                self.assertIn(R.KIND_MATERIAL, refusal.kinds)
                for carrier in (repr(refusal), str(refusal.problems), M.for_refusal(refusal).text):
                    self.assertNotIn(body, carrier)

    def test_exceptions_for_wrong_calls_never_carry_the_value(self):
        value = SECRET
        calls = (lambda: P.FakeAssistant(value), lambda: M.message(value), lambda: M.message(M.NOTHING_TO_IMPROVE, n=value), lambda: M.message(M.ASK_TOO_LONG, n=value),
                 lambda: S.Rounds(value), lambda: M.note_text(value), lambda: M.missing_text(value), lambda: M.for_failure(value), lambda: M.for_refusal(value), lambda: M.for_reading(value),
                 lambda: M.for_proposal(value), lambda: M.for_rounds(value), lambda: M.issue_text(value), lambda: M.cleaned_text(value), lambda: P.Failure(value, "x"),
                 lambda: R.Request(value, (), (), (), "", "", (), (), (), ()))
        for index, call in enumerate(calls):
            with self.subTest(call=index):
                with self.assertRaises((TypeError, ValueError)) as caught:
                    call()
                self.assertNotIn(value, str(caught.exception))
                self.assertNotIn(value, repr(caught.exception))

    def test_a_reader_given_a_wrong_request_or_text_does_not_echo_it(self):
        request = make_request(ask=ASK)
        for text in (SECRET, PHONE, WIN_PATH):
            with self.subTest(text=text[:4]):
                reading = RP.read_answer(text, request)
                self.assertEqual(reading.selectable, ())
                for carrier in (repr(reading), str(reading.notes), repr(reading.counts), repr(reading.cleaned), M.for_reading(reading).text):
                    self.assertNotIn(text, carrier)

    def test_a_forbidden_value_inside_an_answer_block_is_blocked_and_never_repeated(self):
        request = make_request(ask=ASK)
        for name in ("secret", "github", "phone", "win_path"):
            value = FORBIDDEN[name]
            with self.subTest(name=name):
                lines = hand_answer(request).split("\n")
                at = lines.index("[[끝 1]]")
                lines.insert(at, f"문단: 이 항목은 참고용 설명이에요 {value} 입니다.")
                reading = RP.read_answer("\n".join(lines), request)
                first = reading.proposals[0]
                self.assertFalse(first.selectable, name)
                self.assertTrue(first.verdict.blocked, name)
                sentence = M.for_proposal(first)
                carriers = [repr(reading), repr(first), repr(first.verdict), sentence.text, repr(sentence), str(reading.notes), repr(reading.counts)]
                carriers += [repr(part) for block in first.blocks for part in block.parts]
                for carrier in carriers:
                    self.assertNotIn(value, carrier)
                self.assertEqual([item.number for item in reading.selectable][:1], [2] if len(reading.proposals) > 1 else [])

    def test_the_whole_lap_with_clean_materials_prints_and_logs_nothing(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), self.assertNoLogs():
            request = make_request(*ALL_ITEMS, ask=ASK, facts="우리 집은 거실이 좁아요")
            for mode in P.FAKE_MODES:
                result = P.ask_once(P.FakeAssistant(mode), request)
                if isinstance(result, P.Answer):
                    RP.read_answer(result.text, request)
                else:
                    M.for_failure(result)
        self.assertEqual(out.getvalue() + err.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
