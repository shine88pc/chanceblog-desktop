"""AI 글쓰기 길 설정 값 넷 저장 시험(말투 프로필 번호는 D-1173) — `service/assist_prefs.py` (AI-1c, 결정 D-1130 이후). 접속·Qt 없음 — 임시 데이터 폴더만 쓴다.

지키는 것:
  · 파일은 `assist_prefs.json` 하나이고 모양이 판 2 `{schema, on, mode, ask, tone_profile}` 뿐이고 판 1 파일도 읽는다. 설정 파일(`settings.json`)은 건드리지 않는다(칸을 더하면 옛 앱이 깨짐으로 읽는다).
  · 읽기는 실패 닫힘 — 없음·깨짐·너무 큼·모양 틀림·새 판은 기본값 셋, 칸 하나가 틀리면 그 칸만 기본값, 읽기가 파일을 고치지 않는다(변조 표).
  · 쓰기는 먼저 읽고 바뀐 칸만 갈아 끼우며 원자적이다 — 쓰다 끊기면 옛 파일이 남고 임시 파일이 남지 않는다. 같은 값은 쓰지 않는다. 새 판·깨진 옛 파일은 `.bak` 으로 옮겨 둔다(다운그레이드).
  · 새 값이 맞지 않으면 저장하지 않고 종류뿐인 예외를 낸다 — 프롬프트의 비밀 모양(전각 포함)·300자 초과·모르는 방식·글 아님. 원문은 예외 글·`repr`·파일 이름 어디에도 없다.
  · 소스는 `ui`·`assist`·`content` 를 가져오지 않고 상수가 쓰는 쪽(`assist/request.MAX_ASK_CHARS`·`content/quality.MODES`)과 같으며, `Workspace` 에 새 칸이 없고 백업에 담기지 않는다(알려진 한계).
모든 글은 지어낸 예시다.
"""
import ast
import errno
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import quality_samples as S

from chanceblog_desktop.assist import request
from chanceblog_desktop.content import quality
from chanceblog_desktop.errors import AppError
from chanceblog_desktop.service import assist_prefs as ap
from chanceblog_desktop.service import context

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src" / "chanceblog_desktop" / "service" / "assist_prefs.py"
CANARY = S.CANARY_USER


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = ap.prefs_path(self.root)

    def put(self, data):
        """파일 내용을 바이트 그대로 둔다(윈도의 줄바꿈 바꿔 쓰기에 흔들리지 않게) — 글·바이트·JSON 으로 만들 값을 받는다."""
        raw = data if isinstance(data, bytes) else (data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)).encode("utf-8")
        self.path.write_bytes(raw)

    def stored(self, **changes):
        base = {"schema": 1, "on": True, "mode": "length", "ask": "소제목을 더 늘려 주세요"}
        base.update(changes)
        return base

    def files(self):
        return sorted(item.name for item in self.root.iterdir())


class DefaultsTest(Base):
    def test_no_file_means_the_defaults_and_reading_creates_nothing(self):
        self.assertEqual(ap.read(self.path), ap.Prefs(False, "auto", ""))
        self.assertEqual(ap.read(self.path), ap.DEFAULTS)
        self.assertEqual(self.files(), [])

    def test_the_path_is_one_file_in_the_data_folder_and_workspace_has_no_new_member(self):
        self.assertEqual(self.path, self.root / "assist_prefs.json")
        self.assertEqual(ap.prefs_path(context.Workspace(self.root)), self.path)
        self.assertEqual(ap.prefs_path(str(self.root)), self.path)
        members = {name for name in dir(context.Workspace) if not name.startswith("_")}
        self.assertFalse(any("assist" in name or "prefs" in name for name in members))

    def test_the_constants_match_the_sides_that_decide_them(self):
        self.assertEqual(ap.MAX_ASK_CHARS, request.MAX_ASK_CHARS)
        self.assertEqual(ap.MODES, tuple(quality.MODES))
        self.assertEqual(ap.DEFAULT_MODE, quality.MODE_AUTO)
        self.assertEqual(ap.SCHEMA, 2)   # 의도적 갱신(D-1173): 말투 프로필 번호 칸을 더해 판 2(판 1 파일도 읽는다)
        self.assertEqual(ap.KEYS, {"schema", "on", "mode", "ask", "tone_profile"})

    def test_the_decided_defaults(self):
        self.assertFalse(ap.DEFAULTS.on)
        self.assertEqual((ap.DEFAULTS.mode, ap.DEFAULTS.ask), ("auto", ""))


