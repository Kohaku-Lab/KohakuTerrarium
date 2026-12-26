import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const part = vi.hoisted(() => ({ comes: null }))
vi.mock("@/design/dialog/elementQuestions", async () => {
  await part.comes
  throw new Error("Failed to fetch dynamically imported module")
})

import { ElMessageBox } from "@/design/dialog/questions"

const BUTTONS = { confirmButtonText: "Stop session", cancelButtonText: "Cancel" }
const shown = () =>
  vi.waitFor(() => {
    const form = document.querySelector("[data-test=plain-question]")
    expect(form).not.toBeNull()
    return form
  })
const press = (form, words) =>
  [...form.querySelectorAll("button")].find((one) => one.textContent === words).click()

beforeEach(() => setActivePinia(createPinia()))

it("asks all the same when the files of the page are gone, and takes yes and no", async () => {
  const yes = ElMessageBox.confirm("One creature works.", "Stop moss?", BUTTONS)
  const form = await shown()
  expect(form.textContent).toContain("Stop moss?")
  expect(form.textContent).toContain("One creature works.")
  press(form, "Stop session")
  await expect(yes).resolves.toBe("confirm")
  expect(document.querySelector("[data-test=plain-question]")).toBeNull()

  const no = ElMessageBox.confirm("One creature works.", "Stop moss?", BUTTONS)
  press(await shown(), "Cancel")
  await expect(no).rejects.toBe("cancel")

  const left = ElMessageBox.confirm("One creature works.", "Stop moss?", BUTTONS)
  await shown()
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))
  await expect(left).rejects.toBe("cancel")
})

it("asks for a name with the old one in its field", async () => {
  const name = ElMessageBox.prompt("A new name", "Rename", { ...BUTTONS, inputValue: "moss" })
  const form = await shown()
  const field = form.querySelector("input")
  expect(field.value).toBe("moss")
  expect(document.activeElement).toBe(field)
  field.value = "pier"
  field.dispatchEvent(new Event("input"))
  await flushPromises()
  press(form, "Stop session")
  await expect(name).resolves.toMatchObject({ value: "pier" })
})
