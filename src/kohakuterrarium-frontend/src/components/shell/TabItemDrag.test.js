import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import TabGroup from "@/components/shell/TabGroup.vue"
import { _resetForTests } from "@/composables/useSplitDrag"
import { useTabsStore } from "@/stores/tabs"

const BODY = { left: 0, top: 32, width: 1000, height: 600 }
const PICTURE = { "text/uri-list": "https://example.test/a.png" }

function transfer(data = {}) {
  return {
    get types() {
      return Object.keys(data)
    },
    setData: (type, value) => (data[type] = value),
    getData: (type) => data[type] || "",
  }
}

function fire(element, type, dataTransfer) {
  const event = new MouseEvent(type, {
    bubbles: true,
    cancelable: true,
    clientX: 950,
    clientY: 300,
  })
  Object.defineProperty(event, "dataTransfer", { value: dataTransfer })
  element.dispatchEvent(event)
}

// A message box: it takes every drop itself, so the group around it never sees one.
const MessageBox = { template: '<textarea @dragover.prevent @drop.prevent.stop="() => {}" />' }

let tabs
let wrapper

beforeEach(() => {
  localStorage.clear()
  _resetForTests()
  setActivePinia(createPinia())
  tabs = useTabsStore()
  tabs.openTab({ kind: "code-editor", id: "code-editor:a", slug: "a" })
  tabs.openTab({ kind: "code-editor", id: "code-editor:b", slug: "b" })
  wrapper = mount(TabGroup, {
    props: { groupId: tabs.focusedGroupId },
    global: { stubs: { TabContent: MessageBox } },
  })
  wrapper.find("textarea").element.parentElement.getBoundingClientRect = () => BODY
})

describe("the end of a tab drag", () => {
  it("removes the split tint and leaves later drags alone, wherever the tab was released", async () => {
    const tab = wrapper.find("[draggable=true]").element
    const box = wrapper.find("textarea").element
    const tint = () => wrapper.find(".bg-iolite\\/25").exists()
    const dragged = transfer()

    fire(tab, "dragstart", dragged)
    fire(box, "dragover", dragged)
    await wrapper.vm.$nextTick()
    expect(tint()).toBe(true)

    fire(box, "drop", dragged)
    fire(tab, "dragend", dragged)
    await wrapper.vm.$nextTick()
    expect(tint()).toBe(false)

    const body = box.parentElement
    fire(body, "dragover", transfer({ ...PICTURE }))
    fire(body, "drop", transfer({ ...PICTURE }))
    await wrapper.vm.$nextTick()
    expect(tint()).toBe(false)
    expect(tabs.groupCount).toBe(1)
  })
})