class RoundTripTest(Base):
    def test_every_value_comes_back_as_saved_and_the_file_has_exactly_the_five_keys(self):   # 의도적 갱신(D-1173): 다섯 칸
        for on, mode, ask in ((True, "length", "소제목을 더 늘려 주세요"), (False, "title", ""), (True, "structure", "여러 줄\n프롬프트\n둘째 줄"), (True, "intro", "가" * 300), (False, "auto", "탭\t과 따옴표 \" ' 와 역슬래시 \\")):
            saved = ap.save(self.path, on=on, mode=mode, ask=ask)
            self.assertEqual(saved, ap.Prefs(on, mode, ask))
            self.assertEqual(ap.read(self.path), saved)
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.assertEqual(set(data), {"schema", "on", "mode", "ask", "tone_profile"})
            self.assertEqual(data, {"schema": 2, "on": on, "mode": mode, "ask": ask, "tone_profile": ""})
        self.assertEqual(self.files(), ["assist_prefs.json"])               # 임시 파일이 남지 않는다

    def test_a_value_not_given_keeps_what_is_stored(self):
        ap.save(self.path, on=True, mode="intro", ask="앞 문단을 다시 써 주세요")
        ap.save(self.path, on=False)
        self.assertEqual(ap.read(self.path), ap.Prefs(False, "intro", "앞 문단을 다시 써 주세요"))
        ap.save(self.path, mode="title")
        self.assertEqual(ap.read(self.path), ap.Prefs(False, "title", "앞 문단을 다시 써 주세요"))
        ap.save(self.path, ask="")
        self.assertEqual(ap.read(self.path), ap.Prefs(False, "title", ""))

    def test_saving_from_a_missing_file_fills_the_other_values_with_the_defaults(self):
        self.assertEqual(ap.save(self.path, on=True), ap.Prefs(True, "auto", ""))
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"schema": 2, "on": True, "mode": "auto", "ask": "", "tone_profile": ""})

    def test_the_same_value_again_does_not_write_the_file(self):
        ap.save(self.path, on=True, mode="length", ask="같은 값")
        with mock.patch.object(ap, "write_json", wraps=ap.write_json) as writer:
            ap.save(self.path, on=True)
            ap.save(self.path, mode="length", ask="같은 값")
            ap.save(self.path)
            self.assertEqual(writer.call_count, 0)
            ap.save(self.path, ask="다른 값")
            self.assertEqual(writer.call_count, 1)

    def test_the_settings_file_is_never_touched(self):
        settings = self.root / "settings.json"
        settings.write_text(json.dumps({"schema": 1, "repo_path": "", "naver_profiles": {}}), encoding="utf-8")
        before = settings.read_bytes()
        ap.save(self.path, on=True, mode="title", ask="저장")
        ap.read(self.path)
        self.assertEqual(settings.read_bytes(), before)
        self.assertEqual(context.Settings(settings).repo_path(), "")                    # 옛 앱이 설정을 그대로 읽는다


