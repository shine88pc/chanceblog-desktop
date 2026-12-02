"""AI-4 관문 강화 — 큰 답·병적 입력에서도 선형 시간(`check_ai_reply`와 표 찾기 함수들).

지키는 것:
  1) 읽을 수 있는 길이(`reply_limit`) 끝까지 찬 병적 입력 — 줄바꿈·공백 연속·`# `·`제목 ` 반복·대괄호 열림·'AI '/'다음은 ' 반복·NFKC 비용이 큰 글자·긴 숫자·키 모양·경로 모양 반복 …(48 가지)을
     본문으로, 제목 한도 끝까지 찬 것을 제목으로 — 모두 넉넉한 상한 안에 끝나고 결과가 판정 자료형이다. 상한은 느린 PC(시험이 3–6배 느린 때)에서도 흔들리지 않게 실제 측정(개발 PC 1만 2천 자: 가장 느린 것 0.55초,
     나머지 0.08초 이하)의 열 배 이상으로 잡았다.
  2) 표의 줄 머리 정규식 둘(`(?m)^\\s*…`)이 제곱 시간이 되는 모양(길게 이어진 줄바꿈·공백)은 **정규식을 돌리기 전에** 막힌다 — 시간이 아니라 결과의 이유 코드로 지킨다(느린 PC 에서도 흔들리지 않는다).
  3) 가드(공백·줄바꿈 연속 200자)가 허락하는 가장 나쁜 모양(200자 연속이 되풀이되는 글)도 상한 안이다.
  4) 읽을 수 있는 길이를 넘는 답은 읽지 않는다(길이만 본다) — 수백만 자도 순식간.
"""
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import quality_rules as qr  # noqa: E402
from chanceblog_desktop.service import reply_gate  # noqa: E402

LIMIT_SECONDS = 8.0
BODY = qr.reply_limit(qr.KIND_BODY)
TITLE = qr.reply_limit(qr.KIND_TITLE)
BS = chr(92)
KEY = "AI" + "za" + "A" * 35


