"""블로그 추가 단계 실제 공급자 어댑터(UXREG-B)의 시험 — 기존 가짜 공급자 셋 위에 위임만 하는지 본다.

접속·실제 보관소 없이 돈다: 블로그·Blogger는 기존 가짜, 키 저장은 기록만 하는 가짜, 스위치 열림은 주입값이다.
비밀 값은 결과·기록에 남지 않고, 저장은 이름·blog_ref 만 채우고 나머지는 기본값이며, 자리가 차 있으면 덮어쓰지 않는다.
"""
from __future__ import annotations

import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.blog_wizard_adapter import ServiceWizardProvider  # noqa: E402
from chanceblog_desktop.ui.core import blog_wizard as bw  # noqa: E402
from chanceblog_desktop.ui.core.blogger import BloggerFailure  # noqa: E402
from chanceblog_desktop.ui.core.blogger_fake import FakeBloggerProvider  # noqa: E402
from chanceblog_desktop.ui.core.blogs import BlogFailure, FakeBlogsProvider  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobCancelled  # noqa: E402
from chanceblog_desktop.ui.core.keys import KeyFailure  # noqa: E402
from chanceblog_desktop.ui.core.open_state import OpenState  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

PROGRESS = lambda *args: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
CLIENT_ID = "1234567890-abcdefghijklmnopqrstuv.apps.googleusercontent.com"
CLIENT_SECRET = "GOCSPX" + "-example-secret-value-1234567890"


class FakeKeys:
    """키 저장 기록만 하는 가짜 — 받은 비밀 값은 이름만 적고 값은 적지 않는다."""

    def __init__(self, failure=None):
        self.calls = []
        self.failure = failure

    def add_key(self, purpose, provider, name, secret, terms_ack, progress, cancelled):
        self.calls.append((purpose, provider, name, sorted(secret.names()), terms_ack))
        if self.failure is not None:
            raise self.failure
        return None


def make(blogs=None, blogger=None, keys=None, opened=None):
    return ServiceWizardProvider(blogs=blogs or FakeBlogsProvider("empty"),
                                 blogger=blogger or FakeBloggerProvider(logged_in=("blogger_en",)),
                                 keys=keys or FakeKeys(),
                                 open_state_reader=lambda: opened or OpenState(blogger_input=True, blogger_login=True))


class RereadTest(unittest.TestCase):
    def test_world_from_existing_providers_without_connecting(self):
        blogs = FakeBlogsProvider("normal")                                  # 네이버 둘·Blogger 한글 등록됨
        blogger = FakeBloggerProvider(logged_in=("blogger_en",), entries=("blogger_en",))
        world = make(blogs, blogger).reread_state(bw.ReadStateRequest(), PROGRESS, NEVER)
        self.assertEqual(world.free["naver"], "")
        self.assertEqual(world.free["blogger"], "blogger_en")
        self.assertEqual(world.free["github"], "github_pages")
        self.assertEqual(world.keys, frozenset({"blogger_en"}))
        self.assertEqual(world.logins, frozenset({"blogger_en"}))
        self.assertEqual(world.refs["blogger_ko"], "example-blog-c")
        self.assertTrue(world.store_ok)
        self.assertTrue(world.connect_open)
        self.assertTrue(world.input_open)
        self.assertEqual(world.version, "1")
        self.assertTrue(world.sample)
        self.assertEqual(blogger.calls, [("load_state",)])                      # 상태 읽기뿐 — 로그인·목록·확인은 부르지 않았다

    def test_closed_switches_are_reported_not_opened(self):
        world = make(opened=OpenState()).reread_state(bw.ReadStateRequest(), PROGRESS, NEVER)
        self.assertFalse(world.connect_open)
        self.assertFalse(world.input_open)

    def test_cancelled_between_reads(self):
        with self.assertRaises(JobCancelled):
            make().reread_state(bw.ReadStateRequest(), PROGRESS, lambda: True)


