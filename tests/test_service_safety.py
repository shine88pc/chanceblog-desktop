"""서비스 층 — 안전 규칙을 소스에서 직접 확인하는 시험(AST 검사 + 몇 가지 통합 확인). 규칙을 어기는 코드가 몰래 들어오면 여기서 걸린다.

지키는 것(AGENTS.md 절대 규칙 1·2·4·6·7):
  1) 조용한 실패 금지: 서비스 코드에 맨 `except:` 나 본문이 `pass` 뿐인 `except` 가 없다(오류를 숨기지 않는다). 오류를 일부러 삼키는 곳(`contextlib.suppress`)은 아래 목록의 둘뿐이다.
  2) 로그인·네트워크·셸 자동화 없음: 서비스 코드는 `subprocess`·`socket`·`urllib`·`http`·`ssl`·`webbrowser`·`ctypes` 를 쓰지 않는다(git 은 backend 를 거쳐 `publish/` 모듈이 하고, 네트워크는 주입한 배포 확인뿐이다).
  3) git 을 직접 쓰는 명령은 읽기 전용(`rev-parse`·`rev-list`·`ls-tree`·`cat-file`·`diff-tree`·`log`·`--version`)뿐이다 — commit·push·되돌리기는 모두 `publish/pages.py` 가 한다. 강제 push·`reset --hard` 같은 말은 어디에도 없다.
  4) 서비스 코드가 파일을 쓰는 곳은 설정·발행 기록·잠금 파일(`context.write_json`·`journal`·`lock` — 글 잠금은 데이터 폴더에, 저장소 잠금은 연결한 저장소의 `.git` 안에 둔다)뿐이다(전체 백업·복원은 아래 `backup_flow.py` 의 함수들, 참고 글 보관함은 쓰기를 모두 `context.write_json` 으로 하고 직접 지우는 곳은 `references.py` 의 `delete_reference` 한 함수뿐이다 — D-489·D-492, 사진 Manifest 보관은 쓰기를 `context.write_json`·`context.keep_bad_copy` 로 하고 직접 지우는 곳은 `photo_manifest.py` 의 `delete_manifest` 한 함수뿐이다 — D-496) — 연결한 저장소에 글 파일은 쓰지 않는다(그건 `publish/pages.py`).
     그 허용은 파일 전체가 아니라 **(파일, 함수)** 단위다(`FILE_WRITERS`·`OS_CALLS`) — 같은 파일의 다른 함수에 새로 생긴 쓰기·`os.open`·`os.replace`·`write_text` 도 걸린다(합성 소스로 규칙 자체를 시험한다).
     파일을 **읽기 전용으로 여는** 곳도 한 곳뿐이다(`READ_OPENS` — `own_posts.py` 의 `_read_prefix` 가 운영자가 고른 txt·md 글을 `rb` 로만 열어 상한 + 1 바이트까지 읽는다. 열기 모드가 글자 `rb` 인 호출만 허용한다).
  5) 키·토큰을 읽지 않는다: 읽는 환경 변수는 데이터 폴더·저장소 폴더 위치뿐이고, 영어 비밀 낱말(`api key`·`secret`·`token`·`password`)이 서비스 코드의 문자열에 없다.
  6) 이 PC 의 절대경로는 commit 되는 글·commit 제목에 들어가지 않는다.
"""
import ast
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service_support as ss  # noqa: E402

from chanceblog_desktop.errors import CATALOG  # noqa: E402
from chanceblog_desktop.service import pages_flow  # noqa: E402

