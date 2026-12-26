import { flushPromises, mount } from "@vue/test-utils"
import { ElMessage } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { computed, defineComponent, h, ref } from "vue"
import { afterEach, expect, it, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { sessionAPI, terrariumAPI } from "@/platform/api/api"
import { useConversationsStore } from "@/state/sessions/conversations"
import ChatComposerBar from "./ChatComposerBar.vue"
import { useComposerSend } from "./useComposerSend"

let wrapper
afterEach(() => {
  wrapper.unmount()
  vi.restoreAllMocks()
})

const refused = { response: { status: 409, data: { code: "pwd_change_pending" } } }

it("nothing is sent while the session moves, and what a move cut off comes back", async () => {
  setActivePinia(createPinia())
  const chat = useChatStore("moves")
  Object.assign(chat, { _instanceId: "run", _instanceGraphId: "graph", activeTab: "worker" })
  const conversations = useConversationsStore()
  const warned = vi.spyOn(ElMessage, "warning").mockImplementation(() => {})
  const failed = vi.spyOn(ElMessage, "error").mockImplementation(() => {})
  let moves
  vi.spyOn(sessionAPI, "listOpen").mockImplementation(async () => [
    { id: "talk", runtime_id: "run", is_live: true, pwd_change_pending: moves },
  ])
  const command = vi.spyOn(terrariumAPI, "executeCreatureCommand")
  const show = (state) => ((moves = state), conversations.fetchAll({ force: true }))
  await show(true)

  let composer
  const stubs = ["ComposerModelPicker", "ComposerAsking", "PhoneModelChip", "ComposerContextMeter"]
  const Host = defineComponent({
    setup() {
      const [tabKey, instance] = [ref("worker"), ref({ id: "run" })]
      const movePending = computed(() => chat.isWorkspaceMovePending("run"))
      composer = useComposerSend({ chat, tabKey, instance, movePending })
      const props = () => ({ composer, chat, tabKey: "worker", movePending: movePending.value })
      return () => h(ChatComposerBar, props())
    },
  })
  wrapper = mount(Host, { global: { stubs } })
  const locked = () => wrapper.get("textarea").element.disabled
  expect([locked(), wrapper.find("[role=status]").exists()]).toEqual([true, true])
  composer.inputText.value = "/btw hello"
  await composer.send()
  expect(command).not.toHaveBeenCalled()

  for (const meanwhile of [
    () => {},
    // What did not go out comes back, whatever became of the draft.
    () => {
      const plugin = wrapper.getComponent({ name: "ActionButtons" }).props("context")()
      plugin.insertText("replacement")
      plugin.setDraft("")
    },
  ]) {
    await show(false)
    expect(locked()).toBe(false)
    let answer
    command.mockReturnValueOnce(new Promise((_resolve, reject) => (answer = reject)))
    const sending = composer.send()
    await flushPromises()
    expect(composer.inputText.value).toBe("")
    meanwhile()
    moves = true
    answer(refused)
    await sending
    await flushPromises()
    expect(composer.inputText.value).toBe("/btw hello")
    expect(locked()).toBe(true)
  }
  expect([warned.mock.calls.length, failed.mock.calls.length]).toEqual([2, 0])
})
