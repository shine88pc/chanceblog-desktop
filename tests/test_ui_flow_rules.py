"""글 검토의 진행 안내(FLOW 갈래, 결정 D-1080 이후) — 표(`ui/core/flow_rules.py`)와 문구(`ui/core/flow_text.py`)의 순수 시험. PySide6·서비스 없이 돈다(CI 와 같은 조건).

운영자 실사용 지적: 글 상세에서 '지금 어디고 다음에 뭘 해야 하나' 가 안 보이고, 알림이 낡은 문장으로 남고, 안내 글이 실제 단추 이름과 다르다. 이 시험이 못박는 것:
  1) 표가 상태 기계(`content/status.py` 의 `FLOWS`)의 모든 (가족, 상태)를 덮는다 — 새 상태가 생기면 `ROWS`·`STEP_OF` 가 모자라 빨개진다. 줄(끝낸 단계 수·어조·목록 구절)은 손으로 적은 기대표와 한 칸씩 견준다.
  2) 단계 사슬은 Pages 여섯·Blogger 다섯·네이버 다섯이고 이름은 문구표 값이다. 앱 밖 단계(Blogger 공개·네이버 발행)는 늘 사슬 끝이고 단추가 없다.
  3) `step_for` 는 어떤 맥락 조합에서도 그 상태의 갈래 목록 안의 하나만 돌려주고, 목록의 모든 갈래는 실제로 어떤 조합에서 나온다(죽은 갈래 0). 손으로 적은 판정표 전부가 맞다.
  4) 단추 표는 **이미 있는 셸 메서드·단추**만 가리킨다(새 쓰기 길 0): `call` 대상은 셸에 실제로 있는 메서드이고 쓰기 시작·공급자 호출 이름이 아니며, `goto` 대상은 Blogger 카드의 실제 단추 열쇠다.
  5) 목록 카드 구절·검토 카드의 상태별 고정 안내·알림 문장의 참 표: 어느 상태·월드에서도 낡은 한 문장('다음 단계에서 열려요')이 나오지 않고, 단추 이름은 실제 글 표의 값과 같다.
  6) 문구: 접두사·합침·쉬운 말·조사·자리표·죽은 글.
"""
import itertools
import re
import string
import sys
import unittest
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import flow_rules as fr  # noqa: E402
from chanceblog_desktop.ui.core import flow_text  # noqa: E402
from chanceblog_desktop.ui.core.text import FORBIDDEN, T  # noqa: E402

UI = ROOT / "src" / "chanceblog_desktop" / "ui"
PAGES, BLOGGER, NAVER = st.PAGES, st.BLOGGER, st.NAVER
ALL_STATES = [(family, status) for family, flow in st.FLOWS.items() for status in flow]

# 손으로 적은 기대표 — (가족, 상태) → (끝낸 단계 수, 어조, 목록 카드 구절). 표를 바꾸면 이 표와 어긋나 빨개진다.
EXPECTED_ROWS = {
    (PAGES, st.NOT_STARTED): (1, "info", "검토 시작"), (PAGES, st.DRAFT_GENERATED): (1, "info", "검토 시작"), (PAGES, st.REVIEW_REQUIRED): (1, "info", "결과 읽고 승인하기"),
    (PAGES, st.APPROVED): (3, "info", "GitHub 에 올리기"), (PAGES, st.COMMITTED): (3, "warn", "기록 되돌리기"), (PAGES, st.MERGE_PENDING): (4, "info", "병합 확인"),
    (PAGES, st.PUSHED): (5, "info", "공개 주소 확인"), (PAGES, st.PUBLISHED): (6, "ok", "할 일 없음"), (PAGES, st.PUBLISH_FAILED): (1, "warn", "다시 검토"),
    (NAVER, st.NOT_STARTED): (1, "info", "검토 시작"), (NAVER, st.DRAFT_GENERATED): (1, "info", "검토 시작"), (NAVER, st.REVIEW_REQUIRED): (1, "info", "결과 읽고 승인하기"),
    (NAVER, st.READY_TO_COPY): (3, "info", "복사해서 붙여 넣기"), (NAVER, st.COPY_COMPLETED): (4, "info", "발행 주소 기록"), (NAVER, st.PUBLISHED_MANUAL): (5, "ok", "할 일 없음"),
    (NAVER, st.PUBLISH_FAILED): (1, "warn", "다시 검토"),
    (BLOGGER, st.NOT_STARTED): (1, "info", ""), (BLOGGER, st.DRAFT_GENERATED): (1, "info", ""), (BLOGGER, st.REVIEW_REQUIRED): (1, "info", ""), (BLOGGER, st.APPROVED): (3, "info", ""),
    (BLOGGER, st.DRAFT_SAVED): (4, "info", ""), (BLOGGER, st.PUBLISHED_MANUAL): (5, "ok", ""), (BLOGGER, st.PUBLISH_FAILED): (1, "warn", ""),
}
EXPECTED_STAGE_NAMES = {
    PAGES: ["가져옴", "검토", "승인", "올림", "병합", "공개"],
    BLOGGER: ["가져옴", "검토", "승인", "초안 저장", "공개(앱 밖)"],
    NAVER: ["가져옴", "검토", "승인", "복사", "발행(앱 밖)"],
}
Ctx = fr.Ctx
BASE = dict(review="ready", blocks=(), fix=True, profile=False, push=True, site=True, connected=True, reading=False, limit=False, package="ok", draft=True, blog_id=True)


def ctx(**kwargs):
    return Ctx(**{**BASE, **kwargs})


def every_ctx():
    """맥락의 모든 조합(검토 결과 다섯 × 막힘 넷 × 불리언 아홉 × 패키지 둘 = 20,480)."""
    blocks = ((), ("similarity",), ("gate",), ("similarity", "gate"))
    for review, block, fix, profile, push, site, connected, reading, limit, package, draft, blog_id in itertools.product(
            fr.CTX_REVIEW, blocks, (True, False), (True, False), (True, False), (True, False), (True, False), (True, False), (True, False), ("ok", "missing"), (True, False), (True, False)):
        yield Ctx(review, block, fix, profile, push, site, connected, reading, limit, package, draft, blog_id)


