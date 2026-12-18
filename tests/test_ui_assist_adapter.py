"""AI 글쓰기 길의 실제 공급자(`ui/assist_adapter.py`) 시험 — 진짜 `assist/`·`content/quality.py`·`service/` 와 임시 데이터 폴더·네이버 프로필·엔진 후보로 돈다(PySide6 없이 — CI 와 같은 조건).
네트워크·실제 시계·키 보관소는 쓰지 않는다. 모든 글은 지어낸 예시다.

지키는 것(AI-1c 지시서 §2-2·§2-4 와 필수 항목):
  1) **값 셋·모양** — 단추 열쇠 열여덟·상황 문장 여섯·상수는 `assist/` 쪽이 가진 것과 하나씩 같고, 가짜(`ui/core/assist_fake.py`)와 값 셋·호출 열 개·돌려주는 사전의 칸 이름이 같다(가짜로만 보던 화면이 진짜와 다른 모양을 받지 않게).
  2) **점검표 카드** — 열다섯 줄·줄마다 문장·다섯 방식·손잡이는 `repr` 에 글이 없다. 소제목 이름 수는 점검표가 센 소제목 수와 같다. 점검표를 부르는 호출은 아무것도 쓰지 않는다.
  3) **요청서** — `build_request` 하나로만 만들고 칸 값은 점검표가 잰 값·초안 결과·채널 프로필·사용자가 적은 칸에서만 온다. 글 문단 원문은 요청서에 없다. 앱이 채우는 이름 칸은 요청서의 글자표에 맞춰 넘긴다(분해형 한글·긴 줄표·따옴표) —
     글자표 시험이 모든 글자를 견준다. 보완 항목도 사용자 부탁도 없으면 요청서를 만들지 않고 이유 문장만 준다(둘의 문장은 다르다).
  4) **답 읽기** — 붙인 답은 NFC 로 접어 읽고, 읽은 제안마다 화면 쪽 닫힘 점검(링크·HTML·비밀·경로·번호·연락처)을 한 번 더 한다(전각 글자·`/home/…`·유니코드 공백 번호 포함). 긴 글은 나눠 모두 보고 못 읽으면 막는다.
  5) **쓰기는 설정 값 셋 한 파일뿐** — 프롬프트·체크·방식. 걸린 프롬프트는 저장하지 않는다. 서비스 오류는 코드만 남긴 `JobFailure` 이고 글·경로·키는 `repr`·예외에 없다. 접속은 0 이다(`Tripwire`).
"""
import copy
import dataclasses
import inspect
import json
import sys
import types
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import outgoing_support as og  # noqa: E402
from test_ui_drafts_service import NEVER, SAFE, Setup  # noqa: E402

from chanceblog_desktop.assist import messages as messages  # noqa: E402
from chanceblog_desktop.assist import provider as ap  # noqa: E402
from chanceblog_desktop.assist import request as req  # noqa: E402
from chanceblog_desktop.assist import session as session  # noqa: E402
from chanceblog_desktop.check import similarity as similarity  # noqa: E402
from chanceblog_desktop.content import quality as q  # noqa: E402
from chanceblog_desktop.content import quality_rules as rules  # noqa: E402
from chanceblog_desktop.content.profiles import NaverProfile  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.service import assist_prefs as prefs  # noqa: E402
from chanceblog_desktop.service import draft as service_draft  # noqa: E402
from chanceblog_desktop.ui import adapters as adapters  # noqa: E402
from chanceblog_desktop.ui import assist_adapter as aa  # noqa: E402
from chanceblog_desktop.ui import assist_plan as plan  # noqa: E402
from chanceblog_desktop.ui.core import assist_fake as af  # noqa: E402
from chanceblog_desktop.ui.core import assist_merge as am  # noqa: E402
from chanceblog_desktop.ui.core import jobs as jobs  # noqa: E402
from chanceblog_desktop.ui.core import quality_text as qt  # noqa: E402
from chanceblog_desktop.ui.core.text import T  # noqa: E402

BLANK = chr(10) * 2
KEY_SHAPED = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
NBSP_PHONE = "010" + chr(0xA0) + "1234" + chr(0x2009) + "5678"                       # 웹 표에서 복사한 번호처럼 줄바꿈 없는 공백·얇은 공백이 낀 휴대전화 번호
WIN_PATH = "C:" + chr(92) + "Users" + chr(92) + "hong" + chr(92) + "a.txt"
RESIDENT_SHAPED = "900101" + "-" + "1" + "234567"                                      # 주민등록번호 모양(생년월일 모양이 맞는 6+7자리 — 꾸며 낸 값, 통글자로 두지 않는다)
CARD_SHAPED = " ".join(("4111",) + ("1111",) * 3)                                      # 카드 번호 모양(검사 숫자가 맞는 16자리 — 결제 대행사가 공개한 시험용 번호 모양, 통글자로 두지 않는다)
CALLS = ("load_prefs", "save_prefs", "sync_ask", "assess", "prepare", "recheck", "read", "ask", "check_merged", "summarize")
NEVER_RAN = "시험이 쓰는 데이터 폴더 밖의 파일을 건드렸다"


def fullwidth(text):
    """ASCII 글자를 전각으로(글자 수가 같다) — 전각으로 쓴 경로·번호도 같은 점검에 걸려야 한다."""
    return "".join(chr(ord(char) + 0xFEE0) if "!" <= char <= "~" else char for char in text)


def plain_context(topic="여름 이불 고르는 법", keywords=("여름 이불",), sub=(), audience="", options=None, blog="naver_a"):
    """초안 결과를 흉내 낸 가벼운 값 — 어댑터는 `getattr` 로만 읽는다(`body`·`options`·`blog`·`post_type`)."""
    body = types.SimpleNamespace(topic=topic, core_keywords=keywords, keyword=keywords[0] if keywords else "", sub_keywords=sub, audience=audience)
    return types.SimpleNamespace(body=body, options=options if options is not None else {}, blog=blog, post_type="")


class Rig:
    """진짜 임시 데이터 폴더·네이버 프로필 둘·엔진 후보 둘과 그 초안 하나 — 어댑터가 읽는 화면 스냅샷(`{kind, blog, post_type, title, body, context}`)을 만든다."""

    def __init__(self, adder, *, assistant=None):
        self.setup = Setup(types.SimpleNamespace(addCleanup=adder), profiles=True, count=2)
        self.ctx = self.setup.ctx
        self.result = self.setup.make(self.setup.engines[0])
        self.title = self.result.body.selected_title
        self.full = self.result.body.body_text
        self.short = BLANK.join(self.full.split(BLANK)[:5])
        self.provider = self.provider_with(assistant)

    def provider_with(self, assistant=None):
        return aa.ServiceAssistProvider(context_factory=lambda data_dir=None: self.ctx, assistant=assistant)

    def snapshot(self, **more):
        base = {"host": "draft", "title": self.title, "body": self.short, "kind": "naver", "blog": self.result.blog, "post_type": self.result.post_type, "context": self.result}
        base.update(more)
        return base

    def assess(self, **more):
        return self.provider.assess({"snapshot": self.snapshot(**more)}, SAFE, NEVER)

    def prepare(self, mode="auto", *, ask="", report=None, blocked=(), provider=None, round_=1, **more):
        spec = {"snapshot": self.snapshot(**more), "mode": mode, "ask": ask, "round": round_, "report": report, "blocked": blocked}
        return (provider or self.provider).prepare(spec, SAFE, NEVER)

    def tree(self):
        return self.setup.world.tree()


RIG = None


def setUpModule():
    global RIG
    RIG = Rig(unittest.addModuleCleanup)


def plain_ask_prefs_ctx(test):
    """설정을 쓰는 시험용 — 초안 없이 임시 폴더·문맥만."""
    setup = Setup(test)
    return setup, aa.ServiceAssistProvider(context_factory=lambda data_dir=None: setup.ctx)


