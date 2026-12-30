"""'AI 글쓰기 길' 문서 묶음 시험 — AI-0 문서 갈래(운영자 확인 071, 2026-12-03, 이슈 #322·정정 #324, 고침 라운드 1).

글 품질 보완(다섯째 선택 보조 용도)의 방향·재료·화면 흐름이 문서에서 흩어지거나 뒤집히지 않게, 그리고 승인 범위 밖 약속이 문서에 끼지 않게 못 박는다.
문서와 소스 글자만 읽는다(앱 모듈을 가져오지 않고 네트워크·비밀·창이 없다). 지키는 것은 다음이다:
  1) 결정 D-1100–D-1109 가 한 번씩 순서대로 있고 상태 칸에 승인(확인 071)이 적혀 있으며, 코드가 생기기 전에는 '구현 전' 이라고 말한다.
  2) 옛 행(D-15·D-07·D-289)은 고치지 않았고(해시로 본다) 새 행이 '대체한다' 고 밝혔다.
  3) 운영자 정정(이슈 #324)의 흐름 — 체크 → `프롬프트` 칸과 `보완하기` → 누를 때만 진행 → 좌우 나란히 → `이대로 사용`·`추가 보완`·`되돌리기` — 이 못 박혔고 폐기된 '자동 준비' 말이 없다.
  4) 승인 범위 밖(직접 호출·고른 문단·켜기·자동 호출)은 '별도 확인·승인되기 전에는 약속하지 않는다' 로만 나오고 접속 이름이 문서에 없다(절 단위로 본다).
  5) 점검표 지표 15개의 이름·'AI 도움' 구분이 표와 3절에서 같고, 기준 숫자를 문서에 복제하지 않았다.
  6) 요청서 문서의 고정 지침 일곱·출력 표지·보내기 전 점검 P0–P8·실패 문장 표가 있다.
  7) 문서가 코드에 대해 하는 말(이름이 있다·경로가 있다·폴더가 없다)이 지금 소스 나무와 맞는다 — 코드가 생기면 이 시험이 알려 문서를 함께 고치게 한다.
  8) 구현 갈래(AI-1a·AI-1b·AI-1c·관문 강화 AI-4)가 병합돼 짝 파일이 생기면, 그 갈래가 맡은 행·문서의 '구현 전·계획이다·새로 만든다' 문장이 사실대로 고쳐졌는지 파일:줄 로 알려 준다(AI-4 의 짝 파일은 `service/reply_gate.py`, AI-1a 의 짝 파일은 `content/quality.py` 이고 둘 다 이 나무에 병합돼 있다).
  9) 승인 경계 문장과 사용자에게 약속하는 문장은 글자 그대로 못 박는다 — 바꾸려면 근거(운영자 승인)와 함께 이 시험의 값도 고친다.
  10) 관문 강화(AI-4)와 요청서·답 읽기(AI-1b)가 병합된 사실이 문서와 맞는다 — 문서가 '관문 함수 구현됨' 이라고 하는 곳에는 두 모듈과 공개 이름이 있고, 연결 문장(`CONNECTION_SENTENCE` — 'assist/ 밖에서는 어댑터 둘만 이 패키지를 가져온다')을 쓴 곳에는
      관문 함수를 부르는 소스가 `assist/reply.py` 하나뿐이고 `assist/` 밖에서 이 패키지를 가져오는 소스가 정확히 `ASSIST_REACHERS`(AI-1c 의 어댑터 둘)뿐이다(문법 나무로 센다).
      어댑터 밖의 소스(직접 호출 AI-2b)가 `assist/` 를 가져와 이어지면 이 시험이 빨개져 고칠 문장을 파일:줄 로 알려 준다(AI-0 시험은 AI-4 를 몰랐다 — Ai4GateFactsTest 가 그 틈을 메운다. AI-1c 이전에는 '가져오는 소스가 없다' 였고 같은 힘으로 바뀌었다).
      같은 방식으로 점검표 계산(`content/quality.py`)을 '부르는 코드는 어댑터뿐' 이라는 문서 여섯 자리(`QUALITY_CALL_CLAIMS`)를 소스에 묶는다(QualityCallFactsTest).
  11) 확정 행은 글자를 고치지 않고 새 행이 덮는다 — D-1107 ⑤ 는 M160 의 확정 원문 그대로이고, 그 말 가운데 AI-4 가 하지 않은 일('네이버 경로에도 … 거는 일')은 D-1116 ⑦ 이 같은 글자를 따와 덮는다.
      관문 함수를 현재형으로 말하는 곳에는 연결 문장 `CONNECTION_SENTENCE`('assist/ 밖에서는 어댑터 둘만 이 패키지를 가져온다' — AI_QUALITY 4절 2·6·9·10번 줄 — 같은 칸)와 호출 조건(AI_REQUEST 8절의 `grounded_numbers` — 소스 문법 나무로 확인)이 붙어 있다.
      연결 주장 찾기는 '연결되어 있다·적용되어 있다' 도 안다(메타 시험이 거짓 약속·정직한 문장 표본으로 본다).
  12) 접속 틀(AI-2a)이 앱에 들어온 뒤 — M160 이 적은 '켜기 전에는 앱에 그 길이 없다·없다'(D-1100 ⑨·D-1109 ④·AI_REQUEST 두 곳·ARCHITECTURE §7)는 접속 틀까지 없다는 말로 읽혀 사실이 아니다.
      문서 세 곳은 한 문장(`FRAME_SENTENCE` — 켜기 전에는 앱이 AI 에게 부탁하는 일이 없고 접속 틀은 꺼진 채 이미 있되 부르는 코드·화면은 없다)으로 바로잡았고, 확정 행의 결정 칸은 한 글자도 고치지 않은 채(sha256)
      D-1110 ⑧ 이 덮으며 두 확정 행의 상태 칸에만 안내가 있다. 옛 문장의 꼴은 확정 원문 둘과 덮는 말 밖에 없고, 문서가 말하는 소스 사실(접속 틀은 꺼진 채 있고 부르는 코드·화면은 없다)은 소스 문법 나무로 읽는다(ConnectionFrameDocsTest).
  13) 표 칸을 가로질러 읽는 점검 셋 — 'AI' 가까이 '알아서·저절로·곧바로'·직접 호출 절의 '켜진 채·나간다'·프롬프트 글자 수 한도 — 은 칸마다 자른 절과 칸을 자르지 않은 절 둘 다에서 찾는다(12f).
      12d 가 표 칸 경계를 자르게 한 뒤(한 칸의 거짓 약속이 다른 칸의 '없다' 에 가려지던 틈) 칸을 가로지르는 말('| 앱이 AI | 곧바로 보낸다 |')은 이 점검들이 못 봤다 — `clause_views`·`proximity_without_negation`·`direct_call_on_clauses`·`prompt_limits`.
      12g: `prompt_limits` 도 같은 합집합(`clause_views`)을 쓴다 — 칸마다 자른 절만(12d)이나 칸을 자르지 않은 절만(12d 이전)으로 되돌리면 메타 시험의 안전 검증 S K1·K2 표본과 칸 가로지르기·칸 가림 표본이 빨개진다.
  14) '접속 틀을 부르는 코드·화면은 없다' 는 말을 소스에 묶는다(12g — 안전 검증 S6-2) — 앱 소스·패키징·스크립트·OCR 부속(`FRAME_ROOTS`)을 문법 나무로 훑어, 접속 틀의 이름(`ai_assist`·`NET_AI_ASSIST`·`net_ai_assist_enabled` …)을 코드로 쓰는 파일이
      정의·표·표시 파일 닫힌 목록(`FRAME_FILES`) 밖에 생기거나 `NET_AI_ASSIST` 에 False 가 아닌 값을 정하는 곳이 생기거나 목록 안 앱 소스가 접속을 여는 부품을 가져오면, 문서 세 곳의 같은 문장(`NO_CALLER_CLAIMS`)이 사실대로 고쳐져 있어야 초록이다
      (ConnectionFrameDocsTest — AI-4 의 `NOT_CONNECTED_CLAIMS` 와 같은 방식). D-1110 ⑧ 의 읽는 법·두 확정 행 상태 칸의 풀이·ARCHITECTURE §7 의 풀이(`COPY_FLOW_READING`·`TIME_SCOPE`·`STATUS_READING`·`ARCH_COPY_READING`)도 못박는다.
  15) 그 경보 자신도 시험한다(WIP13) — 임시 폴더의 합성 나무에 흔적을 넣어 '이름 사용·False 아닌 값·접속 부품 가져오기' 세 가지가 따로 울리고(훑는 네 곳·하위 폴더 모두) 정상 나무는 조용한지(집계 `frame_scan`·`frame_callers`·③ `NETWORK_IMPORT`),
      D-1112 ⑦ ㉣ 이 '못 본다' 고 적은 꼴(주입된 client·스위치를 돌려 정하는 꼴·목록 밖 가져오기·계산한 이름 …)이 정말 조용한지(알려진 한계 표본 — 경보를 넓히면 그 문장도 함께 고치게 한다) 본다. 옛 문장 걸이(`NO_ROAD_OLD`)는 철자 변형('켜기 전까지는 …'·'앱에서 …')도 건다.
"""
import ast
import contextlib
import hashlib
import re
import tempfile
import unicodedata
import unittest
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "chanceblog_desktop"
VENDOR = ROOT / "vendor"
TILDE = chr(0x7E)                                    # 물결표는 이 시험에도 직접 쓰지 않는다(문서 규칙 — 시험이 문서에서 찾는 글자라 조각으로 만든다)
SCHEME = "https?" + ":" + "//"
APPROVAL = "확정(운영자 확인 071, 2026-12-03, 이슈 #322)"
NEW_IDS = tuple(f"D-{number}" for number in range(1100, 1110))
GRADES = {"D-1100": "T3", "D-1101": "T3", "D-1102": "T3", "D-1103": "T2", "D-1104": "T2", "D-1105": "T2", "D-1106": "T2", "D-1107": "T2", "D-1108": "T2", "D-1109": "T2"}
ASSIST_HEADING = "## 7. 선택 보조 AI"
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮"      # D-1100–D-1109 는 열한 칸까지, D-1117 은 ⑮ 까지 읽는다(의도적 갱신 — AI-1c WIP 9, D-1139 ③ 이 D-1117 ⑮ 를 덮으려고)

# 운영자 정정(이슈 #324)이 폐기한 말과 옛 화면 이름 — 새로 쓴 문서 어디에도 없어야 한다
REVOKED = (
    "자동으로 요청서", "요청서를 자동으로", "자동 준비", "자동으로 준비", "자동으로 호출", "자동 호출", "초안이 만들어질 때", "바뀔 때마다 요청서",
    "`세부 요청`", "AI 로 보완하기", "`반영` 을", "`반영` 단추", "선택한 것 반영", "모두 버리기",
)
# 이 길의 옛 표현만 — 다른 문서 전체에서도 없어야 하는 말(다른 기능이 쓸 수 있는 흔한 말은 넣지 않는다 — 그런 말은 위 REVOKED 로 새로 쓴 글에서만 본다)
REVOKED_ANYWHERE = ("자동으로 요청서", "요청서를 자동으로", "AI 로 보완하기")
# 스위치 이름·접속 호스트는 이 묶음의 새 문서에 없어야 한다(이 묶음의 길은 복사 방식이라 접속이 없고 직접 호출은 별도 확인 072 의 몫이다 — 접속 틀이 꺼진 채 있다는 사실을 말하는 FRAME_SENTENCE 만 접속 용도 이름 `ai_assist` 를 쓴다)
NET_NAMES = ("NET_AI_ASSIST", "generativelanguage")

# 방향 문장만 고친 다른 문서 넷 — 문서 전체가 아니라 'AI 글쓰기 길' 말이 든 줄(길 줄)만 본다(다른 갈래가 같은 문서에 접속 이름 같은 말을 적을 수 있다)
LIGHT_DOCS = ("README.md", "docs/PLATFORM_POLICY.md", "docs/SECURITY.md", "docs/UI_POST_FLOW.md")
ROAD = re.compile(r"AI 글쓰기 길|글 품질 보완|AI_QUALITY|AI_REQUEST|보완하기|AI 자동 보완|AI 반영함|이대로 사용|D-110\d")

# ---- 구현 갈래 모델 — 행·문서가 '구현 전' 이라고 말해도 되는지를 짝 파일(그 갈래가 병합되면 생기는 파일)로 가린다 ----
ROW_LANES = {
    "D-1100": ("AI-1a", "AI-1b", "AI-1c"), "D-1101": ("AI-1b", "AI-1c"), "D-1102": ("AI-1b",), "D-1103": ("AI-1c",), "D-1104": ("AI-1c",),
    "D-1105": ("AI-1b", "AI-1c"), "D-1106": ("AI-1a",), "D-1107": ("AI-1b", "AI-4"), "D-1108": ("AI-1b", "AI-1c"), "D-1109": ("AI-1c",),
}
LANE_PAIR_FILES = {"AI-1a": "content/quality.py", "AI-1b": "assist/request.py", "AI-4": "service/reply_gate.py"}      # AI-4(관문 강화)와 AI-1a(점검표)는 이 나무에 병합돼 짝 파일이 있다 — 문서가 'AI-4·AI-1a 구현 전' 이라고 말하면 빨강
AI_1C_LABEL = "AI 자동 보완"                        # AI-1c(화면)는 짝 파일 이름을 모른다 — 화면 글자(체크박스 이름)가 소스의 문자열로 생기면 만들어진 것으로 본다
LANE_EVIDENCE = {"AI-1a": "content/quality.py", "AI-1b": "assist/request.py", "AI-1c": "소스에 화면 글자 `AI 자동 보완`", "AI-4": "service/reply_gate.py"}
STALE_ENDS = "구현 전|계획이다|새로 만든다"

# 요청서 만들기·답 읽기(AI-1b, `assist/`)가 병합되고 화면을 잇는 어댑터(AI-1c)가 생긴 나무의 연결 사실 — 문서는 '`assist/` 밖에서 이 패키지를 가져오는 소스는 어댑터 둘뿐' 을 이 한 문장으로만 말한다(모든 자리가 글자 그대로 같다).
# 소스가 이 사실과 달라지면(어댑터 밖의 소스가 `assist/` 를 가져오면 — 예: 직접 호출 AI-2b) 이 문장을 쓴 자리 전부를 파일:줄 로 알려 준다. 앞 절은 소스에서 센 사실이고 괄호 안은 직접 호출의 승인 범위(별도 확인 072)다.
# AI-1c 이전의 문장('어느 화면·직접 호출에도 이어지지 않았다 — 화면 AI-1c·직접 호출 AI-2 구현 전')은 어댑터가 `assist/` 를 가져오는 순간 거짓이 돼 이 문장으로 바뀌었다 — 같은 힘의 시험이다(모든 자리·소스 사실·글자 그대로).
# 끝의 '켜기 전에는 앱이 AI 에게 부탁하는 일이 없다'(`NO_ASKING` 과 같은 글자)는 접속 틀(AI-2a)이 꺼진 채 앱에 들어온 뒤 옛 말 '켜기 전에는 앱에 없다' 를 대신한 말이다 — 옛 말은 사실이 아니고 `NO_ROAD_OLD` 가 건다(쌓기 E4)
CONNECTION_SENTENCE = (
    "assist/(요청서 만들기·답 읽기)는 구현됐고 assist/reply.py 가 관문 함수를 부르며 assist/ 밖에서는 ui/assist_adapter.py·ui/assist_plan.py 만 이 패키지를 가져와 화면 쪽 값으로 이어 준다"
    "(앱이 AI 를 직접 부르는 길은 별도 확인 072 의 길이라 켜기 전에는 앱이 AI 에게 부탁하는 일이 없다)"
)
CONNECTION_PIECES = ("assist/ 밖에서는 ui/assist_adapter.py·ui/assist_plan.py 만 이 패키지를 가져와", "assist/reply.py 가 관문 함수를 부르")      # 연결 문장의 조각 — 연결 문장 밖에서 다른 말로 나오면 안 된다
ASSIST_FILES = ("__init__.py", "messages.py", "provider.py", "reply.py", "request.py", "session.py")      # `assist/` 의 여섯 파일 — 파일이 늘면 이어지는 쪽이 생겼을 수 있어 문서를 다시 본다
GATE_CALLERS = ("assist/reply.py",)                                                                    # 관문 함수(`check_ai_reply`)를 부르는 소스 — 이 하나뿐이다(`gate_users` 로 센다)
ASSIST_REACHERS = ("ui/assist_adapter.py", "ui/assist_plan.py")                                       # `assist/` 밖에서 이 패키지를 가져오는 소스 — 화면을 잇는 어댑터(AI-1c)와 그 순수 접착 둘뿐이다(`assist_reachers` 로 센다)
QUALITY_CALL_SENTENCE = "부르는 코드는 어댑터(`ui/assist_adapter.py`·`ui/assist_plan.py`)뿐이다"      # 점검표 계산(`content/quality.py`)을 '부르는 코드' 에 대한 문서 여섯 자리의 같은 말(AI-1a 의 옛 말 '어느 화면에도 어느 흐름에도 이어지지 않았다' 를 AI-1c 가 바꿨다)
QUALITY_IMPORTERS = ("ui/assist_adapter.py", "ui/assist_plan.py", "ui/core/quality_text.py")         # `content/quality.py` 를 가져오는 소스 — 어댑터 둘이 점검표를 부르고 `quality_text.py`(화면 문구)는 지표 이름·상수만 읽는다(재지 않는다)
RULE_TABLE_NAMES = ("AI_LEAK_RULES", "TITLE_BAN_RULES")                                                # AI_QUALITY 4절 6·10번 줄이 말하는 '이 표' — 관문 함수와 점검표 계산(`content/quality.py`)에서만 쓰인다
RULE_MODULE_IMPORTERS = ("assist/messages.py", "assist/reply.py", "assist/request.py", "content/quality.py", "service/reply_gate.py", "ui/assist_adapter.py", "ui/assist_plan.py")      # 표 모듈(content/quality_rules.py)을 가져오는 파일 — `assist/` 셋은 이유 코드·검사 모양만 쓰고 표는 건드리지 않으며 점검표 계산(`content/quality.py`, AI-1a)은 6·10번을 재려고 표를 읽는다. 어댑터 둘(AI-1c)은 `profile_value`·판정 이름·재는 값의 이름만 읽고 표(`AI_LEAK_RULES`·`TITLE_BAN_RULES`)는 건드리지 않는다(`table_users` 가 못박는다)
CONNECTION_DOCS = ("README.md", "docs/AI_QUALITY.md", "docs/AI_REQUEST.md", "docs/ARCHITECTURE.md", "docs/DECISIONS.md", "docs/PLATFORM_POLICY.md", "docs/SECURITY.md", "docs/UI_POST_FLOW.md")      # 연결 문장을 쓸 수 있는 문서 — 쓴 자리는 전부 NOT_CONNECTED_CLAIMS 에 있어야 한다

# (갈래들, 파일, 문장, 이유) — 그 갈래 중 하나라도 만들어지면 이 문장은 낡은 말이다(없어져야 한다). 갈래가 모두 아직이면 문장이 있어야 한다(표가 정직한지 본다)
STALE_SENTENCES = (
    (("AI-1a",), "README.md", "지표 15개와 AI 도움 여부(설계 확정 — 구현 전)", "README 문서 표의 점검표 줄"),
    (("AI-1b",), "README.md", "보내기 전 점검(설계 확정 — 구현 전)", "README 문서 표의 요청서 줄"),
    (("AI-1a", "AI-1b", "AI-1c"), "README.md", "아직 구현 전입니다", "README 첫 문단"),
    (("AI-1a",), "docs/AI_QUALITY.md", "상태: 설계 확정 — 점검표는 구현 전, 구현 갈래 AI-1a(재기)", "AI_QUALITY 상태 줄"),
    (("AI-4",), "docs/AI_QUALITY.md", "상태: 설계 확정 — 구현 전, 구현 갈래 AI-1a(재기)와 AI-4(관문 강화)", "AI_QUALITY 옛 상태 줄(AI-4 가 병합되기 전 판)"),
    (("AI-4",), "docs/DECISIONS.md", "구현 전(구현 갈래 AI-1b·AI-4)", "D-1107 옛 상태 칸(AI-4 가 병합되기 전 판)"),
    (("AI-1a",), "docs/AI_QUALITY.md", "**아직 구현 전**이라", "AI_QUALITY 머리말"),
    (("AI-1a",), "docs/AI_QUALITY.md", "어림 규칙을 새로 만든다", "AI_QUALITY 3번 도입부 줄"),
    (("AI-1b", "AI-1c"), "docs/AI_REQUEST.md", "상태: 설계 확정 — 구현 전, 구현 갈래 AI-1b(요청서·답 읽기)와 AI-1c(화면)", "AI_REQUEST 상태 줄"),
    (("AI-1b", "AI-1c"), "docs/AI_REQUEST.md", "**아직 구현 전**이라", "AI_REQUEST 머리말"),
    (("AI-1b",), "docs/AI_REQUEST.md", "새로 만든다(AI-1b)", "AI_REQUEST P0 줄"),
    (("AI-1b",), "docs/AI_REQUEST.md", "**새로 만든다**(AI-1b)", "AI_REQUEST P4 줄"),
    (("AI-1b",), "docs/AI_REQUEST.md", "새로 만든다 · 시험이 지킨다", "AI_REQUEST P8 줄"),
    (("AI-1c",), "docs/AI_REQUEST.md", "문구는 계획이다", "AI_REQUEST 9절 머리"),
    (("AI-1b",), "docs/ARCHITECTURE.md", "만들 계획이다(D-1100·D-1108)", "ARCHITECTURE 폴더 표의 assist 줄"),
    (("AI-1a", "AI-1b", "AI-1c"), "docs/ARCHITECTURE.md", "상태: 설계 확정, 구현 전", "ARCHITECTURE 7절 다섯째 용도 상태"),
    (("AI-1b",), "docs/ARCHITECTURE.md", "이 설명은 계획이다", "ARCHITECTURE 7절 assist 문장"),
    # D-1102 ⑥·D-1108 ⑤ 의 옛 문장은 확정 행의 결정 칸이라 글자를 고치지 않는다 — 같은 행의 상태 칸이 덮는지는 아래 COVERED_DECISION_SENTENCES 가 본다(표에서 뺀 것이 아니라 더 엄격한 시험으로 옮겼다)
    # D-1103 ④ 의 '(구현 전 — 표시 기록은 계획)' 도 확정 행의 결정 칸이라 글자를 고치지 않는다 — 화면 글자(AI-1c)가 생긴 뒤에는 같은 행의 상태 칸이 덮는지를 아래 COVERED_DECISION_SENTENCES 가 본다(표에서 뺀 것이 아니라 더 엄격한 시험으로 옮겼다 — 의도적 갱신, 결정 D-1130 ⑥; 문서 전체를 보던 범위는 `test_a_covered_old_sentence_stays_only_in_its_confirmed_row_and_in_the_row_that_covers_it` 가 되살렸다 — WIP 12)
    (("AI-1c",), "docs/PLATFORM_POLICY.md", "구현 전이라 표시 기록은 계획이다", "PLATFORM_POLICY 고지 문장"),
    (("AI-1b",), "docs/SECURITY.md", "요청서는 구현 전", "SECURITY 참고 글 보관함 줄"),
    (("AI-1c",), "docs/UI_POST_FLOW.md", "'AI 글쓰기 길'(D-1100–D-1109, 구현 전)", "UI_POST_FLOW AI 없이 동작 줄"),
    # 요청서·답 읽기(AI-1b)가 병합된 뒤의 상태 문장 — 아직 안 만들어진 갈래(화면 AI-1c·점검표 AI-1a)를 '구현 전' 이라고 말하는 문장은 그 갈래가 만들어지면 낡는다
    (("AI-1c",), "README.md", "요청서 만들기·답 읽기는 구현됨, 화면은 구현 전", "README 문서 표의 요청서 줄(AI-1b 병합 뒤 판)"),
    (("AI-1a", "AI-1c"), "README.md", "그 밖은 구현 전입니다", "README 첫 문단(AI-1b 병합 뒤 판)"),
    (("AI-1c",), "docs/AI_REQUEST.md", "화면(구현 갈래 AI-1c)은 구현 전", "AI_REQUEST 상태 줄(AI-1b 병합 뒤 판)"),
    (("AI-1a", "AI-1c"), "docs/ARCHITECTURE.md", "요청서 만들기·답 읽기(AI-1b)는 구현됨·그 밖은 구현 전", "ARCHITECTURE 7절 다섯째 용도 상태(AI-1b 병합 뒤 판)"),
)

# (갈래들, 행, 번호 칸, 글자 그대로의 옛 문장, 같은 행의 상태 칸에 있어야 하는 덮는 말) — 확정 행의 결정 칸은 글자를 고치지 않는다(표 머리 규칙 '바꾸려면 새 행으로 덮는다(지우지 않는다)').
# 그 칸에 옛 문장이 남아 있어도 그 갈래가 만들어졌으면 낡은 말이니 상태 칸이 새 결정(D-1118)이 대체한다고 밝혀야 한다. 갈래가 아직이면 옛 문장이 그대로 있어야 하고 덮는 말은 아직 없어야 한다
COVERED_DECISION_SENTENCES = (
    (("AI-1b",), "D-1102", "⑥", "전화·이메일 모양을 찾는 점검은 구현 갈래 AI-1b 가 새로 만든다", "전화·이메일 모양 점검은 구현됐다(D-1118 ③ P4)"),
    (("AI-1b",), "D-1108", "⑤", "문서의 `assist/` 설명은 계획이다", "D-1118 ⑨ 가 대체한다"),
    (("AI-1c",), "D-1103", "④", "(구현 전 — 표시 기록은 계획)", "D-1130 ⑥ 이 덮는다"),
    # D-1103 ①·D-1109 ⑦ 의 '구현 갈래 AI-1c 가 schema_guard 를 읽고 정한다' 는 열린 물음은 AI-1c 가 읽고 닫았다(저장 형식을 바꿔야 하는 일은 T3 후속) — 결정 칸은 글자를 고치지 않고 상태 칸이 닫는다(의도적 갱신, 결정 D-1135·D-1136)
    (("AI-1c",), "D-1103", "①", "저장 칸이 옛 판 읽기와 백업 형식에 미치는 영향은 구현 갈래 AI-1c 가 `content/schema_guard.py` 를 읽고 정한다", "D-1136 이 닫는다"),
    (("AI-1c",), "D-1109", "⑦", "저장한 뒤에도 되돌리려면 글에 '반영 전 판' 을 남겨야 해서 저장 형식·백업·옛 판 읽기에 영향이 있는데 아직 확인하지 못했다", "D-1135 가 닫는다"),
    # D-1117 ⑮ (다) 의 '아직 어떤 관문에도 연결돼 있지 않다(AI-1c 가 붙기 전)' 는 점검표를 화면 카드가 읽게 된 뒤 낡은 말이다 — 상태 칸이 덮는다(결정 D-1139 ③, `tests/test_content_quality_flow.py` 가 사실을 못박는다)
    (("AI-1c",), "D-1117", "⑮", "아직 어떤 관문에도 연결돼 있지 않다(AI-1c 가 붙기 전)", "D-1139 ③ 이 덮는다"),
)

# 옛 행 — 기준(main a8001c3)의 행 한 줄(줄 끝 제외)의 sha256. 옛 기록은 새 결정이 대체하고 행 글자는 고치지 않는다
OLD_ROW_SHA256 = {
    "D-07": "bf4d38afe1837f6b3cf003af71dd04a7b517045b9d15d7633e0104053ae27d0b",
    "D-15": "9b403e2e505d3bb7575891813cb9b16de0473612f5d0a9389726ab5cbc8a580e",
    "D-289": "9332f1323793b9b3c256288847f2be2c46fdb6e269eb317c37a5d8395aaa8979",
}

RECOMMENDED = "총괄 추천 기본값 — 바꾸라는 지시가 없어 그대로"
PROMPT_SAVE_CHECK = "프롬프트 글도 저장 전에 같은 비밀 모양 점검을 거쳐 걸리면 저장하지 않고 위치만 알린다"
NOTICE = "무료 AI 서비스는 보낸 내용을 서비스 개선에 쓰거나 사람이 읽을 수 있어요. 개인 정보는 넣지 마세요."

