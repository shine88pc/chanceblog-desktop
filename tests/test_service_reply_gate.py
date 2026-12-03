"""AI-4 관문 강화 — `service/reply_gate.check_ai_reply`(AI 가 준 답 검사 묶음)의 시험: 통과·막힘·확인 권장의 경계, 이유 코드, 위치, 앞 서문·뒤 인사, 계약.

지키는 것:
  1) 깨끗한 답은 통과한다. 이유 코드마다 '걸리는 입력'은 그 코드로 막히고(확인 권장은 확인 권장으로) 이웃한 입력은 그 코드가 없다.
  2) 판정 규칙 — 막힘이 하나라도 있으면 막힘, 막힘 없이 확인 권장이 있으면 확인 권장, 둘 다 없으면 통과. 걸림은 막힘 먼저·위치 순.
  3) 표 16줄·14줄은 묶음 함수를 지나도 줄마다 걸린다(AI 흘림은 본문 어디서나, 제목 금칙은 제목 종류에서만).
  4) 위치 — 걸린 곳을 원문 줄·문장·정확한 구간으로 알리고 걸린 글 자체는 결과에 담지 않는다.
  5) AI 흘림의 `edge` — 맨 앞 서문(head)·맨 끝 인사(tail)는 그 줄만 지우고 다시 검사하면 통과하고, 본문 속 흘림(body)은 반려한다.
  6) 계약 — 부르는 모양(키워드 전용 인자)·같은 입력이면 같은 결과·예외를 내지 않음(부르는 쪽의 실수만 예외)·읽을 수 있는 길이를 넘으면 읽지 않음·사용자 문장 예외.
"""
import inspect
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_rules_cases import CLEAN_TITLES, LEAK_CASES, TITLE_CASES  # noqa: E402

from chanceblog_desktop.content import quality_rules as qr  # noqa: E402
from chanceblog_desktop.content.profiles import NaverProfile  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import reply_gate  # noqa: E402

check = reply_gate.check_ai_reply
BS = chr(92)
KEY = "AI" + "za" + "A" * 35                                              # 구글 키 모양의 가짜 값(저장소에는 키 문자열이 없다)
WIN_PATH = "C:" + BS + "Users" + BS + "kim" + BS + "a.txt"
HUNTER = "hunter2hunter2xx"

CLEAN_REPLIES = (
    "소제목: 환기하는 방법\n문단: 환기는 하루에 한 번 정도 창문을 열어 주면 좋아요. 습기가 차면 곰팡이가 생기기 쉬워요.\n목록: 아침에 창문 열기",
    "문단: 겨울에는 실내가 건조해지기 쉬워요. 가습기를 두거나 젖은 수건을 널어 두면 도움이 돼요.",
    "환기는 창문을 열어 두는 것만으로도 충분히 도움이 돼요.",
    "하루 10분만 환기해요.",
    "첫째, 창문을 활짝 열어요.\n둘째, 문을 닫고 잠시 기다려요.",
    "정말 정말 좋아요.",
)


def profile(**changes):
    return NaverProfile(key="naver_a", display_name="블로그 A", blog_url="https://blog.naver.com/example_a", **changes)


def details(verdict, code=None):
    return [item.detail for item in verdict.findings if code is None or item.code == code]


class PassTest(unittest.TestCase):
    def test_clean_replies_pass_with_no_findings(self):
        for reply in CLEAN_REPLIES:
            with self.subTest(reply=reply):
                verdict = check(reply)
                self.assertEqual((verdict.verdict, verdict.findings, verdict.label), (qr.VERDICT_PASS, (), "통과"))
                self.assertEqual((verdict.chars, verdict.limit, verdict.truncated, verdict.passed), (len(reply), qr.reply_limit(), False, True))

    def test_clean_titles_pass_as_titles(self):
        for title in CLEAN_TITLES:
            with self.subTest(title=title):
                self.assertEqual(check(title, kind=qr.KIND_TITLE).findings, ())
        two = "겨울철 실내 습도 관리법\n곰팡이를 막는 세 가지 습관"
        self.assertEqual(check(two, kind=qr.KIND_TITLE).verdict, qr.VERDICT_PASS)

    def test_a_clean_reply_passes_with_a_profile_and_a_target(self):
        verdict = check(CLEAN_REPLIES[0], profile=profile(), target_chars=500, forbidden=["없는말"], local_paths=["D:/work/data"], grounded_numbers=None)
        self.assertEqual(verdict.verdict, qr.VERDICT_PASS)


