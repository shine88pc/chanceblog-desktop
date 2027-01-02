"""Network Write 0 — 영구 시험(PCSEC1 H3 넷째 겹, 운영자 결정 2026-11-11).

모든 **명령줄 부명령**(파서에서 열거 — 새 부명령이 생기면 자동으로 포함된다)과 **화면이 서비스를 부르는 모든 어댑터 동작**(`ui/*_adapter.py` 의 서비스 제공자)을 앱이 실제로 쓰는 기본 부품
(`make_context` — 파일만 읽는 backend·무엇이든 거절하는 git 실행기)과 임시 데이터 폴더로 돌리면서 바깥으로 나가는 호출을 모두 막고(`tests/outgoing_support.Tripwire`: 소켓·HTTP·`urlopen`·하위 프로세스·
`os.system`·`os.spawn*`·`os.exec*`·`os.startfile`·`webbrowser`) **세어서 0** 을 단언한다. 허용 목록은 비어 있다 — 네이버 글쓰기 주소 열기는 화면(Qt)의 `qt_open_url` 한 길이고(주소 모양 검사 뒤 기본 브라우저가
연다 — 앱이 연결하지 않는다) 클립보드·자격 증명 관리자 호출(`ctypes` — 로컬)은 소켓·하위 프로세스가 아니다.
입력은 올바른 것과 틀린 것을 섞어 쓴다(틀린 입력의 오류 길도 바깥으로 나가지 않는다). 결과(종료 코드·오류)는 따지지 않고 **바깥 호출 0** 과 **예외로 끝나지 않음**만 본다.
"""
import argparse
import io
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.service import cli  # noqa: E402
from chanceblog_desktop.service.context import make_context  # noqa: E402
from chanceblog_desktop.ui.adapters import ServiceHomeProvider  # noqa: E402
from chanceblog_desktop.ui.core.blogger import ApproveRequest, CheckRequest, ListBlogsRequest, LoginRequest, ReviewRequest, RevokeRequest, SwitchRequest  # noqa: E402
from chanceblog_desktop.ui.core.blogger import DisconnectRequest as BloggerDisconnectRequest  # noqa: E402
from chanceblog_desktop.ui.core.blogger import SaveRequest as SaveRequest_  # noqa: E402
from chanceblog_desktop.ui.core.drafts import ImageRequestSpec, PhotoDraftSpec, SaveRequest, ShortsSpec  # noqa: E402
from chanceblog_desktop.ui.core.blog_wizard import ReadStateRequest, SaveBlogRequest, WizardCheckRequest, WizardLoginRequest  # noqa: E402
from chanceblog_desktop.ui.core.pages import (AbandonRequest, ConnectRequest, DeployRequest, DisconnectRequest, LegacyCancelRequest, MergeCheckRequest, PlanRequest, PublishRequest)  # noqa: E402

MISSING_DRAFT = "dd-" + "0" * 20
REQUIRED_VALUES = {"--title": "시험 글", "--topic": "시험 주제", "--keyword": "시험 키워드", "--blog": "naver_a", "--name": "기본", "--url": "https://blog.naver.com/exampleaaa/1",
                   "--category": "경제·일", "--lang": "ko", "--image-url": "https://images.example.invalid/a.jpg", "--platform": "pages"}


def leaf_commands(parser):
    """(경로 튜플, 그 말단 부명령의 파서) — 하위 명령이 더 없는 것만."""
    found = []

    def walk(current, path):
        subs = [action for action in current._actions if isinstance(action, argparse._SubParsersAction)]
        if not subs:
            found.append((path, current))
            return
        for action in subs:
            for name, child in action.choices.items():
                walk(child, path + (name,))

    walk(parser, ())
    return found


def positional_value(action, tmp):
    if action.choices:
        return str(list(action.choices)[0])
    meta = (action.metavar or action.dest or "").lower()
    if "파일" in meta or "폴더" in meta or "file" in meta or "folder" in meta:
        return str(tmp / "없는 파일.txt")
    if "번호" in meta or "순번" in meta or "항목" in meta or "id" in meta or "ref" in meta:
        return "1"
    return "x"


