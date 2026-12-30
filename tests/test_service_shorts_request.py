"""'쇼츠로 보내기' 서비스(`service/shorts_request.py`, 결정 D-1201) 시험 — 전부 임시 폴더, 가짜 시계. 이 PC 의 실제 데이터 폴더·네트워크를 건드리지 않는다.

지키는 것:
  1) 요청 쓰기 — `<루트>/<request_id>/request.json` 하나, 한국 시각(+09:00), `crew.video-request/1`·`voice` 객체(edge)·`stock` pixabay·1080×1920 30fps·`requester` chanceblog-desktop,
     원자적 쓰기(임시 파일 0), 새 요청은 새 폴더.
  2) 루트 — settings.json `shorts_request_dir` > 환경 변수 `CREW_SHORTS_DIR` > 기본값(윈도 `D:\\CrewShorts`, 그 밖은 데이터 폴더 아래 `crew-shorts`), 절대 경로만. 링크·파일이면 거절.
  3) 재료 — 파일이 없거나 폴더·링크·클라우드·300MB 초과·전체 1GB 초과는 폴더도 만들지 않고 거절, 오류 문장에 경로·파일 이름 없음.
  4) 키·토큰 모양이 있으면 폴더도 만들지 않고 거절하고, 오류 문장에 경로·요청 번호·글이 없다.
  5) 결과 상태 — 대기·진행·완료·실패, 10분(D-1206) 시간 초과, 모양이 틀린 결과는 `invalid`.
  6) 완료 산출물 — `out/short.mp4` 가 `out` 폴더 안의 보통 파일(링크·클라우드 아님)이고 결과의 바이트 수와 같아야 한다.
"""
import dataclasses
import json
import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import service_support as ss  # noqa: E402
from chanceblog_desktop.content import shorts_request as sr  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import shorts_request as svc  # noqa: E402

BODY = "겨울 아침에는 자동차 시동이 늦게 걸릴 때가 많아요. 그럴 때는 배터리를 먼저 의심해 보세요. 추운 날에는 배터리 성능이 떨어져요. 단자를 깨끗이 닦아 주면 좋아요."


def result_of(request, status="completed", updated_at=None, **overrides):
    count = len(request["script"])
    output = None if status != "completed" else {"path": "out/short.mp4", "width": 1080, "height": 1920, "fps": 30, "durationSec": 38.4, "bytes": 100, "sha256": "a" * 64,
                                                  "video_codec": "h264", "pix_fmt": "yuv420p", "audio_codec": "aac", "audio_hz": 48000, "channels": 2}
    data = {"schema": sr.RESULT_SCHEMA, "request_id": request["request_id"], "status": status, "stage": "verify" if status == "completed" else "render",
            "progress": 100 if status == "completed" else 40, "output": output,
            "captions": {"ass": "out/subtitles.ass", "srt": "out/subtitles.srt", "cues": count, "burned": True} if status == "completed" else None,
            "audio": {"path": "out/voice.wav", "provider": "edge", "voice": "ko-KR-SunHiNeural"} if status == "completed" else None,
            "credits": [], "cost_krw": 0, "warnings": [], "error": "", "updated_at": updated_at or request["requested_at"]}
    if status == "failed":
        data["error"] = "RENDER_FAILED: 실패"
    data.update(overrides)
    return data


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.clock = ss.Clock()
        self.ctx = ss.make_ctx(tmp.name, clock=self.clock)
        self.root = self.tmp / "shorts-out"
        self.ctx.settings.save_shorts_request_dir(str(self.root))
        self.media = self.tmp / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.photo = self.media / "battery.jpg"
        self.photo.write_bytes(b"\xff\xd8\xff\xe0" + b"photo-bytes")
        self.clip = self.media / "engine.mp4"
        self.clip.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"video-bytes")

    def spec(self, **more):
        fields = dict(draft_id="dd-" + "a" * 20, title="겨울철 자동차 배터리 관리 3가지", body=BODY, materials=[str(self.photo), str(self.clip)])
        fields.update(more)
        return fields

    def create(self, **more):
        return svc.create_request(self.ctx, self.spec(**more))

    def folder(self, request):
        return self.root / request["request_id"]

    def write_result(self, request, data):
        folder = self.folder(request)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "result.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def assert_error(self, call, *args, **kwargs):
        with self.assertRaises(AppError) as caught:
            call(*args, **kwargs)
        return caught.exception


