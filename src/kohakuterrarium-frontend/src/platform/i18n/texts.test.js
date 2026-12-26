// @vitest-environment node
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join, posix } from "node:path"

import { parseAst } from "vite"
import { describe, expect, it, onTestFinished } from "vitest"

import { LANGUAGES } from "@/platform/i18n/languages"
import { counted } from "@/platform/i18n/counted"
import { keysAskedFor } from "../../../scripts/vite-first-words.mjs"
import {
  languageOf,
  misplacedTexts,
  texts,
  textsChunk,
  textsOf,
  textsWhere,
  topicFiles,
} from "../../../scripts/vite-texts.mjs"

const src = `${process.cwd().replaceAll("\\", "/")}/src/`
const LOCALES = `${src}platform/i18n/locales`
const SESSION = `${LOCALES}/session`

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

describe("the texts of the first screen", () => {
  const code = `
    t("lab.empty"); t(\`lab.state.\${state}\`); t("rail." + name); t(ok ? 'nav.a' : 'nav.b')
    label(ids, "graph.mode"); store("lab")`
  const asked = keysAskedFor([code])

  it.each([
    ["written out", "lab.empty", true],
    ["put together after a dot", "lab.state.busy", true],
    ["joined to a beginning", "rail.open", true],
    ["one of two", "nav.b", true],
    ["below a key handed on", "graph.mode.force", true],
    ["of the same page, never named", "lab.other", false],
    ["with a named key as its beginning only", "lab.emptyHint", false],
  ])("knows a key %s", (_how, key, first) => expect(asked(key)).toBe(first))

  it("and all others are the whole table, whatever its values are", () => {
    const table = `const base = { "c.d": "x" }
      export default {
        "lab.empty": "Nothing, yet", "lab.other": ({ n }) => \`\${n}, more\`,
        ...base,
        "nav.a": \`a\`, "z.last": "}" }`
    const part = (first) => {
      const text = textsWhere(table, parseAst(table), (key) => asked(key) === first, first)
      return new Function(text.replace("export default", "return"))()
    }
    expect(part(true)).toEqual({ "lab.empty": "Nothing, yet", "c.d": "x", "nav.a": "a" })
    expect(Object.keys(part(false))).toEqual(["lab.other", "z.last"])
    expect(part(false)["lab.other"]({ n: 2 })).toBe("2, more")
  })
})

describe("the texts in few modules, as the tests read them", () => {
  const host = { parse: parseAst, addWatchFile() {} }

  /** The default export of a module with texts, and how many modules it took. */
  function read(plugin, id) {
    const path = id.split("?")[0]
    const virtual = path.startsWith("virtual:")
    const source = virtual ? plugin.load.call(host, `\0${id}`) : readFileSync(path, "utf8")
    const code = (!virtual && plugin.transform.call(host, source, id)?.code) || source
    const imports = parseAst(code).body.filter((node) => node.type === "ImportDeclaration")
    let modules = 1
    const values = imports.map((node) => {
      const from = node.source.value
      if (from.startsWith("@/")) return counted
      const part = from.startsWith(".") ? `${posix.join(posix.dirname(path), from)}.js` : from
      const found = read(plugin, part)
      modules += found.modules
      return found.texts
    })
    const names = imports.map((node) => node.specifiers[0].local.name)
    const rest = imports.reduceRight((text, n) => text.slice(0, n.start) + text.slice(n.end), code)
    const run = new Function(...names, rest.replace(/^export default\b/m, "return"))
    return { texts: run(...values), modules }
  }
  const said = (table) => Object.entries(table).map(([key, text]) => [key, String(text)])

  it.each(LANGUAGES)("are those of the build in %s", (language) => {
    for (const group of ["start", "session"]) {
      const id = `virtual:kt-texts/${group}/${language}`
      const [few, many] = [read(texts({ whole: true }), id), read(texts(), id)]
      expect(said(few.texts)).toEqual(said(many.texts))
      expect(few.modules).toBeLessThan(many.modules / 4)
    }
  })
})

describe("the topics", () => {
  const app = import.meta.glob(["./locales/**/*.js", "!./locales/session/**", "!**/*.test.js"], {
    eager: true,
  })
  const session = import.meta.glob("./locales/session/*.js", {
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
    expect(languageOf(`${LOCALES}/canvas/pearls.js?texts=ja`)).toBe("ja")
    expect(languageOf(`${LOCALES}/languages/de.js`)).toBe("de")
    expect(languageOf(`${LOCALES}/settingsModules/ko.js`)).toBe("ko")
    expect(languageOf(`${LOCALES}/canvas/pearls.js`)).toBe("*")
    expect(languageOf(`${SESSION}/core.js`)).toBe("*")
    expect(languageOf(`${LOCALES}/index.js`)).toBe(null)
    expect(languageOf(`${src}features/chat/store/chat.js`)).toBe(null)
    expect(textsChunk(`${LOCALES}/pearls.js?texts=ja`)).toBe("texts-ja")
    expect(textsChunk(`${LOCALES}/pearls.js?texts=en`)).toBe(null)
    expect(textsChunk(`${LOCALES}/pearls.js?texts=ja&when=later`)).toBe("texts-ja-later")
    expect(textsChunk(`${LOCALES}/pearls.js?texts=en&when=later`)).toBe("texts-en-later")
  })

  it("accepts English anywhere and a language in its own chunk", () => {
    expect(
      misplacedTexts([
        chunk("startup", `${LOCALES}/languages/en.js`, `${LOCALES}/canvas/pearls.js?texts=en`),
        chunk("texts-ja", `${LOCALES}/languages/ja.js`),
        chunk("texts-ja-later", `${SESSION}/core.js?texts=ja`),
      ]),
    ).toEqual([])
  })

  it("names a topic imported whole and a language in another chunk", () => {
    expect(
      misplacedTexts([
        chunk("startup", `${LOCALES}/canvas/pearls.js`),
        chunk("texts-de", `${SESSION}/core.js?texts=ja`),
      ]),
    ).toEqual([
      "platform/i18n/locales/canvas/pearls.js is imported whole; ask for its texts through translate()",
      "platform/i18n/locales/session/core.js?texts=ja is in the chunk texts-de",
    ])
  })
})
