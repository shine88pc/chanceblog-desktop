"""화면 층의 순수 파이썬 부분 시험(PySide6 없이 돈다) — 디자인 토큰·아이콘·문구·안내 규칙·사진 출처·내 사진 규칙·작업 스레드·가짜 서비스·뷰모델.

지키는 것:
  1) 토큰: 운영자가 정한 Text Token 5개의 이름·값, 순수 검정(#000000)을 어디에도 쓰지 않음, 밝은 테마만(테마 선택 없음), 색·글꼴 이름·배율 값을 코드에 직접 쓰지 않음, 글자 대비.
  2) 아이콘: 한 벌의 선 굵기(1.75~2)·눈금·채움 없음, 의미 표가 실제 아이콘을 가리킴.
  3) 문구: 결과를 약속하는 표현 없음, 영문 오류 코드·스택 트레이스가 기본 문구에 없음.
  4) 안내(토스트): 3~4초, 같은 안내는 쌓지 않고 시간만 늘림.
  5) 사진 출처: 두 줄(둘째 줄은 사진 페이지 주소 + UTM), 사진 페이지·작가 프로필 주소를 따로 저장, Unsplash 가 아닌 주소 거절.
  6) 내 사진 규칙: JPG·JPEG·PNG·WebP 만, 확장자만 믿지 않음, 20MB 초과 거절, 긴 변 12,000px 초과 경고, 원본 불변.
  7) 작업 스레드: 중복 시작 막기·취소·실패해도 입력 보존·콜백 안에서 다시 시작 가능·기술 문구를 내보내지 않음.
  8) 뷰모델: 홈의 여섯 상태, 거르기, 선택, 서랍, 진단 정보(코드·시각만), 지어내지 않기(없는 값은 '데이터 없음').
키 모양 문자열·네트워크 없이 돈다.
"""
import ast
import contextlib
import datetime
import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import app_state, attribution, board_view, icons, imagerules, jobs, notify, services, text, tokens  # noqa: E402

UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
SOURCES = sorted(UI_DIR.rglob("*.py"))


def source_of(path):
    return path.read_text(encoding="utf-8")


def load(provider=None, **kwargs):
    provider = provider or services.FakeHomeProvider()
    state = app_state.AppState(provider, **kwargs)
    state.apply_home(provider.load_home(lambda *a: None, lambda: False))
    return state


class TokensTest(unittest.TestCase):
    def test_text_tokens_are_the_five_operator_values(self):
        got = {name: value for name, _key, value, _use in tokens.TEXT_TOKENS}
        self.assertEqual(got, {"Text/Strong": "#1C1B18", "Text/Primary": "#1C1B18", "Text/Secondary": "#575249", "Text/Muted": "#6E675C", "Text/Disabled": "#A39C90"})  # clean-editorial-ui(D-1182)
        colors = tokens.palette()
        for _name, key, value, _use in tokens.TEXT_TOKENS:
            self.assertEqual(colors[key], value)

    def test_every_text_role_uses_a_text_token_or_a_tone_and_none_is_pure_black(self):
        colors = tokens.palette()
        for role, key in tokens.ROLE_TEXT.items():
            self.assertIn(key, tokens.TEXT_KEYS, role)
        for key, value in colors.items():
            self.assertNotIn(value.upper(), ("#000000", "#000"), key)

    def test_pure_black_is_not_written_anywhere_in_the_ui_code(self):
        pattern = re.compile(r"#000000|#000\b|['\"]black['\"]|QColor\(\s*0\s*,\s*0\s*,\s*0|rgba?\(\s*0\s*,\s*0\s*,\s*0|Qt\.black|Qt\.GlobalColor\.black", re.I)
        hits = [path.name for path in SOURCES if pattern.search(source_of(path))]
        self.assertEqual(hits, [])

    def test_only_the_light_theme_exists_and_no_theme_choice_is_shown(self):
        self.assertEqual(set(tokens.THEMES), {"light"})
        self.assertEqual(tokens.DEFAULT_THEME, "light")
        with self.assertRaises(KeyError):
            tokens.palette("dark")
        for value in text.T.values():
            self.assertNotRegex(value, r"테마|다크|Dark|어두운", value)

    def test_colors_live_in_tokens_only(self):
        """색 값(#rrggbb)은 tokens.py 에만 있다 — 화면 코드·부품·스타일시트 만들기에 직접 쓰지 않는다(Theme Token 으로 중앙 관리)."""
        hits = {path.name: re.findall(r"#[0-9A-Fa-f]{6}\b", source_of(path)) for path in SOURCES if path.name != "tokens.py"}
        self.assertEqual({name: found for name, found in hits.items() if found}, {})

    def test_no_font_family_name_is_written_in_the_app_code(self):
        """의도적 갱신(D-1182): 글꼴 스택은 토큰(`FONT_STACK`, Pretendard 우선·시스템 폴백) 한 곳에만 적는다. 그 밖의 화면 코드에 글꼴 이름(Segoe·맑은 고딕·Arial …)을 직접 쓰지 않는다."""
        self.assertEqual(tokens.FONT_STACK[0], "Pretendard")
        pattern = re.compile(r"Segoe|Malgun|맑은\s*고딕|Pretendard|Arial|Consolas|Courier|\bNoto\b|Roboto|Helvetica|Gulim|Dotum|Batang|font-family", re.I)
        hits = {path.name: pattern.findall(source_of(path)) for path in SOURCES if path.name != "tokens.py" and pattern.search(source_of(path))}
        self.assertEqual(hits, {})

    def test_the_screen_scale_is_never_multiplied_or_fixed_in_the_app_code(self):
        """High DPI 는 Qt6 가 자동 처리한다 — 배율 환경 변수·배율 곱셈·고정 값이 앱 코드에 없다."""
        pattern = re.compile(r"QT_SCALE_FACTOR|QT_FONT_DPI|QT_ENABLE_HIGHDPI|AA_EnableHighDpiScaling|AA_UseHighDpiPixmaps|HighDpiScaleFactorRoundingPolicy|setScaleFactor|RENDER_SCALE"
                             r"|devicePixelRatio\w*\s*\*|\*\s*[\w.()]*devicePixelRatio|logicalDotsPerInch|physicalDotsPerInch|\bdpi\s*=", re.I)
        hits = {path.name: pattern.findall(source_of(path)) for path in SOURCES if pattern.search(source_of(path))}
        self.assertEqual(hits, {})

    def test_typography_tokens_have_size_weight_and_line_height(self):
        self.assertTrue({"display", "h1", "h2", "body_lg", "body", "small", "caption", "button", "metric", "mono"} <= set(tokens.TYPE))
        for name, style in tokens.TYPE.items():
            self.assertTrue(10 <= style.size <= 32, name)
            self.assertIn(style.weight, (400, 500, 600, 700), name)
            self.assertTrue(1.1 <= style.line_height <= 1.7, name)
        self.assertEqual(tokens.type_style("sub"), tokens.TYPE["body"])

    def test_the_contrast_formula_gives_the_published_wcag_values(self):
        """대비 계산식 자체를 알려진 값으로 — 식이 조금 틀리면(계수 한 자리) 위의 '4.5 이상' 시험은 그대로 통과한다."""
        self.assertAlmostEqual(tokens.contrast("#FFFFFF", "#000000"), 21.0, places=6)
        self.assertAlmostEqual(tokens.contrast("#000000", "#FFFFFF"), 21.0, places=6)
        self.assertAlmostEqual(tokens.contrast("#FFFFFF", "#FFFFFF"), 1.0, places=6)
        self.assertAlmostEqual(tokens.contrast("#767676", "#FFFFFF"), 4.54, places=2)      # 흰 바탕에서 4.5 를 겨우 넘는 가장 연한 회색으로 잘 알려진 값
        self.assertAlmostEqual(tokens.luminance("#FF0000"), 0.2126, places=4)
        self.assertAlmostEqual(tokens.luminance("#00FF00"), 0.7152, places=4)
        self.assertAlmostEqual(tokens.luminance("#0000FF"), 0.0722, places=4)

    def test_text_contrast_is_readable_where_it_must_be(self):
        """본문·제목·보조 글자는 흰 바탕·앱 바탕에서 4.5 이상, 힌트(Muted)는 3 이상(보조 정보에만), 꺼진 글자(Disabled)는 Muted 보다 옅다(꺼진 것에만 쓴다)."""
        c = tokens.palette()
        for key in ("text_strong", "text_primary", "text_secondary"):
            for ground in ("surface", "bg_app", "surface_2"):
                self.assertGreaterEqual(tokens.contrast(c[key], c[ground]), 4.5, f"{key} on {ground}")
        self.assertGreaterEqual(tokens.contrast(c["text_muted"], c["surface"]), 3.0)
        self.assertLess(tokens.contrast(c["text_disabled"], c["surface"]), tokens.contrast(c["text_muted"], c["surface"]))
        for tone_key in ("success_text", "warning_text", "danger_text", "purple_text", "primary_text"):
            self.assertGreaterEqual(tokens.contrast(c[tone_key], c["surface"]), 4.5, tone_key)
        self.assertGreaterEqual(tokens.contrast(c["on_primary"], c["primary"]), 4.5)
        self.assertGreaterEqual(tokens.contrast(c["blog_a_text"], c["blog_a_bg"]), 4.5)
        self.assertGreaterEqual(tokens.contrast(c["blog_b_text"], c["blog_b_bg"]), 4.5)
        self.assertGreaterEqual(tokens.contrast(c["inverse_text"], c["inverse_bg"]), 4.5)

    def test_one_token_changes_everything_that_uses_it(self):
        changed = tokens.palette(overrides={"primary": "#123456"})
        self.assertEqual(changed["primary"], "#123456")
        with self.assertRaises(KeyError):
            tokens.palette(overrides={"no_such_key": "#123456"})

    def test_sizes_follow_the_operator_rules(self):
        self.assertGreaterEqual(tokens.SIZE["hit"], 36)
        self.assertEqual(tokens.SIZE["control_primary"], 44)
        self.assertTrue(40 <= tokens.SIZE["control"] <= 44)
        self.assertEqual(tokens.LAYOUT["window"], (1440, 900))
        self.assertLessEqual(tokens.LAYOUT["window_min"][0], 1280)
        self.assertEqual(icons.STROKE, 1.75)

    def test_the_tokens_nobody_uses_yet_are_the_documented_ones(self):
        """문서(UI_DESIGN_SPEC §2)가 '안 쓰는 값' 이라고 적은 토큰을 화면 코드가 정말 쓰지 않는지 — 쓰기 시작하면 이 시험이 문서를 고치라고 알린다. 쓰는 토큰은 반대로 쓰이고 있어야 한다(죽은 토큰이 아니다).
        의도적 갱신(UI-C0, D-150~): 간격 `SPACE` 와 그림자 `SHADOW`(와 카드 상태 `CARD_STATES`)는 새 부품·`theme.py` 가 쓰기 시작해 '안 쓰는 값' 에서 '쓰는 값' 으로 옮겼다 — 안 쓰는 값은 복사 표시 시간·hover/page 움직임·
        새 틀 크기(`FRAME`)·카드 규격(`CARD`)이다.
        의도적 갱신(UI-C1a, D-171·D-172·D-174): 새 틀 크기 `FRAME`(상단 앱 바·사이드바·서랍·상세 창 규칙)이 쓰기 시작해 '쓰는 값' 으로 옮겼다('다음 단계' 흐림은 토큰 색 `soon_text` 하나로 쓰고 `SOON_OPACITY` 는 그 값을 정한 비율이다) — 안 쓰는 값은 복사 표시 시간·hover/page 움직임·카드 규격(`CARD`)이다.
        의도적 갱신(P4d, D-270): 주제 후보 화면의 카드(`ui/qt/candidate_parts.py`·`candidate_screen.py`)가 카드 규격 `CARD`(안쪽 여백·간격·최소 폭·이미지 높이)를 쓰기 시작해 '쓰는 값' 으로 옮겼다 — 안 쓰는 값은 복사 표시 시간·hover/page 움직임이다.
        의도적 갱신(P4e, D-282): 초안 작성 화면의 복사 단추(`ui/qt/shell.py`)가 복사 표시 시간 `COPY_FEEDBACK_MS`(1.5~2초 — 복사 직후 단추가 `✓ 본문 복사됨` 으로 보이는 시간)를 쓰기 시작해 '쓰는 값' 으로 옮겼다 — 안 쓰는 값은 hover/page 움직임뿐이다."""
        others = "\n".join(source_of(path) for path in SOURCES if path.name != "tokens.py")
        self.assertNotRegex(others, r"MOTION_MS\[[\"'](?:hover|page)[\"']\]")                                               # 의도적 갱신(P4e, D-282): 복사 표시 시간(COPY_FEEDBACK_MS)은 아래 '쓰는 값' 목록으로 옮겼다 — 이 줄은 hover/page 만 지킨다
        for name in ("MOTION_MS", "TOAST_MS", "COPY_FEEDBACK_MS", "SCRIM_ALPHA", "RADIUS", "SIZE", "ICON", "LAYOUT", "TYPE", "TONES", "SPACE", "SHADOW", "CARD", "CARD_STATES", "FOCUS_RING_PX", "RING_STROKE_RATIO", "FRAME"):
            self.assertRegex(others, rf"\b{name}\b", name)
        self.assertRegex(others, r"\b(?:K|tokens)\.COPY_FEEDBACK_MS\b")                                                     # 의도적 갱신(P4e, D-282): 쓰는 곳은 `K.COPY_FEEDBACK_MS` 한 이름으로 읽는다(숫자를 화면 코드에 직접 적지 않는다)
        documented = (ROOT / "docs" / "UI_DESIGN_SPEC.md").read_text(encoding="utf-8")
        for word in ("SPACE", "SHADOW", "COPY_FEEDBACK_MS", "FRAME", "CARD", "안 쓰는 값"):
            self.assertIn(word, documented, word)

    def test_the_frame_sizes_stay_inside_the_ranges_the_operator_gave(self):
        """앱 틀의 크기는 명세가 정한 범위 안이다(손으로 적은 범위 — 값이 슬며시 바뀌지 않게): 사이드바 184~208·오른쪽 패널 280~320·위 막대 56~64·모서리 10~14·말풍선 모서리 8.
        의도적 갱신(UI-C0, D-150~): 새 기준(C-Type)에서 **입력 칸 모서리가 8**(문서 §11.1)이라 '입력' 은 10~14 묶음에서 빼 8 로 따로 못박았고, 카드·행은 14 → 12 로 바뀌어도 이 범위 안이다.
        의도적 갱신(UI-C1a, D-171·D-172): 사이드바 폭은 200~220 → **184~208**, 위 막대 높이는 64~72 → **56~64**(새 기준 C-Type §2 — 운영자 2026-11-06 확인 요청 004 가 새 틀로 진행하라고 함). 값은 새 틀 상수 `FRAME`(208·60)에서 읽는다.
        의도적 갱신(UI-C1d, D-201): **오른쪽 패널(내 블로그 현황·빠른 작업·활용 팁)이 홈에서 없어져** 그 폭 토큰(`LAYOUT["rail"]` 280~320)도 지웠다 — 운영자 2026-11-06 확인 요청 004 의 답 5. 이 줄이 지키던 범위는 없어진 부품의 것이라 뺐고(아래 시험이 토큰이 없음을 못박는다), 나머지 범위는 그대로다."""
        self.assertTrue(184 <= tokens.FRAME["sidebar"] <= 208, tokens.FRAME["sidebar"])
        for gone in ("rail", "rail_beside_min", "row_compact_below"):
            self.assertNotIn(gone, tokens.LAYOUT, gone)                                            # 없어진 오른쪽 패널·옛 추천 행(지표 칸 접기)의 토큰이 되살아나지 않는다
        for gone in ("sum_min_h", "row_min_h"):
            self.assertNotIn(gone, tokens.SIZE, gone)                                              # 옛 요약 카드·추천 행의 최소 높이
        self.assertTrue(56 <= tokens.FRAME["app_bar"] <= 64, tokens.FRAME["app_bar"])
        for name in ("card", "badge", "thumb", "row"):
            self.assertTrue(10 <= tokens.RADIUS[name] <= 14, (name, tokens.RADIUS[name]))
        self.assertEqual(tokens.RADIUS["button"], 8)  # clean-editorial-ui(D-1182): 단추/입력 모서리 8
        self.assertEqual(tokens.RADIUS["input"], 8)
        self.assertEqual(tokens.RADIUS["tooltip"], 8)
        self.assertEqual((tokens.SIZE["menu_h"], tokens.SIZE["badge_h"], tokens.SIZE["icon_button"], tokens.SIZE["chip_h"]), (44, 24, 36, 34))
        self.assertTrue(0.3 <= tokens.SCRIM_ALPHA <= 0.5, tokens.SCRIM_ALPHA)                 # 뒤를 덮는 막 — 뒤가 비쳐 보이는 어둠
        self.assertEqual((tokens.TOAST_MS, tokens.MOTION_MS["panel"]), (3500, 200))
        self.assertTrue(1500 <= tokens.COPY_FEEDBACK_MS <= 2000, tokens.COPY_FEEDBACK_MS)      # 복사 표시 1.5~2초(초안 작성 화면의 복사 단추가 쓴다 — 의도적 갱신(P4e, D-282): 이전엔 '아직 안 쓰는 값' 이었다)

    def test_every_text_role_keeps_its_agreed_size_weight_and_text_token(self):
        """글자 역할 하나하나의 크기·굵기·글자 색(Text Token)을 손으로 적은 표로 고정한다 — 한 글자 역할의 값이 바뀌면 화면 전체의 위계가 달라진다.
        의도적 갱신(UI-C0, D-150~): 새 기준(C-Type §5.2)으로 h1 22→24·h2 18→20·본문 큰 글씨 15/600→15/400 이 되었고 `h3`(17/600)·`micro`(11/500)가 새로 생겼다. 나머지는 그대로다."""
        agreed = {"display": (22, 700, "text_strong"), "h1": (22, 700, "text_strong"), "h2": (20, 700, "text_strong"), "h3": (17, 700, "text_strong"), "metric": (28, 700, "text_strong"),  # clean-editorial-ui(D-1182)
                  "body_lg": (15, 400, "text_primary"), "body": (14, 400, "text_primary"), "button": (14, 600, "text_primary"), "mono": (13, 400, "text_primary"),
                  "small": (13, 400, "text_secondary"), "caption": (12, 500, "text_secondary"), "micro": (11, 600, "text_secondary"), "sub": (14, 400, "text_secondary"), "muted": (14, 400, "text_muted")}
        self.assertEqual(set(agreed), set(tokens.ROLE_TEXT))
        for role, (size, weight, key) in agreed.items():
            style = tokens.type_style(role)
            self.assertEqual((style.size, style.weight, tokens.ROLE_TEXT[role]), (size, weight, key), role)