class CreateTest(Base):
    def test_create_writes_one_request_with_kst_time_and_the_voice_object(self):
        made = self.create()
        self.assertTrue(sr.is_request_id(made["request_id"]))
        self.assertTrue(made["request_id"].startswith("vd-"))
        folder = self.folder(made)
        self.assertEqual(sorted(item.name for item in folder.iterdir()), ["request.json"])
        saved = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, made)
        self.assertEqual(set(saved), set(sr.REQUEST_KEYS))
        self.assertEqual(saved["schema"], "crew.video-request/1")
        self.assertEqual(saved["requester"], "chanceblog-desktop")
        self.assertEqual(saved["source"], "blog")
        self.assertEqual(saved["requested_at"], "2026-11-02T10:30:12+09:00")
        self.assertEqual(saved["voice"], {"provider": "edge", "name": "", "rate": 0})
        self.assertEqual(saved["stock"], {"provider": "pixabay", "fallback": "kenburns"})
        self.assertEqual(saved["format"], {"width": 1080, "height": 1920, "fps": 30})
        self.assertEqual([(item["id"], item["kind"]) for item in saved["materials"]], [("m1", "image"), ("m2", "video")])
        self.assertTrue(3 <= len(saved["script"]) <= 14)
        self.assertEqual(saved["script"][0]["visual"], {"kind": "own", "asset": str(self.photo), "query": ""})

    def test_selected_sentences_are_written_and_too_few_are_refused_without_a_folder(self):
        texts = sr.script_from_body(BODY, title="겨울철 자동차 배터리 관리 3가지")
        self.assertGreaterEqual(len(texts), 4)
        made = self.create(selected=(0, 2, 3))
        saved = json.loads((self.folder(made) / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(set(saved), set(sr.REQUEST_KEYS))
        self.assertEqual([item["text"] for item in saved["script"]], [texts[0], texts[2], texts[3]])
        self.assertEqual(saved["script"][0]["visual"], {"kind": "own", "asset": str(self.photo), "query": ""})
        self.assertEqual(saved["script"][1]["visual"]["asset"], str(self.clip))
        self.assertEqual(saved["script"][2]["visual"]["kind"], "auto")
        before = sorted(item.name for item in self.root.iterdir())
        for selected in ((), (0, 1), (0, 1, 99)):
            with self.subTest(selected=selected):
                error = self.assert_error(self.create, selected=selected)
                self.assertEqual(error.code, "CONTENT_INVALID")
                self.assertEqual(sorted(item.name for item in self.root.iterdir()), before, "거절하면 새 요청 폴더를 만들지 않는다")
        self.assertIn("세 문장 이상 선택", self.assert_error(self.create, selected=(0, 1)).slots["항목"])

    def test_too_few_selected_sentences_refuse_before_creating_the_root(self):
        error = self.assert_error(self.create, selected=())
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertIn("세 문장 이상 선택", error.slots["항목"])
        self.assertFalse(self.root.exists(), "고른 문장이 모자라면 요청 폴더 자체를 만들지 않는다")

    def test_a_new_request_gets_a_new_folder_and_keeps_the_old_one(self):
        first = self.create()
        second = self.create()
        self.assertNotEqual(first["request_id"], second["request_id"])
        self.assertEqual(sorted(item.name for item in self.root.iterdir()), sorted([first["request_id"], second["request_id"]]))
        self.assertEqual(json.loads((self.folder(first) / "request.json").read_text(encoding="utf-8")), first)

    def test_a_failed_write_leaves_no_temporary_file_and_no_path_in_the_error(self):
        def boom(path, data, **kwargs):
            raise AppError("FILE_WRITE_FAILED", {"경로": str(path)}, detail="denied")
        with mock.patch.object(svc, "write_json", side_effect=boom):
            error = self.assert_error(svc.create_request, self.ctx, self.spec())
        self.assertEqual(error.code, "FILE_WRITE_FAILED")
        self.assertEqual(error.slots["경로"], "쇼츠 요청 폴더")
        self.assertNotIn(str(self.tmp), str(error) + repr(error.slots) + error.detail)
        for folder in self.root.iterdir():
            self.assertEqual([item.name for item in folder.iterdir()], [])

    def test_a_secret_shaped_title_or_body_refuses_without_creating_the_root(self):
        secret = "AI" + "za" + "B" * 35
        for more in ({"title": "제목 " + secret}, {"body": BODY + " " + secret + " 문장이에요."}):
            with self.subTest(more=list(more)):
                error = self.assert_error(self.create, **more)
                self.assertEqual(error.code, "CONTENT_INVALID")
                self.assertIn("키처럼 보이는 글", error.slots["항목"])
                self.assertFalse(self.root.exists(), "키 모양이 있으면 폴더도 만들지 않는다")
                self.assertNotIn("AIza", str(error) + repr(error.slots))

    def test_short_body_is_refused_with_a_fixed_sentence_and_no_folder(self):
        error = self.assert_error(self.create, body="두 문장뿐이에요. 정말로요.")
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertIn("세 문장 이상", error.slots["항목"])
        self.assertFalse(self.root.exists())

    def test_root_precedence_is_settings_then_environment_then_default(self):
        fresh = ss.make_ctx(self.tmp.name, clock=self.clock)
        if os.name == "nt":
            self.assertEqual(str(svc.root_of(fresh)), "D:\\CrewShorts")
        else:
            self.assertEqual(svc.root_of(fresh), fresh.workspace.root / "crew-shorts")
        env_root = self.tmp / "env-shorts"
        from_env = dataclasses.replace(fresh, env={"CREW_SHORTS_DIR": str(env_root)})
        self.assertEqual(svc.root_of(from_env), env_root)
        both = dataclasses.replace(self.ctx, env={"CREW_SHORTS_DIR": str(env_root)})
        self.assertEqual(svc.root_of(both), self.root, "settings.json 값이 환경 변수보다 먼저다")

    def test_bad_roots_are_refused_without_a_path_in_the_error(self):
        for bad in ("../outside", "\\\\server\\share\\x", "relative/folder"):
            with self.subTest(bad=bad):
                with self.assertRaises(AppError) as caught:
                    self.ctx.settings.save_shorts_request_dir(bad)
                self.assertNotIn(str(self.tmp), str(caught.exception) + repr(caught.exception.slots))
        bad_env = dataclasses.replace(ss.make_ctx(self.tmp.name, clock=self.clock), env={"CREW_SHORTS_DIR": "relative/path"})
        error = self.assert_error(svc.root_of, bad_env)
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertNotIn("relative/path", str(error) + repr(error.slots))

    def test_a_file_blocking_the_root_is_refused(self):
        blocker = self.tmp / "blocker"
        blocker.write_text("x", encoding="utf-8")
        self.ctx.settings.save_shorts_request_dir(str(blocker))
        error = self.assert_error(self.create)
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertEqual(error.slots["항목"], "쇼츠 요청 — " + sr._R_DIR)


class MaterialTest(Base):
    def test_missing_relative_directory_or_symlinked_materials_are_refused(self):
        link = self.media / "link.jpg"
        try:
            os.symlink(self.photo, link)
            linked = str(link)
        except (OSError, NotImplementedError):
            linked = None
        cases = ["relative/a.jpg", str(self.media / "missing.jpg"), str(self.media)]
        if linked:
            cases.append(linked)
        for path in cases:
            with self.subTest(path=path):
                error = self.assert_error(self.create, materials=[path])
                self.assertEqual(error.code, "CONTENT_INVALID")
                self.assertFalse(self.root.exists())
                self.assertNotIn(str(self.tmp), str(error) + repr(error.slots))

    def test_a_material_over_300mb_or_total_over_1gb_is_refused(self):
        with mock.patch.object(svc, "MAX_MATERIAL_BYTES", self.photo.stat().st_size - 1):
            error = self.assert_error(self.create, materials=[str(self.photo)])
        self.assertIn("300MB", error.slots["항목"])
        two = self.media / "second.jpg"
        two.write_bytes(b"\xff\xd8\xff\xe0second")
        with mock.patch.object(svc, "MAX_TOTAL_BYTES", self.photo.stat().st_size + two.stat().st_size - 1):
            error = self.assert_error(self.create, materials=[str(self.photo), str(two)])
        self.assertIn("1GB", error.slots["항목"])
        self.assertFalse(self.root.exists())


class CheckTest(Base):
    def test_missing_or_waiting_results_are_queued_and_10_minutes_makes_timeout(self):    # D-1206: 30분 → 10분
        made = self.create()
        self.assertEqual(svc.check(self.ctx, made["request_id"], made).state, "queued")
        later = ss.make_ctx(self.tmp.name, clock=lambda: self.clock() + timedelta(minutes=11))
        later.settings.save_shorts_request_dir(str(self.root))
        self.assertEqual(svc.check(later, made["request_id"], made).state, "timeout")
        early = ss.make_ctx(self.tmp.name, clock=lambda: self.clock() + timedelta(minutes=9))
        early.settings.save_shorts_request_dir(str(self.root))
        self.assertEqual(svc.check(early, made["request_id"], made).state, "queued", "9분은 아직 대기다(D-1206: 10분 기준)")
        self.write_result(made, result_of(made, status="in_progress", updated_at="2026-11-02T10:40:00+09:00"))
        self.assertEqual(svc.check(self.ctx, made["request_id"], made).state, "in_progress")
        self.write_result(made, result_of(made, status="completed"))
        self.assertEqual(svc.check(self.ctx, made["request_id"], made).state, "completed")
        self.write_result(made, result_of(made, status="failed"))
        self.assertEqual(svc.check(self.ctx, made["request_id"], made).state, "failed")

    def test_a_malformed_result_or_request_is_invalid(self):
        made = self.create()
        self.write_result(made, {"schema": sr.RESULT_SCHEMA, "request_id": made["request_id"], "status": "completed"})
        self.assertEqual(svc.check(self.ctx, made["request_id"], made).state, "invalid")
        self.assertEqual(svc.check(self.ctx, "vd-00000000-000000-0000", made).state, "invalid")
        broken = dict(made, title="x" * 200)
        self.assertEqual(svc.check(self.ctx, made["request_id"], broken).state, "invalid")

    def test_completed_output_checks_the_file_in_out_next_to_the_request(self):
        made = self.create()
        self.write_result(made, result_of(made, status="completed", output=None))                    # 모양이 틀린 완료 결과
        error = self.assert_error(svc.completed_output, self.ctx, made["request_id"], made)
        self.assertEqual(error.code, "CONTENT_INVALID")
        out = self.folder(made) / "out"
        out.mkdir(parents=True, exist_ok=True)
        video = out / "short.mp4"
        video.write_bytes(b"x" * 100)
        result = result_of(made, status="completed")
        self.write_result(made, result)
        found = svc.completed_output(self.ctx, made["request_id"], made)
        self.assertEqual(Path(found["path"]), video)
        self.assertEqual((found["bytes"], found["durationSec"], found["sha256"]), (100, 38.4, "a" * 64))
        video.unlink()
        self.assertEqual(self.assert_error(svc.completed_output, self.ctx, made["request_id"], made).slots["항목"], "쇼츠 요청 — " + svc._R_OUTPUT)
        video.write_bytes(b"x" * 99)
        self.assertEqual(self.assert_error(svc.completed_output, self.ctx, made["request_id"], made).code, "CONTENT_INVALID")


class PendingTest(Base):
    """D-1206 — 앱을 껐다 켜도 보낸 쇼츠 요청의 대기·완료 상태를 되살리는 pending.json."""

    def test_pending_pointer_round_trips_and_is_cleared(self):
        request = self.create()
        self.assertEqual(svc.read_pending(self.ctx)["request_id"], request["request_id"])
        found = svc.pending_request(self.ctx)
        self.assertEqual((found[0], found[1]), (request, "queued"))
        self.write_result(request, result_of(request, "completed"))
        self.assertEqual(svc.pending_request(self.ctx)[1], "completed")
        self.assertTrue(svc.clear_pending(self.ctx))
        self.assertIsNone(svc.read_pending(self.ctx))
        self.assertIsNone(svc.pending_request(self.ctx))
        self.assertFalse(svc.clear_pending(self.ctx), "이미 없으면 False")

    def test_a_new_request_replaces_the_pointer_and_stays_outside_the_request_root(self):
        first = self.create()
        second = self.create()
        self.assertEqual(svc.read_pending(self.ctx)["request_id"], second["request_id"])
        self.assertNotEqual(first["request_id"], second["request_id"])
        self.assertEqual(svc.pending_path(self.ctx).name, "pending.json")
        self.assertNotIn(self.root, svc.pending_path(self.ctx).parents, "요청 폴더가 아니라 사용자 데이터 폴더에 둔다")
        self.assertEqual(sorted(item.name for item in svc.pending_path(self.ctx).parent.iterdir()), ["pending.json"])

    def test_a_broken_or_link_shaped_pending_file_is_ignored(self):
        path = svc.pending_path(self.ctx)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{broken", encoding="utf-8")
        self.assertIsNone(svc.read_pending(self.ctx))
        path.write_text(json.dumps({"schema": svc.PENDING_SCHEMA, "request_id": "../bad", "requested_at": "2026-12-30T14:00:12+09:00"}), encoding="utf-8")
        self.assertIsNone(svc.read_pending(self.ctx))
        path.unlink()
        target = self.tmp / "elsewhere.json"
        target.write_text(json.dumps({"schema": svc.PENDING_SCHEMA, "request_id": "vd-20261230-140012-3f9a", "requested_at": "2026-12-30T14:00:12+09:00"}), encoding="utf-8")
        try:
            os.symlink(target, path)
        except (OSError, NotImplementedError):
            self.skipTest("링크를 만들 수 없는 환경")
        self.assertIsNone(svc.read_pending(self.ctx))
        self.assertFalse(svc.clear_pending(self.ctx), "링크는 지우지 않는다")
        self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
