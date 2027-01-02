"""크루 이미지 요청 서비스(`service/image_request.py`, 결정 D-1199) 시험 — 전부 임시 폴더, 가짜 시계. 이 PC 의 실제 데이터 폴더·네트워크를 건드리지 않는다.

지키는 것:
  1) 요청 쓰기 — `<루트>/<request_id>/request.json` 하나, 한국 시각(+09:00), `guidelines_version v1.1`·기본 `natural_snapshot`·자리별 1:1 1024x1024 / 16:9 1280x720, 원자적 쓰기(임시 파일 0), 새 요청은 새 폴더.
  2) 루트 — settings.json > 환경 변수 `CHANCEBLOG_IMAGES_DIR` > 기본값, 절대 경로만. 링크·파일이면 거절.
  3) 키·토큰 모양이 있으면 폴더도 만들지 않고 거절하고, 오류 문장에 경로·요청 번호·글이 없다.
  4) 결과 상태 — 대기·진행·완료·실패, 10분(D-1206) 시간 초과, 모양이 틀린 결과는 `invalid`.
  5) 그림 파일 검증 — 자리마다 하나, `images/…` 상대 경로, 링크·클라우드 아님, 20MB 이하, 바이트 수·SHA-256 일치, 가로·세로가 자리 규격과 같음, `alt` 필수. 하나라도 걸리면 아무것도 넘기지 않고 고정 문장.
  6) 복원 — 저장한 초안 번호와 같은 가장 새 요청을 고르고, 정체 모를 폴더·깨진 파일은 건너뛴다.
"""
import dataclasses
import hashlib
import json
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
from chanceblog_desktop.content import image_request as ir  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import image_request as svc  # noqa: E402

DRAFT_A, DRAFT_B = "dd-" + "a" * 20, "dd-" + "0123456789abcdef0123"
UNIQ = "UNIQ-IMGREQ-q9z1"


def spec(**more):
    fields = dict(draft_id="", title="동네 병원 첫 방문", summary="예약과 접수 순서를 정리했어요.", headings=("첫 방문 전에 확인할 것", "접수와 대기 순서", "준비하면 좋은 것"),
                  selected_headings=(), style_preset="natural_snapshot", tone="haeyo", blog="naver_a", post_type="정보형", keywords=("동네 병원", "첫 방문"))
    fields.update(more)
    return fields


def result_of(request, status="completed", updated_at=None, files=None):
    return {"schema": ir.RESULT_SCHEMA, "request_id": request["request_id"], "status": status, "files": files if files is not None else [], "error": "", "updated_at": updated_at or request["requested_at"]}