class IconsTest(unittest.TestCase):
    def test_every_icon_is_a_valid_outline_svg_on_the_same_grid(self):
        self.assertEqual(icons.STROKE_RANGE, (1.75, 2.0))
        self.assertTrue(icons.STROKE_RANGE[0] <= icons.STROKE <= icons.STROKE_RANGE[1])
        for name in icons.ICONS:
            root = ET.fromstring(icons.svg(name, 20, "#112233"))
            self.assertTrue(root.tag.endswith("svg"), name)
            self.assertEqual(root.get("viewBox"), "0 0 24 24", name)
            self.assertEqual(root.get("fill"), "none", name)
            self.assertEqual(float(root.get("stroke-width")), icons.STROKE, name)
            self.assertEqual((root.get("stroke-linecap"), root.get("stroke-linejoin")), ("round", "round"), name)
            self.assertNotRegex(icons.ICONS[name], r'fill="(?!none)', name)             # 채운 아이콘을 섞지 않는다

    def test_the_meaning_table_and_menus_point_at_real_icons(self):
        for feature, (name, tone) in icons.MEANING.items():
            self.assertIn(name, icons.ICONS, feature)
            self.assertIn(tone, tokens.TONES, feature)                                     # 색 계열도 토큰에 있는 것만
        for key, _label, name in app_state.NAV:
            self.assertIn(name, icons.ICONS, key)
        for key in ("home", "topics", "draft", "history", "blogs", "settings"):
            self.assertIn(key, icons.MEANING)

    def test_icon_sizes_follow_the_size_rules(self):
        self.assertEqual((tokens.ICON["nav"], tokens.ICON["card"], tokens.ICON["button"], tokens.ICON["button_sm"]), (18, 22, 18, 16))
        self.assertEqual(tokens.ICON["box"], 40)

    def test_every_icon_name_used_in_the_ui_code_exists(self):
        names = set()
        for path in SOURCES:
            if path.name == "icons.py":
                continue
            names |= set(re.findall(r'(?:icon_name|"icon"|icon=|IconWidget\(|IconButton\(|NavButton\(|ToneSwatch\(|StateCard\()\s*[:=(]?\s*"([a-z_]+)"', source_of(path)))
        self.assertEqual(sorted(name for name in names if name not in icons.ICONS), [])


class TextTest(unittest.TestCase):
    def test_no_promise_words_and_no_english_codes_in_the_screen_text(self):
        for key, value in text.T.items():
            for word in text.FORBIDDEN:
                self.assertNotIn(word, value, key)
            self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b", key)       # 영문 오류 코드(NETWORK_TIMEOUT …)
            self.assertNotRegex(value, r"Traceback|Exception|Error\b", key)

    def test_formatters_never_invent_values(self):
        self.assertEqual(text.fmt_demand(None), text.NO_DATA)
        self.assertEqual(text.fmt_docs(None), text.NO_DATA)
        self.assertEqual(text.fmt_demand(8600), "8,600회")
        self.assertEqual(text.fmt_int(None), text.NO_DATA)
        self.assertEqual(text.date_text(__import__("datetime").date(2026, 11, 3)), "2026년 11월 3일 (화)")


class NotifyTest(unittest.TestCase):
    def test_a_toast_lasts_three_to_four_seconds_and_same_text_extends_instead_of_stacking(self):
        policy = notify.ToastPolicy()
        self.assertTrue(3000 <= policy.duration_ms <= 4000)
        with self.assertRaises(ValueError):
            notify.ToastPolicy(2000)
        with self.assertRaises(ValueError):
            notify.ToastPolicy(5000)
        self.assertEqual(policy.offer("복사했어요")[0], "show")
        self.assertEqual(policy.offer("복사했어요")[0], "extend")
        self.assertEqual(policy.offer("  복사했어요 ")[0], "extend")
        self.assertEqual(policy.shown, 1)
        self.assertEqual(policy.offer("다른 안내")[0], "show")                          # 다른 안내는 그 자리를 바꾼다(쌓지 않는다)
        self.assertEqual(policy.shown, 2)
        policy.expire()
        self.assertEqual(policy.offer("다른 안내")[0], "show")
        self.assertEqual(policy.offer("")[0], "ignore")
        self.assertEqual(policy.offer(None)[0], "ignore")

    def test_a_very_long_toast_is_shortened(self):
        action, shown = notify.ToastPolicy().offer("가" * 500)
        self.assertEqual(action, "show")
        self.assertLessEqual(len(shown), notify.MAX_CHARS)

    def test_a_toast_is_cut_after_exactly_120_characters_by_hand_written_values(self):
        """위 시험은 구현 상수(`MAX_CHARS`)와 비교해서 상수를 1,200 으로 키워도 통과한다 — 손으로 적은 값으로 경계를 본다."""
        self.assertEqual(notify.ToastPolicy().offer("가" * 119), ("show", "가" * 119))
        self.assertEqual(notify.ToastPolicy().offer("가" * 120), ("show", "가" * 120))
        self.assertEqual(notify.ToastPolicy().offer("가" * 121), ("show", "가" * 119 + "…"))
        self.assertEqual(notify.ToastPolicy().offer("나 " * 300)[1], ("나 " * 60).strip()[:119] + "…")
        policy = notify.ToastPolicy()
        self.assertEqual(policy.offer("가" * 400)[0], "show")
        self.assertEqual(policy.offer("가" * 401)[0], "extend")                                  # 잘라 놓고 보면 같은 안내라 쌓이지 않는다


