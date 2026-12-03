"""AI 가 준 답(글 조각) 검사 묶음 — `check_ai_reply` 하나가 답 하나를 **통과 / 막힘 / 확인 권장** 으로 가르고 이유 코드와 위치를 돌려준다(AI-4 관문 강화, 결정 D-1116, 설계서 B·D-1107).

앱이 글 품질 보완을 AI 에게 부탁하는 길(AI-1b)은 받은 답을 글에 넣기 전에 이 함수를 **그대로** 부른다. 막힘이 있는 제안은 글에 넣을 수 없다(반영 단추를 막는다). 확인 권장은 막지 않고 사람이 한 번 더 본다.
이 파일은 순수 계산이다 — 접속·파일 쓰기·시계·무작위·전역 상태가 없고 AI 를 부르지 않는다. 기존 흐름(Pages 발행 전 검사·네이버 복사 패키지의 경고·초안 만들기)은 이 함수를 부르지 않으며 판정이 바뀌지 않는다.

계약 — `check_ai_reply(reply, *, kind, profile, forbidden, experience_given, user_sentences, local_paths, grounded_numbers, target_chars)` → `ReplyVerdict`(`content/quality_rules.py`)
  입력  `reply`: AI 의 답에서 글 부분(`str`). 답을 `[[보완 N]]`…`[[끝 N]]` 로 읽어 표지를 걷어 낸 뒤의 글을 넘긴다. `소제목:`·`문단:`·`목록:` 줄 머리 표지는 있어도 된다(문단 길이를 잴 때와 문장을 살필 때 떼고 본다).
       한 줄이 한 문단·소제목·목록 항목이다. **`제목:`·`라벨:`·`내용:` 으로 시작하는 줄은 AI 흘림으로 막힌다** — 표지를 걷지 않은 채 넘기지 않는다.
       `kind`: `KIND_BODY`(본문에 들어갈 글, 기본)·`KIND_TITLE`(제목 후보 — 한 줄이 후보 하나, 줄마다 제목 금칙을 건다). 모르는 값이면 ValueError(부르는 쪽의 실수).
       `profile`: `NaverProfile`(또는 같은 이름의 속성이 있는 것, 없어도 된다) — 금지 표현(`forbidden_phrases`)·문단 길이(`paragraph_max_chars`)·제목 길이(`max_title_chars`)·글 길이 상한(`max_chars`)을 읽는다.
       `forbidden`: 프로필 말고 더 얹을 금지 표현(목록이나 글 하나). `experience_given`·`user_sentences`: 사용자가 입력한 경험 문장은 '직접 겪은 듯한 말'에서 뺀다(`check/claims.py` 와 같은 규칙).
       `local_paths`: 이 PC 의 데이터 폴더·연결한 저장소 폴더(목록이나 글 하나 — `service/gate.local_path_problem` 에 넘긴다. 글 하나를 목록으로 착각해 글자 하나씩 읽어 이 검사가 조용히 꺼지는 일이 없게 하나짜리 목록으로 본다).
       `grounded_numbers`: **근거가 되는 숫자들**(요청서 재료에 있던 숫자 — `quality_rules.number_keys(재료 글)` 이나 숫자 목록). None(기본)이면 숫자 관문을 건너뛴다. 주면 그 밖의 숫자가 한 군데라도 있으면 막는다(줄 머리 '1.' 같은 목록 번호는 뺀다).
       `target_chars`: 이 답의 목표 분량(글자 수). 읽을 수 있는 길이 상한은 그 3배(`reply_limit`)다 — 없으면 프로필의 글 길이 상한(본문)·제목 길이 상한(제목)을 목표로 본다.
  출력  `ReplyVerdict(verdict, findings, chars, limit, truncated)`. 예외를 내지 않는다(부르는 쪽 실수만 낸다 — `kind`·`target_chars` 모양 오류와 `forbidden`·`local_paths`·`grounded_numbers` 가 글도 목록도 아닌 경우의 ValueError,
       `user_sentences` 모양 오류의 CONTENT_INVALID(`experience_given=True` 일 때만 — 기본값 False 에서는 `user_sentences` 를 보지 않아 예외 없이 지나간다. `True` 여도 빈 답·글이 아닌 답·너무 긴 답·공백이 길게 이어진 답은 문장을 살피기 전에 막히므로 이 넷은 `user_sentences` 모양이 틀려도 예외 없이 막힘만 돌려준다), 프로필의 길이 속성(`max_chars`·`max_title_chars`·`paragraph_max_chars`)이 숫자가 아닐 때의 TypeError, 프로필의 `forbidden_phrases` 가 글도 목록도 아닌 경우의 ValueError —
       마지막 둘은 프로필이 검증을 거친 값이라 평소에는 나지 않고 메시지에 값이 들지 않는다; 답이 글이 아닌 것은 실수가 아니라 막힘 NOT_TEXT 다). 같은 입력이면 늘 같은 결과다.
       `findings` 는 막힘 먼저·위치 순이며 각 `ReplyFinding` 에 이유 코드(`CODE_*`)·세부·쉬운 한국어 이름·원문 위치(`start`~`end`, 줄 번호)가 있다. **걸린 글은 담지 않는다** — 필요하면 원문을 `start`~`end` 로 잘라 보인다.
  막힘(`VERDICT_BLOCK`): 글이 아님·빈 답·너무 김·공백이 너무 길게 이어짐 · 키 같은 비밀 모양 · 이 PC 의 폴더 경로 · 주민등록번호·카드 번호 모양 · AI 흘림(표 16줄) · 제목 금칙(제목 종류만, 표 14줄) · 사용자 금지 표현 ·
       직접 겪은 듯한 말 일곱 가지 · 글 모양 깨짐 여섯 가지(깨진 글자·보이지 않는 글자·제어 문자·HTML 엔티티(`&nbsp;` 같은 것)·코드 블록 표시·자리표시) · (선택)근거 없는 숫자.
       원시 HTML 태그(`<b>`·`<script>`)·`javascript:` 링크·마크다운 링크(`[글](주소)` — 대괄호 속 글이 '링크'·'대상' 같은 자리표시 낱말이면 AI 흘림 표 11번에 걸린다 — `[링크](http://…) 글` 은 `AI_LEAK leak-11` 외에 `BROKEN_SHAPE placeholder` 도 함께 나 막힌다)는 이 관문이 별다른 신호 없이 통과시킨다 —
       그것을 거르는 일은 이 관문 뒤 단계(AI-1b·AI-1c)의 몫이다.
  확인 권장(`VERDICT_REVIEW`): 가격·날짜·시각·통계 · 같은 낱말·문장 되풀이 · 기준보다 긴 문단·제목.
  앞 서문·뒤 인사: AI 흘림 걸림에는 `edge` 가 있다 — `head`(내용이 있는 첫 줄)·`tail`(마지막 줄)이면 그 줄만 지우고 다시 검사해 볼 수 있고, `body`(본문 속·한 줄뿐인 답)면 지우지 말고 반려한다.
       `head`·`tail` 은 맞춤 전체가 그 한 줄 안에 있을 때만이다 — 맞춤이 여러 줄에 걸친 흘림은 한 줄만 지워서는 남으므로 `body`(반려)다.
  비용  읽을 수 있는 길이(`reply_limit`, 기본 본문 1만 2천 자·제목 1천 자 이하)를 넘으면 읽지 않고 막는다. 공백·줄바꿈이 200자를 넘게 이어져도 읽지 않고 막는다. 그 상한 안의 글은 몇 초를 넘지 않는다(검증 실측 최악 0.2~1초, PC·입력에 따라 다름) —
       표 11번의 `[대상` 되풀이와 NFKC 정규화는 제곱 꼴이라 상한을 올리려면 다시 잰다(시험이 병적 입력으로 잰다).
  가져오기  이 모듈을 가져오면 기존 `service/gate.py` 를 거쳐 벤더 `pipeline` 이 올라오고 `vendor/` 가 `sys.path` 에 들어간다(`content/quality_rules.py` 만 가져오면 아니다) — 새 코드는 `vendor/` 파일을 직접 쓰지 않는다.
       또 번호 모양 검사는 사진 모듈(`content/photo_manifest.personal_number_problem`)을 재사용하므로 소스를 훑는 시험 둘(`MODULE_USERS`·`PHOTO_FILES`)의 허용 목록에 한 줄씩 있다.
이 파일의 이유 코드·표는 `content/quality_rules.py` 에 있다(이 층은 그것을 부르기만 한다).
"""
from __future__ import annotations

