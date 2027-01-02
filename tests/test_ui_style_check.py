"""레퍼런스 문체 점검 연결(결정 D-1216) 시험 — 화면 순수 층(`ui/core/draft_status.py`·`drafts_view.py`)과 보관 서비스(`service/style_profiles.py`). PySide6 없이 돈다.

지키는 것:
  1) 프로필이 없으면 점검 줄도 없다(`None`) — 기존 초안 화면·시험은 그대로다.
  2) 프로필이 있으면 초안 화면(`view()`·`editor_status()`)에 경고와 보완 항목 1~3줄이 보이고, 본문을 고치면 그 자리에서 바뀐다.
  3) 비차단 — 경고가 있어도 `저장`·`미리보기 문서 저장`은 그대로 되고, 알림 끝에 보완할 곳 수만 덧붙는다.
  4) 참고 글 2편 이상이면 `service/style_profiles.py` 가 규칙으로 프로필을 뽑고, `refresh_profile` 이 사용자 데이터 폴더에 저장하며, 깨진 파일은 없는 것으로 본다.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import service_support as ss  # noqa: E402
from test_ui_drafts_core import GENERIC, drive, target_of  # noqa: E402
from test_ui_drafts_preview_core import run_preview, with_photos  # noqa: E402

from chanceblog_desktop.content import photo_manifest as pm  # noqa: E402
from chanceblog_desktop.content import style_profile as sp  # noqa: E402
from chanceblog_desktop.service import references, style_profiles  # noqa: E402
from chanceblog_desktop.ui.core import draft_status, drafts, drafts_view as dv, jobs, text  # noqa: E402

T = text.T
FIXTURE = HERE / "fixtures" / "style_profile_reference.json"
BAD_DRAFT = """안녕하세요 :)
오늘은 집에서 함께 쓰는 어린이 장난감 노트북을 소개해 볼게요.

처음 열어 보면 아주 작은 노트북처럼 생겼는데 화면 옆에 귀여운 그림이 크게 붙어 있어서 아이가 금방 달려오더라고요. 자동차 모양 마우스까지 함께 있어서 책상에 올려두면 진짜 컴퓨터처럼 놀이가 시작돼요.

자판에는 모두 한글과 영어, 숫자가 같이 적혀 있어서 누르는 동안 글자를 자연스럽게 익히기 좋고 방향키와 스페이스바도 있어서 노트북 흉내를 내기에 딱이에요. 노래와 안전, 수학 버튼이 따로 나뉘어 있어서 그날그날 하고 싶은 놀이를 골라서 할 수 있어요. 버튼마다 소리도 조금씩 다르게 들려요.

접어서 보관할 수 있고 크기도 부담스럽지 않아서 거실 테이블이나 아이 방에서 꺼내 쓰기 편해요. 화면이 꺼져 있어도 그림과 버튼만으로 충분히 재미있어 보이더라고요.