def argv_for(path, parser, tmp, *, with_yes=False):
    argv = list(path)
    for action in parser._actions:
        if isinstance(action, (argparse._HelpAction, argparse._SubParsersAction)):
            continue
        if not action.option_strings:                                                             # 위치 인자
            if action.nargs in ("?", "*"):
                continue
            argv.append(positional_value(action, tmp))
            continue
        if action.required:
            flag = action.option_strings[-1]
            if action.choices:
                argv += [flag, str(list(action.choices)[0])]
            elif flag in REQUIRED_VALUES:
                argv += [flag, REQUIRED_VALUES[flag]]
            else:
                argv += [flag, "x"]
    if with_yes and any("--yes" in action.option_strings for action in parser._actions):
        argv.append("--yes")
    return argv


class EveryCommandTest(unittest.TestCase):
    def test_the_sweep_really_covers_the_parser(self):
        leaves = leaf_commands(cli.build_parser())
        names = {" ".join(path) for path, _parser in leaves}
        self.assertGreaterEqual(len(leaves), 50, sorted(names))
        for must in ("doctor", "connect", "publish-pages", "check-deploy", "backup", "restore", "keys add", "keys test", "candidates add", "topics backup", "draft body", "naver-package"):
            self.assertIn(must, names)

    def test_every_subcommand_with_and_without_yes_makes_no_outgoing_call(self):
        parser = cli.build_parser()
        ran, problems = 0, []
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ctx = make_context(data_dir=str(tmp / "data"), env={}, expected_origin=ss.LOCAL_ORIGIN, clock=ss.Clock())                # 앱이 실제로 쓰는 기본 부품
            variants = []
            for path, leaf in leaf_commands(parser):
                variants.append(argv_for(path, leaf, tmp))
                yes = argv_for(path, leaf, tmp, with_yes=True)
                if yes != variants[-1]:
                    variants.append(yes)
            variants += [["doctor", "--online"], ["publish-pages", "ffffffff", "--cancel", "--yes"], ["publish-pages", "ffffffff", "--yes", "--no-wait"]]
            with og.Tripwire() as wire:
                for argv in variants:
                    out, err = io.StringIO(), io.StringIO()
                    try:
                        code = cli.main(argv, out=out, err=err, ctx=ctx, env={}, stdin=io.StringIO(""))
                    except SystemExit as stop:                                                           # 사용법 오류가 아닌데 SystemExit 이면 안 된다
                        problems.append((" ".join(argv[:2]), "SystemExit", stop.code))
                        continue
                    if code not in (0, 1, 2):
                        problems.append((" ".join(argv[:2]), "exit", code))
                    ran += 1
            self.assertEqual(wire.calls, [], f"바깥으로 나가는 호출이 일어났다(종류 {wire.kinds()})")
        self.assertEqual(problems, [])
        self.assertGreaterEqual(ran, 60, "열거한 부명령(말단) 56개 이상이 한두 번씩 돌았어야 한다")

    def test_the_commands_that_could_publish_say_why_they_stopped(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = make_context(data_dir=str(Path(tmp) / "data"), env={}, clock=ss.Clock())
            for argv in (["publish-pages", "ffffffff"], ["publish-pages", "ffffffff", "--yes"], ["check-deploy", "ffffffff"], ["doctor", "--online"]):
                out, err = io.StringIO(), io.StringIO()
                with og.Tripwire() as wire:
                    code = cli.main(argv, out=out, err=err, ctx=ctx, env={})
                self.assertEqual((code, wire.calls), (1, []))
                self.assertIn("코드: EXTERNAL_WRITE_DISABLED", err.getvalue())


class EveryScreenActionTest(unittest.TestCase):
    """화면이 서비스로 가는 유일한 문(`ui/*_adapter.py` 의 제공자)의 모든 동작 — 올바른 입력과 틀린 입력으로 한 번씩."""

    def test_every_provider_method_makes_no_outgoing_call(self):
        progress, cancelled = (lambda *args, **kwargs: None), (lambda: False)
        problems, called = [], []
        with tempfile.TemporaryDirectory() as tmp:
            data = str(Path(tmp) / "data")
            saved = {}                                                                                 # 앞 동작이 저장한 초안의 번호 — 열기·지우기가 진짜 초안으로도 돈다(저장이 안 됐으면 없는 번호)
            Path(data).mkdir(parents=True, exist_ok=True)                                              # 데이터 폴더를 먼저 만든다 — 저장한 초안 동작이 글 보관함 파일을 만들 때 폴더가 이미 있다
            home = ServiceHomeProvider(data)                                                           # 기본 부품(make_context)으로 만든 홈 공급자와 짝 공급자들
            blogs, candidates, drafts, seeds, keys = home.blogs_provider(), home.candidates_provider(), home.drafts_provider(), home.seeds_provider(), home.connections_provider()
            blogger = home.blogger_provider()                                                           # 설정의 Blogger 연결 구역·글 상세의 'Blogger 초안' 카드가 서비스로 가는 문(UI1C-BLOGGER — 꺼진 채로는 쓰기가 관문에서 막히고 읽기는 파일만 읽는다)
            backups = home.backups_provider()                                                           # 설정 화면의 백업·복원 카드가 서비스로 가는 문(BACKUPUI — 목록·지금 백업·복원·멈춘 복원 되돌리기)
            pages = home.pages_provider()                                                               # 'GitHub 에 글 올리기'(UI1C-PAGES B1)가 서비스로 가는 문 — 연결·올리기·병합 확인·공개 확인 열 동작
            blogwiz = home.blog_wizard_provider()                                                       # 블로그 추가 단계(UXREG-B)가 서비스로 가는 문 — 기존 블로그·Blogger·키 공급자에 위임(스위치 닫힌 채로는 접속 없이 막힌다)
            assist = home.assist_provider()                                                             # AI 글쓰기 길(AI-1c)이 서비스로 가는 문 — 점검표·요청서·답 읽기는 이 PC 안 계산뿐이고 쓰기는 설정 값 한 파일(`assist_prefs.json`)뿐이다
            snap = {"host": "draft", "title": "시험 글", "body": "시험 본문 첫째 문단" + chr(10) * 2 + "시험 본문 둘째 문단", "kind": "naver", "blog": "naver_a", "post_type": "정보형", "context": None}
            image_spec = ImageRequestSpec(title="시험 글", summary="요약", headings=("소제목 하나",), selected_headings=("소제목 하나",), preset="minimal_illustration", tone="haeyo", blog="naver_a", post_type="정보형", keywords=("시험",))
            image_made = {}                                                                             # 앞 동작이 쓴 요청 — 확인·가져오기가 진짜 요청으로도 돈다
            sample_photo = Path(tmp) / "sample-photo.jpg"                                                # 사진 → 글감 요청이 실을 작은 시험 사진(임시 폴더)
            sample_photo.write_bytes(b"\xff\xd8\xff\xe0" + b"test" * 8)
            photo_spec = PhotoDraftSpec(title="시험 글", memo="한 줄 메모", photos=(str(sample_photo),), ref_ids=())
            photo_made = {}
            shorts_spec = ShortsSpec(title="겨울 자동차 배터리 관리", body="오늘은 겨울 자동차 배터리를 살펴봤어요. 추운 날에는 시동이 늦게 걸려요. 배터리를 먼저 확인해 보세요.", materials=(str(sample_photo),))
            shorts_made = {}
            Path(data).mkdir(parents=True, exist_ok=True)                                               # 데이터 폴더를 먼저 만든다 — 없으면 어댑터가 첫 줄에서 `DATA_DIR_NOT_FOUND` 로 끝나 실제 길이 돌지 않는다
            calls = [
                ("home.load_home", lambda: home.load_home(progress, cancelled)), ("home.load_connections", lambda: home.load_connections(progress, cancelled)),
                ("blogs.load_blogs", lambda: blogs.load_blogs(progress, cancelled)), ("blogs.save_blog", lambda: blogs.save_blog("naver_a", {"display_name": "시험"}, "0", progress, cancelled)),
                ("blogs.clone_blog", lambda: blogs.clone_blog("naver_a", "naver_b", "0", progress, cancelled)), ("blogs.clear_blog", lambda: blogs.clear_blog("naver_b", "0", progress, cancelled)),
                ("candidates.load_candidates", lambda: candidates.load_candidates(progress, cancelled)), ("candidates.preview_make", lambda: candidates.preview_make(progress, cancelled)),
                ("candidates.make_candidates", lambda: candidates.make_candidates(None, progress, cancelled)),
                ("candidates.add_manual_candidate", lambda: candidates.add_manual_candidate("시험 주제", progress, cancelled)),  # 직접 입력한 주제로 후보 만들기(D-1210) — 확인 표시는 어댑터가 늘 붙인다
                ("candidates.recover_store", lambda: candidates.recover_store(progress, cancelled)),  # 저널 정리(D1-7) — 보관함이 없으면 만들지 않는다
                ("candidates.delete_candidates", lambda: candidates.delete_candidates(("00000000",), progress, cancelled)), ("candidates.reset_candidates", lambda: candidates.reset_candidates(progress, cancelled)),  # 보관함이 없으면 만들지 않는다
                ("drafts.make_draft", lambda: drafts.make_draft(None, progress, cancelled)),
                ("drafts.save_draft", lambda: saved.update(id=drafts.save_draft(SaveRequest(title="시험 글", body="시험 본문", blog="naver_a", post_type="정보형"), progress, cancelled).draft_id)),       # 저장한 초안(LOCALSAVE) — 글 보관함 파일에만 쓴다
                ("drafts.list_saved", lambda: drafts.list_saved(progress, cancelled)), ("drafts.open_saved", lambda: drafts.open_saved(saved.get("id", MISSING_DRAFT), progress, cancelled)),
                ("drafts.restore_photos", lambda: drafts.restore_photos(saved.get("id", MISSING_DRAFT), progress, cancelled)), ("drafts.clear_photos_trash", lambda: drafts.clear_photos_trash(saved.get("id", MISSING_DRAFT), progress, cancelled)),    # 사진 정보 되돌릴 사본(확인 024)
                ("drafts.delete_saved", lambda: drafts.delete_saved(saved.get("id", MISSING_DRAFT), progress, cancelled)),                                                                         # 지우기 직전 사본도 같은 폴더 안에만 만든다
                ("drafts.create_image_request", lambda: image_made.update(made=drafts.create_image_request(image_spec, progress, cancelled))),                                                        # 크루 이미지 요청 — 이 PC 데이터 폴더 안 요청 폴더에만 쓴다
                ("drafts.check_image_request", lambda: drafts.check_image_request(image_made["made"].request_id, image_made["made"].request, progress, cancelled)),
                ("drafts.retry_image_request", lambda: drafts.retry_image_request(image_made["made"].request, progress, cancelled)),                                                                            # 같은 초안·같은 값으로 새 요청 번호(새 폴더, D-1218) — 이 PC 데이터 폴더 안 요청 폴더에만 쓴다
                ("drafts.import_image_request", lambda: drafts.import_image_request(image_made["made"].request_id, image_made["made"].request, progress, cancelled)),                                  # 결과가 아직 없어 고정 문장으로 거절된다
                ("drafts.restore_image_request", lambda: drafts.restore_image_request(MISSING_DRAFT, progress, cancelled)),
                ("drafts.switch_image_request_root", lambda: drafts.switch_image_request_root(str(Path(tmp) / "switched-images"), progress, cancelled)),      # 요청 폴더를 쓸 수 없을 때 사용자가 누르는 대체 폴더 저장(D-1214) — 설정 파일 한 개만 쓴다
                ("drafts.create_photo_draft", lambda: photo_made.update(made=drafts.create_photo_draft(photo_spec, progress, cancelled))),                                                         # 사진 → 글감(①) — 이 PC 데이터 폴더 안 요청 폴더에만 쓴다
                ("drafts.check_photo_draft", lambda: drafts.check_photo_draft(photo_made["made"].request_id, photo_made["made"].request, progress, cancelled)),
                ("drafts.import_photo_draft", lambda: drafts.import_photo_draft(photo_made["made"].request_id, photo_made["made"].request, progress, cancelled)),                                # 결과가 아직 없어 고정 문장으로 거절된다
                ("drafts.restore_photo_draft", lambda: drafts.restore_photo_draft(progress, cancelled)),
                ("drafts.cancel_photo_draft", lambda: drafts.cancel_photo_draft(progress, cancelled)),
                ("drafts.create_shorts_request", lambda: shorts_made.update(made=drafts.create_shorts_request(shorts_spec, progress, cancelled))),                                                    # 쇼츠로 보내기 — 이 PC 데이터 폴더 안 요청 폴더에만 쓴다
                ("drafts.check_shorts_request", lambda: drafts.check_shorts_request(shorts_made["made"].request_id, shorts_made["made"].request, progress, cancelled)),
                ("drafts.verify_shorts_output", lambda: drafts.verify_shorts_output(shorts_made["made"].request_id, shorts_made["made"].request, progress, cancelled)),      # D-1206: 완성 영상 파일 다시 검증(읽기뿐)
                ("drafts.restore_shorts_request", lambda: drafts.restore_shorts_request(progress, cancelled)),                                                               # D-1206: pending.json 복원(읽기뿐)
                ("drafts.clear_shorts_pending", lambda: drafts.clear_shorts_pending(progress, cancelled)),                                                                   # D-1206: pending.json 지우기(데이터 폴더 한 파일만)
                ("seeds.load_seeds", lambda: seeds.load_seeds(progress, cancelled)), ("seeds.set_state", lambda: seeds.set_state("s1", "paused", "0", progress, cancelled)),
                ("seeds.set_states", lambda: seeds.set_states(["s1"], "paused", "0", progress, cancelled)), ("seeds.edit_seed", lambda: seeds.edit_seed("s1", {"keyword": "시험"}, "0", progress, cancelled)),
                ("seeds.create_seed", lambda: seeds.create_seed({"keyword": "시험"}, "0", progress, cancelled)),
                ("seeds.preview_import", lambda: seeds.preview_import(str(Path(tmp) / "없는 파일.json"), progress, cancelled)),
                ("seeds.apply_import", lambda: seeds.apply_import(None, progress, cancelled)),
                ("keys.add_key", lambda: keys.add_key("ai_assist", "gemini", "기본", None, False, progress, cancelled)),
                ("keys.remove_key", lambda: keys.remove_key("ai_assist", "00000000", progress, cancelled)), ("keys.set_key_state", lambda: keys.set_key_state("ai_assist", "00000000", "off", progress, cancelled)),
                ("keys.rename_key", lambda: keys.rename_key("ai_assist", "00000000", "새 이름", progress, cancelled)), ("keys.move_key", lambda: keys.move_key("ai_assist", "00000000", "up", progress, cancelled)),
                ("keys.test_key", lambda: keys.test_key("ai_assist", "00000000", progress, cancelled)),
                ("backups.load_backups", lambda: backups.load_backups(progress, cancelled)), ("backups.create_backup", lambda: backups.create_backup(progress, cancelled)),
                ("backups.restore_backup", lambda: backups.restore_backup("full-20261111-120000", progress, cancelled)), ("backups.revert_interrupted", lambda: backups.revert_interrupted(progress, cancelled)),
                ("pages.load_connection", lambda: pages.load_connection(progress, cancelled)), ("pages.connect", lambda: pages.connect(ConnectRequest(str(Path(tmp) / "없는 저장소")), progress, cancelled)),
                ("pages.disconnect", lambda: pages.disconnect(DisconnectRequest(True), progress, cancelled)), ("pages.check_access", lambda: pages.check_access(progress, cancelled)),
                ("pages.plan_publish", lambda: pages.plan_publish(PlanRequest("ffffffff"), progress, cancelled)), ("pages.publish", lambda: pages.publish(PublishRequest("ffffffff", True), progress, cancelled)),
                ("pages.merge_check", lambda: pages.merge_check(MergeCheckRequest("ffffffff"), progress, cancelled)), ("pages.abandon", lambda: pages.abandon(AbandonRequest("ffffffff", True), progress, cancelled)),
                ("pages.check_deploy", lambda: pages.check_deploy(DeployRequest("ffffffff"), progress, cancelled)), ("pages.cancel_legacy", lambda: pages.cancel_legacy(LegacyCancelRequest("ffffffff", True), progress, cancelled)),
                ("blogger.load_state", lambda: blogger.load_state(progress, cancelled)), ("blogger.load_post_state", lambda: blogger.load_post_state("0" * 8, progress, cancelled)),
                ("blogger.login", lambda: blogger.login(LoginRequest("blogger_en", lambda url: True, True), progress, cancelled)), ("blogger.check_blog", lambda: blogger.check_blog(CheckRequest("blogger_en", True), progress, cancelled)),
                ("blogger.list_blogs", lambda: blogger.list_blogs(ListBlogsRequest("blogger_en"), progress, cancelled)),                  # 내 블로그 가져오기(INPUTS-2 B) — 읽기 전용 접속이라 스위치가 닫힌 채로는 서비스 관문이 접속 없이 막는다
                ("blogger.disconnect", lambda: blogger.disconnect(BloggerDisconnectRequest("blogger_en", True, True, True), progress, cancelled)), ("blogger.review", lambda: blogger.review(ReviewRequest("0" * 8, "blogger_en", ("a",)), progress, cancelled)),
                ("blogger.approve", lambda: blogger.approve(ApproveRequest("0" * 8, "blogger_en", 1, True), progress, cancelled)), ("blogger.revoke", lambda: blogger.revoke(RevokeRequest("0" * 8, "blogger_en"), progress, cancelled)),
                ("blogger.save_draft", lambda: blogger.save_draft(SaveRequest_("0" * 8, "blogger_en", 1, True), progress, cancelled)),
                ("blogger.set_switch", lambda: blogger.set_switch(SwitchRequest(False, False), progress, cancelled)),  # 앱 토글(D-1176) — 확인 없는 요청은 서비스를 부르지 않고 거절되며, 확인이 있어도 이 PC 파일 한 개만 쓴다
                ("blogwiz.reread_state", lambda: blogwiz.reread_state(ReadStateRequest("blogger", "blogger_en"), progress, cancelled)),
                ("blogwiz.login", lambda: blogwiz.login(WizardLoginRequest("blogger_en", lambda url: True, True), progress, cancelled)),
                ("blogwiz.list_blogs", lambda: blogwiz.list_blogs(ReadStateRequest("blogger", "blogger_en"), progress, cancelled)),
                ("blogwiz.check_blog", lambda: blogwiz.check_blog(WizardCheckRequest("blogger_en", True), progress, cancelled)),
                ("blogwiz.save_blog", lambda: blogwiz.save_blog(SaveBlogRequest("blogger_en", "시험 블로그", "1234567890", "0"), progress, cancelled)),
                ("assist.load_prefs", lambda: assist.load_prefs(progress, cancelled)), ("assist.save_prefs", lambda: assist.save_prefs({"on": True, "mode": "length"}, progress, cancelled)),
                ("assist.sync_ask", lambda: assist.sync_ask("공손하게 써 주세요", progress, cancelled)), ("assist.assess", lambda: assist.assess({"snapshot": snap}, progress, cancelled)),
                ("assist.prepare", lambda: assist.prepare({"snapshot": snap, "mode": "auto", "ask": "", "round": 1, "report": None, "blocked": ()}, progress, cancelled)),          # 초안 결과가 없어 요청서는 만들지 않고 이유 문장을 돌려준다
                ("assist.recheck", lambda: assist.recheck({"request": None}, progress, cancelled)), ("assist.read", lambda: assist.read({"request": None, "text": "붙여 넣은 글"}, progress, cancelled)),          # 손잡이가 아닌 값은 쉬운 실패
                ("assist.ask", lambda: assist.ask({"request": None}, progress, cancelled)), ("assist.check_merged", lambda: assist.check_merged({"snapshot": snap}, progress, cancelled)),
                ("assist.summarize", lambda: assist.summarize({"snapshot": snap, "before": ("시험 글", "시험 본문"), "after": ("시험 글", "시험 본문 둘")}, progress, cancelled)),
            ]
            with og.Tripwire() as wire:
                for label, call in calls:
                    try:
                        call()
                    except Exception as error:                                                          # 틀린 입력의 오류(서비스 오류·형식 오류)는 괜찮다 — 바깥 호출만 본다
                        if isinstance(error, og.OutgoingBlocked):
                            problems.append((label, "바깥 호출이 막혔다"))
                    called.append(label)
            self.assertEqual(wire.calls, [], f"바깥으로 나가는 호출이 일어났다(종류 {wire.kinds()})")
        self.assertEqual(problems, [])
        self.assertEqual(len(called), len(calls))

    def test_the_sweep_names_every_public_provider_method(self):
        """어댑터에 새 동작이 생기면 이 표에도 넣어야 한다 — 공개 메서드 이름을 소스에서 읽어 표와 맞춘다."""
        import ast
        ui = ss.ROOT / "src" / "chanceblog_desktop" / "ui"
        found = set()
        for name, prefix in (("adapters.py", "home"), ("blogs_adapter.py", "blogs"), ("candidates_adapter.py", "candidates"), ("drafts_adapter.py", "drafts"), ("seeds_adapter.py", "seeds"), ("keys_adapter.py", "keys"), ("backups_adapter.py", "backups"), ("pages_adapter.py", "pages"), ("blogger_adapter.py", "blogger"), ("blog_wizard_adapter.py", "blogwiz"), ("assist_adapter.py", "assist"), ("telegram_adapter.py", "telegram")):
            tree = ast.parse((ui / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and node.name.startswith("Service") and node.name != "ServiceEngine":
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef) and not item.name.startswith("_") and item.args.args[-2:] and [arg.arg for arg in item.args.args[-2:]] == ["progress", "cancelled"]:
                            found.add(f"{prefix}.{item.name}")
        expected = {"home.load_home", "home.load_connections", "blogs.load_blogs", "blogs.save_blog", "blogs.clone_blog", "blogs.clear_blog", "candidates.load_candidates", "candidates.preview_make",
                    "candidates.make_candidates", "candidates.add_manual_candidate", "candidates.recover_store", "candidates.delete_candidates", "candidates.reset_candidates", "drafts.make_draft", "drafts.save_draft", "drafts.list_saved", "drafts.open_saved", "drafts.restore_photos", "drafts.clear_photos_trash", "drafts.delete_saved", "drafts.create_image_request", "drafts.check_image_request", "drafts.retry_image_request", "drafts.import_image_request", "drafts.restore_image_request", "drafts.switch_image_request_root", "drafts.create_photo_draft", "drafts.check_photo_draft", "drafts.import_photo_draft", "drafts.restore_photo_draft", "drafts.cancel_photo_draft", "drafts.create_shorts_request", "drafts.check_shorts_request", "drafts.verify_shorts_output", "drafts.restore_shorts_request", "drafts.clear_shorts_pending", "drafts.preview_document", "seeds.load_seeds", "seeds.set_state", "seeds.set_states", "seeds.edit_seed", "seeds.create_seed", "seeds.preview_import",
                    "seeds.apply_import", "keys.add_key", "keys.remove_key", "keys.set_key_state", "keys.rename_key", "keys.move_key", "keys.test_key", "keys.auto_check_connections",
                    "backups.load_backups", "backups.create_backup", "backups.restore_backup", "backups.revert_interrupted",
                    "pages.load_connection", "pages.connect", "pages.disconnect", "pages.check_access", "pages.plan_publish", "pages.publish", "pages.merge_check", "pages.abandon", "pages.check_deploy", "pages.cancel_legacy",
                    "blogger.load_state", "blogger.load_post_state", "blogger.login", "blogger.check_blog", "blogger.list_blogs", "blogger.disconnect", "blogger.review", "blogger.approve", "blogger.revoke", "blogger.save_draft", "blogger.set_switch",
                    "blogwiz.reread_state", "blogwiz.login", "blogwiz.list_blogs", "blogwiz.check_blog", "blogwiz.save_blog",
                    "assist.load_prefs", "assist.save_prefs", "assist.sync_ask", "assist.assess", "assist.prepare", "assist.recheck", "assist.read", "assist.ask", "assist.check_merged", "assist.summarize", "telegram.load_state"}
        self.assertEqual(found, expected, "화면 어댑터의 공개 동작과 이 시험의 표가 달라졌다 — 새 동작을 표에 더한다")


if __name__ == "__main__":
    unittest.main()
