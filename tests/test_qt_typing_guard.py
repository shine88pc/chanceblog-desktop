"""Qt 시험이 한글(비 ASCII 글자)을 `QTest.keyClicks` 로 치지 않는다 — 공용 Qt 프로세스를 통째로 죽이는 호출을 소스에서 막는다(PySide6 없이 돈다 — CI 에서도).

이 환경(PySide6, offscreen·윈도)에서 한글을 `QTest.keyClicks`(·`keyClick`)로 넣으면 프로세스가 죽는다(종료 코드 0xC0000409). 같은 프로세스에서 뒤에 도는 시험의 결과가 모두 가려지고, 줄 서 있는 Qt 칸을 함께 쓰는 다른 시험도 같이 사라진다.
저장소가 이미 아는 함정이다(`test_ui_qt_drafts.py`·`test_ui_qt_inputs.py`·`test_ui_qt_blogs.py` 의 주석) — 글 고치기 시험은 칸에 `insertPlainText` 로, 입력 칸 시험은 입력기 확정 이벤트(`type_ime`)로 한글을 넣는다.

지키는 것: `tests/test_ui_qt*.py` 의 모든 `keyClicks`·`keyClick`·`keyPress`·`keyRelease`·`keyEvent`·`sendKeyEvent` 호출의 **글자 리터럴 인자**(문자열 리터럴·f-글의 리터럴 조각·리터럴끼리의 `+`·`*`)가 ASCII 뿐이다.
변수·다른 식 안의 글(`buttons["좋아요"]` 같은 사전 열쇠)·키 상수(`Qt.Key_Escape`)·입력기 호출(`type_ime`)은 건드리지 않는다(거짓 양성 없음). 변수로 한글을 넘기는 호출은 이 시험이 보지 못한다.
"""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
KEY_CALLS = frozenset({"keyClicks", "keyClick", "keyPress", "keyRelease", "keyEvent", "sendKeyEvent"})


def literal_texts(node):
    """호출 인자 식이 **글자 리터럴로만** 이루어졌을 때 그 조각들(문자열 리터럴·f-글의 리터럴 조각·리터럴끼리의 `+`·`*`). 변수·호출·사전 열쇠 같은 다른 식은 빈 목록."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return [part.value for part in node.values if isinstance(part, ast.Constant) and isinstance(part.value, str)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mult)):
        return literal_texts(node.left) + literal_texts(node.right)
    return []


def call_name(func):
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else None


def key_calls(source):
    """소스 안의 키 입력 호출 → [(줄, 호출 이름, 글자 리터럴 조각들)]."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and call_name(node.func) in KEY_CALLS:
            texts = []
            for argument in [*node.args, *(item.value for item in node.keywords)]:
                texts += literal_texts(argument)
            found.append((node.lineno, call_name(node.func), texts))
    return found


def non_ascii_key_calls(source):
    """소스 → [(줄, 호출 이름, 글)] — 키 입력 호출의 글자 리터럴 인자에 비 ASCII 글자가 있는 곳."""
    return [(line, name, text) for line, name, texts in key_calls(source) for text in texts if not text.isascii()]


class QtTypingRulesTest(unittest.TestCase):
    def test_no_qt_test_types_non_ascii_text_with_key_calls(self):
        files = sorted(TESTS.glob("test_ui_qt*.py"))
        self.assertIn("test_ui_qt_flow.py", [path.name for path in files], "훑는 파일에 글 검토 진행 안내의 Qt 시험이 있다")
        self.assertGreaterEqual(len(files), 30, "훑는 파일이 너무 적다 — 찾는 모양이 어긋났다")
        calls, problems = 0, []
        for path in files:
            source = path.read_text(encoding="utf-8")
            calls += len(key_calls(source))
            problems += [f"{path.name}:{line} {name}({text!r})" for line, name, text in non_ascii_key_calls(source)]
        self.assertGreater(calls, 0, "실제 시험 파일에서 키 입력 호출을 하나도 찾지 못했다 — 훑는 방법이 어긋났다")
        self.assertEqual(problems, [], "Qt 시험이 한글을 키 호출로 쳤다 — 이 환경에서 공용 Qt 프로세스가 죽는다. 칸에 `insertPlainText` 를 쓰거나 입력기 확정 이벤트(`type_ime`)로 넣는다")

    def test_the_check_refuses_the_known_bad_shapes_and_leaves_the_good_ones(self):
        bad = {
            "한글 글자 리터럴": 'QTest.keyClicks(card.body_input, " 고쳤어요")',
            "다른 이름으로 가져온 QTest": 'tq.QTest.keyClicks(edit, "한")',
            "f-글의 한글 조각": 'QTest.keyClicks(edit, f"{prefix} 한글")',
            "리터럴끼리 더하기": 'QTest.keyClicks(edit, "ab" + "가")',
            "리터럴 곱하기": 'QTest.keyClicks(edit, "가" * 3)',
            "이름 붙인 인자": 'QTest.keyClicks(edit, sequence="한")',
            "keyClick 의 한 글자": 'QTest.keyClick(edit, "한")',
            "keyPress 의 한 글자": 'QTest.keyPress(edit, "한")',
        }
        for label, source in bad.items():
            with self.subTest(label):
                self.assertTrue(non_ascii_key_calls(source), source)
        good = {
            "ASCII 글자": 'QTest.keyClicks(edit, "abc {x} &nbsp; ")',
            "ASCII 곱하기": 'QTest.keyClicks(edit, "x" * 301)',
            "변수": "QTest.keyClicks(edit, value)",
            "클래스 상수": "QTest.keyClicks(edit, self.TYPED)",
            "첫 인자 안의 사전 열쇠": 'QTest.keyClick(buttons["좋아요"], Qt.Key_Return)',
            "키 상수": "QTest.keyClick(window, Qt.Key_Escape)",
            "입력기 호출": 'type_ime(edit, "한글")',
            "다른 호출의 한글": 'window.show_dialog("제목", "본문", ok="좋아요")',
            "글 안의 호출 모양": "note = \"QTest.keyClicks(edit, '한')\"",
            "주석": '# QTest.keyClicks(edit, "한")',
        }
        for label, source in good.items():
            with self.subTest(label):
                self.assertEqual(non_ascii_key_calls(source), [], source)


if __name__ == "__main__":
    unittest.main()
