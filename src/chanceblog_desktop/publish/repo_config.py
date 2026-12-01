"""낯선 저장소 설정 검사(GITCFG, 결정 D-1030·D-1031) — 연결한 폴더의 `.git` 안 설정으로 git 이 프로그램을 실행하거나 접속처를 바꾸지 못하게 한다.

신뢰 가정은 '내가 만든 clone 만 연결한다' 이지만 사용자가 압축을 푼 폴더·남에게 받은 폴더를 고르면 깨진다. 그 폴더의 `.git/config` 한 줄(`core.fsmonitor`·`core.sshCommand`·`credential.helper`·`filter.<이름>.clean` …)이
앱이 부르는 git 에서 프로그램을 실행하게 만들 수 있다(독립 검증 S R-2: `core.fsmonitor` 가 `status` 에서 실행됨을 재현). 막는 길은 둘이다.

  1. **덮어쓰기** — 값 하나로 막을 수 있는 것(`core.fsmonitor`·`core.askPass`·설정 훅·서명 확인·하위 저장소 따라가기)은 모든 git 호출에 늘 붙는 `-c` 로 덮는다(`override_pairs` — `publish/gitrepo.py::_config_overrides` 가 쓴다).
  2. **거절** — 값을 덮을 수 없는 것(`credential.helper` 는 값을 더하는 키, `filter.*`·`diff.*`·`merge.*` 는 이름이 열려 있고, `include` 는 다른 파일을 끌어들인다)은 **git 을 돌리기 전에** 이 폴더의 `.git/config` 를 **글자로 읽어**
     (git 을 부르지 않고 `include` 도 따라가지 않는다) 위험한 줄이 있으면 `PAGES_LOCAL_REPO_INVALID`(사유 `config`)로 멈춘다. 오류에는 **고정된 설정 이름**만 담기고 값·명령 글·부분 이름(하위 이름)은 한 글자도 담기지 않는다.

위험 목록 + 시험으로 간다(허용 목록이 아니다 — `user.name`·`core.autocrlf`·`pull.rebase`·`remote.origin.url`·`branch.*`·`submodule.<이름>.url`·`active` 같은 정당한 설정은 거절하지 않는다). 예외는 설치된 도구가 낯선 폴더의 설정을 읽는 구역 `http`·`lfs`·`credential` — 허용 이름만 통과시킨다(독립 검증 S G-2). 목록 밖 새 키가 위험해질 가능성은 한계로 문서(docs/SECURITY.md)에 적었다.
이 모듈은 하위 프로세스·접속을 부르지 않고 파일을 **읽기만** 한다. 설정 글자 해석은 git 의 `config.c` 와 같은 규칙으로 하되 조금이라도 낯설면 읽을 수 없는 모양으로 보고 거절한다(git 이 읽는 줄을 우리가 놓치는 길을 막는다 — 해석 차이는
`tests/test_pages_repo_config.py` 가 진짜 git 의 `config --list` 와 견준다).
"""
from __future__ import annotations

import os
import re
import stat
import string
from pathlib import Path

from .. import fslink
from ..errors import AppError

MAX_CONFIG_BYTES = 1_000_000
REASON = "config"                                   # `PAGES_LOCAL_REPO_INVALID` 의 `사유` 칸에 담기는 고정 낱말(화면은 폴더 모양 낱말 넷 `length`·`control`·`network`·`url` 만 따로 다룬다)
_ALPHA = frozenset(string.ascii_letters)
_KEYCHARS = frozenset(string.ascii_letters + string.digits + "-")
_SPACE = " \t\r"                                    # 줄바꿈을 뺀 공백 — git 의 `isspace` 가 아는 것만(수직 탭·쪽 넘김은 읽을 수 없는 글자로 본다)
_NEWLINE = "\n"
_TRUE = frozenset({"true", "yes", "on", "1"})
_FALSE = frozenset({"false", "no", "off", "0"})

