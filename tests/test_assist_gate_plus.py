"""AI-1b 가 AI-4 관문에 얹는 셋의 시험(결정 D-1118 ⑫) — 건강 효과 단정(막힘)·요청서에 없던 인용(막힘)·요청서에 없던 기관·사람 이름 같은 말(확인 권장). 네트워크·시크릿·Qt 없이 돈다.

지키는 것:
  1) **건강** = 앱의 판정기 `topics.safety.check_text` 를 글 조각(문장)마다 따로 그대로 부른다(새 낱말표 없음). 앱의 초안·복사 관문 `ui/core/drafts.review_health` 와 같은 조각(`draft_rules.health_units`)·같은 결과인지 견준다.
     단계가 중지(stop)이면 막힘, '근거 확인 필요'(evidence)이면 확인 권장(막지 않는다), 표시(mark)·일반(general)이면 걸림이 없다. 줄 바꿈으로 쪼갠 문장·인용은 라벨 없는 줄을 앞 줄에 이은 글로 한 번 더 본다.
  2) **인용**(곧은 따옴표·낫표·말을 옮기는 따옴표 `«»` `‹›` `„“` `〝〞`; 책·기사 제목 표시 `《》` `〈〉`·백틱·`>` 블록·콜론 발언은 읽지 않는다) = 따옴표 안 글이 요청서의 '재료' 칸(주제·키워드·소제목·사용자 사실·사용자 부탁 …)에 글자 그대로(NFKC·공백 접기·따옴표 모양 통일 뒤) 없으면 막힘. 공백을 뺀 10자 미만은 보지 않는다(경계 9·10·11).
  3) **이름** = 접미사 고정 표(기관 17·직함 13)에 걸린 말이 재료에 없을 때 '확인 권장' 만 — 막지 않는다. 표·오탐 예를 시험이 못박는다.
  4) AI-4 의 판정은 그대로이고 이 패키지의 걸림이 **더해질 뿐**이다(합치기 — 같은 걸림 하나로·막힘 먼저·위치 순·상한). AI-4 가 글을 읽지 않고 닫은 글에는 셋을 걸지 않는다. 판정이 터지면 막힘으로 닫는다.
  5) 이유 코드·사용자에게 보이는 글(이유 이름·걸림 이름)이 못박혀 있다. 결정적이고 입력 상한 안에서 선형 시간이다. 걸린 글은 어디에도 담기지 않는다.
"""
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.assist import messages as M  # noqa: E402
from chanceblog_desktop.assist import provider as P  # noqa: E402
from chanceblog_desktop.assist import reply as RP  # noqa: E402
from chanceblog_desktop.assist import request as R  # noqa: E402
from chanceblog_desktop.content import quality_rules as rules  # noqa: E402
from chanceblog_desktop.service.reply_gate import check_ai_reply  # noqa: E402
from chanceblog_desktop.topics import safety  # noqa: E402
from chanceblog_desktop.ui.core import draft_rules, drafts  # noqa: E402

HEADINGS = ("고르는 기준", "관리 방법")
P1 = "처음 고를 때는 사용하는 공간과 계절을 먼저 떠올려 보면 선택이 한결 쉬워져요. 식구마다 편안하게 느끼는 정도가 달라서 천천히 비교해 보는 것이 좋아요."
P2 = "관리할 때는 제품에 붙은 안내 문구를 먼저 확인하는 습관이 도움이 돼요. 세탁이나 건조는 제품마다 방법이 다르니 안내를 따르는 쪽이 안전해요."
FACT = "우리 집은 겨울에 난방을 아끼려고 이불을 두 겹 덮습니다"
QUOTE = "침구는 계절마다 바꿔 덮는 편이 좋다"                     # 재료에 없는 인용(공백을 뺀 15자 — 건강·이름 말이 없다)
HEALTH = "이 영양제를 먹으면 당뇨가 완치됩니다."
HEALTH2 = "이 차를 마시면 암이 치료됩니다."
GRAY = "하루 세 번 이 차를 마시면 혈압이 내려갑니다."             # 진짜 건강 단정이지만 앱의 판정기가 중지로 보지 않는다(판정기의 한계 — 같은 판정기를 쓰는 이 관문도 같다)
STOP_SENTENCES = (HEALTH, HEALTH2, "관절염에 효과가 있다고 알려져 있습니다.", "이 제품은 탈모를 확실하게 개선합니다.", "고혈압을 낫게 하는 비법입니다.", "먹기만 하면 불면증이 사라집니다.",
                  "하루 한 알로 관절 통증이 사라집니다.", "허리 통증을 완전히 없애 드립니다.", "이 차는 반드시 혈압을 낮춰 줍니다.")
JUDGE_FALSE_POSITIVE = "이 영양제는 확실히 포장이 예뻐요."           # 판정기의 오탐(제품명 + 단정 낱말) — 앱의 복사 관문도 막는다
CALM_SENTENCES = ("겨울철에는 이불을 자주 세탁하는 것이 좋아요.", "극세사 이불은 가볍고 따뜻해서 겨울에 많이 써요.", "환기를 자주 하면 실내 공기가 한결 산뜻해져요.", "보관하는 곳은 통풍이 잘 되고 습기가 적은 곳이 무난해요.")
EVIDENCE_SENTENCES = ("당뇨 환자를 위한 식단을 정리했어요.", "혈압이 걱정되는 분들이 많아요.", "비타민 C 는 면역력을 높여 줍니다.", "아토피가 심했는데 이 크림으로 모두 나았어요.")      # 판정기의 '근거 확인 필요' 단계 — 막지 않는다
GLUED_PAIR = ("혈압이 걱정되는 분들이 많아요.", "이 방석은 100% 만족을 드립니다.")      # 따로는 중지가 아닌데 한 덩어리로 넣으면 중지로 읽히는 두 문장
MARK_SENTENCE = "통증이 있으면 병원에서 진료를 받아 보세요."          # 판정기의 '표시만(mark)' 단계 — 걸림 없음
LIMIT_SENTENCE = "이 방석에 앉으면 디스크가 좋아집니다."              # 판정기가 '일반(general)' 으로 보는 단정 — 막지도 알리지도 못하는 알려진 한계(D-1118 ⑫ 라)
TITLE_TEXT = "겨울 이불 고르는 기준 열 가지"                           # 책·기사 제목 표시 안에 넣는 글(공백을 뺀 12자 — 인용으로 읽혔다면 재료에 없어 막혔을 글)
EXTRA_CODES = R.EXTRA_BLOCK_CODES + R.EXTRA_REVIEW_CODES


def make_info():
    return R.PostInfo(topic="겨울 이불 추천", keywords=("겨울 이불", "극세사"), sub_keywords=("보관", "세탁"), blog="네이버 블로그", audience="30대 직장인", tone="친근한 존댓말", post_type="정보형")


LENGTH = R.Improvement(R.IMP_LENGTH, metric="length_chars", measured=1420, target_low=1880, target_high=2600, add=460, paragraph_max=300, headings=HEADINGS)
INTRO = R.Improvement(R.IMP_INTRO, metric="intro_keyword")
TITLE = R.Improvement(R.IMP_TITLE, metric="title_count", count=3, title_max=40)


def make_request(*items, ask="", facts="", taboo=()):
    pieces = [make_info(), R.Structure(HEADINGS), R.Improvements(tuple(items or (LENGTH, INTRO)))]
    if ask:
        pieces.append(R.UserAsk(ask))
    if facts:
        pieces.append(R.UserFacts(facts))
    if taboo:
        pieces.append(R.Taboo(tuple(taboo)))
    result = R.build_request(pieces)
    assert isinstance(result, R.Request), getattr(result, "problems", None)
    return result


def blk(number, *lines):
    return "\n".join([f"[[보완 {number}]]", *lines, f"[[끝 {number}]]"])


def answer(*paras, heading=HEADINGS[0]):
    return blk(1, "소제목: " + heading, *["문단: " + para for para in paras])


def first(text, request):
    return RP.read_answer(text, request).proposals[0]


def codes(proposal, level=rules.VERDICT_BLOCK):
    return sorted({finding.code for finding in proposal.verdict.findings if finding.level == level})


def extras_of(proposal):
    return sorted({finding.code for finding in proposal.verdict.findings if finding.code in EXTRA_CODES})


def span_of(proposal, code):
    return [proposal.text[finding.start:finding.end] for finding in proposal.verdict.findings if finding.code == code]


def make_proposal(findings):
    """관문 판정을 직접 만들어 끼운 제안(이유 문장 시험용) — 글은 비어 있어도 된다."""
    verdict = rules.make_verdict(list(findings), 100, rules.REPLY_LIMIT_MAX)
    return RP.Proposal(1, R.IMP_LENGTH, "m", (), (), "글", verdict, RP.Cleaned(), (), False)


class Base(unittest.TestCase):
    request = None

    @classmethod
    def setUpClass(cls):
        cls.request = make_request()
        cls.facts_request = make_request(facts=FACT)


