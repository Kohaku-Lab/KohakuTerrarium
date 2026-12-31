/**
 * The v2 session context: one object the shell provides and every v2
 * component injects — the instance, its scoped chat store, the active
 * session tab, the open floating widget and the side view.
 *
 * - `openWidget(id)` / `closeWidget()`: one floating widget at a time; the
 *   pinned one is shown already.
 * - `openSide(kind, payload)` / `closeSide()`: the side view beside the
 *   chat column (opening one closes the floating widget and shows
 *   the Chat tab);
 *   `pinWidget(id)` puts a widget there for good, in every session on this
 *   device: another side view stands before it until it closes, and closing
 *   the widget itself unpins it.
 * - `setTab(id)`: switches session tab; per-session, remembered locally.
 *   Phones have no Workspace tab: picking it there is ignored. `showOnce(work)`
 *   opens one without remembering it.
 * - `arrangement()`: what the session shows now, for `arrange(it)`, which shows it again,
 *   also in another shell of the same session.
 * - `showConversation(tabKey)`: opens a conversation of the session in its chat.
 * - `leaveConversation(tabKey)`: the first of the other conversations takes its place on screen.
 * - `debugView`: the view the Debug tab shows (events, logs, prompt, trace).
 * - `openSettings(section, { kind })`: the Settings tab on one of its sections, for the
 *   creature of the active conversation (`settingsRequest` counts these), and with `kind`
 *   on that list of its modules.
 * - `stop()`: asks whether to stop the session.
 * - `openAdd(kind, { channel })` / `closeAdd()`: the "Add to session" dialog,
 *   opened on one of its kinds (creature, inline, terrarium, channel); a new
 *   creature joins `channel`.
 * - On a `phone` the chat stays and everything else lies over it in `layers`
 *   (see `touch/model/layers.js`): `setTab`, `openSide`, `openWidget` and
 *   `openSheet(kind, payload)` (inside, model, agent, members) add one, `closeSheet()`
 *   closes the sheets, `backSheet()` and `closeSide()` go back one, and the
 *   Chat tab clears them all. Nothing of it is remembered.
 * - `refresh()`: reloads the shown instance after a mutation.
 * - `sole`: the key of the only conversation shown, where the page around it is about one
 *   creature, else "". What such a page has no room for, `elsewhere(way, args)` opens.
 * - `focused`: whether the shell takes keyboard shortcuts such as Esc.
 * - `viewing`: the file open beside the chat, which messages tell of (see
 *   `files/reference/viewing.js`), with what a creature may show here in another
 *   way (`chat/widgets/view/views.js`).
 * - `undo`: which file changes are taken back, and taking them back (`changes/undo.js`).
 * - `openHere(payload)`: a shown Workspace opens a file named in its chat itself;
 *   null elsewhere. It answers whether it did; `payload` as for `openSide("file")`.
 * - `column`: chat-column state that outlives one mounted column (Chat and
 *   Workspace each mount their own): the attachments of the open conversation,
 *   per-conversation scroll offsets (kept with the chat store, so they also survive the shell
 *   remounting on a session switch) and the shown column's `actions`
 *   ({compact, clear, insert(text), focus, toEnd, composer}) for what lies over it.
 * - `secondColumn`: the same for the conversation beside the active one;
 *   `secondFocused` says whether that one was used last (Esc stops its turn).
 */

import { computed, inject, provide, ref, shallowRef } from "vue"

import { agentAPI, terrariumAPI } from "@/platform/api/api"
import { besideEditor } from "@/platform/hosts/besideEditor"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { scopeOfStoreId } from "@/platform/scope/useScope"
import { markDirectOpen } from "@/state/settings/settingsNav"
import { useClusterStore } from "@/state/machines/cluster"
import { chatViewState } from "@/features/chat/transcript/chatRenderWindow"
import { windowSaid } from "@/features/chat/widgets/view/views"
import { canBecomeTwo } from "@/features/budding/asked"
import { becomeTwoIn } from "@/features/budding/becomeTwo"
import { askForLook, hasLook } from "@/features/looks/choose/asked"
import { provideLookByName } from "@/features/looks/figure/lookByName"
import { useRoomsStore } from "@/state/rooms/rooms"
import { registerUnsaved } from "@/platform/pageVersion/unsavedWork"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