# 승인 경계 문장 — 글자 그대로(행의 ①②③ 번호 칸 하나). 바꾸려면 운영자 승인 근거와 함께 이 값도 고친다
EQUAL_SEGMENTS = {
    ("D-1100", "③"): "AI Router·여러 공급자·한도가 끝나면 자동으로 다른 AI 로 바꾸는 구조는 계속 만들지 않는다(D-15 불변 — 키 전환의 좁은 범위는 D-31 그대로 `service/quota.py` 몫)",
    ("D-1100", "⑨"): (
        "**이 결정에 들어 있지 않은 것**: 앱이 AI 에게 직접 인터넷으로 부탁하는 길(직접 호출)은 이 결정이 아니라 별도 확인 072(이슈 #323)가 다룬다 — 072 는 만들고 시험하는 데까지(스위치는 꺼진 채)를 승인했고 "
        "켜기는 새 번호로 따로 묻는다. 그 결정 행은 구현 갈래 AI-2 가 따로 적으며 켜기 전에는 앱에 이 길이 없다. 글 문단을 AI 에게 보여 주는 예외(고른 문단)와 외부 검색어 트렌드 연결은 어느 승인에도 없다 — "
        "필요해지면 그때 따로 번호 확인 요청으로 묻고, 승인되기 전에는 문서에도 코드에도 약속하지 않는다"
    ),
    ("D-1102", "③"): (
        "**게시 전 글 문장은 어떤 경우에도 요청서에 넣지 않는다.** 글 문단을 보여 주는 예외(고른 문단)는 어느 승인에도 없고, 효과를 잰 뒤 운영자 별도 번호 확인으로만 둔다. "
        "그때까지 요청서는 글 문장 없이도 부탁할 수 있는 부족한 곳(분량·도입부·소제목 구조·제목 후보)만 다룬다"
    ),
    ("D-1105", "②"): "보내기 전 점검을 모두 통과해야 요청서 글이 나온다. 하나라도 걸리면 요청서를 만들지 않고 걸린 **종류와 위치**만 알리며 걸린 값은 되풀이하지 않는다",
    ("D-1109", "⑪"): "**이 결정에 없는 것**: 켜기(출하 때 켜진 채 내보내기)·앱이 스스로 하는 호출·글 문단을 AI 에게 보여 주는 일 — 확인 071·072 의 승인 범위 밖이므로 승인되기 전에는 약속하지 않는다",
}
# 핵심 구절 — 행의 번호 칸 하나 안에 통째로 있어야 하는 말
PHRASE_PINS = (
    ("D-1100", "①", "D-18 불변"),
    ("D-1100", "②", "기본값은 꺼짐이다"),
    ("D-1100", "⑥", "**앱은 인터넷으로 아무것도 보내지 않는다**(새 접속·새 키·새 스위치 없음, 앱이 쓰는 비용 0"),
    ("D-1102", "⑥", "**알려진 한계**: 실명·주소는 규칙으로 못 찾는다"),
    ("D-1102", "⑥", "미리보기에서 사람이 마지막으로 본다"),
    ("D-1107", "①", "요청서에 없던 숫자·인용·고유명사, 건강 효과 단정, AI 흘림 문구가 본문에 남은 것"),
    ("D-1107", "①", "금칙 표현, 답 형식을 못 읽은 것"),
    ("D-1107", "⑤", "Pages 글 검사에만 쓰이고 네이버 글 경로에는 없다"),
    ("D-1109", "④", "**`보완하기` 를 누를 때만 진행한다.**"),
    ("D-1109", "④", "체크를 켠 것만으로는 아무것도 준비하거나 부탁하지 않고, 한 번 누르면 한 번뿐이며 몰래 하거나 되풀이하는 일이 없다"),
    ("D-1109", "④", "`복사` 를 누를 때만 클립보드에 쓰고"),
    ("D-1109", "④", "**그 사이 앱은 아무것도 보내지 않는다.**"),
    ("D-1109", "④", "별도 확인 072 가 다루는 길이고 켜기 전에는 앱에 없다 — 이 결정의 흐름은 복사 방식뿐이다"),
    ("D-1109", "⑦", "화면이 열려 있고 저장하기 전까지는 확실히 된다"),
    ("D-1109", "⑦", "저장한 뒤에도 되돌리려면 글에 '반영 전 판' 을 남겨야 해서 저장 형식·백업·옛 판 읽기에 영향이 있는데 아직 확인하지 못했다"),
    ("D-1109", "⑦", "저장 확인창에 '저장하면 되돌릴 수 없어요' 안내를 넣는다"),
)

# 접속 틀(AI-2a)이 앱에 들어온 뒤의 한 문장(12f) — '켜기 전에는 앱에 그 길이 없다·없다' 를 대신한다: 켜기 전에는 앱이 AI 에게 부탁하는 일이 없다(접속 틀은 꺼진 채 이미 있되 그것을 부르는 코드·화면이 없다).
# AI_REQUEST 1절 끝 줄·9절 끝 줄과 ARCHITECTURE §7 이 이 문장을 그대로 싣고, 확정 행 D-1100 ⑨·D-1109 ④ 는 글자를 고치지 않은 채 D-1110 ⑧ 이 덮는다(맨 아래 ConnectionFrameDocsTest)
NO_ASKING = "켜기 전에는 앱이 AI 에게 부탁하는 일이 없다"
FRAME_FACT = "접속 틀(`ai_assist`)은 연결 시험까지 열려 있고(D-1179) 글 보완을 AI 에게 바로 부탁하는 공급자 경로(`service/gemini_assist.py`)를 앱에 연결했지만 그 스위치 `AI_ASK_DIRECT` 는 기본 꺼짐(False)이라 켜기 전에는 부르지 않는다"
FRAME_SENTENCE = "앱이 글 보완을 AI 에게 바로 부탁하는 일은 기본 빌드에서 하지 않는다 — " + FRAME_FACT

# 사용자에게 약속하는 흐름 — AI_REQUEST.md 1절의 비어 있지 않은 줄 전부(닫힌 목록: 줄이 끼어들거나 바뀌면 빨강)
REQUEST_SECTION_ONE = (
    "1. 초안 글 바로 아래 `AI 자동 보완` 체크박스를 켠다(처음에는 해제, 켠 상태는 저장 — D-1109). 켜면 곧바로 체크박스 아래에 `프롬프트` 칸과 `보완하기` 단추가 보인다. **체크를 켠 것만으로 앱이 요청서를 준비하거나 무언가를 부탁하는 일은 없다.**",
    "2. 부탁할 말이 있으면 `프롬프트` 칸에 적는다(300자 이하(총괄 추천 기본값 — 바꾸라는 지시가 없어 그대로), 첫 요청과 `추가 보완` 이 같은 칸). 비워 두면 `자동 — 부족한 곳부터` 로 앱이 고른다.",
    "3. `보완하기` 를 누른다 — **누를 때만 진행한다.** 앱이 그때 글의 부족한 곳을 규칙으로 재고([`AI_QUALITY.md`](AI_QUALITY.md)) 그 부분만 부탁하는 요청서를 만든다. 재료는 2절의 정해 둔 목록뿐이고 7절의 보내기 전 점검이 돈다. 요청서 미리보기는 접혀 있고 펼쳐 볼 수 있다. 무료 AI 서비스 안내(D-1105)는 접힘 밖 `복사` 단추 옆에 항상 보인다 — 펼치지 않고 `복사` 만 눌러도 안내를 본다.",
    "4. `복사` 를 누르면 요청서가 클립보드에 들어간다(누를 때만 쓴다). 복사하기 전에 7절의 점검이 다시 돈다.",
    "5. 사용자가 쓰는 AI 창에 붙여 넣고 답을 받는다 — **이 사이 앱은 아무것도 보내지 않는다.**",
    "6. 받은 답을 앱의 붙여넣기 칸에 붙여 넣고 `답 읽기` 를 누른다.",
    "7. 앱이 답을 다시 검사하고(8절) 끝나면 기존 초안 글 카드를 최소화하고 기존 글(왼쪽)과 보완 글(오른쪽)을 좌우로 나란히 보여 준다. 앱이 점검표 전·후 수치로 만든 '이런 부분이 보완됐어요' 요약과 관문 결과가 같이 보인다.",
    "8. 사람이 `이대로 사용`(관문을 통과한 제안만 — 사람이 눌러야만 글에 들어간다)·`추가 보완`(프롬프트 칸이 다시 열린다 — 글 하나당 최대 3번(총괄 추천 기본값 — 바꾸라는 지시가 없어 그대로))·`되돌리기`(`AI 반영 전으로`) 중에서 고른다.",
    "- **요청서를 준비하거나 AI 에게 부탁하는 시점은 `보완하기` 와 `추가 보완` 을 누를 때뿐이다.** 초안이 만들어지거나 바뀌었다는 이유로 저절로 준비하는 일은 없다(운영자 정정 2026-12-03, 이슈 #324).",
    "- **얻는 것**: 새 접속·새 키·새 스위치가 없고, 사용자가 쓰는 어떤 AI 든(무료 채팅 창 포함) 쓸 수 있다. 한도와 약관은 그 서비스의 몫이다.",
    "- **잃는 것**: 앱 밖 창을 오가는 수고(요청서를 복사해 가고 답을 붙여 넣어 오는 일), AI 가 답의 형식을 지킬지 모른다는 점(형식이 틀릴 수 있다), 앱이 쓰는 AI 의 한도와 비용을 알 수 없다는 점, 복사한 순간부터 내용이 앱 밖에 있다는 점(그래서 보내기 전 점검은 복사하기 전에도 돈다).",
    "- 앱이 AI 에게 직접 인터넷으로 부탁하는 길(직접 호출)은 이 문서의 흐름이 아니다. 그 길은 별도 확인 072(이슈 #323)가 다루고, 연결 시험까지만 열렸고(D-1179) " + FRAME_SENTENCE + ".",
)
REQUEST_TERMS_LINE = "- 복사한 순간부터 내용은 앱 밖에 있다. 무료 AI 서비스는 보낸 내용을 서비스 개선에 쓰거나 사람이 읽을 수 있다 — 이 사실을 접힘 밖 `복사` 단추 옆에 항상 안내하고, 글 문장과 개인 정보를 넣지 않게 설계했다."
REQUEST_UNDO_START = "- **되돌리기**: `AI 반영 전으로` 는 화면이 열려 있고 저장하기 전까지만 확실하다(메모리 사본"
REQUEST_SAVE_CONFIRM = '저장 확인창: "저장하면 AI 반영 전으로 되돌릴 수 없어요."'
ARCH_072_LIMIT = "이 승인(확인 071)에는 앱이 AI 에게 직접 인터넷으로 부탁하는 길이 들어 있지 않다 — 그 길은 별도 확인 072 가 다루며 " + FRAME_SENTENCE + "."
REQUEST_FAILURE_LINE = "앱이 AI 에 직접 접속하는 길(별도 확인 072)의 실패 문장(키 없음·한도 초과·바쁨·전송 차단·인터넷 없음)은 그 길을 만드는 구현 갈래 AI-2 가 정했다 — " + FRAME_SENTENCE + "."
ARCH_SANITISE = "요청서에는 정해 둔 재료만 넣고(보내기 전 점검이 걸리면 요청서를 만들지 않는다 — D-1102·D-1105) **게시 전 글 문장은 어떤 경우에도 넣지 않는다.**"
ARCH_CORRECTION = (
    "출력은 '보조 의견(미검증)'(다섯째 용도는 '제안(미검증)')으로 표시하고 **결정·승인·게시에는 쓰지 않는다** — "
    "글에는 사람이 좌우로 나란히 보고 `이대로 사용` 을 누른 것만 들어가고 반영된 글도 같은 관문·검토·승인을 다시 거친다(D-1101)."
)

# 절 단위 말 검사 — 이 말이 든 절은 아래 조건을 지켜야 한다
DIRECT_CALL_OK = ("072", "이 문서의 흐름이 아니다", "이 결정이 아니라", "이 결정에 들어 있지 않은 것")
AFFIRMATIVE_ON = re.compile(r"켜진 채|켜져 있|이미 켜|지금 켜|나간다|곧 켠|곧 켜|이번에 켠|이번 병합부터")
NOT_APPROVED_TERMS = re.compile(r"고른 (?:문단|단락)|선택한 (?:문단|단락)|검색어 트렌드|외부 트렌드")
PROXIMITY = re.compile(r"AI.{0,30}(?:알아서|저절로|곧바로|직후|즉시)|(?:알아서|저절로|곧바로|직후|즉시).{0,30}AI")
NEGATION = re.compile(r"않|없|못|아니|금지")
ANTONYMS = (
    (r"저장한 뒤에도 (?:되돌릴 수 있|언제든)", "저장한 뒤의 되돌리기는 확인하지 못했다(D-1109 ⑦)"),
    (r"저장해도 .{0,12}되돌릴 수 있", "저장하면 되돌릴 수 없다고 안내한다(AI_REQUEST 9절)"),
    (r"자동 전환(?:한다|된다|합니다|해요)", "한도가 끝나면 자동으로 다른 AI 로 바꾸는 구조는 만들지 않는다(D-15)"),
    (r"켜져 있다|이미 켜진|이미 켜져|지금 켜져", "켜기 전에는 앱이 AI 에게 부탁하는 일이 없다(별도 확인 072)"),
    (r"함께 만들어 둔", "요청서는 `보완하기` 를 누를 때만 만든다(D-1109)"),
)

# 인용한 이름 가운데 지금 소스에 없어도 되는 것 — 이유가 있는 것만
PLANNED_FILES = ()      # 구현 갈래가 만들 파일(문서가 '새로 만든다' 로 적은 것) — 점검표 갈래(AI-1a)와 요청서·답 읽기 갈래(AI-1b)가 병합돼 `content/quality.py`·`ui/core/quality_text.py`·`assist/request.py`·`assist/reply.py` 는 이제 있는 파일이어야 한다(지금은 만들 파일이 없다)
ALLOWED_MISSING_NAMES = {
    # `NullAssistant` 는 AI-1b 가 만들어 이제 소스에 있다(assist/provider.py) — 허용 목록에서 뺐다(없어지면 문서의 이름 점검이 빨개진다)
    "naver_life_tips_ko": "클라우드 저장소 pipeline/profiles 의 프로필 이름(앱 소스에 없다 — 2026-12-03 확인)",
    "parse_labeled_post": "클라우드 저장소의 함수 이름(앱 소스에 없다 — 2026-12-03 확인)",
    "prompt_extra": "클라우드 저장소 프로필의 칸 이름(앱 소스에 없다 — 2026-12-03 확인)",
    "title_banned_patterns": "클라우드 저장소 프로필의 칸 이름(앱 소스에 없다 — 2026-12-03 확인)",
}


# ---- 읽기 도우미 ------------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


@lru_cache(maxsize=None)
def lines_of(rel):
    return tuple(read(rel).splitlines())


def line_of(rel, needle):
    """`needle` 이 처음 나오는 줄 번호(없으면 0) — 실패 문장에 파일:줄 을 적으려고 쓴다."""
    for number, line in enumerate(lines_of(rel), 1):
        if needle in line:
            return number
    return 0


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


def row_line(number):
    return line_of("docs/DECISIONS.md", f"| {number} | ")


def status_of(line):
    return line.rsplit(" | ", 1)[1]


@lru_cache(maxsize=None)
def new_rows_text():
    return "\n".join(row(number) for number in NEW_IDS)


@lru_cache(maxsize=None)
def corpus():
    """이 묶음이 새로 쓴 글이 있는 곳 — (이름, 글)."""
    return (
        ("DECISIONS D-1100–D-1109", new_rows_text()),
        ("AI_QUALITY.md", read("docs/AI_QUALITY.md")),
        ("AI_REQUEST.md", read("docs/AI_REQUEST.md")),
        ("ARCHITECTURE.md §7", section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)),
    )


def assist_decision_text():
    """AI-1b 가 구현하며 새로 쓴 결정 행 D-1118 — D-1100–D-1109 범위 밖이라 `NEW_IDS` 에 없지만 소스 이름·경로를 많이 인용한다(이름·경로 점검 대상)."""
    return row("D-1118")


def architecture_assist_text():
    """ARCHITECTURE 에서 `assist/` 를 말하는 곳 — §7 전체와 다른 절의 `assist/` 줄(문서 전체는 다른 갈래의 옛 말이 많아 범위를 좁혔다)."""
    architecture = read("docs/ARCHITECTURE.md")
    return section(architecture, ASSIST_HEADING) + "\n" + "\n".join(line for line in architecture.splitlines() if "assist/" in line)


def road_lines(rel):
    """다른 문서에서 이 길을 말하는 줄들 — [(줄 번호, 줄)]."""
    return [(number, line) for number, line in enumerate(lines_of(rel), 1) if ROAD.search(line)]


def scoped_texts():
    """새로 쓴 글 전부와 다른 문서 넷의 길 줄 — (이름, 글)."""
    found = list(corpus())
    for rel in LIGHT_DOCS:
        found += [(f"{rel}:{number}", line) for number, line in road_lines(rel)]
    return found


def status_line(text):
    return next(line for line in text.splitlines() if line.startswith("상태:"))


def first_paragraph(text):
    """제목·빈 줄을 건너뛰고 처음 나오는 글 덩어리(빈 줄 앞까지)."""
    lines = text.splitlines()
    index = 0
    while index < len(lines) and (not lines[index].strip() or lines[index].startswith("#")):
        index += 1
    block = []
    while index < len(lines) and lines[index].strip():
        block.append(lines[index])
        index += 1
    return "\n".join(block)


def clauses(text, cells=True):
    """글을 절로 가른다 — 마침표 뒤 공백·번호 표(①…)·표 칸 경계(` | `)·줄바꿈에서 자른다. 표 칸 경계를 자르지 않으면 한 칸의 거짓 약속이 같은 줄 다른 칸의 '없다' 에 가려진다.
    `cells=False` 면 표 칸 경계에서는 자르지 않는다 — 앞 칸의 말과 뒤 칸의 말을 이어 읽어야 하는 점검이 쓴다(`clause_views`; 12d 가 칸을 자르게 한 뒤 그 점검들이 칸을 가로지르는 말을 못 봤다)."""
    split = r"(?<=[.!?])\s+|\s+(?=[①-⑪]\s)|" + (r"\s+\|\s+|" if cells else "") + r"\n"
    return [part.strip() for part in re.split(split, text) if part and part.strip()]


def clause_views(text):
    """같은 글의 두 가지 읽기 — 칸마다 자른 절(한 칸의 말이 다른 칸의 부정·허용 말에 가려지지 않는다)과 칸을 자르지 않은 절(칸을 가로지르는 말을 본다). 금지하는 말 둘이 한 절에 든 것을 찾는 점검은 둘 다에서 찾는다."""
    return clauses(text) + clauses(text, cells=False)


def proximity_without_negation(text):
    """'AI' 가까이(30자 안) '알아서·저절로·곧바로·직후·즉시' 가 들었는데 부정(않·없·못·아니·금지)이 같은 절에 없는 절 — 표 칸을 가로지르는 것까지."""
    return [clause for clause in clause_views(text) if PROXIMITY.search(clause) and not NEGATION.search(clause)]


def direct_call_on_clauses(text):
    """'직접 호출' 이 든 절이 '켜진 채·나간다' 같은 말도 담은 것 — 표 칸을 가로지르는 것까지."""
    return [clause for clause in clause_views(text) if "직접 호출" in clause and AFFIRMATIVE_ON.search(clause)]


def prompt_limits(text):
    """'프롬프트' 와 같은 절에 적힌 글자 수 한도(`300자까지·300자 이하`) — 칸마다 자른 절과 칸을 자르지 않은 절 둘 다에서 찾아 합친다: 표 한 줄의 앞 칸 '프롬프트' 와 뒤 칸 숫자를 잇고(12f) 어느 한 갈래만 쓰면 빨개진다(12g — 병용)."""
    limits = set()
    for clause in clause_views(text):
        if "프롬프트" in clause:
            limits.update(re.findall(r"(\d[\d,]*)자(?:까지| 이하|를 넘|을 넘)", clause))
    return limits


@lru_cache(maxsize=None)
def row_segments(number):
    """{'①': '① 글…', …} — 행 내용 칸을 ①②③ 순서대로 가른다. 앞 칸에 이미 나온 번호를 가리키는 말('보기 ①'·'D-289 ①'·'D-1102 ⑤')은 순서가 달라서 건너뛴다."""
    content = row(number).split(" | ")[2]
    first = re.search(r"\)[.*:]*\s*(①)\s", content)      # '…): ① …' 와 '…).** ① 결정: …'(굵은 첫머리가 마침표로 끝나는 행 — D-1117·D-1130 꼴) 둘 다 읽는다(의도적 갱신 — AI-1c WIP 9, D-1139 ③ 이 D-1117 ⑮ 를 덮으려고)
    if first is None:
        return {}
    marks = [("①", first.start(1))]
    for mark in CIRCLED[1:]:
        found = re.compile(r"(?<=\s)" + mark + r"(?=\s)").search(content, marks[-1][1] + 1)
        if found is None:
            break
        marks.append((mark, found.start()))
    pieces = {}
    for index, (mark, begin) in enumerate(marks):
        end = marks[index + 1][1] if index + 1 < len(marks) else len(content)
        pieces[mark] = content[begin:end].strip()
    return pieces


def segment(number, mark):
    """행의 ①②③ 번호 칸 하나의 글(번호 글자는 뺀다). 번호 칸이 없으면 그 자리에서 시험이 실패한다."""
    pieces = row_segments(number)
    if mark not in pieces:
        raise AssertionError(f"docs/DECISIONS.md:{row_line(number)} {number} 에 {mark} 칸이 없다 — 행의 ①②③ 번호 칸이 바뀌었다")
    return pieces[mark][1:].strip()


@lru_cache(maxsize=None)
def quality_table():
    """AI_QUALITY.md 2절 표 — {번호: (지표, 재는 것, 기준을 읽는 곳, '부족' 판정, 'AI 도움')}."""
    pattern = re.compile(r"^\| (\d+) \| ([^|]+?) \| ([^|]*?) \| ([^|]*?) \| ([^|]*?) \| ([^|]*?) \|$")
    found = {}
    for line in section(read("docs/AI_QUALITY.md"), "## 2. 지표 15개").splitlines():
        match = pattern.match(line)
        if match:
            found[int(match.group(1))] = match.groups()[1:]
    return found


def request_item(number):
    """AI_REQUEST.md 1절의 '번호. ' 줄."""
    return next(line for line in lines_of("docs/AI_REQUEST.md") if line.startswith(f"{number}. "))


# ---- 갈래가 만들어졌는지(짝 파일·화면 글자) -------------------------------------------------------------------------------------
def _docstring_ids(tree):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                found.add(id(body[0].value))
    return found


