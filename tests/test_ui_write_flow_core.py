"""글쓰기 단일 스텝 흐름(① 주제·레퍼런스 → ② 초안 작성 → ③ 검토·수정 → ④ 발행)의 순수 시험 — PySide6 없이 CI 에서도 돈다.

지키는 것:
  1) 단계 막대는 네 단계의 이름·표시(✓ 끝남 · ● 지금 · ○ 아직)·누를 수 있음·읽기용 이름을 만들고, 갈 수 없는 단계는 막는다.
  2) 참고 URL 은 본문 끝 `참고한 자료` 절에 다시 만들기 없이 그 자리에서 들어가고 빠진다 — 사용자가 고친 제목·본문은 글자 그대로 남는다.
  3) 잘못된 주소·겹치는 주소·10개를 넘는 줄은 넣지 않는다(초안 서비스와 같은 규칙).
  4) 승인·복사·기록이면 4단계(발행), 승인이 풀리면 3단계로 돌아간다. 빈 상태에는 다음 할 일 안내가 있다.
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from chanceblog_desktop.content import draft_body  # noqa: E402
from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import draft_rules as rules, drafts_view as dv, write_flow as wf  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402
from test_ui_drafts_core import GENERIC, drive, made, new_controller, target_of  # noqa: E402


class StepBarTest(unittest.TestCase):
    def test_four_steps_in_order_with_marks_state_and_spoken_names(self):
        items = wf.step_items(2, (1, 2))
        self.assertEqual([item["index"] for item in items], [1, 2, 3, 4])
        self.assertEqual([item["text"] for item in items], [T["drf_wf_step_topics"], T["drf_wf_step_draft"], T["drf_wf_step_review"], T["drf_wf_step_publish"]])
        self.assertEqual([item["state"] for item in items], ["done", "now", "todo", "todo"])
        self.assertEqual([item["mark"] for item in items], ["✓", "●", "○", "○"])
        self.assertEqual([item["enabled"] for item in items], [True, True, False, False])
        self.assertIn("2단계", items[1]["a11y"])
        self.assertIn(T["drf_wf_step_state_now"], items[1]["a11y"])
        for item in items:
            self.assertTrue(item["a11y"])

    def test_only_reachable_steps_can_be_pressed_and_current_step_is_present(self):
        items = wf.step_items(1, (1,))
        self.assertEqual([item["enabled"] for item in items], [True, False, False, False])
        self.assertEqual(items[0]["state"], "now")

    def test_publish_ready_only_after_approval_copy_or_record(self):
        ready = {st.READY_TO_COPY, st.COPY_COMPLETED, st.PUBLISHED_MANUAL}
        for value in (st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.APPROVED):
            self.assertFalse(wf.publish_ready(value), value)
        for value in ready:
            self.assertTrue(wf.publish_ready(value), value)

    def test_after_write_step_goes_to_publish_only_when_publish_ready(self):
        self.assertEqual(wf.step_after_write("approved", st.READY_TO_COPY), 4)
        self.assertEqual(wf.step_after_write("copied", st.COPY_COMPLETED), 4)
        self.assertEqual(wf.step_after_write("recorded", st.PUBLISHED_MANUAL), 4)
        self.assertEqual(wf.step_after_write("approved", st.REVIEW_REQUIRED), 3)
        self.assertEqual(wf.step_after_write("revoked", st.REVIEW_REQUIRED), 3)
        self.assertEqual(wf.step_after_write("edited", st.READY_TO_COPY), 3)
        self.assertEqual(wf.step_after_write("reviewed", st.REVIEW_REQUIRED), 3)

    def test_every_step_has_a_one_line_hint_and_an_empty_state_guidance(self):
        for step in wf.STEPS:
            self.assertTrue(wf.step_title(step) and wf.step_desc(step) and wf.step_hint(step))
            self.assertTrue(wf.current_hint(step))
        self.assertTrue(wf.empty_hint(1, has_draft=False, has_post=False))
        self.assertTrue(wf.empty_hint(2, has_draft=False, has_post=False))
        self.assertTrue(wf.empty_hint(3, has_draft=True, has_post=False))
        self.assertTrue(wf.empty_hint(4, has_draft=True, has_post=False))
        self.assertEqual(wf.empty_hint(3, has_draft=True, has_post=True), "")


class ReferenceBodyTest(unittest.TestCase):
    def test_heading_matches_the_content_constant(self):
        self.assertEqual(wf.REFERENCES_HEADING, draft_body.REFERENCES_HEADING)

    def test_valid_urls_keeps_only_public_https_addresses_deduped_with_a_limit(self):
        text = "https://example.com/a\nhttp://example.com/b\nhttps://user:secret@example.com/c\nnot a url\nhttps://example.com/a\n https://example.com/d "
        self.assertEqual(wf.valid_urls(text), ("https://example.com/a", "https://example.com/d"))
        lines = "\n".join(f"https://example.com/{n}" for n in range(12))
        self.assertEqual(len(wf.valid_urls(lines)), 10)

    def test_apply_reference_urls_replaces_the_trailing_block_and_keeps_the_rest_verbatim(self):
        body = "첫 문단이에요. 고친 곳을 그대로 둬요.\n\n둘째 문단이에요.\n\n참고한 자료\n\nhttps://old.example/x"
        self.assertEqual(wf.apply_reference_urls(body, ["https://new.example/a"]), "첫 문단이에요. 고친 곳을 그대로 둬요.\n\n둘째 문단이에요.\n\n참고한 자료\n\nhttps://new.example/a")
        self.assertEqual(wf.apply_reference_urls(body, []), "첫 문단이에요. 고친 곳을 그대로 둬요.\n\n둘째 문단이에요.")
        self.assertEqual(wf.apply_reference_urls("본문만 있어요.", ["https://new.example/a"]), "본문만 있어요.\n\n참고한 자료\n\nhttps://new.example/a")
        self.assertEqual(wf.apply_reference_urls("본문만 있어요.", []), "본문만 있어요.")

    def test_a_normal_paragraph_naming_the_heading_is_not_stripped(self):
        body = "본문이에요.\n\n참고한 자료\n\n이 절은 사용자가 직접 쓴 글이에요."
        self.assertEqual(wf.split_references(body), (body, False))
        self.assertEqual(wf.apply_reference_urls(body, ["https://new.example/a"]), body + "\n\n참고한 자료\n\nhttps://new.example/a")

    def test_reference_urls_reads_the_trailing_block_and_keeps_only_valid_public_addresses(self):
        body = "본문이에요.\n\n참고한 자료\n\nhttps://example.com/a\n\nhttps://example.com/b"
        self.assertEqual(wf.reference_urls(body), ("https://example.com/a", "https://example.com/b"))
        self.assertEqual(wf.reference_urls("본문만 있어요."), ())
        self.assertEqual(wf.reference_urls("본문이에요.\n\n참고한 자료\n\n이 절은 사용자가 직접 쓴 글이에요."), ())
        mixed = "본문\n\n참고한 자료\n\nhttps://example.com/a\n\nhttp://example.com/insecure\n\nhttps://example.com/a"
        self.assertEqual(wf.reference_urls(mixed), ("https://example.com/a",), "잘못된 줄·겹치는 주소는 뺀다")


class DraftReferenceSyncTest(unittest.TestCase):
    def test_typing_a_url_changes_the_body_at_once_without_remake_confirmation(self):
        controller = made(GENERIC)
        controller.set_body(controller.body + "\n\n내가 고친 문단이에요.")
        edited = controller.body
        controller.set_option("urls", "https://example.com/one")
        self.assertEqual(controller.body, edited + "\n\n참고한 자료\n\nhttps://example.com/one")
        self.assertFalse(controller.options_pending())
        controller.set_option("urls", "https://example.com/one\nhttps://example.com/two")
        self.assertEqual(controller.body, edited + "\n\n참고한 자료\n\nhttps://example.com/one\n\nhttps://example.com/two")
        controller.set_option("urls", "")
        self.assertEqual(controller.body, edited, "비우면 절이 빠지고 고친 본문은 그대로다")

    def test_an_invalid_url_line_stays_in_the_field_but_never_enters_the_body(self):
        controller = made(GENERIC)
        before = controller.body
        controller.set_option("urls", "http://example.com/insecure")
        self.assertEqual(controller.body, before)
        self.assertEqual(controller.fields["urls"], "http://example.com/insecure")

    def test_reference_card_is_always_in_the_view_and_the_url_field_is_not_in_options(self):
        controller = made(GENERIC)
        normal = controller.view()["normal"]
        self.assertEqual(normal["reference"]["title"], T["drf_reference_title"])
        self.assertEqual(normal["reference"]["field"]["name"], "urls")
        self.assertNotIn("urls", [field["name"] for field in normal["options"]["fields"]])
        self.assertIn("ref_links", normal["reference"])

    def test_source_status_counts_the_urls_typed_now(self):
        controller = made(GENERIC)
        self.assertEqual(controller._source_status([], []), T["drf_chk_status"].format(source=T["drf_chk_source_none"], total=0, specific=0))
        controller.set_option("urls", "https://example.com/one")
        self.assertEqual(controller._source_status([], []), T["drf_chk_status"].format(source=T["drf_chk_source_some"].format(n=1), total=0, specific=0))

    def test_step_two_actions_put_bridge_first_and_drop_the_open_button(self):
        controller = made(GENERIC)
        buttons = controller.view()["normal"]["actions"]["buttons"]
        self.assertEqual(buttons[0]["key"], "bridge")
        self.assertEqual(buttons[0]["kind"], "primary")
        self.assertEqual(buttons[0]["text"], T["drf_bridge"])
        self.assertNotIn("open", [item["key"] for item in buttons])
        self.assertEqual(controller.open_button_vm()["text"], T["drf_wf_publish_open"])

    def test_lock_keeps_the_body_unchanged_when_urls_change(self):
        from unittest import mock
        controller = made(GENERIC)
        before = controller.body
        with mock.patch.object(type(controller), "busy", new_callable=mock.PropertyMock, return_value=True):
            controller.set_option("urls", "https://example.com/one")
        self.assertEqual(controller.body, before)

    def test_open_target_with_keep_urls_carries_the_reference_field_into_the_new_draft(self):
        controller = new_controller()
        controller.set_option("urls", "https://example.com/one")
        self.assertEqual(controller.reference_vm()["applied"], "", "초안이 아직 없으면 반영 안내를 보이지 않는다")
        controller.open_target(target_of(GENERIC), keep_urls=True)
        self.assertEqual(controller.fields.get("urls"), "https://example.com/one")
        drive(controller)
        self.assertTrue(controller.body.endswith("\n\n참고한 자료\n\nhttps://example.com/one"))
        reference = controller.view()["normal"]["reference"]
        self.assertEqual(reference["field"]["value"], "https://example.com/one")
        self.assertEqual(reference["applied"], T["drf_reference_applied"])

    def test_open_target_without_the_flag_still_clears_the_reference_field(self):
        controller = made(GENERIC)
        controller.set_option("urls", "https://example.com/one")
        controller.open_target(target_of(GENERIC))
        self.assertNotIn("urls", controller.fields)


class RulesUnchangedTest(unittest.TestCase):
    def test_all_eight_option_fields_still_validate_as_before(self):
        self.assertEqual([name for name, _single in rules.OPTION_FIELDS], ["message", "experience", "opinion", "conclusion", "audience", "must_include", "price_date", "urls"])
        self.assertIn("urls", dict(rules.OPTION_FIELDS))
        self.assertEqual(rules.option_limits()["urls"], (10, 300))


if __name__ == "__main__":
    unittest.main()
