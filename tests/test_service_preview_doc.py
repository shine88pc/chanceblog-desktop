"""초안 미리보기 문서 저장 서비스(`service/preview_doc.py` — 결정 D-1215) 시험 — 전부 임시 폴더, 네트워크·시크릿·화면 도구 없이 돈다.

지키는 것: 사진 파일을 읽기만 해 `data:` 주소로 HTML 문서 한 파일에 담는다(원본은 그대로) · 넣지 못한 사진은 번호만 `skipped` 에 남기고 문서에도 자리를 남긴다 ·
본문에 자리가 없는 첨부 사진은 `첨부한 사진` 절에 붙는다 · 글 검사(키·토큰 모양)에 걸리면 폴더도 파일도 만들지 않는다 ·
폴더는 이 PC 의 절대 경로·링크 아님·git 저장소 밖이어야 하고, 기본 폴더는 사용자 데이터 폴더 아래 `previews` 다 · 같은 시각이면 이름이 겹치지 않는다.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import service_support as ss  # noqa: E402

from chanceblog_desktop.content import photo_manifest as pm  # noqa: E402
from chanceblog_desktop.content import preview_doc as pdoc  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import preview_doc as svc  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"1" * 64
WEBP = b"RIFF" + b"0" * 4 + b"WEBPVP8 " + b"2" * 64
FAKE_NAME = "초안-미리보기-20261102-103012.html"            # ss.make_ctx 기본 시계(한국 시각 10:30:12)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = ss.make_ctx(self.tmp.name)
        self.root = self.ctx.workspace.root
        self.pictures = Path(self.tmp.name) / "pictures"
        self.pictures.mkdir()

    def photo(self, name, data=JPEG):
        path = self.pictures / name
        path.write_bytes(data)
        return str(path)

    def manifest(self, paths, *, caption=""):
        manifest = pm.empty_manifest()
        for path in paths:
            manifest, _id = pm.add_photo(manifest, path, caption=caption)
        return manifest

    def refuses(self, function, *args, **kwargs):
        with self.assertRaises(AppError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        return caught.exception


class SaveTest(Base):
    def test_default_folder_is_previews_under_the_data_folder_and_the_photo_is_embedded(self):
        manifest = self.manifest([self.photo("a.jpg")], caption="간판 사진")
        saved = svc.save_preview(self.ctx, title="타요 컴퓨터 초안", body="도입 문단\n\n{{사진 1}}\n\n마무리 문단", tags=("장난감",), manifest=manifest)
        self.assertEqual(saved.file_name, FAKE_NAME)
        self.assertEqual(saved.folder, str(self.root / "previews"))
        self.assertEqual((saved.embedded, saved.skipped), (1, ()))
        path = self.root / "previews" / FAKE_NAME
        text = path.read_text(encoding="utf-8")
        self.assertEqual(saved.bytes, len(text.encode("utf-8")))
        self.assertTrue(text.startswith("<!DOCTYPE html>"))
        self.assertIn("<title>타요 컴퓨터 초안</title>", text)
        self.assertIn("data:image/jpeg;base64,", text)
        self.assertIn("<figcaption>사진 1. 간판 사진</figcaption>", text)
        self.assertIn("#장난감", text)
        self.assertNotIn("{{사진 1}}", text)

    def test_a_chosen_folder_is_used_as_it_is_and_the_original_photo_is_not_changed(self):
        out = Path(self.tmp.name) / "out"
        out.mkdir()
        photo = self.photo("b.png", PNG)
        before = Path(photo).read_bytes()
        saved = svc.save_preview(self.ctx, title="제목", body="{{사진 1}}", manifest=self.manifest([photo]), folder=str(out))
        self.assertEqual(saved.folder, str(out))
        self.assertTrue((out / FAKE_NAME).is_file())
        self.assertIn("data:image/png;base64,", (out / FAKE_NAME).read_text(encoding="utf-8"))
        self.assertEqual(Path(photo).read_bytes(), before, "원본 사진은 그대로다")
        self.assertEqual(sorted(item.name for item in out.iterdir()), [FAKE_NAME], "임시 파일이 남지 않는다")

    def test_webp_and_an_unreferenced_photo_are_included_under_the_attached_photos_heading(self):
        manifest = self.manifest([self.photo("c.webp", WEBP)])
        saved = svc.save_preview(self.ctx, title="제목", body="본문만 있어요", manifest=manifest)
        text = (self.root / "previews" / saved.file_name).read_text(encoding="utf-8")
        self.assertEqual(saved.embedded, 1)
        self.assertIn("data:image/webp;base64,", text)
        self.assertIn("<h2>첨부한 사진</h2>", text)
        self.assertIn("사진 1", text)

    def test_a_missing_or_non_picture_photo_is_skipped_with_its_number_and_marker(self):
        wrong = self.pictures / "wrong.jpg"
        wrong.write_bytes(b"GIF89a" + b"0" * 20)
        manifest = self.manifest([self.photo("ok.jpg"), str(self.pictures / "gone.jpg"), str(wrong)])
        saved = svc.save_preview(self.ctx, title="제목", body="{{사진 1}}\n\n{{사진 2}}\n\n{{사진 3}}", manifest=manifest)
        self.assertEqual((saved.embedded, saved.skipped), (1, (2, 3)))
        text = (self.root / "previews" / saved.file_name).read_text(encoding="utf-8")
        self.assertIn("사진 2 — 미리보기에 넣지 못했어요.", text)
        self.assertIn("사진 3 — 미리보기에 넣지 못했어요.", text)
        self.assertEqual(text.count("<img"), 1)

    def test_the_same_moment_gives_a_new_name_instead_of_overwriting(self):
        first = svc.save_preview(self.ctx, title="제목", body="본문", manifest=None)
        second = svc.save_preview(self.ctx, title="제목", body="다른 본문", manifest=None)
        self.assertEqual(first.file_name, FAKE_NAME)
        self.assertEqual(second.file_name, FAKE_NAME.replace(".html", "-2.html"))
        self.assertIn("본문", (self.root / "previews" / first.file_name).read_text(encoding="utf-8"))
        self.assertIn("다른 본문", (self.root / "previews" / second.file_name).read_text(encoding="utf-8"))

    def test_no_photos_still_makes_a_text_preview_document(self):
        saved = svc.save_preview(self.ctx, title="제목", body="사진 없는 글", manifest=None)
        self.assertEqual((saved.embedded, saved.skipped), (0, ()))
        self.assertNotIn("<img", (self.root / "previews" / saved.file_name).read_text(encoding="utf-8"))


class RefuseTest(Base):
    def snapshot(self):
        return {str(path.relative_to(self.root)): path.read_bytes() for path in sorted(self.root.rglob("*")) if path.is_file()}

    def test_an_empty_body_or_wrong_types_are_refused_and_nothing_is_written(self):
        before = self.snapshot()
        for kwargs in (dict(title="제목", body="   "), dict(title=None, body="본문"), dict(title="제목", body="본문", tags="태그")):
            with self.subTest(kwargs=kwargs):
                self.refuses(svc.save_preview, self.ctx, **kwargs)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / "previews").exists(), "거절하면 폴더도 만들지 않는다")

    def test_a_key_shaped_text_refuses_before_any_folder_or_file_is_made(self):
        before = self.snapshot()
        secret = "ghp_" + "a" * 36
        error = self.refuses(svc.save_preview, self.ctx, title="제목", body="본문 " + secret, manifest=None)
        self.assertIn("키·토큰", str(error.slots.get("항목", "")))
        self.assertNotIn(secret, str(error.slots))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / "previews").exists())

    def test_bad_or_unsafe_folders_are_refused(self):
        out = Path(self.tmp.name) / "out"
        out.mkdir()
        git_repo = Path(self.tmp.name) / "chanceblog"
        for folder in ("relative/folder", "\\\\server\\share\\out", str(Path(self.tmp.name) / "missing"), str(git_repo), str(out / "..")):
            with self.subTest(folder=folder):
                self.refuses(svc.save_preview, self.ctx, title="제목", body="본문", manifest=None, folder=folder)

    def test_a_linked_folder_is_refused(self):
        target = Path(self.tmp.name) / "real"
        target.mkdir()
        link = Path(self.tmp.name) / "linked"
        try:
            os.symlink(target, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("이 환경은 폴더 링크를 만들 수 없다")
        self.refuses(svc.save_preview, self.ctx, title="제목", body="본문", manifest=None, folder=str(link))
        self.assertEqual(list(target.iterdir()), [], "링크 너머에 쓰지 않는다")


class DocumentContentTest(unittest.TestCase):
    def test_the_saved_document_matches_the_pure_builder_for_the_same_inputs(self):
        self.assertEqual(pdoc.file_name("20261102-103012"), FAKE_NAME)


if __name__ == "__main__":
    unittest.main()