class AttributionTest(unittest.TestCase):
    PHOTO = "https://unsplash.com/photos/abc123"
    PROFILE = "https://unsplash.com/@sample"

    def credit(self, name="샘플 작가"):
        return attribution.PhotoCredit(name, self.PHOTO, self.PROFILE)

    def test_copy_is_two_lines_the_second_is_the_photo_page_with_utm_not_the_profile(self):
        lines = self.credit().copy_text().split("\n")
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], "Photo by 샘플 작가 on Unsplash")
        self.assertEqual(lines[1], self.PHOTO + "?utm_source=chanceblog_desktop&utm_medium=referral")
        self.assertNotIn("@sample", lines[1])

    def test_photo_page_and_profile_urls_are_kept_apart_in_the_metadata(self):
        meta = self.credit().metadata()
        self.assertEqual(meta["photo_page_url"], self.PHOTO)
        self.assertEqual(meta["photographer_profile_url"], self.PROFILE)
        self.assertNotEqual(meta["photo_page_url"], meta["photographer_profile_url"])
        self.assertIn("utm_source=", self.credit().profile_link())

    def test_utm_replaces_old_utm_values_and_keeps_other_arguments(self):
        link = attribution.with_utm("https://unsplash.com/photos/x?utm_source=old&ixid=1")
        self.assertIn("ixid=1", link)
        self.assertEqual(link.count("utm_source"), 1)
        self.assertIn("utm_source=chanceblog_desktop", link)

    def test_only_unsplash_https_addresses_are_accepted(self):
        for bad in ("http://unsplash.com/photos/x", "https://evil.example/photos/x", "https://unsplash.com.evil.example/x", "https://user:pw@unsplash.com/x", "javascript:alert(1)",
                    "https://unsplash.com/ x", "", None, "https://unsplash.com:8443/x"):
            with self.assertRaises(attribution.CreditError, msg=str(bad)):
                attribution.check_url(bad)
        with self.assertRaises(attribution.CreditError):
            attribution.PhotoCredit("이름", "https://evil.example/p", self.PROFILE)
        attribution.check_url("https://www.unsplash.com/photos/x")

    def test_the_name_is_cleaned_and_never_empty(self):
        self.assertEqual(self.credit("  가\u202e나\n다 ").photographer_name, "가 나 다")
        self.assertEqual(len(self.credit("가" * 300).photographer_name), attribution.MAX_NAME)
        with self.assertRaises(attribution.CreditError):
            self.credit("   ")


class ImageRulesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def file(self, name, size=100):
        path = Path(self.tmp.name) / name
        path.write_bytes(b"\xff" * size)
        return str(path)

    @staticmethod
    def seen(can_read=True, fmt="jpeg", width=800, height=600):
        return lambda _path: imagerules.Probe(can_read, fmt, width, height)

    def test_only_jpg_jpeg_png_webp_extensions_pass_the_first_check(self):
        self.assertEqual(imagerules.SUPPORTED_EXTENSIONS, (".jpg", ".jpeg", ".png", ".webp"))
        for name in ("a.jpg", "a.JPEG", "a.png", "a.webP"):
            self.assertTrue(imagerules.has_supported_extension(name), name)
        for name in ("a.gif", "a.bmp", "a.tiff", "a.svg", "a.txt", "a", "a.jpg.exe"):
            self.assertFalse(imagerules.has_supported_extension(name), name)
            verdict = imagerules.judge(self.file(name.replace("/", "_")), self.seen())
            self.assertEqual(verdict.kind, imagerules.UNSUPPORTED, name)
            self.assertIn("JPG·PNG·WebP", verdict.message)

    def test_a_real_image_passes_and_a_fake_one_is_refused_even_with_a_good_name(self):
        ok = imagerules.judge(self.file("a.jpg"), self.seen())
        self.assertTrue(ok.ok)
        self.assertEqual((ok.width, ok.height, ok.format, ok.warning), (800, 600, "jpeg", ""))
        fake = imagerules.judge(self.file("b.png"), self.seen(can_read=False))
        self.assertEqual(fake.kind, imagerules.NOT_IMAGE)
        self.assertEqual(fake.message, text.T["img_local_not_image"])

    def test_a_gif_renamed_to_jpg_is_refused_by_its_real_format(self):
        verdict = imagerules.judge(self.file("c.jpg"), self.seen(fmt="gif"))
        self.assertEqual((verdict.kind, verdict.format), (imagerules.UNSUPPORTED, "gif"))

    def test_the_size_limit_is_twenty_megabytes(self):
        self.assertEqual(imagerules.MAX_BYTES, 20 * 1024 * 1024)
        path = Path(self.tmp.name) / "big.jpg"
        with open(path, "wb") as handle:
            handle.truncate(imagerules.MAX_BYTES + 1)
        self.assertEqual(imagerules.judge(str(path), self.seen()).kind, imagerules.TOO_BIG)
        with open(path, "wb") as handle:
            handle.truncate(imagerules.MAX_BYTES)
        self.assertTrue(imagerules.judge(str(path), self.seen()).ok)

    def test_a_very_long_side_is_a_warning_not_a_refusal(self):
        self.assertEqual(imagerules.LONG_SIDE_WARN, 12_000)
        self.assertEqual(imagerules.judge(self.file("d.png"), self.seen(fmt="png", width=12_000, height=100)).warning, "")
        wide = imagerules.judge(self.file("e.png"), self.seen(fmt="png", width=12_001, height=100))
        self.assertTrue(wide.ok)
        self.assertEqual(wide.warning, text.T["img_local_long_side"])
        tall = imagerules.judge(self.file("f.webp"), self.seen(fmt="webp", width=100, height=13_000))
        self.assertTrue(tall.ok and tall.warning)

    def test_a_missing_file_and_a_reader_that_crashes_are_explained_without_stopping(self):
        self.assertEqual(imagerules.judge(str(Path(self.tmp.name) / "nope.jpg"), self.seen()).kind, imagerules.MISSING)

        def boom(_path):
            raise RuntimeError("secret internal text")

        verdict = imagerules.judge(self.file("g.jpg"), boom)
        self.assertEqual(verdict.kind, imagerules.UNREADABLE)
        self.assertNotIn("secret", verdict.message)

    def test_judging_never_changes_the_original_file(self):
        path = self.file("h.jpg", 5000)
        before = hashlib.sha256(Path(path).read_bytes()).hexdigest(), Path(path).stat().st_mtime_ns
        for probe in (self.seen(), self.seen(can_read=False), self.seen(fmt="gif")):
            imagerules.judge(path, probe)
        after = hashlib.sha256(Path(path).read_bytes()).hexdigest(), Path(path).stat().st_mtime_ns
        self.assertEqual(before, after)

    def test_judging_leaves_an_old_modification_time_alone(self):
        """방금 만든 파일은 수정 시각이 '지금' 이라 `utime(지금)` 으로 바꿔도 구별이 안 된다(윈도 시각 해상도) — 과거 시각으로 맞춘 파일로 본다."""
        path = self.file("old.jpg", 5000)
        os.utime(path, ns=(1_500_000_000 * 10**9, 1_500_000_000 * 10**9))                    # 2017-07 — 지금과 한참 다르다
        before = Path(path).stat().st_mtime_ns
        self.assertEqual(before, 1_500_000_000 * 10**9)
        for probe in (self.seen(), self.seen(can_read=False), self.seen(fmt="gif"), self.seen(width=20_000)):
            imagerules.judge(path, probe)
        imagerules.judge(path, lambda _path: (_ for _ in ()).throw(RuntimeError("읽기 실패")))
        self.assertEqual(Path(path).stat().st_mtime_ns, before)
        self.assertEqual(Path(path).stat().st_size, 5000)

    def test_every_refusal_has_its_own_message_and_none_is_technical(self):
        big = Path(self.tmp.name) / "big.jpg"
        with open(big, "wb") as handle:
            handle.truncate(imagerules.MAX_BYTES + 1)
        cases = (("img_local_unsupported", imagerules.judge(self.file("a.gif"), self.seen())), ("img_local_not_image", imagerules.judge(self.file("b.png"), self.seen(can_read=False))),
                 ("img_local_missing", imagerules.judge(str(Path(self.tmp.name) / "none.jpg"), self.seen())), ("img_local_too_big", imagerules.judge(str(big), self.seen())),
                 ("img_local_unreadable", imagerules.judge(self.file("c.jpg"), lambda _path: (_ for _ in ()).throw(RuntimeError("x")))))
        for key, verdict in cases:
            self.assertEqual(verdict.message, text.T[key], key)
            self.assertFalse(verdict.ok)
        self.assertEqual(len({verdict.message for _key, verdict in cases}), 5)                # 거절 이유마다 말이 다르다
        self.assertIn("20MB", cases[3][1].message)
        self.assertNotRegex(" ".join(verdict.message for _key, verdict in cases), r"Error|Exception|Traceback|[A-Z]{3,}_")