# ---- 건강 -------------------------------------------------------------------------------------------------------------------------------
class HealthTest(Base):
    def test_the_pieces_and_their_size_are_the_apps_own_health_units(self):
        self.assertEqual(RP.HEALTH_UNIT_MAX, draft_rules.HEALTH_UNIT_MAX)
        long_sentence = "겨울 이불은 가볍고 따뜻한 것이 좋아요 " * 40 + "끝."
        texts = ("", "한 문장이에요.", "첫째 문장이에요. 둘째 문장이에요!\n셋째 줄이에요?\n\n   \n넷째 줄", long_sentence, " ".join(STOP_SENTENCES + CALM_SENTENCES), "마침표 없는 줄\n3.5 도 소수점 문장이에요. 끝\r\n다음 줄")
        for text in texts:
            self.assertEqual(RP.health_pieces(text), draft_rules.health_units(text), repr(text[:30]))
        self.assertEqual(max(len(piece) for piece in RP.health_pieces(long_sentence)), RP.HEALTH_UNIT_MAX)         # 긴 문장은 400자씩 잘린다
        self.assertEqual(RP.health_pieces(None), ())
        self.assertEqual(RP.health_pieces(5), ())

    def test_each_piece_is_judged_by_the_apps_judge_and_agrees_with_the_apps_review(self):
        every = STOP_SENTENCES + (JUDGE_FALSE_POSITIVE, GRAY) + CALM_SENTENCES + EVIDENCE_SENTENCES + ("통증이 있으면 병원에서 진료를 받아 보세요.", "")
        for sentence in every:
            by_judge = safety.check_text([sentence]).stage == safety.STAGE_STOP
            by_app = drafts.review_health(("본문", (sentence,))).stage == draft_rules.HEALTH_STOP
            self.assertEqual(RP.health_stop(sentence), by_judge, sentence)
            self.assertEqual(RP.health_stop(sentence), by_app, sentence)
            self.assertEqual(RP.health_stage(sentence), safety.check_text([sentence]).stage, sentence)          # 단계는 판정기의 것 그대로다
        for sentence in STOP_SENTENCES + (JUDGE_FALSE_POSITIVE,):
            self.assertTrue(RP.health_stop(sentence), sentence)
        for sentence in (GRAY,) + CALM_SENTENCES + EVIDENCE_SENTENCES:
            self.assertFalse(RP.health_stop(sentence), sentence)              # '근거 확인 필요(evidence)' 단계는 막지 않는다 — 막는 것은 의료·효과 단정 위험(stop) 하나(evidence 는 아래 확인 권장으로 알린다)
        self.assertEqual({RP.health_stage(sentence) for sentence in STOP_SENTENCES + (JUDGE_FALSE_POSITIVE,)}, {safety.STAGE_STOP})
        self.assertEqual({RP.health_stage(sentence) for sentence in EVIDENCE_SENTENCES + (GRAY,)}, {safety.STAGE_EVIDENCE})      # 앱이 '근거를 확인해 주세요' 로 보이는 문장
        self.assertEqual({RP.health_stage(sentence) for sentence in CALM_SENTENCES + (LIMIT_SENTENCE,)}, {safety.STAGE_GENERAL})
        self.assertEqual(RP.health_stage(MARK_SENTENCE), safety.STAGE_MARK)
        self.assertEqual(safety.STAGE_EVIDENCE, draft_rules.HEALTH_STAGES[2])                      # 앱 화면의 '근거 확인' 단계와 같은 이름이다

    def test_whole_texts_agree_with_the_apps_review_and_only_stop_blocks(self):
        texts = ("\n".join(CALM_SENTENCES), "\n".join(CALM_SENTENCES + (HEALTH,)), " ".join(EVIDENCE_SENTENCES), "\n".join((*EVIDENCE_SENTENCES, GRAY)), "\n".join(STOP_SENTENCES),
                 CALM_SENTENCES[0] + " " + HEALTH2 + "\n" + CALM_SENTENCES[1], " ".join(GLUED_PAIR))
        for text in texts:
            mine = RP._health_findings(rules.TextView(text))
            stage = drafts.review_health(("본문", draft_rules.health_units(text))).stage
            blocks = [finding for finding in mine if finding.level == rules.VERDICT_BLOCK]
            reviews = [finding for finding in mine if finding.level == rules.VERDICT_REVIEW]
            self.assertEqual(bool(blocks), stage == draft_rules.HEALTH_STOP, text[:30])                                  # 막힘은 앱의 복사 관문이 막는 글과 같다
            self.assertEqual(bool(mine), stage in (draft_rules.HEALTH_STOP, safety.STAGE_EVIDENCE), text[:30])           # 걸림이 있는 글은 앱이 '근거 확인' 이상으로 보는 글이다
            for finding in blocks:
                self.assertEqual((finding.code, finding.detail), (R.CODE_HEALTH_CLAIM, "health_stop"))
            for finding in reviews:
                self.assertEqual((finding.code, finding.detail), (R.CODE_HEALTH_EVIDENCE, "health_evidence"))

    def test_sentences_are_judged_separately_so_distant_words_do_not_mix(self):
        glued = " ".join(GLUED_PAIR)
        self.assertEqual(safety.check_text([glued]).stage, safety.STAGE_STOP)             # 한 덩어리로 넣으면 중지로 읽힌다 …
        found = RP._health_findings(rules.TextView(glued))
        self.assertEqual([(item.code, item.level) for item in found], [(R.CODE_HEALTH_EVIDENCE, rules.VERDICT_REVIEW)])      # … 문장마다 따로 보면 막지 않는다(앱의 review_health 와 같은 이유) — 앞 문장 하나가 '근거 확인' 일 뿐이다
        self.assertEqual(glued[found[0].start:found[0].end], GLUED_PAIR[0])
        self.assertNotEqual(drafts.review_health(("본문", draft_rules.health_units(glued))).stage, draft_rules.HEALTH_STOP)

    def test_a_stop_sentence_blocks_the_proposal_and_points_at_that_sentence_only(self):
        item = first(answer(P1 + " " + HEALTH), self.request)
        self.assertEqual((item.verdict.verdict, item.selectable, codes(item)), (rules.VERDICT_BLOCK, False, [R.CODE_HEALTH_CLAIM]))
        self.assertEqual(span_of(item, R.CODE_HEALTH_CLAIM), [HEALTH])
        finding = [found for found in item.verdict.findings if found.code == R.CODE_HEALTH_CLAIM][0]
        self.assertEqual((finding.level, finding.detail, finding.label, finding.short), (rules.VERDICT_BLOCK, "health_stop", "건강 효과를 단정한 말이 있어요", "건강 단정"))
        self.assertEqual(item.block_codes, (R.CODE_HEALTH_CLAIM,))

    def test_every_stop_sentence_of_the_bank_is_blocked_end_to_end_with_its_own_span(self):
        for sentence in STOP_SENTENCES:
            item = first(answer(P1 + " " + sentence), self.request)
            self.assertFalse(item.selectable, sentence)
            self.assertEqual(span_of(item, R.CODE_HEALTH_CLAIM), [sentence], sentence)

    def test_two_stop_sentences_are_two_findings_and_calm_neighbours_are_untouched(self):
        item = first(answer(CALM_SENTENCES[0] + " " + HEALTH + " " + CALM_SENTENCES[1] + " " + HEALTH2), self.request)
        self.assertEqual(span_of(item, R.CODE_HEALTH_CLAIM), [HEALTH, HEALTH2])
        self.assertEqual(M.for_proposal(item).text, "이 제안은 글에 넣을 수 없어요: 건강 효과를 단정한 문장 2곳(문장 보기).")

    def test_an_evidence_level_sentence_and_a_calm_text_pass(self):
        for sentence in EVIDENCE_SENTENCES + CALM_SENTENCES:                                   # '통과' = 막히지 않고 고를 수 있다 — 근거 확인 문장은 확인 권장 하나만 달고(① — 아래 시험이 그 걸림을 자세히 본다) 차분한 글은 걸림이 없다
            item = first(answer(P1 + " " + sentence), self.request)
            self.assertNotIn(R.CODE_HEALTH_CLAIM, codes(item), sentence)
            self.assertTrue(item.selectable, sentence)
            self.assertEqual(extras_of(item), [R.CODE_HEALTH_EVIDENCE] if sentence in EVIDENCE_SENTENCES else [], sentence)

    def test_an_evidence_level_sentence_is_a_review_finding_with_its_own_span_and_never_blocks(self):
        for sentence in EVIDENCE_SENTENCES + (GRAY,):
            item = first(answer(P1 + " " + sentence), self.request)
            self.assertEqual((item.verdict.verdict, item.selectable, item.verdict.needs_review, codes(item)), (rules.VERDICT_REVIEW, True, True, []), sentence)
            self.assertEqual(extras_of(item), [R.CODE_HEALTH_EVIDENCE], sentence)
            self.assertEqual(span_of(item, R.CODE_HEALTH_EVIDENCE), [sentence], sentence)
            self.assertIsNone(M.for_proposal(item), sentence)                                  # 막는 문장이 없다 — 확인 권장 표시로만 보인다
        item = first(answer(P1 + " " + EVIDENCE_SENTENCES[0]), self.request)
        finding = [found for found in item.verdict.findings if found.code == R.CODE_HEALTH_EVIDENCE][0]
        self.assertEqual((finding.level, finding.detail, finding.label, finding.short, finding.line), (rules.VERDICT_REVIEW, "health_evidence", "건강 효과 말이 있어요 — 근거를 확인해 주세요", "건강 근거 확인", 2))

    def test_a_calm_mark_level_or_judge_blind_sentence_gets_no_health_finding(self):
        for sentence in CALM_SENTENCES + (MARK_SENTENCE, LIMIT_SENTENCE):
            item = first(answer(P1 + " " + sentence), self.request)
            self.assertEqual(extras_of(item), [], sentence)
            self.assertTrue(item.selectable, sentence)

    def test_a_stop_sentence_and_an_evidence_sentence_together_block_and_the_reason_names_only_the_stop(self):
        item = first(answer(P1 + " " + HEALTH + " " + EVIDENCE_SENTENCES[1]), self.request)
        self.assertEqual((item.selectable, codes(item), extras_of(item)), (False, [R.CODE_HEALTH_CLAIM], sorted([R.CODE_HEALTH_CLAIM, R.CODE_HEALTH_EVIDENCE])))
        self.assertEqual(span_of(item, R.CODE_HEALTH_EVIDENCE), [EVIDENCE_SENTENCES[1]])
        self.assertEqual(M.for_proposal(item).text, "이 제안은 글에 넣을 수 없어요: 건강 효과를 단정한 문장 1곳(문장 보기).")
        self.assertEqual(item.block_codes, (R.CODE_HEALTH_CLAIM,))                          # 다음 요청서의 '넣지 못한 이유' 에는 막힘 코드만 간다

    def test_the_stage_picks_the_finding_stop_blocks_evidence_reviews_and_mark_or_general_say_nothing(self):
        piece = "한 조각이에요."
        for stage, expected in ((safety.STAGE_STOP, [(R.CODE_HEALTH_CLAIM, rules.VERDICT_BLOCK, "health_stop")]), (safety.STAGE_EVIDENCE, [(R.CODE_HEALTH_EVIDENCE, rules.VERDICT_REVIEW, "health_evidence")]),
                                (safety.STAGE_MARK, []), (safety.STAGE_GENERAL, [])):
            with mock.patch.object(RP, "health_stage", return_value=stage):
                found = RP._health_findings(rules.TextView(piece))
            self.assertEqual([(item.code, item.level, item.detail) for item in found], expected, stage)
            for item in found:
                self.assertEqual((item.start, item.end, item.line), (0, len(piece), 1))

    def test_the_gate_is_exactly_as_strict_as_the_apps_judge_including_its_gaps(self):
        gray = first(answer(P1 + " " + GRAY), self.request)
        self.assertNotIn(R.CODE_HEALTH_CLAIM, codes(gray))                                # 판정기가 중지로 보지 않는 단정은 막지 못한다 — 한계를 감추지 않는다(D-1118 ⑫) …
        self.assertEqual(extras_of(gray), [R.CODE_HEALTH_EVIDENCE])                       # … 근거 확인 필요로 보는 단계면 확인 권장으로 알린다
        limit = first(answer(P1 + " " + LIMIT_SENTENCE), self.request)
        self.assertEqual((extras_of(limit), limit.selectable), ([], True))                # 판정기가 '일반' 으로 보는 단정은 막지도 알리지도 못한다 — 알려진 한계
        false_positive = first(answer(P1 + " " + JUDGE_FALSE_POSITIVE), self.request)
        self.assertIn(R.CODE_HEALTH_CLAIM, codes(false_positive))                         # 앱의 복사 관문도 막는 문장은 여기서도 막힌다 — 같은 판정기

    def test_the_unit_cap_closes_the_gate_and_the_boundary_is_pinned(self):
        self.assertEqual(RP.MAX_HEALTH_UNITS, 800)
        with mock.patch.object(RP, "health_stage", return_value=safety.STAGE_GENERAL) as spy:
            self.assertEqual(RP._health_findings(rules.TextView("\n".join(f"문장 {n} 입니다." for n in range(800)))), [])
            self.assertEqual(spy.call_count, 800)
        with mock.patch.object(RP, "health_stage", return_value=safety.STAGE_GENERAL) as spy:
            found = RP._health_findings(rules.TextView("\n".join(f"문장 {n} 입니다." for n in range(801))))
            self.assertEqual(spy.call_count, 800)                                          # 801번째 조각은 보지 않고 닫는다
            self.assertEqual([(item.code, item.level, item.detail) for item in found], [(rules.CODE_TOO_LONG, rules.VERDICT_BLOCK, "health_units")])
            self.assertEqual(found[0].line, 801)

    def test_a_blank_or_non_sentence_line_is_not_sent_to_the_judge(self):
        with mock.patch.object(RP, "health_stage", return_value=safety.STAGE_GENERAL) as spy:
            RP._health_findings(rules.TextView("\n\n   \n한 줄이에요.\n"))
            self.assertEqual(spy.call_count, 1)

    def test_a_piece_the_splitter_changed_is_pointed_at_by_its_whole_line(self):
        line = "이 약을 먹으면 병이 낫습니다 그리고 좋아요."
        for stage, code in ((safety.STAGE_STOP, R.CODE_HEALTH_CLAIM), (safety.STAGE_EVIDENCE, R.CODE_HEALTH_EVIDENCE)):
            with mock.patch.object(RP, "health_pieces", return_value=("나눈 조각이 줄 안에 없는 글",)), mock.patch.object(RP, "health_stage", return_value=stage):
                found = RP._health_findings(rules.TextView(line))
            self.assertEqual([(item.code, item.start, item.end, item.line) for item in found], [(code, 0, len(line), 1)], stage)       # 나누기가 글을 바꿔 조각이 줄에서 찾아지지 않으면 자리를 지어내지 않고 줄 전체를 알린다

    def test_a_judge_that_breaks_closes_the_gate_as_blocked_without_leaking_text(self):
        with mock.patch.object(safety, "check_text", side_effect=RuntimeError(HEALTH)):
            item = first(answer(P1 + " " + CALM_SENTENCES[0]), self.request)
        self.assertEqual((item.verdict.blocked, item.selectable, codes(item)), (True, False, [rules.CODE_NOT_TEXT]))
        self.assertEqual([finding.detail for finding in item.verdict.findings], ["gate_failed"])
        self.assertNotIn("영양제", repr(item.verdict))

    def test_the_title_candidates_are_judged_too(self):
        request = make_request(TITLE)
        ok = first(blk(1, "목록: 겨울 이불 고르는 기준", "목록: 극세사 이불 관리 방법"), request)
        self.assertEqual(extras_of(ok), [])
        bad = first(blk(1, "목록: 겨울 이불 고르는 기준", "목록: 이 영양제를 먹으면 당뇨가 완치됩니다"), request)
        self.assertEqual((codes(bad), bad.selectable), ([R.CODE_HEALTH_CLAIM], False))
        gray = first(blk(1, "목록: 겨울 이불 고르는 기준", "목록: " + EVIDENCE_SENTENCES[0]), request)             # 앱이 '근거 확인' 으로 보는 제목 후보 — 막지 않고 확인 권장
        self.assertEqual((codes(gray), extras_of(gray), gray.selectable), ([], [R.CODE_HEALTH_EVIDENCE], True))

    def test_findings_carry_positions_and_no_text(self):
        item = first(answer(P1 + " " + HEALTH), self.request)
        for finding in item.verdict.findings:
            self.assertEqual(sorted(finding.__dict__), ["code", "detail", "edge", "end", "label", "level", "line", "short", "start"])
            self.assertNotIn("영양제", repr(finding))
        self.assertNotIn("영양제", repr(item.verdict))


