"""'구글에서 받은 파일로 채우기' 단추의 PySide6 시험(INPUTS-2 B, 운영자 확인 073 ①, 설계 `docs/UI_INPUTS.md` 2절, 결정 D-1127 ③) — 창을 화면에 띄우지 않고(offscreen) 가짜 파일 고르기·임시 폴더의 가짜 파일만으로 본다.
**PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 파일 읽기·검사·문장은 PySide6 없이 도는 `test_key_file` 이 지킨다). 진짜 윈도 열기 대화상자·진짜 키·네트워크는 쓰지 않는다. 한글은 `setText` 로만 넣는다(`QTest.keyClicks` 로 한글을 치지 않는다).

지키는 것:
  1) 단추는 **Blogger 키 등록 대화상자에만** 있다(다른 용도에는 단추도 안내도 없다). 단추는 이름·접근 이름·36px 이상이고, 안내 한 줄이 '칸만 채우고 저장은 다음을 눌러 확인 화면에서 저장을 눌러야 한다' 를 알린다(첫 화면에는 저장 단추가 없다). 결과 문장은 누르기 전에는 보이지 않는다.
  2) 좋은 파일을 고르면 두 칸이 채워진다 — 클라이언트 시크릿 칸은 마스킹이고 클라이언트 ID 칸은 글자로 보인다. **채우기만 하고 저장하지 않는다**(초안은 입력 단계 그대로·저장 호출 0). 저장은 '다음' → '저장' 을 눌러야 시작되고 통에는 그 두 값이 담긴다.
  3) 고르지 않고 닫으면 아무 일도 없다(칸·문장 그대로). 어떤 실패(JSON 아님·웹 앱용·모양 아님·시크릿 없음·값이 틀림·너무 큼·파일 아님·읽지 못함·고르기 도구 예외·채우기 실패)든 **두 칸은 누르기 전 그대로**이고 정해진 문장 하나만 보인다.
  4) 성공하면 두 칸의 옛 문제 문장이 사라지고 '앱은 그 파일을 지우지 않아요' 안내가 보인다. 고른 파일은 바이트 그대로 남는다.
  5) 대화상자를 닫으면(취소) 두 칸이 비워진다 — 채운 값도 다른 키와 똑같이 다룬다. 값·파일 경로·파일 이름은 두 칸이 보여 주는 글자 밖의 어느 글·툴팁·접근 이름·표준 출력에도 없다 — 두 칸 자신의 툴팁·접근 이름·접근 설명·자리 표시 글·상태줄 글·도움말 글에도 없다.
  6) 파일 고르기는 셸의 한 곳(`shell.key_file_path` → `qt_file_picker`)을 지나고, 키 등록 부품 소스에는 열기 대화상자·파일 열기·경로 도구가 없다. 어떤 필요한 창 크기에서도 단추 줄이 보이고 글자가 잘리지 않는다.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import blogger_support as bs  # noqa: E402
import key_leak_support as kls  # noqa: E402
from chanceblog_desktop.ui.core import blogger_fake, keys_view, post_fake, services, text  # noqa: E402

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QLineEdit, QWidget
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import key_parts
    from chanceblog_desktop.ui.qt import shell as shell_module

T = text.T
ID = bs.CLIENT_ID
SECRET = "GOCSPX-" + "CANARY_" + "KF_" + kls.make_key("a", 20)                    # 조립한 가짜 시크릿 — 소스의 낱말·문장과 겹치지 않는다
PROBES = kls.needles(SECRET)
SIZES = ((1366, 768), (1093, 614), (910, 512), (1280, 720), (900, 560))
SRC = ROOT / "src" / "chanceblog_desktop"


def google_file(**changes):
    inner = {"client_id": ID, "project_id": "canary-project", "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token", "client_secret": SECRET, "redirect_uris": ["http://localhost"]}
    inner.update(changes)
    return {"installed": inner}


class Picker:
    """가짜 파일 고르기 — 부른 횟수와 받은 제목·필터를 적고 정해 둔 글(경로·빈 글)을 돌려준다. 예외를 정해 두면 그 예외를 낸다. 진짜 윈도 대화상자는 없다."""

    def __init__(self, result=""):
        self.result, self.calls = result, []

    def __call__(self, parent, title, filter_text):
        self.calls.append((title, filter_text))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def blogger_info():
    spec = services.FieldInfo("client_id", "클라이언트 ID", 20, False), services.FieldInfo("client_secret", "클라이언트 시크릿", 8)         # 진짜 서비스 표처럼 클라이언트 ID 는 비밀이 아닌 칸(글자로 보인다)
    return services.PurposeInfo("blogger", "Blogger", True, True, 2, "never", False, "not_connected", (), None, False, (services.ProviderInfo("", "Google", 2, False),), spec, False, "", ("영문", "한글"))


def naver_info():
    spec = services.FieldInfo("client_id", "클라이언트 ID", 8), services.FieldInfo("client_secret", "클라이언트 시크릿", 8)
    return services.PurposeInfo("naver_apihub", "네이버", True, True, 2, "never", False, "not_connected", (), None, False, (services.ProviderInfo("naver", "Naver", 2, False),), spec, False, "")


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = ui_offscreen.install_system_fonts()
        cls.app = qapp.make_app()

    def setUp(self):
        self.errors = []
        self._hook = sys.excepthook
        sys.excepthook = lambda kind, value, trace: self.errors.append(f"{kind.__name__}: {value}")
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name)
        self.count = 0

    def tearDown(self):
        sys.excepthook = self._hook
        self.assertEqual(self.errors, [], "화면 슬롯 안에서 예외가 났다")

    def settle(self, times=6):
        ui_offscreen.settle(self.app, times)

    def write(self, data):
        self.count += 1
        path = self.root / f"google{self.count}.json"
        path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode("utf-8"))
        return path

    def open(self, picker, info=None, size=(1366, 768)):
        window = shell_module.AppShell(services.FakeHomeProvider(), posts=post_fake.FakePostsProvider("empty"), blogger=blogger_fake.FakeBloggerProvider(), file_picker=picker, autoload=False)
        window.resize(*size)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        draft = keys_view.RegisterDraft(info or blogger_info())
        form = window.show_key_dialog(draft)
        self.settle()
        return window, draft, form

    def labels(self, root):
        found = [label.plain_text() for label in root.findChildren(UI.Label)]
        found += [item.text() for item in root.findChildren(QLabel) if not isinstance(item, UI.Label) and item.text()]
        return found

    def texts_outside(self, window, text_only_skip=()):
        """창 안의 모든 글(글자·툴팁·접근 이름·접근 설명·상태줄 글·도움말 글, 입력 칸은 자리 표시 글까지) — 입력 칸 자신(`text_only_skip`)은 **보이는 글자만** 뺀다. 그 칸들의 툴팁·접근 이름·접근 설명·자리 표시 글·상태줄 글·도움말 글은 센다(값이 칸의 속성으로 새는 길도 막는다 — 칸을 통째로 건너뛰면 그 길이 열려 있다)."""
        found = []
        for widget in window.findChildren(QWidget):
            found += [widget.accessibleName(), widget.accessibleDescription(), widget.toolTip(), widget.statusTip(), widget.whatsThis()]
            if isinstance(widget, QLineEdit):
                found.append(widget.placeholderText())
            if any(widget is item for item in text_only_skip):
                continue
            if hasattr(widget, "text") and callable(widget.text):
                try:
                    found.append(widget.text())
                except TypeError:
                    pass
            if isinstance(widget, UI.Label):
                found.append(widget.plain_text())
        return [item for item in found if isinstance(item, str) and item]


class ButtonPresenceTest(Base):
    def test_the_blogger_dialog_has_the_button_the_hint_and_no_result_sentence_yet(self):
        picker = Picker()
        window, draft, form = self.open(picker)
        button = form.file_button
        self.assertIsNotNone(button)
        self.assertEqual((button.text(), button.accessibleName()), (T["keyfile_pick"], T["keyfile_pick_a11y"]))
        self.assertGreaterEqual(button.height(), 36)
        shown = self.labels(form)
        self.assertIn(T["keyfile_hint"], shown)
        self.assertFalse(form.file_note.isVisibleTo(form))
        self.assertFalse(form.file_stays.isVisibleTo(form))
        self.assertEqual(picker.calls, [], "단추를 누르기 전에는 파일 고르기를 부르지 않는다")
        self.assertIn("저장", T["keyfile_hint"])
        self.assertEqual(draft.step, "input")
        self.assertTrue(form.next_button.isVisibleTo(form), "단추와 안내가 사는 첫 화면에는 '다음' 이 있다")
        self.assertFalse(form.save_button.isVisibleTo(form), "'저장' 은 첫 화면에 없다 — 확인 화면에 있다")
        self.assertIn(f"‘{T['keys_reg_next']}’ 을 눌러 확인 화면에서 ‘{T['keys_reg_save']}’ 을 눌러야 해요", T["keyfile_hint"], "그래서 안내는 '다음' → 확인 화면의 '저장' 을 말한다")

    def test_other_purposes_have_neither_the_button_nor_the_hint(self):
        window = self.open(Picker())[0]
        for label, info in (("ai", services.PurposeInfo("ai_assist", "AI 보조", True, True, 3, "limited", False, "not_connected", (), None, False, (services.ProviderInfo("gemini", "Gemini", 3, False),), (services.FieldInfo("key", "API 키", 16),), False, "")),
                            ("naver", naver_info())):
            with self.subTest(label):
                other = key_parts.KeyDialog(keys_view.RegisterDraft(info), window)
                self.assertIsNone(other.file_button)
                self.assertNotIn(T["keyfile_hint"], self.labels(other))
                self.assertNotIn(T["keyfile_pick"], [item.text() for item in other.findChildren(QAbstractButton)])


class FillTest(Base):
    def click(self, form):
        form.file_button.click()
        self.settle(3)

    def test_a_good_file_fills_both_fields_masks_the_secret_and_saves_nothing(self):
        path = self.write(google_file())
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        picker = Picker(str(path))
        window, draft, form = self.open(picker)
        with mock.patch.object(window, "key_add") as add:
            self.click(form)
        self.assertEqual(picker.calls, [(T["keyfile_dialog_title"], T["keyfile_dialog_filter"])])
        self.assertEqual((form.secret_edits["client_id"].text(), form.secret_edits["client_secret"].text()), (ID, SECRET))
        self.assertEqual(form.secret_edits["client_secret"].echoMode(), QLineEdit.Password)
        self.assertEqual(form.secret_edits["client_id"].echoMode(), QLineEdit.Normal)
        self.assertEqual(form.file_note.plain_text(), T["keyfile_filled"])
        self.assertTrue(form.file_note.isVisibleTo(form) and form.file_stays.isVisibleTo(form))
        self.assertEqual(form.file_stays.plain_text(), T["keyfile_stays"])
        add.assert_not_called()
        self.assertEqual((draft.step, draft.submitted), ("input", False))
        self.assertTrue(window.dialog.is_open)
        self.assertFalse(window.state.keys.busy)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before, "고른 파일은 바이트 그대로다")

    def test_saving_starts_only_when_the_operator_presses_next_then_save_and_the_box_carries_the_two_values(self):
        picker = Picker(str(self.write(google_file())))
        window, draft, form = self.open(picker)
        taken = []
        with mock.patch.object(window, "key_add", side_effect=lambda draft_, box: taken.append(dict(box._fields))) as add:
            self.click(form)
            add.assert_not_called()
            self.assertTrue(form.go_next())
            self.assertEqual(draft.step, "confirm")
            add.assert_not_called()
            self.assertTrue(form.save())
        self.assertEqual(taken, [{"client_id": ID, "client_secret": SECRET}])
        self.assertTrue(draft.submitted)
        self.assertEqual({name: edit.text() for name, edit in form.secret_edits.items()}, {"client_id": "", "client_secret": ""}, "저장하면 칸은 비워진다")

    def test_closing_without_choosing_changes_nothing(self):
        for empty in ("", None):
            with self.subTest(empty):
                picker = Picker(empty)
                window, draft, form = self.open(picker)
                form.secret_edits["client_id"].setText("typed-id")
                form.secret_edits["client_secret"].setText("typed-secret")
                self.click(form)
                self.assertEqual(len(picker.calls), 1)
                self.assertEqual((form.secret_edits["client_id"].text(), form.secret_edits["client_secret"].text()), ("typed-id", "typed-secret"))
                self.assertFalse(form.file_note.isVisibleTo(form) or form.file_stays.isVisibleTo(form))

    def test_every_failure_leaves_both_fields_as_they_were_and_shows_exactly_its_fixed_sentence(self):
        folder = self.root / "folder"
        folder.mkdir()
        cases = {
            "not_json": self.write(b"{not json"),
            "web_app": self.write({"web": {"client_id": ID, "client_secret": SECRET}}),
            "wrong_shape": self.write({"installed": {"nothing": 1}}),
            "no_secret": self.write({"installed": {"client_id": ID}}),
            "bad_value": self.write(google_file(client_id="short")),
            "too_big": self.write(b" " * (64 * 1024 + 1)),
            "not_file": folder,
            "unreadable": self.root / "missing.json",
        }
        for kind, path in cases.items():
            with self.subTest(kind):
                window, draft, form = self.open(Picker(str(path)))
                form.secret_edits["client_id"].setText("typed-id")
                form.secret_edits["client_secret"].setText("typed-secret")
                self.click(form)
                self.assertEqual((form.secret_edits["client_id"].text(), form.secret_edits["client_secret"].text()), ("typed-id", "typed-secret"))
                self.assertEqual(form.file_note.plain_text(), T["keyfile_" + kind])
                self.assertTrue(form.file_note.isVisibleTo(form))
                self.assertFalse(form.file_stays.isVisibleTo(form), "채우지 못했으면 '파일을 지우지 않아요' 안내는 없다")

    def test_a_picker_that_raises_is_the_unreadable_sentence_and_a_fill_that_cannot_happen_is_the_fill_failed_sentence(self):
        window, draft, form = self.open(Picker(RuntimeError("dialog crashed")))
        self.click(form)
        self.assertEqual(form.file_note.plain_text(), T["keyfile_unreadable"])
        window, draft, form = self.open(Picker(str(self.write(google_file()))))
        form.secret_edits["client_id"].setText("typed-id")
        del form.secret_edits["client_secret"]                                       # 칸이 하나 없으면 아무것도 넣기 전에 실패한다 — 둘 다 넣거나 아무것도 안 넣는다
        self.click(form)
        self.assertEqual(form.file_note.plain_text(), T["keyfile_fill_failed"])
        self.assertEqual(form.secret_edits["client_id"].text(), "typed-id")

    def test_a_success_clears_the_old_problem_sentences_of_the_two_fields(self):
        window, draft, form = self.open(Picker(str(self.write(google_file()))))
        self.assertFalse(form.go_next(), "빈 칸은 다음으로 못 간다")
        self.assertTrue(form.errors["client_id"].isVisibleTo(form) and form.errors["client_secret"].isVisibleTo(form))
        self.click(form)
        self.assertFalse(form.errors["client_id"].isVisibleTo(form) or form.errors["client_secret"].isVisibleTo(form))
        self.assertEqual({name for name in draft.problems if name in ("client_id", "client_secret")}, set())
        self.assertTrue(form.go_next(), "채운 칸은 다음 단계로 간다")

    def test_a_failure_after_a_success_replaces_the_sentence_and_hides_the_keep_notice(self):
        picker = Picker(str(self.write(google_file())))
        window, draft, form = self.open(picker)
        self.click(form)
        self.assertTrue(form.file_stays.isVisibleTo(form))
        picker.result = str(self.write(b"{bad"))
        self.click(form)
        self.assertEqual(form.file_note.plain_text(), T["keyfile_not_json"])
        self.assertFalse(form.file_stays.isVisibleTo(form))
        self.assertEqual((form.secret_edits["client_id"].text(), form.secret_edits["client_secret"].text()), (ID, SECRET), "실패는 앞서 채운 값을 건드리지 않는다")


class CloseAndLeakTest(Base):
    def test_cancelling_the_dialog_after_a_fill_empties_both_fields(self):
        window, draft, form = self.open(Picker(str(self.write(google_file()))))
        form.file_button.click()
        self.settle(3)
        self.assertEqual(form.secret_edits["client_secret"].text(), SECRET)
        window.key_cancel()
        self.assertFalse(window.dialog.is_open)
        self.assertEqual({name: edit.text() for name, edit in form.secret_edits.items()}, {"client_id": "", "client_secret": ""})

    def test_no_value_path_or_file_name_is_in_any_text_outside_the_two_boxes_or_in_the_output(self):
        path = self.write(google_file())
        window, draft, form = self.open(Picker(str(path)))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            form.file_button.click()
            self.settle(3)
        scanned = window.findChildren(QWidget)
        self.assertTrue(all(any(widget is edit for widget in scanned) for edit in form.secret_edits.values()), "훑는 창 안에 두 칸이 들어 있다(훑기가 칸을 놓치지 않는다)")
        everywhere = self.texts_outside(window, list(form.secret_edits.values()))
        needles = [SECRET, ID, str(path), path.name, str(self.root), *PROBES]
        for needle in needles:
            hits = [item for item in everywhere if needle in item]
            self.assertEqual(hits, [], needle[:8])
        for name, edit in form.secret_edits.items():
            properties = [edit.toolTip(), edit.accessibleName(), edit.accessibleDescription(), edit.placeholderText(), edit.statusTip(), edit.whatsThis()]
            for needle in needles:
                self.assertEqual([item for item in properties if needle in item], [], f"{name} 칸의 글자 아닌 속성에도 값·경로가 없다: {needle[:8]}")
        self.assertEqual(kls.widget_hits(window, needles, typing_into=list(form.secret_edits.values())), [], "객체 이름·창 제목·동적 속성 값·콤보 항목까지 훑어도 값·경로가 없다(두 칸은 보이는 글자만 뺀다)")
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))
        self.assertEqual(QApplication.clipboard().text().count(SECRET), 0, "채우기는 클립보드를 쓰지 않는다")


class PlacementTest(Base):
    def test_the_button_row_stays_visible_and_nothing_is_clipped_at_every_size_even_with_the_result_sentences(self):
        for size in SIZES:
            with self.subTest(size=size):
                window, draft, form = self.open(Picker(str(self.write(google_file()))), size=size)
                form.file_button.click()
                self.settle(6)
                dialog = window.dialog
                self.assertTrue(window.rect().contains(dialog.geometry()), (size, dialog.geometry(), window.rect()))
                for button in (form.cancel_button, form.next_button):
                    self.assertTrue(button.isVisible() and window.rect().contains(button.mapTo(window, button.rect().bottomRight())), (size, button.text()))
                self.assertEqual(ui_offscreen.find_clipping(dialog), [], size)
                self.assertFalse(form.scroll.horizontalScrollBar().isVisible(), size)


class SourceRulesTest(unittest.TestCase):
    def test_the_key_dialog_source_has_no_open_dialog_no_file_opening_and_no_path_tools(self):
        source = (SRC / "ui" / "qt" / "key_parts.py").read_text(encoding="utf-8")
        for needle in ("QFileDialog", "open(", "pathlib", "import os", "import json", "os.path", "subprocess"):
            self.assertNotIn(needle, source, needle)

    def test_the_shell_reaches_the_chooser_through_one_method_that_only_passes_the_two_fixed_texts(self):
        source = (SRC / "ui" / "qt" / "shell.py").read_text(encoding="utf-8")
        body = re.search(r"    def key_file_path\(self\):.*?(?=\n    def )", source, re.S)
        self.assertIsNotNone(body)
        calls = re.findall(r"self\._file_picker\((.*?)\)\s*$", body.group(0), re.M)
        self.assertEqual(calls, ['self, T["keyfile_dialog_title"], T["keyfile_dialog_filter"]'])
        self.assertEqual(source.count("key_file_path"), 1, "이 이름의 메서드 정의 하나뿐이다(부르는 쪽은 키 등록 부품이다)")


if __name__ == "__main__":
    unittest.main()
