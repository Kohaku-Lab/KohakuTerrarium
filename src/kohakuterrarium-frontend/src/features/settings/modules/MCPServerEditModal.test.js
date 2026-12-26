import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const patchMCP = vi.fn(() => Promise.resolve({}))
const listMCP = vi.fn()

vi.mock("@/platform/api/api", () => ({
  settingsAPI: {
    patchMCP: (...args) => patchMCP(...args),
    listMCP: () => listMCP(),
    testMCP: vi.fn(() => Promise.resolve({ ok: true, tool_count: 0, elapsed_ms: 1 })),
    mcpUsage: vi.fn(() => Promise.resolve([])),
  },
}))

import MCPServerEditModal from "./MCPServerEditModal.vue"
import { translate } from "@/platform/i18n/i18n"

const REMOTE = {
  name: "sandbox",
  transport: "http",
  url: "http://h/mcp",
  headers: { Authorization: "Bearer t0ken", "X-Team": "kt" },
}

let pinia

async function mountModal(server) {
  const wrapper = mount(MCPServerEditModal, {
    props: { modelValue: true, server },
    attachTo: document.body,
    global: {
      plugins: [pinia, ElementPlus],
      stubs: { ElDialog: { template: '<div><slot /><slot name="footer" /></div>' } },
    },
  })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  patchMCP.mockClear()
})
afterEach(() => {
  document.body.innerHTML = ""
})

/** What stands in the form, by the names its fields have for a screen reader. */
function form(wrapper) {
  const field = (key) =>
    document.body.querySelector(`[aria-label="${translate("en", `settings.mcp.${key}`)}"]`)
  return {
    read: (key) => field(key)?.value,
    write: async (key, value) => {
      field(key).value = value
      field(key).dispatchEvent(new Event("input"))
      await flushPromises()
    },
    transport: (value) =>
      value
        ? wrapper.findComponent({ name: "ElSelect" }).setValue(value)
        : wrapper.findComponent({ name: "ElSelect" }).props("modelValue"),
  }
}
const press = async (what) => {
  document.body.querySelector(what).click()
  await flushPromises()
}
const SAVE = ".el-button--primary"

const LINES = "Authorization: Bearer t0ken\nX-Team: kt"
const STDIO = { name: "fs", transport: "stdio", command: "npx", args: ["-y", "x"] }
const NO_COMMAND = { command: "", args: [], env: {} }

describe("MCPServerEditModal", () => {
  // What is open, the way to it that is chosen, what is written then; what is shown and saved.
  it.each([
    [
      "headers are lines, of which a note is none",
      [REMOTE, null, { headers: "Authorization: Bearer new\n# note\nX-Other: a: b" }],
      { transport: "sse", url: REMOTE.url, headers: LINES },
      { headers: { Authorization: "Bearer new", "X-Other": "a: b" }, url: REMOTE.url, env: {} },
    ],
    [
      "one saved as http before is an SSE server",
      [REMOTE, null, {}],
      { transport: "sse", url: REMOTE.url },
      { transport: "sse", url: REMOTE.url, headers: REMOTE.headers },
    ],
    [
      "a streamable one stays it",
      [{ ...REMOTE, transport: "streamable_http" }, null, {}],
      { transport: "streamable_http", url: REMOTE.url },
      { transport: "streamable_http", url: REMOTE.url, headers: REMOTE.headers, ...NO_COMMAND },
    ],
    [
      "a remote one that becomes a command keeps no headers",
      [REMOTE, "stdio", { command: "npx" }],
      { transport: "sse" },
      { transport: "stdio", command: "npx", url: "", headers: {} },
    ],
    [
      "a command that becomes a remote one keeps no command",
      [STDIO, "streamable_http", { url: "http://h/mcp", headers: "Authorization: Bearer ${KEY}" }],
      { transport: "stdio", command: "npx", args: "-y x" },
      {
        ...{ transport: "streamable_http", url: "http://h/mcp", ...NO_COMMAND },
        headers: { Authorization: "Bearer ${KEY}" },
      },
    ],
  ])("%s", async (_what, [server, transport, written], shown, saved) => {
    const wrapper = await mountModal(server)
    const { read, write, transport: chosen } = form(wrapper)
    const { transport: first, ...fields } = shown
    expect(chosen()).toBe(first)
    for (const [key, value] of Object.entries(fields)) expect(read(key)).toBe(value)
    if (transport) await chosen(transport)
    for (const [key, value] of Object.entries(written)) await write(key, value)
    await press(SAVE)
    expect(patchMCP).toHaveBeenCalledTimes(1)
    const [name, patch] = patchMCP.mock.calls[0]
    expect(name).toBe(server.name)
    expect(patch).toMatchObject(saved)
    expect(patch.headers).toEqual(saved.headers)
  })
})

describe("a server that another window changed meanwhile", () => {
  const OTHER = { ...REMOTE, url: "http://other/mcp" }

  async function saveOverNewer() {
    patchMCP.mockRejectedValueOnce({ response: { status: 409, data: { detail: "changed" } } })
    listMCP.mockResolvedValue({ servers: [OTHER] })
    const wrapper = await mountModal(REMOTE)
    const { read, write } = form(wrapper)
    await write("url", "http://mine/mcp")
    await press(SAVE)
    expect(patchMCP.mock.lastCall[1].based_on).toEqual(REMOTE)
    expect(document.body.querySelector("[data-test=mcp-newer]")).not.toBeNull()
    expect(read("url")).toBe("http://mine/mcp")
    expect(wrapper.emitted("saved")).toBeUndefined()
    return { wrapper, read }
  }

  it("is loaded when the user asks for it", async () => {
    const { read } = await saveOverNewer()
    await press("[data-test=mcp-load-newer]")
    expect(read("url")).toBe("http://other/mcp")
    expect(document.body.querySelector("[data-test=mcp-newer]")).toBeNull()
  })

  it("is saved over when the user saves again", async () => {
    const { wrapper } = await saveOverNewer()
    await press(SAVE)
    expect(patchMCP.mock.lastCall[1]).toMatchObject({ url: "http://mine/mcp", based_on: OTHER })
    expect(wrapper.emitted("saved")).toHaveLength(1)
  })
})
