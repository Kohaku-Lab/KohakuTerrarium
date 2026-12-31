<template>
  <div class="kt-tap kt-v2 kt-v2-canvas h-full flex flex-col overflow-hidden" data-test="history-touch">
    <div v-if="choosing" class="kt-v2-line shrink-0 flex items-center gap-1 pl-4 pr-1 py-2.5 border-b" data-test="history-choosing">
      <label class="flex-1 min-w-0 min-h-11 flex items-center gap-3 text-[15px] text-warm-800 dark:text-warm-100"><input type="checkbox" :class="BOX" :checked="all" :indeterminate="chosenRows.length > 0 && !all" data-test="history-choose-all" @change="toggleAll" />{{ t("history.chosen", { n: chosenRows.length }) }}</label>
      <button type="button" :class="RETRY" class="!text-coral-shadow dark:!text-coral-light disabled:opacity-50 tabular-nums" :disabled="!chosenRows.length || !!deleting" data-test="history-delete-chosen" @click="deleteChosen()">{{ deleting ? `${deleting.done} / ${deleting.total}` : t("common.delete") }}</button>
      <button v-for="one in marking" :key="one.id" type="button" class="shrink-0 w-11 h-11 rounded-xl border-0 bg-transparent flex items-center justify-center text-[19px] text-iolite dark:text-iolite-light disabled:opacity-50" :disabled="!chosenRows.length || !!deleting" :aria-label="t(one.text)" :title="t(one.text)" :data-test="`history-${one.id}-chosen`" @click="setMark(one.id)"><span :class="one.icon" /></button>
      <button type="button" :class="RETRY" :disabled="!!deleting" data-test="history-choose-end" @click="choosing = false">{{ t("history.chooseEnd") }}</button>
    </div>
    <div v-else class="kt-v2-line shrink-0 flex items-center gap-2 pl-4 pr-1 py-2.5 border-b" role="search">
      <label class="kt-v2-edge kt-v2-card !rounded-xl flex-1 min-w-0 h-11 flex items-center gap-2.5 px-3 border focus-within:!border-iolite">
        <span class="i-carbon-search shrink-0 text-lg text-warm-500" />
        <input v-model="search" type="search" enterkeyhint="search" autocapitalize="off" autocomplete="off" spellcheck="false" class="flex-1 min-w-0 h-full bg-transparent border-none outline-none text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :placeholder="hint" :aria-label="hint" data-test="history-search" data-control="history.search" @keydown.enter="$event.target.blur()" @keydown.escape="search = ''" />
      </label>
      <button v-if="!byFinger" type="button" class="shrink-0 w-9 h-11 -mr-2 rounded-xl border-0 bg-transparent flex items-center justify-center text-[17px] text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" :disabled="loading" :title="t('common.refresh')" :aria-label="t('common.refresh')" data-test="history-refresh" @click="refresh"><span class="i-carbon-renew" /></button>
      <button type="button" class="shrink-0 w-11 h-11 rounded-xl border-0 flex items-center justify-center text-[19px]" :class="project || narrowed ? 'bg-iolite text-white active:bg-iolite-shadow' : 'bg-transparent text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800'" :aria-label="[t('history.filter'), projectName, monthName, creature].filter(Boolean).join(': ')" aria-haspopup="dialog" data-control="history.filter" data-test="history-filter" @click="filtering = true"><span class="i-carbon-settings-adjust" /></button>
    </div>

    <div ref="scroller" class="relative flex-1 min-h-0 overflow-y-auto overscroll-none" :aria-busy="loading" data-test="history-list" @scroll.passive="onScroll">
      <div class="flex items-center justify-center overflow-hidden text-lg text-iolite dark:text-iolite-light" :class="held ? '' : 'transition-[height] duration-160 motion-reduce:transition-none'" :style="{ height: `${pull.pulled.value}px` }" data-test="history-pull"><span class="i-carbon-renew" :class="pull.busy.value ? 'animate-spin' : ''" :style="pull.busy.value ? null : { transform: `rotate(${pull.pulled.value * 4}deg)`, opacity: Math.min(1, pull.pulled.value / PULL) }" /></div>

      <div v-if="error" class="kt-v2-line px-4 py-3 flex items-center gap-3 border-b" role="alert" data-test="history-error">
        <span class="flex-1 min-w-0 text-[13.5px] leading-[19px] text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]"
          >{{ t("sessions.failedTitle") }}<br /><span class="text-warm-600 dark:text-warm-400">{{ error }}</span></span
        >
        <button type="button" :class="RETRY" @click="fetchSessions(true)">{{ t("common.retry") }}</button>
      </div>
      <p v-if="unread" class="m-0 px-4 pt-3 flex items-center gap-2 text-[13px] text-warm-600 dark:text-warm-400 tabular-nums" role="status" data-test="history-unread"><span v-if="reading" class="i-carbon-circle-dash animate-spin shrink-0" />{{ t(reading ? "history.searchingOn" : "history.notSearched", { n: unread }) }}</p>
      <TeamsHere v-if="teamsHere.length" touch :teams="teamsHere" class="kt-v2-line border-b" />
      <p v-if="!rows.length && loading" :class="NOTE" class="tabular-nums [text-wrap:balance]" data-test="history-loading">{{ line }}</p>
      <div v-else-if="!rows.length && !error && (away || !teamsHere.length)" :class="NOTE" data-test="history-empty">
        <p class="m-0">{{ nothing }}</p>
        <p v-if="filtered && !reading && !unread" class="m-0 mt-1 kt-text-caption" data-test="history-covers">{{ t("find.covers") }}</p>
        <p v-if="filtered && !reading && away" class="m-0 mt-1 kt-text-caption tabular-nums" data-test="history-away">{{ t("marks.count", { n: away }) }}</p>
        <p v-if="!filtered && !project && !narrowed && !away" class="m-0 mt-1 text-[13px]">{{ t("sessions.noSavedHint") }}</p>
        <button v-if="project || narrowed" type="button" :class="RETRY" class="mt-2" data-test="history-everywhere" @click="everywhere">{{ t(narrowed ? "history.everywhere" : "lab.history.allProjects") }}</button>
      </div>

      <section v-for="section in sections" :key="section.id" :aria-label="section.title">
        <h2 class="m-0 px-4 pt-3.5 pb-1 text-[13px] font-semibold tracking-[0.03em] text-warm-600 dark:text-warm-400 truncate" data-test="history-heading">{{ section.title }}</h2>
        <HistoryRow v-for="{ row, when } in section.rows" :key="row.key" :row="row" :when="when" :asks="asksOfRow(row)" :project="!grouped && !project" :resuming="resuming === row.key" :current="isOpen(row)" :search="search" :choosing="choosing" :chosen="isChosen(row)" @open="choosing ? pick(row) : open(row)" @more="choosing ? pick(row) : (chosenKey = row.key)" />
      </section>

      <div class="min-h-3" data-test="history-foot">
        <div v-if="moreError" class="px-4 py-3 flex items-center gap-3" role="alert">
          <span class="flex-1 min-w-0 text-[13.5px] leading-[19px] text-warm-600 dark:text-warm-400 [overflow-wrap:anywhere]">{{ moreError }}</span>
          <button type="button" :class="RETRY" data-test="history-more-again" @click="more">{{ t("common.retry") }}</button>
        </div>
        <p v-else-if="hasMore" :class="NOTE">{{ t("sessions.loading") }}</p>
      </div>
    </div>

    <FilterSheet v-if="filtering" v-model:sort="sort" v-model:project="project" v-model:resume-on="resumeOn" v-model:grouped="grouped" v-model:month="month" v-model:creature="creature" v-model:show-away="showAway" :away="away" :sorts="sorts" :months="months" :creatures="creatures" :projects="projectOptions" :unassigned="projects.unassigned.session_count" :all="everything" :sites="cluster.showPickers ? cluster.sites : []" @close="filtering = false" @refresh="refresh" @choose="startChoosing" @import="takeIn" @deleted="openDeleted" />
    <AppSheet v-if="showDeleted" full :title="t('recentlyDeleted.title')" test-id="history-deleted-sheet" @close="showDeleted = false"><RecentlyDeleted touch @restored="fetchSessions(true, true)" /></AppSheet>
    <ActionsSheet v-if="chosen" :row="chosen" :takeover="takeoverOf(chosen)" :busy="!!resuming" @close="chosenKey = ''" @act="run" @read="fetchSessions(false, true)" />
    <BuildEmbeddingsModal v-if="embeddings.row" v-model="embeddings.open" :session-name="embeddings.row.key" :rebuild="embeddings.rebuild" @completed="fetchSessions(true)" />
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { PULL, usePullDown } from "@/design/dom/usePullDown"
import { useClusterStore } from "@/state/machines/cluster"
import RecentlyDeleted from "@/features/history/list/deletion/RecentlyDeleted.vue"
import ActionsSheet from "@/features/history/list/touch/ActionsSheet.vue"
import FilterSheet from "@/features/history/list/touch/FilterSheet.vue"
import HistoryRow from "@/features/history/list/touch/HistoryRow.vue"
import { daySections, projectSections } from "@/features/history/list/touch/rowParts"
import { useIndexReading } from "@/state/sessions/saved/useIndexReading"
import { WHOLE, useSavedSessions } from "@/features/history/list/useSavedSessions"
import { useHistoryPlaceStore } from "@/features/history/store/historyPlace"
import BuildEmbeddingsModal from "@/features/history/search/BuildEmbeddingsModal.vue"
import { useConversationsStore } from "@/state/sessions/conversations"
import TeamsHere from "@/features/history/list/TeamsHere.vue"
import { NO_PROJECT, useProjectsStore } from "@/state/sessions/projects/projects"
import { useTabsStore } from "@/state/tabs/tabs"
import { asksOf } from "@/state/waiting/asks"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"
import { useBackClose } from "@/platform/navigation/useBackClose"