class JobsTest(unittest.TestCase):
    def run_job(self, work, **extra):
        events, done = [], threading.Event()

        def record(name):
            def callback(*args):
                events.append((name, args))
                if name in ("done", "error", "cancel"):
                    done.set()
            return callback

        runner = jobs.JobRunner()
        job = runner.start("k", work, payload={"입력": "그대로"}, on_progress=record("progress"), on_done=record("done"), on_error=record("error"), on_cancel=record("cancel"), **extra)
        self.assertIsNotNone(job)
        self.assertTrue(done.wait(5))
        job.join(2)
        return runner, job, events

    def test_a_job_reports_progress_then_the_result_and_returns_the_payload(self):
        def work(progress, cancelled):
            progress(0.5, "절반")
            return 42

        _runner, job, events = self.run_job(work)
        names = [name for name, _ in events]
        self.assertEqual(names, ["progress", "done"])
        self.assertEqual(events[-1][1], (42, {"입력": "그대로"}))
        self.assertEqual(job.state, jobs.Job.DONE)

    def test_a_failure_gives_back_the_input_unchanged_and_a_friendly_message(self):
        def work(progress, cancelled):
            raise jobs.JobFailure("연결이 끊겼어요.", code="NETWORK_DOWN")

        _runner, job, events = self.run_job(work)
        failure, payload = events[-1][1]
        self.assertEqual(events[-1][0], "error")
        self.assertEqual((failure.user_message, failure.code), ("연결이 끊겼어요.", "NETWORK_DOWN"))
        self.assertEqual(payload, {"입력": "그대로"})                                   # 입력 보존

    def test_an_unexpected_error_never_leaks_its_text(self):
        def work(progress, cancelled):
            raise ValueError("내부 경로 C:\\비밀\\값 과 입력한 글")

        _runner, _job, events = self.run_job(work)
        failure, _payload = events[-1][1]
        self.assertEqual(failure.user_message, text.T["job_failed"])
        self.assertEqual(failure.code, "ValueError")
        self.assertNotIn("비밀", failure.user_message + failure.code)

    def test_a_second_start_with_the_same_key_is_refused_while_it_runs(self):
        release = threading.Event()
        runner = jobs.JobRunner()
        first = runner.start("same", lambda progress, cancelled: release.wait(5))
        self.assertIsNotNone(first)
        self.assertTrue(runner.running("same"))
        self.assertIsNone(runner.start("same", lambda progress, cancelled: None))
        self.assertIsNotNone(runner.start("other", lambda progress, cancelled: None))
        release.set()
        first.join(2)
        self.assertFalse(runner.running("same"))
        self.assertIsNotNone(runner.start("same", lambda progress, cancelled: None))              # 끝난 뒤에는 다시 시작할 수 있다

    def test_cancel_stops_a_polite_job_and_discards_a_result_that_arrived_anyway(self):
        started = threading.Event()

        def polite(progress, cancelled):
            started.set()
            while not cancelled():
                time.sleep(0.005)
            raise jobs.JobCancelled()

        runner = jobs.JobRunner()
        events = []
        done = threading.Event()
        job = runner.start("c", polite, payload="P", on_cancel=lambda payload: (events.append(payload), done.set()))
        self.assertTrue(started.wait(2))
        runner.cancel("c")
        self.assertTrue(done.wait(2))
        self.assertEqual(events, ["P"])
        self.assertEqual(job.state, jobs.Job.CANCELLED)

        gate = threading.Event()
        late = runner.start("late", lambda progress, cancelled: (gate.wait(2), "결과")[1], on_done=lambda *a: events.append("done"), on_cancel=lambda p: events.append("cancelled"))
        runner.cancel("late")
        gate.set()
        late.join(2)
        self.assertEqual(events[-1], "cancelled")                                   # 취소를 눌렀으면 늦게 온 결과는 버린다

    def test_progress_stops_after_cancel_and_callbacks_may_restart_the_job(self):
        runner = jobs.JobRunner()
        restarted = []

        def again(result, payload):
            restarted.append(runner.start("loop", lambda progress, cancelled: None))     # 콜백 안에서는 이미 '끝남' 이라 다시 시작할 수 있다

        first = runner.start("loop", lambda progress, cancelled: 1, on_done=again)
        first.join(2)
        time.sleep(0.05)
        self.assertEqual(len(restarted), 1)
        self.assertIsNotNone(restarted[0])

    def test_a_crashing_callback_does_not_kill_the_job_and_only_its_class_name_is_kept(self):
        def bad(*args):
            raise KeyError("입력한 글")

        runner = jobs.JobRunner()
        job = runner.start("b", lambda progress, cancelled: 1, on_done=bad)
        job.join(2)
        self.assertEqual(job.callback_error, "KeyError")
        self.assertEqual(job.state, jobs.Job.DONE)

    def test_one_job_object_runs_only_once_even_if_it_is_started_twice(self):
        calls = []
        job = jobs.Job("once", lambda progress, cancelled: calls.append(1))
        self.assertTrue(job.start())
        self.assertFalse(job.start())                                                   # 같은 작업을 또 시작하지 않는다
        job.join(2)
        self.assertFalse(job.start())                                                   # 끝난 뒤에도(다시 돌리려면 새 작업)
        self.assertEqual(calls, [1])

    def test_cancel_all_and_join_all(self):
        runner = jobs.JobRunner()
        for name in "ab":
            runner.start(name, lambda progress, cancelled: [time.sleep(0.01) for _ in range(500) if not cancelled()])
        runner.cancel_all()
        self.assertTrue(runner.join_all(2))
        self.assertFalse(runner.running())

    def test_a_job_that_ends_with_system_exit_or_a_keyboard_interrupt_is_a_failure_not_forever_running(self):
        """`SystemExit` 는 `Exception` 이 아니라서 예전에는 작업이 영원히 running 으로 남아 다시 불러오기가 막혔다(검증 M-6)."""
        for stop in (SystemExit(3), SystemExit(), KeyboardInterrupt()):
            def work(progress, cancelled, stop=stop):
                raise stop

            runner, job, events = self.run_job(work)
            failure, payload = events[-1][1]
            self.assertEqual(events[-1][0], "error", repr(stop))
            self.assertEqual((failure.user_message, failure.code), (text.T["job_failed"], type(stop).__name__))
            self.assertEqual(payload, {"입력": "그대로"})                                      # 입력 보존
            self.assertEqual(job.state, jobs.Job.FAILED)
            self.assertFalse(runner.running("k"))
            self.assertIsNotNone(runner.start("k", lambda progress, cancelled: None))          # 다시 시작할 수 있다

    def test_job_threads_are_daemon_threads(self):
        """작업 스레드가 daemon 이 아니면 끝나지 않는 일 하나가 프로그램 종료를 막는다(창을 닫았는데 프로세스가 남는다) — 변이 N31."""
        release = threading.Event()
        runner = jobs.JobRunner()
        job = runner.start("stuck", lambda progress, cancelled: release.wait(30))
        try:
            self.assertTrue(job._thread.daemon)
            self.assertTrue(runner.running("stuck"))
        finally:
            release.set()
            job.join(2)

    def test_a_process_whose_job_never_ends_still_exits_at_once(self):
        """진짜 프로세스로 — 끝나지 않는 일(2분짜리)이 돌고 있어도 주 흐름이 끝나면 프로세스가 곧 끝난다. 작업 스레드가 daemon 이 아니면 2분을 기다려 시간 초과로 실패한다."""
        code = ("import sys, threading\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "from chanceblog_desktop.ui.core import jobs\n"
                "runner = jobs.JobRunner()\n"
                "runner.start('stuck', lambda progress, cancelled: threading.Event().wait(120))\n"
                "print('started', runner.running('stuck'))\n")
        result = subprocess.run([sys.executable, "-c", code, str(ROOT / "src")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "started True"), result.stderr[-300:])


