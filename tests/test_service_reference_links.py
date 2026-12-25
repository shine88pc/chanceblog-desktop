"""고정 레퍼런스 글감 링크(`service/reference_links.py` — 화면 없음, 결정 D-1191) 시험. **전부 임시 폴더**(이 PC 의 실제 데이터 폴더는 읽지도 쓰지도 않는다). 네트워크·실제 시크릿 없이 돈다.

지키는 것:
  1) 기본 링크 — 파일이 없으면 접수된 `쁘띠엘의 작은세상`(`https://m.blog.naver.com/yamyam0429`) 하나를 보여 주고, 읽기만 하는 길은 파일을 만들지 않는다.
     처음으로 고치거나 지우거나 더하면 파일이 생기고, 그 뒤에는 파일 내용 그대로다(기본 링크를 지우면 빈 목록이 저장되어 다시 나타나지 않는다).
  2) 한도 — 링크 30개(31번째는 거절)·별칭 1–40자(공백만·제어 문자·겹침 거절)·주소 300자 이하·같은 주소 두 번 거절.
  3) 주소 검증 — http·https 공개 주소만(javascript:·ftp:·file:·mailto:·data:·로그인 정보·숫자 IP·localhost·내부망·키 모양·비밀 질의 인자 거절). 앱은 주소를 열지 않는다.
  4) 원자적 저장 — 이름 바꾸기·디스크 쓰기가 실패해도 옛 파일이 그대로이고 오류에 경로가 없다. 깨진 파일·링크 파일은 덮어쓰지 않는다.
  5) 삭제 정확성 — 확인(`confirmed=True`)이 있어야 하고, 없는 번호·틀린 모양 번호는 거절한다.
  6) 별칭·주소·경로가 오류·예외에 되풀이되지 않는다.
"""
import dataclasses
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import service_support as ss  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import reference_links as links  # noqa: E402

SOURCE = ROOT / "src" / "chanceblog_desktop" / "service" / "reference_links.py"
UNIQ_ALIAS = "UNIQ-ALIAS-k3x9"
UNIQ_URL = "https://example.com/UNIQ-PATH-m4z8"


def channels(error):
    return " ".join(str(value) for value in (str(error), repr(error), repr(error.args), repr(error.slots), error.detail, error.log_line(), error.rendered().message, error.rendered().action))


class Case(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="reflinks-service-")
        self.addCleanup(holder.cleanup)
        self.tmp = Path(os.path.realpath(holder.name))
        self.ctx = ss.make_ctx(self.tmp, clock=ss.Clock(), repo="")

    def path(self):
        return links.file_path(self.ctx)

    def error(self, call):
        with self.assertRaises(AppError) as caught:
            call()
        return caught.exception


class DefaultTest(Case):
    def test_the_default_link_is_shown_without_creating_a_file(self):
        listing = links.list_links(self.ctx)
        self.assertTrue(listing.seeded)
        self.assertEqual([(link.link_id, link.alias, link.url) for link in listing.links], [("seedlink", "쁘띠엘의 작은세상", "https://m.blog.naver.com/yamyam0429")])
        self.assertFalse(self.path().exists())
        self.assertFalse(listing.links[0].created_at == "")

    def test_the_first_write_persists_the_default_and_the_edit(self):
        changed = links.update_link(self.ctx, links.DEFAULT_ID, alias="쁘띠엘", url="https://m.blog.naver.com/yamyam0429")
        self.assertEqual((changed.alias, changed.created_at), ("쁘띠엘", links.DEFAULT_STAMP))
        self.assertTrue(self.path().is_file())
        again = links.list_links(self.ctx)
        self.assertFalse(again.seeded)
        self.assertEqual([link.alias for link in again.links], ["쁘띠엘"])

    def test_deleting_the_default_stays_deleted(self):
        links.delete_link(self.ctx, links.DEFAULT_ID, confirmed=True)
        self.assertTrue(self.path().is_file())
        again = links.list_links(self.ctx)
        self.assertFalse(again.seeded)
        self.assertEqual(again.links, ())
        self.assertEqual(links.list_links(self.ctx).links, ())


