"""AI 글쓰기 길 — 운영자 경로 재현 시험(R2: 켠 세계의 직접 길) — AI-1c WIP 7.

진짜 `assist/`·`content/quality.py`·`service/` 와 임시 데이터 폴더·네이버 프로필·엔진 후보로 도는 **창 없는** 시험이다(PySide6 없이 — CI 와 같은 조건). 보드(`AssistBoard`)와 진짜 어댑터(`ServiceAssistProvider`)를
진짜 작업 스레드(`JobRunner`)로 잇고, 공급자만 시험용 `FakeAssistant`(접속 0)다. 작업 결과를 화면 스레드에 넘기는 일은 시험 스레드가 한다(`Pump`). 네트워크·실제 시계·키 보관소는 쓰지 않는다. 모든 글은 지어낸 예시다.

지키는 것(지시서 §4-3 R2):
  1) `보완하기` 한 번 = 공급자 호출 한 번이다 — 어떤 실패도 스스로 다시 부르지 않는다(재시도 0). 다시 부르는 것은 사용자가 `다시 누르기`·`다시 부탁` 을 한 번 더 눌렀을 때뿐이다.
  2) `FAKE_MODES` 열두 모드 각각의 끝: 정상·잘림·막힘은 읽을 수 있는 결과 화면(잘린 제안·막힌 제안은 고를 수 없다), 나머지 아홉은 문장 하나와 다음 행동 단추. 어느 경우에도 편집기 글은 한 글자도 안 바뀌고 디스크에 쓴 것도 없다.
  3) 진행 표시(`AI 에게 부탁하는 중이에요… N초`)는 초만 올리고, 취소하면 도는 호출에 취소 신호가 닿고 늦게 온 답은 쓰지 않는다(취소 신호를 못 읽는 공급자여도 마찬가지). 체크를 해제해도 같다.
  4) `_assist_before_call` 은 단추 한 번에 공급자를 부르기 **직전** 한 번만 불린다 — 거짓이면 호출 0 이고 글은 그대로다.
  5) 정상 답은 `이대로 사용` → `되돌리기` 까지 진짜 검사로 한 바퀴 돌고, 되돌리면 글이 처음과 같다. `available` 이 거짓인 공급자는 아무리 있어도 부르지 않는다(복사 길).
"""
import queue
import sys
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
from test_ui_assist_adapter import Rig  # noqa: E402  — 진짜 임시 데이터 폴더·프로필·엔진 후보·초안 하나

from chanceblog_desktop.assist import messages  # noqa: E402
from chanceblog_desktop.assist import provider as ap  # noqa: E402
from chanceblog_desktop.ui.core import assist_view as av  # noqa: E402
from chanceblog_desktop.ui.core import jobs  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

RIG = None
LADDER = {           # 모드 → (끝 단계, 문장 코드, 다음 행동 단추 열쇠 — 화면이 그리는 순서 그대로). 문장 글은 `assist/messages.py` 의 것과 글자 그대로 같아야 한다.
    "ok": ("result", None, ()),
    "truncated": ("result", None, ()),
    "blocked": ("result", None, ()),
    "malformed": ("failed", messages.FORMAT_UNREADABLE, ("recopy", "edit")),
    "empty": ("failed", messages.EMPTY_RESULT, ("retry", "edit")),
    "raise": ("failed", messages.BUSY, ("again", "edit")),
    "quota": ("failed", messages.QUOTA_EXHAUSTED, ("copy", "edit")),
    "timeout": ("failed", messages.BUSY, ("again", "edit")),
    "busy": ("failed", messages.BUSY, ("again", "edit")),
    "offline": ("failed", messages.OFFLINE, ("copy", "edit")),
    "no_key": ("failed", messages.NO_KEY, ("copy", "edit")),          # `설정으로` 는 이 화면이 그리지 않는다(AI-2b 몫) — 문장은 그대로 보인다
    "denied": ("failed", messages.QUOTA_EXHAUSTED, ("copy", "edit")),
}
FAILING = tuple(mode for mode, (step, _code, _keys) in LADDER.items() if step == "failed")


def setUpModule():
    global RIG
    RIG = Rig(unittest.addModuleCleanup)


class RigHost:
    """초안 화면의 글을 흉내 낸 호스트 — 보드가 읽고 쓰는 값뿐(`identity`·`snapshot`·`locked`·`write`). 글은 진짜 초안 하나에서 왔다."""
    name = "draft"

    def __init__(self, rig):
        self.rig, self.title, self.body, self.writes = rig, rig.title, rig.short, []

    def identity(self):
        return self.rig.result

    def snapshot(self):
        return self.rig.snapshot(title=self.title, body=self.body)

    def locked(self):
        return False

    def write(self, title, body):
        self.title, self.body = title, body
        self.writes.append((title, body))
        return True

    def text(self):
        return self.title, self.body


