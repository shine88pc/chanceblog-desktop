"""AI 글쓰기 길이 넣은 글자는 '거의 고치지 않음'(D-285)의 **사람이 고친 양**에 세지 않는다(결정 D-1104 ②, AI-1c WIP 9) — 순수 코어 시험(PySide6 없음, 접속·파일 없음).

왜: D-285 는 만든 초안과 지금 글을 견줘 바뀐 글자가 120자 미만이면 '거의 고치지 않은 초안이에요' 안내를 붙인다. AI 가 문단을 더하면 사람이 한 글자도 안 고쳐도 120자를 쉽게 넘어 그 안내가 사라진다 —
`이대로 사용` 으로 AI 문단을 넣은 글도 직접 경험·사실을 보태라는 안내를 받아야 한다. 그래서 컨트롤러가 AI 가 더하고 뺀 문단·제목을 따로 기억하고(`AiMarks`) 고친 양을 셀 때 뺀다.

지키는 것(이름이 말하는 대로):
  1) 순수 규칙(`draft_rules.changed_chars`·`ai_marks_after`): AI 가 더한 문단·바꾼 첫 문단·정한 제목은 세지 않고(기억이 없으면 센다 — 그래서 기억을 빼면 빨강), 사람이 AI 문단을 고치면 그 문단 하나만 세며(문단 규칙 그대로 — 다른 AI 문단은 안 센다),
     사람이 더한 문단·지운 만든 문단은 그대로 센다. 같은 글을 더하고 되돌려 빼면 기억이 처음 모양으로 돌아온다. 경계 119·120 은 사람이 고친 양에서 본다.
  2) 컨트롤러(`assist_write`): 글은 `set_title`·`set_body` 처럼 바꾸고(다시 만드는 동안·글이 아니면 거부) 기억을 쌓는다 — 검사(`inspect`)·편집기 줄(`editor_status`)·복사 관문(`gate`)이 모두 사람이 고친 양을 쓴다. 사람이 치는 글(`set_body`)은 기억을 건드리지 않는다.
  3) `되돌리기`(AI 가 바꾸기 직전 글로 돌아오는 쓰기)는 그때의 기억으로 되돌린다 — 적용 뒤 손으로 만든 변화(만든 문단 지우기·AI 문단 고치기)가 섞여 있어도 셈이 적용 전과 같다. 새 초안·후보 바꾸기는 기억을 비운다.
  4) 보드(`AssistBoard`)→호스트(`DraftHost.write`)→컨트롤러가 진짜로 이어져 `이대로 사용`·`되돌리기` 가 같은 길을 지난다.
알려진 한계(저장 형식을 바꾸지 않는다): 이 기억은 화면을 연 동안만 있다 — 저장했다가 다시 열면 AI 문단도 고친 양에 센다. 문단 규칙이라 AI 문단의 한 낱말만 고쳐도 그 문단 전체를 센다.
"""
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

from test_ui_assist_core import ADDED, BODY, Bench  # noqa: E402
from test_ui_drafts_core import APPLIANCE, GENERIC, drive, made, target_of  # noqa: E402

from chanceblog_desktop.ui.core import draft_rules as rules  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

GENERATED = "첫 문단이에요 하나.\n\n둘째 문단이에요 둘.\n\n셋째 문단이에요 셋."
TITLES = ("제목 후보 하나", "제목 후보 둘", "제목 후보 셋")
TITLE = TITLES[0]
AI_ONE = "AI 가 더한 첫 문단이에요. 사용 순서를 한 번 더 풀어 쓰고 확인할 점을 차례로 적어 둔 글입니다."
AI_TWO = "AI 가 더한 둘째 문단이에요. 비슷한 경우를 하나 더 들어 설명하고 마지막에 한 줄로 정리해 둔 글입니다."
AI_THREE = "AI 가 더한 셋째 문단이에요. 읽는 사람이 바로 따라 할 수 있게 짧은 예를 하나 곁들인 글입니다."
AI_INTRO = "AI 가 새로 쓴 도입이에요. 이 글이 무엇을 다루는지 먼저 알려 주고 읽는 이유를 한 줄로 밝힙니다."
AI_TITLE = "AI 가 정한 새 제목이에요 — 한눈에 보는 정리"
MINE = "내가 직접 겪은 일을 한 문단 더해요."


