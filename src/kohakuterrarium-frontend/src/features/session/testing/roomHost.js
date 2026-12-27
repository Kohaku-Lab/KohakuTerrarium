/** Test host of a room: one component in the column of the channel `tasks`, on a stand-in chat store. */

import { mount } from "@vue/test-utils"
import { computed, defineComponent, h, nextTick, reactive, ref } from "vue"

import { provideRoom } from "@/features/chat/room/room"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"

export const row = (id, sender, content, extra = {}) => ({
  id: `ch_${id}`,
  message_id: id,
  role: "channel",
  sender,
  senderId: sender === "human" ? "" : `${sender}_1`,
  content,
  replyTo: "",
  quote: null,
  timestamp: "2026-12-23T12:00:00",
  ...extra,
})

const creature = (name, listens, sends) => ({
  name,
  creature_id: `${name}_1`,
  listen_channels: listens ? ["tasks"] : [],
  send_channels: sends ? ["tasks"] : [],
})

/** `component` is a component or a function of the room; the column's viewport shows every row. */
export function mountInRoom(
  component,
  { props = {}, rows = [], touch = false, creatures, chat: extra = {}, stubs = {}, leftBy } = {},
) {
  const chat = reactive({
    _rootSourceName: "",
    activeTab: "ch:tasks",
    messagesByTab: { "ch:tasks": rows },
    processingByTab: {},
    runningJobs: {},
    unreadCounts: {},
    firstUnreadByTab: {},
    sent: [],
    openTab(key) {
      this.activeTab = key
    },
    async send(text, options) {
      this.sent.push([text, options])
    },
    ...extra,
  })
  const instance = ref({
    id: "g1",
    graph_id: "g1",
    creatures: creatures || [
      creature("ann", true, true),
      creature("bob", true, false),
      creature("cy", false, false),
    ],
    channels: [{ name: "tasks", description: "Work items" }],
  })
  const viewport = {
    shown: [],
    async scrollToMessage(id) {
      this.shown.push(id)
    },
    readBackTo: async (find) => find(),
    hasOlderHistory: ref(false),
    async openAt(find) {
      const found = find()
      if (found) this.shown.push(found.id)
      return found
    },
    followAfterSend() {},
  }
  let room
  let ctx
  const Host = defineComponent({
    setup() {
      ctx = provideSessionV2(
        createSessionV2({
          instance,
          instanceId: ref("g1"),
          chat,
          refresh: async () => {},
          phone: ref(touch),
        }),
      )
      const { asksBy } = useSessionWaits(ctx)
      const tabKey = computed(() => chat.activeTab)
      room = provideRoom({ ctx, tabKey, touch: ref(touch), asksBy, leftBy })
      room.useViewport(viewport)
      return () =>
        component ? h(component, typeof props === "function" ? props(room) : props) : h("div")
    },
  })
  const wrapper = mount(Host, {
    attachTo: document.body,
    global: { provide: { chatStore: chat }, stubs: { teleport: true, ...stubs } },
  })
  return { wrapper, room, chat, ctx, instance, viewport, settle: () => nextTick() }
}
