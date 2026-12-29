"""초안 작성 화면의 고정 레퍼런스 고르기(결정 D-1191) — 컨트롤러 시험(PySide6 없음).
별칭 칩을 누르면 그 링크의 주소가 기존 `참고 URL` 칸(초안 메모리의 `fields`)에 줄 하나로 들어가거나 빠지고, 고르지 않으면 예전 그대로인지 본다."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from test_ui_drafts_core import GENERIC, drive, made_from  # noqa: E402
from chanceblog_desktop.ui.core import reference_links as core  # noqa: E402
from chanceblog_desktop.ui.core.draft_rules import options_dict  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

SEED = core.SavedLink(*core.FAKE_SEED)
NEWS = core.SavedLink("aaaa1111", "공식 뉴스", "https://example.com/news")


class RefLinksControllerTest(unittest.TestCase):
    def test_without_saved_links_the_options_are_unchanged(self):
        controller = made_from(GENERIC)
        vm = controller.options_vm()
        self.assertEqual(vm["ref_links"]["chips"], [])
        self.assertEqual(vm["ref_links"]["empty"], T["drf_refs_empty"])
        self.assertNotIn("urls", controller.fields)
        self.assertFalse(controller.options_pending())

    def test_a_chip_adds_and_removes_its_url_in_the_urls_field_only(self):
        controller = made_from(GENERIC)
        controller.set_ref_links((SEED, NEWS))
        vm = controller.options_vm()
        self.assertEqual([chip["label"] for chip in vm["ref_links"]["chips"]], ["예시 블로그", "공식 뉴스"])
        self.assertEqual([chip["active"] for chip in vm["ref_links"]["chips"]], [False, False])
        self.assertEqual(controller.toggle_ref_link(SEED.link_id), "added")
        self.assertEqual(controller.fields["urls"], SEED.url)
        self.assertEqual(options_dict(controller.fields), {"urls": SEED.url})
        vm = controller.options_vm()
        self.assertEqual([chip["active"] for chip in vm["ref_links"]["chips"]], [True, False])
        self.assertFalse(controller.options_pending(), "참고 URL 은 본문에 바로 반영된다 — 다시 만들기를 기다리지 않는다")
        self.assertIn(SEED.url, controller.body)
        self.assertIn("참고한 자료", controller.body)
        self.assertEqual(controller.toggle_ref_link(NEWS.link_id), "added")
        self.assertEqual(controller.fields["urls"], SEED.url + "\n" + NEWS.url)
        self.assertEqual(controller.toggle_ref_link(SEED.link_id), "removed")
        self.assertEqual(controller.fields["urls"], NEWS.url)
        self.assertEqual(controller.toggle_ref_link(NEWS.link_id), "removed")
        self.assertEqual(controller.fields["urls"], "")
        self.assertEqual(options_dict(controller.fields), {})

    def test_a_user_typed_url_is_not_duplicated_and_toggling_removes_the_line(self):
        controller = made_from(GENERIC)
        controller.set_ref_links((SEED, NEWS))
        controller.set_option("urls", "https://other.example/x\n" + SEED.url)
        self.assertEqual(controller.toggle_ref_link(SEED.link_id), "removed")
        self.assertEqual(controller.fields["urls"], "https://other.example/x")
        controller.set_option("urls", "https://other.example/x")
        self.assertEqual(controller.toggle_ref_link(SEED.link_id), "added")
        self.assertEqual(controller.fields["urls"], "https://other.example/x\n" + SEED.url)

    def test_the_url_field_line_limit_is_kept_with_a_fixed_notice(self):
        controller = made_from(GENERIC)
        controller.set_ref_links((SEED,))
        lines = "\n".join(f"https://example.com/{number}" for number in range(core.MAX_URLS))
        controller.set_option("urls", lines)
        self.assertEqual(controller.toggle_ref_link(SEED.link_id), "limit")
        self.assertEqual(controller.fields["urls"], lines)
        vm = controller.options_vm()
        self.assertEqual(vm["ref_links"]["notice"], T["drf_refs_limit"])
        self.assertEqual(vm["ref_links"]["chips"][0]["active"], False)

    def test_an_unknown_chip_does_nothing(self):
        controller = made_from(GENERIC)
        controller.set_ref_links((SEED,))
        self.assertEqual(controller.toggle_ref_link("zzzzzzzz"), "missing")
        self.assertNotIn("urls", controller.fields)

    def test_the_selection_goes_into_the_remade_draft_and_is_not_persisted_to_saved_links(self):
        controller = made_from(GENERIC)
        controller.set_ref_links((SEED,))
        self.assertEqual(controller.toggle_ref_link(SEED.link_id), "added")
        self.assertIsNotNone(controller.regen_dialog())                   # 반영하지 않은 글이 있어 확인창이 먼저다
        drive(controller, controller.start_regenerate)
        self.assertEqual(controller.result.options.get("urls"), SEED.url)
        self.assertTrue(controller.options_vm()["ref_links"]["chips"][0]["active"])
        self.assertFalse(controller.options_pending())
        self.assertEqual(len(controller.ref_links), 1)                    # 고르기는 고정 레퍼런스 목록을 바꾸지 않는다

    def test_a_new_draft_starts_with_no_selection(self):
        controller = made_from(GENERIC)
        controller.set_ref_links((SEED,))
        controller.toggle_ref_link(SEED.link_id)
        controller.leave()
        controller.open_target(controller.target)
        drive(controller)
        self.assertNotIn("urls", controller.fields)


if __name__ == "__main__":
    unittest.main()