def completed_files(request, folder, *, alt="그림이에요", body=b"\x89PNG\r\n\x1a\n-test-image", override=None):
    """요청의 자리마다 `images/0N-<slot>.png` 파일을 실제로 만들고 결과의 파일 칸을 만든다 — `override` 로 한 항목을 바꿔 끼운다."""
    images = Path(folder) / "images"
    images.mkdir(parents=True, exist_ok=True)
    found = []
    for index, slot in enumerate(request["slots"]):
        width, height = (1024, 1024) if slot["slot"] == "thumb" else (1280, 720)
        data = body + slot["slot"].encode()
        name = f"images/{index + 1:02d}-{slot['slot']}.png"
        (images / f"{index + 1:02d}-{slot['slot']}.png").write_bytes(data)
        item = dict(slot=slot["slot"], path=name, width=width, height=height, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), alt=alt)
        if override and index in override:
            item.update(override[index])
        found.append(item)
    return found


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.clock = ss.Clock()
        self.ctx = ss.make_ctx(tmp.name, clock=self.clock)
        self.root = self.tmp / "shots"
        self.ctx.settings.save_image_request_dir(str(self.root))

    def create(self, **more):
        return svc.create_request(self.ctx, spec(**more))

    def write_result(self, request, data):
        folder = self.root / request["request_id"]
        (folder / "result.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def folder(self, request):
        return self.root / request["request_id"]


class CreateTest(Base):
    def test_create_writes_one_request_with_kst_time_and_v11_guidelines(self):
        made = self.create(selected_headings=("접수와 대기 순서",))
        self.assertTrue(ir.is_request_id(made["request_id"]))
        folder = self.root / made["request_id"]
        self.assertEqual(sorted(item.name for item in folder.iterdir()), ["request.json"])
        saved = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, made)
        self.assertEqual(saved["guidelines_version"], "v1.1")
        self.assertEqual(saved["style_preset"], "natural_snapshot")
        self.assertIs(saved["no_text"], True)
        self.assertEqual(saved["requested_at"], "2026-11-02T10:30:12+09:00")
        self.assertEqual([(slot["slot"], slot["aspect_ratio"], slot["target_size"]) for slot in saved["slots"]], [("thumb", "1:1", "1024x1024"), ("section-1", "16:9", "1280x720")])
        self.assertEqual(saved["draft_id"], "")

    def test_a_new_request_gets_a_new_folder_and_keeps_the_old_one(self):
        first = self.create()
        second = self.create()
        self.assertNotEqual(first["request_id"], second["request_id"])
        self.assertEqual(sorted(item.name for item in self.root.iterdir()), sorted([first["request_id"], second["request_id"]]))
        self.assertEqual(json.loads((self.root / first["request_id"] / "request.json").read_text(encoding="utf-8")), first)

    def test_a_failed_write_leaves_no_temporary_file_and_no_path_in_the_error(self):
        def boom(path, data, **kwargs):
            raise AppError("FILE_WRITE_FAILED", {"경로": str(path)}, detail="denied")
        with mock.patch.object(svc, "write_json", side_effect=boom):
            error = self.assert_error(svc.create_request, self.ctx, spec())
        self.assertEqual(error.code, "FILE_WRITE_FAILED")
        self.assertEqual(error.slots["경로"], "이미지 요청 폴더")
        self.assertNotIn(str(self.tmp), str(error) + repr(error.slots) + error.detail)
        for folder in self.root.iterdir():
            self.assertEqual([item.name for item in folder.iterdir()], [])

    def test_a_secret_shaped_title_refuses_without_creating_the_root(self):
        error = self.assert_error(self.create, title="제목 " + "AI" + "za" + "B" * 35)
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertIn("키처럼 보이는 글", error.slots["항목"])
        self.assertFalse(self.root.exists(), "키 모양이 있으면 폴더도 만들지 않는다")
        self.assertNotIn("AIza", str(error) + repr(error.slots))

    def test_root_precedence_is_settings_then_environment_then_default(self):
        fresh = ss.make_ctx(self.tmp.name, clock=self.clock)
        if os.name == "nt":
            self.assertEqual(str(svc.root_of(fresh)), "E:\\work\\chanceblog-images")
        else:
            self.assertEqual(svc.root_of(fresh), fresh.workspace.root / "image-requests")
        env_root = self.tmp / "env-shots"
        from_env = dataclasses.replace(fresh, env={"CHANCEBLOG_IMAGES_DIR": str(env_root)})
        self.assertEqual(svc.root_of(from_env), env_root)
        both = dataclasses.replace(self.ctx, env={"CHANCEBLOG_IMAGES_DIR": str(env_root)})
        self.assertEqual(svc.root_of(both), self.root, "settings.json 값이 환경 변수보다 먼저다")

    def test_bad_roots_are_refused_without_a_path_in_the_error(self):
        for bad in ("../outside", "\\\\server\\share\\x", "relative/folder"):
            with self.subTest(bad=bad):
                with self.assertRaises(AppError) as caught:
                    self.ctx.settings.save_image_request_dir(bad)
                self.assertEqual(caught.exception.code, "SETTINGS_INVALID")
        bad_env = dataclasses.replace(self.ctx, env={"CHANCEBLOG_IMAGES_DIR": "relative/path"})
        bad_env.settings.save_image_request_dir("")
        error = self.assert_error(svc.root_of, bad_env)
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertNotIn("relative/path", str(error) + repr(error.slots))
        blocker = self.tmp / "a-file"
        blocker.write_text("x", encoding="utf-8")
        self.ctx.settings.save_image_request_dir(str(blocker))
        error = self.assert_error(self.create)
        self.assertEqual(error.code, "CONTENT_INVALID")

    def assert_error(self, call, *args, **kwargs):
        with self.assertRaises(AppError) as caught:
            call(*args, **kwargs)
        return caught.exception


