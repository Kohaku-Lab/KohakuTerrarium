import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const service = () => ({ setModeConfiguration: vi.fn() })
const languages = {
  json: { jsonDefaults: service() },
  typescript: { typescriptDefaults: service(), javascriptDefaults: service() },
}
const Worker = vi.hoisted(() => vi.fn(function () {}))
vi.mock("monaco-editor", () => ({ editor: {}, languages }))
vi.mock("monaco-editor/esm/vs/editor/editor.worker?worker", () => ({ default: Worker }))

import { LANGUAGES } from "@/platform/i18n/languages"
import { useLocaleStore } from "@/platform/i18n/locale"
import { importMonaco } from "./importMonaco.js"

beforeEach(() => setActivePinia(createPinia()))
afterEach(() => delete globalThis._VSCODE_NLS_MESSAGES)

describe("importMonaco", () => {
  it("gives the editor its worker and leaves only the colours of a language", async () => {
    await importMonaco()
    expect(globalThis.MonacoEnvironment.getWorker("workerMain.js", "json")).toBeInstanceOf(Worker)
    for (const one of [languages.json.jsonDefaults, languages.typescript.javascriptDefaults]) {
      expect(one.setModeConfiguration).toHaveBeenCalledTimes(1)
      expect(one.setModeConfiguration).toHaveBeenCalledWith({ tokens: true })
    }
  })

  it("keeps quiet about work a closing editor calls off, and about nothing else", async () => {
    await importMonaco()
    const quiet = (reason) => {
      const event = Object.assign(new Event("unhandledrejection", { cancelable: true }), { reason })
      return !window.dispatchEvent(event)
    }
    const calledOff = Object.assign(new Error("Canceled"), { name: "Canceled" })
    expect(quiet(calledOff)).toBe(true)
    expect(quiet(new Error("Canceled"))).toBe(false)
    expect(quiet(undefined)).toBe(false)
  })

  it("speaks each language of the page, English without a file", async () => {
    const heard = {}
    for (const code of LANGUAGES) {
      // The editor reads its words while it loads: `words` is what it finds then.
      vi.resetModules()
      vi.doMock("monaco-editor", () => ({
        languages,
        words: globalThis._VSCODE_NLS_MESSAGES?.slice(0, 2),
      }))
      useLocaleStore().locale = code
      heard[code] = (await importMonaco()).words?.join(" ")
      delete globalThis._VSCODE_NLS_MESSAGES
    }
    expect(heard.en).toBeUndefined()
    expect(heard.de).toContain("Eingabe")
    expect(heard["zh-TW"]).toContain("輸入")
    expect(new Set(Object.values(heard)).size).toBe(LANGUAGES.length)
  })
})