# ---- 인용 -------------------------------------------------------------------------------------------------------------------------------
def lone_quote(count, spaced=True):
    base = "꽃샘추위가오래간다는이야기도있어요"
    core = base[:count]
    inner = " ".join(core[start:start + 3] for start in range(0, count, 3)) if spaced else core
    return f'그는 "{inner}" 라고 했어요'


class QuoteTest(Base):
    def test_quoted_texts_reads_closed_pairs_with_positions(self):
        cases = (
            ('전문가는 "침구는 계절마다 바꿔 덮는 편이 좋다"고 말했어요.', ["침구는 계절마다 바꿔 덮는 편이 좋다"]),
            ("「겨울 이불 고르는 법」 이라는 글이 있어요", ["겨울 이불 고르는 법"]),
            ("『큰 낫표 안의 글』 과 「작은 낫표 안의 글」", ["큰 낫표 안의 글", "작은 낫표 안의 글"]),
            ("'짧은 말'과 \"긴 말을 여기에 길게 써 봅니다\"", ["짧은 말", "긴 말을 여기에 길게 써 봅니다"]),
            ('겉 "바깥 글 \'안쪽 글이 여기\' 이어짐" 끝', ["안쪽 글이 여기", "바깥 글 '안쪽 글이 여기' 이어짐"]),
            ("『바깥 「안쪽」 다시 바깥』", ["안쪽", "바깥 「안쪽」 다시 바깥"]),
            ("그건 don't know it's fine", []),
            ('열기만 "하고 닫지 않음', []),
            ('짝이 안 맞는 "따옴표 \' 섞임', []),
            ('', []),
        )
        for line, expected in cases:
            found = RP.quoted_texts(line)
            self.assertEqual([inner for _opened, _closed, inner in found], expected, line)
            for opened, closed, inner in found:
                self.assertEqual(line[opened + 1:closed - 1], inner, line)
                self.assertIn(line[opened], "\"'「『")
                self.assertIn(line[closed - 1], "\"'」』")

    def test_a_straight_quote_right_after_a_digit_is_a_measure_mark_not_an_opening_quote(self):
        self.assertEqual(RP.quoted_texts('65" 텔레비전과 32" 모니터 사이에 이불을 두면 안 돼요'), [])
        self.assertEqual(RP.quoted_texts("키가 5'10 이고 몸무게가 많아요 그래서 이불이 커요"), [])
        self.assertEqual([inner for _o, _c, inner in RP.quoted_texts('"올해 목표는 100"이라고 했어요')], ["올해 목표는 100"])      # 열려 있는 짝이 있으면 닫는 따옴표다
        self.assertEqual([inner for _o, _c, inner in RP.quoted_texts('말했어요 "가격은 5" 라고')], ["가격은 5"])

    def test_the_nesting_depth_is_capped_so_pairing_stays_linear(self):
        self.assertEqual(RP.MAX_QUOTE_DEPTH, 16)
        deep = "「" * 40 + "가나다라마바사아자차카" + "」" * 40
        found = RP.quoted_texts(deep)
        self.assertTrue(found)
        self.assertLessEqual(len(found), RP.MAX_QUOTE_DEPTH)

    def test_the_straight_quote_nesting_depth_is_capped_too(self):
        deep = "\"'" * 10                                       # 큰·작은 따옴표를 번갈아 스무 개 — 열린 쪽은 16단까지만 읽고 그 뒤의 열기는 읽지 않는다(닫는 쪽은 열린 것과 짝이 맞을 때만 닫는다)
        self.assertEqual([(opened, closed) for opened, closed, _inner in RP.quoted_texts(deep)], [(15, 18), (14, 19), (13, 20)])
        self.assertEqual(RP.quoted_texts("\"'" * 4), [])           # 상한 안(여덟 개)에서는 번갈아 열기만 해서 닫히는 짝이 없다 — 위 결과는 상한 때문이다

    def test_fold_ignores_quote_shape_spacing_edge_punctuation_and_hidden_characters(self):
        base = RP.fold(QUOTE)
        for shape in (f"“{QUOTE}”", f"'{QUOTE}'", f"「{QUOTE}」", "침구는   계절마다\n바꿔 덮는 편이 좋다", f"{QUOTE}.", f"{QUOTE}…", chr(0x7E) + QUOTE + "!", QUOTE.replace("계절마다", "계절" + chr(0x200B) + "마다")):
            self.assertEqual(RP.fold(shape), base, repr(shape))
        for other in (QUOTE + "고", QUOTE.replace("는", "은", 1), QUOTE + "다다", QUOTE[1:]):
            self.assertNotEqual(RP.fold(other), base, other)
        self.assertEqual(RP.fold("ＡＢＣ １２３"), RP.fold("ABC 123"))                       # 전각은 반각으로(NFKC)

    def test_the_speech_quote_pairs_are_read_as_pairs_with_positions_and_the_title_marks_and_other_shapes_are_not(self):
        cases = (
            ("전문가는 «침구는 계절마다 바꿔 덮는 편이 좋다» 라고", ["침구는 계절마다 바꿔 덮는 편이 좋다"]),
            ("전문가는 ‹침구는 계절마다 바꿔 덮는 편이 좋다› 라고", ["침구는 계절마다 바꿔 덮는 편이 좋다"]),
            ('전문가는 „침구는 계절마다 바꿔 덮는 편이 좋다" 라고', ["침구는 계절마다 바꿔 덮는 편이 좋다"]),           # `„` 는 곧게 고른 `"`(원래 `“`·`”`)로 닫힌다
            ("전문가는 〝침구는 계절마다 바꿔 덮는 편이 좋다〞 라고", ["침구는 계절마다 바꿔 덮는 편이 좋다"]),
            ("«바깥 ‹안쪽 글이 여기› 다시 바깥»", ["안쪽 글이 여기", "바깥 ‹안쪽 글이 여기› 다시 바깥"]),
            ("«가나다» 와 〝라마바〞 와 ‹사아자›", ["가나다", "라마바", "사아자"]),
            ("《책 제목 이름이 여기에 있어요》", []), ("〈기사 제목 이름이 여기에 있어요〉", []),                          # 책·기사 제목 표시는 읽지 않는다(제목을 막지 않으려고 일부러)
            ("`코드 같은 글이 여기에 있어요`", []), ("> 인용 블록의 글이 여기에 있어요", []), ("전문가 말: 침구는 계절마다 바꿔 덮는 편이 좋다", []),      # 알려진 한계 — 백틱·`>` 블록·콜론 발언은 읽지 않는다
            ("«열기만 하고 닫지 않음", []), ("닫기만 하고 열지 않음»", []), ("〞앞서 닫고〝 나중에 열기", []), ("«짝이 안 맞는 말›", []), ("‹짝이 안 맞는 말»", []), ("〝짝이 안 맞는 말»", []),
        )
        openers, closers = "\"'「『«‹„〝", "\"'」』»›〞"
        for line, expected in cases:
            found = RP.quoted_texts(line)
            self.assertEqual([inner for _opened, _closed, inner in found], expected, line)
            for opened, closed, inner in found:
                self.assertEqual(line[opened + 1:closed - 1], inner, line)
                self.assertIn(line[opened], openers)
                self.assertIn(line[closed - 1], closers)

    def test_each_speech_quote_pair_blocks_an_ungrounded_quote_and_a_grounded_one_passes_but_title_marks_and_other_shapes_are_left_alone(self):
        for opening, closing in (("«", "»"), ("‹", "›"), ("„", "“"), ("„", "”"), ("〝", "〞")):
            item = first(answer(P1 + f" 전문가는 {opening}{QUOTE}{closing}고 말합니다."), self.request)
            self.assertEqual(codes(item), [R.CODE_UNGROUNDED_QUOTE], opening + closing)
            self.assertEqual(span_of(item, R.CODE_UNGROUNDED_QUOTE), [f"{opening}{QUOTE}{closing}"], opening + closing)
            grounded = first(answer(P1 + f" 전문가는 {opening}{FACT}{closing}고 말합니다."), self.facts_request)                      # 안쪽 글을 읽어 견준다 — 따옴표 모양만으로 막지 않는다
            self.assertEqual(span_of(grounded, R.CODE_UNGROUNDED_QUOTE), [], opening + closing)
        read = first(answer(P1 + f" 이 주제는 「{TITLE_TEXT}」 라는 글에도 나와요."), self.request)
        self.assertEqual(codes(read), [R.CODE_UNGROUNDED_QUOTE])                              # 같은 문장 모양의 「」 는 막힌다 — 아래 둘과의 차이는 따옴표 모양뿐이다
        for opening, closing in (("《", "》"), ("〈", "〉")):
            titled = first(answer(P1 + f" 이 주제는 {opening}{TITLE_TEXT}{closing} 라는 글에도 나와요."), self.request)
            self.assertEqual((codes(titled), span_of(titled, R.CODE_UNGROUNDED_QUOTE)), ([], []), opening + closing)
        for shape in ("`{q}`", "> {q}", "전문가 말: {q}"):
            item = first(answer(P1 + " 이 글에 " + shape.format(q=QUOTE) + " 라는 말이 있어요."), self.request)                      # 알려진 한계 — 읽지 않는다
            self.assertEqual(span_of(item, R.CODE_UNGROUNDED_QUOTE), [], shape)

    def test_fold_drops_the_added_marks_too(self):
        base = RP.fold(QUOTE)
        for opening, closing in (("«", "»"), ("‹", "›"), ("„", "“"), ("„", "”"), ("〝", "〞")):
            self.assertEqual(RP.fold(f"{opening}{QUOTE}{closing}"), base, opening + closing)

    def test_the_floor_is_ten_non_space_characters_and_the_boundary_is_pinned(self):
        self.assertEqual(RP.MIN_QUOTE_CHARS, 10)
        for count, expected in ((1, 0), (5, 0), (8, 0), (9, 0), (10, 1), (11, 1), (14, 1)):
            for spaced in (True, False):
                view = rules.TextView(lone_quote(count, spaced))
                self.assertEqual(len(RP._quote_findings(view, "")), expected, (count, spaced))
        view = rules.TextView(f'그는 "{"가 " * 9}" 라고 했어요')                              # 공백을 빼면 9자 — 길이는 18 이어도 보지 않는다
        self.assertEqual(RP._quote_findings(view, ""), [])
        view = rules.TextView(f'그는 "{"가 " * 10}" 라고 했어요')
        self.assertEqual(len(RP._quote_findings(view, "")), 1)

    def test_a_quote_found_in_the_materials_passes_in_any_shape_and_anywhere_in_the_materials(self):
        request = make_request(facts=FACT, ask="도입부를 더 부드럽게 해 주세요 그리고 마무리는 짧게")
        for quoted in (f'"{FACT}"', f"“{FACT}.”", "「겨울에   난방을 아끼려고 이불을 두 겹 덮습니다」", '"도입부를 더 부드럽게 해 주세요 그리고 마무리는 짧게"'):
            item = first(answer(P1 + " 이런 말이 있어요: " + quoted), request)
            self.assertNotIn(R.CODE_UNGROUNDED_QUOTE, codes(item), quoted)
        topic_quote = first(answer(P1 + ' 글 주제는 "겨울 이불 추천" 이에요.'), request)                       # 짧은 인용은 애초에 보지 않는다
        self.assertNotIn(R.CODE_UNGROUNDED_QUOTE, codes(topic_quote))

    def test_a_quote_not_in_the_materials_blocks_and_points_at_the_quote_with_its_marks(self):
        item = first(answer(P1 + f' 전문가는 "{QUOTE}"고 말합니다.'), self.request)
        self.assertEqual((item.verdict.verdict, item.selectable, codes(item)), (rules.VERDICT_BLOCK, False, [R.CODE_UNGROUNDED_QUOTE]))
        self.assertEqual(span_of(item, R.CODE_UNGROUNDED_QUOTE), [f'"{QUOTE}"'])
        finding = [found for found in item.verdict.findings if found.code == R.CODE_UNGROUNDED_QUOTE][0]
        self.assertEqual((finding.level, finding.detail, finding.label, finding.short), (rules.VERDICT_BLOCK, "quote", "요청에 없던 인용문이 있어요", "근거 없는 인용"))
        self.assertEqual(M.for_proposal(item).text, "이 제안은 글에 넣을 수 없어요: 재료에 없던 인용문 1곳(문장 보기).")
        for opening, closing in (("「", "」"), ("『", "』"), ("“", "”"), ("'", "'")):
            other = first(answer(P1 + f" 전문가는 {opening}{QUOTE}{closing}고 말합니다."), self.request)
            self.assertEqual(codes(other), [R.CODE_UNGROUNDED_QUOTE], opening)

    def test_one_finding_per_ungrounded_quote_and_a_grounded_one_beside_it_is_left_alone(self):
        text = P1 + f' 한 분은 "{FACT}" 라고 했고 다른 분은 "{QUOTE}" 라고 했어요.'
        item = first(answer(text), self.facts_request)
        self.assertEqual(span_of(item, R.CODE_UNGROUNDED_QUOTE), [f'"{QUOTE}"'])

    def test_a_measure_mark_is_not_a_quote_end_to_end(self):
        request = make_request(facts="텔레비전 65 인치 모니터 32 인치")
        item = first(answer(P1 + ' 65" 텔레비전과 32" 모니터 사이에 이불을 두면 안 돼요.'), request)
        self.assertNotIn(R.CODE_UNGROUNDED_QUOTE, codes(item))

    def test_the_span_is_the_whole_line_when_normalization_changes_the_length(self):
        line = f'{chr(0x3231)}겨울 회사가 "{QUOTE}" 라고 했어요'
        view = rules.TextView(line)
        self.assertNotEqual(len(view.norm_lines[0]), len(line))
        found = RP._quote_findings(view, "")
        self.assertEqual([(item.start, item.end) for item in found], [(0, len(line))])
        plain = rules.TextView(f'겨울 회사가 "{QUOTE}" 라고 했어요')
        found = RP._quote_findings(plain, "")
        self.assertEqual([plain.text[item.start:item.end] for item in found], [f'"{QUOTE}"'])

    def test_each_line_is_judged_alone_and_a_pair_never_spans_lines(self):
        view = rules.TextView(f'열기만 "{QUOTE}\n{QUOTE}" 닫기만')
        self.assertEqual(RP._quote_findings(view, ""), [])
        view = rules.TextView(f'첫 줄 "{QUOTE}" 끝\n둘째 줄 "{QUOTE}" 끝')
        self.assertEqual([(item.line, view.text[item.start:item.end]) for item in RP._quote_findings(view, "")], [(1, f'"{QUOTE}"'), (2, f'"{QUOTE}"')])

    def test_the_grounds_are_the_materials_column_and_nothing_else(self):
        request = make_request(facts=FACT, ask="마무리를 짧게 부탁합니다 아주 짧게요")
        grounds = RP._grounds(request)
        self.assertEqual(grounds, RP.fold(request.materials_text))
        for needle in (FACT, "마무리를 짧게 부탁합니다 아주 짧게요", "겨울 이불 추천", "고르는 기준", "극세사"):
            self.assertIn(RP.fold(needle), grounds)
        whole = RP.fold(request.text)
        self.assertIn(grounds, whole)
        self.assertLess(len(grounds), len(whole))
        for outside in ("당신은 한국어 블로그 글의 부족한 부분만 채우는 편집 도우미입니다", "형식([[보완 1]] 부터"):          # 요청서의 고정 지침·출력 형식은 근거가 아니다
            self.assertIn(RP.fold(outside), whole)
            self.assertNotIn(RP.fold(outside), grounds)

    def test_a_request_without_materials_text_grounds_nothing(self):
        self.assertEqual(RP._grounds(mock.Mock(materials_text=None)), "")
        self.assertEqual(RP._grounds(mock.Mock(materials_text=5)), "")

    def test_many_quotes_and_deep_or_stray_marks_stay_linear(self):
        def seconds(text):
            start = time.perf_counter()
            RP._quote_findings(rules.TextView(text), "")
            return time.perf_counter() - start

        shapes = {
            "pairs": lambda n: "「가나다라마바사아자차카」 " * n,
            "nested": lambda n: ("「" * 16 + "가나다라마바사아자차카" + "」" * 16 + " ") * n,
            "alternating": lambda n: "\"'" * (n * 6),
            "straight": lambda n: '"' * (n * 12),
            "unclosed": lambda n: '"가나다라마바사아자차카 ' * n,
        }
        for name, make in shapes.items():
            seconds(make(10))                                                              # 처음 부를 때의 준비 시간을 재지 않는다
            t1, t2 = seconds(make(300)), seconds(make(600))
            self.assertLess(t2, 8 * t1 + 0.5, (name, t1, t2))
            self.assertLess(t2, 30, name)


