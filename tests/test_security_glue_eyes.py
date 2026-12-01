"""숨은 글자 '앞붙임' 구멍 시험(SECSEP2, 결정 D-820) — 가리기 엔진(`security/mask.py`)의 원문 눈·이음 눈, 올리기 직전 관문(`publish/pages.py` 의 `secret_labels`)의 두 눈, 글 미리보기(`ui/core/post_rules.py`)의
변환 앞 정리. SECSEP(D-760)의 독립 검증이 직접 재현한 길: 키 앞에 영숫자 낱말과 숨은 글자(ZWSP·WJ·ZWJ·BOM …)가 붙으면(낱말 + 숨은 글자 + 키) 엔진 전용 모양 전부가 엔진·관문을 지났고(실측 28건, 재확인 15/15),
미리보기 변환기는 줄 구분 글자 U+0085·U+2028·U+2029 를 공백으로 바꿔 키를 쪼갰다(513건 중 78).

지키는 것:
  1) **같은 입력에서 같은 판정**: 스물두 모양(여섯 유형 여덟 + 엔진 전용 열넷) × 숨은 글자 넷 × 붙임 자리(앞·뒤·양쪽)·쪼갬·섞임 여덟 자리 — 엔진 다섯 입구(`mask`·`safe_detail`·`display_text`·`has_key_shape`·
     `has_key_shape_anywhere`)와 올리기 직전 관문(`secret_labels`)이 모두 막거나 가리고, 가린 글에 키의 연속 여섯 글자가 없으며 표지는 키마다 하나다. 진짜 가져오기(`import_post`)·진짜 관문(`run_gates`)·미리보기가 같은 판정이다.
  2) **합집합 구간 한 번 가리기**: 눈이 찾은 구간을 원문 자리의 합집합으로 묶어 한 번에 가린다 — 앞 조각만 가려 뒷조각이 남거나 표지가 겹치지 않는다(`_union_replace`·위치표 `_hidden_cuts`·`_raw_index`).
  3) **줄 구분 글자 아홉 × 미리보기**: 아홉 글자 어느 것으로 키를 쪼개도·붙여도 미리보기에 키가 없다(검증자 `b03` 표본 방식). 이미 저장된 옛 글도 같고 검토는 예전처럼 거절한다.
  4) **평범한 글은 한 글자도 바뀌지 않는다**: 숨은 글자만 낀 평범한 글·키 모양이 낱말에 자연스럽게 붙은 글의 출력은 숨은 글자를 지운 글에 가린 것과 같다.
  5) **병적 입력**: 숨은 글자만 반복·키 붙임 반복·한 글자 사이마다 — 6,400·64,000자에서 선형 시간이다(새 정규식은 경계 조각만 뺀 같은 패턴 — 다시 훑는 횟수에 상한이 있다).
가짜 비밀은 모두 실행할 때 조각을 이어 붙여 만든다. 네트워크·실제 비밀 없이 돈다.
"""
import base64
import random
import re
import sys
import tempfile
import time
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
from chanceblog_desktop.security import mask as engine, refuse, scan  # noqa: E402
from chanceblog_desktop.service import gate, projects  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import post_rules, posts  # noqa: E402
from chanceblog_desktop.ui.core.text import display_text  # noqa: E402

SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
HEX = "0123456789abcdef"
NINE = (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x1F, 0x85, 0x2028, 0x2029)                      # 줄 구분 글자 아홉
HIDDEN = (("ZWSP", 0x200B), ("WJ", 0x2060), ("ZWJ", 0x200D), ("BOM", 0xFEFF))             # 숨은 글자 넷(검증자 b02 와 같다)
PLACES = ("leading", "trailing", "both", "split", "leading+split", "trailing+split", "both+split", "both+split3")
LIMIT_SECONDS = 3.0                                                                       # 64,000자 병적 입력 한 건의 CPU 시간 상한(눈이 셋이라 SECSEP 의 0.5초보다 넉넉히 — 선형이면 한참 안쪽)
SOURCES = {"mask": ROOT / "src" / "chanceblog_desktop" / "security" / "mask.py", "post_rules": ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "post_rules.py",
           "pages": ROOT / "src" / "chanceblog_desktop" / "publish" / "pages.py"}
BLOGGER_FLOW = ROOT / "src" / "chanceblog_desktop" / "service" / "blogger_flow.py"                # Blogger 초안 길의 보내기 직전 검사(`check_post`)
BLOGGER_CONVERTER = ROOT / "src" / "chanceblog_desktop" / "render" / "blogger.py"                 # 같은 길의 변환기(`render_blogger_post`)
BLOGGER_HIDDEN = (("VT", 0x0B), ("FS", 0x1C), ("DEL", 0x7F), ("PUA", 0xE000), ("ZWSP", 0x200B), ("FF", 0x0C), ("BEL", 0x07))     # 변환기가 지우는 글자(제어 글자·사용자 지정 영역)와 HTML 에 남는 글자(ZWSP) — 독립 검증 S 의 필수-1 표본
BLOGGER_PLACES = ("leading", "both", "split")
BLOGGER_CODES = ("SECRET_IN_TEXT_BLOCKED", "SECRET_SHAPE_FOUND")                                  # 보내기 직전 검사가 키 모양에 내는 두 오류 코드
BOM, ZWSP = chr(0xFEFF), chr(0x200B)
SCHEME = "ht" + "tps://"                                                                   # 주소 모양 글은 조립해서 쓴다(새 시험 글에 웹 주소를 두지 않는다)


def label(code):
    return f"U+{code:04X}"


def shapes():
    """(이름, 여섯 유형인가, 앞 낱말, 키) — 앞 낱말은 키 모양의 일부다(`Bearer `). 여섯 유형 여덟 + 엔진 전용 열넷. 키는 모두 조립한다."""
    return (
        ("aws", True, "", S.aws()), ("aws-ASIA", True, "", S.aws("ASIA", 16, 11)), ("github", True, "", S.github()), ("github_pat", True, "", S.github_pat(40, 3)),
        ("google", True, "", S.google()), ("jwt", True, "", S.jwt()), ("ya29", True, "", S.ya29(40, 6)), ("bearer", True, "Bearer ", S.bearer_value()),
        ("slack", False, "", "xo" + "xb-" + "1234567890-" + S.body(24, S.ALNUM)), ("openai", False, "", "sk-" + "proj-" + S.body(40, S.B64URL)),
        ("anthropic", False, "", "sk-" + "ant-" + "api03" + "-" + S.body(40, S.B64URL)), ("stripe", False, "", "sk_" + "live_" + S.body(28, S.ALNUM)),
        ("gitlab", False, "", "gl" + "pat-" + S.body(24, S.B64URL)), ("npm", False, "", "npm_" + S.body(36, S.ALNUM)), ("hf", False, "", "hf_" + S.body(36, S.ALNUM)),
        ("groq", False, "", "gs" + "k_" + S.body(46, S.ALNUM, 5)), ("nvidia", False, "", "nv" + "api-" + "A1" + S.body(48, S.B64URL, 8)),
        ("sendgrid", False, "", "S" + "G." + S.body(22, S.B64URL, 1) + "." + S.body(43, S.B64URL, 2)),
        ("slack-xapp", False, "", "xa" + "pp-1-" + S.body(10, S.UPPER_DIGITS, 2) + "-" + "1234567890" + "-" + S.body(34, S.ALNUM, 7)),
        ("stripe-rk", False, "", "rk" + "_live_" + S.body(30, S.ALNUM, 12)), ("replicate", False, "", "r8" + "_" + S.body(37, S.ALNUM, 15)),
        ("digitalocean", False, "", "do" + "p_v1_" + "".join(HEX[(i * 7 + 3) % 16] for i in range(64))), ("shopify", False, "", "sh" + "pat_" + "".join(HEX[(i * 5 + 1) % 16] for i in range(32))),
    )


def place(lead, token, ch, where):
    """키 모양(`lead + token`)을 숨은 글자 `ch` 와 영숫자 낱말로 붙이거나 키 속을 쪼갠 글 — 여덟 자리(앞·뒤·양쪽 붙임, 한 번 쪼갬, 붙임 + 쪼갬 셋, 양쪽 붙임 + 세 조각)."""
    half, third = len(token) // 2, len(token) // 3
    split = token[:half] + ch + token[half:]
    return {"leading": "word" + ch + lead + token, "trailing": lead + token + ch + "next", "both": "word" + ch + lead + token + ch + "next", "split": lead + split,
            "leading+split": "word" + ch + lead + split, "trailing+split": lead + split + ch + "next", "both+split": "word" + ch + lead + split + ch + "next",
            "both+split3": "word" + ch + lead + token[:third] + ch + token[third:2 * third] + ch + token[2 * third:] + ch + "next"}[where]


def hidden(output, token):
    """출력에 키의 연속 여섯 글자가 하나도 없는가(실패 출력에 키를 찍지 않으려고 불리언만)."""
    return not S.leaked(output, token, 6)


def sentence(piece):
    return "값은 " + piece + " 입니다"


def engine_verdicts(text, token):
    """엔진 다섯 입구의 판정(참 = 막았거나 가렸다)."""
    return {"mask": hidden(engine.mask(text), token), "safe_detail": hidden(engine.safe_detail(text), token), "display_text": hidden(display_text(text, 4000), token),
            "has_key_shape": engine.has_key_shape(text), "has_key_shape_anywhere": engine.has_key_shape_anywhere(text)}


def render(body):
    project = ContentProject.new("제목", body, now="2026-11-02T00:00:00Z")
    return render_pages_post(project, category=ss.KO_PARAMS.category, lang="ko", image_url=ss.KO_PARAMS.image_url, tags=ss.KO_PARAMS.tags, now=ss.NOW).text


def preview_text(markdown):
    return "\n".join(block.text for block in post_rules.build_preview(markdown).blocks)


def overlapping_crowd(count):
    """후보가 서로 겹치는 병적 덩어리 — 영숫자 `X` 바로 뒤의 `sk-proj-` 후보(앞이 영숫자라 경계가 안 맞는다)가 `count` 번 이어지고 후보마다 덩어리 끝까지 이어진다(꼬리 글자 모음에 붙임표가 든다). 훑은 글자 수가 후보 수의 제곱으로 는다."""
    return ("X" + "sk-" + "proj-" + "A" * 24) * count


def loose_pattern(word):
    """가리기 사슬에서 바꿀 글에 `word` 가 든 항목의 경계 없는 패턴(이음 눈이 거는 것)."""
    return next(pattern for pattern, replacement, _need in engine._relaxed_chain() if word in replacement)


def loose_spans(pattern, text, cuts, **limits):
    """`_loose_matches` 의 결과를 [(시작, 끝) …] 로(None 은 그대로) — 상한은 이름 붙은 인자로 줄여 작은 글에서 경계를 본다."""
    return [None if item is None else item.span() for item in engine._loose_matches(pattern, text, engine._touching(cuts), **limits)]


class EyesAgreeTest(unittest.TestCase):
    """엔진 다섯 입구와 올리기 직전 관문이 같은 입력에서 같은 판정이다 — 모양 × 숨은 글자 × 여덟 자리."""

    def test_every_shape_with_every_hidden_character_in_every_place_is_hidden_found_and_marked_once(self):
        failures, count = [], 0
        for name, _six, lead, token in shapes():
            for hidden_name, code in HIDDEN:
                for where in PLACES:
                    text = sentence(place(lead, token, chr(code), where))
                    verdicts = engine_verdicts(text, token)
                    verdicts["secret_labels"] = bool(publish_pages.secret_labels(text))
                    verdicts["one_marker"] = engine.mask(text).count("[가림") == 1
                    bad = [key for key, ok in verdicts.items() if not ok]
                    if bad:
                        failures.append((name, hidden_name, where, bad))
                    count += 1
        self.assertGreater(count, 600)
        self.assertEqual(failures, [], f"{len(failures)}건이 새거나 표지 개수가 다르다")

    def test_the_whole_key_without_a_hidden_character_is_caught_by_every_path_so_the_matrix_is_not_empty(self):
        for name, _six, lead, token in shapes():
            with self.subTest(name):
                text = sentence(lead + token)
                self.assertEqual([key for key, ok in engine_verdicts(text, token).items() if not ok], [])
                self.assertTrue(publish_pages.secret_labels(text))
                self.assertEqual(engine.mask(text).count("[가림"), 1)

    def test_the_nine_line_separators_reaching_the_engine_raw_get_the_same_verdicts(self):
        """아홉 글자가 원문 그대로 엔진에 닿아도(변환기를 안 지나는 길 — 로그·오류 문구·관문) 같은 판정이다."""
        failures = []
        for name, _six, lead, token in shapes():
            for code in NINE:
                for where in PLACES:
                    text = sentence(place(lead, token, chr(code), where))
                    verdicts = engine_verdicts(text, token)
                    verdicts["secret_labels"] = bool(publish_pages.secret_labels(text))
                    bad = [key for key, ok in verdicts.items() if not ok]
                    if bad:
                        failures.append((name, label(code), where, bad))
        self.assertEqual(failures, [])

    def test_the_gate_names_the_kind_from_the_eye_that_found_it_and_never_shows_the_key(self):
        """숨은 글자로 쪼갠 여섯 유형은 지운 글 눈이, 붙은 여섯 유형은 원문 눈이 이름을 붙이고, 엔진 전용 모양은 일반 이름이다 — 돌려주는 것은 이름뿐이다."""
        aws, jwt = S.aws(), S.jwt()
        stripe = "sk_" + "live_" + S.body(28, S.ALNUM)
        split = sentence(aws[:9] + chr(0x200B) + aws[9:])
        glued = sentence("word" + chr(0x200B) + aws)
        self.assertEqual(publish_pages.secret_labels(split), {scan.KIND_LABELS["aws_access_key"]}, "지운 글 눈")
        self.assertEqual(publish_pages.secret_labels(glued), {scan.KIND_LABELS["aws_access_key"]}, "원문 눈")
        self.assertEqual(publish_pages.secret_labels(sentence("word" + chr(0x2060) + jwt)), {scan.KIND_LABELS["oauth_token"]}, "원문 눈 — 저장 검사의 이름(JWT)")
        self.assertEqual(publish_pages.secret_labels(sentence(jwt[:20] + chr(0x200B) + jwt[20:])), {scan.KIND_LABELS["oauth_token"]}, "지운 글 눈 — 저장 검사의 이름(쪼갠 JWT)")
        slack = "xo" + "xb-" + "1234567890-" + S.body(24, S.ALNUM)
        self.assertEqual(publish_pages.secret_labels(sentence("word" + chr(0x200B) + slack)), {"Slack 토큰"}, "원문 눈 — 정본 패턴의 이름")
        self.assertEqual(publish_pages.secret_labels(sentence(slack[:12] + chr(0x200B) + slack[12:])), {"Slack 토큰"}, "지운 글 눈 — 정본 패턴의 이름")
        self.assertEqual(publish_pages.secret_labels(sentence("word" + chr(0x200B) + stripe)), {"키·토큰 모양"}, "엔진 전용 모양")
        for text, token in ((split, aws), (glued, aws), (sentence("word" + chr(0x200B) + stripe), stripe)):
            self.assertTrue(hidden(repr(publish_pages.secret_labels(text)), token))

    def test_a_key_is_found_by_the_raw_eye_alone_when_a_line_separator_is_the_space_in_bearer_value(self):
        """`Bearer` 와 값 사이의 공백 노릇을 하는 구분 글자(정규식 공백으로 읽힌다) — 지운 글은 낱말에 붙어 못 찾고 원문 눈만 찾는다."""
        value = S.bearer_value()
        for code in NINE:
            text = "머리 Bearer" + chr(code) + value + " 끝"
            with self.subTest(label(code)):
                self.assertTrue(engine.has_key_shape(text), "has_key_shape")
                self.assertTrue(hidden(engine.mask(text), value), "mask")
                self.assertTrue(publish_pages.secret_labels(text), "secret_labels")

    def test_a_line_separator_that_plays_a_literal_space_of_a_shape_is_read_as_that_space_by_the_raw_eye(self):
        """개인 키 머리말의 공백(`BEGIN` 과 `PRIVATE KEY` 사이)·이름 뒤 구분자 없는 값(`password 값`)처럼 글자 그대로의 공백을 요구하는 모양에서 구분 글자가 그 공백 노릇을 한다 —
        예전 미리보기는 변환기가 이 글자를 공백으로 바꿔 줘서 가려졌고, 원문 눈이 같은 일을 해야 새지 않는다."""
        body = S.body(64, S.ALNUM, 1)
        spaced_value = S.body(24, S.ALNUM, 3)
        for code in NINE:
            sep = chr(code)
            text = "앞\n-----BEGIN" + sep + "PRIVATE KEY-----\n" + body + "\n-----END PRIVATE KEY-----\n뒤"
            with self.subTest(label(code)):
                masked = engine.mask(text)
                self.assertTrue(hidden(masked, body), "개인 키 블록 몸통")
                self.assertIn("개인 키 블록", masked)
                self.assertTrue(engine.has_key_shape(text))
                named = "설정 password" + sep + spaced_value + " 끝"
                self.assertTrue(hidden(engine.mask(named), spaced_value), "이름 뒤 값")
        self.assertEqual(engine._spaced("a" + chr(0x2028) + "b" + chr(0x200B) + "c", "abc"), "a b" + chr(0x200B) + "c", "공백으로 읽히는 것만 공백으로 — 같은 길이")
        plain = "abc 가나"
        self.assertIs(engine._spaced(plain, plain), plain, "지운 것이 없으면 같은 글")


