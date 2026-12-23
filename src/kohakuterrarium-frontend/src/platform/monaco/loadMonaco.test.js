import { beforeEach, describe, expect, it, vi } from "vitest"

const service = () => ({ setModeConfiguration: vi.fn() })
const languages = {
  json: { jsonDefaults: service() },
  typescript: { typescriptDefaults: service(), javascriptDefaults: service() },
}
const Worker = vi.hoisted(() => vi.fn(function () {}))
vi.mock("monaco-editor", () => ({ editor: {}, languages }))
vi.mock("monaco-editor/esm/vs/editor/editor.worker?worker", () => ({ default: Worker }))

describe("loadMonaco", () => {
  beforeEach(() => vi.resetModules())

  it("gives the editor its worker before it loads and leaves only the colours of a language", async () => {
    const { loadMonaco } = await import("./loadMonaco.js")
    const [first, second] = await Promise.all([loadMonaco(), loadMonaco()])
    expect(second).toBe(first)
    expect(globalThis.MonacoEnvironment.getWorker("workerMain.js", "json")).toBeInstanceOf(Worker)
    for (const one of [languages.json.jsonDefaults, languages.typescript.javascriptDefaults]) {
      expect(one.setModeConfiguration).toHaveBeenCalledTimes(1)
      expect(one.setModeConfiguration).toHaveBeenCalledWith({ tokens: true })
    }
  })
})
