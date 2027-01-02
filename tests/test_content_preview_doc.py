"""초안 미리보기 HTML 문서(`content/preview_doc.py` — 결정 D-1215) 시험 — 순수 함수라 파일·네트워크·PySide6 없이 돈다.

지키는 것: 본문 속 `{{사진 N}}` 자리에 사진 그림이 들어가고, 본문에 자리가 없는 첨부 사진은 `첨부한 사진` 절에 붙는다 ·
글자는 모두 이스케이프되어 HTML 태그가 서식으로 읽히지 않는다 · 넣지 못한 사진 자리는 글로 남는다(조용히 빠지지 않는다) ·
파일 이름은 앱이 만든 시각으로만 정한다(사용자 제목은 파일 이름이 되지 않는다) · 그림 형식은 파일 앞 표지로만 가른다.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import preview_doc as pd  # noqa: E402

PNG = "data:image/png;base64,QUJD"


class BuildDocumentTest(unittest.TestCase):
    def test_a_placeholder_becomes_a_figure_at_its_place_and_all_text_is_escaped(self):
        html = pd.build_document(title="<제목> & \"따옴표\"", body="첫 문단입니다.\n\n{{사진 1}}\n\n<script>alert(1)</script> 둘째 문단 & 끝",
                                 tags=("절약", "#둘"), images=(pd.PreviewImage(1, PNG, "설명 글", "왼쪽에서 본 모습"),))
        self.assertIn("<h1>&lt;제목&gt; &amp; &quot;따옴표&quot;</h1>", html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; 둘째 문단 &amp; 끝", html)
        self.assertIn(f'<figure><img src="{PNG}" alt="설명 글"><figcaption>사진 1. 왼쪽에서 본 모습</figcaption></figure>', html)
        self.assertLess(html.index("첫 문단입니다."), html.index("<figure>"))
        self.assertLess(html.index("<figure>"), html.index("둘째 문단"))
        self.assertIn('<p class="tags">#절약 #둘</p>', html)
        self.assertIn('<meta charset="utf-8">', html)
        self.assertIn(pd.DEFAULT_NOTE, html)

    def test_a_placeholder_without_a_picture_keeps_a_visible_marker(self):
        html = pd.build_document(title="제목", body="{{사진 2}}\n\n다음 문단", images=())
        self.assertIn("사진 2 — 미리보기에 넣지 못했어요.", html)
        self.assertNotIn("<img", html)
        self.assertIn("다음 문단", html)

    def test_a_photo_with_no_placeholder_is_added_under_the_attached_photos_heading(self):
        images = (pd.PreviewImage(1, PNG, "첫째", "첫째 설명"), pd.PreviewImage(3, PNG, "셋째", ""))
        html = pd.build_document(title="제목", body="{{사진 1}}\n\n본문", images=images)
        self.assertEqual(html.count(f'src="{PNG}"'), 2)
        self.assertEqual(html.count("<h2>첨부한 사진</h2>"), 1)
        section = html.split("<h2>첨부한 사진</h2>", 1)[1]
        self.assertIn("사진 3", section)
        self.assertNotIn("사진 1", section)
        self.assertIn("<figcaption>사진 1. 첫째 설명</figcaption>", html)

    def test_missing_title_body_and_note_use_plain_fallbacks(self):
        html = pd.build_document(title="  ", body="", tags=(), images=(), note="")
        self.assertIn(pd.TITLE_EMPTY, html)
        self.assertIn(pd.BODY_EMPTY, html)
        self.assertNotIn('<p class="note">', html)
        self.assertNotIn('class="tags"', html)

    def test_the_same_input_gives_the_same_document(self):
        args = dict(title="제목", body="본문\n\n{{사진 1}}", tags=("하나",), images=(pd.PreviewImage(1, PNG, "설명", "설명"),))
        self.assertEqual(pd.build_document(**args), pd.build_document(**args))

    def test_a_picture_source_with_a_quote_is_escaped_in_the_attribute(self):
        html = pd.build_document(title="제목", body="{{사진 1}}", images=(pd.PreviewImage(1, 'data:image/png;base64,AA"BB'),))
        self.assertIn("&quot;BB", html)
        self.assertNotIn('src="data:image/png;base64,AA"BB"', html)


class SmallPartsTest(unittest.TestCase):
    def test_tags_line_adds_one_hash_and_skips_blank_or_non_text_tags(self):
        self.assertEqual(pd.tags_line(("절약", "#둘", " ", "", None, 3)), "#절약 #둘")
        self.assertEqual(pd.tags_line(()), "")
        self.assertEqual(pd.tags_line(None), "")

    def test_file_name_is_made_from_app_digits_only(self):
        self.assertEqual(pd.file_name("20270102-084957"), "초안-미리보기-20270102-084957.html")
        self.assertEqual(pd.file_name("제목을 넣은 이름"), "초안-미리보기.html")
        self.assertEqual(pd.file_name("../x"), "초안-미리보기.html")
        self.assertEqual(pd.file_name(None), "초안-미리보기.html")
        self.assertNotIn("제목", pd.file_name("20270102-084957"))

    def test_sniff_mime_knows_only_jpeg_png_and_webp_front_bytes(self):
        self.assertEqual(pd.sniff_mime(b"\xff\xd8\xff\xe0" + b"0" * 8), "image/jpeg")
        self.assertEqual(pd.sniff_mime(b"\x89PNG\r\n\x1a\n" + b"0" * 4), "image/png")
        self.assertEqual(pd.sniff_mime(b"RIFF" + b"0" * 4 + b"WEBPVP8 "), "image/webp")
        for head in (b"GIF89a" + b"0" * 6, b"%PDF-1.7" + b"0" * 4, b"<svg></svg>", b"RIFF" + b"0" * 4 + b"WAVE", b"", None, "abc"):
            with self.subTest(head=head):
                self.assertEqual(pd.sniff_mime(head), "")


if __name__ == "__main__":
    unittest.main()
