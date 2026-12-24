import { mount } from "@vue/test-utils"
import { ElDialog, ElDrawer, ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, nextTick, reactive } from "vue"

import ModalShell from "@/design/ModalShell.vue"
import { _resetShellKindForTests, useShellKind } from "@/platform/device/useShellKind"
import { _resetTouchHistoryForTests, openOverlay } from "@/platform/navigation/touchHistory"
import "@/platform/navigation/dialogBack"
import { closeQuestionsOnBack } from "@/platform/navigation/windowBack"
import { openImageLightbox } from "@/platform/links/imageLightbox"

const wait = (ms = 60) => new Promise((resolve) => setTimeout(resolve, ms))
const depth = () => window.history.state?.ktDepth ?? 0

async function back() {
  window.history.back()
  await wait()
}

beforeAll(() => closeQuestionsOnBack(ElMessageBox))

let page
let mounted
beforeEach(async () => {
  setActivePinia(createPinia())
  _resetShellKindForTests()
  useShellKind().setOverride("compact")
  mounted = []
  page = { close: vi.fn(), levels: 1 }
  openOverlay(page)
  await wait()
})

afterEach(() => {
  mounted.forEach((w) => w.unmount())
  _resetTouchHistoryForTests()
  _resetShellKindForTests()
  window.localStorage.clear()
  window.history.replaceState(null, "")
  document.body.innerHTML = ""
})

/** Windows of `component` over each other, each with its own `open` in the returned state. */
function show(component, ...propsOfEach) {
  const state = reactive(propsOfEach.map(() => ({ open: false })))
  const Host = defineComponent({
    render: () =>
      propsOfEach.map((props, i) =>
        h(component, {
          title: `Window ${i}`,
          ...props,
          modelValue: state[i].open,
          "onUpdate:modelValue": (open) => (state[i].open = open),
        }),
      ),
  })
  // The real transition: a dialog says that it closes when its fading begins.
  mounted.push(mount(Host, { attachTo: document.body, global: { stubs: { transition: false } } }))
  return state
}

async function open(...states) {
  for (const state of states) {
    state.open = true
    await wait()
  }
}

describe("Back while a question is open", () => {
  for (const [kind, args] of [
    ["confirm", ["Delete it?", "Delete", { type: "warning" }]],
    ["confirm", ["Delete it?", { type: "warning" }]],
    ["prompt", ["", "New folder", {}]],
    ["alert", ["Done", "Result"]],
  ]) {
    it(`closes a ${kind} with ${args.length} arguments and leaves what is below`, async () => {
      const refused = ElMessageBox[kind](...args).catch((reason) => reason)
      await wait()
      expect(document.querySelector(".el-message-box").textContent).toContain(args[0])
      expect(depth()).toBe(2)

      await back()
      expect(await refused).toBe("cancel")
      expect(page.close).not.toHaveBeenCalled()
      expect(depth()).toBe(1)

      await back()
      expect(page.close).toHaveBeenCalledOnce()
    })
  }

  it("closes only the last of two", async () => {
    const first = vi.fn()
    ElMessageBox.confirm("one", "One").catch(first)
    await wait()
    const second = ElMessageBox.confirm("two", "Two").catch((reason) => reason)
    await wait()
    await back()
    expect(await second).toBe("cancel")
    expect(first).not.toHaveBeenCalled()
    expect(depth()).toBe(2)
  })

  it("keeps a question that refuses to close, and asks it again", async () => {
    let ready = false
    const beforeClose = vi.fn((_action, _box, done) => ready && done())
    const refused = ElMessageBox.confirm("busy", "Busy", { beforeClose }).catch((r) => r)
    await wait()
    await back()
    expect(beforeClose).toHaveBeenCalledOnce()
    expect(depth()).toBe(2)
    ready = true
    await back()
    expect(await refused).toBe("cancel")
  })

  it("takes its entry back once it is answered, and keeps its own class", async () => {
    const answered = ElMessageBox.confirm("Go on?", "Go", { customClass: "mine" })
    await wait()
    expect(depth()).toBe(2)
    document.querySelector(".mine .el-button--primary").click()
    expect(await answered).toBe("confirm")
    await wait()
    expect(depth()).toBe(1)
    expect(page.close).not.toHaveBeenCalled()
  })
})

describe.each([
  ["dialog", ElDialog],
  ["drawer", ElDrawer],
])("Back while a %s is open", (_name, component) => {
  it("closes one window at a time, the last one first", async () => {
    const onClose = vi.fn()
    const [below, above] = show(component, { onClose }, {})
    await open(below, above)
    expect(depth()).toBe(3)

    // The second Back comes while the first window is still fading out.
    window.history.back()
    await wait(20)
    expect(onClose).not.toHaveBeenCalled()
    await back()
    expect(onClose).toHaveBeenCalledOnce()
    expect(page.close).not.toHaveBeenCalled()
    expect(depth()).toBe(1)

    await back()
    expect(page.close).toHaveBeenCalledOnce()
  })

  it("asks first when the close button would", async () => {
    const beforeClose = vi.fn((done) =>
      ElMessageBox.confirm("Discard?", "Unsaved").then(
        () => done(),
        () => {},
      ),
    )
    const onClose = vi.fn()
    const [state] = show(component, { beforeClose, onClose })
    await open(state)
    await back()
    expect(beforeClose).toHaveBeenCalledOnce()
    expect(depth()).toBe(3)

    // Back takes the question away and leaves the window.
    await back()
    expect(onClose).not.toHaveBeenCalled()
    expect(depth()).toBe(2)

    await back()
    document.querySelector(".el-message-box__btns .el-button--primary").click()
    await wait()
    expect(onClose).toHaveBeenCalledOnce()
    expect(depth()).toBe(1)
  })

  it("keeps a window without a way to close it, and the page behind it", async () => {
    const onClose = vi.fn()
    const [state] = show(component, { showClose: false, closeOnClickModal: false, onClose })
    await open(state)
    await back()
    await back()
    expect(onClose).not.toHaveBeenCalled()
    expect(page.close).not.toHaveBeenCalled()
    expect(depth()).toBe(2)
  })

  it("counts a window again that is opened again", async () => {
    const [state] = show(component, {})
    await open(state)
    await back()
    expect(depth()).toBe(1)
    state.open = false
    await nextTick()
    await open(state)
    expect(depth()).toBe(2)
  })
})

describe("Back while a window of our own is open", () => {
  it("closes a picture over a dialog first", async () => {
    const [state] = show(ElDialog, {})
    await open(state)
    openImageLightbox("/a.png")
    await wait()
    expect(depth()).toBe(3)
    await back()
    expect(document.querySelector("[data-kt-image-lightbox]")).toBeNull()
    expect(depth()).toBe(2)
  })

  it("closes a modal shell", async () => {
    const w = mount(ModalShell, { attachTo: document.body })
    mounted.push(w)
    await wait()
    await back()
    expect(w.emitted("close")).toHaveLength(1)
    expect(page.close).not.toHaveBeenCalled()
  })
})

it("leaves Back alone on the desktop", async () => {
  useShellKind().setOverride("desktop")
  const [state] = show(ElDialog, {})
  await open(state)
  ElMessageBox.confirm("Go on?", "Go").catch(() => {})
  openImageLightbox("/a.png")
  mounted.push(mount(ModalShell, { attachTo: document.body }))
  await wait()
  expect(depth()).toBe(1)
})
