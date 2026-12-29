/**
 * The open channel of one chat column as its rows, composer and lists use it:
 * who is in it, the message being answered, going to a message and back, what
 * is new, and the actions of a message. In the chat with one creature it keeps the
 * message being answered and goes there and back. Rows without a room (a saved session,
 * a look at another conversation) only show what was written.
 */

import { computed, inject, provide, reactive, ref, shallowRef, watch } from "vue"

import { provideMentions } from "@/features/markdown/mentions"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { creatureOfTab, isCreatureBusy } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import {
  answeredApart,
  answerTo,
  channelOf,
  comingsAfter,
  copyableOf,
  findRow,
  isMine,
  laterReaders,
  machineOfSender,
  messageId,
  pageOfOutside,
  reaches,
  saidAt,
} from "@/features/chat/room/rows"
import { startsTurn } from "@/features/chat/message/answers"
import { GO_TO_ANSWERED } from "@/features/chat/message/messageActions"
import { answeredRow, isOtherVersion } from "@/features/chat/room/answering/answered"
import { useRoomMembers } from "@/features/chat/room/useRoomMembers"
import { useRoomReading } from "@/features/chat/room/useRoomReading"
import { useRoomsStore } from "@/state/rooms/rooms"
import { roomsAPI } from "@/state/rooms/roomsApi"
import { isPatient } from "@/features/questions/model"
import { useNotificationsStore } from "@/state/attention/notifications"
import { useTabsStore } from "@/state/tabs/tabs"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { copyText } from "@/platform/clipboard/clipboard"

const ROOM_KEY = Symbol("kt-room")
const FLASH_MS = 2200
const NAMES_WORKING = 3

export const useRoom = () => inject(ROOM_KEY, null)

/**
 * `tabKey` is the column's conversation; `touch` a ref: gestures and sheets instead of hover
 * and menus; `asksBy(name)` gives what a member asks the user, `leftBy(name)` what it asked and goes on without; `lands`: a message opened from another conversation is shown in this column.
 */
