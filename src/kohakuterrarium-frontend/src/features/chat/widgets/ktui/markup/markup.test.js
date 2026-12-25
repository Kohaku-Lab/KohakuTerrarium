import { readFileSync } from "node:fs"

import { describe, expect, it } from "vitest"

import { readMarkup, splitMarkup } from "./index.js"
import { validateSpec } from "@/features/chat/widgets/ktui/check/validate.js"

// The same file the Python converter runs; vitest runs from the frontend root.
const DATA = JSON.parse(readFileSync("../../tests/fixtures/kt_ui_markup.json", "utf-8"))

describe("kt.ui markup conformance (shared with Python)", () => {
  it.each(DATA.split.map((c) => [c.name, c]))("split: %s", (_, testCase) => {
    expect(splitMarkup(testCase.text)).toEqual(testCase.segments)
  })

  it.each(DATA.convert.map((c) => [c.name, c]))("convert: %s", (_, testCase) => {
    expect(readMarkup(testCase.source).spec).toEqual(testCase.spec)
    expect(validateSpec(testCase.spec)).toEqual([])
  })
})

describe("kt.ui markup that repeats itself", () => {
  it.each([
    ["cards", "<card>".repeat(20000)],
    ["lists", "<ul><li>".repeat(20000)],
    ["brackets", `<text>{${"(".repeat(9000)}1${")".repeat(9000)}}</text>`],
    ["links", `<text>${"<a href=".repeat(5000)}</text>`],
    ["braces", `<text>${"{ ".repeat(20000)}</text>`],
    ["tags", `<text ${"<b ".repeat(20000)}</text>`],
  ])("%s are shown soon", (_, inside) => {
    const source = `<ui>${inside}</ui>`
    splitMarkup(source)
    const { spec } = readMarkup(source)
    expect(Object.keys(spec)).toContain("root")
    expect(() => validateSpec(spec)).not.toThrow()
  })
})

describe("kt.ui markup of a reply that still comes", () => {
  const streaming = { streaming: true }

  it("holds back a last line that may grow into <ui", () => {
    for (const tail of ["<", "<u", "  <u"]) {
      const text = `Intro\n${tail}`
      const [shown, ...more] = splitMarkup(text, streaming)
      expect([shown.text.trim(), more]).toEqual(["Intro", []])
      expect(splitMarkup(text)).toEqual([{ kind: "markdown", text }])
    }
  })

  it("draws at every length what the finished reply keeps", () => {
    const text =
      'Before\n\n<ui>\n<card title="A">\n<html><b>x</b></html>\n<text>one</text>\n</card>\n' +
      "</ui>\n\nAfter **that**.\n\n<ui>\n<badge>b</badge>\n</ui>\n\nEnd."
    const blocks = (parts) => parts.filter((p) => p.kind === "ui")
    const final = blocks(splitMarkup(text)).map((p) => p.source)
    for (let end = 0; end < text.length; end++) {
      const parts = blocks(splitMarkup(text.slice(0, end), streaming))
      const closed = parts.filter((p) => p.closed).map((p) => p.source)
      expect(closed, text.slice(0, end)).toEqual(final.slice(0, closed.length))
      const all = splitMarkup(text.slice(0, end), streaming)
      expect(all.map((p) => p.text ?? "").join("")).not.toContain("</")
      for (const { source } of parts) expect(() => readMarkup(source, streaming)).not.toThrow()
    }
  })

  it.each([
    ["<ui><text>Total {fmt(tot", { type: "text", value: "Total" }],
    ["<ui><badge>a</badge><diagram>graph LR\n</diagram", { type: "badge", value: "a" }],
    ["<ui><html><div>half", { type: "html", source: "" }],
    ["<ui><code>x = 1\n</co", { type: "code", value: "x = 1" }],
    ["<ui><badge>a</badge>\n<sel", { type: "badge", value: "a" }],
    ["<ui><badge>a</badge>\n<tabs>\n<tab", { type: "badge", value: "a" }],
    ["<ui", undefined],
  ])("%s", (source, root) => {
    expect(readMarkup(source, streaming).spec.root).toEqual(root)
  })
})

describe("kt.ui browser validator", () => {
  it("reports unknown components and props, missing required props and bad binds", () => {
    const errors = validateSpec({
      state: { a: 1 },
      root: {
        type: "stack",
        children: [
          { type: "blink" },
          { type: "slider", bind: "zz", min: 0 },
          { type: "text", value: "x", gap: "md" },
          { type: "stack", gap: 12, children: [] },
        ],
      },
    })
    const text = errors.map(([path, message]) => `${path}: ${message}`)
    expect(text).toContain("root.children[0].type: unknown component 'blink'")
    expect(text).toContain("root.children[1].bind: 'zz' is not a key of state")
    expect(text).toContain("root.children[1].max: is required")
    expect(text).toContain("root.children[2].gap: unknown prop for text")
    expect(text).toContain("root.children[3].gap: must be one of none, sm, md, lg")
  })

  it("checks names in templates, computed and each scopes", () => {
    expect(validateSpec({ root: { type: "text", value: "{{ ghost }}" } })).toEqual([
      ["root.value", "unknown name 'ghost'"],
    ])
    const each = {
      state: { rows: [1] },
      root: {
        type: "each",
        items: "rows",
        as: "r",
        child: { type: "text", value: "{{ r }} {{ index }}" },
      },
    }
    expect(validateSpec(each)).toEqual([])
    expect(
      validateSpec({ state: { a: 1 }, computed: { a: "1" }, root: { type: "divider" } })[0],
    ).toEqual(["computed.a", "is already a key of state"])
  })

  it("a form needs send or message", () => {
    expect(validateSpec({ root: { type: "form", children: [] } })).toEqual([
      ["root.send", "is required"],
    ])
    expect(validateSpec({ root: { type: "form", message: "hi", children: [] } })).toEqual([])
  })
})