# 값 하나로 막는 설정 — 모든 git 호출에 `-c 키=값` 으로 붙는다. 사용자·저장소 설정이 무엇이든 이 값이 이긴다(명령줄은 설정 파일보다 앞선다).
#   core.fsmonitor            파일 감시 프로그램(훅 명령)을 `status`·`diff`·`add`·`merge` … 에서 실행한다 — 독립 검증 S R-2 재현. 거짓으로 덮는다.
#   core.askPass              비밀번호를 묻는 외부 프로그램(환경 변수 GIT_ASKPASS 가 없을 때 설정에서 읽는다). 빈 값으로 덮는다(환경 변수 쪽은 `_git_env` 가 이미 지운다).
#   merge.verifySignatures·log.showSignature   서명이 든 커밋을 만나면 `gpg.program` 을 실행하게 만드는 스위치 — 거짓으로 덮는다(commit.gpgsign·push.gpgSign 은 기존 덮어쓰기).
#   fetch.recurseSubmodules·submodule.recurse  받기·되돌리기가 하위 저장소(그 폴더의 `.git/config` 는 우리가 읽지 않는다)로 따라 들어가지 않게 한다.
#   diff.ignoreSubmodules·status.submoduleSummary   `status` 가 채워진 하위 저장소 안에서 git 을 한 번 더 돌려 그곳의 설정(`core.fsmonitor`·`filter.*.clean`)을 읽지 않게 하는 **기본값**이다. 설정 `submodule.<이름>.ignore`(`.gitmodules` 한 줄이면 된다)가
#                                              이 기본값을 이기므로(독립 검증 S G-1) `status` 를 부르는 모든 곳이 명령줄 `--ignore-submodules=all` 도 함께 준다(명령줄은 설정을 이긴다). 받을 파일 목록(`diff --raw HEAD origin/main`)은 이 기본값이
#                                              하위 저장소 포인터 변경까지 가려 버리므로 그 호출만 `--ignore-submodules=none` 을 준다. 소스 훑기 시험이 `status` 호출마다 `all` 이 있는지, 작업 폴더를 읽는 `diff` 가 없는지(색인↔트리 `diff --cached` 와 트리↔트리만 있다) 본다.
#   core.useReplaceRefs   `refs/replace/…` 가 읽는 쪽의 객체를 가짜 커밋으로 바꿔치지 못하게 한다(독립 검증 S G-8) — 환경 변수 `GIT_NO_REPLACE_OBJECTS=1` 도 `_git_env` 가 함께 준다.
NEUTRALIZED = (("core.fsmonitor", "false"), ("core.askPass", ""), ("merge.verifySignatures", "false"), ("log.showSignature", "false"), ("fetch.recurseSubmodules", "false"), ("submodule.recurse", "false"),
               ("diff.ignoreSubmodules", "all"), ("status.submoduleSummary", "false"), ("core.useReplaceRefs", "false"))
# git 문서(githooks)의 훅 이벤트 28개 — 설정에 적는 훅(`hook.<이름>.command`, git 2.54 부터)은 `core.hooksPath` 로는 안 꺼지고 이벤트마다 `hook.<이벤트>.enabled=false` 로만 꺼진다.
HOOK_EVENTS = ("applypatch-msg", "pre-applypatch", "post-applypatch", "pre-commit", "pre-merge-commit", "prepare-commit-msg", "commit-msg", "post-commit", "pre-rebase", "post-checkout", "post-merge", "pre-push",
               "pre-receive", "update", "proc-receive", "post-receive", "post-update", "reference-transaction", "push-to-checkout", "pre-auto-gc", "post-rewrite", "sendemail-validate", "fsmonitor-watchman",
               "p4-changelist", "p4-prepare-changelist", "p4-post-changelist", "p4-pre-submit", "post-index-change")


def override_pairs():
    """`-c` 로 붙일 `키=값` 글들(`NEUTRALIZED` 와 훅 이벤트별 끄기)."""
    return [f"{key}={value}" for key, value in NEUTRALIZED] + [f"hook.{event}.enabled=false" for event in HOOK_EVENTS]


# ---- git 설정 글자 해석(config.c 와 같은 규칙, 낯설면 거절) --------------------------------------------------------------------------------------
class ConfigSyntaxError(ValueError):
    """git 이 읽을 수 없거나 우리가 같은 뜻으로 읽는다고 믿을 수 없는 설정 글자."""


