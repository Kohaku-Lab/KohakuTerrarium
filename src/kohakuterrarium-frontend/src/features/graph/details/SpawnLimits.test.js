import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { buildGraphModel } from "@/features/graph/model/data/model"

import SpawnLimits from "./SpawnLimits.vue"

const spawn = (limit, first = 16, ratio = 0.5) => ({ limit, child_limit: 8, first, ratio })
const child = (creature_id, parent_creature_id, limit) => ({
  creature_id,
  parent_creature_id,
  spawn: spawn(limit),
})
const model = buildGraphModel({
  graphs: [
    {
      graph_id: "g",
      creatures: [
        { creature_id: "lead", is_privileged: true, spawn: spawn(null) },
        child("coder", "lead", 2),
        child("tester", "coder", 0),
        child("runner", "tester", 5),
        { creature_id: "old", generations_left: 2, spawn: { child_generations: 1, total: 20 } },
      ],
    },
  ],
})

function open(id, setSpawnBudget = vi.fn()) {
  const creature = model.creatures.find((c) => c.id === id)
  const wrapper = mount(SpawnLimits, { props: { creature, actions: { setSpawnBudget } } })
  return { wrapper, creature, setSpawnBudget }
}
const at = (wrapper, key) => wrapper.find(`[data-test='spawn-${key}']`)

beforeEach(() => setActivePinia(createPinia()))

describe("SpawnLimits", () => {
  it("shows a privileged creature no limit of its own, but what the ones it spawns follow", async () => {
    const { wrapper, creature, setSpawnBudget } = open("lead")
    expect(wrapper.text()).toContain("below it: 3, no limit")
    expect(at(wrapper, "limit").exists()).toBe(false)
    expect(at(wrapper, "first").element.value).toBe("16")
    await at(wrapper, "first").setValue("unlimited")
    expect(setSpawnBudget).toHaveBeenLastCalledWith(creature, { first: "unlimited" })
    await flushPromises()
    await at(wrapper, "ratio").setValue("1")
    expect(setSpawnBudget).toHaveBeenLastCalledWith(creature, { ratio: 1 })
  })

  it("says that a creature is full, counting its children's children, and doubles its room", async () => {
    const { wrapper, creature, setSpawnBudget } = open("coder")
    expect(at(wrapper, "limit").element.value).toBe("2")
    expect(at(wrapper, "more").text()).toContain("Full: 2/2")
    await at(wrapper, "more").trigger("click")
    expect(setSpawnBudget).toHaveBeenLastCalledWith(creature, { limit: 4 })
  })

  it("does not call one full that may have nobody below it or still has room", () => {
    expect(at(open("tester").wrapper, "more").exists()).toBe(false)
    expect(at(open("runner").wrapper, "more").exists()).toBe(false)
  })

  it("shows the number again after a refusal", async () => {
    const { wrapper } = open("coder", vi.fn().mockResolvedValue(null))
    await at(wrapper, "limit").setValue("8")
    await flushPromises()
    expect(at(wrapper, "limit").element.value).toBe("2")
  })

  it("shows nothing for a server that does not tell the limits", () => {
    expect(open("old").wrapper.find("select").exists()).toBe(false)
  })
})
