import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, ref } from "vue"

import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { provideMediaResolver } from "@/features/markdown/media/mediaResolver"

import PearlCard from "./PearlCard.vue"
import { providePearlHost } from "./pearlHost.js"
import { changeText, pearlFileName } from "./pearlText.js"

const versions = [
  { version_id: "v1", ids: ["e_1", "v1"], number: 1, title: "Plan", change: { kind: "made" } },
  {
    version_id: "v2",
    ids: ["v2"],
    number: 2,
    title: "Plan B",
    change: { kind: "edited", edits: 3 },
  },
  {
    version_id: "v3",
    ids: ["v3"],
    number: 3,
    title: "Plan B",
    made_by: "user",
    change: { kind: "edited" },
  },
  {
    version_id: "v4",
    ids: ["v4"],
    number: 4,
    title: "Plan B",
    made_by: "creature",
    by: "boss",
    change: { kind: "edited" },
  },
]
const artifact = { ...versions[1], artifact: "pearls/w1/v2.png" }
const pearl = { pearl_id: "w1", versions, latest: versions[1] }

function card(props, host = {}, media = null) {
  const open = vi.fn()
  const Host = defineComponent({
    setup() {
      if (media) provideMediaResolver(media)
      if (host)
        providePearlHost({
          creatureOf: (tab) => (tab === "root" ? "lead" : tab),
          store: {
            find: (creature, id) => (creature === "lead" && id === "w1" ? pearl : null),
            isDeleted: (creature, id) => creature === "lead" && id === "gone",
          },
          open,
          ...host,
        })
      return () => h(PearlCard, { tab: "root", pearlId: "w1", ...props })
    },
  })
  return { wrapper: mount(Host), open }
}

beforeEach(() => setActivePinia(createPinia()))

describe("PearlCard", () => {
  it("says what changed and which version it is, and opens that version", async () => {
    const { wrapper, open } = card({ versionId: "e_1" })
    expect(wrapper.text()).toContain("Plan")
    expect(wrapper.text()).toContain("First version")
    expect(wrapper.find(".chat-card-old").exists()).toBe(true)
    await wrapper.find("[data-test='pearl-card']").trigger("click")
    expect(open).toHaveBeenCalledWith("lead", "w1", "v1")
  })

  it("stands for the latest version without an id, and speaks before the list arrives", () => {
    const latest = card({}).wrapper
    expect(latest.text()).toContain("3 changes · Version 2")
    expect(latest.find(".chat-card-old").exists()).toBe(false)
    expect(card({ versionId: "v3" }).wrapper.text()).toContain("Changed · you · Version 3")
    expect(card({ versionId: "v4" }).wrapper.text()).toContain("Changed · boss · Version 4")
    const early = card({ pearlId: "w7", versionId: "v9", title: "New", change: { kind: "data" } })
    expect(early.wrapper.text()).toContain("New data")
    expect(early.wrapper.text()).not.toContain("Version")
  })

  it("says that its pearl was deleted, and opens nothing", async () => {
    const gone = { pearlId: "gone", versionId: "v7", title: "Map", kind: "image" }
    const { wrapper, open } = card(gone)
    expect(wrapper.text()).toBe("MapDeleted")
    expect(wrapper.find(".chat-card-picture").exists()).toBe(false)
    await wrapper.find("[data-test='pearl-card']").trigger("click")
    expect(open).not.toHaveBeenCalled()
    expect(card({ ...gone, pearlId: "new" }).wrapper.text()).not.toContain("Deleted")
  })

  it("brings a deleted pearl back while its content is kept", async () => {
    const bringBack = vi.fn()
    const gone = { pearlId: "gone", versionId: "v7", title: "Map" }
    const { wrapper, open } = card(gone, { canReturn: (_, id) => id === "gone", bringBack })
    expect(wrapper.text()).toBe("MapDeletedUndo")
    await wrapper.find("[data-test='pearl-card']").trigger("click")
    expect(bringBack).toHaveBeenCalledWith("lead", "gone")
    expect(open).not.toHaveBeenCalled()
  })

  it("is not drawn for the first version of an app shown in the chat, or without a canvas", () => {
    const shown = (props, host) => card(props, host).wrapper.find("button").exists()
    expect(shown({ versionId: "v1", surface: "chat" })).toBe(false)
    expect(shown({ versionId: "v2", surface: "chat" })).toBe(true)
    expect(shown({ versionId: "v1" }, null)).toBe(false)
  })
})

describe("PearlCard of an image", () => {
  const image = { kind: "image", versionId: "v2" }
  const pictureOf = async (props, host) => {
    const { wrapper } = card({ ...image, ...props }, host)
    await flushPromises()
    return wrapper.find("img")
  }
  beforeEach(() => {
    vi.spyOn(pearlsAPI, "image").mockImplementation(
      async (_scope, id, version) => `data:${id}/${version}`,
    )
  })

  it("shows the picture of its own version", async () => {
    expect((await pictureOf()).attributes("src")).toBe("data:w1/v2")
    expect((await pictureOf({ versionId: "e_1" })).attributes("src")).toBe("data:w1/v1")
  })

  it("says why it has no picture until its machine is back, out of view too", async () => {
    let outOfView
    class Observer {
      constructor(tell) {
        this.observe = () => tell([{ isIntersecting: true }])
        this.disconnect = () => {}
        outOfView = () => tell([{ isIntersecting: false }])
      }
    }
    vi.stubGlobal("IntersectionObserver", Observer)
    const again = ref(0)
    const store = { find: () => ({ ...pearl, scope: {}, versions: [artifact], latest: artifact }) }
    pearlsAPI.image.mockRejectedValueOnce(new Error("no answer"))
    const { wrapper } = card(image, { store }, { again, whyNot: async () => "desk is away" })
    await flushPromises()
    await wrapper.find("img").trigger("error")
    await flushPromises()
    expect(wrapper.text()).toContain("desk is away")

    pearlsAPI.image.mockReturnValueOnce(new Promise(() => {}))
    outOfView()
    again.value += 1
    await flushPromises()
    expect(wrapper.text()).not.toContain("desk is away")
    vi.unstubAllGlobals()
  })

  it("leaves it out where the chat drew it already, or only the name changed", async () => {
    expect((await pictureOf({ surface: "chat" })).exists()).toBe(false)
    const renamed = { ...versions[1], change: { kind: "renamed" } }
    const store = { find: () => ({ ...pearl, versions: [renamed], latest: renamed }) }
    expect((await pictureOf({}, { store })).exists()).toBe(false)
  })
})

describe("pearl text", () => {
  const t = (key, values) => (values ? `${key}:${values.n}` : key)

  it("names each kind of change", () => {
    expect(changeText({ kind: "edited", edits: 1 }, t)).toBe("pearl.change.editedOne")
    expect(changeText({ kind: "restored", number: 2 }, t)).toBe("pearl.change.restored:2")
    expect(changeText({ kind: "restored", number: null }, t)).toBe("pearl.change.restoredOld")
    expect(changeText({ kind: "something new" }, t)).toBe("pearl.change.made")
  })

  it("makes a safe download name with one extension", () => {
    expect(pearlFileName("a/b: c", "text/html")).toBe("a_b_ c.html")
    expect(pearlFileName("chart.png", "image/png")).toBe("chart.png")
    expect(pearlFileName("photo.JPEG", "image/jpeg")).toBe("photo.JPEG")
    expect(pearlFileName("", "image/webp")).toBe("pearl.webp")
  })
})
