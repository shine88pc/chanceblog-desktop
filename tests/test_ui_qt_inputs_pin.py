"""입력 칸 정리(INPUTS-1)의 '글 받는 부품 고정' Qt 시험 — 창을 화면에 띄우지 않고(offscreen) 실제 화면의 글 받는 부품(한 줄 입력·비밀 입력·여러 줄 입력·제목 입력·붙여 넣기 상자 …)을 화면 상태마다 세어
`docs/UI_INPUTS.md` 3-2 표와 맞춘다. **PySide6 가 없으면 통째로 건너뛴다**(CI 에는 PySide6 가 없다 — 소스를 훑는 쪽은 `test_ui_inputs_pin`). 사용자의 클립보드·보관소·데이터 폴더는 건드리지 않는다(가짜 공급자·임시 폴더).

운영자 원칙: 글을 받는 칸은 결정표에 있는 것만 있어야 한다. 표에 없는 칸이 화면에 생기거나, 보여야 할 칸이 사라지거나, 접어 둔 칸이 처음부터 펼쳐지면 이 시험이 빨개진다.

지키는 것:
  1) 화면 상태마다(주제 후보·초안 작성·사진 정리·Seed 관리·새 Seed·블로그 관리의 새 블로그 셋·설정의 키 등록과 별칭 바꾸기·문체 참고값·참고 글 보관함·글 검토의 글 고치기 카드와 Pages 검토 값·글 가져오기·발행 주소 기록·Blogger 초안 카드) 글 받는 부품의 종류·이름(포커스 열쇠)·처음 보임('보임'·'접힘')이 표와 같다.
     검색광고의 '키 등록' 창은 열 수 있는 때가 없어(키가 있어야 보이는 용도이고 키는 하나만 둔다) 표에는 부품 없음 자리로 있고, 열 수 없다는 사실을 따로 못박는다.
  2) 표의 상태 이름은 이 시험이 만드는 상태와 같다(표에만 있거나 시험에만 있는 상태는 없다).
  3) 설정 화면의 상태는 스위치가 모두 꺼진 세계(기본)와 켜기 묶음 여섯이 켜진 세계에서 같은 표를 따른다(Blogger 키 입력만 연 빌드와 모두 연 빌드).
"""
import contextlib
import importlib.util
import re
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import capability_support  # noqa: E402
import key_leak_support as leak  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.ui import keys_adapter  # noqa: E402
from chanceblog_desktop.ui.core import blogger_fake, blogs, post_fake, services  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402
from test_ui_inputs_pin import doc_tables, labelled_pieces, section  # noqa: E402,I001
from test_ui_inputs_settings import searchad_box  # noqa: E402,I001
from test_ui_keys_adapter import box_of  # noqa: E402,I001
from test_ui_nav_core import OPEN_WORLD, world  # noqa: E402,I001

HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    sys.path.insert(0, str(ROOT / "scripts"))
    import ui_offscreen
    ui_offscreen.prepare_environment()
    from PySide6.QtWidgets import QAbstractButton, QApplication, QLineEdit, QPlainTextEdit, QTextEdit, QWidget
    from test_ui_qt_blogger import EN as BLOGGER_EN  # noqa: E402,I001
    from test_ui_qt_blogger import Base as BloggerBase  # noqa: E402,I001
    from test_ui_qt_blogs import Base as BlogsBase  # noqa: E402,I001
    from test_ui_qt_keys import Base as KeysBase  # noqa: E402,I001
    from test_ui_qt_photo import PhotoBase, fake_path  # noqa: E402,I001
    from test_ui_qt_posts import Base as PostsBase  # noqa: E402,I001
    from test_ui_qt_posts_1b import A as NAVER_A  # noqa: E402,I001
    from test_ui_qt_posts_1b import Base as PackageBase  # noqa: E402,I001
    from test_ui_qt_posts_1b import copied, ready  # noqa: E402,I001
    from test_ui_qt_posts_edit import Base as PostEditBase  # noqa: E402,I001
    from test_ui_qt_references import Base as RefsBase  # noqa: E402,I001
    from test_ui_qt_seeds import Base as SeedBase  # noqa: E402,I001
