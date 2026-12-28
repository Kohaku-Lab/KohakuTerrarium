import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { _resetSoftKeyboardForTests } from "@/platform/device/useSoftKeyboard"
import { watchKeys } from "@/platform/keyboard/send/realKeyboard"
import { _resetSendKeyForTests, isSendKey, useSendKey } from "@/platform/keyboard/send/useSendKey"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

const LINUX_PHONE = "Mozilla/5.0 (Linux; Android 15) Chrome/124 Mobile"
const IPAD = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/18.0 Safari/605.1.15"
const WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Edg/159"

let view

function device({ agent, coarse, fingers }) {
  vi.stubGlobal("matchMedia", () => ({ matches: coarse, addEventListener: vi.fn() }))
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(agent)
  Object.defineProperty(navigator, "maxTouchPoints", { value: fingers, configurable: true })
}

/** A key that is down for `held` ms. */
function type(code, held) {
  for (const [name, at] of [
    ["keydown", 100],
    ["keyup", 100 + held],
  ]) {
    const event = new KeyboardEvent(name, { key: "a", code, bubbles: true })
    Object.defineProperty(event, "timeStamp", { value: at })
    document.activeElement.dispatchEvent(event)
  }
}

const enter = (init) => new KeyboardEvent("keydown", { key: "Enter", code: "Enter", ...init })

beforeEach(() => {
  view = Object.assign(new EventTarget(), { height: 800, scale: 1, offsetTop: 0 })
  vi.stubGlobal("visualViewport", view)
  vi.stubGlobal("scrollTo", vi.fn())
  window.innerHeight = 800
  document.body.innerHTML = "<textarea></textarea>"
  watchKeys()
})
afterEach(() => {
  localStorage.clear()
  _resetUIPrefsForTests()
  _resetSendKeyForTests()
  _resetSoftKeyboardForTests()
  delete navigator.maxTouchPoints
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const PHONE = { agent: LINUX_PHONE, coarse: true, fingers: 5 }
const TABLET = { agent: IPAD, coarse: true, fingers: 5 }
const LAPTOP = { agent: WINDOWS, coarse: true, fingers: 10 }
const DESK = { agent: WINDOWS, coarse: false, fingers: 0 }

// The codes and the times of Android are those of Chrome 124 and of its WebView.
it.each([
  ["Android, a key of the screen", PHONE, { code: "", held: 0, covers: 300 }, false],
  [
    "Android, its Enter has a code",
    PHONE,
    { code: "", enter: "Enter", held: 0, covers: 300 },
    false,
  ],
  ["Android, only Enter so far", PHONE, { enter: "Enter", covers: 300 }, false],
  ["Android, its Enter held long", PHONE, { code: "Enter", held: 90, covers: 300 }, false],
  ["Android, Bluetooth, the screen's still open", PHONE, { held: 67, covers: 300 }, true],
  ["iPad, a key of the screen", TABLET, { held: 0, covers: 380 }, false],
  ["iPad, a keyboard that floats", TABLET, { held: 0, covers: 0 }, false],
  ["iPad with a real one, its bar at the bottom", TABLET, { held: 80, covers: 69 }, true],
  ["a laptop with a touch screen", LAPTOP, { held: 80, covers: 0 }, true],
  ["the same with the keyboard of Windows", LAPTOP, { held: 80, covers: 320 }, false],
  ["a desktop, before any other key", DESK, { covers: 0 }, true],
  ["a desktop, by a program that gives no code", DESK, { code: "", covers: 0 }, true],
])("lets Enter alone send from a real keyboard: %s", (_name, on, keys, sends) => {
  device(on)
  isSendKey(enter())
  document.querySelector("textarea").focus()
  view.height = 800 - keys.covers
  view.dispatchEvent(new Event("resize"))
  if (keys.held !== undefined) type(keys.code ?? "KeyA", keys.held)
  expect(isSendKey(enter({ code: keys.enter ?? keys.code ?? "Enter" }))).toBe(sends)
})

it.each([
  ["auto", {}, true],
  ["send", {}, true],
  ["line", {}, false],
  ["auto", { ctrlKey: true }, true],
  ["line", { ctrlKey: true }, true],
  ["line", { metaKey: true }, true],
  ["send", { shiftKey: true }, false],
  ["send", { shiftKey: true, ctrlKey: true }, false],
  ["send", { altKey: true, ctrlKey: true }, false],
  ["send", { isComposing: true }, false],
  ["line", { ctrlKey: true, isComposing: true }, false],
  ["line", { ctrlKey: true, keyCode: 229 }, false],
  ["send", { key: "a", ctrlKey: true }, false],
])("on a desktop, with Enter set to %s, %j sends: %s", (choice, init, sends) => {
  device(DESK)
  useSendKey().setChoice(choice)
  expect(isSendKey(enter(init))).toBe(sends)
})

it("does on a phone what was chosen for it, and tells its keyboard", () => {
  device(PHONE)
  const { setChoice, screenKey } = useSendKey()
  const ofScreen = enter({ code: "" })
  expect([isSendKey(ofScreen), screenKey.value]).toEqual([false, undefined])
  setChoice("send")
  _resetSendKeyForTests()
  expect([isSendKey(ofScreen), screenKey.value]).toEqual([true, "send"])
  useSendKey().setChoice("auto")
  expect(localStorage.length).toBe(0)
})
