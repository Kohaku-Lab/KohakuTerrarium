import { beforeAll, describe, expect, it } from "vitest"

import { loadLocale, messages } from "@/platform/i18n/locales"

import { translate, translateDescription, translateStarterText } from "./i18n"
import { LANGUAGES } from "@/platform/i18n/languages"

beforeAll(() => Promise.all(LANGUAGES.map(loadLocale)))

describe("i18n helpers", () => {
  it("translates plain string keys", () => {
    expect(translate("zh-CN", "common.settings")).toBe("设置")
    expect(translate("zh-TW", "common.settings")).toBe("設定")
    expect(translate("ja", "common.settings")).toBe("設定")
    expect(translate("ko", "common.settings")).toBe("설정")
  })

  it("interpolates message parameters", () => {
    expect(translate("zh-CN", "sessions.total", { count: 12 })).toBe("共 12 个对话")
    expect(translate("zh-TW", "sessions.total", { count: 12 })).toBe("共 12 段對話")
    expect(translate("ja", "sessions.total", { count: 12 })).toBe("全 12 件のセッション")
    expect(translate("ko", "sessions.total", { count: 12 })).toBe("총 12개 세션")
  })

  it("falls back to english for unknown locale", () => {
    expect(translate("fr", "common.settings")).toBe("Settings")
  })

  it("supports german translations and english fallback for missing german keys", () => {
    expect(translate("de", "common.settings")).toBe("Einstellungen")
    expect(translate("de", "chat.sendMessage")).toBe("Nachricht senden")
    expect(translate("de", "sessionViewer.tabs.trace")).toBe("Ablauf")
    messages.en["test.onlyEnglish"] = "Only English"
    try {
      expect(translate("de", "test.onlyEnglish")).toBe("Only English")
    } finally {
      delete messages.en["test.onlyEnglish"]
    }
  })

  it("translates starter labels and summaries and falls back to server text when missing", () => {
    expect(translateStarterText("zh-CN", "creatures", "coder", "label", "Work in a folder")).toBe(
      messages["zh-CN"]["studio.starters.creatures.coder.label"],
    )
    expect(translateStarterText("zh-CN", "creatures", "coder", "summary", "Edits files.")).toBe(
      messages["zh-CN"]["studio.starters.creatures.coder.summary"],
    )
    expect(translateStarterText("zh-TW", "creatures", "coder", "label", "Work in a folder")).toBe(
      "在資料夾裡工作",
    )
    expect(translateStarterText("en", "creatures", "coder", "label", "Work in a folder")).toBe(
      "Work in a folder",
    )
    expect(translateStarterText("zh-CN", "creatures", "unknown_starter", "label", "Custom")).toBe(
      "Custom",
    )
  })

  it("picks the description of a command or skill from description_i18n and falls back to description", () => {
    const descriptionI18n = { "zh-CN": "审查改动", "zh-TW": "審查改動" }
    expect(translateDescription("zh-CN", descriptionI18n, "Review the change")).toBe("审查改动")
    expect(translateDescription("zh-TW", descriptionI18n, "Review the change")).toBe("審查改動")
    expect(translateDescription("en", descriptionI18n, "Review the change")).toBe(
      "Review the change",
    )
    expect(translateDescription("ja", descriptionI18n, "Review the change")).toBe(
      "Review the change",
    )
    expect(translateDescription("zh-CN", undefined, "Review the change")).toBe("Review the change")
    expect(translateDescription("zh-CN", "not-a-map", "Review the change")).toBe(
      "Review the change",
    )
    expect(translateDescription("zh-CN", { "zh-CN": "   " }, "Review the change")).toBe(
      "Review the change",
    )
  })
})
