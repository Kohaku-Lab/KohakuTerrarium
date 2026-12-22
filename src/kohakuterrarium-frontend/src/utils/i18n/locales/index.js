import overlays from "./overlays"
import en from "./en"
import zhTW from "./zh-TW"
import zhCN from "./zh-CN"
import ja from "./ja"
import de from "./de"
import ko from "./ko"
import media from "./media"
import links from "./links"
import slash from "./slash"
import messageActions from "./messageActions"
import lab from "./lab"
import studioApp from "./studioApp"
import settingsModels from "./settingsModels"
import settingsModules from "./settingsModules"
import viewProposals from "./viewProposals"
import newSession from "./newSession"
import projectDrag from "./projectDrag"
import pearls from "./pearls"

// ``media``/``links``/``slash``/``messageActions`` carry genuine
// ``chat.media.*`` / ``chat.link.*`` / ``chat.slash.error`` / ``chat.copy*``
// translations for en / zh-CN / zh-TW (the resolver's own locale set); the
// remaining dictionaries fall back to the English table through
// ``resolveMessage`` exactly like every other key.
export const messages = {
  en: {
    ...en,
    ...overlays.en,
    ...media.en,
    ...links.en,
    ...slash.en,
    ...messageActions.en,
    ...lab.en,
    ...studioApp.en,
    ...settingsModels.en,
    ...settingsModules.en,
    ...viewProposals.en,
    ...newSession.en,
    ...projectDrag.en,
    ...pearls.en,
    "settings.imageContext.title": "Codex image context (default 50)",
  },
  "zh-TW": {
    ...zhTW,
    ...overlays["zh-TW"],
    ...media["zh-TW"],
    ...links["zh-TW"],
    ...slash["zh-TW"],
    ...messageActions["zh-TW"],
    ...lab["zh-TW"],
    ...studioApp["zh-TW"],
    ...settingsModels["zh-TW"],
    ...settingsModules["zh-TW"],
    ...viewProposals["zh-TW"],
    ...newSession["zh-TW"],
    ...projectDrag["zh-TW"],
    ...pearls["zh-TW"],
    "settings.imageContext.title": "Codex 圖片上下文數量（預設 50）",
  },
  "zh-CN": {
    ...zhCN,
    ...overlays["zh-CN"],
    ...media["zh-CN"],
    ...links["zh-CN"],
    ...slash["zh-CN"],
    ...messageActions["zh-CN"],
    ...lab["zh-CN"],
    ...studioApp["zh-CN"],
    ...settingsModels["zh-CN"],
    ...settingsModules["zh-CN"],
    ...viewProposals["zh-CN"],
    ...newSession["zh-CN"],
    ...projectDrag["zh-CN"],
    ...pearls["zh-CN"],
    "settings.imageContext.title": "Codex 图片上下文数量（默认 50）",
  },
  ja: {
    ...ja,
    ...overlays.ja,
    ...settingsModules.ja,
    ...viewProposals.ja,
    ...newSession.ja,
    ...projectDrag.ja,
    ...pearls.ja,
  },
  de: {
    ...de,
    ...overlays.de,
    ...settingsModules.de,
    ...viewProposals.de,
    ...newSession.de,
    ...projectDrag.de,
    ...pearls.de,
  },
  ko: {
    ...ko,
    ...overlays.ko,
    ...settingsModules.ko,
    ...viewProposals.ko,
    ...newSession.ko,
    ...projectDrag.ko,
    ...pearls.ko,
  },
}
