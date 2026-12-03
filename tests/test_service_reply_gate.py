"""AI-4 관문 강화 — `service/reply_gate.check_ai_reply`(AI 가 준 답 검사 묶음)의 시험: 통과·막힘·확인 권장의 경계, 이유 코드, 위치, 앞 서문·뒤 인사, 계약.

지키는 것:
  1) 깨끗한 답은 통과한다. 이유 코드마다 '걸리는 입력'은 그 코드로 막히고(확인 권장은 확인 권장으로) 이웃한 입력은 그 코드가 없다.
  2) 판정 규칙 — 막힘이 하나라도 있으면 막힘, 막힘 없이 확인 권장이 있으면 확인 권장, 둘 다 없으면 통과. 걸림은 막힘 먼저·위치 순.
  3) 표 16줄·14줄은 묶음 함수를 지나도 줄마다 걸린다(AI 흘림은 본문 어디서나, 제목 금칙은 제목 종류에서만).
  4) 위치 — 걸린 곳을 원문 줄·문장·정확한 구간으로 알리고 걸린 글 자체는 결과에 담지 않는다.
  5) AI 흘림의 `edge` — 맨 앞 서문(head)·맨 끝 인사(tail)는 그 줄만 지우고 다시 검사하면 통과하고, 본문 속 흘림(body)은 반려한다. **맞춤이 여러 줄에 걸친 흘림은 한 줄만 지워서는 조각이 남으므로 body 다**
     (독립 검증이 낸 사례 아홉 + 규칙 13, 같은 줄의 한 줄 맞춤에 가려진 경우, 한 줄 맞춤은 그대로 head·tail 인 대조, 성질 시험: head·tail 뿐이면 지우고 다시 검사해 AI 흘림이 남지 않는다).
  6) 계약 — 부르는 모양(키워드 전용 인자)·같은 입력이면 같은 결과·예외를 내지 않음(부르는 쪽의 실수만 예외)·읽을 수 있는 길이를 넘으면 읽지 않음·사용자 문장 예외.
  7) 경계·보조 갈래 — 줄 구간을 줄마다 찾는 400줄 경계·금지 표현 200개 경계와 60자 길이 상한·이름 속에 보이지 않는 글자가 낀 비밀·전각 쌍점 표지·제목 길이는 앞뒤 공백을 빼고·제목의 사진 자리표시·금지 표현 번호 차례.
  8) 윈도 줄바꿈(`\\r\\n`)·그 밖의 줄 나누기 글자(`\\x0b`·`\\x0c`·`\\x85`·U+2028 …)에서도 같은 걸림·줄 번호는 `\\n` 만 센다 · 제목 후보는 줄마다 따로 · 문서 문장(안내·예외 목록·가져오기·허용 목록 사실)이 코드와 어긋나지 않는다.
"""
import collections
import inspect
import json
import random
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

    def test_a_profile_length_attribute_that_is_not_a_number_is_a_type_error_that_does_not_show_the_value(self):
        # 계약 글이 적은 예외 — 프로필이 검증을 거친 값이라 평소에는 나지 않는다. 그 속성을 읽는 종류에서만 나고(본문 `max_chars`·`paragraph_max_chars`, 제목 `max_title_chars`) 메시지에 값이 들지 않는다
        for attr, kind in (("max_chars", qr.KIND_BODY), ("paragraph_max_chars", qr.KIND_BODY), ("max_title_chars", qr.KIND_TITLE)):
            with self.subTest(attr=attr, kind=kind):
                with self.assertRaises(TypeError) as caught:
                    check("가나다라 마바사.", kind=kind, profile=types.SimpleNamespace(**{attr: "비밀값abc"}))
                self.assertNotIn("비밀값abc", str(caught.exception))
        for attr, kind in (("max_chars", qr.KIND_TITLE), ("paragraph_max_chars", qr.KIND_TITLE), ("max_title_chars", qr.KIND_BODY)):
            with self.subTest(attr=attr, kind=kind, read=False):
                self.assertEqual(check("가나다라 마바사.", kind=kind, profile=types.SimpleNamespace(**{attr: "비밀값abc"})).verdict, qr.VERDICT_PASS)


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

    def test_the_line_by_line_localizing_stops_after_exactly_400_lines(self):
        limit = reply_gate.MAX_LOCALIZE_LINES
        self.assertEqual(limit, 400)
        for code, tail in ((qr.CODE_LOCAL_PATH, "문단: 파일은 " + WIN_PATH + " 에 있어요"), (qr.CODE_PERSONAL_NUMBER, "문단: 번호는 900101-1234567 입니다")):
            for count in (limit, limit + 1):
                reply = "\n".join(["문단: 고른 문장 %d 입니다" % number for number in range(count - 1)] + [tail])
                with self.subTest(code=code, lines=count):
                    item = [found for found in check(reply, target_chars=20000).findings if found.code == code][0]
                    expected = (len(reply) - len(tail), len(reply)) if count == limit else (0, len(reply))        # 400줄까지는 그 줄 구간, 401줄부터는 글 전체 구간
                    self.assertEqual((item.start, item.end), expected)

    def test_a_named_secret_split_by_an_invisible_character_is_still_a_secret(self):
        # 이름 속에 보이지 않는 글자를 끼우면(`pass␀word: 값`) 첫 검사는 놓치고 글자를 걷은 뒤의 재검사만 잡는다 — 이 글자들(약 13만 종 가운데 대표 셋)은 글 모양 점검도 못 잡는다
        for code in (0x0600, 0x17B4, 0x2800):
            reply = "pass" + chr(code) + "word: " + HUNTER
            with self.subTest(character="U+%04X" % code):
                verdict = check(reply)
                self.assertEqual(verdict.verdict, qr.VERDICT_BLOCK)
                self.assertIn((qr.CODE_SECRET, "named"), [(item.code, item.detail) for item in verdict.findings])
                self.assertEqual(verdict.findings[0].line, 1)

    def test_a_named_secret_split_by_a_zero_width_space_is_a_secret_and_a_broken_shape(self):
        verdict = check("pass" + chr(0x200B) + "word: " + HUNTER)
        self.assertEqual({(item.code, item.detail) for item in verdict.findings}, {(qr.CODE_SECRET, "named"), (qr.CODE_BROKEN_SHAPE, "invisible")})
        self.assertEqual(verdict.verdict, qr.VERDICT_BLOCK)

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

    def test_a_phrase_split_over_two_title_candidates_passes_as_a_title(self):
        # 후보는 한 줄이 하나다 — 서로 다른 두 줄에 걸친 짝은 금칙이 아니다(글 전체에 한 번 걸면 `\s*` 가 줄바꿈을 삼켜 막힌다)
        for text in ("이것만\n알면", "모르면\n손해", "1\n위", "top\n3", "아직도\n이렇게", "당신만\n모르는", "절대\n안 돼"):
            with self.subTest(text=text):
                verdict = check(text, kind=qr.KIND_TITLE)
                self.assertEqual((verdict.verdict, verdict.findings), (qr.VERDICT_PASS, ()))
        self.assertEqual([(item.detail, item.line) for item in check("이것만\n알면\n대박", kind=qr.KIND_TITLE).findings], [("title-04", 3)])

    def test_only_the_first_200_forbidden_phrases_are_used(self):
        phrases = ["금지어%03d" % index for index in range(250)]                  # 모두 같은 길이라 서로의 앞부분이 되지 않는다
        for index in (0, 150, 199):
            with self.subTest(index=index):
                self.assertEqual(details(check("문단: 오늘은 금지어%03d 를 씁니다" % index, forbidden=phrases)), ["forbidden-%d" % (index + 1)])
        for index in (200, 201, 249):
            with self.subTest(index=index):
                self.assertNotIn(qr.CODE_FORBIDDEN, check("문단: 오늘은 금지어%03d 를 씁니다" % index, forbidden=phrases).codes())

    def test_forbidden_phrases_are_numbered_profile_first_then_the_argument(self):
        both = dict(profile=profile(forbidden_phrases=("프로필금지",)), forbidden=["인자금지"])
        self.assertEqual(details(check("문단: 인자금지 만 있어요", **both)), ["forbidden-2"])               # 번호가 어느 표현인지 믿을 수 있다
        self.assertEqual(details(check("문단: 프로필금지 만 있어요", **both)), ["forbidden-1"])
        self.assertEqual(sorted(details(check("문단: 프로필금지 와 인자금지 가 같이 있어요", **both))), ["forbidden-1", "forbidden-2"])
        self.assertEqual(details(check("인자금지 만", kind=qr.KIND_TITLE, **both)), ["forbidden-2"])
        self.assertEqual(sorted(details(check("인자금지 프로필금지", kind=qr.KIND_TITLE, **both))), ["forbidden-1", "forbidden-2"])

    def test_user_phrases_are_merged_into_a_title_check_in_other_shapes_too(self):
        # 제목 종류에서 사용자 금지 표현을 합치는 일이 꺼지면 아래가 모두 통과한다(대소문자·전각 섞기, 프로필 표현과 인자 표현 동시)
        both = check("ＺＯＯＭ 활용과 Slack 정리", kind=qr.KIND_TITLE, profile=profile(forbidden_phrases=("zoom",)), forbidden=["SLACK"])
        self.assertEqual((both.verdict, both.codes(), sorted(details(both))), (qr.VERDICT_BLOCK, (qr.CODE_FORBIDDEN,), ["forbidden-1", "forbidden-2"]))
        self.assertEqual(details(check("ＺＯＯＭ 활용", kind=qr.KIND_TITLE, profile=profile(forbidden_phrases=("zoom",)))), ["forbidden-1"])
        self.assertEqual(sorted(details(check("slack 정리 대박", kind=qr.KIND_TITLE, forbidden=["SLACK"]))), ["forbidden-1", "title-04"])
        self.assertEqual(check("슬랙 정리", kind=qr.KIND_TITLE, profile=profile(forbidden_phrases=("zoom",)), forbidden=["SLACK"]).verdict, qr.VERDICT_PASS)

    def test_a_forbidden_phrase_over_the_length_cap_is_ignored_but_one_at_the_cap_still_blocks(self):
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        exact, over = "나" * limit, "나" * (limit + 1)
        reply = "문단: 앞 문장이에요 " + over + " 뒤 문장이에요"
        for name, verdict in (("인자", check(reply, forbidden=[over])), ("프로필 모양 객체", check(reply, profile=types.SimpleNamespace(forbidden_phrases=(over,))))):      # 진짜 프로필은 61자를 처음부터 거절한다
            with self.subTest(over=name):
                self.assertNotIn(qr.CODE_FORBIDDEN, verdict.codes())
        with self.assertRaises(AppError):
            profile(forbidden_phrases=(over,))
        for name, verdict in (("인자", check(reply, forbidden=[exact])), ("프로필", check(reply, profile=profile(forbidden_phrases=(exact,))))):
            with self.subTest(exact=name):                                                   # 프로필이 받는 길이(`MAX_PHRASE`)까지는 판정이 그대로다
                self.assertEqual(details(verdict, qr.CODE_FORBIDDEN), ["forbidden-1"])

    def test_a_profile_phrase_that_grows_past_the_cap_after_normalizing_is_ignored_as_documented(self):
        # 문서(D-1116·`accepted_phrases` 설명·상수 주석)에 적은 대로 — 원문이 프로필이 받는 60자 안이어도 `…`·`㈜`·`ﬁ`·`㎏` 처럼 NFKC 로 둘 이상의 글자가 되는 글자가 하나라도 들어 정규화 뒤 60자를 넘으면 상한에서 버려져 걸지 않는다(세 글자가 되는 `…`·`㈜` 는 아래, 두 글자가 되는 `ﬁ`·`㎏` 은 다음 시험)
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        grows = ("a" * (limit - 1) + "…", "a" * (limit - 2) + "…", "a" * (limit - 1) + "㈜", "…" * (limit // 3 + 1))     # 원문 60·59·60·21자 — 정규화 뒤 62·61·62·63자
        fits = ("a" * (limit - 3) + "…", "…" * (limit // 3), "a" * limit)                                                  # 원문 58·20·60자 — 정규화 뒤 60자
        for phrase in grows:
            with self.subTest(grows=phrase):
                self.assertEqual(profile(forbidden_phrases=(phrase,)).forbidden_phrases, (phrase,))                          # 진짜 프로필은 받는다(원문은 상한 안)
                grown = check("문단: 앞 문장이에요 " + phrase + " 뒤 문장이에요", profile=profile(forbidden_phrases=(phrase,)))
                self.assertNotIn(qr.CODE_FORBIDDEN, grown.codes())
        for phrase in fits:
            with self.subTest(fits=phrase):                                                                                  # 정규화 뒤 60자까지는 그대로 건다
                fitted = check("문단: 앞 문장이에요 " + phrase + " 뒤 문장이에요", profile=profile(forbidden_phrases=(phrase,)))
                self.assertEqual(details(fitted, qr.CODE_FORBIDDEN), ["forbidden-1"])

    def test_a_profile_phrase_with_a_two_letter_character_is_ignored_at_raw_sixty_and_used_at_raw_fifty_nine_as_documented(self):
        # 문서에 적은 `ﬁ`·`㎏`(NFKC 로 `fi`·`kg` 두 글자) 몫 — 원문 60자에 하나만 있어도 61자라 버려지고 59자까지는 쓰인다
        limit = qr.MAX_FORBIDDEN_PHRASE_CHARS
        for char in ("ﬁ", "㎏"):
            over, fits = "a" * (limit - 1) + char, "a" * (limit - 2) + char                                                  # 원문 60자 → 정규화 뒤 61자 · 원문 59자 → 정규화 뒤 60자
            with self.subTest(char=char):
                self.assertEqual((len(qr.normalize_for_rules(char)), len(over), len(qr.normalize_for_rules(over)), len(fits), len(qr.normalize_for_rules(fits))), (2, limit, limit + 1, limit - 1, limit))
                self.assertEqual(profile(forbidden_phrases=(over,)).forbidden_phrases, (over,))                              # 진짜 프로필은 받는다(원문은 상한 안)
                ignored = check("문단: 앞 문장이에요 " + over + " 뒤 문장이에요", profile=profile(forbidden_phrases=(over,)))
                self.assertNotIn(qr.CODE_FORBIDDEN, ignored.codes())
                used = check("문단: 앞 문장이에요 " + fits + " 뒤 문장이에요", profile=profile(forbidden_phrases=(fits,)))
                self.assertEqual(details(used, qr.CODE_FORBIDDEN), ["forbidden-1"])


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

    def test_a_full_width_colon_label_is_taken_off_before_the_users_sentence_is_compared(self):
        sentence = "직접 써 보니 정말 좋았어요."
        reply = "문단：" + sentence                                                   # 전각 쌍점 표지 — 떼지 않으면 사용자 문장과 다른 문장으로 보인다
        self.assertEqual(check(reply, experience_given=True, user_sentences=[sentence]).verdict, qr.VERDICT_PASS)
        self.assertEqual(check(reply).codes(), (qr.CODE_EXPERIENCE,))
        self.assertEqual(check("소제목： 환기하는 방법\n문단： 환기는 창문을 열어 주면 좋아요.\n목록： 아침에 창문 열기").verdict, qr.VERDICT_PASS)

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

    def test_a_photo_placeholder_in_a_title_is_blocked_but_the_body_may_keep_it(self):
        verdict = check("{{사진 1}} 환기", kind=qr.KIND_TITLE)
        self.assertEqual((verdict.verdict, [(item.code, item.detail) for item in verdict.findings]), (qr.VERDICT_BLOCK, [(qr.CODE_BROKEN_SHAPE, "placeholder")]))
        self.assertEqual(check("{{사진1}}", kind=qr.KIND_TITLE).codes(), (qr.CODE_BROKEN_SHAPE,))
        self.assertEqual(check("{{사진 1}} 환기").verdict, qr.VERDICT_PASS)                 # 본문 칸은 사진 자리표시를 허용한다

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

    def test_the_title_length_is_counted_without_the_outer_spaces(self):
        limit = qr.profile_value(None, "max_title_chars")
        for title in ("가" * 30 + " " * 40, " " * 40 + "가" * 30, "가" * limit + " " * 40, " " * 40 + "가" * limit):
            with self.subTest(title=repr(title)):
                self.assertEqual(check(title, kind=qr.KIND_TITLE).verdict, qr.VERDICT_PASS)
        self.assertEqual(check(" " * 40 + "가" * (limit + 1), kind=qr.KIND_TITLE).codes(), (qr.CODE_TITLE_LENGTH,))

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

    def test_two_findings_at_the_same_place_are_listed_by_code_letters(self):
        reply = "문단: 파일은 " + WIN_PATH + " 에 있어요 죄송합니다"                    # 폴더 경로와 AI 흘림이 같은 줄 구간 — 만들어지는 차례(경로가 먼저)가 아니라 코드 글자 순이다
        found = [(item.code, item.detail, item.start, item.end) for item in check(reply).findings]
        self.assertEqual([(code, detail) for code, detail, _, _ in found], [(qr.CODE_AI_LEAK, "leak-05"), (qr.CODE_LOCAL_PATH, "path")])
        self.assertEqual(found[0][2:], found[1][2:])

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

    BODY = "겨울철에는 실내 습도가 낮아지기 쉬워요.\n습도계로 확인해 보세요."
    # 맞춤이 두 줄에 걸친 흘림 — 첫 줄만 지우면 남는 조각이 통과한다(독립 검증이 낸 머리 아홉 사례 + 규칙 13). 줄마다 (세부, 글)
    SPANNING = (
        ("leak-01", "저는\nAI 입니다."), ("leak-02", "AI 로서\n저는 도와드릴 수 없어요."), ("leak-06", "요청하신\n글입니다."), ("leak-07", "다음은\n블로그 글 초안입니다."),
        ("leak-07", "다음은 블로그\n글입니다."), ("leak-08", "네,\n알겠습니다!"), ("leak-11", "[대상\n독자]를 위한 글이에요."), ("leak-12", "제목\n: 오늘의 습도"),
        ("leak-16", "#\n오늘의 습도"), ("leak-13", "todo\n:"),
    )
    # 같은 규칙이 한 줄 안에서 맞는 대조 — 그대로 head·tail 이다
    ONE_LINE = (
        ("leak-01", "저는 AI 입니다."), ("leak-02", "AI 로서 저는 도와드릴 수 없어요."), ("leak-06", "요청하신 글입니다."), ("leak-07", "다음은 블로그 글 초안입니다."), ("leak-08", "네, 알겠습니다!"),
        ("leak-11", "[대상 독자]를 위한 글이에요."), ("leak-12", "제목: 오늘의 습도"), ("leak-13", "todo: 채우기"), ("leak-16", "# 오늘의 습도"),
    )

    def test_a_leak_that_spans_two_lines_is_body_not_head(self):
        for detail, head in self.SPANNING:
            with self.subTest(detail=detail, head=head):
                self.assertEqual(self.leaks(head + "\n" + self.BODY), [(detail, 1, "body")])

    def test_a_leak_that_spans_two_lines_at_the_end_or_in_the_middle_is_body(self):
        self.assertEqual(self.leaks(self.BODY + "\n다음은\n블로그 글 초안입니다."), [("leak-07", 3, "body")])
        self.assertEqual(self.leaks(self.BODY + "\n[링크\n삽입]"), [("leak-11", 3, "body")])
        for detail, text in self.SPANNING:
            with self.subTest(detail=detail, text=text):
                self.assertEqual(self.leaks(self.BODY + "\n" + text), [(detail, 3, "body")])
                self.assertEqual(self.leaks("문단: 앞 줄이에요\n" + text + "\n문단: 끝 줄이에요"), [(detail, 2, "body")])

    def test_a_one_line_leak_is_still_head_or_tail(self):
        for detail, text in self.ONE_LINE:
            with self.subTest(detail=detail, text=text):
                self.assertEqual(self.leaks(text + "\n" + self.BODY), [(detail, 1, "head")])
                self.assertEqual(self.leaks(self.BODY + "\n" + text), [(detail, 3, "tail")])

    def test_a_spanning_leak_hidden_behind_a_one_line_leak_on_the_same_line_is_still_body(self):
        self.assertEqual(self.leaks("저는 AI 입니다. 저는\nAI 입니다.\n" + self.BODY), [("leak-01", 1, "body")])
        self.assertEqual(self.leaks("죄송합니다 저는\nAI 입니다.\n" + self.BODY), [("leak-01", 1, "body"), ("leak-05", 1, "head")])

    # 걸침 짝은 (규칙 번호, 줄 번호) 로 견준다 — 번호만 보면 같은 규칙의 다른 줄에 걸친 맞춤 때문에 한 줄짜리 맞춤까지 body(반려)가 된다
    def test_a_one_line_leak_at_the_head_stays_head_when_the_same_rule_spans_two_lines_further_down(self):
        self.assertEqual(self.leaks("저는 AI 입니다.\n본문이에요.\n저는\nAI 입니다.\n끝이에요."), [("leak-01", 1, "head"), ("leak-01", 3, "body")])

    def test_a_one_line_leak_at_the_tail_stays_tail_when_the_same_rule_spans_two_lines_further_up(self):
        self.assertEqual(self.leaks("본문이에요.\n저는\nAI 입니다.\n본문이에요.\n저는 AI 입니다."), [("leak-01", 2, "body"), ("leak-01", 5, "tail")])

    def test_blank_lines_before_a_one_line_leak_do_not_turn_it_into_a_spanning_one(self):
        self.assertEqual(self.leaks("\n\n제목: 오늘의 습도\n" + self.BODY), [("leak-12", 3, "head")])
        self.assertEqual(self.leaks("\n \n  # 오늘의 습도\n" + self.BODY), [("leak-16", 3, "head")])
        self.assertEqual(self.leaks(self.BODY + "\n\n  제목: 오늘의 습도\n\n"), [("leak-12", 4, "tail")])

    def test_windows_line_breaks_give_the_same_edges(self):
        for detail, text in self.SPANNING + self.ONE_LINE:
            for reply in (text + "\n" + self.BODY, self.BODY + "\n" + text):
                with self.subTest(detail=detail, text=text):
                    self.assertEqual(self.leaks(reply.replace("\n", "\r\n")), self.leaks(reply))

    def test_the_documented_strip_and_recheck_leaves_nothing_behind_for_every_one_line_case(self):
        # 문서의 '그 줄만 지우고 다시 검사' — 한 줄 맞춤은 머리·꼬리 줄을 지우면 AI 흘림이 남지 않는다(여러 줄 맞춤은 위에서 body 라 지울 줄이 없다)
        for detail, text in self.ONE_LINE:
            for reply in (text + "\n" + self.BODY, self.BODY + "\n" + text):
                with self.subTest(detail=detail, reply=reply[:12]):
                    leaks = [item for item in check(reply).findings if item.code == qr.CODE_AI_LEAK]
                    self.assertEqual(len(leaks), 1)
                    self.assertIn(leaks[0].edge, ("head", "tail"))
                    kept = "\n".join(line for index, line in enumerate(reply.split("\n")) if index != leaks[0].line - 1)
                    self.assertEqual(kept, self.BODY)
                    self.assertNotIn(qr.CODE_AI_LEAK, check(kept).codes())


class EdgePropertyTest(unittest.TestCase):
    """성질 — AI 흘림이 모두 `head`·`tail` 인 답에서 그 줄들을 지우고 다시 검사하면 AI 흘림이 남지 않는다(한 줄 맞춤과 여러 줄 맞춤을 섞은 결정적 입력 500개).
    여러 줄 맞춤이 들어 있는 답은 반드시 `body` 걸림이 하나 이상 있다(반려)."""
    CLEAN = ("겨울철에는 실내 습도가 낮아지기 쉬워요.", "습도계로 확인해 보세요.", "창문은 하루에 한 번 열어 주세요.", "곰팡이는 습기가 많을 때 잘 생겨요.", "")
    ONE = ("죄송합니다", "저는 AI 입니다.", "다음은 블로그 글 초안입니다.", "네, 알겠습니다!", "제목: 오늘의 습도", "# 오늘의 습도", "**굵게**", "[대상 독자]", "todo: 채우기", "요청하신 글입니다")
    ANYWHERE = ("저는\nAI 입니다.", "AI 로서\n저는 도와드릴 수 없어요.", "요청하신\n글입니다.", "다음은\n블로그 글 초안입니다.", "네,\n알겠습니다!", "[대상\n독자]", "todo\n:")
    LINE_START = ("제목\n: 오늘의 습도", "#\n오늘의 습도")                       # 줄 처음 규칙이라 줄 중간에는 이어 붙이지 않는다

    def make(self, rng):
        text, spanning = "", False
        for index in range(rng.randint(1, 7)):
            roll = rng.random()
            if roll < 0.40:
                piece = rng.choice(self.CLEAN)
            elif roll < 0.75:
                piece = rng.choice(self.ONE)
            else:
                piece = rng.choice(self.ANYWHERE + self.LINE_START)
                spanning = True
            if index == 0:
                text = piece
            elif piece not in self.LINE_START and rng.random() < 0.25:
                text += " " + piece                                             # 한 줄 안에 섞는다
            else:
                text += "\n" + piece
        return text, spanning

    def strip_edges(self, text, leaks):
        drop = {item.line - 1 for item in leaks}
        return "\n".join(line for index, line in enumerate(text.split("\n")) if index not in drop)

    def test_edges_only_replies_are_clean_after_stripping_and_spanning_replies_are_body(self):
        rng = random.Random(20261203)
        cleanable = spanning_replies = 0
        for number in range(500):
            text, spanning = self.make(rng)
            leaks = [item for item in check(text).findings if item.code == qr.CODE_AI_LEAK]
            with self.subTest(number=number, text=text):
                if spanning:
                    spanning_replies += 1
                    self.assertIn(qr.EDGE_BODY, {item.edge for item in leaks}, "여러 줄 맞춤이 든 답인데 반려(body)가 없다")
                if leaks and all(item.edge in (qr.EDGE_HEAD, qr.EDGE_TAIL) for item in leaks):
                    cleanable += 1
                    self.assertNotIn(qr.CODE_AI_LEAK, check(self.strip_edges(text, leaks)).codes(), "머리·꼬리 줄을 지웠는데 AI 흘림이 남았다")
                if number % 5 == 0:                                             # 윈도 줄바꿈도 같은 걸림·같은 줄·같은 edge
                    crlf = [item for item in check(text.replace("\n", "\r\n")).findings if item.code == qr.CODE_AI_LEAK]
                    self.assertEqual(sorted((item.line, item.detail, item.edge) for item in crlf), sorted((item.line, item.detail, item.edge) for item in leaks))
        self.assertGreaterEqual(cleanable, 30, "성질이 비어 있다 — 지울 수 있는 답이 너무 적다")
        self.assertGreaterEqual(spanning_replies, 150)

    def test_deleting_a_head_or_tail_line_never_makes_a_new_finding_and_the_rule_does_not_come_back(self):
        # head·tail 걸림의 줄 하나를 지우고 다시 검사하면 같은 규칙이 다시 걸리지 않는다 — 지운 뒤의 AI 흘림은 지우기 전에 다른 줄에 이미 있던 것의 일부일 뿐 새로 생기지 않는다(어느 답에서든, body 걸림이 섞여 있어도).
        # 같다(==)고는 하지 않는다: 맞춤이 지운 줄까지 이어지던 여러 줄 걸림(body)은 지운 줄과 함께 사라진다 — 그런 답은 body 가 있어 지우지 않고 반려한다.
        rng = random.Random(20261204)
        checked = vanished = 0
        for number in range(500):
            text, _ = self.make(rng)
            leaks = [item for item in check(text).findings if item.code == qr.CODE_AI_LEAK]
            for item in leaks:
                if item.edge not in (qr.EDGE_HEAD, qr.EDGE_TAIL):
                    continue
                after = collections.Counter(found.detail for found in check(self.strip_edges(text, [item])).findings if found.code == qr.CODE_AI_LEAK)
                elsewhere = collections.Counter(found.detail for found in leaks if found.line != item.line)
                with self.subTest(number=number, line=item.line, detail=item.detail):
                    self.assertEqual(after - elsewhere, collections.Counter(), "지웠더니 이전에 없던 AI 흘림이 새로 생겼다")
                checked += 1
                vanished += sum((elsewhere - after).values()) > 0
        self.assertGreaterEqual(checked, 200, "성질이 비어 있다 — head·tail 걸림이 너무 적다")
        self.assertGreater(vanished, 0, "지운 줄과 함께 사라지는 여러 줄 걸림 사례가 하나도 없다 — 위 설명이 근거 없는 말이 된다")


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

    def test_windows_line_breaks_give_the_same_findings_and_each_slice_stays_inside_its_own_line(self):
        # 같은 답을 LF 와 CRLF 로 — (줄, 코드, 세부, edge) 가 같고, 구간은 비어 있지 않으며 그 줄 안에 있다(CRLF 글의 줄 구간 끝에 `\r` 이 들어가는 것은 문서화된 동작이다)
        for reply in self.CORPUS:
            crlf = reply.replace("\n", "\r\n")
            lf_found = check(reply, forbidden=["zoom"], grounded_numbers=[10], target_chars=2000).findings
            crlf_found = check(crlf, forbidden=["zoom"], grounded_numbers=[10], target_chars=2000).findings
            lines = crlf.split("\n")
            with self.subTest(reply=reply[:20]):
                self.assertTrue(crlf_found)
                self.assertEqual(sorted((item.line, item.code, item.detail, item.edge) for item in crlf_found), sorted((item.line, item.code, item.detail, item.edge) for item in lf_found))
                for item in crlf_found:
                    shown = crlf[item.start:item.end]
                    self.assertTrue(shown, (item.code, item.detail))
                    self.assertEqual(item.line, crlf.count("\n", 0, item.start) + 1)
                    self.assertIn(shown, lines[item.line - 1], (item.code, item.detail))

    def test_only_the_newline_character_counts_as_a_line_break_for_line_numbers(self):
        # `str.splitlines()` 였다면 줄이 늘어나 번호가 밀린다 — 줄을 나누는 글자는 `\n` 하나뿐이다(TextView 계약)
        for char in ("\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", " ", " ", "\r"):
            reply = "첫 줄" + char + "둘째 줄\n문단: 죄송합니다\n끝 줄입니다"
            with self.subTest(char=char.encode("unicode_escape")):
                verdict = check(reply)
                self.assertEqual([(item.detail, item.line, item.edge) for item in verdict.findings if item.code == qr.CODE_AI_LEAK], [("leak-05", 2, "body")])
                for item in verdict.findings:
                    self.assertEqual(item.line, reply.count("\n", 0, item.start) + 1, (item.code, item.detail))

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

    def test_the_contract_text_says_what_the_code_does_about_edges_exceptions_html_and_importing(self):
        text = " ".join(reply_gate.__doc__.split())
        for sentence in (
            "맞춤이 여러 줄에 걸친 흘림은 한 줄만 지워서는 남으므로 `body`(반려)다",                          # edge — 위 EdgeTest 가 그대로 지킨다
            "프로필의 길이 속성(`max_chars`·`max_title_chars`·`paragraph_max_chars`)이 숫자가 아닐 때의 TypeError",  # 위 InputGuardsTest 가 지킨다
            "프로필의 `forbidden_phrases` 가 글도 목록도 아닌 경우의 ValueError",
            "HTML 엔티티(`&nbsp;` 같은 것)",
            "원시 HTML 태그(`<b>`·`<script>`)·`javascript:` 링크·마크다운 링크",                              # 신호 없이 통과 — 아래 시험이 지킨다
            "이 모듈을 가져오면 기존 `service/gate.py` 를 거쳐 벤더 `pipeline` 이 올라오고 `vendor/` 가 `sys.path` 에 들어간다",
            "(`MODULE_USERS`·`PHOTO_FILES`)",
        ):
            with self.subTest(sentence=sentence[:20]):
                self.assertIn(sentence, text)

    def test_raw_html_and_a_javascript_link_pass_without_any_signal_as_the_contract_says(self):
        for reply in ("<b>굵게</b> 쓴 글이에요.", "<script>alert(1)</script> 안내예요.", "[누르세요](javascript:void(0)) 라고 적었어요.", '<a href="javascript:x">보기</a>', "<img src=x onerror=1> 그림이에요."):
            with self.subTest(reply=reply[:12]):
                self.assertEqual((check(reply).verdict, check(reply).findings), (qr.VERDICT_PASS, ()))
        linked = check("[링크](http://a.example/b) 를 보세요.")                                                   # 대괄호 속 글이 자리표시 낱말이면 표 11번에 걸린다
        self.assertEqual((linked.verdict, set(linked.codes())), (qr.VERDICT_BLOCK, {qr.CODE_BROKEN_SHAPE, qr.CODE_AI_LEAK}))
        self.assertIn("leak-11", details(linked, qr.CODE_AI_LEAK))

    def test_the_contract_text_says_the_user_sentences_error_comes_only_with_experience_given_and_the_link_line_gets_two_findings(self):
        text = " ".join(reply_gate.__doc__.split())
        for sentence in ("`user_sentences` 모양 오류의 CONTENT_INVALID(`experience_given=True` 일 때만",
                         "`[링크](http://…) 글` 은 `AI_LEAK leak-11` 외에 `BROKEN_SHAPE placeholder` 도 함께 나 막힌다"):
            with self.subTest(sentence=sentence[:24]):
                self.assertIn(sentence, text)
        for bad in (5, [5], ["가나다.", 5]):                                                       # ⓐ 모양이 틀린 `user_sentences` — 경험을 입력했을 때(True)만 부르는 쪽의 실수로 막고, 아니면(기본 False) 보지 않는다
            with self.subTest(user_sentences=bad):
                self.assertEqual(check("문단: 가나다라", experience_given=False, user_sentences=bad).verdict, qr.VERDICT_PASS)
                with self.assertRaises(AppError) as caught:
                    check("문단: 가나다라", experience_given=True, user_sentences=bad)
                self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        for reply in ("[링크](http://a.example/b) 를 보세요.", "[링크](http://…) 글"):              # ⓑ 링크 줄 — 표 11번 말고 글 모양 깨짐(자리표시)도 함께 난다
            with self.subTest(reply=reply):
                linked = check(reply)
                self.assertEqual((linked.verdict, set(linked.codes())), (qr.VERDICT_BLOCK, {qr.CODE_BROKEN_SHAPE, qr.CODE_AI_LEAK}))
                self.assertEqual(details(linked, qr.CODE_BROKEN_SHAPE), ["placeholder"])
                self.assertEqual(details(linked, qr.CODE_AI_LEAK), ["leak-11"])

    def test_the_four_answers_stopped_before_their_sentences_are_read_pass_a_wrong_shaped_user_sentences_even_with_experience_given(self):
        # T4 — 계약 글 ⓐ 의 뒷구절 '기본값 False 에서는 … 예외 없이 지나간다' 를 글자 그대로 지킨다(동작은 위 시험이 지킨다).
        # S3-2 — 그 뒤에 더한 구절: `True` 여도 빈 답·글이 아닌 답·너무 긴 답·공백이 길게 이어진 답은 문장을 살피기 전에 막혀 `user_sentences` 모양과 상관없이 예외 없이 막힘만 돌려준다
        text = " ".join(reply_gate.__doc__.split())
        for sentence in ("기본값 False 에서는 `user_sentences` 를 보지 않아 예외 없이 지나간다",
                         "`True` 여도 빈 답·글이 아닌 답·너무 긴 답·공백이 길게 이어진 답은 문장을 살피기 전에 막히므로 이 넷은 `user_sentences` 모양이 틀려도 예외 없이 막힘만 돌려준다"):
            with self.subTest(sentence=sentence[:24]):
                self.assertIn(sentence, text)
        stopped = ((qr.CODE_EMPTY, ""), (qr.CODE_EMPTY, " \n  "), (qr.CODE_NOT_TEXT, None), (qr.CODE_NOT_TEXT, 5),
                   (qr.CODE_TOO_LONG, "가" * (qr.reply_limit(qr.KIND_BODY, None, None) + 1)), (qr.CODE_WHITESPACE, "가나다" + " " * (qr.MAX_WHITESPACE_RUN + 50) + "라마바"))
        for bad in (5, [5], ["가나다.", 5]):
            for code, reply in stopped:
                with self.subTest(user_sentences=bad, code=code, reply=repr(reply)[:12]):
                    verdict = check(reply, experience_given=True, user_sentences=bad)
                    self.assertEqual((verdict.verdict, verdict.codes()), (qr.VERDICT_BLOCK, (code,)))
        with self.assertRaises(AppError) as caught:                                                # 대조 — 문장을 살피는 보통 글은 같은 입력에서 부르는 쪽의 실수로 막힌다
            check("문단: 가나다라", experience_given=True, user_sentences=5)
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")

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
