import { createPinia, setActivePinia } from "pinia"
import { mount } from "@vue/test-utils"
import { beforeAll, beforeEach, describe, expect, it } from "vitest"

import { useLocaleStore } from "@/platform/i18n/locale"

import SlashCommandMenu from "./SlashCommandMenu.vue"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => loadLocale("zh-CN"))

describe("SlashCommandMenu", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("keeps aria selection aligned with grouped visual order", () => {
    const wrapper = mount(SlashCommandMenu, {
      props: {
        open: true,
        selectedIndex: 1,
        entries: [
          { kind: "skill", name: "research" },
          { kind: "command", name: "goal" },
        ],
      },
    })
    const buttons = wrapper.findAll('button[role="option"]')
    expect(buttons[0].text()).toContain("/goal")
    expect(buttons[0].attributes("aria-selected")).toBe("false")
    expect(buttons[1].text()).toContain("/research")
    expect(buttons[1].attributes("aria-selected")).toBe("true")
  })

  it("renders localized descriptions for built-in commands and skills", () => {
    useLocaleStore().setLocale("zh-CN")
    const wrapper = mount(SlashCommandMenu, {
      props: {
        open: true,
        entries: [
          {
            type: "command",
            name: "btw",
            description: "Ask a context-aware side question; --continue/--open/--stop JOB_ID",
            description_i18n: { "zh-CN": "就当前上下文提出旁支问题" },
            source: "builtin",
            origin: null,
          },
          {
            type: "skill",
            name: "review",
            description: "Review the change",
            source: "user",
            description_i18n: { "zh-CN": "审查改动", "zh-TW": "審查改動" },
          },
        ],
      },
    })

    expect(wrapper.text()).toContain("就当前上下文提出旁支问题")
    expect(wrapper.text()).toContain("审查改动")
    expect(wrapper.text()).not.toContain("Ask a context-aware side question")
    expect(wrapper.text()).not.toContain("Review the change")
  })

  it("shows a command without a translation in the server's words", () => {
    useLocaleStore().setLocale("zh-CN")
    const wrapper = mount(SlashCommandMenu, {
      props: {
        open: true,
        entries: [
          {
            type: "command",
            name: "btw",
            description: "Third-party side questions",
            source: "package",
            origin: "demo-pack",
          },
          {
            type: "command",
            name: "goal",
            description: "App-injected goal manager",
            source: "constructor",
            origin: null,
          },
        ],
      },
    })

    expect(wrapper.text()).toContain("Third-party side questions")
    expect(wrapper.text()).toContain("App-injected goal manager")
  })
})