class TamperTest(Base):
    def snapshot(self):
        return {item.name: item.read_bytes() for item in self.root.iterdir() if item.is_file()}

    def test_unreadable_or_misshaped_files_read_as_the_defaults_and_stay_as_they_are(self):
        bad = {
            "empty": "", "spaces": "   \n", "not_json": "이건 JSON 이 아니다", "truncated": '{"schema": 1, "on": tr', "list": "[1, 2]", "string": '"가"', "number": "3", "null": "null",
            "missing_key": json.dumps({"schema": 1, "on": True, "mode": "length"}), "extra_key": json.dumps(self.stored(extra=1)), "other_key": json.dumps({"schema": 1, "enabled": True, "mode": "auto", "ask": ""}),
            "schema_zero": json.dumps(self.stored(schema=0)), "schema_two": json.dumps(self.stored(schema=2)), "schema_text": json.dumps(self.stored(schema="1")), "schema_bool": json.dumps(self.stored(schema=True)),
            "schema_float": json.dumps(self.stored(schema=1.0)), "schema_null": json.dumps(self.stored(schema=None)), "bom": "﻿" + json.dumps(self.stored()), "deep": "[" * 5000,
            "garbage_bytes": b"\xff\xfe\x00\x01\x80\x81", "nul": json.dumps(self.stored()) + "\x00", "huge": json.dumps(self.stored(ask="가" * (ap.MAX_FILE_BYTES + 10))),
        }
        for name, content in bad.items():
            with self.subTest(case=name):
                self.put(content)
                before = self.snapshot()
                self.assertEqual(ap.read(self.path), ap.DEFAULTS)
                self.assertEqual(self.snapshot(), before)                                          # 읽기는 파일을 고치지 않고 `.bak` 도 만들지 않는다

    def test_a_directory_in_the_place_of_the_file_reads_as_the_defaults(self):
        self.path.mkdir()
        self.assertEqual(ap.read(self.path), ap.DEFAULTS)

    def test_the_size_limit_is_exact_a_valid_file_at_the_limit_is_read_and_one_byte_over_is_not(self):
        """크기 한도 경계(변이 점검이 찾은 틈 — 한도 검사를 빼도 '잘려서 깨지는' 큰 파일은 기본값이라 걸리지 않았다): 읽기는 먼저 파일 크기를 보아 한도를 넘으면 열지 않는다(의도적 갱신, AI-1c WIP 10: 이전에는 한도 + 1 바이트까지만 읽었다 — 내장 `open` 을 서비스 안전 시험이 두 곳에만 허락해 크기 검사로 바꿨다. 한도를 넘는지 보는 결과는 같다).
        모양이 맞는 JSON 뒤에 공백을 채워 한도 정확히·한 바이트 넘게·훨씬 넘게 만든 파일로 본다 — 넘으면 잘려도 파싱되는 파일이라서 한도 검사가 있어야만 기본값이 된다."""
        body = json.dumps(self.stored(), ensure_ascii=False).encode("utf-8")
        stored = ap.Prefs(True, "length", "소제목을 더 늘려 주세요")
        for size, expected in ((ap.MAX_FILE_BYTES, stored), (ap.MAX_FILE_BYTES + 1, ap.DEFAULTS), (ap.MAX_FILE_BYTES + 500, ap.DEFAULTS)):
            with self.subTest(size=size):
                self.put(body + b" " * (size - len(body)))
                before = self.snapshot()
                with mock.patch.object(ap.own_posts, "_read_prefix", autospec=True, side_effect=ap.own_posts._read_prefix) as spy:
                    self.assertEqual(ap.read(self.path), expected)
                self.assertEqual(spy.call_count, 1 if size <= ap.MAX_FILE_BYTES else 0, "한도를 넘는 파일은 읽지 않는다 — 크기만 보고 돌아선다(WIP 10 의 크기 검사 — WIP 12 에서 읽기 길은 서비스 안전 시험이 허락한 `own_posts._read_prefix` 로 바꿨고 이 단언은 그대로다)")
                if size <= ap.MAX_FILE_BYTES:
                    self.assertEqual(spy.call_args.args[1], ap.MAX_FILE_BYTES + 1, "읽을 때는 한도 + 1 바이트까지만 읽겠다고 부른다(메모리 상한)")
                self.assertEqual(self.snapshot(), before, "읽기는 파일을 고치지 않는다")

    def test_a_file_that_grew_between_the_size_check_and_the_read_is_not_taken(self):
        """읽기는 크기를 먼저 보지만(한도를 넘는 파일은 열지도 않는다) 크기를 본 뒤 읽는 사이에 커진 파일도 받지 않는다 — 읽은 글이 한도를 넘으면 기본값이다(크기 검사와 읽은 뒤 검사는 따로 걸린다).
        (의도적 갱신, WIP 12 — 독립 검증 S 의 F-S6) 크기 검사는 작은 값을 보게 하고 디스크의 파일은 한도의 아홉 배쯤으로 두어 '크기를 본 뒤 커진 파일' 을 흉내 낸다 — 읽기는 한도 + 1 바이트에서 멈추고(통째로 읽지 않는다) 그 길이로 거절한다."""
        body = json.dumps(self.stored(), ensure_ascii=False).encode("utf-8")
        grown = body + b" " * (ap.MAX_FILE_BYTES * 8)                                       # 크기를 본 뒤 한도의 아홉 배쯤으로 커진 파일 — 크기 검사는 작은 값을 보았고 읽기는 큰 파일을 만난다
        self.put(grown)
        real = self.path.stat()
        small = os.stat_result((real.st_mode, real.st_ino, real.st_dev, real.st_nlink, real.st_uid, real.st_gid, len(body), 0, 0, 0))      # 크기만 작게 보인 같은 파일(번호는 그대로 — 같은 파일 확인은 통과한다)
        returned = []
        real_read = ap.own_posts._read_prefix

        def recording(*args):
            outcome = real_read(*args)
            returned.append(outcome)
            return outcome

        with mock.patch.object(ap.Path, "stat", return_value=small), mock.patch.object(ap.own_posts, "_read_prefix", side_effect=recording) as spy:
            self.assertEqual(ap.read(self.path), ap.DEFAULTS)
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(spy.call_args.args[1], ap.MAX_FILE_BYTES + 1, "한도 + 1 바이트까지만 읽겠다고 부른다")
        self.assertEqual(len(returned[0][0]), ap.MAX_FILE_BYTES + 1, "큰 파일을 통째로 읽지 않는다 — 한도 + 1 바이트에서 멈춘다(독립 검증 S 의 F-S6: 이전 `read_bytes()` 는 읽은 뒤에야 거절했다)")
        self.put(body)
        self.assertEqual(ap.read(self.path), ap.Prefs(True, "length", "소제목을 더 늘려 주세요"))        # 파일이 한도 안쪽이면 같은 길로 멀쩡히 읽힌다

    def test_one_wrong_value_falls_back_alone_and_the_others_stay(self):
        cases = (
            (self.stored(on="true"), ap.Prefs(False, "length", "소제목을 더 늘려 주세요")), (self.stored(on=1), ap.Prefs(False, "length", "소제목을 더 늘려 주세요")),
            (self.stored(on=None), ap.Prefs(False, "length", "소제목을 더 늘려 주세요")),
            (self.stored(mode="other"), ap.Prefs(True, "auto", "소제목을 더 늘려 주세요")), (self.stored(mode=3), ap.Prefs(True, "auto", "소제목을 더 늘려 주세요")),
            (self.stored(mode="Length"), ap.Prefs(True, "auto", "소제목을 더 늘려 주세요")), (self.stored(mode=["length"]), ap.Prefs(True, "auto", "소제목을 더 늘려 주세요")),
            (self.stored(mode="length "), ap.Prefs(True, "auto", "소제목을 더 늘려 주세요")),
            (self.stored(ask=5), ap.Prefs(True, "length", "")), (self.stored(ask=None), ap.Prefs(True, "length", "")), (self.stored(ask=["가"]), ap.Prefs(True, "length", "")),
            (self.stored(ask="가" * 301), ap.Prefs(True, "length", "")), (self.stored(ask="가" * 300), ap.Prefs(True, "length", "가" * 300)),
            (self.stored(on="x", mode="y", ask=7), ap.DEFAULTS),
        )
        for data, expected in cases:
            with self.subTest(data=json.dumps(data, ensure_ascii=False)[:60]):
                self.put(data)
                before = self.snapshot()
                self.assertEqual(ap.read(self.path), expected)
                self.assertEqual(self.snapshot(), before)

    def test_a_secret_shaped_prompt_in_the_file_is_dropped_alone_and_never_comes_back(self):
        shapes = (S.fake_token(), "참고 " + S.fake_token(), S.fake_aws_key(), S.fake_named_secret(), "토큰 " + "Ab3" * 12, S.fake_token().translate({ord(c): ord(c) + 0xFEE0 for c in "ghpAb3"}))
        for secret in shapes:
            with self.subTest(shape=secret[:6]):
                self.put(self.stored(ask=secret))
                self.assertEqual(ap.read(self.path), ap.Prefs(True, "length", ""))

    def test_the_stored_values_never_leak_into_the_repr_of_the_result(self):
        self.put(self.stored(ask=CANARY))
        self.assertNotIn("카나리아", repr(ap.read(self.path)))
        self.assertNotIn("카나리아", str(ap.read(self.path)))
        self.assertIn("ask_chars=", repr(ap.read(self.path)))


