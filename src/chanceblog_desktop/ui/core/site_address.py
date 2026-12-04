"""GitHub Pages 공개 주소를 저장소 연결 설정(올리는 곳 주소의 소유자·저장소 이름)에서 만드는 순수 규칙 — INPUTS-2 A(운영자 확인 073 ①, 설계 `docs/UI_INPUTS.md` 2절·4-2절, 결정 D-1122).

블로그 관리의 'GitHub Pages' 칸에 **미리 채워 줄 제안 주소**를 만든다(고칠 수 있다 — 칸은 그대로 남는다). 글자만 다루는 순수 함수라 접속·파일 읽기·설정 읽기가 없다: 저장소 연결 설정을 읽는 일은 호출하는 쪽(화면 어댑터, B 단계)의 몫이고
이 파일은 그 설정에 적힌 글(`origin`)이나 소유자·저장소 이름 글자를 받아 주소를 만들 뿐이다. 사이트에 실제로 접속해 주소를 확인하지 않는다.

규칙(시험이 못박는다):
  · 소유자 이름은 GitHub 계정 이름 규칙 — 영문·숫자와 하이픈, 39자 이하, 처음·끝에 하이픈이 없고 하이픈이 이어지지 않는다. 저장소 이름은 영문·숫자·`_`·`-`·`.`, 100자 이하, 점으로 시작하지 않고 `.git` 으로 끝나지 않는다.
    **하나라도 맞지 않으면 주소를 만들지 않는다**(빈 글 — 칸은 지금처럼 빈 채로 둔다).
  · 저장소 이름이 `<소유자>.github.io`(대소문자 무시)이면 사용자 사이트라서 **맨 위 주소**(그 호스트의 `/`), 그 밖의 저장소는 프로젝트 사이트라서 그 호스트에 `/<저장소>/` 를 붙인 주소다. 주소는 모두 https 로 시작하고 `/` 로 끝난다.
    주소의 호스트는 GitHub Pages 가 쓰는 대로 **소문자**이고, 저장소 이름은 적힌 대로(대소문자 그대로) 길에 넣는다.
  · 올리는 곳 주소는 GitHub 의 세 모양만 받는다: https 주소(`github.com/<소유자>/<저장소>[.git]` 꼴 — 사용자 정보가 앞에 붙은 것·끝의 `/` 포함), `git@github.com:<소유자>/<저장소>[.git]`, `ssh://git@github.com/<소유자>/<저장소>[.git]`.
    다른 호스트·`http`·경로가 더 있는 것·질의·`#`·포트·공백이나 줄바꿈이 든 글은 받지 않는다.

**알려진 한계**: 사이트가 사용자 지정 도메인(`CNAME`)이거나 Jekyll `baseurl` 이 저장소 이름과 다르면 만들어 준 주소가 틀릴 수 있다 — 그래서 '채워 주고 고칠 수 있게' 만 하고, 주소가 맞는지는 이 앱이 확인하지 않는다(확인하려면 사이트에 접속해야 한다).
"""
from __future__ import annotations

import re

OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}")        # 1–39자, 영문·숫자와 하이픈 — 처음·끝 하이픈과 이어진 하이픈 없음
REPO = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}")                         # 1–100자, 처음이 점이 아님(`.`·`..`·숨은 이름 거절)
ORIGIN = re.compile(
    r"(?:https://(?:[^\s/@]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)(?P<owner>[A-Za-z0-9-]{1,39})/(?P<repo>[A-Za-z0-9._-]{1,100}?)(?:\.git)?/?",
    re.IGNORECASE | re.ASCII)                                                  # 영문 대소문자만 같게 본다(ASCII 가 없으면 `ı`·`ſ`·켈빈 기호 같은 닮은 글자도 맞는 글자로 본다)
PAGES_SUFFIX = ".github.io"
MAX_ORIGIN = 300                                                               # 이보다 긴 글은 보지도 않는다


def site_address(owner, repo):
    """소유자·저장소 이름 → 공개 주소 글(https 로 시작하고 `/` 로 끝난다), 맞지 않으면 빈 글."""
    if not isinstance(owner, str) or not isinstance(repo, str):
        return ""
    if OWNER.fullmatch(owner) is None or REPO.fullmatch(repo) is None or repo.lower().endswith(".git"):
        return ""
    host = owner.lower() + PAGES_SUFFIX
    if repo.lower() == host:
        return f"https://{host}/"                                              # 사용자 사이트 — 저장소 이름이 곧 사이트 이름이라 맨 위 주소다
    return f"https://{host}/{repo}/"


def address_from_origin(origin):
    """저장소 연결 설정의 올리는 곳 주소 글 → 공개 주소 글(https 로 시작하고 `/` 로 끝난다), 받을 수 없는 모양이면 빈 글."""
    if not isinstance(origin, str) or not origin or len(origin) > MAX_ORIGIN:
        return ""
    found = ORIGIN.fullmatch(origin)
    return site_address(found["owner"], found["repo"]) if found else ""
