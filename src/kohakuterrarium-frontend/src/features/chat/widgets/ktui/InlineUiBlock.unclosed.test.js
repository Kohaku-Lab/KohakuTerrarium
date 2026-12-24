import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import InlineUiBlock from "./InlineUiBlock.vue"

const TRUNCATED = '<ui><stack><text>first</text><card title="Plan"><text>step one'
const note = (w) => w.find('[data-test="inline-ui-incomplete"]')

describe("InlineUiBlock with a source that never closes", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("draws what it has and says the block is incomplete once the reply ended", () => {
    const w = mount(InlineUiBlock, {
      props: { source: TRUNCATED, closed: false, streaming: false },
    })
    expect(w.find('[data-test="ktui"]').exists()).toBe(true)
    expect(w.text()).toContain("step one")
    expect(w.find('[data-test="inline-ui-error"]').exists()).toBe(false)
    expect(note(w).text()).toContain("incomplete")
  })
})
