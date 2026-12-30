"""'크루에 이미지 요청' PySide6(offscreen) 시험 — 사진 카드의 단추·확인 창(스타일 칩 기본 `자연광 스냅 사진`·소제목 고르기·요청할 장수)·요청 파일 쓰기·5초 확인·`사진 정리` 자동 반영을 실제 위젯으로 눌러 본다(결정 D-1199).
**PySide6 가 없으면 통째로 건너뛴다**(저장소 CI 에는 PySide6 가 없다). 진짜 서비스(`ServiceDraftsProvider`)·진짜 이미지 읽기(`imagecheck`)로 임시 폴더에 만든 진짜 PNG(1024x1024 · 1280x720)만 쓴다.

지키는 것:
  1) 확인 창 — 기본 그림 스타일이 `자연광 스냅 사진`(natural_snapshot)이고 선택지 넷, 소제목을 고르면 요청할 장수가 1~3장으로 바뀐다.
  2) 요청 파일 — `guidelines_version v1.1`·`style_preset natural_snapshot`·`no_text true`·자리별 1:1 1024x1024 / 16:9 1280x720·`style`(옛 칸)·한국어 `alt` 규격. 크루 중계 큐의 요청 칸 목록과 정확히 같다.
  3) 완료 — 1:1·16:9 PNG 와 `alt` 가 담긴 결과를 받으면 `사진 정리` 목록에 자동으로 들어가고 **`확인했어요` 는 꺼진 채**다(대표는 `도입`, 소제목 그림은 그 소제목).
  4) 상태 — 대기 중에는 5초 타이머가 돌고 단추가 꺼지며, 완료되면 타이머가 멈추고 `다시 요청` 이 열린다. Esc 로 닫으면 고르기를 버린다.
  5) 뷰모델·화면 글에 요청 번호·폴더 경로·파일 이름이 나오지 않는다.
"""
import hashlib
import importlib.util
import json
import struct
import sys
import unittest
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import test_ui_qt_drafts as qd  # noqa: E402
from test_ui_drafts_core import GENERIC  # noqa: E402
from test_ui_drafts_service import Setup  # noqa: E402

from chanceblog_desktop.content import image_request as ir  # noqa: E402
from chanceblog_desktop.ui.core import text  # noqa: E402

T = text.T
HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    from chanceblog_desktop.ui import candidates_adapter, photo_adapter
    from chanceblog_desktop.ui.qt import components as UI

KST = timezone(timedelta(hours=9))
CREW_REQUEST_KEYS = {"schema", "request_id", "draft_id", "count", "slots", "title", "summary", "headings", "style", "style_preset", "no_text", "guidelines_version", "tone", "blog", "post_type", "keywords", "requested_at", "requester"}


