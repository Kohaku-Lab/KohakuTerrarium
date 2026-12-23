import { afterEach, describe, expect, it, vi } from "vitest"

import { isMixedContent, parseHostInput, shownAddress } from "@/platform/hosts/address"

const pageAt = (href) => vi.stubGlobal("location", new URL(href))
afterEach(() => vi.unstubAllGlobals())

describe("parseHostInput", () => {
  it.each([
    ["192.168.1.20:8001", ["http://192.168.1.20:8001", "https://192.168.1.20:8001"]],
    ["  localhost:8001 ", ["http://localhost:8001", "https://localhost:8001"]],
    ["kt.example.org", ["https://kt.example.org", "http://kt.example.org"]],
    ["http://kt.example.org/", ["http://kt.example.org"]],
    ["https://a.org/kt/api/", ["https://a.org/kt", "https://a.org"]],
  ])("tries for %s the likely scheme first", (text, urls) => {
    pageAt("http://localhost:5173/")
    expect(parseHostInput(text)).toEqual({ urls, token: "" })
  })

  it("tries only https from a page that came over https, except on this machine", () => {
    pageAt("https://kt.example.org/")
    expect(parseHostInput("10.0.0.2:8001").urls).toEqual(["https://10.0.0.2:8001"])
    expect(parseHostInput("127.0.0.1:8001").urls[0]).toBe("http://127.0.0.1:8001")
  })

  it("takes address and token from a link", () => {
    expect(parseHostInput("ktconnect://10.0.0.2:8001/?token=a%2Fb")).toEqual({
      urls: ["http://10.0.0.2:8001"],
      token: "a/b",
    })
    expect(parseHostInput("ktconnect://10.0.0.2:8001?scheme=http&code=ABCD")).toEqual({
      urls: ["http://10.0.0.2:8001"],
      token: "",
      code: "ABCD",
    })
    expect(parseHostInput("ktconnect://kt.org/?token=x&scheme=HTTPS").urls).toEqual([
      "https://kt.org",
    ])
  })

  it.each([
    "",
    "two words",
    "javascript:alert(1)",
    "ftp://a.org",
    "ktconnect://a.org/?token=x&scheme=javascript",
    "ktconnect:///?token=x",
    "http://",
  ])("refuses %j", (text) => expect(parseHostInput(text)).toBeNull())
})

it("names the addresses the browser blocks", () => {
  pageAt("https://kt.example.org/")
  expect(isMixedContent("http://10.0.0.2:8001")).toBe(true)
  expect(isMixedContent("http://127.0.0.1:8001")).toBe(false)
  expect(isMixedContent("https://10.0.0.2")).toBe(false)
  pageAt("http://kt.example.org/")
  expect(isMixedContent("http://10.0.0.2:8001")).toBe(false)
  expect(shownAddress("https://a.org:1/x")).toBe("a.org:1/x")
})
