"""크루에 이미지 요청 — 진짜 서비스(`ServiceDraftsProvider` + `service/image_request.py`)로 초안 컨트롤러를 거쳐 `사진 정리` 자동 반영까지(결정 D-1199, PySide6 없이 돈다).
임시 폴더에 만든 진짜 PNG(1024x1024 · 1280x720)와 한국어 `alt` 를 쓰고, 사진 판정은 파일을 읽지 않는 가짜 사진 공급자다(Qt 이미지 읽기 쪽은 `test_ui_qt_image_request` 가 본다)."""
import hashlib
import json
import struct
import sys
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ui_drafts_service import Setup, drive, target_of  # noqa: E402

from chanceblog_desktop.service import image_request as svc  # noqa: E402
from chanceblog_desktop.ui.core import drafts_view as dv, jobs, text  # noqa: E402

T = text.T


def write_png(path, width, height, rgb=(198, 214, 226)):
    raw = (b"\x00" + bytes(rgb) * width) * height

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    Path(path).write_bytes(data)
    return data


OPS = {"create": ("start_image_request", "apply_image_request_result", "apply_image_request_error"), "check": ("start_image_request_check", "apply_image_request_result", "apply_image_request_error"),
       "import": ("start_image_request_import", "apply_image_request_result", "apply_image_request_error")}


def image_op(controller, op):
    starter, ok, failed = (getattr(controller, name) for name in OPS[op])
    results = {}
    status, job = starter(on_done=lambda result, _p: results.setdefault("ok", result), on_error=lambda failure, _p: results.setdefault("failed", failure))
    if job is not None:
        job.join(30)
    if "ok" in results:
        return status, ok(results["ok"])
    if "failed" in results:
        return status, failed(results["failed"])
    return status, None


