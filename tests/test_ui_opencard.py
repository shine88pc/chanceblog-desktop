"""정보 카드의 '열려 있는 인터넷 기능' 줄(OPENCARD)과 묶음 정보의 선택 칸 `open_switches`(UI1C-BASE B3, 결정 D-946, 설계서 3-3-5·UT-28) 시험 — PySide6 없이 돈다.

켜는 순간 몰래 열린 채가 아님을 카드로 보이려는 것이라 **줄이 거짓이 되지 않는 것**이 전부다. 소스에서 켜진 상수 = 출하 표 = 묶음 정보의 칸 = 카드의 줄이 이어진다:
  1) `OpenCardTruthTest` — 닫힌 판(1.0.0)은 '없음' 한 줄뿐. 상수 열의 1,024가지 조합(AI-2a 의도적 갱신 — 스위치가 열이 되었다) 어디서든 줄이 열린 스위치와 같고('없음' 은 닫힘일 때만) 스위치 이름은 보이는 글에 없고 접힌 진단 정보에만 있다. 묶음 정보와 다르게 열렸을 때만 경보.
  2) `PackageInfoOpenSwitchesTest` — 빌드 도구가 만든 안쪽·바깥 정보의 `open_switches` 는 출하 표(합성 표로도)와 같고 `schema` 는 1 그대로이며, 앱의 읽개(`parse_open_switches`)는 모양이 틀린 칸을 무시한다.
     `parse_package_info` 의 반환(커밋·안내 두 칸)은 그대로다.
  3) `ReleaseCheckIgnoresNewFieldTest` — 점검 도구(`scripts/release_check.py`)와 묶음 자가 점검(`gui_entry.check_package_info`)은 새 칸을 모르고도 통과한다.
"""
import contextlib
import importlib.util
import itertools
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import capability_support as cs  # noqa: E402
import packaging_support as ps  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.ui.core import open_state, services, settings_view as sv  # noqa: E402
from chanceblog_desktop.ui.core import version as app_version  # noqa: E402
from chanceblog_desktop.ui.core.text import FORBIDDEN, T  # noqa: E402

HAVE_QT = importlib.util.find_spec("PySide6") is not None
if HAVE_QT:
    import ui_offscreen
    ui_offscreen.prepare_environment()                       # 창을 띄우지 않는다(offscreen) + 윈도 글꼴 폴더
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt import components as UI
    from chanceblog_desktop.ui.qt import screens as S

VersionInfo = app_version.VersionInfo
TEN = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "LOCAL_OCR", "NET_UPDATE_CHECK", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "UPDATE_APPLY", "NET_AI_ASSIST")        # AI-2a 의도적 갱신: 열째 스위치 `NET_AI_ASSIST` 를 더하고 변수 이름을 NINE 에서 TEN 으로 맞췄다
# 카드에 보이는 순서(= `open_state.KINDS`)와 쉬운 말 — 이 시험이 코드와 따로 적었다
CARD_ORDER = ("PAGES_BRANCH_PUSH", "NET_PAGES_SITE", "BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "NET_UPDATE_CHECK", "UPDATE_APPLY", "LOCAL_OCR", "EXTERNAL_WRITE", "NET_AI_ASSIST")
WORDS = {"PAGES_BRANCH_PUSH": "GitHub 에 글 올리기", "NET_PAGES_SITE": "공개 주소 확인", "BLOGGER_OAUTH_INPUT": "Blogger 로그인 정보 입력", "NET_BLOGGER_OAUTH": "Blogger 로그인",
         "NET_BLOGGER_DRAFT": "Blogger 초안 저장", "NET_UPDATE_CHECK": "업데이트 확인", "UPDATE_APPLY": "업데이트 설치", "LOCAL_OCR": "글자 읽기(이 PC 안에서만)",
         "EXTERNAL_WRITE": "글을 밖으로 보내는 일 허용(다른 기능과 함께일 때만 써요)", "NET_AI_ASSIST": "AI 에 요청 내용(주제나 키워드, 적어 둔 사실 등)을 보내 보완 받기(글 문장은 보내지 않아요)"}      # 의도적 갱신(AI-2a 고침 라운드 1, D-1111): 이름표가 '글의 일부를 보낸다' 고 말하던 것을 승인 범위(요청 내용·글 문장은 안 보냄)대로 고쳤다
NONE_LINE = "이 버전에서 열려 있는 인터넷 기능: 없음"
SOME_PREFIX = "이 버전에서 열려 있는 기능: "
MISMATCH = "묶음 정보와 다르게 열려 있어요. 알려 주세요"
NAMEY = re.compile(r"[A-Z][A-Z0-9]*_[A-Z0-9_]+")
NUMBER = ps.VERSION
COMMIT7 = ps.FAKE_COMMIT[:7]


def shipped_line():
    """지금의 출하 모양(`SHIPPED_ON`)에서 카드가 보이는 줄 — 표가 비면(되돌린 판) '없음' 한 줄이다."""
    return SOME_PREFIX + " · ".join(WORDS[name] for name in CARD_ORDER if name in cs.SHIPPED_ON) if cs.SHIPPED_ON else NONE_LINE


def opened(names):
    stack = contextlib.ExitStack()
    for name in TEN:
        stack.enter_context(mock.patch.object(capabilities, name, name in names))
    return stack


def info_of(version=None, data=None):
    return sv.info_vm(data, False, None, version)


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)


