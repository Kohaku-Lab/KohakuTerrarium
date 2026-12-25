import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { defineComponent, h, ref, watch } from "vue"
import { ElMessage } from "element-plus"
import ChannelsWidget from "./ChannelsWidget.vue"
import ConversationRail from "@/features/session/chat/ConversationRail.vue"
import ConversationStrip from "@/features/session/chat/ConversationStrip.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useChatStore } from "@/features/chat/store/chat"
import api, { terrariumAPI } from "@/platform/api/api"

let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})
afterEach(() => {
  wrapper?.unmount()
  useChatStore()._cleanup()
  vi.restoreAllMocks()
})
it("renames a shared channel everywhere, retains chat/draft, and restores a 409", async () => {
  let finish
  const rename = vi.spyOn(terrariumAPI, "renameChannel")
  const post = vi.spyOn(api, "post").mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  const error = vi.spyOn(ElMessage, "error").mockImplementation(() => {})
  const chat = useChatStore()
  chat.tabs = ["alice", "ch:work"]
  chat.activeTab = "ch:work"
  chat.messagesByTab["ch:work"] = [{ id: "m", sender: "alice", content: "Keep me" }]
  chat._instanceId = "g1"
  localStorage.setItem("kt.chat.draft.g1.ch:work", "draft")
  const instance = ref({
    id: "g1",
    type: "terrarium",
    creatures: [{ name: "alice", creature_id: "a" }],
    channels: [
      { name: "work", direct: false },
      { name: "alice", direct: true },
    ],
  })
  let ctx
  const refresh = vi.fn()
  wrapper = mount(
    defineComponent({
      setup() {
        ctx = provideSessionV2(createSessionV2({ instance, instanceId: ref("g1"), chat, refresh }))
        return () => h("div", [h(ChannelsWidget), h(ConversationRail), h(ConversationStrip)])
      },
    }),
  )
  ctx.openSide("peek", { key: "ch:work" })
  const sideChanged = vi.fn()
  const stop = watch(ctx.side, sideChanged, { flush: "sync" })
  const widget = () => wrapper.get('[data-test="v2-widget-channels"]')
  await widget().get(".font-medium").trigger("dblclick")
  await widget().get("input").setValue("team")
  await widget().get("input").trigger("keydown", { key: "Enter" })
  instance.value = { ...instance.value, channels: instance.value.channels.map((c) => ({ ...c })) }
  finish({ data: { name: "team" } })
  await flushPromises()
  expect(rename).toHaveBeenCalledExactlyOnceWith("g1", "work", "team")
  expect(post).toHaveBeenCalledExactlyOnceWith("/sessions/topology/g1/channels/work/rename", {
    name: "team",
  })
  expect(instance.value.channels[0].name).toBe("team")
  expect(wrapper.findAll('[data-test="switch-ch:team"]')).toHaveLength(2)
  expect(chat.activeTab).toBe("ch:team")
  expect(chat.messagesByTab["ch:team"][0].content).toBe("Keep me")
  expect(localStorage.getItem("kt.chat.draft.g1.ch:team")).toBe("draft")
  expect(refresh).toHaveBeenCalledOnce()
  expect(ctx.side.value.payload.key).toBe("ch:team")
  expect(sideChanged).toHaveBeenCalledOnce()
  stop()
  rename.mockRejectedValueOnce({
    response: { status: 409, data: { code: "name_taken", detail: "Already used" } },
  })
  await widget().get(".font-medium").trigger("dblclick")
  await widget().get("input").setValue("alice")
  await widget().get("input").trigger("blur")
  await flushPromises()
  expect(widget().get(".font-medium").text()).toBe("team")
  expect(chat.activeTab).toBe("ch:team")
  expect(error).toHaveBeenCalledExactlyOnceWith("Already used")
  expect(ctx.canRenameChannel(instance.value.channels[1])).toBe(false)
  // On another machine too, unless that is away.
  instance.value.home_node = "remote"
  const cluster = useClusterStore()
  cluster.connected = ["remote"]
  expect(ctx.canRenameChannel(instance.value.channels[0])).toBe(true)
  // A team on several machines needs one of them: the others rename it when they are back.
  const alone = instance.value.creatures
  instance.value.creatures = [...alone, { name: "far", home_node: "away" }]
  expect(ctx.canRenameChannel(instance.value.channels[0])).toBe(true)
  instance.value.creatures = alone
  cluster.connected = []
  await flushPromises()
  await widget().get(".font-medium").trigger("dblclick")
  expect(widget().find("input").exists()).toBe(false)
  instance.value.home_node = "_host"
  instance.value.is_live = false
  expect(ctx.canRenameChannel(instance.value.channels[0])).toBe(false)
})
