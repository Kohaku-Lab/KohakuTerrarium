// Shared slash-menu strings: the failure string (``chat.slash.error``), the
// headings of the session chat's groups and the mark of a command that opens a page.
//
// Kept as one small table merged into each locale by ``@/platform/i18n/locales/index.js`` so the one
// production SlashCommandMenu — rendered by BOTH the Dashboard and the VS Code
// webview — surfaces a genuine inventory failure instead of folding it into the
// empty state (``chat.slash.empty``). The English value is also the fallback for
// a partially translated locale. ``serverWords.js`` holds the descriptions.
export default {
  en: {
    "chat.slash.error": "Could not load commands and skills",
    "chat.slash.opens": "Opens in the app",
    "chat.slash.group.used": "Used most",
    "chat.slash.group.talk": "Conversation",
    "chat.slash.group.session": "Session",
    "chat.slash.group.setup": "Setup",
    "chat.slash.group.more": "From extensions",
  },
  "zh-CN": {
    "chat.slash.error": "无法加载命令和技能",
    "chat.slash.opens": "在应用中打开",
    "chat.slash.group.used": "最常用",
    "chat.slash.group.talk": "聊天",
    "chat.slash.group.session": "对话",
    "chat.slash.group.setup": "设置",
    "chat.slash.group.more": "来自扩展",
  },
  "zh-TW": {
    "chat.slash.error": "無法載入指令和 skill",
    "chat.slash.opens": "在 App 裡打開",
    "chat.slash.group.used": "最常用",
    "chat.slash.group.talk": "對話",
    "chat.slash.group.session": "對話",
    "chat.slash.group.setup": "設定",
    "chat.slash.group.more": "來自擴充功能",
  },
  ja: {
    "chat.slash.error": "コマンドとスキルを読み込めませんでした",
    "chat.slash.opens": "アプリ内で開きます",
    "chat.slash.group.used": "よく使うもの",
    "chat.slash.group.talk": "会話",
    "chat.slash.group.session": "セッション",
    "chat.slash.group.setup": "設定",
    "chat.slash.group.more": "拡張機能から",
  },
  ko: {
    "chat.slash.error": "명령과 스킬을 불러오지 못했습니다",
    "chat.slash.opens": "앱에서 열기",
    "chat.slash.group.used": "자주 쓰는 항목",
    "chat.slash.group.talk": "대화",
    "chat.slash.group.session": "세션",
    "chat.slash.group.setup": "설정",
    "chat.slash.group.more": "확장",
  },
  de: {
    "chat.slash.error": "Befehle und Skills konnten nicht geladen werden",
    "chat.slash.opens": "Öffnet sich in der App",
    "chat.slash.group.used": "Am häufigsten verwendet",
    "chat.slash.group.talk": "Gespräch",
    "chat.slash.group.session": "Sitzung",
    "chat.slash.group.setup": "Einrichtung",
    "chat.slash.group.more": "Aus Erweiterungen",
  },
}
