"""입력 칸 정리 1차(INPUTS-1)의 설정·키 등록 부분 시험(PySide6 없이 돈다 — CI 와 같은 조건). 실제 어댑터와 임시 폴더·가짜 보관소만 쓴다(진짜 키·로그인·네트워크 없음).

운영자 원칙: "이 칸에는 무엇을 키인하라고 놔둔 거지? 어떤 형식으로 적어야 하는 게 맞을까? 라는 고민이 있어서는 안 된다." — 지금 쓰임이 없는 칸은 한 곳에 접어 두고, 쓰는 칸은 무엇을 어떻게 적는지 칸이 말한다.

지키는 것:
  1) '아직 앱이 쓰지 않는 연결(준비 중)' 구역: 호출 코드가 없는 키 용도(이미지 공급자, 검색광고는 키가 있을 때만)의 **키 구역만** 접힌 한 구역으로 모인다(D-1179 로 NAVER API HUB·AI 보조는 연결 시험이 생겨 빠졌다). 카드 정의·묶음 넷·카드 순서는 그대로고 Blogger·GitHub 는 제자리다.
     접힌 채 시작하고 폈다 접은 것을 기억하며, 키를 읽기만 하는 화면·연결 정보가 없는 상태에는 구역이 없다. 보이는 위치만 바뀌고 저장된 것은 그대로다(읽기가 파일을 바꾸지 않는다).
  2) 비밀이 아닌 칸(클라이언트 ID·고객 ID)은 점이 아니라 글자로 보인다 — 서비스 표(`Field.secret`)가 정한다. 나머지는 가린 채 그대로. 칸마다 서비스 표의 모양 안내(`Field.example`)가 보이고, Blogger 클라이언트 ID 에는 어디서 만든 값인지 한 줄이 더 붙는다.
     예시 세계(가짜 공급자)는 모두 가린다.
  3) Blogger 별칭 바꾸기는 영문·한글 두 칩이다(다른 항목이 쓰는 이름은 꺼진다 — 서비스도 같은 이름을 거절한다). 다른 용도의 별칭은 입력 줄 그대로다.
실제 키·블로그 이름은 이 시험에 없다(시험용 가짜 글뿐).
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import capability_support  # noqa: E402
import key_leak_support as leak  # noqa: E402

from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.ui.core import key_text, keys, keys_view, services, settings_view as sv  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402
from test_ui_keys_adapter import Base  # noqa: E402,I001
from test_ui_keys_core import Env  # noqa: E402,I001

KEY = leak.make_key("a")


def setUpModule():
    capability_support.blogger_input_on()                    # 열린 세계(Blogger 입력이 열린 빌드) — 닫힌 세계는 시험 안에서 따로 본다. 소스 상수는 False 그대로다(PCSEC1)


def tearDownModule():
    capability_support.blogger_input_off()


def field_rows(vm):
    return {row["name"]: row for row in vm["fields"]}


def searchad_box():
    """검색광고의 세 칸에 서비스가 받는 모양의 시험용 값 — 고객 ID 는 짧은 숫자, 나머지는 영문·숫자 가짜 글."""
    box = keys.SecretBox()
    box.put("customer_id", "1234567")
    box.put("access_license", leak.make_key("b").replace("-", "").replace("_", "").replace("+", ""))
    box.put("secret_key", leak.make_key("c"))
    return box


def closed_world():
    """Blogger 입력이 닫힌 빌드 — 시험 안에서만 임시로 닫는다."""
    from unittest import mock

    from chanceblog_desktop import capabilities
    return mock.patch.object(capabilities, "BLOGGER_OAUTH_INPUT", False)


# ---- 1) 아직 앱이 쓰지 않는 연결 구역 ---------------------------------------------------------------------------------------------------------------
class PrepAreaTest(Base):
    def test_only_the_services_without_calling_code_are_unused_and_the_publish_group_is_never_in_it(self):
        data = self.load()
        unused = {info.key for info in data.purposes if sv.unused_keys(info)}
        self.assertEqual(unused, {"naver_searchad", "image_provider"}, "D-1179 로 연결 시험이 생긴 용도는 준비 중이 아니다")
        for info in data.purposes:
            if info.key in ("blogger", "github_repo"):
                self.assertFalse(sv.unused_keys(info), info.key)
            spec = cn.PURPOSES[info.key]
            self.assertEqual(sv.unused_keys(info), bool(info.takes_keys and not spec.legacy_to and not spec.implemented and sv.group_of(info.key) != "publish"), info.key)

    def test_the_area_collects_only_the_key_parts_and_the_cards_stay_in_their_four_groups(self):
        env = Env(provider=self.provider)
        view = env.state.settings_view()
        self.assertEqual([group["key"] for group in view["groups"]], list(services.GROUP_ORDER), "묶음은 넷 그대로")
        cards = {card["key"]: card for group in view["groups"] for card in group["cards"]}
        self.assertEqual({key: sv.group_of(key) for key in cards}, {"naver_apihub": "data", "image_provider": "image", "ai_assist": "ai", "blogger": "publish", "telegram": "publish", "github_repo": "publish"})
        prep = view["prep"]
        self.assertEqual(prep["key"], sv.PREP_GROUP)
        self.assertEqual((prep["title"], prep["desc"], prep["chips"]), (T["conn_group_prep"], T["conn_prep_desc"], []))
        self.assertEqual([item["key"] for item in prep["items"]], ["image_provider"], "검색광고는 필요할 때만 보이는 용도라 키가 있을 때 나타난다")
        for item in prep["items"]:
            self.assertEqual(item["keys"], cards[item["key"]]["keys"], "키 등록·줄 단추는 카드와 같은 길이다")
            self.assertEqual(item["title"], T["conn_prep_item"].format(name=cards[item["key"]]["name"]))
        self.assertFalse(prep["open"], "접힌 채로 시작한다")
        for key in ("blogger", "github_repo"):
            self.assertNotIn(key, [item["key"] for item in prep["items"]])

    def test_the_summary_counts_the_keys_already_registered_so_a_closed_area_still_tells_what_is_in_it(self):
        env = Env(provider=self.provider)
        self.assertEqual(env.state.settings_view()["prep"]["summary"], "")
        self.add("ai_assist", "가")
        self.add("image_provider", "언스", provider="unsplash")
        env.reload()
        prep = env.state.settings_view()["prep"]
        self.assertEqual(prep["summary"], T["conn_prep_summary"].format(n=1), "AI 보조는 D-1179 로 구역 밖이라 세지 않는다")
        self.assertIn("1", prep["summary"], "등록된 키 개수가 글에 보인다(글 틀이 숫자를 빠뜨려도 두 쪽이 같아지는 시험이 되지 않게 숫자를 직접 본다 — 변이 M16)")
        self.assertIn(prep["summary"], prep["a11y"])
        self.provider.add_key("naver_searchad", services._PROVIDER_TABLE["naver_searchad"][0][0], "광고", searchad_box(), False, lambda *_: None, lambda: False)
        env.reload()
        prep = env.state.settings_view()["prep"]
        self.assertEqual([item["key"] for item in prep["items"]], ["naver_searchad", "image_provider"], "키가 생긴 검색광고도 같은 구역으로 들어온다")
        self.assertEqual(prep["summary"], T["conn_prep_summary"].format(n=2))
        self.assertIn("2", prep["summary"])

    def test_the_header_counts_only_the_keys_of_the_services_inside_the_area(self):
        """고침 라운드 1(Q R4 — 변이 QM22) — 구역 밖(게시 묶음)에 등록된 키는 머리 숫자에 들어가지 않는다."""
        env = Env()
        everything = env.provider.load_connections(lambda *_: None, lambda: False).purposes
        prep = env.state.settings_view()["prep"]
        inside = {item["key"] for item in prep["items"]}
        outside = {info.key: len(info.entries) for info in everything if info.key not in inside and info.entries}
        self.assertTrue(outside, "시험 조건: 구역 밖에도 등록된 키가 걸려 있다(예시 세계의 Blogger)")
        want = sum(len(info.entries) for info in everything if info.key in inside)
        self.assertEqual(prep["summary"], T["conn_prep_summary"].format(n=want))
        self.assertNotEqual(want, sum(len(info.entries) for info in everything), "구역 밖의 키까지 세면 숫자가 달라진다")

    def test_the_area_remembers_being_opened_and_refuses_an_unknown_name_and_the_four_groups_are_not_touched(self):
        env = Env(provider=self.provider)
        state = env.state
        groups_before = [group["open"] for group in state.settings_view()["groups"]]
        self.assertTrue(state.set_group_open(sv.PREP_GROUP, True))
        view = state.settings_view()
        self.assertTrue(view["prep"]["open"])
        self.assertIn(T["conn_group_open"], view["prep"]["a11y"])
        self.assertEqual([group["open"] for group in view["groups"]], groups_before, "다른 묶음의 펼침은 그대로다")
        self.assertTrue(state.set_group_open(sv.PREP_GROUP, False))
        self.assertFalse(state.settings_view()["prep"]["open"])
        self.assertIn(T["conn_group_closed"], state.settings_view()["prep"]["a11y"])
        self.assertFalse(state.set_group_open("prepp", True))
        self.assertFalse(state.set_group_open("", True))

    def test_a_read_only_screen_and_a_screen_without_cards_have_no_area(self):
        data = self.load()
        self.assertIsNone(sv.build_settings_view(data, "normal")["prep"], "키를 읽기만 하는 화면에는 키 구역이 없다")
        for state in ("loading", "empty", "error"):
            with self.subTest(state=state):
                self.assertIsNone(sv.build_settings_view(None, state)["prep"])

    def test_building_and_opening_the_area_writes_nothing_so_old_settings_files_open_as_they_were(self):
        self.add("ai_assist", "가")
        self.add("image_provider", "언스", provider="unsplash")
        before, refs = self.folder_state(), self.store.list_refs()
        env = Env(provider=self.provider)
        for opened in (True, False, True):
            env.state.set_group_open(sv.PREP_GROUP, opened)
            env.state.settings_view()
        env.controller.open_register("ai_assist")
        env.controller.draft = None
        self.assertEqual((self.folder_state(), self.store.list_refs()), (before, refs))
        entries = {info.key: [(entry.name, entry.state, entry.key_found) for entry in info.entries] for info in env.state.conn_data.purposes}
        self.assertEqual(entries["ai_assist"], [("가", "active", True)])
        self.assertEqual(entries["image_provider"], [("언스", "active", True)])


# ---- 2) 비밀이 아닌 칸은 글자로, 칸마다 모양 안내 ----------------------------------------------------------------------------------------------
class ReadableFieldsTest(Base):
    def test_the_real_adapter_hands_over_the_services_secret_flag_and_shape_text_of_every_entered_field(self):
        data = self.load()
        for info in data.purposes:
            spec = cn.PURPOSES[info.key]
            expected = [(item.name, item.label, item.min_len, item.secret, item.example) for item in spec.entered_fields()] if info.takes_keys else []
            with self.subTest(purpose=info.key):
                self.assertEqual([(item.name, item.label, item.min_len, item.secret, item.example) for item in info.fields], expected)
        by_key = {info.key: info for info in data.purposes}
        self.assertEqual([(item.name, item.secret) for item in by_key["naver_apihub"].fields], [("client_id", False), ("client_secret", True)])
        self.assertEqual([(item.name, item.secret) for item in by_key["naver_searchad"].fields], [("customer_id", False), ("access_license", True), ("secret_key", True)])
        self.assertEqual([(item.name, item.secret) for item in by_key["image_provider"].fields], [("access_key", True)])
        self.assertEqual([(item.name, item.secret) for item in by_key["ai_assist"].fields], [("key", True)])
        self.assertEqual([(item.name, item.secret) for item in by_key["blogger"].fields], [("client_id", False), ("client_secret", True)], "열린 세계")

    def test_the_registration_dialog_shows_the_ids_as_text_keeps_the_secrets_masked_and_says_the_shape_for_every_box(self):
        env = Env(provider=self.provider)
        spec_of = {name: {item.name: item for item in cn.PURPOSES[name].entered_fields()} for name in ("naver_apihub", "naver_searchad", "ai_assist", "blogger")}
        for purpose, readable in (("naver_apihub", {"client_id"}), ("naver_searchad", {"customer_id"}), ("ai_assist", set()), ("blogger", {"client_id"})):
            draft = env.controller.open_register(purpose)
            self.assertIsNotNone(draft, purpose)
            rows = field_rows(draft.vm())
            self.assertEqual({name for name, row in rows.items() if not row["secret"]}, readable, purpose)
            masked_first = next((name for name, row in rows.items() if row["secret"]), None)
            for name, row in rows.items():
                spec = spec_of[purpose][name]
                with self.subTest(purpose=purpose, field=name):
                    self.assertEqual(row["shape"], T["keys_reg_shape"].format(example=spec.example))
                    self.assertTrue(row["shape"].startswith("모양: "))
                    if row["secret"]:
                        self.assertEqual(row["a11y"], T["keys_reg_secret_a11y"].format(field=spec.label))
                        self.assertEqual(row["hint"], T["keys_reg_field_hint"] if name == masked_first else "", "가린 칸의 안내는 첫 가린 칸에만")
                    else:
                        self.assertEqual(row["a11y"], T["keys_reg_open_a11y"].format(field=spec.label))
                        self.assertEqual(row["hint"], T["keys_reg_open_hint"])
            env.controller.draft = None

    def test_only_the_blogger_client_id_has_the_extra_line_about_where_the_value_comes_from(self):
        env = Env(provider=self.provider)
        for purpose in ("naver_apihub", "naver_searchad", "image_provider", "ai_assist"):
            for name, row in field_rows(env.controller.open_register(purpose).vm()).items():
                self.assertEqual(row["note"], "", (purpose, name))
            env.controller.draft = None
        rows = field_rows(env.controller.open_register("blogger").vm())
        self.assertEqual(rows["client_id"]["note"], T["keys_note_blogger_client_id"])
        self.assertIn("apps.googleusercontent.com", rows["client_id"]["note"])
        self.assertEqual(rows["client_secret"]["note"], "")
        self.assertEqual(keys_view.FIELD_NOTES, {("blogger", "client_id"): "keys_note_blogger_client_id"})

    def test_a_typed_client_id_is_never_put_into_the_view_model_even_though_it_is_shown_as_text_in_the_box(self):
        """글자로 보이는 칸도 값이 뷰모델·초안·확인 단계의 글에 들어가지 않는다 — 값은 입력 칸과 통(`SecretBox`)에만 있다."""
        env = Env(provider=self.provider)
        draft = env.controller.open_register("naver_apihub")
        draft.set_alias("예시")
        self.assertTrue(draft.go_confirm({}))
        dump = repr(draft.vm()) + repr(vars(draft)) + repr(vars(env.controller))
        self.assertNotIn(KEY, dump)
        self.assertEqual(draft.vm()["confirm"]["lines"][2], T["keys_reg_confirm_alias"].format(name="예시"))

    def test_the_example_world_keeps_every_box_masked_and_has_no_shape_line(self):
        env = Env()
        checked = 0
        for info in env.state.conn_data.purposes:
            if not info.takes_keys:
                continue
            for name, row in field_rows(keys_view.RegisterDraft(info).vm()).items():
                checked += 1
                self.assertEqual((row["secret"], row["shape"]), (True, ""), (info.key, name))
                self.assertEqual(row["note"], T["keys_note_blogger_client_id"] if (info.key, name) == ("blogger", "client_id") else "", f"{info.key}.{name}: 덧붙이는 한 줄은 칸 이름이 정한다 — 예시 세계에도 같다")
        self.assertGreaterEqual(checked, 8)

    def test_the_closed_build_has_no_blogger_box_at_all(self):
        with closed_world():
            data = self.load()
            blogger = next(info for info in data.purposes if info.key == "blogger")
            self.assertEqual((blogger.takes_keys, blogger.fields, blogger.fixed_names), (False, (), ()))
            env = Env(provider=self.provider)
            self.assertIsNone(env.controller.open_register("blogger"))

    def test_the_text_table_has_the_new_sentences_in_easy_words(self):
        for name in ("keys_reg_open_hint", "keys_reg_open_a11y", "keys_reg_shape", "keys_note_blogger_client_id", "conn_group_prep", "conn_prep_desc", "conn_prep_summary", "conn_prep_item"):
            self.assertIn(name, key_text.KEY_T, name)
            self.assertTrue(T[name].strip(), name)
        self.assertEqual(T["conn_group_prep"], "아직 앱이 쓰지 않는 연결(준비 중)")


# ---- 3) 별칭 바꾸기는 칩 ------------------------------------------------------------------------------------------------------------------------
class RenameChipsTest(Base):
    def test_the_blogger_rename_offers_the_two_slot_names_and_the_one_in_use_by_another_entry_is_off(self):
        self.add("blogger", "영문")
        env = Env(provider=self.provider)
        info = env.info("blogger")
        dialog = env.controller.rename_dialog(info, info.entries[0])
        self.assertEqual(dialog["fixed"], [{"name": "영문", "taken": False, "chosen": True}, {"name": "한글", "taken": False, "chosen": False}])
        self.assertEqual((dialog["fixed_hint"], dialog["taken"]), (T["bg_alias_hint"], T["bg_alias_taken"]))
        self.add("blogger", "한글", key=leak.make_key("b"))                    # 같은 키를 두 번 넣을 수는 없다 — 다른 가짜 키
        env.reload()
        info = env.info("blogger")
        english = next(entry for entry in info.entries if entry.name == "영문")
        dialog = env.controller.rename_dialog(info, english)
        self.assertEqual(dialog["fixed"], [{"name": "영문", "taken": False, "chosen": True}, {"name": "한글", "taken": True, "chosen": False}], "자기 이름은 꺼지지 않고 다른 항목의 이름만 꺼진다")

    def test_a_chip_that_is_off_is_what_the_service_refuses_and_a_free_chip_renames_through_the_real_path(self):
        self.add("blogger", "영문")
        self.add("blogger", "한글", key=leak.make_key("b"))
        env = Env(provider=self.provider)
        english = next(entry for entry in env.info("blogger").entries if entry.name == "영문")
        self.assertEqual(env.controller.start_rename("blogger", english.ref, "한글"), ("invalid", {"name": "duplicate"}), "꺼진 칩의 이름은 컨트롤러도 거절한다")
        self.assertEqual({entry.name for entry in env.info("blogger").entries}, {"영문", "한글"})
        korean = next(entry for entry in env.info("blogger").entries if entry.name == "한글")
        status, outcome = env.run(lambda **callbacks: env.controller.start_remove("blogger", korean.ref, **callbacks))
        self.assertEqual((status, outcome[0]), ("started", "ok"))
        english = env.info("blogger").entries[0]
        dialog = env.controller.rename_dialog(env.info("blogger"), english)
        self.assertEqual([item["taken"] for item in dialog["fixed"]], [False, False], "이름을 쓰던 항목이 없어지면 칩이 다시 켜진다")
        status, outcome = env.run(lambda **callbacks: env.controller.start_rename("blogger", english.ref, "한글", **callbacks))
        self.assertEqual((status, outcome[0]), ("started", "ok"))
        self.assertEqual([entry.name for entry in env.info("blogger").entries], ["한글"])
        dialog = env.controller.rename_dialog(env.info("blogger"), env.info("blogger").entries[0])
        self.assertEqual([item["chosen"] for item in dialog["fixed"]], [False, True])

    def test_the_other_services_keep_the_plain_input_line(self):
        self.add("ai_assist", "가")
        env = Env(provider=self.provider)
        info = env.info("ai_assist")
        dialog = env.controller.rename_dialog(info, info.entries[0])
        self.assertEqual((dialog["fixed"], dialog["fixed_hint"], dialog["value"]), ([], "", "가"))

    def test_the_closed_build_has_no_slot_names_to_offer(self):
        with closed_world():
            self.assertEqual(next(info for info in self.load().purposes if info.key == "blogger").fixed_names, ())


if __name__ == "__main__":
    unittest.main()
