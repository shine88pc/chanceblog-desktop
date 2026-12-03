"""글 검토 화면의 실제 공급자(`ui/posts_adapter.py` 의 `ServicePostsProvider`)가 **바깥으로 나가는 호출 0** 임을 영구 시험의 감시기(`tests/outgoing_support.Tripwire`)로 못박는다
(릴리스 점검표 7번 끝-끝 대조에서 찾은 빈 곳을 메운다 — N7CHECK, 결정 D-912).

왜 따로 있나: `tests/test_external_write_zero.py` 의 '화면이 서비스를 부르는 모든 어댑터 동작' 표는 `ui/*_adapter.py` 가운데 홈·블로그·후보·초안·씨앗·키·백업 일곱만 세고 글 검토 공급자는 빠져 있다.
그 시험에 이 어댑터를 더하는 변경은 그 시험을 고치는 일이라 이 갈래는 손대지 않고, 같은 감시기로 같은 일을 하는 시험을 이 파일에 따로 둔다. 기존 시험은 하나도 약하게 하지 않았다.
지키는 것:
  1) 공개 동작의 이름(소스에서 읽은 것)이 이 파일의 표와 같다 — 어댑터에 새 동작이 생기면 표에도 넣어야 한다(빨개진다).
  2) 올바른 입력과 틀린 입력을 섞어 모든 공개 동작(가져오기·파일 읽기·검토·승인·승인 취소·복사 표시·발행 주소 기록·목록·상세·발행 기록·작업 로그·원고 읽기·글 고쳐 저장)을 앱이 쓰는 기본 부품(`make_context`)과
     임시 데이터 폴더로 돌리는 동안 소켓·HTTP·하위 프로세스·`os` 실행·브라우저 호출이 **0번**이다(허용 목록 없음). 네이버 A·B 한 길이 끝(직접 발행함)까지 실제로 돈다 — 앞 줄에서 끝나
     아무것도 보지 않은 채 초록이 되지 않게.
  3) 데이터 폴더 밖의 파일은 한 바이트도 바뀌지 않는다.
네트워크·실제 비밀 없이 돈다.
"""
import ast
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.service.context import make_context  # noqa: E402
from chanceblog_desktop.ui import posts_adapter  # noqa: E402
from chanceblog_desktop.ui.core import posts  # noqa: E402

PROGRESS, CANCELLED = (lambda *args, **kwargs: None), (lambda: False)
A, B = posts.NAVER_A, posts.NAVER_B
GOOD_URL = "https://blog.naver.com/exampleaaa/223000000001"
EXPECTED_METHODS = {"load_posts", "load_post", "read_import_file", "import_post", "review_post", "approve_post", "revoke_post", "mark_copied", "record_published", "load_history", "load_work_log", "load_source", "edit_post"}          # 의도적 갱신(POSTEDIT, D-1060): 열한 개에서 열세 개 — 글 고치기가 원고 읽기(`load_source`)와 고쳐 저장(`edit_post`)을 더했다


