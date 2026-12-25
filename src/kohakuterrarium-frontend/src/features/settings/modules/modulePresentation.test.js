import { beforeAll, describe, expect, it } from "vitest"

import { moduleDescription, modulePresentation } from "./modulePresentation"
import { SUPPORTED_LOCALES } from "@/platform/i18n/locale"
import { translate, translateDescription } from "@/platform/i18n/i18n"
import { loadLocale, messages } from "@/platform/i18n/locales"
import strings from "@/platform/i18n/locales/settingsModules"

beforeAll(() => Promise.all(SUPPORTED_LOCALES.map(loadLocale)))

const tFor = (locale) => (key, params) => translate(locale, key, params)
const say = (module, locale) =>
  moduleDescription(module, tFor(locale), (one) =>
    translateDescription(locale, one.description_i18n, one.description),
  )

describe("module settings translations", () => {
  it("covers every new message in every supported language with matching placeholders", () => {
    // Words that follow a number are a function of what they name.
    const named = new Proxy({}, { get: (_, name) => `{${String(name)}}` })
    const written = (message) => (typeof message === "function" ? message(named) : message)
    const placeholders = (value) =>
      [...value.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort()
    for (const locale of SUPPORTED_LOCALES) {
      expect(Object.keys(strings[locale]).sort()).toEqual(Object.keys(strings.en).sort())
      for (const [key, message] of Object.entries(strings[locale])) {
        const text = written(message)
        expect(text.trim(), `${locale}/${key}`).not.toBe("")
        expect(placeholders(text), `${locale}/${key}`).toEqual(
          placeholders(written(strings.en[key])),
        )
        expect(translate(locale, key), `${locale}/${key}`).not.toBe(key)
      }
    }
  })

  it.each(SUPPORTED_LOCALES)(
    "localizes built-in help and option labels in %s without changing the schema",
    (locale) => {
      const t = tFor(locale)
      const module = {
        type: "plugin",
        name: "sandbox",
        description: "Original sandbox description",
        schema: {
          backend: {
            type: "enum",
            values: ["auto", "audit", "off"],
            default: "auto",
            doc: "Original help",
          },
          future_option: null,
        },
      }
      const before = JSON.stringify(module)
      const layout = modulePresentation(module, { backend: "auto" }, t)
      expect(say(module, locale)).not.toBe(module.description)
      expect(layout.fields.backend.label).toBe(
        messages[locale]["settings.moduleInfo.plugin.sandbox.backend.label"],
      )
      expect(layout.fields.backend.doc).toBe(
        messages[locale]["settings.moduleInfo.plugin.sandbox.backend.doc"],
      )
      expect(layout.fields.backend.labels.audit).toBe(
        messages[locale]["settings.moduleValue.audit"],
      )
      expect(JSON.stringify(module)).toBe(before)
      expect(layout.fields.future_option).toBeDefined()
    },
  )

  it("keeps custom labels, descriptions, enum values and diagnostic messages intact", () => {
    const module = {
      type: "tool",
      name: "custom",
      description: "Author's own description",
      schema: {
        backend: {
          type: "enum",
          label: "Author's label",
          description: "Author's help",
          values: ["auto"],
          labels: { auto: "Author's choice" },
          disabled_values: { auto: "Provider-specific diagnostic" },
        },
      },
    }
    const layout = modulePresentation(module, {}, tFor("zh-CN"))
    expect(say(module, "zh-CN")).toBe(module.description)
    expect(say({ ...module, description_i18n: { "zh-CN": "作者的话" } }, "zh-CN")).toBe("作者的话")
    for (const [type, name] of [
      ["tool", "image_gen"],
      ["plugin", "browser"],
      ["plugin", "repeat_guard"],
      ["plugin", "ui.view"],
    ]) {
      const words = messages["zh-CN"][`settings.moduleInfo.${type}.${name}`]
      expect(words, name).toBeTruthy()
      expect(say({ type, name, description: "English" }, "zh-CN")).toBe(words)
    }
    // A project may call its own sub-agent as a built-in one is called.
    const critic = { type: "subagent", name: "critic", description: "Checks our recipes" }
    const from = (kind) => say({ ...critic, origin: { kind } }, "zh-CN")
    expect(from("builtin")).toBe(messages["zh-CN"]["settings.moduleInfo.subagent.critic"])
    expect(from("project")).toBe(critic.description)
    expect(layout.fields.backend).toMatchObject({
      label: "Author's label",
      doc: "Author's help",
      labels: { auto: "Author's choice" },
      disabledValues: { auto: "Provider-specific diagnostic" },
    })
    expect(layout.autoSave).toBe("修改后自动保存")
  })

  it("says what a package brings for its options, and English where it brings nothing", () => {
    const i18n = {
      de: { label: "Grenze", labels: { ask: "nachfragen" } },
      ja: { doc: "上限です。" },
    }
    const spec = {
      type: "enum",
      values: ["ask", "stop"],
      labels: { stop: "stop it" },
      label: "Limit",
      doc: "The most there may be.",
      i18n,
    }
    const module = { type: "plugin", name: "of-a-package", schema: { limit: spec } }
    const field = (locale) => modulePresentation(module, {}, tFor(locale), locale).fields.limit
    expect(field("de")).toMatchObject({
      label: "Grenze",
      doc: spec.doc,
      labels: { ask: "nachfragen", stop: "stop it" },
    })
    expect(field("ja")).toMatchObject({ label: "Limit", doc: "上限です。", labels: { ask: "ask" } })
    expect(field("en")).toMatchObject({ label: "Limit", doc: spec.doc })
  })

  it.each(SUPPORTED_LOCALES)(
    "localizes known connection notices in %s and preserves commands and unknown errors",
    (locale) => {
      const key = { code: "deepseek_key", command: "kt config key set deepseek", folder: false }
      const folder = " --home-dir FOLDER"
      const module = {
        type: "tool",
        name: "web_search",
        schema: {
          backend: {
            type: "enum",
            values: ["duckduckgo", "codex", "deepseek", "deepseek_api"],
            disabled_values: {
              deepseek: "No key.",
              deepseek_api: "No key.",
              codex: "Not connected.",
              duckduckgo: "Unknown operational error",
            },
            disabled_reasons: {
              deepseek: key,
              deepseek_api: key,
              codex: { code: "codex_login", command: `kt login codex${folder}`, folder: true },
              duckduckgo: { code: "of a later server", command: "kt" },
            },
          },
        },
      }
      const layout = modulePresentation(module, { backend: "codex" }, tFor(locale))
      expect(layout.fields.backend.disabledValues.deepseek).toContain(key.command)
      expect(layout.fields.backend.disabledValues.deepseek).not.toContain("No key.")
      expect(layout.fields.backend.disabledValues.deepseek).toBe(
        layout.fields.backend.disabledValues.deepseek_api,
      )
      expect(layout.fields.backend.disabledValues.codex).toContain(`kt login codex${folder}\n`)
      expect(layout.fields.backend.disabledValues.duckduckgo).toBe("Unknown operational error")
      expect(layout.fields.backend.labels.codex).toBe("Codex")
    },
  )
})
