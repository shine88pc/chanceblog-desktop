"""고정 레퍼런스 글감 링크의 어댑터(`ui/reference_links_adapter.py`, 결정 D-1191) 시험 — 진짜 서비스를 임시 데이터 폴더에서 돌린다(네트워크·실제 시크릿 없음, PySide6 없음).
어댑터가 서비스를 화면이 아는 모양으로 바꾸고, 거절을 고정 문장으로만 알리며(경로·별칭·주소가 없다), 화면 규칙(`ReferenceLinksBoard`)과 이어져 한 바퀴(읽기·더하기·고치기·지우기)가 도는지 본다."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import service_support as ss  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.ui import reference_links_adapter as adapter  # noqa: E402
from chanceblog_desktop.ui.core import reference_links as core  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

SOURCE = ROOT / "src" / "chanceblog_desktop" / "ui" / "reference_links_adapter.py"
MARK_ALIAS, MARK_URL = "UNIQ-ALIAS-ad5k", "https://example.com/UNIQ-PATH-ad7m"


class AdapterCase(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="reflinks-adapter-")
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name).resolve()
        self.ctx = ss.make_ctx(self.tmp, clock=ss.Clock(), repo="")
        self.provider = adapter.ServiceReferenceLinksProvider(None, context_factory=lambda data_dir=None: self.ctx)


class ProviderTest(AdapterCase):
    def test_the_provider_round_trips_through_the_real_service(self):
        links = self.provider.list_links()
        self.assertEqual([(link.link_id, link.alias) for link in links], [("seedlink", "로컬 고정 레퍼런스")])
        added = self.provider.add("공식 뉴스", "https://example.com/news")
        self.assertEqual((added.alias, added.url), ("공식 뉴스", "https://example.com/news"))
        updated = self.provider.update(added.link_id, "공식 자료", "https://example.com/docs")
        self.assertEqual((updated.alias, updated.url), ("공식 자료", "https://example.com/docs"))
        self.provider.delete(added.link_id)
        self.assertEqual([link.link_id for link in self.provider.list_links()], ["seedlink"])

    def test_refusals_are_fixed_sentences_without_path_alias_or_url(self):
        cases = (lambda: self.provider.add("", MARK_URL), lambda: self.provider.add(MARK_ALIAS, "ftp://example.com/x"), lambda: self.provider.add(MARK_ALIAS + "가" * 50, MARK_URL),
                 lambda: self.provider.update("zzzzzzzz", MARK_ALIAS, MARK_URL), lambda: self.provider.delete("zzzzzzzz"), lambda: self.provider.add("로컬 고정 레퍼런스", MARK_URL))
        for call in cases:
            try:
                call()
            except core.ReferenceLinksRefusal as refusal:
                shown = refusal.message + repr(refusal) + repr(refusal.args)
                for marker in (MARK_ALIAS, MARK_URL, "zzzzzzzz", str(self.tmp)):
                    self.assertNotIn(marker, shown)
                self.assertIsNone(refusal.__context__)
                self.assertIsNone(refusal.__cause__)
                self.assertTrue(refusal.message)
            else:
                self.fail("거절되지 않았다")

    def test_folder_problems_become_a_fixed_sentence(self):
        def broken(data_dir=None):
            raise AppError("DATA_DIR_UNSAFE", {"경로": str(self.tmp)})
        provider = adapter.ServiceReferenceLinksProvider(None, context_factory=broken)
        with self.assertRaises(core.ReferenceLinksRefusal) as caught:
            provider.list_links()
        self.assertEqual(caught.exception.message, T["reflink_fail_folder"])
        self.assertNotIn(str(self.tmp), caught.exception.message)

    def test_the_board_round_trips_on_the_real_provider(self):
        board = core.ReferenceLinksBoard(self.provider)
        self.assertTrue(board.begin())
        board.start_new()
        self.assertTrue(board.save(MARK_ALIAS, MARK_URL))
        self.assertEqual([link.alias for link in board.links], ["로컬 고정 레퍼런스", MARK_ALIAS])
        board.start_new()
        self.assertFalse(board.save("로컬 고정 레퍼런스", "https://example.com/other"))
        self.assertTrue(board.message)
        self.assertNotIn(MARK_ALIAS, board.message)
        self.assertTrue(board.ask_delete(board.links[1].link_id))
        self.assertTrue(board.delete_confirmed())
        self.assertEqual([link.alias for link in board.links], ["로컬 고정 레퍼런스"])


class SourceRulesTest(unittest.TestCase):
    def test_the_adapter_only_calls_the_service_and_never_opens_files_itself(self):
        text = SOURCE.read_text(encoding="utf-8")
        for word in ("open(", "write_text", "write_bytes", "unlink", "subprocess", "socket", "urllib", "webbrowser"):
            self.assertNotIn(word, text)
        for name in ("list_links", "add_link", "update_link", "delete_link"):
            self.assertIn(f"service.{name}", text)

    def test_every_refusal_drops_the_calling_trace(self):
        text = SOURCE.read_text(encoding="utf-8")
        self.assertIn("error.__traceback__ = None", text)
        self.assertIn("raise ReferenceLinksRefusal(message)", text)


if __name__ == "__main__":
    unittest.main()
