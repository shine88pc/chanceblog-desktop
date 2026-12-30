"""초안 완성도 한 줄 점검과 레퍼런스 반영 상태 한 줄(결정 D-1205)의 순수 층 시험 — PySide6 없이 돈다(CI 와 같은 조건).

지키는 것:
  1) 초안 완성도 — 제목·사진 배치(본문 `{{사진 N}}` 자리표시자와 사진 정리의 사진 수·확인)·해시태그의 빠짐/있음을 한 줄로 말한다.
     제목×사진×해시태그 여덟 조합 모두에서 `state`·`missing`·`items` 가 맞고, 사진은 없는 사진 자리·확인하지 않은 사진·본문에 자리가 없는 사진·겹친 자리·어긋난 자리를 각각 다른 문장으로 짚는다.
  2) 레퍼런스 반영 상태 — `참고 URL` 칸과 본문 끝 `참고한 자료` 절만 보고 `applied`·`partial`·`pending`·`none` 을 가른다.
     **주소(URL)는 어떤 값에도 담지 않는다**(개수만 센다) — 점검 문장 어디에도 주소 조각이 없음을 못박는다.
  3) 초안 컨트롤러 — 초안이 있을 때만 완성도 뷰모델을 만들고, 제목·본문·사진·참고 URL 을 바꾸면 그 자리에서 문장이 바뀐다(저장·파일 쓰기 없음).
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from test_ui_drafts_core import GENERIC, made_from  # noqa: E402

from chanceblog_desktop.content import photo_manifest as pm  # noqa: E402
from chanceblog_desktop.ui.core import draft_status, draft_text  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402


def photo_path(number):
    return f"C:/Users/UNIQ-USERDIR-d5k/Pictures/UNIQ-FILE-d5k-{number:02d}.jpg"


def manifest_of(count=0, confirmed=()):
    """사진 `count`장의 사진 목록 — `confirmed` 에 든 번호만 `확인했어요`. 번호는 1부터(`p001` …)."""
    photos = tuple(pm.Photo(pm.photo_id_of(number), photo_path(number), number, "음식", confirmed_by_user=number in confirmed) for number in range(1, count + 1))
    return pm.PhotoManifest(photos)


URL_ONE = "https://example.com/ref-one"
URL_TWO = "https://example.com/ref-two"


class CompletenessTest(unittest.TestCase):
    def test_all_three_present_is_one_complete_line(self):
        body = "{{사진 1}}\n\n본문\n\n{{사진 2}}"
        vm = draft_status.completeness("예시 제목", body, ("태그하나", "태그둘"), manifest_of(2, confirmed=(1, 2)))
        self.assertEqual((vm["state"], vm["tone"], vm["missing"]), ("ok", "green", ()))
        self.assertEqual(vm["text"], T["drf_check_ok"].format(photos=2, places=2, tags=2))
        self.assertIn("모두 있어요", vm["text"])
        self.assertEqual([item["ok"] for item in vm["items"]], [True, True, True])
        self.assertEqual(vm["a11y"], vm["text"])

    def test_every_title_photo_tag_combination_reports_what_is_missing(self):
        body = "{{사진 1}}\n\n본문"
        for has_title in (True, False):
            for has_photo in (True, False):
                for has_tags in (True, False):
                    with self.subTest(title=has_title, photo=has_photo, tags=has_tags):
                        title = "예시 제목" if has_title else "   "
                        manifest = manifest_of(1, confirmed=(1,)) if has_photo else manifest_of()
                        tags = ("예시태그",) if has_tags else ()
                        vm = draft_status.completeness(title, body if has_photo else "본문", tags, manifest)
                        expected = tuple(key for key, ok in (("title", has_title), ("photos", has_photo), ("tags", has_tags)) if not ok)
                        self.assertEqual(vm["missing"], expected)
                        self.assertEqual(vm["state"], "todo" if expected else "ok")
                        self.assertEqual(vm["tone"], "orange" if expected else "green")
                        if "title" in expected:
                            self.assertIn(T["drf_check_title_missing"], vm["text"])
                        if "tags" in expected:
                            self.assertIn(T["drf_check_tags_missing"], vm["text"])
                        if expected:
                            self.assertEqual(vm["text"], T["drf_check_todo"].format(n=len(expected), parts=" · ".join(item["text"] for item in vm["items"] if not item["ok"])))
                            self.assertIn("{n}", T["drf_check_todo"])

    def test_no_photos_at_all_is_reported_as_no_photo(self):
        vm = draft_status.completeness("예시 제목", "본문", ("예시태그",), manifest_of())
        self.assertEqual(vm["missing"], ("photos",))
        self.assertIn(T["drf_check_photos_none"], vm["text"])

    def test_photos_not_confirmed_yet_say_so(self):
        vm = draft_status.completeness("예시 제목", "본문", ("예시태그",), manifest_of(2))
        self.assertEqual(vm["missing"], ("photos",))
        self.assertIn(T["drf_check_photos_unconfirmed_all"].format(n=2), vm["text"])

    def test_a_confirmed_photo_without_a_placeholder_names_its_number(self):
        vm = draft_status.completeness("예시 제목", "본문", ("예시태그",), manifest_of(2, confirmed=(2,)))
        self.assertEqual(vm["missing"], ("photos",))
        self.assertEqual(vm["items"][1]["text"], T["drf_check_photos_missing"].format(numbers="2"))
        self.assertIn("2번", vm["text"])

    def test_a_placeholder_without_a_photo_and_an_unconfirmed_placeholder_are_named(self):
        dangling = draft_status.completeness("예시 제목", "본문 {{사진 3}}", ("예시태그",), manifest_of(1, confirmed=(1,)))
        self.assertEqual(dangling["items"][1]["text"], T["drf_check_photos_dangling"].format(numbers="3"))
        unconfirmed = draft_status.completeness("예시 제목", "{{사진 1}}\n본문", ("예시태그",), manifest_of(1))
        self.assertEqual(unconfirmed["items"][1]["text"], T["drf_check_photos_unconfirmed"].format(numbers="1"))

    def test_repeated_mismatched_and_extra_braces_are_not_ok(self):
        repeated = draft_status.completeness("예시 제목", "{{사진 1}} {{사진 1}}", ("예시태그",), manifest_of(1, confirmed=(1,)))
        self.assertEqual(repeated["items"][1]["text"], T["drf_check_photos_repeated"].format(numbers="1"))
        order = draft_status.completeness("예시 제목", "{{사진 2}}\n\n{{사진 1}}", ("예시태그",), manifest_of(2, confirmed=(1, 2)))
        self.assertEqual(order["items"][1]["text"], T["drf_check_photos_mismatch"])
        stray = draft_status.completeness("예시 제목", "{{사진 1}}\n\n{{이름}}", ("예시태그",), manifest_of(1, confirmed=(1,)))
        self.assertEqual(stray["items"][1]["text"], T["drf_check_photos_mismatch"])

    def test_a_blank_title_or_empty_tags_are_missing(self):
        vm = draft_status.completeness("", "{{사진 1}}", (), manifest_of(1, confirmed=(1,)))
        self.assertEqual(vm["missing"], ("title", "tags"))
        self.assertEqual(vm["items"][0]["text"], T["drf_check_title_missing"])
        self.assertEqual(vm["items"][2]["text"], T["drf_check_tags_missing"])
        ok = draft_status.completeness("예시 제목", "{{사진 1}}", ("예시태그", "둘째"), manifest_of(1, confirmed=(1,)))
        self.assertEqual(ok["items"][2]["text"], T["drf_check_tags_ok"].format(n=2))

    def test_the_check_never_puts_a_path_or_file_name_in_its_text(self):
        vm = draft_status.completeness("예시 제목", "{{사진 1}}", ("예시태그",), manifest_of(1, confirmed=(1,)))
        dumped = json.dumps(vm, ensure_ascii=False)
        self.assertNotIn("UNIQ-", dumped)
        self.assertNotIn("C:/", dumped)
        self.assertNotIn(".jpg", dumped)


class ReferenceStatusTest(unittest.TestCase):
    def test_no_reference_is_a_none_line(self):
        vm = draft_status.reference_status("", "", has_draft=True)
        self.assertEqual((vm["state"], vm["tone"], vm["count"]), ("none", "slate", 0))
        self.assertEqual(vm["text"], T["drf_refstat_none"])

    def test_text_in_the_field_without_a_usable_url_says_none_valid(self):
        vm = draft_status.reference_status("http://example.com/plain", "본문", has_draft=True)
        self.assertEqual(vm["state"], "none")
        self.assertEqual(vm["text"], T["drf_refstat_no_valid"])

    def test_before_a_draft_exists_the_field_is_waiting(self):
        vm = draft_status.reference_status(URL_ONE, "", has_draft=False)
        self.assertEqual((vm["state"], vm["tone"], vm["count"]), ("pending", "orange", 0))
        self.assertEqual(vm["text"], T["drf_refstat_waiting"].format(n=1))

    def test_urls_in_the_field_that_are_not_in_the_body_are_pending(self):
        vm = draft_status.reference_status(URL_ONE, "본문만 있어요", has_draft=True)
        self.assertEqual(vm["state"], "pending")
        self.assertEqual(vm["text"], T["drf_refstat_pending"].format(n=1))

    def test_urls_reflected_in_the_body_are_applied(self):
        body = "본문\n\n참고한 자료\n\n" + URL_ONE
        vm = draft_status.reference_status(URL_ONE, body, has_draft=True)
        self.assertEqual((vm["state"], vm["tone"], vm["count"]), ("applied", "green", 1))
        self.assertEqual(vm["text"], T["drf_refstat_applied"].format(n=1))

    def test_a_body_section_without_the_field_still_counts_as_reflected(self):
        body = "본문\n\n참고한 자료\n\n" + URL_ONE + "\n\n" + URL_TWO
        vm = draft_status.reference_status("", body, has_draft=True)
        self.assertEqual((vm["state"], vm["count"]), ("applied", 2))

    def test_only_some_of_the_field_urls_in_the_body_is_partial(self):
        body = "본문\n\n참고한 자료\n\n" + URL_ONE
        vm = draft_status.reference_status(URL_ONE + "\n" + URL_TWO, body, has_draft=True)
        self.assertEqual((vm["state"], vm["count"]), ("partial", 1))
        self.assertEqual(vm["text"], T["drf_refstat_partial"].format(field=2, body=1))

    def test_the_status_never_contains_the_url_itself(self):
        body = "본문\n\n참고한 자료\n\n" + URL_ONE
        views = [draft_status.reference_status(text, body_now, has_draft=draft)
                 for text, body_now, draft in (("", "", True), ("http://example.com/plain", "", True), (URL_ONE, "", False), (URL_ONE, "본문", True), (URL_ONE, body, True),
                                               (URL_ONE + "\n" + URL_TWO, body, True), ("", "본문\n\n참고한 자료\n\n" + URL_TWO, True))]
        for vm in views:
            with self.subTest(state=vm["state"]):
                dumped = json.dumps(vm, ensure_ascii=False)
                self.assertNotIn("example.com", dumped)
                self.assertNotIn("http", dumped.replace("https 주소", ""))
                self.assertNotIn("ref-one", dumped)
                self.assertNotIn("ref-two", dumped)


class ControllerTest(unittest.TestCase):
    def test_no_draft_means_no_completeness_but_the_reference_status_is_there(self):
        from chanceblog_desktop.ui.core import drafts, drafts_view as dv, jobs
        controller = dv.DraftsController(drafts.FakeDraftsProvider(lambda: [], 0.0), jobs.JobRunner())
        self.assertIsNone(controller.completeness_vm())
        self.assertIsNone(controller.editor_status()["completeness"])
        self.assertEqual(controller.reference_vm()["status"]["state"], "none")

    def test_the_draft_view_model_has_the_completeness_line_and_changes_with_the_text(self):
        controller = made_from(GENERIC)
        normal = controller.view()["normal"]
        self.assertEqual(normal["completeness"], controller.completeness_vm())
        self.assertEqual(normal["completeness"]["missing"], ("photos",), "사진을 넣지 않은 기본 초안은 사진이 빠졌다고 말한다")
        self.assertEqual(controller.editor_status()["completeness"], normal["completeness"])
        controller.set_title("")
        self.assertEqual(controller.completeness_vm()["missing"], ("title", "photos"))
        self.assertEqual(controller.editor_status()["completeness"], controller.completeness_vm())

    def test_adding_and_confirming_photos_and_placing_them_changes_the_line(self):
        controller = made_from(GENERIC)
        controller.photos.add_paths([photo_path(1), photo_path(2)])
        self.assertIn(T["drf_check_photos_unconfirmed_all"].format(n=2), controller.completeness_vm()["text"])
        controller.photos.confirm("p001", True)
        controller.photos.confirm("p002", True)
        self.assertIn(T["drf_check_photos_missing"].format(numbers="1, 2"), controller.completeness_vm()["text"])
        controller.set_body("{{사진 1}}\n\n본문\n\n{{사진 2}}")
        vm = controller.completeness_vm()
        self.assertEqual((vm["state"], vm["missing"]), ("ok", ()))
        self.assertIn("사진 2장(자리 2개)", vm["text"])

    def test_reference_status_follows_the_url_field_and_the_body_section(self):
        controller = made_from(GENERIC)
        reference = controller.view()["normal"]["reference"]
        self.assertEqual(reference["status"]["state"], "none")
        controller.set_option("urls", URL_ONE)
        reference = controller.view()["normal"]["reference"]
        self.assertEqual((reference["status"]["state"], reference["status"]["count"]), ("applied", 1))
        self.assertTrue(controller.body.endswith("참고한 자료\n\n" + URL_ONE))
        controller.set_option("urls", "")
        self.assertEqual(controller.view()["normal"]["reference"]["status"]["state"], "none")
        self.assertNotIn("참고한 자료", controller.body)

    def test_the_reference_status_is_in_the_card_vm_but_never_the_url(self):
        controller = made_from(GENERIC)
        controller.set_option("urls", URL_ONE)
        reference = controller.view()["normal"]["reference"]
        dumped = json.dumps(reference["status"], ensure_ascii=False)
        self.assertNotIn(URL_ONE, dumped)
        self.assertNotIn("example.com", dumped)
        self.assertEqual(reference["status"]["text"], T["drf_refstat_applied"].format(n=1))
        self.assertEqual(reference["field"]["value"], URL_ONE, "입력 칸에 적힌 글은 그대로 보인다(칸 자체는 원래부터 주소를 보여 준다)")

    def test_the_step_one_reference_vm_carries_a_waiting_status(self):
        controller = made_from(GENERIC)
        controller.leave()
        controller.set_option("urls", URL_ONE)
        vm = controller.reference_vm()
        self.assertEqual(vm["status"]["state"], "pending")
        self.assertEqual(vm["status"]["text"], T["drf_refstat_waiting"].format(n=1))
        self.assertEqual(vm["applied"], "")


class TextAndSourceTest(unittest.TestCase):
    def test_every_new_text_key_is_used_and_registers_in_the_shared_table(self):
        keys = [key for key in draft_text.DRAFT_T if key.startswith(("drf_check_", "drf_refstat_"))]
        self.assertGreaterEqual(len(keys), 20)
        sources = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "draft_status.py",
                                                                          ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "drafts_view.py"))
        for key in keys:
            with self.subTest(key=key):
                self.assertIn(key, sources, "새 문구 열쇠는 순수 층(`draft_status.py`·`drafts_view.py`)이 쓴다")
                self.assertEqual(T[key], draft_text.DRAFT_T[key])

    def test_the_module_is_pure_no_file_no_network_no_clock(self):
        source = (ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "draft_status.py").read_text(encoding="utf-8")
        for forbidden in ("open(", "write_text", "subprocess", "socket", "urllib", "http.client", "datetime", "time.time(", "PySide6"):
            self.assertNotIn(forbidden, source, forbidden)
        self.assertNotIn("://", source)
        self.assertNotIn("example.com", source)


if __name__ == "__main__":
    unittest.main()
