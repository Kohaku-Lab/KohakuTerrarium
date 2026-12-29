import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import { pearlTab, readPearlTab } from "@/state/tabs/pearlTab"
import { gemsAPI } from "@/state/gems/api"
import { goStudio, useStudioRoute } from "@/state/tabs/useStudioRoute"
import { useGemsStore } from "@/state/gems/gems"
import { activeSection } from "@/state/settings/settingsNav"
import { useAppMode } from "@/state/tabs/useAppMode"
import { useTabsStore } from "@/state/tabs/tabs"

const opened = vi.hoisted(() => vi.fn())
vi.mock("@/platform/links/openLinks", () => ({ openExternal: opened }))

import { useLocaleStore } from "@/platform/i18n/locale"
import { addressOf } from "./placeAddress.js"
import { installPlaceLinks, openPlace, placeOf, takePlace } from "./places.js"

const BASE = "http://127.0.0.1:8001/?tabs=a"

beforeEach(() => {
  setActivePinia(createPinia())
  vi.spyOn(gemsAPI, "list").mockResolvedValue([])
})
afterEach(() => {
  document.body.innerHTML = ""
  window.history.replaceState(null, "", "/")
})

describe("placeOf", () => {
  it("reads a place of this page, written with or without its address", () => {
    expect(placeOf("/?open=settings/setup/approvals", BASE)).toEqual([
      "settings",
      "setup",
      "approvals",
    ])
    expect(placeOf("http://127.0.0.1:8001/?open=history", BASE)).toEqual(["history"])
  })

  it.each([
    "https://example.com/?open=settings",
    "/api/files?open=settings",
    "/?open=",
    "/?open=settings//x",
    "/?open=settings/%22%5D",
    "/",
    "docs/cost.md",
    "http://[",
  ])("%s is none", (href) => expect(placeOf(href, BASE)).toBeNull())
})

describe("an address of KT, kept from today or from an older version", () => {
  const session = (id) => ({ kind: "attach", id: `attach:${id}`, target: id })
  const saved = { kind: "session-viewer", id: "session:old work", name: "old work" }
  it.each([
    ["/?open=session/graph_a1", session("graph_a1")],
    ["/?open=session/%E8%B2%93%201", session("貓 1")],
    ["/?open=history/old%20work", saved],
    ["/?tabs=attach%3Agraph_a1&active=0", session("graph_a1")],
    ["/?tabs=dashboard,attach%3Aa,attach%3Ab,settings&active=2", session("b")],
    ["/?tabs=session%3Aold%20work", saved],
    ["/instances/a1", session("a1")],
    ["/mobile/a1", session("a1")],
    ["/editor/a1", session("a1")],
    ["/detached/a1--chat", session("a1")],
    ["/sessions/old%20work", saved],
    ["/mobile/sessions/old%20work", saved],
    ["/sessions", { id: "saved-sessions" }],
    ["/registry", { id: "catalog" }],
    ["/settings", { id: "settings" }],
    ["/new", { id: "dashboard" }],
    ["/mobile", { id: "dashboard" }],
  ])("%s opens what it named, once", async (address, tab) => {
    window.history.replaceState(null, "", address)
    openPlace(takePlace())
    await vi.waitFor(() => expect(useTabsStore().activeTab).toMatchObject(tab))
    expect(window.location.pathname + window.location.search).toBe("/")
    expect(takePlace()).toBeNull()
  })

  it.each(["/?open=session/..", "/?open=session/a%252Fb", "/?open=session/a/b_c", "/?tabs="])(
    "%s names none",
    (address) => {
      window.history.replaceState(null, "", address)
      expect(takePlace()).toBeNull()
    },
  )
})