class RootAvailabilityTest(Base):
    """요청 폴더를 쓸 수 없는 경우(없는 드라이브·쓰기 권한 없음·파일과 이름 겹침) — 경로·이유·대체 폴더를 알리고 설정은 함부로 바꾸지 않는다."""

    BAD_DRIVE = "E:\\work\\chanceblog-images"

    def test_a_missing_drive_reports_the_path_and_reason_and_suggests_a_usable_folder_without_touching_settings(self):
        self.ctx.settings.save_image_request_dir(self.BAD_DRIVE)
        error = self.assert_error(svc.create_request, self.ctx, spec())
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertEqual(error.slots["경로"], self.BAD_DRIVE)
        self.assertEqual(error.slots["이유"], svc.CAUSE_MISSING_DRIVE)
        self.assertIn(self.BAD_DRIVE, error.slots["항목"])
        self.assertIn("없는 드라이브(E:)", error.slots["항목"])
        suggestion = error.slots["제안"]
        self.assertTrue(suggestion)
        self.assertNotEqual(suggestion, self.BAD_DRIVE)
        self.assertIn(suggestion, error.slots["항목"])
        self.assertIsNone(ir.directory_problem(suggestion))
        self.assertEqual(self.ctx.settings.image_request_dir(), self.BAD_DRIVE, "오류 뒤에도 저장된 설정은 그대로다")
        diagnosis = svc.diagnose_root(self.ctx)
        self.assertEqual((diagnosis.ok, diagnosis.reason, diagnosis.path), (False, svc.CAUSE_MISSING_DRIVE, self.BAD_DRIVE))
        self.assertIn(suggestion, diagnosis.suggestions)
        for candidate in diagnosis.suggestions:
            self.assertIsNone(ir.directory_problem(candidate))
            self.assertTrue(svc.diagnose_root_path(candidate).ok)

    def test_an_existing_drive_still_passes_the_drive_check_the_same_way(self):
        with mock.patch.object(svc, "_drive_exists", return_value=True):
            diagnosis = svc.diagnose_root_path(self.BAD_DRIVE)
        self.assertNotEqual(diagnosis.reason, svc.CAUSE_MISSING_DRIVE)
        self.assertTrue(diagnosis.ok, "드라이브가 있으면 기존처럼 그 경로를 그대로 쓴다")

    def test_a_read_only_folder_reports_not_writable_with_its_path_and_keeps_settings(self):
        readonly = self.tmp / "readonly-shots"
        readonly.mkdir()
        os.chmod(readonly, 0o555)
        self.addCleanup(lambda: os.chmod(readonly, 0o755))
        self.ctx.settings.save_image_request_dir(str(readonly))
        error = self.assert_error(svc.create_request, self.ctx, spec())
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertEqual(error.slots["경로"], str(readonly))
        self.assertEqual(error.slots["이유"], svc.CAUSE_NOT_WRITABLE)
        self.assertIn(str(readonly), error.slots["항목"])
        self.assertIn("쓸 권한이 없어요", error.slots["항목"])
        self.assertEqual(self.ctx.settings.image_request_dir(), str(readonly))

    def test_a_file_with_the_same_name_reports_not_directory_with_its_path(self):
        blocker = self.tmp / "same-name-file"
        blocker.write_text("x", encoding="utf-8")
        self.ctx.settings.save_image_request_dir(str(blocker))
        error = self.assert_error(svc.create_request, self.ctx, spec())
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertEqual(error.slots["경로"], str(blocker))
        self.assertEqual(error.slots["이유"], svc.CAUSE_NOT_DIRECTORY)
        self.assertIn(str(blocker), error.slots["항목"])
        self.assertIn("같은 이름의 파일", error.slots["항목"])

    def test_mkdir_permission_error_is_reported_as_not_writable_with_path_and_suggestion(self):
        with mock.patch.object(Path, "mkdir", side_effect=PermissionError(13, "denied")):
            error = self.assert_error(svc.create_request, self.ctx, spec())
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertEqual(error.slots["경로"], str(self.root))
        self.assertEqual(error.slots["이유"], svc.CAUSE_NOT_WRITABLE)
        self.assertIn(str(self.root), error.slots["항목"])
        self.assertIn("제안", error.slots)
        self.assertEqual(self.ctx.settings.image_request_dir(), str(self.root), "설정은 그대로다")

    def test_choose_root_saves_the_chosen_folder_only_when_called_and_then_a_request_succeeds(self):
        self.ctx.settings.save_image_request_dir(self.BAD_DRIVE)
        self.assert_error(svc.create_request, self.ctx, spec())
        self.assertEqual(self.ctx.settings.image_request_dir(), self.BAD_DRIVE, "실패만으로는 바뀌지 않는다")
        chosen = self.tmp / "chosen-shots"
        self.assertEqual(svc.choose_root(self.ctx, str(chosen)), str(chosen))
        self.assertEqual(self.ctx.settings.image_request_dir(), str(chosen))
        made = self.create()
        self.assertTrue((chosen / made["request_id"] / "request.json").is_file())
        self.assertTrue(svc.diagnose_root(self.ctx).ok)

    def test_a_normal_folder_diagnoses_ok_with_no_suggestions_and_creates_the_request_as_before(self):
        diagnosis = svc.diagnose_root(self.ctx)
        self.assertTrue(diagnosis.ok)
        self.assertEqual(diagnosis.suggestions, ())
        self.assertEqual(svc.root_of(self.ctx), self.root)
        made = self.create()
        self.assertTrue((self.root / made["request_id"] / "request.json").is_file())

    def assert_error(self, call, *args, **kwargs):
        with self.assertRaises(AppError) as caught:
            call(*args, **kwargs)
        return caught.exception


