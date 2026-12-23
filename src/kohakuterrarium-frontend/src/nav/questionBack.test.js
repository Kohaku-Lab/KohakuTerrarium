import { ElMessageBox } from "element-plus"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

import { closeQuestionsOnBack } from "@/nav/questionBack"
import { _resetTouchHistoryForTests, openOverlay } from "@/nav/touchHistory"

const wait = (ms = 60) => new Promise((resolve) => setTimeout(resolve, ms))

async function back() {
  window.history.back()
  await wait()
}

beforeAll(() => closeQuestionsOnBack(ElMessageBox))

let below
beforeEach(async () => {
  below = { close: vi.fn(), levels: 1 }
  openOverlay(below)
  await wait()
})

afterEach(() => {
  _resetTouchHistoryForTests()
  window.history.replaceState(null, "")
  document.body.innerHTML = ""
})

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
      expect(window.history.state.ktDepth).toBe(2)

      await back()
      expect(await refused).toBe("cancel")
      expect(below.close).not.toHaveBeenCalled()
      expect(window.history.state.ktDepth).toBe(1)

      await back()
      expect(below.close).toHaveBeenCalledOnce()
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
    expect(window.history.state.ktDepth).toBe(2)
  })

  it("keeps a question that refuses to close, and asks it again", async () => {
    let ready = false
    const beforeClose = vi.fn((_action, _box, done) => ready && done())
    const refused = ElMessageBox.confirm("busy", "Busy", { beforeClose }).catch((r) => r)
    await wait()
    await back()
    expect(beforeClose).toHaveBeenCalledOnce()
    expect(window.history.state.ktDepth).toBe(2)
    ready = true
    await back()
    expect(await refused).toBe("cancel")
  })
})

it("takes its entry back once the question is answered, and keeps its own class", async () => {
  const answered = ElMessageBox.confirm("Go on?", "Go", { customClass: "mine" })
  await wait()
  expect(window.history.state.ktDepth).toBe(2)
  document.querySelector(".mine .el-button--primary").click()
  expect(await answered).toBe("confirm")
  await wait()
  expect(window.history.state.ktDepth).toBe(1)
  expect(below.close).not.toHaveBeenCalled()
})
