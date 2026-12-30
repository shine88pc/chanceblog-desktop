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
    from PySide6.QtWidgets import QCheckBox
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

        out_dir = folder / "out"
        out_dir.mkdir(exist_ok=True)
        (out_dir / "short.mp4").write_bytes(b"v" * 100)                                           # 완성 영상 파일 — 결과의 바이트 수와 같아야 검증을 통과한다(D-1206)
        result.update(status="completed", stage="verify", progress=100, error="",
                      output={"path": "out/short.mp4", "width": 1080, "height": 1920, "fps": 30, "durationSec": 38.4, "bytes": 100, "sha256": "b" * 64,
                              "video_codec": "h264", "pix_fmt": "yuv420p", "audio_codec": "aac", "audio_hz": 48000, "channels": 2},
                      captions={"ass": "out/subtitles.ass", "srt": "out/subtitles.srt", "cues": len(request["script"]), "burned": True},
                      audio={"path": "out/voice.wav", "provider": "edge", "voice": "ko-KR-SunHiNeural"},
                      updated_at=datetime.now(KST).isoformat(timespec="seconds"))
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        window.drf_shorts_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "completed" and controller.shorts_card()["open"]["enabled"] and not controller.runner.running("drafts-shorts"), 15))
        self.settle(4)
        self.assertFalse(window._shorts_timer.isActive(), "끝났으면 5초 확인을 멈춘다")
        done_button = self.button(window, "drf-shorts")
        self.assertTrue(done_button.isEnabled())
        self.assertEqual(done_button.text(), T["shorts_btn_again"])
        self.assertEqual(controller.shorts_card()["text"], T["shorts_completed_ready"])
        open_button = self.button(window, "drf-shorts-open")
        self.assertTrue(open_button.isVisibleTo(window.screen_widget), "완료되면 완성 영상 열기 단추가 보인다")
        self.assertTrue(open_button.isEnabled())
        self.assertEqual(open_button.text(), T["shorts_open_btn"])
        opened = []
        window._file_opener = lambda path: opened.append(path) or True
        open_button.click()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: opened and not controller.runner.running("drafts-shorts"), 15))
        self.settle(4)
        self.assertEqual(opened, [str(out_dir / "short.mp4")], "서비스가 다시 검증해 돌려준 파일 경로만 연다")
        self.assertNotIn(str(out_dir / "short.mp4"), str(self.everything(window)), "연 경로는 화면에 나오지 않는다")
        self.assertEqual(controller.shorts_card()["state"], "completed")

    def test_sentence_checkboxes_and_photo_placement_preview_update_and_only_selected_sentences_are_written(self):
        window = self.window_with_draft()
        controller = window.state.drafts
        second = self.pictures / "battery2.png"
        write_png(second, rgb=(220, 200, 190))
        added, rejected = controller.photos.add_paths([str(self.photo), str(second)])
        self.assertEqual((added, rejected), (2, 0))
        self.assertEqual(controller.photos.confirm("p001", True), "ok")
        self.assertEqual(controller.photos.confirm("p002", True), "ok")
        window.photos_card_refresh()
        self.settle(3)

        self.button(window, "drf-shorts").click()
        self.settle(4)
        self.assertTrue(window.dialog.is_open)
        vm = controller.shorts.dialog()
        texts = [row["text"].split(". ", 1)[1] for row in vm["sentences"]]
        self.assertGreaterEqual(len(texts), 4)
        dialog_texts = self.texts(window.dialog)
        self.assertIn(T["shorts_list_title"], dialog_texts)
        self.assertIn(T["shorts_preview_title"], dialog_texts)
        self.assertTrue(any("↔ 사진 1" in item for item in dialog_texts), dialog_texts)
        self.assertTrue(any("이미지 없음 · 자동 장면" in item for item in dialog_texts), dialog_texts)
        boxes = window.dialog.findChildren(QCheckBox)
        self.assertEqual(len(boxes), len(texts), "초안에서 추출한 문장마다 체크 상자 하나")
        self.assertTrue(all(box.isChecked() for box in boxes), "기본은 모든 문장 선택")
        self.assertTrue(any(texts[0] in item for item in dialog_texts), dialog_texts)

        for index, box in enumerate(boxes):
            box.setChecked(index in (0, 2, 4))
            self.settle(1)
        self.settle(3)
        self.assertEqual(controller.shorts.ask_selected(), (0, 2, 4))
        self.assertTrue(self.dialog_buttons(window)[T["shorts_ok"]].isEnabled())
        dialog_texts = self.texts(window.dialog)
        self.assertTrue(any(f"1. {texts[0]} ↔ 사진 1" in item for item in dialog_texts), dialog_texts)
        self.assertTrue(any(f"2. {texts[2]} ↔ 사진 2" in item for item in dialog_texts), dialog_texts)
        self.assertTrue(any(f"3. {texts[4]} ↔ 이미지 없음 · 자동 장면" in item for item in dialog_texts), dialog_texts)
        self.assertFalse(any(f"1. {texts[1]} ↔" in item for item in dialog_texts), "제외한 문장은 미리보기에서 빠진다")
        self.assertTrue(any("문장 3개" in item for item in dialog_texts), dialog_texts)

        boxes[0].setChecked(False)
        boxes[4].setChecked(False)
        self.settle(3)
        self.assertEqual(controller.shorts.ask_selected(), (2,))
        self.assertFalse(self.dialog_buttons(window)[T["shorts_ok"]].isEnabled(), "세 문장보다 적으면 보내기가 꺼진다")
        self.assertIn(T["shorts_select_min"], self.texts(window.dialog))
        self.assertEqual(list(self.shots.iterdir()) if self.shots.exists() else [], [], "보내지 않았으니 아무 파일도 쓰지 않는다")

        boxes[0].setChecked(True)
        boxes[4].setChecked(True)
        self.settle(3)
        self.dialog_buttons(window)[T["shorts_ok"]].click()
        self.settle(4)
        self.assertFalse(window.dialog.is_open)
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "queued" and not controller.runner.running("drafts-shorts"), 15))
        self.settle(3)
        folders = [item for item in self.shots.iterdir() if item.is_dir()]
        self.assertEqual(len(folders), 1)
        request = json.loads((folders[0] / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(set(request), set(sr.REQUEST_KEYS))
        self.assertEqual([item["text"] for item in request["script"]], [texts[0], texts[2], texts[4]])
        self.assertEqual(request["script"][0]["visual"], {"kind": "own", "asset": str(self.photo), "query": ""})
        self.assertEqual(request["script"][1]["visual"], {"kind": "own", "asset": str(second), "query": ""})
        self.assertEqual(request["script"][2]["visual"], {"kind": "auto", "asset": "", "query": ""})
        self.assertEqual([(item["kind"], item["path"]) for item in request["materials"]], [("image", str(self.photo)), ("image", str(second))])
        self.assertNotIn(request["request_id"], str(self.everything(window)))
        self.assertNotIn(str(self.photo), str(self.everything(window)))
        self.assertNotIn(str(second), str(self.everything(window)))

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

    def test_polling_keeps_going_after_leaving_the_drafts_screen_and_restarts_on_reentry(self):
        """D-1206 — 화면을 떠나도 5초 확인을 멈추지 않고, 글쓰기 화면에 다시 들어오면 다시 켠다."""
        window = self.window_with_draft()
        controller = self.add_and_confirm_photo(window)
        self.button(window, "drf-shorts").click()
        self.settle(4)
        self.dialog_buttons(window)[T["shorts_ok"]].click()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "queued" and not controller.runner.running("drafts-shorts"), 15))
        self.settle(3)
        folder = next(item for item in self.shots.iterdir() if item.is_dir())
        request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        window.go("home", force=True)
        self.settle(4)
        self.assertEqual(window.state.page, "home")
        self.assertTrue(window._shorts_timer.isActive(), "화면을 떠나도 폴링을 유지한다")
        self.assertEqual(controller.shorts.state, "queued")

        result = {"schema": sr.RESULT_SCHEMA, "request_id": request["request_id"], "status": "in_progress", "stage": "render", "progress": 50, "output": None, "captions": None,
                  "audio": None, "credits": [], "cost_krw": 0, "warnings": [], "error": "", "updated_at": datetime.now(KST).isoformat(timespec="seconds")}
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        window.drf_shorts_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "in_progress" and not controller.runner.running("drafts-shorts"), 15))
        self.settle(3)
        self.assertTrue(window._shorts_timer.isActive(), "다른 화면에서도 다음 확인이 이어진다")
        self.assertEqual(window.state.page, "home")

        window._shorts_timer.stop()
        window.go("drafts")
        self.settle(4)
        self.assertEqual(window.state.page, "drafts")
        self.assertTrue(window._shorts_timer.isActive(), "글쓰기 화면에 다시 들어오면 폴링을 다시 켠다")
        self.assertEqual(controller.shorts.state, "in_progress", "화면을 떠났다 돌아와도 진행 상태가 남는다")

        window.go("home", force=True)
        self.settle(3)
        out_dir = folder / "out"
        out_dir.mkdir(exist_ok=True)
        (out_dir / "short.mp4").write_bytes(b"v" * 100)
        result.update(status="completed", stage="verify", progress=100, error="",
                      output={"path": "out/short.mp4", "width": 1080, "height": 1920, "fps": 30, "durationSec": 38.4, "bytes": 100, "sha256": "b" * 64,
                              "video_codec": "h264", "pix_fmt": "yuv420p", "audio_codec": "aac", "audio_hz": 48000, "channels": 2},
                      captions={"ass": "out/subtitles.ass", "srt": "out/subtitles.srt", "cues": len(request["script"]), "burned": True},
                      audio={"path": "out/voice.wav", "provider": "edge", "voice": "ko-KR-SunHiNeural"},
                      updated_at=datetime.now(KST).isoformat(timespec="seconds"))
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        window.drf_shorts_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "completed" and controller.shorts_card()["open"]["enabled"] and not controller.runner.running("drafts-shorts"), 15))
        self.settle(3)
        self.assertFalse(window._shorts_timer.isActive(), "끝났으면 5초 확인을 멈춘다")

    def test_a_pending_request_is_restored_after_restart_and_dismiss_clears_pending(self):
        """D-1206 — 앱을 껐다 켜도 pending.json 으로 대기·완료 상태를 되살리고, 닫으면 pending.json 을 지운다."""
        from chanceblog_desktop.service import shorts_request as svc
        body = "겨울 아침에는 자동차 시동이 늦게 걸릴 때가 많아요. 그럴 때는 배터리를 먼저 의심해 보세요. 추운 날에는 배터리 성능이 떨어져요. 단자를 깨끗이 닦아 주면 좋아요."
        made = svc.create_request(self.setup.ctx, {"title": "겨울철 자동차 배터리 관리", "body": body, "materials": [str(self.photo)]})
        folder = self.shots / made["request_id"]
        pending = Path(self.setup.ctx.workspace.root) / "crew-shorts" / "pending.json"
        self.assertTrue(pending.is_file(), "보내면 pending.json 에 요청 번호를 적는다")

        window = self.make(drafts_provider=self.setup.provider, home=None)
        controller = window.state.drafts
        window._start_shorts_restore()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "queued" and window._shorts_timer.isActive() and not controller.runner.running("drafts-shorts"), 15))
        self.assertEqual(controller.shorts.request_id, made["request_id"])

        out_dir = folder / "out"
        out_dir.mkdir(exist_ok=True)
        (out_dir / "short.mp4").write_bytes(b"v" * 100)
        result = {"schema": sr.RESULT_SCHEMA, "request_id": made["request_id"], "status": "completed", "stage": "verify", "progress": 100, "error": "",
                  "output": {"path": "out/short.mp4", "width": 1080, "height": 1920, "fps": 30, "durationSec": 38.4, "bytes": 100, "sha256": "b" * 64,
                             "video_codec": "h264", "pix_fmt": "yuv420p", "audio_codec": "aac", "audio_hz": 48000, "channels": 2},
                  "captions": {"ass": "out/subtitles.ass", "srt": "out/subtitles.srt", "cues": len(made["script"]), "burned": True},
                  "audio": {"path": "out/voice.wav", "provider": "edge", "voice": "ko-KR-SunHiNeural"}, "credits": [], "cost_krw": 0, "warnings": [],
                  "updated_at": datetime.now(KST).isoformat(timespec="seconds")}
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        window.drf_shorts_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "completed" and controller.shorts_card()["open"]["enabled"] and not controller.runner.running("drafts-shorts"), 15))
        self.assertFalse(window._shorts_timer.isActive())

        window.drf_shorts_dismiss()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.shorts.state == "idle" and not controller.runner.running("drafts-shorts"), 15))
        self.settle(3)
        self.assertFalse(pending.exists(), "닫으면 pending.json 을 지운다")
        self.assertTrue(folder.is_dir(), "요청 폴더는 남긴다")


if __name__ == "__main__":
    unittest.main()
