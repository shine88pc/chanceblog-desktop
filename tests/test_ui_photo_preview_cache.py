"""'사진 정리' 미리보기 공유 LRU 캐시(Track A P3, 결정 D-1188)의 순수 시험 — PySide6 없이 돈다(CI 와 같은 조건).

지키는 것:
  ① 상한(PREVIEW_CACHE_LIMIT=64장)을 넘으면 가장 오래 안 쓴 것부터 버린다(LRU) — 다시 찾은 것은 가장 최근 쓴 것이 된다.
  ② 저장된 값이 None(미리보기를 못 만든 사진)인 것과 없는 열쇠를 가른다.
  ③ clear()·clear_shared() 는 참조를 놓는다.
  ④ 공유 캐시는 상한 64장이고 photo_screen 이 대화상자 바깥의 그 캐시를 쓴다.
"""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from chanceblog_desktop.ui.core import photo_preview_cache as cache  # noqa: E402


class PreviewLruCacheTest(unittest.TestCase):
    def test_put_and_lookup_keep_least_recently_used_order(self):
        lru = cache.PreviewLruCache(limit=3)
        lru.put("a", 1)
        lru.put("b", 2)
        lru.put("c", 3)
        self.assertEqual(lru.keys(), ("a", "b", "c"))
        self.assertEqual(lru.lookup("a"), (True, 1))                 # a 를 다시 찾았다 → 가장 최근 쓴 것
        self.assertEqual(lru.keys(), ("b", "c", "a"))
        evicted = lru.put("d", 4)
        self.assertEqual(evicted, ("b",), "상한을 넘으면 가장 오래 안 쓴 b 부터 버린다")
        self.assertEqual(lru.keys(), ("c", "a", "d"))
        self.assertEqual((lru.hits, lru.misses, lru.evictions), (1, 0, 1))

    def test_a_stored_none_is_a_hit_and_differs_from_a_missing_key(self):
        lru = cache.PreviewLruCache(limit=2)
        lru.put("broken", None)
        self.assertEqual(lru.lookup("broken"), (True, None))
        self.assertEqual(lru.lookup("never"), (False, None))
        self.assertEqual((lru.hits, lru.misses), (1, 1))
        self.assertIn("broken", lru)
        self.assertNotIn("never", lru)

    def test_updating_an_existing_key_refreshes_its_position_and_does_not_grow(self):
        lru = cache.PreviewLruCache(limit=2)
        lru.put("a", 1)
        lru.put("b", 2)
        lru.put("a", 10)
        self.assertEqual(lru.keys(), ("b", "a"))
        self.assertEqual(len(lru), 2)
        self.assertEqual(lru.lookup("a"), (True, 10))

    def test_clear_releases_every_entry(self):
        lru = cache.PreviewLruCache(limit=4)
        for key in ("a", "b", "c"):
            lru.put(key, key)
        lru.clear()
        self.assertEqual((len(lru), lru.keys()), (0, ()))
        self.assertEqual(lru.lookup("a"), (False, None))

    def test_eviction_drops_the_cache_reference_so_the_old_pixmap_can_be_freed(self):
        import gc
        import weakref

        class Pixmap:
            pass

        lru = cache.PreviewLruCache(limit=2)
        old = Pixmap()
        ref = weakref.ref(old)
        lru.put("old", old)
        lru.put("b", Pixmap())
        self.assertIsNotNone(ref())
        del old
        lru.put("c", Pixmap())                        # 상한을 넘어 가장 오래 안 쓴 "old" 가 밀려난다
        gc.collect()
        self.assertIsNone(ref(), "버린 미리보기 그림은 캐시가 참조를 놓아 메모리에서 해제된다")
        self.assertEqual(lru.keys(), ("b", "c"))

    def test_limit_must_be_a_positive_integer(self):
        for bad in (0, -1, True, 1.5, "64", None):
            with self.subTest(limit=bad), self.assertRaises(ValueError):
                cache.PreviewLruCache(limit=bad)

    def test_the_shared_cache_is_bounded_to_64_entries_and_can_be_cleared(self):
        shared = cache.shared()
        self.assertIs(shared, cache.shared())
        self.assertEqual(cache.PREVIEW_CACHE_LIMIT, 64)
        self.assertEqual(shared.limit, 64)
        cache.clear_shared()
        self.addCleanup(cache.clear_shared)
        for number in range(70):
            shared.put(f"C:/p/{number}.jpg", f"image-{number}")
        self.assertEqual(len(shared), 64)
        self.assertEqual(shared.keys()[0], "C:/p/6.jpg", "가장 먼저 들어온 6장이 먼저 밀려난다")
        self.assertEqual(shared.keys()[-1], "C:/p/69.jpg")
        cache.clear_shared()
        self.assertEqual(len(shared), 0)

    def test_photo_screen_uses_the_shared_cache_outside_the_dialog_and_keeps_the_bound(self):
        source = (ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "photo_screen.py").read_text(encoding="utf-8")
        self.assertIn("preview_cache.shared().lookup(path)", source, "미리보기를 만들기 전에 창 바깥 공유 캐시부터 본다")
        self.assertIn("preview_cache.shared().put(path, pixmap)", source, "만든 미리보기는 공유 캐시에 둔다")
        shell = (ROOT / "src" / "chanceblog_desktop" / "ui" / "qt" / "shell.py").read_text(encoding="utf-8")
        self.assertIn("photo_preview_cache.clear_shared()", shell, "앱 창을 닫을 때 공유 캐시를 비운다")
        core = ROOT / "src" / "chanceblog_desktop" / "ui" / "core" / "photo_preview_cache.py"
        tree = ast.parse(core.read_text(encoding="utf-8"))
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)} | {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        self.assertFalse(any(name and name.startswith("PySide6") for name in imported), "core 캐시는 Qt 를 모른다")


if __name__ == "__main__":
    unittest.main()