class ServicesAndStateTest(unittest.TestCase):
    def test_the_fake_service_marks_itself_as_sample_and_has_missing_values_as_none(self):
        data = services.FakeHomeProvider().load_home(lambda *a: None, lambda: False)
        self.assertTrue(data.sample)
        self.assertTrue(services.FakeHomeProvider.sample)
        self.assertTrue(any(topic.demand is None for topic in data.topics))

    def test_each_scenario_gives_its_own_screen_state(self):
        expected = {"normal": "normal", "empty": "empty", "partial": "partial", "offline": "offline"}
        for scenario, state in expected.items():
            self.assertEqual(load(services.FakeHomeProvider(scenario)).list_state, state, scenario)
        failing = services.FakeHomeProvider("error")
        with self.assertRaises(jobs.JobFailure):
            failing.load_home(lambda *a: None, lambda: False)
        with self.assertRaises(ValueError):
            services.FakeHomeProvider("nope")

    def test_the_menu_has_only_the_completed_screens_and_no_size_cap_any_more(self):
        """의도적 갱신(UI-C1a, D-172): 옛 시험은 '메뉴 6개 이하(`MAX_NAV`)·운영자 순서' 와 자리표시 화면(`page_view`)을 못박았다. 운영자 2026-11-06 확인 요청 004 의 답 — **완성된 화면만 실제 Navigation**(홈·설정)이고
        메뉴는 화면이 완성될 때마다 늘어난다(D-155 ⑤ 개수 제한 없음). 그래서 개수 상한과 자리표시 화면은 없앴고, 새 규칙은 '메뉴의 열쇠 = 만들어진 화면의 열쇠'(아래 시험)다.
        의도적 갱신(P4b, D-210): **블로그 관리 화면이 완성돼 메뉴에 올랐다**(데이터·관리 묶음) — 메뉴는 홈·블로그 관리·설정 셋이고 '다음 단계' 목록에서는 빠졌다. 이 시험은 '완성된 화면만 연다' 는 규칙 그대로다.
        의도적 갱신(Seed 관리, D-230): **Seed 관리 화면이 완성돼 메뉴에 올랐다**(데이터·관리 묶음, 블로그 관리 앞 — C-Type §14.2 의 순서) — 메뉴는 홈·Seed 관리·블로그 관리·설정 넷이고 '다음 단계' 목록에서는 빠졌다."""
        # 의도적 갱신(P4d, D-270): **주제 후보 화면이 완성돼 메뉴에 올랐다**(핵심 작업 묶음, 홈 다음 — C-Type §14.2 의 순서) — 메뉴는 홈·주제 후보·Seed 관리·블로그 관리·설정 다섯이고 '다음 단계' 목록에서는 빠졌다. '완성된 화면만 연다' 는 규칙은 그대로다.
        # 의도적 갱신(P4e, D-282): **초안 작성 화면이 완성돼 메뉴에 올랐다**(핵심 작업 묶음, 주제 후보 다음 — C-Type §14.2 의 순서) — 메뉴는 홈·주제 후보·초안 작성·Seed 관리·블로그 관리·설정 여섯이고 '다음 단계' 목록에는 발행 기록만 남았다. '완성된 화면만 연다' 는 규칙은 그대로다.
        self.assertEqual([text.T[label] for _key, label, _icon in app_state.NAV], ["홈", "주제 후보", "초안 작성", "글 검토", "발행 기록", "Seed 관리", "블로그 관리", "설정"])        # 의도적 갱신(글 흐름 1a, D-633): 글 검토 메뉴가 핵심 작업 묶음 끝(초안 작성 다음)에 올랐다 / 의도적 갱신(글 흐름 1b, D-651): 발행 기록이 다음 단계 목록에서 실제 메뉴로 올라 글 검토 다음에 놓였다(메뉴 여덟)
        self.assertFalse(hasattr(app_state, "MAX_NAV"))
        state = load()
        self.assertFalse(state.nav("home"))                                           # 지금 화면은 다시 안 간다
        for unfinished in ("draft", "nope", ""):  # 아직 안 만든 화면과 모르는 화면은 열리지 않는다(P4b: 'blogs' 는 이제 완성된 화면이라 열린다 — 아래. Seed 관리: 'seed' 도 마찬가지 — 아래. P4d: 'topics' 도 마찬가지 — 아래. P4e: 초안 작성의 메뉴 열쇠는 'drafts' 라 옛 낱말 'draft' 는 여전히 열리지 않는다) / 의도적 갱신(글 흐름 1b, D-651): 발행 기록(`history`)이 실제 메뉴가 되어 '아직 안 만든 화면' 목록에서 뺐다 — 다음 단계 목록이 비었다. 나머지 이름은 그대로 열리지 않는다
            self.assertFalse(state.nav(unfinished), unfinished)
            self.assertEqual(state.page, "home", unfinished)
        self.assertFalse(hasattr(state, "page_view"))                                  # '아직 만들고 있어요' 자리표시 화면이 없다
        self.assertTrue(state.nav("topics"))
        self.assertEqual(state.page, "topics")
        self.assertTrue(state.nav("drafts"))
        self.assertEqual(state.page, "drafts")
        self.assertTrue(state.nav("seed"))
        self.assertEqual(state.page, "seed")
        self.assertTrue(state.nav("blogs"))
        self.assertEqual(state.page, "blogs")
        self.assertTrue(state.nav("settings"))
        self.assertEqual(state.page, "settings")

    def test_home_view_has_four_kpis_two_recommend_sections_two_lists_and_a_connection_line(self):
        """의도적 갱신(UI-C1d, D-201 — 운영자 2026-11-06 확인 요청 004 의 답 5·홈 구성): 옛 시험은 홈의 요약 카드 4·추천 행 5·칩 5 를 못박았다. 새 홈은 KPI 넷·Naver A 추천·Naver B 추천·작성 중 초안·최근 발행·연결 요약이고
        옛 요약 카드(`cards`)·칩(`chips`)·추천 행(`rows`)·오른쪽 패널(`rail`)·선택(`selected`)·옛 빈 상태(`empty`)·구역 머리(`section`)는 뷰모델에 없다."""
        view = load().home_view()
        self.assertEqual(set(view), {"title", "sub", "sample", "sample_tag", "state", "fetched", "refresh", "banner", "loading", "error", "board"})
        board = view["board"]
        self.assertEqual([item["label"] for item in board["kpi"]], ["추천 주제", "작성 완료", "발행 완료", "저장된 아이디어"])
        self.assertEqual([item["key"] for item in board["recommend"]], ["A", "B"])
        self.assertEqual([len(item["rows"]) for item in board["recommend"]], [5, 4])                    # 예시 보드: Naver A 다섯·Naver B 넷
        self.assertEqual((board["drafts"]["title"], board["recent"]["title"], board["connection"]["title"]), ("작성 중인 초안", "최근 발행", "연결 상태"))
        self.assertTrue(view["sample"])
        self.assertNotIn("date", view)                                                  # (UI-C1a, D-171) 홈 제목 줄의 날짜는 상단 앱 바(컴퓨터 시계)로 옮겼다
        for gone in ("cards", "chips", "rows", "rail", "selected", "empty", "section"):
            self.assertNotIn(gone, view, gone)

    def test_the_old_home_state_for_chips_selection_tips_and_quick_actions_is_gone(self):
        """의도적 교체(UI-C1d, D-201): 옛 `test_chips_filter_rows_and_keep_a_valid_selection` 은 칩 거르기·행 선택을 못박았다. 운영자 2026-11-06 확인 요청 004 의 답 5 — 추천 목록(칩·선택)과 빠른 작업·활용 팁은 홈에서 없어졌고
        그 상태·동작·값을 만들던 코드도 지웠다. 아래는 그것들이 되살아나지 않게 못박는다(이름이 하나라도 있으면 실패)."""
        state = load()
        for name in ("home_filter", "set_home_filter", "home_rows", "select_topic", "selected", "tip_visible", "dismiss_tip", "quick", "_live", "_match", "_card"):
            self.assertFalse(hasattr(state, name), name)
        for name in ("HOME_CHIPS", "HOME_ROWS", "STATUS_LABEL", "topic_vm"):
            self.assertFalse(hasattr(app_state, name), name)
        self.assertFalse(hasattr(services, "PRIORITY_RANK"))                           # 옛 추천 행의 정렬(작성 우선도)표

    def test_held_topics_are_counted_as_saved_ideas_and_the_recommended_count_comes_from_the_engine_rows(self):
        """의도적 갱신(UI-C1d, D-201): 옛 시험은 '추천 주제 6개(보류를 뺀 옛 후보 수)·칩 전체 6·행에 보류 없음' 을 못박았다(옛 행·칩이 없어졌다). 새 KPI '추천 주제' 는 홈에 보이는 Naver A·B 추천 줄의 합(예시 보드 5+4=9)이고
        '저장된 아이디어' 는 보류한 옛 후보 수(예시 8개 중 2개)다 — 보류한 것은 저장된 아이디어로만 센다."""
        kpi = {item["key"]: item for item in load().home_view()["board"]["kpi"]}
        self.assertEqual((kpi["ideas"]["text"], kpi["topics"]["text"]), ("2개", "9개"))
        self.assertEqual((kpi["done"]["text"], kpi["pub"]["text"]), ("3개", "2개"))

    def test_missing_values_are_shown_as_not_counted_yet_never_invented(self):
        """의도적 갱신(UI-C1d, D-201): 옛 시험은 옛 행의 월 검색량·문서 수·추세 '데이터 없음' 과 요약 카드의 '–' 를 못박았다(홈에서 옛 행과 월 검색량·문서 수를 없앴다). 새 규칙: 집계하지 못한 값은 0 이 아니라 `집계 전` 이다(접근 이름에도 그 글)."""
        state = load()
        state.apply_home(services.HomeData(topics=state.data.topics, board=state.data.board))                    # 작성·발행 수를 집계하지 못한 데이터
        kpi = {item["key"]: item for item in state.home_view()["board"]["kpi"]}
        self.assertEqual((kpi["done"]["text"], kpi["done"]["sub"], kpi["done"]["state"]), ("집계 전", text.T["sum_unavailable"], "before_count"))
        self.assertIn("집계 전", kpi["pub"]["a11y"])
        self.assertNotIn("0개", kpi["done"]["text"] + kpi["pub"]["text"])
        self.assertEqual(kpi["ideas"]["text"], "2개")                                                           # 센 값은 그대로

    def test_partial_hides_the_trend_and_offline_says_so(self):
        """의도적 갱신(UI-C1d, D-201): 옛 시험은 옛 행의 추세 칸을 봤다. 새 홈에서는 추천 줄의 관심도가 그 자리다 — 못 가져온 지표로 표시했으면 값이 남아 있어도 `관심도 데이터 부족`. 안내 띠는 옛 후보가 하나도 없어도(`empty`) 데이터가 말하는 대로 보인다."""
        partial = load(services.FakeHomeProvider("partial")).home_view()
        self.assertEqual(partial["banner"][1], text.T["partial"])
        self.assertTrue(all(row["interest"]["key"] == "none" for item in partial["board"]["recommend"] for row in item["rows"]))
        state = app_state.AppState(services.FakeHomeProvider())                          # 값이 남아 있어도 '못 가져온 지표' 로 표시했으면 화면은 그 값을 보이지 않는다(뷰모델의 규칙)
        state.apply_home(services.HomeData(topics=(), partial=("trend",), sample=True, board=services.sample_board()))
        self.assertEqual(state.list_state, "empty")
        self.assertEqual(state.home_view()["banner"], ("alert", text.T["partial"]))
        self.assertTrue(any(row.interest for item in state.data.board.channels for row in item.rows))
        self.assertTrue(all(row["interest"]["key"] == "none" for item in state.home_view()["board"]["recommend"] for row in item["rows"]))
        offline = load(services.FakeHomeProvider("offline")).home_view()
        self.assertEqual(offline["banner"], ("cloud_off", text.T["offline"]))
        self.assertIsNone(load().home_view()["banner"])

    def test_the_error_state_keeps_old_data_and_shows_codes_only_in_the_diagnostic_text(self):
        """의도적 갱신(UI-C1d, D-201 — 운영자 2026-11-06 확인 요청 004 의 답 5): 옛 요약 카드(`cards`)가 없어져 보이는 글에 새 KPI(`board.kpi`)의 보조 글을 넣고 '오류에는 안내 띠가 없다' 는 단언을 더했다 — 나머지 단언은 그대로다."""
        state = load()
        failure = jobs.JobFailure("연결이 끊겼어요.", code="NETWORK_DOWN")
        state.apply_failure(failure, __import__("datetime").datetime(2026, 11, 3, 10, 0, 0))
        view = state.home_view()
        self.assertEqual(view["state"], "error")
        self.assertIsNotNone(state.data)                                                # 이전 데이터는 지우지 않는다
        self.assertEqual(view["error"]["user"], "연결이 끊겼어요.")
        self.assertIn("NETWORK_DOWN", view["error"]["diag"])
        self.assertIn("2026-11-03 10:00:00", view["error"]["diag"])
        self.assertIsNone(view["banner"])                                               # 오류에는 안내 띠가 없다(오류 안내가 자기 말을 한다)
        visible = [view["title"], view["sub"], view["error"]["title"], view["error"]["desc"], view["error"]["user"], view["error"]["button"]] + [item["sub"] for item in view["board"]["kpi"]]
        for shown in visible:
            self.assertNotIn("NETWORK_DOWN", shown)

    def test_the_diagnostic_text_holds_only_the_code_and_the_time_and_masks_secret_shapes(self):
        fake_key = "AI" + "za" + "B" * 35
        shown = app_state.diagnostic_text(jobs.JobFailure("x", code=f"KEY_{fake_key}"), __import__("datetime").datetime(2026, 1, 2, 3, 4, 5))
        self.assertNotIn(fake_key, shown)
        self.assertEqual(len(shown.splitlines()), 2)
        self.assertNotIn("Traceback", app_state.diagnostic_text(jobs.JobFailure("x", code="")))

    def test_cancelled_loading_returns_to_the_previous_picture(self):
        state = load()
        state.list_state = "loading"
        state.apply_cancelled()
        self.assertEqual(state.list_state, "normal")
        empty = app_state.AppState(services.FakeHomeProvider())
        empty.apply_cancelled()
        self.assertEqual(empty.list_state, "empty")

    def test_loading_in_a_thread_ends_with_the_data_and_a_second_start_is_refused(self):
        provider = services.FakeHomeProvider(delay=0.3)
        state = app_state.AppState(provider)
        done, results = threading.Event(), []
        job = state.start_load(on_done=lambda data, payload: (results.append(data), done.set()))
        self.assertIsNotNone(job)
        self.assertEqual(state.list_state, "loading")
        self.assertTrue(state.loading)
        self.assertIsNone(state.start_load())                                           # 중복 클릭
        self.assertEqual(state.load_count, 1)
        self.assertTrue(done.wait(5))
        job.join(2)
        state.apply_home(results[0])
        self.assertEqual(state.list_state, "normal")
        self.assertFalse(state.loading)

    def test_cancelling_a_slow_load_calls_the_cancel_callback(self):
        state = app_state.AppState(services.FakeHomeProvider(delay=5))
        done = threading.Event()
        job = state.start_load(on_cancel=lambda payload: done.set())
        state.cancel_load()
        self.assertTrue(done.wait(3))
        job.join(2)
        self.assertEqual(job.state, jobs.Job.CANCELLED)

    def test_the_drawer_shows_details_and_no_internal_ids(self):
        state = load()
        self.assertTrue(state.open_drawer("s2"))
        view = state.drawer_view()
        self.assertEqual(view["topic"], "전기요금 절약 방법")
        labels = [field["label"] for field in view["fields"]]
        self.assertEqual(labels, ["월간 검색량", "PC·모바일 검색 비중", "관련 블로그 검색 결과 수", "최근 트렌드", "계절성", "기존 작성 여부", "보조 키워드", "데이터 조회일"])
        self.assertEqual(state.close_drawer(), "s2")
        self.assertIsNone(state.drawer_view())
        self.assertFalse(state.open_drawer("nope"))
        for shown in [view["topic"], view["reason"]] + [f"{f['label']} {f['value']}" for f in view["fields"]]:
            self.assertNotRegex(shown, r"\bs\d+\b")

    def test_recommend_rows_keep_the_engine_order_and_ranks_and_stop_at_five(self):
        """의도적 교체(UI-C1d, D-201): 옛 `test_the_home_list_is_ordered_by_priority_then_newest_with_hand_written_expectations` 는 옛 추천 행의 정렬(작성 우선도 → 최신 날짜)을 못박았다(옛 행을 홈에서 없앴다).
        새 추천 줄은 **엔진이 정한 순서 그대로**이고(홈이 점수로 다시 정렬하지 않는다) 순번은 1부터, 채널마다 많아야 다섯이다 — 손으로 적은 기대값."""
        rows = tuple(services.RecommendRow(f"r{n}", f"주제 {n}", score, None, None) for n, score in enumerate((55, 91, 70, 66, 80, 99, 10), start=1))
        board = services.BoardData((services.ChannelRead("A", "이름", True, "ok", "", rows), services.ChannelRead("B", "이름", True, "ok", "", ())), services.ListRead(), services.ListRead())
        state = app_state.AppState(services.FakeHomeProvider())
        state.apply_home(services.HomeData(board=board))
        section = state.home_view()["board"]["recommend"][0]
        self.assertEqual([(row["rank"], row["title"], row["score"]) for row in section["rows"]],
                         [(1, "주제 1", 55), (2, "주제 2", 91), (3, "주제 3", 70), (4, "주제 4", 66), (5, "주제 5", 80)])          # 점수 순으로 다시 정렬하지 않는다 · 여섯째·일곱째는 홈에 없다
        sample = [row["title"] for item in load().home_view()["board"]["recommend"] for row in item["rows"]]
        self.assertEqual(sample, ["자취방 곰팡이 없애는 순서", "전기요금 절약 방법", "노트북 배터리 오래 쓰는 법", "겨울철 실내 습도 관리", "에어프라이어 세척 순서",
                                  "프리랜서 종합소득세 신고 순서", "에어프라이어 고르는 기준", "무선 이어폰 비교 포인트", "주말 근교 조용한 카페 모음"])

    def test_only_fake_data_is_marked_as_an_example(self):
        """`예시 데이터` 표시는 가짜(예시) 데이터에만 — 실제 데이터를 예시라고 하거나(거짓 경고) 예시를 실제처럼 보이면 안 된다."""
        sample = load()
        self.assertTrue(sample.home_view()["sample"])
        sample.open_drawer("s1")
        self.assertTrue(sample.drawer_view()["sample"])
        real = app_state.AppState(services.FakeHomeProvider())
        real.apply_home(services.HomeData(topics=services.sample_topics(3), sample=False))
        self.assertFalse(real.home_view()["sample"])
        real.open_drawer("s1")
        self.assertFalse(real.drawer_view()["sample"])
        self.assertFalse(app_state.AppState(services.FakeHomeProvider()).home_view()["sample"])          # 아직 아무것도 못 받았을 때

    def test_the_drawer_split_is_pc_and_mobile_adding_up_to_one_hundred(self):
        state = load()
        state.open_drawer("s1")                                                         # 예시 후보 1: 모바일 78
        fields = {field["label"]: field["value"] for field in state.drawer_view()["fields"]}
        self.assertEqual(fields["PC·모바일 검색 비중"], "PC 22% · 모바일 78%")
        for mobile, expected in ((0, "PC 100% · 모바일 0%"), (45, "PC 55% · 모바일 45%"), (100, "PC 0% · 모바일 100%"), (None, "데이터 없음")):
            state.apply_home(services.HomeData(topics=(services.Topic(id="m", title="비중", blogs=("A",), mobile=mobile, date="2026-11-01"),)))
            state.open_drawer("m")
            shown = {field["label"]: field["value"] for field in state.drawer_view()["fields"]}
            self.assertEqual(shown["PC·모바일 검색 비중"], expected, mobile)

    def test_unbuilt_features_only_say_so(self):
        """의도적 갱신(UI-C1d, D-201): 옛 시험은 빠른 작업(`quick`)의 안내도 확인했다 — 빠른 작업은 홈에서 없어졌다. 상세 서랍의 초안 단추가 하는 안내는 그대로다(옛 후보 번호와 추천 줄 번호 둘 다).
        의도적 갱신(FLOW U-10, D-1088): 서랍의 초안 단추는 이제 '다음 단계에서 열려요' 안내뿐인 가짜 단추가 아니라 진짜 길(`make` — 주제 후보 화면의 `이 주제로 만들기` 와 같은 길)이다. 그래서 이 시험의 규칙 — '아직 없는 기능은
        안내만 하고 화면을 바꾸지 않는다' — 은 반대쪽에서 못박는다: 안내만 하던 길(`draft_requested`·`soon`)이 없어졌고, 서랍 어디에도 '다음 단계' 안내가 남아 있지 않으며(눌러도 아무 일 없는 단추 0개), 서랍을 열어 읽어도 화면은 그대로다."""
        state = load()
        for gone in ("draft_requested", "soon", "quick"):
            self.assertFalse(hasattr(state, gone), gone)
        for key in ("s1", "rA1"):                                                          # 옛 후보 번호와 추천 줄 번호 둘 다
            self.assertTrue(state.open_drawer(key), key)
            shown = state.drawer_view()
            self.assertEqual((shown["make"]["text"], shown["make"]["enabled"]), (text.T["flow_drawer_make"], True), key)
            self.assertNotIn("다음 단계", repr(shown), key)
            self.assertEqual(state.page, "home", key)                                      # 서랍을 열어 읽어도 화면은 그대로
        self.assertFalse(state.open_drawer("zzz"))                                         # 모르는 번호는 열리지 않는다(안내도 없다)

    def test_a_key_shaped_text_in_a_candidate_is_masked_everywhere_it_is_shown(self):
        fake = "AI" + "za" + "D" * 35                                                    # 구글 키 모양의 가짜 값(조각을 이어 만들어 저장소에는 키 문자열이 없다)
        topic = services.Topic(id="k1", title=f"제목 {fake}", desc=f"설명 {fake}", keywords=(fake, "평범한 키워드"), reason=f"이유 {fake}", season=f"계절 {fake}", blogs=("A",), date="2026-11-01")
        state = app_state.AppState(services.FakeHomeProvider())
        state.apply_home(services.HomeData(topics=(topic,), blogs=(services.BlogInfo("A", f"블로그 {fake}"),)))
        state.open_drawer("k1")
        shown = repr(state.home_view()) + repr(state.drawer_view())
        self.assertNotIn(fake, shown)
        self.assertIn("가림", state.drawer_view()["topic"])                              # 의도적 갱신(UI-C1d, D-201): 옛 시험은 홈 추천 행의 제목을 봤다 — 옛 후보의 글은 이제 상세 서랍에만 나간다
        self.assertIn("평범한 키워드", shown)

    def test_the_view_model_never_contains_internal_ids_or_english_status_codes(self):
        """의도적 갱신(UI-C1d, D-201): 옛 시험은 옛 행의 상태 이름표(`새 후보`·`선택됨`·`보류`)를 봤다(행이 없어졌다). 새 홈 뷰모델의 모든 사람이 읽는 글(접근 이름)에는 내부 번호(예시 줄 번호 `rA1`·옛 후보 번호 `s1`)와 영문 상태 이름이 없다 —
        `id`·`key`·`state` 같은 값은 글이 아니라 열쇠다."""
        board = load().home_view()["board"]
        lines = ([row["a11y"] for item in board["recommend"] for row in item["rows"]] + [row["a11y"] for row in board["drafts"]["rows"] + board["recent"]["rows"]]
                 + [item["a11y"] for item in board["kpi"]] + [board["connection"]["a11y"]])
        self.assertGreater(len(lines), 15)
        for line in lines:
            self.assertNotRegex(line, r"\b(?:r[AB]\d|s\d+|d\d|p\d)\b", line)
            for word in ("rising", "falling", "generated", "review", "before_count", "before_connect", "unavailable", "ready"):
                self.assertNotIn(word, line)

    def test_an_unexpected_exception_becomes_an_error_state_with_only_the_exception_name(self):
        """화면 스레드 슬롯에서 난 예외가 '불러오는 중' 에 멈추지 않고 오류 상태가 된다(검증 M-6). 예외의 내용(값·경로·키)은 상태·화면에 남지 않는다."""
        fake_key = "AI" + "za" + "E" * 35
        state = load()
        state.open_drawer("s1")
        state.apply_unexpected(ValueError(f"내부 경로 C:\\비밀\\값 {fake_key}"), datetime.datetime(2026, 11, 3, 10, 0, 0))
        view = state.home_view()
        self.assertEqual((view["state"], state.list_state), ("error", "error"))
        self.assertIsNone(state.data)                                                    # 이상한 값 때문에 난 오류일 수 있어 버린다
        self.assertIsNone(state.drawer_view())
        self.assertEqual(view["error"]["user"], text.T["job_failed"])
        self.assertIn("ValueError", view["error"]["diag"])
        self.assertIn("2026-11-03 10:00:00", view["error"]["diag"])
        shown = repr(view) + repr(vars(state.failure))
        for piece in (fake_key, "비밀", "C:\\", "내부 경로"):
            self.assertNotIn(piece, shown)
        state.apply_home(services.FakeHomeProvider().load_home(lambda *a: None, lambda: False))        # 다시 불러오면 회복한다
        self.assertEqual((state.list_state, state.failure), ("normal", None))

    def test_every_example_candidate_names_its_field_exactly_like_this(self):
        """예시 후보의 분야 값은 손으로 적은 기대값으로 모두 못박는다(변이 N54 — 하나를 바꿔도 시험이 통과했다).
        의도적 갱신(UI-C1d, D-201): 옛 시험은 이미지 자리 표시의 설명 글(`thumb.label` — `topic_vm`)까지 봤다. 추천 행의 썸네일이 홈에서 없어져 그 글이 없다 — 옛 `test_the_image_placeholder_names_a_field_only_when_the_field_is_known`
        (분야를 아는 후보만 설명에 분야를 말한다)도 같은 이유로 없앴다. 분야 값 자체(`Topic.category`)와 예시 표는 그대로 못박는다(실제 후보는 분야를 모른다 — `test_ui_adapters` 가 지킨다)."""
        expected = (("자취방 곰팡이 없애는 순서", "생활·집"), ("전기요금 절약 방법", "생활·에너지"), ("노트북 배터리 오래 쓰는 법", "IT·기기"), ("프리랜서 종합소득세 신고 순서", "재테크·세금"),
                    ("에어프라이어 고르는 기준", "쇼핑·가전"), ("무선 이어폰 비교 포인트", "쇼핑·가전"), ("겨울철 실내 습도 관리", "생활·집"), ("주말 근교 조용한 카페 모음", "장소·맛집"))
        topics = services.sample_topics()
        self.assertEqual(len(topics), len(expected))
        for topic, (title, field) in zip(topics, expected):
            self.assertEqual((topic.title, topic.category), (title, field))
        self.assertEqual(services.SAMPLE_CATEGORY, {"t_droplet": "생활·집", "t_bolt": "생활·에너지", "t_laptop": "IT·기기", "t_calc": "재테크·세금", "t_box": "쇼핑·가전", "t_headphones": "쇼핑·가전",
                                                    "t_coffee": "장소·맛집", "t_spark": "기타"})