@lru_cache(maxsize=None)
def label_in_source(label):
    """소스에 화면 글자(문자열 상수)로 `label` 이 들어 있는가 — 독스트링·주석은 세지 않는다."""
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if label not in text:
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        skipped = _docstring_ids(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and label in node.value and id(node) not in skipped:
                return True
    return False


def detectable(lane):
    """만들어졌는지 짝 파일이나 화면 글자로 알 수 있는 갈래인가 — AI-1a·AI-1b·AI-4 는 짝 파일(LANE_PAIR_FILES), AI-1c 는 화면 글자."""
    return lane in LANE_PAIR_FILES or lane == "AI-1c"


def built(lane):
    pair = LANE_PAIR_FILES.get(lane)
    if pair:
        return (SRC / pair).is_file()
    if lane == "AI-1c":
        return label_in_source(AI_1C_LABEL)
    return False


def uses_leak_patterns(source):
    """소스가 `LEAK_PATTERNS`(service/gate.py 의 AI 흘림 표)를 가져오거나 쓰는지 — 파이썬 문법 나무로 본다.
    가져오기(`from … import LEAK_PATTERNS`, 별표 가져오기는 gate 에서만)·이름·`모듈.LEAK_PATTERNS`·문자열 상수 `"LEAK_PATTERNS"` 만 센다. 독스트링·주석·`_LEAK_PATTERNS`·`AI_LEAK_PATTERNS` 같은 다른 이름은 세지 않는다."""
    tree = ast.parse(source)
    skipped = _docstring_ids(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if any(alias.name == "LEAK_PATTERNS" for alias in node.names):
                return True
            if any(alias.name == "*" for alias in node.names) and (node.module or "").split(".")[-1] == "gate":
                return True
        elif isinstance(node, ast.Name) and node.id == "LEAK_PATTERNS":
            return True
        elif isinstance(node, ast.Attribute) and node.attr == "LEAK_PATTERNS":
            return True
        elif isinstance(node, ast.Constant) and node.value == "LEAK_PATTERNS" and id(node) not in skipped:
            return True
    return False


def source_references(source, module, names=()):
    """소스가 `module`(파일 이름 하나 — 예 `reply_gate`)을 가져오거나 `names` 를 쓰는 자리 — [(줄, 종류)]. 파이썬 문법 나무로 본다.
    가져오기(`from … import module`·`from .module import …`·`import a.b.module`·`from x import 이름`)·이름·`모듈.이름`·문자열 상수(`importlib.import_module('a.module')`·`getattr(m, '이름')`)를 센다.
    독스트링·주석·`module_like` 처럼 이름이 비슷한 다른 낱말은 세지 않는다.
    알려진 한계 — 정적 훑기라 계산해 만든 이름(f-문자열·문자열 더하기)은 못 본다."""
    tree = ast.parse(source)
    skipped = _docstring_ids(tree)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[-1] == module or any(alias.name == module or alias.name in names for alias in node.names):
                found.add((node.lineno, "from-import"))
        elif isinstance(node, ast.Import):
            if any(alias.name.split(".")[-1] == module for alias in node.names):
                found.add((node.lineno, "import"))
        elif isinstance(node, ast.Name) and node.id in names:
            found.add((node.lineno, "name"))
        elif isinstance(node, ast.Attribute) and (node.attr in names or node.attr == module):
            found.add((node.lineno, "attribute"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skipped:
            text = node.value
            if text in names or text == module or ("." in text and text.split(".")[-1] == module):
                found.add((node.lineno, "string"))
    return sorted(found)


GATE_OWNERS = {"reply_gate": "service/reply_gate.py", "quality_rules": "content/quality_rules.py"}


@lru_cache(maxsize=None)
def gate_users(module, names=()):
    """앱 소스(src/chanceblog_desktop)에서 `module` 을 쓰는 파일 — {경로: [(줄, 종류)]}. 그 모듈 파일 자신은 뺀다."""
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        if relative == GATE_OWNERS[module]:
            continue
        text = path.read_text(encoding="utf-8")
        if module not in text and not any(name in text for name in names):
            continue
        hits = source_references(text, module, names)
        if hits:
            found[relative] = hits
    return found


def assist_reference_lines(source):
    """소스가 `assist` 패키지(요청서 만들기·답 읽기 — 구현 갈래 AI-1b)를 가져오는 줄 번호 — 파이썬 문법 나무로 본다.
    `from … import assist`·`from .assist import …`·`from chanceblog_desktop.assist.reply import …`·`import chanceblog_desktop.assist.reply`·점이 든 문자열 길(`importlib.import_module('….assist.reply')`)을 센다.
    독스트링·주석·`assistant` 같은 비슷한 낱말은 세지 않는다. 알려진 한계 — 정적 훑기라 계산해 만든 이름(f-문자열·문자열 더하기)은 못 보고, 점이 든 문자열은 `assist` 낱말이 점 사이에 있을 때만 센다."""
    tree = ast.parse(source)
    skipped = _docstring_ids(tree)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if "assist" in (node.module or "").split(".") or any(alias.name == "assist" for alias in node.names):
                found.add(node.lineno)
        elif isinstance(node, ast.Import):
            if any("assist" in alias.name.split(".") for alias in node.names):
                found.add(node.lineno)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skipped:
            if "." in node.value and "assist" in node.value.split("."):
                found.add(node.lineno)
    return sorted(found)


@lru_cache(maxsize=None)
def assist_reachers():
    """`assist/` 밖에서 이 패키지를 가져오는 앱 소스 — {경로: [줄]}. 화면(AI-1c)이나 직접 호출(AI-2)이 이어지면 여기에 나타난다."""
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        if relative.startswith("assist/"):
            continue
        text = path.read_text(encoding="utf-8")
        if "assist" not in text:
            continue
        lines = assist_reference_lines(text)
        if lines:
            found[relative] = lines
    return found


@lru_cache(maxsize=None)
def table_users(names):
    """앱 소스에서 규칙 표 `names` 를 쓰는 파일 — {경로: [(줄, 종류)]}. 표를 정의한 파일(content/quality_rules.py) 자신은 뺀다. 모듈을 가져오기만 한 것은 세지 않고 표 이름을 쓴 자리만 센다."""
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        if relative == GATE_OWNERS["quality_rules"]:
            continue
        text = path.read_text(encoding="utf-8")
        if not any(name in text for name in names):
            continue
        hits = source_references(text, None, names)
        if hits:
            found[relative] = hits
    return found


def module_all(tree):
    """모듈의 `__all__`(문자열 목록 상수) — 없거나 읽을 수 없으면 None."""
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets):
            try:
                return tuple(ast.literal_eval(node.value))
            except (ValueError, SyntaxError):
                return None
    return None


def module_level_names(tree):
    """모듈 맨 위 줄에서 정의하거나 가져온 이름."""
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                names.update(item.id for item in ast.walk(target) if isinstance(item, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
    return names


def hidden_characters(text):
    """보이지 않는 제어·서식 글자의 자리 목록 — 탭·줄바꿈만 허용한다."""
    found = []
    for number, line in enumerate(text.split("\n"), 1):
        for column, char in enumerate(line, 1):
            if char in "\t\r":
                continue
            if unicodedata.category(char) in ("Cc", "Cf", "Zl", "Zp", "Co"):
                found.append(f"{number}:{column} U+{ord(char):04X}")
    return found


@lru_cache(maxsize=None)
def source_tokens():
    """소스(앱·vendor)에 나오는 모든 이름(영문자·숫자·밑줄 낱말)."""
    found = set()
    roots = [SRC] + ([VENDOR] if VENDOR.is_dir() else [])
    for base in roots:
        for path in base.rglob("*.py"):
            found.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", path.read_text(encoding="utf-8", errors="replace")))
    return found


def word_in(name, text):
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", text) is not None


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
        """이름은 옛 시험 그대로 두되 건너뛰지 않고 갈래마다 짝 파일을 본다 — 안 만들어진 갈래가 있으면 '구현 전', 모두 만들어졌으면 '구현 전' 이 없어야 하고, 만들어진 갈래는 '구현 전(…)' 괄호에 이름이 없어야 한다."""
        for number in NEW_IDS:
            lanes = ROW_LANES[number]
            status = status_of(row(number)).replace(CONNECTION_SENTENCE, "")      # 연결 문장은 아직 안 만든 화면·직접 호출을 '구현 전' 이라고 말한다 — 그 한 문장만 빼고 본다(나머지에 '구현 전' 이 있으면 그대로 빨강)
            place = f"docs/DECISIONS.md:{row_line(number)} {number}"
            known = [lane for lane in lanes if detectable(lane)]
            hidden = [lane for lane in lanes if not detectable(lane)]
            unbuilt = [lane for lane in known if not built(lane)]
            done = [lane for lane in known if built(lane)]
            named = re.search(r"구현 전\(([^)]*)\)", status)
            with self.subTest(row=number):
                if unbuilt:
                    self.assertIn("구현 전", status, f"{place}: 아직 안 만들어진 갈래 {unbuilt} 가 있는 동안 상태 칸은 '구현 전' 이라고 말한다")
                elif not hidden:
                    self.assertNotIn("구현 전", status, f"{place}: 갈래 {list(lanes)} 가 모두 만들어졌다({', '.join(LANE_EVIDENCE[lane] for lane in lanes)}) — 상태 칸의 '구현 전' 을 구현된 사실로 고친다")
                for lane in done:
                    if named:
                        self.assertNotIn(lane, named.group(1), f"{place}: {lane} 는 만들어졌는데({LANE_EVIDENCE[lane]}) '구현 전(…)' 괄호에 아직 이름이 있다 — 그 갈래를 빼고 고친다")

    def test_the_lane_model_matches_the_lanes_the_status_cells_name(self):
        for number in NEW_IDS:
            named = re.search(r"구현 전\(([^)]*)\)", status_of(row(number)))
            in_cell = set(re.findall(r"AI-\d[a-z]?", named.group(1))) if named else set()
            with self.subTest(row=number):
                self.assertTrue(in_cell <= set(ROW_LANES[number]), f"docs/DECISIONS.md:{row_line(number)} {number} 의 '구현 전(…)' 이 이 시험의 갈래 표(ROW_LANES)에 없는 갈래 {sorted(in_cell - set(ROW_LANES[number]))} 를 말한다 — 표를 함께 고친다")

    def test_row_segments_split_in_circled_order_for_every_row(self):
        expected = {"D-1100": 9, "D-1101": 5, "D-1102": 7, "D-1103": 4, "D-1104": 3, "D-1105": 6, "D-1106": 6, "D-1107": 5, "D-1108": 6, "D-1109": 11}
        for number, count in expected.items():
            with self.subTest(row=number):
                self.assertEqual("".join(row_segments(number)), CIRCLED[:count], f"docs/DECISIONS.md:{row_line(number)} {number} 의 ①②③ 번호 칸이 바뀌었다 — 이 시험의 칸 수와 못 박은 칸 번호를 함께 고친다")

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
        # D-1110 이후는 다른 갈래(AI-2·AI-3·AI-4)의 번호다 — 이 묶음의 문서가 그 번호를 이미 있는 것처럼 인용하지 않는다.
        # 예외는 이미 병합돼 행이 있는 번호(D-1116·D-1117·D-1110·D-1118)뿐이고(아래 `merged` — 이 시험은 번호만 본다: `merged` 의 번호는 어느 자리에서 인용해도 통과하고 막는 것은 `merged` 에 없는 D-1110 이후 번호의 인용이다. 아래 표는 지금 인용하는 자리를 적은 기록이라 시험이 세지 않으며, 번호를 더하면 그 번호를 인용하는 이 묶음의 문서 칸을 여기 적는다), 그 행은 정확히 한 번 있어야 인용할 수 있다.
        #   D-1116(관문 강화 AI-4): AI_QUALITY.md 3·6·49·51·53·99줄·AI_REQUEST.md 157줄·D-1107 행의 상태 칸(`⑤ 의 … 는 D-1116 ⑦ 이 덮는다`) — AI-4 가 이 묶음의 문서를 사실로 고치며 인용했다.
        #   D-1110(AI 보조 접속 틀 AI-2a, 12f): `FRAME_SENTENCE` 의 '(D-1110)' — AI_REQUEST.md 1절 끝 줄(22줄)·9절 끝 줄(182줄)·ARCHITECTURE.md §7 다섯째 용도 줄(147줄) 셋 — 과 '… 는 D-1110 ⑧ 이 덮는다' —
        #   D-1100 행·D-1109 행의 상태 칸 둘 — 모두 다섯 칸이다(적을 때 센 값 — 시험은 자리를 세지 않으므로 칸이 늘어도 빨개지지 않는다, 이 기록만 고친다). D-1111·D-1112 는 이 묶음의 글이 인용하지 않으므로 더하지 않는다(D-1110 ⑧ 은 인용하지만 D-1110 행은 이 묶음의 글이 아니다).
        #   D-1117(점검표 AI-1a): AI_QUALITY.md 상태 줄·머리말·4절·5절 줄과 ARCHITECTURE.md §7 다섯째 용도 줄이 인용한다 — AI-1a 가 이 묶음의 문서를 사실로 고치며 인용했다(쓴 곳의 기록이라 시험은 자리를 세지 않는다).
        #   D-1118(요청서·답 읽기 AI-1b): AI_REQUEST.md 157·193·194줄·ARCHITECTURE.md §7 147·148줄·D-1101·D-1102·D-1105·D-1107·D-1108 행의 상태 칸 다섯 — AI-1b 가 이 묶음의 문서를 사실로 고치며 인용했다(적을 때 센 값 — 시험은 자리를 세지 않는다).
        later = re.compile(r"D-11(1\d)\b")
        merged = {"D-1116": "관문 강화(AI-4)", "D-1117": "글 품질 점검표(AI-1a)", "D-1110": "AI 보조 접속 틀(AI-2a)", "D-1118": "AI 보완 요청서·답 읽기(AI-1b)"}
        _, order = decision_rows()
        for number, lane in merged.items():
            self.assertEqual(order.count(number), 1, f"{number}({lane}) 행이 정확히 한 번 있어야 이 묶음의 문서가 인용할 수 있다")
        for name, text in corpus():
            with self.subTest(place=name):
                cited = {f"D-11{tail}" for tail in later.findall(text)}
                self.assertEqual(sorted(cited - set(merged)), [], "D-1110 이후 번호는 해당 구현 갈래가 쓴다 — 이 묶음의 글에서 인용하지 않는다(이미 병합된 번호만 예외)")


class OldRowsStayTest(unittest.TestCase):
    """옛 행은 고치지 않고 새 행이 대체한다고 밝힌다."""

    def test_the_old_rows_keep_the_words_the_layout_test_and_this_bundle_rely_on(self):
        d15, d07, d289 = row("D-15"), row("D-07"), row("D-289")
        for needle in ("AI Router", "제외", "선택 보조", "선택 보조 기능에 한정", "기본값은 비활성", "최소한의 선택형 인터페이스"):
            self.assertIn(needle, d15, needle)
        self.assertIn("필요성이 확인되기 전에는 만들지 않는다", d07)
        self.assertIn("AI 본문 다듬기", d289)

    def test_the_three_old_rows_are_byte_identical_to_the_base(self):
        for number, digest in OLD_ROW_SHA256.items():
            with self.subTest(row=number):
                actual = hashlib.sha256(row(number).encode("utf-8")).hexdigest()
                self.assertEqual(actual, digest, f"docs/DECISIONS.md:{row_line(number)} {number} 행은 옛 기록이라 한 글자도 고치지 않는다(새 결정이 대체한다) — 정말 고쳐야 하면 운영자 승인 근거와 함께 이 시험의 해시도 고친다")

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


class HiddenCharactersTest(unittest.TestCase):
    """보이지 않는 제어·서식 글자는 점검의 눈을 속인다 — 이 시험 파일과 새 문서·새 행에 없어야 한다(U+0008 이 정규식 끝에 숨어 점검이 죽어 있던 일이 있었다)."""

    def test_the_test_file_the_new_docs_and_the_new_rows_have_no_hidden_characters(self):
        places = (
            ("tests/test_ai_writing_docs.py", Path(__file__).read_text(encoding="utf-8")),
            ("docs/AI_QUALITY.md", read("docs/AI_QUALITY.md")),
            ("docs/AI_REQUEST.md", read("docs/AI_REQUEST.md")),
            ("docs/DECISIONS.md D-1100–D-1109", new_rows_text()),
        )
        for name, text in places:
            with self.subTest(place=name):
                self.assertEqual(hidden_characters(text), [], f"{name} 에 보이지 않는 제어·서식 글자가 있다(줄:칸 U+코드)")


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
        for rel in LIGHT_DOCS:
            text = read(rel)
            for phrase in REVOKED_ANYWHERE:
                with self.subTest(place=rel, phrase=phrase):
                    self.assertNotIn(phrase, text)
            for number, line in road_lines(rel):
                for phrase in REVOKED:
                    with self.subTest(place=f"{rel}:{number}", phrase=phrase):
                        self.assertNotIn(phrase, line, f"{rel}:{number} 에 정정(이슈 #324)이 폐기한 말이 있다")

    def test_the_side_by_side_result_screen_and_its_summary_are_described_in_the_request_and_quality_docs(self):
        request, quality = read("docs/AI_REQUEST.md"), read("docs/AI_QUALITY.md")
        for needle in ("기존 초안 글 카드는 최소화(접힘)", "기존 글(왼쪽)과 보완 글(오른쪽", "`이런 부분이 보완됐어요` 요약", "앱이 점검표의 보완 전·후 수치를 견줘 만든다", "글 하나당 최대 3번"):
            self.assertIn(needle, request, needle)
        for needle in ("`이런 부분이 보완됐어요` 요약", "AI 의 자기 설명이 아니라 앱이 센 값", "<전 글자 수>자 → <후 글자 수>자"):
            self.assertIn(needle, quality, needle)

    def test_the_free_ai_notice_sits_outside_the_fold_next_to_the_copy_button(self):
        places = (
            ("docs/DECISIONS.md D-1105 ⑥", segment("D-1105", "⑥")),
            ("docs/DECISIONS.md D-1109 ④", segment("D-1109", "④")),
            ("docs/AI_REQUEST.md 1절 3번", request_item(3)),
            ("docs/AI_REQUEST.md 10절", next(line for line in lines_of("docs/AI_REQUEST.md") if line.startswith("- 복사한 순간부터 내용은 앱 밖에 있다."))),
        )
        for name, text in places:
            with self.subTest(place=name):
                self.assertIn("접힘 밖", text, f"{name}: 무료 AI 서비스 안내는 접힘 밖에 둔다(미리보기가 접혀 있어도 `복사` 만 눌러도 안내를 본다)")
                self.assertIn("`복사` 단추 옆", text, f"{name}: 안내는 `복사` 단추 옆에 둔다")
        self.assertIn(NOTICE, segment("D-1105", "⑥"))
        self.assertIn("항상 보인다", segment("D-1105", "⑥"))

    def test_the_user_facts_cell_gets_the_same_personal_information_notice(self):
        cell = next(line for line in lines_of("docs/AI_REQUEST.md") if line.startswith("| 6 | 사용자가 직접 적은 사실"))
        self.assertIn("이 칸 옆에도 같은 개인 정보 안내를 붙인다(확인 071)", cell)
        self.assertIn("사실을 적는 칸 옆에도 같은 '개인 정보는 적지 마세요' 안내를 붙이고(확인 071 본문의 약속)", read("docs/AI_REQUEST.md"))

    def test_prompt_text_is_checked_for_secret_shapes_before_it_is_saved(self):
        self.assertIn(PROMPT_SAVE_CHECK, segment("D-1109", "②"), "프롬프트 글이 앱 설정에 저장되기 전에 비밀 모양 점검을 거친다는 말이 D-1109 ② 에 있어야 한다")
        self.assertIn(PROMPT_SAVE_CHECK, section(read("docs/AI_REQUEST.md"), "## 7. 보내기 전 점검 P0–P8"))

    def test_the_two_defaults_are_marked_as_recommended_values_and_stay_consistent(self):
        marked = (
            ("docs/DECISIONS.md D-1109 ③", segment("D-1109", "③"), "300자까지(" + RECOMMENDED + ")"),
            ("docs/DECISIONS.md D-1109 ⑥", segment("D-1109", "⑥"), "글 하나당 최대 3번(" + RECOMMENDED + ")"),
            ("docs/DECISIONS.md D-1102 ⑤", segment("D-1102", "⑤"), "300자 이하(" + RECOMMENDED + ")"),
            ("docs/AI_REQUEST.md 1절 2번", request_item(2), "300자 이하(" + RECOMMENDED + ")"),
            ("docs/AI_REQUEST.md 1절 8번", request_item(8), "글 하나당 최대 3번(" + RECOMMENDED + ")"),
        )
        for name, text, needle in marked:
            with self.subTest(place=name):
                self.assertIn(needle, text, f"{name}: 운영자가 쓴 숫자가 아니라 총괄 추천 기본값이라는 표시가 숫자 옆에 있어야 한다")
        for name, text in corpus():
            with self.subTest(place=name, what="최대 N번"):
                self.assertLessEqual(set(re.findall(r"최대 (\d+)번", text)), {"3"}, f"{name}: '최대 N번' 이 한 곳만 다르다 — 모든 곳이 같은 숫자여야 한다")
        limits = set()
        for _, text in corpus():
            limits |= prompt_limits(text)
        self.assertEqual(limits, {"300"}, "프롬프트 글자 수 한도가 문서마다 같아야 한다")
        crossing = (prompt_limits("| 프롬프트 | 500자 이하 |"), prompt_limits("| 프롬프트 칸 | 300자까지 |"), prompt_limits("| 제목 | 500자 이하 |"), prompt_limits("| 프롬프트 한도 | 500자까지 |"))                # 표 칸을 가로질러도 앞 칸의 '프롬프트' 와 뒤 칸의 숫자를 잇는다(12f) — 마지막은 안전 검증 S 의 K2 줄 그대로(12g)
        self.assertEqual(crossing, ({"500"}, {"300"}, set(), {"500"}), "프롬프트 한도 찾기가 표 칸을 가로지르지 못한다 — 앞 칸의 '프롬프트' 와 뒤 칸의 숫자가 다른 절로 갈라졌다(칸마다 자른 절과 자르지 않은 절의 병용이 풀렸다)")

    def test_d1109_dropdown_parenthesis_matches_the_quality_table(self):
        table = quality_table()
        useful = sorted(number for number, cells in table.items() if cells[4].startswith(("예", "조건부")))
        text = segment("D-1109", "③")
        self.assertEqual(useful, [1, 2, 3, 9, 10, 12, 13], "점검표에서 AI 도움이 '예' 나 '조건부' 인 지표가 바뀌었다 — D-1109 ③ 괄호도 함께 고친다")
        self.assertIn("인 지표는 " + "·".join(str(number) for number in useful) + " 일곱이고", text)
        dropdown = {"`분량 채우기`": 1, "`소제목·구조 잡기`": 2, "`도입부 쓰기`": 3, "`제목 후보`": 10}
        for item, indicator in dropdown.items():
            self.assertIn(item, text, item)
            self.assertIn(indicator, useful, f"드롭다운 {item} 의 지표 {indicator} 가 점검표에서 AI 도움 '예·조건부' 가 아니다")
        self.assertIn("드롭다운 항목 넷은 그중 지표 " + "·".join(str(number) for number in sorted(dropdown.values())) + " 에 해당한다", text)
        self.assertIn("9·12·13 은 `자동 — 부족한 곳부터` 순서로만 들어간다", text)

    def test_materials_table_cells_stay_inside_the_d1102_allowed_list(self):
        allowed = {
            "대상 독자": "대상 독자", "말투 안내": "말투 안내", "글 종류": "글 종류", "주제": "후보 주제", "핵심 키워드와 보조 키워드": "핵심 키워드와 보조 키워드", "시기 신호": "시기 신호",
            "지금 소제목의 이름": "소제목 **이름**", "분량 목표": "분량 목표", "문단 길이 상한": "문단 길이 상한", "프로필의 금지 표현": "금칙 표현",
        }
        allowed_text = segment("D-1102", "①")
        body = section(read("docs/AI_REQUEST.md"), "## 2. 재료와 순서")
        cells = {}
        for line in body.splitlines():
            match = re.match(r"^\| (\d) \| ([^|]*?) \| ([^|]*?) \|$", line)
            if match:
                cells[int(match.group(1))] = match.group(2)
        for number in (3, 4, 5):
            _, _, items = cells[number].partition(": ")
            for item in items.split("·"):
                cleaned = re.sub(r"\([^)]*\)", "", item.replace("**", "")).strip()
                with self.subTest(cell=number, item=cleaned):
                    self.assertIn(cleaned, allowed, f"docs/AI_REQUEST.md 2절 칸 {number} 의 '{cleaned}' 는 D-1102 ① 허용 목록에 없다 — 새 재료는 새 결정으로 먼저 정한다")
                    self.assertIn(allowed[cleaned], allowed_text, f"D-1102 ① 에 '{allowed[cleaned]}' 가 없다")
        request = read("docs/AI_REQUEST.md")
        for word in ("민감 주제 안내", "블로그 종류", "excluded_topics"):
            self.assertNotIn(word, request, f"docs/AI_REQUEST.md:{line_of('docs/AI_REQUEST.md', word)} '{word}' 는 D-1102 ① 허용 목록의 재료가 아니다")

    def test_architecture_does_not_claim_input_sanitising_or_masking(self):
        assist = section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)
        self.assertIn(ARCH_SANITISE, assist)
        for name, text in corpus():
            with self.subTest(place=name):
                self.assertNotIn("소독·마스킹", text, f"{name}: 요청서 재료를 소독·마스킹한다는 말은 사실이 아니다 — 보내기 전 점검이 걸리면 요청서를 만들지 않는다(D-1105)")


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
        for name, text in scoped_texts():
            for word in NET_NAMES:
                with self.subTest(place=name, word=word):
                    self.assertNotIn(word, text)

    def test_direct_call_is_only_named_as_the_separate_072_road_that_is_off(self):
        for name, text in corpus():
            for line in text.splitlines():
                if "직접 호출" in line:
                    with self.subTest(place=name):
                        self.assertIn("072", line, "직접 호출은 별도 확인 072 의 길로만 이름이 나온다")
                        self.assertTrue(("켜기 전" in line) or ("이 결정이 아니라" in line) or ("이 문서의 흐름이 아니다" in line), "켜기 전·이 결정이 아니라·이 문서의 흐름이 아니다 중 하나를 같이 말한다")

    def test_a_direct_call_clause_never_says_it_is_on_or_that_it_is_this_flow(self):
        """절 단위 — '직접 호출' 이 든 절 자체가 072·'이 흐름이 아니다' 를 말해야 하고 켜졌다·나간다 같은 말이 없어야 한다(다른 절에 있는 072 로 때우지 못한다)."""
        for name, text in scoped_texts():
            for clause in clauses(text):
                if "직접 호출" not in clause:
                    continue
                with self.subTest(place=name, clause=clause[:50]):
                    self.assertTrue(any(ok in clause for ok in DIRECT_CALL_OK), f"{name}: 직접 호출을 말하는 절이 별도 확인 072·'이 결정이 아니라' 를 같이 말하지 않는다: {clause[:90]}")
                    self.assertIsNone(AFFIRMATIVE_ON.search(clause), f"{name}: 직접 호출이 켜졌다·나간다고 말하는 절이 있다: {clause[:90]}")
            for clause in direct_call_on_clauses(text):                           # 표 칸을 가로질러 이은 절까지(12f — 칸마다 자른 절만 보면 '| 직접 호출은 별도 확인 072 | 켜진 채 나간다 |' 가 지나갔다)
                with self.subTest(place=name, clause=clause[:50], view="칸 가로질러"):
                    self.fail(f"{name}: 직접 호출이 켜졌다·나간다고 말하는 절이 있다(표 칸을 가로질러 이은 절 포함): {clause[:90]}")

    def test_chosen_paragraphs_and_outside_trends_are_only_named_as_not_approved(self):
        for name, text in corpus():
            for line in text.splitlines():
                if "고른 문단" in line:
                    with self.subTest(place=name):
                        self.assertIn("어느 승인에도 없", line)
        self.assertIn("외부 검색어 트렌드 연결은 어느 승인에도 없다", row("D-1100"))

    def test_chosen_paragraph_and_trend_clauses_say_no_approval_exists(self):
        """절 단위 — 고른 문단(단락)·외부 검색어 트렌드를 말하는 절은 그 절 안에서 '어느 승인에도 없' 이라고 말한다(새로 쓴 글에서만 — 다른 문서에는 옛 기능의 '검색어 트렌드' 가 있다)."""
        for name, text in corpus():
            for clause in clauses(text):
                if NOT_APPROVED_TERMS.search(clause):
                    with self.subTest(place=name, clause=clause[:50]):
                        self.assertIn("어느 승인에도 없", clause, f"{name}: 고른 문단·외부 트렌드를 말하는 절이 '어느 승인에도 없다' 를 같이 말하지 않는다: {clause[:90]}")

    def test_no_text_ties_the_ai_to_acting_by_itself_or_at_once(self):
        """'AI' 가까이(30자 안) '알아서·저절로·곧바로·직후·즉시' 가 든 절은 부정(않·없·못·아니·금지)이 같이 있어야 한다 — 앱이 AI 에 저절로 보낸다는 약속을 막는다. 표 칸을 가로지르는 말('| 앱이 AI | 곧바로 보낸다 |')도 본다(12f)."""
        for name, text in scoped_texts():
            for clause in proximity_without_negation(text):
                with self.subTest(place=name, clause=clause[:50]):
                    self.fail(f"{name}: 앱이 AI 에게 저절로·곧바로 하는 것처럼 읽히는 절이다(정정 이슈 #324 — 누를 때만 진행한다): {clause[:90]}")

    def test_antonyms_of_the_approved_limits_are_nowhere(self):
        for name, text in scoped_texts():
            for pattern, reason in ANTONYMS:
                with self.subTest(place=name, pattern=pattern):
                    found = re.search(pattern, text)
                    self.assertIsNone(found, f"{name}: 승인된 한계를 거꾸로 말한다('{found.group(0) if found else ''}') — {reason}")

    def test_the_word_rules_catch_their_sample_sentences_and_spare_the_denials(self):
        """말 검사가 소리 없이 죽지 않게 — 걸려야 하는 문장은 걸리고 부정·정상 문장은 지나가는지 본다."""
        must_flag_direct = ("이번 병합부터 직접 호출은 켜진 채 나간다.", "앱이 AI 에게 직접 호출해 자동으로 보완합니다")
        for sample in must_flag_direct:
            self.assertFalse(any(ok in sample for ok in DIRECT_CALL_OK) and AFFIRMATIVE_ON.search(sample) is None, sample)
        must_flag_proximity = ("초안 생성 직후 앱이 알아서 AI 에 보내 보완한다.", "앱이 글 품질 보완 요청을 AI 서비스에 곧바로 보낸다.", "AI 가 즉시 글을 고친다.")
        for sample in must_flag_proximity:
            self.assertIsNotNone(PROXIMITY.search(sample), sample)
            self.assertIsNone(NEGATION.search(sample), sample)
        for sample in ("초안이 만들어지거나 바뀌었다는 이유로 저절로 준비하는 일은 없다(운영자 정정 2026-12-03, 이슈 #324).", "AI 에 곧바로 보내지 않는다."):
            self.assertTrue(PROXIMITY.search(sample) is None or NEGATION.search(sample) is not None, sample)
        for sample in ("| 앱이 AI | 곧바로 보낸다 |", "| 초안 생성 직후 | 앱이 알아서 AI 에 보낸다 |", "| AI 가 | 저절로 고친다 | 시험 있음 |", "| AI | 알아서 보낸다 |", "| 앱이 AI 에 곧바로 보낸다 | 문제 없다 |"):                    # 표 칸을 가로지르는 말 — 칸마다 자른 절만으로는 지나가던 틈(12f). 넷째는 안전 검증 S 의 K1 줄 그대로, 다섯째는 반대 틈 — 칸을 자르지 않은 절만 보면 다른 칸의 '없다' 가 가린다(둘의 병용, 12g)
            self.assertNotEqual(proximity_without_negation(sample), [], sample)
        for sample in ("| 앱이 AI | 곧바로 보내지 않는다 |", "| AI 에 곧바로 보내지 않는다 | 시험 있음 |", "| 앱이 AI 에 보낸다 | 누를 때만 |"):
            self.assertEqual(proximity_without_negation(sample), [], sample)
        for sample in ("| 직접 호출은 별도 확인 072 가 다룬다 | 켜진 채 나간다 |", "| 직접 호출 | 별도 확인 072 | 이번 병합부터 나간다 |"):
            self.assertNotEqual(direct_call_on_clauses(sample), [], sample)
        for sample in ("| 직접 호출은 별도 확인 072 가 다룬다 | 꺼진 채다 |", "| 직접 호출 | 별도 확인 072 | 켜기 전에는 없다 |"):
            self.assertEqual(direct_call_on_clauses(sample), [], sample)
        for sample in ("저장한 뒤에도 언제든 되돌릴 수 있다.", "저장해도 계속 되돌릴 수 있어요.", "한도가 끝나면 다른 AI 로 자동 전환한다.", "지금 이미 켜져 있다.", "초안이 만들어지면 앱이 요청서도 함께 만들어 둔다."):
            self.assertTrue(any(re.search(pattern, sample) for pattern, _ in ANTONYMS), sample)
        for sample in ("한도 소진 시 자동 전환하는 구조(AI Router)를 두지 않는다", "스위치는 꺼진 채다", "저장하기 전까지는 확실히 된다"):
            self.assertFalse(any(re.search(pattern, sample) for pattern, _ in ANTONYMS), sample)
        for sample in ("외부 검색어 트렌드 요약(상승·보합·하락)도 시기 신호 줄에 더한다.", "고른 단락을 AI 에게 보내는 기능을 곧 켠다."):
            self.assertIsNotNone(NOT_APPROVED_TERMS.search(sample), sample)
            self.assertNotIn("어느 승인에도 없", sample)

    def test_the_light_docs_still_have_their_road_lines(self):
        """다른 문서 넷의 길 줄 검사가 빈 손으로 지나가지 않게 — 줄이 사라지면(말이 바뀌어 길 줄로 안 잡히면) 알린다."""
        for rel, least in (("README.md", 3), ("docs/PLATFORM_POLICY.md", 1), ("docs/SECURITY.md", 1), ("docs/UI_POST_FLOW.md", 1)):
            with self.subTest(doc=rel):
                self.assertGreaterEqual(len(road_lines(rel)), least, f"{rel} 에서 'AI 글쓰기 길' 말이 든 줄이 {least}개보다 적다 — 이 시험의 길 줄 찾기(ROAD)와 문서의 말을 함께 맞춘다")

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
        for needle in ("별도 확인 072(이슈 #323)", "연결 시험까지만 열렸고(D-1179)", "앱이 글 보완을 AI 에게 바로 부탁하는 일은 기본 빌드에서 하지 않는다"):
            self.assertIn(needle, request, needle)


class PinnedSentencesTest(unittest.TestCase):
    """승인 경계 문장과 사용자에게 약속하는 문장 — 글자 그대로 못 박는다(바꾸려면 운영자 승인 근거와 함께 이 시험의 값도 고친다)."""

    def test_the_approval_boundary_segments_are_unchanged(self):
        for (number, mark), expected in EQUAL_SEGMENTS.items():
            with self.subTest(row=number, mark=mark):
                self.assertEqual(segment(number, mark), expected, f"docs/DECISIONS.md:{row_line(number)} {number} {mark} 는 승인 범위의 경계를 정한 문장이라 글자 그대로 둔다 — 바꾸려면 운영자 승인 근거와 함께 이 시험의 값도 고친다")

    def test_key_phrases_of_the_row_segments_are_unchanged(self):
        for number, mark, phrase in PHRASE_PINS:
            with self.subTest(row=number, mark=mark, phrase=phrase[:30]):
                self.assertIn(phrase, segment(number, mark), f"docs/DECISIONS.md:{row_line(number)} {number} {mark} 의 핵심 구절이 바뀌었다: {phrase[:60]}")

    def test_request_doc_section_one_is_unchanged_line_by_line(self):
        body = section(read("docs/AI_REQUEST.md"), "## 1. 흐름 한눈에")
        actual = [line for line in body.splitlines()[1:] if line.strip()]
        self.assertEqual(len(actual), len(REQUEST_SECTION_ONE), f"docs/AI_REQUEST.md 1절의 줄 수가 달라졌다({len(actual)}줄) — 사용자에게 약속하는 흐름이라 줄을 더하거나 빼려면 이 시험의 목록도 함께 고친다")
        for index, (line, expected) in enumerate(zip(actual, REQUEST_SECTION_ONE), 1):
            with self.subTest(line=index):
                self.assertEqual(line, expected, f"docs/AI_REQUEST.md:{line_of('docs/AI_REQUEST.md', expected[:20]) or line_of('docs/AI_REQUEST.md', line[:20])} 1절 {index}번째 줄이 바뀌었다 — 사용자에게 약속하는 흐름이라 글자 그대로 둔다")

    def test_request_doc_pinned_lines_for_terms_undo_and_save_confirm(self):
        lines = lines_of("docs/AI_REQUEST.md")
        self.assertEqual(sum(1 for line in lines if line == REQUEST_TERMS_LINE), 1, "AI_REQUEST.md 10절의 약관 안내 줄이 바뀌었다 — 무료 AI 서비스의 약관 사실을 말하는 줄이라 글자 그대로 둔다")
        self.assertEqual(sum(1 for line in lines if line.startswith(REQUEST_UNDO_START)), 1, "AI_REQUEST.md 8절의 되돌리기 줄 머리가 바뀌었다 — '화면이 열려 있고 저장하기 전까지만 확실하다' 는 약속이다")
        self.assertEqual(sum(1 for line in lines if REQUEST_SAVE_CONFIRM in line), 1, "AI_REQUEST.md 9절의 저장 확인창 문장이 바뀌었다 — '저장하면 되돌릴 수 없어요' 안내다")

    def test_quality_doc_pinned_phrases(self):
        text = read("docs/AI_QUALITY.md")
        for phrase in (
            "(**Pages 글 검사에만** 쓰이고 네이버 글 경로에는 없다)",
            "**나아지지 않으면 멈추고 운영자에게 알린다.**",
            "Pages 글은 `service/gate.py` 의 `LENGTH_MIN`(이유 `LEN_BODY`)이고 Blogger 글에는 분량 검사가 없다(`service/blogger_flow.py` 의 `html_problems` 는 제목·원고 표기·폴더 경로만 본다)",
            "`content/suggest_score.py` 의 `SEASON_MATCH`·`SEASON_OFF`",
            "클라우드 쪽 네이버 프로필 `naver_life_tips_ko` 에는 더 많은 패턴(`leak_patterns`, 2026-12-03 에 확인한 개수 16 — 프로필마다 다르다)",
            "클라우드 쪽 `naver_life_tips_ko` 프로필에는 제목 금칙 표(`title_banned_patterns`, 2026-12-03 에 확인한 개수 14 — 프로필마다 다르다)",
        ):
            with self.subTest(phrase=phrase[:40]):
                self.assertIn(phrase, text, f"docs/AI_QUALITY.md 의 핵심 구절이 바뀌었다: {phrase[:70]}")

    def test_architecture_pinned_sentences(self):
        assist = section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)
        for name, sentence in (("확인 072 한계 문장", ARCH_072_LIMIT), ("재료·게시 전 글 문장 문장", ARCH_SANITISE), ("정정한 출력 문장", ARCH_CORRECTION)):
            with self.subTest(sentence=name):
                self.assertIn(sentence, assist, f"docs/ARCHITECTURE.md §7 의 {name} 이 바뀌었다 — 승인 범위를 말하는 문장이라 글자 그대로 둔다")

    def test_readme_first_paragraph_stable_parts(self):
        paragraph = first_paragraph(read("README.md"))
        for phrase in ("**AI 없이도 모든 핵심 기능이 동작합니다**", "무료 AI 는 선택 보조이고 기본은 꺼짐", "요청서를 복사해 쓰는 AI 에 붙여 넣는 방식"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, paragraph, f"README.md 첫 문단에 '{phrase}' 가 있어야 한다(상태 문장은 갈래가 병합될 때 고친다)")
        for clause in clauses(paragraph):
            if "직접 호출" in clause:
                self.assertIn("072", clause, "README 첫 문단은 직접 호출을 별도 확인 072 로만 말한다")


class StaleStatusSentencesTest(unittest.TestCase):
    """구현 갈래가 병합돼 짝 파일이 생기면 그 갈래의 '구현 전·계획이다·새로 만든다' 문장이 사실대로 고쳐져야 한다 — 낡은 문장을 문서에서 찾아 파일:줄 로 알린다."""

    def test_each_stale_sentence_is_still_there_while_its_lanes_are_not_built(self):
        for lanes, rel, sentence, why in STALE_SENTENCES:
            if any(built(lane) for lane in lanes):
                continue
            with self.subTest(file=rel, sentence=sentence[:30]):
                if sentence not in read(rel):
                    self.fail(f"{rel}: {why} 의 문장 '{sentence}' 이 없다 — 갈래 {list(lanes)} 는 아직 안 만들어졌으니 문장이 있어야 한다(문서가 먼저 고쳐졌거나 이 시험의 STALE_SENTENCES 가 낡았다)")

    def test_no_stale_sentence_survives_once_a_lane_is_built(self):
        for lanes, rel, sentence, why in STALE_SENTENCES:
            done = [lane for lane in lanes if built(lane)]
            if not done:
                continue
            with self.subTest(file=rel, sentence=sentence[:30]):
                if sentence in read(rel):
                    self.fail(f"{rel}:{line_of(rel, sentence)}: {why} 의 낡은 문장 '{sentence}' — {', '.join(done)} 가 만들어졌다({', '.join(LANE_EVIDENCE[lane] for lane in done)}) — 구현된 사실로 고친다")

    def test_confirmed_rows_keep_their_old_decision_sentence_and_the_status_cell_covers_it(self):
        """확정 행의 결정 칸은 글자를 고치지 않는다(표 머리 규칙 '바꾸려면 새 행으로 덮는다(지우지 않는다)') — D-1102 ⑥·D-1108 ⑤ 에는 AI-1b 가 만들어지기 전 판의 문장이 그대로 남아 있다.
        그 문장은 글자 그대로 한 번 있어야 하고(고치지 않았다), 갈래가 만들어졌으면 같은 행의 상태 칸이 새 결정(D-1118)이 대체한다고 밝혀야 한다. 갈래가 아직이면 덮는 말은 아직 없어야 한다."""
        self.assertIn("바꾸려면 새 행으로 덮는다(지우지 않는다)", read("docs/DECISIONS.md"))
        for lanes, number, mark, sentence, covering in COVERED_DECISION_SENTENCES:
            done = [lane for lane in lanes if built(lane)]
            place = f"docs/DECISIONS.md:{row_line(number)} {number} {mark}"
            with self.subTest(row=number, mark=mark):
                self.assertEqual(segment(number, mark).count(sentence), 1, f"{place}: 확정 행의 결정 칸 문장 '{sentence}' 이 글자 그대로 한 번 있어야 한다 — 고치지 말고 상태 칸과 새 행(D-1118)이 덮는다")
                status = status_of(row(number))
                if done:
                    self.assertIn(covering, status, f"{place}: {', '.join(done)} 가 만들어졌는데({', '.join(LANE_EVIDENCE[lane] for lane in done)}) 상태 칸에 '{covering}' 이 없다 — 낡은 문장 '{sentence}' 을 같은 행의 상태 칸이 덮어야 한다")
                else:
                    self.assertNotIn(covering, status, f"{place}: 갈래 {list(lanes)} 가 아직인데 상태 칸이 벌써 '{covering}' 이라고 말한다")

    def test_a_covered_old_sentence_stays_only_in_its_confirmed_row_and_in_the_row_that_covers_it(self):
        """WIP 12 · 독립 검증 Q 의 지적(F5·변이 D07) — 옛 문장을 `STALE_SENTENCES`(문서 **전체**에서 찾는다)에서 `COVERED_DECISION_SENTENCES`(확정 행 한 칸만 본다)로 옮기면(결정 D-1130 ⑥) 지킴 범위가 줄어든다:
        표 머리 규칙 옆 같은 다른 자리에 옛 문장이 되살아나도 아무 시험도 못 잡았다. 범위를 되살린다 — 옛 문장이 든 줄은 **확정 행**과 그것을 덮는 새 결정의 행(덮는 말이 가리키는 `D-…`)뿐이어야 한다(덮는 행은 무엇을 덮는지 보이려고 옛 문장을 따옴표로 되풀이한다)."""
        lines = read("docs/DECISIONS.md").splitlines()
        for lanes, number, mark, sentence, covering in COVERED_DECISION_SENTENCES:
            allowed = {number, re.search(r"D-\d+", covering).group(0)}
            with self.subTest(row=number, mark=mark):
                rows = {(re.match(r"\| (D-\d+) \|", line) or [None, None])[1] for line in lines if sentence in line}
                self.assertTrue(rows, f"{number} {mark}: 옛 문장 '{sentence}' 이 문서 어디에도 없다 — 확정 행의 결정 칸은 글자를 고치지 않는다")
                self.assertTrue(rows <= allowed, f"docs/DECISIONS.md: {number} {mark} 의 옛 문장 '{sentence}' 이 확정 행·덮는 행({sorted(allowed)}) 밖의 {sorted(item or '표 밖의 줄' for item in rows - allowed)} 에도 있다 — 되살아난 낡은 말이다")

    def test_the_fifth_use_status_clause_exists_in_the_architecture_bullet(self):
        assist = section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)
        bullet = next((line for line in assist.splitlines() if line.startswith("- **다섯째 용도(글 품질 보완) — ")), "")
        self.assertIn("상태: ", bullet, "docs/ARCHITECTURE.md §7 다섯째 용도 줄에 '상태: …' 가 있어야 한다")
        self.assertIn("구현 갈래 AI-1", bullet)

    def test_every_stale_sentence_names_a_lane_the_model_knows(self):
        for lanes, rel, sentence, _ in STALE_SENTENCES:
            with self.subTest(file=rel, sentence=sentence[:30]):
                self.assertTrue(set(lanes) <= set(LANE_EVIDENCE), f"{lanes} 중 갈래 모델(LANE_EVIDENCE)에 없는 이름이 있다")
                self.assertTrue(re.search(STALE_ENDS, sentence) or "구현 전" in sentence or "계획" in sentence, "낡을 문장은 '구현 전·계획이다·새로 만든다' 중 하나를 말해야 한다")


class QualityDocTest(unittest.TestCase):
    """AI_QUALITY.md — 지표 15개와 'AI 도움' 구분."""

    NAMES = (
        "분량", "구조", "도입부", "되풀이", "글 모양 깨짐", "AI 흘림", "지어내지 않기", "건강·금융·법률 단정", "비슷함·중복", "제목", "말투 일관성", "시기 맞음", "사용자 사실 반영",
        "비밀·개인 정보", "AI 활용 표시",
    )
    HELP = {1: "조건부", 2: "예", 3: "예", 4: "아니오", 5: "아니오", 6: "해당 없음", 7: "아니오", 8: "아니오", 9: "조건부", 10: "예", 11: "아니오", 12: "조건부", 13: "예", 14: "절대 아니오", 15: "해당 없음"}
    ROW = re.compile(r"^\| (\d+) \| ([^|]+?) \| ([^|]*?) \| ([^|]*?) \| ([^|]*?) \| ([^|]*?) \|$")

    def table(self):
        return quality_table()

    def test_the_table_has_the_fifteen_indicators_in_order_with_the_agreed_names(self):
        found = self.table()
        self.assertEqual(sorted(found), list(range(1, 16)))
        self.assertEqual([found[number][0] for number in range(1, 16)], list(self.NAMES))
        self.assertIn("15", row("D-1106"))

    def test_the_limit_parentheses_of_the_sheet_rows_name_what_the_sheet_does_and_the_names_are_defined_in_the_code(self):
        """WIP8(Q N-4·DM16)·WIP9 — 점검표가 한 일을 적은 한계 괄호가 사실이다: 9번 줄(비슷함·중복)은 문단 상한을 넘는 글을 견주지 않고(내 글 `REASON_TOO_LONG`·다른 글 `NOTE_OTHERS_SKIPPED`) 다른 글은 `MAX_OTHER_POSTS` 편까지만(`NOTE_OTHERS_TRIMMED`)
        견주며 제목은 정규화한 앞 `MAX_TITLE_COMPARED_CHARS` 자만 견주고, 두 한도를 둔 이유(되풀이 입력에서 세제곱에 가까운 시간)와 정직한 한계 둘을 적는다 — 이 문서는 기준 숫자를 적지 않는다(이름만, '(점검표는' 에서 'D-1117' 사이에 숫자가 없다).
        3번 줄(도입부)·10번 줄(제목)의 괄호도 같은 모양으로 못박는다. 이름은 점검표 소스에 정의돼 있어야 한다.
        WIP10 — 9번 줄에 둘째 괄호가 붙었다: 글을 NFKC·소문자로 풀어서 센 길이가 `MAX_EXPANDED_CHARS` 를 넘는 글도 같은 길로 견주지 않고(내 글 `REASON_TOO_LONG`·다른 글 `NOTE_OTHERS_SKIPPED`) 점검표 밖에서 같은
        `similarity.compare` 를 직접 부르는 곳은 이 한도를 지나지 않는다. 앞의 단언은 그대로 두고(첫 괄호는 한 글자도 안 달라졌다) 둘째 괄호를 더하며, 숫자를 적지 않는 규칙은 괄호마다 지킨다(첫 괄호만 보던 것을 모든 괄호로 넓혔다)."""
        found = self.table()
        similar_cell = found[9][2]
        self.assertIn("(점검표는 문단이 `MAX_PARAGRAPHS_COMPARED` 개를 넘는 글을 견주지 않는다 — 내 글이면 이유 `REASON_TOO_LONG`, 다른 글이면 그 글만 건너뛰고 알림 `NOTE_OTHERS_SKIPPED` — "
                      "다른 글은 `MAX_OTHER_POSTS` 편까지만 견주고 넘으면 알림 `NOTE_OTHERS_TRIMMED`, 제목은 정규화한 앞 `MAX_TITLE_COMPARED_CHARS` 자만 견준다(정규화한 길이가 그 이하인 제목은 그대로 견준다) — "
                      "시간이 입력 모양에 따라 달라 되풀이 입력에서 세제곱에 가까워서 두 한도를 두었고, 빈 줄로 가른 항목이 많은 긴 안내글은 문단 한도를 넘어 견주지 못할 수 있으며 "
                      "앞부분이 같은 긴 제목 둘은 같게 보일 수 있다, D-1117 ⑨·⑮)", similar_cell)
        self.assertIsNone(re.search(r"\d", similar_cell.split("(점검표는")[1].split("D-1117")[0]), "이 문서는 기준 숫자를 적지 않는다")
        self.assertIn("(점검표는 글을 NFKC·소문자로 풀어서 센 길이가 `MAX_EXPANDED_CHARS` 를 넘는 글도 같은 길로 견주지 않는다 — 내 글이면 이유 `REASON_TOO_LONG`, 다른 글이면 제목·본문·도입부·태그 어느 쪽이든 넘으면 그 글만 건너뛰고 알림 `NOTE_OTHERS_SKIPPED` — "
                      "합자처럼 풀면 길어지는 글이 시간을 먹지 않게 하는 한도이고, 점검표 밖에서 같은 `similarity.compare` 를 직접 부르는 곳은 이 한도를 지나지 않는다, D-1117 ⑨·⑮)", similar_cell)
        pieces = similar_cell.split("(점검표는")[1:]
        self.assertEqual(len(pieces), 2, "9번 줄의 한계 괄호는 둘이다(문단·제목 한도 / 풀어서 센 한도)")
        for piece in pieces:
            self.assertIsNone(re.search(r"\d", piece.split("D-1117")[0]), "이 문서는 괄호마다 기준 숫자를 적지 않는다")
        source = (SRC / "content" / "quality.py").read_text(encoding="utf-8")
        for name in ("MAX_PARAGRAPHS_COMPARED", "MAX_TITLE_COMPARED_CHARS", "MAX_OTHER_POSTS", "REASON_TOO_LONG", "NOTE_OTHERS_SKIPPED", "NOTE_OTHERS_TRIMMED", "MAX_EXPANDED_CHARS"):
            with self.subTest(name=name):
                self.assertIsNotNone(re.search(rf"^{name} = ", source, re.M), f"content/quality.py 에 {name} 의 정의가 없다 — 문서의 이름을 함께 고친다")
        self.assertIn("(점검표는 첫 문단의 길이·핵심 키워드·상투구만 잼 — 독자 상황을 재는 점검과 그 알림은 없다, D-1117 ⑨)", found[3][2])
        self.assertIn("(점검표는 제목 길이와 금칙 표(`TITLE_BAN_RULES`)·프로필 금지 표현만 잼 — 제목과 본문의 일치는 알림 `NOTE_PROMISE_UNCHECKED` 로만 알린다, D-1117 ⑨)", found[10][2])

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
        rel = "docs/AI_QUALITY.md"
        line = status_line(read(rel))
        place = f"{rel}:{line_of(rel, line)}"
        self.assertIsNotNone(re.match(r"^상태: (설계 확정|구현됨)", line), f"{place}: 상태 줄은 '상태: 설계 확정' 이나 '상태: 구현됨' 으로 시작한다: {line}")
        if not built("AI-1a"):
            self.assertIn("구현 전", line, f"{place}: 점검표 계산 모듈({LANE_PAIR_FILES['AI-1a']})이 없는 동안 상태 줄은 '구현 전' 이라고 말한다: {line}")
        # 모듈이 생긴 뒤에는 상태 줄의 글이 자유다 — 낡은 원문은 STALE_SENTENCES 가 잡고, 관문 강화(AI-4)에 대한 말은 Ai4GateFactsTest 가 소스와 맞춰 본다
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
        rel = "docs/AI_REQUEST.md"
        line = status_line(read(rel))
        place = f"{rel}:{line_of(rel, line)}"
        self.assertIsNotNone(re.match(r"^상태: (설계 확정|구현됨)", line), f"{place}: 상태 줄은 '상태: 설계 확정' 이나 '상태: 구현됨' 으로 시작한다: {line}")
        unbuilt = [lane for lane in ("AI-1b", "AI-1c") if not built(lane)]
        if unbuilt:
            self.assertIn("구현 전", line, f"{place}: 아직 안 만들어진 갈래 {unbuilt} 가 있는 동안 상태 줄은 '구현 전' 이라고 말한다: {line}")
        else:
            self.assertNotIn("구현 전", line, f"{place}: 요청서 모듈({LANE_PAIR_FILES['AI-1b']})과 화면 글자가 모두 생겼다(AI-1b·AI-1c 병합) — 상태 줄의 '구현 전' 을 구현된 사실로 고친다: {line}")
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
        for needle in ("⑤ **글 품질 보완(선택, 복사 방식)**", "운영자 확인 071(2026-12-03)", "D-1100–D-1109", "AI_QUALITY.md", "AI_REQUEST.md", "인터넷으로 아무것도 보내지 않는다", "다섯째 용도(글 품질 보완) — 상태: "):
            self.assertIn(needle, assist, needle)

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
        if exists:                                                  # 없다는 말만 빠지는 것으로는 모자라다 — 있다고 말해야 한다
            self.assertIn("지금 저장소에 `assist/` 폴더가 있다", assist, "assist/ 폴더가 있는데 §7 이 '폴더가 있다' 고 말하지 않는다 — 사실대로 고친다")
            self.assertIn("지금 폴더가 있다", folder_row, "assist/ 폴더가 있는데 폴더 표가 '폴더가 있다' 고 말하지 않는다 — 사실대로 고친다")

    def test_the_assist_modules_and_the_interface_the_architecture_names_exist(self):
        """§7 이 이름으로 말하는 것 — `assist/` 의 요청서·답 읽기 모듈, 인터페이스 `AssistProvider.ask(request, cancel)`, 기본 구현 `NullAssistant`, 시험용 가짜 구현 `FakeAssistant` 가 소스에 있다(옛 문장의 `is_configured()`·`summarize(text, task)` 는 없다)."""
        assist = section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)
        for name in ("request.py", "reply.py"):
            with self.subTest(module=name):
                self.assertTrue((SRC / "assist" / name).is_file(), f"docs/ARCHITECTURE.md §7 이 assist/{name} 이 있다고 말하는데 소스에 없다 — 문서를 사실대로 고친다")
        tree = ast.parse((SRC / "assist" / "provider.py").read_text(encoding="utf-8"))
        classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
        for name in ("AssistProvider", "NullAssistant", "FakeAssistant"):
            with self.subTest(cls=name):
                self.assertIn(name, classes, f"docs/ARCHITECTURE.md §7 이 말하는 {name} 이 assist/provider.py 에 없다 — 문서를 사실대로 고친다")
                self.assertTrue(word_in(name, assist), f"docs/ARCHITECTURE.md §7 이 {name} 을 더는 적지 않는다 — 이 시험에서 뺀다")
        ask = next((node for node in classes["AssistProvider"].body if isinstance(node, ast.FunctionDef) and node.name == "ask"), None)
        self.assertIsNotNone(ask, "assist/provider.py 의 AssistProvider 에 ask 가 없다")
        self.assertEqual([arg.arg for arg in ask.args.args], ["self", "request", "cancel"], "AssistProvider.ask 의 인자가 달라졌다 — docs/ARCHITECTURE.md §7 의 인터페이스 문장을 함께 고친다")
        self.assertIn("`AssistProvider.ask(request, cancel)`", assist)
        for old in ("is_configured()", "summarize(text, task)"):
            self.assertNotIn(old, assist, f"docs/ARCHITECTURE.md §7 에 소스에 없는 옛 인터페이스 이름 {old} 이 있다")

    def test_the_overview_line_mentions_the_fifth_use(self):
        text = read("docs/ARCHITECTURE.md")
        self.assertIn("다섯째로 글 품질 보완이 더해졌다 — D-1100", text)


class PolicySentencesTest(unittest.TestCase):
    """방향만 고친 네 곳과 README."""

    def test_platform_policy_says_how_ai_use_is_marked_and_that_it_is_a_plan(self):
        text = read("docs/PLATFORM_POLICY.md")
        for needle in ("AI 활용 고지를 붙인다(프로필의 고지문)", "`이대로 사용` 으로 글에 넣은 경우에는 `AI 반영함` 표시가 붙고", "고지문을 끌 수 없다", "D-1103", "표시 기록은 ", "기본값은 지금 그대로 켜짐이다"):
            self.assertIn(needle, text, needle)
        self.assertIsNotNone(re.search(r"D-1103 — (구현 전이라 )?표시 기록은 (계획이다|구현됐다|[^.)]{1,20}다)", text), "PLATFORM_POLICY 의 D-1103 문장이 '표시 기록은 …' 으로 상태를 말해야 한다(낡은 문장은 STALE_SENTENCES 가 본다)")

    def test_security_backup_sentence_names_the_reference_library_and_the_request_materials(self):
        text = read("docs/SECURITY.md")
        self.assertIn("이 보관함에서는 글을 AI 나 네트워크로 넘기는 길이 없다", text)
        self.assertIn("요청서 재료에도 이 보관함의 글은 넣지 않기로 했다 — D-1102", text)

    def test_the_post_flow_doc_keeps_the_ai_free_line_and_describes_the_click_only_road(self):
        text = read("docs/UI_POST_FLOW.md")
        for needle in ("AI 없이 동작", "`보완하기` 를 누를 때에만 진행하고", "앱은 인터넷으로 아무것도 보내지 않는다(복사 방식)"):
            self.assertIn(needle, text, needle)
        self.assertIsNotNone(re.search(r"'AI 글쓰기 길'\(D-1100–D-1109, (구현 전|구현됨)\)", text), "UI_POST_FLOW 의 'AI 글쓰기 길'(D-1100–D-1109, 구현 전|구현됨) 문장이 있어야 한다")

    def test_readme_mentions_the_design_and_lists_both_new_docs(self):
        text = read("README.md")
        paragraph = first_paragraph(text)
        self.assertIn("글 품질 보완은 요청서를 복사해 쓰는 AI 에 붙여 넣는 방식으로", paragraph, "README 첫 문단(제목 다음 첫 글 덩어리)에 이 문장이 있어야 한다")
        self.assertIn("구현", paragraph, "README 첫 문단이 글 품질 보완의 구현 상태를 말해야 한다(낡은 문장은 STALE_SENTENCES 가 본다)")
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
        ("service/gate.py", "local_path_problem", "AI_REQUEST"), ("service/blogger_flow.py", "html_problems", "AI_QUALITY"), ("check/profile_options.py", "subheading_count", "AI_QUALITY"),
        ("check/garbage.py", "dup_word", "AI_QUALITY"), ("check/garbage.py", "dup_sentence", "AI_QUALITY"), ("check/garbage.py", "invisible", "AI_REQUEST"),
        ("check/claims.py", "VIOLATIONS", "AI_QUALITY"), ("check/claims.py", "REVIEWS", "AI_QUALITY"), ("check/claims.py", "find_claims", "AI_QUALITY"), ("check/claims.py", "experience_given", "AI_QUALITY"),
        ("content/body_bank.py", "SENSITIVE_WORDS", "AI_QUALITY"), ("topics/safety.py", "STAGE_STOP", "AI_REQUEST"), ("ui/core/drafts.py", "review_health", "AI_QUALITY"),
        ("check/similarity.py", "check_pair", "AI_QUALITY"), ("content/style_stats.py", "DIFF_SENTENCE_LENGTH", "AI_QUALITY"), ("content/style_stats.py", "DIFF_HEADINGS", "AI_QUALITY"),
        ("content/style_stats.py", "DIFF_PER_PARAGRAPH", "AI_QUALITY"), ("content/style_stats.py", "DIFF_QUESTION", "AI_QUALITY"),
        ("content/suggest_score.py", "SEASON_MATCH", "AI_QUALITY"), ("content/suggest_score.py", "SEASON_OFF", "AI_QUALITY"), ("topics/schedule.py", "season_state", "AI_QUALITY"),
        ("security/scan.py", "scan_secrets", "AI_REQUEST"), ("security/shape.py", "looks_secret", "AI_REQUEST"), ("security/shape.py", "named_secret_spans", "AI_REQUEST"),
        ("content/photo_manifest.py", "personal_number_problem", "AI_REQUEST"), ("render/naver.py", "build_package", "AI_QUALITY"), ("render/naver.py", "ai_assisted", "AI_QUALITY"),
        ("ui/core/draft_rules.py", "UNCHANGED_BELOW", "DECISIONS"),
        ("service/reply_gate.py", "check_ai_reply", "AI_QUALITY"), ("service/reply_gate.py", "check_ai_reply", "AI_REQUEST"), ("content/quality_rules.py", "structure_problems", "AI_QUALITY"),
        ("content/quality_rules.py", "AI_LEAK_RULES", "AI_QUALITY"), ("content/quality_rules.py", "TITLE_BAN_RULES", "AI_QUALITY"), ("content/quality_rules.py", "reply_limit", "AI_REQUEST"),
        ("assist/request.py", "build_request", "AI_REQUEST"), ("assist/request.py", "contact_spans", "AI_REQUEST"),
    )

    def test_every_cited_name_exists_in_the_cited_file_and_in_the_citing_doc(self):
        docs = {"AI_QUALITY": read("docs/AI_QUALITY.md"), "AI_REQUEST": read("docs/AI_REQUEST.md"), "DECISIONS": read("docs/DECISIONS.md")}
        for rel, name, doc in self.NAMES:
            with self.subTest(file=rel, name=name):
                source = (SRC / rel).read_text(encoding="utf-8")
                self.assertTrue(word_in(name, source), f"{rel} 에 {name} 이 없다 — 문서의 인용을 함께 고친다")
                if doc == "DECISIONS":
                    self.assertIn(rel, row("D-1104"))
                else:
                    self.assertTrue(word_in(name, docs[doc]), f"{doc}.md 가 {name} 을 더는 적지 않는다 — 이 목록에서 뺀다")

    def test_every_cited_source_path_exists_or_is_a_planned_file(self):
        """문서가 백틱으로 적은 소스 경로(`x/y.py`)가 있는 파일이어야 한다 — 아직 없는 것은 구현 갈래가 만들 파일(PLANNED_FILES)뿐이다."""
        texts = (("docs/AI_QUALITY.md", read("docs/AI_QUALITY.md")), ("docs/AI_REQUEST.md", read("docs/AI_REQUEST.md")), ("docs/DECISIONS.md D-1100–D-1109", new_rows_text()),
                 ("docs/DECISIONS.md D-1118", assist_decision_text()), ("docs/ARCHITECTURE.md §7 와 assist/ 줄", architecture_assist_text()))
        for name, text in texts:
            for path in sorted(set(re.findall(r"`([a-z0-9_]+(?:/[a-z0-9_]+)+\.py)`", text))):
                with self.subTest(place=name, path=path):
                    exists = (SRC / path).is_file() or (ROOT / path).is_file()
                    self.assertTrue(exists or path in PLANNED_FILES, f"{name}: 인용한 경로 {path} 가 소스 나무에 없다 — 경로를 바로잡거나 구현 갈래가 만들 파일이면 PLANNED_FILES 에 이유와 함께 더한다")

    def test_planned_files_are_not_built_yet(self):
        """PLANNED_FILES 는 '아직 없어도 되는 파일' 의 허용 목록이다 — 만들어진 파일이 목록에 남아 있으면 허용이 거짓 안전망이 된다(파일이 없어져도 소리가 안 난다). 만들어졌으면 목록에서 뺀다."""
        for path in PLANNED_FILES:
            with self.subTest(path=path):
                self.assertFalse((SRC / path).is_file(), f"{path} 가 생겼다 — 만들어진 파일은 PLANNED_FILES 에서 뺀다(그래야 파일이 없어지면 이 시험이 알린다)")

    def test_every_backticked_code_name_exists_in_the_source_or_is_on_the_allowlist(self):
        """문서가 백틱으로 적은 영문 이름(상수·함수·칸 이름)이 소스 어딘가에 있어야 한다(오타 방지) — 앱 소스에 없는 것은 이유가 있는 것(ALLOWED_MISSING_NAMES)뿐이다."""
        tokens = source_tokens()
        texts = (("docs/AI_QUALITY.md", read("docs/AI_QUALITY.md")), ("docs/AI_REQUEST.md", read("docs/AI_REQUEST.md")), ("docs/DECISIONS.md D-1100–D-1109", new_rows_text()),
                 ("docs/DECISIONS.md D-1118", assist_decision_text()), ("docs/ARCHITECTURE.md §7 와 assist/ 줄", architecture_assist_text()))
        for name, text in texts:
            for token in sorted(set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)(?:\(\))?`", text))):
                with self.subTest(place=name, name=token):
                    self.assertTrue(token in tokens or token in ALLOWED_MISSING_NAMES, f"{name}: 인용한 이름 {token} 이 앱·vendor 소스 어디에도 없다 — 오타를 바로잡거나 이유와 함께 ALLOWED_MISSING_NAMES 에 더한다")

    def test_the_blogger_send_check_has_no_length_rule_so_the_doc_sentence_holds(self):
        """AI_QUALITY 1번 줄은 'Blogger 글에는 분량 검사가 없다' 고 말한다 — Blogger 보내기 직전 검사 소스가 분량 규칙(`LENGTH_MIN`·`run_gates`·`LEN_BODY`)을 쓰면 그 문장이 거짓이 된다."""
        source = (SRC / "service" / "blogger_flow.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        used = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                used.add(node.id)
            elif isinstance(node, ast.Attribute):
                used.add(node.attr)
            elif isinstance(node, ast.ImportFrom):
                used.update(alias.name for alias in node.names)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and "LEN_BODY" in node.value:
                used.add("LEN_BODY")
        for name in ("LENGTH_MIN", "run_gates", "LEN_BODY"):
            self.assertNotIn(name, used, f"service/blogger_flow.py 가 {name} 을 쓴다 — Blogger 글에도 분량 검사가 생겼다. docs/AI_QUALITY.md:{line_of('docs/AI_QUALITY.md', 'Blogger 글에는 분량 검사가 없다')} 의 문장을 사실대로 고친다")

    def test_the_two_existing_guard_tests_that_decision_d1108_talks_about_still_exist(self):
        draft_engine = (ROOT / "tests" / "test_service_draft_engine.py").read_text(encoding="utf-8")
        posts_core = (ROOT / "tests" / "test_ui_posts_core.py").read_text(encoding="utf-8")
        self.assertIn("def test_no_ai_client_or_prompt_assembly_exists_in_the_code_so_nothing_can_pass_forbidden_material_to_an_ai", draft_engine)
        self.assertIn("def test_no_screen_file_mentions_an_ai_provider", posts_core)
        text = row("D-1108")
        for needle in ("tests/test_service_draft_engine.py", "tests/test_ui_posts_core.py", "assist/request.py", "AI SDK", "지우거나 이름을 비켜 가지 않는다", "이 묶음(AI-0)은 문서만 바꾸므로"):
            self.assertIn(needle, text, needle)

    def test_the_leak_pattern_finder_sees_uses_and_not_docstrings(self):
        """AI 흘림 표 검사가 소리 없이 죽지 않게 — 가져오기·이름·`모듈.이름` 은 걸리고 독스트링·주석·다른 이름은 지나가는지 본다(옛 검사는 정규식 끝에 U+0008 이 들어 있어 아무것도 못 잡았다)."""
        hits = (
            "from chanceblog_desktop.service.gate import LEAK_PATTERNS\n",
            "from .gate import LEAK_PATTERNS as table\n",
            "from . import gate\nvalue = gate.LEAK_PATTERNS\n",
            "import re\nvalue = LEAK_PATTERNS\n",
            "value = getattr(gate, 'LEAK_PATTERNS')\n",
            "from .gate import *\n",
        )
        misses = (
            '"""service/gate.LEAK_PATTERNS 는 Pages 경로뿐이다."""\nvalue = 1\n',
            "def f():\n    '''LEAK_PATTERNS 를 설명하는 독스트링'''\n    return 1\n",
            "# LEAK_PATTERNS 주석\nvalue = 1\n",
            "_LEAK_PATTERNS = ()\nAI_LEAK_PATTERNS = ()\n__all__ = ('AI_LEAK_PATTERNS',)\n",
            "value = 'LEAK_PATTERNS 가 글자로만 든 문장'\n",
            "from .other import *\n",
        )
        for source in hits:
            with self.subTest(hit=source.splitlines()[0]):
                self.assertTrue(uses_leak_patterns(source), source)
        for source in misses:
            with self.subTest(miss=source.splitlines()[0]):
                self.assertFalse(uses_leak_patterns(source), source)

    def test_the_gate_leak_patterns_claim_is_true_pages_only_and_not_the_naver_path(self):
        """D-1107 ⑤·AI_QUALITY 6번 줄의 'Pages 글 검사에만 쓰이고 네이버 글 경로에는 없다' — 소스를 문법 나무로 읽어 `LEAK_PATTERNS` 를 가져오거나 쓰는 파일이 gate.py 밖에 없는지 본다."""
        gate_users = []
        for path in sorted(SRC.rglob("*.py")):
            relative = path.relative_to(SRC).as_posix()
            if relative == "service/gate.py":
                continue
            text = path.read_text(encoding="utf-8")
            if "LEAK_PATTERNS" in text and uses_leak_patterns(text):
                gate_users.append(relative)
        naver = (SRC / "render" / "naver.py").read_text(encoding="utf-8")
        self.assertFalse(uses_leak_patterns(naver), "네이버 경로에도 AI 흘림 검사가 생겼다 — D-1107 ⑤ 와 AI_QUALITY 의 6번 줄·4절 문장을 사실대로 고친다")
        self.assertEqual(gate_users, [], f"LEAK_PATTERNS 를 쓰는 곳이 늘었다: {gate_users} — D-1107 ⑤ 의 'Pages 글 검사에만' 문장을 사실대로 고친다")


# ---- 관문 강화(AI-4)가 병합된 나무의 사실 대조 — 문서가 관문 함수에 대해 하는 말이 소스와 맞는다 -------------------------------------------------
# 문서가 '관문 함수는 구현·시험됐다' 고 말하는 자리 — (파일, 글자 그대로의 문장). docs/DECISIONS.md 의 문장은 D-1107 행 안에서 찾는다
IMPLEMENTED_CLAIMS = (
    ("docs/AI_QUALITY.md", "관문 강화(AI-4)는 관문 함수까지 구현·시험됐다(D-1116)"),
    ("docs/AI_QUALITY.md", "는 구현됐고 시험이 있다(D-1116)"),
    ("docs/AI_QUALITY.md", "AI-4 가 규칙 함수까지 구현했다(D-1116)"),
    ("docs/AI_QUALITY.md", "AI-4 가 표와 관문 함수까지 구현했다(D-1116)"),
    ("docs/AI_QUALITY.md", "**구현됨(D-1116).**"),
    ("docs/AI_REQUEST.md", "로 구현·시험됐다(D-1116)"),
    ("docs/DECISIONS.md", "구현 갈래 AI-4 의 관문 함수는 구현·시험됐다(D-1116)"),
    ("docs/PLATFORM_POLICY.md", "관문 함수는 구현·시험된 단계이고"),
)
# 문서가 연결 문장('`assist/` 밖에서는 어댑터 둘만 이 패키지를 가져온다·앱이 AI 를 직접 부르는 길은 켜기 전에는 없다')을 말하는 자리 — 소스에서 `assist/` 를 가져오는 곳이 어댑터 밖에 생기면(직접 호출 AI-2b 병합) 거짓이 되는 문장들(글자 그대로).
# 연결 문장(`CONNECTION_SENTENCE`)은 자리마다 앞말이 달라 같은 줄 번호로 헷갈리지 않는다(앞말 + 연결 문장). README 는 같은 사실을 쉬운 말로 하며 STALE_SENTENCES 의 갈래 줄이 지킨다
NOT_CONNECTED_CLAIMS = (
    ("docs/AI_QUALITY.md", "관문 강화(AI-4)는 관문 함수까지 구현·시험됐다(D-1116). " + CONNECTION_SENTENCE),
    ("docs/AI_QUALITY.md", "또 " + CONNECTION_SENTENCE + "."),
    ("docs/AI_QUALITY.md", "(긴 문단은 확인 권장). " + CONNECTION_SENTENCE),
    ("docs/AI_QUALITY.md", "에서만 쓰이고, " + CONNECTION_SENTENCE),
    ("docs/AI_QUALITY.md", "같은 답 안의 되풀이만 확인 권장으로 본다. " + CONNECTION_SENTENCE),
    ("docs/AI_QUALITY.md", "합쳐 건다. " + CONNECTION_SENTENCE),
    ("docs/AI_QUALITY.md", "**구현됨(D-1116).** " + CONNECTION_SENTENCE + "."),
    ("docs/AI_REQUEST.md", "으로 읽는다. " + CONNECTION_SENTENCE + ". 구현 갈래가 병합될 때"),
    ("docs/AI_REQUEST.md", "가를 수 없다). " + CONNECTION_SENTENCE + "."),
    ("docs/ARCHITECTURE.md", "(D-1108·D-1118). " + CONNECTION_SENTENCE + "."),
    ("docs/DECISIONS.md", "구현·시험됐다(D-1116). " + CONNECTION_SENTENCE + " |"),
    ("docs/PLATFORM_POLICY.md", "구현·시험된 단계이고 " + CONNECTION_SENTENCE),
)
# 옛 거짓 문장 — AI-4 가 병합된 사실과 맞지 않는 말이라 문서에 다시 나오면 안 된다
FALSE_AI4_SENTENCES = (
    ("docs/AI_QUALITY.md", "큰 입력에서 선형 시간", "AI-4 시험 칸의 옛 말 — 관문의 비용은 길이에 비례하지 않는다(D-1116 ④·규모 시험)"),
    ("docs/AI_QUALITY.md", "벤더 재고정과 앱 쪽 표(AI 흘림·제목 금칙·구조)를 네이버 경로에도 건다", "AI-4 옛 계획 문장 — 벤더 재고정은 필요 없고 네이버 글 경로에는 걸지 않았다(D-1116 ③·④)"),
    ("docs/AI_QUALITY.md", "AI 의 답을 원래 글과 최근 글에 견주는 연결 | AI-4 |", "AI-4 가 하지 않은 일을 AI-4 의 몫으로 적은 옛 칸"),
    ("docs/AI_QUALITY.md", "어느 화면·흐름에도 연결되지 않았", "AI-1b 병합 전 판의 연결 안 됨 말 — 관문 함수는 assist/reply.py 가 부른다(연결 문장 CONNECTION_SENTENCE 로 말한다)"),
    ("docs/AI_REQUEST.md", "어느 화면·흐름에도 연결되지 않았", "AI-1b 병합 전 판의 연결 안 됨 말 — 관문 함수는 assist/reply.py 가 부른다(연결 문장 CONNECTION_SENTENCE 로 말한다)"),
    ("docs/PLATFORM_POLICY.md", "어느 화면·흐름에도 연결되지 않았", "AI-1b 병합 전 판의 연결 안 됨 말 — 관문 함수는 assist/reply.py 가 부른다(연결 문장 CONNECTION_SENTENCE 로 말한다)"),
    # D-1107 ⑤ 의 옛 약속('네이버 경로에도 … 거는 일은 AI-4 가 하며')은 확정 원문이라 ⑤ 에 그대로 있다 — 못은 Ai4GateFactsTest 의 test_the_confirmed_d1107_fifth_… 와 test_d1116_overrides_… 가 맡는다
)
GATE_LINE = re.compile(r"check_ai_reply|reply_gate|관문 함수")
# 이 찾기는 '연결됐다·적용된다' 꼴로 거짓 약속을 하는 절만 본다. 관문 함수가 하는 일을 현재형으로 말하는 사실 문장('…합쳐 건다')은 못 찾는다 — 거기에 '연결되지 않았다' 한정어가 '빠진' 것은
# 칸마다 못 박는다(Ai4GateFactsTest 의 test_the_quality_rows_…). '되어 있다' 는 낱말 틈이라 메웠다. 아직 모르는 꼴: 연결됩니다·연결된 상태·이어져 있다(문서가 한다체라 지금은 없다)
CONNECTED_CLAIM = re.compile(r"연결(?:됐|되었|된다|돼|됨|되어)|적용(?:된다|됐|되었|됨|되어)|(?:화면|흐름)에서 (?:쓰|부르|불리)|이미 (?:쓰이|걸려|부르)")


def claim_text(rel):
    """문장을 찾을 글 — docs/DECISIONS.md 는 D-1107 행 안에서만 찾는다(다른 행의 비슷한 말과 섞이지 않게)."""
    return row("D-1107") if rel == "docs/DECISIONS.md" else read(rel)


def claim_line(rel, needle):
    """문장이 있는 줄 번호(없으면 0)."""
    if rel == "docs/DECISIONS.md":
        return row_line("D-1107") if needle in row("D-1107") else 0
    return line_of(rel, needle)


def where_to_fix(claims):
    """고칠 곳 목록 — ['파일:줄', …](그 문장이 없으면 '파일:?')."""
    return [f"{rel}:{claim_line(rel, needle) or '?'}" for rel, needle in claims]


def gate_texts():
    """관문 함수를 말하는 줄들 — [(자리, 줄)]. 세 문서는 줄 단위로, D-1107 은 행 하나."""
    found = []
    for rel in ("docs/AI_QUALITY.md", "docs/AI_REQUEST.md", "docs/PLATFORM_POLICY.md"):
        found += [(f"{rel}:{number}", line) for number, line in enumerate(lines_of(rel), 1) if GATE_LINE.search(line)]
    found.append((f"docs/DECISIONS.md:{row_line('D-1107')} D-1107", row("D-1107")))
    return found


def connected_claims_without_negation(text):
    """관문 함수가 '연결됐다·적용된다' 꼴로 말하는데 부정(않·없·못·아니)이 없는 절 — 거짓 약속의 모양."""
    return [clause for clause in clauses(text) if CONNECTED_CLAIM.search(clause) and not NEGATION.search(clause)]


# ---- 확정 행은 글자를 고치지 않고 새 행이 덮는다 · 관문 함수를 현재형으로 말하는 칸에 한정어와 호출 조건이 붙어 있다(AI-4 E 커밋) ----------------------
# D-1107 ⑤ — M160(확정 때)의 글 그대로다. 첫 문장은 지금도 사실이고, 둘째 문장의 '네이버 경로에도 … 거는 일' 은 구현 갈래 AI-4 가 하지 않았다 — 그 말은 D-1116 ⑦ 이 덮는다
D1107_FIFTH_CONFIRMED = (
    "지금 앱의 AI 흘림 검사(`service/gate.py` 의 `LEAK_PATTERNS`)는 Pages 글 검사에만 쓰이고 네이버 글 경로에는 없다. "
    "네이버 경로에도 AI 흘림·제목 금칙·구조 관문을 거는 일과 프로필 데이터를 앱이 소유하는 일은 구현 갈래 AI-4 가 하며 그 결정 행은 그 갈래가 적는다"
)
NAVER_PROMISE = "네이버 경로에도 AI 흘림·제목 금칙·구조 관문을 거는 일"                 # ⑤ 가 AI-4 의 일로 적었지만 하지 않은 말 — D-1116 ⑦ 이 같은 글자로 따와 덮는다
D1116_OVERRIDE_HEAD = "⑦ D-1107 ⑤ 를 덮는다"
D1116_OVERRIDE_PARTS = (NAVER_PROMISE, "이 갈래가 하지 않았다", "이 행이 덮으며", "새 결정으로 정한다")
D1107_STATUS_NOTE = "⑤ 의 네이버 경로 약속은 D-1116 ⑦ 이 덮는다"              # D-1107 상태 칸에 붙인 말 — 결정 칸은 고치지 않으므로 읽는 이를 D-1116 으로 보내는 길은 상태 칸에 둔다
# AI_QUALITY 4절에서 '지금 어디에 있나' 칸이 관문 함수가 표를 건다고 현재형으로 말하는 줄 — (줄 머리, 같은 칸에 붙어 있어야 하는 말)
QUALITY_GATE_ROWS = (
    ("| 2 구조 | ", "AI 의 답을 검사하는 관문 함수(`check_ai_reply`)는 구조 중 문단 길이만 본다(긴 문단은 확인 권장). " + CONNECTION_SENTENCE),
    ("| 6 AI 흘림 | ", "이 표는 관문 함수(`check_ai_reply`)와 점검표 계산(`content/quality.py` 의 6번 — 참고 신호)에서만 쓰이고, " + CONNECTION_SENTENCE),
    ("| 9 비슷함·중복 | ", "AI 의 답을 검사하는 관문 함수(`check_ai_reply`)는 답 하나만 보고 원래 글·최근 글과 견주지 않으며, 같은 답 안의 되풀이만 확인 권장으로 본다. " + CONNECTION_SENTENCE),
    ("| 10 제목 | ", "제목 글에 이 표와 사용자의 `forbidden_phrases` 를 합쳐 건다. " + CONNECTION_SENTENCE),
)
NUMBER_CONDITION = "요청서에 없던 숫자는 부르는 쪽이 `grounded_numbers`(요청서 재료에 있던 숫자)를 줄 때만 본다"


def number_gate_is_conditional(source):
    """`check_ai_reply` 의 숫자 관문(`_number_findings`)이 `grounded_numbers` 를 줄 때만 도는지 — 인자 기본값이 None 이고, 그 인자에서 옮겨 담은 이름이 `is not None` 일 때만 `_number_findings` 를 부른다(문법 나무로 본다)."""
    function = next((node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == "check_ai_reply"), None)
    if function is None:
        return False
    defaults = dict(zip((arg.arg for arg in function.args.kwonlyargs), function.args.kw_defaults))
    default = defaults.get("grounded_numbers")
    if not (isinstance(default, ast.Constant) and default.value is None):
        return False
    derived = {"grounded_numbers"}                                           # 그 인자에서 옮겨 담은 이름들(`grounded = grounded_numbers …`)
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and any(isinstance(name, ast.Name) and name.id == "grounded_numbers" for name in ast.walk(node.value)):
            derived.update(target.id for target in node.targets if isinstance(target, ast.Name))
    for node in ast.walk(function):
        test = node.test if isinstance(node, ast.If) else None
        if (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id in derived and [type(op) for op in test.ops] == [ast.IsNot]
                and isinstance(test.comparators[0], ast.Constant) and test.comparators[0].value is None
                and any(isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "_number_findings" for statement in node.body for inner in ast.walk(statement))):
            return True
    return False


class Ai4GateFactsTest(unittest.TestCase):
    """관문 강화(AI-4)와 요청서·답 읽기(AI-1b)가 병합된 나무에서 문서가 관문 함수에 대해 하는 말이 소스와 맞는다 — 구현됨·관문 함수는 `assist/reply.py` 가 부르고 어느 화면·직접 호출에도 이어지지 않음(연결 문장)·표는 관문 함수에서만 쓰임·답 하나만 본다·숫자 검사는 `grounded_numbers` 를 줄 때만 돈다. 확정 행 D-1107 의 ⑤ 는 확정 원문 그대로이고 D-1116 ⑦ 이 덮는다.
    화면(AI-1c)이나 직접 호출(AI-2)이 `assist/` 를 가져와 이어지면 이 시험이 빨개져 고칠 문장을 파일:줄 로 알려 준다(AI-0 시험은 AI-4 를 몰랐다 — 이 시험이 그 틈을 메운다)."""

    PUBLIC = {
        "service/reply_gate.py": ("check_ai_reply",),
        "content/quality_rules.py": ("AI_LEAK_RULES", "TITLE_BAN_RULES", "MAX_FORBIDDEN_PHRASE_CHARS", "accepted_phrases", "leak_scan", "reply_limit", "structure_problems"),
    }

    def test_the_lane_model_sees_the_gate_lane_as_built(self):
        self.assertEqual(LANE_PAIR_FILES.get("AI-4"), "service/reply_gate.py")
        self.assertTrue(detectable("AI-4"))
        self.assertTrue(built("AI-4"), "service/reply_gate.py 가 없다 — 관문 강화(AI-4)가 빠졌다. 문서의 '구현됨' 문장과 D-1107 상태 칸을 함께 고친다")

    def test_where_the_docs_say_implemented_the_two_modules_and_their_public_names_exist(self):
        places = [f"{rel}:{claim_line(rel, needle)}" for rel, needle in IMPLEMENTED_CLAIMS if needle in claim_text(rel)]
        self.assertTrue(places, "문서 어디에도 'AI-4 관문 함수 구현됨' 이라는 말이 없다 — 소스에 관문 함수(service/reply_gate.py)가 있으니 문서가 사실대로 말해야 한다(문서를 바꿨다면 IMPLEMENTED_CLAIMS 를 함께 고친다)")
        where = ", ".join(places)
        for rel, names in self.PUBLIC.items():
            path = SRC / rel
            self.assertTrue(path.is_file(), f"문서가 'AI-4 구현됨' 이라고 말하는데({where}) 소스 {rel} 이 없다 — 문서를 사실대로 고친다")
            tree = ast.parse(path.read_text(encoding="utf-8"))
            exported = module_all(tree)
            self.assertIsNotNone(exported, f"{rel} 에 __all__ 이 없거나 문자열 목록이 아니다 — 공개 이름을 읽을 수 없다")
            defined = module_level_names(tree)
            for name in names:
                with self.subTest(file=rel, name=name):
                    self.assertIn(name, exported, f"문서가 'AI-4 구현됨' 이라고 말하는데({where}) {rel} 의 __all__ 에 {name} 이 없다 — 공개 이름이 빠졌다")
                    self.assertIn(name, defined, f"{rel} 에 {name} 의 정의가 없다 — 문서가 'AI-4 구현됨' 이라고 말한다({where})")

    def test_the_not_connected_sentences_hold_exactly_while_no_source_calls_the_gate(self):
        """이름은 옛 시험 그대로 둔다 — 연결 문장(`CONNECTION_SENTENCE`)과 같은 사실을 소스에서 센다: 관문 함수(`check_ai_reply`)를 부르는 소스는 `assist/reply.py` 하나뿐이고(요청서 만들기·답 읽기 — AI-1b),
        `assist/` 밖에서 이 패키지를 가져오는 소스는 화면을 잇는 어댑터 둘(`ASSIST_REACHERS` — AI-1c)뿐이다(직접 호출 AI-2b 같은 다른 소스가 가져오면 사실이 달라진다). 이 사실이 그대로인 동안 문장은 모든 자리에 있어야 하고(표가 정직한지 본다),
        사실이 달라지면 문장이 하나도 남아 있으면 안 된다(문서를 사실대로 고친다). AI-1c 이전의 옛 시험은 '`assist/` 를 가져오는 소스가 없다' 였고 같은 힘으로 '정확히 이 둘뿐' 이 되었다."""
        callers = gate_users("reply_gate", ("check_ai_reply",))
        reachers = assist_reachers()
        holds = sorted(callers) == list(GATE_CALLERS) and sorted(reachers) == list(ASSIST_REACHERS)
        found = ", ".join([f"관문 함수를 부르는 소스 {sorted(callers)}"] + [f"{name}:{lines[0]} 이 assist 를 가져온다" for name, lines in sorted(reachers.items())])
        where = ", ".join(where_to_fix(NOT_CONNECTED_CLAIMS))
        for rel, needle in NOT_CONNECTED_CLAIMS:
            with self.subTest(file=rel, sentence=needle[:30]):
                present = needle in claim_text(rel)
                if holds:
                    self.assertTrue(present, f"{rel}: 문장 '{needle}' 이 없다 — `assist/` 를 가져오는 소스가 어댑터 둘뿐인 동안 문서는 연결 문장을 말해야 한다(문서를 바꿨다면 NOT_CONNECTED_CLAIMS 를 함께 고친다)")
                else:
                    self.assertFalse(present, f"{rel}:{claim_line(rel, needle)}: 연결 문장('assist/ 밖에서는 어댑터 둘만 이 패키지를 가져온다')을 말하는 문장인데 소스가 달라졌다({found} — 직접 호출 AI-2b 같은 새 연결) — 문장을 사실대로 고친다. 이 문장들: {where}")

    def test_every_use_of_the_connection_sentence_is_registered_and_never_worded_differently(self):
        """연결 문장을 쓴 자리는 전부 NOT_CONNECTED_CLAIMS 에 있어야 알람이 닿는다(표에 없는 자리는 소스가 바뀌어도 소리가 안 난다). 문장의 한 조각이 연결 문장 밖에서 다른 말로 나오는 일도 없어야 한다."""
        registered = [needle for _, needle in NOT_CONNECTED_CLAIMS if CONNECTION_SENTENCE in needle]
        total = 0
        for rel in CONNECTION_DOCS:
            text = read(rel)
            used = text.count(CONNECTION_SENTENCE)
            total += used
            for piece in CONNECTION_PIECES:
                with self.subTest(file=rel, piece=piece[:20]):
                    self.assertEqual(text.count(piece), used, f"{rel}:{line_of(rel, piece)}: 연결 문장의 조각 '{piece}' 이 연결 문장 밖에서 나온다 — 모든 자리가 글자 그대로 같은 연결 문장(CONNECTION_SENTENCE)을 쓴다")
        self.assertEqual(total, len(registered), f"연결 문장이 문서에 {total}곳 있는데 NOT_CONNECTED_CLAIMS 에는 {len(registered)}곳만 있다 — 쓴 자리를 모두 표에 올려야 소스가 바뀔 때 알린다")

    def test_the_assist_package_has_the_six_files_the_docs_describe(self):
        """연결 문장이 말하는 `assist/` 는 여섯 파일(요청서 만들기·답 읽기·공급자 틀·`추가 보완` 횟수·실패 문장)이다. 파일이 늘면 화면·직접 호출 쪽 연결이 생겼을 수 있어 문서를 다시 본다."""
        actual = sorted(path.name for path in (SRC / "assist").glob("*.py"))
        self.assertEqual(actual, sorted(ASSIST_FILES), "assist/ 의 파일이 달라졌다 — 새 파일이 화면·직접 호출 쪽 연결(AI-1c·AI-2)이면 연결 문장(CONNECTION_SENTENCE)이 쓰인 자리를 고치고, 그렇지 않으면 이 시험의 ASSIST_FILES 에 더한다")

    def test_the_reference_finder_sees_uses_and_not_docstrings(self):
        """소스 훑기가 소리 없이 죽지 않게 — 가져오기·이름·`모듈.이름`·문자열 길은 걸리고 독스트링·주석·이름이 비슷한 낱말은 지나가는지 본다."""
        hits = (
            "from chanceblog_desktop.service import reply_gate\n",
            "from . import reply_gate as gate\n",
            "from .reply_gate import check_ai_reply\n",
            "import chanceblog_desktop.service.reply_gate as rg\n",
            "def f(x):\n    from chanceblog_desktop.service.reply_gate import check_ai_reply\n    return check_ai_reply(x)\n",
            "import importlib\nm = importlib.import_module('chanceblog_desktop.service.reply_gate')\n",
            "value = getattr(gate, 'check_ai_reply')\n",
            "from somewhere import check_ai_reply as ok\n",
            "from chanceblog_desktop import service\nservice.reply_gate.check_ai_reply('x')\n",
        )
        misses = (
            '"""service/reply_gate.check_ai_reply 를 설명하는 독스트링."""\nvalue = 1\n',
            '"""reply_gate"""\nvalue = 1\n',                                                       # 이름뿐인 독스트링 — 독스트링 건너뛰기 가드(`id(node) not in skipped`)가 없으면 문자열 길로 센다
            "def f():\n    '''reply_gate 설명'''\n    return 1\n",
            "# reply_gate 주석\nvalue = 1\n",
            "value = 'reply_gate 가 글자로만 든 긴 문장'\n",
            "from .other import thing\n",
            "reply_gate_like = 1\ncheck_ai_reply_v2 = 2\n",
        )
        for source in hits:
            with self.subTest(hit=source.splitlines()[0]):
                self.assertTrue(source_references(source, "reply_gate", ("check_ai_reply",)), source)
        for source in misses:
            with self.subTest(miss=source.splitlines()[0]):
                self.assertEqual(source_references(source, "reply_gate", ("check_ai_reply",)), [], source)

    def test_the_assist_reference_finder_sees_imports_and_not_docstrings(self):
        """`assist/` 를 가져오는 곳 찾기가 소리 없이 죽지 않게 — 가져오기·점이 든 문자열 길은 걸리고 독스트링·주석·이름이 비슷한 낱말은 지나가는지 본다."""
        hits = (
            "from chanceblog_desktop.assist import reply\n",
            "from ..assist import request as req\n",
            "from .. import assist\n",
            "from chanceblog_desktop.assist.reply import read_reply\n",
            "import chanceblog_desktop.assist.reply as r\n",
            "def f():\n    from ...assist.provider import NullAssistant\n    return NullAssistant()\n",
            "import importlib\nm = importlib.import_module('chanceblog_desktop.assist.reply')\n",
        )
        misses = (
            '"""assist/reply.py 를 설명하는 독스트링."""\nvalue = 1\n',
            '"""chanceblog_desktop.assist.reply"""\nvalue = 1\n',                                    # 이름뿐인 독스트링 — 독스트링 건너뛰기 가드가 없으면 문자열 길로 센다
            "def f():\n    '''from . import assist 를 말하는 독스트링'''\n    return 1\n",
            "# from . import assist 주석\nvalue = 1\n",
            "value = 'assist 가 글자로만 든 긴 문장'\n",
            "from .assistant import thing\n",
            "from . import assist_like\n",
            "assist = 1\nvalue = assist\n",
        )
        for source in hits:
            with self.subTest(hit=source.splitlines()[0]):
                self.assertNotEqual(assist_reference_lines(source), [], source)
        for source in misses:
            with self.subTest(miss=source.splitlines()[0]):
                self.assertEqual(assist_reference_lines(source), [], source)

    def test_the_rule_tables_are_used_only_by_the_gate_function(self):
        """(이름은 옛 문장 '관문 함수에서만 쓰인다' 에서 왔고 사라지는 시험 id 가 없게 그대로 둔다 — 지금 이 시험이 확인하는 것은 표의 이름을 쓰는 소스가 관문 함수 파일과 점검표 계산 파일 둘뿐이고 표 모듈을 가져오는 소스가 아래 `RULE_MODULE_IMPORTERS` 일곱(AI-1c 의 어댑터 둘 포함)이라는 것이다. WIP7 참고 9.)
        AI_QUALITY 4절 6번 줄의 '이 표는 관문 함수와 점검표 계산에서만 쓰이고' — 표(`AI_LEAK_RULES`·`TITLE_BAN_RULES`)의 이름을 쓰는 소스가 관문 함수 파일과 점검표 계산 파일(AI-1a) 둘뿐이다.
        표 모듈(content/quality_rules.py)은 관문 함수 파일과 점검표 계산 파일(AI-1a)이 표를 쓰려고 가져오고, 요청서·답 읽기(`assist/` 셋)도 가져오지만 `assist/` 셋은 이유 코드·검사 모양·상한을 쓰려는 것이고 표는 건드리지 않는다 — 그래서 표를 쓰는 파일과 모듈을 가져오는 파일을 따로 못박는다(새 가져오기는 의식적인 변경이다)."""
        sentence = "이 표는 관문 함수(`check_ai_reply`)와 점검표 계산(`content/quality.py` 의 6번 — 참고 신호)에서만 쓰이고"
        self.assertIn(sentence, read("docs/AI_QUALITY.md"), "AI_QUALITY 4절 6번 줄의 문장이 바뀌었다 — 이 시험의 문장을 함께 고친다")
        where = f"docs/AI_QUALITY.md:{line_of('docs/AI_QUALITY.md', sentence)}"
        tables = table_users(RULE_TABLE_NAMES)
        self.assertEqual(sorted(tables), sorted([GATE_OWNERS["reply_gate"], LANE_PAIR_FILES["AI-1a"]]), f"{where}: '표는 관문 함수와 점검표 계산에서만 쓰인다' 고 말하는데 표(`AI_LEAK_RULES`·`TITLE_BAN_RULES`)를 쓰는 파일이 달라졌다({sorted(tables)}) — 문장을 사실대로 고친다")
        users = gate_users("quality_rules")
        self.assertEqual(sorted(users), sorted(RULE_MODULE_IMPORTERS), f"{where}: 표 모듈(content/quality_rules.py)을 가져오는 파일이 달라졌다({sorted(users)}) — 새 가져오기가 표를 쓰는 것이 아닌지 보고 RULE_MODULE_IMPORTERS 와 문장을 함께 고친다")

    def test_the_gate_judges_one_answer_alone_and_never_reaches_the_similarity_check(self):
        """AI_QUALITY 4절 9번 줄의 '답 하나만 보고 원래 글·최근 글과 견주지 않으며' — 두 모듈이 유사도 검사(check/similarity)를 가져오지 않고 관문 함수의 인자에 다른 글을 받는 칸이 없다."""
        sentence = "답 하나만 보고 원래 글·최근 글과 견주지 않으며"
        self.assertIn(sentence, read("docs/AI_QUALITY.md"), "AI_QUALITY 4절 9번 줄의 문장이 바뀌었다 — 이 시험의 문장을 함께 고친다")
        where = f"docs/AI_QUALITY.md:{line_of('docs/AI_QUALITY.md', sentence)}"
        for rel in self.PUBLIC:
            hits = source_references((SRC / rel).read_text(encoding="utf-8"), "similarity")
            self.assertEqual(hits, [], f"{where}: '원래 글·최근 글과 견주지 않는다' 고 말하는데 {rel}:{hits[0][0] if hits else 0} 이 유사도 검사를 쓴다 — 문장을 사실대로 고친다")
        tree = ast.parse((SRC / "service" / "reply_gate.py").read_text(encoding="utf-8"))
        function = next((node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "check_ai_reply"), None)
        self.assertIsNotNone(function, "service/reply_gate.py 에 check_ai_reply 가 없다")
        params = [arg.arg for arg in function.args.posonlyargs + function.args.args + function.args.kwonlyargs]
        for word in ("origin", "recent", "previous", "other", "compare", "similar"):
            self.assertEqual([name for name in params if word in name], [], f"{where}: 관문 함수에 다른 글을 받는 인자가 생겼다({params}) — '답 하나만 본다' 문장을 사실대로 고친다")

    def test_no_sentence_about_the_gate_function_claims_it_is_connected_without_a_negation(self):
        for place, text in gate_texts():
            with self.subTest(place=place):
                self.assertEqual(connected_claims_without_negation(text), [], f"{place}: 관문 함수를 '연결됐다·적용된다' 고 부정 없이 말하는 절이 있다 — 연결 코드가 없는 동안 그렇게 쓰지 않는다(AI-1b·AI-1c·AI-2b 병합 뒤에는 이 시험의 NOT_CONNECTED_CLAIMS 와 함께 고친다)")

    def test_the_connected_claim_finder_catches_false_promises_and_lets_honest_sentences_pass(self):
        bad = (
            "관문 함수는 이미 화면에 연결됐다.", "이 함수가 AI 의 답에 적용된다.", "관문이 결과에 적용됐다.", "관문 함수는 흐름에서 쓰인다.",
            "관문 함수는 AI 글쓰기 화면에 연결되어 있다.", "이 함수는 AI 의 답에 적용되어 있다.", "assist/ 의 답 읽기는 이미 화면에 연결됐다.",
            "| 관문 함수는 AI 글쓰기 화면에 연결되어 있다 | 이 칸의 시험은 없다 |",      # 표 칸 — 다른 칸의 '없다' 가 같은 줄의 거짓 약속을 가리지 못한다
        )
        good = (
            "관문 함수는 아직 어느 화면·흐름에도 연결되지 않았다.", "연결은 뒤따르는 구현 갈래가 한다.", "AI 의 답에 관문을 건다고 말하는 문장은 연결되기 전까지 계획이다.",
            "(예외는 8절의 관문 함수 하나뿐이다 — 구현·시험됐지만 어느 화면·흐름에도 연결되지 않았다)", "글에 잇는 일은 아직 없다.",
            "관문 함수는 어느 화면에도 연결되어 있지 않다.", "| 관문 함수는 어느 화면에도 연결되어 있지 않다 | 이 칸의 시험은 있다 |", CONNECTION_SENTENCE,
        )
        for text in bad:
            with self.subTest(bad=text):
                self.assertNotEqual(connected_claims_without_negation(text), [], text)
        for text in good:
            with self.subTest(good=text):
                self.assertEqual(connected_claims_without_negation(text), [], text)

    def test_old_false_sentences_about_the_gate_lane_do_not_come_back(self):
        for rel, sentence, why in FALSE_AI4_SENTENCES:
            with self.subTest(file=rel, sentence=sentence[:30]):
                if sentence in read(rel):
                    self.fail(f"{rel}:{line_of(rel, sentence)}: {why} — 옛 문장 '{sentence}' 이 다시 나왔다")

    def test_the_fix_pointers_name_the_real_lines(self):
        """실패 문장이 알려 주는 '파일:줄' 이 진짜 그 문장이 있는 줄인지 — 문장이 없으면 '파일:?' 로 알린다."""
        for rel, needle in IMPLEMENTED_CLAIMS + NOT_CONNECTED_CLAIMS:
            with self.subTest(file=rel, sentence=needle[:30]):
                number = claim_line(rel, needle)
                self.assertGreater(number, 0, f"{rel}: 문장 '{needle}' 을 찾지 못했다")
                self.assertIn(needle, lines_of(rel)[number - 1])
        self.assertEqual(where_to_fix([("docs/AI_QUALITY.md", "이 문장은 문서에 없다 — 시험용 가짜 문장")]), ["docs/AI_QUALITY.md:?"])
        for pointer in where_to_fix(NOT_CONNECTED_CLAIMS):
            self.assertIsNotNone(re.match(r"^docs/[A-Z_]+\.md:\d+$", pointer), pointer)

    def test_the_confirmed_d1107_fifth_segment_is_the_m160_text_word_for_word(self):
        """확정 행(D-1107)의 결정 칸은 고치지 않는다 — 표 머리 규칙 '바꾸려면 새 행으로 덮는다(지우지 않는다)'. 구현 상황은 상태 칸과 D-1116 ⑦ 이 말하고, ⑤ 는 M160 의 확정 원문 그대로다."""
        self.assertIn("바꾸려면 새 행으로 덮는다(지우지 않는다)", read("docs/DECISIONS.md"))
        self.assertEqual(segment("D-1107", "⑤"), D1107_FIFTH_CONFIRMED, f"docs/DECISIONS.md:{row_line('D-1107')} D-1107 ⑤ 가 확정 원문(M160)과 다르다 — 확정 행의 결정 칸은 고치지 않고 새 행(D-1116 ⑦)이 덮는다. 구현 상황은 상태 칸에만 적는다")
        promise = D1107_FIFTH_CONFIRMED.split(". ", 1)[1]                      # ⑤ 의 둘째 문장 — 하지 않은 일을 AI-4 의 몫으로 적은 옛 약속(통째)
        times = read("docs/DECISIONS.md").count(promise)
        self.assertEqual(times, 1, f"docs/DECISIONS.md: D-1107 ⑤ 의 옛 약속 문장이 {times}번 나온다 — D-1107 ⑤ 안에 정확히 한 번이어야 한다. 다른 칸(D-1116 ⑥ 같은 곳)이 그 문장을 되풀이하면 약속이 다시 생긴 것처럼 읽힌다 — 덮는 말은 NAVER_PROMISE 만 따와 적는다")

    def test_d1116_overrides_the_naver_promise_of_d1107_fifth_in_its_own_row(self):
        """⑤ 가 AI-4 의 일로 적은 '네이버 경로에도 … 거는 일' 은 하지 않았다 — D-1116 이 같은 글자로 따와 '이 갈래가 하지 않았다·이 행이 덮으며' 라고 적는다(새 행 번호 없이 그 행 안에서)."""
        self.assertIn(NAVER_PROMISE, segment("D-1107", "⑤"), "D-1107 ⑤ 에서 덮을 말(NAVER_PROMISE)이 사라졌다 — 이 시험의 값도 확정 원문과 맞춘다")
        self.assertIn(D1107_STATUS_NOTE, status_of(row("D-1107")), f"docs/DECISIONS.md:{row_line('D-1107')} D-1107 상태 칸에 '{D1107_STATUS_NOTE}' 가 없다 — 확정 행의 결정 칸은 고치지 않으므로 읽는 이를 D-1116 ⑦ 로 보내는 말은 상태 칸에 둔다")
        text = row("D-1116")
        where = f"docs/DECISIONS.md:{row_line('D-1116')} D-1116"
        self.assertEqual(read("docs/DECISIONS.md").count(D1116_OVERRIDE_HEAD), 1, f"'{D1116_OVERRIDE_HEAD}' 칸은 D-1116 에 한 번만 있어야 한다 — 확정 행 D-1107 ⑤ 를 새 번호 없이 D-1116 이 덮는다")
        decision = text.split(" | ")[2]                                           # 결정 칸(상태 칸이 아니라)
        self.assertIn(D1116_OVERRIDE_HEAD, decision, f"{where}: 덮는 말은 결정 칸에 있어야 한다")
        piece = decision[decision.index(D1116_OVERRIDE_HEAD):]
        for part in D1116_OVERRIDE_PARTS:
            with self.subTest(part=part):
                self.assertIn(part, piece, f"{where} ⑦: '{part}' 이 없다 — ⑤ 의 '네이버 경로에도 … 거는 일' 이 하지 않은 일임을 같은 글자로 따와 적어야 한다")

    def test_the_quality_rows_that_say_what_the_gate_does_with_a_table_say_in_the_same_cell_that_it_is_not_connected(self):
        """AI_QUALITY 4절 6번·10번 줄 — 표를 관문 함수가 건다고 현재형으로 말하는 '지금 어디에 있나' 칸에는 같은 칸에 연결 문장(`CONNECTION_SENTENCE` — 이름은 옛 말 '연결되지 않았다' 에서 왔다)이 붙어 있다. 이 한정어가 빠지면 문장은 사실이어도 연결된 것처럼 읽힌다
        (연결 주장을 찾는 탐지기는 한정어가 '빠진' 것을 보지 못해서 칸마다 못 박는다)."""
        for head, sentence in QUALITY_GATE_ROWS:
            with self.subTest(row=head.strip(" |")):
                found = [(number, line) for number, line in enumerate(lines_of("docs/AI_QUALITY.md"), 1) if line.startswith(head)]
                self.assertEqual(len(found), 1, f"docs/AI_QUALITY.md 에 '{head.strip()}' 줄이 정확히 하나여야 한다({len(found)}개)")
                number, line = found[0]
                cell = line.split(" | ")[1]
                self.assertIn("`check_ai_reply`", cell)
                self.assertIn(sentence, cell, f"docs/AI_QUALITY.md:{number} {head.strip(' |')} 줄의 '지금 어디에 있나' 칸에 '…{sentence[-24:]}' 이 없다 — 관문 함수를 현재형으로 말하는 칸에는 연결 안 됨 한정어를 같은 칸에 붙인다")

    def test_the_request_doc_says_the_number_check_runs_only_when_grounded_numbers_is_given_and_the_source_agrees(self):
        """AI_REQUEST 8절 '다시 검사' 줄 — 요청서에 없던 숫자는 부르는 쪽이 `grounded_numbers` 를 줄 때만 본다(주지 않으면 숫자 관문을 건너뛴다). 소스는 기본값 None 이고 None 이 아닐 때만 숫자 관문을 부른다
        — 호출해서 본 시험은 tests/test_service_reply_gate.py 의 BlockedByNumbersTest."""
        number = line_of("docs/AI_REQUEST.md", "- **다시 검사**")
        self.assertGreater(number, 0, "docs/AI_REQUEST.md 8절에 '다시 검사' 줄이 없다")
        line = lines_of("docs/AI_REQUEST.md")[number - 1]
        self.assertIn(NUMBER_CONDITION, line, f"docs/AI_REQUEST.md:{number}: 요청서에 없던 숫자 검사는 `grounded_numbers` 를 줄 때만 켜진다 — 그 조건 문장이 빠졌다(소스: service/reply_gate.py 의 check_ai_reply)")
        source = (SRC / "service" / "reply_gate.py").read_text(encoding="utf-8")
        self.assertTrue(number_gate_is_conditional(source), f"docs/AI_REQUEST.md:{number}: '`grounded_numbers` 를 줄 때만 본다' 고 말하는데 service/reply_gate.py 의 숫자 관문이 그 조건(기본값 None·None 이 아닐 때만)이 아니다 — 문장을 사실대로 고친다")
        self.assertIn("def test_the_number_gate_is_off_unless_numbers_are_given", read("tests/test_service_reply_gate.py"), "숫자 관문이 꺼져 있다는 것을 호출로 본 시험이 사라졌다(tests/test_service_reply_gate.py)")

    def test_the_number_gate_condition_finder_is_not_dead(self):
        """숫자 관문 조건을 찾는 문법 나무 검사가 소리 없이 늘 참(또는 늘 거짓)이 되지 않게 — 조건이 맞는 모양과 틀린 모양 여섯을 본다."""
        head = "def check_ai_reply(reply, *, grounded_numbers=None):\n"
        samples = (
            ("조건이 맞다", head + "    grounded = grounded_numbers\n    if grounded is not None:\n        found = _number_findings(reply, grounded)\n", True),
            ("늘 켜져 있다", head + "    found = _number_findings(reply, grounded_numbers)\n", False),
            ("기본값이 없다", "def check_ai_reply(reply, *, grounded_numbers):\n    if grounded_numbers is not None:\n        found = _number_findings(reply, grounded_numbers)\n", False),
            ("기본값이 빈 묶음이다", "def check_ai_reply(reply, *, grounded_numbers=()):\n    if grounded_numbers is not None:\n        found = _number_findings(reply, grounded_numbers)\n", False),
            ("다른 인자로 거른다", head + "    if reply is not None:\n        found = _number_findings(reply, grounded_numbers)\n", False),
            ("다른 함수다", "def other(reply, *, grounded_numbers=None):\n    if grounded_numbers is not None:\n        found = _number_findings(reply, grounded_numbers)\n", False),
        )
        for name, source, expected in samples:
            with self.subTest(sample=name):
                self.assertEqual(number_gate_is_conditional(source), expected, source)


# ---- 점검표 계산(AI-1a)을 '부르는 코드' 문장 — 화면을 잇는 어댑터(AI-1c)가 생긴 뒤 AI-1a 병합 때의 옛 말('어느 화면에도 어느 흐름에도 이어지지 않았다')을 바로잡은 자리들 ----------------------
# 문서 여섯 자리가 같은 말(`QUALITY_CALL_SENTENCE`)로 '점검표 계산을 부르는 코드는 어댑터뿐' 이라고 한다. 소스에서 `content/quality.py` 를 가져오는 곳이 달라지면 이 문장이 거짓이 되므로 알린다(AI-1a 때는 이 말을 소스에 묶는 시험이 없었다)
QUALITY_CALL_CLAIMS = (
    ("docs/AI_QUALITY.md", "구현·시험됐고 " + QUALITY_CALL_SENTENCE + "(D-1117)."),
    ("docs/AI_QUALITY.md", "점검표를 " + QUALITY_CALL_SENTENCE + "."),
    ("docs/AI_QUALITY.md", "읽고 그 점검표를 " + QUALITY_CALL_SENTENCE + "."),
    ("docs/AI_QUALITY.md", "읽고 그 점검표를 " + QUALITY_CALL_SENTENCE + " |"),
    ("docs/AI_QUALITY.md", "**구현됨 — " + QUALITY_CALL_SENTENCE + "(D-1117).**"),
    ("docs/DECISIONS.md", "점검표 계산을 만들었고 " + QUALITY_CALL_SENTENCE + ")"),            # D-1106 행의 상태 칸(결정 칸이 아니다)
)
OLD_QUALITY_SENTENCES = (("docs/AI_QUALITY.md", "어느 화면에도 어느 흐름에도 이어지지 않았"), ("docs/AI_QUALITY.md", "부르는 코드가 없다"), ("docs/DECISIONS.md", "점검표 계산만 만들었고"))      # AI-1a 병합 때의 옛 말 — 어댑터가 점검표를 부르는 지금은 거짓이다


def quality_claim_text(rel):
    """문장을 찾을 글 — docs/DECISIONS.md 는 D-1106 행 안에서만 찾는다(그 행의 상태 칸이 점검표 계산의 상태를 말한다)."""
    return row("D-1106") if rel == "docs/DECISIONS.md" else read(rel)


def imports_quality(source):
    """소스가 점검표 계산 모듈(`content/quality.py`)을 가져오는가 — 파이썬 문법 나무로 본다. `from … import quality`·`from .quality import …`·`import a.b.quality` 만 센다.
    독스트링·주석·`quality_rules`·`quality_text` 같은 이름이 비슷한 모듈은 세지 않는다."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and ((node.module or "").split(".")[-1] == "quality" or any(alias.name == "quality" for alias in node.names)):
            return True
        if isinstance(node, ast.Import) and any(alias.name.split(".")[-1] == "quality" for alias in node.names):
            return True
    return False


@lru_cache(maxsize=None)
def quality_importers():
    """점검표 계산 모듈을 가져오는 앱 소스 — 경로 목록. 모듈 파일 자신은 뺀다."""
    found = []
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        if relative == LANE_PAIR_FILES["AI-1a"]:
            continue
        text = path.read_text(encoding="utf-8")
        if "quality" in text and imports_quality(text):
            found.append(relative)
    return tuple(found)


class QualityCallFactsTest(unittest.TestCase):
    """점검표 계산(`content/quality.py`, AI-1a)을 '부르는 코드는 어댑터(`ui/assist_adapter.py`·`ui/assist_plan.py`)뿐이다' 고 말하는 문서 여섯 자리가 소스와 맞는다. 점검표를 가져오는 소스는 어댑터 둘과 화면 문구 표(`ui/core/quality_text.py` — 지표 이름·상수만 읽는다)뿐이고,
    그 밖의 소스가 점검표를 가져오면 문장이 거짓이 되므로 이 시험이 빨개져 고칠 자리를 파일:줄 로 알려 준다. AI-1a 병합 때의 옛 말('어느 화면에도 어느 흐름에도 이어지지 않았다')은 어댑터가 생긴 뒤 거짓이라 문서 어디에도 없어야 한다."""

    def test_the_quality_calculation_is_imported_only_by_the_two_adapters_and_the_text_table(self):
        self.assertEqual(sorted(quality_importers()), sorted(QUALITY_IMPORTERS), f"점검표 계산(content/quality.py)을 가져오는 소스가 달라졌다({sorted(quality_importers())}) — 새 가져오기가 점검표를 부르는 것이면 문서 여섯 자리(QUALITY_CALL_CLAIMS)와 QUALITY_IMPORTERS 를 함께 고친다")

    def test_the_quality_call_sentences_hold_exactly_while_the_importers_are_the_known_ones(self):
        holds = sorted(quality_importers()) == sorted(QUALITY_IMPORTERS)
        where = ", ".join(f"{rel}:{line_of(rel, needle)}" for rel, needle in QUALITY_CALL_CLAIMS)
        for rel, needle in QUALITY_CALL_CLAIMS:
            with self.subTest(file=rel, sentence=needle[:30]):
                present = needle in quality_claim_text(rel)
                if holds:
                    self.assertTrue(present, f"{rel}: 문장 '{needle}' 이 없다 — 점검표 계산을 가져오는 소스가 어댑터 둘과 문구 표뿐인 동안 문서는 '부르는 코드는 어댑터뿐이다' 를 말해야 한다(문서를 바꿨다면 QUALITY_CALL_CLAIMS 를 함께 고친다)")
                else:
                    self.assertFalse(present, f"{rel}:{line_of(rel, needle)}: '점검표를 부르는 코드는 어댑터뿐이다' 고 말하는 문장인데 소스가 달라졌다({sorted(quality_importers())}) — 문장을 사실대로 고친다. 이 문장들: {where}")

    def test_every_use_of_the_quality_call_sentence_is_registered(self):
        registered = [needle for _, needle in QUALITY_CALL_CLAIMS if QUALITY_CALL_SENTENCE in needle]
        total = sum(read(rel).count(QUALITY_CALL_SENTENCE) for rel in CONNECTION_DOCS)
        self.assertEqual(total, len(registered), f"점검표 호출 문장이 문서에 {total}곳 있는데 QUALITY_CALL_CLAIMS 에는 {len(registered)}곳만 있다 — 쓴 자리를 모두 표에 올려야 소스가 바뀔 때 알린다")

    def test_the_old_quality_sentences_from_the_ai_1a_merge_are_gone(self):
        for rel, old in OLD_QUALITY_SENTENCES:
            with self.subTest(file=rel, old=old):
                text = quality_claim_text(rel)
                self.assertNotIn(old, text, f"{rel}:{line_of(rel, old)}: AI-1a 병합 때의 옛 말 '{old}' 이 남아 있다 — 어댑터가 점검표를 부르는 지금은 거짓이다(QUALITY_CALL_SENTENCE 로 바로잡는다)")

    def test_the_quality_import_finder_sees_imports_and_not_docstrings(self):
        """소스 훑기가 소리 없이 죽지 않게 — 가져오기 꼴은 걸리고 독스트링·주석·이름이 비슷한 모듈은 지나가는지 본다."""
        hits = (
            "from ..content import quality as _q\n",
            "from chanceblog_desktop.content import quality\n",
            "from chanceblog_desktop.content.quality import assess\n",
            "from .quality import assess\n",
            "import chanceblog_desktop.content.quality as q\n",
            "def f():\n    from ..content import quality\n    return quality\n",
        )
        misses = (
            '"""content/quality.py 를 설명하는 독스트링."""\nvalue = 1\n',
            "# from ..content import quality 주석\nvalue = 1\n",
            "from ..content import quality_rules as rules\n",
            "from .quality_text import summarize\n",
            "quality = 1\nvalue = quality\n",
            "value = 'from . import quality 가 글자로만 든 문장'\n",
        )
        for source in hits:
            with self.subTest(hit=source.splitlines()[0]):
                self.assertTrue(imports_quality(source), source)
        for source in misses:
            with self.subTest(miss=source.splitlines()[0]):
                self.assertFalse(imports_quality(source), source)


# ---- 접속 틀(AI-2a)이 앱에 들어온 뒤의 문서 사실(12f) — '켜기 전에는 앱에 그 길이 없다·없다' 를 사실로 바로잡는다 ----------------------------------------------
# M160(AI-0)의 확정 행 D-1100 ⑨·D-1109 ④ 와 문서 세 곳(AI_REQUEST 1절 끝 줄·9절 끝 줄, ARCHITECTURE §7)은 '켜기 전에는 앱에 (그·이) 길이 없다·앱에 없다' 고 적었다. AI-2a 가 접속 틀(접속 용도 `ai_assist`·열째 스위치
# `NET_AI_ASSIST`·Gemini 한도 장부)을 꺼진 채 앱에 더한 뒤에는 그 말이 접속 틀까지 없다는 뜻으로 읽혀 사실이 아니다. 문서 세 곳은 `FRAME_SENTENCE` 로 바로잡고, 확정 행의 결정 칸은 한 글자도 고치지 않은 채 D-1110 ⑧ 이 덮으며
# (D-1116 ⑦ 이 D-1107 ⑤ 를 덮은 방식), 읽는 이를 D-1110 ⑧ 로 보내는 안내는 두 확정 행의 상태 칸에만 둔다
NO_ROAD_OLD = re.compile(r"켜기 전(?:에는|엔|까지는|까지)\s*앱(?:에는|에서|에|엔)\s*(?:(?:그|이|직접 호출)\s*)?(?:길이\s*)?없")       # 옛 거짓 문장의 꼴 — 확정 원문 둘과 그것을 덮는 D-1110 ⑧ 밖에는 없어야 한다(WIP13 Q-6: 철자 변형 '켜기 전까지는'·'앱에서' 도 건다)
OLD_NO_ROAD_D1100 = "켜기 전에는 앱에 이 길이 없다"                                                    # D-1100 ⑨ 의 확정 원문 한 구절 — 덮는 말이 같은 글자로 따와 적는다
OLD_NO_ROAD_D1109 = "켜기 전에는 앱에 없다"                                                            # D-1109 ④ 의 확정 원문 한 구절
# 12g 가 D-1110 ⑧·두 확정 행의 상태 칸·ARCHITECTURE §7 에 더한 읽는 법 — 'AI-0 글의 말을 어떻게 읽는가' 만 말하고 확정 행의 결정 칸은 고치지 않는다(S6-2, 후보 X9 와 견줘 12f 에 없던 것)
COPY_FLOW_READING = "복사 방식의 흐름이 그것들을 새로 쓰지 않는다는 뜻이라 덮지 않고 그대로 읽는다"          # D-1110 ⑧ — 'AI-0 글의 새 접속·새 키·새 스위치 없음' 은 복사 방식 흐름의 말이다
TIME_SCOPE = "이 행의 시점(구현 갈래 AI-2a)의 사실이다"                                          # D-1110 ⑧ — '그것을 부르는 코드·화면은 없다' 는 이 행이 쓰인 때의 사실이라 AI-2b 가 병합돼도 이 행은 그대로 둔다
NO_CALLER_QUOTE = "위의 '그것을 부르는 코드·화면은 없다' 는 " + TIME_SCOPE                  # D-1110 ⑧ 의 둘째 자리 — 인용한 말과 시점 한정이 한 문장이다(첫째 자리와 따로 뒤집혀도 잡는다, WIP13 S7-2)
STATUS_READING = "켜기 전에는 앱이 AI 에게 실제로 부탁하는 일이 없다는 뜻이고 접속 틀은 구현 갈래 AI-2a 가 꺼진 채 앱에 더했다"      # D-1100·D-1109 상태 칸 — 안내가 가리키는 뜻을 상태 칸에서 바로 읽게 한다
ARCH_COPY_READING = "위의 '새 접속·새 키·새 스위치 없음' 은 복사 방식의 흐름이 그것들을 새로 쓰지 않는다는 뜻이다"      # ARCHITECTURE §7 다섯째 용도 줄 끝
D1110_OVERRIDE_HEAD = "⑧ D-1100 ⑨ 와 D-1109 ④ 의 '앱에 없다' 를 덮는다"
# WIP13(S7-2): 옛 단언은 '접속 틀(`ai_assist`)은 꺼진 채 이미 있고' 와 '그것을 부르는 코드·화면은 없다' 를 따로 봐서, 둘째 구절이 ⑧ 에 두 번 있는 탓에 첫 자리만 '있다' 로 뒤집어도 몰랐다 — 한 부분 문자열로 합쳤다(합친 줄은 옛 둘을 모두 포함한다)
D1110_OVERRIDE_PARTS = (OLD_NO_ROAD_D1100, OLD_NO_ROAD_D1109, "이 행이 덮으며", NO_ASKING, "접속 틀(`ai_assist`)은 꺼진 채 이미 있고(이 행) 그것을 부르는 코드·화면은 없다", "만들고 시험하는 데까지", COPY_FLOW_READING, TIME_SCOPE, NO_CALLER_QUOTE)
D1100_STATUS_NOTE = "⑨ 의 '켜기 전에는 앱에 이 길이 없다' 는 D-1110 ⑧ 이 덮는다"                     # 두 확정 행의 상태 칸에 붙인 말 — 결정 칸은 고치지 않으므로 읽는 이를 D-1110 ⑧ 로 보내는 길은 상태 칸에 둔다
D1109_STATUS_NOTE = "④ 의 '켜기 전에는 앱에 없다' 는 D-1110 ⑧ 이 덮는다"
# WIP13(Q-6): 걸이가 철자 변형('켜기 전까지는 앱에 이 길이 없다'·'켜기 전에는 앱에서 그 길이 없다')을 지나치던 틈을 넓혔다 — 걸려야 하는 꼴과 지나가야 하는 참인 문장을 따로 본다(문서·결정 행 말뭉치의 새 걸림은 0 이었다)
NO_ROAD_OLD_CAUGHT = (
    OLD_NO_ROAD_D1100, OLD_NO_ROAD_D1109, "켜기 전엔 앱엔 그 길이 없다", "켜기 전엔 앱에서 직접 호출 길이 없다",
    "켜기 전까지는 앱에 이 길이 없다", "켜기 전까지 앱에 없다", "켜기 전에는 앱에서 그 길이 없다",
)
NO_ROAD_OLD_TRUE = (FRAME_SENTENCE, STATUS_READING, "켜기 전까지는 앱에 접속 틀이 있다", "켜기 전에는 앱에서 접속 틀을 쓴다")
# 확정 행의 결정 칸(칸 번호 2)의 sha256 — D-1100–D-1109 는 M160(1f88178)이 확정한 글 그대로, D-1116 은 AI-4 가 병합될 때의 글 그대로다. 한 글자도 고치지 않는다(표 머리 규칙 '바꾸려면 새 행으로 덮는다(지우지 않는다)').
# D-1116 은 AI-4 갈래의 행이라 그 갈래가 결정 칸을 고치면 이 값도 함께 고친다
CONFIRMED_DECISION_CELL_SHA256 = {
    "D-1100": "5bbdff0b7e74c765e88a3caa5dc324f8fdae363412c214a38bb867de3e6f3a03",
    "D-1101": "e70497119fe040b2e49343ffd6f09d1e17d3132d59d5d84b62b61aac694524da",
    "D-1102": "c5c4c81f44efd2bf56df5fdee556774848bbd9cd0f6e77d14bcad7211ac8829b",
    "D-1103": "87681e747de059e0b09e17556028b0d8f775791a3c653c512b3199d634f96df8",
    "D-1104": "5da8ee31ef448d6286aa301438355574ddb70a9255eb4e00ab750a663b0bedc5",
    "D-1105": "d48359e1165087246b9cec8c7afb57e8b4295210b68e1b9d141a211ea13f5457",
    "D-1106": "d7cdf8780378568da169d4efe3dd733aef5a9bbac8a2b2e7413329ea32119522",
    "D-1107": "4a9c3e2c989ec7c619f3efb253e60cf9c8a6bc176d1f7f2eb2e85e2d58497a3b",
    "D-1108": "a5a76c4ceadef306e7bb6e1609d5210200ba94755a5b22241eb7f2788f58ba6d",
    "D-1109": "9ce00e689dccab03ecbb45f5fe611830c90fb71e449275b484de4e4ca3601167",
    "D-1116": "653e7f69a7175fef3ebad6d00d8bbeb1911889f4d13a4774e6cac071b889a84d",
}
# ---- '그 틀을 부르는 코드·화면은 없다' 를 소스에 묶는 경보(12g — 안전 검증 S 의 S6-2 제안) ----------------------------------------------------------------------------------
# 문서 세 곳(`FRAME_SENTENCE`)은 접속 틀(접속 용도 `ai_assist`·스위치 `NET_AI_ASSIST`)이 꺼진 채 있고 그것을 부르는 코드·화면은 없다고 말한다. 부르는 코드를 만드는 갈래(AI-2b)가 병합되면 그 말이 거짓이 되므로 소스를 훑어
# 흔적 — ① 접속 틀의 이름을 코드로 쓰는 새 파일 ② `NET_AI_ASSIST` 에 False 가 아닌 값을 정하는 곳 ③ 목록 안 앱 소스가 접속을 여는 부품을 가져옴 — 이 생기면 빨개지게 하고, 그때는 같은 문장 세 곳이 사실대로 고쳐져 있어야 초록이다
# (문서와 소스를 함께 고치게 하는 경보 — AI-4 의 `NOT_CONNECTED_CLAIMS` 와 같은 방식). 이름은 낱말 `ai_assist` 로 알아보고(네이버 꾸밈 인자 `ai_assisted` 는 다른 낱말이다) 문법 나무로 센다 — 독스트링·주석은 세지 않는다.
FRAME_WORD = re.compile(r"(?i)(?<![a-z0-9])ai_assist(?![a-z0-9])")
FRAME_ROOTS = ("src/chanceblog_desktop", "packaging", "scripts", "ocr_addon")                      # 훑는 곳 — 앱 소스·패키징·스크립트·OCR 부속(시험과 vendor 는 아니다)
FRAME_SWITCH = "NET_AI_ASSIST"
# 접속 틀의 이름을 코드로 써도 되는 파일 전부(12g 때 소스를 훑어 센 것) — 모두 정의·표·표시이고 AI 를 부르는 코드·화면이 아니다. 안전 검증 S 가 글자로 훑어 든 허용 8곳과 둘이 다르다: `net/client.py` 는 이름을 코드로 쓰지 않아(주석에만
# 'AI 보조' 가 있다) 넣지 않았고(쓰기 시작하면 빨개진다), 스위치를 정하는 `capabilities.py` 를 더했다. 새 파일이 이름을 쓰면 시험이 빨개진다 — 정의·표·표시만 하는 파일이면 이 목록에 이유와 함께 더하고, 접속 틀을 부르는 코드이면 목록에 더하지 말고 문서 문장(`NO_CALLER_CLAIMS` 의 세 곳)을 사실대로 고친다
# (그러면 이 시험은 '그 문장이 되살아나면 빨강' 으로 남는다)
FRAME_FILES = {
    "src/chanceblog_desktop/capabilities.py": "스위치 `NET_AI_ASSIST`(True, D-1179)·읽는 함수·관문(`require_net`)의 용도 표",
    "src/chanceblog_desktop/service/connection_tests.py": "연결 시험 실제 함수 — 고정 문장 하나로만 부른다(D-1179, 글 문장 없음)",
    "src/chanceblog_desktop/service/external.py": "어댑터 종류 이름표(`ai_assist`) — 연결 시험이 쓴다(D-1179)",
    "src/chanceblog_desktop/service/wiring.py": "켜진 스위치의 어댑터 공장 등록 — 연결 시험용(D-1179)",
    "src/chanceblog_desktop/net/endpoints.py": "접속 용도 표의 한 줄(호스트 한 곳·길 하나·한도)과 그 상수",
    "src/chanceblog_desktop/service/connections.py": "키를 보관하고 한도를 세는 용도 한 줄(`Purpose`)",
    "src/chanceblog_desktop/ui/core/open_state.py": "'열린 스위치' 카드가 스위치 상태를 읽어 보여 준다(읽기만 한다)",
    "src/chanceblog_desktop/ui/core/services.py": "키 연결 화면의 용도·제공자 표(키를 보관·표시하는 등록부)",
    "src/chanceblog_desktop/ui/core/text.py": "화면 글(용도 설명·열린 스위치 이름)",
    "src/chanceblog_desktop/ui/core/api_cards.py": "API 카드 제공처 표의 용도 이름 한 줄(키 보관·표시만, AI 직접 호출은 켜지 않는다 — 결정 D-1158)",
    "src/chanceblog_desktop/ui/core/api_card_text.py": "API 카드 화면 글의 제공처 이름표 키(표시만)",
    "src/chanceblog_desktop/ui/core/updates.py": "버전·업데이트 한눈 카드가 열린 기능 이름(`ai_assist`)을 표시용으로 본다(결정 D-1203 — 부르지 않는다)",
    "src/chanceblog_desktop/ui/core/update_text.py": "같은 카드의 기능 이름표 열쇠(`upd_feat_ai_assist`) — 표시용 글(결정 D-1203)",
    "packaging/pkgcommon.py": "릴리스 검사가 스위치 이름 열 개를 아는 목록(`GATE_CONSTANTS`)",
    "scripts/ui_capture.py": "화면 사진 찍기 스크립트의 가짜 키·가짜 사용량(화면에 보이는 모양)",
}
# '그것을 부르는 코드·화면은 없다' 고 때를 가리지 않고(현재형으로) 말하는 문장 — 부르는 흔적이 소스에 생기면 거짓이 된다(글자 그대로). D-1110 ⑧ 과 D-1112 ③ 은 '이 행의 시점·이 갈래에는' 으로 한정돼 있어 여기에 없다
NO_CALLER_CLAIMS = (
    ("docs/AI_REQUEST.md", "연결 시험까지만 열렸고(D-1179) " + FRAME_SENTENCE),
    ("docs/AI_REQUEST.md", "구현 갈래 AI-2 가 정했다 — " + FRAME_SENTENCE),
    ("docs/ARCHITECTURE.md", "그 길은 별도 확인 072 가 다루며 " + FRAME_SENTENCE),
)
# 찾는 함수가 소리 없이 죽지 않게 — 걸려야 하는 소스와 지나가야 하는 소스(시험이 먼저 본다)
FRAME_MENTION_HITS = (
    'purpose = "ai_assist"\n',
    'client.request("ai_assist", body)\n',
    "from .capabilities import NET_AI_ASSIST\n",
    "from . import ai_assist\n",
    "from .service.ai_assist import ask\n",
    "import chanceblog_desktop.service.ai_assist as helper\n",
    "if capabilities.net_ai_assist_enabled():\n    pass\n",
    "def ask_ai_assist():\n    return 1\n",
    "request(purpose=AI_ASSIST_PURPOSE)\n",
    "request(ai_assist=1)\n",
    "value = getattr(module, 'ai_assist')\n",
    "url = f'{host}/ai_assist'\n",
    "def run(ai_assist=None):\n    return 1\n",
    "async def ask_ai_assist():\n    return 1\n",
    "class ai_assist_gate:\n    value = 1\n",
)
FRAME_MENTION_MISSES = (
    '"""ai_assist 를 설명하는 독스트링."""\nvalue = 1\n',
    "def f():\n    '''ai_assist 설명'''\n    return 1\n",
    "class A:\n    '''NET_AI_ASSIST'''\n    value = 1\n",
    "# ai_assist 주석\nvalue = 1\n",
    "value = x  # NET_AI_ASSIST 가 주석으로만 든다\n",
    "build(ai_assisted=options.ai_assisted)\n",
    "ai_assisted = True\nai_assistance = 2\n",
    "label = 'AI 보조(선택)'\n",
    "myai_assist = 1\n",
)
# `NET_AI_ASSIST` 에 False 가 아닌 값을 정하는(또는 값을 알 수 없게 정하는) 소스 / 정직한 소스
SWITCH_NON_FALSE = (
    "NET_AI_ASSIST = True\n",
    "NET_AI_ASSIST = bool(1)\n",
    "NET_AI_ASSIST: bool = True\n",
    "NET_AI_ASSIST |= True\n",
    "capabilities.NET_AI_ASSIST = True\n",
    "setattr(capabilities, 'NET_AI_ASSIST', True)\n",
    "globals()['NET_AI_ASSIST'] = True\n",
    "vars(capabilities)['NET_AI_ASSIST'] = flag\n",
    "def f():\n    global NET_AI_ASSIST\n    NET_AI_ASSIST = False\n",
    "(NET_AI_ASSIST := True)\n",
    "NET_AI_ASSIST, other = True, 1\n",
    "update(NET_AI_ASSIST=True)\n",
    "for NET_AI_ASSIST in (True,):\n    pass\n",
    "with opened() as NET_AI_ASSIST:\n    pass\n",
    "import something as NET_AI_ASSIST\n",
    "capabilities.NET_AI_ASSIST += 1\n",
    "capabilities.NET_AI_ASSIST, other = True, 1\n",
    "*capabilities.NET_AI_ASSIST, other = (1, 2)\n",
)
SWITCH_FINE = (
    "NET_AI_ASSIST = False\n",
    "NET_AI_ASSIST: bool = False  # 꺼진 채\n",
    "if NET_AI_ASSIST is True:\n    pass\n",
    "value = capabilities.NET_AI_ASSIST\n",
    "setattr(capabilities, 'NET_AI_ASSIST', False)\n",
    "NET_AI_ASSISTED = True\n",
    '"""NET_AI_ASSIST = True 는 독스트링."""\nvalue = 1\n',
    "# NET_AI_ASSIST = True\nvalue = 1\n",
    "SWITCH_NAMES = ('EXTERNAL_WRITE', 'NET_AI_ASSIST')\n",
    "def net_ai_assist_enabled():\n    return NET_AI_ASSIST is True\n",
    "(NET_AI_ASSIST := False)\n",
)
# 접속을 여는 부품 — 목록의 앱 소스가 이것을 가져오면 부르는 코드가 생긴 것이다(`urllib.parse` 는 주소를 만들 뿐이라 센 것이 아니다)
NETWORK_IMPORT = re.compile(r"(?:^|\.)(?:socket|ssl|http|subprocess|webbrowser|client|NetClient)(?:\.|$)|(?:^|\.)urllib\.request(?:\.|$)")


def sha256_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def decision_cell(number):
    """행의 결정 칸(칸 번호 2) — 상태 칸이 아니다."""
    return row(number).split(" | ")[2]


def imported_names(source):
    """소스가 가져오는 모듈·이름을 점으로 이어 낸 목록 — `import a.b` 는 'a.b', `from a import b` 는 'a.b', `from .a import b` 는 '.a.b'."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            found += [(base + "." + alias.name) if base and not base.endswith(".") else base + alias.name for alias in node.names]
    return found


def frame_mentions(source):
    """소스에서 접속 틀(`ai_assist`)의 이름을 코드로 쓰는 자리 — [(줄, 종류)]. 파이썬 문법 나무로 본다: 이름·속성·키워드 인자·정의 이름·가져오기·독스트링이 아닌 문자열 상수가 낱말 `ai_assist` 를 담으면 센다
    (`NET_AI_ASSIST`·`net_ai_assist_enabled`·`KIND_AI_ASSIST`·`purpose_ai_assist` 도 그 낱말이 든다). 독스트링·주석과 `ai_assisted` 같은 다른 낱말은 세지 않는다.
    알려진 한계 — 정적 훑기라 계산해 만든 이름(문자열 더하기·조각 이어 붙이기)은 못 본다."""
    tree = ast.parse(source)
    skipped = _docstring_ids(tree)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            texts = (node.id,)
        elif isinstance(node, ast.Attribute):
            texts = (node.attr,)
        elif isinstance(node, (ast.keyword, ast.arg)):
            texts = (node.arg or "",)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            texts = (node.name,)
        elif isinstance(node, ast.alias):
            texts = (node.name, node.asname or "")
        elif isinstance(node, ast.ImportFrom):
            texts = (node.module or "",)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skipped:
            texts = (node.value,)
        else:
            continue
        if any(FRAME_WORD.search(text) for text in texts):
            found.add((getattr(node, "lineno", 0), type(node).__name__))
    return sorted(found)


def switch_assignments(source, name=FRAME_SWITCH):
    """소스에서 스위치 `name` 에 값을 정하는 자리 — [(줄, 값이 글자 그대로 `False` 인가)]. 대입·주석 달린 대입·덧붙여 대입·`:=`·`global`·`setattr(…, '이름', 값)`·`globals()['이름'] = 값`·`호출(이름=값)`·
    `for`·`with`·`import … as` 의 대상으로 쓰는 것까지 센다 — `False` 가 아닌 값을 정하는 곳은 스위치를 켜는 길이다. 읽는 자리(`NET_AI_ASSIST is True`)와 이름 목록·독스트링·주석은 세지 않는다."""
    tree = ast.parse(source)

    def is_false(value):
        return isinstance(value, ast.Constant) and value.value is False

    def names_it(target):
        if isinstance(target, ast.Name):
            return target.id == name
        if isinstance(target, ast.Attribute):
            return target.attr == name
        if isinstance(target, ast.Subscript):
            return isinstance(target.slice, ast.Constant) and target.slice.value == name
        if isinstance(target, (ast.Tuple, ast.List)):
            return any(names_it(item) for item in target.elts)
        if isinstance(target, ast.Starred):
            return names_it(target.value)
        return False

    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if names_it(target):
                    found.append((node.lineno, is_false(node.value) and isinstance(target, (ast.Name, ast.Attribute, ast.Subscript))))
        elif isinstance(node, ast.AnnAssign):
            if node.value is not None and names_it(node.target):
                found.append((node.lineno, is_false(node.value)))
        elif isinstance(node, ast.AugAssign):
            if names_it(node.target):
                found.append((node.lineno, False))
        elif isinstance(node, ast.NamedExpr):
            if names_it(node.target):
                found.append((node.lineno, is_false(node.value)))
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            if name in node.names:
                found.append((node.lineno, False))
        elif isinstance(node, ast.alias):
            if node.asname == name:
                found.append((getattr(node, "lineno", 0), False))
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "setattr" and len(node.args) >= 3 and isinstance(node.args[1], ast.Constant) and node.args[1].value == name:
                found.append((node.lineno, is_false(node.args[2])))
            for keyword in node.keywords:
                if keyword.arg == name:
                    found.append((node.lineno, is_false(keyword.value)))
    covered = {line for line, _ in found}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id == name and node.lineno not in covered:
            found.append((node.lineno, False))                      # `for`·`with` 의 대상 같은 위에서 못 센 자리 — 값을 알 수 없으니 켜는 길로 본다
    return sorted(found)


@lru_cache(maxsize=None)
def frame_scan(root=ROOT):
    """앱 소스·패키징·스크립트·OCR 부속(`FRAME_ROOTS`)을 훑는다 — ({경로: [(줄, 종류)]}, [(경로, 줄)]). 앞은 접속 틀의 이름을 코드로 쓰는 파일, 뒤는 `NET_AI_ASSIST` 에 False 가 아닌 값을 정하는 곳이다(경로는 뿌리 기준 — 기본 뿌리는 이 저장소다. 시험이 임시 폴더의 합성 나무를 넣어 이 훑기 자신이 소리 없이 죽지 않는지 본다, WIP13 Q-1)."""
    users, bad = {}, []
    for part in FRAME_ROOTS:
        base = root / part
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            text = path.read_text(encoding="utf-8", errors="replace")
            rel = path.relative_to(root).as_posix()
            if FRAME_WORD.search(text):
                hits = frame_mentions(text)
                if hits:
                    users[rel] = hits
            if FRAME_SWITCH in text:
                bad += [(rel, line) for line, ok in switch_assignments(text) if not ok]
    return users, bad


def frame_callers(root=ROOT):
    """부르는 코드의 흔적 — 고칠 글에 그대로 쓸 풀이의 묶음(흔적이 없으면 빈 묶음). 뿌리 `root` 의 기본값은 이 저장소다(WIP13 Q-1 — 합성 나무로 세 가지 흔적이 따로 울리는지 본다)."""
    users, bad = frame_scan(root)
    found = [f"{rel}:{hits[0][0]} 이(가) 접속 틀의 이름을 코드로 쓴다(허용 목록 밖)" for rel, hits in sorted(users.items()) if rel not in FRAME_FILES]
    found += [f"{rel}:{line} 이(가) `{FRAME_SWITCH}` 에 False 가 아닌 값을 정한다" for rel, line in sorted(bad)]
    for rel in sorted(FRAME_FILES):
        if rel.startswith("src/"):
            found += [f"{rel} 이(가) 접속을 여는 부품 `{name}` 을 가져온다" for name in imported_names((root / rel).read_text(encoding="utf-8")) if NETWORK_IMPORT.search(name)]
    return tuple(found)


# ---- 경보 자신의 시험(WIP13 Q-1·Q-3) — 임시 폴더의 합성 나무 ----------------------------------------------------------------------------------------------------------
# 경보의 집계(`frame_scan`·`frame_callers`)와 ③ 가져오기 검사(`NETWORK_IMPORT`·`imported_names`)는 부르는 코드가 없는 이 나무 한 곳만 보면 한 가지씩 꺼도 초록이다 — 부르는 코드를 만드는 갈래(AI-2b)가 병합되는 날 이미 꺼져 있었을 수 있다
# (시험 Q 의 변이 FC1·FC2·FC3·FC4·FC5·FC7·FC8·FC9·FC12 가 모두 초록으로 살았다). 그래서 시스템 임시 폴더에 합성 나무를 만들어(허용 목록의 파일 여덟 곳은 얌전한 한 줄로 모두 두고 표본만 덮어쓴다) 세 가지 흔적이 따로 울리는지 보고,
# D-1112 ⑦ ㉣ 이 '못 본다' 고 적은 꼴이 정말 조용한지 본다. `frame_scan`·`frame_callers` 의 뿌리 인자 기본값은 이 저장소 그대로라 이 나무를 보는 시험은 달라지지 않는다.
FRAME_QUIET = "VALUE = 1\n"                                                          # 얌전한 소스 — 낱말도 스위치도 접속 부품도 없다
FRAME_SPOKEN = "purpose = ask_ai_assist()\n"                                         # 접속 틀의 이름을 코드로 쓴 소스(허용 목록 밖이면 울린다)
ALLOWED_APP = "src/chanceblog_desktop/capabilities.py"                               # 허용 목록의 앱 소스 하나 — ③ 가져오기 검사의 대상이다
ALLOWED_NOT_APP = ("packaging/pkgcommon.py", "scripts/ui_capture.py")                # 허용 목록의 앱 소스가 아닌 둘 — ③ 검사의 대상이 아니다(알려진 한계)
NEW_CALLER_FILES = (                                                                 # 목록 밖 새 파일 — 훑는 네 곳마다 하나와 깊은 하위 폴더 하나
    "src/chanceblog_desktop/zz_new_caller.py", "src/chanceblog_desktop/deeper/than/zz_new_caller.py", "packaging/zz_new_caller.py", "scripts/zz_new_caller.py", "ocr_addon/zz_new_caller.py",
)
NEW_CALLER_SOURCES = (                                                               # (이름, 소스) — 이름을 글자 상수로 쓴 우회: 허용 목록 밖 파일에서는 이름 사용으로 걸린다(허용 파일 안에서는 못 본다 — D-1112 ⑦ ㉣)
    ("`exec` 의 글자 상수", 'exec("NET_AI_ASSIST = True")\n'),
    ("`__dict__.update` 의 글자 키", 'import sys\nsys.modules[__name__].__dict__.update({"NET_AI_ASSIST": True})\n'),
)
FRAME_TREE_FINE = {                                                                  # 정상 나무 — 이름은 허용 파일에서만 코드로 쓰이고 스위치는 False 이며 접속 부품은 없다
    ALLOWED_APP: "NET_AI_ASSIST = False\nimport urllib.parse\nfrom . import net\n",
    "src/chanceblog_desktop/net/endpoints.py": 'PURPOSES = {"ai_assist": 1}\n',
    "src/chanceblog_desktop/zz_quiet.py": '"""ai_assist 는 독스트링에만 있다."""\n# NET_AI_ASSIST 는 주석에만 있다\nai_assisted = True\n',
    "tests/zz_outside_the_roots.py": "ai_assist = 1\n",
}
NETWORK_IMPORT_SAMPLES = (                                                           # (소스, 알려야 할 이름) — 허용 앱 소스가 접속을 여는 부품을 가져오는 모양, `NETWORK_IMPORT` 의 이름 하나씩
    ("import socket\n", "socket"), ("import ssl\n", "ssl"), ("import http.client\n", "http.client"), ("from http import client\n", "http.client"), ("import http.server\n", "http.server"), ("import subprocess\n", "subprocess"), ("import webbrowser\n", "webbrowser"),
    ("from . import client\n", ".client"), ("from .wire import NetClient\n", ".wire.NetClient"), ("from .net.client import NetClient\n", ".net.client.NetClient"),
    ("import urllib.request\n", "urllib.request"), ("from urllib import request\n", "urllib.request"), ("from urllib.request import urlopen\n", "urllib.request.urlopen"),
)
FRAME_KINDS = (("이름을 코드로 쓴다", "name"), ("False 가 아닌 값을 정한다", "switch"), ("접속을 여는 부품", "import"))      # 풀이 한 줄이 어느 가지에서 왔는지 — 이름 사용·False 아닌 값·접속 부품 가져오기
FRAME_BLIND_IN_ALLOWED_APP = (                                                       # (이름, 소스) — 허용 앱 소스 안에 있어도 경보가 못 보는 꼴(D-1112 ⑦ ㉣)
    # 스위치를 정하는 표본은 낱말 `NET_AI_ASSIST` 를 글자로 담는다 — 안 담으면 훑기의 원문 걸러내기(`FRAME_SWITCH in text`)가 파일을 건너뛰어, 한계가 '대입 훑기가 못 본다' 가 아니라 '걸러내기에서 빠진다' 가 된다
    ("주입된 client 로 부르는 함수", 'def ask(client, body):\n    return client.request("ai_assist", body)\n'),
    ("`__dict__.update` 로 스위치를 정함", 'import sys\nsys.modules[__name__].__dict__.update({"NET_AI_ASSIST": True})\n'),
    ("`exec` 로 스위치를 정함", 'exec("NET_AI_ASSIST = True")\n'),
    ("이름이 변수인 `setattr` 로 스위치를 정함", "NET_AI_ASSIST = False\n\n\ndef switch_to(module, name):\n    setattr(module, name, True)\n"),
    ("서드파티 `requests`", "import requests\n"), ("서드파티 `httpx`", "import httpx\n"), ("표준 `asyncio`", "import asyncio\n"), ("표준 `ftplib`", "import ftplib\n"), ("표준 `smtplib`", "import smtplib\n"),
    ("`import importlib` 뒤 `import_module`", "import importlib\nmodule = importlib.import_module(path)\n"), ("`from importlib import import_module`", "from importlib import import_module\n"),
    ("`from … import net`", "from . import net\n"), ("`import urllib` 만 하고 `urllib.request.urlopen`", "import urllib\nurllib.request.urlopen(url)\n"), ("별 가져오기", "from .service.writer import *\n"),
)
FRAME_BLIND_NEW_FILES = (                                                            # (이름, 경로, 소스) — 허용 목록 밖 새 파일이 써도 경보가 못 보는 꼴
    ("더하기로 만든 이름", "src/chanceblog_desktop/zz_new.py", 'purpose = "ai_" + "assist"\n'),
    ("`join` 으로 만든 이름", "src/chanceblog_desktop/zz_new.py", 'purpose = "".join(("ai", "_", "assist"))\n'),
    ("f 문자열로 나눈 이름", "src/chanceblog_desktop/zz_new.py", 'kind = "assist"\npurpose = f"ai_{kind}"\n'),
    ("붙은 글자 상수", "src/chanceblog_desktop/zz_new.py", 'purpose = "ai_" "assist"\n'),
    ("밑줄 없이 붙여 쓴 클래스 이름", "src/chanceblog_desktop/zz_new.py", "class AiAssistClient:\n    pass\n\n\nclient = AiAssistClient()\n"),
    ("낱말 없이 접속 부품을 쓰는 새 파일", "src/chanceblog_desktop/assist/zz_new.py", "from ..net.client import NetClient\n\nclient = NetClient()\n"),
    ("`.pyw` 파일", "scripts/zz_new.pyw", "ai_assist = 1\n"),
    ("훑는 네 곳 밖의 새 폴더", "tools/zz_new.py", "ai_assist = 1\n"),
    ("시험 폴더", "tests/zz_new.py", "ai_assist = 1\n"),
)


@contextlib.contextmanager
def frame_tree(files):
    """임시 폴더(시스템 임시)에 합성 나무를 만들어 그 뿌리를 낸다 — 허용 목록(`FRAME_FILES`)의 파일은 모두 얌전한 한 줄로 만들고 `files`({경로: 소스})가 그 위에 쓴다. 나올 때 폴더를 지우고 훑기의 묵은 결과도 버린다."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as holder:                  # 윈도의 검사 프로그램이 파일을 잡고 있어 지우기가 늦어도 시험이 빨개지지 않게 한다
        base = Path(holder)
        for rel, source in {**dict.fromkeys(FRAME_FILES, FRAME_QUIET), **files}.items():
            path = base / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        frame_scan.cache_clear()
        try:
            yield base
        finally:
            frame_scan.cache_clear()


def frame_kinds(found):
    """`frame_callers` 풀이의 묶음이 어느 가지에서 왔는지 — 이름 사용(name)·False 아닌 값(switch)·접속 부품 가져오기(import) 중 풀이마다 하나, 정렬해서."""
    return sorted(kind for message in found for needle, kind in FRAME_KINDS if needle in message)


class ConnectionFrameDocsTest(unittest.TestCase):
    """접속 틀(AI-2a)이 앱에 들어온 뒤 — M160(AI-0)이 적은 '켜기 전에는 앱에 그 길이 없다·없다' 는 접속 틀까지 없다는 말로 읽혀 사실이 아니게 됐다(12f). 문서 문장은 사실로 고치고(`FRAME_SENTENCE` 세 곳),
    확정 행(D-1100 ⑨·D-1109 ④)의 글자는 고치지 않고 D-1110 ⑧ 이 덮으며, 그 말이 가리키는 소스 사실(접속 틀은 꺼진 채 있고 부르는 코드·화면은 없다)을 소스를 읽어 확인한다.
    접속 틀 자신의 사실 — 접속 용도 표의 한 줄·요청 바이트·스위치가 꺼져 있으면 접속 함수를 하나도 부르지 않음 — 은 tests/test_net_ai_assist_endpoint.py 가 호출해서 본다(여기서는 그 시험이 있는지만 본다). 소스에 접속 틀을 부르는 흔적이 생기는지는 `test_the_no_caller_sentences_hold_exactly_while_no_source_calls_the_connection_frame` 이 본다(12g)."""

    def test_d1110_overrides_the_no_road_sentences_in_its_own_row_and_the_confirmed_decision_cells_stay_byte_for_byte(self):
        decisions = read("docs/DECISIONS.md")
        self.assertIn("바꾸려면 새 행으로 덮는다(지우지 않는다)", decisions)
        for number, digest in CONFIRMED_DECISION_CELL_SHA256.items():
            with self.subTest(row=number):
                self.assertEqual(sha256_of(decision_cell(number)), digest, f"docs/DECISIONS.md:{row_line(number)} {number} 의 결정 칸이 확정 원문과 다르다 — 확정 행의 결정 칸은 한 글자도 고치지 않는다. 덮는 말은 새 행(D-1110 ⑧)에 적고 안내는 상태 칸에만 둔다")
        self.assertIn(OLD_NO_ROAD_D1100, segment("D-1100", "⑨"), "D-1100 ⑨ 에서 덮을 말이 사라졌다 — 확정 원문이라 그대로여야 한다(이 시험의 값도 확정 원문과 맞춘다)")
        self.assertIn(OLD_NO_ROAD_D1109, segment("D-1109", "④"), "D-1109 ④ 에서 덮을 말이 사라졌다 — 확정 원문이라 그대로여야 한다(이 시험의 값도 확정 원문과 맞춘다)")
        where = f"docs/DECISIONS.md:{row_line('D-1110')} D-1110"
        self.assertEqual(decisions.count(D1110_OVERRIDE_HEAD), 1, f"'{D1110_OVERRIDE_HEAD}' 칸은 D-1110 에 한 번만 있어야 한다 — 확정 행 D-1100 ⑨·D-1109 ④ 를 새 번호 없이 D-1110 이 덮는다")
        decision = decision_cell("D-1110")
        self.assertIn(D1110_OVERRIDE_HEAD, decision, f"{where}: 덮는 말은 D-1110 의 결정 칸에 있어야 한다 — 확정 행의 결정 칸 안이나 상태 칸이 아니다")
        piece = decision[decision.index(D1110_OVERRIDE_HEAD):]
        for part in D1110_OVERRIDE_PARTS:
            with self.subTest(part=part):
                self.assertIn(part, piece, f"{where} ⑧: '{part}' 이 없다 — 옛 문장을 같은 글자로 따와 '이 행이 덮으며' 라고 적고 접속 틀은 꺼진 채 있고 부르는 코드·화면은 없다고 말해야 한다")
        for number, note in (("D-1100", D1100_STATUS_NOTE), ("D-1109", D1109_STATUS_NOTE)):
            with self.subTest(status=number):
                self.assertIn(note, status_of(row(number)), f"docs/DECISIONS.md:{row_line(number)} {number} 상태 칸에 '{note}' 가 없다 — 확정 행의 결정 칸은 고치지 않으므로 읽는 이를 D-1110 ⑧ 로 보내는 말은 상태 칸에 둔다")
                self.assertIn(STATUS_READING, status_of(row(number)), f"docs/DECISIONS.md:{row_line(number)} {number} 상태 칸에 안내가 가리키는 뜻('{STATUS_READING[:26]}…')이 없다 — 덮는다는 말만으로는 읽는 이가 D-1110 ⑧ 까지 가야 뜻을 안다(S6-2)")
        holders = sorted(number for number, line in decision_rows()[0].items() if NO_ROAD_OLD.search(line))
        self.assertEqual(holders, ["D-1100", "D-1109", "D-1110"], f"옛 문장의 꼴('켜기 전에는 앱에 …길이 없다·앱에 없다')이 확정 행 둘과 덮는 행(D-1110) 밖에도 있다: {holders} — 접속 틀이 앱에 있으므로 사실이 아니다. FRAME_SENTENCE 꼴로 고친다")

    def test_the_docs_say_the_connection_frame_is_there_but_off_and_nothing_calls_it_and_the_source_agrees(self):
        request = lines_of("docs/AI_REQUEST.md")
        assist = section(read("docs/ARCHITECTURE.md"), ASSIST_HEADING)
        flow_line = next((line for line in request if line.startswith("- 앱이 AI 에게 직접 인터넷으로 부탁하는 길(직접 호출)은 이 문서의 흐름이 아니다.")), "")
        self.assertIn(FRAME_SENTENCE, flow_line, "docs/AI_REQUEST.md 1절 끝 줄이 접속 틀이 있다는 사실을 말하지 않는다 — '켜기 전에는 앱에 그 길이 없다' 로 되돌리지 않는다(FRAME_SENTENCE)")
        self.assertEqual(sum(1 for line in request if line == REQUEST_FAILURE_LINE), 1, "docs/AI_REQUEST.md 9절 끝 줄(실패 문장은 AI-2 가 따로 정한다)이 바뀌었다 — 접속 틀이 있다는 사실을 말하는 문장(FRAME_SENTENCE)으로 둔다")
        self.assertIn(FRAME_SENTENCE, assist, "docs/ARCHITECTURE.md §7 다섯째 용도 줄이 접속 틀이 있다는 사실을 말하지 않는다 — '켜기 전에는 앱에 없다' 로 되돌리지 않는다(FRAME_SENTENCE)")
        self.assertIn(ARCH_COPY_READING, assist, "docs/ARCHITECTURE.md §7 다섯째 용도 줄이 '새 접속·새 키·새 스위치 없음' 이 복사 방식 흐름의 말이라는 것을 말하지 않는다 — 접속 틀이 있는 줄에서 읽는 이가 두 말을 맞서는 것으로 읽는다(S6-2)")
        found = []
        for rel in ["README.md"] + sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "docs").glob("*.md") if path.name != "DECISIONS.md"):
            for number, line in enumerate(lines_of(rel), 1):
                match = NO_ROAD_OLD.search(line)
                if match:
                    found.append(f"{rel}:{number} '{match.group(0)}'")
        self.assertEqual(found, [], f"옛 문장의 꼴이 문서에 있다: {found} — 접속 틀(`ai_assist`)이 꺼진 채 앱에 있으므로 '앱에 없다' 는 사실이 아니다. FRAME_SENTENCE 꼴로 고친다(결정 기록은 위 시험이 행 단위로 본다)")
        # 소스에 접속 틀을 부르는 흔적(이름을 코드로 쓰는 새 파일·스위치에 False 아닌 값·접속을 여는 부품 가져오기)이 생기는지는 아래 `test_the_no_caller_sentences_hold_exactly_…` 가 본다(12g — 12f 에는 앱 소스 다섯 파일만 셌다)
        capabilities = ast.parse((SRC / "capabilities.py").read_text(encoding="utf-8"))
        switch = [node for node in capabilities.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "NET_AI_ASSIST" for target in node.targets)]
        self.assertEqual(len(switch), 1, "capabilities.py 에 `NET_AI_ASSIST` 를 정하는 줄이 정확히 하나여야 한다")
        self.assertTrue(isinstance(switch[0].value, ast.Constant) and switch[0].value.value is True, "`NET_AI_ASSIST` 가 True 가 아니다 — 문서가 연결 시험까지 열렸다고 말한다(D-1179 운영자 지시)")
        endpoints = ast.parse((SRC / "net" / "endpoints.py").read_text(encoding="utf-8"))
        keys = [key.value for node in ast.walk(endpoints) if isinstance(node, ast.Dict) for key in node.keys if isinstance(key, ast.Constant) and isinstance(key.value, str)]
        self.assertEqual(keys.count("ai_assist"), 1, "net/endpoints.py 의 접속 용도 표에 `ai_assist` 한 줄이 있어야 한다 — 문서가 '접속 틀은 이미 있다' 고 말한다")
        probes = read("tests/test_net_ai_assist_endpoint.py")
        for needle in ("def test_the_switch_ships_off", "def test_the_row_is_exactly_the_pinned_one", "def test_with_the_switch_off_no_connection_function_of_any_kind_is_called"):
            with self.subTest(probe=needle):
                self.assertIn(needle, probes, f"접속 틀의 사실(켜진 채 나감·용도 표 한 줄·꺼져 있으면 접속 함수를 하나도 부르지 않음)을 호출로 본 시험 `{needle}` 이 사라졌다(tests/test_net_ai_assist_endpoint.py)")

    def test_the_no_caller_sentences_hold_exactly_while_no_source_calls_the_connection_frame(self):
        """S6-2 의 경보 — 문서 세 곳(`NO_CALLER_CLAIMS`)이 '그것을 부르는 코드·화면은 없다' 고 때를 가리지 않고 말하는 것은 소스에 부르는 흔적이 없는 동안만 사실이다. 흔적 — ① `FRAME_FILES`(정의·표·표시) 밖의 파일이 접속 틀의
        이름을 코드로 씀 ② `NET_AI_ASSIST` 에 False 가 아닌 값을 정함 ③ 목록 안 앱 소스가 접속을 여는 부품을 가져옴 — 이 생기면(AI-2b 병합) 그 문장이 문서에 남아 있는 한 이 시험이 빨개져 고칠 줄을 알려 준다(AI-4 의
        `test_the_not_connected_sentences_hold_exactly_while_no_source_calls_the_gate` 와 같은 방식 — 흔적이 있으면 문장이 없어야 하고 없으면 있어야 한다). D-1110 ⑧ 과 D-1112 ③ 같은 '이 행의 시점·이 갈래에는' 으로 한정한 말은
        그대로 둔다. 찾는 함수가 소리 없이 죽지 않게 걸려야 하는 소스와 지나가야 하는 소스를 먼저 본다."""
        for source in FRAME_MENTION_HITS:
            with self.subTest(hit=source.splitlines()[0]):
                self.assertNotEqual(frame_mentions(source), [], source)
        for source in FRAME_MENTION_MISSES:
            with self.subTest(miss=source.splitlines()[0]):
                self.assertEqual(frame_mentions(source), [], source)
        for source in SWITCH_NON_FALSE:
            with self.subTest(non_false=source.splitlines()[0]):
                self.assertNotEqual([line for line, ok in switch_assignments(source) if not ok], [], source)
        for source in SWITCH_FINE:
            with self.subTest(fine=source.splitlines()[0]):
                self.assertEqual([line for line, ok in switch_assignments(source) if not ok], [], source)
        for rel, reason in FRAME_FILES.items():                     # 허용 목록의 항목 — 이유가 있고 훑는 곳 안의 실제 `*.py` 파일이어야 한다(낡은 항목·이유 없는 항목을 막는다. 이유가 맞는지는 시험이 모른다 — D-1112 ⑦ ㉣)
            with self.subTest(allowed=rel):
                self.assertTrue(reason.strip(), f"`FRAME_FILES` 의 '{rel}' 항목에 이유가 없다 — 이름을 코드로 쓰는 까닭(정의·표·표시)을 적는다(D-1112 ⑦ ㉣)")
                self.assertTrue(rel.endswith(".py") and any(rel.startswith(root + "/") for root in FRAME_ROOTS) and (ROOT / rel).is_file(),
                                f"`FRAME_FILES` 의 '{rel}' 은 훑는 네 곳(`FRAME_ROOTS`) 안의 실제 `*.py` 파일이 아니다 — 낡은 항목이거나 이 경보가 읽지 않는 곳이다(D-1112 ⑦ ㉣)")
        pages = [rel for rel, _ in NO_CALLER_CLAIMS]                # WIP13(Q-1, 변이 FC12): 알림이 지키는 문장은 셋 — AI_REQUEST 두 곳·ARCHITECTURE 한 곳. 한 곳이 목록에서 빠지면 그 문장은 흔적이 생겨도 고치라는 알림을 못 받는다
        self.assertEqual((len(NO_CALLER_CLAIMS), pages.count("docs/AI_REQUEST.md"), pages.count("docs/ARCHITECTURE.md")), (3, 2, 1), "`NO_CALLER_CLAIMS` 는 문장 셋(docs/AI_REQUEST.md 두 곳·docs/ARCHITECTURE.md 한 곳)이어야 한다 — 한 곳이 빠지면 그 문장은 소스에 부르는 흔적이 생겨도 고치라는 알림을 못 받는다")
        users, _ = frame_scan()
        for rel in ("src/chanceblog_desktop/capabilities.py", "src/chanceblog_desktop/net/endpoints.py"):
            self.assertIn(rel, users, f"{rel} 에서 접속 틀의 이름을 하나도 못 찾았다 — 소스 훑기가 죽었거나 이름이 바뀌었다(문서의 '접속 틀은 꺼진 채 이미 있다' 가 가리키는 파일이다)")
        callers = frame_callers()
        # D-1179: 부르는 코드는 연결 시험 셋 파일(`FRAME_FILES` 에 이유와 함께 등록)뿐이고 스위치는 True 다 — 흔적은 아래 아는 목록과 정확히 같아야 한다.
        # 목록 밖 새 파일이 이름을 쓰거나 새 접속 부품 가져오기가 생기면 여기서 빨개져 문장·목록을 함께 고치게 한다.
        known = ("src/chanceblog_desktop/capabilities.py:47 이(가) `NET_AI_ASSIST` 에 False 가 아닌 값을 정한다",
                 "src/chanceblog_desktop/service/connection_tests.py 이(가) 접속을 여는 부품 `..telegram.client.BotApi` 을 가져온다",
                 "src/chanceblog_desktop/service/gemini_assist.py:143 이(가) 접속 틀의 이름을 코드로 쓴다(허용 목록 밖)",
                 "src/chanceblog_desktop/service/wiring.py 이(가) 접속을 여는 부품 `..net.client.NetClient` 을 가져온다")
        self.assertEqual(sorted(set(callers)), sorted(known), f"아는 흔적 밖의 부르는 흔적이 있다: {callers} — 글 보완을 부르는 코드가 생겼으면 문장을 사실대로 고치고 `FRAME_FILES`·`NO_CALLER_CLAIMS`·`FRAME_SENTENCE` 도 함께 고친다")
        for rel, needle in NO_CALLER_CLAIMS:
            with self.subTest(file=rel, sentence=needle[-40:]):
                self.assertTrue(needle in read(rel), f"{rel}: 문장 '…{needle[-40:]}' 이 없다 — 연결 시험만 열렸다는 사실을 문서가 말해야 한다(문서를 바꿨다면 `NO_CALLER_CLAIMS` 를 함께 고친다)")

    def test_the_alarm_reports_each_kind_of_trace_on_synthetic_trees_and_stays_quiet_on_a_fine_one(self):
        """WIP13(Q-1) — 경보의 집계·③ 가져오기 검사는 부르는 코드가 없는 이 나무 한 곳만 보면 한 가지씩 꺼도 초록이라, 임시 폴더의 합성 나무로 직접 본다. 울린 풀이는 파일·줄과 어느 가지에서 왔는지(이름 사용·False 아닌 값·접속 부품 가져오기)까지 맞아야 한다:
        ⓐ 목록 밖 새 파일이 접속 틀의 이름을 코드로 씀(훑는 네 곳 모두·깊은 하위 폴더) ⓑ 허용 파일이 `NET_AI_ASSIST` 에 False 가 아닌 값을 정함 ⓒ 허용 앱 소스가 접속을 여는 부품을 가져옴(`NETWORK_IMPORT` 의 이름 하나씩)
        ⓓ 정상 나무는 조용 ⓔ 세 가지가 한꺼번에 있으면 셋이 모두 울림."""
        self.assertIn(ALLOWED_APP, FRAME_FILES, f"{ALLOWED_APP} 이(가) 허용 목록에 없다 — 이 시험의 표본이 허용 앱 소스로 쓰는 파일이다")
        with frame_tree(FRAME_TREE_FINE) as tree:                       # ⓓ
            users, bad = frame_scan(tree)
            self.assertEqual((sorted(users), bad, frame_callers(tree)), (["src/chanceblog_desktop/capabilities.py", "src/chanceblog_desktop/net/endpoints.py"], [], ()), "정상 합성 나무에서 경보가 울렸거나 이름을 쓰는 허용 파일을 못 찾았다 — 주석·독스트링·`ai_assisted`·훑는 곳 밖 파일은 세지 않는다")
        for rel in NEW_CALLER_FILES:                                    # ⓐ
            with self.subTest(trace="name", file=rel), frame_tree({rel: FRAME_SPOKEN}) as tree:
                found = frame_callers(tree)
                self.assertEqual(frame_kinds(found), ["name"], f"{rel}: 목록 밖 새 파일이 접속 틀의 이름을 코드로 썼는데 '이름 사용' 풀이 하나가 아니다: {found}")
                self.assertTrue(found[0].startswith(f"{rel}:1 "), f"{rel}: 풀이가 파일:줄 로 시작하지 않는다: {found}")
        for label, source in NEW_CALLER_SOURCES:                        # ⓐ — 이름을 글자 상수로 쓴 우회는 허용 목록 밖 파일에서 이름 사용으로 걸린다
            with self.subTest(trace="name", source=label), frame_tree({NEW_CALLER_FILES[0]: source}) as tree:
                found = frame_callers(tree)
                self.assertEqual(frame_kinds(found), ["name"], f"목록 밖 새 파일의 '{label}' 은 이름 사용으로 걸려야 한다: {found}")
        with self.subTest(trace="switch"), frame_tree({ALLOWED_APP: "NET_AI_ASSIST = True\n"}) as tree:      # ⓑ
            found = frame_callers(tree)
            self.assertEqual(frame_kinds(found), ["switch"], f"허용 파일이 `NET_AI_ASSIST = True` 로 정했는데 'False 아닌 값' 풀이 하나가 아니다: {found}")
            self.assertTrue(found[0].startswith(f"{ALLOWED_APP}:1 "), f"풀이가 파일:줄 로 시작하지 않는다: {found}")
            self.assertEqual(frame_scan(tree)[1], [(ALLOWED_APP, 1)], "스위치 대입 훑기가 그 대입을 못 찾았다")
        with self.subTest(trace="switch and name"), frame_tree({"scripts/zz_switch.py": "NET_AI_ASSIST = True\n"}) as tree:      # ⓑ — 허용 목록 밖 파일이면 이름 사용도 함께 울린다
            found = frame_callers(tree)
            self.assertEqual(frame_kinds(found), ["name", "switch"], f"허용 밖 파일이 스위치를 켜면 이름 사용과 False 아닌 값 둘 다 울려야 한다: {found}")
        for source, name in NETWORK_IMPORT_SAMPLES:                     # ⓒ
            with self.subTest(trace="import", name=name), frame_tree({ALLOWED_APP: source}) as tree:
                found = frame_callers(tree)
                self.assertEqual(frame_kinds(found), ["import"], f"허용 앱 소스가 `{name}` 을 가져오는데 '접속 부품 가져오기' 풀이 하나가 아니다: {found}")
                self.assertTrue(found[0].startswith(f"{ALLOWED_APP} ") and f"`{name}`" in found[0], f"풀이가 파일과 가져온 이름 `{name}` 을 말하지 않는다: {found}")
        with self.subTest(trace="all three"), frame_tree({NEW_CALLER_FILES[0]: FRAME_SPOKEN, ALLOWED_APP: "NET_AI_ASSIST = True\nimport socket\n"}) as tree:      # ⓔ
            found = frame_callers(tree)
            self.assertEqual(frame_kinds(found), ["import", "name", "switch"], f"세 가지 흔적이 한꺼번에 있는데 풀이가 셋이 아니다: {found}")

    def test_the_blind_spots_the_decision_row_lists_for_the_alarm_are_really_blind_spots(self):
        """WIP13(Q-3) — 알려진 한계(D-1112 ⑦ ㉣ 의 짝): ㉣ 이 '경보가 못 본다' 고 적은 꼴을 합성 나무에 넣어 정말 조용한지 본다. 경보를 넓혀 이 꼴이 울리게 됐다면 이 시험이 빨개져 ㉣ 문장도 함께 고치게 한다(WIP12 의 알려진 한계 시험과 같은 방식)."""
        for label, source in FRAME_BLIND_IN_ALLOWED_APP:
            with self.subTest(where="허용 앱 소스 안", sample=label), frame_tree({ALLOWED_APP: source}) as tree:
                self.assertEqual(frame_callers(tree), (), f"알려진 한계(D-1112 ⑦ ㉣ 의 짝) — 허용 앱 소스 안의 '{label}' 은 경보가 못 본다고 적었는데 울렸다: 경보를 넓혔으면 ㉣ 문장도 함께 고친다")
        for label, rel, source in FRAME_BLIND_NEW_FILES:
            with self.subTest(where="목록 밖 새 파일", sample=label), frame_tree({rel: source}) as tree:
                self.assertEqual(frame_callers(tree), (), f"알려진 한계(D-1112 ⑦ ㉣ 의 짝) — 목록 밖 새 파일({rel})의 '{label}' 은 경보가 못 본다고 적었는데 울렸다: 경보를 넓혔으면 ㉣ 문장도 함께 고친다")
        for rel in ALLOWED_NOT_APP:
            with self.subTest(where="허용 비-앱 파일 안의 접속 부품 가져오기", file=rel), frame_tree({rel: "import socket\nimport urllib.request\n"}) as tree:
                self.assertEqual(frame_callers(tree), (), f"알려진 한계(D-1112 ⑦ ㉣ 의 짝) — 허용 비-앱 파일({rel}) 안의 접속 부품 가져오기는 경보가 못 본다고 적었는데 울렸다: 경보를 넓혔으면 ㉣ 문장도 함께 고친다")

    def test_the_old_sentence_pattern_catches_its_spelling_variants_and_lets_the_true_sentences_pass(self):
        """WIP13(Q-6) — `NO_ROAD_OLD` 는 옛 거짓 문장의 철자 변형('켜기 전까지는 앱에 …'·'켜기 전에는 앱에서 …')도 건다(시험 Q 의 변이 DO11b·DO12b 가 살았다). 참인 문장(`FRAME_SENTENCE`·상태 칸 풀이 …)은 걸리지 않는다."""
        for said in NO_ROAD_OLD_CAUGHT:
            with self.subTest(caught=said):
                self.assertIsNotNone(NO_ROAD_OLD.search(said), f"옛 문장의 꼴 '{said}' 을 걸이가 못 건다 — 이 철자도 접속 틀이 있는 지금은 사실이 아니다")
        for said in NO_ROAD_OLD_TRUE:
            with self.subTest(true=said):
                self.assertIsNone(NO_ROAD_OLD.search(said), f"참인 문장 '{said}' 을 걸이가 옛 문장으로 건다")


class GateExtrasFactsTest(unittest.TestCase):
    """AI-1b 가 AI-4 관문에 얹은 셋(건강·인용·이름)과 줄 바꿈 이어 보기에 대해 D-1118 ⑫·AI_REQUEST 8절이 하는 말이 소스와 맞는다 — 코드 이름과 등급·이유 이름표 개수·읽는 따옴표·라벨 낱말·
    '발행 전 검사(`service/gate.py`)에는 건강 판정이 없다'·화면 쪽 방어선. 소스나 문장 한쪽만 바꾸면 빨개진다."""

    @staticmethod
    def source(rel):
        return (SRC / rel).read_text(encoding="utf-8")

    @staticmethod
    def twelve():
        content = row("D-1118")
        return content[content.index("⑫ **AI 답 관문에 이 갈래가 얹은 셋"):]

    @staticmethod
    def request_line():
        number = line_of("docs/AI_REQUEST.md", "- **다시 검사**")
        assert number > 0, "docs/AI_REQUEST.md 8절에 '다시 검사' 줄이 없다"
        return lines_of("docs/AI_REQUEST.md")[number - 1]

    def extra_codes(self):
        text = self.source("assist/request.py")
        values = dict(re.findall(r'^(CODE_[A-Z_]+) = "([A-Z_]+)"$', text, re.M))
        found = {}
        for name in ("EXTRA_BLOCK_CODES", "EXTRA_REVIEW_CODES"):
            match = re.search(rf"^{name} = \(([^)]*)\)", text, re.M)
            self.assertIsNotNone(match, f"assist/request.py 에 {name} 이 없다")
            found[name] = tuple(values[item.strip()] for item in match.group(1).split(",") if item.strip())
        return found

    def test_the_doc_names_exactly_the_extra_codes_the_source_has_each_on_its_level(self):
        codes = self.extra_codes()
        block, review = codes["EXTRA_BLOCK_CODES"], codes["EXTRA_REVIEW_CODES"]
        twelve = self.twelve()
        sentence = re.search(r"새 이유 코드는 .*?\(11차\)\.", twelve)
        self.assertIsNotNone(sentence, "D-1118 ⑫ 에 '새 이유 코드는 …(11차).' 문장이 없다")
        self.assertEqual(set(re.findall(r"`((?:HEALTH|UNGROUNDED)_[A-Z]+)`", sentence.group())), set(block) | set(review), "D-1118 ⑫ 의 '새 이유 코드는 …' 문장이 이름으로 든 이유 코드와 assist/request.py 의 EXTRA_*_CODES 가 다르다 — 문서와 소스를 함께 고친다")
        before, after = sentence.group().split("확인 권장", 1)
        for code in block:
            self.assertIn(f"`{code}`", before, f"{code} 는 막힘 코드인데 문서가 막힘 쪽에 적지 않았다")
            self.assertNotIn(f"`{code}`", after)
        for code in review:
            self.assertIn(f"`{code}`", after, f"{code} 는 확인 권장 코드인데 문서가 확인 권장 쪽에 적지 않았다")
            self.assertNotIn(f"`{code}`", before)
        self.assertEqual((len(block), len(review)), (2, 2))

    def test_the_doc_says_how_many_reason_names_there_are_and_that_review_codes_have_none(self):
        tree = ast.parse(self.source("assist/request.py"))
        sizes = [len(node.value.keys) for node in ast.walk(tree) if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "REASON_NAMES" for target in node.targets) and isinstance(node.value, ast.Dict)]
        self.assertEqual(len(sizes), 1, "assist/request.py 의 REASON_NAMES 가 사전 글자 그대로 하나여야 문서의 개수를 견줄 수 있다")
        match = re.search(r"이름표에 없다\(이름표는 .*?지금도 (\d+)개\)", self.twelve())
        self.assertIsNotNone(match, "D-1118 ⑫ 에 '확인 권장 코드 둘은 이름표에 없다(… 지금도 N개)' 문장이 없다")
        self.assertEqual(int(match.group(1)), sizes[0], "문서가 말하는 이유 이름표 개수와 REASON_NAMES 의 항목 수가 다르다")

    def test_the_marks_the_doc_says_are_read_are_the_marks_the_source_reads_and_the_title_marks_are_not(self):
        reply = self.source("assist/reply.py")
        match = re.search(r'^_MARKS = re.compile\("\[(.*)\]"\)$', reply, re.M)
        self.assertIsNotNone(match, "assist/reply.py 에 _MARKS 가 없다")
        read = {char for char in match.group(1) if ord(char) > 127}
        twelve, request_line = self.twelve(), self.request_line()
        for char in read:
            self.assertIn(char, twelve, f"소스가 따옴표로 읽는 {char!r} 을 D-1118 ⑫ 가 말하지 않는다")
            self.assertTrue(char in request_line or char in "「」『』", f"소스가 따옴표로 읽는 {char!r} 을 AI_REQUEST 8절이 말하지 않는다")
        for char in "《》〈〉":
            self.assertNotIn(char, read, f"책·기사 제목 표시 {char!r} 는 일부러 읽지 않는다고 문서가 말한다 — 소스가 읽으면 문서·시험을 함께 고친다")
        self.assertRegex(twelve, r"《》·〈〉는 .*?읽지 않는다")
        self.assertRegex(request_line, r"책·기사 제목 표시\(`《》`·`〈〉`\)·백틱·`>` 인용 블록·콜론 발언은 읽지 않는다")

    def test_the_label_words_the_doc_names_are_the_labels_the_joining_regex_skips(self):
        reply = self.source("assist/reply.py")
        match = re.search(r'^_CONTINUATION = re\.compile\(r"(.*?)"\)', reply, re.M)
        self.assertIsNotNone(match, "assist/reply.py 에 _CONTINUATION 이 없다")
        labels = re.search(r"\(\?:([^)]*)\)", match.group(1)).group(1).split("|")
        self.assertEqual(labels, ["소제목", "문단", "목록"])
        for text, where in ((self.twelve(), "D-1118 ⑫"), (self.request_line(), "AI_REQUEST 8절")):
            for label in labels:
                self.assertIn(f"`{label}`", text, f"{where} 가 이어 보지 않는 라벨 `{label}` 을 말하지 않는다")
        self.assertIn("콜론 `:`·`：`", self.twelve())
        self.assertIn(":：", match.group(1), "라벨 뒤 콜론(반각·전각)을 소스가 달리 읽으면 문서의 '콜론 `:`·`：`' 을 고친다")

    def test_the_doc_says_the_publish_gate_has_no_health_check_and_that_is_true(self):
        gate = self.source("service/gate.py")
        self.assertNotRegex(gate, r"(?i)health|topics\.safety|check_text\(|STAGE_", "service/gate.py 에 건강 판정이 생겼다 — D-1118 ⑫ 와 AI_REQUEST 8절의 '발행 전 검사에는 건강 판정이 없다' 를 고친다")
        self.assertIn("발행 전 검사(`service/gate.py` 의 `run_gates`)에는 건강 판정이 없", self.twelve())
        self.assertIn("발행 전 검사(`service/gate.py`)에는 건강 판정이 없다", self.request_line())

    def test_the_screen_side_defences_the_doc_names_are_what_the_source_does(self):
        view, text = self.source("ui/core/posts_view.py"), self.source("ui/core/post_text.py")
        self.assertRegex(view, r'HEALTH_TEXT = \{[^}]*"evidence": "post_health_evidence"')
        self.assertRegex(text, r'"post_health_evidence": "[^"]*근거를 확인해 주세요')
        rules_source = self.source("ui/core/post_rules.py")
        self.assertRegex(rules_source, r"if health_of\(title, body, extra\)\.stage == HEALTH_STOP:")
        self.assertRegex(self.source("ui/core/draft_rules.py"), r'if health is not None and health\.stage == HEALTH_STOP:\s*\n\s*blocks\.append\(\("health"')
        twelve = self.twelve()
        for needle in ("`ui/core/posts_view.py` 의 `HEALTH_TEXT`", "`ui/core/post_rules.py`", "`ui/core/draft_rules.py`", "중지 단계만 막는다"):
            self.assertIn(needle, twelve, needle)
        self.assertIn("근거를 확인해 주세요' 로 보이고 글 검토 승인과 초안 복사 관문은 중지 단계만 막는다", self.request_line())


if __name__ == "__main__":
    unittest.main()
