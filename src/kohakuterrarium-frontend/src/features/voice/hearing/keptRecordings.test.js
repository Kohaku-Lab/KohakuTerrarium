/** Kept recordings of one conversation, and the deletion of only the one that is meant. */

import { afterAll, beforeAll, beforeEach, expect, it, vi } from "vitest"

import {
  dropRecording,
  dropRecordings,
  keepRecording,
  keptRecording,
} from "@/platform/prefs/keptRecordings"

/** A small store with the calls `keptRecordings` makes; requests answer on microtasks. */
function memoryIndexedDB() {
  const rows = new Map()
  const request = (fill) => {
    const asked = {
      result: undefined,
      listeners: {},
      addEventListener(type, fn) {
        ;(this.listeners[type] ??= []).push(fn)
      },
    }
    queueMicrotask(() => {
      fill(asked)
      for (const fn of asked.listeners.success ?? []) fn({ target: asked })
    })
    return asked
  }
  const store = {
    put: (value, key) => request((asked) => (rows.set(key, value), (asked.result = key))),
    get: (key) => request((asked) => (asked.result = rows.get(key))),
    delete: (key) => request((asked) => (rows.delete(key), (asked.result = undefined))),
    clear: () => request((asked) => (rows.clear(), (asked.result = undefined))),
    openCursor: () => request((asked) => (asked.result = null)),
  }
  const db = {
    createObjectStore() {},
    transaction() {
      const tx = { oncomplete: null, onabort: null, error: null }
      setTimeout(() => tx.oncomplete?.(), 0)
      return { objectStore: () => ({ ...store, transaction: tx }) }
    },
  }
  return {
    open() {
      const asked = { onupgradeneeded: null, onsuccess: null, onerror: null, result: db }
      queueMicrotask(() => {
        asked.onupgradeneeded?.()
        asked.onsuccess?.()
      })
      return asked
    },
  }
}

beforeAll(() => vi.stubGlobal("indexedDB", memoryIndexedDB()))
beforeEach(() => dropRecordings())
afterAll(() => vi.unstubAllGlobals())

it("keeps a recording with the time it was made and gives it back", async () => {
  const at = await keepRecording("one", { samples: new Int16Array(4), at: 100 })
  expect(at).toBe(100)
  expect((await keptRecording("one"))?.at).toBe(100)
})

it("stamps the time of a recording that has none", async () => {
  const at = await keepRecording("one", { samples: new Int16Array(4) })
  expect(at).toBeTypeOf("number")
  expect((await keptRecording("one"))?.at).toBe(at)
})

it("does not delete a newer recording of the same conversation", async () => {
  await keepRecording("one", { samples: new Int16Array(4), at: 100, text: "old" })
  await keepRecording("one", { samples: new Int16Array(4), at: 200, text: "new" })
  await dropRecording("one", 100)
  expect((await keptRecording("one"))?.text).toBe("new")
  await dropRecording("one", 200)
  expect(await keptRecording("one")).toBeNull()
})

it("deletes nothing without the time of the recording", async () => {
  await keepRecording("one", { samples: new Int16Array(4), at: 100 })
  await dropRecording("one")
  expect(await keptRecording("one")).not.toBeNull()
})