else:
    BloggerBase = BlogsBase = KeysBase = PackageBase = PhotoBase = PostEditBase = PostsBase = RefsBase = SeedBase = unittest.TestCase

SHOWN, FOLDED = "보임", "접힘"


def part_of(widget):
    """화면에서 알아볼 수 있는 부품 낱말 — 보통 한 줄·가린 한 줄·만든 종류의 이름, 읽기 전용이면 '·읽기 전용' 이 붙는다. 글을 받는 부품이 아니면 None."""
    if isinstance(widget, (QPlainTextEdit, QTextEdit)):
        part = type(widget).__name__
    elif isinstance(widget, QLineEdit):
        part = type(widget).__name__ if type(widget) is not QLineEdit else ("비밀 한 줄" if widget.echoMode() == QLineEdit.Password else "한 줄")
    else:
        return None
    return part + ("·읽기 전용" if widget.isReadOnly() else "")


def inventory(root, window):
    """`root` 안의 글 받는 부품 → [(부품, 이름, 처음 보임)] — 이름은 포커스 열쇠(없으면 `부품#순번`), 처음 보임은 창 안에서 숨겨져 있지 않은가."""
    found, counter = [], Counter()
    for widget in root.findChildren(QWidget):
        part = part_of(widget)
        if part is None:
            continue
        counter[part] += 1
        name = str(widget.property("focus_key") or "") or f"{part}#{counter[part]}"
        found.append((part, name, SHOWN if widget.isVisibleTo(window) else FOLDED))
    return found


def expected_rows(scenario):
    return [(cells[1], cells[2], cells[3]) for cells in section(doc_tables(), "3-2.") if cells[0] == scenario and cells[3] != "없음"]


def scenarios_in_doc():
    return {cells[0] for cells in section(doc_tables(), "3-2.")}


class PinCheck:
    """화면 상태 하나의 글 받는 부품을 표와 맞추는 도구 — 시험 도구 아니라 시험이 섞어 쓴다."""
    recorder = None                                                          # 표를 처음 만들 때 쓰는 기록 주머니(시험이 아니라 사람이 한 번 돌려 본다) — 시험은 늘 None 이다

    def pin(self, scenario, root, window):
        found = inventory(root, window)
        if PinCheck.recorder is not None:
            PinCheck.recorder.append((scenario, found))
            return
        self.assertEqual(sorted(found), sorted(expected_rows(scenario)), f"'{scenario}' 의 글 받는 부품이 3-2 표와 다르다 — 칸을 더하거나 뺐다면 결정표(1절)와 표를 먼저 고쳐요")


