"""첫 실행 연결 마법사(결정 D-1204)의 순수 규칙·문구·저장 시험 — PySide6 없이 돈다.

지키는 것:
  1) 단계 넷(블로그 준비 → 구글 AI 키 → 네이버 검색어 트렌드 → 텔레그램 알림)이 실제 앱의 연결 구조 순서다.
  2) 단계 상태(✓ ● ○)·진행(1/4)·이전/다음·건너뛰기(저장 안 함)·마치기(마지막 단계에서만)·바로 갈 화면(`blogs`/`settings`)이 규칙대로다.
  3) `onboarding.json` 저장은 별도 파일·판 1·두 칸뿐이고, 확인 없이는 쓰지 않으며 깨진 파일은 `.bak` 으로 옮긴 뒤 새로 쓴다(설정 파일은 건드리지 않는다).
  4) 진짜 공급자(`ServiceHomeProvider`)에만 `onboarding_done` 이 있다 — 가짜(예시·시험)는 저절로 열리지 않는다.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import onboarding as service_onboarding  # noqa: E402
from chanceblog_desktop.ui.core import onboarding, onboarding_text, text  # noqa: E402
from chanceblog_desktop.ui.core.services import FakeHomeProvider  # noqa: E402
from chanceblog_desktop.ui.adapters import ServiceHomeProvider  # noqa: E402

T = text.T


class StepsTest(unittest.TestCase):
    def test_four_steps_in_the_real_connection_order(self):
        self.assertEqual(onboarding.STEPS, ("blog", "ai", "naver", "telegram"))
        self.assertEqual(onboarding.TOTAL, 4)
        self.assertEqual([onboarding.STEP_SCREEN[key] for key in onboarding.STEPS], ["blogs", "settings", "settings", "settings"])
        self.assertEqual(onboarding.ACTION_SCREENS, ("blogs", "settings"))

    def test_step_moves_forward_and_back_and_stops_at_the_ends(self):
        item = onboarding.Onboarding()
        self.assertEqual(item.step, 0)
        self.assertFalse(item.back(), "첫 단계에서는 뒤로 못 간다")
        self.assertTrue(item.advance())
        self.assertEqual(item.current, "ai")
        self.assertTrue(item.back())
        self.assertEqual(item.current, "blog")
        for expected in ("ai", "naver", "telegram"):
            self.assertTrue(item.advance())
            self.assertEqual(item.current, expected)
        self.assertTrue(item.last)
        self.assertFalse(item.advance(), "마지막 단계에서는 더 가지 않는다")

    def test_the_step_number_is_always_inside_the_four_steps(self):
        for value, expected in ((None, 0), ("x", 0), (True, 0), (99, 3), (-5, 0), (2, 2), ("2", 2)):
            self.assertEqual(onboarding.Onboarding(value).step, expected, value)

    def test_finish_only_works_on_the_last_step_and_skip_never_saves(self):
        first = onboarding.Onboarding()
        self.assertFalse(first.finish(), "첫 단계에서는 마칠 수 없다")
        self.assertFalse(first.skip(), "건너뛰기는 마치지 않았다(거짓)")
        self.assertEqual(first.step, 0, "건너뛰기는 단계를 바꾸지 않는다")
        last = onboarding.Onboarding(3)
        self.assertTrue(last.finish())
        self.assertTrue(last.skip() is False)

    def test_the_states_are_done_now_and_todo(self):
        self.assertEqual(onboarding.Onboarding(0).step_states(), ["now", "todo", "todo", "todo"])
        self.assertEqual(onboarding.Onboarding(2).step_states(), ["done", "done", "now", "todo"])
        self.assertEqual(onboarding.Onboarding(3).step_states(), ["done", "done", "done", "now"])

    def test_the_action_goes_to_the_real_screen_for_each_step(self):
        screens = [onboarding.Onboarding(index).action()["screen"] for index in range(4)]
        self.assertEqual(screens, ["blogs", "settings", "settings", "settings"])
        first = onboarding.Onboarding(0).action()
        self.assertEqual(first["text"], T["onb_action_blogs"])
        self.assertEqual(first["a11y"], T["onb_action_blogs_a11y"])
        second = onboarding.Onboarding(1).action()
        self.assertEqual(second["text"], T["onb_action_settings"])
        self.assertIn(T["onb_step_ai_title"], second["a11y"])


class ViewTest(unittest.TestCase):
    def test_the_first_view_has_the_title_progress_reason_steps_and_four_buttons(self):
        view = onboarding.Onboarding().view()
        self.assertEqual(view["title"], "첫 실행 연결 마법사")
        self.assertEqual(view["progress"], "1/4단계 · 블로그 준비")
        self.assertEqual(view["heading"], "블로그 준비")
        self.assertIn(T["onb_step_blog_desc"], view["desc"])
        self.assertEqual([item["mark"] for item in view["steps"]], ["●", "○", "○", "○"])
        self.assertEqual([item["state"] for item in view["steps"]], ["now", "todo", "todo", "todo"])
        self.assertEqual([item["key"] for item in view["buttons"]], ["skip", "action", "next"])
        self.assertEqual([item["kind"] for item in view["buttons"]].count("primary"), 1, "주요 단추는 하나")
        self.assertNotIn("prev", [item["key"] for item in view["buttons"]], "첫 단계에는 이전이 없다")
        for needle in ("1/4단계 · 블로그 준비", T["onb_step_blog_desc"], T["onb_steps_heading"], f"● 1. {T['onb_step_blog_title']}", f"○ 4. {T['onb_step_telegram_title']}"):
            self.assertIn(needle, view["body"], needle)

    def test_the_last_view_has_finish_and_prev_and_marks_every_earlier_step_done(self):
        view = onboarding.Onboarding(3).view()
        self.assertEqual(view["progress"], "4/4단계 · 텔레그램 알림 (선택)")
        self.assertEqual([item["mark"] for item in view["steps"]], ["✓", "✓", "✓", "●"])
        keys = [item["key"] for item in view["buttons"]]
        self.assertEqual(keys, ["prev", "skip", "action", "finish"])
        self.assertEqual(view["buttons"][-1]["text"], "마치기")
        self.assertEqual(view["buttons"][-1]["kind"], "primary")
        self.assertTrue(view["last"])

    def test_every_step_has_a_title_a_reason_and_a_unique_summary(self):
        headings, bodies = [], []
        for index in range(4):
            view = onboarding.Onboarding(index).view()
            headings.append(view["heading"])
            bodies.append(view["desc"])
            self.assertTrue(view["desc"].strip())
            self.assertNotIn("\n", view["desc"], "설명은 한 덩어리 글")
            self.assertTrue(all(item["a11y"].strip() for item in view["steps"]))
            self.assertTrue(all(item["a11y"].strip() for item in view["buttons"]))
        self.assertEqual(len(set(headings)), 4)
        self.assertEqual(len(set(bodies)), 4)

    def test_the_wizard_text_has_no_forbidden_word_no_url_no_code(self):
        for key, value in onboarding_text.ONBOARDING_T.items():
            with self.subTest(key=key):
                self.assertTrue(value.strip(), key)
                for word in text.FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotIn("http://", value)
                self.assertNotIn("https://", value)
                self.assertEqual(T[key], value, "T 에 합쳐져 있다")
        self.assertTrue(all(key.startswith("onb_") for key in onboarding_text.ONBOARDING_T))


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = service_onboarding.state_path(self.root)

    def files(self):
        return sorted(path.name for path in self.root.iterdir())

    def test_the_file_is_a_separate_json_with_only_schema_and_done(self):
        self.assertEqual(self.path.name, "onboarding.json")
        self.assertEqual(self.files(), [], "읽기만으로는 파일을 만들지 않는다")
        self.assertFalse(service_onboarding.read_done(self.path))
        self.assertTrue(service_onboarding.mark_done(self.path, confirmed=True))
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"schema": 1, "done": True})
        self.assertTrue(service_onboarding.read_done(self.path))
        self.assertEqual(self.files(), ["onboarding.json"], "임시 파일이 남지 않는다")
        self.assertFalse((self.root / "settings.json").exists(), "설정 파일은 건드리지 않는다")

    def test_marking_again_does_not_rewrite_the_file(self):
        service_onboarding.mark_done(self.path, confirmed=True)
        before = self.path.stat()
        self.assertTrue(service_onboarding.mark_done(self.path, confirmed=True))
        after = self.path.stat()
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))

    def test_without_confirmation_it_does_nothing(self):
        with self.assertRaises(AppError) as caught:
            service_onboarding.mark_done(self.path, confirmed=False)
        self.assertEqual(caught.exception.code, "CONFIRMATION_REQUIRED")
        self.assertEqual(self.files(), [])

    def test_a_broken_or_foreign_file_reads_as_not_done_and_is_kept_as_bak_before_rewriting(self):
        for raw in ("{ 깨진 파일", json.dumps({"schema": 1, "done": "yes"}), json.dumps({"schema": 2, "done": True}), json.dumps({"schema": 1, "done": True, "extra": 1}), "x" * 2000):
            self.path.write_text(raw, encoding="utf-8")
            self.assertFalse(service_onboarding.read_done(self.path), raw[:30])
            self.assertTrue(service_onboarding.mark_done(self.path, confirmed=True))
            self.assertTrue(service_onboarding.read_done(self.path))
            self.assertTrue((self.root / "onboarding.json.bak").is_file(), "잘못된 파일은 지우지 않고 옮겨 둔다")
            (self.root / "onboarding.json.bak").unlink()
            self.assertFalse(service_onboarding.read_done(self.root / "onboarding.json.bak"))

    def test_done_false_also_reads_as_not_done(self):
        self.path.write_text(json.dumps({"schema": 1, "done": False}), encoding="utf-8")
        self.assertFalse(service_onboarding.read_done(self.path))

    def test_the_service_provider_has_the_onboarding_doors_and_the_fake_provider_does_not(self):
        provider = ServiceHomeProvider(data_dir=str(self.root))
        self.assertTrue(callable(getattr(provider, "onboarding_done", None)))
        self.assertFalse(provider.onboarding_done())
        self.assertTrue(provider.mark_onboarding_done())
        self.assertTrue(provider.onboarding_done())
        self.assertTrue((self.root / "onboarding.json").is_file())
        self.assertFalse(hasattr(FakeHomeProvider(), "onboarding_done"), "가짜 공급자·예시 화면은 마법사를 저절로 열지 않는다")

    def test_the_provider_reads_a_missing_folder_as_a_first_run_and_fails_closed_on_write_errors(self):
        provider = ServiceHomeProvider(data_dir=str(self.root / "missing-folder"))
        self.assertFalse(provider.onboarding_done(), "처음 쓰는 PC(데이터 폴더가 아직 없음)는 아직 마치지 않음이다")
        (self.root / "onboarding.json").mkdir()
        self.assertFalse(provider.onboarding_done(), "파일 자리에 폴더가 있어 읽지 못해도 예외 없이 '아직' 으로 읽는다")
        blocked = self.root / "not-a-folder"
        blocked.write_text("x", encoding="utf-8")
        broken = ServiceHomeProvider(data_dir=str(blocked))
        self.assertFalse(broken.mark_onboarding_done(), "데이터 폴더 자리가 파일이라 쓰지 못하면 거짓 — 셸이 한 줄로 알린다")


if __name__ == "__main__":
    unittest.main()
