"""AI 글쓰기 길 보드(`ui/core/assist_view.py` 의 `AssistBoard`) 시험 — AI-1c WIP 3. 화면 도구·접속·파일이 없다(가짜 공급자 + 진짜 `JobRunner` 의 작업 스레드).

못박는 것:
  · 상태 기계 일곱 단계(`off`·`ready`·`working`·`copy`·`failed`·`result`·`applied`)와 단계마다 보이는 값(vm).
  · **AI 를 부르거나 요청서를 만드는 때는 `보완하기`·`추가 보완` 단추를 눌렀을 때뿐**이다 — 체크·방식·프롬프트·카드 펼침·화면 열기·글 고치기·글 바뀜은 `prepare`·`ask`·`read`·`recheck`·`check_merged` 를 한 번도 부르지 않는다(호출 기록 + 소스 AST).
  · 라운드는 읽을 수 있는 결과가 뜬 때만 센다, 낡음 판정, 되돌리기 모델(첫 스냅샷 유지·손으로 고친 뒤 확인·저장하면 끝), 호스트 정체가 바뀌면 세션을 버린다.
  · 체크 해제는 어느 단계에서든(두 세계: 복사 길·직접 길) 글을 한 글자도 안 바꾸고 늦게 온 결과를 버리며 적용 뒤의 되돌리기는 남긴다.
  · 공급자는 작업 스레드에서만 불린다. 프롬프트·붙인 답·편집기 글은 `repr`·vm 의 예외 자리에 없다.
"""
import ast
import json
import queue
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import app_state, assist_fake as af, assist_merge as am, assist_view as av, jobs  # noqa: E402
from chanceblog_desktop.ui.core.services import FakeHomeProvider  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

CORE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core"
BODY = "## 첫째 소제목\n\n첫째 문단입니다. 내용이 이어집니다.\n\n## 둘째 소제목\n\n둘째 문단입니다.\n"
LONG_BODY = BODY + ("긴 글을 위한 문단입니다. " * 60 + "\n\n") * 3                      # 가짜 점검표가 '분량 충분' 으로 보는 글(600자 넘음)
ADDED = "AI 가 더한 문단입니다. 같은 이야기를 한 번 더 풀어 씁니다."
CANARY = "카나리아문장-7Q9X"
RESULT_ONE = af.reading_of((af.make_piece(1, am.PIECE_LENGTH, "첫째 소제목", (ADDED,)), af.make_item(1, "분량 채우기")))


def message_vm(code, *keys):
    return {"code": code, "text": "문장 " + code, "actions": [{"key": key, "text": af.ACTIONS[key]} for key in keys], "where": None}


class StubDrafts:
    """초안 컨트롤러의 글 부분만 닮은 대역 — 보드가 읽고 쓰는 값뿐."""

    def __init__(self, title="제목", body=BODY):
        self.state, self.result = "normal", object()
        self.title, self.body, self.blog, self.post_type = title, body, "A", None
        self.busy = False

    @property
    def locked(self):
        return self.result is not None and self.busy

    def set_title(self, text):
        if self.locked:
            return False
        self.title = text
        return True

    def set_body(self, text):
        if self.locked:
            return False
        self.body = text
        return True

    def assist_write(self, title, body):
        """진짜 컨트롤러의 `assist_write` 와 같은 겉모양 — 글만 바꾼다(의도적 갱신 AI-1c WIP 9: `DraftHost.write` 가 `set_title`·`set_body` 대신 이 한 줄로 쓴다 — 기억은 `test_ui_drafts_ai_count` 가 진짜 컨트롤러로 본다)."""
        if self.locked:
            return False
        self.title, self.body = title, body
        return True

    def regenerate(self):
        self.result = object()


class Bench:
    """보드 + 가짜 공급자 + 진짜 JobRunner. 작업 결과는 큐에 쌓였다가 `pump`/`settle` 에서 화면 스레드(시험 스레드)가 보드에 넘긴다."""

    def __init__(self, *, available=False, body=BODY, title="제목", on=True, mode=None, ask="", opened=True, drafts=None):
        self.fake = af.FakeAssistProvider(available=available)
        self.fake.prefs.update({"on": on, "ask": ask})
        if mode:
            self.fake.prefs["mode"] = mode
        self.runner = jobs.JobRunner()
        self.drafts = (drafts or StubDrafts)(title, body)
        self.board = av.AssistBoard(self.fake, self.runner, hosts={"draft": av.DraftHost(self.drafts)})
        self.events = queue.Queue()
        self.board.callbacks = {"on_done": lambda result, payload: self.events.put(("done", payload, result)),
                                "on_error": lambda failure, payload: self.events.put(("error", payload, failure)),
                                "on_cancel": lambda payload: self.events.put(("cancel", payload, None))}
        self.effects = []
        if opened:
            self.open()

    def open(self):
        started = self.board.host_shown("draft")
        self.settle()
        return started

    def pump(self):
        count = 0
        while True:
            try:
                kind, payload, value = self.events.get_nowait()
            except queue.Empty:
                return count
            count += 1
            if kind == "done":
                self.effects.append(self.board.apply_done(payload, value))
            elif kind == "error":
                self.board.apply_failed(payload, value)
            else:
                self.board.apply_cancelled(payload)

    def settle(self, timeout=10.0):
        deadline = time.monotonic() + timeout
        while True:
            self.runner.join_all(timeout)
            if self.pump() == 0 and not self.runner.running():
                return
            if time.monotonic() > deadline:
                raise AssertionError("작업이 끝나지 않았다")

    def effect(self):
        """마지막으로 받은 비어 있지 않은 효과(`apply_done` 이 돌려준 사전)."""
        return next((item for item in reversed(self.effects) if item), {})

    def wait(self, predicate, timeout=5.0):
        deadline = time.monotonic() + timeout
        while True:
            self.pump()
            if predicate():
                return
            if time.monotonic() > deadline:
                raise AssertionError("기다리던 일이 일어나지 않았다")
            time.sleep(0.002)

    # ---- 단계로 가는 길 ----
    def to_copy(self):
        assert self.board.run()["status"] == "started"
        self.settle()
        assert self.board.step() == "copy", self.board.step()

    def to_result(self, text="붙인 답"):
        if self.fake.available:
            assert self.board.run()["status"] == "started"
            self.settle()
        else:
            self.to_copy()
            assert self.board.read_answer(text)["status"] == "started"
            self.settle()
        assert self.board.step() == "result", self.board.step()

    def to_applied(self):
        self.to_result()
        assert self.board.use_result()["status"] == "started"
        self.settle()
        assert self.board.step() == "applied", self.board.step()

    def to_failed(self):
        if self.fake.available:
            self.fake.script["ask"] = lambda spec: {"message": message_vm("busy", "again", "edit")}
            assert self.board.run()["status"] == "started"
            self.settle()
        else:
            self.fake.script["read"] = lambda spec: {"message": message_vm("format_unreadable", "recopy", "view")}
            self.to_copy()
            assert self.board.read_answer("못 읽는 답")["status"] == "started"
            self.settle()
        assert self.board.step() == "failed", self.board.step()

    def to_working(self):
        """준비(복사 길) 또는 직접 부탁(직접 길)이 돌고 있는 채로 붙잡는다 — `release` 로 푼다."""
        name = "ask" if self.fake.available else "prepare"
        before = self.fake.count(name)
        self.fake.holds[name] = threading.Event()
        assert self.board.run()["status"] == "started"
        self.wait(lambda: self.fake.count(name) == before + 1)
        assert self.board.step() == "working"

    def release(self):
        for event in self.fake.holds.values():
            event.set()

    def editor(self):
        return (self.drafts.title, self.drafts.body)

    def view(self):
        view = self.board.view()
        json.dumps(view, ensure_ascii=False)                       # vm 은 늘 글·숫자·참거짓만 — 위젯·조각 객체가 섞이지 않는다
        return view

    def calls(self, *names):
        return self.fake.names(*names)


AI_CALLS = ("prepare", "ask", "read", "recheck", "check_merged", "summarize")
STATE_NAMES = ("off", "ready", "working", "copy", "failed", "result", "applied")


def make_state(world, state):
    """`world` 는 'copy'(복사 길)·'direct'(직접 길), `state` 는 단계 이름. 시험 도구 한 묶음(`Bench`)을 그 단계에 세워 돌려준다."""
    bench = Bench(available=(world == "direct"), on=(state != "off"))
    if state == "working":
        bench.to_working()
    elif state == "copy":
        bench.to_copy()
    elif state == "failed":
        bench.to_failed()
    elif state == "result":
        bench.to_result()
    elif state == "applied":
        bench.to_applied()
    return bench


class PairingTest(unittest.TestCase):
    def test_the_app_state_pairs_the_assist_provider_injected_then_home_pair_then_fake(self):
        state = app_state.AppState()
        self.assertIsInstance(state.assist_provider, af.FakeAssistProvider)
        self.assertIs(state.assist.provider, state.assist_provider)
        self.assertIs(state.assist.hosts["draft"].drafts, state.drafts)
        self.assertEqual(state.assist_provider.calls, [], "짝을 만드는 것만으로는 공급자를 부르지 않는다")
        self.assertEqual(state.assist.step(), "off")
        mine = af.FakeAssistProvider()
        self.assertIs(app_state.AppState(assist=mine).assist_provider, mine)

        class Paired(FakeHomeProvider):
            def assist_provider(self):
                return mine

        self.assertIs(app_state.AppState(Paired()).assist_provider, mine)
        self.assertIs(app_state.AppState(Paired(), assist=af.FakeAssistProvider()).assist_provider is mine, False, "주입값이 짝보다 먼저다")

    def test_leaving_the_draft_menu_drops_the_session_and_cancels_running_work(self):
        state = app_state.AppState()
        state.assist_provider.prefs["on"] = True
        made = SimpleNamespace(body=SimpleNamespace(titles=("제목",), body_text=BODY, selected_title="제목"), options={}, blog="A")      # 초안 컨트롤러가 읽는 모양만 갖춘 대역(고친 곳 없음)
        state.drafts.state, state.drafts.result, state.drafts.title, state.drafts.body = "normal", made, "제목", BODY
        state.assist.callbacks = {}
        self.assertTrue(state.nav("drafts"))
        state.assist.host_shown("draft")
        state.runner.join_all(5)
        self.assertEqual(state.assist.active, "draft")
        self.assertTrue(state.nav("home", force=True))
        self.assertIsNone(state.assist.active)
        self.assertEqual(state.assist.card_state, av.CARD_NONE)
        self.assertIsNone(state.assist.session)


