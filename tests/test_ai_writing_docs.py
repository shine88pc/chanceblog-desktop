"""'AI 글쓰기 길' 문서 묶음 시험 — AI-0 문서 갈래(운영자 확인 071, 2026-12-03, 이슈 #322·정정 #324).

글 품질 보완(다섯째 선택 보조 용도)의 방향·재료·화면 흐름이 문서에서 흩어지거나 뒤집히지 않게, 그리고 승인 범위 밖 약속이 문서에 끼지 않게 못 박는다.
문서와 소스 글자만 읽는다(앱 모듈을 가져오지 않고 네트워크·비밀·창이 없다). 지키는 것은 다음이다:
  1) 결정 D-1100–D-1109 가 한 번씩 순서대로 있고 상태 칸에 승인(확인 071)이 적혀 있으며, 코드가 생기기 전에는 '구현 전' 이라고 말한다.
  2) 옛 행(D-15·D-07·D-289)은 고치지 않았고 새 행이 '대체한다' 고 밝혔다.
  3) 운영자 정정(이슈 #324)의 흐름 — 체크 → `프롬프트` 칸과 `보완하기` → 누를 때만 진행 → 좌우 나란히 → `이대로 사용`·`추가 보완`·`되돌리기` — 이 못 박혔고 폐기된 '자동 준비' 말이 없다.
  4) 승인 범위 밖(직접 호출·고른 문단·켜기·자동 호출)은 '별도 확인·승인되기 전에는 약속하지 않는다' 로만 나오고 접속 이름이 문서에 없다.
  5) 점검표 지표 15개의 이름·'AI 도움' 구분이 표와 3절에서 같고, 기준 숫자를 문서에 복제하지 않았다.
  6) 요청서 문서의 고정 지침 일곱·출력 표지·보내기 전 점검 P0–P8·실패 문장 표가 있다.
  7) 문서가 코드에 대해 하는 말(이름이 있다·폴더가 없다)이 지금 소스 나무와 맞는다 — 코드가 생기면 이 시험이 알려 문서를 함께 고치게 한다.
"""
import re
import unittest
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "chanceblog_desktop"
TILDE = chr(0x7E)                                    # 물결표는 이 시험에도 직접 쓰지 않는다(문서 규칙 — 시험이 문서에서 찾는 글자라 조각으로 만든다)
SCHEME = "https?" + ":" + "//"
APPROVAL = "확정(운영자 확인 071, 2026-12-03, 이슈 #322)"
NEW_IDS = tuple(f"D-{number}" for number in range(1100, 1110))
GRADES = {"D-1100": "T3", "D-1101": "T3", "D-1102": "T3", "D-1103": "T2", "D-1104": "T2", "D-1105": "T2", "D-1106": "T2", "D-1107": "T2", "D-1108": "T2", "D-1109": "T2"}
ASSIST_HEADING = "## 7. 선택 보조 AI"

# 운영자 정정(이슈 #324)이 폐기한 말과 옛 화면 이름 — 새로 쓴 문서 어디에도 없어야 한다
REVOKED = (
    "자동으로 요청서", "요청서를 자동으로", "자동 준비", "자동으로 준비", "자동으로 호출", "자동 호출", "초안이 만들어질 때", "바뀔 때마다 요청서",
    "`세부 요청`", "AI 로 보완하기", "`반영` 을", "`반영` 단추", "선택한 것 반영", "모두 버리기",
)
# 이 길의 옛 표현만 — 다른 문서 전체에서도 없어야 하는 말(다른 기능이 쓸 수 있는 흔한 말은 넣지 않는다 — 그런 말은 위 REVOKED 로 새로 쓴 글에서만 본다)
REVOKED_ANYWHERE = ("자동으로 요청서", "요청서를 자동으로", "AI 로 보완하기")
# 접속 이름은 새 문서에 없어야 한다(이 길은 접속이 없고, 직접 호출은 별도 확인 072 의 몫이다)
NET_NAMES = ("NET_AI_ASSIST", "generativelanguage")


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def section(text, heading):
    """`heading` 으로 시작하는 `## ` 절의 본문(다음 `## ` 절 앞까지). 절이 없으면 그 자리에서 시험이 실패한다."""
    start = text.find("\n" + heading)
    if start == -1:
        raise AssertionError(f"절이 없다: {heading}")
    body = text[start + 1:]
    end = body.find("\n## ", len(heading))
    return body if end == -1 else body[:end]


@lru_cache(maxsize=None)
def decision_rows():
    """{번호: 행 한 줄}과 파일 속 순서."""
    found, order = {}, []
    for line in read("docs/DECISIONS.md").splitlines():
        match = re.match(r"^\| (D-\d+) \| ", line)
        if match:
            order.append(match.group(1))
            found[match.group(1)] = line
    return found, order


def row(number):
    return decision_rows()[0][number]


def status_of(line):
    return line.rsplit(" | ", 1)[1]


def new_rows_text():
    return "\n".join(row(number) for number in NEW_IDS)


def corpus():
    """이 묶음이 새로 쓴 글이 있는 곳 — (이름, 글)."""
    return [
        ("DECISIONS D-1100–D-1109", new_rows_text()),
        ("AI_QUALITY.md", read("docs/AI_QUALITY.md")),
        ("AI_REQUEST.md", read("docs/AI_REQUEST.md")),
        ("ARCHITECTURE.md §7", section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)),
    ]


def status_line(text):
    return next(line for line in text.splitlines() if line.startswith("상태:"))