def _extended_name(section, char, text, index):
    """`[구역 "하위 이름"]` 꼴 — 구역 이름 뒤 공백을 만났을 때 이어서 읽는다 → (키 앞머리, 다음 위치). 하위 이름은 따옴표 안의 글 그대로(역슬래시 뒤 글자는 그 글자)다."""
    while char in _SPACE or char == _NEWLINE:
        if char == _NEWLINE:
            raise ConfigSyntaxError("구역 이름이 줄 끝에서 끊김")
        char = text[index]
        index += 1
    if char != '"' or not section:
        raise ConfigSyntaxError("구역 이름 뒤 낯선 글자")
    sub = []
    while True:
        char = text[index]
        index += 1
        if char == _NEWLINE:
            raise ConfigSyntaxError("하위 이름이 줄 끝에서 끊김")
        if char == '"':
            break
        if char == "\\":
            char = text[index]
            index += 1
            if char == _NEWLINE:
                raise ConfigSyntaxError("하위 이름이 줄 끝에서 끊김")
        sub.append(char)
    if text[index] != "]":
        raise ConfigSyntaxError("하위 이름 뒤 낯선 글자")
    return section + "." + "".join(sub) + ".", index + 1


def _base_name(text, index):
    """`[` 다음부터 `]` 까지 → (키 앞머리, 다음 위치). 앞머리는 `core.` 나 `remote.Origin.` 꼴(구역은 소문자, 하위 이름은 따옴표 안이면 그대로·점으로 이으면 소문자)."""
    name = []
    while True:
        char = text[index]
        index += 1
        if char == "]":
            break
        if char in _SPACE or char == _NEWLINE:
            return _extended_name("".join(name), char, text, index)
        if char not in _KEYCHARS and char != ".":
            raise ConfigSyntaxError("구역 이름에 낯선 글자")
        name.append(char.lower())
    section = "".join(name)
    if not section or section.startswith(".") or section.endswith(".") or ".." in section:
        raise ConfigSyntaxError("빈 구역 이름")
    return section + ".", index


def _value(text, index):
    """`=` 다음부터 줄 끝까지의 값(따옴표·역슬래시·줄 이음·뒷부분 주석을 git 처럼 풀어서) → (값, 다음 위치)."""
    out, quote, comment, space = [], False, False, 0
    escapes = {"t": "\t", "b": "\x08", "n": "\n", "\\": "\\", '"': '"'}
    while True:
        char = text[index]
        index += 1
        if char == _NEWLINE:
            if quote:
                raise ConfigSyntaxError("닫히지 않은 따옴표")
            return "".join(out), index
        if comment:
            continue
        if char in _SPACE and not quote:
            if out:
                space += 1
            continue
        if not quote and char in "#;":
            comment = True
            continue
        if space:
            out.append(" " * space)
            space = 0
        if char == "\\":
            char = text[index]
            index += 1
            if char == _NEWLINE:
                continue
            mapped = escapes.get(char)
            if mapped is None:
                raise ConfigSyntaxError("알 수 없는 역슬래시 글자")
            out.append(mapped)
            continue
        if char == '"':
            quote = not quote
            continue
        out.append(char)


def _entries(text):
    entries, base, comment, index = [], None, False, 0
    while index < len(text):
        char = text[index]
        index += 1
        if char == _NEWLINE:
            comment = False
            continue
        if comment or char in _SPACE:
            continue
        if char in "#;":
            comment = True
            continue
        if char == "[":
            base, index = _base_name(text, index)
            continue
        if char not in _ALPHA or base is None:
            raise ConfigSyntaxError("줄 머리가 낯설다")
        name = [char.lower()]
        while True:
            char = text[index]
            index += 1
            if char not in _KEYCHARS:
                break
            name.append(char.lower())
        while char in " \t":
            char = text[index]
            index += 1
        value = None
        if char != _NEWLINE:
            if char != "=":
                raise ConfigSyntaxError("키 뒤 낯선 글자")
            value, index = _value(text, index)
        entries.append((base + "".join(name), value))
    return entries


