"""입력 칸 정리 1차(INPUTS-1)의 블로그 관리 부분 시험(PySide6 없이 돈다 — CI 와 같은 조건).

운영자 원칙: "이 칸에는 무엇을 키인하라고 놔둔 거지? 어떤 형식으로 적어야 하는 게 맞을까? 라는 고민이 있어서는 안 된다." — 사용자가 고민하지 않고 적을 수 있는 칸만 입력으로 남기고, 앱이 아는 값은 미리 채우거나 고르게 하고, 쓰이지 않는 칸은 접는다.

지키는 것:
  1) 이름과 별명은 화면에서 '블로그 이름' 한 칸이다. 저장 형식의 별명은 같은 값으로 따라가고, 화면에서 합쳐진 두 값이 다르게 저장돼 있던 파일은 건드리지 않는다.
  2) 블로그 ID 또는 주소는 종류마다 다르게 묻는다 — 네이버는 아이디(주소를 붙여 넣으면 아이디만 뽑는다), Blogger 는 숫자, GitHub Pages 는 사이트 주소. 사용자가 새로 쓴 값에만 엄격하고 옛 파일의 값은 알리기만 한다.
  3) 네이버의 주요 주제는 글 검토의 태그가 되므로 1개 이상 필요하다는 것을 저장 전에 알린다. 낱말 칸의 직접 추가 입력은 접혀 있다.
  4) 새 블로그의 소개글은 고른 값으로 만든 한 문장이 미리 들어가고, 사용자가 고친 뒤에는 따라 바뀌지 않는다. 키·토큰 모양이 섞인 글은 옮겨 적지 않는다.
  5) 아직 앱이 쓰지 않는 세 칸(우선·제외 키워드·선호 글 유형)은 '고급' 으로 접는다 — 접어도 저장된 값은 그대로이고, 안의 칸에 오류가 보이면 저절로 열린다.
  6) 화면에서 숨겨지거나 합쳐진 칸의 저장된 값은 다른 칸을 저장해도 바뀌지 않는다(저장 형식·엔진 칸 그대로).
실제 블로그 이름·아이디·주소는 이 시험에 없다(예시 값뿐).
"""
import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_support as ss  # noqa: E402

from chanceblog_desktop.service import blog_profiles as bp  # noqa: E402
from chanceblog_desktop.service import topic_files as tf  # noqa: E402
from chanceblog_desktop.ui import blogs_adapter  # noqa: E402
from chanceblog_desktop.ui.core import blog_form as bf  # noqa: E402
from chanceblog_desktop.ui.core import blogs, blogs_view, jobs, text  # noqa: E402
from test_ui_blogs_add import fields_of, fill_elsewhere  # noqa: E402,I001
from test_ui_blogs_core import NEVER, SAFE, drive, load, new_controller, start_new  # noqa: E402,I001

T = text.T
SECRET = "AK" + "IA" + "ABCDEFGHIJKLMNOP"