class DecisionRowsTest(unittest.TestCase):
    """D-1100–D-1109 — 번호·상태 칸·모양·등급."""

    def test_the_ten_rows_exist_exactly_once_and_in_ascending_order(self):
        _, order = decision_rows()
        for number in NEW_IDS:
            self.assertEqual(order.count(number), 1, number)
        positions = [order.index(number) for number in NEW_IDS]
        self.assertEqual(positions, sorted(positions), "D-1100–D-1109 는 번호 순서대로 있어야 한다")

    def test_every_row_carries_the_approval_in_the_status_cell(self):
        for number in NEW_IDS:
            with self.subTest(row=number):
                self.assertIn(APPROVAL, status_of(row(number)))

    def test_rows_say_not_built_yet_while_the_assist_package_does_not_exist(self):
        if (SRC / "assist").is_dir():
            self.skipTest("assist/ 가 생겼다 — 구현 갈래가 해당 행의 상태 칸을 고쳤는지는 병합 검증에서 본다")
        for number in NEW_IDS:
            with self.subTest(row=number):
                self.assertIn("구현 전", status_of(row(number)), "구현이 없는 동안 상태 칸은 '구현 전' 이라고 말해야 한다")

    def test_rows_obey_the_decision_table_shape_rules(self):
        for number in NEW_IDS:
            line = row(number)
            with self.subTest(row=number):
                self.assertEqual(line.count(" | "), 3, "한 행은 칸 넷(번호·날짜·내용·상태)이다 — 내용 안에 ' | ' 를 쓰지 않는다")
                self.assertTrue(line.endswith(" |"))
                self.assertNotIn(TILDE, line)
                self.assertNotIn("{" * 2, line)
                self.assertIsNone(re.search(SCHEME, line))
                self.assertEqual(line.count("`") % 2, 0, "백틱이 짝이 맞아야 한다")
                self.assertTrue(re.match(r"^\| D-\d+ \| 2026-12-03 \| \*\*", line), "날짜는 승인 날짜이고 내용은 굵은 제목으로 시작한다")

    def test_each_row_names_its_change_grade_and_the_policy_rows_are_t3(self):
        for number, grade in GRADES.items():
            with self.subTest(row=number):
                found = re.search(r"변경 등급 (T\d)", row(number))
                self.assertIsNotNone(found, "행에 '변경 등급 T#' 이 적혀 있어야 한다")
                self.assertEqual(found.group(1), grade)

    def test_only_this_bundle_numbers_are_claimed_and_the_next_lane_numbers_stay_free_of_this_bundle(self):
        found, _ = decision_rows()
        for number in NEW_IDS:
            self.assertIn("2026-12-03", found[number][:30])
        # D-1110 이후는 다른 갈래(AI-2·AI-3·AI-4)의 번호다 — 이 묶음의 문서가 그 번호를 이미 있는 것처럼 인용하지 않는다
        later = re.compile(r"D-11(1\d)\b")
        for name, text in corpus():
            with self.subTest(place=name):
                self.assertIsNone(later.search(text), "D-1110 이후 번호는 해당 구현 갈래가 쓴다 — 이 묶음의 글에서 인용하지 않는다")


class OldRowsStayTest(unittest.TestCase):
    """옛 행은 고치지 않고 새 행이 대체한다고 밝힌다."""

    def test_the_old_rows_keep_the_words_the_layout_test_and_this_bundle_rely_on(self):
        d15, d07, d289 = row("D-15"), row("D-07"), row("D-289")
        for needle in ("AI Router", "제외", "선택 보조", "선택 보조 기능에 한정", "기본값은 비활성", "최소한의 선택형 인터페이스"):
            self.assertIn(needle, d15, needle)
        self.assertIn("필요성이 확인되기 전에는 만들지 않는다", d07)
        self.assertIn("AI 본문 다듬기", d289)

    def test_d1100_cites_the_old_rows_and_says_the_later_decision_replaces_them(self):
        text = row("D-1100")
        for needle in ("D-15", "D-07", "D-289", "D-18", "D-31", "이후 결정이 대체한다", "AI Router"):
            self.assertIn(needle, text, needle)
        self.assertIn("행 글자는 고치지 않는다", text)

    def test_d1100_names_the_five_uses_the_copy_method_and_the_order(self):
        text = row("D-1100")
        for needle in (
            "다섯째 '글 품질 보완(선택, 복사 방식)'", "AI 없이도 끝까지 간다", "앱은 인터넷으로 아무것도 보내지 않는다", "기본값은 꺼짐이다",
            "같은 주제의 글 5개", "나아지지 않으면 멈추고 알린다", "**순서(T3)**", "문서 정정", "독립 검증", "병합은 운영자",
        ):
            self.assertIn(needle, text, needle)


