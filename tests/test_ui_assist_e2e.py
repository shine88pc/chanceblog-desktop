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
import json
import queue
import sys
import tempfile
import threading
import time
import types
import unicodedata
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import service_support as ss  # noqa: E402
from test_ui_assist_adapter import KEY_SHAPED, NBSP_PHONE, WIN_PATH, Rig, fullwidth  # noqa: E402  — 진짜 임시 데이터 폴더·프로필·엔진 후보·초안 하나, 비밀·번호·경로 모양 상수
from test_ui_posts_edit_core import begin_edit, open_post, save  # noqa: E402  — 글 고치기를 시작하고 저장하는 손잡이(진짜 공급자에도 그대로 쓴다)

from chanceblog_desktop.assist import messages  # noqa: E402
from chanceblog_desktop.assist import provider as ap  # noqa: E402
from chanceblog_desktop.ui import assist_adapter as aa  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import assist_view as av  # noqa: E402
from chanceblog_desktop.ui.core import jobs, posts, posts_view  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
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
        self.board, self.events, self.effects = board, queue.Queue(), []                 # `effects`: 보드가 돌려준 효과(`복사` 의 클립보드 글·`editor` …)를 받은 순서대로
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
                effect = self.board.apply_done(payload, value)
                if effect:
                    self.effects.append(effect)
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


def new_board(test, assistant, *, mode="auto", ask="", host_class=RigHost):
    """진짜 어댑터 + 진짜 작업 스레드 + 시험 호스트 — 체크를 켜고(진짜 설정 파일에 저장) 점검표를 한 번 읽어 `보완하기` 를 누를 수 있는 상태로 만든다."""
    provider = RIG.provider_with(assistant)
    runner = jobs.JobRunner()
    host = host_class(RIG)
    board = av.AssistBoard(provider, runner, hosts={"draft": host})
    pump = Pump(board)
    test.addCleanup(runner.cancel_all)
    gate = getattr(assistant, "gate", None)
    if gate is not None:
        test.addCleanup(gate.set)                                                  # 기다리는 공급자는 시험이 어떻게 끝나도 풀어 준다(작업 스레드가 남지 않게)
    board.host_shown("draft")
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


ASK = "에너지 절약 사례를 한 문단 더해 주세요"


class ChangingHost(RigHost):
    """정체를 바꿀 수 있는 초안 호스트 — 초안 다시 만들기·다른 글로 바꾸기·불러오기를 흉내 낸다(`token` 을 바꾼다)."""

    def __init__(self, rig):
        super().__init__(rig)
        self.token = rig.result

    def identity(self):
        return self.token


def preview_lines(board, number):
    """결과 화면에서 제안 하나의 글 미리 보기 줄들."""
    return next(item["preview"] for item in board.view()["result"]["items"] if item["number"] == number)