class RoundTripTest(Case):
    def test_add_update_list_delete_and_persist_across_contexts(self):
        added = links.add_link(self.ctx, alias="공식 뉴스", url="https://example.com/news")
        self.assertTrue(links.is_id(added.link_id))
        self.assertEqual((added.alias, added.url), ("공식 뉴스", "https://example.com/news"))
        self.assertEqual([link.alias for link in links.list_links(self.ctx).links], ["쁘띠엘의 작은세상", "공식 뉴스"])
        other = ss.make_ctx(self.tmp, clock=ss.Clock(), repo="")               # 다른 Context 로 다시 읽어도 남는다
        self.assertEqual([link.alias for link in links.list_links(other).links], ["쁘띠엘의 작은세상", "공식 뉴스"])
        updated = links.update_link(self.ctx, added.link_id, alias="공식 자료", url="https://example.com/docs")
        self.assertEqual((updated.alias, updated.url, updated.created_at), ("공식 자료", "https://example.com/docs", added.created_at))
        links.delete_link(self.ctx, added.link_id, confirmed=True)
        self.assertEqual([link.link_id for link in links.list_links(self.ctx).links], [links.DEFAULT_ID])

    def test_update_without_a_change_does_not_rewrite_the_file(self):
        added = links.add_link(self.ctx, alias="공식 뉴스", url="https://example.com/news")
        before = self.path().stat().st_mtime_ns
        same = links.update_link(self.ctx, added.link_id, alias="공식 뉴스", url="https://example.com/news")
        self.assertEqual(same, added)
        self.assertEqual(self.path().stat().st_mtime_ns, before)

    def test_http_and_https_are_accepted_and_everything_else_is_refused(self):
        self.assertEqual(links.add_link(self.ctx, alias="http 예", url="http://example.com/a").url, "http://example.com/a")
        for bad in ("ftp://example.com/a", "javascript:alert(1)", "file:///etc/passwd", "data:text/html,x", "mailto:a@example.com", "example.com/a", "//example.com/a",
                    "https://user:pw@example.com/", "https://localhost/a", "https://127.0.0.1/a", "https://intranet.local/a", "https://example.invalid/a", "https://example.com:99999/a",
                    "https://example.com/a b", "https://example.com/a\"b", "https://example.com/?token=abcdefghijklmnopqrstuv", "https://example.com/" + "a" * 300):
            before = self.path().read_bytes()
            error = self.error(lambda url=bad: links.add_link(self.ctx, alias="예", url=url))
            self.assertEqual(error.code, "CONTENT_INVALID", bad)
            self.assertEqual(self.path().read_bytes(), before, bad)

    def test_alias_rules(self):
        for bad in ("", "   ", "\u200b\u200b", "가" * 41, "줄\n바꿈", 3):
            error = self.error(lambda alias=bad: links.add_link(self.ctx, alias=alias, url="https://example.com/ok"))
            self.assertEqual(error.code, "CONTENT_INVALID", repr(bad))
        long_ok = "가" * 40
        self.assertEqual(links.add_link(self.ctx, alias=long_ok, url="https://example.com/ok").alias, long_ok)

    def test_duplicate_alias_and_url_are_refused(self):
        links.add_link(self.ctx, alias="공식 뉴스", url="https://example.com/news")
        self.assertEqual(self.error(lambda: links.add_link(self.ctx, alias="  공식   뉴스 ", url="https://example.com/other")).code, "CONTENT_INVALID")
        self.assertEqual(self.error(lambda: links.add_link(self.ctx, alias="다른 이름", url="HTTPS://EXAMPLE.COM/news")).code, "CONTENT_INVALID")
        self.assertEqual(self.error(lambda: links.add_link(self.ctx, alias="쁘띠엘의 작은세상", url="https://example.com/other")).code, "CONTENT_INVALID")

    def test_the_count_limit_is_thirty(self):
        for number in range(links.MAX_LINKS - 1):                            # 기본 링크 하나 + 29개 = 30개
            links.add_link(self.ctx, alias=f"링크 {number}", url=f"https://example.com/{number}")
        error = self.error(lambda: links.add_link(self.ctx, alias="넘침", url="https://example.com/over"))
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertIn("30개", error.rendered().message)

    def test_unknown_and_bad_ids_are_refused_without_echoing_them(self):
        error = self.error(lambda: links.update_link(self.ctx, "zzzzzzzz", alias="예", url="https://example.com/a"))
        self.assertEqual(error.code, "CONTENT_NOT_FOUND")
        self.assertEqual(self.error(lambda: links.delete_link(self.ctx, "zzzzzzzz", confirmed=True)).code, "CONTENT_NOT_FOUND")
        for bad in ("../x", "", "ABCDEFGH", 3, "a" * 20):
            error = self.error(lambda link_id=bad: links.update_link(self.ctx, link_id, alias="예", url="https://example.com/a"))
            self.assertEqual(error.code, "CONTENT_INVALID")
            if isinstance(bad, str) and bad:
                self.assertNotIn(bad, channels(error))

    def test_delete_requires_confirmation(self):
        error = self.error(lambda: links.delete_link(self.ctx, links.DEFAULT_ID, confirmed=False))
        self.assertEqual(error.code, "CONFIRMATION_REQUIRED")
        self.assertFalse(self.path().exists())

    def test_alias_and_url_never_appear_in_error_texts(self):
        links.add_link(self.ctx, alias=UNIQ_ALIAS, url=UNIQ_URL)
        error = self.error(lambda: links.add_link(self.ctx, alias=UNIQ_ALIAS, url=UNIQ_URL))
        shown = channels(error)
        for marker in (UNIQ_ALIAS, UNIQ_URL, str(self.tmp)):
            self.assertNotIn(marker, shown)
        self.assertNotIn(UNIQ_ALIAS, repr(links.list_links(self.ctx).links))
        self.assertNotIn(UNIQ_URL, repr(links.list_links(self.ctx).links))


