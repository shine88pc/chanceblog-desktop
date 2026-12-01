"""Blogger 영문·한글 글의 검토·승인 길(`service/blogger_review.py`) 시험 — BLOGGERREVIEW(결정 D-930에서 D-932).

앱 main 에는 Blogger 슬롯을 '검토 중'·'승인' 으로 옮기는 제품 코드가 없었다(기존 흐름 시험은 저장소에서 직접 `set_rendered`·`transition` 으로 승인 상태를 만들어 준비했다).
이 시험은 **진짜 길**(서비스 함수)로 준비하고 확인한다. 임시 데이터 폴더·가짜 구글·접속 감시기만 쓰고 진짜 접속·진짜 비밀은 없다. 지키는 것:
  1) 검토 → 승인 → 가짜 어댑터로 초안 저장까지 진짜 길로 이어지고, 저장된 글의 지문이 승인한 요약의 지문과 같다.
  2) 상태 표(상태 × 검토·승인·승인 취소)의 모든 칸 — 거절은 `STATUS_TRANSITION_INVALID` 이고 저장소는 한 글자도 바뀌지 않는다. 승인 취소는 초안 저장됨을 건드리지 않는다.
  3) 영문·한글 슬롯과 Pages·네이버 슬롯은 서로 독립이다.
  4) 원고를 고치면 승인이 풀리고 저장이 거절되며, 다시 검토·승인하면 저장된다. 승인 없이는 어느 상태에서도 저장이 거절된다.
  5) 승인은 저장된 요약을 믿지 않고 지금 원고로 다시 만든 요약과 견준다 — 낡은 요약은 승인하지 않는다.
  6) 이 PC 의 사진이 든 글·키 모양·이 PC 경로는 검토에서 멈추고 저장소·디스크에 아무것도 쓰이지 않는다.
  7) 검토·승인·승인 취소·읽기·미리 보기는 접속 스위치가 모두 꺼진 채 접속·하위 프로세스 0 으로 돈다.
"""
import argparse
import ast
import contextlib
import hashlib
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import blogger_flow_support as fs  # noqa: E402
import outgoing_support as og  # noqa: E402
import scan_samples as S  # noqa: E402
import secret_support as sec  # noqa: E402
import test_blogger_save as tbs  # noqa: E402  (기존 흐름 시험을 진짜 길로 준비해 다시 돌리는 변형의 바탕 — 아래 `ViaService`)

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.content.model import Asset  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.render import blogger as render  # noqa: E402
from chanceblog_desktop.service import blogger_flow as flow  # noqa: E402
from chanceblog_desktop.service import blogger_review as br  # noqa: E402
from chanceblog_desktop.service import cli  # noqa: E402
from chanceblog_desktop.service import format as fmt  # noqa: E402
from chanceblog_desktop.service import projects  # noqa: E402

SRC = fs.ss.ROOT / "src" / "chanceblog_desktop"
REVIEW_SOURCE = SRC / "service" / "blogger_review.py"
EN, KO = "blogger_en", "blogger_ko"
ALL_STATES = (st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.APPROVED, st.DRAFT_SAVED, st.PUBLISHED_MANUAL, st.PUBLISH_FAILED)
# 상태 × 동작 표(D-930 ⑥) — 허용하는 칸만 적는다(나머지는 모두 STATUS_TRANSITION_INVALID)
REVIEW_ALLOWED = {st.NOT_STARTED, st.DRAFT_GENERATED, st.REVIEW_REQUIRED, st.APPROVED, st.PUBLISH_FAILED}
GRANT_ALLOWED = {st.REVIEW_REQUIRED}
REVOKE_ALLOWED = {st.APPROVED}
SECOND_BODY = "고쳐 쓴 본문입니다. 둘째 판은 첫째 판과 다른 글이어서 지문이 달라집니다.\n\n둘째 문단입니다.\n"


class ReviewCase(fs.FlowCase):
    """접속 스위치가 **모두 닫힌** 세계 — 검토·승인에는 스위치가 필요 없다(저장 시험만 안에서 임시로 연다)."""

    switches = ()
    clients = ()

    def setUp(self):
        super().setUp()
        closed = mock.patch.object(capabilities, "BLOGGER_OAUTH_INPUT", False)         # 기본 도우미가 연 입력 스위치도 닫는다
        closed.start()
        self.addCleanup(closed.stop)
        self.assertEqual(capabilities.open_switch_names(), (), "이 세계에서는 스위치가 모두 닫혀 있어야 한다")

    # ---- 만들기·부르기 -------------------------------------------------------------------------------------------------------------------
    def make(self, title=fs.TITLE, markdown=fs.BODY_MARKDOWN, **kwargs):
        return projects.new_project(self.ctx, title, markdown, **kwargs).project_id

    def review(self, pid, slot=EN, **kwargs):
        return br.request_review(self.ctx, pid, slot, **kwargs)

    def grant(self, pid, slot=EN):
        return br.grant_approval(self.ctx, pid, slot)

    def revoke(self, pid, slot=EN):
        return br.revoke_approval(self.ctx, pid, slot)

    def poison(self, pid, markdown=None, title=None):
        """검토한 뒤 **판을 올리지 않고** 글 저장소의 원고를 직접 바꾼다 — 저장소 파일을 손으로 고친 것과 같다(고치기 길이 아니라서 상태도 풀리지 않고, 글 만들 때의 검사도 비켜 간다)."""
        with self.ctx.store() as store:
            project = store.load(pid)
            if markdown is not None:
                project.source_content = markdown
            if title is not None:
                project.title = title
            store.save(project)

    def put_state(self, pid, slot, wanted):
        """슬롯을 `wanted` 상태로 만든다 — 앞의 다섯은 진짜 길과 모델의 이동으로, 저장소 칸을 직접 쓰지 않는다."""
        if wanted == st.NOT_STARTED:
            return
        if wanted == st.DRAFT_GENERATED:
            with self.ctx.store() as store:
                project = store.load(pid)
                project.set_rendered(slot, "만들어 둔 글")
                store.save(project)
            return
        self.review(pid, slot)
        if wanted == st.REVIEW_REQUIRED:
            return
        self.grant(pid, slot)
        if wanted == st.APPROVED:
            return
        with self.ctx.store() as store:
            project = store.load(pid)
            if wanted == st.PUBLISH_FAILED:
                project.transition(slot, st.PUBLISH_FAILED, error_code="BLOGGER_NOT_DRAFT")
            else:
                project.transition(slot, st.DRAFT_SAVED, remote_id="1234567890")
                if wanted == st.PUBLISHED_MANUAL:
                    project.transition(slot, st.PUBLISHED_MANUAL, published_url="https://blogger.example/2026/12/post.html")
            store.save(project)
        self.assertEqual(self.variant(pid, slot).status, wanted)

    # ---- 앞뒤 비교 -----------------------------------------------------------------------------------------------------------------------
    def content(self):
        """글 저장소의 모든 글(칸 전체)."""
        with self.ctx.store() as store:
            return {item.project_id: store.load(item.project_id).to_dict() for item in store.list()}

    def disk(self):
        """데이터 폴더의 파일 이름·내용(글 저장소 파일은 따로 `content()` 로 본다)과 폴더 이름 — 파일도 폴더도 만들지 않았음을 앞뒤로 비교한다."""
        root = Path(self.ctx.workspace.root)
        files = {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file() and not path.name.startswith("chanceblog.db")}
        folders = sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_dir())
        return files, folders

    @contextlib.contextmanager
    def nothing_changes(self, label=""):
        before = (self.content(), self.disk())
        yield
        after = (self.content(), self.disk())
        self.assertEqual(after[0], before[0], f"{label}: 글 저장소가 바뀌었다")
        self.assertEqual(after[1], before[1], f"{label}: 데이터 폴더의 파일·폴더가 바뀌었다")

    def refused(self, call, code):
        with self.assertRaises(AppError) as caught:
            call()
        self.assertEqual(caught.exception.code, code, caught.exception.detail)
        return caught.exception


class EndToEndCase(fs.FlowCase):
    """저장까지 가는 세계(가짜 구글·두 슬롯 로그인) — 스위치는 `mock.patch.object` 로 임시로만 열려 있다."""

    def setUp(self):
        super().setUp()
        self.login_both()


# ---- 1·2) 검토 → 승인 ---------------------------------------------------------------------------------------------------------------------
class ReviewAndApproveTest(ReviewCase):
    def test_a_new_post_is_reviewed_into_review_required_with_the_rendering_of_the_current_revision(self):
        pid = self.make()
        self.assertEqual(self.variant(pid, EN).status, st.NOT_STARTED)
        result = self.review(pid, "영문")
        self.assertEqual((result.project_id, result.slot, result.status, result.revision), (pid, EN, st.REVIEW_REQUIRED, 1))
        variant = self.variant(pid, EN)
        self.assertEqual((variant.status, variant.rendered_revision, variant.error_code), (st.REVIEW_REQUIRED, 1, None))
        self.assertEqual(br.load_summary(variant.rendered), result.summary, "글 저장소에 든 요약이 결과의 요약과 같다")
        self.assertEqual(variant.rendered, br.dump_summary(result.summary))

    def test_the_summary_has_the_title_the_labels_the_size_and_the_fingerprint_and_no_body(self):
        pid = self.make(title="요약 시험 제목", markdown="## 소제목\n\n" + "본문 가나다라마바사 " * 30)
        result = self.review(pid, EN, tags=("에너지", "에너지", " 생활 습관 "))
        post = render.render_blogger_post(self.stored_project(pid), "en", tags=("에너지", "생활 습관"))
        summary = result.summary
        self.assertEqual((summary.lang, summary.title, summary.labels), ("en", "요약 시험 제목", ("에너지", "생활 습관")))
        self.assertEqual((summary.html_chars, summary.html_sha256), (len(post.html), hashlib.sha256(post.html.encode("utf-8")).hexdigest()))
        self.assertEqual((result.title, result.label_count, result.html_chars, result.notes), ("요약 시험 제목", 2, len(post.html), ()))
        stored = self.variant(pid, EN).rendered
        self.assertNotIn("<", stored, "HTML 본문(태그)이 글 저장소의 렌더링 칸에 없다")
        self.assertNotIn("본문 가나다라마바사", stored)
        self.assertLess(len(stored), 600, "본문이 아니라 요약이라 짧다")
        self.assertEqual(sorted(json.loads(stored)), ["html_chars", "html_sha256", "labels", "lang", "notes", "schema", "title"])

    def test_the_korean_slot_is_rendered_as_korean_and_the_slot_names_all_work(self):
        pid = self.make()
        for word, slot, lang in (("영문", EN, "en"), ("한글", KO, "ko"), ("en", EN, "en"), ("ko", KO, "ko"), (EN, EN, "en"), (KO, KO, "ko")):
            with self.subTest(word=word):
                result = self.review(pid, word)
                self.assertEqual((result.slot, result.summary.lang), (slot, lang))

    def test_approval_moves_the_reviewed_post_to_approved_and_returns_the_approved_summary(self):
        pid = self.make()
        reviewed = self.review(pid, EN, tags=("에너지",))
        approved = self.grant(pid, EN)
        self.assertEqual((approved.project_id, approved.slot, approved.status, approved.summary), (pid, EN, st.APPROVED, reviewed.summary))
        variant = self.variant(pid, EN)
        self.assertEqual((variant.status, variant.rendered_revision), (st.APPROVED, 1))
        self.assertEqual(variant.rendered, br.dump_summary(reviewed.summary), "승인해도 요약은 그대로다")

    def test_only_a_person_calling_approval_approves_a_review_alone_never_does(self):
        pid = self.make()
        self.review(pid, EN)
        self.review(pid, KO)
        self.assertEqual((self.variant(pid, EN).status, self.variant(pid, KO).status), (st.REVIEW_REQUIRED, st.REVIEW_REQUIRED))
        self.review(pid, EN)                                                   # 다시 검토해도 승인 상태가 되는 길은 없다
        self.assertEqual(self.variant(pid, EN).status, st.REVIEW_REQUIRED)

    def test_revoking_returns_an_approved_post_to_review_and_it_can_be_approved_again_without_a_new_review(self):
        pid = self.make()
        self.review(pid, EN)
        self.grant(pid, EN)
        revoked = self.revoke(pid, EN)
        self.assertEqual((revoked.status, revoked.summary), (st.REVIEW_REQUIRED, None))
        self.assertEqual(self.variant(pid, EN).status, st.REVIEW_REQUIRED)
        self.assertEqual(self.grant(pid, EN).status, st.APPROVED)

    def test_reviewing_an_approved_post_again_first_returns_it_to_review_and_the_approval_does_not_follow_the_new_summary(self):
        pid = self.make()
        self.review(pid, EN)
        self.grant(pid, EN)
        again = self.review(pid, EN, tags=("새 라벨",))
        self.assertEqual((again.status, again.labels), (st.REVIEW_REQUIRED, ("새 라벨",)))
        self.assertEqual(self.variant(pid, EN).status, st.REVIEW_REQUIRED, "승인은 새 글에 따라가지 않는다")
        self.assertEqual(br.load_summary(self.variant(pid, EN).rendered).labels, ("새 라벨",))

    def test_a_failed_slot_can_be_reviewed_again_and_the_error_code_is_cleared(self):
        pid = self.make()
        self.put_state(pid, EN, st.PUBLISH_FAILED)
        self.assertEqual(self.variant(pid, EN).error_code, "BLOGGER_NOT_DRAFT")
        self.assertEqual(self.review(pid, EN).status, st.REVIEW_REQUIRED)
        self.assertEqual(self.variant(pid, EN).error_code, None)

    def stored_project(self, pid):
        with self.ctx.store() as store:
            return store.load(pid)


