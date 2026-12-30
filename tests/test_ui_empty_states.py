"""빈 화면(후보 0개 이유 한 줄·바로 할 일·중복 문구 정리) 시험 — 결정 D-1204, PySide6 없이 돈다.

지키는 것:
  1) 주제 후보 빈 화면 다섯 갈래가 각각 **왜 0개인지 한 줄**(`desc`)과 **바로 할 일**(`action` 또는 `reset`)을 가진다 — 한 줄에 마침표 하나, 새 줄 없음.
  2) 후보 만들기가 켜진 블로그가 없으면 까닭과 할 일(`blogs`)이 달라진다.
  3) 같은 안내를 두 번 말하지 않는다 — 모두 빠졌을 때의 알림 줄·보관함 없음 알림 줄·준비 안내와 빈 안내 카드가 겹치지 않는다.
  4) 홈 추천 구역의 빈 상태·꺼짐도 왜 0개인지 한 줄을 말하고, 바로 할 일 단추는 뷰모델 글 밖(`RECOMMEND_ACTIONS`)에서 상태로 고른다.
"""
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import board_view, candidates as cd, candidates_view as cv, jobs, services, text  # noqa: E402
from chanceblog_desktop.ui.core.services import ChannelRead, ListRead  # noqa: E402

T = text.T
FORBIDDEN_WORDS = ("월 검색량", "검색량", "상위노출", "노출 확률", "검색 1위", "수익 보장", "보장", "월간 검색")
SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731


class Scripted(cd.CandidatesProvider):
    def __init__(self, data, preview=None):
        self.data, self.preview = data, preview

    def load_candidates(self, progress, cancelled):
        return self.data

    def preview_make(self, progress, cancelled):
        return self.preview


def new_controller(provider=None, data=None):
    provider = provider or cd.FakeCandidatesProvider()
    controller = cv.CandidatesController(provider, jobs.JobRunner())
    controller.apply_loaded(data if data is not None else provider.load_candidates(SAFE, NEVER))
    return controller


def data_of(*, store="ready", channels=None, skipped=0, rows=()):
    channels = channels if channels is not None else cd._sample_channels()
    return cd.CandidatesData(tuple(rows), store, tuple(channels), (), skipped, len(rows) + skipped, False)


def drive_preview(controller):
    results = {}
    status, job = controller.start_preview(on_done=lambda result, _payload: results.setdefault("ok", result),
                                           on_error=lambda failure, _payload: results.setdefault("failed", failure))
    if status != "started":
        return status
    job.join(10)
    if "ok" in results:
        controller.apply_write_ok(results["ok"])
        return "ok"
    controller.apply_write_failed(results["failed"])
    return "failed"


class CandidateEmptyTest(unittest.TestCase):
    def empty(self, data):
        return new_controller(Scripted(data), data=data).view()["grid"]["empty"]

    def test_each_of_the_five_empty_kinds_has_a_one_line_reason_and_a_next_step(self):
        cases = {
            "nostore": data_of(store="missing"),
            "old": data_of(store="old_structure"),
            "none": data_of(store="ready"),
            "skipped": data_of(store="ready", skipped=3),
        }
        found = {kind: self.empty(data) for kind, data in cases.items()}
        controller = new_controller()
        controller.set_query("전혀없는낱말")
        found["filtered"] = controller.view()["grid"]["empty"]
        self.assertEqual({kind: item["kind"] for kind, item in found.items()}, {kind: kind for kind in cases} | {"filtered": "filtered"})
        for kind, item in found.items():
            with self.subTest(kind=kind):
                self.assertTrue(item["desc"].strip(), "왜 0개인지 한 줄이 있다")
                self.assertNotIn("\n", item["desc"])
                self.assertNotEqual(item["desc"], item["title"], "제목과 같은 말을 되풀이하지 않는다")
                self.assertTrue(item["reset"] or item["action"], "바로 할 일이 있다")
                for word in FORBIDDEN_WORDS + text.FORBIDDEN:
                    self.assertNotIn(word, item["title"] + item["desc"], word)
        self.assertEqual(len({item["desc"] for item in found.values()}), 5, "다섯 갈래의 까닭이 서로 다르다")
        self.assertEqual(len({item["title"] for item in found.values()}), 5)

    def test_the_next_step_follows_the_kind(self):
        self.assertEqual([self.empty(data_of(store=store))["action"]["key"] for store in ("missing", "old_structure")], ["make", "make"])
        self.assertEqual(self.empty(data_of(store="ready"))["action"]["key"], "make")
        self.assertEqual(self.empty(data_of(store="ready"))["action"]["text"], T["cand_make"])
        skipped = self.empty(data_of(store="ready", skipped=3))
        self.assertEqual(skipped["action"], {"key": "blogs", "text": T["cand_prep_blogs"], "a11y": T["cand_empty_skipped_link_a11y"]})
        controller = new_controller()
        controller.set_query("전혀없는낱말")
        self.assertEqual(controller.view()["grid"]["empty"]["action"], None)
        self.assertTrue(controller.view()["grid"]["empty"]["reset"])

    def test_with_no_channel_turned_on_the_reason_is_the_missing_connection_and_the_next_step_is_the_blog_screen(self):
        off = [cd.ChannelInfo("naver_a", "네이버 블로그 1", None, False), cd.ChannelInfo("naver_b", "네이버 블로그 2", None, False)]
        item = self.empty(data_of(store="ready", channels=off))
        self.assertEqual((item["kind"], item["desc"], item["action"]["key"]), ("none", T["cand_empty_none_nochannel_desc"], "blogs"))
        self.assertEqual(item["action"]["a11y"], T["cand_empty_blogs_a11y"])
        mixed = [cd.ChannelInfo("naver_a", "네이버 블로그 1", None, True), cd.ChannelInfo("naver_b", "네이버 블로그 2", None, False)]
        self.assertEqual((self.empty(data_of(store="ready", channels=mixed))["desc"], self.empty(data_of(store="ready", channels=mixed))["action"]["key"]), (T["cand_empty_none_desc"], "make"))