/**
 * Every saved session on a phone or tablet: one line to search with the sheet
 * of order and filter beside it (several can be chosen there to pin, archive or delete them together, and those deleted lately are there), then the sessions under the day they were
 * last active, or under their project. A tap opens the chat of a running one, what can be
 * done with a damaged one, and the reading view of any other; the rest is behind the three dots. The
 * list grows at its end, is read again when pulled down or by the button a mouse gets, and is found as it
 * was left.
 */
const props = defineProps({ tab: { type: Object, default: null } })

const AHEAD = 600
const NOTE = "m-0 px-4 py-6 text-center text-sm text-warm-600 dark:text-warm-400"
const BOX = "shrink-0 w-5 h-5 rounded border-warm-300 dark:border-warm-600 accent-iolite"
const RETRY = "shrink-0 min-h-11 px-3 border-0 bg-transparent text-sm font-medium text-iolite dark:text-iolite-light"

const { t, locale } = useI18n()
const { columns, byFinger } = useShellKind()
const tabs = useTabsStore()
const conversations = useConversationsStore()
const cluster = useClusterStore()
const projects = useProjectsStore()
const waiting = useWaiting()
const places = useHistoryPlaceStore()
// One who comes with something to search for begins with that.
const place = props.tab?.search ? null : places.returnTo(props.tab?.project || "")
const list = useSavedSessions(() => props.tab, { endless: true, place })
const { rows, total, loading, adding, error, moreError, hasMore, search, sort, sorts, unread, reading, narrowing, chosen: choice, importFile, project, projectOptions, grouped, away, showAway, resumeOn, resuming, embeddings, filtered, teamsHere, fetchSessions, more, takeoverOf, view, resume, act } = list
const { month, creature, months, creatures, narrowed } = narrowing
const { choosing, chosen: chosenRows, all, deleting, isChosen, toggle: pick, toggleAll, marking, setMark, remove: deleteChosen } = choice
useBackClose(() => (choosing.value = false), choosing)
const { line } = useIndexReading(() => loading.value)

