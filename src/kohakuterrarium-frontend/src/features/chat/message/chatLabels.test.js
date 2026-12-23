import { mount } from "@vue/test-utils"
import { describe, expect, it } from "vitest"
import { nextTick, ref } from "vue"

import { LANGUAGES } from "@/platform/i18n/languages"
import { translate } from "@/platform/i18n/i18n"

import { ENGLISH_CHAT_LABELS, installChatLabels } from "./chatLabels.js"
import MarkdownRenderer from "../markdown/MarkdownRenderer.vue"

const BLOCK = { props: { content: "```js\nlet a\n```" } }

describe("labels of a code block", () => {
  it("says the same English as the app", () => {
    for (const [key, text] of Object.entries(ENGLISH_CHAT_LABELS))
      expect(translate("en", key), key).toBe(text)
  })

  it("has them in every language", () => {
    for (const locale of LANGUAGES.filter((name) => name !== "en"))
      for (const [key, text] of Object.entries(ENGLISH_CHAT_LABELS))
        expect(translate(locale, key), `${locale} ${key}`).not.toBe(text)
  })

  it("is English in a host without a translator", () => {
    expect(mount(MarkdownRenderer, BLOCK).find(".code-copy-btn").text()).toBe("Copy")
  })

  it("follows the language of the host", async () => {
    const locale = ref("ja")
    const plugin = {
      install: (app) => installChatLabels(app, (key) => translate(locale.value, key)),
    }
    const w = mount(MarkdownRenderer, { ...BLOCK, global: { plugins: [plugin] } })
    expect(w.find(".code-copy-btn").text()).toBe("コピー")
    locale.value = "de"
    await nextTick()
    expect(w.find(".code-copy-btn").attributes("title")).toBe("Kopieren")
    expect(w.find("pre code").text()).toBe("let a")
  })
})
