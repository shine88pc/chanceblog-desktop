"""AI-4 관문 강화 — 병적 입력에서도 상한 안에서는 몇 초를 넘지 않는다(`check_ai_reply`와 표 찾기 함수들). 길이에 비례해 늘어나는 것은 아니니 읽을 수 있는 길이 상한을 올리려면 이 시험의 숫자를 다시 잰다.

지키는 것:
  1) 읽을 수 있는 길이(`reply_limit`) 끝까지 찬 병적 입력 — 줄바꿈·공백 연속·`# `·`제목 ` 반복·대괄호 열림·'AI '/'다음은 ' 반복·NFKC 비용이 큰 글자·긴 숫자·키 모양·경로 모양 반복 …(48 가지)을
     본문으로, 제목 한도 끝까지 찬 것을 제목으로 — 모두 넉넉한 상한 안에 끝나고 결과가 판정 자료형이다. 상한 `LIMIT_SECONDS = 8.0` 은 실제 측정(개발 PC 1만 2천 자:
     가장 느린 것 0.55초, 검증 PC 최악 0.96초, 나머지 약 0.1초 안팎 — 이 PC 에서 0.03~0.13초)의 8~15배로 잡은 **안전망**일 뿐이다. 시간은 CPU 시간으로 재므로(아래 7)) 다른 프로세스에 밀려 굶는 PC 에서 벽시계가 100배 넘게 부풀어도 이 칸은 그대로다 — 가드를 떼어도 최악 모양이 상한 안에 들어 시간만으로는 잡지 못한다. 가드가 빠지는 것은
     아래 2)의 이유 코드 시험(`InputGuardsTest`·`QuadraticShapesAreRefusedBeforeTheRegexTest`)이 잡는다.
  2) 표의 줄 머리 정규식 둘(`(?m)^\\s*…`)이 제곱 시간이 되는 모양(길게 이어진 줄바꿈·공백)은 **정규식을 돌리기 전에** 막힌다 — 시간이 아니라 결과의 이유 코드로 지킨다(느린 PC 에서도 흔들리지 않는다).
  3) 가드(공백·줄바꿈 연속 200자)가 허락하는 가장 나쁜 모양(200자 연속이 되풀이되는 글)도 상한 안이다.
  4) 읽을 수 있는 길이를 넘는 답은 읽지 않는다(길이만 본다) — 수백만 자도 순식간.
  5) 금지 표현은 길이 상한(`MAX_FORBIDDEN_PHRASE_CHARS`)을 넘으면 버려진다 — 600자짜리 200개는 판정에 쓰이지 않고(상한이 없으면 수 초에서 십수 초가 걸린다) 상한 안의 것은 빨리 끝난다. 시간이 아니라 결과(`accepted_phrases` 가 비어 있다)로 지킨다.
  6) 이 모듈·`quality_rules`·`reply_gate` 의 설명이 '길이에 비례한다'고 쓰지 않고 '상한을 올리려면 다시 잰다'고 쓴다(비례하지 않는다 — 표 11번 `[대상` 되풀이와 NFKC 정규화는 제곱 꼴이다).
  7) 시간 칸은 벽시계(`perf_counter`)가 아니라 이 프로세스가 실제로 쓴 CPU 시간(`time.process_time()`)으로 잰다 — 한도 숫자는 그대로다. 다른 프로세스가 CPU 를 나눠 써서 굶는 PC 에서는 벽시계만 부풀어 일이 늘지 않았는데도 거짓으로 빨개졌다
     (실측: 같은 모양에서 벽시계 2.75초·CPU 0.06초 — 40배 넘게. 3.12 에서 `#newline` 한 칸이 벽시계 8.77초로 한도를 넘어 빨갰는데 같은 모양을 다시 재니 CPU 시간은 0.06~0.08초였다 — 100배가 넘는다.
     144개 모양 가운데 CPU 시간이 가장 큰 것(`U+0F73`)도 0.6초 안팎이었다). `check_ai_reply` 는 잠자기도 입출력도 없는 순수 계산이라 CPU 시간이 곧 일의 양이다.
     한계: CPU 시간은 잠자기·입출력 기다림을 못 잰다 — 이 함수에는 그런 것이 없어 지금은 문제가 아니고, 생기면 이 시간 칸으로는 그 멈춤을 못 잡는다. 윈도의 CPU 시간 눈금은 약 16밀리초라 짧은 호출은 0.0 으로 읽히기도 하지만 한도 비교에는 문제가 없다.
     동작 시험(WIP13): 잠자는 가짜 관문은 0.1초 미만(상한 — 벽시계로 돌아가면 빨강), CPU 를 태우는 가짜 관문은 0.02초 이상(하한 — 타이머가 늘 0 이면 빨강)으로 재져야 한다.
     글자 못은 `timed` 안 주석에 옛 시계 이름을 적기만 해도 틀리게 빨개진다 — 그 안 주석에는 적지 않는다.
"""
import inspect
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
    # 시간은 CPU 시간으로 잰다 — 머리 설명 7)
    start = time.process_time()
    verdict = reply_gate.check_ai_reply(reply, **kw)
    return time.process_time() - start, verdict