const scroller = ref(null)
const filtering = ref(false)
const showDeleted = ref(false)
const chosenKey = ref("")
const everything = ref(null)

const chosen = computed(() => rows.value.find((row) => row.key === chosenKey.value) || null)
const sections = computed(() => {
  // Dates are written in the language of the page.
  void locale.value
  return grouped.value ? projectSections(rows.value, sort.value, t, WHOLE) : daySections(rows.value, sort.value, t, new Date(), !filtered.value)
})
const projectName = computed(() => {
  if (!project.value) return ""
  if (project.value === NO_PROJECT) return t("lab.history.noProject")
  const chosen = projectOptions.value.find((p) => p.id === project.value)
  // Before the projects are read its id stands for the name.
  return chosen && chosen.name !== chosen.id ? chosen.name : ""
})
const monthName = computed(() => months.value.find(({ value }) => value === month.value)?.label || "")
const hint = computed(() => (projectName.value ? t("history.searchIn", { name: projectName.value }) : t("history.search")))
const nothing = computed(() => {
  if (reading.value) return line.value
  if (filtered.value) return t("sessions.noMatch", { query: search.value.trim() })
  if (narrowed.value) return t("history.noneHere")
  if (away.value) return t("marks.count", { n: away.value })
  return t(project.value ? "lab.history.projectEmpty" : "sessions.noSaved")
})

