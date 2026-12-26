import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import SubagentConversationPanel from "./SubagentConversationPanel.vue"
import { sessionAPI } from "@/platform/api/api"

const MARKDOWN = {
  props: ["content", "origin"],
  template: `<div class="md" :data-origin="origin">{{ content }}</div>`,
}
const TOOL = { props: ["tc"], template: "<div>{{ tc.name }}</div>" }

let wrapper
beforeEach(() => setActivePinia(createPinia()))
afterEach(() => {
  wrapper.unmount()
  vi.restoreAllMocks()
})

const shows = (...messages) => ({ live: false, can_receive: false, messages })
const says = (content, more = {}) => ({ role: "assistant", content, ...more })
const refused = (status, detail) =>
  Object.assign(new Error("refused"), { response: { status, data: { detail } } })
const read = () => vi.spyOn(sessionAPI, "getSubagentConversation")

async function open(props = {}, stubs = {}) {
  const at = { sessionId: "s", parent: "root", name: "explore", live: false, ...props }
  const global = { stubs: { MarkdownRenderer: MARKDOWN, ToolCallBlock: TOOL, ...stubs } }
  wrapper = mount(SubagentConversationPanel, { props: at, global })
  await flushPromises()
}
const press = async (name) => {
  await wrapper.get(`[data-test='${name}']`).trigger("click")
  await flushPromises()
}

describe("what a sub-agent said", () => {
  it("has its thoughts in place, and every call, also one that no segment names", async () => {
    const segments = [
      { type: "reasoning", source: "reasoning_content", text: "a thought" },
      { type: "text", text: "the answer" },
    ]
    const call = { id: "c1", function: { name: "read_file", arguments: "{}" } }
    const more = { tool_calls: [call], _kt_assistant_segments: segments }
    read().mockResolvedValue(shows(says("the answer", more)))
    await open()
    expect(wrapper.text()).toMatch(/a thought.*the answer.*read_file/s)
    // A link to KT in it is one within the page.
    expect(wrapper.get(".md").attributes("data-origin")).toBe(window.location.origin)
  })

  it("has a block whose buttons work, but for those that write to the chat", async () => {
    const block = `<ui><state n={1}/><button set={{n: n + 1}}>Add</button><button send="Pick {n}">Pick</button></ui>`
    read().mockResolvedValue(shows(says(block)))
    await open({}, { MarkdownRenderer: false })
    const [add, pick] = wrapper.findAll("[data-test=ktui-button]")
    expect(add.attributes("disabled")).toBeUndefined()
    expect(pick.attributes("disabled")).toBeDefined()
    expect(pick.element.parentElement.getAttribute("title")).toBeTruthy()
  })
})

describe("a name that several runs had", () => {
  const run = (parent, number) => ({
    ...{ parent, name: "explore", run: number, job_id: null, task: `task ${number}` },
  })

  it("lets the user choose, one at a time, and go back to choose another", async () => {
    const system = (text) => ({ role: "system", content: text })
    let answer
    const reads = read()
      .mockRejectedValueOnce(refused(409, "several"))
      .mockReturnValueOnce(new Promise((resolve) => (answer = resolve)))
      .mockResolvedValue(shows(system("prompt two"), says("answer two")))
    const list = vi
      .spyOn(sessionAPI, "listSubagents")
      .mockResolvedValue({ runs: [run("before", 0), run("after", 1)] })
    await open({ jobId: "job" })
    expect(list).toHaveBeenCalledWith("s", { parent: "root", jobId: "job", name: "explore" })
    expect(wrapper.text()).toMatch(/task 0.*task 1/s)

    await press("subagent-run-1")
    expect(reads).toHaveBeenLastCalledWith("s", { parent: "after", name: "explore", run: 1 })
    expect(wrapper.get("[data-test=subagent-run-0]").attributes("disabled")).toBeDefined()
    answer(shows(system("prompt one"), says("answer one")))
    await flushPromises()
    const toggle = () => wrapper.findAll("button").find((one) => /system/i.test(one.text()))
    await toggle().trigger("click")
    expect(wrapper.text()).toMatch(/prompt one.*answer one/s)
    expect(wrapper.find("textarea").exists()).toBe(false)

    await press("subagent-back-to-runs")
    expect(wrapper.text()).toContain("task 0")
    expect(wrapper.text()).not.toContain("answer one")
    await press("subagent-run-0")
    expect(reads).toHaveBeenLastCalledWith("s", { parent: "before", name: "explore", run: 0 })
    expect(wrapper.text()).toContain("answer two")
    // What was opened in the one before is closed in this one.
    expect(wrapper.text()).not.toContain("prompt two")
  })

  it("offers none of them when they are of several sessions", async () => {
    read().mockRejectedValueOnce(refused(409, "several sessions"))
    const runs = [{ ...run("root", 0), member_sid: "other" }]
    vi.spyOn(sessionAPI, "listSubagents").mockResolvedValue({ runs })
    await open({ jobId: "job" })
    expect(wrapper.text()).toContain("several sessions")
    expect(wrapper.find("[data-test='subagent-run-0']").exists()).toBe(false)
  })
})

it.each([
  ["answer", (settle) => settle.resolve(shows(says("old")))],
  ["failure", (settle) => settle.reject(refused(500, "late"))],
])("a late %s of the one shown before changes nothing", async (_kind, comes) => {
  const settle = {}
  const slow = new Promise((resolve, reject) => Object.assign(settle, { resolve, reject }))
  const reads = read()
    .mockReturnValueOnce(slow)
    .mockResolvedValueOnce(shows(says("new")))
  await open({ jobId: "a" })
  await wrapper.setProps({ jobId: "b" })
  await flushPromises()
  const before = wrapper.text()
  expect(before).toContain("new")
  comes(settle)
  await flushPromises()
  expect(wrapper.text()).toBe(before)
  expect(reads).toHaveBeenCalledTimes(2)
})