def a_data():
    return services.ConnectionsData(purposes=())


class OpenCardTruthTest(unittest.TestCase):
    def test_the_released_build_shows_exactly_one_none_line_and_no_alert(self):
        """(이름은 옛 것 — 사라진 id 0) 닫힌 판(1.0.0 과 같은 모양 — 아홉 상수를 모두 False 로 패치한 합성 판)의 줄은 '없음' 한 줄뿐이다. 켜기 묶음(D-950)의 출하 판의 줄은 아래 `test_the_shipped_build_...` 가 정확히 지킨다."""
        with opened(set()):
            for version in (None, VersionInfo("v1.0.0", "file"), VersionInfo("개발 버전", "dev"), VersionInfo("v1.0.0", "file", COMMIT7, "코드 서명 없음", ())):
                with self.subTest(version=version):
                    self.assertEqual(info_of(version)["open_switches"], {"text": NONE_LINE, "alert": ""})
        self.assertEqual(T["info_open_none"], NONE_LINE)

    def test_the_shipped_build_shows_exactly_the_shipped_kinds_in_card_order_and_the_alert_follows_the_package_list(self):
        """켜기 묶음(D-950) — 지금 소스의 출하 판: 줄은 `capability_support.SHIPPED_ON` 의 쉬운 말을 카드 순서대로 하나씩만 보이고 '없음' 이 없으며, 승인 밖 스위치(업데이트·글자 읽기)의 말은 없다.
        묶음 정보의 `open_switches`(= 출하 표)가 같은 이름이면 경보가 없고, 비어 있거나 하나라도 다르면 경보가 붙는다."""
        listed = lambda *names: VersionInfo("v1.0.0", "file", COMMIT7, "코드 서명 없음", tuple(names))  # noqa: E731
        shown = info_of(listed(*sorted(cs.SHIPPED_ON)), a_data())
        wanted = shipped_line()
        self.assertEqual(shown["open_switches"], {"text": wanted, "alert": ""})
        self.assertEqual("없음" in shown["open_switches"]["text"], not cs.SHIPPED_ON, "'없음' 은 켜진 것이 하나도 없을 때(되돌린 판)만 보인다")
        for name in cs.STAYS_OFF:
            self.assertNotIn(WORDS[name], shown["open_switches"]["text"], f"승인 밖 스위치 {name} 의 말이 줄에 있다")
        self.assertEqual(shown["diag"]["text"].splitlines()[-1], "open_switches: " + (", ".join(cs.SHIPPED_ON) or "none"))
        for other in ((), tuple(cs.SHIPPED_ON[:-1]), tuple(cs.SHIPPED_ON) + ("NET_UPDATE_CHECK",), tuple(TEN)):
            with self.subTest(package_lists=other):
                self.assertEqual(info_of(listed(*other), a_data())["open_switches"]["alert"], "" if set(other) == set(cs.SHIPPED_ON) else MISMATCH, "묶음 정보가 지금의 출하 표와 다르면 경보가 붙는다")
        self.assertEqual(info_of(None, a_data())["open_switches"]["alert"], "", "묶음 정보 파일을 읽지 못한 개발 화면에는 견줄 것이 없어 경보가 없다")

    def test_the_info_group_has_the_one_new_top_level_key_and_the_old_shapes_are_untouched(self):
        info = info_of(VersionInfo("v1", "file", COMMIT7, "알림"))
        self.assertEqual(set(info), {"key", "title", "open", "chips", "summary", "a11y", "version", "open_switches", "diag", "copy"})         # 의도적 갱신(UI1C-BASE, D-946): 새 칸 `open_switches` — 그 밖은 그대로
        self.assertEqual(set(info["open_switches"]), {"text", "alert"})
        self.assertEqual(set(info["version"]), {"label", "text", "notice"}, "버전 칸에는 새 줄을 넣지 않는다(옛 시험이 두 칸 모양을 못박는다)")
        self.assertEqual(set(info_of(VersionInfo("v1.2.3", "file"))["version"]), {"label", "text"})
        self.assertEqual(info_of(VersionInfo("v1.2.3", "file"))["version"], {"label": "버전", "text": "v1.2.3"})
        self.assertEqual((set(info["diag"]), set(info["copy"])), ({"show", "hide", "note", "text"}, {"text", "note"}))

    def test_every_one_of_the_512_combinations_gives_a_line_that_matches_the_open_switches(self):
        ran = 0
        for bits in itertools.product((False, True), repeat=len(TEN)):
            on = {name for name, bit in zip(TEN, bits) if bit}
            with self.subTest(on=sorted(on)), opened(on):
                shown = info_of(None, a_data())
                line = shown["open_switches"]["text"]
                labels = [WORDS[name] for name in CARD_ORDER if name in on]
                if on:
                    self.assertEqual(line, SOME_PREFIX + " · ".join(labels))
                else:
                    self.assertEqual(line, NONE_LINE)
                self.assertEqual("없음" in line, not on, "'없음' 은 열린 스위치가 하나도 없을 때만 보인다")
                self.assertEqual(len(labels), len(capabilities.open_switch_names()), "열린 스위치 하나에 쉬운 말 하나")
                names_line = shown["diag"]["text"].splitlines()[-1]
                self.assertEqual(names_line, "open_switches: " + (", ".join(capabilities.open_switch_names()) if on else "none"))
                self.assertEqual(shown["open_switches"]["alert"], "")
                ran += 1
        self.assertEqual(ran, 1024)

    def test_the_card_reads_through_open_state_each_time_and_a_changed_switch_changes_the_next_card(self):
        with opened(set()):
            self.assertEqual(info_of()["open_switches"]["text"], NONE_LINE)
            with opened({"EXTERNAL_WRITE", "PAGES_BRANCH_PUSH"}):
                self.assertEqual(info_of()["open_switches"]["text"], SOME_PREFIX + WORDS["PAGES_BRANCH_PUSH"] + " · " + WORDS["EXTERNAL_WRITE"])
            self.assertEqual(info_of()["open_switches"]["text"], NONE_LINE)
        self.assertEqual(info_of()["open_switches"]["text"], shipped_line(), "바깥(합성 판 밖)에서는 소스의 출하 값을 읽는다")
        fake = open_state.OpenState(names=("X_SWITCH",), kinds=("pages_site",))
        self.assertEqual(sv.info_vm(None, False, None, None, open_state=fake)["open_switches"]["text"], SOME_PREFIX + WORDS["NET_PAGES_SITE"], "시험이 읽은 값을 직접 줄 수 있다")

    def test_the_visible_lines_never_show_a_switch_name_and_the_names_are_only_in_the_folded_diagnostics(self):
        with opened(set(TEN)):
            info = info_of(VersionInfo("v1", "file", COMMIT7, "코드 서명 없음", tuple(TEN)), a_data())
        visible = list(strings(info["open_switches"])) + list(strings(info["version"]))
        for text in visible:
            self.assertIsNone(NAMEY.search(text), text)
            for name in TEN:
                self.assertNotIn(name, text)
        diag_line = info["diag"]["text"].splitlines()[-1]
        self.assertEqual(diag_line, "open_switches: " + ", ".join(capabilities.SWITCH_NAMES))
        self.assertEqual(info["open_switches"]["alert"], "", "묶음 정보와 같으면 경보가 없다")

    def test_the_alert_shows_only_when_the_package_lists_something_else_than_what_is_open(self):
        listed = lambda *names: VersionInfo("v1.0.0", "file", COMMIT7, "코드 서명 없음", tuple(names))  # noqa: E731
        with opened(set()):                                                                           # 합성 닫힌 판 — 출하 판이 열려 있어도 '묶음도 없음, 지금도 없음' 장면을 본다
            self.assertEqual(info_of(listed())["open_switches"]["alert"], "", "묶음도 없음, 지금도 없음")
            self.assertEqual(info_of(listed("EXTERNAL_WRITE"))["open_switches"]["alert"], MISMATCH, "묶음은 열렸다고 하는데 지금은 닫혀 있다")
        with opened({"EXTERNAL_WRITE", "NET_PAGES_SITE"}):
            self.assertEqual(info_of(listed())["open_switches"]["alert"], MISMATCH, "지금은 열려 있는데 묶음 정보에는 없다")
            self.assertEqual(info_of(listed("NET_PAGES_SITE", "EXTERNAL_WRITE"))["open_switches"]["alert"], "", "이름 순서는 상관없다")
            self.assertEqual(info_of(listed("EXTERNAL_WRITE"))["open_switches"]["alert"], MISMATCH)
            self.assertEqual(info_of(listed("EXTERNAL_WRITE", "NET_PAGES_SITE", "UPDATE_APPLY"))["open_switches"]["alert"], MISMATCH)
            for dev in (None, VersionInfo("개발 버전", "dev"), VersionInfo("v1.0.0", "file")):
                self.assertEqual(info_of(dev)["open_switches"]["alert"], "", "묶음 정보 파일을 읽지 못한 개발 화면에는 견줄 것이 없어 경보가 없다")

    def test_the_line_is_in_every_state_of_the_settings_screen_including_the_error_state(self):
        for state in ("loading", "normal", "empty", "error", "partial", "offline"):
            with self.subTest(state=state):
                data = a_data() if state in ("normal", "partial", "offline") else None
                with opened(set()):                                                                   # 합성 닫힌 판
                    view = sv.build_settings_view(data, state)
                    self.assertEqual(view["info"]["open_switches"], {"text": NONE_LINE, "alert": ""})
                self.assertEqual(sv.build_settings_view(data, state)["info"]["open_switches"]["text"], shipped_line(), "출하 판의 줄도 모든 상태에 있다")
        with opened({"NET_BLOGGER_OAUTH"}):
            self.assertEqual(sv.build_settings_view(None, "error")["info"]["open_switches"]["text"], SOME_PREFIX + WORDS["NET_BLOGGER_OAUTH"])

    def test_the_new_texts_follow_the_screen_text_rules_and_every_kind_has_one(self):
        keys = [key for key in T if key.startswith("open_kind_") or key in ("info_open_none", "info_open_some", "info_open_sep", "info_open_mismatch", "diag_open", "diag_none")]
        self.assertEqual(sorted(key for key in keys if key.startswith("open_kind_")), sorted("open_kind_" + kind for kind in open_state.KINDS), "용도 이름마다 쉬운 말이 하나씩 있고 남는 것이 없다")
        for key in keys:
            with self.subTest(key=key):
                value = T[key]
                for word in FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotIn(chr(0x7E), value)
                self.assertNotIn("://", value)
                self.assertNotIn("{" * 2, value)
                self.assertIsNone(NAMEY.search(value))
        self.assertEqual(sorted(WORDS.values()), sorted(T["open_kind_" + kind] for kind in open_state.KINDS), "이 시험이 적은 쉬운 말이 문구표와 같다")

    def test_the_card_has_no_other_reader_of_the_switches_than_open_state(self):
        import ast
        tree = ast.parse((ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "settings_view.py").read_text(encoding="utf-8"))
        imported = [(node.module, [alias.name for alias in node.names]) for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
        self.assertFalse([item for item in imported if "capabilities" in item[1] or item[0] == "capabilities"], "정보 카드·설정 카드가 스위치를 직접 읽지 않는다 — `open_state` 로만")
        self.assertIn(("open_state", ["read_open_state"]), imported)


def packaged(shipped=None, variant="inner"):
    """빌드 도구가 만드는 정보 사전 — 출하 표는 합성 표로 바꿔 끼울 수 있다."""
    if shipped is None:
        return ps.sample_info(variant)
    with mock.patch.object(ps.pkgcommon, "SHIPPED_OPEN_SWITCHES", tuple(shipped)):
        return ps.sample_info(variant)


class PackageInfoOpenSwitchesTest(unittest.TestCase):
    def test_both_copies_carry_the_field_right_after_signing_and_it_is_the_sorted_shipping_table(self):
        for variant in ("inner", "outer"):
            with self.subTest(variant=variant):
                info = packaged(None, variant)
                self.assertEqual(info["open_switches"], sorted(ps.pkgcommon.SHIPPED_OPEN_SWITCHES))
                self.assertEqual(info["open_switches"], sorted(cs.SHIPPED_ON), "지금의 출하 표(켜기 묶음 D-950)가 그대로 들어간다")
                keys = list(info)
                self.assertEqual(keys[keys.index("signing") + 1], "open_switches")
                self.assertEqual(info["schema"], 1, "schema 번호는 올리지 않는다(D-833 의 선택 칸 규칙)")

    def test_the_field_follows_a_synthetic_shipping_table_and_is_not_written_by_hand(self):
        """변이 MU-32 — 칸을 출하 표 대신 글자로 박으면 빨개진다. 합성 표로 바꿔 끼워도 칸이 그 표를 정렬해 따라간다."""
        for variant in ("inner", "outer"):
            for shipped, expected in ((("NET_PAGES_SITE", "EXTERNAL_WRITE"), ["EXTERNAL_WRITE", "NET_PAGES_SITE"]), (("UPDATE_APPLY",), ["UPDATE_APPLY"]), ((), [])):
                with self.subTest(variant=variant, shipped=shipped):
                    info = packaged(shipped, variant)
                    self.assertEqual(info["open_switches"], expected)
                    raw = ps.make_manifest.render_json(info)
                    self.assertEqual(json.loads(raw)["open_switches"], expected)
                    self.assertEqual(app_version.parse_open_switches(raw, NUMBER), tuple(expected), "앱의 읽개가 빌드 도구가 쓴 칸을 그대로 읽는다")

    def test_the_inner_copy_is_still_deterministic_and_the_old_readers_still_accept_the_info(self):
        first, second = ps.make_manifest.render_json(packaged(None, "inner")), ps.make_manifest.render_json(packaged(None, "inner"))
        self.assertEqual(first, second, "같은 입력이면 같은 바이트")
        for variant in ("inner", "outer"):
            raw = ps.make_manifest.render_json(packaged(("EXTERNAL_WRITE",), variant))
            self.assertEqual(app_version.parse_package_info(raw, NUMBER), (ps.FAKE_COMMIT[:7], app_version.PACKAGE_NOTICE), "옛 읽개(커밋·안내 두 칸)는 새 칸을 모르고도 같은 답을 낸다")

    def test_the_markdown_gets_one_line_only_when_the_field_exists(self):
        info = packaged(("EXTERNAL_WRITE",), "outer")
        text = ps.make_manifest.render_markdown(info)
        self.assertEqual(len([line for line in text.splitlines() if "켜진 채 출하하는" in line]), 1)
        self.assertIn("`EXTERNAL_WRITE`", text)
        none = ps.make_manifest.render_markdown(packaged((), "outer"))                             # 빈 출하 표(닫힌 판)의 글
        self.assertIn("없음 — 모두 꺼진 채 출하해요", none)
        real = ps.make_manifest.render_markdown(packaged(None, "outer"))                           # 지금의 진짜 출하 표
        self.assertEqual("없음 — 모두 꺼진 채 출하해요" in real, not cs.SHIPPED_ON, "'없음' 문장은 출하 표가 비어 있을 때(되돌린 판)만 있다")
        for name in cs.SHIPPED_ON:
            self.assertIn(f"`{name}`", real)
        old = {key: value for key, value in packaged((), "outer").items() if key != "open_switches"}
        self.assertNotIn("켜진 채 출하하는", ps.make_manifest.render_markdown(old), "칸이 없는 옛 정보는 줄을 더하지 않는다(예전과 글자까지 같다)")
        self.assertEqual([line for line in none.splitlines() if "켜진 채 출하하는" not in line], ps.make_manifest.render_markdown(old).splitlines(), "그 한 줄 말고는 같다")
        headings = [line for line in none.splitlines() if line.startswith("## ")]
        self.assertEqual(headings[:8], ["## 1. Version", "## 2. Git Commit", "## 3. SHA-256", "## 4. Dependency 목록", "## 5. Build 방법", "## 6. Malware 검사 결과", "## 7. 서명 여부", "## 8. SmartScreen 예상 동작"])

    def test_the_reader_ignores_a_field_of_the_wrong_shape_and_a_file_of_another_version(self):
        def raw(**changes):
            data = {"version": NUMBER, "channel": "dev", "git": {"commit": ps.FAKE_COMMIT, "clean": True}, "signing": {"signed": False}, "files": {}, "open_switches": ["EXTERNAL_WRITE"]}
            data.update(changes)
            return json.dumps({key: value for key, value in data.items() if value is not None})
        self.assertEqual(app_version.parse_open_switches(raw(), NUMBER), ("EXTERNAL_WRITE",))
        bad = {"목록이 아님": raw(open_switches="EXTERNAL_WRITE"), "사전": raw(open_switches={"a": 1}), "글이 아닌 이름": raw(open_switches=[1]), "중첩": raw(open_switches=[["EXTERNAL_WRITE"]]),
               "소문자": raw(open_switches=["external_write"]), "공백": raw(open_switches=["EXTERNAL WRITE"]), "한글": raw(open_switches=["스위치"]), "너무 긴 이름": raw(open_switches=["A" * 41]),
               "열세 개": raw(open_switches=[f"SWITCH_{index}" for index in range(13)]), "같은 이름 두 번": raw(open_switches=["EXTERNAL_WRITE", "EXTERNAL_WRITE"]), "빈 이름": raw(open_switches=[""]),
               "다른 버전": raw(version="9.9.9"), "버전 없음": raw(version=None), "깨진 글": "banana", "빈 글": "", "목록 글": "[1, 2]", "null": "null", "깊은 중첩": "[" * 100000 + "]" * 100000,
               "글이 아닌 입력": None, "바이트": b"{}"}
        for label, text in bad.items():
            with self.subTest(label=label):
                self.assertEqual(app_version.parse_open_switches(text, NUMBER), ())
        for count in (0, 1, 12):
            names = [f"SWITCH_{index}" for index in range(count)]
            self.assertEqual(app_version.parse_open_switches(raw(open_switches=names), NUMBER), tuple(names), "열두 개까지는 읽는다")
        self.assertEqual(app_version.parse_open_switches(raw(open_switches=None), NUMBER), (), "칸이 없으면 빈 튜플")
        huge = raw(files={"a": "b" * (app_version.INFO_READ_LIMIT + 1)})
        self.assertEqual(app_version.parse_open_switches(huge, NUMBER), ())

    def test_the_old_reader_function_keeps_its_two_value_answer_with_or_without_the_new_field(self):
        text = json.dumps({"version": NUMBER, "channel": "dev", "git": {"commit": ps.FAKE_COMMIT}, "signing": {"signed": False}, "files": {}})
        with_field = json.dumps({**json.loads(text), "open_switches": ["EXTERNAL_WRITE"]})
        self.assertEqual(app_version.parse_package_info(text, NUMBER), (COMMIT7, app_version.PACKAGE_NOTICE))
        self.assertEqual(app_version.parse_package_info(with_field, NUMBER), (COMMIT7, app_version.PACKAGE_NOTICE))
        self.assertEqual(len(app_version.parse_package_info(with_field, NUMBER)), 2)

    def test_read_version_puts_the_field_in_the_fifth_place_and_keeps_the_old_values_equal(self):
        with ps.temp_dir() as tmp:
            root = Path(tmp)
            ps.write(root / "VERSION", NUMBER + "\n")
            plain = app_version.read_version(root / "VERSION")
            self.assertEqual(plain, VersionInfo("v" + NUMBER, "file"))
            self.assertEqual(plain.open_switches, ())
            ps.write(root / "PACKAGE_INFO.json", json.dumps({"version": NUMBER, "channel": "dev", "git": {"commit": ps.FAKE_COMMIT}, "signing": {"signed": False}, "files": {}, "open_switches": ["EXTERNAL_WRITE"]}))
            listed = app_version.read_version(root / "VERSION")
            self.assertEqual((listed.commit, listed.notice, listed.open_switches), (COMMIT7, app_version.PACKAGE_NOTICE, ("EXTERNAL_WRITE",)))
            ps.write(root / "PACKAGE_INFO.json", json.dumps({"version": NUMBER, "channel": "dev", "git": {"commit": ps.FAKE_COMMIT}, "signing": {"signed": False}, "files": {}, "open_switches": []}))
            self.assertEqual(app_version.read_version(root / "VERSION"), VersionInfo("v" + NUMBER, "file", COMMIT7, app_version.PACKAGE_NOTICE, ()))
        self.assertEqual(VersionInfo("v1", "file"), VersionInfo("v1", "file", "", "", ()))
        self.assertEqual(len({VersionInfo("v1", "file"), VersionInfo("v1", "file", "", "", ())}), 1)
        self.assertEqual([field for field in VersionInfo.__dataclass_fields__], ["text", "source", "commit", "notice", "open_switches"], "새 칸은 꼬리에 덧붙었다")


@unittest.skipUnless(HAVE_QT, "PySide6 가 없다 — 정보 카드를 실제로 그리는 시험은 로컬(Qt 있는 환경)에서만 돈다")
class OpenCardQtTest(unittest.TestCase):
    """실제 정보 카드(`ui/qt/screens.py::info_card`)가 새 줄을 그린다 — 닫힌 판은 '없음' 한 줄, 열리면 쉬운 말, 다르면 경보 한 줄. 줄은 다른 작은 글처럼 줄바꿈하고 카드를 넓히지 않는다."""

    @classmethod
    def setUpClass(cls):
        cls.app = qapp.make_app([])

    def labels(self, version=None, data=None, with_diag=True):
        frame = S.info_card(sv.info_vm(data, True, None, version), None, with_diag)
        self.addCleanup(frame.deleteLater)
        return frame, [label.plain_text() for label in frame.findChildren(UI.Label)]

    def test_the_closed_build_draws_the_none_line_once_right_after_the_version_and_the_notice(self):
        with opened(set()):                                                                           # 합성 닫힌 판(켜기 묶음 D-950 의 출하 판이 열려 있어도 같은 장면)
            package = VersionInfo("v1.0.0", "file", COMMIT7, app_version.PACKAGE_NOTICE)
            _frame, labels = self.labels(package)
            self.assertEqual(labels[:4], ["버전", f"v1.0.0 · 커밋 {COMMIT7}", "코드 서명 없음", NONE_LINE])
            self.assertEqual(labels.count(NONE_LINE), 1)
            _frame, plain = self.labels(VersionInfo("v1.0.0", "file"))
            self.assertEqual(plain[:3], ["버전", "v1.0.0", NONE_LINE], "묶음 정보가 없는 개발 화면에도 줄은 한 줄 있다")
            self.assertEqual(len(plain), len(labels) - 1, "개발 화면과 다른 것은 안내 한 줄뿐이다")
        shipped = shipped_line()       # 출하 판 — 줄은 한 번, 묶음 정보가 같은 이름을 적었으면 경보가 없다
        _frame, labels = self.labels(VersionInfo("v1.0.0", "file", COMMIT7, app_version.PACKAGE_NOTICE, tuple(sorted(cs.SHIPPED_ON))))
        self.assertEqual((labels[3], labels.count(shipped), MISMATCH in labels), (shipped, 1, False))

    def test_an_open_switch_changes_the_drawn_line_and_a_mismatch_adds_the_alert_line_after_it(self):
        with opened({"NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "EXTERNAL_WRITE"}):
            _frame, labels = self.labels(VersionInfo("v1.0.0", "file", COMMIT7, app_version.PACKAGE_NOTICE, ("EXTERNAL_WRITE", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")))
            self.assertEqual(labels[3], SOME_PREFIX + " · ".join(WORDS[name] for name in ("NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "EXTERNAL_WRITE")))
            self.assertNotIn(MISMATCH, labels)
            _frame, labels = self.labels(VersionInfo("v1.0.0", "file", COMMIT7, app_version.PACKAGE_NOTICE, ()))
            self.assertEqual(labels[4], MISMATCH, "묶음 정보와 다르게 열려 있으면 줄 바로 뒤에 경보 한 줄이 붙는다")
            self.assertEqual(labels.count(MISMATCH), 1)

    def test_the_line_is_a_wrapping_caption_and_never_shows_a_switch_name(self):
        with opened(set(TEN)):
            frame, labels = self.labels(VersionInfo("v1.0.0", "file", COMMIT7, app_version.PACKAGE_NOTICE, ()), a_data())
            line = next(label for label in frame.findChildren(UI.Label) if label.plain_text().startswith(SOME_PREFIX))
            self.assertTrue(line.wordWrap())
            self.assertEqual(line.property("role"), "caption")
            diag_body = frame.findChildren(UI.Disclosure)[0].body                    # 접힌 진단 정보(고정폭) 안의 마지막 줄만 이름 그대로다
            for label in frame.findChildren(UI.Label):
                if label is not diag_body:
                    self.assertIsNone(NAMEY.search(label.plain_text()), label.plain_text())
            self.assertEqual(diag_body.plain_text().splitlines()[-1], "open_switches: " + ", ".join(capabilities.SWITCH_NAMES))

    def test_the_card_of_the_error_state_has_the_line_too(self):
        with opened(set()):
            _frame, labels = self.labels(VersionInfo("v1.0.0", "file"), None, with_diag=False)
            self.assertIn(NONE_LINE, labels)
        _frame, labels = self.labels(VersionInfo("v1.0.0", "file"), None, with_diag=False)
        self.assertIn(shipped_line(), labels)


class ReleaseCheckIgnoresNewFieldTest(unittest.TestCase):
    def test_the_release_check_tool_still_reads_the_repository_and_nothing_fails_because_of_the_new_field(self):
        import release_check_support as rs
        rc = rs.rc
        rows = rc.run_checks(ROOT, selftest_runner=rs.selftest_ok)                       # 자가 점검은 가짜 결과(소스 실행 모양) — 점검 도구가 저장소를 읽는 길만 본다
        self.assertEqual([row.number for row in rows], list(range(1, 13)))
        for row in rows:
            self.assertIn(row.status, rc.STATUSES, row.number)
            self.assertNotIn("예상하지 못한 오류", row.basis, f"{row.number}번: {row.basis}")
        for number in (1, 4, 8, 12):                                                      # 안전 항목은 실패가 아니다(`tests/test_release_check.py` 의 `RealRepositoryTest` 와 같은 항목)
            self.assertNotEqual(rows[number - 1].status, rc.STATUS_FAIL, f"{number}번: {rows[number - 1].basis}")

    def test_the_package_self_check_accepts_an_info_with_and_without_the_field(self):
        with ps.temp_dir() as tmp:
            ps.write(Path(tmp) / ps.pkgcommon.INFO_MD, "x")
            info = ps.sample_info("inner")
            self.assertIn("open_switches", info)
            with_field = ps.gui_entry.check_package_info(tmp, info, True)
            without = ps.gui_entry.check_package_info(tmp, {key: value for key, value in info.items() if key != "open_switches"}, True)
            self.assertEqual((with_field.status, without.status), ("ok", "ok"), (with_field.text, without.text))
            odd = ps.gui_entry.check_package_info(tmp, {**info, "open_switches": ["아무 글"]}, True)
            self.assertEqual(odd.status, "ok", "낡은 점검은 새 칸의 값을 보지 않는다(읽는 쪽 앱이 모양을 따진다)")


if __name__ == "__main__":
    unittest.main()