def parse_config(data):
    """설정 파일 바이트 → [(키, 값)] — 키는 git 이 쓰는 모양(구역·이름은 소문자, 하위 이름은 그대로), 값은 글 또는 `None`(`=` 없는 줄). 이 함수는 `include` 를 따라가지 않는다.
    git 이 거절하거나 우리가 같게 읽는다고 믿을 수 없는 모양이면 `ConfigSyntaxError`(호출한 쪽이 '읽을 수 없는 설정' 으로 거절한다)."""
    if not isinstance(data, (bytes, bytearray)):
        raise ConfigSyntaxError("바이트가 아님")
    if b"\0" in data:
        raise ConfigSyntaxError("널 글자")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    text = bytes(data).decode("latin-1").replace("\r\n", "\n") + "\n\n"         # 바이트 하나가 글자 하나 — 구문 글자는 모두 ASCII 라 값의 뜻은 그대로다. 끝의 줄바꿈 둘은 '파일 끝은 줄 끝' 과 줄 이음 뒤 끝을 읽는 여유다
    try:
        return _entries(text)
    except IndexError:
        raise ConfigSyntaxError("글이 중간에 끊김") from None


# ---- 위험 목록 -----------------------------------------------------------------------------------------------------------------------------
def _is(values, value):
    return value is not None and value.strip(" \t\r\n").lower() in values


def _not_boolean(value):
    """`core.fsmonitor` 는 불리언이면 덮어쓰기가 막는다. 불리언이 아닌 값(훅 프로그램 경로·명령)은 옛 git(2.35.1 이하)이 그대로 실행하므로 거절한다."""
    return value is not None and not (_is(_TRUE, value) or _is(_FALSE, value))


def _not_false(value):
    return not _is(_FALSE, value)


def _nonempty(value):
    return value is None or value != ""                  # 정확히 빈 글만 '도우미 목록 비우기' 다(공백 한 칸도 도우미 이름으로 본다)


def _shell(value):
    return (value or "").lstrip(" \t\r\n").startswith("!")