class Pump:
    """작업 스레드의 결과를 화면 스레드(시험 스레드)가 보드에 넘기는 일 — 앱 틀의 `AssistBridge` 와 같은 자리."""

    def __init__(self, board):
        self.board, self.events = board, queue.Queue()
        board.callbacks = {"on_done": lambda result, payload: self.events.put(("done", payload, result)), "on_error": lambda failure, payload: self.events.put(("error", payload, failure)),
                           "on_cancel": lambda payload: self.events.put(("cancel", payload, None))}

    def pump(self):
        count = 0
        while True:
            try:
                kind, payload, value = self.events.get_nowait()
            except queue.Empty:
                return count
            count += 1
            if kind == "done":
                self.board.apply_done(payload, value)
            elif kind == "error":
                self.board.apply_failed(payload, value)
            else:
                self.board.apply_cancelled(payload)

    def settle(self, timeout=20.0):
        deadline = time.monotonic() + timeout
        while True:
            self.board.runner.join_all(timeout)
            if self.pump() == 0 and not self.board.runner.running():
                return
            if time.monotonic() > deadline:
                raise AssertionError("작업이 끝나지 않았다")

    def wait(self, predicate, timeout=10.0):
        deadline = time.monotonic() + timeout
        while True:
            self.pump()
            if predicate():
                return
            if time.monotonic() > deadline:
                raise AssertionError("기다리던 일이 일어나지 않았다")
            time.sleep(0.002)


class Logged(ap.FakeAssistant):
    """불린 일을 `order` 에 남기는 공급자 — 호출 직전 점검(`_assist_before_call`)과의 순서를 본다."""

    def __init__(self, mode="ok", order=None):
        super().__init__(mode)
        self.order = order if order is not None else []

    def ask(self, request, cancel=None):
        self.order.append("ask")
        return super().ask(request, cancel)


class Offline(ap.FakeAssistant):
    """`available` 이 거짓인 공급자 — 있어도 앱이 직접 부르지 않는다(복사 길)."""
    available = False


class Holding(ap.FakeAssistant):
    """부름이 열려 있는 동안 기다리는 공급자 — `gate` 가 열리면 돌려주고 `honor_cancel` 이면 취소 신호가 와도 돌려준다(진행 표시·취소 시험용)."""

    def __init__(self, mode="ok", honor_cancel=True):
        super().__init__(mode)
        self.gate, self.entered, self.honor_cancel, self.cancel_seen, self.started = threading.Event(), threading.Event(), honor_cancel, False, 0

    def ask(self, request, cancel=None):
        self.started += 1
        self.entered.set()
        while not self.gate.wait(0.005):
            if self.honor_cancel and cancel is not None and cancel():
                self.cancel_seen = True
                break
        return super().ask(request, cancel)


def new_board(test, assistant, *, mode="auto", ask=""):
    """진짜 어댑터 + 진짜 작업 스레드 + 시험 호스트 — 체크를 켜고(진짜 설정 파일에 저장) 점검표를 한 번 읽어 `보완하기` 를 누를 수 있는 상태로 만든다."""
    provider = RIG.provider_with(assistant)
    runner = jobs.JobRunner()
    host = RigHost(RIG)
    board = av.AssistBoard(provider, runner, hosts={"draft": host})
    pump = Pump(board)
    test.addCleanup(runner.cancel_all)
    gate = getattr(assistant, "gate", None)
    if gate is not None:
        test.addCleanup(gate.set)                                                  # 기다리는 공급자는 시험이 어떻게 끝나도 풀어 준다(작업 스레드가 남지 않게)
    board.open("draft")
    pump.settle()
    board.set_on(True)
    board.set_mode(mode)
    board.set_ask(ask)
    board.commit_ask()
    pump.settle()
    test.assertEqual(board.step(), "ready", board.view().get("notice"))
    return board, pump, host


