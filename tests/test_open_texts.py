"""켜기 묶음(OPEN C1, D-950에서 D-959) 둘째 라운드 — **켠 판에서 사용자가 읽는 문장이 사실인가**를 시험이 못박는다(독립 검증 S2 N-2·R-6·R-1·R-9, 시험 렌즈 G-3).
합성 판(`capability_support.only_open`)으로 닫힌 판·부분 판·출하 판을 따로 만들어 같은 화면·명령의 문장을 견준다 — 출하 값이 단계마다 바뀌어도 이 시험은 표(`SHIPPED_ON`)만 읽는다.
  1) 설정의 Blogger 카드와 `keys purposes`(글·JSON)가 **로그인이 열린 판**에서 '준비 중 · 아직 연결 기능이 없어요'·'호출 코드가 없어' 라고 말하지 않는다. 입력만 열린 판(로그인 닫힘)에서는 그 말이 사실이라 그대로 있다.
  2) 제3자 고지의 OpenSSL 줄(`packaging/build_package.notices_text`)은 출하 표가 비어 있는 판과 비어 있지 않은 판에서 각각 사실을 말한다.
  3) `blogger` 도움말은 어느 판에서도 '스위치가 모두 꺼져 있어' 라고 현재를 단정하지 않는다.
  4) 글 가져오기 안내(`post_im_intro`)는 올리기 길이 열린 판에서 '올리기를 따로 누를 때만 올라가요' 를 덧붙인다.
  5) (O4) `keys test`·`keys add` 의 '참고' 줄·`keys test --help` 도 로그인이 열린 판의 Blogger 에서 '준비 중·아직 실제 호출을 하지 않습니다' 라고 말하지 않는다 — 로그인과 연결 확인은 `blogger` 명령·설정 화면 단추로 한다고 말한다.
네트워크·실제 시크릿 없이 돈다.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "packaging"))
import blogger_support as bs  # noqa: E402
import capability_support as cs  # noqa: E402
import packaging_support as ps  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.security.keystore import MemoryStore  # noqa: E402
from chanceblog_desktop.service import cli  # noqa: E402
from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.ui.adapters import ServiceConnectionsProvider  # noqa: E402
from chanceblog_desktop.ui.core import jobs, keys, keys_view, post_fake, posts_view, services, settings_view  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

PREP_WORDS = ("준비 중", "아직 연결 기능이 없어요")


def blogger_card(names):
    """진짜 어댑터(`ServiceConnectionsProvider`)가 만든 Blogger 용도 정보를 진짜 `card_vm` 에 넣는다."""
    with tempfile.TemporaryDirectory() as tmp, cs.only_open(*names):
        data = ServiceConnectionsProvider(tmp, keystore=MemoryStore()).load_connections(lambda *args: None, lambda: False)
        info = next(item for item in data.purposes if item.key == "blogger")
        return info, settings_view.card_vm(info, False)


def purposes_output(names, *flags):
    with tempfile.TemporaryDirectory() as tmp, cs.only_open(*names):
        ctx = ss.make_ctx(Path(tmp))
        ss.naver_profiles(ctx)
        code, out, err = ss.run_cli(ctx, "keys", "purposes", *flags)
    assert code == 0, err
    return out


def blogger_block(text):
    block, keep = None, []
    for line in text.splitlines():
        if line.startswith("["):
            block = line.split("]")[0][1:]
        if block == "blogger":
            keep.append(line)
    return "\n".join(keep)


class BloggerReadinessTextTest(unittest.TestCase):
    """S2 N-2 — 켠 판의 Blogger 카드·`keys purposes` 가 '아직 호출 코드가 없어' 라고 거짓을 말하던 것(어댑터가 용도 표의 고정값 `spec.implemented` 를 읽었다)."""

    def test_the_card_says_ready_when_the_login_is_open_and_still_says_preparing_while_it_is_closed(self):
        login_open = "NET_BLOGGER_OAUTH" in cs.SHIPPED_ON
        for label, names, prep in (("합성 닫힌 판", (), None), ("입력만 열린 판", ("BLOGGER_OAUTH_INPUT",), True), ("로그인까지 열린 판", ("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"), False), ("출하 판", cs.SHIPPED_ON, not login_open)):
            with self.subTest(world=label):
                info, vm = blogger_card(names)
                if prep is None:                                        # 입력도 닫힘 — 키를 받지 않는 카드(옛 문장 그대로)
                    self.assertFalse(info.takes_keys)
                    self.assertEqual(vm["ready"]["text"], T["ready_nokey"])
                    continue
                if label == "출하 판" and "BLOGGER_OAUTH_INPUT" not in cs.SHIPPED_ON:
                    continue
                self.assertTrue(info.takes_keys)
                self.assertEqual(info.implemented, not prep, "용도 정보의 '호출 코드 있음' 은 켜진 판을 아는 `is_implemented` 가 말한다")
                self.assertEqual(vm["ready"]["text"] == T["ready_prep"], prep, label)
                for word in PREP_WORDS:
                    self.assertEqual(word in (vm["ready"]["text"] + vm["note"]), prep, f"{label}: {word}")

    def test_the_group_chip_does_not_count_a_login_that_is_open(self):
        for label, names, prep in (("입력만 열린 판", ("BLOGGER_OAUTH_INPUT",), 1), ("로그인까지 열린 판", ("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"), 0)):
            with self.subTest(world=label):
                info, _vm = blogger_card(names)
                chips = settings_view.chips_of([info])
                self.assertEqual(sum(1 for chip in chips if chip["text"] == T["conn_chip_prep"].format(n=1)), prep, chips)

    def test_keys_purposes_text_and_json_follow_the_open_login_and_never_claim_there_is_no_call_code_when_there_is(self):
        for label, names, call_code in (("입력만 열린 판", ("BLOGGER_OAUTH_INPUT",), False), ("로그인까지 열린 판", ("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"), True), ("출하 판", cs.SHIPPED_ON, "NET_BLOGGER_OAUTH" in cs.SHIPPED_ON)):
            with self.subTest(world=label):
                if label == "출하 판" and "BLOGGER_OAUTH_INPUT" not in cs.SHIPPED_ON:
                    continue
                block = blogger_block(purposes_output(names))
                self.assertIn("준비 상태:", block)
                self.assertEqual("실제 호출 코드가 있습니다" in block, call_code, block)
                self.assertEqual("호출 코드가 없어" in block, not call_code, block)
                if call_code:
                    self.assertIn("blogger login", block)                    # 연결은 `blogger` 명령이 한다 — `keys test` 가 아니다
                    self.assertNotIn("연결 시험을 할 수 있습니다", block, "Blogger 에는 `keys test` 시험 함수가 없다 — 그렇게 말하지 않는다")
                import json
                data = json.loads(purposes_output(names, "--json"))
                rows = data["data"]["purposes"] if isinstance(data.get("data"), dict) and "purposes" in data["data"] else data["data"]
                row = next(item for item in rows if item["purpose"] == "blogger")
                self.assertIs(row["implemented"], call_code)

    def test_the_closed_world_keeps_the_old_sentences_byte_for_byte_where_they_are_true(self):
        """합성 닫힌 판에서 Blogger 는 입력을 받지 않아 '준비 상태' 줄이 아예 없고 안내가 있다 — 이 라운드가 닫힌 판의 출력을 바꾸지 않았다."""
        block = blogger_block(purposes_output(()))
        self.assertNotIn("준비 상태:", block)
        self.assertIn("안내:", block)


class KeysSentenceTest(unittest.TestCase):
    """O4 — S1 2차 권고 ① · S2 2R-1: `keys test`·`keys add`·`keys test --help` 가 **로그인이 열린 판의 Blogger** 에서 '준비 중·이 용도는 아직 실제 호출을 하지 않습니다' 라고 말하지 않는다
    (그 판의 Blogger 에는 실제 호출 코드가 있다 — `keys purposes` 는 이미 맞게 말한다). 로그인이 열리지 않은 판(합성 닫힌 판·입력만 열린 판)과 다른 용도에서는 그 말이 사실이라 **예전 글 그대로**다.
    `keys test` 는 어느 판에서도 접속하지 않고 키를 꺼내지 않으며 파일을 바꾸지 않는다."""

    FIELDS = {"client_id": bs.CLIENT_ID, "client_secret": bs.CLIENT_SECRET}
    OLD_NOT_READY = "시험 기능 준비 중 — 이 용도는 아직 실제 호출을 하지 않습니다"                                   # 예전 글 — 로그인이 열리지 않은 판에서 한 글자도 안 바뀐다
    OLD_ADD_NOTE = "참고: 연결 시험은 아직 준비 중이라 '연결 확인 필요' 로 보입니다. 키가 없어도 핵심 기능은 그대로 됩니다."
    OLD_HELP = "연결 시험(최소 호출 1번) — 지금은 어느 용도도 실제 호출을 하지 않아 준비 중이라고만 알립니다"
    WAY = ("`blogger login`", "`blogger check`", "'로그인'", "'연결 확인' 단추")                                   # 켠 판의 Blogger 문장이 말해야 하는 길(명령 둘과 설정 화면 단추 둘)
    WORLDS = (("합성 닫힌 판", (), False), ("입력만 열린 판", ("BLOGGER_OAUTH_INPUT",), False), ("로그인까지 열린 판", ("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"), True),
              ("출하 판", cs.SHIPPED_ON, "NET_BLOGGER_OAUTH" in cs.SHIPPED_ON))

    def context(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        return ss.make_ctx(Path(tmp.name))

    def context_with_blogger_entry(self):
        ctx = self.context()
        with cs.only_open("BLOGGER_OAUTH_INPUT"):                                                              # 항목은 입력이 열린 판에서만 더해진다 — 이미 저장된 항목은 닫힌 판에서도 읽힌다
            cn.add_entry(ctx, "blogger", name="영문", fields=self.FIELDS)
        return ctx

    def test_keys_test_says_the_truth_about_blogger_in_every_world_and_never_touches_anything(self):
        ctx = self.context_with_blogger_entry()
        store = ctx.get_keystore()
        for label, names, login_open in self.WORLDS:
            with self.subTest(world=label), cs.only_open(*names):
                files, blobs = ss.tree_snapshot(ctx.workspace.root), dict(store._blobs)
                code, out, err = ss.run_cli(ctx, "keys", "test", "1")
                self.assertEqual((code, err), (0, ""), label)
                self.assertIn("(아무것도 바꾸지 않았고 키를 보내지도 않았습니다)", out)
                if login_open:
                    self.assertIn(cn.TEST_BLOGGER_OPEN, out)
                    for way in self.WAY:
                        self.assertIn(way, out, way)
                    self.assertNotIn("아직 실제 호출을 하지 않습니다", out, "로그인이 열린 판의 Blogger 에는 실제 호출 코드가 있다")
                    self.assertNotIn("시험 기능 준비 중", out)
                else:
                    self.assertIn(self.OLD_NOT_READY, out, "로그인이 열리지 않은 판은 예전 글 그대로다")
                    self.assertNotIn("blogger check", out)
                self.assertEqual((ss.tree_snapshot(ctx.workspace.root), dict(store._blobs)), (files, blobs), "`keys test` 는 파일도 보관소도 바꾸지 않는다")
                code, out, err = ss.run_cli(ctx, "--json", "keys", "test", "1")
                payload = json.loads(out)
                data = payload.get("data", payload)
                self.assertEqual((code, data.get("ran"), data.get("reason")), (0, False, "not_ready"), "JSON 칸은 어느 판에서도 같다(문장만 판에 따른다)")

    def test_the_service_result_and_the_text_function_follow_the_same_fact(self):
        ctx = self.context_with_blogger_entry()
        for label, names, login_open in self.WORLDS:
            with self.subTest(world=label), cs.only_open(*names):
                calls = []
                result = cn.test_entry(ctx, "1", tester=lambda *args: calls.append(args))                       # 시험 함수를 줘도 Blogger 는 `implemented` 가 아니라 아무것도 부르지 않는다
                self.assertEqual((result.ran, result.reason, calls), (False, "not_ready", []))
                self.assertEqual(result.message, cn.TEST_BLOGGER_OPEN if login_open else cn.TEST_NOT_READY)
                self.assertEqual(cn.not_ready_text(cn.PURPOSES["blogger"]), result.message)
        self.assertEqual(cn.TEST_NOT_READY, self.OLD_NOT_READY, "예전 글의 상수가 글자 그대로다")

    def test_other_purposes_keep_the_old_sentences_in_every_world_and_no_other_purpose_has_call_code_yet(self):
        self.assertEqual([key for key, spec in cn.PURPOSES.items() if spec.implemented], [], "표에서 호출 코드가 있는 용도가 생기면 `keys test` 의 '준비 중' 문장을 용도마다 다시 따져야 한다")
        for label, names, _login_open in self.WORLDS:
            with self.subTest(world=label), cs.only_open(*names):
                for key, spec in cn.PURPOSES.items():
                    if key == "blogger":
                        continue
                    self.assertEqual(cn.not_ready_text(spec), cn.TEST_NOT_READY, key)
                    self.assertEqual(cn.add_note_text(spec, "연결 확인 필요"), self.OLD_ADD_NOTE, key)

    def test_keys_add_note_says_how_blogger_connects_when_the_login_is_open_and_keeps_the_old_note_otherwise(self):
        for label, names, login_open in self.WORLDS:
            if "BLOGGER_OAUTH_INPUT" not in names:
                continue                                                                                       # 입력이 닫힌 판은 Blogger 키를 받지 않는다(거절 — 다른 시험이 지킨다)
            with self.subTest(world=label):
                ctx = self.context()
                with cs.only_open(*names):
                    out, err = io.StringIO(), io.StringIO()
                    code = cli.main(["keys", "add", "blogger", "--name", "영문", "--stdin"], out=out, err=err, ctx=ctx, stdin=io.StringIO(json.dumps(self.FIELDS)))
                self.assertEqual((code, err.getvalue()), (0, ""), label)
                text = out.getvalue()
                self.assertNotIn(bs.CLIENT_SECRET, text, "키 원문은 어느 판에서도 나오지 않는다")
                if login_open:
                    self.assertIn(f"참고: {cn.BLOGGER_OPEN_WAY}. 지금은 '연결 확인 필요' 로 보입니다. 키가 없어도 핵심 기능은 그대로 됩니다.", text)
                    for way in self.WAY:
                        self.assertIn(way, text, way)
                    self.assertNotIn("연결 시험은 아직 준비 중", text, "로그인이 열린 판의 Blogger 에는 연결 시험이 준비 중이라는 말이 거짓이다")
                else:
                    self.assertIn(self.OLD_ADD_NOTE, text, "로그인이 열리지 않은 판은 예전 글 그대로다")
                    self.assertNotIn("blogger check", text)

    def test_keys_test_help_points_to_the_blogger_commands_only_when_the_login_is_open(self):
        ctx = self.context()
        for label, names, login_open in self.WORLDS:
            with self.subTest(world=label), cs.only_open(*names), mock.patch.dict("os.environ", {"COLUMNS": "400"}):
                code, out, err = ss.run_cli(ctx, "keys", "test", "--help")
                text = " ".join(out.split())
                self.assertEqual(code, 0, err)
                self.assertEqual(cn.test_help_text(), cn.TEST_HELP_BLOGGER_OPEN if login_open else self.OLD_HELP)
                if login_open:
                    self.assertIn(" ".join(cn.TEST_HELP_BLOGGER_OPEN.split()), text)
                    self.assertNotIn("지금은 어느 용도도 실제 호출을 하지 않아", text)
                else:
                    self.assertIn(self.OLD_HELP, text, "닫힌 판의 도움말은 예전 글 그대로다")

    def test_the_keys_purposes_line_and_the_three_new_sentences_name_the_same_way_to_connect(self):
        """`keys purposes` 의 준비 상태 줄(이미 맞다)과 `keys test`·`keys add` 문장이 같은 길(`blogger login`·`blogger check`)을 가리킨다 — 한 문장은 다른 문장과 어긋나지 않는다."""
        block = blogger_block(purposes_output(("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH")))
        for way in ("`blogger login`", "`blogger check`"):
            self.assertIn(way, block)
            self.assertIn(way, cn.BLOGGER_OPEN_WAY)
        self.assertIn("`keys test` 는 쓰지 않습니다", block, "`keys purposes` 는 `keys test` 를 쓰지 말라고 하고, `keys test` 도 시험하지 않는다고 말한다")
        self.assertIn("시험 호출을 하지 않습니다", cn.TEST_BLOGGER_OPEN)


class KeysScreenReasonTest(unittest.TestCase):
    """O4 — 명령줄 문장(`KeysSentenceTest`)의 화면 짝. 설정의 키 카드에서 Blogger 항목의 '연결 시험' 단추는 어느 판에서도 꺼져 있다(시험 함수가 없다). 꺼진 까닭이 **로그인이 열린 판**에서도
    '이 서비스는 아직 실제 연결 기능이 없어요(준비 중)' 였던 것이 같은 거짓이라 그 판에서만 '로그인과 연결 확인은 이 카드 아래 Blogger 연결의 단추로 해요' 로 말한다. 진짜 어댑터가 만든 용도 정보(`implemented`)를 쓴다."""

    def keys_action(self, names):
        info, _vm = blogger_card(names)
        entry = services.EntryInfo("영문", "active", True, "ref0001")
        data = services.ConnectionsData(purposes=(info,), store_ready=True)
        controller = keys_view.KeysController(keys.FakeKeysProvider(), jobs.JobRunner(), lambda: data)
        return info, controller.action(info, entry, "test")

    def test_the_test_button_is_off_in_every_world_and_the_reason_is_true_in_each(self):
        for label, names, login_open in (("입력만 열린 판", ("BLOGGER_OAUTH_INPUT",), False), ("로그인까지 열린 판", ("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"), True),
                                         ("출하 판", cs.SHIPPED_ON, "NET_BLOGGER_OAUTH" in cs.SHIPPED_ON)):
            if "BLOGGER_OAUTH_INPUT" not in names:
                continue                                                                            # 입력이 닫힌 판은 Blogger 항목이 화면에 없다(키를 받지 않는 카드)
            with self.subTest(world=label):
                info, action = self.keys_action(names)
                self.assertEqual((info.implemented, info.can_test, action["enabled"]), (login_open, False, False), "시험 함수가 없어 어느 판에서도 단추는 꺼져 있다")
                if login_open:
                    self.assertEqual(action["reason"], T["keys_why_blogger"])
                    self.assertNotIn("실제 연결 기능이 없어요", action["reason"], "로그인이 열린 판의 Blogger 에는 실제 연결 기능이 있다")
                else:
                    self.assertEqual(action["reason"], T["keys_why_prep"], "로그인이 열리지 않은 판은 예전 글 그대로다")

    def test_other_purposes_keep_the_old_reason_whatever_the_blogger_login_is(self):
        with cs.only_open("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"):
            other = services.PurposeInfo("ai_assist", "AI 보조", implemented=False, takes_keys=True)
            data = services.ConnectionsData(purposes=(other,), store_ready=True)
            controller = keys_view.KeysController(keys.FakeKeysProvider(), jobs.JobRunner(), lambda: data)
            action = controller.action(other, services.EntryInfo("기본", "active", True, "ref0002"), "test")
        self.assertEqual((action["enabled"], action["reason"]), (False, T["keys_why_prep"]))
        self.assertEqual(T["keys_why_prep"], "아직 시험할 수 없어요(준비 중). 이 서비스는 아직 실제 연결 기능이 없어요.", "예전 글이 한 글자도 안 바뀌었다")

    def test_the_new_sentence_follows_the_wording_rules_and_names_the_section_the_card_really_has(self):
        sentence = T["keys_why_blogger"]
        self.assertIn(T["bg_sec_title"].replace("Blogger 연결", "‘Blogger 연결’"), sentence, "카드 안의 구역 제목('Blogger 연결')을 가리킨다")
        for button in (T["bg_login"], T["bg_check"]):
            self.assertIn(button, sentence, "구역의 단추 이름('로그인'·'연결 확인')이 문장에 있다")
        self.assertNotIn(chr(0x7E), sentence)
        self.assertNotRegex(sentence, r"[A-Z][A-Z0-9]+_[A-Z0-9_]+|://|\{")


class ImportIntroTest(unittest.TestCase):
    """S2 R-6 — 글 가져오기 안내는 올리기 길이 열린 판에서 '어디에도 올라가지 않아요' 만 말하지 않는다(같은 글을 승인한 뒤 올릴 수 있다)."""

    def intro(self, names):
        with cs.only_open(*names):
            controller = posts_view.PostsController(post_fake.FakePostsProvider("empty"), jobs.JobRunner())
            self.assertTrue(controller.open_import())
            return controller.import_view(0, 0)["intro"]

    def test_the_intro_follows_the_push_switch_and_never_promises_nowhere_while_the_push_is_open(self):
        closed = ("합성 닫힌 판", (), False)
        site_only = ("사이트 확인만 열린 판", ("EXTERNAL_WRITE", "NET_PAGES_SITE"), False)
        push_open = ("올리기 길이 열린 판", ("EXTERNAL_WRITE", "PAGES_BRANCH_PUSH", "NET_PAGES_SITE"), True)
        shipped = ("출하 판", cs.SHIPPED_ON, "PAGES_BRANCH_PUSH" in cs.SHIPPED_ON and "EXTERNAL_WRITE" in cs.SHIPPED_ON)
        for label, names, opened in (closed, site_only, push_open, shipped):
            with self.subTest(world=label):
                intro = self.intro(names)
                self.assertIn("이 PC 에만 저장되고", intro)
                self.assertEqual("어디에도 올라가지 않아요" in intro and "가져오기만으로는" not in intro, not opened, intro)
                self.assertEqual("올리기는 승인한 GitHub Pages 글을 ‘GitHub 에 올리기’ 로 따로 눌러 확인할 때만 해요" in intro, opened, intro)
        self.assertEqual(self.intro(()), T["post_im_intro"], "닫힌 판의 문장은 그대로다")
        self.assertEqual(self.intro(push_open[1]), T["post_im_intro_open"])


class ThirdPartyNoticeTest(unittest.TestCase):
    """S2 R-1·Q G-3(Q23) — 제3자 고지의 OpenSSL 줄은 출하 표를 따라간다: 비어 있으면 '스위치가 모두 꺼진 지금은 접속하지 않는다', 채워졌으면 '켜진 스위치의 기능에서만, 사용자가 누를 때만' 과 `open_switches` 안내."""

    DEPS = [{"name": "PySide6_Essentials", "version": "6.12.0", "role": "runtime", "license": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"},
            {"name": "shiboken6", "version": "6.12.0", "role": "runtime", "license": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"},
            {"name": "pyinstaller", "version": "6.22.3", "role": "build", "license": "GPL"}]

    def notice(self, table=None):
        if table is None:
            return ps.build_package.notices_text(ps.VERSION, self.DEPS, ps.FAKE_COMMIT)
        with mock.patch.object(ps.pkgcommon, "SHIPPED_OPEN_SWITCHES", tuple(table)):
            return ps.build_package.notices_text(ps.VERSION, self.DEPS, ps.FAKE_COMMIT)

    def openssl_row(self, text):
        return next(line for line in text.split("\n") if line.startswith("| OpenSSL 3"))

    def test_an_empty_ship_table_says_nothing_connects_and_a_filled_one_says_only_the_switched_on_features_connect(self):
        empty = self.openssl_row(self.notice(()))
        self.assertIn("스위치가 모두 꺼진 지금은 접속하지 않는다", empty)
        self.assertNotIn("open_switches", empty)
        for table in (("EXTERNAL_WRITE",), cs.APPROVED_OPEN, ("NET_UPDATE_CHECK",)):
            with self.subTest(table=table):
                filled = self.openssl_row(self.notice(table))
                self.assertNotIn("모두 꺼진 지금", filled, "출하 표에 켜진 것이 있는데 '모두 꺼진 지금은 접속하지 않는다' 라고 하면 거짓이다")
                for needle in ("켜진 스위치의 기능에서만", "사용자가 누를 때만", "PACKAGE_INFO.json", "open_switches"):
                    self.assertIn(needle, filled, needle)

    def test_the_real_ship_table_decides_the_sentence_and_the_rest_of_the_notice_does_not_change(self):
        real = self.notice()
        self.assertEqual("모두 꺼진 지금" in self.openssl_row(real), not cs.SHIPPED_ON)
        shipped_shape, closed_shape = self.notice(cs.APPROVED_OPEN), self.notice(())
        different = [(old, new) for old, new in zip(closed_shape.split("\n"), shipped_shape.split("\n")) if old != new]
        self.assertEqual(len(different), 1, "고지에서 판에 따라 달라지는 곳은 OpenSSL 줄 하나뿐이다")
        self.assertEqual(len(closed_shape.split("\n")), len(shipped_shape.split("\n")))


class BloggerHelpTest(unittest.TestCase):
    """S2 R-9·Q G-3(Q29) — `blogger` 도움말은 어느 판에서도 '스위치가 모두 꺼져 있어' 라고 현재를 단정하지 않는다(켜진 빌드에서는 거짓이다)."""

    def help_text(self, names):
        with cs.only_open(*names):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                cli.build_parser().parse_args(["blogger", "--help"])
        return " ".join(out.getvalue().split())

    def test_the_help_states_a_condition_and_points_at_the_switch_table_in_both_worlds(self):
        for label, names in (("합성 닫힌 판", ()), ("승인한 여섯을 연 판", cs.APPROVED_OPEN), ("출하 판", cs.SHIPPED_ON)):
            with self.subTest(world=label):
                text = self.help_text(names)
                self.assertIn("Blogger 접속 스위치(소스 상수)가 꺼진 빌드에서는", text)
                self.assertIn("docs/SECURITY.md 의 스위치 표가 말합니다", text)
                for stale in ("이 빌드(시험 버전)는", "스위치가 모두 꺼져 있어", "접속 스위치가 모두 꺼져"):
                    self.assertNotIn(stale, text, f"옛 현재형 문장 '{stale}' 이 되살아났다")
                self.assertIn("status 는 읽기만 합니다", text)


if __name__ == "__main__":
    unittest.main()
