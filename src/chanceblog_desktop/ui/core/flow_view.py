"""글 검토의 진행 안내(FLOW 갈래, 결정 D-1080 이후)의 상태·뷰모델 — 순수 파이썬(화면 도구·서비스·파일·시계를 모른다). Qt 는 여기서 나온 값을 그리기만 한다.

`FlowGuide` 는 `AppState` 가 하나 만들어 컨트롤러 셋(글 검토·Pages·Blogger)에 짧은 걸이를 이어 준다.
  · `write_started` — 글에 대한 쓰기가 시작되면 세 곳(윗 알림·Pages 구역·Blogger 카드)의 지난 알림을 모두 거둔다(낡은 '아직 아무 곳에도 올라가지 않았어요' 가 새 일 뒤에 남지 않게).
  · `chosen`·`touched`·`reset` — 고정 줄이 어느 채널을 따라가는지(플랫폼 칩을 누르면 그 칩, Blogger 카드를 만지면 그 칸).
  · `guard`·`merged_notice` — 알림을 그릴 때 그 문장이 **지금 상태에서 참인지** 표(`flow_rules.CLAIMS`)로 걸러 참이 아니면 내지 않고(어긋난 문장이 동시에 두 곳에 있을 수 없다), 단추가 없는 월드에서는 그 단추를 부르지 않는 문장으로 바꾼다.
    윗 알림은 쓰기 결과를 낸 쪽(글 검토·Pages·Blogger)의 알림을 보여 주되 **지금 화면에 구역이 있는 쪽의 것만** 보여 준다 — Pages 는 Pages 칩에서(포기·옛 기록 되돌리기 결과는 구역이 없어진 상태(실패)에서도 여기서 보인다),
    Blogger 는 줄이 그 카드를 따라갈 때, 글을 고치는 동안은 글 검토의 알림만(그 알림이 부르는 단추가 화면에 없는 일이 없게). 숨길 뿐 지우지는 않는다 — 구역으로 돌아오면 그대로 보인다.
  · `bar_view` — 글 상세 위의 고정 줄(`목록으로` · 글 제목 · 채널 · 단계 · 다음 할 일 한 줄 · 단추 하나). 단계·문장은 `flow_rules` 의 표에서만 나오고 단추의 글자·켜짐·이유는 이미 있는 단추(검토 카드·Pages 구역·복사 패키지 카드·Blogger 카드)의 값 그대로다 — 새 쓰기 길은 없다.
"""
from __future__ import annotations

from collections import namedtuple

from ...content import status as st
from . import blogger_rules as br
from . import flow_rules as fr
from . import pages_rules as pr
from . import post_rules as rules
from .text import T

World = namedtuple("World", "pages_push pages_site blogger_draft")    # 월드(열린 스위치) 중 이 안내가 보는 셋 — `flow_rules.claim_ok`·`after_text` 가 속성으로 읽는다
CONNECTION_REASONS = ("bg_save_need_check", "bg_why_no_blog_id")      # Blogger `초안으로 저장` 이 연결 때문에 꺼진 이유 열쇠(`blogger_rules.save_state`)


def _control(name, found):
    """이미 있는 단추의 값 → 고정 줄 단추가 베낄 값 {text, a11y, enabled, why}. 단추가 없으면(보이지 않으면) None."""
    if not isinstance(found, dict) or found.get("visible") is False:
        return None
    return {"text": found["text"], "a11y": found["a11y"], "enabled": bool(found.get("enabled", True)), "why": found.get("why", "") or ""}