class TableCoverageTest(unittest.TestCase):
    def test_rows_and_step_lists_cover_every_state_of_the_state_machine_and_nothing_else(self):
        self.assertEqual(sorted(fr.ROWS), sorted(ALL_STATES), "새 상태를 더하고 진행 안내 표를 안 고쳤거나, 표에만 있는 상태가 있다")
        self.assertEqual(sorted(fr.STEP_OF), sorted(ALL_STATES))
        self.assertEqual(set(fr.STAGES), set(st.FLOWS))
        self.assertEqual(len(ALL_STATES), 7 + 7 + 9, "상태 기계의 칸 수가 바뀌었다 — 표와 이 기대표를 함께 고친다")

    def test_the_hand_written_rows_match_the_table_cell_by_cell(self):
        self.assertEqual(sorted(EXPECTED_ROWS), sorted(fr.ROWS))
        for key, (done, tone, phrase) in EXPECTED_ROWS.items():
            with self.subTest(state=key):
                row = fr.ROWS[key]
                self.assertEqual((row.done, row.tone, T[row.phrase] if row.phrase else ""), (done, tone, phrase))

    def test_the_stage_chains_are_the_ones_the_brief_names_with_the_names_of_the_text_table(self):
        for family, expected in EXPECTED_STAGE_NAMES.items():
            self.assertEqual([T[fr.STAGE_TEXT[key]] for key in fr.STAGES[family]], expected, family)
        self.assertEqual([len(fr.STAGES[family]) for family in (PAGES, BLOGGER, NAVER)], [6, 5, 5])
        for family, chain in fr.STAGES.items():
            outside = [key for key in chain if key in fr.OUTSIDE]
            self.assertEqual(outside, [chain[-1]] if family != PAGES else [], f"{family}: 앱 밖 단계는 사슬 끝 하나뿐(Pages 는 없다)")

    def test_only_the_finished_state_has_every_stage_done_and_it_is_the_only_ok_tone(self):
        for (family, status), row in fr.ROWS.items():
            with self.subTest(state=(family, status)):
                finished = status == fr.FINISHED[family]
                self.assertEqual(row.done == len(fr.STAGES[family]), finished)
                self.assertEqual(row.tone == "ok", finished)
                self.assertIn(row.tone, fr.TONES)
                self.assertLessEqual(row.done, len(fr.STAGES[family]))
                self.assertGreaterEqual(row.done, 1, "가져온 글이니 '가져옴' 은 늘 끝났다")

    def test_the_done_count_never_goes_back_along_the_forward_moves_of_the_state_machine(self):
        back = {st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.PUBLISH_FAILED}
        undo = {(NAVER, st.COPY_COMPLETED, st.READY_TO_COPY)}                         # `복사 표시 취소` — 뒤로 가는 길
        for family, flow in st.FLOWS.items():
            for status, nexts in flow.items():
                for target in nexts:
                    if target in back or (family, status, target) in undo:
                        continue
                    with self.subTest(family=family, move=(status, target)):
                        self.assertGreaterEqual(fr.ROWS[(family, target)].done, fr.ROWS[(family, status)].done)

    def test_the_cards_that_show_a_status_in_the_list_always_have_a_phrase_and_blogger_never_does(self):
        for (family, _status), row in fr.ROWS.items():
            self.assertEqual(bool(row.phrase), family in fr.LISTED, family)
            if row.phrase:
                self.assertIn(row.phrase, T)

    def test_stage_items_mark_done_then_now_then_todo_in_chain_order(self):
        for (family, status), row in fr.ROWS.items():
            with self.subTest(state=(family, status)):
                items, now_text = fr.stage_items(family, status)
                self.assertEqual([item["key"] for item in items], list(fr.STAGES[family]))
                self.assertEqual([item["state"] for item in items], ["done"] * row.done + (["now"] if row.done < len(items) else []) + ["todo"] * (len(items) - row.done - 1))
                self.assertEqual(now_text, T["flow_stage_all_done"] if row.done == len(items) else items[row.done]["text"])
                for item in items:
                    self.assertTrue(item["a11y"].startswith(item["text"]))
                    self.assertEqual(item["outside"], item["key"] in fr.OUTSIDE)
        self.assertEqual(fr.stage_items(PAGES, "NOPE"), ([], ""))
        self.assertEqual(fr.stage_items("nope", st.APPROVED), ([], ""))

    def test_every_stage_carries_a_mark_that_differs_by_state_so_color_is_never_the_only_cue(self):
        """끝남·지금·아직은 색이 아니라 **글자 모양**(✓ ● ○)으로도 갈린다 — 모양은 셋이 서로 다르고 글자(낱말)가 아니다."""
        marks = {"done": T["flow_mark_done"], "now": T["flow_mark_now"], "todo": T["flow_mark_todo"]}
        self.assertEqual(len(set(marks.values())), 3)
        for mark in marks.values():
            self.assertEqual(len(mark), 1)
            self.assertFalse(mark.isalnum(), mark)
        for (family, status) in fr.ROWS:
            items, _now = fr.stage_items(family, status)
            for item in items:
                self.assertEqual(item["mark"], marks[item["state"]], (family, status, item["key"]))

    def test_a_stage_that_happens_outside_the_app_reads_that_way_to_a_screen_reader(self):
        items, _ = fr.stage_items(BLOGGER, st.DRAFT_SAVED)
        self.assertEqual(items[-1]["a11y"], "공개(앱 밖), 앱 밖에서 직접 해요", "지금 단계가 앱 밖일 때 '지금 단계예요' 라고만 하면 앱이 해 주는 것처럼 들린다")
        items, _ = fr.stage_items(NAVER, st.READY_TO_COPY)
        self.assertEqual(items[-1]["a11y"], "발행(앱 밖), 앱 밖에서 직접 해요")
        self.assertEqual(items[3]["a11y"], "복사, 지금 단계예요")
        self.assertEqual(items[0]["a11y"], "가져옴, 끝났어요")


