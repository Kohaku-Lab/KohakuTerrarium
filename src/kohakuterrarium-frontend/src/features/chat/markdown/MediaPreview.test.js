import { mount } from "@vue/test-utils"
import { createPinia } from "pinia"
import { afterEach, describe, expect, it } from "vitest"
import { h } from "vue"

import { MediaImage } from "./MediaPreview"
import { closeImageLightbox } from "@/platform/links/imageLightbox"

const SRC = "data:image/png;base64,iVBORw0KGgo="
afterEach(closeImageLightbox)

describe("a picture of a message", () => {
  it.each([
    ["div", true],
    ["a", false],
    ["button", false],
  ])("in a %s shows itself large at a click: %s", async (tag, large) => {
    const around = mount(() => h(tag, h(MediaImage, { src: SRC })), {
      global: { plugins: [createPinia()] },
      attachTo: document.body,
    })
    await around.vm.$nextTick()
    await around.get("img").trigger("click")
    expect(Boolean(document.querySelector("[data-kt-image-lightbox]"))).toBe(large)
    around.unmount()
  })
})
