"""텔레그램 1단계 시험(결정 D-1174) — 가짜 봇·가짜 접속으로만 돈다(네트워크·실제 시크릿 없음).

지키는 것: 스위치 꺼짐 유지(접속 0·상태 파일 안 만듦), 허용 목록 밖·그룹 채팅 조용히 무시,
규칙 명령(/상태·/도움·/취소)과 자연어 fallback, 승인 단추 한 번 쓰면 만료·24시간 만료,
중복 업데이트 건너뜀, chat id 등록은 운영자 확인 뒤에만, 토큰이 repr·오류·상태 파일에 없음,
접속 표(호스트·길 셋)와 키 카드 용도 등록.
"""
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

import service_support as ss  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.net import endpoints  # noqa: E402
from chanceblog_desktop.service import connections, telegram as tg  # noqa: E402
from chanceblog_desktop.telegram import core  # noqa: E402
from chanceblog_desktop.telegram.client import BotApi  # noqa: E402

TOKEN = "12345:" + "a" * 30                 # 모양만 맞는 가짜 값(실제 토큰 아님)
CHAT = 424242
NOW = 1_800_000_000.0


def message(update_id, text, chat_id=CHAT, chat_type="private", date=NOW):
    return {"update_id": update_id, "message": {"chat": {"id": chat_id, "type": chat_type}, "text": text, "date": int(date)}}


def callback(update_id, data, chat_id=CHAT):
    return {"update_id": update_id, "callback_query": {"id": f"cb{update_id}", "data": data,
                                                       "message": {"chat": {"id": chat_id, "type": "private"}, "date": int(NOW)}}}


class FakeBot:
    """가짜 텔레그램 서버 — 미리 넣어 둔 업데이트를 돌려주고 보낸 것을 기록한다."""

    def __init__(self, updates=()):
        self.updates = list(updates)
        self.sent = []
        self.answered = []
        self.offsets = []

    def get_updates(self, offset):
        self.offsets.append(offset)
        out, self.updates = self.updates, []
        return out

    def send_message(self, chat_id, text, *, command_id=""):
        self.sent.append((chat_id, text, command_id))
        return {"message_id": len(self.sent)}

    def answer_callback(self, callback_id, text=""):
        self.answered.append((callback_id, text))
        return True


class FakeNet:
    """가짜 접속 틀 — 요청을 기록하고 정해 둔 답을 돌려준다."""

    def __init__(self, payload=None, status=200):
        self.calls = []
        self.payload = {"ok": True, "result": []} if payload is None else payload
        self.status = status

    def request(self, use, method, url, *, body=None, **_kw):
        self.calls.append((use, method, url, json.loads(body.decode("utf-8"))))
        payload, status = self.payload, self.status

        class Response:
            pass
        response = Response()
        response.status = status
        response.json = lambda: payload
        return response


def telegram_on():
    return mock.patch.object(capabilities, "NET_TELEGRAM", True)


class SwitchOffTest(unittest.TestCase):
    def test_switch_ships_off_and_public_functions_refuse_before_touching_anything(self):
        # D-1179: 운영자 지시로 출하 스위치가 켜졌다 — 꺼진 상태 거절은 스위치를 끄고 확인한다
        self.assertIs(capabilities.NET_TELEGRAM, True)
        self.assertTrue(capabilities.net_telegram_enabled())
        self.assertIn("NET_TELEGRAM", capabilities.SWITCH_NAMES)
        self.assertIn("telegram", capabilities.NET_USES)
        with mock.patch.object(capabilities, "NET_TELEGRAM", False), tempfile.TemporaryDirectory() as tmp:
            ctx = ss.make_ctx(tmp)
            bot = FakeBot([message(1, "/상태")])
            for call in (lambda: tg.poll_once(ctx, bot=bot), lambda: tg.notify(ctx, "알림", bot=bot),
                         lambda: tg.request_approval(ctx, kind="draft_save", summary="초안 저장", bot=bot)):
                with self.assertRaises(AppError) as caught:
                    call()
                self.assertEqual(caught.exception.code, "NETWORK_DISABLED")
            self.assertEqual((bot.sent, bot.offsets), ([], []), "꺼져 있으면 아무것도 보내거나 받지 않는다")
            self.assertFalse((Path(tmp) / "data" / tg.FILE_NAME).exists(), "꺼져 있으면 상태 파일도 만들지 않는다")

    def test_other_switches_stay_off(self):
        for name in ("EXTERNAL_WRITE", "NET_BLOGGER_DRAFT"):  # D-1179: NET_AI_ASSIST·NET_NAVER_APIHUB 도 켜졌다
            self.assertIs(getattr(capabilities, name), False, name)


