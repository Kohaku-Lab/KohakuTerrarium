/** MCP servers in Settings: pasted or typed, saved on the chosen machine, and tried. */

import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus, { ElMessage } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({
  sessionAPI: {},
  settingsAPI: {
    listMCP: vi.fn(),
    addMCP: vi.fn(async () => ({})),
    readMCP: vi.fn(),
    testMCP: vi.fn(),
    removeMCP: vi.fn(async () => ({})),
    mcpUsage: vi.fn(async () => []),
  },
}))

import NodeScope from "@/features/cluster/NodeScope.vue"
import { settingsAPI } from "@/platform/api/api"
import { translate } from "@/platform/i18n/i18n"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"

import McpSection from "./McpSection.vue"

const FILES = { name: "files", transport: "stdio", command: "npx", args: ["-y", "a b"] }
let saved

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  vi.spyOn(ElMessage, "success").mockImplementation(() => {})
  saved = { _host: [FILES], w1: [] }
  settingsAPI.listMCP.mockImplementation(async (node) => ({ servers: [...saved[node]] }))
  settingsAPI.addMCP.mockImplementation(async (server, node) => {
    saved[node] = [...saved[node].filter((one) => one.name !== server.name), server]
  })
  settingsAPI.testMCP.mockResolvedValue({ ok: true, tool_count: 1, tools: ["t"], elapsed_ms: 5 })
})

async function shown() {
  const page = mount(McpSection, {
    global: { plugins: [ElementPlus], stubs: { NodeScope: true, MCPServerEditModal: true } },
  })
  await flushPromises()
  const press = async (control) => {
    await page.get(`[data-control='${control}']`).trigger("click")
    await flushPromises()
  }
  const paste = (text) => page.get("textarea[data-control='mcp.paste']").setValue(text)
  return { page, press, paste }
}

it("asks for what a pasted README leaves open, saves on the chosen machine and tries it", async () => {
  const { page, press, paste } = await shown()
  expect(page.text()).toContain('npx -y "a b"')
  page.getComponent(NodeScope).vm.$emit("update:modelValue", "w1")
  await flushPromises()
  expect(page.findAll("[data-test=mcp-server]")).toHaveLength(0)

  const server = { name: "gh", transport: "stdio", command: "gh", args: ["x", "/path/to/y"] }
  settingsAPI.readMCP.mockResolvedValue({
    servers: [{ ...server, env: { TOKEN: "" } }],
    blanks: [
      { server: "gh", field: "args", key: "1", value: "/path/to/y" },
      { server: "gh", field: "env", key: "TOKEN", value: "" },
    ],
  })
  await paste('{"mcpServers": {}}')
  await press("mcp.addPasted")
  expect(settingsAPI.addMCP).not.toHaveBeenCalled()
  const [path, token] = page.findAll("[data-test=mcp-blank] input")
  await path.setValue("/home/me")
  await token.setValue("abc")
  await press("mcp.addPasted")
  expect(saved.w1).toEqual([{ ...server, args: ["x", "/home/me"], env: { TOKEN: "abc" } }])
  expect(saved._host).toEqual([FILES])
  expect(settingsAPI.testMCP.mock.lastCall[2]).toEqual({ node: "w1" })
  expect(page.get("[data-test=mcp-try-result]").text()).toContain("t")
})

it("keeps a text that says nothing and tells why", async () => {
  const { page, press, paste } = await shown()
  settingsAPI.readMCP.mockRejectedValue({ response: { data: { detail: "line 2" } } })
  await paste("{")
  await press("mcp.addPasted")
  expect(page.get("[data-test=mcp-paste-wrong]").text()).toBe("line 2")
  expect(page.get("textarea[data-control='mcp.paste']").element.value).toBe("{")
})

it("says before it replaces a server of the same name", async () => {
  const { page, press, paste } = await shown()
  await page.get("input[data-control='mcp.name']").setValue("files")
  expect(page.find("[data-test=mcp-name-taken]").exists()).toBe(true)
  await page.get("input[data-control='mcp.command']").setValue("uvx")
  await press("mcp.add")
  expect(saved._host).toEqual([{ name: "files", transport: "stdio", command: "uvx", args: [] }])
  expect(page.find("[data-test=mcp-name-taken]").exists()).toBe(false)

  settingsAPI.readMCP.mockResolvedValue({ servers: [FILES], blanks: [] })
  await paste("npx")
  await press("mcp.addPasted")
  expect(page.text()).toContain(translate("en", "settings.mcp.replaces", { names: "files" }))
  expect(saved._host[0].command).toBe("uvx")
  await press("mcp.addPasted")
  expect(saved._host).toEqual([FILES])
})

it("leads to the servers of a conversation once one runs", async () => {
  const { page } = await shown()
  const link = () => page.find("[data-test=mcp-to-conversation]")
  expect(link().exists()).toBe(false)
  const place = translate("en", "settings.mcp.forOne.place")
  expect(page.get("[data-test=mcp-for-one]").text()).toContain(place)
  useConversationsStore().$patch({ rows: [{ is_live: true, runtime_id: "s1" }] })
  await flushPromises()
  await link().trigger("click")
  expect(useTabsStore().takeWantedChat("s1").then).toEqual({
    way: "openSettings",
    args: ["modules", { kind: "servers" }],
  })
})