# ---- 1) 값 셋·모양 ---------------------------------------------------------------------------------------------------------------------
class ValueSetsTest(unittest.TestCase):
    def test_the_value_sets_are_plain_data_a_screen_can_copy(self):
        for name, table in (("ACTIONS", aa.ACTIONS), ("SENTENCES", aa.SENTENCES), ("CONSTANTS", aa.CONSTANTS)):
            with self.subTest(table=name):
                json.dumps(table)
                self.assertEqual(copy.deepcopy(table), table)
                self.assertIs(type(table), dict)

    def test_the_eighteen_button_keys_are_the_message_actions_one_to_one(self):
        self.assertEqual(len(aa.ACTIONS), 18)
        self.assertEqual(set(aa.ACTIONS.values()), set(messages.ACTIONS))
        self.assertEqual(len(set(aa.ACTIONS.values())), 18, "열쇠마다 이름이 다르다")
        self.assertEqual({aa.KEY_OF_NAME[name]: name for name in aa.ACTIONS.values()}, aa.ACTIONS)
        self.assertTrue(all(isinstance(key, str) and key.isascii() and key.islower() for key in aa.ACTIONS))

    def test_the_six_situation_sentences_are_the_message_table_texts(self):
        self.assertEqual(aa.SENTENCE_CODES, (messages.NO_CONNECTION, messages.NOTHING_TO_IMPROVE, messages.EMPTY_PASTE, messages.CANCELLED, messages.ROUNDS_EXHAUSTED, messages.SAVE_CONFIRM))
        self.assertEqual(sorted(aa.SENTENCES), sorted(aa.SENTENCE_CODES))
        for code in aa.SENTENCE_CODES:
            with self.subTest(code=code):
                found = messages.message(code)
                self.assertEqual(aa.SENTENCES[code], {"text": found.text, "actions": tuple(aa.KEY_OF_NAME[name] for name in found.actions)})
                self.assertNotEqual(found.text, "")

    def test_the_constants_come_from_the_modules_that_own_them(self):
        self.assertEqual(aa.CONSTANTS, {"ask_limit": req.MAX_ASK_CHARS, "max_rounds": session.MAX_ROUNDS, "label_first": session.LABEL_FIRST, "label_extra": session.LABEL_EXTRA,
                                        "modes": tuple((mode, qt.mode_label(mode)) for mode in q.MODES)})
        self.assertEqual(aa.CONSTANTS["ask_limit"], prefs.MAX_ASK_CHARS, "저장 쪽 프롬프트 상한과 같다")
        self.assertEqual(tuple(mode for mode, _label in aa.CONSTANTS["modes"]), prefs.MODES)

    def test_the_fake_has_the_same_value_sets_as_the_real_provider(self):
        self.assertEqual(dict(af.FakeAssistProvider.constants), aa.CONSTANTS)
        self.assertEqual(dict(af.FakeAssistProvider.actions), aa.ACTIONS)
        self.assertEqual(dict(af.FakeAssistProvider.sentences), aa.SENTENCES)
        self.assertEqual(af.VERDICT_LABELS, dict(rules.VERDICT_LABELS), "가짜가 보이는 판정 이름은 진짜와 같다")
        self.assertEqual((af.ASK_LIMIT, af.MAX_ROUNDS, af.LABEL_FIRST, af.LABEL_EXTRA), (req.MAX_ASK_CHARS, session.MAX_ROUNDS, session.LABEL_FIRST, session.LABEL_EXTRA))

    def test_the_fake_and_the_real_provider_have_the_same_ten_calls(self):
        for cls in (aa.ServiceAssistProvider, af.FakeAssistProvider):
            public = {name for name in dir(cls) if not name.startswith("_") and callable(getattr(cls, name))}
            extra = public - set(CALLS)
            if cls is af.FakeAssistProvider:
                extra -= {"names", "count", "last"}                                   # 가짜의 시험 도구
            self.assertEqual(extra, set(), f"{cls.__name__} 에 열 개 밖의 공개 호출이 있다")
        for name in CALLS:
            with self.subTest(call=name):
                real, fake = inspect.signature(getattr(aa.ServiceAssistProvider, name)), inspect.signature(getattr(af.FakeAssistProvider, name))
                self.assertEqual(list(real.parameters), list(fake.parameters))
                self.assertEqual(list(real.parameters)[-2:], ["progress", "cancelled"], "작업 스레드 호출은 늘 (…, progress, cancelled)")

    def test_the_shipped_provider_is_the_null_assistant_and_the_direct_button_is_absent(self):
        setup = Setup(self)
        home = adapters.ServiceHomeProvider(context_factory=lambda data_dir=None: setup.ctx)
        shipped = home.assist_provider()
        self.assertIs(type(shipped), aa.ServiceAssistProvider)
        self.assertIs(shipped.available, False, "이 판에 들어가는 공급자는 NullAssistant 뿐이라 복사 길이다")
        self.assertIs(type(shipped._assistant), ap.NullAssistant)
        self.assertEqual(shipped.load_prefs(SAFE, NEVER), {"on": False, "mode": "auto", "ask": "", "tone_profile": "", "tone_profiles": [], "tone_profiles_broken": 0}, "집 공급자가 건넨 문맥을 그대로 쓴다")
        self.assertEqual(repr(shipped), "ServiceAssistProvider(available=False)")
        self.assertIs(aa.ServiceAssistProvider(assistant=ap.FakeAssistant()).available, True, "직접 길은 `available` 이 참인 공급자가 있을 때만 열린다")

    def test_the_real_home_provider_pairs_the_real_adapter_into_the_app_state_and_only_a_fake_home_gets_the_fake(self):
        """운영 짝에 가짜 0 — 진짜 홈 공급자의 앱 상태는 진짜 어댑터를 쓰고(가짜가 보이지 않는다), 가짜는 홈 공급자가 가짜일 때·주입했을 때만이다."""
        from chanceblog_desktop.ui.core.app_state import AppState
        home = adapters.ServiceHomeProvider(context_factory=lambda data_dir=None: RIG.ctx)
        state = AppState(provider=home)
        self.assertIs(type(state.assist_provider), aa.ServiceAssistProvider)
        self.assertIs(state.assist.provider, state.assist_provider)
        self.assertIs(type(AppState().assist_provider), af.FakeAssistProvider)
        injected = af.FakeAssistProvider()
        self.assertIs(AppState(provider=home, assist=injected).assist_provider, injected)

    def test_the_dictionaries_the_calls_return_have_the_fake_s_shape(self):
        rig, fake = RIG, af.FakeAssistProvider(available=True)
        card = rig.assess()
        fake_card = fake.assess({"snapshot": {"body": ""}}, SAFE, NEVER)
        self.assertEqual(set(card), set(fake_card))
        self.assertEqual(set(card["counts"]), set(fake_card["counts"]))
        self.assertEqual({tuple(sorted(row)) for row in card["rows"]}, {tuple(sorted(row)) for row in fake_card["rows"]})
        self.assertEqual({tuple(sorted(mode)) for mode in card["modes"]}, {tuple(sorted(mode)) for mode in fake_card["modes"]})
        made = rig.prepare("length", report=card["report"])
        fake_made = fake.prepare({"snapshot": {"body": ""}, "mode": "length", "round": 1, "report": object()}, SAFE, NEVER)
        self.assertEqual(set(made), set(fake_made), "같은 글의 점검표를 건네면 카드를 새로 싣지 않는다")
        self.assertEqual(set(made["preview"]), set(fake_made["preview"]))
        answer = ap.FakeAssistant("ok").ask(made["request"].request).text
        read = rig.provider.read({"request": made["request"], "text": answer}, SAFE, NEVER)
        fake_read = fake.read({"request": fake_made["request"], "text": "답"}, SAFE, NEVER)
        self.assertEqual(set(read), set(fake_read))
        self.assertEqual(set(read["reading"]), set(fake_read["reading"]))
        self.assertEqual(set(read["reading"]["items"][0]), set(fake_read["reading"]["items"][0]))
        self.assertEqual(set(rig.provider.sync_ask("예시", SAFE, NEVER)), set(fake.sync_ask("예시", SAFE, NEVER)))
        blocked = rig.provider.sync_ask("가" * 301, SAFE, NEVER)["problem"]
        self.assertEqual(set(blocked), set(fake.sync_ask("가" * 301, SAFE, NEVER)["problem"]))
        self.assertEqual(set(rig.provider.load_prefs(SAFE, NEVER)), set(fake.load_prefs(SAFE, NEVER)))
        self.assertEqual(rig.provider.recheck({"request": made["request"]}, SAFE, NEVER).keys(), fake.recheck({"request": fake_made["request"]}, SAFE, NEVER).keys())
        self.assertEqual(rig.provider.check_merged({"snapshot": rig.snapshot()}, SAFE, NEVER), fake.check_merged({}, SAFE, NEVER))
        summary = rig.provider.summarize({"snapshot": rig.snapshot(), "before": (rig.title, rig.short), "after": (rig.title, rig.full)}, SAFE, NEVER)
        fake_summary = fake.summarize({}, SAFE, NEVER)
        self.assertEqual(set(summary), set(fake_summary))
        self.assertEqual(set(summary["lines"][0]), set(fake_summary["lines"][0]))

    def test_the_card_sentences_are_the_quality_text_sentences_and_the_fake_row_has_the_same_cells(self):
        row_cells = {tuple(sorted(row)) for row in RIG.assess()["rows"]}
        fake_cells = {tuple(sorted(row)) for row in af.FakeAssistProvider().assess({"snapshot": {"body": ""}}, SAFE, NEVER)["rows"]}
        self.assertEqual(row_cells, fake_cells)
        self.assertEqual(len(next(iter(row_cells))), 13)


# ---- 2) 점검표 카드 --------------------------------------------------------------------------------------------------------------------
class AssessTest(unittest.TestCase):
    def test_the_card_has_fifteen_rows_five_modes_and_a_handle_without_the_text(self):
        card = RIG.assess()
        self.assertEqual(sorted(card), ["counts", "modes", "notes", "report", "rows"])
        self.assertEqual([row["number"] for row in card["rows"]], list(q.METRICS))
        self.assertEqual(sum(card["counts"].values()), 15)
        self.assertEqual([mode["key"] for mode in card["modes"]], list(q.MODES))
        handle = card["report"]
        self.assertIs(type(handle), aa.ReportHandle)
        self.assertEqual(handle.kind, q.KIND_NAVER)
        self.assertEqual(repr(handle), f"ReportHandle(kind=naver, chars={len(RIG.short)})")
        self.assertNotIn(RIG.short[:12], repr(handle))
        json.dumps({key: value for key, value in card.items() if key != "report"})

    def test_every_row_has_a_sentence_and_an_unmeasured_row_says_why_in_the_quality_text_words(self):
        card = RIG.assess()
        report = card["report"].report
        for row in card["rows"]:
            with self.subTest(metric=row["number"]):
                self.assertTrue(row["line"] and row["name"] and row["state_label"], "배지만 붙은 줄이 있다")
                result = report.result(row["number"])
                if result.state == q.STATE_UNKNOWN:
                    self.assertEqual(row["line"], qt.unknown_reason_text(result.reason))
        unmeasured = {row["number"] for row in card["rows"] if row["state"] == q.STATE_UNKNOWN}
        self.assertTrue({q.SIMILAR, q.VOICE, q.SEASON} <= unmeasured, "비슷함·말투·시기는 이 화면까지 재료를 건네 주는 길이 없다 — '재지 못함' 으로 남는다")
        self.assertEqual(report.result(q.SIMILAR).reason, q.REASON_NO_OTHER_POSTS)
        self.assertEqual(report.result(q.VOICE).reason, q.REASON_NO_OWN_STYLES)
        self.assertEqual(report.result(q.SEASON).reason, q.REASON_NO_SEASON_INFO)

    def test_the_similar_row_shows_the_too_long_sentence_as_is_when_the_card_is_built_from_a_long_body(self):
        """문단 101개 글(점검표가 견주는 상한 100개 — AI-1a WIP8)은 9번 줄이 '재지 못함(TOO_LONG)' 문장 그대로다. 견줄 다른 글이 있어야 이 이유가 나온다(없으면 `NO_OTHER_POSTS` 가 먼저다)."""
        body = BLANK.join(f"{number} 번째 문단입니다. 이 문단은 시험을 위해 짧게 쓴 글이에요." for number in range(1, 102))
        others = (similarity.Comparable("다른 글", "다른 글의 본문입니다. 전혀 다른 이야기를 해요."),)
        report = q.assess(RIG.title, body, kind=q.KIND_NAVER, materials=q.Materials(other_posts=others))
        row = {row["number"]: row for row in plan.card_of(report)["rows"]}[q.SIMILAR]
        self.assertEqual((row["state"], row["line"]), (q.STATE_UNKNOWN, qt.unknown_reason_text(q.REASON_TOO_LONG)))
        self.assertNotEqual(qt.unknown_reason_text(q.REASON_TOO_LONG), qt.unknown_reason_text(q.REASON_NO_OTHER_POSTS))
        without = {row["number"]: row for row in RIG.assess(body=body)["rows"]}[q.SIMILAR]
        self.assertEqual(without["line"], qt.unknown_reason_text(q.REASON_NO_OTHER_POSTS), "이 화면은 견줄 다른 글을 건네지 않으므로 같은 긴 글도 `견줄 다른 글이 없다` 가 먼저 나온다(알려진 한계 — 지시서 §6)")

    def test_the_heading_names_the_request_gets_are_as_many_as_the_report_counted(self):
        bodies = {
            "markdown": "## 가나다 소제목\n\n문단 하나입니다.\n\n## 라마바 소제목\n\n문단 둘입니다.\n\n## 사아자 소제목\n\n문단 셋입니다.",
            "plain_lines": "가나다 소제목\n\n긴 문단입니다. 문장이 끝나요.\n\n라마바 소제목\n\n또 다른 문단입니다. 이것도 끝나요.",
            "none": "문단 하나입니다.\n\n문단 둘입니다.",
            "many": BLANK.join(f"## 소제목 {name}{BLANK}문단입니다." for name in "가나다라마바사아자차카타파"),
        }
        for name, body in bodies.items():
            with self.subTest(body=name):
                handle = RIG.assess(body=body)["report"]
                counted = handle.report.result(q.STRUCTURE).measure("headings")
                self.assertEqual(len(handle.headings), counted)
                self.assertEqual(handle.headings, aa._fit_all(am.headings_of(body, q.KIND_NAVER, handle.title_limit)))

    def test_the_materials_the_card_reads_come_from_the_text_the_draft_and_the_options(self):
        """점검표 재료의 출처(`MATERIAL_SOURCES`) — 글 속 이 PC 경로·'반드시 넣을 문장'·초안의 핵심 키워드가 그 지표 줄에 실제로 닿는다."""
        privacy_row = lambda card: {row["number"]: row for row in card["rows"]}[q.PRIVACY]            # noqa: E731
        facts_row = lambda card: {row["number"]: row for row in card["rows"]}[q.USER_FACTS]           # noqa: E731
        self.assertEqual(privacy_row(RIG.assess())["state"], q.STATE_OK)
        with_path = RIG.assess(body=RIG.short + BLANK + "파일은 " + str(RIG.ctx.workspace.root) + " 에 있어요")
        self.assertEqual(privacy_row(with_path)["state"], q.STATE_LACKING, "이 PC 의 폴더 경로가 글에 들어갔다")
        options = {"must_include": "꼭 넣을 문장 하나"}
        self.assertEqual(facts_row(RIG.assess(context=plain_context(options=options), body="## 소제목\n\n일반적인 문단이에요."))["state"], q.STATE_LACKING)
        self.assertEqual(facts_row(RIG.assess(context=plain_context(options=options), body="## 소제목\n\n일반적인 문단이에요. 꼭 넣을 문장 하나 그리고 이어서 말해요."))["state"], q.STATE_OK)
        intro_with = "특이한키워드 를 먼저 이야기해 볼게요. 이 글에서는 여름철에 알아 두면 좋은 점을 차분하게 정리해서 하나씩 설명드리려고 해요. 끝까지 읽어 주세요."
        intro_without = "여름철 이야기를 먼저 해 볼게요. 이 글에서는 여름철에 알아 두면 좋은 점을 차분하게 정리해서 하나씩 설명드리려고 해요. 끝까지 읽어 주세요."
        for intro, missing in ((intro_with, False), (intro_without, True)):
            with self.subTest(keyword_missing=missing):
                card = RIG.assess(context=plain_context(keywords=("특이한키워드",)), body=intro + BLANK + "## 소제목" + BLANK + "일반적인 문단이에요.")
                self.assertIs(q.SIG_KEYWORD_MISSING in card["report"].report.result(q.INTRO).signals, missing)

    def test_the_card_changes_nothing_on_disk(self):
        before = RIG.tree()
        for kind in (q.KIND_NAVER, q.KIND_PAGES, q.KIND_BLOGGER):
            RIG.assess(kind=kind)
        self.assertEqual(RIG.tree(), before)

    def test_pages_and_blogger_posts_are_measured_without_a_channel_profile(self):
        for kind in (q.KIND_PAGES, q.KIND_BLOGGER):
            with self.subTest(kind=kind):
                card = RIG.assess(kind=kind, context=plain_context(), body="## 소제목 하나\n\n짧은 문단이에요.\n\n## 소제목 둘\n\n또 다른 문단이에요.")
                self.assertEqual(card["report"].kind, kind)
                self.assertIsNone(card["report"].profile)
                self.assertIsNone(card["report"].title_limit)
                self.assertEqual(sum(card["counts"].values()), 15)
                by_mode = {mode["key"]: mode for mode in card["modes"]}
                self.assertFalse(by_mode["length"]["enabled"], "Pages·Blogger 글은 분량 기준을 건네 주는 길이 없다(글 고치기 갈래의 몫)")
                self.assertNotEqual(by_mode["length"]["reason"], "")

    def test_an_unknown_kind_is_a_value_error_with_a_fixed_sentence_and_no_text(self):
        with self.assertRaises(ValueError) as caught:
            RIG.assess(kind="secret-" + KEY_SHAPED)
        self.assertEqual(str(caught.exception), "글 종류가 올바르지 않다")
        self.assertNotIn(KEY_SHAPED, str(caught.exception))

    def test_odd_context_shapes_are_read_as_empty_not_as_a_crash(self):
        odd = [None, types.SimpleNamespace(), types.SimpleNamespace(body=None, options="x"), types.SimpleNamespace(body=types.SimpleNamespace(topic=3, core_keywords="가나", sub_keywords=5, audience=None), options={1: "a", "b": 2}),
               plain_context(keywords=(None, 7, "", "  ", "여름 이불", "여름 이불")), plain_context(options={"experience": None, "must_include": ["가"], "opinion": "의견 하나"})]
        for index, context in enumerate(odd):
            with self.subTest(index=index):
                card = RIG.assess(context=context)
                self.assertEqual(sum(card["counts"].values()), 15)

    def test_a_cancel_after_measuring_raises_the_job_cancelled_signal(self):
        with self.assertRaises(jobs.JobCancelled):
            RIG.provider.assess({"snapshot": RIG.snapshot()}, SAFE, lambda: True)

    def test_the_report_handle_is_reused_only_for_the_same_text_profile_kind_and_materials(self):
        handle = RIG.assess()["report"]
        args = (handle.title, handle.body, handle.profile, handle.kind, handle.materials)
        self.assertTrue(handle.same(*args))
        for index, changed in enumerate((handle.title + "!", handle.body + "!", None, q.KIND_PAGES, q.Materials())):
            with self.subTest(changed=index):
                self.assertFalse(handle.same(*(args[:index] + (changed,) + args[index + 1:])))


