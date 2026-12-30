"""'사진으로 글감 만들기'(① 주제·레퍼런스) PySide6(offscreen) 시험 — ① 카드·확인 창(사진 고르기·순서·제목·메모·말투 참고)·요청 파일 쓰기·5초 확인·② 초안 작성 자동 반영·`확인 필요` 배지·덮어쓰기 확인 팝업을 실제 위젯으로 눌러 본다(결정 D-1200).
**PySide6 가 없으면 통째로 건너뛴다**(저장소 CI 에는 PySide6 가 없다). 진짜 서비스(`ServiceDraftsProvider`)·진짜 사진 판정(`ServicePhotoProvider`)·진짜 참고 글 보관함(`ServiceReferencesProvider`)으로 임시 폴더에 만든 진짜 PNG 만 쓴다.

지키는 것:
  1) ① 카드 — `사진으로 글감 만들기` 카드가 주제 목록 위에 있고 단추로 확인 창이 열린다. 확인 창에 안내 문구 두 줄(문체·형식만 참고 / 지어내지 않기·확인 필요)이 보인다.
  2) 확인 창 — 사진 1~8장(↑↓·빼기), 제목·메모, 말투 참고 최대 2편. `요청 보내기` 는 사진과 제목이 있어야 켜진다.
  3) 요청 파일 — `chanceblog.photo-draft-request/1` 의 칸 11개·사진 경로·바이트 수·해시·`photo-draft-v1`·규칙 7칸. `pending.json` 에 번호를 기억한다.
  4) 완료 — 결과를 받으면 ② 초안 작성으로 옮겨 제목·본문(`[이미지 N]` → `{{사진 K}}`)을 채우고 `사진 정리` 에 사진을 넣는다(`확인했어요` 0/N). `확인 필요` 사진은 사진 카드와 사진 줄에 배지로 보인다.
  5) 덮어쓰기 — ②에 쓰던 글이 있으면 불러오기 전에 `지금 초안을 이 내용으로 바꿀까요?` 팝업(처음 포커스는 취소)이 먼저다. 취소하면 지금 초안을 그대로 둔다.
  6) Esc 로 닫으면 고르기를 버리고, `요청 그만두기` 는 `pending.json` 을 지운다. 뷰모델·화면 글에 요청 번호·사진 경로가 나오지 않는다.
"""
import hashlib
import importlib.util
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import test_ui_qt_drafts as qd  # noqa: E402
from test_ui_drafts_core import GENERIC  # noqa: E402
from test_ui_drafts_service import Setup  # noqa: E402

from chanceblog_desktop.content import photo_draft as pd  # noqa: E402
from chanceblog_desktop.ui.core import text  # noqa: E402

T = text.T
HAVE = importlib.util.find_spec("PySide6") is not None
if HAVE:
    from PySide6.QtWidgets import QAbstractButton
    from test_ui_drafts_service import drive  # noqa: E402
    from chanceblog_desktop.service import references as references_service  # noqa: E402
    from chanceblog_desktop.ui import candidates_adapter, photo_adapter, references_adapter  # noqa: E402
    from chanceblog_desktop.ui.core.clock import FixedClock  # noqa: E402
    from chanceblog_desktop.ui.core import services  # noqa: E402
    from chanceblog_desktop.ui.qt import shell as shell_module  # noqa: E402

KST = timezone(timedelta(hours=9))
REQUEST_KEYS = {"schema", "request_id", "guidelines_version", "count", "title", "memo", "photos", "style_references", "rules", "requested_at", "requester"}


def write_png(path, width=640, height=480, rgb=(198, 214, 226)):
    """한 색으로 찬 진짜 PNG — 사진 판정(`ServicePhotoProvider.judge`)이 실제로 읽는 그림이다."""
    import struct
    import zlib
    raw = (b"\x00" + bytes(rgb) * width) * height

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    Path(path).write_bytes(data)
    return data