_ANY = None
# (키 모양, 보일 이름, 값 조건) — 키는 구역·이름이 소문자다. 값 조건이 있으면 그 조건이 참일 때만 위험(없으면 값이 무엇이든 위험). 보일 이름은 **고정 글**이라 하위 이름(글자 제한이 없다)이 오류에 새지 않는다.
RISK_RULES = (
    # 프로그램을 실행한다 --------------------------------------------------------------------------------------------------------------------
    (r"core\.fsmonitor", "core.fsmonitor", _not_boolean),
    (r"core\.sshcommand", "core.sshCommand", _ANY),
    (r"core\.gitproxy", "core.gitProxy", _ANY),
    (r"core\.pager", "core.pager", _ANY),
    (r"pager\.[^.]+", "pager.<명령>", _ANY),
    (r"core\.editor", "core.editor", _ANY),
    (r"sequence\.editor", "sequence.editor", _ANY),
    (r"core\.alternaterefscommand", "core.alternateRefsCommand", _ANY),
    (r"credential\.(?:.+\.)?helper", "credential.helper", _nonempty),
    (r"filter\..+\.(?:clean|smudge|process)", "filter.<이름>.clean·smudge·process", _ANY),
    (r"diff\.external", "diff.external", _ANY),
    (r"diff\..+\.(?:command|textconv)", "diff.<이름>.command·textconv", _ANY),
    (r"merge\..+\.driver", "merge.<이름>.driver", _ANY),
    (r"(?:difftool|mergetool|browser|man|guitool)\..+\.(?:cmd|path)", "difftool·mergetool·browser·man·guitool 의 cmd·path", _ANY),
    (r"(?:help\.browser|man\.viewer|web\.browser|instaweb\.browser|instaweb\.httpd)", "help.browser·man.viewer·web.browser·instaweb", _ANY),
    (r"gpg\.(?:.+\.)?program", "gpg.program", _ANY),
    (r"gpg\.ssh\.defaultkeycommand", "gpg.ssh.defaultKeyCommand", _ANY),
    (r"alias\..+", "alias(느낌표로 시작하는 별칭)", _shell),
    (r"hook\..+\.(?:command|event)", "hook.<이름>.command", _ANY),
    (r"interactive\.difffilter", "interactive.diffFilter", _ANY),
    (r"trailer\..+\.(?:cmd|command)", "trailer.<이름>.cmd", _ANY),
    (r"(?:uploadpack\.packobjectshook|gc\.recentobjectshook|receive\.procreceiverefs|imap\.tunnel)", "uploadpack.packObjectsHook·gc.recentObjectsHook·receive.procReceiveRefs·imap.tunnel", _ANY),
    (r"sendemail\.(?:.+\.)?(?:smtpserver|cccmd|headercmd|tocmd)", "sendemail 의 프로그램 칸", _ANY),
    (r"submodule\..+\.(?:ignore|update|fetchrecursesubmodules)", "submodule.<이름>.ignore·update·fetchRecurseSubmodules", _ANY),
    (r"include\.path|includeif\..+\.path", "include.path·includeIf.<조건>.path", _ANY),
    # 설치된 도구(Git LFS·자격 증명 관리자)가 낯선 폴더의 설정을 읽어 프로그램을 실행하거나 파일을 쓴다(독립 검증 S G-2) — 구역 전체를 거절하고 허용 이름만 통과시킨다 --------------------------------
    (r"lfs\.(?!repositoryformatversion\Z).+", "lfs.* (repositoryformatversion 만 통과)", _ANY),
    (r"credential\.(?!(?:.+\.)?(?:username|usehttppath|helper)\Z).+", "credential.* (username·useHttpPath·빈 helper 만 통과)", _ANY),
    # 접속처·믿는 곳을 바꾼다 ----------------------------------------------------------------------------------------------------------------
    (r"remote\..+\.(?:proxy|vcs|receivepack|uploadpack)", "remote.<이름>.proxy·vcs·receivepack·uploadpack", _ANY),
    (r"remote\..+\.promisor", "remote.<이름>.promisor", _not_false),
    (r"extensions\.partialclone", "extensions.partialClone", _ANY),
    (r"(?:fetch|transfer)\.bundleuri|bundle\..+", "fetch.bundleURI·transfer.bundleURI·bundle.*", _ANY),
    (r"protocol\.(?:.+\.)?allow", "protocol.allow·protocol.<이름>.allow", _ANY),
    # 저장소가 아닌 곳을 작업 폴더로 삼는다 --------------------------------------------------------------------------------------------------
    (r"core\.worktree", "core.worktree", _ANY),
    (r"core\.bare", "core.bare", _not_false),
)
_COMPILED = tuple((re.compile(pattern, re.ASCII | re.DOTALL), label, when) for pattern, label, when in RISK_RULES)
# `http.*` 는 모두 접속 방법(믿는 인증서·프록시·주소 풀이·머리글)이라 허용하는 이름만 둔다 — 목록 밖 새 이름과 주소별 설정(`http.<주소>.*`)은 거절한다.
BENIGN_HTTP = frozenset({"postbuffer", "lowspeedlimit", "lowspeedtime", "maxrequests", "minsessions", "noepsv", "useragent", "keepaliveidle", "keepaliveinterval", "keepalivecount", "retryafter",
                         "maxretries", "maxretrytime", "schannelcheckrevoke", "allowntlmauth", "version"})
_COMMANDISH = ("cmd", "command", "program", "tunnel")           # 이름이 이렇게 끝나는 설정은 프로그램 칸이다 — 위 목록에 없는 새 키도 걸리게 하는 둘째 그물
HTTP_LABEL = "http.* (프록시·인증서·주소 풀이 같은 접속 설정)"
NETWORK_LABEL = "네트워크 경로 모양의 값(역슬래시·슬래시 둘로 시작 — 섞어 써도 같다)"
COMMANDISH_LABEL = "이름이 cmd·command·program·tunnel 로 끝나는 설정(프로그램 칸)"


def _split(key):
    first, last = key.find("."), key.rfind(".")
    return key[:first], (key[first + 1:last] if last > first else None), key[last + 1:]