class OpenAndPrefsTest(unittest.TestCase):
    def test_opening_reads_prefs_and_assesses_once_and_never_asks_ai(self):
        bench = Bench(opened=False, on=True, mode="length", ask="더 길게 써 주세요")
        self.assertEqual(bench.board.host_shown("draft"), ("prefs", "assess"))
        bench.settle()
        self.assertEqual(bench.calls(), ["load_prefs", "assess"] if bench.calls()[0] == "load_prefs" else ["assess", "load_prefs"])
        self.assertEqual(bench.board.prefs, {"on": True, "mode": "length", "ask": "더 길게 써 주세요", "tone_profile": ""})   # 의도적 갱신(D-1173)
        self.assertEqual(bench.board.host_shown("draft"), (), "다시 그려도 다시 읽지 않는다")
        bench.settle()
        self.assertEqual(sorted(bench.calls()), ["assess", "load_prefs"])
        self.assertEqual(bench.view()["card"]["state"], "ready")
        self.assertEqual(bench.board.step(), "ready")

    def test_without_a_draft_nothing_is_read_and_nothing_shows(self):
        bench = Bench(opened=False)
        bench.drafts.state = "empty"
        self.assertEqual(bench.board.host_shown("draft"), ())
        bench.settle()
        self.assertEqual(bench.calls(), [])
        self.assertFalse(bench.view()["visible"])

    def test_a_value_changed_before_the_prefs_arrive_is_not_overwritten(self):
        bench = Bench(opened=False, on=False)
        bench.fake.holds["load_prefs"] = threading.Event()
        bench.board.host_shown("draft")
        bench.wait(lambda: bench.fake.count("load_prefs") == 1)
        bench.board.set_on(True)
        bench.release()
        bench.settle()
        self.assertTrue(bench.board.prefs["on"])
        self.assertEqual(bench.fake.saved, [{"on": True}], "읽기가 끝난 뒤 바꾼 값 하나만 저장한다")

    def test_checkbox_mode_and_ask_are_saved_when_they_change_and_same_values_do_nothing(self):
        bench = Bench(on=False)
        self.assertEqual(bench.board.set_on(True)["status"], "on")
        self.assertEqual(bench.board.set_on(True)["status"], "same")
        self.assertEqual(bench.board.set_mode("title")["status"], "changed")
        self.assertEqual(bench.board.set_mode("title")["status"], "same")
        self.assertEqual(bench.board.set_mode("없는 방식")["status"], "unknown")
        self.assertEqual(bench.board.prefs["mode"], "title")
        bench.settle()
        self.assertEqual(bench.fake.prefs, {"on": True, "mode": "title", "ask": "", "tone_profile": "", "tone_profiles": [], "tone_profiles_broken": 0})   # 의도적 갱신(D-1173)
        self.assertEqual(bench.board.step(), "ready")

    def test_rapid_changes_run_one_save_and_wait_one(self):
        bench = Bench(on=True)
        bench.fake.holds["save_prefs"] = threading.Event()
        bench.board.set_on(False)
        bench.wait(lambda: bench.fake.count("save_prefs") == 1)
        bench.board.set_mode("length")
        bench.board.set_mode("title")
        bench.board.set_on(True)
        self.assertEqual(bench.fake.count("save_prefs"), 1, "도는 동안은 대기 하나로 합친다")
        bench.release()
        bench.settle()
        self.assertEqual(bench.fake.saved, [{"on": False}, {"mode": "title", "on": True}])

    def test_ask_is_checked_and_saved_together_run_one_wait_one(self):
        bench = Bench()
        bench.fake.holds["sync_ask"] = threading.Event()
        bench.board.set_ask("a")
        bench.wait(lambda: bench.fake.count("sync_ask") == 1)
        for index in range(2, 7):
            bench.board.set_ask("a" * index)
        self.assertEqual(bench.fake.count("sync_ask"), 1)
        bench.release()
        bench.settle()
        self.assertEqual(bench.fake.count("sync_ask"), 2, "실행 1 + 대기 1")
        self.assertEqual(bench.fake.last("sync_ask").spec, "a" * 6)
        self.assertEqual(bench.fake.prefs["ask"], "a" * 6)
        self.assertFalse(bench.board.commit_ask(), "이미 점검·저장한 글이면 시작할 일이 없다")
        self.assertEqual(bench.board.set_ask("a" * 6)["status"], "same")

    def test_an_ask_that_fails_the_check_blocks_the_button_and_is_not_saved(self):
        bench = Bench()
        bench.board.set_ask("가" * 301)
        bench.settle()
        view = bench.view()
        self.assertEqual(bench.board.ask_problem["code"], "ask_too_long")
        self.assertFalse(view["button"]["enabled"])
        self.assertEqual(view["button"]["why"], bench.board.ask_problem["text"])
        self.assertEqual(view["ask"]["problem"]["code"], "ask_too_long")
        self.assertEqual(bench.fake.prefs["ask"], "", "걸린 글은 저장하지 않는다")
        self.assertEqual(bench.board.run()["status"], "blocked")
        self.assertEqual(bench.calls("prepare"), [])
        bench.board.set_ask("가" * 300)
        bench.settle()
        self.assertIsNone(bench.board.ask_problem)
        self.assertTrue(bench.view()["button"]["enabled"])
        self.assertEqual(view["ask"]["count"], T["assist_ask_count"].format(count=301, limit=300))
        self.assertTrue(view["ask"]["over"])

    def test_commit_ask_starts_the_pending_check_when_the_button_is_pressed(self):
        bench = Bench()
        bench.fake.holds["sync_ask"] = threading.Event()
        bench.board.set_ask("프롬프트")
        bench.wait(lambda: bench.fake.count("sync_ask") == 1)
        bench.board.set_ask("프롬프트 둘")
        self.assertTrue(bench.board.commit_ask())
        bench.release()
        bench.settle()
        self.assertEqual(bench.fake.last("sync_ask").spec, "프롬프트 둘")


class CallsOnlyAtButtonsTest(unittest.TestCase):
    """운영자 정정 K-5 — AI 도 요청서도 `보완하기`·`추가 보완` 을 누르기 전에는 없다."""

    def test_nothing_but_checks_and_saves_runs_before_the_button(self):
        for world in ("copy", "direct"):
            with self.subTest(world=world):
                bench = Bench(available=(world == "direct"), on=False)
                board = bench.board
                board.set_on(True)
                board.set_mode("intro")
                board.set_mode("auto")
                board.set_ask("프롬프트")
                board.commit_ask()
                board.toggle_card()
                board.toggle_card()
                board.text_changed()
                board.recheck()
                bench.drafts.body += "더 쳤다\n"
                board.text_changed()
                board.toggle_preview()
                board.set_on(False)
                board.set_on(True)
                bench.drafts.regenerate()
                bench.open()
                bench.settle()
                self.assertEqual(bench.calls(*AI_CALLS), [], "단추를 누르기 전에 AI·요청서 호출이 있었다")
                self.assertTrue(set(bench.calls()) <= {"load_prefs", "save_prefs", "sync_ask", "assess"}, bench.calls())

    def test_one_click_makes_one_request_and_the_direct_road_asks_once_in_the_same_click(self):
        bench = Bench()
        bench.board.run()
        bench.settle()
        self.assertEqual(bench.calls("prepare", "ask", "read", "recheck"), ["prepare"])
        direct = Bench(available=True)
        counted = []
        direct.board._assist_before_call = lambda: counted.append(1) or True
        direct.board.run()
        direct.settle()
        self.assertEqual(direct.calls("prepare", "ask", "read", "recheck"), ["prepare", "ask"])
        self.assertEqual(counted, [1], "열린 칸은 호출 전에 정확히 한 번")
        self.assertEqual(direct.board.step(), "result")

    def test_the_open_slot_returning_false_means_no_call_at_all(self):
        bench = Bench(available=True)
        bench.board._assist_before_call = lambda: False
        bench.board.run()
        bench.settle()
        self.assertEqual(bench.calls("prepare", "ask"), ["prepare"])
        self.assertEqual(bench.board.step(), "ready")
        self.assertIsNone(bench.board.request)

    def test_pressing_the_button_twice_in_a_row_is_one_job(self):
        bench = Bench()
        bench.fake.holds["prepare"] = threading.Event()
        self.assertEqual(bench.board.run()["status"], "started")
        self.assertEqual(bench.board.run()["status"], "unavailable", "일하는 중에는 다시 시작하지 않는다")
        bench.release()
        bench.settle()
        self.assertEqual(bench.calls("prepare"), ["prepare"])

    def test_typing_in_the_paste_box_or_the_editor_reads_nothing(self):
        bench = Bench()
        bench.to_copy()
        bench.drafts.body += "치는 중\n"
        bench.board.text_changed()
        bench.settle()
        self.assertEqual(bench.calls("read", "ask"), [])

    def test_a_second_copy_press_while_the_check_runs_or_just_after_it_ended_starts_nothing(self):
        """변이 점검이 찾은 틈 — `복사` 를 거푸 눌러도 보내기 직전 점검은 한 번이다. 일이 도는 동안뿐 아니라 일은 끝났지만 결과를 화면 스레드가 아직 받지 않은 틈에도 새로 시작하지 않는다 —
        둘 다 `copy_busy`(복사 점검 중 표지)가 막아 `unavailable` 이다(그 표지가 없으면 도는 동안은 `busy`, 틈에서는 점검이 한 번 더 시작된다)."""
        bench = Bench()
        bench.to_copy()
        bench.fake.holds["recheck"] = threading.Event()
        self.assertEqual(bench.board.copy_request()["status"], "started")
        self.assertEqual(bench.board.copy_request()["status"], "unavailable", "점검이 도는 동안")
        bench.release()
        bench.runner.join_all(10)                                                   # 일은 끝났다 — 결과는 큐에 있고 보드는 아직 받지 않았다
        self.assertEqual(bench.board.copy_request()["status"], "unavailable", "결과를 받기 전 틈에도 새로 시작하지 않는다")
        bench.settle()
        self.assertEqual(bench.calls("recheck"), ["recheck"])
        self.assertEqual(bench.effect()["status"], "copy")