SERVICE = ss.ROOT / "src" / "chanceblog_desktop" / "service"
FILES = sorted(SERVICE.glob("*.py")) + [ss.ROOT / "src" / "chanceblog_desktop" / "__main__.py"]
FORBIDDEN_IMPORTS = {"subprocess", "socket", "urllib", "http", "ssl", "webbrowser", "ctypes", "requests", "ftplib", "smtplib", "telnetlib", "xmlrpc", "asyncio"}
READ_ONLY_GIT = {"rev-parse", "rev-list", "ls-tree", "cat-file", "diff-tree", "log", "--version"}        # diff-tree·log: commit 직후에 멈춘 이 글의 commit 인지 읽기만 해서 확인한다
# 서비스 코드가 직접 파일을 쓰거나 지우는 곳은 **(파일, 함수)** 단위로 못박는다 — 파일 전체를 허용하면 그 파일 안에 새로 생긴 비내구성 쓰기(임시 파일 없이 바로 쓰기 …)가 걸리지 않는다.
FILE_WRITERS = {("context.py", "write_json"): {"mkdir", "unlink"}, ("context.py", "ensure"): {"mkdir"}, ("journal.py", "remove"): {"unlink"}, ("lock.py", "_prepare_folder"): {"mkdir"}, ("lock.py", "_remove_file"): {"unlink"}}
OS_CALLS = {                                      # 낮은 수준 파일 호출과 그것을 불러도 되는 (파일, 함수)
    "os.open": {("context.py", "_write_durably"), ("lock.py", "_create")},                       # JSON 을 임시 파일에 쓰고 `fsync` 하는 곳 · 잠금 파일을 `O_EXCL` 로 새로 만드는 곳
    "os.write": {("context.py", "_write_durably"), ("lock.py", "_create")},
    "os.fsync": {("context.py", "_write_durably")},
    "os.replace": {("context.py", "write_json"), ("context.py", "keep_bad_copy"), ("lock.py", "_take_over")},
    "os.link": {("lock.py", "_take_over")},
    "os.rename": set(), "os.remove": set(),
}
# 전체 백업·복원(BACKUPUI, 결정 D-380): `service/backup_flow.py` 가 파일을 만들고 옮기고 지우는 곳은 **아래 함수뿐**이다(그 밖의 함수에 새로 생긴 쓰기·`os.replace`·`os.rename` 은 그대로 걸린다 — `test_service_backup_rules.py` 가 합성 소스로 규칙을 시험한다).
# 이유: 임시 폴더를 만들고(`_make_folder`) · 다 만든 폴더의 이름을 바꿔 자리에 두고(`_finish_folder`) · 실패·중단하면 앱이 만든 이름의 파일만 지우고(`_remove_file`·`_remove_known_folder`·`_remove_empty`) ·
# 복원이 JSON 을 임시 이름에서 제자리로 바꾸고(`_swap_in`) · 깨진 지금 파일을 지우지 않고 옆으로 옮기고(`_move_aside`) 실패하면 제자리로 돌린다(`_put_back`). 파일 내용을 쓰는 일은 `context._write_durably` 가 한다.
FILE_WRITERS.update({("backup_flow.py", "_make_folder"): {"mkdir"}, ("backup_flow.py", "_remove_file"): {"unlink"}, ("backup_flow.py", "_remove_known_folder"): {"unlink", "rmdir"}, ("backup_flow.py", "_remove_empty"): {"rmdir"}, ("backup_flow.py", "_finish_folder"): {"rename"}})
OS_CALLS["os.replace"] = OS_CALLS["os.replace"] | {("backup_flow.py", "_swap_in"), ("backup_flow.py", "_move_aside"), ("backup_flow.py", "_put_back")}
# 참고 글 보관함(결정 D-489): `service/references.py` 가 파일을 쓰는 길은 모두 `context.write_json`(위 허용)이고, 직접 파일을 지우는 곳은 **`delete_reference` 의 `unlink` 하나**뿐이다 —
# 번호 모양(`[a-z0-9]{8}`)을 확인한 뒤 `ref-<번호>.json` 파일 하나만 지운다(`test_service_references.py` 의 SourceRulesTest·DeleteTest 가 소스와 동작으로 못박는다).
FILE_WRITERS[("references.py", "delete_reference")] = {"unlink"}
# 말투 프로필 보관(결정 D-1171): `service/tone_profiles.py` 가 파일을 쓰는 길도 모두 `context.write_json`(위 허용)이고, 직접 파일을 지우는 곳은 **`delete_profile` 의 `unlink` 하나**뿐이다 —
# 번호 모양(`[a-z0-9]{8}`)을 확인한 뒤 `profile-<번호>.json` 파일 하나만 지운다(`test_tone_profile.py` 가 동작으로 못박는다).
FILE_WRITERS[("tone_profiles.py", "delete_profile")] = {"unlink"}
# 사진 Manifest 보관(결정 D-496): `service/photo_manifest.py` 가 파일을 쓰는 길도 모두 `context.write_json`(위 허용)이고 깨진 파일을 옮기는 일은 `context.keep_bad_copy`(위 허용)가 한다. 직접 파일을 지우는 곳은 **`delete_manifest` 의 `unlink` 하나**뿐이다 —
# 초안 번호 모양(`dd-` + 16진수 20자)을 확인한 뒤 `<초안 번호>.json` 파일 하나와 그 번호의 임시 파일만 지운다(`test_service_photo_manifest.py` 의 SourceRulesTest·DeleteTest 가 소스와 동작으로 못박는다).
FILE_WRITERS[("photo_manifest.py", "delete_manifest")] = {"unlink"}
# 크루 이미지 요청(2단계 초안 작성, D-1199): `service/image_request.py` 의 `create_request` 가 요청 루트와 `<request_id>` 폴더를 만들고(`mkdir`),
# 요청 파일은 `context.write_json(unique_temp=True)` 로 원자적으로 쓴다. 지우기·옮기기·이름 바꾸기는 없다(요청 폴더는 앱이 지우지 않는다).
FILE_WRITERS[("image_request.py", "create_request")] = {"mkdir"}
# 사진 → 글감(① 주제·레퍼런스, D-1200): `service/photo_draft.py` 의 `create_request` 가 요청 루트와 `<request_id>` 폴더를 만들고(`mkdir`),
# 요청 파일·`pending.json` 은 `context.write_json(unique_temp=True)` 로 원자적으로 쓴다. 그만두기(`clear_pending`)는 `pending.json` 하나만 지운다(`unlink`) — 요청 폴더는 지우지 않는다.
FILE_WRITERS[("photo_draft.py", "create_request")] = {"mkdir"}
FILE_WRITERS[("photo_draft.py", "clear_pending")] = {"unlink"}
# 쇼츠로 보내기(② 초안 작성, D-1201): `service/shorts_request.py` 의 `create_request` 가 요청 루트와 `<request_id>` 폴더를 만들고(`mkdir`),
# 요청 파일·`pending.json` 은 `context.write_json(unique_temp=True)` 로 원자적으로 쓴다. 그만두기(`clear_pending`)는 `pending.json` 하나만 지운다(`unlink`) — 요청 폴더는 지우지 않는다(D-1206).
FILE_WRITERS[("shorts_request.py", "create_request")] = {"mkdir"}
FILE_WRITERS[("shorts_request.py", "clear_pending")] = {"unlink"}
# 초안 미리보기 문서 저장(테스트 단계 — 사진 포함 HTML, D-1215): `service/preview_doc.py` 의 `save_preview` 가 사용자가 고른 폴더(또는 데이터 폴더 아래 `previews`)를 만들고(`mkdir`),
# `context.write_text`(위 허용 — `write_json` 과 같은 원자적 쓰기)로 HTML 파일 하나를 쓴다. 지우기·옮기기·이름 바꾸기는 없다(사진 파일은 `own_posts._read_prefix` 로 읽기만 한다).
FILE_WRITERS[("preview_doc.py", "save_preview")] = {"mkdir", "write_text"}
FILE_WRITERS[("context.py", "write_text")] = {"mkdir", "unlink"}
OS_CALLS["os.replace"] = OS_CALLS["os.replace"] | {("context.py", "write_text")}
# 사진 정보의 되돌릴 사본(운영자 확인 024, 사진 연동 3단계): 초안을 지울 때 사진 정보 파일을 `<초안 번호>.json.trash` 로 **이름만 바꿔 옮기고**(`trash_manifest` — 이미 있던 사본은 덮어쓴다) 되살린 초안에서 도로 옮기며(`restore_manifest` — 먼저 읽어 멀쩡한지·이미 사진 정보가 없는지 본다),
# 사용자가 사본 비우기를 누르면 그 사본 하나만 지운다(`clear_trash` 의 `unlink` — 확인 필요). 셋 모두 초안 번호 모양을 확인하고 폴더·파일이 링크·폴더이면 거절하며 사진 **파일**은 건드리지 않는다(`test_service_photo_manifest.py` 의 TrashTest·SourceRulesTest 가 못박는다).
# `trash_manifest` 의 `unlink` 둘(검증 S PS-5·PS-10, impl3c): ① 사진이 0장인 멀쩡한 사진 정보 파일은 사본으로 옮기지 않고 그 파일 하나만 지운다(앞서 둔 사본을 빈 것으로 덮지 않으려고) ② 끝난 뒤 같은 초안 번호의 쓰다 남은 임시 파일만 힘닿는 데까지 지운다.
FILE_WRITERS[("photo_manifest.py", "clear_trash")] = {"unlink"}
FILE_WRITERS[("photo_manifest.py", "trash_manifest")] = {"unlink"}
# Blogger 초안 저장 저널(BLOGGER 갈래, D-774): `service/blogger_flow.py` 가 `publish/blogger/<글번호>-<구분>.json` 에 쓰는 길은 모두 `context.write_json`(위 허용)이고 직접 파일을 지우는 곳은 **`BloggerJournal.remove` 의 `unlink` 하나**뿐이다 —
# 글번호·구분 모양을 확인한 뒤 그 저널 파일 하나만 지운다(없으면 아무것도 안 하고 못 지우면 이유 글을 돌려준다 — 옛 발행 기록 `journal.py` 의 `remove` 와 같은 모양, `test_blogger_save` 가 동작으로 못박는다).
FILE_WRITERS[("blogger_flow.py", "remove")] = {"unlink"}
OS_CALLS["os.replace"] = OS_CALLS["os.replace"] | {("photo_manifest.py", "trash_manifest"), ("photo_manifest.py", "restore_manifest")}
OS_CALLS["os.rename"] = {("backup_flow.py", "_finish_folder")}
# 파일을 읽기 전용으로 여는 곳(내장 `open`)은 **(파일, 함수)** 하나뿐이다 — 운영자가 고른 txt·md 글을 `rb` 로만 열어 상한 + 1 바이트까지 읽는 `own_posts.py` 의 `_read_prefix`.
# 허용은 모드가 글자 `rb` 인 `open(경로, "rb")` 호출에만 걸린다 — 쓰기·덧붙이기·갱신 모드와 모드를 안 적은 호출·`.open` 속성 호출은 그대로 걸린다(합성 소스로 시험한다).
# 글자 읽기 추가 도구 폴더 확인(결정 D-512, 설계 3-10 (7)): `service/ocr_addon.py` 는 추가 도구 폴더의 정보 파일·모델·DLL 을 해시로 확인하려고 읽기만 한다 — 파일을 여는 곳은 **`_open_read` 한 함수**(열기 모드는 글자 `rb`)이고 나머지 함수는 이 함수를 거친다.
# 허용은 (파일, 함수) 단위이고 모드 검사도 그대로다(쓰기·덧붙이기·갱신 모드나 다른 함수의 `open` 은 걸린다 — 합성 소스로 시험한다). 이 서비스는 어떤 파일도 쓰지 않는다(`test_service_ocr_addon.py` 가 소스 모양도 본다).
READ_OPENS = {("own_posts.py", "_read_prefix"), ("ocr_addon.py", "_open_read")}
WRITE_CALLS = {"write_text", "write_bytes", "write", "unlink", "mkdir", "rmdir", "replace", "rename", "remove", "rmtree", "copy", "copy2", "copyfile", "copytree", "move", "touch", "open", "makedirs", "chmod"}
ENV_NAMES = {"CHANCEBLOG_DESKTOP_DATA", "CHANCEBLOG_LOCAL_REPO", "CHANCEBLOG_IMAGES_DIR", "CHANCEBLOG_PHOTO_DRAFTS_DIR", "CREW_SHORTS_DIR", "CHANCEBLOG_TELEGRAM_BOT_USERNAME", "LOCALAPPDATA", "XDG_DATA_HOME", "APPDATA", "USERPROFILE"}      # 뒤의 둘은 PCSEC1 M1 — 데이터 폴더가 사용자 프로필 안인지 문자열로 견주려고 위치만 읽는다(값을 쓰지 않는다); 앞의 것들은 로컬 요청 폴더 자리값(네트워크·외부 쓰기 아님). CHANCEBLOG_TELEGRAM_BOT_USERNAME 은 기대 텔레그램 봇 사용자 이름(공개 이름, 비밀값 아님) — 설정된 경우에만 발송 전 봇 이름을 확인한다(2027-01-03 밤샘 00:52)
OTHER_NAMES = {"VERSION", "O_BINARY", "GEMINI_TEST_MODEL", "INVALID_ARGUMENT", "FAILED_PRECONDITION", "PERMISSION_DENIED", "UNAUTHENTICATED", "NOT_FOUND", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "INTERNAL", "DEADLINE_EXCEEDED", "ABORTED", "ALREADY_EXISTS", "OUT_OF_RANGE", "UNIMPLEMENTED", "DATA_LOSS", "UNKNOWN", "CANCELLED", "SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "IMAGE_SAFETY", "RECITATION", "API_KEY_INVALID",
               # 아래는 환경 변수가 아니라 서비스 모듈이 `__all__`·상수 이름·결과 상태 글로 내보이는 대문자 이름이다(발행 파이프라인·네이버 초안·발행 이력 원장·이미지 요청 실패 기록·참고 글 후보 — D-1218·D-1220·D-1221·2027-01-03 밤샘 00:52 원장)
               "CHANNEL_FAMILY", "CHANNEL_LABEL", "CHANNEL_MODE", "MAX_DRAFT_ID", "SKIPPED_ALREADY_PUBLISHED", "SKIPPED_MESSAGE", "STATUS_SKIPPED", "TARGETS", "FAILED",
               "BLOG_KEYS", "TRANSPORT_METHOD", "MAX_KEYWORDS", "MAX_TOPIC_CHARS", "FAILURE_FILE", "MAX_FAILURES", "FILE_NAME", "SCHEMA", "STATUSES", "STATUS_FAILED", "STATUS_PUBLISHED"}  # 파일 이름 · 잠금 파일 열기 표시(os.O_BINARY) · 연결 시험 모델 상수 이름과 제공처 오류 이름 허용 목록(D-1179, 환경 변수가 아니다) · Gemini 응답의 안전 종료 사유 이름(D-1202)


