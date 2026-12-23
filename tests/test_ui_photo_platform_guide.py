"""플랫폼별 사진 안내 통일 시험 — 문구는 photo_text 한 곳, 검토·Blogger·사진 화면이 같은 표를 쓴다."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core.photo_text import PHOTO_PLATFORM_GUIDE  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402


class PhotoPlatformGuideTest(unittest.TestCase):
    def test_each_platform_has_one_guide_line(self):
        self.assertIn("직접 올려", T[PHOTO_PLATFORM_GUIDE["naver"][0]])
        self.assertIn("보내지 않아요", T[PHOTO_PLATFORM_GUIDE["blogger"][0]])
        self.assertIn("https 주소가 필요해요", T[PHOTO_PLATFORM_GUIDE["pages"][0]])

    def test_blogger_and_pages_checklists_use_same_shape(self):
        for platform in ("blogger", "pages"):
            for key in PHOTO_PLATFORM_GUIDE[platform][1:]:
                self.assertTrue(T[key].startswith("- [ ] "), (platform, key))

    def test_copy_gate_names_naver_premise(self):
        self.assertTrue(T["pho_upload_tail"].startswith("네이버에 붙여 넣을 때"))

    def test_photo_screen_summary_and_backup_exclusion(self):
        self.assertIn("네이버", T["pho_platform_summary"])
        self.assertIn("Blogger", T["pho_platform_summary"])
        self.assertIn("Pages", T["pho_platform_summary"])
        self.assertIn("백업에 담기지 않아요", T["pho_backup_excluded"])


if __name__ == "__main__":
    unittest.main()