class DowngradeTest(Base):
    def test_a_file_a_newer_app_wrote_is_read_as_the_defaults_and_kept_as_bak_when_this_app_saves(self):
        newer = {"schema": 3, "on": True, "mode": "length", "ask": "새 앱의 값", "future": {"x": 1}}   # 의도적 갱신(D-1173): 지금 판은 2라 새 판은 3
        self.put(newer)
        self.assertEqual(ap.read(self.path), ap.DEFAULTS)
        saved = ap.save(self.path, on=True)
        self.assertEqual(saved, ap.Prefs(True, "auto", ""))
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"schema": 2, "on": True, "mode": "auto", "ask": "", "tone_profile": ""})
        self.assertEqual(json.loads((self.root / "assist_prefs.json.bak").read_text(encoding="utf-8")), newer)

    def test_a_broken_file_is_kept_as_bak_too_and_the_next_save_works(self):
        self.put("깨진 글")
        ap.save(self.path, mode="intro")
        self.assertEqual((self.root / "assist_prefs.json.bak").read_text(encoding="utf-8"), "깨진 글")
        self.assertEqual(ap.read(self.path), ap.Prefs(False, "intro", ""))
        ap.save(self.path, ask="다시 저장")
        self.assertEqual(ap.read(self.path), ap.Prefs(False, "intro", "다시 저장"))
        self.assertEqual(self.files(), ["assist_prefs.json", "assist_prefs.json.bak"])

    def test_a_good_file_makes_no_bak_copy(self):
        ap.save(self.path, on=True)
        ap.save(self.path, on=False)
        self.assertEqual(self.files(), ["assist_prefs.json"])

    def test_a_file_that_cannot_be_read_is_kept_as_bak_and_a_missing_file_is_not(self):
        """읽기 오류(권한 없음 따위)로 못 읽는 파일은 깨진 파일과 같이 지우지 않고 `.bak` 으로 옮긴 뒤 새로 쓴다 — 읽기 오류와 '파일 없음' 을 가르는 두 갈래다(변이 점검 B7·B8 이 찾은 틈: 가르지 않아도 읽은 값은 같아서 그동안 어느 시험도 못 잡았다).
        파일이 없을 때는 옮길 것이 없으니 옮기기를 시도하지도 않는다."""
        real_stat = ap.Path.stat

        def stat_denied(path, *args, **kwargs):                                    # 설정 파일의 크기를 볼 때만 권한 오류 — 폴더 만들기·옮기기 같은 다른 길은 그대로 둔다
            if path == self.path:
                raise PermissionError(errno.EACCES, "denied")
            return real_stat(path, *args, **kwargs)

        ways = {"열지 못함(읽기 길의 사유)": lambda: mock.patch.object(ap.own_posts, "_read_prefix", return_value=(None, ap.own_posts._R_MISSING)),       # 권한·공유 위반 따위로 열지 못함을 읽기 길이 돌려주는 사유로 흉내 낸다(WIP 12: 읽기 길을 바꾸며 이 갈래로 옮겼다)
                "크기를 못 봄(stat 권한 오류)": lambda: mock.patch.object(ap.Path, "stat", autospec=True, side_effect=stat_denied)}                        # 크기를 보는 쪽 `except OSError` 갈래 — 읽기 길을 바꾸기 전에는 읽기 오류가 모두 여기서 났다(WIP 12 변이 B8 이 이 갈래가 안 보임을 찾아 되살렸다)
        for way, patched in ways.items():
            with self.subTest(way=way):
                self.put(self.stored())
                original = self.path.read_bytes()
                with patched():
                    self.assertEqual(ap.read(self.path), ap.DEFAULTS)
                    saved = ap.save(self.path, mode="intro")
                self.assertEqual(saved, ap.Prefs(False, "intro", ""), "못 읽은 값은 기본값으로 보고 새로 쓴다")
                self.assertEqual((self.root / "assist_prefs.json.bak").read_bytes(), original, "못 읽은 파일은 지우지 않고 .bak 으로 옮겼다")
                self.assertEqual(ap.read(self.path), ap.Prefs(False, "intro", ""))
                self.path.unlink()
                (self.root / "assist_prefs.json.bak").unlink()
        with mock.patch.object(ap, "keep_bad_copy") as keep:
            ap.save(self.path, on=True)
        keep.assert_not_called()
        self.assertEqual(self.files(), ["assist_prefs.json"])


