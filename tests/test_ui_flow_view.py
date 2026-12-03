"""글 검토 진행 안내(FLOW 갈래, 결정 D-1080 이후)의 화면 값 시험 — 운영자가 누르는 길 그대로 **진짜 컨트롤러 셋**을 움직여(`ui_flow_support.Walker`: 가져오기 → 검토 → 막힘 → 고치기 → 승인 → 올리기 → 병합 기다림 →
병합 확인 → 공개 확인 → (실패·포기·옛 기록 정리)) 고정 줄·윗 알림·검토 카드의 고정 안내·Pages 구역·Blogger 카드가 **한꺼번에** 말하는 것을 본다. 결과를 직접 대입하지 않는다.

  · `PagesPathTest`·`NaverPathTest`·`BloggerPathTest` — 길 한 걸음마다 (지금 단계·다음 할 일 갈래·단추·윗 알림)을 손으로 적은 값과 견주고, 같은 화면에 서로 어긋나는 문장이 없는지(`contradictions`)·문장이 부른 단추 이름이 화면에 있는 켜진 단추인지(`dead_references`)를 본다.
  · `EveryStateEveryWorldTest` — 상태 기계의 모든 칸(Pages 9·Blogger 7·네이버 7) × 검토 결과·연결·막힘의 모습 × 열림의 모든 갈림(월드 6)을 만들어 표(`flow_rules`)가 가리킨 갈래와 손으로 적은 기대가 같은지, 어긋나는 문장이 0인지, 단추 글이 실제 단추 글인지를 본다.
    새 상태가 생기면 이 시험의 '모든 칸을 덮는다' 가 빨개진다.
  · `NoticePlumbingTest` — 새 쓰기가 시작되면 지난 알림이 세 곳에서 모두 걷히고, 실패 알림은 어떤 상태에서도 가려지지 않는다.
  · `BarBehaviourTest` — 글 고치기 중(단추 없음)·검토 도는 중·다른 일 도는 중(단추 꺼짐과 이유)·목록과 글 읽는 중의 모습.
  · `ListCardTest` — 글 목록 카드의 '다음 할 일' 구절이 월드와 어긋나지 않는다(스위치가 닫혔으면 없는 단추를 약속하지 않는다).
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
from chanceblog_desktop.ui.core.posts import PostFailure  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

# 단계 이름·단추 글의 열쇠 — 실제 글 표(`T`)에서 읽는다(손으로 옮겨 적지 않는다)
STAGE = {key: T["flow_stage_" + key] for key in ("review", "approve", "upload", "merge", "public", "draft", "public_out", "copy", "published_out", "all_done")}
# 갈래 → 그 갈래의 단추가 베끼는 **이미 있는 단추의 실제 글자**(검토 카드·Pages 구역·복사 패키지 카드·Blogger 카드의 글 열쇠). 갈래가 새로 생기면 `test_the_table_of_button_texts_covers_every_step_with_a_button` 이 빨개진다.
ACTION_TEXT = {"review_start": T["post_review_start"], "review_lost": T["post_review_again"], "review_stale": T["post_review_again"], "failed": T["post_review_again"], "approve": T["post_approve"],
               "similarity": T["post_sim_button"], "blocked_fix": T["post_edit_fix"], "publish": T["pg_btn_publish"], "merge": T["pg_btn_merge_check"], "deploy": T["pg_btn_deploy"], "legacy": T["pg_btn_legacy"],
               "connect": T["pg_go_settings"], "copy": T["post_pkg_copy_all"], "record": T["post_record"], "bg_review": T["bg_review_start"], "bg_stale": T["bg_review_again"], "bg_lost": T["bg_review_again"],
               "bg_approve": T["bg_approve"], "bg_blocked": T["bg_review_again"], "bg_save": T["bg_save"], "bg_failed": T["bg_review_again"]}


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


class EveryStateEveryWorldTest(unittest.TestCase):
    _CELLS = {}
    # 이 시험의 칸으로 못 닿는 갈래 → 그 갈래를 보는 시험(`BarBehaviourTest`) — 시험 이름이 사라지면 아래 시험이 빨개진다
    ELSEWHERE = {"editing": "test_editing_shows_one_plain_sentence_and_no_button", "review_running": "test_a_review_in_flight_shows_a_waiting_sentence_and_no_button"}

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
                    self.assertEqual(action["text"], ACTION_TEXT[cell["step"]], "고정 줄 단추 글이 이미 있는 단추의 실제 글과 다르다")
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


if __name__ == "__main__":
    unittest.main()
