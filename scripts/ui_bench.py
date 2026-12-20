"""화면 성능 실측(창을 띄우지 않는 offscreen) — 첫 화면 시간·작업 스레드 대 직접 기다림의 화면 멈춤·뷰모델 만들기·다시 그리기·메모리·탭 전환·시작 첫 그리기·사진 재열기. 결과는 이 PC·offscreen 에서의 값이다(실제 윈도 창은 더 걸릴 수 있다).

실행: python scripts/ui_bench.py        (PySide6 가 있는 파이썬으로)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ui_offscreen  # noqa: E402

ui_offscreen.prepare_environment()


def working_set_mb():
    """이 프로세스의 작업 집합 메모리(MB) — 윈도만, 아니면 None."""
    import ctypes
    from ctypes import wintypes
    if not hasattr(ctypes, "windll"):
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    ok = ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return round(counters.WorkingSetSize / 1048576, 1) if ok else None




TAB_CYCLE = ("topics", "posts", "home", "settings", "drafts", "history", "home")       # 탭 전환 실측 차례 — 모든 화면을 한 바퀴 돈다
TAB_ROUNDS = 5
PHOTO_COUNT = 20                                                                       # 사진 재열기 실측에 넣는 사진 수


def _idle(app, window, seconds=15):
    """화면이 읽기·쓰기를 마칠 때까지 기다린다(실측 밖 — 다음 차례의 화면이 낡은 결과를 받지 않게)."""
    from chanceblog_desktop.ui.core import app_state
    state = window.state
    return ui_offscreen.wait_until(app, lambda: not (state.list_state == "loading" or state.runner.running(app_state.LOAD_KEY) or state.runner.running(app_state.CONN_KEY)
                                                      or state.posts.loading or state.posts.busy or state.candidates.loading or state.seeds.loading or state.blogs.loading
                                                      or state.history.loading or state.drafts.busy or state.drafts.store_busy), seconds)


def measure_startup(app):
    """앱이 열릴 때(`autoload=True`) — 첫 화면을 그린 뒤 첫 이벤트 루프 한 바퀴(첫 그리기)와 배경 읽기가 모두 끝나기까지."""
    from chanceblog_desktop.ui.core import app_state, services
    from chanceblog_desktop.ui.qt.shell import AppShell
    started = time.perf_counter()
    window = AppShell(services.FakeHomeProvider(), autoload=True)
    window.resize(1440, 900)
    window.show()
    shell_ms = (time.perf_counter() - started) * 1000
    first = time.perf_counter()
    app.processEvents()
    first_paint_ms = (time.perf_counter() - first) * 1000
    ui_offscreen.wait_until(app, lambda: window.state.list_state != "loading" and not window.state.runner.running(app_state.LOAD_KEY)
                            and window.state.conn_load_count >= 1 and not window.state.conn_loading
                            and window.state.blogs.load_count >= 1 and not window.state.blogs.loading, 15)
    ready_ms = (time.perf_counter() - started) * 1000
    window.close()
    return shell_ms, first_paint_ms, ready_ms


def measure_tabs(app):
    """탭 전환 — 한 화면을 누른 순간부터 그 화면으로 바뀌어 그려질 때까지(작업 스레드 읽기 결과가 늦게 와 다시 그리는 몫은 빼고)."""
    from chanceblog_desktop.ui.core import services
    from chanceblog_desktop.ui.qt.shell import AppShell
    window = AppShell(services.FakeHomeProvider(), autoload=False)
    window.resize(1440, 900)
    window.show()
    window.reload()
    _idle(app, window)
    ui_offscreen.settle(app, 2, 0.01)
    for page in dict.fromkeys(TAB_CYCLE):                                              # 한 번씩 먼저 열어 화면을 만들어 둔다
        window.go(page)
        _idle(app, window)
    times = []
    for _ in range(TAB_ROUNDS):
        for page in TAB_CYCLE:
            _idle(app, window)
            ui_offscreen.settle(app, 2, 0.01)
            started = time.perf_counter()
            window.go(page)                                                                # 화면을 옮기고 그리는 데까지(작업 스레드 읽기 결과가 늦게 와서 다시 그리는 몫은 뺀다)
            times.append((time.perf_counter() - started) * 1000)
            app.processEvents()
    window.close()
    return sum(times) / len(times), max(times)


def measure_photos(app):
    """사진 정리 창을 닫았다 다시 열 때 — 미리보기가 모두 그려지기까지. `maker_calls` 는 다시 열 때 미리보기를 만든 횟수(공유 캐시가 맞으면 0)."""
    from PySide6.QtGui import QColor, QPixmap
    from chanceblog_desktop.ui.core import photo_view as pv, services
    from chanceblog_desktop.ui.qt.shell import AppShell
    window = AppShell(services.FakeHomeProvider(), autoload=False, photos=pv.FakePhotoProvider())
    window.resize(1440, 900)
    window.show()
    calls = []

    def maker(path):
        calls.append(path)
        pixmap = QPixmap(96, 96)
        pixmap.fill(QColor("#1f4b3e"))
        return pixmap
    window.photo_preview_maker = maker
    paths = [f"C:/bench-p3/photo-{number:02d}.jpg" for number in range(1, PHOTO_COUNT + 1)]
    form = window.photos_open()
    window.state.drafts.photos.add_paths(paths)
    form.refresh()
    ui_offscreen.wait_until(app, lambda: len(calls) >= PHOTO_COUNT and all(not card.preview.pixmap().isNull() for card in form.rows.values()), 15)
    ui_offscreen.settle(app, 2, 0.01)
    window.photos_close()
    app.processEvents()
    calls.clear()
    started = time.perf_counter()
    again = window.photos_open()
    shown = ui_offscreen.wait_until(app, lambda: len(again.rows) == PHOTO_COUNT and all(not card.preview.pixmap().isNull() for card in again.rows.values()), 15)
    reopen_ms = (time.perf_counter() - started) * 1000
    window.close()
    return reopen_ms, len(calls), shown


def main():
    started = time.perf_counter()
    from PySide6.QtCore import QTimer
    from chanceblog_desktop.ui.core import app_state, services
    from chanceblog_desktop.ui.qt import app as qapp
    from chanceblog_desktop.ui.qt.shell import AppShell
    import_ms = (time.perf_counter() - started) * 1000
    ui_offscreen.install_system_fonts()
    started = time.perf_counter()
    app = qapp.make_app()
    app_ms = (time.perf_counter() - started) * 1000

    started = time.perf_counter()
    window = AppShell(services.FakeHomeProvider(), autoload=False)
    window.resize(1440, 900)
    window.show()
    shell_ms = (time.perf_counter() - started) * 1000
    window.reload()
    ui_offscreen.wait_until(app, lambda: window.state.list_state != "loading", 10)
    ui_offscreen.settle(app)
    first_ms = (time.perf_counter() - started) * 1000
    memory = working_set_mb()

    renders = []
    for _ in range(20):
        t = time.perf_counter()
        window.render()
        app.processEvents()
        renders.append((time.perf_counter() - t) * 1000)
    window.close()

    def gaps(delay, block):
        win = AppShell(services.FakeHomeProvider(delay=delay), autoload=False)
        win.resize(1440, 900)
        win.show()
        ticks, last = [], [time.perf_counter()]

        def tick():
            now = time.perf_counter()
            ticks.append(now - last[0])
            last[0] = now

        timer = QTimer()
        timer.timeout.connect(tick)
        timer.start(5)
        if block:                                              # 화면 스레드에서 직접 기다리면(나쁜 방법)
            def blocking():
                services.FakeHomeProvider(delay=delay).load_home(lambda *a: None, lambda: False)
            QTimer.singleShot(50, blocking)
            ui_offscreen.wait_until(app, lambda: len(ticks) > 5 and max(ticks) > delay * 0.8, delay + 5)
        else:
            win.reload()
            ui_offscreen.wait_until(app, lambda: win.state.list_state != "loading", delay + 5)
        timer.stop()
        win.close()
        return max(ticks) * 1000

    thread_gap = gaps(1.2, False)
    block_gap = gaps(1.2, True)

    results = {}
    for count in (2000, 20000):
        topics = services.sample_topics(count)
        state = app_state.AppState(services.FakeHomeProvider(count=count))
        state.apply_home(services.HomeData(topics=topics, sample=True))
        t = time.perf_counter()
        for _ in range(5):
            state.home_view()
        results[count] = (time.perf_counter() - t) * 1000 / 5

    print(f"가져오기(import) PySide6·화면 모듈: {import_ms:.0f}ms")
    print(f"QApplication 만들기(글꼴·스타일시트): {app_ms:.0f}ms")
    print(f"앱 틀 만들기+보이기: {shell_ms:.0f}ms · 첫 화면(후보 5줄까지): {first_ms:.0f}ms")
    print(f"다시 그리기 20번: 평균 {sum(renders) / len(renders):.1f}ms · 최대 {max(renders):.1f}ms")
    print(f"1.2초짜리 일 동안 화면 멈춤(5ms 타이머의 가장 긴 틈): 작업 스레드 {thread_gap:.0f}ms · 화면 스레드에서 직접 기다림 {block_gap:.0f}ms")
    print(f"뷰모델 만들기(홈): 후보 2,000개 {results[2000]:.1f}ms · 20,000개 {results[20000]:.1f}ms (화면은 5줄만 그린다)")
    print(f"작업 집합 메모리(첫 화면 직후): {memory}MB")
    startup_shell, startup_paint, startup_ready = measure_startup(app)
    print(f"시작(autoload) 앱 틀+첫 화면: {startup_shell:.0f}ms · 첫 이벤트 루프(첫 그리기): {startup_paint:.1f}ms · 배경 읽기까지: {startup_ready:.0f}ms")
    tab_avg, tab_max = measure_tabs(app)
    print(f"탭 전환(화면 바뀜): 평균 {tab_avg:.1f}ms · 최대 {tab_max:.1f}ms ({len(TAB_CYCLE)}번 × {TAB_ROUNDS}바퀴)")
    photo_ms, photo_made, photo_shown = measure_photos(app)
    print(f"사진 재열기({PHOTO_COUNT}장 미리보기): {photo_ms:.1f}ms · 다시 만든 수 {photo_made} · 모두 보임 {photo_shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