# ---- 3) 요청서 ------------------------------------------------------------------------------------------------------------------------
class PrepareTest(unittest.TestCase):
    def test_auto_builds_a_request_from_the_formed_items_and_returns_the_card_only_when_it_measured(self):
        out = RIG.prepare("auto")
        self.assertEqual(sorted(out), ["card", "preview", "request"])
        handle = out["request"]
        self.assertIs(type(handle), aa.RequestHandle)
        expected = plan.plan_for(out["card"]["report"].report, "auto", headings=out["card"]["report"].headings)
        self.assertEqual([spec.kind for spec in handle.request.items], [item.kind for item in expected.items])
        self.assertEqual((handle.round, handle.mode, handle.kind), (1, "auto", q.KIND_NAVER))
        self.assertEqual(set(out["preview"]), {"included", "excluded", "text"})
        self.assertEqual(out["preview"]["text"], handle.text)
        self.assertEqual(handle.text, handle.request.text)
        reused = RIG.prepare("auto", report=out["card"]["report"])
        self.assertEqual(sorted(reused), ["preview", "request"], "같은 글의 점검표를 건네면 다시 재지 않고 카드도 싣지 않는다")
        self.assertEqual(reused["preview"]["text"], out["preview"]["text"])

    LEAK_LINES = (("email", "문의 hong@example.com"), ("email_only", "hong@example.com"), ("windows_path", WIN_PATH), ("posix_path", "/home/hong/docs"), ("key_pair", "api_key=CANARY_Zq7Lm2Xr9Pt4Vb8Nk3Ws6"),
                  ("phone_dots", "010.1234.5678"), ("phone_plus", "+82 10 1234 5678"), ("resident_number", "9001011234567"))
    HARMLESS_LINES = (("price", "가격은 12,000원"), ("plain_short", "오늘은 맛있었다"), ("symbols_only", "장단점 @ 비교 = 정리"),
                     ("invisible_inside", "오늘은" + chr(0x200B) + " 맛있었다"))          # 보이지 않는 글자는 `_fit` 이 지우므로 점검 목록에 넣지 않는다 — 점검이 거르는 종류를 넓히면 이 줄이 거절된다(독립 검증 Q 의 N14)
    SETTINGS_FOLDER = "D:" + chr(92) + "blogrepo" + chr(92) + "data"                       # 설정에 적힌 이 PC 의 폴더 — 글자 모양(`C:\Users\…`)만으로는 못 알아보고 `local_paths` 로만 안다

    def _leaky_line_stops_the_request(self, line, **more):
        out = RIG.prepare("auto", **more)
        self.assertNotIn("request", out)
        self.assertNotIn("preview", out)
        self.assertEqual(out["refusal"]["code"], messages.PRECHECK_BLOCKED)
        self.assertNotIn(line, repr(out["refusal"]), "거절 문장에는 값이 없다")

    def test_a_short_line_taken_for_a_subtitle_is_checked_before_it_is_fitted_and_a_private_shape_stops_the_request(self):
        """독립 검증 S 의 F-S1 — 네이버 평문 글의 짧은 줄은 소제목으로 어림되어 요청서에 실린다. 예전에는 이름을 `_fit`(`@`·`\\`·`=`·`_` 를 공백으로 바꾼다)으로 맞춘 **뒤** 에야 개인정보 점검을 받아 이메일·PC 경로·키 모양이 점검을 빠져나가
        요청서(소제목 이름이 두 곳에 실린다)에 들어갔다. 지금은 `_fit` 앞의 원본 이름을 먼저 본다 → 걸리면 요청서를 만들지 않는다(전화·주민번호처럼 `_fit` 뒤에도 걸리던 것과 같은 거절). 표의 값은 S 의 증거(`s_materials2.out.txt`) 그대로다.
        글 안의 줄이 정말 소제목으로 어림되는지(앞조건)·해롭지 않은 줄은 그대로 요청서가 만들어지는지도 함께 못박는다."""
        for name, line in self.LEAK_LINES:
            with self.subTest(line=name):
                body = RIG.short + BLANK + line
                self.assertIn(line, am.headings_of(body, "naver", 60), "시험의 앞조건 — 이 줄은 소제목으로 어림되는 줄이다")
                self._leaky_line_stops_the_request(line, body=body)
        for name, line in self.HARMLESS_LINES:
            with self.subTest(harmless=name):
                body = RIG.short + BLANK + line
                self.assertIn(line, am.headings_of(body, "naver", 60), "시험의 앞조건")
                out = RIG.prepare("auto", body=body)
                self.assertIn("request", out, "해롭지 않은 줄은 요청서를 막지 않는다")
                self.assertIn(aa._fit(line), out["preview"]["text"])
                self.assertNotIn(chr(0x200B), out["preview"]["text"], "보이지 않는 글자는 요청서에 들어가지 않는다(`_fit` 이 지운다)")

    def test_a_folder_from_the_settings_in_a_subtitle_line_stops_the_request_too(self):
        """F-S1 — 설정에 적힌 폴더(글자 모양으로는 못 알아본다)가 소제목으로 어림된 줄에 있어도 `_fit` 앞의 원본에서 `local_paths` 로 걸린다."""
        body = RIG.short + BLANK + self.SETTINGS_FOLDER
        self.assertIn(self.SETTINGS_FOLDER, am.headings_of(body, "naver", 60), "시험의 앞조건")
        with mock.patch.object(RIG.ctx, "local_paths", return_value=(self.SETTINGS_FOLDER,)):
            self._leaky_line_stops_the_request(self.SETTINGS_FOLDER, body=body)

    def test_the_same_check_stands_before_the_fitting_of_markdown_subtitles_and_of_the_other_name_fields(self):
        """F-S1 — 마크다운 글(Pages·Blogger)의 `## ` 소제목 줄과, `_fit` 으로 맞추는 다른 이름 칸(주제·핵심 키워드·보조 키워드·대상 독자)도 같은 점검을 `_fit` 앞의 원본에 받는다."""
        for kind in ("pages", "blogger"):
            for name, line in self.LEAK_LINES[:5]:
                with self.subTest(kind=kind, heading=name):
                    body = "# 제목" + BLANK + RIG.short + BLANK + "## " + line + BLANK + "한 문단입니다."
                    self.assertIn(line, am.headings_of(body, kind, None), "시험의 앞조건")
                    self._leaky_line_stops_the_request(line, kind=kind, body=body, ask="친절하게 써 주세요")
            with self.subTest(kind=kind, heading="harmless"):
                body = "# 제목" + BLANK + RIG.short + BLANK + "## 가격은 12,000원" + BLANK + "한 문단입니다."
                self.assertIn("request", RIG.prepare("auto", kind=kind, body=body, ask="친절하게 써 주세요"))
        email = "문의 hong@example.com"
        fields = {"topic": {"topic": email}, "keyword": {"keywords": (email,)}, "sub_keyword": {"sub": (email,)}, "audience": {"audience": email}}
        for name, given in fields.items():
            with self.subTest(field=name):
                self._leaky_line_stops_the_request(email, context=plain_context(**given))
        self.assertIn("request", RIG.prepare("auto", context=plain_context()), "해롭지 않은 값이면 그대로 만들어진다")

    NAME_LEAKS = (("email", "문의 hong@example.com"), ("windows_path", WIN_PATH), ("posix_path", "/home/hong"), ("key_pair", "api_key=CANARY_Zq7Lm2Xr9Pt4Vb8Nk3Ws6"), ("phone", "010.1234.5678"), ("settings_folder", SETTINGS_FOLDER),
                  ("resident_number", RESIDENT_SHAPED), ("card_number", CARD_SHAPED))              # 개인번호 종류(`KIND_PERSONAL_NUMBER`)는 이 둘만 본다 — 빼면 점검 목록의 그 종류가 지워져도 시험이 모두 초록이었다(독립 검증 S 의 G7)
    NAME_FIELDS = (                                    # (칸, 거절 문장이 부르는 이름, 값 하나로 `prepare` 인자를 만드는 함수) — 요청서 이름 칸 아홉 전부(소제목은 글 종류 셋 — 네이버 평문의 짧은 줄·Pages·Blogger 의 `## ` 줄)
        ("subtitle_naver", "소제목", lambda value: {"body": RIG.short + BLANK + value}),
        ("subtitle_pages", "소제목", lambda value: {"kind": "pages", "body": "# 제목" + BLANK + RIG.short + BLANK + "## " + value + BLANK + "한 문단입니다."}),
        ("subtitle_blogger", "소제목", lambda value: {"kind": "blogger", "body": "# 제목" + BLANK + RIG.short + BLANK + "## " + value + BLANK + "한 문단입니다."}),
        ("topic", "주제", lambda value: {"context": plain_context(topic=value)}),
        ("keyword", "핵심 키워드", lambda value: {"context": plain_context(keywords=(value,))}),
        ("sub_keyword", "보조 키워드", lambda value: {"context": plain_context(sub=(value,))}),
        ("audience", "대상 독자", lambda value: {"context": plain_context(audience=value)}),
        ("post_type", "글 종류", lambda value: {"post_type": value}),
        ("tone", "말투", None),                          # 채널 프로필의 말투 — 프로필을 읽는 곳(`service.draft.load_profile`)이 말투만 바꾼 프로필을 주게 한다
        ("audience_profile", "대상 독자", None),         # 글 정보의 대상 독자가 비었을 때 쓰는 채널 프로필의 대상 독자(`inputs.audience or profile.audience`) — 같은 칸의 다른 갈래다(독립 검증 Q 의 N11)
    )
    PROFILE_FIELDS = {"tone": ("tone", False), "audience_profile": ("audience", True)}    # 프로필이 주는 칸 → (프로필의 낱말, 글 정보의 대상 독자를 비울지 — 비어야 프로필 쪽이 쓰인다)

    def _prepare_with_name(self, field, value, make):
        more = {"ask": "친절하게 써 주세요"}              # 마크다운 글(Pages·Blogger)은 보완 항목이 없어도 사용자 부탁이 있으면 요청서 길로 들어간다 — 모든 칸을 같은 조건으로
        if field not in self.PROFILE_FIELDS:
            return RIG.prepare("auto", **dict(make(value), **more))
        real = service_draft.load_profile
        attribute, empty_audience = self.PROFILE_FIELDS[field]
        if empty_audience:
            more = dict(more, context=plain_context(audience=""))

        def with_value(ctx, blog):
            found = real(ctx, blog)
            return (dataclasses.replace(found[0], **{attribute: value}),) + tuple(found[1:])
        with mock.patch.object(service_draft, "load_profile", with_value):
            return RIG.prepare("auto", **more)

    def test_every_one_of_the_nine_name_fields_stops_the_request_on_each_private_shape_without_naming_the_value(self):
        """독립 검증 S 의 G4(변이 M3 — 말투·글 종류 칸의 점검을 빼도 시험이 모두 초록이었다) — `prepare` 가 `_fit` 앞의 원본을 점검하는 이름 칸 아홉 전부를 칸마다 한 줄씩 못박는다: 이메일·`C:\\Users\\…` 경로·`/home/…` 경로·키 짝·전화번호·이 PC 설정 폴더 여섯 모양이
        칸마다 요청서를 만들지 않고(`build_request` 를 부르지 않는다) 거절 문장에는 값이 없다(영문·숫자·기호 한 글자도 들어갈 틈이 없다). 값을 해롭지 않은 것으로 바꾸면 같은 칸 그대로 요청서가 만들어진다(앞조건 — 칸을 만드는 법이 맞다)."""
        with mock.patch.object(RIG.ctx, "local_paths", return_value=(self.SETTINGS_FOLDER,)):
            for field, label, make in self.NAME_FIELDS:
                with self.subTest(field=field, value="harmless"):
                    self.assertIn("request", self._prepare_with_name(field, "여름 이불 후기", make), "시험의 앞조건 — 해롭지 않은 값이면 요청서가 만들어진다")
                for shape, value in self.NAME_LEAKS:
                    with self.subTest(field=field, shape=shape):
                        with mock.patch.object(aa._req, "build_request", wraps=aa._req.build_request) as built:
                            out = self._prepare_with_name(field, value, make)
                        built.assert_not_called()
                        self.assertNotIn("request", out)
                        self.assertNotIn("preview", out)
                        refusal = out["refusal"]
                        self.assertEqual((refusal["code"], refusal["where"]), (messages.PRECHECK_BLOCKED, None))
                        self.assertEqual(refusal["text"], T["assist_name_blocked"].format(names=label))
                        self.assertRegex(refusal["text"], r"^[가-힣 ·,.]+$", "문장은 한글·공백·구두점뿐이다")
                        self.assertNotIn(value, json.dumps(refusal, ensure_ascii=False))

    def test_a_name_field_refusal_names_the_fields_and_claims_no_position_while_the_prompt_refusal_keeps_its_position(self):
        """독립 검증 S 의 G3 — 이름 칸 거절은 프롬프트 안의 자리가 없어 `where` 가 None 이고 보드는 `위치로 이동` 을 숨기는데 문장표(AI-1b, `assist/messages.py`)의 문장은 '종류와 위치만 알려 드려요' 라고 했다.
        어댑터가 화면 문구표의 별칭 문장(`assist_name_blocked`)으로 어느 칸인지를 **이름으로** 말하고(같은 칸은 한 번만·요청서 칸 차례) 위치를 약속하지 않는다. 자리가 있는 프롬프트 걸림은 문장표의 문장·`위치로 이동` 그대로다(`where` 와 문장이 어긋나지 않는다)."""
        email, phone = "문의 hong@example.com", "010.1234.5678"
        both_shapes = email + " " + WIN_PATH
        self.assertGreaterEqual(len({item.kind for item in aa._unfitted_problems((("topic", both_shapes),), ())}), 2, "시험의 앞조건 — 한 칸에서 종류가 다른 걸림이 둘 이상 나온다")
        cases = (("한 칸", {"context": plain_context(topic=email)}, "주제"), ("한 칸에서 걸림 둘 — 칸 이름은 한 번만", {"context": plain_context(topic=both_shapes)}, "주제"),
                 ("세 칸 — 요청서 칸 차례", {"context": plain_context(topic=email, keywords=(phone,), audience=email)}, "주제, 핵심 키워드, 대상 독자"),
                 ("주제와 소제목", {"context": plain_context(topic=email), "body": RIG.short + BLANK + WIN_PATH}, "주제, 소제목"))
        for label, more, names in cases:
            with self.subTest(case=label):
                refusal = RIG.prepare("auto", ask="친절하게 써 주세요", **more)["refusal"]
                self.assertEqual(refusal["text"], T["assist_name_blocked"].format(names=names))
                self.assertIsNone(refusal["where"])
                self.assertEqual([item["key"] for item in refusal["actions"]], ["edit"], "위치가 없으니 `위치로 이동` 단추를 싣지 않는다")
                for word in ("위치", "종류와", "곳 있어서"):
                    self.assertNotIn(word, refusal["text"], "보이지 않는 위치를 약속하지 않는다")
        prompt = RIG.prepare("auto", ask="예시 " + KEY_SHAPED)["refusal"]
        self.assertEqual(prompt["where"]["kind"], "user_ask")
        self.assertIn("위치", prompt["text"])
        self.assertIn("place", [item["key"] for item in prompt["actions"]], "자리가 있는 걸림은 문장표의 문장과 `위치로 이동` 이 그대로다")

    def test_a_name_field_refusal_carries_the_card_only_when_this_call_measured_the_text(self):
        """독립 검증 Q 의 N12 — `prepare` 는 점검표 카드를 이 호출 안에서 새로 쟀을 때만 싣는다(이미 잰 `report` 를 받았으면 싣지 않는다). 이름 칸 거절(F-S1 의 이른 반환)도 같다: 새로 쟀으면 `card` 를 함께 돌려줘
        화면이 점검표를 갱신하고, 받은 점검표를 그대로 쓰면 `refusal` 만 돌려준다."""
        topic = plain_context(topic="문의 hong@example.com")
        fresh = RIG.prepare("auto", ask="친절하게 써 주세요", context=topic)
        self.assertEqual(sorted(fresh), ["card", "refusal"], "새로 쟀으면 카드가 따라온다")
        self.assertIn("report", fresh["card"])
        measured = RIG.assess(context=topic)["report"]
        reused = RIG.prepare("auto", ask="친절하게 써 주세요", context=topic, report=measured)
        self.assertEqual(sorted(reused), ["refusal"], "이미 잰 점검표를 받았으면 새로 재지 않으니 카드를 싣지 않는다")
        self.assertEqual(reused["refusal"], fresh["refusal"])

    def test_a_same_report_is_not_measured_again_and_a_changed_text_is_measured_again(self):
        first = RIG.assess()["report"]
        with mock.patch.object(aa._q, "assess", wraps=aa._q.assess) as measured:
            RIG.prepare("auto", report=first)
            self.assertEqual(measured.call_count, 0)
            changed = RIG.prepare("auto", report=first, body=RIG.short + BLANK + "한 문단을 더했어요.")
            self.assertEqual(measured.call_count, 1)
            self.assertIn("card", changed)
            RIG.prepare("auto", report=None)
            self.assertEqual(measured.call_count, 2)

    def test_each_mode_makes_only_its_own_item_and_a_grey_mode_gives_the_card_s_reason(self):
        card = RIG.assess()
        by_mode = {mode["key"]: mode for mode in card["modes"]}
        for mode in q.MODES:
            with self.subTest(mode=mode):
                out = RIG.prepare(mode, report=card["report"])
                if by_mode[mode]["enabled"]:
                    self.assertIn("request", out)
                    wanted = {"auto": None, "length": req.IMP_LENGTH, "structure": req.IMP_STRUCTURE, "intro": req.IMP_INTRO, "title": req.IMP_TITLE}[mode]
                    if wanted:
                        self.assertEqual([spec.kind for spec in out["request"].request.items], [wanted])
                else:
                    self.assertEqual(sorted(out), ["refusal"])
                    self.assertEqual(out["refusal"]["text"], by_mode[mode]["reason"], "회색 방식의 이유는 점검표 카드 옆의 글과 같은 글이다")
                    self.assertNotIn("request", out)

    def test_the_request_has_no_paragraph_of_the_text_and_no_card_value_but_measured_ones(self):
        text = RIG.prepare("auto")["preview"]["text"]
        for paragraph in RIG.short.split(BLANK):
            if len(paragraph) > 30:
                self.assertNotIn(paragraph, text, "글 문단 원문은 요청서에 없다")
        self.assertNotIn(RIG.title, text, "제목 원문도 보내지 않는다")

    def test_nothing_to_improve_and_nothing_fixable_are_two_different_sentences_and_make_no_request(self):
        nothing = plan.Plan((), (), plan.NOTHING, "x")
        unfixable = plan.Plan((), (), plan.NOT_FIXABLE, T["assist_nothing_fixable"])
        with mock.patch.object(aa._plan, "plan_for", return_value=nothing):
            out = RIG.prepare("auto")
        self.assertEqual(sorted(out), ["card", "refusal"])
        self.assertEqual((out["refusal"]["code"], out["refusal"]["text"]), (messages.NOTHING_TO_IMPROVE, messages.message(messages.NOTHING_TO_IMPROVE).text))
        self.assertEqual([item["key"] for item in out["refusal"]["actions"]], ["prompt", "keep"])
        with mock.patch.object(aa._plan, "plan_for", return_value=unfixable):
            other = RIG.prepare("auto")
        self.assertEqual((other["refusal"]["code"], other["refusal"]["text"]), (plan.NOT_FIXABLE, T["assist_nothing_fixable"]))
        self.assertNotEqual(out["refusal"]["text"], other["refusal"]["text"])
        self.assertEqual([item["key"] for item in other["refusal"]["actions"]], ["prompt", "keep"])

    def test_a_user_ask_alone_still_makes_a_request_with_the_free_item(self):
        with mock.patch.object(aa._plan, "plan_for", return_value=plan.Plan((), (), plan.NOTHING, "")):
            out = RIG.prepare("auto", ask="공손하게 써 주세요")
        self.assertEqual([spec.kind for spec in out["request"].request.items], [req.IMP_FREE])
        self.assertIn("공손하게 써 주세요", out["preview"]["text"], "프롬프트는 원문 그대로 들어간다(D-1102)")
        long_ask = RIG.prepare("auto", ask="가" * 301)
        self.assertEqual((sorted(long_ask), long_ask["refusal"]["code"]), (["card", "refusal"], messages.ASK_TOO_LONG))
        private = RIG.prepare("auto", ask="예시 " + KEY_SHAPED)
        self.assertEqual(private["refusal"]["code"], messages.PRECHECK_BLOCKED)
        self.assertEqual(private["refusal"]["where"]["kind"], "user_ask")
        self.assertNotIn(KEY_SHAPED, json.dumps(private["refusal"], ensure_ascii=False))

    def test_a_pasted_name_in_decomposed_hangul_or_with_a_long_dash_is_fitted_not_refused(self):
        for label, topic in (("nfd", unicodedata.normalize("NFD", "여름 이불 고르는 법")), ("emdash", "여름 이불 \u2014 고르는 법"), ("quotes", "\u201c여름 이불\u201d 고르는 법"), ("fullwidth", "여름 이불\uff1a고르는 법")):
            with self.subTest(topic=label):
                out = RIG.prepare("auto", context=plain_context(topic=topic))
                self.assertIn("request", out, "'재료가 모자라요' 로 거절되면 사용자는 이유를 알 수 없다")
                text = out["preview"]["text"]
                self.assertTrue(unicodedata.is_normalized("NFC", text))
                self.assertNotIn("\u2014", text)
                self.assertIn("여름 이불", text)
        out = RIG.prepare("auto", context=plain_context(keywords=(unicodedata.normalize("NFD", "여름 이불"),), sub=(unicodedata.normalize("NFD", "여름 침구"),)))
        self.assertIn("request", out)
        self.assertTrue(unicodedata.is_normalized("NFC", out["preview"]["text"]))
        self.assertIn("여름 침구", out["preview"]["text"])

    def test_a_name_with_nothing_left_after_fitting_or_over_the_length_limit_is_refused_in_the_missing_sentence(self):
        for label, topic in (("only_symbols", "\u2014 \u2014 \u2014"), ("empty", ""), ("too_long", "가" * 100)):
            with self.subTest(topic=label):
                out = RIG.prepare("auto", context=plain_context(topic=topic))
                self.assertEqual(sorted(out), ["card", "refusal"])
                self.assertEqual(out["refusal"]["code"], messages.PRECHECK_MISSING)
        out = RIG.prepare("auto", context=plain_context(keywords=()))
        self.assertEqual(out["refusal"]["code"], messages.PRECHECK_MISSING)

    def test_the_blog_name_is_the_platform_name_not_the_users_display_name(self):
        self.assertEqual(aa.ServiceAssistProvider._blog_name("naver_a"), service_draft.PLATFORM_NAMES["naver_a"])
        self.assertEqual(aa.ServiceAssistProvider._blog_name("who knows"), "")
        self.assertEqual(aa.ServiceAssistProvider._blog_name(None), "")
        self.assertIn(service_draft.PLATFORM_NAMES["naver_a"], RIG.prepare("auto")["preview"]["text"])
        self.assertNotIn("블로그 에이", RIG.prepare("auto")["preview"]["text"], "사용자가 정한 표시명은 보내지 않는다")

    def test_taboo_phrases_and_excluded_topics_reach_the_request_folded_to_nfc_only(self):
        setup = Setup(self, profiles=False, count=2)
        setup.ctx.settings.save_naver_profile(NaverProfile("naver_a", "블로그 에이", "https://blog.naver.com/exampleaaa", default_tags=("생활",), min_chars=10, max_chars=20000, audience="처음 사는 분", tone="차분하고 쉬운 말투",
                                                           forbidden_phrases=(unicodedata.normalize("NFD", "무조건 완치"),), excluded_topics=(unicodedata.normalize("NFD", "정치 이야기"),)))
        result = setup.make(setup.engines[0])
        provider = aa.ServiceAssistProvider(context_factory=lambda data_dir=None: setup.ctx)
        short = BLANK.join(result.body.body_text.split(BLANK)[:5])
        out = provider.prepare({"snapshot": {"kind": "naver", "blog": result.blog, "post_type": result.post_type, "title": result.body.selected_title, "body": short, "context": result}, "mode": "auto", "ask": "", "round": 1, "report": None,
                                "blocked": ()}, SAFE, NEVER)
        text = out["preview"]["text"]
        self.assertIn("무조건 완치", text)
        self.assertIn("정치 이야기", text)
        self.assertIn("처음 사는 분", text)
        self.assertIn("차분하고 쉬운 말투", text)
        self.assertTrue(unicodedata.is_normalized("NFC", text))

    def test_the_blocked_kinds_of_the_earlier_round_reach_the_request_by_their_names(self):
        out = RIG.prepare("auto", blocked=(rules.CODE_FORBIDDEN, "no such code"), round_=2)
        self.assertEqual(out["request"].round, 2)
        self.assertIn(req.REASON_NAMES[rules.CODE_FORBIDDEN], out["preview"]["text"])
        self.assertNotIn("no such code", out["preview"]["text"])

    def test_a_pages_or_blogger_post_gets_requests_only_for_what_could_be_measured(self):
        body = "## 소제목 하나\n\n짧은 문단이에요.\n\n## 소제목 둘\n\n또 다른 문단이에요."
        for kind in (q.KIND_PAGES, q.KIND_BLOGGER):
            with self.subTest(kind=kind):
                more = {"kind": kind, "context": plain_context(blog="pages_x"), "blog": "pages_x", "body": body}
                nothing = RIG.prepare("auto", **more)
                self.assertEqual((sorted(nothing), nothing["refusal"]["code"]), (["card", "refusal"], messages.NOTHING_TO_IMPROVE), "부족으로 잰 것이 없으면 기존 문장 그대로다")
                asked = RIG.prepare("auto", ask="공손하게 써 주세요", **more)
                self.assertEqual([spec.kind for spec in asked["request"].request.items], [req.IMP_FREE])
                self.assertEqual(asked["request"].kind, kind)
                for mode in ("length", "structure", "title"):
                    self.assertEqual(RIG.prepare(mode, **more)["refusal"]["code"], plan.MODE_OFF, "분량·구조 기준을 건네 주는 길이 없는 글은 그 방식이 회색이다")
                intro = RIG.prepare("intro", **more)
                self.assertEqual([spec.kind for spec in intro["request"].request.items], [req.IMP_INTRO])

    def test_an_unknown_mode_is_a_value_error_with_a_fixed_sentence(self):
        for mode in ("sideways", "", None, 3):
            with self.subTest(mode=mode):
                with self.assertRaises(ValueError) as caught:
                    RIG.prepare(mode)
                self.assertEqual(str(caught.exception), "모르는 보완 방식이다")

    def test_a_cancel_after_measuring_stops_before_any_request_is_built(self):
        with mock.patch.object(aa._req, "build_request", side_effect=AssertionError("취소했는데 요청서를 만들었다")):
            with self.assertRaises(jobs.JobCancelled):
                RIG.provider.prepare({"snapshot": RIG.snapshot(), "mode": "auto", "ask": "", "round": 1, "report": None, "blocked": ()}, SAFE, lambda: True)

    def test_the_request_is_built_by_build_request_alone_and_every_piece_comes_from_a_named_source(self):
        with mock.patch.object(aa._req, "build_request", wraps=aa._req.build_request) as built:
            RIG.prepare("auto", ask="공손하게 써 주세요", context=plain_context(options={"experience": "직접 써 본 이야기예요", "must_include": "꼭 넣을 문장\n두 번째 문장", "price_date": "2026-12-01 기준"}))
        self.assertEqual(built.call_count, 1)
        pieces = built.call_args.args[0]
        self.assertEqual([type(piece).__name__ for piece in pieces], ["PostInfo", "Structure", "Taboo", "UserFacts", "UserAsk", "Improvements"])
        self.assertEqual(built.call_args.kwargs, {"local_paths": built.call_args.kwargs["local_paths"], "safety_stop": False})
        self.assertIn("직접 써 본 이야기예요", pieces[3].text)
        self.assertIn("꼭 넣을 문장", pieces[3].text)
        self.assertIn("2026-12-01 기준", pieces[3].text)
        self.assertEqual(pieces[4].text, "공손하게 써 주세요")