class StateTest(Base):
    def test_states_follow_the_result_file_and_time_out_after_ten_minutes(self):         # D-1206: 30분 → 10분
        request = self.create()
        rid = request["request_id"]
        self.assertEqual(svc.check(self.ctx, rid, request).state, "queued")
        self.write_result(request, result_of(request, "queued"))
        self.assertEqual(svc.check(self.ctx, rid, request).state, "queued")
        self.clock.advance(minutes=9)
        self.assertEqual(svc.check(self.ctx, rid, request).state, "queued", "9분은 아직 대기다(D-1206: 10분 기준)")
        self.clock.advance(minutes=2)
        self.assertEqual(svc.check(self.ctx, rid, request).state, "timeout")
        self.write_result(request, result_of(request, "in_progress", updated_at=self.clock.now.isoformat()))
        self.assertEqual(svc.check(self.ctx, rid, request).state, "in_progress")
        self.clock.advance(minutes=11)
        self.assertEqual(svc.check(self.ctx, rid, request).state, "timeout")
        self.write_result(request, result_of(request, "failed"))
        self.assertEqual(svc.check(self.ctx, rid, request).state, "failed")

    def test_malformed_results_become_invalid_and_files_are_left_alone(self):
        request = self.create()
        rid = request["request_id"]
        bad_cases = {
            "모르는 칸": dict(result_of(request, "queued"), extra=1),
            "다른 번호": dict(result_of(request, "queued"), request_id="rq-20261229-173012-ffff"),
            "대기인데 파일": dict(result_of(request, "queued"), files=completed_files(request, self.folder(request))),
            "상태": dict(result_of(request, "done")),
            "alt 없음": result_of(request, "completed", files=completed_files(request, self.folder(request), alt="")),
            "치수 틀림": result_of(request, "completed", files=completed_files(request, self.folder(request), override={0: {"width": 1280, "height": 720}})),
        }
        for name, data in bad_cases.items():
            with self.subTest(case=name):
                self.write_result(request, data)
                before = (self.folder(request) / "result.json").read_bytes()
                reply = svc.check(self.ctx, rid, request)
                self.assertEqual((reply.state, reply.request), ("invalid", request))
                self.assertEqual((self.folder(request) / "result.json").read_bytes(), before, "읽기만 한다")
        self.assertEqual(svc.check(self.ctx, "rq-20261229-173012-ffff", request).state, "invalid")
        self.assertEqual(svc.check(self.ctx, rid, {}).state, "invalid")