class CopyPathTest(unittest.TestCase):
    def test_the_whole_copy_road_from_the_button_to_apply_and_undo(self):
        bench = Bench()
        original = bench.editor()
        view = bench.view()
        self.assertEqual(view["step"], "ready")
        self.assertEqual([item["key"] for item in view["mode"]["items"]], list(af.MODE_KEYS))
        self.assertEqual(view["button"]["text"], "보완하기")
        self.assertTrue(view["button"]["enabled"])
        self.assertEqual(view["ask"]["limit"], 300)
        self.assertNotIn("copy", view)
        self.assertEqual(bench.board.run()["status"], "started")
        working = bench.view()
        self.assertEqual((working["step"], working["working"]["what"], working["working"]["cancel"]), ("working", "prepare", "취소"))
        bench.settle()
        copy = bench.view()["copy"]
        self.assertEqual(bench.board.step(), "copy")
        self.assertTrue(copy["first_line"]["text"].startswith("AI 연결 없이도"))
        self.assertEqual([item["key"] for item in copy["first_line"]["actions"]], ["edit"], "`복사` 는 약관 옆 단추 하나뿐이다")
        self.assertEqual(copy["terms"], T["assist_terms"])
        self.assertEqual(copy["copy"], "복사")
        self.assertFalse(copy["preview_open"])
        self.assertEqual(copy["preview"]["lines"], ["넣은 것: 글 정보, 점검표", "뺀 것: 글 원문", T["assist_preview_check"]])
        self.assertEqual(copy["preview_toggle"], T["assist_preview_open"])
        self.assertEqual(bench.board.toggle_preview()["status"], "open")
        self.assertEqual(bench.view()["copy"]["preview_toggle"], T["assist_preview_close"])
        self.assertEqual(bench.editor(), original, "요청서까지 글은 한 글자도 안 바뀐다")
        # 복사 — 보내기 직전 한 번 더 점검하고, 통과해야 클립보드에 넣을 글이 효과로 나온다
        self.assertEqual(bench.board.copy_request()["status"], "started")
        self.assertTrue(bench.view()["copy"]["busy"])
        bench.settle()
        self.assertEqual(bench.effect()["status"], "copy")
        self.assertIn("[가짜 요청서]", bench.effect()["copy"])
        self.assertEqual(bench.board.copied(True)["status"], "copied")
        self.assertEqual(bench.view()["copy"]["note"], {"tone": "ok", "text": T["assist_copied"]})
        self.assertEqual(bench.board.copied(False)["status"], "failed")
        self.assertEqual(bench.view()["copy"]["note"]["text"], T["assist_copy_failed"])
        # 붙여 넣은 답 읽기
        self.assertEqual(bench.board.read_answer("   ")["status"], "empty")
        self.assertEqual(bench.view()["copy"]["message"]["code"], "empty_paste")
        self.assertEqual(bench.calls("read"), [])
        self.assertEqual(bench.board.read_answer("답입니다")["status"], "started")
        self.assertEqual(bench.view()["working"]["what"], "read")
        bench.settle()
        result = bench.view()["result"]
        self.assertEqual(bench.board.step(), "result")
        self.assertEqual(bench.board.rounds_made(), 1)
        self.assertEqual([(item["number"], item["verdict"], item["selectable"], item["checked"]) for item in result["items"]], [(1, "pass", True, True)])
        self.assertTrue(result["use"]["enabled"])
        self.assertTrue(result["changed"])
        self.assertTrue(any(row["kind"] == "added" and row["text"] == ADDED for row in result["right"]))
        self.assertTrue(any(row["kind"] == "folded" or row["kind"] == "same" for row in result["left"]))
        self.assertEqual(bench.editor(), original, "고르기·비교까지 글은 그대로")
        self.assertEqual(bench.view()["result"]["summary"]["state"], "ready")
        # 이대로 사용
        self.assertEqual(bench.board.use_result()["status"], "started")
        self.assertEqual(bench.view()["working"]["what"], "merge")
        bench.settle()
        self.assertEqual(bench.effect()["status"], "applied")
        self.assertEqual(bench.board.step(), "applied")
        self.assertIn(ADDED, bench.drafts.body)
        self.assertEqual(bench.drafts.body.replace(ADDED + "\n\n", ""), BODY, "건드리지 않은 글은 한 글자도 안 바뀌고 문단 하나만 끼어들었다")
        applied = bench.view()
        self.assertEqual(applied["badge"]["count"], 1)
        self.assertEqual(applied["undo"]["text"], "되돌리기")
        self.assertEqual(applied["notice"]["text"], T["assist_applied"])
        self.assertEqual(bench.calls("check_merged"), ["check_merged"])
        # 되돌리기
        outcome = bench.board.undo()
        self.assertEqual(outcome["status"], "undone")
        self.assertEqual(bench.editor(), original)
        self.assertEqual(bench.board.step(), "ready")
        self.assertIsNone(bench.view()["badge"])
        self.assertIsNone(bench.view()["undo"])
        self.assertEqual(bench.board.rounds_made(), 1, "되돌려도 라운드는 줄지 않는다")

    def test_the_cancel_button_returns_to_ready_with_the_text_unchanged(self):
        for state in ("working", "copy"):
            with self.subTest(state=state):
                bench = Bench()
                original = bench.editor()
                if state == "working":
                    bench.to_working()
                else:
                    bench.to_copy()
                self.assertEqual(bench.board.cancel()["status"], "cancelled")
                self.assertEqual(bench.board.step(), "ready")
                self.assertEqual(bench.view()["notice"]["text"], bench.fake.sentences["cancelled"]["text"])
                bench.release()
                bench.settle()
                self.assertEqual(bench.board.step(), "ready", "늦게 온 결과는 버려진다")
                self.assertIsNone(bench.board.request)
                self.assertEqual(bench.editor(), original)
                self.assertEqual(bench.board.rounds_made(), 0)
        bench = Bench()
        self.assertEqual(bench.board.cancel()["status"], "unavailable")

    def test_the_first_line_actions_have_something_to_do(self):
        bench = Bench()
        bench.to_copy()
        for item in bench.view()["copy"]["first_line"]["actions"]:
            self.assertIn(bench.board.act(item["key"])["status"], ("focus",), item)


class DirectPathTest(unittest.TestCase):
    def test_the_direct_road_goes_from_the_button_to_the_result_in_one_click(self):
        bench = Bench(available=True)
        original = bench.editor()
        bench.board.run()
        bench.settle()
        self.assertEqual(bench.board.step(), "result")
        self.assertEqual(bench.calls("prepare", "ask", "read", "recheck"), ["prepare", "ask"])
        self.assertEqual(bench.editor(), original)
        self.assertEqual(bench.board.rounds_made(), 1)

    def test_the_progress_line_counts_seconds_and_cancel_discards_the_late_answer(self):
        bench = Bench(available=True)
        original = bench.editor()
        bench.to_working()
        self.assertEqual(bench.view()["working"]["what"], "ask")
        self.assertEqual(bench.view()["working"]["text"], T["assist_calling"].format(seconds=0))
        self.assertTrue(bench.board.tick() and bench.board.tick() and bench.board.tick())
        self.assertEqual(bench.view()["working"]["text"], T["assist_calling"].format(seconds=3))
        self.assertEqual(bench.board.cancel()["status"], "cancelled")
        self.assertFalse(bench.board.tick(), "일하지 않을 때는 초를 올리지 않는다")
        bench.release()
        bench.settle()
        self.assertEqual(bench.board.step(), "ready")
        self.assertEqual(bench.board.rounds_made(), 0)
        self.assertEqual(bench.editor(), original)
        self.assertIsNone(bench.board.reading)

    def test_a_failure_shows_the_sentence_and_the_press_again_button_is_one_more_click(self):
        bench = Bench(available=True)
        bench.to_failed()
        failed = bench.view()["failed"]
        self.assertEqual(failed["message"]["code"], "busy")
        self.assertEqual([item["key"] for item in failed["message"]["actions"]], ["again", "edit"])
        self.assertEqual(bench.board.rounds_made(), 0, "실패는 라운드를 세지 않는다")
        bench.fake.script.pop("ask")
        self.assertEqual(bench.board.act("again")["status"], "started")
        bench.settle()
        self.assertEqual(bench.board.step(), "result")
        self.assertEqual(bench.calls("prepare", "ask"), ["prepare", "ask", "prepare", "ask"], "다시 누르기 = 사용자가 한 번 더 누른 것")


