import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeAll, beforeEach, expect, it } from "vitest"

import GemFace from "@/features/gems/face/GemFace.vue"
import { gemRow } from "@/features/gems/testing"
import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import { lookOf } from "@/features/looks/store/catalog"

// The looks come after the first screen.
beforeAll(async () => {
  lookOf("onyx")
  await import("@/features/looks/store/ownLooks")
  await flushPromises()
})
beforeEach(() => setActivePinia(createPinia()))

/** What the figure of a Gems with these values in its row is to act. */
async function acted(values) {
  const gem = gemRow({ look: "onyx", ...values })
  const wrapper = mount(GemFace, {
    props: { look: "onyx", state: gem.state, gem, figure: 72 },
    global: { stubs: { ActingFigure: true } },
  })
  await flushPromises()
  const { situation, holds } = wrapper.findComponent(ActingFigure).props()
  wrapper.unmount()
  return [situation, holds]
}

it.each([
  ["nothing happens", {}, ["idle", ""]],
  ["it chose an act", { figure: "melt" }, ["idle", "melt"]],
  ["it works", { state: "working", figure: "melt" }, ["busy", "melt"]],
  ["it has a question", { state: "working", questions: [{ id: "q" }] }, ["wait", ""]],
  ["its last wake failed", { failures: 1 }, ["fail", ""]],
  ["it is night", { quiet_hours: true }, ["sleep", ""]],
  ["it works at night", { state: "working", quiet_hours: true }, ["busy", ""]],
])("acts as it is with a Gems when %s", async (_, values, wanted) => {
  expect(await acted(values)).toEqual(wanted)
})
