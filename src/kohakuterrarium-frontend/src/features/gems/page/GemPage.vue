<template>
  <div ref="rootEl" class="kt-tap kt-v2 kt-v2-canvas kt-pane relative h-full flex flex-col overflow-hidden" data-test="gem-page">
    <h1 v-if="gem" class="sr-only">{{ gem.name }}</h1>
    <TouchHeader v-if="isCompact" v-show="!keyboard.isOpen.value || !sideways" :root="alone && view === 'chat'" :pill="!here" @back="view === 'chat' ? back() : (view = 'chat')">
      <template #title><GemHead v-if="gem" class="flex-1 px-1.5" v-bind="head" @run="run" /></template>
      <template v-if="here" #actions><GemActions touch v-bind="open" @panel="togglePanel" @settings="toggleSettings" /></template>
    </TouchHeader>
    <header v-else class="kt-v2-chrome kt-v2-line shrink-0 min-h-14 flex items-center gap-3 border-b pl-4 pr-3" data-region>
      <GemHead v-if="gem" class="flex-1" v-bind="head" @run="run" />
      <GemActions v-if="here" v-bind="open" @panel="togglePanel" @settings="toggleSettings" />
    </header>
    <div v-if="notes" class="kt-v2-line shrink-0 px-4 py-2 border-b flex flex-col gap-1.5" data-test="gem-notes">
      <p v-if="shownError" class="m-0 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert">{{ error }}</p>
      <p v-if="gem?.failures" class="m-0 kt-text-body text-warm-700 dark:text-warm-200" data-test="gem-failed">
        <span class="i-carbon-warning-alt text-coral mr-1.5" />{{ t("gems.page.failed", { when: whenNext(gem.next_wake.at, t, locale.locale), error: troubleText(gem.trouble, t) }) }} <button v-if="auth.mayChangeHost && ['model', 'key', 'address'].includes(gem.trouble?.kind)" type="button" :class="LINK" data-test="gem-connect" @click="connectModel({ from: { kind: 'gem', id: `gem:${id}`, name: gem.name }, then: wake })">{{ t("gems.setup.connect") }}</button>
      </p>
      <p v-if="gem?.state === 'elsewhere'" class="m-0 kt-text-body text-warm-600 dark:text-warm-400">{{ t("gems.page.elsewhere") }}</p>
      <OnPhone v-if="gem" />
    </div>
    <div class="flex-1 min-h-0 flex">
      <div class="flex-1 min-w-0 relative" data-test="gem-view">
        <AttachTab v-if="session" v-show="view === 'chat' && !only" :key="session" :tab="{ ...tab, target: session, config_name: gem.name }" :creature="gem.creature_id" class="absolute inset-0" />
        <div v-if="pages" :key="shows" ref="pageEl" class="absolute inset-0 overflow-y-auto overscroll-contain" :class="shows === 'diary' ? 'px-4 py-4' : 'px-6 tight:px-4 py-5'" data-region @scroll.passive="onScroll">
          <div v-if="shows === 'diary'" ref="diaryEl" class="max-w-[var(--kt-v2-read-width)] mx-auto lg:px-4">
            <GemDiary :entries="entries" :more="more" :working="gem.state === 'working'" :loaded="loaded" :unopened="fresh" :say-blocked="session ? '' : t('chat.inlineUi.sendMainChatOnly')" @open="openSession" @file="fetchFile" @older="older" @say="sayHere" />
            <GemAsks v-if="!panelBeside" class="mt-5" :session="session" @shown="only = false" />
            <button v-if="session" type="button" class="block mx-auto mt-6 h-9 px-3 rounded-lg kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10" data-test="gem-back-to-chat" @click="only = false">{{ t("gems.page.back") }}</button>
          </div>
          <GemPanel v-else-if="shows === 'list'" v-bind="panel" @team="openTeam($event)" @open="openSession" />
          <GemSettings v-else-if="gem.settings" :gem="gem" :begin-chat="beginChat" @chat-begun="beginChat = false" @save="save" @remove="remove" />
        </div>
      </div>
      <aside v-if="panelBeside" class="kt-v2-panel kt-v2-edge w-80 shrink-0 border-l overflow-y-auto px-4 py-5" data-region><GemPanel v-bind="panel" @team="openTeam($event)" @open="openSession" /></aside>
    </div>
    <TeamView v-if="team" :key="team.id" :team="team" :who="opened.who" :touch="isCompact" @close="opened = null" @whole="openWhole(team)" />
  </div>
</template>

<script setup>
import { useDocumentVisibility, useResizeObserver } from "@vueuse/core"
import { ElMessageBox } from "element-plus"
import { computed, h, nextTick, ref, watch } from "vue"

