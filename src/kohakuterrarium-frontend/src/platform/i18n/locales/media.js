// Shared media strings for the host-neutral resolver (``chat.media.*``).
//
// Kept as one small table merged into each locale by ``./index.js`` so every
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
    "chat.media.notReady": "Wait for the Session to be ready before loading media",
    "chat.media.prepareFailed": "Could not load {name}",
    "chat.media.superseded": "Media ownership changed",
    "chat.media.loading": "Loading media…",
    "chat.media.open": "Open",
    "chat.media.save": "Save",
    "chat.media.videoUnavailable": "This video could not be played",
    "chat.media.unavailable": "Media unavailable",
  },
  "zh-CN": {
    "chat.media.notReady": "请等待会话就绪后再加载媒体",
    "chat.media.prepareFailed": "无法加载 {name}",
    "chat.media.superseded": "媒体归属已变更",
    "chat.media.loading": "正在加载媒体…",
    "chat.media.open": "打开",
    "chat.media.save": "保存",
    "chat.media.videoUnavailable": "此视频无法播放",
    "chat.media.unavailable": "媒体不可用",
  },
  "zh-TW": {
    "chat.media.notReady": "請等待工作階段就緒後再載入媒體",
    "chat.media.prepareFailed": "無法載入 {name}",
    "chat.media.superseded": "媒體歸屬已變更",
    "chat.media.loading": "正在載入媒體…",
    "chat.media.open": "開啟",
    "chat.media.save": "儲存",
    "chat.media.videoUnavailable": "此影片無法播放",
    "chat.media.unavailable": "媒體無法使用",
  },
  ja: {
    "chat.media.notReady": "メディアの読み込みは、セッションの準備ができてからにしてください",
    "chat.media.prepareFailed": "{name} を読み込めませんでした",
    "chat.media.superseded": "メディアの持ち主が変わりました",
    "chat.media.loading": "メディアを読み込み中…",
    "chat.media.open": "開く",
    "chat.media.save": "保存",
    "chat.media.videoUnavailable": "この動画を再生できませんでした",
    "chat.media.unavailable": "メディアを表示できません",
  },
  ko: {
    "chat.media.notReady": "세션이 준비된 뒤 미디어를 불러오세요",
    "chat.media.prepareFailed": "{name}을(를) 불러오지 못했습니다",
    "chat.media.superseded": "미디어 소유자가 바뀌었습니다",
    "chat.media.loading": "미디어를 불러오는 중…",
    "chat.media.open": "열기",
    "chat.media.save": "저장",
    "chat.media.videoUnavailable": "이 동영상을 재생하지 못했습니다",
    "chat.media.unavailable": "미디어를 표시할 수 없습니다",
  },
  de: {
    "chat.media.notReady": "Warte mit dem Laden von Medien, bis die Sitzung bereit ist",
    "chat.media.prepareFailed": "{name} konnte nicht geladen werden",
    "chat.media.superseded": "Die Medien gehören inzwischen woandershin",
    "chat.media.loading": "Medien werden geladen…",
    "chat.media.open": "Öffnen",
    "chat.media.save": "Speichern",
    "chat.media.videoUnavailable": "Dieses Video konnte nicht abgespielt werden",
    "chat.media.unavailable": "Medien nicht verfügbar",
  },
}
