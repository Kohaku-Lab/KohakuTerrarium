import { describe, expect, it } from "vitest"

import { LOCALE_DISPLAY_NAMES } from "@/stores/locale"

import {
  conflictCodeText,
  translate,
  translateDriveRegistrationDescription,
  translatePanelDescription,
  translatePanelLabel,
  translatePresetLabel,
  translateSkillDescription,
  translateSlashCommandDescription,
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
    expect(translate("de", "sessionViewer.tabs.trace")).toBe("Trace")
  })

  it("uses stable locale display names for the language selector", () => {
    expect(LOCALE_DISPLAY_NAMES.en).toBe("English")
    expect(LOCALE_DISPLAY_NAMES["zh-TW"]).toBe("繁體中文")
    expect(LOCALE_DISPLAY_NAMES["zh-CN"]).toBe("简体中文")
    expect(LOCALE_DISPLAY_NAMES.ja).toBe("日本語")
    expect(LOCALE_DISPLAY_NAMES.de).toBe("Deutsch")
    expect(LOCALE_DISPLAY_NAMES.ko).toBe("한국어")
  })

  it("translates registered panel and preset labels", () => {
    expect(translatePanelLabel("zh-CN", "chat")).toBe("聊天")
    expect(translatePresetLabel("zh-CN", "chat-focus")).toBe("聊天聚焦")
    expect(translatePanelLabel("ja", "chat")).toBe("チャット")
    expect(translatePanelLabel("ko", "chat")).toBe("채팅")
  })

  it("keeps the two status panels and the two activity panels apart in every locale", () => {
    for (const locale of ["en", "zh-CN", "zh-TW", "ja", "ko"]) {
      expect(translatePanelLabel(locale, "status-dashboard")).not.toBe(
        translatePanelLabel(locale, "status-tab"),
      )
      expect(translatePanelLabel(locale, "activity")).not.toBe(
        translatePanelLabel(locale, "editor-status"),
      )
    }
    expect(translatePanelLabel("en", "status-dashboard")).toBe("Overview")
    expect(translatePanelLabel("en", "activity")).toBe("Jobs")
    expect(translatePanelLabel("en", "state")).toBe("Creature State")
  })

  it("describes every user-facing panel in every locale", () => {
    const ids = [
      "chat",
      "status-dashboard",
      "status-tab",
      "monaco-editor",
      "files",
      "activity",
      "settings",
      "state",
      "creatures",
      "graph",
      "canvas",
      "debug",
      "terminal",
      "modules",
      "drives",
    ]
    for (const locale of ["en", "zh-CN", "zh-TW", "ja", "ko"]) {
      for (const id of ids) {
        expect(translatePanelDescription(locale, id), `${locale}/${id}`).toBeTruthy()
      }
    }
    // Hidden aliases carry no description.
    expect(translatePanelDescription("en", "file-tree", "")).toBe("")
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

  it("translates built-in slash command descriptions and falls back to the server text", () => {
    expect(
      translateSlashCommandDescription(
        "zh-CN",
        "btw",
        "builtin",
        null,
        "Ask a context-aware side question",
      ),
    ).toBe("就当前上下文提出旁支问题；--continue/--open/--stop JOB_ID")
    expect(
      translateSlashCommandDescription("zh-TW", "goal", "plugin", "goal", "Manage goals"),
    ).toBe("管理持久化目標驅動（set/show/list/pause/…）")
    expect(
      translateSlashCommandDescription(
        "en",
        "btw",
        "builtin",
        null,
        "Ask a context-aware side question",
      ),
    ).toBe("Ask a context-aware side question")
    expect(
      translateSlashCommandDescription(
        "ja",
        "btw",
        "builtin",
        null,
        "Ask a context-aware side question",
      ),
    ).toBe("今のコンテキストについて別の会話で質問（--continue/--open/--stop JOB_ID）")
    expect(
      translateSlashCommandDescription("zh-CN", "no-such-command", "builtin", null, "Server text"),
    ).toBe("Server text")
    expect(translateSlashCommandDescription("zh-CN", "", "builtin", null, "")).toBe("")
  })

  it("never translates third-party commands that share a built-in command name", () => {
    const fallback = "Third-party side question"
    expect(translateSlashCommandDescription("zh-CN", "btw", "package", "demo-pack", fallback)).toBe(
      fallback,
    )
    expect(translateSlashCommandDescription("zh-CN", "btw", "constructor", null, fallback)).toBe(
      fallback,
    )
    expect(translateSlashCommandDescription("zh-CN", "btw", "runtime", null, fallback)).toBe(
      fallback,
    )
    expect(
      translateSlashCommandDescription("zh-CN", "btw", "plugin", "demo-plugin", fallback),
    ).toBe(fallback)
    expect(
      translateSlashCommandDescription("zh-TW", "goal", "plugin", "demo-plugin", fallback),
    ).toBe(fallback)
    expect(translateSlashCommandDescription("zh-CN", "btw", "plugin", null, fallback)).toBe(
      fallback,
    )
  })

  it("ships a zh-CN and zh-TW description for every built-in slash command", () => {
    // Mirrors _BUILTIN_COMMAND_NAMES in
    // tests/unit/terrarium/service/test_command_inventory.py; /goal is the
    // command contributed by the built-in goal plugin.
    const builtinNames = [
      "branch",
      "btw",
      "channels",
      "clear",
      "compact",
      "drives",
      "edit",
      "env",
      "exit",
      "fork",
      "help",
      "jobs",
      "model",
      "module",
      "plugin",
      "regen",
      "repair-images",
      "scratchpad",
      "settings",
      "skill",
      "spawn",
      "start",
      "status",
      "stop",
      "system_prompt",
      "tool_options",
      "triggers",
      "workspace",
    ]
    for (const locale of ["zh-CN", "zh-TW"]) {
      for (const name of builtinNames) {
        const fallback = `server:${name}`
        const translated = translateSlashCommandDescription(locale, name, "builtin", null, fallback)
        expect(translated, `${locale}/${name}`).not.toBe(fallback)
        expect(translated.trim(), `${locale}/${name}`).toBeTruthy()
      }
      expect(
        translateSlashCommandDescription(locale, "goal", "plugin", "goal", "server:goal"),
        `${locale}/goal`,
      ).not.toBe("server:goal")
    }
  })

  it("picks skill descriptions from description_i18n and falls back to description", () => {
    const descriptionI18n = { "zh-CN": "审查改动", "zh-TW": "審查改動" }
    expect(translateSkillDescription("zh-CN", descriptionI18n, "Review the change")).toBe(
      "审查改动",
    )
    expect(translateSkillDescription("zh-TW", descriptionI18n, "Review the change")).toBe(
      "審查改動",
    )
    expect(translateSkillDescription("en", descriptionI18n, "Review the change")).toBe(
      "Review the change",
    )
    expect(translateSkillDescription("ja", descriptionI18n, "Review the change")).toBe(
      "Review the change",
    )
    expect(translateSkillDescription("zh-CN", undefined, "Review the change")).toBe(
      "Review the change",
    )
    expect(translateSkillDescription("zh-CN", "not-a-map", "Review the change")).toBe(
      "Review the change",
    )
    expect(translateSkillDescription("zh-CN", { "zh-CN": "   " }, "Review the change")).toBe(
      "Review the change",
    )
  })
})
