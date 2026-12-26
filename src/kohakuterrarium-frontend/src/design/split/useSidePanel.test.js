import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, expect, it } from "vitest"
import { h, nextTick, ref } from "vue"

import { fakePaneWidth } from "./testing/paneWidth"
import { useSidePanel } from "./useSidePanel"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

const Panel = {
  setup() {
    const panel = ref(null)
    const { collapsed, floating, fold, toggle } = useSidePanel({ key: "k", panel, room: 40 })
    return () =>
      h(
        "aside",
        {
          ref: panel,
          "data-state": collapsed.value ? "strip" : floating.value ? "over" : "beside",
        },
        [
          h("button", { id: "toggle", onClick: toggle }),
          h("button", { id: "pick", onClick: fold }),
        ],
      )
  },
}
let pane, page
const state = () => page.get("aside").attributes("data-state")
const show = async () => {
  page = mount({ render: () => h("div", h(Panel)) })
  await nextTick()
}
beforeEach(() => {
  localStorage.clear()
  _resetUIPrefsForTests()
})
afterEach(() => {
  page.unmount()
  pane.restore()
})

it("folds in a pane without room, opens over the page there, and stands open again with room", async () => {
  pane = fakePaneWidth(1000)
  await show()
  expect(state()).toBe("beside")
  await pane.resize(400)
  expect(state()).toBe("strip")
  await page.get("#toggle").trigger("click")
  expect(state()).toBe("over")
  await page.get("#pick").trigger("click")
  expect(state()).toBe("strip")
  await page.get("#toggle").trigger("click")
  await pane.resize(1000)
  expect(state()).toBe("beside")
})

it("keeps the choice made with room, whatever is opened in a pane without it", async () => {
  pane = fakePaneWidth(1000)
  await show()
  await page.get("#toggle").trigger("click")
  await pane.resize(400)
  await page.get("#toggle").trigger("click")
  expect(state()).toBe("over")
  page.unmount()
  await pane.resize(1000)
  await show()
  expect(state()).toBe("strip")
})
