// Shared media strings for the host-neutral resolver (``chat.media.*``).
//
// Kept as one small table merged into each locale by ``@/platform/i18n/locales/index.js`` so every
// supported dictionary carries genuine media text instead of silently falling
// back to the English table. The English values are also the resolver's
// fallback, so a partially translated locale still reads coherently.
//
// ``open``/``save``/``videoUnavailable``/``unavailable`` label the production
// media leaves (``VideoFilePreview.vue``, ``MediaPreview.js``) that BOTH hosts
// render, so a Chinese locale shows real controls instead of the hardcoded
// English defaults those components used to carry.
export default {
  en: {
    "chat.media.notReady": "The session is not ready yet. Wait a moment before loading media.",
    "chat.media.prepareFailed": "Could not load {name}",
    "chat.media.loading": "Loading media…",
    "chat.media.open": "Open",
    "chat.media.save": "Save",
    "chat.media.videoUnavailable": "This video could not be played",
    "chat.media.unavailable": "Media unavailable",
    "chat.media.pictureNotShown": "This picture could not be shown.",
  },
  "zh-CN": {
    "chat.media.notReady": "对话还没准备好，稍等一下再加载媒体。",
    "chat.media.prepareFailed": "无法加载 {name}",
    "chat.media.loading": "正在加载媒体…",
    "chat.media.open": "打开",
    "chat.media.save": "保存",
    "chat.media.videoUnavailable": "此视频无法播放",
    "chat.media.unavailable": "媒体不可用",
    "chat.media.pictureNotShown": "这张图片显示不出来。",
  },
  "zh-TW": {
    "chat.media.notReady": "對話還沒準備好，稍等一下再載入媒體。",
    "chat.media.prepareFailed": "無法載入 {name}",
    "chat.media.loading": "正在載入媒體…",
    "chat.media.open": "開啟",
    "chat.media.save": "儲存",
    "chat.media.videoUnavailable": "此影片無法播放",
    "chat.media.unavailable": "媒體無法使用",
    "chat.media.pictureNotShown": "這張圖片顯示不出來。",
  },
  ja: {
    "chat.media.notReady": "メディアの読み込みは、セッションの準備ができてからにしてください",
    "chat.media.prepareFailed": "{name} を読み込めませんでした",
    "chat.media.loading": "メディアを読み込み中…",
    "chat.media.open": "開く",
    "chat.media.save": "保存",
    "chat.media.videoUnavailable": "この動画を再生できませんでした",
    "chat.media.unavailable": "メディアを表示できません",
    "chat.media.pictureNotShown": "この画像を表示できませんでした",
  },
  ko: {
    "chat.media.notReady": "세션이 준비된 뒤 미디어를 불러오세요",
    "chat.media.prepareFailed": "{name}을(를) 불러오지 못했습니다",
    "chat.media.loading": "미디어를 불러오는 중…",
    "chat.media.open": "열기",
    "chat.media.save": "저장",
    "chat.media.videoUnavailable": "이 동영상을 재생하지 못했습니다",
    "chat.media.unavailable": "미디어를 표시할 수 없습니다",
    "chat.media.pictureNotShown": "이 이미지를 표시하지 못했습니다",
  },
  de: {
    "chat.media.notReady": "Warte mit dem Laden von Medien, bis die Sitzung bereit ist",
    "chat.media.prepareFailed": "{name} konnte nicht geladen werden",
    "chat.media.loading": "Medien werden geladen…",
    "chat.media.open": "Öffnen",
    "chat.media.save": "Speichern",
    "chat.media.videoUnavailable": "Dieses Video konnte nicht abgespielt werden",
    "chat.media.unavailable": "Medien nicht verfügbar",
    "chat.media.pictureNotShown": "Dieses Bild konnte nicht angezeigt werden",
  },
}
