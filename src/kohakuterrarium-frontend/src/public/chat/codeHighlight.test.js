import { flushPromises, mount } from "@vue/test-utils"
import common from "highlight.js/lib/common"
import { describe, expect, it, vi } from "vitest"

import CodeFileView from "@/components/session-v2/side/file/CodeFileView.vue"

import { ON_DEMAND, codeLanguages, highlightCode } from "./codeHighlight.js"
import MarkdownRenderer from "./MarkdownRenderer.vue"

const names = () =>
  common
    .listLanguages()
    .flatMap((id) => [id, ...(common.getLanguage(id).aliases || [])])
    .map((name) => name.toLowerCase())
const atStart = new Set(names())
const HASKELL = "module Main where\nmain = putStrLn answer"

describe("code highlighting", () => {
  it("colors a common language at once and leaves an unknown one plain", () => {
    expect(highlightCode("const x = 1", "js")).toContain("hljs-keyword")
    expect(highlightCode("text", "")).toBeNull()
    expect(highlightCode("text", "no-such-language")).toBeNull()
    expect(codeLanguages.value).toBe(0)
  })

  it("colors another language in every open view once it has loaded", async () => {
    expect(common.getLanguage("haskell")).toBeUndefined()
    const message = mount(MarkdownRenderer, {
      props: { content: `Before\n\n\`\`\`haskell\n${HASKELL}\n\`\`\`\n\nAfter` },
    })
    const file = mount(CodeFileView, { props: { text: HASKELL, language: "haskell" } })
    for (const view of [message, file]) {
      expect(view.text()).toContain("putStrLn answer")
      expect(view.html()).not.toContain("hljs-keyword")
    }
    await vi.waitFor(() => expect(codeLanguages.value).toBe(1), 10000)
    await flushPromises()
    for (const view of [message, file]) {
      expect(view.find(".hljs-keyword").text()).toBe("module")
      expect(view.text()).toContain("putStrLn answer")
      view.unmount()
    }
  })

  it("names exactly the languages that are not there at the start", async () => {
    await import("highlight.js")
    const later = new Set(names().filter((name) => !atStart.has(name)))
    expect([...ON_DEMAND].sort()).toEqual([...later].sort())
  })
})
