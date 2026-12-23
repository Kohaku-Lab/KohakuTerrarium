import { ElMessage } from "element-plus"
import { computed, effectScope, reactive, ref, shallowRef, watch } from "vue"

import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { waiterKey, waitingItems } from "@/features/shell/waiting/model"
import {
  followedScopes,
  subscribeAttention,
  waitingAttentionTargets,
} from "@/features/attention/store/attention"
import { useChatStore } from "@/features/chat/store/chat"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { translate } from "@/platform/i18n/i18n"

// A list fetched just before an answer can arrive just after it.
const FETCH_MS = 1500

let scope = null
let shared = null

function create() {
  const conversations = useConversationsStore()
  const instances = useInstancesStore()
  const tabs = useTabsStore()
  const open = ref(false)
  // The session tab `show` led to, until that session takes it.
  const led = ref("")
  const targets = shallowRef([])
  const finished = shallowRef({})
  const settled = reactive(new Map())
  let seen = ""

  // Attention changes with every streamed event; only a change of what waits or ended counts here.
  function read() {
    const waiting = waitingAttentionTargets().filter((target) => target.scope !== "default")
    const ended = followedScopes()
    const key = JSON.stringify([waiting, ended])
    if (key === seen) return
    seen = key
    targets.value = waiting
    finished.value = Object.fromEntries(ended.map((s) => [s.scope, s.completed]))
  }
  read()

  const list = (rows) =>
    waitingItems({
      targets: targets.value,
      rows,
      chatOf: useChatStore,
      settledAt: (key) => settled.get(key) || 0,
    })
  const items = computed(() => list(conversations.liveRows))
  const asked = computed(() => list([]).map((item) => waiterKey(item.sessionId, item.who)))

  // An answered question leaves the server's list only at its next read.
  watch(
    asked,
    (now, before) => {
      const gone = before.filter((key) => !now.includes(key))
      if (!gone.length) return
      for (const key of gone) settled.set(key, Date.now() + FETCH_MS)
      setTimeout(() => conversations.fetchAll(), FETCH_MS)
    },
    { flush: "sync" },
  )

  /** What the session with this id is called. */
  function sessionName(id) {
    const row = conversations.liveRows.find((r) => r.runtime_id === id)
    const instance = instances.list.find((it) => it.id === id || it.graph_id === id)
    return row?.title || row?.config_name || instance?.config_name || ""
  }

  /** Answer `item`; false, and said so, when the session cannot be reached now. */
  function answer(item, actionId, values = {}) {
    const sent = useChatStore(item.scope).submitUIReply(item.tab, item.key, actionId, values)
    if (!sent) {
      ElMessage.error(translate(useLocaleStore().current || "en", "touch.ask.notSent"))
    }
    return sent
  }

  /** Show the conversation `item` waits in. */
  function show(item) {
    const target = item.scope || item.sessionId
    open.value = false
    led.value = target
    tabs.openTab({ kind: "attach", id: `attach:${target}`, target })
    const chat = useChatStore(target)
    // A session opened just now names its conversations once it is loaded.
    const loaded = watch(
      () => chat._instanceGraphId,
      (id) => {
        if (!id) return
        chat.openTab(item.tab || tabKeyFor(item.who, chat._rootSourceName))
        loaded.stop()
      },
      { flush: "post" },
    )
    if (chat._instanceGraphId) {
      chat.openTab(item.tab || tabKeyFor(item.who, chat._rootSourceName))
      loaded.stop()
    }
  }

  return { open, led, items, finished, sessionName, answer, show, stop: subscribeAttention(read) }
}

/** What waits for the user in any session, shared by the pill, the sheet, the Lab and the session. */
export function useWaiting() {
  if (!shared) {
    scope = effectScope(true)
    shared = scope.run(create)
  }
  return shared
}

export function _resetWaitingForTests() {
  shared?.stop()
  scope?.stop()
  scope = shared = null
}
