/**
 * The v2 session context: one object the shell provides and every v2
 * component injects — the instance, its scoped chat store, the active
 * session tab, the open floating widget and the side view.
 *
 * - `openWidget(id)` / `closeWidget()`: one floating widget at a time.
 * - `openSide(kind, payload)` / `closeSide()`: the side view beside the
 *   chat column (opening one closes the floating widget and, off `phone`,
 *   shows the Chat tab; phones show it full screen over any tab);
 *   `pinWidget(id)` moves the open widget there.
 * - `setTab(id)`: switches session tab; per-session, remembered locally.
 *   Phones have no Workspace tab: picking it there is ignored, and a
 *   remembered Workspace shows Chat until the screen is wide again.
 * - `debugView`: the view the Debug tab shows (events, logs, prompt, trace).
 * - `openAdd(kind)` / `closeAdd()`: the "Add to session" dialog, opened on
 *   one of its kinds (creature, inline, terrarium, channel).
 * - `openSheet(kind, payload)` / `closeSheet()`: the one phone bottom sheet
 *   (conversations, menu, model, agent), `sheet` holding {kind, payload}.
 * - `refresh()`: reloads the shown instance after a mutation.
 * - `focused`: whether the shell takes keyboard shortcuts such as Esc.
 * - `column`: chat-column state that outlives one mounted column (Chat and
 *   Workspace each mount their own): composer attachments, per-conversation
 *   scroll offsets (kept with the chat store, so they also survive the shell
 *   remounting on a session switch) and the shown column's `actions`
 *   ({compact, clear}) for the phone session menu.
 * - `secondColumn`: the same for the conversation beside the active one;
 *   `secondFocused` says whether that one was used last (Esc stops its turn).
 */

import { computed, inject, provide, ref, shallowRef, watch } from "vue"

import { agentAPI, terrariumAPI } from "@/utils/api"
import { getRuntimeScope } from "@/stores/runtimeScope"
import { chatViewState } from "@/components/chat/chatRenderWindow"
import { registerUnsaved } from "@/utils/pageVersion/unsavedWork"
import { readLocalPref, writeLocalPref } from "@/utils/uiPrefs"

import { visibleChannels } from "./sessionChannels"
import { SESSION_TABS, sessionTabs } from "./sessionModel"

const KEY = Symbol("kt-session-v2")