class VerifyTest(Base):
    def test_completed_result_is_verified_and_keeps_slot_format_and_alt(self):
        request = self.create(selected_headings=("접수와 대기 순서",))
        files = completed_files(request, self.folder(request), alt="병원 안내 그림이에요")
        self.write_result(request, result_of(request, "completed", files=files))
        self.assertEqual(svc.check(self.ctx, request["request_id"], request).state, "completed")
        found = svc.verified_files(self.ctx, request["request_id"], request)
        self.assertEqual([(item["slot"], item["heading"], item["aspect_ratio"], item["target_size"], item["alt"]) for item in found],
                         [("thumb", "", "1:1", "1024x1024", "병원 안내 그림이에요"), ("section-1", "접수와 대기 순서", "16:9", "1280x720", "병원 안내 그림이에요")])
        self.assertEqual(Path(found[0]["path"]), self.folder(request) / "images" / "01-thumb.png")
        self.assertTrue(all(Path(item["path"]).is_absolute() for item in found))

    def test_any_tampering_refuses_every_file_with_the_fixed_sentence(self):
        request = self.create()
        rid = request["request_id"]
        folder = self.folder(request)
        good = completed_files(request, folder)
        self.write_result(request, result_of(request, "completed", files=good))

        def tampered(change):
            files = completed_files(request, folder)
            change(files)
            self.write_result(request, result_of(request, "completed", files=files))

        cases = {
            "해시 다름": lambda files: files[0].update(sha256="b" * 64),
            "바이트 수 다름": lambda files: files[0].update(bytes=files[0]["bytes"] + 1),
            "치수 다름": lambda files: files[0].update(width=1280, height=720),
            "파일 없음": lambda files: (folder / "images" / "01-thumb.png").unlink(),
            "파일 바뀜": lambda files: (folder / "images" / "01-thumb.png").write_bytes(b"changed"),
        }
        for name, change in cases.items():
            with self.subTest(case=name):
                files = completed_files(request, folder)
                change(files)
                self.write_result(request, result_of(request, "completed", files=files))
                with self.assertRaises(AppError) as caught:
                    svc.verified_files(self.ctx, rid, request)
                error = caught.exception
                self.assertEqual(error.code, "CONTENT_INVALID")
                self.assertEqual(error.slots["항목"], "이미지 요청 — 받은 이미지 파일을 확인할 수 없어 넣지 않았어요")
                self.assertNotIn(str(self.tmp), str(error) + repr(error.slots) + error.detail)
                self.assertNotIn(rid, str(error) + repr(error.slots))
        repaired = completed_files(request, folder)
        self.write_result(request, result_of(request, "completed", files=repaired))
        self.assertEqual(len(svc.verified_files(self.ctx, rid, request)), 1, "바로잡으면 다시 통과한다")

    def test_a_link_or_non_completed_result_is_refused(self):
        request = self.create()
        rid = request["request_id"]
        with self.assertRaises(AppError):
            svc.verified_files(self.ctx, rid, request)                       # 결과 없음
        self.write_result(request, result_of(request, "in_progress"))
        with self.assertRaises(AppError):
            svc.verified_files(self.ctx, rid, request)
        files = completed_files(request, self.folder(request))
        self.write_result(request, result_of(request, "completed", files=files))
        try:
            (self.folder(request) / "images" / "01-thumb.png").unlink()
            os.symlink(self.tmp / "elsewhere.png", self.folder(request) / "images" / "01-thumb.png")
        except (OSError, NotImplementedError):
            self.skipTest("링크를 만들 수 없는 환경")
        with self.assertRaises(AppError) as caught:
            svc.verified_files(self.ctx, rid, request)
        self.assertIn("확인할 수 없어", caught.exception.slots["항목"])

    def test_a_traversal_path_in_the_result_is_refused(self):
        request = self.create()
        files = completed_files(request, self.folder(request))
        outside = self.tmp / "secret.png"
        outside.write_bytes(b"x")
        files[0].update(path="images/../secret.png", bytes=1, sha256=hashlib.sha256(b"x").hexdigest())
        (self.folder(request) / "result.json").write_text(json.dumps(result_of(request, "completed", files=files), ensure_ascii=False), encoding="utf-8")
        self.assertEqual(svc.check(self.ctx, request["request_id"], request).state, "invalid")
        with self.assertRaises(AppError):
            svc.verified_files(self.ctx, request["request_id"], request)


