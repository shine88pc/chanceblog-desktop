"""글 검토 진행 안내 — 알림 분류(`flow_rules.claim_key`)의 점검 시험(FLOW 갈래, 총괄 점검·검증자 반례 길). PySide6·서비스 없이 돈다.

`claim_key` 는 알림·안내 글이 표(`CLAIMS`)의 어느 '상태 문장' 인지 가린다. 잘못 가리면 두 가지로 해롭다.
  ① 참인 알림이 가려진다 — 실패·거절 알림이 표 문장의 앞부분과 같은 글로 시작하면(처음 규칙은 접두어 일치였다) 엉뚱한 열쇠로 분류되어, 그 문장이 거짓인 상태에서 사라진다. 사용자는 아무 말도 못 듣는다.
     (실제로 있었다: 병합 한도 실패 `pg_fail_merge_limit` 가 안내 `pg_limit_note` 의 첫머리 '병합을 기다리는 글이 이미 ' 로 시작해 그 안내로 읽혔다.)
  ② 거짓 알림이 참으로 통과한다 — 첫머리가 겹치는 다른 문장의 열쇠로 분류되어 그 열쇠가 참인 상태에서 보인다.
분류는 이제 **글 전체**가 표의 글과 같을 때만이다(끼우는 자리는 그 모양대로, 덧붙임은 `EXTENSIONS` 의 것만). 이 시험이 못박는 것:
  1) 앱의 모든 글(`T`) 가운데 표의 글이 아닌 것은 어느 문장으로도 분류되지 않는다(끼우는 자리를 채운 모습까지) — 새 글이 표의 글과 겹치면 빨개진다.
  2) 표의 글은 자기 글(또는 글이 같은 짝)로 분류되고, 표의 글끼리 서로를 삼키지 않는다. 글이 같은 짝은 판정이 모든 상태·월드에서 같다.
  3) 첫머리만 같은 글의 짝(옛 규칙이 헷갈렸을 것)은 이 시험에 적힌 것뿐이다 — 새 짝이 생기면 사람이 한 번 본 뒤에 적게 한다.
  4) 덧붙임은 `EXTENSIONS` 가 정한 글을 정한 순서로 한 칸 띄워 이을 때만 받는다.
  5) 컨트롤러가 알림으로 올릴 수 있는 모든 글(소스 훑기)의 분류가 손으로 적은 표와 같다 — 새 알림 글이 생기면 분류를 정할 때까지 빨갛다.
  6) 어댑터가 화면에 줄 수 있는 모든 글(실패·거절 포함)은 어떤 (가족, 상태, 월드)에서도 가려지지 않고, `guard` 는 실패(`error`) 알림을 상태와 상관없이 그대로 둔다.
"""
import ast
import itertools
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import status as st  # noqa: E402
from chanceblog_desktop.ui.core import flow_rules as fr  # noqa: E402
from chanceblog_desktop.ui.core import flow_view as fv  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

UI = ROOT / "src" / "chanceblog_desktop" / "ui"
CORE = UI / "core"
ALL_STATES = [(family, status) for family, flow in st.FLOWS.items() for status in flow]
WORLDS = [fv.World(*flags) for flags in itertools.product((True, False), repeat=3)]
SLOT = re.compile(r"\{([a-z_]+)\}")
SAMPLE_VALUE = {"n": "3", "url": "https://example.test/p"}


def fill(text, other="가나"):
    """자리표를 채운 모습 — `n` 은 숫자, `url` 은 주소, 나머지는 한글 낱말 둘."""
    return SLOT.sub(lambda found: SAMPLE_VALUE.get(found.group(1), other), text)


def guide(world):
    """`FlowGuide.guard` 만 시험하려고 월드를 고정한 안내(앱 없이)."""
    found = fv.FlowGuide(None)
    found.world = lambda: world
    return found