@unittest.skipUnless(HAVE, "PySide6 가 설치되어 있지 않다")
class PhotoDraftQtTest(qd.Base):
    def setUp(self):
        super().setUp()
        self.setup = Setup(self, profiles=True, count=3)
        self.shots = Path(self.setup.world.tmp) / "photo-drafts-out"
        self.setup.ctx.settings.save_photo_draft_dir(str(self.shots))
        self.pictures = Path(self.setup.world.tmp) / "pictures"
        self.pictures.mkdir(parents=True, exist_ok=True)
        self.photo_one = self.pictures / "도서관 입구.png"
        self.photo_two = self.pictures / "공룡 그림책.png"
        write_png(self.photo_one, rgb=(198, 214, 226))
        write_png(self.photo_two, rgb=(226, 214, 198))
        self.ref_added = references_service.add_reference(self.setup.ctx, title="공동육아는 재밌어", body="주말 아침, 아이가 먼저 일어나서 창을 열었어요. 함께 아침을 먹고 동네를 걸었어요.")
        self.picks = []

    def pick_files(self, _parent, title, filter_text):
        return list(self.picks.pop(0)) if self.picks else []

    def window(self, *, references=True):
        cp = candidates_adapter.ServiceCandidatesProvider(context_factory=lambda data_dir=None: self.setup.ctx)
        ref_provider = references_adapter.ServiceReferencesProvider(context_factory=lambda data_dir=None: self.setup.ctx) if references else None
        window = shell_module.AppShell(services.FakeHomeProvider(), candidates=cp, drafts=self.setup.provider, references=ref_provider, autoload=False, clock=FixedClock(qd.NOW),
                                       clipboard=self.clipboard, url_opener=lambda url: self.opened.append(url) or True, files_picker=self.pick_files)
        window.resize(1600, 960)
        window.show()
        self.addCleanup(lambda: (window.state.drafts.leave(), window.close()))
        self.settle()
        self.activate(window)
        window.state.drafts.photos.provider = photo_adapter.ServicePhotoProvider()
        window.go("drafts")
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: window.state.candidates.state != "loading" and not window.state.candidates.loading, 10))
        self.settle()
        return window

    def card_button(self, window):
        found = [button for button in window.screen_widget.findChildren(QAbstractButton) if button.property("focus_key") == "drf-pdr:open"]
        self.assertEqual(len(found), 1)
        return found[0]

    def row_button(self, form, row, suffix):
        found = [button for button in form.photo_rows[row].findChildren(QAbstractButton) if button.property("focus_key") == f"drf-pdr:{suffix}:{row}"]
        self.assertEqual(len(found), 1)
        return found[0]

    def open_and_fill(self, window, photos, title):
        self.card_button(window).click()
        self.settle(4)
        form = window.photo_draft_form
        self.assertIsNotNone(form)
        self.picks.append(photos)
        form.pick_button.click()
        self.settle(6)
        form.title_input.setText(title)
        form.title_input.textEdited.emit(title)
        self.settle(2)
        return form

    def complete(self, folder, *, section="아이가 고른 책", uncertain=True):
        request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        lines = ["오랜만에 아이와 동네 도서관에 다녀왔어요.", ""]
        placements = []
        photo_ids = [item["photo_id"] for item in request["photos"]]
        for index in range(request["count"]):
            if index == 1:
                lines += [section, ""]
            lines += [f"[이미지 {index + 1}]", ""]
            placements.append({"photo_id": photo_ids[index], "slot": index + 1, "section": "도입" if index == 0 else section, "caption": f"사진 {index + 1} 설명 글",
                               "alt": f"사진 {index + 1}에 담긴 풍경이에요", "uncertain_label": uncertain and index == request["count"] - 1,
                               "uncertain_reason": "사진 속 물건이 무엇인지 확실하지 않음" if uncertain and index == request["count"] - 1 else ""})
        lines.append("빌린 책을 들고 집에 오는 길에는 벌써 또 가자고 하더라구요.")
        result = {"schema": "chanceblog.photo-draft-result/1", "request_id": request["request_id"], "status": "completed", "error": "", "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
                  "draft": {"title": request["title"], "body": "\n".join(lines), "warnings": ["사진 2의 물건이 확실하지 않아 '확인 필요'로 표시했어요."]}, "placements": placements}
        (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return request

    def test_the_card_dialog_and_whole_flow_fills_step_two_and_shows_the_uncertain_badge(self):
        window = self.window()
        controller = window.state.drafts
        card = window.screen_widget.write_ui.photo_draft
        self.assertEqual(card["status"].plain_text() if hasattr(card["status"], "plain_text") else card["status"].text(), "")
        self.assertEqual(self.card_button(window).text(), T["pdr_btn"])
        self.assertIn("사진으로 글감 만들기", self.texts(window.screen_widget))

        form = self.open_and_fill(window, [str(self.photo_one), str(self.photo_two)], "아이랑 동네 도서관 다녀온 날")
        self.assertTrue(window.dialog.is_open)
        self.assertEqual(len(form.photo_rows), 2)
        self.assertEqual(form.count_label.plain_text(), "고른 사진: 2장 (최대 8장)")
        self.assertTrue(form.send_button.isEnabled(), "사진과 제목이 있으면 켜진다(메모·말투 참고는 선택)")
        shown = self.texts(window.dialog)
        self.assertIn("말투 참고 글은 문체·형식만 참고하고, 내용·사실은 복사하지 않도록 요청해요", shown)
        self.assertIn("사진에 없는 사실은 지어내지 않고, 확실하지 않은 물건은 '확인 필요'로 표시해요", shown)
        self.assertIn("공동육아는 재밌어", shown)

        # 순서 바꾸기(↓)와 빼기 — 파일 이름만 보이고 경로는 없다
        self.row_button(form, 0, "down").click()
        self.settle(2)
        self.assertIn("공룡 그림책.png", self.texts(form.photo_rows[0]))
        self.assertNotIn(str(self.pictures), " ".join(self.everything(window)))
        self.row_button(form, 0, "remove").click()
        self.settle(2)
        self.assertEqual(len(form.photo_rows), 1)
        self.picks.append([str(self.photo_two)])
        form.pick_button.click()
        self.settle(6)
        self.assertEqual(len(form.photo_rows), 2)

        memo = "오랜만에 도서관에 갔어요.\n아이가 고른 공룡 그림책을 빌려 왔어요."
        form.memo_input.set_value(memo)
        form.memo_input.edited.emit(memo)
        self.settle(2)
        form.ref_checks[self.ref_added.ref_id].click()
        self.settle(2)
        self.assertTrue(form.ref_checks[self.ref_added.ref_id].isChecked())
        self.assertEqual(controller.photo_draft.ask["chosen"], [self.ref_added.ref_id])

        form.send_button.click()
        self.settle(4)
        self.assertFalse(window.dialog.is_open)
        self.assertTrue(window._photo_draft_timer.isActive(), "대기 중에는 5초마다 상태를 확인한다")
        folders = [item for item in self.shots.iterdir() if item.is_dir()]
        self.assertEqual(len(folders), 1)
        folder = folders[0]
        request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        self.assertEqual(set(request), REQUEST_KEYS, "칸이 정확히 11개다")
        self.assertEqual(request["schema"], "chanceblog.photo-draft-request/1")
        self.assertEqual(request["guidelines_version"], "photo-draft-v1")
        self.assertEqual(request["count"], 2)
        self.assertEqual(request["memo"], memo)
        self.assertEqual(request["style_references"][0]["ref_id"], self.ref_added.ref_id)
        self.assertEqual(request["style_references"][0]["usage"], "style_only")
        self.assertEqual(request["requested_at"][-6:], "+09:00")
        self.assertEqual([item["order"] for item in request["photos"]], [1, 2])
        for item in request["photos"]:
            data = Path(item["path"]).read_bytes()
            self.assertEqual((item["bytes"], item["sha256"], item["ext"]), (len(data), hashlib.sha256(data).hexdigest(), "png"))
        pending = json.loads((Path(self.setup.ctx.workspace.root) / "photo-drafts" / "pending.json").read_text(encoding="utf-8"))
        self.assertEqual(pending["request_id"], request["request_id"])
        queued_button = self.card_button(window)
        self.assertFalse(queued_button.isEnabled())
        self.assertTrue(window.screen_widget.write_ui.photo_draft["cancel"].isVisibleTo(window.screen_widget))

        self.complete(folder)
        window.drf_photo_draft_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.photo_draft.state == "completed" and len(controller.photos.manifest.photos) == 2 and controller.result is not None, 15))
        self.settle(6)
        self.assertEqual(window.state.write_step, 2)
        self.assertEqual(controller.title, "아이랑 동네 도서관 다녀온 날")
        self.assertIn("{{사진 1}}", controller.body)
        self.assertIn("{{사진 2}}", controller.body)
        self.assertNotIn("[이미지", controller.body)
        photos = controller.photos.manifest.photos
        self.assertEqual([photo.caption for photo in photos], ["사진 1 설명 글", "사진 2 설명 글"])
        self.assertEqual([photo.preferred_section for photo in photos], ["도입", "아이가 고른 책"])
        self.assertEqual([photo.confirmed_by_user for photo in photos], [False, False], "확인했어요는 꺼진 채다")
        self.assertFalse(window._photo_draft_timer.isActive(), "끝났으면 5초 확인을 멈춘다")
        self.assertEqual(controller.photos_card()["uncertain"], "확인 필요 1장 · 캡션과 대체 글을 확인해 주세요")
        ui = window.screen_widget.drf_ui
        self.assertTrue(ui.photos_uncertain.isVisibleTo(window.screen_widget))
        self.assertEqual(ui.photos_uncertain.plain_text() if hasattr(ui.photos_uncertain, "plain_text") else ui.photos_uncertain.text(), "확인 필요 1장 · 캡션과 대체 글을 확인해 주세요")
        self.assertNotIn(request["request_id"], " ".join(self.everything(window)))

        # 사진 정리 창 — 확인 필요 배지·사유·대체 글이 보이고 캡션 칸은 고칠 수 있다
        self.button(window, "drf-photos").click()
        self.settle(8)
        self.assertIsNotNone(window.photo_form)
        self.assertEqual(controller.photos.view()["rows"][1]["uncertain"]["badge"], "확인 필요")
        window.photos_close()
        self.settle(4)

    def test_existing_draft_text_opens_the_overwrite_popup_with_cancel_focused(self):
        window = self.window()
        controller = window.state.drafts
        window.go("topics")
        self.settle(4)
        row = window.state.candidates.rows()[0]
        window.cand_open(row.candidate.candidate_id)
        self.settle(6)
        self.make_button(window).click()
        self.assertTrue(self.wait_draft(window))
        original_title, original_body = controller.title, controller.body
        self.assertTrue(window.write_step_go(1))
        self.settle(4)
        self.assertIsNotNone(window.screen_widget.write_ui.photo_draft)

        form = self.open_and_fill(window, [str(self.photo_one)], "사진으로 만든 새 제목")
        form.send_button.click()
        self.settle(4)
        folder = next(item for item in self.shots.iterdir() if item.is_dir())
        self.complete(folder, uncertain=False)
        window.drf_photo_draft_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.photo_draft.pending_import is not None and window.dialog.is_open, 15))
        self.settle(4)
        self.assertEqual((controller.title, controller.body), (original_title, original_body), "확인 전에는 지금 초안을 그대로 둔다")
        dialog_text = " ".join(self.texts(window.dialog))
        self.assertIn("지금 초안을 이 내용으로 바꿀까요?", dialog_text)
        self.assertIs(window.dialog_default, self.dialog_buttons(window).get(T["pdr_overwrite_cancel"]), "처음 포커스는 취소다")
        self.activate(window)
        self.settle(2)
        from PySide6.QtWidgets import QApplication
        self.assertIs(QApplication.focusWidget(), window.dialog_default, "처음 포커스는 취소 단추에 있다")
        window.escape()
        self.settle(4)
        self.assertFalse(window.dialog.is_open)
        self.assertEqual((controller.title, controller.body), (original_title, original_body), "취소하면 지금 초안을 그대로 둔다")
        self.assertEqual(controller.photo_draft.state, "idle")

        # 다시 요청해 이번에는 바꾼다
        form = self.open_and_fill(window, [str(self.photo_two)], "사진으로 만든 새 제목")
        form.send_button.click()
        self.settle(4)
        folder = next(item for item in self.shots.iterdir() if item.is_dir() and not (item / "result.json").exists())
        self.complete(folder, uncertain=False)
        window.drf_photo_draft_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.photo_draft.pending_import is not None and window.dialog.is_open, 15))
        self.settle(4)
        self.dialog_buttons(window)[T["pdr_overwrite_ok"]].click()
        self.settle(8)
        self.assertEqual(controller.title, "사진으로 만든 새 제목")
        self.assertIn("{{사진 1}}", controller.body)
        self.assertEqual(window.state.write_step, 2)
        self.assertEqual(len(controller.photos.manifest.photos), 1)

    def test_escape_closes_the_dialog_and_cancel_request_clears_the_pointer(self):
        window = self.window()
        self.card_button(window).click()
        self.settle(4)
        form = window.photo_draft_form
        self.picks.append([str(self.photo_one)])
        form.pick_button.click()
        self.settle(6)
        self.assertEqual(len(form.photo_rows), 1)
        window.escape()
        self.settle(3)
        self.assertFalse(window.dialog.is_open)
        self.assertIsNone(window.photo_draft_form)
        self.assertFalse(window.state.drafts.photo_draft.asking)
        self.assertEqual(list(self.shots.iterdir()) if self.shots.exists() else [], [], "닫기만 해서는 아무것도 쓰지 않는다")
        rows = references_adapter.ServiceReferencesProvider(context_factory=lambda data_dir=None: self.setup.ctx).list_rows().rows
        self.assertIn(str(self.ref_added.ref_id), [row.ref_id for row in rows], "말투 참고 목록은 참고 글 보관함에서 읽는다")

        form = self.open_and_fill(window, [str(self.photo_one)], "그만둘 요청")
        form.send_button.click()
        self.settle(4)
        cancel = window.screen_widget.write_ui.photo_draft["cancel"]
        self.assertTrue(cancel.isVisibleTo(window.screen_widget))
        cancel.click()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: window.state.drafts.photo_draft.state == "idle", 15))
        self.settle(4)
        self.assertFalse(window._photo_draft_timer.isActive())
        self.assertFalse((Path(self.setup.ctx.workspace.root) / "photo-drafts" / "pending.json").exists(), "그만두면 pending.json 을 지운다")
        self.assertEqual(len([item for item in self.shots.iterdir() if item.is_dir()]), 1, "요청 폴더는 남긴다")

    def test_polling_keeps_going_after_leaving_the_drafts_screen_and_restarts_on_reentry(self):
        """D-1206 — 글쓰기 화면을 떠나도 사진 글감 폴링을 유지하고, 다시 들어오면 다시 켠다."""
        window = self.window()
        controller = window.state.drafts
        form = self.open_and_fill(window, [str(self.photo_one)], "도서관 다녀온 날")
        form.send_button.click()
        self.settle(4)
        self.assertTrue(window._photo_draft_timer.isActive())
        folder = next(item for item in self.shots.iterdir() if item.is_dir())

        window._photo_draft_timer.stop()
        window.go("home", force=True)
        self.settle(4)
        self.assertEqual(window.state.page, "home")
        self.assertFalse(window._photo_draft_timer.isActive())
        window.go("drafts")
        self.settle(4)
        self.assertEqual(window.state.page, "drafts")
        self.assertTrue(window._photo_draft_timer.isActive(), "글쓰기 화면에 다시 들어오면 폴링을 다시 켠다")
        self.assertEqual(controller.photo_draft.state, "queued", "화면을 떠났다 돌아와도 진행 상태가 남는다")

        window.go("home", force=True)
        self.settle(4)
        self.assertTrue(window._photo_draft_timer.isActive(), "다른 화면에서도 폴링을 유지한다")
        self.complete(folder, uncertain=False)
        window.drf_photo_draft_tick()
        self.assertTrue(qd.ui_offscreen.wait_until(self.app, lambda: controller.photo_draft.state == "completed" and controller.result is not None and len(controller.photos.manifest.photos) == 1, 15))
        self.settle(4)
        self.assertFalse(window._photo_draft_timer.isActive(), "끝났으면 5초 확인을 멈춘다")
        self.assertEqual(window.state.page, "home")


if __name__ == "__main__":
    unittest.main()
