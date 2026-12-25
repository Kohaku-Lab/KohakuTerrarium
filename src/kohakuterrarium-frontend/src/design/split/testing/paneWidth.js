/** Gives every element of a test one width, and tells the page's observers when it changes. */

import { vi } from "vitest"
import { nextTick } from "vue"

export function fakePaneWidth(width) {
  const told = new Set()
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback) {
        this.tell = () => callback([])
      }
      observe() {
        told.add(this.tell)
      }
      unobserve() {}
      disconnect() {
        told.delete(this.tell)
      }
    },
  )
  const spy = vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(() => width)
  return {
    async resize(next) {
      width = next
      told.forEach((tell) => tell())
      await nextTick()
    },
    restore() {
      spy.mockRestore()
      vi.unstubAllGlobals()
    },
  }
}