class FailureTest(unittest.TestCase):
    def test_a_refusal_shows_the_sentence_and_close_returns_to_ready(self):
        bench = Bench()
        original = bench.editor()
        bench.fake.script["prepare"] = lambda spec: {"refusal": message_vm("precheck_blocked", "place", "edit")}
        bench.board.run()
        bench.settle()
        view = bench.view()
        self.assertEqual(view["step"], "failed")
        self.assertEqual(view["failed"]["message"]["code"], "precheck_blocked")
        self.assertEqual([item["key"] for item in view["failed"]["message"]["actions"]], ["edit"], "위치로 이동은 프롬프트 칸 문제일 때만 그린다")
        self.assertEqual(bench.board.act("edit"), {"status": "focus", "focus": "editor"})
        self.assertEqual(bench.board.close_failed()["status"], "closed")
        self.assertEqual(bench.board.step(), "ready")
        self.assertEqual(bench.editor(), original)
        self.assertEqual(bench.board.rounds_made(), 0)

    def test_the_direct_edit_button_closes_the_failure_so_the_run_button_comes_back_but_result_and_copy_steps_stay(self):
        bench = Bench()
        original = bench.editor()
        bench.fake.script["prepare"] = lambda spec: {"refusal": message_vm("precheck_blocked", "edit")}
        bench.board.run()
        bench.settle()
        self.assertEqual(bench.board.step(), "failed")
        self.assertEqual(bench.board.act("edit"), {"status": "focus", "focus": "editor"})
        self.assertEqual(bench.board.step(), "ready", "직접 고치기 = AI 를 쓰지 않고 손으로 — 실패 문장은 닫힌다(지시서 K 표)")
        self.assertEqual(bench.editor(), original)
        bench.fake.script.pop("prepare")
        self.assertEqual(bench.board.run()["status"], "started", "닫힌 뒤에는 `보완하기` 를 다시 누를 수 있다")
        bench.settle()
        self.assertEqual(bench.board.step(), "copy")
        self.assertEqual(bench.board.act("edit")["focus"], "editor")
        self.assertEqual(bench.board.step(), "copy", "복사 단계의 `직접 고치기` 는 단계를 그대로 둔다")
        bench = Bench()
        bench.to_result()
        self.assertEqual(bench.board.act("edit")["focus"], "editor")
        self.assertEqual(bench.board.step(), "result", "결과 단계의 `직접 고치기` 는 결과를 그대로 둔다")

    def test_the_place_button_closes_the_failure_too_and_the_ask_range_is_still_selected(self):
        bench = Bench()
        message = message_vm("precheck_blocked", "place", "edit")
        message["where"] = {"kind": "user_ask", "start": 2, "end": 5}
        bench.fake.script["prepare"] = lambda spec: {"refusal": message}
        bench.board.run()
        bench.settle()
        self.assertEqual(bench.board.act("place"), {"status": "focus", "focus": "ask", "select": (2, 5)})
        self.assertEqual(bench.board.step(), "ready", "프롬프트를 고친 뒤 `보완하기` 를 다시 누를 수 있어야 한다")

    def test_the_place_button_shows_only_for_an_ask_problem_and_selects_that_range(self):
        bench = Bench()
        message = message_vm("precheck_blocked", "place", "edit")
        message["where"] = {"kind": "user_ask", "start": 2, "end": 5}
        bench.fake.script["prepare"] = lambda spec: {"refusal": message}
        bench.board.run()
        bench.settle()
        keys = [item["key"] for item in bench.view()["failed"]["message"]["actions"]]
        self.assertEqual(keys, ["place", "edit"])
        self.assertEqual(bench.board.act("place"), {"status": "focus", "focus": "ask", "select": (2, 5)})

    def test_an_error_in_the_provider_shows_the_plain_sentence_and_never_the_exception_text(self):
        bench = Bench()
        bench.fake.errors["prepare"] = RuntimeError(CANARY)
        bench.board.run()
        bench.settle()
        view = bench.view()
        self.assertEqual(view["step"], "failed")
        self.assertEqual(view["failed"]["message"]["text"], T["job_failed"])
        self.assertNotIn(CANARY, json.dumps(view, ensure_ascii=False))
        self.assertEqual([item["key"] for item in view["failed"]["message"]["actions"]], ["edit"])

    def test_an_unreadable_answer_keeps_the_request_so_it_can_be_copied_again_or_shown_raw(self):
        bench = Bench()
        original = bench.editor()
        bench.to_failed()
        failed = bench.view()["failed"]
        self.assertEqual([item["key"] for item in failed["message"]["actions"]], ["recopy", "view", "edit"])
        self.assertEqual(failed["raw"], "")
        self.assertEqual(bench.board.act("view")["status"], "view")
        self.assertEqual(bench.view()["failed"]["raw"], "못 읽는 답")
        self.assertEqual(bench.board.rounds_made(), 0, "못 읽은 답은 라운드를 세지 않는다")
        self.assertEqual(bench.board.act("recopy")["status"], "started")
        self.assertEqual(bench.board.step(), "copy")
        bench.settle()
        self.assertEqual(bench.effect()["status"], "copy")
        self.assertEqual(bench.editor(), original)

    def test_every_message_button_does_something_and_unknown_keys_do_nothing(self):
        bench = Bench()
        self.assertEqual(bench.board.act("저장"), {"status": "unavailable"})
        self.assertEqual(bench.board.act("settings"), {"status": "unavailable"}, "`설정으로` 는 그리지 않는다")
        for key in ("prompt", "shorten"):
            self.assertEqual(bench.board.act(key)["focus"], "ask")
        self.assertEqual(bench.board.act("shorten")["end"], True)
        for key in ("keep", "later"):
            self.assertEqual(bench.board.act(key)["status"], "closed")
        self.assertEqual(bench.board.act("paste")["focus"], "paste")
        self.assertEqual(bench.board.act("view"), {"status": "unavailable"})
        self.assertEqual(bench.board.act("place"), {"status": "unavailable"})

    def test_a_late_failure_after_leaving_is_dropped(self):
        bench = Bench()
        bench.fake.holds["prepare"] = threading.Event()
        bench.fake.errors["prepare"] = RuntimeError("늦은 실패")
        bench.board.run()
        bench.wait(lambda: bench.fake.count("prepare") == 1)
        bench.board.leave()
        bench.release()
        bench.settle()
        self.assertEqual(bench.board.step(), "ready")
        self.assertIsNone(bench.board.message)


def result_with(*parts, **kwargs):
    return lambda spec: {"reading": af.reading_of(*parts, **kwargs)}


class RoundsTest(unittest.TestCase):
    def test_rounds_count_readable_results_and_the_label_changes_after_the_first(self):
        bench = Bench()
        self.assertEqual(bench.view()["button"]["text"], "보완하기")
        for round_number in range(1, 5):
            bench.to_result()
            self.assertEqual(bench.board.rounds_made(), round_number)
            if round_number < 4:
                self.assertEqual(bench.board.more()["status"], "ready")
                view = bench.view()
                self.assertEqual(view["button"]["text"], "추가 보완")
                self.assertTrue(view["button"]["enabled"])
        self.assertTrue(bench.board.rounds_exhausted())
        self.assertEqual(bench.board.more(), {"status": "unavailable"}, "마지막 라운드 뒤에는 추가 보완이 없다")
        self.assertFalse(bench.view()["result"]["extra"]["enabled"])
        self.assertEqual(bench.view()["result"]["extra"]["why"], bench.fake.sentences["rounds_exhausted"]["text"])
        self.assertEqual(bench.board.undo()["status"], "discarded")
        view = bench.view()
        self.assertFalse(view["button"]["enabled"])
        self.assertEqual(view["button"]["why"], bench.fake.sentences["rounds_exhausted"]["text"])
        self.assertEqual(view["limit_message"]["code"], "rounds_exhausted")
        self.assertEqual(bench.board.run()["status"], "blocked")

    def test_failures_and_cancels_do_not_count_as_rounds(self):
        bench = Bench()
        bench.to_failed()
        bench.board.close_failed()
        bench.to_working()
        bench.board.cancel()
        bench.release()
        bench.settle()
        bench.fake.holds.clear()
        self.assertEqual(bench.board.rounds_made(), 0)
        self.assertEqual(bench.view()["button"]["text"], "보완하기")
        bench.fake.script.pop("read", None)
        bench.to_result()
        self.assertEqual(bench.board.rounds_made(), 1)

    def test_more_confirms_the_selection_into_the_next_request_text_but_not_the_editor(self):
        bench = Bench()
        original = bench.editor()
        bench.to_result()
        self.assertEqual(bench.board.more()["status"], "ready")
        self.assertEqual(bench.editor(), original, "추가 보완은 편집기를 바꾸지 않는다")
        self.assertIn(ADDED, bench.board.session.candidate[1])
        bench.board.run()
        bench.settle()
        self.assertIn(ADDED, bench.fake.last("prepare").spec["snapshot"]["body"], "다음 요청서는 확정한 글에서 만든다")
        self.assertEqual(bench.fake.last("prepare").spec["round"], 2)

    def test_blocked_reason_codes_follow_into_the_next_request(self):
        bench = Bench()
        bench.fake.script["read"] = result_with((af.make_piece(1), af.make_item(1)), block_codes=("health_claim",))
        bench.to_result()
        bench.board.more()
        bench.board.run()
        bench.settle()
        self.assertEqual(bench.fake.last("prepare").spec["blocked"], ("health_claim",))


