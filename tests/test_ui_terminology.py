"""화면 문구 용어 순화 정적 검사(Track A P2-2, 결정 D-1187) — PySide6 없이 돈다.

운영자 요청(3개 앱 사용자 중심 단순화)에 따라 사용자 화면 문자열에서 개발자 용어를 걷어내고 쉬운 말로 바꿨다:
  Seed → 관심 주제, 데이터 Provider → 데이터 연결, API 카드 → 연결 키, Git 로그인 → GitHub 로그인,
  관심도(Trend) → 관심도, 슬롯 → (사용자 화면에 나오지 않음).
내부 열쇠(`seeds_title` 같은 키 이름)·함수 이름·저장 형식·코드 식별자는 그대로 둔다.

지키는 것:
  1) 글자표 `T` 의 모든 문자열 값(채울 자리 `{…}` 를 뺀 글)에 개발자 용어가 남아 있지 않다.
  2) 화면 코드(`ui/**/*.py`, `ui/qt/**/*.py`)의 **사용자에게 보이는 글자 상수**(독스트링·주석이 아닌 문자열 가운데 한글이 든 것)에도 그 말이 없다.
  3) 순화한 대표 용어가 글자표에 실제로 있다(용어표가 다시 되돌아가지 않게 못박는다).
  4) 대문자 상태 코드(PROVIDER_TIMEOUT 같은 꼴)가 글자표에 없다(진단 정보 영역의 고정 영문 낱말 `diag_code`·`diag_when` 은 예외 — 이 표는 고정폭 개발용 영역에만 보인다).
네트워크·파일 쓰기·PySide6 없이 돈다.
"""
import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
UI = SRC / "chanceblog_desktop" / "ui"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from chanceblog_desktop.ui.core.text import T  # noqa: E402