# ---- 주제 후보 · 초안 작성 · 사진 정리 ---------------------------------------------------------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class DraftScreensPinTest(PinCheck, PhotoBase):
    def test_topics(self):
        window = self.make()
        self.pin("주제 후보", window.screen_widget, window)

    def test_topics_with_the_direct_topic_prep_card(self):
        """관심 주제가 없어 준비 안내 카드가 뜬 때만 직접 주제 입력 칸 하나가 더 보인다(결정 D-1210)."""
        from chanceblog_desktop.ui.core import candidates as cd
        from chanceblog_desktop.ui.qt import shell as shell_module
        window = shell_module.AppShell(services.FakeHomeProvider(), candidates=cd.FakeCandidatesProvider("lacking"), autoload=False, clipboard=lambda value: True)
        window.resize(1366, 768)
        window.show()
        self.addCleanup(window.close)
        self.settle()
        window.go("topics")
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        window.cand_make()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.candidates.preview is not None and not window.state.candidates.busy, 10))
        self.settle()
        self.pin("주제 후보 › 준비 안내(관심 주제 없음)", window.screen_widget, window)

    def test_draft_with_the_how_to_make_panel_folded(self):
        window = self.drafted()
        self.pin("초안 작성", window.screen_widget, window)

    def test_draft_with_the_how_to_make_panel_open(self):
        window = self.drafted()
        self.ui(window).options_toggle.click()
        self.settle(3)
        self.pin("초안 작성 › 만드는 방법 펼침", window.screen_widget, window)

    def test_draft_with_the_assist_card_on(self):
        """AI-1c(결정 D-1130) — `AI 자동 보완` 을 켜면 프롬프트 칸 하나가 생긴다(보임). 보완 방식 고르기 상자는 글을 받지 않아 세지 않는다(표에는 부품 없음 자리). 켜기 전에는 `초안 작성` 의 표 그대로다."""
        window = self.drafted()
        window.assist_set_on(True)
        self.settle(4)
        self.pin("초안 작성 › AI 자동 보완 켬", window.screen_widget, window)

    def test_draft_with_the_assist_card_in_the_copy_step(self):
        """복사 단계가 열리면 붙여 넣기 칸이 하나 더 생긴다(보임). 요청서를 만드는 것은 `보완하기` 를 눌렀을 때뿐이다."""
        window = self.drafted()
        window.assist_set_on(True)
        self.settle(4)
        window.assist_run()
        self.assertTrue(ui_offscreen.wait_until(self.app, lambda: window.state.assist.phase == "copy", 10))
        self.settle(4)
        self.pin("초안 작성 › AI 자동 보완 켬 › 복사 단계", window.screen_widget, window)

    def test_reference_links_dialog(self):
        """고정 레퍼런스 관리(D-1191) — 초안 화면 '만드는 방법' 칸의 `고정 레퍼런스 관리` 단추가 여는 대화상자의 별칭·주소 칸 둘."""
        window = self.drafted()
        self.ui(window).options_toggle.click()
        self.settle(3)
        self.ui(window).ref_manage.click()
        self.settle(10)
        self.pin("고정 레퍼런스 관리", window.ref_links_form, window)

    def test_photo_sheet_with_one_photo(self):
        window, form = self.sheet()
        self.add_photos(form, fake_path(1))
        self.pin("사진 정리(사진 한 장)", form, window)


# ---- Seed 관리 -------------------------------------------------------------------------------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class SeedScreensPinTest(PinCheck, SeedBase):
    def test_seed_screen(self):
        window = self.make()
        self.pin("Seed 관리", window.screen_widget, window)

    def test_new_seed_drawer(self):
        window = self.make()
        window.seed_open_new()
        self.settle(8)
        self.pin("Seed 관리 › 새 Seed 등록", window.drawer, window)

    def test_existing_seed_drawer(self):
        window = self.make()
        seed_id = next(iter(self.ui(window).list.rows))
        self.open_row(window, seed_id)
        self.pin("Seed 관리 › Seed 고치기", window.drawer, window)