class StepTableTest(unittest.TestCase):
    def test_every_step_has_a_sentence_and_a_known_button_name_or_none(self):
        for step, (text_key, action) in fr.STEPS.items():
            with self.subTest(step=step):
                self.assertIn(text_key, T)
                self.assertTrue(T[text_key].strip())
                self.assertTrue(not action or action in fr.ACTIONS, action)
        self.assertIn(fr.EDITING, fr.STEPS)
        self.assertEqual(fr.STEPS[fr.EDITING][1], "", "글을 고치는 동안은 단추가 없다(고치기 카드의 저장·취소가 다음 일이다)")

    def test_the_bar_may_call_only_the_listed_shell_methods_and_none_of_them_starts_or_confirms_a_write(self):
        """고정 줄 단추가 부를 수 있는 이름은 표(`ACTIONS`)에서 나온 것뿐이다 — 화면 층은 이 목록 밖을 부르지 않는다. 쓰기를 시작하는 메서드(`start_*`)나 확인창을 건너뛰는 메서드(`*_confirmed`)는 하나도 없다(새 쓰기 길 0)."""
        self.assertEqual(fr.CALL_TARGETS, {"post_review", "post_approve", "post_approve_similarity", "post_edit_open", "pages_publish", "pages_merge_check", "pages_deploy", "pages_legacy", "pages_go_settings", "post_go_blogs", "post_copy", "post_record"})
        self.assertEqual(fr.GOTO_KEYS, {"bg:review", "bg:approve", "bg:save"})
        for target in fr.CALL_TARGETS:
            self.assertFalse(target.startswith("start_") or target.endswith("_confirmed") or "_start" in target, target)
        self.assertEqual(fr.CALL_TARGETS | fr.GOTO_KEYS, {action.target for action in fr.ACTIONS.values()}, "표에 없는 이름이 허용 목록에 있거나 그 반대다")

    def test_every_step_of_a_state_list_exists_and_every_step_is_listed_for_some_state(self):
        listed = set()
        for key, steps in fr.STEP_OF.items():
            for step in steps:
                self.assertIn(step, fr.STEPS, (key, step))
                listed.add(step)
        self.assertEqual(listed | {fr.EDITING}, set(fr.STEPS), "어느 상태도 말하지 않는 갈래가 표에 있다(또는 표에 없는 갈래를 상태가 부른다)")

    def test_step_for_always_lands_inside_the_states_list_and_every_listed_step_is_reachable(self):
        reached = {key: set() for key in fr.STEP_OF}
        for key in fr.STEP_OF:
            for context in every_ctx():
                step = fr.step_for(key[0], key[1], context)
                self.assertIn(step, fr.STEP_OF[key], (key, context))
                reached[key].add(step)
        for key, steps in fr.STEP_OF.items():
            self.assertEqual(reached[key], set(steps), f"{key}: 어떤 맥락에서도 나오지 않는 갈래가 있다(죽은 갈래)")

    def test_an_unknown_state_has_no_step(self):
        self.assertIsNone(fr.step_for(PAGES, "NOPE", ctx()))
        self.assertIsNone(fr.step_for("nope", st.APPROVED, ctx()))
        self.assertIsNone(fr.step_for(BLOGGER, st.PUSHED, ctx()), "Blogger 에는 없는 상태")

    CASES = (
        # (가족, 상태, 맥락 바꿈, 기대 갈래)
        (PAGES, st.NOT_STARTED, {}, "review_start"), (PAGES, st.DRAFT_GENERATED, {}, "review_start"),
        (PAGES, st.REVIEW_REQUIRED, dict(review="running"), "review_running"), (PAGES, st.REVIEW_REQUIRED, dict(review="none"), "review_lost"), (PAGES, st.REVIEW_REQUIRED, dict(review="lost"), "review_lost"),
        (PAGES, st.REVIEW_REQUIRED, dict(review="stale"), "review_stale"), (PAGES, st.REVIEW_REQUIRED, {}, "approve"), (PAGES, st.REVIEW_REQUIRED, dict(blocks=("gate",)), "blocked_fix"),
        (PAGES, st.REVIEW_REQUIRED, dict(blocks=("gate",), fix=False), "blocked"), (PAGES, st.REVIEW_REQUIRED, dict(blocks=("similarity",)), "blocked_fix"),
        (PAGES, st.REVIEW_REQUIRED, dict(profile=True), "approve"),
        (NAVER, st.NOT_STARTED, dict(profile=True), "profile"), (NAVER, st.DRAFT_GENERATED, {}, "review_start"), (NAVER, st.REVIEW_REQUIRED, dict(profile=True), "profile"),
        (NAVER, st.REVIEW_REQUIRED, dict(blocks=("similarity",)), "similarity"), (NAVER, st.REVIEW_REQUIRED, dict(blocks=("similarity", "gate")), "blocked_fix"),
        (NAVER, st.REVIEW_REQUIRED, dict(blocks=("similarity",), review="stale"), "review_stale"), (NAVER, st.REVIEW_REQUIRED, dict(blocks=("gate",), fix=False), "blocked"),
        (NAVER, st.REVIEW_REQUIRED, {}, "approve"),
        (NAVER, st.READY_TO_COPY, {}, "copy"), (NAVER, st.READY_TO_COPY, dict(package="missing"), "copy_missing"), (NAVER, st.COPY_COMPLETED, {}, "record"),
        (NAVER, st.COPY_COMPLETED, dict(package="missing"), "copy_missing"), (NAVER, st.PUBLISHED_MANUAL, {}, "naver_done"), (NAVER, st.PUBLISHED_MANUAL, dict(package="missing"), "naver_done"),
        (NAVER, st.PUBLISH_FAILED, {}, "failed"), (NAVER, st.PUBLISH_FAILED, dict(profile=True), "profile"),
        (PAGES, st.APPROVED, {}, "publish"), (PAGES, st.APPROVED, dict(push=False), "publish_off"), (PAGES, st.APPROVED, dict(push=False, reading=True), "publish_off"),
        (PAGES, st.APPROVED, dict(reading=True), "reading"), (PAGES, st.APPROVED, dict(reading=True, connected=False), "reading"), (PAGES, st.APPROVED, dict(connected=False), "connect"),
        (PAGES, st.APPROVED, dict(limit=True), "limit"), (PAGES, st.APPROVED, dict(limit=True, connected=False), "connect"), (PAGES, st.APPROVED, dict(site=False), "publish"),
        (PAGES, st.COMMITTED, {}, "legacy"), (PAGES, st.COMMITTED, dict(push=False), "legacy_off"), (PAGES, st.COMMITTED, dict(connected=False), "legacy"),
        (PAGES, st.MERGE_PENDING, {}, "merge"), (PAGES, st.MERGE_PENDING, dict(push=False), "merge_off"), (PAGES, st.MERGE_PENDING, dict(reading=True), "reading"),
        (PAGES, st.MERGE_PENDING, dict(connected=False), "connect"), (PAGES, st.MERGE_PENDING, dict(site=False), "merge"),
        (PAGES, st.PUSHED, {}, "deploy"), (PAGES, st.PUSHED, dict(site=False), "deploy_off"), (PAGES, st.PUSHED, dict(push=False), "deploy"), (PAGES, st.PUSHED, dict(reading=True), "reading"),
        (PAGES, st.PUSHED, dict(connected=False), "connect"),
        (PAGES, st.PUBLISHED, {}, "published"), (PAGES, st.PUBLISHED, dict(push=False, site=False), "published"), (PAGES, st.PUBLISH_FAILED, {}, "failed"),
        (BLOGGER, st.NOT_STARTED, {}, "bg_review"), (BLOGGER, st.DRAFT_GENERATED, {}, "bg_review"),
        (BLOGGER, st.REVIEW_REQUIRED, dict(review="running"), "review_running"), (BLOGGER, st.REVIEW_REQUIRED, dict(review="stale"), "bg_stale"), (BLOGGER, st.REVIEW_REQUIRED, dict(review="none"), "bg_lost"),
        (BLOGGER, st.REVIEW_REQUIRED, {}, "bg_approve"), (BLOGGER, st.REVIEW_REQUIRED, dict(blocks=("health",)), "bg_blocked"),
        (BLOGGER, st.APPROVED, {}, "bg_save"), (BLOGGER, st.APPROVED, dict(draft=False), "bg_save_off"), (BLOGGER, st.APPROVED, dict(connected=False), "bg_save_check"),
        (BLOGGER, st.APPROVED, dict(draft=False, connected=False), "bg_save_off"),
        (BLOGGER, st.DRAFT_SAVED, {}, "bg_saved"), (BLOGGER, st.PUBLISHED_MANUAL, {}, "bg_done"), (BLOGGER, st.PUBLISH_FAILED, {}, "bg_failed"),
    )

    def test_the_hand_written_decision_table_is_right_for_every_case(self):
        for family, status, change, expected in self.CASES:
            with self.subTest(state=(family, status), change=change):
                self.assertEqual(fr.step_for(family, status, ctx(**change)), expected)

    def test_the_button_a_step_points_at_is_the_button_the_sentence_names(self):
        """문장이 따옴표로 부르는 단추 이름은 가리키는 단추의 실제 글자와 같아야 한다(안내가 '다시 검토' 인데 단추가 '검토 시작' 이면 어긋난다)."""
        names = {"review": T["post_review_again"], "approve": T["post_approve"], "approve_similarity": T["post_sim_button"], "edit": T["post_edit_fix"], "publish": T["pg_btn_publish"],
                 "merge_check": T["pg_btn_merge_check"], "deploy": T["pg_btn_deploy"], "legacy": T["pg_btn_legacy"], "settings": T["pg_go_settings"], "record": T["post_record"], "copy_all": "전체 복사",
                 "bg_approve": T["bg_approve"], "bg_save": T["bg_save"], "bg_review": T["bg_review_again"]}
        for step in ("approve", "similarity", "blocked_fix", "publish", "merge", "deploy", "legacy", "record", "bg_approve", "bg_save", "bg_stale", "bg_lost", "bg_failed"):
            action = fr.STEPS[step][1]
            self.assertTrue(action, step)
            self.assertIn(f"'{names[action]}'", T[fr.STEPS[step][0]], f"{step}: 문장에 단추 '{names[action]}' 이 없다")
        self.assertIn(f"'{T['post_review_start']}'", T["flow_next_review_start"], "첫 검토는 단추가 '검토 시작' 이다")
        self.assertIn(f"'{T['bg_review_start']}'", T["flow_next_bg_review"], "Blogger 첫 검토 단추는 'Blogger 용으로 검토 시작' 이다")
        for step in ("review_lost", "review_stale", "failed"):
            self.assertIn(f"'{T['post_review_again']}'", T[fr.STEPS[step][0]], step)
        self.assertIn(f"'{T['post_copied']}'", T["flow_next_copy"], "복사한 뒤 눌러야 하는 단추 이름")
        self.assertIn("'전체 복사'", T["flow_next_copy"])
        self.assertIn(f"'{T['pg_btn_abandon']}'", T["flow_next_limit"], "병합 기다리는 글이 가득이면 포기 단추 이름을 알려 준다")
        self.assertIn(f"'{T['post_retry']}'", T["flow_next_copy_missing"], "패키지를 못 읽었을 때의 단추는 '다시 시도'")


