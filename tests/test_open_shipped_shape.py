"""켜기 묶음(OPEN C1, 결정 D-950에서 D-952)의 **출하 모양** 시험 — 소스 상수·출하 표·시험의 출하 모양 표(`capability_support.SHIPPED_ON`)·관문·화면이 읽는 값·묶음 정보·점검표가 서로 같은 이야기를 한다.

예전 시험들은 '스위치가 모두 꺼짐' 을 글자로 못박았다. 켜는 변경은 그 시험들을 약하게 하지 않고 **정확히 어느 이름이 켜졌는지** 말하는 열린 모양으로 바꾼다 — 단계(O1 Pages 올리기 → O2 Blogger 로그인 → O3 Blogger 초안 쓰기)마다 바뀌는 곳은
`tests/capability_support.py` 의 표(`SHIPPED_ON`·`OPEN_USES`·`RELEASE_ROWS`·`RELEASE_COUNTS`)와 소스·출하 표뿐이고 이 시험은 그대로 둔다. 지키는 것:
  1) 소스에서 글자 그대로 `True` 인 상수 = 출하 표 = 시험의 표. 켜진 것은 승인한 여섯 가운데서만, 단계 묶음(O1·O2·O3)이 통째로이고, O3 는 O1·O2 가 있어야 한다. 승인 밖(업데이트 둘·글자 읽기·AI 보조 접속)은 계속 꺼져 있고 출하 표에 없다.
  2) 상수 열 개의 1,024가지 조합 전부에서(OPENR 의도적 갱신 — 새 바탕에서 스위치가 열 개가 되었다) `require_net`(일곱 용도)·`require_external_write`·`read_open_state`·`open_switch_names`·묶음 자가 점검이 코드와 따로 적은 진리표와 같다.
  3) 출하 모양(합성 판 없이) — 관문이 열어 주는 용도의 정확한 목록·화면이 읽는 다섯 값·어댑터 등록 종류·묶음 정보의 칸·점검표 5·6번이 모두 단계의 표와 같다.
네트워크·실제 시크릿 없이 돈다(스위치는 `mock.patch.object` 로만 바꾼다 — 합성 판은 열 상수를 모두 패치한다).
"""
import collections
import io
import itertools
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
sys.path.insert(0, str(ROOT / "packaging"))
sys.path.insert(0, str(ROOT / "scripts"))
import capability_support as cs  # noqa: E402
import open_docs_support as ds  # noqa: E402
import packaging_support as ps  # noqa: E402
import release_check_support as rs  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import external, wiring  # noqa: E402
from chanceblog_desktop.ui.core import open_state  # noqa: E402

