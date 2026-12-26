/** What comes from outside KT in the app of a phone ends where it was meant to, and is not sent. */

import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { effectScope, reactive, ref } from "vue"

import { followWanted, looking } from "@/features/atHand/wanted"
import { useFirstMessage } from "@/state/newSession/firstMessage"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"

let wanted = {}
let dropped = []
let stop = () => {}

beforeEach(() => {
  setActivePinia(createPinia())
  dropped = []
  looking.value = null
  window.KohakuBridge = {
    place: () => "{}",
    hand: (what, json) => {
      if (what === "taken") dropped.push(JSON.parse(json).id)
      const answer = what === "wanted" ? wanted : {}
      if (what === "wanted") wanted = {}
      return JSON.stringify(answer)
    },
  }
  vi.stubGlobal("fetch", async (url) => new Response(`content of ${url}`))
  const row = { id: "g1", runtime_id: "g1", saved_name: "shed 1", is_live: true }
  useConversationsStore().rows = [row]
})

afterEach(() => {
  stop()
  delete window.KohakuBridge
  vi.unstubAllGlobals()
})

const GIVEN = { id: "abc", text: "https://a.example", files: [{ name: "a.pdf", type: "x/y" }] }

it("puts what was shared before a message that was begun, and sends neither", async () => {
  const composer = { inputText: ref("begun"), attachments: ref([]), send: vi.fn() }
  const chat = reactive({ _instanceId: "g1", _historyLoaded: true, wsStatus: "open" })
  const scope = effectScope()
  scope.run(() => useFirstMessage({ chat, tabKey: ref("ann"), composer }))
  wanted = { place: "talk/shed 1", given: GIVEN }
  stop = followWanted()
  await vi.waitFor(() => expect(composer.attachments.value).toHaveLength(1))
  await flushPromises()
  scope.stop()
  expect(composer.inputText.value).toBe("https://a.example\n\nbegun")
  const [{ name, file }] = composer.attachments.value
  expect([name, await file.text()]).toEqual(["a.pdf", "content of /kt-given/abc/0"])
  expect(composer.send).not.toHaveBeenCalled()
  expect(useTabsStore().activeTab?.target).toBe("g1")
  expect(dropped).toEqual(["abc"])
})

it("asks to whom when nobody was chosen, and goes on when the app is there already", async () => {
  stop = followWanted()
  expect(looking.value).toBe(null)
  wanted = { place: "", given: { ...GIVEN, files: [] } }
  window.dispatchEvent(new CustomEvent("kt-hand", { detail: { what: "wanted", detail: {} } }))
  await vi.waitFor(() => expect(looking.value?.text).toBe(GIVEN.text))
  wanted = { place: "history/shed 1" }
  window.dispatchEvent(new CustomEvent("kt-hand", { detail: { what: "wanted", detail: {} } }))
  await vi.waitFor(() => expect(useTabsStore().activeTab?.name).toBe("shed 1"))
})