import { formatTokens } from "@/platform/cost/usage"
import { useNarrow } from "@/design/split/useNarrow"
import { useDensity } from "@/platform/device/useDensity"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { gemsAPI } from "@/state/gems/api"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import { provideTranscriptForm } from "@/features/chat/column/transcriptForm"
import GemAsks from "@/features/gems/diary/GemAsks.vue"
import GemDiary from "@/features/gems/diary/GemDiary.vue"
import { provideTalk } from "@/features/chat/message/talk/talk"
import { nameOf } from "@/features/gems/model/diary"
import { doingText } from "@/features/gems/model/steps"
import GemActions from "@/features/gems/page/GemActions.vue"
import GemHead from "@/features/gems/page/GemHead.vue"
import GivenWork from "@/features/gems/page/stream/GivenWork.vue"
import StepsLine from "@/features/gems/page/stream/StepsLine.vue"
import { useStream } from "@/features/gems/page/stream/useStream"
import TouchHeader from "@/features/phone/TouchHeader.vue"
import { useTouchBack } from "@/features/phone/useTouchBack"
import { useUnsaved } from "@/features/gems/store/useUnsaved"
import { useBackClose } from "@/platform/navigation/useBackClose"
import AttachTab from "@/features/session/tab/AttachTab.vue"
import { troubleText, whyText } from "@/state/gems/why"
import { whenNext } from "@/state/gems/times"
import { LINK } from "@/design/settings/formText"
import { connectModel } from "@/state/setup/state"
import GemSettings from "@/features/gems/setup/GemSettings.vue"
import OnPhone from "@/features/gems/stay/OnPhone.vue"
import { onThisPhone } from "@/platform/device/phoneApp"
import { useGemsStore } from "@/state/gems/gems"
import { useGem } from "@/features/gems/store/useGem"
import GemPanel from "@/features/gems/page/panel/GemPanel.vue"
import TeamView from "@/features/gems/page/team/TeamView.vue"
import { useTeams } from "@/features/gems/page/team/useTeams"
import { openCount } from "@/features/waiting/model"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useTabsStore } from "@/state/tabs/tabs"
import { filesAPI } from "@/platform/api/api"
import { costIn } from "@/platform/cost/cost"
import { useCostWords } from "@/platform/cost/costWords"
import { useAuthStore } from "@/platform/hosts/auth"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"
import { saveBlob } from "@/platform/clipboard/clipboardMedia"
import { serverSilent } from "@/platform/ws/serverSilent"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One Gems: the conversation with it, in which its wakes stand as its diary tells them, and
 * beside it the panel of what it and the user share. "Diary" shows the diary alone, as does a Gems whose session is not
 * there. Its settings take the place of the conversation.
 */
const props = defineProps({ id: { type: String, required: true }, tab: { type: Object, required: true } })
const emit = defineEmits(["gone"])

const { t } = useI18n()
const { isCompact, byFinger } = useDensity()
const keyboard = useSoftKeyboard()
const { back, alone } = useTouchBack()
const rootEl = ref(null)
const narrow = useNarrow(rootEl, 48)
// Its list stands beside the conversation, or on a page of its own.
const oneColumn = computed(() => isCompact.value || narrow.value)
const sideways = computed(() => window.innerWidth > window.innerHeight)
const locale = useLocaleStore()
const tabs = useTabsStore()
const auth = useAuthStore()
const gems = useGemsStore()
const node = useNodeProcessStore()
const conversations = useConversationsStore()
const { gem, entries: newestFirst, more, work, results, used, unopened, loaded, error, gone, loadOlder, act, leave, markOpened } = useGem(props.id)
// An entry never changes, so each keeps the object it came as.
const known = new Map()
const entries = computed(() => [...newestFirst.value].reverse().map((entry) => known.get(entry.seq) || (known.set(entry.seq, entry), entry)))

/** "chat", "list", "memory" or "settings". */
const view = ref("chat")
/** Only what it did, without the conversations. */
const only = ref(false)
// Whether the panel stands beside the conversation where there is room.
const PANEL_KEY = "kt.gems.panel"
const beside = ref(getHybridPrefSync(PANEL_KEY) !== "0")
// Somebody asked for a chat app: the page goes there, once.
const beginChat = ref(false)
watch(
  () => gems.beginChat,
  (asked) => {
    if (asked !== props.id) return
    gems.beginChat = ""
    beginChat.value = true
    view.value = "settings"
  },
  { immediate: true },
)
// Back on the phone leads to where the arrow of the page does.
useBackClose(
  () => (view.value = "chat"),
  () => isCompact.value && view.value !== "chat",
)
watch(oneColumn, (one) => !one && view.value === "list" && (view.value = "chat"))

