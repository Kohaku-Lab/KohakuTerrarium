import { flushPromises } from "@vue/test-utils"
import { afterEach, expect, it, vi } from "vitest"

import { loadLaterIcons } from "./laterIcons"

afterEach(() => document.head.replaceChildren())

const sheets = () => [...document.head.children].map((link) => link.rel)

it("waits for the sheet of the icons, and asks for it again when it did not come", async () => {
  document.head.innerHTML = '<link rel="prefetch" data-later href="/assets/icons-a.css">'
  // This DOM loads no files: every sheet fails.
  const asked = loadLaterIcons()
  expect(sheets()).toEqual(["stylesheet"])
  await asked
  expect(sheets()).toEqual(["prefetch"])

  const here = vi.fn()
  const again = loadLaterIcons()
  loadLaterIcons().then(here)
  await Promise.resolve()
  expect(here).not.toHaveBeenCalled()
  document.head.children[0].dispatchEvent(new Event("load"))
  await again
  await flushPromises()
  expect(here).toHaveBeenCalledOnce()
})
