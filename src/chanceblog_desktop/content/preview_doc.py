"""초안 미리보기 문서(HTML) 만들기 — 순수 함수(결정 D-1215). 파일·네트워크·시계·무작위·화면 없음, 같은 입력은 늘 같은 글자다.

테스트 단계에서 네이버 임시저장 없이, 사용자가 첨부한 사진을 포함한 초안 내용을 운영자가 직접 보고 공유할 수 있게
`초안 작성` 화면의 `미리보기 문서 저장` 이 만드는 **한 파일짜리 HTML 문서**의 본문이다.

규칙:
  · **글자는 모두 이스케이프한다** — 제목·본문·태그·사진 설명 글에 HTML 태그처럼 보이는 글이 있어도 글자 그대로 보인다(서식으로 읽히지 않는다).
  · **사진 자리는 본문 속 `{{사진 N}}` 자리다** — 그 자리에 사진 그림(`<figure>`)을 넣는다. 본문에 자리가 없는(아직 확인하지 않은 등) 사진은
    글 끝 `첨부한 사진` 절에 차례로 담는다 — 첨부한 사진이 미리보기에서 빠지지 않게.
  · 사진 자료가 없거나(`src` 가 빈 글) 목록에 없는 자리는 `사진 N — 미리보기에 넣지 못했어요.` 로 자리를 남긴다(조용히 빠지지 않는다).
  · 받는 사진 자료(`PreviewImage`)의 `src` 는 서비스가 만든 `data:` 주소(미리보기용으로 줄인 그림) 또는 빈 글이다 — 경로를 그대로 쓰지 않는다.
  · 파일 이름은 시각으로만 만든다 — 사용자가 준 제목은 파일 이름이 되지 않는다(`초안-미리보기-YYYYMMDD-HHMMSS.html`).
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass

from . import photo_manifest as pm

PLACEHOLDER = pm.PLACEHOLDER                                  # 정확한 `{{사진 N}}` 만 사진 자리로 본다(사진 정보와 같은 규칙)
DEFAULT_NOTE = "이 문서는 초안 미리보기예요. 네이버에는 저장하지 않았어요."
TITLE_EMPTY = "제목이 없는 초안"
BODY_EMPTY = "본문이 비어 있어요."
_MOMENT = re.compile(r"[0-9]{8}-[0-9]{6}")
_NAME = "초안-미리보기-{moment}.html"
_NAME_PLAIN = "초안-미리보기.html"

_STYLE = (
    "body{margin:0;padding:24px 16px;background:#f4f5f7;color:#1d2330;"
    "font-family:'Malgun Gothic','Apple SD Gothic Neo',system-ui,sans-serif;line-height:1.7}"
    "article{max-width:760px;margin:0 auto;background:#ffffff;padding:32px 28px;border-radius:12px}"
    "h1{font-size:24px;line-height:1.35;margin:0 0 16px}"
    "h2{font-size:18px;margin:32px 0 12px}"
    "p{margin:0 0 14px;word-break:break-word}"
    ".note{color:#5b6474;font-size:13px;border-left:3px solid #c8cdd6;padding-left:10px}"
    ".tags{color:#2f5d9a;font-size:14px}"
    ".missing{color:#8a5a00;background:#fff6e0;padding:8px 10px;border-radius:8px}"
    "figure{margin:18px 0;text-align:center}"
    "figure img{max-width:100%;height:auto;border-radius:8px}"
    "figcaption{color:#5b6474;font-size:13px;margin-top:6px}"
)


@dataclass(frozen=True)
class PreviewImage:
    """미리보기에 넣을 사진 한 장 — `number` 는 본문의 `{{사진 N}}` 번호, `src` 는 `data:` 주소(넣지 못했으면 빈 글), `alt`·`caption` 은 사진 설명 글이다."""
    number: int
    src: str = ""
    alt: str = ""
    caption: str = ""


def escape(text):
    """HTML 글자로 안전하게 — 태그·따옴표를 글자 그대로 보이게 바꾼다."""
    return html.escape(str(text), quote=True)


def sniff_mime(head):
    """파일 앞 12바이트 → 미리보기 문서에 담을 그림의 형식 이름(`image/jpeg`·`image/png`·`image/webp`), 그 밖은 빈 글."""
    if not isinstance(head, (bytes, bytearray, memoryview)):
        return ""
    head = bytes(head[:12])
    if head[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return ""


def file_name(moment):
    """미리보기 문서의 파일 이름 — `moment` 는 한국 시각 `YYYYMMDD-HHMMSS`(앱이 만든 숫자)다. 모양이 다르면 시각 없는 이름이다."""
    return _NAME.format(moment=moment) if isinstance(moment, str) and _MOMENT.fullmatch(moment) else _NAME_PLAIN


def _paragraphs(text):
    """평문 본문 → `<p>` 문단들. 빈 줄로 문단을 가르고 문단 안의 줄바꿈은 `<br>` 로 남긴다(글자는 하나도 고치지 않는다)."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = [block for block in re.split(r"\n\s*\n", normalized) if block.strip()]
    return ["<p>" + "<br>\n".join(escape(line) for line in block.split("\n")) + "</p>" for block in blocks]