export function provideRoom({ ctx, tabKey, touch, asksBy, leftBy = () => [], lands = true }) {
  const { chat } = ctx
  const t = useV2T()
  const notes = useNotificationsStore()
  const channel = computed(() => channelOf(tabKey.value))
  const rows = computed(() => (channel.value && chat.messagesByTab?.[tabKey.value]) || [])
  const rowsHere = () => chat.messagesByTab?.[tabKey.value] || []
  const people = useRoomMembers(ctx, () => channel.value)

  // The composer and the viewport of the column, once they exist.
  let composer = null
  const viewport = shallowRef(null)

  // ── Names ────────────────────────────────────────────────────────
  const rooms = useRoomsStore()
  const creatures = computed(() => (ctx.instance.value?.creatures || []).map((c) => c.name))
  /** The Gems and Symbionts the user can name here, who are no members of the team. */
  const outside = computed(() =>
    rooms.outside.filter(({ name }) => !creatures.value.includes(name)),
  )
  /** Open the chat with a creature, or the page of one from outside: `id` is that of a sender. */
  function openCreature(name, id = outside.value.find((one) => one.name === name)?.id) {
    const page = pageOfOutside(id, name)
    if (page) useTabsStore().openTab(page)
    else ctx.showConversation(tabKeyFor(name, chat._rootSourceName))
  }
  provideMentions({
    names: () =>
      channel.value ? [...creatures.value, ...outside.value.map(({ name }) => name)] : [],
    me: () => t("room.you"),
    open: openCreature,
  })

  // ── Answering ────────────────────────────────────────────────────
  const answered = reactive({})
  // A row of a channel by conversation, or in the chat with a creature what is told of the message.
  const answering = {
    of: (tab) => answered[tab] || null,
    drop: (tab) => delete answered[tab],
    set: (tab, row) => (answered[tab] = row),
  }
  const replying = computed(() => answering.of(tabKey.value))
  function replyTo(row) {
    answering.set(tabKey.value, row)
    composer?.focus()
  }

  /** Send what a `<ui>` block of `row` says, as the user's answer to that message. */
  async function say(text, row) {
    try {
      await chat.send(text, { tab: tabKey.value, replyTo: messageId(row), beside: true })
      viewport.value?.followAfterSend()
    } catch (error) {
      notes.push({
        level: "error",
        title: t("room.notSent", { error: apiErrorDetail(error) }),
      })
    }
  }

  // ── Going to a message and back ──────────────────────────────────
  const flash = ref("")
  const pill = ref(null)
  let flashTimer = null
  let trip = 0
  // The row that led to the one on view.
  let led = null
  // The count when the conversation was opened.
  let opened = 0

  function light(row) {
    flash.value = messageId(row)
    clearTimeout(flashTimer)
    flashTimer = setTimeout(() => (flash.value = ""), FLASH_MS)
  }

  async function goTo(row) {
    await viewport.value.scrollToMessage(row.id)
    light(row)
  }

  /** Show the row that `find()` returns, reading older pages until it is there; `from` is the row that led to it. Returns it. */
  async function seek(find, { from, until, gone }) {
    const now = ++trip
    const tab = tabKey.value
    if (!find()) pill.value = { kind: "finding" }
    const row = await viewport.value.readBackTo(find, { until }).catch(() => null)
    if (trip !== now || tabKey.value !== tab) return
    if (!row) {
      pill.value = null
      notes.push({ title: t(gone) })
      return
    }
    led = from && { ...from }
    pill.value = from ? { kind: "back", from: from.id } : null
    await goTo(row)
    return row
  }

  /** Show message `id` of the channel. */
  const jumpTo = (id, from = null) =>
    seek(() => findRow(rows.value, id), { from, until: null, gone: "room.gone" })

  /** Show the message of a creature's chat that `said` tells of. */
  async function goToAnswered(said, from = null) {
    const find = () => answeredRow(rowsHere(), said, viewport.value.hasOlderHistory.value)
    const row = await seek(find, { from, until: reaches(said), gone: "room.answeredGone" })
    if (row && isOtherVersion(rowsHere(), row, said)) notes.push({ title: t("room.otherVersion") })
  }
  provide(GO_TO_ANSWERED, goToAnswered)

  function goBack() {
    const said = rowsHere()
    // One that was just sent gets another id once the server has written it down.
    const same = (row) =>
      row.role === led.role &&
      row.content === led.content &&
      [row.turnIndex, undefined, null].includes(led.turnIndex)
    const from = pill.value && (said.find((row) => row.id === led.id) || said.findLast(same))
    pill.value = null
    if (from) void goTo(from)
  }

  /** Show where the last turn of a creature's chat broke off: the line that says so, else what came last. */
  async function showBreak() {
    trip += 1
    pill.value = null
    const said = rowsHere()
    const turn = said.slice(said.findLastIndex(startsTurn) + 1)
    const row = turn.findLast((one) => one.note?.kind === "cut_off") || said.at(-1)
    if (!row) return
    if (row !== said.at(-1)) return goTo(row)
    // At the end the view follows again.
    viewport.value.followAfterSend()
    light(row)
  }

  /** Open channel `name` at message `id`. */
  function openMessage(name, id) {
    const tab = `ch:${name}`
    chat.landing = { tab, message: id }
    ctx.showConversation(tab)
  }

  /** Open the chat of creature `name` at the answer it wrote there to message `id`. */
  function openAnswer(name, id) {
    chat.landing = { tab: tabKeyFor(name, chat._rootSourceName), answerTo: id }
    openCreature(name)
  }

  // The column that shows the chat goes to that row once its history is there.
  watch(
    () => {
      const landing = lands ? chat.landing : null
      const here = landing?.tab === tabKey.value && chat.historyPageByTab?.[landing.tab]
      return here?.initialized ? landing : null
    },
    async (landing) => {
      if (!landing) return
      chat.landing = null
      const { tab, message, answerTo: asked, said } = landing
      if (!message && !asked && !said) return
      const now = ++trip
      const rowOf = (all) => {
        if (said) return saidAt(all, said, viewport.value.hasOlderHistory.value)
        return message ? findRow(all, message) : answerTo(all, asked)
      }
      const row = await viewport.value
        .openAt(() => rowOf(chat.messagesByTab[tab] || []), said && reaches(said))
        .catch(() => null)
      if (trip !== now) return
      if (!row) notes.push({ title: t(message ? "room.gone" : "room.answerGone") })
      else if (message) light(row)
    },
    { flush: "post" },
  )

  // ── What is new ──────────────────────────────────────────────────
  const { firstUnread } = useRoomReading({
    chat,
    tabKey,
    channel,
    rows,
    session: () => ctx.sessionId.value,
    viewport: () => viewport.value,
    taken: () => trip !== opened || chat.landing?.tab === tabKey.value,
  })
  // `{ row, anchor }`: the message whose actions are open, at `anchor` or as a sheet.
  const menu = ref(null)
  watch(
    tabKey,
    () => {
      pill.value = null
      menu.value = null
      opened = trip += 1
    },
    { immediate: true, flush: "sync" },
  )

  async function copy(row) {
    try {
      await copyText(copyableOf(row))
      notes.push({ level: "ok", title: t("room.copied"), timeoutMs: 1800 })
    } catch {
      notes.push({ level: "error", title: t("room.copyFailed") })
    }
  }

  // ── What was decided ─────────────────────────────────────────────
  const decisions = computed(() => rooms.decisionsOf(ctx.sessionId.value, channel.value))
  const decidedIds = computed(() => new Set(decisions.value.map((one) => one.message_id)))
  watch(
    () => {
      const state = rooms.stateOf(ctx.sessionId.value, channel.value)
      return [ctx.sessionId.value, channel.value, state?.decisions || 0, state?.decided_last || ""]
    },
    ([session, name, count]) => {
      if (name && (count || decisions.value.length)) void rooms.loadDecisions(session, name)
    },
    { immediate: true },
  )
  async function decide(row, decided) {
    try {
      await rooms.decide(ctx.sessionId.value, channel.value, messageId(row), decided)
    } catch (error) {
      notes.push({ level: "error", title: apiErrorDetail(error) })
    }
  }

  // ── Whom the user called from outside the team ────────────────────
  const called = computed(() => rooms.stateOf(ctx.sessionId.value, channel.value)?.called || [])
  const callsOf = (row) => called.value.filter((one) => one.message === messageId(row))

  // ── Who has not got a message yet ────────────────────────────────
  const waitsFor = computed(
    () => rooms.stateOf(ctx.sessionId.value, channel.value)?.waits_for || {},
  )

  // ── Who joined and left ──────────────────────────────────────────
  const comings = computed(() => {
    const known = (ctx.instance.value?.channels || []).find((c) => c.name === channel.value)
    const lines = known?.attendance || []
    const named = (line) => ({ ...line, name: chat.creatureNames?.[line.creature_id] || line.name })
    return comingsAfter(rows.value, lines.map(named))
  })

  // The first message from the computer of the server: only that one names it.
  const firstFromServer = computed(() => {
    const from = (row) => row.senderId && machineOfSender(ctx.instance.value, row.sender)
    return messageId(rows.value.find((row) => from(row) === "_host"))
  })

  // ── State under the last message ─────────────────────────────────
  /** What members of the room ask the user; each stands still until it has its answer. */
  const asks = computed(() =>
    channel.value
      ? people.members.value.flatMap(({ name }) => asksBy(name).filter((ask) => !isPatient(ask)))
      : [],
  )
  /** What members asked and go on without. */
  const left = computed(() =>
    channel.value ? people.members.value.flatMap(({ name }) => leftBy(name)) : [],
  )
  const isAtWork = (member) =>
    isCreatureBusy(chat, member.key) && !asks.value.some((ask) => ask.who === member.name)
  const atWork = computed(() => (channel.value ? people.members.value.filter(isAtWork) : []))
  const workingLine = computed(() => {
    const names = atWork.value.map((member) => member.name)
    if (!names.length) return ""
    const shown = names.slice(0, NAMES_WORKING).join(t("room.and"))
    const more = names.length - NAMES_WORKING
    return more > 0
      ? t("room.workingMore", { names: shown, n: more })
      : t("room.working", { names: shown })
  })
  async function stopTeam() {
    try {
      await rooms.stopTeam(ctx.sessionId.value, channel.value)
    } catch (error) {
      notes.push({ level: "error", title: apiErrorDetail(error) })
    }
  }
  // The user's last message when nobody in the channel takes it.
  const unheard = computed(() => {
    const last = rows.value.at(-1)
    if (!last || !isMine(last) || callsOf(last).length) return ""
    if (people.members.value.some((member) => member.listens)) return ""
    return messageId(last)
  })

  // ── Who reads a message later ────────────────────────────────────
  const later = computed(() => {
    if (!channel.value) return new Map()
    const waits = people.members.value.map((member) => ({
      member,
      waiting: chat.waitingByTab?.[member.key] || [],
    }))
    return laterReaders(rows.value, waits, channel.value)
  })
  async function letRead(channels, ids) {
    const session = ctx.sessionId.value
    try {
      await Promise.all([...new Set(channels)].map((name) => roomsAPI.readNow(session, name, ids)))
    } catch (error) {
      notes.push({ level: "error", title: apiErrorDetail(error) })
    }
  }
  const readNow = (members) =>
    letRead(
      [channel.value],
      members.map((member) => member.id),
    )
  /** The creature of this conversation reads now what waits for it in `channels`. */
  function readHere(channels) {
    const one = creatureOfTab(ctx.instance.value, tabKey.value, chat._rootSourceName)
    if (one) void letRead(channels, [one.creature_id || one.id || one.name])
  }

  const room = {
    ...people,
    channel,
    rows,
    touch,
    answering,
    replying,
    replyTo,
    dropReply: () => answering.drop(tabKey.value),
    say,
    flash,
    pill,
    jumpTo,
    goToAnswered,
    goBack,
    showBreak,
    firstUnread,
    menu,
    openMenu: (row, anchor = null) => (menu.value = { row, anchor }),
    closeMenu: () => (menu.value = null),
    copy,
    openCreature,
    openAnswer,
    openMessage,
    insertName: (name) => composer?.insertName(name),
    asks,
    left,
    workingLine,
    teamWorks: computed(() => atWork.value.length > 0),
    stopTeam,
    /** The working member that `name` calls, to stop it. */
    workerNamed: (name) =>
      people.members.value.find(
        (member) => member.name === name && isCreatureBusy(chat, member.key),
      ),
    stop: (member) => chat.interrupt(member.key),
    /** Who answered `row` in their own chat although it was meant for them here. */
    answeredApart: (row) => answeredApart(row, rows.value, creatures.value),
    isDecided: (row) => decidedIds.value.has(messageId(row)),
    decide,
    unheard,
    outside,
    /** What became of `row` for those it calls from outside the team, until they answer. */
    callsOf,
    /** The members that read `row` later, where that is said. */
    laterOf: (row) => later.value.get(messageId(row)) || [],
    readNow,
    /** The machines that are away and get `row` once they are back. */
    machinesWithout: (row) => waitsFor.value[messageId(row)] || [],
    readHere,
    comings,
    firstFromServer,
    /** The parts of the column the room works with: `{ focus, insertName }` and its viewport. */
    useComposer: (value) => (composer = value),
    useViewport: (value) => (viewport.value = value),
  }
  provide(ROOM_KEY, room)
  return room
}