class ClassificationTest(unittest.TestCase):
    # 첫머리(끼우는 자리 앞까지, 6자 이상)가 표의 글과 같지만 글은 다른 짝 — (글 열쇠, 표 열쇠). 전체 일치로만 분류하므로 모두 분류되지 않는다.
    KNOWN_NEAR = {("pg_fail_merge_limit", "pg_limit_note"), ("flow_next_limit", "pg_limit_note"), ("post_done_revoked", "bg_revoke_done")}
    TWINS = [("bg_p_approved", "bg_approve_done"), ("bg_p_saved", "bg_saved_done")]       # 글이 같은 표 열쇠 짝 — 한쪽은 Blogger 카드의 고정 줄, 한쪽은 알림

    def test_no_text_outside_the_table_is_taken_for_a_table_sentence_even_with_its_slots_filled(self):
        taken = []
        for key, text in T.items():
            if key in fr.CLAIMS or not isinstance(text, str):
                continue
            for shown in {text, fill(text), fill(text, other="1"), fill(text, other="https://example.test/p")}:
                found = fr.claim_key(shown)
                if found is not None:
                    taken.append((key, found))
        self.assertEqual(taken, [], "표의 문장과 같거나 겹치는 새 글이에요 — 상태를 말하는 글이면 `CLAIMS` 에 넣고, 아니면 문구를 바꿔 주세요")

    def test_each_table_sentence_is_found_as_itself_or_as_its_identical_twin(self):
        for key in fr.CLAIMS:
            with self.subTest(key=key):
                found = fr.claim_key(fill(T[key]))
                self.assertIsNotNone(found)
                self.assertEqual(T[found], T[key], "다른 문장으로 분류됐다")
        groups = {}
        for key in fr.CLAIMS:
            groups.setdefault(T[key], []).append(key)
        self.assertEqual(sorted(tuple(keys) for keys in groups.values() if len(keys) > 1), sorted(self.TWINS), "글이 같은 표 열쇠 짝은 이것뿐이어야 해요(판정이 같아야 해서 `ClaimsTest` 가 따로 견줘요)")

    def test_no_table_sentence_swallows_another_table_sentence(self):
        swallowed = []
        for matcher, key in fr._matchers():
            for other in fr.CLAIMS:
                if T[other] == T[key]:
                    continue
                for shown in {fill(T[other]), fill(T[other], other="1")}:
                    if matcher.fullmatch(shown):
                        swallowed.append((key, other))
        self.assertEqual(swallowed, [])

    def test_texts_that_only_begin_like_a_table_sentence_are_the_known_ones_and_none_is_taken_for_it(self):
        heads = {key: T[key].split("{", 1)[0] for key in fr.CLAIMS}
        near = {(key, table_key) for key, text in T.items() if isinstance(text, str) for table_key, head in heads.items()
                if len(head) >= 6 and text.startswith(head) and text != T[table_key] and key != table_key}
        self.assertEqual(near, self.KNOWN_NEAR, "첫머리가 표의 글과 같은 새 글이에요 — 전체 일치로만 분류하니 해롭지 않지만 사람이 한 번 보고 `KNOWN_NEAR` 에 적어 주세요")
        for key, table_key in self.KNOWN_NEAR:
            found = fr.claim_key(fill(T[key]))
            if key in fr.CLAIMS:                                      # 표의 글 둘이 첫머리를 나눈다 — 각자 제 글로 분류되고 짧은 쪽으로 새지 않는다
                self.assertEqual(found, key)
                self.assertEqual(fr.claim_key(T[table_key]), table_key)
            else:
                self.assertIsNone(found, key)
        self.assertIn("pg_fail_merge_limit", {key for key, _ in near}, "처음 규칙이 가렸던 실제 실패 알림")

    def test_a_slot_takes_only_its_own_shape(self):
        self.assertEqual(fr.claim_key(fill(T["pg_limit_note"])), "pg_limit_note")
        self.assertIsNone(fr.claim_key(T["pg_limit_note"].replace("{n}", "여러")), "숫자 자리에 낱말이 들어간 글은 그 문장이 아니다")
        self.assertEqual(fr.claim_key(T["pg_published_line"].format(url="https://example.test/p")), "pg_published_line")
        self.assertIsNone(fr.claim_key("공개 주소: 아직 정해지지 않았어요"), "주소 자리에 공백이 든 글은 공개 주소 줄이 아니다")
        self.assertIsNone(fr.claim_key(T["pg_published_line"].format(url="https://example.test/p") + " 그리고 더"))

    def test_only_the_listed_extras_may_follow_a_table_sentence_in_the_listed_order(self):
        self.assertEqual(set(fr.EXTENSIONS), {"bg_saved_done"}, "덧붙임을 받는 표의 글은 하나뿐이다")
        saved = T["bg_saved_done"]
        extras = [T[key] for key in fr.EXTENSIONS["bg_saved_done"]]
        self.assertEqual(len(extras), 3)
        for key in fr.EXTENSIONS["bg_saved_done"]:
            self.assertNotIn(key, fr.CLAIMS, "덧붙는 글은 그 자체로 상태를 말하지 않는다")
        for size in range(len(extras) + 1):
            for chosen in itertools.combinations(extras, size):
                with self.subTest(extras=size):
                    self.assertEqual(T[fr.claim_key(" ".join((saved,) + chosen))], saved)
        self.assertIsNone(fr.claim_key(" ".join([saved, extras[1], extras[0]])), "컨트롤러가 이어 붙이는 순서가 아니다")
        self.assertIsNone(fr.claim_key(saved + " 참고할 일이 있어요."), "정해 둔 덧붙임이 아니다")
        self.assertIsNone(fr.claim_key(saved + extras[0]), "빈칸 하나로 이어야 한다")
        self.assertIsNone(fr.claim_key(saved + "  " + extras[0]))
        for key in fr.CLAIMS:
            if key not in fr.EXTENSIONS and T[key] != saved:
                self.assertIsNone(fr.claim_key(fill(T[key]) + " " + extras[0]), f"{key}: 덧붙임을 받지 않는 문장")

    def test_the_rewrite_changes_only_the_exact_merge_sentence_and_never_another_text(self):
        closed = fv.World(False, False, False)
        changed = [key for key, text in T.items() if isinstance(text, str) and fr.notice_text(text, closed) != text]
        self.assertEqual(changed, [key for key in T if T[key] == T["pg_merge_done"]], "닫힌 월드에서 바뀌는 글은 병합 확인 문장 하나뿐이다")
        self.assertEqual(fr.notice_text(T["pg_merge_done"] + " 덧붙임", closed), T["pg_merge_done"] + " 덧붙임")
        self.assertEqual(fr.notice_text("", closed), "")