class StaleTest(unittest.TestCase):
    def test_apply_after_the_editor_changed_does_nothing_and_drops_the_result(self):
        bench = Bench()
        bench.to_result()
        bench.drafts.body += "그 사이 친 글\n"
        changed = bench.editor()
        self.assertEqual(bench.board.use_result()["status"], "stale")
        self.assertEqual(bench.editor(), changed)
        self.assertEqual(bench.calls("check_merged"), [])
        self.assertEqual(bench.board.step(), "ready")
        self.assertEqual(bench.view()["notice"]["text"], T["assist_stale"])
        self.assertIsNone(bench.board.reading)
        bench.board.run()
        bench.settle()
        self.assertEqual(bench.board.step(), "copy", "낡음 뒤 다시 누르면 편집기 글에서 새로 시작한다")
        self.assertEqual(bench.fake.last("prepare").spec["snapshot"]["body"], changed[1])

    def test_a_change_during_the_final_check_also_drops_the_apply(self):
        bench = Bench()
        bench.to_result()
        bench.fake.holds["check_merged"] = threading.Event()
        self.assertEqual(bench.board.use_result()["status"], "started")
        bench.wait(lambda: bench.fake.count("check_merged") == 1)
        bench.drafts.body += "확인 중에 친 글\n"
        changed = bench.editor()
        bench.release()
        bench.settle()
        self.assertEqual(bench.editor(), changed, "확인하는 사이 글이 바뀌면 쓰지 않는다")
        self.assertEqual(bench.effect()["status"], "stale")
        self.assertEqual(bench.board.step(), "ready")
        self.assertFalse(bench.board.has_snapshot())

    def test_a_change_between_rounds_restarts_from_the_editor_text(self):
        bench = Bench()
        bench.to_result()
        bench.board.more()
        bench.drafts.body += "라운드 사이에 친 글\n"
        self.assertEqual(bench.board.run()["status"], "stale")
        self.assertEqual(bench.view()["notice"]["text"], T["assist_stale"])
        self.assertEqual(bench.board.session.candidate, bench.editor())
        self.assertEqual(bench.board.run()["status"], "started")

    def test_a_blocked_final_check_applies_nothing_and_shows_the_message(self):
        bench = Bench()
        bench.to_result()
        original = bench.editor()
        bench.fake.script["check_merged"] = lambda spec: {"ok": False, "message": message_vm("merge_blocked", "edit", "undo")}
        bench.board.use_result()
        bench.settle()
        self.assertEqual(bench.editor(), original)
        self.assertEqual(bench.board.step(), "result")
        self.assertEqual(bench.view()["result"]["message"]["code"], "merge_blocked")
        self.assertFalse(bench.board.has_snapshot())


class UndoModelTest(unittest.TestCase):
    def test_the_first_snapshot_is_kept_by_a_second_apply(self):
        bench = Bench()
        original = bench.editor()
        bench.to_applied()
        first_applied = bench.editor()
        self.assertNotEqual(first_applied, original)
        bench.fake.script["read"] = result_with((af.make_piece(1, am.PIECE_LENGTH, "둘째 소제목", ("두 번째 라운드가 더한 문단입니다.",)), af.make_item(1)))
        bench.to_result()
        bench.board.use_result()
        bench.settle()
        self.assertIn("두 번째 라운드가 더한 문단입니다.", bench.drafts.body)
        self.assertEqual(bench.board.undo()["status"], "undone")
        self.assertEqual(bench.editor(), original, "되돌리기는 첫 적용 직전 글로 간다")

    def test_a_hand_edit_after_apply_asks_before_undo(self):
        bench = Bench()
        original = bench.editor()
        bench.to_applied()
        bench.drafts.body += "적용 뒤 손으로 고친 글\n"
        edited = bench.editor()
        asked = bench.board.undo()
        self.assertEqual(asked["status"], "confirm")
        dialog = asked["dialog"]
        self.assertEqual((dialog["title"], dialog["body"]), (T["assist_undo_confirm_title"], T["assist_undo_confirm_body"]))
        self.assertEqual([item["key"] for item in dialog["choices"]], ["undo", "stay"])
        self.assertEqual(dialog["first"], "stay")
        self.assertEqual(bench.editor(), edited, "확인 전에는 글을 안 바꾼다")
        self.assertEqual(bench.board.undo(True)["status"], "undone")
        self.assertEqual(bench.editor(), original)

    def test_saving_ends_the_undo_but_the_badge_stays(self):
        bench = Bench()
        self.assertIsNone(bench.board.save_dialog())
        bench.to_applied()
        dialog = bench.board.save_dialog()
        self.assertEqual(dialog["body"], bench.fake.sentences["save_confirm"]["text"], "본문은 SAVE_CONFIRM 글자 그대로")
        self.assertEqual([item["key"] for item in dialog["choices"]], ["save", "stay"])
        self.assertEqual((dialog["choices"][0]["text"], dialog["choices"][1]["text"]), ("저장", "계속 쓰기"))
        self.assertEqual(bench.board.saved()["status"], "saved")
        self.assertFalse(bench.board.has_snapshot())
        self.assertIsNone(bench.board.save_dialog())
        view = bench.view()
        self.assertIsNone(view["undo"])
        self.assertEqual(view["badge"]["count"], 1, "`AI 반영함` 칩은 세션이 끝날 때까지 남는다")
        self.assertEqual(bench.board.undo(), {"status": "unavailable"})
        self.assertEqual(bench.board.session.expected, bench.editor())

    def test_leave_dialogs_get_the_save_sentence_only_while_there_is_something_to_undo(self):
        bench = Bench()
        dialog = {"title": "나갈까요?", "body": "고친 내용이 있어요.", "ok": "나가기"}
        self.assertIs(bench.board.annotate_leave(dialog), dialog)
        self.assertIsNone(bench.board.annotate_leave(None))
        bench.to_applied()
        annotated = bench.board.annotate_leave(dialog)
        self.assertEqual(annotated["body"], "고친 내용이 있어요. " + bench.fake.sentences["save_confirm"]["text"])
        self.assertEqual({key: value for key, value in annotated.items() if key != "body"}, {key: value for key, value in dialog.items() if key != "body"})
        self.assertEqual(dialog["body"], "고친 내용이 있어요.", "받은 글은 바꾸지 않는다")

    def test_undo_in_the_result_step_only_discards_the_result(self):
        bench = Bench()
        original = bench.editor()
        bench.to_result()
        self.assertEqual(bench.board.undo()["status"], "discarded")
        self.assertEqual(bench.editor(), original)
        self.assertEqual(bench.board.step(), "ready")
        self.assertIsNone(bench.board.reading)


class GuardDrafts(StubDrafts):
    """초안 컨트롤러의 확인창 물음만 닮은 대역 — 글이 처음과 다르면 확인창의 글(`leave_dialog`)을 돌려준다(없으면 None)."""

    def leave_dialog(self, kind="leave"):
        if self.body == BODY:
            return None
        return {"title": "나갈까요?" if kind == "leave" else "닫을까요?", "body": "고친 내용이 있어요." if kind == "leave" else "고친 내용이 있는데 닫을까요?", "ok": "확인", "cancel": "취소"}


class GuardTest(unittest.TestCase):
    """화면 이동(`leave_guard`)·앱 닫기(`close_guard`)·같은 메뉴 다시 누르기(`root_guard`)의 확인창 본문 끝에 `SAVE_CONFIRM` 문장이 덧붙는 곳 — 되돌릴 AI 반영이 있을 때만이고 단추·흐름은 그대로다(AI-1c WIP 6)."""

    def state_of(self, bench):
        state = app_state.AppState(assist=bench.fake)
        state.assist, state.drafts, state.page = bench.board, bench.drafts, "drafts"                  # 같은 보드·같은 초안 대역을 앱 상태에 꽂는다(문 지킴이 셋이 읽는 것은 이 셋뿐이다)
        return state

    def asked(self, state):
        return {"leave": state.leave_guard("home"), "close": state.close_guard(), "root": state.root_guard("drafts")}

    def test_the_three_questions_end_with_the_save_sentence_only_while_there_is_something_to_undo(self):
        bench = Bench(drafts=GuardDrafts)
        state = self.state_of(bench)
        sentence = bench.fake.sentences["save_confirm"]["text"]
        bench.drafts.body = BODY + "손으로 고친 문단\n"
        plain = self.asked(state)
        for name, dialog in plain.items():
            self.assertIsNotNone(dialog, name)
            self.assertNotIn(sentence, dialog["body"], f"{name}: AI 를 반영한 적이 없으면 문장은 없다")
        bench.to_applied()
        annotated = self.asked(state)
        for name, dialog in annotated.items():
            self.assertTrue(dialog["body"].endswith(" " + sentence), f"{name}: {dialog['body']}")
            self.assertTrue(dialog["body"].startswith(plain[name]["body"]), f"{name}: 원래 물음이 앞에 그대로 있다")
            self.assertEqual({key: value for key, value in dialog.items() if key != "body"}, {key: value for key, value in plain[name].items() if key != "body"}, f"{name}: 단추·제목·흐름은 그대로다")
        self.assertEqual(bench.board.undo(True)["status"], "undone")
        bench.drafts.body = BODY + "손으로 고친 문단\n"
        self.assertEqual(self.asked(state), plain, "되돌린 뒤에는 처음과 같은 물음이다")

    def test_no_question_stays_no_question_and_other_menus_are_not_touched(self):
        bench = Bench(drafts=GuardDrafts)
        state = self.state_of(bench)
        bench.to_applied()
        bench.drafts.body = BODY                                                      # 글이 처음과 같아져 확인창이 없다
        self.assertEqual(self.asked(state), {"leave": None, "close": None, "root": None})
        bench.drafts.body = BODY + "손으로 고친 문단\n"
        self.assertIsNone(state.leave_guard("drafts"), "같은 메뉴로는 이동이 아니다")
        self.assertIsNone(state.root_guard("topics"), "다른 메뉴를 다시 누른 것이 아니다")
        state.page = "home"
        self.assertIsNone(state.leave_guard("topics"), "초안 작성 화면이 아니면 초안 물음을 하지 않는다")