class ScreenFlowPinsTest(unittest.TestCase):
    """운영자 정정(이슈 #324) — 체크 → 프롬프트 칸과 보완하기 → 누를 때만 진행 → 좌우 나란히 → 세 단추."""

    FLOW_WORDS = ("`AI 자동 보완`", "`프롬프트`", "`보완하기`", "`이대로 사용`", "`추가 보완`", "`되돌리기`", "`AI 반영 전으로`")

    def test_d1109_pins_the_corrected_flow(self):
        text = row("D-1109")
        for needle in self.FLOW_WORDS + (
            "처음에는 해제다", "앱 설정에 저장되어", "켜면 곧바로", "**`보완하기` 를 누를 때만 진행한다.**", "체크를 켠 것만으로는 아무것도 준비하거나 부탁하지 않고",
            "기존 초안 글 카드는 최소화", "기존 글(왼쪽)과 보완 글(오른쪽)을 좌우로 나란히", "**앱이 점검표의 보완 전·후 수치를 견줘 만든다**", "AI 의 자기 설명이 아니라",
            "관문을 통과한 제안만 한 번에 글에 넣는다", "사람이 눌러야만 들어가고", "글 하나당 최대 3번", "저장하기 전까지는 확실히 된다", "`content/schema_guard.py`",
            "300자까지", "`자동 — 부족한 곳부터`", "`분량 채우기`", "`도입부 쓰기`", "`소제목·구조 잡기`", "`제목 후보`", "별도 확인 072", "승인되기 전에는 약속하지 않는다",
        ):
            self.assertIn(needle, text, needle)
        self.assertNotIn("같은 말 줄이기`", text.split("⑩")[0], "같은 말 줄이기는 글 문단이 있어야 부탁할 수 있어 이 범위의 드롭다운에 없다")

    def test_d1102_makes_the_prompt_box_the_user_request_item_for_first_and_additional_requests(self):
        text = row("D-1102")
        for needle in (
            "**사용자 부탁(프롬프트 칸)**", "`프롬프트` 칸", "300자 이하", "첫 요청과 `추가 보완` 요청이 같은 칸", "그대로** 들어간다", "`자동 — 부족한 곳부터`",
            "'개인 정보나 글 문장은 적지 마세요' 안내", "미리보기에 그대로 보인다", "알려진 한계", "구분할 수 없다", "'세부 요청' 이라 부른 칸과 같은 칸이다",
        ):
            self.assertIn(needle, text, needle)

    def test_d1102_lists_allowed_and_forbidden_materials_and_never_post_sentences(self):
        text = row("D-1102")
        for needle in ("**허용**", "**금지**", "소제목 **이름**", "사용자가 초안을 만들 때 직접 적은 사실", "시기 신호", "관문에 걸린 **종류의 이름**", "D-289 ㉦"):
            self.assertIn(needle, text, needle)
        for needle in ("사진 파일", "참고 글 보관함의 글", "클라우드 사실(Fact) 글", "진단 정보·오류 기록·로그", "개인정보"):
            self.assertIn(needle, text, needle)
        self.assertIn("**게시 전 글 문장은 어떤 경우에도 요청서에 넣지 않는다.**", text)
        self.assertIn("예외(고른 문단)는 어느 승인에도 없고", text)

    def test_the_click_only_rule_is_said_in_every_place_that_describes_the_flow(self):
        architecture = section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)
        request = read("docs/AI_REQUEST.md")
        self.assertIn("`보완하기` 를 누를 때에만 요청서가 준비된다", architecture)
        self.assertIn("저절로 준비하는 일은 없다", architecture)
        self.assertIn("**요청서를 준비하거나 AI 에게 부탁하는 시점은 `보완하기` 와 `추가 보완` 을 누를 때뿐이다.**", request)
        self.assertIn("**체크를 켠 것만으로 앱이 요청서를 준비하거나 무언가를 부탁하는 일은 없다.**", request)
        self.assertIn("요청서는 `보완하기`·`추가 보완` 을 누를 때 만들어진다", request)
        self.assertIn("**`보완하기`·`추가 보완` 을 누르기 전에는 요청서 만들기 0건**", request)

    def test_the_revoked_auto_prepare_wording_and_old_screen_names_are_nowhere(self):
        for name, text in corpus():
            for phrase in REVOKED:
                with self.subTest(place=name, phrase=phrase):
                    self.assertNotIn(phrase, text)
        for rel in ("README.md", "docs/PLATFORM_POLICY.md", "docs/SECURITY.md", "docs/UI_POST_FLOW.md"):
            text = read(rel)
            for phrase in REVOKED_ANYWHERE:
                with self.subTest(place=rel, phrase=phrase):
                    self.assertNotIn(phrase, text)

    def test_the_side_by_side_result_screen_and_its_summary_are_described_in_the_request_and_quality_docs(self):
        request, quality = read("docs/AI_REQUEST.md"), read("docs/AI_QUALITY.md")
        for needle in ("기존 초안 글 카드는 최소화(접힘)", "기존 글(왼쪽)과 보완 글(오른쪽", "`이런 부분이 보완됐어요` 요약", "앱이 점검표의 보완 전·후 수치를 견줘 만든다", "글 하나당 최대 3번"):
            self.assertIn(needle, request, needle)
        for needle in ("`이런 부분이 보완됐어요` 요약", "AI 의 자기 설명이 아니라 앱이 센 값", "<전 글자 수>자 → <후 글자 수>자"):
            self.assertIn(needle, quality, needle)


