import { existsSync, readFileSync, statSync } from "node:fs"
import { dirname, join } from "node:path"

import { expect, it } from "vitest"

import { CONTROLS, controlOf } from "@/features/pointing/controls"
import { DONE } from "@/features/pointing/pointing"
import { WORDS } from "@/features/pointing/words"
import { messages } from "@/platform/i18n/locales"

const VALUES = /data-control(?:-as)?="([^"]*)"/g
// In the script of a component: `"data-control": i ? undefined : "chat.token"`.
const BOUND = /"data-control": [^"\n]*"([^"]+)"/g

const IMPORT = /(?:\bfrom|\bimport)\s*\(?\s*["'`](@\/|\.{1,2}\/)([^"'`]+)["'`]/g
const SRC = join(process.cwd(), "src")

/**
 * Every component the page loads, from `main.js` on, as its `text` and the texts of the scripts it
 * imports (`helpers`), which may put its words together; a component nobody uses is none.
 */
function componentsOfPage() {
  const texts = new Map()
  const brings = new Map()
  const waiting = [join(SRC, "main.js")]
  while (waiting.length) {
    const file = waiting.pop()
    if (texts.has(file)) continue
    const text = readFileSync(file, "utf8")
    texts.set(file, text)
    brings.set(file, [])
    for (const [, from, path] of text.matchAll(IMPORT)) {
      const base = from === "@/" ? join(SRC, path) : join(dirname(file), from, path)
      const found = [base, `${base}.js`, `${base}.vue`, join(base, "index.js")].find(
        (one) => /\.(js|vue)$/.test(one) && existsSync(one) && statSync(one).isFile(),
      )
      if (!found) continue
      waiting.push(found)
      if (found.endsWith(".js")) brings.get(file).push(found)
    }
  }
  return [...texts]
    .filter(([file]) => file.endsWith(".vue"))
    .map(([file, text]) => ({ text, helpers: brings.get(file).map((one) => texts.get(one)) }))
}

/** The controls of a component. */
const namesIn = (text) => [
  ...[...text.matchAll(BOUND)].map(([, name]) => name),
  ...[...text.matchAll(VALUES)].flatMap(([, value]) => {
    const parts = [
      ...value.matchAll(/`([^`$]*)\$\{/g),
      ...value.matchAll(/'([a-z][\w-]*\.[\w.:-]+)'/g),
    ]
    return parts.length ? parts.map(([, name]) => name) : [value]
  }),
]

it("finds every listed control in a page, and lists every control of the pages", () => {
  const listed = Object.keys(CONTROLS)
  // `setup.value:key` written out is one of `setup.value:`.
  const files = componentsOfPage().map(({ text }) => text)
  const parts = files.some((text) => /<SettingsGroup data-place=/.test(text)) ? ["setting:"] : []
  const inPages = [...parts, ...files.flatMap(namesIn)].map(
    (name) => listed.find((one) => CONTROLS[one] === controlOf(name)) || name,
  )
  expect([...new Set(inPages)].sort()).toEqual(listed.sort())
})

it("knows for every control where it is, what it does and what ends a step on it", () => {
  for (const [name, control] of Object.entries(CONTROLS)) {
    expect(control.place, name).toMatch(
      /^(settings|library|gems|symbionts|connect|admin|lab|session|history|pearls|studio|graph)(\/|$)/,
    )
    expect(DONE, name).toContain(control.done)
    expect(control.what, name).toBeTruthy()
    if (control.behind) expect(CONTROLS, name).toHaveProperty([control.behind])
  }
})

/** Whether a component asks for the text `key`, also when it puts the key together. */
const asksFor = (text, key) =>
  [...text.matchAll(/["'`]([\w.-]+(?:\$\{[^}]*\}[\w.-]*)*)["'`]/g)].some(([, asked]) => {
    const parts = asked.split(/\$\{[^}]*\}/).map((part) => part.replaceAll(".", "\\."))
    return new RegExp(`^${parts.join("\\w+")}$`).test(key)
  })

it("knows the words of every control by a text of the component that has it", () => {
  expect(Object.keys(WORDS)).toEqual(Object.keys(CONTROLS))
  const pages = componentsOfPage()
  for (const [name, keys] of Object.entries(WORDS)) {
    const having = pages.filter(({ text }) =>
      namesIn(text).some((one) => controlOf(one) === CONTROLS[name] || one === name),
    )
    for (const key of [keys].flat()) {
      expect(
        having.some(({ text, helpers }) => [text, ...helpers].some((one) => asksFor(one, key))),
        `${name}: ${key}`,
      ).toBe(true)
      expect(messages.en, key).toHaveProperty([key])
    }
  }
})
