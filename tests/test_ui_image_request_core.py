"""크루에 이미지 요청 — 2단계 초안 작성의 화면 규칙(`ui/core/image_request_view.py`·`drafts_view.py`·`drafts.py` 가짜 공급자, 결정 D-1199) 시험. PySide6 없이 돈다.

지키는 것:
  1) 확인 창 — 기본 그림 스타일은 `자연광 스냅 사진`(natural_snapshot), 선택지 넷(자연광 스냅 사진·실사 느낌 사진풍·단순 도식·깔끔한 미니멀 일러스트), 소제목용 그림은 최대 2장 → 모두 1~3장.
  2) 요청 — 보낸 요청은 기준 v1.1(guidelines_version v1.1·no_text 참·자리별 1:1/16:9·한국어 alt)이고, 대기·진행 중에는 새 요청을 막는다.
  3) 받은 그림 — 상태 확인 → 완료면 가져오기 → `사진 정리` 목록에 넣되 `확인했어요` 는 꺼진 채다. 대표는 `도입`, 소제목 그림은 그 소제목, 대체 글은 `alt`.
  4) 실패·시간 초과·확인 불가 — 고정 문장으로 알리고 `다시 요청`(새 요청 번호)을 연다.
  5) 저장한 초안을 다시 열면 같은 초안 번호의 가장 새 요청을 되살려 이어 간다.
  6) 화면 뷰모델에 경로·요청 번호·파일 이름이 없다.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ui_drafts_save_core import made_saving, saved_id, store  # noqa: E402

from chanceblog_desktop.ui.core import drafts, text  # noqa: E402

T = text.T
OPS = {"create": ("start_image_request", "apply_image_request_result", "apply_image_request_error"), "check": ("start_image_request_check", "apply_image_request_result", "apply_image_request_error"),
       "import": ("start_image_request_import", "apply_image_request_result", "apply_image_request_error"), "restore": ("start_image_request_restore", "apply_image_request_result", "apply_image_request_error"),
       "switch": ("start_image_request_switch", "apply_image_request_result", "apply_image_request_error"), "retry": ("start_image_request_retry", "apply_image_request_result", "apply_image_request_error")}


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


def prepared():
    controller, provider = made_saving()
    return controller, provider


class DialogTest(unittest.TestCase):
    def test_the_dialog_defaults_to_natural_snapshot_and_lists_four_styles_and_headings(self):
        controller, _provider = prepared()
        vm = controller.image_request_dialog()
        self.assertIsNotNone(vm)
        self.assertEqual([item["id"] for item in vm["styles"]], ["natural_snapshot", "editorial_photo", "simple_diagram", "minimal_illustration"])
        self.assertEqual([item["active"] for item in vm["styles"]], [True, False, False, False])
        self.assertEqual(vm["styles"][0]["label"], "자연광 스냅 사진")
        self.assertIn("자연광", vm["style_desc"])
        self.assertIn("1:1", vm["format_note"])
        self.assertIn("16:9", vm["format_note"])
        self.assertIn("AI 티", vm["negative_note"])
        self.assertEqual(vm["count_text"], "요청할 그림: 모두 1장")
        self.assertEqual(vm["ok"], "요청 보내기")
        self.assertTrue(controller.image_request.asking)
        controller.image_request_cancel()
        self.assertIsNone(controller.image_request_dialog_vm())

    def test_styles_are_single_choice_and_up_to_two_headings_make_three_images(self):
        controller, _provider = prepared()
        controller.image_request_dialog()
        self.assertEqual(controller.image_request_set_preset("editorial_photo"), "ok")
        self.assertEqual(controller.image_request_set_preset("photo-real"), "refused")
        self.assertEqual(controller.image_request.selection(), ("editorial_photo", ()))
        headings = controller.image_request.ask["headings"]
        self.assertGreaterEqual(len(headings), 1, "시험 후보 글에는 소제목이 있다")
        self.assertEqual(controller.image_request_toggle_heading(0), "ok")
        self.assertEqual(controller.image_request_dialog_vm()["count_text"], "요청할 그림: 모두 2장")
        if len(headings) >= 3:
            self.assertEqual(controller.image_request_toggle_heading(1), "ok")
            self.assertEqual(controller.image_request_dialog_vm()["count_text"], "요청할 그림: 모두 3장")
            self.assertEqual(controller.image_request_toggle_heading(2), "full", "소제목 그림은 최대 2장")
            self.assertEqual(controller.image_request_toggle_heading(0), "ok")
            self.assertEqual(controller.image_request_dialog_vm()["count_text"], "요청할 그림: 모두 2장")
        self.assertEqual(controller.image_request_toggle_heading(99), "refused")


class FlowTest(unittest.TestCase):
    def test_send_poll_import_puts_verified_images_in_the_photo_board_unconfirmed(self):
        controller, provider = prepared()
        controller.image_request_dialog()
        controller.image_request_set_preset("natural_snapshot")
        headings = controller.image_request.ask["headings"]
        if headings:
            controller.image_request_toggle_heading(0)
        status, applied = image_op(controller, "create")
        self.assertEqual(status, "started")
        self.assertEqual(applied, "poll")
        request = provider.image_requests[-1]
        self.assertEqual(request["guidelines_version"], "v1.1")
        self.assertEqual(request["style_preset"], "natural_snapshot")
        self.assertEqual(request["style"], "photo-real")
        self.assertIs(request["no_text"], True)
        self.assertNotIn("negative_rules", request)
        self.assertEqual(request["count"], 2 if headings else 1)
        self.assertEqual([(slot["slot"], slot["aspect_ratio"], slot["target_size"]) for slot in request["slots"]],
                         [("thumb", "1:1", "1024x1024")] + ([("section-1", "16:9", "1280x720")] if headings else []))
        card = controller.photos_card()["request"]
        self.assertEqual((card["state"], card["text"], card["enabled"], card["why"]), ("queued", T["pho_crew_queued"], False, T["pho_crew_waiting_why"]))
        self.assertEqual((controller.image_request_dialog(), controller.start_image_request()[0]), (controller.image_request_dialog(), "busy" if controller.image_request.asking else "unconfirmed"))
        controller.image_request_cancel()
        rid = request["request_id"]
        provider.image_states[rid] = "in_progress"
        self.assertEqual(image_op(controller, "check"), ("started", "poll"))
        self.assertEqual(controller.photos_card()["request"]["text"], T["pho_crew_in_progress"])
        provider.image_states[rid] = "completed"
        self.assertEqual(image_op(controller, "check"), ("started", "import"))
        self.assertEqual(len(controller.photos.manifest.photos), 0, "가져오기 전에는 사진이 없다")
        self.assertEqual(image_op(controller, "import"), ("started", "done"))
        photos = controller.photos.manifest.photos
        self.assertEqual(len(photos), request["count"])
        self.assertTrue(all(not photo.confirmed_by_user for photo in photos), "확인했어요는 꺼진 채다")
        self.assertEqual([photo.preferred_section for photo in photos], ["도입"] + ([headings[0]] if headings else []))
        self.assertEqual(photos[0].caption, "시험 그림 thumb")
        self.assertTrue(all(photo.caption for photo in photos))
        card = controller.photos_card()["request"]
        self.assertEqual((card["state"], card["text"]), ("completed", T["pho_crew_completed"].format(n=request["count"])))
        self.assertEqual((card["button"], card["enabled"]), (T["pho_crew_btn_again"], True))
        self.assertTrue(controller.photos_unsaved())

    def test_retry_after_failure_or_timeout_uses_a_new_request_folder(self):
        for state, expected_key in (("failed", "pho_crew_failed"), ("timeout", "pho_crew_timeout"), ("invalid", "pho_crew_unverified")):
            with self.subTest(state=state):
                controller, provider = prepared()
                controller.image_request_dialog()
                image_op(controller, "create")
                first = provider.image_requests[-1]["request_id"]
                provider.image_states[first] = state
                self.assertEqual(image_op(controller, "check"), ("started", "done"))
                card = controller.photos_card()["request"]
                self.assertEqual((card["state"], card["text"], card["button"], card["enabled"]), (state, T[expected_key], T["pho_crew_btn_again"], True))
                controller.image_request_dialog()
                self.assertEqual(image_op(controller, "create"), ("started", "poll"))
                second = provider.image_requests[-1]["request_id"]
                self.assertNotEqual(first, second)
                self.assertIn(first, [item["request_id"] for item in provider.image_requests], "앞 요청 폴더는 그대로 남는다")

    def test_a_failed_send_returns_to_ready_and_a_failed_import_adds_nothing(self):
        controller, provider = prepared()
        controller.image_request_dialog()
        failure = drafts.DraftFailure("이미지 요청을 보내지 못했어요 · 다시 시도할 수 있어요", code="FILE_WRITE_FAILED", kind="io")
        with mock.patch.object(provider, "create_image_request", side_effect=failure):
            status, applied = image_op(controller, "create")
        self.assertEqual((status, applied), ("started", "failed"))
        self.assertEqual(controller.photos_card()["request"]["state"], "idle")
        self.assertEqual(controller.notice[0], "error")
        self.assertIn("보내지 못했어요", controller.notice[1])
        controller.notice = None
        controller.image_request_dialog()
        image_op(controller, "create")
        rid = provider.image_requests[-1]["request_id"]
        provider.image_states[rid] = "completed"
        self.assertEqual(image_op(controller, "check"), ("started", "import"))
        bad = drafts.DraftFailure(T["pho_crew_unverified"], code="CONTENT_INVALID", kind="invalid")
        with mock.patch.object(provider, "import_image_request", side_effect=bad):
            self.assertEqual(image_op(controller, "import"), ("started", "failed"))
        self.assertEqual(len(controller.photos.manifest.photos), 0)
        self.assertEqual(controller.photos_card()["request"]["state"], "invalid")
        self.assertEqual(controller.notice[1], T["pho_crew_unverified"])

    def test_a_folder_failure_offers_a_switch_button_and_switches_only_when_pressed(self):
        controller, provider = prepared()
        controller.image_request_dialog()
        bad, usable = "E:\\work\\chanceblog-images", "C:\\Users\\me\\chanceblog-images"
        message = f"이미지 요청 폴더 {bad} 를 쓸 수 없어요: 이 컴퓨터에 없는 드라이브(E:)를 가리키고 있어요. 대신 {usable} 폴더를 쓸 수 있어요"
        failure = drafts.DraftFailure(message, code="CONTENT_INVALID", kind="invalid", suggestion=usable)
        with mock.patch.object(provider, "create_image_request", side_effect=failure):
            self.assertEqual(image_op(controller, "create"), ("started", "failed"))
        self.assertIn(bad, controller.notice[1])
        self.assertIn("없는 드라이브(E:)", controller.notice[1])
        card = controller.photos_card()["request"]
        self.assertEqual((card["state"], card["text"], card["tone"]), ("idle", message, "orange"))
        self.assertEqual((card["fix"]["visible"], card["fix"]["text"], card["fix"]["enabled"]), (True, T["pho_crew_fix_btn"], True))
        self.assertIn(usable, card["fix_note"])
        self.assertEqual(provider.switched_roots, [], "누르기 전에는 아무것도 바꾸지 않는다")
        self.assertEqual(image_op(controller, "switch"), ("started", "done"))
        self.assertEqual(provider.switched_roots, [usable])
        self.assertFalse(controller.photos_card()["request"]["fix"]["visible"])
        self.assertEqual(controller.photos_card()["request"]["text"], "")
        self.assertIn("바꿨어요", controller.notice[1])
        self.assertIn(usable, controller.notice[1])

    def test_a_saved_draft_reopens_and_restores_its_latest_request(self):
        controller, provider = prepared()
        store(controller, "save")
        draft_id = saved_id(provider)
        controller.image_request_dialog()
        image_op(controller, "create")
        request = provider.image_requests[-1]
        self.assertEqual(request["draft_id"], draft_id)
        provider.image_states[request["request_id"]] = "completed"
        controller.leave()
        self.assertEqual(controller.image_request.state, "queued", "D-1206: 화면을 떠나도 진행 중인 요청은 그대로 지켜본다")
        status, applied = store(controller, "open", draft_id)
        self.assertTrue(applied)
        self.assertEqual(controller.image_request.state, "queued", "D-1206: 열린 초안에도 진행 중인 요청은 남고 복원이 상태를 다시 맞춘다")
        self.assertEqual(image_op(controller, "restore"), ("started", "import"))
        self.assertEqual(image_op(controller, "import"), ("started", "done"))
        self.assertEqual(len(controller.photos.manifest.photos), request["count"])
        self.assertEqual(controller.photos_card()["request"]["state"], "completed")

    def test_view_models_do_not_leak_paths_or_request_ids(self):
        controller, provider = prepared()
        vm = controller.image_request_dialog()
        before = str(vm)
        image_op(controller, "create")
        request_id = provider.image_requests[-1]["request_id"]
        shown = str(controller.photos_card()) + str(controller.image_request_dialog_vm() or "")
        self.assertNotIn(request_id, shown)
        self.assertNotIn("C:/example", shown)
        title = controller.title
        headings = controller.image_request.ask["headings"] if controller.image_request.ask else controller._image_headings()
        card_strings = " ".join(value for value in controller.photos_card()["request"].values() if isinstance(value, str))
        for secret in (title, *headings):
            if secret:
                self.assertNotIn(secret, card_strings, "카드·상태 한 줄에 글 제목·소제목이 나오지 않는다")
        if controller.notice:
            self.assertNotIn(title or "\0", controller.notice[1])
        for bad in ("None", "True", "False"):
            for value in controller.photos_card()["request"].values():
                if isinstance(value, str):
                    self.assertNotIn(bad, value)
        self.assertNotIn(request_id, before)

    def test_timeout_mentions_checking_crew_and_close_dismisses_the_state(self):
        """D-1206 — 10분이 지나면 쉬운 안내와 재시도·닫기 동선을 준다."""
        controller, provider = prepared()
        controller.image_request_dialog()
        image_op(controller, "create")
        rid = controller.image_request.request_id
        provider.image_states[rid] = "timeout"
        self.assertEqual(image_op(controller, "check"), ("started", "done"))
        card = controller.photos_card()["request"]
        self.assertIn("크루가 켜져 있는지 확인", card["text"])
        self.assertTrue(card["dismiss"]["visible"])
        self.assertEqual(card["button"], T["pho_crew_btn_again"])
        self.assertEqual(controller.image_request_dismiss(), "ok")
        self.assertEqual(controller.photos_card()["request"]["state"], "idle")
        self.assertFalse(controller.photos_card()["request"]["dismiss"]["visible"])
        self.assertEqual(controller.image_request_dismiss(), "refused", "시간 초과 상태가 아니면 닫지 않는다")

    def test_without_a_draft_the_card_explains_it_and_there_is_no_dialog(self):
        controller, _provider = made_saving()
        controller.leave()
        self.assertIsNone(controller.image_request_dialog())
        card = controller.photos_card()["request"]
        self.assertEqual((card["state"], card["text"], card["enabled"], card["why"]), ("idle", "", False, T["pho_crew_need_draft"]))
        self.assertEqual(card["button"], T["pho_crew_btn"])
        self.assertEqual((card["cause"], card["retry"]["visible"]), ("", False))

    def test_a_failed_send_shows_stage_kind_time_and_direct_retry_sends_the_same_values(self):
        controller, provider = prepared()
        controller.image_request_dialog()
        self.assertEqual(controller.image_request_set_preset("editorial_photo"), "ok")
        headings = controller.image_request.ask["headings"]
        if headings:
            controller.image_request_toggle_heading(0)
        cause = {"stage": "request_save", "kind": "file_write_failed", "at": "2026-11-02T10:30:12+09:00"}
        failure = drafts.DraftFailure("이미지 요청을 보내지 못했어요 · 다시 시도할 수 있어요", code="FILE_WRITE_FAILED", kind="io", cause=cause)
        with mock.patch.object(provider, "create_image_request", side_effect=failure):
            self.assertEqual(image_op(controller, "create"), ("started", "failed"))
        card = controller.photos_card()["request"]
        self.assertEqual(card["state"], "idle")
        self.assertEqual(card["cause"], "실패 단계: 요청 저장 · 오류 종류: 파일 쓰기 실패 · 시각: 2026-11-02 10:30:12")
        self.assertEqual((card["retry"]["visible"], card["retry"]["enabled"], card["retry"]["text"]), (True, True, T["pho_crew_retry_btn"]))
        self.assertEqual(provider.image_requests, [], "실패한 요청은 남지 않는다")
        self.assertEqual(controller.start_image_request()[0], "unconfirmed", "확인 창 없이 바로 다시 보낸다")
        self.assertEqual(image_op(controller, "retry"), ("started", "poll"))
        made = provider.image_requests[-1]
        self.assertEqual((made["style_preset"], made["count"]), ("editorial_photo", 2 if headings else 1), "같은 값으로 다시 보낸다")
        self.assertEqual(made["draft_id"], "")
        card = controller.photos_card()["request"]
        self.assertEqual((card["state"], card["cause"], card["retry"]["visible"]), ("queued", "", False))

    def test_failed_timeout_and_invalid_states_show_their_cause_and_direct_retry_uses_a_new_request_number(self):
        for state, failure, expected in (("failed", {"stage": "image_generate", "kind": "crew_failed", "at": "2026-11-02T10:31:00+09:00"}, "실패 단계: 이미지 생성 · 오류 종류: 크루가 만들지 못함 · 시각: 2026-11-02 10:31:00"),
                                         ("timeout", {"stage": "response_wait", "kind": "timeout", "at": "2026-11-02T10:40:12+09:00"}, "실패 단계: 응답 대기 · 오류 종류: 응답 시간 초과 · 시각: 2026-11-02 10:40:12"),
                                         ("invalid", {"stage": "result_read", "kind": "result_invalid", "at": "2026-11-02T10:32:00+09:00"}, "실패 단계: 결과 읽기 · 오류 종류: 받은 결과가 올바르지 않음 · 시각: 2026-11-02 10:32:00")):
            with self.subTest(state=state):
                controller, provider = prepared()
                controller.image_request_dialog()
                self.assertEqual(image_op(controller, "create"), ("started", "poll"))
                first = provider.image_requests[-1]["request_id"]
                provider.image_states[first] = state
                provider.image_failures[first] = failure
                self.assertEqual(image_op(controller, "check"), ("started", "done"))
                card = controller.photos_card()["request"]
                self.assertEqual((card["state"], card["text"]), (state, T[{"failed": "pho_crew_failed", "timeout": "pho_crew_timeout", "invalid": "pho_crew_unverified"}[state]]))
                self.assertEqual(card["cause"], expected, "실패 단계·오류 종류·시각을 카드에 보인다")
                self.assertEqual((card["retry"]["visible"], card["retry"]["enabled"]), (True, True))
                self.assertNotIn(first, str(card), "요청 번호는 화면에 나가지 않는다")
                self.assertEqual(image_op(controller, "retry"), ("started", "poll"))
                second = provider.image_requests[-1]["request_id"]
                self.assertNotEqual(second, first, "재시도는 새 요청 번호 = 새 폴더")
                self.assertEqual({key: provider.image_requests[-1][key] for key in ("draft_id", "title", "summary", "style_preset", "slots", "keywords")},
                                 {key: provider.image_requests[0][key] for key in ("draft_id", "title", "summary", "style_preset", "slots", "keywords")})
                self.assertIn(first, [item["request_id"] for item in provider.image_requests], "앞 요청 폴더는 그대로 남는다")
                card = controller.photos_card()["request"]
                self.assertEqual((card["state"], card["cause"]), ("queued", ""))

    def test_direct_retry_without_a_previous_request_or_while_active_is_refused(self):
        controller, _provider = prepared()
        self.assertEqual(controller.start_image_request_retry()[0], "unavailable", "보낸 적이 없으면 바로 다시 시도할 수 없다")
        self.assertFalse(controller.photos_card()["request"]["retry"]["visible"])
        controller.image_request_dialog()
        image_op(controller, "create")
        self.assertEqual(controller.start_image_request_retry()[0], "busy", "대기·진행 중에는 새 요청을 막는다")
        self.assertFalse(controller.photos_card()["request"]["retry"]["visible"])
        controller.leave()
        self.assertEqual(controller.start_image_request_retry()[0], "unavailable", "초안을 떠나면 앞 초안의 값으로 다시 보내지 않는다")

    def test_a_failure_record_from_outside_keeps_only_closed_values_and_a_time(self):
        controller, _provider = prepared()
        board = controller.image_request
        self.assertEqual(board.note_failure({"stage": "request_save", "kind": "file_write_failed", "at": "2026-11-02T10:30:12+09:00"}), "ok")
        self.assertEqual(board.failure["stage"], "request_save")
        self.assertEqual(board.note_failure({"stage": "AIza비밀", "kind": "token=abc", "at": "2026-11-02T10:30:12+09:00"}), "ok")
        self.assertEqual((board.failure["stage"], board.failure["kind"]), ("other", "unexpected"), "닫힌 목록 밖의 값은 고정 대체값")
        self.assertNotIn("비밀", board.cause_text())
        self.assertEqual(board.note_failure({"stage": "request_save", "kind": "file_write_failed", "at": "not-a-time"}), "refused")
        self.assertEqual(board.note_failure(None), "refused")
        self.assertEqual(board.note_failure({"stage": "request_save", "kind": "file_write_failed", "at": "2026-11-02T10:30:12"}), "refused", "시간대 없는 시각은 거절한다")


if __name__ == "__main__":
    unittest.main()