class UnexpectedLineTest(unittest.TestCase):
    """처리하지 못한 예외를 표준 오류에 남기는 한 줄 — 예외 이름과 비밀을 가리고 경로를 지운 짧은 글뿐이다(추적에는 경로·값이 들어 있다)."""
    KEY = "AI" + "za" + "F" * 35

    def test_the_line_has_the_exception_name_and_no_secret_no_path_and_one_line(self):
        prefix = text.T["unexpected_line"] + " (KeyError)"
        for message in (f"키 {self.KEY} 가 들어 있음", "C:\\Users\\홍길동\\Desktop\\비밀.txt 를 열 수 없음", "\\\\서버\\공유\\폴더\\파일 접근 거부", "D:/폴더/하위/파일.md 오류", "줄\n바꿈\r\n있는 글", "평범한 문장"):
            line = app_state.unexpected_line(KeyError, message)
            self.assertTrue(line.startswith(prefix), line)
            self.assertNotIn("\n", line)
            self.assertLessEqual(len(line), len(prefix) + 2 + 120)
            for piece in (self.KEY, self.KEY[:12], "홍길동", "비밀.txt", "서버", "공유", "D:/", "Traceback"):
                self.assertNotIn(piece, line)
        self.assertIn("가림", app_state.unexpected_line(KeyError, f"키 {self.KEY}"))
        self.assertIn("(경로)", app_state.unexpected_line(OSError, "C:\\Users\\a\\b.txt 를 열 수 없음"))
        self.assertTrue(app_state.unexpected_line(KeyError, "평범한 문장").endswith("평범한 문장"))

    def test_a_key_that_straddles_the_cut_is_masked_first(self):
        for lead in range(60, 125):
            line = app_state.unexpected_line(RuntimeError, "가" * lead + " " + self.KEY)
            self.assertEqual([piece for piece in {self.KEY[i:i + 6] for i in range(len(self.KEY) - 5)} if piece in line], [], lead)

    def test_reporting_writes_one_line_to_the_stream_and_never_raises(self):
        stream = io.StringIO()
        self.assertTrue(app_state.report_unexpected(KeyError, f"키 {self.KEY} C:\\Users\\a\\b.txt", stream))
        line = stream.getvalue()
        self.assertEqual(len(line.splitlines()), 1)
        self.assertIn("(KeyError)", line)
        for piece in (self.KEY, self.KEY[:12], "a\\b.txt"):
            self.assertNotIn(piece, line)
        with contextlib.redirect_stderr(io.StringIO()) as default_stream:                    # 흐름을 안 주면 표준 오류
            self.assertTrue(app_state.report_unexpected(ValueError, "기본 흐름"))
        self.assertIn("(ValueError): 기본 흐름", default_stream.getvalue())
        self.assertFalse(app_state.report_unexpected(ValueError, "x", object()))             # 쓸 수 없는 흐름 — 예외 없이 False

    def test_any_value_is_survivable(self):
        class Unprintable:
            def __str__(self):
                raise RuntimeError("출력 못 함")

        self.assertTrue(app_state.unexpected_line(RuntimeError, Unprintable()).endswith("(RuntimeError)"))
        self.assertIn("(Exception)", app_state.unexpected_line(None, "x"))
        self.assertIn("(Exception)", app_state.unexpected_line(object(), "x"))
        self.assertIn("(ValueError)", app_state.unexpected_line(ValueError, None))
        self.assertLess(len(app_state.unexpected_line(ValueError, "x" * 300_000)), 400)                # 가리기 상한(20만 자)을 넘는 글도 짧은 한 줄

    def test_a_failed_mask_import_still_leaves_the_exception_name(self):
        """가림 모듈을 못 가져와도(`import` 실패) 한 줄 기록은 예외 이름만이라도 남는다 — 오류를 남기는 길이 오류를 내면 원인이 어디에도 안 남는다(G0c 독립 검증)."""
        with mock.patch.dict(sys.modules, {"chanceblog_desktop.security.mask": None}):
            self.assertTrue(app_state.unexpected_line(OSError, "x").endswith("(OSError)"))
            self.assertTrue(app_state.report_unexpected(OSError, "x", io.StringIO()))

    def test_a_path_with_spaces_is_erased_whole_never_half(self):
        """공백이 든 경로(`C:/Users/Jane Doe/…`·`Program Files`·유닉스식·네트워크·`~`)를 공백에서 끊어 반쪽만 지우면 이름 조각이 한 줄 기록에 남았다(독립 검증 N-1: `(경로) Doe/Documents/x.db`)."""
        cases = (
            ("C:/Users/Jane Doe/Documents/x.db", ("Jane", "Doe", "Documents", "x.db")),
            ("C:\\Users\\Jane Doe\\Documents\\x.db 를 열 수 없음", ("Jane", "Doe", "Documents", "x.db")),
            ("C:\\Program Files\\Chance Blog\\app.dll 접근 거부", ("Program", "Files", "Chance", "Blog", "app.dll")),
            ("d:\\내 문서\\홍 길동\\비밀 노트.txt", ("내 문서", "홍", "길동", "비밀", "노트")),
            ("/home/jane doe/문서 폴더/x.db not found", ("jane", "doe", "문서", "x.db")),
            ("/Users/Jane Doe/Library/x.db", ("Jane", "Doe", "Library")),
            ("\\\\서버\\공유 폴더\\Jane Doe\\x.db 접근 거부", ("서버", "공유", "Jane", "Doe", "x.db")),
            ("//server/share name/Jane Doe/x.db denied", ("server", "share", "name", "Jane", "Doe")),
            ("\\\\?\\C:\\Users\\Jane Doe\\x.db", ("Jane", "Doe")),
            ("file:///C:/Users/Jane Doe/x.db 열기 실패", ("Jane", "Doe", "x.db")),
            ("file:///home/jane doe/x.db 열기 실패", ("jane", "doe", "x.db")),                        # G0c: 유닉스식 파일 주소(세 번째 `/` 가 경로의 시작) — 이름 조각이 남던 한 가지 모양
            ("FILE:///Users/Jane Doe/x.db 열기 실패", ("Jane", "Doe", "x.db")),
            ("~/Jane Doe/문서/x.db", ("Jane", "Doe", "문서")),
            ("~\\Jane Doe\\x.db", ("Jane", "Doe")),
            ("경로:/home/jane doe/x.db", ("jane", "doe", "x.db")),                                # 콜론 바로 뒤의 `/` 한 개는 주소가 아니라 경로
            ("dir:~/Jane Doe/x", ("Jane", "Doe")),
            ("ssh host:/home/jane doe/x", ("jane", "doe")),
            ("\\\\wsl$\\Ubuntu\\home\\jane doe\\x", ("Ubuntu", "jane", "doe")),
            ("\\\\.\\pipe\\a b", ("pipe",)),
        )
        for message, pieces in cases:
            line = app_state.unexpected_line(OSError, message)
            self.assertEqual(line.count("(경로)"), 1, line)
            for piece in pieces:
                self.assertNotIn(piece, line, (message, line))

    def test_invisible_characters_cannot_hide_a_path_start_and_a_host_file_address_is_left_alone(self):
        """G0c(재확인 권장): 드라이브 글자와 콜론 사이·슬래시 앞에 폭 없는 글자를 끼워 경로의 시작을 쪼개면 지우기가 못 알아봤다 — 한 줄 기록은 보이지 않는 글자를 먼저 지운다. 호스트가 있는 `file://서버/…` 는 경로가 아니라 주소라 그대로다."""
        for message, pieces in (("C:\u200b\\Users\\Jane Doe\\x.db", ("Jane", "Doe")), ("C\u200b:/Users/Jane Doe/x", ("Jane", "Doe")), ("\u2060/home/jane doe/x", ("jane", "doe")),
                                ("\\\\\u200b서버\\공유\\Jane Doe\\x", ("서버", "Jane", "Doe")), ("file:\u200b///home/jane doe/x", ("jane", "doe"))):
            line = app_state.unexpected_line(OSError, message)
            self.assertEqual(line.count("(경로)"), 1, (message, line))
            for piece in pieces:
                self.assertNotIn(piece, line, (message, line))
        body = app_state.unexpected_line(OSError, "file://server/share/a b 열기 실패").split("(OSError): ", 1)[1]
        self.assertEqual(body, "file://server/share/a b 열기 실패")                                    # 호스트가 있는 주소는 경로가 아니다
        for message in ("profile:///home/x y 열기 실패", "myfile:///Users/a b"):                      # 앞이 낱말 글자인 `…file://` 은 파일 주소가 아니다(과잉으로 지우지 않는다)
            self.assertEqual(app_state.unexpected_line(OSError, message).split("(OSError): ", 1)[1], message)

    def test_a_quoted_path_ends_at_its_closing_quote_and_an_unquoted_one_at_the_end_of_the_line(self):
        def body(message):
            return app_state.unexpected_line(OSError, message).split("(OSError): ", 1)[1]               # 앞의 고정 문구를 뗀 본문

        self.assertEqual(body("[Errno 13] Permission denied: 'C:\\\\Users\\\\Jane Doe\\\\x.db' (다시 시도)"), "[Errno 13] Permission denied: '(경로)' (다시 시도)")      # 파이썬이 겹쳐 쓴 역슬래시도
        self.assertEqual(body('열 수 없음 "/home/jane doe/a b" 그리고 끝'), '열 수 없음 "(경로)" 그리고 끝')
        self.assertEqual(body("`C:\\내 폴더\\x` 와 'D:\\다른 폴더\\y' 비교"), "`(경로)` 와 '(경로)' 비교")
        self.assertEqual(body("'C:\\Users\\O'Brien Jr\\x.db' 못 읽음"), "'(경로)' 못 읽음")              # 따옴표 뒤가 영숫자면 이름의 일부(아포스트로피)
        self.assertEqual(body("C:\\Users\\Jane Doe\\x.db 를 열 수 없음"), "(경로)")                     # 따옴표가 없으면 어디서 끝나는지 모른다 — 줄 끝까지
        self.assertEqual(body("첫 줄 C:\\Users\\Jane Doe\\x.db\n둘째 줄 설명"), "첫 줄 (경로) 둘째 줄 설명")      # 줄바꿈은 경로가 끝나는 곳 — 줄바꿈이 한 칸으로 합쳐지기 전에 지운다
        self.assertEqual(body("'C:\\짝 없는 따옴표 경로\n다음 줄"), "'(경로) 다음 줄")
        for separator in ("\r\n", "\r", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):                    # 줄을 가르는 글자는 모두 경로가 끝나는 곳이다(`str.splitlines()` 와 같은 목록)
            shown_body = body("첫 줄 C:\\Users\\Jane Doe\\x.db" + separator + "둘째 줄")
            self.assertTrue(shown_body.startswith("첫 줄 (경로)") and shown_body.endswith("둘째 줄"), (separator, shown_body))
            self.assertNotIn("Jane", shown_body)
        for message in ("https://example.com/a b 실패", "ftp://host/x y 실패", "날짜 11/04 와 a/b 와 </p> 와 1 / 2", "pattern: /: 'str'", "20% / 30% 비율"):
            self.assertEqual(body(message), message)                                                       # 주소·날짜·태그·나눗셈은 경로가 아니다

    def test_paths_are_erased_before_the_text_is_cut_so_a_long_path_does_not_eat_the_message(self):
        """경로를 먼저 지우고 나서 가리고 자른다 — 거꾸로면 긴 경로가 120자를 다 써 버려 뒤의 설명이 사라진다(변이 N17)."""
        long_path = "C:\\" + "폴더 이름 " * 60 + "x.db"
        self.assertTrue(app_state.unexpected_line(OSError, f"'{long_path}' 를 열 수 없음").endswith("'(경로)' 를 열 수 없음"))
        self.assertTrue(app_state.unexpected_line(OSError, "저장하지 못함: '/home/" + "가 나 " * 80 + "x' 이유는 권한").endswith("'(경로)' 이유는 권한"))
        self.assertTrue(app_state.unexpected_line(OSError, "C:\\Users\\Jane Doe\\x.db\n" + "다음 줄 설명 " * 3).endswith("(경로) 다음 줄 설명 다음 줄 설명 다음 줄 설명"))

    def test_erasing_paths_is_linear_in_the_length_of_the_text(self):
        started = time.perf_counter()
        for value in ("'C:\\a' " * 40_000, "'C:\\a " * 40_000, "/a " * 100_000, "C:\\ " * 80_000, ("'/x y" + "\n") * 50_000, "\\" * 300_000, "'" * 300_000 + "C:\\", "~/" * 150_000):
            erased = app_state.erase_paths(value)
            self.assertIn("(경로)", erased)
            self.assertLessEqual(len(erased), len(value) + 10)
        self.assertLess(time.perf_counter() - started, 10)                                                 # 보통 1초 안쪽 — 제곱으로 느려지면 몇 분이 걸린다

    def test_with_no_standard_error_nothing_is_claimed_to_be_written(self):
        """pythonw·창 없는 exe 에는 표준 오류가 없다(`sys.stderr` 가 None) — 예전에는 아무 데도 안 남았는데 True 를 돌려줬다(독립 검증 N-2). 표준 출력으로 새지도 않는다."""
        out, stream = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stderr", None), contextlib.redirect_stdout(out):
            self.assertFalse(app_state.report_unexpected(ValueError, "기본 흐름"))
            self.assertFalse(app_state.report_unexpected(ValueError, "기본 흐름", None))
            self.assertTrue(app_state.report_unexpected(ValueError, "정한 흐름", stream))                    # 흐름을 직접 주면 그리로 쓴다
        self.assertEqual(out.getvalue(), "")
        self.assertIn("(ValueError): 정한 흐름", stream.getvalue())


