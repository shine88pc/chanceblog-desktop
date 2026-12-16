"""글 고치기(POSTEDIT, 결정 D-1060 이후)의 순수 부분 시험(PySide6 없이 돈다 — CI 와 같은 조건) — 어느 글을 고칠 수 있나·분량 줄·같은 제목 안내·'어떻게 고치나' 문장·편집 모드의 상태 기계(읽기 → 고치기 → 저장·취소·세 갈래 확인).

지키는 것:
  1) **서비스 규칙 그대로**: 고치면 되돌아가는 플랫폼(`resets`)은 모델(`ContentProject.edit`)이 실제로 되돌리는 것과 같고, 밖으로 나간 상태(`OUTBOUND`)가 하나라도 있는 글은 고치지 않는다 — 서비스에 새 상태가 생기면 이 시험이 빨개져 정하게 한다.
  2) 분량 줄의 숫자는 모두 공급자(`measure_body` — 서비스의 `readable_chars`·`LENGTH_MIN`)에서 오고, 화면의 규칙·상태 모듈 둘(`post_rules`·`posts_view`)의 코드에는 그 숫자가 없다(공급자의 기준표를 바꾸면 줄이 따라 바뀐다). 쉼표가 든 숫자는 그 시험이 못 잡아, 글자표의 안내 문장 하나(`post_gate_len_body`)는 기준표와 따로 견준다.
  3) 편집 모드: 원고를 읽는 중 → 고치는 중(고친 곳이 있나)·저장(되돌아가는 플랫폼이 있으면 확인창이 먼저)·취소·세 갈래 확인창. 저장이 끝나면 **승인 쪽 상태(검토 결과·승인 확인 표시)를 버려** 옛 결과로 승인할 수 없다. 저장하지 못해도 고친 글은 그대로다.
  4) 올라간 글은 `글 고치기` 가 숨고 `복제해서 새 글로 가져오기` 가 대신 있다. 걸린 글의 안내는 고칠 수 있는 글에서 '이 글 고치기', 올라간 글에서 '복제해서 새 글로 가져오기' 를 가리킨다.
가짜 비밀은 조립한 문자열이고 실제 글·블로그 이름은 어디에도 없다.
"""
import ast
import dataclasses
import functools
import re
import sys
import threading
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_support as ss  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.content.model import ContentProject  # noqa: E402
from chanceblog_desktop.ui.core import app_state, jobs, post_fake, post_rules as rules, post_text, posts, posts_view, text  # noqa: E402

T = text.T
SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
RAW = {"category": "생활", "lang": "ko", "image_url": "https://img.example.invalid/a.jpg", "tags": "에너지, 습관", "description": ""}
LONG = post_fake.sample_text()
SHORT = "## 짧은 글\n\n아주 짧은 예시 글이에요."
KEY = ss.KEY
ALL_STATUSES = (st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.APPROVED, st.COMMITTED, st.PUSHED, st.MERGE_PENDING, st.PUBLISHED, st.DRAFT_SAVED, st.READY_TO_COPY, st.COPY_COMPLETED, st.PUBLISHED_MANUAL, st.PUBLISH_FAILED)


def make(body=SHORT, title="고칠 글", **kwargs):
    """가짜 공급자에 글 하나만 있는 컨트롤러(목록을 읽어 두었다) → (컨트롤러, 글 번호)."""
    provider = post_fake.FakePostsProvider("empty", **kwargs)
    project_id = provider.add_post(title, body)
    controller = posts_view.PostsController(provider, jobs.JobRunner())
    controller.apply_loaded(provider.load_posts(SAFE, NEVER))
    return controller, project_id


def hold_calls(provider, *names):
    """시간(`delay`)이 아니라 **신호**로 '쓰기가 도는 동안' 을 붙잡는다 — `delay` 는 PC 가 시험의 확인 단계보다 오래 멈추면 일이 먼저 끝나 시험이 빨개진다(공용 PC 에서 Qt 시험이 실제로 그랬다).
    이름이 든 공급자 일(`edit_post`·`review_post`·`import_post` …)은 돌려받은 `release` 를 `set()` 하기 전에는 끝나지 않고(그 일이 취소되면 멈춘다), 시작하면 `started` 가 선다 → (release, started).
    시험은 `addCleanup(release.set)` 으로 실패해도 풀어서 일꾼이 매달리지 않게 한다."""
    release, started = threading.Event(), threading.Event()
    original = provider._enter

    def held(name, cancelled):
        if name in names:
            started.set()
            while not release.wait(0.02):
                if cancelled():
                    raise jobs.JobCancelled()
        original(name, cancelled)

    provider._enter = held
    return release, started