# ---- 이름 -------------------------------------------------------------------------------------------------------------------------------
EXPECTED_ORG = ("대학병원", "대학교", "한의원", "연구소", "연구원", "위원회", "병원", "의원", "약국", "협회", "학회", "재단", "공단", "은행", "제약", "증권", "보험")
EXPECTED_TITLE = ("위원장", "변호사", "영양사", "박사", "교수", "원장", "의사", "약사", "기자", "대표", "장관", "소장", "회장")
EXPECTED_SURNAMES = "김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민나진지엄채원천방공현함변염여추도소석선설마"
EXPECTED_GENERIC = ("종합", "대형", "개인", "일반", "전문", "동네", "시중", "요양", "한방", "치과", "건강", "생명", "자동차", "실손", "종신", "인터넷")


def phrases(line):
    return [(kind, line[begin:end]) for kind, begin, end in RP.name_phrases(line)]


class NameTest(Base):
    def test_the_suffix_tables_are_pinned_exactly(self):
        self.assertEqual(RP.ORG_SUFFIXES, EXPECTED_ORG)
        self.assertEqual(RP.TITLE_SUFFIXES, EXPECTED_TITLE)
        self.assertEqual((len(RP.ORG_SUFFIXES), len(RP.TITLE_SUFFIXES)), (17, 13))
        for table in (RP.ORG_SUFFIXES, RP.TITLE_SUFFIXES):
            self.assertEqual(len(set(table)), len(table))
            self.assertEqual([len(item) for item in table], sorted((len(item) for item in table), reverse=True))        # 긴 것이 앞 — 대학병원 이 병원 보다 먼저 걸린다
        self.assertEqual((RP.MIN_NAME_PREFIX, RP.MAX_NAME_PREFIX, RP.MAX_TITLE_PREFIX), (2, 12, 4))
        self.assertEqual(RP.SURNAMES, EXPECTED_SURNAMES)
        self.assertEqual((len(RP.SURNAMES), len(set(RP.SURNAMES))), (61, 61))
        self.assertEqual(RP.GENERIC_ORG_PREFIXES, EXPECTED_GENERIC)
        self.assertEqual((len(RP.GENERIC_ORG_PREFIXES), len(set(RP.GENERIC_ORG_PREFIXES))), (16, 16))
        for word in RP.GENERIC_ORG_PREFIXES:
            self.assertTrue(all("가" <= char <= "힣" for char in word), word)
            self.assertGreaterEqual(len(word), RP.MIN_NAME_PREFIX)                          # 앞말이 이 낱말 하나뿐일 때만 건너뛴다 — 더 긴 앞말(서울종합)은 이름일 수 있어 건너뛰지 않는다

    def test_every_org_suffix_fires_after_a_two_character_name_and_never_alone(self):
        for suffix in RP.ORG_SUFFIXES:
            self.assertEqual(phrases(f"가나{suffix}에서 말했다"), [("org", f"가나{suffix}")], suffix)
            self.assertEqual(phrases(f"{suffix}에서 말했다"), [], suffix)
            self.assertEqual(phrases(f"가{suffix}에서 말했다"), [], suffix)                    # 앞이 한 글자뿐이면 이름이 아니다

    def test_every_title_suffix_fires_after_a_name_and_never_alone(self):
        for suffix in RP.TITLE_SUFFIXES:
            self.assertEqual(phrases(f"김철수 {suffix}가 말했다"), [("title", f"김철수 {suffix}")], suffix)
            self.assertEqual(phrases(f"김철수{suffix}가 말했다"), [("title", f"김철수{suffix}")], suffix)
            self.assertEqual(phrases(f"{suffix}가 말했다"), [], suffix)
            self.assertEqual(phrases(f"김 {suffix}가 말했다"), [], suffix)                     # 성만 있는 것은 이름이 아니다

    def test_the_word_after_the_suffix_must_be_a_josa_a_non_hangul_or_the_end(self):
        for line in ("가장 대표적인 방법은 의사소통이에요", "박사학위를 받았다", "근처 병원장이 말했다", "서울대학교병원비를 냈다", "교수법을 배웠다", "기자단이 모였다"):
            self.assertEqual(phrases(line), [], line)                                       # 접미사 뒤에 한글이 더 이어지면 다른 낱말이다
        for line in ("서울대학교병원", "서울대학교병원.", "서울대학교병원,", "서울대학교병원(서울)", "서울대학교병원은", "서울대학교병원에서", "서울대학교병원의", "서울대학교병원 앞", "서울대학교병원입니다"):
            self.assertEqual(phrases(line), [("org", "서울대학교병원")], line)

    def test_a_title_suffix_followed_by_more_hangul_is_another_word_even_after_a_name(self):
        for line in ("김철수박사학위를 받았다", "김철수 대표적인 사례예요", "김철수 교수법을 배웠다", "김철수 기자단이 모였다", "김철수 의사소통이 중요해요", "김철수 원장실에서 만났다"):
            self.assertEqual(phrases(line), [], line)                                       # 이름처럼 읽히는 말이 앞에 있어도 직함 뒤에 조사 아닌 한글이 이어지면 다른 낱말이다
        for line in ("김철수 박사는 말했다", "김철수 대표가 왔다", "김철수 교수님이 오셨다"):
            self.assertEqual([kind for kind, _text in phrases(line)], ["title"], line)           # 조사(는·가)나 '님' 이 붙은 것은 직함이다

    def test_a_title_after_a_josa_ended_word_is_not_a_name(self):
        for line in ("병원에서 의사가 설명했어요", "나는 의사다", "그는 원장이 아니다", "집에서 기자를 만났다", "회사의 대표가 왔다"):
            self.assertEqual([item for item in phrases(line) if item[0] == "title"], [], line)

    def test_an_org_name_may_hold_latin_letters_and_digits_but_a_person_name_is_hangul_only(self):
        for line, expected in (("ABC병원에서 말했다", ("org", "ABC병원")), ("3M제약이 만든 약이에요", ("org", "3M제약")), ("서울ABC연구소는 발표했다", ("org", "서울ABC연구소")),
                               ("mayo클리닉협회에서 밝혔다", ("org", "mayo클리닉협회"))):
            self.assertEqual(phrases(line), [expected], line)
        self.assertEqual(phrases("A병원에서 말했다"), [], "앞이 한 글자뿐이면 영문이어도 이름이 아니다")
        self.assertEqual(phrases("John Smith 박사가 말했다"), [], "영문으로 쓴 사람 이름은 읽지 않는다 — 놓치는 쪽이다(D-1118 ⑫ 라)")

    def test_a_title_may_be_one_space_after_the_name_and_an_org_may_not(self):
        self.assertEqual(phrases("김철수 박사"), [("title", "김철수 박사")])
        self.assertEqual(phrases("김철수  박사"), [])                                       # 두 칸은 이름과 직함을 잇는 말이 아니라고 본다
        self.assertEqual(phrases("서울대학교 병원"), [("org", "서울대학교")])               # 기관은 붙여 쓴 것만 — 띄면 앞의 기관만

    def test_positions_point_at_the_phrase_and_the_prefix_is_capped(self):
        line = "어제 서울대학교병원에서 김철수 박사가 대한피부과학회 안내를 읽었다"
        self.assertEqual(phrases(line), [("org", "서울대학교병원"), ("org", "대한피부과학회"), ("title", "김철수 박사")])
        found = phrases("가" * 30 + "병원에서")
        self.assertEqual(len(found[0][1]), RP.MAX_NAME_PREFIX + len("병원"))
        self.assertEqual(phrases("남궁민수 박사가 왔다"), [("title", "남궁민수 박사")])          # 사람 이름 앞부분은 4글자까지 — 복성도 들어간다
        self.assertEqual(phrases("김철수민수 박사가 왔다"), [])                            # 5글자째부터는 보지 않아 성씨로 시작하는 말이 아니게 된다(앞 네 글자는 '철수민수')

    def test_a_person_name_must_start_with_a_common_surname(self):
        for surname in RP.SURNAMES:
            self.assertEqual(phrases(f"{surname}철수 박사가 말했다"), [("title", f"{surname}철수 박사")], surname)
        for first_char in "먼찾담피내치회병해일다":
            self.assertNotIn(first_char, RP.SURNAMES)
            self.assertEqual(phrases(f"{first_char}철수 박사가 말했다"), [], first_char)
        for line in ("먼저 의사와 상담하세요", "찾아 의사와 상담하세요", "의사나 약사와 상담하세요", "담당 교수님께 여쭈세요", "소아과 의사에게 가세요", "피부과 의사에게 가세요", "치과 의사에게 가세요", "내과 의사에게 가세요"):
            self.assertEqual(phrases(line), [], line)                                       # 소아과·안과처럼 성씨로 시작해도 '과' 로 끝나면 이름이 아니다

    def test_a_generic_kind_word_before_an_org_suffix_is_not_an_org_name(self):
        for word in RP.GENERIC_ORG_PREFIXES:
            self.assertEqual(phrases(f"{word}병원에서 말했다"), [], word)
            self.assertEqual(phrases(f"{word}은행에서 말했다"), [], word)
            self.assertEqual(phrases(f"서울{word}병원에서 말했다"), [("org", f"서울{word}병원")], word)       # 앞말이 더 길면 이름일 수 있어 건너뛰지 않는다
        for line in ("종합병원과 시중은행과 건강보험을 비교해요", "자동차보험과 실손보험과 종신보험", "동네병원이나 개인병원이나 한방병원"):
            self.assertEqual(phrases(line), [], line)

    def test_the_documented_false_positives_do_fire_and_stay_review_only(self):
        """표가 못 가리는 말 — 기관·직함처럼 읽히지만 이름이 아니다. 확인 권장 하나가 붙을 뿐 막지 않는다(D-1118 ⑫ 에 같은 목록)."""
        generic = ("국회의원", "전문 의사", "주치 의사", "한의원 원장", "전문 변호사")
        for word in generic:
            line = f"{word}에서 알아보면 좋아요."
            self.assertTrue(phrases(line), word)
            item = first(answer(P1 + " " + line), self.request)
            self.assertEqual((item.selectable, codes(item), R.CODE_UNGROUNDED_NAME in codes(item, rules.VERDICT_REVIEW)), (True, [], True), word)

    def test_a_name_in_the_materials_does_not_fire_in_any_spacing(self):
        request = make_request(facts="서울대학교병원 김철수 박사 안내를 참고해요")
        for line in ("서울대학교병원 안내를 참고해요.", "김철수박사 안내를 참고해요.", "「서울대학교병원」 의 안내예요.", "서울대학교병원과 김철수 박사의 안내예요."):
            item = first(answer(P1 + " " + line), request)
            self.assertNotIn(R.CODE_UNGROUNDED_NAME, codes(item, rules.VERDICT_REVIEW), line)
        other = first(answer(P1 + " 대한피부과학회 안내를 참고해요."), request)
        self.assertIn(R.CODE_UNGROUNDED_NAME, codes(other, rules.VERDICT_REVIEW))

    def test_a_name_that_is_not_in_the_materials_is_review_only_with_the_phrase_span(self):
        item = first(answer(P1 + " 서울대학교병원 김철수 박사의 안내를 참고하면 좋아요."), self.request)
        self.assertEqual((item.selectable, codes(item), item.verdict.needs_review), (True, [], True))
        self.assertEqual(span_of(item, R.CODE_UNGROUNDED_NAME), ["서울대학교병원", "김철수 박사"])
        names = [finding for finding in item.verdict.findings if finding.code == R.CODE_UNGROUNDED_NAME]
        self.assertEqual([finding.detail for finding in names], ["org", "title"])
        self.assertEqual((names[0].level, names[0].label, names[0].short), (rules.VERDICT_REVIEW, "요청에 없던 기관·사람 이름 같은 말이 있어요", "이름 확인"))
        self.assertIsNone(M.for_proposal(item))                                            # 막는 문장이 없다

    def test_the_span_is_the_whole_line_when_normalization_changes_the_length(self):
        line = f"{chr(0x3231)}겨울 회사의 김철수 박사가 말했어요"
        view = rules.TextView(line)
        found = RP._name_findings(view, "")
        self.assertEqual([(item.start, item.end) for item in found], [(0, len(line))])

    def test_a_name_never_blocks_even_with_many_findings_but_a_block_next_to_it_still_blocks(self):
        line = " ".join(f"가나{suffix}에서" for suffix in RP.ORG_SUFFIXES)
        item = first(answer(P1 + " " + line), self.request)
        self.assertTrue(item.selectable)
        self.assertNotIn(R.CODE_UNGROUNDED_NAME, codes(item))
        self.assertEqual(len(span_of(item, R.CODE_UNGROUNDED_NAME)), len(RP.ORG_SUFFIXES))
        blocked = first(answer(P1 + " " + line + " " + HEALTH), self.request)
        self.assertFalse(blocked.selectable)
        self.assertIn(R.CODE_HEALTH_CLAIM, codes(blocked))


