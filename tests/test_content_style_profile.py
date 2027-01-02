"""레퍼런스 문체 프로필 자동 추출과 초안 문체 검증(`content/style_profile.py`, 결정 D-1216)의 순수 층 시험 — 표준 라이브러리만 쓰고 파일·창·네트워크가 없다.

지키는 것:
  1) 여섯 가지 규칙 추출 — 인사말/예고 없음, 짧은 한 줄 호흡, 마침표 거의 없음, ㅎㅎ·ㅋㅋ 같은 리액션, 소제목·불릿 없음, 사진 1장당 글자 수·총 분량 목표.
  2) `tests/fixtures/style_profile_reference.json` 은 실제 레퍼런스 3편에서 규칙으로 뽑은 **숫자 스냅샷**이다(원문 없음) — 실측 숫자를 그대로 읽어 프로필이 만들어지고,
     같은 구조의 471자 합성 초안(실제 초안과 같은 결함: 인사·예고·AI 상투구·긴 문단·마침표·사진 10장)을 넣으면 분량 부족·인사말/예고·AI 상투구·긴 문단 호흡 이탈을 정확히 잡는다.
  3) 결과에는 원문 문장·낱말이 한 글자도 남지 않는다 — 숫자·참/거짓·None 과 고정 목록의 표현뿐이다.
  4) 경계 입력(빈 글·목록 아님·너무 많음·너무 김·사진 수 목록 어긋남)은 `ValueError`.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.content import style_profile as sp  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "style_profile_reference.json"

# 레퍼런스 블로그와 같은 구조로 새로 지은 합성 글 세 편(원문 아님) — 짧은 줄, 인사 없음, 리액션, 소제목·불릿 없음.
REF_A = """아침 일찍 동네 시장에 갔다가
배가 고파서 어디를 갈까 하다가
입구 옆 가게가 눈에 들어왔어요
자주 지나치던 곳이라 궁금했거든요
안으로 들어가 보니
자리가 넉넉하고 깔끔했어요
주문은 세트 메뉴로 했어요
국물이 시원하고 반찬도 좋았습니다
기다린 지 십 분쯤 되어서
음식이 금방 나왔습니다
양이 생각보다 많아서
다 먹고 나니 배가 불렀어요
옆자리 손님도 꽤 많았어요
다음에 근처에 오게 되면
다시 들러 보고 싶어요 ㅎㅎ
(직접 돈을 내고 먹은 후기입니다)"""
REF_B = """아이를 키우다 보니
집에서만 놀기에는 힘이 들어서
가끔 실내 놀이터를 찾아요
집 근처에 새로 생긴 곳이 있어서
주말 아침에 다녀왔습니다
입장료는 아이와 어른을 합쳐
이만 원 정도였어요
공놀이 공간과 블록 놀이방이
따로 나뉘어 있어서 좋았어요
사람이 많았지만 자리는 여유 있었습니다
중간에 물과 간식을 먹이고
두 시간 가까이 놀았습니다
집에 와서는 바로 잠들었어요 ㅋㅋ
다음에는 평일에 한 번 더 가 보려고요 :)"""
REF_C = """가을이 되니 바람이 시원해서
오랜만에 가까운 공원으로
아이와 산책을 다녀왔어요
집에서 걸어서 십오 분 거리라
부담 없이 다녀오기 좋더라구요
돗자리를 펴고 앉아서
준비해 간 김밥을 먹었습니다
아이는 낙엽을 줍고 뛰어놀다가
한참 만에 웃으며 돌아왔어요
오후에는 사람이 조금 많았지만
그늘진 자리는 넓었습니다
해 질 무렵에 집으로 돌아와서
따뜻한 물로 씻기고 재웠어요
다음 주에도 또 가자고 했어요 ㅎㅎ
뭐야 이게 진짜 재밌나 봐요 >_<"""

# 실제 초안과 같은 결함 구조로 새로 지은 471자 합성 초안(원문 아님) — 인사·예고, 긴 문단 4개, 마침표, AI 상투구, 사진 10장.
DRAFT_BAD = """안녕하세요 :)
오늘은 집에서 함께 쓰는 어린이 장난감 노트북을 소개해 볼게요.

