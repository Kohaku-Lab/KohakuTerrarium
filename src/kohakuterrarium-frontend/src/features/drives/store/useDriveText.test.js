import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import { useLocaleStore } from "@/platform/i18n/locale"

import { useDriveText } from "./useDriveText"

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
})