class MaskThenCutTest(unittest.TestCase):
    """화면에 나가는 글은 **가린 뒤에 자른다**(독립 검증 M-1·N-6) — 자르기가 먼저면 한도에 걸친 키는 반쪽이 되어 가림 규칙이 못 알아본다.
    한도마다 키가 한도를 가로지르거나 바로 앞뒤에 오는 모든 자리(한글에 붙인 것·띄운 것)에서 키 조각이 안 남는지 본다 — 호출 위치에서 순서를 바꾸는 변이(N27·N28)를 잡는다."""
    KEYS = ("AI" + "za" + "SyD4e7Kq9ZmW2xV8bN5tR1cY6uH3jL0pGfA1B"[:35], "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8")        # 구글 키(39자)·GitHub 토큰(40자) 모양의 가짜 값

    @staticmethod
    def pieces(key, size=6):
        return {key[i:i + size] for i in range(len(key) - size + 1)}

    def straddling(self, limit):
        """(키, 글) — 키가 한도 글자 자리를 가로지르거나 바로 앞뒤에 오는 모든 자리의 글."""
        for key in self.KEYS:
            for lead in range(max(0, limit - len(key) - 2), limit + 2):
                for glue in ("", " "):
                    yield key, "가" * lead + glue + key

    def assert_clean(self, key, shown_text, where):
        self.assertEqual([piece for piece in self.pieces(key) if piece in shown_text], [], where)

    def test_a_failure_message_and_code_are_masked_before_their_cuts(self):
        for key, value in self.straddling(200):                                              # 문장 200자
            self.assert_clean(key, app_state.clean_failure(jobs.JobFailure(value, code="C")).user_message, ("message", value[-45:]))
        for key, value in self.straddling(80):                                               # 코드 80자(진단 정보도 같은 한도)
            self.assert_clean(key, app_state.clean_failure(jobs.JobFailure("문장", code=value)).code, ("code", value[-45:]))
            self.assert_clean(key, app_state.diagnostic_text(jobs.JobFailure("문장", code=value)), ("diagnostic", value[-45:]))

    def test_every_candidate_text_is_masked_before_its_own_cut(self):
        """의도적 갱신(UI-C1d, D-201): 옛 시험은 옛 추천 행(`topic_vm`)의 제목·설명·키워드·이유·글 종류·분야를 한도마다 훑었다. 그 행이 없어진 지금 옛 후보의 글이 나가는 곳은 홈 뷰모델과 상세 서랍뿐이라,
        같은 자리(모든 필드·모든 한도)에서 **두 곳 모두**에 키 조각이 없는지 본다 — 홈 뷰모델에는 옛 후보의 글이 아예 없고(없는 것이 가장 엄한 가림) 서랍은 가린 뒤에 자른다."""
        for field, limit in {"title": 200, "desc": 300, "keywords": 80, "reason": 300, "post_type": 40, "category": 40}.items():
            for key, value in self.straddling(limit):
                values = {"id": "k", "title": "제목", "date": "2026-11-01", field: (value, "평범한 키워드") if field == "keywords" else value}
                state = app_state.AppState(services.FakeHomeProvider())
                state.apply_home(services.HomeData(topics=(services.Topic(**values),)))
                state.open_drawer("k")
                shown = repr(state.home_view()) + repr(state.drawer_view())
                self.assert_clean(key, shown, (field, value[-45:]))
                self.assertNotIn(key, shown, field)

    def test_the_drawer_masks_before_cutting_too(self):
        for field, limit in {"title": 200, "reason": 300, "season": 80, "date": 40, "keywords": 300}.items():
            for key, value in self.straddling(limit):
                values = {"id": "d", "title": "제목", "blogs": ("A",), "date": "2026-11-01", field: (value, "평범한 키워드") if field == "keywords" else value}
                state = app_state.AppState(services.FakeHomeProvider())
                state.apply_home(services.HomeData(topics=(services.Topic(**values),)))
                state.open_drawer("d")
                self.assert_clean(key, repr(state.drawer_view()), (field, value[-45:]))

    def test_channel_names_in_the_recommend_headers_are_masked_before_the_forty_character_cut(self):
        """의도적 교체(UI-C1d, D-201): 옛 `test_blog_names_and_categories_in_the_side_panel_are_masked_before_the_forty_character_cut` 는 오른쪽 패널(내 블로그 현황)의 블로그 이름·분야를 40자 한도마다 훑었다.
        그 패널이 없어졌고 블로그 이름·분야(`BlogInfo`)는 홈 뷰모델에 나가지 않는다. 이름이 보이는 새 자리는 추천 구역 머리(`board_view.channel_vm` — 가린 뒤 40자로 줄인다)라 같은 한도 자리에서 거기를 본다."""
        for key, value in self.straddling(40):
            view = board_view.channel_vm(services.ChannelRead("A", value, True, "ok", "", ()))
            self.assert_clean(key, repr(view), value[-20:])
            self.assertLessEqual(len(view["name"]), 40)
            state = app_state.AppState(services.FakeHomeProvider())                                   # 옛 블로그 이름·분야는 뷰모델에 나가지 않는다
            state.apply_home(services.HomeData(topics=(), blogs=(services.BlogInfo("A", value, value),)))
            self.assert_clean(key, repr(state.home_view()), value[-20:])