def _figure(image):
    """사진 한 장 → 그림과 설명 글. 넣을 그림이 없으면 자리표시 문단을 남긴다(조용히 빠지지 않는다)."""
    if not image.src:
        return f'<p class="missing">사진 {image.number} — 미리보기에 넣지 못했어요.</p>'
    alt = image.alt or image.caption or f"사진 {image.number}"
    caption = f"<figcaption>사진 {image.number}. {escape(image.caption)}</figcaption>" if image.caption else f"<figcaption>사진 {image.number}</figcaption>"
    return f'<figure><img src="{escape(image.src)}" alt="{escape(alt)}">{caption}</figure>'


def tags_line(tags):
    """태그 → `#태그` 한 줄. 태그가 없으면 빈 글."""
    items = [str(tag).strip() for tag in (tags or ()) if isinstance(tag, str) and str(tag).strip()]
    if not items:
        return ""
    return " ".join(tag if tag.startswith("#") else "#" + tag for tag in items)


def build_document(*, title, body, tags=(), images=(), note=DEFAULT_NOTE):
    """초안 미리보기 HTML 문서 한 장(UTF-8) — 제목·본문·태그·첨부 사진과 미리보기 안내 한 줄. 모든 글자는 이스케이프한다."""
    images = tuple(image for image in (images or ()) if isinstance(image, PreviewImage))
    by_number = {image.number: image for image in images}
    pieces, used = [], set()
    parts = PLACEHOLDER.split(body if isinstance(body, str) else "")
    for index, part in enumerate(parts):
        if index % 2 == 0:
            pieces.extend(_paragraphs(part))
        else:
            number = int(part)
            used.add(number)
            pieces.append(_figure(by_number.get(number, PreviewImage(number))))
    if not pieces:
        pieces.append(f'<p class="missing">{escape(BODY_EMPTY)}</p>')
    extras = [image for image in images if image.number not in used and image.src]
    if extras:
        pieces.append("<h2>첨부한 사진</h2>")
        pieces.extend(_figure(image) for image in extras)
    tags_text = tags_line(tags)
    if tags_text:
        pieces.append(f'<p class="tags">{escape(tags_text)}</p>')
    title_text = escape((title or "").strip() or TITLE_EMPTY)
    note_html = f'<p class="note">{escape(note)}</p>' if note else ""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{title_text}</title>\n<style>{_STYLE}</style>\n</head>\n<body>\n<article>\n"
        f"{note_html}<h1>{title_text}</h1>\n" + "\n".join(pieces) + "\n</article>\n</body>\n</html>\n"
    )


__all__ = ["BODY_EMPTY", "DEFAULT_NOTE", "PLACEHOLDER", "PreviewImage", "TITLE_EMPTY", "build_document", "escape", "file_name", "sniff_mime", "tags_line"]
