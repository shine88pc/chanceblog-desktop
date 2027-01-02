"""텔레그램 봇 이름 확인(기대 봇 이름이 설정된 경우에만 `getMe` 한 번) — `service/telegram_identity.py`·`make_bot`·키 카드 연결 시험. 네트워크 없음.

지키는 것: ① 기대 이름이 없으면 아무것도 하지 않는다(지금 동작 그대로 — getMe 0번)
② 기대 이름이 있으면 getMe 한 번으로 확인하고, 같은 봇 값은 지문으로 기억해 다시 부르지 않으며, 봇 값이 바뀌면 다시 확인한다
③ 이름이 다르거나 설정이 틀리면 보내지 않고 막는다(발송 전 확인) ④ 오류·기억·화면 어디에도 봇 값 원문이 없다
⑤ 키 카드의 연결 시험도 기대 이름이 있으면 이름을 확인한다.
"""
import dataclasses
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import service_support as ss  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import connection_tests, connections, context, telegram as tg, telegram_identity  # noqa: E402

BOT = "123456789:" + "A" * 35
OTHER_BOT = "987654321:" + "B" * 35
EXPECTED = "Pickle_Alarm_AI_Bot"
ENV_KEY = context.ENV_TELEGRAM_BOT


class FakeBot:
    """getMe 만 있는 가짜 어댑터 — 부른 횟수를 센다."""

    def __init__(self, username=EXPECTED, is_bot=True):
        self.username = username
        self.is_bot = is_bot
        self.me_calls = 0

    def get_me(self):
        self.me_calls += 1
        return {"id": 1, "is_bot": self.is_bot, "username": self.username}


class HelperTest(unittest.TestCase):
    def setUp(self):
        telegram_identity.reset_cache()

    def test_the_expected_name_setting_is_read_only_from_the_known_environment_variable(self):
        self.assertEqual(context.ENV_TELEGRAM_BOT, "CHANCEBLOG_TELEGRAM_BOT_USERNAME")
        self.assertEqual(context.expected_telegram_bot({}), "")
        self.assertEqual(context.expected_telegram_bot({ENV_KEY: "  "}), "")
        self.assertEqual(context.expected_telegram_bot({ENV_KEY: " @Pickle_Alarm_AI_Bot "}), "@Pickle_Alarm_AI_Bot")
        self.assertEqual(context.expected_telegram_bot({ENV_KEY: 5}), "")
        with mock.patch.dict(os.environ, {ENV_KEY: "FromEnv_Bot"}):
            self.assertEqual(context.expected_telegram_bot(), "FromEnv_Bot")

    def test_nothing_happens_when_no_expected_name_is_set(self):
        bot = FakeBot()
        self.assertEqual(telegram_identity.verify(bot, BOT, ""), "")
        self.assertEqual(telegram_identity.verify(bot, BOT, "   "), "")
        self.assertEqual(bot.me_calls, 0, "기대 이름이 없으면 getMe 를 부르지 않는다")
        self.assertEqual(telegram_identity.configured(""), (False, ""))

    def test_a_matching_name_is_confirmed_once_per_bot_value_and_remembered_by_fingerprint(self):
        bot = FakeBot()
        self.assertEqual(telegram_identity.verify(bot, BOT, EXPECTED), EXPECTED.casefold())
        self.assertEqual(bot.me_calls, 1)
        self.assertEqual(telegram_identity.verify(bot, BOT, "@" + EXPECTED.upper()), EXPECTED.casefold(), "대소문자·@ 는 가리지 않는다")
        self.assertEqual(bot.me_calls, 1, "같은 봇 값은 다시 부르지 않는다")
        self.assertEqual(telegram_identity.verify(bot, OTHER_BOT, EXPECTED), EXPECTED.casefold())
        self.assertEqual(bot.me_calls, 2, "봇 값이 바뀌면 다시 확인한다")
        remembered = repr(telegram_identity._VERIFIED)
        self.assertNotIn(BOT, remembered, "기억에는 봇 값 원문이 없다")
        self.assertNotIn(OTHER_BOT, remembered)
        self.assertIn(telegram_identity.fingerprint(BOT), remembered)

    def test_a_different_bot_name_is_blocked_before_anything_is_sent(self):
        bot = FakeBot(username="Some_Other_Bot")
        with self.assertRaises(AppError) as caught:
            telegram_identity.verify(bot, BOT, EXPECTED)
        self.assertEqual(caught.exception.code, "TELEGRAM_NOT_CONNECTED")
        self.assertEqual(bot.me_calls, 1)
        self.assertNotIn(BOT, repr(caught.exception))
        self.assertNotIn(BOT, caught.exception.rendered().message)
        self.assertNotIn(BOT, str(caught.exception.slots))
        self.assertNotIn(BOT, str(caught.exception.detail))
        # 실패는 기억하지 않는다 — 같은 값으로 다시 확인할 수 있다
        again = FakeBot()
        self.assertEqual(telegram_identity.verify(again, BOT, EXPECTED), EXPECTED.casefold())
        self.assertEqual(again.me_calls, 1)

    def test_a_malformed_expected_setting_fails_closed_without_calling_get_me(self):
        bot = FakeBot()
        self.assertEqual(telegram_identity.configured("bad name!"), (True, ""))
        with self.assertRaises(AppError) as caught:
            telegram_identity.verify(bot, BOT, "bad name!")
        self.assertEqual(caught.exception.code, "TELEGRAM_NOT_CONNECTED")
        self.assertEqual(bot.me_calls, 0)
        self.assertNotIn(BOT, repr(caught.exception))

    def test_a_non_bot_or_missing_username_answer_does_not_pass(self):
        for me in ({"id": 1, "is_bot": False, "username": EXPECTED}, {"id": 1}, None, "text"):
            self.assertFalse(telegram_identity.check_me(me, EXPECTED.casefold()), repr(me))