class DirectRoadTest(unittest.TestCase):
    def test_the_twelve_fake_modes_each_end_in_the_right_step_with_a_sentence_and_a_next_action_and_the_text_stays(self):
        self.assertEqual(tuple(LADDER), ap.FAKE_MODES, "표가 공급자의 열두 모드와 같은 순서·같은 이름이다")
        for mode, (step, code, keys) in LADDER.items():
            with self.subTest(mode=mode):
                assistant = ap.FakeAssistant(mode)
                board, pump, host = new_board(self, assistant)
                text, tree = host.text(), RIG.tree()
                self.assertEqual(board.run()["status"], "started")
                pump.settle()
                view = board.view()
                self.assertEqual(view["step"], step)
                self.assertEqual(assistant.calls, 1, "단추 한 번 = 공급자 호출 한 번")
                self.assertEqual((host.text(), host.writes), (text, []), "편집기 글은 한 글자도 안 바뀐다")
                self.assertEqual(RIG.tree(), tree, "디스크에 쓴 것도 없다")
                if step == "failed":
                    message = view["failed"]["message"]
                    self.assertEqual(message["code"], code)
                    self.assertEqual(message["text"], messages.message(code).text, "문장은 `assist/messages.py` 의 것 그대로")
                    self.assertEqual([item["key"] for item in message["actions"]], list(keys))
                    self.assertTrue(all(item["text"] for item in message["actions"]))
                    self.assertEqual(board.rounds_made(), 0, "실패는 라운드로 세지 않는다")
                else:
                    result = view["result"]
                    self.assertEqual(board.rounds_made(), 1)
                    self.assertTrue(result["items"])
                    if mode == "ok":
                        self.assertTrue(all(item["selectable"] and item["checked"] for item in result["items"]))
                        self.assertEqual(result["notes"], [])
                    elif mode == "truncated":
                        self.assertTrue(any(not item["selectable"] for item in result["items"]), "끝 표시가 없는 제안은 고를 수 없다")
                        self.assertTrue(result["notes"], "끝 표시가 없다는 알림이 보인다")
                    else:
                        blocked = [item for item in result["items"] if item["verdict"] == "block"]
                        self.assertTrue(blocked and all(not item["selectable"] and not item["checked"] for item in blocked), "막힌 제안은 고를 수 없다")
                        self.assertTrue(any(item["selectable"] for item in result["items"]), "막히지 않은 제안은 남는다")

    def test_a_failure_never_retries_by_itself_and_each_next_click_is_one_more_call(self):
        for mode in FAILING:
            with self.subTest(mode=mode):
                assistant = ap.FakeAssistant(mode)
                board, pump, _host = new_board(self, assistant)
                board.run()
                pump.settle()
                time.sleep(0.05)
                pump.settle()
                self.assertEqual(assistant.calls, 1, "스스로 다시 부르지 않는다")
                keys = [item["key"] for item in board.view()["failed"]["message"]["actions"]]
                for key in ("again", "retry"):
                    if key in keys:
                        self.assertEqual(board.act(key)["status"], "started", "사용자가 다시 누르면 새 부탁 한 번")
                        pump.settle()
                        self.assertEqual(assistant.calls, 2, "한 번 더 누르면 한 번 더 부른다")
                        time.sleep(0.05)
                        pump.settle()
                        self.assertEqual(assistant.calls, 2)
                if "copy" in keys or "recopy" in keys:
                    board.act("copy" if "copy" in keys else "recopy")
                    pump.settle()
                    self.assertEqual(board.view()["step"], "copy", "복사 길로 갈 뿐")
                    self.assertEqual(assistant.calls, 1, "복사 길은 AI 를 부르지 않는다")

    def test_the_progress_line_counts_seconds_while_the_call_is_open_and_cancel_reaches_the_assistant(self):
        assistant = Holding("ok")
        board, pump, host = new_board(self, assistant)
        text = host.text()
        self.assertEqual(board.run()["status"], "started")
        first = board.view()["working"]                                            # 결과를 아직 받지 않았다 — 요청서를 만드는 중이다
        self.assertEqual((first["what"], first["text"]), ("prepare", T["assist_preparing"]))
        self.assertFalse(board.tick(), "요청서를 만드는 동안에는 초 세기가 없다(AI 를 부르는 동안만)")
        pump.wait(lambda: assistant.entered.is_set())
        pump.wait(lambda: board.view().get("working", {}).get("what") == "ask")
        working = board.view()["working"]
        self.assertEqual((working["seconds"], working["text"], working["cancel"]), (0, T["assist_calling"].format(seconds=0), T["assist_cancel"]))
        self.assertTrue(board.tick() and board.tick() and board.tick())
        self.assertEqual(board.view()["working"]["text"], T["assist_calling"].format(seconds=3))
        self.assertEqual(board.cancel()["status"], "cancelled")
        view = board.view()
        self.assertEqual(view["step"], "ready")
        self.assertEqual(view["notice"], {"tone": "info", "text": messages.message(messages.CANCELLED).text}, "취소하면 '취소했어요. 글은 바뀌지 않았어요.' 한 줄")
        self.assertFalse(board.tick(), "부르는 중이 아니면 틱은 아무것도 올리지 않는다")
        pump.settle()                                                              # 문은 열지 않았다 — 취소 신호가 도는 호출에 닿아 스스로 끝난다
        self.assertTrue(assistant.cancel_seen)
        self.assertEqual((assistant.started, board.step(), host.text(), host.writes, board.rounds_made()), (1, "ready", text, [], 0))

    def test_a_late_answer_after_cancel_or_uncheck_is_dropped_even_when_the_assistant_ignores_the_cancel_signal(self):
        for how in ("cancel", "uncheck"):
            with self.subTest(how=how):
                assistant = Holding("ok", honor_cancel=False)
                board, pump, host = new_board(self, assistant)
                text = host.text()
                board.run()
                pump.wait(lambda: assistant.entered.is_set())
                pump.wait(lambda: board.view().get("working", {}).get("what") == "ask")
                if how == "cancel":
                    board.cancel()
                else:
                    board.set_on(False)
                    self.assertEqual(board.view()["step"], "off")
                assistant.gate.set()                                               # 늦게 온 답
                pump.settle()
                self.assertEqual(assistant.started, 1)
                self.assertNotIn(board.view()["step"], ("result", "applied", "working"))
                self.assertEqual((host.text(), host.writes, board.rounds_made()), (text, [], 0))
                if how == "uncheck":
                    board.set_on(True)
                    pump.settle()
                    self.assertEqual(board.view()["step"], "ready", "다시 켜면 처음부터")

    def test_the_before_call_hook_runs_once_per_click_just_before_the_assistant_and_false_means_no_call(self):
        order = []
        assistant = Logged("ok", order)
        board, pump, host = new_board(self, assistant)
        text = host.text()
        board._assist_before_call = lambda: order.append("hook") or True
        board.run()
        pump.settle()
        self.assertEqual(order, ["hook", "ask"], "호출 직전에 정확히 한 번")
        self.assertEqual(board.view()["step"], "result")
        # 거짓이면 호출 0 — 글은 그대로이고 처음 상태로 돌아온다
        order.clear()
        assistant = Logged("ok", order)
        board, pump, host = new_board(self, assistant)
        board._assist_before_call = lambda: order.append("hook") or False
        self.assertEqual(board.run()["status"], "started")
        pump.settle()
        self.assertEqual(order, ["hook"])
        self.assertEqual(assistant.calls, 0)
        self.assertEqual((board.view()["step"], host.text(), host.writes, board.rounds_made()), ("ready", text, [], 0))

    def test_an_ok_answer_goes_through_use_and_undo_with_the_real_checks_and_undo_restores_the_text(self):
        assistant = ap.FakeAssistant("ok")
        board, pump, host = new_board(self, assistant)
        text = host.text()
        board.run()
        pump.settle()
        self.assertEqual((board.view()["step"], board.can_use()), ("result", True))
        self.assertEqual(board.use_result()["status"], "started")
        checking = board.view()["working"]                                         # 합친 글을 점검하는 중 — 아직 아무것도 쓰지 않았다
        self.assertEqual((checking["what"], checking["text"], host.writes), ("merge", T["assist_applying"], []))
        self.assertFalse(board.tick(), "합친 글을 점검하는 동안에는 초 세기가 없다")
        pump.settle()
        self.assertEqual((board.view()["step"], len(host.writes)), ("applied", 1))
        self.assertGreater(len(host.body), len(text[1]), "AI 가 더한 문단이 글에 들어갔다")
        self.assertEqual(assistant.calls, 1)
        self.assertEqual(board.undo()["status"], "undone")
        self.assertEqual((host.text(), board.view()["step"]), (text, "ready"))
        self.assertEqual(assistant.calls, 1, "적용·되돌리기는 AI 를 다시 부르지 않는다")

    def test_a_provider_that_is_not_available_is_never_called_and_the_copy_path_opens(self):
        assistant = Offline("ok")
        board, pump, host = new_board(self, assistant)
        text = host.text()
        self.assertEqual(board.run()["status"], "started")
        pump.settle()
        self.assertEqual((board.view()["step"], assistant.calls), ("copy", 0))
        self.assertTrue(board.read_answer("[AI 답] 문단을 더했어요.")["status"] in ("started", "empty"))
        pump.settle()
        self.assertEqual((assistant.calls, host.text(), host.writes), (0, text, []))


if __name__ == "__main__":
    unittest.main()
