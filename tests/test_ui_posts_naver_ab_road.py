"""네이버 A·B 두 블로그를 같은 글로 끝까지 가는 길의 끝-끝 시험 — 글 검토 화면의 실제 공급자(`ui/posts_adapter.py`) + **진짜 서비스** + 임시 데이터 폴더(네트워크·git·실제 키 없음).
릴리스 점검표 7번 끝-끝 대조에서 찾은 빈 곳을 메운다(N7CHECK, 결정 D-912). 기존 시험은 하나도 약하게 하지 않았다.

이미 있는 시험: 서비스 시험(`test_service_naver_1b`)은 블로그마다 따로 준 선택 항목(제목·태그)으로 A·B 가 안 섞임을, 어댑터 시험(`test_ui_posts_1b_adapter`)은 두 블로그의 **기본 태그**만 다른 프로필로
태그·플랫폼이 안 섞임을 지킨다. 제목 길이·문단 길이·AI 활용 고지문 같은 프로필 값이 **제목과 본문**에 미치는 영향은 만드는 쪽 시험(`test_render_naver`)에만 있었다.
빠진 것: 같은 글을 서로 다른 두 프로필(제목 길이 상한·문단 길이 상한·AI 활용 고지문·기본 태그·표시명이 다르다)로 각각 검토했을 때 제목·본문·태그가 **각자 프로필대로** 만들어지고 서로 섞이지 않으며,
한쪽을 다시 검토하거나 승인을 거둬도 다른 쪽의 저장된 패키지가 그대로인지를 화면 어댑터 끝에서 보는 것.
지키는 것:
  1) A·B 각각 독립 패키지 — 제목(A 는 길이 상한에서 잘리고 B 는 그대로)·본문(각자의 고지문이 붙고 상대의 고지문은 없다 · 문단 나눔이 다르다)·태그가 프로필대로이고 복사용 글에도 상대 것이 없다.
  2) 한쪽을 다시 검토하거나 승인을 거둬도 다른 쪽의 저장된 패키지는 한 글자도 바뀌지 않는다(복사 표시·발행 주소 기록도 한쪽만 옮긴다).
  3) 서비스에 저장된 패키지의 `profile_key` 가 각 블로그의 것이다.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_support as ss  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.content.profiles import NaverProfile  # noqa: E402
from chanceblog_desktop.service import review  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import posts  # noqa: E402

SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
A, B = posts.NAVER_A, posts.NAVER_B
TITLE = "에너지 절약 습관을 들이는 쉬운 방법"
DISCLOSURE_A = "에이 블로그는 이 글을 쓰는 데 AI 의 도움을 받았습니다."
DISCLOSURE_B = "비 블로그는 이 글에 AI 활용 사실을 밝혀 둡니다."
URL_A, URL_B = "https://blog.naver.com/exampleaaa/223000000001", "https://blog.naver.com/examplebbb/223000000002"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = ss.make_ctx(self.tmp.name, repo="")
        self.ctx.settings.save_naver_profile(NaverProfile("naver_a", "블로그 에이", "https://blog.naver.com/exampleaaa", default_tags=("생활",), min_chars=10, max_chars=20000,
                                                          max_title_chars=8, paragraph_max_chars=60, disclosure=DISCLOSURE_A))
        self.ctx.settings.save_naver_profile(NaverProfile("naver_b", "블로그 비", "https://blog.naver.com/examplebbb", default_tags=("정보",), min_chars=10, max_chars=20000,
                                                          max_title_chars=60, paragraph_max_chars=400, disclosure=DISCLOSURE_B))
        self.provider = posts_adapter.ServicePostsProvider(context_factory=lambda data_dir=None: self.ctx)

    def new_post(self):
        return self.provider.import_post(posts.ImportRequest("markdown", TITLE, ss.ko_text()), SAFE, NEVER).detail.project_id

    def review_post(self, project_id, platform):
        return self.provider.review_post(posts.ReviewRequest(project_id, platform, None), SAFE, NEVER)

    def approve(self, project_id, platform, ack=False):
        return self.provider.approve_post(posts.ApproveRequest(project_id, platform, 1, ack), SAFE, NEVER)

    def both_ready(self):
        project_id = self.new_post()
        self.review_post(project_id, A)
        self.approve(project_id, A)
        self.review_post(project_id, B)
        detail = self.approve(project_id, B, ack=True).detail                 # 같은 글이라 많이 비슷하다 — 알고도 승인(센 확인창을 거친 요청)
        return project_id, detail

    def stored(self, project_id, blog):
        return review.read_naver_package(self.ctx.reading_only(), project_id, blog)


class NaverAbRoadTest(Base):
    def test_the_same_post_gives_each_blog_its_own_title_body_and_tags(self):
        _project_id, detail = self.both_ready()
        first, second = detail.package(A), detail.package(B)
        self.assertEqual((first.platform, second.platform), ("naver_a", "naver_b"))
        self.assertTrue(len(first.title) <= 8 and first.title.endswith("…") and first.title != TITLE, first.title)             # A 는 제목 길이 상한(8자)에서 잘린다
        self.assertEqual(second.title, TITLE)                                                                                # B 는 상한(60자) 안이라 그대로다
        self.assertEqual((first.tags, second.tags), ("#생활", "#정보"))
        self.assertIn(DISCLOSURE_A, first.body)
        self.assertNotIn(DISCLOSURE_B, first.body)
        self.assertIn(DISCLOSURE_B, second.body)
        self.assertNotIn(DISCLOSURE_A, second.body)
        self.assertGreater(first.paragraphs, second.paragraphs, "A 는 문단 길이 상한(60자)이 작아 같은 글을 더 짧게 나눈다")

    def test_the_copy_text_of_each_blog_carries_only_its_own_values(self):
        _project_id, detail = self.both_ready()
        first, second = detail.package(A), detail.package(B)
        self.assertIn("[제목]\n" + first.title + "\n", first.copy_text)
        self.assertIn("[제목]\n" + TITLE + "\n", second.copy_text)
        for text, mine, other_tag, other_note in ((first.copy_text, DISCLOSURE_A, "#정보", DISCLOSURE_B), (second.copy_text, DISCLOSURE_B, "#생활", DISCLOSURE_A)):
            self.assertIn(mine, text)
            self.assertNotIn(other_note, text)
            self.assertNotIn(other_tag, text)
        self.assertTrue(any("블로그 에이" in item for item in first.checklist) and not any("블로그 비" in item for item in first.checklist))
        self.assertTrue(any("블로그 비" in item for item in second.checklist) and not any("블로그 에이" in item for item in second.checklist))
        self.assertTrue(any(item.startswith("제목이 ") for item in first.warnings), "A 의 제목이 잘렸다는 주의는 A 에만 있다")
        self.assertFalse(any(item.startswith("제목이 ") for item in second.warnings))

    def test_the_stored_packages_name_their_own_blog_and_a_fresh_read_gives_the_same_cards(self):
        project_id, detail = self.both_ready()
        self.assertEqual((self.stored(project_id, "naver_a").package.profile_key, self.stored(project_id, "naver_b").package.profile_key), ("naver_a", "naver_b"))
        loaded = self.provider.load_post(project_id, SAFE, NEVER)
        self.assertEqual((loaded.package(A), loaded.package(B)), (detail.package(A), detail.package(B)))

    def test_reviewing_one_blog_again_or_revoking_it_leaves_the_other_blogs_stored_package_untouched(self):
        project_id, _detail = self.both_ready()
        a_before = self.stored(project_id, "naver_a")
        self.provider.revoke_post(posts.RevokeRequest(project_id, B), SAFE, NEVER)
        self.assertEqual(self.stored(project_id, "naver_a"), a_before)
        self.review_post(project_id, B)                                                # B 를 다시 검토해도 A 의 저장된 패키지는 같다
        self.assertEqual(self.stored(project_id, "naver_a"), a_before)
        self.assertEqual(self.provider.load_post(project_id, SAFE, NEVER).platform(B).status, st.REVIEW_REQUIRED)
        self.assertEqual(self.provider.load_post(project_id, SAFE, NEVER).package(A).title, a_before.package.title)             # 화면의 A 카드도 저장된 A 패키지 그대로다

    def test_the_copy_mark_and_the_published_address_move_only_the_blog_they_name(self):
        project_id, _detail = self.both_ready()
        self.provider.mark_copied(posts.CopiedRequest(project_id, A, True), SAFE, NEVER)
        loaded = self.provider.load_post(project_id, SAFE, NEVER)
        self.assertEqual((loaded.platform(A).status, loaded.platform(B).status), (st.COPY_COMPLETED, st.READY_TO_COPY))
        self.assertEqual((loaded.package(A).tags, loaded.package(B).tags), ("#생활", "#정보"))          # A 만 복사함이 됐어도 두 카드는 각자의 패키지다
        self.provider.record_published(posts.RecordRequest(project_id, A, URL_A), SAFE, NEVER)
        loaded = self.provider.load_post(project_id, SAFE, NEVER)
        self.assertEqual((loaded.platform(A).status, loaded.platform(A).published_url), (st.PUBLISHED_MANUAL, URL_A))
        self.assertEqual((loaded.platform(B).status, loaded.platform(B).published_url), (st.READY_TO_COPY, ""))
        self.assertEqual(loaded.package(B).tags, "#정보")                                             # 발행한 A 는 카드에 패키지가 더 없고(복사 단계가 끝났다) B 는 그대로다
        self.provider.mark_copied(posts.CopiedRequest(project_id, B, True), SAFE, NEVER)
        self.provider.record_published(posts.RecordRequest(project_id, B, URL_B), SAFE, NEVER)
        loaded = self.provider.load_post(project_id, SAFE, NEVER)
        self.assertEqual((loaded.platform(A).published_url, loaded.platform(B).published_url), (URL_A, URL_B))


if __name__ == "__main__":
    unittest.main()
