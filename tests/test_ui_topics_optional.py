"""관심 주제(씨앗) 선택사항 전환(결정 D-1210)의 순수·서비스 시험 — PySide6 없이 돈다.

지키는 것:
  1) 관심 주제(승인한 Seed)가 하나도 없어도 **직접 입력한 주제**로 후보를 만들 수 있고, 그 후보로 초안을 시작할 수 있다(레퍼런스 참고 URL 을 곁들이면 본문 끝 `참고한 자료` 에 들어간다).
  2) 직접 입력한 주제로 만든 후보는 씨앗 번호를 남기지 않는다(저장된 관심 주제가 아니다 — 상세에는 `직접 입력한 주제` 로 보인다). 같은 주제로 다시 부르면 새로 만들지 않는다.
  3) 직접 주제로 후보 만들기는 확인 표시(`confirmed=True`) 없이는 아무것도 쓰지 않는다. 빈 낱말·60자 초과는 거절하고 보관함 파일도 만들지 않는다.
  4) 승인 전 Seed 만 있거나 Seed 파일이 아예 없어도 미리 보기는 `no_seed` 를 알리고 준비 안내 카드에 직접 주제 입력 칸(`manual`)을 내준다. 이미 쓰던 승인 Seed 경로는 그대로다.
  5) 승인한 Seed 가 없어도 기존 글 이어쓰기 같은 다른 경로로 새 후보가 있으면 미리 보기는 막지 않는다(`lacks == ()`).
  6) 사진으로 글감 만들기 카드는 관심 주제와 무관하게 열려 있고, UI 문구는 `선택사항` 기준이다.
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_ui_candidates_service import NEVER, SAFE, World, approved_seeds, drive, load  # noqa: E402

from chanceblog_desktop.content.draft_options import DraftOptions  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import draft_engine, topic_files as tf  # noqa: E402
from chanceblog_desktop.service import topics as topic_service  # noqa: E402
from chanceblog_desktop.topics import channels as ch  # noqa: E402
from chanceblog_desktop.topics.model import check_candidate_score  # noqa: E402
from chanceblog_desktop.ui import candidates_adapter  # noqa: E402
from chanceblog_desktop.ui.core import candidate_rules, candidates as cd, photo_draft_view as pdv, text as utext  # noqa: E402

T = utext.T
MANUAL = "크리스마스 선물"


class ManualTopicServiceTest(unittest.TestCase):
    def test_a_direct_topic_makes_candidates_without_any_topic_registered_and_starts_a_draft_with_a_reference(self):
        world = World(self)
        self.assertEqual(world.provider.preview_make(SAFE, NEVER).lacks, ("no_seed",), "관심 주제가 없으면 미리 보기가 까닭을 알린다")
        controller = world.controller()
        load(controller)
        drive(controller, controller.start_preview)
        prep = controller.view()["prep"]
        self.assertIsNotNone(prep["manual"], "관심 주제가 없어도 직접 주제 입력 칸이 있다")
        self.assertEqual((prep["manual"]["button"], prep["manual"]["enabled"]), (T["cand_manual_button"], True))
        self.assertEqual(controller.manual_dialog("   "), None, "빈 낱말은 확인창을 열지 않는다")
        self.assertEqual(controller.notice, ("error", T["cand_manual_empty"]))
        self.assertEqual(controller.manual_dialog("가" * 61), None, "60자 넘는 낱말은 확인창을 열지 않는다")
        self.assertEqual(controller.start_manual(), ("unconfirmed", None), "확인창 없이는 쓰지 않는다")
        dialog = controller.manual_dialog(f"  {MANUAL}  ")
        self.assertIsNotNone(dialog)
        self.assertEqual(dialog["ok"], T["cand_manual_ok"])
        status, done = drive(controller, controller.start_manual)
        self.assertEqual((status, done), ("started", "ok"))
        self.assertEqual(controller.notice, ("ok", T["cand_made"].format(n=4)), "채널 둘 × 후보 둘을 만들었다")
        self.assertIsNone(controller.view()["prep"], "만든 뒤에는 준비 안내가 사라진다")
        stored = world.stored()
        self.assertEqual(len(stored), 4)
        self.assertEqual({item.channel for item in stored}, {"naver_a", "naver_b"})
        self.assertTrue(all(item.seed_id is None for item in stored), "직접 입력한 주제로 만든 후보는 씨앗 번호를 남기지 않는다")
        profiles = {item.key: item for item in tf.load_profiles(tf.topic_paths(world.ctx.workspace)).value}
        for item in stored:
            check_candidate_score(item, profiles[item.channel])
        rows = candidate_rules.seed_rows(stored[0], None)
        self.assertEqual([row[0] for row in rows], [T["cand_seed_route"], T["cand_seed_word"]])
        self.assertEqual([row[1] for row in rows], [T["cand_seed_route_manual"], T["cand_seed_manual"]])
        made = draft_engine.make_body_for_engine(world.ctx, stored[0].candidate_id, options=DraftOptions(urls=("https://example.com/ref-a",)))
        self.assertIn(MANUAL, made.body.topic)
        self.assertIn("참고한 자료", made.body.body_text, "레퍼런스 참고 URL 이 초안 본문에 들어간다")
        self.assertIn("https://example.com/ref-a", made.body.body_text)

    def test_nothing_is_written_before_confirmation_and_bad_topics_leave_no_file(self):
        world = World(self)
        before = world.listing()
        with self.assertRaises(AppError) as caught:
            topic_service.add_manual_candidate(world.ctx, MANUAL)
        self.assertEqual(caught.exception.code, "CONFIRMATION_REQUIRED")
        for bad in ("", "   ", "가" * 61, None, 5, "AK" + "IA" + "ABCDEFGHIJKLMNOP"):
            with self.assertRaises(AppError) as caught:
                topic_service.add_manual_candidate(world.ctx, bad, confirmed=True)
            self.assertEqual(caught.exception.code, "CONTENT_INVALID", bad)
        self.assertEqual(world.listing(), before, "거절한 일은 아무 파일도 만들지 않는다")
        self.assertFalse(world.paths.database.exists())

    def test_the_same_topic_again_adds_nothing_and_another_topic_adds_more(self):
        world = World(self)
        first = topic_service.add_manual_candidate(world.ctx, MANUAL, confirmed=True)
        self.assertEqual((first.added, first.duplicates), (4, 0))
        again = topic_service.add_manual_candidate(world.ctx, "  " + MANUAL + " ", confirmed=True)
        self.assertEqual((again.added, again.duplicates, again.channels), (0, 4, ()))
        other = topic_service.add_manual_candidate(world.ctx, "겨울 가습기", confirmed=True)
        self.assertEqual(other.added, 4)
        self.assertEqual(len(world.stored()), 8)

    def test_no_generation_enabled_channel_writes_nothing(self):
        world = World(self)
        off = [ch_class for ch_class in ch.default_profiles()]
        import dataclasses
        import json
        off = [dataclasses.replace(item, generation_enabled=False) for item in off]
        world.paths.folder.mkdir(parents=True, exist_ok=True)
        world.paths.profiles.write_bytes((json.dumps(ch.profiles_to_dict(off), ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        before = world.listing()
        result = topic_service.add_manual_candidate(world.ctx, MANUAL, confirmed=True)
        self.assertEqual((result.added, result.duplicates, result.channels), (0, 0, ()))
        self.assertEqual(world.listing(), before, "후보 생성이 켜진 채널이 없으면 보관함도 만들지 않는다")

    def test_the_adapter_turns_a_rejected_topic_into_the_fixed_sentence(self):
        world = World(self)
        with self.assertRaises(AppError) as caught:
            world.ctx  # noqa: B018
            topic_service.add_manual_candidate(world.ctx, "가" * 61, confirmed=True)
        self.assertEqual(caught.exception.code, "CONTENT_INVALID")
        provider = world.provider
        failure = None
        try:
            provider.add_manual_candidate("가" * 61, SAFE, NEVER)
        except Exception as error:  # noqa: BLE001 — 어댑터가 바꾼 실패만 본다
            failure = error
        self.assertIsNotNone(failure)
        self.assertEqual((getattr(failure, "kind", ""), str(failure)), ("other", T["cand_manual_invalid"]))

    def test_approved_seeds_still_make_candidates_the_old_way(self):
        world = World(self, seeds=approved_seeds())
        preview = world.provider.preview_make(SAFE, NEVER)
        self.assertTrue(preview.can_make)
        self.assertEqual(preview.lacks, ())
        self.assertGreaterEqual(preview.seeds_used, 1)


class PreviewWithoutTopicsTest(unittest.TestCase):
    def test_without_any_approved_seed_other_routes_are_not_blocked(self):
        profile = next(item for item in ch.default_profiles() if item.key == "naver_a")
        item = NS(enabled=True, channel="naver_a", name="예시 블로그 가", candidates=(NS(seed_id=None, candidate_id="tc-naver_a-follow_up-0000000000000001"),), slots=None, target=20, duplicates=0, notices=[])
        preview = candidates_adapter.preview_from(NS(plans=[item], store_state="ready"), [profile], ())
        self.assertTrue(preview.can_make, "관심 주제가 없어도 기존 글 이어쓰기 같은 다른 경로로 새 후보가 있으면 만들 수 있다")
        self.assertEqual(preview.lacks, ())
        self.assertEqual(preview.seeds_used, 0)

    def test_no_candidates_and_no_seed_is_still_the_no_seed_lack(self):
        profile = next(item for item in ch.default_profiles() if item.key == "naver_a")
        item = NS(enabled=True, channel="naver_a", name="예시 블로그 가", candidates=(), slots=NS(remaining=20), target=20, duplicates=0, notices=[])
        preview = candidates_adapter.preview_from(NS(plans=[item], store_state="ready"), [profile], ())
        self.assertEqual((preview.can_make, preview.lacks), (False, ("no_seed",)))


class OptionalTextTest(unittest.TestCase):
    KEYS = ("cand_prep_no_seed", "cand_empty_none_desc", "cand_make_tip", "drf_wf_step_topics_desc", "drf_wf_hint_topics", "drf_wf_empty_topics", "drf_wf_topics_note",
            "settings_adv_seed_desc", "seeds_empty_desc", "seeds_missing_note", "seeds_new_note", "onb_step_blog_desc")

    def test_the_guidance_says_optional_not_required(self):
        for key in self.KEYS:
            self.assertIn("선택사항", T[key], key)
        self.assertIn("직접 주제", T["cand_prep_no_seed"])
        self.assertIn("사진", T["cand_empty_none_desc"])
        self.assertIn("레퍼런스", T["cand_empty_none_desc"])
        for key in self.KEYS:
            self.assertNotIn("먼저 승인", T[key], key)
            self.assertNotIn("승인해 주세요", T[key], key)
        for key in ("cand_manual_title", "cand_manual_body", "cand_manual_hint", "cand_manual_invalid", "cand_manual_empty", "cand_manual_long", "cand_manual_working", "cand_make_seeds_none", "cand_seed_route_manual", "cand_seed_manual"):
            self.assertTrue(T[key], key)
            for word in utext.FORBIDDEN:
                self.assertNotIn(word, T[key], key)

    def test_the_photo_card_is_open_without_any_topic_and_its_sentence_says_so(self):
        card = pdv.PhotoDraftBoard().card(allow=True)
        self.assertTrue(card["enabled"])
        self.assertIn("관심 주제를 등록하지 않아도", card["desc"])
        self.assertEqual(cd.MANUAL_TOPIC_LIMIT, 60)


if __name__ == "__main__":
    unittest.main()