PLACEHOLDER = re.compile(r"\{[^{}]*\}")
# 사용자 화면 글에 남았다면 개발자 용어인 것들 — 소문자·대소문자 구별(한국어 문장 안의 영어 낱말만 잡는다)
BANNED = (
    ("시드(Seed)", re.compile(r"(?<![A-Za-z0-9_])Seed(?![A-Za-z0-9_])")),
    ("제공자(Provider)", re.compile(r"(?<![A-Za-z0-9_])Provider(?![A-Za-z0-9_])")),
    ("OAuth", re.compile(r"(?<![A-Za-z0-9_])OAuth(?![A-Za-z0-9_])")),
    ("슬롯", re.compile(r"슬롯")),
    ("API 카드", re.compile(r"API 카드")),
    ("Git 로그인", re.compile(r"Git 로그인")),
    ("관심도(Trend)", re.compile(r"(?<![A-Za-z0-9_])Trend(?![A-Za-z0-9_])")),
    ("payload", re.compile(r"(?<![A-Za-z0-9_])payload(?![A-Za-z0-9_])", re.IGNORECASE)),
    ("packId", re.compile(r"(?<![A-Za-z0-9_])packId(?![A-Za-z0-9_])")),
    ("probe", re.compile(r"(?<![A-Za-z0-9_])probe(?![A-Za-z0-9_])", re.IGNORECASE)),
)
ENUM_CODE = re.compile(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
# 진단 정보(고정폭 개발용 영역)에만 보이는 영문 낱말 — 화면 본문에 나가지 않는다
DIAG_KEYS = {"diag_code", "diag_when", "diag_purposes", "diag_entries", "diag_keystore", "diag_usage", "diag_ok", "diag_unavailable", "diag_open", "diag_none"}


def shown(value):
    """채울 자리 `{…}` 를 뺀 사용자에게 보이는 글."""
    return PLACEHOLDER.sub("", value)


def banned_in(text):
    return [name for name, pattern in BANNED if pattern.search(text)]


def docstring_positions(tree):
    """모듈·클래스·함수의 첫 문장 독스트링인 문자열 노드의 위치(id) 집합 — 사용자에게 보이는 글자가 아니다."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def user_visible_literals(path):
    """그 파일의 사용자에게 보이는 글자 상수 — 독스트링이 아니고 한글이 들어 있는 문자열·f-string 조각."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    docs = docstring_positions(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            if re.search(r"[\uac00-\ud7a3]", node.value):
                yield node.value
        elif isinstance(node, ast.JoinedStr):
            pieces = "".join(part.value for part in node.values if isinstance(part, ast.Constant) and isinstance(part.value, str))
            if re.search(r"[\uac00-\ud7a3]", pieces):
                yield pieces


class TerminologyTableTest(unittest.TestCase):
    """1) 글자표 T 에 개발자 용어가 없다."""

    def test_no_developer_term_is_left_in_any_screen_text(self):
        problems = []
        for key, value in T.items():
            if not isinstance(value, str):
                continue
            for name in banned_in(shown(value)):
                problems.append((key, name, value[:80]))
        self.assertEqual(problems, [], "화면 문구에 개발자 용어가 남았다 — 쉬운 말로 바꾸고 원래 말은 결정 기록에 적어요")

    def test_no_uppercase_state_code_is_shown_to_the_user(self):
        problems = []
        for key, value in T.items():
            if key in DIAG_KEYS or not isinstance(value, str):
                continue
            found = ENUM_CODE.findall(shown(value))
            if found:
                problems.append((key, found))
        self.assertEqual(problems, [], "대문자 상태 코드는 진단 정보에만 나간다")

    def test_the_plain_word_mapping_is_in_place(self):
        """3) 대표 용어가 쉬운 말로 바뀌어 있다(용어표 반영)."""
        self.assertEqual(T["nav_seed"], "관심 주제 관리")
        self.assertEqual(T["seeds_title"], "관심 주제 관리")
        self.assertEqual(T["settings_adv_seed_title"], "관심 주제 관리")
        self.assertEqual(T["seeds_new"], "새 관심 주제 등록")
        self.assertEqual(T["sf_label_keyword"], "관심 주제 낱말")
        self.assertEqual(T["conn_group_data"], "데이터 연결")
        self.assertEqual(T["apicard_title"], "연결 키")
        self.assertEqual(T["apicard_create"], "새 연결 키 등록")
        self.assertEqual(T["blogwiz_step_key"], "연결 키")
        self.assertIn("GitHub 로그인", T["nokey_note"])
        self.assertIn("GitHub 로그인", T["pg_conn_note_login"])
        self.assertIn("GitHub 로그인", T["pg_fail_push_auth"])
        self.assertIn("관심 주제", T["limit_desc_naver_apihub"])
        self.assertNotIn("Trend", T["cand_make_nokey"])
        self.assertNotIn("(Seed)", T["settings_adv_seed_desc"])
        self.assertNotIn("Trend", T["settings_adv_seed_desc"] + T["cand_sec_trend"])

    def test_the_simplified_guidance_keeps_its_facts(self):
        """4) 줄인 안내 문단이 뜻을 잃지 않았다 — 핵심 낱말이 남아 있다."""
        self.assertIn("지역은 ‘기준 지역’ 관심 주제", T["blogs_sec_topic_desc"])
        self.assertIn("지금 저장만 해요", T["blogs_sec_topic_desc"])
        self.assertIn("GitHub 에 올리기", T["post_sub_open"])
        self.assertIn("올리", T["post_sub_open"])
        self.assertIn("후보 생성이 꺼진 채널", T["seeds_channels_caption"])
        self.assertIn("Windows 자격 증명 관리자", T["conn_keys_note_write"])
        self.assertIn("핵심 기능", T["conn_keys_note_write"])


class ScreenCodeTerminologyTest(unittest.TestCase):
    """2) 화면 코드의 사용자에게 보이는 글자에도 개발자 용어가 없다."""

    def test_no_user_visible_literal_in_the_ui_code_uses_a_developer_term(self):
        problems = []
        files = sorted(UI.rglob("*.py"))
        self.assertGreater(len(files), 40, "화면 코드를 실제로 훑었다")
        for path in files:
            for literal in user_visible_literals(path):
                for name in banned_in(shown(literal)):
                    problems.append((str(path.relative_to(ROOT)), name, literal[:80]))
        self.assertEqual(problems, [], "화면 코드의 보이는 글자에 개발자 용어가 남았다")

    def test_the_check_can_turn_red(self):
        """시험 자체의 시험 — 금지 낱말이 든 글은 실제로 걸린다."""
        for text in ("새 Seed 등록", "데이터 Provider", "API 카드 만들기", "Git 로그인을 마쳐요", "슬롯을 고르세요", "Blogger OAuth를 켜요", "관심도(Trend)"):
            with self.subTest(text=text):
                self.assertNotEqual(banned_in(shown(text)), [], text)
        for text in ("새 관심 주제 등록", "데이터 연결", "새 연결 키 등록", "GitHub 로그인을 마쳐요", "관심도는 아직 연결 전이에요", "네이버 API HUB", "Blogger 로그인"):
            with self.subTest(text=text):
                self.assertEqual(banned_in(shown(text)), [], text)
        self.assertEqual(banned_in(shown("채널 {slot} · {name}")), [], "채울 자리 이름 {slot} 은 화면 글자가 아니다")


if __name__ == "__main__":
    unittest.main()