class ActionTableTest(unittest.TestCase):
    QT = "\n".join(path.read_text(encoding="utf-8") for path in sorted((UI / "qt").glob("*.py")) if not path.name.startswith("flow_"))

    def test_every_call_target_is_a_method_the_shell_really_has_and_never_starts_a_job_or_calls_a_provider(self):
        for name, action in fr.ACTIONS.items():
            with self.subTest(action=name):
                if action.mode == "call":
                    self.assertRegex(self.QT, rf"def {action.target}\(self", "셸에 없는 메서드를 부르는 단추")
                    self.assertFalse(action.target.startswith(("start_", "provider", "_")), action.target)
                    self.assertNotIn("provider", action.target)
                else:
                    self.assertEqual(action.mode, "goto")
                    self.assertIn(f'"{action.target}"', self.QT, "카드에 없는 단추 열쇠로 데려가는 단추")

    def test_the_table_names_the_expected_buttons_and_sources(self):
        self.assertEqual({name: (action.source, action.mode, action.target) for name, action in fr.ACTIONS.items()}, {
            "review": ("panel", "call", "post_review"), "approve": ("panel", "call", "post_approve"), "approve_similarity": ("panel", "call", "post_approve_similarity"), "edit": ("fix", "call", "post_edit_open"),
            "publish": ("area", "call", "pages_publish"), "merge_check": ("area", "call", "pages_merge_check"), "deploy": ("area", "call", "pages_deploy"), "legacy": ("area", "call", "pages_legacy"),
            "settings": ("area", "call", "pages_go_settings"), "blogs": ("nav", "call", "post_go_blogs"), "copy_all": ("package", "call", "post_copy"), "record": ("package", "call", "post_record"),
            "bg_review": ("card", "goto", "bg:review"), "bg_approve": ("card", "goto", "bg:approve"), "bg_save": ("card", "goto", "bg:save")})

    def test_the_buttons_that_write_ask_first_in_the_real_flow_and_the_bar_never_skips_that(self):
        """올리기·승인·되돌리기는 눌러도 확인창이 먼저 뜬다 — 고정 줄은 셸의 같은 메서드를 부를 뿐이라 그 확인창을 건너뛸 길이 없다(`*_confirmed` 메서드는 표에 없다)."""
        for action in fr.ACTIONS.values():
            self.assertFalse(action.target.endswith(("_confirmed", "_start", "_cancel")), action.target)


    def test_the_profile_step_points_at_the_review_button(self):
        """'프로필 없음' 안내의 단추는 검토 단추다 — 등록 없이도 기본값으로 검토·복사가 되므로 블로그 관리로 보내지 않는다. 블로그 관리 이동 단추는 Blogger 번호 없음 안내가 계속 쓴다."""
        self.assertEqual(fr.STEPS["profile"], ("flow_next_profile", "review"))
        action = fr.ACTIONS["blogs"]
        self.assertEqual((action.source, action.mode, action.target, action.args), ("nav", "call", "post_go_blogs", ()))
        self.assertEqual(T["flow_go_blogs"], "블로그 관리로 가기")
        for status in (st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.PUBLISH_FAILED):
            self.assertEqual(fr.step_for(NAVER, status, ctx(profile=True)), "profile", status)


