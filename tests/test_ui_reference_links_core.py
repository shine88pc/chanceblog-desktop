"""고정 레퍼런스 글감 링크의 화면 쪽 규칙(`ui/core/reference_links.py`, 결정 D-1191) 시험 — PySide6 없이 돈다.
상수(서비스·`참고 URL` 칸과 같은 값)·참고 URL 칸 넣고 빼기·관리 대화상자 규칙(`ReferenceLinksBoard`)·가짜 공급자를 본다."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import draft_options  # noqa: E402
from chanceblog_desktop.service import reference_links as service  # noqa: E402
from chanceblog_desktop.ui.core import reference_links as core  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402


class ConstantsTest(unittest.TestCase):
    def test_limits_match_the_service_and_the_url_field(self):
        self.assertEqual(core.MAX_LINKS, service.MAX_LINKS)
        self.assertEqual(core.ALIAS_MAX, service.ALIAS_MAX)
        self.assertEqual(core.MAX_URL, service.MAX_URL)
        self.assertEqual(core.MAX_URL, draft_options.MAX_URL)
        self.assertEqual(core.MAX_URLS, draft_options.MAX_URLS)

    def test_the_fake_seed_uses_example_values_and_the_service_has_no_default_link(self):
        self.assertEqual(core.FAKE_SEED, ("seedlink", "예시 블로그", "https://example.com"))
        self.assertFalse(hasattr(service, "default_link"))
        self.assertFalse(hasattr(service, "DEFAULT_ALIAS"))
        self.assertFalse(hasattr(service, "DEFAULT_URL"))

    def test_the_screen_texts_exist(self):
        for key in ("drf_refs_title", "drf_refs_note", "drf_refs_manage", "drf_refs_manage_a11y", "drf_refs_empty", "drf_refs_chip_a11y", "drf_refs_limit",
                    "reflink_title", "reflink_intro", "reflink_limits", "reflink_list_title", "reflink_list_empty", "reflink_row", "reflink_row_editing", "reflink_open", "reflink_delete",
                    "reflink_editor_new", "reflink_editor_edit", "reflink_alias_hint", "reflink_url_hint", "reflink_save", "reflink_new", "reflink_close", "reflink_delete_question",
                    "reflink_done_saved", "reflink_done_deleted", "reflink_fail_other", "reflink_fail_folder"):
            self.assertTrue(T[key], key)


class UrlTextTest(unittest.TestCase):
    URL_A, URL_B = "https://example.com/blog", "https://example.com/news"

    def test_add_has_and_remove_a_url_line(self):
        self.assertEqual(core.url_lines("  a  \n\n b "), ["a", "b"])
        self.assertFalse(core.has_url("", self.URL_A))
        added, state = core.add_url("", self.URL_A)
        self.assertEqual((added, state), (self.URL_A, "added"))
        same, state = core.add_url(added, self.URL_A)
        self.assertEqual((same, state), (added, "exists"))
        both, state = core.add_url(added, self.URL_B)
        self.assertEqual((both, state), (self.URL_A + "\n" + self.URL_B, "added"))
        self.assertTrue(core.has_url(both, self.URL_A))
        self.assertEqual(core.remove_url(both, self.URL_A), self.URL_B)
        self.assertEqual(core.remove_url(both, "https://nope.example/x"), both)

    def test_same_url_ignores_scheme_and_host_case_only(self):
        self.assertTrue(core.same_url("HTTPS://Example.COM/news", "https://example.com/news"))
        self.assertFalse(core.same_url("https://example.com/news", "https://example.com/news?x=1"))

    def test_add_respects_the_line_limit(self):
        lines = "\n".join(f"https://example.com/{number}" for number in range(core.MAX_URLS))
        self.assertEqual(core.add_url(lines, self.URL_A), (lines, "limit"))
        self.assertEqual(core.add_url(self.URL_A, self.URL_A), (self.URL_A, "exists"))     # 이미 있는 주소는 한도가 가득해도 exists

    def test_selected_ids_follows_the_lines(self):
        links = (core.SavedLink("aaaaaaaa", "가", self.URL_A), core.SavedLink("bbbbbbbb", "나", self.URL_B))
        self.assertEqual(core.selected_ids("", links), ())
        self.assertEqual(core.selected_ids("  " + self.URL_B + " \nhttps://other.example/x", links), ("bbbbbbbb",))
        self.assertEqual(core.selected_ids(self.URL_B + "\n" + self.URL_A, links), ("aaaaaaaa", "bbbbbbbb"))


class FakeProviderTest(unittest.TestCase):
    def test_the_fake_provider_round_trips_and_refuses(self):
        provider = core.FakeReferenceLinksProvider()
        self.assertEqual([link.link_id for link in provider.list_links()], ["seedlink"])
        added = provider.add("공식 뉴스", "https://example.com/news")
        self.assertEqual((added.alias, added.url), ("공식 뉴스", "https://example.com/news"))
        updated = provider.update(added.link_id, "공식 자료", "https://example.com/docs")
        self.assertEqual(updated.alias, "공식 자료")
        provider.delete(added.link_id)
        self.assertEqual([link.link_id for link in provider.list_links()], ["seedlink"])
        for call in (lambda: provider.add("", "https://example.com/a"), lambda: provider.add("예", "ftp://example.com/a"), lambda: provider.delete("zzzzzzzz")):
            with self.assertRaises(core.ReferenceLinksRefusal):
                call()
        self.assertEqual(provider.calls, ["list", "add", "update", "delete", "list", "add", "add", "delete"])


class BoardTest(unittest.TestCase):
    def board(self, **kwargs):
        self.provider = core.FakeReferenceLinksProvider(**kwargs)
        return core.ReferenceLinksBoard(self.provider)

    def test_begin_loads_rows_and_the_editor_is_ready(self):
        board = self.board()
        self.assertTrue(board.begin())
        vm = board.view()
        self.assertEqual(vm["title"], T["reflink_title"])
        self.assertEqual(len(vm["list"]["rows"]), 1)
        self.assertIn("예시 블로그", vm["list"]["rows"][0]["label"])
        self.assertEqual(vm["editor"]["heading"], T["reflink_editor_new"])
        self.assertFalse(vm["buttons"]["new"]["enabled"])
        self.assertFalse(vm["delete"]["open"])

    def test_new_save_update_and_delete(self):
        board = self.board()
        board.begin()
        board.start_new()
        self.assertTrue(board.save("공식 뉴스", "https://example.com/news"))
        self.assertEqual(board.notice, T["reflink_done_saved"])
        self.assertEqual(len(board.links), 2)
        editing = board.start_edit("seedlink")
        self.assertEqual((editing.alias, editing.url), ("예시 블로그", "https://example.com"))
        vm = board.view()
        self.assertEqual((vm["editor"]["alias_value"], vm["editor"]["url_value"]), ("예시 블로그", "https://example.com"))
        self.assertEqual(vm["editor"]["heading"], T["reflink_editor_edit"])
        self.assertTrue(vm["buttons"]["new"]["enabled"])
        self.assertTrue(board.save("예시", "https://example.com"))
        self.assertEqual([link.alias for link in board.links], ["예시", "공식 뉴스"])
        self.assertTrue(board.ask_delete("seedlink"))
        self.assertTrue(board.view()["delete"]["open"])
        board.cancel_delete()
        self.assertFalse(board.view()["delete"]["open"])
        self.assertTrue(board.ask_delete("seedlink"))
        self.assertTrue(board.delete_confirmed())
        self.assertEqual([link.alias for link in board.links], ["공식 뉴스"])
        self.assertIsNone(board.editing)
        self.assertEqual(board.notice, T["reflink_done_deleted"])

    def test_refusals_stay_as_fixed_sentences(self):
        board = self.board(refuse=())
        board.begin()
        self.assertFalse(board.save("", "https://example.com/a"))
        self.assertTrue(board.message)
        self.assertEqual(board.links, tuple(board.links))                 # 목록은 그대로
        self.assertEqual(len(board.links), 1)
        board.message = ""
        self.assertIsNone(board.start_edit("zzzzzzzz"))
        self.assertEqual(board.message, T["reflink_none_selected"])
        self.assertFalse(board.ask_delete("zzzzzzzz"))

        refusing = self.board(refuse=("list",))
        self.assertFalse(refusing.begin())
        self.assertTrue(refusing.failed)
        self.assertEqual(refusing.view()["list"]["failed"], T["reflink_list_failed"])
        self.assertEqual(refusing.links, ())

    def test_refusal_from_save_and_delete_is_shown(self):
        board = self.board(refuse=("add", "delete"))
        board.begin()
        self.assertFalse(board.save("공식 뉴스", "https://example.com/news"))
        self.assertEqual(board.message, "가짜 공급자의 고정 거절 문장이에요")
        self.assertTrue(board.ask_delete("seedlink"))
        self.assertFalse(board.delete_confirmed())
        self.assertEqual(board.message, "가짜 공급자의 고정 거절 문장이에요")
        self.assertEqual(len(board.links), 1)

    def test_close_clears_everything(self):
        board = self.board()
        board.begin()
        board.start_edit("seedlink")
        board.ask_delete("seedlink")
        board.close()
        self.assertEqual((board.links, board.editing, board.deleting, board.message, board.notice, board.loaded), ((), None, None, "", "", False))


if __name__ == "__main__":
    unittest.main()
