/**
 * The open channel of one chat column as its rows, composer and lists use it:
 * who is in it, the message being answered, going to a message and back, what
 * is new, and the actions of a message. Rows without a room (a saved session,
 * a look at another conversation) only show what was written.
 */

import { computed, inject, provide, reactive, ref, watch } from "vue"

import { provideMentions } from "@/features/chat/markdown/mentions"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { isCreatureBusy } from "@/features/session/model/creatures"
import { useV2T } from "@/features/session/model/v2Strings"
import {
  answerTo,
  channelOf,
  comingsAfter,
  copyableOf,
  findRow,
  isMine,
  messageId,
  reaches,
  saidAt,
} from "@/features/room/model/rows"
import { useRoomMembers } from "@/features/room/model/useRoomMembers"
import { useNotificationsStore } from "@/features/attention/store/notifications"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { copyText } from "@/platform/clipboard/clipboard"

const ROOM_KEY = Symbol("kt-room")
const FLASH_MS = 2200
const NAMES_WORKING = 3

export const useRoom = () => inject(ROOM_KEY, null)

/**
 * `tabKey` is the column's conversation; `touch` a ref: gestures and sheets instead of hover
 * and menus; `lands`: a message opened from another conversation is shown in this column.
 */
export function provideRoom({ ctx, tabKey, touch, lands = true }) {
  const { chat } = ctx
  const t = useV2T()
  const notes = useNotificationsStore()
  const channel = computed(() => channelOf(tabKey.value))
  const rows = computed(() => (channel.value && chat.messagesByTab?.[tabKey.value]) || [])
  const people = useRoomMembers(ctx, () => channel.value)

  // The composer and the viewport of the column, once they exist.
  let composer = null
  let viewport = null

  // ── Names ────────────────────────────────────────────────────────
  const creatures = computed(() => (ctx.instance.value?.creatures || []).map((c) => c.name))
  const openCreature = (name) => ctx.showConversation(tabKeyFor(name, chat._rootSourceName))
  provideMentions({
    names: () => (channel.value ? creatures.value : []),
    me: () => t("room.you"),
    open: openCreature,
  })

  // ── Answering ────────────────────────────────────────────────────
  const answered = reactive({})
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
      viewport?.followAfterSend()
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

  function light(row) {
    flash.value = messageId(row)
    clearTimeout(flashTimer)
    flashTimer = setTimeout(() => (flash.value = ""), FLASH_MS)
  }

  async function goTo(row) {
    await viewport.scrollToMessage(row.id)
    light(row)
  }

  /** Show message `id`, reading older pages until it is there; `from` is the row that led to it. */
  async function jumpTo(id, from = null) {
    const now = ++trip
    const tab = tabKey.value
    const find = () => findRow(rows.value, id)
    if (!find()) pill.value = { kind: "finding" }
    const row = await viewport.readBackTo(find).catch(() => null)
    if (trip !== now || tabKey.value !== tab) return
    if (!row) {
      pill.value = null
      notes.push({ title: t("room.gone") })
      return
    }
    pill.value = from ? { kind: "back", from: from.id } : null
    await goTo(row)
  }

  function goBack() {
    const from = rows.value.find((row) => row.id === pill.value?.from)
    pill.value = null
    if (from) void goTo(from)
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
        if (said) return saidAt(all, said, viewport.hasOlderHistory.value)
        return message ? findRow(all, message) : answerTo(all, asked)
      }
      const row = await viewport
        .openAt(() => rowOf(chat.messagesByTab[tab] || []), said && reaches(said))
        .catch(() => null)
      if (trip !== now) return
      if (!row) notes.push({ title: t(message ? "room.gone" : "room.answerGone") })
      else if (message) light(row)
    },
    { flush: "post" },
  )

  // ── What is new ──────────────────────────────────────────────────
  const firstUnread = ref("")
  // `{ row, anchor }`: the message whose actions are open, at `anchor` or as a sheet.
  const menu = ref(null)
  watch(
    tabKey,
    (tab) => {
      firstUnread.value = chat.firstUnreadByTab?.[tab] || ""
      if (firstUnread.value) delete chat.firstUnreadByTab[tab]
      pill.value = null
      menu.value = null
      trip += 1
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

  // ── Who joined and left ──────────────────────────────────────────
  const comings = computed(() => {
    const known = (ctx.instance.value?.channels || []).find((c) => c.name === channel.value)
    return comingsAfter(rows.value, known?.attendance || [])
  })

  // ── State under the last message ─────────────────────────────────
  const workingLine = computed(() => {
    if (!channel.value) return ""
    const names = people.members.value
      .filter((member) => isCreatureBusy(chat, member.key))
      .map((member) => member.name)
    if (!names.length) return ""
    const shown = names.slice(0, NAMES_WORKING).join(t("room.and"))
    const more = names.length - NAMES_WORKING
    return more > 0
      ? t("room.workingMore", { names: shown, n: more })
      : t("room.working", { names: shown })
  })
  // The user's last message when nobody in the channel takes it.
  const unheard = computed(() => {
    const last = rows.value.at(-1)
    if (!last || !isMine(last) || people.members.value.some((member) => member.listens)) return ""
    return messageId(last)
  })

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
    goBack,
    firstUnread,
    menu,
    openMenu: (row, anchor = null) => (menu.value = { row, anchor }),
    closeMenu: () => (menu.value = null),
    copy,
    openCreature,
    openAnswer,
    openMessage,
    insertName: (name) => composer?.insertName(name),
    workingLine,
    unheard,
    comings,
    /** The parts of the column the room works with: `{ focus, insertName }` and its viewport. */
    useComposer: (value) => (composer = value),
    useViewport: (value) => (viewport = value),
  }
  provide(ROOM_KEY, room)
  return room
}
