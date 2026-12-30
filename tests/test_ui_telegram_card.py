"""설정 텔레그램 카드 안 '텔레그램 연결 상태' 한눈 카드(D-1208, 묶음 ⑦)의 순수 시험 — 비밀값(봇 토큰·채팅 ID 숫자) 비노출, 상태 파일 존재, 토큰 설정 여부, 허용 채팅 수, 동작 스위치 상수, PC-017 안내, 마지막 연결 시험 기록을 지킨다.
가짜 공급자·가짜 보관소·임시 데이터 폴더만 쓴다(진짜 네트워크·자격 증명 관리자·사용자 폴더 없음).
"""
import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
import service_support as ss  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.service import telegram as tg_service  # noqa: E402
from chanceblog_desktop.telegram import core as tg_core  # noqa: E402
from chanceblog_desktop.ui import adapters, telegram_adapter  # noqa: E402
from chanceblog_desktop.ui.core import jobs, services, telegram as telegram_core, telegram_fake, telegram_view  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

TOKEN = "123456789:" + "A" * 35              # 봇 토큰 모양의 가짜 값(실제 값 아님 — 보관소에만 들어가고 화면에 나오면 안 된다)
CHAT_ID = 987654321                         # 채팅 번호 모양의 가짜 값(화면에 나오면 안 된다)


def conn(entries=(), *, can_test=False):
    return services.ConnectionsData(purposes=(services.PurposeInfo(key="telegram", label="텔레그램 봇", entries=tuple(entries), can_test=can_test),))


def entry(**fields):
    base = dict(name="봇", state="active", key_found=True)
    base.update(fields)
    return services.EntryInfo(**base)


def rows_of(view):
    return {row["key"]: row for row in view["rows"]}


def switches_of(view):
    return {row["key"]: row for row in view["switches"]}


class Case(unittest.TestCase):
    def controller(self, provider=None):
        return telegram_view.TelegramController(provider or telegram_fake.FakeTelegramProvider(), jobs.JobRunner())

    def loaded(self, provider=None):
        ctl = self.controller(provider)
        job = ctl.start_load_state(on_done=lambda data, _p: ctl.apply_loaded(data))
        self.assertIsNotNone(job)
        job.join(10)
        return ctl