TEN = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "LOCAL_OCR", "NET_UPDATE_CHECK", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT", "UPDATE_APPLY", "NET_AI_ASSIST")      # 코드의 표를 읽지 않고 따로 적은 열(OPENR 의도적 갱신: 열째 `NET_AI_ASSIST` 를 더하고 변수 이름을 NINE 에서 TEN 으로 맞췄다)
# 승인한 켜기 묶음의 단계 — O1 Pages 올리기·O2 Blogger 로그인·O3 Blogger 초안 쓰기(D-950). 한 묶음은 통째로 켜진다.
GROUPS = {"O1": ("EXTERNAL_WRITE", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH"), "O2": ("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH"), "O3": ("NET_BLOGGER_DRAFT",)}
# 용도 → (윗 스위치 `EXTERNAL_WRITE` 가 필요한가, 켜져 있어야 하는 좁은 스위치들) — 코드(`require_net`)와 따로 적었다(NET 설계서 3.3)
TRUTH = {"update_check": (False, ("NET_UPDATE_CHECK",)), "pages_site": (True, ("NET_PAGES_SITE",)), "pages_branch": (True, ("PAGES_BRANCH_PUSH",)), "blogger_oauth": (False, ("NET_BLOGGER_OAUTH",)),
         "blogger_read": (False, ("NET_BLOGGER_OAUTH",)), "blogger_draft": (True, ("NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")), "ai_assist": (False, ("NET_AI_ASSIST",))}
KIND_OF = {"PAGES_BRANCH_PUSH": "pages_branch", "NET_PAGES_SITE": "pages_site", "BLOGGER_OAUTH_INPUT": "blogger_input", "NET_BLOGGER_OAUTH": "blogger_oauth", "NET_BLOGGER_DRAFT": "blogger_draft",
           "NET_UPDATE_CHECK": "update_check", "UPDATE_APPLY": "update_apply", "LOCAL_OCR": "local_ocr", "EXTERNAL_WRITE": "external_write", "NET_AI_ASSIST": "ai_assist"}
READERS = {"EXTERNAL_WRITE": "external_write_enabled", "BLOGGER_OAUTH_INPUT": "blogger_oauth_input_enabled", "LOCAL_OCR": "local_ocr_enabled", "NET_UPDATE_CHECK": "net_update_check_enabled",
           "NET_PAGES_SITE": "net_pages_site_enabled", "PAGES_BRANCH_PUSH": "pages_branch_push_enabled", "NET_BLOGGER_OAUTH": "net_blogger_oauth_enabled", "NET_BLOGGER_DRAFT": "net_blogger_draft_enabled",
           "UPDATE_APPLY": "update_apply_enabled", "NET_AI_ASSIST": "net_ai_assist_enabled"}


def net_verdict(use):
    try:
        capabilities.require_net(use, "시험")
    except AppError as error:
        return error.code
    return None


def write_verdict():
    try:
        capabilities.require_external_write("시험")
    except AppError as error:
        return error.code
    return None


def expected_net(use, on):
    needs_write, needed = TRUTH[use]
    if needs_write and "EXTERNAL_WRITE" not in on:
        return "EXTERNAL_WRITE_DISABLED"
    if not all(name in on for name in needed):
        return "NETWORK_DISABLED"
    return None


def expected_state(on):
    """`read_open_state()` 의 다섯 값 — 코드와 따로 적은 진리표."""
    external_on = "EXTERNAL_WRITE" in on
    return {"pages_push": external_on and "PAGES_BRANCH_PUSH" in on, "pages_site": external_on and "NET_PAGES_SITE" in on, "blogger_input": "BLOGGER_OAUTH_INPUT" in on,
            "blogger_login": "NET_BLOGGER_OAUTH" in on, "blogger_draft": external_on and "NET_BLOGGER_OAUTH" in on and "NET_BLOGGER_DRAFT" in on}


def shown(state):
    return {name: getattr(state, name) for name in ("pages_push", "pages_site", "blogger_input", "blogger_login", "blogger_draft")}


class ShippedShapeTest(unittest.TestCase):
    def test_the_source_the_ship_table_and_the_expected_table_name_exactly_the_same_switches(self):
        on_now = tuple(name for name in capabilities.SWITCH_NAMES if getattr(capabilities, name) is True)
        self.assertEqual(on_now, cs.SHIPPED_ON, "소스에서 글자 그대로 True 인 상수가 시험의 출하 모양 표와 다르다")
        self.assertEqual(pkgcommon().SHIPPED_OPEN_SWITCHES, cs.SHIPPED_ON, "출하 표가 시험의 출하 모양 표와 다르다")
        self.assertEqual(capabilities.open_switch_names(), cs.SHIPPED_ON)
        self.assertEqual(len(set(cs.SHIPPED_ON)), len(cs.SHIPPED_ON), "같은 이름이 두 번 있다")
        self.assertEqual(sorted(capabilities.SWITCH_NAMES), sorted(TEN), "이 시험이 따로 적은 열과 `SWITCH_NAMES` 가 다르다 — 새 상수를 시험에 알린다")
        self.assertEqual(tuple(name for name in pkgcommon().GATE_CONSTANTS if name in pkgcommon().SHIPPED_OPEN_SWITCHES), pkgcommon().SHIPPED_OPEN_SWITCHES, "출하 표는 `GATE_CONSTANTS` 의 순서를 따른다")
        for name in TEN:
            self.assertIs(getattr(capabilities, name), name in cs.SHIPPED_ON, name)
            self.assertIs(getattr(capabilities, READERS[name])(), name in cs.SHIPPED_ON, name)

    def test_only_the_approved_groups_are_on_whole_groups_only_and_the_last_group_needs_the_two_before_it(self):
        approved = {name for names in GROUPS.values() for name in names}
        on = set(cs.SHIPPED_ON)
        self.assertEqual(len(approved), 6, "운영자가 승인한 상수는 여섯이다(D-950)")
        self.assertTrue(on <= approved, f"승인 밖 스위치가 켜져 있다: {sorted(on - approved)}")
        present = {key for key, names in GROUPS.items() if set(names) <= on}
        for key, names in GROUPS.items():
            self.assertIn(len(set(names) & on), (0, len(names)), f"{key} 묶음은 통째로 켜지거나 통째로 꺼져 있다")
        if "O3" in present:
            self.assertTrue({"O1", "O2"} <= present, "Blogger 초안 쓰기(O3)는 외부 쓰기(O1)와 Blogger 로그인(O2)이 켜진 뒤에만 의미가 있다")

    def test_the_switches_outside_the_approval_stay_off_and_are_not_in_the_ship_table(self):
        self.assertEqual(sorted(cs.STAYS_OFF), ["LOCAL_OCR", "NET_AI_ASSIST", "NET_UPDATE_CHECK", "UPDATE_APPLY"], "승인 밖 넷 — AI 보조 접속(확인 072 ①)은 켜기 묶음의 승인에 없다(OPENR 의도적 강화)")
        for name in cs.STAYS_OFF:
            with self.subTest(name=name):
                self.assertIs(getattr(capabilities, name), False)
                self.assertIs(getattr(capabilities, READERS[name])(), False)
                self.assertNotIn(name, pkgcommon().SHIPPED_OPEN_SWITCHES)
                self.assertNotIn(name, cs.SHIPPED_ON)
        self.assertEqual(net_verdict("update_check"), "NETWORK_DISABLED", "업데이트 확인은 출하 판에서도 거절한다")
        self.assertEqual(net_verdict("ai_assist"), "NETWORK_DISABLED", "AI 보조 접속은 출하 판에서도 거절한다(켜는 것은 새 번호로만)")
        self.assertNotIn("NET_AI_ASSIST", pkgcommon().SHIPPED_OPEN_SWITCHES)
        self.assertNotIn("NET_AI_ASSIST", capabilities.open_switch_names())
        with self.assertRaises(AppError) as caught:
            capabilities.require_update_apply("시험")
        self.assertEqual(caught.exception.code, "UPDATE_DISABLED")
        with self.assertRaises(AppError) as caught:
            capabilities.require_local_ocr("시험")
        self.assertEqual(caught.exception.code, "OCR_UNAVAILABLE")

    def test_the_gates_of_the_shipped_build_open_exactly_the_uses_of_the_stage_table(self):
        opened = sorted(use for use in TRUTH if net_verdict(use) is None)
        self.assertEqual(opened, sorted(cs.OPEN_USES), "출하 판에서 열린 용도의 정확한 목록이 단계의 표와 다르다")
        self.assertEqual(opened, sorted(use for use in TRUTH if expected_net(use, set(cs.SHIPPED_ON)) is None))
        self.assertEqual(write_verdict() is None, "EXTERNAL_WRITE" in cs.SHIPPED_ON)
        for use in TRUTH:
            if use not in cs.OPEN_USES:
                self.assertIn(net_verdict(use), ("NETWORK_DISABLED", "EXTERNAL_WRITE_DISABLED"), use)
        self.assertNotIn("update_check", cs.OPEN_USES)
        self.assertNotIn("ai_assist", cs.OPEN_USES, "AI 보조 접속은 출하 판에서 열린 용도가 아니다")

    def test_the_screen_reads_the_shipped_values_and_the_card_kinds_in_order(self):
        state = open_state.read_open_state()
        self.assertEqual(shown(state), expected_state(set(cs.SHIPPED_ON)))
        self.assertEqual(state.names, cs.SHIPPED_ON)
        wanted = {KIND_OF[name] for name in cs.SHIPPED_ON}
        self.assertEqual(state.kinds, tuple(kind for kind in open_state.KINDS if kind in wanted))
        for name in cs.STAYS_OFF:
            self.assertNotIn(KIND_OF[name], state.kinds, f"{name} 의 용도가 화면에 열린 것으로 읽힌다")

    def test_the_adapters_the_wiring_plugs_follow_the_shipped_switches_and_never_the_update_one(self):
        with cs.only_open(*cs.SHIPPED_ON):                                         # 합성 판(출하 모양 그대로) + 빈 등록부
            kinds = wiring.register_enabled()
            expected = tuple(sorted(kind for kind, wanted in (("pages_git", {"EXTERNAL_WRITE", "PAGES_BRANCH_PUSH"} <= set(cs.SHIPPED_ON)), ("blogger", "NET_BLOGGER_OAUTH" in cs.SHIPPED_ON)) if wanted))
            self.assertEqual(kinds, expected)
            self.assertNotIn(external.KIND_UPDATE, kinds)
            self.assertNotIn(external.KIND_NAVER_PUBLISH, kinds)

    def test_the_package_info_field_and_the_package_self_check_follow_the_ship_table(self):
        for variant in ("inner", "outer"):
            self.assertEqual(ps.sample_info(variant)["open_switches"], sorted(cs.SHIPPED_ON))
        result = ps.gui_entry.check_capabilities()
        self.assertEqual(result.status, "ok", result.text)
        for name in cs.SHIPPED_ON:
            self.assertIn(name, result.text)
        self.assertEqual(bool(pkgcommon().SHIPPED_OPEN_SWITCHES), bool(cs.SHIPPED_ON), "출하 표가 비어 있는지는 시험의 표와 같다 — 비어 있지 않으면 tls 점검 줄이 필수이고 비어 있으면 알림이다(되돌린 판 포함, `test_packaging_entry.TlsCheckTest`)")


class SelftestTlsLineRuleTest(unittest.TestCase):
    """S1 W-5 — 묶음 판정(`build_package.judge_selftest`)이 **출하 표에 이름이 하나라도 있으면 `tls` 줄을 필수로** 요구한다. 무거운 `test_packaging_entry` 를 돌리지 않고도 이 한 줄을 없앤 변이(S17)가 빨개지게 하는 가벼운 합성 시험이다
    (표가 비어 있으면 줄이 없어도 거절 조건이 아니다 — 닫힌 판의 약속)."""

    def judge(self, table, **selftest):
        with mock.patch.object(ps.pkgcommon, "SHIPPED_OPEN_SWITCHES", tuple(table)):
            return ps.build_package.judge_selftest(ps.build_package.parse_selftest(ps.selftest_text(**selftest)), allow_missing_gate=False)

    def test_a_filled_ship_table_requires_the_tls_line_and_a_passing_one_and_an_empty_table_does_not(self):
        for table in (("EXTERNAL_WRITE",), cs.APPROVED_OPEN, ("NET_UPDATE_CHECK",)):
            with self.subTest(table=table):
                ok, _gate, _override, bad = self.judge(table, drop=("tls",))
                self.assertEqual((ok, bad), (False, ["tls"]), "표에 이름이 있는데 `tls` 줄이 없는 묶음은 거절한다")
                ok, _gate, _override, bad = self.judge(table, overrides={"tls": ("fail", "보안 접속 부품을 점검하지 못했어요")})
                self.assertEqual((ok, bad), (False, ["tls"]), "`tls` 줄이 실패면 거절한다")
                self.assertEqual(self.judge(table)[:1], (True,), "대조 — 줄이 있고 통과면 통과한다")
        ok, _gate, _override, bad = self.judge((), drop=("tls",))
        self.assertEqual((ok, bad), (True, []), "표가 비어 있으면 줄이 없어도 거절 조건이 아니다(닫힌 판의 약속)")


class TruthTable512Test(unittest.TestCase):
    def test_every_one_of_the_512_combinations_agrees_across_the_gates_the_screen_values_the_names_and_the_package_check(self):
        """(이름은 옛 것 — 사라진 id 0. OPENR 의도적 갱신: 스위치가 열 개가 되어 1,024가지다) 상수 열 개의 1,024가지 조합 어디서든: ① `require_net` 일곱 용도 ② `require_external_write` ③ `read_open_state` 다섯 값과 이름·용도 이름 ④ `open_switch_names` ⑤ 묶음 자가 점검(진짜 출하 표와 정확히 같을 때만 통과)이 코드와 따로 적은 표와 같다."""
        informational = set(pkgcommon().INFORMATIONAL_SWITCHES)
        real_table = set(pkgcommon().SHIPPED_OPEN_SWITCHES)
        ran = 0
        for bits in itertools.product((False, True), repeat=len(TEN)):
            on = {name for name, bit in zip(TEN, bits) if bit}
            with self.subTest(on=sorted(on)), cs.only_open(*on):
                for use in TRUTH:
                    self.assertEqual(net_verdict(use), expected_net(use, on), f"{use}")
                self.assertEqual(write_verdict(), None if "EXTERNAL_WRITE" in on else "EXTERNAL_WRITE_DISABLED")
                state = open_state.read_open_state()
                self.assertEqual(shown(state), expected_state(on))
                self.assertEqual(state.names, tuple(name for name in capabilities.SWITCH_NAMES if name in on))
                wanted = {KIND_OF[name] for name in on}
                self.assertEqual(state.kinds, tuple(kind for kind in open_state.KINDS if kind in wanted))
                self.assertEqual(capabilities.open_switch_names(), state.names)
                for name in TEN:
                    self.assertIs(getattr(capabilities, READERS[name])(), name in on, name)
                check = ps.gui_entry.check_capabilities()
                self.assertEqual(check.status == "ok", (on - informational) == real_table, f"{check.status}: {check.text}")
                ran += 1
        self.assertEqual(ran, 1024)

    def test_a_look_alike_value_never_opens_what_the_shipped_row_opens(self):
        """출하 모양에서 상수 하나를 `1`·`'yes'` 같은 참 비슷한 값으로 바꾸면 그 상수에 기대는 용도는 열리지 않는다(읽는 함수도 거짓)."""
        for name in cs.SHIPPED_ON:
            for value in (1, "yes", "True", [1], object(), 2, "1", None):
                with self.subTest(name=name, value=repr(value)[:20]), mock.patch.object(capabilities, name, value):
                    self.assertIs(getattr(capabilities, READERS[name])(), False)
                    on = set(cs.SHIPPED_ON) - {name}
                    for use in TRUTH:
                        self.assertEqual(net_verdict(use), expected_net(use, on), f"{use}: {name}={value!r}")
                    self.assertNotIn(name, capabilities.open_switch_names())


class ReleaseCheckShippedRowsTest(unittest.TestCase):
    """4-b(N7CHECK 기대값) — 점검표가 켜진 나무에서 내는 5·6번 상태와 요약 숫자를 단계의 표로 못박는다. 5번은 O1 에서, 6번은 넷이 모두 켜지는 O3 에서 '아직' 에서 '수동' 으로 오른다. PASS 는 어느 단계에서도 없다."""

    def test_rows_five_and_six_and_the_summary_follow_the_stage_table_and_never_pass(self):
        rc = rs.rc
        rows = {row.number: row for row in rc.run_checks(ROOT, selftest_runner=rs.selftest_ok)}
        for number, wanted in cs.RELEASE_ROWS.items():
            self.assertEqual(rows[number].status, wanted, f"{number}번: {rows[number].basis}")
        for number in (5, 6, 7):
            self.assertNotEqual(rows[number].status, rc.STATUS_PASS, number)
        counts = collections.Counter(row.status for row in rows.values())
        self.assertEqual({status: counts.get(status, 0) for status in cs.RELEASE_COUNTS}, cs.RELEASE_COUNTS, "점검표 요약이 단계의 표와 다르다")
        out = io.StringIO()
        code = rc.main([], out=out, selftest_runner=rs.selftest_ok)
        self.assertEqual(code, 0)
        line = next(item for item in out.getvalue().splitlines() if item.startswith("요약:"))
        self.assertEqual(line, "요약: " + " · ".join(f"{status} {cs.RELEASE_COUNTS[status]}" for status in rc.STATUSES))
        for number in (5, 6):
            if cs.RELEASE_ROWS[number] == "아직(미구현)":
                self.assertIn("꺼져 있는 것:", rows[number].basis)
            else:
                self.assertIn("모두 켜져 있다", rows[number].basis)

    def test_item_four_stays_a_pass_with_the_open_switches_in_its_gate_text(self):
        """기본 설정에서 유료 호출 불가(4번) — 켜기 묶음의 켜진 스위치는 유료 호출을 열지 않는다. 근거 글의 관문 상수는 출하 값 그대로(켜짐·꺼짐)를 말한다."""
        rows = {row.number: row for row in rs.rc.run_checks(ROOT, selftest_runner=rs.selftest_ok)}
        self.assertEqual(rows[4].status, rs.rc.STATUS_PASS, rows[4].basis)
        for name in ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "LOCAL_OCR"):
            self.assertIn(f"{name}={'켜짐' if name in cs.SHIPPED_ON else '꺼짐'}", rows[4].basis)


class DocsStateTest(unittest.TestCase):
    """문서가 '지금' 이라고 말하는 곳이 출하 모양과 같다 — 시험이 못 잡던 낡은 현재형 문장(예: '출하 표는 지금 비어 있다')이 켜는 변경 뒤에도 남지 않게 한다. 역사를 적은 문장(1.0.0·그때·갈래 이름이 붙은 것)은 건드리지 않는다."""

    DOCS = ("README.md", "docs/SECURITY.md", "docs/PACKAGE.md", "docs/ARCHITECTURE.md", "docs/RELEASE.md", "docs/BLOGGER_SETUP.md")

    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_the_blogger_section_table_of_the_security_doc_has_the_shipped_value_of_every_switch(self):
        text = self.read("docs/SECURITY.md")
        section = ds.section_after(text, ds.BLOGGER_HEADING)                              # 소제목은 앞머리로 찾는다 — 제목 뒤의 글이 바뀌어도 표는 그대로 읽힌다
        self.assertIsNotNone(section, "SECURITY.md 의 Blogger 절에 '스위치와 켜는 순서' 소제목이 있어야 한다")
        rows = {}
        for line in section.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            found = re.fullmatch(r"`([A-Z_]+)`", cells[0]) if cells else None
            if found:
                rows[found.group(1)] = cells[1]
        self.assertEqual(sorted(rows), sorted(("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "EXTERNAL_WRITE", "NET_BLOGGER_DRAFT")), "표의 스위치 행이 넷이다")
        for name, value in rows.items():
            self.assertEqual(value, cs.shipped_literal(name), f"{name}: 이 표의 출하 값은 소스의 글자 그대로의 값이다")

    def test_no_current_tense_sentence_says_the_ship_table_is_empty_or_everything_is_off_while_something_ships_on(self):
        """문장마다 **그 문장이 거짓이 되는 조건** 이 참인 동안만 금지한다 — 표가 비면(되돌린 판) '비어 있다·모두 꺼졌다' 는 다시 사실이라 이 시험은 그 문장을 막지 않는다(그 문장이 README 에 있어야 하는 판은 `test_docs_entrance` 가 지킨다)."""
        on = set(cs.SHIPPED_ON)
        stale = ((r"출하 표는 지금 \*\*비어 있다", bool(on)), (r"지금 출하 표는 비어", bool(on)), (r"출하 표도 비어 있다", bool(on)), (r"스위치 아홉이 모두 꺼진 채 나갑니다", bool(on)),
                 (r"스위치 열이 모두 꺼진 채 나갑니다", bool(on)), (r"켠 외부 쓰기는 하나도 없습니다", "EXTERNAL_WRITE" in on))
        for rel in self.DOCS:
            text = self.read(rel)
            for pattern, forbidden in stale:
                if forbidden:
                    self.assertIsNone(re.search(pattern, text), f"{rel}: 낡은 현재형 문장이 남아 있다 — {pattern}")

    def test_the_stage_table_of_the_open_section_marks_the_shipped_stage_and_its_names_uses_and_status_cells(self):
        """SECURITY.md '켜기 묶음' 절의 단계 표 — '지금' 칸의 표식(◀)이 한 행에만 있고, 그 행까지 누적한 켜는 상수 이름·열리는 용도·점검표 5·6번 칸이 소스의 켜진 상수·시험의 출하 모양 표와 정확히 같다."""
        text = self.read("docs/SECURITY.md")
        rows = ds.stage_rows(text)                                                            # 소제목은 앞머리('### 단계 표')로 찾는다
        self.assertEqual([row[0].split()[0] for row in rows], ["1.0.0", "O1", "O2", "O3"], "단계 표의 행은 1.0.0 과 세 단계다")
        marked = [index for index, row in enumerate(rows) if row[6] == "◀"]
        self.assertEqual(len(marked), 1, "지금 단계 표식은 한 행에만 있다")
        names, uses = set(), set()
        for row in rows[:marked[0] + 1]:
            names |= set(re.findall(r"`([A-Z_]+)`", row[1]))
            uses |= set(re.findall(r"`([a-z_]+)`", row[3]))
        self.assertEqual(names, set(cs.SHIPPED_ON), "표식 행까지 누적한 켜는 상수 이름이 소스의 켜진 상수와 다르다")
        self.assertEqual(uses, set(cs.OPEN_USES), "표식 행까지 누적한 열리는 용도가 시험의 출하 모양 표와 다르다")
        self.assertEqual(int(rows[marked[0]][2]), len(cs.SHIPPED_ON))
        self.assertEqual(rows[marked[0]][5], " · ".join(cs.RELEASE_ROWS[number].split("(")[0] for number in (5, 6)), "점검표 5·6번 칸이 시험의 출하 모양 표와 다르다")
        self.assertEqual(ds.stage_table_problems(text, set(cs.SHIPPED_ON)), [], "단계 표의 모든 행이 그 단계의 진짜 모양과 같다(표식 행만이 아니다)")


class DoctorOpenLinesTest(unittest.TestCase):
    """`doctor` 의 '외부 게시'·'인터넷 접속'·'Blogger' 세 줄이 켜진 판을 사실대로 말한다 — 변이 시험(M29)이 '개발·시험용 빌드입니다' 라는 거짓 문장을 외부 게시 줄에 되살려도 어느 시험도 빨개지지 않았던 틈을 메운다(Blogger 줄만 시험이 있었다)."""

    def lines(self, ctx):
        from chanceblog_desktop.service import doctor
        return {"외부 게시": doctor._check_external_write(), "인터넷 접속": doctor._check_net(), "Blogger": doctor._check_blogger(ctx)}

    def test_the_three_lines_tell_the_truth_in_the_closed_the_shipped_and_the_partial_worlds(self):
        names = set(cs.SHIPPED_ON)
        with tempfile.TemporaryDirectory() as tmp:
            ctx = ss.make_ctx(Path(tmp))
            with cs.closed_world():
                closed = self.lines(ctx)
            with cs.only_open(*cs.SHIPPED_ON):
                shipped = self.lines(ctx)
            with cs.only_open("EXTERNAL_WRITE"):
                partial = self.lines(ctx)
        for name, line in closed.items():
            self.assertEqual((line.status, line.code), ("ok", ""), name)
            self.assertNotIn("소스 상수로 켠", line.message, name)
        wanted = {"외부 게시": "EXTERNAL_WRITE" in names, "인터넷 접속": bool(names), "Blogger": bool(names & {"BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT"})}
        for name, line in shipped.items():
            with self.subTest(world="shipped", line=name):
                self.assertEqual(line.status, "warn" if wanted[name] else "ok")
                if wanted[name]:
                    self.assertIn("소스 상수로 켠 빌드", line.message)
                    self.assertTrue("누를 때만" in line.message or "확인한 뒤에만" in line.message, line.message)
                    self.assertNotIn("개발·시험용", line.message, "켜기 묶음(D-950)이 켠 빌드를 '개발·시험용' 이라고 거짓으로 말하지 않는다")
        self.assertEqual(partial["외부 게시"].status, "warn")
        self.assertIn("가지 올리기: 꺼져 있어요", partial["외부 게시"].message, "윗 스위치만 켜진 판은 아무것도 올라가지 않는다고 말한다")
        self.assertNotIn("개발·시험용", partial["외부 게시"].message)
        self.assertEqual(partial["Blogger"].status, "ok")

    def test_the_git_line_of_a_production_context_never_claims_the_external_write_is_off_when_it_is_on(self):
        """진짜 컨텍스트(`make_context`)의 git 실행기는 늘 거절형이라 `doctor` 의 git 줄은 건너뜀이다 — 그 이유 문장은 외부 쓰기가 꺼진 판에서만 '외부 게시가 꺼져 있습니다' 라고 말한다(출하 판에서 이 문장은 거짓이었다 — 진짜 프로세스 시험이 찾았다)."""
        from chanceblog_desktop.service import doctor
        from chanceblog_desktop.service.context import make_context
        names = set(cs.SHIPPED_ON)
        with tempfile.TemporaryDirectory() as tmp:
            worlds = {"closed": (), "shipped": cs.SHIPPED_ON, "partial": ("EXTERNAL_WRITE",)}
            lines = {}
            for world, opened in worlds.items():
                with cs.only_open(*opened):
                    lines[world] = doctor._check_git(make_context(data_dir=str(Path(tmp) / "data"), env={}))
        off_claim = {"closed": True, "shipped": "EXTERNAL_WRITE" not in names, "partial": False}
        for world, line in lines.items():
            self.assertEqual((line.status, line.code), ("skip", ""), world)
            self.assertEqual("외부 게시가 꺼져 있습니다" in line.message, off_claim[world], (world, line.message))
            self.assertNotIn("이 점검은 git 을 부르지 않아요", line.message, f"{world}: 같은 `doctor` 의 저장소 줄이 이 PC 의 git 으로 읽기 전용 명령을 부른다 — '이 점검은 git 을 부르지 않아요' 는 거짓이다(S1 W-4)")
        for world in ("shipped", "partial"):
            if off_claim[world] is False:
                self.assertIn("이 줄에서는 git 을 실행해 보지 않아요", lines[world].message, world)
                self.assertIn("연결한 저장소를 읽을 때", lines[world].message, f"{world}: git 은 저장소를 읽을 때도 쓰인다고 말한다")


def pkgcommon():
    return ps.pkgcommon


if __name__ == "__main__":
    unittest.main()