class RowPhraseTest(unittest.TestCase):
    def test_all_untouched_platforms_say_start_the_review(self):
        self.assertEqual(fr.row_phrase([("github_pages", st.NOT_STARTED), ("naver_a", st.NOT_STARTED), ("naver_b", st.NOT_STARTED)]), "다음 할 일: 검토 시작")

    def test_untouched_platforms_do_not_hide_the_work_of_a_started_one(self):
        self.assertEqual(fr.row_phrase([("github_pages", st.MERGE_PENDING), ("naver_a", st.NOT_STARTED)]), "다음 할 일: 병합 확인")
        self.assertEqual(fr.row_phrase([("github_pages", st.NOT_STARTED), ("naver_a", st.READY_TO_COPY)]), "다음 할 일: 복사해서 붙여 넣기")

    def test_more_than_one_started_platform_names_the_first_and_counts_the_rest(self):
        self.assertEqual(fr.row_phrase([("github_pages", st.APPROVED), ("naver_a", st.COPY_COMPLETED), ("naver_b", st.NOT_STARTED)]), "다음 할 일: GitHub 에 올리기 외 1곳")
        self.assertEqual(fr.row_phrase([("github_pages", st.PUSHED), ("naver_a", st.REVIEW_REQUIRED), ("naver_b", st.PUBLISH_FAILED)]), "다음 할 일: 공개 주소 확인 외 2곳")

    def test_a_finished_platform_is_not_counted_and_all_finished_says_nothing_to_do(self):
        self.assertEqual(fr.row_phrase([("github_pages", st.PUBLISHED), ("naver_a", st.REVIEW_REQUIRED)]), "다음 할 일: 결과 읽고 승인하기")
        self.assertEqual(fr.row_phrase([("github_pages", st.PUBLISHED), ("naver_a", st.PUBLISHED_MANUAL), ("naver_b", st.NOT_STARTED)]), "다음 할 일: 할 일 없음")
        self.assertEqual(fr.row_phrase([("naver_a", st.PUBLISHED_MANUAL)]), "다음 할 일: 할 일 없음")

    def test_a_failed_platform_says_review_again_and_a_blogger_or_unknown_entry_says_nothing(self):
        self.assertEqual(fr.row_phrase([("naver_b", st.PUBLISH_FAILED)]), "다음 할 일: 다시 검토")
        self.assertEqual(fr.row_phrase([]), "")
        self.assertEqual(fr.row_phrase(None), "")
        self.assertEqual(fr.row_phrase([("blogger_en", st.APPROVED)]), "", "Blogger 상태는 목록 카드에 없다")
        self.assertEqual(fr.row_phrase([("mystery", st.APPROVED), ("github_pages", "NOPE")]), "")

    def test_every_state_of_every_listed_platform_gives_one_short_phrase(self):
        for (family, status), row in fr.ROWS.items():
            if family not in fr.LISTED:
                continue
            platform = "github_pages" if family == PAGES else "naver_a"
            line = fr.row_phrase([(platform, status)])
            self.assertEqual(line, f"다음 할 일: {T[row.phrase]}")
            self.assertLessEqual(len(line), 24, "카드 한 줄에 들어가는 짧은 구절")

    class Open:
        def __init__(self, push, site):
            self.pages_push, self.pages_site = push, site

    def test_a_closed_switch_makes_the_phrase_say_the_feature_is_off_instead_of_promising_a_button(self):
        """목록 카드가 'GitHub 에 올리기' 를 약속하는데 상세의 고정 줄은 '꺼져 있어요' 라고 하던 틈 — 스위치가 닫힌 플랫폼은 할 일로 세지 않는다."""
        off = T["flow_row_next"].format(phrase=T["flow_row_off"])
        closed, push_only, site_only, opened = self.Open(False, False), self.Open(True, False), self.Open(False, True), self.Open(True, True)
        gates = {st.APPROVED: "push", st.COMMITTED: "push", st.MERGE_PENDING: "push", st.PUSHED: "site"}
        for status, gate in gates.items():
            on = {"push": (push_only, opened), "site": (site_only, opened)}[gate]
            for world in (closed, push_only, site_only, opened):
                line = fr.row_phrase([("github_pages", status)], world)
                if world in on:
                    self.assertEqual(line, fr.row_phrase([("github_pages", status)]), (status, "스위치가 열려 있으면 원래 구절"))
                else:
                    self.assertEqual(line, off, (status, "스위치가 닫혀 있으면 꺼짐"))
        for status in (st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.PUBLISHED, st.PUBLISH_FAILED):
            self.assertEqual(fr.row_phrase([("github_pages", status)], closed), fr.row_phrase([("github_pages", status)]), (status, "스위치와 상관없는 상태는 그대로"))
        for status in (st.READY_TO_COPY, st.COPY_COMPLETED, st.PUBLISHED_MANUAL):
            self.assertEqual(fr.row_phrase([("naver_a", status)], closed), fr.row_phrase([("naver_a", status)]), (status, "네이버는 스위치와 상관없다"))

    def test_a_platform_that_is_off_is_not_counted_as_more_work_and_off_beats_done_but_never_real_work(self):
        closed = self.Open(False, False)
        off = T["flow_row_next"].format(phrase=T["flow_row_off"])
        self.assertEqual(fr.row_phrase([("github_pages", st.MERGE_PENDING), ("naver_a", st.COPY_COMPLETED)], closed), "다음 할 일: 발행 주소 기록", "꺼진 쪽은 세지 않고 할 수 있는 일만 보인다")
        self.assertEqual(fr.row_phrase([("github_pages", st.APPROVED), ("naver_a", st.PUBLISHED_MANUAL)], closed), off, "끝난 것과 꺼진 것만 있으면 '꺼짐'")
        self.assertEqual(fr.row_phrase([("github_pages", st.APPROVED), ("naver_a", st.READY_TO_COPY), ("naver_b", st.COPY_COMPLETED)], closed), "다음 할 일: 복사해서 붙여 넣기 외 1곳")
        self.assertEqual(fr.row_phrase([("github_pages", st.APPROVED), ("naver_a", st.READY_TO_COPY)], self.Open(True, True)), "다음 할 일: GitHub 에 올리기 외 1곳", "열려 있으면 둘 다 센다")
        self.assertLessEqual(len(off), 24)