class CopyRoadTest(unittest.TestCase):
    """R1 — 닫힌 세계(AI 연결이 없는 판 — 공급자가 없다)의 복사 길 한 바퀴를 진짜 `assist/`·`content/quality.py`·`service/`·임시 데이터 폴더로 돈다(지시서 §4-3 R1)."""

    def test_the_closed_world_copy_road_goes_all_the_way_round_and_a_restart_keeps_the_four_settings(self):
        board, pump, host = new_board(self, None, mode="length", ask=ASK)
        self.assertFalse(board.provider.available, "닫힌 세계 — 부를 AI 가 없다")
        text, tree = host.text(), RIG.tree()
        self.assertEqual(pump.effects, [], "체크·방식·프롬프트·점검표 카드는 클립보드에 아무것도 넣지 않는다")
        # 보완하기 → 복사 단계: 요청서 미리 보기는 접혀 있고 무료 AI 안내(약관)는 접힘 밖에 보인다
        self.assertEqual(board.run()["status"], "started")
        pump.settle()
        view = board.view()
        copy = view["copy"]
        self.assertEqual((view["step"], copy["preview_open"], copy["terms"]), ("copy", False, T["assist_terms"]))
        request_text = copy["preview"]["text"]
        self.assertIn(ASK, request_text, "내가 쓴 부탁이 요청서에 들어 있다")
        paragraphs = [paragraph for paragraph in RIG.short.split("\n\n") if len(paragraph) >= 30]
        self.assertTrue(paragraphs)
        self.assertTrue(all(paragraph not in request_text for paragraph in paragraphs), "글 원고의 문단은 요청서에 실리지 않는다")
        self.assertEqual((board.toggle_preview()["status"], board.view()["copy"]["preview_open"]), ("open", True))
        self.assertEqual((board.toggle_preview()["status"], board.view()["copy"]["preview_open"]), ("closed", False))
        self.assertEqual(pump.effects, [], "복사 단추를 누르기 전에는 클립보드에 넣을 글이 없다")
        # 복사 — 보내기 직전에 다시 점검한 뒤 요청서 글 그대로가 효과로 나온다(클립보드에 쓰는 것은 셸의 `복사` 한 곳)
        self.assertEqual(board.copy_request()["status"], "started")
        pump.settle()
        clipboard = [effect["copy"] for effect in pump.effects if effect.get("status") == "copy"]
        self.assertEqual(clipboard, [request_text], "복사 단추 한 번에 요청서 글이 그대로 한 번")
        self.assertEqual(board.copied(True), {"status": "copied"})
        self.assertEqual(board.view()["copy"]["note"], {"tone": "ok", "text": T["assist_copied"]})
        # 준비된 가짜 답을 붙여 넣고 읽는다 → 결과(좌우 비교)
        answer = ap.FakeAssistant("ok").ask(board.request.request).text
        self.assertEqual(board.read_answer(answer)["status"], "started")
        pump.settle()
        view = board.view()
        result = view["result"]
        self.assertEqual((view["step"], board.rounds_made()), ("result", 1))
        numbers = [item["number"] for item in result["items"]]
        self.assertEqual(len(numbers), 2, "문단 더하기와 내 부탁 둘")
        self.assertTrue(all(item["selectable"] and item["checked"] for item in result["items"]))
        self.assertTrue(result["changed"] and result["left"] and result["right"], "좌우 비교가 있다")
        self.assertEqual((host.text(), host.writes, RIG.tree()), (text, [], tree), "결과를 보는 동안 글도 디스크도 그대로다")
        # 하나 해제 → 이대로 사용: 해제한 제안의 글은 들어가지 않고 고른 것만 들어간다
        dropped, kept = numbers[-1], numbers[0]
        dropped_lines, kept_lines = preview_lines(board, dropped), preview_lines(board, kept)
        self.assertTrue(dropped_lines and kept_lines)
        self.assertEqual(board.pick(dropped, False)["status"], "unpicked")
        self.assertEqual(board.use_result()["status"], "started")
        pump.settle()
        self.assertEqual((board.view()["step"], len(host.writes)), ("applied", 1))
        self.assertTrue(all(line in host.body for line in kept_lines) and all(line not in host.body for line in dropped_lines))
        self.assertIsNotNone(board.view()["badge"], "`AI 반영함` 표시는 화면 안 값이다")
        # 되돌리기 → 처음 글
        self.assertEqual(board.undo()["status"], "undone")
        self.assertEqual((host.text(), board.view()["step"]), (text, "ready"))
        self.assertEqual(RIG.tree(), tree, "한 바퀴 내내 디스크에 새로 쓴 것이 없다(설정 값은 이미 저장돼 있었다)")
        # 앱 다시 시작 — 새 보드·새 공급자가 같은 데이터 폴더를 읽는다: 체크·방식·프롬프트가 남는다
        runner = jobs.JobRunner()
        self.addCleanup(runner.cancel_all)
        restarted = av.AssistBoard(RIG.provider_with(None), runner, hosts={"draft": RigHost(RIG)})
        again = Pump(restarted)
        self.assertEqual(restarted.host_shown("draft"), ("prefs", "assess"))
        again.settle()
        self.assertEqual((restarted.prefs, restarted.prefs_loaded, restarted.step()), ({"on": True, "mode": "length", "ask": ASK, "tone_profile": ""}, True, "ready"))   # 의도적 갱신(D-1173): 설정 값 넷
        self.assertEqual(again.effects, [], "다시 시작해도 클립보드·AI 는 건드리지 않는다")