class DocsStayHonestTest(unittest.TestCase):
    """문서의 알려 둔 한계가 코드의 실제와 같은지 — 독립 검증이 찾은 어긋남(N-2·N-4·N-5)이 되살아나지 않게 한다."""
    # 조각을 이어 만든 가짜 값(저장소에는 키 문자열이 없다). 가려져야 하는 것('c3' 묶음이 더한 `sk-proj-`·`sk-ant-api03-`·`sk-or-v1-` 포함)과, 가림 규칙이 아직 못 알아본다고 문서에 적은 것.
    MASKED = {"구글 AIza": "AI" + "za" + "SyD" + "x" * 32, "GitHub ghp_": "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8", "AWS AKIA": "AK" + "IA" + "ABCDEFGHJKLMNPQR",
              "sk-proj-": "s" + "k-" + "proj-" + "uASkv8Mcv5FThzKUfuBUcn2GYs3ETi3BMZp7Ram2Haiu8Ney", "sk-ant-api03-": "s" + "k-" + "ant-" + "api03-" + "3HZt4FUj4CNaq8Sbn3Jbjv9PfzAMarAJUgwEYhu9Qhr3F",
              "sk-or-v1-": "s" + "k-" + "or-v1-" + "3HZt4FUj4CNaq8Sbn3Jbjv9PfzAMarAJUgwEYhu9Qhr3FVm7G",
              "Slack xoxp-": "xo" + "xp-" + "1234567890-" + "AbCdEfGhIjKlMnOp",
              "AWS ASIA": "AS" + "IA" + "ABCDEFGHJKLMNPQR", "sk_live_": "s" + "k_live_" + "Xm5PYjyFYgs6Lcw7JXn7FRdt", "glpat-": "gl" + "pat-" + "euCWfs7NfpzDTj5ERevE",
              "Slack xapp-": "xap" + "p-1-A0123456789-1234567890123-" + "ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12"}               # L8(D-557)가 더해 이제 가려지는 것 — 예전에는 UNMASKED 에 있었다
    UNMASKED = {"16진 40자": "3a18f6d4b2907e5c" * 2 + "3a18f6d4", "영숫자 40자": "uASkv8Mcv5FThzKUfuBUcn2GYs3ETi3BMZp7Ram2", "base64 모양": "AQg2BNbsBKVhxFZivARis4GWn8HUhyHRbp5Mfq3GXqyA==",
                "임의 접두어": "n" + "aver-" + "HXp9JVizJScq6Ngr4HYrzBPdvFQbq7QY"}
    LIMIT_WORDS = ("16진", "영숫자", "base64", "접두어")                                                   # 한계 목록에 남아 있어야 하는 말(스펙 §9 와 D-32 (o) 둘 다) — L8(D-557)이 ASIA·sk_live_·glpat-·xapp- 을 이 목록에서 뺐다
    NOW_MASKED_WORDS = ("sk-proj-", "sk-ant-api03-", "sk-or-v1-", "AKIA", "ASIA", "sk_live_", "glpat-", "xapp-")      # 이제 가려진다고 적어야 하는 말('c3' 병합이 앞 셋, L8 이 뒤 넷을 더했다 — 문서에 그대로 있어야 한다)

    @staticmethod
    def doc(name):
        return (ROOT / "docs" / name).read_text(encoding="utf-8")

    def decision(self, number):
        match = re.search(rf"(?m)^\| {number} \|.*$", self.doc("DECISIONS.md"))
        self.assertIsNotNone(match, number)
        return match.group(0)

    def test_the_mask_limit_list_in_the_docs_matches_what_the_mask_really_recognizes(self):
        from chanceblog_desktop.security.mask import mask
        for name, value in self.MASKED.items():
            self.assertNotIn(value, mask("값 " + value + " 끝"), f"{name}: 문서가 '가려진다' 고 한 모양이 안 가려진다")
        for name, value in self.UNMASKED.items():
            self.assertIn(value, mask("값 " + value + " 끝"), f"{name}: 가림 규칙이 이 모양을 이제 알아본다 — UI_DESIGN_SPEC §9 와 DECISIONS D-32 (o) 의 한계 목록에서 빼고 이 시험의 목록도 고친다")
        spec, decision = self.doc("UI_DESIGN_SPEC.md"), self.decision("D-32")
        self.assertIn("경로 지우기가 알아보는 모양", spec)                                              # G0c 가 더한 §9 한 줄
        for word in self.LIMIT_WORDS:
            self.assertIn(word, spec, word)
            self.assertIn(word, decision, word)
        for word in self.NOW_MASKED_WORDS:
            self.assertIn(word, spec, word)
            self.assertIn(word, decision, word)
        self.assertNotIn("그 밖의 키 모양(구글·GitHub·AWS 등)은 가려진다", spec)           # `AKIA…` 한정이던 말 — ASIA… 는 안 가려진다
        for stale in ("'c3' 묶음이 규칙을 보강하기 전까지", "보강되는 묶음이 병합되기 전까지", "묶음이 병합되기 전까지의 한계"):       # 'c3' 가 아직 main 에 없을 때 쓰던 문장 — c3 는 2026-11-04 에 병합됐다
            self.assertNotIn(stale, spec)
            self.assertNotIn(stale, decision)

    def test_the_docs_say_the_one_line_record_needs_a_console(self):
        """한 줄 기록은 표준 오류에 쓴다 — pythonw·창 없는 exe 에는 표준 오류가 없어 어디에도 안 남는다(독립 검증 N-2). '조용한 실패도 아니다' 는 콘솔 실행 기준이다."""
        for where in (self.doc("UI_STATES.md"), self.decision("D-32"), self.doc("UI_DESIGN_SPEC.md")):
            self.assertIn("콘솔 실행 기준", where)
        self.assertIn("표준 오류가 없는", self.doc("UI_STATES.md"))
        self.assertIn("작은 오류 기록 파일", self.doc("UI_STATES.md"), "로그 파일을 설치 파일 묶음에 미루던 문장은 AP14(D-488)가 사실로 바꿨다 — 표준 오류가 없을 때는 작은 오류 기록 파일에 남는다")
        self.assertIn("errors.log", self.doc("UI_STATES.md"))

    def test_the_docs_say_the_tooltip_holds_the_cut_text_not_the_whole_name(self):
        """툴팁은 '전체' 가 아니라 어댑터가 가린 뒤 30자로 줄인 글이다(독립 검증 N-5)."""
        for name in ("UI_COMPONENTS.md", "UI_DESIGN_SPEC.md", "UI_VISUAL_QA.md"):
            self.assertNotIn("전체는 툴팁", self.doc(name), name)
        self.assertIn("받은 글", self.doc("UI_COMPONENTS.md"))
        self.assertIn("30자", self.doc("UI_COMPONENTS.md"))
        source = (UI_DIR / "qt" / "components.py").read_text(encoding="utf-8")
        self.assertNotIn("전체가 툴팁", source)
        self.assertNotIn("전체는 툴팁", (UI_DIR / "qt" / "screens.py").read_text(encoding="utf-8"))

    def test_the_docs_say_a_late_cancel_signal_is_ignored(self):
        self.assertIn("늦은 취소 신호", self.doc("UI_STATES.md"))


class PackageBoundaryTest(unittest.TestCase):
    def test_ui_core_adapters_and_launcher_never_import_pyside6_at_module_level(self):
        files = list((UI_DIR / "core").glob("*.py")) + [UI_DIR / "adapters.py", UI_DIR / "launcher.py", UI_DIR / "__init__.py"]
        for path in files:
            for node in ast.walk(ast.parse(source_of(path))):
                names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                for name in names:
                    self.assertFalse(name.split(".")[0] in ("PySide6", "shiboken6", "PyQt5", "PyQt6"), f"{path.name}: {name}")

    def test_the_qt_layer_only_depends_on_pyside6_and_the_standard_library(self):
        """PySide6 외 새 의존성 금지 — 서드파티는 PySide6(와 shiboken)뿐이다."""
        allowed_top = set(sys.stdlib_module_names) | {"PySide6", "chanceblog_desktop"} if hasattr(sys, "stdlib_module_names") else None
        if allowed_top is None:
            self.skipTest("표준 라이브러리 목록은 파이썬 3.10 부터")
        found = set()
        for path in SOURCES:
            for node in ast.walk(ast.parse(source_of(path))):
                if isinstance(node, ast.Import):
                    found |= {alias.name.split(".")[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    found.add(node.module.split(".")[0])
        self.assertEqual(sorted(found - allowed_top), [])


if __name__ == "__main__":
    unittest.main()