def parse(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def calls_with_function(node, function=""):
    """(호출, 그 호출을 감싼 가장 안쪽 함수의 이름 — 함수 밖이면 '') 을 모두."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.Call):
            yield child, function
        yield from calls_with_function(child, child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else function)


def read_only_open(node, place):
    """허용된 (파일, 함수)의 내장 `open(경로, "rb")` — 모드가 글자 상수 'rb' 하나뿐이고 이름 붙은 인자가 없는 호출인가."""
    return (place in READ_OPENS and isinstance(node.func, ast.Name) and node.func.id == "open" and len(node.args) == 2 and not node.keywords
            and isinstance(node.args[1], ast.Constant) and node.args[1].value == "rb")


def write_violations(file_name, tree):
    """서비스 파일 하나(`file_name`)의 소스에서 정해진 (파일, 함수) 밖의 쓰기·지우기·열기 호출을 모은다."""
    found = []
    for node, function in calls_with_function(tree):
        name = node.func.attr if isinstance(node.func, ast.Attribute) else (node.func.id if isinstance(node.func, ast.Name) else "")
        full = ast.unparse(node.func)
        place = (file_name, function)
        where = f"{file_name}:{node.lineno} {function or '(함수 밖)'}"
        if name in WRITE_CALLS and name not in ("write", "open", "copy", "move", "replace", "remove") and name not in FILE_WRITERS.get(place, set()):
            found.append(f"{where}: {name}")
        if full in OS_CALLS and place not in OS_CALLS[full]:
            found.append(f"{where}: {full}")
        if name in ("makedirs", "rmtree", "copytree", "copyfile", "copy2") or (name == "open" and full not in ("Store.open", "os.open") and not read_only_open(node, place)):
            found.append(f"{where}: 파일을 직접 열거나 복사한다({full})")
    return found


def strings(tree):
    return [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]


class SourceRulesTest(unittest.TestCase):
    def test_the_service_package_is_found(self):
        self.assertGreaterEqual(len(FILES), 14)
        self.assertIn("pages_flow.py", [path.name for path in FILES])

    def test_no_error_is_swallowed_silently(self):
        for path in FILES:
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.ExceptHandler):
                    with self.subTest(file=path.name, line=node.lineno):
                        self.assertIsNotNone(node.type, "맨 except: 금지")
                        self.assertFalse(all(isinstance(item, ast.Pass) for item in node.body), "본문이 pass 뿐인 except 금지")

    def test_the_only_places_that_deliberately_suppress_an_error_are_the_known_two(self):
        found = []
        for path in FILES:
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "suppress":
                    found.append((path.name, ", ".join(ast.unparse(arg) for arg in node.args)))
        self.assertEqual(sorted(found), [("cli.py", "OSError, ValueError")], "오류를 일부러 삼키는 곳은 출력 방식을 바꾸는 것 하나뿐이다")

    def test_no_forbidden_modules_are_imported(self):
        for path in FILES:
            for node in ast.walk(parse(path)):
                names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else ([node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0 else [])
                for name in names:
                    with self.subTest(file=path.name, module=name):
                        if path.name == "liveness.py" and name.split(".")[0] == "ctypes":
                            continue                    # 프로세스가 살아 있는지 읽기만 하는 한 곳 — 아래 test_the_liveness_check_only_reads... 가 호출을 못 박는다
                        self.assertNotIn(name.split(".")[0], FORBIDDEN_IMPORTS)

    def test_the_liveness_check_only_reads_the_state_of_a_process_and_never_ends_or_signals_one(self):
        tree = parse(SERVICE / "liveness.py")
        kills, calls = [], set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = ast.unparse(node.func)
                calls.add(name)
                if name == "os.kill":
                    kills.append(node)
        self.assertEqual(len(kills), 1, "os.kill 은 한 곳(신호 0 — 있는지만 본다)뿐이다")
        self.assertEqual([ast.unparse(arg) for arg in kills[0].args], ["pid", "0"])
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_posix")
        self.assertTrue(any(node is kills[0] for node in ast.walk(function)), "os.kill 은 Windows 가 아닐 때만 부르는 함수 안에 있다(Windows 에서는 프로세스를 끝내 버린다)")
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "process_alive")
        self.assertIn("os.name == 'nt'", ast.unparse(main))
        words = {name.rsplit(".", 1)[-1] for name in calls}
        self.assertFalse(words & {"TerminateProcess", "TerminateJobObject", "DebugActiveProcess", "WriteProcessMemory", "CreateRemoteThread", "SetPriorityClass", "system", "popen", "Popen", "run"})
        self.assertLessEqual({name for name in words if name[:1].isupper()} - {"WinDLL", "DWORD", "BOOL", "HANDLE", "POINTER", "FILETIME", "OpenProcess", "GetExitCodeProcess", "GetProcessTimes", "CloseHandle",
                                                                                                  "GetComputerNameW"}, set(),
                             "읽기 전용 Windows 호출만 쓴다")
        text = (SERVICE / "liveness.py").read_text(encoding="utf-8")
        self.assertIn("_QUERY_LIMITED = 0x1000", text, "상태를 읽는 권한(PROCESS_QUERY_LIMITED_INFORMATION)만 연다")

    def test_the_only_git_commands_the_service_runs_itself_are_read_only(self):
        used = set()
        for path in FILES:
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "git" and len(node.args) >= 2 and isinstance(node.args[1], ast.List):
                    first = node.args[1].elts[0] if node.args[1].elts else None
                    self.assertIsInstance(first, ast.Constant, f"{path.name}:{node.lineno} git 명령은 글자 상수여야 한다")
                    used.add(first.value)
        self.assertTrue(used)
        self.assertLessEqual(used, READ_ONLY_GIT, f"읽기 전용이 아닌 git 명령: {used - READ_ONLY_GIT}")

    def test_the_only_doors_to_commit_push_and_undo_are_the_publish_functions_behind_the_confirmation(self):
        """backend 의 build_branch_commit·push_branch·discard(그리고 읽는 post_on_main·branch_on_remote)를 부르는 곳을 못 박는다 — 미리 보기·점검·명령줄 같은 곳이 몰래 부르면 여기서 걸린다."""
        callers = {}
        for path in FILES:
            tree = parse(path)
            for function in [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]:
                for node in ast.walk(function):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("build_branch_commit", "push_branch", "discard", "post_on_main", "branch_on_remote") and ast.unparse(node.func.value).endswith("backend"):
                        callers.setdefault(node.func.attr, set()).add((path.name, function.name))
        self.assertEqual(callers, {"build_branch_commit": {("pages_flow.py", "_branch_stage")}, "push_branch": {("pages_flow.py", "_branch_stage")}, "discard": {("pages_flow.py", "_undo_commit")},
                                   "post_on_main": {("pages_flow.py", "merge_check_pages")}, "branch_on_remote": {("pages_flow.py", "merge_check_pages")}})
        tree = parse(SERVICE / "pages_flow.py")
        users = {}
        for function in [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]:
            for node in ast.walk(function):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_branch_stage", "_undo_commit", "_record_built", "_record_branch_pushed", "_fail_after_refusal", "_record_merged"):
                    users.setdefault(node.func.id, set()).add(function.name)
        self.assertEqual(users, {"_branch_stage": {"run_pages_publish"}, "_undo_commit": {"cancel_pages_publish", "_cancel_unrecorded"}, "_record_built": {"_branch_stage"}, "_record_branch_pushed": {"_branch_stage"}, "_fail_after_refusal": {"_branch_stage"},
                                 "_record_merged": {"merge_check_pages"}})

    def test_every_write_to_the_repository_happens_inside_the_repo_lock_taken_after_the_post_lock_and_the_public_check_is_outside_it(self):
        tree = parse(SERVICE / "pages_flow.py")

        def named(function, name, kind):
            return [node for node in ast.walk(function) if isinstance(node, kind) and (
                (kind is ast.With and any(isinstance(item.context_expr, ast.Call) and ast.unparse(item.context_expr.func) == name for item in node.items))
                or (kind is ast.Call and ast.unparse(node.func).rsplit(".", 1)[-1] == name))]

        for function_name, writers in (("run_pages_publish", ("_branch_stage",)), ("merge_check_pages", ("_record_merged",)), ("cancel_pages_publish", ("_undo_commit", "_cancel_unrecorded", "_mark_failed"))):
            function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == function_name)
            outer = named(function, "publish_lock", ast.With)
            self.assertEqual(len(outer), 1, function_name)
            inner = named(outer[0], "_repo_section", ast.With)
            self.assertEqual(len(inner), 1, f"{function_name}: 글 잠금 안에서 저장소 잠금을 잡는다(순서 고정)")
            inside = {id(node) for node in ast.walk(inner[0])}
            for writer in writers:
                calls = named(function, writer, ast.Call)
                with self.subTest(function=function_name, writer=writer):
                    self.assertTrue(calls, f"{writer} 를 부르는 곳이 있어야 한다")
                    self.assertTrue(all(id(call) in inside for call in calls), f"{writer} 는 저장소 잠금 안에서만 부른다")
        run = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "run_pages_publish")
        inside = {id(node) for node in ast.walk(named(run, "_repo_section", ast.With)[0])}
        for waiting in ("_finish",):
            calls = named(run, waiting, ast.Call)
            self.assertTrue(calls)
            self.assertTrue(all(id(call) not in inside for call in calls), "공개 확인을 기다리는 동안에는 저장소 잠금을 쥐지 않는다")
        check = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "check_pages_deploy")
        self.assertEqual(named(check, "_repo_section", ast.With), [], "공개 확인은 저장소 잠금이 필요 없다")

    def test_the_external_write_gate_then_the_confirmation_are_the_first_two_things_the_publish_and_cancel_functions_do(self):
        """PCSEC1 H3: 외부 Write 관문(`capabilities.require_external_write`)이 맨 앞이다 — 꺼져 있으면 확인(`--yes`)이 있어도 아무것도 하지 않는다. 확인은 그다음(commit·push 앞의 유일한 확인 문)."""
        tree = parse(SERVICE / "pages_flow.py")
        for name in ("run_pages_publish", "cancel_pages_publish"):
            function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
            body = [node for node in function.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]      # 설명 글(docstring) 제외
            first, second = body[0], body[1]
            with self.subTest(function=name):
                self.assertTrue(isinstance(first, ast.Expr) and isinstance(first.value, ast.Call) and ast.unparse(first.value.func) == "capabilities.require_external_write", ast.unparse(first)[:80])
                self.assertTrue(isinstance(second, ast.Expr) and isinstance(second.value, ast.Call) and ast.unparse(second.value.func) == "require_confirmation", ast.unparse(second)[:80])
                names = [arg.arg for arg in function.args.kwonlyargs]
                self.assertIn("confirmed", names, "확인은 이름 붙은 인자다")
                self.assertIsNone(function.args.kw_defaults[names.index("confirmed")], "확인에는 기본값이 없다(빠뜨리면 TypeError)")

    def test_no_dangerous_git_wording_anywhere(self):
        pattern = re.compile(r"--force|force-with-lease|reset --hard|push -f|clean -f|rm -rf|--no-verify|filter-branch|--mirror", re.IGNORECASE)
        for path in FILES:
            with self.subTest(file=path.name):
                self.assertEqual([text for text in strings(parse(path)) if pattern.search(text)], [])

    def test_only_settings_and_the_publish_record_are_written_by_the_service_itself(self):
        for path in FILES:
            with self.subTest(file=path.name):
                self.assertEqual(write_violations(path.name, parse(path)), [], "서비스가 직접 파일을 쓰거나 지우거나 여는 곳은 설정(context)·발행 기록(journal)·잠금(lock)의 정해진 함수뿐이다")

    def test_the_write_rules_are_tied_to_functions_and_fire_on_a_new_write_anywhere_else(self):
        """같은 파일 안의 다른 함수에 새로 생긴 쓰기·`os.open`·`write_text` 도 걸린다(전에는 `context.py` 파일 전체가 허용이었다). 다른 파일의 `os.open`·`write_bytes`·내장 `open` 은 늘 막힌다."""
        cases = (
            ("context.py", "def other(p):\n    p.write_text('x')\n", True), ("context.py", "def write_json(p):\n    p.write_text('x')\n", True), ("context.py", "def other(p):\n    os.open(p, 0)\n", True),
            ("context.py", "def other(p):\n    p.mkdir()\n", True), ("context.py", "def other(p):\n    p.unlink()\n", True), ("context.py", "def other(a, b):\n    os.replace(a, b)\n", True),
            ("context.py", "def other(fd):\n    os.write(fd, b'')\n", True), ("context.py", "def other(fd):\n    os.fsync(fd)\n", True), ("context.py", "def other(a, b):\n    os.rename(a, b)\n", True),
            ("context.py", "def other(a):\n    os.remove(a)\n", True), ("context.py", "def other(p):\n    p.write_bytes(b'')\n", True), ("context.py", "def other(p):\n    open(p, 'w')\n", True),
            ("context.py", "def write_json(p):\n    p.mkdir()\n    p.unlink()\n    os.replace(p, p)\n", False), ("context.py", "def ensure(p):\n    p.mkdir()\n", False),
            ("context.py", "def _write_durably(p):\n    os.open(p, 0)\n    os.write(1, b'')\n    os.fsync(1)\n", False), ("context.py", "def keep_bad_copy(a, b):\n    os.replace(a, b)\n", False),
            ("lock.py", "def _create(p):\n    os.open(p, 0)\n    os.write(1, b'')\n", False), ("lock.py", "def other(p):\n    os.open(p, 0)\n", True), ("lock.py", "def _take_over(a, b):\n    os.replace(a, b)\n    os.link(a, b)\n", False),
            ("lock.py", "def _remove_file(p):\n    os.unlink(p)\n", False), ("lock.py", "def other(p):\n    os.unlink(p)\n", True), ("journal.py", "def remove(p):\n    p.unlink()\n", False),
            ("journal.py", "def other(p):\n    p.unlink()\n", True), ("pages_flow.py", "def f(p):\n    os.open(p, 0)\n", True), ("pages_flow.py", "def f(p):\n    p.write_bytes(b'')\n", True),
            ("pages_flow.py", "def f(p):\n    open(p)\n", True), ("cli.py", "def f(p):\n    shutil.rmtree(p)\n", True), ("cli.py", "def f(p):\n    shutil.copytree(p, p)\n", True),
            ("projects.py", "def f(s):\n    Store.open(s)\n", False), ("projects.py", "def f(p):\n    p.read_text()\n    p.stat()\n", False),
            ("own_posts.py", "def _read_prefix(p):\n    open(p, 'rb')\n", False), ("own_posts.py", "def _read_prefix(p):\n    open(p, 'wb')\n", True), ("own_posts.py", "def _read_prefix(p):\n    open(p, 'rb+')\n", True),
            ("own_posts.py", "def _read_prefix(p):\n    open(p)\n", True), ("own_posts.py", "def _read_prefix(p):\n    open(p, mode='rb')\n", True), ("own_posts.py", "def _read_prefix(p):\n    open(p, 'rb', 0)\n", True),
            ("own_posts.py", "def _read_prefix(p):\n    p.open('rb')\n", True), ("own_posts.py", "def _read_prefix(p):\n    os.open(p, 0)\n", True), ("own_posts.py", "def other(p):\n    open(p, 'rb')\n", True),
            ("projects.py", "def _read_prefix(p):\n    open(p, 'rb')\n", True), ("cli.py", "def _read_prefix(p):\n    open(p, 'rb')\n", True), ("own_posts.py", "def _read_prefix(p):\n    open(p, 'rb')\n    p.write_bytes(b'')\n", True),
            ("own_posts.py", "def _read_prefix(p, f):\n    open(p, 'rb', opener=f)\n", True), ("own_posts.py", "def _read_prefix(p):\n    io.open(p, 'rb')\n", True),
            # 글자 읽기 추가 도구 확인(결정 D-512) — `_open_read` 의 `rb` 한 줄만 되고, 쓰기 모드·다른 함수·다른 파일·이름 붙은 인자는 걸린다
            ("ocr_addon.py", "def _open_read(p):\n    return open(p, 'rb')\n", False),
            ("ocr_addon.py", "def _open_read(p):\n    return open(p, 'wb')\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    return open(p, 'ab')\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    return open(p, 'rb+')\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    return open(p)\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    return open(p, mode='rb')\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    return io.open(p, 'rb')\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    return p.open('rb')\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    return os.open(p, 0)\n", True),
            ("ocr_addon.py", "def verify(p):\n    return open(p, 'rb')\n", True),
            ("ocr_addon.py", "def _sha256(p):\n    open(p, 'rb')\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    p.write_bytes(b'')\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    p.unlink()\n", True),
            ("ocr_addon.py", "def _open_read(p):\n    shutil.copyfile(p, p)\n", True),
            ("projects.py", "def _open_read(p):\n    return open(p, 'rb')\n", True),
            ("cli.py", "def _open_read(p):\n    return open(p, 'rb')\n", True),
        )
        for file_name, source, violated in cases:
            with self.subTest(file=file_name, source=source.replace("\n", " ; ")[:60]):
                self.assertEqual(bool(write_violations(file_name, ast.parse(source))), violated, source)

    def test_the_read_only_open_allowance_is_exactly_the_two_known_functions(self):
        """읽기 전용 열기 허용(`READ_OPENS`)을 몰래 넓히면(함수를 하나 더 넣는 것 등) 여기서 걸린다 — 허용은 `own_posts.py` 의 `_read_prefix` 와 `ocr_addon.py` 의 `_open_read`(결정 D-512 — 글자 읽기 추가 도구를 해시로 확인하려고 읽기만 한다) 둘뿐이다
        (독립 검증의 변이 S07, OWNFIX D4 — 예전에는 `_read_prefix` 하나였다. 하나 늘린 것이 T3 허용 +1 이고 모드 검사는 그대로다)."""
        self.assertEqual(READ_OPENS, {("own_posts.py", "_read_prefix"), ("ocr_addon.py", "_open_read")})
        function = next(node for node in parse(SERVICE / "ocr_addon.py").body if isinstance(node, ast.FunctionDef) and node.name == "_open_read")
        body = [node for node in function.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
        self.assertEqual([ast.unparse(node) for node in body], ["return open(path, 'rb')"], "`_open_read` 는 읽기 전용으로 여는 한 줄뿐이다")

    def test_only_the_known_environment_variables_are_named_and_no_secret_words_appear(self):
        secret_words = re.compile(r"(?i)\b(api[_ -]?key|secret|token|passw(?:or)?d|credential)s?\b")
        constants_allowed = set(CATALOG) | ENV_NAMES | OTHER_NAMES
        for path in FILES:
            tree = parse(path)
            for text in strings(tree):
                with self.subTest(file=path.name, text=text[:30]):
                    self.assertIsNone(secret_words.search(text), "서비스 코드는 키·토큰을 다루지 않는다")
                    if re.fullmatch(r"[A-Z][A-Z0-9_]{5,}", text):
                        self.assertIn(text, constants_allowed, "읽는 환경 변수는 위치를 정하는 것뿐이다 — 새 대문자 이름은 오류 코드이거나 허용 목록에 있어야 한다")
        env_reads = []
        for path in FILES:
            for node in ast.walk(parse(path)):
                if isinstance(node, ast.Attribute) and node.attr in ("environ", "getenv"):
                    env_reads.append(path.name)
        self.assertEqual(sorted(set(env_reads)), ["context.py"], "환경 변수는 context.py 한 곳에서만 읽는다")

    def test_every_error_code_the_service_raises_is_in_the_catalog_and_renders(self):
        pattern = re.compile(r'AppError\(\s*"([A-Z][A-Z0-9_]+)"')
        codes = {code for path in FILES for code in pattern.findall(path.read_text(encoding="utf-8"))}
        self.assertTrue({"CONFIRMATION_REQUIRED", "SETTINGS_INVALID", "DATA_DIR_UNSAFE", "NAVER_PROFILE_MISSING"} <= codes)
        for code in sorted(codes):
            with self.subTest(code=code):
                self.assertIn(code, CATALOG)
        self.assertIn("CORE_CODE_MISMATCH", CATALOG)
        self.assertIn("PUBLISH_CANCELLED", CATALOG)
        for code in ("CONFIRMATION_REQUIRED", "SETTINGS_INVALID", "DATA_DIR_UNSAFE", "NAVER_PROFILE_MISSING", "CORE_CODE_MISMATCH", "PUBLISH_CANCELLED"):
            info = CATALOG[code]
            self.assertTrue(info.message and info.action, code)


class NoLocalPathLeakTest(unittest.TestCase):
    def test_the_commit_title_and_the_post_text_never_contain_a_path_of_this_pc(self):
        with tempfile.TemporaryDirectory() as tmp:
            backend = ss.FakeBackend()
            ctx = ss.make_ctx(tmp, backend=backend)
            project_id = ss.make_approved(ctx)
            pages_flow.run_pages_publish(ctx, project_id, confirmed=True)
            commit = next(call for call in backend.calls if call[0] == "build_branch_commit")
            for text in (commit[1], commit[2], commit[3]):
                self.assertNotIn(str(tmp), text)
                self.assertNotIn(str(tmp).replace("\\", "/"), text)
                self.assertNotIn(str(ctx.workspace.root), text)
            self.assertNotRegex(commit[3], r"(?i)[a-z]:[\\/]+users[\\/]")

    def test_a_post_that_would_carry_such_a_path_is_stopped_before_the_commit(self):
        """데이터 폴더·연결한 저장소 폴더(이 PC 마다 다른 정확한 경로)와 Windows 사용자 폴더 모양 — 어느 운영체제에서 돌려도 같은 결과여야 한다."""
        with tempfile.TemporaryDirectory() as tmp:
            backend = ss.FakeBackend()
            ctx = ss.make_ctx(tmp, backend=backend)
            leaks = {"데이터 폴더": str(ctx.workspace.root), "연결한 저장소 폴더": str(ctx.repo_path()), "Windows 사용자 폴더": r"C:\Users\운영자\Desktop\원고.md"}
            for name, leak in leaks.items():
                with self.subTest(leak=name):
                    view = ss.projects.new_project(ctx, f"경로가 든 글 {name}", ss.ko_text(extra=f"위치는 {leak} 입니다."))
                    ss.review.request_review(ctx, view.project_id, "github_pages", pages=ss.KO_PARAMS)
                    self.assertEqual(ss.code_of(ss.review.grant_approval, ctx, view.project_id, "github_pages").code, "CHECK_FAILED")
                    self.assertEqual(ss.status_of(ctx, view.project_id), "REVIEW_REQUIRED")
            self.assertEqual(backend.count("build_branch_commit"), 0)


# 저장한 초안(LOCALSAVE, D-361) — 글 보관함(`Store`)의 `drafts` 표에 초안을 쓰거나 지우는 서비스 함수는 **둘뿐**이다. 새 쓰기 함수가 생기면 아래 허용 목록에 (파일, 함수)와 이유 한 줄을 더해야 한다(몰래 늘면 걸린다).
STORE_DRAFT_WRITERS = {
    ("draft_store.py", "save_draft"): "사용자가 `저장`(Ctrl+S)을 눌렀을 때 — 저장 직전 키·토큰 모양 검사(`security/scan.py`)를 통과한 글만, `Store.update_draft` 한 트랜잭션으로(읽기·확인·쓰기가 한 쓰기 잠금 안 — D-369, 건너뛰는 인자 없음)",
    ("draft_store.py", "delete_draft"): "사용자가 저장한 초안의 `지우기` 확인창에서 `지우기` 를 눌렀을 때 — 지우기 직전 사본(`backups/before-delete`)을 먼저 만들고, 확인(`confirmed=True`)이 없으면 아무것도 하지 않는다",
    ("publish_pipeline.py", "_default_adapter"): "자동 발행 파이프라인이 기존 발행 흐름을 부르는 자리 — 여기서 부르는 `naver_draft.save_draft` 는 네이버 임시저장 흐름(원격), `blogger_flow.save_blogger_draft` 는 Blogger 초안 흐름(원격)이고 글 보관함의 초안 표(drafts)를 쓰는 함수가 아니다(이름만 같다)",
}


class StoreDraftWritersTest(unittest.TestCase):
    def test_only_the_two_known_service_functions_write_or_delete_drafts_in_the_store(self):
        found = {}
        for path in FILES:
            for function in [node for node in ast.walk(parse(path)) if isinstance(node, ast.FunctionDef)]:
                for node in ast.walk(function):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("save_draft", "update_draft", "discard_draft"):
                        found.setdefault((path.name, function.name), set()).add(node.func.attr)
        self.assertEqual(sorted(found), sorted(STORE_DRAFT_WRITERS), "초안을 쓰는 서비스 함수가 허용 목록과 다르다 — 새 함수는 이유와 함께 목록에 더한다")
        self.assertEqual(found[("draft_store.py", "save_draft")], {"update_draft"}, "저장은 `Store.save_draft`(읽고 따로 쓰는 틈이 있다)가 아니라 한 트랜잭션인 `update_draft` 로만 쓴다")
        self.assertEqual(found[("draft_store.py", "delete_draft")], {"discard_draft"})
        self.assertTrue(all(reason.strip() for reason in STORE_DRAFT_WRITERS.values()))

    def test_the_two_writers_are_the_only_functions_that_reach_the_store_for_a_draft_and_the_delete_asks_first(self):
        tree = parse(SERVICE / "draft_store.py")
        delete = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "delete_draft")
        body = [node for node in delete.body if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))]
        first = body[0]
        self.assertTrue(isinstance(first, ast.Expr) and isinstance(first.value, ast.Call) and ast.unparse(first.value.func) == "require_confirmation", "지우기는 확인부터 한다")
        names = [arg.arg for arg in delete.args.kwonlyargs]
        self.assertIn("confirmed", names)
        self.assertIsNone(delete.args.kw_defaults[names.index("confirmed")], "확인에는 기본값이 없다(빠뜨리면 TypeError)")


NL = chr(10)                                     # 합성 소스의 줄바꿈(시험 소스에 백슬래시 글자를 쓰지 않으려고)
# 글자 읽기 어댑터(`ui/ocr_adapter.py`, 결정 D-512, 설계 3-10 (7))가 파일 시스템을 건드리는 곳 — **함수 이름 -> 그 함수에서 불러도 되는 이름**. 어댑터가 하는 파일 일은 작업자 전용 임시 폴더를 만들고(`_launch` 의 `mkdtemp`) 끝나면 지우는 것(`_remove_temp` 의 `rmtree`)뿐이다.
# 이유: 작업자의 `TEMP`·`TMP` 를 사용자의 임시 폴더에서 떼어 빈 폴더로 주려는 것이고(설계 3-6 의 1겹) 어댑터는 사진·결과를 파일로 쓰지 않는다. 그 밖의 파일 열기·쓰기·지우기·옮기기는 허용하지 않는다(서비스 쪽 `FILE_WRITERS`·`READ_OPENS` 와 같은 방식으로 (함수) 단위로 못박는다 — 예전에는 이 파일이 아무 시험에도 걸리지 않았다).
ADAPTER_FILE_USE = {"_launch": {"mkdtemp"}, "_remove_temp": {"rmtree"}}
ADAPTER_FILE_NAMES = WRITE_CALLS | {"mkdtemp", "mkstemp", "NamedTemporaryFile", "TemporaryDirectory", "TemporaryFile", "SpooledTemporaryFile", "symlink", "link", "truncate", "fdopen", "read_text", "read_bytes", "listdir", "scandir", "walk", "glob", "rglob", "iterdir", "FileIO"}


def adapter_violations(tree):
    """어댑터 소스에서 허용 밖의 파일 시스템 호출을 모은다 — 작업자의 표준 입력(파이프)에 쓰는 `...stdin.write` 는 파일이 아니라서 빼고, 나머지는 (함수, 이름) 이 `ADAPTER_FILE_USE` 에 없으면 걸린다."""
    found = []
    for node, function in calls_with_function(tree):
        name = node.func.attr if isinstance(node.func, ast.Attribute) else (node.func.id if isinstance(node.func, ast.Name) else "")
        full = ast.unparse(node.func)
        if name == "write" and full.endswith("stdin.write"):
            continue
        if name in ADAPTER_FILE_NAMES and name not in ADAPTER_FILE_USE.get(function, set()):
            found.append(f"{node.lineno} {function or '(함수 밖)'}: {full}")
    return found


class OcrAdapterFileUseTest(unittest.TestCase):
    ADAPTER = ss.ROOT / "src" / "chanceblog_desktop" / "ui" / "ocr_adapter.py"

    def test_the_adapter_touches_the_file_system_only_to_make_and_remove_its_own_temp_folder(self):
        self.assertEqual(adapter_violations(parse(self.ADAPTER)), [], "어댑터가 파일을 열거나 쓰거나 지우는 곳은 임시 폴더를 만드는 `_launch` 와 지우는 `_remove_temp` 뿐이다")

    def test_the_two_allowed_calls_really_exist_where_the_list_says(self):
        """허용 목록이 빈 약속이 되지 않게 — 허용한 호출이 그 함수에 실제로 있다."""
        seen = {}
        for node, function in calls_with_function(parse(self.ADAPTER)):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else ""
            if name in ("mkdtemp", "rmtree"):
                seen.setdefault(function, set()).add(name)
        self.assertEqual(seen, ADAPTER_FILE_USE)

    def test_the_rule_fires_on_a_new_file_use_anywhere_else(self):
        cases = (
            ("def _launch(p):" + NL + "    tempfile.mkdtemp()" + NL, False), ("def _remove_temp(p):" + NL + "    shutil.rmtree(p)" + NL, False),
            ("def _launch(p):" + NL + "    shutil.rmtree(p)" + NL, True), ("def _remove_temp(p):" + NL + "    tempfile.mkdtemp()" + NL, True), ("def other(p):" + NL + "    tempfile.mkdtemp()" + NL, True),
            ("def other(p):" + NL + "    shutil.rmtree(p)" + NL, True), ("def other(p):" + NL + "    open(p, 'rb')" + NL, True), ("def _launch(p):" + NL + "    open(p, 'wb')" + NL, True),
            ("def other(p):" + NL + "    p.write_text('x')" + NL, True), ("def other(p):" + NL + "    p.write_bytes(b'')" + NL, True), ("def other(p):" + NL + "    p.unlink()" + NL, True),
            ("def other(p):" + NL + "    p.mkdir()" + NL, True), ("def other(p):" + NL + "    os.remove(p)" + NL, True), ("def other(p):" + NL + "    os.replace(p, p)" + NL, True),
            ("def other(p):" + NL + "    tempfile.NamedTemporaryFile()" + NL, True), ("def other(p):" + NL + "    tempfile.mkstemp()" + NL, True), ("def other(p):" + NL + "    tempfile.TemporaryDirectory()" + NL, True),
            ("def other(p):" + NL + "    os.fdopen(1, 'w')" + NL, True), ("def other(p):" + NL + "    shutil.copyfile(p, p)" + NL, True), ("def other(p):" + NL + "    p.read_text()" + NL, True),
            ("def other(p):" + NL + "    os.listdir(p)" + NL, True), ("def other(p):" + NL + "    os.walk(p)" + NL, True), ("def other(p):" + NL + "    io.FileIO(p)" + NL, True),
            ("def other(p):" + NL + "    self.process.stdin.write(b'x')" + NL, False), ("def other(p):" + NL + "    process.stdin.write(b'x')" + NL, False), ("def other(p):" + NL + "    handle.write(b'x')" + NL, True),
            ("def other(p):" + NL + "    sys.stdout.write('x')" + NL, True), ("def other(p):" + NL + "    p.stdout.write(b'x')" + NL, True),
        )
        for source, violated in cases:
            with self.subTest(source=source.replace(NL, " ; ")[:70]):
                self.assertEqual(bool(adapter_violations(ast.parse(source))), violated, source)

    def test_the_allowance_is_pinned_to_exactly_two_functions(self):
        self.assertEqual(ADAPTER_FILE_USE, {"_launch": {"mkdtemp"}, "_remove_temp": {"rmtree"}})


def setUpModule():
    ss.external_write_on()                                   # 이 시험은 게시 흐름을 쓴다 — 외부 Write 관문을 임시로만 연다(소스 상수는 False — PCSEC1 H3)


def tearDownModule():
    ss.external_write_off()


if __name__ == "__main__":
    unittest.main()
