"""'쇼츠로 보내기'(② 초안 작성 화면의 오른쪽 `쇼츠로 보내기` 카드·확인 창·상태)의 문구 — `text.py` 의 `T` 에 합쳐진다(`T.update(SHORTS_T)`).
쉬운 한국어(해요체)로 쓰고, 결과를 약속하는 표현(`FORBIDDEN`)·영문 오류 코드·경로·요청 번호는 넣지 않는다.
"""
from __future__ import annotations

SHORTS_T = {
    "shorts_card_title": "쇼츠로 보내기",
    "shorts_card_note": "지금 제목·본문과 확인한 사진을 크루에 보내 짧은 세로 영상을 만들어요. 이 컴퓨터 안의 폴더로만 보내요.",
    "shorts_btn": "쇼츠로 보내기", "shorts_btn_again": "다시 보내기",
    "shorts_btn_a11y": "쇼츠로 보내기 — 확인 창을 열고 요청 보내기", "shorts_again_a11y": "쇼츠 다시 보내기 — 확인 창을 열고 요청 보내기",
    "shorts_state_a11y": "쇼츠 요청 상태: {text}",
    "shorts_queued": "크루에 보냈어요 · 기다리는 중", "shorts_in_progress": "크루가 쇼츠 영상을 만들고 있어요",
    "shorts_completed": "쇼츠 영상이 완성됐어요 · 영상 파일을 확인하고 있어요",
    "shorts_completed_ready": "쇼츠 영상이 완성됐어요 · 완성 영상 열기로 바로 볼 수 있어요",
    "shorts_open_btn": "완성 영상 열기", "shorts_open_a11y": "완성된 쇼츠 영상을 기본 영상 프로그램으로 열기",
    "shorts_output_missing": "완성된 쇼츠 영상 파일을 확인할 수 없어요",
    "shorts_open_failed": "완성된 영상을 열지 못했어요 · 저장 폴더에서 직접 확인해 주세요",
    "shorts_close_btn": "닫기", "shorts_close_a11y": "끝난 쇼츠 요청 상태 닫기",
    "shorts_failed": "쇼츠 영상을 만들지 못했어요 · 다시 보낼 수 있어요",
    "shorts_timeout": "시간이 지났어요 · 크루가 켜져 있는지 확인한 뒤 다시 보내 주세요",
    "shorts_unverified": "받은 쇼츠 결과를 확인할 수 없어요",
    "shorts_send_failed": "쇼츠 요청을 보내지 못했어요 · 다시 시도할 수 있어요",
    "shorts_waiting_why": "쇼츠를 만드는 중이에요", "shorts_need_draft": "쇼츠로 보내려면 먼저 초안을 만들어 주세요",
    "shorts_need_more": "본문을 세 문장 이상 쓰면 쇼츠로 보낼 수 있어요",
    "shorts_dialog_title": "쇼츠로 보낼까요?",
    "shorts_dialog_body_with": "지금 제목·본문을 문장 {n}개로 나눠 보내요. 확인한 사진 {m}장도 함께 보내요. 이 컴퓨터 안의 쇼츠 폴더로만 보내고 밖으로 내보내지 않아요.",
    "shorts_dialog_body_plain": "지금 제목·본문을 문장 {n}개로 나눠 보내요. 사진 없이 글만 보내요. 이 컴퓨터 안의 쇼츠 폴더로만 보내고 밖으로 내보내지 않아요.",
    "shorts_list_title": "보낼 대본 문장 — 보내지 않을 문장은 체크를 풀어 주세요",
    "shorts_sentence_a11y": "대본 {n}번 문장: {text}",
    "shorts_preview_title": "사진 배치 미리보기",
    "shorts_preview_note": "고른 문장 순서대로 확인한 사진을 앞에서부터 하나씩 붙여요. 사진보다 문장이 많으면 남는 문장은 이미지 없이 자동 장면으로 채워요.",
    "shorts_photo_slot": "사진 {n}",
    "shorts_no_photo": "이미지 없음 · 자동 장면",
    "shorts_select_min": "최소 세 문장을 선택해 주세요 — 쇼츠 대본은 세 문장부터 보낼 수 있어요",
    "shorts_ok": "보내기", "shorts_cancel": "그만두기",
}

__all__ = ["SHORTS_T"]