describe("openPlace", () => {
  it("opens a section of the settings and shows its card", async () => {
    document.body.innerHTML = `<div data-place="approvals"></div>`
    const card = document.querySelector("[data-place]")
    card.scrollIntoView = vi.fn()

    expect(openPlace(["settings", "runtime", "approvals"])).toBe(true)

    expect(useTabsStore().activeId).toBe("settings")
    expect(activeSection.value).toBe("runtime")
    await vi.waitFor(() => expect(card.scrollIntoView).toHaveBeenCalled())
    expect(card.classList.contains("kt-place-shown")).toBe(true)

    // It keeps its place while the cards above it are filled, until the user scrolls.
    const before = card.scrollIntoView.mock.calls.length
    await vi.waitFor(() => expect(card.scrollIntoView.mock.calls.length).toBeGreaterThan(before))
    window.dispatchEvent(new Event("wheel"))
    const last = card.scrollIntoView.mock.calls.length
    await new Promise((done) => setTimeout(done, 400))
    expect(card.scrollIntoView.mock.calls.length).toBe(last)
  })

  it("asks an open library for another view", () => {
    const tabs = useTabsStore()
    openPlace(["library", "installed"])
    expect(tabs.byId.catalog.view).toBe("installed")
    openPlace(["library", "browse"])
    expect(tabs.byId.catalog).toMatchObject({ view: "browse", viewRequest: 1 })
  })

  it.each(["pearls", "library/pearls"])("opens the page of the pearls at %s", (place) => {
    openPlace(place.split("/"))
    expect(useTabsStore().tabs.map((tab) => tab.id)).toEqual(["pearls"])
  })

  it("goes to the session that is open, else to the one opened last", () => {
    const tabs = useTabsStore()
    openPlace(["session"])
    expect(tabs.activeId).toBeFalsy()
    for (const id of ["one", "two"]) tabs.openTab({ kind: "attach", id, target: id })
    tabs.activateTab("one")
    openPlace(["session"])
    expect(tabs.activeId).toBe("one")
    openPlace(["pearls"])
    openPlace(["session"])
    expect(tabs.activeId).toBe("two")
  })

  it("opens the page of a Gem for its session", async () => {
    vi.spyOn(gemsAPI, "list").mockResolvedValue([{ id: "g1", name: "Ruby", session_id: "s1" }])
    openPlace(["session", "s1"])
    await vi.waitFor(() => expect(useTabsStore().activeId).toBe("gem:g1"))
  })

  it("opens the first Gem, or the setup of one, also before the page knows them", async () => {
    const list = vi.spyOn(gemsAPI, "list").mockResolvedValue([])
    const tabs = useTabsStore()
    openPlace(["gems"])
    await vi.waitFor(() => expect(tabs.activeId).toBe("gem"))
    useGemsStore().$reset()
    list.mockResolvedValue([{ id: "g1", name: "Ruby" }])
    openPlace(["gems"])
    await vi.waitFor(() => expect(tabs.activeId).toBe("gem:g1"))
  })

  it("leaves and enters Studio", () => {
    const { appMode } = useAppMode()
    openPlace(["studio"])
    expect(appMode.value).toBe("studio")
    goStudio({ view: "creature", name: "tea" })
    openPlace(["studio"])
    expect(useStudioRoute().route.value.view).toBe("creature")
    openPlace(["studio", "start"])
    expect(useStudioRoute().route.value.view).toBe("overview")
    openPlace(["history"])
    expect(appMode.value).toBe("terrarium")
  })

  it("opens a page of the guide in the language of the app", () => {
    useLocaleStore().locale = "zh-TW"
    openPlace(["guide", "cost"])
    openPlace(["guide", "concepts", "studio"])
    expect(opened.mock.calls.map(([url]) => url.split("/docs/")[1])).toEqual([
      "zh-TW/guides/cost.md",
      "zh-TW/concepts/studio.md",
    ])
    expect(useTabsStore().tabs).toEqual([])
  })

  it("does nothing for a place it does not know", () => {
    expect(openPlace(["elsewhere"])).toBe(false)
    expect(openPlace(["constructor"])).toBe(false)
    expect(useTabsStore().tabs).toEqual([])
  })
})

it.each([
  ["s 1/a%b", "琥珀/1", "p&1"],
  ["Report.v2", "Kohaku", "w_1"],
])("a pearl is in the address of its page and opened from there: %s", (...names) => {
  const [session, creature, pearl] = names
  const { id } = pearlTab({ session, creature, pearl })
  window.history.replaceState(null, "", "/?a=1#x")
  window.history.replaceState(null, "", addressOf(id))
  expect(addressOf("pearls")).toBe("/?a=1#x")

  openPlace(takePlace())
  const { activeId } = useTabsStore()
  expect(readPearlTab(activeId)).toMatchObject({ session, creature, pearl })
  expect(placeOf("/?open=pearl/s/c")).toBeNull()
  expect(placeOf("/?open=pearl/%25/c/p")).toBeNull()
})

it("takes the place out of the page's address and keeps the rest", () => {
  window.history.replaceState(null, "", "/?a=1&open=settings/models#x")
  expect(takePlace()).toEqual(["settings", "models"])
  expect(window.location.search + window.location.hash).toBe("?a=1#x")
  expect(takePlace()).toBeNull()
})

it("a click on a link goes there, a click for a new window does not", () => {
  document.body.innerHTML = `<a href="/?open=history"><b>x</b></a><a id="out" href="#">y</a>`
  const stop = installPlaceLinks()
  const click = (options = {}) => {
    const event = new MouseEvent("click", { bubbles: true, cancelable: true, ...options })
    document.querySelector("b").dispatchEvent(event)
    return event.defaultPrevented
  }
  const ends = (event) => event.preventDefault()
  expect(click()).toBe(true)
  expect(useTabsStore().activeId).toBe("saved-sessions")
  useTabsStore().closeTab("saved-sessions")
  window.addEventListener("click", ends)
  click({ ctrlKey: true })
  expect(useTabsStore().tabs).toEqual([])
  window.removeEventListener("click", ends)
  stop()
})