class ReplacedWhileReadingTest(Base):
    """독립 검증 S 의 권고 G1(WIP 12 에서 새로 생긴 회귀) — 크기를 본 뒤 읽기 전에 같은 이름이 새 일반 파일로 바뀌는 일은 다른 프로세스의 **정상 저장**(임시 파일을 이름 위로 옮긴다)에서도 생긴다.
    WIP 12 의 읽기 길(`own_posts._read_prefix` 의 같은 파일 확인)은 이것을 '바뀜' 으로 거절해 `read` 가 기본값을 주었고, `save` 안에서 만나면 방금 저장된 새 파일을 `.bak` 으로 옮기고 기본값 + 이번 변경만 담은 파일을 썼다(WIP 10 은 새 내용을 그대로 읽었다).
    지금은 '바뀜' 일 때만 처음부터(재-stat → 재-읽기) 다시 본다 — 처음 한 번에 다시 보기 최대 두 번, 세 번 모두 바뀌면 읽지 않는다. 시험은 `_read_prefix` 를 감싸 부를 때마다 그 앞에서 같은 이름을 진짜 새 파일(임시 파일 + `os.replace` — 새 파일 번호)로 바꿔 '크기를 본 뒤 바뀐' 때를 만든다."""

    def swapping(self, contents):
        """`own_posts._read_prefix` 를 감싼 함수와 부른 차례 기록 — 부를 때마다 그 앞에서 `contents[차례]`(None 이면 바꾸지 않음)의 새 파일로 같은 이름을 바꾼다."""
        real = ap.own_posts._read_prefix
        calls = []

        def wrapper(path, limit, expected):
            number = len(calls)
            calls.append(number)
            if number < len(contents) and contents[number] is not None:
                fresh = Path(path).with_name("assist_prefs.json.other")                 # 다른 프로세스의 임시 파일 — 이름 위로 옮기면 새 파일 번호가 된다
                fresh.write_bytes(contents[number])
                os.replace(fresh, path)
            return real(path, limit, expected)
        return wrapper, calls

    def encoded(self, **changes):
        return json.dumps(self.stored(**changes), ensure_ascii=False).encode("utf-8")

    def test_a_normal_replacement_after_the_size_check_reads_the_new_content_in_one_more_look(self):
        old = self.encoded(on=True, mode="length", ask="옛 부탁")
        for label, new, expected in (("다른 내용", self.encoded(on=False, mode="structure", ask="새 부탁"), ap.Prefs(False, "structure", "새 부탁")), ("같은 내용의 새 파일", old, ap.Prefs(True, "length", "옛 부탁"))):
            with self.subTest(label=label):
                self.put(old)
                wrapper, calls = self.swapping([new])
                with mock.patch.object(ap.own_posts, "_read_prefix", wrapper):
                    self.assertEqual(ap._loaded(self.path), (expected, "ok"))
                self.assertEqual(len(calls), 2, "바뀐 것을 알아본 뒤 처음부터 한 번 더 본다")
                self.assertEqual(self.files(), ["assist_prefs.json"])

    def test_a_save_that_meets_a_replacement_keeps_the_values_just_saved_and_makes_no_bak_copy(self):
        """WIP 12 의 회귀 — `save` 가 정상 교체를 '깨짐' 으로 읽으면 방금 저장된 새 파일이 `.bak` 으로 밀려나고 다른 칸이 기본값이 된다."""
        self.put(self.stored(on=True, mode="length", ask="옛 부탁"))
        wrapper, calls = self.swapping([self.encoded(on=False, mode="structure", ask="다른 앱이 저장한 부탁")])
        with mock.patch.object(ap.own_posts, "_read_prefix", wrapper):
            saved = ap.save(self.path, on=True)
        self.assertEqual(saved, ap.Prefs(True, "structure", "다른 앱이 저장한 부탁"), "방금 저장된 새 파일의 다른 칸을 지킨다(기본값으로 덮지 않는다)")
        self.assertEqual(ap.read(self.path), saved)
        self.assertEqual(self.files(), ["assist_prefs.json"], "정상 교체를 깨짐으로 읽어 새 파일을 `.bak` 으로 옮기지 않는다")
        self.assertEqual(len(calls), 2)

    def test_a_file_that_keeps_changing_is_given_up_after_the_third_look(self):
        """처음 한 번에 다시 보기 최대 두 번 — 두 번까지 바뀌는 파일은 읽히고 세 번째도 바뀌면(계속 바뀌는 파일) 읽지 않는다. 끝없이 되풀이하지 않는다."""
        new = self.encoded(on=False)
        stored = ap.Prefs(False, "length", "소제목을 더 늘려 주세요")
        for swaps, expected, state, looks in ((1, stored, "ok", 2), (2, stored, "ok", 3), (3, ap.DEFAULTS, "unreadable", 3), (6, ap.DEFAULTS, "unreadable", 3)):
            with self.subTest(swaps=swaps):
                self.put(self.stored())
                wrapper, calls = self.swapping([new] * swaps)
                with mock.patch.object(ap.own_posts, "_read_prefix", wrapper):
                    self.assertEqual(ap._loaded(self.path), (expected, state))
                self.assertEqual(len(calls), looks, "읽기 길을 부른 횟수는 세 번을 넘지 않는다")
        self.put(self.stored())                                                          # 계속 바뀌는 파일에 `save` — 읽지 못한 파일은 지금까지처럼 `.bak` 으로 옮기고 새로 쓴다(세 번 보고 포기한 뒤)
        wrapper, calls = self.swapping([new] * 6)
        with mock.patch.object(ap.own_posts, "_read_prefix", wrapper):
            self.assertEqual(ap.save(self.path, on=True), ap.Prefs(True, "auto", ""))
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.files(), ["assist_prefs.json", "assist_prefs.json.bak"])

    def test_a_reason_other_than_a_change_is_not_looked_at_again(self):
        """못 열었거나(`_R_MISSING`)·너무 크거나·링크이면 다시 본다고 나아질 것이 없다 — 읽기 길을 한 번만 부르고 읽지 못한 것으로 둔다."""
        self.put(self.stored())
        for reason in (ap.own_posts._R_MISSING, ap.own_posts._R_BIG, ap.own_posts._R_LINK, ap.own_posts._R_NOT_FILE):
            with self.subTest(reason=reason[:8]):
                with mock.patch.object(ap.own_posts, "_read_prefix", return_value=(None, reason)) as spy:
                    self.assertEqual(ap._loaded(self.path), (ap.DEFAULTS, "unreadable"))
                self.assertEqual(spy.call_count, 1)