def _network_value(value):
    """윈도가 네트워크 경로(UNC)·NT 이름공간으로 읽는 모양인가 — 슬래시와 역슬래시는 같은 구분자라 앞 둘이 어떻게 섞여도 같다(역슬래시 둘·슬래시 둘·슬래시와 역슬래시를 섞은 것·`NT` 앞머리 물음표 둘). 키 이름과 상관없이 본다(독립 검증 S G-2·Q F-1).
    값이 정확히 슬래시 둘뿐이면 호스트가 없어 경로가 아니다(주석 문자열 같은 값)."""
    text = value or ""
    flat = text.replace("/", "\\")
    if flat.startswith("\\??\\"):
        return True
    return flat.startswith("\\\\") and text != "//"


def risky_labels(entries):
    """파싱한 줄들 → 위험한 줄의 **고정 이름**들(중복 없이, 처음 나온 순서). 값·하위 이름은 돌려주지 않는다."""
    found = []

    def add(label):
        if label not in found:
            found.append(label)

    for key, value in entries:
        section, sub, name = _split(key)
        if section == "http":
            if sub is not None or name not in BENIGN_HTTP:
                add(HTTP_LABEL)
            continue
        matched = False
        for pattern, label, when in _COMPILED:
            if pattern.fullmatch(key):
                matched = True
                if when is None or when(value):
                    add(label)
        if not matched and section != "alias" and name.endswith(_COMMANDISH):
            add(COMMANDISH_LABEL)
        if _network_value(value):
            add(NETWORK_LABEL)
    return found


# ---- 폴더 검사 -----------------------------------------------------------------------------------------------------------------------------
ALTERNATES_QUOTED = ".git/objects/info/alternates 에 따옴표로 쓴 줄이 있다(git 은 C 식으로 풀어 읽는다 — 따라가지 않고 거절)"
ALTERNATES_NETWORK = ".git/objects/info/alternates 가 네트워크 경로를 가리킨다"


def _alternates_findings(lines):
    """`objects/info/alternates` 는 줄마다 항목 하나다(git 의 `parse_alt_odb_entry`): 따옴표로 시작하는 줄은 git 이 C 식(역슬래시 이스케이프·8진수)으로 풀어 읽는데 그 풀이가 줄 경계
    (따옴표 항목 뒤 한 글자를 건너뛰고 이어 읽기)까지 바꾸므로 따라가지 않고 거절한다(독립 검증 Q F-1). 나머지 줄은 **모두** 네트워크 경로인지 본다 — 첫 줄만 보지 않는다.
    샵(`#`)으로 시작하는 줄은 git 이 주석으로 읽는데, 그런 줄은 네트워크 경로 모양도 따옴표 줄도 아니라 따로 건너뛰지 않아도 걸리지 않는다."""
    found = []
    for raw in lines:
        line = raw.strip()
        if line.startswith('"'):
            if ALTERNATES_QUOTED not in found:
                found.append(ALTERNATES_QUOTED)
        elif _network_value(line) and ALTERNATES_NETWORK not in found:
            found.append(ALTERNATES_NETWORK)
    return found


def outer_repository(root):
    """`.git` 이 없는 **존재하는 폴더**가 다른 저장소 안에 들어 있으면 그 위쪽 저장소 폴더, 아니면 `None`(독립 검증 S G-6). git 은 `.git` 을 못 찾으면 위로 거슬러 올라가 그 저장소의 설정을 읽는데 그 설정은 이 폴더 검사에 안 든다.
    이름 그대로의 위쪽 폴더와 링크를 푼 실제 위쪽 폴더를 모두 본다. 파일이 없는 가짜 폴더·위쪽에 저장소가 없는 폴더·자기 `.git` 이 있는 폴더는 `None`(기존 흐름 그대로)."""
    base = Path(root)
    try:
        if not base.is_dir() or os.path.lexists(base / ".git"):
            return None
    except OSError:
        return None
    for start in dict.fromkeys((os.path.abspath(base), os.path.realpath(base))):
        folder = start
        while True:
            parent = os.path.dirname(folder)
            if parent == folder:
                break
            folder = parent
            if os.path.lexists(os.path.join(folder, ".git")):
                return folder
    return None


def _read_capped(path):
    with open(path, "rb") as handle:
        data = handle.read(MAX_CONFIG_BYTES + 1)
    if len(data) > MAX_CONFIG_BYTES:
        raise ConfigSyntaxError("너무 크다")
    return data