# ---- 상태 표(결정 5) --------------------------------------------------------------------------------------------------------------------
class StateTableTest(ReviewCase):
    """상태 7 × 동작 3 = 21칸을 모두 돈다 — 허용하는 칸은 정해진 상태로, 나머지는 `STATUS_TRANSITION_INVALID` 이고 저장소·디스크는 한 글자도 바뀌지 않는다."""

    def test_every_cell_of_the_table(self):
        actions = (("검토", self.review, REVIEW_ALLOWED, st.REVIEW_REQUIRED), ("승인", self.grant, GRANT_ALLOWED, st.APPROVED), ("승인 취소", self.revoke, REVOKE_ALLOWED, st.REVIEW_REQUIRED))
        cells = 0
        for state in ALL_STATES:
            for label, action, allowed, after in actions:
                cells += 1
                with self.subTest(state=state, action=label):
                    pid = self.make(title=f"표 시험 {state} {label}")
                    self.put_state(pid, EN, state)
                    if state in allowed:
                        self.assertEqual(action(pid).status, after)
                        self.assertEqual(self.variant(pid, EN).status, after)
                    else:
                        with self.nothing_changes(f"{state} 에서 {label}"):
                            error = self.refused(lambda: action(pid), "STATUS_TRANSITION_INVALID")
                        self.assertEqual(error.slots["현재 상태"], state)
                        self.assertEqual(error.slots["요청 상태"], after)
        self.assertEqual(cells, len(ALL_STATES) * 3)

    def test_the_two_sent_states_are_never_touched_by_review_or_revoke(self):
        for state in (st.DRAFT_SAVED, st.PUBLISHED_MANUAL):
            pid = self.make(title=f"보낸 글 {state}")
            self.put_state(pid, EN, state)
            before = self.variant(pid, EN)
            for action in (self.review, self.revoke, self.grant):
                with self.subTest(state=state, action=action.__name__), self.nothing_changes():
                    self.refused(lambda: action(pid), "STATUS_TRANSITION_INVALID")
            self.assertEqual(self.variant(pid, EN), before)

    def test_the_model_allows_review_from_a_saved_draft_but_this_path_does_not(self):
        """모델의 이동표는 초안 저장됨 → 검토 중을 허용한다 — 그래서 승인 취소가 모델에 맡겨졌다면 보낸 글을 되돌렸을 것이다(변이 표의 '승인 취소가 초안 저장됨을 건드림')."""
        self.assertTrue(st.can_transition(EN, st.DRAFT_SAVED, st.REVIEW_REQUIRED))
        pid = self.make()
        self.put_state(pid, EN, st.DRAFT_SAVED)
        self.refused(lambda: self.revoke(pid), "STATUS_TRANSITION_INVALID")
        self.assertEqual(self.variant(pid, EN).status, st.DRAFT_SAVED)
        self.assertEqual(self.variant(pid, EN).remote_id, "1234567890")


# ---- 3·6) 끝-끝과 승인 없는 저장 --------------------------------------------------------------------------------------------------------------
class EndToEndTest(EndToEndCase):
    def test_review_approve_and_save_through_the_real_path_stores_exactly_the_approved_post(self):
        pid = self.make()
        reviewed = br.request_review(self.ctx, pid, EN, tags=("에너지", "생활 습관"))
        br.grant_approval(self.ctx, pid, EN)
        self.google.requests.clear()
        result = self.save(pid, EN, tags=reviewed.tags)
        variant = self.variant(pid, EN)
        self.assertEqual((variant.status, variant.remote_id), (st.DRAFT_SAVED, result.post_id))
        sent = self.google.drafts(fs.BLOG_EN)[0]
        self.assertEqual(sent["title"], reviewed.title)
        self.assertEqual(hashlib.sha256(sent["content"].encode("utf-8")).hexdigest(), reviewed.summary.html_sha256, "보낸 글의 지문이 승인한 요약의 지문과 같다")
        self.assertEqual(len(sent["content"]), reviewed.html_chars)
        self.assertEqual(self.inserts()[0].json()["labels"], list(reviewed.labels))
        self.assertEqual(len(self.inserts()), 1)
        self.assertClean()

    def test_the_journal_content_hash_is_the_summary_fingerprint(self):
        """저널의 내용 해시(`flow._sha`)와 요약의 지문이 같은 계산이다 — 저장 때 지문을 견주는 후속 변경(D-931)이 그대로 쓸 수 있다."""
        pid = self.make()
        reviewed = self.review_for(pid)
        project = self.stored(pid)
        self.assertEqual(flow._sha(render.render_blogger_post(project, "en", tags=reviewed.labels).html), reviewed.summary.html_sha256)

    def test_the_korean_slot_goes_through_the_same_path_independently_of_the_english_slot(self):
        pid = self.make()
        br.request_review(self.ctx, pid, EN)
        br.grant_approval(self.ctx, pid, EN)
        br.request_review(self.ctx, pid, KO)                                   # 한글은 검토만 했다
        self.refused_save(pid, KO)
        self.google.requests.clear()
        self.save(pid, EN)
        self.assertEqual((self.variant(pid, EN).status, self.variant(pid, KO).status), (st.DRAFT_SAVED, st.REVIEW_REQUIRED))
        self.assertEqual(len(self.google.drafts(fs.BLOG_EN)), 1)
        self.assertEqual(self.google.drafts(fs.BLOG_KO), [])

    def test_without_approval_the_save_is_refused_in_every_state_before_approved(self):
        for label, prepare in (("글 없음", lambda pid: None), ("렌더링 만듦", lambda pid: self.make_rendering(pid)), ("검토 중", lambda pid: br.request_review(self.ctx, pid, EN))):
            with self.subTest(state=label):
                pid = self.make(title=f"승인 전 {label}")
                prepare(pid)
                before = self.variant(pid, EN)
                self.google.requests.clear()
                self.refused_save(pid, EN)
                self.assertEqual((self.google.requests, self.journals(), self.variant(pid, EN)), ([], [], before))

    def test_after_the_edit_the_approval_is_gone_the_save_is_refused_and_a_new_review_and_approval_saves_the_new_text(self):
        pid = self.approve_via_service()
        projects.edit_project(self.ctx, pid, markdown=SECOND_BODY)
        self.assertEqual(self.variant(pid, EN).status, st.DRAFT_GENERATED, "고치면 '렌더링 만듦' 으로 돌아간다")
        self.google.requests.clear()
        self.refused_save(pid, EN)
        br.request_review(self.ctx, pid, EN)
        self.refused_save(pid, EN)
        br.grant_approval(self.ctx, pid, EN)
        self.assertEqual(self.google.requests, [])
        result = self.save(pid, EN)
        self.assertEqual(self.variant(pid, EN).status, st.DRAFT_SAVED)
        self.assertIn("고쳐 쓴 본문입니다", self.google.drafts(fs.BLOG_EN)[0]["content"])
        self.assertEqual(self.variant(pid, EN).remote_id, result.post_id)

    # ---- 도우미 -------------------------------------------------------------------------------------------------------------------------
    def make(self, title=fs.TITLE, markdown=fs.BODY_MARKDOWN):
        return projects.new_project(self.ctx, title, markdown).project_id

    def stored(self, pid):
        with self.ctx.store() as store:
            return store.load(pid)

    def review_for(self, pid, slot=EN):
        return br.request_review(self.ctx, pid, slot)

    def make_rendering(self, pid):
        with self.ctx.store() as store:
            project = store.load(pid)
            project.set_rendered(EN, "만들어 둔 글")
            store.save(project)

    def refused_save(self, pid, slot):
        with self.assertRaises(AppError) as caught:
            self.save(pid, slot)
        self.assertEqual(caught.exception.code, "STATUS_TRANSITION_INVALID")


# ---- 4) 독립 --------------------------------------------------------------------------------------------------------------------------------
class IndependenceTest(ReviewCase):
    OTHERS = ("github_pages", "naver_a", "naver_b")

    def prepare_others(self, pid):
        """Pages·네이버 슬롯을 서로 다른 상태로 둔다(모델의 이동으로) — Blogger 길이 건드리면 앞뒤가 달라진다."""
        with self.ctx.store() as store:
            project = store.load(pid)
            project.set_rendered("github_pages", "페이지 글")
            project.transition("github_pages", st.REVIEW_REQUIRED)
            project.transition("github_pages", st.APPROVED)
            project.set_rendered("naver_a", "네이버 에이 글")
            project.transition("naver_a", st.REVIEW_REQUIRED)
            project.set_rendered("naver_b", "네이버 비 글")
            store.save(project)

    def others(self, pid):
        with self.ctx.store() as store:
            project = store.load(pid)
        return {slot: project.variant(slot).to_dict() for slot in self.OTHERS}

    def test_review_approval_and_revoke_of_one_slot_change_no_other_slot_or_platform(self):
        for first, second in ((EN, KO), (KO, EN)):
            with self.subTest(first=first):
                pid = self.make(title=f"독립 시험 {first}")
                self.prepare_others(pid)
                others_before = self.others(pid)
                self.assertEqual(self.variant(pid, second).status, st.NOT_STARTED)
                before_second = self.variant(pid, second)
                self.review(pid, first)
                self.grant(pid, first)
                self.revoke(pid, first)
                self.grant(pid, first)
                self.assertEqual(self.variant(pid, first).status, st.APPROVED)
                self.assertEqual(self.variant(pid, second), before_second, f"{first} 의 검토·승인이 {second} 를 바꿨다")
                self.assertEqual(self.others(pid), others_before, f"{first} 의 검토·승인이 Pages·네이버를 바꿨다")

    def test_two_slots_of_the_same_post_keep_their_own_summaries_labels_and_states(self):
        pid = self.make()
        self.review(pid, EN, tags=("english",))
        self.review(pid, KO, tags=("한글",))
        self.grant(pid, KO)
        self.assertEqual((self.variant(pid, EN).status, self.variant(pid, KO).status), (st.REVIEW_REQUIRED, st.APPROVED))
        self.assertEqual((br.load_summary(self.variant(pid, EN).rendered).labels, br.load_summary(self.variant(pid, KO).rendered).labels), (("english",), ("한글",)))
        self.assertEqual((br.load_summary(self.variant(pid, EN).rendered).lang, br.load_summary(self.variant(pid, KO).rendered).lang), ("en", "ko"))

    def test_other_posts_are_not_touched(self):
        first, second = self.make(title="첫째 글"), self.make(title="둘째 글")
        before = self.content()[second]
        self.review(first, EN)
        self.grant(first, EN)
        self.assertEqual(self.content()[second], before)