const session = ref("")
watch(
  () => (gem.value?.creature_id && gem.value.session_id) || "",
  (now) => {
    tabs.showSessionIn(props.tab.id, now)
    session.value = now
  },
  { immediate: true },
)
// Whoever is led to something in the conversation sees the conversation.
watch(
  () => tabs.wantedChats[session.value],
  (wanted) => {
    if (!wanted?.home) return
    view.value = "chat"
    only.value = false
  },
  { flush: "sync" },
)
// A session that is not loaded is loaded for whoever opens the page.
let asked = false
watch(
  () => gem.value && gem.value.state !== "elsewhere" && loaded.value && !gem.value.session_id && !node.isStopped,
  async (missing) => {
    if (!missing || asked) return
    asked = true
    await act(gemsAPI.open(props.id))
  },
  { immediate: true },
)
/** What it asks stands in the conversation, while that is shown. */
const isHere = (item) => !shows.value && item.sessionId === session.value && tabs.showsSession(item.sessionId, item.tab || item.who)
const shows = computed(() => (view.value !== "chat" ? view.value : only.value || !session.value ? "diary" : ""))
const pages = computed(() => gem.value && gem.value.state !== "elsewhere" && shows.value)

const stateText = computed(() => {
  if (node.isStopped) return node.nextTry ? t("gems.page.stoppedUntil", { time: node.nextTry }) : t("gems.page.stopped")
  const { state, next_wake: next } = gem.value
  if (state === "working" || state === "elsewhere") return t(`gems.row.${state}`)
  const when = whenNext(next.at, t, locale.locale)
  if (state === "resting") return t("gems.page.resting", { when })
  return t("gems.page.next", { when, why: whyText(next.why, t) })
})
const shownError = computed(() => error.value && !serverSilent.value && !node.isStopped)
const notes = computed(() => shownError.value || gem.value?.failures || gem.value?.state === "elsewhere" || onThisPhone())

const costWords = useCostWords()
const usedText = computed(() => {
  if (!used.value?.tokens) return ""
  const { main, notes: more } = costWords(costIn(used.value, used.value.tokens), 2)
  const text = t("gems.page.used", { days: used.value.days, tokens: formatTokens(used.value.tokens), cost: main.text })
  return [text, ...more.map((one) => one.text)].join(" · ")
})
// A new entry of the list wakes it, unless it rests.
const soon = computed(() => ["working", "waiting"].includes(gem.value?.state) && !node.isStopped)

// What came before the user looked, or looked again, is marked as new; what is on the screen counts as seen.
const fresh = ref(new Set())
const seeing = useDocumentVisibility()
let since = Date.now()
watch(
  [unopened, seeing],
  ([ids, now], [, before] = []) => {
    if (now === "visible" && before === "hidden") since = Date.now()
    if (now === "hidden" || !ids.size) return
    const missed = results.value.filter((one) => ids.has(one.id) && one.at * 1000 < since)
    if (missed.length) fresh.value = new Set(missed.map((one) => one.id))
    void markOpened([...ids])
  },
  { immediate: true },
)

const { all: allTeams, now: teams } = useTeams(() => gem.value)
// The team that lies over the page, and the creature it began with.
const opened = ref(null)
const team = computed(() => opened.value && allTeams.value.find((one) => one.id === opened.value.id))
const openTeam = ({ id }, who = "") => (opened.value = { id, who })
function openWhole({ own, row }) {
  opened.value = null
  if (own) does.whole()
  else void conversations.openSurface(row, "chat")
}
/** Show a question of one of its teams where it is asked; false for any other. */
function openAsked({ sessionId, who }) {
  const asks = allTeams.value.find((one) => one.id === sessionId && one.members.some(({ creature }) => creature.name === who))
  if (asks) openTeam(asks, who)
  return !!asks
}
const waiting = useWaiting()
// What it asks itself is answered in the conversation, where that is on the screen.
const asks = computed(() => waiting.all.value.filter((item) => !isHere(item)))
const panelBeside = computed(() => !oneColumn.value && here.value && beside.value && view.value === "chat" && !stream.beside.value)
const panel = computed(() => ({ asks: asks.value, teams: teams.value, work: work.value, soon: soon.value, home: conversations.rows.find((row) => session.value && row.runtime_id === session.value)?.saved_name, onWork, openAsked }))

