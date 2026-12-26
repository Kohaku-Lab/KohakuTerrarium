/** What a session shows of a creature that was changed in another window or by a creature. */

import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ browser: "closed", triggers: [] }))
vi.mock(
  "@/platform/ws/serverChanges/feed",
  () => import("@/platform/ws/serverChanges/testing/news"),
)
vi.mock("@/platform/api/api", async (original) => {
  const { moduleAPI, terrariumAPI, ...rest } = await original()
  return {
    ...rest,
    moduleAPI: {
      ...moduleAPI,
      list: async () => [
        {
          type: "plugin",
          name: "browser",
          schema: {},
          options: {},
          enabled: true,
          standing: server.browser,
        },
      ],
    },
    terrariumAPI: { ...terrariumAPI, listTriggers: async () => server.triggers },
  }
})

import PluginsWidget from "@/features/session/dock/widgets/PluginsWidget.vue"
import TriggersSection from "@/features/session/settings/TriggersSection.vue"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import ModuleSettings from "@/features/settings/modules/ModuleSettings.vue"
import { tellChanged } from "@/platform/ws/serverChanges/testing/news"

const INSTANCE = { id: "g1", graph_id: "g1", creatures: [{ creature_id: "c1", name: "a/b" }] }
const LOOK = {
  trigger_id: "t1",
  trigger_type: "timer",
  running: true,
  prompt: "Look at the cats.",
  time: { every_minutes: 60 },
}

beforeEach(() => {
  setActivePinia(createPinia())
  Object.assign(server, { browser: "closed", triggers: [] })
})

it.each([
  [
    "Plugins beside the chat",
    PluginsWidget,
    {},
    "modules",
    { browser: "" },
    "[data-test=standing]",
  ],
  [
    "Tools and plugins of the creature",
    ModuleSettings,
    { sessionId: "g1", creatureId: "a/b" },
    "modules",
    { browser: "" },
    "[data-test=standing]",
  ],
  ["its timed checks", TriggersSection, {}, "triggers", { triggers: [LOOK] }, null],
])("%s follow what was set elsewhere", async (_, Page, props, kind, change, standing) => {
  const { wrapper } = mountInSession(Page, {
    stubs: { ElSwitch: true },
    props,
    instance: INSTANCE,
    chat: phoneChat({ _rootSourceName: "a/b" }),
  })
  await flushPromises()
  const plugins = wrapper.findAll("[role=tab], button").find((one) => one.text() === "Plugins")
  await plugins?.trigger("click")
  const before = standing ? wrapper.find(standing).exists() : wrapper.text().includes(LOOK.prompt)
  expect(before).toBe(!!standing)

  Object.assign(server, change)
  tellChanged(`${kind}:g1/a%2Fb`)
  await flushPromises()
  const after = standing ? wrapper.find(standing).exists() : wrapper.text().includes(LOOK.prompt)
  expect(after).toBe(!standing)
  wrapper.unmount()
})

it("words of a new check stay while the list is read again", async () => {
  const { wrapper } = mountInSession(TriggersSection, {
    instance: INSTANCE,
    chat: phoneChat({ _rootSourceName: "a/b" }),
  })
  await flushPromises()
  await wrapper.get("[data-test=v2-check-add]").trigger("click")
  await wrapper.get("[data-test=v2-check-text]").setValue("Read your rules")
  server.triggers = [LOOK]
  tellChanged("triggers:g1/a%2Fb")
  await flushPromises()
  expect(wrapper.text()).toContain(LOOK.prompt)
  expect(wrapper.get("[data-test=v2-check-text]").element.value).toBe("Read your rules")
  wrapper.unmount()
})