# ---- 블로그 관리 ----------------------------------------------------------------------------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class BlogScreensPinTest(PinCheck, BlogsBase):
    def test_new_naver_blog(self):
        window = self.make(blogs.FakeBlogsProvider("empty"))
        self.add_blog(window, "naver")
        self.pin("블로그 관리 › 새 블로그(네이버)", window.screen_widget, window)

    def test_new_blogger_blog(self):
        window = self.make(blogs.FakeBlogsProvider("empty"))
        self.add_blog(window, "blogger")
        self.pin("블로그 관리 › 새 블로그(Blogger)", window.screen_widget, window)

    def test_new_github_pages_blog(self):
        window = self.make(blogs.FakeBlogsProvider("empty"))
        self.add_blog(window, "github")
        self.pin("블로그 관리 › 새 블로그(GitHub Pages)", window.screen_widget, window)

    def _wizard_to(self, window, step):
        ui_offscreen.wait_until(self.app, lambda: window.blog_wizard_open
                                and window.screen_widget.blogs_ui.wizard_panel is not None
                                and window.screen_widget.blogs_ui.wizard_panel.view["current"] == step
                                and not window.screen_widget.blogs_ui.wizard_panel.view["working"], 10)
        self.settle()
        return window.screen_widget.blogs_ui.wizard_panel

    def test_blog_wizard_address_step(self):
        window = self.make()
        window.blog_wizard_open_flow()
        panel = self._wizard_to(window, "kind")
        panel.action_buttons["blogwiz:act:choose_kind:github"].click()
        self._wizard_to(window, "address")
        self.pin("블로그 관리 › 블로그 추가 단계(주소)", window.screen_widget, window)

    def test_blog_wizard_fill_step(self):
        window = self.make()
        window.state.blog_wizard_provider.keys.add("blogger_en")               # 고를 수 있는 API 카드가 있는 모습
        window.blog_wizard_open_flow()
        panel = self._wizard_to(window, "kind")
        panel.action_buttons["blogwiz:act:choose_kind:blogger"].click()
        panel = self._wizard_to(window, "key")
        panel.action_buttons["blogwiz:act:choose_key_card:blogger_en"].click()
        panel = self._wizard_to(window, "login")
        panel.action_buttons["blogwiz:act:login"].click()
        panel = self._wizard_to(window, "address")
        panel.fields["address"].setText("https://example-one.blogspot.com/")
        panel.action_buttons["blogwiz:act:submit_address"].click()
        self._wizard_to(window, "fill")
        self.pin("블로그 관리 › 블로그 추가 단계(채움)", window.screen_widget, window)


# ---- 설정 ------------------------------------------------------------------------------------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class SettingsPinTest(PinCheck, KeysBase):
    def setUp(self):
        super().setUp()
        capability_support.blogger_input_on()                                # 열린 빌드(Blogger 키 입력이 있는 판) — 시험 안에서만 연다
        self.addCleanup(capability_support.blogger_input_off)

    def make_real(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name, clock=ss.Clock())
        provider = keys_adapter.ServiceKeysProvider(None, context_factory=lambda data_dir=None: self.ctx)
        return provider, self.make(provider)

    def entry(self, provider, purpose, name, key):
        provider.add_key(purpose, services._PROVIDER_TABLE[purpose][0][0], name, box_of(purpose, key), False, lambda *_: None, lambda: False)

    def test_settings_screen(self):
        provider, window = self.make_real()
        self.pin("설정", window.screen_widget, window)

    def test_register_dialogs(self):
        for purpose, scenario in (("ai_assist", "설정 › 키 등록(AI 보조)"), ("image_provider", "설정 › 키 등록(이미지 공급자)"), ("naver_apihub", "설정 › 키 등록(NAVER API HUB)"), ("blogger", "설정 › 키 등록(Blogger)")):
            with self.subTest(scenario=scenario):
                provider, window = self.make_real()
                form = self.open_register(window, purpose)
                self.pin(scenario, form, window)
                self.click(form.cancel_button)

    def find_register(self, window, purpose):
        return next((widget for widget in window.screen_widget.findChildren(QAbstractButton) if widget.property("focus_key") == f"key-register:{purpose}"), None)

    def test_the_ad_service_has_no_register_dialog_to_open(self):
        """검색광고는 필요할 때만 보이는 용도(키가 있어야 카드가 보인다)이고 키는 하나만 둘 수 있다 — 그래서 '키 등록' 창이 열리는 때가 없다(표 3-2 에는 부품 없음 자리). 이 시험이 그 사실을 못박는다:
        열 수 있게 되면 이 시험이 빨개지고, 그때 창의 칸(별칭·고객 ID·액세스 라이선스·비밀 키)을 표에 더한다."""
        provider, window = self.make_real()
        self.assertIsNone(self.find_register(window, "naver_searchad"), "키가 없으면 카드도 '키 등록' 단추도 없다")
        provider.add_key("naver_searchad", services._PROVIDER_TABLE["naver_searchad"][0][0], "광고", searchad_box(), False, lambda *_: None, lambda: False)         # 명령줄이 하는 것처럼 키를 하나 넣는다(세 칸이 각각 서비스가 받는 모양 — 고객 ID 는 짧은 숫자)
        window.reload_connections()
        self.wait_write(window)
        self.open_all(window)                                                              # 이 키는 아직 앱이 쓰지 않아 '준비 중' 접힌 구역 안에 있다 — 사용자처럼 펼쳐 본다
        button = self.find_register(window, "naver_searchad")
        self.assertIsNotNone(button, "키가 하나 있으면 준비 중 구역에 단추가 보인다")
        self.assertFalse(button.isEnabled(), "하나만 둘 수 있어서 단추는 꺼져 있다")
        self.assertEqual(button.accessibleDescription(), T["keys_full_one"].format(service="네이버 검색광고 API", n=1), "꺼진 까닭을 읽어 준다")
        window.key_register("naver_searchad")                                              # 단추 말고 부르는 길도 닫혀 있다
        self.settle(3)
        self.assertFalse(window.dialog.is_open)

    def test_rename_dialogs(self):
        for purpose, scenario in (("ai_assist", "설정 › 별칭 바꾸기(AI 보조)"), ("blogger", "설정 › 별칭 바꾸기(Blogger)")):
            with self.subTest(scenario=scenario):
                provider, window = self.make_real()
                self.entry(provider, purpose, "영문" if purpose == "blogger" else "기본", leak.make_key("a"))
                window.reload_connections()
                self.wait_write(window)
                self.click(self.rows(window, purpose)[0].buttons["rename"])
                self.pin(scenario, window.key_rename_form, window)
                self.click(window.key_rename_form.cancel_button)