class UnionDesignTest(unittest.TestCase):
    """가리기는 눈마다 따로 가리지 않고 원문 자리의 합집합 구간을 한 번에 가린다(D-820)."""

    def test_the_position_table_maps_every_kept_character_back_to_the_original(self):
        rng = random.Random(20261126)
        alphabet = list("abcXYZ019 가나😀") + [chr(code) for code in NINE] * 3 + [chr(0x200B), chr(0x2060), chr(0xFEFF), chr(0xAD), "\n", "\r\n"]
        for round_number in range(400):
            text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 80)))
            clean = engine._strip_invisible(text)
            mapping = engine._hidden_cuts(text, clean)
            kept = [at for at, char in enumerate(text) if engine._strip_invisible(char) != ""]               # 글자 하나씩 엔진에 물어 남는 자리를 따로 센다
            with self.subTest(round_number):
                self.assertEqual(len(mapping), len(text) - len(clean))
                self.assertEqual(mapping, sorted(mapping))
                self.assertEqual([engine._raw_index(index, mapping) for index in range(len(clean))], kept)
                for index, char in enumerate(clean):
                    self.assertEqual(text[engine._raw_index(index, mapping)], char)

    def test_touching_means_a_hidden_character_was_removed_inside_or_right_at_an_edge_of_the_match(self):
        touches = engine._touching([3, 3, 7])
        self.assertTrue(touches(3, 5), "시작 자리")
        self.assertTrue(touches(0, 3), "끝 자리")
        self.assertTrue(touches(2, 9), "안")
        self.assertFalse(touches(4, 6), "사이")
        self.assertFalse(touches(8, 9), "뒤")
        self.assertFalse(touches(0, 2), "앞")
        self.assertFalse(engine._touching([])(0, 9), "지운 글자가 없다")

    def test_loose_matches_skip_the_untouched_ones_and_restart_just_after_their_start(self):
        pattern = re.compile("AA")
        found = [item.span() for item in engine._loose_matches(pattern, "AAA", engine._touching([3])) if item is not None]
        self.assertEqual(found, [(1, 3)], "첫 일치(0–2)는 닿지 않아 건너뛰고 그 안에서 시작하는 일치(1–3)를 놓치지 않는다")
        found = [item.span() for item in engine._loose_matches(pattern, "AA AA", engine._touching([0, 2, 3, 5]))]
        self.assertEqual(found, [(0, 2), (3, 5)])

    def test_too_many_untouched_candidates_make_the_text_untrustworthy_instead_of_slow(self):
        """예산(훑은 글자 수)을 글 전체와 숨은 글자 둘레 창에서 두 번 다 넘기면 — 후보가 서로 겹치는 병적 글이 숨은 글자 바로 곁에 몰린 때 — 이음 눈은 None 하나를 내고 끝내고 글 전체가 표지 하나가 된다.
        예전에는 후보 개수 64번이 이 일을 했고 평범한 식별자 목록도 그 상한을 넘겼다(독립 검증 S 권고 1) — 그 글은 이제 `LooseBudgetTest` 가 막지 않음을 못박는다."""
        pattern = re.compile("AA")
        crowd = "AA " * 300
        self.assertEqual(list(engine._loose_matches(pattern, crowd, engine._touching([len(crowd)]), limit=100, reach=1000)), [None], "예산을 넘고 창에서도 넘으면 None 하나를 내고 끝낸다")
        self.assertEqual((engine._LOOSE_BUDGET, engine._LOOSE_REACH), (262_144, 8_192))
        stripe = "sk_" + "live_" + S.body(28, S.ALNUM)
        hostile = overlapping_crowd(1_400) + " " + ZWSP
        self.assertTrue(engine.has_key_shape(hostile), "후보가 서로 겹치는 병적 글이 숨은 글자 곁에 몰려 있으면 막는 쪽으로 읽는다")
        hidden_key = hostile + "word" + ZWSP + stripe
        masked = engine.mask(hidden_key)
        self.assertEqual(masked, engine._CAPPED, "끝까지 볼 수 없는 글은 글 전체를 표지 하나로 가린다 — 뒤에 숨은 키가 새지 않는다")
        self.assertTrue(hidden(masked, stripe))
        self.assertTrue(publish_pages.secret_labels(hidden_key))

    def test_a_short_value_padded_with_a_hidden_character_is_not_made_long_enough_to_be_masked(self):
        """원문 눈은 경계 조각이 있는 모양과 개인 키 머리말만 건다 — 이름 붙은 값·주소 인자는 값의 길이를 세는데 원문 눈에서는 숨은 글자도 길이로 세어져 짧은 값이 길이 기준을 넘는다(차분 시험이 찾은 일).
        지운 글 눈 하나로 보면 예전 출력 그대로다."""
        for mark in (chr(0x2063), chr(0x200B), chr(0xFEFF), chr(0x2028)):
            for text in ("설정 api_key={v" + mark + "} 끝", "주소 " + SCHEME + "x.example.invalid/?code=1234" + mark + "567 끝", "설정 password: ab" + mark + "c 끝",
                         "ruby " + "access_token=ab" + mark + "c 끝"):
                with self.subTest(mark=label(ord(mark)), text=text[:24]):
                    self.assertEqual(engine.mask(text), engine.mask(engine._strip_invisible(text)))
        self.assertEqual(sorted(entry[1] for entry in engine._CHAIN if entry not in engine._raw_chain()),
                         sorted(["***@", "***@", r"\1[가림: 주소 인자]", r"\1[가림: 주소 인자]", "[가림: Slack 웹훅]", r"\1[가림: AWS 비밀 키]", "[가림: Google API 키]", "[가림: Google OAuth 클라이언트 시크릿]", "[가림: client_secret JSON 값]", r"\1[가림: 값]"]),
                         "원문 눈에서 빠지는 규칙(경계 조각이 없고 개인 키 머리말도 아닌 것)이 바뀌었다 — 이유를 보고 목록을 같이 고친다")
        self.assertTrue(all(engine._raw_eye(pattern) for pattern in (engine._PEM, engine._JWT, engine._BEARER, engine._NPM_TOKEN)))
        self.assertFalse(any(engine._raw_eye(pattern) for pattern in (engine._USERINFO, engine._QUERY_SECRET, engine._QUERY_CODE, engine._ASSIGNMENT, engine._SLACK_HOOK)))

    def test_a_hidden_character_far_from_every_match_skips_the_second_pass_and_returns_the_same_text(self):
        """숨은 글자에 닿지 않는 원문 눈의 일치는 지운 글 눈이 같은 자리를 이미 찾으므로 합집합에 더하지 않는다 — 평범한 글(이름 붙은 값이 많은 문서)에서 지운 글 눈을 한 번 더 훑지 않는다."""
        text = "앞 설정 password: Hunter2abcdef 그리고 token = ghp_" + "x" * 3 + " 키 " + S.github() + " 중간" + chr(0x200B) * 3 + " " + "뒤 " * 400 + " api_key=" + S.body(30, S.ALNUM) + " 끝"
        clean = engine._strip_invisible(text)
        calls = []
        real = engine._chain_spans

        def spy(*args, **kwargs):
            calls.append(len(args))
            return real(*args, **kwargs)
        with mock.patch.object(engine, "_chain_spans", spy):
            covered = engine._premask_hidden(text, clean)
        self.assertIs(covered, text, "바꿀 것이 없으면 같은 글 객체")
        self.assertEqual(len(calls), 2, "원문 눈과 이음 눈만 훑고 지운 글 눈은 다시 훑지 않는다")

    def test_many_whole_keys_with_hidden_characters_elsewhere_are_not_mistaken_for_a_pathological_text(self):
        """경계가 이미 맞는 일치(키 그대로)는 지운 글 눈의 몫이라 건너뛴 횟수에 세지 않는다 — 키가 많은 글이 '후보가 너무 많은 글' 로 통째로 가려지지 않고 예전과 같은 출력이 나온다."""
        stripe = "sk_" + "live_" + S.body(28, S.ALNUM)
        telegram = "1234567890:" + S.body(35, S.B64URL)
        for key in (stripe, telegram):
            lines = "\n".join("줄 " + str(index) + ": " + key + " 끝" for index in range(120))
            text = chr(0x200B) + "앞 " + lines + chr(0xFEFF) + " 뒤"
            masked = engine.mask(text)
            with self.subTest(key=key[:3]):
                self.assertNotEqual(masked, engine._CAPPED)
                self.assertEqual(masked, engine.mask(engine._strip_invisible(text)), "예전과 같은 출력")
                self.assertEqual(masked.count("[가림"), 120)
                self.assertTrue(engine.has_key_shape(text))
                self.assertTrue(hidden(masked, key))

    def test_union_replace_groups_overlaps_and_leaves_touching_and_covered_alone(self):
        union = engine._union_replace
        text = "0123456789" * 8
        self.assertEqual(union(text, [(10, 20, "X")], []), text[:10] + "X" + text[20:], "새로 찾은 것 하나")
        self.assertIs(union(text, [(12, 18, "X")], [(10, 20, "Y")]), text, "지운 글 눈 하나가 다 덮으면 옛 사슬이 가린다 — 글 객체도 그대로")
        self.assertEqual(union(text, [(10, 60, "X")], [(30, 70, "Y")]), text[:10] + "X" + text[70:], "새 것이 뒤로 모자라면 합집합 전체를 한 표지로")
        self.assertEqual(union(text, [(30, 60, "X")], [(10, 40, "Y")]), text[:10] + "X" + text[60:], "새 것이 앞으로 모자라면 합집합 전체를")
        self.assertEqual(union(text, [(10, 20, "A"), (20, 30, "B")], []), text[:10] + "A" + "B" + text[30:], "맞닿기만 하는 둘은 따로")
        self.assertIs(union(text, [], [(10, 20, "Y")]), text, "새로 찾은 것이 없는 덩어리는 그대로")
        self.assertEqual(union(text, [(10, 20, "A"), (15, 40, "B")], []), text[:10] + "A" + text[40:], "새 것이 둘이면 먼저 시작하는 것의 글")
        self.assertEqual(union(text, [(15, 40, "B"), (10, 20, "A")], []), text[:10] + "A" + text[40:], "넘긴 순서와 상관없다")
        self.assertEqual(union(text, [(10, 30, "A"), (10, 20, "B")], []), text[:10] + "A" + text[30:], "시작이 같으면 더 긴 것")
        self.assertEqual(union(text, [(10, 20, "A"), (40, 50, "B")], [(18, 42, "Y")]), text[:10] + "A" + text[50:], "새 것 둘 사이를 지운 글 눈이 이으면 한 덩어리")
        self.assertEqual(union(text, [(10, 20, "A")], [(5, 12, "Y"), (60, 70, "Z")]), text[:5] + "A" + text[20:], "겹치는 지운 글 구간만 합치고 멀리 있는 것은 건드리지 않는다")

    def test_an_eye_that_sees_only_the_front_of_a_split_key_never_leaves_the_back_behind(self):
        """원문 눈은 앞 조각만으로 키로 읽히는 긴 키(`{20,}` 꼬리)의 앞 조각을 찾고 지운 글 눈은 키 전체를 찾는다 — 앞 조각만 가리면 뒷조각이 남는다(설계 함정)."""
        key = "sk-" + "ant-" + "api03" + "-" + S.body(120, S.B64URL)
        cut = len("sk-ant-api03-") + 40
        for hidden_name, code in HIDDEN:
            ch = chr(code)
            split = key[:cut] + ch + key[cut:]
            front = engine._chain_spans(split, None, engine._CHAIN)
            self.assertTrue(front and max(end for _start, end, _text in front) < len(split), "앞 조각만 읽히는 표본이어야 시험이 뜻이 있다")
            for where, piece in (("split", split), ("leading+split", "word" + ch + split), ("trailing+split", split + ch + "next"), ("both+split", "word" + ch + split + ch + "next")):
                masked = engine.mask(sentence(piece))
                with self.subTest(hidden=hidden_name, where=where):
                    self.assertTrue(hidden(masked, key), "뒷조각이 남았다")
                    self.assertEqual(masked.count("[가림"), 1, "표지가 둘 겹쳤다")
                    self.assertEqual(engine.mask(masked), masked, "다시 가려도 같다")

    def test_two_keys_in_either_order_one_split_one_glued_one_whole_get_one_marker_each(self):
        stripe = "sk_" + "live_" + S.body(28, S.ALNUM)
        github = S.github()
        slack = "xo" + "xb-" + "1234567890-" + S.body(24, S.ALNUM)
        for ch in (chr(0x200B), chr(0x2060)):
            parts = ["word" + ch + stripe, github[:15] + ch + github[15:], slack]
            for order in ((0, 1, 2), (2, 1, 0), (1, 0, 2), (1, 2, 0)):
                text = "앞 " + " 그리고 ".join(parts[index] for index in order) + " 끝"
                masked = engine.mask(text)
                with self.subTest(order=order):
                    self.assertEqual(masked.count("[가림"), 3)
                    for key in (stripe, github, slack):
                        self.assertTrue(hidden(masked, key))
                    self.assertEqual(engine.mask(masked), masked)

    def test_a_private_key_block_whose_tail_word_is_split_by_a_hidden_character_still_closes_at_the_tail_like_before(self):
        """원문 눈은 숨은 글자가 낀 꼬리 낱말을 못 읽어 글 끝까지 열린 것으로 읽는다. 지운 글 눈이 같은 자리에서 더 짧게(꼬리에서) 닫은 곳을 원문 눈이 더 길게 읽은 것은 새로 찾은 것이 아니라서, 예전(지운 글)처럼 꼬리에서 닫고 꼬리 뒤 글은 그대로 둔다 — 글 미리보기의 '둘 다 닫혔을 때만 닫힌다' 시험이 이 표본을 쓴다."""
        head, tail = "-----BEGIN " + "RSA PRIVATE KEY-----", "-----END " + "RSA PRIVATE KEY-----"
        body, after = "Hq7" + S.body(30, S.ALNUM), "꼬리 뒤에 이어지는 평범한 문단입니다"
        cut = tail.index("PRIVATE") + 4
        for code in [code for _name, code in HIDDEN] + list(NINE):
            text = "앞 글\n" + head + "\n" + body + "\n" + tail[:cut] + chr(code) + tail[cut:] + "\n" + after + "\n뒤 글"
            with self.subTest(label(code)):
                shown = engine.mask(text)
                self.assertEqual(shown, engine.mask(engine._strip_invisible(text)), "숨은 글자만 낀 글은 지운 글과 같은 글로 가려진다")
                self.assertTrue(hidden(shown, body), "키 본문은 가려진다")
                self.assertIn(after, shown, "꼬리 뒤 글은 그대로다(예전과 같다)")

    LEADING = ("leading", "both", "leading+split", "both+split", "both+split3")
    TRAILING = ("trailing", "both", "trailing+split", "both+split", "both+split3")

    def test_the_masked_text_is_exactly_the_text_around_one_marker_and_has_no_hidden_character(self):
        """누출 판정(연속 여섯 글자)은 키 끝 한두 글자가 남아도 못 잡는다 — 그래서 가린 글 전체가 '앞 낱말 + 표지 하나 + (뒤 낱말)' 과 정확히 같은지 본다. 키 뒤에 붙은 낱말은 숨은 글자를 지운 글 눈이 키 끝으로 읽어 같이 가릴 수 있어 둘 다 허용한다. 한 번 도는 가리기(`_mask_once`)의 출력에도 숨은 글자가 남지 않는다."""
        for name, _six, lead, token in shapes():
            marker = engine.mask(lead + token)
            self.assertEqual(marker.count("[가림"), 1, name)
            for code in [code for _hidden_name, code in HIDDEN] + list(NINE):
                for where in PLACES:
                    text = place(lead, token, chr(code), where)
                    front = "word" if where in self.LEADING else ""
                    allowed = {front + marker, front + marker + "next"} if where in self.TRAILING else {front + marker}
                    with self.subTest(shape=name, code=label(code), place=where):
                        self.assertTrue(engine.mask(text) in allowed, "가린 글이 앞 낱말 + 표지 하나 + 뒤 낱말과 다르다(키가 덜 가려졌거나 숨은 글자가 남았다)")
                        once = engine._mask_once(text)
                        self.assertTrue(once in allowed, "한 번 도는 가리기의 출력이 다르다")

    def test_a_named_value_that_the_old_eye_already_masks_keeps_the_old_masked_text(self):
        """이름 붙은 값(`token=`·`api_key=`·`password:`·주소 인자·`Bearer`)이 낱말 + 숨은 글자 + 키로 붙은 값을 가질 때 지운 글 눈이 값 전체를 이미 덮는다 — 원문 눈·이음 눈이 안쪽의 키 조각을 따로 찾아도 덩어리를 지운 글 눈이 덮으면 옛 출력(표지 이름까지)이 그대로다."""
        key = "sk-" + "proj-" + S.body(40, S.B64URL)
        forms = ("token={v}", "api_key={v}", "password: {v}", SCHEME + "example.invalid/a?token={v}&b=1", "Authorization: Bearer {v}")
        for form in forms:
            for code in [code for _hidden_name, code in HIDDEN] + list(NINE):
                text = form.format(v="word" + chr(code) + key)
                with self.subTest(form=form, code=label(code)):
                    self.assertEqual(engine.mask(text), engine.mask(engine._strip_invisible(text)))
                    self.assertTrue(hidden(engine.mask(text), key))

    def test_chain_spans_map_back_to_a_raw_extent_that_never_starts_or_ends_on_a_hidden_character(self):
        key = "sk_" + "live_" + S.body(28, S.ALNUM)
        for code in [code for _hidden_name, code in HIDDEN] + list(NINE):
            ch = chr(code)
            for text in ("word" + ch + key + ch + " tail", "word" + ch + key[:10] + ch + key[10:] + ch + " tail", key + ch + " tail", ch + key + ch):
                clean = engine._strip_invisible(text)
                mapping = engine._hidden_cuts(text, clean)
                removed = set(text).difference(clean)
                spans = engine._chain_spans(clean, mapping, engine._CHAIN) + engine._chain_spans(clean, mapping, engine._relaxed_chain(), engine._touching(mapping), len(text))
                self.assertTrue(spans, "표본이 어느 눈에도 안 읽힌다")
                for start, end, _replacement in spans:
                    with self.subTest(code=label(code), start=start, end=end):
                        self.assertNotIn(text[start], removed, "구간이 숨은 글자에서 시작한다")
                        self.assertNotIn(text[end - 1], removed, "구간이 숨은 글자로 끝난다")

    def test_masking_is_idempotent_for_every_place_and_the_hidden_character_is_gone(self):
        for name, _six, lead, token in shapes()[::3]:
            for where in PLACES:
                text = sentence(place(lead, token, chr(0x200B), where))
                once = engine.mask(text)
                with self.subTest(name=name, where=where):
                    self.assertEqual(engine.mask(once), once)
                    self.assertNotIn(chr(0x200B), once, "가린 글에서 숨은 글자는 지워진다(예전과 같다)")

    def test_a_key_naturally_glued_to_letters_with_a_hidden_character_far_away_is_not_a_find(self):
        """이음 눈은 숨은 글자가 지워진 자리에 **닿는** 일치만 받는다 — 숨은 글자가 멀리 있는 글은 예전과 같다(경계 규칙 그대로)."""
        body = S.body(30, S.ALNUM)
        for glued in ("task_live_" + body, "mask_live_" + body, "ghost" + "hf_" + S.body(36, S.ALNUM), "FAKIA" + S.body(16, S.UPPER_DIGITS), "xnpm_" + S.body(36, S.ALNUM)):
            for far in (chr(0x200B), chr(0xFEFF)):
                text = "앞 문장 " + far + "중간 문장 " + glued + " 그리고 뒷 문장"
                with self.subTest(glued=glued[:6], far=label(ord(far))):
                    self.assertFalse(engine.has_key_shape(text))
                    self.assertEqual(engine.mask(text), engine.mask(engine._strip_invisible(text)))
                    self.assertEqual(publish_pages.secret_labels(text), set())

    def test_a_whole_key_with_hidden_characters_elsewhere_gives_the_old_masked_text(self):
        """원문 눈·이음 눈이 같은 키를 또 찾아도 지운 글 눈 하나가 다 덮으면 옛 사슬의 출력(이름 붙은 표지)이 그대로 나온다 — 표지 이름이 바뀌지 않는다."""
        samples = (("키 " + S.github() + " 끝", "GitHub 토큰"), ("access_token=" + S.github("p") + " 끝", "GitHub 토큰"), ("token: " + S.google() + " 끝", "Google API 키"),
                   ("Authorization: Bearer " + S.bearer_value() + " 끝", "토큰"), ("id " + S.aws() + " 끝", "AWS 액세스 키"), ("sk_" + "live_" + S.body(28, S.ALNUM) + " 끝", "Stripe 비밀 키"))
        for text, word in samples:
            noisy = chr(0x200B) + "가나" + chr(0x2060) + "다 " + text + " 라" + chr(0xFEFF) + "마"
            with self.subTest(word=word):
                self.assertEqual(engine.mask(noisy), engine.mask(engine._strip_invisible(noisy)))
                self.assertIn(word, engine.mask(noisy))


