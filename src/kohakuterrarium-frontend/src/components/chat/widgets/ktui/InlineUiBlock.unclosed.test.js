import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import InlineUiBlock from "./InlineUiBlock.vue"

const TRUNCATED = '<ui><stack><text>first</text><card title="Plan"><text>step one'

describe("InlineUiBlock with a source that never closes", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("draws what it has, without an error, when the stream ended before </ui>", () => {
    const w = mount(InlineUiBlock, {
      props: { source: TRUNCATED, closed: false, streaming: false },
    })
    expect(w.find('[data-test="ktui"]').exists()).toBe(true)
    expect(w.find('[data-test="inline-ui-error"]').exists()).toBe(false)
    expect(w.find('[data-test="inline-ui-skipped"]').exists()).toBe(false)
  })
})