class EndpointAndPurposeTest(unittest.TestCase):
    def test_endpoint_table_has_one_host_and_three_routes(self):  # D-1179: getMe 가 더해져 길 넷
        endpoint = endpoints.ENDPOINTS["telegram"]
        self.assertEqual(endpoint.host, "api.telegram.org")
        self.assertEqual([route.shown for route in endpoint.routes],
                         ["/bot<토큰>/getUpdates", "/bot<토큰>/sendMessage", "/bot<토큰>/sendMessage".replace("sendMessage", "answerCallbackQuery"), "/bot<토큰>/getMe"])
        self.assertEqual(endpoints.table_problems(), [])
        for method in ("getUpdates", "sendMessage", "answerCallbackQuery", "getMe"):
            route = next(item for item in endpoint.routes if item.shown.endswith(method))
            self.assertTrue(route.matches(f"/bot{TOKEN}/{method}"))
            self.assertFalse(route.matches(f"/bot{TOKEN}/deleteMessage"))
            self.assertFalse(route.matches("/bot짧은값/getUpdates"))

    def test_purpose_is_one_bot_token_card(self):
        spec = connections.PURPOSES["telegram"]
        self.assertEqual([field.name for field in spec.fields], ["bot_token"])
        self.assertTrue(spec.fields[0].secret)
        self.assertEqual(connections.entry_limit(spec), 1)
        self.assertTrue(connections.is_implemented(spec), "D-1179: 스위치가 켜져 구현됨이다")
        with mock.patch.object(capabilities, "NET_TELEGRAM", False):
            self.assertFalse(connections.is_implemented(spec), "스위치가 꺼져 있으면 구현됨이 아니다")


class ClientTest(unittest.TestCase):
    def test_calls_go_through_net_use_and_token_stays_out_of_repr_and_errors(self):
        net = FakeNet({"ok": True, "result": [{"update_id": 1}]})
        bot = BotApi(net, TOKEN)
        self.assertNotIn(TOKEN, repr(bot))
        self.assertEqual(bot.get_updates(7), [{"update_id": 1}])
        use, method, url, body = net.calls[0]
        self.assertEqual((use, method), ("telegram", "POST"))
        self.assertTrue(url.endswith("/getUpdates"))
        self.assertEqual(body["offset"], 7)
        self.assertIn("timeout", body, "긴 폴링이다")
        bot.send_message(CHAT, "확인해 주세요", command_id="0123456789abcdef")
        buttons = net.calls[1][3]["reply_markup"]["inline_keyboard"][0]
        self.assertEqual([item["callback_data"] for item in buttons],
                         ["tg1:approve:0123456789abcdef", "tg1:reject:0123456789abcdef"])

    def test_api_failure_names_only_the_status(self):
        bot = BotApi(FakeNet({"ok": False, "description": TOKEN}, status=401), TOKEN)
        with self.assertRaises(AppError) as caught:
            bot.get_updates(0)
        self.assertEqual(caught.exception.code, "TELEGRAM_API_FAILED")
        self.assertNotIn(TOKEN, str(caught.exception.detail) + str(caught.exception.slots))