class RefusalTest(Base):
    def refused(self, **values):
        with self.assertRaises(ap.PrefsRefused) as caught:
            ap.save(self.path, **values)
        return caught.exception

    def test_values_that_do_not_fit_are_refused_by_kind_and_nothing_is_written(self):
        ap.save(self.path, on=True, mode="length", ask="처음 값")
        before = self.path.read_bytes()
        cases = (
            (dict(on="true"), ap.REFUSE_SHAPE), (dict(on=1), ap.REFUSE_SHAPE), (dict(mode="other"), ap.REFUSE_MODE), (dict(mode="Auto"), ap.REFUSE_MODE), (dict(mode=3), ap.REFUSE_SHAPE),
            (dict(ask=5), ap.REFUSE_SHAPE), (dict(ask=b"x"), ap.REFUSE_SHAPE), (dict(ask="가" * 301), ap.REFUSE_TOO_LONG), (dict(ask="\ud800"), ap.REFUSE_SHAPE),
            (dict(ask=S.fake_token()), ap.REFUSE_SECRET), (dict(ask="내용 " + S.fake_aws_key()), ap.REFUSE_SECRET), (dict(ask=S.fake_named_secret()), ap.REFUSE_SECRET),
            (dict(ask="Ａｂ３" * 12), ap.REFUSE_SECRET), (dict(on=True, mode="bad", ask="정상"), ap.REFUSE_MODE),
        )
        for values, kind in cases:
            with self.subTest(values=repr(values)[:40]):
                self.assertEqual(self.refused(**values).kind, kind)
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual(self.files(), ["assist_prefs.json"])

    def test_the_refusal_text_is_fixed_and_never_holds_the_value(self):
        for value in (CANARY + S.fake_token(), CANARY * 20):
            error = self.refused(ask=value)
            self.assertNotIn("카나리아", str(error))
            self.assertNotIn("카나리아", repr(error))
            self.assertNotIn("카나리아", repr(error.args))
            self.assertIn(error.kind, ap.REFUSE_KINDS)
        self.assertEqual(sorted(ap._REFUSE_TEXT), sorted(ap.REFUSE_KINDS))
        self.assertEqual(ap.PrefsRefused("other").kind, ap.REFUSE_SHAPE)

    def test_a_refusal_is_a_value_error_so_a_caller_that_expects_bad_input_catches_it(self):
        self.assertTrue(issubclass(ap.PrefsRefused, ValueError))

    def test_secret_like_sees_the_shapes_the_request_side_sees_and_folds_full_width(self):
        for secret in (S.fake_token(), S.fake_aws_key(), S.fake_named_secret(), "a1" * 15, "Ａｂ３" * 12):
            self.assertTrue(ap.secret_like(secret), secret[:8])
        for fine in ("", "소제목을 더 늘려 주세요", "첫 문단을 부드럽게 다시 써 주세요", "제목 후보 셋", "여러 줄\n프롬프트"):
            self.assertFalse(ap.secret_like(fine), fine)

    def test_a_check_that_blows_up_counts_as_a_secret(self):
        with mock.patch.object(ap.scan, "scan_secrets", side_effect=RuntimeError("boom")):
            self.assertTrue(ap.secret_like("평범한 글"))
            self.assertEqual(self.refused(ask="평범한 글").kind, ap.REFUSE_SECRET)
        with mock.patch.object(ap.shape, "looks_secret", side_effect=RuntimeError("boom")):
            self.assertTrue(ap.secret_like("평범한 글"))


