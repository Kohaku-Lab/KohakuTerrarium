import { readFileSync } from "node:fs"

import { expect, it } from "vitest"

const QUESTION = readFileSync("../kohakuterrarium/serving/desktop/own_call.js", "utf8")
const HOME = "http://127.0.0.1:8001"

/** What the window of `kt app` is told when it asks the page at `address`, which waits for `calls`. */
function asked(
  address,
  { calls = { quit_app: { 41: () => {} } }, name = "quit_app", id = "41" } = {},
) {
  let script = QUESTION
  for (const [place, value] of Object.entries({ HOME, NAME: name, ID: id, NONCE: "yes" }))
    script = script.replaceAll(`__${place}__`, JSON.stringify(value))
  const { origin, pathname } = new URL(address)
  const page = { pywebview: calls && { _returnValuesCallbacks: calls } }
  return new Function("location", "window", `return ${script.slice(script.indexOf("(function"))}`)(
    { origin, pathname },
    page,
  )
}

it("knows a call of the page of KT", () => {
  expect(asked(`${HOME}/`)).toBe("yes")
  expect(asked(`${HOME}/apidocs?x=/api/`)).toBe("yes")
})

// Fault: another page, a file of a session or a frame inside the page uses the window of the app.
it.each([
  ["a strange page", "https://example.test/", {}],
  ["another port", "http://127.0.0.1:8002/", {}],
  ["a file of a session", `${HOME}/api/sessions/s/artifacts/page.html`, {}],
  ["an answer of a socket path", `${HOME}/ws/logs`, {}],
  ["a frame, whose call the page does not know", `${HOME}/`, { id: "42" }],
  ["a number every object has", `${HOME}/`, { id: "toString" }],
  ["a name every object has", `${HOME}/`, { name: "constructor", id: "name" }],
  ["a page that pywebview has not reached yet", `${HOME}/`, { calls: null }],
])("leaves out a call of %s", (_who, address, call) => {
  expect(asked(address, call)).toBe("")
})
