"""켜기 묶음(OPENR R2) — 새 바탕에서 생긴 나머지 길의 **켠 판 호출 표**: ③ Pages 공개 주소 미리 채움 · ④ 구글 키 파일로 채우기 · ⑤ AI 보조 접속(닫힌 채).

(① 내 블로그 가져오기 상자는 `test_open_import_box_table`, ② 그 서비스 길은 `test_open_service_chain_table` 이다.) 세계는 상수 열 개를 `capability_support.only_open` 으로 패치한 합성 판이거나 출하 모양 표 그대로의 판이다.
  ③ `ServiceBlogsProvider.load_blogs` → `pages_connect.read_connection` — **파일만 읽는다**. 열 개의 1,024가지 조합 어디서든 같은 답을 내고 하위 프로세스·접속이 0 이며(`Tripwire` — 닫지 않고 센다) 아무것도 쓰지 않는다.
     '다른 조건은 모두 참, 정확히 하나만 거짓' 표 — 저장소 연결·올리는 곳 설정 파일·올리는 곳 주소·main 가지·설정 파일 모양 가운데 하나만 거짓이어도 제안은 빈 글이고 화면은 그대로 열리며 밖으로 나가는 것은 0 이다.
  ④ `ui/core/key_file.fill_from_file` — 고른 파일 하나만 읽고, 모든 검사를 지난 뒤에만 `fill` 을 **정확히 한 번** 부른다. 열두 조건 가운데 하나만 거짓이어도 `fill` 은 0 번이다. 그 길은 입력 스위치(`BLOGGER_OAUTH_INPUT`)가 연
     Blogger 키 칸 안에만 있고(`accepts_input`) 1,024가지 조합 어디서든 그 스위치 하나로만 정해진다. 어느 행에서도 접속·하위 프로세스·파일 쓰기가 없다.
  ⑤ AI 보조 접속(`NET_AI_ASSIST`)은 출하 판에서 닫혀 있다 — 여섯이 열려 있어도, 나머지 아홉이 모두 열려 있어도 자기 상수 하나가 닫히면 `require_net("ai_assist")` 는 거절하고(`NETWORK_DISABLED`), 자기 상수만 열린 판은 이 용도 하나만 연다.
     출하 판에서 AI 보조 흐름(요청서 만들기·공급자 한 번 부르기)은 접속·하위 프로세스를 한 번도 부르지 않는다(`NullAssistant`).
네트워크·실제 시크릿 없이 돈다(가짜 값은 `CANARY_` 로 이어 붙여 만든다).
"""
import itertools
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
import capability_support as cs  # noqa: E402
import outgoing_support as og  # noqa: E402
import service_support as ss  # noqa: E402
from test_assist_provider import make_request  # noqa: E402,I001
from test_key_file import ID, SECRET, google_file, without  # noqa: E402,I001
from test_ui_blogs_core import NEVER, SAFE  # noqa: E402,I001

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.assist import provider as ap  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.publish import gitrepo  # noqa: E402
from chanceblog_desktop.service import connections  # noqa: E402
from chanceblog_desktop.ui import adapters, blogs_adapter  # noqa: E402
from chanceblog_desktop.ui.core import key_file as kf  # noqa: E402
from chanceblog_desktop.ui.core import open_state  # noqa: E402

TEN = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "LOCAL_OCR", "NET_UPDATE_CHECK", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "UPDATE_APPLY", "NET_AI_ASSIST")      # 코드의 표를 읽지 않고 따로 적은 열
INPUT, AI = "BLOGGER_OAUTH_INPUT", "NET_AI_ASSIST"


def worlds():
    """상수 열의 1,024가지 조합 → 켜진 이름 집합."""
    for bits in itertools.product((False, True), repeat=len(TEN)):
        yield {name for name, bit in zip(TEN, bits) if bit}


def expected_address():
    return f"https://{gitrepo.EXPECTED_OWNER.lower()}.github.io/{gitrepo.EXPECTED_REPO}/"


