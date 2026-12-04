"""서비스 층 시험 도우미(시험이 아니다) — 가짜 시계·가짜 backend(git·네트워크 없음)·Context 만들기·명령줄 실행·진짜 git 시험 저장소.

시험 파일들이 `import service_support` 로 쓴다(`python -m unittest discover -s tests` 는 tests/ 를 import 경로에 올린다).
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop import capabilities  # noqa: E402
from chanceblog_desktop.core import load_vendored_script  # noqa: E402
from chanceblog_desktop.errors import AppError  # noqa: E402
from chanceblog_desktop.publish import gitrepo  # noqa: E402
from chanceblog_desktop.publish.gitrepo import GitResult, RepoInfo  # noqa: E402
from chanceblog_desktop.publish import pages as publish_pages  # noqa: E402
from chanceblog_desktop.publish.pages import BranchCommit, BranchPush, CommitInfo, MainCheck  # noqa: E402
from chanceblog_desktop.publish.deploy import DeployResult  # noqa: E402
from chanceblog_desktop.security.keystore import MemoryStore  # noqa: E402
from chanceblog_desktop.service import cli, projects, review  # noqa: E402
from chanceblog_desktop.service.context import Context, Settings, Workspace  # noqa: E402
from chanceblog_desktop.service.previews import PagesParams  # noqa: E402

VERIFY = load_vendored_script("verify_pages_deploy")
KEY = "AI" + "za" + "A" * 35                                      # 구글 API 키 모양의 가짜 값(가림 시험용 — 저장소에는 키 문자열이 없다)
HAVE_GIT = bool(shutil.which("git"))
from capability_support import blogger_input_off, blogger_input_on, external_write_off, external_write_on  # noqa: E402,F401  (이 빌드의 소스 상수 관문을 시험에서만 임시로 여는 도우미 — tests/capability_support.py)
KO_SENTENCE = "에너지 절약은 작은 습관에서 시작되며 매일 조금씩 실천하면 생활비와 환경 모두에 도움이 됩니다. "
EN_SENTENCE = "Saving energy at home starts with small daily habits that add up over time and lower the monthly bill. "
DIFFERENT = ("오늘 저녁에는 가족과 함께 동네 공원을 천천히 걸으며 계절이 바뀌는 풍경을 둘러보았고 아이들은 낙엽을 주우며 즐거워했습니다. "
             "돌아오는 길에는 작은 가게에서 따뜻한 차를 마시며 하루를 정리했습니다. ") * 8          # ko_text() 와 겹치지 않는 다른 글(네이버 두 블로그를 다르게 쓸 때)
KO_PARAMS = PagesParams("경제·일", "ko", "https://images.example.invalid/a.jpg", ("에너지", "생활"))
EN_PARAMS = PagesParams("Society & Policy", "en", "https://images.example.invalid/b.jpg", ("energy",))
NOW = datetime(2026, 11, 2, 1, 30, 12, tzinfo=timezone.utc)          # 한국 시각 2026-11-02 10:30:12
KO_PATH = "_posts/경제·일/2026-11-02-KR-103012.md"
KO_URL = "https://example.invalid/chanceblog/posts/2026/11/02/KR-103012/"


def ko_text(chars=1500, extra=""):
    """게이트(한글 1000자 이상·한글 비율)를 통과하는 긴 한글 원고."""
    sentences = (KO_SENTENCE * (chars // len(KO_SENTENCE) + 2)).strip().split(". ")
    paragraphs = [". ".join(sentences[i:i + 3]).strip() for i in range(0, len(sentences), 3)]
    return "\n\n".join(item if item.endswith(".") else item + "." for item in paragraphs if item) + (("\n\n" + extra) if extra else "")


def en_text(chars=2000):
    sentences = (EN_SENTENCE * (chars // len(EN_SENTENCE) + 2)).strip().split(". ")
    paragraphs = [". ".join(sentences[i:i + 3]).strip() for i in range(0, len(sentences), 3)]
    return "\n\n".join(item if item.endswith(".") else item + "." for item in paragraphs if item)


def naver_profiles(ctx, both=True):
    """네이버 블로그 프로필(A, 그리고 both 면 B)을 설정에 저장해 둔다."""
    from chanceblog_desktop.content.profiles import NaverProfile
    ctx.settings.save_naver_profile(NaverProfile("naver_a", "블로그 에이", "https://blog.naver.com/exampleaaa", default_tags=("생활",), min_chars=10, max_chars=20000))
    if both:
        ctx.settings.save_naver_profile(NaverProfile("naver_b", "블로그 비", "https://blog.naver.com/examplebbb", default_tags=("정보",), min_chars=10, max_chars=20000))


def code_of(callable_, *args, **kwargs):
    """AppError 가 나야 한다 — 난 오류를 돌려준다."""
    import unittest
    with unittest.TestCase().assertRaises(AppError) as caught:
        callable_(*args, **kwargs)
    return caught.exception


def generic_registry():
    """한도 안전장치·연결 설정의 **일반 동작**(전환·절약·하루 창 경계·항목 3개·약관 확인)을 시험하는 레지스트리 — 실제 레지스트리의 첫 용도였던 옛 `naver_openapi`(하루 25,000회·돌려쓰기 허용·항목 3개)를
    **새 항목을 더할 수 있는 시험용 용도**로 되살려 넣는다(실제 레지스트리에서는 옛 용도라 새 항목을 거절하고 첫 용도는 NAVER API HUB 다). `registry=` 로 `add_entry`·`QuotaGuard` 에 넘긴다."""
    from chanceblog_desktop.service import connections as cn
    old = cn.Purpose("naver_openapi", "네이버 오픈 API(검색·데이터랩)", "키워드의 검색 수요·블로그 검색 결과 수 같은 지표를 조회해 후보의 지표 칸을 채우는 데 씁니다.",
                     (cn.Field("client_id", "클라이언트 ID", False, 8, 64, "영문·숫자 20자 안팎"), cn.Field("client_secret", "클라이언트 시크릿", True, 8, 64, "영문·숫자 10자 안팎")),
                     (cn.Provider("", "네이버", cn.ROTATION_LIMITED, (("default", (cn.Window("day", "day", 25000),)),), "default",
                                  "하루 25,000회 안팎(제3자 문서 기준이라 네이버 공식 문서와 대조가 필요합니다). 앱(클라이언트 ID)마다 따로 셉니다"),),
                     identity_field="client_id")
    return {**cn.PURPOSES, "naver_openapi": old}


def old_key_limits(cap=3):
    """의도적 갱신(P4f, D-250): 실제 표의 제공자는 이제 키 항목을 **더할 때** 운영자 정책 표의 상한을 따른다(Unsplash·기타 1개, AI 제공자 3개, Blogger 2개 — `Provider.max_entries`). 그런데 여러 항목이 있어야 하는 '일반 동작'
    (약관 확인·순서·상태·지우기·전환 없음·옛 파일 읽기 …)의 시험은 실제 용도를 그릇으로 써 왔다 — 시험이 만드는 상태가 '옛 파일처럼 항목이 여럿' 인 것과 같도록 **시험 동안만** 모든 제공자의 상한을 `cap`(3)으로, 둘째 키 약관 확인을 켠 채로
    되돌린다(`mock.patch.dict` — 용도 천장(`Purpose.max_entries`)은 그대로고 실제 표는 시험 뒤 돌아온다). 실제 표의 값은 `tests/test_service_key_limits.py` 가 직접 적은 숫자로 못박는다.
    쓰는 법: `patcher = ss.old_key_limits(); patcher.start(); self.addCleanup(patcher.stop)`."""
    import dataclasses
    from unittest import mock
    from chanceblog_desktop.service import connections as cn
    return mock.patch.dict(cn.PURPOSES, {key: dataclasses.replace(spec, providers=tuple(dataclasses.replace(item, max_entries=cap, second_key_needs_terms=True) for item in spec.providers)) for key, spec in cn.PURPOSES.items()})


OLD_GEMINI_NOTE = "한도는 모델·계정마다 달라 확인하지 못했습니다 — 한도 오류 응답으로만 감지합니다"


def old_gemini_purpose():
    """의도적 갱신(AI-2a, 결정 D-1111·D-1112): 실제 표의 Gemini 는 이제 NAVER API HUB 식 장부·실패 닫힘·키 1개·전환 없음·재시도 0 이다. 그런데 '장부 없는 일반 제공자'(돌려쓰기 허용·창 없음·키 3개·둘째 키 약관 확인)의 동작을
    시험하던 여러 시험은 AI 보조를 그릇으로 써 왔다(실제 표에서 키를 셋까지 두는 제공자가 Gemini 하나뿐이었다). 그 시험들이 보는 입력이 옛날과 똑같도록 **바뀌기 전의 Gemini 모양**을 시험용 용도로 되살린다 —
    `registry=` 로 넘기거나 `old_gemini()` 로 시험 동안만 실제 표에 끼운다. 실제 표의 새 값은 `tests/test_service_key_limits.py`·`tests/test_service_gemini_ledger.py` 가 직접 적은 숫자로 못박는다."""
    import dataclasses
    from chanceblog_desktop.service import connections as cn
    old = cn.Provider("gemini", "Gemini", cn.ROTATION_LIMITED, (("default", ()),), "default", OLD_GEMINI_NOTE, max_entries=3)
    return dataclasses.replace(cn.PURPOSES["ai_assist"], providers=(old,))


def old_gemini():
    """`old_gemini_purpose()` 를 시험 동안만 실제 표에 끼우는 패처(`mock.patch.dict` — 시험 뒤 실제 표가 돌아온다). 쓰는 법: `patcher = ss.old_gemini(); patcher.start(); self.addCleanup(patcher.stop)`."""
    from unittest import mock
    from chanceblog_desktop.service import connections as cn
    return mock.patch.dict(cn.PURPOSES, {"ai_assist": old_gemini_purpose()})


def use_old_gemini(testcase, screens=False):
    """시험 동안만 AI 보조를 옛 모양(키 3개·전환 허용·장부 없음)으로 되돌린다 — `setUp` 에서 `ss.use_old_gemini(self)`. `screens=True` 면 화면 쪽 거울 표(`ui/core/services.py` 의 `_CONN_TABLE`·`_PROVIDER_TABLE`)도
    함께 되돌린다(가짜 키 공급자·예시 화면이 쓰는 표 — 거울 표가 실제 표와 같다는 시험은 되돌리지 않은 채 따로 돈다)."""
    from unittest import mock
    patchers = [old_gemini()]
    if screens:
        from chanceblog_desktop.ui.core import services as screen
        table = tuple((*row[:5], "limited", *row[6:]) if row[0] == "ai_assist" else row for row in screen._CONN_TABLE)
        patchers.append(mock.patch.object(screen, "_CONN_TABLE", table))
        patchers.append(mock.patch.dict(screen._PROVIDER_TABLE, {"ai_assist": (("gemini", "Gemini", 3, True),)}))
    for patcher in patchers:
        patcher.start()
        testcase.addCleanup(patcher.stop)


class Clock:
    """가짜 시계 — 고정된 시각을 돌려주고 advance 로만 흐른다."""

    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class FakeBackend:
    """`Context.backend` 의 가짜 — git·네트워크 없이 상태 흐름만 본다. 부른 일은 `calls` 에 (이름, …) 로 남고, 실패는 `*_error` 로 일으킨다."""

    def __init__(self):
        self.calls = []
        self.inspect_error = None
        self.url_error = None
        self.commit_error = None           # 가지에 올릴 글 커밋을 만들 때(`build_branch_commit`) 일으킬 오류
        self.push_errors = []              # 새 가지 올리기(`push_branch`)를 부를 때마다 하나씩 꺼내 쓴다(None 이면 성공)
        self.discard_error = None
        self.deploy_errors = []
        self.names_found = []
        self.remote_paths = set()          # 받아 둔 원격 main 에 있는 글 파일 경로들(remote_has_post 와 같이 쓴다)
        self.deployed_at = None            # 공개 확인을 부를 때 받은 시각(글 파일 이름의 시각과 같아야 한다)
        self.taken_stems = set()           # 이 이름(날짜-언어-시각)의 글이 이미 저장소에 있다 — duplicates 가 그 글의 경로를 돌려준다(같은 초에 올라간 글)
        self.unpushed = 0
        self.made_by_app = 0               # 올리지 않은 commit 중 앱이 만든 모양(제목이 앱의 commit 제목)인 것의 수 — 이 데이터 폴더에 기록이 없는 commit 이 다른 앱의 것인지 가르는 데 쓴다
        self.head_has_post = False
        self.push_already = False
        self.built_commit_id = "c" * 40    # 만든 가지 끝 커밋
        self.built_base_id = "b" * 40      # 그 부모(받은 원격 main)
        self.branch_tip = None             # 원격에 그 가지가 있으면 그 끝 커밋(없으면 None) — branch_on_remote 의 답
        self.merge_results = []            # 병합 확인(`post_on_main`)을 부를 때마다 하나씩 꺼내 쓴다(비면 `not_yet`) — MainCheck 이거나 일으킬 AppError
        self.orphan = None                 # commit 직후에 멈춰 기록 없이 남은 이 글의 commit(CommitInfo) — 있으면 orphan_commit 이 돌려준다
        self.same_content_found = []       # 내용이 똑같은 글이 이미 있는 파일 이름들(백업으로 되살린 글이 이미 올라간 경우)
        self.remote_has_post = False       # 받아 둔 원격 main 에 이 글 파일이 이미 있는가(올리고 나서 멈춘 글을 되돌리려 할 때)
        self.head = "c" * 40               # 지금 HEAD 의 커밋 번호
        self.hooks = {}                    # 이름 → 그 일을 시작할 때 먼저 부르는 함수(그 순간의 상태를 들여다보려고)
        self.base_reaches = True           # 이어받을 글 커밋의 부모가 받아 둔 원격 main 에서 닿는가(`base_reaches_main` 의 답) — False 면 main 의 이력이 다시 쓰인 것이다

    def _enter(self, name, *args):
        self.calls.append((name, *args))
        if name in self.hooks:
            self.hooks[name]()

    def names(self):
        return [call[0] for call in self.calls]

    def count(self, name):
        return self.names().count(name)

    def inspect(self, repo):
        self.calls.append(("inspect", str(repo)))
        if self.inspect_error:
            raise self.inspect_error
        return RepoInfo(Path(repo), "https://github.com/shine88pc/chanceblog.git", "main", "a" * 40)

    def check_push_access(self, repo):
        self.calls.append(("check_push_access", str(repo)))
        return self.inspect(repo)

    def unpushed_count(self, repo):
        self.calls.append(("unpushed_count",))
        return self.unpushed

    def unpushed_made_by_app(self, repo):
        self.calls.append(("unpushed_made_by_app",))
        return self.made_by_app

    def duplicates(self, repo, post):
        self.calls.append(("duplicates", post.path))
        taken = [post.path] if Path(post.path).stem in self.taken_stems else []
        return list(self.names_found) + taken

    def expected_url(self, repo, post, now):
        self.calls.append(("expected_url", post.path))
        if self.url_error:
            raise self.url_error
        stem = Path(post.path).stem                    # 2026-11-02-KR-103012
        year, month, day, rest = stem.split("-", 3)
        return f"https://example.invalid/chanceblog/posts/{year}/{month}/{day}/{rest}/"

    def current_commit(self, repo, path):
        self.calls.append(("current_commit", path))
        return CommitInfo(path, "c" * 40, "b" * 40)

    def post_in_head(self, repo, path):
        self.calls.append(("post_in_head", path))
        return self.head_has_post

    def on_remote(self, repo, path):
        self.calls.append(("on_remote", path))
        return self.remote_has_post or path in self.remote_paths

    def head_commit(self, repo):
        self.calls.append(("head_commit",))
        return self.head

    def base_reaches_main(self, repo, base):
        self.calls.append(("base_reaches_main", base))
        return self.base_reaches

    def orphan_commit(self, repo, text, category, lang):
        self.calls.append(("orphan_commit",))
        return self.orphan

    def same_content(self, repo, text):
        self.calls.append(("same_content",))
        return list(self.same_content_found)

    def build_branch_commit(self, repo, post, title):
        self._enter("build_branch_commit", post.path, title, post.text)
        if self.commit_error:
            raise self.commit_error
        return BranchCommit(post.path, publish_pages.branch_name(post), self.built_commit_id, self.built_base_id)

    def push_branch(self, repo, built, post):
        self._enter("push_branch", post.path, built.branch)
        error = self.push_errors.pop(0) if self.push_errors else None
        if error:
            raise error
        return BranchPush(built.branch, built.commit, self.push_already)

    def branch_on_remote(self, repo, branch):
        self.calls.append(("branch_on_remote", branch))
        return self.branch_tip

    def post_on_main(self, repo, post):
        self._enter("post_on_main", post.path)
        found = self.merge_results.pop(0) if self.merge_results else MainCheck("not_yet")
        if isinstance(found, Exception):
            raise found
        return found

    def discard(self, repo, info):
        self._enter("discard", info.path, info.commit)
        if self.discard_error:
            raise self.discard_error

    def check_deployed(self, repo, post, now, deadline, interval):
        self._enter("check_deployed", post.path, deadline, interval)
        self.deployed_at = now
        error = self.deploy_errors.pop(0) if self.deploy_errors else None
        if error:
            raise error
        year, month, day, rest = Path(post.path).stem.split("-", 3)
        return DeployResult(f"https://example.invalid/chanceblog/posts/{year}/{month}/{day}/{rest}/", "확인 기록")


def fake_git(cwd, args, timeout=0, input_bytes=None):
    """doctor 의 `git --version` 같은 호출용 가짜 git."""
    return GitResult(0, "git version 9.9.9\n", "")


def make_ctx(tmp, *, backend=None, clock=None, repo="chanceblog", git=None):
    """임시 폴더 안의 데이터 폴더·설정으로 Context 를 만든다. 환경 변수는 비워 둔다(진짜 환경의 저장소 설정이 새어 들지 않게)."""
    root = Path(tmp) / "data"
    workspace = Workspace(root)
    settings = Settings(workspace.settings_path)
    if repo:
        settings.save_repo_path(str(Path(tmp) / repo))
        (Path(tmp) / repo / ".git").mkdir(parents=True, exist_ok=True)       # 가짜 저장소 폴더에도 `.git` 폴더가 있다(진짜 clone 처럼) — 저장소 잠금 파일은 그 안에 만들어진다(진짜 git 시험의 저장소는 이미 진짜 `.git` 이 있다)
    return Context(workspace, settings, backend if backend is not None else FakeBackend(), git or fake_git, gitrepo.EXPECTED_ORIGIN, clock or Clock(), "", {}, keystore=MemoryStore())     # 비밀 보관소는 늘 가짜(프로그램 안의 MemoryStore) — 시험이 진짜 자격 증명 관리자를 건드리지 않게


def make_approved(ctx, *, title="에너지 절약 습관", text=None, params=KO_PARAMS):
    """글을 만들고 검토 요청 → 승인까지 해 둔다(Pages). 프로젝트 번호를 돌려준다."""
    view = projects.new_project(ctx, title, text or ko_text())
    review.request_review(ctx, view.project_id, "github_pages", pages=params)
    review.grant_approval(ctx, view.project_id, "github_pages")
    return view.project_id


def run_cli(ctx, *argv, env=None):
    """명령줄을 같은 프로세스에서 돌린다 → (종료 코드, 표준 출력, 표준 오류)."""
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), out=out, err=err, ctx=ctx, env=env)
    return code, out.getvalue(), err.getvalue()


def status_of(ctx, project_id, platform="github_pages"):
    return projects.show_project(ctx, project_id).variant(platform).status


# ---- 진짜 git 시험 저장소 --------------------------------------------------------------------------------------------------------
LOCAL_ORIGIN = re.compile(r".*origin\.git/?$")
CONFIG = 'url: "https://example.invalid"\nbaseurl: "/chanceblog"\ntimezone: Asia/Seoul\npermalink: /posts/:year/:month/:day/:title/\n'


def git(cwd, *args):
    done = subprocess.run(["git", "-c", "core.longpaths=true", "-c", "core.quotePath=false", "-C", str(cwd), *args], capture_output=True)
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {done.stderr.decode('utf-8', 'replace')}")
    return done.stdout.decode("utf-8").strip()


def commit_file(repo, name, text, message="x"):
    path = Path(repo) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    git(repo, "add", "--", name)
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "commit", "-q", "-m", message)


def blob(repo, spec):
    """`rev:경로` 의 파일 내용(바이트 그대로 → 글자). 없으면 None."""
    done = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", spec], capture_output=True)
    return done.stdout.decode("utf-8") if done.returncode == 0 else None


class GitSandbox:
    """로컬 bare 저장소(origin)와 그것을 받은 작업 폴더(work)를 한 번 만들어 두고, 시험마다 복사해 쓴다(진짜 git — 한 번에 몇 초 걸린다)."""

    def __init__(self):
        self.shared = tempfile.TemporaryDirectory()
        self.base = Path(self.shared.name) / "base"
        self.base.mkdir()
        origin = self.base / "origin.git"
        git(self.base, "init", "-q", "--bare", str(origin))
        git(origin, "symbolic-ref", "HEAD", "refs/heads/main")
        git(self.base, "clone", "-q", str(origin), "work")
        work = self.base / "work"
        git(work, "config", "core.autocrlf", "false")
        git(work, "checkout", "-q", "-B", "main")
        commit_file(work, "README.md", "블로그\n")
        commit_file(work, "_posts/2026-10-18-KR-225949.md", "---\nlayout: post\n---\n옛 글\n")
        commit_file(work, "_config.yml", CONFIG)
        git(work, "push", "-q", "-u", "origin", "main")

    def cleanup(self):
        self.shared.cleanup()

    def copy_into(self, tmp):
        """tmp 안에 새 origin·work 를 만든다 → (origin 폴더, work 폴더)."""
        target = Path(tmp) / "t"
        shutil.copytree(self.base, target)
        origin, work = target / "origin.git", target / "work"
        git(work, "remote", "set-url", "origin", str(origin))
        git(work, "config", "user.name", "운영자")
        git(work, "config", "user.email", "operator@example.com")
        git(work, "config", "commit.gpgsign", "false")
        return origin, work


class Spy:
    """진짜 git 을 부르되 호출을 기록하고, 지정한 명령은 가짜로 실패시킨다."""

    def __init__(self, fail=()):
        self.calls = []
        self.fail = set(fail)

    def __call__(self, cwd, args, timeout=gitrepo.DEFAULT_TIMEOUT, input_bytes=None):
        self.calls.append(list(args))
        if args[0] in self.fail:
            return GitResult(128, "", "fatal: unable to access 'https://github.com/shine88pc/chanceblog.git/': Could not resolve host: github.com")
        return gitrepo.run_git(cwd, args, timeout, input_bytes)

    def commands(self):
        return [call[0] for call in self.calls]


def tree_snapshot(root):
    """폴더 안 모든 파일의 (상대 경로, 바이트) — `.git` 안은 빼고. 앞뒤 비교로 '아무것도 쓰지 않았다' 를 본다."""
    root = Path(root)
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file() and ".git" not in path.relative_to(root).parts}


def fetcher_open(url, limit=0, headers=None):
    return VERIFY.Resp(200, b"", {}, "")


def fetcher_closed(url, limit=0, headers=None):
    return VERIFY.Resp(404, b"", {}, "")


class FakeWorld:
    """가짜 요청기·가짜 시계(배포 확인용) — 글 주소로 가는 요청이 open_after 번째부터 200 을 돌려준다."""

    def __init__(self, open_after=1):
        self.open_after = open_after
        self.requests = []
        self.sleeps = []
        self.now = 0.0

    def fetcher(self, url, limit=0, headers=None):
        self.requests.append(url)
        if url.split("?")[0].endswith("posts.json"):
            return VERIFY.Resp(404, b"", {}, "")
        mine = sum(1 for item in self.requests if "KR-103012" in item)
        return VERIFY.Resp(200 if mine >= self.open_after else 404, b"", {}, "")

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self):
        return self.now


def env_without_repo():
    return {key: value for key, value in os.environ.items() if key not in ("CHANCEBLOG_LOCAL_REPO", "CHANCEBLOG_DESKTOP_DATA")}


def inject_candidate(ctx, *, topic, keyword, blogs, **fields):
    """이미 저장된 후보를 **보관함에 직접** 넣는다 — 옛 버전이 저장한 것처럼. `candidates add`·`add_candidate` 는 이제 키·토큰 모양을 쓰기 전에 거절한다(PCSEC1 M3)."""
    from chanceblog_desktop.content import candidates as cd
    with ctx.store() as store:
        store.add_candidates(lambda existing: [cd.Candidate.new(topic, keyword, tuple(blogs), now=ctx.stamp(), **fields)])


def inject_text(ctx, project_id, *, title=None, text=None):
    """이미 저장된 글의 제목·본문을 **보관함에 직접** 바꿔 넣는다 — 옛 버전이 저장한 것처럼. 명령줄·서비스의 쓰기 길은 이제 키·토큰 모양을 거절한다(PCSEC1 M3)라서,
    '이미 저장된 비밀 모양이 출력에서 가려지고 승인 관문이 막는가' 를 보는 시험이 이 길로 그런 글을 만든다."""
    with ctx.store() as store:
        project = store.load(project_id)
        if title is not None:
            project.title = title
        if text is not None:
            project.source_content = text
        project.revision += 1
        store.save(project)