class RowSentencesTest(unittest.TestCase):
    """D-1101·D-1103·D-1105·D-1106·D-1107 — 이 행들이 못 박는 핵심 문장."""

    def test_d1101_makes_the_proposal_unverified_and_the_only_road_into_the_post_a_human_press(self):
        text = row("D-1101")
        for needle in (
            "'제안(미검증)'", "글에 들어가는 길은 한 가지", "`이대로 사용` 을 누르는 것이다", "막힌 제안은 고를 수 없다", "`되돌리기`(`AI 반영 전으로`)", "같은 관문(비밀·분량·금칙·형식·'지어내지 않기')을 다시 통과",
            "AI 반영 글이라고 승인 조건이 약해지지 않는다", "AI 가 승인·올리기·설정 변경·파일 쓰기를 하는 길은 없다", "'결정·승인·게시에는 쓰지 않는다 — 글에는 사람이 좌우로 나란히 보고",
        ):
            self.assertIn(needle, text, needle)

    def test_d1103_marks_ai_use_and_keeps_the_default_disclosure_for_rule_drafts(self):
        text = row("D-1103")
        for needle in ("`AI 반영함`", "끌 수 없다", "`ai_assisted=True` 를 기본으로 받는다", "저장 칸이 옛 판 읽기와 백업 형식에 미치는 영향", "`content/schema_guard.py`"):
            self.assertIn(needle, text, needle)

    def test_d1106_reads_criteria_from_code_and_never_copies_them(self):
        text = row("D-1106")
        for needle in ("지표 15개", "`AI_QUALITY.md`", "**읽는다** — 문서나 코드에 복제하지 않는다", "참고 신호", "AI 에 맡기지 않고 사람이 직접 고친다", "말투 일관성의 '부족' 기준은 아직 정해지지 않았다"):
            self.assertIn(needle, text, needle)

    def test_d1107_splits_blocking_from_confirm_and_states_where_the_leak_check_runs_today(self):
        text = row("D-1107")
        for needle in (
            "**넣을 수 없음(막힘)**", "**확인 권장**", "`check/claims.py`", "요청서에 없던 숫자·인용·고유명사", "AI 흘림 문구가 본문에 남은 것", "본문 속 AI 흘림은 지우지 않고 반려한다",
            "`service/gate.py` 의 `LEAK_PATTERNS`", "Pages 글 검사에만 쓰이고 네이버 글 경로에는 없다", "구현 갈래 AI-4",
        ):
            self.assertIn(needle, text, needle)

    def test_d1105_makes_the_request_doc_the_source_and_checks_run_before_copying(self):
        text = row("D-1105")
        for needle in ("정본은 [`AI_REQUEST.md`](AI_REQUEST.md)", "복사하기 전에도 돈다", "요청서 본문은 로그·진단 정보·백업에 남기지 않는다", "'형식 못 읽음' 으로 닫고", "무료 AI 서비스는 보낸 내용을 서비스 개선에 쓰거나 사람이 읽을 수 있어요"):
            self.assertIn(needle, text, needle)


class ApprovalLimitsTest(unittest.TestCase):
    """승인 범위 밖(직접 호출·고른 문단·켜기·자동 호출)은 '별도 확인 072·어느 승인에도 없다' 로만 나온다."""

    def test_net_names_are_not_in_any_new_text(self):
        for name, text in corpus():
            for word in NET_NAMES:
                with self.subTest(place=name, word=word):
                    self.assertNotIn(word, text)

    def test_direct_call_is_only_named_as_the_separate_072_road_that_is_off(self):
        for name, text in corpus():
            for line in text.splitlines():
                if "직접 호출" in line:
                    with self.subTest(place=name):
                        self.assertIn("072", line, "직접 호출은 별도 확인 072 의 길로만 이름이 나온다")
                        self.assertTrue(("켜기 전" in line) or ("이 결정이 아니라" in line) or ("이 문서의 흐름이 아니다" in line), "켜기 전에는 앱에 없다·이 흐름이 아니다 를 같이 말한다")

    def test_chosen_paragraphs_and_outside_trends_are_only_named_as_not_approved(self):
        for name, text in corpus():
            for line in text.splitlines():
                if "고른 문단" in line:
                    with self.subTest(place=name):
                        self.assertIn("어느 승인에도 없", line)
        self.assertIn("외부 검색어 트렌드 연결은 어느 승인에도 없다", row("D-1100"))

    def test_no_text_promises_a_default_on_ship_or_an_auto_call(self):
        flow = row("D-1109")
        self.assertIn("켜기(출하 때 켜진 채 내보내기)·앱이 스스로 하는 호출·글 문단을 AI 에게 보여 주는 일", flow)
        self.assertIn("약속하지 않는다", flow)
        for name, text in corpus():
            if name == "DECISIONS D-1100–D-1109":
                text = text.replace(flow, "")                       # 위 한 문장 말고는 어느 새 글에도 '켜진 채 내보' 가 없다
            with self.subTest(place=name):
                self.assertNotIn("켜진 채 내보", text)
                self.assertNotIn("기본으로 켠", text)

    def test_the_072_road_is_described_as_build_and_test_only_with_the_switch_off(self):
        text = row("D-1100")
        for needle in ("별도 확인 072(이슈 #323)", "만들고 시험하는 데까지(스위치는 꺼진 채)", "켜기는 새 번호로 따로 묻는다", "구현 갈래 AI-2"):
            self.assertIn(needle, text, needle)
        request = read("docs/AI_REQUEST.md")
        for needle in ("별도 확인 072(이슈 #323)", "만들고 시험하는 데까지만 승인됐으며 스위치는 꺼진 채다", "켜기는 새 번호로 따로 묻고"):
            self.assertIn(needle, request, needle)