// One whose machine is away has no other id than its name.
const asksOfRow = (row) => asksOf(waiting.all.value, row.live?.runtime_id || row.key).filter((ask) => !ask.drive)
const isOpen = (row) => columns.value === 2 && [`session:${row.key}`, `attach:${row.live?.runtime_id}`].includes(tabs.activeId)

function open(row) {
  if (row.damage) chosenKey.value = row.key
  else if (row.live) resume(row)
  else view(row)
}

function everywhere() {
  narrowing.clear()
  project.value = ""
}

function startChoosing() {
  filtering.value = false
  choosing.value = true
}

function openDeleted() {
  filtering.value = false
  showDeleted.value = true
}

function takeIn() {
  filtering.value = false
  return importFile()
}

async function run(command) {
  const row = chosen.value
  // The sheet shows how far a resume is; anything else is done without it.
  if (command.startsWith("resume")) await resume(row, command === "resume" ? "chat" : "both")
  else act(command, row)
  chosenKey.value = ""
}

function refresh() {
  filtering.value = false
  void projects.load({ force: true })
  return fetchSessions(true)
}
const pull = usePullDown(scroller, refresh)
const held = computed(() => pull.pulled.value > 0 && !pull.busy.value)

/** Read on when less than `AHEAD` px are left below; after a failure only the button does. */
function readAhead() {
  const el = scroller.value
  if (el && !moreError.value && el.scrollHeight - el.scrollTop - el.clientHeight < AHEAD) more()
}
// Kept as the user moves: while the page goes away the list is already higher and has moved.
let top = place?.top || 0
function onScroll() {
  top = scroller.value.scrollTop
  readAhead()
}
watch([loading, adding, () => rows.value.length], readAhead, { flush: "post" })

watch(loading, (now) => {
  if (!now && !error.value && !project.value && !filtered.value && !narrowed.value) everything.value = total.value
})
watch(filtering, (now) => {
  if (now) void projects.load()
})
// Beside an open session the list stays on the screen while sessions start and end.
watch(
  () => [...conversations.liveBySavedName.keys()].sort().join("\n"),
  () => fetchSessions(),
)

onMounted(async () => {
  if (!place) return
  await nextTick()
  if (scroller.value) scroller.value.scrollTop = place.top
})
onBeforeUnmount(() => {
  places.leave(project.value, { ...list.leave(), top })
})
</script>