class SecretNeverShownTest(Case):
    def test_token_value_length_prefix_and_chat_id_never_reach_the_card(self):
        view = self.loaded(telegram_fake.FakeTelegramProvider(allowed_count=1, pending_count=1, state_file=True)).connection_view(conn((entry(),), can_test=True))
        blob = json.dumps(view, ensure_ascii=False)
        for secret in (TOKEN, TOKEN.split(":")[0], TOKEN[:12], TOKEN[-8:], str(CHAT_ID), "bot_token", "allowed_chat_ids", "pending_count"):
            self.assertNotIn(secret, blob)
        self.assertEqual(rows_of(view)["token"]["text"], T["tg_token_set"])
        self.assertEqual(rows_of(view)["allowed"]["text"], T["tg_allowed_count"].format(n=1))

    def test_entry_name_is_not_shown_in_this_card(self):
        view = self.loaded().connection_view(conn((entry(name="내 봇 별칭"),)))
        self.assertNotIn("내 봇 별칭", json.dumps(view, ensure_ascii=False))

    def test_real_service_read_shows_counts_only_not_the_chat_id(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = ss.make_ctx(tmp.name)
        ctx.workspace.root.mkdir(parents=True, exist_ok=True)
        tg_service.save_state(ctx, tg_core.State(allowed_chat_ids=(CHAT_ID,), offset=0))
        provider = telegram_adapter.ServiceTelegramProvider(context_factory=lambda data_dir=None: ctx)
        ctl = self.controller(provider)
        job = ctl.start_load_state(on_done=lambda data, _p: ctl.apply_loaded(data))
        job.join(10)
        view = ctl.connection_view(conn((entry(),)))
        self.assertEqual((view["state"], rows_of(view)["file"]["text"], rows_of(view)["allowed"]["text"]), ("normal", T["tg_file_yes"], T["tg_allowed_count"].format(n=1)))
        self.assertNotIn(str(CHAT_ID), json.dumps(view, ensure_ascii=False))


class StateFileTest(Case):
    def test_absent_state_file_is_not_created_by_reading(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = ss.make_ctx(tmp.name)
        before = ss.tree_snapshot(ctx.workspace.root) if ctx.workspace.root.exists() else {}
        provider = telegram_adapter.ServiceTelegramProvider(context_factory=lambda data_dir=None: ctx)
        ctl = self.controller(provider)
        job = ctl.start_load_state(on_done=lambda data, _p: ctl.apply_loaded(data))
        job.join(10)
        view = ctl.connection_view(conn((entry(),)))
        self.assertEqual(rows_of(view)["file"]["text"], T["tg_file_no"])
        self.assertFalse(ctx.workspace.root.exists() and tg_service.state_file_exists(ctx))
        self.assertEqual(ss.tree_snapshot(ctx.workspace.root) if ctx.workspace.root.exists() else {}, before)

    def test_present_state_file_is_reported_without_rewriting_it(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = ss.make_ctx(tmp.name)
        ctx.workspace.root.mkdir(parents=True, exist_ok=True)
        tg_service.save_state(ctx, tg_core.State(allowed_chat_ids=(CHAT_ID,), offset=0))
        path = ctx.workspace.root / tg_service.FILE_NAME
        before = path.read_bytes()
        provider = telegram_adapter.ServiceTelegramProvider(context_factory=lambda data_dir=None: ctx)
        ctl = self.controller(provider)
        job = ctl.start_load_state(on_done=lambda data, _p: ctl.apply_loaded(data))
        job.join(10)
        self.assertEqual(rows_of(ctl.connection_view(conn((entry(),))))["file"]["text"], T["tg_file_yes"])
        self.assertEqual(path.read_bytes(), before)


class TokenAndCountsTest(Case):
    def test_token_states_use_set_or_not_set_words_only(self):
        cases = {
            "none": ((), T["tg_token_unset"]),
            "true": ((entry(key_found=True),), T["tg_token_set"]),
            "false": ((entry(key_found=False),), T["tg_token_entry_only"]),
            "unknown": ((entry(key_found=None),), T["tg_token_unknown"]),
        }
        for label, (entries, expected) in cases.items():
            with self.subTest(state=label):
                self.assertEqual(rows_of(self.controller().connection_view(conn(entries)))["token"]["text"], expected)

    def test_allowed_and_pending_counts_are_numbers_only(self):
        view = self.loaded(telegram_fake.FakeTelegramProvider(allowed_count=4, pending_count=3, state_file=True)).connection_view(conn((entry(),)))
        rows = rows_of(view)
        self.assertEqual(rows["allowed"]["text"], T["tg_allowed_count"].format(n=4))
        self.assertEqual(rows["pending"]["text"], T["tg_pending_count"].format(n=3))
        zero = rows_of(self.loaded().connection_view(conn((entry(),))))
        self.assertEqual((zero["allowed"]["text"], zero["pending"]["text"]), (T["tg_allowed_none"], T["tg_pending_none"]))

    def test_loading_and_broken_state_do_not_invent_numbers(self):
        loading = rows_of(self.controller().connection_view(conn((entry(),))))
        self.assertNotIn("file", loading)
        self.assertNotIn("allowed", loading)
        provider = telegram_fake.FakeTelegramProvider(allowed_count=4, pending_count=3)
        provider.fail_next = telegram_fake.broken_state_failure()
        ctl = self.controller(provider)
        job = ctl.start_load_state(on_error=lambda failure, _p: ctl.apply_load_failed(failure))
        job.join(10)
        view = ctl.connection_view(conn((entry(),)))
        self.assertIn(T["tg_load_failed"], view["notes"])
        self.assertNotIn("allowed", rows_of(view))
        self.assertNotIn(T["tg_allowed_count"].format(n=4), json.dumps(view, ensure_ascii=False))


class SwitchTest(Case):
    def test_switches_follow_real_constants_and_default_to_off(self):
        self.assertEqual(dict(telegram_core.RUNTIME_SWITCHES), {"polling": False, "nlp": False, "auto_publish": False})
        switches = switches_of(self.loaded().connection_view(conn((entry(),))))
        self.assertEqual(switches["switch"]["text"], T["tg_sw_switch_on"] if capabilities.net_telegram_enabled() else T["tg_sw_switch_off"])
        for key in ("polling", "nlp", "auto_publish"):
            self.assertEqual(switches[key]["text"], T["tg_off"], key)
        with mock.patch.object(capabilities, "NET_TELEGRAM", False):
            off = switches_of(self.loaded().connection_view(conn((entry(),))))
            self.assertEqual(off["switch"]["text"], T["tg_sw_switch_off"])

    def test_protected_switches_stay_at_their_defaults(self):
        self.assertFalse(capabilities.ai_ask_direct_enabled())
        self.assertFalse(capabilities.net_update_check_enabled())
        self.assertFalse(capabilities.update_apply_enabled())
        self.assertFalse(capabilities.external_write_enabled())
        self.assertTrue(capabilities.net_telegram_enabled())


class LastTestAndNotesTest(Case):
    def test_last_test_record_is_shown_in_korean_time_with_its_result(self):
        when = "2026-12-20T04:01:00Z"              # 한국 시간 13:01
        for check, text in (("ok", T["tg_test_ok"]), ("auth_failed", T["tg_test_auth"]), ("error", T["tg_test_error"])):
            with self.subTest(check=check):
                row = rows_of(self.controller().connection_view(conn((entry(check=check, checked=when),))))["test"]
                self.assertEqual(row["text"], text.format(when="2026-12-20 13:01"))

    def test_no_record_means_no_record_and_last_success_is_not_invented(self):
        row = rows_of(self.controller().connection_view(conn((entry(),))))["test"]
        self.assertEqual(row["text"], T["tg_test_none"])
        success_only = rows_of(self.controller().connection_view(conn((entry(check="", checked="", last_ok="2026-12-20T04:01:00Z"),))))["test"]
        self.assertEqual(success_only["text"], T["tg_test_ok"].format(when="2026-12-20 13:01"))
        unknown = rows_of(self.controller().connection_view(conn((entry(check="weird", checked="2026-12-20T04:01:00Z"),))))["test"]
        self.assertEqual(unknown["text"], T["tg_test_none"], "모르는 결과 이름은 기록으로 지어내지 않는다")

    def test_pc017_notice_is_plain_and_connection_test_guide_needs_the_button(self):
        plain = self.loaded().connection_view(conn((entry(),), can_test=False))
        self.assertIn(T["tg_pc017_wiring"], plain["notes"])
        self.assertIn(T["tg_pc017_wait"], plain["notes"])
        self.assertNotIn(T["tg_test_guide"], plain["notes"])
        with_test = self.loaded().connection_view(conn((entry(),), can_test=True))
        self.assertIn(T["tg_test_guide"], with_test["notes"])
        self.assertIn(T["tg_test_meaning"], with_test["notes"])

    def test_real_connection_test_record_reaches_the_card_through_the_adapter(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx = ss.make_ctx(tmp.name, clock=ss.Clock())
        added = cn.add_entry(ctx, "telegram", name="봇", fields={"bot_token": TOKEN}, keystore=ctx.get_keystore())
        cn.mark_check(ctx, added.entry.entry_id, "ok")
        provider = adapters.ServiceConnectionsProvider(context_factory=lambda data_dir=None: ctx)
        data = provider.load_connections(lambda *_: None, lambda: False)
        info = next(item for item in data.purposes if item.key == "telegram")
        self.assertEqual((info.entries[0].key_found, info.entries[0].check, bool(info.entries[0].checked)), (True, "ok", True))
        view = self.loaded().connection_view(data)
        self.assertEqual(rows_of(view)["test"]["text"], T["tg_test_ok"].format(when=telegram_view._when(info.entries[0].checked)))
        blob = json.dumps(view, ensure_ascii=False)
        for secret in (TOKEN, TOKEN.split(":")[0], TOKEN[:12], TOKEN[-8:]):
            self.assertNotIn(secret, blob)

    def test_dataclass_defaults_keep_old_entries_reading_none(self):
        old = services.EntryInfo("봇", "active", True)
        self.assertEqual(old.checked, "")
        self.assertEqual(dataclasses.replace(old, checked="2026-12-20T04:01:00Z").checked, "2026-12-20T04:01:00Z")


if __name__ == "__main__":
    unittest.main()
