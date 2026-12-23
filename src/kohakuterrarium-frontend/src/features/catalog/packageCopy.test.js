import { expect, it } from "vitest"

import { copyTexts } from "./packageCopy"
import "@/platform/i18n/studioTexts"

import { messages } from "@/platform/i18n/locales"

it.each([
  ["no accounts", { shared: false, writable: true }, "my own", "yours"],
  ["a limited account", { shared: true, writable: false }, "my own", "yours"],
  [
    "an account that shares the project",
    { shared: true, writable: true },
    "to change",
    "other accounts",
  ],
])("%s: a copy is called what it is", (_who, pkg, button, done) => {
  const keys = copyTexts(pkg)
  expect(messages.en[keys.button]).toContain(button)
  expect(messages.en[keys.done]).toContain(done)
})