class NoticeSourcesTest(unittest.TestCase):
    NOTICE_ATTRS = ("notice", "post_notice", "conn_notice")
    NOTICE_FILES = ("posts_view.py", "pages_view.py", "blogger_view.py", "nav_root.py")
    # 컨트롤러가 알림으로 올릴 수 있는 글 → 표 열쇠(상태를 말하는 글이라 지금 상태에서 거짓이면 가린다) 또는 None(상태를 말하지 않는 글 — 가리지 않는다). 새 글이 생기면 여기에 적어야 한다.
    INTENDED = {
        # 글 검토(Pages·네이버)
        "post_done_review": "post_done_review", "post_done_approved": "post_done_approved", "post_done_approved_open": "post_done_approved_open", "post_done_approved_similarity": "post_done_approved_similarity",
        "post_done_revoked": "post_done_revoked", "post_done_copied": "post_done_copied", "post_done_uncopied": "post_done_uncopied", "post_done_recorded": "post_done_recorded",
        "post_im_done": None, "post_untitled": None,                                     # 가져왔어요(제목 자리표) — 가져온 순간의 일이고 글 이름을 보인다
        "post_practice_done": None,                                                      # 연습용 글을 만들었어요(BRIDGE 갈래의 글, 제목 자리표) — 만든 순간의 일이고 글 이름을 보인다
        "post_edit_done": None, "post_edit_done_approved": None, "post_edit_done_review": None, "post_edit_done_same": None,    # 글 고치기 결과(POSTEDIT 갈래의 글) — 상태 문장을 새로 말하지 않는다
        "post_edit_unsaved_notice": None, "post_detail_gone": None, "post_fail_other": None,
        "navroot_review_away": None, "navroot_resume_changed": None,                    # 메뉴 이동·이어서 보기(NAV 갈래의 글)
        # Pages
        "pg_merge_done": "pg_merge_done", "pg_merge_not_yet": "pg_merge_not_yet", "pg_merge_published": "pg_merge_published", "pg_deploy_done": "pg_deploy_done", "pg_deploy_waiting": "pg_deploy_waiting",
        "pg_deploy_stopped": "pg_deploy_stopped", "pg_done_abandoned": "pg_done_abandoned", "pg_done_legacy": "pg_done_legacy",
        "pg_fail_other": None, "pg_access_ok": None, "pg_done_connected": None, "pg_done_disconnected": None, "pg_done_disconnected_env": None, "pg_done_disconnected_none": None,    # 연결 쪽 글은 설정 카드의 알림이다
        # Blogger
        "bg_review_done": "bg_review_done", "bg_approve_done": "bg_approve_done", "bg_revoke_done": "bg_revoke_done", "bg_revoke_still": "bg_revoke_still", "bg_saved_done": "bg_saved_done",
        "bg_saved_adopted": None, "bg_saved_unverified": None, "bg_saved_notes": None,   # 저장 알림 뒤에 덧붙는 문장 — 그 자체로는 상태를 말하지 않는다(`EXTENSIONS`)
        "bg_switch_on_done": None, "bg_switch_off_done": None,    # 앱 토글(D-1176) 켜고 끈 순간의 일 — 상태 문장을 새로 말하지 않는다
        "bg_fail_other": None, "bg_login_done": None, "bg_login_notes": None, "bg_login_cancel_sent": None, "bg_check_done": None, "bg_check_changed": None, "bg_disc_done": None, "bg_disc_done_local": None,
    }

    @classmethod
    def text_keys(cls, node):
        return {item.value for item in ast.walk(node) if isinstance(item, ast.Constant) and isinstance(item.value, str) and "_" in item.value and item.value in T}

    @classmethod
    def notice_keys(cls, path):
        """소스에서 `….notice = …`·`….post_notice = …`·`….conn_notice = …` 를 쓰는 함수 안의 글 열쇠 전부(그 대입이 부르는 같은 파일의 도우미 함수 안까지)."""
        tree = ast.parse(path.read_text(encoding="utf-8"))
        funcs = {item.name: item for item in ast.walk(tree) if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))}
        found = set()
        for func in funcs.values():
            notices = [node for node in ast.walk(func) if isinstance(node, ast.Assign) and any(isinstance(target, ast.Attribute) and target.attr in cls.NOTICE_ATTRS for target in node.targets)]
            if not notices:
                continue
            found |= cls.text_keys(func)
            for node in notices:
                for call in ast.walk(node.value):
                    if isinstance(call, ast.Call):
                        name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
                        if name in funcs and funcs[name] is not func:
                            found |= cls.text_keys(funcs[name])
        return found

    def test_every_text_a_controller_can_put_in_a_notice_is_classified_on_purpose(self):
        found = set()
        for name in self.NOTICE_FILES:
            keys = self.notice_keys(CORE / name)
            self.assertTrue(keys, f"{name}: 알림 글을 하나도 못 찾았다 — 훑는 방법이 깨졌다")
            found |= keys
        self.assertEqual(found - set(self.INTENDED), set(), "새 알림 글이에요 — `INTENDED` 에 상태 문장(표 열쇠)인지 아닌지 적어 주세요")
        self.assertEqual(set(self.INTENDED) - found, set(), "더는 알림에 쓰이지 않는 글이에요 — `INTENDED` 에서 빼 주세요")
        for key, expected in self.INTENDED.items():
            with self.subTest(key=key):
                got = fr.claim_key(fill(T[key]))
                if expected is None:
                    self.assertIsNone(got, "상태를 말하지 않는 알림 글이 표의 문장으로 분류됐다 — 어느 상태에선가 가려진다")
                else:
                    self.assertIn(expected, fr.CLAIMS)
                    self.assertIsNotNone(got, "상태를 말하는 알림 글인데 표가 모른다 — 낡아도 가려지지 않는다")
                    self.assertEqual(T[got], T[expected])

    def test_the_scan_sees_the_hand_written_cases_it_is_meant_to_catch(self):
        """훑기 자체의 시험 — 합쳐 만든 글(`bg_saved_done` 뒤 덧붙임)·사전으로 고르는 글·도우미 함수 안의 글이 모두 잡힌다."""
        blogger = self.notice_keys(CORE / "blogger_view.py")
        self.assertTrue({"bg_saved_done", "bg_saved_adopted", "bg_saved_unverified", "bg_saved_notes"} <= blogger)
        self.assertTrue({"bg_review_done", "bg_approve_done", "bg_revoke_done"} <= blogger, "사전의 값으로 고르는 글")
        self.assertTrue({"post_edit_done", "post_edit_done_approved", "post_edit_done_review", "post_edit_done_same"} <= self.notice_keys(CORE / "posts_view.py"), "도우미 함수(`_edit_done_text`) 안의 글")