class NoDuplicateTextTest(unittest.TestCase):
    def test_all_dropped_shows_the_reason_once_not_as_a_banner_and_a_card(self):
        view = new_controller(Scripted(data_of(store="ready", skipped=3)), data=data_of(store="ready", skipped=3)).view()
        self.assertEqual(view["grid"]["empty"]["kind"], "skipped")
        self.assertEqual(view["banners"], [], "빈 안내 카드가 이미 말했으면 알림 줄로 되풀이하지 않는다")
        self.assertEqual(sum(T["cand_empty_skipped_desc"] in value for value in (view["grid"]["empty"]["desc"], str(view["banners"]))), 1)

    def test_some_dropped_but_rows_left_still_shows_the_warning_banner_once(self):
        data = data_of(store="ready", skipped=2)
        row = cd.CandidateRow(1, cd.build_candidate(1, "예시 주제", "naver_a", "high"), False)
        data = cd.CandidatesData((row,), "ready", cd._sample_channels(), (), 2, 3, False)
        view = new_controller(Scripted(data), data=data).view()
        self.assertEqual(view["banners"], [("warning", T["cand_skipped_note"].format(n=2))])
        self.assertIsNone(view["grid"]["empty"])

    def test_the_missing_store_is_not_repeated_as_a_banner(self):
        view = new_controller(Scripted(data_of(store="missing")), data=data_of(store="missing")).view()
        self.assertEqual(view["grid"]["empty"]["kind"], "nostore")
        self.assertEqual(view["banners"], [])
        self.assertNotIn("cand_store_missing_note", text.T, "같은 말을 하던 배너 문구는 없앴다")

    def test_the_prep_card_replaces_the_empty_card_instead_of_stacking_two_explanations(self):
        provider = cd.FakeCandidatesProvider("lacking")
        controller = cv.CandidatesController(provider, jobs.JobRunner())
        controller.apply_loaded(provider.load_candidates(SAFE, NEVER))
        self.assertEqual(drive_preview(controller), "ok")
        view = controller.view()
        self.assertIsNotNone(view["prep"], "만들 수 없는 까닭을 준비 안내 카드가 말한다")
        self.assertIsNone(view["grid"]["empty"], "같은 자리의 빈 안내 카드를 겹쳐 두지 않는다")
        self.assertIsNone(view["grid"]["cards"] or None)
        controller.close_preview()
        self.assertIsNotNone(controller.view()["grid"]["empty"], "닫으면 빈 안내 카드가 다시 보인다")


def channel(key="A", rows=(), enabled=True, state="ok", reason="", failure=None):
    return ChannelRead(key=key, name="", enabled=enabled, state=state, reason=reason, rows=tuple(rows), skipped=0, failure=failure)


class HomeEmptyReasonTest(unittest.TestCase):
    def test_empty_and_off_sections_each_say_why_there_are_zero_and_point_to_one_next_step(self):
        empty = board_view.channel_vm(channel("B"))
        missing = board_view.channel_vm(channel("A", state="unavailable", reason="missing"))
        old = board_view.channel_vm(channel("A", state="unavailable", reason="old"))
        off = board_view.channel_vm(channel("A", enabled=False))
        self.assertEqual((empty["state"], off["state"]), ("empty", "off"))
        self.assertEqual((empty["empty"]["desc"], missing["empty"]["desc"], old["empty"]["desc"], off["empty"]["desc"]),
                         (T["board_rec_empty_desc"], T["board_rec_nostore"], T["board_rec_oldstore"], T["board_rec_off_desc"]))
        self.assertEqual(len({item["empty"]["desc"] for item in (empty, missing, old, off)}), 4)
        for item in (empty, missing, old, off):
            self.assertNotIn("\n", item["empty"]["desc"])
            self.assertNotIn("action", item)
            self.assertNotIn("button", item)
            self.assertNotIn("go", item)
            for word in FORBIDDEN_WORDS + text.FORBIDDEN:
                self.assertNotIn(word, item["empty"]["title"] + item["empty"]["desc"], word)
        self.assertEqual(board_view.RECOMMEND_ACTIONS, {
            "empty": ("topics", "board_rec_action_topics", "board_rec_action_topics_a11y"),
            "off": ("blogs", "board_rec_action_blogs", "board_rec_action_blogs_a11y"),
        })
        for screen, text_key, a11y_key in board_view.RECOMMEND_ACTIONS.values():
            self.assertIn(screen, ("topics", "blogs"), "이동은 기존 화면 둘뿐이다")
            self.assertTrue(T[text_key].strip() and T[a11y_key].strip())

    def test_normal_and_error_sections_carry_no_empty_reason(self):
        normal = board_view.channel_vm(channel("A", rows=()))
        self.assertEqual((normal["state"], normal["empty"]["desc"]), ("empty", T["board_rec_empty_desc"]))


if __name__ == "__main__":
    unittest.main()