class InputGuardsTest(unittest.TestCase):
    def test_not_a_text_is_blocked_not_raised(self):
        for bad in (None, 5, 1.5, True, b"x", ["x"], {"a": 1}):
            with self.subTest(value=repr(bad)):
                verdict = check(bad)
                self.assertEqual((verdict.verdict, verdict.codes(), verdict.chars), (qr.VERDICT_BLOCK, (qr.CODE_NOT_TEXT,), 0))
                self.assertEqual(verdict.findings[0].label, "글이 아니에요")

    def test_an_empty_or_blank_reply_is_blocked(self):
        for reply in ("", "  \n\t ", "\u200b\u200d", "\n\n\n"):
            with self.subTest(reply=repr(reply)):
                verdict = check(reply)
                self.assertEqual((verdict.verdict, verdict.codes(), verdict.chars), (qr.VERDICT_BLOCK, (qr.CODE_EMPTY,), len(reply)))
        self.assertNotIn(qr.CODE_EMPTY, check(".").codes())

    def test_a_reply_over_the_limit_is_refused_and_exactly_the_limit_is_read(self):
        limit = qr.reply_limit(qr.KIND_BODY)
        over = check("가" * (limit + 1))
        self.assertEqual((over.verdict, over.codes(), over.chars, over.limit), (qr.VERDICT_BLOCK, (qr.CODE_TOO_LONG,), limit + 1, limit))
        self.assertEqual((over.findings[0].start, over.findings[0].end, over.findings[0].line), (0, limit + 1, 1))
        self.assertNotIn(qr.CODE_TOO_LONG, check("가" * limit).codes())

    def test_the_limit_follows_the_target_and_the_kind(self):
        for target, expected in ((100, qr.REPLY_LIMIT_MIN), (2000, 6000), (50000, qr.REPLY_LIMIT_MAX)):
            with self.subTest(target=target):
                self.assertEqual(check("가", target_chars=target).limit, expected)
        self.assertEqual(check("가" * 1001, target_chars=100).codes(), (qr.CODE_TOO_LONG,))
        self.assertNotIn(qr.CODE_TOO_LONG, check("가" * 1000, target_chars=100).codes())
        self.assertEqual(check("가" * 1001, kind=qr.KIND_TITLE).codes(), (qr.CODE_TOO_LONG,))
        self.assertEqual(check("가", kind=qr.KIND_TITLE).limit, qr.REPLY_LIMIT_MIN)
        self.assertEqual(check("가", profile=profile(max_chars=1500, min_chars=100)).limit, 4500)

    def test_a_reply_over_the_limit_is_not_read_at_all(self):
        limit = qr.reply_limit(qr.KIND_BODY)
        with mock.patch.object(qr, "TextView", side_effect=AssertionError("읽으면 안 된다")), mock.patch.object(reply_gate, "local_path_problem", side_effect=AssertionError("읽으면 안 된다")):
            verdict = check(("가" * 10 + KEY) * (limit // 10))
        self.assertEqual(verdict.codes(), (qr.CODE_TOO_LONG,))
        self.assertEqual(len(verdict.findings), 1)

    def test_a_huge_reply_costs_only_a_length_check(self):
        verdict = check("가" * 5_000_000)
        self.assertEqual((verdict.codes(), verdict.chars), ((qr.CODE_TOO_LONG,), 5_000_000))

    def test_a_long_whitespace_run_is_blocked_and_the_boundary_is_read(self):
        run = qr.MAX_WHITESPACE_RUN
        for name, reply in (("공백", "가" + " " * (run + 1) + "나"), ("줄바꿈", "가" + "\n" * (run + 1) + "나"), ("섞임", "가" + " \n\t" * ((run // 3) + 1) + "나"),
                            ("보이지 않는 글자로 끊음", "가" + " " * 150 + "\u200b" + " " * 150 + "나")):
            with self.subTest(case=name):
                verdict = check(reply)
                self.assertEqual((verdict.verdict, verdict.codes()), (qr.VERDICT_BLOCK, (qr.CODE_WHITESPACE,)))
        self.assertNotIn(qr.CODE_WHITESPACE, check("가" + " " * run + "나").codes())
        self.assertNotIn(qr.CODE_WHITESPACE, check("가" + "\n" * run + "나").codes())

    def test_wrong_arguments_are_the_callers_mistake(self):
        with self.assertRaises(ValueError):
            check("가", kind="poem")
        for bad in (0, -1, True, 2.5, "10"):
            with self.subTest(target_chars=bad):
                with self.assertRaises(ValueError):
                    check("가", target_chars=bad)
        with self.assertRaises(ValueError):
            check(None, kind="poem")

    def test_one_string_for_a_list_argument_is_one_item_not_its_letters(self):
        # 글 하나를 목록 자리에 넘기면 글자 하나씩 읽혀 '이 PC 의 폴더' 검사가 조용히 꺼지던 틈 — 하나짜리 목록으로 본다
        reply = "문단: 자료는 D:/work/data/x.txt 에 있어요"
        for name, given in (("목록", ["D:/work/data"]), ("튜플", ("D:/work/data",)), ("글 하나", "D:/work/data"), ("집합", {"D:/work/data"})):
            with self.subTest(local_paths=name):
                self.assertEqual(check(reply, local_paths=given).codes(), (qr.CODE_LOCAL_PATH,))
        spread = "문단: 회의는 zo 와 om 으로 나눠 적었어요"                  # 'zoom' 이 없는 글 — 글자 하나씩 읽으면 z·o·m 이 각각 금지 표현이 된다
        for name, verdict in (("인자 글 하나", check(spread, forbidden="zoom")), ("프로필 글 하나", check(spread, profile=types.SimpleNamespace(forbidden_phrases="zoom")))):
            with self.subTest(source=name):
                self.assertEqual(verdict.verdict, qr.VERDICT_PASS)
        self.assertEqual(details(check("문단: 이건 zoom 입니다", profile=types.SimpleNamespace(forbidden_phrases="zoom"))), ["forbidden-1"])

    def test_none_for_a_list_argument_means_no_items(self):
        reply = "문단: 자료는 D:/work/data/x.txt 에 있어요"
        for name in ("forbidden", "local_paths"):
            with self.subTest(argument=name):
                self.assertEqual(check(reply, **{name: None}), check(reply))
        self.assertEqual(check(reply, grounded_numbers=None), check(reply))
        self.assertEqual(check(reply, profile=types.SimpleNamespace(forbidden_phrases=None)), check(reply))

    def test_a_list_argument_that_is_neither_text_nor_a_list_is_the_callers_mistake(self):
        for name in ("forbidden", "local_paths", "grounded_numbers"):
            for bad in (5, 2.5, True, b"x", object()):
                with self.subTest(argument=name, value=repr(bad)):
                    with self.assertRaises(ValueError) as caught:
                        check("가", **{name: bad})
                    self.assertIn(name, str(caught.exception))
        with self.assertRaises(ValueError):
            check(None, local_paths=5)                                    # 답이 글이 아니어도 인자 실수는 먼저 가린다 — 답 내용에 따라 달라지지 않는다
        with self.assertRaises(ValueError):
            check("가" * 5_000_000, grounded_numbers=5)
        with self.assertRaises(ValueError):
            check("가", profile=types.SimpleNamespace(forbidden_phrases=5))


class BlockedBySecurityShapeTest(unittest.TestCase):
    def test_a_key_shape_is_one_exact_finding(self):
        reply = "문단: 키는 " + KEY + " 입니다"
        verdict = check(reply)
        self.assertEqual((verdict.verdict, verdict.codes(), len(verdict.findings)), (qr.VERDICT_BLOCK, (qr.CODE_SECRET,), 1))
        item = verdict.findings[0]
        self.assertEqual((item.detail, reply[item.start:item.end]), ("google_api_key", KEY))
        self.assertNotIn(qr.CODE_SECRET, check("문단: 키보드 배열은 쿼티 방식이에요").codes())

    def test_named_secrets_and_key_like_blobs(self):
        for reply, expected in (("문단: passwd: " + HUNTER, HUNTER), ("문단: 비밀번호: " + HUNTER, HUNTER), ("문단: password: " + HUNTER, HUNTER)):
            with self.subTest(reply=reply):
                verdict = check(reply)
                self.assertEqual(verdict.codes(), (qr.CODE_SECRET,))
                item = verdict.findings[0]
                self.assertEqual((item.detail, reply[item.start:item.end]), ("named", expected))
        blob = "문단: aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bD1fG3hJ5kL7 이 값"
        self.assertEqual((check(blob).codes(), details(check(blob))), ((qr.CODE_SECRET,), ["shape"]))

    def test_a_secret_in_the_middle_line_is_found_on_that_line(self):
        reply = "앞 줄입니다\n문단: 키는 " + KEY + " 입니다\n뒤 줄입니다"
        item = check(reply).findings[0]
        self.assertEqual((item.line, reply[item.start:item.end]), (2, KEY))

    def test_a_local_folder_path_is_blocked(self):
        reply = "문단: 파일은 " + WIN_PATH + " 에 있어요"
        verdict = check(reply)
        self.assertEqual((verdict.verdict, verdict.codes()), (qr.VERDICT_BLOCK, (qr.CODE_LOCAL_PATH,)))
        self.assertNotIn(qr.CODE_LOCAL_PATH, check("문단: C 드라이브는 쓰지 않아요").codes())

    def test_the_apps_own_folders_are_blocked_only_when_given(self):
        reply = "문단: 자료는 D:/work/data/x.txt 에 있어요"
        self.assertNotIn(qr.CODE_LOCAL_PATH, check(reply).codes())
        self.assertEqual(check(reply, local_paths=["D:/work/data"]).codes(), (qr.CODE_LOCAL_PATH,))
        self.assertNotIn(qr.CODE_LOCAL_PATH, check(reply, local_paths=["E:/other"]).codes())

    def test_a_path_on_a_middle_line_is_located_on_that_line(self):
        reply = "앞 줄\n문단: 파일은 " + WIN_PATH + " 에 있어요\n뒤 줄"
        item = check(reply).findings[0]
        self.assertEqual((item.code, item.line, reply[item.start:item.end]), (qr.CODE_LOCAL_PATH, 2, reply.split("\n")[1]))

    def test_many_lines_fall_back_to_the_whole_text_span(self):
        lines = ["문단: 고른 문장 %d 입니다" % number for number in range(reply_gate.MAX_LOCALIZE_LINES + 50)]
        lines[7] = "문단: 파일은 " + WIN_PATH + " 에 있어요"
        reply = "\n".join(lines)
        item = [found for found in check(reply, target_chars=20000).findings if found.code == qr.CODE_LOCAL_PATH][0]
        self.assertEqual((item.start, item.end), (0, len(reply)))

    def test_resident_and_card_number_shapes_are_blocked_and_near_misses_are_not(self):
        for reply in ("문단: 번호는 900101-1234567 입니다", "문단: 카드는 4111 1111 1111 1111 입니다"):
            with self.subTest(reply=reply):
                self.assertEqual(check(reply).codes(), (qr.CODE_PERSONAL_NUMBER,))
        for reply in ("문단: 번호는 901301-1234567 입니다", "문단: 카드는 4111 1111 1111 1112 입니다"):
            with self.subTest(reply=reply):
                self.assertNotIn(qr.CODE_PERSONAL_NUMBER, check(reply).codes())


class BlockedByTablesTest(unittest.TestCase):
    def test_every_leak_row_is_blocked_through_the_gate_and_the_neighbour_is_not(self):
        for number, hit, neighbour in LEAK_CASES:
            detail = "leak-%02d" % number
            with self.subTest(rule=number, text=hit):
                verdict = check(hit)
                self.assertEqual(verdict.verdict, qr.VERDICT_BLOCK)
                self.assertIn(detail, details(verdict, qr.CODE_AI_LEAK))
                self.assertNotIn(detail, details(check(neighbour)))

    def test_every_title_row_is_blocked_for_a_title_and_never_for_a_body(self):
        for number, hit, neighbour in TITLE_CASES:
            detail = "title-%02d" % number
            with self.subTest(rule=number, text=hit):
                verdict = check(hit, kind=qr.KIND_TITLE)
                self.assertEqual(verdict.verdict, qr.VERDICT_BLOCK)
                self.assertIn(detail, details(verdict, qr.CODE_TITLE_BAN))
                self.assertNotIn(detail, details(check(neighbour, kind=qr.KIND_TITLE)))
                self.assertNotIn(qr.CODE_TITLE_BAN, check(hit).codes())

    def test_a_title_candidate_is_judged_per_line(self):
        verdict = check("겨울철 습도 관리\n대박 습도 관리\n비밀번호 관리", kind=qr.KIND_TITLE)
        self.assertEqual([(item.code, item.detail, item.line) for item in verdict.findings], [(qr.CODE_TITLE_BAN, "title-04", 2)])

    def test_the_label_line_title_is_a_leak_but_the_subheading_label_is_not(self):
        self.assertIn("leak-12", details(check("제목: 겨울철 습도\n문단: 환기를 해요")))
        self.assertNotIn(qr.CODE_AI_LEAK, check("소제목: 겨울철 습도\n문단: 환기를 해요").codes())

    def test_user_forbidden_phrases_from_the_argument_and_from_the_profile(self):
        reply = "문단: 이건 Zoom 으로 하세요"
        for name, verdict in (("목록", check(reply, forbidden=["zoom"])), ("글", check(reply, forbidden="zoom")), ("프로필", check(reply, profile=profile(forbidden_phrases=("zoom",))))):
            with self.subTest(source=name):
                self.assertEqual((verdict.verdict, verdict.codes(), details(verdict)), (qr.VERDICT_BLOCK, (qr.CODE_FORBIDDEN,), ["forbidden-1"]))
        self.assertNotIn(qr.CODE_FORBIDDEN, check("문단: 이건 화상 회의로 하세요", forbidden=["zoom"]).codes())
        self.assertNotIn(qr.CODE_FORBIDDEN, check(reply).codes())

    def test_profile_and_argument_phrases_are_both_applied(self):
        both = check("문단: 환기 그리고 습도", profile=profile(forbidden_phrases=("환기",)), forbidden=["습도"])
        self.assertEqual(sorted(details(both)), ["forbidden-1", "forbidden-2"])

    def test_a_forbidden_phrase_is_also_blocked_in_a_title_next_to_the_title_table(self):
        verdict = check("대박 Zoom 사용법", kind=qr.KIND_TITLE, forbidden=["zoom"])
        self.assertEqual(sorted(details(verdict)), ["forbidden-1", "title-04"])
        self.assertEqual(sorted(verdict.codes()), sorted([qr.CODE_FORBIDDEN, qr.CODE_TITLE_BAN]))


class BlockedByClaimsTest(unittest.TestCase):
    def test_a_made_up_experience_is_blocked_on_its_sentence(self):
        reply = "앞 문장이에요. 문단: 직접 써 보니 정말 좋았어요."
        verdict = check(reply)
        self.assertEqual((verdict.verdict, verdict.codes(qr.VERDICT_BLOCK)), (qr.VERDICT_BLOCK, (qr.CODE_EXPERIENCE,)))
        for item in verdict.findings:
            self.assertIn("직접 써 보니", reply[item.start:item.end])
        self.assertNotIn(qr.CODE_EXPERIENCE, check("문단: 사용해 보세요. 창문을 열어 보세요.").codes())

    def test_a_sentence_the_user_wrote_is_not_blocked_but_only_when_the_experience_was_given(self):
        sentence = "직접 써 보니 정말 좋았어요."
        reply = "문단: " + sentence
        self.assertEqual(check(reply, experience_given=True, user_sentences=[sentence]).verdict, qr.VERDICT_PASS)
        self.assertEqual(check(reply, experience_given=True, user_sentences=sentence).verdict, qr.VERDICT_PASS)
        self.assertEqual(check(reply, experience_given=False, user_sentences=[sentence]).codes(), (qr.CODE_EXPERIENCE,))
        self.assertEqual(check(reply).codes(), (qr.CODE_EXPERIENCE,))
        self.assertEqual(check(reply, experience_given=True, user_sentences=["다른 문장이에요."]).codes(), (qr.CODE_EXPERIENCE,))

    def test_only_the_users_own_sentence_is_exempt_not_its_neighbours(self):
        sentence = "직접 써 보니 정말 좋았어요."
        reply = "문단: " + sentence + " 지난주에 제주도에 다녀왔습니다."
        verdict = check(reply, experience_given=True, user_sentences=[sentence])
        self.assertEqual(verdict.codes(qr.VERDICT_BLOCK), (qr.CODE_EXPERIENCE,))
        self.assertTrue(all("제주도" in reply[item.start:item.end] for item in verdict.of_level(qr.VERDICT_BLOCK)))

    def test_a_user_sentence_in_the_wrong_shape_is_the_callers_mistake(self):
        with self.assertRaises(AppError) as caught:
            check("문단: 가나다라", experience_given=True, user_sentences=5)
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        check("문단: 가나다라", experience_given=False, user_sentences=5)                  # 경험을 입력하지 않았으면 문장은 보지 않는다


class BlockedByShapeTest(unittest.TestCase):
    CASES = (
        ("broken", "문단: 깨진 글자 " + chr(0xFFFD) + " 가 있어요", chr(0xFFFD)),
        ("invisible", "문단: 보이지" + chr(0x200B) + "않는 글자", chr(0x200B)),
        ("control", "문단: 제어" + chr(7) + "문자", chr(7)),
        ("entity", "문단: 공백&nbsp;엔티티", "&nbsp;"),
        ("fence", "문단: 앞\n```\n코드\n```\n끝", "```"),
        ("placeholder", "문단: 이름은 {{name}} 입니다", "{{name}}"),
    )

    def test_each_broken_shape_is_blocked_at_its_exact_place(self):
        for kind, reply, piece in self.CASES:
            with self.subTest(kind=kind):
                verdict = check(reply)
                self.assertEqual(verdict.verdict, qr.VERDICT_BLOCK)
                shaped = [item for item in verdict.findings if item.code == qr.CODE_BROKEN_SHAPE]
                self.assertTrue(shaped)
                for item in shaped:
                    self.assertEqual((item.detail, reply[item.start:item.end]), (kind, piece))
                    self.assertEqual(item.label, qr.SHAPE_LABELS[kind])

    def test_a_lone_surrogate_is_a_broken_shape_not_a_crash(self):
        verdict = check("문단: 가\ud800나")
        self.assertEqual((verdict.verdict, verdict.codes()), (qr.VERDICT_BLOCK, (qr.CODE_BROKEN_SHAPE,)))

    def test_the_fence_is_also_an_ai_leak_row_at_each_fence_line(self):
        verdict = check(self.CASES[4][1])
        self.assertEqual([(item.detail, item.line) for item in verdict.findings if item.code == qr.CODE_AI_LEAK], [("leak-09", 2), ("leak-09", 4)])


class BlockedByNumbersTest(unittest.TestCase):
    def test_the_number_gate_is_off_unless_numbers_are_given(self):
        self.assertNotIn(qr.CODE_UNGROUNDED_NUMBER, check("하루 10분만 환기해요.").codes())
        self.assertNotIn(qr.CODE_UNGROUNDED_NUMBER, check("하루 10분만 환기해요.", grounded_numbers=None).codes())

    def test_a_number_the_request_did_not_have_is_blocked_at_its_place(self):
        reply = "하루 10분만 환기해요."
        verdict = check(reply, grounded_numbers=[5])
        self.assertEqual((verdict.verdict, verdict.codes()), (qr.VERDICT_BLOCK, (qr.CODE_UNGROUNDED_NUMBER,)))
        item = verdict.findings[0]
        self.assertEqual(reply[item.start:item.end], "10")
        self.assertEqual(check(reply, grounded_numbers=[10]).verdict, qr.VERDICT_PASS)

    def test_grounded_numbers_may_be_numbers_texts_a_set_or_a_source_text(self):
        reply = "하루 1,000개를 3번 나눠요."
        for given in ([1000, 3], ["1,000", "3"], ("1000", 3), frozenset({"1000", "3"}), "재료에는 1,000 과 3 이 있었어요"):
            with self.subTest(given=repr(given)):
                self.assertNotIn(qr.CODE_UNGROUNDED_NUMBER, check(reply, grounded_numbers=given).codes())
        self.assertEqual(sorted(reply[item.start:item.end] for item in check(reply, grounded_numbers=[3]).findings if item.code == qr.CODE_UNGROUNDED_NUMBER), ["1,000"])

    def test_an_empty_list_is_not_none_so_any_number_is_ungrounded(self):
        self.assertEqual(check("방이 2개 있어요", grounded_numbers=[]).codes(qr.VERDICT_BLOCK), (qr.CODE_UNGROUNDED_NUMBER,))

    def test_list_numbers_at_the_line_start_are_not_counted(self):
        self.assertEqual(check("1. 첫째\n2. 둘째", grounded_numbers=[]).verdict, qr.VERDICT_PASS)

    def test_full_width_and_leading_zero_numbers_are_the_same_number(self):
        self.assertNotIn(qr.CODE_UNGROUNDED_NUMBER, check("하루 １０분만 환기해요.", grounded_numbers=[10]).codes())
        self.assertNotIn(qr.CODE_UNGROUNDED_NUMBER, check("하루 010분만 환기해요.", grounded_numbers=[10]).codes())

    def test_a_giant_digit_run_does_not_raise(self):
        verdict = check("9" * 5000, grounded_numbers=[1])
        self.assertIn(qr.CODE_UNGROUNDED_NUMBER, verdict.codes())


class ReviewTest(unittest.TestCase):
    def test_price_date_time_and_stat_need_a_second_look_but_do_not_block(self):
        for reply, detail, short in (("가격은 12,000원입니다.", "price", "가격"), ("2026년 3월에 출시됩니다.", "date", "날짜"), ("오후 3시에 시작해요.", "time", "시각"), ("전체 인구의 약 30%가 해당돼요.", "stat", "통계")):
            with self.subTest(detail=detail):
                verdict = check("문단: " + reply)
                self.assertEqual((verdict.verdict, verdict.label, verdict.blocked, verdict.needs_review), (qr.VERDICT_REVIEW, "확인 권장", False, True))
                (item,) = verdict.findings
                self.assertEqual((item.code, item.level, item.detail, item.short), (qr.CODE_FACT_CHECK, qr.VERDICT_REVIEW, detail, short))
                self.assertIn(reply, ("문단: " + reply)[item.start:item.end])

    def test_repeats_need_a_second_look(self):
        for reply, detail in (("정말 정말 정말 좋아요.", "dup_word"), ("같은 문장이 두 번 나옵니다. 같은 문장이 두 번 나옵니다.", "dup_sentence"),
                              ("문단: 같은 문장이 두 번 나옵니다. 같은 문장이 두 번 나옵니다.", "dup_sentence"), ("문단: 같은 문장이 두 번 나옵니다.\n문단: 같은 문장이 두 번 나옵니다.", "dup_sentence")):
            with self.subTest(reply=reply):
                verdict = check(reply)
                self.assertEqual((verdict.verdict, verdict.codes()), (qr.VERDICT_REVIEW, (qr.CODE_REPEAT,)))
                self.assertEqual(set(details(verdict)), {detail})
        self.assertEqual(check("정말 정말 좋아요.").verdict, qr.VERDICT_PASS)

    def test_a_long_paragraph_is_a_structure_review_measured_without_its_label(self):
        limit = qr.profile_value(None, "paragraph_max_chars")
        self.assertEqual(check("문단: " + "가" * limit).verdict, qr.VERDICT_PASS)
        verdict = check("문단: " + "가" * (limit + 1))
        self.assertEqual((verdict.verdict, verdict.codes(), details(verdict)), (qr.VERDICT_REVIEW, (qr.CODE_STRUCTURE,), ["paragraph_long"]))
        self.assertEqual(check("가" * (limit + 1)).codes(), (qr.CODE_STRUCTURE,))                 # 표지가 없는 줄도 문단이다
        self.assertEqual(check("가" * limit).verdict, qr.VERDICT_PASS)

    def test_subheadings_and_list_items_are_not_paragraphs(self):
        limit = qr.profile_value(None, "paragraph_max_chars")
        self.assertEqual(check("목록: " + "가" * (limit * 2)).verdict, qr.VERDICT_PASS)
        self.assertEqual(check("소제목: " + "가" * (limit * 2)).verdict, qr.VERDICT_PASS)

    def test_the_paragraph_limit_comes_from_the_profile(self):
        reply = "문단: " + "가" * 41
        self.assertEqual(check(reply, profile=profile(paragraph_max_chars=40)).codes(), (qr.CODE_STRUCTURE,))
        self.assertEqual(check(reply, profile=profile(paragraph_max_chars=41)).verdict, qr.VERDICT_PASS)
        self.assertEqual(check(reply).verdict, qr.VERDICT_PASS)

    def test_the_structure_finding_covers_the_paragraph_line(self):
        reply = "소제목: 환기\n문단: " + "가" * 200 + "\n문단: 짧아요"
        item = check(reply).findings[0]
        self.assertEqual((item.line, reply[item.start:item.end]), (2, reply.split("\n")[1]))

    def test_a_long_title_is_a_review_not_a_block(self):
        limit = qr.profile_value(None, "max_title_chars")
        self.assertEqual(check("가" * limit, kind=qr.KIND_TITLE).verdict, qr.VERDICT_PASS)
        verdict = check("가" * (limit + 1), kind=qr.KIND_TITLE)
        self.assertEqual((verdict.verdict, verdict.codes(), details(verdict)), (qr.VERDICT_REVIEW, (qr.CODE_TITLE_LENGTH,), ["title_long"]))
        self.assertEqual(check("가" * 21, kind=qr.KIND_TITLE, profile=profile(max_title_chars=20)).codes(), (qr.CODE_TITLE_LENGTH,))
        self.assertEqual(check("가" * 21, kind=qr.KIND_BODY).verdict, qr.VERDICT_PASS)


class VerdictRuleTest(unittest.TestCase):
    def test_a_block_beats_a_review_and_findings_list_blocks_first(self):
        reply = "문단: 가격은 12,000원입니다.\n문단: 죄송합니다."
        verdict = check(reply)
        self.assertEqual(verdict.verdict, qr.VERDICT_BLOCK)
        self.assertEqual(verdict.codes(qr.VERDICT_BLOCK), (qr.CODE_AI_LEAK,))
        self.assertEqual(verdict.codes(qr.VERDICT_REVIEW), (qr.CODE_FACT_CHECK,))
        self.assertEqual([item.level for item in verdict.findings], [qr.VERDICT_BLOCK, qr.VERDICT_REVIEW])

    def test_findings_are_in_position_order_within_a_level(self):
        reply = "문단: 죄송합니다.\n문단: 안녕하세요\n**굵게**"
        starts = [item.start for item in check(reply).findings]
        self.assertEqual(starts, sorted(starts))
        self.assertGreaterEqual(len(starts), 2)

    def test_no_finding_is_listed_twice(self):
        verdict = check("문단: 죄송합니다. 죄송합니다. 죄송합니다.")
        self.assertEqual(len(verdict.findings), len(set(verdict.findings)))
        self.assertEqual(sum(1 for item in verdict.findings if item.detail == "leak-05"), 1)

    def test_many_findings_are_cut_but_the_verdict_is_still_decided(self):
        reply = "\n".join("문단: 죄송합니다 %d" % number for number in range(qr.MAX_FINDINGS + 30))
        verdict = check(reply, target_chars=20000)
        self.assertEqual((verdict.verdict, len(verdict.findings), verdict.truncated), (qr.VERDICT_BLOCK, qr.MAX_FINDINGS, True))


class EdgeTest(unittest.TestCase):
    def leaks(self, reply):
        return [(item.detail, item.line, item.edge) for item in check(reply).findings if item.code == qr.CODE_AI_LEAK]

    def test_a_leading_preamble_and_a_trailing_greeting_are_head_and_tail(self):
        reply = "물론이죠! 요청하신 글입니다.\n문단: 환기는 중요해요.\n도움이 되셨길 바랍니다. 죄송합니다."
        found = self.leaks(reply)
        self.assertEqual({(line, edge) for _, line, edge in found}, {(1, "head"), (3, "tail")})
        self.assertIn(("leak-08", 1, "head"), found)
        self.assertIn(("leak-06", 1, "head"), found)
        self.assertIn(("leak-05", 3, "tail"), found)

    def test_a_leak_in_a_middle_line_is_body(self):
        self.assertEqual(self.leaks("문단: 첫 줄이에요\n죄송합니다\n문단: 끝 줄이에요"), [("leak-05", 2, "body")])

    def test_a_one_line_reply_is_body_not_head(self):
        self.assertEqual(self.leaks("죄송합니다"), [("leak-05", 1, "body")])

    def test_blank_and_invisible_lines_around_the_text_do_not_move_the_edges(self):
        found = self.leaks("\n\u200b\n죄송합니다\n문단: 본문이에요\n죄송합니다\n \n")
        self.assertEqual([(line, edge) for _, line, edge in found], [(3, "head"), (5, "tail")])

    def test_the_documented_strip_and_recheck_passes_when_only_the_edges_leak(self):
        reply = "물론이죠! 요청하신 글입니다.\n문단: 환기는 중요해요.\n도움이 되셨길 바랍니다. 죄송합니다."
        verdict = check(reply)
        self.assertEqual({item.edge for item in verdict.findings if item.code == qr.CODE_AI_LEAK}, {"head", "tail"})
        drop = {item.line - 1 for item in verdict.findings if item.code == qr.CODE_AI_LEAK and item.edge in ("head", "tail")}
        kept = "\n".join(line for index, line in enumerate(reply.split("\n")) if index not in drop)
        self.assertEqual(check(kept).verdict, qr.VERDICT_PASS)

    def test_a_leak_in_the_body_stays_blocked_after_stripping_the_edges(self):
        reply = "물론이죠!\n문단: 환기는 중요해요.\n**굵게** 쓰지 마세요\n문단: 끝이에요\n죄송합니다."
        verdict = check(reply)
        drop = {item.line - 1 for item in verdict.findings if item.code == qr.CODE_AI_LEAK and item.edge in ("head", "tail")}
        kept = "\n".join(line for index, line in enumerate(reply.split("\n")) if index not in drop)
        again = check(kept)
        self.assertEqual((again.verdict, [item.edge for item in again.findings]), (qr.VERDICT_BLOCK, ["body"]))

    def test_only_leak_findings_carry_an_edge(self):
        verdict = check("물론이죠!\n문단: 직접 써 보니 좋았어요. 가격은 12,000원입니다.\n죄송합니다.")
        self.assertGreaterEqual(len(verdict.findings), 3)
        for item in verdict.findings:
            self.assertEqual(bool(item.edge), item.code == qr.CODE_AI_LEAK)


class PositionTest(unittest.TestCase):
    CORPUS = (
        "물론이죠! 요청하신 글입니다.\n문단: 환기는 중요해요.\n죄송합니다.",
        "문단: 키는 " + KEY + " 입니다\n문단: 가격은 12,000원입니다.",
        "앞 줄\n문단: 파일은 " + WIN_PATH + " 에 있어요\n문단: 직접 써 보니 좋았어요.",
        "문단: 번호는 900101-1234567 입니다\n문단: 정말 정말 정말 좋아요.",
        "문단: 이건 Zoom 으로\n문단: 같은 말이에요. 같은 말이에요.",
        "소제목: 가\n```\n코드\n```\n문단: 이름은 {{name}} 입니다",
        "제목: 안녕\n내용: 본문\n# 헤딩\n**굵게** 텍스트",
        "문단: " + "가나다 " * 80,
        "문단: 깨진 " + chr(0xFFFD) + " 글자\n문단: 보이지" + chr(0x200B) + "않아요",
        "문단: 하루 3번 환기해요\n1. 첫째\n문단: 2026년 3월에",
    )

    def test_every_position_is_inside_the_reply_and_its_line_is_right(self):
        for reply in self.CORPUS:
            verdict = check(reply, forbidden=["zoom"], grounded_numbers=[10], target_chars=2000)
            self.assertTrue(verdict.findings, reply)
            for item in verdict.findings:
                with self.subTest(reply=reply[:20], code=item.code, detail=item.detail):
                    self.assertTrue(0 <= item.start <= item.end <= len(reply))
                    self.assertEqual(item.line, reply.count("\n", 0, item.start) + 1)

    def test_the_result_never_carries_the_checked_text(self):
        secrets = (KEY, WIN_PATH, "900101-1234567", HUNTER, "제로플럭스")
        reply = "문단: 키 " + KEY + " 경로 " + WIN_PATH + " 번호 900101-1234567 문단: passwd: " + HUNTER + " 그리고 제로플럭스"
        verdict = check(reply, forbidden=["제로플럭스"])
        self.assertEqual(set(verdict.codes()), {qr.CODE_SECRET, qr.CODE_LOCAL_PATH, qr.CODE_PERSONAL_NUMBER, qr.CODE_FORBIDDEN})
        shown = json.dumps(verdict.to_dict(), ensure_ascii=False) + repr(verdict)
        for secret in secrets:
            with self.subTest(secret=secret[:6]):
                self.assertNotIn(secret, shown)


class ContractTest(unittest.TestCase):
    def test_the_call_shape_is_the_documented_one(self):
        params = inspect.signature(check).parameters
        self.assertEqual(list(params), ["reply", "kind", "profile", "forbidden", "experience_given", "user_sentences", "local_paths", "grounded_numbers", "target_chars"])
        self.assertEqual(params["reply"].kind, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        for name in list(params)[1:]:
            self.assertEqual(params[name].kind, inspect.Parameter.KEYWORD_ONLY, name)
        defaults = {name: item.default for name, item in params.items() if name != "reply"}
        self.assertEqual(defaults, {"kind": qr.KIND_BODY, "profile": None, "forbidden": (), "experience_given": False, "user_sentences": (), "local_paths": (), "grounded_numbers": None, "target_chars": None})
        with self.assertRaises(TypeError):
            check("가", qr.KIND_BODY)

    def test_the_contract_text_names_every_argument_and_every_verdict(self):
        text = reply_gate.__doc__
        for name in ("reply", "kind", "profile", "forbidden", "experience_given", "user_sentences", "local_paths", "grounded_numbers", "target_chars", "ReplyVerdict", "통과", "막힘", "확인 권장", "edge"):
            with self.subTest(name=name):
                self.assertIn(name, text)

    def test_it_returns_a_verdict_object_and_the_same_one_every_time(self):
        for reply in CLEAN_REPLIES + PositionTest.CORPUS:
            first, second = check(reply), check(reply)
            self.assertIsInstance(first, qr.ReplyVerdict)
            self.assertEqual(first, second)
            self.assertIsInstance(first.findings, tuple)

    def test_odd_inputs_never_raise(self):
        for reply in ("\x00", "\ud800", "\u202e가나다", "\ufeff", "가" * 11999 + "\n", "👨‍👩‍👧 " * 500, "́" * 3000, "\r\n\r\n본문\r\n", "a" * 12000, ".", "!!!!!!", "문단:", "문단: ", "소제목:\n목록:", "{{", "&", "`" * 7):
            for kind in (qr.KIND_BODY, qr.KIND_TITLE):
                with self.subTest(reply=reply[:10].encode("unicode_escape"), kind=kind):
                    self.assertIsInstance(check(reply, kind=kind), qr.ReplyVerdict)

    def test_the_gate_writes_and_connects_nothing(self):
        source = (ROOT / "src" / "chanceblog_desktop" / "service" / "reply_gate.py").read_text(encoding="utf-8")
        for needle in ("open(", ".write", "subprocess", "socket", "urllib", "os.environ", "import time", "random", "requests"):
            with self.subTest(needle=needle):
                self.assertNotIn(needle, source)


if __name__ == "__main__":
    unittest.main()
