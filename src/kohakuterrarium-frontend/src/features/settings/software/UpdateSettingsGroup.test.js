import { mount } from "@vue/test-utils"
import { describe, expect, it, vi } from "vitest"
import { ref } from "vue"

vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

import UpdateSettingsGroup from "./UpdateSettingsGroup.vue"

const Control = {
  props: ["disabled"],
  template: '<div :data-disabled="String(disabled)"><slot /></div>',
}

function mountGroup(managed) {
  const update = {
    form: { updateMode: "notify-on-launch", channel: "stable" },
    probe: { latest: null },
    managed: ref(managed),
    edit: vi.fn(),
  }
  return mount(UpdateSettingsGroup, {
    props: { update },
    global: { stubs: { "el-select": Control, "el-option": true, "el-segmented": Control } },
  })
}

describe("UpdateSettingsGroup", () => {
  it.each([
    [false, "true"],
    [true, "false"],
  ])("managed=%s disables the update mode and channel controls: %s", (managed, disabled) => {
    const wrapper = mountGroup(managed)
    expect(wrapper.get('[data-test="update-mode"]').attributes("data-disabled")).toBe(disabled)
    expect(wrapper.get('[data-test="update-channel"]').attributes("data-disabled")).toBe(disabled)
  })
})
