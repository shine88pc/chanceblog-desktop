"""설정 API 카드(확인 요청 079 ①)의 순수 뷰모델 시험 — 카드 하나가 키 하나, 값은 점으로만, 제공처는 기존 다섯만.

접속·보관소·창 없이 돈다. 가짜 키는 조합 방식으로만 만들고(비밀 스캔 오탐 방지), 뷰모델 어디에도 그 조각이 없는지 본다.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import api_cards  # noqa: E402
from chanceblog_desktop.ui.core import keys, keys_view  # noqa: E402
from chanceblog_desktop.ui.core.jobs import JobRunner  # noqa: E402
from chanceblog_desktop.ui.core.services import ConnectionsData, EntryInfo, FieldInfo, ProviderInfo, PurposeInfo  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

FAKE_KEY = "AIza" + "Xy" * 17 + "X"                                          # 조합 방식 — 실제 키 모양 문자열을 소스에 두지 않는다
STAMP = "2026-11-07T05:20:00Z"


def purpose(key, entries=(), **kw):
    base = dict(label=key, takes_keys=True, max_entries=3, providers=(ProviderInfo("", key, 3),),
                fields=(FieldInfo("api_key", "API 키"),))
    base.update(kw)
    return PurposeInfo(key, entries=tuple(entries), **base)


def entry(name, ref, **kw):
    base = dict(state="active", key_found=True, ref=ref, created=STAMP)
    base.update(kw)
    return EntryInfo(name, **base)


def data_of(*purposes, **kw):
    return ConnectionsData(purposes=tuple(purposes), store_ready=True, **kw)


def controller(data):
    return keys_view.KeysController(keys.FakeKeysProvider(), JobRunner(), lambda: data)


def full_data():
    return data_of(
        purpose("blogger", [entry("영문", "r-blogger")], fields=(FieldInfo("client_id", "클라이언트 ID"), FieldInfo("client_secret", "클라이언트 보안 비밀"))),
        purpose("ai_assist", [entry("보조", "r-gemini")]),
        purpose("naver_apihub", [entry("허브", "r-hub")]),
        purpose("naver_searchad", [entry("광고", "r-ad")]),
        purpose("image_provider", [entry("사진", "r-img", provider="unsplash")],
                providers=(ProviderInfo("unsplash", "Unsplash", 1), ProviderInfo("pexels", "Pexels", 1))),
        purpose("naver_openapi", [entry("옛 키", "r-old")], legacy=True),
        purpose("telegram", [entry("봇", "r-tg")]),
        purpose("github_repo", [entry("깃", "r-git")], takes_keys=False),
    )


class CardsTest(unittest.TestCase):
    def test_only_the_six_approved_providers_become_cards_in_order(self):
        cards = api_cards.cards_of(full_data())
        self.assertEqual([card["key"] for card in cards], list(api_cards.PROVIDERS))
        self.assertEqual([card["provider"] for card in cards],
                         ["구글 블로그 연결", "구글 Gemini", "네이버 API HUB", "네이버 검색광고", "이미지 제공처 · Unsplash", "텔레그램 봇"])

    def test_a_card_shows_alias_state_fields_masked_and_registered_time(self):
        card = api_cards.cards_of(full_data())[0]
        self.assertEqual(card["alias"], "영문")
        self.assertEqual(card["state"]["text"], T["keys_state_badge_active"])
        self.assertEqual([item["text"] for item in card["fields"]],
                         ["클라이언트 ID: " + T["apicard_masked"], "클라이언트 보안 비밀: " + T["apicard_masked"]])
        self.assertIn("등록 시각: 2026-11-07 14:20", card["lines"])          # UTC → 한국 시간
        self.assertIn("제공처: 구글 블로그 연결", card["lines"])

    def test_no_secret_fragment_or_length_is_in_the_view_model(self):
        # 별칭에 키를 잘못 붙여 넣은 카드까지 — 가짜 키가 실제로 데이터에 들어 있어야 이 시험이 빈 시험이 아니다
        data = data_of(purpose("blogger", [entry("영문", "r-blogger")]),
                       purpose("ai_assist", [entry("보조 " + FAKE_KEY, "r-gemini")]))
        shown = json.dumps(api_cards.section_vm(data, controller(data)), ensure_ascii=False)
        for size in (6, 10):
            for index in range(len(FAKE_KEY) - size + 1):
                self.assertNotIn(FAKE_KEY[index:index + size], shown)
        self.assertIn("[가림:", api_cards.cards_of(data)[1]["alias"])        # 별칭 속 키는 가려져 보인다(원문 재표시 금지)
        self.assertEqual({item["masked"] for card in api_cards.cards_of(data) for item in card["fields"]}, {T["apicard_masked"]})

    def test_unknown_registered_time_is_said_not_invented(self):
        data = data_of(purpose("ai_assist", [entry("보조", "r1", created="")]))
        self.assertIn(T["apicard_registered_unknown"], api_cards.cards_of(data)[0]["lines"])

    def test_missing_key_and_check_result_lines(self):
        data = data_of(purpose("ai_assist", [entry("없음", "r1", key_found=False), entry("확인", "r2", check="auth_failed")]))
        cards = api_cards.cards_of(data)
        self.assertIn(T["keys_row_missing"], cards[0]["lines"])
        self.assertIn(T["keys_check_auth"], cards[1]["lines"])

    def test_read_only_cards_have_no_buttons_and_no_create(self):
        section = api_cards.section_vm(full_data())
        self.assertIsNone(section["create"])
        self.assertTrue(all(card["actions"] == [] for card in section["cards"]))

    def test_writable_cards_offer_rename_and_delete_only(self):
        data = full_data()
        section = api_cards.section_vm(data, controller(data))
        self.assertTrue(section["create"]["enabled"])
        for card in section["cards"]:
            self.assertEqual([item["key"] for item in card["actions"]], ["rename", "delete"], card["key"])

    def test_input_off_provider_shows_existing_card_without_buttons_or_choice(self):
        blogger = purpose("blogger", [entry("영문", "r1")], takes_keys=False, providers=(), fields=())
        data = data_of(blogger, purpose("ai_assist"))
        section = api_cards.section_vm(data, controller(data))
        card = section["cards"][0]
        self.assertEqual(card["alias"], "영문")                               # 기존 키는 그대로 카드로 보인다
        self.assertEqual(card["actions"], [])
        self.assertEqual(card["fields"], [])                                  # 입력을 받지 않는 빌드에서는 칸 이름도 보이지 않는다
        choice = next(item for item in section["choices"] if item["key"] == "blogger")
        self.assertFalse(choice["enabled"])
        self.assertEqual(choice["reason"], T["apicard_reason_off"])

    def test_gemini_choice_says_key_storage_only(self):
        data = full_data()
        choice = next(item for item in api_cards.choices_vm(data, controller(data)) if item["key"] == "ai_assist")
        self.assertEqual(choice["note"], T["apicard_gemini_note"])
        self.assertIn("꺼져 있어요", choice["note"])


class ChoicesTest(unittest.TestCase):
    def test_full_provider_cannot_be_chosen(self):
        full = purpose("ai_assist", [entry("하나", "r1")], max_entries=1, providers=(ProviderInfo("", "x", 1),))
        data = data_of(full)
        choice = next(item for item in api_cards.choices_vm(data, controller(data)) if item["key"] == "ai_assist")
        self.assertEqual((choice["enabled"], choice["reason"]), (False, T["apicard_reason_full"]))

    def test_store_unavailable_and_busy_reasons(self):
        data = data_of(purpose("ai_assist"))
        data = ConnectionsData(purposes=data.purposes, store_ready=False)
        choice = api_cards.choices_vm(data, controller(data))[1]
        self.assertEqual(choice["reason"], T["apicard_reason_store"])
        busy = controller(full_data())
        busy.reloading = True
        self.assertEqual(api_cards.choices_vm(full_data(), busy)[1]["reason"], T["apicard_reason_busy"])

    def test_create_reason_prefers_input_off_over_full(self):
        # 만들기 단추가 꺼진 까닭 우선순위에도 '입력 꺼짐'이 있다 — 자리 없음보다 먼저 알린다(제공처별 까닭 순서와 같다)
        full = purpose("blogger", [entry("영문", "r1")], max_entries=1, providers=(ProviderInfo("", "x", 1),))
        off = purpose("ai_assist", takes_keys=False, providers=(), fields=())
        data = data_of(full, off)
        section = api_cards.section_vm(data, controller(data))
        self.assertFalse(section["create"]["enabled"])
        self.assertEqual(section["create"]["reason"], T["apicard_reason_off"])

    def test_section_empty_and_fallback_text(self):
        section = api_cards.section_vm(data_of(purpose("ai_assist")))
        self.assertEqual(section["cards"], [])
        self.assertEqual(section["empty"], T["apicard_empty"])
        self.assertEqual(section["fallback"], T["apicard_fallback"])
        self.assertIsNone(api_cards.section_vm(None))


if __name__ == "__main__":
    unittest.main()
