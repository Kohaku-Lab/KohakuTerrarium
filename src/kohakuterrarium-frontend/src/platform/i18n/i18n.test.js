import { describe, expect, it } from "vitest"

import { LOCALE_DISPLAY_NAMES } from "@/platform/i18n/locale"
import { messages } from "@/platform/i18n/locales"

import {
  conflictCodeText,
  translate,
  translateDescription,
  translateDriveRegistrationDescription,
  translateStarterText,
} from "./i18n"

describe("i18n helpers", () => {
  it("localizes every clear-the-way conflict code in en/zh-CN/zh-TW", () => {
    const codes = [
      "turn_active",
      "input_queued",
      "compaction_running",
      "jobs_running",
      "interrupt_settling",
      "turn_finishing",
      "paused",
      "not_running",
    ]
    for (const locale of ["en", "zh-CN", "zh-TW"]) {
      for (const code of codes) {
        const text = conflictCodeText(locale, code)
        expect(text, `${locale}/${code}`).toBeTruthy()
        expect(text).not.toBe(`chat.conflict.${code}`)
      }
    }
    expect(conflictCodeText("en", "unknown_code")).toBe(null)
    expect(conflictCodeText("en", null)).toBe(null)
    // Unlisted locales fall back to English text.
    expect(conflictCodeText("fr", "turn_active")).toBe(conflictCodeText("en", "turn_active"))
  })

  it("translates the PR2 waiting-phase keys", () => {
    for (const locale of ["zh-CN", "zh-TW"]) {
      expect(translate(locale, "chat.phase.stopping")).not.toBe("chat.phase.stopping")
    }
  })

  it("translates plain string keys", () => {
    expect(translate("zh-CN", "common.settings")).toBe("设置")
    expect(translate("zh-TW", "common.settings")).toBe("設定")
    expect(translate("ja", "common.settings")).toBe("設定")
    expect(translate("ko", "common.settings")).toBe("설정")
  })

  it("has its own loading text for the folder picker in every locale", () => {
    const texts = Object.keys(LOCALE_DISPLAY_NAMES).map((locale) =>
      translate(locale, "studio.picker.loading"),
    )
    expect(texts).not.toContain("studio.picker.loading")
    expect(new Set(texts).size).toBe(texts.length)
  })

  it("interpolates message parameters", () => {
    expect(translate("zh-CN", "sessions.total", { count: 12 })).toBe("共 12 个会话")
    expect(translate("zh-TW", "sessions.total", { count: 12 })).toBe("共 12 個工作階段")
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

  it("uses stable locale display names for the language selector", () => {
    expect(LOCALE_DISPLAY_NAMES.en).toBe("English")
    expect(LOCALE_DISPLAY_NAMES["zh-TW"]).toBe("繁體中文")
    expect(LOCALE_DISPLAY_NAMES["zh-CN"]).toBe("简体中文")
    expect(LOCALE_DISPLAY_NAMES.ja).toBe("日本語")
    expect(LOCALE_DISPLAY_NAMES.de).toBe("Deutsch")
    expect(LOCALE_DISPLAY_NAMES.ko).toBe("한국어")
  })

  it("translates starter labels and summaries and falls back to server text when missing", () => {
    expect(translateStarterText("zh-CN", "creatures", "coder", "label", "Work in a folder")).toBe(
      "在文件夹里干活",
    )
    expect(translateStarterText("zh-CN", "creatures", "coder", "summary", "Edits files.")).toBe(
      "在工作目录里读取、编辑和运行文件，还带一个负责探索的助手。",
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

  it("translates built-in Drive registration descriptions and falls back to server text", () => {
    expect(
      translateDriveRegistrationDescription(
        "zh-CN",
        "generic",
        "Opaque-spec drive with manual terminal proposals.",
      ),
    ).toBe("不透明规格的驱动，需手动提交终态提议。")
    expect(
      translateDriveRegistrationDescription("zh-TW", "goal", "Durable objective pursuit policy."),
    ).toBe("持久目標推進策略。")
    expect(
      translateDriveRegistrationDescription("en", "goal", "Durable objective pursuit policy."),
    ).toBe("Durable objective pursuit policy.")
    expect(
      translateDriveRegistrationDescription("zh-CN", "custom_kind", "Custom server description."),
    ).toBe("Custom server description.")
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