class PostsProviderOutsideZeroTest(unittest.TestCase):
    def test_the_sweep_names_every_public_provider_method(self):
        """어댑터에 새 동작이 생기면 이 표에도 넣어야 한다 — 공개 메서드 이름을 소스에서 읽어 표와 맞춘다."""
        tree = ast.parse((ss.ROOT / "src" / "chanceblog_desktop" / "ui" / "posts_adapter.py").read_text(encoding="utf-8"))
        found = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == "ServicePostsProvider":
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and not item.name.startswith("_") and [arg.arg for arg in item.args.args[-2:]] == ["progress", "cancelled"]:
                        found.add(item.name)
        self.assertEqual(found, EXPECTED_METHODS, "글 검토 어댑터의 공개 동작과 이 시험의 표가 달라졌다 — 새 동작을 표에 더한다")

    def test_every_public_method_makes_no_outgoing_call_and_the_naver_road_reaches_its_end(self):
        problems, called = [], []
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            data = tmp / "data"
            data.mkdir()
            note = tmp / "post.md"
            note.write_text("# 제목\n\n본문 글입니다.\n", encoding="utf-8")
            ctx = make_context(data_dir=str(data), env={}, expected_origin=ss.LOCAL_ORIGIN, clock=ss.Clock())          # 앱이 실제로 쓰는 기본 부품(파일만 읽는 backend·무엇이든 거절하는 git 실행기)
            ss.naver_profiles(ctx)
            provider = posts_adapter.ServicePostsProvider(str(data), context_factory=lambda data_dir=None: ctx)
            outside_before = {path: payload for path, payload in ss.tree_snapshot(tmp).items() if not path.startswith("data/")}

            def call(label, function):
                try:
                    result = function()
                except og.OutgoingBlocked:
                    problems.append((label, "바깥 호출이 막혔다"))
                    called.append(label)
                    return None
                except Exception:                                                  # 틀린 입력의 실패(글 흐름 실패·서비스 오류)는 괜찮다 — 바깥 호출만 본다
                    called.append(label)
                    return None
                called.append(label)
                return result

            with og.Tripwire() as wire:
                call("read_import_file:missing", lambda: provider.read_import_file(str(tmp / "없는 파일.md"), PROGRESS, CANCELLED))
                call("read_import_file:file", lambda: provider.read_import_file(str(note), PROGRESS, CANCELLED))
                call("import_post:bad", lambda: provider.import_post(posts.ImportRequest("markdown", "", ""), PROGRESS, CANCELLED))
                call("load_posts:empty", lambda: provider.load_posts(PROGRESS, CANCELLED))
                imported = call("import_post:markdown", lambda: provider.import_post(posts.ImportRequest("markdown", "에너지 절약 습관", ss.ko_text()), PROGRESS, CANCELLED))
                call("import_post:html", lambda: provider.import_post(posts.ImportRequest("html", "에너지 이야기", "<p>본문 글입니다.</p>"), PROGRESS, CANCELLED))
                project_id = imported.detail.project_id if imported is not None else "없는 글"
                call("load_post:missing", lambda: provider.load_post("없는 글", PROGRESS, CANCELLED))
                call("review_post:unknown_platform", lambda: provider.review_post(posts.ReviewRequest(project_id, "tistory", None), PROGRESS, CANCELLED))
                call("approve_post:before_review", lambda: provider.approve_post(posts.ApproveRequest(project_id, A, 1), PROGRESS, CANCELLED))
                call("mark_copied:too_early", lambda: provider.mark_copied(posts.CopiedRequest(project_id, A, True), PROGRESS, CANCELLED))
                call("record_published:too_early", lambda: provider.record_published(posts.RecordRequest(project_id, A, GOOD_URL), PROGRESS, CANCELLED))
                call("review_post:a", lambda: provider.review_post(posts.ReviewRequest(project_id, A, None), PROGRESS, CANCELLED))
                call("approve_post:a", lambda: provider.approve_post(posts.ApproveRequest(project_id, A, 1), PROGRESS, CANCELLED))
                call("revoke_post:a", lambda: provider.revoke_post(posts.RevokeRequest(project_id, A), PROGRESS, CANCELLED))
                call("approve_post:a_again", lambda: provider.approve_post(posts.ApproveRequest(project_id, A, 1), PROGRESS, CANCELLED))
                call("mark_copied:a", lambda: provider.mark_copied(posts.CopiedRequest(project_id, A, True), PROGRESS, CANCELLED))
                call("record_published:bad_address", lambda: provider.record_published(posts.RecordRequest(project_id, A, "http://example.invalid/x/1"), PROGRESS, CANCELLED))
                call("record_published:a", lambda: provider.record_published(posts.RecordRequest(project_id, A, GOOD_URL), PROGRESS, CANCELLED))
                call("review_post:b", lambda: provider.review_post(posts.ReviewRequest(project_id, B, None), PROGRESS, CANCELLED))
                call("approve_post:b_without_ack", lambda: provider.approve_post(posts.ApproveRequest(project_id, B, 1), PROGRESS, CANCELLED))
                call("approve_post:b_with_ack", lambda: provider.approve_post(posts.ApproveRequest(project_id, B, 1, True), PROGRESS, CANCELLED))
                call("mark_copied:b", lambda: provider.mark_copied(posts.CopiedRequest(project_id, B, True), PROGRESS, CANCELLED))
                call("mark_copied:b_take_back", lambda: provider.mark_copied(posts.CopiedRequest(project_id, B, False), PROGRESS, CANCELLED))
                call("mark_copied:b_again", lambda: provider.mark_copied(posts.CopiedRequest(project_id, B, True), PROGRESS, CANCELLED))
                call("record_published:b", lambda: provider.record_published(posts.RecordRequest(project_id, B, "https://blog.naver.com/examplebbb/223000000002"), PROGRESS, CANCELLED))
                call("load_posts", lambda: provider.load_posts(PROGRESS, CANCELLED))
                call("load_post", lambda: provider.load_post(project_id, PROGRESS, CANCELLED))
                call("load_history", lambda: provider.load_history(PROGRESS, CANCELLED))
                call("load_work_log", lambda: provider.load_work_log(PROGRESS, CANCELLED))
                call("load_source:missing", lambda: provider.load_source("없는 글", PROGRESS, CANCELLED))
                source = call("load_source:ok", lambda: provider.load_source(project_id, PROGRESS, CANCELLED))
                call("edit_post:locked", lambda: provider.edit_post(posts.EditRequest(project_id, source.revision if source else 1, "고친 제목", ss.ko_text() + chr(10) * 2 + "더"), PROGRESS, CANCELLED))          # 직접 발행한 글 — 고치지 않고 거절한다
                second = call("import_post:second", lambda: provider.import_post(posts.ImportRequest("markdown", "고칠 글", ss.ko_text()), PROGRESS, CANCELLED))
                second_id = second.detail.project_id if second is not None else "없는 글"
                call("edit_post:empty", lambda: provider.edit_post(posts.EditRequest(second_id, 1, "", ""), PROGRESS, CANCELLED))
                call("edit_post:stale", lambda: provider.edit_post(posts.EditRequest(second_id, 9, "고친 제목", ss.ko_text() + chr(10) * 2 + "더"), PROGRESS, CANCELLED))
                call("edit_post:ok", lambda: provider.edit_post(posts.EditRequest(second_id, 1, "고친 제목", ss.ko_text() + chr(10) * 2 + "더"), PROGRESS, CANCELLED))
                provider.measure_body(ss.ko_text())                                              # 분량 줄의 순수 계산 — 같은 감시기 아래에서 불러도 바깥 호출이 없다
            self.assertEqual(wire.calls, [], f"바깥으로 나가는 호출이 일어났다(종류 {wire.kinds()})")
            self.assertEqual(problems, [])
            self.assertEqual({label.split(":")[0] for label in called}, EXPECTED_METHODS, "공개 동작 열세 개가 모두 한 번 이상 돌았다")
            self.assertEqual((ss.status_of(ctx, project_id, "naver_a"), ss.status_of(ctx, project_id, "naver_b")), (st.PUBLISHED_MANUAL, st.PUBLISHED_MANUAL),
                             "A·B 한 길이 직접 발행함까지 실제로 돌았다(앞 줄에서 끝나 아무것도 보지 않은 채 초록이 되지 않게)")
            outside_after = {path: payload for path, payload in ss.tree_snapshot(tmp).items() if not path.startswith("data/")}
            self.assertEqual(outside_after, outside_before, "데이터 폴더 밖의 파일은 한 바이트도 바뀌지 않는다")


if __name__ == "__main__":
    unittest.main()
