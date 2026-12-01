"""공백 자리 눈 시험(SECSEP3, 결정 D-822) — 글자 그대로의 공백을 요구하는 모양(개인 키 머리말 `BEGIN` + 공백 + `PRIVATE KEY`·`Bearer` + 공백 + 값·`Basic` + 공백 + 값·이름 낱말 + 공백 + 값)에서 그 공백 자리를
숨은 글자(ZWSP·WJ·BOM·소프트 하이픈·한글 채움 글자·점자 빈칸 …)가 대신한 글. 독립 검증 S 의 탐침 `p12`·`p13`: 다섯 형식 × 네 글자 전부 가리기가 새고 진짜 올리기 관문이 통과시켰다(개인 키 본문이 그대로 나갈 수 있다).

지키는 것:
  1) **같은 입력에서 같은 판정**: 모양 × 숨은 글자(네 표본 + 엔진이 지우는 모든 범주의 대표를 코드에서 뽑은 것) × 덩어리 길이(1·2·5·20) × 이웃(숨은 글자만·진짜 공백이 앞·뒤·양쪽) — 엔진 다섯 입구(`mask`·`safe_detail`·`display_text`·
     `has_key_shape`·`has_key_shape_anywhere`)와 올리기 직전 관문(`secret_labels`)·진짜 올리기 관문(`run_gates`)·Blogger 보내기 직전 검사(`check_post`, 원고와 HTML 둘 다)·글 미리보기·`would_be_masked`·진짜 가져오기가
     **같은 글의 진짜 공백판과 같은 판정**이다(막힌 모양은 막히고 마스크 전용 규칙은 같은 마스크 글이 나온다). 공백 자리 하나를 숨은 글자 덩어리가 대신하면 길이가 몇이든 지운 자리 하나로 읽는다.
  2) **빠짐없는 목록**: 글자 그대로의 공백을 요구하는 정규식을 파이썬 `re` 파서로 앱 전체에서 뽑고(`SpaceRuleListTest`) 모두가 틈 눈이 덮는 것·공백으로 읽은 글이 덮는 것·알려진 한계(이유) 셋 가운데 하나다 — 새 규칙이 공백을 요구하게 되면 빨개진다.
  3) **평범한 글은 한 글자도 바뀌지 않는다**: 정당한 숨은 글자(ZWJ 이모지·변형 선택자·페르시아어 ZWNJ·한글 ZWNJ·소프트 하이픈·맨 앞 BOM·방향 제어)가 든 글과 이름 낱말이 숨은 글자 곁에 있는 평범한 글.
  4) **섞인 모양**: 공백 자리 둘레에 낱말 안쪽의 숨은 글자·값 속의 숨은 글자·낱말에 붙은 앞붙임이 함께 있어도 같다 — 틈 눈은 틈 자리만 풀고 나머지 숨은 글자는 지운 글 그대로다.
  5) **병적 입력**: 6,400·64,000자에서 선형(숨은 글자만 반복·`-----BEGIN` + 숨은 글자 반복·`Bearer` + 숨은 글자 반복·이름 + 숨은 글자 + 짧은 값 반복·키 글자 사이사이 숨은 글자 …).
  6) **숨은 글자 집합은 한 곳**(`security/mask.py` 의 `_INVISIBLE`·`_HIDDEN`·`_strip_invisible`)에서만 만든다 — 새 코드에 복제본이 없다.
  7) **공백 모양 글자(범주 Zs — NBSP·U+1680·전각 공백 …)**는 숨은 글자가 아니다: 올리기 직전 관문의 '공백으로 읽은 글'은 이 글자도 읽어 막고(기준에서는 U+1680 이 개인 키 머리말을 통과시켰다), 가리기 엔진은 읽지 않는다(알려진 한계 — `KnownLimitsTest`).
  8) **후보 예산·긴 글**: 받지 않는 후보가 병적으로 많아도 이음 눈과 같은 예산으로 끝나고(`GapBudgetTest`), 20만 자 넘는 글의 창 경계·아주 긴 숨은 글자 덩어리도 놓치지 않는다(`LongTextTest`).
가짜 비밀은 모두 실행할 때 조각을 이어 붙여 만들고 `CANARY_` 로 시작한다. 네트워크·실제 비밀 없이 돈다.
"""
import base64
import collections
import contextlib
import dataclasses
import inspect
import random
import re
import sys
import tempfile
import time
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan_samples as S  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.content.model import ContentProject  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.publish import pages as publish_pages  # noqa: E402
from chanceblog_desktop.render.pages import render_pages_post  # noqa: E402
from chanceblog_desktop.security import mask as engine, scan, shape  # noqa: E402
from chanceblog_desktop.security.boundary import mask_block  # noqa: E402
from chanceblog_desktop.service import gate  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import post_rules, posts  # noqa: E402
from chanceblog_desktop.ui.core.text import display_text  # noqa: E402

try:
    from re import _constants as sre_constants, _parser as sre_parse  # noqa: E402  (3.11 이상)
except ImportError:  # pragma: no cover  (3.10)
    import sre_constants
    import sre_parse

SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
CANARY = "CANARY_"
ZW = chr(0x200B)
RUNS = (1, 2, 5, 20)                                                                       # 숨은 글자 덩어리 길이
NEIGHBORS = ("only", "space_before", "space_after", "space_both", "hidden_space_hidden")  # 이웃 — 숨은 글자만·진짜 공백이 앞·뒤·양쪽·숨은 글자 사이
FOUR = (("ZWSP", 0x200B), ("WJ", 0x2060), ("BOM", 0xFEFF), ("SHY", 0x00AD))                # 독립 검증 S 의 표본 넷(`p12`)
HEAVY = FOUR + (("HANGUL_FILLER", 0x3164), ("BRAILLE", 0x2800))                            # 올리기 관문·Blogger·미리보기처럼 무거운 길에 거는 글자(다른 이유로 막히지 않는 것 — 방향 제어·제어 문자는 따로)
CONVERTER_ERASED = (("VT", 0x0B), ("DEL", 0x7F), ("PUA", 0xE000))                          # Blogger 변환기가 지우는 글자
LIMIT_SECONDS = 10.0                                                                       # 멈춤을 알아채는 안전망일 뿐이다(이 PC 에서 가장 느린 병적 입력이 0.3초) — 진짜 판정은 성장 비율(`PerformanceTest.GROWTH_LIMIT`)과 일의 양 세기다
SOURCES = {"mask": ROOT / "src" / "chanceblog_desktop" / "security" / "mask.py", "pages": ROOT / "src" / "chanceblog_desktop" / "publish" / "pages.py"}
BLOGGER_FLOW = ROOT / "src" / "chanceblog_desktop" / "service" / "blogger_flow.py"
BLOGGER_CONVERTER = ROOT / "src" / "chanceblog_desktop" / "render" / "blogger.py"
BLOGGER_CODES = ("SECRET_IN_TEXT_BLOCKED", "SECRET_SHAPE_FOUND")


def label(code):
    return f"U+{code:04X}"


def canary(length=30, shift=3):
    """`CANARY_` 로 시작하고 영문과 숫자가 모두 든 가짜 값(이름 뒤 값 규칙의 모양 조건 — 열여섯 글자 이상·숫자와 글자)."""
    return CANARY + S.body(length, S.ALNUM, shift) + "9"


def basic_value():
    """`Basic` 뒤에 오는 가짜 자격 증명 — `CANARY_` 로 시작하는 글을 base64 로 쓴 것(끝에 맞춤 `=` 가 있다)."""
    return base64.b64encode((CANARY + "user:" + S.body(16, S.ALNUM, 5)).encode()).decode()


def hidden(output, secret):
    """출력에 비밀의 연속 여섯 글자가 하나도 없는가(실패 출력에 비밀을 찍지 않으려고 불리언만)."""
    return not S.leaked(output, secret, 6)


Form = collections.namedtuple("Form", "name segments secret equal blocks")


def forms():
    """공백을 요구하는 모양 — `segments` 사이사이가 공백 자리(틈)다. `equal`: 숨은 글자판의 가린 글이 진짜 공백판의 가린 글과 글자까지 같아야 하나(틈 하나뿐이고 낱말이 붙지 않는 모양).
    `blocks`: 진짜 공백판을 올리기 직전 관문이 막는 모양(개인 키 머리말·`Bearer` — 이름 뒤 값과 `Basic` 은 가리기 전용 규칙이다)."""
    value, secret_body, basic = canary(30, 3), canary(64, 1), basic_value()
    end = "\n-----END PRIVATE KEY-----"
    rows = [
        Form("bearer", ("Bearer", value), value, True, True),
        Form("basic", ("Basic", basic), basic, True, False),
        Form("password", ("password", value), value, True, False),
        Form("passwd", ("passwd", value), value, True, False),
        Form("credential", ("credential", value), value, True, False),
        Form("token", ("token", value), value, True, False),
        Form("secret", ("secret", value), value, True, False),
        Form("sessionid", ("sessionid", value), value, True, False),
        Form("api key", ("api", "key", value), value, False, False),
        Form("client secret", ("client secret", value), value, True, False),
        Form("client+secret", ("client", "secret", value), value, False, False),
        Form("pem BEGIN|PRIVATE KEY", ("-----BEGIN", "PRIVATE KEY-----\n" + secret_body + end), secret_body, True, True),
        Form("pem BEGIN PRIVATE|KEY", ("-----BEGIN PRIVATE", "KEY-----\n" + secret_body + end), secret_body, True, True),
        Form("pem both gaps", ("-----BEGIN", "PRIVATE", "KEY-----\n" + secret_body + end), secret_body, True, True),
        Form("pem END|PRIVATE KEY", ("-----BEGIN" + " PRIVATE KEY-----\n" + secret_body + "\n-----END", "PRIVATE KEY-----"), secret_body, False, True),
        Form("pgp KEY|BLOCK", ("-----BEGIN PGP PRIVATE KEY", "BLOCK-----\n" + secret_body + "\n-----END PGP PRIVATE KEY BLOCK-----"), secret_body, True, True),
        Form("pem all gaps", ("-----BEGIN", "RSA", "PRIVATE", "KEY-----\n" + secret_body + "\n-----END", "RSA", "PRIVATE", "KEY-----"), secret_body, True, True),
    ]
    for kind in ("RSA", "EC", "OPENSSH", "DSA", "ENCRYPTED"):
        rows.append(Form("pem BEGIN|" + kind, ("-----BEGIN", kind + " PRIVATE KEY-----\n" + secret_body + "\n-----END " + kind + " PRIVATE KEY-----"), secret_body, True, True))
    return tuple(rows)


def inner_separator_limit(form, neighbor):
    """알려진 한계(`KnownLimitsTest`) — 이름 안쪽 선택 구분자(`api` + 공백 + `key` 의 문자 모음 한 칸) 자리에 공백 + 숨은 글자 + 공백(공백 둘)이 온 모양. 진짜 공백 둘(`api  key`)도 `mask` 가 같은 판정이라 일관성 표에서 뺀다."""
    return form.name == "api key" and neighbor == "space_both"


def sep_of(char, run, neighbor):
    middle = char * run
    return {"only": middle, "space_before": " " + middle, "space_after": middle + " ", "space_both": " " + middle + " ", "hidden_space_hidden": middle + " " + middle}[neighbor]


def join(segments, seps):
    """`segments` 사이사이(틈)를 `seps` 로 이은 글 — `seps` 가 글 하나면 모든 틈에 같은 것을, 목록이면 틈마다 차례로."""
    seps = [seps] * (len(segments) - 1) if isinstance(seps, str) else list(seps)
    out = [segments[0]]
    for sep, segment in zip(seps, segments[1:]):
        out += [sep, segment]
    return "".join(out)


def wrap(piece):
    return "앞 " + piece + " 뒤"


_REPRESENTATIVES = None