이런 장난감을 고민 중이라면 놀이와 공부를 함께 챙길 수 있는 이 노트북도 한 번 살펴보세요."""


def real_profile():
    return sp.StyleProfile.from_dict(json.loads(FIXTURE.read_text(encoding="utf-8"))["profile"])


def bad_controller(*, saving=False):
    """합성 471자 초안과 실측 숫자 프로필을 든 가짜 공급자로 만든 컨트롤러."""
    provider = drafts.FakeDraftsProvider(lambda: [GENERIC], saving=saving, style_profile=real_profile())
    controller = dv.DraftsController(provider, jobs.JobRunner())
    controller.open_target(target_of(GENERIC))
    drive(controller)
    return controller


class StyleCheckViewTest(unittest.TestCase):
    def test_no_profile_means_no_check(self):
        self.assertIsNone(draft_status.style_check(BAD_DRAFT, None, photo_count=10))
        self.assertIsNone(draft_status.style_check(BAD_DRAFT, {"texts": 1}))

    def test_view_model_has_warnings_and_advice_lines(self):
        vm = draft_status.style_check(BAD_DRAFT, real_profile(), photo_count=10)
        self.assertEqual((vm["state"], vm["tone"]), ("todo", "orange"))
        self.assertEqual(vm["text"], T["drf_style_todo"].format(n=vm["count"]))
        self.assertEqual(vm["count"], len(vm["warnings"]))
        self.assertGreaterEqual(vm["count"], 4)
        self.assertTrue(1 <= len(vm["advice"]) <= 3)
        self.assertIn(sp.FACT_NOTE, vm["advice"])
        self.assertIn(T["drf_style_warn_label"], vm["detail"])
        self.assertIn(T["drf_style_advice_label"], vm["detail"])
        self.assertIn("471자", vm["detail"])
        self.assertIn("인사말로 시작해요", vm["detail"])
        for key in ("state", "tone", "text", "a11y", "warnings", "advice", "detail", "count"):
            self.assertIn(key, vm)
        self.assertNotIn("None", json.dumps(vm, ensure_ascii=False))

    def test_ok_draft_is_green(self):
        good = "\n".join(["짧은 한 줄입니다"] * 100 + ["오늘도 재미있었어요 ㅎㅎ", "(직접 확인한 내용입니다)", "다음에도 또 갈까요?"])
        vm = draft_status.style_check(good, real_profile())
        self.assertEqual((vm["state"], vm["tone"], vm["count"]), ("ok", "green", 0))
        self.assertEqual(vm["text"], T["drf_style_ok"])
        self.assertEqual(vm["warnings"], ())
        self.assertIn(sp.VERDICT_OK, vm["advice"])

    def test_a_dict_profile_is_accepted(self):
        prof = real_profile()
        vm = draft_status.style_check(BAD_DRAFT, prof.to_dict(), photo_count=10)
        self.assertEqual(vm, draft_status.style_check(BAD_DRAFT, prof, photo_count=10))


class ControllerStyleCheckTest(unittest.TestCase):
    def test_check_line_follows_the_draft_body_and_photos(self):
        controller = bad_controller()
        self.assertEqual(controller.view()["normal"]["style_check"], controller.style_check_vm())
        self.assertEqual(controller.editor_status()["style_check"], controller.style_check_vm())
        controller.set_body(BAD_DRAFT)
        vm = controller.style_check_vm()
        self.assertEqual(vm["state"], "todo")
        self.assertIn("471자", vm["detail"])
        self.assertNotIn("사진 1장당 글자 수가", vm["detail"])
        self.assertNotIn("문단 구획", vm["detail"])
        with_photos(controller, 10)
        vm = controller.style_check_vm()
        self.assertIn("사진 1장당 글자 수가 적어요", vm["detail"])
        self.assertIn("문단 구획", vm["detail"])
        self.assertEqual(controller.view()["normal"]["style_check"], vm)
        self.assertEqual(controller.editor_status()["style_check"], vm)

    def test_no_draft_no_check_and_no_profile_no_check(self):
        plain = dv.DraftsController(drafts.FakeDraftsProvider(lambda: [GENERIC]), jobs.JobRunner())
        self.assertIsNone(plain.style_check_vm())
        plain.open_target(target_of(GENERIC))
        drive(plain)
        self.assertIsNone(plain.style_check_vm())
        self.assertIsNone(plain.view()["normal"]["style_check"])
        self.assertIsNone(plain.editor_status()["style_check"])

    def test_check_text_never_carries_draft_words(self):
        controller = bad_controller()
        controller.set_body(BAD_DRAFT)
        dumped = json.dumps(controller.view()["normal"]["style_check"], ensure_ascii=False)
        for word in ("장난감 노트북", "마우스", "자판"):
            self.assertNotIn(word, dumped)

    def test_preview_save_is_not_blocked_and_mentions_remaining_count(self):
        controller = with_photos(bad_controller(), 10)
        controller.set_body(BAD_DRAFT)
        count = controller.style_check_vm()["count"]
        status, ended, _results = run_preview(controller)
        self.assertEqual((status, ended), ("started", "saved"))
        self.assertEqual(controller.notice[0], "ok")
        self.assertIn("초안-미리보기-예시.html", controller.notice[1])
        self.assertIn(T["drf_style_saved_suffix"].format(n=count), controller.notice[1])
        self.assertTrue(controller.preview_vm()["enabled"], "문체 경고가 있어도 미리보기 저장은 막지 않는다")

    def test_save_is_not_blocked_and_mentions_remaining_count(self):
        controller = bad_controller(saving=True)
        controller.set_body(BAD_DRAFT)
        count = controller.style_check_vm()["count"]
        results = {}
        status, job = controller.start_save(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
        self.assertEqual(status, "started")
        job.join(30)
        self.assertIn("ok", results)
        ended, _after = controller.apply_saved(results["ok"])
        self.assertEqual(ended, "saved")
        self.assertEqual(controller.notice[0], "ok")
        self.assertIn(T["drf_style_saved_suffix"].format(n=count), controller.notice[1])

    def test_opened_draft_receives_the_profile(self):
        controller = bad_controller(saving=True)
        controller.set_body(BAD_DRAFT)
        results = {}
        _status, job = controller.start_save(on_done=lambda result, _payload: results.setdefault("ok", result))
        job.join(30)
        controller.apply_saved(results["ok"])
        draft_id = controller.saved_id
        plain = dv.DraftsController(controller.provider, jobs.JobRunner())
        opened = {}
        status, job = plain.start_open_saved(draft_id, on_done=lambda result, _payload: opened.setdefault("ok", result))
        job.join(30)
        self.assertEqual(status, "started")
        self.assertTrue(plain.apply_opened(opened["ok"]))
        self.assertEqual(plain.body, BAD_DRAFT)
        self.assertEqual(plain.style_check_vm()["state"], "todo")


class StyleProfileServiceTest(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory(prefix="style-profile-")
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name)
        self.ctx = ss.make_ctx(self.tmp / "data", clock=ss.Clock(), repo="")
        self.first = references.add_reference(self.ctx, title="참고 글 하나", body="첫 줄입니다\n둘째 줄이에요 ㅎㅎ\n셋째 줄입니다 ㅋㅋ")
        self.second = references.add_reference(self.ctx, title="참고 글 둘", body="다른 첫 줄입니다\n다른 둘째 줄이에요 :)")

    def test_two_references_make_a_profile_and_refresh_saves_it(self):
        self.assertEqual(style_profiles.profile_for_draft(self.ctx).texts, 2)
        self.assertFalse(style_profiles.profile_path(self.ctx).exists(), "초안 화면용 읽기는 파일을 만들지 않는다")
        profile = style_profiles.refresh_profile(self.ctx)
        self.assertEqual(profile.texts, 2)
        path = style_profiles.profile_path(self.ctx)
        self.assertTrue(path.exists())
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((saved["schema"], saved["profile"]["texts"]), (style_profiles.SCHEMA, 2))
        self.assertEqual(style_profiles.read_profile(self.ctx), profile)
        self.assertNotIn("첫 줄입니다", path.read_text(encoding="utf-8"), "원문은 프로필 파일에 남지 않는다")

    def test_one_reference_is_not_enough(self):
        references.delete_reference(self.ctx, self.second.ref_id, confirmed=True)
        self.assertIsNone(style_profiles.extract_from_references(self.ctx))
        self.assertIsNone(style_profiles.refresh_profile(self.ctx))
        self.assertFalse(style_profiles.profile_path(self.ctx).exists())
        self.assertIsNone(style_profiles.profile_for_draft(self.ctx))

    def test_broken_or_missing_file_reads_as_none(self):
        self.assertIsNone(style_profiles.read_profile(self.ctx))
        path = style_profiles.profile_path(self.ctx)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{broken", encoding="utf-8")
        self.assertIsNone(style_profiles.read_profile(self.ctx))
        path.write_text(json.dumps({"schema": 99, "profile": {}}), encoding="utf-8")
        self.assertIsNone(style_profiles.read_profile(self.ctx))
        recovered = style_profiles.profile_for_draft(self.ctx)              # 저장 파일이 깨졌으면 등록 참고 글에서 다시 뽑는다(고치거나 지우지 않는다)
        self.assertEqual(recovered.texts, 2)
        self.assertEqual(path.read_text(encoding="utf-8"), json.dumps({"schema": 99, "profile": {}}))

    def test_save_rejects_non_profile(self):
        with self.assertRaises(ValueError):
            style_profiles.save_profile(self.ctx, {"texts": 1})

    def test_reference_ids_pick_up_to_three(self):
        third = references.add_reference(self.ctx, title="참고 글 셋", body="셋째 글 첫 줄\n셋째 글 둘째 줄 ㅎㅎ")
        fourth = references.add_reference(self.ctx, title="참고 글 넷", body="넷째 글 첫 줄\n넷째 글 둘째 줄")
        profile = style_profiles.extract_from_references(self.ctx)
        self.assertEqual(profile.texts, 3, "최근 고친 글 최대 3편만 읽는다")
        picked = style_profiles.extract_from_references(self.ctx, [self.first.ref_id, third.ref_id])
        self.assertEqual(picked.texts, 2)
        self.assertIsNotNone(fourth.ref_id)

    def test_reference_photo_counts_are_passed_when_present(self):
        from types import SimpleNamespace
        from unittest import mock

        self.assertIsNone(style_profiles.extract_from_references(self.ctx).photos_min, "보관 구조에 사진 수가 없으면 None 유지")
        refs = [SimpleNamespace(body="첫 줄입니다\n둘째 줄이에요 ㅎㅎ\n셋째 줄입니다", photo_count=3),
                SimpleNamespace(body="다른 첫 줄입니다\n다른 둘째 줄이에요 :)\n다른 셋째 줄입니다", photo_count=4)]
        with mock.patch.object(style_profiles.references, "open_reference", side_effect=refs):
            profile = style_profiles.extract_from_references(self.ctx)
        self.assertEqual((profile.photos_min, profile.photos_max), (3, 4))
        self.assertIsNotNone(profile.chars_per_photo_min)
        self.assertIsNotNone(profile.photo_paragraph_split)

    def test_stored_reference_photo_counts_flow_into_the_profile_numbers(self):
        """참고 글을 보관할 때 사진 수를 함께 주면(보관 파일의 `photo_count` 칸) 실제 사진 수로 사진 1장당 글자 수·문단 구분 기준이 계산된다."""
        from chanceblog_desktop.content import style_profile as sp
        third = references.add_reference(self.ctx, title="참고 글 셈", body="셋째 글 첫 줄입니다\n셋째 글 둘째 줄이에요 ㅎㅎ\n셋째 글 셋째 줄이에요", photo_count=3)
        self.assertEqual(references.open_reference(self.ctx, third.ref_id).photo_count, 3)
        profile = style_profiles.extract_from_references(self.ctx)
        expected = sp.extract_style_profile([self.first.body, self.second.body, third.body], photo_counts=[None, None, 3])
        self.assertEqual(profile, expected, "사진 수가 있는 글만 그 수로 계산하고 나머지 글은 건너뛴다")
        self.assertEqual((profile.photos_min, profile.photos_max), (3, 3))
        self.assertEqual((profile.chars_per_photo_min, profile.chars_per_photo_max), (expected.chars_per_photo_min, expected.chars_per_photo_max))
        self.assertIsNotNone(profile.chars_per_photo_min, "사진 수를 모르는 글만 있으면 사진 관련 칸은 None 이다")
        self.assertIsNotNone(profile.photo_paragraph_split)

    def test_two_references_with_photo_counts_give_photo_numbers_and_split_judgement(self):
        from chanceblog_desktop.content import style_profile as sp
        references.update_reference(self.ctx, self.first.ref_id, title=self.first.title, body=self.first.body, photo_count=4)
        references.update_reference(self.ctx, self.second.ref_id, title=self.second.title, body=self.second.body, photo_count=2)
        profile = style_profiles.extract_from_references(self.ctx)
        expected = sp.extract_style_profile([self.first.body, self.second.body], photo_counts=[4, 2])
        self.assertEqual(profile, expected)
        self.assertEqual((profile.photos_min, profile.photos_max), (2, 4), "보관 파일에서 읽은 사진 수가 그대로 프로필에 온다")
        self.assertEqual(profile.chars_per_photo_min, round(len(sp._prepare(self.first.body).strip()) / 4))
        self.assertEqual(profile.chars_per_photo_max, round(len(sp._prepare(self.second.body).strip()) / 2))
        self.assertFalse(profile.photo_paragraph_split, "줄이 사진 수의 두 배에 못 미치면 문단 구분이 없다고 본다")
        lines_of = lambda text: len([line for line in text.split("\n") if line.strip()])
        self.assertIs(profile.photo_paragraph_split, all(lines_of(text) >= 2 * count for text, count in ((self.first.body, 4), (self.second.body, 2))))

    def test_quality_safety_nets_show_in_the_view(self):
        vm = draft_status.style_check("AA 건전지 네 개가 필요하고\n건전지 네 개 같이 넣어요\n타요 컴퓨터 고민 중이면", real_profile())
        self.assertEqual((vm["state"], vm["tone"]), ("todo", "orange"))
        self.assertIn("마지막 줄이 문장 중간에서 끊겼어요", vm["detail"])
        self.assertIn("아라비아 숫자·단위 표기(예: 3단계, 1000ppm, 60g)로 바꾸면 읽기 편해요.", vm["detail"])
        self.assertEqual(len(vm["advice"]), 3)
        self.assertIn("마지막 줄이 끊기지 않게 문장을 끝까지 마무리하세요.", vm["advice"][0])


if __name__ == "__main__":
    unittest.main()
