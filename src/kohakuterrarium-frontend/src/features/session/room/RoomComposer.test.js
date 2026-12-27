import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

import RoomComposer from "./RoomComposer.vue"
import { mountInRoom, row } from "@/features/session/testing/roomHost"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

function show(options = {}) {
  const composer = {
    inputText: ref(""),
    attachments: ref([]),
    composerEl: ref(null),
    labels: ref({}),
    send: vi.fn(),
    onInputChanged: vi.fn(),
    onAttachmentError: vi.fn(),
  }
  const host = mountInRoom(RoomComposer, { props: { composer, tabKey: "ch:tasks" }, ...options })
  const box = host.wrapper.find("textarea")
  const type = async (text) => {
    box.element.value = text
    box.element.setSelectionRange(text.length, text.length)
    await box.trigger("input")
    await nextTick()
  }
  const names = () =>
    host.wrapper.findAll("[role=option]").map((el) => el.attributes("data-test").slice(10))
  const key = (name) => box.trigger("keydown", { key: name })
  return { ...host, composer, box, type, names, key }
}

describe("the composer of a channel", () => {
  it("has nothing of one creature: no model, no context, no commands", async () => {
    const { wrapper, type } = show()
    await type("/com")
    const inside = wrapper
      .findAll("button")
      .map((b) => b.attributes("data-test") || b.attributes("aria-label"))
    expect(inside).toHaveLength(4)
    expect(inside).toEqual(expect.arrayContaining(["room-at", "stickers-open"]))
    expect(wrapper.find("[role=listbox]").exists()).toBe(false)
  })

  it("leads to a question that a member asked in its own chat and went on without", async () => {
    const asked = { who: "ann", asked: { wait: false } }
    const { wrapper, chat } = show({ leftBy: (name) => (name === "ann" ? [asked] : []) })
    const line = wrapper.get("[data-test=room-waiting]")
    expect(line.text()).toContain("ann")
    await line.get("button").trigger("click")
    expect(chat.activeTab).toBe("ann")
    expect(show().wrapper.find("[data-test=room-waiting]").exists()).toBe(false)
  })

  it("picks a name with the keys; Enter sends only when the list is closed", async () => {
    const { type, names, key, composer } = show()
    await type("hi @")
    expect(names()).toEqual(["ann", "bob", "all"])
    await key("ArrowDown")
    await key("Enter")
    await nextTick()
    expect(composer.inputText.value).toBe("hi @bob ")
    expect(composer.send).not.toHaveBeenCalled()
    expect(names()).toEqual([])
    await key("Enter")
    expect(composer.send).toHaveBeenCalledTimes(1)
  })

  it("keeps the list away after Esc until another @", async () => {
    const { type, names, key } = show()
    await type("@a")
    expect(names()).toEqual(["ann", "all"])
    await key("Escape")
    await type("@an")
    expect(names()).toEqual([])
    await type("@an @")
    expect(names()).toEqual(["ann", "bob", "all"])
  })

  it("lets text go through that is no name", async () => {
    const { type, names, key, composer } = show()
    await type("see @home")
    expect(names()).toEqual([])
    await key("Enter")
    expect(composer.send).toHaveBeenCalled()
  })

  it("opens the list by its button", async () => {
    const { wrapper, names, composer, type } = show()
    await type("hi")
    await wrapper.find("[data-test=room-at]").trigger("click")
    await nextTick()
    await nextTick()
    expect(composer.inputText.value).toBe("hi @")
    expect(names()).toEqual(["ann", "bob", "all"])
  })

  it("shows the message being answered until Esc", async () => {
    const { wrapper, room, key } = show()
    room.replyTo(row("m1", "ann", "One"))
    await nextTick()
    expect(wrapper.find("[data-test=room-replying]").text()).toContain("One")
    await key("Escape")
    expect(wrapper.find("[data-test=room-replying]").exists()).toBe(false)
  })
})