class QualityDocTest(unittest.TestCase):
    """AI_QUALITY.md — 지표 15개와 'AI 도움' 구분."""

    NAMES = (
        "분량", "구조", "도입부", "되풀이", "글 모양 깨짐", "AI 흘림", "지어내지 않기", "건강·금융·법률 단정", "비슷함·중복", "제목", "말투 일관성", "시기 맞음", "사용자 사실 반영",
        "비밀·개인 정보", "AI 활용 표시",
    )
    HELP = {1: "조건부", 2: "예", 3: "예", 4: "아니오", 5: "아니오", 6: "해당 없음", 7: "아니오", 8: "아니오", 9: "조건부", 10: "예", 11: "아니오", 12: "조건부", 13: "예", 14: "절대 아니오", 15: "해당 없음"}
    ROW = re.compile(r"^\| (\d+) \| ([^|]+?) \| ([^|]*?) \| ([^|]*?) \| ([^|]*?) \| ([^|]*?) \|$")

    def table(self):
        body = section(read("docs/AI_QUALITY.md"), "## 2. 지표 15개")
        found = {}
        for line in body.splitlines():
            match = self.ROW.match(line)
            if match:
                found[int(match.group(1))] = match.groups()[1:]
        return found

    def test_the_table_has_the_fifteen_indicators_in_order_with_the_agreed_names(self):
        found = self.table()
        self.assertEqual(sorted(found), list(range(1, 16)))
        self.assertEqual([found[number][0] for number in range(1, 16)], list(self.NAMES))
        self.assertIn("15", row("D-1106"))

    def test_the_ai_help_column_matches_the_agreed_split(self):
        found = self.table()
        for number, expected in self.HELP.items():
            with self.subTest(indicator=number):
                self.assertTrue(found[number][4].startswith(expected), f"지표 {number} 의 'AI 도움' 은 '{expected}' 로 시작해야 한다: {found[number][4][:30]}")

    def test_section_three_lists_the_same_split_as_the_table(self):
        body = section(read("docs/AI_QUALITY.md"), "## 3. AI 에게 맡기는 것과 맡기지 않는 것")
        groups = {"예": {2, 3, 10, 13}, "조건부": {1, 9, 12}, "아니오": {4, 5, 7, 8, 11, 14}, "해당 없음": {6, 15}}
        for label, expected in groups.items():
            line = next(item for item in body.splitlines() if item.startswith(f"- **{label}**"))
            with self.subTest(label=label):
                self.assertEqual({int(number) for number in re.findall(r"\((\d+)\)", line)}, expected)
        table_groups = {label: {n for n, expected in self.HELP.items() if expected.endswith(label) and (label != "예" or expected == "예")} for label in groups}
        self.assertEqual(table_groups, groups, "표의 구분과 3절의 묶음이 같아야 한다")

    def test_the_four_things_the_ai_must_never_be_given_are_marked_no(self):
        found = self.table()
        for number in (4, 5, 7, 8, 11, 14):
            self.assertTrue(found[number][4].startswith(("아니오", "절대 아니오")), number)
        self.assertTrue(found[14][4].startswith("절대 아니오"))

    def test_the_status_line_does_not_claim_more_than_the_tree_has(self):
        line = status_line(read("docs/AI_QUALITY.md"))
        self.assertTrue(line.startswith("상태: 설계 확정"), line)
        if not (SRC / "content" / "quality.py").is_file():
            self.assertIn("구현 전", line, "점검표 계산 모듈(content/quality.py)이 없는 동안 상태 줄은 '구현 전' 이라고 말한다")
        self.assertIn("AI-1a", line)

    def test_criteria_numbers_are_read_from_code_and_not_copied_into_the_docs(self):
        gate = (SRC / "service" / "gate.py").read_text(encoding="utf-8")
        body = (SRC / "content" / "draft_body.py").read_text(encoding="utf-8")
        values = []
        length_min = re.search(r"^LENGTH_MIN\s*=\s*\{([^}]*)\}", gate, re.M)
        self.assertIsNotNone(length_min, "service/gate.py 의 LENGTH_MIN 이 사라졌다 — 문서의 인용을 함께 고친다")
        values += [int(value) for value in re.findall(r"\d+", length_min.group(1))]
        for name in ("LOW_CHARS", "HIGH_SPACED"):
            found = re.search(rf"^{name}\s*=\s*(\d+)", body, re.M)
            self.assertIsNotNone(found, f"content/draft_body.py 의 {name} 이 사라졌다 — 문서의 인용을 함께 고친다")
            values.append(int(found.group(1)))
        for rel in ("docs/AI_QUALITY.md", "docs/AI_REQUEST.md"):
            text = read(rel)
            for value in values:
                for form in {str(value), f"{value:,}"}:
                    with self.subTest(doc=rel, number=form):
                        self.assertIsNone(re.search(rf"(?<![\d,.]){re.escape(form)}\s*자", text), "코드가 정한 기준 숫자를 문서에 복제하지 않는다 — 이름만 적고 코드가 읽는다")

    def test_decision_d1104_states_the_value_the_code_still_has(self):
        rules = (SRC / "ui" / "core" / "draft_rules.py").read_text(encoding="utf-8")
        found = re.search(r"^UNCHANGED_BELOW\s*=\s*(\d+)", rules, re.M)
        self.assertIsNotNone(found, "ui/core/draft_rules.py 의 UNCHANGED_BELOW 가 사라졌다 — D-1104 를 새 결정으로 고친다")
        self.assertIn(f"{found.group(1)}자 미만", row("D-1104"), "D-1104 가 말하는 기준이 코드의 값과 다르다 — 행을 새 결정으로 고친다")
        self.assertIn("ui/core/draft_rules.py", row("D-1104"))


