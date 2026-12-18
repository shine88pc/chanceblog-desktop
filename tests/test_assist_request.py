"""요청서 만들기 시험(AI-1b — 결정 D-1102·D-1105·D-1108·D-1118) — 네트워크·시크릿·Qt 없이 돈다.

지키는 것:
  1) **재료는 정해 둔 종류뿐이다**(P6) — 열거형이 못박혀 있고 글 문단 원문 종류가 없다. 모르는 객체·같은 종류 둘·하위 클래스는 거절된다.
  2) **값마다 좁은 글자표·길이 하나**(P0) — 통과하지 못한 값은 비우고 `dropped` 에만 남는다(요청서 글에 없다).
  3) **점검마다 걸리는 입력과 안 걸리는 이웃 입력**(P1–P5·P7) — 거절에는 종류·칸 이름·위치만 있고 걸린 값은 어디에도 없다.
  4) **연락처 모양(P4)은 이 갈래가 새로 만든 규칙**이라 전화·이메일 목록과 날짜·가격·범위 이웃 목록을 함께 못박는다.
  5) **같은 재료는 같은 요청서(바이트까지)** — 재료 목록의 차례가 달라도 같다. 어떤 입력에도 예외가 없다.
  6) 설계서 예시 셋(분량·도입부와 구조·시기)의 **구조·필수 문장·금지 요소**(문장 전체를 박제하지 않는다).
  7) 사용자 글(사실·부탁)은 고치지 않고 그대로 들어가며 그 구간이 `user_spans` 로 나온다. 부탁이 있으면 '사용자 부탁' 항목이 꼭 있다.
  8) 요청서·사용자 글의 원문은 `repr`·예외·로그·출력에 없다(P8).
"""
import dataclasses
import io
import random
import sys
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.content import quality_rules as rules  # noqa: E402
from chanceblog_desktop.service import reply_gate  # noqa: E402

# 시험용 가짜 비밀·번호 — 소스에 모양이 그대로 남지 않게 실행할 때 이어 붙인다(저장소 훑기 시험이 모양을 본다).
GOOGLE_KEY = "AIza" + "Xy" * 18
GITHUB_TOKEN = "gh" + "p_" + "a1B2" * 9
RESIDENT = "900101" + "-" + "1234567"
CARD = "4111" + " 1111" * 3                                   # 검사 숫자가 맞는 널리 알려진 시험용 카드 번호 모양(공용 관문이 검사 숫자를 본다)
PHONE = "010" + "-" + "1234" + "-" + "5678"
EMAIL = "hong" + "@" + "example.com"
WIN_PATH = "C:" + chr(92) + "Users" + chr(92) + "SDI_USER" + chr(92) + "Desktop" + chr(92) + "memo.txt"
POSIX_PATH = "/home/someone/private/notes.txt"
ZWSP = chr(0x200B)
SPACE_SHAPES = (0xA0, 0x1680, *range(0x2000, 0x200B), 0x202F, 0x205F, 0x3000)                          # 번호 사이에 올 수 있는 '보통 공백이 아닌 공백' — 웹 표·문서에서 복사한 번호에 흔하다
NOT_SPACES = (0x167F, 0x1681, 0x1FFF, 0x200B, 0x2028, 0x2029, 0x205E, 0x2060, 0x2030, 0x3001, 0xA1)       # 공백 모양처럼 보이지만 공백이 아닌 글자(접는 표의 양 끝 바로 옆 글자 포함) — 번호를 잇지 않는다
BODY_CANARY = "이것은 게시 전 글 문단의 한 문장이며 요청서 어디에도 들어가면 안 되는 문장입니다."
CANARY_BODY = "CANARY_본문문장_" + "이것은게시전글문단의문장입니다" * 3                               # 밑줄이 있어 어느 이름 글자표도 통과하지 못한다(저장소의 CANARY_ 표시 관례)
LONG_PARAGRAPH = (BODY_CANARY + " ") * 4                                                          # 어느 이름·말투 칸의 상한보다 긴 문단(약 190자)
LONG_PARAGRAPH = LONG_PARAGRAPH.strip()


SEVEN_SPACES = (0xA0, 0x2002, 0x2007, 0x2009, 0x202F, 0x205F, 0x1680)                                  # 번호 사이에 올린 일곱 모양(NBSP·EN·FIGURE·THIN·NARROW NBSP·MEDIUM MATH·OGHAM) — 독립 검증이 실제로 걸러 본 것
SPACED_NEIGHBORS = ("1{s}000{s}000원", "10{s}000원", "2026{s}12{s}03", "가격은 12{s}900원", "3.5{s}kg", "100{s}%", "1{s}234{s}567", "버전{s}1.2.3", "2025{s}12{s}03",
                    "50{s}000{s}000{s}명 이상", "010{s}1234", "0101{s}2345{s}6789", "5{s}000{s}000{s}000")           # 자릿수 묶음 사이에 공백 글자가 낀 흔한 글 열셋 — 번호가 아니다(가격·날짜·단위·버전·명수·짧은 번호)


def phone_number(sep):
    return "010" + sep + "1234" + sep + "5678"


def card_number(sep):
    digits = "4111" + "1111" * 3                                                                 # 검사 숫자가 맞는 널리 알려진 시험용 카드 번호 모양(실행할 때 이어 붙인다)
    return sep.join(digits[start:start + 4] for start in range(0, 16, 4))


def resident_number(sep):
    head = "9001011" + "23456"                                                                  # 검사 숫자가 맞는 주민등록번호 모양: 앞 여섯 자리 + 구분 + 뒤 일곱 자리(실행할 때 만든다)
    check = (11 - sum(int(digit) * weight for digit, weight in zip(head, (2, 3, 4, 5, 6, 7, 8, 9, 2, 3, 4, 5))) % 11) % 10
    return head[:6] + sep + head[6:] + str(check)


NUMBER_MAKERS = (("전화", phone_number, "contact"), ("카드", card_number, "personal_number"), ("주민", resident_number, "personal_number"))      # (이름, 번호 만들기, 걸리는 종류)


def make_info(**overrides):
    values = dict(topic="겨울 이불 추천", keywords=("겨울 이불", "극세사"), sub_keywords=("보관", "세탁"), blog="네이버 블로그", audience="30대 직장인", tone="친근한 존댓말", post_type="정보형")
    values.update(overrides)
    return R.PostInfo(**values)


def length_item(**overrides):
    values = dict(kind=R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300, headings=("고르는 기준", "관리 방법"))
    values.update(overrides)
    return R.Improvement(**values)


def intro_item():
    return R.Improvement(R.IMP_INTRO, metric="intro_keyword")


def structure_item():
    return R.Improvement(R.IMP_STRUCTURE, metric="heading_count", measured=2, target_low=4, add=2)


def title_item():
    return R.Improvement(R.IMP_TITLE, metric="title_count", count=3, title_max=40)


def timing_item():
    return R.Improvement(R.IMP_TIMING, metric="timing")


def build(*extra, info=None, **kwargs):
    """글 정보와 `extra` 로 요청서를 짓는다. 보완 항목 목록도 사용자 부탁도 없으면 도입부 항목 하나를 기본으로 더한다(그래야 `보완할 곳 없음` 거절과 섞이지 않는다 —
    그 거절을 보려면 `R.build_request` 를 직접 부른다)."""
    pieces = [info or make_info(), *extra]
    if not any(type(piece) in (R.Improvements, R.UserAsk) for piece in pieces):
        pieces.append(R.Improvements((intro_item(),)))
    return R.build_request(pieces, **kwargs)