class PathologicalInputsTest(unittest.TestCase):
    def test_every_shape_at_the_body_limit_finishes_fast_with_a_verdict(self):
        source = inspect.getsource(timed)                                       # 머리 설명 7) — 시간 칸은 CPU 시간이다. 벽시계(perf_counter)로 되돌리면 느린 PC 에서 일이 늘지 않았는데도 거짓으로 빨개진다
        self.assertIn("process_time", source, "timed() 가 CPU 시간(time.process_time)으로 재지 않는다 — 머리 설명 7)")
        self.assertNotIn("perf_counter", source, "timed() 가 벽시계(perf_counter)로 돌아갔다 — 머리 설명 7)")
        original = reply_gate.check_ai_reply                                      # 글자 못에 더해 동작으로도 본다(S6-4) — 잠자기만 하는 가짜 관문을 재면 CPU 시간 칸은 0 에 가깝고 벽시계·`time.monotonic()` 이면 0.2초 가까이 나온다
        reply_gate.check_ai_reply = lambda reply, **kw: time.sleep(0.2)
        try:
            slept, _ = timed("x")
        finally:
            reply_gate.check_ai_reply = original
        self.assertLess(slept, 0.1, "timed() 가 CPU 시간이 아니라 벽시계로 잰다(잠자기 0.2초가 재졌다) — 머리 설명 7)")

        def burn(reply, **kw):                                                # 하한(WIP13 Q7-4) — CPU 를 태우는 가짜 관문은 CPU 시간으로 0.05초 이상 재져야 한다. 태우는 길이를 CPU 시간으로 정해 굶는 PC 에서도 같다
            until = time.process_time() + 0.05
            while time.process_time() < until:
                pass
        reply_gate.check_ai_reply = burn
        try:
            burned, _ = timed("x")
        finally:
            reply_gate.check_ai_reply = original
        self.assertGreaterEqual(burned, 0.02, "timed() 가 CPU 를 태운 가짜 관문의 시간을 못 잰다(CPU 를 0.05초 태웠는데 0.02초 미만) — 시간 칸이 늘 0 이면 아래 시간 한도가 비어 모든 모양이 초록이 된다(Q7-4)")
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
    """제곱 시간 모양(실측: 줄바꿈 6천 개 0.5초·1만 2천 개 2.0초·2만 4천 개 8.1초 — 이 PC 실측이라 증가 비율이 중요하고 절대값은 PC·부하에 따라 다르다)은 읽지 않고 이유 코드로 막힌다."""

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
        # 이름의 'linear' 는 옛 이름이다(바꾸지 않는다 — 시험 id 가 그대로여야 한다). 재는 것은 길이에 비례함이 아니라 '가드가 허락하는 입력이면 찾기 함수만 불러도 상한 안에 끝남' 이다
        run = qr.MAX_WHITESPACE_RUN
        reply = ("가" + "\n" * (run - 1) + "제목: 나") * (BODY // (run + 8))
        start = time.process_time()
        hits = qr.leak_hits(reply)
        titles = qr.title_ban_hits(reply, forbidden=["나"])
        self.assertLess(time.process_time() - start, LIMIT_SECONDS)
        self.assertTrue(hits)
        self.assertTrue(titles)

    def test_the_guard_also_counts_runs_split_by_invisible_characters(self):
        reply = "x" + (" " * 100 + "\u200b") * 100 + "제목: 가"
        self.assertLessEqual(len(reply), BODY)
        verdict = reply_gate.check_ai_reply(reply)
        self.assertEqual(verdict.codes(), (qr.CODE_WHITESPACE,))


class LongForbiddenPhraseTest(unittest.TestCase):
    """금지 표현의 길이 상한 — 상한이 없으면 12,000자 'a' 에 'a…ab' 꼴 200개가 표현 600자에서 1,500자까지 수 초~십수 초(PC·부하에 따라 다르다 — 검증 실측) 걸린다. 시간 단언은 느슨하게 두고 결과(버려짐)로 지킨다."""

    def test_two_hundred_phrases_of_600_characters_are_dropped_and_change_nothing(self):
        phrases = ["a" * 599 + chr(0x4E00 + index) for index in range(qr.MAX_FORBIDDEN_PHRASES)]
        text = "a" * 12000
        self.assertEqual(len(set(phrases)), qr.MAX_FORBIDDEN_PHRASES)
        self.assertEqual(qr.accepted_phrases(phrases), ())
        start = time.process_time()
        self.assertEqual(qr.forbidden_hits(text, phrases), ())
        _, verdict = timed(text, forbidden=phrases)
        self.assertLess(time.process_time() - start, LIMIT_SECONDS)
        self.assertNotIn(qr.CODE_FORBIDDEN, verdict.codes())
        self.assertEqual(verdict.verdict, qr.VERDICT_REVIEW)                                 # 한 문단이 12,000자 — 문단 길이 확인 권장만 걸린다
        self.assertEqual(verdict.codes(), (qr.CODE_STRUCTURE,))

    def test_two_hundred_phrases_at_the_length_cap_are_used_and_still_fast(self):
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        phrases = ["a" * (limit - 1) + chr(0x4E00 + index) for index in range(qr.MAX_FORBIDDEN_PHRASES)]
        self.assertEqual(len(qr.accepted_phrases(phrases)), qr.MAX_FORBIDDEN_PHRASES)
        seconds, verdict = timed("a" * 12000, forbidden=phrases)
        self.assertLess(seconds, LIMIT_SECONDS)
        self.assertNotIn(qr.CODE_FORBIDDEN, verdict.codes())
        seconds, verdict = timed("앞 " + phrases[-1] + " 뒤", forbidden=phrases)               # 상한 안의 표현은 그대로 쓰인다 — 마지막(200번째)도 걸린다
        self.assertLess(seconds, LIMIT_SECONDS)
        self.assertEqual([item.detail for item in verdict.findings if item.code == qr.CODE_FORBIDDEN], ["forbidden-%d" % qr.MAX_FORBIDDEN_PHRASES])


class ExplanationsDoNotOverstateTest(unittest.TestCase):
    def test_the_three_explanations_do_not_say_linear_and_say_to_remeasure(self):
        # 길이에 비례한다는 문장은 사실이 아니었다(표 11번 `[대상` 되풀이·NFKC 정규화는 제곱 꼴) — 글자를 쪼개 이 시험 자신이 그 글자를 담지 않게 한다
        linear = "선" + "형"
        for name, text in (("content/quality_rules.py", qr.__doc__), ("service/reply_gate.py", reply_gate.__doc__), ("이 시험", globals()["__doc__"])):
            with self.subTest(explanation=name):
                self.assertNotIn(linear, text)
                self.assertIn("다시 잰다", text)

    def test_this_explanation_says_the_clock_is_cpu_time_not_a_slow_pc_factor_of_the_wall_clock(self):
        # Q4-7 — 시간 칸이 CPU 시간으로 재게 된 뒤에는 '시험이 3–6배 느린 PC' 같은 벽시계 말이 사실과 맞지 않는다(굶는 PC 에서 벽시계는 100배 넘게 부풀지만 CPU 시간은 그대로다 — 머리 설명 7))
        text = globals()["__doc__"]
        self.assertNotIn("3–6배 느린", text)
        self.assertIn("시간은 CPU 시간으로 재므로", text)
        self.assertIn("벽시계가 100배 넘게 부풀어도", text)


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
