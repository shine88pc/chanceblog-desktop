"""글 검토 진행 안내(FLOW 갈래, 결정 D-1080 이후)의 화면 값 시험 — 운영자가 누르는 길 그대로 **진짜 컨트롤러 셋**을 움직여(`ui_flow_support.Walker`: 가져오기 → 검토 → 막힘 → 고치기 → 승인 → 올리기 → 병합 기다림 →
병합 확인 → 공개 확인 → (실패·포기·옛 기록 정리)) 고정 줄·윗 알림·검토 카드의 고정 안내·Pages 구역·Blogger 카드가 **한꺼번에** 말하는 것을 본다. 결과를 직접 대입하지 않는다.

  · `PagesPathTest`·`NaverPathTest`·`BloggerPathTest` — 길 한 걸음마다 (지금 단계·다음 할 일 갈래·단추·윗 알림)을 손으로 적은 값과 견주고, 같은 화면에 서로 어긋나는 문장이 없는지(`contradictions`)·문장이 부른 단추 이름이 화면에 있는 켜진 단추인지(`dead_references`)를 본다.
  · `EveryStateEveryWorldTest` — 상태 기계의 모든 칸(Pages 9·Blogger 7·네이버 7) × 검토 결과·연결·막힘의 모습 × 열림의 모든 갈림(월드 6)을 만들어 표(`flow_rules`)가 가리킨 갈래와 손으로 적은 기대가 같은지, 어긋나는 문장이 0인지, 단추 글이 실제 단추 글인지를 본다.
    새 상태가 생기면 이 시험의 '모든 칸을 덮는다' 가 빨개진다.
  · `NoticePlumbingTest` — 새 쓰기가 시작되면 지난 알림이 세 곳에서 모두 걷히고, 실패 알림은 어떤 상태에서도 가려지지 않는다.
  · `BarBehaviourTest` — 글 고치기 중(단추 없음)·검토 도는 중·다른 일 도는 중(단추 꺼짐과 이유)·목록과 글 읽는 중의 모습.
  · `ListCardTest` — 글 목록 카드의 '다음 할 일' 구절이 월드와 어긋나지 않는다(스위치가 닫혔으면 없는 단추를 약속하지 않는다).
  · `DeadEndViewTest` — 막다른 길 정리의 뷰모델 쪽(홈 서랍의 진짜 단추 하나·켜짐과 까닭이 후보 목록을 읽은 정도에 맞음, 발행 기록 줄의 `글 열기` 와 NAV 가 따로 두는 글과 같은 값).
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import ui_flow_support as s  # noqa: E402
from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import flow_rules as fr, post_rules as rules  # noqa: E402
from chanceblog_desktop.ui.core.pages import PagesFailure  # noqa: E402
from chanceblog_desktop.ui.core.posts import PostFailure  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

# 단계 이름·단추 글의 열쇠 — 실제 글 표(`T`)에서 읽는다(손으로 옮겨 적지 않는다)
STAGE = {key: T["flow_stage_" + key] for key in ("review", "approve", "upload", "merge", "public", "draft", "public_out", "copy", "published_out", "all_done")}
# 갈래 → 그 갈래의 단추가 베끼는 **이미 있는 단추의 실제 글자**(검토 카드·Pages 구역·복사 패키지 카드·Blogger 카드의 글 열쇠). 갈래가 새로 생기면 `test_the_table_of_button_texts_covers_every_step_with_a_button` 이 빨개진다.
ACTION_TEXT = {"review_start": T["post_review_start"], "review_lost": T["post_review_again"], "review_stale": T["post_review_again"], "failed": T["post_review_again"], "approve": T["post_approve"],
               "similarity": T["post_sim_button"], "blocked_fix": T["post_edit_fix"], "publish": T["pg_btn_publish"], "merge": T["pg_btn_merge_check"], "deploy": T["pg_btn_deploy"], "legacy": T["pg_btn_legacy"],
               "connect": T["pg_go_settings"], "profile": (T["post_review_start"], T["post_review_again"]), "copy": T["post_pkg_copy_all"], "record": T["post_record"], "bg_review": T["bg_review_start"], "bg_stale": T["bg_review_again"], "bg_lost": T["bg_review_again"],
               "bg_approve": T["bg_approve"], "bg_blocked": T["bg_review_again"], "bg_save": T["bg_save"], "bg_save_blog_id": T["flow_go_blogs"], "bg_failed": T["bg_review_again"]}


def action_text(flow):
    return flow["action"]["text"] if flow["action"] else None


class PathCase(unittest.TestCase):
    """길 시험의 공통 — 한 걸음의 화면을 보고 손으로 적은 값과 견준다."""

    def step(self, w, label, *, stage, step, action, notice=None, after=None, same=None):
        """`stage` 는 지금 단계 이름, `step` 은 다음 할 일 갈래, `action` 은 단추 글(없으면 None), `notice` 는 윗 알림의 글(없으면 None), `after` 는 검토 카드 고정 안내의 글('' 은 없음),
        `same` 이 `area` 나 `bg` 면 그 쪽 알림과 윗 알림이 **같은 글**이어야 한다(U-09: 윗 알림과 아래 구역이 같은 사실을 말한다)."""
        seen = w.see()
        flow = seen.view["flow"]
        self.assertEqual(flow["mode"], "full", label)
        self.assertEqual((flow["stage_now"], flow["step"], action_text(flow)), (stage, step, action), label)
        top = seen.view["notice"]
        self.assertEqual(top["text"] if top else None, notice, label)
        if after is not None:
            self.assertEqual(seen.view["detail"]["review"]["panel"]["after"], after, label)
        if same == "area":
            self.assertIsNotNone(seen.area, label)
            self.assertEqual(seen.area["notice"]["text"] if seen.area["notice"] else None, notice, f"{label}: 윗 알림과 Pages 구역 알림이 다르다")
        if same == "result":
            self.assertEqual(seen.area["result"]["text"] if seen.area and seen.area["result"] else None, notice, f"{label}: 윗 알림과 Pages 결과 카드가 다르다")
        if same == "bg":
            self.assertEqual(seen.card["notice"]["text"] if seen.card and seen.card["notice"] else None, notice, f"{label}: 윗 알림과 Blogger 카드 알림이 다르다")
        self.assertEqual(s.contradictions(seen, w.world()), [], label)
        self.assertEqual(s.dead_references(seen), [], label)
        return seen


class PagesPathTest(PathCase):
    def test_the_whole_path_from_import_to_a_public_address_in_the_open_world(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            w.import_post()
            self.step(w, "가져옴", stage=STAGE["review"], step="review_start", action=T["post_review_start"], notice=T["post_im_done"].format(title="가져온 글"))
            self.assertEqual(w.review(s.PAGES_KEY, s.RAW_BLOCK), "started")
            seen = self.step(w, "검토: 막힘", stage=STAGE["review"], step="blocked_fix", action=T["post_edit_fix"], notice=T["flow_notice_review_blocked"])
            self.assertEqual(seen.view["notice"]["level"], "warning")
            self.assertEqual((seen.view["flow"]["action"]["mode"], seen.view["flow"]["action"]["target"], seen.view["flow"]["action"]["args"]), ("call", "post_edit_open", ["body_start"]))
            self.assertEqual(w.edit_open(), "started")
            seen = self.step(w, "고치는 중", stage=STAGE["review"], step="editing", action=None)
            self.assertIsNone(seen.area, "글을 고치는 동안 Pages 구역은 그려지지 않는다")
            self.assertIsNone(seen.card, "글을 고치는 동안 Blogger 카드는 그려지지 않는다")
            self.assertEqual(w.edit_cancel(), "closed")
            self.step(w, "고치기 취소", stage=STAGE["review"], step="blocked_fix", action=T["post_edit_fix"], notice=None)
            self.assertEqual(w.review(s.PAGES_KEY, s.RAW_OK), "started")
            self.step(w, "검토: 통과", stage=STAGE["review"], step="approve", action=T["post_approve"], notice=T["post_done_review"])
            self.assertEqual(w.approve(), "started")
            seen = self.step(w, "승인", stage=STAGE["upload"], step="publish", action=T["pg_btn_publish"], notice=T["post_done_approved_open"], after="")
            self.assertEqual([item["name"] for item in seen.area["buttons"]], ["publish"])
            self.assertEqual(w.pages_publish(), "started")
            self.step(w, "올림(병합 기다림)", stage=STAGE["merge"], step="merge", action=T["pg_btn_merge_check"], notice=T["pg_result_text"], after=T["flow_after_merge_pending"], same="result")
            self.assertEqual(w.pages_merge_check(), "started")
            self.step(w, "병합 확인: 아직", stage=STAGE["merge"], step="merge", action=T["pg_btn_merge_check"], notice=T["pg_merge_not_yet"], after=T["flow_after_merge_pending"], same="area")
            w.pages_provider.merged.add(w.project_id)
            self.assertEqual(w.pages_merge_check(), "started")
            self.step(w, "병합 확인: 합쳐짐", stage=STAGE["public"], step="deploy", action=T["pg_btn_deploy"], notice=T["pg_merge_done"], after=T["flow_after_pushed"], same="area")
            self.assertEqual(w.pages_deploy(), "started")
            self.step(w, "공개 확인", stage=STAGE["all_done"], step="published", action=None, notice=T["pg_deploy_done"], after=T["flow_after_published"], same="area")

    def test_the_old_sentence_that_said_nothing_was_uploaded_is_gone_once_the_post_is_uploaded(self):
        """U-09 — 승인 뒤 '아직 아무 곳에도 올라가지 않았어요' 가 올린 뒤에도 윗 알림에 남던 틈."""
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            w.import_post()
            w.review(s.PAGES_KEY, s.RAW_OK)
            w.approve()
            self.assertEqual(w.see().view["notice"]["text"], T["post_done_approved_open"])
            w.pages_publish()
            for label, run in (("올린 직후", lambda: None), ("병합 확인 뒤", w.pages_merge_check), ("다시 읽은 뒤", w.reload_detail)):
                run()
                shown = [text for _place, text in s.shown_texts(w.see())]
                self.assertNotIn(T["post_done_approved_open"], shown, label)
                self.assertNotIn(T["post_review_after_note"], shown, label)

    def test_giving_up_on_the_merge_leaves_guidance_in_the_failed_state_and_the_real_button_is_named(self):
        """실패 상태는 Pages 구역이 없다(`area_view` 가 None) — 포기 결과는 윗 알림이 말하고 고정 줄이 '다시 검토' 로 데려간다. 낡은 '다시 만들어' 는 없다."""
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            w.import_post()
            w.review(s.PAGES_KEY, s.RAW_OK)
            w.approve()
            w.pages_publish()
            self.assertEqual(w.pages_abandon(), "started")
            seen = self.step(w, "포기", stage=STAGE["review"], step="failed", action=T["post_review_again"], notice=T["pg_done_abandoned"], after=T["flow_after_failed"])
            self.assertIsNone(seen.area, "실패 상태에는 구역이 없다")
            self.assertEqual(seen.view["flow"]["tone"], "warn")
            self.assertEqual(seen.view["flow"]["action"]["target"], "post_review")
            self.assertNotIn("다시 만들어", " ".join(text for _place, text in s.shown_texts(seen)))
            self.assertEqual(w.review(s.PAGES_KEY, s.RAW_OK), "started")
            self.step(w, "다시 검토", stage=STAGE["review"], step="approve", action=T["post_approve"], notice=T["post_done_review"])
            self.assertIsNone(w.state.pages.notice, "새 쓰기가 시작되면 Pages 쪽 지난 알림도 걷힌다")
            self.assertEqual(w.approve(), "started")
            self.step(w, "다시 승인", stage=STAGE["upload"], step="publish", action=T["pg_btn_publish"], notice=T["post_done_approved_open"])

    def test_cleaning_up_an_old_local_record_ends_in_the_same_failed_guidance(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.put(s.PAGES_KEY, st.COMMITTED, pid)
            w.open(pid)
            seen = self.step(w, "옛 기록", stage=STAGE["upload"], step="legacy", action=T["pg_btn_legacy"], notice=None, after=T["flow_after_committed"])
            self.assertEqual([item["name"] for item in seen.area["buttons"]], ["legacy"])
            self.assertEqual(w.pages_legacy(), "started")
            seen = self.step(w, "되돌림", stage=STAGE["review"], step="failed", action=T["post_review_again"], notice=T["pg_done_legacy"], after=T["flow_after_failed"])
            self.assertIsNone(seen.area)

    def test_the_closed_world_stops_at_a_plain_sentence_and_offers_no_button_to_upload(self):
        with s.world(*s.WORLDS["closed"]):
            w = s.Walker()
            w.import_post()
            w.review(s.PAGES_KEY, s.RAW_OK)
            w.approve()
            seen = self.step(w, "승인(닫힘)", stage=STAGE["upload"], step="publish_off", action=None, notice=T["post_done_approved"])
            self.assertNotIn(T["pg_btn_publish"], s.visible_buttons(seen))
            self.assertEqual(seen.view["flow"]["next"], T["flow_next_publish_off"])

    def test_a_world_where_only_the_deploy_check_is_open_keeps_the_connection_unread_and_says_so(self):
        """공개 확인 스위치만 열린 월드 — 연결 정보를 읽는 길(`PagesController.start_load`)이 올리기 스위치에 매여 있어 연결이 '읽는 중' 에 머문다(이전부터 — 구역도 같은 모습). 고정 줄은 그 사실을 그대로 말한다."""
        with s.world(*s.WORLDS["site"]):
            w = s.Walker()
            pid = w.add_post()
            w.put(s.PAGES_KEY, st.PUSHED, pid)
            w.open(pid)
            seen = self.step(w, "병합됨(공개 확인만 열림)", stage=STAGE["public"], step="reading", action=None, notice=None)
            self.assertEqual(seen.view["flow"]["next"], T["flow_next_reading"])


class NaverPathTest(PathCase):
    def test_the_whole_path_from_import_to_a_recorded_address(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            w.import_post()
            w.state.posts.select_platform(s.NAVER_A)
            self.step(w, "네이버 칩", stage=STAGE["review"], step="review_start", action=T["post_review_start"], notice=None)
            self.assertEqual(w.review(s.NAVER_A), "started")
            self.step(w, "검토", stage=STAGE["review"], step="approve", action=T["post_approve"], notice=T["post_done_review"])
            self.assertEqual(w.approve(), "started")
            seen = self.step(w, "승인", stage=STAGE["copy"], step="copy", action=T["post_pkg_copy_all"], notice=T["post_done_approved"])
            self.assertEqual((seen.view["flow"]["action"]["target"], seen.view["flow"]["action"]["args"]), ("post_copy", ["all"]))
            self.assertEqual(w.copied(), "started")
            self.step(w, "복사함", stage=STAGE["published_out"], step="record", action=T["post_record"], notice=T["post_done_copied"])
            self.assertEqual(w.copied(False), "started")
            self.step(w, "복사 표시 취소", stage=STAGE["copy"], step="copy", action=T["post_pkg_copy_all"], notice=T["post_done_uncopied"])
            self.assertEqual(w.copied(), "started")
            self.assertEqual(w.record(), "started")
            self.step(w, "주소 기록", stage=STAGE["all_done"], step="naver_done", action=None, notice=T["post_done_recorded"], after=T["post_review_after_done"])

    def test_a_blocked_naver_review_after_similarity_offers_the_stronger_approval(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.open(pid, platform=s.NAVER_A)
            w.review(s.NAVER_A)
            w.state.posts.select_platform(s.NAVER_B)
            w.review(s.NAVER_B)
            seen = self.step(w, "많이 비슷함", stage=STAGE["review"], step="similarity", action=T["post_sim_button"], notice=T["flow_notice_review_blocked"])
            self.assertEqual(seen.view["flow"]["action"]["target"], "post_approve_similarity")
            self.assertEqual(w.approve(similarity=True), "started")
            self.step(w, "알고도 승인", stage=STAGE["copy"], step="copy", action=T["post_pkg_copy_all"], notice=T["post_done_approved_similarity"])


class BloggerPathTest(PathCase):
    def test_the_bar_follows_the_blogger_slot_once_the_card_is_touched_and_goes_back_when_a_chip_is_pressed(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.open(pid)
            seen = self.step(w, "열림(Pages 칩)", stage=STAGE["review"], step="review_start", action=T["post_review_start"], notice=None)
            self.assertEqual(seen.view["flow"]["family"], st.PAGES)
            w.bg_slot(s.BLOG_EN)
            seen = self.step(w, "Blogger 칸", stage=STAGE["review"], step="bg_review", action=T["bg_review_start"], notice=None)
            self.assertEqual((seen.view["flow"]["channel"], seen.view["flow"]["family"]), (rules.platform_name(s.BLOG_EN), st.BLOGGER))
            self.assertEqual((seen.view["flow"]["action"]["mode"], seen.view["flow"]["action"]["target"]), ("goto", "bg:review"))
            self.assertEqual(w.bg_review(), "started")
            self.step(w, "Blogger 검토", stage=STAGE["review"], step="bg_approve", action=T["bg_approve"], notice=T["bg_review_done"], same="bg")
            self.assertEqual(w.bg_approve(), "started")
            self.step(w, "Blogger 승인", stage=STAGE["draft"], step="bg_save", action=T["bg_save"], notice=T["bg_approve_done"], same="bg")
            self.assertEqual(w.bg_save(), "started")
            saved = w.see().view["notice"]["text"]
            self.assertTrue(saved.startswith(T["bg_saved_done"]), "저장 알림은 표의 글 + 정해 둔 덧붙임이다")
            self.step(w, "Blogger 초안 저장", stage=STAGE["public_out"], step="bg_saved", action=None, notice=saved, same="bg")
            w.state.posts.select_platform(s.PAGES_KEY)
            seen = w.see()
            self.assertEqual((seen.view["flow"]["family"], seen.view["flow"]["step"]), (st.PAGES, "review_start"), "칩을 누르면 고정 줄은 그 칩으로 돌아간다")
            self.assertEqual(s.contradictions(seen, w.world()), [])

    def test_a_blogger_card_that_is_not_drawn_does_not_take_over_the_bar(self):
        """Blogger 로그인 문이 닫힌 월드에는 카드가 없다 — 칸을 눌러도(컨트롤러 값은 바뀌어도) 고정 줄은 고른 칩을 따라간다."""
        with s.world(*s.WORLDS["closed"]):
            w = s.Walker()
            pid = w.add_post()
            w.open(pid)
            w.bg_slot(s.BLOG_EN)
            seen = self.step(w, "닫힘", stage=STAGE["review"], step="review_start", action=T["post_review_start"], notice=None)
            self.assertEqual(seen.view["flow"]["family"], st.PAGES)
            self.assertIsNone(seen.card)

    def test_closing_the_post_lets_go_of_the_blogger_slot_the_bar_followed(self):
        """Blogger 카드를 만져 줄이 그 칸을 따라가던 글을 닫았다 다시 열면 줄은 고른 칩(Pages)의 것으로 돌아와 있다 — 따라가기는 글과 함께 놓인다(`AppState._drop_resume` 의 `flow.reset`)."""
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.open(pid)
            w.bg_slot(s.BLOG_EN)
            self.assertEqual(w.see().view["flow"]["family"], st.BLOGGER, "카드를 만졌으니 줄은 Blogger 칸을 따라간다")
            self.assertEqual(w.state.posts.close_post(), pid)
            w.open(pid)
            seen = w.see()
            self.assertEqual((seen.view["flow"]["family"], seen.view["flow"]["step"]), (st.PAGES, "review_start"), "다시 열면 줄은 칩의 것이다")


class EveryStateEveryWorldTest(unittest.TestCase):
    _CELLS = {}
    # 이 시험의 칸으로 못 닿는 갈래 → 그 갈래를 보는 시험(`BarBehaviourTest`) — 시험 이름이 사라지면 아래 시험이 빨개진다
    ELSEWHERE = {"editing": "test_editing_shows_one_plain_sentence_and_no_button", "review_running": "test_a_review_in_flight_shows_a_waiting_sentence_and_no_button",
                 "bg_save_blog_id": "test_a_missing_blogger_number_points_to_blog_management_with_a_button"}

    @classmethod
    def observed(cls, family):
        """`family` 의 모든 장면 × 모든 월드를 만들어 본 사실만 모은다(같은 프로세스에서 한 번만 — 화면 값 자체는 쥐지 않는다)."""
        if family not in cls._CELLS:
            cells = []
            for scenario in s.scenarios():
                if scenario.family != family:
                    continue
                for world_name, names in s.WORLDS.items():
                    flags = s.flags_of(names)
                    with s.world(*names):
                        w = s.Walker(**scenario.walker)
                        scenario.build(w)
                        seen, opened = w.see(), w.world()
                        w.read_list()
                        row = next((item for item in w.state.posts.data.rows if item.project_id == w.project_id), None)
                        line = next((item["next_line"] for item in w.state.posts_view()["list"]["rows"] if item["id"] == w.project_id), "")
                    flow = seen.view["flow"]
                    cells.append({"name": scenario.name, "world": world_name, "flow_family": flow["family"], "status": flow["status"], "step": flow["step"], "want": scenario.expect(flags), "action": flow["action"],
                                  "contradictions": s.contradictions(seen, opened), "dead": s.dead_references(seen), "list_line": line, "started": sum(1 for _key, status in (row.statuses if row else ()) if status != st.NOT_STARTED)})
            cls._CELLS[family] = cells
        return cls._CELLS[family]

    def assert_family(self, family):
        cells = self.observed(family)
        self.assertGreater(len(cells), 60, "장면 × 월드가 너무 적다 — 장면 표가 줄었다")
        for cell in cells:
            with self.subTest(scenario=cell["name"], world=cell["world"]):
                self.assertEqual(cell["step"], cell["want"], "표가 가리킨 갈래가 손으로 적은 기대와 다르다")
                self.assertEqual(cell["contradictions"], [], "같은 화면에 상태와 어긋나는 문장이 있다")
                self.assertEqual(cell["dead"], [], "문장이 부른 단추가 화면에 없거나 꺼져 있다")
                action = cell["action"]
                has_button = bool(fr.STEPS[cell["step"]][1])
                self.assertEqual(action is not None, has_button, "단추가 있어야 하는 갈래인지(표)와 실제 단추가 어긋난다")
                if action is not None:
                    expected = ACTION_TEXT[cell["step"]]
                    self.assertIn(action["text"], expected if isinstance(expected, tuple) else (expected,), "고정 줄 단추 글이 이미 있는 단추의 실제 글과 다르다")
                    self.assertEqual(action["mode"], fr.ACTIONS[fr.STEPS[cell["step"]][1]].mode)
                    self.assertEqual(action["target"], fr.ACTIONS[fr.STEPS[cell["step"]][1]].target)

    def test_every_pages_cell_in_every_world(self):
        self.assert_family(st.PAGES)

    def test_every_naver_cell_in_every_world(self):
        self.assert_family(st.NAVER)

    def test_every_blogger_cell_in_every_world(self):
        self.assert_family(st.BLOGGER)

    def test_the_list_card_and_the_bar_agree_about_what_is_switched_off(self):
        """목록 카드가 '없음(기능이 꺼져 있어요)' 를 말하는 때와 고정 줄이 꺼짐 갈래(`*_off`)인 때가 같다(글에 시작한 플랫폼이 하나뿐일 때) — 목록에서는 약속하고 상세에서는 꺼져 있다고 하던 틈."""
        off_steps = {"publish_off", "legacy_off", "merge_off", "deploy_off"}
        checked = 0
        for cell in self.observed(st.PAGES):
            if cell["started"] != 1 or cell["status"] not in (st.APPROVED, st.COMMITTED, st.MERGE_PENDING, st.PUSHED):
                continue
            with self.subTest(scenario=cell["name"], world=cell["world"]):
                checked += 1
                self.assertEqual(cell["list_line"] == T["flow_row_next"].format(phrase=T["flow_row_off"]), cell["step"] in off_steps, (cell["list_line"], cell["step"]))
        self.assertGreater(checked, 40)

    def test_the_scenarios_cover_every_cell_of_the_state_machine(self):
        """상태 기계의 칸(`st.FLOWS` — 가족 × 상태)마다 고정 줄이 그 칸을 보인 장면이 있다 — 새 상태가 생기면 장면을 더해야 한다."""
        seen = {(cell["flow_family"], cell["status"]) for family in (st.PAGES, st.NAVER, st.BLOGGER) for cell in self.observed(family)}
        expected = {(family, status) for family, flow in st.FLOWS.items() for status in flow}
        self.assertEqual(expected - seen, set(), "고정 줄이 보인 적 없는 상태가 있다 — 장면을 더해 주세요")
        self.assertEqual(seen - expected, set(), "상태 기계에 없는 칸을 장면이 만들었다")
        self.assertEqual(len(expected), 23)

    def test_every_next_step_of_the_table_is_reached_by_a_cell_or_has_its_own_named_test(self):
        reached = {cell["step"] for family in (st.PAGES, st.NAVER, st.BLOGGER) for cell in self.observed(family)}
        self.assertEqual(set(fr.STEPS) - reached - set(self.ELSEWHERE), set(), "어느 장면도 닿지 않고 따로 보는 시험도 없는 갈래가 있다")
        self.assertEqual(reached & set(self.ELSEWHERE), set(), "장면으로 닿는 갈래를 따로 보는 시험 목록에 두었다")
        for step, name in self.ELSEWHERE.items():
            self.assertIn(step, fr.STEPS)
            self.assertTrue(callable(getattr(BarBehaviourTest, name, None)), f"{step}: 시험 {name} 이 없다")

    def test_the_table_of_button_texts_covers_every_step_with_a_button(self):
        with_button = {step for step, (_sentence, button) in fr.STEPS.items() if button}
        self.assertEqual(with_button - set(ACTION_TEXT), set(), "단추가 있는 갈래인데 실제 단추 글 표에 없다")
        self.assertEqual(set(ACTION_TEXT) - with_button, set(), "단추가 없는 갈래가 단추 글 표에 있다")


class NoticePlumbingTest(unittest.TestCase):
    def test_a_new_write_clears_the_old_notice_in_all_three_places(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            w.import_post()
            state = w.state
            state.posts.notice = ("ok", "지난 글 검토 알림")
            state.pages.notice = ("ok", "지난 Pages 알림", w.project_id)
            state.blogger.post_notice = ("ok", "지난 Blogger 알림")
            self.assertTrue(state.posts.open_pages())
            status, job, _results = s.begin(state.posts.start_review, s.PAGES_KEY, s.RAW_OK)
            self.assertEqual(status, "started")
            job.join(s.WAIT_LIMIT)
            self.assertIsNone(state.posts.notice)
            self.assertIsNone(state.pages.notice)
            self.assertIsNone(state.blogger.post_notice)

    def test_a_failure_notice_is_shown_in_every_state_and_never_taken_for_a_state_sentence(self):
        """실패 수준 알림은 어떤 상태·월드에서도 윗 알림에 그대로 있다 — 실제 실패(가짜 공급자가 던진 거절)와 직접 둔 실패 알림 둘 다."""
        failure = PostFailure(T["post_fail_profile"], code="NAVER_PROFILE_MISSING", kind="profile")
        for world_name in ("closed", "open"):
            with s.world(*s.WORLDS[world_name]):
                for status in (st.NOT_STARTED, st.REVIEW_REQUIRED, st.APPROVED, st.MERGE_PENDING, st.PUSHED, st.PUBLISHED, st.PUBLISH_FAILED):
                    with self.subTest(world=world_name, status=status):
                        w = s.Walker()
                        pid = w.add_post()
                        w.put(s.PAGES_KEY, status, pid)
                        w.open(pid)
                        if status in rules.REVIEWABLE:
                            w.posts_provider.fail = {"review_post": failure}                       # 값 대화를 열어 둔 채 이유만 보이는 종류(input·check …)는 알림이 되지 않는다 — 알림이 되는 종류(profile)로
                            w.review(s.PAGES_KEY, s.RAW_OK)
                        else:
                            w.state.posts.notice = ("error", T["post_fail_profile"])
                        raised = w.state.posts.notice
                        self.assertEqual(raised[0], "error")
                        seen = w.see()
                        self.assertEqual(seen.view["notice"], {"level": "error", "text": raised[1]})
                        self.assertEqual(s.contradictions(seen, w.world()), [])

    def test_a_new_write_of_the_pages_or_the_blogger_controller_clears_the_old_notices_in_all_three_places_too(self):
        """진행 안내 문서의 '알림의 정직' 첫 줄('쓰기가 시작되면 세 곳의 지난 알림을 거둔다')은 글 검토의 쓰기만의 일이 아니다 — Pages 의 연결이 아닌 쓰기와 Blogger 의 쓰기도 같다(걸이는 `AppState` 한 줄이 컨트롤러 셋에 이어 준다)."""
        def start_pages(w):
            return s.begin(w.state.pages.start_merge_check, w.state.posts.detail)

        def start_blogger(w):
            w.bg_slot(s.BLOG_EN)
            return s.begin(w.state.blogger.start_review, "")

        with s.world(*s.WORLDS["open"]):
            for name, status, start in (("pages", st.MERGE_PENDING, start_pages), ("blogger", st.NOT_STARTED, start_blogger)):
                with self.subTest(write=name):
                    w = s.Walker()
                    pid = w.add_post()
                    w.put(s.PAGES_KEY, status, pid)
                    w.open(pid)
                    state = w.state
                    state.posts.notice = ("ok", "지난 글 검토 알림")
                    state.pages.notice = ("ok", "지난 Pages 알림", pid)
                    state.blogger.post_notice = ("ok", "지난 Blogger 알림")
                    code, job, _results = start(w)
                    self.assertEqual(code, "started")
                    job.join(s.WAIT_LIMIT)
                    self.assertEqual((state.posts.notice, state.pages.notice, state.blogger.post_notice), (None, None, None))

    def test_pressing_a_platform_chip_clears_the_old_top_notice(self):
        """다른 플랫폼의 일을 말하던 윗 알림은 칩을 누르면 거둔다(`chosen` 걸이)."""
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.open(pid)
            w.state.posts.notice = ("ok", "지난 글 검토 알림")
            self.assertTrue(w.state.posts.select_platform(s.NAVER_A))
            self.assertIsNone(w.state.posts.notice)

    def test_a_stale_sentence_is_dropped_instead_of_shown_when_the_state_moved_on(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            w.import_post()
            w.review(s.PAGES_KEY, s.RAW_OK)
            w.approve()
            self.assertEqual(w.see().view["notice"]["text"], T["post_done_approved_open"])
            w.pages_publish()
            w.state.posts.notice = ("ok", T["post_done_approved_open"])                # 낡은 문장이 어떤 길로든 다시 올라와도
            self.assertNotIn(T["post_done_approved_open"], [text for _place, text in s.shown_texts(w.see())], "올린 뒤에는 '아직 올라가지 않았어요' 를 내지 않는다")

    def test_a_sentence_that_is_no_longer_true_is_dropped_from_the_pages_area_too_while_a_true_one_stays(self):
        """윗 알림만이 아니다 — 아래 Pages 구역은 컨트롤러의 알림을 그대로 받으므로 걸이가 빠지면 지난 알림이 구역에 남는다(점검 U-09). 같은 글에 거짓 문장과 참인 문장을 차례로 놓는다."""
        cases = (
            (st.MERGE_PENDING, "pg_done_abandoned", "pg_merge_not_yet"),               # 병합을 기다리는 글 — '병합하지 않기로 해서 마쳤어요' 는 지나간 말
            (st.PUSHED, "pg_merge_not_yet", "pg_deploy_waiting"),                       # 올린 글 — '아직 병합되지 않았어요' 는 지나간 말
            (st.APPROVED, "pg_deploy_done", None),                                      # 승인만 한 글 — 공개됐다는 말은 거짓(참인 알림 짝은 없다)
        )
        with s.world(*s.WORLDS["open"]):
            for status, stale, true_key in cases:
                with self.subTest(status=status, stale=stale):
                    w = s.Walker()
                    pid = w.add_post()
                    w.put(s.PAGES_KEY, status, pid)
                    w.open(pid)
                    w.state.pages.notice = ("ok", T[stale], pid)
                    seen = w.see()
                    self.assertIsNotNone(seen.area, "이 상태에는 Pages 구역이 있다")
                    self.assertIsNone(seen.area["notice"], "지나간 문장이 구역에 남았다")
                    self.assertEqual(s.contradictions(seen, w.world()), [])
                    if true_key is not None:
                        w.state.pages.notice = ("ok", T[true_key], pid)
                        self.assertEqual(w.see().area["notice"], {"level": "ok", "text": T[true_key]}, "참인 문장은 그대로 보인다")

    def test_a_sentence_that_is_no_longer_true_is_dropped_from_the_blogger_card_too_while_a_true_one_stays(self):
        """Blogger 카드의 알림도 같다 — 윗 알림만 거르는 옛 모양이면 지난 알림이 카드에 남는다. 검토 중인 칸에 '저장했어요' 를 놓으면 가려지고 '검토를 마쳤어요' 는 남는다."""
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.put(s.BLOG_EN, st.REVIEW_REQUIRED, pid)
            w.open(pid)
            w.bg_slot(s.BLOG_EN)
            blogger = w.state.blogger
            blogger.post_notice = ("ok", T["bg_saved_done"])                            # '초안으로 저장했어요' — 저장한 칸에서만 참이다
            seen = w.see()
            self.assertIsNotNone(seen.card)
            self.assertEqual(seen.card["state"], "normal")
            self.assertIsNone(seen.card["notice"], "지나간 문장이 카드에 남았다")
            self.assertEqual(s.contradictions(seen, w.world()), [])
            blogger.post_notice = ("ok", T["bg_review_done"])                           # 검토 중인 칸에서는 참이다
            self.assertEqual(w.see().card["notice"], {"level": "ok", "text": T["bg_review_done"]}, "참인 문장은 그대로 보인다")

    def test_a_pages_failure_that_arrives_after_another_post_was_opened_never_reaches_the_other_posts_top_notice(self):
        """실패 수준 알림은 어떤 상태에서도 윗 알림을 통과하므로(위 시험) 글을 가르는 것은 알림이 달고 온 글 번호뿐이다 — 글 A 의 병합 확인이 실패로 끝나는 결과가 글 B 를 연 뒤에 도착해도 B 의 윗 알림은 비어 있다. B 에 대한 같은 알림이면 보인다(위 비어 있음이 '실패 문장은 어디서나 가려진다' 때문이 아님을 보인다)."""
        failure = PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            first, second = w.add_post("글 A"), w.add_post("글 B")
            w.put(s.PAGES_KEY, st.MERGE_PENDING, first)
            w.put(s.PAGES_KEY, st.MERGE_PENDING, second)
            w.open(first)
            w.pages_provider.fail["merge_check"] = failure
            code, job, results = s.begin(w.state.pages.start_merge_check, w.state.posts.detail)
            self.assertEqual(code, "started")
            job.join(s.WAIT_LIMIT)
            w.open(second)                                                                # 결과가 오기 전에 다른 글을 열었다
            self.assertEqual(w.state.posts.open_id, second)
            w.state.pages.apply_write_failed(results["failed"])                           # 이제 글 A 의 실패 결과가 도착한다
            level, text, project = w.state.pages.notice
            self.assertEqual((level, project), ("error", first), "알림은 글 A 의 것이다")
            seen = w.see()
            self.assertIsNone(seen.view["notice"], "글 B 의 윗 알림에 글 A 의 실패 문장이 새면 안 된다")
            self.assertNotIn(text, [shown for _place, shown in s.shown_texts(seen)])
            w.state.pages.notice = (level, text, second)                                  # 같은 알림이 글 B 의 것이면 보인다
            self.assertEqual(w.see().view["notice"], {"level": "error", "text": text})

    def test_a_pages_status_notice_of_one_post_never_reaches_another_posts_top_notice(self):
        """상태를 말하는(실패가 아닌) 알림도 글을 가른다 — 글 A 의 병합 확인이 '아직 병합 안 됨' 으로 끝난 알림은 글 B 를 연 뒤에도 B 의 윗 알림에 오르지 않는다. 그 문장은 B 의 상태(병합 기다림)에서도 참이므로
        가르는 것은 알림이 달고 온 글 번호뿐이다. 같은 알림이 글 B 의 것이면 보인다(위 비어 있음이 문장이 거짓이라서가 아님을 보인다)."""
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            first, second = w.add_post("글 A"), w.add_post("글 B")
            w.put(s.PAGES_KEY, st.MERGE_PENDING, first)
            w.put(s.PAGES_KEY, st.MERGE_PENDING, second)
            w.open(first, platform=s.PAGES_KEY)
            self.assertEqual(w.pages_merge_check(), "started")
            level, text, project = w.state.pages.notice
            self.assertEqual((text, project), (T["pg_merge_not_yet"], first), "전제 — 글 A 의 병합 확인이 '아직 병합 안 됨' 으로 끝났다")
            self.assertEqual(w.see().view["notice"]["text"], text, "전제 — 글 A 에서는 윗 알림이다")
            w.open(second, platform=s.PAGES_KEY)
            self.assertEqual(w.state.posts.open_id, second)
            self.assertEqual(w.state.pages.notice[2], first, "알림은 아직 글 A 의 것이다")
            seen = w.see()
            self.assertIsNone(seen.view["notice"], "글 B 의 윗 알림에 글 A 의 상태 문장이 새면 안 된다")
            self.assertNotIn(text, [shown for _place, shown in s.shown_texts(seen)])
            w.state.pages.notice = (level, text, second)                                    # 같은 알림이 글 B 의 것이면 보인다
            self.assertEqual(w.see().view["notice"]["text"], text)

    def test_the_pages_result_card_sentence_is_at_the_top_only_on_the_pages_chip(self):
        """올린 직후 Pages 는 알림 대신 결과 카드를 두고, 병합 기다리는 글의 결과 카드 문장이 같은 사실로 윗 알림이 된다 — Pages 칩에서만. 네이버 칩 화면에는 Pages 구역도 결과 카드도 없으므로 그 문장은 윗 알림에 오르지 않고,
        결과 카드를 지운 것이 아니라서 Pages 칩으로 돌아오면 다시 보인다."""
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            post = w.add_post("글 A")
            w.put(s.PAGES_KEY, st.APPROVED, post)
            w.put(s.NAVER_A, st.REVIEW_REQUIRED, post)
            w.open(post, platform=s.PAGES_KEY)
            self.assertEqual(w.pages_publish(), "started")
            self.assertIsNone(w.state.pages.notice, "전제 — 올린 직후에는 알림이 아니라 결과 카드다")
            self.assertEqual(w.state.pages.result["id"], post)
            expected = {"level": "ok", "text": T["pg_result_text"]}
            self.assertEqual(w.see().view["notice"], expected, "전제 — Pages 칩에서는 결과 카드 문장이 윗 알림이다")
            self.assertTrue(w.state.posts.select_platform(s.NAVER_A))
            seen = w.see()
            self.assertIsNone(seen.view["notice"], "네이버 칩 화면의 윗 알림에 Pages 결과 카드 문장이 남았다")
            self.assertNotIn(T["pg_result_text"], [shown for _place, shown in s.shown_texts(seen)])
            self.assertIsNotNone(w.state.pages.result, "결과 카드를 지운 것이 아니다")
            self.assertTrue(w.state.posts.select_platform(s.PAGES_KEY))
            self.assertEqual(w.see().view["notice"], expected, "Pages 칩으로 돌아오면 다시 보인다")

    def test_the_result_card_sentence_of_a_post_that_was_closed_never_reaches_the_top_notice_of_another_post_waiting_for_the_merge(self):
        """올린 글의 결과 카드 문장은 그 글의 윗 알림일 때만 오른다 — 글 A 를 올린 뒤 닫고 병합을 기다리는 글 B 를 열면 B 의 Pages 칩 윗 알림에 A 의 '올렸어요. 지금은 병합을 기다리는 중이고 아직 공개되지 않았어요.' 가 없다.
        결과 카드는 글을 닫아도 남고(지우지 않는다) 두 글이 같은 상태(병합 기다림)라서 그 문장이 B 에도 참으로 읽히므로 표의 판정으로는 가려지지 않는다 — 가르는 것은 카드가 달고 온 글 번호뿐이다. 글 A 를 다시 열면 보인다."""
        sentence = T["pg_result_text"]
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            first, second = w.add_post("글 A"), w.add_post("글 B")
            w.put(s.PAGES_KEY, st.APPROVED, first)
            w.put(s.PAGES_KEY, st.MERGE_PENDING, second)
            w.open(first, platform=s.PAGES_KEY)
            self.assertEqual(w.pages_publish(), "started")
            self.assertEqual(w.state.pages.result["id"], first, "전제 — 결과 카드는 글 A 의 것이다")
            self.assertIsNone(w.state.pages.notice, "전제 — 올린 직후에는 알림이 아니라 결과 카드다")
            self.assertEqual(w.see().view["notice"], {"level": "ok", "text": sentence}, "전제 — 글 A 의 Pages 칩에서는 결과 카드 문장이 윗 알림이다")
            self.assertEqual(w.state.posts.close_post(), first)
            w.open(second, platform=s.PAGES_KEY)
            self.assertEqual(w.state.posts.open_id, second)
            self.assertEqual(w.state.pages.result["id"], first, "결과 카드는 닫은 글 A 의 것으로 남아 있다(지우지 않았다)")
            seen = w.see()
            self.assertEqual(seen.detail.platform(s.PAGES_KEY).status, st.MERGE_PENDING, "전제 — 글 B 는 병합을 기다린다(같은 상태라 그 문장이 표의 판정으로는 가려지지 않는다)")
            self.assertIsNotNone(seen.area, "전제 — 글 B 의 Pages 칩에는 Pages 구역이 있다")
            self.assertIsNone(seen.view["notice"], "글 B 의 윗 알림에 글 A 의 '올렸어요' 문장이 새면 안 된다")
            self.assertNotIn(sentence, [shown for _place, shown in s.shown_texts(seen)], "글 B 의 화면 어디에도 글 A 의 결과 카드 문장이 없다")
            self.assertEqual((s.contradictions(seen, w.world()), s.dead_references(seen)), ([], []))
            self.assertEqual(w.state.posts.close_post(), second)
            w.open(first, platform=s.PAGES_KEY)
            self.assertEqual(w.see().view["notice"], {"level": "ok", "text": sentence}, "글 A 를 다시 열면 그 글의 윗 알림에는 다시 보인다")

    def check_pages_notice_waits_for_the_pages_chip(self, w, post, notice):
        """Pages 칩에서 윗 알림이 `notice` 일 때: 네이버 칩을 누르면(글을 닫았다 네이버 칩으로 다시 열어도) 윗 알림에서 빠지고(죽은 지시어·모순 0), 알림을 지운 것은 아니라서 Pages 칩으로 돌아오면 윗 알림도 구역도 그대로 말한다."""
        def on_naver(label):
            shown = w.see()
            self.assertEqual(shown.view["detail"]["review"]["panel"]["platform"], s.NAVER_A, label)
            self.assertIsNone(shown.view["notice"], f"{label}: Pages 구역이 없는 화면의 윗 알림에 Pages 알림이 남았다")
            self.assertNotIn(notice, [text for _place, text in s.shown_texts(shown)], label)
            self.assertEqual(s.dead_references(shown), [], label)
            self.assertEqual(s.contradictions(shown, w.world()), [], label)

        self.assertTrue(w.state.posts.select_platform(s.NAVER_A))
        on_naver("네이버 A 칩을 누른 뒤")
        self.assertEqual(w.state.pages.notice[1], notice, "알림을 지운 것이 아니라 화면에서만 뺐다")
        self.assertEqual(w.state.posts.close_post(), post)
        w.open(post, platform=s.NAVER_A)
        on_naver("글을 닫았다가 네이버 A 칩으로 다시 열었을 때")
        self.assertTrue(w.state.posts.select_platform(s.PAGES_KEY))
        seen = w.see()
        self.assertEqual(seen.view["notice"]["text"], notice, "Pages 칩으로 돌아오면 다시 보인다")
        self.assertEqual(seen.area["notice"]["text"], notice)
        self.assertEqual(s.dead_references(seen), [])

    def test_pressing_another_platform_chip_leaves_no_pages_area_sentence_at_the_top_but_does_not_erase_it(self):
        """윗 알림은 지금 화면에 구역이 있는 쪽의 알림만 보인다(문서의 알림의 정직 소절). Pages 칩에서 '병합 확인' 을 하면 윗 알림이 구역의 단추 '병합하지 않기로 했어요' 를 부르는데, 네이버 칩을 누르면 Pages 구역은 화면에서 사라진다 —
        고치기 전에는 그 알림이 남아 없는 단추를 가리켰다(칩을 누른 뒤에도, 글을 닫았다 네이버 칩으로 다시 열어도). 지금은 어느 쪽이든 윗 알림에 없고(죽은 지시어 0), 알림을 지운 것은 아니라서 Pages 칩으로 돌아오면 윗 알림도 구역도 그대로 말한다."""
        notice = T["pg_merge_not_yet"]
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            post = w.add_post("글 A")
            w.put(s.PAGES_KEY, st.MERGE_PENDING, post)
            w.put(s.NAVER_A, st.REVIEW_REQUIRED, post)
            w.open(post, platform=s.PAGES_KEY)
            self.assertEqual(w.pages_merge_check(), "started")
            self.assertIn(T["pg_btn_abandon"], s.quoted_names(notice), "전제 — 이 알림은 Pages 구역의 단추를 부른다")
            seen = w.see()
            self.assertEqual(seen.view["notice"]["text"], notice, "Pages 칩에서는 윗 알림이 보인다")
            self.assertEqual(seen.area["notice"]["text"], notice, "구역도 같은 알림을 보인다")
            self.assertEqual(s.dead_references(seen), [])
            self.check_pages_notice_waits_for_the_pages_chip(w, post, notice)

    def test_after_the_merge_is_confirmed_pressing_another_platform_chip_leaves_no_public_address_sentence_at_the_top(self):
        """병합 확인 뒤 길 — 병합 확인이 '합쳐짐' 으로 끝나면 윗 알림은 Pages 구역의 단추 '공개 주소 확인' 을 부른다. 네이버 칩을 누르면(글을 닫았다 네이버 칩으로 다시 열어도) 그 구역은 화면에 없으므로 윗 알림에서 빠지고(고치기 전에는
        그 단추를 가리키는 죽은 지시어가 남았다), Pages 칩으로 돌아오면 그대로 보인다. 위 시험과 같은 뿌리의 둘째 경로다."""
        notice = T["pg_merge_done"]
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            post = w.add_post("글 A")
            w.put(s.PAGES_KEY, st.MERGE_PENDING, post)
            w.put(s.NAVER_A, st.REVIEW_REQUIRED, post)
            w.pages_provider.merged.add(post)                                             # GitHub 에서 병합됨 — 병합 확인이 '합쳐짐' 으로 끝난다
            w.open(post, platform=s.PAGES_KEY)
            self.assertEqual(w.pages_merge_check(), "started")
            self.assertIn(T["pg_btn_deploy"], s.quoted_names(notice), "전제 — 이 알림은 Pages 구역의 단추 '공개 주소 확인' 을 부른다")
            seen = w.see()
            self.assertEqual(seen.view["flow"]["step"], "deploy", "전제 — 병합을 확인했으니 다음 일은 공개 주소 확인이다")
            self.assertEqual(seen.view["notice"]["text"], notice, "Pages 칩에서는 윗 알림이 보인다")
            self.assertEqual(s.dead_references(seen), [])
            self.check_pages_notice_waits_for_the_pages_chip(w, post, notice)

    def test_a_pages_result_that_arrives_after_the_chip_was_changed_waits_for_the_pages_chip(self):
        """결과가 오기 전에 다른 칩으로 옮겨 가도 같다 — 늦게 온 실패 알림도 Pages 구역이 없는 화면의 윗 알림에는 나오지 않고(그 알림이 부르는 곳이 화면에 없다) Pages 칩에서는 보인다. 실패 알림은 상태를 말하는 문장이
        아니라서 표의 판정으로는 가려지지 않으므로(위 시험) 가르는 것은 칩이다."""
        failure = PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            post = w.add_post("글 A")
            w.put(s.PAGES_KEY, st.MERGE_PENDING, post)
            w.open(post, platform=s.PAGES_KEY)
            w.pages_provider.fail["merge_check"] = failure
            code, job, results = s.begin(w.state.pages.start_merge_check, w.state.posts.detail)
            self.assertEqual(code, "started")
            job.join(s.WAIT_LIMIT)
            self.assertTrue(w.state.posts.select_platform(s.NAVER_A))                         # 결과가 오기 전에 칩을 바꿨다
            w.state.pages.apply_write_failed(results["failed"])
            level, text, project = w.state.pages.notice
            self.assertEqual((level, project), ("error", post), "알림은 이 글의 Pages 일이다")
            seen = w.see()
            self.assertIsNone(seen.view["notice"], "네이버 칩 화면의 윗 알림에는 나오지 않는다")
            self.assertNotIn(text, [shown for _place, shown in s.shown_texts(seen)])
            self.assertTrue(w.state.posts.select_platform(s.PAGES_KEY))
            self.assertEqual(w.see().view["notice"], {"level": "error", "text": text}, "Pages 칩에서는 실패 알림이 보인다")

    def test_a_pages_failure_that_a_new_write_on_another_chip_cleared_leaves_a_true_screen_and_the_same_button_brings_the_same_failure_back(self):
        """실패가 다른 칩에 있는 동안 도착했고 그 칩에서 새 쓰기를 시작하면 쓰기 시작 걸이가 Pages 알림을 거두므로 Pages 칩으로 돌아와도 그 실패 문장은 다시 보이지 않는다(칩을 누르는 것만으로는 지우지 않지만 새 쓰기는 지운다).
        그래도 화면은 거짓을 말하지 않는다 — 글은 올리기 전 상태(승인됨) 그대로이고, 줄은 'GitHub 에 올리기' 를 말하며, 올렸다는 말(결과 카드 문장·병합·공개 문장)은 어디에도 없다. 같은 단추를 다시 누르면 같은 원인이 남아 있어 같은 실패가 윗 알림에 다시 나온다."""
        failure = PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        success_sentences = [T[key] for key in ("pg_result_text", "pg_merge_done", "pg_merge_published", "pg_deploy_done")]
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            post = w.add_post("글 A")
            w.put(s.PAGES_KEY, st.APPROVED, post)
            w.open(post, platform=s.PAGES_KEY)
            pages, posts = w.state.pages, w.state.posts
            w.pages_provider.fail["publish"] = failure
            self.assertEqual(w.pages_plan("publish"), "started")
            self.assertIsNotNone(pages.publish_dialog(posts.detail, posts.data.rows), "전제 — 올리기 확인창이 열렸다")
            code, job, results = s.begin(pages.start_publish, posts.detail)
            self.assertEqual(code, "started")
            job.join(s.WAIT_LIMIT)
            self.assertTrue(posts.select_platform(s.NAVER_A))                                 # 결과가 오기 전에 네이버 칩으로 옮겨 갔다
            pages.apply_write_failed(results["failed"])                                       # 실패는 그 칩에 있는 동안 도착한다
            level, failure_text, project = pages.notice
            self.assertEqual((level, project), ("error", post), "전제 — 알림은 이 글의 올리기 실패다(칩을 옮긴 것만으로는 지워지지 않는다)")
            self.assertIsNone(w.see().view["notice"], "전제 — 네이버 칩 화면의 윗 알림에는 Pages 실패가 오르지 않는다")
            self.assertEqual(w.review(s.NAVER_A), "started")                                  # 그 칩에서 새 쓰기를 시작한다
            self.assertIsNone(pages.notice, "새 쓰기가 지난 Pages 알림을 거뒀다")
            self.assertTrue(posts.select_platform(s.PAGES_KEY))                               # Pages 칩으로 돌아온다
            seen = w.see()
            self.assertIsNone(seen.view["notice"], "거둔 실패 문장은 돌아와도 다시 보이지 않는다")
            self.assertEqual(seen.detail.platform(s.PAGES_KEY).status, st.APPROVED, "글은 올리기 전 상태 그대로다")
            flow = seen.view["flow"]
            self.assertEqual((flow["mode"], flow["step"], action_text(flow)), ("full", "publish", T["pg_btn_publish"]), "줄은 올리기를 말한다")
            self.assertIsNone(pages.result, "올린 적이 없으니 결과 카드도 없다")
            shown = [text for _place, text in s.shown_texts(seen)]
            for sentence in success_sentences:
                self.assertNotIn(sentence, shown, "올렸다는 말이 화면에 있으면 안 된다")
            self.assertEqual((s.contradictions(seen, w.world()), s.dead_references(seen)), ([], []))
            self.assertEqual(w.pages_publish(), "started")                                    # 같은 단추를 다시 누르면
            self.assertEqual(pages.notice, (level, failure_text, post), "같은 실패가 다시 나온다")
            seen = w.see()
            self.assertEqual(seen.view["notice"], {"level": "error", "text": failure_text})
            self.assertEqual(seen.detail.platform(s.PAGES_KEY).status, st.APPROVED)

    def test_a_blogger_notice_is_at_the_top_only_while_the_bar_follows_the_blogger_card(self):
        """Blogger 알림은 줄이 Blogger 카드를 따라갈 때만 윗 알림에 오른다 — 칩을 누르면 줄이 칩으로 돌아가고 다른 플랫폼의 일을 말하던 알림은 윗 알림에 남지 않는다(문서의 알림의 정직 소절). 카드 안의 알림은 그대로이고,
        카드를 다시 만지면 줄이 따라가며 윗 알림도 다시 보인다."""
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            post = w.add_post("글 B")
            w.open(post, platform=s.PAGES_KEY)
            w.bg_slot(s.BLOG_EN)
            self.assertEqual(w.bg_review(), "started")
            seen = w.see()
            self.assertEqual((seen.view["flow"]["family"], seen.view["notice"]["text"]), (st.BLOGGER, T["bg_review_done"]), "카드를 만져 줄이 따라가는 동안은 윗 알림이 보인다")
            self.assertTrue(w.state.posts.select_platform(s.NAVER_A))
            seen = w.see()
            self.assertEqual(seen.view["flow"]["family"], st.NAVER, "칩을 누르면 줄은 칩으로 돌아간다")
            self.assertIsNone(seen.view["notice"], "다른 플랫폼의 일을 말하던 Blogger 알림이 윗 알림에 남았다")
            self.assertEqual(seen.card["notice"]["text"], T["bg_review_done"], "카드 안의 알림은 그대로다")
            self.assertEqual(s.contradictions(seen, w.world()), [])
            w.bg_slot(s.BLOG_EN)                                                                # 카드를 다시 만졌다
            self.assertEqual(w.see().view["notice"]["text"], T["bg_review_done"], "줄이 다시 카드를 따라가면 윗 알림도 다시 보인다")

    def test_while_the_post_is_being_edited_only_the_review_notice_can_be_at_the_top(self):
        """글을 고치는 동안에는 Pages 구역도 Blogger 카드도 그려지지 않는다 — 그 구역들의 알림이 윗 알림에 남으면 화면에 없는 카드를 말하는 문장이 된다(고치기 전: Blogger 알림 '검토를 마쳤어요 …' 가 표의 판정으로 '모순').
        알림은 지우지 않으므로 고치기를 마치면(취소) 다시 보인다. 같은 일은 Pages 알림에도 있다."""
        failure = PagesFailure(T["pg_fail_repo_invalid"], code="PAGES_LOCAL_REPO_INVALID", kind="fix_setup")
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            post = w.add_post("글 B")
            w.open(post, platform=s.PAGES_KEY)
            self.assertEqual(w.bg_review(), "started")
            self.assertEqual(w.see().view["notice"]["text"], T["bg_review_done"], "전제 — 고치기 전에는 Blogger 알림이 윗 알림이다")
            self.assertEqual(w.edit_open(), "started")
            seen = w.see()
            self.assertEqual(seen.view["flow"]["step"], "editing")
            self.assertIsNone(seen.view["notice"], "글을 고치는 동안 Blogger 알림이 윗 알림에 남았다")
            self.assertEqual((s.contradictions(seen, w.world()), s.dead_references(seen)), ([], []))
            self.assertIsNotNone(w.state.blogger.post_notice, "알림을 지운 것이 아니다")
            self.assertEqual(w.edit_cancel(), "closed")
            self.assertEqual(w.see().view["notice"]["text"], T["bg_review_done"], "고치기를 마치면 줄이 따라가던 카드의 알림이 다시 보인다")
            self.assertEqual(w.bg_approve(), "started")                                          # 승인 알림도 같다
            self.assertEqual(w.see().view["notice"]["text"], T["bg_p_approved"], "전제 — 승인 알림이 윗 알림이다")
            self.assertEqual(w.edit_open(), "started")
            self.assertIsNone(w.see().view["notice"], "글을 고치는 동안 Blogger 승인 알림이 윗 알림에 남았다")
            self.assertEqual(w.edit_cancel(), "closed")
            self.assertEqual(w.see().view["notice"]["text"], T["bg_p_approved"], "고치기를 마치면 승인 알림도 다시 보인다")
            # Pages 알림 — 올릴 수 있는 글에서 올리기가 실패한 알림이 윗 알림에 있다가 고치는 동안 빠진다
            other = w.add_post("글 C")
            w.put(s.PAGES_KEY, st.APPROVED, other)
            w.state.posts.close_post()
            w.open(other, platform=s.PAGES_KEY)
            w.pages_provider.fail["publish"] = failure
            self.assertEqual(w.pages_publish(), "started")
            level, text, project = w.state.pages.notice
            self.assertEqual((level, project), ("error", other), "전제 — 올리기 실패 알림이 이 글의 Pages 알림이다")
            self.assertEqual(w.see().view["notice"], {"level": "error", "text": text})
            self.assertEqual(w.edit_open(), "started")
            seen = w.see()
            self.assertEqual(seen.view["flow"]["step"], "editing")
            self.assertIsNone(seen.view["notice"], "글을 고치는 동안 Pages 알림이 윗 알림에 남았다")
            self.assertEqual(w.state.pages.notice[1], text, "알림을 지운 것이 아니다")

    def test_a_blocked_review_never_says_approval_is_possible(self):
        """검토를 마친 알림은 막힘이 있는 결과에서 다른 문장이다(승인할 수 있다고 하지 않는다) — 통과한 결과의 문장은 그대로."""
        with s.world(*s.WORLDS["open"]):
            for raw, expected in ((s.RAW_OK, T["post_done_review"]), (s.RAW_BLOCK, T["flow_notice_review_blocked"])):
                w = s.Walker()
                w.import_post()
                w.review(s.PAGES_KEY, raw)
                self.assertEqual(w.see().view["notice"]["text"], expected)
            self.assertNotIn("승인할 수 있어요", T["flow_notice_review_blocked"])
            self.assertEqual(fr.claim_key(T["flow_notice_review_blocked"]), "flow_notice_review_blocked")


class RandomWalkTest(unittest.TestCase):
    """운영자가 누를 수 있는 단추를 무작위로 누르며(`ui_flow_support.random_walk` — 씨앗이 같으면 걸음도 같다) **매 걸음** 화면을 본다. 정해 둔 길과 칸 전수가 못 보는 순서의 조합(칩을 바꾼 뒤·글을 고치는 중·다른 글을 연 뒤의 알림)에서
    윗 알림이 지금 화면에 없는 단추를 부르거나(죽은 지시어) 줄·카드·구역과 반대 말을 하는(모순) 일이 없다. 고치기 전에는 14판 × 80걸음에서 죽은 지시어 1·모순 2 가 나왔다."""
    GAMES, STEPS = 14, 80

    def test_no_game_ever_shows_a_dead_reference_or_a_contradiction(self):
        found = []
        for game in range(self.GAMES):
            dead, contra = s.random_walk(game, self.STEPS)
            found += [(game, "죽은 지시어", *item) for item in dead] + [(game, "모순", *item) for item in contra]
        self.assertEqual(found, [], "무작위 걸음의 어느 걸음에서 윗 알림이 화면에 없는 단추를 부르거나 반대 말을 했다(판, 종류, 걸음, 걸음 이름, 내용)")


class WorkingLinesTest(unittest.TestCase):
    """정리하는 두 쓰기(병합하지 않기로 함·옛 기록 되돌리기)가 도는 동안 Pages 구역의 진행 줄은 자기 일을 말한다 — 옛 화면은 둘 다 '병합했는지 읽는 중이에요…' 라고 했다(FLOW 문구 정정, 결정 D-1084 ③).
    공급자 일을 신호로 붙잡아(`held`) 도는 중의 화면을 결정적으로 본다."""

    def working_while(self, status, provider_method, dialog, starter):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.put(s.PAGES_KEY, status, pid)
            w.open(pid)
            pages, detail = w.state.pages, w.state.posts.detail
            if dialog:
                self.assertIsNotNone(getattr(pages, dialog)(detail), "확인창이 먼저 열려야 쓰기가 시작된다")
            with s.held(w.pages_provider, provider_method) as (entered, release):
                code, job, _results = s.begin(getattr(pages, starter), detail)
                self.assertEqual(code, "started")
                self.assertTrue(entered.wait(s.WAIT_LIMIT))
                working = w.see().area["working"]
                release()
                job.join(s.WAIT_LIMIT)
            return working

    def test_the_abandon_cleanup_says_it_is_cleaning_up_and_not_that_it_is_reading_the_merge(self):
        working = self.working_while(st.MERGE_PENDING, "abandon", "abandon_dialog", "start_abandon")
        self.assertEqual(working, T["flow_working_abandon"])
        self.assertNotEqual(working, T["pg_merge_working"])

    def test_the_old_record_rollback_says_it_is_rolling_back_the_record(self):
        working = self.working_while(st.COMMITTED, "cancel_legacy", "legacy_dialog", "start_legacy")
        self.assertEqual(working, T["flow_working_legacy"])
        self.assertNotEqual(working, T["pg_merge_working"])

    def test_the_merge_check_keeps_its_own_line(self):
        """대조 — 병합을 읽는 일의 진행 줄은 그대로 '병합했는지 읽는 중' 이다(정리하는 일만 자기 글을 쓴다)."""
        working = self.working_while(st.MERGE_PENDING, "merge_check", None, "start_merge_check")
        self.assertEqual(working, T["pg_merge_working"])


class BarBehaviourTest(unittest.TestCase):
    def test_editing_shows_one_plain_sentence_and_no_button(self):
        for chip, family in ((s.PAGES_KEY, st.PAGES), (s.NAVER_A, st.NAVER)):
            with s.world(*s.WORLDS["open"]):
                w = s.Walker()
                pid = w.add_post()
                w.open(pid, platform=chip)
                self.assertEqual(w.edit_open(), "started")
                seen = w.see()
                flow = seen.view["flow"]
                self.assertEqual((flow["family"], flow["step"], flow["action"], flow["next"]), (family, "editing", None, T["flow_next_editing"]))
                self.assertEqual(s.contradictions(seen, w.world()), [])
                self.assertEqual(s.dead_references(seen), [])

    def test_a_review_in_flight_shows_a_waiting_sentence_and_no_button(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.put(s.PAGES_KEY, st.REVIEW_REQUIRED, pid)
            w.open(pid)
            self.assertTrue(w.state.posts.open_pages())
            with s.held(w.posts_provider, "review_post") as (entered, release):
                status, job, results = s.begin(w.state.posts.start_review, s.PAGES_KEY, s.RAW_OK)
                self.assertEqual(status, "started")
                self.assertTrue(entered.wait(s.WAIT_LIMIT))
                seen = w.see()
                flow = seen.view["flow"]
                self.assertEqual((flow["step"], flow["action"], flow["next"], flow["busy"]), ("review_running", None, T["flow_next_review_running"], True))
                self.assertEqual(s.contradictions(seen, w.world()), [])
                release()
                job.join(s.WAIT_LIMIT)
            w.state.posts.apply_write_ok(results["ok"])
            self.assertEqual(w.see().view["flow"]["step"], "approve")

    def test_a_missing_blogger_number_points_to_blog_management_with_a_button(self):
        """승인 뒤 블로그 번호가 없으면(연결됐든 아니든) 고정 줄은 블로그 관리로 가는 단추를 보인다(D1-3) — 설정의 연결 확인이 번호 없음으로 꺼지는 막다른 길을 없앤다."""
        for connected in (True, False):
            with s.world(*s.WORLDS["open"]):
                w = s.Walker()
                w.blogger_provider.slots[s.BLOG_EN]["blog_id_ok"] = False
                w.blogger_provider.slots[s.BLOG_EN]["connected"] = connected
                pid = w.add_post()
                w.open(pid)
                w.bg_slot(s.BLOG_EN)
                self.assertEqual(w.bg_review(), "started")
                self.assertEqual(w.bg_approve(), "started")
                seen = w.see()
                flow = seen.view["flow"]
                self.assertEqual((flow["step"], flow["next"]), ("bg_save_blog_id", T["flow_next_bg_save_blog_id"]))
                self.assertEqual((flow["action"]["text"], flow["action"]["target"], flow["action"]["enabled"]), (T["flow_go_blogs"], "post_go_blogs", True))
                self.assertEqual(s.contradictions(seen, w.world()), [])
                self.assertEqual(s.dead_references(seen), [])

    def test_another_job_in_flight_keeps_the_button_but_turns_it_off_with_the_reason(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.put(s.PAGES_KEY, st.MERGE_PENDING, pid)
            w.open(pid)
            with s.held(w.pages_provider, "merge_check") as (entered, release):
                status, job, results = s.begin(w.state.pages.start_merge_check, w.state.posts.detail)
                self.assertEqual(status, "started")
                self.assertTrue(entered.wait(s.WAIT_LIMIT))
                flow = w.see().view["flow"]
                self.assertEqual((flow["step"], flow["action"]["text"], flow["action"]["enabled"], flow["action"]["why"]), ("merge", T["pg_btn_merge_check"], False, T["flow_bar_busy"]))
                self.assertTrue(flow["busy"])
                release()
                job.join(s.WAIT_LIMIT)
            w.state.pages.apply_write_ok(results["ok"])
            self.assertTrue(w.see().view["flow"]["action"]["enabled"])

    def test_the_bar_is_only_in_the_post_detail_and_only_has_a_back_button_while_the_post_is_being_read(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            pid = w.add_post()
            w.read_list()
            self.assertIsNone(w.state.posts_view()["flow"], "목록에서는 고정 줄이 없다")
            with s.held(w.posts_provider, "load_post") as (entered, release):
                status, job, results = s.begin(w.state.posts.start_open, pid)
                self.assertEqual(status, "started")
                self.assertTrue(entered.wait(s.WAIT_LIMIT))
                flow = w.state.posts_view()["flow"]
                self.assertEqual(flow["mode"], "minimal", "글을 읽는 동안은 '목록으로' 하나뿐이다")
                self.assertEqual(set(flow), {"mode", "back", "title", "a11y"})
                release()
                job.join(s.WAIT_LIMIT)
            w.state.posts.apply_detail(results["ok"])
            self.assertEqual(w.state.posts_view()["flow"]["mode"], "full")
            self.assertEqual(w.state.posts.close_post(), pid)
            self.assertIsNone(w.state.posts_view()["flow"], "목록으로 돌아오면 고정 줄이 없다")

    def test_the_shape_of_the_bar_in_a_state_with_a_button(self):
        with s.world(*s.WORLDS["open"]):
            w = s.Walker()
            w.import_post("고정 줄 글")
            flow = w.see().view["flow"]
            self.assertEqual(flow["title"], "고정 줄 글")
            self.assertEqual(flow["back"], w.see().view["detail"]["back"], "`목록으로` 단추는 글 상세의 것 그대로다")
            self.assertEqual([item["state"] for item in flow["stages"]], ["done", "now", "todo", "todo", "todo", "todo"])
            self.assertEqual([item["text"] for item in flow["stages"]], [T["flow_stage_" + key] for key in ("imported", "review", "approve", "upload", "merge", "public")])
            self.assertEqual(flow["next_label"], T["flow_next_label"])
            self.assertEqual(flow["tone"], "info")
            self.assertEqual(flow["action"]["focus_key"], "flow:action")
            self.assertTrue(flow["a11y"].startswith("진행 안내."))
            self.assertIn(flow["next"], flow["a11y"])

    def test_the_bar_never_exposes_a_confirmed_or_start_method(self):
        """고정 줄 단추가 부르는 이름은 확인창이 먼저 뜨는 셸 메서드뿐이다 — 모든 갈래의 모든 월드에서."""
        for family in (st.PAGES, st.NAVER, st.BLOGGER):
            for cell in EveryStateEveryWorldTest.observed(family):
                if cell["action"] is not None:
                    self.assertFalse(cell["action"]["target"].endswith(("_confirmed", "_start", "_cancel")), (cell["name"], cell["action"]["target"]))
                    self.assertIn(cell["action"]["mode"], ("call", "goto"))


class ListCardTest(unittest.TestCase):
    ROWS = {  # 제목 → ((플랫폼, 상태), …), 월드별 기대 구절(`flow_row_*` 열쇠, 'more' 는 '외 n곳')
        "신규": ((), {"closed": "review", "open": "review"}),
        "승인": (((s.PAGES_KEY, st.APPROVED),), {"closed": "off", "push": "publish", "site": "off", "open": "publish"}),
        "옛기록": (((s.PAGES_KEY, st.COMMITTED),), {"closed": "off", "push": "legacy", "site": "off", "open": "legacy"}),
        "병합대기": (((s.PAGES_KEY, st.MERGE_PENDING),), {"closed": "off", "push": "merge", "site": "off", "open": "merge"}),
        "공개확인": (((s.PAGES_KEY, st.PUSHED),), {"closed": "off", "push": "off", "site": "deploy", "open": "deploy"}),
        "복사": (((s.NAVER_A, st.READY_TO_COPY),), {"closed": "copy", "open": "copy"}),
        "혼합": (((s.PAGES_KEY, st.MERGE_PENDING), (s.NAVER_A, st.COPY_COMPLETED)), {"closed": "record", "push": "merge+1", "open": "merge+1"}),
        "끝": (((s.PAGES_KEY, st.PUBLISHED), (s.NAVER_A, st.PUBLISHED_MANUAL)), {"closed": "done", "open": "done"}),
        "끝과 꺼짐": (((s.PAGES_KEY, st.APPROVED), (s.NAVER_A, st.PUBLISHED_MANUAL)), {"closed": "off", "open": "publish"}),
        "실패": (((s.PAGES_KEY, st.PUBLISH_FAILED),), {"closed": "failed", "open": "failed"}),
    }

    def expected(self, kind):
        if kind.endswith("+1"):
            return T["flow_row_next_more"].format(phrase=T["flow_row_" + kind[:-2]], n=1)
        return T["flow_row_next"].format(phrase=T["flow_row_" + kind])

    def test_each_card_says_what_the_world_allows(self):
        for world_name, names in s.WORLDS.items():
            if world_name in ("login", "draft"):
                continue
            with self.subTest(world=world_name), s.world(*names):
                w = s.Walker()
                for title, (states, _expect) in self.ROWS.items():
                    pid = w.add_post(title)
                    for platform, status in states:
                        w.put(platform, status, pid)
                w.read_list()
                rows = {row["title"]: row for row in w.state.posts_view()["list"]["rows"]}
                for title, (_states, by_world) in self.ROWS.items():
                    with self.subTest(world=world_name, post=title):
                        kind = by_world.get(world_name, by_world.get("closed" if world_name in ("closed", "site") else "open"))
                        self.assertEqual(rows[title]["next_line"], self.expected(kind))
                        self.assertIn(rows[title]["next_line"], rows[title]["a11y"], "읽어 주는 글에도 같은 구절이 있다")

    def test_the_card_phrase_is_short_enough_for_one_line(self):
        for kind in ("review", "publish", "legacy", "merge", "deploy", "copy", "record", "done", "off", "failed"):
            self.assertLessEqual(len(self.expected(kind)), 24, kind)
        self.assertLessEqual(len(self.expected("merge+1")), 30)


class FixedHome(s.services.HomeProvider):
    """추천 줄을 정해 둔 가짜 홈 공급자(번호를 후보 번호와 맞춘다 — 실제 앱에서는 두 번호가 같다)."""

    def __init__(self, data):
        self.data = data

    def load_home(self, progress, cancelled):
        return self.data


class DeadEndViewTest(unittest.TestCase):
    """막다른 길 정리(U-10·U-16)의 뷰모델 쪽 — Qt 없이 같은 규칙을 본다: 홈 서랍의 단추는 가짜 셋이 아니라 진짜 하나(`make`)이고 켜짐·까닭이 후보 목록을 읽은 정도에 맞는다,
    발행 기록 줄에 `글 열기` 가 있고 그것이 NAV 가 따로 두는 것(`ResumePost`)과 같은 값을 놓는다. 실제 위젯으로 끝까지 따라가는 시험은 `test_ui_qt_flow.FlowDeadEndTest`."""
    DRAWER_KEYS = {"id", "title", "topic", "blog_label", "priority", "reason_title", "reason", "fields", "make", "close", "sample", "sample_tag"}
    MAKE_KEYS = {"text", "enabled", "why", "tip", "a11y", "focus_key"}

    @staticmethod
    def candidate_rows():
        from chanceblog_desktop.ui.core.candidates import FakeCandidatesProvider
        provider = FakeCandidatesProvider()
        data = provider.load_candidates(lambda *args: None, lambda: False)
        rows = data.rows
        picked = {"ok": next(row for row in rows if not row.stop and row.candidate.channel == "naver_a"), "stop": next(row for row in rows if row.stop),
                  "other": next(row for row in rows if not row.stop and row.candidate.channel not in ("naver_a", "naver_b"))}
        return data, picked

    def home_state(self, *, read=False):
        """홈 추천 줄이 후보 셋(만들 수 있는·중지된·블로그 없는 채널)과 목록에 없는 번호 하나인 앱 상태. `read` 면 후보 목록도 읽어 둔 모습."""
        data, picked = self.candidate_rows()
        recs = tuple(s.services.RecommendRow(row.candidate.candidate_id, row.candidate.topic, row.candidate.scores.final, None, None) for row in picked.values())
        recs += (s.services.RecommendRow("zz-no-such", "목록에 없는 주제", 50, None, None),)
        channels = (s.services.ChannelRead("A", rows=recs, name="예시 이름", enabled=True), s.services.ChannelRead("B", rows=(), name="예시 이름", enabled=True))
        home = s.services.HomeData(topics=s.services.sample_topics(1), board=s.services.BoardData(channels, s.services.ListRead(), s.services.ListRead()), sample=True)
        state = s.app_state.AppState(FixedHome(home))
        state.apply_home(home)
        if read:
            state.candidates.apply_loaded(data)
        return state, picked

    def make_of(self, state, topic_id):
        self.assertTrue(state.open_drawer(topic_id), topic_id)
        return state.drawer_view()["make"]

    def test_the_drawer_has_one_real_button_and_the_three_fake_ones_are_gone(self):
        state = s.app_state.AppState(s.services.FakeHomeProvider())
        state.apply_home(s.services.FakeHomeProvider().load_home(lambda *args: None, lambda: False))
        for topic_id in ("s1", "rA1"):
            self.assertTrue(state.open_drawer(topic_id))
            view = state.drawer_view()
            self.assertEqual(set(view) - {"blog_tip"}, self.DRAWER_KEYS, topic_id)
            self.assertEqual(set(view["make"]), self.MAKE_KEYS)
            for gone in ("drafts", "hold", "more"):
                self.assertNotIn(gone, view)
            self.assertEqual((view["make"]["text"], view["make"]["a11y"], view["make"]["focus_key"]), (T["flow_drawer_make"], T["flow_drawer_make_a11y"], "drawer-make"))
        for gone in ("soon", "draft_requested"):
            self.assertFalse(hasattr(state, gone), gone)

    def test_the_make_button_is_on_before_the_candidates_are_read_and_follows_the_list_after(self):
        state, picked = self.home_state(read=False)
        ids = {name: row.candidate.candidate_id for name, row in picked.items()}
        for topic_id in (*ids.values(), "zz-no-such"):
            with self.subTest(before=topic_id):
                make = self.make_of(state, topic_id)
                self.assertEqual((make["enabled"], make["why"], make["tip"]), (True, "", T["flow_drawer_make_tip"]), "읽기 전에는 켜 두고 누르면 읽고 이어 간다")
        state, picked = self.home_state(read=True)
        expected = {ids["ok"]: "", ids["stop"]: T["drf_make_why_stop"], ids["other"]: T["drf_make_why_channel"], "zz-no-such": T["flow_drawer_gone"]}
        for topic_id, why in expected.items():
            with self.subTest(after=topic_id):
                make = self.make_of(state, topic_id)
                self.assertEqual((make["enabled"], make["why"], make["tip"]), (not why, why, why or T["flow_drawer_make_tip"]))
        for text in (T["flow_drawer_gone"], T["flow_drawer_load_failed"], T["flow_drawer_make"], T["flow_drawer_make_tip"], T["flow_drawer_make_a11y"]):
            self.assertNotIn("다음 단계", text)

    def test_while_candidates_are_being_made_the_make_button_waits_and_says_why(self):
        from unittest import mock
        from chanceblog_desktop.ui.core.candidates_view import CandidatesController
        state, picked = self.home_state(read=True)
        topic_id = picked["ok"].candidate.candidate_id
        self.assertTrue(self.make_of(state, topic_id)["enabled"])
        with mock.patch.object(CandidatesController, "busy", new_callable=mock.PropertyMock, return_value=True):
            make = self.make_of(state, topic_id)
            self.assertEqual((make["enabled"], make["why"]), (False, T["drf_make_why_wait"]))
            state2, _ = self.home_state(read=False)
            self.assertEqual(self.make_of(state2, "zz-no-such")["why"], T["drf_make_why_wait"], "읽기 전이라도 만드는 중이면 기다리라고 말한다")

    def test_a_list_still_being_read_does_not_call_a_topic_gone(self):
        from unittest import mock
        from chanceblog_desktop.ui.core.candidates_view import CandidatesController
        state, _ = self.home_state(read=True)
        with mock.patch.object(CandidatesController, "loading", new_callable=mock.PropertyMock, return_value=True):
            self.assertEqual(self.make_of(state, "zz-no-such")["why"], "", "다시 읽는 중에 '찾지 못했다' 고 단정하지 않는다(읽히면 다시 판단한다)")

    @staticmethod
    def history_state():
        provider = s.post_fake.FakePostsProvider("empty", profiles=s.NAVER_PLATFORMS)
        project_id = provider.add_post("발행 기록의 글", "## 글\n\n본문이에요.")
        s.reach(provider.projects[project_id], s.PAGES_KEY, st.APPROVED, provider._next_stamp)
        s.reach(provider.projects[project_id], s.NAVER_B, st.READY_TO_COPY, provider._next_stamp)
        provider.history_examples = True
        state = s.app_state.AppState(s.services.FakeHomeProvider(), posts=provider)
        state.history.apply_loaded(provider.load_history(lambda *args: None, lambda: False))
        return state, project_id

    def test_every_history_row_carries_an_open_button_named_after_its_post(self):
        state, project_id = self.history_state()
        rows = state.history_view()["list"]["rows"]
        self.assertGreaterEqual(len(rows), 5, "실제 글 두 줄 + 예시 세 줄")
        for row in rows:
            opener = row["open"]
            self.assertEqual(opener["text"], T["flow_hist_open"])
            self.assertTrue(opener["enabled"])
            self.assertEqual(opener["focus_key"], f"hist:open:{row['key']}")
            self.assertEqual(opener["a11y"], T["flow_hist_open_a11y"].format(name=row["title"]))
            self.assertIn(row["title"], opener["a11y"])
        self.assertEqual(len({row["open"]["focus_key"] for row in rows}), len(rows), "줄마다 다른 포커스 열쇠")
        self.assertIn(f"{project_id}:{s.NAVER_B}", {row["key"] for row in rows})

    def test_open_target_names_the_post_and_platform_of_the_row_and_changes_nothing(self):
        state, project_id = self.history_state()
        before = (state.history.state, state.history.order, state.history.limit, state.history.load_count, state.resume, state.page)
        self.assertEqual(state.history.open_target(f"{project_id}:{s.NAVER_B}"), (project_id, s.NAVER_B))
        self.assertEqual(state.history.open_target(f"{project_id}:{s.PAGES_KEY}"), (project_id, s.PAGES_KEY))
        self.assertEqual(state.history.open_target("exh00001:naver_a"), ("exh00001", "naver_a"), "예시 줄도 줄이 가리키는 번호를 말한다(그 글이 목록에 있는지는 글 검토가 안다)")
        self.assertIsNone(state.history.open_target("nobody:naver_a"))
        self.assertIsNone(state.history.open_target(""))
        self.assertEqual((state.history.state, state.history.order, state.history.limit, state.history.load_count, state.resume, state.page), before)

    def test_history_open_parks_the_post_exactly_like_nav_does_and_a_missing_row_changes_nothing(self):
        state, project_id = self.history_state()
        self.assertIsNone(state.history_open("nobody:naver_a"))
        self.assertIsNone(state.resume, "없는 줄은 아무것도 따로 두지 않는다")
        self.assertEqual(state.history_open(f"{project_id}:{s.NAVER_B}"), project_id)
        self.assertEqual(state.resume, s.app_state.nav_root.ResumePost(project_id, s.NAVER_B, None, state.posts.epoch))
        self.assertEqual(state.page, "home", "화면은 옮기지 않는다 — 옮기는 일은 셸이 이미 있는 글 검토 이동으로 한다")
        self.assertEqual(state.history_open("exh00003:github_pages"), "exh00003")
        self.assertEqual((state.resume.project_id, state.resume.platform, state.resume.review), ("exh00003", s.PAGES_KEY, None))

    def test_a_row_of_an_unknown_platform_parks_the_post_without_a_platform(self):
        import dataclasses
        state, project_id = self.history_state()
        row = next(item for item in state.history.data.rows if item.project_id == project_id)
        strange = dataclasses.replace(row, platform="zzz")
        state.history.data = dataclasses.replace(state.history.data, rows=(strange,))
        self.assertEqual(state.history_open(strange.key), project_id)
        self.assertEqual(state.resume.platform, "", "모르는 플랫폼의 줄은 플랫폼 없이 연다(칩을 지어내지 않는다)")


if __name__ == "__main__":
    unittest.main()