# ---- 5) 낡은 요약은 승인하지 않는다 ----------------------------------------------------------------------------------------------------------
class StaleApprovalTest(ReviewCase):
    def put_rendering(self, pid, text):
        """슬롯에 `text` 를 렌더링으로 두고 검토 중으로 만든다(모델의 이동으로 — 어떤 상태에서 시작하든 '렌더링 만듦' 을 거쳐 현재 판으로 기록된다)."""
        with self.ctx.store() as store:
            project = store.load(pid)
            if project.variant(EN).status == st.REVIEW_REQUIRED:
                project.transition(EN, st.DRAFT_GENERATED)
            project.set_rendered(EN, text)
            project.transition(EN, st.REVIEW_REQUIRED)
            store.save(project)

    def test_a_manuscript_changed_without_a_new_revision_is_not_approved(self):
        pid = self.make()
        self.review(pid, EN)
        self.poison(pid, markdown=SECOND_BODY)
        with self.nothing_changes():
            error = self.refused(lambda: self.grant(pid, EN), "STATUS_TRANSITION_INVALID")
        self.assertIn("낡았다", error.detail)
        self.assertEqual(self.variant(pid, EN).status, st.REVIEW_REQUIRED)

    def test_a_title_changed_without_a_new_revision_is_not_approved(self):
        pid = self.make()
        self.review(pid, EN)
        self.poison(pid, title="몰래 바뀐 제목")
        with self.nothing_changes():
            self.refused(lambda: self.grant(pid, EN), "STATUS_TRANSITION_INVALID")

    def test_a_new_review_after_the_change_makes_the_new_post_approvable(self):
        pid = self.make()
        self.review(pid, EN)
        self.poison(pid, markdown=SECOND_BODY)
        self.refused(lambda: self.grant(pid, EN), "STATUS_TRANSITION_INVALID")
        self.review(pid, EN)
        self.assertEqual(self.grant(pid, EN).status, st.APPROVED)

    def test_when_the_converter_would_make_a_different_post_than_the_reviewed_one_the_approval_is_refused(self):
        """검토한 뒤 앱이 바뀌어(변환기가 다른 글을 만들면) 같은 원고라도 승인하지 않는다 — 다시 검토한다."""
        import dataclasses
        pid = self.make()
        self.review(pid, EN)
        real = render.render_blogger_post

        def changed(project, lang, **kwargs):
            post = real(project, lang, **kwargs)
            return dataclasses.replace(post, html=post.html + "<p>덧붙인 문단</p>")

        with mock.patch.object(render, "render_blogger_post", changed), self.nothing_changes():
            self.refused(lambda: self.grant(pid, EN), "STATUS_TRANSITION_INVALID")
        self.assertEqual(self.grant(pid, EN).status, st.APPROVED, "변환기가 그대로면 승인된다")

    def test_a_stored_summary_that_differs_in_any_field_from_the_fresh_one_is_refused(self):
        pid = self.make()
        reviewed = self.review(pid, EN, tags=("에너지",))
        good = json.loads(self.variant(pid, EN).rendered)
        tampered = {"lang": "ko", "title": "다른 제목", "html_sha256": "0" * 64, "html_chars": reviewed.html_chars + 1, "notes": ["덧붙인 알림"]}
        for field, value in tampered.items():
            with self.subTest(field=field):
                self.put_rendering(pid, json.dumps({**good, field: value}, ensure_ascii=False))
                with self.nothing_changes():
                    self.refused(lambda: self.grant(pid, EN), "STATUS_TRANSITION_INVALID")

    def test_the_labels_of_the_stored_summary_are_the_reviewed_tags_and_are_checked_again_at_approval(self):
        """라벨은 승인 때 다시 만들 때의 입력이라 저장된 요약과 견줄 수 없다 — 대신 승인 때 라벨도 관문을 다시 지난다(키 모양 라벨은 승인하지 않는다)."""
        pid = self.make()
        self.review(pid, EN)
        good = json.loads(self.variant(pid, EN).rendered)
        token = "AI" + "za" + "A" * 35                                                      # 구글 API 키 모양의 가짜 값(조립해서 쓴다)
        self.put_rendering(pid, json.dumps({**good, "labels": ["에너지", token]}, ensure_ascii=False))
        with self.nothing_changes():
            error = self.refused(lambda: self.grant(pid, EN), "SECRET_SHAPE_FOUND")
        shown = error.rendered()
        self.assertNotIn(token[:12], shown.message + shown.action + str(error.detail) + repr(error.slots))

    def test_a_stored_text_that_is_not_the_summary_shape_is_content_invalid(self):
        pid = self.make()
        self.review(pid, EN)
        good = json.loads(self.variant(pid, EN).rendered)
        texts = ["승인한 렌더링", "{", "[]", "null", "5", "{}", json.dumps({**good, "extra": 1}), json.dumps({key: value for key, value in good.items() if key != "notes"})]
        for text in texts:
            with self.subTest(text=text[:30]):
                self.put_rendering(pid, text)
                with self.nothing_changes():
                    self.refused(lambda: self.grant(pid, EN), "CONTENT_INVALID")

    def test_a_rendering_recorded_for_an_older_revision_is_not_approved(self):
        pid = self.make()
        self.review(pid, EN)
        projects.edit_project(self.ctx, pid, markdown=SECOND_BODY)                        # 판 2 — 슬롯은 '렌더링 만듦' 으로 돌아간다
        with self.ctx.store() as store:
            project = store.load(pid)
            project.variant(EN).status = st.REVIEW_REQUIRED                               # 검토 중인 척하지만 렌더링은 옛 판(1)의 것이다 — 손으로 고친 저장소
            store.save(project)
        self.assertEqual((self.variant(pid, EN).status, self.variant(pid, EN).rendered_revision), (st.REVIEW_REQUIRED, 1))
        with self.nothing_changes():
            error = self.refused(lambda: self.grant(pid, EN), "STATUS_TRANSITION_INVALID")
        self.assertIn("판과 다르다", error.detail)
        self.assertEqual(self.variant(pid, EN).status, st.REVIEW_REQUIRED)


class SummaryFormatTest(unittest.TestCase):
    def good(self):
        return {"schema": 1, "lang": "ko", "title": "제목", "labels": ["가", "나"], "html_sha256": "ab" * 32, "html_chars": 120, "notes": ["알림 하나"]}

    def test_a_summary_round_trips_through_its_json(self):
        summary = br.BloggerSummary("en", "Title", ("a", "b"), "cd" * 32, 77, ("note",))
        self.assertEqual(br.load_summary(br.dump_summary(summary)), summary)
        self.assertEqual(json.loads(br.dump_summary(summary)), {"schema": 1, "lang": "en", "title": "Title", "labels": ["a", "b"], "html_sha256": "cd" * 32, "html_chars": 77, "notes": ["note"]})

    def test_the_dump_is_one_stable_line(self):
        summary = br.BloggerSummary("ko", "제목", ("가",), "ab" * 32, 5, ())
        text = br.dump_summary(summary)
        self.assertEqual(text, br.dump_summary(summary))
        self.assertNotIn("\n", text)
        self.assertEqual(text, json.dumps(json.loads(text), ensure_ascii=False, sort_keys=True, separators=(",", ":")))

    def test_every_malformed_shape_is_not_a_summary(self):
        good = self.good()
        self.assertIsNotNone(br.load_summary(json.dumps(good)))
        variants = {"모르는 칸": {**good, "extra": 1}, "schema 2": {**good, "schema": 2}, "schema true": {**good, "schema": True}, "schema 글": {**good, "schema": "1"}, "lang fr": {**good, "lang": "fr"},
                    "lang 빈": {**good, "lang": ""}, "title 빈": {**good, "title": ""}, "title 수": {**good, "title": 5}, "title 201자": {**good, "title": "가" * 201}, "labels 글": {**good, "labels": "가"},
                    "labels 11개": {**good, "labels": [str(index) for index in range(11)]}, "label 빈": {**good, "labels": [""]}, "label 41자": {**good, "labels": ["가" * 41]}, "label 수": {**good, "labels": [3]},
                    "notes 글": {**good, "notes": "알림"}, "notes 51개": {**good, "notes": ["가"] * 51}, "note 301자": {**good, "notes": ["가" * 301]}, "note 수": {**good, "notes": [1]},
                    "sha 대문자": {**good, "html_sha256": "AB" * 32}, "sha 63자": {**good, "html_sha256": "a" * 63}, "sha 수": {**good, "html_sha256": 5}, "chars true": {**good, "html_chars": True},
                    "chars 0": {**good, "html_chars": 0}, "chars 음수": {**good, "html_chars": -1}, "chars 상한 넘음": {**good, "html_chars": render.MAX_HTML_BYTES + 1}, "chars 글": {**good, "html_chars": "10"},
                    "chars 실수": {**good, "html_chars": 1.5}}
        for name, data in variants.items():
            with self.subTest(name=name):
                self.assertIsNone(br.load_summary(json.dumps(data)))
        for key in good:
            with self.subTest(missing=key):
                self.assertIsNone(br.load_summary(json.dumps({name: value for name, value in good.items() if name != key})))

    def test_things_that_are_not_json_objects_are_not_summaries(self):
        for text in ("", "승인한 렌더링", "{", "[]", "1", "null", '"x"', None, 5, b"{}", "[1]"):
            with self.subTest(text=repr(text)[:20]):
                self.assertIsNone(br.load_summary(text))

    def test_the_summary_values_do_not_show_the_title_or_labels_in_their_repr(self):
        summary = br.BloggerSummary("ko", "CANARY_title_text", ("CANARY_label_text",), "ab" * 32, 5, ())
        self.assertNotIn("CANARY_", repr(summary))
        result = br.BloggerReviewResult("p" * 32, EN, st.REVIEW_REQUIRED, summary, 1)
        self.assertNotIn("CANARY_", repr(result))


class LabelsStayTheSameTest(unittest.TestCase):
    """요약에는 정리된 라벨만 두고 '검토 때 쓴 태그' 를 따로 두지 않는다(D-931) — 정리 함수가 정리된 라벨을 다시 정리해도 같아야 승인 때 다시 만든 글의 라벨이 같다."""

    SAMPLES = (("a", "b"), ("에너지", "에너지", " 생활 습관 "), ("a,b", "c;d", "e、f", "g，h", "i；j"), ("  많은   공백  ",), ("대문자A", "대문자a"), ("탭\t안", "줄\n바꿈", "제어\x07글자"),
               ("가" * 40, "나" * 40), ("", " ", "   "), ("한 글", "한  글", "한\u00a0글"), tuple(str(index) for index in range(10)))

    def test_cleaning_twice_is_the_same_as_cleaning_once(self):
        for tags in self.SAMPLES:
            with self.subTest(tags=repr(tags)[:40]):
                once = render.clean_labels(tags)
                self.assertEqual(render.clean_labels(once), once)

    def test_random_messy_labels_are_stable_too(self):
        import random
        rnd = random.Random(20261201)
        alphabet = "abcXYZ가나다 \t,;、，；\n\x07\u00a0-_"
        checked = 0
        for _ in range(400):
            tags = tuple("".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 30))) for _ in range(rnd.randint(0, 6)))
            try:
                once = render.clean_labels(tags)
            except AppError:
                continue
            checked += 1
            self.assertEqual(render.clean_labels(once), once, repr(tags))
        self.assertGreater(checked, 300)


class BackupTest(ReviewCase):
    """검토·승인한 글도 백업·복원이 된다 — 렌더링 칸의 요약(제목·라벨·지문)이 백업 전 비밀 검사(`store_findings`)에 걸리지 않고, 복원한 뒤에도 상태와 요약이 그대로다."""

    def test_a_reviewed_and_approved_post_is_backed_up_and_restored_unchanged(self):
        from chanceblog_desktop.security import refuse
        pid = self.make()
        for slot in (EN, KO):
            self.review(pid, slot, tags=("에너지", "생활 습관"))
            self.grant(pid, slot)
        with self.ctx.store() as store:
            self.assertEqual(tuple(refuse.store_findings(store)), (), "요약이 백업 전 비밀 검사에 걸리지 않는다")
        before = self.content()
        backup = projects.backup_store(self.ctx)
        self.revoke(pid, EN)                                                               # 백업 뒤에 바꾸고
        projects.restore_store(self.ctx, backup, confirmed=True)                           # 되돌린다
        self.assertEqual(self.content(), before)
        self.assertEqual((self.variant(pid, EN).status, self.variant(pid, KO).status), (st.APPROVED, st.APPROVED))
        self.assertEqual(br.read_review(self.ctx.reading_only(), pid, EN).labels, ("에너지", "생활 습관"))
        code, out, err = fs.ss.run_cli(self.ctx, "backup")
        self.assertEqual((code, err), (0, ""), out)


# ---- 6) 사진은 검토에서 멈추고 아무것도 쓰이지 않는다 ----------------------------------------------------------------------------------------------
class PhotoTest(ReviewCase):
    def test_a_post_with_a_photo_file_of_this_pc_stops_at_review_and_preview_and_writes_nothing(self):
        pid = self.make(assets=(Asset("CANARY_photo_name.png"),))
        for label, call in (("검토", lambda: self.review(pid, EN)), ("미리 보기", lambda: br.preview_blogger(self.ctx, pid, EN))):
            with self.subTest(action=label), self.nothing_changes(label):
                error = self.refused(call, "BLOGGER_IMAGE_UNSUPPORTED")
            self.assertEqual(error.slots, {"사진 수": "1"})
            shown = error.rendered()
            self.assertNotIn("CANARY_photo_name", shown.message + shown.action + str(error.detail))
        self.assertEqual(self.variant(pid, EN).status, st.NOT_STARTED)

    def test_a_photo_written_in_the_text_with_a_path_of_this_pc_stops_too(self):
        for index, ref in enumerate(("C:\\Users\\someone\\a.png", "file:///C:/a.png", "img/a.png", "data:image/png;base64,AAAA", "//host/share/a.png", "../a.png")):
            with self.subTest(ref=ref):
                pid = self.make(title=f"본문 속 사진 {index}", markdown=fs.BODY_MARKDOWN + "\n\n![설명](" + ref + ")\n")
                with self.nothing_changes():
                    self.refused(lambda: self.review(pid, EN), "BLOGGER_IMAGE_UNSUPPORTED")
                self.assertEqual(self.variant(pid, EN).status, st.NOT_STARTED)

    def test_a_reviewed_post_that_gained_a_local_photo_without_a_new_revision_is_not_approved(self):
        pid = self.make()
        self.review(pid, EN)
        with self.ctx.store() as store:                                                       # 손으로 고친 저장소: 판은 그대로인데 원고에 이 PC 사진이 생겼다
            project = store.load(pid)
            project.source_content += "\n\n![설명](C:\\Users\\someone\\a.png)\n"
            store.save(project)
        with self.nothing_changes():
            self.refused(lambda: self.grant(pid, EN), "BLOGGER_IMAGE_UNSUPPORTED")

    def test_an_internet_photo_of_the_allowed_host_passes_and_one_of_another_host_passes_with_a_note(self):
        allowed = "https://images.unsplash.com/photo-1500000000000-aaaaaaaaaaaa?w=1200"
        other = "https://images.example.invalid/a.png"
        pid = self.make(title="인터넷 사진 시험", markdown=fs.BODY_MARKDOWN + "\n\n![허용](" + allowed + ")\n\n![그 밖](" + other + ")\n")
        result = self.review(pid, EN)
        self.assertEqual(result.status, st.REVIEW_REQUIRED)
        self.assertEqual(len(result.notes), 1)
        self.assertIn("허용한 사진 주소가 아니라서", result.notes[0])
        self.assertEqual(br.load_summary(self.variant(pid, EN).rendered).notes, result.notes, "변환 중의 알림이 요약에 남는다")


