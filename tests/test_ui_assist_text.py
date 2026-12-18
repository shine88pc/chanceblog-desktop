"""AI 글쓰기 길 화면 문구 시험 — `ui/core/assist_text.py` (AI-1c, 설계서 K-5). Qt 가 없다.

지키는 것:
  · 문구 표 `ASSIST_T` 의 열쇠는 정해 둔 목록과 **정확히 같다**(빠진 문구도 남는 문구도 없다) — 모든 열쇠가 `assist_` 로 시작하고, 화면 문구 표 `text.T` 에 글자 그대로 합쳐져 있으며 다른 표의 열쇠와 겹치지 않는다.
  · 모든 문구가 화면 문구 표의 규칙을 지킨다: 결과를 약속하는 말(`text.FORBIDDEN`)·영문 오류 코드·예외 글·물결표·웹 주소·표시 문자가 없고, 점수·등급·합격 같은 판정 말과 개발 용어가 없다.
  · 'AI' 를 말하는 문구는 허용 목록에 있는 것뿐이다 — AI 는 `보완하기`·`추가 보완` 단추를 눌렀을 때만 돈다(K-5)는 약속과 어긋나는 문구를 막는다. 스스로 한다는 말·보낸다는 말은 열쇠 단위로만 허용한다.
  · 글 문장은 요청서에 들어가지 않는다 — 어떤 문구도 '글의 일부' 류 낱말을 쓰지 않는다(`NoPartOfThePostTest` 와 같은 틀로 모든 문구를 훑는다).
  · 표시용 별칭(`DISPLAY_ALIASES`)은 요청서 재료 이름·칸 이름에 남은 '관문' 낱말을 **전부** 덮고, 요청서·문장표(AI-1b)는 바뀌지 않는다.
  · 소스는 순수하다 — Qt·화면 문구 표·`service`·`assist`·`content`·시계·파일·접속이 없다. 체크박스 이름표는 이 단계에 없다(화면에 얹는 단계에서 더한다).
모든 글은 지어낸 예시다.
"""
import ast
import importlib
import re
import unittest
from pathlib import Path

from chanceblog_desktop.assist import messages, request
from chanceblog_desktop.ui.core import assist_text as at
from chanceblog_desktop.ui.core import quality_text, text

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "assist_text.py"
TILDE = chr(0x7E)
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
PARTICLE_AFTER_SLOT = re.compile("[}]([’”']?)( ?)(으로|로|은|는|이|가|을|를|과|와|이나|나|이라|라|이에요|예요)(?![가-힣])")      # `test_content_l5_wording` 과 같다

EXPECTED_KEYS = (
    "assist_check_label", "assist_check_hint", "assist_mode_label", "assist_mode_hint", "assist_ask_label", "assist_ask_hint", "assist_ask_warn", "assist_ask_count",
    "assist_card_title", "assist_card_open", "assist_card_close", "assist_recheck",
    "assist_summary_some", "assist_summary_none", "assist_summary_unknown", "assist_checking", "assist_check_stale", "assist_check_failed",
    "assist_reduce_only", "assist_not_wired", "assist_nothing_fixable",
    "assist_preview_title", "assist_preview_open", "assist_preview_close", "assist_preview_included", "assist_preview_excluded", "assist_preview_check", "assist_terms",
    "assist_copied", "assist_copy_failed", "assist_paste_label", "assist_paste_read", "assist_calling",
    "assist_left_title", "assist_right_title", "assist_original_open", "assist_original_close", "assist_pick", "assist_pick_blocked",
    "assist_tag_added", "assist_tag_new", "assist_tag_before", "assist_tag_proposal", "assist_folded_line",
    "assist_use", "assist_use_none", "assist_stale", "assist_applied", "assist_undone", "assist_badge", "assist_undo_hint",
    "assist_undo_confirm_title", "assist_undo_confirm_body", "assist_save_confirm_title",
    "assist_block_markup", "assist_block_secret", "assist_merge_nowhere", "assist_unsupported_kind",
    "assist_merge_conflict", "assist_cancel", "assist_preparing", "assist_applying", "assist_locked",           # 보드 컨트롤러(WIP 3)가 더한 다섯 — 지시서 초안 목록에 없던 말(충돌·취소·진행 둘·잠김)
    "assist_locked_post",                                                                                      # 글 고치기 호스트(WIP 8)가 더한 하나 — 잠김 문장의 짝(저장하는 중·제목이 칸에 들어가지 않는 경우)
    "assist_name_blocked",
    "assist_tone_label", "assist_tone_none", "assist_tone_hint", "assist_tone_empty", "assist_tone_broken",   # 말투 프로필 고르기(D-1173)                                                                                     # 어댑터(WIP 13, 독립 검증 S 의 G3)가 더한 하나 — 이름 칸 점검에 걸린 거절 문장(위치가 없는 걸림이라 문장표의 '종류와 위치만 알려 드려요' 를 대신한다)
)

