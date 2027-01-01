/**
 * What covers the top of the page gives the line of an iPhone's clock its colour, and only as
 * long as it is there. Safari sees another colour only on an element that is put in anew.
 */

import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, expect, it } from "vitest"
import { defineComponent, h, nextTick, ref } from "vue"

import { useTopBar } from "@/design/dom/useTopBar"
import { closeImageLightbox, openImageLightbox } from "@/platform/links/imageLightbox"

const AMBER = "rgb(250, 240, 220)"
const CORAL = "rgb(250, 220, 215)"
const edge = () => document.querySelector(".kt-top-edge")

const Bar = defineComponent({
  props: { shown: Boolean, color: { type: String, default: AMBER } },
  setup(props) {
    const bar = ref(null)
    useTopBar(bar)
    return () =>
      props.shown && h("div", { ref: bar, style: { zIndex: 40, backgroundColor: props.color } })
  },
})

let bar
beforeEach(() => {
  document.documentElement.style.setProperty("--v2-chrome", "#eeeae4")
  document.body.innerHTML = '<div class="kt-top-edge"></div>'
  bar = mount(Bar, { attachTo: document.body, props: { shown: false } })
})
afterEach(() => {
  closeImageLightbox()
  bar.unmount()
})

it("has the colour of the topmost that covers the top, each time on a new element", async () => {
  const seen = [edge()]
  const now = async () => {
    await nextTick()
    expect(document.querySelectorAll(".kt-top-edge")).toHaveLength(1)
    expect(seen).not.toContain(edge())
    seen.push(edge())
    return edge().style.backgroundColor
  }

  await bar.setProps({ shown: true })
  expect(await now()).toBe(AMBER)
  await bar.setProps({ color: CORAL })
  expect(await now()).toBe(CORAL)

  openImageLightbox("/picture.png")
  expect(await now()).toMatch(/^rgba\(0, 0, 0/)
  await bar.setProps({ color: AMBER })
  expect(edge()).toBe(seen.at(-1))

  closeImageLightbox()
  expect(await now()).toBe(AMBER)
  await bar.setProps({ shown: false })
  expect(await now()).toBe("")
})