# ---- 읽기·미리 보기 --------------------------------------------------------------------------------------------------------------------------
class ReadAndPreviewTest(ReviewCase):
    def test_preview_returns_what_review_would_store_and_writes_nothing(self):
        pid = self.make()
        with self.nothing_changes():
            preview = br.preview_blogger(self.ctx, pid, EN, tags=("에너지", "생활"))
        reviewed = self.review(pid, EN, tags=("에너지", "생활"))
        self.assertEqual((preview.project_id, preview.slot, preview.status, preview.summary), (pid, EN, st.NOT_STARTED, reviewed.summary))

    def test_preview_can_be_called_with_a_reading_only_context_too(self):
        """화면은 미리 보기도 읽기 전용 컨텍스트로 부를 수 있다 — 글 저장소에 쓰지 않고 폴더·파일도 만들지 않는다."""
        pid = self.make()
        with self.nothing_changes():
            preview = br.preview_blogger(self.ctx.reading_only(), pid, EN, tags=("에너지",))
        self.assertEqual((preview.status, preview.summary.labels), (st.NOT_STARTED, ("에너지",)))

    def test_preview_has_no_state_table_it_only_reports_the_slot_state(self):
        pid = self.make()
        self.put_state(pid, EN, st.DRAFT_SAVED)
        with self.nothing_changes():
            preview = br.preview_blogger(self.ctx, pid, EN)
        self.assertEqual(preview.status, st.DRAFT_SAVED)

    def test_preview_refuses_with_the_same_error_review_would(self):
        with_photo, plain = self.make(assets=(Asset("a.png"),)), self.make(title="라벨 넘침")
        with self.nothing_changes():
            self.refused(lambda: br.preview_blogger(self.ctx, with_photo, EN), "BLOGGER_IMAGE_UNSUPPORTED")
            self.refused(lambda: br.preview_blogger(self.ctx, plain, EN, tags=tuple(str(i) for i in range(11))), "CONTENT_INVALID")

    def test_read_review_gives_the_stored_summary_and_changes_nothing_even_with_a_reading_only_context(self):
        pid = self.make()
        reviewed = self.review(pid, EN, tags=("에너지",))
        reading = self.ctx.reading_only()
        with self.nothing_changes():
            read = br.read_review(reading, pid, EN)
        self.assertEqual((read.project_id, read.slot, read.status, read.summary, read.revision), (pid, EN, st.REVIEW_REQUIRED, reviewed.summary, 1))

    def test_read_review_reads_only_in_the_three_states_with_a_summary(self):
        for state in ALL_STATES:
            with self.subTest(state=state):
                pid = self.make(title=f"읽기 {state}")
                self.put_state(pid, EN, state)
                with self.nothing_changes():
                    if state in (st.REVIEW_REQUIRED, st.APPROVED, st.DRAFT_SAVED):
                        self.assertEqual(br.read_review(self.ctx.reading_only(), pid, EN).status, state)
                    else:
                        error = self.refused(lambda: br.read_review(self.ctx.reading_only(), pid, EN), "STATUS_TRANSITION_INVALID")
                        self.assertEqual(error.slots["현재 상태"], state)

    def test_read_review_does_not_lock_and_preview_does_not_either(self):
        pid = self.make()
        self.put_state(pid, EN, st.APPROVED)
        with flow._slot_lock(self.ctx, pid, EN):
            self.assertEqual(br.read_review(self.ctx.reading_only(), pid, EN).status, st.APPROVED)
            self.assertEqual(br.preview_blogger(self.ctx, pid, EN).status, st.APPROVED)

    def test_read_review_on_a_missing_store_creates_nothing(self):
        import tempfile
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ctx = fs.ss.make_ctx(Path(tmp), repo=None, clock=fs.ss.Clock()).reading_only()
            self.assertFalse(Path(ctx.workspace.root).exists())
            self.refused(lambda: br.read_review(ctx, "abcd1234", EN), "CONTENT_NOT_FOUND")
            self.assertEqual(list(Path(tmp).rglob("*")), [], "읽기만 하는 길은 폴더도 파일도 만들지 않는다")

    def test_read_review_of_a_summary_the_module_did_not_write_is_content_invalid(self):
        pid = self.make()
        self.put_state(pid, EN, st.DRAFT_GENERATED)
        with self.ctx.store() as store:
            project = store.load(pid)
            project.transition(EN, st.REVIEW_REQUIRED)
            store.save(project)
        self.refused(lambda: br.read_review(self.ctx.reading_only(), pid, EN), "CONTENT_INVALID")

    def test_read_review_refuses_a_rendering_of_another_revision(self):
        pid = self.make()
        self.review(pid, EN)
        projects.edit_project(self.ctx, pid, markdown=SECOND_BODY)
        with self.ctx.store() as store:
            project = store.load(pid)
            project.variant(EN).status = st.REVIEW_REQUIRED
            store.save(project)
        error = self.refused(lambda: br.read_review(self.ctx.reading_only(), pid, EN), "STATUS_TRANSITION_INVALID")
        self.assertIn("판과 다르다", error.detail)


# ---- 입력 --------------------------------------------------------------------------------------------------------------------------------
class InputsTest(ReviewCase):
    def test_an_unknown_post_number_is_not_found_before_anything_else(self):
        for call in (lambda: self.review("abcd1234", EN), lambda: self.grant("abcd1234", EN), lambda: self.revoke("abcd1234", EN), lambda: br.read_review(self.ctx, "abcd1234", EN),
                     lambda: br.preview_blogger(self.ctx, "abcd1234", EN)):
            with self.nothing_changes():
                self.refused(call, "CONTENT_NOT_FOUND")

    def test_a_wrong_slot_word_is_content_invalid_and_never_repeated(self):
        pid = self.make()
        for word in ("일본어", "naver_a", "github_pages", "", "  ", None, 5, "EN"):
            with self.subTest(word=repr(word)):
                for call in (lambda: self.review(pid, word), lambda: self.grant(pid, word), lambda: self.revoke(pid, word), lambda: br.read_review(self.ctx, pid, word),
                             lambda: br.preview_blogger(self.ctx, pid, word)):
                    with self.nothing_changes():
                        error = self.refused(call, "CONTENT_INVALID")
                    shown = error.rendered()
                    if isinstance(word, str) and word.strip():
                        self.assertNotIn(word, shown.message + shown.action + str(error.detail) + repr(error.slots))

    def test_a_slot_word_with_spaces_around_it_is_accepted_like_the_save_command(self):
        pid = self.make()
        self.assertEqual(self.review(pid, " 영문 ").slot, EN)

    def test_tags_that_are_not_a_list_of_texts_are_content_invalid_without_writing(self):
        pid = self.make()
        for tags in ("에너지", None, [1, 2], ("a", None), tuple(str(i) for i in range(11)), ("가" * 41,), ("<b>",)):
            with self.subTest(tags=repr(tags)[:30]), self.nothing_changes():
                self.refused(lambda: self.review(pid, EN, tags=tags), "CONTENT_INVALID")

    def test_a_post_number_may_be_a_prefix_of_four_or_more_characters(self):
        pid = self.make()
        self.assertEqual(self.review(pid[:6], EN).project_id, pid)
        self.assertEqual(self.grant(pid[:6], EN).project_id, pid)


# ---- 동시성(D-931) -------------------------------------------------------------------------------------------------------------------------
class LockTest(ReviewCase):
    def test_the_lock_key_is_the_one_save_draft_uses(self):
        self.assertEqual(br.LOCK_FOLDER, flow.JOURNAL_FOLDER)

    def test_while_a_save_holds_the_slot_review_approval_and_revoke_are_refused_and_change_nothing(self):
        approved, reviewed = self.make(title="승인된 글"), self.make(title="검토만 한 글")
        self.put_state(approved, EN, st.APPROVED)
        self.put_state(reviewed, EN, st.REVIEW_REQUIRED)
        for label, pid, call in (("검토", approved, lambda: self.review(approved, EN)), ("승인", reviewed, lambda: self.grant(reviewed, EN)), ("승인 취소", approved, lambda: self.revoke(approved, EN))):
            with self.subTest(action=label), flow._slot_lock(self.ctx, pid, EN):
                with self.nothing_changes(label):
                    self.refused(call, "PUBLISH_IN_PROGRESS")
        self.assertEqual(self.revoke(approved, EN).status, st.REVIEW_REQUIRED, "저장이 끝나면 다시 된다")

    def test_a_lock_held_for_another_slot_or_another_post_does_not_block(self):
        first, second = self.make(title="첫째"), self.make(title="둘째")
        with flow._slot_lock(self.ctx, first, KO), flow._slot_lock(self.ctx, second, EN):
            self.assertEqual(self.review(first, EN).status, st.REVIEW_REQUIRED)

    def test_a_refusal_before_the_lock_needs_no_lock_and_leaves_no_lock_file_or_folder_behind(self):
        pid = self.make(assets=(Asset("a.png"),))
        before = self.disk()
        self.refused(lambda: self.review(pid, EN), "BLOGGER_IMAGE_UNSUPPORTED")
        self.assertEqual(self.disk(), before)
        with flow._slot_lock(self.ctx, pid, EN):                                     # 잠겨 있어도 이 거절은 먼저 나온다(잠금을 기다리지도 않는다)
            self.refused(lambda: self.review(pid, EN), "BLOGGER_IMAGE_UNSUPPORTED")

    def test_the_lock_is_released_after_every_outcome(self):
        pid = self.make()
        self.review(pid, EN)
        self.refused(lambda: self.revoke(pid, EN), "STATUS_TRANSITION_INVALID")
        self.grant(pid, EN)
        self.revoke(pid, EN)
        lock_dir = Path(self.ctx.workspace.journal_dir) / br.LOCK_FOLDER
        self.assertEqual(sorted(path.name for path in lock_dir.glob("*")), [], "잠금 파일이 남지 않았다")

    def test_the_lock_key_is_the_resolved_post_number_not_the_short_number_the_operator_types(self):
        """명령줄이 알려 주는 번호는 앞 8자라 운영자는 늘 짧은 번호를 친다 — 저장(`save_draft`)은 풀린 전체 번호로 잠그므로, 열쇠에 입력받은 번호를 그대로 쓰면 서로를 못 막는다(독립 검증 Q-3).
        전체 번호로 저장의 잠금을 잡은 채 짧은 번호로 검토·승인·승인 취소를 부르면 셋 모두 아무것도 바꾸지 않고 물러난다."""
        again, granting, revoking = self.make(title="다시 검토할 글"), self.make(title="승인할 글"), self.make(title="승인을 거둘 글")       # 동작마다 다른 글 — 한 동작이 틀려도 다른 동작의 확인이 번지지 않게
        self.put_state(again, EN, st.APPROVED)
        self.put_state(granting, EN, st.REVIEW_REQUIRED)
        self.put_state(revoking, EN, st.APPROVED)
        for label, full, call in (("검토", again, lambda: self.review(again[:8], EN)), ("승인", granting, lambda: self.grant(granting[:8], EN)),
                                  ("승인 취소", revoking, lambda: self.revoke(revoking[:8], EN))):
            with self.subTest(action=label), flow._slot_lock(self.ctx, full, EN):
                with self.nothing_changes(label):
                    self.refused(call, "PUBLISH_IN_PROGRESS")
        self.assertEqual([self.variant(pid, EN).status for pid in (again, granting, revoking)], [st.APPROVED, st.REVIEW_REQUIRED, st.APPROVED])

    def test_a_refused_approval_or_revoke_needs_no_lock_and_leaves_no_lock_file_or_folder_behind(self):
        """승인·승인 취소의 거절(승인할 수 없는 상태·승인 상태가 아님)도 잠금 **앞에서** 끝난다 — 깨끗한 데이터 폴더에서 재야 잠금이 만든 폴더·파일이 보인다(독립 검증 Q-5:
        상태 표 시험은 앞 칸의 성공이 폴더를 이미 만들어 두므로 이것을 못 본다). 잠겨 있어도 이 거절이 먼저 나온다(잠금을 기다리지도 않는다)."""
        pid = self.make()                                                            # 시작 전 — 승인할 수도, 승인을 거둘 수도 없다
        before = self.disk()
        calls = (("승인", lambda: self.grant(pid, EN)), ("승인 취소", lambda: self.revoke(pid, EN)))
        for label, call in calls:
            with self.subTest(action=label):
                self.refused(call, "STATUS_TRANSITION_INVALID")
                self.assertEqual(self.disk(), before, "거절당한 호출이 잠금 파일이나 폴더를 남겼다")
        with flow._slot_lock(self.ctx, pid, EN):
            for label, call in calls:
                with self.subTest(action=label + " (잠긴 채)"):
                    self.refused(call, "STATUS_TRANSITION_INVALID")