class RequestDocTest(unittest.TestCase):
    """AI_REQUEST.md — 고정 지침 일곱·출력 표지·보내기 전 점검 P0–P8·실패 문장 표."""

    def test_the_eleven_sections_are_in_order(self):
        text = read("docs/AI_REQUEST.md")
        headings = re.findall(r"^## (\d+)\. ", text, re.M)
        self.assertEqual(headings, [str(number) for number in range(1, 12)])

    def test_the_seven_fixed_instructions_are_in_the_first_code_block_of_section_three(self):
        body = section(read("docs/AI_REQUEST.md"), "## 3. 고정 지침 일곱")
        block = body.split("```")[1]
        numbered = re.findall(r"^(\d)\. (.+)$", block, re.M)
        self.assertEqual([number for number, _ in numbered], [str(n) for n in range(1, 8)])
        sentences = dict(numbered)
        self.assertIn("재료", sentences["1"])
        self.assertIn("직접 써 보고 가 본 것처럼", sentences["2"])
        self.assertIn("건강·돈·법률", sentences["3"])
        self.assertIn("대괄호", sentences["4"])
        self.assertIn("인사·사과·설명 없이", sentences["5"])
        self.assertIn("지어내지", sentences["6"])
        self.assertIn("시기 신호", sentences["7"])
        self.assertIn("D-1105", row("D-1105"))
        self.assertIn("고정 지침 일곱", row("D-1105"))

    def test_the_output_markers_are_pinned_in_section_four_and_decision_d1105(self):
        body = section(read("docs/AI_REQUEST.md"), "## 4. 출력 표지")
        for needle in ("[[보완 1]]", "[[끝 1]]", "소제목:", "문단:", "목록:", "형식 못 읽음", "기본값으로 채우지 않는다"):
            self.assertIn(needle, body, needle)
        for needle in ("[[보완 N]]", "[[끝 N]]", "P0–P8", "AI_REQUEST.md"):
            self.assertIn(needle, row("D-1105"), needle)

    def test_the_before_sending_checks_p0_to_p8_each_have_a_row(self):
        body = section(read("docs/AI_REQUEST.md"), "## 7. 보내기 전 점검 P0–P8")
        self.assertEqual(re.findall(r"^\| (P\d) \|", body, re.M), [f"P{n}" for n in range(0, 9)])
        for needle in ("`프롬프트` 칸에도 돈다", "`보완하기`·`추가 보완` 을 눌러 요청서를 만들 때 돌고", "복사하기 전에도 다시 돌며", "걸린 값은 되풀이하지 않고"):
            self.assertIn(needle, body, needle)

    def test_the_materials_table_has_the_prompt_box_and_no_post_sentence_cell(self):
        body = section(read("docs/AI_REQUEST.md"), "## 2. 재료와 순서")
        self.assertEqual(re.findall(r"^\| (\d) \|", body, re.M), [str(n) for n in range(1, 10)])
        self.assertIn("사용자 부탁 — `프롬프트` 칸에 적은 글(첫 요청과 `추가 보완` 요청 공통)", body)
        self.assertIn("`자동 — 부족한 곳부터`", body)
        self.assertIn("**글 문장은 어느 칸에도 없다**", body)
        self.assertIn("개인 정보나 글 문장은 적지 마세요", body)

    def test_the_failure_table_covers_the_agreed_situations_and_keeps_the_text_unchanged_line(self):
        body = section(read("docs/AI_REQUEST.md"), "## 9. 실패·빈 답·AI 없음")
        for needle in (
            "요청서가 나왔지만 쓰는 AI 가 없다", "부족한 곳이 없고 `프롬프트` 도 비어 있다", "보내기 전 점검에 걸림(`프롬프트` 칸 포함)", "`프롬프트` 가 300자를 넘음", "쓰는 AI 가 답을 못 줬다",
            "비어 있는 칸으로 `답 읽기`", "답에서 표지를 못 찾음", "관문에 걸림", "`추가 보완` 을 세 번 모두 썼다", "합친 뒤에 막힘", "저장하려고 함(AI 반영이 있는 글)",
            "모든 줄에서 글은 바뀌지 않고",
        ):
            self.assertIn(needle, body, needle)

    def test_nothing_that_must_not_leave_the_pc_is_in_the_materials_and_the_table_says_so(self):
        body = section(read("docs/AI_REQUEST.md"), "## 6. 보내지 않는 것")
        for needle in ("API 키·토큰·비밀번호", "폴더 경로", "실명·전화·이메일·주소", "게시 전 글 문장(어떤 경우에도)", "사진 파일", "참고 글 보관함의 글", "클라우드 사실(Fact) 글", "진단 정보·오류 기록·로그"):
            self.assertIn(needle, body, needle)

    def test_the_status_line_does_not_claim_more_than_the_tree_has(self):
        line = status_line(read("docs/AI_REQUEST.md"))
        self.assertTrue(line.startswith("상태: 설계 확정"), line)
        if not (SRC / "assist" / "request.py").is_file():
            self.assertIn("구현 전", line, "요청서 모듈(assist/request.py)이 없는 동안 상태 줄은 '구현 전' 이라고 말한다")
        self.assertIn("AI-1b", line)
        self.assertIn("AI-1c", line)

    def test_the_known_limits_are_written_down(self):
        body = section(read("docs/AI_REQUEST.md"), "## 10. 알려진 한계")
        for needle in ("실명·주소는 규칙으로 못 찾는다", "`프롬프트` 칸에 글 문장을 붙여 넣어도 앱은 구분할 수 없다", "복사한 순간부터 내용은 앱 밖에 있다", "아직 재 보지 않았다"):
            self.assertIn(needle, body, needle)