class IdentityAndLockTest(unittest.TestCase):
    def test_a_new_draft_drops_the_session_but_keeps_the_settings(self):
        bench = Bench(mode="intro", ask="도입부 위주로")
        bench.to_applied()
        self.assertTrue(bench.board.session.undo is not None)
        bench.drafts.regenerate()
        self.assertTrue(bench.board.sync())
        self.assertIsNone(bench.board.session)
        view = bench.view()
        self.assertEqual(view["step"], "ready")
        self.assertIsNone(view["badge"])
        self.assertIsNone(view["undo"])
        self.assertEqual((bench.board.prefs["mode"], bench.board.prefs["ask"], bench.board.prefs["on"]), ("intro", "도입부 위주로", True))
        self.assertEqual(bench.board.rounds_made(), 0)

    def test_every_action_after_the_draft_changed_finds_the_session_gone(self):
        bench = Bench()
        bench.to_result()
        bench.drafts.regenerate()
        board = bench.board
        for outcome in (board.pick(1, True), board.pick_title(1, 0), board.more(), board.undo(), board.use_result(), board.read_answer("답"), board.copy_request(), board.cancel(), board.act("view")):
            self.assertEqual(outcome, {"status": "unavailable"})
        self.assertIsNone(board.session)
        self.assertEqual(board.step(), "ready")
        applied = Bench()
        applied.to_applied()
        applied.drafts.regenerate()
        self.assertFalse(applied.board.has_snapshot(), "새 초안이면 옛 글로 되돌릴 일도 없다")
        self.assertIsNone(applied.board.save_dialog())
        dialog = {"body": "글"}
        self.assertIs(applied.board.annotate_leave(dialog), dialog)
        self.assertEqual(applied.board.saved(), {"status": "none"})
        self.assertIsNone(applied.view()["undo"])

    def test_a_result_that_arrives_after_the_draft_changed_is_dropped(self):
        bench = Bench()
        bench.to_working()
        bench.drafts.regenerate()
        bench.release()
        bench.settle()
        self.assertEqual(bench.board.step(), "ready")
        self.assertIsNone(bench.board.request)
        self.assertIsNone(bench.board.session)

    def test_while_the_draft_is_being_made_again_the_editor_is_locked_and_nothing_is_applied(self):
        bench = Bench()
        bench.drafts.busy = True
        self.assertTrue(bench.view()["locked"])
        self.assertEqual(bench.board.run()["status"], "locked")
        bench.drafts.busy = False
        bench.to_result()
        bench.drafts.busy = True
        before = bench.editor()
        self.assertEqual(bench.board.use_result()["status"], "locked")
        self.assertEqual(bench.view()["result"]["message"]["text"], T["assist_locked"])
        self.assertEqual(bench.editor(), before)
        self.assertEqual(bench.calls("check_merged"), [])
        bench.drafts.busy = False
        self.assertEqual(bench.board.use_result()["status"], "started")
        bench.settle()
        self.assertEqual(bench.board.step(), "applied")

    def test_a_lock_that_starts_during_the_final_check_blocks_the_write(self):
        bench = Bench()
        bench.to_result()
        bench.fake.holds["check_merged"] = threading.Event()
        bench.board.use_result()
        bench.wait(lambda: bench.fake.count("check_merged") == 1)
        bench.drafts.busy = True
        before = bench.editor()
        bench.release()
        bench.settle()
        self.assertEqual(bench.editor(), before)
        self.assertEqual(bench.effect()["status"], "locked")
        self.assertFalse(bench.board.has_snapshot())


class UncheckTest(unittest.TestCase):
    WORLDS = {"copy": ("off", "ready", "working", "copy", "failed", "result", "applied"), "direct": ("off", "ready", "working", "failed", "result", "applied")}

    def test_uncheck_from_every_step_in_both_worlds(self):
        for world, states in self.WORLDS.items():
            for state in states:
                with self.subTest(world=world, state=state):
                    bench = make_state(world, state)
                    board = bench.board
                    text = bench.editor()
                    mode, ask = board.prefs["mode"], board.prefs["ask"]
                    had_undo = board.has_snapshot()
                    calls_before = bench.fake.names()
                    board.set_on(False)
                    self.assertEqual(board.step(), "off")
                    self.assertEqual(bench.editor(), text, "해제는 글을 한 글자도 안 바꾼다")
                    self.assertEqual((board.prefs["mode"], board.prefs["ask"]), (mode, ask), "해제는 방식·프롬프트 값을 지우지 않는다")
                    bench.release()
                    bench.settle()
                    self.assertEqual(bench.editor(), text)
                    self.assertEqual(bench.fake.names()[len(calls_before):], [] if state == "off" else ["save_prefs"], "해제 뒤에는 저장 말고 공급자를 부르지 않는다")
                    self.assertEqual(board.step(), "off", "늦게 온 결과가 단계를 되살리지 못한다")
                    self.assertIsNone(board.request)
                    self.assertIsNone(board.reading)
                    view = bench.view()
                    self.assertEqual(view["undo"] is not None, had_undo)
                    self.assertEqual(view["badge"] is not None, state == "applied")
                    for key in ("working", "copy", "failed", "result", "ask", "mode", "button"):
                        self.assertNotIn(key, view, "꺼진 보드는 점검표 카드와 체크 줄뿐이다")
                    board.set_on(True)
                    self.assertEqual(board.step(), "applied" if state == "applied" else "ready")
                    self.assertEqual((board.prefs["mode"], board.prefs["ask"]), (mode, ask))

    def test_uncheck_keeps_undo_when_applied(self):
        bench = Bench()
        original = bench.editor()
        bench.to_applied()
        bench.board.set_on(False)
        self.assertTrue(bench.board.has_snapshot())
        view = bench.view()
        self.assertEqual((view["step"], view["undo"]["text"], view["badge"]["count"]), ("off", "되돌리기", 1))
        self.assertEqual(bench.board.undo()["status"], "undone", "꺼진 채로도 AI 반영 전으로 되돌릴 수 있다")
        self.assertEqual(bench.editor(), original)
        self.assertEqual(bench.board.step(), "off")

    def test_uncheck_drops_a_selection_that_more_confirmed_but_the_editor_never_got(self):
        """독립 검증 Q 의 변이 Q08(WIP 12) — `추가 보완` 은 고른 제안을 다음 요청서의 바탕 글(`session.candidate`)에 확정하지만 편집기는 안 바꾼다. 체크를 끄면 그 확정은 버려져 바탕이 다시 편집기 글이 된다 —
        버리지 않으면 편집기에 넣은 적 없는 AI 글이 켠 뒤 첫 요청서의 바탕이 된다."""
        for world in ("copy", "direct"):
            with self.subTest(world=world):
                bench = Bench(available=(world == "direct"))
                original = bench.editor()
                bench.to_result()
                self.assertEqual(bench.board.more()["status"], "ready")
                self.assertIn(ADDED, bench.board.session.candidate[1], "(전제) 확정한 글에는 AI 문단이 들어 있다")
                self.assertEqual(bench.editor(), original, "(전제) 편집기에는 아직 없다")
                self.assertEqual(bench.board.set_on(False)["status"], "off")
                self.assertEqual(bench.board.session.candidate, original, "해제하면 확정하지 않은 선택은 버리고 바탕 글은 편집기 글로 돌아간다")
                self.assertEqual(bench.editor(), original, "해제는 글을 한 글자도 안 바꾼다")
                bench.settle()
                self.assertEqual(bench.board.set_on(True)["status"], "on")
                self.assertEqual(bench.board.run()["status"], "started")
                bench.settle()
                body = bench.fake.last("prepare").spec["snapshot"]["body"]
                self.assertEqual(body, original[1], "해제했다 켠 뒤의 요청서는 편집기 글에서 만든다")
                self.assertNotIn(ADDED, body)

    def test_uncheck_drops_late_result(self):
        for world in ("copy", "direct"):
            with self.subTest(world=world):
                bench = Bench(available=(world == "direct"))
                text = bench.editor()
                bench.to_working()
                bench.board.set_on(False)
                bench.release()
                bench.settle()
                self.assertEqual(bench.editor(), text)
                self.assertEqual(bench.board.rounds_made(), 0)
                self.assertIsNone(bench.board.reading)
                self.assertIsNone(bench.board.request)
                self.assertEqual(bench.board.phase, "ready")
                self.assertEqual(bench.calls("read", "recheck", "check_merged"), [])

    def test_uncheck_during_the_final_check_never_writes(self):
        bench = Bench()
        bench.to_result()
        text = bench.editor()
        bench.fake.holds["check_merged"] = threading.Event()
        bench.board.use_result()
        bench.wait(lambda: bench.fake.count("check_merged") == 1)
        bench.board.set_on(False)
        bench.release()
        bench.settle()
        self.assertEqual(bench.editor(), text)
        self.assertFalse(bench.board.has_snapshot())