class FakeNet:
    """텔레그램 어댑터가 부르는 가짜 접속 틀 — 요청마다 주소 끝으로 답을 고른다."""

    def __init__(self, username=EXPECTED):
        self.username = username
        self.calls = []

    def request(self, use, method, url, *, body=None, **_kw):
        name = url.rsplit("/", 1)[-1]
        self.calls.append(name)
        payload = {"ok": True, "result": {"id": 1, "is_bot": True, "username": self.username} if name == "getMe" else {"message_id": 1}}

        class Response:
            pass
        response = Response()
        response.status = 200
        response.json = lambda: payload
        return response


class MakeBotTest(unittest.TestCase):
    def setUp(self):
        telegram_identity.reset_cache()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name)
        connections.add_entry(self.ctx, "telegram", name="기본", fields={"bot_token": BOT})
        tg.register_chat_id(self.ctx, 424242)

    def with_expected(self, value=EXPECTED):
        return dataclasses.replace(self.ctx, env={ENV_KEY: value})

    def test_without_the_setting_nothing_extra_is_called(self):
        net = FakeNet()
        with mock.patch.object(capabilities, "NET_TELEGRAM", True):
            self.assertEqual(tg.notify(self.ctx, "알림", net=net), 1)
        self.assertEqual(net.calls, ["sendMessage"], "기대 이름이 없으면 getMe 없이 지금 그대로 보낸다")

    def test_with_the_setting_the_bot_name_is_checked_before_sending_and_remembered(self):
        ctx = self.with_expected("@" + EXPECTED)
        net = FakeNet()
        with mock.patch.object(capabilities, "NET_TELEGRAM", True):
            self.assertEqual(tg.notify(ctx, "알림", net=net), 1)
            self.assertEqual(tg.notify(ctx, "알림2", net=net), 1)
        self.assertEqual(net.calls, ["getMe", "sendMessage", "sendMessage"], "getMe 는 한 번만(같은 봇 값은 지문으로 기억)")

    def test_with_the_setting_a_wrong_bot_is_blocked_before_send(self):
        ctx = self.with_expected()
        net = FakeNet(username="Some_Other_Bot")
        with mock.patch.object(capabilities, "NET_TELEGRAM", True), self.assertRaises(AppError) as caught:
            tg.notify(ctx, "알림", net=net)
        self.assertEqual(caught.exception.code, "TELEGRAM_NOT_CONNECTED")
        self.assertEqual(net.calls, ["getMe"], "이름이 다르면 sendMessage 를 부르지 않는다")
        self.assertNotIn(BOT, repr(caught.exception))
        state = (Path(self.ctx.workspace.root) / tg.FILE_NAME).read_text(encoding="utf-8") if (Path(self.ctx.workspace.root) / tg.FILE_NAME).exists() else ""
        self.assertNotIn(BOT, state)


class ConnectionTestIdentityTest(unittest.TestCase):
    """키 카드의 연결 시험 — getMe 답의 봇 이름을 기대 이름과 견준다."""

    def setUp(self):
        telegram_identity.reset_cache()

    def net(self, username=EXPECTED, status=200):
        class Net:
            def __init__(self):
                self.calls = []

            def request(self, use, method, url, *, body=None, **_kw):
                self.calls.append(url.rsplit("/", 1)[-1])

                class Response:
                    pass
                response = Response()
                response.status = status
                response.headers = {}
                response.json = lambda: {"ok": status == 200, "result": {"id": 1, "is_bot": True, "username": username}}
                return response
        return Net()

    def run_test(self, env, net):
        with mock.patch.dict(os.environ, env, clear=False):
            if ENV_KEY not in env:
                os.environ.pop(ENV_KEY, None)
            return connection_tests.test_connection(connections.PURPOSES["telegram"], None, {"bot_token": BOT}, net=net)

    def test_wrong_bot_name_is_reported_as_a_failure_with_a_reason_and_no_raw_value(self):
        net = self.net(username="Some_Other_Bot")
        found = self.run_test({ENV_KEY: EXPECTED}, net)
        self.assertEqual(found.outcome, "error")
        self.assertIn("봇 이름", found.detail)
        self.assertEqual(net.calls, ["getMe"], "시험은 getMe 한 번뿐이다")
        self.assertNotIn(BOT, repr(found))
        self.assertNotIn(BOT, found.detail)

    def test_matching_bot_name_passes_and_is_remembered(self):
        net = self.net(username=EXPECTED)
        found = self.run_test({ENV_KEY: "@" + EXPECTED.upper()}, net)
        self.assertEqual(found.outcome, "ok")
        self.assertEqual(net.calls, ["getMe"])
        self.assertIn((telegram_identity.fingerprint(BOT), EXPECTED.casefold()), telegram_identity._VERIFIED)

    def test_malformed_setting_is_an_error_and_unset_keeps_the_old_behaviour(self):
        found = self.run_test({ENV_KEY: "bad name!"}, self.net())
        self.assertEqual(found.outcome, "error")
        unset = self.run_test({}, self.net(username="Anything_Bot"))
        self.assertEqual(unset.outcome, "ok", "기대 이름이 없으면 이름을 따지지 않는다(지금 동작 그대로)")


if __name__ == "__main__":
    unittest.main()
