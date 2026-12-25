/**
 * MCPServerEditModal tests — a remote server's HTTP headers are edited as
 * ``Name: value`` lines and saved with the patch; switching a server to stdio
 * clears them; the transport dropdown offers streamable HTTP and shows legacy
 * ``http`` entries as SSE.
 */

import { flushPromises, mount } from "@vue/test-utils"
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
      plugins: [pinia],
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

describe("MCPServerEditModal headers", () => {
  it("shows the stored headers one per line and saves edits as an object", async () => {
    const wrapper = await mountModal(REMOTE)
    expect(wrapper.vm.$.setupState.form.headersStr).toBe("Authorization: Bearer t0ken\nX-Team: kt")

    wrapper.vm.$.setupState.form.headersStr = "Authorization: Bearer new\n# note\nX-Other: a: b"
    await wrapper.vm.$.setupState.save()

    expect(patchMCP).toHaveBeenCalledTimes(1)
    const [name, patch] = patchMCP.mock.calls[0]
    expect(name).toBe("sandbox")
    expect(patch.headers).toEqual({ Authorization: "Bearer new", "X-Other": "a: b" })
    expect(patch.url).toBe("http://h/mcp")
    expect(patch.env).toEqual({})
  })

  it("clears the headers when the server becomes a stdio server", async () => {
    const wrapper = await mountModal(REMOTE)
    const state = wrapper.vm.$.setupState
    state.form.transport = "stdio"
    state.form.command = "npx"
    await state.save()

    const patch = patchMCP.mock.calls[0][1]
    expect(patch.headers).toEqual({})
    expect(patch.command).toBe("npx")
    expect(patch.url).toBe("")
  })
})

describe("MCPServerEditModal transport", () => {
  it("offers stdio, streamable HTTP and SSE with a hint for the current one", async () => {
    const wrapper = await mountModal({ ...REMOTE, transport: "streamable_http" })
    const state = wrapper.vm.$.setupState
    expect(state.transportOptions.map((o) => o.value)).toEqual(["stdio", "streamable_http", "sse"])
    expect(state.form.transport).toBe("streamable_http")
    const hint = () =>
      document.body.querySelector("[data-test=mcp-transport-hint]").textContent.trim()
    expect(hint()).toBe(translate("en", "settings.mcp.transportStreamableHttpHint"))
    state.form.transport = "sse"
    await flushPromises()
    expect(hint()).toBe(translate("en", "settings.mcp.transportSseHint"))
  })

  it("saves a streamable HTTP server with its URL and headers", async () => {
    const wrapper = await mountModal({ ...REMOTE, transport: "streamable_http" })
    await wrapper.vm.$.setupState.save()
    const patch = patchMCP.mock.calls[0][1]
    expect(patch.transport).toBe("streamable_http")
    expect(patch.url).toBe("http://h/mcp")
    expect(patch.headers).toEqual({ Authorization: "Bearer t0ken", "X-Team": "kt" })
    expect(patch.command).toBe("")
  })

  it("shows a legacy http entry as SSE and keeps it remote", async () => {
    const wrapper = await mountModal(REMOTE)
    const state = wrapper.vm.$.setupState
    expect(state.form.transport).toBe("sse")
    expect(document.body.querySelector("[data-test=mcp-url]")).not.toBeNull()
    await state.save()
    const patch = patchMCP.mock.calls[0][1]
    expect(patch.transport).toBe("sse")
    expect(patch.url).toBe("http://h/mcp")
  })

  it("switching a stdio server to streamable HTTP sends the URL, not the command", async () => {
    const wrapper = await mountModal({
      name: "fs",
      transport: "stdio",
      command: "npx",
      args: ["-y", "x"],
    })
    const state = wrapper.vm.$.setupState
    state.form.transport = "streamable_http"
    state.form.url = "http://127.0.0.1:8765/mcp"
    state.form.headersStr = "Authorization: Bearer ${SANDBOX_TOKEN}"
    await state.save()
    const patch = patchMCP.mock.calls[0][1]
    expect(patch).toMatchObject({
      transport: "streamable_http",
      url: "http://127.0.0.1:8765/mcp",
      headers: { Authorization: "Bearer ${SANDBOX_TOKEN}" },
      command: "",
      args: [],
      env: {},
    })
  })
})

describe("MCPServerEditModal and another window", () => {
  const OTHER = { ...REMOTE, url: "http://other/mcp" }
  const press = async (name) => {
    document.body.querySelector(`[data-test=${name}]`).click()
    await flushPromises()
  }

  async function saveOverNewer() {
    patchMCP.mockRejectedValueOnce({ response: { status: 409, data: { detail: "changed" } } })
    listMCP.mockResolvedValue({ servers: [OTHER] })
    const wrapper = await mountModal(REMOTE)
    const state = wrapper.vm.$.setupState
    state.form.url = "http://mine/mcp"
    await state.save()
    await flushPromises()
    expect(patchMCP.mock.lastCall[1].based_on).toEqual(REMOTE)
    expect(document.body.querySelector("[data-test=mcp-newer]")).not.toBeNull()
    expect(state.form.url).toBe("http://mine/mcp")
    expect(wrapper.emitted("saved")).toBeUndefined()
    return { wrapper, state }
  }

  it("shows that the server is another one by now and loads it when asked", async () => {
    const { state } = await saveOverNewer()
    await press("mcp-load-newer")
    expect(state.form.url).toBe("http://other/mcp")
    expect(document.body.querySelector("[data-test=mcp-newer]")).toBeNull()
  })

  it("saves over it when the user saves again", async () => {
    const { wrapper, state } = await saveOverNewer()
    await state.save()
    expect(patchMCP.mock.lastCall[1]).toMatchObject({ url: "http://mine/mcp", based_on: OTHER })
    expect(wrapper.emitted("saved")).toHaveLength(1)
  })
})