# ---- 문체 참고값 · 참고 글 보관함 ---------------------------------------------------------------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ReferencePinTest(PinCheck, RefsBase):
    def test_style_dialog_and_the_vault(self):
        window = self.make()
        window.style_open()
        self.settle()
        self.pin("설정 › 내 글 문체 참고값", window.style_form, window)
        window.style_form.refs_button.click()
        self.settle(10)
        self.pin("설정 › 참고 글 보관함", window.references_form, window)


# ---- 글 검토 › 글 고치기(POSTEDIT 가 만든 편집 카드 — 결정 T58·T59) -------------------------------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class PostEditPinTest(PinCheck, PostEditBase):
    """글 상세 안의 편집 카드는 글 고치기를 시작한 뒤에야 그려진다(읽는 중에는 자리 표시와 `취소` 뿐이라 글 받는 부품이 없다). 카드의 글 받는 부품은 제목 칸과 본문 칸 둘이고, 표(3-2·결정표 1-5)가 말한 사실을 실제 카드로 확인한다."""

    def test_the_edit_card_has_the_title_box_and_the_body_box_and_nothing_else_that_takes_text(self):
        window, _provider, _project_id = self.with_post()
        self.start_edit(window)
        self.pin("글 검토 › 글 고치기", window.screen_widget, window)

    def test_the_title_box_stops_at_the_limit_the_decision_row_names_and_the_body_box_is_a_plain_text_box_that_tab_moves_on_from(self):
        sentence = next(piece for number, piece in labelled_pieces(doc_tables()) if number == "T58")
        window, _provider, _project_id = self.with_post()
        card = self.start_edit(window)
        self.assertEqual(card.title_input.maxLength(), int(re.match(r"(\d+)자까지", sentence).group(1)), "T58 의 문장이 말한 한도가 칸이 실제로 받는 글자 수와 다르다")
        self.assertIsInstance(card.body_input, QPlainTextEdit)
        self.assertTrue(card.body_input.tabChangesFocus(), "T59 의 이유가 말한 대로 Tab 은 글자가 아니라 다음 칸으로 간다")


