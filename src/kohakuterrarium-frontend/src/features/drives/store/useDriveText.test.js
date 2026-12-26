import { createPinia, setActivePinia } from "pinia"
import { beforeAll, beforeEach, describe, expect, it } from "vitest"

import { useLocaleStore } from "@/platform/i18n/locale"

import { useDriveText } from "./useDriveText"
import { loadLocale } from "@/platform/i18n/locales"

beforeAll(() => loadLocale("de"))

beforeEach(() => setActivePinia(createPinia()))

describe("useDriveText", () => {
  it("names states in the language of the app, also after it changes", () => {
    const words = useDriveText()
    useLocaleStore().locale = "de"
    const german = words.status("blocked")
    useLocaleStore().locale = "en"
    expect(words.status("blocked")).toBe("Blocked")
    expect(german).not.toBe("Blocked")
  })

  it("shows a value it has no word for as it is, and a dash for none", () => {
    const words = useDriveText()
    expect(words.status("nonsense")).toBe("nonsense")
    expect(words.word("reason", undefined)).toBe("—")
    expect(words.status(null)).toBe("—")
  })

  // Catches a drive that rests for its team and reads as if it were at work, or stopped.
  it("names what a drive waits for, all commands as one, and counts what is over three", () => {
    useLocaleStore().apply()
    const words = useDriveText()
    const line = (...waits) =>
      words.standing({
        status: "active",
        waits_for: waits.map(([kind, name = ""]) => ({ kind, name })),
      })
    const [scout, writer] = [
      ["creature", "scout"],
      ["creature", "writer"],
    ]
    expect(line(scout, writer)).toBe("Waits for scout and writer")
    expect(line(["command"], ["command"], writer)).toBe("Waits for 2 commands and writer")
    expect(line(scout, writer, ["subagent", "a"], ["machine"])).toMatch(/scout, writer.* 2 /)
    expect(line()).toBe(words.status("active"))
    const stopped = {
      status: "active",
      stopped: { reason: "turns" },
      waits_for: [{ kind: "command" }],
    }
    expect(words.standing(stopped)).toBe(words.status("stopped"))
  })
})