class FailureSentencesAreNeverHiddenTest(unittest.TestCase):
    ADAPTERS = ("pages_adapter.py", "posts_adapter.py", "blogger_adapter.py")

    @classmethod
    def adapter_keys(cls):
        found = set()
        for name in cls.ADAPTERS:
            tree = ast.parse((UI / name).read_text(encoding="utf-8"))
            found |= {item.value for item in ast.walk(tree) if isinstance(item, ast.Constant) and isinstance(item.value, str) and "_" in item.value and item.value in T}
        return found

    def test_the_adapters_hand_the_screen_a_good_number_of_sentences_including_the_real_refusal(self):
        keys = self.adapter_keys()
        self.assertGreater(len(keys), 100)
        for key in ("pg_fail_merge_limit", "pg_fail_off", "pg_fail_state", "post_fail_stale", "post_fail_gate", "bg_fail_state", "bg_fail_off"):
            self.assertIn(key, keys, key)

    def test_no_sentence_an_adapter_can_give_is_ever_taken_for_a_state_sentence(self):
        for key in sorted(self.adapter_keys()):
            with self.subTest(key=key):
                self.assertNotIn(key, fr.CLAIMS)
                text = fill(T[key])
                self.assertIsNone(fr.claim_key(text))
                for family, status in ALL_STATES:
                    for world in WORLDS:
                        self.assertTrue(fr.claim_ok(text, family, status, world), (family, status, world))

    def test_the_guard_keeps_every_error_notice_in_every_state_and_world(self):
        for world in WORLDS:
            found = guide(world)
            for key in sorted(self.adapter_keys() | {"post_fail_other", "pg_fail_other", "bg_fail_other"}):
                notice = {"level": "error", "text": fill(T[key])}
                for family, status in ALL_STATES:
                    self.assertEqual(found.guard(notice, family, status), notice, (key, family, status, world))

    def test_even_a_state_sentence_is_kept_when_it_arrives_as_a_failure_but_not_as_a_plain_notice(self):
        """실패 수준으로 온 글은 상태 문장과 같은 글이어도 가리지 않는다(실패를 알리는 글은 상태를 말하는 글이 아니다) — 일반 수준은 낡으면 가린다."""
        world = fv.World(True, True, True)
        found = guide(world)
        text = T["pg_merge_not_yet"]
        for level in ("error",):
            self.assertEqual(found.guard({"level": level, "text": text}, fr.PAGES, st.PUBLISHED), {"level": level, "text": text})
        for level in ("ok", "warning", "info"):
            self.assertIsNone(found.guard({"level": level, "text": text}, fr.PAGES, st.PUBLISHED), level)
            self.assertEqual(found.guard({"level": level, "text": text}, fr.PAGES, st.MERGE_PENDING), {"level": level, "text": text})
        self.assertIsNone(found.guard(None, fr.PAGES, st.PUBLISHED))
        self.assertIsNone(found.guard({"level": "error", "text": ""}, fr.PAGES, st.PUBLISHED))


if __name__ == "__main__":
    unittest.main()
