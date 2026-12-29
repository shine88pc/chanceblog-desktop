"""초안 → 글 검토 다리와 앱 안 연습용 글(BRIDGE, 결정 D-1070 이후)의 순수 부분 시험 — PySide6 없이 돈다(CI 와 같은 조건, 가짜 공급자 + 진짜 `JobRunner` 작업 스레드).

지키는 것:
  1) 규칙: 제목이 `[시험]` 으로 시작하는지·같은 제목+같은 본문인지(줄 끝·앞뒤 빈 줄·제목 공백은 같다고 보되 낱말이 다르면 다르다, 비어 있으면 같다고 보지 않는다).
  2) 연습용 글: 고정 본문이 서비스 관문 함수(`LEN_BODY`·`LANG`·`LEAK`·비밀 모양·`NAMED_SECRET`·`LOCAL_PATH`·글 점검·주장 검사)를 **직접 불러** 모두 지나고, 외부 링크·숫자 주장이 없다. 제목 번호는
     `[시험]` 글 수·제목의 가장 큰 번호·이 실행에서 만든 마지막 번호 가운데 가장 큰 것 + 1 이다. 한 번 누르면 글 하나이고(연타·결과를 받기 전 틈도 둘째 글이 없다) 만든 글의 상세가 곧바로 열린다. 목록을 읽기 전에는 단추뿐 아니라 규칙(`start_practice`)도 거절한다.
  3) 초안 → 글 검토 다리: 초안 행동 줄의 `글 검토로 보내기` 는 복사가 아니라 이동이라 `open` 앞의 3차 단추이고, 가져가는 글은 편집기의 글 그대로(저장 안 한 것 포함)다.
  4) 가져오기 대화가 다리에서 열렸을 때만 같은 제목+같은 본문 글을 찾아 새 글을 만들지 않고 확인 줄을 보인다 — **안내는 글 고치기(POSTEDIT)가 만든 `same_title_note` 그대로**이고 새 문구는 단추 글뿐이다.
     `그 글 열기` 는 이미 있는 글을, `그래도 새 글로 가져오기` 는 하나 더 만든다(막지 않는다). 붙여 넣기·복제는 예전 그대로다. **`그 글 열기` 는 상세를 열거나 열지 못한 까닭을 알린다 — 말없이 창만 닫지 않는다**:
     서비스가 알려 준 번호라 낡은·없는·오류인 목록에 그 글이 없어도 연다(`OpenThatPostTest`, 셸 쪽 약속은 `SourceRulesTest`).
  5) `[시험]` 제목의 글을 올리기 확인창(Pages)·저장 확인창(Blogger)에서 보면 맨 위에 경고 한 줄이 더해지고, 보통 글의 확인창은 한 글자도 안 바뀐다. 확인창을 보였다는 표식 규칙은 그대로다.
  6) 새 단추 글은 문구표의 다른 글과 겹치지 않는다.
"""
import ast
import re
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ui_blogger_core as bgc  # noqa: E402
import test_ui_drafts_core as dc  # noqa: E402
import test_ui_pages_core as pgc  # noqa: E402
import test_ui_posts_core as pc  # noqa: E402

from chanceblog_desktop.check import claims  # noqa: E402
from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.service import gate  # noqa: E402
from chanceblog_desktop.ui.core import post_fake, post_practice, post_rules as rules, posts, posts_view, text  # noqa: E402

UI_DIR = ROOT / "src" / "chanceblog_desktop" / "ui"
T = text.T
SAFE = lambda *a: None  # noqa: E731
NEVER = lambda: False  # noqa: E731
BODY = post_fake.sample_text()                                                  # 붙여 넣은 것처럼 보내는 시험용 본문(가짜 공급자의 예시 글)


def row(title, project_id="r1", error=""):
    return posts.PostRow(project_id, title, 1, "2026-11-02T00:00:00Z", (), error)


def reload_list(controller):
    controller.apply_loaded(controller.provider.load_posts(SAFE, NEVER))


def bridge_import(controller, title, body):
    """초안 화면에서 보낸 것처럼 가져오기 대화를 열고(`open_bridge`) 가져오기를 끝까지 돌린다 → `(시작 상태, 끝난 일, 셸이 할 일)`."""
    assert controller.open_bridge()
    return pc.drive(controller, lambda **cb: controller.start_import(title, body, **cb))


def open_that_post(controller):
    """셸의 `그 글 열기` 와 같은 순서 — 컨트롤러가 번호를 주며 대화를 닫으면 그 번호를 서비스가 알려 준 번호(`known`)로 읽는다 → `(번호, 결과)`: 결과는 `"ok"`(상세를 받았다) · 읽기가 실패했으면 `apply_detail_failed` 의 값(`"gone"`·`"error"` …) ·
    읽기를 시작하지 못했으면 그 상태(`"unknown"`·`"busy"`)."""
    project_id = controller.open_same_post()
    assert project_id is not None
    results = {}
    status, job = controller.start_open(project_id, known=True, on_done=lambda result, _payload: results.setdefault("ok", result), on_error=lambda failure, _payload: results.setdefault("failed", failure))
    if status != "started":
        return project_id, status
    job.join(10)
    if "ok" in results:
        controller.apply_detail(results["ok"])
        return project_id, "ok"
    return project_id, controller.apply_detail_failed(results["failed"])


