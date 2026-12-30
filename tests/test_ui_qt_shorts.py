"""'쇼츠로 보내기' PySide6(offscreen) 시험 — 오른쪽 `쇼츠로 보내기` 카드·중앙 확인 팝업(취소 기본 초점)·요청 파일 쓰기·5초 확인·상태 표시를 실제 위젯으로 눌러 본다(결정 D-1201).
**PySide6 가 없으면 통째로 건너뛴다**(저장소 CI 에는 PySide6 가 없다). 진짜 서비스(`ServiceDraftsProvider`)·진짜 사진 판정(`ServicePhotoProvider`)으로 임시 폴더에 만든 진짜 PNG 만 쓴다.

지키는 것:
  1) 카드 — `쇼츠로 보내기` 단추·안내·상태 한 줄이 오른쪽 칸에 있고, 누르면 중앙 확인 팝업이 열린다(처음 포커스는 `그만두기`).
  2) 요청 파일 — `crew.video-request/1` 의 칸 12개·객체 `voice`(`provider: edge`)·`stock` pixabay·1080×1920 30fps·본문에서 만든 대본(3~14문장, 24자 이하)·확인한 사진 경로.
  3) 상태 — 보낸 뒤 5초 타이머가 돌고 단추가 꺼지며, 완료 결과를 받으면 타이머가 멈추고 `다시 보내기` 가 켜진다.
  4) Esc·`그만두기` 로 닫으면 고르기를 버리고 아무 파일도 쓰지 않는다. 뷰모델·화면 글에 요청 번호·경로가 나오지 않는다.
"""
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
from test_ui_drafts_service import Setup  # noqa: E402

from chanceblog_desktop.content import shorts_request as sr  # noqa: E402
from chanceblog_desktop.ui.core import text  # noqa: E402

T = text.T
HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    from chanceblog_desktop.ui import candidates_adapter, photo_adapter

KST = timezone(timedelta(hours=9))


