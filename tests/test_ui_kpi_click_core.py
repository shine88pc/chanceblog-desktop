"""홈 KPI 카드 클릭 이동의 순수 시험 — 카드 열쇠 → 화면 열쇠·주제 후보 거르기(`ui/core/board_view.py`·`ui/core/app_state.py`)를 PySide6 없이 못박는다.

2026-12-29 운영자 요청(총괄 경유): 홈 상단 KPI 카드 4개(`sum_topics` 추천 주제 · `sum_done` 작성 완료 · `sum_pub` 발행 완료 · `sum_ideas` 저장된 아이디어)를 누르면 해당 메뉴/탭으로 옮긴다.
  · 추천 주제 → 주제 후보(`topics`) 탭 · 작성 완료 → 글 검토(`posts`) 탭 · 발행 완료 → 발행 기록(`history`) 메뉴 · 저장된 아이디어 → 주제 후보의 `보류` 거르기
  · 가는 곳은 홈 뷰모델 딕셔너리에 싣지 않는다(뷰모델은 글이고 화면 이동은 화면 틀의 몫 — UI-C1d, D-201). `kpi_target`·`AppState.kpi_go_target` 이 정한다.
  · 주제 후보로 가는 카드는 남은 거르기를 먼저 푼다 — 카드가 센 수는 거르기와 상관없는 전체 수라서.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from chanceblog_desktop.content import candidates as legacy  # noqa: E402
from chanceblog_desktop.ui.core import app_state, board_view, candidates as cands, services, text  # noqa: E402
from chanceblog_desktop.ui.core.candidates_view import CandidatesController  # noqa: E402


def state_with_fake_candidates():
    state = app_state.AppState(services.FakeHomeProvider())
    provider = cands.FakeCandidatesProvider()
    state.candidates.apply_loaded(provider.load_candidates(lambda *a: None, lambda: False))
    return state


class KpiTargetMapTest(unittest.TestCase):
    def test_each_card_points_at_the_tab_or_screen_its_name_speaks_of(self):
        self.assertEqual(board_view.kpi_target("topics"), {"screen": "topics", "reset_filters": True, "status": None})
        self.assertEqual(board_view.kpi_target("done"), {"screen": "posts", "reset_filters": False, "status": None})
        self.assertEqual(board_view.kpi_target("pub"), {"screen": "history", "reset_filters": False, "status": None})
        self.assertEqual(board_view.kpi_target("ideas"), {"screen": "topics", "reset_filters": True, "status": legacy.HOLD})

    def test_every_destination_is_a_real_screen_and_the_tabs_are_todays_tabs(self):
        screens = {key: board_view.kpi_target(key)["screen"] for key in board_view.KPI_TARGETS}
        self.assertEqual(set(screens), {"topics", "done", "pub", "ideas"})
        self.assertTrue(set(screens.values()) <= set(app_state.SCREENS))                      # 모두 실제 화면 열쇠다
        today_tabs = [tab for tab, _label in app_state.MENU_TABS["today"]]
        self.assertIn(screens["topics"], today_tabs)                                          # 추천 주제 → 오늘 할 일의 주제 후보 탭
        self.assertIn(screens["done"], today_tabs)                                            # 작성 완료 → 오늘 할 일의 글 검토 탭
        self.assertEqual(app_state.menu_for_screen(screens["pub"]), "history")               # 발행 완료 → 발행 기록 메뉴
        self.assertEqual(screens["ideas"], screens["topics"])                                 # 저장된 아이디어 → 주제 후보(보류 거르기)

    def test_a_target_is_a_copy_and_an_unknown_key_has_none(self):
        target = board_view.kpi_target("topics")
        target["screen"] = "settings"
        self.assertEqual(board_view.kpi_target("topics")["screen"], "topics")
        for bad in ("", "unknown", None, "sum_topics"):
            self.assertIsNone(board_view.kpi_target(bad), repr(bad))

    def test_the_four_kpi_cards_carry_a_readable_hint_and_no_route_values(self):
        data = services.FakeHomeProvider().load_home(lambda *a: None, lambda: False)
        kpis = board_view.build_board_view(data, "normal")["kpi"]
        self.assertEqual([item["hint"] for item in kpis], [text.T["kpi_hint_topics"], text.T["kpi_hint_done"], text.T["kpi_hint_pub"], text.T["kpi_hint_ideas"]])
        for item in kpis:
            self.assertTrue(item["hint"].strip(), item["key"])
            for banned in text.FORBIDDEN + ("검색량", "문서 수"):
                self.assertNotIn(banned, item["hint"], item["key"])
            for gone in ("go", "route", "target", "nav", "link", "url"):
                self.assertNotIn(gone, item, item["key"])                                        # 가는 곳은 뷰모델에 싣지 않는다(D-201)
        self.assertEqual(board_view.kpi_vm("unknown", "sum_topics", 1, "value")["hint"], "")        # 모르는 열쇠에는 힌트가 없다
        self.assertEqual([board_view.kpi_vm(key, "sum_" + key, None, "before_count")["hint"] for key in ("topics", "done", "pub", "ideas")],
                         [text.T["kpi_hint_topics"], text.T["kpi_hint_done"], text.T["kpi_hint_pub"], text.T["kpi_hint_ideas"]])   # 값이 없는 카드에도 같은 힌트


class KpiGoTargetTest(unittest.TestCase):
    def test_done_and_pub_only_pick_their_screen_and_leave_the_candidate_filters_alone(self):
        state = state_with_fake_candidates()
        state.candidates.channel, state.candidates.status, state.candidates.band, state.candidates.cluster, state.candidates.query = "naver_a", legacy.HOLD, "high", "local-ai", "예시"
        self.assertEqual((state.kpi_go_target("done"), state.kpi_go_target("pub")), ("posts", "history"))
        self.assertEqual((state.page, state.candidates.channel, state.candidates.status, state.candidates.query), ("home", "naver_a", legacy.HOLD, "예시"))       # 화면은 옮기지 않고 거르기도 그대로다

    def test_topics_clears_every_filter_and_ideas_leaves_only_the_hold_filter(self):
        state = state_with_fake_candidates()
        state.candidates.channel, state.candidates.status, state.candidates.band, state.candidates.cluster, state.candidates.query = "naver_a", legacy.REVIEW, "high", "local-ai", "예시"
        self.assertEqual(state.kpi_go_target("topics"), "topics")
        self.assertEqual((state.candidates.channel, state.candidates.status, state.candidates.band, state.candidates.cluster, state.candidates.query), ("all", "all", "all", "all", ""))
        self.assertEqual(state.page, "home")                                                     # 옮기는 일은 화면 틀(shell.go)이 한다

        state.candidates.channel, state.candidates.status, state.candidates.band, state.candidates.cluster, state.candidates.query = "naver_a", legacy.SELECTED, "high", "local-ai", "예시"
        self.assertEqual(state.kpi_go_target("ideas"), "topics")
        self.assertEqual((state.candidates.channel, state.candidates.band, state.candidates.cluster, state.candidates.query), ("all", "all", "all", ""))
        self.assertEqual(state.candidates.status, legacy.HOLD)                                   # 저장된 아이디어 = 보류 후보만
        view = state.candidates_view()
        active = [chip["key"] for chip in view["filters"]["status"] if chip["active"]]
        self.assertEqual(active, [legacy.HOLD])
        self.assertTrue(view["filters"]["active"])
        self.assertTrue(state.candidates.found())
        self.assertTrue(all(row.candidate.work_status == legacy.HOLD for row in state.candidates.found()))       # 보이는 후보도 모두 보류다

    def test_an_unknown_key_changes_nothing(self):
        state = state_with_fake_candidates()
        state.candidates.status, state.candidates.query = legacy.REVIEW, "예시"
        self.assertIsNone(state.kpi_go_target("sum_ideas"))
        self.assertEqual((state.page, state.candidates.status, state.candidates.query), ("home", legacy.REVIEW, "예시"))

    def test_the_filter_change_does_not_write_anything(self):
        """거르기 맞추기는 파일에 닿지 않는다 — 가짜 공급자의 쓰기 메서드는 하나도 불리지 않는다."""
        state = state_with_fake_candidates()
        provider = state.candidates_provider
        provider.calls.clear()
        state.kpi_go_target("topics")
        state.kpi_go_target("ideas")
        self.assertEqual(provider.calls, [])

    def test_before_the_candidates_are_loaded_the_idea_target_still_keeps_the_hold_filter(self):
        state = app_state.AppState(services.FakeHomeProvider())
        self.assertEqual(state.candidates.data, None)
        self.assertEqual(state.kpi_go_target("ideas"), "topics")
        self.assertEqual(state.candidates.status, legacy.HOLD)
        controller = CandidatesController(cands.FakeCandidatesProvider(), state.runner)
        controller.status = legacy.HOLD
        controller.apply_loaded(cands.FakeCandidatesProvider().load_candidates(lambda *a: None, lambda: False))
        self.assertEqual(controller.status, legacy.HOLD)                                          # 읽기가 끝나도 보류 거르기는 남는다


if __name__ == "__main__":
    unittest.main()