def with_paragraphs(*paragraphs, base=GENERATED):
    return base + "".join("\n\n" + item for item in paragraphs)


def folded(text):
    return " ".join(text.split())


def changed(body, *, title=TITLE, ai=None):
    return rules.changed_chars(TITLE, TITLES, title, GENERATED, body, ai)


def marks_for(body, *, title=TITLE, before_title=TITLE, before_body=GENERATED, marks=rules.NO_AI_MARKS):
    """AI 가 `(before_title, before_body)` 를 `(title, body)` 로 바꾼 뒤의 기억."""
    return rules.ai_marks_after(marks, before_title, before_body, title, body)


class PremiseTest(unittest.TestCase):
    def test_three_ai_paragraphs_alone_are_more_than_the_unchanged_limit(self):
        """(전제) 이 시험의 AI 문단 셋은 합쳐 120자를 넘는다 — 기억이 없으면 사람이 한 글자도 안 고쳐도 '거의 고치지 않음' 이 사라진다는 옛 문제를 그대로 보여 준다."""
        total = len(folded(AI_ONE)) + len(folded(AI_TWO)) + len(folded(AI_THREE))
        self.assertGreater(total, rules.UNCHANGED_BELOW)
        self.assertEqual(rules.UNCHANGED_BELOW, 120)
        body = with_paragraphs(AI_ONE, AI_TWO, AI_THREE)
        self.assertEqual(changed(body), total, "기억이 없으면 AI 문단도 고친 양에 센다(옛 셈)")