class LockAgainstSaveTest(EndToEndCase):
    def test_while_a_review_changes_the_slot_a_save_of_the_same_slot_is_refused_with_publish_in_progress(self):
        pid = projects.new_project(self.ctx, fs.TITLE, fs.BODY_MARKDOWN).project_id
        seen = []
        real = br._moved

        def spy(before, now, slot):                                                  # 바뀜 확인은 잠금 안에서 불린다 — 이때 같은 슬롯의 저장을 시도해 본다
            with self.assertRaises(AppError) as caught:
                self.save(pid, EN)
            seen.append(caught.exception.code)
            return real(before, now, slot)

        with mock.patch.object(br, "_moved", spy):
            br.request_review(self.ctx, pid, EN)
        self.assertEqual(seen, ["PUBLISH_IN_PROGRESS"])
        self.assertEqual((self.google.requests, self.journals()), ([], []))


# ---- 명령줄 ----------------------------------------------------------------------------------------------------------------------------------
def blogger_leaf(name):
    """`blogger <name>` 부명령의 파서."""
    parser = cli.build_parser()
    top = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction))
    inner = next(action for action in top.choices["blogger"]._actions if isinstance(action, argparse._SubParsersAction))
    return inner.choices[name]


class CliTest(ReviewCase):
    PROG = "python -m chanceblog_desktop"
    COMMON = {"-h", "--help", "--json", "--data-dir", "--repo", "--verbose", "--debug"}

    def run_cli(self, *argv):
        return fs.ss.run_cli(self.ctx, *argv)

    def next_command(self, out, marker):
        """출력의 '다음' 줄이 알려 준 명령 → 명령줄 인자 목록(앞의 `python -m chanceblog_desktop` 은 뺀다)."""
        line = next(item for item in out.splitlines() if marker in item)
        command = line.split("`")[1] if "`" in line else line.split("다음: ", 1)[1].split("   (")[0]
        self.assertTrue(command.startswith(self.PROG + " "), command)
        return shlex.split(command[len(self.PROG) + 1:])

    def test_review_shows_the_summary_and_the_next_line_and_moves_the_slot(self):
        pid = self.make(title="명령줄 시험 제목")
        code, out, err = self.run_cli("blogger", "review", pid[:8], "영문", "--tags", "에너지, 생활 습관")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Blogger 영문: 검토 중으로 보냈습니다. 상태 검토 중 (REVIEW_REQUIRED)", out)
        self.assertIn("제목: 명령줄 시험 제목", out)
        self.assertIn("라벨: 에너지, 생활 습관 (2개)", out)
        self.assertRegex(out, r"본문: HTML [0-9,]+자")
        self.assertIn(f"다음: {self.PROG} blogger approve {pid[:8]} 영문", out)
        self.assertEqual(self.variant(pid, EN).status, st.REVIEW_REQUIRED)
        self.assertEqual(br.load_summary(self.variant(pid, EN).rendered).labels, ("에너지", "생활 습관"))

    def test_without_labels_the_summary_says_so_and_the_slot_words_all_work(self):
        pid = self.make()
        for word, slot in (("한글", KO), ("ko", KO), ("영문", EN), ("en", EN)):
            with self.subTest(word=word):
                code, out, err = self.run_cli("blogger", "review", pid, word)
                self.assertEqual((code, err), (0, ""), out)
                self.assertIn("라벨: 없음", out)
                self.assertEqual(self.variant(pid, slot).status, st.REVIEW_REQUIRED)

    def test_the_next_line_of_review_is_a_command_that_runs(self):
        pid = self.make()
        _code, out, _err = self.run_cli("blogger", "review", pid, "영문")
        argv = self.next_command(out, "다음:")
        self.assertEqual(argv, ["blogger", "approve", pid[:8], "영문"])
        code, out, err = self.run_cli(*argv)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.variant(pid, EN).status, st.APPROVED)

    def test_approval_shows_the_summary_and_a_save_draft_line_that_parses_with_the_same_labels(self):
        pid = self.make()
        self.run_cli("blogger", "review", pid, "영문", "--tags", "에너지, 생활 습관")
        code, out, err = self.run_cli("blogger", "approve", pid, "영문")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Blogger 영문: 승인했습니다. 상태 승인됨 (APPROVED)", out)
        self.assertIn("제목:", out)
        argv = self.next_command(out, "blogger save-draft")
        self.assertEqual(argv, ["blogger", "save-draft", pid[:8], "영문", "--tags", "에너지,생활 습관", "--yes"])
        args = cli.build_parser().parse_args(argv)                                         # 알려 준 명령이 진짜 명령으로 읽힌다
        self.assertEqual((args.yes, cli.split_list(args.tags)), (True, br.load_summary(self.variant(pid, EN).rendered).labels), "보낼 때 같은 라벨이 된다")
        self.assertIn("보낼 때 따로 준 라벨은 승인 때 읽은 것이 아닙니다", out)

    def test_approval_without_labels_has_no_tags_option_in_the_save_draft_line(self):
        pid = self.make()
        self.run_cli("blogger", "review", pid, "영문")
        _code, out, _err = self.run_cli("blogger", "approve", pid, "영문")
        self.assertEqual(self.next_command(out, "blogger save-draft"), ["blogger", "save-draft", pid[:8], "영문", "--yes"])

    def test_revoke_says_so_and_moves_the_slot_back(self):
        pid = self.make()
        self.run_cli("blogger", "review", pid, "영문")
        self.run_cli("blogger", "approve", pid, "영문")
        code, out, err = self.run_cli("blogger", "revoke", pid, "영문")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("Blogger 영문: 승인을 거뒀습니다(검토 중으로 되돌렸습니다). 상태 검토 중 (REVIEW_REQUIRED)", out)
        self.assertNotIn("save-draft", out)
        self.assertEqual(self.variant(pid, EN).status, st.REVIEW_REQUIRED)

    def test_json_output_has_the_machine_shape(self):
        pid = self.make()
        code, out, err = self.run_cli("--json", "blogger", "review", pid, "한글", "--tags", "가")
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual((data["ok"], data["command"]), (True, "blogger review"))
        self.assertEqual({key: data["data"][key] for key in ("project_id", "slot", "status", "revision")}, {"project_id": pid, "slot": KO, "status": st.REVIEW_REQUIRED, "revision": 1})
        self.assertEqual(sorted(data["data"]["summary"]), ["html_chars", "html_sha256", "labels", "lang", "notes", "title"])
        code, out, err = self.run_cli("--json", "blogger", "approve", pid, "한글")
        self.assertEqual((json.loads(out)["command"], json.loads(out)["data"]["status"]), ("blogger approve", st.APPROVED))
        code, out, err = self.run_cli("--json", "blogger", "revoke", pid, "한글")
        self.assertEqual((json.loads(out)["command"], json.loads(out)["data"]["summary"]), ("blogger revoke", None))

    def test_errors_are_plain_korean_with_a_code_and_the_status_names_with_their_meaning(self):
        pid = self.make()
        with self.nothing_changes():
            code, out, err = self.run_cli("blogger", "approve", pid, "영문")
        self.assertEqual(code, 1)
        for text in ("STATUS_TRANSITION_INVALID", "시작 전 (NOT_STARTED)", "승인됨 (APPROVED)", "하실 일"):
            self.assertIn(text, out + err)
        code, out, err = self.run_cli("blogger", "revoke", "abcd1234", "영문")
        self.assertEqual(code, 1)
        self.assertIn("찾을 수 없습니다", out + err)

    def test_the_three_commands_have_no_confirmation_or_automation_option(self):
        """승인은 사람이 명령을 친 것뿐이다 — `--yes` 같은 자동 확인 인자가 없고(공용 `approve` 와 같다) 쓸 수 있는 옵션은 공통 옵션과 라벨(`--tags`)뿐이다."""
        found = {name: {flag for action in blogger_leaf(name)._actions for flag in action.option_strings} for name in ("review", "approve", "revoke")}
        self.assertEqual(found, {"review": self.COMMON | {"--tags"}, "approve": self.COMMON, "revoke": self.COMMON})
        pid = self.make()
        self.run_cli("blogger", "review", pid, "영문")
        with self.nothing_changes():
            for argv in (("blogger", "approve", pid, "영문", "--yes"), ("blogger", "revoke", pid, "영문", "--yes"), ("blogger", "approve", pid, "영문", "--y"), ("blogger", "review", pid, "영문", "--approve")):
                code, out, err = self.run_cli(*argv)
                self.assertEqual(code, 2, argv)
        self.assertEqual(self.variant(pid, EN).status, st.REVIEW_REQUIRED)

    def test_a_secret_shaped_tag_is_refused_and_shown_nowhere(self):
        token = fs.ss.KEY
        pid = self.make()
        with self.nothing_changes():
            code, out, err = self.run_cli("blogger", "review", pid, "영문", "--tags", f"에너지,{token}")
        self.assertEqual(code, 1)
        self.assertIn("SECRET_SHAPE_FOUND", err)
        sec.assert_no_secret(self, token, out + err, "검토 출력")
        code, out, err = self.run_cli("--json", "blogger", "review", pid, "영문", "--tags", token)
        self.assertEqual(code, 1)
        sec.assert_no_secret(self, token, out + err, "검토 JSON 출력")

    def test_a_secret_in_the_manuscript_is_refused_and_shown_nowhere(self):
        token = fs.ss.KEY
        pid = self.make()
        self.poison(pid, fs.BODY_MARKDOWN + f"\n\n실수로 붙인 {token} 입니다.\n")
        for argv in (("blogger", "review", pid, "영문"), ("--json", "blogger", "review", pid, "영문"), ("--verbose", "blogger", "review", pid, "한글")):
            with self.subTest(argv=argv), self.nothing_changes():
                code, out, err = self.run_cli(*argv)
                self.assertEqual(code, 1)
                self.assertIn("SECRET_SHAPE_FOUND", out + err)
                sec.assert_no_secret(self, token, out + err, "검토 출력")

    def test_the_outputs_of_the_three_commands_hold_no_key_shape(self):
        """세 명령의 출력(글·JSON·오류)에는 키·토큰 모양이 없다 — 글의 제목·라벨·크기만 보이고 본문은 나가지 않는다."""
        from chanceblog_desktop.security import scan
        pid = self.make(title="출력 시험 제목", markdown=fs.BODY_MARKDOWN + "\n\n본문 속 고유한 문장 하나입니다.\n")
        outputs = []
        for argv in (("blogger", "review", pid, "영문", "--tags", "에너지,생활 습관"), ("blogger", "approve", pid, "영문"), ("blogger", "revoke", pid, "영문"), ("--json", "blogger", "review", pid, "한글"),
                     ("--json", "blogger", "approve", pid, "한글"), ("--json", "blogger", "revoke", pid, "한글"), ("blogger", "approve", pid, "영문"), ("blogger", "revoke", pid, "영문", "--verbose")):
            code, out, err = self.run_cli(*argv)
            self.assertIn(code, (0, 1), argv)
            outputs.append(out + err)
        for text in outputs:
            self.assertFalse(scan.scan_secrets(text, "출력"), "출력에 키·토큰 모양이 있다")
            self.assertNotIn("본문 속 고유한 문장", text, "본문은 출력에 나가지 않는다")
        self.assertTrue(any("출력 시험 제목" in text for text in outputs))

    def test_a_wrong_slot_word_or_a_key_in_the_slot_place_is_a_usage_error_that_does_not_repeat_it(self):
        pid = self.make()
        for word in ("일본어", fs.ss.KEY, "영문한글"):
            for command in ("review", "approve", "revoke"):
                with self.subTest(command=command, word=word[:6]), self.nothing_changes():
                    code, out, err = self.run_cli("blogger", command, pid, word)
                    self.assertEqual(code, 2)
                    self.assertNotIn(word, out + err)
                    self.assertIn("입력한 값은 보이지 않습니다", err)

    def test_after_an_approval_the_save_is_still_stopped_by_the_two_gates_when_every_switch_is_closed(self):
        pid = self.make()
        self.run_cli("blogger", "review", pid, "영문")
        self.run_cli("blogger", "approve", pid, "영문")
        with self.nothing_changes():
            code, out, err = self.run_cli("blogger", "save-draft", pid, "영문", "--yes")
        self.assertEqual(code, 1)
        self.assertTrue("EXTERNAL_WRITE_DISABLED" in err or "NETWORK_DISABLED" in err, err)
        self.assertEqual(self.variant(pid, EN).status, st.APPROVED)

    def test_the_blogger_help_names_the_review_path(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["blogger", "--help"])
        text = out.getvalue()
        for word in ("review", "approve", "revoke", "blogger review 글번호 영문", "스위치가 꺼져 있어도 됩니다"):
            self.assertIn(word, text)
        self.assertNotIn("publish", text.replace("not publish", ""), "공개 명령은 없다")

    def test_the_conversion_notes_are_shown_in_the_review_and_approval_output(self):
        """허용한 호스트 밖의 인터넷 사진이 든 글에는 승인 전에 읽어야 할 알림이 있다 — 검토·승인 출력에 '참고:' 줄로 나온다(독립 검증 Q-4 — 알림 줄을 빼 먹는 변이를 잡는다)."""
        other_host = "https://images.example.invalid/a.png"
        pid = self.make(title="알림 시험", markdown=fs.BODY_MARKDOWN + "\n\n![그 밖](" + other_host + ")\n")
        for argv in (("blogger", "review", pid, "영문"), ("blogger", "approve", pid, "영문")):
            with self.subTest(command=argv[1]):
                code, out, err = self.run_cli(*argv)
                self.assertEqual((code, err), (0, ""), out)
                self.assertRegex(out, r"(?m)^  참고: .*허용한 사진 주소가 아니라서")
        plain = self.make(title="알림 없는 글")
        code, out, err = self.run_cli("blogger", "review", plain, "영문")
        self.assertEqual((code, err), (0, ""), out)
        self.assertNotIn("참고:", out, "알림이 없는 글에는 '참고:' 줄이 없다")

    def test_the_save_draft_line_the_approval_shows_reads_back_to_the_same_labels_or_asks_you_to_give_them_yourself(self):
        """승인 뒤에 알려 주는 `save-draft` 명령을 **그대로 명령줄 파서에 넣어 본다**(독립 검증 Q-12·N-2): `--tags` 가 적혀 있으면 읽혀서 같은 라벨이 되고, 적혀 있지 않으면 '직접 주세요' 가 있다.
        하이픈으로 시작하는 라벨(`-테스트`·`--yes`·`-x`)을 큰따옴표로만 감싸 적으면 파서가 옵션으로 읽어 '값이 필요합니다' 로 거절한다 — 그래서 그런 라벨은 명령에 적지 않는다."""
        samples = ((("에너지",), True), (("에너지", "생활 습관"), True), (("C-3PO", "a-b"), True),
                   (("-테스트", "에너지"), False), (("에너지", "-테스트"), False), (("--yes",), False), (("-x",), False), (("-",), False),
                   (('5" 모니터',), False), (("$HOME",), False))
        for number, (labels, in_command) in enumerate(samples):
            with self.subTest(labels=labels):
                pid = self.make(title=f"파서 시험 {number}")
                code, out, err = self.run_cli("blogger", "review", pid, "영문", "--tags=" + ",".join(labels))      # 등호 꼴 — 하이픈으로 시작하는 값도 파서가 받는다
                self.assertEqual((code, err), (0, ""), out)
                code, out, err = self.run_cli("blogger", "approve", pid, "영문")
                self.assertEqual((code, err), (0, ""), out)
                argv = self.next_command(out, "blogger save-draft")
                args = cli.build_parser().parse_args(argv)                          # 알려 준 명령이 진짜 명령으로 읽힌다 — 하이픈 라벨이 적혀 있으면 여기서 '값이 필요합니다'
                reviewed = br.load_summary(self.variant(pid, EN).rendered).labels
                self.assertEqual(reviewed, labels, "검토 때 준 라벨이 그대로 요약에 있다")
                if in_command:
                    self.assertIn("--tags", argv)
                    self.assertEqual(cli.split_list(args.tags), reviewed, "보낼 때 같은 라벨이 된다")
                else:
                    self.assertNotIn("--tags", argv)
                    self.assertIsNone(args.tags)
                    self.assertIn("직접 주세요", out)