# ---- 글 검토 › Pages 검토 값 · 글 가져오기 · 발행 주소 기록 · Blogger 라벨(T18–T25 — UXREG-D1-4) ---------------------------------------------------------
@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class PostReviewPinTest(PinCheck, PostsBase):
    """Pages 검토 값 대화의 칸 넷(분야·대표 이미지·태그는 보임, 한 줄 설명은 `고급` 접힘이라 처음에는 접힘)과 글 가져오기 대화의 칸 둘을 실제 대화로 센다."""

    def open_pages(self, window):
        self.buttons(window.screen_widget)[T["post_review_start"]].click()
        self.settle()
        form = window.post_pages_form
        self.assertIsNotNone(form)
        return form

    def test_the_pages_dialog_has_three_shown_fields_and_the_description_folded(self):
        window, _provider, _project_id = self.with_post()
        form = self.open_pages(window)
        self.pin("글 검토 › Pages 검토 값", form, window)
        description = form.inputs["description"]
        self.assertFalse(description.isVisibleTo(form), "한 줄 설명은 처음에는 고급 접힘 안에 있다")
        form.desc_toggle.click()
        self.settle(3)
        self.assertTrue(description.isVisibleTo(form), "고급을 누르면 설명 칸이 보인다")
        description.setText("직접 적은 설명")
        form.desc_toggle.click()
        self.settle(3)
        self.assertFalse(description.isVisibleTo(form))
        self.assertEqual(form.values()["description"], "직접 적은 설명", "접혀 있어도 칸의 값은 사라지지 않는다")

    def test_the_pages_dialog_opens_the_description_fold_when_a_value_is_remembered(self):
        window, _provider, _project_id = self.with_post()
        form = self.open_pages(window)
        form.inputs["category"].setText("생활")
        form.inputs["description"].setText("기억할 설명")
        form.cancel_button.click()
        self.settle(4)
        again = self.open_pages(window)
        self.assertEqual(again.inputs["description"].text(), "기억할 설명")
        self.assertTrue(again.inputs["description"].isVisibleTo(again), "이미 값이 있으면 펼쳐서 보인다")

    def test_a_problem_in_the_description_opens_the_fold_and_takes_the_focus(self):
        window, _provider, _project_id = self.with_post()
        form = self.open_pages(window)
        form.inputs["category"].setText("생활")
        form.inputs["image_url"].setText("https://img.example.invalid/a.jpg")
        form.inputs["description"].setText("가" * 301)
        form.start_button.click()
        self.settle(4)
        self.assertTrue(form.inputs["description"].isVisibleTo(form), "문제 문장이 있으면 접힘을 펼쳐서 보인다")
        self.assertTrue(form.problem_labels["description"].isVisibleTo(form))
        self.assertEqual(form.problem_labels["description"].plain_text(), T["post_pv_p_desc"])
        self.assertIs(QApplication.focusWidget(), form.inputs["description"], "문제가 있는 설명 칸으로 포커스가 간다")

    def test_the_import_dialog_has_the_title_and_body_fields_shown(self):
        window = self.make(post_fake.FakePostsProvider("empty"))
        self.ui(window).import_button.click()
        self.settle()
        self.pin("글 검토 › 글 가져오기", window.post_import_form, window)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class RecordPinTest(PinCheck, PackageBase):
    """발행 주소 기록 대화의 칸 하나(발행한 글 주소, 보임)를 복사함 상태의 실제 대화로 센다."""

    def test_the_record_dialog_has_the_one_url_field_shown(self):
        provider = post_fake.FakePostsProvider("empty")
        project_id = provider.add_post("복사할 글", post_fake.sample_text())
        ready(provider, project_id)
        copied(provider, project_id)
        window = self.make(provider)
        self.reopen(window, project_id)
        window.post_platform(NAVER_A)
        self.settle(4)
        self.review_ui(window).package.buttons["record"].click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        self.pin("글 검토 › 발행 주소 기록", window.post_record_form, window)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class BloggerLabelsPinTest(PinCheck, BloggerBase):
    """Blogger 초안 카드의 라벨 칸 하나(보임)를 실제 카드로 센다 — 로그인 스위치가 열린 판에서만 카드가 그려진다."""

    def test_the_blogger_card_has_the_labels_field_shown(self):
        posts = post_fake.FakePostsProvider("empty")
        project_id = posts.add_post("검토할 글", post_fake.sample_text())
        provider = blogger_fake.FakeBloggerProvider(connected=(BLOGGER_EN,))
        provider.add_post("검토할 글", project_id=project_id)
        window = self.make(provider, posts, go=None)
        window.go("posts")
        self.wait_for(lambda: not window.state.posts.loading, 10)
        window.post_open(project_id)
        self.wait_for(lambda: window.state.posts.detail_state == "normal", 10)
        self.wait_for(lambda: window.state.blogger.post_state == "normal" and window.state.blogger.state == "normal", 10)
        self.settle()
        card = next(widget for widget in window.screen_widget.findChildren(QWidget) if widget.accessibleName() == T["bg_post_a11y"])
        self.pin("글 검토 › Blogger 초안 카드", card, window)