class FlowGuide:
    def __init__(self, app):
        self.app = app
        self.follow = None                                            # Blogger 칸을 따라가는 글 번호 — 없으면 글 검토의 고른 플랫폼을 따라간다

    # ---- 걸이 ------------------------------------------------------------------------------------------------------------------------
    def write_started(self):
        """글에 대한 쓰기가 시작됐다 — 세 곳의 지난 글 동작 알림을 거둔다(연결·로그인 알림은 설정 쪽 것이라 건드리지 않는다)."""
        app = self.app
        app.posts.notice = None
        app.pages.notice = None
        app.blogger.post_notice = None

    def chosen(self):
        """플랫폼 칩을 눌렀다 — 윗 알림(이전 플랫폼의 일)과 Blogger 따라가기를 거둔다."""
        self.follow = None
        self.app.posts.notice = None

    def touched(self):
        """Blogger 카드(칸 고르기·검토·승인·승인 취소·저장)를 만졌다 — 칩을 다시 누르기 전까지 고정 줄이 그 칸을 따라간다."""
        self.follow = self.app.posts.open_id

    def reset(self):
        self.follow = None

    # ---- 월드·상태 ---------------------------------------------------------------------------------------------------------------------
    def world(self):
        opened = self.app.pages.opened()
        return World(bool(opened["pages_push"]), bool(opened["pages_site"]), bool(self.app.blogger.opens().blogger_draft))

    def _selected(self):
        """글 검토가 고른 플랫폼의 (플랫폼, 가족, 상태). 글이 없으면 (None, None, 시작 전)."""
        posts = self.app.posts
        platform, detail = posts.platform, posts.detail
        state = detail.platform(platform) if detail is not None else None
        return platform, fr.family_of(platform), state.status if state is not None else st.NOT_STARTED

    def _slot_status(self):
        """지금 Blogger 가 보는 글의 고른 칸 상태 — 글을 읽지 못했으면 None."""
        blogger, posts = self.app.blogger, self.app.posts
        post = blogger.post
        if post is None or posts.open_id is None or post.project_id != posts.open_id:
            return None
        slot_post = post.slot(blogger.slot)
        return slot_post.status if slot_post is not None else st.NOT_STARTED

    # ---- 알림의 정직 -------------------------------------------------------------------------------------------------------------------
    def guard(self, notice, family, status):
        """알림 사전 `{"level", "text"}`(또는 None) → 지금 (가족, 상태)·월드에서 참인 알림(아니면 None). 단추를 부르는 문장은 그 단추가 없는 월드에서 다른 문장으로 바뀐다. **실패(`error`) 알림은 그대로 둔다.**"""
        if not notice or not notice.get("text"):
            return None
        if notice.get("level") == "error":
            return notice                          # 실패·거절을 알리는 글은 상태를 말하는 문장이 아니다 — 어떤 상태·월드에서도 가리지 않는다(숨으면 사용자는 아무 말도 못 듣는다)
        world = self.world()
        text = fr.notice_text(notice["text"], world)
        if not fr.claim_ok(text, family, status, world):
            return None
        return {**notice, "text": text}

    def _review_blocked(self):
        """검토 카드가 보여 주는 결과(지금 글·플랫폼·판의 것 — `_result_view` 의 `mine` 과 같은 조건)에 막힘이 있나."""
        posts, detail = self.app.posts, self.app.posts.detail
        review = posts.review
        if review is None or detail is None or review.project_id != detail.project_id or review.platform != posts.platform or review.revision != detail.revision:
            return False
        return bool(rules.review_blocks(review))

    def _honest_review(self, notice):
        """'검사를 마쳤어요. 결과를 읽은 뒤 승인할 수 있어요' 는 막힘이 있는 결과 앞에서 다른 문장이 된다 — 고정 줄·검토 카드가 '막힌 항목이 있어요' 를 말하는데 윗 알림만 승인할 수 있다고 하던 틈."""
        if notice["text"] == T["post_done_review"] and self._review_blocked():
            return {"level": "warning", "text": T["flow_notice_review_blocked"]}
        return notice

    def guard_pages(self, notice, status):
        return self.guard(notice, fr.PAGES, status)

    def guard_blogger(self, notice, status):
        return self.guard(notice, fr.BLOGGER, status)

    def merged_notice(self, own):
        """윗 알림 — 글 검토의 알림(`own`)이 지금 글·상태에서 참이면 그것, 아니면 같은 글에 대해 Pages·Blogger 가 낸 알림 중 **지금 화면에 그 구역이 있고** 참인 것. 모두 아니면 None.
        Pages 는 올린 직후 알림 대신 결과 카드를 두므로(`pages.result`) 병합 기다리는 글의 결과 카드가 있으면 그 문장이 같은 사실로 윗 알림이 된다."""
        app = self.app
        posts, detail = app.posts, app.posts.detail
        if detail is None or posts.open_id is None or posts.detail_state != "normal":
            return own
        _platform, family, status = self._selected()
        candidates = [(own, family, status)]
        pages, project = app.pages, detail.project_id
        pages_status = pr.status_of(detail)
        editing = bool(posts.edit_mode)                              # 글을 고치는 동안에는 Pages 구역도 Blogger 카드도 그려지지 않는다(`bar_view` 의 editing 갈래)
        if not editing and family == fr.PAGES:                       # Pages 구역은 Pages 칩에서만 그려진다 — 다른 칩 화면에 그 구역의 단추를 부르는 알림이 남지 않게(문서의 알림의 정직 소절)
            if pages.notice is not None and pages.notice[2] == project:
                candidates.append(({"level": pages.notice[0], "text": pages.notice[1]}, fr.PAGES, pages_status))
            elif pages.result is not None and pages.result.get("id") == project:
                candidates.append(({"level": "ok", "text": T["pg_result_text"]}, fr.PAGES, pages_status))
        blogger = app.blogger
        slot_status = self._slot_status()
        if not editing and self.follow == posts.open_id and blogger.post_notice and slot_status is not None and blogger.opens().blogger_login:      # 줄이 Blogger 카드를 따라갈 때만 — 칩을 누르면 줄과 함께 돌아간다
            candidates.append(({"level": blogger.post_notice[0], "text": blogger.post_notice[1]}, fr.BLOGGER, slot_status))
        for notice, fam, stat in candidates:
            checked = self.guard(notice, fam, stat)
            if checked is not None:
                return self._honest_review(checked)
        return None

    # ---- 고정 줄 -----------------------------------------------------------------------------------------------------------------------
    def apply(self, view):
        """글 검토 화면 뷰모델에 윗 알림(걸러 모은 것)과 고정 줄(`flow`)을 얹는다 — 목록에서는 그대로 두고 `flow` 는 None."""
        if view.get("mode") != "detail" or view.get("detail") is None:
            return {**view, "flow": None}
        return {**view, "notice": self.merged_notice(view.get("notice")), "flow": self.bar_view(view)}

    def _pages_inputs(self, detail):
        """Pages 구역의 단추들과 고정 줄이 보는 연결·읽기·가득 값(구역 뷰모델과 같은 함수에서 읽는다)."""
        pages, posts = self.app.pages, self.app.posts
        rows = posts.data.rows if posts.data is not None else ()
        area = pages.area_view(detail, rows)
        buttons = {item["name"]: item for item in (area["buttons"] if area is not None else ())}
        return {"buttons": buttons, "connected": bool(pages.connected()), "reading": bool(pages.reading_now()), "limit": pr.pending_count(rows) >= pr.MERGE_LIMIT}

    def _ctx_posts(self, panel, world, detail):
        """Pages·네이버 쪽 맥락 — 검토 카드·구역·복사 패키지 카드가 이미 정한 값만 읽는다."""
        posts = self.app.posts
        result = panel.get("result")
        review = result["state"] if result is not None else "none"
        blocks, fix = (), None
        if review == "ready" and posts.review is not None:
            blocks = rules.review_blocks(posts.review)
        for section in (result["sections"] if result is not None else ()):
            if section.get("fix") is not None:
                fix = section["fix"]
                break
        package = panel.get("package")
        inputs = self._pages_inputs(detail) if panel["platform"] == "github_pages" else {"buttons": {}, "connected": True, "reading": False, "limit": False}
        ctx = fr.Ctx(review=review, blocks=blocks, fix=fix is not None, profile=bool(panel["profile_missing"]), push=world.pages_push, site=world.pages_site, connected=inputs["connected"], reading=inputs["reading"],
                     limit=inputs["limit"], package="missing" if (package is not None and package.get("mode") == "missing") else "ok", draft=world.blogger_draft)
        return ctx, {"panel": panel, "fix": fix, "package": package, "area": inputs["buttons"], "card": None}

    def _ctx_blogger(self, card, world):
        """Blogger 쪽 맥락 — 카드가 이미 정한 값(검토 중·낡음·요약 없음·막힘·저장 꺼짐 이유)만 읽는다."""
        panel, blogger = card["panel"], self.app.blogger
        pending = blogger.pending
        if panel["working"] and pending is not None and pending.get("kind") == "review":
            review = "running"
        elif panel["stale"]:
            review = "stale"
        elif panel["status"] == st.REVIEW_REQUIRED and panel["summary"] is None:
            review = "none"
        else:
            review = "ready"
        blocks = br.health_blocks(blogger.post) if review == "ready" and panel["status"] == st.REVIEW_REQUIRED else ()
        save_why = panel["save"].get("why", "") if panel["save"].get("visible") else ""
        connected = not (save_why and save_why in {T[key] for key in CONNECTION_REASONS})
        blog_id = not (bool(panel.get("blog_missing")) and not connected)          # 번호 없음은 연결 이유일 때만 갈래를 바꾼다(바쁨·복원 중 표시 그대로)
        ctx = fr.Ctx(review=review, blocks=blocks, fix=False, profile=False, push=world.pages_push, site=world.pages_site, connected=connected, reading=False, limit=False, package="ok", draft=world.blogger_draft, blog_id=blog_id)
        return ctx, {"panel": None, "fix": None, "package": None, "area": {}, "card": panel}

    @staticmethod
    def _find_control(action, sources):
        """표의 단추 이름 → 이미 있는 단추의 값(없으면 None). `sources` 는 이 화면의 카드들이 만든 값들이다."""
        name = action.name
        if action.source == "nav":                                           # 메뉴 이동 단추(블로그 관리로 가기) — 이 화면의 카드에는 없어 글자표의 값으로 만든다(설정으로 가기와 같은 이동, 새 쓰기 없음)
            return {"text": T["flow_go_blogs"], "a11y": T["flow_go_blogs_a11y"], "enabled": True, "why": ""}
        if action.source == "panel":
            return _control(name, sources["panel"].get(name))
        if action.source == "fix":
            fix = sources["fix"]
            return None if fix is None else {"text": fix["text"], "a11y": fix["a11y"], "enabled": bool(fix["enabled"]), "why": ""}
        if action.source == "area":
            return _control(name, sources["area"].get(name))
        if action.source == "package":
            package = sources["package"] or {}
            if name == "all":
                found = next((item for item in package.get("copies", ()) if item["kind"] == "all"), None)
                return None if found is None else {"text": found["text"], "a11y": found["a11y"], "enabled": bool(found["enabled"]), "why": ""}
            return _control(name, package.get(name))
        return _control(name, (sources["card"] or {}).get(name))

    def _action_view(self, step, sources):
        """다음 할 일 단추 — 표가 가리키는 이미 있는 단추가 있을 때만(없으면 None). `call` 은 셸의 같은 메서드를, `goto` 는 그 단추로 데려가는 일을 한다."""
        name = fr.STEPS[step][1]
        if not name:
            return None
        action = fr.ACTIONS[name]
        control = self._find_control(action, sources)
        if control is None:
            return None
        values = {"@platform": (sources["panel"] or {}).get("platform"), "@focus": (sources["fix"] or {}).get("focus")}
        args = [values.get(item, item) for item in action.args]
        enabled = control["enabled"]
        why = control["why"] or ("" if enabled else T["flow_bar_busy"])
        text = control["text"]
        a11y = control["a11y"] if action.mode == "call" else T["flow_bar_go_a11y"].format(name=control["text"])
        return {"name": name, "mode": action.mode, "target": action.target, "args": args, "text": text, "a11y": a11y, "enabled": enabled, "why": why, "focus_key": "flow:action"}

    def bar_view(self, view):
        """글 상세 위 고정 줄의 뷰모델 — 글 상세가 아니면 None. 글을 읽는 중·못 읽었으면 `목록으로` 하나만 있다(`mode` 가 `minimal`)."""
        detail_vm = view.get("detail")
        if view.get("mode") != "detail" or detail_vm is None:
            return None
        back = detail_vm["back"]
        if detail_vm.get("state") != "normal":
            return {"mode": "minimal", "back": back, "title": "", "a11y": back["a11y"]}
        app, posts = self.app, self.app.posts
        detail, world = posts.detail, self.world()
        panel = detail_vm["review"]["panel"]
        card = None
        if self.follow is not None and self.follow == posts.open_id and world is not None:
            shown = app.blogger.post_card_view(detail.project_id, detail.revision)
            if shown is not None and shown.get("state") == "normal" and shown.get("panel") is not None:
                card = shown
        if card is not None:
            slot = card["panel"]["slot"]
            platform, family, status = slot, fr.BLOGGER, card["panel"]["status"]
            channel = rules.platform_name(slot)
            ctx, sources = self._ctx_blogger(card, world)
        else:
            platform, family, status = panel["platform"], fr.family_of(panel["platform"]), panel["status"]
            channel = panel["name"]
            ctx, sources = self._ctx_posts(panel, world, detail)
        step = fr.EDITING if posts.edit_mode else fr.step_for(family, status, ctx)
        items, stage_now = fr.stage_items(family, status)
        row = fr.row_of(family, status)
        sentence = T[fr.STEPS[step][0]] if step is not None else ""
        action = None if (step is None or posts.edit_mode) else self._action_view(step, sources)
        return {"mode": "full", "back": back, "title": detail_vm["title"], "channel": channel, "platform": platform, "family": family, "status": status, "step": step, "tone": row.tone if row is not None else "info",
                "stages": items, "stages_a11y": T["flow_stages_a11y"].format(channel=channel), "stage_now": stage_now, "next_label": T["flow_next_label"], "next": sentence, "action": action,
                "a11y": T["flow_bar_a11y"].format(channel=channel, stage=stage_now, next=sentence), "busy": bool(posts.busy)}


__all__ = ["CONNECTION_REASONS", "FlowGuide", "World"]