class RealBase(unittest.TestCase):
    """진짜 서비스 + 임시 폴더 — 화면이 저장하는 파일 그대로를 본다."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name)
        self.paths = tf.topic_paths(self.ctx.workspace)
        self.provider = blogs_adapter.ServiceBlogsProvider(context_factory=lambda data_dir=None: self.ctx)

    def controller(self):
        controller = blogs_view.BlogsController(self.provider, jobs.JobRunner())
        load(controller)
        return controller

    def stored(self):
        return {profile.key: profile for profile in bp.read_snapshot(self.ctx).profiles}

    def put(self, key, **values):
        bp.save_slot(self.ctx, key, values, expected_version=bp.read_snapshot(self.ctx).version)


# ---- 1) 이름과 별명은 한 칸 ----------------------------------------------------------------------------------------------------------------
class NameMergeTest(RealBase):
    def test_the_form_has_one_name_field_and_no_alias_field_while_the_stored_format_keeps_both(self):
        controller = new_controller()
        fields = fields_of(controller)
        self.assertIn("display_name", fields)
        self.assertNotIn("alias", fields)
        self.assertEqual(fields["display_name"]["label"], "블로그 이름")
        self.assertEqual([spec.name for spec in bf.FIELDS if not spec.shown], ["alias"], "화면 칸이 없는 것은 별명뿐이다")
        for key in bp.SLOTS:
            self.assertIn("alias", bp.form_fields(key), "저장 형식의 별명 칸은 그대로다")

    def test_a_new_blog_gets_the_kind_and_number_name_and_saving_with_only_the_address_stores_it_as_both(self):
        controller = self.controller()
        key = start_new(controller, "naver")
        self.assertEqual(fields_of(controller)["display_name"]["value"], "네이버 블로그 1")
        controller.edit("blog_ref", "example-blog-a")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        slot = self.stored()[key]
        self.assertEqual((slot.display_name, slot.alias, slot.blog_ref), ("네이버 블로그 1", "네이버 블로그 1", "example-blog-a"))

    def test_typing_a_name_stores_the_same_text_as_the_display_name_and_the_alias(self):
        controller = self.controller()
        key = start_new(controller, "blogger")
        controller.edit("display_name", "내 영문 블로그")
        controller.edit("blog_ref", "2468013579")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        slot = self.stored()[key]
        self.assertEqual((slot.display_name, slot.alias), ("내 영문 블로그", "내 영문 블로그"))
        card = next(card for card in controller.view()["list"]["cards"] if card["key"] == key)
        self.assertEqual((card["title"], card["headline"]), ("내 영문 블로그", "내 영문 블로그"), "카드의 제목도 이름도 같은 글이다")
        self.assertEqual(card["caption"], "", "같은 글을 카드에 두 줄로 보이지 않는다 — 제목 줄에는 배지만 남는다")
        self.assertEqual(card["a11y"].split(", ")[:2], ["내 영문 블로그", "등록됨"])
        self.assertEqual(card["a11y"].count("내 영문 블로그"), 1, "접근 이름도 이름을 한 번만 읽는다")

    def test_a_stored_pair_of_different_names_shows_the_alias_and_saving_another_field_keeps_both_values(self):
        self.put("naver_a", display_name="표시 이름 하나", alias="별명 하나", blog_ref="example-blog-a")
        controller = self.controller()
        card = next(card for card in controller.view()["list"]["cards"] if card["key"] == "naver_a")
        self.assertEqual((card["caption"], card["title"], card["headline"]), ("별명 하나", "별명 하나", "표시 이름 하나"), "두 이름이 다르게 저장된 옛 파일은 카드에 두 줄이 그대로 보인다")
        self.assertEqual(card["a11y"].split(", ")[:3], ["별명 하나", "등록됨", "표시 이름 하나"])
        controller.select("naver_a")
        self.assertEqual(fields_of(controller)["display_name"]["value"], "별명 하나", "앱 어디서나 보이는 이름은 별명이다")
        self.assertFalse(controller.is_dirty("naver_a"))
        controller.edit("intro", "한 줄 소개")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        slot = self.stored()["naver_a"]
        self.assertEqual((slot.display_name, slot.alias, slot.intro), ("표시 이름 하나", "별명 하나", "한 줄 소개"), "이름 칸을 안 건드렸으면 두 저장 값은 그대로다")
        controller.edit("display_name", "새 이름")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        slot = self.stored()["naver_a"]
        self.assertEqual((slot.display_name, slot.alias), ("새 이름", "새 이름"), "이름 칸을 고치면 둘이 같은 값이 된다")

    def test_a_too_long_name_is_one_error_on_the_name_field(self):
        controller = new_controller()
        controller.edit("display_name", "가" * 40)
        status, problems = controller.start_save()
        self.assertEqual((status, problems), ("invalid", {"display_name": "too_long"}), "별명이 같은 글이라 같은 문제가 한 번 더 나오지 않는다")
        errors = {name: field["error"] for name, field in fields_of(controller).items() if field["error"]}
        self.assertEqual(list(errors), ["display_name"])
        self.assertIn("30", errors["display_name"])

    def test_a_service_refusal_that_names_the_alias_shows_on_the_name_field(self):
        controller = new_controller()
        controller.edit("display_name", "고친 이름")
        controller.provider.save_blog = lambda *a: (_ for _ in ()).throw(blogs.BlogFailure("x", code="CONTENT_INVALID", kind="invalid", problems={"alias": "key_shape"}))
        self.assertEqual(drive(controller, controller.start_save), ("started", "failed", False))
        self.assertEqual(fields_of(controller)["display_name"]["error"], T["bf_err_key_shape"])
        controller.edit("display_name", "다시 고친 이름")
        self.assertEqual(fields_of(controller)["display_name"]["error"], "", "그 칸을 다시 고치면 서비스가 알려 준 문제는 사라진다")

    def test_an_unchanged_form_is_not_a_change(self):
        controller = new_controller()
        for key in controller.listed_keys():
            controller.select(key)
            self.assertEqual((controller.dirty_names(key), controller.is_dirty(key)), ((), False), key)
        self.assertFalse(controller.has_unsaved())


# ---- 2) 블로그 ID 또는 주소는 종류마다 다르게 ------------------------------------------------------------------------------------------------
class RefKindTest(RealBase):
    def test_pasted_addresses_give_only_the_id_or_the_number(self):
        naver = (("https://blog.naver.com/example-blog", "example-blog"), ("http://blog.naver.com/example-blog/223456789", "example-blog"), ("blog.naver.com/example-blog", "example-blog"),
                 ("https://m.blog.naver.com/example-blog?tab=1", "example-blog"), ("https://blog.naver.com/PostList.naver?blogId=example-blog&categoryNo=3", "example-blog"),
                 ("https://blog.naver.com/BlogHome.naver?blogId=example_blog-1", "example_blog-1"))
        for pasted, want in naver:
            self.assertEqual(bf.extract_ref("naver", pasted), (want, True), pasted)
        blogger = (("https://www.blogger.com/blog/posts/1234567890123456789", "1234567890123456789"), ("https://www.blogger.com/blog/settings/1234567890?hl=ko", "1234567890"),
                   ("https://www.blogger.com/blog/posts/1234567890/edit/1", "1234567890"), ("https://www.blogger.com/blogger.g?blogID=987654321#allposts", "987654321"))
        for pasted, want in blogger:
            self.assertEqual(bf.extract_ref("blogger", pasted), (want, True), pasted)
        for kind, pasted in (("naver", "example-blog"), ("naver", "https://example.com/example-blog"), ("naver", "https://blog.naver.com/"), ("naver", "내 블로그"), ("naver", "a b"),
                             ("blogger", "1234567890"), ("blogger", "example-blog"), ("blogger", "https://www.blogger.com/"), ("blogger", "https://www.blogger.com/blog/posts/abc"), ("github", "https://example.github.io/")):
            self.assertEqual(bf.extract_ref(kind, pasted), (pasted, False), (kind, pasted))
        self.assertEqual(bf.extract_ref("naver", None), ("", False))

    def test_the_label_the_example_and_the_help_follow_the_kind_and_say_what_to_type(self):
        controller = new_controller()
        want = {"naver_a": ("블로그 아이디", "예) example-blog", T["bf_ref_help_naver"]), "blogger_ko": ("블로그 번호", "숫자만 적어요", T["bf_ref_help_blogger"]),
                "github_pages": ("사이트 주소", "https 로 시작하는 사이트 주소", T["bf_ref_help_github"])}
        for key, (label, placeholder, hint) in want.items():
            controller.select(key)
            field = fields_of(controller)["blog_ref"]
            self.assertEqual((field["label"], field["placeholder"], field["hint"]), (label, placeholder, hint), key)
        self.assertIn("숫자", T["bf_ref_help_blogger"])
        self.assertIn("주소가 아니에요", T["bf_ref_help_blogger"], "Blogger 의 번호는 주소가 아니라는 것을 칸 곁에서 먼저 알린다")

    def test_pasting_a_naver_address_fills_only_the_id_and_says_so(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        controller.edit("blog_ref", "https://blog.naver.com/example-blog/223456789")
        field = fields_of(controller)["blog_ref"]
        self.assertEqual((field["value"], field["extra"], field["error"]), ("example-blog", T["bf_note_extracted_naver"], ""))
        controller.edit("blog_ref", "example-blog-b")
        self.assertEqual(fields_of(controller)["blog_ref"]["extra"], "", "그냥 아이디를 치면 알림이 사라진다")

    def test_pasting_a_blogger_address_fills_only_the_number_and_a_wrong_text_says_so_at_once(self):
        controller = new_controller("empty")
        start_new(controller, "blogger")
        controller.edit("blog_ref", "https://www.blogger.com/blog/posts/1234567890123456789")
        field = fields_of(controller)["blog_ref"]
        self.assertEqual((field["value"], field["extra"], field["error"]), ("1234567890123456789", T["bf_note_extracted_blogger"], ""))
        controller.edit("blog_ref", "example-blog")
        field = fields_of(controller)["blog_ref"]
        self.assertEqual(field["error"], T["bf_err_ref_blogger"], "치자마자 숫자가 아니라고 알린다")
        self.assertEqual(T["bf_err_ref_blogger"], "주소가 아니라 숫자예요. 숫자만 적어 주세요.")

    def test_a_wrong_shape_for_the_kind_stops_the_save_before_the_service(self):
        for kind, wrong, easy in (("naver", "내 블로그", "bf_err_ref_naver"), ("blogger", "example-blog", "bf_err_ref_blogger"), ("github", "example.github.io", "bf_err_ref_github")):
            controller = new_controller("empty")
            key = start_new(controller, kind)
            controller.edit("blog_ref", wrong)
            calls = list(controller.provider.calls)
            status, problems = controller.start_save()
            self.assertEqual(status, "invalid", kind)
            self.assertEqual(problems, {"blog_ref": {"naver": "bad_ref_naver", "blogger": "bad_ref_blogger", "github": "bad_ref_github"}[kind]}, kind)
            self.assertEqual(controller.provider.calls, calls, "칸에 문제가 있으면 서비스를 부르지 않는다")
            self.assertEqual(fields_of(controller)["blog_ref"]["error"], T[easy], key)

    def test_a_github_address_the_service_refuses_is_told_in_words_of_an_address_and_never_of_a_blog_id(self):
        """S 검증 F5 — 사이트 주소 칸의 오류 문장에 '블로그 ID' 가 나오면 안 된다(계정 정보·# 뒤의 글·공백은 서비스 판정 `bad_ref` 이고 https 로 시작하므로 종류 규칙은 통과한다)."""
        for typed in ("https://user:pw@example.github.io/", "https://example.github.io/#top", "https://example.github.io/a b"):
            controller = new_controller("empty")
            start_new(controller, "github")
            controller.edit("blog_ref", typed)
            error = fields_of(controller)["blog_ref"]["error"]
            self.assertEqual(error, T["bf_err_ref_github_bad"], typed)
            self.assertNotIn("블로그 ID", error, typed)
            self.assertNotIn(typed, error, "입력한 글을 문장에 되풀이하지 않는다")
            self.assertEqual(controller.start_save(), ("invalid", {"blog_ref": "bad_ref"}), typed)
            self.assertEqual(fields_of(controller)["blog_ref"]["error"], T["bf_err_ref_github_bad"], typed)
        spec = bf.SPEC["blog_ref"]
        for kind in (None, "naver", "blogger"):
            self.assertEqual(bf.problem_text(spec, "bad_ref", "a b", kind=kind), T["bf_err_ref"], f"다른 종류의 문장은 그대로다: {kind}")

    def test_a_right_shape_for_each_kind_is_saved(self):
        for kind, good in (("naver", "example-blog"), ("blogger", "2468013579"), ("github", "https://example.github.io/")):
            controller = self.controller()
            key = start_new(controller, kind)
            controller.edit("blog_ref", good)
            self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False), kind)
            self.assertEqual(self.stored()[key].blog_ref, good)

    def test_an_old_value_with_another_shape_only_warns_and_never_blocks_saving_another_field(self):
        self.put("blogger_ko", display_name="예시 블로그 다", blog_ref="example-blog-c")
        controller = self.controller()
        controller.select("blogger_ko")
        field = fields_of(controller)["blog_ref"]
        self.assertEqual((field["error"], field["warning"]), ("", T["bf_warn_ref_blogger"]), "옛 값은 오류가 아니라 알림이다")
        controller.edit("intro", "한 줄 소개")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        slot = self.stored()["blogger_ko"]
        self.assertEqual((slot.blog_ref, slot.intro), ("example-blog-c", "한 줄 소개"), "옛 값은 그대로 남는다")
        controller.edit("blog_ref", "example-blog-d")
        self.assertEqual(controller.start_save()[0], "invalid", "사용자가 새로 쓴 값에는 종류의 규칙을 건다")

    def test_the_per_kind_rules_are_the_screens_and_the_service_still_accepts_what_it_accepted(self):
        """화면 규칙은 서비스보다 엄격하지만(저장 전 안내), 서비스가 받는 값의 범위는 바뀌지 않았다 — 같은 값을 서비스에 직접 보내면 그대로 받는다."""
        for key, value in (("naver_a", "example-blog"), ("blogger_ko", "example-blog-c"), ("github_pages", "https://example.github.io/")):
            self.put(key, display_name="예시 이름", blog_ref=value)
            self.assertEqual(self.stored()[key].blog_ref, value)