const stream = useStream({ entries, loaded, fresh, End: () => h(GivenWork, { teams: teams.value, onOpen: (one) => openTeam(one) }), on: { open: openSession, file: fetchFile }, t, locale: () => locale.locale })
provideTranscriptForm(stream.make)
provideTalk({
  writeTo: () => (gem.value ? t("gems.page.writeTo", { name: gem.value.name }) : ""),
  folds: stream.folds,
  doing: (messages) => doingText(messages, t),
  Steps: StepsLine,
})
watch(
  () => gems.called,
  async (called) => {
    if (called !== props.id) return
    gems.called = ""
    if (!beginChat.value) view.value = "chat"
    only.value = false
    await nextTick()
    if (!byFinger.value) stream.focus()
  },
  { immediate: true },
)
// As much of the diary as the conversation shows.
let reading = false
watch([stream.since, () => newestFirst.value.length], async ([since]) => {
  if (reading || !since) return
  reading = true
  try {
    while (more.value && (newestFirst.value.at(-1)?.started ?? 0) > since) await loadOlder()
  } catch (err) {
    error.value = apiErrorDetail(err)
  } finally {
    reading = false
  }
})

const pageEl = ref(null)
const diaryEl = ref(null)
// The diary opens at its newest entry and stays there until it is scrolled; what is put above it moves nothing.
let atEnd = true
watch(shows, () => (atEnd = true))
const onScroll = ({ target: el }) => (atEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 4)
useResizeObserver(diaryEl, () => atEnd && pageEl.value && (pageEl.value.scrollTop = pageEl.value.scrollHeight))
async function older() {
  atEnd = false
  const el = pageEl.value
  const below = el.scrollHeight - el.scrollTop
  await loadOlder().catch((err) => (error.value = apiErrorDetail(err)))
  await nextTick()
  el.scrollTop = el.scrollHeight - below
}

const onWork = {
  add: async (what, answered) => answered(await act(gemsAPI.addWork(props.id, { what }))),
  change: (item, values) => act(gemsAPI.changeWork(props.id, item, values)),
  remove: (item) => act(gemsAPI.removeWork(props.id, item)),
}

const unsaved = useUnsaved(props.id, () => gem.value)
watch(gone, () => {
  unsaved.forget()
  emit("gone")
})
async function save(draft) {
  const sent = JSON.parse(JSON.stringify(draft))
  if (await act(gemsAPI.change(props.id, sent))) unsaved.settle(sent)
}

const wake = () => act(gemsAPI.wake(props.id))
const here = computed(() => !!gem.value && gem.value.state !== "elsewhere")
const head = computed(() => ({ gem: gem.value, says: stateText.value, does: here.value, diary: only.value && view.value === "chat", stopped: node.isStopped, session: session.value, used: usedText.value }))
const open = computed(() => ({ panel: oneColumn.value ? view.value === "list" : beside.value && view.value === "chat", settings: view.value === "settings", unsaved: unsaved.isUnsaved.value, waits: openCount(asks.value) }))
const does = {
  wake,
  diary: () => {
    only.value = view.value !== "chat" || !only.value
    view.value = "chat"
  },
  rest: () => act(gemsAPI.rest(props.id)),
  endRest: () => act(gemsAPI.rest(props.id, { end: true })),
  another: () => tabs.openTab({ kind: "gem", id: "gem" }),
  whole: () => tabs.openSurface(session.value, "chat", { whole: true, config_name: gem.value.name }),
}

const run = (what) => does[what]()
const toggleSettings = () => (view.value = view.value === "settings" ? "chat" : "settings")
function togglePanel() {
  if (oneColumn.value) return void (view.value = view.value === "list" ? "chat" : "list")
  beside.value = view.value !== "chat" || !beside.value
  view.value = "chat"
  setHybridPref(PANEL_KEY, beside.value ? "1" : "0")
}

/** A button in its diary was pressed: what it says stands in the conversation. */
function sayHere(text) {
  only.value = false
  stream.say(text)
}

/** Open a session it worked in: the live one, else what was saved of it. */
function openSession(name) {
  const live = conversations.liveRows.find((row) => row.saved_name === name)
  if (live) return conversations.openSurface(live, "chat")
  tabs.openTab({ kind: "session-viewer", id: `session:${name}`, name })
}

/** Save a file it sent along. */
async function fetchFile(path) {
  try {
    saveBlob(await filesAPI.readBlob(path), nameOf(path))
  } catch (err) {
    error.value = apiErrorDetail(err)
  }
}

async function remove() {
  const { name } = gem.value
  try {
    await ElMessageBox.confirm(t("gems.settings.removeHint"), t("gems.settings.remove", { name }), { confirmButtonText: t("gems.settings.remove", { name }), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  await leave(gemsAPI.remove(props.id))
}
</script>
