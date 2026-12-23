import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"
import { defineComponent, h } from "vue"

import RoomActions from "./RoomActions.vue"
import RoomMessage from "./RoomMessage.vue"
import { useRoom } from "@/features/room/model/room"
import { mountInRoom, row } from "@/features/room/testing/roomHost"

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

  it("answers with an inline UI block to its own message", async () => {
    const text = 'Which?\n\n<ui>\n<button send="North">Go</button>\n</ui>'
    const { wrapper, chat } = show(row("m1", "ann", text))
    await flushPromises()
    await wrapper
      .findAll("button")
      .find((b) => b.text() === "Go")
      .trigger("click")
    await flushPromises()
    expect(chat.sent).toEqual([["North", { tab: "ch:tasks", replyTo: "m1" }]])
  })

  it("leads to the message it quotes, and can be answered", async () => {
    const quote = { sender: "human", sender_id: "", text: "Who?" }
    const asked = row("m1", "human", "Who?")
    const answer = row("m2", "ann", "I", { replyTo: "m1", quote })
    const { wrapper, room, viewport } = show(answer, { rows: [asked, answer] })
    expect(wrapper.find("[data-test=room-quote]").text()).toContain("Who?")
    await wrapper.find("[data-test=room-quote]").trigger("click")
    await flushPromises()
    expect(viewport.shown).toEqual(["ch_m1"])
    await wrapper.find("[data-test=room-reply]").trigger("click")
    expect(room.replying.value.message_id).toBe("m2")
  })

  it("has no hover actions on a touch screen", () => {
    expect(has(show(row("m1", "ann", "one"), { touch: true }).wrapper, "room-actions")).toBe(false)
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