# 이름표·단추 글·틀(마침표로 끝나지 않는다) — 나머지는 모두 문장(마침표로 끝난다)
LABELS = {
    "assist_check_label", "assist_mode_label", "assist_tone_label", "assist_tone_none", "assist_ask_label", "assist_card_title", "assist_card_open", "assist_card_close", "assist_recheck", "assist_preview_title", "assist_preview_open", "assist_preview_close",
    "assist_preview_included", "assist_preview_excluded", "assist_preview_check", "assist_paste_label", "assist_paste_read", "assist_calling", "assist_left_title", "assist_right_title",
    "assist_original_open", "assist_original_close", "assist_pick", "assist_pick_blocked", "assist_tag_added", "assist_tag_new", "assist_tag_before", "assist_tag_proposal", "assist_folded_line",
    "assist_use", "assist_badge", "assist_undo_confirm_title", "assist_save_confirm_title", "assist_cancel",
}
SLOTS = {"assist_ask_count": {"count", "limit"}, "assist_summary_some": {"count"}, "assist_summary_unknown": {"count"}, "assist_preview_included": {"names"}, "assist_preview_excluded": {"names"},
         "assist_calling": {"seconds"}, "assist_tag_proposal": {"number"}, "assist_folded_line": {"count"}, "assist_name_blocked": {"names"}}