def write_png(path, width, height, rgb=(198, 214, 226)):
    """한 색으로 찬 진짜 PNG(가짜 화면·글자 없음) — 크기 검증이 쓰는 실제 헤더를 가진 그림이다."""
    raw = (b"\x00" + bytes(rgb) * width) * height

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    Path(path).write_bytes(data)
    return data


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ImageRequestQtTest(qd.Base):
    def setUp(self):
        super().setUp()
        self.setup = Setup(self, profiles=True, count=3)
        self.shots = Path(self.setup.world.tmp) / "shots"
        self.setup.ctx.settings.save_image_request_dir(str(self.shots))

    def window_with_draft(self):
        candidates_provider = candidates_adapter.ServiceCandidatesProvider(context_factory=lambda data_dir=None: self.setup.ctx)
        window = self.make(candidates=candidates_provider, drafts_provider=self.setup.provider, home=None)
        # 사진 판정은 진짜 이미지 읽기(Qt)로 — 1024x1024 · 1280x720 PNG 를 실제로 읽는다
        window.state.drafts.photos.provider = photo_adapter.ServicePhotoProvider()
        window.cand_open(self.setup.engines[0].candidate_id)
        self.settle(6)
        self.make_button(window).click()
        self.assertTrue(self.wait_draft(window))
        return window

    def test_the_dialog_defaults_to_natural_snapshot_and_the_whole_flow_puts_both_ratios_into_the_photo_board(self):
        window = self.window_with_draft()
        controller = window.state.drafts
        card_button = self.button(window, "drf-photos-request")
        self.assertTrue(card_button.isEnabled())
        self.assertEqual(card_button.text(), T["pho_crew_btn"])
        self.assertIn("1~3장", T["pho_crew_note"])

        card_button.click()
        self.settle(4)
        form = window.image_request_form
        self.assertIsNotNone(form)
        self.assertTrue(window.dialog.is_open)
        self.assertTrue(form.style_chips["natural_snapshot"].isChecked())
        self.assertFalse(form.style_chips["editorial_photo"].isChecked())
        self.assertFalse(form.style_chips["minimal_illustration"].isChecked())
        self.assertEqual(set(form.style_chips), {"natural_snapshot", "editorial_photo", "simple_diagram", "minimal_illustration"})
        self.assertIn("자연광", form.style_desc.plain_text())
        self.assertEqual(form.count_label.plain_text(), "요청할 그림: 모두 1장")

        # 스타일 칩은 하나만 켜진다
        form.style_chips["editorial_photo"].click()
        self.settle(2)
        self.assertTrue(form.style_chips["editorial_photo"].isChecked())
        self.assertFalse(form.style_chips["natural_snapshot"].isChecked())
        form.style_chips["natural_snapshot"].click()
        self.settle(2)
        self.assertTrue(form.style_chips["natural_snapshot"].isChecked())

        # 소제목 그림 하나를 고르면 2장(1:1 + 16:9)
        self.assertGreaterEqual(len(form.heading_checks), 1, "초안 본문에 소제목이 있다")
        first_check = form.heading_checks[0][0]
        first_check.click()
        self.settle(2)
        self.assertEqual(form.count_label.plain_text(), "요청할 그림: 모두 2장")
        chosen_heading = controller.image_request.ask["headings"][0]

        form.send_button.click()
        self.settle(4)
        self.assertFalse(window.dialog.is_open)
        self.assertTrue(window._image_timer.isActive(), "대기 중에는 5초마다 상태를 확인한다")
        queued_button = self.button(window, "drf-photos-request")
        self.assertFalse(queued_button.isEnabled())

        folders = [item for item in self.shots.iterdir() if item.is_dir()]
        self.assertEqual(len(folders), 1)
        folder = folders[0]
        request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(set(request), CREW_REQUEST_KEYS, "크루 중계 큐(PR #210)의 엄격한 요청 칸 목록과 정확히 같다")
        self.assertEqual(request["schema"], "chanceblog.image-request/1")
        self.assertEqual(request["guidelines_version"], "v1.1")
        self.assertEqual(request["style_preset"], "natural_snapshot")
        self.assertEqual(request["style"], "photo-real")
        self.assertIs(request["no_text"], True)
        self.assertEqual(request["count"], 2)
        self.assertEqual(request["slots"][0]["aspect_ratio"], "1:1")
        self.assertEqual(request["slots"][0]["target_size"], "1024x1024")
        self.assertEqual(request["slots"][1]["aspect_ratio"], "16:9")
        self.assertEqual(request["slots"][1]["target_size"], "1280x720")
        self.assertEqual(request["slots"][1]["heading"], chosen_heading)
        self.assertEqual(request["requested_at"][-6:], "+09:00")
        self.assertNotIn(request["request_id"], str(self.everything(window)))

        # 크루가 결과를 채운다 — 1:1 썸네일 · 16:9 소제목 그림 · 한국어 alt
        images = folder / "images"
        images.mkdir()
        thumb = write_png(images / "01-thumb.png", 1024, 1024)
        section = write_png(images / "02-section-1.png", 1280, 720, (226, 214, 198))
        alt_thumb, alt_section = "자연광 아래 놓인 병원 안내 종이 그림이에요", "접수 순서를 차례로 보여 주는 그림이에요"
        result = {"schema": "chanceblog.image-result/1", "request_id": request["request_id"], "status": "completed", "error": "", "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
                  "files": [{"slot": "thumb", "path": "images/01-thumb.png", "width": 1024, "height": 1024, "bytes": len(thumb), "sha256": hashlib.sha256(thumb).hexdigest(), "alt": alt_thumb},
                            {"slot": "section-1", "path": "images/02-section-1.png", "width": 1280, "height": 720, "bytes": len(section), "sha256": hashlib.sha256(section).hexdigest(), "alt": alt_section}]}
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        before = {path.name: path.read_bytes() for path in (images / "01-thumb.png", images / "02-section-1.png")}

        window.drf_image_request_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.photos_card()["request"]["state"] == "completed" and len(controller.photos.manifest.photos) == 2, 15))
        self.settle(4)
        photos = controller.photos.manifest.photos
        self.assertEqual([photo.caption for photo in photos], [alt_thumb, alt_section])
        self.assertEqual([photo.preferred_section for photo in photos], ["도입", chosen_heading])
        self.assertEqual([photo.confirmed_by_user for photo in photos], [False, False], "확인했어요는 꺼진 채다")
        self.assertEqual({path.name: path.read_bytes() for path in (images / "01-thumb.png", images / "02-section-1.png")}, before, "그림 파일은 그대로다")
        self.assertFalse(window._image_timer.isActive(), "끝났으면 5초 확인을 멈춘다")
        done_button = self.button(window, "drf-photos-request")
        self.assertTrue(done_button.isEnabled())
        self.assertEqual(done_button.text(), T["pho_crew_btn_again"])
        self.assertIn("이미지 2장이 도착했어요", controller.photos_card()["request"]["text"])

        # 사진 정리 창에도 그대로 열린다
        self.button(window, "drf-photos").click()
        self.settle(8)
        self.assertIsNotNone(window.photo_form)
        window.photos_close()
        self.settle(4)

    def test_escape_closes_the_dialog_and_choosing_three_images_shows_the_count(self):
        window = self.window_with_draft()
        self.button(window, "drf-photos-request").click()
        self.settle(4)
        form = window.image_request_form
        self.assertTrue(window.dialog.is_open)
        if len(form.heading_checks) >= 2:
            form.heading_checks[0][0].click()
            form.heading_checks[1][0].click()
            self.settle(2)
            self.assertEqual(form.count_label.plain_text(), "요청할 그림: 모두 3장")
            if len(form.heading_checks) >= 3:
                self.assertFalse(form.heading_checks[2][0].isEnabled(), "세 번째 소제목 그림은 고를 수 없다")
                self.assertTrue(form.heading_full.isVisibleTo(window.dialog))
        window.escape()
        self.settle(3)
        self.assertFalse(window.dialog.is_open)
        self.assertIsNone(window.image_request_form)
        self.assertFalse(window.state.drafts.image_request.asking)
        self.assertEqual(list(self.shots.iterdir()) if self.shots.exists() else [], [], "닫기만 해서는 아무것도 쓰지 않는다")

    def test_polling_and_import_keep_going_after_leaving_the_drafts_screen(self):
        """D-1206 — 초안 화면을 떠나도 이미지 요청 폴링이 계속되고, 돌아와 다시 켜진다."""
        window = self.window_with_draft()
        controller = window.state.drafts
        self.button(window, "drf-photos-request").click()
        self.settle(4)
        window.image_request_form.send_button.click()
        self.settle(4)
        self.assertTrue(window._image_timer.isActive())
        folder = next(item for item in self.shots.iterdir() if item.is_dir())
        request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        window.go("home", force=True)
        self.settle(4)
        self.assertEqual(window.state.page, "home")
        self.assertTrue(window._image_timer.isActive(), "화면을 떠나도 이미지 요청 폴링을 유지한다")
        self.assertEqual(controller.image_request.state, "queued")

        images = folder / "images"
        images.mkdir()
        thumb = write_png(images / "01-thumb.png", 1024, 1024)
        alt = "자연광 아래 놓인 병원 안내 종이 그림이에요"
        result = {"schema": "chanceblog.image-result/1", "request_id": request["request_id"], "status": "completed", "error": "", "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
                  "files": [{"slot": "thumb", "path": "images/01-thumb.png", "width": 1024, "height": 1024, "bytes": len(thumb), "sha256": hashlib.sha256(thumb).hexdigest(), "alt": alt}]}
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        window.drf_image_request_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.image_request.state == "completed" and len(controller.photos.manifest.photos) == 1 and not controller.runner.running("drafts-image-request"), 15))
        self.settle(4)
        self.assertEqual(controller.photos.manifest.photos[0].caption, alt)
        self.assertFalse(window._image_timer.isActive(), "끝났으면 5초 확인을 멈춘다")
        self.assertEqual(window.state.page, "home")

        controller.image_request.send_failed()
        controller.image_request.remember(request)
        window._image_timer.stop()
        window.go("drafts")
        self.settle(4)
        self.assertTrue(window._image_timer.isActive(), "글쓰기 화면에 다시 들어오면 폴링을 다시 켠다")


if __name__ == "__main__":
    unittest.main()
