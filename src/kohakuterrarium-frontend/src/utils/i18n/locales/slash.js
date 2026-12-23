// Shared slash-menu strings: the failure string (``chat.slash.error``) and the
// built-in command descriptions (``chat.slash.command.<name>.description``).
//
// Kept as one small table merged into each locale by ``./index.js`` so the one
// production SlashCommandMenu — rendered by BOTH the Dashboard and the VS Code
// webview — surfaces a genuine inventory failure instead of folding it into the
// empty state (``chat.slash.empty``). The English value is also the fallback for
// a partially translated locale. Command descriptions exist for zh-CN and zh-TW
// only; en / ja / de / ko fall back to the server's description.
export default {
  en: {
    "chat.slash.error": "Could not load commands and skills",
  },
  "zh-CN": {
    "chat.slash.error": "无法加载命令和技能",
  },
  "zh-TW": {
    "chat.slash.error": "無法載入命令與技能",
  },
  ja: {
    "chat.slash.error": "コマンドとスキルを読み込めませんでした",
  },
  ko: {
    "chat.slash.error": "명령과 스킬을 불러오지 못했습니다",
  },
  de: {
    "chat.slash.error": "Befehle und Skills konnten nicht geladen werden",
  },
}