class RestoreTest(Base):
    def write_request(self, request):
        folder = self.root / request["request_id"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "request.json").write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")

    def fixed(self, request_id, draft_id):
        return ir.build_request(request_id=request_id, draft_id=draft_id, title="긴 제목", summary="", headings=(), selected_headings=(), style_preset="natural_snapshot", tone="haeyo",
                                blog="naver_a", post_type="정보형", keywords=(), requested_at="2026-11-02T09:00:00+09:00")

    def test_find_latest_returns_the_newest_request_of_the_draft_and_skips_junk(self):
        older, newer, other = self.fixed("rq-20261102-090000-aaaa", DRAFT_A), self.fixed("rq-20261102-091000-bbbb", DRAFT_A), self.fixed("rq-20261102-092000-cccc", DRAFT_B)
        for item in (older, newer, other):
            self.write_request(item)
        junk = self.root / "not-a-request-id"
        junk.mkdir()
        broken = self.root / "rq-20261102-093000-dddd"
        broken.mkdir()
        (broken / "request.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(svc.find_latest_for_draft(self.ctx, DRAFT_A)["request_id"], "rq-20261102-091000-bbbb")
        self.assertEqual(svc.find_latest_for_draft(self.ctx, DRAFT_B)["request_id"], "rq-20261102-092000-cccc")
        self.assertIsNone(svc.find_latest_for_draft(self.ctx, "dd-" + "f" * 20))
        self.assertIsNone(svc.find_latest_for_draft(self.ctx, ""))
        self.assertIsNone(svc.find_latest_for_draft(self.ctx, "../bad"))

    def test_a_request_made_with_a_saved_draft_number_is_found_again_with_its_state(self):
        request = self.create(draft_id=DRAFT_A)
        found = svc.find_latest_for_draft(self.ctx, DRAFT_A)
        self.assertEqual(found, request)
        self.assertEqual(svc.check(self.ctx, found["request_id"], found).state, "queued")
        files = completed_files(request, self.folder(request))
        self.write_result(request, result_of(request, "completed", files=files))
        self.assertEqual(svc.check(self.ctx, found["request_id"], found).state, "completed")


# ---- 실패 기록·재시도(결정 D-1218) ----------------------------------------------------------------------------------------------------------
class FailureRecordTest(Base):
    def records(self):
        return svc.read_failures(self.ctx)

    def raw(self):
        return json.loads(svc.failure_path(self.ctx).read_text(encoding="utf-8"))

    def caught(self, call, *args, **kwargs):
        with self.assertRaises(AppError) as caught:
            call(*args, **kwargs)
        return caught.exception

    def test_a_path_failure_records_the_path_check_stage_kind_and_kst_time(self):
        bad = "E:\\work\\chanceblog-images"
        self.ctx.settings.save_image_request_dir(bad)
        error = self.caught(svc.create_request, self.ctx, spec())
        expected = {"at": "2026-11-02T10:30:12+09:00", "stage": "path_check", "kind": "path_unusable", "request_id": ""}
        self.assertEqual(error.image_failure, expected)
        self.assertEqual(self.records(), (expected,))
        self.assertEqual(self.raw()["schema"], svc.FAILURE_SCHEMA)
        self.assertEqual(ir.failure_text(error.image_failure), "실패 단계: 경로 검증 · 오류 종류: 요청 폴더를 쓸 수 없음 · 시각: 2026-11-02 10:30:12")
        text = svc.failure_path(self.ctx).read_text(encoding="utf-8")
        self.assertNotIn("E:", text, "경로는 기록에 없다")
        self.assertNotIn("work", text)

    def test_request_content_and_secret_failures_record_the_request_check_stage_without_the_text(self):
        error = self.caught(self.create, title="")
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("request_check", "content_invalid"))
        key = "AI" + "za" + "A" * 35
        error = self.caught(self.create, title="비밀 점검", keywords=(key,))
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("request_check", "content_invalid"))
        text = svc.failure_path(self.ctx).read_text(encoding="utf-8")
        self.assertNotIn(key, text, "비밀값 모양은 기록에 없다")
        self.assertNotIn("비밀 점검", text, "요청 글도 기록에 없다")
        self.assertEqual([item["kind"] for item in self.records()], ["content_invalid", "content_invalid"])

    def test_a_request_save_failure_records_the_request_save_stage_and_error_kind(self):
        real = svc.write_json

        def boom(path, data, **kwargs):
            if Path(path).name == svc.REQUEST_FILE:
                raise AppError("FILE_WRITE_FAILED", {"경로": str(path)}, detail="denied")
            return real(path, data, **kwargs)

        with mock.patch.object(svc, "write_json", side_effect=boom):
            error = self.caught(self.create)
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("request_save", "file_write_failed"))
        def full(path, data, **kwargs):
            if Path(path).name == svc.REQUEST_FILE:
                raise AppError("DISK_FULL", {"경로": str(path)}, detail="full")
            return real(path, data, **kwargs)
        with mock.patch.object(svc, "write_json", side_effect=full):
            error = self.caught(self.create)
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("request_save", "disk_full"))
        self.assertEqual([item["kind"] for item in self.records()], ["disk_full", "file_write_failed"], "최신이 먼저")

    def test_timeout_crew_failure_and_unreadable_result_record_their_stage_and_kind_once(self):
        request = self.create()
        rid = request["request_id"]
        self.assertIsNone(svc.check(self.ctx, rid, request).failure, "대기 중에는 실패가 없다")
        self.clock.advance(minutes=11)
        reply = svc.check(self.ctx, rid, request)
        self.assertEqual(reply.state, "timeout")
        self.assertEqual((reply.failure["stage"], reply.failure["kind"], reply.failure["at"]), ("response_wait", "timeout", "2026-11-02T10:41:12+09:00"))
        self.clock.advance(seconds=5)
        again = svc.check(self.ctx, rid, request)
        self.assertEqual(again.failure, reply.failure, "같은 요청의 같은 상태는 한 번만 기록한다")
        self.assertEqual(len(self.records()), 1)
        self.write_result(request, result_of(request, "failed"))
        reply = svc.check(self.ctx, rid, request)
        self.assertEqual(reply.state, "failed")
        self.assertEqual((reply.failure["stage"], reply.failure["kind"]), ("image_generate", "crew_failed"))
        self.write_result(request, dict(result_of(request, "queued"), extra=1))
        reply = svc.check(self.ctx, rid, request)
        self.assertEqual(reply.state, "invalid")
        self.assertEqual((reply.failure["stage"], reply.failure["kind"]), ("result_read", "result_invalid"))
        self.assertEqual([item["kind"] for item in self.records()], ["result_invalid", "crew_failed", "timeout"])

    def test_import_verification_failure_records_the_result_read_stage_and_its_kind(self):
        request = self.create()
        files = completed_files(request, self.folder(request))
        self.write_result(request, result_of(request, "completed", files=files))
        (self.folder(request) / "images" / "01-thumb.png").write_bytes(b"tampered")
        error = self.caught(svc.verified_files, self.ctx, request["request_id"], request)
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"], error.image_failure["request_id"]), ("result_read", "file_mismatch", request["request_id"]))
        (self.folder(request) / "result.json").unlink()
        error = self.caught(svc.verified_files, self.ctx, request["request_id"], request)
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("result_read", "result_invalid"))
        text = svc.failure_path(self.ctx).read_text(encoding="utf-8")
        self.assertNotIn("tampered", text)
        self.assertNotIn(str(self.root), text, "요청 폴더 경로는 기록에 없다")

    def test_nothing_secret_is_recorded_even_from_the_crew_error_and_unknown_tokens_become_fixed_values(self):
        request = self.create()
        key = "AI" + "za" + "B" * 35
        self.write_result(request, dict(result_of(request, "failed"), error=f"quota exceeded while using {key}"))
        reply = svc.check(self.ctx, request["request_id"], request)
        self.assertEqual(reply.state, "failed")
        text = svc.failure_path(self.ctx).read_text(encoding="utf-8")
        self.assertNotIn(key, text, "크루 결과의 오류 글은 기록하지 않는다")
        self.assertNotIn("quota", text)
        self.assertEqual(sorted(reply.failure), ["at", "kind", "request_id", "stage"], "기록은 시각·단계·종류·요청 번호뿐이다")
        record = svc.record_failure(self.ctx, stage=f"stage {key}", kind=f"Bearer {key}", request_id="../../etc/passwd")
        self.assertEqual((record["stage"], record["kind"], record["request_id"]), ("other", "unexpected", ""), "닫힌 목록 밖의 값은 고정 대체값")
        text = svc.failure_path(self.ctx).read_text(encoding="utf-8")
        self.assertNotIn(key, text)
        self.assertNotIn("passwd", text)
        self.assertEqual(len(self.records()), 2)

    def test_the_record_file_keeps_the_newest_twenty_and_a_broken_file_reads_as_empty(self):
        for _ in range(25):
            self.clock.advance(seconds=1)
            svc.record_failure(self.ctx, stage="request_save", kind="file_write_failed")
        records = self.records()
        self.assertEqual(len(records), svc.MAX_FAILURES)
        self.assertEqual(records[0]["at"], "2026-11-02T10:30:37+09:00")
        self.assertTrue(all(item["stage"] == "request_save" for item in records))
        svc.failure_path(self.ctx).write_text("{broken", encoding="utf-8")
        self.assertEqual(self.records(), (), "깨진 기록 파일은 없는 것으로 본다")
        self.assertIsNotNone(svc.record_failure(self.ctx, stage="request_save", kind="file_write_failed"), "깨진 파일 위에 새 기록을 쓴다")
        self.assertEqual(len(self.records()), 1)

    def test_a_record_that_cannot_be_written_never_hides_the_original_error(self):
        bad = "E:\\work\\chanceblog-images"
        self.ctx.settings.save_image_request_dir(bad)
        with mock.patch.object(svc, "write_json", side_effect=AppError("FILE_WRITE_FAILED", {"경로": "x"}, detail="denied")):
            error = self.caught(svc.create_request, self.ctx, spec())
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertIn("없는 드라이브(E:)", error.slots["항목"], "본래 오류와 문장이 그대로다")
        self.assertIsNone(getattr(error, "image_failure", None), "기록을 못 쓰면 달지 않는다")
        self.assertEqual(self.records(), ())

    def test_restore_and_root_switch_failures_record_the_path_check_stage(self):
        request = self.create()
        self.ctx.settings.save_image_request_dir("E:\\work\\chanceblog-images")
        error = self.caught(svc.verified_files, self.ctx, request["request_id"], request)
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"], error.image_failure["request_id"]), ("path_check", "path_unusable", request["request_id"]))
        error = self.caught(svc.find_latest_for_draft, self.ctx, DRAFT_A)
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("path_check", "path_unusable"))
        error = self.caught(svc.choose_root, self.ctx, "E:\\work\\chanceblog-images")
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("path_check", "path_unusable"))
        self.assertEqual(len(self.records()), 3)
        self.assertEqual(self.ctx.settings.image_request_dir(), "E:\\work\\chanceblog-images", "실패만으로 설정을 바꾸지 않는다")


