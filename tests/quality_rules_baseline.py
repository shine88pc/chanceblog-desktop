"""기존 흐름의 판정을 같은 입력으로 모아 보는 도구(시험이 아니라 시험의 재료) — AI-4 관문 강화의 '기존 이유 코드 불변' 표.

`collect()` 는 이 갈래가 **건드리지 않는** 기존 흐름 — Pages 발행 전 검사(`service.gate`)·네이버 복사 패키지의 경고(`render.naver`·`check.profile_options`)·
지어내지 않기(`check.claims`)·글 모양 점검(`check.garbage`) — 에 정해진 입력 몇십 개를 넣어 결과를 글자·숫자·목록뿐인 사전으로 돌려준다.
`tests/fixtures/existing_verdicts_a8001c3.json` 은 같은 입력을 **갈래 시작 때의 앱 main `a8001c39`** 에서 모은 것이고
`tests/test_quality_rules_existing.py` 가 지금 나무의 결과와 글자 그대로 견준다 — 새 표(`content/quality_rules.py`)를 만든 일이 기존 판정을 하나라도 바꾸면 빨개진다.
입력에는 새 표가 걸러 낼 말('죄송'·`**`·`# `·'후기'·'대박' …)을 일부러 넣었다: 기존 흐름이 그 말에 **여전히 아무 말도 하지 않아야** 한다(새 표는 'AI 결과 검사'에서만 막는다).
네트워크·파일 쓰기가 없다.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import service_support as ss  # noqa: E402

from chanceblog_desktop.check import claims, garbage, profile_options  # noqa: E402
from chanceblog_desktop.content.model import ContentProject  # noqa: E402
from chanceblog_desktop.content.profiles import NaverProfile  # noqa: E402
from chanceblog_desktop.render.naver import build_package  # noqa: E402
from chanceblog_desktop.render.pages import render_pages_post  # noqa: E402
from chanceblog_desktop.service import gate  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
BASE_COMMIT = "a8001c39a187c448f351d729aeabf02c4a5baa22"

# (이름, 본문에 덧붙이는 말) — 새 표가 거르는 말 가운데 Pages 의 기존 AI 흘림 여섯 개(`gate.LEAK_PATTERNS`)에 없는 것을 일부러 많이 넣었다
PAGES_EXTRAS = (
    ("clean", ""),
    ("ai_persona", "저는 AI 로서 도와드립니다."),
    ("english_persona", "As an AI language model I cannot do that."),
    ("lorem", "lorem ipsum dolor sit amet."),
    ("topic_placeholder", "오늘의 주제는 {topic} 입니다."),
    ("target_bracket", "[대상 독자]를 위한 글입니다."),
    ("title_label_line", "제목: 안녕하세요"),
    ("sorry", "죄송합니다. 다시 설명해 드릴게요."),
    ("polite_opening", "물론이죠! 알겠습니다."),
    ("requested_blog", "요청하신 블로그 글입니다."),
    ("next_is_draft", "다음은 블로그 글 초안입니다."),
    ("todo", "todo: 나중에 채우기"),
    ("bold", "**굵게** 쓴 문장입니다."),
    ("heading_line", "# 소제목 줄"),
    ("fence", "```\n코드\n```"),
    ("local_path", r"원본은 C:\Users\운영자\Desktop\원고.md 에 있습니다."),
)

TITLES = ("겨울철 실내 습도 관리", "대박 사건!!", "충격 후기", "비밀번호 관리 요령", "절대 놓치지 마세요", "최고의 순위 TOP 10", "")

NAVER_CASES = (
    ("plain", "아침 습관", "첫 문단입니다. 두 번째 문장입니다.", ()),
    ("forbidden_title", "아침 후기", "첫 문단입니다.", ("후기",)),
    ("forbidden_body", "아침 습관", "여기에 대박 이라는 말이 있습니다.", ("대박",)),
    ("leaky_body", "아침 습관", "죄송합니다. 요청하신 글입니다.\n\n**굵게** 쓴 말\n\n# 소제목\n\n물론이죠! 알겠습니다.", ()),
    ("banned_looking_title", "대박 충격 후기!!", "첫 문단입니다.", ()),
    ("long_title", "가" * 80, "첫 문단입니다.", ()),
    ("long_paragraph", "아침 습관", "문장입니다. " * 60, ()),
    ("short_body", "아침 습관", "짧아요.", ()),
)

CLAIM_TEXTS = (
    "직접 사용해 보니 정말 편했어요.",
    "지난주에 제주도에 다녀왔습니다.",
    "어제 새로 나온 제품을 구매했어요.",
    "이 방법으로 한 달에 100만 원을 벌었습니다.",
    "써 보니 피로가 확 풀렸어요.",
    "친구가 그러더라고요. 이 방법이 최고라고.",
    "제 지인 김민수 씨는 이 방법으로 성공했습니다.",
    "가격은 12,000원입니다.",
    "2026년 3월에 출시됩니다.",
    "오전 9시에 시작합니다.",
    "이용자의 80%가 만족했습니다.",
    "환기는 하루에 한 번이면 충분해요.",
    "사용해 보세요. 구매했다면 영수증을 보관하세요.",
    "죄송합니다. 다시 설명해 드릴게요.",
)

GARBAGE_TEXTS = (
    ("clean", "습도는 사람이 쾌적하게 느끼는 범위가 있어요. 환기를 자주 하세요."),
    ("replacement", "깨진 글자 " + chr(0xFFFD) + " 가 있어요."),
    ("zero_width", "보이지" + chr(0x200B) + "않는 글자가 있어요."),
    ("control", "제어 문자" + chr(7) + "가 있어요."),
    ("entity", "공백&nbsp;엔티티가 있어요."),
    ("fence", "앞 문장입니다.\n```\n코드\n```\n뒤 문장입니다."),
    ("placeholder", "이름은 {{name}} 입니다."),
    ("dup_word", "정말 정말 정말 좋아요."),
    ("dup_sentence", "같은 문장이 두 번 나옵니다. 같은 문장이 두 번 나옵니다."),
    ("bold_and_heading", "**굵게**\n# 제목 줄\n죄송합니다."),
)


def _pages_text(extra):
    body = ss.ko_text(extra=extra)
    project = ContentProject.new("제목", body, now="2026-11-02T00:00:00Z")
    params = ss.KO_PARAMS
    return render_pages_post(project, category=params.category, lang="ko", image_url=params.image_url, tags=params.tags, now=ss.NOW).text


def _pages_cases():
    out = {}
    for name, text in (("fixture_ko", (FIXTURES / "chance_post_ko.md").read_text(encoding="utf-8")), ("fixture_en", (FIXTURES / "chance_post_en.md").read_text(encoding="utf-8"))):
        report = gate.run_gates(text)
        out[name] = {"ok": report.ok, "codes": list(report.codes()), "warnings": list(report.warnings), "chars": report.chars}
    for name, extra in PAGES_EXTRAS:
        report = gate.run_gates(_pages_text(extra))
        out["extra_" + name] = {"ok": report.ok, "codes": list(report.codes()), "warnings": list(report.warnings), "chars": report.chars}
    return out


def _naver_cases():
    out = {}
    for name, title, body, forbidden in NAVER_CASES:
        profile = NaverProfile(key="naver_a", display_name="블로그 A", blog_url="https://blog.naver.com/example_a", default_tags=("아침",), forbidden_phrases=forbidden)
        package = build_package(profile, title=title, body=body)
        out[name] = {"title": package.title, "chars": package.chars, "paragraphs": package.paragraphs, "warnings": list(package.warnings), "options": list(profile_options.option_warnings(profile, package))}
    return out


def collect():
    """기존 흐름의 판정 모음 — 글자·숫자·목록·사전뿐이라 JSON 으로 바로 쓸 수 있다."""
    return {
        "_source": BASE_COMMIT,
        "constants": {
            "pages_leak_patterns": list(gate.LEAK_PATTERNS), "pages_length_min": dict(gate.LENGTH_MIN), "claim_violations": list(claims.VIOLATIONS), "claim_reviews": list(claims.REVIEWS),
            "garbage_kinds": list(garbage.KINDS), "garbage_max_scan": garbage.MAX_SCAN_CHARS,
        },
        "pages": _pages_cases(),
        "titles": {title or "(빈 제목)": list(gate.title_problems(title)) for title in TITLES},
        "naver": _naver_cases(),
        "claims": {text: [list(claim) for claim in claims.find_claims(text)] for text in CLAIM_TEXTS},
        "garbage": {name: {"findings": [[item.kind, item.sub, [list(span) for span in item.spans], item.repeats, item.adjacent] for item in garbage.scan("", text).findings], "skipped": garbage.scan("", text).skipped}
                    for name, text in GARBAGE_TEXTS},
    }


if __name__ == "__main__":
    import json
    print(json.dumps(collect(), ensure_ascii=False, indent=1, sort_keys=True))
