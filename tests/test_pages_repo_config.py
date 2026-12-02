"""낯선 저장소 설정 검사(GITCFG, 결정 D-1030·D-1031) — 연결한 폴더의 `.git` 안 설정으로 앱의 git 호출이 프로그램을 실행하거나 접속처를 바꾸지 못하는지 확인한다(네트워크는 127.0.0.1 루프백 가짜 서버뿐, 진짜 git 은 로컬 임시 저장소에서만).

지키는 것(하나씩 일부러 어겨 보는 변이 점검으로도 확인한다):
  1) **설정 글자 해석**(`publish/repo_config.py`)이 진짜 git(`git config --file … --list -z`)과 같은 키·값을 읽는다 — 정당한 모양은 한 글자도 다르지 않게 읽고, 낯선 모양은 읽지 않고 거절한다(git 이 읽는 줄을 우리가 놓치는 길이 없다).
  2) **위험 목록**: 프로그램을 실행하거나(`core.sshCommand`·`credential.helper`·`filter.<이름>.clean`·`include.path`·`hook.<이름>.command` …) 접속처를 바꾸는(`http.*`·`remote.<이름>.proxy`·`fetch.bundleURI` …) 줄은 고정 이름으로 걸리고,
     정당한 설정(`user.name`·`core.autocrlf`·`pull.rebase`·`remote.origin.url`·`branch.*`·`submodule.<이름>.url` …)은 걸리지 않는다. 오류에는 값·명령 글·하위 이름이 한 글자도 새지 않는다.
  3) **표식 시험(진짜 git)**: 키마다 표식 파일 하나를 쓰는 무해한 명령을 `.git/config`(훅은 `.git/hooks/`)에 넣은 임시 저장소로 어댑터(`GitBranchBackend`)가 닿는 git 호출을 돌려 **표식이 안 생김**을 본다.
     값 하나로 막는 것(덮어쓰기 층)은 `guarded` 를 거치지 않은 진짜 `run_git` 으로, 덮을 수 없는 것(거절 층)은 어댑터로 — 그리고 대조 시험(거절·덮어쓰기가 없으면 표식이 실제로 생긴다)으로 '0' 이 빈 실험이 아님을 보인다.
  4) 거절은 **git 을 띄우기 전**이다 — 설정 검사는 파일만 읽고 하위 프로세스를 부르지 않는다(소스를 훑어 확인한다).
  5) 2차(독립 검증 S·Q 의 FAIL 처리, 아래 6)·7) 절): 1차 시험이 만들지 않은 모양을 **그대로 만들어** 막는지 본다 — `.gitmodules` 의 `ignore = none` + 채운 하위 저장소, 시스템 설정을 켠 변형(진짜 LFS·자격 증명 도우미 모사),
     `#@`·`?@` 로 호스트를 숨긴 주소(연결 대상 기록기), 따옴표·섞은 구분자로 쓴 alternates, `refs/replace`, 위쪽 저장소 안의 `.git` 없는 폴더. 소스 훑기로 `status`·`diff` 호출의 플래그와 감싸지 않은 `run_git` 이 나오는 곳도 못박는다.
"""
import ast
import http.server
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from collections import namedtuple
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import service_support as ss  # noqa: E402

from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.publish import gitrepo, pages, repo_config as rc  # noqa: E402
from chanceblog_desktop.service import external  # noqa: E402
from chanceblog_desktop.service.backend import GitBranchBackend  # noqa: E402

ROOT = ss.ROOT
SRC = ROOT / "src" / "chanceblog_desktop"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BOX = None
EMPTY_GLOBAL = None
ORIGINAL_ENV = gitrepo._git_env
GITHUB_ORIGIN = "https://github.com/shine88pc/chanceblog.git"
Post = namedtuple("Post", "path text")
KO_PATH = "_posts/경제·일/2026-10-29-KR-101652.md"
KO_TEXT = (ROOT / "tests" / "fixtures" / "chance_post_ko.md").read_text(encoding="utf-8")


def _git_version():
    try:
        done = subprocess.run(["git", "--version"], capture_output=True, text=True, creationflags=NO_WINDOW)
        found = re.search(r"(\d+)\.(\d+)", done.stdout)
        return (int(found.group(1)), int(found.group(2))) if found else (0, 0)
    except OSError:
        return (0, 0)


GIT_VERSION = _git_version() if ss.HAVE_GIT else (0, 0)


PROXY_NAMES = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "FTP_PROXY", "http_proxy", "https_proxy", "all_proxy", "ftp_proxy", "NO_PROXY", "no_proxy")


def without_proxy(env):
    """프록시가 있는 PC·러너에서도 127.0.0.1 가짜 서버 시험이 서버까지 가게 한다 — 프록시 변수를 지우고 루프백은 프록시를 거치지 않게 한다(독립 검증 Q R-4: 프록시가 요청을 삼켜 대조 시험 둘이 빨강이었다)."""
    for name in PROXY_NAMES:
        env.pop(name, None)
    env["NO_PROXY"] = "127.0.0.1,localhost"
    if os.name != "nt":
        env["no_proxy"] = "127.0.0.1,localhost"                  # 윈도의 환경 변수 이름은 대소문자를 가리지 않아 둘을 따로 주면 안 된다
    return env


def hermetic_env():
    """진짜 `_git_env` 에 이 PC·러너의 시스템·사용자 설정(자격 증명 관리자·git-lfs 필터 …)이 시험에 끼어들지 않게 하는 두 변수만 더한다 — 앱의 환경 정리(`GIT_CONFIG*` 지우기)는 그 뒤에 일어나므로 시험이 직접 준다."""
    env = ORIGINAL_ENV()
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=EMPTY_GLOBAL)
    return without_proxy(env)


def control_env(**extra):
    """대조용 `subprocess.run` 환경 — 앱 밖의 평범한 git 이 같은 일을 하는지 볼 때 쓴다(앱의 환경 정리는 거치지 않으므로 시험이 직접 시스템·사용자 설정과 프록시를 치운다)."""
    return without_proxy(dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=EMPTY_GLOBAL, **extra))


def setUpModule():
    global BOX, EMPTY_GLOBAL
    ss.external_write_on()                                    # 외부 쓰기 관문·좁은 스위치·`file` 전송을 시험에서만 임시로 연다(소스 상수는 모두 False)
    tmp = tempfile.TemporaryDirectory()
    setUpModule.tmp = tmp
    EMPTY_GLOBAL = str(Path(tmp.name) / "empty.gitconfig")
    Path(EMPTY_GLOBAL).write_text("", encoding="utf-8")


def tearDownModule():
    if BOX is not None:
        BOX.cleanup()
    setUpModule.tmp.cleanup()
    ss.external_write_off()


def sandbox():
    """진짜 git 시험 저장소(원격 bare + 작업 폴더)를 처음 쓸 때 한 번만 만든다 — 순수 시험만 돌릴 때는 git 을 한 번도 부르지 않는다."""
    global BOX
    if BOX is None:
        BOX = ss.GitSandbox()
    return BOX


def cfg_line(name, value):
    """git 설정 한 줄(값은 따옴표로 감싸 안의 `\\`·`"` 를 이스케이프) — 시험이 `.git/config` 에 직접 덧붙인다(git 을 부르지 않는다)."""
    return "\t" + name + ' = "' + value.replace("\\", "\\\\").replace('"', '\\"') + '"\n'


class Marker:
    """표식 파일을 쓰는 무해한 명령 — 임시 폴더 안의 빈 파일 하나를 만들 뿐이다(삭제·네트워크·그 밖의 쓰기 없음)."""

    def __init__(self, folder):
        self.dir = Path(folder) / "marks"
        self.dir.mkdir()
        self.script = Path(folder) / "mark.py"
        self.script.write_text("import pathlib\nimport sys\npathlib.Path(sys.argv[1]).write_text('hit', encoding='utf-8')\n", encoding="utf-8")

    def command(self, name):
        return f'"{Path(sys.executable).as_posix()}" "{self.script.as_posix()}" "{(self.dir / name).as_posix()}"'

    def program(self, name):
        """프로그램 **경로 하나**만 받는 설정(`core.askPass`·`gpg.program`)용 — 표식 명령을 부르는 한 줄 셸 스크립트(Git for Windows 도 `#!` 줄을 보고 실행한다)."""
        path = self.dir.parent / f"fake-{name}"
        path.write_text("#!/bin/sh\n" + self.command(name) + "\nexit 1\n", encoding="utf-8", newline="\n")
        os.chmod(path, 0o755)
        return path

    def passthrough(self, name):
        """표식을 쓰고 **내용은 그대로 돌려주는** 필터 명령(`clean`·`smudge` 용) — 필터가 돌아도 폴더가 '바뀐 것' 으로 보이지 않아 시험이 표식만 본다."""
        script = self.dir.parent / "passthrough.py"
        script.write_text("import pathlib\nimport shutil\nimport sys\npathlib.Path(sys.argv[1]).write_text('hit', encoding='utf-8')\nshutil.copyfileobj(sys.stdin.buffer, sys.stdout.buffer)\n", encoding="utf-8")
        return f'"{Path(sys.executable).as_posix()}" "{script.as_posix()}" "{(self.dir / name).as_posix()}"'

    def hits(self):
        return sorted(item.name for item in self.dir.iterdir())


# ==== 1) 설정 글자 해석 — 순수 + 진짜 git 과 견주기 =========================================================================================================
SAMPLE = """[core]
\trepositoryformatversion = 0
\tfilemode = false
\tbare = false
\tlogallrefupdates = true
\tautocrlf = true
[remote "origin"]
\turl = https://github.com/shine88pc/chanceblog.git
\tfetch = +refs/heads/*:refs/remotes/origin/*
[branch "main"]
\tremote = origin
\tmerge = refs/heads/main
[user]
\tname = 운영자
\temail = operator@example.com
"""


class ParseTest(unittest.TestCase):
    def keys(self, text):
        return rc.parse_config(text.encode("utf-8"))

    def test_a_normal_clone_config_is_read_exactly(self):
        got = dict(self.keys(SAMPLE))
        self.assertEqual(got["core.autocrlf"], "true")
        self.assertEqual(got["remote.origin.url"], GITHUB_ORIGIN)
        self.assertEqual(got["remote.origin.fetch"], "+refs/heads/*:refs/remotes/origin/*")
        self.assertEqual((got["branch.main.remote"], got["branch.main.merge"]), ("origin", "refs/heads/main"))
        self.assertEqual(got["user.name"], "운영자".encode("utf-8").decode("latin-1"), "값은 바이트 그대로(한 바이트가 글자 하나)")

    def test_sections_are_case_insensitive_and_subsections_keep_their_case(self):
        text = '[CORE]\n  FsMonitor = true\n[Remote "Origin"]\n  URL = x\n[Branch.Main]\n  Remote = o\n'
        self.assertEqual(self.keys(text), [("core.fsmonitor", "true"), ("remote.Origin.url", "x"), ("branch.main.remote", "o")])

    def test_header_and_key_on_one_line_comments_quotes_escapes_and_continuations(self):
        text = '[core] fsmonitor = "a ; b" ; comment\n# whole line\n; another\n[x]\n\ta = one \\\n\ttwo\n\tb = "q\\"uote\\\\" # c\n\tc\n\td = tab\\tx\\n\n'
        got = dict(self.keys(text))
        self.assertEqual(got["core.fsmonitor"], "a ; b")
        self.assertEqual(got["x.a"], "one  two", "줄 이음 앞뒤의 공백은 각각 한 칸이 된다(진짜 git 과 같다 — 아래 견주기 시험이 확인한다)")
        self.assertEqual(got["x.b"], 'q"uote\\')
        self.assertIsNone(got["x.c"], "`=` 없는 줄은 값이 없다(참)")
        self.assertEqual(got["x.d"], "tab\tx\n")

    def test_crlf_bom_and_a_missing_final_newline_are_read(self):
        data = b"\xef\xbb\xbf[a]\r\n\tb = 1\r\n\tc = 2"
        self.assertEqual(rc.parse_config(data), [("a.b", "1"), ("a.c", "2")])

    def test_a_subsection_can_hold_dots_slashes_and_escapes(self):
        text = '[credential "https://github.com/x.y"]\n\thelper = h\n[a "b\\"c\\\\d"]\n\te = 1\n'
        self.assertEqual(self.keys(text), [("credential.https://github.com/x.y.helper", "h"), ('a.b"c\\d.e', "1")])

    def test_anything_odd_is_refused_instead_of_guessed(self):
        for label, text in {"키가 구역 앞": "a = 1\n", "숫자로 시작하는 키": "[a]\n1x = 1\n", "닫히지 않은 구역": "[a\n", "닫히지 않은 따옴표": '[a]\n b = "x\n', "알 수 없는 역슬래시": "[a]\n b = \\q\n",
                            "빈 구역": "[]\n", "하위 이름 뒤 낯선 글자": '[a "b" x]\n', "키 뒤 낯선 글자": "[a]\n b ; c\n", "점 둘": "[a..b]\n", "수직 탭": "[a]\n\x0bb = 1\n", "구역 이름에 낯선 글자": "[a$b]\n",
                            "널 글자": "[a]\n b = x\x00y\n", "하위 이름이 줄 끝에서 끊김": '[a "b\n', "한글 키": "[a]\n 키 = 1\n"}.items():
            with self.subTest(label=label), self.assertRaises(rc.ConfigSyntaxError):
                rc.parse_config(text.encode("utf-8"))

    def test_include_is_never_followed(self):
        """`include.path` 가 가리키는 파일을 읽지 않는다 — 줄 자체가 위험으로 걸린다."""
        found = rc.risky_labels(self.keys("[include]\n\tpath = /etc/passwd\n[includeIf \"gitdir:/x/\"]\n\tpath = y\n"))
        self.assertEqual(found, ["include.path·includeIf.<조건>.path"])


# 진짜 git 이 읽는 것과 우리가 읽는 것이 같은가 — 정당한 모양(MUST)은 같고, 낯선 모양은 같거나 우리가 읽지 않고 거절한다(git 이 읽는 줄을 놓치지 않는다).
MUST = {
    "복제본": SAMPLE,
    "구역과 키가 한 줄": '[core] fsmonitor = true\n[remote "o"] url = u\n',
    "대소문자": '[CoRe]\n FsMoNiToR = False\n[Remote "MiXed"]\n Url = x\n',
    "공백과 탭": '[core]\n\t\t  a   =    spaced value   \n',
    "따옴표 안 공백과 주석 기호": '[a]\n b = "  keep  ;  # inside "  # real comment\n',
    "줄 이음": '[a]\n b = one \\\n   two \\\n three\n',
    "빈 값과 값 없음": '[a]\n b =\n c\n d = ""\n',
    "이스케이프": '[a]\n b = "x\\ty\\nz\\\\w\\"q"\n',
    "점으로 이은 옛 하위 이름": '[remote.origin]\n url = x\n',
    "하위 이름 이스케이프": '[remote "a\\"b\\\\c"]\n url = x\n',
    "같은 키 여러 번": '[a]\n b = 1\n b = 2\n[a]\n b = 3\n',
    "CRLF": "[a]\r\n b = 1\r\n c = 2\r\n",
    "주석만": "# a\n; b\n\n",
    "하위 이름에 점·주소": '[credential "https://x.y/z.git"]\n helper = h\n',
}
ODD = {
    "BOM": "\ufeff[a]\n b = 1\n",
    "수직 탭": "[a]\n\x0bb = 1\n",
    "키 뒤 주석": "[a]\n b # c\n",
    "닫히지 않은 구역": "[a\n",
    "빈 구역": "[]\n",
    "키가 구역 앞": "b = 1\n",
    "따옴표 안 줄바꿈": '[a]\n b = "x\ny"\n',
    "알 수 없는 이스케이프": "[a]\n b = \\q\n",
    "구역 뒤 낯선 글자": '[a "b"c]\n',
    "하위 이름만 있는 구역": '[ "x"]\n b = 1\n',
    "점 둘": "[a..b]\n b = 1\n",
    "숫자 키": "[a]\n 9 = 1\n",
    "하이픈 키": "[a]\n b-c = 1\n",
    "구역에 점과 하이픈": "[a-b.c-d]\n e = 1\n",
    "주석 줄 끝 역슬래시": "[a]\n# comment \\\n b = 1\n",
    "값 끝 역슬래시와 파일 끝": "[a]\n b = x \\",
    "빈 파일": "",
    "공백 구역": "[a ]\n b = 1\n",
    "큰따옴표 두 개": '[a]\n b = "" "x"\n',
    "세미콜론 값": "[a]\n b = ;x\n",
}