# ---- 4) 답 읽기 -----------------------------------------------------------------------------------------------------------------------
class ReadTest(unittest.TestCase):
    def setUp(self):
        self.out = RIG.prepare("auto")
        self.handle = self.out["request"]
        self.answer = ap.FakeAssistant("ok").ask(self.handle.request).text

    def altered(self, sentence, answer=None):
        lines = (self.answer if answer is None else answer).split("\n")
        index = next(index for index, line in enumerate(lines) if line.startswith("문단: "))
        lines[index] = "문단: " + sentence
        return "\n".join(lines)

    def read(self, text):
        return RIG.provider.read({"request": self.handle, "text": text}, SAFE, NEVER)

    def test_a_good_answer_reads_into_items_and_pieces_that_pass_the_screen(self):
        reading = self.read(self.answer)["reading"]
        self.assertEqual(sorted(reading), sorted(af.reading_of()))
        self.assertEqual(reading["kind"], q.KIND_NAVER)
        self.assertEqual(reading["title_limit"], 60)
        self.assertEqual(len(reading["items"]), len(reading["pieces"]))
        self.assertEqual(len(reading["items"]), len(self.handle.request.items))
        for item, piece in zip(reading["items"], reading["pieces"]):
            self.assertEqual(set(item), set(af.make_item(1)))
            self.assertEqual((item["number"], piece.problems), (piece.number, ()))
            self.assertEqual(item["verdict"], "pass")
            self.assertEqual(item["verdict_label"], rules.VERDICT_LABELS["pass"])
            self.assertTrue(item["selectable"] and item["preview"] and item["blocked_text"] == "")
        self.assertEqual(reading["counts_line"], f"{rules.VERDICT_LABELS['pass']} {len(reading['items'])} · {rules.VERDICT_LABELS['block']} 0 · {rules.VERDICT_LABELS['review']} 0")
        json.dumps({key: value for key, value in reading.items() if key != "pieces"})

    def test_the_screen_blocks_markup_and_private_shapes_the_gate_does_not_see(self):
        cases = {"posix_home": ("자료는 /home/hong/docs 안에 있어요.", am.PROBLEM_SECRET), "fullwidth_windows_path": ("자료는 " + fullwidth(WIN_PATH) + " 안에 있어요.", am.PROBLEM_SECRET),
                 "space_phone": ("문의는 " + NBSP_PHONE + " 으로 주세요.", am.PROBLEM_SECRET), "email": ("문의는 hong@example.com 으로 주세요.", am.PROBLEM_SECRET),
                 "www_address": ("자세한 내용은 www.example.com 에서 볼 수 있어요.", am.PROBLEM_MARKUP), "bare_url": ("자세한 내용은 https://example.com/a 에서 볼 수 있어요.", am.PROBLEM_MARKUP),
                 "raw_html": ("<b>굵게</b> 쓰지 마세요.", am.PROBLEM_MARKUP), "markdown_link": ("[여기](http://example.com) 를 보세요.", am.PROBLEM_MARKUP), "javascript": ("javascript:alert(1) 같은 글", am.PROBLEM_MARKUP)}
        for label, (sentence, problem) in cases.items():
            with self.subTest(case=label):
                reading = self.read(self.altered(sentence))["reading"]
                first = reading["pieces"][0]
                self.assertIn(problem, first.problems)
                self.assertEqual(reading["items"][0]["preview"], [], "막힌 제안의 글은 카드에 미리 보이지 않는다")
                self.assertEqual(reading["items"][0]["titles"], [])
                self.assertEqual([piece.problems for piece in reading["pieces"][1:]], [()] * (len(reading["pieces"]) - 1), "다른 제안은 막히지 않는다")
                self.assertNotIn(sentence, json.dumps(reading["items"], ensure_ascii=False), "막힌 글은 어떤 칸에도 되풀이하지 않는다")

    def test_a_clean_sentence_in_the_same_place_is_not_blocked(self):
        reading = self.read(self.altered("차분하게 알아보면 선택이 쉬워져요."))["reading"]
        self.assertEqual([piece.problems for piece in reading["pieces"]], [()] * len(reading["pieces"]))
        self.assertEqual(reading["items"][0]["preview"][0], "차분하게 알아보면 선택이 쉬워져요.")

    SCREEN_BLOCKED = (("link_definition_shape", "[참고]: 내용"), ("index_before_colon", "목록[0]: 값"), ("email", "문의는 hong@example.com 으로 주세요."))

    def test_a_proposal_the_screen_blocks_is_shown_and_counted_as_blocked_not_as_passed(self):
        """독립 검증 S 의 G8 — 링크·HTML·비밀 모양은 관문이 보지 못해 화면의 점검(`piece.problems`)에만 걸린다. 그런데 결과 화면의 낱말(`verdict`·`verdict_label`)과 숫자 줄은 관문의 판정만 읽어, 고를 수 없게 막힌 제안이
        '통과' 로 보이고 '통과 2 · 막힘 0' 으로 세어졌다. 막힌 제안은 관문이 통과·확인 권장이었어도 낱말과 톤(`verdict`)이 막힘이고 숫자 줄에서도 막힘으로 센다(읽은 개수 `reading.counts` 는 그대로 — 어댑터가 보이는 쪽에서만
        옮긴다). 관문이 이미 막은 제안은 두 번 세지 않고, 다른 제안과 정상 문장은 그대로다."""
        names = rules.VERDICT_LABELS
        total = len(self.handle.request.items)
        self.assertGreaterEqual(total, 2, "시험의 앞조건 — 다른 제안이 있어야 '다른 제안은 그대로' 를 볼 수 있다")

        def line(passed, blocked, review):
            return f"{names['pass']} {passed} · {names['block']} {blocked} · {names['review']} {review}"

        def words(items):
            return {(item["verdict"], item["verdict_label"]) for item in items}
        for label, sentence in self.SCREEN_BLOCKED:
            with self.subTest(case=label):
                reading = self.read(self.altered(sentence))["reading"]
                self.assertTrue(reading["pieces"][0].problems, "시험의 앞조건 — 화면이 막는 모양이다")
                self.assertEqual(words(reading["items"][:1]), {("block", names["block"])})
                self.assertEqual(words(reading["items"][1:]), {("pass", names["pass"])}, "다른 제안은 그대로 통과")
                self.assertEqual(reading["counts_line"], line(total - 1, 1, 0))
        with self.subTest(case="clean"):
            reading = self.read(self.altered("차분하게 알아보면 선택이 쉬워져요."))["reading"]
            self.assertEqual(words(reading["items"]), {("pass", names["pass"])})
            self.assertEqual(reading["counts_line"], line(total, 0, 0))
        with self.subTest(case="review_then_blocked"):
            fact_check = "연구에 따르면 이 방법이 효과가 있어요."
            reading = self.read(self.altered(fact_check))["reading"]
            self.assertEqual((words(reading["items"][:1]), reading["counts_line"]), ({("review", names["review"])}, line(total - 1, 0, 1)), "시험의 앞조건 — 관문은 확인 권장")
            reading = self.read(self.altered(fact_check + " [참고]: 내용"))["reading"]
            self.assertTrue(reading["pieces"][0].problems)
            self.assertEqual(words(reading["items"][:1]), {("block", names["block"])})
            self.assertEqual(reading["counts_line"], line(total - 1, 1, 0), "확인 권장이던 제안도 막힘으로 옮겨 센다")
        with self.subTest(case="gate_and_screen_both_block"):
            answer = ap.FakeAssistant("blocked").ask(self.handle.request).text
            reading = self.read(self.altered("[참고]: 내용", answer))["reading"]
            first = reading["items"][0]
            self.assertEqual((first["verdict"], first["selectable"]), ("block", False), "시험의 앞조건 — 관문이 이미 막은 제안이다")
            self.assertTrue(reading["pieces"][0].problems)
            self.assertEqual(reading["counts_line"], line(total - 1, 1, 0), "관문과 화면이 함께 막은 제안은 한 번만 센다")

    def test_a_long_answer_is_scanned_in_chunks_and_a_line_too_long_to_read_is_blocked(self):
        risky = aa.ServiceAssistProvider._risky
        clean_line = "차분하게 알아보면 선택이 쉬워져요."
        many = "\n".join([clean_line] * 800)
        self.assertGreater(len(many), aa.SCAN_CHUNK)
        self.assertIs(risky(many, ()), False)
        self.assertIs(risky(many + "\n" + NBSP_PHONE, ()), True, "마지막 덩어리의 번호도 본다")
        self.assertIs(risky(NBSP_PHONE + "\n" + many, ()), True)
        self.assertIs(risky("가" * (aa.SCAN_CHUNK + 1), ()), True, "한 줄이 상한보다 길면 읽지 못한 것이라 막는다(실패 닫힘)")
        self.assertIs(risky("", ()), False)
        self.assertIs(risky("가" * aa.SCAN_CHUNK, ()), False)

    def test_a_pasted_answer_in_decomposed_hangul_reads_the_same_as_the_composed_one(self):
        composed = self.read(self.answer)
        decomposed = self.read(unicodedata.normalize("NFD", self.answer))
        self.assertEqual(sorted(decomposed), ["reading"])
        self.assertEqual(decomposed["reading"]["counts_line"], composed["reading"]["counts_line"])
        self.assertEqual([item["number"] for item in decomposed["reading"]["items"]], [item["number"] for item in composed["reading"]["items"]])
        self.assertEqual([piece.texts() for piece in decomposed["reading"]["pieces"]], [piece.texts() for piece in composed["reading"]["pieces"]])

    def test_an_empty_or_unreadable_paste_gets_a_plain_sentence_and_no_reading(self):
        empty = self.read("   ")
        self.assertEqual(sorted(empty), ["message"])
        self.assertEqual(empty["message"]["code"], messages.EMPTY_PASTE)
        self.assertEqual(self.read(None)["message"]["code"], messages.EMPTY_PASTE)
        unreadable = self.read("알겠습니다. 요청하신 내용을 정리해 드릴게요. 위 재료를 바탕으로 쓰면 됩니다.")
        self.assertEqual(sorted(unreadable), ["message"])
        self.assertNotEqual(unreadable["message"]["code"], messages.EMPTY_PASTE)

    def test_a_blocked_proposal_shows_its_reason_and_hides_its_text(self):
        answer = ap.FakeAssistant("blocked").ask(self.handle.request).text
        reading = self.read(answer)["reading"]
        first = reading["items"][0]
        self.assertEqual((first["verdict"], first["selectable"]), ("block", False))
        self.assertNotEqual(first["blocked_text"], "")
        self.assertEqual((first["preview"], first["titles"]), ([], []))
        self.assertEqual(reading["block_codes"], (rules.CODE_EXPERIENCE,))
        self.assertIn(rules.VERDICT_LABELS["block"] + " 1", reading["counts_line"])

    def test_a_request_handle_that_is_not_ours_is_refused_with_a_code_only(self):
        for bad in (None, "요청서 글", object(), {"text": "x"}):
            for call in (RIG.provider.read, RIG.provider.recheck, RIG.provider.ask):
                with self.subTest(bad=type(bad).__name__, call=call.__name__):
                    with self.assertRaises(jobs.JobFailure) as caught:
                        call({"request": bad, "text": "답"}, SAFE, NEVER)
                    self.assertEqual(caught.exception.code, "BAD_REQUEST_HANDLE")
                    self.assertEqual(caught.exception.user_message, T["job_failed"])

    def test_recheck_passes_the_copied_text_back_and_stops_a_request_that_now_has_a_problem(self):
        again = RIG.provider.recheck({"request": self.handle}, SAFE, NEVER)
        self.assertEqual(again, {"ok": True, "text": self.handle.text})
        with mock.patch.object(aa._req, "recheck", return_value=req.Refusal((req.Problem(req.KIND_SECRET, "user_ask", 0, 4),))):
            stopped = RIG.provider.recheck({"request": self.handle}, SAFE, NEVER)
        self.assertEqual(sorted(stopped), ["message"])
        self.assertEqual(stopped["message"]["code"], messages.PRECHECK_BLOCKED)


