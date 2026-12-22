import overlays from "./overlays"
import sessionOpen from "./sessionOpen"
import chatView from "./chatView"
import density from "./density"
import interactions from "./interactions"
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
import library from "./library"
import drives from "./drives"

// ``media``/``links``/``slash``/``messageActions`` carry genuine
// ``chat.media.*`` / ``chat.link.*`` / ``chat.slash.error`` / ``chat.copy*``
// translations for en / zh-CN / zh-TW (the resolver's own locale set); the
// remaining dictionaries fall back to the English table through
// ``resolveMessage`` exactly like every other key.
export const messages = {
  en: {
    ...en,
    ...overlays.en,
    ...sessionOpen.en,
    ...chatView.en,
    ...density.en,
    ...interactions.en,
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
    ...library.en,
    ...drives.en,
    "settings.imageContext.title": "Codex image context (default 50)",
  },
  "zh-TW": {
    ...zhTW,
    ...overlays["zh-TW"],
    ...sessionOpen["zh-TW"],
    ...chatView["zh-TW"],
    ...density["zh-TW"],
    ...interactions["zh-TW"],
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
    ...library["zh-TW"],
    ...drives["zh-TW"],
    "settings.imageContext.title": "Codex 圖片上下文數量（預設 50）",
  },
  "zh-CN": {
    ...zhCN,
    ...overlays["zh-CN"],
    ...sessionOpen["zh-CN"],
    ...chatView["zh-CN"],
    ...density["zh-CN"],
    ...interactions["zh-CN"],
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
    ...library["zh-CN"],
    ...drives["zh-CN"],
    "settings.imageContext.title": "Codex 图片上下文数量（默认 50）",
  },
  ja: {
    ...ja,
    ...overlays.ja,
    ...sessionOpen.ja,
    ...chatView.ja,
    ...density.ja,
    ...interactions.ja,
    ...settingsModules.ja,
    ...viewProposals.ja,
    ...newSession.ja,
    ...projectDrag.ja,
    ...pearls.ja,
    ...library.ja,
    ...drives.ja,
  },
  de: {
    ...de,
    ...overlays.de,
    ...sessionOpen.de,
    ...chatView.de,
    ...density.de,
    ...interactions.de,
    ...settingsModules.de,
    ...viewProposals.de,
    ...newSession.de,
    ...projectDrag.de,
    ...pearls.de,
    ...library.de,
    ...drives.de,
  },
  ko: {
    ...ko,
    ...overlays.ko,
    ...sessionOpen.ko,
    ...chatView.ko,
    ...density.ko,
    ...interactions.ko,
    ...settingsModules.ko,
    ...viewProposals.ko,
    ...newSession.ko,
    ...projectDrag.ko,
    ...pearls.ko,
    ...library.ko,
    ...drives.ko,
  },
}
