/** The MCP servers of one creature, before the server has said for whom each may be. */

import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"

vi.mock("@/platform/api/api", () => ({ creatureServersAPI: { choices: vi.fn() } }))

import { creatureServersAPI } from "@/platform/api/api"

import CreatureServers from "./CreatureServers.vue"
import { FOR_WHOM } from "./whose"

// Fault: a press on "this project" does nothing while the page still asks what may be chosen.
it("cannot be pressed until it is known what may be chosen", async () => {
  setActivePinia(createPinia())
  let answer
  creatureServersAPI.choices.mockReturnValue(new Promise((done) => (answer = done)))
  const plans = {
    name: "plans",
    source: "project",
    enabled: true,
    status: "waiting",
    tools: [],
    error: "",
  }
  const page = mount(CreatureServers, {
    props: { sessionId: "s", creatureId: "c", servers: [plans] },
    global: { plugins: [ElementPlus] },
  })
  const whose = () => page.get("[data-test=server-whose]")
  expect([whose().element.tagName, whose().element.disabled]).toEqual(["BUTTON", true])
  answer({ for_whom: [...FOR_WHOM], studio: null })
  await flushPromises()
  expect([whose().element.tagName, whose().element.disabled]).toEqual(["BUTTON", false])
  page.unmount()
})
