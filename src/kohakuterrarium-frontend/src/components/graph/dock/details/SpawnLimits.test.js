import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { buildGraphModel } from "@/utils/graph/data/model"

import SpawnLimits from "./SpawnLimits.vue"

const spawn = (child_generations, total) => ({ child_generations, total })
const model = buildGraphModel({
  graphs: [
    {
      graph_id: "g",
      creatures: [
        { creature_id: "lead", is_privileged: true, generations_left: null, spawn: spawn(2, 20) },
        {
          creature_id: "coder",
          parent_creature_id: "lead",
          generations_left: 4,
          spawn: spawn(3, 20),
        },
        { creature_id: "old" },
      ],
    },
  ],
})

function open(id, setSpawnBudget = vi.fn()) {
  const creature = model.creatures.find((c) => c.id === id)
  const wrapper = mount(SpawnLimits, { props: { model, creature, actions: { setSpawnBudget } } })
  return { wrapper, creature, setSpawnBudget }
}
const at = (wrapper, key) => wrapper.find(`[data-test='spawn-${key}']`)

beforeEach(() => setActivePinia(createPinia()))

describe("SpawnLimits", () => {
  it("shows a privileged creature what its new ones get and how many may live below it", async () => {
    const { wrapper, creature, setSpawnBudget } = open("lead")
    expect(wrapper.text()).toContain("each new creature")
    expect(wrapper.text()).toContain("below it: 1")
    expect(at(wrapper, "generations").element.value).toBe("2")
    await at(wrapper, "total").setValue("unlimited")
    expect(setSpawnBudget).toHaveBeenLastCalledWith(creature, { total: "unlimited" })
    await flushPromises()
    await at(wrapper, "generations").setValue("0")
    expect(setSpawnBudget).toHaveBeenLastCalledWith(creature, { generations: 0 })
  })

  it("offers the current number, shows it again after a refusal, and leaves the total to the top", async () => {
    const { wrapper } = open("coder", vi.fn().mockResolvedValue(null))
    expect(at(wrapper, "total").exists()).toBe(false)
    expect(at(wrapper, "generations").element.value).toBe("4")
    await at(wrapper, "generations").setValue("1")
    await flushPromises()
    expect(at(wrapper, "generations").element.value).toBe("4")
  })

  it("shows nothing for a server that does not tell the limits", () => {
    expect(open("old").wrapper.find("select").exists()).toBe(false)
  })
})