class Base(unittest.TestCase):
    def ok(self, result):
        self.assertIsInstance(result, R.Request, getattr(result, "problems", None))
        return result

    def refused(self, result):
        self.assertIsInstance(result, R.Refusal)
        return result

    def assertNoValue(self, value, *shown):
        """걸린 값이 어느 보이는 글에도 없다 — 값 전체와 앞부분 둘 다."""
        for text in shown:
            self.assertNotIn(value, text)
            self.assertNotIn(value[: max(8, len(value) // 2)], text)


class MaterialsAreAFixedListTest(Base):
    def test_the_enum_is_pinned_and_has_no_paragraph_body_kind(self):
        self.assertEqual([item.value for item in R.MaterialKind], ["role", "rules", "post_info", "structure", "taboo", "user_facts", "improvements", "blocked_kinds", "timing", "tone_profile", "user_ask", "output_format"])   # 의도적 갱신(D-1173): 말투 프로필 숫자 재료 하나를 더했다(원문 칸은 여전히 없음)
        for member in R.MaterialKind:
            for word in ("paragraph", "body", "original", "draft", "post_text", "style"):
                self.assertNotIn(word, member.value)

    def test_every_material_kind_is_either_code_owned_or_has_exactly_one_value_class(self):
        owned = {item for item in R.MaterialKind if item in R.CODE_OWNED}
        self.assertEqual(owned, {R.MaterialKind.ROLE, R.MaterialKind.RULES, R.MaterialKind.OUTPUT_FORMAT})
        classes = {cls: cls.kind for cls in (R.PostInfo, R.Structure, R.Taboo, R.UserFacts, R.UserAsk, R.TimingSignals, R.ToneGuide, R.BlockedKinds, R.Improvements)}
        self.assertEqual(sorted(item.value for item in classes.values()), sorted(item.value for item in R.MaterialKind if item not in owned))
        self.assertEqual(len(set(classes.values())), len(classes))

    def test_no_value_class_can_carry_paragraph_text(self):
        for cls, name in ((R.PostInfo, "body"), (R.PostInfo, "paragraphs"), (R.Structure, "paragraphs"), (R.Structure, "body"), (R.Taboo, "text"), (R.Improvements, "text"), (R.TimingSignals, "body")):
            with self.assertRaises(TypeError, msg=f"{cls.__name__}.{name}"):
                cls(**{name: BODY_CANARY})

    def test_code_owned_kinds_cannot_be_passed_by_the_caller(self):
        for fake in ("역할 문단", {"role": "x"}, object(), R.MaterialKind.ROLE, R.FIXED_RULES):
            refusal = self.refused(build(fake))
            self.assertIn(R.KIND_MATERIAL, refusal.kinds)

    def test_unknown_objects_subclasses_and_duplicates_are_refused(self):
        class MyInfo(R.PostInfo):
            pass

        class MyAsk(R.UserAsk):
            pass

        for extra in (None, 5, "문자열", [1], {"a": 1}, object(), MyAsk("부탁"), MyInfo(topic="주제", keywords=("키워드",))):
            self.assertIn(R.KIND_MATERIAL, self.refused(build(extra)).kinds, repr(type(extra)))
        refusal = self.refused(R.build_request([make_info(), make_info()]))
        self.assertEqual([(item.kind, item.where) for item in refusal.problems if item.kind == R.KIND_MATERIAL], [(R.KIND_MATERIAL, "post_info")])
        refusal = self.refused(build(R.UserAsk("하나"), R.UserAsk("둘")))
        self.assertIn(("material", "user_ask"), [(item.kind, item.where) for item in refusal.problems])

    def test_a_missing_post_info_or_missing_topic_or_keywords_is_refused(self):
        self.assertEqual(self.refused(R.build_request([R.UserAsk("부탁")])).of(R.KIND_MISSING)[0].where, "post_info")
        self.assertEqual([item.where for item in self.refused(build(info=make_info(topic=""))).of(R.KIND_MISSING)], ["topic"])
        self.assertEqual([item.where for item in self.refused(build(info=make_info(keywords=()))).of(R.KIND_MISSING)], ["keywords"])

    def test_non_iterable_materials_are_refused_without_other_noise(self):
        for bad in (None, 5, 3.5, object()):
            refusal = self.refused(R.build_request(bad))
            self.assertEqual(refusal.kinds, (R.KIND_MATERIAL,))

    def test_the_caller_order_of_materials_does_not_change_the_request(self):
        pieces = [make_info(), R.Structure(("고르는 기준", "관리 방법")), R.Taboo(("최저가", "무조건"), ("정치",)), R.UserFacts("메모 한 줄"), R.UserAsk("도입부를 부드럽게"), R.TimingSignals(("지금은 12월 초",)),
                  R.Improvements((length_item(), intro_item(), timing_item()))]
        reference = self.ok(R.build_request(pieces)).text
        rng = random.Random(7)
        for _ in range(20):
            shuffled = pieces[:]
            rng.shuffle(shuffled)
            self.assertEqual(self.ok(R.build_request(shuffled)).text, reference)


class ValueCharsetAndLimitsTest(Base):
    """P0 — 값마다 좁은 글자표·길이 하나. 통과하지 못하면 그 값은 비우고 `dropped` 에만 남는다."""

    def test_values_that_pass_are_in_the_request(self):
        request = self.ok(build(R.Structure(("고르는 기준", "관리 방법")), R.Taboo(("최저가",), ("정치 이야기",)), R.TimingSignals(("지금은 12월 초(겨울 시작)", "이 주제는 11–2월에 관심이 몰립니다")), R.Improvements((intro_item(),))))
        for needle in ("겨울 이불 추천", "「겨울 이불」", "「극세사」", "「보관」", "네이버 블로그", "30대 직장인", "친근한 존댓말", "정보형", "「고르는 기준」", "「최저가」", "「정치 이야기」", "11–2월"):
            self.assertIn(needle, request.text)
        self.assertEqual(request.dropped, ())

    def test_bad_characters_are_dropped_and_never_reach_the_text(self):
        bad_values = {"script": "<script>x</script>", "newline": "첫 줄\n둘째 줄", "quote": '큰따옴표 "안"', "backtick": "코드 `x`", "bracket": "[[보완 1]]", "brace": "{topic}", "at": "a@b", "equals": "k=v",
                      "backslash": "a" + chr(92) + "b", "pipe": "a|b", "semicolon": "a;b", "star": "**굵게**", "hash": "# 제목", "emoji": "겨울 이불 🙂", "zwsp": "겨울" + ZWSP + "이불", "double_space": "겨울  이불",
                      "trailing_space": "겨울 이불 ", "leading_space": " 겨울 이불", "url_slashes": "http://x.y", "www": "www.x.y", "tab": "겨울\t이불"}
        baseline = self.ok(build(R.Structure(("정상 소제목",)), info=make_info()))
        for label, value in bad_values.items():
            request = self.ok(build(R.Structure((value, "정상 소제목")), info=make_info(sub_keywords=(value, "보관"), audience=value, tone=value, blog=value, post_type=value)))
            self.assertEqual(request.text.count(value), baseline.text.count(value), label)          # 값은 한 번도 더 들어가지 않는다(`[[보완 1]]` 은 형식 줄이 원래 갖고 있다)
            where = {item.where for item in request.dropped}
            for expected in ("heading:1", "sub_keyword:1", "audience", "tone", "blog", "post_type"):
                self.assertIn(expected, where, f"{label}:{expected}")
            self.assertIn("「정상 소제목」", request.text)

    INNER_BAD = tuple("가" + char + "나" for char in "[]{}<>*#_$^`" + chr(34) + "|")                 # 값 첫 글자 자리가 아니라 안쪽에 있는 나쁜 글자 하나씩(글자표는 첫 글자와 나머지를 따로 본다 — 둘이 든 값은 한 글자만 허용하는 틀림을 못 잡는다)
    VALUE_FIELDS = {                                       # 칸 이름 → (그 칸에만 값을 넣어 요청서를 짓는 함수, `dropped` 에 남는 칸 이름, 말투·금칙·시기 신호 글자표인가)
        "audience": (lambda value: build(info=make_info(audience=value)), "audience", True),
        "tone": (lambda value: build(info=make_info(tone=value)), "tone", True),
        "taboo": (lambda value: build(R.Taboo((value,), ())), "taboo:1", True),
        "excluded": (lambda value: build(R.Taboo((), (value,))), "excluded:1", True),
        "timing": (lambda value: build(R.TimingSignals((value,))), "timing:1", True),
        "heading": (lambda value: build(R.Structure((value,))), "heading:1", False),
        "blog": (lambda value: build(info=make_info(blog=value)), "blog", False),
        "sub_keyword": (lambda value: build(info=make_info(sub_keywords=(value,))), "sub_keyword:1", False),
        "post_type": (lambda value: build(info=make_info(post_type=value)), "post_type", False),
    }

    def test_a_bad_character_inside_a_value_drops_the_value_in_all_nine_fields_and_only_the_five_hint_fields_keep_a_range_mark(self):
        mark = chr(0x7E)                                    # 소스에 물결표를 날것으로 쓰지 않는다(`request._TILDE`)
        for field, (make, where, hint) in self.VALUE_FIELDS.items():
            control = self.ok(make("가나다"))
            self.assertIn("가나다", control.text, field)                                                # 짝 — 나쁜 글자가 없는 같은 값은 그대로 들어간다
            self.assertNotIn(where, [item.where for item in control.dropped], field)
            for value in self.INNER_BAD:
                request = self.ok(make(value))
                self.assertNotIn(value, request.text, f"{field} {value!r}")
                self.assertIn(where, [item.where for item in request.dropped], f"{field} {value!r}")
            ranged = self.ok(make("가" + mark + "나"))                                                  # 범위를 물결표로 쓰는 말은 다섯 칸에서만 남는다 — 이름 칸은 비운다
            self.assertEqual("가" + mark + "나" in ranged.text, hint, field)
            self.assertEqual(where in [item.where for item in ranged.dropped], not hint, field)

    def test_a_dropped_topic_or_keyword_makes_the_request_refused_with_the_reason_in_dropped(self):
        refusal = self.refused(build(info=make_info(topic="겨울 이불 🙂")))
        self.assertEqual([item.where for item in refusal.of(R.KIND_MISSING)], ["topic"])
        self.assertIn("topic", [item.where for item in refusal.dropped])
        refusal = self.refused(build(info=make_info(keywords=("bad<kw>", "또 [bad]"))))
        self.assertEqual([item.where for item in refusal.of(R.KIND_MISSING)], ["keywords"])
        self.assertEqual([item.where for item in refusal.dropped], ["keyword:1", "keyword:2"])

    def test_length_limits_are_inclusive_at_the_edge(self):
        """칸마다 상한과 같은 길이는 통과, 하나 넘으면 그 값만 비운다(주제·핵심 키워드는 비면 거절 — `missing_value`)."""
        edges = [("topic", 80, True), ("blog", 30, False), ("post_type", 20, False), ("audience", 120, False), ("tone", 120, False), ("keyword", 40, True), ("sub_keyword", 40, False),
                 ("heading", 60, False), ("taboo", 30, False), ("excluded", 30, False), ("timing", R.MAX_TIMING_CHARS, False)]
        for name, limit, needed in edges:
            def with_value(size, name=name):
                text = "가" * size
                extra = {"heading": [R.Structure((text,))], "taboo": [R.Taboo((text,))], "excluded": [R.Taboo((), (text,))], "timing": [R.TimingSignals((text,))]}.get(name, [])
                fields = {"topic": "topic", "blog": "blog", "post_type": "post_type", "audience": "audience", "tone": "tone"}
                if name in fields:
                    return build(*extra, info=make_info(**{fields[name]: text}))
                if name == "keyword":
                    return build(info=make_info(keywords=(text,)))
                if name == "sub_keyword":
                    return build(info=make_info(sub_keywords=(text,)))
                return build(*extra)
            at_limit = self.ok(with_value(limit))
            self.assertIn("가" * limit, at_limit.text, name)
            self.assertEqual(at_limit.dropped, (), name)
            beyond = with_value(limit + 1)
            if needed:
                refusal = self.refused(beyond)
                self.assertIn(R.KIND_MISSING, refusal.kinds, name)
                self.assertTrue(refusal.dropped, name)
            else:
                beyond = self.ok(beyond)
                self.assertNotIn("가" * (limit + 1), beyond.text, name)
                self.assertEqual(len(beyond.dropped), 1, name)

    def test_the_numbers_the_decisions_and_the_other_lanes_rely_on_are_these(self):
        """D-1109(프롬프트 300자)·D-1118(요청서 8,000자·보완 항목 6)·AI-3 가 맞춰 줄을 채우는 시기 신호(3줄·줄마다 100자) — 값이 바뀌면 결정 문서·화면·다른 갈래와 어긋난다.
        걸린 자리를 줄마다 찾는 줄 수 상한은 AI 답 관문과 같은 값을 쓴다(둘이 따로 놀지 않게). 다른 시험은 이 값들을 상수 이름으로 견주므로 값 자체는 여기서 못박는다."""
        self.assertEqual((R.MAX_ASK_CHARS, R.MAX_REQUEST_CHARS, R.MAX_ITEMS), (300, 8_000, 6))
        self.assertEqual((R.MAX_TIMING_LINES, R.MAX_TIMING_CHARS), (3, 100))
        self.assertEqual(R._MAX_LOCALIZE_LINES, reply_gate.MAX_LOCALIZE_LINES)
        self.assertEqual(len(R.IMPROVEMENT_KINDS), R.MAX_ITEMS)                                   # 보완 항목은 종류마다 하나라 상한이 종류 수와 같다

    def test_list_counts_are_capped_and_extra_entries_are_recorded_as_dropped(self):
        request = self.ok(build(R.Structure(tuple(f"소제목 {n}" for n in range(1, 16))), R.Taboo(tuple(f"금지 {n}" for n in range(1, 16)), tuple(f"주제 {n}" for n in range(1, 16))),
                                R.TimingSignals(tuple(f"시기 {n}" for n in range(1, 7))), info=make_info(keywords=tuple(f"키워드 {n}" for n in range(1, 12)), sub_keywords=tuple(f"보조 {n}" for n in range(1, 12)))))
        self.assertIn("「소제목 12」", request.text)
        self.assertNotIn("「소제목 13」", request.text)
        self.assertEqual(request.text.count("- 시기 신호: "), R.MAX_TIMING_LINES if hasattr(R, "MAX_TIMING_LINES") else 3)
        self.assertIn("「키워드 8」", request.text)
        self.assertNotIn("「키워드 9」", request.text)
        self.assertIn("「금지 12」", request.text)
        self.assertNotIn("「금지 13」", request.text)
        self.assertIn("heading:13", [item.where for item in request.dropped])
        self.assertIn("timing:4", [item.where for item in request.dropped])

    def test_a_single_string_instead_of_a_list_is_not_read_letter_by_letter(self):
        request = self.ok(build(R.Structure("고르는 기준"), info=make_info(sub_keywords="보관")))
        self.assertNotIn("「고」", request.text)
        self.assertIn("heading", [item.where for item in request.dropped])
        self.assertIn("sub_keyword", [item.where for item in request.dropped])

    def test_duplicate_names_appear_once(self):
        request = self.ok(build(R.Structure(("고르는 기준", "고르는 기준", "관리 방법"))))
        self.assertEqual(request.text.count("「고르는 기준」"), 1)

    def test_non_string_values_are_dropped_without_error(self):
        for odd in (5, 3.5, b"bytes", ["list"], {"a": 1}, object(), True):
            request = build(R.Structure((odd, "정상")), info=make_info(blog=odd, audience=odd, tone=odd, post_type=odd, sub_keywords=(odd, "보관")))
            self.ok(request)
            self.assertIn("「정상」", request.text)

    def test_subclasses_of_str_are_not_accepted_as_values(self):
        class Sneaky(str):
            pass

        request = self.ok(build(info=make_info(blog=Sneaky("네이버 블로그"))))
        self.assertIn("blog", [item.where for item in request.dropped])

    def test_metric_labels_are_checked_and_only_echoed_to_the_reader(self):
        request = self.ok(build(R.Improvements((length_item(metric="Bad Metric!"), intro_item()))))
        self.assertEqual([item.metric for item in request.items], ["", "intro_keyword"])
        self.assertNotIn("Bad Metric", request.text)


class SecretShapesTest(Base):
    """P1 — 키·토큰·'이름: 값'·긴 영숫자 덩어리. 사용자 글·앱이 채운 값·시기 신호 어디에 있어도 거절된다."""

    def test_each_place_a_secret_can_enter_is_refused_with_kind_place_and_position_only(self):
        for key in (GOOGLE_KEY, GITHUB_TOKEN):
            sentence = "메모: 내가 쓴 값은 " + key + " 이에요"
            for label, materials, where in (("facts", (R.UserFacts(sentence),), "user_facts"), ("ask", (R.UserAsk(sentence),), "user_ask")):          # 사용자가 적은 글 — 늘 거절
                refusal = self.refused(build(*materials))
                hits = [item for item in refusal.problems if item.kind == R.KIND_SECRET and item.where == where]
                self.assertTrue(hits, f"{label}:{key[:6]}")
                index = sentence.index(key)
                self.assertTrue(any(item.start < index + len(key) and item.end > index for item in hits), label)           # 걸린 구간이 키와 겹친다
                self.assertNoValue(key, repr(refusal), str(refusal), str(dataclasses.asdict(refusal)))

    def test_a_secret_in_an_app_filled_place_never_reaches_the_request_text(self):
        """앱이 채우는 칸(시기 신호·소제목·키워드)의 비밀은 거절(P1)되거나, 글자표(P0)에 먼저 걸려 비워진다 — 어느 쪽이든 요청서 글에 값이 없다(비운 칸 이름만 `dropped` 에 남는다)."""
        for key in (GOOGLE_KEY, GITHUB_TOKEN):
            for label, materials, info, where in (("timing", (R.TimingSignals((key,)),), None, "timing:1"), ("heading", (R.Structure((key,)),), None, "heading:1"),
                                                  ("keyword", (), make_info(keywords=(key, "극세사")), "keyword:1"), ("blog", (), make_info(blog=key), "blog")):
                result = build(*materials, info=info)
                shown = [repr(result), str(result)]
                if isinstance(result, R.Refusal):
                    self.assertIn(R.KIND_SECRET, result.kinds, f"{label}:{key[:6]}")
                    shown.append(str(dataclasses.asdict(result)))
                else:
                    self.assertNotIn(key, result.text, f"{label}:{key[:6]}")
                    self.assertIn(where, [item.where for item in result.dropped], f"{label}:{key[:6]}")
                self.assertNoValue(key, *shown)

    def test_a_secret_as_a_keyword_or_topic_is_refused_too(self):
        refusal = self.refused(build(info=make_info(keywords=(GOOGLE_KEY, "극세사"))))
        self.assertEqual({(item.kind, item.where) for item in refusal.problems if item.kind == R.KIND_SECRET}, {(R.KIND_SECRET, "keyword:1")})
        refusal = self.refused(build(info=make_info(topic=GOOGLE_KEY)))
        self.assertIn(R.KIND_SECRET, refusal.kinds)

    def test_a_key_written_in_wide_characters_is_refused_too(self):
        wide = ContactShapesTest.FULL
        for key in (GOOGLE_KEY, GITHUB_TOKEN):
            refusal = self.refused(build(R.UserFacts("메모: 값은 " + key.translate(wide) + " 이에요")))
            self.assertIn(R.KIND_SECRET, refusal.kinds, key[:6])
            self.assertNoValue(key.translate(wide), repr(refusal), str(refusal))

    def test_named_value_and_long_alnum_chunks_are_refused(self):
        for text in ("password: Zq8vL2mN9xKp4Rt7Yb3W", "apikey = " + "Qw3rTy7uIo9pAs5dFg1h", "ZxCvBnMq1W2e3R4t5Y6u7I8o9P0aSdFg"):
            self.assertIn(R.KIND_SECRET, self.refused(build(R.UserFacts(text))).kinds, text[:10])

    def test_neighbors_that_look_a_little_like_secrets_pass(self):
        for text in ("비밀번호를 바꾸는 방법을 알아봐요", "iPhone15Pro 케이스 이야기", "A-B 비교: 어느 쪽이 나을까?", "2025 겨울 · 이불 (극세사)", "토큰 이야기 말고 이불 이야기", "키가 큰 사람을 위한 이불 길이",
                     "https://example.com/blog 에서 봤어요", "Wi-Fi 6 공유기 설정"):
            self.ok(build(R.UserFacts(text), R.UserAsk("도입부를 부드럽게")))


class LocalPathTest(Base):
    """P2 — 이 PC 의 폴더 경로."""

    PATHS = (WIN_PATH, "c:/users/someone/desktop/x.txt", POSIX_PATH, "/Users/someone/Documents/memo.txt", "(/home/someone)", chr(92) * 2 + "server" + chr(92) + "share" + chr(92) + "x.txt",
             "file:///C:/Users/x/y.txt", "/mnt/c/Users/someone/Desktop", "C:" + chr(92) + "PROGRA" + chr(0x7E) + "1" + chr(92) + "x")

    def test_paths_are_refused_in_user_text_with_kind_place_and_position(self):
        for path in self.PATHS:
            for materials, where in (((R.UserFacts("저장 위치는 " + path + " 입니다"),), "user_facts"), ((R.UserAsk(path),), "user_ask")):
                refusal = self.refused(build(*materials))
                hits = [item for item in refusal.problems if item.kind == R.KIND_LOCAL_PATH and item.where == where]
                self.assertTrue(hits, f"{where}:{path[:14]}")
                self.assertNoValue(path, repr(refusal), str(refusal), str(dataclasses.asdict(refusal)))
            index = ("저장 위치는 " + path + " 입니다").find(path)
            facts_hits = [item for item in self.refused(build(R.UserFacts("저장 위치는 " + path + " 입니다"))).problems if item.kind == R.KIND_LOCAL_PATH]
            self.assertTrue(any(item.start <= index + 1 and item.end > index for item in facts_hits), path[:14])

    def test_a_path_inside_an_app_filled_value_is_refused_too(self):
        refusal = self.refused(build(info=make_info(keywords=("c:/users/someone/desktop/memo", "극세사"))))
        self.assertIn((R.KIND_LOCAL_PATH, "keyword:1"), [(item.kind, item.where) for item in refusal.problems])
        self.assertIn(R.KIND_LOCAL_PATH, self.refused(build(R.TimingSignals(("메모 c:/users/someone/desktop",)))).kinds)

    def test_the_actual_data_folder_is_found_when_the_caller_names_it(self):
        folder = "D:/chance_data/work"
        self.ok(build(R.UserFacts("작업 폴더 이름은 비밀이에요 chance_data 입니다")))
        refusal = self.refused(build(R.UserFacts("여기 저장했어요 " + folder + "/draft"), local_paths=[folder]))
        self.assertIn(R.KIND_LOCAL_PATH, refusal.kinds)
        self.ok(build(R.UserFacts("여기 저장했어요 " + folder + "/draft")))                        # 호출하는 쪽이 이름을 대지 않으면 글자 모양(드라이브 사용자 폴더 등)만 본다
        for odd in (None, 5, "", ["ab"], object()):                                               # 이상한 값은 예외 없이 처리한다
            self.assertIsInstance(build(R.UserAsk("부탁"), local_paths=odd), (R.Request, R.Refusal))

    def test_a_path_written_in_wide_characters_is_refused_too(self):
        wide = ContactShapesTest.FULL
        for path in (WIN_PATH.translate(wide), "c:/users/someone/desktop/x.txt".translate(wide), POSIX_PATH.translate(wide)):
            refusal = self.refused(build(R.UserFacts("저장 위치는 " + path + " 입니다")))
            self.assertIn(R.KIND_LOCAL_PATH, refusal.kinds, ascii(path))
            self.assertNoValue(path, repr(refusal), str(refusal))

    def test_neighbors_that_look_like_paths_but_are_not_pass(self):
        for text in ("A/B 테스트 결과", "11/12 일정", "전기요금 5/10 인상", "예: 소제목 / 문단 / 목록", "https://example.com/a/b 를 참고했어요", "https://example.com/home/page 를 참고했어요", "https://example.com/Users/profile",
                     "홈페이지(/home) 주소", "Windows 의 /Users/ 폴더 이야기", "a/home/b 구조", "및/또는 선택", "C 드라이브 정리"):
            self.ok(build(R.UserFacts(text)))
            self.assertEqual(R.scan_text("x", text), (), text)


class PersonalNumberTest(Base):
    """P3 — 주민등록번호·카드 번호 모양."""

    def test_resident_and_card_number_shapes_are_refused(self):
        for value in (RESIDENT, CARD, CARD.replace(" ", "-"), CARD.replace(" ", "")):
            refusal = self.refused(build(R.UserFacts("내 번호는 " + value + " 예요")))
            self.assertIn(R.KIND_PERSONAL_NUMBER, refusal.kinds, value)
            self.assertNoValue(value, repr(refusal), str(refusal))

    def test_numbers_written_in_wide_characters_are_refused_too_and_wide_neighbors_pass(self):
        """전각 숫자·기호로 쓴 번호도 같은 점검에 걸린다(전각을 반각으로 바꾼 글도 본다 — 글자 수가 같아 위치가 같다). 전각 날짜·상호·분량은 걸리지 않는다."""
        wide = ContactShapesTest.FULL
        for value in (RESIDENT.translate(wide), CARD.translate(wide), CARD.replace(" ", "").translate(wide), RESIDENT.replace("-", "").translate(wide)):
            text = "내 번호는 " + value + " 예요"
            refusal = self.refused(build(R.UserFacts(text)))
            self.assertIn(R.KIND_PERSONAL_NUMBER, refusal.kinds, ascii(value))
            self.assertNoValue(value, repr(refusal), str(refusal))
            hits = [item for item in R.check_user_text("user_facts", text) if item.kind == R.KIND_PERSONAL_NUMBER]
            self.assertTrue(hits and all(0 <= item.start < item.end <= len(text) for item in hits), ascii(value))
        for text in ("2026-12-03 에 썼어요".translate(wide), "(주)TV방송 2026년".translate(wide), "1,420자".translate(wide), "29,900원".translate(wide), "v1.2.3".translate(wide)):
            self.ok(build(R.UserFacts(text)))

    def test_a_card_number_separated_by_any_space_shape_is_refused_and_by_a_look_alike_character_is_not(self):
        for code in SPACE_SHAPES:
            value = CARD.replace(" ", chr(code))
            text = "내 번호는 " + value + " 예요"
            self.assertIn(R.KIND_PERSONAL_NUMBER, [item.kind for item in R.check_user_text("user_facts", text)], f"U+{code:04X}")
            refusal = self.refused(build(R.UserFacts(text)))
            self.assertIn(R.KIND_PERSONAL_NUMBER, refusal.kinds, f"U+{code:04X}")
            self.assertNoValue(value, repr(refusal), str(refusal))
        for code in NOT_SPACES:
            text = "내 번호는 " + CARD.replace(" ", chr(code)) + " 예요"
            self.assertNotIn(R.KIND_PERSONAL_NUMBER, [item.kind for item in R.check_user_text("user_facts", text)], f"U+{code:04X}")

    def test_a_phone_card_or_resident_number_joined_by_any_of_seven_space_shapes_is_refused_in_the_facts_and_in_the_ask_and_by_a_look_alike_is_not(self):
        self.assertEqual({kind for _name, _make, kind in NUMBER_MAKERS}, {R.KIND_CONTACT, R.KIND_PERSONAL_NUMBER})
        request = self.ok(build(R.Improvements((intro_item(),))))
        for code in SEVEN_SPACES:
            for name, make, kind in NUMBER_MAKERS:
                where = f"{name} U+{code:04X}"
                value = make(chr(code))
                self.assertIn(kind, [item.kind for item in R.check_user_text("user_facts", "앞말 " + value + " 뒷말")], where)
                for material in (R.UserFacts, R.UserAsk):
                    refusal = self.refused(build(material("문의는 " + value + " 로")))
                    self.assertIn(kind, refusal.kinds, where)
                    self.assertNoValue(value, repr(refusal), str(refusal))
                tampered = dataclasses.replace(request, text=request.text + "\n문의 " + value)
                self.assertIn(kind, R.recheck(tampered).kinds, where)                                   # 복사 직전에 요청서 글을 다시 볼 때도 걸린다
        for code in NOT_SPACES:
            for name, make, kind in NUMBER_MAKERS:
                text = "앞말 " + make(chr(code)) + " 뒷말"
                self.assertNotIn(kind, [item.kind for item in R.check_user_text("user_facts", text)], f"{name} U+{code:04X}")        # 공백처럼 보여도 공백이 아닌 글자는 번호를 잇지 않는다

    def test_common_text_with_a_space_shape_between_digit_groups_is_not_a_number_and_passes_the_request(self):
        for code in (0x20,) + SEVEN_SPACES:
            for template in SPACED_NEIGHBORS:
                text = "참고: " + template.format(s=chr(code)) + " 입니다"
                where = f"U+{code:04X} {template}"
                self.assertEqual(R.contact_spans(text), (), where)
                self.assertEqual(R.check_user_text("user_facts", text), (), where)
                self.ok(build(R.UserFacts(text)))

    def test_neighbors_that_are_just_numbers_pass(self):
        for text in ("2025-12-03 에 썼어요", "29,900원 이었어요", "3–4문장", "v1.2.3", "총 12345개 중 678개", "1588-1234 고객센터"):
            self.ok(build(R.UserFacts(text)))

    def test_in_a_text_with_very_many_lines_the_hit_is_the_whole_text_and_in_a_short_one_it_is_the_line(self):
        """걸린 자리를 줄마다 다시 찾는 데는 줄 수 상한이 있다(`_MAX_LOCALIZE_LINES`) — 넘으면 글 전체가 걸린 자리다(느려지지 않고, 가리는 쪽으로 넓다)."""
        many = ["가"] * (R._MAX_LOCALIZE_LINES + 1)
        for kind, value in ((R.KIND_PERSONAL_NUMBER, RESIDENT), (R.KIND_LOCAL_PATH, WIN_PATH)):
            text = "\n".join(many + [value])
            self.assertEqual([(item.start, item.end) for item in R.check_user_text("x", text) if item.kind == kind], [(0, len(text))], kind)
            few = "첫 줄\n" + value + "\n끝"
            start = few.index(value)
            self.assertEqual([(item.start, item.end) for item in R.check_user_text("x", few) if item.kind == kind], [(start, start + len(value))], kind)

    def test_a_hit_that_needs_several_lines_together_is_the_whole_text_and_no_hit_is_none(self):
        self.assertEqual(R._located("A\nB", lambda text: "A" in text and "B" in text), [(0, 3)])
        self.assertEqual(R._located("A\nB", lambda text: "A" in text), [(0, 1)])
        self.assertEqual(R._located("A\nB", lambda text: False), [])


class ContactShapesTest(Base):
    """P4 — 전화번호·이메일 모양(이 갈래가 새로 만든 규칙). 걸리는 입력과 안 걸리는 이웃 입력을 함께 못박는다."""
    FULL = {code: code + 0xFEE0 for code in range(0x21, 0x7F)}                                  # 반각 → 전각 변환표(시험에서만 쓴다)
    PHONES = ("010-1234-5678", "010 1234 5678", "01012345678", "010.1234.5678", "010" + chr(0x2013) + "1234" + chr(0x2013) + "5678", "010" + chr(0x2010) + "1234" + chr(0x2010) + "5678",
              "010" + chr(0x2212) + "1234" + chr(0x2212) + "5678", "010" + chr(0xB7) + "1234" + chr(0xB7) + "5678", "010 - 1234 - 5678", "010  1234  5678", "011-123-4567", "016-123-4567",
              "02-123-4567", "02-1234-5678", "031-123-4567", "031-1234-5678", "051-123-4567", "070-1234-5678", "+82 10-1234-5678", "+82-10-1234-5678", "+821012345678", "0082 10 1234 5678",
              "+82 - 10 - 1234 - 5678", "+82 2-123-4567", "+1 (415) 555-2671", "+44 20 7946 0958", "+49 30 901820",
              "010-1234-5678".translate(FULL), "+82 10-1234-5678".translate(FULL), "010" + chr(0xFF0D) + "1234" + chr(0xFF0D) + "5678", "0" + chr(0xFF11) + "0 1234 5678",
              "02) 123-4567", "02)123-4567", "010) 1234-5678", "031) 123-4567",                       # 지역번호 뒤의 닫는 괄호(`02)`) — 앞의 여는 괄호는 번호 자리에 넣지 않는다(아래 별도 시험)
              "82-10-1234-5678", "82 10 1234 5678", "82.10.1234.5678", "82-2-123-4567", "82 (0)10-1234-5678", "82-010-1234-5678",             # + 없이 쓰는 국가 번호
              "010" + chr(0x30FC) + "1234" + chr(0x30FC) + "5678", "010" + chr(0xFF70) + "1234" + chr(0xFF70) + "5678", "010" + chr(0x301C) + "1234" + chr(0x301C) + "5678",
              "010" + chr(0xFE63) + "1234" + chr(0xFE63) + "5678", "010" + chr(0x2043) + "1234" + chr(0x2043) + "5678")                          # 그 밖의 붙임표 모양(장음·물결·작은 줄표·붙임표 불릿)
    EMAILS = ("hong@example.com", "a@b.co", "a@b.c", "user.name+tag@sub.domain.kr", "a.b+c@sub.example.co.kr", "x_y-z@my-site.org", "홍길동@예시.한국", "A@B.CO",
              "hong@example.com".translate(FULL), "hong" + chr(0xFF20) + "example" + chr(0xFF0E) + "com", "hong" + chr(0xFE6B) + "example.com")
    NEIGHBORS = ("2020-2025", "2025-12-03", "2026-12-03", "2025.12.03", "2026-12-03 10:30", "29,900원", "v1.2.3", "3" + chr(0x2013) + "4문장", "10:30" + chr(0x2013) + "11:30", "1.5kg", "1,420자", "1,880" + chr(0x2013) + "2,600자",
                 "1588-1234", "080-123-4567", "+10% 증가", "a@b", "A@B 비교", "50g@1,000원", "100,000원", "00:12:34", "1234567890", "1234-5678", "0.5배", "12-34-56", "010-1234", "@handle", "이메일 주소 대신 문의 남겨 주세요",
                 "02 월요일", "5/10" + chr(0x7E) + "5/12", "버전 0.1.0", "A3 용지 2025개", "11" + chr(0x2013) + "2월", "+10", "00시 30분", "1" + chr(0xFF10) + "0 개", "1,234,567원",
                 "82-10", "82학번", "82,000원", "82 대 10", "82-10-2025", "(82) 10명", "점수는 82-10 이었다", "82 2025", "82.10", "2082-10-1234-5678", "A82-10-1234-5678",     # 82 로 시작하는 말·숫자
                 "가) 나) 다)", "1) 2345 6789", "02) 월요일", "010) 호", "010) 1234", "(010) 호",                                                                              # 닫는 괄호가 붙은 말
                 "10" + chr(0x30FC) + "20" + chr(0x30FC) + "30", "3" + chr(0x301C) + "4문장", "10" + chr(0x301C) + "20개", "2026" + chr(0x301C) + "2027",                    # 장음·물결 범위
                 "a" + chr(0xFE6B) + "b", "문의" + chr(0xFE6B) + "2,000원", "2026-12-03".translate(FULL), "(주)TV방송 2026년".translate(FULL), "1,420자".translate(FULL))      # 작은 골뱅이·전각 날짜·상호·분량

    def test_every_phone_and_email_shape_is_found_with_the_exact_span(self):
        for sample in self.PHONES + self.EMAILS:
            text = "연락은 " + sample + " 로 주세요"
            spans = R.contact_spans(text)
            self.assertEqual(len(spans), 1, ascii(sample))
            kind, start, end = spans[0]
            self.assertEqual(text[start:end], sample, ascii(sample))
            self.assertEqual(kind, "email" if ("@" in sample or chr(0xFF20) in sample or chr(0xFE6B) in sample) else "phone", ascii(sample))

    def test_wide_characters_are_read_in_place_so_the_found_span_is_the_original_text(self):
        wide_number = "010-1234-5678".translate(self.FULL)
        text = "ABC".translate(self.FULL) + chr(0x3000) + wide_number + chr(0x3000) + "x".translate(self.FULL)
        ((kind, start, end),) = R.contact_spans(text)
        self.assertEqual((kind, text[start:end]), ("phone", wide_number))
        self.assertEqual(R.contact_spans("x" * 5 + chr(0xFF10) * 11 + "y"), ())               # 숫자만 늘어선 것(번호 모양이 아님)은 걸지 않는다

    def test_a_parenthesised_area_code_is_found_without_the_opening_parenthesis_and_a_number_two_rules_see_is_found_once(self):
        for sample, inside in (("(02) 123-4567", "02) 123-4567"), ("(010) 1234-5678", "010) 1234-5678"), ("(031)-123-4567", "031)-123-4567"), ("(02)123-4567", "02)123-4567")):
            text = "연락은 " + sample + " 로"
            self.assertEqual([(kind, text[start:end]) for kind, start, end in R.contact_spans(text)], [("phone", inside)], sample)       # 여는 괄호는 번호 자리가 아니다
        text = "가 +82 10-1234-5678 나 010-1111-2222 다"                                      # `+82` 와 `82-10` 두 규칙에 걸리는 번호는 한 곳, 따로 있는 번호는 따로
        self.assertEqual([text[start:end] for _kind, start, end in R.contact_spans(text)], ["+82 10-1234-5678", "010-1111-2222"])
        self.assertEqual(len(R.contact_spans("010-1111-2222 010-3333-4444")), 2)                  # 맞닿은 두 번호는 합치지 않는다
        self.assertIn(R.KIND_CONTACT, [item.kind for item in R.check_user_text("user_facts", "문의 (02) 123-4567")])

    def test_every_space_shape_between_the_digits_is_read_as_a_space_and_the_characters_next_to_them_are_not(self):
        for code in SPACE_SHAPES:
            space = chr(code)
            for shape in ("010{s}1234{s}5678", "+82{s}10{s}1234{s}5678", "02{s}123{s}4567", "82{s}10{s}1234{s}5678", "031{s}1234{s}5678"):
                sample = shape.format(s=space)
                text = "연락은 " + sample + " 로 주세요"
                self.assertEqual([(kind, text[start:end]) for kind, start, end in R.contact_spans(text)], [("phone", sample)], f"U+{code:04X} {shape}")        # 위치는 원래 글의 위치다(1:1 로 접는다)
        for code in NOT_SPACES:
            other = chr(code)
            for shape in ("010{s}1234{s}5678", "+82{s}10{s}1234{s}5678", "02{s}123{s}4567", "82{s}10{s}1234{s}5678"):
                text = "연락은 " + shape.format(s=other) + " 로 주세요"
                self.assertEqual(R.contact_spans(text), (), f"U+{code:04X} {shape}")
                self.assertNotIn(R.KIND_CONTACT, [item.kind for item in R.check_user_text("user_facts", text)], f"U+{code:04X} {shape}")

    def test_an_international_number_needs_eight_to_fifteen_digits_with_or_without_the_double_zero_prefix(self):
        for sample, digits, hit in (("+1 23 4567", 7, False), ("+1 234 5678", 8, True), ("+1 2345 6789", 9, True), ("+44 20 7946 0958", 12, True), ("+1 2345 6789 0123", 13, True),
                                    ("+1 2345 6789 0123 4", 14, True), ("+1 2345 6789 0123 45", 15, True), ("+1 2345 6789 0123 456", 16, False),
                                    ("001 23 4567", 7, False), ("001 234 5678", 8, True), ("001 2345 6789 0123 45", 15, True), ("001 2345 6789 0123 456", 16, False)):
            self.assertEqual(sum(ch.isdigit() for ch in sample) - (2 if sample.startswith("00") else 0), digits, sample)           # 시험 값 자체의 자릿수(앞 00 은 세지 않는다)
            text = "연락은 " + sample + " 로 주세요"
            spans = R.contact_spans(text)
            self.assertEqual([text[start:end] for _kind, start, end in spans], [sample] if hit else [], sample)

    def test_a_mobile_prefix_inside_a_longer_digit_run_is_not_a_phone_and_the_same_digits_alone_are(self):
        for alone, inside in (("010-1234-5678", "2010-1234-5678"), ("010-1234-5678", "12010-1234-5678"), ("010-1234-5678", "9010-1234-5678"), ("01012345678", "901012345678"), ("011-123-4567", "2011-123-4567")):
            text = "연락은 " + alone + " 로"
            self.assertEqual([text[start:end] for _kind, start, end in R.contact_spans(text)], [alone], alone)
            self.assertEqual(R.contact_spans("연락은 " + inside + " 로"), (), inside)                    # 앞에 숫자가 붙으면 다른 숫자의 일부다(날짜·일련번호)
            self.assertEqual(R.check_user_text("user_facts", "연락은 " + inside + " 로"), (), inside)

    def test_only_the_real_mobile_and_area_code_prefixes_are_phone_numbers(self):
        for third in "0123456789":
            hit = third in "016789"
            for shape in ("01{d}-1234-5678", "01{d}-123-4567"):
                text = "연락은 " + shape.format(d=third) + " 로 주세요"
                self.assertEqual(bool(R.contact_spans(text)), hit, text)                                 # 010·011·016–019 는 휴대 번호, 012–015 는 아니다
        for first in "3456":
            for third in "0123456789":
                code = "0" + first + third
                for shape in ("{c}-123-4567", "{c}-1234-5678"):
                    text = "연락은 " + shape.format(c=code) + " 로 주세요"
                    if third in "12345":
                        self.assertEqual([text[start:end] for _kind, start, end in R.contact_spans(text)], [shape.format(c=code)], text)        # 031–035·041–045·051–055·061–065
                    elif third in "6789":
                        self.assertEqual(R.contact_spans(text), (), text)                                # 없는 지역번호(036–039 …)는 번호로 보지 않는다

    def test_neighbors_are_not_found(self):
        for sample in self.NEIGHBORS:
            self.assertEqual(R.contact_spans("참고: " + sample + " 입니다"), (), sample)
            self.assertEqual(R.check_user_text("user_facts", "참고: " + sample + " 입니다"), (), sample)               # 어느 점검(P1–P5·답 표지)에도 걸리지 않는다

    def test_found_contacts_refuse_the_request_in_every_user_field(self):
        for sample in (PHONE, EMAIL, "+82 10-1234-5678"):
            for materials, where in (((R.UserFacts("문의는 " + sample),), "user_facts"), ((R.UserAsk(sample),), "user_ask"), ((R.TimingSignals(("문의 " + sample,)),), "timing:1")):
                if where == "timing:1" and "@" in sample:                                        # 이메일의 @ 는 시기 신호 글자표(P0)가 먼저 비운다 — 요청서에 값이 없다
                    request = self.ok(build(*materials))
                    self.assertNotIn(sample, request.text)
                    self.assertIn(where, [item.where for item in request.dropped])
                    continue
                refusal = self.refused(build(*materials))
                hits = [item for item in refusal.problems if item.kind == R.KIND_CONTACT and item.where == where]
                self.assertTrue(hits, f"{where}:{sample[:5]}")
                self.assertNoValue(sample, repr(refusal), str(refusal))

    def test_phone_inside_a_keyword_is_refused_because_digits_pass_the_charset(self):
        refusal = self.refused(build(info=make_info(keywords=(PHONE, "극세사"))))
        self.assertIn((R.KIND_CONTACT, "keyword:1"), [(item.kind, item.where) for item in refusal.problems])

    def test_non_text_gives_nothing_and_pathological_inputs_stay_linear(self):
        self.assertEqual(R.contact_spans(None), ())
        self.assertEqual(R.contact_spans(5), ())
        started = time.perf_counter()
        for text in ("0" * 8000, "1-" * 4000, "a" * 8000 + "@", "@" * 8000, " " * 8000, "+1" + " 1" * 3000, "(1)" * 2500, "010" + "-" * 7000, "a@" + "b." * 3000, "0 " * 4000, ("0" * 9 + " ") * 800,
                     "82 " * 2600, "82-10-" * 1300, ")" * 7900, "0)" * 3900, "82 (0)" * 1300, "010)" * 2600, "82" + "-" * 7000, ("02) 123 ") * 1000):
            R.contact_spans(text)
        self.assertLess(time.perf_counter() - started, 5.0)


class HiddenCharactersAndLengthTest(Base):
    """P5 — 눈에 보이지 않는 글자와 요청서 길이 상한."""

    HIDDEN = {"zero width space": 0x200B, "zero width non-joiner": 0x200C, "zero width joiner": 0x200D, "byte order mark": 0xFEFF, "left-to-right mark": 0x200E, "right-to-left mark": 0x200F, "word joiner": 0x2060,
              "soft hyphen": 0x00AD, "tag character": 0xE0041, "hangul filler": 0x3164, "arabic letter mark": 0x061C, "bidi override": 0x202E, "bidi embedding": 0x202A, "bidi isolate": 0x2066,
              "bidi isolate end": 0x2069, "line separator": 0x2028, "paragraph separator": 0x2029, "interlinear annotation": 0xFFF9, "object replacement": 0xFFFC, "bell": 0x07, "null": 0x00,
              "delete": 0x7F, "next line": 0x85}

    def test_invisible_and_control_characters_in_user_text_are_refused_with_positions(self):
        for name, code in self.HIDDEN.items():
            text = "겨울" + chr(code) + "이불"
            for materials, where in (((R.UserFacts(text),), "user_facts"), ((R.UserAsk(text),), "user_ask")):
                refusal = self.refused(build(*materials))
                hits = [item for item in refusal.problems if item.kind == R.KIND_INVISIBLE and item.where == where]
                self.assertTrue(hits, f"{where}:{name}")
                self.assertTrue(any(item.start <= 2 < item.end for item in hits), f"{where}:{name}:{[(item.start, item.end) for item in hits]}")
            self.assertEqual([item.kind for item in R.check_user_text("x", text)][:1], [R.KIND_INVISIBLE], name)

    def test_the_final_request_text_is_checked_for_hidden_characters_too(self):
        request = self.ok(build(R.Improvements((intro_item(),))))
        self.assertIsNone(R.recheck(request))
        for name, code in self.HIDDEN.items():
            changed = request.text.replace("편집", "편" + chr(code) + "집", 1)                       # 글자 사이에 끼운다(글 끝·기호 곁의 비이음은 저장소 점검이 정상 문맥으로 본다)
            self.assertNotEqual(changed, request.text)
            refusal = R.recheck(dataclasses.replace(request, text=changed))
            self.assertIsNotNone(refusal, name)
            self.assertIn(R.KIND_INVISIBLE, refusal.kinds, name)

    def test_normal_whitespace_newlines_nbsp_and_plain_emoji_pass(self):
        self.ok(build(R.UserFacts("첫 줄\n둘째 줄\t탭 " + chr(0x1F600) + " 이모지 " + chr(0xA0) + "NBSP"), R.UserAsk("한 줄\n두 줄\r\n세 줄")))
        family = chr(0x1F468) + chr(0x200D) + chr(0x1F469) + chr(0x200D) + chr(0x1F467)                   # 이모지 이음(가족)은 정상 문맥이다
        self.assertEqual(R.check_user_text("x", "가족 " + family + " 사진"), ())

    def test_hidden_characters_inside_an_app_filled_value_make_the_value_dropped_not_refused(self):
        request = self.ok(build(R.Structure(("소제목" + ZWSP + "이름", "정상")), info=make_info(tone="말투" + chr(0x202E) + "x")))
        self.assertEqual(sorted(item.where for item in request.dropped), ["heading:1", "tone"])
        self.assertNotIn(ZWSP, request.text)
        self.assertNotIn(chr(0x202E), request.text)

    def test_the_request_length_cap_is_inclusive(self):
        base = self.ok(build(R.UserFacts("가")))
        fill = R.MAX_REQUEST_CHARS - len(base.text) + 1
        self.assertGreater(fill, 100)
        edge = self.ok(build(R.UserFacts(("겨울에는 이불이 따뜻해야 해요. " * 600)[:fill])))
        self.assertEqual(len(edge.text), R.MAX_REQUEST_CHARS)
        over = self.refused(build(R.UserFacts(("겨울에는 이불이 따뜻해야 해요. " * 600)[: fill + 1])))
        self.assertEqual([(item.kind, item.where, item.number) for item in over.problems], [(R.KIND_TOO_LONG, "request", R.MAX_REQUEST_CHARS + 1)])
        self.assertEqual(R.recheck(edge), None)

    def test_one_huge_text_is_refused_without_reading_it(self):
        huge = "가" * (R.MAX_REQUEST_CHARS + 1)
        refusal = self.refused(build(R.UserFacts(huge)))
        self.assertEqual([(item.kind, item.where, item.number) for item in refusal.problems], [(R.KIND_TEXT_TOO_LONG, "user_facts", R.MAX_REQUEST_CHARS + 1)])
        started = time.perf_counter()
        self.refused(build(R.UserFacts("0" * 5_000_000)))
        self.assertLess(time.perf_counter() - started, 2.0)

    def test_pathological_user_text_within_the_cap_finishes_quickly(self):
        started = time.perf_counter()
        for text in ("a" * 7900, "0" * 7900, "가 " * 3900, "\n" * 7900, "1,2" * 2600, "https://" + "a." * 3900, ("x" * 30 + " ") * 250, "[" * 7900, "[[보완" * 1500):
            build(R.UserFacts(text), R.UserAsk(text[:300]))
        self.assertLess(time.perf_counter() - started, 15.0)


class FailClosedTest(Base):
    """점검 하나가 돌지 못하면(예외) 통과로 보지 않고 **걸린 것으로** 본다(실패 닫힘) — 점검마다 하나씩 일부러 고장 내 본다. 고장 문장은 거절 어디에도 없다."""
    TEXT = "평범한 사실 한 줄입니다"                                   # 한 줄 — 고장 난 점검은 그 글 전체 구간(0, 글자 수)을 걸린 자리로 알린다
    BOOM = "BOOM_" + "고장문장"

    def broken(self):
        """(점검 이름, 고장 내는 패치, 그때 나와야 할 걸림 종류) — 요청서 모듈이 쓰는 점검마다."""
        def boom(*args, **kwargs):
            raise RuntimeError(self.BOOM)
        return (("scan_secrets", mock.patch.object(R.scan, "scan_secrets", side_effect=boom), R.KIND_SECRET),
                ("named_secret_spans", mock.patch.object(R.shape, "named_secret_spans", side_effect=boom), R.KIND_SECRET),
                ("looks_secret", mock.patch.object(R.shape, "looks_secret", side_effect=boom), R.KIND_SECRET),
                ("local_path_problem", mock.patch.object(R, "local_path_problem", side_effect=boom), R.KIND_LOCAL_PATH),
                ("personal_number_problem", mock.patch.object(R, "personal_number_problem", side_effect=boom), R.KIND_PERSONAL_NUMBER),
                ("garbage.scan", mock.patch.object(R.garbage, "scan", side_effect=boom), R.KIND_INVISIBLE))

    def test_a_broken_check_refuses_the_user_text_at_the_whole_text_and_says_nothing_about_the_breakage(self):
        for label, patch, kind in self.broken():
            with patch:
                refusal = self.refused(build(R.UserFacts(self.TEXT)))
                spans = {(item.start, item.end) for item in refusal.problems if item.kind == kind and item.where == "user_facts"}
                self.assertEqual(spans, {(0, len(self.TEXT))}, label)
                self.assertNoValue(self.BOOM, repr(refusal), str(refusal), str(dataclasses.asdict(refusal)))
                self.assertIn(kind, self.refused(build(R.UserAsk(self.TEXT))).kinds, label)
                self.assertIn((kind, 0, len(self.TEXT)), [(item.kind, item.start, item.end) for item in R.check_user_text("x", self.TEXT)], label)
            self.ok(build(R.UserFacts(self.TEXT)))                                                 # 패치를 풀면 같은 글이 통과한다 — 거절은 고장 때문이었다

    def test_a_broken_check_also_stops_the_copy_time_recheck(self):
        request = self.ok(build(R.UserFacts(self.TEXT)))
        self.assertIsNone(R.recheck(request))
        for label, patch, kind in self.broken():
            with patch:
                refusal = R.recheck(request)
                self.assertIsNotNone(refusal, label)
                self.assertIn(kind, refusal.kinds, label)
                self.assertNoValue(self.BOOM, repr(refusal), str(refusal))
        self.assertIsNone(R.recheck(request))

    def test_a_step_outside_the_checks_that_breaks_still_ends_in_a_refusal_without_the_breakage(self):
        """점검이 아닌 단계(요청서 글을 짓는 함수·최종 점검 모음)가 고장 나도 예외를 내보내지 않고 거절 하나로 끝난다 — 어디에도 고장 문장이 없다."""
        request = self.ok(build(R.UserFacts(self.TEXT)))

        def boom(*args, **kwargs):
            raise RuntimeError(self.BOOM)
        with mock.patch.object(R, "assemble_prompt", side_effect=boom):
            refusal = self.refused(build(R.UserFacts(self.TEXT)))
            self.assertEqual([(item.kind, item.where) for item in refusal.problems], [(R.KIND_MATERIAL, "materials")])
            self.assertNoValue(self.BOOM, repr(refusal), str(refusal), str(dataclasses.asdict(refusal)))
        with mock.patch.object(R, "_final_problems", side_effect=boom):
            refusal = R.recheck(request)
            self.assertEqual([(item.kind, item.where) for item in refusal.problems], [(R.KIND_MATERIAL, "request")])
            self.assertNoValue(self.BOOM, repr(refusal), str(refusal))
            self.assertEqual(self.refused(build(R.UserFacts(self.TEXT))).kinds, (R.KIND_MATERIAL,))
        self.assertIsNone(R.recheck(request))
        self.ok(build(R.UserFacts(self.TEXT)))

    def test_a_broken_value_check_leaves_the_value_out_instead_of_letting_it_in(self):
        """앱이 채우는 칸(글감·키워드…)의 글자표 점검이 고장 나면 값을 통과시키지 않는다 — 비운 값 때문에 요청서가 안 만들어진다."""
        class Broken:
            def fullmatch(self, value):
                raise RuntimeError(FailClosedTest.BOOM)
        self.assertIsNone(R._shape("겨울", Broken(), 1, 5))
        self.assertEqual(R._shape("겨울", R._NAME, 1, 5), "겨울")
        with mock.patch.object(R, "_NAME", Broken()):
            refusal = self.refused(build())
            self.assertIn(R.KIND_MISSING, refusal.kinds)
            self.assertNoValue(self.BOOM, repr(refusal), str(refusal))
        self.ok(build())

    def test_an_invisible_character_scan_that_had_to_skip_is_reported_as_a_text_too_long_to_read(self):
        """저장소 점검(`check.garbage`)이 너무 길어 건너뛰었다고 알리면(요청서 상한보다 훨씬 큰 값이라 지금은 닿지 않는 길) 통과로 보지 않고 '너무 길어 읽지 않음' 으로 거절한다."""
        with mock.patch.object(R.garbage, "scan", return_value=mock.Mock(skipped=True, findings=())):
            self.assertEqual([(item.kind, item.where, item.start, item.end, item.number) for item in R.check_user_text("x", "평범한 글")], [(R.KIND_TEXT_TOO_LONG, "x", 0, 5, 5)])
            self.assertIn("user_facts", [item.where for item in self.refused(build(R.UserFacts(self.TEXT))).of(R.KIND_TEXT_TOO_LONG)])
        self.ok(build(R.UserFacts(self.TEXT)))


class SafetyStopTest(Base):
    """P7 — 안전 판정이 '중지' 인 글감은 요청서를 만들지 않는다."""

    def test_a_stopped_topic_is_refused_and_a_plain_topic_is_not(self):
        for topic in ("영양제 효과 확실히 낫는다", "주식 투자 수익 보장"):
            refusal = self.refused(build(info=make_info(topic=topic, keywords=("영양제", "효과"))))
            self.assertEqual([(item.kind, item.where) for item in refusal.problems], [(R.KIND_SAFETY_STOP, "topic")])
        self.ok(build(info=make_info(topic="난방비 절약 팁", keywords=("난방비",))))

    def test_the_callers_flag_stops_the_request_even_for_a_plain_topic(self):
        self.assertEqual(self.refused(build(safety_stop=True)).kinds, (R.KIND_SAFETY_STOP,))
        self.assertEqual(self.refused(R.build_request([R.UserAsk("부탁")], safety_stop=True)).of(R.KIND_SAFETY_STOP)[0].where, "topic")
        self.ok(build(safety_stop=False))

    def test_a_stopped_phrase_in_any_keyword_sub_keyword_or_heading_name_stops_the_request_and_a_plain_one_does_not(self):
        stop = "영양제 효과 확실히 낫는다"
        places = ((make_info(keywords=("겨울 이불", stop)), ()), (make_info(sub_keywords=(stop, "세탁")), ()), (make_info(sub_keywords=("보관", stop)), ()),
                  (make_info(), (R.Structure((stop, "관리 방법")),)), (make_info(), (R.Structure(("고르는 기준", stop)),)))
        for info, extra in places:
            refusal = self.refused(build(*extra, info=info))
            self.assertEqual([(item.kind, item.where) for item in refusal.problems], [(R.KIND_SAFETY_STOP, "topic")])
        self.ok(build(R.Structure(("고르는 기준", "관리 방법")), info=make_info(sub_keywords=("보관", "세탁"))))

    def test_a_safety_check_that_fails_closes_the_request(self):
        original = R.safety.check_text
        R.safety.check_text = lambda texts: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            self.assertIn(R.KIND_SAFETY_STOP, self.refused(build()).kinds)
        finally:
            R.safety.check_text = original
        self.ok(build())


class ImprovementItemsTest(Base):
    def test_each_kind_needs_its_own_numbers_and_is_refused_when_they_are_missing(self):
        for item in (R.Improvement(R.IMP_LENGTH), length_item(add=0), length_item(paragraph_max=10), length_item(target_high=100), length_item(measured=-1), length_item(measured="1420"),
                     length_item(measured=True), R.Improvement(R.IMP_STRUCTURE, measured=2), R.Improvement(R.IMP_TITLE, count=0, title_max=40), R.Improvement(R.IMP_TITLE, count=3, title_max=5),
                     R.Improvement("nonsense"), R.Improvement(5), R.Improvement(R.IMP_TIMING), R.Improvement(R.IMP_FREE), "항목", None):
            refusal = self.refused(build(R.Improvements((item,))))
            self.assertIn(R.KIND_ITEM, refusal.kinds, repr(item))
            self.assertEqual(refusal.of(R.KIND_ITEM)[0].where, "improvement:1")

    def test_one_item_per_kind(self):
        refusal = self.refused(build(R.Improvements((length_item(), length_item(add=100)))))
        self.assertEqual([item.where for item in refusal.of(R.KIND_ITEM)], ["improvement:2"])

    def test_numbers_follow_the_list_order_and_item_specs_match_the_text(self):
        request = self.ok(build(R.TimingSignals(("지금은 12월 초",)), R.Improvements((title_item(), length_item(), intro_item(), structure_item(), timing_item()))))
        self.assertEqual([(spec.number, spec.kind) for spec in request.items], [(1, "title"), (2, "length"), (3, "intro"), (4, "structure"), (5, "timing")])
        for spec in request.items:
            self.assertIn(f"[{spec.number}] ", request.text)
            self.assertIn(f"[[보완 {spec.number}]]", request.text)
            self.assertIn(f"[[끝 {spec.number}]]", request.text)
        self.assertEqual(request.items[1].target_chars, 460)
        self.assertEqual(request.items[1].headings, ("고르는 기준", "관리 방법"))
        self.assertEqual(request.items[0].target_chars, 120)
        self.assertIn("형식([[보완 1]] 부터 [[끝 5]] 까지만 쓰세요)", request.text)

    def test_no_items_and_no_ask_is_nothing_to_improve(self):
        self.assertEqual(self.refused(R.build_request([make_info()])).kinds, (R.KIND_NOTHING,))
        self.assertEqual(self.refused(build(R.Improvements(()))).kinds, (R.KIND_NOTHING,))
        self.assertEqual(self.refused(build(R.Improvements(()), R.UserAsk("   \n  "))).kinds, (R.KIND_NOTHING,))

    def test_an_ask_without_items_becomes_the_free_item(self):
        request = self.ok(build(R.UserAsk("도입부를 더 부드럽게 써 주세요")))
        self.assertEqual([(spec.number, spec.kind) for spec in request.items], [(1, "free")])
        self.assertIn("[1] 사용자 부탁:", request.text)
        self.assertIn('- 사용자 부탁: "도입부를 더 부드럽게 써 주세요"', request.text)

    def test_an_ask_with_items_adds_the_free_item_last_but_not_twice(self):
        request = self.ok(build(R.UserAsk("마무리를 짧게"), R.Improvements((length_item(), intro_item()))))
        self.assertEqual([spec.kind for spec in request.items], ["length", "intro", "free"])
        explicit = self.ok(build(R.UserAsk("마무리를 짧게"), R.Improvements((R.Improvement(R.IMP_FREE), length_item()))))
        self.assertEqual([spec.kind for spec in explicit.items], ["free", "length"])

    def test_a_blank_ask_is_automatic_mode_with_only_the_given_items(self):
        request = self.ok(build(R.UserAsk("  \n "), R.Improvements((intro_item(),))))
        self.assertEqual([spec.kind for spec in request.items], ["intro"])
        self.assertNotIn("사용자 부탁", request.text)

    def test_a_length_item_without_heading_names_asks_for_the_front_line_and_one_with_names_does_not(self):
        bare = self.ok(build(R.Improvements((length_item(headings=()), intro_item())), R.UserAsk("마무리를 짧게")))
        self.assertEqual([spec.headings for spec in bare.items], [(), (), ()])
        self.assertIn(f"소제목 줄은 '소제목: {R.NO_HEADING_TEXT}' 으로 쓰고 문단을 2–3개 더 쓰세요. 한 문단은 3–4문장, 300자 이내입니다.", bare.text)
        self.assertNotIn("아래에 문단을 1–2개씩 더 쓰세요", bare.text)
        named = self.ok(build(R.Improvements((length_item(), intro_item()))))
        self.assertIn("소제목 「고르는 기준」, 「관리 방법」 아래에 문단을 1–2개씩 더 쓰세요.", named.text)
        self.assertNotIn("소제목 줄은", named.text)

    def test_a_length_item_names_at_most_five_valid_headings_once_each(self):
        names = tuple(f"소제목 {n}" for n in range(1, 8))
        request = self.ok(build(R.Improvements((length_item(headings=names + ("소제목 3", "나쁜 <이름>")), intro_item()))))
        self.assertEqual(request.items[0].headings, names[:5])
        self.assertIn("소제목 「소제목 1」, 「소제목 2」, 「소제목 3」, 「소제목 4」, 「소제목 5」 아래에 문단을 1–2개씩 더 쓰세요.", request.text)
        self.assertNotIn("「소제목 6」", request.text)
        self.assertNotIn("나쁜", request.text)

    def test_the_title_item_numbers_are_inclusive_at_the_edges(self):
        for count, cap, ok in ((1, 40, True), (10, 40, True), (11, 40, False), (0, 40, False), (3, 10, True), (3, 200, True), (3, 9, False), (3, 201, False)):
            result = build(R.Improvements((R.Improvement(R.IMP_TITLE, metric="title_count", count=count, title_max=cap),)))
            if ok:
                request = self.ok(result)
                self.assertIn(f"제목 후보 {count}개를 제안하세요. 한 줄에 하나씩 쓰고 각 {cap}자 이내,", request.text, (count, cap))
                self.assertEqual(request.items[0].target_chars, cap * count)
            else:
                self.assertEqual([(item.kind, item.where) for item in self.refused(result).of(R.KIND_ITEM)], [(R.KIND_ITEM, "improvement:1")], (count, cap))

    def test_the_included_line_names_the_numbers_only_when_an_item_has_numbers_and_calls_the_ask_the_prompt(self):
        base = "주제·키워드·말투 안내"
        self.assertEqual(self.ok(build(R.UserAsk("도입부를 더 부드럽게 써 주세요"))).included, (base, "프롬프트"))                     # 사용자 부탁만이면 보완할 수치가 없다
        self.assertEqual(self.ok(build(R.Improvements((intro_item(),)))).included, (base, "보완할 부분의 수치"))
        self.assertEqual(self.ok(build(R.UserAsk("마무리를 짧게"), R.Improvements((length_item(),)))).included, (base, "보완할 부분의 수치", "프롬프트"))
        self.assertEqual(self.ok(build(R.UserAsk("마무리를 짧게"), R.Improvements((R.Improvement(R.IMP_FREE),)))).included, (base, "프롬프트"))      # 사용자 부탁 항목만 있어도 수치는 없다
        self.assertEqual(R.MATERIAL_NAMES[R.MaterialKind.USER_ASK], "프롬프트")

    def test_blocked_kinds_add_one_line_with_names_only(self):
        request = self.ok(build(R.BlockedKinds((rules.CODE_EXPERIENCE, rules.CODE_EXPERIENCE, rules.CODE_UNGROUNDED_NUMBER, "NOT_A_CODE", 5, None)), R.Improvements((length_item(),))))
        lines = request.text.split("\n")
        note = [line for line in lines if line.startswith("지난 답에서 글에 넣지 못한 이유:")]
        self.assertEqual(note, ["지난 답에서 글에 넣지 못한 이유: 직접 써 본 것처럼 쓴 문장, 재료에 없던 숫자. 이번에는 이런 문장을 쓰지 마세요."])
        self.assertLess(lines.index("보완할 부분"), lines.index(note[0]))
        self.assertLess(lines.index(note[0]), [index for index, line in enumerate(lines) if line.startswith("형식(")][0])
        self.assertEqual(sorted(item.where for item in request.dropped), ["blocked:4", "blocked:5", "blocked:6"])
        self.assertIn("관문에 걸린 이유의 이름", request.included)
        self.assertNotIn("지난 답에서", self.ok(build(R.Improvements((length_item(),)))).text)

    def test_every_block_code_has_a_reason_name_and_nothing_else_does(self):
        # AI-4 의 막힘 이유 코드 13개 + 이 패키지(AI-1b)가 더한 막힘 둘(D-1118 ⑫) — 더한 둘은 이름으로 못박아 다른 코드가 슬며시 끼지 못하게 한다(확인 권장 코드는 '넣지 못한 이유' 가 아니라 이름이 없다)
        ai4_block, ai1b_extra = set(rules.BLOCK_CODES), {"HEALTH_CLAIM", "UNGROUNDED_QUOTE"}
        self.assertEqual(set(R.REASON_NAMES), ai4_block | ai1b_extra)
        self.assertEqual(ai1b_extra, set(R.EXTRA_BLOCK_CODES))
        self.assertEqual(ai4_block & ai1b_extra, set())
        self.assertEqual(len(set(R.REASON_NAMES.values())), len(R.REASON_NAMES))
        for name in R.REASON_NAMES.values():
            self.assertNotRegex(name, r"[0-9]")
            self.assertIsNone(R.contact_spans(name) or None)


class UserTextIsVerbatimTest(Base):
    def test_facts_and_ask_go_in_as_written_and_the_spans_point_at_them(self):
        facts = '첫 줄 "인용" 비교\n둘째 줄\t탭 그리고 100% 만족'
        ask = "도입부를\n더 부드럽게 (300자 이하)"
        request = self.ok(build(R.UserFacts(facts), R.UserAsk(ask), R.Improvements((intro_item(),))))
        spans = {name: (start, end) for name, start, end in request.user_spans}
        self.assertEqual(sorted(spans), ["user_ask", "user_facts"])
        self.assertEqual(request.text[spans["user_facts"][0]:spans["user_facts"][1]], facts)
        self.assertEqual(request.text[spans["user_ask"][0]:spans["user_ask"][1]], ask)
        self.assertEqual(request.facts, facts)
        self.assertIn(facts, request.materials_text)
        self.assertIn(ask, request.materials_text)

    def test_spaces_and_blank_lines_around_the_text_are_kept_as_written(self):
        """앱은 사용자가 적은 글을 앞뒤 공백·빈 줄까지 **그대로** 넣는다(다듬어 쓰지 않는다 — 구간이 그 글 전체를 가리킨다). 공백뿐인 글은 '없음' 으로 본다."""
        for facts, ask in (("  앞뒤 공백  ", "  도입부를 부드럽게  "), ("\n빈 줄로 시작\n", "\n\n도입부를\n부드럽게\n\n"), ("\t탭으로 시작\t", " \t 탭과 공백 ")):
            request = self.ok(build(R.UserFacts(facts), R.UserAsk(ask), R.Improvements((intro_item(),))))
            spans = {name: (start, end) for name, start, end in request.user_spans}
            self.assertEqual(request.text[spans["user_facts"][0]:spans["user_facts"][1]], facts, ascii(facts))
            self.assertEqual(request.text[spans["user_ask"][0]:spans["user_ask"][1]], ask, ascii(ask))
            self.assertEqual(request.facts, facts, ascii(facts))
            self.assertIn('- 사용자 부탁: "' + ask + '"', request.text, ascii(ask))
            self.assertIn('- 내가 직접 적은 사실: "' + facts + '"', request.text, ascii(facts))
            self.assertIn(ask, request.materials_text)
            self.assertIn(facts, request.materials_text)
        blank = self.ok(build(R.UserFacts(" \n\t "), R.UserAsk("  \n "), R.Improvements((intro_item(),))))
        self.assertEqual((blank.user_spans, blank.facts), ((), ""))

    def test_a_body_sentence_passed_as_user_text_is_included_as_a_known_limit_and_marked(self):
        request = self.ok(build(R.UserFacts(BODY_CANARY), R.Improvements((intro_item(),))))
        spans = [(start, end) for name, start, end in request.user_spans if name == "user_facts"]
        self.assertEqual(request.text[spans[0][0]:spans[0][1]], BODY_CANARY)

    def test_no_other_body_sentence_can_get_in(self):
        """글 문단 문장을 앱이 채우는 어느 칸에 건네도(소제목 이름 칸·글 정보 칸·금칙·시기·이유 코드·보완 항목 칸) 요청서 글·`넣은 것/뺀 것`·사용자 글 구간·거절 값 어디에도 나오지 않는다."""
        for canary in (CANARY_BODY, LONG_PARAGRAPH):
            request = self.ok(build(R.Structure((canary, "고르는 기준")), R.Taboo((canary,), (canary,)), R.TimingSignals((canary,)), R.BlockedKinds((canary,)),
                                    R.Improvements((length_item(headings=(canary, "고르는 기준")), R.Improvement(R.IMP_INTRO, keyword=canary), title_item())),
                                    info=make_info(sub_keywords=(canary,), blog=canary, audience=canary, tone=canary, post_type=canary)))
            shown = [request.text, request.materials_text, " ".join(request.included), " ".join(request.excluded), repr(request), repr(request.dropped)]
            for text in shown:
                self.assertNotIn(canary[:12], text)
            self.assertEqual(request.user_spans, ())
            self.assertEqual(request.facts, "")
            self.assertGreaterEqual(len(request.dropped), 8)
            for entry in ("topic", "keywords"):
                refusal = self.refused(build(info=make_info(topic=canary) if entry == "topic" else make_info(keywords=(canary,))))
                self.assertNoValue(canary, repr(refusal), str(refusal), str(dataclasses.asdict(refusal)))

    def test_a_short_phrase_in_a_name_slot_is_a_name_and_a_long_sentence_is_not(self):
        """소제목 이름 칸은 60자·이름 글자표까지다 — 그 안의 짧은 말은 이름이므로 받는다(알려진 한계: 사용자가 문장을 소제목에 적어도 앱이 구분하지 못한다). 상한을 넘는 문장·밑줄이 든 표시는 비운다."""
        short = "이불은 겨울에 따뜻해야 합니다"
        request = self.ok(build(R.Structure((short, LONG_PARAGRAPH))))
        self.assertIn("「" + short + "」", request.text)
        self.assertNotIn(LONG_PARAGRAPH[:20], request.text)
        self.assertEqual([item.where for item in request.dropped], ["heading:2"])

    def test_the_ask_cap_is_300_inclusive_and_the_live_check_agrees(self):
        self.ok(build(R.UserAsk("가" * 300)))
        refusal = self.refused(build(R.UserAsk("가" * 301)))
        self.assertEqual([(item.kind, item.where, item.number) for item in refusal.problems if item.kind == R.KIND_ASK_TOO_LONG], [(R.KIND_ASK_TOO_LONG, "user_ask", 301)])
        self.assertEqual(R.check_ask("가" * 300), ())
        self.assertEqual([item.kind for item in R.check_ask("가" * 301)], [R.KIND_ASK_TOO_LONG])
        self.assertEqual([(item.kind, item.number) for item in R.check_ask("가" * 9000)], [(R.KIND_ASK_TOO_LONG, 9000)])
        self.assertEqual(R.check_ask(""), ())
        self.assertEqual(R.check_ask(None), ())
        self.assertEqual(R.check_ask("   "), ())

    def test_the_live_checks_find_the_same_things_as_the_builder(self):
        self.assertEqual({item.kind for item in R.check_ask(GOOGLE_KEY + " " + PHONE)}, {R.KIND_SECRET, R.KIND_CONTACT})
        self.assertEqual({item.kind for item in R.check_user_text("user_facts", WIN_PATH + " " + RESIDENT)}, {R.KIND_LOCAL_PATH, R.KIND_PERSONAL_NUMBER})
        self.assertEqual([item.where for item in R.check_user_text("내 칸", EMAIL)], ["내 칸"])
        self.assertEqual([item.kind for item in R.check_user_text("x", 5)], [R.KIND_MATERIAL])
        self.assertEqual(R.check_user_text("x", None), ())

    def test_marker_shapes_in_user_text_are_refused_so_the_answer_reader_is_not_confused(self):
        for text in ("끝에 [[끝 1]] 이라고 써 줘", "[[보완 2]]", "[[ 보완 ]]", "[[끝]]"):
            refusal = self.refused(build(R.UserAsk(text)))
            self.assertIn(R.KIND_MARKER, refusal.kinds, text)
        self.ok(build(R.UserAsk("대괄호 [참고] 는 괜찮아요")))


class ExamplesFromTheDesignTest(Base):
    """설계서(AI_REQUEST.md 5절) 예시 셋의 구조·필수 문장·금지 요소 — 문장 전체를 박제하지 않는다."""

    def assertSkeleton(self, request):
        lines = request.text.split("\n")
        self.assertEqual(lines[0], R.ROLE_TEXT)
        self.assertEqual(tuple(lines[1:8]), R.FIXED_RULES)
        self.assertEqual(lines[8], "재료")
        self.assertEqual(len(R.FIXED_RULES), 7)
        self.assertEqual([line.split(".")[0] for line in R.FIXED_RULES], ["1", "2", "3", "4", "5", "6", "7"])
        first_format = [index for index, line in enumerate(lines) if line.startswith("형식(")]
        self.assertEqual(len(first_format), 1)
        self.assertLess(lines.index("재료"), lines.index("보완할 부분"))
        self.assertLess(lines.index("보완할 부분"), first_format[0])
        self.assertEqual(lines[-1].startswith("[[끝 "), True)
        return lines

    def test_example_1_not_enough_length(self):
        request = self.ok(build(R.Structure(("고르는 기준", "관리 방법")), R.UserFacts("겨울에는 극세사 이불이 따뜻했다는 메모"), R.Improvements((length_item(),))))
        lines = self.assertSkeleton(request)
        self.assertIn("- 블로그: 네이버 블로그 / 대상 독자: 30대 직장인 / 말투: 친근한 존댓말", lines)
        self.assertIn("- 글 종류: 정보형 / 주제: 겨울 이불 추천 / 핵심 키워드: 「겨울 이불」, 「극세사」 / 보조: 「보관」, 「세탁」", lines)
        self.assertIn("- 지금 소제목: 「고르는 기준」, 「관리 방법」", lines)
        self.assertIn('- 내가 직접 적은 사실: "겨울에는 극세사 이불이 따뜻했다는 메모"', lines)
        self.assertFalse([line for line in lines if line.startswith("- 사용자 부탁")])
        self.assertIn("[1] 분량: 지금 약 1,420자(공백 제외), 목표 1,880–2,600자. 460자 가까이 더해야 합니다.", lines)
        self.assertIn("    소제목 「고르는 기준」, 「관리 방법」 아래에 문단을 1–2개씩 더 쓰세요. 한 문단은 3–4문장, 300자 이내입니다.", lines)
        self.assertEqual(lines[lines.index("형식([[보완 1]] 부터 [[끝 1]] 까지만 쓰세요)"):], ["형식([[보완 1]] 부터 [[끝 1]] 까지만 쓰세요)", "[[보완 1]]", "소제목: (소제목 이름)", "문단: (문단)", "[[끝 1]]"])
        self.assertNotIn(BODY_CANARY, request.text)
        self.assertEqual(request.included, ("주제·키워드·말투 안내", "소제목 이름", "내가 적은 사실", "보완할 부분의 수치"))
        self.assertEqual(request.excluded, ("키·비밀번호", "내 PC 경로", "이름·주소·전화·이메일", "글 원고 전체", "참고 글 원문·제목"))   # 의도적 갱신(D-1173)

    def test_example_2_intro_and_structure(self):
        request = self.ok(build(R.Structure(("고르는 기준",)), R.Improvements((intro_item(), structure_item()))))
        lines = self.assertSkeleton(request)
        self.assertIn("[1] 도입부: 첫 문단을 새로 쓰세요. 2–3문장. 핵심 키워드 「겨울 이불」 가 첫 두 문장 안에 들어가야 하고,", lines)
        self.assertIn("    독자가 이 주제를 찾아보는 상황에서 시작하세요. 인사말로 시작하지 마세요.", lines)
        self.assertIn("[2] 구조: 소제목이 2개뿐입니다. 4개 이상이 되도록 소제목 이름 2개와", lines)
        self.assertIn("    각 소제목 아래 문단 1개씩을 제안하세요. 목록이 필요하면 항목 3–5개로 쓰세요(항목마다 한 문장).", lines)
        tail = lines[lines.index("형식([[보완 1]] 부터 [[끝 2]] 까지만 쓰세요)"):]
        self.assertEqual(tail, ["형식([[보완 1]] 부터 [[끝 2]] 까지만 쓰세요)", "[[보완 1]]", "소제목: (없음)", "문단: (문단)", "[[끝 1]]", "[[보완 2]]", "소제목: (소제목 이름)", "문단: (문단)", "[[끝 2]]"])
        self.assertEqual(request.items[1].headings, ("고르는 기준",))

    def test_example_3_time_signals_without_any_external_data(self):
        lines_in = ("지금은 12월 초(겨울 시작)", "이 주제는 11–2월에 관심이 몰립니다(후보의 계절성)", "같은 주제로 쓴 마지막 글은 94일 전입니다")
        request = self.ok(build(R.TimingSignals(lines_in), R.Improvements((timing_item(),))))
        lines = self.assertSkeleton(request)
        self.assertEqual([line for line in lines if line.startswith("- 시기 신호: ")], ["- 시기 신호: " + line for line in lines_in])
        self.assertIn("[1] 시기: 도입부 앞에 지금 시기에 맞는 상황 설명 2문장을 더하세요. 날짜·통계·가격·뉴스 언급 금지.", lines)
        self.assertIn(R.FIXED_RULES[6], lines)
        self.assertEqual(lines[-4:], ["[[보완 1]]", "소제목: (없음)", "문단: (문단)", "[[끝 1]]"])
        self.assertEqual(self.refused(build(R.Improvements((timing_item(),)))).of(R.KIND_ITEM)[0].where, "improvement:1")

    def test_title_and_free_items_have_their_own_blocks(self):
        request = self.ok(build(R.UserAsk("마무리를 짧게"), R.Improvements((title_item(),))))
        lines = self.assertSkeleton(request)
        self.assertIn("[1] 제목 후보: 제목 후보 3개를 제안하세요. 한 줄에 하나씩 쓰고 각 40자 이내,", lines)
        self.assertIn("    핵심 키워드 「겨울 이불」 를 앞쪽에 넣으세요. 과장하거나 낚는 표현은 쓰지 마세요.", lines)
        tail = lines[lines.index("[[보완 1]]"):]
        self.assertEqual(tail[:4], ["[[보완 1]]", "목록: (제목 후보)", "목록: (제목 후보)", "[[끝 1]]"])
        self.assertEqual(tail[4:], ["[[보완 2]]", "소제목: (소제목 이름)", "문단: (문단)", "[[끝 2]]"])

    def test_the_fixed_text_never_contains_forbidden_elements(self):
        request = self.ok(build(R.Improvements((intro_item(),))))
        fixed = "\n".join(request.text.split("\n")[:9])
        for needle in ("http", "www.", "```", "**", "|"):
            self.assertNotIn(needle, request.text)
        self.assertEqual(request.text.count("[["), 2 + 2 * len(request.items))                    # 형식 줄의 처음·끝 표지 둘 + 항목마다 시작·끝 표지(고정 지침 4 는 '대괄호' 라는 말만 쓴다)
        self.assertIn("대괄호", fixed)
        self.assertNotIn("[[", fixed)


class DeterminismAndTotalityTest(Base):
    def test_the_same_materials_give_the_same_bytes(self):
        pieces = [make_info(), R.Structure(("고르는 기준",)), R.UserFacts("메모"), R.Improvements((length_item(), intro_item()))]
        first = self.ok(R.build_request(pieces))
        second = self.ok(R.build_request(list(pieces)))
        self.assertEqual(first.text.encode("utf-8"), second.text.encode("utf-8"))
        self.assertEqual(first, second)
        self.assertEqual(R.build_request(pieces, local_paths=["C:/data/app"]).text, first.text)

    def test_nothing_the_caller_passes_raises(self):
        rng = random.Random(1234)
        atoms = [None, 0, -1, 10 ** 12, 1.5, float("nan"), True, "", " ", "가" * 500, "a\nb", b"x", [], [[]], (None,), {"a": 1}, object(), ZWSP, "[[끝 1]]", GOOGLE_KEY, "x" * 9000]
        classes = [R.PostInfo, R.Structure, R.Taboo, R.UserFacts, R.UserAsk, R.TimingSignals, R.BlockedKinds, R.Improvements, R.Improvement]
        for _ in range(250):
            materials = []
            for cls in rng.sample(classes[:-1], rng.randint(0, 5)):
                try:
                    fields = dataclasses.fields(cls)
                    materials.append(cls(**{field.name: rng.choice(atoms) if rng.random() < 0.7 else rng.choice([atoms[:3], tuple(atoms[3:6]), ["가나", None]]) for field in fields}))
                except TypeError:
                    pass
            if rng.random() < 0.4:
                materials.append(R.Improvements(tuple(R.Improvement(**{field.name: rng.choice(atoms + list(R.IMPROVEMENT_KINDS)) for field in dataclasses.fields(R.Improvement)}) for _ in range(rng.randint(0, 3)))))
            result = R.build_request(materials if rng.random() < 0.95 else rng.choice(atoms), local_paths=rng.choice([(), None, [], ["abcd"], 5, "C:/x"]), safety_stop=rng.choice([False, True, None, "x"]))
            self.assertIsInstance(result, (R.Request, R.Refusal))
            self.assertIsInstance(repr(result), str)
            if isinstance(result, R.Request):
                self.assertIsNone(R.recheck(result))

    def test_scan_text_on_something_that_is_not_text_is_a_material_problem_at_that_place(self):
        for value in (123, b"abc", None, ["가"], object()):
            self.assertEqual(R.scan_text("topic", value), (R.Problem(R.KIND_MATERIAL, "topic"),), repr(type(value)))
        self.assertEqual(R.scan_text("topic", "평범한 글"), ())

    def test_recheck_never_raises_and_finds_new_problems_in_the_final_text(self):
        request = self.ok(build(R.Improvements((intro_item(),))))
        self.assertIsNone(R.recheck(request))
        tampered = dataclasses.replace(request, text=request.text + "\n" + GOOGLE_KEY + " " + PHONE)
        refusal = R.recheck(tampered)
        self.assertEqual(set(refusal.kinds), {R.KIND_SECRET, R.KIND_CONTACT})
        self.assertEqual({item.where for item in refusal.problems}, {"request"})
        self.assertNoValue(GOOGLE_KEY, repr(refusal), str(refusal))
        self.assertEqual(R.recheck("문자열").kinds, (R.KIND_MATERIAL,))
        self.assertEqual(R.recheck(None).kinds, (R.KIND_MATERIAL,))
        long_text = dataclasses.replace(request, text="가" * (R.MAX_REQUEST_CHARS + 1))
        self.assertEqual(R.recheck(long_text).kinds, (R.KIND_TOO_LONG,))
        self.assertEqual(R.recheck(request, local_paths=5), None)

    def test_a_request_can_only_be_made_by_build_request(self):
        request = self.ok(build(R.Improvements((intro_item(),))))
        fields = {field.name: getattr(request, field.name) for field in dataclasses.fields(request) if field.name != "_made"}
        with self.assertRaises(TypeError):
            R.Request(**fields)
        with self.assertRaises(TypeError):
            R.Request(**fields, _made=object())
        with self.assertRaises(dataclasses.FrozenInstanceError):
            request.text = "다른 글"

    def test_the_fixed_request_text_passes_its_own_final_checks_for_every_kind(self):
        everything = self.ok(build(R.Structure(("고르는 기준",)), R.Taboo(("최저가",), ("정치",)), R.UserFacts("메모"), R.UserAsk("부탁"), R.TimingSignals(("지금은 12월 초",)), R.BlockedKinds(tuple(R.REASON_NAMES)),
                                   R.Improvements((length_item(), intro_item(), structure_item(), title_item(), timing_item()))))
        self.assertLess(len(everything.text), R.MAX_REQUEST_CHARS)
        self.assertIsNone(R.recheck(everything))
        self.assertEqual(len(everything.items), 6)


class PrivacyOfOutputsTest(Base):
    """P8 — 요청서·사용자 글·걸린 값의 원문은 `repr`·예외·로그·출력에 없다."""

    def test_reprs_and_logs_and_prints_carry_no_original_text(self):
        secret_ask = "내 부탁 " + GOOGLE_KEY
        plain_ask = "겨울 이불 이야기를 조금만 더 부드럽게 해 주세요"
        facts = "비밀 메모 문장 하나"
        out, err = io.StringIO(), io.StringIO()
        with self.assertNoLogs(level="DEBUG"), redirect_stdout(out), redirect_stderr(err):
            refusal = build(R.UserAsk(secret_ask))
            request = build(R.UserAsk(plain_ask), R.UserFacts(facts), R.Improvements((intro_item(),)))
            values = [R.UserAsk(plain_ask), R.UserFacts(facts), make_info(), R.Structure(("고르는 기준",)), R.Taboo(("최저가",)), R.TimingSignals(("지금은 12월 초",)), R.BlockedKinds(("EXPERIENCE_CLAIM",)),
                      R.Improvements((intro_item(),)), intro_item(), request.items[0]]
            shown = [repr(item) + str(item) for item in values] + [repr(request), str(request), repr(refusal), str(refusal), repr(refusal.problems), repr(request.items), str(dataclasses.asdict(refusal))]
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        for piece in (plain_ask, facts, "겨울 이불 추천", "고르는 기준", "최저가", "지금은 12월 초"):
            for text in shown:
                self.assertNotIn(piece, text)
        for text in shown:
            self.assertNotIn(GOOGLE_KEY, text)
            self.assertNotIn(GOOGLE_KEY[:10], text)
        self.assertEqual(repr(request), f"Request(chars={len(request.text)}, items={len(request.items)})")
        self.assertRegex(repr(refusal), r"^Refusal\(kinds=\('secret',\), problems=\d+\)$")

    def test_exception_messages_carry_no_original_text(self):
        request = self.ok(build(R.UserAsk("아무도 모르는 부탁 문장"), R.Improvements((intro_item(),))))
        with self.assertRaises(TypeError) as caught:
            R.Request(**{field.name: getattr(request, field.name) for field in dataclasses.fields(request) if field.name != "_made"})
        self.assertNotIn("아무도 모르는", str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            R.Refusal(())
        self.assertNotIn("부탁", str(caught.exception))

    def test_refusal_helpers_report_kinds_and_counts_only(self):
        refusal = self.refused(build(R.UserFacts(GOOGLE_KEY + " " + PHONE + " " + EMAIL)))
        self.assertEqual(set(refusal.kinds), {R.KIND_SECRET, R.KIND_CONTACT})
        self.assertEqual(refusal.count(R.KIND_CONTACT), 2)
        self.assertEqual(refusal.count(), len(refusal.problems))
        self.assertTrue(all(isinstance(item, R.Problem) for item in refusal.problems))
        self.assertEqual(set(R.PROBLEM_LABELS), set(R.PROBLEM_KINDS))
        self.assertTrue(set(R.SENSITIVE_KINDS) <= set(R.PROBLEM_KINDS))


if __name__ == "__main__":
    unittest.main()