class AfterTextTest(unittest.TestCase):
    class Open:
        def __init__(self, push, site):
            self.pages_push, self.pages_site = push, site

    CLOSED, OPENED, SITE_ONLY = Open(False, False), Open(True, True), Open(False, True)
    MESSAGE = {"committed": T["flow_after_committed"], "merge_pending": T["flow_after_merge_pending"], "pushed": T["flow_after_pushed"], "off": T["flow_after_off"], "pushed_off": T["flow_after_pushed_off"],
               "published": T["flow_after_published"], "failed": T["flow_after_failed"]}

    def test_the_states_this_card_can_still_change_have_no_fixed_note(self):
        for family, status in ((PAGES, st.NOT_STARTED), (PAGES, st.DRAFT_GENERATED), (PAGES, st.REVIEW_REQUIRED), (PAGES, st.APPROVED), (NAVER, st.NOT_STARTED), (NAVER, st.REVIEW_REQUIRED), (NAVER, st.READY_TO_COPY),
                               (NAVER, st.COPY_COMPLETED)):
            for opened in (self.CLOSED, self.OPENED):
                self.assertEqual(fr.after_text(family, status, opened), "", (family, status))

    def test_each_state_that_the_card_no_longer_changes_says_the_truth_of_that_state_in_both_worlds(self):
        m = self.MESSAGE
        cases = {(PAGES, st.COMMITTED): (m["committed"], m["off"]), (PAGES, st.MERGE_PENDING): (m["merge_pending"], m["off"]), (PAGES, st.PUSHED): (m["pushed"], m["pushed_off"]),
                 (PAGES, st.PUBLISHED): (m["published"], m["published"]), (PAGES, st.PUBLISH_FAILED): (m["failed"], m["failed"]), (NAVER, st.PUBLISH_FAILED): (m["failed"], m["failed"]),
                 (NAVER, st.PUBLISHED_MANUAL): (T["post_review_after_done"], T["post_review_after_done"])}
        for (family, status), (opened_text, closed_text) in cases.items():
            with self.subTest(state=(family, status)):
                self.assertEqual(fr.after_text(family, status, self.OPENED), opened_text)
                self.assertEqual(fr.after_text(family, status, self.CLOSED), closed_text)

    def test_the_deploy_check_depends_only_on_the_site_switch_and_the_rest_only_on_the_push_switch(self):
        self.assertEqual(fr.after_text(PAGES, st.PUSHED, self.SITE_ONLY), self.MESSAGE["pushed"])
        self.assertEqual(fr.after_text(PAGES, st.MERGE_PENDING, self.SITE_ONLY), self.MESSAGE["off"])
        self.assertEqual(fr.after_text(PAGES, st.COMMITTED, self.SITE_ONLY), self.MESSAGE["off"])

    def test_a_state_the_table_does_not_know_for_that_family_gets_a_plain_fact_not_a_promise(self):
        self.assertEqual(fr.after_text(NAVER, st.PUSHED, self.OPENED), T["flow_after_other"])
        self.assertEqual(fr.after_text(PAGES, st.DRAFT_SAVED, self.CLOSED), T["flow_after_other"])

    def test_the_old_sentence_about_the_next_step_opening_later_never_comes_out_of_the_table(self):
        retired = T["post_review_after_note"]
        for family, status in ALL_STATES:
            for opened in (self.CLOSED, self.OPENED, self.SITE_ONLY):
                self.assertNotEqual(fr.after_text(family, status, opened), retired, (family, status))
        self.assertEqual(fr.RETIRED, ("post_review_after_note",))
        self.assertIn("다음 단계에서 열려요", retired, "낡은 문장이 맞는지(이 시험이 가리키는 문장)")

    def test_the_failed_note_names_the_real_review_button(self):
        self.assertIn(f"'{T['post_review_again']}'", T["flow_after_failed"])
        self.assertNotIn(f"'{T['pg_btn_publish']}'", T["flow_after_off"], "꺼짐 문장은 단추 이름이 아니라 기능이 꺼져 있다고 말한다")