import re
from collections.abc import Iterable

from ..check import claims, garbage
from ..content import quality_rules as rules
from ..content.photo_manifest import personal_number_problem
from ..security import scan, shape
from ..security.mask import _strip_invisible
from .gate import local_path_problem

MAX_LOCALIZE_LINES = 400                       # 글 전체에서 걸린 검사를 줄마다 다시 불러 위치를 찾는 줄 수의 상한(넘으면 글 전체 구간 하나로 알린다)
_NEWLINE = re.compile(r"\r\n|\n|\r")           # `security.scan` 이 줄을 세는 방식
_LABEL = re.compile(r"^[ \t]*(?P<name>소제목|문단|목록)[ \t]*[:：][ \t]*")
_REPEATS = ("dup_word", "dup_sentence")


def _listing(value, name):
    """글 하나는 하나짜리 목록으로, None 은 빈 목록으로, 목록 같은 것은 목록으로 — 낱말·경로 하나를 글자 하나하나로 쪼개 읽어 검사가 조용히 꺼지는 실수를 막는다. 글도 목록도 아니면 ValueError(부르는 쪽의 실수)."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (bytes, bytearray)) or not isinstance(value, Iterable):
        raise ValueError(f"{name} 는 글이나 목록이어야 한다")
    return list(value)


def _finding(view, code, detail, label, start, end, *, short="", edge=""):
    return rules.make_finding(code, detail, label, start, end, view.line_of(start) + 1, short=short, edge=edge)


def _whole(code, chars, limit, detail=""):
    return rules.make_verdict([rules.make_finding(code, detail, rules.CODE_LABELS[code], 0, chars, 1)], chars, limit)


def _located(view, predicate):
    """검사 함수가 글 전체에서 참이면 줄마다 다시 불러 걸린 줄들의 구간을 찾는다 — 줄이 너무 많거나 줄 하나로는 안 걸리면(여러 줄에 걸친 근거) 글 전체 구간 하나."""
    if not predicate(view.text):
        return []
    if len(view.lines) <= MAX_LOCALIZE_LINES:
        spans = [view.span_of_line(index) for index, line in enumerate(view.lines) if line.strip() and predicate(line)]
        if spans:
            return spans
    return [(0, len(view.text))]


def _secret_findings(view):
    """키 모양(여섯 가지)·'이름: 값' 꼴 비밀·긴 영문 숫자 덩어리 — 걸린 글은 담지 않고 위치와 종류만 담는다."""
    text, found = view.text, []
    exact = scan.scan_secrets(text)
    if exact:
        starts = [0] + [match.end() for match in _NEWLINE.finditer(text)]
        for item in exact:
            base = starts[item.line - 1]
            found.append(_finding(view, rules.CODE_SECRET, item.kind, scan.KIND_LABELS[item.kind] + " 모양", base + item.col_start - 1, base + item.col_end))
    named = shape.named_secret_spans(text)
    for start, end in named:
        found.append(_finding(view, rules.CODE_SECRET, "named", "이름 뒤에 키·비밀번호처럼 보이는 값이 있어요", start, end))
    if not named and shape.named_secret_spans(_strip_invisible(text)):
        found.append(_finding(view, rules.CODE_SECRET, "named", "이름 뒤에 키·비밀번호처럼 보이는 값이 있어요", 0, len(text)))
    if shape.looks_secret(text):
        for start, end in _located(view, shape.looks_secret):
            if not any(start <= item.start and item.end <= end for item in found):          # 정확한 구간을 이미 알렸으면 그 줄 전체를 또 알리지 않는다
                found.append(_finding(view, rules.CODE_SECRET, "shape", "키처럼 길게 이어진 영문·숫자 덩어리가 있어요", start, end))
    return found


def _leak_findings(view):
    first, last = view.content_lines()
    hits, spanning = rules.leak_scan(view)
    found = []
    for hit in hits:
        if (hit.rule, hit.line) in spanning:
            edge = rules.EDGE_BODY                                 # 맞춤이 여러 줄에 걸쳤다 — 한 줄만 지워서는 조각이 남으므로 반려한다
        elif first < last and hit.line - 1 == first:
            edge = rules.EDGE_HEAD
        elif first < last and hit.line - 1 == last:
            edge = rules.EDGE_TAIL
        else:
            edge = rules.EDGE_BODY
        found.append(_finding(view, rules.CODE_AI_LEAK, f"leak-{hit.rule:02d}", rules.AI_LEAK_RULES[hit.rule - 1].label, hit.start, hit.end, edge=edge))
    return found


def _phrase_findings(view, kind, phrases):
    found = []
    hits = rules.title_ban_hits(view, phrases) if kind == rules.KIND_TITLE else rules.forbidden_hits(view, phrases)
    for hit in hits:
        if hit.table == rules.TABLE_TITLE:
            found.append(_finding(view, rules.CODE_TITLE_BAN, f"title-{hit.rule:02d}", rules.TITLE_BAN_RULES[hit.rule - 1].label, hit.start, hit.end))
        else:
            found.append(_finding(view, rules.CODE_FORBIDDEN, f"forbidden-{hit.rule}", "블로그에서 금지한 표현", hit.start, hit.end))
    return found


def _sentence_spans(text, sentences):
    """`claims.split_sentences` 가 나눈 문장들의 원문 구간 — 문장은 원문의 조각이고 차례대로 나오므로 앞에서부터 찾아 나간다."""
    spans, cursor = [], 0
    for sentence in sentences:
        at = text.find(sentence, cursor)
        if at < 0:
            spans.append((cursor, len(text)))
            continue
        spans.append((at, at + len(sentence)))
        cursor = at + len(sentence)
    return spans


def _claim_findings(view, experience_given, user_sentences):
    sentences = claims.split_sentences(view.text)
    spans = _sentence_spans(view.text, sentences)
    scanned = [_LABEL.sub("", sentence, count=1) for sentence in sentences]              # 줄 머리 표지는 떼고 살핀다(사용자 문장과 견줄 때 표지가 끼면 같은 문장으로 안 본다)
    found = []
    for claim in claims.find_claims(scanned, experience_given=experience_given, user_sentences=user_sentences):
        start, end = spans[claim.position]
        if claims.is_violation(claim.category):
            found.append(_finding(view, rules.CODE_EXPERIENCE, claim.category, claims.LABELS.get(claim.category, rules.CODE_LABELS[rules.CODE_EXPERIENCE]), start, end))
        else:
            found.append(_finding(view, rules.CODE_FACT_CHECK, claim.category, claims.LABELS.get(claim.category, rules.CODE_LABELS[rules.CODE_FACT_CHECK]), start, end, short=rules.FACT_SHORT.get(claim.category, "")))
    return found


def _unlabelled(text):
    """줄 머리 표지(`소제목:`·`문단:`·`목록:`)를 같은 길이의 공백으로 바꾼 글 — 글 모양 점검이 표지 때문에 같은 문장을 다른 문장으로 보지 않게(길이가 그대로라 위치도 그대로다)."""
    return "\n".join(_LABEL.sub(lambda match: " " * len(match.group()), line, count=1) for line in text.split("\n"))


def _shape_findings(view, kind):
    report = garbage.scan(view.text, "") if kind == rules.KIND_TITLE else garbage.scan("", _unlabelled(view.text))
    if report.skipped:
        return [_finding(view, rules.CODE_TOO_LONG, "", rules.CODE_LABELS[rules.CODE_TOO_LONG], 0, len(view.text))]
    found = []
    for item in report.findings:
        for _, start, end in item.spans:
            if item.kind in _REPEATS:
                found.append(_finding(view, rules.CODE_REPEAT, item.kind, rules.SHAPE_LABELS.get(item.kind, rules.CODE_LABELS[rules.CODE_REPEAT]), start, end))
            else:                                                       # 모르는 새 종류도 막는다(실패 닫힘) — 이름만 일반 문구
                found.append(_finding(view, rules.CODE_BROKEN_SHAPE, item.kind, rules.SHAPE_LABELS.get(item.kind, rules.CODE_LABELS[rules.CODE_BROKEN_SHAPE]), start, end))
    return found


def _number_findings(view, grounded):
    allowed = rules.number_keys(grounded) if isinstance(grounded, str) else frozenset(rules.number_key(str(item)) for item in grounded)
    return [_finding(view, rules.CODE_UNGROUNDED_NUMBER, "number", rules.CODE_LABELS[rules.CODE_UNGROUNDED_NUMBER], start, end)
            for key, start, end in rules.numbers_in(view.text) if key not in allowed]


def _structure_findings(view, kind, profile):
    """본문은 문단(`문단:` 표지가 있거나 표지가 없는 줄)마다 길이를, 제목은 줄마다 길이를 프로필 기준과 견준다 — 확인 권장일 뿐 막지 않는다."""
    if kind == rules.KIND_TITLE:
        limit = rules.profile_value(profile, "max_title_chars")
        return [_finding(view, rules.CODE_TITLE_LENGTH, "title_long", rules.CODE_LABELS[rules.CODE_TITLE_LENGTH], *view.span_of_line(index))
                for index, line in enumerate(view.lines) if len(line.strip()) > limit]
    lines, lengths = [], []
    for index, line in enumerate(view.lines):
        label = _LABEL.match(line)
        body = line[label.end():] if label else line
        if not body.strip() or (label and label.group("name") != "문단"):
            continue                                                       # 소제목·목록 항목은 문단이 아니다
        lines.append(index)
        lengths.append(len(body.strip()))
    return [_finding(view, rules.CODE_STRUCTURE, problem.kind, rules.STRUCT_LABELS[problem.kind], *view.span_of_line(lines[problem.index]))
            for problem in rules.structure_problems(None, lengths, None, profile)]


def check_ai_reply(reply, *, kind=rules.KIND_BODY, profile=None, forbidden=(), experience_given=False, user_sentences=(), local_paths=(), grounded_numbers=None, target_chars=None):
    """AI 가 준 답(글 조각) 하나를 통과·막힘·확인 권장으로 가른다 — 계약은 이 파일 맨 위 설명."""
    limit = rules.reply_limit(kind, target_chars, profile)
    extra = _listing(forbidden, "forbidden")                                   # 인자 모양은 답을 보기 전에 가린다 — 답 내용에 따라 실수가 나왔다 안 나왔다 하지 않게
    paths = _listing(local_paths, "local_paths")
    grounded = grounded_numbers if grounded_numbers is None or isinstance(grounded_numbers, str) else _listing(grounded_numbers, "grounded_numbers")
    if not isinstance(reply, str):
        return _whole(rules.CODE_NOT_TEXT, 0, limit)
    chars = len(reply)
    if chars > limit:
        return _whole(rules.CODE_TOO_LONG, chars, limit)                      # 읽지 않는다 — 길이만 본다
    view = rules.TextView(reply)
    if not view.norm.strip():
        return _whole(rules.CODE_EMPTY, chars, limit)
    if rules.has_long_whitespace_run(view.norm):
        return _whole(rules.CODE_WHITESPACE, chars, limit)                    # 줄 머리 규칙이 제곱 시간이 되는 모양 — 읽지 않는다
    phrases = (_listing(getattr(profile, "forbidden_phrases", None), "forbidden_phrases") if profile is not None else []) + extra
    found = _secret_findings(view)
    for start, end in _located(view, lambda part: local_path_problem(part, paths)):
        found.append(_finding(view, rules.CODE_LOCAL_PATH, "path", rules.CODE_LABELS[rules.CODE_LOCAL_PATH], start, end))
    for start, end in _located(view, lambda part: personal_number_problem(part) is not None):
        found.append(_finding(view, rules.CODE_PERSONAL_NUMBER, "number", rules.CODE_LABELS[rules.CODE_PERSONAL_NUMBER], start, end))
    found += _leak_findings(view)
    found += _phrase_findings(view, kind, phrases)
    found += _claim_findings(view, experience_given, user_sentences)
    found += _shape_findings(view, kind)
    if grounded is not None:
        found += _number_findings(view, grounded)
    found += _structure_findings(view, kind, profile)
    return rules.make_verdict(found, chars, limit)


__all__ = ["check_ai_reply"]