class OpenWorldMixin:
    """같은 시험을 스위치 여섯이 모두 켜진 세계(켜기 묶음)에서 한 번 더 돌린다 — 닫힌 세계(기본)와 결과가 같아야 한다(NAV 의 `world()` 도우미 — 시험 안에서만 켜고 끝나면 되돌린다)."""

    def setUp(self):
        super().setUp()
        stack = contextlib.ExitStack()
        stack.enter_context(world(*OPEN_WORLD))
        self.addCleanup(stack.close)


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class SettingsPinOpenWorldTest(OpenWorldMixin, SettingsPinTest):
    pass


class TableCoversTheStatesTest(unittest.TestCase):
    """표의 상태 이름과 시험이 만드는 상태가 같다 — 다른 시험이 모두 돈 뒤가 아니라 이름 목록만 비교한다."""

    STATES = {"주제 후보", "주제 후보 › 준비 안내(관심 주제 없음)", "초안 작성", "초안 작성 › 만드는 방법 펼침", "초안 작성 › AI 자동 보완 켬", "초안 작성 › AI 자동 보완 켬 › 복사 단계", "사진 정리(사진 한 장)", "Seed 관리", "Seed 관리 › 새 Seed 등록", "Seed 관리 › Seed 고치기",
              "블로그 관리 › 새 블로그(네이버)", "블로그 관리 › 새 블로그(Blogger)", "블로그 관리 › 새 블로그(GitHub Pages)", "블로그 관리 › 블로그 추가 단계(주소)", "블로그 관리 › 블로그 추가 단계(채움)", "설정", "설정 › 키 등록(AI 보조)", "설정 › 키 등록(이미지 공급자)",
              "설정 › 키 등록(NAVER API HUB)", "설정 › 키 등록(Blogger)", "설정 › 별칭 바꾸기(AI 보조)", "설정 › 별칭 바꾸기(Blogger)", "설정 › 내 글 문체 참고값", "설정 › 참고 글 보관함", "고정 레퍼런스 관리",
              "글 검토 › 글 고치기", "글 검토 › Pages 검토 값", "글 검토 › 글 가져오기", "글 검토 › 발행 주소 기록", "글 검토 › Blogger 초안 카드"}

    def test_the_states_in_the_doc_table_are_the_ones_this_module_makes_plus_the_places_where_no_part_exists(self):
        in_doc = scenarios_in_doc()
        self.assertEqual(self.STATES - in_doc, set(), "시험은 만드는데 표에 없는 상태")
        for extra in in_doc - self.STATES:
            rows = [cells for cells in section(doc_tables(), "3-2.") if cells[0] == extra]
            self.assertTrue(all(cells[3] == "없음" for cells in rows), f"표에는 있는데 시험이 만들지 않는 상태(부품이 없는 자리만 허용): {extra}")


if __name__ == "__main__":
    unittest.main()