export function createSessionV2({
  instance,
  instanceId,
  chat,
  focused = ref(true),
  refresh = null,
  phone = ref(false),
}) {
  const tabKey = () => `kt.v2.tab.${instanceId.value}`
  const stored = readLocalPref(tabKey())
  const chosen = ref(SESSION_TABS.some((s) => s.id === stored) ? stored : "chat")
  // A desktop-only pick (Workspace) shows Chat on a phone and comes back on a wider screen.
  const tab = computed(() =>
    sessionTabs(phone.value).some((s) => s.id === chosen.value) ? chosen.value : "chat",
  )
  const widget = ref(null)
  const side = shallowRef(null)
  const addKind = ref(null)
  const sheet = shallowRef(null)
  const debugView = ref("events")
  const column = {
    attachments: shallowRef([]),
    scrollPositions: chatViewState(chat).scrollPositions,
    actions: shallowRef(null),
  }
  const secondColumn = {
    attachments: shallowRef([]),
    scrollPositions: column.scrollPositions,
    actions: shallowRef(null),
  }
  const secondFocused = ref(false)
  registerUnsaved(
    "attachments",
    () => column.attachments.value.length + secondColumn.attachments.value.length > 0,
  )
  // Attachments go along when the two conversations change places.
  watch(
    () => [chat.activeTab, chat.secondTab],
    ([active, second], [wasActive, wasSecond]) => {
      if (!active || !second || active !== wasSecond || second !== wasActive) return
      const kept = column.attachments.value
      column.attachments.value = secondColumn.attachments.value
      secondColumn.attachments.value = kept
    },
  )

  function setTab(id) {
    if (!sessionTabs(phone.value).some((s) => s.id === id)) return
    chosen.value = id
    writeLocalPref(tabKey(), id)
  }

  return {
    instance,
    instanceId,
    chat,
    focused,
    sessionId: computed(() => instance.value?.graph_id || instance.value?.id || instanceId.value),
    canRenameChannel(channel) {
      const current = instance.value
      const local = !current?.home_node || current.home_node === "_host"
      return (
        !!current &&
        current.state !== "paused" &&
        current.is_live !== false &&
        local &&
        (current.creatures || []).every((c) => !c.home_node || c.home_node === "_host") &&
        visibleChannels(current).some((c) => c.name === channel?.name)
      )
    },
    async renameChannel(channel, name) {
      const current = instance.value
      const scope = getRuntimeScope()
      const viewId = instanceId.value
      if (!this.canRenameChannel(channel)) return false
      const oldName = channel.name
      const sid = current.graph_id || current.id || instanceId.value
      const result = await terrariumAPI.renameChannel(sid, oldName, name)
      if (
        scope !== getRuntimeScope() ||
        viewId !== instanceId.value ||
        sid !== (instance.value?.graph_id || instance.value?.id || instanceId.value)
      )
        return false
      const latest = instance.value
      const canonical = result?.name || name
      chat.retarget(`ch:${oldName}`, `ch:${canonical}`)
      for (const row of latest.channels || []) if (row.name === oldName) row.name = canonical
      for (const creature of latest.creatures || []) {
        for (const field of ["listen_channels", "send_channels"]) {
          if (creature[field])
            creature[field] = creature[field].map((value) =>
              value === oldName ? canonical : value,
            )
        }
      }
      if (side.value?.kind === "peek" && side.value.payload.key === `ch:${oldName}`)
        side.value = { ...side.value, payload: { ...side.value.payload, key: `ch:${canonical}` } }
      await this.refresh()
      return true
    },
    canRenameCreature(creature) {
      const current = instance.value
      return (
        !!current &&
        current.state !== "paused" &&
        current.is_live !== false &&
        !!(creature?.creature_id || creature?.id || (current.type === "creature" && current.id))
      )
    },
    async renameCreature(creature, name) {
      const current = instance.value
      const scope = getRuntimeScope()
      const viewId = instanceId.value
      if (!current || current.state === "paused" || current.is_live === false) return false
      const oldName = creature.name
      const id = creature.creature_id || creature.id
      const sid = current.graph_id || current.id || instanceId.value
      const result =
        current.type === "creature"
          ? await agentAPI.rename(id || current.id, name)
          : await agentAPI.renameWithin(sid, id, name)
      if (
        scope !== getRuntimeScope() ||
        viewId !== instanceId.value ||
        sid !== (instance.value?.graph_id || instance.value?.id || instanceId.value)
      )
        return false
      const latest = instance.value
      const canonical = result?.name || name
      chat.retarget(oldName, canonical)
      for (const row of latest.creatures || []) {
        if (row === creature || (id && (row.creature_id || row.id) === id)) row.name = canonical
      }
      if (latest.root_name === oldName) latest.root_name = canonical
      if (latest.root?.name === oldName) latest.root.name = canonical
      await this.refresh()
      return true
    },
    /** Reload the shown instance after a mutation; failures are swallowed (the poll retries). */
    async refresh() {
      try {
        await refresh?.()
      } catch {
        /* the shell's own poll retries */
      }
    },
    tab,
    widget,
    side,
    column,
    secondColumn,
    secondFocused,
    debugView,
    setTab,
    openWidget(id) {
      sheet.value = null
      widget.value = widget.value === id ? null : id
    },
    closeWidget() {
      widget.value = null
    },
    openSide(kind, payload = {}) {
      widget.value = null
      sheet.value = null
      side.value = { kind, payload }
      if (!phone.value && tab.value !== "chat") setTab("chat")
    },
    closeSide() {
      side.value = null
    },
    pinWidget(id) {
      widget.value = null
      side.value = { kind: "widget", payload: { id } }
    },
    sheet,
    openSheet(kind, payload = {}) {
      sheet.value = { kind, payload }
    },
    closeSheet() {
      sheet.value = null
    },
    addKind,
    openAdd(kind = "creature") {
      sheet.value = null
      addKind.value = kind
    },
    closeAdd() {
      addKind.value = null
    },
  }
}

export function provideSessionV2(ctx) {
  provide(KEY, ctx)
  return ctx
}

export function useSessionV2() {
  const ctx = inject(KEY, null)
  if (!ctx) throw new Error("useSessionV2() used outside the v2 session shell")
  return ctx
}