# ---- 5) 직접 길 ------------------------------------------------------------------------------------------------------------------------
class AskTest(unittest.TestCase):
    def handle_for(self, provider):
        return RIG.prepare("auto", provider=provider)["request"]

    def test_without_an_assistant_the_direct_call_says_there_is_no_connection_and_the_copy_path_stays(self):
        provider = RIG.provider_with(None)
        out = provider.ask({"request": self.handle_for(provider)}, SAFE, NEVER)
        self.assertEqual(sorted(out), ["message"])
        self.assertEqual(out["message"]["code"], messages.NO_CONNECTION)
        self.assertEqual(out["message"]["text"], aa.SENTENCES[messages.NO_CONNECTION]["text"])
        self.assertEqual([item["key"] for item in out["message"]["actions"]], ["copy", "edit"])

    def test_an_assistant_is_called_exactly_once_and_its_answer_is_read_like_a_paste(self):
        assistant = ap.FakeAssistant("ok")
        provider = RIG.provider_with(assistant)
        self.assertTrue(provider.available)
        handle = self.handle_for(provider)
        out = provider.ask({"request": handle}, SAFE, NEVER)
        self.assertEqual(assistant.calls, 1)
        self.assertIs(assistant.last_request, handle.request)
        self.assertEqual(sorted(out), ["reading"])
        pasted = provider.read({"request": handle, "text": ap.FakeAssistant("ok").ask(handle.request).text}, SAFE, NEVER)
        self.assertEqual(out["reading"]["counts_line"], pasted["reading"]["counts_line"])

    def test_a_failure_is_one_call_and_a_sentence_never_a_retry(self):
        for mode in ("quota", "timeout", "busy", "offline", "no_key", "empty", "raise", "malformed", "denied"):
            with self.subTest(mode=mode):
                assistant = ap.FakeAssistant(mode)
                provider = RIG.provider_with(assistant)
                out = provider.ask({"request": self.handle_for(provider)}, SAFE, NEVER)
                self.assertEqual(assistant.calls, 1, "재시도 0")
                self.assertEqual(sorted(out), ["message"])
                self.assertTrue(out["message"]["text"])

    def test_a_cancel_before_the_call_raises_the_signal_and_never_reaches_the_assistant(self):
        assistant = ap.FakeAssistant("ok")
        provider = RIG.provider_with(assistant)
        handle = self.handle_for(provider)
        with self.assertRaises(jobs.JobCancelled):
            provider.ask({"request": handle}, SAFE, lambda: True)
        self.assertEqual(assistant.calls, 0)