class CoreTest(unittest.TestCase):
    def state(self):
        return core.State(allowed_chat_ids=(CHAT,))

    def handle(self, state, raw, now=NOW):
        return core.handle_update(state, core.parse_update(raw), now=now, status_text="상태예요")

    def test_outside_allowlist_and_group_chat_are_silently_ignored(self):
        state = self.state()
        for raw in (message(1, "/상태", chat_id=999), message(2, "/상태", chat_type="group"),
                    callback(3, "tg1:approve:0123456789abcdef", chat_id=999)):
            actions, decisions = self.handle(state, raw)
            self.assertEqual((actions, decisions), ([], []))

    def test_rule_commands_and_natural_language_fallback(self):
        state = self.state()
        actions, _ = self.handle(state, message(1, "/도움"))
        self.assertIn("/상태", actions[0].text)
        actions, _ = self.handle(state, message(2, "/상태"))
        self.assertIn("확인 대기 중인 일: 0건", actions[0].text)
        actions, _ = self.handle(state, message(3, "초안 만들어 줘"))
        self.assertIn("자연어 해석은 꺼져", actions[0].text, "AI 해석은 2단계 — 규칙 명령으로 안내한다")
        actions, _ = self.handle(state, message(4, "승인해"))
        self.assertIn("단추로만", actions[0].text, "자연어 승인은 승인으로 처리하지 않는다")

    def test_approval_button_works_once_then_expires(self):
        state = self.state()
        pending = core.new_pending(state, kind="draft_save", summary="초안 저장", now=NOW)
        actions, decisions = self.handle(state, callback(1, f"tg1:approve:{pending.command_id}"))
        self.assertEqual([(item.kind, item.approved) for item in decisions], [("draft_save", True)])
        actions, decisions = self.handle(state, callback(2, f"tg1:approve:{pending.command_id}"))
        self.assertEqual(decisions, [], "같은 단추를 다시 눌러도 두 번 실행되지 않는다")
        self.assertIn("이미 처리된", actions[0].text)

    def test_pending_expires_after_24_hours_and_old_messages_are_skipped(self):
        state = self.state()
        pending = core.new_pending(state, kind="draft_save", summary="초안 저장", now=NOW)
        later = NOW + core.CONFIRM_TTL_SECONDS + 1
        actions, decisions = self.handle(state, callback(1, f"tg1:approve:{pending.command_id}"), now=later)
        self.assertEqual(decisions, [])
        self.assertIn("만료", actions[0].text)
        actions, _ = self.handle(state, message(2, "/상태", date=NOW - core.OLD_MESSAGE_SECONDS - 1))
        self.assertIn("오래된 요청", actions[0].text)

    def test_cancel_clears_pending(self):
        state = self.state()
        core.new_pending(state, kind="draft_save", summary="초안 저장", now=NOW)
        actions, _ = self.handle(state, message(1, "/취소"))
        self.assertIn("1건", actions[0].text)
        self.assertEqual(state.pending, {})


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = ss.make_ctx(self.tmp.name)
        tg.register_chat_id(self.ctx, CHAT)

    def test_poll_dedupes_and_returns_decision_once(self):
        with telegram_on():
            bot = FakeBot()
            command_id = tg.request_approval(self.ctx, kind="draft_save", summary="초안 저장", bot=bot, now=NOW)
            self.assertEqual(bot.sent[0][2], command_id)
            update = callback(10, f"tg1:reject:{command_id}")
            bot.updates = [update, dict(update)]            # 같은 업데이트가 두 번 와도
            result = tg.poll_once(self.ctx, bot=bot, now=NOW)
            self.assertEqual([(item.command_id, item.approved) for item in result.decisions], [(command_id, False)])
            self.assertEqual(result.offset, 11)
            bot.updates = [dict(update)]                    # 다음 폴링에 또 와도 offset으로 건너뛴다
            result = tg.poll_once(self.ctx, bot=bot, now=NOW)
            self.assertEqual(result.decisions, ())
            state_text = (Path(self.tmp.name) / "data" / tg.FILE_NAME).read_text(encoding="utf-8")
            self.assertNotIn(TOKEN, state_text)

    def test_registration_needs_operator_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = ss.make_ctx(tmp)
            tg.begin_registration(ctx, now=NOW)
            with telegram_on():
                bot = FakeBot([message(1, "안녕", chat_id=777)])
                tg.poll_once(ctx, bot=bot, now=NOW)
                self.assertEqual(bot.sent, [], "후보로만 적고 답장하지 않는다")
                self.assertEqual(tg.load_state(ctx).allowed_chat_ids, (), "확인 전에는 허용 목록이 아니다")
                with self.assertRaises(AppError):
                    tg.confirm_registration(ctx, 888)
                self.assertEqual(tg.confirm_registration(ctx, 777), (777,))

    def test_token_comes_from_key_card_store(self):
        connections.add_entry(self.ctx, "telegram", name="기본", fields={"bot_token": TOKEN})
        with telegram_on():
            bot = tg.make_bot(self.ctx, net=FakeNet())
            self.assertNotIn(TOKEN, repr(bot))
            connections_text = (Path(self.tmp.name) / "data" / "connections.json").read_text(encoding="utf-8")
            self.assertNotIn(TOKEN, connections_text, "토큰은 보관소에만 있고 메타데이터 파일에 없다")

    def test_notify_masks_secret_shapes(self):
        with telegram_on():
            bot = FakeBot()
            self.assertEqual(tg.notify(self.ctx, f"알림 {TOKEN}", bot=bot), 1)
            self.assertNotIn(TOKEN, bot.sent[0][1])


if __name__ == "__main__":
    unittest.main()