class ArchitectureSectionSevenTest(unittest.TestCase):
    """ARCHITECTURE §7 — 네 용도는 그대로, 다섯째를 더했고, 두 문장을 정정했다."""

    def test_the_four_old_uses_stay_and_the_fifth_is_added(self):
        assist = section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)
        for needle in ("감시 결과 한 줄 요약", "긴 오류 로그의 간단한 설명", "사용자가 확인할 조치 추천", "주간 운영 결과 요약", "기본 꺼짐", "NullAssistant", "ASSIST_UNAVAILABLE", "AI Router", "D-31", "service/quota.py"):
            self.assertIn(needle, assist, needle)
        for needle in ("⑤ **글 품질 보완(선택, 복사 방식)**", "운영자 확인 071(2026-12-03)", "D-1100–D-1109", "AI_QUALITY.md", "AI_REQUEST.md", "인터넷으로 아무것도 보내지 않는다", "상태: 설계 확정, 구현 전"):
            self.assertIn(needle, assist, needle)
        self.assertEqual(assist.count("\n## "), 0, "§7 안에 '## ' 소제목을 두지 않는다 — 문서 시험이 절을 이 머리말로 찾는다")

    def test_the_two_old_sentences_are_corrected_and_not_left_behind(self):
        assist = section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)
        self.assertNotIn("비공개 원고는 보내지 않는다", assist)
        self.assertNotIn("어떤 결정·게시에도 직접 쓰지 않는다", assist)
        for needle in ("**게시 전 글 문장은 어떤 경우에도 넣지 않는다.**", "**결정·승인·게시에는 쓰지 않는다**", "`이대로 사용` 을 누른 것만 들어가고", "같은 관문·검토·승인을 다시 거친다(D-1101)"):
            self.assertIn(needle, assist, needle)

    def test_the_assist_folder_claim_matches_the_tree(self):
        architecture = read("docs/ARCHITECTURE.md")
        assist = section(architecture, ASSIST_HEADING)
        exists = (SRC / "assist").is_dir()
        self.assertEqual("지금 저장소에 `assist/` 폴더는 아직 없다" in assist, not exists, "assist/ 폴더가 생겼거나 없어졌다 — §7 의 '아직 없다' 문장을 사실대로 고친다")
        folder_row = next(line for line in architecture.splitlines() if line.startswith("| `assist/` |"))
        self.assertEqual("지금 폴더는 아직 없다" in folder_row, not exists, "assist/ 폴더가 생겼거나 없어졌다 — 폴더 표의 '아직 없다' 문장을 사실대로 고친다")

    def test_the_overview_line_mentions_the_fifth_use(self):
        text = read("docs/ARCHITECTURE.md")
        self.assertIn("다섯째로 글 품질 보완이 더해졌다 — D-1100", text)


class PolicySentencesTest(unittest.TestCase):
    """방향만 고친 네 곳과 README."""

    def test_platform_policy_says_how_ai_use_is_marked_and_that_it_is_a_plan(self):
        text = read("docs/PLATFORM_POLICY.md")
        for needle in ("AI 활용 고지를 붙인다(프로필의 고지문)", "`이대로 사용` 으로 글에 넣은 경우에는 `AI 반영함` 표시가 붙고", "고지문을 끌 수 없다", "D-1103", "표시 기록은 계획이다", "기본값은 지금 그대로 켜짐이다"):
            self.assertIn(needle, text, needle)

    def test_security_backup_sentence_names_the_reference_library_and_the_request_materials(self):
        text = read("docs/SECURITY.md")
        self.assertIn("이 보관함에서는 글을 AI 나 네트워크로 넘기는 길이 없다", text)
        self.assertIn("요청서 재료에도 이 보관함의 글은 넣지 않기로 했다 — D-1102", text)

    def test_the_post_flow_doc_keeps_the_ai_free_line_and_describes_the_click_only_road(self):
        text = read("docs/UI_POST_FLOW.md")
        for needle in ("AI 없이 동작", "'AI 글쓰기 길'(D-1100–D-1109, 구현 전)", "`보완하기` 를 누를 때에만 진행하고", "앱은 인터넷으로 아무것도 보내지 않는다(복사 방식)"):
            self.assertIn(needle, text, needle)

    def test_readme_mentions_the_design_and_lists_both_new_docs(self):
        text = read("README.md")
        self.assertIn("글 품질 보완은 요청서를 복사해 쓰는 AI 에 붙여 넣는 방식으로 설계가 확정됐고 아직 구현 전입니다", "\n".join(text.splitlines()[:8]), "첫 문단(머리 8줄 안)에 이 문장이 있어야 한다")
        for name in ("AI_QUALITY", "AI_REQUEST"):
            self.assertTrue((ROOT / "docs" / f"{name}.md").is_file())
            self.assertTrue(any(line.startswith(f"| [`docs/{name}.md`](docs/{name}.md) |") for line in text.splitlines()), name)