class SafetyRoadTest(unittest.TestCase):
    """R3 — 안전: 프롬프트·붙인 답에서 비밀·번호·연락처·경로·주소·HTML 이 새 길을 진짜 어댑터로 막는다(지시서 §4-3 R3)."""
    PROMPTS = {"secret": ("예시 " + KEY_SHAPED, messages.PRECHECK_BLOCKED, 1), "windows_path": ("파일은 " + WIN_PATH + " 에 있어요", messages.PRECHECK_BLOCKED, 1),      # (부탁 글, 막는 이유 코드, 문장 빈칸 n — 걸린 곳 수 또는 글자 수)
               "posix_home": ("자료는 /home/hong/x 에 있어요", messages.PRECHECK_BLOCKED, 1), "fullwidth_path": ("파일은 " + fullwidth(WIN_PATH) + " 에 있어요", messages.PRECHECK_BLOCKED, 1),
               "nbsp_phone": ("연락은 " + NBSP_PHONE + " 으로", messages.PRECHECK_BLOCKED, 1), "email": ("연락은 hong@example.com 으로", messages.PRECHECK_BLOCKED, 1),
               "hidden_letter": ("숨은" + chr(0x200B) + "글자", messages.PRECHECK_HIDDEN, 1), "too_long": ("가" * 301, messages.ASK_TOO_LONG, 301)}
    ANSWERS = {"posix_home": "자료는 /home/hong/docs 안에 있어요.", "fullwidth_windows_path": "자료는 " + fullwidth(WIN_PATH) + " 안에 있어요.", "nbsp_phone": "문의는 " + NBSP_PHONE + " 으로 주세요.",
               "email": "문의는 hong@example.com 으로 주세요.", "www_address": "자세한 내용은 www.example.com 에서 볼 수 있어요.", "bare_url": "자세한 내용은 https://example.com/a 에서 볼 수 있어요.",
               "raw_html": "<b>굵게</b> 쓰지 마세요.", "markdown_link": "[여기](http://example.com) 를 보세요.", "javascript": "javascript:alert(1) 같은 글"}

    def test_a_prompt_with_a_key_a_phone_an_address_a_path_or_a_hidden_letter_is_blocked_with_a_position_only_and_is_never_saved(self):
        board, pump, host = new_board(self, None, ask="먼저 저장된 부탁")
        tree = RIG.tree()
        for label, (text, code, count) in self.PROMPTS.items():
            with self.subTest(case=label):
                board.set_ask(text)
                board.commit_ask()
                pump.settle()
                view = board.view()
                problem = view["ask"]["problem"]
                self.assertEqual(problem["code"], code)
                self.assertEqual(problem["text"], messages.message(code, n=count).text, "문장은 `assist/messages.py` 의 것 그대로")
                where = problem["where"]
                self.assertEqual(where["kind"], "user_ask")
                self.assertTrue(0 <= where["start"] < where["end"] <= len(text), "걸린 자리만 알려 준다")
                self.assertNotIn(KEY_SHAPED, json.dumps(problem, ensure_ascii=False), "걸린 값은 문장에 되풀이하지 않는다")
                self.assertEqual((view["button"]["enabled"], view["button"]["why"]), (False, problem["text"]), "걸린 부탁으로는 `보완하기` 가 눌리지 않고 이유가 보인다")
                self.assertEqual(board.run()["status"], "blocked")
                self.assertEqual(RIG.tree(), tree, "걸린 프롬프트는 디스크에 저장되지 않는다")
        board.set_ask("공손하게 써 주세요")
        pump.settle()
        view = board.view()
        self.assertEqual((view["ask"]["problem"], view["button"]["enabled"]), (None, True), "고치면 다시 풀린다")
        self.assertNotEqual(RIG.tree(), tree, "고친 프롬프트는 저장된다")

    def test_an_answer_with_markup_a_link_an_address_a_contact_or_a_path_is_shown_as_blocked_and_never_reaches_the_text(self):
        for label, sentence in self.ANSWERS.items():
            with self.subTest(case=label):
                board, pump, host = new_board(self, None, mode="length", ask=ASK)
                text = host.text()
                board.run()
                pump.settle()
                lines = ap.FakeAssistant("ok").ask(board.request.request).text.split("\n")
                index = next(index for index, line in enumerate(lines) if line.startswith("문단: "))
                lines[index] = "문단: " + sentence
                self.assertEqual(board.read_answer("\n".join(lines))["status"], "started")
                pump.settle()
                view = board.view()
                self.assertEqual(view["step"], "result")
                items = view["result"]["items"]
                self.assertFalse(items[0]["selectable"] or items[0]["checked"], "막힌 제안은 고를 수 없다")
                self.assertTrue(items[0]["blocked"], "고를 수 없는 이유가 보인다")
                self.assertEqual((items[0]["preview"], items[0]["titles"]), ([], []), "막힌 제안의 글은 카드에 미리 보이지 않는다")
                self.assertNotIn(sentence, json.dumps(view["result"], ensure_ascii=False), "막힌 글은 어떤 칸에도 되풀이하지 않는다")
                self.assertTrue(items[1]["selectable"], "다른 제안은 막히지 않는다")
                self.assertEqual(board.pick(items[0]["number"], True)["status"], "unavailable", "막힌 제안은 억지로도 못 고른다")
                self.assertEqual(board.use_result()["status"], "started")
                pump.settle()
                self.assertEqual(board.view()["step"], "applied")
                self.assertNotIn(sentence, host.body, "합친 글에도 들어가지 않는다")
                self.assertEqual(board.undo()["status"], "undone")
                self.assertEqual(host.text(), text)

    def test_a_pasted_answer_in_decomposed_hangul_reads_and_merges_exactly_like_the_composed_one(self):
        results = {}
        for form in ("NFC", "NFD"):
            board, pump, host = new_board(self, None, mode="length", ask=ASK)
            board.run()
            pump.settle()
            answer = ap.FakeAssistant("ok").ask(board.request.request).text
            self.assertEqual(board.read_answer(unicodedata.normalize(form, answer))["status"], "started")
            pump.settle()
            result = board.view()["result"]
            self.assertEqual(board.use_result()["status"], "started")
            pump.settle()
            results[form] = ([(item["number"], item["label"], item["verdict"], item["selectable"]) for item in result["items"]], result["counts_line"], host.body)
            self.assertTrue(unicodedata.is_normalized("NFC", host.body), "합친 글은 늘 한 가지 모양(NFC)이다")
        self.assertEqual(results["NFC"], results["NFD"], "풀어 쓴 한글로 붙여도 같은 결과·같은 글이다")