def hex_id(index):
    """식별자용 32자리 16진 — 번호마다 다르다(가린 글에서 어느 식별자가 남았는지 연속 여섯 글자로 가려내려고)."""
    return format(((index + 1) * 0x9E3779B97F4A7C15F39CC0605CEDC835) % (1 << 128), "032x")


class LooseBudgetTest(unittest.TestCase):
    """이음 눈의 건너뜀 상한을 후보 개수(64번)에서 **훑은 글자 수 예산 + 숨은 글자 둘레 창**으로 바꾼 설계(독립 검증 S 권고 1 — 평범한 식별자 목록을 막는 거짓 양성, Q 권고 1·3 — 상한 표지가 글 첫머리 키에서 꺼짐·경계 못박기).
    평범한 글은 막지 않고(서로 겹치지 않는 후보는 글 길이를 넘게 셀 수 없고 예산이 글 길이 상한보다 크다), 후보가 서로 겹치는 병적 글만 예산을 넘고, 그때도 숨은 글자 둘레 창에서 찾으며, 창에서도 넘으면 글 전체를 표지 하나로 가린다."""

    K = re.compile("K[A-Z]{4,}")                                                  # 작은 글에서 경계를 보는 패턴 — 후보는 'K' 와 대문자 넷 이상(길이 5부터)

    @staticmethod
    def candidate(length):
        return "K" + "A" * (length - 1)

    def test_the_old_count_cap_is_gone_and_the_budget_is_larger_than_any_text_the_engine_reads(self):
        self.assertFalse(hasattr(engine, "_LOOSE_SKIPS"), "후보 개수 상한은 훑은 글자 수 예산으로 바뀌었다")
        self.assertEqual((engine._LOOSE_BUDGET, engine._LOOSE_REACH), (262_144, 8_192))
        self.assertGreater(engine._LOOSE_BUDGET, engine.MAX_MASK_INPUT + 1_000, "서로 겹치지 않는 후보는 글 길이를 넘게 셀 수 없다 — 예산이 글 길이 상한보다 커야 평범한 글이 넘지 못한다")
        self.assertGreater(engine._LOOSE_REACH, 4_000, "창은 수천 자다")
        self.assertLess(engine._LOOSE_REACH * 2, engine.MAX_MASK_INPUT, "창 둘레가 글 전체 크기가 되면 창을 두는 뜻이 없다")

    def test_a_list_of_untouched_identifiers_with_one_hidden_character_far_away_is_not_blocked_however_long(self):
        """독립 검증 S 권고 1 — 글 맨 앞 BOM(또는 이모지 ZWJ 하나)과 `task-<32자 16진>`·`disk-<32자 16진>`·`task_live_<28자>` 식별자 목록: 후보가 64개를 넘어도 막히지 않고 가려지지 않는다(숨은 글자 없는 같은 글과 출력이 같다)."""
        makers = {"task": lambda index: "task-" + hex_id(index), "disk": lambda index: "disk-" + hex_id(index + 5), "live": lambda index: "task_live_" + S.body(28, S.ALNUM, index)}
        emoji = chr(0x1F468) + chr(0x200D) + chr(0x1F469)
        for name, make in makers.items():
            for count, lead, trail in ((64, BOM, ""), (65, BOM, ""), (65, "", BOM), (65, emoji + " ", ""), (130, BOM, ""), (130, "", ZWSP), (130, emoji + " ", ""), (1_200, BOM, ""), (1_200, "", ZWSP)):
                text = lead + "목록\n" + "\n".join("- " + make(index) + " 상태: 정상" for index in range(count)) + "\n끝" + trail       # 숨은 글자가 글 맨 앞이면 뒤의 후보는 닿을 수 없어 세지도 않는다 — 글 끝에 둔 것은 후보를 모두 세는 길(예산)을 본다
                with self.subTest(name=name, count=count, hidden=label(ord((lead + trail)[0]))):
                    self.assertFalse(engine.has_key_shape(text))
                    self.assertEqual(publish_pages.secret_labels(text), set())
                    masked = engine.mask(text)
                    self.assertNotEqual(masked, engine._CAPPED)
                    self.assertEqual(masked.count("[가림"), 0)
                    self.assertEqual(masked, engine.mask(engine._strip_invisible(text)), "숨은 글자 없는 같은 글과 출력이 같다")

    def test_a_hidden_character_inside_a_listed_candidate_still_counts_as_a_find(self):
        """숨은 글자가 후보에 닿으면 막고 가린다 — 목록 속 식별자 하나의 한가운데에 숨은 글자가 끼면 그 후보(`task-` 의 `sk-…`)는 닿는 후보다. 가린 글은 표지 하나이고 나머지 목록은 그대로다."""
        ids = ["task-" + hex_id(index) for index in range(140)]
        touched = ids[70][:20] + ZWSP + ids[70][20:]
        text = "목록\n" + "\n".join("- " + (touched if index == 70 else item) + " 상태: 정상" for index, item in enumerate(ids))
        masked = engine.mask(text)
        self.assertTrue(engine.has_key_shape(text))
        self.assertEqual(publish_pages.secret_labels(text), {"키·토큰 모양"})
        self.assertNotEqual(masked, engine._CAPPED)
        self.assertEqual(masked.count("[가림"), 1, "닿은 후보 하나만 가려진다")
        self.assertTrue(hidden(masked, ids[70][5:]), "숨은 글자가 낀 식별자의 몸통이 남았다")
        self.assertIn(ids[69], masked, "닿지 않은 식별자는 그대로다")
        self.assertIn(ids[71], masked)

    def test_natural_text_never_reaches_the_second_pass(self):
        """평범한 글에서 서로 겹치지 않는 후보의 훑은 글자 수는 글 길이를 넘지 못하고 예산은 글 길이 상한보다 크다 — 글 전체 대신 창으로 바꾸는 일(`_loose_windows`)이 한 번도 일어나지 않는다."""
        calls = []
        real = engine._loose_windows

        def spy(*args):
            calls.append(args)
            return real(*args)
        text = BOM + "작업 목록\n" + "\n".join("- task-" + hex_id(index) + " 상태: 정상" for index in range(3_000)) + "\n끝" + ZWSP     # 글 끝의 숨은 글자 — 목록의 후보를 모두 센다
        self.assertGreater(len(text), 140_000)
        with mock.patch.object(engine, "_loose_windows", spy):
            self.assertFalse(engine.has_key_shape(text))
            self.assertEqual(engine.mask(text), engine.mask(engine._strip_invisible(text)))
            self.assertEqual(publish_pages.secret_labels(text), set())
        self.assertEqual(calls, [], "평범한 글이 예산을 넘었다")

    def test_the_budget_boundary_just_below_exactly_and_just_above(self):
        """쓴 글자 수와 예산이 딱 같으면 아직 넘은 것이 아니다(`>` 이지 `>=` 가 아니다). 예산이 하나 모자라면 넘은 것이라 글 전체 대신 숨은 글자 둘레 창으로 바꾸고, 창은 숨은 글자보다 `reach` 자 넘게 앞에서 시작한 후보를 못 본다."""
        crowd = " ".join(self.candidate(length) for length in (5, 6, 7)) + " "                  # 닿지 않는 후보 셋 — 훑은 글자 수 5 + 6 + 7 = 18
        text = crowd + "K" + "B" * 29                                                          # 숨은 글자(글 끝)보다 30자 앞에서 시작한 후보 — 창(10)보다 멀다
        start, cut = len(crowd), len(text)
        self.assertEqual(cut - start, 30)
        for limit, expected in ((19, [(start, cut)]), (18, [(start, cut)]), (17, [])):
            with self.subTest(limit=limit):
                self.assertEqual(loose_spans(self.K, text, [cut], limit=limit, reach=10), expected)

    def test_the_reach_boundary_just_below_exactly_and_just_above(self):
        """창은 숨은 글자가 지워진 자리 앞 `reach` 자부터다 — 후보가 그 자리에서 시작하면 찾고 한 글자 앞에서 시작하면 못 찾는다."""
        crowd = self.candidate(5) + " "                                                        # 예산(0)을 곧바로 넘기는 후보 — 창으로 바뀐다
        for distance, expected in ((9, True), (10, True), (11, False)):
            text = crowd + "K" + "B" * (distance - 1)
            start, cut = len(crowd), len(text)
            with self.subTest(distance=distance):
                self.assertEqual(loose_spans(self.K, text, [cut], limit=0, reach=10), [(start, cut)] if expected else [])

    def test_a_candidate_cut_off_at_the_window_end_is_read_to_its_real_end(self):
        """창 끝에서 잘린 일치는 글 전체에서 같은 자리를 다시 읽어 끝까지 본다 — 잘린 채로 가리면 키 꼬리가 남는다."""
        crowd = self.candidate(5) + " "
        text = crowd + "K" + "B" * 105
        start, cut = len(crowd), len(crowd) + 6                                                # 숨은 글자는 후보 시작에서 6자 뒤 — 창의 끝(뒤 10자)보다 훨씬 더 이어진다
        self.assertEqual(loose_spans(self.K, text, [cut], limit=0, reach=10), [(start, len(text))])

    def test_the_budget_of_the_second_pass_is_shared_by_all_windows(self):
        """창들은 예산을 나눠 쓴다(창마다 새로 받지 않는다) — 병적 입력에서 훑는 글자 수가 창 수에 곱해지지 않게."""
        big = self.candidate(30) + " "                                                         # 이 후보 하나가 아래 예산을 넘긴다 — 곧바로 창으로
        near = self.candidate(10) + " "                                                        # 창 안에서 훑는 후보(10자, 닿지 않는다)
        text = big + "x " * 40 + near + "y " * 40 + near
        cuts = [len(big) + 80 + len(near), len(text)]
        for limit, expected in ((20, []), (19, [None])):
            with self.subTest(limit=limit):
                self.assertEqual(loose_spans(self.K, text, cuts, limit=limit, reach=12), expected, "창 둘이 쓴 10 + 10 이 예산과 같으면 넘지 않고 하나 모자라면 넘는다")

    def test_windows_are_merged_when_close_clipped_to_the_text_and_never_start_before_the_resume_point(self):
        windows = engine._loose_windows
        self.assertEqual(windows([], 0, 10, 100), [])
        self.assertEqual(windows([50], 0, 10, 100), [[40, 50, 60]])
        self.assertEqual(windows([5], 0, 10, 100), [[0, 5, 15]], "글 앞에서 잘린다")
        self.assertEqual(windows([95], 0, 10, 100), [[85, 95, 100]], "글 끝에서 잘린다")
        self.assertEqual(windows([30, 50], 0, 10, 100), [[20, 50, 60]], "사이가 2 * reach 이하면 한 창")
        self.assertEqual(windows([85, 95], 0, 10, 100), [[75, 95, 100]], "묶은 창의 끝도 글 끝에서 잘린다")
        self.assertEqual(windows([30, 51], 0, 10, 100), [[20, 30, 40], [41, 51, 61]], "사이가 2 * reach 를 넘으면 따로")
        self.assertEqual(windows([10, 70], 40, 10, 100), [[60, 70, 80]], "이미 훑은 앞 자리(resume 앞의 숨은 글자)는 뺀다")
        self.assertEqual(windows([45], 40, 10, 100), [[40, 45, 55]], "창의 처음 자리는 이어서 훑는 자리보다 앞서지 않는다")
        self.assertEqual(windows([40], 40, 10, 100), [[40, 40, 50]], "이어서 훑는 자리와 같은 자리의 숨은 글자도 창이 된다(그 자리에서 시작하는 후보가 닿는다)")
        self.assertEqual(windows([39], 40, 10, 100), [], "이어서 훑는 자리보다 앞선 숨은 글자는 창이 되지 않는다")

    def test_a_touching_function_without_cuts_gets_no_second_pass(self):
        items = list(engine._loose_matches(re.compile("AA"), "AA " * 300, lambda start, end: False, limit=10))
        self.assertEqual(items, [], "닿을 숨은 글자가 없으니 창도 없다 — 막지도 않는다")
        self.assertEqual(engine._touching([7, 3, 7]).cuts, [3, 7], "닿음 함수가 지워진 자리를 오름차순·중복 없이 들고 있다")

    def test_candidates_after_the_last_hidden_character_are_neither_scanned_nor_counted(self):
        """마지막으로 지워진 자리 뒤에서 시작하는 후보는 어떤 숨은 글자에도 닿을 수 없다 — 훑지도 세지도 않는다(독립 검증 S 권고 1: 닿지도 않는 후보를 영원히 세던 것 — 글 앞쪽에 BOM 하나뿐인 긴 목록). 마지막 자리에서 시작하는 후보는 닿는다."""
        text = "x" + " ".join(self.candidate(6) for _ in range(500)) + " "
        self.assertEqual(self.spent_by(self.K, text, 0), 0, "숨은 글자(자리 0) 뒤의 후보 500개를 세었다")
        self.assertEqual(self.spent_by(self.K, "KAAAA " * 3 + "x", 19), 15, "마지막 숨은 글자가 후보들 뒤에 있으면 그 후보들은 센다(닿을 수 있는 자리 — 세 후보 5 + 5 + 5)")
        self.assertEqual(loose_spans(self.K, "xxKAAAAyy", [2]), [(2, 7)], "마지막 숨은 글자 자리에서 시작하는 후보는 닿는다")
        self.assertEqual(loose_spans(self.K, "xxxKAAAAyy", [2]), [], "그 자리 뒤에서 시작하는 후보는 닿을 수 없다")
        self.assertEqual(loose_spans(self.K, "xxKAAAAyy", [], limit=0), [], "지워진 자리가 하나도 없으면 훑을 것이 없다")

    def test_a_key_whose_boundary_already_fits_is_not_counted_and_its_inner_candidates_are_not_revisited(self):
        """경계가 이미 맞는 일치(지운 글 눈의 몫)는 세지 않고 그 끝에서 다시 찾는다 — 그 안쪽에서 시작하는 후보도 다시 세지 않는다. 낱말에 붙은 같은 모양은 센다(경계가 안 맞는다)."""
        pattern = loose_pattern("OpenAI 프로젝트 키")
        whole = "sk-" + "proj-" + "A" * 24
        inner = "sk-" + "proj-" + "A" * 10 + "sk-" + "proj-" + "B" * 30                     # 앞 키는 경계가 맞고 그 꼬리 속에서 낱말에 붙은 둘째 후보가 시작한다
        for text, spent in (("앞 " + whole + " 뒤", 0), ("앞 x" + whole + " 뒤", 32), ("앞 " + inner + " 뒤", 0), ("앞 x" + inner + " 뒤", 56 + 38)):
            with self.subTest(text=text[:6], spent=spent):
                self.assertEqual(self.spent_by(pattern, text, len(text)), spent)

    def test_a_match_cut_off_at_the_window_end_that_no_longer_matches_in_the_whole_text_is_not_a_candidate(self):
        """창 끝에서 잘려서야 맞는 일치(뒤 이웃을 보는 패턴이 글 끝을 이웃 없음으로 읽는다)는 글 전체에서 다시 읽어 안 맞으면 후보가 아니다 — 잘린 채로 가리면 없는 키를 가린다. 그 읽기에 든 글자 수(5)도 예산에서 뺀다."""
        pattern = re.compile("K[A-Z]{4}(?![A-Z])")                                          # 대문자 넷 바로 뒤에 대문자가 없을 것
        text = "KAAAA KAAAA KAAAAAAAA"                                                      # 앞 둘(5자씩)이 예산을 넘기고, 셋째는 대문자 넷 뒤에 대문자가 더 이어져 글 전체에서는 안 맞는다
        for limit, expected in ((9, []), (5, []), (4, [None])):
            with self.subTest(limit=limit):
                self.assertEqual(loose_spans(pattern, text, [12], limit=limit, reach=5), expected, "예산과 같은 5 는 넘지 않고 하나 모자라면 넘는다")

    def test_the_candidate_that_used_up_the_budget_is_not_counted_again_in_the_window(self):
        """예산을 넘긴 후보는 창에서 다시 훑지 않는다(시작 바로 다음부터 이어 훑는다) — 그 후보가 창 안에 있어도 새 예산에서 또 세어 글 전체를 막는 일이 없다."""
        text = self.candidate(10) + " "                                                      # 닿지 않는 후보 하나(10자) — 예산 5 를 넘기고, 숨은 글자(글 끝)의 창(20)이 이 후보를 품는다
        self.assertEqual(loose_spans(self.K, text, [len(text)], limit=5, reach=20), [])
        self.assertEqual(loose_spans(self.K, text, [len(text)], limit=9, reach=20), [])
        self.assertEqual(loose_spans(self.K, text, [len(text)], limit=10, reach=20), [], "10 은 예산과 같아 아직 넘지 않는다 — 창으로 바뀌지도 않는다")

    def test_a_candidate_starting_after_the_last_hidden_character_of_a_window_is_left_to_no_window(self):
        """창은 후보가 시작할 수 있는 자리를 그 창의 마지막 숨은 글자까지로 한정한다 — 그 뒤에서 시작해 멀리 있는 다른 숨은 글자까지 이어진 후보는 어느 창에도 안 잡힌다(숨은 글자보다 `reach` 자 넘게 앞에서 시작한 후보를 놓치는 한계와 같다)."""
        text = "KAAAAAAAAA " + "x" * 10 + "K" + "B" * 38                                     # 앞 후보 하나가 예산을 넘기고, 숨은 글자 둘(20·60) 사이 40자(2 * reach 를 넘는다)에 뒤 후보가 21 에서 시작해 60 까지 이어진다
        self.assertEqual(len(text), 60)
        self.assertEqual(loose_spans(self.K, text, [20, 60], limit=5, reach=10), [])

    def real_budget_text(self, adjust, distance):
        """실제 예산(262,144)과 정확히 같은 글자 수를 쓰는 병적 글 — `sk-proj-` 후보 여덟이 한 덩어리 끝(첫 후보에서 32,880자 뒤)까지 이어지고 간격은 32자(마지막 간격만 `adjust` 만큼 짧아진다). 훑은 글자 수는 262,144 - adjust 이다.
        그 뒤 공백 하나와 `Z` 다음에 숨은 글자(글 끝)보다 `distance` 자 앞에서 시작하는 후보가 온다. 반환: (숨은 글자를 지운 글, 뒤 후보의 시작 자리, 숨은 글자가 지워진 자리)."""
        crowd = "Y" + ("sk-" + "proj-" + "A" * 24) * 6 + ("sk-" + "proj-" + "A" * (24 + adjust)) + ("sk-" + "proj-" + "A" * (32_648 - adjust))
        text = crowd + " Z" + "sk-" + "proj-" + "B" * (distance - 8)
        return text, len(crowd) + 2, len(text)

    @staticmethod
    def spent_by(pattern, text, cut):
        """이 글에서 이음 눈이 닿지 않는 후보로 훑은 글자 수(넉넉한 예산으로 끝까지 돌려 남은 예산을 뺀다) — 짠 글이 정말 그 글자 수를 쓰는지 확인한다."""
        budget = [10 ** 9]
        for _item in engine._loose_zone(pattern, text, engine._touching([cut]), engine._LOOSE_ORIGIN.get(pattern, ()), 0, len(text), len(text), budget):
            pass
        return 10 ** 9 - budget[0]

    def test_the_real_budget_boundary_just_below_exactly_and_just_above(self):
        """실제 상수에서 예산 경계 — 병적 글이 훑은 글자 수가 262,143·262,144 면 이음 눈이 끝까지 가서 뒤의 먼 후보(숨은 글자보다 9,000자 앞에서 시작 — 창보다 멀다)를 찾고, 262,145 면 예산을 넘어 창으로 바뀌어 못 찾는다."""
        pattern = loose_pattern("OpenAI 프로젝트 키")
        for adjust, spent, found in ((1, 262_143, True), (0, 262_144, True), (-1, 262_145, False)):
            text, start, cut = self.real_budget_text(adjust, 9_000)
            with self.subTest(spent=spent):
                self.assertEqual(self.spent_by(pattern, text, cut), spent, "짠 글이 쓰는 글자 수가 산식과 다르다")
                self.assertEqual(loose_spans(pattern, text, [cut]), [(start, cut)] if found else [])

    def test_the_real_reach_boundary_just_below_exactly_and_just_above(self):
        """실제 상수에서 창 경계 — 예산을 넘긴 글에서 숨은 글자보다 8,191·8,192 자 앞에서 시작한 후보는 찾고 8,193 자 앞이면 못 찾는다."""
        pattern = loose_pattern("OpenAI 프로젝트 키")
        for distance, expected in ((8_191, True), (8_192, True), (8_193, False)):
            text, start, cut = self.real_budget_text(-1, distance)
            with self.subTest(distance=distance):
                self.assertEqual(loose_spans(pattern, text, [cut]), [(start, cut)] if expected else [])

    def test_a_hostile_crowd_far_from_every_hidden_character_does_not_cap_the_text_and_the_tail_key_is_found(self):
        """예산을 넘는 병적 글이라도 숨은 글자가 멀리 있으면 글 전체를 막지 않는다 — 창이 닿는 후보만 찾고(뒤쪽 낱말에 붙고 속도 쪼개진 키) 병적 덩어리는 예전처럼 손대지 않는다."""
        key = "ASIA" + "QWERTYUI" + "OPASDFGH"
        tail = "word" + ZWSP + "AS" + "IA" + "QWERTYUI" + ZWSP + "OPASDFGH" + ZWSP + "next"
        text = overlapping_crowd(1_400) + " " + "가나다 " * 4_000 + tail
        masked = engine.mask(text)
        self.assertTrue(engine.has_key_shape(text))
        self.assertNotEqual(masked, engine._CAPPED)
        self.assertEqual(masked.count("[가림"), 1, "뒤쪽 키 하나만 가려진다")
        self.assertTrue(hidden(masked, key), "뒤쪽 키가 남았다")
        self.assertIn("Xsk-proj-" + "A" * 24, masked, "병적 덩어리는 숨은 글자에서 멀어 예전처럼 그대로다")
        self.assertEqual(publish_pages.secret_labels(text), {"키·토큰 모양"})

    def test_a_hostile_crowd_next_to_a_hidden_character_caps_the_whole_text_even_when_the_text_starts_with_a_key(self):
        """검증자 Q 의 권고 1 — 글이 키·`Bearer 값`·`password: 값` 으로 시작하면 이음 눈의 '후보가 너무 많은 글' 표지가 거름에 걸려 버려져 뒤쪽 키 조각이 가린 글·미리보기에 새던 일(올리기 관문은 막아 외부 노출은 아니었다)."""
        key = "ASIA" + "QWERTYUI" + "OPASDFGH"
        tail = "word" + ZWSP + "AS" + "IA" + "QWERTYUI" + ZWSP + "OPASDFGH" + ZWSP + "next"
        crowd = overlapping_crowd(1_400) + " " + ZWSP
        stripe, bearer, password = "sk_" + "live_" + "ZYXWVUTSRQPONMLKJIHGFEDCBA98", "Xq9Zp3Lm5Nv7Rt2Ws4Ye6Uh8Ij0Ko1", "Hunter2abcdef123456"
        fronts = {"앞 없음": ("", ""), "통 키": (stripe + " ", stripe), "Bearer 값": ("Bearer " + bearer + " ", bearer), "password: 값": ("password: " + password + " ", password)}
        for name, (front, secret) in fronts.items():
            text = front + crowd + tail
            with self.subTest(front=name):
                self.assertEqual(engine.mask(text), engine._CAPPED)
                self.assertEqual(engine.safe_detail(text, 10 ** 6), engine._CAPPED)
                self.assertEqual(display_text(text, 10 ** 6), engine._CAPPED)
                self.assertTrue(engine.has_key_shape(text))
                self.assertTrue(publish_pages.secret_labels(text))
                shown = preview_text("앞 문단\n\n" + text + "\n\n뒤 문단")
                self.assertTrue(hidden(shown, key) and (not secret or hidden(shown, secret)), "미리보기에 키 조각이 보인다")


