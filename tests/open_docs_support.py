"""켜기 묶음(OPEN C1, D-950에서 D-959) 둘째 라운드 — **문서가 '지금 어느 스위치가 켜져 있는가' 를 말하는 곳**의 규칙과, 되돌리기 연습(합성)이 쓰는 문서 변환. 시험 모듈이 아니다(이름이 `test` 로 시작하지 않는다).

문서의 줄글은 단계(O1·O2·O3)에 의존하지 않게 쓰고(켜진 것을 늘어놓지 않고 스위치 표·README 의 스위치 두 줄을 가리킨다), 판에 따라 달라지는 곳은 아래 몇 곳뿐이다:
  · README 의 스위치 두 줄(켜진/꺼진 이름 — 이름마다 쉬운 말이 붙는다)
  · README 의 닫힌 판 문장 셋(외부 게시 줄·연결 설정 줄·Blogger 로그인 정보 줄) — 열린 판에서는 다른 줄이다. 닫힌 줄의 원문은 `open_closed_texts.py`(기준 커밋의 글자 그대로)
  · RELEASE.md 배너의 한 문장
  · SECURITY.md 의 단계 표 '지금' 표식(◀)과 스위치 표·Blogger 절 표의 출하 값
이 모듈의 함수들은 문서 글과 켜진 이름 집합(`on`)을 받아 어긋난 곳을 글로 돌려준다(빈 목록이면 맞다). 진짜 문서를 진짜 상수에 견주는 시험(`test_open_rollback`)과 합성 되돌리기 연습이 같은 함수를 쓴다."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import capability_support as cs  # noqa: E402
import open_closed_texts as closed  # noqa: E402
import release_check as rc  # noqa: E402

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402

# 단계(O1·O2·O3)가 켜는 상수 — 단계는 누적이다(O3 는 앞 둘이 있어야 의미가 있다)
STAGE_STEPS = (("1.0.0", ()), ("O1", ("EXTERNAL_WRITE", "NET_PAGES_SITE", "PAGES_BRANCH_PUSH")), ("O2", ("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH")), ("O3", ("NET_BLOGGER_DRAFT",)))
STAGE_ON = {}
_running = ()
for _label, _names in STAGE_STEPS:
    _running = _running + _names
    STAGE_ON[_label] = frozenset(_running)
STAGE_LABELS = {names: label for label, names in STAGE_ON.items()}
# 되돌리기 연습의 세 가지 — 이름은 보고서·지시서와 같다(all = 모두 되돌림, o23 = O2·O3 되돌림, o3 = O3 만 되돌림)
SCENARIOS = {"all": STAGE_ON["1.0.0"], "o23": STAGE_ON["O1"], "o3": STAGE_ON["O2"]}
GLOSS = {"EXTERNAL_WRITE": "밖으로 보내는 일 허용", "BLOGGER_OAUTH_INPUT": "Blogger 로그인 정보 입력", "NET_PAGES_SITE": "올린 글의 공개 주소 확인", "PAGES_BRANCH_PUSH": "GitHub 새 가지에 올리기",
         "NET_BLOGGER_OAUTH": "Blogger 로그인·연결 확인·읽기", "NET_BLOGGER_DRAFT": "Blogger 초안 저장", "LOCAL_OCR": "글자 읽기, 이 PC 안에서만", "NET_UPDATE_CHECK": "업데이트 확인", "UPDATE_APPLY": "업데이트 설치",
         "NET_AI_ASSIST": "AI 보조 접속 — 요청 내용을 AI 에 보내 보완 글을 받는 길"}      # OPENR 의도적 갱신: 새 바탕의 열째 스위치(AI-2a) — 승인 밖이라 어느 판에서나 꺼진 줄에 있다
STAGE_HEADING = "### 단계 표"
BLOGGER_HEADING = "### 스위치와 켜는 순서"
ON_LINE = re.compile(r"(?m)^- 켜진 채 나가는 스위치: (.*)$")
OFF_LINE = re.compile(r"(?m)^- 꺼진 채 나가는 스위치: (.*)$")
NAME = re.compile(r"`([A-Z][A-Z_]+)`")


def uses_open(on):
    """켜진 집합 `on` 의 합성 판에서 진짜 관문(`require_net`)이 열어 주는 용도들(정렬)."""
    opened = []
    with cs.only_open(*sorted(on)):
        for use in capabilities.NET_USES:
            try:
                capabilities.require_net(use, "시험")
            except AppError:
                continue
            opened.append(use)
    return tuple(sorted(opened))


def release_rows(on):
    """점검표 5·6번이 그 집합에서 내는 상태('수동(운영자)' 또는 '아직(미구현)') — 점검 도구가 읽는 스위치 이름 표(`PAGES_SWITCHES`·`BLOGGER_SWITCHES`)를 그대로 쓴다."""
    return {5: "수동(운영자)" if set(rc.PAGES_SWITCHES) <= set(on) else "아직(미구현)", 6: "수동(운영자)" if set(rc.BLOGGER_SWITCHES) <= set(on) else "아직(미구현)"}


# 닫힌 판(1.0.0)에서 점검표 요약 — 5·6번이 둘 다 '아직' 일 때의 숫자(기준 커밋의 점검 출력). 단계가 오르면 '아직' 에서 '수동' 으로 한 칸씩 옮겨 간다
CLOSED_COUNTS = {"PASS": 2, "FAIL": 0, "수동(운영자)": 8, "아직(미구현)": 2}


def expected_tables(on):
    """`capability_support` 의 표 넷이 그 집합에서 가져야 하는 값 — 되돌릴 때 이 값을 그대로 옮긴다."""
    rows = release_rows(on)
    moved = sum(1 for status in rows.values() if status == "수동(운영자)")
    counts = dict(CLOSED_COUNTS)
    counts["수동(운영자)"] += moved
    counts["아직(미구현)"] -= moved
    names = tuple(name for name in cs.APPROVED_OPEN if name in on)
    order = {name: index for index, name in enumerate(capabilities.SWITCH_NAMES)}
    return {"SHIPPED_ON": tuple(sorted(names, key=order.get)), "OPEN_USES": uses_open(on), "RELEASE_ROWS": rows, "RELEASE_COUNTS": counts}


# ── README ─────────────────────────────────────────────────────────────────────────────────────
def _claims(on):
    """README 에 (있어야/없어야) 하는 닫힌 판의 약속 네 문장 — 문장마다 자기 조건이 참인 동안만 README 에 있다(`test_docs_entrance` 의 옛 시험과 같은 표). 스위치 수는 열이다 — 옛 수('아홉')를 말하는 문장은 어느 판에서도 없어야 한다(OPENR 의도적 강화)."""
    return {"이 버전에서는 외부 게시가 꺼져 있습니다": "EXTERNAL_WRITE" not in on, "스위치 열이 모두 꺼진 채 나갑니다": not on, "스위치 아홉이 모두 꺼진 채 나갑니다": False,
            "이 버전에서는 어느 서비스도 실제로 부르지 않습니다": not uses_open(on) and "EXTERNAL_WRITE" not in on, "Blogger 로그인 정보(OAuth)는 이 버전이 받지 않습니다": "BLOGGER_OAUTH_INPUT" not in on}


# README 에서 판에 따라 줄이 달라지는 곳 — (이름, 열린 줄의 머리, 닫힌 줄의 머리, 닫힌 줄 원문, 닫힌 줄이어야 하는 조건)
README_SPOTS = (
    ("외부 게시 줄", "- **외부 게시: 켜진 스위치만 일합니다", "- **이 버전에서는 외부 게시가 꺼져 있습니다", closed.CLOSED_PUBLISH_LINE, lambda on: "EXTERNAL_WRITE" not in on),
    ("연결 설정 줄", "- **연결 설정(키)·한도 안전장치**", "- **연결 설정(키)·한도 안전장치**", closed.CLOSED_CONNECTIONS_LINE, lambda on: not uses_open(on) and "EXTERNAL_WRITE" not in on),
    ("Blogger 로그인 정보 줄", "- **Blogger 로그인 정보(OAuth)는 설정의", "- **Blogger 로그인 정보(OAuth)는 이 버전이", closed.CLOSED_BLOGGER_LINE, lambda on: "BLOGGER_OAUTH_INPUT" not in on),
)
SPOT_NAMES = tuple(spot[0] for spot in README_SPOTS)


def _find_line(lines, spot):
    _name, open_head, closed_head, _closed_line, _want = spot
    found = [index for index, line in enumerate(lines) if line.startswith(open_head) or line.startswith(closed_head)]
    return found


def name_lines(on):
    """README 스위치 두 줄이 그 집합에서 가져야 하는 글(이름마다 쉬운 말이 붙는다)."""
    ordered = [name for name in capabilities.SWITCH_NAMES]
    on_names = [name for name in ordered if name in on]
    off_names = [name for name in ordered if name not in on]
    return ("- 켜진 채 나가는 스위치: " + ("·".join(f"`{name}`({GLOSS[name]})" for name in on_names) if on_names else "없음"),
            "- 꺼진 채 나가는 스위치: " + "·".join(f"`{name}`({GLOSS[name]})" for name in off_names))


def readme_problems(readme, release, on):
    """README·RELEASE 배너가 켜진 집합 `on` 의 판과 어긋난 곳(빈 목록이면 맞다) — 단계 표의 어느 단계도 아닌 집합은 문서가 말하지 못한다."""
    on = frozenset(on)
    problems = []
    if on not in STAGE_LABELS:
        return [f"켜진 집합 {sorted(on)} 는 단계 표(1.0.0·O1·O2·O3)의 어느 단계도 아니다 — 문서가 이 판을 말하지 못한다"]
    for claim, wanted in _claims(on).items():
        if (claim in readme) != wanted:
            problems.append(f"README 의 닫힌 판 문장 '{claim}' 이 {'있어야' if wanted else '없어야'} 한다")
    lines = readme.split("\n")
    for spot in README_SPOTS:
        name, open_head, _closed_head, closed_line, want_closed = spot
        found = _find_line(lines, spot)
        if len(found) != 1:
            problems.append(f"README 에 '{name}' 이 {len(found)}줄이다(정확히 한 줄이어야 한다)")
            continue
        line = lines[found[0]]
        if want_closed(on):
            if line != closed_line:
                problems.append(f"README '{name}' 은 이 판에서 닫힌 줄이어야 한다 — `tests/open_closed_texts.py` 의 원문을 되살린다")
        elif not line.startswith(open_head):
            problems.append(f"README '{name}' 은 이 판에서 열린 줄이어야 한다(`{open_head}` 로 시작)")
    on_line, off_line = ON_LINE.search(readme), OFF_LINE.search(readme)
    if not (on_line and off_line):
        problems.append("README 에 '켜진 채 나가는 스위치:' 와 '꺼진 채 나가는 스위치:' 두 줄이 있어야 한다")
    else:
        if set(NAME.findall(on_line.group(1))) != set(on):
            problems.append("README 의 '켜진 채 나가는 스위치' 이름이 켜진 집합과 다르다")
        if set(NAME.findall(off_line.group(1))) != set(capabilities.SWITCH_NAMES) - set(on):
            problems.append("README 의 '꺼진 채 나가는 스위치' 이름이 꺼진 집합과 다르다")
        wanted_on, wanted_off = name_lines(on)                                    # 이름뿐 아니라 이름마다 붙은 쉬운 말까지 글자 그대로(S2 2R-9 — 쉬운 말이 바뀐 거짓을 잡는다)
        if on_line.group(0) != wanted_on:
            problems.append(f"README 의 '켜진 채 나가는 스위치' 줄이 기대한 글과 다르다 — 이름마다 쉬운 말까지 글자 그대로여야 한다. 기대: {wanted_on}")
        if off_line.group(0) != wanted_off:
            problems.append(f"README 의 '꺼진 채 나가는 스위치' 줄이 기대한 글과 다르다 — 이름마다 쉬운 말까지 글자 그대로여야 한다. 기대: {wanted_off}")
    banner = "\n".join(release.split("\n")[1:5])
    if (closed.CLOSED_BANNER in banner) != (not on):
        problems.append("RELEASE.md 배너의 닫힌 문장이 판과 어긋난다 — 닫힌 판에서만 있어야 한다")
    if (closed.OPEN_BANNER in banner) != bool(on):
        problems.append("RELEASE.md 배너의 열린 문장이 판과 어긋난다 — 열린 판에서만 있어야 한다")
    if "인터넷 접속·업데이트 스위치가 모두 꺼진 채 나가서" in banner and on:
        problems.append("RELEASE.md 배너에 닫힌 판의 낡은 문장이 남아 있다")
    return problems


def rollback_readme(readme, keep):
    """되돌리기 연습 — README 를 `keep` 만 켜진 판으로 되돌린다(SECURITY.md '되돌리는 길' 의 README 걸음): 닫힌 줄이어야 하는 곳은 원문을 되살리고 스위치 두 줄을 다시 쓴다."""
    keep = frozenset(keep)
    lines = readme.split("\n")
    for spot in README_SPOTS:
        found = _find_line(lines, spot)
        assert len(found) == 1, spot[0]
        if spot[4](keep):
            lines[found[0]] = spot[3]
    on_text, off_text = name_lines(keep)
    text = "\n".join(lines)
    text = ON_LINE.sub(lambda match: on_text, text, count=1)
    text = OFF_LINE.sub(lambda match: off_text, text, count=1)
    return text


def rollback_release(release, keep):
    """되돌리기 연습 — RELEASE.md 배너를 `keep` 판으로(닫힌 판이면 닫힌 문장을 되살린다)."""
    if not keep and closed.OPEN_BANNER in release:
        return release.replace(closed.OPEN_BANNER, closed.CLOSED_BANNER, 1)
    return release


# ── SECURITY.md ─────────────────────────────────────────────────────────────────────────────────
def section_after(text, heading_prefix):
    """`heading_prefix` 로 시작하는 소제목 줄부터 다음 `###` 소제목(또는 `##`) 앞까지의 글. 소제목이 없으면 None."""
    start = None
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if line.startswith(heading_prefix):
            start = index
            break
    if start is None:
        return None
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if lines[index].startswith(("### ", "## ")):
            end = index
            break
    return "\n".join(lines[start:end])


def stage_rows(security):
    section = section_after(security, STAGE_HEADING)
    rows = []
    for line in (section or "").split("\n"):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 7 and cells[0].startswith(("1.0.0", "O1", "O2", "O3")):
            rows.append(cells)
    return rows


def stage_table_problems(security, on):
    """SECURITY.md 단계 표 — 행마다(지금 표식과 상관없이) 누적 이름·출하 표 이름 수·열리는 용도·점검표 5·6번 칸이 그 단계의 진짜 모양과 같고, '지금' 표식은 한 행이며 켜진 집합 `on` 의 단계에 있다."""
    problems = []
    rows = stage_rows(security)
    labels = [row[0].split()[0] for row in rows]
    if labels != [label for label, _ in STAGE_STEPS]:
        return ["단계 표의 행이 1.0.0·O1·O2·O3 가 아니다"]
    for index, (label, _steps) in enumerate(STAGE_STEPS):
        row = rows[index]
        stage_names = STAGE_ON[label]
        listed, uses = set(), set()
        for earlier in rows[:index + 1]:                                                   # 칸은 누적으로 적는다 — 행마다 그 단계가 '더하는' 것
            listed |= set(NAME.findall(earlier[1]))
            uses |= set(re.findall(r"`([a-z_]+)`", earlier[3]))
        if listed != set(stage_names):
            problems.append(f"{label}: 켜는 상수 이름 누적이 {sorted(listed)} — 이 단계는 {sorted(stage_names)}")
        if row[2] != str(len(stage_names)):
            problems.append(f"{label}: 출하 표 이름 수 {row[2]} — {len(stage_names)} 여야 한다")
        if uses != set(uses_open(stage_names)):
            problems.append(f"{label}: 열리는 용도 누적이 {sorted(uses)} — 이 단계의 진짜 관문은 {sorted(uses_open(stage_names))}")
        wanted = " · ".join(release_rows(stage_names)[number].split("(")[0] for number in (5, 6))
        if row[5] != wanted:
            problems.append(f"{label}: 점검표 5·6번 칸이 '{row[5]}' — 이 단계는 '{wanted}'")
    marked = [row[0].split()[0] for row in rows if row[6] == "◀"]
    if len(marked) != 1:
        problems.append("'지금' 표식(◀)은 한 행에만 있어야 한다")
    elif STAGE_ON[marked[0]] != frozenset(on):
        problems.append(f"'지금' 표식이 {marked[0]} 에 있는데 켜진 집합은 {STAGE_LABELS.get(frozenset(on), '단계 표 밖')} 이다")
    return problems


def blogger_table_problems(security, on):
    """SECURITY.md Blogger 절 표 — 스위치 넷의 출하 값이 켜진 집합과 같다."""
    section = section_after(security, BLOGGER_HEADING)
    if section is None:
        return [f"'{BLOGGER_HEADING}' 소제목이 없다"]
    rows = {}
    for line in section.split("\n"):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        found = re.fullmatch(r"`([A-Z_]+)`", cells[0]) if cells else None
        if found and len(cells) > 1:
            rows[found.group(1)] = cells[1]
    problems = []
    if sorted(rows) != sorted(("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "EXTERNAL_WRITE", "NET_BLOGGER_DRAFT")):
        problems.append(f"Blogger 절 표의 스위치 행이 넷이 아니다: {sorted(rows)}")
    for name, value in rows.items():
        if value != ("True" if name in on else "False"):
            problems.append(f"Blogger 절 표 {name} 의 출하 값이 {value} — 이 판은 {'True' if name in on else 'False'}")
    return problems


def rollback_security(security, keep):
    """되돌리기 연습 — SECURITY.md 의 Blogger 절 표 출하 값과 단계 표 '지금' 표식을 `keep` 판으로 옮긴다(스위치 표 `### 스위치 표` 는 `test_net_switches` 가 지킨다 — 이 연습은 보지 않는다)."""
    keep = frozenset(keep)
    section = section_after(security, BLOGGER_HEADING)
    assert section is not None
    new_section = section
    for name in ("BLOGGER_OAUTH_INPUT", "NET_BLOGGER_OAUTH", "EXTERNAL_WRITE", "NET_BLOGGER_DRAFT"):
        new_section = re.sub(rf"(?m)^(\| `{name}` \| )(True|False)( \|)", lambda match: match.group(1) + ("True" if name in keep else "False") + match.group(3), new_section, count=1)
    security = security.replace(section, new_section, 1)
    stage = section_after(security, STAGE_HEADING)
    assert stage is not None
    target = STAGE_LABELS[keep]
    new_stage = []
    for line in stage.split("\n"):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 7 and cells[0].startswith(("1.0.0", "O1", "O2", "O3")):
            line = re.sub(r"\|\s*(◀)?\s*\|\s*$", "| ◀ |" if cells[0].split()[0] == target else "| |", line)
        new_stage.append(line)
    return security.replace(stage, "\n".join(new_stage), 1)


# ── 병합 순서(W-6) ─────────────────────────────────────────────────────────────────────────────
def merge_order_problems(on, secsep3_merged, gitcfg_merged):
    """켜진 상수가 하나라도 있는데 앞선 두 갈래(SECSEP3·GITCFG)가 병합돼 있지 않으면 어긋난 곳을 돌려준다(D-821·D-950 ③)."""
    problems = []
    if on and not secsep3_merged:
        problems.append("켜진 상수가 있는데 SECSEP3(글자 그대로의 공백 자리를 숨은 글자가 대신하는 구멍을 닫는 갈래)가 병합되지 않았다 — 먼저 병합한다(D-821)")
    if on and not gitcfg_merged:
        problems.append("켜진 상수가 있는데 GITCFG(낯선 저장소 설정 검사)가 병합되지 않았다 — 먼저 병합한다(D-950 ③)")
    return problems