def repeat(unit, size):
    return (unit * (size // len(unit) + 1))[:size]


def shapes(size):
    """병적 입력 48 가지 — 같은 이름이면 같은 모양(크기만 다르다)."""
    return {
        "newlines": "\n" * size, "x-newline": repeat("x\n", size), "[대상": repeat("[대상", size), "[링크 ": repeat("[링크 ", size), "AI sp": repeat("AI ", size), "AI 언어 ": repeat("AI 언어 ", size),
        "전 sp": repeat("전 ", size), "저는 AI ": repeat("저는 AI ", size), "다음은 sp": repeat("다음은 ", size), "다음은+spaces": ("다음은" + " " * 150 + "x" + repeat("다음은 ", size))[:size],
        "**": repeat("**", size), "# sp": repeat("# ", size), "#newline": repeat("#\n", size), "제목 newline": repeat("제목 \n", size), "제목 sp": repeat("제목      ", size), "!?": repeat("!?", size),
        "1 sp": repeat("1 ", size), "a1": repeat("a1", size), "digits": repeat("0123456789", size), "digits-sp": repeat("1234 5678 9012 3456 ", size), "dash-digits": repeat("123456-1234567 ", size),
        "가": repeat("가", size), "sentences": repeat("가나다 라마바. ", size), "dup words": repeat("정말 ", size), "dup sentence": repeat("같은 문장입니다. ", size), "U+0F73": repeat("\u0f73", size),
        "combining": ("가" + repeat("\u0301", size))[:size], "&nbsp;": repeat("&nbsp;", size), "{{a}}": repeat("{{a}}", size), "fence": repeat("```\n", size), "(": repeat("(", size), "quote": repeat("\"가", size),
        "직접 ": repeat("직접 ", size), "저는 ": repeat("저는 ", size), "사용해 보니 ": repeat("사용해 보니 ", size), "price": repeat("12,000원 ", size), "date": repeat("2026년 3월 4일 ", size),
        "email-ish": repeat("a@b.c ", size), "http": repeat("http://a.b/c ", size), "key-ish": repeat(KEY + " ", size), "bearer": repeat("Bearer abcdefghijklmnopqrstuvwxyz0123 ", size),
        "ZWJ": repeat("가\u200d", size), "emoji": repeat("\U0001f468\u200d\U0001f469\u200d\U0001f467", size), "backslash": repeat(BS * 2 + "서버" + BS + "공유 ", size), "C:" + BS: repeat("C:" + BS + "x ", size),
        "%": repeat("%EB%82%B4", size), "~": repeat("C:" + BS + "PROGRA~1 ", size), "mixed korean": repeat("환기는 하루에 한 번이면 충분해요. 습도는 40에서 60 사이가 좋아요. ", size),
    }


def timed(reply, **kw):
    start = time.perf_counter()
    verdict = reply_gate.check_ai_reply(reply, **kw)
    return time.perf_counter() - start, verdict


class PathologicalInputsTest(unittest.TestCase):
    def test_every_shape_at_the_body_limit_finishes_fast_with_a_verdict(self):
        for name, reply in shapes(BODY).items():
            with self.subTest(shape=name):
                self.assertLessEqual(len(reply), BODY)
                seconds, verdict = timed(reply)
                self.assertIsInstance(verdict, qr.ReplyVerdict)
                self.assertLessEqual(len(verdict.findings), qr.MAX_FINDINGS)
                self.assertLess(seconds, LIMIT_SECONDS)

    def test_every_shape_at_the_title_limit_finishes_fast_with_a_verdict(self):
        for name, reply in shapes(TITLE).items():
            with self.subTest(shape=name):
                seconds, verdict = timed(reply, kind=qr.KIND_TITLE)
                self.assertIsInstance(verdict, qr.ReplyVerdict)
                self.assertLess(seconds, LIMIT_SECONDS)

    def test_every_shape_with_every_option_on_finishes_fast(self):
        for name, reply in shapes(BODY).items():
            with self.subTest(shape=name):
                seconds, verdict = timed(reply, forbidden=["zoom", "환기"], grounded_numbers=[1, 2, 3], local_paths=["D:/work/data"], experience_given=True, user_sentences=["가나다 라마바."])
                self.assertIsInstance(verdict, qr.ReplyVerdict)
                self.assertLess(seconds, LIMIT_SECONDS)

    def test_results_are_the_expected_ones_for_a_few_shapes(self):
        codes = {name: timed(reply)[1].codes() for name, reply in shapes(BODY).items()}
        self.assertEqual(codes["newlines"], (qr.CODE_EMPTY,))
        self.assertIn(qr.CODE_SECRET, codes["key-ish"])
        self.assertIn(qr.CODE_BROKEN_SHAPE, codes["&nbsp;"])
        self.assertIn(qr.CODE_BROKEN_SHAPE, codes["{{a}}"])
        self.assertIn(qr.CODE_REPEAT, codes["dup words"])
        self.assertIn(qr.CODE_AI_LEAK, codes["**"])
        self.assertIn(qr.CODE_AI_LEAK, codes["# sp"])
        self.assertIn(qr.CODE_AI_LEAK, codes["fence"])
        self.assertIn(qr.CODE_LOCAL_PATH, codes["~"])


class QuadraticShapesAreRefusedBeforeTheRegexTest(unittest.TestCase):
    """제곱 시간 모양(실측: 줄바꿈 6천 개 0.5초·1만 2천 개 2.0초·2만 4천 개 8.1초)은 읽지 않고 이유 코드로 막힌다."""

    def test_a_long_newline_run_before_a_label_line_is_a_whitespace_block(self):
        for name, reply in (("줄바꿈 뒤 제목:", "x" + "\n" * (BODY - 10) + "제목: 가"), ("공백 뒤 # ", "x" + " " * (BODY - 10) + "# 가"), ("줄바꿈 뒤 # ", "x" + "\n" * (BODY - 10) + "# 가"),
                            ("줄바꿈 사이 글자", "x\n" + "\n" * (BODY - 10) + "y"), ("탭", "x" + "\t" * (BODY - 10) + "y")):
            with self.subTest(shape=name):
                seconds, verdict = timed(reply)
                self.assertEqual((verdict.verdict, verdict.codes()), (qr.VERDICT_BLOCK, (qr.CODE_WHITESPACE,)))
                self.assertLess(seconds, LIMIT_SECONDS)

    def test_the_worst_shape_the_guard_still_allows_is_fast(self):
        run = qr.MAX_WHITESPACE_RUN
        for name, reply in (("공백 200 되풀이", ("가" + " " * run) * (BODY // (run + 1))), ("줄바꿈 200 되풀이", ("가" + "\n" * run) * (BODY // (run + 1))),
                            ("줄바꿈 200 뒤 제목:", ("가" + "\n" * (run - 1) + "제목: 나") * (BODY // (run + 8))), ("공백 200 뒤 #", ("가\n" + " " * (run - 2) + "# 나") * (BODY // (run + 4)))):
            with self.subTest(shape=name):
                self.assertLessEqual(len(reply), BODY)
                seconds, verdict = timed(reply)
                self.assertNotIn(qr.CODE_WHITESPACE, verdict.codes())
                self.assertLess(seconds, LIMIT_SECONDS)

    def test_the_finders_alone_are_linear_on_what_the_guard_allows(self):
        run = qr.MAX_WHITESPACE_RUN
        reply = ("가" + "\n" * (run - 1) + "제목: 나") * (BODY // (run + 8))
        start = time.perf_counter()
        hits = qr.leak_hits(reply)
        titles = qr.title_ban_hits(reply, forbidden=["나"])
        self.assertLess(time.perf_counter() - start, LIMIT_SECONDS)
        self.assertTrue(hits)
        self.assertTrue(titles)

    def test_the_guard_also_counts_runs_split_by_invisible_characters(self):
        reply = "x" + (" " * 100 + "\u200b") * 100 + "제목: 가"
        self.assertLessEqual(len(reply), BODY)
        verdict = reply_gate.check_ai_reply(reply)
        self.assertEqual(verdict.codes(), (qr.CODE_WHITESPACE,))


class OverTheLimitTest(unittest.TestCase):
    def test_a_huge_reply_is_refused_in_a_blink(self):
        for size in (BODY + 1, 100_000, 5_000_000):
            with self.subTest(size=size):
                seconds, verdict = timed("가" * size)
                self.assertEqual((verdict.codes(), verdict.chars, verdict.limit), ((qr.CODE_TOO_LONG,), size, BODY))
                self.assertLess(seconds, 1.0)

    def test_a_huge_hostile_reply_is_refused_without_a_single_scan(self):
        reply = ("\n" * 190 + "제목: " + KEY + " ") * 40000
        seconds, verdict = timed(reply)
        self.assertEqual(verdict.codes(), (qr.CODE_TOO_LONG,))
        self.assertLess(seconds, 1.0)


class ResultSizeTest(unittest.TestCase):
    def test_findings_never_grow_without_bound(self):
        reply = "죄송\n" * (BODY // 3)
        verdict = reply_gate.check_ai_reply(reply)
        self.assertEqual(verdict.verdict, qr.VERDICT_BLOCK)
        self.assertLessEqual(len(verdict.findings), qr.MAX_FINDINGS)
        self.assertTrue(verdict.truncated)
        self.assertLessEqual(len(qr.leak_hits(reply)), qr.MAX_HITS)


if __name__ == "__main__":
    unittest.main()