class Recording(post_fake.FakePostsProvider):
    """가져오기 요청을 적어 두는 가짜 공급자 — 같은 글 검사를 켠 요청인지 본다."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.requests = []

    def import_post(self, request, progress, cancelled):
        self.requests.append(request)
        return super().import_post(request, progress, cancelled)


class RulesTest(unittest.TestCase):
    def test_a_try_title_starts_with_the_bracket_word_and_nothing_else_counts(self):
        for title in ("[시험] 연습용 글 1", "  [시험] 앞 공백", "[시험]", "[시험]글"):
            self.assertTrue(rules.is_try_title(title), title)
        for title in ("시험 글", "[시험글] x", "글 [시험]", "【시험】 글", "[시 험] x", "", None, 7):
            self.assertFalse(rules.is_try_title(title), title)

    def test_the_same_content_ignores_line_ends_edges_and_title_spacing_but_not_a_changed_word(self):
        body = "첫 문단이에요.\n\n둘째 문단이에요."
        self.assertTrue(rules.same_content("같은  제목", body, " 같은 제목 ", body.replace(chr(10), chr(13) + chr(10)) + chr(13) + chr(10)))
        self.assertTrue(rules.same_content("Same Title", body, "same title", chr(10) + body + chr(10) * 3), "제목은 대소문자·공백을 가리지 않고 본문은 앞뒤 빈 줄을 뗀다")
        self.assertFalse(rules.same_content("같은 제목", body, "같은 제목", body + " 더"))
        self.assertFalse(rules.same_content("같은 제목", body, "다른 제목", body))
        self.assertFalse(rules.same_content("같은 제목", body, "같은 제목", body.replace("둘째", "셋째")))

    def test_an_old_mac_line_end_alone_is_a_line_end_too(self):
        # 시험 틈 메움(독립 검증 Q 변이 Q03): `body_key` 가 CR 하나만 있는 줄 끝(옛 맥)을 맞추지 않게 바꿔도 위 시험은 빨개지지 않았다 — CRLF 만 보고 CR 하나는 안 봤다
        self.assertTrue(rules.same_content("제목", "첫 줄\r둘째 줄", "제목", "첫 줄\n둘째 줄"), "CR 하나만 줄 끝인 글도 같은 글이다")
        self.assertTrue(rules.same_content("제목", "첫 줄\r\n둘째 줄\r\n", "제목", "첫 줄\n둘째 줄"))

    def test_an_empty_title_or_body_is_never_the_same_so_two_blank_posts_do_not_match(self):
        for first, second in ((("", "본문"), ("", "본문")), (("제목", ""), ("제목", "")), (("  ", "본문"), ("", "본문")), (("제목", " \n "), ("제목", ""))):
            self.assertFalse(rules.same_content(first[0], first[1], second[0], second[1]), (first, second))
        for value in (None, 3, b"x"):
            self.assertFalse(rules.same_content(value, "본문", value, "본문"))

    def test_the_import_request_and_outcome_defaults_keep_every_old_path_the_same(self):
        request = posts.ImportRequest("markdown", "제목", "본문")
        self.assertIs(request.check_same, False, "예전 가져오기(붙여 넣기·파일·복제)는 같은 글 검사를 켜지 않는다")
        self.assertIsNone(posts.PostOutcome("imported").same)


class PracticeBodyTest(unittest.TestCase):
    """연습용 글은 '실제로 검토를 통과하는 글' 이어야 시험 길이 끝까지 간다 — 서비스 관문 함수를 직접 불러 못박는다(진짜 검토 길은 `test_ui_bridge_service`)."""

    body = post_practice.BODY

    def test_the_body_is_long_enough_for_pages_and_clean_under_the_service_gate_functions(self):
        title = post_practice.title_for(1)
        self.assertGreaterEqual(gate.readable_chars(self.body), gate.LENGTH_MIN["ko"], "Pages 한국어 최소 분량(한글 천 자)을 넘는다")
        self.assertEqual(gate.invisible_count(self.body), 0)
        self.assertEqual(gate.title_problems(title), [], "제목이 머리말 값 검사를 지난다")
        self.assertEqual(gate.raw_markdown_problems(self.body), [])
        self.assertFalse(gate.local_path_problem(self.body), "LOCAL_PATH")
        self.assertFalse(gate.named_secret_spans(self.body), "NAMED_SECRET")
        self.assertEqual(rules.secret_spots(title, self.body), (), "비밀 모양이 없다")
        self.assertFalse(rules.would_be_masked(self.body))
        for pattern in gate.LEAK_PATTERNS:
            self.assertIsNone(re.search(pattern, self.body, re.IGNORECASE | re.MULTILINE), f"LEAK: {pattern}")
        letters = re.findall(r"[A-Za-z가-힣]", re.sub(r"[#*>_`|~]", " ", self.body))
        hangul = [item for item in letters if "가" <= item <= "힣"]
        self.assertGreaterEqual(len(hangul) / len(letters), 0.5, "LANG: 한글 비율")

    def test_the_body_passes_the_health_and_claim_checks_and_has_no_link_or_number_to_check(self):
        title = post_practice.title_for(1)
        self.assertNotEqual(rules.health_of(title, self.body).stage, rules.HEALTH_STOP)
        self.assertFalse(claims.find_claims(self.body), "가격·날짜·통계·경험담·건강 단정 같은 확인이 필요한 주장이 없다")
        self.assertIsNone(re.search(r"https?://|www\.|\.com|\.kr", self.body), "외부 링크가 없다")
        self.assertIsNone(re.search(r"[0-9]", self.body), "숫자 주장이 없다")

    def test_the_practice_hint_stops_at_approval_because_the_shipped_build_never_reaches_the_upload_confirm(self):
        # R-3(독립 검증 Q, 총괄): 출하판(올리기 스위치가 꺼진 판)에서는 승인해도 이 앱이 글을 올리지 않고 올리기 확인창에도 닿지 못한다 — 안내가 '올리기 확인까지' 를 약속하면 거짓이다
        hint = T["post_practice_hint"]
        self.assertEqual(hint, "처음이라면 연습용 글로 검토부터 승인까지 먼저 따라 해 볼 수 있어요.")
        for promise in ("올리기 확인", "올릴 수 있", "올라가"):
            self.assertNotIn(promise, hint, f"올리는 기능을 켜지 않은 판에서도 참이어야 한다: {promise}")
        self.assertIn("승인까지", hint)

    def test_every_upload_sentence_of_the_body_is_conditional_on_the_upload_being_turned_on_and_agrees_with_the_shipped_screens(self):
        # R-3(독립 검증 Q, 총괄): 출하판에서는 승인 뒤에도 '올릴 수 있어요·확인 창이 한 번 더' 가 일어나지 않는다 — 본문이 조건 없이 그렇게 적으면 거짓이다. 올리기가 있다고 말하는 문장은 같은 문단에서 '켜진 판' 조건을 먼저 달고 있어야 한다
        promises = ("올릴 수 있", "확인 창이 한 번 더", "올라가요", "올리는 것도")
        blocks = self.body.split("\n\n")
        sections = dict(zip(blocks[0::2], blocks[1::2]))
        self.assertEqual(len(sections), 8, "소제목 여덟")
        for heading, paragraph in sections.items():
            conditioned = False                                                   # 이 문단이 '켜진 판' 조건을 이미 말했는가
            for sentence in re.split(r"(?<=[.])\s+", paragraph):
                conditioned = conditioned or "켜진 판" in sentence
                if any(promise in sentence for promise in promises):
                    self.assertTrue(conditioned, f"{heading}: 올리기가 있다고 말하는 문장에 '켜진 판' 조건이 없다 — {sentence}")
        upload = sections["## 올리기 전에 한 번 더"]
        self.assertTrue(upload.startswith("올리기는 올리는 기능이 켜진 판에서만 할 수 있어요."), "올리기 문단은 조건으로 시작한다")
        closed = "올리는 기능이 꺼진 판에서는 승인까지가 연습의 끝이고, 이 앱은 글을 어디에도 올리지 않아요."
        self.assertIn(closed, upload, "출하판(올리는 기능이 꺼진 판)에서 일어나는 일도 사실대로 적는다")
        self.assertIn("이 앱은 글을 어디에도 올리지 않아요", T["post_done_approved"], "화면 글(승인 뒤 알림)과 같은 말이다")
        self.assertIn("올리는 기능이 꺼져 있어요", T["post_confirm_body"], "화면 글(승인 확인창)과 같은 말이다")

    def test_the_title_is_the_try_head_plus_a_number_and_the_head_is_the_one_the_dialogs_look_for(self):
        self.assertEqual(post_practice.title_for(1), "[시험] 연습용 글 1")
        self.assertEqual(post_practice.title_for("12"), "[시험] 연습용 글 12")
        self.assertTrue(post_practice.title_for(3).startswith(rules.TRY_PREFIX))
        self.assertTrue(rules.is_try_title(post_practice.title_for(3)))

    def test_the_number_is_the_biggest_of_the_count_the_highest_title_number_and_the_last_made_plus_one(self):
        number = post_practice.next_number
        self.assertEqual(number([]), 1)
        self.assertEqual(number([row("보통 글")]), 1, "[시험] 이 아닌 글은 세지 않는다")
        self.assertEqual(number([row("[시험] 연습용 글 1", "a")]), 2)
        self.assertEqual(number([row("[시험] 연습용 글 1", "a"), row("[시험] 연습용 글 2", "b")]), 3)
        self.assertEqual(number([row("[시험] 연습용 글 7", "a")]), 8, "제목 번호가 개수보다 크면 그 다음 번호 — 같은 제목이 둘 생기지 않는다")
        self.assertEqual(number([row("[시험] 직접 만든 글", "a"), row("[시험] 연습용 글 1", "b")]), 3, "고쳐서 제목이 바뀐 글도 `[시험]` 이면 개수에는 든다")
        self.assertEqual(number([row("[시험] 연습용 글 1", "a")], seen=4), 5, "방금 만든 글이 목록에 아직 안 보이는 틈에는 이 실행에서 만든 마지막 번호가 기준이다")
        self.assertEqual(number([row("[시험] 연습용 글 1", "a", error="STORE_CORRUPT")]), 1, "읽을 수 없는 줄은 건너뛴다")
        self.assertEqual(number([row("  [시험]   연습용   글   9", "a")]), 10, "공백이 달라도 같은 제목 모양이다")


class PracticeFlowTest(unittest.TestCase):
    def test_one_press_makes_one_numbered_post_through_the_import_path_and_opens_its_detail(self):
        provider = Recording("normal")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        before = len(provider.projects)
        status, ended, todo = pc.drive(controller, controller.start_practice)
        self.assertEqual((status, ended, todo), ("started", "ok", {"reload_list": True}))
        self.assertEqual(len(provider.projects), before + 1, "한 번 누르면 글 하나")
        self.assertEqual([(request.kind, request.title, request.body, request.check_same) for request in provider.requests], [("markdown", "[시험] 연습용 글 1", post_practice.BODY, False)], "실제 가져오기(import_post)를 한 번 부른다")
        self.assertEqual((controller.open_id, controller.detail.title, controller.detail_state), (controller.detail.project_id, "[시험] 연습용 글 1", "normal"), "만든 글의 상세가 곧바로 열린다")
        self.assertEqual(controller.notice, ("ok", T["post_practice_done"].format(title="[시험] 연습용 글 1")))
        self.assertFalse(controller.import_open, "가져오기 대화는 열리지 않는다")

    def test_each_press_makes_the_next_number_even_before_the_list_is_read_again(self):
        provider = Recording("empty")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        titles = []
        for round_ in range(3):
            self.assertEqual(pc.drive(controller, controller.start_practice)[:2], ("started", "ok"))
            titles.append(controller.detail.title)
            if round_ == 0:
                reload_list(controller)                                          # 첫 글은 목록이 새로 읽힌 뒤, 나머지는 목록이 낡은 채로 — 둘 다 번호가 이어진다
        self.assertEqual(titles, ["[시험] 연습용 글 1", "[시험] 연습용 글 2", "[시험] 연습용 글 3"])
        self.assertEqual(len({project.title for project in provider.projects.values()}), 3, "같은 제목이 둘 생기지 않는다")

    def test_a_fast_second_press_and_a_press_before_the_result_is_taken_make_no_second_post(self):
        provider = Recording("empty", delay=0.4)
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        results = {}
        callbacks = {"on_done": lambda result, _payload: results.setdefault("ok", result), "on_error": lambda failure, _payload: results.setdefault("failed", failure)}
        status, job = controller.start_practice(**callbacks)
        self.assertEqual(status, "started")
        for _ in range(5):
            self.assertEqual(controller.start_practice(**callbacks), ("busy", None), "연타 — 둘째 누름부터는 일을 시작하지 않는다")
        job.join(10)
        self.assertFalse(controller.busy, "작업은 끝났다 — 그러나 결과를 아직 받지 않았다")
        self.assertEqual(controller.start_practice(**callbacks), ("busy", None), "결과를 받기 전 틈에도 번호를 새로 정하지 않는다(같은 번호가 또 나가지 않게)")
        self.assertFalse(controller.view()["practice"]["enabled"], "그 틈에는 단추도 꺼져 있다")
        controller.apply_write_ok(results["ok"])
        self.assertEqual(len(provider.projects), 1)
        self.assertEqual([request.title for request in provider.requests], ["[시험] 연습용 글 1"])
        self.assertEqual(controller.start_practice(**callbacks)[0], "started", "결과를 받은 뒤에는 다음 번호가 시작된다")

    def test_the_press_is_refused_while_another_write_runs_the_import_dialog_is_open_or_a_post_is_being_edited_and_the_list_is_not_read_yet(self):
        provider = Recording("normal")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        self.assertFalse(controller.view()["practice"]["enabled"], "목록을 읽기 전에는 번호를 셀 수 없다")
        reload_list(controller)
        self.assertTrue(controller.view()["practice"]["enabled"])
        self.assertTrue(controller.open_import())
        self.assertFalse(controller.view()["practice"]["enabled"])
        self.assertEqual(controller.start_practice(), ("busy", None))
        controller.close_import()
        controller.edit_mode = "reading"
        self.assertEqual(controller.start_practice(), ("editing", None), "글을 고치는 동안에는 다른 쓰기를 시작하지 않는다")
        self.assertFalse(controller.view()["practice"]["enabled"])
        self.assertEqual(provider.requests, [])
        controller.edit_mode = ""
        controller.state = "error"
        self.assertFalse(controller.view()["practice"]["enabled"])

    def test_a_press_before_the_list_is_read_is_refused_by_the_rule_too_and_picks_no_number(self):
        # R1 와 함께 한 고침(독립 검증 S 의 N9): 단추는 목록을 읽기 전에 꺼져 있지만(위 시험) 규칙(`start_practice`)은 거절하지 않아, 목록 없이 부르면 이미 있는 `[시험] 연습용 글 N` 과 같은 제목이 또 나갈 수 있었다
        provider = Recording("normal")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        self.assertIsNone(controller.data)
        self.assertEqual(controller.start_practice(), ("busy", None), "목록을 읽기 전에는 번호를 셀 수 없다 — 단추처럼 규칙도 거절한다")
        self.assertEqual((provider.requests, controller.practice_seen, controller.pending), ([], 0, None), "일도 번호도 시작하지 않았다")
        reload_list(controller)
        self.assertEqual(pc.drive(controller, controller.start_practice)[:2], ("started", "ok"), "목록을 읽은 뒤에는 시작한다")

    def test_the_practice_button_is_off_while_the_list_is_loading_even_with_an_older_list_in_hand(self):
        # 시험 틈 메움(독립 검증 Q 변이 Q05): 위 시험은 목록을 못 읽은 `error` 만 보고 오류 뒤 다시 읽는 중(`loading`)은 안 봤다 — 11-1 은 '읽는 중에는 꺼짐' 이다
        provider = Recording("normal")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        self.assertTrue(controller.view()["practice"]["enabled"], "목록을 읽은 뒤에는 켜진다")
        controller.state = "loading"                                            # 낡은 목록이 손에 있는 채로 다시 읽는 중
        self.assertFalse(controller.view()["practice"]["enabled"], "읽는 중에는 꺼진다")

    def test_a_refused_practice_post_is_a_notice_and_the_next_press_can_try_again_with_the_same_number(self):
        provider = Recording("empty", fail={"import_post": posts.PostFailure(T["post_fail_other"], code="X", kind="other")})
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        status, ended, todo = pc.drive(controller, controller.start_practice)
        self.assertEqual((status, ended, todo), ("started", "failed", {}))
        self.assertEqual(controller.notice, ("error", T["post_fail_other"]))
        self.assertEqual((controller.practice_seen, controller.open_id), (0, None))
        provider.fail.clear()
        self.assertEqual(pc.drive(controller, controller.start_practice)[:2], ("started", "ok"))
        self.assertEqual(controller.detail.title, "[시험] 연습용 글 1", "만들지 못한 번호는 쓰지 않은 것이다")

    def test_the_view_has_the_practice_button_with_the_words_the_tip_and_the_hint(self):
        controller = pc.make("empty")
        view = controller.view()["practice"]
        self.assertEqual((view["text"], view["a11y"], view["tip"], view["hint"], view["enabled"]), (T["post_practice"], T["post_practice_a11y"], T["post_practice_tip"], T["post_practice_hint"], True))
        self.assertIn("[시험]", T["post_practice_tip"])
        self.assertIn("이 PC", T["post_practice_tip"])


class BridgeImportTest(unittest.TestCase):
    def test_the_bridge_dialog_has_the_note_and_the_mark_and_the_old_dialogs_have_neither(self):
        controller = pc.make()
        self.assertTrue(controller.open_import())
        self.assertEqual((controller.import_origin, controller.import_note), ("", ""))
        controller.close_import()
        self.assertTrue(controller.open_bridge())
        self.assertEqual((controller.import_origin, controller.import_note, controller.import_open), ("bridge", T["post_bridge_note"], True))
        view = controller.import_view(3, 30, "제목")
        self.assertEqual((view["note"], view["same"]), (T["post_bridge_note"], None))
        self.assertFalse(controller.open_bridge(), "이미 열려 있으면 또 열지 않는다")
        controller.close_import()
        self.assertEqual((controller.import_origin, controller.import_note, controller.import_open), ("", "", False))
        self.assertTrue(controller.open_copy())
        self.assertEqual((controller.import_origin, controller.import_note), ("", T["post_copy_new_note"]), "복제해서 새 글로 가져오기는 다리가 아니다")

    def test_a_busy_write_refuses_the_bridge_dialog_and_leaves_nothing_open(self):
        provider = Recording("normal", delay=0.3)
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        status, job = controller.start_practice(on_done=lambda *a: None, on_error=lambda *a: None)
        self.assertEqual(status, "started")
        self.assertFalse(controller.open_bridge())
        self.assertEqual((controller.import_open, controller.import_origin), (False, ""))
        job.join(10)

    def test_only_the_bridge_dialog_asks_for_the_same_content_check(self):
        provider = Recording("empty")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        controller.open_import()
        pc.drive(controller, lambda **cb: controller.start_import("붙여 넣은 글", BODY, **cb))
        bridge_import(controller, "다리에서 온 글", BODY)
        self.assertEqual([(request.title, request.check_same) for request in provider.requests], [("붙여 넣은 글", False), ("다리에서 온 글", True)])

    def test_a_new_post_from_the_bridge_ends_in_the_new_posts_detail_opened_explicitly(self):
        provider = Recording("empty")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        status, ended, todo = bridge_import(controller, "초안에서 온 글", BODY)
        self.assertEqual((status, ended, todo), ("started", "ok", {"reload_list": True}))
        self.assertEqual(len(provider.projects), 1)
        created = next(iter(provider.projects))
        self.assertEqual((controller.open_id, controller.detail_state, controller.detail.title, controller.import_open, controller.import_origin), (created, "normal", "초안에서 온 글", False, ""))
        self.assertEqual(controller.notice, ("ok", T["post_im_done"].format(title="초안에서 온 글")))

    def test_a_bridged_draft_carries_its_trailing_reference_urls_as_the_post_sources(self):
        provider = Recording("empty")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        body = BODY + "\n\n참고한 자료\n\nhttps://example.com/one\n\nhttps://example.com/two"
        bridge_import(controller, "참고 글이 있는 초안", body)
        created = provider.projects[controller.open_id]
        self.assertEqual(created.references, ("https://example.com/one", "https://example.com/two"), "초안 화면에서 보낸 글의 본문 끝 `참고한 자료` 주소가 글의 출처로 등록된다")
        self.assertEqual(controller.detail.preview.refs, 2, "③ 미리보기 `출처 N개` 가 그 주소 수를 센다")
        self.assertIn("출처 2개", controller.view()["detail"]["preview"]["info"])

    def test_a_pasted_or_html_import_keeps_its_sources_empty_as_before(self):
        provider = Recording("empty")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)
        controller.open_import()
        pc.drive(controller, lambda **cb: controller.start_import("붙여 넣은 글", BODY + "\n\n참고한 자료\n\nhttps://example.com/one", **cb))
        created = provider.projects[controller.open_id]
        self.assertEqual(created.references, ())
        self.assertEqual(controller.detail.preview.refs, 0)


class SameContentTest(unittest.TestCase):
    def setup_existing(self, title="같은 제목"):
        provider = Recording("empty")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        existing = provider.add_post(title, BODY)
        reload_list(controller)
        return provider, controller, existing

    def test_the_same_title_and_body_from_the_bridge_makes_no_new_post_and_asks_with_the_posts_own_same_title_note(self):
        provider, controller, existing = self.setup_existing()
        status, ended, todo = bridge_import(controller, "같은 제목", BODY.replace(chr(10), chr(13) + chr(10)) + chr(13) + chr(10))
        self.assertEqual((status, ended, todo), ("started", "ok", {}))
        self.assertEqual(len(provider.projects), 1, "새 글을 만들지 않았다")
        self.assertEqual((controller.import_open, controller.import_same.project_id, controller.import_dirty), (True, existing, False), "대화는 열려 있고 같은 글의 줄을 쥔다")
        view = controller.import_view(5, 200, "같은 제목")
        expected = rules.same_title_note("같은 제목", controller.data.rows)
        self.assertEqual(view["same"]["note"], expected, "안내는 글 고치기가 만든 같은 제목 안내(`same_title_note`) 그대로다")
        self.assertIn(T["post_im_same_title_one"].format(status=rules.shown(rules.row_status_text(controller.data.rows[0]))), view["same"]["note"])
        self.assertEqual(view["same_title"], "", "같은 안내가 두 줄로 겹치지 않는다")
        self.assertEqual([(view["same"][key]["text"], view["same"][key]["a11y"]) for key in ("open", "again")],
                         [(T["post_im_same_open"], T["post_im_same_open_a11y"]), (T["post_im_same_again"], T["post_im_same_again_a11y"])])
        self.assertFalse(view["start"]["enabled"], "확인 줄이 떠 있는 동안 `가져오기` 는 꺼진다 — 한 번 더 확인 없이는 새 글이 없다")

    def test_the_note_is_still_there_when_the_list_on_screen_is_older_than_the_found_post(self):
        provider = Recording("empty")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        reload_list(controller)                                                 # 목록을 읽은 뒤에 같은 글이 생겼다(다른 곳에서 가져왔다)
        provider.add_post("같은 제목", BODY)
        bridge_import(controller, "같은 제목", BODY)
        self.assertEqual(len(provider.projects), 1)
        view = controller.import_view(5, 200, "같은 제목")
        self.assertEqual(rules.same_title_note("같은 제목", controller.data.rows), "", "목록에는 아직 없다")
        self.assertNotEqual(view["same"]["note"], "", "찾은 글을 더해 안내가 비지 않는다")

    def test_open_that_post_closes_the_dialog_and_gives_its_number_and_creates_nothing(self):
        provider, controller, existing = self.setup_existing()
        bridge_import(controller, "같은 제목", BODY)
        self.assertEqual(controller.open_same_post(), existing)
        self.assertEqual((controller.import_open, controller.import_same, controller.import_origin), (False, None, ""))
        self.assertEqual(len(provider.projects), 1)
        self.assertIsNone(controller.open_same_post(), "확인 줄이 없으면 아무것도 하지 않는다")

    def test_importing_again_on_purpose_makes_one_more_post_and_is_never_blocked(self):
        provider, controller, existing = self.setup_existing()
        bridge_import(controller, "같은 제목", BODY)
        self.assertTrue(controller.again_import())
        self.assertIsNone(controller.import_same)
        self.assertTrue(controller.import_view(5, 200, "같은 제목")["start"]["enabled"])
        status, ended, todo = pc.drive(controller, lambda **cb: controller.start_import("같은 제목", BODY, **cb))
        self.assertEqual((status, ended), ("started", "ok"))
        self.assertEqual(len(provider.projects), 2, "일부러 하나 더 — 막지 않는다")
        self.assertEqual([request.check_same for request in provider.requests][-1], False, "이번 가져오기는 같은 글 검사를 건너뛴다")
        self.assertNotEqual(controller.open_id, existing)
        self.assertFalse(controller.again_import(), "확인 줄이 없으면 아무것도 하지 않는다")

    def test_editing_the_text_withdraws_the_prompt_and_the_changed_text_is_compared_again(self):
        provider, controller, existing = self.setup_existing()
        bridge_import(controller, "같은 제목", BODY)
        self.assertIsNotNone(controller.import_same)
        controller.import_edited(True)
        self.assertEqual((controller.import_same, controller.import_again), (None, False))
        self.assertTrue(controller.import_view(5, 200, "같은 제목")["start"]["enabled"])
        status, ended, todo = pc.drive(controller, lambda **cb: controller.start_import("같은 제목", BODY, **cb))
        self.assertEqual((ended, len(provider.projects)), ("ok", 1), "고친 글도 다시 견주므로 같은 글이면 또 알린다")
        self.assertIsNotNone(controller.import_same)

    def test_the_again_choice_is_withdrawn_when_the_text_is_edited_after_a_refused_import(self):
        # 시험 틈 메움(독립 검증 Q 변이 Q06): 위 시험은 `그래도 새 글로` 를 고르지 않은 채 고쳐서, 고쳐도 선택이 안 풀리는 틀린 코드(`import_edited` 가 `import_again` 을 안 거둠)도 통과했다
        provider, controller, existing = self.setup_existing()
        bridge_import(controller, "같은 제목", BODY)
        self.assertTrue(controller.again_import(), "`그래도 새 글로 가져오기` 를 골랐다")
        status, ended, todo = pc.drive(controller, lambda **cb: controller.start_import("같은 제목", pc.KEY + " " + BODY, **cb))
        self.assertEqual((ended, controller.import_open), ("failed", True), "서비스가 거절해 대화는 열려 있고 선택은 남아 있다")
        controller.import_edited(True)                                          # 글을 고쳤다
        self.assertFalse(controller.import_again, "고치면 `그래도 새 글로` 선택은 거둔다")
        pc.drive(controller, lambda **cb: controller.start_import("같은 제목", BODY, **cb))
        self.assertEqual(len(provider.projects), 1, "고친 글은 다시 견주므로 같은 글이면 새 글을 만들지 않는다")
        self.assertIsNotNone(controller.import_same)

    def test_a_different_body_or_a_different_title_is_a_new_post_without_any_question(self):
        provider, controller, existing = self.setup_existing()
        self.assertEqual(bridge_import(controller, "같은 제목", BODY + "\n\n덧붙인 문단이에요.")[1], "ok")
        self.assertEqual((len(provider.projects), controller.import_same), (2, None), "본문이 다르면 새 글이다")
        reload_list(controller)
        self.assertEqual(bridge_import(controller, "다른 제목", BODY)[1], "ok")
        self.assertEqual(len(provider.projects), 3, "제목이 다르면 새 글이다")

    def test_pasted_and_copied_imports_keep_the_old_behaviour_even_for_the_same_text(self):
        provider, controller, existing = self.setup_existing()
        controller.open_import()
        self.assertEqual(pc.drive(controller, lambda **cb: controller.start_import("같은 제목", BODY, **cb))[:2], ("started", "ok"))
        self.assertEqual(len(provider.projects), 2, "붙여 넣기는 같은 글이어도 새 글을 만들고 알림만 보인다(예전 그대로)")
        reload_list(controller)
        self.assertTrue(controller.open_copy())
        self.assertEqual(pc.drive(controller, lambda **cb: controller.start_import("같은 제목", BODY, **cb))[:2], ("started", "ok"))
        self.assertEqual(len(provider.projects), 3)

    def test_the_html_kind_and_a_refused_text_do_not_use_the_check(self):
        provider, controller, existing = self.setup_existing()
        controller.open_bridge()
        controller.set_import_kind("html")
        self.assertEqual(pc.drive(controller, lambda **cb: controller.start_import("같은 제목", "<p>" + BODY + "</p>", **cb))[:2], ("started", "ok"))
        self.assertEqual(len(provider.projects), 2)
        reload_list(controller)
        controller.open_bridge()
        status, ended, todo = pc.drive(controller, lambda **cb: controller.start_import("같은 제목", pc.KEY + " " + BODY, **cb))
        self.assertEqual((ended, controller.import_message != ""), ("failed", True), "거절 문장은 대화 안에 그대로 보인다")
        self.assertEqual(len(provider.projects), 2)

    def test_the_prompt_hides_while_the_discard_question_is_open_and_comes_back_after_keep_writing(self):
        provider, controller, existing = self.setup_existing()
        bridge_import(controller, "같은 제목", BODY)
        controller.import_dirty = True
        self.assertEqual(controller.request_close_import(), "ask")
        self.assertIsNone(controller.import_view(5, 200, "같은 제목")["same"], "확인 줄이 둘 겹치지 않는다")
        controller.keep_import()
        self.assertIsNotNone(controller.import_view(5, 200, "같은 제목")["same"])


class OpenThatPostTest(unittest.TestCase):
    """`그 글 열기`(BRIDGE 고침 R1, 독립 검증 S 의 권고) — 불변식: **상세를 열거나, 열지 못한 까닭을 알림으로 말한다. 말없이 창만 닫지 않는다.**
    확인 줄의 글 번호는 서비스가 방금 알려 준 것이라 화면의 목록이 낡았거나(그 글을 읽은 뒤에 생겼다) 아예 없어도(목록 읽기가 실패했다) 그 번호로 읽는다 — 줄을 눌러 여는 길은 그대로 목록에 있는 글만 연다."""

    def waiting(self, how):
        """같은 글 확인 줄이 떠 있고 화면의 목록에는 그 글이 없는 세 모습 → `(공급자, 컨트롤러, 이미 있는 글 번호)`: `old` 목록을 읽은 뒤에 그 글이 생겼다 · `none` 목록을 한 번도 읽지 못했다 · `error` 목록 읽기가 실패해 오류 상태다."""
        provider = Recording("empty")
        controller = posts_view.PostsController(provider, pc.jobs.JobRunner())
        if how == "old":
            reload_list(controller)
        existing = provider.add_post("같은 제목", BODY)
        if how == "error":
            controller.apply_load_failed(posts.PostFailure(T["post_error_desc"], code="SAMPLE_POSTS_UNREADABLE", kind="corrupt"))
        self.assertEqual(bridge_import(controller, "같은 제목", BODY)[:2], ("started", "ok"))
        self.assertEqual((len(provider.projects), controller.import_same.project_id, controller.import_open), (1, existing, True), "새 글을 만들지 않았고 확인 줄이 떠 있다")
        self.assertIsNone(controller.row(existing), "화면의 목록에는 그 글이 없다")
        return provider, controller, existing

    def assert_opened(self, controller, existing):
        self.assertEqual((controller.open_id, controller.detail_state, controller.detail.project_id, controller.detail.title, controller.view()["mode"]), (existing, "normal", existing, "같은 제목", "detail"), "그 글의 상세가 열렸다")
        self.assertEqual((controller.import_open, controller.import_same, controller.import_origin), (False, None, ""), "가져오기 대화는 닫혔다")

    def test_open_that_post_reads_it_by_its_number_when_the_list_on_screen_is_older_than_the_post(self):
        provider, controller, existing = self.waiting("old")
        self.assertEqual(controller.start_open(existing), ("unknown", None), "줄을 눌러 여는 길은 그대로 목록에 있는 글만 연다 — 번호를 안다는 표시(`known`)가 있어야 목록 밖의 글을 읽는다")
        self.assertEqual(open_that_post(controller), (existing, "ok"))
        self.assert_opened(controller, existing)
        self.assertEqual(len(provider.projects), 1, "새 글은 만들지 않는다")

    def test_open_that_post_also_works_when_the_list_was_never_read(self):
        provider, controller, existing = self.waiting("none")
        self.assertIsNone(controller.data)
        self.assertEqual(open_that_post(controller), (existing, "ok"))
        self.assert_opened(controller, existing)

    def test_open_that_post_also_works_when_the_list_read_failed_and_the_list_still_says_so_after_going_back(self):
        provider, controller, existing = self.waiting("error")
        self.assertEqual((controller.state, controller.data), ("error", None))
        self.assertEqual(open_that_post(controller), (existing, "ok"))
        self.assert_opened(controller, existing)
        self.assertEqual(controller.view()["state"], "error", "상세가 열려도 목록을 못 읽은 사실은 지워지지 않는다")
        self.assertEqual(controller.close_post(), existing)
        back = controller.view()
        self.assertEqual((back["mode"], back["state"], back["error"]["title"], back["error"]["button"]), ("list", "error", T["post_error_title"], T["post_retry"]), "목록으로 돌아가면 다시 시도를 안내하는 오류 카드다")

    def test_a_post_that_vanished_before_the_read_is_said_with_the_gone_notice_and_the_list_comes_back(self):
        provider, controller, existing = self.waiting("old")
        del provider.projects[existing]                                         # 확인 줄이 뜬 사이 그 글이 사라졌다
        self.assertEqual(open_that_post(controller), (existing, "gone"))
        self.assertEqual((controller.open_id, controller.detail, controller.notice, controller.view()["mode"]), (None, None, ("warning", T["post_detail_gone"]), "list"))
        self.assertEqual(controller.view()["notice"], {"level": "warning", "text": T["post_detail_gone"]}, "알림은 화면에 보인다")

    def test_a_failed_read_of_that_post_shows_the_detail_error_card_with_its_reason_and_the_way_back(self):
        provider, controller, existing = self.waiting("none")
        provider.fail["load_post"] = posts.PostFailure(T["post_fail_other"], code="X", kind="other")
        self.assertEqual(open_that_post(controller), (existing, "error"))
        view = controller.view()
        card = view["detail"]
        self.assertEqual((view["mode"], card["state"], card["error"]["title"], card["error"]["desc"], card["error"]["button"], card["back"]["text"]),
                         ("detail", "error", T["post_detail_error_title"], T["post_fail_other"], T["post_retry"], T["post_back"]), "열지 못한 까닭이 카드에 보이고 다시 시도·목록으로 가는 길이 있다")


class DraftBridgeTest(unittest.TestCase):
    def test_the_bridge_button_is_the_primary_action_in_step_two_and_is_not_a_copy_button(self):
        controller = dc.made(dc.GENERIC)
        buttons = controller.view()["normal"]["actions"]["buttons"]
        self.assertEqual([item["key"] for item in buttons], ["bridge", "all", "title", "body"])        # 의도적 갱신(단일 스텝 글쓰기): `검토로 보내기` 가 ② 초안 작성의 주요 단추, `네이버 글쓰기 열기` 는 ④ 발행 단계로
        bridge = buttons[0]
        self.assertEqual((bridge["text"], bridge["a11y"], bridge["kind"], bridge["enabled"], bridge["copied"], bridge["tip"]), (T["drf_bridge"], T["drf_bridge_a11y"], "primary", True, False, T["drf_bridge_tip"]))
        self.assertEqual([item["kind"] for item in buttons].count("primary"), 1, "주요 단추는 여전히 하나")
        self.assertNotIn("url", bridge, "주소를 여는 단추가 아니다")

    def test_the_text_sent_is_the_editors_text_as_it_is_now_including_unsaved_edits_and_nothing_is_saved(self):
        controller = dc.made(dc.GENERIC)
        controller.set_title("고친 제목이에요")
        controller.set_body(controller.body + "\n\n더 쓴 문단이에요.")
        self.assertTrue(controller.has_unsaved())
        sent = controller.bridge_text()
        self.assertEqual(sent, ("고친 제목이에요", controller.body))
        self.assertIn("더 쓴 문단이에요.", sent[1])
        self.assertTrue(controller.has_unsaved(), "보내기만으로 저장한 것이 아니다 — 떠날 때 묻는 규칙은 그대로다")
        self.assertEqual((controller.title, controller.body), sent, "컨트롤러는 아무것도 바꾸지 않는다")

    def test_without_a_draft_or_while_making_there_is_nothing_to_send_and_the_button_says_why(self):
        empty = dc.new_controller()
        self.assertIsNone(empty.bridge_text())
        controller = dc.made(dc.GENERIC)
        with mock.patch.object(type(controller), "busy", new_callable=mock.PropertyMock, return_value=True):
            self.assertIsNone(controller.bridge_text())
            bridge = next(item for item in controller._actions()["buttons"] if item["key"] == "bridge")
            self.assertEqual((bridge["enabled"], bridge["tip"]), (False, T["drf_bridge_why_making"]))


class TryWarningPagesTest(unittest.TestCase):
    def dialog_for(self, title):
        provider, controller = pgc.make()
        pgc.loaded(controller)
        provider.statuses = {"p1": st.APPROVED}
        provider.titles = {"p1": title}
        detail = pgc.detail_of(st.APPROVED, title=title)
        pgc.planned(controller, detail)
        return controller, detail, controller.publish_dialog(detail, [])

    def test_a_try_post_gets_one_warning_line_on_top_and_an_ordinary_post_gets_none(self):
        controller, detail, ordinary = self.dialog_for("보통 글 제목")
        old = "\n".join(ordinary["lines"]) + "\n\n" + "\n".join(ordinary["notes"])
        self.assertEqual((ordinary["body"], ordinary["warn"]), (old, ""), "보통 글의 확인창은 한 글자도 안 바뀐다")
        self.assertEqual((len(ordinary["lines"]), len(ordinary["notes"])), (9, 4))
        controller, detail, shown = self.dialog_for("[시험] 연습용 글 1")
        self.assertEqual(shown["warn"], T["post_try_warn_pages"])
        self.assertEqual(shown["warn"], "시험 글이에요. 올리면 연결한 저장소에 실제로 올라가요.")
        self.assertTrue(shown["body"].startswith(shown["warn"] + "\n\n"))
        self.assertEqual(shown["body"], shown["warn"] + "\n\n" + "\n".join(shown["lines"]) + "\n\n" + "\n".join(shown["notes"]))
        self.assertEqual((len(shown["lines"]), len(shown["notes"]), shown["title"], shown["ok"], shown["cancel"]), (9, 4, ordinary["title"], ordinary["ok"], ordinary["cancel"]), "확인창의 구조(줄 아홉·문장 넷·단추)는 그대로다")
        self.assertEqual(shown["body"].count(T["post_try_warn_pages"]), 1, "경고는 한 줄뿐")

    def dialog_with(self, plan_title, detail_title):
        provider, controller = pgc.make()
        pgc.loaded(controller)
        provider.statuses = {"p1": st.APPROVED}
        provider.titles = {"p1": plan_title}
        detail = pgc.detail_of(st.APPROVED, title=detail_title)
        pgc.planned(controller, detail)
        self.assertEqual(controller.plan.title, plan_title, "가짜 공급자가 계획 제목을 따로 싣는다")
        return controller.publish_dialog(detail, [])

    def test_the_warning_also_shows_when_only_the_plan_title_is_a_try_title(self):
        # 시험 틈 메움(독립 검증 Q 변이 Q08): 계획 제목과 글 제목을 늘 같게만 줘서 '글 제목만 보는' 틀린 코드가 통과했다
        shown = self.dialog_with("[시험] 연습용 글 1", "보통 글 제목")
        self.assertEqual(shown["warn"], T["post_try_warn_pages"], "계획 제목이 `[시험]` 이면 경고")

    def test_the_warning_also_shows_when_only_the_post_title_is_a_try_title(self):
        # 시험 틈 메움(독립 검증 Q 변이 Q07): '계획 제목만 보는' 틀린 코드가 통과했다
        shown = self.dialog_with("보통 글 제목", "[시험] 연습용 글 1")
        self.assertEqual(shown["warn"], T["post_try_warn_pages"], "글 제목이 `[시험]` 이면 경고")

    def test_the_guards_of_the_upload_are_untouched_by_the_warning(self):
        controller, detail, shown = self.dialog_for("[시험] 연습용 글 1")
        self.assertEqual(controller.publish_asked, (detail.project_id, detail.revision, controller.plan.branch), "확인창을 보였다는 표식은 그대로 남는다")
        controller.discard_publish()
        self.assertEqual(controller.start_publish(detail), ("unconfirmed", None), "경고가 있어도 확인창 없이는 올리지 않는다")
        controller.publish_dialog(detail, pgc.rows_of(("a", st.MERGE_PENDING), ("b", st.MERGE_PENDING), ("c", st.MERGE_PENDING)))
        self.assertIsNone(controller.publish_dialog(detail, pgc.rows_of(("a", st.MERGE_PENDING), ("b", st.MERGE_PENDING), ("c", st.MERGE_PENDING))), "병합 기다리는 글이 셋이면 `[시험]` 글도 확인창이 없다")


class TryWarningBloggerTest(bgc.Case):
    def test_a_try_post_gets_one_warning_line_on_top_of_the_save_dialog_and_an_ordinary_post_gets_none(self):
        self.connect(bgc.EN)
        self.approved_post(bgc.EN, hangul=0, title="보통 글 제목")
        ordinary = self.ctl.save_dialog()
        self.assertEqual(ordinary["try_warn"], "")
        self.assertNotIn(T["post_try_warn_blogger"], ordinary["body"])
        self.ctl.discard_save()
        self.approved_post(bgc.EN, hangul=0, title="[시험] 연습용 글 1")
        shown = self.ctl.save_dialog()
        self.assertEqual(shown["try_warn"], T["post_try_warn_blogger"])
        self.assertTrue(shown["body"].startswith(T["post_try_warn_blogger"] + "\n\n"))
        self.assertEqual(shown["body"].count(T["post_try_warn_blogger"]), 1, "경고는 한 줄뿐")
        self.assertEqual((shown["title"], shown["ok"], shown["cancel"]), (ordinary["title"], ordinary["ok"], ordinary["cancel"]))
        rest = shown["body"].split("\n\n", 1)[1]
        for needle in ("공개는 하지 않아요", "고치거나 지우지 않아요", "이 PC 의 사진은 보내지 않아요"):
            self.assertIn(needle, rest, "확인창의 고정 문장은 그대로 이어진다")


class TextTableTest(unittest.TestCase):
    def test_the_new_button_texts_are_not_used_by_any_other_text_in_the_table(self):
        for key in ("drf_bridge", "post_practice", "post_im_same_open", "post_im_same_again"):
            owners = [name for name, value in T.items() if value == T[key]]
            self.assertEqual(owners, [key], f"{key}: 같은 글을 쓰는 다른 문구가 있다 {owners}")
        for key in ("drf_bridge_a11y", "post_practice_a11y", "post_im_same_open_a11y", "post_im_same_again_a11y"):
            self.assertEqual([name for name, value in T.items() if value == T[key]], [key], key)
        self.assertNotEqual(T["drf_bridge"], T["post_import"], "초안 화면의 단추와 글 검토의 `글 가져오기` 는 이름이 다르다")

    def test_the_same_content_prompt_adds_button_texts_only_and_no_new_sentence_table(self):
        self.assertEqual(sorted(name for name in T if name.startswith("post_im_same_")),
                         ["post_im_same_again", "post_im_same_again_a11y", "post_im_same_open", "post_im_same_open_a11y", "post_im_same_title_many", "post_im_same_title_one"],
                         "같은 글 안내 문장은 글 고치기가 만든 `post_im_same_title_*` 두 개뿐이고 새 문구는 단추 글뿐이다")

    def test_the_new_texts_follow_the_house_style(self):
        keys = ("drf_bridge", "drf_bridge_a11y", "drf_bridge_tip", "drf_bridge_why_making", "post_bridge_note", "post_im_same_open", "post_im_same_open_a11y", "post_im_same_again", "post_im_same_again_a11y", "post_practice",
                "post_practice_a11y", "post_practice_tip", "post_practice_hint", "post_practice_done", "post_try_warn_pages", "post_try_warn_blogger")
        for key in keys:
            value = T[key]
            self.assertIsInstance(value, str, key)
            for forbidden in ("~", "http", "{{", "}}", chr(0x1F600)):
                self.assertNotIn(forbidden, value, f"{key}: {forbidden}")
            self.assertEqual(value, value.strip(), key)
        for key in ("drf_bridge_tip", "post_bridge_note", "post_practice_tip", "post_practice_hint", "post_try_warn_pages", "post_try_warn_blogger", "drf_bridge_why_making"):
            self.assertRegex(T[key], r"(요|다)\.$", f"{key}: 문장은 해요체로 끝난다")
        self.assertIn("{title}", T["post_practice_done"])


class SourceRulesTest(unittest.TestCase):
    def tree(self, relative):
        return ast.parse((UI_DIR / relative).read_text(encoding="utf-8"))

    def function(self, tree, name, owner=None):
        found = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name]
        if owner is not None:
            cls = next(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == owner)
            found = [node for node in found if node in cls.body]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def test_the_practice_module_knows_no_file_network_process_service_or_qt(self):
        tree = self.tree("core/post_practice.py")
        absolute, relative = set(), set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                absolute |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    relative |= {alias.name for alias in node.names} if not node.module else {node.module}
                else:
                    absolute.add((node.module or "").split(".")[0])
        self.assertEqual(absolute, {"__future__", "re"}, "표준 라이브러리는 `re` 하나뿐 — 파일·네트워크·프로세스·PySide6·서비스를 가져오지 않는다")
        self.assertEqual(relative, {"post_rules"}, "같은 패키지의 가져오기는 `post_rules` 하나(제목 머리말 값)뿐이다")
        used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse({"open", "exec", "eval", "__import__", "subprocess", "socket", "urllib", "os", "pathlib", "PySide6", "input", "print"} & used, "이름 쓰임으로 본 금지 목록")

    def test_only_start_practice_uses_the_fixed_body_and_it_goes_through_the_import_provider_function(self):
        source = (UI_DIR / "core" / "posts_view.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        users = sorted(node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and "post_practice.BODY" in ast.unparse(node))
        self.assertEqual(users, ["start_practice"])
        body = ast.unparse(self.function(tree, "start_practice", "PostsController"))
        self.assertIn("self.provider.import_post(request, progress, cancelled)", body)
        for forbidden in ("approve", "publish", "review_post", "edit_post", "revoke"):
            self.assertNotIn(forbidden, body, "연습용 글을 저절로 승인·올리는 길이 없다")

    def test_the_same_content_check_only_reads_and_only_through_the_two_read_functions_already_in_the_list(self):
        tree = self.tree("posts_adapter.py")
        function = self.function(tree, "_same_post", "ServicePostsProvider")
        calls = {ast.unparse(node.func) for node in ast.walk(function) if isinstance(node, ast.Call)}
        self.assertEqual({name for name in calls if name.startswith("project_service.")}, {"project_service.list_projects", "project_service.show_project"})
        self.assertIn("ctx.reading_only", calls, "읽기 전용 컨텍스트로만 읽는다")
        self.assertNotIn("ctx.store", calls)
        self.assertFalse({"write", "write_text", "open", "mkdir", "unlink", "rename", "replace"} & {name.rsplit(".", 1)[-1] for name in calls})

    def test_the_shell_opens_that_post_by_the_known_number_and_a_post_that_cannot_be_opened_always_says_so(self):
        # R1 — PySide6 가 없는 CI 에서도 셸 쪽 약속을 지키게 소스 모양으로 못박는다(실제 화면 시험은 `test_ui_qt_bridge`): `그 글 열기` 는 번호를 안다는 표시(`known=True`)로 열고, 열 수 없으면 알림으로 말한다
        tree = self.tree("qt/post_flow.py")
        same = self.function(tree, "post_import_open_same", "PostFlowMixin")
        opens = [node for node in ast.walk(same) if isinstance(node, ast.Call) and ast.unparse(node.func) == "self.post_open"]
        self.assertEqual([[(item.arg, ast.unparse(item.value)) for item in call.keywords] for call in opens], [[("known", "True")]], "`그 글 열기` 는 서비스가 알려 준 번호로 연다 — 낡은·없는 목록에 그 글이 없어도")
        opener = self.function(tree, "post_open", "PostFlowMixin")
        starts = [node for node in ast.walk(opener) if isinstance(node, ast.Call) and ast.unparse(node.func) == "self.state.posts.start_open"]
        self.assertEqual([sorted((item.arg or "", ast.unparse(item.value)) for item in call.keywords) for call in starts], [[("", "self.post_detail_bridge.callbacks()"), ("known", "known")]], "받은 `known` 을 그대로 컨트롤러에 넘긴다")

        def calls_of(body):
            return [ast.unparse(item.value.func) for item in body if isinstance(item, ast.Expr) and isinstance(item.value, ast.Call)]

        chain, node = [], next(item for item in opener.body if isinstance(item, ast.If))
        while True:
            chain.append(node)
            if len(node.orelse) != 1 or not isinstance(node.orelse[0], ast.If):
                break
            node = node.orelse[0]
        self.assertTrue(node.orelse, "시작(`started`)도 바쁨(`busy`)도 아닌 결과(`unknown`)에도 갈래가 있다")
        self.assertIn("self.notify", calls_of(node.orelse), "목록에 없거나 읽을 수 없는 글은 알림으로 말한다 — 말없이 넘어가지 않는다")
        busy = [item for item in chain if "busy" in ast.unparse(item.test)]
        self.assertEqual(len(busy), 1)
        self.assertIn("self.notify", calls_of(busy[0].body), "이미 읽는 중이라 못 열 때도 알림으로 말한다")

    def test_the_bridge_runs_in_place_with_the_only_write_function_and_the_text_is_not_kept_in_any_controller(self):
        shell = (UI_DIR / "qt" / "shell.py").read_text(encoding="utf-8")
        tree = ast.parse(shell)
        bridge = self.function(tree, "drf_bridge", "AppShell")
        calls = [ast.unparse(node) for node in ast.walk(bridge) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("go", "nav", "navigate")]
        self.assertEqual(calls, [], "의도적 갱신(단일 스텝 글쓰기): 다른 탭으로 옮기지 않는다 — 같은 화면 안에서 ③ 검토·수정 단계로 간다")
        source = ast.unparse(bridge)
        self.assertIn("bridge_text()", source)
        self.assertIn("start_import", source)                                         # 글 검토의 기존 가져오기 길 하나로 지금 글의 제목·본문을 넘긴다
        self.assertIn("open_bridge", source)
        self.assertIn("write_step = 3", source)
        for name in ("DraftsController", "PostsController"):
            controller = ast.parse((UI_DIR / "core" / ("drafts_view.py" if name == "DraftsController" else "posts_view.py")).read_text(encoding="utf-8"))
            assigned = {target.attr for node in ast.walk(controller) if isinstance(node, ast.Assign) for target in node.targets if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self"}
            self.assertFalse({"bridge_title", "bridge_body", "bridge_text_value", "pending_bridge"} & assigned, f"{name}: 보낼 글을 상태로 두지 않는다")


if __name__ == "__main__":
    unittest.main()