# ---- 6) 설정 값 셋·프롬프트 점검 ---------------------------------------------------------------------------------------------------------
class PrefsTest(unittest.TestCase):
    def test_the_defaults_are_read_without_a_file_and_reading_writes_nothing(self):
        setup, provider = plain_ask_prefs_ctx(self)
        before = setup.world.tree()
        self.assertEqual(provider.load_prefs(SAFE, NEVER), {"on": False, "mode": "auto", "ask": "", "tone_profile": "", "tone_profiles": [], "tone_profiles_broken": 0})
        self.assertEqual(setup.world.tree(), before)

    def test_saving_writes_one_file_only_and_returns_what_was_saved(self):
        setup, provider = plain_ask_prefs_ctx(self)
        before = setup.world.tree()
        self.assertEqual(provider.save_prefs({"on": True, "mode": "length"}, SAFE, NEVER), {"on": True, "mode": "length", "ask": "", "tone_profile": "", "tone_profiles": [], "tone_profiles_broken": 0})
        after = setup.world.tree()
        self.assertEqual(sorted(set(after) - set(before)), ["data/" + prefs.FILE_NAME])
        self.assertEqual({name for name in before if before[name] != after.get(name)}, set(), "다른 파일은 그대로다")
        self.assertEqual(provider.load_prefs(SAFE, NEVER), {"on": True, "mode": "length", "ask": "", "tone_profile": "", "tone_profiles": [], "tone_profiles_broken": 0})
        self.assertEqual(provider.save_prefs({"ask": "공손하게"}, SAFE, NEVER), {"on": True, "mode": "length", "ask": "공손하게", "tone_profile": "", "tone_profiles": [], "tone_profiles_broken": 0}, "바뀐 칸만 바뀐다")

    def test_a_value_that_does_not_fit_is_not_saved_and_the_old_values_come_back(self):
        _setup, provider = plain_ask_prefs_ctx(self)
        provider.save_prefs({"on": True, "mode": "intro"}, SAFE, NEVER)
        for change in ({"mode": "nonsense"}, {"on": "yes"}, {"ask": 5}, {"ask": "예시 " + KEY_SHAPED}, {"ask": "가" * 301}, None, "on", {"other": 1}):
            with self.subTest(change=repr(change)[:30]):
                self.assertEqual(provider.save_prefs(change, SAFE, NEVER), {"on": True, "mode": "intro", "ask": "", "tone_profile": "", "tone_profiles": [], "tone_profiles_broken": 0})

    def test_the_prompt_check_blocks_and_does_not_save_secrets_paths_numbers_and_over_length(self):
        _setup, provider = plain_ask_prefs_ctx(self)
        provider.sync_ask("먼저 저장된 부탁", SAFE, NEVER)
        cases = {"secret": ("예시 " + KEY_SHAPED, messages.PRECHECK_BLOCKED), "windows_path": ("파일은 " + WIN_PATH + " 에 있어요", messages.PRECHECK_BLOCKED),
                 "posix_home": ("자료는 /home/hong/x 에 있어요", messages.PRECHECK_BLOCKED), "fullwidth_path": ("파일은 " + fullwidth(WIN_PATH) + " 에 있어요", messages.PRECHECK_BLOCKED),
                 "unicode_space_phone": ("연락은 " + NBSP_PHONE + " 으로", messages.PRECHECK_BLOCKED), "email": ("연락은 hong@example.com 으로", messages.PRECHECK_BLOCKED),
                 "too_long": ("가" * 301, messages.ASK_TOO_LONG), "hidden": ("숨은" + chr(0x200B) + "글자", messages.PRECHECK_HIDDEN)}
        for label, (text, code) in cases.items():
            with self.subTest(case=label):
                out = provider.sync_ask(text, SAFE, NEVER)
                self.assertEqual(out["text"], text)
                self.assertEqual(out["problem"]["code"], code)
                self.assertEqual(provider.load_prefs(SAFE, NEVER)["ask"], "먼저 저장된 부탁", "걸린 프롬프트는 저장하지 않는다")
                where = out["problem"]["where"]
                self.assertEqual(where["kind"], "user_ask")
                self.assertTrue(0 <= where["start"] < where["end"] <= len(text))
                self.assertNotIn(KEY_SHAPED, json.dumps(out["problem"], ensure_ascii=False), "걸린 값은 문장에 되풀이하지 않는다")

    def test_the_prompt_check_knows_the_folders_of_this_pc_from_the_settings_like_the_request_check_does(self):
        """독립 검증 Q 의 변이 Q86(WIP 12) — 프롬프트 점검(`sync_ask`)도 요청서를 만들 때처럼 **이 PC 의 폴더 목록**(`ctx.local_paths()`)을 `check_ask` 에 건넨다: 글자 모양(`C:\\Users\\…`)으로는 못 알아보는 설정 폴더가 프롬프트에 있어도 걸리고 저장되지 않는다."""
        setup, provider = plain_ask_prefs_ctx(self)
        folder = "D:" + chr(92) + "blogrepo" + chr(92) + "data"                    # 설정에 적힌 이 PC 의 폴더 — 글자 모양만으로는 못 알아본다
        text = "저장은 " + folder + " 에 해 주세요"
        self.assertEqual(list(req.check_ask(text, local_paths=())), [], "(전제) 폴더 목록을 건네지 않으면 이 글은 걸리지 않는다")
        provider.sync_ask("먼저 저장된 부탁", SAFE, NEVER)
        with mock.patch.object(setup.ctx, "local_paths", return_value=(folder,)) as listed:
            out = provider.sync_ask(text, SAFE, NEVER)
        listed.assert_called_once_with()
        self.assertEqual(out["text"], text)
        self.assertEqual(out["problem"]["code"], messages.PRECHECK_BLOCKED)
        self.assertEqual(out["problem"]["where"]["kind"], "user_ask")
        self.assertEqual(provider.load_prefs(SAFE, NEVER)["ask"], "먼저 저장된 부탁", "걸린 프롬프트는 저장하지 않는다")
        self.assertNotIn(folder, json.dumps(out["problem"], ensure_ascii=False), "걸린 값은 문장에 되풀이하지 않는다")

    def test_the_prompt_check_blocks_the_folder_shapes_the_input_table_lists_and_not_the_ones_it_says_it_misses(self):
        """`docs/UI_INPUTS.md` T63 이 적은 막는 폴더 모양(드라이브 사용자 폴더·UNC·8.3 짧은 이름·`file:` 주소·WSL 경로·`/home/…`·`/Users/…`)과 못 막는 모양(`~/…`·사용자 폴더 밖 경로·`/etc/…`)이 운영 길(`sync_ask`)의
        동작 그대로다 — 문서 문장은 운영 경로로 대조한다(독립 검증 Q: 문서가 UNC·`/Users/…` 를 못 막는다고 적었지만 실제로는 막혔다)."""
        _setup, provider = plain_ask_prefs_ctx(self)
        bs = chr(92)
        blocked = {"windows_user_folder": "C:" + bs + "Users" + bs + "hong" + bs + "a.txt", "unc": bs * 2 + "server" + bs + "share" + bs + "dir", "short_name": "C:" + bs + "Users" + bs + "HONGGI~1" + bs + "a",
                   "file_address": "file:///C:/Users/hong/a.txt", "wsl_share": bs * 2 + "wsl$" + bs + "Ubuntu" + bs + "home" + bs + "hong", "wsl_mount": "/mnt/c/Users/hong/a.txt", "posix_home": "/home/hong/docs",
                   "mac_users": "/Users/hong/docs"}
        missed = {"tilde": "~/docs/a.txt", "other_drive_folder": "D:" + bs + "project" + bs + "files", "system_folder": "/etc/passwd"}
        for label, path in blocked.items():
            with self.subTest(blocked=label):
                self.assertEqual(provider.sync_ask("폴더는 " + path + " 입니다", SAFE, NEVER)["problem"]["code"], messages.PRECHECK_BLOCKED)
        for label, path in missed.items():
            with self.subTest(missed=label):
                self.assertIsNone(provider.sync_ask("폴더는 " + path + " 입니다", SAFE, NEVER)["problem"], "문서가 '막지 못한다' 고 적은 모양 — 문서와 함께 고친다")

    def test_a_refusal_at_the_save_step_blocks_with_the_sentence_of_its_kind_whatever_the_kind_strings_are(self):
        """점검을 지난 프롬프트가 저장 단계에서 거절되는 경우(점검과 저장의 판정이 갈릴 때) — 저장 쪽 거절 종류마다 화면 문장이 정해진 대로 나오고 저장은 되지 않는다.
        옮김표(`_REFUSE_KIND`)의 키는 서비스 상수라서 종류 글자 값에는 기대지 않는다(WIP 10: 서비스 안전 시험이 글자 `secret` 을 서비스 코드의 문자열에 허락하지 않아 `REFUSE_SECRET` 의 값을 바꿨다) — 네 종류가 빠짐없이·서로 다른 글자로 옮겨지는지도 못박는다."""
        self.assertEqual(set(aa.ServiceAssistProvider._REFUSE_KIND), set(prefs.REFUSE_KINDS))
        self.assertEqual(len(set(prefs.REFUSE_KINDS)), len(prefs.REFUSE_KINDS))
        _setup, provider = plain_ask_prefs_ctx(self)
        provider.sync_ask("먼저 저장된 부탁", SAFE, NEVER)
        expected = {prefs.REFUSE_SECRET: messages.PRECHECK_BLOCKED, prefs.REFUSE_TOO_LONG: messages.ASK_TOO_LONG, prefs.REFUSE_SHAPE: messages.PRECHECK_HIDDEN, prefs.REFUSE_MODE: messages.PRECHECK_HIDDEN}
        self.assertEqual(set(expected), set(prefs.REFUSE_KINDS))
        for kind, code in expected.items():
            with self.subTest(kind=kind):
                with mock.patch.object(prefs, "save", side_effect=prefs.PrefsRefused(kind)):
                    out = provider.sync_ask("공손하게 써 주세요", SAFE, NEVER)
                self.assertEqual(out["problem"]["code"], code)
                self.assertEqual(out["problem"]["where"]["kind"], "user_ask")
                self.assertEqual(provider.load_prefs(SAFE, NEVER)["ask"], "먼저 저장된 부탁", "거절된 프롬프트는 저장하지 않는다")

    def test_the_where_of_a_blocked_prompt_points_at_the_blocked_span_inside_the_prompt(self):
        _setup, provider = plain_ask_prefs_ctx(self)
        phone = provider.sync_ask("연락은 " + NBSP_PHONE + " 으로", SAFE, NEVER)["problem"]["where"]
        self.assertIn("1234", ("연락은 " + NBSP_PHONE + " 으로")[phone["start"]:phone["end"]])
        too_long = provider.sync_ask("가" * 305, SAFE, NEVER)["problem"]["where"]
        self.assertEqual((too_long["start"], too_long["end"]), (req.MAX_ASK_CHARS, 305), "상한을 넘은 자리부터 표시한다")

    def test_a_fine_prompt_is_saved_and_a_non_text_prompt_is_read_as_empty(self):
        _setup, provider = plain_ask_prefs_ctx(self)
        self.assertEqual(provider.sync_ask("공손하게 써 주세요", SAFE, NEVER), {"text": "공손하게 써 주세요", "problem": None})
        self.assertEqual(provider.load_prefs(SAFE, NEVER)["ask"], "공손하게 써 주세요")
        self.assertEqual(provider.sync_ask(None, SAFE, NEVER), {"text": "", "problem": None})
        self.assertEqual(provider.load_prefs(SAFE, NEVER)["ask"], "")
        self.assertEqual(provider.sync_ask(7, SAFE, NEVER), {"text": "", "problem": None})

    def test_a_prompt_of_exactly_the_limit_is_fine(self):
        _setup, provider = plain_ask_prefs_ctx(self)
        self.assertIsNone(provider.sync_ask("가" * req.MAX_ASK_CHARS, SAFE, NEVER)["problem"])