class DocClaimsMatchCodeTest(unittest.TestCase):
    """문서가 코드에 대해 하는 말(이 이름이 이 파일에 있다)이 지금 소스와 맞는다 — 이름이 바뀌면 이 시험이 알려 문서를 함께 고치게 한다."""

    # (파일, 이름, 그 이름을 적은 문서) — 문서에 적힌 이름이고 그 파일에 실제로 있어야 한다
    NAMES = (
        ("content/profiles.py", "min_chars", "AI_QUALITY"), ("content/profiles.py", "max_chars", "AI_QUALITY"), ("content/profiles.py", "subheading_min", "AI_QUALITY"),
        ("content/profiles.py", "subheading_max", "AI_QUALITY"), ("content/profiles.py", "paragraph_max_chars", "AI_QUALITY"), ("content/profiles.py", "max_title_chars", "AI_QUALITY"),
        ("content/profiles.py", "forbidden_phrases", "AI_QUALITY"), ("content/profiles.py", "disclosure", "AI_QUALITY"),
        ("content/draft_body.py", "LOW_CHARS", "AI_QUALITY"), ("content/draft_body.py", "HIGH_SPACED", "AI_QUALITY"), ("content/draft_body.py", "USER_ITEMS", "AI_QUALITY"),
        ("service/gate.py", "LENGTH_MIN", "AI_QUALITY"), ("service/gate.py", "LEAK_PATTERNS", "AI_QUALITY"), ("service/gate.py", "title_problems", "AI_QUALITY"),
        ("service/gate.py", "local_path_problem", "AI_REQUEST"), ("check/profile_options.py", "subheading_count", "AI_QUALITY"),
        ("check/garbage.py", "dup_word", "AI_QUALITY"), ("check/garbage.py", "dup_sentence", "AI_QUALITY"), ("check/garbage.py", "invisible", "AI_REQUEST"),
        ("check/claims.py", "VIOLATIONS", "AI_QUALITY"), ("check/claims.py", "REVIEWS", "AI_QUALITY"), ("check/claims.py", "find_claims", "AI_QUALITY"), ("check/claims.py", "experience_given", "AI_QUALITY"),
        ("content/body_bank.py", "SENSITIVE_WORDS", "AI_QUALITY"), ("topics/safety.py", "STAGE_STOP", "AI_REQUEST"), ("ui/core/drafts.py", "review_health", "AI_QUALITY"),
        ("check/similarity.py", "check_pair", "AI_QUALITY"), ("content/style_stats.py", "DIFF_SENTENCE_LENGTH", "AI_QUALITY"), ("content/style_stats.py", "DIFF_HEADINGS", "AI_QUALITY"),
        ("content/style_stats.py", "DIFF_PER_PARAGRAPH", "AI_QUALITY"), ("content/style_stats.py", "DIFF_QUESTION", "AI_QUALITY"),
        ("content/suggest.py", "SEASON_MATCH", "AI_QUALITY"), ("content/suggest.py", "SEASON_OFF", "AI_QUALITY"), ("topics/schedule.py", "season_state", "AI_QUALITY"),
        ("security/scan.py", "scan_secrets", "AI_REQUEST"), ("security/shape.py", "looks_secret", "AI_REQUEST"), ("security/shape.py", "named_secret_spans", "AI_REQUEST"),
        ("content/photo_manifest.py", "personal_number_problem", "AI_REQUEST"), ("render/naver.py", "build_package", "AI_QUALITY"), ("render/naver.py", "ai_assisted", "AI_QUALITY"),
        ("ui/core/draft_rules.py", "UNCHANGED_BELOW", "DECISIONS"),
    )

    def test_every_cited_name_exists_in_the_cited_file_and_in_the_citing_doc(self):
        docs = {"AI_QUALITY": read("docs/AI_QUALITY.md"), "AI_REQUEST": read("docs/AI_REQUEST.md"), "DECISIONS": read("docs/DECISIONS.md")}
        for rel, name, doc in self.NAMES:
            with self.subTest(file=rel, name=name):
                source = (SRC / rel).read_text(encoding="utf-8")
                self.assertIsNotNone(re.search(rf"\b{re.escape(name)}\b", source), f"{rel} 에 {name} 이 없다 — 문서의 인용을 함께 고친다")
                if doc == "DECISIONS":
                    self.assertIn(rel, row("D-1104"))
                else:
                    self.assertIn(name, docs[doc], f"{doc}.md 가 {name} 을 더는 적지 않는다 — 이 목록에서 뺀다")

    def test_the_two_existing_guard_tests_that_decision_d1108_talks_about_still_exist(self):
        draft_engine = (ROOT / "tests" / "test_service_draft_engine.py").read_text(encoding="utf-8")
        posts_core = (ROOT / "tests" / "test_ui_posts_core.py").read_text(encoding="utf-8")
        self.assertIn("def test_no_ai_client_or_prompt_assembly_exists_in_the_code_so_nothing_can_pass_forbidden_material_to_an_ai", draft_engine)
        self.assertIn("def test_no_screen_file_mentions_an_ai_provider", posts_core)
        text = row("D-1108")
        for needle in ("tests/test_service_draft_engine.py", "tests/test_ui_posts_core.py", "assist/request.py", "AI SDK", "지우거나 이름을 비켜 가지 않는다", "이 묶음(AI-0)은 문서만 바꾸므로"):
            self.assertIn(needle, text, needle)

    def test_the_gate_leak_patterns_claim_is_true_pages_only_and_not_the_naver_path(self):
        users = re.compile(r"(?<![A-Za-z_])LEAK_PATTERNS")                  # 밑줄이 붙은 다른 표(topics/notice.py 의 비공개 표)는 다른 것이다
        gate_users = [path.relative_to(SRC).as_posix() for path in SRC.rglob("*.py") if users.search(path.read_text(encoding="utf-8")) and path.relative_to(SRC).as_posix() != "service/gate.py"]
        naver = (SRC / "render" / "naver.py").read_text(encoding="utf-8")
        self.assertIsNone(users.search(naver), "네이버 경로에도 AI 흘림 검사가 생겼다 — D-1107 ⑤ 와 AI_QUALITY 의 6번 줄·4절 문장을 사실대로 고친다")
        self.assertEqual(gate_users, [], f"LEAK_PATTERNS 를 쓰는 곳이 늘었다: {gate_users} — D-1107 ⑤ 의 'Pages 글 검사에만' 문장을 사실대로 고친다")


if __name__ == "__main__":
    unittest.main()