class RulesTest(unittest.TestCase):
    def test_what_the_ai_added_is_not_counted_and_without_the_memory_it_is(self):
        body = with_paragraphs(AI_ONE, AI_TWO, AI_THREE)
        marks = marks_for(body)
        self.assertTrue(marks)
        self.assertEqual(changed(body, ai=marks), 0)
        self.assertGreater(changed(body), 0, "기억이 없으면 센다 — 제외 규칙이 기억에서 온다")
        self.assertEqual(changed(body, ai=rules.NO_AI_MARKS), changed(body), "빈 기억은 기억이 없는 것과 같다")

    def test_a_human_edit_of_one_ai_paragraph_counts_that_paragraph_only(self):
        body = with_paragraphs(AI_ONE, AI_TWO, AI_THREE)
        marks = marks_for(body)
        edited = body.replace(AI_TWO, AI_TWO + " 내가 한 줄 보탰어요.")
        self.assertEqual(changed(edited, ai=marks), len(folded(AI_TWO + " 내가 한 줄 보탰어요.")), "고친 AI 문단 하나만 센다(문단 규칙 그대로) — 고치지 않은 AI 문단 둘은 세지 않는다")
        self.assertEqual(changed(edited), len(folded(AI_ONE)) + len(folded(AI_TWO + " 내가 한 줄 보탰어요.")) + len(folded(AI_THREE)), "(대조) 기억이 없으면 셋 모두")

    def test_what_a_human_adds_or_deletes_counts_as_before(self):
        body = with_paragraphs(AI_ONE, AI_TWO)
        marks = marks_for(body)
        self.assertEqual(changed(with_paragraphs(MINE, base=body), ai=marks), len(folded(MINE)), "사람이 더한 문단은 센다")
        self.assertEqual(changed(body.replace("\n\n" + AI_ONE, ""), ai=marks), 0, "AI 문단을 사람이 지우면 만든 글과 같아진다 — 세지 않는다")
        self.assertEqual(changed(body.replace("\n\n둘째 문단이에요 둘.", ""), ai=marks), len("둘째 문단이에요 둘."), "만든 문단을 사람이 지우면 센다")
        self.assertEqual(changed(body, title="내가 고친 새 제목이에요", ai=marks), len("내가 고친 새 제목이에요"), "제목을 사람이 바꾸면 센다")

    def test_an_intro_the_ai_replaced_is_not_counted_and_the_human_edit_of_it_is(self):
        body = GENERATED.replace("첫 문단이에요 하나.", AI_INTRO)
        marks = marks_for(body)
        self.assertEqual((marks.added, marks.removed), ({folded(AI_INTRO): 1}, {"첫 문단이에요 하나.": 1}))
        self.assertEqual(changed(body, ai=marks), 0, "AI 가 첫 문단을 새로 쓴 것은 사람이 고친 것이 아니다 — 지운 만든 문단도 세지 않는다")
        self.assertEqual(changed(body), len(folded(AI_INTRO)), "(대조) 기억이 없으면 바뀐 문단으로 센다")
        mine = body.replace(AI_INTRO, AI_INTRO + " 내 말투로 고쳤어요.")
        self.assertEqual(changed(mine, ai=marks), len(folded(AI_INTRO + " 내 말투로 고쳤어요.")))

    def test_a_title_the_ai_chose_is_like_one_of_the_candidates_and_a_typed_title_is_not(self):
        marks = marks_for(GENERATED, title=AI_TITLE)
        self.assertEqual(changed(GENERATED, title=AI_TITLE, ai=marks), 0)
        self.assertEqual(changed(GENERATED, title=AI_TITLE), len(AI_TITLE), "(대조) 기억이 없으면 새 제목이다")
        self.assertEqual(changed(GENERATED, title="내가 직접 쓴 제목이에요", ai=marks), len("내가 직접 쓴 제목이에요"), "사람이 쓴 제목은 센다")
        self.assertEqual(changed(GENERATED, title=TITLES[1], ai=marks), 0, "다른 제목 후보를 고르는 것은 원래 세지 않는다")

    def test_a_title_candidate_with_stray_whitespace_still_matches_the_folded_title(self):
        """독립 검증 Q 의 변이 Q57(WIP 12) — 만든 제목 후보도 지금 제목처럼 공백을 접어서 견준다(`줄바꿈·공백만 다른 것은 고친 것이 아니다`): 후보에 겹친 공백·탭·줄바꿈·앞뒤 공백이 있어도 그 제목을 그대로 두면 고친 것이 아니다."""
        messy = ("  제목   후보\t하나 ", "제목\n후보 둘", "제목 후보  셋")
        other = "전혀 다른 제목을 길게 적었어요"
        for chosen in ("제목 후보 하나", "제목 후보 둘", "제목 후보 셋", "  제목  후보  둘 ", "제목\t후보\t셋"):
            with self.subTest(title=chosen):
                self.assertEqual(rules.changed_chars(messy[0], messy, chosen, GENERATED, GENERATED), 0)
        self.assertEqual(rules.changed_chars(messy[0], messy, other, GENERATED, GENERATED), len(other), "(대조) 후보에 없는 제목은 그대로 센다 — 이 시험이 아무것도 안 세는 빈 시험이 아니다")

    def test_the_same_paragraph_twice_is_counted_by_number_wherever_the_ai_put_it(self):
        twin = "둘째 문단이에요 둘."
        first, second, third = GENERATED.split("\n\n")
        self.assertEqual(second, twin)
        for where, body in (("끝", "\n\n".join((first, second, third, twin))), ("가운데", "\n\n".join((first, second, twin, third))), ("처음", "\n\n".join((twin, first, second, third)))):
            with self.subTest(where=where):
                marks = marks_for(body)
                self.assertEqual((marks.added, marks.removed), ({twin: 1}, {}), "AI 가 더한 것은 하나다 — 만든 글에 이미 있던 하나는 아니다")
                self.assertEqual(changed(body, ai=marks), 0, "같은 글이 둘이어도 어느 쪽이 AI 것인지 가리지 않고 개수로 센다")
                self.assertEqual(changed(body), len(twin), "(대조) 기억이 없으면 더한 문단으로 센다")
                self.assertEqual(changed(body + "\n\n" + MINE, ai=marks), len(folded(MINE)), "사람이 더한 것은 그대로 센다")

    def test_a_human_copy_of_an_ai_paragraph_is_counted_once_and_two_ai_copies_not_at_all(self):
        """기억은 AI 가 더한 개수만큼만 빼 준다 — AI 가 더한 문단과 같은 글을 사람이 한 번 더 치면 그 한 번은 센다."""
        body = with_paragraphs(AI_ONE)
        marks = marks_for(body)
        self.assertEqual(changed(with_paragraphs(AI_ONE, base=body), ai=marks), len(folded(AI_ONE)))
        twice = with_paragraphs(AI_ONE, AI_ONE)
        both = marks_for(twice)
        self.assertEqual(both.added, {folded(AI_ONE): 2})
        self.assertEqual(changed(twice, ai=both), 0, "AI 가 같은 문단을 둘 더했으면 둘 다 세지 않는다")

    def test_the_boundary_is_read_on_the_human_amount_whatever_the_ai_added(self):
        marks = marks_for(with_paragraphs(AI_ONE, AI_TWO, AI_THREE))
        for size, unchanged in ((0, True), (119, True), (120, False)):
            with self.subTest(size=size):
                body = with_paragraphs(AI_ONE, AI_TWO, AI_THREE, *(["가" * size] if size else []))
                found = rules.inspect_text(TITLE, body, generated_title=TITLE, generated_titles=TITLES, generated_body=GENERATED, ai=marks)
                self.assertEqual((found.changed, found.unchanged), (size, unchanged))
        silent = rules.inspect_text(TITLE, with_paragraphs(AI_ONE, AI_TWO, AI_THREE), generated_title=TITLE, generated_titles=TITLES, generated_body=GENERATED)
        self.assertFalse(silent.unchanged, "(대조) 기억이 없으면 AI 문단만으로 안내가 사라진다")

    def test_adding_and_then_taking_back_the_same_text_returns_the_memory_to_empty(self):
        applied = with_paragraphs(AI_ONE, AI_TWO)
        marks = marks_for(applied)
        back = rules.ai_marks_after(marks, TITLE, applied, TITLE, GENERATED)
        self.assertEqual(back, rules.NO_AI_MARKS)
        self.assertFalse(back)
        replaced = GENERATED.replace("첫 문단이에요 하나.", AI_INTRO)
        again = rules.ai_marks_after(marks_for(replaced, title=AI_TITLE), AI_TITLE, replaced, TITLE, GENERATED)
        self.assertEqual(again, rules.NO_AI_MARKS, "문단을 바꾸고 제목을 정한 것도 되돌리면 모두 지워진다")

    def test_the_memory_holds_counts_and_never_the_text(self):
        marks = marks_for(with_paragraphs(AI_ONE), title=AI_TITLE)
        shown = repr(marks)
        for text in (AI_ONE, AI_TITLE, folded(AI_ONE)):
            self.assertNotIn(text, shown)
        self.assertIn("AiMarks(added=1", shown)
        self.assertFalse(rules.NO_AI_MARKS)


