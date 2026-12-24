import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import { useGraphViewStore } from "@/features/graph/store/view"

import GraphToolbar from "./GraphToolbar.vue"

let view

async function open(name) {
  view = useGraphViewStore("bar")
  view.view = name
  const wrapper = mount(GraphToolbar, { props: { storeKey: "bar" } })
  await wrapper.find("[data-test='graph-display']").trigger("click")
  return wrapper
}
const option = (wrapper, id) => wrapper.find(`[data-option='${id}']`)

beforeEach(() => setActivePinia(createPinia()))

describe("GraphToolbar's Display menu", () => {
  it("offers only what the shown view draws", async () => {
    const wrapper = await open("flow")
    expect(option(wrapper, "channels:inline").exists()).toBe(false)
    await option(wrapper, "privileged:chips").trigger("click")
    expect(view.privilegedLinks).toBe("chips")
    view.view = "bus"
    await wrapper.vm.$nextTick()
    expect(option(wrapper, "privileged:chips").exists()).toBe(false)
    expect(option(wrapper, "minimap").exists()).toBe(false)
  })
})