def connected_world(tmp, *, repo="chanceblog", config=True, origin=None, head="ref: refs/heads/main"):
    """연결한 저장소 폴더(가짜 `.git` 설정·머리)가 있는 컨텍스트 — 진짜 git 은 없다(파일만 있다)."""
    ctx = ss.make_ctx(str(tmp), repo=repo)
    if repo and config:
        folder = Path(ctx.repo_path())
        origin = origin or f"https://github.com/{gitrepo.EXPECTED_OWNER}/{gitrepo.EXPECTED_REPO}.git"
        (folder / ".git").mkdir(parents=True, exist_ok=True)
        (folder / ".git" / "config").write_bytes(f'[core]\n\tbare = false\n[remote "origin"]\n\turl = {origin}\n'.encode("utf-8"))
        (folder / ".git" / "HEAD").write_bytes((head + "\n").encode("utf-8"))
    return ctx


class PrefillOnBuildTest(unittest.TestCase):
    def tmp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        return Path(folder.name)

    def test_the_normal_path_in_the_shipped_world_reads_only_files_and_hands_over_the_address(self):
        ctx = connected_world(self.tmp())
        provider = blogs_adapter.ServiceBlogsProvider(context_factory=lambda data_dir=None: ctx)
        before = ss.tree_snapshot(Path(ctx.workspace.root).parent)
        with cs.only_open(*cs.SHIPPED_ON), og.Tripwire() as wire:
            data = provider.load_blogs(SAFE, NEVER)
        self.assertEqual(data.site_address, expected_address())
        self.assertEqual(wire.calls, [], "하위 프로세스·접속·브라우저가 한 번도 없다")
        self.assertEqual(ss.tree_snapshot(Path(ctx.workspace.root).parent), before, "읽기는 파일도 폴더도 만들지 않는다")

    def test_the_answer_and_the_zero_outgoing_calls_are_the_same_in_every_one_of_the_1024_worlds(self):
        ctx = connected_world(self.tmp())
        ran = 0
        with og.Tripwire() as wire:
            for on in worlds():
                with self.subTest(on=sorted(on)), cs.only_open(*on):
                    self.assertEqual(blogs_adapter.site_address_of(ctx), expected_address())
                    ran += 1
        self.assertEqual((ran, wire.calls), (1024, []), "스위치가 어떻게 열렸든 이 길은 파일만 읽는다")

    def test_each_single_false_condition_gives_an_empty_text_and_nothing_goes_out(self):
        rows = (("저장소를 연결하지 않음", {"repo": None}), ("올리는 곳 설정 파일(.git/config)이 없음", {"config": False}),
                ("다른 저장소 주소", {"origin": "https://github.com/someone-else/another-repo.git"}), ("main 가지가 아님", {"head": "ref: refs/heads/other-branch"}))
        for label, options in rows:
            with self.subTest(false_condition=label), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                ctx = connected_world(Path(folder), **options)
                provider = blogs_adapter.ServiceBlogsProvider(context_factory=lambda data_dir=None, ctx=ctx: ctx)
                before = ss.tree_snapshot(Path(ctx.workspace.root).parent)
                with cs.only_open(*cs.SHIPPED_ON), og.Tripwire() as wire:
                    self.assertEqual(blogs_adapter.site_address_of(ctx), "", label)
                    data = provider.load_blogs(SAFE, NEVER)
                self.assertEqual((data.site_address, wire.calls), ("", []), label)
                self.assertEqual(ss.tree_snapshot(Path(ctx.workspace.root).parent), before, label)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:                       # 다섯째 — 설정 파일 모양이 깨짐
            ctx = connected_world(Path(folder))
            Path(ctx.workspace.settings_path).write_bytes("{ 깨진 설정".encode("utf-8"))
            with cs.only_open(*cs.SHIPPED_ON), og.Tripwire() as wire:
                self.assertEqual(blogs_adapter.site_address_of(ctx), "")
            self.assertEqual(wire.calls, [])

    def test_undoing_each_false_condition_brings_the_address_back_so_each_row_is_that_one_condition(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            ctx = connected_world(Path(folder), head="ref: refs/heads/other-branch")
            with cs.only_open(*cs.SHIPPED_ON):
                self.assertEqual(blogs_adapter.site_address_of(ctx), "")
                (Path(ctx.repo_path()) / ".git" / "HEAD").write_bytes(b"ref: refs/heads/main\n")
                self.assertEqual(blogs_adapter.site_address_of(ctx), expected_address())


GOOD = google_file()


class KeyFileOnBuildTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.calls = []

    def fill(self, client_id, client_secret):
        self.calls.append((client_id, client_secret))

    def file(self, payload, name="client.json"):
        path = self.tmp / name
        path.write_bytes(payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8"))
        return str(path)

    def test_the_all_true_row_calls_fill_exactly_once_with_the_two_values_and_writes_nothing(self):
        path = self.file(GOOD)
        before = ss.tree_snapshot(self.tmp)
        with cs.only_open(*cs.SHIPPED_ON), og.Tripwire() as wire:
            result = kf.fill_from_file(lambda: path, self.fill)
        self.assertEqual((result.kind, self.calls, wire.calls), ("filled", [(ID, SECRET)], []))
        self.assertEqual(ss.tree_snapshot(self.tmp), before, "고른 파일을 지우거나 고치거나 새 파일을 만들지 않는다")

    def test_each_single_false_condition_leaves_fill_at_zero_calls_and_nothing_goes_out(self):
        big = b"{" + b" " * 65536                                                                       # 한도(64KB)를 1바이트 넘는다 — 열기 전에 거절한다
        rows = (("고르지 않고 닫음", lambda: None, "cancelled"), ("고른 경로에 파일이 없음", lambda: str(self.tmp / "missing.json"), "unreadable"), ("고른 것이 파일이 아님(폴더)", lambda: str(self.tmp), "not_file"),
                ("64KB 를 넘음", lambda: self.file(big, "big.json"), "too_big"), ("JSON 이 아님", lambda: self.file(b"not json", "text.json"), "not_json"),
                ("최상위가 객체가 아님", lambda: self.file(b"[1, 2]", "list.json"), "wrong_shape"), ("웹 앱용 파일(데스크톱 앱용이 아님)", lambda: self.file({"web": GOOD["installed"]}, "web.json"), "web_app"),
                ("installed 와 web 이 함께 있음", lambda: self.file({"installed": GOOD["installed"], "web": GOOD["installed"]}, "both.json"), "wrong_shape"),
                ("installed 가 없음", lambda: self.file({"other": {}}, "none.json"), "wrong_shape"), ("시크릿이 없음", lambda: self.file(without(GOOD, "client_secret"), "nosecret.json"), "no_secret"),
                ("클라이언트 ID 값이 규칙에 맞지 않음", lambda: self.file(google_file(client_id="short"), "badid.json"), "bad_value"), ("시크릿 값이 규칙에 맞지 않음", lambda: self.file(google_file(client_secret="x"), "badsecret.json"), "bad_value"))
        self.assertEqual(len(rows), 12, "거짓이 될 수 있는 조건 열두 가지가 모두 한 행씩 있다")
        for label, pick, kind in rows:
            with self.subTest(false_condition=label):
                self.calls.clear()
                chosen = pick()
                before = ss.tree_snapshot(self.tmp)
                with cs.only_open(*cs.SHIPPED_ON), og.Tripwire() as wire:
                    result = kf.fill_from_file(lambda: chosen, self.fill)
                self.assertEqual((result.kind, self.calls, wire.calls), (kind, [], []), label)
                self.assertEqual(ss.tree_snapshot(self.tmp), before, label)
        self.calls.clear()

    def test_a_fill_that_raises_is_called_once_and_never_retried_and_the_error_does_not_leave(self):
        path = self.file(GOOD)
        seen = []

        def broken(client_id, client_secret):
            seen.append(1)
            raise RuntimeError("칸이 없다")

        with cs.only_open(*cs.SHIPPED_ON), og.Tripwire() as wire:
            result = kf.fill_from_file(lambda: path, broken)
        self.assertEqual((result.kind, len(seen), wire.calls), ("fill_failed", 1, []))

    def test_the_input_switch_alone_decides_whether_the_blogger_key_form_exists_in_every_one_of_the_1024_worlds(self):
        spec = connections.PURPOSES[connections.BLOGGER_PURPOSE]
        ran = 0
        for on in worlds():
            with self.subTest(on=sorted(on)), cs.only_open(*on):
                self.assertIs(connections.accepts_input(spec), INPUT in on)
                ran += 1
        self.assertEqual(ran, 1024)

    def test_the_listing_gives_the_blogger_key_fields_only_where_the_input_switch_is_open(self):
        for label, names in (("출하 판", cs.SHIPPED_ON), ("입력만 닫힘", tuple(name for name in cs.SHIPPED_ON if name != INPUT)), ("모두 닫힘", ())):
            with self.subTest(world=label), cs.only_open(*names), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                ctx = ss.make_ctx(Path(folder), repo=None, clock=ss.Clock())
                provider = adapters.ServiceConnectionsProvider(None, context_factory=lambda data_dir=None, ctx=ctx: ctx, keystore=ctx.keystore)
                data = provider.load_connections(lambda *args: None, lambda: False)
                info = next(item for item in data.purposes if item.key == connections.BLOGGER_PURPOSE)
                opened = INPUT in names
                self.assertIs(info.takes_keys, opened, label)
                self.assertEqual(bool(info.fields), opened, f"{label}: 키 칸(클라이언트 ID·시크릿)은 입력이 열린 판에만 있다")
                self.assertEqual(bool(info.fixed_names), opened, f"{label}: 이름 고르기(영문·한글)도 같다")


class AiAssistClosedOnBuildTest(unittest.TestCase):
    def verdict(self):
        try:
            capabilities.require_net("ai_assist", "시험")
        except AppError as error:
            return error.code
        return None

    def test_the_shipped_world_keeps_it_closed_and_it_is_not_in_the_ship_table(self):
        self.assertIn("ai_assist", capabilities.NET_USES)
        self.assertNotIn(AI, cs.SHIPPED_ON)
        self.assertIn(AI, cs.STAYS_OFF)
        with cs.only_open(*cs.SHIPPED_ON):
            self.assertEqual(self.verdict(), "NETWORK_DISABLED")
            state = open_state.read_open_state()
            self.assertNotIn("ai_assist", state.kinds)
            self.assertNotIn(AI, state.names)
            self.assertNotIn(AI, capabilities.open_switch_names())
            self.assertFalse(capabilities.net_ai_assist_enabled())

    def test_nothing_but_its_own_constant_opens_it_and_it_opens_nothing_else(self):
        others = tuple(name for name in capabilities.SWITCH_NAMES if name != AI)
        with cs.only_open(*others):
            self.assertEqual(self.verdict(), "NETWORK_DISABLED", "나머지 아홉이 모두 열려 있어도 자기 상수가 닫히면 거절한다")
        with cs.only_open(AI):
            self.assertIsNone(self.verdict())
            for use in capabilities.NET_USES:
                if use != "ai_assist":
                    with self.assertRaises(AppError, msg=use):
                        capabilities.require_net(use, "시험")
            with self.assertRaises(AppError):
                capabilities.require_external_write("시험")
        for look_alike in (1, "yes", "True", None):
            with cs.only_open(*others, **{AI: look_alike}):
                self.assertEqual(self.verdict(), "NETWORK_DISABLED", repr(look_alike))

    def test_the_ai_assist_flow_goes_out_nowhere_in_the_shipped_world(self):
        """요청서 만들기 → 공급자 한 번 부르기(`NullAssistant`) — 접속·하위 프로세스·브라우저가 한 번도 없고 '쓸 수 없음' 으로 끝난다(나머지 기능은 그대로)."""
        with cs.only_open(*cs.SHIPPED_ON), og.Tripwire() as wire:
            request = make_request()
            outcome = ap.ask_once(ap.NullAssistant(), request)
            fake = ap.FakeAssistant("ok")
            answered = ap.ask_once(fake, request)
        self.assertEqual((outcome.kind, wire.calls), (ap.FAIL_UNAVAILABLE, []))
        self.assertEqual((type(answered).__name__, fake.calls), ("Answer", 1), "공급자는 한 번만 불린다 — 시험용 공급자도 접속이 없다")


if __name__ == "__main__":
    unittest.main()
