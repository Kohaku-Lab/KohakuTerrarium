import { nextTick } from "vue"
import { createPinia, setActivePinia } from "pinia"
import { mount } from "@vue/test-utils"
import { beforeEach, describe, expect, it } from "vitest"

import { useLocaleStore } from "@/platform/i18n/locale"

import SlashCommandMenu from "./SlashCommandMenu.vue"

describe("SlashCommandMenu", () => {
  beforeEach(() => setActivePinia(createPinia()))
  it("groups commands and skills and emits the selected item", async () => {
    const entries = [
      { kind: "command", name: "goal", description: "Manage goals", source: "plugin" },
      { kind: "skill", name: "research", description: "Research a topic", source: "project" },
    ]
    const wrapper = mount(SlashCommandMenu, {
      props: { open: true, entries, selectedIndex: 1 },
    })

    expect(wrapper.text()).toContain("Commands")
    expect(wrapper.text()).toContain("Skills")
    expect(wrapper.text()).toContain("/goal")
    expect(wrapper.text()).toContain("/research")

    await wrapper.findAll('button[role="option"]')[1].trigger("click")
    expect(wrapper.emitted("choose")?.[0]?.[0]).toMatchObject({
      kind: "skill",
      name: "research",
    })
  })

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

  it("uses a valid dark surface and scrolls long skill inventories", () => {
    const entries = Array.from({ length: 24 }, (_, index) => ({
      kind: "skill",
      name: `skill-${index + 1}`,
      description: `Skill ${index + 1}`,
    }))
    const wrapper = mount(SlashCommandMenu, {
      props: { open: true, entries },
    })

    const menu = wrapper.get("#slash-command-menu")
    expect(menu.classes()).toEqual(
      expect.arrayContaining(["max-h-80", "overflow-y-auto", "bg-white", "dark:bg-warm-800"]),
    )
    expect(menu.classes()).not.toContain("dark:bg-warm-850")
    expect(wrapper.findAll('button[role="option"]')).toHaveLength(entries.length)
  })

  it("heads each group in the given order and marks what opens a page", () => {
    const wrapper = mount(SlashCommandMenu, {
      props: {
        open: true,
        selectedIndex: 1,
        entries: [
          { type: "skill", name: "review", group: "used" },
          { type: "command", name: "status", group: "session", opens: "status" },
          { type: "command", name: "stop", group: "session" },
          { type: "skill", name: "plan", group: "skills" },
        ],
      },
    })
    const lines = wrapper.findAll("#slash-command-menu > *").map((row) => row.text().split("No")[0])
    expect(lines).toEqual([
      "Used most",
      "/review",
      "Session",
      "/status",
      "/stop",
      "Skills",
      "/plan",
    ])
    const rows = wrapper.findAll('button[role="option"]')
    expect(rows.map((row) => row.find('[role="img"]').exists())).toEqual([
      false,
      true,
      false,
      false,
    ])
    expect(rows[1].attributes("aria-selected")).toBe("true")
  })

  it("renders an empty result state", () => {
    const wrapper = mount(SlashCommandMenu, {
      props: { open: true, entries: [] },
    })
    expect(wrapper.text()).toContain("No matching commands or skills")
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
            source: "builtin",
            origin: null,
          },
          {
            type: "command",
            name: "goal",
            description: "Manage durable Goal drives (set/show/list/pause/…)",
            source: "plugin",
            origin: "goal",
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

    expect(wrapper.text()).toContain("就当前上下文提出旁支问题；--continue/--open/--stop JOB_ID")
    expect(wrapper.text()).toContain("管理持久化目标驱动（set/show/list/pause/…）")
    expect(wrapper.text()).toContain("审查改动")
    expect(wrapper.text()).not.toContain("Ask a context-aware side question")
    expect(wrapper.text()).not.toContain("Review the change")
  })

  it("keeps a third-party command's own description when its name matches a builtin", () => {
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
    expect(wrapper.text()).not.toContain("旁支问题")
    expect(wrapper.text()).not.toContain("持久化目标驱动")
  })

  it("updates the menu text immediately when the interface language changes", async () => {
    const locale = useLocaleStore()
    locale.setLocale("en")
    const entries = [
      {
        type: "command",
        name: "btw",
        description: "Ask a context-aware side question; --continue/--open/--stop JOB_ID",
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
    ]
    const wrapper = mount(SlashCommandMenu, {
      props: { open: true, entries },
    })
    expect(wrapper.text()).toContain("Ask a context-aware side question")
    expect(wrapper.text()).toContain("Review the change")

    locale.setLocale("zh-CN")
    await nextTick()
    expect(wrapper.text()).toContain("就当前上下文提出旁支问题；--continue/--open/--stop JOB_ID")
    expect(wrapper.text()).toContain("审查改动")
    expect(wrapper.text()).not.toContain("Ask a context-aware side question")

    locale.setLocale("zh-TW")
    await nextTick()
    expect(wrapper.text()).toContain("就目前上下文提出旁支問題；--continue/--open/--stop JOB_ID")
    expect(wrapper.text()).toContain("審查改動")

    locale.setLocale("en")
    await nextTick()
    expect(wrapper.text()).toContain("Ask a context-aware side question")
    expect(wrapper.text()).toContain("Review the change")
  })

  it("falls back to the server description when no translation exists", () => {
    useLocaleStore().setLocale("zh-CN")
    const wrapper = mount(SlashCommandMenu, {
      props: {
        open: true,
        entries: [
          {
            type: "command",
            name: "btw",
            description: "Server text for btw",
            source: "package",
            origin: "demo-pack",
          },
          { type: "skill", name: "plain", description: "Plain skill", source: "user" },
          {
            type: "skill",
            name: "blank",
            description: "",
            source: "user",
            description_i18n: { "zh-CN": "   " },
          },
        ],
      },
    })

    expect(wrapper.text()).toContain("Server text for btw")
    expect(wrapper.text()).toContain("Plain skill")
    expect(wrapper.text()).toContain("暂无说明")
  })
})