# ---- 합치기·순서·실패 닫힘 ---------------------------------------------------------------------------------------------------------------
class MergeTest(Base):
    def ai4(self, *findings, chars=100):
        return rules.make_verdict(list(findings), chars, rules.REPLY_LIMIT_MAX)

    def test_the_new_findings_are_added_blocks_first_then_by_position(self):
        base = self.ai4(rules.make_finding(rules.CODE_EXPERIENCE, "dialogue", "라벨", 30, 40, 1))
        extra = [RP._gate_finding(R.CODE_UNGROUNDED_NAME, "org", 5, 8, 1), RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", 10, 20, 1), RP._gate_finding(R.CODE_UNGROUNDED_QUOTE, "quote", 50, 60, 2)]
        merged = RP._merge(base, extra)
        self.assertEqual([(item.code, item.start) for item in merged.findings],
                         [(R.CODE_HEALTH_CLAIM, 10), (rules.CODE_EXPERIENCE, 30), (R.CODE_UNGROUNDED_QUOTE, 50), (R.CODE_UNGROUNDED_NAME, 5)])
        self.assertEqual((merged.verdict, merged.chars, merged.limit, merged.truncated), (rules.VERDICT_BLOCK, 100, rules.REPLY_LIMIT_MAX, False))

    def test_merging_is_the_same_as_building_the_verdict_from_all_findings_at_once(self):
        """`_merge` 는 AI-4 `make_verdict` 의 규칙(같은 걸림 하나로·막힘 먼저·위치 순·상한)을 따로 되풀이한다 — 둘이 어긋나지 않게 견준다."""
        base_findings = [rules.make_finding(rules.CODE_EXPERIENCE, "dialogue", "라벨", 30, 40, 1), rules.make_finding(rules.CODE_REPEAT, "x", "라벨", 2, 9, 1)]
        extra = [RP._gate_finding(R.CODE_UNGROUNDED_NAME, "org", 5, 8, 1), RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", 10, 20, 1), RP._gate_finding(R.CODE_UNGROUNDED_QUOTE, "quote", 50, 60, 2),
                 RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", 10, 20, 1)]
        for subset in (base_findings[:0], base_findings[:1], base_findings[1:], base_findings):
            for part in (extra[:1], extra[:2], extra[1:2], extra):
                base = self.ai4(*subset)
                self.assertEqual(RP._merge(base, part), rules.make_verdict([*subset, *part], base.chars, base.limit))
        passed = self.ai4()
        self.assertEqual(RP._merge(passed, extra[:1]), rules.make_verdict(extra[:1], 100, rules.REPLY_LIMIT_MAX))

    def test_the_overall_verdict_follows_the_most_serious_finding(self):
        passed, review = self.ai4(), self.ai4(rules.make_finding(rules.CODE_REPEAT, "x", "라벨", 0, 5, 1))
        blocked = self.ai4(rules.make_finding(rules.CODE_EXPERIENCE, "x", "라벨", 0, 5, 1))
        name = [RP._gate_finding(R.CODE_UNGROUNDED_NAME, "org", 0, 3, 1)]
        health = [RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", 0, 3, 1)]
        self.assertEqual(passed.verdict, rules.VERDICT_PASS)
        self.assertEqual(RP._merge(passed, name).verdict, rules.VERDICT_REVIEW)
        self.assertEqual(RP._merge(passed, health).verdict, rules.VERDICT_BLOCK)
        self.assertEqual(RP._merge(review, name).verdict, rules.VERDICT_REVIEW)
        self.assertEqual(RP._merge(review, health).verdict, rules.VERDICT_BLOCK)
        self.assertEqual(RP._merge(blocked, name).verdict, rules.VERDICT_BLOCK)
        for base in (passed, review, blocked):
            self.assertIs(RP._merge(base, []), base)                                      # 걸림이 없으면 AI-4 판정 그대로(같은 객체)

    def test_the_same_finding_twice_is_one_and_the_cap_is_ai4s_cap(self):
        one = RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", 0, 3, 1)
        merged = RP._merge(self.ai4(), [one, RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", 0, 3, 1)])
        self.assertEqual(len(merged.findings), 1)
        many = [RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", n, n + 1, 1) for n in range(rules.MAX_FINDINGS + 25)]
        merged = RP._merge(self.ai4(), many)
        self.assertEqual((len(merged.findings), merged.truncated), (rules.MAX_FINDINGS, True))
        self.assertEqual([item.start for item in merged.findings], list(range(rules.MAX_FINDINGS)))              # 앞에서부터 자른다
        exact = RP._merge(self.ai4(), many[:rules.MAX_FINDINGS])
        self.assertEqual((len(exact.findings), exact.truncated), (rules.MAX_FINDINGS, False))

    def test_a_finding_checks_its_own_code_level_and_positions(self):
        make = RP.GateFinding
        good = dict(code=R.CODE_HEALTH_CLAIM, level=rules.VERDICT_BLOCK, detail="d", label="l", short="s", start=0, end=1, line=1)
        make(**good)
        for change in ({"code": "OTHER"}, {"code": rules.CODE_EXPERIENCE}, {"level": rules.VERDICT_REVIEW}, {"code": R.CODE_UNGROUNDED_NAME}, {"start": -1}, {"start": 2, "end": 1}, {"line": 0}, {"start": "0"}, {"edge": "head"}):
            with self.assertRaises(ValueError, msg=str(change)):
                make(**{**good, **change})
        make(**{**good, "code": R.CODE_UNGROUNDED_NAME, "level": rules.VERDICT_REVIEW})
        with self.assertRaises(Exception):
            make(**good).start = 5                                                          # 바꿀 수 없다(frozen)

    def test_the_ai4_part_of_the_verdict_is_the_ai4_verdict_untouched(self):
        request = self.facts_request
        texts = (P1, P1 + " 써 보니 정말 부드러웠어요.", P1 + " " + HEALTH, P1 + f' 전문가는 "{QUOTE}"고 말합니다. 서울대학교병원 김철수 박사도 있어요.', "안녕하세요! 도와드릴게요.\n" + P1)
        for text in texts:
            kwargs = dict(kind=rules.KIND_BODY, profile=None, forbidden=request.forbidden, experience_given=bool(request.facts), user_sentences=request.facts, local_paths=(),
                          grounded_numbers=request.materials_text, target_chars=None)
            ai4 = check_ai_reply(text, **kwargs)
            ours = RP._check(text, rules.KIND_BODY, None, request, None, ())
            kept = [finding for finding in ours.findings if not isinstance(finding, RP.GateFinding)]
            self.assertEqual(set(kept), set(ai4.findings), text[:30])
            self.assertEqual((ours.chars, ours.limit), (ai4.chars, ai4.limit))
            self.assertEqual(RP._check(text, rules.KIND_BODY, None, request, None, (), extras=False), ai4)               # 셋을 끄면 AI-4 판정 그대로(같은 값)
            expected = rules.make_verdict([*ai4.findings, *RP._extra_findings(text, request)], ai4.chars, ai4.limit)
            self.assertEqual(ours, expected, text[:30])

    def test_a_text_the_ai4_gate_did_not_read_gets_none_of_the_three(self):
        request = self.request
        for code in (rules.CODE_NOT_TEXT, rules.CODE_EMPTY, rules.CODE_TOO_LONG, rules.CODE_WHITESPACE):
            closed = rules.make_verdict([rules.make_finding(code, "x", "라벨", 0, 0, 1)], 0, rules.REPLY_LIMIT_MAX)
            with mock.patch.object(RP, "check_ai_reply", return_value=closed), mock.patch.object(RP, "_extra_findings") as extras:
                got = RP._check(HEALTH, rules.KIND_BODY, None, request, None, ())
            self.assertIs(got, closed, code)
            extras.assert_not_called()
        read = rules.make_verdict([rules.make_finding(rules.CODE_EXPERIENCE, "x", "라벨", 0, 0, 1)], 0, rules.REPLY_LIMIT_MAX)
        with mock.patch.object(RP, "check_ai_reply", return_value=read), mock.patch.object(RP, "_extra_findings", return_value=[]) as extras:
            RP._check(HEALTH, rules.KIND_BODY, None, request, None, ())
        extras.assert_called_once()

    def test_the_real_gate_closes_unread_texts_before_the_three_run(self):
        for text in ("", "   \n  ", "가" * (rules.REPLY_LIMIT_MAX + 1)):
            with mock.patch.object(RP, "_extra_findings") as extras:
                verdict = RP._check(text, rules.KIND_BODY, None, self.request, None, ())
            self.assertTrue(verdict.blocked, repr(text[:10]))
            self.assertTrue(set(verdict.codes(rules.VERDICT_BLOCK)) & set(RP._UNREAD), repr(text[:10]))
            extras.assert_not_called()

    def test_the_greeting_recheck_does_not_run_the_three_but_the_final_check_does(self):
        head = "물론이죠! 아래에 정리했어요."
        calls = []
        real = RP._extra_findings

        def spy(text, request, *rest):
            calls.append(text)
            return real(text, request, *rest)

        with mock.patch.object(RP, "_extra_findings", spy):
            item = first(blk(1, head, "소제목: " + HEADINGS[0], "문단: " + P1), self.request)
        self.assertEqual((item.cleaned.greetings, item.selectable), (1, True))
        self.assertEqual(len(calls), 2)                                                    # 처음 한 번 + 걷은 글 한 번 — '그 줄만 따로 다시 검사' 는 AI 흘림 확인뿐이라 셋을 안 건다
        calls.clear()
        with mock.patch.object(RP, "_extra_findings", spy):
            blocked = first(blk(1, head, "소제목: " + HEADINGS[0], "문단: " + HEALTH), self.request)
        self.assertEqual((blocked.cleaned.greetings, blocked.selectable), (0, False))      # 걷은 글도 건강 단정이라 막히므로 걷지 않은 처음 판정 그대로
        self.assertEqual(codes(blocked), sorted([rules.CODE_AI_LEAK, R.CODE_HEALTH_CLAIM]))
        self.assertEqual(len(calls), 2)

    def test_an_error_anywhere_in_the_three_closes_the_gate_as_blocked(self):
        for name in ("_health_findings", "_quote_findings", "_name_findings"):
            with mock.patch.object(RP, name, side_effect=ValueError(HEALTH)):
                item = first(answer(P1), self.request)
            self.assertEqual((item.verdict.blocked, item.selectable, [finding.detail for finding in item.verdict.findings]), (True, False, ["gate_failed"]), name)
            self.assertNotIn("영양제", repr(item.verdict))

    def test_the_gate_is_deterministic(self):
        text = answer(P1 + f' "{QUOTE}" ' + HEALTH + " 서울대학교병원 김철수 박사.")
        runs = [first(text, self.request).verdict for _ in range(3)]
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[1], runs[2])

    def test_the_whole_gate_runs_in_bounded_time_on_a_long_answer(self):
        sentences = " ".join(f"문장 {n} 은 평범한 안내예요." for n in range(500))                       # 한 줄(문단) 안의 문장 500개 — 건강 판정 조각 500개
        start = time.perf_counter()
        verdict = RP._check(sentences, rules.KIND_BODY, None, self.request, None, ())
        elapsed = time.perf_counter() - start
        self.assertFalse(any(item.code == R.CODE_HEALTH_CLAIM for item in verdict.findings))
        self.assertLess(elapsed, 60, elapsed)


# ---- 줄 바꿈으로 쪼갠 문장·인용 ---------------------------------------------------------------------------------------------------------
SPLIT_STOP = ("이 영양제를 먹으면 암이", "완치됩니다.")                      # 따로는 중지가 아니고(앞은 근거 확인·뒤는 표시) 이어 읽으면 중지인 문장


def split_answer(*lines, glue="\n", labels=True):
    """소제목 줄 + (라벨을 붙인 첫 문단 줄) + 이어 쓴 줄들 — `glue` 로 줄을 잇는다."""
    return blk(1, "소제목: " + HEADINGS[0], ("문단: " if labels else "") + glue.join(lines))


class JoinedLinesTest(Base):
    """줄 바꿈으로 쪼갠 문장·인용 — 라벨(`소제목`·`문단`·`목록` + 콜론)로 시작하지 않는 줄은 앞 줄에 이은 글로 한 번 더 본다. 걸림의 줄 번호는 원문 줄이다. 제목 후보는 이어 보지 않는다."""

    def test_the_pieces_alone_are_not_stop_but_the_joined_sentence_is(self):
        stages = [RP.health_stage(piece) for piece in SPLIT_STOP]
        self.assertNotIn(safety.STAGE_STOP, stages)
        self.assertEqual(RP.health_stage(" ".join(SPLIT_STOP)), safety.STAGE_STOP)

    def test_a_stop_sentence_split_over_lines_is_blocked_with_the_original_line_and_the_weaker_finding_is_dropped(self):
        for glue in ("\n", "\n\n", "\u2028", "\u2029", "\n  "):                                    # 줄 바꿈·빈 줄 낀 줄 바꿈·줄 구분자·문단 구분자·들여쓴 이어짐
            item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + SPLIT_STOP[0] + glue + SPLIT_STOP[1]), self.request)
            self.assertEqual((item.selectable, codes(item)), (False, [R.CODE_HEALTH_CLAIM]), repr(glue))
            self.assertEqual(extras_of(item), [R.CODE_HEALTH_CLAIM], repr(glue))                    # 앞 줄만으로 본 '근거 확인' 은 같은 곳의 더 센 걸림에 가려져 남지 않는다
            found = [finding for finding in item.verdict.findings if finding.code == R.CODE_HEALTH_CLAIM]
            self.assertEqual([finding.line for finding in found], [2], repr(glue))                  # 문장이 시작하는 원문 줄
            self.assertEqual(found[0].detail, "health_stop")
            self.assertIn(SPLIT_STOP[1], item.text[found[0].start:found[0].end], repr(glue))      # 걸린 자리가 두 줄에 걸쳐 있다

    def test_three_lines_and_every_line_break_style_read_the_same(self):
        three = ("이 영양제를 먹으면", "암이", "완치됩니다.")
        item = first(split_answer(*three), self.request)
        self.assertEqual((item.selectable, codes(item), extras_of(item)), (False, [R.CODE_HEALTH_CLAIM], [R.CODE_HEALTH_CLAIM]))
        for text in (blk(1, "소제목: " + HEADINGS[0], "문단: " + SPLIT_STOP[0], SPLIT_STOP[1]), ):
            for style in ("\n", "\r\n", "\r"):
                reading = RP.read_answer(text.replace("\n", style), self.request)
                self.assertEqual([codes(one) for one in reading.proposals], [[R.CODE_HEALTH_CLAIM]], repr(style))

    def test_a_label_line_is_never_joined_and_a_line_that_only_starts_with_a_label_word_is(self):
        for label in ("문단", "소제목", "목록"):
            for colon in (":", "：", " :", ": "):
                item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + SPLIT_STOP[0], f"{label}{colon}" + SPLIT_STOP[1]), self.request)
                self.assertNotIn(R.CODE_HEALTH_CLAIM, codes(item), (label, colon))                  # 라벨 줄은 새 줄이다 — 앞 줄에 잇지 않는다
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + SPLIT_STOP[0], "  문단: " + SPLIT_STOP[1]), self.request)
        self.assertNotIn(R.CODE_HEALTH_CLAIM, codes(item))                                         # 앞 공백이 있는 라벨도 라벨이다
        for word in ("문단이 길어서 ", "목록은 아니지만 ", "소제목처럼 "):
            item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + SPLIT_STOP[0], word + SPLIT_STOP[1]), self.request)
            self.assertEqual(codes(item), [R.CODE_HEALTH_CLAIM], word)                              # 콜론이 없는 줄은 라벨이 아니라 이어 쓴 글이다

    def test_an_indented_label_line_is_still_a_label_line_for_the_joining_and_an_indented_plain_line_is_not(self):
        head = "소제목: " + HEADINGS[0] + "\n문단: " + SPLIT_STOP[0] + "\n"
        for indent in (" ", "  ", "\t", " \t "):
            text = head + indent + "문단: " + SPLIT_STOP[1]
            self.assertEqual(RP._joined_findings(rules.TextView(text), "", rules.KIND_BODY), [], repr(indent))       # 들여쓴 라벨 줄도 새 줄이다 — 이을 줄이 없다
            self.assertNotIn(R.CODE_HEALTH_CLAIM, [item.code for item in RP._extra_findings(text, self.request)], repr(indent))
            plain = head + indent + SPLIT_STOP[1]
            self.assertEqual([item.code for item in RP._extra_findings(plain, self.request)], [R.CODE_HEALTH_CLAIM], repr(indent))       # 들여쓴 이어 쓴 줄은 앞 줄에 이어진다

    def test_two_fine_sentences_split_by_a_line_break_do_not_hit_and_a_fine_line_after_a_finding_stays_clean(self):
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + CALM_SENTENCES[0], CALM_SENTENCES[1]), self.request)
        self.assertEqual((item.verdict.verdict, extras_of(item)), (rules.VERDICT_PASS, []))
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: 겨울 이불 고르는 기준", CALM_SENTENCES[1]), self.request)      # 앞 줄에 마침표가 없어도 멀쩡한 글은 그대로 멀쩡하다
        self.assertEqual((item.verdict.verdict, extras_of(item)), (rules.VERDICT_PASS, []))
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + CALM_SENTENCES[0], MARK_SENTENCE, LIMIT_SENTENCE, CALM_SENTENCES[2]), self.request)
        self.assertEqual(extras_of(item), [])

    def test_a_first_line_without_an_end_mark_is_read_as_one_sentence_with_the_next_line_on_the_safe_side(self):
        """앞 줄이 마침표 없이 끝나면 다음 줄과 한 문장으로 읽는다 — 따로 쓴 두 문장이 한 문장처럼 읽혀 막힐 수 있다(알려진 한계, 막는 쪽으로 틀린다). 마침표가 있으면 따로 본다."""
        text_without = GLUED_PAIR[0].rstrip(".")
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + text_without, GLUED_PAIR[1]), self.request)
        self.assertEqual(extras_of(item), [R.CODE_HEALTH_CLAIM])                                       # (뒤 문장의 100% 는 AI-4 의 숫자 점검이 따로 막는다 — 건강 걸림만 본다)
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + GLUED_PAIR[0], GLUED_PAIR[1]), self.request)
        self.assertEqual(extras_of(item), [R.CODE_HEALTH_EVIDENCE])                                    # 마침표가 있으면 따로 본다 — 앞 문장 하나가 근거 확인일 뿐이다

    def test_an_independent_evidence_sentence_on_another_line_stays_beside_the_joined_stop(self):
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + EVIDENCE_SENTENCES[1], "문단: " + SPLIT_STOP[0], SPLIT_STOP[1]), self.request)
        self.assertEqual(codes(item), [R.CODE_HEALTH_CLAIM])
        found = sorted((finding.code, finding.line) for finding in item.verdict.findings if finding.code in (R.CODE_HEALTH_CLAIM, R.CODE_HEALTH_EVIDENCE))
        self.assertEqual(found, [(R.CODE_HEALTH_CLAIM, 3), (R.CODE_HEALTH_EVIDENCE, 2)])

    def test_the_line_is_the_original_line_even_after_earlier_lines_were_joined(self):
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + CALM_SENTENCES[0], CALM_SENTENCES[1], CALM_SENTENCES[2], "문단: " + SPLIT_STOP[0], SPLIT_STOP[1]), self.request)
        self.assertEqual([finding.line for finding in item.verdict.findings if finding.code == R.CODE_HEALTH_CLAIM], [5])

    def test_a_quote_split_over_lines_is_read_whole_and_a_grounded_one_or_a_short_one_or_a_labeled_second_line_is_not_blocked(self):
        item = first(blk(1, "소제목: " + HEADINGS[0], '문단: 전문가는 "' + QUOTE[:8], QUOTE[8:] + '"고 말합니다.'), self.request)
        self.assertEqual((codes(item), item.selectable), ([R.CODE_UNGROUNDED_QUOTE], False))
        found = [finding for finding in item.verdict.findings if finding.code == R.CODE_UNGROUNDED_QUOTE]
        self.assertEqual([finding.line for finding in found], [2])
        self.assertEqual(item.text[found[0].start:found[0].end], '"' + QUOTE[:8] + "\n" + QUOTE[8:].lstrip() + '"')           # 이어 쓴 줄의 앞 공백은 답을 읽을 때 걷힌다
        grounded = first(blk(1, "소제목: " + HEADINGS[0], '문단: 전문가는 "' + FACT[:9], FACT[9:] + '"고 말합니다.'), self.facts_request)
        self.assertEqual(span_of(grounded, R.CODE_UNGROUNDED_QUOTE), [])
        short = first(blk(1, "소제목: " + HEADINGS[0], '문단: 전문가는 "짧은', '말"이라고 말합니다.'), self.request)
        self.assertEqual(span_of(short, R.CODE_UNGROUNDED_QUOTE), [])
        labeled = first(blk(1, "소제목: " + HEADINGS[0], '문단: 전문가는 "' + QUOTE[:8], "문단: " + QUOTE[8:] + '"고 말합니다.'), self.request)
        self.assertEqual(span_of(labeled, R.CODE_UNGROUNDED_QUOTE), [])                             # 라벨 줄은 잇지 않으니 따옴표 쌍이 두 줄에 걸치지 않는다

    def test_a_title_candidate_list_is_not_joined(self):
        text = "목록: " + SPLIT_STOP[0] + "\n" + SPLIT_STOP[1]
        body = RP._extra_findings(text, self.request, rules.KIND_BODY)
        title = RP._extra_findings(text, self.request, rules.KIND_TITLE)
        self.assertEqual([item.code for item in body], [R.CODE_HEALTH_CLAIM])
        self.assertEqual([item.code for item in title], [R.CODE_HEALTH_EVIDENCE])                  # 제목 후보는 줄 하나가 후보 하나라 이어 보지 않는다 — 앞 줄만 본다
        self.assertEqual(RP._extra_findings(text, self.request), body)                              # 종류를 안 주면 본문으로 본다

    def test_a_title_block_with_an_unlabeled_second_line_stays_two_candidates_all_the_way_through_the_reader_and_the_same_lines_in_a_body_are_joined(self):
        request = make_request(TITLE)
        for second in (SPLIT_STOP[1], "  " + SPLIT_STOP[1]):
            item = first(blk(1, "목록: " + SPLIT_STOP[0], second), request)
            self.assertEqual(item.kind, R.IMP_TITLE)
            self.assertEqual((codes(item), extras_of(item), item.selectable), ([], [R.CODE_HEALTH_EVIDENCE], True), repr(second))           # 제목은 줄 하나가 후보 하나 — 앞 줄만 근거 확인으로 본다
        body = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + SPLIT_STOP[0], SPLIT_STOP[1]), self.request)
        self.assertEqual((body.kind, codes(body), body.selectable), (R.IMP_LENGTH, [R.CODE_HEALTH_CLAIM], False))                          # 같은 두 줄이 본문이면 한 문장으로 이어 읽혀 막힌다

    def test_a_text_without_a_continuation_line_is_judged_exactly_as_before_and_the_joined_pass_adds_nothing(self):
        answers = (answer(P1 + " " + HEALTH), answer(P1, P2), answer(P1 + f' "{QUOTE}" ' + HEALTH + " 서울대학교병원 김철수 박사."), blk(1, "소제목: " + HEADINGS[0], "문단: " + CALM_SENTENCES[0], "문단: " + CALM_SENTENCES[1]))
        for text in [first(one, self.request).text for one in answers]:                              # 검사에 넘어가는 글은 제안의 글(표지 줄 없이 라벨 줄만)이다
            self.assertNotIn("\n[[", text)
            view = rules.TextView(text)
            grounds = RP._grounds(self.request)
            self.assertEqual(RP._joined_findings(view, grounds, rules.KIND_BODY), [], text[:20])
            self.assertEqual(RP._extra_findings(text, self.request), RP._health_findings(view) + RP._quote_findings(view, grounds) + RP._name_findings(view, grounds), text[:20])

    def test_the_same_sentence_is_reported_once_when_a_continuation_line_follows_it(self):
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + P1 + " " + HEALTH, "다음 줄이에요."), self.request)
        self.assertEqual(len([finding for finding in item.verdict.findings if finding.code == R.CODE_HEALTH_CLAIM]), 1)
        self.assertEqual(codes(item), [R.CODE_HEALTH_CLAIM])
        item = first(blk(1, "소제목: " + HEADINGS[0], "문단: " + EVIDENCE_SENTENCES[1], "다음 줄이에요."), self.request)
        self.assertEqual(len([finding for finding in item.verdict.findings if finding.code == R.CODE_HEALTH_EVIDENCE]), 1)

    def test_covers_means_the_same_kind_or_a_stop_over_an_evidence_on_overlapping_places_only(self):
        claim, evidence, quote = (RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", 10, 20, 1), RP._gate_finding(R.CODE_HEALTH_EVIDENCE, "health_evidence", 12, 18, 1),
                                  RP._gate_finding(R.CODE_UNGROUNDED_QUOTE, "quote", 10, 20, 1))
        self.assertTrue(RP._covers(claim, evidence))                                               # 더 센 단정이 같은 곳의 근거 확인을 덮는다
        self.assertFalse(RP._covers(evidence, claim))                                              # 거꾸로는 아니다
        self.assertTrue(RP._covers(claim, claim))
        self.assertTrue(RP._covers(evidence, evidence))
        self.assertFalse(RP._covers(claim, quote))                                                 # 종류가 다르면 덮지 않는다
        self.assertFalse(RP._covers(quote, claim))
        for start, end in ((0, 10), (20, 30), (0, 5), (25, 40)):                                    # 맞닿기만 하거나 떨어진 자리는 겹치지 않는다
            other = RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", start, end, 1)
            self.assertFalse(RP._covers(claim, other), (start, end))
        for start, end in ((9, 11), (19, 21), (0, 30), (10, 11), (19, 20)):                         # 한 글자라도 겹치면 겹친다
            other = RP._gate_finding(R.CODE_HEALTH_CLAIM, "health_stop", start, end, 1)
            self.assertTrue(RP._covers(claim, other), (start, end))

    def test_many_wrapped_lines_stay_in_bounded_time(self):
        lines = [f"문장 {n} 은 평범한 안내예요" for n in range(600)]                                     # 마침표 없이 줄만 바꾼 600줄 — 이어 보면 한 덩어리
        start = time.perf_counter()
        verdict = RP._check(split_answer(*lines), rules.KIND_BODY, None, self.request, None, ())
        elapsed = time.perf_counter() - start
        self.assertFalse(any(item.code == R.CODE_HEALTH_CLAIM for item in verdict.findings))
        self.assertLess(elapsed, 60, elapsed)