class AdapterFlowTest(unittest.TestCase):
    def setUp(self):
        self.setup = Setup(self, profiles=True, count=1)
        self.shots = Path(self.setup.world.tmp) / "shots"
        self.setup.ctx.settings.save_image_request_dir(str(self.shots))
        self.controller = dv.DraftsController(self.setup.provider, jobs.JobRunner())

    def made(self):
        self.controller.open_target(target_of(self.setup.engines[0]))
        drive(self.controller)
        self.assertEqual(self.controller.state, "normal")

    def test_one_to_one_and_sixteen_to_nine_pngs_with_alt_are_automatically_added_unconfirmed(self):
        self.made()
        controller = self.controller
        controller.image_request_dialog()
        controller.image_request_toggle_heading(0)
        chosen = controller.image_request.ask["headings"][0]
        self.assertEqual(image_op(controller, "create"), ("started", "poll"))
        folder = next(item for item in self.shots.iterdir() if item.is_dir())
        request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        images = folder / "images"
        images.mkdir()
        thumb = write_png(images / "01-thumb.png", 1024, 1024)
        section = write_png(images / "02-section-1.png", 1280, 720, (226, 214, 198))
        result = {"schema": "chanceblog.image-result/1", "request_id": request["request_id"], "status": "completed", "error": "", "updated_at": request["requested_at"],
                  "files": [{"slot": "thumb", "path": "images/01-thumb.png", "width": 1024, "height": 1024, "bytes": len(thumb), "sha256": hashlib.sha256(thumb).hexdigest(), "alt": "자연광 아래 놓인 안내 종이 그림이에요"},
                            {"slot": "section-1", "path": "images/02-section-1.png", "width": 1280, "height": 720, "bytes": len(section), "sha256": hashlib.sha256(section).hexdigest(), "alt": "접수 순서를 차례로 보여 주는 그림이에요"}]}
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        before = (thumb, section)
        self.assertEqual(image_op(controller, "check"), ("started", "import"))
        self.assertEqual(image_op(controller, "import"), ("started", "done"))
        photos = controller.photos.manifest.photos
        self.assertEqual(len(photos), 2)
        self.assertEqual([photo.caption for photo in photos], ["자연광 아래 놓인 안내 종이 그림이에요", "접수 순서를 차례로 보여 주는 그림이에요"])
        self.assertEqual([photo.preferred_section for photo in photos], ["도입", chosen])
        self.assertEqual([photo.confirmed_by_user for photo in photos], [False, False])
        self.assertIn("이미지 2장이 도착했어요", controller.photos_card()["request"]["text"])
        self.assertEqual((Path(photos[0].local_path).read_bytes(), Path(photos[1].local_path).read_bytes()), (thumb, section))

    def test_a_missing_drive_shows_the_path_reason_and_switch_button_and_switches_only_when_pressed(self):
        bad = "E:\\work\\chanceblog-images"
        self.setup.ctx.settings.save_image_request_dir(bad)
        usable = Path(self.setup.world.tmp) / "usable-shots"
        self.made()
        controller = self.controller
        controller.image_request_dialog()
        with mock.patch.object(svc, "suggest_roots", return_value=(str(usable),)):
            self.assertEqual(image_op(controller, "create"), ("started", "failed"))
        card = controller.photos_card()["request"]
        self.assertEqual(card["state"], "idle")
        self.assertTrue(card["fix"]["visible"])
        self.assertEqual(card["fix"]["text"], T["pho_crew_fix_btn"])
        self.assertIn(str(usable), card["fix_note"])
        self.assertIn(bad, controller.notice[1], "실패 안내에 시도한 경로가 보인다")
        self.assertIn("없는 드라이브(E:)", controller.notice[1], "실패 이유가 보인다")
        self.assertIn(str(usable), controller.notice[1], "대체 폴더를 알려 준다")
        self.assertIn(bad, card["text"])
        self.assertEqual(self.setup.ctx.settings.image_request_dir(), bad, "실패만으로 설정을 바꾸지 않는다")
        self.assertEqual(controller.image_request.root_fix, str(usable))

        results = {}
        status, job = controller.start_image_request_switch(on_done=lambda result, _p: results.setdefault("ok", result), on_error=lambda failure, _p: results.setdefault("failed", failure))
        if job is not None:
            job.join(30)
        self.assertEqual(status, "started")
        self.assertNotIn("failed", results)
        self.assertEqual(controller.apply_image_request_result(results["ok"]), "done")
        self.assertEqual(self.setup.ctx.settings.image_request_dir(), str(usable), "누른 때에만 바뀐다")
        self.assertFalse(controller.photos_card()["request"]["fix"]["visible"])
        self.assertIn("바꿨어요", controller.notice[1])

        controller.image_request_dialog()
        self.assertEqual(image_op(controller, "create"), ("started", "poll"), "바꾼 폴더에서는 요청이 성공한다")
        self.assertEqual(len([item for item in usable.iterdir() if item.is_dir()]), 1)

    def test_a_tampered_file_is_refused_with_the_fixed_sentence_and_adds_nothing(self):
        self.made()
        controller = self.controller
        controller.image_request_dialog()
        self.assertEqual(image_op(controller, "create"), ("started", "poll"))
        folder = next(item for item in self.shots.iterdir() if item.is_dir())
        request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        images = folder / "images"
        images.mkdir()
        thumb = write_png(images / "01-thumb.png", 1024, 1024)
        good = {"schema": "chanceblog.image-result/1", "request_id": request["request_id"], "status": "completed", "error": "", "updated_at": request["requested_at"],
                "files": [{"slot": "thumb", "path": "images/01-thumb.png", "width": 1024, "height": 1024, "bytes": len(thumb), "sha256": hashlib.sha256(thumb).hexdigest(), "alt": "자연광 아래 놓인 안내 종이 그림이에요"}]}
        (folder / "result.json").write_text(json.dumps(good, ensure_ascii=False), encoding="utf-8")
        thumb_path = images / "01-thumb.png"
        thumb_path.write_bytes(thumb + b"tampered")
        self.assertEqual(image_op(controller, "check"), ("started", "import"))
        self.assertEqual(image_op(controller, "import"), ("started", "failed"))
        self.assertEqual(len(controller.photos.manifest.photos), 0)
        self.assertEqual(controller.photos_card()["request"]["state"], "invalid")
        self.assertEqual(controller.notice[1], T["pho_crew_unverified"])
        self.assertNotIn(str(self.shots), str(controller.notice) + str(controller.photos_card()))


if __name__ == "__main__":
    unittest.main()