# ---- 3) 주요 주제·직접 추가 ----------------------------------------------------------------------------------------------------------------
class WordsTest(unittest.TestCase):
    def test_a_naver_blog_needs_one_main_topic_and_says_so_before_saving(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        field = fields_of(controller)["main_topics"]
        self.assertEqual((field["required_text"], field["warning"]), (T["bf_need_one"], T["bf_warn_topics_naver"]))
        self.assertEqual(T["bf_need_one"], "1개 이상 필요해요")
        self.assertIn("태그", field["hint"])
        controller.toggle_choice("main_topics", "소형가전")
        field = fields_of(controller)["main_topics"]
        self.assertEqual((field["required_text"], field["warning"]), (T["bf_need_one"], ""), "하나라도 고르면 주의가 사라진다")
        controller.toggle_choice("main_topics", "소형가전")
        self.assertEqual(fields_of(controller)["main_topics"]["warning"], T["bf_warn_topics_naver"], "다시 비우면 주의가 돌아온다")

    def test_the_other_kinds_do_not_need_a_main_topic(self):
        controller = new_controller("empty")
        for kind in ("blogger", "github"):
            start_new(controller, kind)
            field = fields_of(controller)["main_topics"]
            self.assertEqual((field["required_text"], field["warning"]), ("", ""), kind)
            controller.revert()

    def test_saving_a_naver_blog_without_a_topic_is_not_blocked_by_the_screen_because_the_stored_format_allows_it(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        controller.edit("blog_ref", "example-blog")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False), "저장은 막지 않는다 — 글 검토 때 태그가 없다고 알려 주는 것을 저장 전에 미리 알릴 뿐이다")

    def test_the_direct_add_box_is_folded_until_the_user_opens_it_or_a_word_is_not_in_the_suggestions(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        for name in ("main_topics", "categories", "priority_keywords", "exclude_keywords"):
            self.assertFalse(fields_of(controller)[name]["custom"], name)
            self.assertTrue(controller.open_custom(name), name)
            self.assertTrue(fields_of(controller)[name]["custom"], name)
        other = new_controller("empty")
        start_new(other, "naver")
        other.edit("main_topics", "내가 만든 주제, 소형가전")
        field = fields_of(other)["main_topics"]
        self.assertTrue(field["custom"], "제안에 없는 낱말이 적혀 있으면 입력 칸이 열려 보인다(손으로 쓴 값을 숨기지 않는다)")
        self.assertEqual(field["value"], "내가 만든 주제, 소형가전")

    def test_the_hint_names_the_fold_button_the_user_will_see(self):
        for name in ("bf_hint_main_topics", "bf_hint_categories", "bf_hint_priority_keywords", "bf_hint_exclude_keywords", "bf_hint_main_topics_naver"):
            self.assertIn("‘직접 추가’", T[name], name)
        self.assertEqual(T["bf_custom_words"], "직접 추가")


# ---- 4) 새 블로그의 소개글 ----------------------------------------------------------------------------------------------------------------
class IntroFollowTest(RealBase):
    def test_the_intro_of_a_new_blog_follows_the_choices_until_the_user_edits_it(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        self.assertEqual(fields_of(controller)["intro"]["value"], "")
        controller.choose_option("channel_role", "정보 공유")
        self.assertEqual(fields_of(controller)["intro"]["value"], "정보 공유 블로그예요.")
        controller.choose_option("channel_role", "정보 공유")
        self.assertEqual(fields_of(controller)["intro"]["value"], "", "고른 것을 도로 비우면 소개글도 비워진다(앱이 넣은 글이라)")
        controller.choose_option("audience", "대학생")
        first = fields_of(controller)["intro"]["value"]
        self.assertTrue(first)
        controller.edit("intro", "내가 쓴 소개")
        controller.choose_option("tone", "친근한 말투")
        self.assertEqual(fields_of(controller)["intro"]["value"], "내가 쓴 소개", "사용자가 고친 뒤에는 따라 바뀌지 않는다")

    def test_a_choice_made_and_undone_leaves_no_unsaved_input_behind(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        self.assertFalse(controller.has_unsaved(), "미리 넣은 이름뿐이면 사용자가 친 것이 아니다")
        controller.choose_option("channel_role", "정보 공유")
        self.assertTrue(controller.has_unsaved())
        controller.choose_option("channel_role", "정보 공유")
        self.assertFalse(controller.has_unsaved(), "앱이 넣은 소개글은 사용자가 친 것이 아니다")

    def test_the_intro_of_a_saved_blog_is_never_filled_by_the_app(self):
        controller = new_controller()
        controller.select("naver_a")
        before = controller.values("naver_a")["intro"]
        controller.choose_option("audience", "여행자")
        self.assertEqual(controller.values("naver_a")["intro"], before)

    def test_a_key_shaped_text_is_not_copied_into_the_intro_and_stays_a_masked_suggestion(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        controller.open_custom("audience")
        controller.edit("audience", "독자 " + SECRET)
        field = fields_of(controller)["intro"]
        self.assertEqual(field["value"], "", "비밀 모양 글을 다른 칸에 옮겨 적지 않는다")
        self.assertNotIn(SECRET, field["suggestion"]["text"])

    def test_the_followed_intro_is_saved_with_the_blog(self):
        controller = self.controller()
        key = start_new(controller, "naver")
        controller.edit("blog_ref", "example-blog")
        controller.choose_option("channel_role", "정보 공유")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        self.assertEqual(self.stored()[key].intro, "정보 공유 블로그예요.")


# ---- 5) 고급(접기) ----------------------------------------------------------------------------------------------------------------------
class AdvancedFoldTest(RealBase):
    def sections(self, controller):
        return {section["key"]: section for section in controller.view()["form"]["sections"]}

    def test_the_advanced_section_is_last_and_closed_and_the_others_are_never_folded(self):
        controller = new_controller()
        sections = self.sections(controller)
        self.assertEqual(list(sections), ["basic", "more", "look", "topic"])
        self.assertEqual([sections[key]["fold"] for key in sections], [False, False, False, True])
        self.assertEqual((sections["topic"]["title"], sections["topic"]["open"]), ("고급(선택)", False))
        self.assertEqual((sections["topic"]["fold_a11y"], sections["topic"]["fold_a11y_open"]), ("고급(선택) 펼치거나 접기", "고급(선택) 접기"), "접근 이름이 닫힌 때와 열린 때 다르다(S 검증 F2) — 닫힌 이름은 그대로")
        self.assertEqual([field["name"] for field in sections["topic"]["fields"]], ["priority_keywords", "exclude_keywords", "preferred_post_types", "home_regions", "day_trip_regions"])
        self.assertIn("지역은 ‘기준 지역’ 관심 주제", sections["topic"]["desc"], "지역 칸은 엔진이 쓴다는 것을 접힌 곳의 설명이 말한다(D1-7) · 의도적 갱신(P2-2, D-1187): Seed→관심 주제")
        self.assertTrue(all(sections[key]["open"] for key in ("basic", "more", "look")))

    def test_opening_and_closing_only_remembers_the_fold_and_never_touches_the_data(self):
        controller = new_controller()
        calls = list(controller.provider.calls)
        self.assertTrue(controller.set_fold("topic", True))
        self.assertTrue(self.sections(controller)["topic"]["open"])
        self.assertFalse(controller.is_dirty("naver_a"))
        self.assertTrue(controller.set_fold("topic", False))
        self.assertFalse(self.sections(controller)["topic"]["open"])
        self.assertFalse(controller.set_fold("basic", True), "접는 구역이 아니면 받지 않는다")
        self.assertEqual((controller.provider.calls, controller.has_unsaved()), (calls, False))

    def test_the_fold_stays_open_for_that_blog_only(self):
        controller = new_controller()
        controller.set_fold("topic", True)
        controller.select("naver_b")
        self.assertFalse(self.sections(controller)["topic"]["open"])
        controller.select("naver_a")
        self.assertTrue(self.sections(controller)["topic"]["open"])

    def test_an_error_inside_the_fold_opens_it_by_itself(self):
        controller = new_controller()
        controller.edit("priority_keywords", "숙박, 지역")
        controller.edit("exclude_keywords", "지역")
        status, problems = controller.start_save()
        self.assertEqual(status, "invalid")
        self.assertIn("priority_keywords", problems)
        self.assertTrue(self.sections(controller)["topic"]["open"], "접힌 곳 안의 오류를 숨겨 두지 않는다")

    def test_saved_advanced_values_stay_when_other_fields_are_saved(self):
        self.put("naver_a", display_name="예시 블로그 가", blog_ref="example-blog-a", priority_keywords=("숙박",), exclude_keywords=("지역",), preferred_post_types=("정보형",))
        controller = self.controller()
        controller.select("naver_a")
        controller.edit("display_name", "고친 이름")
        controller.edit("intro", "한 줄 소개")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        slot = self.stored()["naver_a"]
        self.assertEqual((slot.priority_keywords, slot.exclude_keywords, slot.preferred_post_types), (("숙박",), ("지역",), ("정보형",)), "접어 둔 칸의 저장된 값은 그대로다")
        values = controller.values("naver_a")
        self.assertEqual((values["priority_keywords"], values["exclude_keywords"]), ("숙박", "지역"), "접힌 칸에도 저장된 값이 그대로 담겨 있다")

    def test_the_text_still_says_the_three_fields_are_only_saved(self):
        for claim in ("점수", "가산", "거르", "걸러", "반영돼요", "추천해"):
            self.assertNotIn(claim, T["blogs_sec_topic_desc"], claim)
        self.assertIn("지금 저장만 해요", T["blogs_sec_topic_desc"])
        self.assertIn("지역은 ‘기준 지역’ 관심 주제", T["blogs_sec_topic_desc"], "의도적 갱신(P2-2, D-1187): Seed→관심 주제")


# ---- 6) 결정표와 화면 ---------------------------------------------------------------------------------------------------------------------
class DecisionTableTest(unittest.TestCase):
    def test_the_blog_screen_text_fields_match_the_decision_table_for_every_kind(self):
        """`docs/UI_INPUTS.md` 의 블로그 관리 행: 글 칸(한 줄·낱말·주소) 이름들 — 합쳐지거나 빠진 칸이 화면에 몰래 돌아오지 않는다."""
        controller = new_controller("empty")
        for kind in ("naver", "blogger", "github"):
            start_new(controller, kind)
            kinds = {name: field["kind"] for name, field in fields_of(controller).items()}
            typed = sorted(name for name, field_kind in kinds.items() if field_kind in ("line", "ref", "words"))
            self.assertEqual(typed, sorted(["display_name", "blog_ref", "channel_role", "main_topics", "audience", "tone", "categories", "intro", "priority_keywords", "exclude_keywords", "home_regions", "day_trip_regions"]), kind)
            self.assertEqual(sorted(name for name, field_kind in kinds.items() if field_kind == "path"), ["cover_image", "profile_image"], "이미지는 위치를 고르는 읽기 전용 칸이다")
            controller.revert()


# ---- 7) 고침 라운드 1 — 시험의 틈 메우기(S 검증 F7, Q R1~R4) ------------------------------------------------------------------------------------
class RefBoundaryTest(unittest.TestCase):
    """주소에서 아이디·번호를 뽑는 규칙과 종류별 모양 규칙의 경계 — 순수 함수라 서비스 없이 본다."""

    def test_old_naver_addresses_with_a_blog_id_argument_give_that_id_even_below_a_folder(self):
        """Q R1 — 옛 '프롤로그' 주소의 맨 앞 토막 `prologue` 는 아이디가 아니다. `blogId` 인자가 아이디 모양이면 그것이 먼저다."""
        for pasted, want in (("https://blog.naver.com/prologue/PrologueList.naver?blogId=example-blog", "example-blog"),
                             ("https://blog.naver.com/PostView.naver?blogId=example-blog&logNo=223456789", "example-blog"),
                             ("https://blog.naver.com/PostList.nhn?blogId=example-blog", "example-blog"),
                             ("https://m.blog.naver.com/PostView.naver?BlogId=example_blog-1&logNo=1", "example_blog-1"),
                             ("https://blog.naver.com/example-blog?blogId=bad.id", "example-blog"),
                             ("https://blog.naver.com/example-blog/223456789", "example-blog"),
                             ("https://blog.naver.com/example-blog", "example-blog")):
            self.assertEqual(bf.extract_ref("naver", pasted), (want, True), pasted)
        for pasted in ("https://blog.naver.com/prologue", "https://blog.naver.com/prologue/PrologueList.naver", "https://blog.naver.com/PostList.nhn",
                       "https://blog.naver.com/prologue/PrologueList.naver?blogId=bad.id", "https://blog.naver.com/PostList.naver?blogId=", "https://blog.naver.com/example-blog.evil",
                       "https://blog.naver.com/example-blog%20x"):
            self.assertEqual(bf.extract_ref("naver", pasted), (pasted, False), "아이디가 아닌 토막은 아이디로 뽑지 않는다: " + pasted)

    def test_the_edges_of_the_shape_rule_of_each_kind(self):
        """Q R2 — 점·길이 한도(네이버 40자·Blogger 25자리)·전각 글자·`https://` 시작의 경계."""
        for typed in ("a", "a" * 40, "example-blog_1", "0123456789"):
            self.assertEqual(bf.ref_kind_problem("naver", typed), "", typed)
        for typed in ("a" * 41, "my.blog", "내블로그", "a b", "ａｂｃ"):
            self.assertEqual(bf.ref_kind_problem("naver", typed), "bad_ref_naver", typed)
        for typed in ("1", "9" * 25):
            self.assertEqual(bf.ref_kind_problem("blogger", typed), "", typed)
        for typed in ("9" * 26, "１２３", "12a", "1.5", "-1"):
            self.assertEqual(bf.ref_kind_problem("blogger", typed), "bad_ref_blogger", typed)
        for typed in ("https://example.github.io/", "HTTPS://Example.github.io", "https://x"):
            self.assertEqual(bf.ref_kind_problem("github", typed), "", typed)
        for typed in ("http://example.github.io/", "ftp://example.github.io/", "file:///c:/x", "example.github.io", "//example.github.io"):
            self.assertEqual(bf.ref_kind_problem("github", typed), "bad_ref_github", typed)
        self.assertEqual([bf.ref_kind_problem(kind, "") for kind in ("naver", "blogger", "github")], ["", "", ""], "비어 있으면 모양 문제가 아니다(필수는 다른 규칙)")

    def test_a_real_naver_id_that_looks_like_a_page_or_a_folder_name_is_still_an_id(self):
        """고침 라운드 2(Q 검증 G2 — RM01·RM02) — 쪽 이름으로 보는 것은 `.naver` 로 끝나는 토막과 정확히 `prologue` 뿐이다. 끝이 `naver` 인 진짜 아이디(`lovenaver`)와 `prologue` 로 시작하는 진짜 아이디(`prologue-fan`)는 아이디다."""
        for pasted, want in (("https://blog.naver.com/lovenaver", "lovenaver"),
                             ("https://blog.naver.com/lovenaver/223456789", "lovenaver"),
                             ("https://m.blog.naver.com/naver", "naver"),
                             ("blog.naver.com/lovenaver", "lovenaver"),
                             ("https://blog.naver.com/prologue-fan", "prologue-fan"),
                             ("https://blog.naver.com/prologuefan/223456789", "prologuefan"),
                             ("https://blog.naver.com/prologue_1", "prologue_1"),
                             ("https://blog.naver.com/lovenaver?blogId=bad.id", "lovenaver"),                       # 인자가 아이디 모양이 아니면 경로의 아이디다
                             ("https://blog.naver.com/PostView.naver?blogId=lovenaver&logNo=1", "lovenaver"),         # 인자 모양 — 끝이 naver 인 아이디
                             ("https://blog.naver.com/prologue/PrologueList.naver?blogId=prologue-fan", "prologue-fan")):
            self.assertEqual(bf.extract_ref("naver", pasted), (want, True), pasted)
        for pasted in ("https://blog.naver.com/prologue", "https://blog.naver.com/Prologue", "https://blog.naver.com/PROLOGUE/PrologueList.naver"):
            self.assertEqual(bf.extract_ref("naver", pasted), (pasted, False), "정확히 prologue 인 맨 앞 토막은 대소문자와 상관없이 아이디가 아니다: " + pasted)

    def test_when_the_path_and_the_blog_id_argument_name_different_ids_the_argument_wins(self):
        """고침 라운드 2(Q 검증 P1) — `blogId` 인자가 아이디 모양이면 늘 인자가 먼저다(코드 주석의 뜻이고 실제 네이버 주소는 둘이 같다). 인자가 비었거나 아이디 모양이 아니면 경로의 아이디다."""
        for pasted, want in (("https://blog.naver.com/example-blog?blogId=other-id", "other-id"),
                             ("https://blog.naver.com/example-blog/223456789?blogId=other-id", "other-id"),
                             ("https://blog.naver.com/example-blog?BlogId=other-id", "other-id"),
                             ("https://blog.naver.com/example-blog?blogId=", "example-blog"),
                             ("https://blog.naver.com/example-blog?blogId=bad.id", "example-blog")):
            self.assertEqual(bf.extract_ref("naver", pasted), (want, True), pasted)

    def test_a_github_address_needs_the_whole_https_and_two_slashes_not_only_the_word_https(self):
        """고침 라운드 2(Q 검증 G2 — RM05) — 시작 검사는 `https://` 전체를 본다: 슬래시가 하나이거나 없는 것·`https` 에 글이 바로 붙은 것은 모양이 틀린 주소다."""
        for typed in ("https:/example.github.io", "https:example.github.io", "https:\\example.github.io", "https주소", "httpsexample.github.io", "https-example.github.io"):
            self.assertEqual(bf.ref_kind_problem("github", typed), "bad_ref_github", typed)
        for typed in ("https://example.github.io", "https://example.github.io/repo/", "HTTPS://Example.github.io/"):
            self.assertEqual(bf.ref_kind_problem("github", typed), "", typed)

    def test_a_github_address_with_one_slash_or_none_is_told_at_once_and_stops_the_save_before_the_service(self):
        """고침 라운드 2(RM05 의 사용 경로) — 사용자가 `https:/…`·`https주소` 를 치면 칸 옆에 주소 안내가 바로 뜨고 저장은 서비스를 부르기 전에 막힌다."""
        for typed in ("https:/example.github.io", "https주소"):
            controller = new_controller("empty")
            start_new(controller, "github")
            controller.edit("blog_ref", typed)
            self.assertEqual(fields_of(controller)["blog_ref"]["error"], T["bf_err_ref_github"], typed)
            calls = list(controller.provider.calls)
            self.assertEqual(controller.start_save(), ("invalid", {"blog_ref": "bad_ref_github"}), typed)
            self.assertEqual(controller.provider.calls, calls, "칸에 문제가 있으면 서비스를 부르지 않는다")

    def test_a_look_alike_host_a_non_web_scheme_or_a_tail_is_never_taken_as_an_address(self):
        """S 검증 F7 ③(S-M3·S-M4·S-M6) — 닮은 호스트·웹이 아닌 방식·아이디 뒤의 꼬리는 `(붙여 넣은 글 그대로, 거짓)` 이다."""
        for kind, pasted in (("naver", "https://xblog.naver.com/example-blog"), ("naver", "https://blog.naver.com.evil.test/example-blog"), ("naver", "xblog.naver.com/example-blog"),
                             ("naver", "ftp://blog.naver.com/example-blog"), ("naver", "file://blog.naver.com/example-blog"), ("naver", "https://blog.naver.com/example-blog.evil"),
                             ("blogger", "https://xblogger.com/blog/posts/1234567890"), ("blogger", "https://www.blogger.com.evil.test/blog/posts/1234567890"),
                             ("blogger", "ftp://www.blogger.com/blog/posts/1234567890"), ("blogger", "https://www.blogger.com/blog/posts/1234567890abc"),
                             ("blogger", "https://www.blogger.com/blog/posts/" + "9" * 26), ("blogger", "https://draft.blogger.com/blog/posts/1234567890")):
            self.assertEqual(bf.extract_ref(kind, pasted), (pasted, False), (kind, pasted))

    def test_the_screen_shape_rules_are_the_very_same_pattern_as_the_service_rules(self):
        """Q R2 — 화면 규칙은 서비스가 받는 모양과 같아야 한다(서비스가 바뀌면 화면이 몰래 어긋나지 않게). 시험이 서비스 모듈을 읽는 것은 괜찮고 `ui/core` 소스가 읽지는 않는다."""
        from chanceblog_desktop.net import endpoints
        from chanceblog_desktop.service import draft_engine
        self.assertEqual(bf.NAVER_ID.pattern, draft_engine._BLOG_ID.pattern)
        self.assertEqual(bf.BLOGGER_NUMBER.pattern, endpoints.NUMBER)

    def test_the_warning_the_naver_topics_field_shows_quotes_the_real_review_stop_sentence(self):
        """S 검증 F6 — 경고가 따옴표로 인용한 말(‘…’)은 글 검토가 실제로 멈출 때의 문장 안에 그대로 있다."""
        quoted = T["bf_warn_topics_naver"].split("‘")[1].split("’")[0]
        self.assertEqual(quoted, "빠진 항목이 있어요: 태그")
        self.assertIn(quoted, T["post_fail_package"].format(field=T["post_where_tags"]))


class GapsOfTheFormTest(RealBase):
    """S 검증 F7 ①②와 Q R3·R4 — 변이가 빠져나갔던 폼 상태 규칙."""

    def test_an_address_alone_on_a_new_form_is_unsaved_input_and_clearing_it_is_not(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        self.assertEqual((controller.has_unsaved(), controller.surface_unsaved()), (False, False), "미리 넣은 이름뿐이면 사용자가 친 것이 아니다")
        controller.edit("blog_ref", "example-blog")
        self.assertTrue(controller.has_unsaved(), "주소만 쳐도 저장 전 입력이다 — 앱을 닫을 때 확인 없이 사라지면 안 된다")
        self.assertTrue(controller.surface_unsaved())
        self.assertIsNotNone(controller.close_dialog())
        controller.edit("blog_ref", "")
        self.assertEqual((controller.has_unsaved(), controller.surface_unsaved(), controller.close_dialog()), (False, False, None))

    def test_an_intro_the_user_edited_counts_as_unsaved_even_when_it_began_as_the_apps_sentence(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        controller.choose_option("channel_role", "정보 공유")
        self.assertTrue(fields_of(controller)["intro"]["value"], "앱이 소개글을 미리 넣었다")
        controller.choose_option("channel_role", "정보 공유")
        self.assertFalse(controller.has_unsaved(), "고른 것을 도로 비우면 앱이 넣은 글도 사라지고 남는 입력이 없다")
        controller.choose_option("channel_role", "정보 공유")                          # 다시 골라 앱이 소개글을 넣게 한 뒤
        controller.edit("intro", "내가 쓴 소개")                                          # 사용자가 그 소개글을 고친다(앱이 넣은 글로 남아 있던 슬롯이다)
        controller.choose_option("channel_role", "정보 공유")                          # 고른 것을 도로 비워도 사용자가 고친 소개글은 남는다
        self.assertEqual((fields_of(controller)["channel_role"]["value"], fields_of(controller)["intro"]["value"]), ("", "내가 쓴 소개"))
        self.assertEqual(controller._typed_names(controller.selected), {"intro"}, "사용자가 친 것으로 세는 입력은 소개글 하나다(미리 넣은 이름은 뺀다)")
        self.assertTrue(controller.has_unsaved(), "사용자가 고친 소개글은 앱이 넣은 글로 세지 않는다 — 앱을 닫을 때 확인이 떠야 한다")
        self.assertTrue(controller.surface_unsaved())

    def test_a_stored_slot_with_an_empty_alias_keeps_it_empty_when_the_name_is_not_touched(self):
        """Q R3 — '이름을 고치지 않는 저장은 두 저장 값을 그대로 둔다' 의 별명이 빈 옛 슬롯."""
        self.put("naver_a", display_name="표시 이름 하나", alias="", blog_ref="example-blog-a")
        controller = self.controller()
        controller.select("naver_a")
        controller.edit("intro", "한 줄 소개")
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        slot = self.stored()["naver_a"]
        self.assertEqual((slot.display_name, slot.alias, slot.intro), ("표시 이름 하나", "", "한 줄 소개"), "이름 칸을 안 건드렸으면 빈 별명도 그대로다")

    def test_the_pasted_address_note_goes_away_with_a_revert_and_with_a_save(self):
        """Q R4 — '붙여 넣은 주소에서 아이디만 뽑았어요' 알림이 되돌린 뒤·저장한 뒤에 남지 않는다."""
        controller = new_controller()
        controller.select("naver_a")
        controller.edit("blog_ref", "https://blog.naver.com/example-blog-z/223456789")
        self.assertEqual(fields_of(controller)["blog_ref"]["extra"], T["bf_note_extracted_naver"])
        self.assertTrue(controller.revert())
        self.assertEqual(fields_of(controller)["blog_ref"]["extra"], "", "되돌리면 알림도 사라진다")
        controller.edit("blog_ref", "https://blog.naver.com/example-blog-y/1")
        self.assertEqual(fields_of(controller)["blog_ref"]["extra"], T["bf_note_extracted_naver"])
        self.assertEqual(drive(controller, controller.start_save), ("started", "ok", False))
        self.assertEqual(fields_of(controller)["blog_ref"]["extra"], "", "저장하고 나면 알림이 남지 않는다")


# ---- 7) 칩이 대신한 직접 쓴 글(고침 라운드 1 — S 검증 F3) ---------------------------------------------------------------------------------
class TypedTextKeptTest(RealBase):
    """보기 칩을 누르면 '직접 입력' 에 쓴 글이 칩 값으로 바뀌어 들어가던 것 — 쓴 글을 화면 상태에만 따로 기억했다가 '직접 입력' 을 다시 열면 되살린다(파일에는 아무것도 쓰지 않는다)."""

    def test_a_choice_keeps_what_was_typed_in_the_own_words_box_and_opening_the_box_again_brings_it_back_without_touching_a_file(self):
        controller = self.controller()
        before = self.stored()
        start_new(controller, "naver")
        role, audience = bf.SPEC["channel_role"].choices[0], bf.SPEC["audience"].choices[0]
        controller.open_custom("channel_role")
        controller.edit("channel_role", "내가 쓴 역할")
        controller.open_custom("audience")
        controller.edit("audience", "내가 쓴 독자")
        self.assertTrue(controller.choose_option("channel_role", role))
        form = fields_of(controller)
        self.assertEqual((form["channel_role"]["value"], form["channel_role"]["custom"]), (role, False), "고른 보기가 들어가고 입력 칸은 닫힌다")
        self.assertEqual((form["audience"]["value"], form["audience"]["custom"]), ("내가 쓴 독자", True), "다른 칸은 그대로다")
        self.assertTrue(controller.open_custom("channel_role"))
        form = fields_of(controller)
        self.assertEqual((form["channel_role"]["value"], form["channel_role"]["custom"]), ("내가 쓴 역할", True), "직접 입력을 다시 열면 쓴 글이 돌아온다")
        self.assertEqual(form["audience"]["value"], "내가 쓴 독자", "다른 칸의 글과 섞이지 않는다")
        self.assertEqual(controller.custom_typed, {}, "되살린 뒤에는 기억을 비운다 — 입력 칸이 그 글을 들고 있다")
        self.assertTrue(controller.open_custom("channel_role"))
        self.assertEqual(fields_of(controller)["channel_role"]["value"], "내가 쓴 역할", "다시 눌러도 그대로다")
        self.assertEqual(self.stored(), before, "기억은 화면 상태에만 있다 — 저장 파일은 그대로다")

    def test_the_own_words_already_saved_in_the_file_come_back_too_after_a_choice_replaced_them(self):
        """고침 라운드 2(Q 검증 G2 — RM12) — 가장 흔한 실제 경우: 파일에 이미 저장돼 있던 직접 쓴 글(이번에는 '직접 입력' 을 누른 적이 없다)도 보기가 대신한 뒤 '직접 입력' 을 다시 열면 돌아온다."""
        saved = {"channel_role": "내가 저장해 둔 역할", "audience": "내가 저장해 둔 독자", "tone": "내가 저장해 둔 문체"}
        self.put("naver_a", display_name="예시 블로그 가", alias="예시 블로그 가", blog_ref="example-blog-a", **saved)
        controller = self.controller()
        before = self.stored()
        controller.select("naver_a")
        self.assertEqual(controller.custom_open, set(), "시험 조건: 이번에는 '직접 입력' 을 누른 적이 없다")
        for name, words in saved.items():
            self.assertNotIn(words, bf.SPEC[name].choices, name)
            form = fields_of(controller)[name]
            self.assertEqual((form["value"], form["custom"]), (words, True), f"{name}: 저장된 직접 쓴 글은 입력 칸에 그대로 보인다")
        for name, words in saved.items():
            choice = bf.SPEC[name].choices[0]
            self.assertTrue(controller.choose_option(name, choice), name)
            form = fields_of(controller)[name]
            self.assertEqual((form["value"], form["custom"]), (choice, False), f"{name}: 보기가 글을 대신하고 입력 칸이 닫힌다")
            self.assertEqual(controller.custom_typed.get(("naver_a", name)), words, f"{name}: 저장돼 있던 글도 따로 기억한다")
        for name, words in saved.items():
            self.assertTrue(controller.open_custom(name), name)
            form = fields_of(controller)[name]
            self.assertEqual((form["value"], form["custom"]), (words, True), f"{name}: 직접 입력을 다시 열면 저장돼 있던 글이 돌아온다")
        self.assertEqual(controller.custom_typed, {}, "되살린 뒤에는 기억을 비운다")
        self.assertFalse(controller.is_dirty("naver_a"), "되살린 글은 저장된 값과 같아 고친 칸이 아니다")
        self.assertEqual(self.stored(), before, "기억은 화면 상태에만 있다 — 저장 파일은 그대로다")

    def test_pressing_the_same_choice_again_clears_the_field_and_the_typed_words_still_come_back(self):
        controller = new_controller("empty")
        start_new(controller, "naver")
        tone = bf.SPEC["tone"].choices[0]
        controller.open_custom("tone")
        controller.edit("tone", "내가 쓴 문체")
        controller.choose_option("tone", tone)
        controller.choose_option("tone", tone)
        self.assertEqual(fields_of(controller)["tone"]["value"], "", "같은 보기를 다시 누르면 비운다")
        controller.open_custom("tone")
        self.assertEqual(fields_of(controller)["tone"]["value"], "내가 쓴 문체", "칩을 다시 눌러 비운 뒤에도 쓴 글을 되살린다")

    def test_nothing_is_remembered_for_blank_words_for_a_word_that_is_itself_a_choice_and_other_words_are_never_overwritten(self):
        controller = new_controller("empty")
        key = start_new(controller, "naver")
        first, second = bf.SPEC["tone"].choices[:2]
        controller.open_custom("tone")
        controller.edit("tone", "   ")
        controller.choose_option("tone", first)
        controller.open_custom("tone")
        controller.edit("tone", second)                                                          # 보기와 같은 글을 손으로 쳤다
        controller.choose_option("tone", first)
        self.assertEqual(controller.custom_typed, {}, "빈 글과 보기와 같은 글은 기억하지 않는다 — 보기 자체가 되살린다")
        controller.open_custom("tone")
        controller.edit("tone", "내가 쓴 문체")
        controller.choose_option("tone", first)
        controller.edit("tone", "다른 길로 들어온 글")                                              # 어떤 길로든 칸에 다른 글이 있으면
        controller.open_custom("tone")
        self.assertEqual(controller.values(key)["tone"], "다른 길로 들어온 글", "되살리다가 있는 글을 덮어쓰지 않는다")
        self.assertEqual(controller.custom_typed, {(key, "tone"): "내가 쓴 문체"}, "기억은 남는다")

    def test_the_remembered_words_count_as_unsaved_input_and_a_revert_forgets_them(self):
        controller = new_controller("empty")
        key = start_new(controller, "naver")
        self.assertFalse(controller.has_unsaved(), "미리 넣은 이름뿐이면 입력이 아니다")
        tone = bf.SPEC["tone"].choices[0]
        controller.open_custom("tone")
        controller.edit("tone", "내가 쓴 문체")
        controller.choose_option("tone", tone)
        controller.choose_option("tone", tone)
        self.assertNotIn("tone", controller.dirty_names(key), "문체 칸의 값은 처음과 같다(칩으로 비웠다)")
        self.assertEqual(controller._typed_names(key), {"tone"}, "그래도 기억해 둔 글은 사용자가 친 입력이다")
        self.assertTrue(controller.has_unsaved() and controller.surface_unsaved(), "앱을 닫을 때·첫 화면으로 갈 때 확인이 뜬다")
        self.assertIsNotNone(controller.close_dialog())
        self.assertTrue(controller.revert())
        self.assertEqual(controller.custom_typed, {}, "되돌리면 기억도 지운다")
        self.assertFalse(controller.has_unsaved())

    def test_the_memory_is_per_blog_and_a_second_blog_never_gets_the_text_of_the_first(self):
        controller = new_controller("empty")
        first = start_new(controller, "naver")
        second = start_new(controller, "naver")
        self.assertEqual((first, second), ("naver_a", "naver_b"))
        choice = bf.SPEC["tone"].choices[0]
        controller.select(first)
        controller.open_custom("tone")
        controller.edit("tone", "내가 쓴 문체")
        controller.choose_option("tone", choice)
        controller.select(second)
        controller.open_custom("tone")
        self.assertEqual(fields_of(controller)["tone"]["value"], "", "다른 블로그의 칸에는 되살아나지 않는다")
        controller.select(first)
        controller.open_custom("tone")
        self.assertEqual(fields_of(controller)["tone"]["value"], "내가 쓴 문체", "원래 블로그로 돌아와 열면 되살아난다")

    def test_the_memory_follows_the_form_when_it_moves_to_another_free_slot(self):
        controller = new_controller("empty")
        first = start_new(controller, "naver")
        controller.edit("blog_ref", "example-new-blog")
        controller.open_custom("tone")
        controller.edit("tone", "내가 쓴 문체")
        controller.choose_option("tone", bf.SPEC["tone"].choices[0])
        self.assertEqual(controller.custom_typed, {(first, "tone"): "내가 쓴 문체"})
        fill_elsewhere(controller, first, display_name="다른 쪽 블로그", blog_ref="example-other-blog", alias="다른 쪽 별명", intro="다른 쪽 소개")
        self.assertEqual(drive(controller, controller.start_save), ("started", "failed", True), "낡은 판이라 서비스가 첫 저장을 거절한다")
        load(controller)                                                                         # 셸이 하듯 최신 내용을 다시 읽는다 — 입력은 같은 종류의 다른 빈 자리로 옮겨 간다
        moved = controller.selected
        self.assertNotEqual(moved, first)
        self.assertEqual(controller.custom_typed, {(moved, "tone"): "내가 쓴 문체"}, "기억도 옮겨 간 폼으로 따라간다(남의 블로그에는 남지 않는다)")
        controller.open_custom("tone")
        self.assertEqual(fields_of(controller)["tone"]["value"], "내가 쓴 문체", "옮겨 간 폼에서도 쓴 글이 되살아난다")

    def test_the_memory_of_a_blog_emptied_elsewhere_goes_away_even_when_nothing_else_was_edited(self):
        controller = new_controller()
        fill_elsewhere(controller, "naver_b", tone="")
        load(controller)                                                                         # 문체가 빈 저장된 블로그 — 칩으로 비운 뒤의 칸 값이 저장된 값과 같아진다
        controller.select("naver_b")
        choice = bf.SPEC["tone"].choices[0]
        controller.open_custom("tone")
        controller.edit("tone", "내가 쓴 문체")
        controller.choose_option("tone", choice)
        controller.choose_option("tone", choice)
        self.assertFalse(controller.drafts.get("naver_b"), "시험 조건: 고친 칸이 하나도 남지 않았다 — 기억만 남아 있다")
        self.assertEqual(controller.custom_typed, {("naver_b", "tone"): "내가 쓴 문체"})
        controller.provider.clear_blog("naver_b", str(controller.provider.revision), SAFE, NEVER)               # 다른 곳이 그 블로그를 지웠다
        load(controller)
        self.assertNotIn("naver_b", controller.listed_keys())
        self.assertEqual(controller.custom_typed, {}, "카드가 사라진 블로그의 기억은 남지 않는다 — 다음 새 블로그 폼에 되살아나지 않는다")

    def test_a_dangling_memory_for_a_slot_with_no_card_and_no_other_input_is_dropped_on_reload(self):
        """고친 칸·'고쳤다' 표시가 하나도 없이 기억만 남은 슬롯(카드도 새 블로그 폼도 아니다)은 다시 읽을 때 정리된다 — 그 슬롯에 다음 새 블로그가 열려도 남의 글이 되살아나지 않는다."""
        controller = new_controller()
        load(controller)
        self.assertNotIn("blogger_en", controller.listed_keys())
        controller.custom_typed[("blogger_en", "tone")] = "남은 글"                                   # 다른 입력 상태는 하나도 없다
        self.assertEqual((controller.drafts, controller.touched, controller.custom_open), ({}, {}, set()))
        load(controller)
        self.assertEqual(controller.custom_typed, {})


if __name__ == "__main__":
    unittest.main()