class RetryTest(Base):
    def caught(self, call, *args, **kwargs):
        with self.assertRaises(AppError) as caught:
            call(*args, **kwargs)
        return caught.exception

    def test_retry_sends_the_same_draft_and_values_to_a_new_folder_and_keeps_the_old_request(self):
        first = self.create(draft_id=DRAFT_A, selected_headings=("접수와 대기 순서",))
        self.clock.advance(seconds=30)
        second = svc.retry_request(self.ctx, first)
        self.assertNotEqual(second["request_id"], first["request_id"], "재시도는 새 요청 번호 = 새 폴더")
        self.assertEqual(sorted(item.name for item in self.root.iterdir()), sorted([first["request_id"], second["request_id"]]))
        for key in ("draft_id", "title", "summary", "headings", "slots", "style", "style_preset", "no_text", "guidelines_version", "tone", "blog", "post_type", "keywords"):
            self.assertEqual(second[key], first[key], key)
        self.assertEqual(second["draft_id"], DRAFT_A, "같은 초안으로 보낸다")
        self.assertEqual(second["requested_at"], "2026-11-02T10:30:42+09:00")
        self.assertEqual(json.loads((self.root / first["request_id"] / "request.json").read_text(encoding="utf-8")), first, "앞 요청 폴더는 그대로 남는다")
        self.assertEqual(json.loads((self.root / second["request_id"] / "request.json").read_text(encoding="utf-8")), second)

    def test_retry_with_a_bad_previous_request_is_refused_and_recorded(self):
        before = list(self.root.iterdir()) if self.root.exists() else []
        error = self.caught(svc.retry_request, self.ctx, {"request_id": "rq-20261102-103012-aaaa"})
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("request_check", "content_invalid"))
        self.assertEqual(list(self.root.iterdir()) if self.root.exists() else [], before, "거절하면 아무것도 만들지 않는다")
        self.assertEqual(len(svc.read_failures(self.ctx)), 1)

    def test_retry_when_the_folder_is_unusable_records_the_path_check_stage(self):
        first = self.create()
        self.ctx.settings.save_image_request_dir("E:\\work\\chanceblog-images")
        error = self.caught(svc.retry_request, self.ctx, first)
        self.assertEqual((error.image_failure["stage"], error.image_failure["kind"]), ("path_check", "path_unusable"))


if __name__ == "__main__":
    unittest.main()
