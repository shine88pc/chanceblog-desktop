"""AI 보조(Gemini)가 화면·명령줄에서 말하는 글의 사실 시험(AI-2a 고침 라운드 1, 결정 D-1111·D-1112) — 독립 검증 S 의 필수 지적 셋(키 개수 말·월 줄 말·보내는 내용 말)을 사실대로 고친 글을 손으로 적은 값으로 못박는다.
시계·보관소·데이터 폴더는 모두 가짜(고정 시각·메모리 보관소·임시 폴더)이고 진짜 키·네트워크·자격 증명 관리자는 쓰지 않는다. 키 값은 모두 `CANARY_` 로 시작하는 가짜다.

지키는 것:
  A) '이 용도에 키가 몇 개인가' 를 말하는 접근자(`connections.entry_limit`·`keeps_one_key`)는 용도의 읽을 때 천장(AI 보조는 옛 파일 때문에 3)이 아니라 제공자의 더하기 상한과 전환 방식으로 답한다 —
     AI 보조 1·NAVER API HUB 1·네이버 검색광고 1(전환 허용이라 '한 키' 는 아니다)·Blogger 2·이미지 공급자 3, 바뀌기 전 Gemini 모양(셋·전환 허용)은 3.
  B) `keys policy ai_assist` 는 '다른 키로 전환' 이라고 거꾸로 말하지 않는다 — '전환' 이 든 줄은 '전환은 하지 않습니다' 한 줄뿐이고, 키 1개·다른 키로 넘어가지 않음·재시도 없음·한도에 닿으면 멈춤을 말한다.
  C) `keys purposes`: AI 보조 블록에도 NAVER 와 같은 '항목 수' 줄이 있고, 마지막 줄의 예외 목록은 용도 정의에서 만든다(하드코딩이 아니다). 한도 줄은 하루 길이를 '최근 24시간' 한 가지로만 말하고 다른 구간 이름은 그대로다(`format._window_name`).
  D) AI 보조의 사용량 글: 하루 줄은 '최근 24시간', 월 줄·콘솔 줄·'오늘' 이 없고 `--json` 의 없는 한도는 0 이 아니라 null 이며, 깨진 기록 안내는 '새 호출을 멈춥니다'(NAVER 의 '저장된 정보로 계속합니다' 는 NAVER 에게만).
  E) 설정 카드 쪽 값(`adapters.usage_of`)도 같다 — AI 보조는 막대 한 줄 '최근 24시간 N / 20회' 뿐이다.
  F) 다른 용도의 글은 기준(a8001c3)과 한 글자도 다르지 않다 — `keys policy` 다섯·`keys purposes` 의 머리와 다른 블록 여섯·NAVER 장부 줄의 해시·원문(기준 나무에서 잰 값을 그대로 적었다).
  G) 보내는 내용을 '글의 일부'·'본문 일부'·'글 부분'·'글 문단'·'글 내용의 일부' 처럼 말하는 글이 이 갈래의 소스·문서·결정 행에 없다(승인은 요청 내용 — 주제·키워드·소제목 이름·적어 둔 사실·시기 신호·세부 요청 글이고 글 문장은 넣지 않는다). 찾는 틀 자신(같은 뜻의 말은 걸리고 승인된 문구·'일부러'·'한글' 은 안 걸린다)과 허용 구절(승인 밖이라고 말하는 구절·옛 철자를 이력으로 적은 구절)도 시험한다.
  H) 고침 라운드 1 이 문서에 적은 약속과 알려 둔 한계(켜기 번호 전에 닫을 일·상태 파일 삭제 틈·키 머리글과 키 모양의 첫 실사용 시험·모델 표의 읽은 날·근거 없는 문장의 삭제)가 되돌아오지 않는다.
"""
import dataclasses
import hashlib
import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capability_support as cs  # noqa: E402
import service_support as ss  # noqa: E402

from chanceblog_desktop.service import connections as cn  # noqa: E402
from chanceblog_desktop.service import format as fmt  # noqa: E402
from chanceblog_desktop.service import quota as q  # noqa: E402
from chanceblog_desktop.ui import adapters  # noqa: E402
from chanceblog_desktop.ui.core import services as ui_services  # noqa: E402
from chanceblog_desktop.ui.core import settings_view  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
AI = "ai_assist"
HUB = "naver_apihub"
FIXED = "AI 보조(Gemini)를 지금은 쓸 수 없습니다. 요청서를 복사해 붙이는 방식과 앱의 기본 규칙으로 계속합니다."
ONE_KEY_LINE = "  항목 수: 이 용도는 키를 1개만 둡니다 — 한도를 늘리려고 키를 돌려 쓰지 않습니다(키를 바꾸려면 기존 항목을 지운 뒤 새로 넣습니다)"
LAST_LINE = "용도마다 키 항목은 3개까지입니다(예외: NAVER API HUB 검색어 트렌드 1개, 네이버 검색광고 API 1개, AI 보조(선택) 1개, Blogger 2개)."
LOST_AI = "  주의: 사용량 기록 파일을 읽을 수 없어 사용량을 확인하지 못합니다 — 절반으로 가정하지 않고 새 호출을 멈춥니다"
LOST_HUB = "  주의: 사용량 기록 파일을 읽을 수 없어 사용량을 확인하지 못합니다 — 절반으로 가정하지 않고 새 조회를 멈춥니다(저장된 정보로 계속합니다)"
SWITCH_LINE = "  전환은 하지 않습니다 — 인증·잘못된 요청·정책 차단·한도 응답은 숨기지 않고 안내만 하고, 사용량·시계·인증 상태를 확인할 수 없으면 새 호출을 하지 않습니다."
PROVIDER_LINE = "  Gemini: 키는 하나만 쓰고 어떤 오류(429 포함)에도 다른 키로 넘어가지 않으며 실패해도 같은 부탁을 다시 보내지 않고 한도에 닿으면 새 호출을 멈춥니다(한도를 늘리려고 키·계정을 돌려 쓰지 않습니다)."