class FormatTest(unittest.TestCase):
    def test_the_slot_words_of_the_output_are_the_ones_the_commands_take(self):
        for slot, word in flow.SLOT_NAME.items():
            self.assertEqual(fmt.blogger_word(slot), word)
            self.assertIn(word, cli.BLOGGER_SLOT_CHOICES)

    def test_the_tags_option_quotes_labels_that_have_spaces_and_is_empty_without_labels(self):
        self.assertEqual(fmt.blogger_tags_option(br.BloggerSummary("ko", "제목", ("에너지", "생활 습관"), "ab" * 32, 5)), ' --tags "에너지,생활 습관"')
        self.assertEqual(fmt.blogger_tags_option(br.BloggerSummary("ko", "제목", (), "ab" * 32, 5)), "")
        for label in ("C-3PO", "v1.2 (beta)", "a/b", "a_b", "에너지 절약: 둘"):
            with self.subTest(safe=label):
                self.assertEqual(fmt.blogger_tags_option(br.BloggerSummary("ko", "제목", (label,), "ab" * 32, 5)), f' --tags "{label}"')

    def test_a_label_a_shell_could_expand_or_split_is_not_put_in_the_command_and_the_line_says_so(self):
        """셸(PowerShell 은 큰따옴표 안에서도 달러 변수를 푼다)이 풀거나 끊는 글자가 든 라벨은 명령에 적지 않고 '직접 주세요' 라고 알린다."""
        for label in ('5" 모니터', "$HOME", "$(1+1)", "`x", "%PATH%", "a&b", "a;b", "a|b", "역슬래시\\포함", "작은'따옴표", "느낌표!", "별*표", "물음표?"):
            with self.subTest(label=label):
                summary = br.BloggerSummary("ko", "제목", ("에너지", label), "ab" * 32, 5)
                self.assertIsNone(fmt.blogger_tags_option(summary))
                lines = fmt.blogger_approval_lines(br.BloggerApprovalResult("p" * 32, EN, st.APPROVED, summary), "승인했습니다.")
                command = next(line for line in lines if "blogger save-draft" in line)
                self.assertNotIn("--tags", command)
                self.assertTrue(any("직접 주세요" in line for line in lines))

    def test_a_label_that_starts_with_a_hyphen_is_not_put_in_the_command_because_the_parser_would_read_it_as_an_option(self):
        """`--tags "-테스트"` 는 명령줄 파서가 옵션으로 읽어 '값이 필요합니다' 로 거절한다(독립 검증 Q-12·N-2) — 하이픈으로 시작하는 라벨이 하나라도 있으면 명령에 적지 않고 '직접 주세요' 라고 알린다.
        하이픈이 가운데·끝에 있거나 띄어쓰기 뒤에 있는 라벨은 라벨의 첫 글자가 아니므로 그대로 적는다."""
        for labels in (("-테스트",), ("--yes",), ("-x",), ("-",), ("-테스트", "에너지"), ("에너지", "-테스트"), ("에너지", "--yes", "생활")):
            with self.subTest(hyphen_first=labels):
                summary = br.BloggerSummary("ko", "제목", labels, "ab" * 32, 5)
                self.assertIsNone(fmt.blogger_tags_option(summary))
                lines = fmt.blogger_approval_lines(br.BloggerApprovalResult("p" * 32, EN, st.APPROVED, summary), "승인했습니다.")
                command = next(line for line in lines if "blogger save-draft" in line)
                self.assertNotIn("--tags", command)
                self.assertTrue(any("직접 주세요" in line and "하이픈" in line for line in lines), "하이픈 때문에 적지 않았다는 말이 있다")
        for labels in (("a-b",), ("C-3PO", "에너지-"), ("에너지 -테스트",), ("에너지", "a --yes")):
            with self.subTest(hyphen_inside=labels):
                summary = br.BloggerSummary("ko", "제목", labels, "ab" * 32, 5)
                self.assertEqual(fmt.blogger_tags_option(summary), ' --tags "' + ",".join(labels) + '"')


# ---- 6) 키·토큰 모양(숨은 글자 포함)과 이 PC 경로 ----------------------------------------------------------------------------------------------
HIDDEN = (("VT", 0x0B), ("FS", 0x1C), ("DEL", 0x7F), ("PUA", 0xE000), ("ZWSP", 0x200B), ("FF", 0x0C), ("BEL", 0x07))        # 변환기가 지우는 글자(제어 글자·사용자 지정 영역)와 HTML 에 남는 글자(ZWSP) — SECSEP2 의 표(`test_security_glue_eyes.BLOGGER_HIDDEN`)와 같은 일곱
CONTROL_CODES = frozenset({0x0B, 0x1C, 0x7F, 0x0C, 0x07})                                                                # 라벨·제목 정리 함수가 지우거나 거절하는 제어 글자(사용자 지정 영역·ZWSP 는 남는다)
PLACES = ("leading", "both", "split")                                                                                     # 앞붙임 · 양쪽 붙임 · 키 속 쪼갬 — 자리 셋
REFUSALS = ("SECRET_SHAPE_FOUND", "SECRET_IN_TEXT_BLOCKED", "CONTENT_INVALID", "CHECK_FAILED")


def shapes():
    """(이름, 앞 낱말, 키) — 여섯 유형 여덟 + 엔진 전용 열넷, 모두 실행할 때 조각을 이어 붙여 만든다(소스에 키 모양이 한 덩어리로 없다). SECSEP2 시험의 표와 같은 스물두 모양."""
    hexa = "0123456789abcdef"
    return (
        ("aws", "", S.aws()), ("aws-ASIA", "", S.aws("ASIA", 16, 11)), ("github", "", S.github()), ("github_pat", "", S.github_pat(40, 3)), ("google", "", S.google()), ("jwt", "", S.jwt()),
        ("ya29", "", S.ya29(40, 6)), ("bearer", "Bearer ", S.bearer_value()), ("slack", "", "xo" + "xb-" + "1234567890-" + S.body(24, S.ALNUM)), ("openai", "", "sk-" + "proj-" + S.body(40, S.B64URL)),
        ("anthropic", "", "sk-" + "ant-" + "api03" + "-" + S.body(40, S.B64URL)), ("stripe", "", "sk_" + "live_" + S.body(28, S.ALNUM)), ("gitlab", "", "gl" + "pat-" + S.body(24, S.B64URL)),
        ("npm", "", "npm_" + S.body(36, S.ALNUM)), ("hf", "", "hf_" + S.body(36, S.ALNUM)), ("groq", "", "gs" + "k_" + S.body(46, S.ALNUM, 5)), ("nvidia", "", "nv" + "api-" + "A1" + S.body(48, S.B64URL, 8)),
        ("sendgrid", "", "S" + "G." + S.body(22, S.B64URL, 1) + "." + S.body(43, S.B64URL, 2)), ("slack-xapp", "", "xa" + "pp-1-" + S.body(10, S.UPPER_DIGITS, 2) + "-" + "1234567890" + "-" + S.body(34, S.ALNUM, 7)),
        ("stripe-rk", "", "rk" + "_live_" + S.body(30, S.ALNUM, 12)), ("replicate", "", "r8" + "_" + S.body(37, S.ALNUM, 15)), ("digitalocean", "", "do" + "p_v1_" + "".join(hexa[(i * 7 + 3) % 16] for i in range(64))),
    )


def place(lead, token, ch, where):
    """키(`lead + token`)를 숨은 글자 `ch` 와 영숫자 낱말로 붙이거나 키 속을 쪼갠 글."""
    half = len(token) // 2
    return {"leading": "word" + ch + lead + token, "both": "word" + ch + lead + token + ch + "next", "split": lead + token[:half] + ch + token[half:]}[where]


