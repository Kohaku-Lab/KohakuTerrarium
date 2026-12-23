import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/utils/api", () => ({ sessionAPI: { listActive: vi.fn() } }))

import { tabTitle } from "@/components/shell/tabs/tabTitle"
import { useSessionTitle } from "@/composables/useSessionTitle"
import { useConversationsStore } from "@/stores/conversations"
import { useInstancesStore } from "@/stores/instances"
import { useTabsStore } from "@/stores/tabs"
import { sessionAPI } from "@/utils/api"

const ID = "graph_c61afe01d87b"
const t = (key) => key

beforeEach(() => setActivePinia(createPinia()))

function shownOn(tab) {
  return useSessionTitle({ target: () => tab.target, given: () => [tab.config_name] }).name
}

describe("the name of a session tab", () => {
  it("stays when the server lists the session by its id, and after the session is gone", async () => {
    const tabs = useTabsStore()
    await tabs.openSurface(ID, "chat", { config_name: "guide" })
    const tab = tabs.byId[`attach:${ID}`]
    const name = shownOn(tab)

    for (const listed of [[{ session_id: ID, name: ID, creatures: 1 }], []]) {
      sessionAPI.listActive.mockResolvedValue(listed)
      await useInstancesStore().fetchAll()
      expect(name.value).toBe("guide")
      expect(tabTitle(tab, t)).toBe("guide")
    }

    // The saved layout is what a reloaded page starts from.
    const saved = JSON.parse(JSON.stringify(tabs.serializeToStorage()))
    setActivePinia(createPinia())
    useTabsStore().loadFromStorage(saved)
    expect(shownOn(useTabsStore().byId[`attach:${ID}`]).value).toBe("guide")
  })

  it("is found in either list when the tab knows only the id", () => {
    const name = shownOn({ target: ID, config_name: ID })
    expect(name.value).toBe(ID)
    const conversations = useConversationsStore()
    conversations.rows = [{ runtime_id: ID, saved_name: ID, title: "", config_name: ID }]
    expect(name.value).toBe(ID)
    conversations.rows = [{ runtime_id: ID, saved_name: ID, title: "", config_name: "guide" }]
    expect(name.value).toBe("guide")
    conversations.rows = []
    useInstancesStore().list = [{ id: ID, config_name: "helper" }]
    expect(name.value).toBe("helper")
  })

  it("follows a new name", () => {
    const name = shownOn({ target: ID, config_name: "guide" })
    useInstancesStore().list = [{ id: ID, config_name: "guide 2" }]
    expect(name.value).toBe("guide 2")
    useConversationsStore().rows = [{ runtime_id: ID, title: "First steps" }]
    expect(name.value).toBe("First steps")
  })
})
