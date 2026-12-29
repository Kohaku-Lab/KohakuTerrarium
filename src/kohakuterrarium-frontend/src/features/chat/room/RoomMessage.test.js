import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h } from "vue"

import RoomActions from "./RoomActions.vue"
import RoomMessage from "./RoomMessage.vue"
import { facePlace } from "@/features/chat/room/phone/faces"
import { useRoom } from "@/features/chat/room/room"
import { useRoomsStore } from "@/state/rooms/rooms"
import { useTabsStore } from "@/state/tabs/tabs"
import { roomsAPI } from "@/state/rooms/roomsApi"
import { mountInRoom, row } from "@/features/session/testing/roomHost"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

const show = (message, options = {}) =>
  mountInRoom(RoomMessage, {
    props: { message, prevMessage: options.prev || null },
    rows: [message],
    ...options,
  })
const has = (wrapper, name) => wrapper.find(`[data-test="${name}"]`).exists()

describe("a message of a channel", () => {
  it("names a creature once in a row and never the user", () => {
    const first = row("m1", "ann", "one")
    expect(show(first).wrapper.find("[data-test=room-sender]").text()).toBe("ann")
    expect(has(show(row("m2", "ann", "two"), { prev: first }).wrapper, "room-sender")).toBe(false)
    const mine = show(row("m3", "human", "three"), { prev: first }).wrapper
    expect(mine.find("[data-sender=you]").exists()).toBe(true)
    expect(has(mine, "room-sender")).toBe(false)
  })

  it("says beside the name which model wrote it, and nothing where that is unknown", () => {
    const model = "openai/gpt-6.3-astra@reasoning=high"
    const said = show(row("m1", "ann", "one", { model })).wrapper.get("[data-test=room-model]")
    expect(said.get("[aria-hidden]").text()).toBe("gpt-6.3-astra")
    expect([said.attributes("title"), said.get(".sr-only").text()]).toEqual([model, model])
    expect(has(show(row("m2", "ann", "two")).wrapper, "room-model")).toBe(false)
  })

  it("names the machine that is away and gets it later, until it has it", async () => {
    const { wrapper } = show(row("m1", "human", "Who?"))
    expect(has(wrapper, "room-waits")).toBe(false)
    useRoomsStore().sessions = { g1: { tasks: { new: 0, waits_for: { m1: ["laptop"] } } } }
    await flushPromises()
    expect(wrapper.get("[data-test=room-waits]").text()).toContain("laptop")
    useRoomsStore().sessions = { g1: { tasks: { new: 0 } } }
    await flushPromises()
    expect(has(wrapper, "room-waits")).toBe(false)
  })

  it("says what became of a call to somebody outside the team, until the answer stands there", async () => {
    const ruby = { id: "outside:gem:ruby", name: "Ruby", look: "ruby" }
    const { wrapper } = show(row("m1", "human", "@Ruby when?"))
    const stands = async (called) => {
      useRoomsStore().sessions = {
        g1: { tasks: { new: 0, callable: [ruby], called: called ? [called] : [] } },
      }
      await flushPromises()
      const line = wrapper.find("[data-test=room-call]")
      return line.exists() ? line.text() : ""
    }
    const call = { message: "m1", id: ruby.id, name: "Ruby" }
    expect(await stands({ ...call, message: "m0", state: "works" })).toBe("")
    const said = new Set()
    for (const state of ["waits", "works", "silent", "stopped", "away"])
      said.add(await stands({ ...call, state }))
    const at = Date.now() / 1000
    const trouble = { kind: "other", text: "no credit" }
    said.add(await stands({ ...call, state: "failed", trouble, at }))
    expect([...said].at(-1)).toContain("no credit")
    said.add(await stands({ ...call, state: "held", machines: ["laptop"] }))
    expect([...said].at(-1)).toContain("laptop")
    expect(said.size).toBe(7)
    expect([...said].every((line) => line.startsWith("Ruby ") && !line.includes("{"))).toBe(true)
    // Somebody took it, also where no creature listens.
    expect(has(wrapper, "room-unheard")).toBe(false)
    expect(await stands(null)).toBe("")

    // Its name leads to its own page.
    const answer = show(row("m2", "Ruby", "On Friday.", { senderId: ruby.id })).wrapper
    await answer.get("[data-test=room-sender]").trigger("click")
    expect(useTabsStore().tabs).toContainEqual(expect.objectContaining({ id: "gem:ruby" }))
  })

  it("renders Markdown and pictures, and never the raw time", async () => {
    const contentParts = [
      { type: "text", text: "**bold** @bob" },
      {
        type: "image_url",
        image_url: { url: "data:image/png;base64,AAAA" },
        meta: { source_name: "map.png" },
      },
    ]
    const { wrapper } = show(row("m1", "ann", "", { contentParts }))
    await flushPromises()
    expect(wrapper.find("strong").text()).toBe("bold")
    expect(wrapper.find(".kt-mention").text()).toBe("@bob")
    expect(wrapper.find("img").exists()).toBe(true)
    expect(wrapper.text()).not.toContain("2026-12-23T")
  })

  it("opens a creature's chat at its answer, once that chat is read", async () => {
    const message = row("m1", "human", "Who?", { answeredBy: ["ann", "bob"] })
    const { wrapper, chat, viewport } = show(message, { chat: { historyPageByTab: {} } })
    const names = wrapper.findAll("[data-test=room-answered] button")
    expect(names.map((name) => name.text())).toEqual(["ann", "bob"])
    await names[1].trigger("click")
    expect([chat.activeTab, viewport.shown]).toEqual(["bob", []])
    chat.messagesByTab.bob = [
      { id: "a0", role: "assistant", content: "before" },
      { id: "t1", role: "trigger", messageId: "m1" },
      { id: "a1", role: "assistant", content: "", parts: [{ type: "tool" }] },
      { id: "a2", role: "assistant", content: "", parts: [{ type: "text", content: "Me" }] },
      { id: "t2", role: "trigger", messageId: "m2" },
      { id: "a3", role: "assistant", content: "later" },
    ]
    chat.historyPageByTab.bob = { initialized: true }
    await flushPromises()
    expect(viewport.shown).toEqual(["a2"])
  })

  it("says who reads it later, once for a run of messages, and has one read it now", async () => {
    const readNow = vi.spyOn(roomsAPI, "readNow").mockResolvedValue({ readers: ["bob"] })
    const rows = [row("m1", "human", "one"), row("m2", "human", "two"), row("m3", "human", "three")]
    const waits = (...ids) =>
      ids.map((id) => ({ id: `w${id}`, later: true, channel: "tasks", message_id: id }))
    const chat = { waitingByTab: { bob: waits("m1", "m2", "m3"), ann: waits("m3") } }
    const later = (message) => show(message, { rows, chat }).wrapper.find("[data-test=room-later]")
    expect(later(rows[0]).exists()).toBe(false)
    expect(later(rows[1]).text()).toContain("bob")
    const both = later(rows[2])
    expect(both.text()).toMatch(/ann.*bob/)
    await both.findAll("button")[2].trigger("click")
    expect(readNow).toHaveBeenLastCalledWith("g1", "tasks", ["bob_1"])
    await both.get("[data-test=room-read-now]").trigger("click")
    expect(readNow).toHaveBeenLastCalledWith("g1", "tasks", ["ann_1", "bob_1"])
  })

  it("names the computer of the server once, and another machine with each run", () => {
    const [ann, bob] = ["ann", "bob"].map((name) => ({ name, creature_id: `${name}_1` }))
    const rows = [row("m1", "ann", "a"), row("m2", "bob", "b"), row("m3", "ann", "c")]
    const names = (message, site) =>
      show(message, {
        props: { message, prevMessage: null, site },
        rows,
        creatures: [
          { ...ann, home_node: "_host" },
          { ...bob, home_node: "attic" },
        ],
        stubs: { SiteChip: { template: "<i data-test=site />" } },
      })
    const shown = [names(rows[0], "_host"), names(rows[1], "attic"), names(rows[2], "_host")]
    expect(shown.map(({ wrapper }) => has(wrapper, "site"))).toEqual([true, true, false])
  })

  it("answers with an inline UI block to its own message", async () => {
    const text = 'Which?\n\n<ui>\n<button send="North">Go</button>\n</ui>'
    const { wrapper, chat } = show(row("m1", "ann", text))
    await flushPromises()
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Go")
      .trigger("click")
    await flushPromises()
    expect(chat.sent).toEqual([["North", { tab: "ch:tasks", replyTo: "m1", beside: true }]])
  })

  it("leads to the message it quotes, and can be answered", async () => {
    const quote = { sender: "bob", sender_id: "bob", text: "Who, @human or @ann?" }
    const asked = row("m1", "bob", "Who, @human or @ann?")
    const answer = row("m2", "ann", "I", { replyTo: "m1", quote })
    const { wrapper, room, viewport } = show(answer, { rows: [asked, answer] })
    // The user is called there what the message itself calls them.
    expect(wrapper.find("[data-test=room-quote]").text()).toContain("Who, @You or @ann?")
    await wrapper.find("[data-test=room-quote]").trigger("click")
    await flushPromises()
    expect(viewport.shown).toEqual(["ch_m1"])
    await wrapper.find("[data-test=room-reply]").trigger("click")
    expect(room.replying.value.message_id).toBe("m2")
  })

  it("stands on a phone as the user chose, at once: a quote over the name has the name under it", async () => {
    const first = row("m1", "ann", "one")
    const quote = { sender: "bob", sender_id: "bob_1", text: "Who?" }
    const next = row("m2", "ann", "two", { replyTo: "m0", quote })
    const { wrapper } = show(next, { prev: first, touch: true })
    const order = () =>
      wrapper.findAll("[data-test=room-quote], [data-test=room-sender]").map((one) => one.text())
    expect(order()).toEqual([expect.stringContaining("Who?")])
    facePlace.value = "column"
    await flushPromises()
    expect(order()).toEqual([expect.stringContaining("Who?"), "ann"])
    facePlace.value = "beside"
    await flushPromises()
    expect(order()).toHaveLength(1)
  })

  it("held on a touch screen shows its text drawn, with a word for inline UI", async () => {
    const message = row("m1", "ann", 'A **bold** word\n\n<ui>\n<button send="x">Go</button>\n</ui>')
    const Held = defineComponent(() => {
      const room = useRoom()
      return () => room.menu.value && h(RoomActions)
    })
    const { wrapper, room, settle } = mountInRoom(Held, { touch: true })
    expect(wrapper.find("[data-test=room-said]").exists()).toBe(false)
    room.openMenu(message)
    await settle()
    const said = wrapper.find("[data-test=room-said]")
    expect(said.find("strong").text()).toBe("bold")
    expect(said.text()).toContain("[inline UI]")
    expect(said.find("button").exists()).toBe(false)
  })

  it("held, opens its actions; the finger that lifts over them presses nothing", async () => {
    vi.useFakeTimers()
    const sheet = document.body.appendChild(document.createElement("button"))
    const pressed = vi.fn()
    sheet.addEventListener("click", pressed)
    const { wrapper, room } = show(row("m1", "ann", "Look"), { touch: true })
    const press = (el, type) =>
      el.dispatchEvent(new PointerEvent(type, { bubbles: true, isPrimary: true, button: 0 }))
    press(wrapper.find(".room-row").element, "pointerdown")
    vi.advanceTimersByTime(1000)
    expect(room.menu.value?.row.id).toBe("ch_m1")
    press(sheet, "pointerup")
    sheet.click()
    expect(pressed).not.toHaveBeenCalled()
    press(sheet, "pointerdown")
    press(sheet, "pointerup")
    sheet.click()
    expect(pressed).toHaveBeenCalledTimes(1)
    vi.useRealTimers()
    sheet.remove()
  })

  it("tells under it who left and joined, and names the sender anew after that", async () => {
    const first = row("m1", "ann", "one")
    const next = row("m2", "ann", "two", { timestamp: "2026-12-23T12:01:00" })
    const mounted = show(first, { rows: [first, next] })
    const { wrapper, instance, settle } = mounted
    expect(has(wrapper, "room-coming")).toBe(false)
    const ts = Date.parse(first.timestamp) / 1000 + 5
    const attendance = [
      { creature_id: "cy_1", name: "cy", ts, joined: false },
      { creature_id: "bob_1", name: "bob", ts, joined: true },
    ]
    instance.value.channels = [{ name: "tasks", attendance }]
    await settle()
    const lines = wrapper.findAll("[data-test=room-coming]").map((line) => line.text())
    expect(lines).toEqual(["cy left", "bob joined"])

    const second = show(next, { prev: first, rows: [first, next] })
    expect(has(second.wrapper, "room-sender")).toBe(false)
    second.instance.value.channels = [{ name: "tasks", attendance }]
    await second.settle()
    expect(has(second.wrapper, "room-sender")).toBe(true)
  })

  it("only shows what was written where there is no room", async () => {
    const quote = { sender: "human", sender_id: "", text: "Who?" }
    const message = row("m2", "ann", "I **do**", { replyTo: "m1", quote })
    const wrapper = mount(RoomMessage, { props: { message } })
    await flushPromises()
    expect(wrapper.text()).toContain("ann")
    expect(wrapper.find("strong").text()).toBe("do")
    expect(wrapper.text()).toContain("Who?")
    expect(has(wrapper, "room-actions")).toBe(false)
    expect(has(wrapper, "room-sender")).toBe(false)
  })
})