def scan_folder(root):
    """폴더(저장소 맨 위)의 `.git` 안 설정을 **파일만 읽어** 살펴 위험한 것의 고정 이름들을 돌려준다(없으면 빈 목록). `.git` 이 아예 없으면 빈 목록 — 저장소가 아니라는 말은 이어지는 점검이 한다.
    `.git` 이 폴더가 아니라 파일·링크·junction 이면(다른 곳의 저장소를 가리킨다) 그것 자체가 위험이다. `config`·`config.worktree` 를 해석하고, `commondir`(다른 저장소와 합쳐 쓰는 모양)와 네트워크 경로를 가리키는 `objects/info/alternates` 도 본다."""
    git_dir = Path(root) / ".git"
    try:
        info = os.lstat(git_dir)
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError:
        return [".git 을 읽을 수 없다"]
    if not stat.S_ISDIR(info.st_mode) or fslink.is_link(git_dir):
        return [".git 이 폴더가 아니라 파일·링크다(다른 곳의 저장소를 가리킨다)"]
    found = []

    def add(label):
        if label not in found:
            found.append(label)

    for name in ("config", "config.worktree"):
        path = git_dir / name
        if fslink.is_link(path):
            add(f".git/{name} 이 링크다")
            continue
        try:
            data = _read_capped(path)
        except FileNotFoundError:
            continue
        except (OSError, ConfigSyntaxError):
            add(f".git/{name} 을 읽을 수 없다")
            continue
        try:
            entries = parse_config(data)
        except ConfigSyntaxError:
            add(f".git/{name} 의 글자 모양을 읽을 수 없다")
            continue
        for label in risky_labels(entries):
            add(label)
    if os.path.lexists(git_dir / "commondir"):
        add(".git/commondir(다른 저장소와 합쳐 쓰는 모양)")
    alternates = git_dir / "objects" / "info" / "alternates"
    if os.path.lexists(alternates):
        try:
            lines = _read_capped(alternates).decode("latin-1").replace("\r\n", "\n").split("\n")
        except (OSError, ConfigSyntaxError):
            add(".git/objects/info/alternates 를 읽을 수 없다")
        else:
            for label in _alternates_findings(lines):
                add(label)
    return found


def unsafe_error(labels):
    """거절 오류 — 오류 코드는 기존 `PAGES_LOCAL_REPO_INVALID` 그대로(새 코드를 만들지 않는다), `사유` 는 고정 낱말 `config`, `설정` 칸과 세부에는 **고정 이름**만 담는다(값·명령 글·하위 이름 없음)."""
    names = ", ".join(labels[:6]) + (f" 외 {len(labels) - 6}개" if len(labels) > 6 else "")
    detail = f"이 저장소 설정에 명령을 실행하거나 올릴 곳을 바꿀 수 있는 줄이 있어요({names}). 내가 직접 만든 저장소가 아니면 연결하지 마세요 — 줄의 값은 보이지 않아요"
    return AppError("PAGES_LOCAL_REPO_INVALID", {"사유": REASON, "설정": names}, detail=detail)


def require_safe_folder(root):
    """폴더의 `.git` 설정이 위험하면 git 을 돌리기 **전에** 거절한다(`unsafe_error`). 파일만 읽는다. `.git` 이 없는 폴더가 다른 저장소 안에 있으면 그것도 거절한다(`outer_repository` — git 이 위쪽 저장소의 설정을 읽게 된다):
    오류 코드는 같은 `PAGES_LOCAL_REPO_INVALID` 이고 말은 기존의 '맨 위 폴더가 아니다' 와 같다."""
    found = scan_folder(root)
    if found:
        raise unsafe_error(found)
    if outer_repository(root) is not None:
        raise AppError("PAGES_LOCAL_REPO_INVALID", detail="git 저장소의 맨 위 폴더가 아니다 — 이 폴더에는 .git 이 없어 git 이 위쪽 폴더의 저장소를 쓰게 된다")


__all__ = ["BENIGN_HTTP", "ConfigSyntaxError", "HOOK_EVENTS", "NEUTRALIZED", "REASON", "RISK_RULES", "outer_repository", "override_pairs", "parse_config", "require_safe_folder", "risky_labels", "scan_folder", "unsafe_error"]
