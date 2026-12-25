import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const api = vi.hoisted(() => ({ request: vi.fn() }))
vi.mock("@/platform/api/api", () => ({ default: api }))

import MessageRow from "@/features/chat/message/row/MessageRow.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { useAuthStore } from "@/platform/hosts/auth"
import ConverterGroup from "./ConverterGroup.vue"
import GetConverter from "./GetConverter.vue"

const MISSING = {
  status: "can_set_up",
  uses: "",
  program: "",
  has_fetched: false,
  newer: false,
  size_mb: 28,
  stage: "",
  fault: "",
}
const READY = { ...MISSING, status: "ready", uses: "fetched", has_fetched: true }
const NOTE = { kind: "needs_converter", names: ["voice.opus"], size_mb: 28, turn: 1 }

let state
let wrappers

/** A server whose state the test moves on, and which does what a button asks. */
function serve(first) {
  state = { ...first }
  api.request.mockImplementation(async ({ method, url }) => {
    if (method === "post") Object.assign(state, { status: "setting_up", fault: "", stage: "" })
    if (method === "delete") Object.assign(state, MISSING)
    if (url !== "/settings/media" && method === "get") return { data: {} }
    return { data: { ...state } }
  })
}

async function show(component, props) {
  const wrapper = mount(component, { props })
  wrappers.push(wrapper)
  await flushPromises()
  return wrapper
}

const goOn = () => vi.advanceTimersByTimeAsync(1100)
const button = (wrapper, action) => wrapper.find(`[data-action="${action}"]`)

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  wrappers = []
})
afterEach(() => {
  wrappers.forEach((one) => one.unmount())
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe("what opens sounds and videos", () => {
  it("is downloaded from the line in the chat, which then has it answered again", async () => {
    serve(MISSING)
    const chat = useChatStore()
    chat.messagesByTab = {
      root: [
        { id: "u", role: "user", content: "Listen." },
        { id: "n", role: "file_note", note: NOTE },
      ],
    }
    const again = vi.spyOn(chat, "regenerateLastResponse").mockResolvedValue({})
    const row = await show(MessageRow, {
      message: chat.messagesByTab.root[1],
      messageIdx: 1,
      tabId: "root",
    })
    expect(row.text()).toContain("voice.opus")
    expect(button(row, "get-converter").text()).toContain("28")

    await button(row, "get-converter").trigger("click")
    await flushPromises()
    expect(button(row, "get-converter").exists()).toBe(false)
    state.stage = "downloading what opens sounds and videos, 12 of 28 MB"
    await goOn()
    expect(row.text()).toContain("12")
    Object.assign(state, READY, { stage: "" })
    await goOn()
    await button(row, "answer-again").trigger("click")
    expect(again).toHaveBeenCalledWith({ turnIndex: 1, tabId: "root" })

    chat.messagesByTab.root.push({ id: "v", role: "user", content: "Never mind." })
    await flushPromises()
    expect(button(row, "answer-again").exists()).toBe(false)
  })

  it("goes on after the line broke, and is for whom may change the server", async () => {
    serve({ ...MISSING, fault: "nobody answers" })
    const may = vi.spyOn(useAuthStore(), "mayChangeHost", "get").mockReturnValue(true)
    const offer = await show(GetConverter, { node: "gpu", sizeMb: 28 })
    expect(offer.find('[role="alert"]').text()).toContain("nobody answers")
    await button(offer, "get-converter").trigger("click")
    expect(api.request).toHaveBeenLastCalledWith(
      expect.objectContaining({ method: "post", params: { node: "gpu" } }),
    )

    may.mockReturnValue(false)
    const asked = api.request.mock.calls.length
    setActivePinia(createPinia())
    vi.spyOn(useAuthStore(), "mayChangeHost", "get").mockReturnValue(false)
    const guest = await show(GetConverter, { node: "", sizeMb: 28 })
    expect(guest.find("button").exists()).toBe(false)
    expect(guest.text()).not.toBe("")
    expect(api.request.mock.calls.length).toBe(asked)
  })

  it.each([
    ["missing", MISSING, ["set-up"]],
    ["downloaded", READY, ["remove"]],
    ["older than the one KT knows", { ...READY, newer: true }, ["remove", "set-up"]],
    [
      "a program of the computer",
      { ...MISSING, status: "ready", uses: "program", program: "/usr/bin/ffmpeg" },
      [],
    ],
    ["not possible here", { ...MISSING, status: "not_here", size_mb: 0 }, []],
  ])("has in the settings what can be done: %s", async (_, now, actions) => {
    serve(now)
    const group = await show(ConverterGroup, { node: "_host" })
    expect(group.findAll("[data-action]").map((one) => one.attributes("data-action"))).toEqual(
      actions,
    )
    expect(group.text()).toContain(now.program)
  })
})