class TableTest(unittest.TestCase):
    def test_the_keys_are_exactly_the_decided_ones_and_all_start_with_assist(self):
        self.assertEqual(sorted(at.ASSIST_T), sorted(EXPECTED_KEYS))
        self.assertEqual(len(EXPECTED_KEYS), len(set(EXPECTED_KEYS)))
        self.assertTrue(all(key.startswith("assist_") for key in at.ASSIST_T))
        self.assertTrue(LABELS <= set(at.ASSIST_T))
        self.assertTrue(set(SLOTS) <= set(at.ASSIST_T))

    def test_the_checkbox_name_is_in_this_table_and_the_result_title_that_already_exists_elsewhere_is_not_made_again(self):
        """체크박스 이름표(`assist_check_label`)는 화면을 얹은 단계(WIP 5)에서 처음 소스에 들어왔다 — 이 표의 한 곳에만 적는다. 결과 제목은 점검표 쪽 요약 제목(`quality_summary_title_some`)을 그대로 쓴다."""
        self.assertEqual(at.ASSIST_T["assist_check_label"], "AI 자동 보완")
        self.assertNotIn("assist_result_title", at.ASSIST_T)
        self.assertEqual(quality_text.QUALITY_T["quality_summary_title_some"], "이런 부분이 보완됐어요")

    def test_the_table_is_merged_into_the_shared_screen_table_without_changing_a_phrase_or_colliding(self):
        for key, value in at.ASSIST_T.items():
            self.assertEqual(text.T[key], value, key)
        for key, value in quality_text.QUALITY_T.items():           # 점검표 문구도 같은 자리에 그대로 있다(합치는 순서가 서로를 덮어쓰지 않았다)
            self.assertEqual(text.T[key], value, key)
        self.assertEqual(set(at.ASSIST_T) & set(quality_text.QUALITY_T), set())
        others = {key for key in text.T if key.startswith("assist_")} - set(at.ASSIST_T)
        self.assertEqual(others, set(), "다른 문구 표가 assist_ 열쇠를 만들었다")
        self.assertEqual({key for key in text.T if key.startswith("quality_")} - set(quality_text.QUALITY_T), set())

    def test_every_phrase_is_plain_text_without_promise_words_error_codes_tildes_or_web_addresses(self):
        for key, value in at.ASSIST_T.items():
            with self.subTest(key=key):
                self.assertIsInstance(value, str)
                self.assertTrue(value)
                self.assertEqual(value, value.strip())
                self.assertNotIn("  ", value)
                self.assertNotRegex(value, r"[\n\r\t]")
                self.assertNotRegex(value, r"[<>`*_#|\\]")                 # 표시 문자·마크다운·HTML 글자가 없다(화면은 날 글자로 보인다)
                for word in text.FORBIDDEN:
                    self.assertNotIn(word, value)
                self.assertNotRegex(value, r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
                self.assertNotRegex(value, r"Traceback|Exception|Error\b")
                self.assertNotIn(TILDE, value)
                self.assertNotRegex(value, r"(?i)(https?|ftp)://|www[.]")
                self.assertRegex(value, "[가-힣]")

    def test_there_is_no_verdict_word_and_no_developer_word(self):
        verdicts = ("점수", "등급", "합격", "불합격", "탈락", "신뢰도", "수준이", "좋은 글", "나쁜 글", "진단", "성향", "추천", "우수", "미달")
        developer = ("함수", "변수", "정규식", "정규 표현", "알고리즘", "파이썬", "예외", "모듈", "에러", "디버그", "서버", "API", "관문", "토큰", "프롬프트 엔지니어링")
        for key, value in at.ASSIST_T.items():
            for word in (*verdicts, *developer):
                self.assertNotIn(word, value, f"{key}: {word}")

    AI_ALIASES = ("AI", "인공지능", "에이아이", "챗봇", "GPT", "Claude", "클로드", "Gemini", "제미나이")
    ALLOWED_AI_PHRASES = {      # AI 를 가리키는 문구 전부 — AI 가 무엇을 하나(누를 때만)·무엇을 안 하나·무엇이 되돌려지나만 말한다(스스로 한다는 약속이 아니다)
        "assist_check_label": "AI 자동 보완",            # 체크박스 이름표(설계서 D-1109 가 정한 글) — 켜 두는 설정의 이름이고 AI 를 부르는 시점은 `보완하기` 를 누를 때뿐이다(바로 아래 안내 줄이 말한다)
        "assist_check_hint": "켜 두어도 보완하기를 누를 때만 AI 를 써요.",
        "assist_reduce_only": "줄이기만 하면 풀려요. AI 는 더하는 보완만 해요.",
        "assist_not_wired": "이 항목은 아직 이 화면에서 AI 로 보완하지 않아요.",
        "assist_nothing_fixable": "지금 AI 가 고칠 수 있는 부족한 곳은 없어요. 다른 부족한 곳은 위 점검에서 직접 고쳐 주세요.",
        "assist_preview_title": "AI 에게 이렇게 부탁해요",
        "assist_terms": "무료 AI 는 보낸 내용이 서비스 개선에 쓰이고 사람이 읽을 수 있어요. 개인 정보는 넣지 마세요.",
        "assist_copied": "복사했어요. 쓰는 AI 에 붙여 넣으세요.",
        "assist_paste_label": "AI 가 준 답을 여기에 붙여 넣으세요",
        "assist_calling": "AI 에게 부탁하는 중이에요… {seconds}초",
        "assist_applied": "AI 가 고친 곳을 글에 넣었어요. 마음에 들지 않으면 되돌리기를 눌러 주세요.",
        "assist_undone": "AI 반영 전 글로 되돌렸어요.",
        "assist_badge": "AI 반영함",
        "assist_undo_hint": "AI 반영 전으로 되돌려요. 저장하기 전까지만 할 수 있어요.",
        "assist_undo_confirm_body": "AI 를 반영한 뒤에 직접 고친 부분도 함께 사라져요.",
    }

    def test_a_phrase_that_names_the_ai_is_only_one_of_the_allowed_ones_never_a_promise_that_it_acts_by_itself(self):
        """K-5 — AI 는 `보완하기`·`추가 보완` 단추를 눌렀을 때만 돈다. 금칙 낱말 목록은 'AI 가 바로 채워요' 같은 약속을 못 잡으므로 거꾸로 막는다: AI 를 가리키는 문구는 허용 목록에 있는 것뿐이다."""
        found = {key: value for key, value in at.ASSIST_T.items() if any(alias in value for alias in self.AI_ALIASES)}
        self.assertEqual(set(found.items()) - set(self.ALLOWED_AI_PHRASES.items()), set(), "허용 목록에 없는 문구가 AI 를 말한다 — AI 가 스스로 일한다고 약속하는 문구가 아닌지 보고 목록에 올린다")
        self.assertEqual(set(self.ALLOWED_AI_PHRASES) - set(found), set(), "허용 목록의 문구가 AI 를 말하지 않게 바뀌었다 — 목록도 함께 고친다")

    PROMISES = ("자동으로", "알아서", "보내", "전송", "호출", "요청해", "업로드", "클라우드", "대신 써", "대신 고쳐", "바로", "즉시", "곧바로", "저절로", "스스로")
    ALLOWED_PROMISES = {"assist_ask_hint": ("자동으로",)}          # 프롬프트 칸을 비워 두면 '보완하기' 가 알아서 고르는 방식으로 보완한다는 설계서 C ③ 이 정한 글(AI 를 부르는 일은 아니다 — 그 단추를 누를 때만 쓰인다)

    def test_there_is_no_promise_to_act_by_itself_or_to_send_anything_except_the_one_decided_phrase(self):
        for key, value in at.ASSIST_T.items():
            for word in self.PROMISES:
                if word in self.ALLOWED_PROMISES.get(key, ()):
                    continue
                self.assertNotIn(word, value, f"{key}: {word}")
        self.assertIn("자동으로", at.ASSIST_T["assist_ask_hint"])

    def test_no_phrase_calls_a_part_of_the_post_what_the_request_sends(self):
        """승인은 요청서 내용이고 글 문장은 들어가지 않는다 — `NoPartOfThePostTest`(서비스 문구 시험)의 같은 틀로 모든 문구를 훑는다."""
        bad = importlib.import_module("test_service_ai_text").NoPartOfThePostTest.BAD
        for key, value in at.ASSIST_T.items():
            self.assertIsNone(bad.search(value), key)

    def test_sentences_end_with_a_period_and_the_short_labels_do_not(self):
        for key, value in at.ASSIST_T.items():
            with self.subTest(key=key):
                if key in LABELS:
                    self.assertFalse(value.endswith("."), value)
                else:
                    self.assertTrue(value.endswith("."), value)

    def test_the_phrases_are_short(self):
        for key, value in at.ASSIST_T.items():
            limit = 40 if key in LABELS and "{" not in value else 70 if "{" in value else 90
            self.assertLessEqual(len(value), limit, f"{key}: {len(value)}자")

    def test_the_placeholders_are_only_the_ones_each_template_takes_and_each_template_formats(self):
        for key, value in at.ASSIST_T.items():
            found = set(PLACEHOLDER.findall(value))
            self.assertEqual(found, SLOTS.get(key, set()), key)
            self.assertEqual(value.count("{"), len(found), key)
            self.assertEqual(value.count("}"), len(found), key)
            if found:
                filled = value.format(**{name: "3" for name in found})
                self.assertNotIn("{", filled)
                self.assertNotIn("}", filled)
            self.assertIsNone(PARTICLE_AFTER_SLOT.search(value), f"{key}: 값 바로 뒤에 받침으로 갈리는 조사가 있다")

    def test_the_decided_texts_are_spelled_exactly(self):
        decided = {
            "assist_check_label": "AI 자동 보완", "assist_check_hint": "켜 두어도 보완하기를 누를 때만 AI 를 써요.", "assist_mode_label": "보완 방식", "assist_ask_label": "프롬프트", "assist_ask_hint": "비워 두면 자동으로 보완해요.",
            "assist_ask_warn": "개인 정보나 글 문장은 적지 마세요.", "assist_ask_count": "{count}자 · {limit}자까지예요.", "assist_use": "이대로 사용", "assist_badge": "AI 반영함",
            "assist_left_title": "지금 글", "assist_right_title": "보완한 글", "assist_undo_confirm_title": "되돌릴까요?", "assist_save_confirm_title": "저장할까요?",
            "assist_paste_label": "AI 가 준 답을 여기에 붙여 넣으세요", "assist_paste_read": "답 읽기",
        }
        for key, value in decided.items():
            self.assertEqual(at.ASSIST_T[key], value, key)

    def test_the_secret_check_line_and_the_name_refusal_sentence_say_only_what_the_check_really_sees(self):
        """독립 검증 S 의 G6·G3·N1 — 미리 보기의 '비밀 점검' 줄은 점검이 **아는 모양**(전화·이메일·주민등록번호·키 모양·`C:\\…`·`/home/…`·이 PC 설정 폴더)만 본다는 한계를 말한다. 한정어 없이 '통과' 라고 하면 '비밀이 없다' 로 읽힌다
        (`~/…`·계좌번호·주소·말로 풀어 쓴 번호는 못 본다 — `docs/UI_INPUTS.md` T63). 이름 칸·소제목 칸도 같은 점검 모양이라 줄은 칸을 가르지 않고 모양만 말한다. '알아볼 수 있는 모양은 없었어요' 만으로는 사람 눈에 보이는 비밀(`~/…`·`C:Users\\hong`·띄어 쓴 메일·계좌번호)도 없다는 말로 읽힐 수 있어(N1) 줄이 '이 점검이 아는' 모양이라는 주체와 '다 아는 건 아니에요' 라는 한계를 함께 말한다(라벨 글자 수 상한 40자 안 — 독립 검증이 낸 42자 문장을 줄였다). 이름 칸 거절 문장은 칸 이름만 말하고 위치를 약속하지 않는다."""
        line = at.ASSIST_T["assist_preview_check"]
        self.assertEqual(line, "비밀 점검: 이 점검이 아는 모양은 없었어요(다 아는 건 아니에요)")
        self.assertIn("이 점검이 아는 모양", line, "누가 아는 모양인지(점검이 아는 모양만)를 말한다")
        self.assertTrue(line.endswith("(다 아는 건 아니에요)"), "모든 모양을 아는 것이 아니라는 한계를 줄 끝에서 밝힌다")
        self.assertLess(line.index("이 점검이 아는 모양"), line.index("없었어요"), "한정어가 '없었어요' 보다 앞에 온다")
        self.assertLessEqual(len(line), 40, "라벨 글자 수 상한")
        for word in ("통과", "안전", "깨끗", "문제없", "문제 없"):
            self.assertNotIn(word, line)
        refusal = at.ASSIST_T["assist_name_blocked"]
        for word in ("위치", "종류와", "곳 있어서"):
            self.assertNotIn(word, refusal, "이름 칸 걸림은 프롬프트 안의 자리가 없다 — 문장표의 위치 약속·개수 말투를 쓰지 않는다")
        self.assertTrue(refusal.startswith("{names}에 "))
        self.assertIn("요청서를 만들지 않았어요", refusal)

    def test_no_phrase_repeats_a_sentence_or_a_button_the_request_side_already_owns(self):
        """상황 문장 23개와 단추 이름은 `assist/messages.py`(AI-1b)가 가진다 — 화면 문구 표가 같은 글을 따로 만들지 않는다(어긋나 읽히는 일을 막는다)."""
        owned = {template for template, _actions, _code in messages._TABLE.values()} | set(messages.ACTIONS)
        self.assertEqual(set(at.ASSIST_T.values()) & owned, set())
        for key, value in at.ASSIST_T.items():
            for template, _actions, _code in messages._TABLE.values():
                self.assertNotEqual(value.rstrip("."), template.rstrip("."), key)


class DisplayAliasTest(unittest.TestCase):
    def gate_names(self):
        found = {name for name in request.MATERIAL_NAMES.values() if "관문" in name}
        found |= {name for name in messages._WHERE_NAMES.values() if "관문" in name}
        return found

    def test_the_aliases_cover_exactly_the_names_that_still_carry_the_word_gate(self):
        """요청서 재료 이름·칸 이름(AI-1b)에 '관문' 이 남아 있는 것은 별칭표가 모두 덮고, 별칭표에 남는 것은 없다 — 이름이 바뀌면 이 시험이 빨개져 별칭표를 함께 고치게 한다."""
        self.assertEqual(self.gate_names(), set(at.DISPLAY_ALIASES))
        self.assertEqual(self.gate_names(), {"관문에 걸린 이유의 이름", "관문에 걸린 이유"})

    def test_an_alias_is_a_plain_word_without_the_word_gate_and_does_not_promise_sending(self):
        for old, new in at.DISPLAY_ALIASES.items():
            self.assertNotIn("관문", new)
            self.assertNotEqual(old, new)
            for word in (*text.FORBIDDEN, "보내", "전송", "호출", "점수", "등급"):
                self.assertNotIn(word, new)

    def test_display_name_changes_only_the_listed_names_and_keeps_every_other_name_as_it_is(self):
        for old, new in at.DISPLAY_ALIASES.items():
            self.assertEqual(at.display_name(old), new)
        for name in (*request.MATERIAL_NAMES.values(), *messages._WHERE_NAMES.values(), "", "주제", "처음 보는 이름"):
            if name not in at.DISPLAY_ALIASES:
                self.assertEqual(at.display_name(name), name)

    def test_display_names_keeps_the_order_and_the_count(self):
        names = ("보완할 부분의 수치", "관문에 걸린 이유의 이름", "프롬프트", "관문에 걸린 이유")
        shown = at.display_names(names)
        self.assertIsInstance(shown, tuple)
        self.assertEqual(shown, ("보완할 부분의 수치", "앞 제안이 막힌 이유의 이름", "프롬프트", "앞 제안이 막힌 이유"))
        self.assertEqual(at.display_names(()), ())
        self.assertEqual(at.display_names(iter(names)), shown)

    def test_a_value_that_is_not_text_is_a_value_error_with_a_fixed_message(self):
        for bad in (None, 5, b"x", ("관문",), True, 3.5):
            with self.subTest(bad=repr(bad)[:12]):
                with self.assertRaises(ValueError) as caught:
                    at.display_name(bad)
                self.assertEqual(str(caught.exception), "이름은 글이어야 한다")
        with self.assertRaises(ValueError):
            at.display_names(("주제", 3))

    def test_the_request_side_texts_do_not_change(self):
        """별칭은 미리 보기 줄에만 쓴다 — 요청서 재료 이름과 칸 이름(AI-1b)은 그대로여야 하고(별칭 표가 그 이름을 열쇠로 쓴다), 요청서 글자는 이 모듈과 아무 상관이 없다."""
        self.assertEqual(request.MATERIAL_NAMES[request.MaterialKind.BLOCKED_KINDS], "관문에 걸린 이유의 이름")
        self.assertEqual(messages._WHERE_NAMES["blocked"], "관문에 걸린 이유")
        self.assertEqual(messages._WHERE_NAMES["blocked_kinds"], "관문에 걸린 이유")


class SourceTest(unittest.TestCase):
    def tree(self):
        return ast.parse(SOURCE.read_text(encoding="utf-8"))

    def test_the_source_is_pure_text_with_no_imports_beyond_the_future_marker(self):
        imports = []
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.Import):
                imports += [item.name for item in node.names]
            elif isinstance(node, ast.ImportFrom):
                imports.append(node.module or "")
        self.assertEqual(imports, ["__future__"])

    def string_constants(self):
        """(글, 독스트링인가) 목록 — 독스트링은 모듈·클래스·함수 본문 맨 앞의 글 상수 하나다."""
        tree = self.tree()
        docs = {id(node.body[0].value) for node in ast.walk(tree) if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
                and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str)}
        return [(node.value, id(node) in docs) for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]

    def test_the_checkbox_name_is_written_in_exactly_one_place_and_the_gate_word_only_as_an_alias_key(self):
        """체크박스 이름표는 화면을 얹은 단계에서 처음 소스에 들어갔다(문서 알람 — `built("AI-1c")`) — 문자열 상수로는 `assist_check_label` 의 값 한 곳뿐이고 독스트링에는 적지 않는다. '관문' 은 별칭표의 열쇠(요청서 쪽 이름)로만 적는다."""
        found = self.string_constants()
        self.assertTrue(found)
        spelled = [(value, is_doc) for value, is_doc in found if "AI 자동 보완" in value]
        self.assertEqual(spelled, [("AI 자동 보완", False)])
        for value, is_doc in found:
            if not is_doc and value not in at.DISPLAY_ALIASES:
                self.assertNotIn("관문", value)

    def test_the_alias_table_is_the_only_place_that_spells_the_old_names(self):
        spelled = [value for value, is_doc in self.string_constants() if not is_doc and "관문" in value]
        self.assertEqual(sorted(spelled), sorted(at.DISPLAY_ALIASES))

    def test_the_public_names_are_exactly_the_four_listed(self):
        self.assertEqual(sorted(at.__all__), ["ASSIST_T", "DISPLAY_ALIASES", "display_name", "display_names"])
        for name in at.__all__:
            self.assertTrue(hasattr(at, name))

    def test_the_source_has_no_name_that_the_closed_switch_tests_search_for(self):
        source = SOURCE.read_text(encoding="utf-8")
        for word in ("NET_AI_ASSIST", "ai_assist", "go(", "setHtml", "QTextBrowser", "QDesktopServices", "setOpenExternalLinks", "linkActivated", "check_ai_reply", "reply_gate"):
            self.assertNotIn(word, source)


if __name__ == "__main__":
    unittest.main()