# ---- 7) 합친 글 확인·요약 ---------------------------------------------------------------------------------------------------------------
class MergedAndSummaryTest(unittest.TestCase):
    def test_a_merged_text_with_a_key_shaped_string_or_a_health_claim_is_not_put_in(self):
        ok = RIG.provider.check_merged({"snapshot": RIG.snapshot(body="좋은 글입니다.")}, SAFE, NEVER)
        self.assertEqual(ok, {"ok": True})
        for label, body, reason in (("key", "키는 " + KEY_SHAPED, aa.MERGE_REASON_SECRET), ("health", "이 영양제를 먹으면 암이 완치됩니다.", aa.MERGE_REASON_HEALTH)):
            with self.subTest(case=label):
                out = RIG.provider.check_merged({"snapshot": RIG.snapshot(body=body)}, SAFE, NEVER)
                self.assertEqual(sorted(out), ["message"])
                self.assertEqual(out["message"]["code"], messages.MERGE_BLOCKED)
                self.assertIn(reason, out["message"]["text"])
                self.assertNotIn(KEY_SHAPED, json.dumps(out, ensure_ascii=False))

    def test_the_summary_compares_the_two_texts_in_the_quality_text_words(self):
        summary = RIG.provider.summarize({"snapshot": RIG.snapshot(), "before": (RIG.title, RIG.short), "after": (RIG.title, RIG.full)}, SAFE, NEVER)
        self.assertEqual(sorted(summary), ["lines", "none", "skipped", "title", "worse", "worse_title"])
        self.assertIs(summary["none"], not summary["lines"])
        self.assertTrue(summary["lines"], "짧은 글에서 긴 글로 바뀌면 나아진 곳이 있다")
        self.assertTrue(all(line["kind"] == "up" and isinstance(line["metric"], int) and line["text"] for line in summary["lines"]))
        same = RIG.provider.summarize({"snapshot": RIG.snapshot(), "before": (RIG.title, RIG.short), "after": (RIG.title, RIG.short)}, SAFE, NEVER)
        self.assertEqual((same["none"], same["lines"]), (True, []))

    def test_a_text_that_got_worse_shows_its_worse_zone(self):
        """변이 점검이 찾은 틈(M27) — 긴 글이 짧아지면 나빠진 곳이 '나빠진 곳' 구역(`worse_title`·`worse`)으로 간다. 구역을 숨기면 나빠졌다는 말이 사라진다."""
        summary = RIG.provider.summarize({"snapshot": RIG.snapshot(), "before": (RIG.title, RIG.full), "after": (RIG.title, RIG.short)}, SAFE, NEVER)
        self.assertTrue(summary["worse"], "긴 글에서 짧은 글로 바뀌면 나빠진 곳이 있다")
        self.assertTrue(summary["worse_title"])
        self.assertTrue(all(line["kind"] == "down" and isinstance(line["metric"], int) and line["text"] for line in summary["worse"]))
        self.assertFalse(any(line["kind"] == "down" for line in summary["lines"]), "나아진 줄에는 나빠진 것이 섞이지 않는다")

    def test_the_summary_stops_when_cancelled(self):
        with self.assertRaises(jobs.JobCancelled):
            RIG.provider.summarize({"snapshot": RIG.snapshot(), "before": (RIG.title, RIG.short), "after": (RIG.title, RIG.full)}, SAFE, lambda: True)