class DataRoadTest(unittest.TestCase):
    """R4 — 데이터: 적용한 글이 사라지거나 몰래 남는 길이 없다(지시서 §4-3 R4). 켠 세계(직접 길)의 가짜 공급자 + 진짜 어댑터."""

    def applied(self):
        board, pump, host = new_board(self, ap.FakeAssistant("ok"), host_class=ChangingHost)
        text = host.text()
        board.run()
        pump.settle()
        self.assertEqual(board.use_result()["status"], "started")
        pump.settle()
        self.assertEqual(board.view()["step"], "applied")
        return board, pump, host, text

    def test_a_hand_edit_after_the_apply_asks_before_the_undo_throws_it_away(self):
        board, pump, host, text = self.applied()
        applied = host.text()
        host.body += "손으로 고친 문단\n"
        board.text_changed()
        asked = board.undo()
        self.assertEqual(asked["status"], "confirm")
        self.assertEqual((asked["dialog"]["first"], [item["key"] for item in asked["dialog"]["choices"]]), ("stay", ["undo", "stay"]), "처음 포커스는 `계속 쓰기` 다")
        self.assertEqual(host.text(), (applied[0], applied[1] + "손으로 고친 문단\n"), "묻는 동안 글은 그대로다")
        board.discard_undo_dialog()
        self.assertEqual(board.undo(confirmed=True)["status"], "undone")
        self.assertEqual(host.text(), text, "확인하면 첫 적용 직전 글로 돌아간다")

    def test_after_a_confirmed_save_there_is_nothing_to_undo_and_the_next_apply_starts_a_new_undo(self):
        board, pump, host, text = self.applied()
        dialog = board.save_dialog()
        self.assertEqual((dialog["body"], [item["key"] for item in dialog["choices"]]), (messages.message(messages.SAVE_CONFIRM).text, ["save", "stay"]))
        self.assertTrue(board.has_snapshot())
        self.assertEqual(board.saved()["status"], "saved")
        self.assertIsNone(board.save_dialog(), "저장한 뒤에는 되돌릴 것이 없다")
        self.assertFalse(board.has_snapshot())
        self.assertIsNone(board.view()["undo"])
        self.assertEqual(board.undo()["status"], "unavailable", "저장 뒤 되돌리기는 없다")
        saved = host.text()
        board.run()
        pump.settle()
        self.assertEqual(board.view()["step"], "result", "저장한 글이 새 바탕이라 다시 보완할 수 있다")
        self.assertEqual(board.use_result()["status"], "started")
        pump.settle()
        self.assertEqual(board.undo()["status"], "undone")
        self.assertEqual(host.text(), saved, "새로 되돌릴 곳은 저장한 글이다 — 처음 글이 아니다")
        self.assertNotEqual(saved, text)

    def test_leaving_with_an_applied_text_adds_the_save_sentence_to_the_question_and_nothing_else(self):
        board, pump, host, text = self.applied()
        question = {"title": "나갈까요", "body": "고친 곳이 저장되지 않았어요.", "choices": [{"key": "save"}, {"key": "stay"}]}
        annotated = board.annotate_leave(question)
        self.assertEqual(annotated["body"], question["body"] + " " + messages.message(messages.SAVE_CONFIRM).text)
        self.assertEqual({key: value for key, value in annotated.items() if key != "body"}, {key: value for key, value in question.items() if key != "body"})
        self.assertIsNone(board.annotate_leave(None))
        self.assertEqual(board.undo()["status"], "undone")
        self.assertEqual(board.annotate_leave(question), question, "되돌릴 것이 없으면 문장도 없다")

    def test_unchecking_after_the_apply_keeps_one_undo_button_and_the_chip_and_drops_the_open_round(self):
        board, pump, host, text = self.applied()
        applied = host.text()
        self.assertEqual(board.set_on(False)["status"], "off")
        view = board.view()
        self.assertEqual(view["step"], "off")
        self.assertIsNotNone(view["undo"], "`되돌리기` 한 단추는 남는다")
        self.assertIsNotNone(view["badge"], "`AI 반영함` 표시도 남는다")
        self.assertEqual(host.text(), applied, "체크를 꺼도 글은 그대로다")
        self.assertEqual(board.undo()["status"], "undone")
        self.assertEqual(host.text(), text)

    def test_a_new_draft_or_another_text_throws_the_whole_session_away(self):
        board, pump, host, text = self.applied()
        self.assertEqual(board.rounds_made(), 1)
        host.token = object()                                                      # 초안 다시 만들기·다른 글로 바꾸기·불러오기 — 호스트의 정체가 달라졌다
        self.assertTrue(board.sync(), "정체가 달라지면 세션을 버린다")
        self.assertEqual((board.session, board.has_snapshot(), board.rounds_made(), board.view()["undo"], board.view()["badge"]), (None, False, 0, None, None))
        self.assertEqual(board.undo()["status"], "unavailable", "다른 글에 옛 글을 되돌려 쓰는 길은 없다")
        self.assertTrue(board.prefs["on"], "설정 값(체크·방식·프롬프트)은 남는다")


