import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import {
  provideVoiceRecognizer,
  registerPackageContributions,
  unregisterAllContributions,
} from "@/ext/host/registry"
import { extState, runtime } from "@/ext/kinds/state"
import { listVoiceRecognizers, loadVoiceRecognizer } from "@/ext/kinds/recognizers"

function declare(name, contributes, extra = {}) {
  const rec = { package: name, enabled: true, status: "idle", contributes, ...extra }
  extState.packages = [...extState.packages, rec]
  return rec
}

async function loaded(selector, ensure = async () => {}) {
  const before = runtime.ensureLoaded
  runtime.ensureLoaded = ensure
  try {
    return await loadVoiceRecognizer(selector)
  } finally {
    runtime.ensureLoaded = before
  }
}

describe("voice recognizers", () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    unregisterAllContributions()
    extState.packages = []
  })

  it("lists declared recognizers of usable packages in order", async () => {
    const alpha = declare("alpha", [
      { kind: "voice-recognizer", id: "ear", label: "Ear", description: "Hears", order: 20 },
      { kind: "voice-recognizer", id: "shh", label: "Shh", order: 10 },
      { kind: "tab", id: "t", label: "T", owner: "package:alpha" },
    ])
    declare("off", [{ kind: "voice-recognizer", id: "x", label: "X" }], {
      enabled: false,
      status: "disabled",
    })
    declare("bad", [{ kind: "voice-recognizer", id: "y", label: "Y" }], {
      status: "error",
      error: "boom",
    })
    registerPackageContributions(alpha)
    expect(listVoiceRecognizers()).toEqual([
      { selector: "ext:alpha/shh", label: "Shh", description: "" },
      { selector: "ext:alpha/ear", label: "Ear", description: "Hears" },
    ])
    expect(await loadVoiceRecognizer("ext:off/x")).toBeNull()
    expect(await loadVoiceRecognizer("ext:bad/y")).toBeNull()
  })

  it("can retry a transient entry failure without refreshing the manifest", async () => {
    const pkg = declare("qa", [{ kind: "voice-recognizer", id: "ear" }])
    registerPackageContributions(pkg)
    const key = "ext:qa/ear"
    expect(
      await loaded(key, async () => {
        pkg.status = "error"
        throw new Error("offline")
      }),
    ).toBeNull()
    const engine = await loaded(key, async () => {
      pkg.status = "loaded"
      provideVoiceRecognizer("qa", "ear", async () => "back", new AbortController().signal)
    })
    expect(await engine()).toBe("back")
  })

  it("registers only manifest-declared recognizers and keeps the first function", async () => {
    const alpha = declare("alpha", [
      { kind: "voice-recognizer", id: "ear", label: "Ear" },
      { kind: "tab", id: "t", label: "T", owner: "package:alpha" },
    ])
    registerPackageContributions(alpha)
    const life = new AbortController()
    const first = async () => "first"
    expect(() => provideVoiceRecognizer("alpha", "ear", null, life.signal)).toThrow(
      /needs a function/,
    )
    expect(() => provideVoiceRecognizer("alpha", "t", first, life.signal)).toThrow(
      /declared as a tab/,
    )
    expect(() => provideVoiceRecognizer("alpha", "dyn", first, life.signal)).toThrow(/not declared/)
    expect(provideVoiceRecognizer("alpha", "ear", first, life.signal)).toBe(true)
    expect(provideVoiceRecognizer("alpha", "ear", async () => "second", life.signal)).toBe(false)
    const engine = await loaded("ext:alpha/ear")
    expect(await engine({ samples: new Int16Array([1, 2]), language: "zh-CN" })).toBe("first")

    unregisterAllContributions()
    expect(await loadVoiceRecognizer("ext:alpha/ear")).toBeNull()
  })

  it("aborts the engine for a caller cancel or unload and rejects pending work", async () => {
    const alpha = declare("alpha", [{ kind: "voice-recognizer", id: "ear", label: "Ear" }])
    registerPackageContributions(alpha)
    const life = new AbortController()
    const calls = []
    provideVoiceRecognizer(
      "alpha",
      "ear",
      ({ signal }) => {
        calls.push(signal)
        return new Promise(() => {})
      },
      life.signal,
    )
    const engine = await loaded("ext:alpha/ear")

    const cancel = new AbortController()
    const first = engine({
      samples: new Int16Array([1]),
      language: "",
      signal: cancel.signal,
    })
    cancel.abort()
    await expect(first).rejects.toMatchObject({ name: "AbortError" })
    expect(calls[0].aborted).toBe(true)
    expect(calls[0].reason).toBe(cancel.signal.reason)

    const second = engine({ samples: new Int16Array([1]), language: "" })
    life.abort()
    await expect(second).rejects.toMatchObject({ name: "AbortError" })
    expect(calls[1].aborted).toBe(true)
    await expect(engine({ samples: new Int16Array([1]), language: "" })).rejects.toMatchObject({
      name: "AbortError",
    })
    expect(calls).toHaveLength(2)
  })

  it("loads a recognizer's package on demand and returns null when it cannot", async () => {
    const alpha = declare("alpha", [{ kind: "voice-recognizer", id: "ear", label: "Ear" }])
    registerPackageContributions(alpha)
    const calls = []
    const life = new AbortController()
    const engine = async () => "ok"
    expect(
      await loaded("ext:alpha/ear", async (pkg) => {
        calls.push(pkg)
        provideVoiceRecognizer("alpha", "ear", engine, life.signal)
      }),
    ).toBeTypeOf("function")
    expect(calls).toEqual(["alpha"])
    expect(await loaded("ext:missing/x")).toBeNull()
    expect(calls).toEqual(["alpha"])
    unregisterAllContributions()
    registerPackageContributions(alpha)
    expect(
      await loaded("ext:alpha/ear", async () => {
        throw new Error("boom")
      }),
    ).toBeNull()
  })
})