def open_post(controller, project_id):
    results = {}
    status, job = controller.start_open(project_id, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    assert status == "started", status
    job.join(10)
    controller.apply_detail(results["ok"])


def reload_detail(controller):
    results = {}
    job = controller.reload_detail(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    job.join(10)
    assert controller.apply_detail(results["ok"])


def begin_edit(controller, focus="body_start", copy=False):
    """`글 고치기`(또는 복제)를 눌러 원고를 읽고 결과를 받는다 → (받은 결과 종류, 원고)."""
    results = {}
    status, job = controller.start_edit(focus, copy, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    if status != "started":
        return status, None
    job.join(10)
    if "ok" in results:
        return controller.apply_source(results["ok"])
    return controller.apply_source_failed(results["failed"]), None


def drive(controller, starter):
    """쓰기를 시작하고 끝까지 기다려 결과를 받는다 → (시작 상태, 끝난 일, 셸이 할 일)."""
    results = {}
    status, job = starter(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    if status != "started":
        return status, job, None
    job.join(10)
    if "ok" in results:
        return status, "ok", controller.apply_write_ok(results["ok"])
    return status, "failed", controller.apply_write_failed(results["failed"])


def save(controller, title=None, body=None, confirm=True):
    """저장을 누른다 — 되돌아가는 플랫폼이 있으면 확인창을 먼저 본 것으로 친다(`confirm`)."""
    title = controller.edit_title if title is None else title
    body = controller.edit_body if body is None else body
    controller.edit_text_changed(title, body)
    if confirm:
        controller.edit_save_dialog()
    return drive(controller, lambda **cb: controller.start_edit_save(title, body, **cb))


def review_pages(controller, raw=None):
    return drive(controller, lambda **cb: controller.start_review(posts.PAGES, dict(raw or RAW), **cb))


def set_status(provider, project_id, platform, status):
    """상태를 직접 놓는다(가짜 저장소 — 모델의 전이 규칙을 건너뛴다. '이런 상태의 글이 있을 때' 를 만들려는 시험 장치다)."""
    provider.projects[project_id].variants[platform].status = status


class PostEditRulesTest(unittest.TestCase):
    def detail_with(self, **statuses):
        """플랫폼 상태를 주면 그 상태의 글 모습(없는 플랫폼은 시작 전) — 칩 셋 밖의 Blogger 는 `blogger_en`·`blogger_ko` 로 준다."""
        platforms = tuple(posts.PlatformStatus(key, statuses.get(key, st.NOT_STARTED)) for key in posts.PLATFORMS)
        others = tuple((key, statuses.get(key, st.NOT_STARTED)) for key in ("blogger_en", "blogger_ko"))
        return posts.PostDetail("p1", "제목", 1, "", "", platforms, None, False, None, (), others)

    def test_the_platforms_that_reset_are_exactly_what_the_service_model_resets(self):
        """서비스 규칙 그대로 — 상태마다 모델(`ContentProject.edit`)이 실제로 되돌리는지와 `rules.edit_state` 의 `resets` 가 같다(화면이 규칙을 따로 만들지 않았다는 증거)."""
        for platform in st.PLATFORMS:
            for status in st.statuses(platform):
                with self.subTest(platform=platform, status=status):
                    project = ContentProject.new("제목", "본문이에요", now="2026-11-02T01:30:12Z")
                    project.variants[platform].status = status
                    changed = project.edit(title="다른 제목", now="2026-11-02T01:30:13Z")
                    self.assertTrue(changed)
                    reset_by_model = project.variants[platform].status != status
                    predicted = (platform, status) in rules.edit_state(self.detail_with(**{platform: status}))["resets"]
                    self.assertEqual(predicted, reset_by_model)

    def test_a_state_the_service_does_not_reset_is_either_harmless_or_blocked_by_the_screen(self):
        """새 상태가 서비스에 생겨도 조용히 지나가지 않는다 — 서비스가 되돌리지 않는 상태(올라간 내용이 있는 '과거의 사실')는 시작 전·글 만듦이 아니면 모두 화면이 막는 쪽(`OUTBOUND`)에 있어야 한다."""
        not_reset = set(ALL_STATUSES) - st.RESET_ON_EDIT
        self.assertEqual(not_reset - {st.NOT_STARTED, st.DRAFT_GENERATED} - rules.OUTBOUND, set(), "고치면 올린 내용과 달라지는 상태가 화면의 막는 목록에 빠졌다")
        self.assertEqual(rules.OUTBOUND - st.RESET_ON_EDIT, {st.COMMITTED, st.PUSHED, st.MERGE_PENDING, st.PUBLISHED, st.PUBLISHED_MANUAL}, "서비스가 '과거의 사실' 로 두는 상태 다섯은 모두 막는다")
        self.assertEqual(rules.OUTBOUND & st.RESET_ON_EDIT, {st.DRAFT_SAVED}, "서비스가 되돌리지만 화면이 따로 막는 것은 Blogger 초안 저장함 하나뿐이다(D-1061)")
        self.assertEqual(rules.APPROVAL_STATES, {st.APPROVED, st.READY_TO_COPY, st.COPY_COMPLETED}, "'승인이 풀려요' 라고 말하는 상태")
        self.assertLessEqual(rules.APPROVAL_STATES, st.RESET_ON_EDIT)

    def test_every_status_of_every_platform_is_allowed_unless_it_has_gone_outside(self):
        for platform in st.PLATFORMS:
            for status in st.statuses(platform):
                with self.subTest(platform=platform, status=status):
                    state = rules.edit_state(self.detail_with(**{platform: status}))
                    self.assertEqual(state["allowed"], status not in rules.OUTBOUND)
                    self.assertEqual(bool(state["locked"]), status in rules.OUTBOUND)

    def test_one_platform_gone_outside_locks_the_whole_post_because_the_manuscript_is_shared(self):
        detail = self.detail_with(github_pages=st.REVIEW_REQUIRED, naver_a=st.PUBLISHED_MANUAL)
        state = rules.edit_state(detail)
        self.assertFalse(state["allowed"])
        self.assertEqual(state["locked"], (("naver_a", st.PUBLISHED_MANUAL),))
        self.assertEqual(state["resets"], (("github_pages", st.REVIEW_REQUIRED),), "다른 플랫폼의 검토 중은 그대로 되돌아갈 것으로 읽힌다(고칠 수는 없다)")

    def test_a_blogger_variant_outside_the_three_chips_is_looked_at_too(self):
        for key, status, allowed in (("blogger_en", st.DRAFT_SAVED, False), ("blogger_ko", st.PUBLISHED_MANUAL, False), ("blogger_en", st.REVIEW_REQUIRED, True), ("blogger_ko", st.PUBLISH_FAILED, True)):
            with self.subTest(key=key, status=status):
                self.assertEqual(rules.edit_state(self.detail_with(**{key: status}))["allowed"], allowed)
        self.assertEqual(rules.platform_name("blogger_en"), "Blogger 영문")
        self.assertEqual(rules.platform_name("blogger_ko"), "Blogger 한글")
        self.assertEqual(rules.platform_name("nope"), "")

    def test_nothing_resets_when_every_platform_is_not_started_or_just_made(self):
        for status in (st.NOT_STARTED, st.DRAFT_GENERATED):
            state = rules.edit_state(self.detail_with(github_pages=status, naver_a=status))
            self.assertEqual((state["allowed"], state["resets"], state["locked"]), (True, (), ()))

    def test_the_status_lines_and_names_use_the_services_korean_names(self):
        pairs = (("github_pages", st.APPROVED), ("naver_a", st.COPY_COMPLETED), ("blogger_en", st.DRAFT_SAVED))
        self.assertEqual(rules.status_lines(pairs), ["GitHub Pages · 승인됨", "네이버 A · 복사함", "Blogger 영문 · 초안 저장됨"])
        self.assertEqual(rules.status_names(pairs[:2]), "GitHub Pages(승인됨)·네이버 A(복사함)")
        self.assertEqual(rules.status_lines((("nope", st.APPROVED),)), [])


class PostEditAmountTest(unittest.TestCase):
    def measure(self, chars, limit=100_000, minimums=(("ko", 1000), ("en", 1500))):
        return posts.BodyMeasure(chars, minimums, limit)

    def test_pages_in_korean_says_how_many_characters_are_left(self):
        line = rules.amount_line(self.measure(204), posts.PAGES, "ko")
        self.assertEqual(line["text"], "한글 204자 · 1,000자까지 796자 남았어요")
        self.assertEqual((line["tone"], line["enough"]), ("orange", False))

    def test_pages_in_english_uses_the_english_minimum(self):
        line = rules.amount_line(self.measure(204), posts.PAGES, "en")
        self.assertEqual(line["text"], "영어 204자 · 1,500자까지 1,296자 남았어요")
        self.assertEqual(line["enough"], False)

    def test_exactly_the_minimum_is_enough_and_one_less_is_not(self):
        self.assertEqual(rules.amount_line(self.measure(1000), posts.PAGES, "ko")["enough"], True)
        self.assertEqual(rules.amount_line(self.measure(1000), posts.PAGES, "ko")["text"], "한글 1,000자 · 1,000자 기준을 채웠어요")
        self.assertEqual(rules.amount_line(self.measure(999), posts.PAGES, "ko")["text"], "한글 999자 · 1,000자까지 1자 남았어요")
        self.assertEqual(rules.amount_line(self.measure(1499), posts.PAGES, "en")["enough"], False)
        self.assertEqual(rules.amount_line(self.measure(1500), posts.PAGES, "en")["enough"], True)

    def test_naver_has_no_minimum_and_says_so(self):
        for platform in (posts.NAVER_A, posts.NAVER_B):
            line = rules.amount_line(self.measure(204), platform, "ko")
            self.assertEqual(line["text"], "글자 수 204자 · 이 플랫폼은 글자 수 때문에 막지 않아요")
            self.assertEqual((line["tone"], line["enough"]), ("slate", None))

    def test_an_unknown_language_falls_back_to_korean_and_a_missing_minimum_to_the_plain_line(self):
        self.assertEqual(rules.amount_line(self.measure(10), posts.PAGES, "fr")["text"], rules.amount_line(self.measure(10), posts.PAGES, "ko")["text"])
        plain = rules.amount_line(self.measure(10, minimums=()), posts.PAGES, "ko")
        self.assertEqual(plain["text"], T["post_edit_amount_free"].format(chars="10"))

    def test_a_text_too_long_to_count_says_the_limit_and_is_not_enough(self):
        line = rules.amount_line(self.measure(None, limit=100_000), posts.PAGES, "ko")
        self.assertEqual(line["text"], T["post_edit_amount_long"].format(limit="100,000"))
        self.assertEqual((line["tone"], line["enough"]), ("red", False))

    def test_the_numbers_come_from_the_measure_not_from_the_screen_rules(self):
        """화면의 규칙·상태 모듈 둘(`post_rules`·`posts_view`)의 **코드**에는 분량 기준 숫자(1000·1500·100000)가 없다 — 기준은 공급자가 서비스에서 가져온 값이다.
        이 정규식은 쉼표가 든 숫자(`1,000`)를 **못 잡고** 글자표(`post_text`)는 훑지 않는다 — 글자표의 안내 문장 하나(`post_gate_len_body`)는 기준표의 값을 쉼표로 적으므로 그 하나는 다음 시험이 따로 견준다."""
        for name in ("post_rules.py", "posts_view.py"):
            source = (ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / name).read_text(encoding="utf-8")
            code = "\n".join(line.split("#", 1)[0] for line in source.splitlines())
            self.assertNotRegex(code, r"(?<![\d.])(?:1000|1500|100_?000)(?![\d])", f"{name}: 분량 기준 숫자를 화면 층에 복제하지 않는다")
        changed = rules.amount_line(posts.BodyMeasure(300, (("ko", 400), ("en", 600)), 5), posts.PAGES, "ko")
        self.assertEqual(changed["text"], "한글 300자 · 400자까지 100자 남았어요", "공급자의 기준표를 바꾸면 줄이 따라 바뀐다")

    def test_the_one_sentence_of_the_text_table_that_names_the_minimums_agrees_with_the_services_table(self):
        """위 시험의 정규식은 쉼표가 든 숫자(`1,000`)를 못 잡고 글자표(`post_text`)는 훑지 않는다 — 글자표에는 기준표의 값을 쉼표로 적는 안내 문장이 하나 있다(`post_gate_len_body`).
        그 하나가 서비스 기준표(`gate.LENGTH_MIN`)와 어긋나지 않게 따로 견준다 — 표를 바꾸면 이 시험이 빨개져 문장을 고치게 한다."""
        from chanceblog_desktop.service import gate
        sentence = T["post_gate_len_body"]
        for lang, minimum in gate.LENGTH_MIN.items():
            with self.subTest(lang=lang):
                self.assertIn(f"{minimum:,}자", sentence)
        self.assertEqual(len(re.findall(r"\d[\d,]*자", sentence)), len(gate.LENGTH_MIN), "문장에는 기준표의 숫자만 있다")


class PostEditSameTitleTest(unittest.TestCase):
    def rows(self):
        return (posts.PostRow("a1", "같은 제목", 2, "2026-11-03T00:00:00Z", ((posts.PAGES, st.MERGE_PENDING), (posts.NAVER_A, st.NOT_STARTED), (posts.NAVER_B, st.NOT_STARTED))),
                posts.PostRow("a2", "  같은   제목 ", 1, "2026-11-02T00:00:00Z", ((posts.PAGES, st.NOT_STARTED), (posts.NAVER_A, st.NOT_STARTED), (posts.NAVER_B, st.NOT_STARTED))),
                posts.PostRow("a3", "다른 제목", 1, "2026-11-01T00:00:00Z", ()),
                posts.PostRow("a4", "", 1, "2026-10-01T00:00:00Z", (), "STORE_CORRUPT"))

    def test_the_newest_posts_status_is_shown_and_the_count_when_there_are_several(self):
        note = rules.same_title_note("같은 제목", self.rows())
        self.assertEqual(note, T["post_im_same_title_many"].format(n=2, status="GitHub Pages: 병합 기다리는 중"))

    def test_a_single_match_uses_the_short_sentence(self):
        note = rules.same_title_note("다른 제목", self.rows())
        self.assertEqual(note, T["post_im_same_title_one"].format(status=T["post_row_none"]))

    def test_whitespace_and_case_do_not_hide_a_match_and_an_empty_or_new_title_has_no_note(self):
        self.assertTrue(rules.same_title_note("  같은\t제목  ", self.rows()))
        self.assertTrue(rules.same_title_note("ABC", (posts.PostRow("x", "abc", 1, "", ()),)))
        for title in ("", "   ", "아직 없는 제목", None, 5):
            self.assertEqual(rules.same_title_note(title, self.rows()), "", repr(title))

    def test_an_unreadable_row_never_matches_and_the_note_never_repeats_the_title(self):
        self.assertEqual(rules.same_title_note("", self.rows()), "")
        rows = (posts.PostRow("u1", "고유한제목XYZ", 1, "", ((posts.PAGES, st.REVIEW_REQUIRED),)), posts.PostRow("u2", "고유한제목XYZ", 1, "", (), "STORE_CORRUPT"))
        note = rules.same_title_note("고유한제목XYZ", rows)
        self.assertTrue(note)
        self.assertNotIn("고유한제목XYZ", note, "제목은 되풀이하지 않는다(상태뿐)")
        self.assertNotIn("2편", note, "읽을 수 없는 줄은 세지도 않는다")

    def test_the_import_dialog_view_carries_the_note_without_keeping_the_title(self):
        controller, _project_id = make()
        controller.provider.add_post("겹치는 제목", LONG)
        controller.apply_loaded(controller.provider.load_posts(SAFE, NEVER))
        controller.open_import()
        self.assertEqual(controller.import_view(3, 3, "겹치는 제목")["same_title"], T["post_im_same_title_one"].format(status=T["post_row_none"]))
        self.assertEqual(controller.import_view(3, 3, "새 제목")["same_title"], "")
        self.assertEqual(controller.import_view(3, 3)["same_title"], "", "제목을 주지 않으면 안내도 없다")
        self.assertNotIn("겹치는 제목", repr(vars(controller)), "컨트롤러가 제목 글을 쥐지 않는다")
        self.assertTrue(controller.import_open, "안내는 막지 않는다 — 가져오기 대화는 그대로 열려 있다")


class PostEditFixSentenceTest(unittest.TestCase):
    def test_the_gate_sentences_no_longer_say_import_again(self):
        for key, value in post_text.POST_T.items():
            if key.startswith(("post_gate_", "post_health_", "post_secret_", "post_naver_similarity_")):
                self.assertNotIn("다시 가져와", value, key)
                self.assertNotIn("새 글을 가져와", value, key)

    def test_the_fix_goes_only_after_the_codes_that_need_the_text_to_change(self):
        for code in sorted(rules.BODY_CODES):
            with self.subTest(code=code):
                self.assertEqual(rules.gate_sentence_fixed(code, "post_fix_edit"), rules.gate_sentence(code) + " " + T["post_fix_edit"])
                self.assertEqual(rules.gate_sentence_fixed(code, "post_fix_copy"), rules.gate_sentence(code) + " " + T["post_fix_copy"])
        for code in ("LABELS", "HEADER_VALUE", "HEADER", "LANG", "UNKNOWN_CODE"):
            with self.subTest(code=code):
                self.assertEqual(rules.gate_sentence_fixed(code, "post_fix_edit"), rules.gate_sentence(code), "검토 값을 고쳐야 풀리는 막힘에는 '이 글 고치기' 를 붙이지 않는다")
        self.assertEqual(rules.gate_sentence_fixed("LEN_BODY", ""), rules.gate_sentence("LEN_BODY"))

    def test_the_body_codes_are_exactly_the_blocks_that_only_a_changed_text_can_lift(self):
        """R5(변이 QM06·QM07) — 위 시험은 `BODY_CODES` 를 그대로 돌기만 해서 코드가 빠져도 모른다. 서비스 관문이 **글(제목·본문)** 에 대해 내는 코드를 여기에 따로 적어 견준다 — 빠지면 그 막힘에는
        `이 글 고치기` 와 꼬리가 사라져 막다른 길이 된다(진짜 검토 카드로 보는 시험은 `test_ui_posts_edit_adapter.PostEditRealServiceRoundTest`). 서비스에 새 글 코드가 생기면 여기와 `BODY_CODES` 를 같이 정한다.
        검토 값(머리말·분야)을 고쳐야 풀리는 `LABELS`·`HEADER*` 와 언어 `LANG` 은 글을 고쳐서는 풀리지 않는다."""
        text_codes = {"LEN_BODY", "LEN_SHORT", "LEN_LONG", "LEAK", "RAW_HTML", "LIQUID", "KRAMDOWN", "UNSAFE_URL", "AD_SCRIPT", "INVISIBLE", "BODY", "LOCAL_PATH", "NAMED_SECRET", "SECRET_SHAPE_FOUND"}
        self.assertEqual(rules.BODY_CODES, frozenset(text_codes))
        none = posts.ReviewReport("p", posts.PAGES, 1, st.REVIEW_REQUIRED, True, (), (), (), (), None, rules.health_of("a", "b"), ())
        for code in sorted(text_codes):
            with self.subTest(code=code):
                self.assertEqual(rules.gate_sentence_fixed(code, "post_fix_edit"), rules.gate_sentence(code) + " " + T["post_fix_edit"])
                self.assertTrue(rules.needs_text_fix(dataclasses.replace(none, gate_ok=False, gate_codes=(code,)))["gates"], "이 막힘이 있으면 `이 글 고치기` 를 보인다")
        for code in ("LABELS", "HEADER_VALUE", "HEADER", "LANG"):
            with self.subTest(value_code=code):
                self.assertNotIn(code, rules.BODY_CODES)
                self.assertFalse(rules.needs_text_fix(dataclasses.replace(none, gate_ok=False, gate_codes=(code,)))["gates"])

    def test_the_body_codes_are_known_gate_codes_with_their_own_sentence(self):
        for code in rules.BODY_CODES:
            self.assertNotEqual(rules.gate_sentence(code), T["post_gate_other"], code)
        self.assertEqual(rules.LENGTH_CODES, {"LEN_BODY", "LEN_SHORT", "LEN_LONG"})
        self.assertLessEqual(rules.LENGTH_CODES, rules.BODY_CODES)

    def test_the_fix_sentences_name_the_buttons_that_exist(self):
        self.assertEqual(T["post_edit_fix"], "이 글 고치기")
        self.assertEqual(T["post_edit_open"], "글 고치기")
        self.assertEqual(T["post_copy_new"], "복제해서 새 글로 가져오기")
        self.assertIn(f"'{T['post_edit_fix']}'", T["post_fix_edit"])
        self.assertIn(f"'{T['post_copy_new']}'", T["post_fix_copy"])
        self.assertIn(f"'{T['post_copy_new']}'", T["post_edit_locked"])
        self.assertIn(f"'{T['post_copy_new']}'", T["post_fail_edit_locked"])

    def test_the_upload_failure_sentences_of_pages_and_blogger_point_to_the_real_button_too(self):
        """Pages·Blogger 올리기 실패 문장 다섯('글을 고쳐 다시 검토해 주세요')도 단추 이름을 가리킨다 — 그 문장이 뜨는 곳은 승인된 글 화면이고, 거기에는 제목 줄의 `글 고치기`(`post_edit_open`)만 있다
        (`이 글 고치기`(`post_edit_fix`)는 막힘 카드 안에만 있다). 그래서 다섯 문장은 **`글 고치기`** 를 가리킨다. 글자표 안의 글자만 보는 시험이다 — 그 이름의 단추가 그 화면에 실제로 있는지는 위젯 시험
        (`test_ui_qt_posts_edit.PostEditFixSentenceScreenQtTest`)이 본다."""
        for key in ("pg_fail_check_failed", "pg_fail_secret", "bg_fail_check", "bg_fail_secret", "bg_fail_secret_plain"):
            with self.subTest(key=key):
                self.assertIn(f"'{T['post_edit_open']}'", T[key])
                self.assertNotIn(f"'{T['post_edit_fix']}'", T[key], "그 문장이 뜨는 화면에는 `이 글 고치기` 단추가 없다")
                self.assertNotIn("글을 고쳐 다시", T[key])
                self.assertTrue(T[key].endswith("다시 검토해 주세요."))

    def test_the_fix_key_follows_whether_the_post_can_be_edited(self):
        provider = post_fake.FakePostsProvider("empty")
        project_id = provider.add_post("글", LONG)
        self.assertEqual(rules.fix_key(provider.load_post(project_id, SAFE, NEVER)), "post_fix_edit")
        set_status(provider, project_id, posts.PAGES, st.PUSHED)
        self.assertEqual(rules.fix_key(provider.load_post(project_id, SAFE, NEVER)), "post_fix_copy")

    def test_which_blocks_need_the_text_to_change(self):
        none = posts.ReviewReport("p", posts.PAGES, 1, st.REVIEW_REQUIRED, True, (), (), (), (), None, rules.health_of("a", "b"), ())
        self.assertEqual(rules.needs_text_fix(none), {"gates": False, "length": False, "health": False, "secret": False})
        self.assertEqual(rules.needs_text_fix(None), {"gates": False, "length": False, "health": False, "secret": False})
        short = dataclasses.replace(none, gate_ok=False, gate_codes=("LEN_BODY",))
        self.assertEqual(rules.needs_text_fix(short), {"gates": True, "length": True, "health": False, "secret": False})
        values = dataclasses.replace(none, gate_ok=False, gate_codes=("HEADER_VALUE", "LABELS"))
        self.assertEqual(rules.needs_text_fix(values)["gates"], False, "검토 값을 고쳐야 풀리는 막힘만 있으면 글을 고치라고 하지 않는다")
        html = dataclasses.replace(none, gate_ok=False, gate_codes=("HEADER_VALUE", "RAW_HTML"))
        self.assertEqual(rules.needs_text_fix(html), {"gates": True, "length": False, "health": False, "secret": False})
        secret = dataclasses.replace(none, spots=(("본문", 3, "Google API 키"),))
        self.assertEqual(rules.needs_text_fix(secret)["secret"], True)
        health = dataclasses.replace(none, health=rules.health_of("건강 글", "이 영양제를 먹으면 통증이 완전히 사라집니다."))
        self.assertEqual(rules.needs_text_fix(health)["health"], True)


class PostEditStateMachineTest(unittest.TestCase):
    def test_the_button_row_has_edit_for_an_editable_post_and_copy_for_one_that_went_outside(self):
        controller, project_id = make(LONG)
        open_post(controller, project_id)
        row = controller.view()["detail"]["edit_row"]
        self.assertEqual((row["edit"]["visible"], row["copy"]["visible"], row["note"]), (True, False, ""))
        self.assertEqual((row["edit"]["text"], row["edit"]["enabled"]), (T["post_edit_open"], True))
        set_status(controller.provider, project_id, posts.PAGES, st.MERGE_PENDING)
        reload_detail(controller)
        row = controller.view()["detail"]["edit_row"]
        self.assertEqual((row["edit"]["visible"], row["copy"]["visible"]), (False, True))
        self.assertEqual(row["copy"]["text"], T["post_copy_new"])
        self.assertEqual(row["note"], T["post_edit_locked"].format(names="GitHub Pages(병합 기다리는 중)"))
        self.assertEqual(controller.start_edit(), ("locked", None), "이미 밖으로 나간 글은 고치기를 시작하지 않는다")

    def test_every_outbound_state_hides_edit_and_every_other_state_shows_it(self):
        for status in ALL_STATUSES:
            with self.subTest(status=status):
                controller, project_id = make(LONG)
                set_status(controller.provider, project_id, posts.PAGES, status) if status in st.statuses(posts.PAGES) else set_status(controller.provider, project_id, posts.NAVER_A, status)
                controller.apply_loaded(controller.provider.load_posts(SAFE, NEVER))
                open_post(controller, project_id)
                row = controller.view()["detail"]["edit_row"]
                self.assertEqual(row["edit"]["visible"], status not in rules.OUTBOUND)
                self.assertEqual(row["copy"]["visible"], status in rules.OUTBOUND)
                self.assertEqual(controller.start_edit()[0], "locked" if status in rules.OUTBOUND else "started")
                if status not in rules.OUTBOUND:
                    controller.runner.job("posts-source").join(10)

    def test_reading_the_source_then_editing_with_no_change_yet(self):
        controller, project_id = make(SHORT, title="원래 제목")
        open_post(controller, project_id)
        kind, source = begin_edit(controller, "body_end")
        self.assertEqual(kind, "edit")
        self.assertEqual((source.title, source.body, source.revision), ("원래 제목", SHORT, 1))
        self.assertEqual((controller.edit_mode, controller.edit_dirty, controller.has_unsaved(), controller.edit_focus), ("editing", False, False, "body_end"))
        vm = controller.view()["detail"]["editor"]
        self.assertEqual((vm["title_value"], vm["body_value"], vm["dirty"], vm["state_text"]), ("원래 제목", SHORT, False, T["post_edit_state_clean"]))
        self.assertEqual(vm["save"]["enabled"], False)
        self.assertEqual(controller.view()["detail"]["edit_row"]["edit"]["visible"], False, "고치는 동안 제목 줄의 글 고치기는 숨는다")
        self.assertEqual(controller.view()["detail"]["review"]["editing"], {"note": T["post_edit_review_wait"]})

    def test_the_text_is_shown_exactly_as_stored_not_masked_or_shortened(self):
        body = LONG + "\n\n" + "가" * 5000
        controller, project_id = make(body)
        open_post(controller, project_id)
        _kind, source = begin_edit(controller)
        self.assertEqual(source.body, body, "칸에 채우는 글은 가린 글이 아니라 글 그대로다 — 가린 글을 고치면 글이 망가진다")
        self.assertNotIn(body[:20], repr(source), "그래도 repr 에는 글이 나오지 않는다")
        self.assertNotIn(body[:20], repr(controller.provider.load_source(project_id, SAFE, NEVER)))

    def test_a_source_with_windows_line_ends_starts_clean_and_the_boxes_get_the_one_kind_of_line_end(self):
        """명령줄로 만든 글에 윈도 줄 끝(`\\r\\n`)이 있어도 평문 칸은 줄바꿈 하나로 돌려주므로, 읽은 글을 같은 모양으로 맞춰 두어야 칸을 건드리지 않았는데 '고친 곳이 있어요' 가 되지 않는다."""
        body = "첫 줄이에요.\r\n\r\n둘째 줄이에요.\r\n"
        controller, project_id = make(body)
        open_post(controller, project_id)
        kind, source = begin_edit(controller)
        self.assertEqual(source.body, body, "저장소의 글은 그대로 읽는다")
        self.assertEqual(controller.edit_body, "첫 줄이에요.\n\n둘째 줄이에요.\n")
        self.assertFalse(controller.edit_dirty)
        controller.edit_text_changed("고칠 글", "첫 줄이에요.\n\n둘째 줄이에요.\n")                       # 칸이 돌려주는 모양 — 건드리지 않았다
        self.assertFalse(controller.edit_dirty)
        controller.edit_text_changed("고칠 글", "첫 줄이에요.\n\n둘째 줄이에요.\n셋째")
        self.assertTrue(controller.edit_dirty)

    def test_typing_marks_dirty_updates_the_amount_and_can_be_undone_by_the_original_text(self):
        controller, project_id = make(SHORT, title="원래 제목")
        open_post(controller, project_id)
        begin_edit(controller)
        controller.edit_text_changed("원래 제목", SHORT + " 한 줄 더")
        vm = controller.view()["detail"]["editor"]
        self.assertEqual((controller.edit_dirty, vm["dirty"], vm["state_text"], vm["save"]["enabled"]), (True, True, T["post_edit_state_dirty"], True))
        self.assertTrue(vm["amount"]["text"].startswith("한글 "), vm["amount"]["text"])
        controller.edit_text_changed("원래 제목", SHORT)
        self.assertEqual((controller.edit_dirty, controller.view()["detail"]["editor"]["save"]["enabled"]), (False, False), "원래 글로 돌아오면 고친 곳이 없다")

    def test_the_save_button_says_why_it_is_off(self):
        controller, project_id = make(SHORT, title="원래 제목")
        open_post(controller, project_id)
        begin_edit(controller)
        self.assertEqual(controller.view()["detail"]["editor"]["save"]["why"], "", "고친 곳이 없는 이유는 상태 줄이 말한다")
        controller.edit_text_changed("   ", SHORT)
        self.assertEqual(controller.view()["detail"]["editor"]["save"], {"text": T["post_edit_save"], "a11y": T["post_edit_save_a11y"], "enabled": False, "why": T["post_edit_why_empty"], "primary": True})
        controller.edit_text_changed("제목", " \n ")
        self.assertEqual(controller.view()["detail"]["editor"]["save"]["why"], T["post_edit_why_empty"])
        controller.edit_text_changed("제목", "가" * 100_001)
        editor = controller.view()["detail"]["editor"]
        self.assertEqual((editor["save"]["enabled"], editor["save"]["why"]), (False, T["post_edit_why_long"]))
        self.assertEqual(editor["amount"]["text"], T["post_edit_amount_long"].format(limit="100,000"))

    def test_reset_returns_the_original_and_nothing_when_not_editing(self):
        controller, project_id = make(SHORT, title="원래 제목")
        self.assertIsNone(controller.edit_reset_text())
        open_post(controller, project_id)
        begin_edit(controller)
        controller.edit_text_changed("바뀐 제목", "바뀐 본문")
        self.assertEqual(controller.edit_reset_text(), ("원래 제목", SHORT))
        self.assertEqual((controller.edit_title, controller.edit_body, controller.edit_dirty), ("원래 제목", SHORT, False))

    def test_the_amount_follows_the_chip_and_the_language_remembered_for_pages(self):
        controller, project_id = make(SHORT)
        open_post(controller, project_id)
        begin_edit(controller)
        self.assertEqual(controller.platform, posts.PAGES)
        pages_line = controller.view()["detail"]["editor"]["amount"]
        self.assertRegex(pages_line["text"], r"^한글 \d+자 · 1,000자까지 [\d,]+자 남았어요$")
        controller.select_platform(posts.NAVER_A)
        self.assertEqual(controller.view()["detail"]["editor"]["amount"]["text"], T["post_edit_amount_free"].format(chars=pages_line["text"].split()[1][:-1]))
        controller.select_platform(posts.PAGES)
        controller.pages_raw[project_id] = dict(RAW, lang="en")
        self.assertRegex(controller.view()["detail"]["editor"]["amount"]["text"], r"^영어 \d+자 · 1,500자까지 [\d,]+자 남았어요$")
        self.assertEqual(controller.view()["detail"]["editor"]["amount"]["note"], T["post_edit_amount_for"].format(name="GitHub Pages"))

    def test_edit_does_not_start_twice_nor_while_a_write_runs_nor_without_an_open_post(self):
        controller, project_id = make(SHORT)
        self.assertEqual(controller.start_edit()[0], "state", "열린 글이 없다")
        open_post(controller, project_id)
        begin_edit(controller)
        self.assertEqual(controller.start_edit()[0], "editing")
        controller.edit_reset()
        provider = post_fake.FakePostsProvider("empty")
        busy_id = provider.add_post("느린 글", SHORT)
        slow = posts_view.PostsController(provider, jobs.JobRunner())
        slow.apply_loaded(provider.load_posts(SAFE, NEVER))
        open_post(slow, busy_id)
        release, _held = hold_calls(provider, "review_post")                                    # 쓰기(검토)가 도는 동안을 신호로 붙잡는다(시간이 아니라 신호 — PC 부하와 상관없다)
        self.addCleanup(release.set)
        started, review_job = slow.start_review(posts.NAVER_A, None)
        self.assertEqual(started, "started")
        self.assertEqual(slow.start_edit()[0], "busy", "쓰기가 도는 동안 원고를 읽으러 가지 않는다")
        release.set()
        review_job.join(10)

    def test_while_editing_no_other_write_can_start(self):
        controller, project_id = make(LONG)
        open_post(controller, project_id)
        begin_edit(controller)
        self.assertEqual(controller.start_review(posts.NAVER_A, None), ("editing", None))
        self.assertEqual(controller.start_review(posts.PAGES, dict(RAW)), ("editing", None))
        self.assertEqual(controller.start_revoke(), ("state", None), "승인된 상태가 아니라 거절 — 상태가 먼저")
        self.assertEqual(controller.start_approve()[0], "refused")
        self.assertEqual(controller.pending, None)

    def test_a_late_source_is_dropped_when_the_edit_was_given_up_or_the_post_changed(self):
        controller, project_id = make(SHORT)
        open_post(controller, project_id)
        results = {}
        status, job = controller.start_edit(on_done=lambda result, _payload: results.setdefault("ok", result))
        self.assertEqual(status, "started")
        self.assertEqual(controller.edit_mode, "reading")
        self.assertEqual(controller.request_cancel_edit(), "closed", "읽는 동안 그만두면 바로 닫힌다")
        job.join(10)
        self.assertEqual(controller.apply_source(results.get("ok")), ("ignored", None))
        self.assertEqual(controller.edit_mode, "")
        other = controller.provider.add_post("다른 글", SHORT)
        controller.apply_loaded(controller.provider.load_posts(SAFE, NEVER))
        controller.start_edit(on_done=lambda result, _payload: results.__setitem__("late", result))[1].join(10)
        open_post(controller, other)
        self.assertEqual(controller.apply_source(results["late"]), ("ignored", None), "다른 글을 열었으면 늦게 온 원고는 받지 않는다")

    def test_opening_another_post_ends_an_edit_with_no_changes_so_its_card_does_not_stay_on_the_other_post(self):
        """R4(변이 QM01) — `start_open` 의 '다른 글을 열면 고친 곳 없는 편집 모드를 함께 끝낸다' 한 줄. 이 줄이 없으면 글 A 의 편집 카드가 글 B 의 상세에 남는다 — 저장은 `start_edit_save` 첫 줄(열린 글과 고치던 글이 다르면 거절)이
        막아 엉뚱한 글에 쓰이지는 않지만, 저장할 수 없는 남의 글 카드가 화면에 남는 막다른 길이다(막는 장치가 둘이라 그 하나가 시험 없이 남아 있었다)."""
        controller, first = make(SHORT, title="첫째 글")
        second = controller.provider.add_post("둘째 글", LONG)
        controller.apply_loaded(controller.provider.load_posts(SAFE, NEVER))
        open_post(controller, first)
        begin_edit(controller)
        self.assertEqual((controller.edit_mode, controller.edit_dirty, controller.edit_id), ("editing", False, first))
        open_post(controller, second)
        self.assertEqual((controller.open_id, controller.edit_mode, controller.edit_id, controller.edit_original), (second, "", None, None), "고친 곳이 없던 편집은 다른 글을 여는 순간 끝난다")
        detail = controller.view()["detail"]
        self.assertIsNone(detail.get("editor"), "둘째 글의 상세에 첫째 글의 편집 카드가 없다")
        self.assertTrue(detail["edit_row"]["edit"]["visible"], "둘째 글은 읽기 모양이고 `글 고치기` 가 있다")
        self.assertEqual(controller.start_edit_save("첫째 글", SHORT + "!"), ("state", None), "저장 길도 고치는 중이 아니라고 답한다")

    def test_a_failed_read_leaves_the_detail_as_it_was_with_an_easy_sentence(self):
        controller, project_id = make(SHORT, fail={"load_source": posts.PostFailure(T["post_fail_io_read"], code="X", kind="io")})
        open_post(controller, project_id)
        self.assertEqual(begin_edit(controller)[0], "error")
        self.assertEqual((controller.edit_mode, controller.open_id), ("", project_id))
        self.assertEqual(controller.view()["notice"], {"level": "error", "text": T["post_fail_io_read"]})

    def test_a_missing_post_closes_the_detail_and_says_so(self):
        controller, project_id = make(SHORT, fail={"load_source": posts.PostFailure(T["post_fail_notfound"], code="CONTENT_NOT_FOUND", kind="notfound")})
        open_post(controller, project_id)
        self.assertEqual(begin_edit(controller)[0], "gone")
        self.assertEqual((controller.open_id, controller.view()["mode"], controller.view()["notice"]), (None, "list", {"level": "warning", "text": T["post_detail_gone"]}))

    def test_a_title_with_only_its_surrounding_whitespace_changed_is_not_a_change_and_the_body_is_never_stripped(self):
        """R-2 — '고친 곳' 은 저장했을 때의 '바뀐 곳 없음' 과 같은 견줌이다: 제목은 앞뒤 공백을 뗀 글로 견주고(저장 쪽이 그렇게 저장한다), **본문은 한 글자도 만지지 않고** 견준다(본문의 공백·줄바꿈 고침은 서비스도 새 판으로 본다)."""
        controller, project_id = make(SHORT, title="원래 제목")
        open_post(controller, project_id)
        begin_edit(controller)
        for title in ("원래 제목 ", "  원래 제목", "\u3000원래 제목\t"):
            with self.subTest(title=title):
                controller.edit_text_changed(title, SHORT)
                editor = controller.view()["detail"]["editor"]
                self.assertEqual((controller.edit_dirty, editor["dirty"], editor["save"]["enabled"], editor["reset"]["enabled"], editor["state_text"]), (False, False, False, False, T["post_edit_state_clean"]))
                self.assertIsNone(controller.edit_leave_dialog(), "공백만 더한 제목은 나갈 때 묻지 않는다")
                self.assertEqual(controller.start_edit_save(title, SHORT), ("unchanged", None))
        controller.edit_text_changed("원래  제목", SHORT)
        self.assertTrue(controller.edit_dirty, "제목 안의 공백은 진짜 고침이다 — 앞뒤만 뗀다")
        controller.edit_text_changed("원래 제목", SHORT + "\n")
        self.assertTrue(controller.edit_dirty, "본문 끝의 줄바꿈만 더해도 서비스는 새 판으로 본다 — 본문은 떼지 않는다")
        controller.edit_text_changed("원래 제목", " " + SHORT)
        self.assertTrue(controller.edit_dirty, "본문 앞의 공백도 마찬가지다")
        controller.edit_text_changed("원래 제목", SHORT.replace("\n\n", "\n"))
        self.assertTrue(controller.edit_dirty)
        self.assertEqual(rules.edit_same(("제목 ", "본문"), ("제목", "본문")), True)
        self.assertEqual(rules.edit_same(("제목", "본문 "), ("제목", "본문")), False)

    def test_a_whitespace_only_body_edit_is_saved_as_a_new_version_and_a_whitespace_only_title_edit_is_not(self):
        """R6 의 짝(순수) — 본문 끝에 줄바꿈 하나만 더한 고침은 저장되어 판이 오르고(가짜 공급자도 모델의 `edit` 가 심판), 제목 앞뒤 공백만 더한 고침은 저장 길까지 가지 않는다."""
        controller, project_id = make(SHORT, title="원래 제목")
        open_post(controller, project_id)
        begin_edit(controller)
        self.assertEqual(save(controller, "원래 제목 ", SHORT, confirm=False)[0], "unchanged")
        self.assertEqual(controller.provider.projects[project_id].revision, 1)
        status, end, _todo = save(controller, "원래 제목", SHORT + "\n", confirm=False)
        self.assertEqual((status, end), ("started", "ok"))
        stored = controller.provider.projects[project_id]
        self.assertEqual((stored.revision, stored.source_content), (2, SHORT + "\n"), "본문의 줄바꿈 하나도 저장된다")

    def test_a_source_the_boxes_would_rewrite_starts_clean_once_the_read_back_is_the_baseline(self):
        """R1 — 평문 칸은 글을 조금 바꿔 돌려준다(줄바꿈이 아닌 공백 글자는 공백으로·줄 구분 글자는 줄바꿈으로·맨 앞의 보이지 않는 글자는 없앤다). 읽은 글을 기준으로 두면 한 글자도 안 쳤는데
        '고친 곳 있음' 이 되어 저장 단추가 켜지고 저장하면 새 판이 올랐다. **칸에서 다시 읽은 글을 기준으로** 삼으면 그렇지 않다(칸이 돌려주는 모양을 여기서 흉내 낸다 — 진짜 칸은 위젯 시험이 본다)."""
        body = "\ufeff줄 구분\u2028글자와\u2029공백\u00a0글자가 든 글이에요.\n\n둘째 줄이에요."
        readback = "줄 구분\n글자와\n공백 글자가 든 글이에요.\n\n둘째 줄이에요."
        controller, project_id = make(body, title="원래 제목")
        open_post(controller, project_id)
        begin_edit(controller)
        self.assertFalse(controller.edit_dirty, "받은 직후는 읽은 글 그대로라 고친 곳이 없다")
        controller.edit_text_changed("원래 제목", readback)
        self.assertTrue(controller.edit_dirty, "기준을 칸이 돌려준 모양으로 바꾸기 전에는 건드리지 않았는데도 달라 보인다(R1 의 증상)")
        self.assertEqual(controller.edit_adopt_readback("원래 제목", readback), False, "이미 칸의 글을 받아 둔 뒤라 기준을 바꾸지 않는다(친 글로 보지 않을 방법이 없다)")
        controller.edit_reset()
        begin_edit(controller)
        self.assertTrue(controller.edit_adopt_readback("원래 제목", readback), "칸을 채운 직후 읽은 글을 기준으로 삼는다")
        self.assertEqual((controller.edit_dirty, controller.view()["detail"]["editor"]["save"]["enabled"], controller.has_unsaved()), (False, False, False))
        controller.edit_text_changed("원래 제목", readback)
        self.assertEqual((controller.edit_dirty, controller.start_edit_save("원래 제목", readback)), (False, ("unchanged", None)), "안 건드리고 저장해도 서비스를 부르지 않는다")
        self.assertEqual(controller.provider.projects[project_id].revision, 1)
        self.assertEqual(controller.edit_reset_text(), ("원래 제목", readback), "처음 상태로 도 칸이 돌려주는 모양으로 돌아간다")
        controller.edit_text_changed("원래 제목", readback + "한 글자")
        self.assertTrue(controller.edit_dirty, "한 글자만 쳐도 고친 곳이 있다")

    def test_the_read_back_baseline_is_taken_only_while_nothing_is_typed_and_only_when_it_differs(self):
        controller, project_id = make(SHORT, title="원래 제목")
        self.assertFalse(controller.edit_adopt_readback("원래 제목", SHORT), "고치는 중이 아니면 아무 일도 하지 않는다")
        open_post(controller, project_id)
        begin_edit(controller)
        self.assertFalse(controller.edit_adopt_readback("원래 제목", SHORT), "칸이 같은 글을 돌려주면 바꿀 것이 없다")
        self.assertFalse(controller.edit_adopt_readback(None, SHORT))
        self.assertFalse(controller.edit_adopt_readback("원래 제목", 7))
        controller.edit_text_changed("원래 제목", SHORT + " 쳤어요")
        self.assertFalse(controller.edit_adopt_readback("원래 제목", "다른 글"), "이미 친 글이 있으면 기준은 건드리지 않는다")
        self.assertEqual((controller.edit_original, controller.edit_body), (("원래 제목", SHORT), SHORT + " 쳤어요"))

    def test_an_unexpected_read_slot_error_keeps_an_edit_that_has_changes_and_the_typed_text(self):
        """M-2 — 화면 스레드의 읽기 슬롯에서 예상 못 한 예외가 나도 **고친 곳이 있는 편집은 지우지 않는다**(쓰기 슬롯의 `apply_write_unexpected`·정상 읽기 실패의 `apply_detail_failed` 와 같다).
        오류 화면이 '입력한 내용은 그대로 남아 있어요' 라고 말하므로 사실이어야 한다 — 다시 읽으면 편집 카드와 친 글이 돌아온다."""
        controller, project_id = make(LONG, title="원래 제목")
        open_post(controller, project_id)
        begin_edit(controller)
        controller.edit_text_changed("바뀐 제목", LONG + " 쳐 둔 글")
        controller.apply_unexpected(RuntimeError("시험용 예외"), "now")
        self.assertEqual((controller.edit_mode, controller.edit_title, controller.edit_body, controller.edit_dirty, controller.open_id), ("editing", "바뀐 제목", LONG + " 쳐 둔 글", True, project_id))
        self.assertEqual((controller.state, controller.data, controller.detail_state), ("error", None, "error"), "받아 둔 목록은 버리고 상세는 오류 상태다")
        view = controller.view()
        self.assertEqual((view["mode"], view["detail"]["state"], view["detail"]["error"]["desc"]), ("detail", "error", T["job_failed"]), "그 문장('입력한 내용은 그대로 남아 있어요')이 이제 사실이다")
        self.assertNotIn("editor", view["detail"], "카드는 오류 화면에 가려져 있다")
        self.assertTrue(controller.has_unsaved(), "나갈 때는 여전히 묻는다")
        self.assertNotIn("바뀐 제목", repr(controller.failure) + repr(controller.detail_failure), "진단 정보에는 글이 없다")
        reload_detail(controller)
        editor = controller.view()["detail"]["editor"]
        self.assertEqual((editor["title_value"], editor["body_value"], editor["dirty"], editor["save"]["enabled"]), ("바뀐 제목", LONG + " 쳐 둔 글", True, True), "다시 읽으면 편집 카드와 친 글이 돌아온다")

    def test_an_unexpected_read_slot_error_also_throws_away_the_review_result_and_the_approval_mark_with_the_received_post(self):
        """M-2(검증 Q 의 변이 QN03) — 받아 둔 글을 버리면 그 글에 대한 검토 결과·승인 확인 표시도 함께 버린다(옛 결과로 승인하는 길이 없다). 고친 글은 그대로 남고, 다시 읽은 뒤에도 승인하려면 다시 검토해야 한다.
        (위의 시험은 검토한 적 없는 글로 시작해 이 두 값이 처음부터 비어 있었다 — 그 줄을 빼도 초록이었다.)"""
        controller, project_id = make(LONG, title="원래 제목")
        open_post(controller, project_id)
        review_pages(controller)
        self.assertTrue(controller.approval()[0])
        self.assertIsNotNone(controller.approve_dialog(), "승인 확인창을 보였다")
        begin_edit(controller)
        controller.edit_text_changed("바뀐 제목", LONG + " 쳐 둔 글")
        self.assertTrue(controller.review is not None and controller.approve_asked is not None, "버리기 전에는 둘 다 받아 둔 채다")
        controller.apply_unexpected(RuntimeError("시험용 예외"), "now")
        self.assertEqual((controller.review, controller.approve_asked), (None, None), "받아 둔 글과 함께 버렸다")
        self.assertEqual((controller.edit_mode, controller.edit_title, controller.edit_body, controller.edit_dirty), ("editing", "바뀐 제목", LONG + " 쳐 둔 글", True), "고친 글은 그대로다")
        reload_detail(controller)
        self.assertEqual((controller.review, controller.approve_asked), (None, None), "다시 읽어도 옛 검토 결과는 돌아오지 않는다")
        self.assertFalse(controller.approval()[0], "승인하려면 다시 검토해야 한다")
        self.assertEqual((controller.edit_title, controller.edit_dirty), ("바뀐 제목", True), "다시 읽은 뒤에도 고친 글은 그대로다")

    def test_an_unexpected_read_slot_error_closes_an_edit_with_no_changes_as_before(self):
        """고친 곳이 없는 편집(읽는 중 포함)은 잃을 글이 없다 — 지금까지처럼 글과 함께 닫는다."""
        controller, project_id = make(LONG, title="원래 제목")
        open_post(controller, project_id)
        begin_edit(controller)
        controller.apply_unexpected(RuntimeError("시험용 예외"), "now")
        self.assertEqual((controller.edit_mode, controller.open_id, controller.state, controller.view()["mode"]), ("", None, "error", "list"))
        reading, rid = make(LONG)
        open_post(reading, rid)
        status, job = reading.start_edit("body_start", on_done=lambda result, _payload: None, on_error=lambda failure, _payload: None)
        self.assertEqual((status, reading.edit_mode), ("started", "reading"))
        reading.apply_unexpected(RuntimeError("시험용 예외"), "now")
        self.assertEqual((reading.edit_mode, reading.open_id), ("", None))
        job.join(10)


class PostEditSaveTest(unittest.TestCase):
    def opened(self, body=LONG, title="고칠 글", **kwargs):
        controller, project_id = make(body, title, **kwargs)
        open_post(controller, project_id)
        begin_edit(controller)
        return controller, project_id

    def reviewed(self, body=LONG):
        controller, project_id = make(body)
        open_post(controller, project_id)
        review_pages(controller)
        return controller, project_id

    def test_saving_a_changed_post_with_nothing_to_reset_needs_no_confirmation(self):
        controller, project_id = self.opened()
        self.assertIsNone(controller.edit_save_dialog(), "되돌아가는 플랫폼이 없으면 물을 것이 없다")
        status, end, todo = save(controller, "새 제목", LONG + "\n\n더 쓴 글", confirm=False)
        self.assertEqual((status, end, todo), ("started", "ok", {"reload_list": True}))
        self.assertEqual(controller.edit_mode, "")
        detail = controller.detail
        self.assertEqual((detail.title, detail.revision), ("새 제목", 2))
        self.assertEqual(controller.view()["notice"], {"level": "ok", "text": T["post_edit_done"].format(before=1, after=2)})

    def test_unchanged_text_is_not_saved_and_calls_nothing(self):
        controller, project_id = self.opened()
        calls = list(controller.provider.calls)
        self.assertEqual(controller.start_edit_save(controller.edit_title, controller.edit_body), ("unchanged", None))
        self.assertEqual(controller.provider.calls, calls)

    def test_empty_title_or_body_is_refused_before_the_service_with_a_sentence(self):
        controller, project_id = self.opened()
        calls = list(controller.provider.calls)
        for title, body in (("", LONG + "x"), ("제목", "  \n"), ("   ", "   ")):
            self.assertEqual(controller.start_edit_save(title, body), ("invalid", None))
            self.assertEqual(controller.view()["detail"]["editor"]["message"], T["post_edit_why_empty"])
        self.assertEqual(controller.provider.calls, calls)
        self.assertEqual((controller.edit_title, controller.edit_body), ("   ", "   "), "칸의 글은 그대로다")

    def test_a_reviewed_post_asks_first_and_the_save_does_not_start_without_the_dialog(self):
        controller, project_id = self.reviewed()
        self.assertEqual(controller.detail.platform(posts.PAGES).status, st.REVIEW_REQUIRED)
        begin_edit(controller)
        controller.edit_text_changed("제목", LONG + "!")
        calls = list(controller.provider.calls)
        self.assertEqual(controller.start_edit_save("제목", LONG + "!"), ("unconfirmed", None), "확인창을 보이지 않고 저장을 시작하는 길은 없다")
        self.assertEqual(controller.provider.calls, calls)
        dialog = controller.edit_save_dialog()
        self.assertEqual(dialog["title"], T["post_edit_save_title_review"], "검토 중은 승인이 아니라 '검토가 처음으로 돌아가요'")
        self.assertIn("GitHub Pages · 검토 중", dialog["body"])
        self.assertIn("판이 1 에서 2 로", dialog["body"])
        self.assertEqual((dialog["ok"], dialog["cancel"]), (T["post_edit_save_ok"], T["post_edit_save_cancel"]))
        self.assertEqual(controller.start_edit_save("제목", LONG + "!")[0], "started")
        controller.runner.job(posts_view.WRITE_KEY).join(10)

    def test_the_confirmation_is_for_this_post_and_this_revision_only_and_cancelling_it_takes_it_back(self):
        controller, project_id = self.reviewed()
        begin_edit(controller)
        controller.edit_text_changed("제목", LONG + "!")
        controller.edit_save_dialog()
        controller.discard_edit_confirm()
        self.assertEqual(controller.start_edit_save("제목", LONG + "!"), ("unconfirmed", None), "취소·Esc 로 닫은 확인창은 더 믿지 않는다")
        controller.edit_save_dialog()
        controller.edit_text_changed("제목", LONG + "!!")
        self.assertEqual(controller.start_edit_save("제목", LONG + "!!"), ("unconfirmed", None), "글을 더 고치면 확인은 다시 받는다")

    def test_the_approval_side_state_is_thrown_away_on_save_so_an_old_result_cannot_approve(self):
        """승인을 우회할 수 없다 — 검토 결과를 받고 승인 확인창까지 본 글을 고쳐 저장하면 검토 결과도 확인 표시도 사라지고, 다시 검토하기 전에는 승인할 수 없다."""
        controller, project_id = self.reviewed()
        self.assertTrue(controller.approval()[0])
        controller.approve_dialog()
        self.assertIsNotNone(controller.approve_asked)
        begin_edit(controller)
        status, end, todo = save(controller, "제목", LONG + "\n\n더 쓴 글")
        self.assertEqual((status, end), ("started", "ok"))
        self.assertEqual((controller.review, controller.approve_asked), (None, None))
        self.assertEqual(controller.detail.platform(posts.PAGES).status, st.DRAFT_GENERATED)
        self.assertEqual(controller.approval(), (False, "post_approve_why_none"))
        self.assertIsNone(controller.approve_dialog())
        self.assertEqual(controller.start_approve()[0], "refused")
        review_pages(controller)
        self.assertTrue(controller.approval()[0], "다시 검토하면 승인할 수 있다")

    def test_an_approved_post_says_the_approval_is_released_in_the_confirmation_and_after_saving(self):
        controller, project_id = self.reviewed()
        controller.approve_dialog()
        drive(controller, lambda **cb: controller.start_approve(**cb))
        self.assertEqual(controller.detail.platform(posts.PAGES).status, st.APPROVED)
        begin_edit(controller)
        controller.edit_text_changed("제목", LONG + "!")
        self.assertEqual(controller.edit_save_dialog()["title"], T["post_edit_save_title_approved"])
        status, end, _todo = drive(controller, lambda **cb: controller.start_edit_save("제목", LONG + "!", **cb))
        self.assertEqual((status, end), ("started", "ok"))
        self.assertEqual(controller.view()["notice"], {"level": "ok", "text": T["post_edit_done"].format(before=1, after=2) + T["post_edit_done_approved"]})
        self.assertEqual(controller.detail.platform(posts.PAGES).status, st.DRAFT_GENERATED)

    def test_a_failed_save_keeps_the_text_and_shows_the_reason_inside_the_card(self):
        controller, project_id = self.opened(fail={"edit_post": posts.PostFailure(T["post_fail_locked"], code="STORE_LOCKED", kind="locked")})
        status, end, todo = save(controller, "제목", LONG + "!")
        self.assertEqual((status, end, todo), ("started", "failed", {}))
        self.assertEqual((controller.edit_mode, controller.edit_title, controller.edit_body), ("editing", "제목", LONG + "!"))
        editor = controller.view()["detail"]["editor"]
        self.assertEqual((editor["message"], editor["dirty"], editor["body_value"]), (T["post_fail_locked"], True, LONG + "!"))
        self.assertIsNone(controller.view()["notice"], "실패는 알림 줄이 아니라 편집 카드 안에 보인다")
        controller.edit_text_changed("제목", LONG + "!!")
        self.assertEqual(controller.edit_message, "", "다시 고치기 시작하면 이전 실패 문장은 거둔다")

    def test_a_stale_or_locked_failure_keeps_the_text_and_asks_to_read_again(self):
        for kind, code in (("stale", "STALE"), ("state", "STATUS_TRANSITION_INVALID")):
            with self.subTest(kind=kind):
                controller, project_id = self.opened(fail={"edit_post": posts.PostFailure(T["post_fail_edit_stale"], code=code, kind=kind)})
                status, end, todo = save(controller, "제목", LONG + "!")
                self.assertEqual((end, todo), ("failed", {"reload": True}))
                self.assertEqual((controller.edit_mode, controller.edit_body), ("editing", LONG + "!"))

    def test_a_save_of_a_post_that_vanished_closes_it_and_reads_the_list_again(self):
        controller, project_id = self.opened(fail={"edit_post": posts.PostFailure(T["post_fail_notfound"], code="CONTENT_NOT_FOUND", kind="notfound")})
        status, end, todo = save(controller, "제목", LONG + "!")
        self.assertEqual((end, todo), ("failed", {"reload_list": True}))
        self.assertEqual((controller.open_id, controller.edit_mode), (None, ""))

    def test_an_unexpected_error_while_saving_keeps_the_text(self):
        controller, project_id = self.opened()
        controller.pending = {"kind": "edit"}
        controller.apply_write_unexpected(RuntimeError("x"))
        self.assertEqual((controller.edit_mode, controller.edit_message), ("editing", T["post_fail_other"]))

    def test_the_title_and_the_body_are_what_the_service_got(self):
        controller, project_id = self.opened(title="원래 제목")
        save(controller, "  바뀐 제목  ", LONG + "\n\n끝")
        stored = controller.provider.projects[project_id]
        self.assertEqual((stored.title, stored.source_content, stored.revision), ("바뀐 제목", LONG + "\n\n끝", 2), "제목의 앞뒤 공백만 뗀다 — 본문은 그대로")

    def test_a_key_shape_is_refused_with_where_and_kind_only_and_the_text_stays(self):
        controller, project_id = self.opened()
        status, end, _todo = save(controller, "제목", LONG + "\n\n" + KEY)
        self.assertEqual(end, "failed")
        message = controller.view()["detail"]["editor"]["message"]
        self.assertIn("저장하지 않았어요", message)
        self.assertNotIn(KEY, message)
        self.assertNotIn(KEY[:10], message)
        self.assertEqual(controller.edit_body, LONG + "\n\n" + KEY, "고친 글은 칸에 그대로 남는다 — 지우고 다시 저장하면 된다")
        self.assertEqual(controller.provider.projects[project_id].revision, 1, "아무것도 저장하지 않았다")

    def test_while_saving_the_inputs_are_read_only_and_cancel_is_not_possible(self):
        provider = post_fake.FakePostsProvider("empty")
        project_id = provider.add_post("글", LONG)
        controller = posts_view.PostsController(provider, jobs.JobRunner())
        controller.apply_loaded(provider.load_posts(SAFE, NEVER))
        open_post(controller, project_id)
        begin_edit(controller)
        controller.edit_text_changed("제목", LONG + "!")
        release, _held = hold_calls(provider, "edit_post")                                      # 저장이 도는 동안을 신호로 붙잡는다(시간이 아니라 신호 — PC 부하와 상관없다)
        self.addCleanup(release.set)
        status, job = controller.start_edit_save("제목", LONG + "!")
        self.assertEqual(status, "started")
        editor = controller.view()["detail"]["editor"]
        self.assertEqual((editor["readonly"], editor["saving"], editor["cancel"]["enabled"], editor["reset"]["enabled"], editor["save"]["enabled"]), (True, T["post_edit_saving"], False, False, False))
        self.assertEqual(controller.request_cancel_edit(), "busy")
        self.assertEqual(controller.start_edit_save("제목", LONG + "!"), ("busy", None), "한 번에 하나 — 두 번 눌러도 한 번만 저장된다")
        release.set()
        job.join(10)

    def test_while_saving_the_reset_to_the_original_gives_nothing_and_leaves_the_typed_text_as_it_is(self):
        """S2-2(검증 S 의 변이 MS09: `edit_reset_text` 의 '저장이 도는 중' 막을 뺀다) — 저장이 도는 중에는 `처음 상태로`(`edit_reset_text`)가 아무것도 돌려주지 않고 컨트롤러가 쥔 친 글도 그대로다.
        뷰모델이 그 단추를 꺼 두어(위 시험) 사용자는 닿지 않지만 컨트롤러에도 막이 한 겹 더 있다 — 막이 없으면 도는 저장 사이에 친 글이 처음 글로 바뀌고, 그 저장이 실패하면 컨트롤러에는 처음 글이 남는다."""
        provider = post_fake.FakePostsProvider("empty")
        project_id = provider.add_post("글", LONG)
        controller = posts_view.PostsController(provider, jobs.JobRunner())
        controller.apply_loaded(provider.load_posts(SAFE, NEVER))
        open_post(controller, project_id)
        begin_edit(controller)
        controller.edit_text_changed("고친 제목", LONG + "!")
        release, started = hold_calls(provider, "edit_post")
        self.addCleanup(controller.runner.cancel_all)
        self.addCleanup(release.set)
        status, job = controller.start_edit_save("고친 제목", LONG + "!")
        self.assertEqual(status, "started")
        self.assertTrue(started.wait(10))
        self.assertTrue(controller.pending_edit(), "이 시험이 뜻을 가진다 — 저장이 도는 중이다")
        before = (controller.edit_title, controller.edit_body, controller.edit_dirty, controller.edit_message, controller.edit_confirm, controller.edit_mode)
        self.assertIsNone(controller.edit_reset_text(), "저장이 도는 중에는 `처음 상태로` 가 읽은 그대로의 글을 돌려주지 않는다")
        self.assertEqual((controller.edit_title, controller.edit_body, controller.edit_dirty, controller.edit_message, controller.edit_confirm, controller.edit_mode), before, "친 글도 표시도 그대로다")
        self.assertEqual((controller.edit_title, controller.edit_body), ("고친 제목", LONG + "!"), "도는 저장이 쥔 글이 곧 컨트롤러의 글이다 — 처음 글로 바뀌지 않았다")
        release.set()
        job.join(10)

    def test_a_restore_in_progress_blocks_the_save_and_says_why(self):
        controller, project_id = self.opened()
        controller.save_gate = lambda: True
        controller.edit_text_changed("제목", LONG + "!")
        self.assertEqual(controller.start_edit_save("제목", LONG + "!"), ("restoring", None))
        self.assertEqual(controller.view()["detail"]["editor"]["save"]["why"], T["post_edit_why_restoring"])


class PostEditLeaveTest(unittest.TestCase):
    def opened(self, dirty=True, body=LONG):
        controller, project_id = make(body)
        open_post(controller, project_id)
        begin_edit(controller)
        if dirty:
            controller.edit_text_changed("바뀐 제목", body)
        return controller, project_id

    def test_cancel_without_changes_closes_at_once_and_with_changes_asks(self):
        controller, _ = self.opened(dirty=False)
        self.assertEqual(controller.request_cancel_edit(), "closed")
        self.assertEqual(controller.edit_mode, "")
        controller, _ = self.opened()
        self.assertEqual(controller.request_cancel_edit(), "ask")
        self.assertEqual((controller.edit_mode, controller.edit_ask), ("editing", True))
        self.assertEqual(make()[0].request_cancel_edit(), "none")

    def test_the_three_way_dialog_has_save_discard_stay_with_save_first_and_stay_on_escape(self):
        controller, _ = self.opened()
        dialog = controller.edit_leave_dialog("cancel")
        self.assertEqual([item["key"] for item in dialog["choices"]], ["save", "discard", "stay"])
        self.assertEqual([item["text"] for item in dialog["choices"]], [T["post_edit_choice_save"], T["post_edit_choice_leave"], T["post_edit_choice_stay"]])
        self.assertEqual([item["kind"] for item in dialog["choices"]], ["primary", "danger", "secondary"])
        self.assertEqual((dialog["first"], dialog["after"], dialog["posts_edit"], dialog["title"]), ("save", "cancel", True, T["post_edit_leave_title"]))
        self.assertTrue(dialog["body"].startswith(T["post_edit_leave_body"]))
        self.assertEqual(controller.edit_leave_dialog("close")["choices"][1]["text"], T["post_edit_choice_close"])

    def test_the_dialog_names_what_saving_would_reset(self):
        controller, project_id = make(LONG)
        open_post(controller, project_id)
        review_pages(controller)
        begin_edit(controller)
        controller.edit_text_changed("바뀐 제목", LONG)
        body = controller.edit_leave_dialog("leave")["body"]
        self.assertIn("GitHub Pages · 검토 중", body)
        self.assertIn("다시 검토해야 해요", body)

    def test_there_is_no_dialog_when_nothing_changed(self):
        controller, _ = self.opened(dirty=False)
        self.assertIsNone(controller.edit_leave_dialog("leave"))
        self.assertIsNone(controller.close_dialog())

    def test_stay_takes_the_asked_mark_back_and_discard_forgets_the_text(self):
        controller, _ = self.opened()
        controller.edit_leave_dialog("cancel")
        controller.discard_edit_leave()
        self.assertEqual((controller.edit_ask, controller.edit_dirty), (False, True))
        controller.edit_discard()
        self.assertEqual((controller.edit_mode, controller.edit_title, controller.edit_body, controller.edit_original), ("", "", "", None))

    def test_closing_the_post_never_throws_away_edits_silently(self):
        """어느 길로 `close_post` 를 불러도 고친 글은 사라지지 않는다 — 고친 곳이 있으면 닫지 않고 안내만 남긴다(`force` 만 닫는다: 글이 사라졌거나 예상 못 한 오류)."""
        controller, project_id = self.opened()
        self.assertIsNone(controller.close_post())
        self.assertEqual((controller.open_id, controller.edit_mode, controller.edit_ask), (project_id, "editing", True))
        self.assertEqual(controller.view()["notice"], {"level": "warning", "text": T["post_edit_unsaved_notice"]})
        self.assertEqual(controller.close_post(force=True), project_id)
        self.assertEqual((controller.open_id, controller.edit_mode), (None, ""))

    def test_closing_a_post_with_no_changes_just_works_and_forgets_the_edit_mode(self):
        controller, project_id = self.opened(dirty=False)
        self.assertEqual(controller.close_post(), project_id)
        self.assertEqual(controller.edit_mode, "")

    def test_has_unsaved_and_the_quit_check_include_the_edit(self):
        controller, _ = self.opened(dirty=False)
        self.assertFalse(controller.has_unsaved())
        self.assertEqual(controller.request_quit(), "none")
        controller.edit_text_changed("바뀐 제목", LONG)
        self.assertTrue(controller.has_unsaved())
        self.assertEqual(controller.request_quit(), "edit")
        self.assertTrue(controller.close_dialog()["posts_edit"])
        self.assertFalse(controller.import_ask, "고친 글의 닫기 확인은 가져오기 확인 줄이 아니다")

    def test_the_import_dialog_unsaved_check_still_works_as_before(self):
        controller, _ = make()
        controller.open_import()
        controller.import_edited(True)
        self.assertTrue(controller.has_unsaved())
        self.assertEqual(controller.request_quit(), "ask")
        self.assertEqual(controller.close_dialog()["posts"], True)

    def test_a_dirty_edit_asks_before_leaving_the_screen_and_a_clean_one_does_not(self):
        state = app_state.AppState(posts=post_fake.FakePostsProvider("empty"))
        project_id = state.posts_provider.add_post("글", LONG)
        state.posts.apply_loaded(state.posts_provider.load_posts(SAFE, NEVER))
        state.page = "posts"
        open_post(state.posts, project_id)
        begin_edit(state.posts)
        self.assertIsNone(state.leave_guard("home"), "고친 곳이 없으면 묻지 않는다")
        state.posts.edit_text_changed("바뀐 제목", LONG)
        dialog = state.leave_guard("home")
        self.assertTrue(dialog["posts_edit"])
        self.assertEqual([item["key"] for item in dialog["choices"]], ["save", "discard", "stay"])
        self.assertIsNone(state.leave_guard("posts"), "같은 메뉴는 이 갈래가 묻지 않는다(NAV 갈래의 몫)")
        self.assertIsNone(state.leave_guard("없는메뉴"))


class PostEditSectionsTest(unittest.TestCase):
    def sections(self, controller):
        return {section["key"]: section for section in controller.view()["detail"]["review"]["panel"]["result"]["sections"]}

    def test_a_short_post_blocked_by_length_gets_the_fix_button_that_goes_to_the_end_of_the_text(self):
        controller, project_id = make(SHORT)
        open_post(controller, project_id)
        review_pages(controller)
        gates = self.sections(controller)["gates"]
        self.assertEqual(gates["fix"], {"text": T["post_edit_fix"], "a11y": T["post_edit_fix_a11y"], "focus": "body_end", "enabled": True})
        self.assertTrue(gates["lines"][1].endswith(T["post_fix_edit"]))
        self.assertIsNone(self.sections(controller)["secret"]["fix"], "통과한 구역에는 단추가 없다")
        self.assertIsNone(self.sections(controller)["health"]["fix"])

    def test_a_block_that_is_not_about_length_opens_the_editor_at_the_start(self):
        controller, project_id = make(LONG + "\n\n<div>태그</div>")
        open_post(controller, project_id)
        review_pages(controller)
        gates = self.sections(controller)["gates"]
        self.assertEqual(gates["fix"]["focus"], "body_start")
        self.assertTrue(gates["lines"][1].endswith(T["post_fix_edit"]))

    def test_a_health_block_and_a_secret_block_each_have_their_own_fix_button(self):
        controller, project_id = make(post_fake.sample_text() + "\n\n이 영양제를 먹으면 통증이 완전히 사라집니다.")
        open_post(controller, project_id)
        review_pages(controller)
        health = self.sections(controller)["health"]
        self.assertEqual(health["badge"]["text"], T["post_badge_block"])
        self.assertEqual(health["fix"]["text"], T["post_edit_fix"])
        self.assertTrue(health["lines"][0].endswith(T["post_fix_edit"]))
        provider = post_fake.FakePostsProvider("empty")
        secret_id = provider.add_post("키 글", LONG + "\n\n" + KEY)
        secret = posts_view.PostsController(provider, jobs.JobRunner())
        secret.apply_loaded(provider.load_posts(SAFE, NEVER))
        open_post(secret, secret_id)
        review_pages(secret)
        block = self.sections(secret)["secret"]
        self.assertEqual(block["fix"]["text"], T["post_edit_fix"])
        self.assertTrue(block["lines"][0].endswith(T["post_fix_edit"]))
        self.assertNotIn(KEY, " ".join(block["lines"]))

    def test_a_post_that_went_outside_has_no_fix_button_and_the_sentence_points_to_the_copy(self):
        controller, project_id = make(SHORT)
        open_post(controller, project_id)
        review_pages(controller)
        set_status(controller.provider, project_id, posts.NAVER_B, st.PUBLISHED_MANUAL)
        reload_detail(controller)
        gates = self.sections(controller)["gates"]
        self.assertIsNone(gates["fix"])
        self.assertTrue(gates["lines"][1].endswith(T["post_fix_copy"]))
        self.assertEqual(controller.view()["detail"]["edit_row"]["copy"]["visible"], True)

    def test_no_fix_button_while_editing(self):
        controller, project_id = make(SHORT)
        open_post(controller, project_id)
        review_pages(controller)
        begin_edit(controller)
        self.assertIsNone(self.sections(controller)["gates"]["fix"])

    def test_the_fix_button_is_off_while_a_write_runs(self):
        provider = post_fake.FakePostsProvider("empty")
        project_id = provider.add_post("글", SHORT)
        controller = posts_view.PostsController(provider, jobs.JobRunner())
        controller.apply_loaded(provider.load_posts(SAFE, NEVER))
        open_post(controller, project_id)
        review_pages(controller)
        self.assertEqual(self.sections(controller)["gates"]["fix"]["enabled"], True)
        release, _held = hold_calls(provider, "import_post")                                    # 쓰기(가져오기)가 도는 동안 검토 결과는 그대로 보이고 단추만 꺼진다 — 도는 동안을 신호로 붙잡는다(시간이 아니라 신호)
        self.addCleanup(release.set)
        controller.open_import()
        started, job = controller.start_import("다른 글", LONG)
        self.assertEqual(started, "started")
        self.assertEqual(self.sections(controller)["gates"]["fix"]["enabled"], False)
        release.set()
        job.join(10)


class PostEditCopyTest(unittest.TestCase):
    def test_a_copy_reads_the_source_and_asks_the_shell_to_fill_the_import_dialog(self):
        controller, project_id = make(LONG, title="올라간 글")
        open_post(controller, project_id)
        set_status(controller.provider, project_id, posts.PAGES, st.PUSHED)
        reload_detail(controller)
        controller.apply_loaded(controller.provider.load_posts(SAFE, NEVER))                   # 목록도 다시 읽었다(쓰기가 끝나면 셸이 하는 일)
        kind, source = begin_edit(controller, copy=True)
        self.assertEqual((kind, source.title, source.body), ("copy", "올라간 글", LONG))
        self.assertEqual(controller.edit_mode, "", "복제는 편집 모드로 들어가지 않는다")
        self.assertTrue(controller.open_copy())
        self.assertEqual((controller.import_open, controller.import_note), (True, T["post_copy_new_note"]))
        self.assertEqual(controller.import_view(1, 1, "올라간 글")["same_title"], T["post_im_same_title_one"].format(status="GitHub Pages: 올림(공개 확인 전)"))

    def test_a_copy_is_possible_for_an_editable_post_too_and_never_changes_the_original(self):
        controller, project_id = make(LONG)
        open_post(controller, project_id)
        before = (controller.provider.projects[project_id].title, controller.provider.projects[project_id].revision)
        self.assertEqual(begin_edit(controller, copy=True)[0], "copy")
        self.assertEqual((controller.provider.projects[project_id].title, controller.provider.projects[project_id].revision), before)
        self.assertEqual(set(controller.provider.calls) & {"edit_post", "import_post"}, set())

    def test_importing_the_copy_makes_a_second_post_and_leaves_the_first(self):
        controller, project_id = make(LONG, title="올라간 글")
        open_post(controller, project_id)
        set_status(controller.provider, project_id, posts.PAGES, st.MERGE_PENDING)
        reload_detail(controller)
        kind, source = begin_edit(controller, copy=True)
        controller.open_copy()
        status, end, todo = drive(controller, lambda **cb: controller.start_import(source.title, source.body + "\n\n고친 부분", **cb))
        self.assertEqual((status, end), ("started", "ok"))
        self.assertEqual(len(controller.provider.projects), 2)
        self.assertEqual(controller.provider.projects[project_id].variants[posts.PAGES].status, st.MERGE_PENDING, "원래 글은 그대로다")
        self.assertNotEqual(controller.open_id, project_id)


FLOW_SOURCE = ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "post_flow.py"
FLOW_METHODS = ("post_edit_save", "post_edit_shortcut", "_post_edit_no_card", "_post_edit_start_save")


def flow_namespace(*names):
    """셸(`PostFlowMixin`)의 글 고치기 메서드의 **실제 소스**를 뽑아 돌릴 수 있게 한다 — PySide6 가 없는 환경(CI 의 한 칸)에서도 셸의 길을 가짜 `self` 로 시험한다(위젯·창 0). 뽑은 함수가 쓰는 바깥 이름은 `T` 와 `apply_status` 뿐이다."""
    source = FLOW_SOURCE.read_text(encoding="utf-8")
    found = {}
    for cls in ast.walk(ast.parse(source)):
        if isinstance(cls, ast.ClassDef) and cls.name == "PostFlowMixin":
            for item in cls.body:
                if isinstance(item, ast.FunctionDef) and item.name in names:
                    found[item.name] = ast.get_source_segment(source, item)
    assert set(found) == set(names), set(names) - set(found)
    namespace = {"T": T, "apply_status": lambda card, vm: None}
    for code in found.values():
        exec(code, namespace)    # noqa: S102 — 이 저장소의 소스 파일에서 뽑은 메서드뿐이다
    return namespace


def fake_shell(controller, card=None, dialog_open=False, page="posts"):
    """셸이 `self` 로 쓰는 것만 가진 가짜 — 알림·확인창·저장 시작이 기록된다. 메서드는 실제 소스를 그대로 빌려 온다."""
    log = types.SimpleNamespace(notes=[], dialogs=[], renders=0)
    shell = types.SimpleNamespace(state=types.SimpleNamespace(posts=controller, page=page, save_blocked=lambda: False), dialog=types.SimpleNamespace(is_open=dialog_open),
                                  _post_edit_card=lambda: card, notify=log.notes.append, _notify_restoring=lambda: log.notes.append("restoring"), show_dialog=lambda *args, **kwargs: log.dialogs.append((args, kwargs)),
                                  posts_write_bridge=types.SimpleNamespace(callbacks=lambda: {}), render=lambda: None, _post_edit_after=None)
    namespace = flow_namespace(*FLOW_METHODS)
    for name in FLOW_METHODS:
        setattr(shell, name, functools.partial(namespace[name], shell))
    return shell, log


def card_of(controller):
    """칸이 있는 것처럼 — 칸의 글은 컨트롤러가 받아 둔 글이다(진짜 칸은 위젯 시험이 본다)."""
    return types.SimpleNamespace(title_text=lambda: controller.edit_title, body_text=lambda: controller.edit_body)


def hidden_editor(body=LONG, title="원래 제목", status=None):
    """고치는 중에 상세 읽기가 (예외가 아니라) 정상적인 실패로 끝나 편집 카드가 화면에서 사라진 상태 — 컨트롤러는 편집과 친 글을 쥔 채 상세 상태만 `error` 다."""
    controller, project_id = make(body, title)
    open_post(controller, project_id)
    if status == "reviewed":
        review_pages(controller)
    begin_edit(controller)
    controller.edit_text_changed(title + " 고침", body + "\n\n친 글 끝")
    controller.provider.fail = {"load_post": posts.PostFailure("읽을 수 없어요", code="X", kind="offline")}
    results = {}
    job = controller.reload_detail(on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    job.join(10)
    assert controller.apply_detail_failed(results["failed"]) == "error"
    return controller, project_id


def typed_editor(status=None, body=LONG, title="원래 제목"):
    """고치는 중이고 글을 더 친 편집기(카드는 있다) — `status == "reviewed"` 면 먼저 Pages 검토를 마쳐 **저장하면 검토가 처음으로 돌아가는** 글이다(저장 확인창이 있다)."""
    controller, project_id = make(body, title)
    open_post(controller, project_id)
    if status == "reviewed":
        review_pages(controller)
    begin_edit(controller)
    controller.edit_text_changed(title + " 고침", body + "\n\n친 글 끝")
    return controller, project_id


def live_shell(controller):
    """`fake_shell` 에 진짜 셸의 버릇 셋을 더한 가짜 — 확인창은 사용자가 닫을 때까지 열려 있고(`dialog.is_open`), 편집 카드는 고치는 중일 때만 있으며(저장이 끝나 상세로 돌아가면 사라진다),
    쓰기의 끝남은 `log.results` 에 받아 둔다(`log.done` 이 선다 — 시험이 컨트롤러의 `apply_write_*` 로 넘긴다. 진짜 셸이 슬롯에서 하는 일)."""
    shell, log = fake_shell(controller)
    log.results, log.done = {}, threading.Event()

    def show_dialog(*args, **kwargs):
        log.dialogs.append((args, kwargs))
        shell.dialog.is_open = True

    def finished(key):
        return lambda value, _payload: (log.results.setdefault(key, value), log.done.set())
    shell.show_dialog = show_dialog
    shell._post_edit_card = lambda: card_of(controller) if controller.edit_mode == "editing" else None
    shell.posts_write_bridge = types.SimpleNamespace(callbacks=lambda: {"on_done": finished("ok"), "on_error": finished("failed")})
    return shell, log


def press_confirm_ok(shell, log, index=0):
    """저장 확인창의 `저장` — 창이 닫히고 그 창이 받아 둔 `on_ok` 가 불린다 → 그 반환."""
    shell.dialog.is_open = False
    return log.dialogs[index][1]["on_ok"]()


def apply_finished_save(controller, log):
    """붙잡았던 저장이 끝나기를 기다려 그 결과를 컨트롤러가 받게 한다(진짜 셸의 `_show_posts_written` 이 하는 일)."""
    assert log.done.wait(10), "저장이 끝나지 않았다"
    assert "ok" in log.results, log.results
    return controller.apply_write_ok(log.results["ok"])


def wait_for_the_gap(controller, log):
    """붙잡았던 저장 일감이 **끝난** 틈까지 기다린다(검증 S S3-1) — 일감은 더 돌지 않고(`busy` 거짓 — 작업은 콜백이 불리기 전에 '안 도는 중' 이 된다) 그 결과는 `log.results` 에 받아 둔 채 컨트롤러는 아직 받지 않았다
    (진짜 셸에서는 화면 스레드의 슬롯이 아직 못 받은 이벤트 한 바퀴). 컨트롤러의 `pending` 은 아직 저장 일이다."""
    assert log.done.wait(10), "저장이 끝나지 않았다"
    assert not controller.busy and controller.pending is not None and controller.pending.get("kind") == "edit", (controller.busy, controller.pending)


class PostEditShellRoutesTest(unittest.TestCase):
    """셸의 `저장`·Ctrl+S 길(순수 — 실제 메서드 소스를 가짜 `self` 로 돌린다): R-3(칸이 없을 때 이유를 말한다)·R-1(다른 확인창이 떠 있으면 저장하지 않는다)·Ctrl+S 의 보호막."""

    NOTICE = T["post_edit_no_card"].format(retry=T["post_retry"])

    def test_the_texts_for_a_save_with_no_card_say_why_and_where_to_read_again(self):
        self.assertIn("'{retry}'", T["post_edit_no_card"], "다시 읽는 단추의 이름은 글자표의 이름(`post_retry`)을 끼워 넣는다 — 글자를 되풀이하지 않는다")
        self.assertIn(f"'{T['post_retry']}'", self.NOTICE)
        self.assertNotRegex(self.NOTICE + T["post_edit_no_card_after"], r"\d", "새 글에는 숫자가 없다")

    def test_the_three_way_save_choice_with_the_card_hidden_says_why_keeps_the_text_and_says_the_move_did_not_happen(self):
        """R-3 — 읽기가 실패해 편집 카드가 화면에서 숨은 동안 세 갈래 확인창의 `저장` 은 칸에서 글을 읽을 수 없어 저장하지 못한다: 조용히 끝나지 않고 이유를 한 줄로 말하고, 이어서 하려던 이동도 하지 않았다고 말한다."""
        controller, project_id = hidden_editor()
        before = (controller.edit_title, controller.edit_body, controller.edit_mode)
        self.assertEqual((controller.detail_state, controller.edit_dirty), ("error", True))
        for kind in ("leave", "list", "close"):
            with self.subTest(after=kind):
                self.assertIsNotNone(controller.edit_leave_dialog("close" if kind == "close" else "leave"), "세 갈래 확인창이 먼저 떠 있다 — 그 창을 보이는 중이라는 표시(`edit_ask`)가 서 있다(검증 Q QN07)")
                self.assertTrue(controller.edit_ask)
                shell, log = fake_shell(controller)
                moved = []
                result = shell.post_edit_save(after=(kind, lambda: moved.append(kind)), by_choice=True)
                self.assertEqual((result, moved, log.notes, log.dialogs), ("no-card", [], [self.NOTICE + T["post_edit_no_card_after"]], []))
                self.assertEqual((controller.edit_title, controller.edit_body, controller.edit_mode, controller.edit_ask), (*before, False))
                self.assertEqual(controller.provider.calls.count("edit_post"), 0, "저장을 시작하지 않았다")

    def test_save_with_the_card_hidden_says_why_and_ctrl_s_still_answers_that_it_handled_the_key(self):
        controller, project_id = hidden_editor()
        shell, log = fake_shell(controller)
        self.assertEqual(shell.post_edit_save(), "no-card")
        self.assertEqual(log.notes, [self.NOTICE], "이어서 하려던 일이 없으면 그 말은 붙지 않는다")
        log.notes.clear()
        self.assertIs(shell.post_edit_shortcut(), True, "Ctrl+S 는 처리했다고 답한다(키가 다른 곳으로 새지 않는다) — 이유는 알림이 말한다")
        self.assertEqual((log.notes, controller.provider.calls.count("edit_post"), controller.edit_mode), ([self.NOTICE], 0, "editing"))

    def test_the_save_that_follows_the_confirmation_dialog_also_says_why_when_the_card_is_gone(self):
        controller, project_id = hidden_editor(status="reviewed")
        shell, log = fake_shell(controller)
        self.assertEqual(shell._post_edit_start_save(("close", None)), "no-card")
        self.assertEqual(log.notes, [self.NOTICE + T["post_edit_no_card_after"]])
        self.assertEqual(shell._post_edit_start_save(None), "no-card")
        self.assertEqual(log.notes[-1], self.NOTICE)

    def test_the_card_coming_back_makes_the_same_save_work_again(self):
        controller, project_id = hidden_editor()
        results = {}
        controller.provider.fail = {}
        job = controller.reload_detail(on_done=lambda result, _payload: results.setdefault("ok", result))
        job.join(10)
        self.assertTrue(controller.apply_detail(results["ok"]))
        shell, log = fake_shell(controller, card_of(controller))
        result = shell.post_edit_save()
        self.assertEqual((result, log.notes), ("started", []), "카드가 돌아오면 저장이 시작된다")
        controller.runner.cancel_all()

    def test_a_covered_save_while_another_dialog_is_open_saves_nothing_and_keeps_the_open_dialogs_mark(self):
        """R-1 — 확인창이 떠 있는 동안 접근성 동작으로 가려진 `저장` 이 눌려도 저장 확인을 건너뛰고 저장하지 않는다. 열려 있는 확인창이 쓰는 확인 표시도 건드리지 않는다."""
        controller, project_id = hidden_editor(status="reviewed")
        results = {}
        controller.provider.fail = {}
        controller.reload_detail(on_done=lambda result, _payload: results.setdefault("ok", result)).join(10)
        controller.apply_detail(results["ok"])
        card = card_of(controller)
        shell, log = fake_shell(controller, card, dialog_open=True)
        self.assertEqual(shell.post_edit_save(), "dialog-open")
        self.assertEqual((log.notes, log.dialogs, controller.edit_confirm, controller.provider.calls.count("edit_post")), ([], [], None, 0), "확인 표시가 서지 않았다 — 저장은 확인창을 거쳐야 한다")
        self.assertEqual(controller.start_edit_save(card.title_text(), card.body_text()), ("unconfirmed", None), "컨트롤러의 방어도 그대로다")
        controller.edit_save_dialog()                                                          # 저장 확인창이 떠 있는 때 — 그 창이 세운 표시가 있다
        mark = controller.edit_confirm
        self.assertEqual(shell.post_edit_save(), "dialog-open")
        self.assertEqual(controller.edit_confirm, mark, "열려 있는 확인창의 표시는 그대로다")
        closed, closed_log = fake_shell(controller, card, dialog_open=False)
        controller.discard_edit_confirm()
        self.assertEqual(closed.post_edit_save(), "asked", "확인창이 없을 때는 같은 `저장` 이 확인창을 먼저 띄운다")
        self.assertEqual((len(closed_log.dialogs), controller.edit_confirm is not None), (1, True))

    def test_a_save_choice_of_the_three_way_dialog_is_not_stopped_by_the_dialog_that_is_still_closing(self):
        controller, project_id = hidden_editor(status="reviewed")
        results = {}
        controller.provider.fail = {}
        controller.reload_detail(on_done=lambda result, _payload: results.setdefault("ok", result)).join(10)
        controller.apply_detail(results["ok"])
        shell, log = fake_shell(controller, card_of(controller), dialog_open=True)
        self.assertEqual(shell.post_edit_save(by_choice=True), "started", "세 갈래 확인창의 `저장` 은 확인창이 아직 열린 채로 와도 저장한다(그 창이 같은 말을 이미 담았다)")
        controller.runner.cancel_all()

    def test_ctrl_s_does_not_even_try_to_save_while_a_dialog_is_open_or_when_not_editing(self):
        """`post_edit_shortcut` 의 보호막 — 확인창이 떠 있으면 저장 길을 부르지도 않는다(`post_edit_save` 안의 둘째 방어와 따로 본다)."""
        controller, project_id = hidden_editor()
        for dialog_open, page, expected in ((True, "posts", True), (False, "posts", True), (False, "home", False)):
            with self.subTest(dialog_open=dialog_open, page=page):
                shell, log = fake_shell(controller, card_of(controller), dialog_open=dialog_open, page=page)
                calls = []
                shell.post_edit_save = lambda after=None, by_choice=False: calls.append((after, by_choice))
                self.assertIs(shell.post_edit_shortcut(), expected)
                self.assertEqual(calls, [] if dialog_open or page != "posts" else [(None, False)])
        controller.edit_reset()
        shell, log = fake_shell(controller, None)
        self.assertIs(shell.post_edit_shortcut(), False, "고치는 중이 아니면 Ctrl+S 는 처리하지 않는다")

    # ---- S2-1 — 저장이 도는 중의 둘째 Ctrl+S 와 고치기가 끝난 뒤의 낡은 저장 확인창(독립 검증 S, WIP17) ----
    def test_a_second_ctrl_s_while_a_reviewed_post_is_saving_asks_nothing_again_and_only_says_it_is_busy(self):
        """S2-1 — 저장하면 검토가 처음으로 돌아가는 글에서 저장 확인창의 `저장` 으로 저장이 도는 중에 Ctrl+S(또는 `저장` 단추)가 또 와도 같은 확인창을 다시 띄우지 않고 저장도 다시 시작하지 않는다 — '다른 일을 하는 중' 안내 한 줄뿐이다.
        (고치기 전에는 둘째 확인창이 떴고 저장이 끝난 뒤 그 낡은 창의 `저장` 이 '카드가 없다'(R-3) 문장을 엉뚱하게 말했다.)"""
        controller, project_id = typed_editor("reviewed")
        shell, log = live_shell(controller)
        release, started = hold_calls(controller.provider, "edit_post")
        self.addCleanup(controller.runner.cancel_all)
        self.addCleanup(release.set)
        self.assertIs(shell.post_edit_shortcut(), True)
        self.assertEqual((len(log.dialogs), shell.dialog.is_open), (1, True), "첫 Ctrl+S 는 저장 확인창을 띄운다")
        self.assertEqual(press_confirm_ok(shell, log), "started")
        self.assertTrue(started.wait(10))
        self.assertTrue(controller.pending_edit(), "이 시험이 뜻을 가진다 — 저장이 도는 중이다")
        log.notes.clear()
        self.assertIs(shell.post_edit_shortcut(), True, "Ctrl+S 는 처리했다고 답한다(키가 다른 곳으로 새지 않는다)")
        self.assertEqual((len(log.dialogs), shell.dialog.is_open, log.notes, controller.edit_confirm), (1, False, [T["post_busy"]], None), "확인창도 확인 표시도 다시 서지 않고 안내만 한다")
        self.assertEqual(shell.post_edit_save(), "busy", "`저장` 단추 길(`post_edit_save` 를 바로 부름)도 같다")
        self.assertEqual((len(log.dialogs), shell.dialog.is_open, log.notes, controller.edit_confirm), (1, False, [T["post_busy"]] * 2, None))
        self.assertEqual(controller.provider.calls.count("edit_post"), 0, "아직 붙잡혀 있다 — 어느 누름도 저장을 따로 시작하지 않았다")
        release.set()
        apply_finished_save(controller, log)
        self.assertEqual((controller.provider.projects[project_id].revision, controller.provider.calls.count("edit_post"), controller.edit_mode, shell.dialog.is_open, len(log.dialogs)),
                         (2, 1, "", False, 1), "저장은 한 번이고 남은 확인창이 없다")

    def test_a_confirm_that_outlived_its_edit_saves_nothing_and_says_nothing_about_a_missing_card(self):
        """S2-1 — 저장 확인창이 떠 있는 사이 고치기가 끝났다면(저장됨·`저장 안 하고 나가기`·글이 닫힘·글이 사라짐) 그 낡은 창의 `저장` 은 말없이 끝난다: 저장하지 않고 '카드가 없다'(R-3) 문장도 말하지 않는다.
        그 문장은 **고치는 중인데 카드만 화면에 없을 때**의 말이다(위의 R-3 시험들이 그대로 지킨다)."""
        endings = {"saved": lambda controller: save(controller), "discarded": lambda controller: controller.edit_discard(), "closed": lambda controller: controller.close_post(force=True)}
        for name, end in endings.items():
            with self.subTest(ending=name):
                controller, project_id = typed_editor("reviewed")
                self.addCleanup(controller.runner.cancel_all)
                shell, log = live_shell(controller)
                self.assertEqual(shell.post_edit_save(), "asked")
                self.assertEqual((len(log.dialogs), shell.dialog.is_open), (1, True))
                end(controller)
                self.assertEqual(controller.edit_mode, "", "고치기는 확인창이 떠 있는 사이 끝났다")
                saves = controller.provider.calls.count("edit_post")
                log.notes.clear()
                self.assertIsNone(press_confirm_ok(shell, log), "낡은 확인창의 `저장` 은 아무것도 시작하지 않고 말없이 끝난다")
                self.assertEqual((log.notes, controller.provider.calls.count("edit_post"), controller.provider.projects[project_id].revision, shell._post_edit_after), ([], saves, 2 if name == "saved" else 1, None))

    def test_a_second_ctrl_s_while_a_save_with_a_follow_up_is_running_keeps_the_follow_up(self):
        """S2-1 의 막이 함께 지키는 것 — 세 갈래 확인창의 `저장`(저장한 뒤 나갈 곳이 붙는다)이 도는 중에 Ctrl+S 가 또 와도 도는 저장의 '이어서 할 일' 을 지우지 않는다.
        (옛 머리부터 둘째 Ctrl+S 의 '바쁨' 길이 그 일을 먼저 덮고 지웠다 — 저장이 끝나도 나가려던 곳으로 가지 않았다.)"""
        controller, project_id = typed_editor()
        shell, log = live_shell(controller)
        release, started = hold_calls(controller.provider, "edit_post")
        self.addCleanup(controller.runner.cancel_all)
        self.addCleanup(release.set)
        moved = []
        after = ("leave", lambda: moved.append("leave"))
        self.assertEqual(shell.post_edit_save(after=after, by_choice=True), "started")
        self.assertTrue(started.wait(10))
        self.assertIs(shell._post_edit_after, after, "도는 저장이 이어서 할 일을 쥐고 있다")
        self.assertIs(shell.post_edit_shortcut(), True)
        self.assertEqual((shell._post_edit_after is after, log.notes, len(log.dialogs), moved), (True, [T["post_busy"]], 0, []), "둘째 Ctrl+S 는 안내만 하고 이어서 할 일을 그대로 둔다")
        release.set()
        apply_finished_save(controller, log)
        self.assertEqual((controller.provider.projects[project_id].revision, shell._post_edit_after is after), (2, True), "저장이 끝날 때까지도 그대로다(진짜 셸은 끝남에서 이 값을 꺼내 이어서 한다)")

    def test_the_two_guards_are_the_first_statements_of_the_save_methods_before_anything_is_asked_read_or_started(self):
        """CI 에는 PySide6 가 없어 소스를 읽어 막의 자리를 못박는다(S2-1) — `post_edit_save` 는 '고치는 중이 아님' 다음 곧바로 '저장이 끝나지 않았음' 막(일감이 도는 중이거나 일감은 끝났지만 결과를 아직 못 받은 틈 — S3-1; 안내 + `busy`, 확인창·카드 읽기·글 받기보다 앞)이고,
        `_post_edit_start_save` 는 맨 앞이 '고치는 중이 아니면 말없이 None' 이다(카드는 그 다음에 찾는다 — 끝난 고치기의 낡은 확인창이 '카드가 없다' 문장을 말하지 않는다)."""
        tree = ast.parse(FLOW_SOURCE.read_text(encoding="utf-8"))
        methods = {item.name: item for cls in ast.walk(tree) if isinstance(cls, ast.ClassDef) and cls.name == "PostFlowMixin" for item in cls.body if isinstance(item, ast.FunctionDef)}

        def steps(name):
            body = methods[name].body
            body = body[1:] if isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) else body
            return [ast.unparse(statement) for statement in body]
        not_editing = "if posts.edit_mode != 'editing':\n    return None"
        save_steps = steps("post_edit_save")
        self.assertEqual(save_steps[:3], ["posts = self.state.posts", not_editing, "if posts.edit_save_unfinished():\n    self.notify(T['post_busy'])\n    return 'busy'"])
        self.assertNotIn("pending_edit", "\n".join(save_steps), "막 ① 은 일감만 보는 `pending_edit()` 가 아니라 일감이 끝난 틈까지 보는 `edit_save_unfinished()` 다(S3-1)")
        self.assertNotIn("edit_save_unfinished", "\n".join(save_steps[3:]), "막은 한 곳이다")
        start_steps = steps("_post_edit_start_save")
        self.assertEqual(start_steps[:2], ["posts = self.state.posts", not_editing])
        self.assertIn("self._post_edit_card()", start_steps[2], "카드는 막 다음에 찾는다")
        self.assertEqual(sum("edit_mode" in step for step in start_steps), 1, "막은 한 곳이다")

    def test_the_save_choice_with_no_card_takes_back_the_mark_of_the_three_way_dialog_that_was_showing(self):
        """S2-3(검증 S 의 변이 MS03: `_post_edit_no_card` 의 `discard_edit_leave()` 를 뺀다) — 세 갈래 확인창을 띄우면 '확인창을 보이는 중'(`edit_ask`) 표시가 서고, 그 창의 `저장` 이 카드가 없어 저장하지 못하면
        창은 이미 닫혔으니 표시를 거둔다. 이 표시를 읽는 곳은 위젯 시험(`test_ui_qt_posts_edit`)뿐이라(소스에는 적는 곳만 있다) 순수 시험이 따로 못박는다 — 표시가 거두어지지 않으면 `False` 로 확인하는 쪽이 빨개진다.
        (위의 세 갈래 시험도 이제 확인창을 먼저 띄운다 — 처음에는 표시가 처음부터 꺼져 있어 그 줄을 빼도 초록이었다. 이 시험은 그 줄을 따로 지키고 이유를 한 번만 말했는지도 본다.)"""
        for kind in ("leave", "list", "close"):
            with self.subTest(after=kind):
                controller, project_id = hidden_editor()
                self.assertIsNotNone(controller.edit_leave_dialog("close" if kind == "close" else "leave"), "고친 곳이 있어 세 갈래 확인창이 뜬다")
                self.assertTrue(controller.edit_ask, "확인창이 떠 있는 동안 표시가 서 있다")
                shell, log = fake_shell(controller)
                self.assertEqual(shell.post_edit_save(after=(kind, None), by_choice=True), "no-card")
                self.assertEqual((controller.edit_ask, controller.edit_mode, len(log.notes)), (False, "editing", 1), "표시는 거두고 편집은 그대로이며 이유를 한 번 말했다")


class PostEditSaveGapTest(unittest.TestCase):
    """검증 S 의 S3-1 — 저장 **일감은 끝났지만 그 결과를 컨트롤러가 아직 받지 않은 틈**(이벤트 한 바퀴: `busy` 는 거짓이고 `pending` 은 아직 저장 일)에서도 둘째 저장이 시작되지 않는다.
    옛 막은 일감이 '도는 중' 만 봐서(`pending_edit()`) 이 틈에 누른 Ctrl+S·`저장` 이 둘째 저장을 실제로 시작했다 — 첫 저장의 이어서 할 일을 지우고 성공한 저장 뒤에 '글이 그 사이에 바뀌어서 저장하지 않았어요' 를 틀리게 말했고,
    검토한 글은 둘째 저장 확인창까지 떴다(글이 사라지지는 않는다 — 판 충돌로 둘째 저장이 거절된다). 이제 `PostsController.edit_save_unfinished()` 한 질문이 도는 중과 이 틈을 함께 보고, 그 질문을 묻는 곳은 `start_edit_save` 와 셸의 `post_edit_save` 둘뿐이다.
    이 클래스는 또 ① 저장이 끝나는 길(`pending` 을 비우는 곳) 다섯 모두 끝난 뒤 새 저장이 시작됨 ② 문서(10-9)의 알려진 한계 줄이 말하는 모양(S2-4·S2-5·`edit_ask`·멈춘 `pending`)을 그대로 못박는다(S3-3 — 줄만 거짓으로 바꾼 변이가 살아남지 않게)."""

    CASES = (("검토 없는 글 — 세 갈래 확인창의 저장(이어서 할 일이 붙는다)", None, "choice"),
             ("검토 받은 글 — 세 갈래 확인창의 저장(이어서 할 일이 붙는다)", "reviewed", "choice"),
             ("검토 받은 글 — 저장 확인창의 저장", "reviewed", "dialog"))

    def first_save(self, status=None, via="choice"):
        """첫 저장을 붙잡아 시작하고 일감이 끝난 틈까지 간다 → (컨트롤러, 글 번호, 셸, 기록, 첫 저장이 쥔 '이어서 할 일')."""
        controller, project_id = typed_editor(status)
        shell, log = live_shell(controller)
        release, started = hold_calls(controller.provider, "edit_post")
        self.addCleanup(controller.runner.cancel_all)
        self.addCleanup(release.set)
        after = ("leave", lambda: None) if via == "choice" else None
        if via == "choice":
            self.assertEqual(shell.post_edit_save(after=after, by_choice=True), "started")
        else:
            self.assertIs(shell.post_edit_shortcut(), True)
            self.assertEqual(press_confirm_ok(shell, log), "started")
        self.assertTrue(started.wait(10))
        self.assertIs(shell._post_edit_after, after, "도는 저장이 이어서 할 일을 쥐고 있다")
        release.set()
        wait_for_the_gap(controller, log)
        return controller, project_id, shell, log, after

    def test_a_second_save_in_the_gap_starts_nothing_asks_nothing_and_keeps_the_follow_up_of_the_first(self):
        """S3-1 — 일감이 끝난 직후 결과를 받기 전에 Ctrl+S·`저장` 단추·세 갈래 확인창의 `저장` 이 또 와도 둘째 저장을 시작하지 않고(저장 호출은 한 번뿐) 확인창도 다시 띄우지 않으며 '다른 일을 하는 중' 안내만 한다.
        첫 저장의 이어서 할 일은 그대로고, 결과가 들어오면 저장이 성공한 알림이 나오며 '글이 그 사이에 바뀌어서 저장하지 않았어요' 는 어디에도 없다. 검토 없는 글과 검토 받은 글(저장 확인창이 필요한 글) 둘 다 — 옛 막은 둘 다 둘째 저장을 시작하거나 둘째 확인창을 띄웠다."""
        for name, status, via in self.CASES:
            with self.subTest(case=name):
                controller, project_id, shell, log, after = self.first_save(status, via)
                dialogs, calls, epoch = len(log.dialogs), controller.provider.calls.count("edit_post"), controller.epoch
                self.assertEqual(calls, 1, "첫 저장은 서비스를 한 번 불렀다")
                log.notes.clear()
                self.assertIs(shell.post_edit_shortcut(), True, "Ctrl+S 는 처리했다고 답한다(키가 다른 곳으로 새지 않는다)")
                self.assertEqual(shell.post_edit_save(), "busy", "`저장` 단추 길(`post_edit_save` 를 바로 부름)도 같다")
                self.assertEqual(shell.post_edit_save(after=("close", None), by_choice=True), "busy", "세 갈래 확인창의 `저장` 길도 같다")
                self.assertEqual(controller.start_edit_save(controller.edit_title, controller.edit_body), ("busy", None), "컨트롤러도 스스로 막는다 — 셸의 막이 없어도 둘째 저장이 시작되지 않는다")
                self.assertEqual((log.notes, len(log.dialogs), shell.dialog.is_open, controller.edit_confirm), ([T["post_busy"]] * 3, dialogs, False, None), "안내만 하고 확인창도 확인 표시도 다시 서지 않는다")
                self.assertEqual((controller.provider.calls.count("edit_post"), controller.epoch), (calls, epoch), "둘째 저장이 시작되지 않았다 — 서비스 호출도 쓰기 세대 번호 올림도 없다")
                self.assertIs(shell._post_edit_after, after, "첫 저장의 이어서 할 일이 그대로다")
                apply_finished_save(controller, log)
                self.assertEqual((controller.edit_mode, controller.edit_message, controller.provider.calls.count("edit_post"), controller.provider.projects[project_id].revision), ("", "", 1, 2), "저장은 한 번이고 성공했다")
                self.assertEqual(controller.notice[0], "ok")
                self.assertNotIn(T["post_fail_edit_stale"], controller.notice[1] + controller.edit_message, "성공한 저장 뒤에 '글이 그 사이에 바뀌어서 저장하지 않았어요' 를 말하지 않는다")
                self.assertEqual((len(log.dialogs), shell.dialog.is_open), (dialogs, False), "남은 확인창이 없다")
                self.assertIs(shell._post_edit_after, after, "결과가 들어올 때까지도 그대로다(진짜 셸은 끝남에서 이 값을 꺼내 이어서 한다)")

    def test_the_save_is_unfinished_from_its_start_until_its_result_is_put_in_and_the_job_based_reader_lets_go_in_the_gap(self):
        """한 질문(`edit_save_unfinished`)의 모양 — 시작하기 전 거짓 · 도는 중 참 · **틈 참** · 결과를 받은 뒤 거짓. 일감 기준인 `pending_edit()` 는 틈에 거짓이다 — 그것을 읽는 나머지 여섯 곳(`edit_reset_text`·`edit_view`·`request_cancel_edit`·
        셸의 `_posts_opened`·창 닫기·`go`)은 이 틈에 함께 풀린다(알려진 한계 — 10-9, S3-2). 거절된 둘째 시작은 번호도 서비스 호출도 만들지 않는다."""
        controller, project_id = typed_editor()
        results, done = {}, threading.Event()
        callbacks = {"on_done": lambda result, _payload: (results.setdefault("ok", result), done.set()), "on_error": lambda failure, _payload: (results.setdefault("failed", failure), done.set())}
        release, started = hold_calls(controller.provider, "edit_post")
        self.addCleanup(controller.runner.cancel_all)
        self.addCleanup(release.set)
        self.assertEqual((controller.edit_save_unfinished(), controller.pending_edit()), (False, False), "시작하기 전")
        status, _job = controller.start_edit_save(controller.edit_title, controller.edit_body, **callbacks)
        self.assertEqual(status, "started")
        self.assertTrue(started.wait(10))
        self.assertEqual((controller.busy, controller.edit_save_unfinished(), controller.pending_edit()), (True, True, True), "도는 중")
        release.set()
        self.assertTrue(done.wait(10))
        self.assertEqual((controller.busy, controller.edit_save_unfinished(), controller.pending_edit()), (False, True, False), "틈 — 일감은 끝났고 결과는 아직이다: 둘째 저장 막은 닫혀 있고 일감 기준의 `pending_edit()` 는 거짓이다")
        epoch = controller.epoch
        self.assertEqual(controller.start_edit_save(controller.edit_title, controller.edit_body), ("busy", None))
        self.assertEqual((controller.epoch, controller.provider.calls.count("edit_post")), (epoch, 1), "거절된 시작은 아무것도 만들지 않는다")
        controller.apply_write_ok(results["ok"])
        self.assertEqual((controller.edit_save_unfinished(), controller.pending, controller.edit_mode), (False, None, ""), "결과를 받으면 닫힌다")

    ENDINGS = (("saved", lambda controller, results: controller.apply_write_ok(results["ok"])),
               ("failed", lambda controller, results: controller.apply_write_failed(posts.PostFailure(T["post_fail_other"], code="X", kind="other"))),
               ("cancelled", lambda controller, results: controller.apply_write_failed(None)),
               ("unexpected-in-the-write-slot", lambda controller, results: controller.apply_write_unexpected(RuntimeError("시험용 예외"))),
               ("unexpected-in-a-read-slot", lambda controller, results: controller.apply_unexpected(RuntimeError("시험용 예외"), "now")))

    def test_after_each_way_a_save_can_end_the_question_is_closed_and_a_new_save_starts(self):
        """`pending` 을 비우는 길 다섯(`apply_write_ok`·`apply_write_failed` — 취소는 셸이 `apply_write_failed(None)` 으로 끝낸다 ·`apply_write_unexpected`·읽기 슬롯의 `apply_unexpected`)이 모두 막을 닫는다: 그 길을 지난 뒤 새 저장이 시작된다.
        길 하나가 `pending` 을 비우지 않으면(변이) 그 뒤 저장이 영영 거절된다 — 이 시험이 길마다 따로 본다. 저장됨 뒤에는 고치기가 끝나므로 다시 고치기를 시작한 뒤의 새 저장을 본다."""
        for name, end in self.ENDINGS:
            with self.subTest(ending=name):
                controller, project_id = typed_editor()
                results, done = {}, threading.Event()
                callbacks = {"on_done": lambda result, _payload: (results.setdefault("ok", result), done.set()), "on_error": lambda failure, _payload: (results.setdefault("failed", failure), done.set())}
                release, started = hold_calls(controller.provider, "edit_post")
                self.addCleanup(controller.runner.cancel_all)
                self.addCleanup(release.set)
                status, job = controller.start_edit_save(controller.edit_title, controller.edit_body, **callbacks)
                self.assertEqual(status, "started")
                self.assertTrue(started.wait(10))
                release.set()
                self.assertTrue(done.wait(10))
                job.join(10)
                self.assertTrue(controller.edit_save_unfinished(), "끝나는 길을 지나기 전에는 닫혀 있다(틈)")
                end(controller, results)
                self.assertEqual((controller.pending, controller.edit_save_unfinished()), (None, False), f"{name}: 끝나는 길이 `pending` 을 비워 막이 열린다")
                if name == "saved":
                    self.assertEqual(begin_edit(controller)[0], "edit", "저장이 끝나면 고치기가 끝난다 — 다시 고치기를 시작한다")
                    controller.edit_text_changed("다시 고친 제목", LONG + "\n\n둘째로 고친 글")
                self.assertEqual(controller.edit_mode, "editing", name)
                status, second = controller.start_edit_save(controller.edit_title, controller.edit_body)
                self.assertEqual(status, "started", f"{name}: 새 저장이 시작된다")
                second.join(10)
                self.assertEqual(controller.provider.calls.count("edit_post"), 2, name)

    def test_a_pending_of_another_kind_never_blocks_the_save(self):
        """막이 보는 것은 **저장 자신의** `pending` 뿐이다 — 검토 같은 다른 글 쓰기의 `pending`(예: S2-5 의 틈에서 시작한 고치기가 있는 동안 아직 받지 못한 검토 결과)은 저장을 막지 않는다."""
        controller, project_id = typed_editor()
        for kind in ("review", "approve", "import", "revoke"):
            with self.subTest(pending=kind):
                controller.pending = {"kind": kind}
                self.assertFalse(controller.busy)
                self.assertFalse(controller.edit_save_unfinished(), "저장이 아닌 쓰기의 결과를 기다리는 것은 저장을 막지 않는다")
        controller.pending = None
        self.assertEqual(controller.start_edit_save(controller.edit_title, controller.edit_body)[0], "started")
        controller.runner.job(posts_view.WRITE_KEY).join(10)

    def test_a_read_slot_error_during_a_save_clears_pending_but_the_running_save_still_blocks_new_work_and_its_result_still_applies(self):
        """S2-4(알려진 한계 — 10-9)를 문서가 말하는 모양 그대로 못박는다 — 저장이 도는 중에 읽기 슬롯이 예상 못 한 오류를 내면(`apply_unexpected`) 컨트롤러의 `pending` 이 지워져 일감 기준의 `pending_edit()` 가 잠깐 거짓이 된다.
        저장 일감은 계속 돌아 `busy` 가 새 일(둘째 저장·검토)을 막고 결과가 들어오면 정상으로 적용된다. 이 한계를 없애려는 고침(`apply_unexpected` 가 도는 저장의 `pending` 을 지우지 않게)은 이 시험이 빨개져 문서를 함께 고치게 한다."""
        controller, project_id = typed_editor()
        results, done = {}, threading.Event()
        callbacks = {"on_done": lambda result, _payload: (results.setdefault("ok", result), done.set()), "on_error": lambda failure, _payload: (results.setdefault("failed", failure), done.set())}
        release, started = hold_calls(controller.provider, "edit_post")
        self.addCleanup(controller.runner.cancel_all)
        self.addCleanup(release.set)
        status, _job = controller.start_edit_save(controller.edit_title, controller.edit_body, **callbacks)
        self.assertEqual(status, "started")
        self.assertTrue(started.wait(10))
        self.assertTrue(controller.pending_edit(), "이 시험이 뜻을 가진다 — 저장이 도는 중이다")
        controller.apply_unexpected(RuntimeError("시험용 예외"), "now")
        self.assertEqual((controller.pending, controller.pending_edit()), (None, False), "한계 — `pending` 이 지워져 일감 기준의 질문이 잠깐 거짓이다")
        self.assertEqual((controller.busy, controller.edit_save_unfinished()), (True, True), "`busy` 가 새 일을 막는다 — 도는 저장은 그대로 닫혀 있다")
        self.assertEqual(controller.start_edit_save(controller.edit_title, controller.edit_body), ("busy", None))
        self.assertEqual(controller.start_review(posts.PAGES, dict(RAW))[0], "busy", "다른 새 쓰기도 막는다")
        release.set()
        self.assertTrue(done.wait(10))
        controller.apply_write_ok(results["ok"])
        self.assertEqual((controller.edit_mode, controller.provider.projects[project_id].revision, controller.provider.calls.count("edit_post")), ("", 2, 1), "저장 결과는 정상으로 적용된다")

    def test_a_review_that_ended_before_its_result_was_put_in_lets_the_edit_start_but_the_approval_stays_closed_and_a_save_drops_the_review(self):
        """S2-5(알려진 한계 — 10-9)를 문서가 말하는 모양 그대로 못박는다 — 검토 일감이 끝난 뒤 그 결과가 컨트롤러에 들어가기 전의 틈에 `글 고치기` 가 시작될 수 있다(`start_edit` 는 `busy` 만 보고 `busy` 는 일감이 끝나면 거짓이다).
        그 뒤 검토 결과가 들어와도 승인은 열리지 않고(승인 확인창을 보인 적이 없어 `start_approve` 는 `unconfirmed`) 저장하면 검토 결과와 승인 확인 표시가 풀린다 — 그래서 안전하다."""
        controller, project_id = make(LONG)
        open_post(controller, project_id)
        results, done = {}, threading.Event()
        release, started = hold_calls(controller.provider, "review_post")
        self.addCleanup(controller.runner.cancel_all)
        self.addCleanup(release.set)
        status, _job = controller.start_review(posts.PAGES, dict(RAW), on_done=lambda result, _payload: (results.setdefault("ok", result), done.set()), on_error=lambda failure, _payload: (results.setdefault("failed", failure), done.set()))
        self.assertEqual(status, "started")
        self.assertTrue(started.wait(10))
        release.set()
        self.assertTrue(done.wait(10))
        self.assertEqual((controller.busy, (controller.pending or {}).get("kind")), (False, "review"), "틈 — 검토 일감은 끝났고 결과는 아직이다")
        self.assertEqual(begin_edit(controller)[0], "edit", "`start_edit` 는 `busy` 만 본다 — 이 틈에 고치기가 시작된다(알려진 한계)")
        controller.apply_write_ok(results["ok"])
        self.assertIsNotNone(controller.review, "검토 결과는 들어온다")
        self.assertEqual(controller.edit_mode, "editing")
        self.assertEqual(controller.start_approve(), ("unconfirmed", None), "승인 확인창을 보인 적이 없어 승인은 시작하지 않는다")
        self.assertEqual(controller.provider.calls.count("approve_post"), 0)
        status, end, _todo = save(controller, "제목", LONG + "\n\n더 쓴 글")
        self.assertEqual((status, end), ("started", "ok"))
        self.assertEqual((controller.review, controller.approve_asked), (None, None), "저장이 검토 결과와 승인 확인 표시를 푼다")

    def test_a_save_whose_end_never_reaches_the_controller_keeps_refusing_saves_while_the_other_ways_out_stay_open(self):
        """남은 위험(알려진 한계 — 10-9): 저장 일감의 끝(성공·실패·취소·예상 못 한 오류)이 컨트롤러에 닿지 않으면 `pending` 이 저장 일로 남아 막이 저장을 계속 거절한다 — 사용자에게는 `저장`·Ctrl+S 가 '다른 일을 하는 중이에요' 안내만 하고 저장되지 않는 모습이다.
        셸은 늘 다리의 네 콜백을 넘기므로(소스 모양 시험이 본다) 정상 길로는 닿지 않는다 — 여기서는 콜백 없이 시작해 일부러 만든다. 막은 **저장 시작**만 닫는다: `취소`·세 갈래 확인창·메뉴는 그대로 열려 있다(일감 기준의 `pending_edit()` 는 거짓).
        벗어나는 길: 고치기를 그만둔 뒤 다른 글 쓰기 하나(검토 등)가 끝나면 `pending` 이 그 일로 바뀌어 풀리고, 앱을 다시 열어도 풀린다."""
        controller, project_id = typed_editor()
        release, started = hold_calls(controller.provider, "edit_post")
        self.addCleanup(controller.runner.cancel_all)
        self.addCleanup(release.set)
        status, job = controller.start_edit_save(controller.edit_title, controller.edit_body)
        self.assertEqual(status, "started")
        self.assertTrue(started.wait(10))
        release.set()
        job.join(10)
        self.assertEqual((controller.busy, controller.pending["kind"], controller.pending_edit()), (False, "edit", False), "끝은 아무 데도 닿지 않았다")
        for _ in range(2):
            self.assertEqual(controller.start_edit_save(controller.edit_title, controller.edit_body), ("busy", None), "저장은 계속 거절된다")
        self.assertEqual(controller.request_cancel_edit(), "ask", "나가는 길은 막지 않는다 — 고친 곳이 있어 세 갈래 확인창이 먼저다")
        self.assertIsNotNone(controller.edit_leave_dialog("cancel"))
        controller.edit_discard()
        self.assertEqual(controller.edit_mode, "")
        self.assertEqual(review_pages(controller)[:2], ("started", "ok"), "다른 글 쓰기는 시작하고 끝난다")
        self.assertIsNone(controller.pending)
        self.assertEqual(begin_edit(controller)[0], "edit")
        controller.edit_text_changed("다시 고친 제목", LONG + "\n\n둘째로 고친 글")
        controller.edit_save_dialog()
        self.assertEqual(controller.start_edit_save(controller.edit_title, controller.edit_body)[0], "started", "`pending` 이 풀려 저장이 다시 시작된다")
        controller.runner.job(posts_view.WRITE_KEY).join(10)

    def test_the_gap_question_is_asked_in_exactly_two_places_and_the_shell_always_gives_the_save_its_bridge_callbacks(self):
        """한 질문·흩지 않기 — `edit_save_unfinished()` 를 부르는 곳은 컨트롤러의 `start_edit_save` 와 셸의 `post_edit_save` 둘뿐이다(정의는 컨트롤러에 하나 — 둘째 저장을 막는 곳이 둘이다). 일감 기준의 `pending_edit()` 를 읽는 곳은 그대로 여섯이다(막 ① 이 거기서 옮겨 갔다).
        글 고치기 보완 호스트(`PostHost.locked` — AI-1c)는 저장 중에 고치는 칸에 AI 글을 쓰지 않으려고 같은 질문을 **읽기만** 한다 — `ui/` 에서 그 한 곳만 더 있고(저장을 막는 곳이 아니다) 아래에서 따로 못박는다(조건을 흩지 않는다: 호스트는 조건을 베끼지 않고 이 질문을 그대로 부른다).
        또 셸이 저장을 시작하는 곳(`_post_edit_start_save`)은 늘 다리의 콜백(`posts_write_bridge.callbacks()` — 성공·실패·취소·예상 못 한 오류의 끝을 컨트롤러로 보내는 길)을 넘긴다 — 안 넘기면 `pending` 이 멈춰 막이 저장을 계속 거절한다(위 시험)."""
        ui = ROOT / "src" / "chanceblog_desktop" / "ui"
        callers, readers, defined = [], [], []
        for path in sorted(ui.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for function in ast.walk(tree):
                if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if function.name == "edit_save_unfinished":
                    defined.append(path.name)
                for node in ast.walk(function):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("edit_save_unfinished", "pending_edit"):
                        (callers if node.func.attr == "edit_save_unfinished" else readers).append((path.name, function.name))
        self.assertEqual(defined, ["posts_view.py"], "정의는 컨트롤러에 하나")
        hosts = [caller for caller in callers if caller[0] == "assist_view.py"]
        callers = [caller for caller in callers if caller[0] != "assist_view.py"]
        self.assertEqual(sorted(set(callers)), [("post_flow.py", "post_edit_save"), ("posts_view.py", "start_edit_save")], "저장을 막으려 묻는 곳은 둘뿐이다")
        self.assertEqual(len(callers), 2, "한 곳에서 두 번 묻지도 않는다")
        self.assertEqual(hosts, [("assist_view.py", "locked")], "보완 호스트(`PostHost.locked`)만이 쓰기를 막으려 읽는다 — 정확히 한 번, 다른 곳은 더 없다")
        self.assertEqual(sorted(name for _file, name in set(readers)), sorted(["edit_reset_text", "edit_view", "request_cancel_edit", "_posts_opened", "posts_guard_quit", "go"]), "일감 기준의 `pending_edit()` 를 읽는 곳은 여섯이다")
        source = FLOW_SOURCE.read_text(encoding="utf-8")
        method = next(node for cls in ast.walk(ast.parse(source)) if isinstance(cls, ast.ClassDef) and cls.name == "PostFlowMixin" for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "_post_edit_start_save")
        starts = [ast.unparse(node) for node in ast.walk(method) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "start_edit_save"]
        self.assertEqual(starts, ["posts.start_edit_save(card.title_text(), card.body_text(), **self.posts_write_bridge.callbacks())"], "저장을 시작하는 곳은 하나고 다리의 콜백을 넘긴다")

    def test_edit_ask_is_written_in_the_ui_sources_but_read_nowhere(self):
        """S3-3(검증 S 의 변이 MN06: `edit_ask` 를 읽는 곳을 하나 더한다) — 문서(10-9)의 '`edit_ask` 는 `ui/` 소스에 적는 곳만 있고 읽는 곳이 없다' 가 거짓이 되면 이 시험이 빨개져 문서를 함께 고치게 한다. 읽는 것은 시험뿐이다."""
        loads, stores = [], 0
        for path in sorted((ROOT / "src" / "chanceblog_desktop" / "ui").rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Attribute) and node.attr == "edit_ask":
                    if isinstance(node.ctx, ast.Load):
                        loads.append(f"{path.name}:{node.lineno}")
                    else:
                        stores += 1
        self.assertEqual(loads, [], "`edit_ask` 를 읽는 곳이 생겼다 — 문서 10-9 의 한계 줄(읽는 곳이 없다)을 함께 고친다")
        self.assertGreaterEqual(stores, 6, "적는 곳은 있다(세 갈래 확인창을 보이는 중이라는 표시)")


class PostEditTextTest(unittest.TestCase):
    NEW = sorted(key for key in post_text.POST_T if key.startswith(("post_edit_", "post_fix_", "post_copy_new", "post_im_same_title", "post_fail_edit_", "post_platform_blogger")))

    def test_the_new_texts_are_merged_and_follow_the_wording_rules(self):
        self.assertGreaterEqual(len(self.NEW), 60)
        for key in self.NEW:
            value = post_text.POST_T[key]
            with self.subTest(key=key):
                self.assertIs(text.T[key], value)
                for word in text.FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
                self.assertNotRegex(value, r"Traceback|Exception|Error\b|테마|다크|Dark|어두운")
                for banned in (chr(0x7E), "://", "{{"):
                    self.assertNotIn(banned, value)

    def test_every_new_text_is_used_in_the_sources(self):
        ui = ROOT / "src" / "chanceblog_desktop" / "ui"
        used = "\n".join(path.read_text(encoding="utf-8") for path in ui.rglob("*.py") if path.name != "post_text.py")
        for key in self.NEW:
            if key.startswith(("post_platform_",)):
                continue
            with self.subTest(key=key):
                self.assertRegex(used, rf'["\']{key}["\']', f"죽은 글: {key}")

    def test_the_sentences_use_the_polite_endings_of_the_screen_and_not_the_plain_ones(self):
        for key in self.NEW:
            value = post_text.POST_T[key].strip()
            with self.subTest(key=key):
                for line in value.splitlines():
                    self.assertNotRegex(line.strip(), r"(한다|된다|이다|있다|없다|한다고)[.)]?$", f"{key}: 해요체가 아니라 '~다' 로 끝난다: {line}")

    def test_the_numbers_in_the_sentences_that_are_not_the_amount_line_are_not_rules(self):
        for key in ("post_edit_why_long", "post_edit_amount_long"):
            self.assertNotRegex(post_text.POST_T[key], r"\d{3,}", f"{key}: 한도 숫자는 문장에 적지 않고 공급자의 값을 끼워 넣는다")


if __name__ == "__main__":
    unittest.main()