class ClaimsTest(unittest.TestCase):
    class World:
        def __init__(self, push, site, draft=True):
            self.pages_push, self.pages_site, self.blogger_draft = push, site, draft

    WORLDS = {"closed": World(False, False, False), "open": World(True, True, True), "push_only": World(True, False), "site_only": World(False, True)}

    def test_every_claim_key_is_a_text_and_equal_texts_have_the_same_claim(self):
        by_text = {}
        for key in fr.CLAIMS:
            self.assertIn(key, T, key)
            by_text.setdefault(T[key], []).append(key)
        for text, keys in by_text.items():
            if len(keys) > 1:
                for family, status in ALL_STATES:
                    for world in self.WORLDS.values():
                        self.assertEqual({fr.CLAIMS[key](family, status, world) for key in keys}, {fr.CLAIMS[keys[0]](family, status, world)}, keys)

    def test_a_table_text_is_found_as_the_whole_sentence_and_a_text_that_merely_starts_with_it_is_not(self):
        # 처음에는 '같거나 표의 글로 시작하면' 그 문장이었다(접두어 일치) — 참인 실패·거절 알림이 가려질 수 있어 글 전체가 같을 때만으로 바꿨다(자세한 짝·소스 훑기는 `test_ui_flow_claims.py`).
        for key in fr.CLAIMS:
            if "{" in T[key]:
                continue
            found = fr.claim_key(T[key])
            self.assertIsNotNone(found, key)
            self.assertEqual(T[found], T[key], key)
            self.assertIsNone(fr.claim_key(T[key] + " 덧붙인 말이에요."), f"{key}: 표의 글로 시작만 하는 글은 그 문장이 아니다")
        self.assertEqual(fr.claim_key(T["bg_saved_done"] + " " + T["bg_saved_notes"]), fr.claim_key(T["bg_saved_done"]), "저장 알림 뒤에 정해 둔 덧붙임이 붙은 글은 그 저장 문장이다")
        self.assertIsNone(fr.claim_key(T["bg_saved_done"] + " 참고할 일이 있어요."), "정해 두지 않은 덧붙임은 받지 않는다")
        self.assertIsNone(fr.claim_key(""))
        self.assertIsNone(fr.claim_key(None))
        self.assertIsNone(fr.claim_key("올리지 못했어요. 인터넷 연결을 확인해 주세요."), "상태를 말하지 않는 글은 표에 없다")
        self.assertIsNone(fr.claim_key(T["pg_fail_merge_limit"]), "병합 한도 실패 알림은 '병합을 기다리는 글이 이미 …' 안내가 아니다(접두어 일치가 이 알림을 가렸다)")

    def test_the_hand_written_truth_table_for_the_notices_the_old_screen_left_stale(self):
        open_, closed = self.WORLDS["open"], self.WORLDS["closed"]
        ok = fr.claim_ok
        # 승인했어요(열린 월드) — 승인됨에서만 참이고 올린 뒤에는 거짓(U-09)
        self.assertTrue(ok(T["post_done_approved_open"], PAGES, st.APPROVED, open_))
        for status in (st.MERGE_PENDING, st.PUSHED, st.PUBLISHED, st.PUBLISH_FAILED, st.REVIEW_REQUIRED, st.COMMITTED):
            self.assertFalse(ok(T["post_done_approved_open"], PAGES, status, open_), status)
        self.assertFalse(ok(T["post_done_approved_open"], PAGES, st.APPROVED, closed), "닫힌 월드에서는 다른 문장이다")
        self.assertTrue(ok(T["post_done_approved"], PAGES, st.APPROVED, closed))
        self.assertFalse(ok(T["post_done_approved"], PAGES, st.APPROVED, open_))
        self.assertTrue(ok(T["post_done_approved"], NAVER, st.READY_TO_COPY, open_))
        self.assertFalse(ok(T["post_done_approved"], NAVER, st.COPY_COMPLETED, open_))
        # 병합 확인 — 공개 주소 확인 단추가 있는 월드에서만 그 단추를 부른다
        self.assertTrue(ok(T["pg_merge_done"], PAGES, st.PUSHED, open_))
        self.assertFalse(ok(T["pg_merge_done"], PAGES, st.PUSHED, closed))
        self.assertTrue(ok(T["flow_notice_merge_done_off"], PAGES, st.PUSHED, closed))
        self.assertFalse(ok(T["flow_notice_merge_done_off"], PAGES, st.PUSHED, open_))
        self.assertFalse(ok(T["pg_merge_done"], PAGES, st.PUBLISHED, open_))
        # 포기·옛 기록 되돌리기 — 실패 상태에서만 참(구역이 없는 상태라 윗 알림이 말한다)
        self.assertTrue(ok(T["pg_done_abandoned"], PAGES, st.PUBLISH_FAILED, closed))
        self.assertFalse(ok(T["pg_done_abandoned"], PAGES, st.MERGE_PENDING, open_))
        self.assertTrue(ok(T["pg_done_legacy"], PAGES, st.PUBLISH_FAILED, open_))
        # 올렸어요(결과 카드) — 병합 기다림에서만
        self.assertTrue(ok(T["pg_result_text"], PAGES, st.MERGE_PENDING, open_))
        self.assertFalse(ok(T["pg_result_text"], PAGES, st.PUSHED, open_))
        self.assertFalse(ok(T["pg_result_text"], PAGES, st.MERGE_PENDING, closed))
        # 상태를 말하지 않는 글은 늘 참이다(실패 안내 등)
        self.assertTrue(ok("올리지 못했어요. 인터넷 연결을 확인해 주세요.", PAGES, st.PUBLISHED, closed))
        # 낡은 문장은 어느 곳에서도 참이 아니다
        for family, status in ALL_STATES:
            self.assertFalse(ok(T["post_review_after_note"], family, status, open_), (family, status))

    def test_the_merge_done_sentence_is_rewritten_to_a_button_less_one_where_the_deploy_check_is_off(self):
        self.assertEqual(fr.notice_text(T["pg_merge_done"], self.WORLDS["open"]), T["pg_merge_done"])
        self.assertEqual(fr.notice_text(T["pg_merge_done"], self.WORLDS["closed"]), T["flow_notice_merge_done_off"])
        self.assertEqual(fr.notice_text(T["pg_merge_done"], self.WORLDS["push_only"]), T["flow_notice_merge_done_off"])
        self.assertEqual(fr.notice_text("다른 글", self.WORLDS["closed"]), "다른 글")
        self.assertNotIn(f"‘{T['pg_btn_deploy']}’", T["flow_notice_merge_done_off"], "단추가 없는 월드의 문장은 그 단추를 누르라고 하지 않는다")
        self.assertIn(f"‘{T['pg_btn_deploy']}’", T["pg_merge_done"], "단추가 있는 월드의 문장은 그 단추 이름이 실제 글자와 같다")

    def test_the_card_notes_and_the_blocked_review_notice_are_true_only_where_they_belong(self):
        """검토 카드 안의 고정 안내(`_AFTER`)와 '막힌 항목이 있어요' 알림도 문장 표에 있다 — 통합 시험(`test_ui_flow_view.py`)이 모든 상태·월드에서 이 문장들이 어긋나지 않음을 본다."""
        ok, open_, closed, push_only, site_only = fr.claim_ok, self.WORLDS["open"], self.WORLDS["closed"], self.WORLDS["push_only"], self.WORLDS["site_only"]
        for text, family, status, true_in, false_in in (
                (T["flow_after_committed"], PAGES, st.COMMITTED, (open_, push_only), (closed, site_only)), (T["flow_after_merge_pending"], PAGES, st.MERGE_PENDING, (open_, push_only), (closed, site_only)),
                (T["flow_after_pushed"], PAGES, st.PUSHED, (open_, site_only), (closed, push_only)), (T["flow_after_pushed_off"], PAGES, st.PUSHED, (closed, push_only), (open_, site_only)),
                (T["flow_after_off"], PAGES, st.MERGE_PENDING, (closed, site_only), (open_, push_only)), (T["flow_after_off"], PAGES, st.COMMITTED, (closed, site_only), (open_, push_only)),
                (T["flow_after_published"], PAGES, st.PUBLISHED, (open_, closed), ()), (T["flow_after_failed"], PAGES, st.PUBLISH_FAILED, (open_, closed), ()),
                (T["flow_after_failed"], NAVER, st.PUBLISH_FAILED, (open_, closed), ()), (T["post_review_after_done"], NAVER, st.PUBLISHED_MANUAL, (open_, closed), ()),
                (T["flow_notice_review_blocked"], PAGES, st.REVIEW_REQUIRED, (open_, closed), ()), (T["flow_notice_review_blocked"], NAVER, st.REVIEW_REQUIRED, (open_, closed), ())):
            for world in true_in:
                self.assertTrue(ok(text, family, status, world), (text, family, status))
            for world in false_in:
                self.assertFalse(ok(text, family, status, world), (text, family, status))
        for text, family, status in ((T["flow_after_published"], NAVER, st.PUBLISHED_MANUAL), (T["flow_after_published"], PAGES, st.PUSHED), (T["flow_after_failed"], PAGES, st.MERGE_PENDING),
                                     (T["post_review_after_done"], PAGES, st.PUBLISHED), (T["flow_notice_review_blocked"], PAGES, st.APPROVED), (T["flow_after_committed"], NAVER, st.READY_TO_COPY)):
            for world in self.WORLDS.values():
                self.assertFalse(ok(text, family, status, world), (text, family, status))
        self.assertEqual(fr.claim_key(T["flow_notice_review_blocked"]), "flow_notice_review_blocked")

    def test_every_status_claiming_sentence_is_true_in_at_least_one_state_and_false_in_another_except_the_retired_one(self):
        for key, claim in fr.CLAIMS.items():
            truths = {claim(family, status, world) for family, status in ALL_STATES for world in self.WORLDS.values()}
            if key in fr.RETIRED:
                self.assertEqual(truths, {False}, key)
            else:
                self.assertEqual(truths, {True, False}, f"{key}: 어느 상태에서도 거짓이거나 참인 문장이라 표에 둘 이유가 없다")