처음 열어 보면 아주 작은 노트북처럼 생겼는데 화면 옆에 귀여운 그림이 크게 붙어 있어서 아이가 금방 달려오더라고요. 자동차 모양 마우스까지 함께 있어서 책상에 올려두면 진짜 컴퓨터처럼 놀이가 시작돼요.

자판에는 모두 한글과 영어, 숫자가 같이 적혀 있어서 누르는 동안 글자를 자연스럽게 익히기 좋고 방향키와 스페이스바도 있어서 노트북 흉내를 내기에 딱이에요. 노래와 안전, 수학 버튼이 따로 나뉘어 있어서 그날그날 하고 싶은 놀이를 골라서 할 수 있어요. 버튼마다 소리도 조금씩 다르게 들려요.

접어서 보관할 수 있고 크기도 부담스럽지 않아서 거실 테이블이나 아이 방에서 꺼내 쓰기 편해요. 화면이 꺼져 있어도 그림과 버튼만으로 충분히 재미있어 보이더라고요.

이런 장난감을 고민 중이라면 놀이와 공부를 함께 챙길 수 있는 이 노트북도 한 번 살펴보세요."""

# 레퍼런스와 같은 호흡으로 쓴 합성 초안(경고가 하나도 없어야 한다) — 사진 10장 자리마다 문단을 나눈 10덩어리, 덩어리마다 99~152자, 짧은 줄, 마침표 없음, 리액션.
GOOD_BLOCKS = (
    ("주말 아침에 아이와 함께", "집 근처 문구점에 갔다가", "작은 장난감 노트북을 봤어요", "가격은 만 원 조금 넘었고", "색이 알록달록해서 눈에 띄더라고요", "매장 직원에게 물어보니 재고가 있더라구요", "이 정도면 괜찮은 가격일까요?"),
    ("집에 와서 상자를 열어 보니", "작은 노트북 모양 그대로였어요", "자판에는 한글과 영어가", "숫자와 함께 적혀 있었습니다", "아이가 눌러 보더니 신나서", "한참 동안 버튼을 눌렀어요", "생각보다 가벼워서 마음에 들었어요"),
    ("소리도 조금씩 달랐는데", "노래 버튼이 제일 좋았나 봐요 ㅎㅎ", "방향키와 스페이스바도 있어서", "노트북 흉내를 내면서 놀았어요", "마우스는 자동차 모양이라", "아이가 직접 달라고 했어요"),
    ("접어서 보관할 수 있어서", "거실 테이블에 올려두었습니다", "화면이 꺼져 있을 때도", "그림과 버튼만으로 잘 놀았어요", "오후 내내 가지고 놀더니", "저녁에는 스스로 잠들었습니다"),
    ("가격과 버튼 소리는 직접 확인했고", "무게는 아직 재 보지 않았어요", "상자 안에는 본체와 마우스가", "함께 들어 있었습니다", "설명서는 그림이 커서 보기 편했어요", "어른이 읽어 주면 금방 이해했어요"),
    ("이틀째도 꺼내서 놀더니", "버튼을 혼자 찾아 누르더라구요", "옆에서 지켜보니 귀여웠어요", "소리가 크지 않아서 좋았습니다", "저녁 시간에도 부담이 없었어요", "가족들도 괜찮다고 했어요"),
    ("책상 위에 두면 자리를 많이", "차지하지 않아서 좋습니다", "아이 방 책상에 놓아두었어요", "정리할 때도 접어서 넣으면 돼요", "접는 방법은 어렵지 않았습니다", "아이가 스스로 접기도 했어요"),
    ("단점도 하나 있었는데", "버튼 소리가 조금 작더라구요", "조용한 곳에서는 괜찮았습니다", "그래도 아이는 잘 들었나 봐요", "여러 번 다시 눌러 보더라고요", "크게 신경 쓰이지는 않았어요"),
    ("다음에는 사진도 남기려고요 ㅋㅋ", "이번에는 글로만 적어 두었어요", "아이가 웃는 모습을 찍으면", "나중에 보기에도 좋을 것 같아요", "할머니 댁에도 하나 사 가려고요", "주말에 같이 가 보기로 했습니다"),
    ("지금도 잘 가지고 놀아요 :)", "비슷한 장난감을 찾고 있다면", "가격과 크기부터 확인해 보세요", "집에서 쓸 자리를 먼저 정하면", "고르기가 조금 쉬워집니다", "참고가 되었다면 다행이에요"),
)


def _draft_good():
    """합성 좋은 초안 — 빈 줄로 나뉜 10덩어리(사진 10장 자리), 마침표 없음, ㅎㅎ·ㅋㅋ·:) 리액션."""
    return "\n\n".join("\n".join(block) for block in GOOD_BLOCKS)


def real_profile():
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return sp.StyleProfile.from_dict(raw["profile"])


class ExtractTest(unittest.TestCase):
    def test_six_rules_are_extracted_from_reference_like_posts(self):
        profile = sp.extract_style_profile([REF_A, REF_B, REF_C], photo_counts=[4, 6, 5])
        self.assertEqual(profile.texts, 3)
        self.assertFalse(profile.has_greeting)                                   # 인사말 없음
        self.assertFalse(profile.has_intro_preview)                              # 예고 없음
        self.assertEqual(profile.lines, 45)
        self.assertEqual(profile.median_line_no_space, 12)                       # 짧은 한 줄 호흡
        self.assertEqual(profile.median_line_spaced, profile.median_line_spaced)
        self.assertGreater(profile.short_line_ratio, 0.9)
        self.assertEqual(profile.long_lines, 0)
        self.assertEqual(profile.period_lines, 0)                                # 마침표 거의 없음
        self.assertEqual(profile.period_ratio, 0)
        endings = dict(profile.endings)
        self.assertEqual(profile.endings[0][0], "어요")
        self.assertGreater(endings.get("어요", 0), 0)
        self.assertGreater(endings.get("습니다", 0), 0)
        tokens = dict(profile.reactions)                                          # ㅎㅎ·ㅋㅋ·>_<·:) 리액션
        self.assertEqual((tokens.get("ㅎㅎ"), tokens.get("ㅋㅋ"), tokens.get(">_<"), tokens.get(":)")), (2, 1, 1, 1))
        self.assertEqual(profile.parentheses, 1)
        self.assertFalse(profile.uses_headings)                                   # 소제목·불릿 없음
        self.assertFalse(profile.uses_bullets)
        self.assertEqual((profile.chars_min, profile.chars_max), (230, 252))      # 총 본문 목표 분량
        self.assertEqual((profile.photos_min, profile.photos_max), (4, 6))
        self.assertTrue(profile.chars_per_photo_min <= profile.chars_per_photo_max)
        self.assertTrue(profile.photo_paragraph_split)                            # 사진 자리마다 줄 덩어리
        self.assertEqual(profile.banned_phrases, sp.DEFAULT_BANNED_PHRASES)       # 레퍼런스에 없는 금지 상투구

    def test_markdown_headings_bullets_and_periods_are_seen(self):
        text = "안녕하세요 반갑습니다\n\n# 소제목\n\n- 항목 하나\n- 항목 둘\n\n오늘은 새로운 제품을 소개해 볼게요."
        profile = sp.extract_style_profile([text])
        self.assertTrue(profile.uses_headings)
        self.assertTrue(profile.uses_bullets)
        self.assertGreater(profile.period_lines, 0)
        self.assertTrue(profile.has_greeting)
        self.assertTrue(profile.has_intro_preview)

    def test_without_photo_counts_photo_fields_are_unknown(self):
        profile = sp.extract_style_profile([REF_A, REF_B])
        self.assertIsNone(profile.chars_per_photo_min)
        self.assertIsNone(profile.chars_per_photo_max)
        self.assertIsNone(profile.photos_min)
        self.assertIsNone(profile.photo_paragraph_split)

    def test_no_original_words_survive_in_the_profile(self):
        text = "표지낱말하나가 여기 있습니다\n표지낱말둘도 같이 있습니다\nㅎㅎ"
        profile = sp.extract_style_profile([text, text])
        shown = repr(profile) + json.dumps(profile.to_dict(), ensure_ascii=False)
        self.assertNotIn("표지낱말", shown)
        self.assertNotIn("여기", shown)
        self.assertEqual(sp.StyleProfile.from_dict(profile.to_dict()), profile)

    def test_rejects_bad_input(self):
        for texts in ([], [REF_A] * (sp.MAX_TEXTS + 1), 5, [5], ["가" * 100_001]):
            with self.subTest(texts=str(texts)[:30]):
                with self.assertRaises(ValueError):
                    sp.extract_style_profile(texts)
        for photos in ([1], [-1]):
            with self.subTest(photos=photos):
                with self.assertRaises(ValueError):
                    sp.extract_style_profile([REF_A, REF_B], photo_counts=photos)
        with self.assertRaises(ValueError):
            sp.StyleProfile.from_dict({"texts": 1})
        broken = sp.extract_style_profile([REF_A]).to_dict()
        broken["lines"] = -1
        with self.assertRaises(ValueError):
            sp.StyleProfile.from_dict(broken)


class RealSnapshotTest(unittest.TestCase):
    """실제 레퍼런스 3편에서 뽑은 숫자 스냅샷(원문 없음)으로 문체 검증기를 실측 조건에서 확인한다."""

    def test_real_reference_numbers(self):
        profile = real_profile()
        self.assertEqual(profile.texts, 3)
        self.assertFalse(profile.has_greeting)
        self.assertFalse(profile.has_intro_preview)
        self.assertEqual(profile.lines, 249)
        self.assertEqual(profile.median_line_no_space, 12)
        self.assertEqual(profile.long_lines, 0)
        self.assertEqual(profile.period_lines, 0)
        self.assertEqual(profile.short_lines, 244)
        self.assertFalse(profile.uses_headings)
        self.assertFalse(profile.uses_bullets)
        self.assertEqual((profile.chars_min, profile.chars_max), (890, 1829))
        self.assertEqual((profile.chars_per_photo_min, profile.chars_per_photo_max), (99, 152))
        self.assertEqual((profile.photos_min, profile.photos_max), (9, 13))
        self.assertTrue(profile.photo_paragraph_split)
        self.assertGreater(profile.laugh_count, 0)
        for phrase in ("소개해 볼게요", "한 번 살펴보세요", "살펴보세요", "고민 중이라면", "추천드려요", "함께 챙길 수 있는"):
            self.assertIn(phrase, profile.banned_phrases)
        raw = FIXTURE.read_text(encoding="utf-8")
        self.assertNotIn("blog.naver", raw)
        self.assertNotIn("postViewArea", raw)

    def test_the_471_char_draft_triggers_the_real_warnings_and_three_advice_lines(self):
        self.assertEqual(len(DRAFT_BAD), 471)
        check = sp.check_draft_style(DRAFT_BAD, real_profile(), photo_count=10)
        self.assertFalse(check.ok)
        self.assertEqual(set(check.codes), {"greeting", "intro_preview", "banned_phrase", "length_short", "line_breath", "period",
                                            "reactions", "asides", "photo_pace_low", "photo_split"})
        texts = {item.code: item.text for item in check.warnings}
        self.assertIn("471자", texts["length_short"])
        self.assertIn("890~1,829자", texts["length_short"])
        for phrase in ("소개해 볼게요", "한 번 살펴보세요", "고민 중이라면", "함께 챙길 수 있는"):
            self.assertIn(phrase, texts["banned_phrase"])
        self.assertIn("60자 넘는 줄 3개", texts["line_breath"])
        self.assertIn("5/6줄", texts["period"])
        self.assertIn("47자", texts["photo_pace_low"])
        self.assertIn("6줄뿐", texts["photo_split"])
        self.assertIn("문단 구획", texts["photo_split"])
        self.assertEqual(len(check.advice), 3)
        self.assertIn("인사말·예고·AI 상투구", check.advice[0])
        self.assertIn("890~1,829자", check.advice[1])
        self.assertEqual(check.advice[2], sp.FACT_NOTE)                          # 미확인 사실 원칙이 늘 마지막 줄에 남는다
        self.assertIn("내돈내산", sp.FACT_NOTE)

    def test_without_photo_count_photo_warnings_are_skipped(self):
        check = sp.check_draft_style(DRAFT_BAD, real_profile())
        self.assertNotIn("photo_pace_low", check.codes)
        self.assertNotIn("photo_split", check.codes)
        self.assertIn("length_short", check.codes)

    def test_no_draft_words_are_repeated_in_the_warnings(self):
        check = sp.check_draft_style(DRAFT_BAD, real_profile(), photo_count=10)
        shown = json.dumps(check.to_dict(), ensure_ascii=False)
        for word in ("장난감 노트북", "마우스", "자판", "소리도"):
            self.assertNotIn(word, shown, "초안의 낱말은 경고에 담지 않는다")

    def test_a_reference_style_draft_has_no_warnings(self):
        good = _draft_good()
        check = sp.check_draft_style(good, real_profile(), photo_count=10)
        self.assertEqual(check.codes, ())
        self.assertTrue(check.ok)
        self.assertEqual(check.advice, (sp.VERDICT_OK, sp.FACT_NOTE))

    def test_empty_draft_is_one_warning(self):
        check = sp.check_draft_style("   ", real_profile())
        self.assertEqual(check.codes, ("empty",))
        self.assertEqual(check.advice, (sp.FACT_NOTE,))

    def test_rejects_bad_arguments(self):
        profile = real_profile()
        with self.assertRaises(ValueError):
            sp.check_draft_style(None, profile)
        with self.assertRaises(ValueError):
            sp.check_draft_style("글", {"texts": 1})
        with self.assertRaises(ValueError):
            sp.check_draft_style("글", profile, photo_count=-1)


# 문체 프로필과 같은 구조의 합성 참고 글 — 빈 줄이 없고 사진 1장마다 두 줄 이상(줄 수 ≥ 2×사진 수).
REF_FLAT_A = """아침 일찍 동네 시장에 갔다가
배가 고파서 어디를 갈까 하다가
입구 옆 가게가 눈에 들어왔어요
자주 지나치던 곳이라 궁금했거든요
안으로 들어가 보니
자리가 넉넉하고 깔끔했어요
주문은 세트 메뉴로 했어요
국물이 시원하고 반찬도 좋았습니다"""
REF_FLAT_B = """아이를 키우다 보니
집에서만 놀기에는 힘이 들어서
가끔 실내 놀이터를 찾아요
집 근처에 새로 생긴 곳이 있어서
주말 아침에 다녀왔습니다
입장료는 아이와 어른을 합쳐
이만 원 정도였어요
공놀이 공간과 블록 놀이방이
따로 나뉘어 있어서 좋았어요
사람이 많았지만 자리는 여유 있었습니다"""


class SafetyNetTest(unittest.TestCase):
    """PR #202 후속 — 사진 문단 구획 판정 통일과 품질 안전망 두 가지(미완성 마지막 줄·한글 숫자 풀어쓰기)."""

    def test_photo_split_uses_one_rule_for_references_and_drafts(self):
        profile = sp.extract_style_profile([REF_FLAT_A, REF_FLAT_B], photo_counts=[4, 5])
        self.assertTrue(profile.photo_paragraph_split)
        for text, count in ((REF_FLAT_A, 4), (REF_FLAT_B, 5)):     # 빈 줄이 없어도 줄 수가 사진 수×2 이상이면 통과
            self.assertNotIn("photo_split", sp.check_draft_style(text, profile, photo_count=count).codes)
        short = "가" * 100 + "\n" + "\n".join(["가" * 100] * 9)      # 10줄 · 사진 10장 → 10 < 20
        check = sp.check_draft_style(short, real_profile(), photo_count=10)
        self.assertIn("photo_split", check.codes)
        self.assertNotIn("length_short", check.codes)
        self.assertNotIn("length_long", check.codes)
        self.assertIn("사진 자리마다 문단을 나눠 보세요.", check.advice)
        self.assertFalse(any("늘려 보세요" in line for line in check.advice), "photo_split 만 걸렸는데 분량을 늘리라고 하지 않는다")

    def test_trailing_incomplete_endings_are_caught(self):
        profile = real_profile()
        for tail in ("타요 컴퓨터 고민 중이면", "칫솔 일곱 개도 교체 주기 맞춰", "아침 일찍 해서", "문을 열었는데", "바람이 부는데",
                     "노래를 들으며", "밥을 먹으면서", "기다리지만", "사과거나", "사러 가려고", "집에서"):
            with self.subTest(tail=tail):
                check = sp.check_draft_style("첫 줄입니다\n" + tail, profile)
                self.assertIn("trailing_incomplete", check.codes)
        check = sp.check_draft_style("첫 줄입니다\n타요 컴퓨터 고민 중이면", profile)
        texts = {item.code: item.text for item in check.warnings}
        self.assertIn("끊겼어요", texts["trailing_incomplete"])
        self.assertNotIn("고민", texts["trailing_incomplete"], "초안 낱말을 경고에 담지 않는다")
        self.assertIn("마지막 줄이 끊기지 않게 문장을 끝까지 마무리하세요.", check.advice)

    def test_complete_endings_and_reactions_pass(self):
        profile = real_profile()
        for tail in ("좋아요", "했습니다", "그렇죠", "그렇네", "갈까", "맞아", "좋아해", "안 돼", "정말!", "괜찮아?", "끝.",
                     "좋아~", "재밌어 ㅎㅎ", "웃겨 ㅋㅋ", "슬퍼 ㅠㅠ", "고마워 :)", "멋져 ^^", "히히", "귀여워 >_<", "제품 화면"):
            with self.subTest(tail=tail):
                check = sp.check_draft_style("첫 줄입니다\n" + tail, profile)
                self.assertNotIn("trailing_incomplete", check.codes)

    def test_korean_numeral_spelling_is_caught(self):
        draft = "\n".join(("치약은 예꼬맘 삼 단계", "천 피피엠이라고 적혀 있고", "육십 그램이라", "유통기한은 이천이십구년", "십일월 사 일까지",
                           "단계는 영 세에서 두 세용", "일곱 개입에 내열 팔십 도", "백 프로 비건 이십일 종", "다섯 박스에 세 달마다", "네 개가 들어 있어요"))
        check = sp.check_draft_style(draft, real_profile())
        texts = {item.code: item.text for item in check.warnings}
        self.assertIn("korean_numeral_spelling", texts)
        self.assertIn("아라비아 숫자·단위 표기(예: 3단계, 1000ppm, 60g)로 바꾸면 읽기 편해요.", check.advice)
        self.assertNotIn("단계", texts["korean_numeral_spelling"], "초안 낱말을 경고에 담지 않는다")

    def test_korean_numeral_spelling_needs_two_spots_or_an_attached_number(self):
        profile = real_profile()
        self.assertNotIn("korean_numeral_spelling", sp.check_draft_style("한 달 지났어요", profile).codes)       # 1곳(띄어 씀)은 넘긴다
        self.assertIn("korean_numeral_spelling", sp.check_draft_style("한 달 지나고 두 달 지났어요", profile).codes)   # 2곳 이상
        self.assertIn("korean_numeral_spelling", sp.check_draft_style("이천이십구년에 살게요", profile).codes)     # 붙어 쓴 두 글자 숫자
        false_alarm = "이번 주에 한쪽에는 구분이 있고 7천원을 냈어요. 아이도 좋아해요"
        self.assertNotIn("korean_numeral_spelling", sp.check_draft_style(false_alarm, profile).codes)


if __name__ == "__main__":
    unittest.main()
