/**
 * The canvas of one session view, shared by the shell, the side view, the dock
 * and the phone pages: which entries it lists, which one is open, and how it
 * is opened.
 */

import { computed, inject, nextTick, onBeforeUnmount, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { providePearlHost } from "@/features/canvas/cards/pearlHost"
import { blockPearl } from "@/features/canvas/cards/blockPearl"
import { provideCodePin } from "@/features/markdown/code/codePin"
import { findWidgetMessage, makeWidgetHost } from "@/features/chat/widgets/widgetHost"
import { canvasEntries } from "@/features/session/model/canvas/canvasEntries"
import { CANVAS, provideCanvas } from "@/features/session/model/canvas/canvasKey"
import { creatureNameFor, tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { createPageErrors } from "@/features/canvas/store/pageErrors"
import { useCanvasStore } from "@/features/canvas/store/canvas"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { draftKey, localKey, pearlKey, usePearlStore } from "@/features/canvas/store/pearls"
import { useWantedPearl } from "@/features/canvas/store/wantedPearl"
import { pearlTab } from "@/state/tabs/pearlTab"
import { provideConversationFiles } from "@/features/session/model/canvas/conversationFiles"
import { useTabsStore } from "@/state/tabs/tabs"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

const RELOAD_DELAY_MS = 120
// So long the lists wait at most for the conversation.
const LONGEST_READ_MS = 2000

/** Provide the canvas of `ctx`; while `phone` is true a new pearl does not open it. */
export function provideSessionCanvas(ctx, { phone }) {
  const pearls = usePearlStore()
  const locals = useCanvasStore()
  const creatureOf = (tab) =>
    creatureNameFor(tab || ctx.chat.activeTab || "", ctx.chat._rootSourceName)
  const tabOf = (creature) => tabKeyFor(creature, ctx.chat._rootSourceName)

  const { t } = useI18n()

  /** What the creatures of the session write now, `[{creature, draft}]`. */
  const drafts = computed(() =>
    (ctx.instance.value?.creatures || [])
      .map(({ name }) => ({ creature: name, draft: ctx.chat.toolDraftForTab?.(tabOf(name)) }))
      .filter((one) => one.creature && one.draft),
  )
  const entries = computed(() =>
    canvasEntries({
      drafts: drafts.value,
      untitled: t("pearl.untitled"),
      pearls: pearls.pearls,
      deleted: pearls.deleted,
      locals: locals.artifacts,
      recorded: pearls.recorded(creatureOf()),
      widget: (id) => findWidgetMessage(ctx.chat, id)?.message || null,
    }),
  )
  const active = computed(
    () => entries.value.find((entry) => entry.key === pearls.activeKey) || entries.value[0] || null,
  )
  const version = computed(() => {
    const entry = active.value
    if (!entry?.pearl) return null
    const wanted = entry.key === pearls.activeKey ? pearls.activeVersion : ""
    return pearls.versionOf(entry.pearl, wanted)
  })

  /** Choose the entry and version to look at; the newest version is followed as it changes. */
  function select(key, versionId = "") {
    const pearl = pearls.pearls.find((item) => item.key === key)
    const follow = !pearl || pearls.versionOf(pearl, versionId) === pearl.latest
    pearls.select(key, follow ? "" : versionId)
  }

  function show(key, versionId = "") {
    select(key, versionId)
    if (ctx.side.value?.kind !== "canvas" || ctx.tab.value !== "chat") ctx.openSide("canvas")
  }

  function showWidget(widgetId) {
    const pearl = pearls.pearls.find((item) => item.pearl_id === widgetId)
    show(pearl ? pearl.key : localKey(`widget:${widgetId}`))
  }

  /** Whether the session takes messages and changes. */
  const isLive = computed(() => {
    const session = ctx.instance.value
    return !!session && session.state !== "paused" && session.is_live !== false
  })

  /** Whether an earlier version of `pearl` can be made the newest one now. */
  function canRestore(pearl) {
    return isLive.value && !ctx.chat._browsedBranchByTab?.[tabOf(pearl.creature)]
  }

  /**
   * Show a code block of the conversation used last. Its creature's session keeps it
   * as a pearl; without one, or while that fails, it is on the canvas of this page only.
   */
  async function keepBlock(block) {
    const creature = creatureOf(ctx.secondFocused.value ? ctx.chat.secondTab : "")
    const titles = pearls.pearls.filter((one) => one.creature === creature).map((one) => one.title)
    const pearl = pearls.recorded(creature) && blockPearl(block, titles)
    if (!pearl) return void locals.pinBlock(block)
    try {
      show(await pearls.make(creature, pearl))
    } catch {
      locals.pinBlock(block)
    }
  }

  const reporter = createPageErrors()
  onBeforeUnmount(reporter.flush)

  /** The script errors of a page whose latest version, `versionId()`, runs on the canvas. */
  function errorsOf({ scope, pearl_id }, versionId) {
    return reporter.of(pearl_id, () => {
      const id = versionId()
      return id && isLive.value ? { scope, versionId: id, document: id } : null
    })
  }

  /** The same for a page drawn in the conversation `tab()`, with the text `digest()`. */
  function chatErrorsOf(tab, pearlId, digest) {
    return reporter.of(pearlId, () => {
      const creature = creatureOf(tab())
      if (!pearls.recorded(creature) || !canRestore({ creature })) return null
      const { session, creature: id } = pearls.lists[creature]
      return { scope: { session, creature: id }, versionId: "latest", document: digest() }
    })
  }

  const settled = ref(false)
  /** The page of `pearl` alone, which goes on without this session. */
  async function openAlone({ scope, pearl_id: pearl, title }) {
    try {
      useTabsStore().openTab(pearlTab({ ...(await pearlsAPI.savedAs(scope)), pearl, title }))
    } catch (error) {
      ElMessage.error(
        t("pearl.loadFailed", { error: error.response?.data?.detail || error.message }),
      )
    }
  }

  const canvas = {
    ctx,
    alone: null,
    openAlone,
    phone,
    pearls,
    locals,
    entries,
    active,
    version,
    settled,
    select,
    show,
    showWidget,
    isLive,
    canRestore,
    errorsOf,
    tabOf,
    awayFrom: (pearl) => ctx.chat.machineAwayAt?.(tabOf(pearl.creature)) || "",
    /** How the page `pearl` reaches its creature. */
    pageHost: (pearl, extra) =>
      makeWidgetHost({
        store: ctx.chat,
        tab: () => tabOf(pearl.creature),
        eventId: pearl.pearl_id,
        extra,
      }),
    /** `{state, awaiting}` of the page as the conversation has it, or null. */
    pageState(pearl) {
      const { message } = findWidgetMessage(ctx.chat, pearl.pearl_id, tabOf(pearl.creature)) || {}
      if (!message) return null
      return { state: message.state, awaiting: message.awaiting === true && !message.closed }
    },
    /** Links and pictures below the calling component lead to the files the creature of `pearl()` sees. */
    provideFiles: (pearl) =>
      provideConversationFiles(ctx, () => tabOf(pearl().creature), { inSide: true }),
  }
  provideCanvas(canvas)
  provideCodePin(keepBlock)
  providePearlHost({
    store: pearls,
    creatureOf,
    errorsOf: chatErrorsOf,
    draftKey: (creature) =>
      drafts.value.some((one) => one.creature === creature) ? draftKey(creature) : "",
    isShown: (key) => ctx.side.value?.kind === "canvas" && active.value?.key === key,
    show,
    open: (creature, pearlId, versionId) => show(pearlKey(creature, pearlId), versionId),
    canReturn: (creature, pearlId) =>
      canRestore({ creature }) &&
      !canvas.awayFrom({ creature }) &&
      pearls.isReturnable(creature, pearlId),
    bringBack: (creature, pearlId) =>
      pearls
        .bringBack(creature, pearlId)
        .catch((error) =>
          ElMessage.error(t("pearl.restoreFailed", { error: apiErrorDetail(error) })),
        ),
  })
  openWhenFirst(ctx, canvas, loadPearls(ctx, pearls, tabOf), phone)
  showNew(ctx, canvas, phone, creatureOf)
  showWanted(ctx, canvas)
  followDrafts(canvas, drafts, ctx.chat)
  watch(
    () => locals.lastPinned,
    (pinned) => {
      if (!pinned) return
      const widgetId = /^widget:(.*)$/s.exec(pinned.sourceId)?.[1]
      if (widgetId) showWidget(widgetId)
      else show(localKey(pinned.sourceId))
    },
  )
  return canvas
}

export function useSessionCanvas() {
  const canvas = inject(CANVAS, null)
  if (!canvas) throw new Error("useSessionCanvas() used outside the v2 session shell")
  return canvas
}

/** Keep the lists current; returns whether every creature's list was read once. */
function loadPearls(ctx, pearls, tabOf) {
  let timer = null
  const seen = new Map()
  const changed = new Set()
  // The conversation comes first, and what it shows can change the lists.
  const reading = () => ctx.chat._historyLoaded === false
  const creatures = computed(() =>
    (ctx.instance.value?.creatures || [])
      .filter((creature) => creature?.name)
      .map((creature) => ({ name: creature.name, id: creature.creature_id || creature.name })),
  )

  function stamp({ name, id }) {
    const revision = ctx.chat.pearlRevisionByTab?.[tabOf(name)] || 0
    // A machine that was away may bring pearls along.
    const away = ctx.chat.machineAwayAt?.(tabOf(name)) || ""
    return JSON.stringify([ctx.sessionId.value, id, revision, away])
  }

  function browsed(name) {
    const tab = tabOf(name)
    return ctx.chat._browsedBranchByTab?.[tab] ? ctx.chat.branchViewByTab?.[tab] : null
  }

  /** Load what changed: one request for several creatures, but for a browsed branch its own. */
  function load() {
    clearTimeout(timer)
    timer = null
    const session = ctx.sessionId.value
    const due = creatures.value.filter(({ name }) => changed.has(name))
    changed.clear()
    const plain = due.filter(({ name }) => !browsed(name))
    if (plain.length > 1) pearls.loadSession(session, plain)
    for (const { name, id } of plain.length > 1 ? due.filter((one) => !plain.includes(one)) : due)
      pearls.load(name, { session, creature: id }, browsed(name))
  }

  watch(
    () => creatures.value.map((creature) => [creature, stamp(creature)]),
    (rows) => {
      const names = rows.map(([creature]) => creature.name)
      for (const [{ id, name }] of rows) {
        const [before, kept] = [...seen].find(([, one]) => one.id === id) || []
        if (!before || before === name || seen.has(name) || names.includes(before)) continue
        pearls.renameCreature(before, name)
        seen.delete(before)
        seen.set(name, kept)
      }
      pearls.keepOnly(names)
      for (const name of seen.keys()) if (!names.includes(name)) seen.delete(name)
      let isNew = false
      for (const [creature, now] of rows) {
        const before = seen.get(creature.name)
        if (before?.stamp === now) continue
        if (before && before.id !== creature.id) pearls.forget(creature.name)
        seen.set(creature.name, { id: creature.id, stamp: now })
        changed.add(creature.name)
        if (before?.id !== creature.id) isNew = true
      }
      if (isNew && !reading()) load()
      else if (isNew) timer ??= setTimeout(load, LONGEST_READ_MS)
      else if (changed.size && !timer) timer = setTimeout(load, RELOAD_DELAY_MS)
    },
    { immediate: true },
  )
  watch(reading, (still) => still || !changed.size || load())
  onBeforeUnmount(() => clearTimeout(timer))
  return computed(
    () => creatures.value.length > 0 && creatures.value.every(({ name }) => pearls.lists[name]),
  )
}

/** Go on with the pearl a draft became, once the list has it. */
function followDrafts({ pearls, select }, drafts, chat) {
  watch(
    () =>
      drafts.value.filter(({ creature, draft }) => {
        const pearl = draft.versionId && pearls.find(creature, draft.pearlId)
        return pearl && pearl.versions.some((version) => version.ids.includes(draft.versionId))
      }),
    (kept) => {
      for (const { creature, draft } of kept) {
        if (pearls.activeKey === draftKey(creature)) select(pearlKey(creature, draft.pearlId))
        chat.dropToolDraft(tabKeyFor(creature, chat._rootSourceName))
      }
    },
  )
}

/** Show the pearl that somewhere else was chosen to be seen in this session. */
function showWanted(ctx, canvas) {
  const wanted = useWantedPearl()
  watch(
    () => canvas.settled.value && wanted.bySession[ctx.sessionId.value],
    (wish) => {
      if (!wish) return
      wanted.want(ctx.sessionId.value, null)
      const found = canvas.pearls.pearls.filter((pearl) => pearl.pearl_id === wish.pearlId)
      const pearl = found.find((one) => one.creature === wish.creature) || found[0]
      if (pearl) canvas.show(pearl.key)
    },
    { immediate: true },
  )
}

/**
 * Show a pearl that a creature on view, or of a team whose channel is open, just made, but on a phone, over a side view that is
 * neither the canvas nor a file, or while the user changes the open pearl.
 */
function showNew(ctx, { pearls, settled, show }, phone, creatureOf) {
  // Creature name -> the keys of all pearls it had so far.
  const known = new Map()
  // One made while the lists are read the first time is new although they have it.
  const wasHeard = ({ versions }) =>
    versions[0]?.ids.some((id) => ctx.chat.pearlVersionsHeard?.[id])
  const mayCover = () => {
    const kind = ctx.side.value?.kind
    // What a creature is writing becomes its pearl by itself.
    if (kind === "canvas")
      return !pearls.drafts[pearls.activeKey] && !pearls.activeKey.startsWith("draft:")
    return !kind || kind === "widget" || kind === "file"
  }
  watch(
    () => [settled.value, Object.keys(pearls.lists), pearls.pearls],
    ([isSettled, names, all]) => {
      const fresh = all.filter((pearl) => {
        const had = known.get(pearl.creature)
        return had ? !had.has(pearl.key) : wasHeard(pearl)
      })
      for (const name of names) if (!known.has(name)) known.set(name, new Set())
      for (const pearl of all)
        if (isSettled || !fresh.includes(pearl)) known.get(pearl.creature)?.add(pearl.key)
      const { secondTab, activeTab, _browsedBranchByTab: browsed } = ctx.chat
      const onView = [creatureOf(), secondTab && creatureOf(secondTab)]
      const inChannel = [activeTab, secondTab].some((tab) => tab?.startsWith("ch:"))
      const made = fresh.findLast(
        ({ creature, latest, surface }) =>
          (inChannel || onView.includes(creature)) &&
          latest.made_by !== "user" &&
          surface !== "chat",
      )
      if (!isSettled || !made || phone.value || browsed?.[activeTab]) return
      if (ctx.tab.value === "chat" && mayCover()) show(made.key)
    },
    { immediate: true },
  )
}

/**
 * Open the canvas again when it was open before a reload, and for the first entry a
 * creature makes or begins, but nobody is taken to the chat for that; both only while the
 * side is free or has a pinned window, and never on a phone. When nothing came of what it began, close it again.
 */
function openWhenFirst(ctx, canvas, ready, phone) {
  const { pearls, entries, settled } = canvas
  let reopen = pearls.open
  let hadEntries = false
  let onlyDrafts = false
  const free = () => !ctx.side.value || ctx.side.value.kind === "widget"

  watch(
    () => ctx.side.value,
    (side) => {
      reopen = false
      pearls.setOpen(side?.kind === "canvas")
    },
  )
  watch(
    () => [
      ready.value && !!ctx.chat._historyLoaded,
      entries.value.length > 0,
      entries.value.some((entry) => !entry.draft),
    ],
    async ([loaded, has, kept]) => {
      if (!settled.value) {
        if (!loaded) return
        // The conversation is scanned a tick after its history lands.
        await nextTick()
        if (settled.value) return
        settled.value = true
        hadEntries = entries.value.length > 0
        onlyDrafts = hadEntries && entries.value.every((entry) => entry.draft)
        if (reopen && !phone.value && hadEntries && free()) {
          // A window opened meanwhile stays over the chat.
          const floating = ctx.widget?.value
          ctx.openSide("canvas")
          if (floating) ctx.openWidget(floating)
        }
        reopen = false
        return
      }
      if (!has) {
        hadEntries = false
        if (onlyDrafts && ctx.side.value?.kind === "canvas") ctx.closeSide()
        onlyDrafts = false
        return
      }
      onlyDrafts = !kept
      if (hadEntries) return
      hadEntries = true
      if (free() && !phone.value && ctx.tab.value === "chat") canvas.show(entries.value[0].key)
    },
    { immediate: true },
  )
}