class MaterialHost(av.PostHost):
    """재료가 생긴 **뒤**의 글 고치기 호스트를 흉내 낸 시험용 호스트 — 주제와 핵심 키워드가 `context` 로 실려 온다(지금 앱에는 이 재료의 출처가 없다 — 그 갈래가 정한다)."""

    def snapshot(self):
        snap = super().snapshot()
        if snap is not None:
            body = types.SimpleNamespace(topic="에너지 절약", keyword="에너지 절약", core_keywords=("에너지 절약",), sub_keywords=(), audience="")
            snap["context"] = types.SimpleNamespace(body=body, options={}, blog=snap["blog"], post_type=None)
        return snap


class PostRig:
    """글 고치기 화면 하나 — **진짜 글 서비스**(`ServicePostsProvider`, 임시 데이터 폴더·네이버 프로필)에 글 하나를 가져와 고치는 중으로 만들고, 같은 폴더를 읽는 진짜 점검표 어댑터(`ServiceAssistProvider`)에 보드를 잇는다. 보완 공급자만 시험용 `FakeAssistant`(접속 0)다."""

    def __init__(self, test, assistant, host_class=av.PostHost, platform=posts.NAVER_A, title="에너지 절약 습관"):
        tmp = tempfile.TemporaryDirectory()
        test.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name, repo="")
        ss.naver_profiles(self.ctx)
        factory = lambda data_dir=None: self.ctx  # noqa: E731
        self.posts_provider = posts_adapter.ServicePostsProvider(context_factory=factory)
        self.runner = jobs.JobRunner()
        test.addCleanup(self.runner.join_all, 30)                                   # 먼저 등록 = 나중에 돈다(후입선출) — 취소(`cancel_all`) 뒤 작업이 정말 끝난 다음에야 임시 폴더를 지운다(WIP 12·독립 검증 Q F2)
        test.addCleanup(self.runner.cancel_all)
        self.title, self.body = title, RIG.short
        self.project_id = self.posts_provider.import_post(posts.ImportRequest("markdown", self.title, self.body), SAFE, NEVER).detail.project_id
        self.controller = posts_view.PostsController(self.posts_provider, self.runner)
        self.controller.apply_loaded(self.posts_provider.load_posts(SAFE, NEVER))
        open_post(self.controller, self.project_id)
        self.controller.select_platform(platform)
        self.edit()
        self.assistant = assistant
        self.board = av.AssistBoard(aa.ServiceAssistProvider(context_factory=factory, assistant=assistant), self.runner, hosts={"post": host_class(self.controller)})
        self.pump = Pump(self.board)
        gate = getattr(assistant, "gate", None)
        if gate is not None:
            test.addCleanup(gate.set)

    def edit(self):
        kind, _source = begin_edit(self.controller)
        assert kind == "edit", kind

    def text(self):
        return self.controller.edit_title, self.controller.edit_body

    def ready(self, test):
        """화면이 열렸다 — 체크를 켜고(진짜 설정 파일에 저장) 점검표를 읽어 `보완하기` 를 누를 수 있는 상태로 만든다."""
        self.board.host_shown("post")
        self.pump.settle()
        self.board.set_on(True)
        self.board.set_mode("auto")
        self.board.set_ask("")
        self.board.commit_ask()
        self.pump.settle()
        test.assertEqual(self.board.step(), "ready", self.board.view().get("notice"))
        return self