def write_png(path, width=640, height=480, rgb=(198, 214, 226)):
    """한 색으로 찬 진짜 PNG — 사진 판정(`ServicePhotoProvider.judge`)이 실제로 읽는 그림이다."""
    raw = (b"\x00" + bytes(rgb) * width) * height

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    Path(path).write_bytes(data)
    return data


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class ShortsQtTest(qd.Base):
    def setUp(self):
        super().setUp()
        self.setup = Setup(self, profiles=True, count=3)
        self.shots = Path(self.setup.world.tmp) / "shorts-out"
        self.setup.ctx.settings.save_shorts_request_dir(str(self.shots))
        self.pictures = Path(self.setup.world.tmp) / "pictures"
        self.pictures.mkdir(parents=True, exist_ok=True)
        self.photo = self.pictures / "battery.png"
        write_png(self.photo)

    def window_with_draft(self):
        candidates_provider = candidates_adapter.ServiceCandidatesProvider(context_factory=lambda data_dir=None: self.setup.ctx)
        window = self.make(candidates=candidates_provider, drafts_provider=self.setup.provider, home=None)
        window.state.drafts.photos.provider = photo_adapter.ServicePhotoProvider()
        window.cand_open(self.setup.engines[0].candidate_id)
        self.settle(6)
        self.make_button(window).click()
        self.assertTrue(self.wait_draft(window))
        return window

    def add_and_confirm_photo(self, window):
        controller = window.state.drafts
        added, rejected = controller.photos.add_paths([str(self.photo)])
        self.assertEqual((added, rejected), (1, 0))
        self.assertEqual(controller.photos.confirm("p001", True), "ok")
        window.photos_card_refresh()
        self.settle(3)
        return controller

    def test_the_card_opens_a_safe_focus_confirm_and_writes_the_crew_video_request(self):
        window = self.window_with_draft()
        controller = self.add_and_confirm_photo(window)
        card_button = self.button(window, "drf-shorts")
        self.assertTrue(card_button.isEnabled())
        self.assertEqual(card_button.text(), T["shorts_btn"])
        self.assertIn(T["shorts_card_note"], self.texts(window.screen_widget))

        card_button.click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(window.dialog_default.text(), T["shorts_cancel"], "처음 포커스는 취소다")
        self.assertTrue(window.dialog_default.hasFocus())
        body_texts = self.texts(window.dialog)
        self.assertTrue(any("문장" in item and "사진 1장" in item for item in body_texts), body_texts)
        before = list(self.shots.iterdir()) if self.shots.exists() else []
        self.assertEqual(before, [], "확인 창을 열기만 해서는 아무것도 쓰지 않는다")

        self.dialog_buttons(window)[T["shorts_ok"]].click()
        self.settle(4)
        self.assertFalse(window.dialog.is_open)
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "queued" and not controller.runner.running("drafts-shorts"), 15))
        self.settle(4)
        self.assertTrue(window._shorts_timer.isActive(), "대기 중에는 5초마다 상태를 확인한다")
        queued_button = self.button(window, "drf-shorts")
        self.assertFalse(queued_button.isEnabled())
        self.assertEqual(controller.shorts_card()["text"], T["shorts_queued"])

        folders = [item for item in self.shots.iterdir() if item.is_dir()]
        self.assertEqual(len(folders), 1)
        folder = folders[0]
        request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(set(request), set(sr.REQUEST_KEYS), "크루 영상 큐(설계안 §3.2)의 엄격한 요청 칸 목록과 정확히 같다")
        self.assertEqual(request["schema"], "crew.video-request/1")
        self.assertEqual(request["request_id"], folder.name)
        self.assertEqual(request["requester"], "chanceblog-desktop")
        self.assertEqual(request["voice"], {"provider": "edge", "name": "", "rate": 0})
        self.assertEqual(request["stock"], {"provider": "pixabay", "fallback": "kenburns"})
        self.assertEqual(request["captions"], {"burn": True, "font": "Malgun Gothic"})
        self.assertEqual(request["format"], {"width": 1080, "height": 1920, "fps": 30})
        self.assertTrue(3 <= len(request["script"]) <= 14)
        for item in request["script"]:
            self.assertLessEqual(len(item["text"]), 24)
            self.assertTrue(sr.HANGUL.search(item["text"]))
        self.assertEqual([(item["kind"], item["path"]) for item in request["materials"]], [("image", str(self.photo))])
        self.assertEqual(request["script"][0]["visual"]["kind"], "own")
        self.assertEqual(request["requested_at"][-6:], "+09:00")
        self.assertNotIn(request["request_id"], str(self.everything(window)))

        result = {"schema": sr.RESULT_SCHEMA, "request_id": request["request_id"], "status": "in_progress", "stage": "render", "progress": 50, "output": None, "captions": None,
                  "audio": None, "credits": [], "cost_krw": 0, "warnings": [], "error": "", "updated_at": datetime.now(KST).isoformat(timespec="seconds")}
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        window.drf_shorts_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "in_progress" and not controller.runner.running("drafts-shorts"), 15))
        self.settle(4)
        self.assertTrue(window._shorts_timer.isActive())
        self.assertEqual(controller.shorts_card()["text"], T["shorts_in_progress"])

        result.update(status="completed", stage="verify", progress=100, error="",
                      output={"path": "out/short.mp4", "width": 1080, "height": 1920, "fps": 30, "durationSec": 38.4, "bytes": 8421337, "sha256": "b" * 64,
                              "video_codec": "h264", "pix_fmt": "yuv420p", "audio_codec": "aac", "audio_hz": 48000, "channels": 2},
                      captions={"ass": "out/subtitles.ass", "srt": "out/subtitles.srt", "cues": len(request["script"]), "burned": True},
                      audio={"path": "out/voice.wav", "provider": "edge", "voice": "ko-KR-SunHiNeural"},
                      updated_at=datetime.now(KST).isoformat(timespec="seconds"))
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        window.drf_shorts_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "completed" and not controller.runner.running("drafts-shorts"), 15))
        self.settle(4)
        self.assertFalse(window._shorts_timer.isActive(), "끝났으면 5초 확인을 멈춘다")
        done_button = self.button(window, "drf-shorts")
        self.assertTrue(done_button.isEnabled())
        self.assertEqual(done_button.text(), T["shorts_btn_again"])
        self.assertEqual(controller.shorts_card()["text"], T["shorts_completed"])

    def test_escape_or_cancel_closes_without_writing_and_the_badge_follows_the_body_length(self):
        window = self.window_with_draft()
        controller = window.state.drafts
        self.button(window, "drf-shorts").click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        window.escape()
        self.settle(3)
        self.assertFalse(window.dialog.is_open)
        self.assertFalse(controller.shorts.asking)
        self.assertEqual(list(self.shots.iterdir()) if self.shots.exists() else [], [], "닫기만 해서는 아무것도 쓰지 않는다")

        self.button(window, "drf-shorts").click()
        self.settle(4)
        self.dialog_buttons(window)[T["shorts_cancel"]].click()
        self.settle(3)
        self.assertFalse(window.dialog.is_open)
        self.assertFalse(controller.shorts.asking)
        self.assertEqual(list(self.shots.iterdir()) if self.shots.exists() else [], [])

        window.drf_body_edited("한 문장만 있어요.")
        self.settle(4)
        short_button = self.button(window, "drf-shorts")
        self.assertFalse(short_button.isEnabled())
        self.assertIn(T["shorts_need_more"], self.texts(window.screen_widget))


if __name__ == "__main__":
    unittest.main()
