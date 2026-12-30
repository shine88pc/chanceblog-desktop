"""사진 → 글감 — ① 주제·레퍼런스의 화면 규칙(`ui/core/photo_draft_view.py`·`drafts_view.py`·`drafts.py` 가짜 공급자, 결정 D-1200) 시험. PySide6 없이 돈다.

지키는 것:
  1) 확인 창 — 사진 1~8장(9장 거부)·순서 ↑↓·빼기, 제목(필수, 80자)·메모(300자·두 줄), 말투 참고 최대 2편(3편 거부), 안내 문구 두 줄(문체·형식만 참고 / 사진에 없는 사실 지어내지 않기).
  2) 요청 — 보낸 요청은 규격(`chanceblog.photo-draft-request/1`, 칸 11개, 사진 1~8장, 말투 참고 `usage: style_only`)이고, 대기·진행 중에는 새 요청을 막는다.
  3) 받은 결과 — 상태 확인 → 완료면 가져오기 → ② 초안 작성에 제목·본문(`[이미지 N]` → `{{사진 K}}`)과 `사진 정리` 사진(확인 0/N, 들어갈 곳·캡션·확인 필요 표시·대체 글)이 들어간다.
  4) 덮어쓰기 확인 — ②에 이미 쓰던 글이 있으면 불러오기 전에 `지금 초안을 이 내용으로 바꿀까요?` 로 묻는다(취소하면 지금 초안 그대로).
  5) 실패·시간 초과·확인 불가 — 고정 문장으로 알리고 `다시 요청`(새 요청 번호)을 연다. 대기 중에는 `요청 그만두기` 로 취소한다.
  6) 재시작 복원 — 앱을 다시 켜면 보낸 요청을 이어서 확인한다.
  7) 화면 뷰모델에 경로·요청 번호가 없다.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ui_drafts_save_core import made_saving, saving  # noqa: E402

from chanceblog_desktop.ui.core import drafts, text  # noqa: E402
from chanceblog_desktop.ui.core.drafts import ImportedPhotoDraftPhoto, PhotoDraftImport  # noqa: E402

T = text.T
REFS = (("k3f9a2b1", "공동육아는 재밌어"), ("a1b2c3d4", "동네 산책 기록"), ("ffffffff", "세 번째 글"))
OPS = {"create": ("start_photo_draft", "apply_photo_draft_result", "apply_photo_draft_error"), "check": ("start_photo_draft_check", "apply_photo_draft_result", "apply_photo_draft_error"),
       "import": ("start_photo_draft_import", "apply_photo_draft_result", "apply_photo_draft_error"), "restore": ("start_photo_draft_restore", "apply_photo_draft_result", "apply_photo_draft_error"),
       "cancel": ("start_photo_draft_cancel", "apply_photo_draft_result", "apply_photo_draft_error")}


def photo_op(controller, op):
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


def opened(refs=REFS):
    controller, provider = saving()
    controller.photo_draft_dialog(refs)
    return controller, provider


def filled(controller, count=2, title="아이랑 동네 도서관 다녀온 날"):
    controller.photo_draft_dialog(REFS) if not controller.photo_draft.asking else None
    controller.photo_draft_add_paths([f"C:/example/photo-{index}.jpg" for index in range(count)])
    controller.photo_draft_set_title(title)
    controller.photo_draft_set_memo("오랜만에 도서관에 갔어요.\n아이가 고른 공룡 그림책을 빌려 왔어요.")
    return controller, controller.provider


class DialogTest(unittest.TestCase):
    def test_the_dialog_starts_empty_and_carries_the_two_required_guidance_lines(self):
        controller, _provider = opened()
        vm = controller.photo_draft_dialog_vm()
        self.assertEqual(vm["title"], "사진으로 글감 만들기")
        self.assertEqual(vm["rules"], ("말투 참고 글은 문체·형식만 참고하고, 내용·사실은 복사하지 않도록 요청해요", "사진에 없는 사실은 지어내지 않고, 확실하지 않은 물건은 '확인 필요'로 표시해요"))
        self.assertEqual(vm["photos"]["items"], [])
        self.assertEqual(vm["photos"]["count"], "고른 사진: 0장 (최대 8장)")
        self.assertFalse(vm["ok_enabled"])
        self.assertEqual(vm["why"], "사진을 1장 이상 고르고 제목을 적어 주세요")
        self.assertEqual([item["ref_id"] for item in vm["refs"]["items"]], ["k3f9a2b1", "a1b2c3d4", "ffffffff"])
        self.assertIn("최대 2편", vm["refs"]["title"])
        self.assertIn("4,000자", vm["refs"]["note"])
        self.assertTrue(vm["refs"]["fixed_note"])

    def test_up_to_eight_photos_are_kept_nine_is_refused_and_order_can_change(self):
        controller, _provider = opened()
        self.assertEqual(controller.photo_draft_add_paths(["C:/example/photo-1.jpg", "C:/example/photo-2.png"]), (2, 0))
        vm = controller.photo_draft_dialog_vm()
        self.assertEqual([item["name"] for item in vm["photos"]["items"]], ["photo-1.jpg", "photo-2.png"])
        self.assertFalse(vm["photos"]["items"][0]["up"]["enabled"])
        self.assertTrue(vm["photos"]["items"][0]["down"]["enabled"])
        self.assertEqual(controller.photo_draft_move(0, 1), "ok")
        self.assertEqual([item["name"] for item in controller.photo_draft_dialog_vm()["photos"]["items"]], ["photo-2.png", "photo-1.jpg"])
        self.assertEqual(controller.photo_draft_move(0, -1), "edge")
        self.assertEqual(controller.photo_draft_remove(1), "ok")
        self.assertEqual([item["name"] for item in controller.photo_draft_dialog_vm()["photos"]["items"]], ["photo-2.png"])
        self.assertEqual(controller.photo_draft_add_paths([f"C:/example/more-{index}.jpg" for index in range(9)]), (7, 2))
        self.assertTrue(controller.photo_draft.full())
        vm = controller.photo_draft_dialog_vm()
        self.assertEqual(vm["photos"]["count"], "고른 사진: 8장 (최대 8장)")
        self.assertTrue(vm["photos"]["full"])
        self.assertFalse(vm["photos"]["pick"]["enabled"])
        self.assertEqual(len(vm["photos"]["rejected"]["rows"]), 2)
        self.assertIn("8장까지만", vm["photos"]["rejected"]["rows"][0])

    def test_bad_or_duplicate_files_are_refused_with_a_fixed_reason_only(self):
        controller, _provider = opened()
        added, refused = controller.photo_draft_add_paths(["relative/photo.jpg", "C:/example/a.jpg", "C:/example/a.jpg", "C:/example/link.gif"])
        self.assertEqual((added, refused), (1, 3))
        rows = controller.photo_draft_dialog_vm()["photos"]["rejected"]["rows"]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all("relative/photo.jpg" not in row for row in rows), "경로는 이유에 나오지 않는다")
        self.assertIn("이미 넣은 사진", rows[1])

    def test_title_memo_and_style_references_respect_their_limits(self):
        controller, _provider = opened()
        controller.photo_draft_add_paths(["C:/example/a.jpg"])
        self.assertFalse(controller.photo_draft_dialog_vm()["ok_enabled"])
        controller.photo_draft_set_title("가" * 81)
        self.assertTrue(controller.photo_draft_dialog_vm()["ok_enabled"], "제목 칸은 80자까지 입력 칸이 막는다")
        self.assertEqual(controller.photo_draft_set_memo("하나\n둘\n셋"), "하나\n둘")
        self.assertEqual(controller.photo_draft_set_memo("가" * 400), "가" * 300)
        self.assertEqual(controller.photo_draft_toggle_ref("k3f9a2b1"), "ok")
        self.assertEqual(controller.photo_draft_toggle_ref("a1b2c3d4"), "ok")
        self.assertEqual(controller.photo_draft_toggle_ref("ffffffff"), "full")
        vm = controller.photo_draft_dialog_vm()
        self.assertEqual([item["selected"] for item in vm["refs"]["items"]], [True, True, False])
        self.assertFalse(vm["refs"]["items"][2]["enabled"])
        self.assertTrue(vm["refs"]["full"])
        self.assertEqual(controller.photo_draft_toggle_ref("k3f9a2b1"), "ok")
        self.assertEqual(controller.photo_draft_toggle_ref("ffffffff"), "ok")
        self.assertEqual(controller.photo_draft_toggle_ref("k3f9a2b1"), "full", "이미 2편을 골랐다")
        self.assertEqual(controller.photo_draft_toggle_ref("nope1234"), "refused")

    def test_cancel_closes_the_dialog_and_forgets_the_picks(self):
        controller, _provider = opened()
        controller.photo_draft_add_paths(["C:/example/a.jpg"])
        self.assertEqual(controller.photo_draft_cancel(), "closed")
        self.assertFalse(controller.photo_draft.asking)
        self.assertIsNone(controller.photo_draft_dialog_vm())


class FlowTest(unittest.TestCase):
    def test_send_poll_import_fills_step_two_and_the_photo_board_unconfirmed(self):
        controller, provider = filled(opened()[0])
        controller.photo_draft_toggle_ref("k3f9a2b1")
        status, applied = photo_op(controller, "create")
        self.assertEqual((status, applied), ("started", "poll"))
        request = provider.photo_drafts[-1]
        self.assertEqual(request["schema"], "chanceblog.photo-draft-request/1")
        self.assertEqual(set(request), {"schema", "request_id", "guidelines_version", "count", "title", "memo", "photos", "style_references", "rules", "requested_at", "requester"})
        self.assertEqual(request["count"], 2)
        self.assertEqual([item["photo_id"] for item in request["photos"]], ["p001", "p002"])
        self.assertEqual(request["style_references"][0]["usage"], "style_only")
        self.assertEqual(request["rules"]["uncertain_marker"], "확인 필요")
        self.assertFalse(controller.photo_draft.asking)
        card = controller.photo_draft_card()
        self.assertEqual((card["state"], card["text"], card["enabled"], card["why"], card["cancel"]["visible"]), ("queued", T["pdr_queued"], False, T["pdr_waiting_why"], True))
        self.assertEqual((card["button"], card["button_a11y"]), (T["pdr_btn"], T["pdr_btn_a11y"]))
        rid = request["request_id"]
        provider.photo_states[rid] = "in_progress"
        self.assertEqual(photo_op(controller, "check"), ("started", "poll"))
        self.assertEqual(controller.photo_draft_card()["text"], T["pdr_in_progress"])
        provider.photo_states[rid] = "completed"
        self.assertEqual(photo_op(controller, "check"), ("started", "import"))
        self.assertEqual(len(controller.photos.manifest.photos), 0, "가져오기 전에는 사진이 없다")
        self.assertEqual(photo_op(controller, "import"), ("started", "done"))
        self.assertEqual(controller.state, "normal")
        self.assertEqual(controller.title, "아이랑 동네 도서관 다녀온 날")
        photos = controller.photos.manifest.photos
        self.assertEqual(len(photos), 2)
        self.assertTrue(all(not photo.confirmed_by_user for photo in photos), "확인했어요는 꺼진 채다")
        self.assertEqual([photo.preferred_section for photo in photos], ["도입", "도입"])
        self.assertEqual(photos[0].caption, "시험 사진 1 설명")
        self.assertIn("{{사진 1}}", controller.body)
        self.assertIn("{{사진 2}}", controller.body)
        self.assertNotIn("[이미지", controller.body)
        card = controller.photo_draft_card()
        self.assertEqual((card["state"], card["text"], card["button"], card["enabled"]), ("completed", T["pdr_completed"].format(n=2), T["pdr_btn_again"], True))
        self.assertFalse(card["cancel"]["visible"])
        self.assertEqual(controller.photos_card()["uncertain"], "")
        self.assertEqual(controller.post_type, "사진 글감")
        self.assertTrue(controller.photos_unsaved())

    def test_uncertain_photos_show_a_visible_badge_until_fixed_or_confirmed(self):
        controller, provider = filled(opened()[0], count=2)
        photo_op(controller, "create")
        rid = provider.photo_drafts[-1]["request_id"]
        provider.photo_states[rid] = "completed"
        provider.photo_imports[rid] = PhotoDraftImport(
            "아이랑 동네 도서관 다녀온 날", "첫 문단이에요.\n\n[이미지 1]\n\n[이미지 2]\n\n마무리예요.", ("사진 2는 '확인 필요'로 표시했어요.",),
            (ImportedPhotoDraftPhoto("C:/example/photo-0.jpg", "p001", 1, 1, "도입", "도서관 입구", "도서관 입구의 모습이에요", False, ""),
             ImportedPhotoDraftPhoto("C:/example/photo-1.jpg", "p002", 2, 2, "도입", "공룡 그림책", "탁자 위의 책이에요", True, "공룡 그림책인지 인형인지 확실하지 않음")),
            ())
        photo_op(controller, "check")
        photo_op(controller, "import")
        self.assertEqual(controller.photos_card()["uncertain"], "확인 필요 1장 · 캡션과 대체 글을 확인해 주세요")
        self.assertEqual(controller.photos_card()["uncertain_a11y"], "확인 필요 1장 — 캡션과 대체 글을 확인해 주세요")
        rows = controller.photos.view()["rows"]
        self.assertFalse(rows[0]["uncertain"]["show"])
        self.assertTrue(rows[1]["uncertain"]["show"])
        self.assertEqual(rows[1]["uncertain"]["badge"], "확인 필요")
        self.assertIn("확인 필요 — 공룡 그림책인지 인형인지 확실하지 않음", rows[1]["uncertain"]["reason"])
        self.assertIn("대체 글: 탁자 위의 책이에요", rows[1]["uncertain"]["alt"])
        self.assertEqual(rows[1]["caption"]["value"], "공룡 그림책", "캡션은 바로 고칠 수 있게 열려 있다")
        controller.photos.set_text("p002", "caption", "공룡 그림책 표지")
        self.assertEqual(controller.photos_card()["uncertain"], "", "사진을 고치면 확인 필요 표시가 사라진다")
        self.assertFalse(controller.photos.view()["rows"][1]["uncertain"]["show"])
        controller.photos.set_text("p001", "caption", "바뀐 설명")
        self.assertEqual(controller.photos.manifest.photos[0].confirmed_by_user, False)
        # 확인(확인했어요)으로도 표시가 사라진다
        controller2, provider2 = filled(opened()[0], count=2)
        photo_op(controller2, "create")
        rid = provider2.photo_drafts[-1]["request_id"]
        provider2.photo_states[rid] = "completed"
        provider2.photo_imports[rid] = provider.photo_imports[rid]
        photo_op(controller2, "check")
        photo_op(controller2, "import")
        self.assertEqual(controller2.photos.uncertain_count, 1)
        self.assertEqual(controller2.photos.confirm("p002", True), "ok")
        self.assertEqual(controller2.photos_card()["uncertain"], "")
        self.assertEqual(controller2.photos.confirmed_count, 1, "확인했어요는 사용자가 누른 사진만 켜진다")

    def test_a_missing_photo_is_not_added_and_the_notice_names_only_the_number(self):
        controller, provider = filled(opened()[0], count=2)
        photo_op(controller, "create")
        rid = provider.photo_drafts[-1]["request_id"]
        provider.photo_states[rid] = "completed"
        provider.photo_imports[rid] = PhotoDraftImport(
            "아이랑 동네 도서관 다녀온 날", "첫 문단이에요.\n\n[이미지 1]\n\n[이미지 2]\n\n마무리예요.", (),
            (ImportedPhotoDraftPhoto("C:/example/photo-0.jpg", "p001", 1, 1, "도입", "도서관 입구", "도서관 입구의 모습이에요", False, ""),
             ImportedPhotoDraftPhoto("", "p002", 2, 2)),
            ("p002",))
        photo_op(controller, "check")
        photo_op(controller, "import")
        self.assertEqual(len(controller.photos.manifest.photos), 1)
        self.assertEqual(controller.notice, ("info", "사진 2를 넣지 못했어요 · 사진 정리에서 확인해 주세요"))
        self.assertIn("{{사진 2}}", controller.body, "못 넣은 사진의 자리는 그대로 남아 어긋남 알림이 뜬다")
        card = controller.photo_draft_card()
        self.assertEqual(card["text"], T["pdr_completed_partial"].format(n=1, m=1))

    def test_existing_draft_text_asks_before_overwriting_and_cancel_keeps_it(self):
        controller, provider = made_saving()
        original_title, original_body = controller.title, controller.body
        controller.photo_draft_dialog(REFS)
        controller.photo_draft_add_paths(["C:/example/a.jpg"])
        controller.photo_draft_set_title("새 글감 제목")
        photo_op(controller, "create")
        rid = provider.photo_drafts[-1]["request_id"]
        provider.photo_states[rid] = "completed"
        self.assertEqual(photo_op(controller, "check"), ("started", "import"))
        self.assertEqual(photo_op(controller, "import"), ("started", "confirm_overwrite"))
        self.assertEqual((controller.title, controller.body), (original_title, original_body), "확인 전에는 지금 초안을 그대로 둔다")
        dialog = controller.photo_draft_overwrite_dialog()
        self.assertEqual(dialog["body"], "지금 초안을 이 내용으로 바꿀까요?")
        self.assertEqual(controller.discard_photo_draft_overwrite(), "discarded")
        self.assertEqual((controller.title, controller.body), (original_title, original_body))
        self.assertEqual(controller.photo_draft.state, "idle")
        self.assertEqual(controller.notice, ("info", T["pdr_discard_notice"]))
        self.assertIsNone(controller.photo_draft_overwrite_dialog())

    def test_confirming_overwrite_replaces_the_draft(self):
        controller, provider = made_saving()
        controller.photo_draft_dialog(REFS)
        controller.photo_draft_add_paths(["C:/example/a.jpg"])
        controller.photo_draft_set_title("새 글감 제목")
        photo_op(controller, "create")
        rid = provider.photo_drafts[-1]["request_id"]
        provider.photo_states[rid] = "completed"
        photo_op(controller, "check")
        self.assertEqual(photo_op(controller, "import"), ("started", "confirm_overwrite"))
        self.assertEqual(controller.confirm_photo_draft_overwrite(), "done")
        self.assertEqual(controller.title, "새 글감 제목")
        self.assertIn("{{사진 1}}", controller.body)
        self.assertEqual(len(controller.photos.manifest.photos), 1)

    def test_retry_after_failure_timeout_or_invalid_uses_a_new_request(self):
        for state, expected_key in (("failed", "pdr_failed"), ("rejected", "pdr_failed"), ("timeout", "pdr_timeout"), ("invalid", "pdr_unverified")):
            with self.subTest(state=state):
                controller, provider = filled(opened()[0], count=1)
                photo_op(controller, "create")
                first = provider.photo_drafts[-1]["request_id"]
                provider.photo_states[first] = state
                self.assertEqual(photo_op(controller, "check"), ("started", "done"))
                card = controller.photo_draft_card()
                self.assertEqual((card["state"], card["text"], card["button"], card["enabled"]), ("failed" if state == "rejected" else state, T[expected_key], T["pdr_btn_again"], True))
                self.assertEqual(controller.title, "", "불러오지 않았다")
                controller.photo_draft_dialog(REFS)
                controller.photo_draft_add_paths(["C:/example/again.jpg"])
                controller.photo_draft_set_title("다시 보내는 제목")
                self.assertEqual(photo_op(controller, "create"), ("started", "poll"))
                second = provider.photo_drafts[-1]["request_id"]
                self.assertNotEqual(first, second)
                self.assertIn(first, [item["request_id"] for item in provider.photo_drafts], "앞 요청 폴더는 그대로 남는다")

    def test_a_failed_send_returns_to_ready_and_a_failed_import_adds_nothing(self):
        controller, provider = filled(opened()[0], count=1)
        failure = drafts.DraftFailure("사진 글감 요청 폴더에 쓰지 못했어요. 폴더가 있는지 확인한 뒤 다시 해 주세요", code="FILE_WRITE_FAILED", kind="io")
        with mock.patch.object(provider, "create_photo_draft", side_effect=failure):
            status, applied = photo_op(controller, "create")
        self.assertEqual((status, applied), ("started", "failed"))
        self.assertEqual(controller.photo_draft_card()["state"], "idle")
        self.assertEqual(controller.notice[0], "error")
        controller.notice = None
        controller.photo_draft_dialog(REFS)
        controller.photo_draft_add_paths(["C:/example/a.jpg"])
        controller.photo_draft_set_title("제목")
        photo_op(controller, "create")
        rid = provider.photo_drafts[-1]["request_id"]
        provider.photo_states[rid] = "completed"
        self.assertEqual(photo_op(controller, "check"), ("started", "import"))
        bad = drafts.DraftFailure(T["pdr_unverified"], code="CONTENT_INVALID", kind="invalid")
        with mock.patch.object(provider, "import_photo_draft", side_effect=bad):
            self.assertEqual(photo_op(controller, "import"), ("started", "failed"))
        self.assertEqual(len(controller.photos.manifest.photos), 0)
        self.assertEqual(controller.photo_draft_card()["state"], "invalid")
        self.assertEqual(controller.notice[1], T["pdr_unverified"])

    def test_cancelling_an_active_request_clears_the_pointer_and_stops_polling(self):
        controller, provider = filled(opened()[0], count=1)
        photo_op(controller, "create")
        self.assertTrue(controller.photo_draft.active)
        status, applied = photo_op(controller, "cancel")
        self.assertEqual((status, applied), ("started", "cancelled"))
        self.assertEqual(controller.photo_draft.state, "idle")
        self.assertEqual(controller.notice, ("info", T["pdr_cancelled_notice"]))
        self.assertFalse(controller.can_poll_photo_draft())
        self.assertFalse(controller.photo_draft_card()["cancel"]["visible"])

    def test_restart_restores_the_pending_request(self):
        controller, provider = filled(opened()[0], count=2)
        photo_op(controller, "create")
        request = provider.photo_drafts[-1]
        provider.photo_states[request["request_id"]] = "completed"
        controller.leave()
        self.assertEqual(controller.photo_draft.state, "queued", "D-1206: 화면을 떠나도 진행 중인 요청은 그대로 지켜본다")
        status, applied = photo_op(controller, "restore")
        self.assertEqual((status, applied), ("started", "import"))
        self.assertEqual(controller.photo_draft.request_id, request["request_id"])
        self.assertEqual(photo_op(controller, "import"), ("started", "done"))
        self.assertEqual(len(controller.photos.manifest.photos), 2)
        self.assertEqual(controller.photo_draft_card()["state"], "completed")

    def test_timeout_mentions_checking_crew_and_close_dismisses_the_state(self):
        """D-1206 — 10분이 지나면 쉬운 안내와 재시도·닫기 동선을 준다."""
        controller, provider = filled(opened()[0], count=1)
        photo_op(controller, "create")
        rid = controller.photo_draft.request_id
        provider.photo_states[rid] = "timeout"
        self.assertEqual(photo_op(controller, "check"), ("started", "done"))
        card = controller.photo_draft_card()
        self.assertIn("크루가 켜져 있는지 확인", card["text"])
        self.assertTrue(card["cancel"]["visible"])
        self.assertEqual(card["cancel"]["text"], T["pdr_close_btn"])
        self.assertEqual(card["button"], T["pdr_btn_again"])
        self.assertEqual(photo_op(controller, "cancel"), ("started", "cancelled"))
        self.assertEqual(controller.photo_draft.state, "idle")
        self.assertIsNone(controller.notice, "닫기는 '그만뒀어요' 알림을 띄우지 않는다")

    def test_without_a_dialog_sending_is_unconfirmed_and_without_photos_unready(self):
        controller, _provider = saving()
        self.assertEqual(controller.start_photo_draft()[0], "unconfirmed")
        controller.photo_draft_dialog(REFS)
        self.assertEqual(controller.start_photo_draft()[0], "unready")
        controller.photo_draft_add_paths(["C:/example/a.jpg"])
        self.assertEqual(controller.start_photo_draft()[0], "unready")
        controller.photo_draft_set_title("제목")
        status, job = controller.start_photo_draft()
        if job is not None:
            job.join(30)
        self.assertEqual(status, "started")
        controller.leave()

    def test_view_models_do_not_leak_paths_or_request_ids(self):
        controller, provider = filled(opened()[0], count=1)
        dialog = str(controller.photo_draft_dialog_vm())
        self.assertNotIn("C:/example", dialog)
        photo_op(controller, "create")
        rid = provider.photo_drafts[-1]["request_id"]
        shown = str(controller.photo_draft_card())
        self.assertNotIn(rid, shown)
        self.assertNotIn("C:/example", shown)
        for bad in ("None", "True", "False"):
            for value in controller.photo_draft_card().values():
                if isinstance(value, str):
                    self.assertNotIn(bad, value)


if __name__ == "__main__":
    unittest.main()
