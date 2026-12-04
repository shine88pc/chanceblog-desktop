"""켜기 묶음(OPEN C1, D-950에서 D-959) 둘째 라운드 — **켠 판에서 사용자가 읽는 문장이 사실인가**를 시험이 못박는다(독립 검증 S2 N-2·R-6·R-1·R-9, 시험 렌즈 G-3).
합성 판(`capability_support.only_open`)으로 닫힌 판·부분 판·출하 판을 따로 만들어 같은 화면·명령의 문장을 견준다 — 출하 값이 단계마다 바뀌어도 이 시험은 표(`SHIPPED_ON`)만 읽는다.
  1) 설정의 Blogger 카드와 `keys purposes`(글·JSON)가 **로그인이 열린 판**에서 '준비 중 · 아직 연결 기능이 없어요'·'호출 코드가 없어' 라고 말하지 않는다. 입력만 열린 판(로그인 닫힘)에서는 그 말이 사실이라 그대로 있다.
  2) 제3자 고지의 OpenSSL 줄(`packaging/build_package.notices_text`)은 출하 표가 비어 있는 판과 비어 있지 않은 판에서 각각 사실을 말한다.
  3) `blogger` 도움말은 어느 판에서도 '스위치가 모두 꺼져 있어' 라고 현재를 단정하지 않는다.
  4) 글 가져오기 안내(`post_im_intro`)는 올리기 길이 열린 판에서 '올리기를 따로 누를 때만 올라가요' 를 덧붙인다.
  5) (O4) `keys test`·`keys add` 의 '참고' 줄·`keys test --help` 도 로그인이 열린 판의 Blogger 에서 '준비 중·아직 실제 호출을 하지 않습니다' 라고 말하지 않는다 — 로그인과 연결 확인은 `blogger` 명령·설정 화면 단추로 한다고 말한다.
  6) (O5) 운영자·사용자 문서(운영자 시험 순서 3번·시험지 9-1a·문제 해결·GITCFG 절)가 설정 줄 거절을 진짜 화면 글(`pg_fail_config`·`pg_fail_repo_invalid`)로 인용하고, 키 카드 새 까닭 문장의 현재 모양(글줄이 아니라 풍선말뿐)을 문서가 사실대로 말한다.
  7) (O5 추가 2) 화면 문장 셋(`keys_why_blogger`·`pg_fail_config`·`pg_conn_bad_config`)의 뜻을 가르는 앞 구절을 글자 묶음으로 못박고, 낡은 옛 단추 이름이 문서에 다시 생기지 않는다.
  8) (O6) 운영자 시험 순서 4번이 '연결 끊기' 뒤에 찾으라는 단추('로그인')와 칸 상태('로그인 필요')가 진짜 서비스로 로그인하고 끊어 본 카드와 같고('다시 로그인' 은 이미 로그인한 칸의 글), R4 의 원래 뜻을 지키는 자동 시험 이름이 문서에 있고 실제로 있으며,
     3번의 '다른 이유' 거절·GITCFG 절의 닫힌 판 문장이 사실대로다.
네트워크·실제 시크릿 없이 돈다.
"""
import ast
import contextlib
import io
import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "packaging"))
import blogger_flow_support as bfs  # noqa: E402
import blogger_support as bs  # noqa: E402
import capability_support as cs  # noqa: E402
import open_docs_support as ds  # noqa: E402
import packaging_support as ps  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.security.keystore import MemoryStore  # noqa: E402
from chanceblog_desktop.service import blogger_flow as flow  # noqa: E402
from chanceblog_desktop.service import cli, gate  # noqa: E402
from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.ui import blogger_adapter, pages_adapter  # noqa: E402
from chanceblog_desktop.ui.adapters import ServiceConnectionsProvider  # noqa: E402
from chanceblog_desktop.ui.core import blogger_view, jobs, keys, keys_view, open_state, post_fake, posts_view, services, settings_view  # noqa: E402
from chanceblog_desktop.ui.core import blog_form as bf  # noqa: E402
from chanceblog_desktop.ui.core import blogger, blogger_fake  # noqa: E402
from chanceblog_desktop.ui.core import blogger_rules as br  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402
from test_open_import_box_table import make as make_import_box  # noqa: E402,I001
from test_open_import_box_table import read_list as read_import_list  # noqa: E402,I001
from test_ui_blogs_core import drive as blogs_drive  # noqa: E402,I001
from test_ui_blogs_core import new_controller as blogs_controller  # noqa: E402,I001
from test_ui_blogs_core import start_new as blogs_start_new  # noqa: E402,I001
from test_ui_blogs_prefill import ADDRESS as PREFILL_ADDRESS  # noqa: E402,I001
from test_ui_blogs_prefill import field as blogs_field  # noqa: E402,I001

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


class UserSentencePromiseWordsTest(unittest.TestCase):
    """O5 추가 지시 2 · Q 3차 R3-1(변이 N02·N18) — 사용자에게 보이는 세 문장의 **뜻을 가르는 앞 구절**을 글자 묶음으로 못박는다. 지금까지는 문장을 `T[...]` 끼리 자기 비교하고 '고치는 방법' 구절만 못박아서
    앞 구절을 반대로 바꿔도('여기서는 시험하지 않아요' → '시험해 봐요', '아무것도 하지 않았어요' → '일을 했어요') 시험이 통과했다(문서 인용 시험은 글자표와 문서가 **함께** 바뀌면 통과한다).
    `SafetyPromiseWordsTest` 가 문서의 안전 약속을 글자 묶음으로 지키듯 화면 문장의 약속을 지킨다. 약속이 참인 까닭은 다른 시험이 지킨다 — 설정 줄 거절은 git 을 부르기 전에 멈추고
    (`test_open_config_reject.GuardedGitCommandsTest`)·키 카드의 Blogger 항목에는 시험 함수가 없다(`KeysScreenReasonTest`)."""

    OPENINGS = (                                                                               # (글자표 열쇠, 문장이 이 글자 그대로 시작해야 하는 앞 구절, 그 안의 약속 낱말 묶음)
        ("keys_why_blogger", "여기서는 시험하지 않아요. ", "시험하지 않아요"),
        ("pg_fail_config", "이 폴더의 Git 설정에 위험할 수 있는 줄이 있어 아무것도 하지 않았어요. 설정 이름: ", "아무것도 하지 않았어요"),
        ("pg_conn_bad_config", "연결한 폴더의 Git 설정에 위험할 수 있는 줄이 있어 쓰지 않았어요. 해당 설정 이름: ", "쓰지 않았어요"),
    )

    def test_every_sentence_starts_with_its_promise_word_for_word(self):
        for key, opening, promise in self.OPENINGS:
            with self.subTest(key=key):
                self.assertIn(promise, opening, "이 목록이 스스로 맞다")
                self.assertTrue(T[key].startswith(opening), f"{key} 의 앞 구절이 바뀌었다 — 사용자가 처음 읽는 약속이다: {T[key][:70]}")
                self.assertEqual(T[key].count(promise), 1, f"{key}: 약속 낱말 묶음은 문장에 한 번만 나온다")

    def test_the_card_sentence_and_the_notice_sentence_make_different_promises(self):
        """연결 카드('쓰지 않았어요' — 그 폴더를 쓰지 않았다)와 실패 알림('아무것도 하지 않았어요' — 누른 일을 하지 않았다)은 말이 다르다 — 한쪽 말로 다른 쪽을 덮어쓰면 빨개진다."""
        self.assertNotIn("아무것도 하지 않았어요", T["pg_conn_bad_config"])
        self.assertNotIn("쓰지 않았어요", T["pg_fail_config"])
        self.assertNotIn("시험하지 않아요", T["pg_fail_config"] + T["pg_conn_bad_config"])


