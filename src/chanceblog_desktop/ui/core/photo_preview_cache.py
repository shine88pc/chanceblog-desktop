"""`사진 정리` 창 미리보기 그림의 공유 LRU 캐시(Track A P3 — 성능 개선, 결정 D-1188).

`PhotoSheet._previews` 는 대화상자 인스턴스마다 하나여서 창을 닫았다 다시 열면 미리보기를 처음부터 다시 만들었다.
이 모듈은 그 그림을 대화상자 바깥에 모아 두고, 창을 다시 열 때 같은 경로의 그림을 그대로 쓴다.
Qt 를 모르는 순수 파이썬이다(값은 무엇이든 — 화면 쪽이 `QPixmap` 또는 만들지 못하면 `None` 을 넣는다).

**상한과 메모리 해제 규칙**
- 상한 `PREVIEW_CACHE_LIMIT` = 64장. 미리보기 그림 한 장은 긴 변 `photo_rules.THUMB_SIDE`(96px) 기준 약 36KB(96×96×4바이트)라 64장이면 최대 2.3MB 남짓이다.
- `put` 으로 상한을 넘으면 **가장 오래 안 쓴 것(LRU)** 부터 버리고 캐시가 든 참조를 놓는다 → 그 그림을 보여 주던 위젯이 없으면 메모리에서 바로 해제된다.
- 대화상자를 닫을 때(`PhotoSheet.discard`) 그 창이 들고 있던 `_previews` 참조를 비운다 — 공유 캐시의 항목은 남아 다시 열 때 재사용한다.
- 앱 창을 닫을 때(`AppShell.closeEvent`) `clear_shared()` 로 공유 캐시 전체를 비운다.
- 값이 `None` 인 항목(미리보기를 못 만든 사진)도 캐시한다 — 다시 열 때 같은 실패를 되풀이하지 않는다.
- 경로 글자 하나를 열쇠로 쓴다 — 같은 경로에서 파일 내용이 바뀌면 다음에 그 항목이 밀려나거나 앱을 다시 열 때까지 옛 그림이 보일 수 있다(알려 둔 한계).
"""
from __future__ import annotations

from collections import OrderedDict

PREVIEW_CACHE_LIMIT = 64                       # 공유 캐시에 둘 미리보기 최대 장수(예: 64장)


class PreviewLruCache:
    """경로 → 미리보기 그림의 LRU 캐시 — 같은 열쇠를 다시 찾으면 가장 최근 쓴 것으로 옮긴다."""

    def __init__(self, limit=PREVIEW_CACHE_LIMIT):
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer")
        self.limit = limit
        self._items = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.evictions = 0

    def __len__(self):
        return len(self._items)

    def __contains__(self, key):
        return key in self._items

    def keys(self):
        """가장 오래 안 쓴 것부터 차례로(시험·진단용)."""
        return tuple(self._items.keys())

    def lookup(self, key):
        """`(찾았나, 값)` — 저장된 값이 `None` 인 항목과 없는 항목을 가른다. 찾으면 가장 최근 쓴 것으로 옮긴다."""
        if key in self._items:
            self._items.move_to_end(key)
            self.hits += 1
            return True, self._items[key]
        self.misses += 1
        return False, None

    def put(self, key, value):
        """저장하고 가장 최근 쓴 것으로 둔다. 상한을 넘은 가장 오래된 열쇠들을 버려 돌려준다(참조는 캐시에서 놓는다)."""
        if key in self._items:
            self._items.move_to_end(key)
        self._items[key] = value
        evicted = []
        while len(self._items) > self.limit:
            old_key, _old_value = self._items.popitem(last=False)
            evicted.append(old_key)
            self.evictions += 1
        return tuple(evicted)

    def clear(self):
        """모든 항목을 버린다(참조를 놓는다)."""
        self._items.clear()


_SHARED = PreviewLruCache(PREVIEW_CACHE_LIMIT)


def shared():
    """앱이 사는 동안 하나뿐인 공유 캐시."""
    return _SHARED


def clear_shared():
    """공유 캐시를 비운다 — 앱 창을 닫을 때(Track A P3 메모리 해제 규칙)와 시험이 쓴다."""
    _SHARED.clear()