class ViewTest(unittest.TestCase):
    def test_the_button_is_off_for_a_gray_mode_with_an_empty_prompt_and_on_with_a_prompt(self):
        bench = Bench(body=LONG_BODY, mode="length")
        view = bench.view()
        reason = T["quality_mode_none_length"]
        self.assertEqual(view["mode"]["reason"], reason)
        self.assertEqual((view["button"]["enabled"], view["button"]["why"]), (False, reason))
        self.assertEqual(bench.board.run()["status"], "blocked")
        bench.board.set_ask("그래도 부탁합니다")
        bench.settle()
        view = bench.view()
        self.assertTrue(view["button"]["enabled"], "프롬프트에 글이 있으면 회색 방식이어도 누를 수 있다")
        self.assertEqual(bench.board.run()["status"], "started")

    def test_the_card_is_one_folded_line_by_default_and_rows_appear_when_opened(self):
        bench = Bench()
        card = bench.view()["card"]
        self.assertEqual((card["state"], card["open"], card["rows"], card["title"], card["toggle"]), ("ready", False, [], T["assist_card_title"], T["assist_card_open"]))
        self.assertEqual(card["summary"], T["assist_summary_some"].format(count=1))
        bench.board.toggle_card()
        card = bench.view()["card"]
        self.assertTrue(card["open"])
        self.assertEqual([row["key"] for row in card["rows"]], ["length"])
        self.assertEqual(card["toggle"], T["assist_card_close"])
        enough = Bench(body=LONG_BODY).view()["card"]
        self.assertEqual(enough["summary"], T["assist_summary_none"])

    def test_typing_marks_the_card_stale_without_measuring_again(self):
        bench = Bench()
        count = bench.fake.count("assess")
        bench.board.text_changed()
        card = bench.view()["card"]
        self.assertEqual((card["state"], card["stale"]), ("stale", T["assist_check_stale"]))
        bench.settle()
        self.assertEqual(bench.fake.count("assess"), count, "칠 때는 다시 재지 않는다")
        self.assertEqual(bench.board.recheck()["status"], "started")
        bench.settle()
        self.assertEqual(bench.view()["card"]["state"], "ready")

    def test_typing_while_the_card_is_being_measured_leaves_it_stale_when_it_arrives(self):
        bench = Bench()
        bench.fake.holds["assess"] = threading.Event()
        self.assertEqual(bench.board.recheck()["status"], "started")
        bench.wait(lambda: bench.fake.count("assess") == 2)
        self.assertEqual(bench.view()["card"]["summary"], T["assist_checking"])
        bench.board.text_changed()
        bench.release()
        bench.settle()
        self.assertEqual(bench.view()["card"]["state"], "stale")

    def test_a_failed_card_says_so_and_a_second_recheck_while_measuring_waits_one(self):
        bench = Bench(opened=False)
        bench.fake.errors["assess"] = RuntimeError(CANARY)
        bench.open()
        card = bench.view()["card"]
        self.assertEqual((card["state"], card["summary"]), ("failed", T["assist_check_failed"]))
        self.assertNotIn(CANARY, json.dumps(bench.view(), ensure_ascii=False))
        bench.fake.errors.clear()
        bench.fake.holds["assess"] = threading.Event()
        bench.board.recheck()
        bench.wait(lambda: bench.fake.count("assess") == 2)
        self.assertEqual(bench.board.recheck()["status"], "busy")
        self.assertEqual(bench.board.recheck()["status"], "busy")
        bench.release()
        bench.settle()
        self.assertEqual(bench.fake.count("assess"), 3, "실행 1 + 대기 1")
        self.assertEqual(bench.view()["card"]["state"], "ready")

    def test_every_step_is_a_plain_json_value(self):
        for world, states in UncheckTest.WORLDS.items():
            for state in states:
                with self.subTest(world=world, state=state):
                    bench = make_state(world, state)
                    view = bench.view()
                    self.assertEqual(view["step"], state if state != "applied" else "applied")
                    bench.release()
                    bench.settle()

    def test_the_check_hint_and_wording_come_from_the_text_table(self):
        view = Bench().view()
        self.assertEqual(view["check_hint"], T["assist_check_hint"])
        self.assertEqual((view["mode"]["label"], view["ask"]["label"], view["ask"]["hint"], view["ask"]["warn"]), (T["assist_mode_label"], T["assist_ask_label"], T["assist_ask_hint"], T["assist_ask_warn"]))

    def test_the_mode_hint_is_in_the_card_whenever_the_mode_dropdown_is(self):
        """필수 9 — 드롭다운 옆 힌트(`고른 방식은 보완하기를 누를 때만 쓰여요.`)는 드롭다운이 보이는 모든 단계·두 세계에서 같은 값 안에 있다(힌트 없이 드롭다운만 있으면 '자동' 이 곧 호출처럼 읽힌다 — K-5). 꺼진 보드에는 드롭다운도 힌트도 없다."""
        for world, states in UncheckTest.WORLDS.items():
            for state in states:
                with self.subTest(world=world, state=state):
                    bench = make_state(world, state)
                    view = bench.view()
                    if state == "off":
                        self.assertNotIn("mode", view)
                    else:
                        self.assertTrue(view["mode"]["items"], "드롭다운이 있다")
                        self.assertEqual(view["mode"]["hint"], T["assist_mode_hint"])
                    bench.release()
                    bench.settle()


def two_part_reading():
    return af.reading_of((af.make_piece(1, am.PIECE_LENGTH, "첫째 소제목", ("첫째 보완 문단입니다.",)), af.make_item(1, "분량 채우기")),
                         (af.make_piece(2, am.PIECE_LENGTH, "둘째 소제목", ("둘째 보완 문단입니다.",)), af.make_item(2, "분량 채우기", verdict="review", reasons=("확인이 필요한 말",))))


class ResultTest(unittest.TestCase):
    def test_pass_is_checked_review_is_unchecked_and_blocked_cannot_be_picked(self):
        bench = Bench()
        blocked = (af.make_piece(3, am.PIECE_LENGTH, "첫째 소제목", ("막힌 문단입니다.",)), af.make_item(3, verdict="block", selectable=False, blocked_text="이유 글"))
        truncated = (af.make_piece(4, am.PIECE_LENGTH, "첫째 소제목", ("잘린 문단입니다.",)), af.make_item(4, selectable=False))
        marked = (af.make_piece(5, am.PIECE_LENGTH, "첫째 소제목", ("링크 [글](http://x.example) 문단입니다.",), problems=(am.PROBLEM_MARKUP,)), af.make_item(5))
        secret = (af.make_piece(6, am.PIECE_LENGTH, "첫째 소제목", ("비밀 문단입니다.",), problems=(am.PROBLEM_SECRET,)), af.make_item(6))
        nowhere = (af.make_piece(7, am.PIECE_LENGTH, "없는 소제목", ("자리 없는 문단입니다.",)), af.make_item(7))
        bench.fake.script["read"] = lambda spec: {"reading": af.reading_of(*two_part_reading_parts(), blocked, truncated, marked, secret, nowhere)}
        bench.to_result()
        items = {item["number"]: item for item in bench.view()["result"]["items"]}
        self.assertEqual([(number, items[number]["selectable"], items[number]["checked"]) for number in sorted(items)],
                         [(1, True, True), (2, True, False), (3, False, False), (4, False, False), (5, False, False), (6, False, False), (7, False, False)])
        self.assertEqual(items[3]["blocked"], "이유 글")
        self.assertEqual(items[5]["blocked"], T["assist_block_markup"])
        self.assertEqual(items[6]["blocked"], T["assist_block_secret"])
        self.assertEqual(items[7]["blocked"], T["assist_merge_nowhere"])
        for number in (3, 4, 5, 6, 7):
            self.assertEqual(bench.board.pick(number, True), {"status": "unavailable"})
        self.assertEqual(bench.board.picks, {1})

    def test_picking_recomputes_the_merged_text_and_the_comparison_and_the_summary(self):
        bench = Bench()
        bench.fake.script["read"] = lambda spec: {"reading": two_part_reading()}
        bench.to_result()
        self.assertEqual(bench.board.merged.applied, (1,))
        self.assertEqual(bench.board.pick(2, True)["status"], "picked")
        self.assertEqual(bench.board.merged.applied, (1, 2))
        right = [row["text"] for row in bench.view()["result"]["right"]]
        self.assertIn("첫째 보완 문단입니다.", right)
        self.assertIn("둘째 보완 문단입니다.", right)
        self.assertEqual(bench.board.pick(1, False)["status"], "unpicked")
        self.assertEqual(bench.board.merged.applied, (2,))
        self.assertNotIn("첫째 보완 문단입니다.", [row["text"] for row in bench.view()["result"]["right"]])
        bench.board.pick(2, False)
        self.assertFalse(bench.board.can_use())
        self.assertEqual(bench.board.use_result(), {"status": "unavailable"})
        self.assertFalse(bench.view()["result"]["use"]["enabled"])
        self.assertEqual(bench.view()["result"]["use"]["why"], T["assist_use_none"])
        self.assertFalse(bench.view()["result"]["changed"])
        self.assertIsNone(bench.board.summary)
        bench.settle()

    def test_the_applied_text_contains_only_the_picked_pieces(self):
        bench = Bench()
        bench.fake.script["read"] = lambda spec: {"reading": two_part_reading()}
        bench.to_result()
        bench.board.pick(2, True)
        bench.board.pick(1, False)
        bench.board.use_result()
        bench.settle()
        self.assertIn("둘째 보완 문단입니다.", bench.drafts.body)
        self.assertNotIn("첫째 보완 문단입니다.", bench.drafts.body)
        self.assertEqual(bench.fake.last("check_merged").spec["snapshot"]["body"], bench.drafts.body, "점검한 글과 쓴 글이 같다")

    def test_the_summary_is_asked_for_the_latest_selection_only(self):
        bench = Bench()
        bench.fake.script["read"] = lambda spec: {"reading": two_part_reading()}
        bench.fake.holds["summarize"] = threading.Event()
        bench.to_copy()
        bench.board.read_answer("답")
        bench.wait(lambda: bench.board.step() == "result" and bench.fake.count("summarize") == 1)
        self.assertEqual(bench.board.summary, {"state": "working"})
        bench.board.pick(2, True)
        bench.board.pick(2, False)
        bench.board.pick(2, True)
        self.assertEqual(bench.fake.count("summarize"), 1, "도는 동안은 대기 하나로 합친다")
        bench.release()
        bench.settle()
        self.assertEqual(bench.fake.count("summarize"), 2)
        self.assertEqual(bench.fake.last("summarize").spec["after"][1], bench.board.merged.body)
        self.assertEqual(bench.board.summary["state"], "ready")

    def test_a_failed_summary_says_unknown_and_never_blocks_the_apply(self):
        bench = Bench()
        bench.fake.errors["summarize"] = RuntimeError(CANARY)
        bench.to_result()
        self.assertEqual(bench.board.summary, {"state": "unknown"})
        self.assertTrue(bench.board.can_use())
        self.assertNotIn(CANARY, json.dumps(bench.view(), ensure_ascii=False))

    def test_a_title_proposal_is_picked_by_choosing_one_candidate(self):
        bench = Bench()
        titles = ("첫째 제목 후보", "둘째 제목 후보", "셋째 제목 후보")
        bench.fake.script["read"] = lambda spec: {"reading": af.reading_of((af.make_piece(1, am.PIECE_TITLE, titles=titles), af.make_item(1, "제목 후보", titles=titles)))}
        bench.to_result()
        self.assertFalse(bench.board.can_use(), "제목은 후보를 고른 뒤에야 쓸 수 있다")
        self.assertEqual(bench.board.pick_title(1, 3), {"status": "unavailable"})
        self.assertEqual(bench.board.pick_title(1, 1)["status"], "picked")
        self.assertEqual(bench.board.merged.title, "둘째 제목 후보")
        bench.board.use_result()
        bench.settle()
        self.assertEqual(bench.drafts.title, "둘째 제목 후보")
        self.assertEqual(bench.drafts.body, BODY, "제목만 골랐으면 본문은 그대로")

    def test_the_original_text_card_folds_and_unfolds(self):
        bench = Bench()
        bench.to_result()
        self.assertEqual(bench.view()["result"]["original"], {"open": False, "label": T["assist_original_open"]})
        bench.board.toggle_original()
        self.assertEqual(bench.view()["result"]["original"], {"open": True, "label": T["assist_original_close"]})

    def test_a_reading_without_pieces_or_a_message_is_a_plain_failure(self):
        bench = Bench()
        bench.fake.script["read"] = lambda spec: {"reading": {"kind": "naver", "pieces": (), "items": []}}
        bench.to_copy()
        bench.board.read_answer("답")
        bench.settle()
        self.assertEqual(bench.board.step(), "failed")
        self.assertEqual(bench.view()["failed"]["message"]["text"], T["job_failed"])
        self.assertEqual(bench.board.rounds_made(), 0)