class RegisterKeyTest(unittest.TestCase):
    def _file(self, payload):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "client.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def test_installed_file_goes_through_existing_key_path(self):
        keys = FakeKeys()
        path = self._file({"installed": {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET}})
        result = make(keys=keys).register_key(bw.KeyRequest("blogger_en", path), PROGRESS, NEVER)
        self.assertEqual(result.kind, "ok")
        self.assertEqual(keys.calls, [("blogger", "", "영문", ["client_id", "client_secret"], False)])
        self.assertNotIn(CLIENT_SECRET, repr(result))
        self.assertNotIn(CLIENT_SECRET, repr(keys.calls))

    def test_web_app_and_bad_files_keep_their_kind(self):
        keys = FakeKeys()
        web = self._file({"web": {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET}})
        self.assertEqual(make(keys=keys).register_key(bw.KeyRequest("blogger_ko", web), PROGRESS, NEVER).kind, "web_app")
        self.assertEqual(make(keys=keys).register_key(bw.KeyRequest("blogger_ko", ""), PROGRESS, NEVER).kind, "cancelled")
        self.assertEqual(keys.calls, [])                                     # 검사를 못 지난 파일은 저장 길에 닿지 않는다

    def test_duplicate_alias_is_store_failed_not_deleted(self):
        keys = FakeKeys(failure=KeyFailure(T["bg_fail_other"], code="KEY_DUPLICATE", kind="duplicate"))
        path = self._file({"installed": {"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET}})
        result = make(keys=keys).register_key(bw.KeyRequest("blogger_en", path), PROGRESS, NEVER)
        self.assertEqual(result.kind, "store_failed")
        self.assertNotIn(CLIENT_SECRET, repr(result))


class DelegateTest(unittest.TestCase):
    def test_login_success_and_reason_mapping(self):
        blogger = FakeBloggerProvider()
        provider = make(blogger=blogger)
        opened = []
        result = provider.login(bw.WizardLoginRequest("blogger_en", lambda url: opened.append(url) or True), PROGRESS, NEVER)
        self.assertEqual(result.kind, "ok")
        blogger.fail_next["login"] = BloggerFailure(T["bg_reason_denied"], code="LOGIN_FAILED", kind="auth")
        result = provider.login(bw.WizardLoginRequest("blogger_en", lambda url: True), PROGRESS, NEVER)
        self.assertEqual((result.kind, result.reason), ("failed", "denied"))
        blogger.fail_next["login"] = BloggerFailure(T["bg_fail_other"], code="KEY_AUTH_FAILED", kind="auth")
        result = provider.login(bw.WizardLoginRequest("blogger_en", lambda url: True), PROGRESS, NEVER)
        self.assertEqual(result.reason, "key_wrong")

    def test_list_and_check_delegate(self):
        blogger = FakeBloggerProvider(logged_in=("blogger_en",))
        provider = make(blogger=blogger)
        listing = provider.list_blogs(bw.ReadStateRequest("blogger", "blogger_en"), PROGRESS, NEVER)
        self.assertTrue(listing.blogs)
        info = provider.check_blog(bw.WizardCheckRequest("blogger_en", True), PROGRESS, NEVER)
        self.assertTrue(info.blog_id)


class SaveTest(unittest.TestCase):
    def test_save_fills_name_and_ref_only(self):
        blogs = FakeBlogsProvider("empty")
        provider = make(blogs=blogs)
        result = provider.save_blog(bw.SaveBlogRequest("blogger_en", "예시 블로그", "1234567890", "1"), PROGRESS, NEVER)
        self.assertEqual(result.kind, "saved")
        slot = blogs.load_blogs(PROGRESS, NEVER).by_key()["blogger_en"]
        self.assertEqual((slot.display_name, slot.alias, slot.blog_ref), ("예시 블로그", "예시 블로그", "1234567890"))
        self.assertEqual(slot.intro, "")                                     # 나머지는 기본값 — 지어내지 않는다

    def test_content_only_slot_is_not_overwritten_with_defaults(self):
        blogs = FakeBlogsProvider("empty")
        blogs.slots["blogger_ko"] = dataclasses.replace(blogs.slots["blogger_ko"], alias="손으로 쓴 별명", intro="소개글")
        provider = make(blogs=blogs)
        with self.assertRaises(BlogFailure) as caught:
            provider.save_blog(bw.SaveBlogRequest("blogger_ko", "예시 블로그", "1234567890", "1"), PROGRESS, NEVER)
        self.assertEqual(caught.exception.kind, "conflict")
        slot = blogs.load_blogs(PROGRESS, NEVER).by_key()["blogger_ko"]
        self.assertEqual((slot.alias, slot.intro, slot.blog_ref), ("손으로 쓴 별명", "소개글", ""))

    def test_same_blog_with_rich_content_is_not_overwritten_but_plain_retry_is(self):
        blogs = FakeBlogsProvider("empty")
        blogs.slots["blogger_ko"] = dataclasses.replace(blogs.slots["blogger_ko"], display_name="예시 블로그", alias="예시 블로그",
                                                        blog_ref="1234567890", intro="소개글")
        provider = make(blogs=blogs)
        with self.assertRaises(BlogFailure):
            provider.save_blog(bw.SaveBlogRequest("blogger_ko", "예시 블로그", "1234567890", "1"), PROGRESS, NEVER)
        blogs.slots["blogger_ko"] = dataclasses.replace(blogs.slots["blogger_ko"], intro="")
        result = provider.save_blog(bw.SaveBlogRequest("blogger_ko", "예시 블로그", "1234567890", "1"), PROGRESS, NEVER)
        self.assertIn(result.kind, ("saved", "unchanged"))

    def test_occupied_slot_is_not_overwritten(self):
        blogs = FakeBlogsProvider("normal")                                  # blogger_ko 에 example-blog-c
        provider = make(blogs=blogs)
        with self.assertRaises(BlogFailure) as caught:
            provider.save_blog(bw.SaveBlogRequest("blogger_ko", "다른 블로그", "9999999999", "1"), PROGRESS, NEVER)
        self.assertEqual(caught.exception.kind, "conflict")
        slot = blogs.load_blogs(PROGRESS, NEVER).by_key()["blogger_ko"]
        self.assertEqual(slot.blog_ref, "example-blog-c")


if __name__ == "__main__":
    unittest.main()
