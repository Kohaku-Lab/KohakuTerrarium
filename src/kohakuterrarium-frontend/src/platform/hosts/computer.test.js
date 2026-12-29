import { afterEach, describe, expect, it, vi } from "vitest"

import { findComputer, readComputer } from "@/platform/hosts/computer"

const FAR = "http://10.0.0.2:8031"

afterEach(() => vi.unstubAllGlobals())

describe("readComputer", () => {
  it.each([
    [`${FAR}/#pair=ABCD2345`, "", { urls: [FAR], code: "ABCD2345" }],
    ["10.0.0.2:8031", " abcd-2345 ", { urls: [FAR, "https://10.0.0.2:8031"], code: "abcd-2345" }],
    ["10.0.0.2:8031", "", { urls: [FAR, "https://10.0.0.2:8031"], code: "" }],
    ["ktconnect://a:1/?token=t", "", { link: "ktconnect://a:1/?token=t" }],
    ["https://a.org/#connect=ktconnect%3A%2F%2Fa%3A1", "", { link: "ktconnect://a:1" }],
    ["hello there", "", null],
  ])("takes from %s with the code %j what leads to a computer", (text, code, found) => {
    expect(readComputer(text, code)).toEqual(found)
  })
})

describe("findComputer", () => {
  /** `answers`: address to body; a page may not read an answer without a body. */
  function network(answers) {
    vi.stubGlobal("fetch", async (address, { mode }) => {
      const url = address.replace("/healthz", "")
      if (!(url in answers)) throw new TypeError("Failed to fetch")
      if (answers[url] === null && mode === "cors") throw new TypeError("Failed to fetch")
      return { json: async () => answers[url] }
    })
  }

  it.each([
    [{ "http://b": { status: "ok" } }, { url: "http://b", what: "kt" }],
    [{ "http://b": { detail: { error: "pairing_required" } } }, { url: "http://b", what: "pairs" }],
    [
      { "http://a": { hello: 1 }, "http://b": { status: "ok" } },
      { url: "http://b", what: "kt" },
    ],
    [{ "http://a": null }, { url: "http://a", what: "other" }],
    [{}, null],
  ])("prefers a KT to anything else that answers: %j", async (answers, found) => {
    network(answers)
    expect(await findComputer(["http://a", "http://b"])).toEqual(found)
  })
})
