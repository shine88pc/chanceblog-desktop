"""사진 → 글감 서비스(`service/photo_draft.py`, 결정 D-1200) 시험 — 전부 임시 폴더, 가짜 시계. 이 PC 의 실제 데이터 폴더·네트워크를 건드리지 않는다.

지키는 것:
  1) 요청 쓰기 — `<루트>/<request_id>/request.json` 하나(칸 정확히 11개), 한국 시각(+09:00), 사진 경로·바이트 수·SHA-256, 말투 참고 글 본문(앞 4,000자), 원자적 쓰기(임시 파일 0), 새 요청은 새 폴더, `pending.json` 에 번호를 기억한다.
  2) 루트 — settings.json > 환경 변수 `CHANCEBLOG_PHOTO_DRAFTS_DIR` > 기본값, 절대 경로만. 링크·파일이면 거절.
  3) 키·토큰 모양이 있으면 폴더도 만들지 않고 거절하고, 오류 문장에 경로·요청 번호·글이 없다.
  4) 결과 상태 — 대기·진행·완료·실패·거절, 10분(D-1206) 시간 초과, 모양이 틀린 결과는 `invalid`.
  5) 사진 재확인 — 완료 결과의 사진마다 파일이 그대로인지(크기·SHA-256) 다시 보고, 달라진 사진은 넣지 않고 `missing` 으로 돌려준다(나머지는 넣는다).
  6) 복원 — `pending.json` 이 가리키는 요청을 찾고, 정체 모를 파일·링크는 건너뛴다.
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
import scan_samples  # noqa: E402
from chanceblog_desktop.content import photo_draft as pd  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import photo_draft as svc  # noqa: E402
from chanceblog_desktop.service import references as refs  # noqa: E402


def result_of(request, status="completed", updated_at=None, draft=None, placements=None, error=""):
    return {"schema": pd.RESULT_SCHEMA, "request_id": request["request_id"], "status": status, "draft": draft, "placements": placements if placements is not None else [],
            "error": error, "updated_at": updated_at or request["requested_at"]}


def completed_payload(request, *, alt="사진에 보이는 풍경이에요", caption="도서관 입구", section="도입"):
    body = "첫 문단이에요.\n\n소제목 첫째\n\n" + "".join(f"사진을 붙였어요.\n\n[이미지 {index + 1}]\n\n" for index in range(request["count"])) + "마무리 문단이에요."
    placements = []
    for index, item in enumerate(request["photos"]):
        placements.append({"photo_id": item["photo_id"], "slot": index + 1, "section": section if index == 0 else "소제목 첫째", "caption": caption, "alt": alt,
                           "uncertain_label": index == request["count"] - 1 and request["count"] > 1, "uncertain_reason": "물건이 확실하지 않음" if index == request["count"] - 1 and request["count"] > 1 else ""})
    return {"title": request["title"], "body": body, "warnings": ["사진 2는 '확인 필요'로 표시했어요."] if request["count"] > 1 else []}, placements


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.clock = ss.Clock()
        self.ctx = ss.make_ctx(tmp.name, clock=self.clock)
        self.root = self.tmp / "photo-drafts-out"
        self.ctx.settings.save_photo_draft_dir(str(self.root))

    def make_photo(self, name="01.jpg", data=None):
        path = self.tmp / "pictures" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if data is not None else b"\xff\xd8\xff\xe0" + name.encode() + b"-photo-bytes")
        return str(path)

    def spec(self, **more):
        fields = dict(title="아이랑 동네 도서관 다녀온 날", memo="오랜만에 도서관에 갔어요.\n아이가 고른 공룡 그림책을 빌려 왔어요.", photos=[self.make_photo("01.jpg"), self.make_photo("02.png")], ref_ids=[])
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
    def test_create_writes_one_request_with_kst_time_and_pending_pointer(self):
        made = self.create()
        self.assertTrue(pd.is_request_id(made["request_id"]))
        self.assertTrue(made["request_id"].startswith("pd-"))
        folder = self.folder(made)
        self.assertEqual(sorted(item.name for item in folder.iterdir()), ["request.json"])
        saved = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, made)
        self.assertEqual(set(saved), set(pd.REQUEST_KEYS))
        self.assertEqual(saved["guidelines_version"], "photo-draft-v1")
        self.assertEqual(saved["requested_at"], "2026-11-02T10:30:12+09:00")
        self.assertEqual([(item["photo_id"], item["order"], item["ext"]) for item in saved["photos"]], [("p001", 1, "jpg"), ("p002", 2, "png")])
        for item in saved["photos"]:
            data = Path(item["path"]).read_bytes()
            self.assertEqual((item["bytes"], item["sha256"]), (len(data), hashlib.sha256(data).hexdigest()))
        self.assertEqual(saved["rules"], pd.RULES)
        pending = svc.read_pending(self.ctx)
        self.assertEqual(pending["request_id"], made["request_id"])
        self.assertEqual(pending["requested_at"], made["requested_at"])
        self.assertEqual(sorted(item.name for item in svc.pending_path(self.ctx).parent.iterdir() if item.is_file()), ["pending.json"])

    def test_style_references_come_from_the_reference_library(self):
        body = "주말 아침, 아이가 먼저 일어나서 창을 열었어요. " * 200
        ref = refs.add_reference(self.ctx, title="공동육아는 재밌어", body=body)
        made = self.create(ref_ids=[ref.ref_id])
        self.assertEqual(len(made["style_references"]), 1)
        chosen = made["style_references"][0]
        self.assertEqual((chosen["ref_id"], chosen["usage"]), (ref.ref_id, "style_only"))
        self.assertEqual(len(chosen["body"]), 4000)
        self.assertEqual(chosen["chars"], len(body))
        self.assertTrue(chosen["truncated"])

    def test_too_many_photos_refs_or_bad_refs_are_refused_before_writing(self):
        paths = [self.make_photo(f"{index:02d}.jpg") for index in range(9)]
        error = self.assert_error(self.create, photos=paths)
        self.assertIn("1장에서 8장", error.slots["항목"])
        self.assertFalse(self.root.exists(), "장수가 틀리면 폴더도 만들지 않는다")
        error = self.assert_error(self.create, ref_ids=["aaaaaaaa", "bbbbbbbb", "cccccccc"])
        self.assertEqual(error.code, "CONTENT_INVALID")
        error = self.assert_error(self.create, ref_ids=["missing1"])
        self.assertIn("말투 참고 글을 읽을 수 없어", error.slots["항목"])
        self.assertFalse(self.root.exists())
        error = self.assert_error(self.create, photos=[str(self.tmp / "pictures" / "none.jpg")])
        self.assertIn("사진 파일을 읽을 수 없어", error.slots["항목"])

    def test_a_big_or_unsupported_photo_is_refused(self):
        big = self.tmp / "pictures" / "big.jpg"
        big.parent.mkdir(parents=True, exist_ok=True)
        with open(big, "wb") as handle:
            handle.truncate(pd.MAX_PHOTO_BYTES + 1)
        error = self.assert_error(self.create, photos=[str(big)])
        self.assertIn("사진 파일을 읽을 수 없어", error.slots["항목"])
        gif = self.make_photo("a.gif")
        error = self.assert_error(self.create, photos=[gif])
        self.assertIn("지원하지 않는 형식이에요", error.slots["항목"])
        self.assertFalse(self.root.exists())

    def test_a_new_request_gets_a_new_folder_and_keeps_the_old_one(self):
        first = self.create()
        self.clock.advance(minutes=1)
        second = self.create()
        self.assertNotEqual(first["request_id"], second["request_id"])
        self.assertEqual(sorted(item.name for item in self.root.iterdir()), sorted([first["request_id"], second["request_id"]]))
        self.assertEqual(json.loads((self.root / first["request_id"] / "request.json").read_text(encoding="utf-8")), first)
        self.assertEqual(svc.read_pending(self.ctx)["request_id"], second["request_id"], "보낸 요청 번호는 새 요청으로 바뀐다")

    def test_a_failed_write_leaves_no_temporary_file_and_no_path_in_the_error(self):
        def boom(path, data, **kwargs):
            raise AppError("FILE_WRITE_FAILED", {"경로": str(path)}, detail="denied")
        with mock.patch.object(svc, "write_json", side_effect=boom):
            error = self.assert_error(svc.create_request, self.ctx, self.spec())
        self.assertEqual(error.code, "FILE_WRITE_FAILED")
        self.assertEqual(error.slots["경로"], "사진 글감 요청 폴더")
        self.assertNotIn(str(self.tmp), str(error) + repr(error.slots) + error.detail)
        for folder in self.root.iterdir():
            self.assertEqual([item.name for item in folder.iterdir()], [])

    def test_a_secret_shaped_title_memo_or_reference_refuses_without_creating_the_root(self):
        key = scan_samples.google()
        for name, more in {"제목": dict(title="제목 " + key), "메모": dict(memo="비밀 " + key)}.items():
            with self.subTest(case=name):
                error = self.assert_error(self.create, **more)
                self.assertEqual(error.code, "CONTENT_INVALID")
                self.assertIn("키처럼 보이는 글", error.slots["항목"])
                self.assertFalse(self.root.exists(), "키 모양이 있으면 폴더도 만들지 않는다")
        self.assertNotIn("AIza", str(error) + repr(error.slots))

    def test_root_precedence_is_settings_then_environment_then_default(self):
        fresh = ss.make_ctx(self.tmp.name, clock=self.clock)
        if os.name == "nt":
            self.assertEqual(str(svc.root_of(fresh)), "E:\\work\\chanceblog-photo-drafts")
        else:
            self.assertEqual(svc.root_of(fresh), fresh.workspace.root / "photo-drafts")
        env_root = self.tmp / "env-drafts"
        from_env = dataclasses.replace(fresh, env={"CHANCEBLOG_PHOTO_DRAFTS_DIR": str(env_root)})
        self.assertEqual(svc.root_of(from_env), env_root)
        both = dataclasses.replace(self.ctx, env={"CHANCEBLOG_PHOTO_DRAFTS_DIR": str(env_root)})
        self.assertEqual(svc.root_of(both), self.root, "settings.json 값이 환경 변수보다 먼저다")

    def test_bad_roots_are_refused_without_a_path_in_the_error(self):
        for bad in ("../outside", "\\\\server\\share\\x", "relative/folder"):
            with self.subTest(bad=bad):
                with self.assertRaises(AppError) as caught:
                    self.ctx.settings.save_photo_draft_dir(bad)
                self.assertEqual(caught.exception.code, "SETTINGS_INVALID")
        bad_env = dataclasses.replace(self.ctx, env={"CHANCEBLOG_PHOTO_DRAFTS_DIR": "relative/path"})
        bad_env.settings.save_photo_draft_dir("")
        error = self.assert_error(svc.root_of, bad_env)
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertNotIn("relative/path", str(error) + repr(error.slots))
        blocker = self.tmp / "a-file"
        blocker.write_text("x", encoding="utf-8")
        self.ctx.settings.save_photo_draft_dir(str(blocker))
        error = self.assert_error(self.create)
        self.assertEqual(error.code, "CONTENT_INVALID")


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
        self.write_result(request, result_of(request, "failed", error="사진 파일을 읽을 수 없음"))
        self.assertEqual(svc.check(self.ctx, rid, request).state, "failed")
        self.write_result(request, result_of(request, "rejected", error="규칙에 맞지 않음"))
        self.assertEqual(svc.check(self.ctx, rid, request).state, "rejected")

    def test_malformed_results_become_invalid_and_files_are_left_alone(self):
        request = self.create()
        rid = request["request_id"]
        draft, placements = completed_payload(request)
        bad_cases = {
            "모르는 칸": dict(result_of(request, "queued"), extra=1),
            "다른 번호": dict(result_of(request, "queued"), request_id="pd-20261229-210012-ffff"),
            "대기인데 초안": dict(result_of(request, "queued"), draft=draft, placements=placements),
            "상태": dict(result_of(request, "done")),
            "자리 표시 빠짐": result_of(request, "completed", draft=dict(draft, body=draft["body"].replace("[이미지 2]", "")), placements=placements),
            "캡션 키 모양": result_of(request, "completed", draft=draft, placements=[dict(placements[0], caption="비밀 " + scan_samples.google()), placements[1]]),
        }
        for name, data in bad_cases.items():
            with self.subTest(case=name):
                self.write_result(request, data)
                before = (self.folder(request) / "result.json").read_bytes()
                reply = svc.check(self.ctx, rid, request)
                self.assertEqual((reply.state, reply.request), ("invalid", request))
                self.assertEqual((self.folder(request) / "result.json").read_bytes(), before, "읽기만 한다")
        self.assertEqual(svc.check(self.ctx, "pd-20261229-210012-ffff", request).state, "invalid")
        self.assertEqual(svc.check(self.ctx, rid, {}).state, "invalid")


class VerifyTest(Base):
    def test_completed_result_is_verified_and_keeps_placements(self):
        request = self.create()
        draft, placements = completed_payload(request)
        self.write_result(request, result_of(request, "completed", draft=draft, placements=placements))
        self.assertEqual(svc.check(self.ctx, request["request_id"], request).state, "completed")
        verified, missing = svc.verified_photos(self.ctx, request["request_id"], request)
        self.assertEqual(missing, ())
        self.assertEqual([(item["photo_id"], item["slot"], item["order"], item["section"], item["caption"], item["alt"]) for item in verified],
                         [("p001", 1, 1, "도입", "도서관 입구", "사진에 보이는 풍경이에요"), ("p002", 2, 2, "소제목 첫째", "도서관 입구", "사진에 보이는 풍경이에요")])
        self.assertTrue(all(Path(item["path"]).is_absolute() for item in verified))
        self.assertEqual([item["uncertain_label"] for item in verified], [False, True])
        self.assertEqual(verified[1]["uncertain_reason"], "물건이 확실하지 않음")

    def test_a_changed_or_missing_photo_is_left_out_while_the_others_are_kept(self):
        request = self.create()
        draft, placements = completed_payload(request)
        self.write_result(request, result_of(request, "completed", draft=draft, placements=placements))
        Path(request["photos"][1]["path"]).write_bytes(b"changed-bytes")
        verified, missing = svc.verified_photos(self.ctx, request["request_id"], request)
        self.assertEqual([item["photo_id"] for item in verified], ["p001"])
        self.assertEqual([(item["photo_id"], item["slot"]) for item in missing], [("p002", 2)])
        self.assertNotIn("path", missing[0])
        Path(request["photos"][0]["path"]).unlink()
        verified, missing = svc.verified_photos(self.ctx, request["request_id"], request)
        self.assertEqual((verified, [item["photo_id"] for item in missing]), ((), ["p001", "p002"]))

    def test_secret_shaped_result_text_refuses_the_whole_import(self):
        request = self.create()
        draft, placements = completed_payload(request)
        self.write_result(request, result_of(request, "completed", draft=draft, placements=[dict(placements[0], caption="비밀 " + scan_samples.google()), placements[1]]))
        error = self.assert_error(svc.verified_photos, self.ctx, request["request_id"], request)
        self.assertEqual(error.code, "CONTENT_INVALID")
        self.assertEqual(error.slots["항목"], "사진 글감 요청 — 받은 사진 글감 결과를 확인할 수 없어 불러오지 않았어요")
        self.assertNotIn(str(self.tmp), str(error) + repr(error.slots) + error.detail)
        self.assertNotIn(request["request_id"], str(error) + repr(error.slots))

    def test_a_missing_or_incomplete_result_is_refused(self):
        request = self.create()
        rid = request["request_id"]
        with self.assertRaises(AppError):
            svc.verified_photos(self.ctx, rid, request)
        self.write_result(request, result_of(request, "in_progress", updated_at=request["requested_at"]))
        with self.assertRaises(AppError):
            svc.verified_photos(self.ctx, rid, request)
        draft, placements = completed_payload(request)
        self.write_result(request, result_of(request, "completed", draft=draft, placements=placements))
        self.assertEqual(len(svc.verified_photos(self.ctx, rid, request)[0]), 2)

    def test_draft_from_result_converts_slots_to_photo_placeholders(self):
        request = self.create()
        draft, placements = completed_payload(request)
        result = result_of(request, "completed", draft=draft, placements=placements)
        made = svc.draft_from_result(result, {"p001": 3, "p002": 4})
        self.assertEqual(made["title"], request["title"])
        self.assertIn("{{사진 3}}", made["body"])
        self.assertIn("{{사진 4}}", made["body"])
        self.assertNotIn("[이미지", made["body"])
        self.assertEqual(made["warnings"], ("사진 2는 '확인 필요'로 표시했어요.",))


class PendingTest(Base):
    def test_pending_pointer_round_trips_and_is_cleared(self):
        request = self.create()
        self.assertEqual(svc.read_pending(self.ctx)["request_id"], request["request_id"])
        found = svc.pending_request(self.ctx)
        self.assertEqual((found[0], found[1]), (request, "queued"))
        draft, placements = completed_payload(request)
        self.write_result(request, result_of(request, "completed", draft=draft, placements=placements))
        self.assertEqual(svc.pending_request(self.ctx)[1], "completed")
        self.assertTrue(svc.clear_pending(self.ctx))
        self.assertIsNone(svc.read_pending(self.ctx))
        self.assertIsNone(svc.pending_request(self.ctx))
        self.assertFalse(svc.clear_pending(self.ctx), "이미 없으면 False")

    def test_a_broken_or_link_shaped_pending_file_is_ignored(self):
        path = svc.pending_path(self.ctx)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{broken", encoding="utf-8")
        self.assertIsNone(svc.read_pending(self.ctx))
        path.write_text(json.dumps({"schema": svc.PENDING_SCHEMA, "request_id": "../bad", "requested_at": "2026-12-29T21:00:12+09:00"}), encoding="utf-8")
        self.assertIsNone(svc.read_pending(self.ctx))
        path.unlink()
        target = self.tmp / "elsewhere.json"
        target.write_text(json.dumps({"schema": svc.PENDING_SCHEMA, "request_id": "pd-20261229-210012-3f9a", "requested_at": "2026-12-29T21:00:12+09:00"}), encoding="utf-8")
        try:
            os.symlink(target, path)
        except (OSError, NotImplementedError):
            self.skipTest("링크를 만들 수 없는 환경")
        self.assertIsNone(svc.read_pending(self.ctx))
        self.assertFalse(svc.clear_pending(self.ctx), "링크는 지우지 않는다")
        self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