def doc_line(rel, prefix):
    """문서에서 `prefix` 로 시작하는 줄(정확히 하나)."""
    found = [line for line in (ROOT / rel).read_text(encoding="utf-8").split("\n") if line.startswith(prefix)]
    assert len(found) == 1, f"{rel}: '{prefix}' 로 시작하는 줄이 {len(found)}개다(정확히 1개여야 한다)"
    return found[0]


class DocsQuoteTheRealScreenTextTest(unittest.TestCase):
    """O5 — S1 R3-1·R3-2 · S2 3R-1·3R-2: 운영자·사용자 문서가 **설정 줄 거절**을 진짜 화면 글자 그대로 인용한다. 진짜 글은 `pages_text.pg_fail_config`(실패 알림 — 이름 자리 앞 절)와 `pg_fail_repo_invalid`(첫 문장)다.
    (O4 보고 부록 D 의 한 줄은 '…줄이 있어요…' 로 글자가 달랐고 '압축을 풀었거나 남에게 받은 폴더는 거절된다' 로 일반화해 틀렸다 — 위험한 줄이 없는 폴더는 통과하고 `.git` 이 없는 폴더는 다른 글로 거절된다.)"""

    PLACES = (("docs/SECURITY.md", "3. **O1(Pages) — T1**", "운영자 시험 순서 3번"), ("docs/SECURITY.md", "- **화면 문장**: 거절은 기존 코드", "GITCFG 절 '화면 문장'"),
              ("docs/TROUBLESHOOTING.md", "- **낯선 폴더를 고르자", "문제 해결 GITCFG 항목"), ("docs/PERSONAL_PC_TEST_V1_DRAFT.md", "- [ ] **9-1a.", "시험지 9-1a"))

    def quotes(self):
        config = T["pg_fail_config"].split("{names}")[0] + "…"                      # '이 폴더의 Git 설정에 위험할 수 있는 줄이 있어 아무것도 하지 않았어요. 설정 이름: …'
        repo = T["pg_fail_repo_invalid"].split(".")[0]                              # '연결한 폴더가 chanceblog 저장소가 아니에요'
        return config, repo

    def test_the_four_places_quote_both_real_sentences_word_for_word(self):
        config, repo = self.quotes()
        self.assertTrue(config.startswith("이 폴더의 Git 설정에 위험할 수 있는 줄이 있어") and repo.endswith("저장소가 아니에요"), (config, repo))
        for rel, prefix, name in self.PLACES:
            line = doc_line(rel, prefix)
            with self.subTest(place=name):
                self.assertIn(config, line, f"{name}: 설정 줄 거절의 진짜 화면 글(이름 자리 앞 절 + '…')을 그대로 인용해야 한다")
                self.assertIn(repo, line, f"{name}: `.git` 이 없는 폴더 같은 다른 이유의 거절 글도 말해야 한다")

    def test_the_quoted_sentence_is_what_the_screen_really_says_for_a_config_refusal(self):
        config, _repo = self.quotes()
        failure = pages_adapter.failure_of(AppError("PAGES_LOCAL_REPO_INVALID", {"사유": "config", "설정": "core.fsmonitor"}))
        self.assertTrue(failure.user_message.startswith(config[:-1] + "core.fsmonitor"), failure.user_message)      # 인용에서 '…' 자리에 이름이 들어간 글이 알림의 시작이다
        self.assertEqual(failure.kind, "fix_setup")

    def test_the_step_three_line_does_not_generalise_who_is_refused(self):
        line = doc_line("docs/SECURITY.md", "3. **O1(Pages) — T1**")
        for needle in ("직접 `git clone` 한 저장소", "위험한 줄이 없는 폴더는 이 검사에 걸리지 않는다", "`.git` 이 없는 폴더(압축만 푼 것)"):
            self.assertIn(needle, line, needle)
        self.assertLess(line.index("직접 `git clone`"), line.index("제목이 '[시험]'"), "폴더 연결 안내가 시험 글 만들기보다 먼저다")

    def test_no_document_misquotes_the_refusal_or_says_every_unpacked_folder_is_refused(self):
        wrong = ("Git 설정에 위험할 수 있는 줄이 있어요", "압축을 풀었거나 남에게 받은 폴더는 설정 줄 검사", "압축을 풀었거나 남에게 받은 폴더는 모두 거절")
        for path in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
            text = path.read_text(encoding="utf-8")
            for fragment in wrong:
                self.assertNotIn(fragment, text, f"{path.name}: 틀린 인용이나 일반화가 있다: {fragment}")

    def test_the_other_refusal_reasons_say_what_the_step_three_line_says(self):
        """O6 · S2 4R-4 — 운영자 시험 순서 3번의 '다른 이유' 거절: `.git` 이 없거나 원격 주소(origin)가 chanceblog 가 아니면 **같은 일반 문장**, 가지가 main 이 아니거나 저장하지 않은 변경이 있으면 **다른 글**이다(화면이 오류 코드로 고르는 고정 문장)."""
        general = T["pg_fail_repo_invalid"]
        for detail in ("git 저장소의 맨 위 폴더가 아니다(.git 폴더가 없다)", "origin 이 chanceblog 가 아니다: (없음)"):
            with self.subTest(detail=detail):
                self.assertEqual(pages_adapter.failure_of(AppError("PAGES_LOCAL_REPO_INVALID", detail=detail)).user_message, general)
        not_main = pages_adapter.failure_of(AppError("PAGES_LOCAL_REPO_NOT_MAIN", {"브랜치": "dev"})).user_message
        dirty = pages_adapter.failure_of(AppError("PAGES_LOCAL_REPO_DIRTY", detail="바뀐 파일: x")).user_message
        self.assertEqual((not_main, dirty), (T["pg_fail_not_main"], T["pg_fail_repo_dirty"]))
        self.assertEqual(len({general, not_main, dirty}), 3, "세 거절의 글은 서로 다르다")
        line = doc_line("docs/SECURITY.md", "3. **O1(Pages) — T1**")
        for needle in ("원격 주소(origin)가 chanceblog 저장소가 아니면 아래와 같은 일반 문장으로", "가지가 main 이 아니거나 저장하지 않은 변경이 있으면 또 다른 글로 거절될 수 있다"):
            self.assertIn(needle, line, needle)
        self.assertNotIn("원격 주소나 가지·저장하지 않은 변경 같은 다른 이유로는 다른 글로", line, "원격 주소가 다른 폴더가 '다른 글' 로 거절된다는 반쪽 사실로 돌아가지 않는다")

    def test_the_closed_build_sentence_keeps_the_general_refusal(self):
        """O6 · S2 4R-2 — GITCFG 절 '화면 문장' 이 닫힌 판(1.0.0)을 사실대로 말한다: 설정 줄을 보지 않아 위험한 줄이 든 폴더도 그대로 연결되고, `.git` 이 없는 폴더 같은 다른 이유의 일반 문장 거절은 닫힌 판에도 있다.
        동작은 `test_open_config_reject.ClosedBuildFolderCheckTest` 가 진짜 `external.inspect_folder` 로 본다."""
        line = doc_line("docs/SECURITY.md", "- **화면 문장**: 거절은 기존 코드")
        for needle in ("위험한 줄이 든 폴더도 그대로 연결되고", "일반 문장 거절은 닫힌 판에도 있다"):
            self.assertIn(needle, line, needle)
        self.assertNotIn("두 문장도 나오지 않는다", line, "닫힌 판에서 일반 문장이 안 나온다는 반쪽 사실로 돌아가지 않는다")