class SecretsTest(ReviewCase):
    def clean_everywhere(self, error, token):
        """거절 오류가 보여 주는 모든 글(문구·하실 일·세부·칸 값·참고·기록용 줄)에 키의 연속 여섯 글자가 없다."""
        shown = error.rendered()
        text = " ".join([shown.message, shown.action, str(error.detail), repr(error.slots), " ".join(getattr(error, "notes", ())), error.log_line()])
        return not S.leaked(text, token, 6)

    def sweep(self, label, make_call, picked, should_refuse=lambda hidden_code, where: True):
        """모양 × 숨은 글자 일곱 × 자리 셋을 모두 돌린다 — 거절돼야 하는 표본이 통과하거나 오류 출력에 키가 있으면 모아서 알린다(실패 출력에도 키를 찍지 않는다)."""
        problems, refused, checked = [], 0, 0
        for name, lead, token in picked:
            for hidden_name, code in HIDDEN:
                for where in PLACES:
                    piece = place(lead, token, chr(code), where)
                    checked += 1
                    try:
                        make_call(piece)
                    except AppError as error:
                        refused += 1
                        if error.code not in REFUSALS:
                            problems.append((name, hidden_name, where, "다른 오류 " + error.code))
                        elif not self.clean_everywhere(error, token):
                            problems.append((name, hidden_name, where, "오류 출력에 키가 있다"))
                    else:
                        if should_refuse(code, where):
                            problems.append((name, hidden_name, where, "통과"))
        self.assertGreater(checked, 100, label)
        self.assertEqual(problems, [], f"{label}: {len(problems)}건 — 통과했거나 오류 출력에 키가 보였다(표본 {checked}개 중 거절 {refused}개)")
        return checked, refused

    def test_a_key_in_the_text_in_any_hidden_form_stops_the_review_and_nothing_is_written(self):
        pid = self.make()
        before = self.disk()

        def call(piece):
            self.poison(pid, markdown=fs.BODY_MARKDOWN + "\n\n값은 " + piece + " 입니다\n")
            return self.review(pid, EN)

        checked, _refused = self.sweep("본문", call, shapes())
        self.assertGreaterEqual(checked, 22 * 7 * 3)
        for slot in (EN, KO):
            variant = self.variant(pid, slot)
            self.assertEqual((variant.status, variant.rendered, variant.rendered_revision), (st.NOT_STARTED, "", None), "거절된 검토는 렌더링 칸에 아무것도 쓰지 않았다")
        self.assertEqual(self.disk(), before, "파일도 폴더도 만들지 않았다(작업 로그·잠금 포함)")

    def test_a_key_in_the_title_in_any_hidden_form_stops_the_review_and_nothing_is_written(self):
        pid = self.make()
        before = self.disk()

        def call(piece):
            self.poison(pid, title="제목 " + piece)
            return self.review(pid, EN)

        self.sweep("제목", call, shapes()[:8])
        self.assertEqual((self.variant(pid, EN).status, self.variant(pid, EN).rendered), (st.NOT_STARTED, ""))
        self.assertEqual(self.disk(), before)

    def test_a_key_in_the_tags_in_any_hidden_form_stops_the_review_and_nothing_is_written(self):
        """라벨 정리 함수는 제어 글자를 공백으로 바꾼다 — 키를 제어 글자로 쪼갠 모양은 조각 둘이 되어 키가 아니므로 통과해도 된다(저장되는 라벨에 키가 없다). 그 밖의 모양은 모두 거절된다."""
        pid = self.make()
        before = self.disk()
        outcomes = []

        def call(piece):
            result = self.review(pid, EN, tags=("에너지", piece))
            outcomes.append(result.labels)
            return result

        self.sweep("태그", call, shapes()[:8], should_refuse=lambda code, where: not (where == "split" and code in CONTROL_CODES))
        for labels in outcomes:                                                                                           # 통과한 것(제어 글자로 쪼갠 키)의 저장된 라벨에는 키가 한 덩어리로 없다
            for _name, _lead, token in shapes()[:8]:
                self.assertFalse(any(token in label for label in labels))
        self.assertEqual(self.disk()[0], before[0], "어느 길로도 파일이 새로 생기지 않았다(잠금 파일은 끝나면 지워진다)")

    def test_a_secret_shaped_tag_is_refused_before_the_store_is_even_opened(self):
        """입력 칸(태그)은 저장소를 열기 전에 거른다 — 없는 글 번호여도 키 모양이 먼저 거절되고, 저장소 폴더도 만들어지지 않는다."""
        token = fs.ss.KEY
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            ctx = fs.ss.make_ctx(Path(tmp), repo=None, clock=fs.ss.Clock())
            self.assertFalse(Path(ctx.workspace.root).exists())
            for call in (lambda: br.request_review(ctx, "abcd1234", EN, tags=("에너지", token)), lambda: br.preview_blogger(ctx, "abcd1234", EN, tags=(token,))):
                error = self.refused(call, "SECRET_SHAPE_FOUND")
                self.assertIn("태그", error.slots["위치"])
                self.assertTrue(self.clean_everywhere(error, token))
            self.assertFalse(Path(ctx.workspace.root).exists(), "저장소 폴더를 만들지 않았다")

    def test_plain_texts_that_only_look_a_little_like_keys_pass_both_eyes(self):
        plain = ("에너지를 아끼는 작은 습관은 매일 조금씩 실천할 때 가장 오래 갑니다.", "Small habits that save energy add up when you repeat them every day.", "the token of appreciation and the key to a good habit",
                 "task-oriented sk-ills and ghp stands for nothing here", "회의는 12:30 이고 전화는 010-1234-5678 입니다", "commit " + "0123456789abcdef" * 2 + "01234567")
        for index, text in enumerate(plain):
            with self.subTest(text=text[:20]):
                pid = self.make(title=f"평범한 글 {index}", markdown=fs.BODY_MARKDOWN + f"\n\n{text}\n")
                self.assertEqual(self.review(pid, EN, tags=("에너지", "생활 습관")).status, st.REVIEW_REQUIRED)


class LocalPathTest(ReviewCase):
    def test_a_local_folder_path_in_the_text_the_title_or_a_tag_stops_the_review_with_check_failed(self):
        root = str(self.ctx.workspace.root)
        for place_name, path in (("데이터 폴더", root), ("사용자 폴더", "C:\\Users\\someone\\Documents\\초안.txt"), ("작업 폴더 슬래시", "C:/Users/someone/Desktop/a.png")):
            with self.subTest(path=place_name):
                pid = self.make(title=f"경로 시험 {place_name}")
                self.poison(pid, markdown=fs.BODY_MARKDOWN + f"\n\n내 폴더는 {path} 입니다\n")
                with self.nothing_changes():
                    error = self.refused(lambda: self.review(pid, EN), "CHECK_FAILED")
                shown = error.rendered()
                self.assertIn("LOCAL_PATH", shown.message + str(error.slots) + str(error.detail))
                self.assertNotIn("someone", shown.message + shown.action + str(error.detail) + repr(error.slots), "오류에 폴더 경로를 되풀이하지 않는다")
        title_pid = self.make(title="제목 경로 시험")
        self.poison(title_pid, title="C:\\Users\\someone\\제목")
        with self.nothing_changes():
            self.refused(lambda: self.review(title_pid, EN), "CHECK_FAILED")
        tag_pid = self.make(title="라벨 경로 시험")
        with self.nothing_changes():
            self.refused(lambda: self.review(tag_pid, EN, tags=("C:\\Users\\someone\\a",)), "CHECK_FAILED")

    def test_a_path_that_appears_after_the_review_without_a_new_revision_is_not_approved(self):
        pid = self.make()
        self.review(pid, EN)
        self.poison(pid, markdown=fs.BODY_MARKDOWN + "\n\n내 폴더는 C:\\Users\\someone\\Documents 입니다\n")
        with self.nothing_changes():
            self.refused(lambda: self.grant(pid, EN), "CHECK_FAILED")

    def test_markup_the_converter_would_not_keep_but_the_gate_forbids_stops_the_review(self):
        """원고 속 위험한 표기(예: 원고에 직접 쓴 HTML 태그·`javascript:` 주소)는 보내기 직전과 같은 검사가 거절한다."""
        for index, text in enumerate(("<script>alert(1)</script>", "[눌러](javascript:alert(1))")):
            with self.subTest(text=text[:12]):
                pid = self.make(title=f"위험한 표기 {index}")
                self.poison(pid, markdown=fs.BODY_MARKDOWN + f"\n\n{text}\n")
                with self.nothing_changes():
                    self.refused(lambda: self.review(pid, EN), "CHECK_FAILED")


class LockRaceTest(ReviewCase):
    """잠금을 기다리는 사이 다른 작업이 글을 바꿔 놓은 경우 — 잠금 안에서 **다시 읽어** 다시 확인한다(거절을 잠금 앞에서만 하면 이 틈이 열린다)."""

    def between(self, change):
        """`_slot_lock` 을 잡기 직전에 `change(글번호)` 가 불리게 하는 바꿔 끼우기 — 잠금을 기다리는 사이 다른 작업이 끝난 것을 흉내 낸다(저장은 잠금을 쥔 채 상태를 바꾸므로 우리가 잠금을 잡을 때 이미 끝나 있다)."""
        real, done = br._slot_lock, []

        @contextlib.contextmanager
        def late(ctx, project_id, slot):
            if not done:                                                            # 한 번만 — `change` 가 이 모듈의 다른 함수(잠금을 잡는다)를 불러도 되돌아 불리지 않게
                done.append(True)
                change(project_id)
            with real(ctx, project_id, slot) as lock:
                yield lock

        return mock.patch.object(br, "_slot_lock", late)

    def force_sent(self, pid):
        """그 사이 저장이 끝나 초안 저장됨이 된 것으로 만든다(검토 중에서 시작했으면 승인을 거쳐 한 칸씩)."""
        with self.ctx.store() as store:
            project = store.load(pid)
            if project.variant(EN).status == st.REVIEW_REQUIRED:
                project.transition(EN, st.APPROVED)
            project.transition(EN, st.DRAFT_SAVED, remote_id="1234567890")
            store.save(project)

    def stored(self, pid):
        with self.ctx.store() as store:
            return store.load(pid)

    def test_a_save_that_finishes_while_a_revoke_waits_for_the_lock_is_not_undone_by_the_revoke(self):
        """모델의 이동표는 초안 저장됨 → 검토 중을 허용한다 — 잠금 안에서 상태를 다시 확인하지 않으면 방금 Blogger 에 보낸 글이 '검토 중' 으로 되돌아간다."""
        pid = self.make()
        self.put_state(pid, EN, st.APPROVED)
        with self.between(self.force_sent):
            error = self.refused(lambda: self.revoke(pid, EN), "STATUS_TRANSITION_INVALID")
        self.assertEqual(error.slots["현재 상태"], st.DRAFT_SAVED)
        variant = self.variant(pid, EN)
        self.assertEqual((variant.status, variant.remote_id), (st.DRAFT_SAVED, "1234567890"))

    def test_a_save_that_finishes_while_an_approval_or_a_review_waits_for_the_lock_is_not_touched(self):
        for label, action, prepare in (("승인", self.grant, st.REVIEW_REQUIRED), ("검토", self.review, st.APPROVED)):
            with self.subTest(action=label):
                pid = self.make(title=f"기다리는 사이 {label}")
                self.put_state(pid, EN, prepare)
                with self.between(self.force_sent):
                    self.refused(lambda: action(pid, EN), "STATUS_TRANSITION_INVALID")
                self.assertEqual(self.variant(pid, EN).status, st.DRAFT_SAVED)

    def test_a_manuscript_edited_while_the_review_waits_for_the_lock_is_reviewed_in_its_new_form(self):
        """잠금 안에서 다시 읽은 가장 새 글로 다시 만든다 — 낡은 글로 요약을 만들거나 낡은 판으로 저장하지 않는다(`STORE_CONFLICT` 없음). 검토 때 준 라벨도 다시 만들 때 잃지 않는다(독립 검증 Q-2 — 라벨을 비우는 변이를 잡는다)."""
        pid = self.make()
        with self.between(lambda pid_: projects.edit_project(self.ctx, pid_, markdown=SECOND_BODY)):
            result = self.review(pid, EN, tags=("에너지",))
        self.assertEqual((result.status, result.revision), (st.REVIEW_REQUIRED, 2))
        self.assertEqual(result.labels, ("에너지",), "잠금 안 다시 계산이 검토 때 준 라벨을 잃지 않는다")
        self.assertEqual(br.load_summary(self.variant(pid, EN).rendered).labels, ("에너지",), "저장된 요약에도 같은 라벨이 남는다")
        post = render.render_blogger_post(self.stored(pid), "en", tags=("에너지",))
        self.assertEqual(result.summary.html_sha256, hashlib.sha256(post.html.encode("utf-8")).hexdigest(), "요약은 고친 뒤의 글로 만든 것이다")
        self.assertEqual(self.variant(pid, EN).rendered_revision, 2)
        approved = self.grant(pid, EN)
        self.assertEqual((approved.status, approved.summary.labels), (st.APPROVED, ("에너지",)), "승인한 요약에도 검토 때 준 라벨이 그대로 있다")

    def test_a_re_review_with_other_labels_that_finishes_while_the_approval_waits_is_approved_as_the_new_rendering_not_the_old_one(self):
        """상태·판이 그대로여도 렌더링 칸이 바뀌었으면(그 사이 다른 라벨로 다시 검토) 앞에서 검증한 요약을 믿지 않고 새 렌더링으로 다시 검증한다 — 승인은 검증한 바로 그 렌더링에만 간다."""
        pid = self.make()
        self.review(pid, EN, tags=("옛 라벨",))
        with self.between(lambda pid_: self.review(pid_, EN, tags=("새 라벨",))):
            result = self.grant(pid, EN)
        stored = br.load_summary(self.variant(pid, EN).rendered)
        self.assertEqual((result.status, result.summary, stored.labels), (st.APPROVED, stored, ("새 라벨",)), "승인한 요약과 저장된 렌더링이 같은 것이다")

    def test_a_manuscript_edited_while_the_approval_waits_for_the_lock_is_not_approved(self):
        pid = self.make()
        self.review(pid, EN)
        with self.between(lambda pid_: projects.edit_project(self.ctx, pid_, markdown=SECOND_BODY)):
            self.refused(lambda: self.grant(pid, EN), "STATUS_TRANSITION_INVALID")
        self.assertEqual(self.variant(pid, EN).status, st.DRAFT_GENERATED, "고쳤으니 '렌더링 만듦' 으로 돌아가 있다 — 다시 검토해야 한다")


class LocalPathsOfTheContextTest(ReviewCase):
    def test_the_paths_the_context_names_are_checked_even_when_they_do_not_look_like_a_user_folder(self):
        """`ctx.local_paths()`(데이터 폴더·연결한 저장소)는 일반 사용자 폴더 모양이 아니어도 글에 들어가면 막는다 — 검사에 그 목록을 건네는 줄이 빠지면 이 시험이 빨개진다(윈도·리눅스 모두)."""
        from chanceblog_desktop.service.context import Context
        marker = "Z:\\비공개폴더\\글모음\\원본"
        pid = self.make()
        self.poison(pid, markdown=fs.BODY_MARKDOWN + f"\n\n저장 위치는 {marker} 입니다\n")
        self.assertEqual(br.preview_blogger(self.ctx, pid, EN).status, st.NOT_STARTED, "목록에 없으면 흔한 사용자 폴더 모양이 아니라서 통과한다(이 시험의 전제)")
        with mock.patch.object(Context, "local_paths", lambda ctx: (marker,)):
            with self.nothing_changes():
                error = self.refused(lambda: self.review(pid, EN), "CHECK_FAILED")
            self.assertIn("LOCAL_PATH", str(error.slots) + str(error.detail))
            with self.nothing_changes():
                self.refused(lambda: br.preview_blogger(self.ctx, pid, EN), "CHECK_FAILED")