# ---- 8) 오류·글자표·조용함 ---------------------------------------------------------------------------------------------------------------
class SafetyTest(unittest.TestCase):
    def test_a_service_error_becomes_a_job_failure_with_its_code_and_a_fixed_sentence_only(self):
        error = AppError("DISK_FULL", {"항목": "C:/비밀 경로/x.db"}, detail="C:/비밀 경로/x.db")

        def boom(data_dir=None):
            raise error
        provider = aa.ServiceAssistProvider(context_factory=boom)
        calls = {"load_prefs": lambda: provider.load_prefs(SAFE, NEVER), "save_prefs": lambda: provider.save_prefs({"on": True}, SAFE, NEVER), "sync_ask": lambda: provider.sync_ask("예시", SAFE, NEVER),
                 "assess": lambda: provider.assess({"snapshot": RIG.snapshot()}, SAFE, NEVER), "prepare": lambda: provider.prepare({"snapshot": RIG.snapshot(), "mode": "auto"}, SAFE, NEVER),
                 "summarize": lambda: provider.summarize({"snapshot": RIG.snapshot(), "before": ("가", "나"), "after": ("가", "나")}, SAFE, NEVER)}      # `check_merged` 는 서비스를 부르지 않는다(글만 본다)
        for name, call in calls.items():
            with self.subTest(call=name):
                with self.assertRaises(jobs.JobFailure) as caught:
                    call()
                self.assertEqual((caught.exception.code, caught.exception.user_message), ("DISK_FULL", T["job_failed"]))
                self.assertNotIn("비밀 경로", str(caught.exception))
                self.assertIsNone(caught.exception.__cause__, "원래 오류(세부·경로)를 꼬리표로 달고 나가지 않는다")

    def test_the_merged_text_check_reads_only_the_text_and_never_the_data_folder(self):
        def boom(data_dir=None):
            raise AssertionError("합친 글 확인이 데이터 폴더를 열었다")
        provider = aa.ServiceAssistProvider(context_factory=boom)
        self.assertEqual(provider.check_merged({"snapshot": RIG.snapshot(body="좋은 글입니다.")}, SAFE, NEVER), {"ok": True})

    def test_a_missing_data_folder_is_the_plain_sentence_for_every_call(self):
        setup = Setup(self)
        provider = aa.ServiceAssistProvider(setup.world.tmp / "없는 폴더")
        for name, call in (("load_prefs", lambda: provider.load_prefs(SAFE, NEVER)), ("assess", lambda: provider.assess({"snapshot": RIG.snapshot()}, SAFE, NEVER)),
                           ("sync_ask", lambda: provider.sync_ask("예시", SAFE, NEVER))):
            with self.subTest(call=name):
                with self.assertRaises(jobs.JobFailure) as caught:
                    call()
                self.assertEqual((caught.exception.code, caught.exception.user_message), ("DATA_DIR_NOT_FOUND", T["data_dir_missing"]))

    def test_the_name_charset_is_the_request_s_charset_character_by_character(self):
        """어댑터의 글자표(`NAME_CHARS`)가 요청서의 이름 글자표(P0 `_NAME`·`_HINT`)와 모든 글자에서 같다 — 요청서 쪽이 글자표를 바꾸면 이 시험이 알린다."""
        for pattern, ours, prefix in ((req._NAME, aa._NAME_CHAR, "가"), (req._HINT, aa._HINT_CHAR, "가")):
            requests = {code for code in range(0x110000) if pattern.fullmatch(prefix + chr(code))}
            mine = {code for code in range(0x110000) if ours.fullmatch(chr(code))}
            self.assertEqual(sorted(mine ^ requests), [], "어댑터와 요청서의 글자표가 어긋난 글자 번호")

    def test_whatever_character_comes_in_the_fitted_name_passes_the_request_charset(self):
        for code in range(0x10000):
            char = chr(code)
            fitted = aa._fit("가" + char + "나")
            self.assertTrue(req._NAME.fullmatch(fitted), f"U+{code:04X}")
            hinted = aa._fit("가" + char + "나", hint=True)
            self.assertTrue(req._HINT.fullmatch(hinted), f"U+{code:04X}")
        for text in ("", "  ", "\u2014", "\u2014 가", "(가)", "!가", "가" * 200, unicodedata.normalize("NFD", "한글 이름"), None, 5, b"x"):
            fitted = aa._fit(text)
            self.assertTrue(fitted == "" or req._NAME.fullmatch(fitted))
        self.assertEqual(aa._fit("여름 \u2014 이불"), "여름 이불")
        self.assertEqual(aa._fit("\u2014\u2014여름"), "여름", "맨 앞의 기호는 뗀다")
        self.assertEqual(aa._fit("여름 이불 " * 30), ("여름 이불 " * 30).strip(), "길이는 줄이지 않는다 — 상한을 넘는 값은 요청서가 비운다")
        self.assertEqual(aa._fit("월 3~5 회", hint=True), "월 3~5 회")
        self.assertEqual(aa._fit("월 3~5 회"), "월 3 5 회")

    def test_no_text_of_the_post_the_request_or_the_answer_is_in_a_repr_or_an_error(self):
        out = RIG.prepare("auto", ask="공손하게 써 주세요")
        for value in (out["request"], out["card"]["report"], RIG.provider, aa.ReportHandle):
            self.assertNotIn(RIG.short[:10], repr(value))
            self.assertNotIn("공손하게", repr(value))
            self.assertNotIn(out["preview"]["text"][:30], repr(value))
        self.assertRegex(repr(out["request"]), r"^RequestHandle\(round=1, chars=\d+\)$")
        inputs = aa._inputs_of(RIG.snapshot())
        self.assertEqual(repr(inputs), "_Inputs(kind=naver)")
        with self.assertRaises(ValueError) as caught:
            aa._inputs_of({"kind": RIG.short})
        self.assertNotIn(RIG.short[:10], str(caught.exception))

    def test_the_whole_copy_path_and_the_direct_path_make_no_outside_call(self):
        assistant = ap.FakeAssistant("ok")
        provider = RIG.provider_with(assistant)
        with og.Tripwire() as wire:
            card = provider.assess({"snapshot": RIG.snapshot()}, SAFE, NEVER)
            out = provider.prepare({"snapshot": RIG.snapshot(), "mode": "auto", "ask": "", "round": 1, "report": card["report"], "blocked": ()}, SAFE, NEVER)
            handle = out["request"]
            provider.recheck({"request": handle}, SAFE, NEVER)
            provider.read({"request": handle, "text": ap.FakeAssistant("ok").ask(handle.request).text}, SAFE, NEVER)
            provider.ask({"request": handle}, SAFE, NEVER)
            provider.check_merged({"snapshot": RIG.snapshot()}, SAFE, NEVER)
            provider.summarize({"snapshot": RIG.snapshot(), "before": (RIG.title, RIG.short), "after": (RIG.title, RIG.full)}, SAFE, NEVER)
            provider.sync_ask("공손하게", SAFE, NEVER)
        self.assertEqual(wire.calls, [])

    def test_the_card_the_request_and_the_reading_write_nothing_on_disk(self):
        before = RIG.tree()
        card = RIG.assess()
        out = RIG.prepare("auto", report=card["report"])
        RIG.provider.read({"request": out["request"], "text": ap.FakeAssistant("ok").ask(out["request"].request).text}, SAFE, NEVER)
        RIG.provider.recheck({"request": out["request"]}, SAFE, NEVER)
        RIG.provider.check_merged({"snapshot": RIG.snapshot()}, SAFE, NEVER)
        RIG.provider.summarize({"snapshot": RIG.snapshot(), "before": (RIG.title, RIG.short), "after": (RIG.title, RIG.full)}, SAFE, NEVER)
        self.assertEqual(RIG.tree(), before)


if __name__ == "__main__":
    unittest.main()