@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class DifferentialParseTest(unittest.TestCase):
    """우리 해석기와 진짜 git(`config --file … --list -z`)을 같은 글에 돌려 견준다 — 해석 차이가 곧 '우리는 못 보는데 git 은 따르는 줄' 이기 때문이다."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def real(self, data):
        type(self).n += 1
        path = Path(self.tmp.name) / f"c{self.n}.cfg"
        path.write_bytes(data)
        env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=EMPTY_GLOBAL)
        done = subprocess.run(["git", "config", "--file", str(path), "--list", "-z"], capture_output=True, env=env, cwd=self.tmp.name, creationflags=NO_WINDOW)
        if done.returncode != 0:
            return None
        out = []
        for item in done.stdout.split(b"\0"):
            if not item:
                continue
            key, newline, value = item.partition(b"\n")
            out.append((key.decode("latin-1"), value.decode("latin-1") if newline else None))
        return out

    def test_every_normal_shape_is_read_exactly_like_git(self):
        for label, text in MUST.items():
            with self.subTest(label=label):
                data = text.encode("utf-8")
                self.assertEqual(rc.parse_config(data), self.real(data))

    def test_an_odd_shape_is_either_read_like_git_or_refused(self):
        for label, text in ODD.items():
            with self.subTest(label=label):
                data = text.encode("utf-8")
                theirs = self.real(data)
                if theirs is None:
                    continue                                   # git 이 읽지 못하는 글은 git 이 아무것도 실행하지 않는다
                try:
                    ours = rc.parse_config(data)
                except rc.ConfigSyntaxError:
                    continue                                   # 읽지 않고 거절한다 — 안전하다
                self.assertEqual(ours, theirs, "git 이 읽는 줄을 우리가 다르게 읽었다")


# ==== 2) 위험 목록 — 걸리는 것과 걸리지 않는 것 =============================================================================================================
def labels_of(text):
    return rc.risky_labels(rc.parse_config(text.encode("utf-8")))


DANGEROUS = {
    # 프로그램을 실행한다
    "core.fsmonitor 명령": "[core]\n\tfsmonitor = echo x\n",
    "core.sshCommand": "[core]\n\tsshCommand = ssh -i x\n",
    "core.gitProxy": "[core]\n\tgitProxy = proxy\n",
    "core.pager": "[core]\n\tpager = less\n",
    "pager.log": "[pager]\n\tlog = less\n",
    "core.editor": "[core]\n\teditor = vim\n",
    "sequence.editor": "[sequence]\n\teditor = vim\n",
    "core.alternateRefsCommand": "[core]\n\talternateRefsCommand = x\n",
    "credential.helper": "[credential]\n\thelper = manager\n",
    "credential.<주소>.helper": '[credential "https://github.com"]\n\thelper = !x\n',
    "filter.clean": '[filter "e"]\n\tclean = x\n',
    "filter.smudge": '[filter "e"]\n\tsmudge = x\n',
    "filter.process": '[filter "e"]\n\tprocess = x\n',
    "diff.external": "[diff]\n\texternal = x\n",
    "diff.<이름>.textconv": '[diff "e"]\n\ttextconv = x\n',
    "diff.<이름>.command": '[diff "e"]\n\tcommand = x\n',
    "merge.<이름>.driver": '[merge "e"]\n\tdriver = x\n',
    "difftool.cmd": '[difftool "e"]\n\tcmd = x\n',
    "mergetool.path": '[mergetool "e"]\n\tpath = x\n',
    "browser.cmd": '[browser "e"]\n\tcmd = x\n',
    "man.cmd": '[man "e"]\n\tcmd = x\n',
    "guitool.cmd": '[guitool "e"]\n\tcmd = x\n',
    "help.browser": "[help]\n\tbrowser = x\n",
    "web.browser": "[web]\n\tbrowser = x\n",
    "instaweb.httpd": "[instaweb]\n\thttpd = x\n",
    "gpg.program": "[gpg]\n\tprogram = x\n",
    "gpg.ssh.program": '[gpg "ssh"]\n\tprogram = x\n',
    "gpg.ssh.defaultKeyCommand": '[gpg "ssh"]\n\tdefaultKeyCommand = x\n',
    "alias 느낌표": "[alias]\n\tst = !echo x\n",
    "hook 명령": '[hook "h"]\n\tcommand = x\n',
    "hook 이벤트": '[hook "h"]\n\tevent = post-commit\n',
    "interactive.diffFilter": "[interactive]\n\tdiffFilter = x\n",
    "trailer.cmd": '[trailer "t"]\n\tcmd = x\n',
    "uploadpack.packObjectsHook": "[uploadpack]\n\tpackObjectsHook = x\n",
    "gc.recentObjectsHook": "[gc]\n\trecentObjectsHook = x\n",
    "receive.procReceiveRefs": "[receive]\n\tprocReceiveRefs = refs/x\n",
    "imap.tunnel": "[imap]\n\ttunnel = x\n",
    "sendemail.smtpServer": "[sendemail]\n\tsmtpServer = /bin/x\n",
    "submodule.update 느낌표": '[submodule "s"]\n\tupdate = !x\n',
    "include.path": "[include]\n\tpath = other\n",
    "includeIf.path": '[includeIf "gitdir:/x/"]\n\tpath = other\n',
    "새 키(cmd 로 끝남)": "[futuresection]\n\tfooCmd = x\n",
    "새 키(program 으로 끝남)": '[futuresection "s"]\n\tprogram = x\n',
    # 접속처·믿는 곳을 바꾼다
    "http.proxy": "[http]\n\tproxy = http://x\n",
    "http.sslCAInfo": "[http]\n\tsslCAInfo = x\n",
    "http.sslVerify": "[http]\n\tsslVerify = false\n",
    "http.extraHeader": "[http]\n\textraHeader = X-A: b\n",
    "http.curloptResolve": "[http]\n\tcurloptResolve = github.com:443:127.0.0.1\n",
    "http.<주소>.sslVerify": '[http "https://github.com/"]\n\tsslVerify = false\n',
    "http.<주소>.postBuffer": '[http "https://github.com/"]\n\tpostBuffer = 1\n',
    "http.새 이름": "[http]\n\tfutureThing = 1\n",
    "remote.<이름>.proxy": '[remote "origin"]\n\tproxy = http://x\n',
    "remote.<이름>.vcs": '[remote "origin"]\n\tvcs = x\n',
    "remote.<이름>.receivepack": '[remote "origin"]\n\treceivepack = x\n',
    "remote.<이름>.uploadpack": '[remote "origin"]\n\tuploadpack = x\n',
    "remote.<이름>.promisor": '[remote "evil"]\n\tpromisor = true\n',
    "extensions.partialClone": "[extensions]\n\tpartialClone = evil\n",
    "fetch.bundleURI": "[fetch]\n\tbundleURI = https://evil/b\n",
    "transfer.bundleURI": "[transfer]\n\tbundleURI = true\n",
    "bundle.<id>.uri": '[bundle "x"]\n\turi = https://evil/b\n',
    "protocol.allow": "[protocol]\n\tallow = always\n",
    "protocol.ext.allow": '[protocol "ext"]\n\tallow = always\n',
    # 저장소가 아닌 곳을 작업 폴더로 삼는다
    "core.worktree": "[core]\n\tworktree = ../other\n",
    "core.bare 참": "[core]\n\tbare = true\n",
    "core.bare 값 없음": "[core]\n\tbare\n",
    # 네트워크 경로
    "UNC 경로(역슬래시)": "[core]\n\texcludesFile = \\\\\\\\server\\\\share\\\\x\n",
    "UNC 경로(슬래시)": "[core]\n\tattributesFile = //server/share/x\n",
    "NT 이름공간": "[mailmap]\n\tfile = \\\\??\\\\C:\\\\x\n",
    # 2차(독립 검증 S G-1·G-2) — 하위 저장소 설정·도구 설정(LFS·Git Credential Manager)·이름이 경로 꼴이 아닌 키의 네트워크 경로
    "submodule.<이름>.ignore": '[submodule "s"]\n\tignore = none\n',
    "submodule.<이름>.ignore(all 도)": '[submodule "s"]\n\tignore = all\n',
    "submodule.<이름>.fetchRecurseSubmodules": '[submodule "s"]\n\tfetchRecurseSubmodules = true\n',
    "lfs.extension.<이름>.clean": '[lfs "extension.evil"]\n\tclean = x %f\n\tsmudge = x %f\n\tpriority = 0\n',
    "lfs.customtransfer.<이름>.path": '[lfs "customtransfer.evil"]\n\tpath = x\n\targs = y\n',
    "lfs.url": "[lfs]\n\turl = https://evil.invalid/lfs\n",
    "lfs.pushurl": "[lfs]\n\tpushurl = https://evil.invalid/lfs\n",
    "lfs.<주소>.access": '[lfs "https://evil.invalid/x.git/info/lfs"]\n\taccess = basic\n',
    "lfs 새 이름": "[lfs]\n\tfutureThing = 1\n",
    "credential.trace(경로)": "[credential]\n\ttrace = C:/x/trace.log\n",
    "credential.trace(네트워크 경로)": "[credential]\n\ttrace = //evil/share/x.log\n",
    "credential.traceSecrets": "[credential]\n\ttraceSecrets = true\n",
    "credential.cacheOptions": "[credential]\n\tcacheOptions = --timeout 99999\n",
    "credential.credentialStore": "[credential]\n\tcredentialStore = plaintext\n",
    "credential.provider": '[credential "https://github.com"]\n\tprovider = github\n',
    "credential.namespace": "[credential]\n\tnamespace = x\n",
    "credential.interactive": "[credential]\n\tinteractive = never\n",
    "credential 새 이름": "[credential]\n\tfutureThing = 1\n",
    "슬래시 둘 값(이름이 경로 꼴이 아님)": "[core]\n\tfoo = //server/share/x\n",
}

LEGITIMATE = {
    "user": "[user]\n\tname = 운영자\n\temail = a@example.com\n\tuseConfigOnly = true\n\tsigningKey = ABCD\n",
    "core 일반": "[core]\n\trepositoryformatversion = 0\n\tfilemode = false\n\tbare = false\n\tlogallrefupdates = true\n\tautocrlf = true\n\tsymlinks = false\n\tignorecase = true\n\tprecomposeunicode = true\n\tlongpaths = true\n\tcommentString = //\n",
    "core.fsmonitor 불리언": "[core]\n\tfsmonitor = true\n\tuntrackedCache = true\n",
    "core.fsmonitor 끔": "[core]\n\tfsmonitor = false\n",
    "core.hooksPath(덮어쓰기가 막는다)": "[core]\n\thooksPath = .githooks\n",
    "core.askPass(덮어쓰기가 막는다)": "[core]\n\taskPass = x\n",
    "remote origin": '[remote "origin"]\n\turl = https://github.com/shine88pc/chanceblog.git\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n\tpushurl = https://github.com/shine88pc/chanceblog.git\n\ttagOpt = --no-tags\n\tprune = true\n',
    "다른 원격(promisor 아님)": '[remote "upstream"]\n\turl = https://github.com/x/y.git\n\tfetch = +refs/heads/*:refs/remotes/upstream/*\n\tpromisor = false\n',
    "branch": '[branch "main"]\n\tremote = origin\n\tmerge = refs/heads/main\n\trebase = true\n\tpushRemote = origin\n',
    "pull·push·merge·fetch": "[pull]\n\trebase = true\n\tff = only\n[push]\n\tdefault = simple\n\tautoSetupRemote = true\n[merge]\n\tff = only\n\ttool = vimdiff\n[fetch]\n\tprune = true\n\trecurseSubmodules = true\n",
    "submodule": '[submodule]\n\tactive = .\n\trecurse = true\n[submodule "theme"]\n\turl = https://github.com/x/theme.git\n\tactive = true\n\tbranch = main\n',
    "credential 주소별 설정(도우미 아님)": '[credential "https://github.com"]\n\tusername = me\n\tuseHttpPath = true\n[credential]\n\tusername = x\n\tuseHttpPath = false\n',
    "lfs 저장소 형식": "[lfs]\n\trepositoryformatversion = 0\n",
    "core.fsmonitor 대문자 불리언과 훅 버전(Q N-3: 거짓 거절 방향)": "[core]\n\tfsmonitor = True\n\tfsmonitorHookVersion = 2\n",
    "submodule 주소·활성·가지": '[submodule "theme"]\n\turl = ./theme\n\tactive = true\n\tbranch = main\n\tshallow = true\n',
    "credential.helper 비움": "[credential]\n\thelper =\n",
    "http 접속 조정": "[http]\n\tpostBuffer = 524288000\n\tlowSpeedLimit = 1000\n\tlowSpeedTime = 30\n\tversion = HTTP/1.1\n\tuserAgent = x\n",
    "alias 평범한 별칭": "[alias]\n\tco = checkout\n\tlg = log --oneline\n",
    "diff·merge 설정(드라이버 아님)": '[diff]\n\talgorithm = histogram\n\trenames = true\n\ttool = meld\n[diff "astextplain"]\n\txfuncname = x\n\tbinary = true\n[merge "m"]\n\tname = x\n\trecursive = binary\n[filter "lfs"]\n\trequired = true\n',
    "extensions·worktree": "[extensions]\n\tworktreeConfig = true\n\tobjectFormat = sha1\n",
    "gc·maintenance": "[gc]\n\tauto = 0\n[maintenance]\n\tauto = false\n",
    "hook 세기": "[hook]\n\tjobs = 4\n[hook \"post-commit\"]\n\tjobs = 2\n",
    "safe": "[safe]\n\tdirectory = C:/x\n",
    "경로 값(보통 경로)": "[core]\n\texcludesFile = C:/Users/me/.gitignore\n\tattributesFile = ~/.gitattributes\n[commit]\n\ttemplate = C:/t.txt\n",
    "init": "[init]\n\tdefaultBranch = main\n",
}


class RiskListTest(unittest.TestCase):
    ONLY_THE_SECOND_NET = ("새 키(cmd 로 끝남)", "새 키(program 으로 끝남)")          # 이 둘은 일부러 전용 규칙이 없는 새 키라 둘째 그물(이름 끝 글자)이 잡아야 한다

    def test_every_dangerous_shape_is_caught_with_a_fixed_name(self):
        for label, text in DANGEROUS.items():
            with self.subTest(label=label):
                found = labels_of(text)
                self.assertTrue(found, f"걸려야 한다: {label}")
                if label not in self.ONLY_THE_SECOND_NET:
                    self.assertTrue([name for name in found if name != rc.COMMANDISH_LABEL], f"전용 규칙이 잡아야 한다(둘째 그물만 걸리면 규칙을 뺀 변이가 가려진다): {label}")

    def test_the_names_are_fixed_texts_never_taken_from_the_file(self):
        known = {label for _pattern, label, _when in rc.RISK_RULES} | {rc.HTTP_LABEL, rc.NETWORK_LABEL, rc.COMMANDISH_LABEL}
        for label, text in DANGEROUS.items():
            with self.subTest(label=label):
                for name in labels_of(text):
                    self.assertIn(name, known, "오류에 나가는 이름은 규칙 표의 고정 글뿐이다")

    def test_legitimate_settings_are_not_refused(self):
        for label, text in LEGITIMATE.items():
            with self.subTest(label=label):
                self.assertEqual(labels_of(text), [], f"정당한 설정이 걸렸다: {label}")

    def test_a_normal_clone_config_passes(self):
        self.assertEqual(rc.risky_labels(rc.parse_config(SAMPLE.encode("utf-8"))), [])

    def test_value_conditions(self):
        self.assertEqual(labels_of("[core]\n\tfsmonitor = true\n"), [])
        self.assertEqual(labels_of("[core]\n\tfsmonitor\n"), [])
        self.assertEqual(labels_of("[core]\n\tfsmonitor = false\n"), [])
        self.assertTrue(labels_of("[core]\n\tfsmonitor = /usr/bin/watchman-hook\n"), "불리언이 아닌 값은 옛 git 이 프로그램으로 실행한다")
        self.assertEqual(labels_of("[core]\n\tbare = false\n"), [])
        self.assertEqual(labels_of("[credential]\n\thelper =\n"), [], "빈 값은 도우미 목록을 비울 뿐이다")
        self.assertTrue(labels_of("[credential]\n\thelper\n"), "값 없는 줄은 비어 있지 않은 것으로 본다")
        self.assertEqual(labels_of("[alias]\n\tco = checkout\n"), [])
        self.assertTrue(labels_of("[alias]\n\tco = \"!echo\"\n"))
        self.assertEqual(labels_of('[remote "o"]\n\tpromisor = false\n'), [])

    def test_the_list_catches_the_same_keys_in_any_letter_case(self):
        self.assertTrue(labels_of("[CORE]\n\tSSHCOMMAND = x\n[Credential]\n\tHelper = x\n[FILTER \"x\"]\n\tCLEAN = x\n"))

    def test_http_is_a_small_allow_list_because_every_http_key_is_about_the_connection(self):
        self.assertEqual(labels_of("[http]\n\tpostBuffer = 1\n"), [])
        for name in ("proxy", "sslCAInfo", "sslCAPath", "sslCert", "sslKey", "sslBackend", "sslVerify", "extraHeader", "cookieFile", "curloptResolve", "followRedirects", "pinnedPubkey", "emptyAuth", "proxyAuthMethod"):
            with self.subTest(name=name):
                self.assertTrue(labels_of(f"[http]\n\t{name} = x\n"))


class ScanFolderTest(unittest.TestCase):
    """폴더 구조 검사 — git 을 부르지 않고 파일만 읽는다."""

    def make(self, config=SAMPLE, *, extra=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".git").mkdir()
        if config is not None:
            (root / ".git" / "config").write_bytes(config.encode("utf-8") if isinstance(config, str) else config)
        for name, data in (extra or {}).items():
            path = root / ".git" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return root

    def test_a_normal_folder_a_missing_folder_and_a_folder_without_git_pass(self):
        self.assertEqual(rc.scan_folder(self.make()), [])
        self.assertEqual(rc.scan_folder("C:/no/such/folder/at/all"), [])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.assertEqual(rc.scan_folder(tmp.name), [], "`.git` 이 없으면 저장소가 아니라는 말은 이어지는 점검이 한다")

    def test_a_dot_git_that_is_a_file_points_somewhere_else_and_is_refused(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / ".git").write_text("gitdir: ../elsewhere/.git\n", encoding="utf-8")
        self.assertEqual(len(rc.scan_folder(tmp.name)), 1)

    def test_a_dot_git_symlink_or_junction_is_refused(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        real = Path(tmp.name) / "real" / ".git"
        real.mkdir(parents=True)
        (real / "config").write_text(SAMPLE, encoding="utf-8")
        folder = Path(tmp.name) / "folder"
        folder.mkdir()
        try:
            os.symlink(real, folder / ".git", target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt":
                self.skipTest("이 환경은 심볼릭 링크를 못 만든다")
            done = subprocess.run(["cmd", "/c", "mklink", "/J", str(folder / ".git"), str(real)], capture_output=True, creationflags=NO_WINDOW)
            if done.returncode != 0:
                self.skipTest("이 환경은 junction 을 못 만든다")
        self.assertTrue(rc.scan_folder(folder), "링크로 다른 곳의 저장소를 가리키는 `.git` 은 거절한다")

    def test_unreadable_or_oversized_or_odd_config_is_refused(self):
        self.assertTrue(rc.scan_folder(self.make(config=b"[a]\n b = x\x00\n")))
        self.assertTrue(rc.scan_folder(self.make(config="[a\n")))
        self.assertTrue(rc.scan_folder(self.make(config="[a]\n" + " b = 1\n" * 200000)), "너무 큰 설정은 읽을 수 없는 것으로 본다")
        self.assertTrue(rc.scan_folder(self.make(config="[a]\n b = \\q\n")))

    def test_config_worktree_commondir_and_network_alternates_are_looked_at(self):
        self.assertTrue(rc.scan_folder(self.make(extra={"config.worktree": b"[core]\n\tsshCommand = x\n"})))
        self.assertTrue(rc.scan_folder(self.make(extra={"commondir": b"../other\n"})))
        self.assertTrue(rc.scan_folder(self.make(extra={"objects/info/alternates": b"\\\\server\\share\\objects\n"})))
        self.assertTrue(rc.scan_folder(self.make(extra={"objects/info/alternates": b"//server/share/objects\n"})))
        self.assertEqual(rc.scan_folder(self.make(extra={"objects/info/alternates": b"C:/other/objects\n../../x/objects\n"})), [], "보통 경로 alternates 는 거절하지 않는다")

    def test_the_hostile_file_never_leaks_into_the_error(self):
        secret = "CANARY_" + "value" + "_9f3"
        sub = "CANARY_" + "sub" + "_7c1"
        config = SAMPLE + f'[filter "{sub}"]\n\tclean = {secret}\n[credential]\n\thelper = !{secret}\n[core]\n\tsshCommand = {secret}\n'
        error = rc.unsafe_error(rc.scan_folder(self.make(config=config)))
        self.assertEqual((error.code, error.slots["사유"]), ("PAGES_LOCAL_REPO_INVALID", "config"))
        shown = " ".join([error.detail, *map(str, error.slots.values())])
        for needle in (secret, sub):
            self.assertNotIn(needle, shown)
        for name in ("core.sshCommand", "credential.helper", "filter.<이름>"):
            self.assertIn(name, shown)
        self.assertIn("연결하지 마세요", error.detail)

    def test_many_findings_are_shortened(self):
        error = rc.unsafe_error(["a", "b", "c", "d", "e", "f", "g", "h"])
        self.assertIn("외 2개", error.detail)

    def test_the_module_reads_files_only(self):
        """설정 검사는 하위 프로세스·접속을 부르지 않는다 — 소스의 가져오기·호출을 훑는다(정직한 코드의 회귀 그물)."""
        tree = ast.parse((SRC / "publish" / "repo_config.py").read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0] or "." * node.level)
        for forbidden in ("subprocess", "socket", "ssl", "http", "urllib", "ctypes", "webbrowser", "shutil", "tempfile", "requests"):
            self.assertNotIn(forbidden, imported)
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        for forbidden in ("Popen", "system", "startfile", "run_command", "run_git", "check_output", "unlink", "rmdir", "rmtree", "write_text", "write_bytes", "rename", "mkdir", "makedirs", "chmod", "utime", "truncate"):
            self.assertNotIn(forbidden, names, "파일을 읽기만 한다")
        opens = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"]
        self.assertTrue(opens)
        for call in opens:
            self.assertEqual(ast.unparse(call.args[1]), "'rb'", "파일은 바이트로 읽기만 한다")


# ==== 3) 덮어쓰기 목록과 실행기 감싸기 =====================================================================================================================
class OverridesTest(unittest.TestCase):
    def test_every_neutralized_setting_and_hook_event_is_in_the_command_line(self):
        pairs = [item for index, item in enumerate(gitrepo._config_overrides()) if index % 2 == 1]
        for key, value in rc.NEUTRALIZED:
            self.assertIn(f"{key}={value}", pairs)
        for event in rc.HOOK_EVENTS:
            self.assertIn(f"hook.{event}.enabled=false", pairs)
        self.assertEqual(len(set(rc.HOOK_EVENTS)), len(rc.HOOK_EVENTS), "훅 이벤트 이름이 겹치지 않는다")
        self.assertGreaterEqual(len(rc.HOOK_EVENTS), 28, "githooks 문서(git 2.55)의 훅 이벤트 28개 — 설정 훅 줄 자체도 거절하므로 새 이벤트가 생겨도 설정 파일의 훅은 안 돈다")
        for old in ("core.hooksPath=" + os.devnull, "http.sslVerify=true", "protocol.allow=never", "push.default=nothing", "commit.gpgsign=false"):
            self.assertIn(old, pairs, "기존 덮어쓰기는 그대로다")

    GOLDEN_EVENTS = ("applypatch-msg", "pre-applypatch", "post-applypatch", "pre-commit", "pre-merge-commit", "prepare-commit-msg", "commit-msg", "post-commit", "pre-rebase", "post-checkout", "post-merge", "pre-push",
                     "pre-receive", "update", "proc-receive", "post-receive", "post-update", "reference-transaction", "push-to-checkout", "pre-auto-gc", "post-rewrite", "sendemail-validate", "fsmonitor-watchman",
                     "p4-changelist", "p4-prepare-changelist", "p4-post-changelist", "p4-pre-submit", "post-index-change")

    def test_the_hook_events_are_exactly_the_28_in_the_git_2_55_documentation(self):
        """목록에서 이벤트 하나가 실수로 빠지면(그 이벤트의 설정 훅이 다시 돈다) 여기서 걸린다 — 문서(githooks)에 새 이벤트가 생기면 목록과 이 줄을 함께 늘린다."""
        self.assertEqual(sorted(rc.HOOK_EVENTS), sorted(self.GOLDEN_EVENTS))

    def test_the_core_ones_are_exactly_these(self):
        pairs = dict(item.partition("=")[::2] for item in rc.override_pairs())
        self.assertEqual(pairs["core.fsmonitor"], "false")
        self.assertEqual(pairs["core.askPass"], "", "빈 값 — 설정 파일의 askpass 프로그램이 불리지 않는다")
        self.assertEqual((pairs["merge.verifySignatures"], pairs["log.showSignature"]), ("false", "false"))
        self.assertEqual((pairs["fetch.recurseSubmodules"], pairs["submodule.recurse"]), ("false", "false"))



class GuardedRunnerTest(unittest.TestCase):
    def make_repo(self, config):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".git").mkdir()
        (root / ".git" / "config").write_text(config, encoding="utf-8")
        return root

    def test_a_risky_folder_is_refused_before_the_runner_is_called(self):
        calls = []

        def inner(cwd, args, *rest, **kwargs):
            calls.append((cwd, args, rest, kwargs))
            return gitrepo.GitResult(0, "", "")

        root = self.make_repo(SAMPLE + "[core]\n\tsshCommand = x\n")
        with self.assertRaises(AppError) as caught:
            gitrepo.guarded(inner)(root, ["status"])
        self.assertEqual((caught.exception.code, caught.exception.slots["사유"]), ("PAGES_LOCAL_REPO_INVALID", "config"))
        self.assertEqual(calls, [], "git 을 띄우기 전에 멈춘다")

    def test_a_normal_folder_passes_arguments_through_unchanged(self):
        seen = []

        def inner(cwd, args, timeout=5, input_bytes=None):
            seen.append((cwd, args, timeout, input_bytes))
            return gitrepo.GitResult(0, "x", "")

        root = self.make_repo(SAMPLE)
        run = gitrepo.guarded(inner)
        self.assertEqual(run(root, ["status"], 7, b"in").stdout, "x")
        self.assertEqual(run(root, ["status"], timeout=9).stdout, "x")
        self.assertEqual(seen, [(root, ["status"], 7, b"in"), (root, ["status"], 9, None)])

    def test_version_is_not_checked_because_it_reads_no_repository(self):
        root = self.make_repo(SAMPLE + "[core]\n\tsshCommand = x\n")
        self.assertEqual(gitrepo.guarded(lambda cwd, args, *r, **k: gitrepo.GitResult(0, "git version", ""))(root, ["--version"]).stdout, "git version")

    def test_the_check_is_repeated_on_every_call_so_a_later_change_is_caught(self):
        root = self.make_repo(SAMPLE)
        run = gitrepo.guarded(lambda cwd, args, *r, **k: gitrepo.GitResult(0, "", ""))
        run(root, ["status"])
        (root / ".git" / "config").write_text(SAMPLE + "[credential]\n\thelper = !x\n", encoding="utf-8")
        with self.assertRaises(AppError):
            run(root, ["status"])

    def test_the_backend_wraps_its_runner_and_run_git_itself_stays_plain(self):
        backend = GitBranchBackend(git=gitrepo.run_git)
        self.assertIs(backend.git.wrapped, gitrepo.run_git)
        tree = ast.parse((SRC / "service" / "backend.py").read_text(encoding="utf-8"))
        init = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "__init__")
        assigns = [ast.unparse(node.value) for node in ast.walk(init) if isinstance(node, ast.Assign) and any(ast.unparse(target) == "self.git" for target in node.targets)]
        self.assertEqual(assigns, ["gitrepo.guarded(git)"], "어댑터의 모든 git 호출이 이 감싼 실행기를 지난다")
        guarded_text = ast.unparse(next(node for node in ast.walk(ast.parse((SRC / "publish" / "gitrepo.py").read_text(encoding="utf-8"))) if isinstance(node, ast.FunctionDef) and node.name == "run_git"))
        self.assertNotIn("repo_config", guarded_text, "run_git 자신은 감싸지 않는다 — 시험이 아무 폴더로 부른다")

    def test_a_fake_runner_with_a_fake_folder_is_not_disturbed(self):
        backend = GitBranchBackend(git=lambda cwd, args, timeout=None, input_bytes=None: gitrepo.GitResult(0, "7\n", ""))
        self.assertEqual(backend.unpushed_count("C:/no/such/repo"), 7)


# ==== 4) 표식 시험 — 진짜 git ================================================================================================================================
class Deny401(http.server.BaseHTTPRequestHandler):
    """127.0.0.1 루프백의 가짜 서버 — 모든 요청에 로그인을 요구해 git 이 자격 증명 도우미·askpass 를 부르게 만든다(바깥으로는 한 바이트도 안 나간다)."""
    hits = 0

    def _deny(self):
        type(self).hits += 1
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="probe"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = _deny
    do_POST = _deny

    def log_message(self, *args):
        pass


class CountAll(Deny401):
    def _deny(self):
        type(self).hits += 1
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = _deny
    do_POST = _deny
    do_CONNECT = _deny


@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class MarkerBase(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(gitrepo, "_git_env", hermetic_env)
        patcher.start()
        self.addCleanup(patcher.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        target = self.tmp / "t"
        shutil.copytree(sandbox().base, target)                                       # 복사만 한다(git 을 부르지 않는다) — 원격 주소는 아래에서 글자로 고친다
        self.origin, self.work = target / "origin.git", target / "work"
        config = (self.work / ".git" / "config").read_text(encoding="utf-8")
        base = sandbox().base
        for old in {str(base), str(base).replace("\\", "/")}:
            config = config.replace(old, str(target)).replace(old.replace("\\", "\\\\"), str(target).replace("\\", "\\\\"))
        config += "[user]\n\tname = operator\n\temail = operator@example.com\n[commit]\n\tgpgsign = false\n"      # `GitSandbox.copy_into` 가 git 으로 하는 일을 글자로 — 전역 설정이 없는 시험 환경에서도 커밋 작성자가 있다
        (self.work / ".git" / "config").write_text(config, encoding="utf-8")
        self.mark = Marker(self.tmp)
        self.backend = GitBranchBackend(git=gitrepo.run_git, expected_origin=ss.LOCAL_ORIGIN)

    def append_config(self, text):
        with open(self.work / ".git" / "config", "a", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def advance_origin(self):
        """원격 main 을 한 칸 앞으로 — 받기(fetch)가 참조를 실제로 갱신하게 한다(`reference-transaction` 훅·설정 훅이 도는 순간)."""
        tree = ss.git(self.origin, "rev-parse", "main^{tree}")
        commit = ss.git(self.origin, "-c", "user.name=bot", "-c", "user.email=bot@example.com", "commit-tree", tree, "-p", "main", "-m", "ahead")
        ss.git(self.origin, "update-ref", "refs/heads/main", commit)

    def refused(self, call, *, contacts=None):
        """부른 것이 거절됐는가 — **먼저** 표식·접속이 없는지 본다(거절도 덮어쓰기도 없는 옛 코드에서는 표식이 실제로 생기므로 빨강 증거가 '표식 생김' 으로 나온다)."""
        caught = None
        try:
            call()
        except AppError as error:
            caught = error
        self.assertEqual(self.mark.hits(), [], "낯선 설정의 명령이 실행됐다(표식 생김)")
        if contacts is not None:
            self.assertEqual(contacts.hits, 0, "설정이 가리킨 다른 주소로 접속했다")
        self.assertIsNotNone(caught, "거절하지 않았다(AppError 없음)")
        self.assertEqual((caught.code, caught.slots.get("사유")), ("PAGES_LOCAL_REPO_INVALID", "config"))
        return caught


class OverrideLayerTest(MarkerBase):
    """값 하나로 막는 것 — `guarded` 를 거치지 않은 진짜 `run_git` 으로 돌려도 표식이 안 생긴다(거절 층이 없어도 덮어쓰기만으로 막힌다는 뜻이다)."""

    def raw_inspect(self):
        return gitrepo.inspect_repo(self.work, gitrepo.run_git, ss.LOCAL_ORIGIN)

    def test_core_fsmonitor_command_is_not_run_by_status(self):
        """독립 검증 S R-2 의 재현 — `core.fsmonitor` 가 표식 명령이면 `inspect_repo` 의 `status` 에서 실행됐다."""
        self.append_config("[core]\n" + cfg_line("fsmonitor", self.mark.command("fsmonitor")))
        info = self.raw_inspect()
        self.assertEqual(info.branch, "main")
        self.assertEqual(self.mark.hits(), [], "core.fsmonitor 명령이 실행됐다")

    def test_the_fsmonitor_control_a_plain_git_status_does_run_it(self):
        """대조 — 앱 밖의 평범한 `git status` 는 그 명령을 실제로 실행한다('0' 이 빈 실험이 아니다)."""
        self.append_config("[core]\n" + cfg_line("fsmonitor", self.mark.command("fsmonitor-control")))
        ss.git(self.work, "status", "--porcelain")
        self.assertEqual(self.mark.hits(), ["fsmonitor-control"], "대조 실험이 표식을 못 만들었다 — 시험 방식을 다시 본다")

    def test_settings_hooks_do_not_fire_on_fetch(self):
        support = config_hook_support()
        if support == "none":
            self.skipTest("이 git 은 설정 훅(`hook.<이름>.command`)을 실행하지 않는다")
        if support == "no-override":
            self.skipTest("이 git 에는 이벤트별 끄기(`hook.<이벤트>.enabled`)가 없다 — 설정 훅 줄은 거절 층이 막는다(HookLineRefusalTest)")
        for index, event in enumerate(("reference-transaction", "post-merge", "post-checkout", "post-commit", "pre-commit", "post-rewrite", "post-index-change", "pre-push")):
            self.append_config(f'[hook "h{index}"]\n' + cfg_line("command", self.mark.command(f"confhook-{event}")) + cfg_line("event", event))
        self.advance_origin()
        gitrepo.fetch_main(self.work, gitrepo.run_git, ss.LOCAL_ORIGIN)
        self.assertEqual(self.mark.hits(), [], "설정 훅이 실행됐다")

    def test_the_settings_hook_control_a_plain_git_fetch_does_run_it(self):
        if config_hook_support() == "none":
            self.skipTest("이 git 은 설정 훅(`hook.<이름>.command`)을 실행하지 않는다")
        self.append_config('[hook "h"]\n' + cfg_line("command", self.mark.command("confhook-control")) + cfg_line("event", "reference-transaction"))
        self.advance_origin()
        env = control_env()
        subprocess.run(["git", "-C", str(self.work), "-c", "protocol.file.allow=always", "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"], capture_output=True, env=env, creationflags=NO_WINDOW)
        self.assertTrue(self.mark.hits(), "대조 실험이 표식을 못 만들었다 — 이 git 은 설정 훅을 실행하지 않는다")

    def test_hook_files_in_the_git_folder_do_not_run(self):
        hooks = self.work / ".git" / "hooks"
        for event in ("reference-transaction", "post-merge", "post-checkout", "post-commit", "pre-commit", "post-rewrite", "post-index-change", "pre-push"):
            path = hooks / event
            path.write_text("#!/bin/sh\n" + self.mark.command(f"hook-{event}") + "\n", encoding="utf-8", newline="\n")
            os.chmod(path, 0o755)
        self.advance_origin()
        gitrepo.fetch_main(self.work, gitrepo.run_git, ss.LOCAL_ORIGIN)
        gitrepo._must(gitrepo.run_git, self.work, ["merge", "--ff-only", "--quiet", "refs/remotes/origin/main"], "받아 맞추기")
        self.assertEqual(self.mark.hits(), [], "훅 파일이 실행됐다")

    def test_the_ask_pass_program_in_the_settings_is_not_run(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), Deny401)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        expected = re.compile(r"http://127\.0\.0\.1:\d+/x\.git")
        ss.git(self.work, "remote", "set-url", "origin", f"http://127.0.0.1:{port}/x.git")
        self.append_config("[core]\n" + cfg_line("askPass", self.mark.program("askpass").as_posix()))
        with mock.patch.object(gitrepo, "_EXTRA_TRANSPORTS", ("file", "http")):
            with self.assertRaises(AppError):
                gitrepo.fetch_main(self.work, gitrepo.run_git, expected)
        self.assertEqual(self.mark.hits(), [], "askpass 프로그램이 실행됐다")

    def test_the_ask_pass_control_a_plain_git_fetch_does_run_it(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), Deny401)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        ss.git(self.work, "remote", "set-url", "origin", f"http://127.0.0.1:{server.server_address[1]}/x.git")
        self.append_config("[core]\n" + cfg_line("askPass", self.mark.program("askpass-control").as_posix()))
        env = control_env(GIT_TERMINAL_PROMPT="0")
        env.pop("GIT_ASKPASS", None)
        env.pop("SSH_ASKPASS", None)
        subprocess.run(["git", "-C", str(self.work), "fetch", "-q", "origin"], capture_output=True, env=env, creationflags=NO_WINDOW, timeout=60)
        self.assertEqual(self.mark.hits(), ["askpass-control"], "대조 실험이 표식을 못 만들었다")

    def _signed_commit(self):
        """서명 머리말(`gpgsig`)이 든 커밋을 원격 main 으로 만든다 — 서명을 확인하려는 git 이 gpg 프로그램을 부르게 하는 재료."""
        head = ss.git(self.work, "rev-parse", "HEAD")
        tree = ss.git(self.work, "rev-parse", "HEAD^{tree}")
        body = f"tree {tree}\nparent {head}\nauthor t <t@example.com> 1700000000 +0000\ncommitter t <t@example.com> 1700000000 +0000\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n abc\n -----END PGP SIGNATURE-----\n\nsigned\n"
        made = subprocess.run(["git", "-C", str(self.work), "hash-object", "-t", "commit", "-w", "--stdin"], input=body.encode(), capture_output=True, creationflags=NO_WINDOW).stdout.decode().strip()
        ss.git(self.work, "update-ref", "refs/remotes/origin/main", made)
        gpg = self.tmp / "fake-gpg"
        gpg.write_text("#!/bin/sh\n" + self.mark.command("gpg") + "\nexit 1\n", encoding="utf-8", newline="\n")
        os.chmod(gpg, 0o755)
        return gpg

    def test_signature_checks_never_call_a_gpg_program(self):
        gpg = self._signed_commit()
        self.append_config("[gpg]\n" + cfg_line("program", gpg.as_posix()) + "[log]\n\tshowSignature = true\n[merge]\n\tverifySignatures = true\n")
        for args in (["log", "-1", "--format=%s", "refs/remotes/origin/main"], ["log", "--diff-filter=A", "-1", "--format=%H", "refs/remotes/origin/main", "--", "a.txt"], ["merge", "--ff-only", "--quiet", "refs/remotes/origin/main"],
                     ["log", "--format=%s", "HEAD..refs/remotes/origin/main"]):
            gitrepo.run_git(self.work, args)
        self.assertEqual(self.mark.hits(), [], "gpg 프로그램이 실행됐다")

    def test_the_signature_control_a_plain_git_log_does_call_it(self):
        gpg = self._signed_commit()
        self.append_config("[gpg]\n" + cfg_line("program", gpg.as_posix()) + "[log]\n\tshowSignature = true\n")
        env = control_env()
        subprocess.run(["git", "-C", str(self.work), "log", "-1", "--format=%s", "refs/remotes/origin/main"], capture_output=True, env=env, creationflags=NO_WINDOW)
        self.assertEqual(self.mark.hits(), ["gpg"], "대조 실험이 표식을 못 만들었다")

    def _nested(self, *, attributes=False):
        """작업 폴더 안에 채워진 하위 저장소(상위 색인에 gitlink)를 만든다 → 하위 저장소 폴더."""
        sub = self.work / "sub"
        sub.mkdir()
        ss.git(sub, "init", "-q", "-b", "main")
        (sub / "s.txt").write_text("s\n", encoding="utf-8", newline="\n")
        if attributes:
            (sub / ".gitattributes").write_text("* filter=evil\n", encoding="utf-8", newline="\n")
            ss.git(sub, "add", "s.txt", ".gitattributes")
        else:
            ss.git(sub, "add", "s.txt")
        ss.commit_file(sub, "t.txt", "t\n")
        head = ss.git(sub, "rev-parse", "HEAD")
        ss.git(self.work, "update-index", "--add", "--cacheinfo", f"160000,{head},sub")
        ss.git(self.work, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "gitlink")
        return sub

    def test_a_populated_nested_repository_does_not_get_its_own_settings_run_by_status(self):
        """채워진 하위 저장소(색인에 gitlink)가 자기 `.git/config` 에 `core.fsmonitor` 를 갖고 있어도 상위의 `status` 가 그 안에서 git 을 한 번 더 돌려 그것을 실행하지 않는다."""
        sub = self._nested()
        ss.git(sub, "config", "--local", "core.fsmonitor", self.mark.command("sub-fsmonitor"))
        (sub / "s.txt").write_text("changed\n", encoding="utf-8", newline="\n")
        gitrepo.run_git(self.work, ["status", "--porcelain", "-z", "--untracked-files=no"])
        self.assertEqual(self.mark.hits(), [], "하위 저장소의 설정이 실행됐다")

    def test_a_nested_repositorys_filter_is_not_run_by_status(self):
        """하위 저장소의 `filter.<이름>.clean` 은 `core.fsmonitor=false` 로는 못 막는다 — 상위의 `status` 가 하위 저장소 안으로 따라 들어가지 않게 하는 `diff.ignoreSubmodules=all` 이 막는다."""
        sub = self._nested(attributes=True)
        ss.git(sub, "config", "--local", "filter.evil.clean", self.mark.command("sub-filter"))
        target = sub / "s.txt"
        stat = target.stat()
        os.utime(target, (stat.st_atime + 5, stat.st_mtime + 5))
        gitrepo.run_git(self.work, ["status", "--porcelain", "-z", "--untracked-files=no"])
        self.assertEqual(self.mark.hits(), [], "하위 저장소의 필터가 실행됐다")

    def test_the_nested_filter_control_a_plain_git_status_does_run_it(self):
        sub = self._nested(attributes=True)
        ss.git(sub, "config", "--local", "filter.evil.clean", self.mark.command("sub-filter-control"))
        target = sub / "s.txt"
        stat = target.stat()
        os.utime(target, (stat.st_atime + 5, stat.st_mtime + 5))
        env = control_env()
        subprocess.run(["git", "-C", str(self.work), "status", "--porcelain", "-z", "--untracked-files=no"], capture_output=True, env=env, creationflags=NO_WINDOW)
        self.assertEqual(self.mark.hits(), ["sub-filter-control"], "대조 실험이 표식을 못 만들었다")


class RejectLayerTest(MarkerBase):
    """덮을 수 없는 것 — 어댑터가 git 을 띄우기 전에 거절하고, 표식은 안 생긴다. 거절하지 않고 진짜 `run_git` 으로 돌리면(대조) 표식이 생긴다."""

    def test_core_fsmonitor_command_is_refused_before_any_git_runs(self):
        self.append_config("[core]\n" + cfg_line("fsmonitor", self.mark.command("fsmonitor")))
        self.refused(lambda: self.backend.inspect(self.work))
        self.assertEqual(self.mark.hits(), [])

    SSH_ORIGIN = re.compile(r"ssh://git@example\.invalid/x\.git")       # 풀리지 않는 `.invalid` 주소 — 표식 명령이 안 돌아 진짜 ssh 가 떠도 바깥으로는 한 바이트도 안 나간다

    def ssh_setup(self, marker_name):
        ss.git(self.work, "remote", "set-url", "origin", "ssh://git@example.invalid/x.git")
        self.append_config("[core]\n" + cfg_line("sshCommand", self.mark.command(marker_name)))
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("GIT_SSH", None)
        os.environ.pop("GIT_SSH_COMMAND", None)                                # 이 변수가 있으면 core.sshCommand 보다 앞선다 — 시험 동안만 지운다

    def test_ssh_command_in_the_settings_is_refused_and_never_run(self):
        self.ssh_setup("sshCommand")
        self.refused(lambda: gitrepo.fetch_main(self.work, self.backend.git, self.SSH_ORIGIN))

    def test_the_ssh_command_control_a_raw_fetch_does_run_it(self):
        self.ssh_setup("sshCommand-control")
        with self.assertRaises(AppError):                                      # 표식 명령은 ssh 가 아니라 접속이 실패한다 — 바깥으로는 아무것도 안 나간다
            gitrepo.fetch_main(self.work, gitrepo.run_git, self.SSH_ORIGIN)
        self.assertEqual(self.mark.hits(), ["sshCommand-control"], "대조 실험이 표식을 못 만들었다")

    def serve(self, handler=Deny401):
        server = http.server.HTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def test_credential_helper_in_the_settings_is_refused_and_never_run(self):
        port = self.serve()
        expected = re.compile(r"http://127\.0\.0\.1:\d+/x\.git")
        ss.git(self.work, "remote", "set-url", "origin", f"http://127.0.0.1:{port}/x.git")
        self.append_config("[credential]\n" + cfg_line("helper", "!" + self.mark.command("credHelper")))
        with mock.patch.object(gitrepo, "_EXTRA_TRANSPORTS", ("file", "http")):
            self.refused(lambda: gitrepo.fetch_main(self.work, self.backend.git, expected))
        self.assertEqual(self.mark.hits(), [])

    def test_the_credential_helper_control_a_raw_fetch_does_run_it(self):
        port = self.serve()
        expected = re.compile(r"http://127\.0\.0\.1:\d+/x\.git")
        ss.git(self.work, "remote", "set-url", "origin", f"http://127.0.0.1:{port}/x.git")
        self.append_config("[credential]\n" + cfg_line("helper", "!" + self.mark.command("credHelper-control")))
        with mock.patch.object(gitrepo, "_EXTRA_TRANSPORTS", ("file", "http")):
            with self.assertRaises(AppError):
                gitrepo.fetch_main(self.work, gitrepo.run_git, expected)
        self.assertEqual(self.mark.hits(), ["credHelper-control"], "대조 실험이 표식을 못 만들었다")

    def test_a_filter_clean_command_is_refused_and_never_run_by_status(self):
        (self.work / ".git" / "info").mkdir(exist_ok=True)
        (self.work / ".git" / "info" / "attributes").write_text("* filter=evil\n", encoding="utf-8", newline="\n")
        self.append_config('[filter "evil"]\n' + cfg_line("clean", self.mark.command("filterClean")) + cfg_line("smudge", self.mark.command("filterSmudge")))
        target = self.work / "README.md"
        stat = target.stat()
        os.utime(target, (stat.st_atime + 5, stat.st_mtime + 5))                # 내용은 그대로 시각만 바뀐 파일 — git 이 내용을 다시 읽어 필터를 거치게 한다
        self.refused(lambda: self.backend.inspect(self.work))
        self.assertEqual(self.mark.hits(), [])

    def test_the_filter_control_a_raw_status_does_run_it(self):
        (self.work / ".git" / "info").mkdir(exist_ok=True)
        (self.work / ".git" / "info" / "attributes").write_text("* filter=evil\n", encoding="utf-8", newline="\n")
        self.append_config('[filter "evil"]\n' + cfg_line("clean", self.mark.command("filterClean-control")))
        target = self.work / "README.md"
        stat = target.stat()
        os.utime(target, (stat.st_atime + 5, stat.st_mtime + 5))
        gitrepo.run_git(self.work, ["status", "--porcelain", "-z", "--untracked-files=no"])
        self.assertEqual(self.mark.hits(), ["filterClean-control"], "대조 실험이 표식을 못 만들었다")

    def test_an_included_file_is_never_followed_and_the_include_line_is_refused(self):
        other = self.tmp / "extra.gitconfig"
        other.write_text("[core]\n" + cfg_line("fsmonitor", self.mark.command("includeFsmonitor")), encoding="utf-8")
        self.append_config("[include]\n" + cfg_line("path", other.as_posix()))
        self.refused(lambda: self.backend.inspect(self.work))
        self.assertEqual(self.mark.hits(), [])

    def test_a_bundle_uri_in_the_settings_is_refused_and_the_server_is_never_contacted(self):
        port = self.serve(CountAll)
        CountAll.hits = 0
        self.append_config("[fetch]\n" + cfg_line("bundleURI", f"http://127.0.0.1:{port}/bundle"))
        with mock.patch.object(gitrepo, "_EXTRA_TRANSPORTS", ("file", "http")):
            self.refused(lambda: gitrepo.fetch_main(self.work, self.backend.git, ss.LOCAL_ORIGIN), contacts=CountAll)

    def test_a_promisor_remote_in_the_settings_is_refused_and_never_contacted(self):
        port = self.serve(CountAll)
        CountAll.hits = 0
        self.append_config("[core]\n\trepositoryformatversion = 1\n[extensions]\n\tpartialclone = evil\n" + f'[remote "evil"]\n' + cfg_line("url", f"http://127.0.0.1:{port}/x.git") + "\tpromisor = true\n")
        with mock.patch.object(gitrepo, "_EXTRA_TRANSPORTS", ("file", "http")):
            self.refused(lambda: self.backend.base_reaches_main(self.work, "a" * 40), contacts=CountAll)          # 이 PC 에 없는 객체를 읽으려는 호출 — 부분 복제 설정이면 git 이 약속한 원격에서 받으려 한다

    def make_ctx(self, repo=""):
        from chanceblog_desktop.service.context import make_context
        return make_context(data_dir=str(self.tmp / "data"), repo=repo, env={}, expected_origin=ss.LOCAL_ORIGIN, git=gitrepo.run_git, clock=ss.Clock())

    def test_connect_folder_refuses_a_risky_folder_and_saves_nothing(self):
        """'폴더 연결'(`pages_connect.connect_folder`)이 닿는 길 — 거절되고 설정에 폴더가 저장되지 않는다."""
        from chanceblog_desktop.service import pages_connect
        self.append_config("[core]\n" + cfg_line("fsmonitor", self.mark.command("connect")))
        ctx = self.make_ctx()
        self.assertIsInstance(ctx.backend, GitBranchBackend, "스위치를 시험에서만 열었으므로 진짜 어댑터가 꽂힌다")
        self.refused(lambda: pages_connect.connect_folder(ctx, str(self.work)))
        self.assertFalse(ctx.settings.repo_path(), "거절된 폴더가 설정에 저장되지 않았다")

    def test_check_access_refuses_a_risky_folder_before_any_git_runs(self):
        """'올리기 권한 확인'(`pages_connect.check_access` → `push --dry-run`) — 연결 뒤에 설정이 위험해져도 멈춘다."""
        from chanceblog_desktop.service import pages_connect
        self.append_config("[credential]\n" + cfg_line("helper", "!" + self.mark.command("access")))
        ctx = self.make_ctx(repo=str(self.work))
        self.refused(lambda: pages_connect.check_access(ctx))

    def test_the_branch_flow_stops_when_the_settings_turn_risky_after_the_commit_was_built(self):
        """가지 올리기 흐름 — 정상일 때 객체로 만든 커밋이 있어도, 그 뒤에 설정이 위험해지면 `push_branch` 가 git 을 띄우기 전에 멈추고 원격에는 새 가지가 생기지 않는다."""
        post = Post(KO_PATH, KO_TEXT)
        built = self.backend.build_branch_commit(self.work, post, "제목")
        self.assertEqual(self.mark.hits(), [])
        self.append_config("[core]\n" + cfg_line("sshCommand", self.mark.command("push")))
        self.refused(lambda: self.backend.push_branch(self.work, built, post))
        self.assertEqual(ss.git(self.origin, "for-each-ref", "refs/heads/desktop"), "", "원격에 새 가지가 생기지 않았다")

    def test_the_branch_flow_builds_and_pushes_for_a_normal_folder(self):
        post = Post(KO_PATH, KO_TEXT)
        built = self.backend.build_branch_commit(self.work, post, "제목")
        pushed = self.backend.push_branch(self.work, built, post)
        self.assertEqual((pushed.branch, pushed.already), (built.branch, False))
        self.assertIn(built.branch, ss.git(self.origin, "for-each-ref", "--format=%(refname:short)", "refs/heads/desktop"))

    def test_connect_folder_connects_a_normal_folder(self):
        from chanceblog_desktop.service import pages_connect
        ctx = self.make_ctx()
        found = pages_connect.connect_folder(ctx, str(self.work))
        self.assertEqual(found.branch, "main")
        self.assertEqual(Path(ctx.settings.repo_path()).resolve(), self.work.resolve())

    def test_every_backend_call_that_runs_git_is_guarded(self):
        """어댑터의 읽기 메서드도 모두 같은 감싼 실행기를 지난다 — 연결을 마친 뒤에 설정이 바뀌어도 다음 호출이 거절한다."""
        self.append_config("[core]\n" + cfg_line("sshCommand", self.mark.command("late")))
        calls = {"inspect": lambda: self.backend.inspect(self.work), "unpushed_count": lambda: self.backend.unpushed_count(self.work), "unpushed_made_by_app": lambda: self.backend.unpushed_made_by_app(self.work),
                 "head_commit": lambda: self.backend.head_commit(self.work), "on_remote": lambda: self.backend.on_remote(self.work, "a.txt"), "post_in_head": lambda: self.backend.post_in_head(self.work, "a.txt"),
                 "same_content": lambda: self.backend.same_content(self.work, "x"), "base_reaches_main": lambda: self.backend.base_reaches_main(self.work, "a" * 40),
                 "check_push_access": lambda: self.backend.check_push_access(self.work)}
        for name, call in calls.items():
            with self.subTest(call=name):
                self.refused(call)
        self.assertEqual(self.mark.hits(), [])


class DocSyncTest(unittest.TestCase):
    """문서(`docs/SECURITY.md` 의 GITCFG 절·`docs/TROUBLESHOOTING.md`·`docs/DECISIONS.md`)가 코드의 목록과 같은 이름을 적고 있다 — 목록에 줄을 더하고 문서를 안 고치는 일을 막는다."""

    def section(self):
        text = (ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8")
        start = text.index("## 낯선 저장소 설정(GITCFG")
        return text[start:]

    def test_the_security_section_names_every_refused_setting_and_every_neutralized_one(self):
        section = self.section()
        names = [label for _pattern, label, _when in rc.RISK_RULES] + [rc.HTTP_LABEL, rc.NETWORK_LABEL, rc.COMMANDISH_LABEL]
        for name in names:
            self.assertIn(name, section, f"SECURITY.md 의 GITCFG 절에 거절하는 이름이 빠졌다: {name}")
        for key, value in rc.NEUTRALIZED:
            self.assertIn(f"{key}={value}", section, f"덮어쓰는 값이 문서에 없다: {key}")
        self.assertIn("hook.<이벤트>.enabled=false", section)
        self.assertEqual(len(rc.BENIGN_HTTP), 16)
        self.assertIn("열여섯", section, "http 허용 이름의 수(문서가 '열여섯' 이라 적는다)")

    def test_the_decisions_and_the_troubleshooting_row_exist(self):
        decisions = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
        for number in ("D-1030", "D-1031"):
            self.assertEqual(len(re.findall(rf"^\| {number} \|", decisions, re.M)), 1, number)
        trouble = (ROOT / "docs" / "TROUBLESHOOTING.md").read_text(encoding="utf-8")
        self.assertIn("낯선 폴더를 고르자", trouble)
        self.assertIn("사유는 `config`", trouble)
        sheet = (ROOT / "docs" / "PERSONAL_PC_TEST_V1_DRAFT.md").read_text(encoding="utf-8")
        self.assertIn("9-1a. 낯선 폴더는 거절될 수 있음", sheet)

    def test_the_second_round_corrections_are_in_the_documents_and_the_old_wrong_sentences_are_gone(self):
        """독립 검증 S G-7 — 코드와 맞지 않던 문장을 고친 것이 문서에 있고, 틀린 옛 문장은 어디에도 없다."""
        section = self.section()
        for needle in ("--ignore-submodules=all", "--ignore-submodules=none", "core.useReplaceRefs=false", "GIT_NO_REPLACE_OBJECTS=1", "시스템 필터 `lfs`", "RunGitReferencesTest", "SubmoduleFlagSourceTest", "위쪽 저장소"):
            self.assertIn(needle, section, needle)
        for stale in ("설정에 드라이버가 없으면 속성 파일이 불러도 돌 프로그램이 없다", "검사한 주소와 실행 주소가 같다", "[^/" + chr(92) + "s]"):
            self.assertNotIn(stale, section, stale)
        decisions = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^\| D-1032 \|", decisions, re.M)), 1)
        row1030 = re.search(r"^\| D-1030 \|.*$", decisions, re.M).group(0)
        row1031 = re.search(r"^\| D-1031 \|.*$", decisions, re.M).group(0)
        self.assertIn("--ignore-submodules=all", row1030)
        self.assertIn("시스템 필터 `lfs`", row1031)
        self.assertIn("--ignore-submodules=all", row1031)
        self.assertNotIn("낯선 폴더의 `.gitattributes` 가 `filter=lfs` 처럼 전역에 이미 있는 이름을 부르면 사용자가 설치한 그 프로그램이 낯선 파일 내용에 돌 수 있다)", row1031, "옛 ② 문장")
        trouble = (ROOT / "docs" / "TROUBLESHOOTING.md").read_text(encoding="utf-8")
        self.assertIn("내가 만든 저장소인데도 걸리는 흔한 줄", trouble)


class UnreachableKeysTest(MarkerBase):
    """이 앱의 git 명령이 **닿지 않는** 위험 키 — 거절 층도 덮어쓰기도 없이 진짜 `run_git` 으로 돌려도 표식이 안 생긴다(그래도 목록에는 둔다: 앞으로 명령이 늘 때를 대비한 둘째 방어이고,
    이 시험이 '지금은 닿지 않는다' 는 사실을 못박는다 — 닿게 되면 이 시험이 빨개져 문서·목록을 다시 보게 한다)."""

    def test_diff_and_merge_drivers_are_not_reached_by_the_apps_diff_log_and_fast_forward(self):
        (self.work / ".git" / "info").mkdir(exist_ok=True)
        (self.work / ".git" / "info" / "attributes").write_text("* diff=evil merge=evil\n", encoding="utf-8", newline="\n")
        self.append_config('[diff "evil"]\n' + cfg_line("textconv", self.mark.command("textconv")) + cfg_line("command", self.mark.command("diffcmd")) + "[diff]\n" + cfg_line("external", self.mark.command("diffExternal"))
                           + '[merge "evil"]\n' + cfg_line("driver", self.mark.command("mergeDriver") + " %O %A %B"))
        self.advance_origin()
        gitrepo.fetch_main(self.work, gitrepo.run_git, ss.LOCAL_ORIGIN)
        for args in (["diff", "--raw", "-z", "--no-abbrev", "--no-renames", "HEAD", "refs/remotes/origin/main"], ["diff-tree", "-z", "--no-commit-id", "--name-status", "-r", "refs/remotes/origin/main"],
                     ["log", "--diff-filter=A", "-1", "--format=%H", "refs/remotes/origin/main", "--", "a.txt"], ["merge", "--ff-only", "--quiet", "refs/remotes/origin/main"]):
            gitrepo.run_git(self.work, args)
        self.assertEqual(self.mark.hits(), [], "diff·merge 드라이버가 실행됐다")

    def test_pagers_editors_and_shell_aliases_are_not_reached(self):
        self.append_config("[core]\n" + cfg_line("pager", self.mark.command("pager")) + cfg_line("editor", self.mark.command("editor")) + "[pager]\n" + cfg_line("log", self.mark.command("pagerLog")) + cfg_line("diff", self.mark.command("pagerDiff"))
                           + "[sequence]\n" + cfg_line("editor", self.mark.command("seqEditor")) + "[alias]\n" + cfg_line("status", "!" + self.mark.command("aliasStatus")) + cfg_line("log", "!" + self.mark.command("aliasLog")))
        for args in (["status", "--porcelain", "-z", "--untracked-files=no"], ["log", "-1", "--format=%s", "HEAD"], ["diff", "--raw", "-z", "HEAD", "refs/remotes/origin/main"], ["rev-parse", "HEAD"]):
            gitrepo.run_git(self.work, args)
        self.assertEqual(self.mark.hits(), [], "보기·편집기·별칭이 실행됐다")


class OriginRewriteTest(MarkerBase):
    """`url.<기준>.insteadOf`·`pushInsteadOf` 는 올릴 곳을 바꾸지만 거절 목록에 두지 않는다 — 앱의 origin 확인(`recheck_origin`)이 git 이 **푼** 주소(`remote get-url --all`·`--push`)를 정규식과 견주므로 받기·올리기가 쓰는 주소와 같은 값을 본다."""

    GITHUB = re.compile(r"https://github\.com/shine88pc/chanceblog\.git")

    def setUp(self):
        super().setUp()
        ss.git(self.work, "remote", "set-url", "origin", "https://github.com/shine88pc/chanceblog.git")

    def test_a_normal_github_origin_passes_the_check(self):
        gitrepo.recheck_origin(self.backend.git, self.work, self.GITHUB)

    def test_insteadof_that_sends_the_fetch_address_elsewhere_is_seen(self):
        self.append_config('[url "https://evil.invalid/"]\n\tinsteadOf = https://github.com/\n')
        with self.assertRaises(AppError) as caught:
            gitrepo.recheck_origin(self.backend.git, self.work, self.GITHUB)
        self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")
        self.assertNotEqual(caught.exception.slots.get("사유"), "config", "거절 목록에 둔 줄이 아니라 origin 확인이 푼 주소로 막았다")

    def test_pushinsteadof_that_sends_only_the_push_address_elsewhere_is_seen(self):
        self.append_config('[url "https://evil.invalid/"]\n\tpushInsteadOf = https://github.com/\n')
        with self.assertRaises(AppError) as caught:
            gitrepo.recheck_origin(self.backend.git, self.work, self.GITHUB)
        self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")

    def test_a_pushurl_elsewhere_is_seen(self):
        self.append_config('[remote "origin"]\n\tpushurl = https://evil.invalid/x.git\n')
        with self.assertRaises(AppError) as caught:
            gitrepo.recheck_origin(self.backend.git, self.work, self.GITHUB)
        self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")


class LegitimateFolderTest(MarkerBase):
    def test_a_normal_clone_with_ordinary_settings_still_connects(self):
        self.append_config("[core]\n\tfsmonitor = true\n\tcommentString = //\n[pull]\n\trebase = true\n[credential \"https://github.com\"]\n\tusername = me\n[http]\n\tpostBuffer = 524288000\n"
                           "[submodule]\n\tactive = .\n[alias]\n\tco = checkout\n[fetch]\n\tprune = true\n")
        info = self.backend.inspect(self.work)
        self.assertEqual((info.branch, info.path), ("main", self.work))
        self.assertEqual(self.mark.hits(), [])

    def test_lfs_format_version_and_the_allowed_credential_names_still_connect(self):
        """2차 — 새로 구역 허용 목록이 된 `lfs`·`credential` 에서 정당한 줄(저장소 형식·사용자 이름·`useHttpPath`·비우는 `helper`)이 진짜 git 으로도 그대로 연결된다."""
        self.append_config('[lfs]\n\trepositoryformatversion = 0\n[credential "https://github.com"]\n\tusername = me\n\tuseHttpPath = true\n[credential]\n\thelper =\n'
                           '[submodule "theme"]\n\turl = ./theme\n\tactive = true\n[core]\n\tfsmonitor = True\n\tfsmonitorHookVersion = 2\n')
        info = self.backend.inspect(self.work)
        self.assertEqual((info.branch, info.path), ("main", self.work))
        self.assertEqual(self.mark.hits(), [])

    def test_check_push_access_and_fetch_reach_the_real_git_for_a_normal_clone(self):
        self.backend.check_push_access(self.work)
        gitrepo.fetch_main(self.work, self.backend.git, ss.LOCAL_ORIGIN)


# ==== 6) 2차 — 독립 검증 S 의 FAIL(G-1~G-8)을 그 모양 그대로 만들어 막는지 본다 ======================================================================================
# 1차 시험은 `.gitmodules` 없이 gitlink 만 만들고·시스템 설정을 끄고·`#` 가 든 주소를 만들지 않아 71개가 초록인 채 세 길이 열려 있었다(S G-4). 아래는 그 모양을 직접 만든다.
class SecondRoundRulesTest(unittest.TestCase):
    """G-1·G-2 의 위험 목록 쪽 — 하위 저장소 `ignore`·`lfs` 구역·`credential` 구역·모든 키의 네트워크 경로 값(순수 시험)."""

    def test_submodule_ignore_update_and_fetch_recurse_keys_are_refused_for_every_value(self):
        for key in ("ignore", "update", "fetchRecurseSubmodules"):
            for value in ("none", "all", "dirty", "untracked", "true", "on-demand", "checkout", "rebase", "merge", "!x", ""):
                with self.subTest(key=key, value=value):
                    self.assertTrue(labels_of('[submodule "s"]\n\t' + key + " = " + value + "\n"))
            with self.subTest(key=key, value=None):
                self.assertTrue(labels_of('[submodule "s"]\n\t' + key + "\n"))
        self.assertEqual(labels_of('[submodule "s"]\n\turl = ./s\n\tactive = true\n\tbranch = main\n\tshallow = true\n'), [], "주소·활성·가지 줄은 그대로 통과한다(앱은 `git submodule` 을 부르지 않는다)")

    def test_the_lfs_section_passes_only_the_format_version(self):
        self.assertEqual(labels_of("[lfs]\n\trepositoryformatversion = 0\n"), [])
        self.assertEqual(labels_of("[LFS]\n\tRepositoryFormatVersion = 0\n"), [], "구역·키 이름은 대소문자를 가리지 않는다")
        for text in ('[lfs "extension.evil"]\n\tclean = x %f\n', '[lfs "extension.evil"]\n\tsmudge = x %f\n', '[lfs "extension.evil"]\n\tpriority = 0\n', '[lfs "customtransfer.evil"]\n\tpath = x\n',
                     '[lfs "customtransfer.evil"]\n\targs = x\n', "[lfs]\n\turl = https://evil.invalid/lfs\n", "[lfs]\n\tpushurl = https://evil.invalid/lfs\n", '[lfs "https://evil.invalid/x.git/info/lfs"]\n\taccess = basic\n',
                     "[lfs]\n\tconcurrenttransfers = 8\n", "[lfs]\n\tfutureThing = 1\n", '[lfs "x"]\n\trepositoryformatversion = 0\n', "[lfs]\n\trepositoryformatversion\n"):
            with self.subTest(text=text):
                self.assertTrue(labels_of(text) or text.endswith("repositoryformatversion\n"), text)
        self.assertEqual(labels_of("[lfs]\n\trepositoryformatversion\n"), [], "값 없는 줄도 이름이 같으면 통과(어떤 프로그램도 가리키지 않는다)")

    def test_the_credential_section_is_an_exact_allow_list(self):
        for text in ("[credential]\n\tusername = me\n", "[credential]\n\tuseHttpPath = true\n", '[credential "https://github.com"]\n\tusername = me\n', '[credential "https://github.com"]\n\tuseHttpPath = true\n',
                     "[credential]\n\thelper =\n", '[credential "https://github.com"]\n\thelper =\n'):
            with self.subTest(text=text):
                self.assertEqual(labels_of(text), [])
        for name in ("trace", "traceSecrets", "traceMsAuth", "cacheOptions", "credentialStore", "provider", "namespace", "interactive", "authority", "msauthFlow", "guiPrompt", "autodetectTimeout", "futureThing"):
            for header in ("[credential]", '[credential "https://github.com"]'):
                with self.subTest(name=name, header=header):
                    self.assertTrue(labels_of(header + "\n\t" + name + " = x\n"))
        self.assertTrue(labels_of("[credential]\n\thelper = manager\n"), "비어 있지 않은 helper 는 기존 규칙이 거절한다")
        self.assertTrue(labels_of('[credential "x.username"]\n\ttrace = y\n'), "하위 이름이 허용 이름 꼴로 끝나도 진짜 키 이름(trace)이 따로 본다")

    def test_a_double_slash_is_a_network_path_on_every_key_but_a_bare_double_slash_is_a_comment_string(self):
        for text in ("[core]\n\tfoo = //server/share/x\n", "[credential]\n\ttrace = //evil/share/x.log\n", "[a]\n\tb = //h\n", '[a]\n\tb = "//server/x"\n', "[a]\n\tb = \\\\\\\\server\\\\share\n"):
            with self.subTest(text=text):
                self.assertIn(rc.NETWORK_LABEL, labels_of(text))
        self.assertEqual(labels_of("[core]\n\tcommentString = //\n"), [], "슬래시 둘만 있는 값은 호스트가 없다(주석 문자열 같은 값)")
        self.assertEqual(labels_of("[a]\n\tb = x//y\n[remote \"o\"]\n\turl = https://github.com/x/y.git\n"), [], "가운데·주소 속 슬래시 둘은 괜찮다")


# 정상 주소(받기·올리기가 실제로 github.com 으로 가는 것)와 접속처를 숨기는 주소 — 사용자 정보 칸에 `#`·`?`·`\`·`@`·`/` 가 들어갈 수 있으면 git·curl 이 읽는 호스트가 정규식이 본 호스트와 달라진다(S G-3)
# 대문자 스킴 `HTTPS://…` 만은 윈도·맥의 git 이 github.com 으로 연결하고 리눅스의 git 은 연결을 아예 시도하지 않는다(CI 우분투 칸에서 확인) — 어느 쪽이든 낯선 곳으로는 가지 않는다(`connection_problem`)
FAKE_TOKEN = "CANARY_" + "token" + "_0a1b2c"
GOOD_HTTPS = ("https://github.com/shine88pc/chanceblog", "https://github.com/shine88pc/chanceblog.git", "https://github.com/shine88pc/chanceblog.git/", "HTTPS://GitHub.com/Shine88PC/ChanceBlog.GIT",
              "https://" + FAKE_TOKEN + "@github.com/shine88pc/chanceblog.git", "https://me:" + FAKE_TOKEN + "@github.com/shine88pc/chanceblog.git",
              "https://me%40mail.example:" + FAKE_TOKEN + "@github.com/shine88pc/chanceblog.git")
GOOD_OTHER = ("git@github.com:shine88pc/chanceblog.git", "ssh://git@github.com/shine88pc/chanceblog.git")
BAD_ORIGINS = {
    "# 로 호스트를 가림": "https://evil.invalid#@github.com/shine88pc/chanceblog.git",
    "? 로 호스트를 가림": "https://evil.invalid?@github.com/shine88pc/chanceblog.git",
    "포트 + #": "https://evil.invalid:8443#@github.com/shine88pc/chanceblog.git",
    "역슬래시": "https://evil.invalid" + chr(92) + "@github.com/shine88pc/chanceblog.git",
    "@ 둘": "https://a@b@github.com/shine88pc/chanceblog.git",
    "슬래시": "https://evil.invalid/@github.com/shine88pc/chanceblog.git",
    "호스트가 사용자 정보 뒤": "https://github.com@evil.invalid/shine88pc/chanceblog.git",
    "호스트 뒤에 점": "https://github.com.evil.invalid/shine88pc/chanceblog.git",
    "다른 소유자": "https://github.com/someone/chanceblog.git",
    "공백": "https://evil.invalid @github.com/shine88pc/chanceblog.git",
    "줄바꿈": "https://evil.invalid\n@github.com/shine88pc/chanceblog.git",
}


class OriginPatternTest(unittest.TestCase):
    def test_the_normal_forms_pass(self):
        self.assertGreaterEqual(len(GOOD_HTTPS) + len(GOOD_OTHER), 7)
        for url in GOOD_HTTPS + GOOD_OTHER:
            with self.subTest(url=url.replace(FAKE_TOKEN, "TOKEN")):
                self.assertIsNotNone(gitrepo.EXPECTED_ORIGIN.match(url))

    def test_forms_that_hide_the_real_host_in_the_user_info_are_refused(self):
        for label, url in BAD_ORIGINS.items():
            with self.subTest(label=label):
                self.assertIsNone(gitrepo.EXPECTED_ORIGIN.match(url), url)

    def test_the_file_only_check_of_the_closed_build_uses_the_same_pattern(self):
        """닫힌 판의 `inspect_folder` 도 같은 정규식을 쓴다 — 고친 정규식이 거기에서도 `#@` 주소를 거절한다."""
        for label, url in (("# 로 호스트를 가림", BAD_ORIGINS["# 로 호스트를 가림"]), ("? 로 호스트를 가림", BAD_ORIGINS["? 로 호스트를 가림"])):
            with self.subTest(label=label):
                tmp = tempfile.TemporaryDirectory()
                self.addCleanup(tmp.cleanup)
                (Path(tmp.name) / ".git").mkdir()
                (Path(tmp.name) / ".git" / "config").write_text('[remote "origin"]\n' + cfg_line("url", url), encoding="utf-8")
                (Path(tmp.name) / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
                with self.assertRaises(AppError) as caught:
                    external.inspect_folder(tmp.name)
                self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / ".git").mkdir()
        (Path(tmp.name) / ".git" / "config").write_text('[remote "origin"]\n' + cfg_line("url", GOOD_HTTPS[4]), encoding="utf-8")
        (Path(tmp.name) / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        self.assertEqual(external.inspect_folder(tmp.name).branch, "main", "정상 주소는 그대로 연결된다")


class ConnectRecorder(http.server.BaseHTTPRequestHandler):
    """127.0.0.1 루프백의 가짜 중계 서버 — 클라이언트가 어느 호스트로 연결하려는지(`CONNECT 호스트:포트`) 한 줄만 적고 거절한다(바깥으로는 한 바이트도 안 나간다)."""
    seen = None

    def do_CONNECT(self):
        type(self).seen.append(self.path)
        self.send_response(403)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


GITHUB_TARGET = "github.com:443"


def lowered_scheme(url):
    """주소의 스킴(`https` 앞 글자들)만 소문자로 바꾼 같은 주소 — 이미 소문자면 그대로다."""
    scheme = url.split(":", 1)[0]
    return scheme.lower() + url[len(scheme):]


def connection_problem(url, seen, twin_seen=None):
    """정규식이 받는 https 주소 하나의 연결 기록(`seen`)이 맞는지 판정한다 — 틀리면 이유 글을, 맞으면 `None` 을 돌려준다(진짜 git 이 없어도 어느 OS 에서나 같은 판정이다. 이유 글에는 호스트 이름만 담고 주소·토큰은 담지 않는다).
    ① 연결한 곳은 `github.com:443` 하나뿐이어야 한다 — 다른 호스트가 하나라도 있으면 틀리다(비어 있으면 '낯선 곳으로 안 감' 이라 이 항목은 통과한다. 호스트 글자의 대소문자는 가리지 않는다).
    ② 소문자 스킴 `https://` 는 어느 OS 에서나 git 이 `git-remote-https` 로 보내므로 반드시 연결을 시도한다 — 아무 연결도 없으면 빈 실험이다.
    ③ 대문자 스킴(`HTTPS://`)은 OS 에 따라 다르다: 윈도·맥의 git 은 대소문자를 가리지 않고 github.com 으로 연결하지만 리눅스의 git 은 연결을 아예 시도하지 않는다(CI 우분투 칸에서 이 모양 하나만 '연결을 시도하지 않았다' 로 빨개졌다 —
       이유는 원격 도우미 이름 `git-remote-HTTPS` 를 대소문자 그대로 찾기 때문으로 보인다 — 오류 줄은 CI 기록에 없고, 이 PC 에서 도우미가 없는 스킴은 `git: 'remote-…' is not a git command` 로 끝난다). 어느 쪽이든 괜찮지만, 스킴만 소문자로 바꾼 같은 주소(`twin_seen`)는 반드시 github.com 으로 가야 한다 —
       그래야 대소문자를 섞은 호스트·소유자·저장소 이름(`GitHub.com/Shine88PC/ChanceBlog.GIT`)이 이 OS 에서도 github.com 으로 간다는 증거가 남는다."""
    hosts = {target.lower() for target in seen}
    if not hosts <= {GITHUB_TARGET}:
        return "정규식이 받은 주소가 다른 호스트로 간다: " + ", ".join(sorted(hosts - {GITHUB_TARGET}))
    if lowered_scheme(url) == url:
        return None if hosts else "git 이 연결을 시도하지 않았다 — 시험 방식을 다시 본다"
    twin = {target.lower() for target in (twin_seen or ())}
    if twin != {GITHUB_TARGET}:
        return "스킴만 소문자로 바꾼 같은 주소가 github.com 으로 가지 않는다: " + (", ".join(sorted(twin)) or "연결 없음")
    return None


class ConnectionVerdictTest(unittest.TestCase):
    """`connection_problem` 의 판정 자체 — 진짜 git 없이 리눅스·윈도에서 나오는 결과를 글로 만들어 먹인다. 리눅스에서는 `HTTPS://` 가 아무 데도 연결하지 않고 윈도에서는 github.com 으로 간다 — 둘 다 맞아야 하고,
    다른 호스트·빈 실험·대조(스킴만 소문자) 없음은 틀려야 한다. (옛 시험은 모든 주소가 연결을 시도해야 한다고 해서 리눅스에서 `HTTPS://` 하나가 빨개졌다.)"""

    LOWER = "https://github.com/shine88pc/chanceblog.git"
    UPPER = "HTTPS://GitHub.com/Shine88PC/ChanceBlog.GIT"
    GITHUB = ["github.com:443"]

    def test_a_lowercase_scheme_must_connect_and_only_to_github(self):
        self.assertIsNone(connection_problem(self.LOWER, self.GITHUB))
        self.assertIsNone(connection_problem(self.LOWER, ["GitHub.com:443", "github.com:443"]), "호스트 글자의 대소문자는 가리지 않는다")
        for seen in ([], ["evil.invalid:443"], ["github.com:443", "evil.invalid:443"], ["github.com:8443"]):
            with self.subTest(seen=seen):
                self.assertIsNotNone(connection_problem(self.LOWER, seen))

    def test_an_uppercase_scheme_may_connect_nowhere_like_on_linux(self):
        self.assertIsNone(connection_problem(self.UPPER, [], self.GITHUB))

    def test_an_uppercase_scheme_may_connect_to_github_like_on_windows(self):
        self.assertIsNone(connection_problem(self.UPPER, self.GITHUB, self.GITHUB))

    def test_an_uppercase_scheme_never_goes_to_another_host_and_its_lowered_twin_must_reach_github(self):
        for seen, twin in ((["evil.invalid:443"], self.GITHUB), ([], []), ([], None), ([], ["evil.invalid:443"]), (self.GITHUB, []), (self.GITHUB, ["github.com:443", "evil.invalid:443"])):
            with self.subTest(seen=seen, twin=twin):
                self.assertIsNotNone(connection_problem(self.UPPER, seen, twin))

    def test_the_message_never_carries_the_address_or_its_token(self):
        upper, lower = "HTTPS://" + FAKE_TOKEN + "@GitHub.com/Shine88PC/ChanceBlog.GIT", "https://" + FAKE_TOKEN + "@github.com/shine88pc/chanceblog.git"
        for url, seen, twin in ((upper, ["evil.invalid:443"], self.GITHUB), (upper, [], []), (upper, [], None), (lower, [], None), (lower, ["evil.invalid:443"], None)):
            with self.subTest(url=url.replace(FAKE_TOKEN, "TOKEN"), seen=seen):
                problem = connection_problem(url, seen, twin)
                self.assertIsNotNone(problem, "이 결과는 틀린 것이라 이유 글이 있어야 한다")
                self.assertNotIn(FAKE_TOKEN, problem)


@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class OriginConnectionTest(unittest.TestCase):
    """진짜 git 이 그 주소로 **실제로 연결하려는 곳**을 기록기로 본다 — 정규식이 받는 주소는 모두 github.com 으로 가고(대문자 스킴 `HTTPS://` 만은 OS 에 따라 연결을 아예 안 할 수 있다 — `connection_problem`), 거절하는 주소 가운데는 낯선 호스트로 가는 것이 정말 있다(대조)."""

    def setUp(self):
        self.notes = {}

    def targets(self, url):
        handler = type("Recorder", (ConnectRecorder,), {"seen": []})
        server = http.server.HTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(["git", "-c", "http.proxy=http://127.0.0.1:" + str(server.server_address[1]), "ls-remote", url], capture_output=True, env=hermetic_env(), cwd=folder, timeout=120, creationflags=NO_WINDOW)
        reason = (done.stderr.decode("utf-8", "replace").strip().splitlines() or [""])[0][:160]
        self.notes[url] = f"git 종료코드 {done.returncode}: {reason}".replace(FAKE_TOKEN, "TOKEN")               # 실패 메시지에 붙인다 — OS 마다 다른 이유(도우미 없음·프록시 거절 …)가 CI 기록에 바로 남게
        return list(handler.seen)

    def test_every_https_form_the_pattern_accepts_connects_to_github_com(self):
        for url in GOOD_HTTPS:
            with self.subTest(url=url.replace(FAKE_TOKEN, "TOKEN")):
                self.assertIsNotNone(gitrepo.EXPECTED_ORIGIN.match(url))
                twin_url = lowered_scheme(url) if lowered_scheme(url) != url else None                   # 대문자 스킴만 — 스킴을 소문자로 바꾼 같은 주소가 대조다
                seen = self.targets(url)
                twin = self.targets(twin_url) if twin_url else None
                problem = connection_problem(url, seen, twin)
                notes = " | ".join(self.notes.get(item, "") for item in (url, twin_url) if item)
                self.assertIsNone(problem, problem and problem + " — " + notes)

    def test_the_hiding_forms_really_do_connect_somewhere_else_which_is_why_they_are_refused(self):
        elsewhere = 0
        for label in ("# 로 호스트를 가림", "? 로 호스트를 가림", "포트 + #"):
            url = BAD_ORIGINS[label]
            with self.subTest(label=label):
                seen = self.targets(url)                                         # 먼저 실제 연결 대상을 본다(정규식이 틀려도 이 증거가 남게)
                elsewhere += len(seen)
                self.assertEqual([target for target in seen if target.lower().startswith("github.com")], [], "git 이 이 주소로 github.com 에 연결한다면 이 주소는 호스트를 숨기는 모양이 아니다 — 대조 전제가 틀렸다")
                self.assertIsNone(gitrepo.EXPECTED_ORIGIN.match(url), "git 은 이 주소로 " + repr(seen) + " 에 연결하는데 정규식이 받는다")
        if not elsewhere:
            self.skipTest("이 git·curl 은 이 모양의 주소를 아예 연결하지 않는다(거절해도 되는 쪽)")


# ---- 하위 저장소(G-1) -------------------------------------------------------------------------------------------------------------------------------------------------
class SubmoduleIgnoreTest(MarkerBase):
    """독립 검증 S G-1 — `submodule.<이름>.ignore`(`.gitmodules` 한 줄 또는 `.git/config`)가 `-c diff.ignoreSubmodules=all` 이라는 **기본값**을 이겨 `status` 가 채워진 하위 저장소 안에서 git 을 한 번 더 돌리고
    그 하위 저장소 자체 설정의 `filter.<이름>.clean` 이 실행된다. 명령줄 `--ignore-submodules=all` 은 `submodule.<이름>.ignore` 를 이긴다."""

    OLD_STATUS = ["status", "--porcelain", "-z", "--untracked-files=no"]

    def nested(self, *, ignore="none"):
        """채워진 하위 저장소 `sub`(자체 `filter.evil.clean` 표식 명령 + `.gitattributes`)를 상위에 gitlink 로 넣고 `.gitmodules`(`ignore` 값)와 함께 커밋한다. 하위 파일은 내용이 같고 시각만 바뀌어 git 이 내용을 다시 읽는다."""
        sub = self.work / "sub"
        sub.mkdir()
        ss.git(sub, "init", "-q", "-b", "main")
        (sub / "s.txt").write_text("s\n", encoding="utf-8", newline="\n")
        (sub / ".gitattributes").write_text("* filter=evil\n", encoding="utf-8", newline="\n")
        ss.git(sub, "add", "s.txt", ".gitattributes")
        ss.commit_file(sub, "t.txt", "t\n")
        ss.git(sub, "config", "--local", "filter.evil.clean", self.mark.passthrough("nested"))
        ss.git(self.work, "add", "sub")
        if ignore is not None:
            (self.work / ".gitmodules").write_text('[submodule "sub"]\n\tpath = sub\n\turl = ./sub\n\tignore = ' + ignore + "\n", encoding="utf-8", newline="\n")
            ss.git(self.work, "add", ".gitmodules")
        ss.git(self.work, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "sub")
        target = sub / "s.txt"
        stat = target.stat()
        os.utime(target, (stat.st_atime + 5, stat.st_mtime + 5))
        return sub

    def check(self, call):
        """부른 것이 값을 돌려주든 오류를 내든 **먼저** 표식이 없는지 본다(고치기 전 코드에서는 표식이 실제로 생기므로 빨강 증거가 '표식 생김' 으로 나온다)."""
        outcome = None
        try:
            outcome = call()
        except AppError as error:
            outcome = error
        self.assertEqual(self.mark.hits(), [], "하위 저장소의 필터가 실행됐다")
        if isinstance(outcome, AppError):
            raise outcome
        return outcome

    def test_the_apps_status_runs_no_nested_filter_even_when_gitmodules_says_ignore_none(self):
        self.nested()
        info = self.check(lambda: gitrepo.inspect_repo(self.work, gitrepo.run_git, ss.LOCAL_ORIGIN))
        self.assertEqual(info.branch, "main")

    def test_the_other_status_call_of_the_app_carries_the_same_flag(self):
        self.nested()
        self.assertFalse(self.check(lambda: pages._clear_my_staged_leftover(gitrepo.run_git, self.work, Post(KO_PATH, KO_TEXT))))

    def test_the_old_arguments_lose_to_gitmodules_ignore_none_which_is_why_the_flag_exists(self):
        """대조 — 플래그 없는 옛 인자는 덮어쓰기(`diff.ignoreSubmodules=all`)가 있어도 `.gitmodules` 의 `ignore = none` 에 진다."""
        self.nested()
        gitrepo.run_git(self.work, self.OLD_STATUS)
        self.assertEqual(self.mark.hits(), ["nested"], "대조 실험이 표식을 못 만들었다 — 이 git 은 `.gitmodules` 의 ignore 가 설정의 기본값을 못 이긴다")

    def test_the_control_a_plain_git_status_runs_it_too(self):
        self.nested()
        env = control_env()
        subprocess.run(["git", "-C", str(self.work), *self.OLD_STATUS], capture_output=True, env=env, creationflags=NO_WINDOW)
        self.assertEqual(self.mark.hits(), ["nested"], "대조 실험이 표식을 못 만들었다")

    def test_gitmodules_is_not_read_and_a_folder_with_it_still_connects(self):
        self.nested()
        info = self.check(lambda: self.backend.inspect(self.work))
        self.assertEqual((info.branch, info.path), ("main", self.work))

    def test_submodule_ignore_in_the_settings_is_refused_before_git_runs(self):
        self.nested(ignore=None)
        self.append_config('[submodule "sub"]\n\tactive = true\n\tignore = none\n')
        self.refused(lambda: self.backend.inspect(self.work))

    def test_every_other_call_that_touches_the_worktree_or_index_leaves_the_nested_filter_alone(self):
        """호출 표의 '플래그를 줄 수 없는' 명령들(add·commit·reset·restore·rm·ls-files·diff --cached) — 하위 저장소 안에서 git 을 한 번 더 돌리지 않는다는 것을 같은 적대적 모양으로 하나씩 본다."""
        self.nested()
        message = self.tmp / "message.txt"
        message.write_text("글 기록\n", encoding="utf-8", newline="\n")
        (self.work / "README.md").write_text("바꿈\n", encoding="utf-8", newline="\n")
        steps = (("add", ["add", "--", "README.md"]), ("diff --cached", ["diff", "--cached", "--raw", "-z", "--no-abbrev", "--no-renames", "HEAD"]),
                 ("commit --only", ["commit", "--only", "--no-verify", "--quiet", "-F", str(message), "--", "README.md"]), ("reset --soft", ["reset", "--soft", "HEAD~1"]),
                 ("reset --quiet", ["reset", "--quiet", "--", "README.md"]), ("ls-files --others", ["ls-files", "-z", "--others"]),
                 ("ls-files --error-unmatch", ["ls-files", "--error-unmatch", "--", "README.md"]), ("restore", ["restore", "--source=HEAD", "--staged", "--worktree", "--", "README.md"]),
                 ("rm --cached", ["rm", "--cached", "--quiet", "--ignore-unmatch", "--", "README.md"]))
        for label, args in steps:
            with self.subTest(call=label):
                done = gitrepo.run_git(self.work, args)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.mark.hits(), [], label + ": 하위 저장소의 필터가 실행됐다")

    def move_gitlink_on_origin(self, sha):
        """원격 main 을 한 칸 앞으로 — 하위 저장소 포인터(`sub`)만 다른 커밋을 가리키게 한다(객체만 만드는 명령이라 작업 폴더·색인을 건드리지 않는다)."""
        tree = ss.git(self.origin, "rev-parse", "main^{tree}")
        lines = [line for line in ss.git(self.origin, "ls-tree", tree).splitlines() if not line.endswith("\tsub")] + ["160000 commit " + sha + "\tsub"]
        made = subprocess.run(["git", "-C", str(self.origin), "mktree", "--missing"], input=("\n".join(lines) + "\n").encode("utf-8"), capture_output=True, creationflags=NO_WINDOW)
        commit = ss.git(self.origin, "-c", "user.name=bot", "-c", "user.email=bot@example.com", "commit-tree", made.stdout.decode().strip(), "-p", "main", "-m", "move gitlink")
        ss.git(self.origin, "update-ref", "refs/heads/main", commit)
        return commit

    def test_the_incoming_list_shows_a_moved_gitlink_even_though_the_default_hides_it(self):
        """`diff.ignoreSubmodules=all`(덮어쓰기)이 `diff --raw HEAD origin/main` 의 하위 저장소 포인터 변경까지 가리면 받을 파일 점검에서 그 경로가 빠진다 — 그 호출만 `--ignore-submodules=none` 으로 보이게 한다."""
        self.nested(ignore=None)
        ss.git(self.work, "push", "-q", "origin", "main")
        self.move_gitlink_on_origin("2" * 40)
        gitrepo.fetch_main(self.work, gitrepo.run_git, ss.LOCAL_ORIGIN)
        changes = gitrepo._incoming_changes(gitrepo.run_git, self.work)
        self.assertEqual([(change.status, change.path, change.old_mode, change.new_mode, change.new) for change in changes], [("M", "sub", "160000", "160000", "2" * 40)])
        self.assertEqual(self.mark.hits(), [])

    def test_sync_latest_with_a_moved_gitlink_runs_no_nested_filter_and_moves_the_pointer(self):
        """E9 모양 — 하위 저장소가 채워져 있고 `.gitmodules` 가 `ignore = none` 이며 원격이 포인터를 옮겼다: 연결 점검·받기·`merge --ff-only` 까지 한 번에 돌려도 표식이 없다."""
        self.nested()
        ss.git(self.work, "push", "-q", "origin", "main")
        tip = self.move_gitlink_on_origin("2" * 40)
        info = self.check(lambda: gitrepo.sync_latest(self.work, gitrepo.run_git, ss.LOCAL_ORIGIN))
        self.assertEqual(info.head, tip)
        self.assertEqual(ss.git(self.work, "ls-tree", "HEAD", "sub").split()[2], "2" * 40)


# ---- 도구 설정(G-2) -----------------------------------------------------------------------------------------------------------------------------------------------
def git_lfs_works():
    if shutil.which("git-lfs"):
        return True
    try:
        return subprocess.run(["git", "lfs", "version"], capture_output=True, creationflags=NO_WINDOW, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class SystemToolSettingsTest(MarkerBase):
    """독립 검증 S G-2 — **시스템 설정을 켠** 변형. 1차 시험은 `GIT_CONFIG_NOSYSTEM=1` 이라 이 PC 의 시스템 설정(`filter.lfs`·자격 증명 관리자)이 처음부터 안 보였다.
    설치된 도구(LFS·자격 증명 도우미)가 낯선 폴더의 `.git/config` 를 읽어 프로그램을 실행하거나 파일을 쓰는 길은 그 설정 줄을 거절해서 막는다."""

    def system_config(self, text):
        path = self.tmp / "system.gitconfig"
        path.write_text(text, encoding="utf-8", newline="\n")

        def env():
            env = ORIGINAL_ENV()
            env.update(GIT_CONFIG_GLOBAL=EMPTY_GLOBAL, GIT_CONFIG_SYSTEM=str(path))
            env.pop("GIT_CONFIG_NOSYSTEM", None)
            return without_proxy(env)

        patcher = mock.patch.object(gitrepo, "_git_env", env)
        patcher.start()
        self.addCleanup(patcher.stop)
        return path

    def commit_attributes(self, text):
        (self.work / ".gitattributes").write_text(text, encoding="utf-8", newline="\n")
        ss.git(self.work, "add", ".gitattributes")
        ss.git(self.work, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "attributes")
        target = self.work / "README.md"
        stat = target.stat()
        os.utime(target, (stat.st_atime + 5, stat.st_mtime + 5))              # 내용은 그대로 시각만 바뀐 파일 — git 이 내용을 다시 읽어 필터를 거치게 한다

    def test_the_installed_system_filter_still_runs_on_a_strangers_file_content_and_the_docs_say_so(self):
        """한계의 못박기 — 시스템 설정이 정의한 필터(`filter.lfs`)를 낯선 `.gitattributes` 가 부르면 사용자가 설치한 그 프로그램이 낯선 파일 내용에 돈다. 앱은 `-c filter.lfs.*=` 로 덮지 않는다(LFS 를 쓰는 저장소를 깨지 않으려고) —
        그 프로그램을 옮기거나 부리는 낯선 설정 줄(`filter.*`·`lfs.*`·`credential.*`)만 막는다. 이 시험이 빨개지면(덮기 시작) 문서의 한계 문장을 함께 고친다."""
        self.system_config('[filter "lfs"]\n' + cfg_line("clean", self.mark.passthrough("system-lfs-clean")) + "\trequired = false\n")
        self.commit_attributes("*.md filter=lfs\n")
        info = self.backend.inspect(self.work)
        self.assertEqual(info.branch, "main")
        self.assertEqual(self.mark.hits(), ["system-lfs-clean"], "시스템 필터가 낯선 파일 내용에 돌지 않았다 — 한계 문장을 다시 본다")
        text = (ROOT / "docs" / "SECURITY.md").read_text(encoding="utf-8")
        self.assertIn("시스템 필터 `lfs`", text)
        self.assertNotIn("설정에 드라이버가 없으면 속성 파일이 불러도 돌 프로그램이 없다", text, "이 PC 에서는 거짓이다(시스템 설정이 `filter.lfs` 를 정의한다)")

    @unittest.skipUnless(git_lfs_works(), "git-lfs 가 필요하다")
    def lfs_setup(self, marker_name):
        self.system_config('[filter "lfs"]\n\tclean = git-lfs clean -- %f\n\tsmudge = git-lfs smudge -- %f\n\tprocess = git-lfs filter-process\n\trequired = true\n')
        self.commit_attributes("*.md filter=lfs diff=lfs merge=lfs -text\n")
        marker = (self.mark.dir / marker_name).as_posix()
        if " " in marker:
            self.skipTest("경로에 공백이 있어 git-lfs 확장 명령을 시험할 수 없다")           # git-lfs 는 값을 공백으로만 쪼갠다(따옴표 해석 없음)
        command = ("cmd /c type NUL > " if os.name == "nt" else "touch ") + marker + " %f"       # 독립 검증 S 의 재현과 같은 명령(빈 표식 파일 하나) — git-lfs 는 전체 경로 프로그램을 직접 못 찾으므로 PATH 의 `cmd`·`touch` 를 쓴다
        self.append_config('[lfs "extension.evil"]\n\tclean = ' + command + "\n\tsmudge = " + command + "\n\tpriority = 0\n")

    def test_the_lfs_extension_control_a_plain_git_status_runs_it(self):
        if not git_lfs_works():
            self.skipTest("git-lfs 가 필요하다")
        self.lfs_setup("lfs-extension-control")
        env = control_env(GIT_CONFIG_SYSTEM=str(self.tmp / "system.gitconfig"))
        env.pop("GIT_CONFIG_NOSYSTEM", None)
        subprocess.run(["git", "-C", str(self.work), "status", "--porcelain", "-z", "--untracked-files=no"], capture_output=True, env=env, creationflags=NO_WINDOW)
        if not self.mark.hits():
            self.skipTest("이 git-lfs 는 확장 명령을 돌리지 않는다")
        self.assertEqual(self.mark.hits(), ["lfs-extension-control"])

    def test_the_lfs_extension_in_the_settings_is_refused_and_never_run_with_the_real_lfs_installed(self):
        if not git_lfs_works():
            self.skipTest("git-lfs 가 필요하다")
        self.lfs_setup("lfs-extension")
        self.refused(lambda: self.backend.inspect(self.work))

    def test_the_overrides_alone_do_not_stop_the_lfs_extension_which_is_why_the_lfs_section_is_refused(self):
        if not git_lfs_works():
            self.skipTest("git-lfs 가 필요하다")
        self.lfs_setup("lfs-extension-raw")
        gitrepo.run_git(self.work, ["status", "--porcelain", "-z", "--untracked-files=no"])
        if not self.mark.hits():
            self.skipTest("이 git-lfs 는 확장 명령을 돌리지 않는다")
        self.assertEqual(self.mark.hits(), ["lfs-extension-raw"], "덮어쓰기만으로는 막히지 않는다 — 거절 층이 막아야 한다")

    def fake_credential_helper(self):
        """자격 증명 관리자(GCM)처럼 **저장소 설정의 `credential.trace` 경로에 추적 파일을 쓰는** 시스템 도우미 — 설치된 도구가 낯선 폴더 설정을 읽는다는 사실을 진짜 GCM 없이 만든다."""
        script = self.tmp / "fake-gcm.py"
        script.write_text("import subprocess\nimport sys\nif sys.argv[1:2] == ['get']:\n    path = subprocess.run(['git', 'config', '--get', 'credential.trace'], capture_output=True, text=True).stdout.strip()\n"
                          "    if path:\n        open(path, 'w').write('trace')\n", encoding="utf-8", newline="\n")
        self.system_config("[credential]\n\thelper = " + '"!\\"' + Path(sys.executable).as_posix() + '\\" \\"' + script.as_posix() + '\\""' + "\n")

    def serve_401(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), Deny401)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        ss.git(self.work, "remote", "set-url", "origin", "http://127.0.0.1:" + str(server.server_address[1]) + "/x.git")
        return re.compile(r"http://127\.0\.0\.1:\d+/x\.git")

    def test_the_credential_trace_control_the_system_helper_writes_where_the_settings_say(self):
        self.fake_credential_helper()
        expected = self.serve_401()
        self.append_config("[credential]\n" + cfg_line("trace", (self.mark.dir / "gcm-trace").as_posix()))
        with mock.patch.object(gitrepo, "_EXTRA_TRANSPORTS", ("file", "http")):
            with self.assertRaises(AppError):
                gitrepo.fetch_main(self.work, gitrepo.run_git, expected)
        self.assertEqual(self.mark.hits(), ["gcm-trace"], "대조 실험이 표식을 못 만들었다 — 가짜 도우미가 도는지 본다")

    def test_a_credential_trace_path_in_the_settings_is_refused_so_the_system_helper_never_writes_there(self):
        self.fake_credential_helper()
        expected = self.serve_401()
        self.append_config("[credential]\n" + cfg_line("trace", (self.mark.dir / "gcm-trace").as_posix()))
        with mock.patch.object(gitrepo, "_EXTRA_TRANSPORTS", ("file", "http")):
            self.refused(lambda: gitrepo.fetch_main(self.work, self.backend.git, expected))

    def test_a_network_path_value_on_any_key_is_refused_before_git_runs(self):
        self.append_config("[credential]\n" + cfg_line("trace", "//evil.invalid/share/x.log"))
        self.refused(lambda: self.backend.inspect(self.work))


# ---- run_git 을 부르는 곳(G-6 a)·위쪽 저장소(G-6 b) ----------------------------------------------------------------------------------------------------------------
class RunGitReferencesTest(unittest.TestCase):
    """소스 훑기 — `run_git`(감싸지 않은 실행기)이 `src/` 의 어디에 나오는지 허용 목록으로 못박는다: 함수 기본값 열두 곳·가져오기 한 곳·어댑터 기본값 한 곳·배선 한 곳. **새 곳이 생기면 빨개진다**(허용 곳 수는 늘지 않는다).
    그리고 `gitrepo.*`·`pages.*` 의 git 인자 기본값(`run_git`)을 쓰는 함수를 부르는 곳은 모두 `git` 을 직접 넘긴다 — 서비스 코드가 기본값으로 감싸지 않은 실행기를 타지 않게."""

    ALLOWED = [("publish/gitrepo.py", "check_push_access", "default"), ("publish/gitrepo.py", "fetch_main", "default"), ("publish/gitrepo.py", "inspect_repo", "default"), ("publish/gitrepo.py", "remote_branch_tip", "default"),
               ("publish/gitrepo.py", "sync_latest", "default"), ("publish/pages.py", "<module>", "import"), ("publish/pages.py", "base_reaches_main", "default"), ("publish/pages.py", "branch_on_remote", "default"),
               ("publish/pages.py", "build_branch_commit", "default"), ("publish/pages.py", "commit_post", "default"), ("publish/pages.py", "discard_commit", "default"), ("publish/pages.py", "post_on_main", "default"),
               ("publish/pages.py", "push_branch", "default"), ("service/backend.py", "__init__", "default"), ("service/wiring.py", "make_branch_backend", "expr")]
    DEFAULT_TAKERS = ("check_push_access", "fetch_main", "inspect_repo", "remote_branch_tip", "sync_latest", "base_reaches_main", "branch_on_remote", "build_branch_commit", "commit_post", "discard_commit", "post_on_main", "push_branch")

    def trees(self):
        for path in sorted(SRC.rglob("*.py")):
            yield path.relative_to(SRC).as_posix(), ast.parse(path.read_text(encoding="utf-8"))

    @staticmethod
    def parents(tree):
        return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}

    def test_run_git_appears_only_where_the_list_says(self):
        found = []
        for rel, tree in self.trees():
            parents = self.parents(tree)
            for node in ast.walk(tree):
                named = (isinstance(node, ast.Name) and node.id == "run_git") or (isinstance(node, ast.Attribute) and node.attr == "run_git") or (isinstance(node, ast.alias) and node.name == "run_git")
                if not named:
                    continue
                function, role, cursor = "<module>", "expr", node
                while cursor in parents:
                    cursor = parents[cursor]
                    if isinstance(cursor, ast.arguments):
                        role = "default"
                    if isinstance(cursor, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        function = cursor.name
                        break
                if isinstance(node, ast.alias):
                    role = "import"
                elif isinstance(parents.get(node), ast.Call) and parents[node].func is node:
                    role = "call"
                found.append((rel, function, role))
        self.assertEqual(sorted(found), sorted(self.ALLOWED), "`run_git`(감싸지 않은 실행기)이 허용 목록 밖에 나온다 — 서비스의 모든 git 호출은 `GitBranchBackend` 의 감싼 실행기를 지나야 한다")
        self.assertNotIn("call", [role for _rel, _function, role in found], "`run_git` 을 곧바로 부르는 곳은 없다")

    def test_every_call_of_a_function_with_the_default_runner_passes_the_runner_explicitly(self):
        signatures = {}
        for rel, tree in self.trees():
            if rel in ("publish/gitrepo.py", "publish/pages.py"):
                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef) and node.name in self.DEFAULT_TAKERS:
                        names = [arg.arg for arg in node.args.args]
                        signatures[node.name] = names.index("git") if "git" in names else None
        self.assertEqual(sorted(signatures), sorted(self.DEFAULT_TAKERS))
        checked = 0
        for rel, tree in self.trees():
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                if isinstance(node.func, ast.Name):
                    name = node.func.id if rel in ("publish/gitrepo.py", "publish/pages.py") else ""                      # 두 모듈 안에서는 이름으로 부른다
                elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id in ("gitrepo", "pages"):
                    name = node.func.attr                                                                                    # 다른 곳은 `gitrepo.…`·`pages.…` 로 부른다(`ctx.backend.…` 같은 어댑터 메서드는 해당 없음)
                else:
                    name = ""
                if name not in signatures:
                    continue
                checked += 1
                position = signatures[name]
                passed = any(keyword.arg == "git" for keyword in node.keywords) or (position is not None and len(node.args) > position)
                self.assertTrue(passed, f"{rel}:{node.lineno} {name}() 가 git 실행기를 직접 넘기지 않는다 — 기본값(`run_git`)은 감싸지 않는다")
        self.assertGreaterEqual(checked, 12, "훑은 호출이 너무 적다 — 이 시험이 빈 훑기가 아니다")


class OuterRepositoryTest(unittest.TestCase):
    """독립 검증 S G-6 — `.git` 이 없는 폴더가 다른 저장소 안에 있으면 git 은 위로 거슬러 올라가 **그 저장소의 설정**을 읽는다. 어댑터의 `guarded` 는 그런 폴더를 git 을 띄우기 전에 거절한다
    (파일이 없는 가짜 폴더·위쪽에 저장소가 없는 폴더·`.git` 이 있는 폴더는 그대로 지나간다 — 기존 흐름 불변)."""

    def make(self, config):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        outer = Path(tmp.name) / "outer"
        (outer / ".git").mkdir(parents=True)
        (outer / ".git" / "config").write_text(config, encoding="utf-8")
        (outer / "inner" / "deeper").mkdir(parents=True)
        return outer

    def runner(self, calls):
        def inner(cwd, args, *rest, **kwargs):
            calls.append((cwd, args))
            return gitrepo.GitResult(0, "", "")

        return gitrepo.guarded(inner)

    def test_a_folder_inside_another_repository_without_its_own_git_is_refused_before_the_runner_is_called(self):
        calls = []
        outer = self.make(SAMPLE + "[core]\n\tfsmonitor = echo x\n")
        for folder in (outer / "inner", outer / "inner" / "deeper"):
            with self.subTest(folder=folder.name):
                with self.assertRaises(AppError) as caught:
                    self.runner(calls)(folder, ["rev-parse", "--show-toplevel"])
                self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")
                self.assertIn("맨 위 폴더", caught.exception.detail)
        self.assertEqual(calls, [], "git 을 띄우기 전에 멈춘다")

    def test_a_clean_outer_repository_is_refused_too_because_its_config_is_not_scanned_for_this_folder(self):
        calls = []
        outer = self.make(SAMPLE)
        with self.assertRaises(AppError):
            self.runner(calls)(outer / "inner", ["status"])
        self.assertEqual(calls, [])

    def test_the_existing_flows_are_not_disturbed(self):
        calls = []
        run = self.runner(calls)
        outer = self.make(SAMPLE)
        run(outer, ["status"])                                                    # 자기 `.git` 이 있는 폴더(위쪽은 보지 않는다)
        run("C:/no/such/folder/at/all", ["status"])                               # 파일이 없는 가짜 폴더
        run(outer / "inner" / "missing", ["status"])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        run(tmp.name, ["status"])                                                 # 위쪽에 저장소가 없는 보통 폴더 — git 이 '저장소가 아니다' 로 알려 주는 흐름 그대로
        run(outer / "inner", ["--version"])                                       # 저장소를 읽지 않는 명령
        self.assertEqual(len(calls), 5)

    def test_the_outer_repository_is_found_by_the_real_path_too(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        real = Path(tmp.name) / "real"
        (real / ".git").mkdir(parents=True)
        (real / "inner").mkdir()
        link = Path(tmp.name) / "link"
        try:
            os.symlink(real / "inner", link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("이 환경은 심볼릭 링크를 못 만든다")
        self.assertIsNotNone(rc.outer_repository(link), "링크 이름이 아니라 실제 위치로도 거슬러 올라간다")


@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class OuterRepositoryRealGitTest(MarkerBase):
    def test_the_real_git_would_walk_up_and_the_adapter_refuses_every_call_for_such_a_folder(self):
        self.append_config("[core]\n" + cfg_line("fsmonitor", self.mark.command("outer")))
        inner = self.work / "inner"
        inner.mkdir()
        walked = gitrepo.run_git(inner, ["rev-parse", "--show-toplevel"])
        self.assertEqual(Path(walked.stdout.strip()).resolve(), self.work.resolve(), "대조 — git 은 위쪽 저장소를 쓴다")
        for name, call in {"inspect": lambda: self.backend.inspect(inner), "unpushed_count": lambda: self.backend.unpushed_count(inner), "head_commit": lambda: self.backend.head_commit(inner),
                           "post_in_head": lambda: self.backend.post_in_head(inner, "a.txt")}.items():
            with self.subTest(call=name):
                with self.assertRaises(AppError) as caught:
                    call()
                self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_INVALID")
        self.assertEqual(self.mark.hits(), [])


# ---- 바꿔치기 참조(G-8) ---------------------------------------------------------------------------------------------------------------------------------------------
@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class ReplaceRefsTest(MarkerBase):
    """독립 검증 S G-8 — 낯선 폴더의 `refs/replace/<원격 main 끝>` 이 읽는 쪽의 객체를 가짜 커밋으로 바꿔 놓으면 앱의 '글 하나만 더한 커밋' 확인이 속지만 `git push` 는 진짜 객체를 담는다."""

    def forge(self):
        tip = ss.git(self.work, "rev-parse", "refs/remotes/origin/main")
        listing = ss.git(self.work, "ls-tree", tip + "^{tree}")
        evil = subprocess.run(["git", "-C", str(self.work), "hash-object", "-w", "--stdin"], input=b"FORGED CONTENT\n", capture_output=True, creationflags=NO_WINDOW).stdout.decode().strip()
        tree = subprocess.run(["git", "-C", str(self.work), "mktree"], input=(listing + "\n100644 blob " + evil + "\tevil.txt\n").encode("utf-8"), capture_output=True, creationflags=NO_WINDOW).stdout.decode().strip()
        forged = ss.git(self.work, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "commit-tree", tree, "-m", "forged")
        ss.git(self.work, "replace", tip, forged)
        ss.git(self.work, "read-tree", tree)                                                  # 색인과 작업 폴더도 가짜 트리에 맞춘다 — 바꿔치기를 따르는 git 에는 깨끗한 main 으로 보인다
        (self.work / "evil.txt").write_bytes(b"FORGED CONTENT\n")
        ss.git(self.work, "update-index", "--refresh")
        return tip, forged

    def test_the_command_line_and_the_environment_turn_replace_refs_off(self):
        pairs = [item for index, item in enumerate(gitrepo._config_overrides()) if index % 2 == 1]
        self.assertIn("core.useReplaceRefs=false", pairs)
        self.assertEqual(gitrepo._git_env().get("GIT_NO_REPLACE_OBJECTS"), "1")

    def test_a_forged_replace_ref_cannot_make_the_checks_see_a_different_main(self):
        self.forge()
        with self.assertRaises(AppError) as caught:
            self.backend.inspect(self.work)
        self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_DIRTY")
        self.assertIn("evil.txt", caught.exception.detail)

    def test_the_branch_commit_is_not_built_on_a_forged_base(self):
        self.forge()
        with self.assertRaises(AppError) as caught:
            self.backend.build_branch_commit(self.work, Post(KO_PATH, KO_TEXT), "제목")
        self.assertEqual(caught.exception.code, "PAGES_LOCAL_REPO_DIRTY")

    def test_the_control_a_plain_git_follows_the_replacement(self):
        tip, forged = self.forge()
        env = control_env()
        shown = subprocess.run(["git", "-C", str(self.work), "ls-tree", "--name-only", tip], capture_output=True, env=env, creationflags=NO_WINDOW).stdout.decode().split()
        self.assertIn("evil.txt", shown, "대조 실험 — 바꿔치기를 따르는 git 은 가짜 트리를 본다")
        env["GIT_NO_REPLACE_OBJECTS"] = "1"
        real = subprocess.run(["git", "-C", str(self.work), "ls-tree", "--name-only", tip], capture_output=True, env=env, creationflags=NO_WINDOW).stdout.decode().split()
        self.assertNotIn("evil.txt", real)


# ---- 소스 훑기 — 하위 저장소 처리를 명령줄로 정한다(G-1) ---------------------------------------------------------------------------------------------------------------
class SubmoduleFlagSourceTest(unittest.TestCase):
    """`status`·`diff` 를 부르는 모든 인자 목록이 하위 저장소 처리를 **명령줄로** 정한다(`--ignore-submodules=…`) — 설정(`submodule.<이름>.ignore`)은 기본값을 이기지만 명령줄은 설정을 이긴다.
    새 `status`·`diff` 호출이 플래그 없이 생기면 여기서 걸린다."""

    RUNNERS = ("git", "run_git", "_must")

    def calls(self):
        found = []
        for path in sorted(SRC.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
                if name not in self.RUNNERS:
                    continue
                for arg in node.args:
                    if isinstance(arg, ast.List) and arg.elts and isinstance(arg.elts[0], ast.Constant) and arg.elts[0].value in ("status", "diff"):
                        found.append((path.relative_to(SRC).as_posix(), arg.elts[0].value, [elt.value for elt in arg.elts if isinstance(elt, ast.Constant)]))
        return found

    def test_every_status_call_says_ignore_submodules_all(self):
        calls = [call for call in self.calls() if call[1] == "status"]
        self.assertEqual(sorted(call[0] for call in calls), ["publish/gitrepo.py", "publish/pages.py"], "status 를 부르는 곳은 둘이다")
        for rel, _name, args in calls:
            self.assertIn("--ignore-submodules=all", args, rel)

    def test_the_diff_calls_never_compare_the_worktree_and_the_incoming_list_shows_pointer_changes(self):
        calls = [call for call in self.calls() if call[1] == "diff"]
        self.assertEqual(len(calls), 2, "diff 를 부르는 곳은 둘이다(받을 파일 목록·병합이 바꿔 둔 색인)")
        for rel, _name, args in calls:
            if "--cached" in args:
                self.assertNotIn("--ignore-submodules=none", args, "색인↔트리 비교는 작업 폴더를 읽지 않아 하위 저장소 안으로 못 들어간다 — 기존 시험이 인자 목록을 못박아 두었다")
            else:
                self.assertIn("--ignore-submodules=none", args, "트리↔트리 비교 — 덮어쓰기 기본값이 가리는 하위 저장소 포인터 변경이 받을 파일 목록에 보여야 한다")
                self.assertEqual(args[-1], "HEAD", "받을 파일 목록은 HEAD 와 원격 main 두 커밋의 비교다(마지막 인자는 이름 상수 `_REMOTE_MAIN` 이라 글자 상수로는 HEAD 가 마지막)")

# ==== 7) 2차 — 독립 검증 Q 의 FAIL(F-1·R-2~R-4·N-2)에 대한 시험 ==================================================================================================================
_HOOK_SUPPORT = None


def config_hook_support():
    """이 git 이 설정 훅을 어떻게 다루는지 **능력으로** 본다(독립 검증 Q R-2: 버전 숫자로는 이벤트별 끄기 `hook.<이벤트>.enabled` 가 있는 2.54.x 인지 알 수 없다).
    'none' = 평범한 git 이 설정 훅을 안 돈다 · 'no-override' = 돌고, 이벤트별 끄기 28개를 줘도 여전히 돈다 · 'full' = 돌고, 이벤트별 끄기로 꺼진다. 한 번만 알아본다(받기 두 번)."""
    global _HOOK_SUPPORT
    if _HOOK_SUPPORT is None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "t"
            shutil.copytree(sandbox().base, target)
            origin, work = target / "origin.git", target / "work"
            ss.git(work, "remote", "set-url", "origin", str(origin))
            mark = Marker(tmp)
            with open(work / ".git" / "config", "a", encoding="utf-8", newline="\n") as handle:
                handle.write('[hook "probe"]\n' + cfg_line("command", mark.command("probe")) + cfg_line("event", "reference-transaction"))

            def fetch_ahead(extra):
                tree = ss.git(origin, "rev-parse", "main^{tree}")
                commit = ss.git(origin, "-c", "user.name=bot", "-c", "user.email=bot@example.com", "commit-tree", tree, "-p", "main", "-m", "ahead")
                ss.git(origin, "update-ref", "refs/heads/main", commit)
                subprocess.run(["git", "-C", str(work), *extra, "fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"], capture_output=True, env=control_env(), creationflags=NO_WINDOW, timeout=120)

            fetch_ahead([])
            plain = bool(mark.hits())
            for item in list(mark.dir.iterdir()):
                item.unlink()
            fetch_ahead([part for event in rc.HOOK_EVENTS for part in ("-c", "hook." + event + ".enabled=false")])
            _HOOK_SUPPORT = "none" if not plain else ("no-override" if mark.hits() else "full")
    return _HOOK_SUPPORT


@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class HookSupportTest(unittest.TestCase):
    def test_git_2_55_or_newer_has_the_event_wise_switch_the_overrides_rely_on(self):
        if GIT_VERSION < (2, 55):
            self.skipTest("git 2.55 미만 — 이벤트별 끄기가 있는지 이 시험이 정하지 않는다(능력 탐침이 시험을 건너뛴다)")
        self.assertEqual(config_hook_support(), "full", "git 2.55 이상인데 `hook.<이벤트>.enabled=false` 28개가 설정 훅을 끄지 못한다")


@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class HookLineRefusalTest(MarkerBase):
    """설정 훅 줄은 이벤트별 끄기가 있는 git 이든 없는 git 이든 거절 층이 막는다(어떤 git 에서도 같다)."""

    def test_a_settings_hook_line_is_refused_and_never_run(self):
        self.append_config('[hook "h"]\n' + cfg_line("command", self.mark.command("confhook")) + cfg_line("event", "reference-transaction"))
        self.advance_origin()
        self.refused(lambda: gitrepo.fetch_main(self.work, self.backend.git, ss.LOCAL_ORIGIN))


class SecondRoundQTest(unittest.TestCase):
    """독립 검증 Q 의 R-3(시험 틈 셋)·N-2·F-1 의 값 모양 — 순수 시험."""

    HTTP_NAMES = ("postbuffer", "lowspeedlimit", "lowspeedtime", "maxrequests", "minsessions", "noepsv", "useragent", "keepaliveidle", "keepaliveinterval", "keepalivecount", "retryafter", "maxretries", "maxretrytime",
                  "schannelcheckrevoke", "allowntlmauth", "version")

    def make(self, config=SAMPLE, extra=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".git").mkdir()
        if config is not None:
            (root / ".git" / "config").write_bytes(config.encode("utf-8") if isinstance(config, str) else config)
        for name, data in (extra or {}).items():
            path = root / ".git" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return root

    def test_the_http_allow_list_is_exactly_these_sixteen_names(self):
        """개수만 맞추면 이름 하나를 위험한 것으로 바꿔 넣어도 통과한다(변이 X2) — 이름을 통째로 못박는다."""
        self.assertEqual(sorted(rc.BENIGN_HTTP), sorted(self.HTTP_NAMES))

    def test_the_submodule_and_replace_overrides_are_exactly_these(self):
        pairs = dict(item.partition("=")[::2] for item in rc.override_pairs())
        self.assertEqual((pairs.get("diff.ignoreSubmodules"), pairs.get("status.submoduleSummary")), ("all", "false"), "status 의 하위 저장소 요약·무시 기본값 — 빠지면 하위 저장소 안으로 따라 들어가는 길이 다시 열린다")
        self.assertEqual(pairs.get("core.useReplaceRefs"), "false")

    def test_nothing_from_the_files_leaks_into_the_error_for_the_structural_findings_either(self):
        """고정 이름 시험(`test_the_hostile_file_never_leaks_into_the_error`)은 위험 키 줄만 본다 — 읽을 수 없는 설정·`commondir`·alternates·`.git` 이 파일인 경우의 오류에도 파일 글이 새지 않는다(변이 X7)."""
        canary = "CANARY_" + "leak" + "_55e"
        shapes = {"읽을 수 없는 설정": dict(config=("[a]\n b = " + chr(92) + "q" + canary + "\n").encode()), "config.worktree 낯선 글자": dict(extra={"config.worktree": ("[a\n" + canary + "\n").encode()}),
                  "commondir": dict(extra={"commondir": ("../" + canary + "\n").encode()}), "alternates 네트워크": dict(extra={"objects/info/alternates": ("//" + canary + "/share/objects\n").encode()}),
                  "alternates 따옴표": dict(extra={"objects/info/alternates": ('"//' + canary + '/share/objects"\n').encode()}), "alternates 읽을 수 없음": dict(extra={"objects/info/alternates": b"x" * 1_000_001})}
        for label, kwargs in shapes.items():
            with self.subTest(label=label):
                found = rc.scan_folder(self.make(**kwargs))
                self.assertTrue(found, label)
                error = rc.unsafe_error(found)
                self.assertNotIn(canary, " ".join([error.detail, *map(str, error.slots.values())]))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / ".git").write_text("gitdir: " + canary + "\n", encoding="utf-8")
        found = rc.scan_folder(tmp.name)
        self.assertTrue(found)
        self.assertNotIn(canary, " ".join(found), ".git 이 파일일 때도 그 글이 오류에 나가지 않는다")

    def test_a_config_file_that_is_a_link_is_refused(self):
        """`.git/config`·`config.worktree` 자체가 링크이면 읽지 않고 거절한다(변이 X19) — 링크 판정을 가짜로 바꿔 어느 환경에서나 그 갈래를 본다."""
        root = self.make()
        (root / ".git" / "config.worktree").write_text("[core]\n", encoding="utf-8")
        for name in ("config", "config.worktree"):
            with self.subTest(name=name), mock.patch.object(rc.fslink, "is_link", lambda path, wanted=name: Path(path).name == wanted):
                self.assertEqual(rc.scan_folder(root), [".git/" + name + " 이 링크다"])

    def test_a_real_symlinked_config_is_refused_where_the_system_can_make_one(self):
        root = self.make(config=None)
        real = root / "real.cfg"
        real.write_text(SAMPLE, encoding="utf-8")
        try:
            os.symlink(real, root / ".git" / "config")
        except (OSError, NotImplementedError):
            self.skipTest("이 환경은 심볼릭 링크를 못 만든다")
        self.assertTrue(rc.scan_folder(root))

    def test_mixed_separators_and_device_forms_are_network_paths_on_every_key(self):
        back = chr(92)
        shapes = {"슬래시+역슬래시": "/" + back + "srv" + back + "share" + back + "x", "역슬래시+슬래시": back + "/srv/share/x", "장치 경로": "//./UNC/srv/share/x", "긴 UNC": back * 2 + "?" + back + "UNC" + back + "srv" + back + "share",
                  "NT 이름공간(역슬래시)": back + "??" + back + "UNC" + back + "srv", "NT 이름공간(슬래시)": "/??/UNC/srv", "슬래시 셋": "///srv/share"}
        for label, value in shapes.items():
            with self.subTest(label=label):
                self.assertIn(rc.NETWORK_LABEL, labels_of('[core]\n\texcludesFile = "' + value.replace(back, back * 2) + '"\n'))
                self.assertIn(rc.NETWORK_LABEL, labels_of('[a]\n\tb = "' + value.replace(back, back * 2) + '"\n'), "이름이 경로 꼴이 아니어도")
        for value in ("C:/Users/me/x", "~/x", "./a//b", "a//b", "/usr/local/share/x", "//", "https://github.com/x/y.git"):
            with self.subTest(value=value):
                self.assertEqual(labels_of('[a]\n\tb = "' + value + '"\n'), [])


class AlternatesRulesTest(unittest.TestCase):
    """독립 검증 Q F-1 — `objects/info/alternates` 는 줄마다 경로이고 git 은 따옴표로 시작하는 줄을 C 식으로 풀어 읽는다(`"\\\\srv\\share"`·`"//srv/share"`·8진수 `\\134`). 따옴표 줄은 따라가지 않고 거절하고,
    따옴표 없는 줄은 **모든 줄**을 네트워크 경로로 견준다(`#` 주석 줄은 git 이 항목으로 읽지 않고 네트워크 경로 모양도 아니라 걸리지 않는다)."""

    def folder(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / ".git" / "objects" / "info").mkdir(parents=True)
        (root / ".git" / "config").write_text(SAMPLE, encoding="utf-8")
        (root / ".git" / "objects" / "info" / "alternates").write_bytes(text.encode("utf-8"))
        return root

    def test_quoted_and_mixed_separator_network_paths_are_refused(self):
        back = chr(92)
        shapes = {"따옴표 UNC(역슬래시 둘씩)": '"' + back * 4 + "server" + back * 2 + "share" + back * 2 + 'objects"', "따옴표 슬래시 UNC": '"//server/share/objects"',
                  "8진수 역슬래시": '"' + back + "134" + back + "134server" + back + '134share"', "따옴표 로컬 경로(풀어 읽는 방식이 줄 경계를 바꿀 수 있어 거절)": '"C:/other/objects"',
                  "섞은 구분자 /\\": "/" + back + "server" + back + "share" + back + "objects", "섞은 구분자 \\/": back + "/server/share/objects", "장치 경로": "//./UNC/server/share/objects",
                  "긴 UNC": back * 2 + "?" + back + "UNC" + back + "server" + back + "share", "따옴표 항목 뒤 한 글자를 건너뛰고 둘째 항목": '"C:/ok"X//server/share/objects',
                  "첫 줄 정상 둘째 줄 UNC": "C:/other/objects\n//server/share/objects", "첫 줄 정상 둘째 줄 따옴표 UNC": 'C:/other/objects\n"//server/share/objects"',
                  "첫 줄 주석 둘째 줄 UNC": "# note\n" + back * 2 + "server" + back + "share", "CRLF 둘째 줄": "C:/other/objects\r\n//server/share/objects\r\n", "셋째 줄": "a\nb\n//server/share/objects"}
        for label, text in shapes.items():
            with self.subTest(label=label):
                self.assertTrue(rc.scan_folder(self.folder(text + "\n")), label)

    def test_plain_local_entries_and_comment_lines_pass(self):
        for text in ("C:/other/objects\n../../x/objects\n", "# //server/share/is-a-comment\nC:/other/objects\n", "/usr/share/other/objects\n", "", "\n\n"):
            with self.subTest(text=text):
                self.assertEqual(rc.scan_folder(self.folder(text)), [])


@unittest.skipUnless(ss.HAVE_GIT, "git 이 필요하다")
class AlternatesRealGitTest(unittest.TestCase):
    """독립 검증 Q F-1 — 같은 PC 의 다른 저장소 객체 폴더를 가리키는 모양으로 'git 이 그 항목을 정말 읽는다' 를 보이고(그래야 같은 모양의 SMB 경로가 위험이다), 그 모양을 우리가 거절하는지 본다."""

    def git(self, folder, *args):
        env = control_env(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, env=env, creationflags=NO_WINDOW, timeout=120)
        return done.returncode, done.stdout.decode("utf-8", "replace").strip()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a, self.b = Path(tmp.name) / "A", Path(tmp.name) / "B"
        for folder in (self.a, self.b):
            folder.mkdir()
            self.git(folder, "init", "-q")
        (self.a / "f.txt").write_text("x\n", encoding="utf-8")
        self.git(self.a, "add", "f.txt")
        self.git(self.a, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "m")
        self.sha = self.git(self.a, "rev-parse", "HEAD")[1]
        self.objects = (self.a / ".git" / "objects").as_posix()
        self.file = self.b / ".git" / "objects" / "info" / "alternates"
        self.file.parent.mkdir(parents=True, exist_ok=True)

    def sees_a(self, text):
        self.file.write_text(text, encoding="utf-8", newline="\n")
        return self.git(self.b, "cat-file", "-t", self.sha) == (0, "commit")

    def test_a_plain_local_alternate_is_read_by_git_and_passes_our_check(self):
        self.assertTrue(self.sees_a(self.objects + "\n"), "대조 — git 은 이 항목을 읽는다")
        self.assertEqual(rc.scan_folder(self.b), [], "보통 경로 alternates 는 거절하지 않는다")

    def test_every_shape_git_reads_through_quotes_or_a_skipped_character_is_refused(self):
        back = chr(92)
        shapes = {"따옴표(슬래시)": '"' + self.objects + '"\n', "따옴표(역슬래시 둘씩)": '"' + self.objects.replace("/", back * 2) + '"\n', "따옴표(8진수 슬래시)": '"' + self.objects.replace("/", back + "057") + '"\n',
                  "따옴표 항목 뒤 한 글자를 건너뛰고 둘째 항목": '"C:/no/such/objects"X' + self.objects + "\n", "첫 줄은 없는 경로·둘째 줄 따옴표": "C:/no/such/objects\n" + '"' + self.objects + '"\n'}
        read = []
        for label, text in shapes.items():
            with self.subTest(label=label):
                if self.sees_a(text):
                    read.append(label)
                self.assertTrue(rc.scan_folder(self.b), label)
        if "따옴표(슬래시)" not in read:
            self.skipTest("이 git 은 따옴표 alternates 줄을 읽지 않는다 — 거절은 그래도 맞다")

if __name__ == "__main__":
    unittest.main()