# 기준 나무(main a8001c3, AI-2a 이전)에서 같은 입력(키 없는 새 데이터 폴더·고정 시각)으로 잰 값 — 이 갈래가 다른 용도의 글을 한 글자도 바꾸지 않았다는 못박기.
POLICY_HASHES = {
    "naver_apihub": "84bca1066d9c0b6cbae960a80ceeedc7949af38fad5c31c9c8d08f2cfaca727e",
    "naver_searchad": "ed7f8b33b198a36f7021f5ff5d8e9f497329bd570e684a547591b15311dd1524",
    "image_provider": "90e968ff3d5409af6763ba485591e20c825bdadf73fd163bdb835b6503cfdde8",
    "blogger": "3b1ab63932abd460fecb1e08e7d24e31a55bf11852ba4895ea016dfcba087a0a",
    "github_repo": "42e35551913c1a91c77ba123983f20c8bcd44cadbc36b98e20185ac39e11b3fa",
}
PURPOSES_HEAD_HASH = "d922052f08a6d458180169e7a9e2c616533f8b12e86070807c84c4e6818160cf"
BLOCK_HASHES = {
    "naver_apihub": "1865dd2711260791475edd4bd80c2649c73091ca7c9c8a3d66749b9253154fb0",
    "naver_searchad": "84713f23c479c8888d504ec6040a56b2f1ffd8578804b52e479a18811b284845",
    "image_provider": "4842fa9c77a6fb94129508089b8a32ef855b9346a7f8004360f329ba4846b95f",
    "blogger": "32a93ac4bc07e10f72b2e2d6306e3bd6b44b25d886bea4e21378c341331cb2a1",
    "github_repo": "ae72130893382b2ffe118b5d821d2b036de22c0540733fc31eb94e199f9fe1f6",
}
# 켜기 묶음(OPENR)의 켠 판(합성 — 이 여섯 이름만 열림)에서 `keys purposes` 가 바꾸는 두 블록의 글 해시 — 이 나무에서 잰 값이다. 위 BLOCK_HASHES 는 기준 나무(닫힌 빌드)의 값이라 닫힌 판에서만 맞는다.
OPEN_NAMES = ("EXTERNAL_WRITE", "BLOGGER_OAUTH_INPUT", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH", "NET_BLOGGER_OAUTH", "NET_BLOGGER_DRAFT")
OPEN_BLOCK_HASHES = {
    "blogger": "875a3b89861cfcd11e0f9facbd468ce0fa4f82c24a1e68c3b2a081cb3198b783",
    "github_repo": "cc627e53b5165fc606c3991c5a3e0e0607bc3ffbd33f1b20ad7625e9ca45c104",
}
LEDGER_BASE = dict(day_attempts=12, day_successes=10, month_attempts=340, month_successes=300, day_limit=100, month_limit=27000, console_limit=30000, last_success="2026-11-02T01:30:12Z",
                   last_error=None, stage="notice", stage_text="이번 달 사용량이 70%를 넘었습니다", stopped=False, stop_code="", stop_cause="", stop_text="")
HUB_LEDGER_LINES = {
    "normal": [LEDGER_BASE, ["  오늘 시도 12회 · 성공 10회 / 내부 한도 100회",
                             "  이번 달 시도 340회 · 성공 300회 / 내부 한도 27,000회(서비스 콘솔 월 한도 30,000회 — 마지막 안전장치)",
                             "  마지막 성공 호출: 2026-11-02 10:30", "  마지막 오류: 없음", "  한도 단계: 이번 달 사용량이 70%를 넘었습니다", "  호출 중지: 아니요(지금은 새 조회를 할 수 있습니다)"]],
    "stopped": [dict(LEDGER_BASE, stopped=True, stop_code="exhausted", stop_cause="이번 달 내부 한도(27,000회)를 다 썼습니다", stop_text=cn.APIHUB_STOP_TEXT,
                     last_error={"at": "2026-11-02T01:20:00Z", "outcome": "rate_limited", "status": 429}),
                ["  오늘 시도 12회 · 성공 10회 / 내부 한도 100회",
                 "  이번 달 시도 340회 · 성공 300회 / 내부 한도 27,000회(서비스 콘솔 월 한도 30,000회 — 마지막 안전장치)",
                 "  마지막 성공 호출: 2026-11-02 10:30", "  마지막 오류: 2026-11-02 10:20 — 한도 초과 응답, 상태 429", "  한도 단계: 이번 달 사용량이 70%를 넘었습니다",
                 "  호출 중지: NAVER API HUB의 새로운 데이터 조회를 사용할 수 없습니다. 저장된 정보와 기본 주제 선정 규칙으로 후보 생성을 계속합니다.", "    사유: 이번 달 내부 한도(27,000회)를 다 썼습니다"]],
    "empty": [dict(LEDGER_BASE, day_attempts=0, day_successes=0, month_attempts=0, month_successes=0, last_success="", stage="ok", stage_text=""),
              ["  오늘 시도 0회 · 성공 0회 / 내부 한도 100회",
               "  이번 달 시도 0회 · 성공 0회 / 내부 한도 27,000회(서비스 콘솔 월 한도 30,000회 — 마지막 안전장치)",
               "  마지막 성공 호출: 없음", "  마지막 오류: 없음", "  호출 중지: 아니요(지금은 새 조회를 할 수 있습니다)"]],
}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ai_ledger(**kwargs):
    """AI 보조의 장부 값 — 월 창이 없어 월 값·콘솔 한도는 None 이고 하루 줄 이름표는 '최근 24시간'."""
    found = dict(day_attempts=3, day_successes=2, month_attempts=None, month_successes=None, day_limit=20, month_limit=None, console_limit=None, last_success="2026-11-02T01:30:12Z",
                 last_error=None, stage="ok", stage_text="", stopped=False, stop_code="", stop_cause="", stop_text="", day_span="최근 24시간")
    found.update(kwargs)
    return q.LedgerUsage(**found)


def view_of(purpose, label, ledger, notice="", entries=1):
    return q.UsageView(purpose, label, (), False, False, None, "", notice, entries, (), ledger)


def blocks_of(out):
    """`keys purposes` 출력 → (머리 글, {용도: 블록 글}, 마지막 줄)."""
    lines = out.rstrip("\n").split("\n")
    last = lines.pop()
    first = next(index for index, line in enumerate(lines) if line.startswith("["))
    found, current = {}, None
    for line in lines[first:]:
        match = re.match(r"\[(\w+)\] ", line)
        if match:
            current = match.group(1)
            found[current] = []
        found[current].append(line)
    return "\n".join(lines[:first]), {key: "\n".join(body) for key, body in found.items()}, last


class AccessorTest(unittest.TestCase):
    def test_every_purpose_answers_how_many_keys_in_one_place_with_the_numbers_written_by_hand(self):
        expected = {"naver_apihub": (1, True), "naver_searchad": (1, False), "image_provider": (3, False), AI: (1, True), "blogger": (2, False), "github_repo": (3, False), "naver_openapi": (3, False)}
        self.assertEqual({key: (cn.entry_limit(spec), cn.keeps_one_key(spec)) for key, spec in cn.PURPOSES.items()}, expected)

    def test_ai_keeps_one_key_although_the_ceiling_for_reading_old_files_is_still_three(self):
        spec = cn.PURPOSES[AI]
        self.assertEqual((spec.max_entries, spec.entry_cap("gemini")), (3, 1), "읽을 때 천장 3(옛 파일)은 그대로이고 더하기 상한만 1 이다")
        self.assertEqual((cn.entry_limit(spec), cn.keeps_one_key(spec)), (1, True))

    def test_the_answer_follows_the_definitions_and_not_a_purpose_name(self):
        base = cn.PURPOSES[AI]
        gemini = base.providers[0]
        two = dataclasses.replace(base, providers=(dataclasses.replace(gemini, max_entries=2),))
        self.assertEqual((cn.entry_limit(two), cn.keeps_one_key(two)), (2, False))
        rotating = dataclasses.replace(base, providers=(dataclasses.replace(gemini, rotation=cn.ROTATION_LIMITED),))
        self.assertEqual((cn.entry_limit(rotating), cn.keeps_one_key(rotating)), (1, False), "한 개뿐이어도 전환이 허용된 제공자는 '다른 키로 넘어가지 않는 한 키' 가 아니다(기준의 옛 글 그대로)")
        self.assertEqual((cn.entry_limit(dataclasses.replace(base, max_entries=1)), cn.keeps_one_key(dataclasses.replace(base, max_entries=1))), (1, True))
        old = ss.old_gemini_purpose()
        self.assertEqual((cn.entry_limit(old), cn.keeps_one_key(old)), (3, False), "바뀌기 전 Gemini(키 셋·전환 허용)는 그대로 셋이다")
        # 제공자 상한의 합이 읽을 때 천장을 넘으면 천장으로 자른다 — 지금의 정의에는 그런 용도가 없어(이미지 공급자는 1+1+1 이 천장 3 과 같다) 합성 용도로만 닿는 가지다.
        crowded = dataclasses.replace(cn.PURPOSES["image_provider"], max_entries=2)
        self.assertEqual(sum(item.max_entries for item in crowded.providers), 3, "이 합성 용도의 제공자 상한은 합이 3 이다")
        self.assertEqual((cn.entry_limit(crowded), cn.keeps_one_key(crowded)), (2, False), "더하기 상한의 합이 읽을 때 천장(2)을 넘어도 이 용도에는 키를 천장 넘게 두지 못한다")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ctx = ss.make_ctx(tmp.name, clock=ss.Clock())

    def cli(self, *argv):
        code, out, err = ss.run_cli(self.ctx, *argv, env={})
        self.assertEqual((code, err), (0, ""), (argv, out, err))
        return out

    def gemini_call(self):
        """Gemini 키 하나를 넣고 연결 시험 성공 기록을 남긴 뒤 부탁 한 번(성공)."""
        entry = cn.add_entry(self.ctx, AI, name="g1", fields={"key": "CANARY_" + "AI" + "_TEXT_01" + "Z" * 20}, provider="gemini").entry
        cn.mark_check(self.ctx, entry.entry_id, "ok")
        guard = q.QuotaGuard(self.ctx, lock_wait=0)
        lease = guard.acquire(AI, priority=q.CRITICAL)
        self.assertIsInstance(lease, q.Lease, lease)
        guard.report(lease, q.OK, status=200)
        return guard

    def hub_entry(self):
        entry = cn.add_entry(self.ctx, HUB, name="기본", fields={"client_id": "hubidaZk3x91", "client_secret": "hubsecretaZk3x" + "wQ8z"}).entry
        cn.mark_check(self.ctx, entry.entry_id, "ok")
        return entry


class PolicyTextTest(Case):
    def check_ai_policy(self, out):
        lines = out.rstrip("\n").split("\n")
        self.assertEqual(lines[0], "지금 정책(AI 보조(선택)): 키가 하나뿐이라 다른 키로 넘어가지 않음(절약·중단만)")
        self.assertEqual([line for line in lines if "전환" in line], [SWITCH_LINE], "'전환' 이 든 줄은 '전환은 하지 않습니다' 한 줄뿐이다")
        self.assertIn(PROVIDER_LINE, lines)
        for gone in ("허용된 다음 키로", "한 바퀴", "한도·일시 오류일 때만", "(저장된 정보로 계속합니다)", "다음 키"):
            self.assertNotIn(gone, out)

    def test_the_ai_policy_says_one_key_no_retry_and_stop_at_the_limit_and_never_that_it_switches(self):
        self.check_ai_policy(self.cli("keys", "policy", AI))

    def test_the_ai_policy_says_the_same_with_a_key_and_a_call_behind_it(self):
        self.gemini_call()
        out = self.cli("keys", "policy", AI)
        self.check_ai_policy(out)
        self.assertIn("  최근 24시간 시도 1회 · 성공 1회 / 내부 한도 20회", out)

    def test_the_policy_text_of_the_other_purposes_is_what_it_was_before_the_ai_lane(self):
        for key, digest in POLICY_HASHES.items():
            with self.subTest(purpose=key):
                self.assertEqual(sha(self.cli("keys", "policy", key)), digest)
        out = self.cli("keys", "policy", HUB)
        self.assertIn("(저장된 정보로 계속합니다).", out, "NAVER 만 '저장된 정보로 계속합니다' 를 말한다")


class PurposesTextTest(Case):
    def test_the_ai_block_has_the_hubs_one_key_line_and_the_last_line_lists_every_real_exception(self):
        head, blocks, last = blocks_of(self.cli("keys", "purposes"))
        self.assertIn(ONE_KEY_LINE, blocks[AI].split("\n"))
        self.assertIn(ONE_KEY_LINE, blocks[HUB].split("\n"))
        for key in ("naver_searchad", "image_provider", "blogger", "github_repo"):
            self.assertNotIn("항목 수:", blocks[key], "키를 하나만 두지 않는 용도에는 이 줄이 없다")
        self.assertEqual(last, LAST_LINE)

    def test_every_other_block_and_the_head_are_what_they_were(self):
        # 기준 나무(a8001c3)는 닫힌 빌드였다 — 그 값은 합성 닫힌 판에서 그대로 못박는다(출하 판이 무엇이든 같은 장면). 켠 판의 짝은 바로 아래 시험이다.
        with cs.closed_world():
            head, blocks, _last = blocks_of(self.cli("keys", "purposes"))
        self.assertEqual(sha(head), PURPOSES_HEAD_HASH)
        self.assertEqual({key: sha(body) for key, body in blocks.items() if key != AI}, BLOCK_HASHES)

    def test_with_the_six_switches_on_only_the_blogger_and_github_blocks_change_and_they_say_the_new_facts(self):
        """켜기 묶음(OPENR)의 켠 판(합성 — 여섯 이름만 열림)에서 `keys purposes` 가 바꾸는 것은 Blogger 블록과 GitHub 블록뿐이다(둘 다 스위치를 따라 안내가 사실로 바뀐다) —
        머리·마지막 줄·나머지 블록(AI 보조 포함)은 닫힌 판과 한 글자도 다르지 않고, 두 블록은 켠 판의 글로 못박는다. 닫힌 글의 말('이 시험 버전')은 켠 판에 남지 않는다."""
        with cs.closed_world():
            closed_head, closed_blocks, closed_last = blocks_of(self.cli("keys", "purposes"))
        with cs.only_open(*OPEN_NAMES):
            open_head, open_blocks, open_last = blocks_of(self.cli("keys", "purposes"))
        self.assertEqual((open_head, open_last), (closed_head, closed_last), "머리와 마지막 줄은 두 판이 같다")
        self.assertEqual(sorted(closed_blocks), sorted(open_blocks), "두 판의 용도 목록이 같다")
        changed = sorted(key for key in closed_blocks if closed_blocks[key] != open_blocks[key])
        self.assertEqual(changed, ["blogger", "github_repo"], "켜기 묶음이 글을 바꾸는 용도는 이 둘뿐이다 — AI 보조·NAVER·이미지 공급자 블록은 한 글자도 안 바뀐다")
        self.assertEqual({key: sha(open_blocks[key]) for key in changed}, OPEN_BLOCK_HASHES)
        self.assertIn("이 시험 버전에서는 Blogger 로그인 정보를 받지 않습니다", closed_blocks["blogger"])
        self.assertNotIn("이 시험 버전", open_blocks["blogger"])
        self.assertIn("받는 칸: client_id", open_blocks["blogger"])
        self.assertIn("실제 호출 코드가 있습니다", open_blocks["blogger"])
        self.assertIn("이 시험 버전은 글을 GitHub 에 올리지 않아요", closed_blocks["github_repo"])
        self.assertNotIn("이 시험 버전", open_blocks["github_repo"])
        self.assertIn("컴퓨터의 Git 로그인", open_blocks["github_repo"])
        self.assertIn("main 에 올리지 않고 새 가지에만 올려요", open_blocks["github_repo"])

    def test_the_exception_list_is_made_from_the_definitions_not_written_down(self):
        registry = dict(cn.PURPOSES)
        registry[AI] = ss.old_gemini_purpose()
        _head, blocks, last = blocks_of("\n".join(fmt.keys_purposes_lines(registry)) + "\n")
        self.assertEqual(last, "용도마다 키 항목은 3개까지입니다(예외: NAVER API HUB 검색어 트렌드 1개, 네이버 검색광고 API 1개, Blogger 2개).")
        self.assertNotIn(ONE_KEY_LINE, blocks[AI].split("\n"), "바뀌기 전 모양의 AI 보조(키 셋)에는 '1개만 둡니다' 가 없다")
        self.assertIn(ONE_KEY_LINE, blocks[HUB].split("\n"))
        self.assertEqual(fmt.keys_purposes_lines({"github_repo": cn.PURPOSES["github_repo"]})[-1], "용도마다 키 항목은 3개까지입니다.", "예외가 없으면 괄호도 없다")


    def test_the_ai_limit_line_names_the_day_once_as_the_last_24_hours_and_every_other_window_keeps_its_name(self):
        """독립 검증 Q 참고-2: AI 보조의 한도 줄이 같은 길이를 '최근 1440분' 과 '최근 24시간' 두 가지로 말하던 것을 '최근 24시간' 하나로 맞췄다 — 하루(1,440분)의 배수인 미끄럼 창만이고 다른 구간 이름은 그대로다."""
        _head, blocks, _last = blocks_of(self.cli("keys", "purposes"))
        provider_line = next(line for line in blocks[AI].split("\n") if line.startswith("  제공자 gemini"))
        self.assertIn("한도 최근 1분 2회 · 최근 24시간 20회 — ", provider_line)
        self.assertFalse("1440" in provider_line, "한 줄 안에 같은 길이의 두 이름이 섞이지 않는다")
        self.assertEqual(provider_line.count("최근 24시간"), 2, "한도 줄과 기준 문장이 같은 말을 쓴다")
        listed = json.loads(self.cli("keys", "purposes", "--json"))
        found = [item for item in listed["data"]["purposes"] if item["purpose"] == AI]
        self.assertEqual([item["limits"] for item in found[0]["providers"]], ["최근 1분 2회 · 최근 24시간 20회"])
        names = [fmt._window_name(cn.Window("w", kind, 1, minutes)) for kind, minutes in (("day", 0), ("month", 0), ("sliding", 1), ("sliding", 60), ("sliding", 1439), ("sliding", 1440), ("sliding", 2880))]
        self.assertEqual(names, ["하루", "이번 달", "최근 1분", "최근 60분", "최근 1439분", "최근 24시간", "최근 48시간"], "Unsplash 의 '최근 60분' 같은 다른 구간 이름은 한 글자도 안 바뀐다")


class LedgerLinesTest(unittest.TestCase):
    def test_the_hubs_ledger_lines_are_what_they_were_word_for_word(self):
        for name, (fields, expected) in HUB_LEDGER_LINES.items():
            with self.subTest(case=name):
                self.assertEqual(fmt.keys_ledger_lines(types.SimpleNamespace(ledger=q.LedgerUsage(**fields), notice="")), expected)

    def test_an_ai_ledger_names_the_last_24_hours_and_draws_neither_a_month_nor_a_console_line(self):
        lines = fmt.keys_ledger_lines(types.SimpleNamespace(ledger=ai_ledger(), notice=""))
        self.assertEqual(lines, ["  최근 24시간 시도 3회 · 성공 2회 / 내부 한도 20회", "  마지막 성공 호출: 2026-11-02 10:30", "  마지막 오류: 없음", "  호출 중지: 아니요(지금은 새 조회를 할 수 있습니다)"])
        stopped = ai_ledger(stopped=True, stop_code="exhausted", stop_cause="최근 1분 내부 한도(2회)를 다 썼습니다", stop_text=FIXED)
        self.assertEqual(fmt.keys_ledger_lines(types.SimpleNamespace(ledger=stopped, notice=""))[-2:], [f"  호출 중지: {FIXED}", "    사유: 최근 1분 내부 한도(2회)를 다 썼습니다"])
        for word in ("이번 달", "콘솔", "오늘", "월 한도", "0회)"):
            self.assertNotIn(word, "\n".join(lines))


class UsageTextTest(Case):
    def test_the_ai_usage_text_says_the_last_24_hours_and_has_no_month_console_or_today_words(self):
        self.gemini_call()
        for argv in (("keys", "usage", AI), ("keys", "policy", AI)):
            with self.subTest(argv=argv):
                out = self.cli(*argv)
                self.assertIn("  최근 24시간 시도 1회 · 성공 1회 / 내부 한도 20회", out)
                for word in ("이번 달", "콘솔", "오늘", "월 한도"):
                    self.assertNotIn(word, out)
        self.assertIn("  최근 24시간 시도 1회 · 성공 1회 / 내부 한도 20회", self.cli("keys", "usage"), "전체 보기에서도 같은 줄이다")

    def test_the_ai_json_says_nothing_for_a_month_or_a_console_limit_instead_of_zero(self):
        self.gemini_call()
        data = json.loads(self.cli("keys", "usage", AI, "--json"))["data"]["usage"]
        ledger = next(item for item in data if item["purpose"] == AI)["ledger"]
        self.assertEqual((ledger["day_attempts"], ledger["day_successes"], ledger["day_limit"]), (1, 1, 20))
        self.assertEqual((ledger["month_attempts"], ledger["month_successes"], ledger["month_limit"], ledger["console_limit"]), (None, None, None, None))
        self.assertEqual(set(ledger), {"day_attempts", "day_successes", "month_attempts", "month_successes", "day_limit", "month_limit", "console_limit", "last_success", "last_error", "stage",
                                        "stage_text", "stopped", "stop_code", "stop_cause", "stop_text"}, "칸 이름은 그대로이고 값만 없을 때 null 이다")

    def test_the_hub_usage_text_and_json_are_what_they_were(self):
        self.hub_entry()
        out = self.cli("keys", "usage", HUB)
        self.assertIn("  오늘 시도 0회 · 성공 0회 / 내부 한도 100회", out)
        self.assertIn("  이번 달 시도 0회 · 성공 0회 / 내부 한도 27,000회(서비스 콘솔 월 한도 30,000회 — 마지막 안전장치)", out)
        self.assertNotIn("최근 24시간", out)
        ledger = next(item for item in json.loads(self.cli("keys", "usage", HUB, "--json"))["data"]["usage"] if item["purpose"] == HUB)["ledger"]
        self.assertEqual((ledger["day_limit"], ledger["month_attempts"], ledger["month_successes"], ledger["month_limit"], ledger["console_limit"]), (100, 0, 0, 27000, 30000))

    def test_a_lost_usage_file_is_told_as_stopping_new_calls_for_ai_and_with_the_saved_information_only_for_the_hub(self):
        self.gemini_call()
        self.hub_entry()
        self.ctx.workspace.quota_path.write_text("{junk", encoding="utf-8")
        ai = self.cli("keys", "usage", AI)
        self.assertIn(LOST_AI, ai.split("\n"))
        for gone in ("저장된 정보", "새 조회", "오늘 한도의 절반"):
            self.assertNotIn(gone, ai)
        hub = self.cli("keys", "usage", HUB)
        self.assertIn(LOST_HUB, hub.split("\n"))
        for line in (LOST_AI, LOST_HUB):
            self.assertNotIn("quota_state", line)


class AdapterTest(Case):
    SPEC = cn.PURPOSES[AI]

    def test_an_ai_ledger_becomes_one_last_24_hours_row_and_no_console_limit(self):
        got = adapters.usage_of(self.SPEC, view_of(AI, "AI 보조(선택)", ai_ledger()))
        self.assertEqual(got, ui_services.UsageInfo((("최근 24시간", 3, 20),), True, 0, "", "", "", "", True, True))

    def test_an_exhausted_ai_ledger_keeps_the_fixed_sentence_and_the_cause_and_still_has_one_row(self):
        ledger = ai_ledger(stopped=True, stop_code="exhausted", stop_cause="최근 1분 내부 한도(2회)를 다 썼습니다", stop_text=FIXED)
        got = adapters.usage_of(self.SPEC, view_of(AI, "AI 보조(선택)", ledger))
        self.assertEqual((got.rows, got.stop_text, got.stop_cause, got.console_limit), ((("최근 24시간", 3, 20),), FIXED, "최근 1분 내부 한도(2회)를 다 썼습니다", 0))

    def test_the_hubs_ledger_still_becomes_the_two_rows_it_always_did(self):
        hub = cn.PURPOSES[HUB]
        ledger = q.LedgerUsage(12, 10, 340, 300, 100, 27000, 30000, "", None, "notice", "이번 달 사용량이 70%를 넘었습니다", False, "", "", "")
        got = adapters.usage_of(hub, view_of(HUB, hub.label, ledger))
        self.assertEqual(got, ui_services.UsageInfo((("오늘", 12, 100), ("이번 달", 340, 27000)), True, 30000, "이번 달 사용량이 70%를 넘었습니다", "", "", "", True, True))

    def test_the_card_lines_for_a_real_ai_ledger_are_one_bar_and_the_attempts_note_only(self):
        guard = self.gemini_call()
        info = adapters.usage_of(self.SPEC, guard.usage(AI)[0])
        self.assertEqual(info.rows, (("최근 24시간", 1, 20),))
        card = settings_view.usage_vm(types.SimpleNamespace(usage=info), False)
        self.assertEqual([row["text"] for row in card["rows"]], ["최근 24시간 1 / 20회", "실패한 호출도 세어요"])
        self.assertEqual([row["bar"] is not None for row in card["rows"]], [True, False])
        for word in ("이번 달", "콘솔", "확인할 수 없어요"):
            self.assertNotIn(word, "\n".join(row["text"] for row in card["rows"]))


class NoPartOfThePostTest(unittest.TestCase):
    """보내는 내용을 '글의 일부' 라고 말하는 글이 없다 — 승인은 요청 내용이고 글 문장은 넣지 않는다. 찾는 것은 철자 하나가 아니라 같은 뜻의 말이다: '글'·'본문'·'원고'·'초안'·'게시물'·'게시글'·'포스트' 다음에 (의·을·를·에서 와)
    띄어쓰기·NBSP·줄바꿈 하나·굵게·백틱·따옴표가 끼어도 '일부'·'부분'·'문단'·'단락'(사이에 '내용'·'문장' 이 끼어도)이 오면 걸린다. 승인 밖이라고 말하는 구절과 옛 철자를 이력으로 적은 구절은 `ALLOWED` 에 문장째 적어 두고
    먼저 지운다 — 그 구절이 문서에서 없어지면 시험이 알려 준다. 이 파일은 찾는 목록에 없다. '글' 앞에 한글이 붙은 합성어('블로그글'·'소개글')도 글이다 — 옛 시험(부분 문자열 '글 일부')이 잡던 말을 놓치지 않으려고 뺀 것은 글자 이름 '한글' 과 머리말 '머리글' 뿐이다(12g).
    같은 약속의 다른 면(12f) — '글 문장은 보내지 않는다' 가 접속을 말하는 자리(보안 문서 표 행·`net/endpoints.py` 주석·`capabilities.py` 주석·D-1110 ④)에 글자 그대로 있고, AI 를 말하는 줄('AI' 한 낱말이 든 줄과
    요청서 문서의 모든 줄)에 글(본문)을 보낸다는 말이 없다는 것은 `test_the_places_that_say_what_the_connection_sends_…` 가 본다."""
    MARK = r"""[*_`'"\u200b\u200c\u200d\u2060\ufeff]*"""                     # 낱말 사이에 낀 굵게·밑줄·백틱·따옴표·보이지 않는 공백(너비 0 — `**글의** 일부`·글\u200b의 일부)
    GAP = MARK + r"[^\S\r\n]*(?:\r?\n[^\S\r\n]*)?" + MARK            # 낱말 사이: 띄어쓰기·NBSP·탭·전각 공백 몇 칸과 줄바꿈 하나까지(빈 줄은 문단이 바뀐 것이라 넘지 않는다)
    HEAD = r"(?:(?<!한)(?<!머리)글|본문|원고|초안|게시물|게시글|포스트)"       # 낱말 '글'(앞에 '한'·'머리' 가 붙은 글자 이름 '한글'·머리말 '머리글' 만 아니다 — 앞에 다른 한글이 붙은 합성어 '블로그글' 은 글이다, 12g)과 글을 뜻하는 말
    BAD = re.compile(HEAD + MARK + r"(?:의|을|를|에서)?" + GAP + r"(?:(?:중에서|중|가운데)" + GAP + r")?(?:(?:내용|문장)" + MARK + r"(?:의|을|를)?" + GAP + r")?(?:일부(?!러)|부분|문단|단락)")
    ALLOWED = ("글 문단 보내기는 072 승인 밖이다", "글 문단 보내기는 072 승인 밖이라 새 번호가 필요하다", "글 문단 보내기는 072 승인 밖이라 하려면 새 번호가 필요하다",
               "글 문단을 보내는 일은 072 승인 밖이라 새 번호가 필요하다", "자동 전환·글 문단 보내기·의존성",
               "'글의 일부' 라고 적은 곳이 여덟 군데 있었다", "'글의 일부를 보낸다' 는 말이 없음", "이름표가 '글의 일부를 보낸다' 고 말하던 것")
    FILES = ("src/chanceblog_desktop/capabilities.py", "src/chanceblog_desktop/net/endpoints.py", "src/chanceblog_desktop/net/client.py", "src/chanceblog_desktop/service/connections.py",
             "src/chanceblog_desktop/service/quota.py", "src/chanceblog_desktop/service/format.py", "src/chanceblog_desktop/ui/adapters.py", "src/chanceblog_desktop/ui/core/text.py",
             "src/chanceblog_desktop/ui/core/services.py", "src/chanceblog_desktop/ui/core/open_state.py", "packaging/pkgcommon.py", "docs/SECURITY.md", "docs/ARCHITECTURE.md", "docs/AI_REQUEST.md",
             "README.md", "tests/test_ui_opencard.py", "tests/test_net_ai_assist_endpoint.py", "tests/test_service_gemini_ledger.py")
    SAYS = tuple(head + particle + gap + tail                    # 찾는 틀 자신의 시험 — 이 말들은 모두 걸려야 한다(찾는 글은 이어 붙여 만들어 이 파일 자신은 걸리지 않는다)
                 for head in ("글", "본문", "원고", "초안", "게시물", "게시글", "포스트")
                 for particle in ("", "의", "을", "를", "에서")
                 for gap in ("", " ", "  ", chr(0xA0), chr(0x3000), "\t", "\n", " \r\n  ")                      # 없음·한 칸·두 칸·NBSP·전각 공백·탭·줄바꿈·줄바꿈과 들여쓰기
                 for tail in ("일부", "부분", "문단", "단락", "내용의 일부", "내용 부분", "문장 단락")) + tuple(
        head + " " + middle + " " + tail                        # 글 중 일부·글 가운데 부분 꼴(12f)
        for head in ("글", "본문", "원고", "초안", "게시물", "게시글", "포스트") for middle in ("중", "중에서", "가운데") for tail in ("일부", "부분", "문단", "단락"))
    MARKED = ("**글의** 일부", "`글` 일부", "'글'의 일부", '"글" 부분', "_글_ 문단", "**본문** 일부", "글**의** 부분", "글의 `일부`", "글의 **일부**", "포스트의 일부",
              "글" + chr(0x200B) + "의 일부", "글의" + chr(0x200B) + " 일부", "본문" + chr(0x2060) + " 부분")                # 보이지 않는 공백이 끼어도(12f)
    FINE = ("글 문장은 넣지 않는다", "글 문장을 넣지 않는다", "'글 문장' 은 넣지 않는다", "글 내용은 보내지 않는다", "글에서 일부러 줄인 값", "한글 일부", "한글 부분", "머리글 단락", "글자 일부",
            "글 목록의 일부", "일부 글", "(글) 일부", "글\n\n일부 항목", "글 중심 부분", "한글 중 일부", "본문 중심 단락")
    COMPOUNDS = ("블로그글 일부", "소개글의 일부", "후기글 문단", "인사글 중 일부", "홍보글 내용 부분", "요약글을 단락")                    # 앞에 한글이 붙은 합성어도 글이다(12g — 안전·시험 검증 Q6-2 의 A07: 옛 시험은 잡고 12c 틀은 놓쳤다)
    OLD_PHRASE = "글" + " " + "일부"                                       # 옛 시험(WIP11)이 부분 문자열로 찾던 철자 — 이어 붙여 만들어 이 파일 자신은 걸리지 않는다
    OLD_CARRIERS = tuple(before + "글" + " " + "일부" + after for before in ("", "이 ", "내 ", "블로그", "소개", "후기", "인사", "홍보", "요약", "칼럼", "긴 ", "새 ")
                         for after in ("", "을 보낸다", "만 보낸다", "는 AI 에 보낸다"))                       # 옛 시험이 잡던 꼴 — 새 틀도 모두 잡아야 한다(회귀)
    OLD_ONLY = ("한" + OLD_PHRASE, "머리" + OLD_PHRASE, OLD_PHRASE + "러")                  # 옛 시험이 잘못 잡던 말 — 글자 이름 '한글'·머리말 '머리글'·고의를 뜻하는 '일부러' 는 지나간다(12c 의 FINE 과 같은 뜻)
    LIMIT_PASS = ("작성한글 일부", "정한글 일부", "첫머리글 부분", "소제목머리글 일부")                              # 알려진 한계(D-1112 ⑦ ㉠) — 앞에 말이 붙은 '…한글'·'…머리글' 꼴은 지나간다(E′ 도 같았다)
    LIMIT_CAUGHT = ("댓글 일부", "손글 일부")                                  # 알려진 한계(D-1112 ⑦ ㉠) — 앞에 한글이 붙은 '댓글'·'손글' 같은 말은 12g 부터 걸린다(E′ 는 지나갔다)
    KNOWN_FILES = ("docs/AI_REQUEST.md", "docs/ARCHITECTURE.md", "docs/SECURITY.md", "README.md",                      # 알려진 열여덟 파일(E′ 의 열일곱 + 12f 가 더한 요청서 문서) — 목록은 줄일 수 없다(안전·시험 검증 Q6-3 의 A12: README.md 를 빼도 몰랐다)
                   "packaging/pkgcommon.py", "tests/test_net_ai_assist_endpoint.py", "tests/test_service_gemini_ledger.py", "tests/test_ui_opencard.py",
                   "src/chanceblog_desktop/capabilities.py", "src/chanceblog_desktop/net/client.py", "src/chanceblog_desktop/net/endpoints.py", "src/chanceblog_desktop/service/connections.py",
                   "src/chanceblog_desktop/service/format.py", "src/chanceblog_desktop/service/quota.py", "src/chanceblog_desktop/ui/adapters.py", "src/chanceblog_desktop/ui/core/open_state.py",
                   "src/chanceblog_desktop/ui/core/services.py", "src/chanceblog_desktop/ui/core/text.py")

    @classmethod
    def found(cls, text):
        """글에서 '글의 일부' 류의 말을 찾아 낸 구절들(없으면 빈 목록) — 허용 구절은 먼저 지운다(NUL 은 이어 붙지 않는 표시)."""
        for sentence in cls.ALLOWED:
            text = text.replace(sentence, chr(0))
        return [match.group(0) for match in cls.BAD.finditer(text)]

    def test_no_source_or_document_of_this_lane_says_a_part_of_the_post_is_sent(self):
        self.assertEqual([said for said in self.SAYS + self.MARKED + self.COMPOUNDS if not self.found(said)], [], "찾는 틀이 같은 뜻의 말을 놓친다")
        self.assertEqual([fine for fine in self.FINE if self.found(fine)], [], "찾는 틀이 승인된 문구나 다른 말을 잘못 잡는다")
        self.assertEqual([old for old in self.OLD_CARRIERS if not self.found(old)], [], "옛 시험(부분 문자열 '글 일부')이 잡던 말을 새 틀이 놓친다 — 앞에 한글이 붙은 합성어도 글이다")
        self.assertEqual([old for old in self.OLD_ONLY if self.found(old)], [], "옛 시험이 잘못 잡던 말('한글'·'머리글'·'일부러')은 지나가야 한다")
        self.assertEqual([said for said in self.LIMIT_PASS if self.found(said)], [], "알려진 한계(D-1112 ⑦ ㉠ 의 짝) — '…한글'·'…머리글' 꼴은 지나간다고 적었다: 왼쪽 경계를 바꿨으면 그 문장도 함께 고친다")
        self.assertEqual([said for said in self.LIMIT_CAUGHT if not self.found(said)], [], "알려진 한계(D-1112 ⑦ ㉠ 의 짝) — '댓글'·'손글' 같은 말은 걸린다고 적었다: 왼쪽 경계를 바꿨으면 그 문장도 함께 고친다")
        for sentence in self.ALLOWED:
            with self.subTest(allowed=sentence):
                self.assertTrue(self.BAD.search(sentence), "허용 구절은 걸릴 말을 담고 있어야 한다")
                self.assertEqual(self.found(sentence), [])
                self.assertFalse(("글" + " " + "일부") in sentence, "옛 철자는 허용하지 않는다")
                self.assertNotEqual(self.found(sentence[:-1]), [], "허용 구절은 문장 끝까지 맞아야 한다 — 한 글자만 짧아도 걸린다")
        self.assertEqual(sorted(set(self.KNOWN_FILES) - set(self.FILES)), [], "찾는 목록에서 알려진 파일이 빠졌다 — 목록은 줄일 수 없다(더하는 것은 된다)")                # 소스 주석·보안 문서 표·요청서 문서·README 는 빠지지 않는다(Q6-3)
        self.assertEqual(len(self.KNOWN_FILES), len(set(self.KNOWN_FILES)))
        for name in self.FILES:
            with self.subTest(file=name):
                self.assertEqual(self.found((ROOT / name).read_text(encoding="utf-8")), [], name)                        # 글 전체를 오류 글에 싣지 않으려고 걸린 구절만 낸다

    def test_the_decision_rows_of_this_lane_do_not_say_it_either_and_say_what_is_sent(self):
        rows = {}
        for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").split("\n"):
            match = re.match(r"\| (D-111[0-2]) \|", line)
            if match:
                rows[match.group(1)] = line
        self.assertEqual(sorted(rows), ["D-1110", "D-1111", "D-1112"])
        for key, line in rows.items():
            self.assertEqual(self.found(line), [], key)
        self.assertTrue("주제·키워드·소제목 이름·적어 둔 사실·앱이 만든 시기 신호·세부 요청 글" in rows["D-1110"] and "글 문장은 넣지 않는다" in rows["D-1110"])
        everything = "\n".join([(ROOT / name).read_text(encoding="utf-8") for name in self.FILES] + list(rows.values()))
        for sentence in self.ALLOWED:
            with self.subTest(allowed=sentence):
                self.assertTrue(sentence in everything, "문서에서 없어진 구절은 허용 목록에서도 뺀다")

    # ---- 접속(`ai_assist`)이 무엇을 보내는지 말하는 자리(12f, 안전·시험 검증 Q6) — 약속 절을 지우거나 '글 전체를 보낸다'·'본문을' 로 바꿔도 6개 모듈 224개 시험이 초록이던 틈 ----------------
    PROMISES = (                                              # (파일, 그 자리를 찾는 줄 머리, 그 줄이 글자 그대로 가져야 하는 구절)
        ("docs/SECURITY.md", "| `ai_assist` | `NET_AI_ASSIST` |", "요청 내용(주제·키워드·적어 둔 사실 등, 글 문장은 보내지 않는다)을 보내고 보완 글을 돌려받는다"),
        ("src/chanceblog_desktop/net/endpoints.py", "# AI 보조(`ai_assist`, AI-2a", "Gemini 에 요청 내용(주제·키워드·적어 둔 사실 등, 글 문장은 넣지 않는다)을 보내 보완 글을 받는"),
        ("src/chanceblog_desktop/net/endpoints.py", "# AI 보조(AI-2a, D-1110)", "Gemini 에 요청 내용(글 문장은 넣지 않는다)을 보내 보완 글을 받는다"),
        ("src/chanceblog_desktop/capabilities.py", "AI 보조 접속 스위치 하나(`NET_AI_ASSIST`", "요청 내용(주제·키워드·소제목 이름·적어 둔 사실·시기 신호·세부 요청 글 — 글 문장은 넣지 않는다)을 Gemini 에 보내 보완 글을 받는"),
        ("src/chanceblog_desktop/capabilities.py", "NET_AI_ASSIST = False", "요청 내용을 Gemini 에 보내 보완 글 받기 — 글 문장은 보내지 않는다"),
    )
    D1110_PROMISE = "이 길로 밖에 나가는 것은 사용자가 쓴 내용이다 — 주제·키워드·소제목 이름·적어 둔 사실·앱이 만든 시기 신호·세부 요청 글(글 문장은 넣지 않는다 — 072 승인 범위)"       # D-1110 ④ — 화면 글은 tests/test_ui_opencard.py 가 이미 같은 약속을 못박는다
    AI_WORDS = re.compile(r"ai_assist|NET_AI_ASSIST|AI 보조|Gemini|(?<![A-Za-z])AI(?![A-Za-z])|제미나이|구글|요청서")                      # AI 를 말하는 줄(접속 틀 이름·'AI' 한 낱말·제미나이·구글·요청서) — 요청서 문서는 모든 줄을 본다
    KIND = r"(?:전체|전문|내용|문장|문단|단락|일부|부분)"
    POST_PARTICLE = r"(?:의|을|를|은|는|도)?"
    TARGET = r"(?:(?:AI|Gemini|구글|제미나이|요청서?)" + MARK + r"(?:" + GAP + r"(?:에게|에|로|으로))?" + GAP + r")"
    SEND = (r"(?:내보내|내보낸|보내|보낸|보냅|보낼|넘기|넘긴|넘겨|넘깁|넘길|전송|전달|넣|담|싣|실어)"
            r"(?!지|으면 안|을 수 없|서는 안|선 안|면 안|는 (?:길|일|곳)(?:은|이) 없| 수(?:는)? 없| 일(?:은|이) 없)")                              # 부정('보내지 않는다'·'넣으면 안 된다'·'보내는 길은 없다'·'보낼 수 없다')은 지나간다
    SENT = re.compile(HEAD + MARK + POST_PARTICLE + GAP + r"(?:" + KIND + MARK + POST_PARTICLE + GAP + r")?" + TARGET + r"?(?:그대로" + GAP + r")?" + SEND)
    SENDS = ("글 전체를 보낸다", "본문을 보낸다", "본문을 Gemini 에 보낸다", "초안을 AI 에 그대로 보낸다", "원고 전체를 넘긴다", "글 문장을 넣는다", "글 전체를 AI 에게 전송한다", "게시글의 내용을 보내고",
             "**본문**을 보낸다", "글\n전체를 보낸다", "글" + chr(0x200B) + " 전체를 보낸다", "초안 전문을 Gemini 에 전달한다", "포스트를 AI 에 담아 보낸다", "글 문단을 구글 로 내보낸다", "글 문장을 요청에 넣는다",
             "글 전체를 보내고 보완 글을 돌려받는다", "글 전체를 AI 에 보냅니다", "본문 전체를 Gemini 에 보낼 수 있다", "초안 전체를 AI 에 넘깁니다", "글 전체를 AI 에 넘길 수 있다", "블로그글 전체를 AI 에 보낸다")
    NOT_SENDS = ("글 문장은 보내지 않는다", "글 문장은 넣지 않는다", "글 문장은 보내지 않아요", "글 문장을 넣지 않는다", "글 내용은 보내지 않는다", "요청 내용을 보내고 보완 글을 돌려받는다", "보내는 본문은 길마다 한도",
                 "JSON 본문 64 KiB 이하", "받는 본문 상한", "글을 밖으로 보내는 일 허용", "한글을 보낸다", "머리글을 넣는다", "글자를 보낸다", "글 문장을 넣으면 안 된다", "글 문장을 넣을 수 없다", "본문을 보내서는 안 된다",
                 "본문이 있는 길의 Content-Type", "글 문장은 AI 에 보내지 않는다", "읽은 글을 AI 에 보내는 길은 없다", "글을 AI 에 보낼 수 없다", "글을 AI 에 보낼 수는 없다", "글을 AI 에 보낼 일은 없다",
                 "글 전체를 AI 에 보내지 않습니다", "글 문장을 AI 에 넘기는 일은 없다", "글을 AI 에 보내선 안 된다")

    @classmethod
    def sent(cls, text):
        """글(본문)을 보낸다·넣는다고 말하는 구절들(없으면 빈 목록) — 허용 구절은 먼저 지운다. 부정('보내지 않는다')은 지나간다."""
        for sentence in cls.ALLOWED:
            text = text.replace(sentence, chr(0))
        return [match.group(0) for match in cls.SENT.finditer(text)]

    def test_the_places_that_say_what_the_connection_sends_promise_no_post_sentences_and_none_says_the_post_is_sent(self):
        self.assertEqual([said for said in self.SENDS if not self.sent(said)], [], "찾는 틀이 글을 보낸다는 말을 놓친다")
        self.assertEqual([fine for fine in self.NOT_SENDS if self.sent(fine)], [], "찾는 틀이 약속이나 다른 말을 잘못 잡는다")
        for name, head, promise in self.PROMISES:                  # ① 약속이 글자 그대로 있다 — 지우거나 '글 전체를 보낸다' 로 바꾸면 빨강
            with self.subTest(file=name, head=head):
                lines = [line for line in (ROOT / name).read_text(encoding="utf-8").split("\n") if head in line]
                self.assertEqual(len(lines), 1, f"{name}: '{head}' 가 든 줄이 {len(lines)}개다 — 이 시험의 PROMISES 줄 머리와 문서·소스를 함께 맞춘다")
                self.assertIn(promise, lines[0], f"{name}: 접속이 무엇을 보내는지 말하는 줄에서 '글 문장은 보내지(넣지) 않는다' 약속이 바뀌었거나 빠졌다 — 072 승인은 요청 내용이고 글 문장은 넣지 않는다: {lines[0].strip()[:90]}")
        rows = {}
        for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").split("\n"):
            match = re.match(r"\| (D-111[0-2]) \|", line)
            if match:
                rows[match.group(1)] = line
        self.assertIn(self.D1110_PROMISE, rows["D-1110"], "D-1110 ④ 의 약속('이 길로 밖에 나가는 것은 사용자가 쓴 내용이다 — … 글 문장은 넣지 않는다 — 072 승인 범위')이 바뀌었거나 빠졌다")
        scanned = 0
        for name in self.FILES:                                     # ② AI 를 말하는 줄(요청서 문서는 모든 줄)에는 글(본문)을 보낸다·넣는다는 말이 없다
            for number, line in enumerate((ROOT / name).read_text(encoding="utf-8").split("\n"), 1):
                if name == "docs/AI_REQUEST.md" or self.AI_WORDS.search(line):
                    scanned += 1
                    with self.subTest(file=name, line=number):
                        self.assertEqual(self.sent(line), [], f"{name}:{number}: AI 를 말하는 줄이 글(본문)을 보낸다·넣는다고 말한다 — 072 승인은 요청 내용이고 글 문장은 넣지 않는다")
        self.assertGreaterEqual(scanned, 300, "AI 를 말하는 줄을 거의 못 찾았다 — 이 시험의 AI_WORDS 와 FILES 를 함께 맞춘다")
        for key, line in rows.items():
            with self.subTest(row=key):
                self.assertEqual(self.sent(line), [], f"docs/DECISIONS.md {key} 이(가) 글(본문)을 보낸다·넣는다고 말한다")


class DocFactsTest(unittest.TestCase):
    """고침 라운드 1 이 문서에 적은 약속·알려 둔 한계 몇 개를 못박는다(되돌아옴 방지) — 문장 전체가 아니라 핵심 구절만 본다."""
    @staticmethod
    def rows():
        found = {}
        for line in (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8").split(chr(10)):
            match = re.match(r"\| (D-111[0-2]) \|", line)
            if match:
                found[match.group(1)] = line
        return found

    def test_the_decision_rows_say_what_has_to_be_closed_before_the_switch_is_turned_on(self):
        rows = self.rows()
        for phrase in ("켜기 번호 전 필수", "같은 효력의 확인 시험으로 닫는다", "아무것도 막지 않는다", "켜기 번호 전에 닫을 일", "첫 실사용 시험", "실제 발급된 키의 모양(`:` 가 드는지)", "알려진 한계(독립 검증 S 의 참고 S6-3·S6-4", "닫힌 정규식 틀이라 같은 뜻의 다른 말", "글자 못이라 같은 뜻의 다른 글은 못 잡는다", "시험 검증 Q 의 참고 Q6-2·Q6-4·Q6-5·Q6-7", "앞에 한글이 붙은 합성어('블로그글' 꼴)는 12g 가 되찾았고", "찾는 목록 열여덟 파일은 줄이면 시험이 알린다", "같은 모듈의 다른 시간 재는 두 자리", "표 칸 경계에 공백이 없는 줄은 가르지 못한다", "한정어를 요구하는 행 목록(`QUALITY_GATE_ROWS`)은 닫힌 목록", "그 앞에 말이 붙은 '…한글'·'…머리글' 꼴이고, '댓글'·'손글' 같은 말은 오히려 걸린다", "12g 의 '부르는 코드·화면은 없다' 경보", "셋만 찾으므로 낱말이 드러나지 않는 호출은 못 본다", "허용 파일 여덟 곳 안에 더한 함수(주입된 client 로 부르는 꼴)", "계산해 만들거나 나눠 쓴 이름", "목록 밖 이름(서드파티 `requests`", "`tests/test_net_allowlist.py` 가", "`tests/test_net_switches.py` 가", "허용 목록에 이유를 적어 더한 파일은 사람이 고른 것으로 치고", "경보가 초록이어도 세 문장이 참이라는 보증은 아니므로", "병합 전에 문서 세 문장(`NO_CALLER_CLAIMS`)을 소스와 사람이 맞춰 읽는다", "허용 파일 안에서 스위치를 돌려 정하는 꼴(`m.__dict__.update({…})`", "`exec('NET_AI_ASSIST = True')`", "이름이 변수인 `setattr(m, name, True)`", "밑줄 없이 붙여 쓴 클래스 이름(`AiAssistClient`)", "서드파티 `requests`·`httpx`, 표준 `asyncio`·`ftplib`·`smtplib`·`importlib.import_module`", "`from … import net` 으로 `net` 꾸러미를 가져와 `net.client` 를 쓰는 꼴", "경보를 넓혀 한계 표본이 울리게 되면 이 문장도 함께 고친다", "CPU 를 태우는 가짜 관문은 0.02초 이상으로 재져야 한다", "`timed` 안 주석에 옛 시계 이름(`perf_counter`)을 적기만 해도 글자 못이 틀리게 빨개지며"):
            self.assertTrue(phrase in rows["D-1112"], phrase)
        self.assertTrue("운영 경로 시험으로 닫는다" in rows["D-1111"] and "가짜 서버로 시험" in rows["D-1111"], "안전 차단·빈 결과·키 모양 응답 거절의 시험 이음새")
        self.assertTrue("켜기 번호 직전에 다시 대조한다" in rows["D-1110"] and "2026-12-03" in rows["D-1110"], "모델 이름표는 읽은 날 기준이다")
        for gone in ("한도가 더 빡빡", "예고 없이 사라"):
            self.assertFalse(gone in rows["D-1110"], "근거를 못 찾은 말은 적지 않는다: " + gone)

    def test_the_known_gaps_are_written_where_a_reader_of_the_security_and_the_architecture_looks(self):
        security = (ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8")
        architecture = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
        for phrase in ("상태 파일(`quota_state.json`)을 통째로 지우거나", "NAVER API HUB 와 같은 알려진 간극", "키 칸은 `:` 를 받지만 접속 틀의 키 모양은 받지 않는다", "보통 우선순위로는 1분 1회·하루 16회"):
            self.assertTrue(phrase in security, phrase)
        for phrase in ("⑥ 켜기 번호 전에 닫을 일", "시험 안에 둔 분류 이음새", "보통 우선순위로는 1분 1회·하루 16회", "고정 문장은 'AI 보조(Gemini)를 지금은 쓸 수 없습니다."):
            self.assertTrue(phrase in architecture, phrase)


if __name__ == "__main__":
    unittest.main()