class ControllerTest(unittest.TestCase):
    def controller(self):
        controller = made(GENERIC)
        self.assertIsNotNone(controller.result)
        self.assertEqual(controller.ai_marks, rules.NO_AI_MARKS)
        return controller

    def ai_write(self, controller, *paragraphs):
        return controller.assist_write(controller.title, with_paragraphs(*paragraphs, base=controller.body))

    def test_assist_write_writes_like_the_setters_and_refuses_while_making_or_for_a_non_text(self):
        controller = self.controller()
        self.assertTrue(controller.assist_write("새 제목", "새 본문"))
        self.assertEqual((controller.title, controller.body), ("새 제목", "새 본문"))
        for bad in ((None, "본문"), ("제목", None), (1, 2), (b"x", "y")):
            with self.subTest(bad=bad):
                marks, trail = controller.ai_marks, list(controller.ai_trail)
                self.assertFalse(controller.assist_write(*bad))
                self.assertEqual((controller.title, controller.body), ("새 제목", "새 본문"))
                self.assertEqual((controller.ai_marks, controller.ai_trail), (marks, trail), "거부했으면 기억도 그대로다")
        again = self.controller()
        release, real_make = threading.Event(), again.provider.make_draft

        def held(request, progress, cancelled):
            """만들기를 시험이 문을 열어 줄 때까지 붙잡는다(WIP 12·독립 검증 S F-S5) — 가짜 공급자는 바로 끝나서, 붙잡지 않으면 `locked` 를 보기 전에 만들기가 끝나 시간 경쟁으로 빨강이 났다."""
            if not release.wait(30):
                raise AssertionError("시험이 문을 열어 주지 않았다")
            return real_make(request, progress, cancelled)

        again.provider.make_draft = held
        try:
            status, _job = again.start_make()                         # 다시 만드는 동안(locked)에는 쓰지 않는다
            self.assertEqual(status, "started")
            self.assertTrue(again.locked)
            before = (again.title, again.body, again.ai_marks, list(again.ai_trail))
            self.assertFalse(again.assist_write("제목", "본문"))
            self.assertEqual((again.title, again.body, again.ai_marks, again.ai_trail), before)
        finally:
            release.set()
            again.runner.join_all(30)

    def test_ai_paragraphs_do_not_make_the_nearly_unchanged_notice_go_away(self):
        controller = self.controller()
        self.assertTrue(self.ai_write(controller, AI_ONE, AI_TWO, AI_THREE))
        found = controller.inspect()
        self.assertEqual((found.changed, found.unchanged), (0, True), "사람은 한 글자도 안 고쳤다 — AI 가 넣은 글자는 세지 않는다")
        status = controller.editor_status()
        self.assertEqual((status["edited"], status["edit_text"]), (True, T["drf_edit_some"].format(n=0)), "편집기 줄도 같은 셈이다(고친 글에는 AI 글이 들어 있다)")
        self.assertIn("unchanged", [name for name, _items in controller.gate("body").reasons], "복사 관문의 부드러운 안내도 남는다")
        controller.set_body(controller.body + "\n\n" + "가" * 119)
        self.assertEqual((controller.inspect().changed, controller.inspect().unchanged), (119, True), "사람이 119자를 더해도 안내는 남는다")
        controller.set_body(controller.body + "나")
        self.assertEqual((controller.inspect().changed, controller.inspect().unchanged), (120, False), "사람이 고친 양이 120자가 되면 안내가 사라진다")
        self.assertNotIn("unchanged", [name for name, _items in controller.gate("body").reasons])

    def test_text_the_human_typed_is_never_taken_for_the_ais(self):
        controller = self.controller()
        controller.set_body(with_paragraphs(AI_ONE, AI_TWO, AI_THREE, base=controller.body))
        self.assertEqual(controller.ai_marks, rules.NO_AI_MARKS, "사람이 친 글은 기억을 건드리지 않는다")
        found = controller.inspect()
        self.assertEqual(found.changed, len(folded(AI_ONE)) + len(folded(AI_TWO)) + len(folded(AI_THREE)))
        self.assertFalse(found.unchanged)

    def test_the_title_the_ai_chose_is_not_counted_but_the_one_the_user_types_is(self):
        controller = self.controller()
        generated = folded(controller.draft_body().selected_title)
        typed = "사람이 직접 고친 제목이에요 — " + "길게 " * 12 + "씁니다"
        self.assertGreater(len(folded(typed)), len(generated), "(전제) 직접 쓴 제목이 만든 제목보다 길다 — 제목은 긴 쪽 글자 수를 센다")
        self.assertTrue(controller.assist_write(AI_TITLE, controller.body))
        self.assertEqual(controller.inspect().changed, 0, "AI 가 정한 제목은 사람이 고친 것이 아니다")
        controller.set_title(typed)
        self.assertEqual(controller.inspect().changed, len(folded(typed)), "사람이 직접 쓴 제목은 센다")

    def test_going_back_restores_the_count_even_when_the_user_changed_things_in_between(self):
        controller = self.controller()
        parts = [part for part in controller.body.split("\n\n") if part.strip()]
        self.assertGreater(len(parts), 2, "(전제) 만든 글은 문단이 여럿이다")
        gone = parts[1]
        self.assertEqual(controller.body.count(gone), 1, "(전제) 지울 만든 문단은 글에 한 번 있다")
        # 사람이 먼저 한 곳을 고쳤다 → 셈 하나가 있다
        controller.set_body(controller.body + "\n\n" + MINE)
        before = controller.inspect().changed
        self.assertEqual(before, len(folded(MINE)))
        snapshot = (controller.title, controller.body)
        # AI 가 문단 셋을 넣고, 사람이 만든 문단 하나를 지우고 AI 문단 하나를 고쳤다
        self.assertTrue(self.ai_write(controller, AI_ONE, AI_TWO, AI_THREE))
        self.assertEqual(controller.inspect().changed, before, "AI 가 넣은 글자는 사람이 고친 양을 늘리지 않는다")
        controller.set_body(controller.body.replace(gone, "").replace("\n\n\n\n", "\n\n").replace(AI_TWO, AI_TWO + " 고쳤어요."))
        self.assertGreater(controller.inspect().changed, before, "(전제) 손으로 만든 변화가 섞였다")
        # 되돌리기 — 적용 직전 글로 돌아온다
        self.assertTrue(controller.assist_write(*snapshot))
        self.assertEqual((controller.title, controller.body), snapshot)
        self.assertEqual(controller.inspect().changed, before, "적용 전과 같은 셈 — 지운 만든 문단·고친 AI 문단의 흔적이 남지 않는다")
        self.assertEqual(controller.ai_marks, rules.NO_AI_MARKS)
        self.assertEqual(controller.ai_trail, [])

    def test_two_applications_and_one_undo_to_the_first_snapshot_leave_no_memory(self):
        controller = self.controller()
        snapshot = (controller.title, controller.body)
        self.assertTrue(self.ai_write(controller, AI_ONE))
        self.assertTrue(self.ai_write(controller, AI_TWO))
        self.assertEqual(controller.inspect().changed, 0)
        self.assertEqual(len(controller.ai_trail), 2)
        self.assertTrue(controller.assist_write(*snapshot))
        self.assertEqual((controller.ai_marks, controller.ai_trail, controller.inspect().changed), (rules.NO_AI_MARKS, [], 0))

    def test_a_new_draft_or_another_target_forgets_what_the_ai_changed(self):
        controller = self.controller()
        self.assertTrue(self.ai_write(controller, AI_ONE))
        self.assertTrue(controller.ai_marks)
        self.assertEqual(drive(controller), "started")                  # 다시 만들기 — 새 초안이 오면 비운다
        self.assertEqual((controller.ai_marks, controller.ai_trail), (rules.NO_AI_MARKS, []))
        self.assertTrue(self.ai_write(controller, AI_TWO))
        controller.open_target(target_of(APPLIANCE))                     # 다른 후보로 바꾸기
        self.assertEqual((controller.ai_marks, controller.ai_trail), (rules.NO_AI_MARKS, []))