import { createUndo } from "./changes/undo"
import { composerFiles, followEarlyFiles, hasComposerFiles } from "./composerFiles"
import { openInEditor } from "./editor/openInEditor"
import { createViewing } from "@/features/files/reference/viewing"
import { pinnedSide, setPinnedWindow } from "./pinnedWindow"
import { visibleChannels } from "@/state/sessions/members/sessionChannels"
import { SESSION_TABS, sessionTabs } from "./sessionModel"
import { conversationOptions } from "@/state/sessions/members/creatures"
import { createLayers } from "@/features/session/touch/model/layers"

const KEY = Symbol("kt-session-v2")

export function createSessionV2({
  instance,
  instanceId,
  chat,
  focused = ref(true),
  refresh = null,
  phone = ref(false),
  stop = () => {},
  sole = ref(""),
  elsewhere = null,
}) {
  const tabKey = () => `kt.v2.tab.${instanceId.value}`
  const stored = readLocalPref(tabKey())
  const chosen = ref(!elsewhere && SESSION_TABS.some((s) => s.id === stored) ? stored : "chat")
  /** Whether `way` leads out of this page, which opens it there. */
  const leaves = (way, ...args) => !!elsewhere && !phone.value && (elsewhere(way, args), true)
  const over = createLayers()
  const tab = computed(() => (phone.value ? over.tab.value : chosen.value))
  const floating = ref(null)
  const beside = shallowRef(null)
  const widget = computed(() => (phone.value ? over.widget.value : floating.value))
  const side = computed(() => (phone.value ? over.side.value : beside.value || pinnedSide.value))
  const showsPinned = (id) => side.value === pinnedSide.value && pinnedSide.value?.payload.id === id
  const addKind = ref(null)
  const addChannel = ref("")
  const debugView = ref("events")
  const settingsSection = ref("")
  const settingsRequest = ref(0)
  const settingsKind = shallowRef(null)
  const column = {
    attachments: composerFiles(chat, () => chat.activeTab),
    scrollPositions: chatViewState(chat).scrollPositions,
    actions: shallowRef(null),
  }
  const secondColumn = {
    attachments: composerFiles(chat, () => chat.secondTab),
    scrollPositions: column.scrollPositions,
    actions: shallowRef(null),
  }
  const secondFocused = ref(false)
  const openFile = createViewing({ instance, chat })
  const viewing = {
    ...openFile,
    said(tab) {
      const window = windowSaid(scopeOfStoreId(chat.$id))
      return { ...openFile.said(tab), ...(window ? { window } : {}) }
    },
  }
  const sessionId = computed(
    () => instance.value?.graph_id || instance.value?.id || instanceId.value,
  )
  // What an agent outside KT writes to the user counts as unread elsewhere.
  watch(
    () =>
      conversationOptions(instance.value, chat._rootSourceName)
        .filter((one) => one.guest)
        .map((one) => one.key),
    (keys) => (chat.guestTabs = keys),
    { immediate: true },
  )
  const undo = createUndo({ instance, chat, sessionId })
  const openHere = shallowRef(null)
  registerUnsaved("attachments", () => hasComposerFiles(chat))
  followEarlyFiles(chat)

  function retargetSide(payload) {
    if (phone.value) over.retargetSide(payload)
    else beside.value = { ...beside.value, payload }
  }
  // A channel seen beside the chat may get another name in any window.
  watch(
    () => instance.value?.channels,
    (channels) => {
      const key = side.value?.kind === "peek" ? side.value.payload.key : ""
      if (!key.startsWith("ch:") || channels?.some((one) => `ch:${one.name}` === key)) return
      const now = channels?.find((one) => one.former_names?.includes(key.slice(3)))
      if (now) retargetSide({ ...side.value.payload, key: `ch:${now.name}` })
    },
  )

  let remembers = true
  /** Do `work`, which opens something, without keeping the tab for the next time. */
  function showOnce(work) {
    remembers = false
    try {
      work()
    } finally {
      remembers = true
    }
  }

  function setTab(id) {
    if (!sessionTabs(phone.value).some((s) => s.id === id)) return
    if (phone.value) {
      if (id === "chat") over.clear()
      else over.openTab(id)
      return
    }
    if (id !== "chat" && leaves("setTab", id)) return
    chosen.value = id
    if (remembers) writeLocalPref(tabKey(), id)
  }

  const arranged = { chosen, beside, floating, debugView, layers: over.layers }
  const arrangement = () =>
    Object.fromEntries(Object.entries(arranged).map(([name, part]) => [name, part.value]))
  function arrange(shown) {
    for (const [name, part] of Object.entries(arranged)) part.value = shown[name]
  }

  function showSide(kind, payload) {
    if (phone.value) return over.openSide(kind, payload)
    floating.value = null
    beside.value = kind === "widget" ? null : { kind, payload }
    if (kind === "widget") setPinnedWindow(payload.id)
    if (tab.value !== "chat") setTab("chat")
  }

  return {
    instance,
    instanceId,
    chat,
    focused,
    sole,
    phone,
    layers: over.layers,
    sessionId,
    canRenameChannel(channel) {
      const current = instance.value
      const home = current?.home_node
      const homes = [home, ...(current?.creatures || []).map((c) => c.home_node || home)]
      return (
        !!current &&
        current.state !== "paused" &&
        current.is_live !== false &&
        homes.some(useClusterStore().isThere) &&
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
        retargetSide({ ...side.value.payload, key: `ch:${canonical}` })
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
    canChangeLook(creature) {
      return hasLook(creature) && this.canRenameCreature(creature)
    },
    /** Lets the user choose another look for a creature. */
    changeLook: (creature) => askForLook(sessionId.value, creature),
    canBecomeTwo(creature) {
      return canBecomeTwo(creature) && this.canRenameCreature(creature)
    },
    /** Asks how a creature shall become two; `place`, `{turn, branch, answer}`, is what the second one knows last. */
    becomeTwo(creature, place) {
      becomeTwoIn(this, creature, place)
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
    viewing,
    undo,
    openHere,
    debugView,
    settingsSection,
    settingsRequest,
    settingsKind,
    setTab,
    showOnce,
    arrangement,
    arrange,
    showConversation(tabKey) {
      if (elsewhere && tabKey !== sole.value) elsewhere("showConversation", [tabKey])
      else chat.openTab(tabKey)
    },
    leaveConversation(tabKey) {
      if (chat.secondTab === tabKey) chat.closeSecondTab()
      if (chat.activeTab !== tabKey) return
      const others = conversationOptions(instance.value, chat._rootSourceName)
      const next = others.find((one) => one.key !== tabKey)
      if (next) chat.openTab(next.key)
    },
    stop,
    openSettings(section, { kind = "" } = {}) {
      if (leaves("openSettings", section, { kind })) return
      settingsKind.value = kind ? { kind } : null
      settingsSection.value = section
      settingsRequest.value += 1
      if (phone.value) markDirectOpen()
      setTab("settings")
    },
    openWidget(id) {
      if (phone.value) over.openSheet("widget", { id })
      else if (!showsPinned(id)) floating.value = floating.value === id ? null : id
    },
    /** Close the floating widget; on a phone it stays under what it opened. */
    closeWidget() {
      floating.value = null
    },
    openSide(kind, payload = {}) {
      if (kind !== "file" || !besideEditor()) return showSide(kind, payload)
      // A file VS Code cannot show is shown here.
      void openInEditor({ instance, chat }, payload).then(
        (opened) => opened || showSide(kind, payload),
      )
    },
    closeSide() {
      if (phone.value) over.leavePage()
      else if (beside.value) beside.value = null
      else setPinnedWindow("")
    },
    pinWidget: (id) => showSide("widget", { id }),
    sheet: over.sheet,
    sheetDepth: over.depth,
    openSheet: over.openSheet,
    closeSheet: () => over.leaveSheet({ all: true }),
    backSheet: () => over.leaveSheet(),
    addKind,
    addChannel,
    openAdd(kind = "creature", { channel = "" } = {}) {
      if (leaves("openAdd", kind, { channel })) return
      addChannel.value = channel
      addKind.value = kind
    },
    closeAdd() {
      addKind.value = null
    },
  }
}

export function provideSessionV2(ctx) {
  provide(KEY, ctx)
  const creatures = () => ctx.instance.value?.creatures || []
  const rooms = useRoomsStore()
  provideLookByName(
    (name) => [...creatures(), ...rooms.outside].find((one) => one.name === name)?.look || "",
  )
  return ctx
}

/** The session around a component that may also stand outside one, or null. */
export const findSessionV2 = () => inject(KEY, null)

export function useSessionV2() {
  const ctx = inject(KEY, null)
  if (!ctx) throw new Error("useSessionV2() used outside the v2 session shell")
  return ctx
}
