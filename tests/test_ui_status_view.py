"""설정 `연결 상태` 한 줄 목록(결정 D-1197)의 순수 시험 — PySide6 없이 CI 에서도 돈다.

지키는 것:
  1) 줄마다 상태 점·이름·제공처·한 단어 상태가 있고, 상태 어휘는 정해진 여덟 낱말뿐이다(색 계열 ok·warning·danger·muted).
  2) 머리의 요약(`연결됨 N · 확인 필요 M`)이 줄의 상태와 맞는다.
  3) 가린 칸·등록 시각·별칭 바꾸기·지우기·사용량은 줄의 `detail`(펼침 안)에만 있고, 줄 머리에는 키 값·일부 글자가 없다.
  4) 키가 네 개 이상이어도 줄은 늘 같은 모양이다(키마다 같은 칸 집합).
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from chanceblog_desktop.ui.core import keys, keys_view, status_view as sv  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.services import ConnectionsData, EntryInfo, FieldInfo, ProviderInfo, PurposeInfo  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

FAKE_KEY = "AIza" + "Xy" * 17 + "X"
STAMP = "2026-11-07T05:20:00Z"
WORDS = {T["apistatus_state_connected"], T["apistatus_state_check"], T["apistatus_state_auth"], T["apistatus_state_limited"],
         T["apistatus_state_not_connected"], T["apistatus_state_nokey"], T["apistatus_state_off"], T["apistatus_state_prep"]}


def purpose(key, entries=(), **kw):
    base = dict(label=key, implemented=True, status="connected", takes_keys=True, max_entries=3, providers=(ProviderInfo("", key, 3),), fields=(FieldInfo("api_key", "API 키"),))
    base.update(kw)
    return PurposeInfo(key, entries=tuple(entries), **base)


def entry(name, ref, **kw):
    base = dict(state="active", key_found=True, ref=ref, created=STAMP)
    base.update(kw)
    return EntryInfo(name, **base)


def data_of(*purposes, **kw):
    return ConnectionsData(purposes=tuple(purposes), store_ready=True, **kw)


def keys_of(data):
    return keys_view.KeysController(keys.FakeKeysProvider(), JobRunner(), lambda: data)


class StatusRowsTest(unittest.TestCase):
    def full(self):
        return data_of(
            purpose("blogger", [entry("블로그", "r-b")], fields=(FieldInfo("client_id", "클라이언트 ID"),)),
            purpose("ai_assist", [entry("제미나이", "r-g")], status="not_connected"),
            purpose("naver_apihub", [entry("허브", "r-h", check="ok")]),
            purpose("naver_searchad", [entry("광고", "r-a", check="auth_failed")]),
            purpose("image_provider", [entry("사진", "r-i", provider="unsplash")], providers=(ProviderInfo("unsplash", "Unsplash", 1),)),
            purpose("telegram", [entry("봇", "r-t", check="error")]),
        )

    def test_four_or_more_keys_become_uniform_rows_with_a_one_word_status(self):
        data = self.full()
        vm = sv.rows_vm(data, keys_of(data))
        self.assertEqual(len(vm["rows"]), 6)
        self.assertEqual(vm["rows"][0]["status"]["text"], T["apistatus_state_connected"])
        self.assertEqual(vm["rows"][1]["status"]["text"], T["apistatus_state_not_connected"])
        self.assertEqual(vm["rows"][2]["status"]["text"], T["apistatus_state_connected"])
        self.assertEqual(vm["rows"][3]["status"]["text"], T["apistatus_state_auth"])
        self.assertEqual(vm["rows"][4]["status"]["text"], T["apistatus_state_connected"])
        self.assertEqual(vm["rows"][5]["status"]["text"], T["apistatus_state_check"])
        shapes = {frozenset(row) for row in vm["rows"]}
        self.assertEqual(len(shapes), 1, "키가 여섯 개여도 줄은 늘 같은 칸 집합이다")
        for row in vm["rows"]:
            self.assertIn(row["status"]["text"], WORDS)
            self.assertIn(row["status"]["tone"], ("ok", "warning", "danger", "muted", "info"))
            self.assertIn(row["status"]["dot"], ("ok", "warning", "danger", "muted"))
            self.assertTrue(row["name"] and row["provider"] and row["a11y"])
            self.assertEqual(row["a11y"], T["apistatus_row_a11y"].format(name=row["name"], provider=row["provider"], state=row["status"]["text"]))

    def test_summary_counts_connected_and_the_rest(self):
        data = self.full()
        vm = sv.rows_vm(data, keys_of(data))
        self.assertEqual(vm["summary"], T["apistatus_summary"].format(connected=3, check=3))

    def test_off_and_missing_key_rows_say_so_in_one_word(self):
        data = data_of(purpose("naver_apihub", [entry("허브", "r-h", state="off", check="ok")]),
                       purpose("telegram", [entry("봇", "r-t", key_found=False)]))
        vm = sv.rows_vm(data, keys_of(data))
        self.assertEqual(vm["rows"][0]["status"]["text"], T["apistatus_state_off"])
        self.assertEqual(vm["rows"][1]["status"]["text"], T["apistatus_state_nokey"])
        self.assertEqual(vm["summary"], T["apistatus_summary"].format(connected=0, check=2))

    def test_detail_holds_masked_fields_time_actions_and_usage_but_the_row_head_does_not(self):
        data = data_of(purpose("naver_apihub", [entry("허브 " + FAKE_KEY, "r-h", check="ok")]))
        vm = sv.rows_vm(data, keys_of(data))
        row = vm["rows"][0]
        head = json.dumps({key: row[key] for key in row if key != "detail"}, ensure_ascii=False)
        self.assertNotIn(STAMP, head)
        self.assertNotIn(T["apicard_masked"], head)
        detail = row["detail"]
        self.assertEqual([field["text"] for field in detail["fields"]], ["API 키: " + T["apicard_masked"]])
        self.assertTrue(any("등록 시각" in line for line in detail["lines"]))
        self.assertEqual([action["key"] for action in detail["actions"]], ["rename", "delete"])
        whole = json.dumps(vm, ensure_ascii=False)
        self.assertNotIn(FAKE_KEY, whole)
        self.assertNotIn(FAKE_KEY[:-1], whole)

    def test_empty_and_read_only_data(self):
        self.assertIsNone(sv.rows_vm(None))
        data = data_of(purpose("naver_apihub", []))
        vm = sv.rows_vm(data, None)
        self.assertEqual(vm["rows"], [])
        self.assertEqual(vm["empty"], T["apistatus_none"])
        self.assertIsNone(vm["create"], "읽기 전용에서는 만들기 단추가 없다")
        writable = sv.rows_vm(data, keys_of(data))
        self.assertIsNotNone(writable["create"])
        self.assertEqual(writable["create"]["text"], T["apicard_create"])


if __name__ == "__main__":
    unittest.main()
