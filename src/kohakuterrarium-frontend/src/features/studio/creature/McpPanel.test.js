import { mount } from "@vue/test-utils"
import { expect, it, vi } from "vitest"

import McpPanel from "./McpPanel.vue"

vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

it("shows Streamable HTTP separately from legacy SSE and preserves remote fields", async () => {
  const servers = ["streamable_http", "Streamable-HTTP", "http", "sse", "stdio"].map(
    (transport) => ({ transport, name: transport, url: "https://example.org/mcp" }),
  )
  const wrapper = mount(McpPanel, {
    props: { servers },
    global: { stubs: { FoldOut: { template: "<div><slot /></div>" } } },
  })
  const selects = wrapper.findAll("select")
  expect(selects.map((s) => s.element.value)).toEqual([
    "streamable_http",
    "streamable_http",
    "sse",
    "sse",
    "stdio",
  ])
  expect(wrapper.emitted("update")).toBeUndefined()
  await selects[2].setValue("streamable_http")
  const [updated] = wrapper.emitted("update")[0]
  expect(updated[2]).toEqual({ ...servers[2], transport: "streamable_http" })
  expect(updated[1]).toEqual(servers[1])
})
