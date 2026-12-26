/** The empty chat names the folder its creature works in and lets one choose another. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

const api = vi.hoisted(() => ({
  setWorkingDir: vi.fn(),
  listTriggers: async () => [],
}))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  terrariumAPI: api,
}))

import ChatEmptyHero from "./ChatEmptyHero.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"

const instance = ref(null)
const refresh = vi.fn(async () => {
  instance.value = { ...instance.value, creatures: [{ name: "alice", pwd: "C:\\work\\shop" }] }
})
const FolderChoice = {
  props: ["modelValue", "initial", "node"],
  emits: ["pick"],
  template: "<i v-if='modelValue' data-test='choice' :data-from='initial' :data-node='node' />",
}
let hero
const at = (name) => hero.find(`[data-test="${name}"]`)

function show(creature) {
  instance.value = { id: "g1", creatures: [creature], channels: [] }
  const chat = reactive({ activeTab: "alice", runningJobs: {} })
  const Host = defineComponent({
    setup() {
      provideSessionV2(createSessionV2({ instance, instanceId: ref("g1"), chat, refresh }))
      return () => h(ChatEmptyHero, { tabKey: "alice" })
    },
  })
  hero = mount(Host, { global: { stubs: { FolderChoice } } })
}

async function pick(path) {
  await at("work-folder-choose").trigger("click")
  hero.findComponent(FolderChoice).vm.$emit("pick", path)
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
})
afterEach(() => hero.unmount())

it("shows the folder, takes another one with the creatures beside it, and shows that", async () => {
  show({ name: "alice", pwd: "C:\\kt\\practice", home_node: "gpu" })
  expect(at("work-folder").text()).toContain("C:\\kt\\practice")
  await pick("C:\\work\\shop")
  expect(at("choice").attributes()).toMatchObject({
    "data-from": "C:\\work\\shop",
    "data-node": "_host",
  })
  expect(api.setWorkingDir).toHaveBeenCalledWith("g1", "alice", "C:\\work\\shop", {
    withUnused: true,
  })
  expect(at("work-folder").text()).toContain("C:\\work\\shop")
})

it("asks the machine of the creature, and says why a folder was not taken", async () => {
  show({ name: "alice", pwd: "/srv/a", home_node: "gpu" })
  api.setWorkingDir.mockRejectedValue(new Error("no such folder"))
  await pick("/srv/b")
  expect(at("choice").attributes("data-node")).toBe("gpu")
  expect(at("work-folder-error").text()).toBe("no such folder")
  expect(at("work-folder").text()).toContain("/srv/a")
})

it("names no folder for an agent outside KT", () => {
  show({ name: "alice", pwd: "/srv/a", guest: true })
  expect(at("work-folder").exists()).toBe(false)
})