class ThreePathsTest(unittest.TestCase):
    """진짜 가져오기(`import_post`)·진짜 올리기 관문(`run_gates`)·엔진 가리기가 같은 입력에서 같은 판정 — 누출 0 또는 거절."""

    SHAPE_NAMES = ("aws", "github", "google", "jwt", "slack", "openai", "anthropic", "stripe", "gitlab", "npm", "hf")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = ss.make_ctx(self.tmp.name, repo="")
        self.provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: self.ctx)

    def test_import_gate_and_engine_never_disagree_about_a_glued_key(self):
        failures, count, refused, stored = [], 0, 0, 0
        for name, _six, lead, token in shapes():
            if name not in self.SHAPE_NAMES:
                continue
            for hidden_name, code in HIDDEN:
                for where in ("leading", "trailing", "both"):
                    body = ss.ko_text(extra=sentence(place(lead, token, chr(code), where)))
                    try:
                        outcome = self.provider.import_post(posts.ImportRequest("markdown", "붙임 글", body), SAFE, NEVER)
                    except posts.PostFailure:
                        refused += 1
                        import_ok = True                                     # 거절은 누출 0 이다
                    else:
                        stored += 1
                        import_ok = hidden("\n".join(block.text for block in outcome.detail.preview.blocks), token)
                    report = gate.run_gates(render(body))
                    gate_ok = (not report.ok) and any("SECRET_IN_TEXT_BLOCKED" in reason for reason in report.reasons)
                    engine_ok = all(engine_verdicts(body, token).values())
                    count += 1
                    if not (import_ok and gate_ok and engine_ok):
                        failures.append((name, hidden_name, where, import_ok, gate_ok, engine_ok))
        self.assertGreaterEqual(count, 130)
        self.assertGreater(refused, 0)
        self.assertGreater(stored, 0, "저장된 글이 하나도 없으면 미리보기 판정이 비어 있다")
        self.assertEqual(failures, [])

    def test_the_old_exposure_a_stored_engine_only_shape_that_the_gate_passed_is_gone(self):
        """고치기 전에는 엔진 전용 일곱 모양 × 숨은 글자 넷이 '저장됨 + 관문 통과' 였다 — 같은 입력이 이제 저장되더라도 관문이 막는다."""
        for name in ("slack", "openai", "anthropic", "stripe", "gitlab", "npm", "hf"):
            row = next(item for item in shapes() if item[0] == name)
            for _hidden_name, code in HIDDEN:
                body = ss.ko_text(extra=sentence(place(row[2], row[3], chr(code), "leading")))
                with self.subTest(name=name, code=label(code)):
                    self.assertFalse(gate.run_gates(render(body)).ok)
                    self.assertTrue(publish_pages.secret_labels(body))
                    with self.assertRaises(AppError) as raised:
                        publish_pages.check_post(type("Post", (), {"path": ss.KO_PATH, "text": render(body)})())
                    self.assertEqual(raised.exception.code, "SECRET_IN_TEXT_BLOCKED")