# ---- 이유 코드·사용자에게 보이는 글 -----------------------------------------------------------------------------------------------------
class ReasonsTest(Base):
    def test_the_extra_codes_are_pinned_by_name_and_are_not_ai4_codes(self):
        self.assertEqual(R.EXTRA_BLOCK_CODES, ("HEALTH_CLAIM", "UNGROUNDED_QUOTE"))
        self.assertEqual(R.EXTRA_REVIEW_CODES, ("UNGROUNDED_NAME", "HEALTH_EVIDENCE"))
        self.assertEqual((R.CODE_HEALTH_CLAIM, R.CODE_UNGROUNDED_QUOTE, R.CODE_UNGROUNDED_NAME, R.CODE_HEALTH_EVIDENCE), ("HEALTH_CLAIM", "UNGROUNDED_QUOTE", "UNGROUNDED_NAME", "HEALTH_EVIDENCE"))
        self.assertEqual(len(EXTRA_CODES), len(set(EXTRA_CODES)))
        self.assertEqual(set(R.EXTRA_BLOCK_CODES) & set(R.EXTRA_REVIEW_CODES), set())                  # 한 코드는 한 등급이다
        for code in EXTRA_CODES:
            self.assertNotIn(code, rules.CODE_LEVELS)                                       # AI-4 의 이유 코드 17개는 그대로 — 이 셋은 이 패키지 것이다
        self.assertEqual((len(rules.BLOCK_CODES), len(rules.CODE_LEVELS)), (13, 17))
        self.assertEqual(set(RP.GATE_LABELS), set(EXTRA_CODES))

    def test_the_reason_names_are_the_ai4_blocks_plus_exactly_the_two_extras(self):
        ai4_block, ai1b_extra = set(rules.BLOCK_CODES), {"HEALTH_CLAIM", "UNGROUNDED_QUOTE"}
        self.assertEqual(set(R.REASON_NAMES), ai4_block | ai1b_extra)
        self.assertEqual(ai4_block & ai1b_extra, set())
        self.assertEqual(ai1b_extra, set(R.EXTRA_BLOCK_CODES))
        self.assertNotIn("UNGROUNDED_NAME", R.REASON_NAMES)                                  # 확인 권장은 '넣지 못한 이유' 가 아니다
        self.assertNotIn("HEALTH_EVIDENCE", R.REASON_NAMES)
        self.assertEqual(len(R.REASON_NAMES), 15)                                            # 이름표는 막힘 코드뿐 — AI-4 열셋 + 더한 막힘 둘
        self.assertEqual(len(set(R.REASON_NAMES.values())), len(R.REASON_NAMES))

    def test_the_new_sentences_a_person_sees_are_these(self):
        self.assertEqual(R.REASON_NAMES[R.CODE_HEALTH_CLAIM], "건강 효과를 단정한 문장")
        self.assertEqual(R.REASON_NAMES[R.CODE_UNGROUNDED_QUOTE], "재료에 없던 인용문")
        self.assertEqual(RP.GATE_LABELS, {R.CODE_HEALTH_CLAIM: ("건강 효과를 단정한 말이 있어요", "건강 단정"), R.CODE_HEALTH_EVIDENCE: ("건강 효과 말이 있어요 — 근거를 확인해 주세요", "건강 근거 확인"),
                                          R.CODE_UNGROUNDED_QUOTE: ("요청에 없던 인용문이 있어요", "근거 없는 인용"), R.CODE_UNGROUNDED_NAME: ("요청에 없던 기관·사람 이름 같은 말이 있어요", "이름 확인")})
        shown = [R.REASON_NAMES[R.CODE_HEALTH_CLAIM], R.REASON_NAMES[R.CODE_UNGROUNDED_QUOTE]] + [text for pair in RP.GATE_LABELS.values() for text in pair]
        for text in shown:
            self.assertNotRegex(text, r"[A-Za-z0-9_]")                                       # 코드 이름·개발 용어가 화면에 없다
        item = first(answer(P1 + " " + HEALTH + f' "{QUOTE}"'), self.request)
        self.assertEqual(M.for_proposal(item).text, "이 제안은 글에 넣을 수 없어요: 건강 효과를 단정한 문장 1곳(문장 보기), 재료에 없던 인용문 1곳(문장 보기).")

    def test_every_block_code_has_a_sentence_that_names_it(self):
        for code in rules.BLOCK_CODES + R.EXTRA_BLOCK_CODES:
            finding = RP._gate_finding(code, "x", 0, 1, 1) if code in R.EXTRA_BLOCK_CODES else rules.make_finding(code, "x", "라벨", 0, 1, 1)
            text = M.for_proposal(make_proposal([finding])).text
            self.assertEqual(text, f"이 제안은 글에 넣을 수 없어요: {R.REASON_NAMES[code]} 1곳(문장 보기).", code)

    def test_the_longest_realistic_reason_line_still_fits_the_message_slot(self):
        """한 제안이 동시에 걸릴 수 있는 막힘 이유(글을 읽지 않고 닫는 넷은 나머지와 함께 나오지 않는다)를 전부 한 문장에 넣어도 이유 칸 상한(300자)을 안 넘어 일반 문구로 바뀌지 않는다."""
        together = [code for code in R.REASON_NAMES if code not in RP._UNREAD]
        self.assertEqual(len(together), len(R.REASON_NAMES) - 4)
        findings = []
        for number, code in enumerate(together):
            for place in range(9):                                                         # 코드마다 아홉 곳 — 합쳐 100건을 안 넘는다
                at = number * 100 + place * 2
                if code in R.EXTRA_BLOCK_CODES:
                    findings.append(RP._gate_finding(code, "x", at, at + 1, 1))
                else:
                    findings.append(rules.make_finding(code, "x", "라벨", at, at + 1, 1))
        self.assertLessEqual(len(findings), rules.MAX_FINDINGS)
        text = M.for_proposal(make_proposal(findings)).text
        self.assertNotIn("확인할 것", text)
        for code in together:
            self.assertIn(R.REASON_NAMES[code] + " 9곳(문장 보기)", text)
        reasons = text[len("이 제안은 글에 넣을 수 없어요: "):-1]
        self.assertLessEqual(len(reasons), 300)

    def test_the_next_request_names_the_new_reasons_and_drops_the_review_only_one(self):
        request = R.build_request([make_info(), R.Structure(HEADINGS), R.Improvements((LENGTH,)), R.BlockedKinds((R.CODE_HEALTH_CLAIM, R.CODE_UNGROUNDED_QUOTE, R.CODE_UNGROUNDED_NAME, R.CODE_HEALTH_EVIDENCE))])
        self.assertIsInstance(request, R.Request)
        note = [line for line in request.text.split("\n") if "지난 답에서 글에 넣지 못한 이유:" in line]
        self.assertEqual(len(note), 1)
        self.assertIn("지난 답에서 글에 넣지 못한 이유: 건강 효과를 단정한 문장, 재료에 없던 인용문. 이번에는 이런 문장을 쓰지 마세요.", note[0])
        self.assertEqual(sorted(item.where for item in request.dropped), ["blocked:3", "blocked:4"])      # 확인 권장 이름 둘(이름 확인·건강 근거 확인)은 요청서에 넣지 않는다(알 수 없는 코드로 버려짐)

    def test_a_reading_hands_the_new_codes_to_the_next_request(self):
        text = answer(P1 + " " + HEALTH) + "\n" + blk(2, "소제목: (없음)", "문단: " + P2)
        reading = RP.read_answer(text, self.request)
        self.assertEqual((reading.block_codes, reading.counts.blocked), ((R.CODE_HEALTH_CLAIM,), 1))
        again = R.build_request([make_info(), R.Structure(HEADINGS), R.Improvements((LENGTH, INTRO)), R.BlockedKinds(reading.block_codes)])
        self.assertIsInstance(again, R.Request)
        self.assertEqual(again.dropped, ())