class PostEditRoadTest(unittest.TestCase):
    """R5 — 글 고치기에서도 같은 길(지시서 §4-3): 진짜 글 서비스로 저장하고 진짜 점검표 어댑터로 잰다. 저장에 성공하면 세션이 버려진다."""

    def test_the_card_is_measured_for_the_chosen_naver_blog_with_its_real_profile(self):
        rig = PostRig(self, ap.FakeAssistant("ok")).ready(self)
        card = rig.board.view()["card"]
        self.assertEqual(card["state"], "ready")
        self.assertTrue(card["summary"], "점검표 한 줄 요약이 있다")
        self.assertEqual(rig.assistant.calls, 0, "카드를 읽는 것은 AI 를 부르지 않는다")
        self.assertEqual(rig.board.identity, (rig.project_id, rig.controller.edit_revision))

    def test_without_materials_the_real_request_is_refused_with_the_missing_materials_sentence_and_nothing_is_called(self):
        """알려진 한계를 못박는다: 글 고치기 화면에는 주제·핵심 키워드 재료가 없어(`context` 가 None) 진짜 어댑터가 요청서를 만들지 않는다 — 재료의 출처를 정하는 갈래가 이 시험을 일부러 고친다."""
        rig = PostRig(self, ap.FakeAssistant("ok")).ready(self)
        original = rig.text()
        self.assertEqual(rig.board.run()["status"], "started")
        rig.pump.settle()
        view = rig.board.view()
        self.assertEqual(view["step"], "failed")
        message = view["failed"]["message"]
        self.assertEqual(message["code"], messages.PRECHECK_MISSING)
        self.assertEqual(message["text"], messages.message(messages.PRECHECK_MISSING).text)
        self.assertEqual((rig.assistant.calls, rig.text(), rig.controller.edit_dirty), (0, original, False), "AI 도 안 불렀고 글도 그대로다")

    def test_with_the_materials_the_whole_real_chain_runs_on_the_edit_text_and_a_real_save_ends_the_session(self):
        assistant = ap.FakeAssistant("ok")
        rig = PostRig(self, assistant, MaterialHost).ready(self)
        original = rig.text()
        first = rig.controller.edit_revision
        self.assertEqual(rig.board.run()["status"], "started")
        rig.pump.settle()
        self.assertEqual((rig.board.view()["step"], assistant.calls), ("result", 1))
        self.assertEqual(rig.text(), original, "결과를 보는 동안 글은 그대로다")
        self.assertEqual(rig.board.use_result()["status"], "started")
        rig.pump.settle()
        self.assertEqual(rig.board.view()["step"], "applied")
        self.assertGreater(len(rig.text()[1]), len(original[1]), "AI 가 더한 문단이 고치는 칸의 글에 들어갔다")
        self.assertTrue(rig.controller.edit_dirty, "AI 반영은 고친 곳이 되어 저장 확인이 걸린다")
        dialog = rig.controller.edit_leave_dialog("cancel")
        self.assertTrue(dialog["posts_edit"] and rig.board.annotate_leave(dialog)["body"].endswith(messages.message(messages.SAVE_CONFIRM).text), "나가기 물음 끝에 저장 문장이 붙는다")
        status, kind, _action = save(rig.controller)
        self.assertEqual((status, kind), ("started", "ok"), "진짜 글 서비스가 저장했다")
        self.assertEqual(rig.controller.edit_mode, "")
        self.assertTrue(rig.board.sync(), "저장에 성공하면 세션을 버린다")
        self.assertIsNone(rig.board.session)
        self.assertFalse(rig.board.has_snapshot())
        self.assertTrue(rig.board.prefs["on"], "체크는 남는다")
        self.assertEqual(assistant.calls, 1, "저장·세션 버림은 AI 를 다시 부르지 않는다")
        rig.edit()
        self.assertEqual(rig.controller.edit_revision, first + 1, "저장했으니 판이 올랐다")
        rig.board.host_shown("post")
        rig.pump.settle()
        self.assertEqual((rig.board.step(), rig.board.rounds_made(), rig.board.identity), ("ready", 0, (rig.project_id, first + 1)), "새 글 새 세션이다")

    def test_a_save_that_the_service_refuses_keeps_the_session_and_the_text(self):
        """저장하지 못하면(제목이 비었다) 고친 글은 칸에 그대로이고 세션도 그대로다 — AI 반영을 되돌릴 수 있다."""
        assistant = ap.FakeAssistant("ok")
        rig = PostRig(self, assistant, MaterialHost).ready(self)
        original = rig.text()
        rig.board.run()
        rig.pump.settle()
        rig.board.use_result()
        rig.pump.settle()
        applied = rig.text()
        rig.controller.edit_text_changed("", applied[1])
        self.assertEqual(rig.controller.start_edit_save("", applied[1], on_done=lambda *a: None, on_error=lambda *a: None)[0], "invalid")
        self.assertEqual(rig.controller.edit_mode, "editing")
        self.assertFalse(rig.board.sync(), "저장하지 못했으니 정체는 그대로다")
        self.assertTrue(rig.board.has_snapshot(), "되돌릴 수 있다")
        rig.controller.edit_text_changed(*applied)
        self.assertEqual(rig.board.undo(confirmed=True)["status"], "undone")
        self.assertEqual(rig.text(), original)


if __name__ == "__main__":
    unittest.main()