class FileSafetyTest(Case):
    def write(self, data):
        self.path().parent.mkdir(parents=True, exist_ok=True)
        self.path().write_text(data, encoding="utf-8")

    def test_corrupt_broken_and_oversized_files_are_refused_and_not_overwritten(self):
        payloads = ("{not json", '{"schema": 1, "links": "x"}', '{"schema": 2, "links": []}', '{"schema": 1, "links": [{"id": "seedlink"}]}',
                    '{"schema": 1, "links": [{"id": "seedlink", "alias": "가", "url": "javascript:alert(1)", "created_at": "2026-12-25T00:00:00Z", "updated_at": "2026-12-25T00:00:00Z"}]}')
        for payload in payloads:
            self.write(payload)
            before = self.path().read_bytes()
            self.assertEqual(self.error(lambda: links.list_links(self.ctx)).code, "CONTENT_INVALID")
            self.assertEqual(self.error(lambda: links.add_link(self.ctx, alias="예", url="https://example.com/a")).code, "CONTENT_INVALID")
            self.assertEqual(self.path().read_bytes(), before)
        self.path().write_bytes(b"x" * (links.MAX_FILE_BYTES + 1))
        self.assertEqual(self.error(lambda: links.list_links(self.ctx)).code, "CONTENT_INVALID")

    def test_a_link_file_is_refused(self):
        self.path().parent.mkdir(parents=True, exist_ok=True)
        target = self.tmp / "elsewhere.json"
        target.write_text('{"schema": 1, "links": []}', encoding="utf-8")
        try:
            os.symlink(target, self.path())
        except (OSError, NotImplementedError):
            self.skipTest("링크를 만들 수 없는 운영체제다")
        self.assertEqual(self.error(lambda: links.list_links(self.ctx)).code, "CONTENT_INVALID")
        self.assertEqual(self.error(lambda: links.add_link(self.ctx, alias="예", url="https://example.com/a")).code, "CONTENT_INVALID")
        self.assertEqual(target.read_text(encoding="utf-8"), '{"schema": 1, "links": []}')

    def test_a_write_failure_leaves_the_old_file_and_has_no_path(self):
        links.add_link(self.ctx, alias="공식 뉴스", url="https://example.com/news")
        before = self.path().read_bytes()
        for code in ("FILE_WRITE_FAILED", "DISK_FULL"):
            with mock.patch.object(links, "write_json", side_effect=AppError(code, {"경로": str(self.tmp)})):
                error = self.error(lambda: links.add_link(self.ctx, alias="새 링크", url="https://example.com/new"))
            self.assertEqual(error.code, code)
            self.assertEqual(error.slots, {"경로": "고정 레퍼런스 파일"})
            shown = channels(error)
            for marker in (str(self.tmp), "새 링크", "https://example.com/new"):
                self.assertNotIn(marker, shown)
            self.assertEqual(self.path().read_bytes(), before)
            self.assertEqual(list(self.path().parent.glob("*.tmp")), [])

    def test_the_saved_file_shape_is_exact(self):
        links.add_link(self.ctx, alias="공식 뉴스", url="https://example.com/news")
        import json
        raw = json.loads(self.path().read_text(encoding="utf-8"))
        self.assertEqual(set(raw), {"schema", "links"})
        self.assertEqual(raw["schema"], 1)
        self.assertEqual(len(raw["links"]), 2)
        self.assertEqual({key: type(value).__name__ for key, value in raw["links"][0].items()}, {"id": "str", "alias": "str", "url": "str", "created_at": "str", "updated_at": "str"})

    def test_key_shapes_in_the_alias_are_refused(self):
        key = "AI" + "za" + "A" * 35
        error = self.error(lambda: links.add_link(self.ctx, alias="내 키 " + key, url="https://example.com/a"))
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertNotIn(key, channels(error))


class SourceRulesTest(unittest.TestCase):
    def test_only_write_json_writes_files_and_no_network_process_or_output_is_used(self):
        text = SOURCE.read_text(encoding="utf-8")
        for word in ("subprocess", "socket", "urllib", "http.client", "webbrowser", "ctypes", "print("):
            self.assertNotIn(word, text)
        self.assertIn("write_json(", text)
        for word in ("unlink", "rename", "write_text", "write_bytes", "rmtree", "mkdir"):
            self.assertNotIn(f".{word}(", text)

    def test_the_link_repr_hides_alias_and_url(self):
        link = links.Link("seedlink", UNIQ_ALIAS, UNIQ_URL, "2026-12-25T00:00:00Z", "2026-12-25T00:00:00Z")
        self.assertNotIn(UNIQ_ALIAS, repr(link))
        self.assertNotIn(UNIQ_URL, repr(link))
        self.assertTrue(dataclasses.is_dataclass(link))


if __name__ == "__main__":
    unittest.main()