class OperatorOrderNamesTest(unittest.TestCase):
    """O5 추가 지시 7 · S2 3차 후속 F-1·F-2·F-3 — SECURITY.md '운영자 시험 순서' 3–5번이 말하는 **단추·카드 이름이 진짜 화면 글자표에 글자 그대로 있다**(문서 → 글자표 방향). 낡은 이름('가지에 올리기'·'비교 링크' 같은 것)이 다시 생기면 빨개지고,
    순서에 목록에 없는 따옴표 이름이 새로 생겨도 빨개진다(이 목록에 더해 글자표와 견주게 한다). 운영자가 문서의 이름으로 화면을 찾으므로 이름이 틀리면 시험이 막힌다."""

    NAMES = (                                                                                 # (문서에 쓴 이름, 글자표 열쇠) — 값이 글자 그대로 같아야 하고 문서에는 따옴표('…')나 역따옴표(`…`)로 싼 이름으로 있어야 한다
        ("폴더 연결", "pg_btn_connect"), ("설정으로 가기", "pg_go_settings"), ("올리기 권한 확인", "pg_btn_access"), ("GitHub 에 올리기", "pg_btn_publish"), ("올리기", "pg_pub_ok"),
        ("주소 복사", "pg_btn_copy_link"), ("병합하지 않기로 했어요", "pg_btn_abandon"), ("정리하기", "pg_aban_ok"),
        ("키 등록", "keys_register"), ("로그인", "bg_login"), ("시작", "bg_login_start"), ("연결 확인", "bg_check"), ("맞아요", "bg_check_yes"), ("연결 끊기", "bg_disconnect"), ("끊기", "bg_disc_ok"),
        ("로그인 필요", "bg_state_login_needed"), ("Blogger 에 초안으로 저장", "bg_save"), ("초안으로 저장", "bg_save_ok"), ("초안 저장됨", "post_status_DRAFT_SAVED"),
        # OPENR R3 — 새 바탕의 새 길(시험 글 만들기·공개 주소 미리 채우기·구글 키 파일로 채우기·블로그 번호·내 블로그 가져오기·Blogger 용 승인)과 막혔을 때 돌아오는 길이 부르는 이름
        ("글 검토", "nav_posts"), ("글 가져오기", "post_import"), ("가져오기", "post_im_start"), ("블로그 관리", "nav_blogs"), ("블로그 추가", "blogs_add_title"), ("GitHub Pages", "blogs_kind_github"),
        ("사이트 주소", "bf_label_blog_ref_github"), ("저장 안 하고 나가기", "navroot_choice_discard"), ("병합했는지 확인", "pg_btn_merge_check"), ("취소", "pg_pub_cancel"), ("취소", "bg_login_cancel_dialog"),
        ("Blogger", "blogs_kind_blogger"), ("저장", "blogs_save"), ("저장", "keys_reg_save"), ("구글에서 받은 파일로 채우기", "keyfile_pick"), ("Blogger 연결", "bg_sec_title"), ("블로그 번호", "bf_label_blog_ref_blogger"),
        ("내 블로그 가져오기", "bgi_button"), ("한글", "bg_slot_ko"), ("영문", "bg_slot_en"), ("아니에요", "bg_check_no"), ("삭제", "keys_act_delete"), ("Blogger 초안", "bg_post_title"),
        ("Blogger 용으로 검토 시작", "bg_review_start"), ("승인하기", "bg_approve"), ("승인", "bg_approve_ok"),
        ("Markdown 글", "post_im_kind_markdown"), ("분야", "post_pv_category"), ("언어", "post_pv_lang"), ("대표 이미지 주소", "post_pv_image"), ("검토 시작", "post_pv_start"),
        ("승인하기", "post_approve"), ("승인", "post_confirm_ok"), ("GitHub Pages", "post_platform_github_pages"), ("발행·연결", "conn_group_publish"),
        # OPENR N-2 — 키 등록 창은 두 단계다(첫 화면 '취소'·'다음', 확인 화면 '이전'·'저장')이고 키 삭제는 확인창('지우기')을 거친다 — 문서가 부르는 단추·제목 이름
        ("다음", "keys_reg_next"), ("취소", "keys_reg_cancel"), ("이전", "keys_reg_back"), ("이 키를 저장할까요?", "keys_reg_confirm_title"), ("지우기", "keys_del_ok"),
        # OPENR WIP 9 — Pages 검토는 두 단계다(글 상세의 '검토 시작' 이 'GitHub Pages 검토 값' 창을 열고, 값을 채운 뒤 그 창의 '검토 시작' 으로 시작한다)
        ("GitHub Pages 검토 값", "post_pv_title"),
    )
    DERIVED = (("저장소 연결에서 가져와 미리 채웠어요", "blogs_ref_prefilled"), ("GitHub 에서 합친 뒤", "flow_next_merge"), ("클라이언트 ID와 클라이언트 시크릿 칸을 채웠어요", "keyfile_filled"),
               ("블로그 번호가 아직 없어요", "bg_why_no_blog_id"), ("연결 확인이 필요해요", "bg_save_need_check"),
               ("이 글은 영문이 많이 들어 있어요", "bg_save_lang_en"))                       # (문서가 따옴표로 인용한 앞 구절, 글자표 열쇠) — 그 문장의 시작이 진짜 화면 글과 글자까지 같아야 한다(마지막은 영문 글을 '한글' 칸에 저장하려 할 때 확인창에 더 보이는 경고 — WIP 9)
    NOT_UI = ("[시험]", "git clone", ".git", "같은 글을 한 번 더 저장", "R3·R4 둘 다 필수")  # 화면 글자표 밖의 따옴표 글 — 시험 글 제목 표지·명령·폴더 이름, 문서가 자기 말을 인용한 것(옛 R4 문장·병합 조건 이름). 구글 화면의 이름은 따옴표로 쓰지 않는다(WIP 9 — 구글 쪽 표시가 바뀔 수 있어 문서는 '구글 쪽 표시를 따른다' 고만 적는다)
    STALE = ("가지에 올리기", "비교 링크", "병합 확인", "공개 확인", "다시 로그인")               # 화면에 없는 옛 이름(`pg_btn_publish`·`pg_btn_merge_check`·`pg_btn_deploy` 의 낭독 글·소스 주석에만 남은 말) — '다시 로그인' 은 글자표에 있지만 이미 로그인한 칸의 글이라 끊은 뒤의 단추 이름으로는 틀린다(4R-1, 상태까지는 `OperatorOrderLoginStateTest`)
    AUTOMATIC_TESTS = (("UnknownOutcomeTest", "test_a_connection_lost_after_the_server_stored_the_post_adopts_it_without_a_second_send"),    # R4 의 원래 뜻(같은 글을 두 번 보내지 않는다)을 지키는 자동 시험 — 5번과 D-959 가 이름으로 말한다(4R-3)
                       ("StaleJournalTest", "test_the_same_post_is_adopted_on_the_next_press_and_nothing_is_sent_again"),
                       ("JournalAndLockTest", "test_a_second_press_for_the_same_post_and_slot_while_one_runs_is_refused"))
    TEST_REFS = ("tests/test_blogger_save.py",) + tuple(cls for cls, _name in AUTOMATIC_TESTS) + tuple(name for _cls, name in AUTOMATIC_TESTS)      # 5번이 역따옴표로 말하는 시험 쪽 이름 — 화면 이름이 아니라 시험 이름이다

    def lines(self):
        """3·4·5번 줄과 그 밑의 '   - ' 줄들(준비·함께 보기·막히면 — OPENR R3)."""
        section = ds.section_after((ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8"), "### 운영자 시험 순서")
        rows = section.split("\n")
        self.assertEqual(len([line for line in rows if line.startswith(("3. ", "4. ", "5. "))]), 3, "운영자 시험 순서에 3·4·5번 줄이 하나씩 있다")
        return "\n".join(line for line in rows if line.startswith(("3. ", "4. ", "5. ", "   - ")))

    def test_every_listed_name_is_a_real_ui_text_and_the_order_quotes_it(self):
        text = self.lines()
        for name, key in self.NAMES:
            with self.subTest(name=name):
                self.assertEqual(T[key], name, f"글자표 {key} 의 글이 문서의 이름과 다르다")
                self.assertTrue(f"'{name}'" in text or f"`{name}`" in text, f"운영자 시험 순서 3–5번에 '{name}' 이 따옴표로 나오지 않는다 — 문서와 이 목록을 맞춘다")
        self.assertEqual(cn.PURPOSES["github_repo"].label, "GitHub 저장소", "설정 카드 이름")
        self.assertIn("'GitHub 저장소'", text)
        self.assertEqual(cn.PURPOSES["blogger"].label, "Blogger", "설정의 키 카드 이름 — 4번 준비 1 이 '설정의 'Blogger' 카드' 로 부른다")
        self.assertIn("설정의 '발행·연결' 줄을 펼쳐 'Blogger' 카드에서 '키 등록'", text)
        for prefix, key in self.DERIVED:
            with self.subTest(sentence=prefix):
                self.assertTrue(T[key].startswith(prefix), f"글자표 {key} 의 글이 문서가 인용한 앞 구절 '{prefix}' 로 시작하지 않는다")
                self.assertTrue(f"'{prefix}'" in text or f"`{prefix}`" in text, f"운영자 시험 순서 3–5번에 '{prefix}' 이 따옴표로 나오지 않는다")
        part = T["pg_result_link"].split(":")[0]                                              # 올린 뒤 화면에 나오는 줄의 앞 절 '비교 주소(글자로만 보여요)'
        self.assertEqual(part, "비교 주소(글자로만 보여요)")
        self.assertIn(f"'{part}'", text)

    def test_no_stale_name_is_back_and_no_quoted_name_is_unlisted(self):
        text = self.lines()
        for stale in self.STALE:
            self.assertNotIn(stale, text, f"화면에 없는 옛 이름이 운영자 시험 순서에 다시 생겼다: {stale}")
        known = ({name for name, _key in self.NAMES} | set(self.NOT_UI) | set(self.TEST_REFS) | {prefix for prefix, _key in self.DERIVED}
                 | {"GitHub 저장소", T["pg_result_link"].split(":")[0], T["pg_fail_config"].split("{names}")[0] + "…", T["pg_fail_repo_invalid"].split(".")[0]})
        quoted = [first or second for first, second in re.findall(r"'([^']+)'|`([^`]+)`", text)]
        self.assertGreater(len(quoted), 20, "따옴표 이름을 찾지 못했다 — 빈 실험이다")
        unknown = [name for name in quoted if name not in known]
        self.assertEqual(unknown, [], "운영자 시험 순서에 목록에 없는 따옴표 이름이 있다 — 화면 글자표에서 찾아 `NAMES` 에 더하거나 화면 밖의 글이면 `NOT_UI` 에 이유와 함께 더한다")

    def test_the_old_wrong_sentence_of_the_fifth_step_is_gone_and_it_points_at_the_correcting_decision(self):
        text = self.lines()
        self.assertNotIn("같은 글을 한 번 더 저장", text.replace("옛 문장 '같은 글을 한 번 더 저장'", ""), "R4 는 화면에서 할 수 없는 옛 방법('한 번 더 저장')을 시키지 않는다")
        self.assertIn("D-959", text)
        decision = [line for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").split("\n") if line.startswith("| D-959 |")]
        self.assertEqual(len(decision), 1)
        for needle in ("D-952", "R3·R4 둘 다 필수", "초안 저장됨", "OperatorOrderNamesTest", "OperatorOrderLoginStateTest"):
            self.assertIn(needle, decision[0], needle)
        d952 = [line for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").split("\n") if line.startswith("| D-952 |")]
        self.assertNotIn("D-959", d952[0], "D-952 의 본문은 과거 기록이라 고치지 않는다")

    def test_the_automatic_tests_that_keep_the_original_meaning_of_r4_exist_and_the_fifth_step_and_d959_name_them(self):
        """O6 · S2 4R-3 — R4 는 화면에서 하는 확인(저장한 글에 단추가 다시 보이지 않고 초안이 하나뿐)으로 정정됐으니 R4 의 원래 뜻(같은 글을 두 번 보내지 않는다)은 자동 시험이 지킨다.
        그 시험들이 `tests/test_blogger_save.py` 에 실제로 있고(묶음·이름) 5번과 D-959 가 이름으로 말하는지 본다 — 이름이 바뀌면 문서와 이 목록을 함께 고친다."""
        tree = ast.parse((HERE / "test_blogger_save.py").read_text(encoding="utf-8"))
        methods = {node.name: {item.name for item in node.body if isinstance(item, ast.FunctionDef)} for node in tree.body if isinstance(node, ast.ClassDef)}
        steps = self.lines()
        decision = next(line for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").split("\n") if line.startswith("| D-959 |"))
        for where, text in (("운영자 시험 순서 3–5번", steps), ("D-959", decision)):
            self.assertIn("tests/test_blogger_save.py", text, where)
        for cls, name in self.AUTOMATIC_TESTS:
            with self.subTest(test=name):
                self.assertIn(name, methods.get(cls, set()), f"tests/test_blogger_save.py 의 {cls} 에 {name} 이 없다")
                self.assertIn(f"`{name}`", steps, "운영자 시험 순서 5번이 이 시험을 이름으로 말한다")
                self.assertIn(name, decision, "D-959 가 이 시험을 이름으로 말한다")

    def test_the_key_registration_window_is_written_as_the_two_steps_it_has_and_the_key_delete_goes_through_its_confirm_dialog(self):
        """OPENR N-2 — 키 등록 창은 두 단계다: 첫 화면(입력)에는 '취소'·'다음' 뿐이고 '저장' 은 '다음' 으로 간 확인 화면('이 키를 저장할까요?')에만 있다(거기서 '이전' 으로 돌아간다).
        운영자 시험 순서 4번 준비 1 과 BLOGGER_SETUP.md 화면 순서 ① 이 '저장' 을 첫 화면에서 찾게 쓰면 운영자가 R1 준비에서 헛되이 멈춘다 — 글이 '다음' → 확인 화면 → '저장' 순서로 쓰였는지와,
        창의 단계 논리(첫 화면에서는 저장이 불가능하고 '다음' 뒤 확인 단계에서만 가능, '이전' 은 첫 화면으로)가 글의 말과 같은지 진짜 초안으로 본다. 키 삭제·연결 끊기가 확인창을 거친다고 글이 적었는지도 본다."""
        with cs.only_open("BLOGGER_OAUTH_INPUT"):                                                # 입력 스위치가 열린 판의 Blogger 키 카드 — 출하 표가 어떻든 같은 창이다
            info = next(item for item in services.sample_connections("not_connected") if item.key == "blogger")
        self.assertTrue(info.takes_keys and info.fields, "입력 스위치가 열리면 Blogger 키 카드에 입력 칸이 있다")
        draft = keys_view.RegisterDraft(info)
        first = draft.vm()
        self.assertEqual((first["step"], first["buttons"]["save"]["enabled"]), ("input", False), "첫 화면에서는 저장할 수 없다 — '저장' 은 확인 화면에만 있다")
        self.assertEqual((first["buttons"]["cancel"], first["buttons"]["next"]), ("취소", "다음"))
        self.assertTrue(draft.go_confirm({}), "'다음' 으로 확인 화면에 간다")
        second = draft.vm()
        self.assertEqual((second["step"], second["confirm"]["title"], second["buttons"]["back"], second["buttons"]["save"]["text"], second["buttons"]["save"]["enabled"]),
                         ("confirm", "이 키를 저장할까요?", "이전", "저장", True), "확인 화면에 '이전'·'저장' 이 있고 저장은 이 화면에서만 켜진다")
        draft.back()
        self.assertEqual(draft.vm()["step"], "input", "'이전' 은 첫 화면으로 돌아간다")
        line = next(row for row in self.lines().split("\n") if row.startswith("   - **준비 1"))
        places = [line.find(f"'{token}'") for token in ("다음", "이 키를 저장할까요?", "저장")]
        self.assertTrue(all(place >= 0 for place in places) and places == sorted(places), "운영자 시험 순서 4번 준비 1 은 '다음' → 확인 화면 → '저장' 순서로 쓴다 — '저장' 을 첫 화면에서 찾게 쓰지 않는다")
        self.assertIn("창은 두 단계다", line)
        setup = (ROOT / "docs" / "BLOGGER_SETUP.md").read_text(encoding="utf-8")
        screen = next(row for row in setup.split("\n") if row.startswith("**화면에서 하는 순서**"))
        first_step = screen[screen.index("①"):screen.index("②")]
        places = [first_step.find(f"`{token}`") for token in ("다음", "이 키를 저장할까요?", "저장")]
        self.assertTrue(all(place >= 0 for place in places) and places == sorted(places), "BLOGGER_SETUP.md 화면 순서 ① 도 '다음' → 확인 화면 → '저장' 순서다")
        self.assertIn("창은 두 단계다", first_step)
        self.assertEqual((T["keys_act_delete"], T["keys_del_title"], T["keys_del_ok"]), ("삭제", "키를 지울까요?", "지우기"), "키 삭제는 확인창('지우기')을 거친다")
        self.assertIn("'삭제'(확인창에서 '지우기')", self.lines())
        self.assertEqual((T["bg_disconnect"], T["bg_disc_title"], T["bg_disc_ok"]), ("연결 끊기", "Blogger 연결을 끊을까요?", "끊기"), "연결 끊기도 확인창('끊기')을 거친다")
        self.assertIn("`연결 끊기` → 확인 창에서 `끊기`", screen)


class OperatorOrderNewPathsTest(unittest.TestCase):
    """OPENR R3 — 운영자 시험 순서 3–5번 밑의 새 줄(**준비**·**함께 보기**·**막히면**)이 말하는 사실이 **진짜 화면·규칙과 같다**.
    새 바탕에서 생긴 길(시험 글 만들기·Pages 공개 주소 미리 채우기·구글 키 파일로 채우기·블로그 번호 정하기·내 블로그 가져오기·Blogger 용 승인)이 옛 순서에는 없어서
    운영자가 '연결 확인' 이 꺼진 채 막히는 길이 있었다(로그인만 하면 블로그 번호가 없어 꺼진다). 이 시험은 문서가 말한 모양을 진짜 컨트롤러·글자표·규칙 함수에 대어 본다(접속·Qt 없음).
    번호 줄 1–5 와 판정 기준(D-952)은 그대로이고 새 줄은 판정 조건이 아니라는 것도 못박는다."""

    EN, KO = "blogger_en", "blogger_ko"

    def section(self):
        return ds.section_after((ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8"), "### 운영자 시험 순서")

    def numbered(self, number):
        return next(line for line in self.section().split("\n") if line.startswith(f"{number}. "))

    def bullets(self):
        """{번호: [그 번호 줄 바로 밑의 '   - ' 줄들]}."""
        found, current = {}, None
        for line in self.section().split("\n"):
            if line[:3] in ("1. ", "2. ", "3. ", "4. ", "5. "):
                current = line[0]
                found[current] = []
            elif line.startswith("   - ") and current is not None:
                found[current].append(line)
            else:
                current = None
        return found

    def connection_row(self, slot, **fake):
        provider = blogger_fake.FakeBloggerProvider(**fake)
        connection = blogger_view.BloggerController(provider, jobs.JobRunner())
        connection.data = blogger.BloggerData(tuple(provider._state(key) for key in blogger.SLOTS), sample=True)
        connection.state = "normal"
        with cs.only_open("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"):
            view = connection.connection_view()
        return {item["slot"]: item for item in view["slots"]}[slot]

    def test_each_step_has_the_lines_it_needs_and_ends_with_its_own_stuck_line(self):
        bullets = self.bullets()
        tags = {number: [re.match(r"   - \*\*(준비|함께 보기|막히면)", line).group(1) for line in lines] for number, lines in bullets.items()}
        self.assertEqual(tags, {"1": [], "2": [], "3": ["준비", "함께 보기", "함께 보기", "막히면"], "4": ["준비", "준비", "함께 보기", "막히면"], "5": ["준비", "막히면"]})
        for number in "345":
            last = bullets[number][-1]
            self.assertTrue(last.startswith(f"   - **막히면({number}번)**"), number)
            self.assertIn("돌아", last, f"{number}번의 막히면 줄이 어디로 돌아오는지 말한다")
        for number in "345":
            self.assertTrue(self.numbered(number).startswith(f"{number}. **O"), "번호 줄은 그대로 O1·O2·O3 단계 줄이다")

    def test_the_intro_names_the_four_closed_names_and_the_judgement_says_which_lines_are_conditions(self):
        intro = self.section().split("\n")[2]
        self.assertEqual(sorted(cs.STAYS_OFF), ["LOCAL_OCR", "NET_AI_ASSIST", "NET_UPDATE_CHECK", "UPDATE_APPLY"])
        for name in cs.STAYS_OFF:
            self.assertIn(f"`{name}`", intro, name)
        for word in ("닫힌 채인 것은", "넷이다", "**준비**", "**함께 보기**", "**막히면**", "합격 조건이 아니다"):
            self.assertIn(word, intro, word)
        self.assertNotIn("켜졌", intro, "닫힌 이름이 켜졌다고 읽히지 않는다")
        judge = next(line for line in self.section().split("\n") if line.startswith("**판정(D-952 와 같다)**"))
        for needle in ("1–3", "1–4", "1–5", "**함께 보기** 줄", "합격 조건이 아니다", "**준비** 줄", "그 번호 줄의 실패로 센다", "공개 주소 미리 채우기", "구글에서 받은 파일로 채우기", "내 블로그 가져오기", "진행 안내줄"):
            self.assertIn(needle, judge, needle)

    def test_the_blog_number_step_sits_between_login_and_connection_check_and_the_screen_agrees(self):
        line = self.numbered("4")
        start = line.index("R1 '")                                                                  # 머리말의 'R1·R2' 가 아니라 R1 문장의 시작
        r1 = line[start:line.index("R2 '", start)]
        places = [r1.index(word) for word in ("'키 등록'", "'로그인'", "블로그 번호 정하기", "'연결 확인'")]
        self.assertEqual(places, sorted(places), "R1 의 순서는 키 등록 → 로그인 → 블로그 번호 정하기 → 연결 확인이다")
        stuck = self.connection_row(self.KO, logged_in=(self.KO,), entries=(self.KO,), blog_ids=())
        self.assertEqual((stuck["check"]["enabled"], stuck["check"]["why"]), (False, T["bg_why_no_blog_id"]), "로그인만 마치고 번호가 없는 칸은 '연결 확인' 이 꺼져 있고 이유가 문서가 인용한 글이다")
        self.assertTrue(stuck["login"]["enabled"])
        self.assertIn("블로그 관리", stuck["blog_missing"], "설정의 연결 구역이 번호를 어디서 넣는지 안내한다")
        text = "\n".join(self.bullets()["4"])
        for needle in ("설정의 'Blogger 연결' 구역에도 어디서 넣는지 안내가 있다", "블로그 번호가 없어서 '연결 확인' 이 꺼져 있고", "그러면 로그인 전에 먼저 해도 된다", "로그인을 마친 칸에서만"):
            self.assertIn(needle, text, needle)
        done = self.connection_row(self.KO, logged_in=(self.KO,), entries=(self.KO,))
        self.assertEqual((done["check"]["enabled"], done["blog_missing"]), (True, ""), "번호를 넣으면 '연결 확인' 이 켜진다")

    def test_the_save_button_reasons_the_fifth_step_quotes_are_the_real_ones(self):
        post = types.SimpleNamespace(revision=1)
        slot_post = types.SimpleNamespace(status=sorted(br.SAVEABLE)[0], summary=object(), rendered_revision=1)

        def reason(state, blog_id_ok):
            return br.save_state(post, slot_post, types.SimpleNamespace(state=state, blog_id_ok=blog_id_ok), busy=False, restoring=False, draft_open=True)

        self.assertEqual(reason("needs_check", True), (False, "bg_save_need_check"))
        self.assertEqual(reason(br.STATE_CONNECTED, False), (False, "bg_why_no_blog_id"))
        self.assertEqual(reason(br.STATE_CONNECTED, True), (True, ""))
        text = "\n".join(self.bullets()["5"])
        for needle in ("'연결 확인이 필요해요' 로 시작하면", "'블로그 번호가 아직 없어요' 면 4번의 준비 2 로 돌아간다", "24시간", "시험 글은 사진이 없는 글이어야 한다"):
            self.assertIn(needle, text, needle)
        self.assertIn("24시간", T["bg_save_need_check"])

    def test_the_slot_story_of_the_fourth_step_is_the_real_one(self):
        self.assertEqual(bf.KIND_SLOTS["blogger"], ("blogger_ko", "blogger_en"), "처음 만든 Blogger 카드가 한글 칸이고 둘째가 영문 칸이다")
        self.assertEqual((T["bg_slot_ko"], T["bg_slot_en"]), ("한글", "영문"))
        self.assertIn("첫째", T["bg_pair_ko"])
        self.assertIn("둘째", T["bg_pair_en"])
        self.assertEqual(cn.BLOGGER_SLOT_NAMES, ("영문", "한글"), "키 등록의 별칭 칩은 영문이 먼저라 처음에는 영문이 골라진다")
        controller = blogs_controller("empty")
        self.assertEqual(blogs_start_new(controller, "blogger"), self.KO, "처음 만든 Blogger 카드는 한글 칸")
        self.assertEqual(blogs_field(controller, "blog_ref")["label"], T["bf_label_blog_ref_blogger"], "새 Blogger 폼의 번호 칸 이름")
        text = "\n".join(self.bullets()["4"])
        for needle in ("처음에는 '영문' 이 골라져 있다", "처음 만든 Blogger 카드가 '한글' 칸이고 둘째 카드가 '영문' 칸", "'블로그 번호' 칸에 번호를 넣은 뒤 '저장' 을 누른다"):
            self.assertIn(needle, text, needle)

    def test_the_import_box_story_of_the_fourth_step_is_the_real_one(self):
        with cs.only_open(*cs.APPROVED_OPEN):                                                                  # 운영자 시험 순서는 승인한 여섯을 연 판의 이야기다 — 출하 표가 되돌려져도 문서의 순서는 그대로 남으므로 표가 아니라 승인한 여섯으로 세계를 만든다
            provider, _runner, connection, importer = make_import_box(logged_in=(self.KO,))                  # 영문 칸은 로그인 전, 한글 칸은 로그인함
            before = importer.view(self.EN, connection)
            self.assertEqual((before["visible"], before["button"], before["line"]["text"]), (True, None, T["bgi_login_needed"]), "로그인하지 않은 칸은 단추 없이 안내 줄만")
            ready = importer.view(self.KO, connection)
            self.assertEqual((ready["button"]["text"], ready["button"]["enabled"]), (T["bgi_button"], True))
            self.assertEqual(provider.calls, [], "그리기만으로는 구글에 묻지 않는다")
            read_import_list(importer, connection, self.KO)
            listed = importer.view(self.KO, connection)
            self.assertTrue(listed["chips"], "블로그 이름 단추들이 나온다")
            self.assertEqual(listed["line"]["text"], T["bgi_found"].format(n=len(listed["chips"])), "찾은 개수를 말하는 줄")
            self.assertEqual(listed["button"]["text"], T["bgi_button_again"])
        for key in (name for name in T if name.startswith("bgi_fail_")):
            self.assertTrue(T[key].endswith("아무것도 바뀌지 않았어요."), f"{key}: 실패 문장은 아무것도 바뀌지 않았다고 말한다")
        text = "\n".join(self.bullets()["4"])
        for needle in ("로그인하지 않은 칸에서는 단추 없이 로그인하라는 안내 줄만 보이고", "알려진 한계", "가짜 구글로만"):
            self.assertIn(needle, text, needle)

    def test_the_key_file_story_of_the_fourth_step_is_the_real_one(self):
        self.assertIn("저장", T["keyfile_filled"])
        for key in ("keyfile_web_app", "keyfile_not_json"):
            self.assertTrue(T[key].endswith("칸은 그대로예요."), f"{key}: 거절 문장은 칸이 그대로라고 말한다")
        self.assertIn("앱은 그 파일을 지우지 않아요", T["keyfile_stays"])
        text = "\n".join(self.bullets()["4"])
        for needle in ("앱은 그 파일을 지우지 않으므로 저장한 뒤 이 컴퓨터에서 직접 지운다", "칸만 채워질 뿐 저장은 '저장' 을 눌러야 한다", "이유를 말하는 거절 문장이 나오고 칸은 그대로다"):
            self.assertIn(needle, text, needle)

    def test_the_pages_prefill_story_of_the_third_step_is_the_real_one(self):
        controller = blogs_controller("empty", site_address=PREFILL_ADDRESS)
        key = blogs_start_new(controller, "github")
        view = blogs_field(controller, "blog_ref")
        self.assertEqual((key, view["label"], view["value"], view["extra"]), ("github_pages", T["bf_label_blog_ref_github"], PREFILL_ADDRESS, T["blogs_ref_prefilled"]))
        self.assertEqual(blogs_drive(controller, controller.start_save)[1], "ok")
        self.assertEqual(controller.kind_free("github"), 0, "GitHub Pages 자리는 하나뿐이다")
        controller.open_picker()
        self.assertIsNone(controller.start_adding("github"), "이미 연결되어 있으면 새 폼이 열리지 않는다")
        text = "\n".join(self.bullets()["3"])
        for needle in ("자리가 하나뿐이라 새 폼이 열리지 않으니 이 확인은 건너뛴다", "앱은 이 주소가 맞는지 확인하지 않는다", "사용자 지정 도메인이면 직접 고친다", "합격 조건 아님"):
            self.assertIn(needle, text, needle)

    def test_the_blogger_setup_guide_says_what_the_screen_says_and_its_screen_order_has_the_blog_number_step(self):
        """`docs/BLOGGER_SETUP.md` — 옛 문장 '구글 화면의 JSON 은 받을 필요가 없다' 는 앱에 파일 채우기 단추가 생긴 뒤 거짓이었다. 이름은 진짜 화면 글이고, '화면에서 하는 순서' 에 블로그 번호 단계가 있다."""
        text = (ROOT / "docs" / "BLOGGER_SETUP.md").read_text(encoding="utf-8")
        self.assertNotIn("받을 필요가 없다", text, "구글에서 받은 JSON 파일로 칸을 채우는 단추가 있어서 낡은 말이다")
        for key in ("keyfile_pick", "bgi_button", "bf_label_blog_ref_blogger", "blogs_add_title", "blogs_save", "conn_group_publish"):
            self.assertIn(f"`{T[key]}`", text, f"BLOGGER_SETUP.md 가 화면 글 {key}({T[key]}) 를 역따옴표 이름으로 말한다")
        self.assertIn("`" + T["bg_why_no_blog_id"].rstrip(".") + "`", text)
        line = next(item for item in text.split("\n") if item.startswith("**화면에서 하는 순서**"))
        places = [line.index(mark) for mark in "①②③④⑤⑥⑦"]
        self.assertEqual(places, sorted(places), "화면에서 하는 순서의 번호가 ①에서 ⑦까지 차례로 이어진다")
        self.assertNotIn("⑧", line)
        step3 = line[places[2]:places[3]]
        for word in ("블로그 관리", "`블로그 추가`", "`블로그 번호`", "`내 블로그 가져오기`", "`한글` 칸", "`연결 확인` 이 꺼져 있고"):
            self.assertIn(word, step3, word)
        self.assertLess(line.index("`연결 확인` →"), line.index("`Blogger 에 초안으로 저장` →"), "연결 확인이 저장보다 먼저다")
        self.assertLess(places[3], line.index("`연결 확인` →"), "④가 연결 확인이다")

    def test_the_progress_line_warning_and_the_test_post_path_of_the_third_step_are_real(self):
        self.assertIn("합친 뒤", T["flow_next_merge"])
        self.assertIn("병합했는지 확인", T["flow_next_merge"], "진행 안내줄이 병합 확인을 누르라고 권한다 — 이 시험은 따르지 않는다")
        self.assertEqual((T["nav_posts"], T["post_import"], T["post_im_start"]), ("글 검토", "글 가져오기", "가져오기"))
        self.assertIn("어디에도 올라가지 않아요", T["post_im_intro"])
        self.assertEqual(gate.LENGTH_MIN, {"ko": 1000, "en": 1500}, "문서가 말하는 시험 글의 분량 기준(올리기 관문)")
        self.assertEqual((T["post_pv_title"], T["post_review_start"], T["post_confirm_ok"]), ("GitHub Pages 검토 값", "검토 시작", "승인"))
        text = "\n".join(self.bullets()["3"])
        for needle in ("안내줄이 아니라 위 순서(PR 닫기 → '병합하지 않기로 했어요')를 따른다", "'병합했는지 확인' 은 누르지 않는다", "가져오기만으로는 아무 데도 올라가지 않는다", "다음 할 일을 한 줄로 알려 준다",
                       "한글 1000자·영문 1500자 이상의 중립 설명 글", "Blogger 초안 저장에는 분량 검사가 없다", "대표 이미지 주소는 빈칸으로 둘 수 없다"):
            self.assertIn(needle, text, needle)


class OldButtonNamesAreGoneFromTheDocsTest(unittest.TestCase):
    """O5 점검 — 운영자 시험 순서 밖의 문서에도 화면에 없는 옛 단추 이름('가지에 올리기'·'병합 확인'·'공개 확인')이 따옴표로 남아 있었다(README 글 검토 화면 문장·SECURITY.md PUBPR 절 T1·T2 표와 '병합 확인' 문장·
    ARCHITECTURE.md 의 `PUSHED` 설명 — 모두 진짜 이름으로 고쳤다). 결정 기록(`DECISIONS*.md`)은 과거 기록이라 뺀 모든 문서에서 옛 이름이 따옴표·역따옴표로 다시 나오면 빨개진다.
    옛 이름을 일부러 말하는 줄(낡은 이름·옛 이름·옛 말·옛 문장·화면에 없다고 적은 줄)은 허용한다. 운영자 시험 순서 3–5번의 이름은 `OperatorOrderNamesTest` 가 따로 글자표와 견준다."""

    OLD = ("가지에 올리기", "병합 확인", "공개 확인")
    REAL = {"pg_btn_publish": "GitHub 에 올리기", "pg_btn_merge_check": "병합했는지 확인", "pg_btn_deploy": "공개 주소 확인"}   # 옛 이름 자리에 쓴 진짜 단추 이름 — 글자표 값과 같아야 한다
    TALKING_ABOUT_THE_OLD_NAME = ("낡은 이름", "옛 이름", "옛 말", "옛 문장", "화면에 없")

    def documents(self):
        return [ROOT / "README.md"] + sorted(path for path in (ROOT / "docs").glob("*.md") if not path.name.startswith("DECISIONS"))

    def test_the_names_that_replaced_them_are_the_real_screen_texts(self):
        for key, name in self.REAL.items():
            with self.subTest(key=key):
                self.assertEqual(T[key], name, f"글자표 {key} 의 글이 문서가 쓰는 진짜 단추 이름과 다르다")

    def test_no_document_but_the_decision_log_quotes_an_old_button_name(self):
        quotes = [f"'{name}'" for name in self.OLD] + [f"`{name}`" for name in self.OLD] + [f"‘{name}’" for name in self.OLD]
        paths = self.documents()
        self.assertGreater(len(paths), 10, "문서를 찾지 못했다 — 빈 실험이다")
        hits = []
        for path in paths:
            for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
                if any(quote in line for quote in quotes) and not any(word in line for word in self.TALKING_ABOUT_THE_OLD_NAME):
                    hits.append(f"{path.name}:{number}")
        self.assertEqual(hits, [], "화면에 없는 옛 단추 이름이 따옴표로 남은 줄 — 'GitHub 에 올리기'·'병합했는지 확인'·'공개 주소 확인' 으로 바로잡는다(옛 이름을 일부러 말하는 줄이면 '옛 이름' 같은 말을 함께 적는다)")

    def test_the_places_that_were_fixed_say_the_real_names(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        security = (ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8")
        architecture = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
        self.assertIn("글 상세의 'GitHub 에 올리기' 를 눌러", readme)
        rows = [line for line in security.split("\n") if line.startswith(("| T1 | 운영자 |", "| T2 | 운영자 |"))]
        self.assertEqual(len(rows), 2, "PUBPR 절의 T1·T2 표 줄이 하나씩 있다")
        for needle in ("'GitHub 에 올리기'", "'주소 복사'"):
            self.assertIn(needle, rows[0], needle)
        for needle in ("'병합했는지 확인'", "'공개 주소 확인'"):
            self.assertIn(needle, rows[1], needle)
        self.assertIn("앱은 사용자가 '병합했는지 확인' 을 누를 때만", security)
        self.assertIn("사용자가 '병합했는지 확인' 을 눌러", architecture)


class OperatorOrderLoginStateTest(bfs.FlowCase):
    """O6 · S2 4R-1 — 운영자 시험 순서 4번이 '연결 끊기' 뒤에 찾으라고 하는 단추('로그인')와 칸 상태('로그인 필요')를 **진짜 서비스로 로그인하고 끊어 본 카드**와 견준다.
    `OperatorOrderNamesTest` 는 이름이 글자표에 **있는지**만 봐서 '다시 로그인'(이미 로그인한 칸에서만 보이는 글)을 끊은 뒤의 단추로 적은 틀린 문장을 못박았었다 — 이름이 어느 상태에서 보이는지는 이 시험이 지킨다.
    세계는 서비스 시험과 같은 가짜 구글 세계(`FlowCase`)다(접속 없음) — 진짜 서비스 어댑터가 읽은 상태를 진짜 컨트롤러가 그린다."""

    def setUp(self):
        super().setUp()
        self.adapter = blogger_adapter.ServiceBloggerProvider(context_factory=lambda data_dir=None: self.ctx)

    def row(self, slot="blogger_en"):
        opened = open_state.OpenState(blogger_login=True, blogger_draft=True, blogger_input=True)
        with mock.patch.object(open_state, "read_open_state", return_value=opened):
            controller = blogger_view.BloggerController(self.adapter, jobs.JobRunner())
            controller.apply_loaded(self.adapter.load_state(lambda *args, **kwargs: None, lambda: False))
            return {item["slot"]: item for item in controller.connection_view()["slots"]}[slot]

    def names_in_the_order(self):
        """운영자 시험 순서 4번의 R2 끝에서 읽은 (단추 글, 칸 상태 글)."""
        section = ds.section_after((ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8"), "### 운영자 시험 순서")
        line = next(item for item in section.split("\n") if item.startswith("4. "))
        found = re.search(r"R2 .*→ '([^']+)'\(끊으면 칸의 상태가 '([^']+)' 로 돌아가", line)
        self.assertIsNotNone(found, "운영자 시험 순서 4번의 R2 끝이 \"→ '단추'(끊으면 칸의 상태가 '상태' 로 돌아가 …)\" 모양이다")
        return found.groups()

    def test_the_card_shows_the_button_and_the_state_the_order_names_after_a_real_disconnect(self):
        button, state_text = self.names_in_the_order()
        before = self.row()                                                       # 클라이언트 정보만 등록한 칸 — 끊은 뒤와 같은 모양
        self.assertEqual((before["state"], before["state_text"], before["login"]["text"]), ("login_needed", state_text, button))
        self.login()                                                              # 가짜 구글로 로그인 — 이제 로그인한 칸이다
        logged_in = self.row()
        self.assertNotEqual(logged_in["state"], "login_needed")
        self.assertEqual(logged_in["login"]["text"], T["bg_login_again"], "'다시 로그인' 은 이미 로그인한 칸에서만 보이는 글이다")
        self.assertNotEqual(T["bg_login_again"], button, "운영자 시험 순서가 끊은 뒤의 단추로 말하는 글은 '다시 로그인' 이 아니다")
        result = flow.disconnect(self.ctx, "blogger_en", confirmed=True)          # 진짜 서비스로 끊는다(구글 취소가 먼저)
        self.assertEqual((result.was_logged_in, result.revoked), (True, True))
        after = self.row()
        self.assertEqual((after["state"], after["state_text"], after["login"]["text"]), ("login_needed", state_text, button), "연결을 끊은 뒤 카드의 상태 글·단추 글은 운영자 시험 순서가 말하는 것과 같다")
        self.assertTrue(after["login"]["enabled"] and after["login"]["primary"], "끊은 뒤의 '로그인' 단추는 켜져 있고 강조된다")


class KeyCardReasonShapeTest(unittest.TestCase):
    """O5 — S1 R3-3: 키 카드의 새 까닭 문장(`keys_why_blogger`)은 단추의 풍선말·접근성 설명으로만 보이고 단추 밑 글줄은 `keys_why_prep`·`keys_why_terms` 둘뿐이다.
    그 '현재 모양' 을 SECURITY.md 가 사실대로 말하므로(시험한 묶음과 병합할 소스를 같게 두려고 앱 소스를 안 바꿨다) 화면 쪽 목록이 바뀌면 이 시험이 빨개져 문서를 같이 고치게 한다."""

    def test_the_visible_reason_list_is_the_two_old_ones_and_the_security_doc_says_so(self):
        source = (ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "key_parts.py").read_text(encoding="utf-8")
        found = re.search(r"^VISIBLE_REASONS = \(([^)]*)\)", source, re.M)
        self.assertIsNotNone(found, "`ui/qt/key_parts.py` 에 VISIBLE_REASONS 가 없다 — 문서의 '현재 모양' 문단을 다시 쓴다")
        self.assertEqual(sorted(re.findall(r'"(keys_why_[a-z_]+)"', found.group(1))), ["keys_why_prep", "keys_why_terms"],
                         "단추 밑 글줄로 보이는 까닭이 바뀌었다 — SECURITY.md '열린 길도 지키는 것' 의 키 카드 항목(현재 모양)을 같이 고친다")
        bullet = doc_line("docs/SECURITY.md", "- **키 카드의 Blogger 항목 '연결 시험' 단추는 어느 판에서도 꺼져 있다**")
        for word in ("keys_why_blogger", "VISIBLE_REASONS", "keys_why_prep", "keys_why_terms", "풍선말"):
            self.assertIn(word, bullet, word)

    def test_the_new_reason_is_a_real_text_entry_and_the_doc_quotes_it_word_for_word(self):
        sentence = T["keys_why_blogger"]
        bullet = doc_line("docs/SECURITY.md", "- **키 카드의 Blogger 항목 '연결 시험' 단추는 어느 판에서도 꺼져 있다**")
        self.assertIn("'" + sentence + "'", bullet, "문서가 인용한 새 까닭 문장이 진짜 화면 글과 글자까지 같다")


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
