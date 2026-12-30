import { ElMessage } from "element-plus"
import { computed, effectScope, reactive, ref, shallowRef, watch } from "vue"

import { creatureNameFor, tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { askedId, driveKey, openCount, waiterKey, waitingItems } from "@/features/waiting/model"
import { shownWho } from "@/state/waiting/shownWho"
import { askingTargets, followedScopes, subscribeAttention } from "@/state/attention/attention"
import { chatStoreOf, loadChatStores } from "@/features/chat/store/chatStores"
import { isPatient } from "@/features/questions/model"
import { speakerOf } from "@/state/waiting/approval"
import { giveUnsentCount } from "@/state/waiting/unsent"
import { wantedQuestions } from "@/state/waiting/wanted"
import { useConversationsStore } from "@/state/sessions/conversations"
import { isShownBeside } from "@/features/waiting/shownBeside"
import { questionId, sessionOf } from "@/features/waiting/sinceAsked"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { messageOf } from "@/features/symbionts/model/questions"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { inSight } from "@/platform/device/pageInSight"
import { useLocaleStore } from "@/platform/i18n/locale"
import { setAppMode, useAppMode } from "@/state/tabs/useAppMode"
import { openCreatureInStudio, placeIn } from "@/state/tabs/studioDoor"
import { tellNotResumed } from "@/state/resume/notResumed"
import { homeOfSession } from "@/state/tabs/sessionHome"
import { useTabsStore } from "@/state/tabs/tabs"
import { translate } from "@/platform/i18n/i18n"
import { lastingWatch } from "@/platform/ws/lastingWatch"

// A list fetched just before an answer can arrive just after it.
const FETCH_MS = 1500

let scope = null
let shared = null

function create() {
  const conversations = useConversationsStore()
  const { nameOf } = useSessionNames()
  const tabs = useTabsStore()
  const symbionts = useSymbiontsStore()
  const { inStudio } = useAppMode()
  const open = ref(false)
  const targets = shallowRef([])
  const finished = shallowRef({})
  const settled = reactive(new Map())
  // Ids of questions declined here whose end the lists do not show yet.
  const declined = reactive(new Set())
  let seen = ""

  // Attention changes with every streamed event; only a change of what waits or ended counts here.
  function read() {
    const waiting = askingTargets().filter((target) => target.scope !== "default")
    const ended = followedScopes()
    const key = JSON.stringify([waiting, ended])
    if (key === seen) return
    seen = key
    finished.value = Object.fromEntries(ended.map((s) => [s.scope, s.completed]))
    targets.value = waiting
  }
  read()

  const chats = computed(() =>
    Object.keys(finished.value).flatMap((id) => {
      const chat = chatStoreOf(id)
      return chat ? [{ sessionId: chat._instanceGraphId || id, chat }] : []
    }),
  )
  // The sessions with answers of this page that their creatures do not have.
  const unsent = computed(() =>
    chats.value.filter(({ chat }) => Object.keys(chat.answersOut || {}).length),
  )
  // What has an answer of this page that waits for a connection or a machine: the questions,
  // and who asked them, for the lists that do not name the question.
  const answered = computed(() => {
    const keys = new Set()
    for (const { sessionId, chat } of unsent.value) {
      for (const [id, { tab, ended }] of Object.entries(chat.answersOut)) {
        if (ended) continue
        keys.add(id)
        keys.add(waiterKey(sessionId, creatureNameFor(tab, chat._rootSourceName)))
      }
    }
    return keys
  })
  const toSend = computed(() => {
    const answers = unsent.value.flatMap(({ chat }) => Object.values(chat.answersOut))
    const rows = chats.value.flatMap(({ chat }) => Object.values(chat.queuedMessagesByTab || {}))
    return (
      answers.filter((answer) => !answer.ended && !answer.machine).length +
      rows.flat().filter((row) => row.awaitsLink).length
    )
  })
  giveUnsentCount(toSend)

  const list = (rows) =>
    waitingItems({
      targets: targets.value,
      rows,
      chatOf: chatStoreOf,
      settledAt: (key) => settled.get(key) || 0,
      readAt: conversations.readAt,
      answered: (item) => answered.value.has(askedId(item) || waiterKey(item.sessionId, item.who)),
    })
  // An agent that manages KT from outside asks on its own page, in no session.
  const outside = computed(() =>
    symbionts.symbionts.flatMap((one) =>
      (one.questions || []).map((entry) => ({
        key: entry.id,
        sessionId: `symbiont:${one.id}`,
        symbiont: one.id,
        scope: null,
        tab: null,
        who: one.name,
        machine: "",
        message: messageOf(entry),
      })),
    ),
  )
  const all = computed(() =>
    [...list(conversations.rows), ...outside.value].filter(
      (item) => !declined.has(questionId(item)),
    ),
  )
  const items = computed(() => all.value.filter((item) => !isPatient(item)))
  const onScreen = (id, tab) => (inStudio.value ? isShownBeside(id) : tabs.showsSession(id, tab))
  /** Whether `item` holds up a session that is on the screen, where it is asked. */
  const isHere = (item) =>
    inSight.value &&
    !isPatient(item) &&
    [item.scope, item.sessionId].some((id) => onScreen(id, item.tab || item.who))
  const elsewhere = computed(() => all.value.filter((item) => !isHere(item)))
  const count = computed(() => openCount(elsewhere.value))
  const held = computed(() => elsewhere.value.some((item) => !isPatient(item)))
  /** The user decided about the drive `id` here: no older list brings it back. */
  function decided(id) {
    settled.set(driveKey(id), Date.now() + FETCH_MS)
    setTimeout(() => conversations.fetchAll(), FETCH_MS)
  }
  // Who waits in the sessions this window follows, each with its `scope`.
  const asked = computed(
    () => new Map(list([]).map((item) => [waiterKey(item.sessionId, item.who), item.scope])),
  )

  // An answered question leaves the server's list only at its next read; one of a session
  // that this window follows no longer goes on waiting there.
  lastingWatch(
    asked,
    (now, before) => {
      const gone = [...before]
        .filter(([key, scope]) => !now.has(key) && scope in finished.value)
        .map(([key]) => key)
      if (!gone.length) return
      for (const key of gone) settled.set(key, Date.now() + FETCH_MS)
      setTimeout(() => conversations.fetchAll(), FETCH_MS)
    },
    { flush: "sync" },
  )

  /** What the session with this id is called, or the agent whose page it is. */
  function sessionName(id) {
    if (id.startsWith("symbiont:")) return symbionts.byId(id.slice(9))?.name || ""
    return nameOf(id)
  }

  /** Who asks `item` and in which session; one name when both have the same. */
  function whereAsked(item, asShown = (name) => name) {
    const session = sessionName(item.sessionId)
    const who = speakerOf(item, (...said) => translate(useLocaleStore().current || "en", ...said))
    return session && session !== shownWho(item) ? `${asShown(session)} · ${who}` : who
  }

  /** Answer `item`; false, and said so, when the session cannot be reached now. */
  function answer(item, actionId, values = {}) {
    if (item.symbiont) {
      void symbionts.answer(item.symbiont, item.key, actionId, values)
      return true
    }
    const sent = chatStoreOf(item.scope)?.submitUIReply(item.tab, item.key, actionId, values)
    if (!sent) {
      ElMessage.error(translate(useLocaleStore().current || "en", "touch.ask.notSent"))
    }
    return sent
  }

  /** Say "no, or not now" to the question of `item`, without opening its session. */
  async function decline(item) {
    const id = questionId(item)
    if (item.message) return answer(item, "no")
    declined.add(id)
    try {
      await sessionAPI.declineQuestion(sessionOf(item), id)
    } catch (error) {
      declined.delete(id)
      ElMessage.error(apiErrorDetail(error))
    }
    void conversations.fetchAll()
  }

  /** Have the creatures go on that a restart cut off in the session of `item`; one that sleeps is opened. */
  async function goOn({ key, asked: { id }, row }) {
    const say = (name, params) => translate(useLocaleStore().current || "en", name, params)
    let session = row.is_live && row.runtime_id
    try {
      session ||= await conversations.resume(row)
    } catch (error) {
      tellNotResumed(say, error)
    }
    if (!session) return
    try {
      await sessionAPI.goOnAfterRestart(session, id)
      const until = Date.now() + FETCH_MS
      for (const one of [key, `${id}@${session}`]) settled.set(one, until)
      setTimeout(() => conversations.fetchAll(), FETCH_MS)
    } catch (error) {
      ElMessage.error(apiErrorDetail(error))
      void conversations.fetchAll()
    }
  }

  /** Open the saved session of `row`; null, with the list and why, when it cannot run here now. */
  async function wake(row) {
    try {
      return await conversations.openSurface(row, "chat")
    } catch (error) {
      const locale = useLocaleStore().current || "en"
      tabs.openTab({ kind: "waiting", id: "waiting" })
      tellNotResumed((key, params) => translate(locale, key, params), error)
      return null
    }
  }

  /** The place in Studio of the creature that Studio keeps the session of `item` for; null without one. */
  function studioPlaceOf(item) {
    const row = conversations.rows.find((one) => one.runtime_id === item.sessionId)
    return row?.kept_by?.kind === "studio" ? placeIn({ folder: row.kept_by.id }) : null
  }

  /** Show the conversation `item` waits in, a question of `ask` as a whole, at the thing `shown` of it. */
  async function show(item, shown = "") {
    open.value = false
    const place = studioPlaceOf(item)
    if (place) {
      wantedQuestions[item.sessionId] = { id: questionId(item), show: shown }
      if (await openCreatureInStudio(place)) return
      delete wantedQuestions[item.sessionId]
    }
    setAppMode("terrarium")
    if (item.symbiont) {
      wantedQuestions[item.sessionId] = { id: item.key, show: shown }
      tabs.openTab({ kind: "symbiont", id: item.sessionId, name: item.who })
      return
    }
    const asleep = item.row && !item.row.is_live
    const target = asleep ? await wake(item.row) : item.scope || item.sessionId
    if (!target) return
    const question = questionId(item)
    if (question) wantedQuestions[target] = { id: question, show: shown }
    if (!asleep) {
      // The page of a Gems shows its own questions; those of the others stand in the session.
      const initialTab = item.tab || (homeOfSession(target) && item.who)
      void tabs.openSurface(target, "chat", initialTab ? { initialTab } : {})
    }
    const chat = (await loadChatStores())(target)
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

  /** Show the question `id` where it waits; false when it is not among those that wait. */
  function showQuestion(id) {
    // What one restart cut off has the same id in every session.
    return !!id && lead(all.value.filter((one) => askedId(one) === id))
  }

  /** Show the only one of `asks`, else the list of all that waits; false without any. A drive is decided about in the list, and what was cut off goes on from there. */
  function lead(asks = elsewhere.value) {
    const [first, ...others] = asks
    if (!first) return false
    if (others.length || first.drive || first.cutOff) {
      setAppMode("terrarium")
      tabs.openTab({ kind: "waiting", id: "waiting" })
    } else void show(first)
    return true
  }

  /** Show the question `id` as soon as the lists have it, or its session when they do not. */
  function openQuestion(id, sessionId) {
    const stop = watch(
      () => all.value.some((one) => askedId(one) === id) || isOver(id, sessionId),
      (ready) => {
        if (!ready) return
        if (!showQuestion(id)) openSession(sessionId)
        queueMicrotask(() => stop())
      },
      { immediate: true },
    )
  }

  function openSession(sessionId) {
    if (sessionId.startsWith("symbiont:"))
      tabs.openTab({ kind: "symbiont", id: sessionId, name: sessionName(sessionId) })
    else void tabs.openSurface(sessionId, "chat")
  }

  /**
   * Whether the question `id` of this session is known to wait no more. A list from before
   * `toldAt`, when its notification came, does not say so.
   */
  function isOver(id, sessionId, toldAt = 0) {
    const from = sessionId.startsWith("symbiont:") ? symbionts : conversations
    const known = (from.loaded || from.asked) && (!toldAt || toldAt + FETCH_MS < from.readAt)
    // Of some sessions only one question is known, or that there is one.
    const maybe = (one) =>
      [one.sessionId, one.scope].includes(sessionId) &&
      !one.message &&
      (!askedId(one) || one.asked.count > 1)
    return known && !all.value.some((one) => askedId(one) === id || maybe(one))
  }

  const stops = [subscribeAttention(read), symbionts.watch()]
  const stop = () => {
    giveUnsentCount(null)
    stops.forEach((end) => end())
  }

  return {
    open,
    all,
    items,
    elsewhere,
    count,
    held,
    isHere,
    unsent,
    finished,
    sessionName,
    whereAsked,
    answer,
    decided,
    decline,
    goOn,
    show,
    showQuestion,
    openQuestion,
    lead,
    isOver,
    stop,
  }
}

/**
 * What waits for the user in any session: the one source of the rail, the pill, the Lab, the
 * title and icon of the page, the tray, the editor and the notifications. `items` are those
 * someone stands still for, `all` also the questions left open. `elsewhere` is `all` without
 * what holds up the session on the screen, while the user is at this window; `count` is the
 * number of those, which each of them shows, and `held` that someone stands still for one.
 * `isHere` tells of one item whether it is among those left out.
 * `unsent` are the sessions with answers that their creatures do not have yet.
 */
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