# ---- 7) 접속 0 ---------------------------------------------------------------------------------------------------------------------------
class ConnectionZeroTest(ReviewCase):
    def test_every_function_and_every_command_runs_with_no_outgoing_call_and_asks_no_gate(self):
        pid, other = self.make(), self.make(title="둘째 글")
        asked = []

        def forbid(name):
            def gate(*args, **kwargs):
                asked.append(name)
                raise AssertionError(f"{name} 관문을 불렀다")
            return gate

        wire = og.Tripwire()
        with wire, mock.patch.object(capabilities, "require_net", forbid("require_net")), mock.patch.object(capabilities, "require_external_write", forbid("require_external_write")):
            self.assertEqual(br.preview_blogger(self.ctx, pid, EN, tags=("가",)).status, st.NOT_STARTED)
            self.assertEqual(br.request_review(self.ctx, pid, EN).status, st.REVIEW_REQUIRED)
            self.assertEqual(br.read_review(self.ctx.reading_only(), pid, EN).status, st.REVIEW_REQUIRED)
            self.assertEqual(br.grant_approval(self.ctx, pid, EN).status, st.APPROVED)
            self.assertEqual(br.revoke_approval(self.ctx, pid, EN).status, st.REVIEW_REQUIRED)
            for argv in (("blogger", "review", other, "한글"), ("blogger", "approve", other, "한글"), ("blogger", "revoke", other, "한글")):
                code, out, err = fs.ss.run_cli(self.ctx, *argv)
                self.assertEqual((code, err), (0, ""), (argv, out))
        self.assertEqual((wire.calls, asked), ([], []), "접속·하위 프로세스·접속 관문 호출이 0 이어야 한다")
        self.assertEqual(capabilities.open_switch_names(), (), "스위치는 시험 내내 모두 닫혀 있었다")


class CleanInterpreterTest(unittest.TestCase):
    """결정 2 — 새 모듈과 새 명령 길도 앱을 시작할 때 접속 부품을 불러오지 않는다(깨끗한 인터프리터에서 확인한다 — `test_blogger_ready` 의 같은 시험을 새 길로 넓혔다)."""

    NAMES = ("ssl", "_ssl", "http.client", "chanceblog_desktop.net.client", "chanceblog_desktop.service.blogger_flow", "chanceblog_desktop.net.loopback")

    def run_clean(self, code):
        done = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", code], capture_output=True, text=True, encoding="utf-8", cwd=str(fs.ss.ROOT), timeout=180,
                              env=dict(os.environ, PYTHONPATH="", PYTHONDONTWRITEBYTECODE="1"), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        return json.loads(done.stdout.strip().splitlines()[-1])

    def test_importing_the_new_module_and_the_command_line_loads_none_of_the_six_names(self):
        code = ("import json, sys\nsys.path.insert(0, %r)\nimport chanceblog_desktop.service.blogger_review, chanceblog_desktop.service.cli, chanceblog_desktop.service.wiring, chanceblog_desktop.service.doctor\n"
                "print(json.dumps([name for name in %r if name in sys.modules]))\n" % (str(fs.ss.ROOT / "src"), self.NAMES))
        self.assertEqual(self.run_clean(code), [], "새 모듈을 가져오는 순간 접속 부품·Blogger 흐름·창구를 불러오지 않는다")

    def test_importing_the_new_module_alone_does_not_even_load_the_socket_module(self):
        code = "import json, sys\nsys.path.insert(0, %r)\nimport chanceblog_desktop.service.blogger_review\nprint(json.dumps([name for name in ('socket', 'ssl', 'http.client', 'urllib.request') if name in sys.modules]))\n" % str(fs.ss.ROOT / "src")
        self.assertEqual(self.run_clean(code), [], "맨 위 import 가 소켓 모듈도 끌어오지 않는다")

    def test_running_the_three_commands_still_loads_no_tls_or_http_client_or_connection_frame(self):
        """명령을 실제로 돌리면(함수 안에서 늦게 가져온 `blogger_flow` 가 `net.loopback` → `socket` 을 불러도) TLS·HTTP 클라이언트·접속 틀(`net.client`)은 한 번도 불러오지 않는다."""
        code = ("import io, json, sys, tempfile\nsys.path.insert(0, %r)\nfrom chanceblog_desktop.service import cli, projects\nfrom chanceblog_desktop.service.context import make_context\n"
                "with tempfile.TemporaryDirectory() as tmp:\n    ctx = make_context(data_dir=tmp + '/data', env={})\n    pid = projects.new_project(ctx, '시험 글', '본문입니다. ' * 40).project_id\n"
                "    for argv in (['blogger', 'review', pid, '영문'], ['blogger', 'approve', pid, '영문'], ['blogger', 'revoke', pid, '영문']):\n"
                "        out, err = io.StringIO(), io.StringIO()\n        code = cli.main(argv, out=out, err=err, ctx=ctx, env={})\n        assert code == 0, (argv, code, err.getvalue()[-300:])\n"
                "print(json.dumps([name for name in ('ssl', '_ssl', 'http.client', 'chanceblog_desktop.net.client') if name in sys.modules]))\n" % str(fs.ss.ROOT / "src"))
        self.assertEqual(self.run_clean(code), [])


# ---- 소스 규칙 ---------------------------------------------------------------------------------------------------------------------------
class SourceRulesTest(unittest.TestCase):
    CLI_SOURCE = SRC / "service" / "cli.py"
    BANNED = {"socket", "ssl", "http", "urllib", "subprocess", "webbrowser", "ctypes", "asyncio", "blogger_flow", "loopback", "net", "capabilities", "external", "wiring", "publish", "quota", "connections"}
    SERVICE_CALLS = {"refuse_secret_shapes", "text_of", "render.clean_labels", "render.render_blogger_post", "resolve_id", "PublishLock", "flow.slot_key", "flow.check_post", "st.can_transition"}
    FLOW_NAMES = {"slot_key", "SLOT_LANG", "check_post"}
    PUBLIC = ["grant_approval", "preview_blogger", "read_review", "request_review", "revoke_approval"]

    @classmethod
    def setUpClass(cls):
        cls.tree = ast.parse(REVIEW_SOURCE.read_text(encoding="utf-8"))

    @staticmethod
    def dotted(node):
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_flow":
            return "flow"
        if isinstance(node, ast.Attribute):
            base = SourceRulesTest.dotted(node.value)
            return f"{base}.{node.attr}" if base else ""
        return ""

    def test_nothing_of_the_connection_parts_the_gates_or_the_flow_is_imported_at_the_top(self):
        for node in self.tree.body:
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""] + [alias.name for alias in node.names]
            for name in names:
                self.assertFalse(set(name.split(".")) & self.BANNED, f"맨 위에서 가져오면 안 되는 것: {name}")

    def test_the_only_import_inside_a_function_is_the_flow_inside_the_flow_helper(self):
        found = []
        for function in ast.walk(self.tree):
            if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for node in ast.walk(function):
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        found.append((function.name, ast.unparse(node)))
        self.assertEqual(found, [("_flow", "from . import blogger_flow")])

    def test_the_module_never_names_a_gate_or_the_switches(self):
        names = {node.id for node in ast.walk(self.tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(self.tree) if isinstance(node, ast.Attribute)}
        for word in ("require_net", "require_external_write", "require_update_apply", "require_local_ocr", "capabilities", "external_write_enabled", "NetClient", "NetError", "make_blogger_adapter"):
            self.assertNotIn(word, names)

    def test_it_calls_exactly_these_nine_service_functions_and_names_exactly_three_things_of_the_flow(self):
        calls, flow_names = set(), set()
        roots = {"render", "st", "flow", "refuse_secret_shapes", "text_of", "resolve_id", "PublishLock"}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                name = self.dotted(node.func)
                if name.split(".")[0] in roots:
                    calls.add(name)
            if isinstance(node, ast.Attribute) and self.dotted(node.value) == "flow":
                flow_names.add(node.attr)
        self.assertEqual(calls, self.SERVICE_CALLS)
        self.assertEqual(len(calls), 9)
        self.assertEqual(flow_names, self.FLOW_NAMES)

    def test_the_public_functions_are_exactly_the_five_the_screen_will_call(self):
        public = sorted(node.name for node in self.tree.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_") and node.name not in ("dump_summary", "load_summary"))
        self.assertEqual(public, self.PUBLIC)
        self.assertEqual(sorted(br.__all__), sorted(self.PUBLIC + ["BloggerApprovalResult", "BloggerPreview", "BloggerReviewResult", "BloggerSummary", "dump_summary", "load_summary"]))

    def test_the_module_swallows_no_error_and_writes_no_file_itself(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ExceptHandler):
                self.assertFalse(all(isinstance(item, ast.Pass) for item in node.body), "본문이 pass 뿐인 except")
        names = {node.id for node in ast.walk(self.tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(self.tree) if isinstance(node, ast.Attribute)}
        for word in ("write_text", "write_bytes", "open", "replace", "unlink", "mkdir", "suppress", "subprocess", "socket", "Popen", "system"):
            self.assertNotIn(word, names)

    def test_the_command_functions_ask_no_gate_and_do_not_call_the_flow_helper(self):
        tree = ast.parse(self.CLI_SOURCE.read_text(encoding="utf-8"))
        for name in ("cmd_blogger_review", "cmd_blogger_approve", "cmd_blogger_revoke"):
            function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
            text = ast.unparse(function)
            with self.subTest(command=name):
                self.assertNotIn("require_", text)
                self.assertNotIn("_blogger_flow", text)
                self.assertIn("_blogger_review()", text)

    def test_the_lock_folder_constant_is_the_flow_journal_folder_and_the_slot_words_are_the_flows(self):
        self.assertEqual(br.LOCK_FOLDER, flow.JOURNAL_FOLDER)
        self.assertEqual(flow.SLOT_LANG, {"blogger_en": "en", "blogger_ko": "ko"})
        self.assertEqual(set(flow.SLOT_NAME), {EN, KO})


# ---- 15) 공용 검토 서비스와 화면 표는 그대로다 --------------------------------------------------------------------------------------------------
class SharedReviewUnchangedTest(ReviewCase):
    def test_the_shared_review_service_and_the_screen_table_still_do_not_know_blogger(self):
        from chanceblog_desktop.service import review
        from chanceblog_desktop.ui.core import posts
        self.assertEqual(review.SUPPORTED, ("github_pages", "naver_a", "naver_b"))
        self.assertEqual(posts.PLATFORMS, review.SUPPORTED, "화면 표와 서비스의 지원 표는 같아야 한다(`test_ui_posts_core` 와 같은 말)")
        for slot in (EN, KO):
            self.assertNotIn(slot, review.SUPPORTED)
            self.assertNotIn(slot, posts.PLATFORMS)

    def test_the_shared_calls_and_commands_still_refuse_blogger(self):
        from chanceblog_desktop.service import review
        pid = self.make()
        for call in (review.request_review, review.grant_approval, review.revoke_approval):
            with self.nothing_changes():
                self.refused(lambda: call(self.ctx, pid, EN), "CONTENT_INVALID")
        self.assertEqual(cli.PLATFORM_ALIAS, {"pages": "github_pages", "github_pages": "github_pages", "naver_a": "naver_a", "naver_b": "naver_b"})
        for command in ("review", "approve", "revoke"):
            code, _out, _err = fs.ss.run_cli(self.ctx, command, pid, "--platform", "blogger_en")
            self.assertEqual(code, 2, command)


# ---- 기존 흐름 시험을 진짜 검토·승인 길로 준비해 다시 돌린다(기존 시험은 그대로 — 준비 도우미만 갈아 끼운 변형) ---------------------------------------------------------
class ViaService:
    """기존 흐름 시험의 `approve()`·`reapprove()` 를 진짜 길(`approve_via_service`·`reapprove_via_service`)로 바꾼다 — 저장소를 직접 만져 승인 상태를 만들던 준비 대신 서비스 함수로 준비한다."""

    def approve(self, slot="blogger_en", title=fs.TITLE, markdown=fs.BODY_MARKDOWN, references=(), assets=()):
        return self.approve_via_service(slot, title, markdown, references, assets)

    def reapprove(self, project_id, slot="blogger_en", markdown=None, title=None):
        return self.reapprove_via_service(project_id, slot, markdown, title)


class HappyPathViaServiceTest(ViaService, tbs.HappyPathTest):
    pass


class DraftOnlyViaServiceTest(ViaService, tbs.DraftOnlyTest):
    pass


class StaleJournalViaServiceTest(ViaService, tbs.StaleJournalTest):
    pass


class NoAutomaticResendViaServiceTest(ViaService, tbs.NoAutomaticResendTest):
    pass


class JournalAndLockViaServiceTest(ViaService, tbs.JournalAndLockTest):
    pass


if __name__ == "__main__":
    unittest.main()