class PreviewSeparatorsTest(unittest.TestCase):
    """글 미리보기 — 줄 구분 글자 아홉을 변환 앞에서 정리한다. 아홉 × 모양 × (쪼갬 셋·붙임 셋·섞임) 누출 0."""

    def cases(self, token):
        size = len(token)
        return {"split1": lambda sep: token[:1] + sep + token[1:], "split_mid": lambda sep: token[:size // 2] + sep + token[size // 2:], "split_end": lambda sep: token[:size - 2] + sep + token[size - 2:],
                "glue_lead": lambda sep: "word" + sep + token, "glue_trail": lambda sep: token + sep + "next", "glue_both": lambda sep: "word" + sep + token + sep + "next",
                "glue_both_split": lambda sep: "word" + sep + token[:size // 2] + sep + token[size // 2:] + sep + "next"}

    def test_no_shape_leaks_into_the_preview_for_any_of_the_nine_in_any_place(self):
        failures, count = [], 0
        for name, _six, lead, token in shapes():
            if lead:
                continue
            for code in NINE:
                for where, make in self.cases(token).items():
                    markdown = "앞 문장입니다.\n\n" + sentence(make(chr(code))) + ".\n\n뒷 문장입니다."
                    count += 1
                    if not hidden(preview_text(markdown), token):
                        failures.append((name, label(code), where))
        self.assertGreater(count, 1000)
        self.assertEqual(failures, [])

    def test_a_separator_that_plays_the_space_between_bearer_and_its_value_still_hides_the_value(self):
        value = S.bearer_value()
        for code in NINE:
            with self.subTest(label(code)):
                self.assertTrue(hidden(preview_text("머리 Bearer" + chr(code) + value + " 끝"), value))
                self.assertTrue(hidden(preview_text("머리 Authorization: Bearer" + chr(code) + value + " 끝"), value))

    def test_a_private_key_header_with_a_line_separator_for_its_space_still_hides_the_whole_block(self):
        """예전에는 U+0085·U+2028·U+2029 를 변환기가 공백으로 바꿔 줘서 가려지던 모양 — 머리말의 공백 자리 구분 글자. 몸통이 다음 문단에 있어도 머리말부터 꼬리까지 한 덩어리로 가려진다."""
        body1, body2 = S.body(64, S.ALNUM, 1), S.body(64, S.ALNUM, 4)
        for code in NINE:
            text = "앞 문단입니다.\n\n-----BEGIN" + chr(code) + "PRIVATE KEY-----\n\n" + body1 + "\n\n" + body2 + "\n\n-----END PRIVATE KEY-----\n\n뒷 문단입니다."
            with self.subTest(label(code)):
                shown = preview_text(text)
                self.assertTrue(hidden(shown, body1) and hidden(shown, body2), "몸통이 보인다")
                self.assertIn("앞 문단입니다.", shown)
                self.assertIn("뒷 문단입니다.", shown)

    def test_a_named_secret_with_a_separator_for_the_space_before_its_value_stays_hidden(self):
        value = S.body(24, S.ALNUM, 3)
        for code in NINE:
            with self.subTest(label(code)):
                self.assertTrue(hidden(preview_text("설정 password" + chr(code) + value + " 끝"), value))

    def test_the_old_limit_of_a_whole_key_between_words_is_closed_for_the_whole_family(self):
        """SECSEP 한계 ⑤ — 낱말 사이에 쪼개지 않은 통 키가 구분 글자(세로 탭·쪽 나눔·U+001C–U+001F)로 끼면 변환기가 지워 낱말에 붙여 미리보기에 통 키가 보였다."""
        stripe = "sk_" + "live_" + S.body(28, S.ALNUM)
        for code in (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x1F):
            with self.subTest(label(code)):
                self.assertTrue(hidden(preview_text("word" + chr(code) + stripe + chr(code) + "next"), stripe))

    def test_ordinary_text_with_the_nine_keeps_its_blocks_and_loses_only_the_separators(self):
        base = "첫째 문단입니다. 에너지를 아끼는 습관을 소개합니다.\n\n둘째 문단입니다.\n\n- 목록 하나\n- 목록 둘"
        expected = post_rules.build_preview(base)
        for code in NINE:
            sep = chr(code)
            with self.subTest(label(code)):
                inside = post_rules.build_preview(base.replace("둘째 문단", "둘째" + sep + "문단"))
                self.assertEqual([block.kind for block in inside.blocks], [block.kind for block in expected.blocks])
                self.assertEqual(inside.blocks[1].text, "둘째문단입니다.", "낱말 한가운데의 구분 글자는 가린 글에서 지워진다(엔진과 같다)")
                beside = post_rules.build_preview(base.replace("둘째 문단", "둘째 " + sep + "문단"))
                self.assertEqual(beside.blocks[1].text, "둘째 문단입니다.", "공백에 닿은 구분 글자는 예전처럼 다룬다")
                for shown in (inside, beside):
                    text = "\n".join(block.text for block in shown.blocks)
                    self.assertFalse(any(chr(value) in text for value in NINE), "미리보기 글에 아홉 글자가 남지 않는다")
                    self.assertFalse(any(chr(value) in text for value in (0x115F, 0x1160, 0x3164)), "바꿔 둔 글자가 새지 않는다")
                    self.assertNotIn("[가림", text)

    def test_a_line_that_holds_only_a_form_feed_still_separates_paragraphs_like_before(self):
        """공백에 닿은 구분 글자는 변환기가 예전처럼 다룬다 — 쪽 나눔만 있는 줄은 빈 줄이다(숨은 글자만 든 빈 블록이 생기지 않는다)."""
        text = "앞 문단입니다.\n" + chr(0x0C) + "\n뒷 문단입니다."
        self.assertEqual([block.text for block in post_rules.build_preview(text).blocks], ["앞 문단입니다.", "뒷 문단입니다."])

    def test_the_character_count_and_the_image_count_are_counted_before_the_change(self):
        text = "가나다" + chr(0x2028) + "라마바\n\n![그림](" + SCHEME + "img.example.invalid/a.jpg)\n"
        shown = post_rules.build_preview(text)
        plain = post_rules.build_preview("가나다 라마바\n\n![그림](" + SCHEME + "img.example.invalid/a.jpg)\n")
        self.assertEqual((shown.chars, shown.images), (plain.chars, plain.images))

    def test_carry_separators_protects_only_a_run_between_two_non_space_characters(self):
        carry = post_rules._carry_separators
        deleted, spaced, other = chr(0x115F), chr(0x1160), chr(0x3164)
        for code in NINE:
            sep = chr(code)
            protected = spaced if code in (0x85, 0x2028, 0x2029) else deleted
            self.assertEqual(carry("a" + sep + "b"), "a" + protected + "b")
            self.assertEqual(carry("a" + sep + sep + "b"), "a" + protected + protected + "b", "덩어리의 글자마다")
            self.assertEqual(carry("a " + sep + "b"), "a " + sep + "b", "앞이 공백")
            self.assertEqual(carry("a" + sep + " b"), "a" + sep + " b", "뒤가 공백")
            self.assertEqual(carry(sep + "b"), sep + "b", "글 맨 앞")
            self.assertEqual(carry("a" + sep), "a" + sep, "글 맨 뒤")
            self.assertEqual(carry("a" + chr(10) + sep + chr(10) + "b"), "a" + chr(10) + sep + chr(10) + "b", "줄만 있는 줄")
        zwsp = chr(0x200B)
        self.assertEqual(carry("a" + zwsp + "b"), "a" + other + "b", "그 밖의 숨은 글자도 낱말 한가운데면 바꾼다")
        self.assertEqual(carry("a" + zwsp + chr(0x2028) + "b"), "a" + other + spaced + "b", "섞인 덩어리는 글자마다")
        self.assertEqual(carry("a " + zwsp + "b"), "a " + zwsp + "b", "앞이 공백")
        plain = "평범한 글 abc"
        self.assertIs(carry(plain), plain)
        for kinds in (3, 255, 256, 257, 300):                                                  # 독립 검증 S 권고 2·Q 권고 2 — 종류 수 상한(256)을 걷어냈다: 종류가 몇 가지든 낱말 한가운데의 덩어리는 같게 지킨다
            many = "a" + "".join(chr(code) for code in range(0xE000, 0xE000 + kinds)) + "b"
            self.assertEqual(carry(many), "a" + other * kinds + "b", f"숨은 글자 {kinds}종이 이어진 덩어리를 지키지 않는다")
        mixed = "a" + zwsp + chr(0x2028) + chr(0xAD) + chr(0x85) + chr(0xE000) + "b"
        self.assertEqual(carry(mixed), "a" + other + spaced + other + spaced + other + "b", "서로 다른 숨은 글자 다섯 종이 섞인 덩어리는 글자마다")
        self.assertEqual(post_rules._RESTORE, {0x115F: 0x0B, 0x1160: 0x2028, 0x3164: 0x200B})
        self.assertEqual(post_rules._AS_CONVERTED, {0x115F: "", 0x1160: " ", 0x3164: zwsp})
        self.assertEqual(sorted(post_rules._NINE_CODES), sorted(scan._SPLIT_CODES), "저장 검사의 아홉과 같다")
        self.assertEqual(sorted(post_rules._NINE_CODES), sorted(NINE))
        self.assertEqual(sorted(post_rules._PROTECT), sorted(NINE))
        for value in (0x115F, 0x1160, 0x3164):
            self.assertEqual(engine._strip_invisible(chr(value)), "", "엔진은 자리표도 숨은 글자로 지운다(되돌리지 못해도 안전한 쪽)")
            self.assertTrue(chr(value).isalnum() and re.match(chr(92) + "w", chr(value)), "변환기는 자리표를 낱말 글자로 읽는다(밑줄이 낱말 속 밑줄로 남는다)")

    def test_hidden_character_kinds_have_no_limit_for_protecting_a_split_key(self):
        """독립 검증 S 권고 2·Q 권고 2 — 한 글에 서로 다른 숨은 글자가 257종 이상이면 미리보기 앞 정리가 손대지 않아 줄 구분 글자로 쪼갠 키가 미리보기에 다시 보였다(기준과 같았고 올리기 길은 거절). 종류 수가 몇 가지든 같다 — 종류 0·2·3·100·255·256·257·300·1,000."""
        key = "sk_" + "live_" + S.body(30, S.ALNUM, 3)
        for kinds in (0, 2, 3, 100, 255, 256, 257, 300, 1_000):
            pad = "".join(chr(0xE100 + index) for index in range(kinds))
            pieces = (("NEL 로 쪼갬", key[:15] + chr(0x85) + key[15:]), ("LS 로 쪼갬", key[:15] + chr(0x2028) + key[15:]), ("낱말 + NEL + 키", "word" + chr(0x85) + key), ("PS 로 쪼갬", key[:9] + chr(0x2029) + key[9:]))
            for name, piece in pieces:
                with self.subTest(kinds=kinds, place=name):
                    self.assertTrue(hidden(preview_text("앞 문단\n\n" + pad + " 값은 " + piece + " 입니다\n\n뒷 문단"), key), "미리보기에 키가 보인다")

    def test_hidden_characters_around_the_underscores_of_a_key_do_not_let_markdown_emphasis_eat_them(self):
        """`sk` + 숨은 글자 + `_` + `live` + 숨은 글자 + `_` + 숨은 글자: 숨은 글자가 밑줄 앞뒤에 끼면 변환기의 Markdown 강조가 밑줄을 먹어 키가 엔진에 안 보였다(퍼징이 찾았다 — 기준에서도 같았고, 아홉 글자를 사용자 지정 글자로 바꾸는 첫 구현은 기준보다 더 샜다)."""
        key = "sk_" + "live_" + S.body(28, S.ALNUM)
        other_key = "hf_" + S.body(36, S.ALNUM)
        for code in [code for _hidden_name, code in HIDDEN] + [0xAD] + list(NINE):
            ch = chr(code)
            samples = {
                "두 밑줄 둘레": key[:2] + ch + key[2] + key[3:7] + ch + key[7] + ch + key[8:],
                "첫 밑줄 앞": key[:2] + ch + key[2:],
                "끝 밑줄 뒤": key[:8] + ch + key[8:],
                "두 키의 밑줄이 짝으로 읽힐 글": key[:2] + ch + key[2:] + " 그리고 " + other_key[:3] + ch + other_key[3:],
            }
            for name, piece in samples.items():
                with self.subTest(code=label(code), place=name):
                    shown = preview_text("앞" + chr(10) * 2 + "값 " + piece + " 끝" + chr(10) * 2 + "뒤")
                    self.assertTrue(hidden(shown, key), "미리보기에 키가 보인다")
                    self.assertTrue(hidden(shown, other_key), "미리보기에 둘째 키가 보인다")


class StoredLegacyTest(unittest.TestCase):
    """이미 저장된 옛 글(보관함에 직접 넣어 흉내 — `b04` 방식): 미리보기 누출 0·검토 거절 유지."""

    PAGES = posts.PagesValues("생활", "ko", SCHEME + "img.example.invalid/a.jpg", ("에너지",), "")

    def fresh(self):
        """보관함이 비어 있는 새 컨텍스트와 공급자 — 앞 반복의 글이 백업 전 검사에 섞이지 않게 반복마다 새로 만든다."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = ss.make_ctx(tmp.name, repo="")
        return ctx, posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: ctx)

    def test_a_stored_post_with_a_split_key_previews_without_the_key_and_the_review_still_refuses(self):
        rows = [item for item in shapes() if item[0] in ("aws", "github", "stripe", "openai", "slack", "npm")]
        for name, six, lead, token in rows:
            for code in (0x2028, 0x85, 0x0B):
                self.ctx, self.provider = self.fresh()
                view = projects.new_project(self.ctx, "옛 글 " + name, ss.ko_text())
                piece = token[:len(token) // 2] + chr(code) + token[len(token) // 2:]
                ss.inject_text(self.ctx, view.project_id, text=ss.ko_text() + "\n\n맨 끝에 " + piece)
                with self.subTest(shape=name, code=label(code)):
                    detail = self.provider.load_post(view.project_id, SAFE, NEVER)
                    self.assertTrue(hidden("\n".join(block.text for block in detail.preview.blocks), token), "미리보기에 키가 보인다")
                    with self.assertRaises(posts.PostFailure) as raised:
                        self.provider.review_post(posts.ReviewRequest(view.project_id, posts.PAGES, self.PAGES), SAFE, NEVER)
                    self.assertEqual(raised.exception.code, "CONTENT_INVALID", "줄 구분 글자가 든 글은 올리기 길이 예전처럼 거절한다")
                    current = projects.show_project(self.ctx, view.project_id)
                    spots = post_rules.secret_spots(current.title, current.source_content, current.references, current.assets)
                    self.assertEqual(bool(spots), six, "저장 검사가 아는 여섯 유형만 표시한다(예전과 같다)")
                    with self.ctx.store() as store:
                        try:
                            refuse.refuse_store_secret_shapes(store)
                            stopped = False
                        except AppError:
                            stopped = True
                    self.assertEqual(stopped, six, "백업 전 검사도 여섯 유형만 멈춘다(예전과 같다)")


class PlainTextUnchangedTest(unittest.TestCase):
    """숨은 글자만 낀 평범한 글은 한 글자도 바뀌지 않는다 — 가린 글은 숨은 글자를 지운 글에 가린 것과 같고 키 모양도 관문 이름도 없다."""

    WORDS = "오늘 날씨 에너지 절약 습관 생활 비용 전기 요금 가족 아침 저녁 운동 식사 계획 목표 기록 점검 확인 정리 시작 sun energy home plan check token key secret password value list item note task mask word sk ghp AKIA".split()

    def test_random_prose_with_hidden_characters_is_returned_as_the_stripped_text(self):
        rng = random.Random(20261126)
        marks = [chr(0x200B), chr(0x200C), chr(0x200D), chr(0x2060), chr(0xFEFF), chr(0xAD), chr(0xFE0F)] + [chr(code) for code in NINE]
        for round_number in range(300):
            words = [rng.choice(self.WORDS) for _ in range(rng.randint(5, 60))]
            text = ""
            for word in words:
                text += word + (rng.choice(marks) if rng.random() < 0.3 else "") + rng.choice([" ", " ", "\n", ", ", ". "])
            clean = engine._strip_invisible(text)
            with self.subTest(round_number):
                self.assertEqual(engine.mask(text), engine.mask(clean))
                self.assertFalse(engine.has_key_shape(text))
                self.assertEqual(publish_pages.secret_labels(text), set())

    def test_real_documents_with_hidden_characters_inserted_give_the_same_masked_text(self):
        rng = random.Random(7)
        names = ("docs/SECURITY.md", "AGENTS.md", "CHANGELOG.md", "src/chanceblog_desktop/security/shape.py", "tests/scan_samples.py")
        marks = [chr(0x200B), chr(0x2060), chr(0xFEFF), chr(0x200D)] + [chr(code) for code in NINE]
        for name in names:
            raw = (ROOT / name).read_text(encoding="utf-8")
            lines = raw.split("\n")
            for round_number in range(6):
                start = rng.randint(0, max(0, len(lines) - 40))
                piece = list("\n".join(lines[start:start + 40]))
                for _ in range(rng.randint(1, 12)):
                    piece.insert(rng.randint(0, len(piece)), rng.choice(marks))
                text = "".join(piece)
                clean = engine._strip_invisible(text)
                with self.subTest(name=name, round=round_number):
                    self.assertEqual(engine.mask(text), engine.mask(clean), "숨은 글자를 끼웠다고 가린 글이 달라지면 안 된다")
                    self.assertEqual(engine.has_key_shape(text), engine.has_key_shape(clean))

    def test_a_named_secret_keeps_its_old_label_when_hidden_characters_are_around(self):
        value = "Hunter2" + S.body(10, S.ALNUM)
        for hidden_name, code in HIDDEN:
            text = "설정" + chr(code) + " password: " + value + " 끝" + chr(code)
            with self.subTest(hidden_name):
                self.assertEqual(engine.mask(text), engine.mask(engine._strip_invisible(text)))
                self.assertTrue(hidden(engine.mask(text), value))


class PerformanceTest(unittest.TestCase):
    """병적 입력이 선형 시간이다 — 눈이 셋이 되어도 제곱으로 느려지지 않는다. 시간은 이 프로세스가 쓴 CPU 시간으로 재서(벽시계는 포화된 PC 에서 몇 배로 밀린다) 한 번 튄 것으로 빨갛게 하지 않는다(한도를 넘으면 처음부터 다시 재서 최대 `ATTEMPTS` 번 — 제곱은 매번 넘는다)."""

    SIZES = (6_400, 64_000)                                                    # 열 배 단계 — 선형이면 약 10배, 제곱이면 약 100배
    GROWTH_LIMIT = 40                                                          # 선형(10)과 제곱(100) 사이
    ATTEMPTS = 5

    @staticmethod
    def shapes(size):
        zwsp, bom = chr(0x200B), chr(0xFEFF)
        stripe = "sk_" + "live_" + S.body(28, S.ALNUM)
        aws = S.aws()
        return {
            "숨은 글자만": zwsp * size,
            "영문과 숨은 글자 번갈아": ("a" + zwsp) * (size // 2),
            "접두어와 숨은 글자": ("ghp_" + zwsp) * (size // 5),
            "낱말 + 숨은 글자 + 접두어": ("word" + zwsp + "AKIA") * (size // 9),
            "키 붙임 반복": ("w" + zwsp + stripe + zwsp + "n ") * (size // 40),
            "쪼갠 키 붙임 반복": ("w" + zwsp + aws[:8] + bom + aws[8:] + zwsp + "n ") * (size // 30),
            "키 한 글자마다 숨은 글자": ("".join(char + zwsp for char in stripe) + " ") * (size // 73),
            "닿지 않는 후보 + 숨은 글자 한 개": ("task_live_" + S.body(20, S.ALNUM) + " ") * (size // 32) + zwsp,
            "Bearer 와 구분 글자": ("Bearer" + chr(0x2028) + "abcdefghijklmnop ") * (size // 24),
            "이름 붙은 값과 숨은 글자": ("access_token=" + zwsp) * (size // 14),
            "JWT 첫 조각과 숨은 글자": ("eyJhbG" + zwsp) * (size // 7),                       # 이음 눈의 JWT 판이 `eyJ` 가 이어진 글에서 제곱으로 느려지던 병적 입력(ReDoS 점검이 찾았다)
            "닿는 후보가 길게 겹침": overlapping_crowd(size // 33) + zwsp,                    # 후보가 서로 겹치고 숨은 글자가 덩어리 끝에 있어 모든 후보가 닿는다 — 닿는 일치 뒤에 시작 다음에서 다시 찾으면 제곱으로 느려진다(독립 검증 S 의 변이 S05)
            "겹치는 병적 후보와 숨은 글자가 곁에": overlapping_crowd(size // 33) + " " + zwsp,   # 예산을 넘고 창에서도 넘는다 — 글 전체를 표지 하나로 가리고 끝낸다
            "겹치는 병적 후보와 숨은 글자가 먼 곳": overlapping_crowd(size // 66) + " " + "가나다 " * (size // 16) + zwsp,       # 예산을 넘지만 창이 병적 덩어리에 닿지 않는다 — 창에서만 다시 훑는다
        }

    @staticmethod
    def cpu_seconds(call, text, floor=0.1):
        """한 번 부르는 데 드는 CPU 시간(초). 벽시계가 아니라 이 프로세스가 실제로 쓴 시간이라 PC 가 포화되어 시험이 밀려도 흔들리지 않는다. 윈도의 CPU 시간 눈금이 약 16밀리초라 `floor` 이상 쌓일 때까지 되풀이해 나눈다."""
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

    def test_a_hundred_thousand_hidden_characters_between_a_word_and_a_key_end_fast_and_find_it(self):
        stripe = "sk_" + "live_" + S.body(28, S.ALNUM)
        text = "앞 word" + chr(0x200B) * 100_000 + stripe + " 뒤"
        self.assertLess(self.best(engine.mask, text), LIMIT_SECONDS)
        self.assertTrue(engine.has_key_shape(text))
        self.assertTrue(hidden(engine.mask(text), stripe))


class LongTextTest(unittest.TestCase):
    """20만 자를 넘는 글은 창으로 나눠 본다 — 키 속에 낀 수천 개의 숨은 글자가 창 경계에 걸쳐도 낱말에 붙은 키를 놓치지 않는다(독립 검증 S 의 SP-6 F1 — 지운 글에서는 먼저 지워 막았고, 원문 눈·이음 눈이 볼 원문은 숨은 글자 덩어리를 줄여서 막는다)."""

    @staticmethod
    def make(glue):
        token = "gs" + "k_" + S.body(46, S.ALNUM, 5)
        half = len(token) // 2
        step = 150_000 - 4_096                                                  # 창 시작 간격(겹침 4096)
        head = "가나다 라마바 사아자 차카타.\n" + "a " * ((step - 1_000 - 20) // 2)
        text = head + glue + token[:half] + chr(0x200B) * 6_000 + token[half:] + " b" * 30_000
        assert len(head) < step and len(head) + len(glue) + len(token) + 6_000 > 150_000, "키가 두 창 어디에도 통째로 들어가지 않는 자리다"
        return text, token

    def test_a_key_split_by_thousands_of_hidden_characters_across_a_window_edge_is_found_with_and_without_a_glued_word(self):
        for name, glue in (("붙임 없음", ""), ("낱말에 붙음", "word"), ("낱말 + 숨은 글자", "word" + chr(0x200B))):
            text, token = self.make(glue)
            self.assertGreater(len(text), engine.MAX_MASK_INPUT)
            with self.subTest(name):
                self.assertTrue(engine.has_key_shape_anywhere(text), "엔진이 창 경계에 걸친 패딩 속 키를 놓친다")
                self.assertTrue(publish_pages.secret_labels(text), "관문이 창 경계에 걸친 패딩 속 키를 놓친다")

    def test_collapsing_keeps_one_character_per_hidden_run_and_leaves_visible_text_alone(self):
        zwsp, bom, ls = chr(0x200B), chr(0xFEFF), chr(0x2028)
        self.assertEqual(engine._collapse_hidden("a" + zwsp * 5 + bom * 3 + "b" + zwsp + "c" + ls * 2 + zwsp + "d"), "a" + zwsp + "b" + zwsp + "c" + ls + "d")
        plain = "평범한 글 abc 123\n둘째 줄\t끝"
        self.assertIs(engine._collapse_hidden(plain), plain)
        self.assertEqual(engine._collapse_hidden(""), "")
        self.assertEqual(engine._strip_invisible(engine._collapse_hidden("x" + zwsp * 9 + "y" + bom * 4 + "z")), "xyz")


class GapsClosedTest(unittest.TestCase):
    """독립 검증 S 권고 4(변이 S02·S05·S09)와 시험 Q 권고 3(변이 N26 — JWT 가드의 최소 길이)이 지적한 시험 틈 — 일부러 틀리게 해도 초록이던 곳을 표본으로 못박는다."""

    def test_a_jwt_whose_first_part_holds_another_prefix_is_found_behind_a_word_and_a_hidden_character(self):
        """S02 — 이음 눈이 못 읽는 JWT(첫 조각 안에 머리 `ey` + `J` 가 또 있다)를 낱말 + 숨은 글자 + JWT 로 붙이면 원문 눈만 이 키를 읽는다 — 숨은 글자가 일치 바로 앞에 있는 자리(`_near_hidden` 의 `start - 1`)가 틀리면 샌다."""
        first = "ey" + "Jabcdefgh" + "ey" + "J" + S.body(20, S.B64URL, 3)
        jwt = first + "." + "ey" + "J" + S.body(24, S.B64URL, 5) + "." + S.body(30, S.B64URL, 9)
        for hidden_name, code in HIDDEN:
            for where, text in (("앞붙임", "word" + chr(code) + jwt), ("앞붙임 + 뒤", "word" + chr(code) + jwt + chr(code) + "next")):
                with self.subTest(hidden=hidden_name, place=where):
                    self.assertTrue(hidden(engine.mask(text), jwt), "가린 글에 JWT 조각이 남았다")
                    self.assertTrue(engine.has_key_shape(text))
                    self.assertTrue(publish_pages.secret_labels(text))

    def test_the_jwt_guard_reads_a_first_part_of_eight_characters_and_longer_but_not_seven(self):
        """Q 권고 3(변이 N26) — 이음 눈의 JWT 판은 첫 조각이 `eyJ` 뒤 8자 이상이어야 읽는다(정본 `_JWT` 와 같다). 7자는 JWT 가 아니고 8·9·11·12·40자는 낱말 + 속을 쪼갠 JWT + 낱말로 붙어도 찾는다 — 가드의 최소 길이를 12 로 올리면 8–11자가 샌다."""
        for size, found in ((7, False), (8, True), (9, True), (11, True), (12, True), (40, True)):
            jwt = "ey" + "J" + S.body(size, S.B64URL, 1) + "." + S.body(10, S.B64URL, 2) + "." + S.body(10, S.B64URL, 3)
            text = "word" + jwt[:len(jwt) // 2] + ZWSP + jwt[len(jwt) // 2:] + "next"
            with self.subTest(size=size):
                self.assertEqual(engine.has_key_shape(text), found)
                self.assertEqual(hidden(engine.mask(text), jwt), found)

    def test_touching_candidates_that_overlap_for_a_long_stretch_yield_one_span_and_stay_fast(self):
        """S05 — 닿는 일치를 낸 뒤에는 그 일치의 끝에서 다시 찾는다. 시작 다음에서 다시 찾으면 겹치는 후보마다 긴 구간을 되풀이해 제곱으로 는다(변이는 출력이 같고 시간만 늘었다)."""
        pattern = loose_pattern("OpenAI 프로젝트 키")
        clean = overlapping_crowd(600)
        spans = loose_spans(pattern, clean, [len(clean)])
        self.assertEqual(spans, [(1, len(clean))], "닿는 후보가 겹쳐도 먼저 낸 일치의 끝에서 다시 찾는다 — 구간 하나")
        raw = engine.mask(clean + ZWSP)
        self.assertEqual(raw.count("[가림"), 1)
        self.assertEqual(raw, "X" + "[가림: OpenAI 프로젝트 키]")

    def test_a_text_just_under_the_input_limit_keeps_its_tail_after_the_first_masking(self):
        """S09 — 숨은 글자 눈이 먼저 가린 글을 다시 자르지 않는다(변이는 먼저 가린 글을 199,000자로 잘랐고 20만 자 가까운 글의 뒤가 사라졌다)."""
        stripe = "sk_" + "live_" + S.body(28, S.ALNUM)
        head, tail = "앞 word" + ZWSP + stripe + " 중간 ", " 끝맺음표"
        text = (head + "가나다 라마바 " * 30_000)[:199_800 - len(tail)] + tail
        self.assertEqual(len(text), 199_800)
        masked = engine.mask(text)
        self.assertTrue(masked.endswith(tail), "먼저 가린 글을 다시 자르면 뒤가 사라진다")
        self.assertEqual(masked.count("[가림"), 1)
        self.assertTrue(hidden(masked, stripe))
        self.assertGreater(len(masked), 199_500)
        self.assertTrue(engine.has_key_shape(text))
        self.assertTrue(publish_pages.secret_labels(text))


class CodePointsTest(unittest.TestCase):
    """숨은 글자로 지워지는 글자 전체에서 고른 마흔아홉 가지 코드 포인트(제어·서식·사용자 지정·태그·변형 선택자·채움 글자 …) × 모양 여덟 × 자리 넷 — 엔진 가리기·키 모양 판정·올리기 관문·미리보기가 같은 판정이다(숨은 글자 넷·아홉뿐인 표의 일반화)."""

    CANDIDATES = (0x01, 0x07, 0x1B, 0x7F, 0x80, 0x9F, 0xAD, 0x34F, 0x600, 0x61C, 0x6DD, 0x70F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180B, 0x180E, 0x180F, 0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x202A, 0x202D, 0x202E,
                  0x2060, 0x2061, 0x2064, 0x2066, 0x2069, 0x206F, 0x2800, 0x3164, 0xE000, 0xF8FF, 0xFE00, 0xFE0F, 0xFEFF, 0xFFA0, 0xFFF9, 0xFFFB, 0xF0000, 0x1D173, 0xE0001, 0xE0020, 0xE007F, 0xE0100)
    SHAPES = ("aws", "github", "jwt", "bearer", "openai", "stripe", "npm", "groq")
    WHERE = ("leading", "both", "split", "both+split3")

    def test_forty_nine_code_points_are_hidden_found_blocked_and_previewed_without_the_key(self):
        codes = [code for code in self.CANDIDATES if engine._strip_invisible("a" + chr(code) + "b") == "ab"]
        self.assertEqual(len(self.CANDIDATES), 49)
        self.assertGreaterEqual(len(codes), 45, "파이썬 판의 유니코드 표에서 지워지지 않는 글자가 너무 많아 표가 비어 간다")
        failures, count = [], 0
        for name, _six, lead, token in (row for row in shapes() if row[0] in self.SHAPES):
            for code in codes:
                for where in self.WHERE:
                    text = place(lead, token, chr(code), where)
                    count += 1
                    bad = []
                    if not hidden(engine.mask(text), token):
                        bad.append("mask")
                    if not engine.has_key_shape(text):
                        bad.append("shape")
                    if not publish_pages.secret_labels(text):
                        bad.append("labels")
                    if not hidden(preview_text("앞\n\n값 " + text + " 끝\n\n뒤"), token):
                        bad.append("preview")
                    if bad:
                        failures.append((name, label(code), where, bad))
        self.assertGreater(count, 1_500)
        self.assertEqual(failures, [])


class WouldBeMaskedTest(unittest.TestCase):
    """`post_rules.would_be_masked`(이 앱을 연 동안 기억할 값에 키 모양이 있는지 묻는 길 — Pages 값 대화)도 낱말 + 숨은 글자 + 키 앞붙임을 놓치지 않는다. 지운 글만 엔진에 물으면 키가 낱말에 붙어 놓쳤다(SECSEP2 가 이 길도 같은 눈으로 본다)."""

    PLACES_USED = ("leading", "trailing", "both", "split", "leading+split")

    def test_every_shape_with_every_hidden_or_separator_character_in_every_place_counts_as_masked(self):
        for name, _six, lead, token in shapes():
            for code in [code for _name, code in HIDDEN] + list(NINE):
                for where in self.PLACES_USED:
                    with self.subTest(shape=name, code=label(code), place=where):
                        self.assertTrue(post_rules.would_be_masked(place(lead, token, chr(code), where)))

    def test_plain_values_with_hidden_characters_still_count_as_not_masked(self):
        family = chr(0x1F468) + chr(0x200D) + chr(0x1F469) + chr(0x200D) + chr(0x1F467)
        for value in ("에너" + chr(0xAD) + "지 절약", "가족 " + family + " 이야기", "가" + chr(0x2028) + "나", "a " + chr(0x200B) + " b", "앞" + chr(0x0B) + "뒤", "word" + chr(0x200B) + "next 값", chr(0x200B) + chr(0xFEFF)):
            with self.subTest(value=value):
                self.assertFalse(post_rules.would_be_masked(value))

    def test_a_value_without_hidden_characters_is_decided_as_before(self):
        key = "sk_" + "live_" + S.body(28, S.ALNUM)
        self.assertTrue(post_rules.would_be_masked("값 " + key))
        self.assertFalse(post_rules.would_be_masked("값 word" + key[:3]))
        self.assertFalse(post_rules.would_be_masked("평범한 한 줄 설명이에요."))
        self.assertFalse(post_rules.would_be_masked(None))


class KnownLimitsTest(unittest.TestCase):
    """이 묶음이 닫지 않은 한계를 못박는다(SECSEP 의 알려진 한계 시험과 같은 방식) — 닫으면 이 시험이 빨개지고, 그때 단언을 '가려진다' 로 뒤집는다(D-820 ⑦ (나))."""

    def test_known_limit_headers_bare_key_and_base64_glued_behind_a_word_and_a_hidden_character_are_not_found(self):
        value = "Hq7" + S.body(24, S.ALNUM)
        encoded = base64.b64encode(("sk_" + "live_" + S.body(28, S.ALNUM)).encode()).decode().rstrip("=")
        zwsp = chr(0x200B)
        cases = {
            "Cookie": ("Cookie: sid=" + value, value), "Set-Cookie": ("Set-Cookie: sid=" + value + "; Path=/", value),
            "Proxy-Authorization": ("Proxy-Authorization: Negotiate " + value, value), "Key=": ("Key=" + value, value), "base64": (encoded, encoded),
        }
        for name, (piece, secret) in cases.items():
            with self.subTest(name):
                self.assertTrue(hidden(engine.mask("word " + piece), secret), "낱말과 공백으로 이은 같은 글은 예전부터 가려진다")
                self.assertFalse(hidden(engine.mask("word" + zwsp + piece), secret), "한계: 낱말 + 숨은 글자 + 눈속임 풀이 규칙(머리·`Key=`·base64)의 앞붙임은 아직 못 막는다 — 닫으면 이 단언을 뒤집는다")

    def test_known_limit_the_diagnostic_line_for_unexpected_errors_asks_the_engine_only_after_stripping_and_line_breaks(self):
        """`ui/core/app_state.py` 의 `unexpected_line`(표준 오류에 남기는 예외 한 줄)은 이 갈래가 건드릴 수 없는 파일이라 그대로다 — 줄 구분 글자를 줄바꿈으로 바꾸고 숨은 글자를 지운 글을 엔진에 물어 앞붙임·쪼갬이 샌다(외부로 나가지 않는 진단 줄). 고치면 이 시험이 빨개지고 단언을 뒤집는다."""
        from chanceblog_desktop.ui.core import app_state
        key = "sk-" + "proj-" + S.body(40, S.B64URL)
        zwsp, ls = chr(0x200B), chr(0x2028)
        self.assertTrue(hidden(app_state.unexpected_line(ValueError, "word " + key), key), "공백으로 이은 같은 글은 예전부터 가려진다")
        self.assertFalse(hidden(app_state.unexpected_line(ValueError, "word" + zwsp + key), key), "한계: 낱말 + 숨은 글자 + 키 앞붙임이 진단 줄에 남는다")
        self.assertFalse(hidden(app_state.unexpected_line(ValueError, key[:12] + ls + key[12:]), key), "한계: 줄 구분 글자로 쪼갠 키가 진단 줄에 남는다")

    def test_closed_a_space_replaced_by_a_hidden_character_is_found_in_the_shapes_that_need_a_literal_space(self):
        """독립 검증 S 권고 3(탐침 p12·p13)이 찾은 구멍 — 글자 그대로의 공백을 요구하는 모양(개인 키 머리말·`Bearer`·이름 뒤 값)에서 그 공백 자리를 ZWSP·WJ·BOM·소프트 하이픈이 대신하면 기준과 SECSEP2 모두 가리기가 못 가리고
        올리기 관문이 통과시켰다. **SECSEP3 가 닫았다(D-822)** — 이 시험은 SECSEP2 의 한계 핀(`test_known_limit_a_space_replaced_by_a_hidden_character_is_not_found_in_the_shapes_that_need_a_literal_space`)을 지우지 않고 같은 입력에서
        단언만 반대로 뒤집은 것이다(핀이 말하던 '아직 못 가린다·관문이 통과시킨다' 가 '가려진다·관문이 막는다' 로). 이유: 엔진에 공백 자리 눈(틈 눈)이 생기고 올리기 직전 관문이 숨은 글자를 공백 한 칸으로 읽은 글도 건다 — 닫힌 범위의 표·글자·길은
        `tests/test_security_gap_eyes.py` 가 못박는다. 이름 뒤 값과 `Basic` 은 가리기 전용 규칙이라 올리기 관문이 진짜 공백으로 이은 글도 막지 않는다 — 그 모양은 관문이 진짜 공백판과 같은 판정을 낸다(막히지 않는다는 뜻이다)."""
        value, body = S.body(30, S.ALNUM, 3) + "9", S.body(64, S.ALNUM, 1)
        forms = {
            "Bearer + 값": (lambda sep: "Bearer" + sep + value, value, True), "password + 값": (lambda sep: "password" + sep + value, value, False), "client secret + 값": (lambda sep: "client secret" + sep + value, value, False),
            "BEGIN + PRIVATE KEY 머리말": (lambda sep: "-----BEGIN" + sep + "PRIVATE KEY-----\n" + body + "\n-----END PRIVATE KEY-----", body, True),
            "PRIVATE + KEY 머리말": (lambda sep: "-----BEGIN PRIVATE" + sep + "KEY-----\n" + body + "\n-----END PRIVATE KEY-----", body, True),
        }
        for name, (make, secret, blocked) in forms.items():
            self.assertTrue(hidden(engine.mask("앞 " + make(" ") + " 뒤"), secret), name + ": 진짜 공백으로 이은 같은 글은 가려진다 — 이 시험이 빈 시험이 아니다")
            real_labels = publish_pages.secret_labels("앞 " + make(" ") + " 뒤")
            real_ok = gate.run_gates(render(ss.ko_text(extra="값은 " + make(" ") + "\n입니다."))).ok
            self.assertEqual(bool(real_labels), blocked, name + ": 진짜 공백판을 올리기 관문이 막는지(막는 모양과 가리기 전용 규칙의 차이)")
            for hidden_name, code in (("ZWSP", 0x200B), ("WJ", 0x2060), ("BOM", 0xFEFF), ("SHY", 0xAD)):
                text = "앞 " + make(chr(code)) + " 뒤"
                with self.subTest(form=name, hidden=hidden_name):
                    self.assertTrue(hidden(engine.mask(text), secret), "닫혔다: 공백 자리를 숨은 글자가 대신한 모양도 가려진다(SECSEP3, D-822)")
                    self.assertEqual(bool(publish_pages.secret_labels(text)), blocked, "닫혔다: 올리기 관문의 이름이 진짜 공백판과 같다(막는 모양은 비어 있지 않다)")
                    self.assertEqual(gate.run_gates(render(ss.ko_text(extra="값은 " + make(chr(code)) + "\n입니다."))).ok, real_ok, "닫혔다: 진짜 올리기 관문이 진짜 공백판과 같은 판정이다")
                    if blocked:
                        self.assertFalse(gate.run_gates(render(ss.ko_text(extra="값은 " + make(chr(code)) + "\n입니다."))).ok, "닫혔다: 개인 키 머리말·`Bearer` 는 올리기 관문이 막는다")

    def test_the_other_named_forms_are_not_open_to_the_glue(self):
        """`--cookie`·`-b`·`--api-key`·XML 태그·탭으로 이은 값은 낱말 + 숨은 글자 앞붙임에도 가려진다(경계가 없는 규칙) — 한계가 위 다섯 가지에 한정됨을 못박는다."""
        value = "Hq7" + S.body(24, S.ALNUM)
        zwsp = chr(0x200B)
        for name, piece in {"--cookie": "curl --cookie sid=" + value, "-b": "curl -b sid=" + value, "--api-key": "curl --api-key " + value, "XML": "<password>" + value + "</password>", "탭": "api_key\t" + value}.items():
            with self.subTest(name):
                self.assertTrue(hidden(engine.mask("word" + zwsp + piece), value))


class ContractTest(unittest.TestCase):
    """호출 규약 — 올리기 길(Pages 와 Blogger 초안)은 보내는 글 그대로를 `secret_labels` 에 건넨다. 소스에는 줄 구분 글자 아홉이 글자로 적혀 있지 않다."""

    def test_the_gate_takes_the_text_as_it_is_sent_and_sees_the_hidden_characters_itself(self):
        for hidden_name, code in HIDDEN:
            for name, _six, lead, token in shapes():
                if name not in ("openai", "npm", "hf", "aws", "bearer"):
                    continue
                with self.subTest(hidden=hidden_name, shape=name):
                    self.assertTrue(publish_pages.secret_labels("word" + chr(code) + lead + token))
        self.assertIn("보내는 글 그대로", publish_pages.secret_labels.__doc__, "호출 규약이 함수 설명에 있다")

    def blogger_path(self):
        """이 나무에 있는 두 모듈 `(변환기 함수, 보내기 직전 검사 모듈)` — 파일이 없으면(경로가 바뀌었으면) 건너뛰지 않고 빨개진다(경로 상수가 틀려도 조용히 초록이 되는 일을 막는다)."""
        self.assertTrue(BLOGGER_FLOW.exists() and BLOGGER_CONVERTER.exists(), "service/blogger_flow.py·render/blogger.py 가 없다 — 경로가 바뀌었다면 이 시험의 경로 상수를 고친다")
        from chanceblog_desktop.render.blogger import render_blogger_post
        from chanceblog_desktop.service import blogger_flow
        return render_blogger_post, blogger_flow

    @staticmethod
    def blogger_project(piece):
        return ContentProject.new("제목", ss.ko_text(extra=sentence(piece)), now="2026-11-02T00:00:00Z")

    def test_the_outgoing_blogger_path_if_it_exists_reaches_the_gate_with_the_exact_text(self):
        """Blogger 초안 길은 — 보내기 직전 검사(`blogger_flow.check_post`)가 **변환기가 만든 HTML 과 원고**를 둘 다 관문에 건네야 한다. 변환기(`render/markdown.py`)는 제어 글자(세로 탭·U+001C·DEL·BEL·쪽 나눔 …)와 사용자 지정 영역 글자(U+E000–U+F8FF)를 지워서
        HTML 에서는 낱말과 키가 그냥 붙은 글이 되고 경계 규칙이 키로 안 읽는다 — HTML 만 건네면 통과한다(독립 검증 S 필수-1: 합친 나무에서 3,000건 중 690건이 통과하고 HTML 에 키가 그대로 남았다). 그래서 이 시험은 낱말이 있는지가 아니라 **행동**을 본다:
        모양(여섯 유형 + 엔진 전용) × 숨은 글자(VT·U+001C·DEL·U+E000·ZWSP·FF·BEL) × 자리(앞붙임·양쪽 붙임·쪼갬)를 원고에 넣어 변환기와 검사를 거치면 `SECRET_IN_TEXT_BLOCKED` 또는 `SECRET_SHAPE_FOUND` 로 막혀야 한다. 파일이 없으면 건너뛰지 않고 빨개진다."""
        render_post, flow = self.blogger_path()
        failures, checked = [], 0
        for name, _six, lead, token in shapes():
            for hidden_name, code in BLOGGER_HIDDEN:
                for where in BLOGGER_PLACES:
                    project = self.blogger_project(place(lead, token, chr(code), where))
                    try:
                        post = render_post(project, "ko", tags=("에너지",))
                    except AppError:
                        continue                                                              # 변환기가 거절하면 아무것도 나가지 않는다
                    checked += 1
                    try:
                        flow.check_post(post, project, ())
                    except AppError as error:
                        if error.code not in BLOGGER_CODES:
                            failures.append((name, hidden_name, where, error.code))
                    else:
                        failures.append((name, hidden_name, where, "통과"))
        self.assertGreater(checked, 300, "변환기가 거의 다 거절하면 표본이 구멍을 겨냥하지 못한다")
        self.assertEqual(failures, [], f"{len(failures)}건이 보내기 직전 검사를 통과했거나 다른 이유로 막혔다")

    def test_the_blogger_check_needs_the_source_text_because_the_converter_erases_what_the_html_would_show(self):
        """같은 규약을 한 모양으로 곧게 — 원고에는 숨은 글자가 있어 관문이 키를 찾고(`secret_labels(원고)`), 변환기가 지우는 글자는 HTML 에서 사라져 `secret_labels(HTML)` 는 비어도 보내기 직전 검사는 막아야 한다.
        (HTML 이 비는 전제는 변환기의 지금 동작이다 — 시험은 전제를 단언하지 않고 증거 로그에만 남긴다. 단언은 '막힌다' 하나다.)"""
        render_post, flow = self.blogger_path()
        key = "sk_" + "live_" + S.body(28, S.ALNUM)
        for hidden_name, code in BLOGGER_HIDDEN:
            project = self.blogger_project("word" + chr(code) + key)
            post = render_post(project, "ko", tags=("에너지",))
            with self.subTest(hidden=hidden_name):
                self.assertTrue(publish_pages.secret_labels(project.source_content), "원고에는 숨은 글자가 있어 관문이 키를 찾는다")
                with self.assertRaises(AppError) as raised:
                    flow.check_post(post, project, ())
                self.assertIn(raised.exception.code, BLOGGER_CODES)

    def test_the_sources_have_no_raw_line_separator_characters(self):
        for name, path in SOURCES.items():
            source = path.read_text(encoding="utf-8")
            for code in NINE:
                self.assertNotIn(chr(code), source, f"{name}: {label(code)} 글자가 소스에 그대로 적혀 있다 — 정수 목록으로 둔다")

    def test_the_new_helper_names_exist(self):
        for name in ("_boundaryless", "_relaxed_chain", "_relaxed_shapes", "_hidden_cuts", "_raw_index", "_touching", "_loose_matches", "_chain_spans", "_union_replace", "_premask_hidden", "_BOUNDARY_PIECES", "_LOOSE_BUDGET", "_LOOSE_REACH", "_loose_zone", "_loose_windows"):
            self.assertTrue(hasattr(engine, name), name)
        for name in ("_carry_separators", "_NINE_CODES", "_PLACE_DELETED", "_PLACE_SPACED", "_PLACE_OTHER", "_PROTECT", "_RESTORE", "_AS_CONVERTED"):
            self.assertTrue(hasattr(post_rules, name), name)

    def test_the_boundaryless_variants_only_drop_boundary_pieces_and_still_match_what_the_original_matches(self):
        chain = engine._relaxed_chain()
        self.assertGreater(len(chain), 25)
        for pattern, replacement, _need in chain:
            self.assertNotIn(engine._WORD_B, pattern.pattern)
            for piece in engine._BOUNDARY_PIECES:
                self.assertNotIn(piece, pattern.pattern)
            self.assertTrue(replacement)
        for name, _six, lead, token in shapes():
            sample = lead + token
            originals = [pattern for pattern in engine._SHAPE_PATTERNS if pattern.search(sample)]
            self.assertTrue(originals, name)
            for pattern in originals:
                loose = engine._boundaryless(pattern)
                self.assertTrue(loose is None or loose.search(sample), name)
        self.assertIsNone(engine._boundaryless(engine._PEM), "경계 조각이 없는 패턴은 이음 눈에 필요 없다")

    def test_the_loose_eye_drops_every_boundary_piece_for_the_shapes_that_use_it(self):
        """이음 눈은 경계 조각 다섯을 모두 뺀다 — 속이 쪼개진 키가 앞뒤 이웃으로 경계를 어겨도(영숫자·밑줄·붙임표) 찾는다. 조각마다 그것을 쓰는 모양과 그 경계를 어기는 이웃으로 못박는다: 경계 조각을 변이로 하나씩 뺐을 때 넷째(Hugging Face 키 바로 뒤 밑줄)가 살아남은 시험 틈이다
        (검증자 Q 는 동치로 보았지만 경계 겨냥 표본 10,660건에서 60건이 갈렸다). 키는 가운데에 숨은 글자가 끼어 있고 모든 모양에서 가린 글에 키의 연속 여섯 글자가 없고 `has_key_shape`·`secret_labels` 가 참이다."""
        rows = {name: (lead, token) for name, _six, lead, token in shapes()}
        telegram = "1234567890:" + S.body(35, S.B64URL)
        samples = (
            ("둘째 조각 — JWT 바로 앞 밑줄·붙임표", "jwt", (("ab_", ""), ("ab-", ""), ("_", "next"), ("-", "next"))),
            ("셋째 조각 — AWS 키 바로 뒤 영숫자", "aws", (("", "next"), ("", "9"), ("word", "next"))),
            ("셋째 조각 — Replicate 키 바로 뒤 영숫자", "replicate", (("", "next"), ("", "9"))),
            ("넷째 조각 — Hugging Face 키 바로 뒤 밑줄", "hf", (("", "_x"), ("", "_"), ("word", "_x"), ("ab_", "_"))),
            ("다섯째 조각 — 텔레그램 키 바로 뒤 긴 낱말", "telegram", (("", "x" * 20), ("ab_", "_" + "x" * 20), ("", "-" + "x" * 16))),
        )
        for name, shape, neighbours in samples:
            lead, token = ("", telegram) if shape == "telegram" else rows[shape]
            half = len(token) // 2
            for pre, post in neighbours:
                text = "값은 " + pre + lead + token[:half] + ZWSP + token[half:] + post + " 입니다"
                with self.subTest(piece=name, pre=pre, post=post[:6]):
                    self.assertTrue(hidden(engine.mask(text), token), "가린 글에 키 조각이 남았다")
                    self.assertTrue(engine.has_key_shape(text), "has_key_shape")
                    self.assertTrue(publish_pages.secret_labels(text), "secret_labels")


class DocsTest(unittest.TestCase):
    """문서 세 곳(결정 행·보안 문서 소절·변경 이력 줄)이 있고 말하는 것이 코드와 같다 — 이 묶음의 글은 번호와 낱말로 찾는다(다른 묶음의 행·줄이 늘어도 깨지지 않게 최댓값은 못박지 않는다)."""
    HEADING = "### 숨은 글자 앞붙임과 원문 눈(SECSEP2 — D-820)"
    CHANGELOG_HEAD = "- 숨은 글자 앞붙임 구멍을 닫는다(SECSEP2 — 2026-11-26"

    @staticmethod
    def read(rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def plain(self, text, what):
        self.assertNotIn(chr(126), text, what + ": 물결표")
        self.assertNotRegex(text, r"(?i)(https?|ftp)://|www[.]", what + ": 웹 주소")
        self.assertNotIn("@@", text, what + ": 채우지 않은 자리")
        self.assertNotIn("{" * 2, text, what + ": 이중 중괄호")
        self.assertNotIn("}" * 2, text, what + ": 이중 중괄호")

    def test_the_decision_row_is_one_line_inside_the_big_table_with_the_words_that_matter(self):
        lines = self.read("docs/DECISIONS.md").splitlines()
        mine = [index for index, line in enumerate(lines) if line.startswith("| D-820 |")]
        self.assertEqual(len(mine), 1, "D-820 행은 정확히 한 줄이어야 한다")
        row = lines[mine[0]]
        self.assertTrue(lines[mine[0] - 1].startswith("| D-"), "큰 결정 표 안(앞 줄이 결정 행)이어야 한다 — 문서 끝에 새 표를 붙이지 않는다")
        self.assertTrue(row.rstrip().endswith("|") and row.split("|")[2].strip() == "2026-11-26")
        for word in ("SECSEP2", "D-760", "원문 눈", "이음 눈", "지운 글 눈", "합집합", "secret_labels", "호출 규약", "보내는 글 그대로", "Blogger 초안 길", "`_PROTECT`", "`_RESTORE`", "`_CONTROL`", "변환 앞", "T2", "한계", "차분",
                     "변이", "scan.py", "64", "`_premask_hidden`", "`_union_replace`", "뒷부분이 새거나 표지가 겹친다",
                     "재작업 1", "`_LOOSE_BUDGET`", "`_LOOSE_REACH`", "서른 글자", "`_PRIVATE`", "행동 시험", "project.source_content", "Pages 길", "Blogger 길은 다르다", "SECSEP3", "공백 자리"):
            self.assertIn(word, row, word)
        self.assertIn("첫 판의 '540 조합' 은 산식으로 810 이다", row, "⑧ 의 ReDoS 수치 정정(540 조합 → 산식 810 입력)")
        self.assertNotIn(" | ", row[len("| D-820 | 2026-11-26 | "):-1], "결정 칸 속의 세로줄은 색인이 칸 나눔으로 읽는다")
        self.plain(row, "D-820 행")

    def test_the_secsep3_decision_row_follows_and_says_what_it_decided(self):
        """독립 검증 S 권고 3 — SECSEP3 를 세우기로 한 결정이 행으로 있고(범위 ①②③·켜기 전 필수 ①), 코드를 바꾸지 않는 결정만임을 적었다."""
        lines = self.read("docs/DECISIONS.md").splitlines()
        mine = [index for index, line in enumerate(lines) if line.startswith("| D-821 |")]
        self.assertEqual(len(mine), 1, "D-821 행은 정확히 한 줄이어야 한다")
        row = lines[mine[0]]
        self.assertTrue(lines[mine[0] - 1].startswith("| D-"), "큰 결정 표 안(앞 줄이 결정 행)이어야 한다")
        self.assertTrue(row.rstrip().endswith("|") and row.split("|")[2].strip() == "2026-11-26")
        for word in ("SECSEP3", "D-820", "공백 자리", "`mask`", "`run_gates`", "ZWSP·WJ·BOM·소프트 하이픈", "`p12`·`p13`", "범위는 셋", "`_hidden_forms`", "`unexpected_line`", "켜기 전 필수", "`EXTERNAL_WRITE`", "`PAGES_BRANCH_PUSH`", "T0", "차단 사유는 아니다"):
            self.assertIn(word, row, word)
        self.assertNotIn(" | ", row[len("| D-821 | 2026-11-26 | "):-1], "결정 칸 속의 세로줄은 색인이 칸 나눔으로 읽는다")
        self.plain(row, "D-821 행")

    def test_the_docs_state_the_real_number_of_tests_of_this_module(self):
        """결정 행 ⑧ 과 변경 이력 줄이 적은 이 모듈의 시험 개수가 실제와 같다 — 시험을 더하거나 빼면 문서의 수도 같이 고쳐야 한다(첫 판의 문서 수치가 마지막 코드와 어긋났던 일 — 독립 검증 S 권고 5)."""
        count = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]).countTestCases()
        row = next(line for line in self.read("docs/DECISIONS.md").splitlines() if line.startswith("| D-820 |"))
        self.assertIn(f"새 시험 모듈 `tests/test_security_glue_eyes.py` {count}개", row)
        change = next(line for line in self.read("CHANGELOG.md").splitlines() if line.startswith(self.CHANGELOG_HEAD))
        self.assertIn(f"`tests/test_security_glue_eyes.py`({count}개)", change)

    def test_the_converter_erase_sets_the_docs_name_are_the_real_ones(self):
        """D-820 ①(나)·보안 문서가 적은 '변환기가 지우는 글자' 가 실제 소스와 같다 — `_CONTROL` 은 서른 글자(U+0000–0008·000B·000C·000E–001F·007F)이고 `_PRIVATE` 는 사용자 지정 영역 U+E000–F8FF 다(첫 판은 '이 여섯' 이라 적었다)."""
        from chanceblog_desktop.render import markdown as converter
        alphabet = "".join(map(chr, range(0x110000)))                                      # 모든 코드 포인트를 한 글에 늘어놓고 패턴을 한 번에 건다(글자마다 묻는 것보다 훨씬 싸다)
        controls = [ord(char) for char in converter._CONTROL.findall(alphabet)]
        private = [ord(char) for char in converter._PRIVATE.findall(alphabet)]
        self.assertEqual(controls, list(range(0, 9)) + [0x0B, 0x0C] + list(range(0x0E, 0x20)) + [0x7F])
        self.assertEqual(len(controls), 30)
        self.assertEqual((private[0], private[-1], len(private)), (0xE000, 0xF8FF, 0x1900))
        self.assertIn("서른 글자", self.read("docs/DECISIONS.md"))
        self.assertIn("U+007F — 서른 글자)과 `_PRIVATE`", self.read("docs/DECISIONS.md"), "결정 행 ①(나)이 `_CONTROL` 의 글자 수를 직접 적는다")
        self.assertIn("U+E000–U+F8FF", self.read("docs/DECISIONS.md"))
        self.assertIn("`_CONTROL` 서른 글자", self.read("docs/SECURITY.md"))

    def test_the_security_document_says_it_inside_the_scan_section_with_its_limits(self):
        text = self.read("docs/SECURITY.md")
        start = text.index("## 본문 속 Secret 형태 검사")
        end = text.index("\n## ", start + 5)
        self.assertEqual(text.count(self.HEADING), 1)
        self.assertTrue(start < text.index(self.HEADING) < end, "저장 검사 절 안에 있어야 한다")
        part = text[text.index(self.HEADING):end]
        for word in ("눈 셋", "지운 글 눈", "원문 눈", "이음 눈", "합집합", "`_premask_hidden`", "`_union_replace`", "`_boundaryless`", "`secret_labels`", "호출 규약", "보내는 글 그대로", "Blogger 초안 길", "`_PROTECT`", "`_RESTORE`",
                     "`_CONTROL`", "한계", "scan.py", "`_hidden_forms`", "64번", "CONTENT_INVALID",
                     "`_LOOSE_BUDGET`", "`_LOOSE_REACH`", "`_PRIVATE`", "원고", "행동", "SECSEP3", "Pages 길", "공백 자리"):
            self.assertIn(word, part, word)
        self.assertIn("아홉 글자는 **Pages 길**의 올리기 단계", part, "한계 ⑤ — 아홉 글자 거절은 Pages 길에만 맞는 말이다(Blogger 길은 거절 장치가 없다)")
        self.plain(part, "보안 문서의 새 소절")

    def test_the_old_limits_of_the_document_say_they_are_closed(self):
        text = self.read("docs/SECURITY.md")
        old = text[text.index("### 줄 구분 글자로 쪼갠 키·토큰(SECSEP — D-760)"):text.index(self.HEADING)]
        self.assertEqual(old.count("SECSEP2 가 그렇게 닫았다: D-820"), 1, "한계 ③")
        self.assertIn("SECSEP 때의 사실: 올리기 관문이 이 앞붙임을 통과시켰다 — 후속 갈래 SECSEP2 가 닫았다(D-820, 아래 소절)", old, "한계 ④")
        self.assertNotIn("현재 올리기 관문이 이 앞붙임을 통과시킨다", old, "지금은 통과시키지 않는다")
        self.assertIn("기준에서도 같았다(SECSEP2 가 닫았다: D-820)", old, "한계 ⑤")

    def test_the_switch_on_conditions_table_lists_this_bundle_and_the_blogger_convention(self):
        text = self.read("docs/SECURITY.md")
        section = text.split("### 켜기 전 필수 조건", 1)[1].split("\n## ", 1)[0]
        rows = [line for line in section.splitlines() if line.startswith("| ") and "SECSEP2" in line]
        self.assertEqual(len(rows), 1, "켜기 전 필수 조건 표에 이 묶음의 행이 정확히 하나 있어야 한다")
        for word in ("`secret_labels`", "원문 눈", "이음 눈", "D-820", "tests/test_security_glue_eyes.py", "`EXTERNAL_WRITE`", "`PAGES_BRANCH_PUSH`"):
            self.assertIn(word, rows[0], word)
        blogger = [line for line in section.splitlines() if line.startswith("| ") and "Blogger" in line and "`secret_labels`" in line]
        self.assertEqual(len(blogger), 1, "Blogger 호출 규약 행이 정확히 하나")
        self.assertIn("BLOGGER |", blogger[0])
        for word in ("원고도 관문에 건넨다", "HTML 과 원고", "행동 시험", "한 줄", "`SECRET_IN_TEXT_BLOCKED`", "`SECRET_SHAPE_FOUND`", "병합 가지에서 원고를 건네는 한 줄을 더했다"):
            self.assertIn(word, blogger[0], word)
        old_pin = "test_known_limit_a_space_replaced_by_a_hidden_character_is_not_found_in_the_shapes_that_need_a_literal_space"
        closed = "test_closed_a_space_replaced_by_a_hidden_character_is_found_in_the_shapes_that_need_a_literal_space"
        secsep3 = [line for line in section.splitlines() if line.startswith("| ") and "SECSEP3" in line]
        self.assertEqual(len(secsep3), 1, "켜기 전 필수 조건 표에 SECSEP3 행이 정확히 하나 있어야 한다(공백 자리를 숨은 글자가 대신한 모양)")
        for word in ("`EXTERNAL_WRITE`", "`PAGES_BRANCH_PUSH`", "D-821", "D-822", closed, "`p12`", "개인 키", "묶였다", "tests/test_security_gap_eyes.py", "`secret_labels`", "`hidden_as_space`"):
            self.assertIn(word, secsep3[0], word)
        self.assertNotIn("안 묶임", secsep3[0], "닫혔다 — 표 행이 더는 '안 묶임' 이 아니다")
        self.assertTrue(hasattr(KnownLimitsTest, closed), "표가 가리키는 시험이 있다(한계 핀을 뒤집은 시험)")
        self.assertFalse(hasattr(KnownLimitsTest, old_pin), "옛 한계 핀 이름은 없다 — 지우지 않고 이름과 단언을 뒤집었다")
        self.plain("\n".join(rows + blogger + secsep3), "켜기 전 필수 조건 표의 새 행")

    def test_the_changelog_has_one_line_of_this_bundle(self):
        lines = [line for line in self.read("CHANGELOG.md").splitlines() if line.startswith(self.CHANGELOG_HEAD)]
        self.assertEqual(len(lines), 1, "이 묶음의 고유 문장으로 찾는다 — 다른 갈래의 줄이 늘어도 깨지지 않는다")
        for word in ("눈 셋", "security/mask.py", "publish/pages.py", "secret_labels", "ui/core/post_rules.py", "tests/test_security_glue_eyes.py", "D-820", "T2", "한계", "합집합"):
            self.assertIn(word, lines[0], word)
        self.plain(lines[0], "변경 이력 줄")
        self.assertFalse(lines[0].startswith("- 줄 구분 글자 아홉으로 쪼갠 키·토큰을 저장 검사가 알아본다(SECSEP — 2026-11-25"), "SECSEP 의 줄과 섞이지 않는다")

    def test_the_sources_point_at_the_decision(self):
        for name, path in SOURCES.items():
            self.assertIn("D-820", path.read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