def two_part_reading_parts():
    reading = two_part_reading()
    return list(zip(reading["pieces"], reading["items"]))


class ReprAndSecretTest(unittest.TestCase):
    def test_no_text_shows_in_any_repr_or_in_the_failure_view(self):
        bench = Bench(body=BODY + f"{CANARY} 문단입니다.\n", ask=f"{CANARY} 부탁")
        bench.board.set_ask(f"{CANARY} 부탁")
        bench.settle()
        bench.to_copy()
        bench.board.read_answer(f"답 {CANARY}")
        bench.settle()
        for _, thing in (("board", bench.board), ("session", bench.board.session), ("fake", bench.fake)) + tuple((call.name, call) for call in bench.fake.calls):
            self.assertNotIn(CANARY, repr(thing))
            self.assertNotIn(CANARY, str(thing))
        self.assertNotIn(CANARY, repr(bench.board.request))
        for piece in bench.board.pieces.values():
            self.assertNotIn(CANARY, repr(piece))
        self.assertNotIn(CANARY, repr(bench.board.merged))
        self.assertNotIn(CANARY, repr(bench.board.diff))
        bench.board.pick(1, True)
        bench.settle()
        bench.board.use_result()
        bench.settle()
        self.assertNotIn(CANARY, repr(bench.board))

    def test_a_failure_in_any_call_shows_only_the_fixed_sentence_never_the_prompt(self):
        """변이 점검이 찾은 틈(M23) — 오류·거절 문장은 정해진 글이다: 프롬프트(와 오류 글)가 문장에 섞이지 않는다. 호출마다 오류를 일으켜 그 단계의 문장 칸만 훑는다(프롬프트 칸의 글은 화면에 있어야 하므로 화면 값 전체가 아니라 문장 칸만 본다)."""
        mark = "프롬프트표지-3K8Q"
        cases = (("copy", "prepare", "failed"), ("direct", "prepare", "failed"), ("direct", "ask", "failed"), ("copy", "read", "failed"), ("copy", "recheck", "copy"),
                 ("copy", "check_merged", "result"), ("direct", "check_merged", "result"))
        for world, call, step in cases:
            with self.subTest(world=world, call=call):
                bench = Bench(available=(world == "direct"), ask=f"{mark} 이렇게 써 주세요")
                if call == "check_merged":
                    bench.to_result()
                elif call in ("read", "recheck"):
                    bench.to_copy()
                bench.fake.errors[call] = RuntimeError(CANARY)
                if call == "read":
                    bench.board.read_answer("붙인 답")
                elif call == "recheck":
                    bench.board.copy_request()
                elif call == "check_merged":
                    bench.board.use_result()
                else:
                    bench.board.run()
                bench.settle()
                view = bench.view()
                self.assertEqual(view["step"], step)
                shown = json.dumps(view[step]["message"], ensure_ascii=False)
                self.assertEqual(view[step]["message"]["text"], T["job_failed"], "정해진 문장 하나")
                self.assertNotIn(mark, shown)
                self.assertNotIn(CANARY, shown)
                self.assertEqual(view["ask"]["text"], f"{mark} 이렇게 써 주세요", "프롬프트 칸의 글은 그대로다 — 문장에만 없다")


class SourceRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (CORE / "assist_view.py").read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.source)

    def start_sites(self):
        """`self._start("<작업 이름>", …)` 호출 → {작업 이름: [그것을 담은 메서드 이름]}."""
        found = {}
        for cls in (node for node in self.tree.body if isinstance(node, ast.ClassDef)):
            for method in (node for node in cls.body if isinstance(node, ast.FunctionDef)):
                for call in ast.walk(method):
                    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "_start" and call.args and isinstance(call.args[0], ast.Constant):
                        found.setdefault(call.args[0].value, []).append(f"{cls.name}.{method.name}")
        return found

    def test_jobs_start_only_where_the_design_says(self):
        self.assertEqual(self.start_sites(), {
            "prefs_load": ["AssistBoard._prefs_load"], "prefs_save": ["AssistBoard._flush_prefs"], "ask_sync": ["AssistBoard._sync_ask"], "assess": ["AssistBoard.start_assess"],
            "prepare": ["AssistBoard.run"], "ask": ["AssistBoard._done_prepare"], "read": ["AssistBoard.read_answer"], "recheck": ["AssistBoard.copy_request"],
            "check": ["AssistBoard.use_result"], "summary": ["AssistBoard._start_summary"]})

    def callers(self, name):
        found = set()
        for cls in (node for node in self.tree.body if isinstance(node, ast.ClassDef)):
            for method in (node for node in cls.body if isinstance(node, ast.FunctionDef)):
                for call in ast.walk(method):
                    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == name and isinstance(call.func.value, ast.Name) and call.func.value.id == "self":
                        found.add(method.name)
        return found

    def test_only_the_buttons_can_reach_the_request_start(self):
        self.assertEqual(self.callers("run"), {"act"}, "`run` 은 메시지 단추(다시 누르기·다시 부탁)와 셸 단추만 부른다")
        self.assertEqual(self.callers("copy_request"), {"act"})
        self.assertEqual(self.callers("read_answer"), set())
        self.assertEqual(self.callers("use_result"), set())
        self.assertEqual(self.callers("start_assess"), {"host_shown", "recheck", "_after", "_done_check", "undo"})
        self.assertEqual(self.callers("_assist_before_call"), {"_done_prepare"})

    def test_the_board_imports_only_pure_core_modules_and_no_timers_or_screen_tools(self):
        imports = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom):
                imports.add(("." * node.level) + (node.module or "") + ":" + ",".join(sorted(alias.name for alias in node.names)))
            elif isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
        self.assertEqual(imports, {"__future__:annotations", ".:assist_merge", ".assist_text:display_names", ".text:T"})
        for word in ("NET_AI_ASSIST", "ai_assist", "QTimer", "print(", "logging", "setHtml", "QTextBrowser", "check_ai_reply", "reply_gate", "threading", "time.", "go(", "PySide6", "linkActivated", "QDesktopServices"):
            self.assertNotIn(word, self.source, word)

    def test_the_fake_provider_stays_free_of_connections_and_files(self):
        source = (CORE / "assist_fake.py").read_text(encoding="utf-8")
        for word in ("socket", "urllib", "subprocess", "open(", "os.", "NET_AI_ASSIST", "ai_assist", "print(", "logging", "assist.", "service."):
            self.assertNotIn(word, source, word)


class ThreadTest(unittest.TestCase):
    def test_the_provider_is_only_called_on_job_threads(self):
        bench = Bench()
        bench.board.set_mode("title")
        bench.board.set_ask("부탁")
        bench.settle()
        bench.to_copy()
        bench.board.copy_request()
        bench.settle()
        bench.board.read_answer("답")
        bench.settle()
        bench.board.use_result()
        bench.settle()
        names = set(bench.fake.names())
        self.assertTrue({"load_prefs", "save_prefs", "sync_ask", "assess", "prepare", "recheck", "read", "check_merged", "summarize"} <= names, names)
        for call in bench.fake.calls:
            with self.subTest(call=call.name):
                self.assertIsNot(call.thread, threading.main_thread(), "화면 스레드에서 공급자를 불렀다")
                self.assertTrue(call.thread.name.startswith("job-"), call.thread.name)
                self.assertTrue(call.thread.daemon)

    def test_every_provider_call_of_the_board_hands_the_job_a_progress_and_a_cancel_check(self):
        bench = Bench()
        seen = []
        original = bench.fake.assess

        def spy(spec, progress, cancelled):
            seen.append((callable(progress), callable(cancelled)))
            return original(spec, progress, cancelled)

        bench.fake.assess = spy
        bench.board.recheck()
        bench.settle()
        self.assertEqual(seen, [(True, True)])


class SelfCheckTest(unittest.TestCase):
    """이 시험 자신이 빈 시험이 아니다 — 도구가 일을 한다."""

    def test_the_bench_runs_jobs_for_real_and_the_hold_tool_really_holds(self):
        bench = Bench()
        bench.fake.holds["prepare"] = threading.Event()
        bench.board.run()
        bench.wait(lambda: bench.fake.count("prepare") == 1)
        self.assertTrue(bench.runner.running(av.RUN_KEY))
        self.assertEqual(bench.board.step(), "working")
        bench.release()
        bench.settle()
        self.assertEqual(bench.board.step(), "copy")

    def test_the_constants_match_what_the_board_shows(self):
        self.assertEqual(av.ACTION_KEYS, tuple(af.ACTIONS))
        self.assertEqual(len(av.ACTION_KEYS), 18)
        self.assertEqual(av.SHOWN_ACTIONS, tuple(key for key in av.ACTION_KEYS if key != "settings"))
        self.assertEqual(av.STEPS, ("off", "ready", "working", "copy", "failed", "result", "applied"))
        self.assertEqual(set(af.SENTENCES), {av.S_NO_CONNECTION, av.S_NOTHING, av.S_EMPTY_PASTE, av.S_CANCELLED, av.S_ROUNDS, av.S_SAVE_CONFIRM})
        for code, item in af.SENTENCES.items():
            self.assertTrue(set(item["actions"]) <= set(af.ACTIONS), code)


if __name__ == "__main__":
    unittest.main()
