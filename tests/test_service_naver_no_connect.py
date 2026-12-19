"""연결·등록 없이 네이버 글쓰기·초안(복사 패키지)까지 — 등록 프로필이 없어도 검토→승인(복사 준비)→복사용 글 발급이 되고,
등록된 프로필이 있으면 기존 동작 그대로다. 가짜 블로그 주소·이름을 지어내 패키지에 넣지 않고, 태그가 없어도 막히지 않는다."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_support as ss  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.content.profiles import NaverProfile  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import naver_profiles, previews, projects, review  # noqa: E402


class NoConnectNaverTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = ss.make_ctx(Path(self.tmp.name), repo="")

    def test_without_any_registration_review_approve_and_copy_text_all_work(self):
        project_id = projects.new_project(self.ctx, "에너지 절약 습관", ss.ko_text()).project_id
        result = review.request_review(self.ctx, project_id, "naver_a")
        self.assertEqual(result.status, st.REVIEW_REQUIRED)
        package = result.naver.package
        self.assertEqual(package.tags, ())
        joined = package.body_text + "\n".join(package.checklist) + "\n".join(package.warnings)
        self.assertNotIn("blog.naver.com", joined, "지어낸 블로그 주소를 넣지 않는다")
        self.assertIn("아직 등록되지 않았어요", joined, "등록 안 된 상태를 정직하게 말한다")
        self.assertTrue(any("태그가 없어요" in line for line in package.warnings))
        self.assertEqual(review.grant_approval(self.ctx, project_id, "naver_a").status, st.READY_TO_COPY)
        issued = review.read_naver_package(self.ctx, project_id, "naver_a")
        self.assertIn("[제목]", issued.copy_text)
        self.assertIn("에너지 절약 습관", issued.copy_text)
        self.assertFalse(self.ctx.workspace.settings_path.exists(), "기본 프로필을 설정 파일에 저장하지 않는다")

    def test_with_a_registered_profile_the_package_is_the_same_as_before(self):
        ss.naver_profiles(self.ctx, both=False)
        project_id = projects.new_project(self.ctx, "에너지 절약 습관", ss.ko_text()).project_id
        package = review.request_review(self.ctx, project_id, "naver_a").naver.package
        self.assertEqual(package.tags, ("생활",))
        self.assertTrue(any("「블로그 에이」" in line for line in package.checklist))
        self.assertFalse(any("등록되지 않았어요" in line for line in package.warnings))
        self.assertEqual(naver_profiles.profile_or_default(self.ctx, "naver_a").blog_url, "https://blog.naver.com/exampleaaa")

    def test_the_default_profile_is_narrow_and_never_saved(self):
        default = NaverProfile.unregistered("naver_b")
        self.assertEqual((default.display_name, default.blog_url, default.registered), ("네이버 B", "", False))
        for build in (lambda: NaverProfile("naver_a", "내 블로그", "", registered=False),
                      lambda: NaverProfile("naver_a", "네이버 A", "https://blog.naver.com/exampleaaa", registered=False),
                      lambda: NaverProfile("naver_a", "블로그 에이", ""),
                      lambda: default.to_dict(),
                      lambda: NaverProfile.from_dict({"key": "naver_a", "display_name": "네이버 A", "blog_url": "", "registered": False})):
            with self.assertRaises(AppError):
                build()

    def test_preview_without_registration_builds_both_and_names_them_missing(self):
        project_id = projects.new_project(self.ctx, "에너지 절약 습관", ss.ko_text()).project_id
        shown = previews.preview_naver(self.ctx, project_id)
        self.assertEqual(([item.key for item in shown.items], shown.missing), (["naver_a", "naver_b"], ("naver_a", "naver_b")))


if __name__ == "__main__":
    unittest.main()
