// @vitest-environment node
import { mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"

import { parseAst } from "vite"
import { describe, expect, it, onTestFinished } from "vitest"

import {
  languageOf,
  misplacedTexts,
  textsChunk,
  textsOf,
  topicFiles,
} from "../../../scripts/vite-texts.mjs"

const src = `${process.cwd().replaceAll("\\", "/")}/src/`
const LOCALES = `${src}platform/i18n/locales`
const SESSION = `${src}features/session/model/strings`

const part = (code, language) => textsOf(code, parseAst(code), language)

describe("the texts of one language", () => {
  it("cuts one language out of a topic", () => {
    const code = 'export default { en: { "a.b": "Yes" }, "zh-TW": { "a.b": "是" } }'
    expect(part(code, "zh-TW")).toBe('export default ({ "a.b": "是" })')
    expect(part(code, "en")).toBe('export default ({ "a.b": "Yes" })')
    expect(part(code, "de")).toBe("export default ({})")
  })

  it("leaves the files of the other languages alone in a topic folder", () => {
    const code =
      'import en from "./en"\nimport zhTW from "./zh-TW"\nexport default { en, "zh-TW": zhTW }'
    expect(part(code, "zh-TW")).toContain("./zh-TW")
    expect(part(code, "zh-TW")).not.toContain("./en")
  })

  it("refuses a file that is not a topic", () => {
    expect(part("export const a = 1", "en")).toBe(null)
    expect(part("export default { title: {} }", "en")).toBe(null)
    expect(part("const t = {}\nexport default { ...t }", "en")).toBe(null)
  })

  it("takes every file that lies in a topic folder, without a list", () => {
    const dir = mkdtempSync(join(tmpdir(), "kt-topics-")).replaceAll("\\", "/")
    onTestFinished(() => rmSync(dir, { recursive: true }))
    for (const name of [
      "new.js",
      "new.test.js",
      "index.js",
      "all.js",
      "de.js",
      "untranslated.json",
    ])
      writeFileSync(join(dir, name), "")
    expect(topicFiles(dir)).toEqual([`${dir}/new.js`])
    expect(topicFiles(LOCALES)).toContain(`${LOCALES}/settingsModules/index.js`)
    expect(topicFiles(SESSION)).toContain(`${SESSION}/phone.js`)
  })
})

describe("the topics", () => {
  const app = import.meta.glob(["./locales/*.js", "!**/*.test.js"], { eager: true })
  const session = import.meta.glob("../../features/session/model/strings/*.js", {
    eager: true,
  })
  const NOT_TOPICS = /\/(index|all|en|de|ja|ko|zh-TW|zh-CN)\.js$/

  it.each([
    ["app", app],
    ["session", session],
  ])("of the %s share no key, so their order does not matter", (_group, files) => {
    const owner = {}
    const twice = []
    for (const [file, { default: topic }] of Object.entries(files)) {
      if (NOT_TOPICS.test(file)) continue
      for (const key of Object.keys(topic.en)) {
        if (key in owner) twice.push(`${key}: ${owner[key]} and ${file}`)
        owner[key] = file
      }
    }
    expect(Object.keys(owner).length).toBeGreaterThan(300)
    expect(twice).toEqual([])
  })
})

describe("the check of the build", () => {
  const chunk = (name, ...ids) => ({
    name,
    modules: Object.fromEntries(ids.map((id) => [id, { renderedLength: 9 }])),
  })

  it("knows the language of each file", () => {
    expect(languageOf(`${LOCALES}/pearls.js?texts=ja`)).toBe("ja")
    expect(languageOf(`${LOCALES}/de.js`)).toBe("de")
    expect(languageOf(`${LOCALES}/settingsModules/ko.js`)).toBe("ko")
    expect(languageOf(`${LOCALES}/pearls.js`)).toBe("*")
    expect(languageOf(`${SESSION}/core.js`)).toBe("*")
    expect(languageOf(`${LOCALES}/index.js`)).toBe(null)
    expect(languageOf(`${src}features/chat/store/chat.js`)).toBe(null)
    expect(textsChunk(`${LOCALES}/pearls.js?texts=ja`)).toBe("texts-ja")
    expect(textsChunk(`${LOCALES}/pearls.js?texts=en`)).toBe(null)
  })

  it("accepts English anywhere and a language in its own chunk", () => {
    expect(
      misplacedTexts([
        chunk("startup", `${LOCALES}/en.js`, `${LOCALES}/pearls.js?texts=en`),
        chunk("texts-ja", `${LOCALES}/ja.js`, `${SESSION}/core.js?texts=ja`),
      ]),
    ).toEqual([])
  })

  it("names a topic imported whole and a language in another chunk", () => {
    expect(
      misplacedTexts([
        chunk("startup", `${LOCALES}/pearls.js`),
        chunk("texts-de", `${SESSION}/core.js?texts=ja`),
      ]),
    ).toEqual([
      "platform/i18n/locales/pearls.js is imported whole; ask for its texts through translate()",
      "features/session/model/strings/core.js?texts=ja is in the chunk texts-de",
    ])
  })
})