class BoardWiringTest(unittest.TestCase):
    """보드가 진짜 컨트롤러에 `이대로 사용`·`되돌리기` 를 쓰는 길 — 호스트(`DraftHost.write`)를 지나 같은 기억이 쌓이고 돌아온다."""

    @staticmethod
    def real(title, body):
        controller = made(GENERIC)
        controller.set_title(title)
        controller.set_body(body)
        return controller

    def test_apply_leaves_the_human_amount_and_undo_gives_the_same_count_back(self):
        bench = Bench(drafts=self.real)
        controller = bench.drafts
        before = controller.inspect().changed
        self.assertEqual(controller.ai_marks, rules.NO_AI_MARKS)
        bench.to_applied()
        self.assertEqual(controller.body.count(ADDED), 1, "(전제) AI 문단이 글에 들어갔다")
        self.assertTrue(controller.ai_marks)
        self.assertEqual(controller.inspect().changed, before, "`이대로 사용` 으로 들어간 문단은 사람이 고친 양에 세지 않는다")
        self.assertEqual(bench.board.undo()["status"], "undone")
        self.assertEqual(controller.body, BODY)
        self.assertEqual(controller.inspect().changed, before)
        self.assertEqual((controller.ai_marks, controller.ai_trail), (rules.NO_AI_MARKS, []))

    def test_undo_after_a_hand_edit_asks_first_and_then_the_count_is_the_one_before_applying(self):
        bench = Bench(drafts=self.real)
        controller = bench.drafts
        before = controller.inspect().changed
        bench.to_applied()
        controller.set_body(controller.body.replace(ADDED, ADDED + " 손으로 고쳤어요.") + "\n\n" + MINE)
        self.assertEqual(bench.board.undo()["status"], "confirm", "손으로 더 고친 글이 함께 사라지므로 먼저 묻는다")
        self.assertEqual(bench.board.undo(True)["status"], "undone")
        self.assertEqual(controller.inspect().changed, before)
        self.assertEqual(controller.body, BODY)


if __name__ == "__main__":
    unittest.main()