class AtomicWriteTest(Base):
    def test_a_write_that_dies_midway_leaves_the_old_file_and_no_temp_file(self):
        ap.save(self.path, on=True, mode="length", ask="옛 값")
        before = self.path.read_bytes()
        with mock.patch.object(context.os, "replace", side_effect=OSError(errno.EIO, "입출력 오류")):
            with self.assertRaises(AppError) as caught:
                ap.save(self.path, ask="새 값")
        self.assertEqual(caught.exception.code, "FILE_WRITE_FAILED")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.files(), ["assist_prefs.json"])
        self.assertEqual(ap.read(self.path), ap.Prefs(True, "length", "옛 값"))

    def test_a_full_disk_is_the_disk_full_error_and_the_old_file_stays(self):
        ap.save(self.path, on=True)
        before = self.path.read_bytes()
        with mock.patch.object(context.os, "write", side_effect=OSError(errno.ENOSPC, "No space")):
            with self.assertRaises(AppError) as caught:
                ap.save(self.path, mode="title")
        self.assertEqual(caught.exception.code, "DISK_FULL")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.files(), ["assist_prefs.json"])

    def test_the_data_folder_is_created_when_missing_and_no_other_file_appears(self):
        deeper = self.root / "새 폴더" / "데이터"
        path = ap.prefs_path(deeper)
        ap.save(path, on=True)
        self.assertEqual(sorted(item.name for item in deeper.iterdir()), ["assist_prefs.json"])

    def test_the_file_is_small_utf8_json_with_a_trailing_newline(self):
        ap.save(self.path, on=True, mode="structure", ask="가" * 300)
        raw = self.path.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertLess(len(raw), ap.MAX_FILE_BYTES // 2)
        self.assertEqual(json.loads(raw.decode("utf-8"))["ask"], "가" * 300)
        self.assertEqual(ap.read(self.path).ask, "가" * 300)


class ConcurrentSaveTest(Base):
    """전 과정 시험 R1 이 찾은 사고 — 체크·방식을 저장하는 일과 프롬프트를 점검해 저장하는 일은 서로 다른 작업 스레드에서 거의 동시에 돌 수 있다(체크를 누르자마자 프롬프트 칸을 떠나는 경우).
    '읽고 바꿔 쓰는' 덩어리가 겹치면 먼저 읽은 쪽이 나중에 써서 다른 쪽이 바꾼 칸이 옛 값으로 되돌아갔다(켠 체크가 다시 시작하면 꺼져 있었다). 첫 저장이 읽은 뒤에 쉬는 동안 둘째 저장이 들어오게 해서 겹침을 만든다 — 잠금이 없으면 둘째가 곧바로 옛 파일을 읽는다."""

    def test_two_saves_that_overlap_in_time_both_keep_their_own_field(self):
        real = ap._loaded
        first_read, second_read = threading.Event(), threading.Event()

        def slow(path):
            result = real(path)                                               # 먼저 읽고
            if threading.current_thread().name == "first":
                first_read.set()
                second_read.wait(0.5)                                         # 둘째가 읽을 때까지 쉰다 — 잠금이 있으면 둘째는 들어오지 못해 이 기다림은 시간이 다 돼 끝난다
            else:
                second_read.set()
            return result

        failures = []

        def run(name, **change):
            try:
                ap.save(self.path, **change)
            except BaseException as error:                                    # 스레드 안의 실패를 시험으로 가져온다
                failures.append((name, type(error).__name__))

        with mock.patch.object(ap, "_loaded", slow):
            first = threading.Thread(target=run, args=("first",), kwargs={"on": True}, name="first")
            second = threading.Thread(target=run, args=("second",), kwargs={"ask": "소제목을 더 늘려 주세요"}, name="second")
            first.start()
            self.assertTrue(first_read.wait(3), "첫 저장이 파일을 읽었다")
            second.start()
            first.join(10)
            second.join(10)
        self.assertEqual((first.is_alive(), second.is_alive(), failures), (False, False, []))
        self.assertEqual(ap.read(self.path), ap.Prefs(True, "auto", "소제목을 더 늘려 주세요"), "겹쳐 저장해도 두 칸이 모두 남는다")
        self.assertEqual(self.files(), ["assist_prefs.json"], "남는 임시 파일이 없다")

    def test_the_lock_is_released_when_a_save_is_refused_or_the_write_fails(self):
        with self.assertRaises(ap.PrefsRefused):
            ap.save(self.path, mode="없는방식")
        with mock.patch.object(ap, "write_json", side_effect=OSError(errno.ENOSPC, "full")):
            with self.assertRaises(OSError):
                ap.save(self.path, on=True)
        self.assertTrue(ap._SAVE_LOCK.acquire(timeout=1), "실패한 저장이 잠금을 쥔 채 끝나지 않는다")
        ap._SAVE_LOCK.release()
        self.assertEqual(ap.save(self.path, on=True), ap.Prefs(True, "auto", ""), "그 뒤의 저장은 그대로 된다")


class SourceTest(unittest.TestCase):
    def tree(self):
        return ast.parse(SOURCE.read_text(encoding="utf-8"))

    def test_the_source_imports_no_screen_assistant_or_content_package(self):
        found = []
        for node in ast.walk(self.tree()):
            if isinstance(node, ast.ImportFrom):
                found += [("." * node.level) + (node.module or "") + ":" + item.name for item in node.names]          # (WIP 13, 독립 검증 S 의 G2) 가져오는 이름까지 적는다 — `from . import own_posts` 가 '.' 하나로만 적혀 `from . import <아무 형제 모듈>` 이 통과하던 틈을 막는다
            elif isinstance(node, ast.Import):
                found += [item.name for item in node.names]
        self.assertEqual(sorted(found), ["..security:scan", "..security:shape", ".:own_posts", ".context:keep_bad_copy", ".context:write_json", "__future__:annotations", "dataclasses:dataclass", "json", "pathlib:Path", "re", "threading", "unicodedata"],   # 의도적 갱신(D-1173): 말투 번호 모양 검사에 re 하나
                         "의도적 갱신(AI-1c WIP 9): `threading` 하나가 더해졌다 — `save` 의 읽고-바꿔-쓰기를 한 번에 하나만 돌리는 잠금(`_SAVE_LOCK`)이다. (WIP 12, 독립 검증 S 의 F-S6): `from . import own_posts` 하나가 더해졌다 — 서비스 안전 시험이 이미 허락한 읽기 길(`own_posts._read_prefix`, `photo_manifest`·`references` 와 같다)로 한도 + 1 바이트까지만 읽으려는 것이다. "
                         "(WIP 13, G2): 목록이 모듈 이름뿐이라 `from . import own_posts` 가 '.' 로만 적혔다 — 이제 `모듈:이름` 으로 적어 형제 모듈 하나를 더 가져오면(예: `from . import keys`) 여기서 걸린다. 화면·어시스턴트·콘텐츠 패키지는 여전히 가져오지 않는다")

    def test_the_source_has_no_log_print_network_clock_or_closed_switch_name(self):
        source = SOURCE.read_text(encoding="utf-8")
        for word in ("print(", "logging", "log.", "socket", "urllib", "subprocess", "datetime", "time.", "random", "NET_AI_ASSIST", "ai_assist", "go(", "QTimer", "environ", "getenv"):
            self.assertNotIn(word, source, word)

    def test_the_public_names_are_exactly_the_ones_listed_in_all(self):
        """의도적 갱신(AI-1c WIP 10): 전체 훑기가 찾은 빨강 — `__all__` 에 대문자 상수 이름 열한 개를 글자로 넣어 두었더니 서비스 안전 시험(`test_service_safety`)이 '새 대문자 이름은 오류 코드이거나 허용 목록에 있어야 한다' 로 거절했다.
        그래서 `__all__` 에는 함수·클래스만 두고 상수는 모듈 이름으로만 쓴다(다른 서비스 모듈 `ocr_addon.py` 와 같은 모양). 같은 힘으로 못박는다: 공개 함수·클래스는 정확히 `__all__`, 공개 상수는 정확히 아래 목록(새 공개 이름은 어느 쪽이든 여기서 걸린다)."""
        defs, constants = set(), set()
        for node in self.tree().body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                defs.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    names = [target] if isinstance(target, ast.Name) else list(getattr(target, "elts", ()))
                    constants |= {item.id for item in names if isinstance(item, ast.Name) and not item.id.startswith("_") and item.id != "__all__"}
        self.assertEqual(defs, set(ap.__all__))
        self.assertEqual(sorted(ap.__all__), ["Prefs", "PrefsRefused", "prefs_path", "read", "save", "secret_like"])
        self.assertEqual(constants, {"DEFAULTS", "DEFAULT_MODE", "FILE_NAME", "KEYS", "MAX_ASK_CHARS", "MAX_FILE_BYTES", "MODES", "REFUSE_KINDS", "REFUSE_MODE", "REFUSE_SECRET", "REFUSE_SHAPE", "REFUSE_TOO_LONG", "SCHEMA"})
        for name in list(ap.__all__) + sorted(constants):
            self.assertTrue(hasattr(ap, name), name)


class OutsideBackupTest(Base):
    def test_the_backup_component_list_does_not_name_this_file_so_a_restore_brings_the_check_back_to_off(self):
        """알려진 한계 — 백업에 담기지 않는다. 담는 쪽으로 바뀌면(저장 형식 변경은 별도 번호) 이 시험이 빨개져 문서와 함께 고치게 한다."""
        backup_flow = (ROOT / "src" / "chanceblog_desktop" / "service" / "backup_flow.py").read_text(encoding="utf-8")
        self.assertNotIn("assist_prefs", backup_flow)
        note = (ROOT / "src" / "chanceblog_desktop" / "security" / "backup_note.py").read_text(encoding="utf-8")
        self.assertNotIn("assist_prefs", note)


if __name__ == "__main__":
    unittest.main()
