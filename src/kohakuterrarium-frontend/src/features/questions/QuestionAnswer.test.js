import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

vi.mock("@/features/shell/newSession/FolderChoice.vue", () => ({
  default: {
    props: ["modelValue", "node"],
    emits: ["pick"],
    template:
      "<button v-if='modelValue' data-test='chooser' :data-node='node' @click=\"$emit('pick', '/notes')\" />",
  },
}))

import QuestionAnswer from "./QuestionAnswer.vue"

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
})
afterEach(() => vi.useRealTimers())

const at = (w, name) => w.find(`[data-test="${name}"]`)

it.each([
  ["", "_host"],
  ["desk", "desk"],
])("answers with a folder picked on the machine of the creature: %j", async (machine, node) => {
  const w = mount(QuestionAnswer, { props: { id: `q-${node}`, spec: { folder: true }, machine } })
  await at(w, "question-words").setValue("only the ones of May")
  await at(w, "question-folder").trigger("click")
  expect(at(w, "chooser").attributes("data-node")).toBe(node)
  await at(w, "chooser").trigger("click")
  await flushPromises()
  expect(w.emitted("answer")).toEqual([["submit", { text: "/notes\nonly the ones of May" }]])
})

it("offers no folder where none is asked for", () => {
  const w = mount(QuestionAnswer, { props: { id: "q", spec: { takes_yes: true } } })
  expect(at(w, "question-folder").exists()).toBe(false)
})
