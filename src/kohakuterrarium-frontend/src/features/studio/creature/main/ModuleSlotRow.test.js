import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { reactive } from "vue"

const schemaAPI = vi.hoisted(() => ({ moduleSchema: vi.fn() }))
vi.mock("@/features/studio/store/api", () => ({ schemaAPI }))

import ModuleSlotRow from "./ModuleSlotRow.vue"

const ElInput = {
  props: ["modelValue"],
  emits: ["update:modelValue"],
  template:
    '<textarea :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
}

let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

it("edits the options a plugin declares, a list of objects as JSON, and leaves out emptied ones", async () => {
  schemaAPI.moduleSchema.mockResolvedValue({
    params: [],
    warnings: [],
    schema: {
      profiles: { type: "list", item_type: "dict", default: [], doc: "Rules" },
      limits: { type: "dict", default: null },
    },
  })
  const entry = reactive({ name: "rules", options: { limits: { soft: 3 } } })
  const patches = []
  wrapper = mount(ModuleSlotRow, {
    props: {
      kind: "plugin",
      name: "rules",
      type: "package",
      entry,
      onPatch: (key, value) => {
        patches.push([key, value])
        const options = { ...entry.options }
        if (value === undefined) delete options[key.slice("options.".length)]
        else options[key.slice("options.".length)] = value
        entry.options = options
      },
    },
    global: { stubs: { ElInput, ElTooltip: { template: "<span><slot /></span>" } } },
  })
  await wrapper.find("button").trigger("click")
  await flushPromises()
  const field = (key) => wrapper.find(`[data-field="${key}"] textarea`)
  expect(JSON.parse(field("limits").element.value)).toEqual({ soft: 3 })

  await field("profiles").setValue('[{"name": "one"}]')
  await vi.advanceTimersByTimeAsync(100)
  await field("limits").setValue("")
  await vi.advanceTimersByTimeAsync(100)
  await flushPromises()
  expect(patches).toEqual([
    ["options.profiles", [{ name: "one" }]],
    ["options.limits", undefined],
  ])
  expect(JSON.parse(field("profiles").element.value)).toEqual([{ name: "one" }])
  expect(wrapper.find('[data-test="slot-options"]').text()).not.toContain("saves")
})