def representatives():
    """엔진이 지우는 글자(`_strip_invisible` — 단일 출처) 가운데 범주별 대표 — 코드 포인트 전체를 훑어 `unicodedata` 범주로 묶고, 범주마다 처음·끝·고르게 떨어진 몇 개와 널리 쓰이는 글자를 고른다.
    돌려주는 것: [(이름, 코드 포인트)] — 이름은 범주와 코드 포인트다(`Cf` U+200B). 줄바꿈·탭은 엔진이 두므로 빠진다."""
    global _REPRESENTATIVES
    if _REPRESENTATIVES is None:
        groups = {}
        for code in range(0x110000):
            char = chr(code)
            if char in "\n\r\t":
                continue
            category = unicodedata.category(char)
            if category in engine._HIDDEN:
                groups.setdefault(category, []).append(code)
            elif engine._INVISIBLE.match(char):
                groups.setdefault("범위만", []).append(code)
        picked = {}
        for category, codes in groups.items():
            chosen = {codes[0], codes[-1], codes[len(codes) // 2]} | {codes[(len(codes) - 1) * step // 6] for step in range(1, 6)}
            for code in chosen:
                picked[code] = category
        for code in (0x200B, 0x200C, 0x200D, 0x200E, 0x2060, 0x2062, 0xFEFF, 0xAD, 0x34F, 0x61C, 0x115F, 0x1160, 0x3164, 0xFFA0, 0x17B4, 0x2800, 0x180E, 0xFE0F, 0xE0100, 0xE0020, 0x202E, 0x2066, 0x85, 0x2028, 0x2029, 0x0B, 0x0C, 0x1C, 0x7F, 0xE000):
            assert engine._strip_invisible("a" + chr(code) + "b") == "ab", label(code)
            picked.setdefault(code, unicodedata.category(chr(code)))
        _REPRESENTATIVES = tuple(sorted((f"{category} {label(code)}", code) for code, category in picked.items()))
    return _REPRESENTATIVES


def usable_in_documents(code):
    """엔진 밖의 길(올리기 관문·미리보기·Blogger)에 글자 하나를 실을 수 있는가 — 대용 글자(Cs)는 UTF-8 로 쓸 수 없다."""
    return unicodedata.category(chr(code)) != "Cs"


def render(body):
    project = ContentProject.new("제목", body, now="2026-11-02T00:00:00Z")
    return render_pages_post(project, category=ss.KO_PARAMS.category, lang="ko", image_url=ss.KO_PARAMS.image_url, tags=ss.KO_PARAMS.tags, now=ss.NOW).text


def gate_codes(piece):
    """진짜 올리기 관문(`run_gates`)이 이 조각을 든 글에 낸 사유 코드(렌더가 거절하면 ('렌더거절',)) — 관문이 막지 않으면 빈 튜플."""
    try:
        report = gate.run_gates(render(ss.ko_text(extra="값은 " + piece + "\n입니다.")))
    except AppError:
        return ("렌더거절",)
    return report.codes()


def preview_text(markdown):
    return "\n".join(block.text for block in post_rules.build_preview(markdown).blocks)


class GapEyeMatrixTest(unittest.TestCase):
    """엔진 입구들 — 모양 × 숨은 글자 × 덩어리 길이 × 이웃. 숨은 글자판이 진짜 공백판과 같은 판정이다."""

    @staticmethod
    def real_of(form, neighbor="only"):
        """같은 글의 진짜 공백판 — 공백 자리 하나를 숨은 글자 덩어리가 대신하든 곁에 진짜 공백이 붙든(앞·뒤·양쪽) 숨은 글자 사이에 공백이 끼든 공백 한 칸으로 읽는다(`neighbor` 는 부르는 곳의 설명용이다)."""
        return wrap(join(form.segments, " "))

    def test_every_form_with_every_representative_character_run_and_neighbor_is_masked_like_the_real_space_form(self):
        failures, count = [], 0
        for form in forms():
            self.assertTrue(hidden(engine.mask(self.real_of(form, "only")), form.secret), form.name + ": 진짜 공백판이 가려진다 — 이 시험이 빈 시험이 아니다")
            for neighbor in NEIGHBORS:
                if inner_separator_limit(form, neighbor):
                    continue
                real = self.real_of(form, neighbor)
                real_masked, real_shape = engine.mask(real), engine.has_key_shape(real)
                self.assertTrue(hidden(real_masked, form.secret), form.name)
                for name, code in representatives():
                    for run in RUNS:
                        text = wrap(join(form.segments, sep_of(chr(code), run, neighbor)))
                        masked = engine.mask(text)
                        count += 1
                        bad = []
                        if not hidden(masked, form.secret):
                            bad.append("mask 누출")
                        elif form.equal and (masked != real_masked if not (chr(code).isspace() or neighbor in ("space_both", "hidden_space_hidden")) else " ".join(masked.split()) != " ".join(real_masked.split())):
                            bad.append("가린 글이 진짜 공백판과 다르다")                      # 공백으로 읽히는 줄 구분 글자·곁의 진짜 공백은 공백이 남을 수 있다(SECSEP2 의 원문 눈은 같은 길이의 공백으로 바꾼다) — 공백만 접어 견준다
                        if engine.has_key_shape(text) != real_shape:
                            bad.append("has_key_shape 가 진짜 공백판과 다르다")
                        if bad:
                            failures.append((form.name, name, run, neighbor, bad))
        self.assertGreater(count, 12_000)
        self.assertEqual(failures[:12], [], f"{len(failures)}건이 새거나 진짜 공백판과 다르다")

    def test_the_other_engine_doors_and_the_gate_name_agree_with_the_real_space_form(self):
        """`safe_detail`·`display_text`·`has_key_shape_anywhere`·`secret_labels`·`mask_block`·`would_be_masked` 도 같은 판정이고, `secret_labels` 는 이름까지 진짜 공백판과 같다(공백으로 읽은 글이 정본 패턴·저장 검사에 걸린다)."""
        failures = []
        for form in forms():
            self.assertEqual(bool(publish_pages.secret_labels(self.real_of(form))), form.blocks, form.name + ": 진짜 공백판을 올리기 관문이 막는지가 표와 같다")
            for neighbor in NEIGHBORS:
                if inner_separator_limit(form, neighbor):
                    continue
                real = wrap(join(form.segments, "  " if neighbor == "space_both" else " "))             # 곁에 진짜 공백이 양쪽으로 붙으면 지운 글에는 공백이 둘이다 — 이름(어느 눈이 찾았나)은 그 글의 이름과 같다
                real_labels = publish_pages.secret_labels(real)
                self.assertEqual(bool(real_labels), form.blocks, form.name + " " + neighbor)
                for name, code in FOUR + HEAVY[4:] + (("NEL", 0x85),):
                    for run in (1, 5):
                        text = wrap(join(form.segments, sep_of(chr(code), run, neighbor)))
                        bad = []
                        for door, output in (("safe_detail", engine.safe_detail(text)), ("display_text", display_text(text, 4000)), ("mask_block", mask_block(text))):
                            if not hidden(output, form.secret):
                                bad.append(door)
                        if engine.has_key_shape_anywhere(text) != engine.has_key_shape_anywhere(self.real_of(form)):
                            bad.append("has_key_shape_anywhere")
                        if publish_pages.secret_labels(text) != real_labels:
                            bad.append("secret_labels 이름")
                        if post_rules.would_be_masked(text) != post_rules.would_be_masked(self.real_of(form)):
                            bad.append("would_be_masked")
                        if bad:
                            failures.append((form.name, name, run, neighbor, bad))
        self.assertEqual(failures[:12], [], f"{len(failures)}건이 진짜 공백판과 다르다")

    def test_the_masked_text_is_idempotent_and_has_one_marker_per_secret_and_no_hidden_character(self):
        for form in forms():
            for name, code in FOUR + HEAVY[4:]:
                text = wrap(join(form.segments, chr(code) * 5))
                masked = engine.mask(text)
                with self.subTest(form=form.name, char=name):
                    self.assertEqual(engine.mask(masked), masked, "다시 가려도 같다")
                    self.assertEqual(masked.count("[가림"), 1, "표지는 비밀마다 하나")
                    self.assertEqual(engine._strip_invisible(masked), masked, "가린 글에 숨은 글자가 없다")
                    self.assertTrue(masked.startswith("앞 "), "앞 글은 그대로")
                    self.assertTrue(masked.endswith(" 뒤") or "END" in form.name, "둘레 글은 그대로 — 꼬리 줄의 공백 자리를 숨은 글자가 대신한 모양만 글 끝까지 가려진다(막는 쪽: 꼬리를 못 알아봐 글 끝까지 가리는 예전 규칙 그대로)")

    def test_the_gap_between_a_name_and_its_value_closes_for_every_character_the_engine_erases_and_not_only_the_four_samples(self):
        """코드에서 뽑은 대표(범주별 — 서식·제어·대용·사용자 지정·줄/문단 구분과 범위로만 지우는 한글 채움·점자 빈칸·변형 선택자·태그)가 모두 공백 자리를 대신해도 가려진다."""
        reps = representatives()
        self.assertGreater(len(reps), 40)
        groups = {name.split(" ")[0] for name, _code in reps}
        self.assertTrue({"Cf", "Cc", "Cs", "Co", "Zl", "Zp", "범위만"} <= groups, "엔진이 지우는 모든 범주의 대표가 있어야 한다")
        value = canary()
        for name, code in reps:
            for lead in ("Bearer", "password", "-----BEGIN PRIVATE"):
                tail = "KEY-----\n" + value + "\n-----END PRIVATE KEY-----" if lead.startswith("-----") else value
                with self.subTest(char=name, lead=lead):
                    self.assertTrue(hidden(engine.mask(wrap(lead + chr(code) + tail)), value))

    def test_a_secret_at_the_very_start_or_end_of_the_text_is_masked_to_its_last_character_like_the_real_space_form(self):
        """글 맨 앞·맨 끝(뒤에 낱말이 없고 숨은 글자만 남는 경우까지) — 틈 눈이 글의 마지막 글자를 빼놓고 보면 값의 끝 한 글자가 가림 표지 뒤에 남는다. 가린 글이 진짜 공백판과 글자까지 같아야 한다(숨은 글자는 가린 글에 남지 않는다)."""
        failures, count = [], 0
        for form in forms():
            real = join(form.segments, " ")
            for name, code in FOUR:
                hid = join(form.segments, chr(code))
                for before, after in (("", ""), ("앞 ", ""), ("", " 뒤"), (chr(code), ""), ("", chr(code) * 3), ("앞 ", chr(code))):
                    masked = engine.mask(before + hid + after)
                    count += 1
                    if not hidden(masked, form.secret):
                        failures.append((form.name, name, before, after, "누출"))
                    elif form.equal and masked != engine.mask(before.replace(chr(code), "") + real + after.replace(chr(code), "")):
                        failures.append((form.name, name, before, after, "진짜 공백판과 다름"))
        self.assertGreater(count, 500)
        self.assertEqual(failures[:12], [], f"{len(failures)}건이 새거나 진짜 공백판과 다르다")


class BlockedPathsTest(unittest.TestCase):
    """일관성 표의 무거운 길 — 진짜 올리기 관문·Blogger 보내기 직전 검사·글 미리보기·진짜 가져오기. 숨은 글자판이 진짜 공백판과 같은 판정(막힘·거절·누출 0)이다."""

    def test_the_real_publish_gate_blocks_what_it_blocked_with_a_real_space_and_passes_what_it_passed(self):
        failures, count = [], 0
        for form in forms():
            real = join(form.segments, " ")
            real_codes = gate_codes(real)
            self.assertEqual("SECRET_IN_TEXT_BLOCKED" in real_codes, form.blocks, form.name + ": 진짜 공백판의 관문 판정이 표와 같다")
            for name, code in HEAVY:
                for run in (1, 5):
                    for neighbor in ("only", "space_both", "hidden_space_hidden"):
                        piece = join(form.segments, sep_of(chr(code), run, neighbor))
                        codes = gate_codes(piece)
                        count += 1
                        if ("SECRET_IN_TEXT_BLOCKED" in codes) != form.blocks or (("렌더거절" in codes) != ("렌더거절" in real_codes)):
                            failures.append((form.name, name, run, neighbor, codes))
        self.assertGreater(count, 300)
        self.assertEqual(failures[:12], [], f"{len(failures)}건이 진짜 공백판과 다른 관문 판정이다")

    def test_the_blogger_send_check_reads_the_html_and_the_source_each_alone(self):
        """보내기 직전 검사는 HTML 과 원고를 따로 본다 — 한쪽이 깨끗해도 다른 쪽에 공백 자리를 숨은 글자가 대신한 모양이 있으면 막는다(어느 한쪽을 관문에 안 건네면 빨개진다). 깨끗한 글은 통과한다(빈 시험 방지)."""
        render_post, flow = self.blogger_path()
        clean = self.blogger_project("깨끗한 글")
        post = render_post(clean, "ko", tags=("에너지",))
        flow.check_post(post, clean, ())
        checked = 0
        for form in forms():
            if not form.blocks:
                continue
            for name, code in FOUR:
                piece = join(form.segments, chr(code))
                with self.subTest(form=form.name, char=name, side="HTML 만"):
                    with self.assertRaises(AppError) as raised:
                        flow.check_post(dataclasses.replace(post, html=post.html + "<p>" + piece + "</p>"), clean, ())
                    self.assertIn(raised.exception.code, BLOGGER_CODES)
                with self.subTest(form=form.name, char=name, side="원고만"):
                    with self.assertRaises(AppError) as raised:
                        flow.check_post(post, self.blogger_project(piece), ())
                    self.assertIn(raised.exception.code, BLOGGER_CODES)
                checked += 2
        self.assertGreater(checked, 40)

    def test_the_gate_names_a_key_split_by_a_hidden_character_with_the_specific_name_of_the_clean_eye(self):
        """지운 글 눈은 그대로다 — 숨은 글자로 쪼갠 정본 키는 구체 이름(`Google API 키`)으로 나온다(일반 이름 `키·토큰 모양` 으로만 나오면 지운 글 눈이 빠진 것이다). 공백 자리 글이 같은 글에 있어도 두 이름이 모두 나온다."""
        key = S.google()
        split = key[:12] + ZW + key[12:]
        labels = publish_pages.secret_labels("값은 " + split + " 입니다")
        self.assertIn("Google API 키", labels)
        self.assertNotIn("키·토큰 모양", labels)
        inner = key[:12] + ZW + "key" + key[15:]                                                   # 키 한가운데 `key` 앞의 숨은 글자 — 넷째 눈은 그 자리를 공백으로 읽어 키를 쪼개므로 지운 글 눈의 몫이다
        self.assertIn("Google API 키", publish_pages.secret_labels("값은 " + inner + " 입니다"), "열쇠 낱말 앞에 숨은 글자가 끼어도 지운 글 눈이 정본 키를 읽는다")
        both = publish_pages.secret_labels("Bearer" + ZW + canary() + chr(10) + split)
        self.assertIn("Google API 키", both)
        self.assertIn(scan.KIND_LABELS["bearer_token"], both)

    def test_the_gate_keeps_the_raw_eye_for_a_quoted_json_value_whose_hidden_characters_count_toward_its_length(self):
        """원문 눈(D-820)은 그대로다 — 정본의 `client_secret` JSON 값 패턴(따옴표 사이 여덟 글자 이상)은 숨은 글자도 길이에 센다. 보이는 글자가 넷뿐이어도 원문에서는 찾아 막고, 지운 글과 공백으로 읽은 글에서는 못 찾는다
        (그래서 세 눈이 모두 있어야 한다 — 구현자 탐침이 파이썬 `re` 파서로 훑은 정본·저장 검사의 정규식 스물일곱 가운데 부정 문자 모음이나 모든 글자를 받아 숨은 글자가 일치 안에 들 수 있는 것은 이 하나였다)."""
        text = '{"client_secret": "ab' + ZW * 8 + 'cd"}'
        self.assertEqual(publish_pages.secret_labels(text), {"client_secret JSON 값"})
        clean = engine._strip_invisible(text)
        for view in (clean, engine.hidden_as_space(text, clean)):
            self.assertEqual(publish_pages.secret_labels(view), set(), "다른 두 눈은 이 글을 못 본다 — 이 시험이 원문 눈만 가른다")

    def test_the_gate_blocks_a_private_key_header_for_every_character_the_engine_erases(self):
        """진짜 올리기 관문 — 개인 키 머리말의 공백 자리를 코드에서 뽑은 대표 글자가 대신해도(대용 글자는 UTF-8 로 쓸 수 없어 뺀다) 막힌다. 방향 제어·제어 문자는 다른 이유로 막혀도 비밀 사유가 함께 있어야 한다."""
        body = canary(64, 1)
        checked = 0
        for name, code in representatives():
            if not usable_in_documents(code):
                continue
            piece = "-----BEGIN" + chr(code) + "PRIVATE KEY-----\n" + body + "\n-----END PRIVATE KEY-----"
            text = wrap(piece)
            checked += 1
            with self.subTest(char=name):
                self.assertTrue(publish_pages.secret_labels(text), "올리기 직전 관문 이름이 비어 있다")
                with self.assertRaises(AppError) as raised:
                    publish_pages.check_post(type("Post", (), {"path": ss.KO_PATH, "text": render(ss.ko_text(extra="값은 " + piece + "\n입니다."))})())
                self.assertIn(raised.exception.code, ("SECRET_IN_TEXT_BLOCKED", "CONTENT_INVALID"), "비밀 사유 또는 제어 문자 거절(그 글자를 올리기 길이 먼저 거절한다)")
        self.assertGreater(checked, 35)

    def test_the_gate_blocks_a_private_key_header_and_a_bearer_value_for_every_space_like_character(self):
        """공백 모양 글자(범주 Zs — NBSP·U+1680·U+2000대·전각 공백 …)가 공백 자리를 대신해도 올리기 관문이 막는다. 기준에서는 저장 검사가 NFKC 로 접지 못하는 U+1680 이 개인 키 머리말의 공백 자리를 대신하면 관문이 통과시켰다 —
        공백으로 읽은 글(`hidden_as_space`)이 공백 모양 글자도 읽어 닫았다. 가리기 엔진 쪽(`mask`)은 이 글자를 읽지 않는다(알려진 한계 — `KnownLimitsTest`)."""
        failures = []
        for form in forms():
            if not form.blocks:
                continue
            for code in sorted(ord(char) for char in engine._SPACE_LIKE):
                for neighbor in ("only", "space_both"):
                    piece = join(form.segments, sep_of(chr(code), 1, neighbor))
                    if not publish_pages.secret_labels(wrap(piece)):
                        failures.append((form.name, label(code), neighbor, "secret_labels"))
                    elif code in (0xA0, 0x1680, 0x3000) and neighbor == "only" and "SECRET_IN_TEXT_BLOCKED" not in gate_codes(piece):
                        failures.append((form.name, label(code), neighbor, "run_gates"))
        self.assertEqual(failures[:12], [], f"{len(failures)}건이 올리기 관문을 통과한다")
        header = "-----BEGIN" + chr(0x1680) + "PRIVATE KEY-----\n" + canary(64, 1) + "\n-----END PRIVATE KEY-----"
        with self.assertRaises(AppError) as raised:
            publish_pages.check_post(type("Post", (), {"path": ss.KO_PATH, "text": render(ss.ko_text(extra="값은 " + header + "\n입니다."))})())
        self.assertIn(raised.exception.code, ("SECRET_IN_TEXT_BLOCKED", "CONTENT_INVALID"))

    def blogger_path(self):
        self.assertTrue(BLOGGER_FLOW.exists() and BLOGGER_CONVERTER.exists(), "service/blogger_flow.py·render/blogger.py 가 없다 — 경로가 바뀌었다면 이 시험의 경로 상수를 고친다")
        from chanceblog_desktop.render.blogger import render_blogger_post
        from chanceblog_desktop.service import blogger_flow
        return render_blogger_post, blogger_flow

    @staticmethod
    def blogger_project(piece):
        return ContentProject.new("제목", ss.ko_text(extra="값은 " + piece + " 입니다"), now="2026-11-02T00:00:00Z")

    def test_the_blogger_send_check_blocks_the_blocked_forms_with_both_the_html_and_the_source_seeing_the_same_eyes(self):
        """Blogger 초안 길 — 보내기 직전 검사가 변환기가 만든 HTML 과 원고를 둘 다 `secret_labels` 에 건네므로 숨은 글자가 변환기에서 남든 지워지든 막힌다. 변환기가 남기는 글자(ZWSP·WJ·BOM·SHY …)는 HTML 만으로도 막혀야 한다(같은 눈)."""
        render_post, flow = self.blogger_path()
        failures, checked, html_seen = [], 0, 0
        for form in forms():
            if not form.blocks:
                continue
            for name, code in HEAVY + CONVERTER_ERASED:
                for neighbor in ("only", "space_both", "hidden_space_hidden"):
                    piece = join(form.segments, sep_of(chr(code), 5, neighbor))
                    project = self.blogger_project(piece)
                    try:
                        post = render_post(project, "ko", tags=("에너지",))
                    except AppError:
                        continue
                    checked += 1
                    try:
                        flow.check_post(post, project, ())
                    except AppError as error:
                        if error.code not in BLOGGER_CODES:
                            failures.append((form.name, name, neighbor, error.code))
                    else:
                        failures.append((form.name, name, neighbor, "통과"))
                    if (name, code) in HEAVY:
                        html_seen += 1
                        if not publish_pages.secret_labels(post.html) or not publish_pages.secret_labels(project.source_content):
                            failures.append((form.name, name, neighbor, "HTML 이나 원고 한쪽만 막는다"))
        self.assertGreater(checked, 150)
        self.assertGreater(html_seen, 80)
        self.assertEqual(failures[:12], [], f"{len(failures)}건이 보내기 직전 검사를 통과했거나 한쪽 눈만 본다")

    def test_the_preview_never_shows_the_secret_of_any_form_for_the_heavy_characters(self):
        failures = []
        for form in forms():
            self.assertTrue(hidden(preview_text("값은 " + join(form.segments, " ") + " 입니다"), form.secret), form.name + ": 진짜 공백판의 미리보기는 가려진다")
            for neighbor in ("only", "space_both", "hidden_space_hidden"):
                if inner_separator_limit(form, neighbor):
                    continue
                for name, code in HEAVY + (("VT", 0x0B), ("NEL", 0x85), ("LS", 0x2028)):
                    shown = preview_text("값은 " + join(form.segments, sep_of(chr(code), 3, neighbor)) + " 입니다")
                    if not hidden(shown, form.secret):
                        failures.append((form.name, name, neighbor))
        self.assertEqual(failures, [])

    def test_the_real_import_stores_or_refuses_and_never_previews_the_secret(self):
        """가져오기 검사(`scan.py`)는 숨은 글자를 지우지 않으므로 이 모양을 거절하지 않고 저장할 수 있다(알려진 한계 — `KnownLimitsTest`) — 그래도 저장된 글의 미리보기가 새면 안 되고 검토·관문이 막는다."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = ss.make_ctx(tmp.name, repo="")
        provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: ctx)
        failures, stored = [], 0
        for form in forms():
            if form.name not in ("bearer", "password", "pem BEGIN|PRIVATE KEY", "pem BEGIN PRIVATE|KEY", "basic", "pem BEGIN|EC"):
                continue
            for name, code in FOUR:
                body = ss.ko_text(extra="값은 " + join(form.segments, chr(code)) + "\n입니다.")
                try:
                    outcome = provider.import_post(posts.ImportRequest("markdown", "공백 글", body), SAFE, NEVER)
                except posts.PostFailure:
                    continue
                stored += 1
                if not hidden("\n".join(block.text for block in outcome.detail.preview.blocks), form.secret):
                    failures.append((form.name, name))
        self.assertGreater(stored, 10, "저장된 글이 하나도 없으면 미리보기 판정이 비어 있다")
        self.assertEqual(failures, [])

    @staticmethod
    def scan_grammar_rows():
        """독립 검증 S 의 행 2–9 — 낱말 속 숨은 글자와 공백 자리 숨은 글자가 함께 있고 모양이 저장 검사(`scan.py`)만 아는 문법(소문자·첫 글자 대문자·숫자 낱말·`KEY -----`·탭·NBSP·전각)인 개인 키 머리말과 `Bearer`,
        U+1680, PGP 블록, 종류 낱말 사이의 숨은 글자, 앞 낱말 + 숨은 글자 + `Bearer`. 돌려주는 것: (이름, 숨은 글자판, 의도한 글 — 같은 글자를 진짜 공백으로 이은 것)."""
        zw, wj, nbsp, ogham = chr(0x200B), chr(0x2060), chr(0xA0), chr(0x1680)
        body, value = canary(64, 1), canary(30, 3)
        tail = chr(10) + body + chr(10) + "-----END" + " PRIVATE KEY-----"
        fullwidth = lambda word: "".join(chr(ord(char) + 0xFEE0) if "!" <= char <= "~" else char for char in word)  # noqa: E731
        return (
            ("소문자", "-----begin" + zw + "pri" + wj + "vate key-----" + tail, "-----begin" + " private key-----" + tail),
            ("첫 글자 대문자", "-----Begin" + zw + "Pri" + wj + "vate Key-----" + tail, "-----Begin" + " Private Key-----" + tail),
            ("숫자 낱말 RSA2", "-----BEGIN" + zw + "RSA2 PRI" + wj + "VATE KEY-----" + tail, "-----BEGIN" + " RSA2 PRIVATE KEY-----" + tail),
            ("KEY 뒤 공백 + 대시", "-----BEGIN" + zw + "PRI" + wj + "VATE KEY -----" + tail, "-----BEGIN" + " PRIVATE KEY -----" + tail),
            ("탭", "-----BEGIN" + chr(9) + "PRI" + wj + "VATE" + zw + "KEY-----" + tail, "-----BEGIN" + chr(9) + "PRIVATE KEY-----" + tail),
            ("NBSP", "-----BEGIN" + nbsp + "PRI" + wj + "VATE" + zw + "KEY-----" + tail, "-----BEGIN" + nbsp + "PRIVATE KEY-----" + tail),
            ("U+1680 + 낱말 속", "-----BEGIN" + ogham + "PRI" + zw + "VATE KEY-----" + tail, "-----BEGIN" + " PRIVATE KEY-----" + tail),
            ("PGP 블록", "-----BEGIN PGP PRI" + wj + "VATE KEY" + zw + "BLOCK-----" + tail, "-----BEGIN PGP PRIVATE KEY BLOCK-----" + tail),
            ("종류 낱말 사이", "-----BEGIN" + zw + "A1" + zw + "B2" + wj + zw + "PRIVATE" + zw + "KEY-----" + tail, "-----BEGIN" + " A1 B2 PRIVATE KEY-----" + tail),
            ("전각 Bearer", fullwidth("Bea") + wj + fullwidth("rer") + zw + value, fullwidth("Bearer") + " " + value),
            ("소문자 bearer", "bea" + wj + "rer" + zw + value, "bearer " + value),
            ("앞 낱말 + 숨은 글자 + Bearer", "token" + zw + "Bea" + wj + "rer" + zw + value, "token Bearer " + value),
            ("U+1680 Bearer", "Bea" + zw + "rer" + ogham + value, "Bearer " + value),
        )

    def test_two_layers_of_hidden_characters_with_the_save_check_grammar_are_blocked_like_the_real_space_form(self):
        """독립 검증 S 필수-1·필수-2 — 낱말 속 숨은 글자와 공백 자리 숨은 글자가 **함께** 있고 모양이 저장 검사 전용 문법이면 고치기 전(WIP 4)에는 `secret_labels`·진짜 `run_gates`·Blogger `check_post` 가 통과시켰다
        (행 2–9). 올리기 직전 관문의 넷째 눈(`anchored_space_read`)이 닫는다 — 같은 글자를 진짜 공백으로 이은 글이 막히면 이 글도 막힌다. 아래 대조군(열쇠 낱말과 숨은 글자가 있어도 머리말·값이 없는 평범한 글)은 막지 않는다."""
        render_post, flow = self.blogger_path()
        rows = self.scan_grammar_rows()
        self.assertGreaterEqual(len(rows), 13)
        for name, obfuscated, intended in rows:
            with self.subTest(name):
                self.assertTrue(publish_pages.secret_labels(wrap(intended)), "의도한 글(진짜 공백)은 막힌다 — 이 시험이 빈 시험이 아니다")
                self.assertTrue(publish_pages.secret_labels(wrap(obfuscated)), "올리기 직전 관문 이름이 비어 있다")
                self.assertIn("SECRET_IN_TEXT_BLOCKED", gate_codes(obfuscated), "진짜 올리기 관문이 막지 않는다")
        for name, obfuscated, _intended in (rows[0], rows[4], rows[6], rows[9], rows[12]):
            with self.subTest(name + " — Blogger"):
                project = self.blogger_project(obfuscated)
                post = render_post(project, "ko", tags=("에너지",))
                with self.assertRaises(AppError) as raised:
                    flow.check_post(post, project, ())
                self.assertIn(raised.exception.code, BLOGGER_CODES)
        zw = chr(0x200B)
        for innocent in ("begin" + zw + "private" + zw + "key block words only", "Bearer" + zw + "Token 은 짧은 낱말", "나는 키보드와 key" + zw + "board 를 쓴다", "-----" + zw + "BEGIN 는 머리말이 아니다",
                         "The private" + zw + "key of the monkey" + zw + "is safe"):
            with self.subTest(innocent=ascii(innocent)[:30]):
                self.assertEqual(publish_pages.secret_labels(wrap(innocent)), set(), "열쇠 낱말과 숨은 글자가 있어도 머리말·긴 값이 없으면 막지 않는다")

    def test_a_seeded_grammar_fuzz_of_private_key_headers_and_bearer_values_is_blocked_whenever_the_intended_text_is(self):
        """독립 검증 S 의 문법 퍼저(`f01`)를 줄인 것 — 틈 자리마다 숨은 글자 덩어리·진짜 공백·탭·NBSP·U+1680 을 섞고 낱말 속에도 숨은 글자를 흩뿌린 개인 키 머리말(대소문자·숫자 낱말·종류 낱말 여럿·`KEY -----`)과 `Bearer` —
        의도한 글(틈마다 공백 한 칸)이 막히면 섞은 글도 막힌다. 고치기 전에는 개인 키 12,000건 중 3,809건이 샜다."""
        rng = random.Random(20261201)
        codes = [code for _name, code in representatives() if usable_in_documents(code)]

        def run():
            count = rng.choice((1, 1, 1, 2, 3, 5, 20))
            if rng.random() < 0.3:
                return "".join(chr(rng.choice(codes)) for _ in range(count))
            return chr(rng.choice(codes)) * count

        def separator():
            pick = rng.random()
            if pick < 0.45:
                return run()
            if pick < 0.55:
                return " " + run()
            if pick < 0.65:
                return run() + " "
            if pick < 0.72:
                return " " + run() + " "
            if pick < 0.79:
                return run() + " " + run()
            if pick < 0.84:
                return run() + chr(9)
            if pick < 0.89:
                return chr(9) + run()
            if pick < 0.93:
                return chr(0xA0) + run()
            if pick < 0.96:
                return chr(0x1680)
            return chr(9)

        def noisy(word, chance):
            if len(word) < 2 or rng.random() > chance:
                return word
            at = rng.randrange(0, len(word) + 1)
            return word[:at] + run() + word[at:]

        def cased(word, mode):
            if mode == "upper":
                return word.upper()
            if mode == "lower":
                return word.lower()
            if mode == "title":
                return word.capitalize()
            return "".join(char.upper() if rng.random() < 0.5 else char.lower() for char in word)

        attempts, failures = 0, []
        for number in range(450):
            mode = rng.choice(("upper", "upper", "lower", "title", "mixed"))
            if number % 3:
                kinds = rng.choice(([], [], ["RSA"], ["EC"], ["DSA"], ["ENCRYPTED"], ["A", "B"], ["RSA", "EC", "DSA"], ["RSA2"], ["A1", "B2", "C3"]))
                words = ["-----" + cased("BEGIN", mode)] + [cased(kind, mode) for kind in kinds] + [cased("PRIVATE", mode), cased("KEY", mode) + "-----"]
                if rng.random() < 0.15:
                    words[-1] = cased("KEY", mode)
                    words.append("-----")
                tail = chr(10) + canary(64, rng.randrange(1, 99)) + chr(10) + "-----END" + " PRIVATE KEY-----"
            else:
                words, tail = [cased("Bearer", mode), canary(rng.choice((20, 30, 50, 120)), rng.randrange(1, 99))], ""
            noise = rng.choice((0, 0, 0.3, 0.7, 1.0))
            prefix, suffix = rng.choice(("", "앞 ", "값: ", "x")), rng.choice(("", " 뒤", chr(10) + "끝"))
            parts = [noisy(word, noise) for word in words]
            obfuscated = parts[0]
            for word in parts[1:]:
                obfuscated += separator() + word
            obfuscated, intended = prefix + obfuscated + tail + suffix, prefix + " ".join(words) + tail + suffix
            if not publish_pages.secret_labels(intended):
                continue
            attempts += 1
            if not publish_pages.secret_labels(obfuscated):
                failures.append(ascii(obfuscated)[:120])
        self.assertGreater(attempts, 250, "의도한 글이 막히는 경우가 너무 적다 — 퍼저가 빈 시험이다")
        self.assertEqual(failures[:5], [], f"{len(failures)}건이 올리기 관문을 통과한다")

    def test_the_would_be_masked_second_layer_reads_hidden_characters_as_spaces_even_when_the_engine_gap_eye_is_off(self):
        """GUI1b 의 둘째 겹(`ui/core/post_rules.py` 의 `_invisible_as_spaces` — 숨은 글자를 공백으로 바꾼 글을 엔진에 한 번 더 묻는다)은 엔진 틈 눈이 생긴 뒤에도 남은 겹이다. 틈 눈을 끄면 엔진 `mask` 는 새지만 복사 가드
        `would_be_masked` 는 여전히 참이어야 한다 — 그 호출을 지운 변이를 이 시험이 잡는다(시험 렌즈 Q 의 R-2: 틈 눈이 켜져 있으면 첫 겹이 이미 막아 그 변이가 초록이었다)."""
        checked = 0
        for form in forms():
            if form.name == "pem END|PRIVATE KEY" or inner_separator_limit(form, "only"):
                continue
            text = wrap(join(form.segments, chr(0x200B)))
            with self.subTest(form.name), contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(engine, "_gap_spans", lambda *args: []))
                stack.enter_context(mock.patch.object(engine, "_gap_shapes", lambda: ()))
                if hidden(engine.mask(text), form.secret):
                    continue
                checked += 1
                self.assertTrue(post_rules.would_be_masked(text), "엔진 틈 눈이 꺼져도 숨은 글자를 공백으로 바꾼 글을 한 번 더 묻는 둘째 겹이 읽는다")
        self.assertGreater(checked, 12, "틈 눈을 끄면 새는 모양이 열둘 넘게 있어야 이 시험이 빈 시험이 아니다")


class MixedShapesTest(unittest.TestCase):
    """공백 자리 둘레에 다른 숨은 글자가 섞여도 같다 — 틈 눈은 틈 자리만 풀고 낱말 안쪽·값 속 숨은 글자는 지운 글 그대로다(숨은 글자를 모두 공백으로 읽는 설계는 이 모양들을 놓친다)."""

    def test_hidden_characters_inside_the_words_and_the_value_do_not_stop_the_gap_from_being_read(self):
        value = canary(36, 4)
        zwsp, wj = chr(0x200B), chr(0x2060)
        half = len(value) // 2
        body = canary(64, 1)
        cases = {
            "Bearer 앞 낱말 안": "Bea" + zwsp + "rer" + wj + value,
            "Bearer 값 속": "Bearer" + wj + value[:half] + zwsp + value[half:],
            "Bearer 둘 다": "Be" + zwsp + "arer" + wj + value[:5] + zwsp + value[5:half] + wj + value[half:],
            "password 낱말 안 + 값 속": "pass" + zwsp + "word" + wj + value[:half] + zwsp + value[half:],
            "값 속에 이름 낱말이 든 값": "Bearer" + wj + value[:6] + "token" + zwsp + value[6:],
            "개인 키 낱말 안": "-----BEGIN" + wj + "PRI" + zwsp + "VATE" + wj + "KEY-----\n" + body + "\n-----END PRIVATE KEY-----",
            "개인 키 모든 글자 사이": zwsp.join("-----BEGINPRIVATEKEY-----") + "\n" + body + "\n-----END PRIVATE KEY-----",
            "Bearer 모든 글자 사이(공백 자리 포함)": zwsp.join("Bearer" + value),
            "password 모든 글자 사이(공백 자리 포함)": zwsp.join("password" + value),
        }
        for name, piece in cases.items():
            secret = body if "개인 키" in name else value
            text = wrap(piece)
            with self.subTest(name):
                self.assertTrue(hidden(engine.mask(text), secret), "mask 누출")
                self.assertEqual(engine.mask(text).count("[가림"), 1, "표지 하나")
                if "password" not in name:
                    self.assertTrue(engine.has_key_shape(text), "has_key_shape")
                    self.assertTrue(publish_pages.secret_labels(text), "secret_labels")

    def test_a_word_glued_in_front_with_a_hidden_character_and_the_gap_both_replaced_is_masked_but_a_plain_glue_is_not(self):
        """`낱말 + 숨은 글자 + Bearer + 숨은 글자 + 값` 은 숨은 글자가 앞 경계 노릇을 해서 가려지고(진짜 공백판 `낱말 Bearer 값` 과 같다), 숨은 글자 없이 낱말에 붙은 `낱말Bearer` + 숨은 글자 + 값 은 진짜 공백판(`낱말Bearer 값`)이 가려지지 않으므로 가려지지 않는다."""
        value = canary()
        zwsp = chr(0x200B)
        glued = "word" + zwsp + "Bearer" + zwsp + value
        self.assertTrue(hidden(engine.mask(wrap(glued)), value))
        self.assertEqual(engine.mask(wrap(glued)), "앞 wordBearer [가림: 토큰] 뒤", "앞의 숨은 글자는 가린 자리 밖이라 예전처럼 지워질 뿐이다")
        self.assertEqual(engine.mask(wrap("word Bearer " + value)), "앞 word Bearer [가림: 토큰] 뒤", "진짜 공백판")
        plain = "word" + "Bearer" + zwsp + value
        self.assertEqual(hidden(engine.mask(wrap(plain)), value), hidden(engine.mask(wrap("wordBearer " + value)), value), "진짜 공백판과 같은 판정")
        self.assertFalse(hidden(engine.mask(wrap("wordBearer " + value)), value), "대조: 낱말에 바로 붙은 `낱말Bearer 값` 은 예전부터 가려지지 않는다(엔진 한계 — SECURITY.md)")
        for prefix in ("한글", "é", "ü", "ß", "字"):                                                      # ASCII 영숫자만 경계를 막는다 — 영문 아닌 글자 뒤의 `Bearer` 는 진짜 공백판과 같이 가려진다(시험 렌즈 Q 의 변이 Q03)
            with self.subTest(prefix=prefix):
                self.assertTrue(hidden(engine.mask(wrap(prefix + "Bearer " + value)), value), "대조: 진짜 공백판은 가려진다")
                self.assertTrue(hidden(engine.mask(wrap(prefix + "Bearer" + zwsp + value)), value), "숨은 글자판도 같다")
                self.assertTrue(hidden(engine.mask(wrap(prefix + zwsp + "Bearer" + zwsp + value)), value), "앞 글자와 Bearer 사이에도 숨은 글자가 있는 판")

    def test_a_plural_name_and_a_name_glued_to_a_short_word_are_read_with_the_gap_at_the_hidden_character(self):
        value = canary()
        zwsp = chr(0x200B)
        self.assertTrue(hidden(engine.mask(wrap("passwords" + zwsp + value)), value), "복수 `s` 뒤 틈")
        self.assertTrue(hidden(engine.mask(wrap("tokens" + zwsp + value)), value))
        for name in ("password", "token", "secret", "PASSWORD", "TOKEN", "Secret", "PassWord"):          # 이름 바로 뒤에 낱말이 붙은 값 — 정규식이 먼저 읽는 `s` 선택(복수)이 값의 첫 글자로 읽힌 모양도 받는다(대문자 `S` 도 — 시험 렌즈 Q 의 변이 Q02)
            glued = value.replace(CANARY, "sh" + CANARY)
            for first in ("s", "S"):
                with self.subTest(name=name, first=first):
                    self.assertTrue(hidden(engine.mask(wrap(name + zwsp + first + glued)), first + glued), "이름 + 숨은 글자 + s·S 로 시작하는 값")

    def test_a_hidden_character_inside_a_name_word_is_not_a_gap_so_a_name_glued_to_a_value_stays_as_unmasked_as_before(self):
        """틈은 낱말 사이 공백 자리뿐이다 — 이름 낱말 안쪽(`toke` + 숨은 글자 + `n`)·`Bearer` 안쪽에서 지워진 글자는 틈이 아니다. 진짜 공백판(`token` 바로 뒤에 값이 붙은 글)이 가려지지 않으므로 숨은 글자가 낀 같은 글도 가려지지 않는다
        (숨은 글자만 지워진다). 낱말 끝 `s` 선택의 둘째 읽기가 이 자리를 받아들이면 평범한 글을 값으로 읽는다."""
        value = canary()
        for word in ("token", "password", "secret", "credential", "passwd", "Bearer", "Basic"):
            tail = basic_value() if word == "Basic" else value
            for cut in range(1, len(word)):
                text = wrap(word[:cut] + ZW + word[cut:] + tail)
                with self.subTest(word=word, cut=cut):
                    self.assertEqual(engine.mask(text), wrap(word + tail), "낱말 안쪽의 숨은 글자는 지워질 뿐 값을 가리지 않는다(진짜 공백 없이 붙은 글은 예전부터 안 가려진다)")
                    self.assertFalse(engine.has_key_shape(text))
                    self.assertEqual(publish_pages.secret_labels(text), set())

    def test_two_secrets_one_with_a_hidden_gap_and_one_with_a_real_space_get_one_marker_each(self):
        value, other = canary(30, 3), canary(30, 9)
        zwsp = chr(0x200B)
        text = wrap("Bearer" + zwsp + value + " 그리고 Bearer " + other + " 끝")
        masked = engine.mask(text)
        self.assertEqual(masked.count("[가림"), 2)
        self.assertTrue(hidden(masked, value) and hidden(masked, other))
        self.assertTrue(masked.startswith("앞 Bearer [가림: 토큰] 그리고 Bearer [가림: 토큰] 끝") and masked.endswith(" 뒤"))

    def test_a_line_separator_run_between_a_name_and_its_value_keeps_the_spacing_of_the_real_space_form_in_the_masked_text(self):
        """독립 검증 S 참고-6(변이 Y41) — 이름과 값 사이가 줄 구분 글자(공백으로 읽히는 숨은 글자)이고 값 뒤에 숨은 글자가 있어도 가린 글의 공백 개수가 진짜 공백판과 같다. 가림 구간의 끝이 한 글자 늦으면 공백이 줄어든다
        (비밀은 가려져도 가린 글이 달라진다 — 그래서 이 변이는 동등이 아니라 이 시험이 잡는다)."""
        value = canary()
        zwsp, vt, nel = chr(0x200B), chr(0x0B), chr(0x85)
        for gap, real in ((vt * 2, "  "), (vt, " "), (nel, " "), (vt * 3, "   ")):
            for after in ("", zwsp, zwsp * 3):
                with self.subTest(gap=ascii(gap), after=len(after)):
                    self.assertEqual(engine.mask("password" + gap + value + after), engine.mask("password" + real + value), "가린 글의 공백 개수·표지 이름이 진짜 공백판과 같다")
        self.assertEqual(engine.mask("password" + vt * 2 + value + zwsp), "password  [가림: 토큰]")

    def test_a_hidden_gap_in_the_header_and_a_hidden_gap_in_the_tail_close_a_block_without_leaving_text_before_it(self):
        body = canary(64, 1)
        zwsp = chr(0x200B)
        text = "앞 글\n-----BEGIN" + zwsp + "PRIVATE KEY-----\n" + body + "\n-----END" + zwsp + "PRIVATE KEY-----\n뒤 글"
        masked = engine.mask(text)
        self.assertTrue(hidden(masked, body))
        self.assertEqual(masked, "앞 글\n[가림: 개인 키 블록]\n뒤 글", "꼬리 줄에서 닫는다 — 꼬리 뒤 글은 그대로")


class EyeDesignTest(unittest.TestCase):
    """틈 눈의 부품 — 변환기·받을지 정하는 함수·`hidden_as_space`."""

    def test_the_gap_source_unties_only_the_literal_space_and_the_two_space_classes_outside_character_classes(self):
        source, gaps, plural, literal = engine._gap_source(engine._BEARER.pattern)
        self.assertEqual((gaps, plural, literal), (1, set(), set()))
        self.assertIn("(?P<_g0>" + chr(92) + "s*)", source)
        source, gaps, plural, literal = engine._gap_source(engine._SPACED_VALUE.pattern)
        self.assertEqual((gaps, plural, literal), (1, {0}, set()), "이름 바로 뒤에 낱말 끝 s 선택이 붙은 틈")
        self.assertIn("(?P<_g0>[ " + chr(92) + "t]*)", source)
        self.assertEqual(source.count("[ _.-]?"), 1, "문자 모음 속 공백은 건드리지 않는다")
        source, gaps, _plural, literal = engine._gap_source(engine._PEM.pattern)
        self.assertEqual((gaps, literal), (6, set(range(6))), "BEGIN 뒤·PRIVATE KEY 사이·BLOCK 앞(머리말과 꼬리 줄 각각) — 모두 리터럴 공백 틈")
        self.assertIn("[A-Z ]*", source, "문자 모음 속 공백은 건드리지 않는다")
        gap = " {0,%d}" % engine._GAP_SPACES
        self.assertEqual(engine._gap_source("a b[ ]c")[0], "a(?P<_g0>" + gap + ")b[ ]c")
        self.assertEqual(engine._gap_source("x[ " + chr(92) + "t]+y")[0], "x(?P<_g0>[ " + chr(92) + "t]*)y")
        self.assertEqual(engine._gap_source("(?=[a-z]*[0-9])k")[0], "(?=[a-z]{0,%d}[0-9])k" % engine._GAP_BOUND, "앞내다보기 속 `*` 만 막는다")
        self.assertEqual(engine._gap_source("[a-z]*k")[0], "[a-z]*k")
        self.assertEqual(engine._gap_source("(?!x y)a b")[0], "(?!x y)a(?P<_g0>" + gap + ")b", "앞내다보기 속 공백(가림 표지 속 공백)은 풀지 않는다")
        self.assertEqual(engine._gap_source("(?<=x y)a")[0], "(?<=x y)a", "뒤내다보기도 같다")
        source = engine._gap_variant(engine._QUERY_SECRET)
        self.assertIsNone(source, "가림 표지 속 공백만 있는 규칙은 틈이 없다 — 변환하지 않는다")
        self.assertEqual(engine._class_end("[^a]b", 0), 4, "부정 문자 모음(`^`)")
        self.assertEqual(engine._class_end("[]a]b", 0), 4, "맨 앞의 `]` 는 글자다")
        self.assertEqual(engine._class_end("[abc", 0), 4, "닫히지 않은 문자 모음은 글 끝까지")
        self.assertEqual(engine._class_end("[a" + chr(92) + "]b]c", 0), 6, "역슬래시로 이스케이프한 `]` 는 닫는 글자가 아니다")

    def test_every_gap_variant_matches_what_its_original_matches_with_real_spaces(self):
        for name, pattern in (("pem", engine._PEM), ("bearer", engine._BEARER), ("basic", engine._BASIC), ("spaced", engine._SPACED_VALUE)):
            variant = engine._gap_variant(pattern)
            self.assertIsNotNone(variant, name)
            self.assertIn(variant, engine._GAP_META)
            self.assertNotIn(engine._WORD_B, variant.pattern)
            for piece in engine._BOUNDARY_PIECES:
                self.assertNotIn(piece, variant.pattern, name + ": 앞 경계 조각을 뺐다")
        value, body = canary(), canary(64, 1)
        samples = ("앞 Bearer " + value + " 뒤", "x Basic " + basic_value() + " y", "password " + value + ".", "api key " + value, "-----BEGIN RSA" + " PRIVATE KEY-----\n" + body + "\n-----END RSA PRIVATE KEY-----", "tokens " + value)
        for sample in samples:
            matched = [pattern for pattern in (engine._PEM, engine._BEARER, engine._BASIC, engine._SPACED_VALUE) if pattern.search(sample)]
            self.assertTrue(matched, sample[:20])
            for pattern in matched:
                variant = engine._gap_variant(pattern)
                strict, loose = pattern.search(sample), variant.search(sample)
                self.assertIsNotNone(loose, sample[:20])
                self.assertEqual(loose.span(), strict.span(), "진짜 공백판의 일치 범위는 같다")
                self.assertFalse([name for name in variant.groupindex if loose.group(name) == ""], "진짜 공백으로 이은 글은 빈 틈이 없다 — 틈 눈이 받지 않는다(지운 글 눈의 몫)")

    def test_the_gap_accepts_function_wants_an_empty_gap_at_a_hidden_character_and_a_boundary(self):
        value = canary()
        pattern = engine._gap_variant(engine._BEARER)
        accepts = engine._gap_accepts
        clean = "xBearer" + value                                                         # 시작 1(앞 글자 x 는 영숫자), 틈 자리 7
        found = pattern.search(clean)
        self.assertEqual((found.start(), found.start("_g0")), (1, 7))
        self.assertFalse(accepts(found, clean, frozenset({7})), "틈 자리에서 지워졌지만 시작 바로 앞이 영숫자라 경계가 안 맞는다")
        self.assertTrue(accepts(found, clean, frozenset({1, 7})), "시작 자리에서도 지워졌다 — 숨은 글자가 앞 경계 노릇을 한다")
        self.assertFalse(accepts(found, clean, frozenset({1})), "틈 자리에서 지워지지 않았다")
        self.assertFalse(accepts(found, clean, frozenset()), "지운 글자가 없다")
        self.assertFalse(accepts(found, clean, frozenset({3, 9})), "다른 자리에서 지워졌다 — 낱말 안쪽·값 속의 숨은 글자는 틈이 아니다")
        self.assertTrue(accepts(found, clean, frozenset({1, 3, 7, 9})), "낱말 안쪽·값 속에서도 지워졌지만 틈 자리가 있다")
        spaced = " Bearer" + value                                                        # 앞이 공백이라 경계가 맞는다
        again = pattern.search(spaced)
        self.assertTrue(accepts(again, spaced, frozenset({7})))
        self.assertFalse(accepts(again, spaced, frozenset({1})))
        real = "Bearer " + value
        self.assertFalse(accepts(pattern.search(real), real, frozenset({0, 7})), "빈 틈이 없다 — 진짜 공백으로 이은 글은 지운 글 눈의 몫")
        self.assertIsNone(pattern.search(value + "x"), "값뿐이면 일치하지 않는다")
        pem = engine._gap_variant(engine._PEM)
        head = "-----BEGIN PRIVATE  KEY-----"                                            # 공백 한 칸을 요구하는 자리에 진짜 공백이 둘 — 그 사이(18·19 번째 글자 사이)에서 숨은 글자가 지워졌을 때만 받는다
        found = pem.search(head)
        self.assertEqual((found.group("_g1"), found.start("_g1")), ("  ", 18))
        self.assertTrue(accepts(found, head, frozenset({19})), "공백 둘 사이에서 지워졌다")
        self.assertFalse(accepts(found, head, frozenset()), "진짜 공백 둘은 예전처럼 받지 않는다")
        self.assertFalse(accepts(found, head, frozenset({18})), "공백 덩어리 앞에서 지워졌다 — 공백 둘은 그대로다")
        self.assertFalse(accepts(found, head, frozenset({20})), "공백 덩어리 뒤에서 지워졌다")

    def test_hidden_as_space_reads_a_run_as_one_space_and_keeps_real_spaces_single(self):
        zwsp = chr(0x200B)
        read = engine.hidden_as_space
        plain = "가나 다라"
        self.assertIs(read(plain), plain, "숨은 글자가 없으면 같은 글 객체")
        self.assertEqual(read("a" + zwsp + "b"), "a b")
        self.assertEqual(read("a" + zwsp * 20 + "b"), "a b", "덩어리 길이는 상관없다")
        self.assertEqual(read("a" + zwsp + chr(0xFEFF) + chr(0xAD) + "b"), "a b", "종류가 달라도 한 덩어리")
        self.assertEqual(read("a " + zwsp + "b"), "a b", "앞이 공백이면 덩어리를 지운다")
        self.assertEqual(read("a" + zwsp + " b"), "a b", "뒤가 공백이면")
        self.assertEqual(read("a " + zwsp + " b"), "a  b", "양쪽이 공백이면(공백 둘은 원래 글 그대로)")
        self.assertEqual(read(zwsp + "ab" + zwsp), "ab", "글 맨 앞·맨 끝은 지운다")
        self.assertEqual(read("a" + zwsp + "\n" + "b"), "a\nb", "줄바꿈도 공백이다")
        self.assertEqual(read("a" + chr(0x2028) + "b"), "a b", "줄 구분 글자 아홉도 같은 덩어리 규칙")
        self.assertEqual(read("a" + zwsp + "b" + chr(0x200C) + "c"), "a b c")
        self.assertEqual(read(""), "")
        nbsp, ogham = chr(0xA0), chr(0x1680)
        self.assertEqual(read("a" + nbsp + "b"), "a b", "공백 모양 글자(범주 Zs)도 공백 한 칸으로 읽는다 — 숨은 글자가 없어도")
        self.assertEqual(read("-----BEGIN" + ogham + "PRIVATE KEY-----"), "-----BEGIN" + " PRIVATE KEY-----", "저장 검사가 NFKC 로 접지 못하는 U+1680")
        self.assertEqual(read("a" + nbsp + nbsp + "b"), "a  b", "공백 모양 글자 둘은 공백 둘이다(길이가 같다)")
        self.assertEqual(read("a" + nbsp + zwsp + "c"), "a c", "공백 모양 글자에 닿은 숨은 글자 덩어리는 지운다(공백이 둘이 되지 않게)")
        self.assertEqual(read("a" + zwsp + nbsp + "c"), "a c")
        self.assertEqual(read("a" + nbsp + nbsp + "b" + zwsp + "c"), "a  b c", "바꾼 공백을 숨은 글자로 읽지 않는다 — 공백 모양 글자 둘은 공백 둘로 남는다")
        self.assertEqual(read("a" + nbsp + "b" + zwsp + zwsp + "c" + nbsp), "a b c ")
        plain = "한글 평범한 글"
        self.assertIs(read(plain), plain, "비ASCII 글이라도 공백 모양 글자도 숨은 글자도 없으면 같은 글 객체")

    def test_hidden_as_space_equals_the_character_class_reading_it_replaced_and_has_no_class_regex(self):
        """독립 검증 S 권고-3 — 서로 다른 숨은 글자가 아주 많은 글에서 제곱으로 느려지던 글자 모음 정규식을 위치표로 바꿨다. 결과가 같다는 것을 옛 구현(글자 모음 정규식)을 그대로 적은 기준과 무작위 글로 견주고,
        글자 모음 정규식이 소스에 다시 쓰이지 않는지 본다(제곱 시간은 성장 시험이 따로 본다)."""
        def reference(value, clean):
            like = not value.isascii() and engine._SPACE_LIKE_RE.search(value) is not None
            if len(clean) == len(value) and not like:
                return value
            if like:
                table = {ord(char): " " for char in engine._SPACE_LIKE}
                value, clean = value.translate(table), clean.translate(table)
            if len(clean) == len(value):
                return value
            removed = "".join(re.escape(char) for char in sorted(set(value).difference(clean)))
            pieces, last = [], 0
            for found in re.finditer("[" + removed + "]+", value):
                before, after = value[found.start() - 1:found.start()] if found.start() else "", value[found.end():found.end() + 1]
                pieces.append(value[last:found.start()])
                if before and after and not before.isspace() and not after.isspace():
                    pieces.append(" ")
                last = found.end()
            pieces.append(value[last:])
            return "".join(pieces)

        rng = random.Random(20261201)
        alphabet = ["a", "b", "Z", "1", " ", " ", chr(10), chr(9), "가", "나", "-", chr(0x200B), chr(0x200B), chr(0x2060), chr(0xFEFF), chr(0xAD), chr(0x200D), chr(0xA0), chr(0x1680),
                    chr(0x3000), chr(0x2028), chr(0xE000), chr(0xF0000), chr(0x1F600), chr(0x0B)]
        for _ in range(3000):
            value = "".join(rng.choice(alphabet) for _ in range(rng.randrange(0, 40)))
            clean = engine._strip_invisible(value)
            self.assertEqual(engine.hidden_as_space(value), reference(value, clean), ascii(value))
            self.assertEqual(engine.hidden_as_space(value, clean), reference(value, clean), ascii(value))
            removed = "".join(re.escape(char) for char in sorted(set(value).difference(clean)))
            expected = value if len(clean) == len(value) else re.sub("([" + removed + "])[" + removed + "]+", chr(92) + "1", value)
            self.assertEqual(engine._collapse_hidden(value), expected, "덩어리를 첫 글자 하나로 줄이는 `_collapse_hidden` 도 같은 결과다: " + ascii(value))
        for function in (engine.hidden_as_space, engine._collapse_hidden):
            source = inspect.getsource(function)
            for forbidden in ("re.escape", "re.finditer", "re.sub"):
                self.assertNotIn(forbidden, source, function.__name__ + ": 글자 모음 정규식은 서로 다른 숨은 글자가 많은 글에서 제곱으로 느려진다")

    def test_the_anchored_read_puts_one_space_beside_the_key_words_only_on_the_sides_that_need_one(self):
        """독립 검증 S 필수-1·필수-2 의 넷째 눈 — 숨은 글자가 열쇠 낱말(`BEGIN` 뒤·`PRIVATE`·`KEY`·`BLOCK` 앞·`Bearer` 앞뒤)의 공백이 필요한 쪽에 있으면 공백 한 칸, 낱말 속·그 밖은 지운다. 공백 모양 글자는 공백으로 읽는다."""
        zw, wj = chr(0x200B), chr(0x2060)
        read = engine.anchored_space_read
        plain = "가나 다라"
        self.assertIs(read(plain), plain, "숨은 글자가 없으면 같은 글 객체")
        self.assertEqual(read("a" + zw + "b"), "ab", "열쇠 낱말이 없으면 숨은 글자는 그냥 지운다")
        self.assertEqual(read("-----BEGIN" + zw + "PRIVATE"), "-----BEGIN PRIVATE", "BEGIN 뒤")
        self.assertEqual(read("-----" + zw + "BEGIN"), "-----BEGIN", "BEGIN 앞은 붙어 있어야 한다")
        self.assertEqual(read("RSA" + zw + "PRIVATE"), "RSA PRIVATE", "PRIVATE 앞")
        self.assertEqual(read("PRI" + wj + "VATE"), "PRIVATE", "낱말 한가운데는 지운다")
        self.assertEqual(read("PRIVATE" + zw + "KEY"), "PRIVATE KEY", "KEY 앞")
        self.assertEqual(read("KEY" + zw + "-----"), "KEY-----", "KEY 뒤는 붙어도 된다")
        self.assertEqual(read("KEY" + zw + "BLOCK"), "KEY BLOCK", "BLOCK 앞")
        self.assertEqual(read("token" + zw + "Bearer" + zw + "VALUE"), "token Bearer VALUE", "Bearer 앞뒤")
        self.assertEqual(read("-----BEGIN " + zw + "PRIVATE"), "-----BEGIN PRIVATE", "앞이 공백이면 더하지 않는다")
        self.assertEqual(read(zw + "Bearer" + zw), "Bearer", "글 맨 앞·맨 끝에는 더하지 않는다")
        self.assertEqual(read("BEGIN" + zw + zw * 5 + "PRIVATE"), "BEGIN PRIVATE", "덩어리 길이는 상관없다")
        fullwidth = "".join(chr(ord(char) + 0xFEE0) for char in "Bearer")
        self.assertEqual(read(fullwidth + zw + "VALUE"), fullwidth + " VALUE", "전각 낱말도 같은 낱말이고(저장 검사의 글자 모양 맞추기) 글자는 바뀌지 않는다")
        self.assertEqual(read("BEGIN" + chr(0x1680) + "PRI" + zw + "VATE"), "BEGIN PRIVATE", "공백 모양 글자(Zs)는 공백으로 읽고 낱말 속 숨은 글자는 지운다")
        self.assertEqual(read("xPRIVATE" + zw + "y"), "xPRIVATEy", "낱말 앞에 숨은 글자가 없으면 공백을 더하지 않는다(다른 자리의 숨은 글자는 지우기만 한다)")
        self.assertEqual(read("BEGINPRIVATE" + zw + "x"), "BEGINPRIVATEx", "낱말 뒤에 숨은 글자가 없으면 공백을 더하지 않는다")
        self.assertEqual(read("abc" + zw, ""), "", "이 글의 지운 글이 아닌 것을 줘도 예외는 없다(엉뚱한 글만 돌려준다 — 안에서만 부른다)")

    def test_the_hidden_character_set_is_the_engine_set_for_every_code_point(self):
        """`hidden_as_space` 가 쓰는 글자 집합은 엔진이 지우는 글자(`_strip_invisible` — 단일 출처)와 모든 코드 포인트에서 같다 — 새로 만든 목록이 없다."""
        alphabet = "".join(chr(code) for code in range(0x110000))
        stripped = engine._strip_invisible(alphabet)
        erased = set(alphabet).difference(stripped)
        self.assertTrue(set("\n\r\t").isdisjoint(erased))
        for char in erased:                                                              # 엔진이 지우는 글자는 모두 공백 한 칸으로 읽힌다
            self.assertEqual(engine.hidden_as_space("a" + char + "b"), "a b", label(ord(char)))
        for sample in range(0, 0x110000, 389):                                           # 지우지 않는 글자는 건드리지 않는다
            char = chr(sample)
            if char not in erased:
                self.assertEqual(engine.hidden_as_space("a" + char + "b"), "a" + char + "b", label(sample))
        self.assertGreater(len(erased), 4000)

    def test_the_space_like_set_is_the_category_zs_without_the_ascii_space_for_every_code_point(self):
        """공백 모양 글자(`_SPACE_LIKE`)는 범주 Zs 에서 ASCII 공백을 뺀 것과 모든 코드 포인트에서 같고, 엔진이 지우는 글자(숨은 글자)와 겹치지 않는다 — 두 집합은 따로 있다."""
        zs = {chr(code) for code in range(0x110000) if unicodedata.category(chr(code)) == "Zs" and code != 0x20}
        self.assertEqual(set(engine._SPACE_LIKE), zs)
        self.assertEqual(len(zs), 16)
        self.assertTrue(all(engine._strip_invisible("a" + char + "b") == "a" + char + "b" for char in zs), "공백 모양 글자는 엔진이 지우지 않는다 — 숨은 글자가 아니다")
        self.assertTrue(all(char.isspace() for char in zs))

    def test_the_gap_chain_and_shapes_are_exactly_the_patterns_that_need_a_space(self):
        chain_originals = {engine._GAP_META[variant][0] for variant, _replacement, _need in engine._gap_chain()}
        shape_originals = {engine._GAP_META[variant][0] for variant, _need in engine._gap_shapes()}
        vendor_pem = next(pattern for _label, pattern in engine.SECRET_PATTERNS if pattern.pattern.startswith("-----BEGIN"))
        self.assertEqual(chain_originals, {engine._PEM, engine._BEARER, engine._BASIC, engine._SPACED_VALUE, vendor_pem})
        self.assertEqual(shape_originals, {engine._PEM, engine._BEARER, vendor_pem}, "`has_key_shape` 는 가리기 전용 규칙(`Basic`·이름 + 값)을 보지 않는다")
        for _variant, _replacement, need in engine._gap_chain():
            for group in need:
                for word in group:
                    self.assertEqual(word, word.strip(" \t"), "사전 확인 낱말에 공백이 없다(공백 자리를 숨은 글자가 대신한 글에는 공백이 없다)")
        names = {word for _variant, _replacement, need in engine._gap_chain() for group in need for word in group}
        self.assertTrue({"-----BEGIN", "bearer", "basic", "password", "token"} <= names)


def space_atoms(sub, mandatory=True, out=None):
    """정규식 구문 트리에서 공백을 쓰는 자리 → [(종류, 필수 길인가)] — 종류: `lit`(리터럴 공백·탭)·`class`(공백만 든 모음·공백 문자 종류)·`branch`(공백 갈래가 있는 갈래 — 다른 갈래로도 일치할 수 있다). 앞내다보기는 글자를 쓰지 않으므로 보지 않는다."""
    out = [] if out is None else out
    spaces = {32, 9, 10, 11, 12, 13}
    for op, av in sub:
        if op == sre_constants.LITERAL and av in spaces:
            out.append(("lit", mandatory))
        elif op == sre_constants.IN:
            if not any(item[0] == sre_constants.NEGATE for item in av) and all((item[0] == sre_constants.LITERAL and item[1] in spaces) or (item[0] == sre_constants.CATEGORY and item[1] == sre_constants.CATEGORY_SPACE) for item in av):
                out.append(("class", mandatory))
        elif op == sre_constants.CATEGORY and av == sre_constants.CATEGORY_SPACE:
            out.append(("class", mandatory))
        elif op in (sre_constants.MAX_REPEAT, sre_constants.MIN_REPEAT):
            space_atoms(av[2], mandatory and av[0] >= 1, out)
        elif op == sre_constants.SUBPATTERN:
            space_atoms(av[3], mandatory, out)
        elif op == sre_constants.BRANCH:
            for branch in av[1]:
                found = space_atoms(branch, True, [])
                out.extend(("branch", False) for kind, required in found if required)
    return out


def space_dependent(pattern):
    """이 정규식이 일치하려면 공백을 써야 하는 길이 있는가(필수 자리가 있거나 공백 갈래로만 이어지는 갈래가 있다)."""
    found = space_atoms(sre_parse.parse(pattern.pattern, pattern.flags))
    return any(kind in ("lit", "class") and required for kind, required in found) or any(kind == "branch" for kind, _required in found)


class SpaceRuleListTest(unittest.TestCase):
    """공백을 요구하는 규칙의 빠짐없는 목록 — 손으로 쓴 목록이 아니라 앱의 정규식을 파이썬 `re` 파서로 걸어 뽑는다. 모든 칸은 틈 눈이 덮거나(엔진 사슬·모양 목록)
    공백으로 읽은 글이 덮거나(정본·저장 검사 — 올리기 관문) 알려진 한계(이유)다. 새 규칙이 공백을 요구하게 되면 이 시험이 빨개져 칸을 정하게 한다."""

    def universe(self):
        """(이름, 정규식) — 가리기 엔진의 사슬·모양 목록·모듈의 모든 정규식, 정본 패턴, 저장 검사 규칙, 이름 붙은 값 검사기."""
        items, seen = [], set()

        def add(name, pattern):
            if isinstance(pattern.pattern, str) and (pattern.pattern, pattern.flags) not in seen:
                seen.add((pattern.pattern, pattern.flags))
                items.append((name, pattern))

        for position, (pattern, replacement, _need) in enumerate(engine._CHAIN):
            add(f"mask 사슬 {position} {replacement[:20]}", pattern)
        for label_, pattern in engine.SECRET_PATTERNS:
            add("정본 " + label_, pattern)
        for label_, pattern in engine._NEW_SK_PATTERNS:
            add("mask sk- " + label_, pattern)
        for label_, pattern, _need in engine._RECENT_PATTERNS:
            add("mask 최근 " + label_, pattern)
        for kind, pattern in scan._RULES:
            add("scan " + kind, pattern)
        add("shape 이름 붙은 값", shape._named_pattern())
        add("shape 접두사", shape._PREFIXED)
        for attr in sorted(vars(engine)):
            value = getattr(engine, attr)
            if isinstance(value, re.Pattern) and attr != "_INVISIBLE":
                add("mask." + attr, value)
        return items

    KNOWN_LIMITS = {
        "mask._ASSIGN_TAB": "탭으로 이은 값(`api_key` + 탭 + 값) — 눈속임 풀이 규칙은 지운 글에서 읽는다(②). 탭 자리를 숨은 글자가 대신하면 값이 붙은 채 남는다. 가리기 출력(화면·로그·진단 줄)에 한정되고 올리기 관문은 이 규칙을 쓰지 않는다",
        "mask._OPTION_VALUE": "`--api-key` 와 값 사이의 공백(②) — 눈속임 풀이 규칙. 가리기 출력에 한정되고 올리기 관문은 쓰지 않는다",
        "mask._COOKIE_OPTION": "`--cookie`·`-b` 와 값 사이의 공백(갈래 하나가 `=`)(②) — 눈속임 풀이 규칙. 가리기 출력에 한정",
        "mask._SCHEME_SPLIT": "`Authorization` 줄의 스킴과 값 사이 공백 — 숨은 글자가 대신하면 스킴을 못 알아봐 줄 값 전체가 가려진다(막는 쪽, 스킴 낱말만 사라진다)",
        "mask._CONTINUATION": "가림 표지 뒤에 공백·줄바꿈으로 이어진 값 조각 — 숨은 글자는 지운 글에서 이미 붙어 있어 한 덩어리로 가려진다(표지 속 공백은 엔진이 만든 글자다)",
    }

    def test_every_rule_that_needs_a_space_is_covered_by_the_gap_eye_by_the_space_read_text_or_by_a_known_limit(self):
        vendor_pem = next(pattern for _label, pattern in engine.SECRET_PATTERNS if pattern.pattern.startswith("-----BEGIN"))
        covered_by_gap_eye = {engine._PEM, engine._BEARER, engine._BASIC, engine._SPACED_VALUE, vendor_pem}
        covered_by_space_read = {scan._RULES[2][1], scan._RULES[5][1]}                                  # 저장 검사의 `bearer_token`·`pem_private_key` — 올리기 관문이 공백으로 읽은 글을 건다
        self.assertEqual([kind for kind, _pattern in scan._RULES][2], "bearer_token")
        self.assertEqual([kind for kind, _pattern in scan._RULES][5], "pem_private_key")
        dependent = {name: pattern for name, pattern in self.universe() if space_dependent(pattern)}
        self.assertGreaterEqual(len(dependent), 10, "목록이 비었다 — 구문 분석이 틀렸을 수 있다")
        uncovered = [name for name, pattern in dependent.items()
                     if pattern not in covered_by_gap_eye and pattern not in covered_by_space_read and name not in self.KNOWN_LIMITS]
        self.assertEqual(uncovered, [], "공백을 요구하는데 어느 칸에도 없는 규칙 — 틈 눈이 덮게 하거나 알려진 한계로 이유를 적는다")
        for name in self.KNOWN_LIMITS:
            self.assertIn(name, dependent, name + ": 알려진 한계 칸이 더는 공백을 요구하지 않는다 — 목록에서 뺀다")
            self.assertGreater(len(self.KNOWN_LIMITS[name]), 20, "이유를 적는다")
        for pattern in covered_by_gap_eye | covered_by_space_read:
            self.assertIn(pattern, dependent.values(), "덮는다고 한 규칙이 공백을 요구하지 않는다")

    def test_the_gap_eye_covers_exactly_the_covered_set_and_nothing_that_needs_no_space(self):
        dependent = [pattern for _name, pattern in self.universe() if space_dependent(pattern)]
        used = {engine._GAP_META[variant][0] for variant, _replacement, _need in engine._gap_chain()}
        for pattern in used:
            self.assertIn(pattern, dependent)
        for _name, pattern in self.universe():
            if pattern not in dependent and pattern.pattern.count(" ") == 0 and chr(92) + "s+" not in pattern.pattern:
                self.assertIsNone(engine._gap_variant(pattern), pattern.pattern[:40])

    def test_no_covered_rule_has_a_boundary_piece_other_than_the_leading_one(self):
        """틈 눈은 앞 경계 조각 하나만 뺀다 — 다른 경계 조각이 든 규칙이 공백을 요구하게 되면 변환기가 None 을 돌려주고 이 시험이 빨개진다."""
        for pattern in (engine._PEM, engine._BEARER, engine._BASIC, engine._SPACED_VALUE):
            variant = engine._gap_variant(pattern)
            self.assertIsNotNone(variant)
            _original, bounded, _plural, _literal = engine._GAP_META[variant]
            self.assertEqual(bounded, pattern.pattern.replace("(?i)", "", 1).startswith(engine._NOT_AFTER))

    def test_the_space_atom_walker_finds_the_known_shapes(self):
        compiled = re.compile
        self.assertTrue(space_dependent(compiled(r"a b")))
        self.assertTrue(space_dependent(compiled(r"a\s+b")))
        self.assertTrue(space_dependent(compiled(r"a[ \t]+b")))
        self.assertTrue(space_dependent(compiled(r"a(?:[ \t]+|=)b")), "공백 갈래가 하나라도 있는 갈래")
        self.assertFalse(space_dependent(compiled(r"a\s*b")))
        self.assertFalse(space_dependent(compiled(r"a[A-Z ]*b")))
        self.assertFalse(space_dependent(compiled(r"a(?: b)?c")), "선택 묶음 속 공백은 필수가 아니다")
        self.assertFalse(space_dependent(compiled(r"ab")))

    def test_the_two_save_check_rules_that_need_a_space_find_the_form_in_the_space_read_text_and_not_in_the_raw_text(self):
        """저장 검사(`scan.py`)의 `bearer_token`·`pem_private_key` 는 공백을 요구한다 — 올리기 관문이 걸어 주는 '숨은 글자를 공백 한 칸으로 읽은 글'(`hidden_as_space`)에서는 찾고 글 그대로에서는 못 찾는다(알려진 한계 ①). 앞 경계가 숫자인 `Bearer`(저장 검사만 아는 모양)와 소문자 머리말도 같다."""
        value, body = canary(), canary(64, 1)
        zwsp = chr(0x200B)
        forms = {
            "bearer_token": "값은 Bearer" + zwsp + value + " 입니다", "pem_private_key": "-----BEGIN" + zwsp + "PRIVATE KEY-----\n" + body,
            "bearer_token(앞이 숫자)": "값은 7Bearer" + zwsp + value + " 입니다", "pem_private_key(소문자)": "-----begin" + zwsp + "private key-----\n" + body,
        }
        for name, text in forms.items():
            with self.subTest(name):
                self.assertEqual(scan.scan_secrets(text), (), "글 그대로에서는 못 찾는다(알려진 한계 ①)")
                found = scan.scan_secrets(engine.hidden_as_space(text))
                self.assertEqual(len(found), 1, "공백으로 읽은 글에서는 하나를 찾는다")
                self.assertEqual(found[0].kind, "bearer_token" if name.startswith("bearer") else "pem_private_key")
                self.assertTrue(publish_pages.secret_labels(text), "올리기 직전 관문이 막는다")
                self.assertEqual(scan.KIND_LABELS[found[0].kind] in publish_pages.secret_labels(text), True, "이름이 저장 검사의 이름이다")
                self.assertEqual(len(scan.scan_secrets(engine.anchored_space_read(text))), 1, "열쇠 낱말 곁 공백 읽기에서도 하나를 찾는다(낱말 속 숨은 글자와 함께여도 — `BlockedPathsTest`)")


class KnownLimitsTest(unittest.TestCase):
    """이 묶음이 닫지 않은 한계를 못박는다 — 닫으면 이 시험이 빨개지고, 그때 단언을 '막힌다' 로 뒤집는다."""

    def test_known_limit_the_import_check_does_not_read_hidden_characters_as_the_space_of_a_header_or_a_bearer_value(self):
        """가져오기·저장 검사(`scan.py`)는 숨은 글자(ZWSP 등)를 지우지 않는다(그 글자로 쪼갠 토큰은 못 찾는 예전 한계 ①)는 설명대로 공백 자리를 숨은 글자가 대신한 개인 키 머리말·`Bearer` 도 못 찾는다 —
        저장은 되지만 미리보기(엔진)·승인 관문(`secret_labels`)·Blogger 보내기 직전 검사가 막는다(`BlockedPathsTest`). 저장 검사를 넓히면 이 단언을 뒤집는다(새 결정이 필요하다)."""
        value, body = canary(), canary(64, 1)
        zwsp = chr(0x200B)
        self.assertEqual(len(scan.scan_secrets("Bearer " + value)), 1, "진짜 공백으로 이은 같은 글은 거절된다 — 이 시험이 빈 시험이 아니다")
        self.assertEqual(len(scan.scan_secrets("-----BEGIN" + " PRIVATE KEY-----\n" + body)), 1)
        self.assertEqual(scan.scan_secrets("Bearer" + zwsp + value), (), "한계: 저장 검사는 숨은 글자를 공백으로 읽지 않는다")
        self.assertEqual(scan.scan_secrets("-----BEGIN" + zwsp + "PRIVATE KEY-----\n" + body), (), "한계: 개인 키 머리말도 같다")
        self.assertTrue(publish_pages.secret_labels("Bearer" + zwsp + value), "올리기 직전 관문은 막는다")

    def test_known_limit_text_whose_words_are_all_joined_by_hidden_characters_reads_a_long_value_after_a_name_word_as_a_secret(self):
        """낱말 사이 공백을 모두 숨은 글자가 대신한 글(낱말을 ZWSP 로 이은 글) 속의 `token`·`password` 같은 이름 낱말 바로 뒤에 숫자가 든 열여섯 글자 넘는 덩어리가 이어지면 값으로 읽혀 가려진다(틈 눈은 이웃 숨은 글자를
        공백으로 읽지 않고 값을 지운 글로 이어 읽는다) — 가리기 출력에 한정(막는 쪽)이고 올리기 관문은 이름 + 값 규칙을 쓰지 않는다. 진짜 공백판 `token expires after 30 days` 는 덩어리가 짧아 가려지지 않는다."""
        zwsp = chr(0x200B)
        words = ("Your", "token", "expires", "after", "30", "days", "or", "when", "you", "sign", "out")
        joined = zwsp.join(words)
        spaced = " ".join(words)
        self.assertEqual(engine.mask(spaced), spaced, "대조: 진짜 공백판은 가려지지 않는다")
        self.assertIn("[가림: 토큰]", engine.mask(joined), "한계: 숨은 글자로 이은 글 속 이름 낱말 뒤 긴 덩어리는 값으로 읽힌다")
        self.assertFalse(publish_pages.secret_labels(joined), "올리기 관문은 이름 + 값 규칙을 보지 않는다 — 막지 않는다")
        identifier = "izer_config_v2_final_version3"
        self.assertEqual(engine.mask(wrap("token" + identifier)), wrap("token" + identifier), "대조: 숨은 글자 없이 이름 낱말에 붙은 긴 식별자는 가려지지 않는다(진짜 공백판은 이름 + 공백 + 값으로 가려진다)")
        self.assertIn("[가림: 토큰]", engine.mask(wrap("token" + chr(0xAD) + identifier)), "한계: 소프트 하이픈이 이름 낱말 바로 뒤에 낀 긴 식별자도 값으로 읽힌다")
        self.assertFalse(publish_pages.secret_labels(wrap("token" + chr(0xAD) + identifier)), "올리기 관문은 막지 않는다")

    def test_known_limit_a_name_with_an_inner_separator_does_not_read_spaces_around_a_hidden_character_as_that_separator(self):
        """이름 안쪽의 선택 구분자(`api` + 공백 + `key` — 문자 모음 한 칸)는 틈이 아니라 선택 한 칸이라, 그 자리에 공백 + 숨은 글자 + 공백(지운 글에는 공백이 둘)이 오면 이름으로 읽지 않는다 — 진짜 공백 둘(`api  key`)도 `mask` 가 같다.
        숨은 글자 없이 이은 `apikey`·한 칸으로 이은 `api key`·숨은 글자 하나만 낀 `api` + 숨은 글자 + `key` 는 읽는다. 출력(화면·로그)에 한정되고 올리기 관문은 이름 + 값 규칙을 쓰지 않는다."""
        value, zwsp = canary(), chr(0x200B)
        for text in ("api key " + value, "apikey " + value, "api" + zwsp + "key " + value, "api " + zwsp + "key " + value, "api" + zwsp + " key " + value):
            self.assertTrue(hidden(engine.mask(wrap(text)), value), "읽는 모양: " + text[:14])
        self.assertFalse(hidden(engine.mask(wrap("api  key " + value)), value), "한계: 진짜 공백 둘은 예전부터 이름으로 읽지 않는다")
        self.assertFalse(hidden(engine.mask(wrap("api " + zwsp + " key " + value)), value), "한계: 공백 + 숨은 글자 + 공백도 같다")

    def test_known_limit_the_diagnostic_line_for_unexpected_errors_does_not_read_a_hidden_gap(self):
        """`ui/core/app_state.py` 의 `unexpected_line`(표준 오류에 남기는 예외 한 줄)은 숨은 글자를 지운 글만 엔진에 물어(SECSEP3 의 ③ — 이 걸음 밖) 공백 자리를 숨은 글자가 대신한 모양이 진단 줄에 남는다. 외부로 나가지 않는 줄이고
        기존 한계 핀(`test_known_limit_the_diagnostic_line_for_unexpected_errors_asks_the_engine_only_after_stripping_and_line_breaks`)과 같은 갈래다 — 엔진에 원문을 먼저 묻게 고치면 이 단언을 뒤집는다."""
        from chanceblog_desktop.ui.core import app_state
        value, zwsp = canary(), chr(0x200B)
        self.assertTrue(hidden(app_state.unexpected_line(ValueError, "Bearer " + value), value), "진짜 공백으로 이은 같은 글은 가려진다 — 이 시험이 빈 시험이 아니다")
        self.assertFalse(hidden(app_state.unexpected_line(ValueError, "Bearer" + zwsp + value), value), "한계: 숨은 글자를 지운 글만 물어 공백 자리를 대신한 모양이 진단 줄에 남는다")

    def test_known_limit_a_space_like_character_that_is_not_hidden_is_not_read_as_the_space_by_the_engine(self):
        """공백 모양이지만 숨은 글자가 아닌 글자(범주 Zs — NBSP·U+1680·U+2000대·전각 공백)가 공백 자리를 대신하면 가리기 엔진(`mask`·`has_key_shape`)은 개인 키 머리말·이름 + 값을 못 읽는다 — 기준에서도 같고 이 갈래의 범위(숨은 글자) 밖이다.
        올리기 관문은 공백으로 읽은 글(`hidden_as_space`)이 이 글자도 읽어 막는다(`BlockedPathsTest`). 화면 미리보기·로그에 나가는 가려진 글에서만 새므로 후속에서 같은 틈 눈이 이 글자도 받게 하면 이 단언을 뒤집는다.
        (`Bearer`·`Basic` 은 정규식 공백 문자 종류(`\\s`)가 이 글자를 이미 공백으로 읽어 가려진다.)"""
        value, body = canary(), canary(64, 1)
        for code in (0xA0, 0x1680, 0x2003, 0x3000):
            sep = chr(code)
            with self.subTest(code=label(code)):
                self.assertTrue(hidden(engine.mask(wrap("Bearer" + sep + value)), value), "가려진다 — `\\s` 가 읽는다")
                self.assertTrue(hidden(engine.mask(wrap("Basic" + sep + basic_value())), basic_value()))
                header = wrap("-----BEGIN" + sep + "PRIVATE KEY-----\n" + body + "\n-----END PRIVATE KEY-----")
                self.assertFalse(hidden(engine.mask(header), body), "한계: 개인 키 머리말의 공백 자리를 공백 모양 글자가 대신하면 가리기 엔진이 못 가린다")
                self.assertFalse(engine.has_key_shape(header), "한계: `has_key_shape` 도 같다")
                self.assertTrue(publish_pages.secret_labels(header), "올리기 관문은 막는다")
                self.assertFalse(hidden(engine.mask(wrap("password" + sep + value)), value), "한계: 이름 + 값도 같다(공백과 탭만 읽는다)")
        tab = chr(9)                                                                                      # 탭은 공백 모양 글자(Zs)가 아니라 제어 글자지만 같은 한계다 — 엔진의 개인 키 머리말은 글자 그대로의 공백 한 칸을 요구한다(독립 검증 S 참고-3)
        header = wrap("-----BEGIN" + tab + "PRIVATE KEY-----" + chr(10) + body + chr(10) + "-----END" + " PRIVATE KEY-----")
        self.assertFalse(hidden(engine.mask(header), body), "한계: 탭으로 이은 개인 키 머리말은 진짜 공백이 아니라 엔진이 못 가린다(기준과 같다)")
        self.assertTrue(publish_pages.secret_labels(header), "올리기 관문은 저장 검사(공백·탭 문자 모음)가 읽어 막는다")

    def test_known_limit_a_long_capitalized_word_after_bearer_and_a_soft_hyphen_is_blocked_like_the_real_space_form(self):
        """독립 검증 S 권고-2 — `Bearer` + 소프트 하이픈 + 스무 글자 넘는 낱말(`BearerTokenValidatorFactory` 처럼 클래스 이름에 소프트 하이픈이 낀 글)을 올리기 관문이 **새로 막는다**(기준은 통과). 진짜 공백판
        `Bearer TokenValidatorFactory` 는 기준에서도 막혀(저장 검사의 `Bearer` + 공백 + 값 스무 글자 이상) 판정이 일관된다 — 평범한 글을 막는 쪽의 한계다. 숨은 글자도 공백도 없는 같은 낱말은 막지 않는다."""
        shy = chr(0xAD)
        self.assertTrue(publish_pages.secret_labels("클래스 Bearer" + shy + "TokenValidatorFactory 는 쓰이지 않는다"), "한계(막는 쪽): 소프트 하이픈이 낀 긴 낱말도 값으로 읽어 막는다")
        self.assertTrue(publish_pages.secret_labels("클래스 Bearer TokenValidatorFactory 는 쓰이지 않는다"), "진짜 공백판도 막힌다 — 판정이 같다")
        self.assertEqual(publish_pages.secret_labels("클래스 BearerTokenValidatorFactory 는 쓰이지 않는다"), set(), "숨은 글자도 공백도 없는 같은 낱말은 막지 않는다")

    def test_known_limit_cyrillic_lookalike_letters_in_the_key_words_pass_the_gate_even_with_real_spaces(self):
        """독립 검증 S 참고-2 — 영문처럼 보이는 키릴 글자로 쓴 `Bearer`·`PRIVATE` 는 진짜 공백으로 이어도 올리기 관문을 통과한다(기준에서도 같다 — 눈에 안 보이는 글자가 아니라 다른 글자라 이 갈래 밖). 숨은 글자를 끼워도 같은 판정이다."""
        value, body, zw = canary(), canary(64, 1), chr(0x200B)
        bearer = "B" + chr(0x435) + chr(0x430) + "r" + chr(0x435) + "r"
        header = "-----BEGIN" + " " + chr(0x420) + "RIVAT" + chr(0x415) + " KEY-----" + chr(10) + body + chr(10) + "-----END" + " PRIVATE KEY-----"
        for text in (bearer + " " + value, bearer + zw + value, header, header.replace(" ", zw, 1)):
            self.assertEqual(publish_pages.secret_labels(wrap(text)), set(), "한계: 키릴 동형 글자로 쓴 열쇠 낱말은 관문이 못 알아본다")

    def test_known_limit_a_value_whose_first_capital_or_digit_comes_after_two_hundred_fifty_six_characters_is_read_only_with_a_real_space(self):
        """독립 검증 S 참고-5 — `Basic` 의 값 모양 조건(`(?=[a-z0-9+/]*[A-Z0-9+/=])`)은 틈 눈에서 256자로 막힌다(`_GAP_BOUND` — 후보마다 값 덩어리를 끝까지 훑어 제곱이 되는 것을 막는 상수). 값의 첫 대문자·숫자가
        257자 뒤에 오는 모양은 진짜 공백판은 가려지고 숨은 글자판은 가려지지 않는다 — 가리기 출력에 한정(올리기 관문은 `Basic` 을 보지 않는다)."""
        zw = chr(0x200B)
        far, near = "a" * 300 + "Z" + "a" * 20, "a" * 200 + "Z" + "a" * 20
        self.assertTrue(hidden(engine.mask(wrap("Basic " + far)), far), "대조: 진짜 공백판은 가려진다")
        self.assertFalse(hidden(engine.mask(wrap("Basic" + zw + far)), far), "한계: 숨은 글자판은 256자 안에서 값 모양 조건을 못 찾아 가려지지 않는다")
        self.assertTrue(hidden(engine.mask(wrap("Basic" + zw + near)), near), "256자 안이면 가려진다")

    def test_known_limit_a_private_key_whose_tail_line_alone_has_a_hidden_gap_is_masked_to_the_end_of_the_text(self):
        """D-823 ⑤ — 개인 키 머리말은 진짜 공백이고 꼬리 줄(`-----END` + `PRIVATE KEY-----`)의 공백 자리만 숨은 글자가 대신하면 가림이 글 끝까지 간다: 옛 사슬이 꼬리를 못 알아봐 글 끝까지 가린다 — 막는 쪽이고
        꼬리 뒤 글이 사라진다(머리말과 꼬리가 모두 숨은 글자면 꼬리에서 닫는다 — `MixedShapesTest`)."""
        body, zw = canary(64, 1), chr(0x200B)
        text = "앞 글" + chr(10) + "-----BEGIN" + " PRIVATE KEY-----" + chr(10) + body + chr(10) + "-----END" + zw + "PRIVATE KEY-----" + chr(10) + "뒤 글"
        self.assertEqual(engine.mask(text), "앞 글" + chr(10) + "[가림: 개인 키 블록]", "한계: 꼬리 뒤 글까지 가려진다")
        self.assertEqual(engine.mask(text.replace(zw, " ")), "앞 글" + chr(10) + "[가림: 개인 키 블록]" + chr(10) + "뒤 글", "대조: 진짜 공백판은 꼬리에서 닫는다")

    def test_known_limit_hidden_forms_rules_with_a_literal_space_do_not_read_a_hidden_character_as_that_space(self):
        """눈속임 풀이 규칙(②) 가운데 글자 그대로의 공백·탭을 요구하는 것(`--api-key` + 공백 + 값·`--cookie` + 공백 + 쿠키·`api_key` + 탭 + 값) — 숨은 글자가 그 자리를 대신하면 값이 가려지지 않는다. 가리기 출력에 한정되고 올리기 관문은 쓰지 않는다."""
        value = "Hq7" + S.body(8, S.ALNUM)                                                  # 열여섯 글자 미만 — 이름 + 값 규칙(`_SPACED_VALUE`)의 모양 조건 밖이라 눈속임 풀이 규칙만이 가린다
        zwsp = chr(0x200B)
        for name, real, hiddenform in (("--api-key", "curl --api-key " + value, "curl --api-key" + zwsp + value), ("--cookie", "curl --cookie sid=" + value, "curl --cookie" + zwsp + "sid=" + value),
                                       ("api_key 탭", "api_key\t" + value, "api_key" + zwsp + value)):
            with self.subTest(name):
                self.assertTrue(hidden(engine.mask(real), value), "진짜 공백(탭)판은 가려진다")
                self.assertFalse(hidden(engine.mask(hiddenform), value), "한계: 숨은 글자가 그 자리를 대신한 짧은 값은 아직 못 가린다 — 닫으면 이 단언을 뒤집는다")


class PlainTextUnchangedTest(unittest.TestCase):
    """정당한 숨은 글자가 든 평범한 글은 한 글자도 바뀌지 않는다 — 가린 글은 숨은 글자를 지운 글에 가린 것과 같고 키 모양도 관문 이름도 없다. 이름 낱말(`token`·`password`·`Bearer`)이 숨은 글자 곁에 있어도 마찬가지다."""

    EMOJI_FAMILY = chr(0x1F468) + chr(0x200D) + chr(0x1F469) + chr(0x200D) + chr(0x1F467)

    def samples(self):
        zwj, zwnj, shy, vs16, bom = chr(0x200D), chr(0x200C), chr(0xAD), chr(0xFE0F), chr(0xFEFF)
        persian = "می" + zwnj + "خواهم و کتاب" + zwnj + "ها را دیدم"
        hangul = "그" + zwnj + "는 학교" + zwnj + "에 갔다"
        stretched = "con" + shy + "sti" + shy + "tu" + shy + "tion" + " in" + shy + "ter" + shy + "na" + shy + "tion" + shy + "al" + shy + "iza" + shy + "tion"
        bidi = "text " + chr(0x202A) + "left" + chr(0x202C) + " " + chr(0x2066) + "isolated" + chr(0x2069) + " " + chr(0x200E) + "mark" + chr(0x200F)
        names = ("The bearer" + chr(0x200B) + " of the news said a basic" + shy + " token" + chr(0x200B) + " is not a password" + chr(0x200B) + " but a plain word.",
                 "Basic" + chr(0x200B) + "ideas and Bearer" + chr(0x2060) + "of news with secret" + shy + "ary notes and passwords" + chr(0x200B) + "go here.",
                 "token" + chr(0x200B) + "ized text and credential" + zwj + "s and sessionid" + chr(0x200B) + "s are plain words",
                 "-----BEGIN" + chr(0x200B) + "-----END and PRIVATE" + chr(0x200B) + "KEY words alone are not a block")
        return (self.EMOJI_FAMILY + " 가족 사진", "하트 " + chr(0x2764) + vs16 + " 이모지", persian, hangul, stretched, bom + "맨 앞에 BOM 이 있는 평범한 글입니다.", bidi,
                "에너지 절약 습관" + chr(0x200B) + "을 기록한다.", "가" + chr(0x3164) + "나 다" + chr(0x2800) + "라 마") + names

    def test_ordinary_text_with_legitimate_hidden_characters_keeps_its_masked_text_and_has_no_key_shape(self):
        for text in self.samples():
            clean = engine._strip_invisible(text)
            with self.subTest(text[:24]):
                self.assertEqual(engine.mask(text), engine.mask(clean), "가린 글이 지운 글에 가린 것과 같다")
                self.assertEqual(engine.mask(clean), clean, "가릴 것이 없는 글이다")
                self.assertFalse(engine.has_key_shape(text))
                self.assertFalse(engine.has_key_shape_anywhere(text))
                self.assertEqual(publish_pages.secret_labels(text), set())
                self.assertFalse(post_rules.would_be_masked(text))
                self.assertEqual(engine.safe_detail(text, 10_000), " ".join(clean.split()))

    def test_real_documents_with_hidden_characters_next_to_their_name_words_give_the_same_masked_text(self):
        rng = random.Random(20261201)
        marks = [chr(0x200B), chr(0x2060), chr(0xFEFF), chr(0xAD), chr(0x3164), chr(0x2800), chr(0x200D)]
        anchors = ("Bearer", "Basic", "token", "password", "secret", "credential", "-----BEGIN", "PRIVATE", "KEY-----", "sessionid", "passwd")
        names = ("docs/SECURITY.md", "AGENTS.md", "docs/DECISIONS.md", "tests/scan_samples.py")
        for name in names:
            lines = (ROOT / name).read_text(encoding="utf-8").split("\n")
            for round_number in range(5):
                start = rng.randint(0, max(0, len(lines) - 60))
                piece = "\n".join(lines[start:start + 60])
                for anchor in anchors:                                                      # 이름 낱말 바로 앞·뒤에 숨은 글자를 끼운다 — 틈 눈이 가장 가까이 보는 자리
                    piece = piece.replace(anchor, anchor + rng.choice(marks), 3)
                text = piece
                clean = engine._strip_invisible(text)
                with self.subTest(name=name, round=round_number):
                    self.assertEqual(engine.has_key_shape(text), engine.has_key_shape(clean))
                    self.assertEqual(engine.mask(text), engine.mask(clean), "숨은 글자를 끼웠다고 가린 글이 달라지면 안 된다")


class PerformanceTest(unittest.TestCase):
    """병적 입력이 선형 시간이다 — 틈 눈이 더해져도 제곱으로 느려지지 않는다. 시계에 기대는 것은 이 성장 시험과 십만 개 시험·서로 다른 숨은 글자 시험의 성장 비교뿐이고, 그것도 CPU 시간의 최솟값(벽시계는 포화된 PC 에서 몇 배로 밀린다)으로 재며 한 번 튄 것으로
    빨갛게 하지 않고(다시 재기) 상한을 선형(열 배)에서 멀리 둔다(`GROWTH_LIMIT`, 절대 시간 `LIMIT_SECONDS` 는 멈춤을 알아채는 안전망). 나머지는 시계 없이 일의 양을 센다(`work_of` — 글 전체를 훑은 규칙 수와 틈 눈이 따진 후보 수)."""

    SIZES = (6_400, 64_000)
    GROWTH_LIMIT = 40                                                          # 선형(10)과 제곱(100) 사이
    ATTEMPTS = 5
    DOC = "The token and the password of the account are kept secret. A bearer of news said credential rules apply. "

    @staticmethod
    def shapes(size):
        zwsp, bom = chr(0x200B), chr(0xFEFF)
        value = canary(30, 3)
        body = canary(64, 1)
        header = "-----BEGIN" + zwsp + "PRIVATE" + zwsp + "KEY-----"
        return {
            "숨은 글자만": zwsp * size,
            "-----BEGIN + 숨은 글자 반복": ("-----BEGIN" + zwsp) * (size // 11),
            "머리말 반복(꼬리 없음)": (header + "\n") * (size // 30),
            "머리말 + 본문 + 꼬리 반복": (header + "\n" + body + "\n-----END" + zwsp + "PRIVATE KEY-----\n") * (size // 160),
            "Bearer + 숨은 글자 반복": ("Bearer" + zwsp) * (size // 7),
            "Bearer + 숨은 글자 + 값 반복": ("Bearer" + zwsp + value + " ") * (size // 40),
            "Basic + 숨은 글자 반복": ("Basic" + zwsp) * (size // 6),
            "이름 + 숨은 글자 + 짧은 값 반복": ("password" + zwsp + "short") * (size // 13),
            "이름 + 숨은 글자 + 값 반복": ("token" + zwsp + value + " ") * (size // 40),
            "이름 + 숨은 글자 반복(긴 낱말로 이어짐)": ("token" + zwsp) * (size // 6),
            "이름 + 진짜 공백 + 숨은 글자": ("secret " + zwsp) * (size // 8),
            "이름 낱말만 길게 + 숨은 글자 하나": ("tokenizer_config_" + "a" * 14 + " ") * (size // 32) + zwsp,
            "키 한 글자마다 숨은 글자": ("".join(char + zwsp for char in "Bearer" + value) + " ") * (size // 74),
            "머리말 한 글자마다 숨은 글자": ("".join(char + zwsp for char in "-----BEGINPRIVATEKEY-----") + "\n") * (size // 52),
            "앞 낱말 + 숨은 글자 + Bearer 반복": ("word" + zwsp + "Bearer" + bom) * (size // 11),
            "복수 s 와 숨은 글자": ("passwords" + zwsp) * (size // 10),
            "숨은 글자 둘 사이 이름 낱말": ((zwsp + "token") * 3 + " ") * (size // 20),
            "이름 낱말이 많은 글 + 끝에 숨은 글자 하나": (PerformanceTest.DOC * (size // len(PerformanceTest.DOC) + 1))[:size] + zwsp + " 끝",
        }

    @staticmethod
    def work_of(call, text, gap_eye=True):
        """`call(text)` 가 한 일의 양을 시계 없이 센다 — `(글 전체를 훑은 규칙 수, 틈 눈이 받을지 따진 후보 수)`. 규칙 수는 사전 확인(`_applies`)을 통과한 횟수(통과한 규칙마다 글을 한 번 훑는다),
        후보 수는 `_gap_accepts` 가 불린 횟수다. `gap_eye=False` 는 틈 눈(`_gap_spans`·`_gap_shapes`)을 비워 옛(SECSEP2) 눈들만 남긴다. 같은 입력이면 이 PC 에서도 CI 의 느린 칸에서도 같은 값이다."""
        counts = {"passes": 0, "candidates": 0}
        real_applies, real_accepts = engine._applies, engine._gap_accepts

        def applies(view, low, need):
            found = real_applies(view, low, need)
            counts["passes"] += bool(found)
            return found

        def accepts(*args):
            counts["candidates"] += 1
            return real_accepts(*args)

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(engine, "_applies", applies))
            stack.enter_context(mock.patch.object(engine, "_gap_accepts", accepts))
            if not gap_eye:
                stack.enter_context(mock.patch.object(engine, "_gap_spans", lambda *args: []))
                stack.enter_context(mock.patch.object(engine, "_gap_shapes", lambda: ()))
            call(text)
        return counts["passes"], counts["candidates"]

    @staticmethod
    def cpu_seconds(call, text, floor=0.1):
        spent, calls = 0.0, 0
        while spent < floor and calls < 400:
            began = time.process_time()
            call(text)
            spent += time.process_time() - began
            calls += 1
        return spent / calls

    @classmethod
    def best(cls, call, text):
        return min(cls.cpu_seconds(call, text) for _ in range(2))

    def test_every_pathological_shape_is_fast_and_grows_linearly(self):
        calls = {"mask": engine.mask, "has_key_shape": engine.has_key_shape, "secret_labels": publish_pages.secret_labels}
        small, big = (self.shapes(size) for size in self.SIZES)
        for name in big:
            for call_name, call in calls.items():
                for _ in range(self.ATTEMPTS):
                    low, high = self.best(call, small[name]), self.best(call, big[name])
                    if high < LIMIT_SECONDS and high < max(low, 0.0005) * self.GROWTH_LIMIT:
                        break
                with self.subTest(shape=name, call=call_name):
                    self.assertLess(high, LIMIT_SECONDS, f"64,000자가 {LIMIT_SECONDS}초 안에 끝나지 않는다({self.ATTEMPTS}번 다시 재도)")
                    self.assertLess(high, max(low, 0.0005) * self.GROWTH_LIMIT, f"열 배 긴 입력이 {self.GROWTH_LIMIT}배 넘게 걸린다({self.ATTEMPTS}번 다시 재도) — 제곱 시간 의심")

    def test_a_long_text_with_a_hidden_character_and_many_name_words_is_not_made_slower_than_twice(self):
        """숨은 글자 하나와 이름 낱말이 많은 평범한 글(문서) — 틈 눈이 더해져도 일이 옛 눈들만 있을 때의 두 배를 넘지 않는다. **시계를 쓰지 않는다**(`work_of`): 글 전체를 훑은 규칙 수가 틈 눈을 비운 `mask` 의 두 배 이하이고,
        틈 눈은 이 글에서 후보를 하나도 따지지 않는다(이름 뒤에 값 모양이 없어 정규식이 일치시킨 것이 없다). 예전 이 시험은 '숨은 글자가 없는 같은 글' 과 시간을 견줬는데 처음부터 틀린 척도였다 — 숨은 글자가 든 글은 눈이 셋(지운 글·원문·이음)이라
        옛 코드에서도 네 배쯤 걸려서 시계가 흔들리면 빨개졌다. 시간으로 보는 것은 위 성장 시험(열 배 긴 글이 선형인가)이다."""
        text = self.DOC * 700 + chr(0x200B) + " 끝"
        old_passes, _old_candidates = self.work_of(engine.mask, text, gap_eye=False)
        passes, candidates = self.work_of(engine.mask, text)
        self.assertGreater(old_passes, 4, "대조: 옛 눈들이 실제로 글을 훑는다 — 이 시험이 빈 시험이 아니다")
        self.assertGreater(passes, old_passes, "틈 눈이 실제로 돈다 — 이 글에는 `bearer` 와 이름 낱말이 있어 틈 눈의 변형이 사전 확인을 통과한다")
        self.assertLessEqual(passes, 2 * old_passes, f"틈 눈이 옛 일의 두 배를 넘게 더한다({passes} 대 {old_passes})")
        self.assertEqual(candidates, 0, "이름 뒤에 값 모양이 없는 평범한 글에서 틈 눈은 후보를 하나도 따지지 않는다")

    def test_a_hundred_thousand_hidden_characters_in_a_gap_end_fast_and_are_found(self):
        """숨은 글자 십만 개가 공백 자리 하나를 이뤄도 찾고 빠르다. 일의 양(`work_of`)이 숨은 글자 수와 무관하다 — 만 개와 십만 개가 같은 규칙 수에 후보 하나(덩어리는 지운 자리 하나다) — 는 것을 시계 없이 못박고,
        시간은 열 배 긴 글이 선형인지만 본다(CPU 시간의 최솟값·다시 재기·선형의 네 배 상한, 절대 시간은 멈춤을 알아채는 안전망일 뿐이다)."""
        value = canary()
        small, big = ("앞 Bearer" + chr(0x200B) * count + value + " 뒤" for count in (10_000, 100_000))
        self.assertTrue(engine.has_key_shape(big))
        self.assertTrue(hidden(engine.mask(big), value))
        work = self.work_of(engine.mask, big)
        self.assertEqual(work, self.work_of(engine.mask, small), "일의 양이 숨은 글자 수에 따라 늘지 않는다")
        self.assertEqual(work[1], 1, "공백 자리 하나 = 후보 하나")
        for _ in range(self.ATTEMPTS):
            low, high = self.best(engine.mask, small), self.best(engine.mask, big)
            if high < LIMIT_SECONDS and high < max(low, 0.0005) * self.GROWTH_LIMIT:
                break
        self.assertLess(high, LIMIT_SECONDS, "십만 개가 안전망 시간 안에 끝나지 않는다")
        self.assertLess(high, max(low, 0.0005) * self.GROWTH_LIMIT, f"열 배 긴 글이 {self.GROWTH_LIMIT}배 넘게 걸린다({self.ATTEMPTS}번 다시 재도) — 제곱 시간 의심")

    def test_a_text_with_very_many_distinct_hidden_characters_is_read_in_linear_time(self):
        """독립 검증 S 권고-3 — 서로 다른 비-BMP 숨은 글자가 아주 많은 글에서 `hidden_as_space` 의 글자 모음 정규식이 제곱으로 느려졌다(1만 개 0.08초·10만 개 7.4초). 위치표로 바꾼 뒤 열 배 긴 글이 선형인지 본다
        (`hidden_as_space`·`secret_labels`). 결과도 견준다 — 덩어리마다 공백 한 칸이고 숨은 글자는 남지 않는다."""
        def distinct(count):
            chars = [chr(0xF0000 + number) if number < 65_000 else chr(0x100000 + number - 65_000) for number in range(count)]
            return "앞 " + "".join("ab" + char for char in chars) + " 뒤"

        small, big = distinct(10_000), distinct(100_000)
        self.assertGreater(len(set(big)), 100_000, "서로 다른 숨은 글자")
        read = engine.hidden_as_space(big)
        self.assertEqual(engine._strip_invisible(read), read, "숨은 글자는 남지 않는다")
        self.assertEqual(read.count(" "), 100_001, "덩어리 사이마다 공백 한 칸(맨 끝 덩어리는 뒤가 공백이라 지운다)")
        for call in (engine.hidden_as_space, publish_pages.secret_labels):
            for _ in range(self.ATTEMPTS):
                low, high = self.best(call, small), self.best(call, big)
                if high < LIMIT_SECONDS and high < max(low, 0.0005) * self.GROWTH_LIMIT:
                    break
            with self.subTest(call=call.__name__):
                self.assertLess(high, LIMIT_SECONDS, "십만 개가 안전망 시간 안에 끝나지 않는다")
                self.assertLess(high, max(low, 0.0005) * self.GROWTH_LIMIT, f"열 배 긴 글이 {self.GROWTH_LIMIT}배 넘게 걸린다({self.ATTEMPTS}번 다시 재도) — 제곱 시간 의심")


class GapBudgetTest(unittest.TestCase):
    """공백 자리 눈의 후보 훑기는 이음 눈과 같은 예산을 쓴다 — 받지 않는 후보가 병적으로 많아도 느려지지 않고, 숨은 글자가 먼 곳에 있으면 글 전체를 막지 않으며 곁에 있으면 글 전체를 표지 하나로 가린다(막는 쪽)."""

    @staticmethod
    def crowd(count):
        """영숫자 `X` 바로 뒤의 `bearer` 후보가 `count` 번 이어진다 — 경계가 안 맞고 틈이 비어 있어도 지운 자리가 아니라 받지 않으며, 후보마다 덩어리 끝까지 이어져 훑은 글자 수가 후보 수의 제곱으로 는다."""
        return ("X" + "bearer" + "A" * 24) * count

    def test_a_hostile_crowd_far_from_every_hidden_character_does_not_cap_the_text_and_the_tail_gap_is_found(self):
        value = canary()
        tail = "word" + ZW + "Bearer" + ZW + value + " next"
        text = self.crowd(1_400) + " " + "가나다 " * 4_000 + tail
        masked = engine.mask(text)
        self.assertTrue(engine.has_key_shape(text))
        self.assertNotEqual(masked, engine._CAPPED)
        self.assertEqual(masked.count("[가림"), 1, "뒤쪽 키 하나만 가려진다")
        self.assertTrue(hidden(masked, value), "뒤쪽 키가 남았다")
        self.assertIn("Xbearer" + "A" * 24, masked, "병적 덩어리는 숨은 글자에서 멀어 예전처럼 그대로다")
        self.assertTrue(publish_pages.secret_labels(text))

    def test_a_hostile_crowd_next_to_a_hidden_gap_caps_the_whole_text(self):
        value = canary()
        text = self.crowd(1_400) + " " + ZW + "word" + ZW + "Bearer" + ZW + value
        for call_name, output in (("mask", engine.mask(text)), ("safe_detail", engine.safe_detail(text, 10 ** 6)), ("display_text", display_text(text, 10 ** 6))):
            self.assertEqual(output, engine._CAPPED, call_name + ": 끝까지 볼 수 없는 글은 글 전체를 표지 하나로 가린다")
        self.assertTrue(engine.has_key_shape(text))
        self.assertTrue(publish_pages.secret_labels(text))

    def test_the_budget_machinery_takes_the_accept_function_in_both_the_whole_text_pass_and_the_windows(self):
        """`accept` 는 글 전체 훑기와 예산을 넘은 뒤의 창 훑기 둘 다에 넘어간다 — 작은 상한으로 두 길을 모두 지나게 한다."""
        pattern = engine._gap_variant(engine._BEARER)
        value = canary()
        text = "Xbearer" + "A" * 30 + " " + "가" * 40 + " Bearer" + value
        cuts = [len(text) - len(value)]
        seen = []

        def accept(found):
            seen.append(found.start())
            return found.start() == len(text) - len(value) - 6

        found = list(engine._loose_matches(pattern, text, engine._touching(cuts), limit=20, reach=60, accept=accept))
        self.assertEqual([item.start() for item in found if item is not None], [len(text) - len(value) - 6], "창 훑기가 받을지 정하는 함수로 뒤쪽 후보 하나만 받는다")
        self.assertGreater(len(seen), 1, "받을지 정하는 함수가 불렸다")
        without = [item for item in engine._loose_matches(pattern, text, engine._touching(cuts), limit=20, reach=60) if item is not None]
        self.assertTrue(without, "함수가 없으면 닿는지(touching)로 정한다")


class LongTextTest(unittest.TestCase):
    """20만 자를 넘는 글 — `has_key_shape_anywhere`(올리기 직전 관문이 쓴다)가 겹친 창으로 끝까지 보고, 공백 자리를 숨은 글자가 대신한 키가 창 경계에 걸쳐도 놓치지 않는다. 숨은 글자 덩어리가 아주 길어도 같다."""

    STEP = 150_000 - 4_096                                                   # 창 시작 간격(겹침 4096)

    def test_a_gap_key_far_behind_the_first_two_hundred_thousand_characters_is_found_wherever_it_sits_against_a_window_edge(self):
        value = canary(36, 5)
        key = "Bearer" + ZW + value
        for offset in (-40, -10, -1, 0, 1, 10, 40, 4_000):
            head = "a " * ((self.STEP + offset) // 2)
            text = head + key + " b" * 60_000
            with self.subTest(offset=offset):
                self.assertGreater(len(text), 200_000)
                self.assertTrue(engine.has_key_shape_anywhere(text))
                self.assertTrue(publish_pages.secret_labels(text))
        header = "-----BEGIN" + ZW + "PRIVATE" + ZW + "KEY-----\n" + canary(64, 1)
        text = "a " * 130_000 + header + " b" * 30_000
        self.assertTrue(engine.has_key_shape_anywhere(text))
        self.assertFalse(engine.has_key_shape_anywhere("a " * 130_000 + "Bearer " + "b" * 8 + ZW + " b" * 30_000), "대조: 값이 짧으면 막지 않는다")

    def test_a_gap_key_whose_hidden_run_is_thousands_of_characters_long_and_sits_across_a_window_edge_is_found(self):
        value = canary(36, 5)
        run = ZW * 6_000
        text = "a " * ((self.STEP - 3_000) // 2) + "Bearer" + run + value + " b" * 40_000
        self.assertGreater(len(text), 200_000)
        self.assertTrue(engine.has_key_shape_anywhere(text), "덩어리를 하나로 줄여(`_collapse_hidden`) 창 경계에 걸리지 않는다")
        self.assertTrue(publish_pages.secret_labels(text))


class StructureTest(unittest.TestCase):
    """구조 — 숨은 글자 집합의 복제본이 없다·호출 규약·소스에 숨은 글자가 글자로 적혀 있지 않다."""

    def test_the_new_code_has_no_second_list_of_hidden_characters(self):
        source = SOURCES["mask"].read_text(encoding="utf-8")
        self.assertEqual(source.count(chr(92) + "u200b"), 1, "숨은 글자 범위 목록(`_INVISIBLE`)은 이 소스에 하나뿐이다")
        self.assertEqual(source.count("_HIDDEN = frozenset("), 1)
        start = source.index("# ---- 네 번째 눈: 공백 자리 눈")
        end = source.index("def _chain_spans(")
        piece = source[start:end]
        for forbidden in ("unicodedata", "_INVISIBLE =", "_HIDDEN =", chr(92) + "u", "0x200B", "0x200C", "0x200D", "0x2060", "0xFEFF", "0x3164", "0x2800", "0x34F", "0x115F"):
            self.assertNotIn(forbidden, piece, f"새 구역이 숨은 글자 집합을 따로 만든다: {forbidden}")
        self.assertEqual(source.count("_SPACE_LIKE = frozenset("), 1, "공백 모양 글자(범주 Zs)의 목록은 하나뿐이다 — 숨은 글자 집합과 따로이며 시험이 모든 코드 포인트에서 범주와 견준다")
        self.assertIn("_strip_invisible(text)", piece, "숨은 글자 집합은 `_strip_invisible` 한 곳에서 온다")
        pages_source = SOURCES["pages"].read_text(encoding="utf-8")
        function = pages_source[pages_source.index("def secret_labels("):pages_source.index("def check_post(")]
        self.assertIn("hidden_as_space(text, clean)", function)
        self.assertIn("anchored_space_read(text, clean)", function, "올리기 직전 관문의 넷째 눈")
        self.assertNotIn("unicodedata", function)

    def test_the_helper_names_exist_and_the_sources_point_at_the_decision(self):
        for name in ("_gap_source", "_gap_variant", "_gap_chain", "_gap_shapes", "_gap_accepts", "_gap_matches", "_gap_expand", "_gap_spans", "hidden_as_space", "_GAP_BOUND", "_GAP_SPACES", "_GAP_META", "_class_end", "_ascii_alnum", "_SPACE_LIKE", "_SPACE_LIKE_RE",
                     "anchored_space_read", "_ANCHORS", "_ANCHOR_SIDES", "_spaced_at", "_SPACE_LIKE_TABLE"):
            self.assertTrue(hasattr(engine, name), name)
        for name, path in SOURCES.items():
            self.assertIn("D-822", path.read_text(encoding="utf-8"), name)

    def test_the_sources_have_no_raw_hidden_character_and_no_second_gate_function(self):
        for name, path in SOURCES.items():
            source = path.read_text(encoding="utf-8")
            for _name, code in FOUR + HEAVY[4:]:
                self.assertNotIn(chr(code), source, f"{name}: {label(code)} 글자가 소스에 그대로 적혀 있다")
        source = SOURCES["pages"].read_text(encoding="utf-8")
        self.assertEqual(source.count("def secret_labels("), 1)

    def test_the_gate_takes_the_text_as_it_is_sent(self):
        self.assertIn("보내는 글 그대로", publish_pages.secret_labels.__doc__)
        self.assertIn("공백 자리 눈", publish_pages.secret_labels.__doc__)


class DocsTest(unittest.TestCase):
    """문서 세 곳(결정 행 둘·보안 문서 소절·켜기 전 필수 조건 표 행)이 있고 말하는 것이 코드와 같다 — 이 묶음의 글은 번호와 낱말로 찾는다(다른 묶음의 행이 늘어도 깨지지 않게 최댓값은 못박지 않는다).
    변경 이력(`CHANGELOG.md`)은 이 묶음이 고치지 않는다(1.0.0 절은 공개된 릴리스 본문과 같아야 한다) — 그래서 그곳의 줄을 확인하는 시험은 없다."""
    HEADING = "### 공백 자리를 숨은 글자가 대신한 모양과 틈 눈(SECSEP3 — D-822)"

    @staticmethod
    def read(rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def plain(self, text, what):
        self.assertNotIn(chr(126), text, what + ": 물결표")
        self.assertNotRegex(text, r"(?i)(https?|ftp)://|www[.]", what + ": 웹 주소")
        self.assertNotIn("@@", text, what + ": 채우지 않은 자리")
        self.assertNotIn("{" * 2, text, what + ": 이중 중괄호")
        self.assertNotIn("}" * 2, text, what + ": 이중 중괄호")

    def decision_row(self, number):
        lines = self.read("docs/DECISIONS.md").splitlines()
        mine = [index for index, line in enumerate(lines) if line.startswith(f"| {number} |")]
        self.assertEqual(len(mine), 1, f"{number} 행은 정확히 한 줄이어야 한다")
        row = lines[mine[0]]
        self.assertTrue(lines[mine[0] - 1].startswith("| D-"), "큰 결정 표 안(앞 줄이 결정 행)이어야 한다 — 문서 끝에 새 표를 붙이지 않는다")
        self.assertTrue(row.rstrip().endswith("|") and row.split("|")[2].strip() == "2026-12-01")
        self.assertNotIn(" | ", row[len(f"| {number} | 2026-12-01 | "):-1], "결정 칸 속의 세로줄은 색인이 칸 나눔으로 읽는다")
        self.plain(row, number + " 행")
        return row

    def test_the_design_decision_row_says_what_it_decided_and_what_it_did_not_touch(self):
        row = self.decision_row("D-822")
        for word in ("SECSEP3", "D-821", "틈 눈", "`hidden_as_space`", "`secret_labels`", "`_gap_variant`", "`_gap_accepts`", "`_union_replace`", "합집합", "사전 확인", "일관성 표", "`scan.py`", "`refuse.py`",
                     "`capabilities.py`", "T2", "`p12`·`p13`", "`SpaceRuleListTest`", "코드로 뽑았다", "공백 + 숨은 글자 + 공백", "`accept`", "256자", "단일 출처", "`_invisible_as_spaces`", "`CHANGELOG.md`", "`Basic`", "공백 모양 글자", "U+1680", "범주 Zs",
                     "`anchored_space_read`", "넷째 눈", "독립 검증 S 의 필수-1·필수-2", "여든 개 남짓"):
            self.assertIn(word, row, word)

    def test_the_limits_decision_row_lists_every_known_limit_the_tests_pin(self):
        row = self.decision_row("D-823")
        for word in ("`scan.py`", "`_hidden_forms`", "`--api-key`", "`mask_block`", "`Authorization`", "공백 + 숨은 글자 + 공백", "막는 쪽", "`SpaceRuleListTest`", "`KnownLimitsTest`", "켜기 확인 문장", "공백 모양 글자", "⑧",
                     "`mask_block` 은 20만 자 넘는 글을 줄 단위로 나눌 때", "`RedactingStream`", "키릴", "`BearerTokenValidatorFactory`", "탭도 같다", "⑬", "257자", "`clean`"):
            self.assertIn(word, row, word)
        design = self.decision_row("D-822")
        for name, reason in SpaceRuleListTest.KNOWN_LIMITS.items():
            self.assertIn("`" + name.split(".", 1)[1] + "`", design, name + ": 알려진 한계 칸의 규칙 이름이 D-822 의 목록에 있다")
            self.assertGreater(len(reason), 20, name + ": 이유를 적었다")

    def test_the_measurement_decision_row_lists_what_was_measured_and_every_changed_existing_test(self):
        row = self.decision_row("D-824")
        for word in ("D-822", "새 시험 모듈", "고치기 전 빨강", "28,340", "6,086", "바꾼 기존 시험", "삭제 0", "변이 시험", "동등 변이", "차분 시험", "퍼즈", "성능", "선형",
                     "test_closed_a_space_replaced_by_a_hidden_character_is_found_in_the_shapes_that_need_a_literal_space",
                     "test_the_switch_on_conditions_table_lists_this_bundle_and_the_blogger_convention", "tests/test_wbm_space_guard.py"):
            self.assertIn(word, row, word)
        for pinned in ("test_closed_a_space_replaced_by_a_hidden_character_is_found_in_the_shapes_that_need_a_literal_space",):
            glue = (ROOT / "tests" / "test_security_glue_eyes.py").read_text(encoding="utf-8")
            self.assertIn("def " + pinned, glue, "행이 적은 뒤집은 시험이 앞 갈래 모듈에 있다")
            self.assertNotIn("def test_known_limit_a_space_replaced_by_a_hidden_character_is_not_found", glue, "옛 이름은 새 이름이 대신한다")

    def test_the_security_document_has_the_section_inside_the_scan_section_with_its_limits(self):
        text = self.read("docs/SECURITY.md")
        start = text.index("## 본문 속 Secret 형태 검사")
        end = text.index(chr(10) + "## ", start + 5)
        self.assertEqual(text.count(self.HEADING), 1)
        self.assertTrue(start < text.index(self.HEADING) < end, "저장 검사 절 안에 있어야 한다")
        part = text[text.index(self.HEADING):end]
        self.assertTrue(part.startswith(self.HEADING))
        self.assertNotIn(chr(10) + "### ", part[len(self.HEADING):], "이 소절 하나만 잘라 읽는다")
        for word in ("틈 눈", "`_gap_variant`", "`_gap_accepts`", "`_gap_spans`", "`hidden_as_space`", "`secret_labels`", "`_union_replace`", "`_strip_invisible`", "단일 출처", "빠짐없는 목록", "`SpaceRuleListTest`",
                     "공백 + 숨은 글자 + 공백", "합집합", "사전 확인", "앞내다보기 속 `*` 는 256자로 막는다", "한계(사실대로)", "`scan.py`", "`_hidden_forms`", "`mask_block`", "`unexpected_line`", "`Basic`", "tests/test_security_gap_eyes.py", "공백 모양 글자", "U+1680", "⑧",
                     "test_closed_a_space_replaced_by_a_hidden_character_is_found_in_the_shapes_that_need_a_literal_space", "손이 아니라 코드로 뽑는다",
                     "`anchored_space_read`", "열쇠 낱말 곁 공백 읽기", "넷째 눈", "`RedactingStream`", "⑬", "`BearerTokenValidatorFactory`"):
            self.assertIn(word, part, word)
        self.plain(part, "보안 문서의 새 소절")

    def test_the_old_limit_three_and_the_table_row_and_the_copy_guard_sentence_say_it_is_closed(self):
        text = self.read("docs/SECURITY.md")
        old = text[text.index("### 숨은 글자 앞붙임과 원문 눈(SECSEP2 — D-820)"):text.index(self.HEADING)]
        self.assertEqual(old.count("**닫혔다(D-822)**"), 1, "SECSEP2 소절의 한계 ③ 끝에 닫혔다 문장 하나")
        self.assertIn("후속 갈래 SECSEP3 가 닫는다(D-821", old, "옛 문장은 그대로 두고 끝에 덧붙였다 — 줄을 재서식하지 않는다")
        self.assertIn("SECSEP3 ① 이 닫기 전에는 엔진이 못 가렸으므로(D-822 가 닫았다", text, "1b 복사 길 한계 문장")
        section = text.split("### 켜기 전 필수 조건", 1)[1].split(chr(10) + "## ", 1)[0]
        row = [line for line in section.splitlines() if line.startswith("| ") and "SECSEP3" in line]
        self.assertEqual(len(row), 1)
        self.assertIn("묶였다", row[0])
        self.assertNotIn("안 묶임", row[0])
        self.assertNotIn("그 갈래가 병합되기 전에는", row[0], "옛 차단 문장은 닫혔다")
        decision = self.read("docs/DECISIONS.md")
        d820 = next(line for line in decision.splitlines() if line.startswith("| D-820 |"))
        self.assertEqual(d820.count("닫힘: D-822."), 1, "D-820 ⑦(다)의 끝에 닫힘 표시 하나")
        self.assertIn("이 모양은 후속 갈래 SECSEP3 가 닫는다(D-821", d820)

    def test_the_docs_state_the_real_number_of_tests_of_this_module(self):
        """결정 행 D-824 가 적은 이 모듈의 시험 개수가 실제와 같다 — 시험을 더하거나 빼면 문서의 수도 같이 고친다(앞 갈래의 문서 수치가 마지막 코드와 어긋났던 일 — 독립 검증 S 권고 5)."""
        count = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        lines = self.read("docs/DECISIONS.md").splitlines()
        mine = [line for line in lines if line.startswith("| D-824 |")]
        if not mine:
            self.skipTest("D-824(시험·측정 행)가 아직 없다")
        self.assertIn(f"새 시험 모듈 `tests/test_security_gap_eyes.py` {count}개", mine[0])


if __name__ == "__main__":
    unittest.main()
