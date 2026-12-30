"""'쇼츠로 보내기' — ② 초안 작성의 화면 규칙(`ui/core/shorts_view.py`·`drafts_view.py`·`drafts.py` 가짜 공급자, 결정 D-1201) 시험. PySide6 없이 돈다.

지키는 것:
  1) 확인 창 — 보낼 문장 수와 함께 보낼 확인한 사진 수만 보이고, 경로·요청 번호·파일 이름은 없다. 취소가 기본 초점인 중앙 팝업 글.
  2) 요청 — 제목·본문·확인한 사진만 싣고(확인하지 않은 사진은 빼고), 대기·진행 중에는 새 요청을 막는다.
  3) 상태 — 완료·실패·시간 초과·확인 불가를 고정 문장으로 알리고 `다시 보내기`(새 요청 번호)를 연다.
  4) 뷰모델·화면 글에 요청 번호·폴더 경로·사진 경로가 없다.
  5) 문구 표(SHORTS_T)의 모든 열쇠가 쓰이고 쓰인 열쇠가 모두 정의되어 있으며 금지 표현이 없다.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ui_drafts_save_core import made_saving  # noqa: E402

from chanceblog_desktop.ui.core import drafts, shorts_text, shorts_view, text  # noqa: E402

T = text.T
UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
CORE = UI_DIR / "core"
QT = UI_DIR / "qt"
PHOTO = "C:/Users/tester/Pictures/battery-01.jpg"
PHOTO_2 = "C:/Users/tester/Pictures/battery-02.jpg"


def shorts_op(controller, op):
    starter, ok, failed = (getattr(controller, name) for name in {"create": ("start_shorts_request", "apply_shorts_result", "apply_shorts_error"),
                                                                   "check": ("start_shorts_check", "apply_shorts_result", "apply_shorts_error"),
                                                                   "verify": ("start_shorts_verify", "apply_shorts_result", "apply_shorts_error"),
                                                                   "open": ("start_shorts_open", "apply_shorts_result", "apply_shorts_error"),
                                                                   "restore": ("start_shorts_restore", "apply_shorts_result", "apply_shorts_error"),
                                                                   "dismiss": ("start_shorts_dismiss", "apply_shorts_result", "apply_shorts_error")}[op])
    results = {}
    status, job = starter(on_done=lambda result, _p: results.setdefault("ok", result), on_error=lambda failure, _p: results.setdefault("failed", failure))
    if job is not None:
        job.join(30)
    if "ok" in results:
        return status, ok(results["ok"])
    if "failed" in results:
        return status, failed(results["failed"])
    return status, None


class BoardTest(unittest.TestCase):
    def test_status_texts_and_button_follow_the_state_machine(self):
        board = shorts_view.ShortsBoard()
        self.assertEqual(board.state, "idle")
        card = board.card()
        self.assertEqual((card["state"], card["text"], card["button"], card["enabled"]), ("idle", "", T["shorts_btn"], True))
        self.assertTrue(card["enabled"])
        self.assertFalse(board.card(allow=False)["enabled"])
        self.assertEqual(board.card(allow=False)["why"], T["shorts_need_draft"])
        self.assertFalse(board.card(ready=False)["enabled"])
        self.assertEqual(board.card(ready=False)["why"], T["shorts_need_more"])
        self.assertEqual(board.remember({"request_id": "vd-20261230-145512-ab12", "requested_at": "2026-12-30T14:55:12+09:00"}), "ok")
        self.assertEqual((board.state, board.status_text()), ("queued", T["shorts_queued"]))
        self.assertTrue(board.active)
        self.assertFalse(board.card()["enabled"])
        self.assertEqual(board.card()["why"], T["shorts_waiting_why"])
        for state, sentence in (("in_progress", "shorts_in_progress"), ("completed", "shorts_completed"), ("failed", "shorts_failed"), ("timeout", "shorts_timeout"),
                                ("invalid", "shorts_unverified")):
            self.assertEqual(board.apply_state(state), "ok")
            self.assertEqual(board.status_text(), T[sentence])
        self.assertEqual(board.apply_state("bogus"), "refused")
        self.assertEqual(board.card()["button"], T["shorts_btn_again"])
        self.assertTrue(board.card()["enabled"], "끝난 뒤에는 다시 보낼 수 있다")
        board.send_failed()
        self.assertEqual((board.state, board.request_id, board.request), ("idle", "", None))
        self.assertEqual(board.card()["button"], T["shorts_btn"])

    def test_dialog_summarises_sentences_and_confirmed_photos_without_paths(self):
        board = shorts_view.ShortsBoard()
        self.assertIsNone(board.dialog())
        board.reset_ask({"sentences": 7, "assets": 0})
        vm = board.dialog()
        self.assertEqual((vm["title"], vm["ok"], vm["cancel"]), (T["shorts_dialog_title"], T["shorts_ok"], T["shorts_cancel"]))
        self.assertIn("문장 7개", vm["body"])
        self.assertIn("사진 없이", vm["body"])
        board.close_ask()
        board.reset_ask({"sentences": 6, "assets": 3})
        vm = board.dialog()
        self.assertIn("문장 6개", vm["body"])
        self.assertIn("사진 3장", vm["body"])
        self.assertNotIn("C:", vm["body"])
        self.assertNotIn("vd-", str(vm))

    def test_the_dialog_lists_sentences_with_checkboxes_and_previews_photo_placement(self):
        board = shorts_view.ShortsBoard()
        texts = ("첫 문장이에요", "둘째 문장이에요", "셋째 문장이에요", "넷째 문장이에요")
        board.reset_ask({"sentences": 4, "texts": texts, "assets": 2})
        vm = board.dialog()
        self.assertEqual([row["text"] for row in vm["sentences"]], [f"{n}. {text}" for n, text in enumerate(texts, 1)])
        self.assertTrue(all(row["checked"] for row in vm["sentences"]))
        self.assertEqual([row["line"] for row in vm["preview"]],
                         ["1. 첫 문장이에요 ↔ 사진 1", "2. 둘째 문장이에요 ↔ 사진 2", "3. 셋째 문장이에요 ↔ 이미지 없음 · 자동 장면", "4. 넷째 문장이에요 ↔ 이미지 없음 · 자동 장면"])
        self.assertTrue(vm["can_send"])
        self.assertEqual(vm["why"], "")
        self.assertEqual(board.ask_selected(), (0, 1, 2, 3))
        vm = board.toggle_ask(1, False)
        self.assertEqual([row["text"] for row in vm["sentences"]], [f"{n}. {text}" for n, text in enumerate(texts, 1)], "문장 목록은 그대로고 체크만 바뀐다")
        self.assertFalse(vm["sentences"][1]["checked"])
        self.assertEqual(board.ask_selected(), (0, 2, 3))
        self.assertEqual([row["line"] for row in vm["preview"]],
                         ["1. 첫 문장이에요 ↔ 사진 1", "2. 셋째 문장이에요 ↔ 사진 2", "3. 넷째 문장이에요 ↔ 이미지 없음 · 자동 장면"], "제외한 문장 뒤로 사진이 당겨진다")
        self.assertIn("문장 3개", vm["body"])
        self.assertTrue(vm["can_send"])
        vm = board.toggle_ask(2, False)
        self.assertFalse(vm["can_send"], "세 문장보다 적으면 보낼 수 없다")
        self.assertIn("세 문장", vm["why"])
        vm = board.toggle_ask(0, False)
        vm = board.toggle_ask(3, False)
        self.assertEqual(vm["selected"], 0)
        self.assertFalse(vm["can_send"])
        self.assertEqual(vm["preview"], [])
        self.assertIn("문장 0개", vm["body"])
        self.assertIsNone(board.toggle_ask(9, True))
        self.assertIsNone(board.toggle_ask(-1, True))
        self.assertIsNotNone(board.toggle_ask(0, True))
        board.close_ask()
        self.assertIsNone(board.dialog())
        self.assertEqual(board.ask_selected(), ())


class FlowTest(unittest.TestCase):
    def test_dialog_uses_the_current_draft_body_and_confirmed_photos_only(self):
        controller, _provider = made_saving()
        controller.photos.add_paths([PHOTO, PHOTO_2])
        controller.photos.confirm("p001", True)
        card = controller.shorts_card()
        self.assertTrue(card["enabled"])
        vm = controller.shorts_dialog()
        self.assertIsNotNone(vm)
        self.assertIn("문장", vm["body"])
        self.assertIn("사진 1장", vm["body"], "확인했어요를 켠 사진만 센다")
        self.assertTrue(controller.shorts.asking)
        controller.shorts_cancel()
        self.assertFalse(controller.shorts.asking)
        self.assertIsNone(controller.shorts_dialog() if controller.shorts.asking else None)

    def test_send_poll_and_finish_blocks_a_second_request_while_active(self):
        controller, provider = made_saving()
        controller.photos.add_paths([PHOTO_2, PHOTO])
        controller.photos.confirm("p001", True)
        controller.photos.confirm("p002", True)
        controller.shorts_dialog()
        status, applied = shorts_op(controller, "create")
        self.assertEqual((status, applied), ("started", "poll"))
        request = provider.shorts_requests[-1]
        self.assertEqual(request["schema"], "crew.video-request/1")
        self.assertEqual(request["requester"], "chanceblog-desktop")
        self.assertEqual(request["voice"], {"provider": "edge", "name": "", "rate": 0})
        self.assertEqual([item["path"] for item in request["materials"]], [PHOTO_2, PHOTO])
        self.assertTrue(request["script"][0]["visual"]["kind"] == "own")
        self.assertEqual(controller.shorts_card()["state"], "queued")
        self.assertFalse(controller.shorts_card()["enabled"])
        controller.shorts_dialog()
        self.assertEqual(controller.start_shorts_request()[0], "busy", "대기 중에는 새 요청을 막는다")
        controller.shorts_cancel()
        rid = request["request_id"]
        provider.shorts_states[rid] = "in_progress"
        self.assertEqual(shorts_op(controller, "check"), ("started", "poll"))
        self.assertEqual(controller.shorts_card()["text"], T["shorts_in_progress"])
        provider.shorts_states[rid] = "completed"
        self.assertEqual(shorts_op(controller, "check"), ("started", "verify"), "완료되면 먼저 영상 파일을 검증한다(D-1206)")
        self.assertEqual(controller.shorts_card()["state"], "completed")
        self.assertFalse(controller.shorts_card()["open"]["enabled"], "검증 전에는 완성 영상 열기가 꺼져 있다")
        self.assertEqual(shorts_op(controller, "verify"), ("started", "done"))
        self.assertTrue(controller.shorts_card()["open"]["enabled"], "다시 검증을 통과하면 완성 영상 열기가 켜진다")
        self.assertEqual(controller.shorts_card()["open"]["text"], T["shorts_open_btn"])
        self.assertEqual(controller.shorts_card()["text"], T["shorts_completed_ready"])
        self.assertEqual(controller.notice, ("ok", T["shorts_completed_ready"]))
        self.assertEqual(controller.shorts_card()["button"], T["shorts_btn_again"])
        self.assertNotIn(rid, str(controller.view()["normal"]["side"]["shorts"]))
        self.assertNotIn("C:/Users", str(controller.view()["normal"]["side"]["shorts"]))
        self.assertNotIn(rid, str(controller.view()["normal"]["side"]["shorts"]))

    def test_only_selected_sentences_are_sent_with_photos_in_selected_order(self):
        controller, provider = made_saving()
        controller.photos.add_paths([PHOTO_2, PHOTO])
        controller.photos.confirm("p001", True)
        controller.photos.confirm("p002", True)
        vm = controller.shorts_dialog()
        total = len(vm["sentences"])
        self.assertGreaterEqual(total, 4)
        texts = [row["text"].split(". ", 1)[1] for row in vm["sentences"]]
        self.assertEqual(vm["preview"][0]["line"], f"1. {texts[0]} ↔ 사진 1")
        self.assertEqual(vm["preview"][total - 1]["photo"], "이미지 없음 · 자동 장면")
        keep = (0, 2, 4)
        for index in range(total):
            if index not in keep:
                self.assertIsNotNone(controller.shorts_toggle(index, False))
        self.assertEqual(controller.shorts.ask_selected(), keep)
        self.assertEqual(controller._shorts_spec().selected, keep)
        status, applied = shorts_op(controller, "create")
        self.assertEqual((status, applied), ("started", "poll"))
        request = provider.shorts_requests[-1]
        self.assertEqual([item["text"] for item in request["script"]], [texts[index] for index in keep])
        self.assertEqual(request["script"][0]["visual"], {"kind": "own", "asset": PHOTO_2, "query": ""}, "고른 첫 문장에 첫 사진")
        self.assertEqual(request["script"][1]["visual"], {"kind": "own", "asset": PHOTO, "query": ""}, "고른 둘째 문장에 둘째 사진")
        self.assertEqual(request["script"][2]["visual"], {"kind": "auto", "asset": "", "query": ""})
        self.assertEqual(len(request["materials"]), 2, "확인한 사진 목록은 그대로다")
        self.assertEqual(len(request), 12, "크루 요청 규격의 칸 열둘 그대로다")

    def test_fewer_than_three_selected_sentences_refuse_to_send_and_cancel_resets_selection(self):
        controller, provider = made_saving()
        controller.shorts_dialog()
        vm = controller.shorts_dialog()
        total = len(vm["sentences"])
        for index in range(2, total):
            vm = controller.shorts_toggle(index, False)
        self.assertEqual(vm["selected"], 2)
        self.assertFalse(vm["can_send"])
        status, job = controller.start_shorts_request()
        self.assertEqual((status, job), ("unconfirmed", None))
        self.assertEqual(controller.notice, ("error", T["shorts_select_min"]))
        self.assertEqual(provider.shorts_requests, [], "고른 문장이 모자라면 요청 파일을 만들지 않는다")
        for index in (0, 1):
            vm = controller.shorts_toggle(index, False)
        self.assertEqual((vm["selected"], vm["can_send"]), (0, False))
        self.assertEqual(controller.start_shorts_request()[0], "unconfirmed")
        self.assertEqual(provider.shorts_requests, [])
        controller.shorts_cancel()
        self.assertFalse(controller.shorts.asking)
        again = controller.shorts_dialog()
        self.assertEqual(again["selected"], total, "다시 열면 모든 문장이 선택된 기본 상태다")
        self.assertTrue(again["can_send"])

    def test_a_subset_sent_request_not_every_sentence(self):
        controller, provider = made_saving()
        controller.shorts_dialog()
        vm = controller.shorts_dialog()
        total = len(vm["sentences"])
        self.assertGreaterEqual(total, 4)
        for index in range(3, total):
            controller.shorts_toggle(index, False)
        self.assertEqual(shorts_op(controller, "create")[0], "started")
        self.assertEqual(len(provider.shorts_requests[-1]["script"]), 3)

    def test_open_rechecks_the_video_and_reports_the_path_only_to_the_shell(self):
        controller, provider = made_saving()
        controller.shorts_dialog()
        self.assertEqual(shorts_op(controller, "create"), ("started", "poll"))
        rid = controller.shorts.request_id
        provider.shorts_states[rid] = "completed"
        self.assertEqual(shorts_op(controller, "check"), ("started", "verify"))
        self.assertEqual(shorts_op(controller, "verify"), ("started", "done"))
        status, applied = shorts_op(controller, "open")
        self.assertEqual((status, applied), ("started", "open"))
        self.assertEqual(controller.shorts_open_path, f"C:/example/{rid}/out/short.mp4")
        self.assertNotIn("short.mp4", str(controller.shorts_card()), "뷰모델에는 경로가 없다")
        self.assertNotIn(rid, str(controller.shorts_card()))
        provider.shorts_output_missing.add(rid)
        self.assertEqual(shorts_op(controller, "open"), ("started", "failed"))
        self.assertEqual(controller.shorts_card()["state"], "invalid")
        self.assertEqual(controller.notice, ("error", T["shorts_output_missing"]))

    def test_restart_restores_the_pending_request_and_dismiss_clears_it(self):
        controller, provider = made_saving()
        controller.shorts_dialog()
        self.assertEqual(shorts_op(controller, "create"), ("started", "poll"))
        request = provider.shorts_requests[-1]
        provider.shorts_states[request["request_id"]] = "completed"
        controller.leave()
        self.assertEqual(controller.shorts.state, "queued", "화면을 떠나도 진행 중인 요청은 남는다(D-1206)")
        self.assertTrue(controller.shorts_pending is None)
        status, applied = shorts_op(controller, "restore")
        self.assertEqual((status, applied), ("started", "verify"))
        self.assertEqual(controller.shorts.request_id, request["request_id"])
        self.assertEqual(shorts_op(controller, "verify"), ("started", "done"))
        self.assertTrue(controller.shorts_card()["open"]["enabled"])
        self.assertEqual(shorts_op(controller, "dismiss"), ("started", "done"))
        self.assertEqual(controller.shorts.state, "idle")
        self.assertEqual(controller.shorts.request_id, "")

    def test_timeout_sentence_mentions_checking_crew_and_close_is_offered(self):
        controller, provider = made_saving()
        controller.shorts_dialog()
        self.assertEqual(shorts_op(controller, "create"), ("started", "poll"))
        provider.shorts_states[controller.shorts.request_id] = "timeout"
        self.assertEqual(shorts_op(controller, "check"), ("started", "done"))
        card = controller.shorts_card()
        self.assertIn("크루가 켜져 있는지 확인", card["text"])
        self.assertTrue(card["dismiss"]["visible"])
        self.assertEqual(card["button"], T["shorts_btn_again"])

    def test_failure_and_invalid_states_are_reported_with_fixed_sentences_and_allow_retry(self):
        controller, provider = made_saving()
        controller.shorts_dialog()
        self.assertEqual(shorts_op(controller, "create"), ("started", "poll"))
        rid = controller.shorts.request_id
        provider.shorts_states[rid] = "failed"
        self.assertEqual(shorts_op(controller, "check"), ("started", "done"))
        self.assertEqual(controller.shorts_card()["text"], T["shorts_failed"])
        controller.shorts_dialog()
        self.assertEqual(shorts_op(controller, "create"), ("started", "poll"))
        self.assertNotEqual(controller.shorts.request_id, rid, "다시 보내기는 새 요청 번호를 만든다")
        provider.shorts_states[controller.shorts.request_id] = "invalid"
        self.assertEqual(shorts_op(controller, "check"), ("started", "done"))
        self.assertEqual(controller.notice, ("error", T["shorts_unverified"]))

    def test_a_short_body_disables_the_button_and_refuses_to_open_the_dialog(self):
        controller, _provider = made_saving()
        controller.set_body("짧은 본문이에요.")
        card = controller.shorts_card()
        self.assertFalse(card["enabled"])
        self.assertEqual(card["why"], T["shorts_need_more"])
        self.assertIsNone(controller.shorts_dialog())
        self.assertEqual(controller.notice, ("error", T["shorts_need_more"]))

    def test_a_failed_send_returns_to_idle_and_shows_the_service_sentence(self):
        controller, provider = made_saving()
        controller.shorts_dialog()

        def boom(request, progress, cancelled):
            raise drafts.DraftFailure("키처럼 보이는 글이 들어 있어 쇼츠 요청을 보내지 않았어요", code="CONTENT_INVALID", kind="invalid")

        provider.create_shorts_request = boom
        status, applied = shorts_op(controller, "create")
        self.assertEqual((status, applied), ("started", "failed"))
        self.assertEqual(controller.shorts.state, "idle")
        self.assertEqual(controller.notice, ("error", "키처럼 보이는 글이 들어 있어 쇼츠 요청을 보내지 않았어요"))


class TextRulesTest(unittest.TestCase):
    def test_every_shorts_text_is_used_and_every_used_text_is_defined(self):
        files = [CORE / "shorts_text.py", CORE / "shorts_view.py", CORE / "drafts_view.py", QtFile("shell.py"), QtFile("draft_screen.py")]
        used = set()
        for path in files:
            used |= set(re.findall(r"""["'](shorts_[a-z0-9_]+)["']""", path.read_text(encoding="utf-8")))
        defined = set(shorts_text.SHORTS_T)
        self.assertEqual(sorted(defined - used), [], "쓰이지 않는 문구가 있다")
        self.assertEqual(sorted(used - defined), [], "정의하지 않은 문구를 쓴다")
        for key, value in shorts_text.SHORTS_T.items():
            self.assertIs(T[key], value, key)
            self.assertTrue(key.startswith("shorts_"), key)
            for word in text.FORBIDDEN:
                self.assertNotIn(word, value, key)
            self.assertNotIn("http", value, key)
            self.assertNotIn(chr(0x7E), value, key)


def QtFile(name):
    return QT / name


if __name__ == "__main__":
    unittest.main()
