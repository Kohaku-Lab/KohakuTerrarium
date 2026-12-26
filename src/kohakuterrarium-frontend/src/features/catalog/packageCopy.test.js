// @vitest-environment node
import { expect, it } from "vitest"

import { copyTexts } from "./packageCopy"
import "@/platform/i18n/studioTexts"

import { messages } from "@/platform/i18n/locales"

it.each([
  ["no accounts", { shared: false, copy_shared: false }, "my own", "yours"],
  ["an account with a project", { shared: true, copy_shared: false }, "my own", "yours"],
  [
    "the first administrator, whose project is everybody's",
    { shared: true, copy_shared: true },
    "to change",
    "other accounts",
  ],
])("%s: a copy is called what it is", (_who, pkg, button, done) => {
  const keys = copyTexts(pkg)
  expect(messages.en[keys.button]).toContain(button)
  expect(messages.en[keys.done]).toContain(done)
})
