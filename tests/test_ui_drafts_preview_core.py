"""미리보기 문서 저장(초안 작성 화면 — 결정 D-1215) 컨트롤러 시험 — PySide6 없이 돈다(가짜 공급자·메모리만).

지키는 것: 초안이 있을 때만 `미리보기 문서 저장` 단추가 켜지고 그 뷰모델(글·읽는 이름·안내·까닭)이 사진 카드에 있다 ·
누르면 지금 편집기의 제목·본문·태그·첨부 사진 정보와 고른 폴더가 그대로 요청에 실려 작업 스레드에서 저장된다 ·
알림 한 줄에 파일 이름·사진 수·폴더와 넣지 못한 사진 번호가 보인다 · 실패는 고정 문장만 알리고 다시 시도할 수 있다 ·
도는 동안에는 다시 시작하지 않고, 화면을 떠나면 늦게 온 답은 버린다.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_ui_drafts_core import GENERIC, drive, made, new_controller, target_of  # noqa: E402

from chanceblog_desktop.content import photo_manifest as pm  # noqa: E402
from chanceblog_desktop.ui.core import drafts, jobs, text  # noqa: E402
from chanceblog_desktop.ui.core import drafts_view as dv  # noqa: E402

T = text.T


def with_photos(controller, count=2):
    manifest = pm.empty_manifest()
    for number in range(1, count + 1):
        manifest, _id = pm.add_photo(manifest, f"C:\\Users\\x\\Pictures\\{number:02d}.jpg")
    controller.photos.load(manifest)
    return controller


def run_preview(controller, folder="C:\\Users\\x\\Documents\\미리보기", **callbacks):
    results = {}
    status, job = controller.start_preview_document(folder, on_done=lambda result, _payload: results.setdefault("ok", result),
                                                    on_error=lambda failure, _payload: results.setdefault("failed", failure), **callbacks)
    if job is not None:
        job.join(30)
    if "ok" in results:
        ended = controller.apply_preview_saved(results["ok"])
    elif "failed" in results:
        ended = controller.apply_preview_failed(results["failed"])
    else:
        ended = None
    return status, ended, results


class PreviewButtonTest(unittest.TestCase):
    def test_the_button_is_off_before_a_draft_and_on_after_one(self):
        controller = new_controller()
        self.assertFalse(controller.preview_vm()["enabled"])
        self.assertEqual(controller.preview_vm()["why"], T["drf_preview_doc_why"])
        controller.open_target(target_of(GENERIC))
        made_controller = made()
        vm = made_controller.preview_vm()
        self.assertEqual(sorted(vm), ["a11y", "enabled", "note", "text", "why"])
        self.assertTrue(vm["enabled"])
        self.assertEqual((vm["text"], vm["a11y"], vm["note"]), (T["drf_preview_doc"], T["drf_preview_doc_a11y"], T["drf_preview_doc_note"]))
        self.assertEqual(made_controller.photos_card()["preview"], vm, "사진 카드에 미리보기 문서 저장 칸이 있다")

    def test_a_provider_without_previewing_keeps_the_button_off(self):
        class NoPreview(drafts.FakeDraftsProvider):
            previewing = False
        controller = dv.DraftsController(NoPreview(lambda: [GENERIC]), jobs.JobRunner())
        controller.open_target(target_of(GENERIC))
        drive(controller)
        self.assertFalse(controller.preview_vm()["enabled"])
        self.assertEqual(controller.start_preview_document("")[0], "unavailable")


class PreviewSaveTest(unittest.TestCase):
    def test_pressing_it_sends_the_edited_title_body_tags_photos_and_chosen_folder(self):
        controller = with_photos(made(), 2)
        controller.set_title("고친 제목")
        controller.set_body("고친 본문 {{사진 1}}")
        status, ended, results = run_preview(controller, "C:\\Users\\x\\Documents\\미리보기")
        self.assertEqual((status, ended), ("started", "saved"))
        request = controller.provider.preview_calls[-1]
        self.assertEqual((request.title, request.body), ("고친 제목", "고친 본문 {{사진 1}}"))
        self.assertEqual(request.tags, tuple(controller.draft_body().tags))
        self.assertEqual(len(request.photos.photos), 2)
        self.assertEqual(request.folder, "C:\\Users\\x\\Documents\\미리보기")
        self.assertEqual(controller.notice[0], "ok")
        self.assertIn("초안-미리보기-예시.html", controller.notice[1])
        self.assertIn("사진 2장", controller.notice[1])
        self.assertIn("C:\\Users\\x\\Documents\\미리보기", controller.notice[1])
        self.assertIsNone(controller.preview_pending)
        self.assertTrue(controller.preview_vm()["enabled"])

    def test_without_a_chosen_folder_the_request_keeps_it_empty_for_the_default_folder(self):
        controller = made()
        status, ended, _results = run_preview(controller, "")
        self.assertEqual((status, ended), ("started", "saved"))
        self.assertEqual(controller.provider.preview_calls[-1].folder, "")
        self.assertIn("예시 폴더", controller.notice[1])

    def test_skipped_photo_numbers_are_named_in_the_notice(self):
        controller = with_photos(made(), 3)
        controller.provider.preview_skip = (2, 3)
        status, ended, _results = run_preview(controller)
        self.assertEqual(ended, "saved")
        self.assertIn("사진 2, 3번은", controller.notice[1])
        self.assertIn("사진 1장", controller.notice[1])

    def test_a_failure_keeps_the_draft_and_shows_only_the_fixed_sentence(self):
        controller = made()
        controller.provider.preview_fail = drafts.DraftFailure("미리보기 문서를 저장하지 못했어요. 폴더에 쓸 수 있는지 확인한 뒤 다시 골라 주세요", code="FILE_WRITE_FAILED", kind="io")
        title, body = controller.title, controller.body
        status, ended, _results = run_preview(controller)
        self.assertEqual((status, ended), ("started", "io"))
        self.assertEqual(controller.notice, ("error", "미리보기 문서를 저장하지 못했어요. 폴더에 쓸 수 있는지 확인한 뒤 다시 골라 주세요"))
        self.assertEqual((controller.title, controller.body), (title, body))
        self.assertIsNone(controller.preview_pending)
        self.assertTrue(controller.preview_vm()["enabled"], "실패 뒤 다시 시도할 수 있다")

    def test_a_second_press_while_running_is_refused(self):
        provider = drafts.FakeDraftsProvider(lambda: [GENERIC], delay=0.15)
        controller = dv.DraftsController(provider, jobs.JobRunner())
        controller.open_target(target_of(GENERIC))
        made_results = {}
        _status, job = controller.start_make(on_done=lambda result, _payload: made_results.setdefault("ok", result))
        job.join(30)
        controller.apply_made(made_results["ok"])
        first, first_job = controller.start_preview_document("")
        self.assertEqual(first, "started")
        self.assertEqual(controller.start_preview_document("")[0], "unavailable")
        self.assertFalse(controller.preview_vm()["enabled"])
        first_job.join(30)

    def test_leaving_drops_a_late_answer(self):
        provider = drafts.FakeDraftsProvider(lambda: [GENERIC], delay=0.15)
        controller = dv.DraftsController(provider, jobs.JobRunner())
        controller.open_target(target_of(GENERIC))
        made_results = {}
        _status, job = controller.start_make(on_done=lambda result, _payload: made_results.setdefault("ok", result))
        job.join(30)
        controller.apply_made(made_results["ok"])
        status, first_job = controller.start_preview_document("")
        self.assertEqual(status, "started")
        controller.open_target(target_of(GENERIC))                       # 화면을 떠나 새 초안을 연다
        self.assertIsNone(controller.preview_pending)
        self.assertEqual(controller.apply_preview_saved(drafts.PreviewSaved("x.html", "곳", 0)), "left")
        first_job.join(30)

    def test_cancelling_clears_the_running_mark_and_tells_the_user(self):
        controller = made()
        controller.preview_pending = {"request": None}
        self.assertEqual(controller.apply_preview_cancelled(), "cancelled")
        self.assertIsNone(controller.preview_pending)
        self.assertEqual(controller.notice, ("info", T["drf_preview_doc_cancelled"]))
        self.assertEqual(controller.apply_preview_saved(drafts.PreviewSaved("x.html", "곳", 0)), "left")


if __name__ == "__main__":
    unittest.main()