class FlowTextRulesTest(unittest.TestCase):
    KNOWN_SLOTS = {"stage", "channel", "next", "name", "phrase", "n"}

    def test_every_key_is_in_the_merged_table_with_the_prefix_and_nothing_else_has_it(self):
        self.assertTrue(all(key.startswith("flow_") for key in flow_text.FLOW_T))
        self.assertEqual({key for key in T if key.startswith("flow_")}, set(flow_text.FLOW_T), "`flow_` 열쇠는 이 문구 파일 하나에서만 온다")
        for key, value in flow_text.FLOW_T.items():
            self.assertIs(T[key], value)

    def test_no_sentence_promises_results_or_shows_codes_wave_marks_addresses_or_double_braces(self):
        for key, value in flow_text.FLOW_T.items():
            with self.subTest(key=key):
                self.assertTrue(value.strip())
                for word in FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotIn(chr(0x7E), value)
                self.assertNotIn("://", value)
                self.assertNotIn("{{", value)
                self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
                self.assertNotRegex(value, r"Traceback|Exception|Error\b")

    def test_no_text_picks_a_particle_by_the_ending_of_a_value_and_every_slot_is_a_known_plain_name(self):
        pattern = re.compile("[}]([’”']?)( ?)(으로|로|은|는|이|가|을|를|과|와|이나|나|이라|라|이에요|예요)(?![가-힣])")
        for key, value in flow_text.FLOW_T.items():
            with self.subTest(key=key):
                self.assertIsNone(pattern.search(value))
                fields = {name for _lit, name, spec, conv in string.Formatter().parse(value) if name}
                self.assertLessEqual(fields, self.KNOWN_SLOTS)
                for _lit, name, spec, conv in string.Formatter().parse(value):
                    if name:
                        self.assertFalse(spec or conv, "자리표는 이름만(서식 지정 없음)")

    def test_a_fixed_step_sentence_has_no_slot_and_the_framing_texts_have_the_slots_the_view_fills(self):
        for step, (text_key, _action) in fr.STEPS.items():
            self.assertNotIn("{", T[text_key], step)
        self.assertEqual({name for _l, name, _s, _c in string.Formatter().parse(T["flow_bar_a11y"]) if name}, {"channel", "stage", "next"})
        self.assertEqual({name for _l, name, _s, _c in string.Formatter().parse(T["flow_row_next_more"]) if name}, {"phrase", "n"})
        self.assertEqual({name for _l, name, _s, _c in string.Formatter().parse(T["flow_row_next"]) if name}, {"phrase"})
        self.assertEqual({name for _l, name, _s, _c in string.Formatter().parse(T["flow_stages_a11y"]) if name}, {"channel"})

    NOT_TEXT = frozenset({"flow_bar", "flow_stage", "flow_state"})                   # 글이 아니라 이름인 것들 — 셸의 속성 이름(`flow_bar`)과 단계 배지에 다는 Qt 속성 이름(`flow_stage`·`flow_state`). 죽은 글 검사는 그대로다

    def test_every_text_is_used_somewhere_other_than_its_own_file_and_every_flow_key_the_sources_name_exists(self):
        used_text = "\n".join(path.read_text(encoding="utf-8") for path in UI.rglob("*.py") if path.name != "flow_text.py")
        named = set(re.findall(r'["\'](flow_[a-z0-9_]+)["\']', used_text))
        keys = set(flow_text.FLOW_T)
        self.assertEqual(sorted(named - keys - self.NOT_TEXT), [], "소스가 부르는데 문구표에 없는 글")
        self.assertEqual(sorted(keys - named), [], "죽은 글")

    def test_the_sentences_are_easy_korean_and_short_enough_for_a_one_line_bar_that_wraps(self):
        for step, (text_key, _action) in fr.STEPS.items():
            self.assertLessEqual(len(T[text_key]), 110, step)
        for key in flow_text.FLOW_T:
            if key.startswith("flow_stage_") and not key.endswith("_a11y"):
                self.assertLessEqual(len(T[key]), 10, key)
        for word in ("PR", "브랜치", "커밋", "푸시", "API", "토큰", "OAuth", "main"):
            for key, value in flow_text.FLOW_T.items():
                self.assertNotIn(word, value, key)

class WordingFixesTest(unittest.TestCase):
    """문구 정정(점검 U-11, 결정 D-1084)을 못박는다 — 화면에 없는 '다시 만들기' 를 가리키던 Pages 안내가 실제 단추의 글자를 말한다. 이 시험이 없으면 옛 문장으로 되돌려도 어느 시험도 빨개지지 않았다(변이 M15)."""
    CORRECTED = ("pg_aban_body", "pg_done_abandoned", "pg_legacy_note", "pg_legacy_body", "pg_done_legacy", "pg_fail_diverged", "pg_fail_push_refused", "pg_fail_content_changed")
    REMAKE = "다시 만들"
    QUOTE_OPEN, QUOTE_CLOSE = "‘", "’"                                          # ‘ ’ — 안내가 단추 이름을 감싸는 따옴표

    def test_the_eight_corrected_pages_sentences_name_the_real_review_again_button_between_quotes(self):
        label = T["post_review_again"]                                                   # 글 검토 카드의 실제 단추 글자
        for key in self.CORRECTED:
            with self.subTest(key=key):
                self.assertIn(self.QUOTE_OPEN + label + self.QUOTE_CLOSE, T[key], "실제 단추 이름을 따옴표로 감싸 말한다")
                self.assertNotIn(self.REMAKE, T[key], "화면에 없는 '다시 만들기' 를 가리키지 않는다")

    def test_no_review_pages_blogger_or_flow_sentence_tells_the_user_to_make_the_post_again(self):
        """글 검토·Pages·Blogger·진행 안내의 모든 글 — 다시 만드는 단추는 초안·사진 쪽에만 있고(그쪽 열쇠는 이 검사 밖) 글 검토에는 없다."""
        checked = [key for key in T if key.startswith(("pg_", "bg_", "post_", "flow_"))]
        self.assertGreater(len(checked), 300, "검사 범위가 너무 좁아졌다")
        self.assertEqual([key for key in checked if self.REMAKE in str(T[key])], [])

    def test_every_quoted_button_name_in_the_corrected_sentences_is_a_real_label_or_a_status_word(self):
        real = {T["post_review_again"], T["pg_btn_legacy"]}
        status_words = {"실패"}                                                             # 단추가 아니라 상태 이름(서비스 상태 글자)
        for key in self.CORRECTED:
            with self.subTest(key=key):
                for name in re.findall(self.QUOTE_OPEN + "([^" + self.QUOTE_CLOSE + "]+)" + self.QUOTE_CLOSE, T[key]):
                    self.assertIn(name, real | status_words, f"따옴표로 감싼 '{name}' 이 실제 단추 글자도 상태 이름도 아니다")



if __name__ == "__main__":
    unittest.main()
