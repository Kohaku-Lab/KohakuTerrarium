import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import RoomFinder from "./RoomFinder.vue"
import { roomsAPI } from "@/features/room/store/roomsApi"
import { useRoomsStore } from "@/features/room/store/rooms"

const hit = (id, text = id) => ({ message_id: id, sender: "ann", sender_id: "ann_1", ts: 1, text })

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.useFakeTimers()
})
afterEach(() => vi.useRealTimers())

it("lists what was decided, finds by words, and shows only the answer to the last words", async () => {
  vi.spyOn(roomsAPI, "decisions").mockResolvedValue(["d1", "d2", "d3", "d4"].map((id) => hit(id)))
  const answers = {}
  vi.spyOn(roomsAPI, "find").mockImplementation(
    (_session, _room, q) => new Promise((done) => (answers[q] = done)),
  )
  await useRoomsStore().loadDecisions("g1", "tasks")
  const wrapper = mount(RoomFinder, {
    props: { session: "g1", channel: "tasks" },
    slots: { default: "<i data-test='members' />" },
  })
  const listed = () =>
    wrapper.findAll("[data-test^=room-hit-]").map((one) => one.element.dataset.test.slice(9))
  const type = async (words) => {
    await wrapper.get("[data-test=room-find]").setValue(words)
    await vi.advanceTimersByTimeAsync(300)
  }
  expect(listed()).toEqual(["d1", "d2", "d3"])
  await wrapper.get("[data-test=room-decisions-all]").trigger("click")
  expect(listed()).toHaveLength(4)

  await type("price")
  await type("price tea")
  answers["price tea"]({ messages: [hit("m2", "tea")], more: false })
  await flushPromises()
  expect(listed()).toEqual(["m2"])
  expect(wrapper.find("[data-test=members]").exists()).toBe(false)
  await wrapper.get("[data-test=room-hit-m2]").trigger("click")
  expect(wrapper.emitted("go")).toEqual([["m2"]])

  await wrapper.setProps({ channel: "plans" })
  expect(listed()).toEqual([])
  expect(wrapper.find("[data-test=members]").exists()).toBe(true)
})