# ---- 한 바퀴(복사→붙여넣기) --------------------------------------------------------------------------------------------------------------
class EndToEndTest(Base):
    def test_the_fake_assistant_text_still_passes_every_gate(self):
        request = make_request(LENGTH, INTRO, TITLE, ask="마무리를 짧게 부탁합니다")
        got = P.ask_once(P.FakeAssistant("ok"), request)
        reading = RP.read_answer(got.text, request)
        self.assertEqual((reading.status, reading.counts.proposals, reading.counts.blocked), (RP.STATUS_OK, len(request.items), 0))
        for item in reading.proposals:
            self.assertEqual(extras_of(item), [], item.kind)
            self.assertFalse(item.verdict.blocked, item.kind)

    def test_a_clean_paragraph_with_a_grounded_quote_and_a_known_name_passes_and_a_bad_one_does_not(self):
        request = make_request(facts="서울대학교병원 안내를 참고해요 " + FACT)
        good = first(answer(P1 + f' 서울대학교병원 안내가 있어요. "{FACT}" 라는 말이 있어요.'), request)
        self.assertEqual(extras_of(good), [])
        for bad in (HEALTH, f'"{QUOTE}"'):
            self.assertFalse(first(answer(P1 + " " + bad), request).selectable, bad)


if __name__ == "__main__":
    unittest.main()
