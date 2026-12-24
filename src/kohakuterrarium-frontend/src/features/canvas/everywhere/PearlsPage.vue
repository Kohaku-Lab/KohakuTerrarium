<template>
  <div ref="root" class="kt-tap kt-v2 kt-v2-canvas h-full overflow-y-auto" data-test="pearls">
    <div class="max-w-5xl mx-auto px-4 sm:px-6 pb-5 flex flex-col gap-3">
      <div class="kt-v2-canvas sticky top-0 z-2 [@media(max-height:480px)]:static flex flex-col gap-3 pb-2" :class="isCompact ? 'pt-2.5' : 'pt-5'">
        <header v-if="!isCompact" class="flex items-center gap-3">
          <h1 class="kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ t("pearl.list.title") }}</h1>
          <span v-if="everything > gone.size" class="kt-text-caption font-mono text-warm-500" data-test="pearls-count">{{ everything - gone.size }}</span>
          <span class="flex-1" />
          <button type="button" :class="AGAIN" :disabled="busy" :title="t('common.refresh')" :aria-label="t('common.refresh')" data-test="pearls-refresh" @click="load(true)"><span class="i-carbon-renew" :class="busy ? 'animate-spin' : ''" /></button>
        </header>
        <div class="flex items-center gap-2" role="search">
          <label class="kt-v2-edge kt-v2-card flex-1 min-w-0 flex items-center gap-2 px-3 focus-within:!border-iolite" :class="isCompact ? '!rounded-xl h-11' : '!rounded-lg h-9'">
            <span class="i-carbon-search shrink-0 text-warm-400" />
            <input v-model="query" type="text" enterkeyhint="search" autocomplete="off" spellcheck="false" class="flex-1 min-w-0 h-full text-ellipsis bg-transparent border-none outline-none text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :class="isCompact ? 'kt-text-emphasis' : 'kt-text-body'" :placeholder="t('pearl.list.search')" :aria-label="t('pearl.list.search')" data-test="pearls-search" data-control="pearls.search" @keydown.escape="query = ''" />
            <button v-if="query" type="button" class="kt-tap-around shrink-0 flex text-warm-500" :aria-label="t('common.clear')" @click="query = ''"><span class="i-carbon-close" /></button>
          </label>
          <button v-if="byProject && isCompact" type="button" class="shrink-0 w-11 h-11 rounded-xl border-0 flex items-center justify-center kt-text-title" :class="project ? 'bg-iolite text-white active:bg-iolite-shadow' : 'bg-transparent text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800'" :aria-label="[t('lab.history.project'), project && nameOf(project)].filter(Boolean).join(': ')" aria-haspopup="dialog" data-test="pearls-project" @click="choosing = true"><span class="i-carbon-settings-adjust" /></button>
          <button v-if="isCompact" type="button" :class="AGAIN" :disabled="busy" :aria-label="t('common.refresh')" data-test="pearls-refresh" @click="load(true)"><span class="i-carbon-renew" :class="busy ? 'animate-spin' : ''" /></button>
        </div>
        <div class="flex flex-wrap items-center gap-1">
          <Segments v-model="kind" :options="['', ...KINDS].map((k) => ({ id: k, label: t(`pearl.kind.${k || 'all'}`) }))" test-id="pearl-kind" />
          <el-select v-if="byProject && !isCompact" v-model="project" :placeholder="t('lab.history.allProjects')" size="small" placement="bottom-end" class="!w-44 ml-auto" :aria-label="t('lab.history.project')" data-test="pearls-project">
            <el-option value="" :label="t('lab.history.allProjects')" />
            <el-option v-for="p in projects" :key="p.id" :value="p.id" :label="nameOf(p.id)" />
          </el-select>
        </div>
      </div>

      <div v-if="error" class="rounded border border-coral/40 px-3 py-2 kt-text-caption text-coral" role="alert">{{ error }}</div>
      <div v-else-if="!cards.length && busy" class="pearls-note">{{ t("common.loading") }}</div>
      <div v-else-if="!cards.length" class="pearls-note" data-test="pearls-empty">
        <b>{{ filtered ? t("pearl.list.noMatch") : t("pearl.empty") }}</b>
        <span v-if="!filtered">{{ t("pearl.emptyHint") }}</span>
      </div>

      <ul v-if="cards.length" class="pearl-grid">
        <li v-for="pearl in cards" :key="pearl.same_as" class="pearl-place">
          <div class="pearl-tile" :aria-busy="opening === pearl" :data-test="`pearl-tile-${pearl.pearl_id}`" @click="open(pearl)">
            <span class="pearl-tile-look" aria-hidden="true">
              <img v-if="pearl.kind === 'image' && !broken.has(pearl.artifact)" :src="savedPicture(pearl)" loading="lazy" alt="" @error="broken.add(pearl.artifact)" />
              <span v-else-if="pearl.excerpt" class="pearl-tile-text" :class="{ 'pearl-tile-code': pearl.kind === 'code', 'is-found': pearl.in_text.length }"
                ><template v-for="(part, i) in shownText(pearl)" :key="i"
                  ><mark v-if="part.hit">{{ part.text }}</mark
                  ><template v-else>{{ part.text }}</template></template
                ></span
              >
              <span v-else class="pearl-tile-icon" :class="pearlIcon(pearl.kind)" />
            </span>
            <span class="pearl-tile-words">
              <button type="button" class="pearl-tile-open kt-tap-around">{{ pearl.title || t("pearl.name") }}</button>
              <small class="pearl-tile-facts"
                ><button v-if="projectOf(pearl)" type="button" class="pearl-tile-project kt-tap-around" :title="projectOf(pearl).name" :data-test="`pearl-project-${pearl.pearl_id}`" @click.stop="project = projectOf(pearl).id">{{ projectOf(pearl).name }}</button><span v-for="(fact, i) in factsOf(pearl)" :key="i">{{ fact }}</span></small
              >
              <small
                >{{ whenOf(pearl) }}{{ whenOf(pearl) && " · " }}<span class="pearl-tile-by">{{ pearl.made_by === "user" ? t("pearl.list.byYou") : t("pearl.list.by", { name: pearl.creature }) }}</span
                ><span class="pearl-tile-maker">{{ pearl.made_by === "user" ? t("pearl.byYou") : pearl.creature }}</span></small
              >
              <small :title="sessionOf(pearl)">{{ sessionOf(pearl) }}</small>
              <small
                ><button type="button" class="pearl-tile-session kt-tap-around" :disabled="!!opening" :aria-label="`${t('pearl.openSession')}: ${pearl.title || t('pearl.name')}`" :data-test="`pearl-session-${pearl.pearl_id}`" @click.stop="openSession(pearl)">{{ t(opening === pearl ? "pearl.list.opening" : "pearl.openSession") }}</button></small
              >
            </span>
          </div>
          <button type="button" class="pearl-tile-delete" :title="t('common.delete')" :aria-label="`${t('common.delete')}: ${pearl.title || t('pearl.name')}`" :data-test="`pearl-delete-${pearl.pearl_id}`" @click="remove(pearl)"><span class="i-carbon-trash-can" /></button>
        </li>
      </ul>

      <div v-if="cut && !busy" class="pearls-note" role="status" data-test="pearls-cut">{{ t("pearl.list.cut", { n: cut }) }}</div>
      <div v-if="unread" class="pearls-note" role="status" data-test="pearls-unread">{{ t("pearl.list.unread", { n: unread }) }}</div>
      <button v-if="pearls.length < total" type="button" class="btn-secondary self-center" data-test="pearls-more" :disabled="busy" @click="more">{{ t("pearl.list.more", { n: total - pearls.length }) }}</button>
    </div>
    <AppSheet v-if="choosing" :title="t('lab.history.project')" test-id="pearls-project-sheet" @close="choosing = false">
      <ProjectRows :model-value="project" :projects="projects.filter((p) => p.id !== NO_PROJECT)" :none="projects.some((p) => p.id === NO_PROJECT) ? {} : null" :aria-label="t('lab.history.project')" @update:model-value="pickProject" />
    </AppSheet>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import Segments from "@/design/choice/Segments.vue"
import AppSheet from "@/design/sheet/AppSheet.vue"
import { settleDeletions } from "@/features/attention/deleteWithUndo"
import { pearlTab } from "@/features/canvas/alone/pearlTab"
import { pearlIcon } from "@/features/canvas/cards/pearlText"
import { deletePearl } from "@/features/canvas/deletion/deletePearl"
import { usePearlsPlaceStore } from "@/features/canvas/everywhere/pearlsPlace"
import { openPearl } from "@/features/canvas/everywhere/openPearl"
import { shownText } from "@/features/canvas/everywhere/shownText"
import { pearlsAPI, savedPicture } from "@/features/canvas/store/pearlsApi"
import { historyRow, knownBy } from "@/features/history/list/historyRows"
import ProjectRows from "@/features/history/list/touch/ProjectRows.vue"
import { NO_PROJECT } from "@/features/shell/store/projects"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/**
 * The page of the pearls: what the creatures of every session made, running or not, changed
 * last first, with one card for the unchanged copies in forks. The search also finds words
 * of the text and shows where; a click opens the pearl by itself, a button its newest session,
 * and one can be deleted from all of them. Coming back goes on where the user left.
 */
const props = defineProps({ tab: { type: Object, default: null } })

const PAGE = 60
const KINDS = ["page", "doc", "code", "image"]
const AGAIN = "kt-v2-edge kt-v2-panel shrink-0 h-8 px-2.5 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center justify-center disabled:opacity-50"

const { t, locale } = useI18n()
const { isCompact } = useDensity()
const places = usePearlsPlaceStore()
const tabs = useTabsStore()
const wanted = tabs.takeSearch(props.tab?.id)
const place = wanted ? null : places.returnTo()
const root = ref(null)
const query = ref(wanted || place?.query || "")
const pearls = ref(place?.found.pearls || [])
const sessions = ref(place?.found.sessions || {})
const total = ref(place?.found.total || 0)
// Those that have pearls, `{id, name}`.
const projects = ref(place?.found.projects || [])
const unread = ref(0)
// Pearls not found whose text is too long to be searched to its end.
const cut = ref(0)
// How many there are without a search or a kind.
const everything = ref(place?.everything || 0)
const kind = ref(place?.kind || "")
const project = ref(place?.project || "")
const choosing = ref(false)
// What was deleted and can still come back, by `same_as`.
const gone = reactive(new Set())
const busy = ref(false)
const error = ref("")
const opening = ref(null)
const broken = reactive(new Set())
let shown = Math.max(PAGE, pearls.value.length)
let request = 0
let timer = null

const filtered = computed(() => !!(query.value.trim() || kind.value || project.value))
// Whether there is a project to choose.
const byProject = computed(() => !!project.value || projects.value.length > 1)
const cards = computed(() => pearls.value.filter((pearl) => !gone.has(pearl.same_as)))

const sessionOf = (pearl) => knownBy(historyRow(sessions.value[pearl.session]))
const projectOf = (pearl) => sessions.value[pearl.session].project
const nameOf = (id) => (id === NO_PROJECT ? t("lab.history.noProject") : projects.value.find((p) => p.id === id)?.name || id)
/** What it is, after its project, the most telling first: a narrow tile leaves out the last. */
const factsOf = (pearl) => [t(`pearl.kind.${pearl.kind}`), t("pearl.version", { n: pearl.latest })]
const whenOf = (pearl) => relativeTime((pearl.made_at || NaN) * 1000, locale.value)

/** The first `shown` pearls, or those after `before`: one answer may hold fewer than asked. */
async function read(refresh, before = []) {
  const known = new Set(before.map((pearl) => pearl.same_as))
  const found = { pearls: [...before], sessions: before.length ? { ...sessions.value } : {} }
  for (let offset = before.length; offset < shown; ) {
    const answer = await pearlsAPI.everywhere({ search: query.value.trim(), kind: kind.value || undefined, project: project.value || undefined, limit: shown - offset, offset, refresh })
    refresh = false
    // What was made meanwhile moves the others on: one may come twice.
    found.pearls.push(...answer.pearls.filter((pearl) => !known.has(pearl.same_as)))
    answer.pearls.forEach((pearl) => known.add(pearl.same_as))
    Object.assign(found.sessions, answer.sessions)
    found.projects = answer.projects
    found.total = answer.total
    found.unread = answer.unread
    found.cut = answer.cut
    offset += answer.pearls.length
    if (!answer.pearls.length || offset >= answer.total) break
  }
  return found
}

function show(found) {
  error.value = ""
  pearls.value = found.pearls
  sessions.value = found.sessions
  // The chosen one keeps its name when its last pearl goes.
  const chosen = projects.value.filter((p) => p.id === project.value && !found.projects.some((one) => one.id === p.id))
  projects.value = [...found.projects, ...chosen]
  total.value = found.total
  cut.value = found.cut
}

const failed = (err) => (error.value = err?.response?.data?.detail || err?.message || String(err))

async function load(refresh = false) {
  clearTimeout(timer)
  const mine = ++request
  busy.value = true
  try {
    // Each answer reads some more session files; what running sessions add meanwhile can wait.
    let left = Infinity
    let before
    do {
      before = left
      const found = await read(refresh)
      if (mine !== request) return
      refresh = false
      show(found)
      unread.value = left = found.unread
      if (!filtered.value) everything.value = found.total
    } while (left && left < before)
    unread.value = 0
  } catch (err) {
    if (mine !== request) return
    unread.value = 0
    failed(err)
  } finally {
    if (mine === request) busy.value = false
  }
}

async function more() {
  const mine = ++request
  busy.value = true
  shown = pearls.value.length + PAGE
  try {
    const found = await read(false, pearls.value)
    if (mine !== request) return
    // Another number, or one that came twice: the list is not the one on view any more.
    if (found.total !== total.value || found.pearls.length < Math.min(shown, found.total)) await load()
    else show(found)
  } catch (err) {
    if (mine === request) failed(err)
  } finally {
    if (mine === request) busy.value = false
  }
}

function open(pearl) {
  tabs.openTab(pearlTab({ ...pearl, pearl: pearl.pearl_id }))
}

/** Go to where it was made, resuming that session when it does not run. */
async function openSession(pearl) {
  if (opening.value) return
  opening.value = pearl
  try {
    await openPearl(pearl, sessions.value[pearl.session])
  } catch (err) {
    if (err?.response?.status === 404) await load(true)
    if (!error.value && !sessions.value[pearl.session]) ElMessage.warning(t("pearl.list.gone"))
    else ElMessage.error(t("sessions.resumeFailed", { message: err?.response?.data?.detail || err?.message || String(err) }))
  } finally {
    opening.value = null
  }
}

/** Delete it from every session its card stands for; for some seconds it can come back. */
function remove(pearl) {
  gone.add(pearl.same_as)
  deletePearl(t, pearl, {
    sessions: pearl.in_sessions.length,
    back: () => gone.delete(pearl.same_as),
    async remove() {
      try {
        return await pearlsAPI.removeSaved(pearl)
      } finally {
        if (root.value) await load()
        gone.delete(pearl.same_as)
      }
    },
  })
}

function pickProject(id) {
  project.value = id
  choosing.value = false
}

watch(query, () => {
  shown = PAGE
  clearTimeout(timer)
  timer = setTimeout(load, 250)
})
watch([kind, project], () => {
  shown = PAGE
  load()
})
watch(
  () => props.tab?.search,
  (search) => {
    if (!search) return
    query.value = tabs.takeSearch(props.tab.id)
    kind.value = project.value = ""
  },
)
onMounted(async () => {
  void settleDeletions().then(() => load())
  await nextTick()
  if (place && root.value) root.value.scrollTop = place.top
})
onBeforeUnmount(() => {
  const found = { pearls: cards.value, sessions: sessions.value, projects: projects.value, total: total.value - gone.size }
  places.leave({ query: query.value, kind: kind.value, project: project.value, everything: everything.value - gone.size, found, top: root.value.scrollTop })
  request++
  clearTimeout(timer)
})
</script>

<style scoped>
.pearl-place {
  position: relative;
}
.pearl-tile-delete {
  position: absolute;
  right: 0.25rem;
  bottom: 0.375rem;
  display: grid;
  place-items: center;
  width: 1.75rem;
  height: 1.75rem;
  border: 0;
  border-radius: 0.5rem;
  background: none;
  color: var(--color-text-muted);
  font-size: var(--kt-fs-body);
  cursor: pointer;
}
.pearl-tile-delete:hover {
  color: var(--kg-ink-coral);
}
@media (hover: hover) and (pointer: fine) {
  .pearl-place:not(:hover, :focus-within) .pearl-tile-delete {
    opacity: 0;
  }
}
@media (pointer: coarse) {
  .pearl-tile-delete {
    right: 0;
    bottom: 0;
    width: 2.5rem;
    height: 2.5rem;
  }
}
.pearls-note {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding: 1.5rem 1rem;
  color: var(--color-text-muted);
  font-size: var(--kt-fs-body);
  text-align: center;
}
.pearls-note b {
  color: var(--color-text);
  font-weight: 600;
}
.pearl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(13.5rem, calc(50% - 0.4375rem)), 1fr));
  gap: 0.875rem;
  margin: 0;
  padding: 0;
  list-style: none;
}
.pearl-tile {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 0.75rem;
  background: var(--color-card);
  color: var(--color-text);
  text-align: left;
  cursor: pointer;
}
.pearl-tile:hover {
  border-color: var(--kg-edge-iolite);
}
.pearl-tile:has(.pearl-tile-open:focus-visible) {
  outline: 2px solid var(--kg-edge-iolite);
}
.pearl-tile[aria-busy="true"] {
  border-color: var(--kg-edge-iolite);
}
.pearl-tile-look {
  display: grid;
  flex: none;
  place-items: center;
  /* Four lines of an excerpt and the space around them. */
  height: calc(4lh + 1.625rem);
  overflow: hidden;
  border-bottom: 1px solid var(--color-border);
  background: var(--kg-wash-iolite);
  font-size: var(--kt-fs-caption);
  line-height: 1.5;
}
.pearl-tile-look img {
  width: 100%;
  height: 100%;
  min-height: 0;
  object-fit: cover;
}
.pearl-tile-text {
  display: -webkit-box;
  align-self: start;
  width: calc(100% - 1.75rem);
  margin: 0.75rem 0.875rem 0;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 4;
  overflow-wrap: anywhere;
  color: var(--color-text-muted);
}
.pearl-tile-text mark {
  background: none;
  color: var(--kg-ink-iolite);
  font-weight: 600;
}
.pearl-tile-code {
  display: block;
  /* No letter is cut either. */
  justify-self: start;
  max-width: round(down, 100% - 1.75rem, 1ch);
  max-height: 4lh;
  font-family: var(--font-mono, monospace);
  tab-size: 4;
  white-space: pre;
}
/* The words that were found are in view on the narrowest card too. */
.pearl-tile-code.is-found {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.pearl-tile-icon {
  color: var(--kg-ink-iolite);
  font-size: 1.75rem;
}
.pearl-tile-words {
  container-type: inline-size;
  min-width: 0;
  padding: 0.5625rem 0.75rem 0.6875rem;
  line-height: 1.5;
}
.pearl-tile-words > * {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
}
.pearl-tile-words button {
  min-width: 0;
  min-height: 0;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: inherit;
}
.pearl-tile-words .pearl-tile-session {
  color: var(--kg-ink-iolite);
  cursor: pointer;
}
.pearl-tile-words .pearl-tile-session:hover {
  text-decoration: underline;
}
.pearl-tile-words .pearl-tile-open {
  display: -webkit-box;
  outline: none;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow-wrap: anywhere;
  white-space: normal;
  font-size: var(--kt-fs-body);
  font-weight: 600;
}
/* The line beside the button that deletes. */
.pearl-tile-words small:last-child {
  padding-right: 1.25rem;
  white-space: normal;
  text-wrap: balance;
}
.pearl-tile-words small {
  color: var(--color-text-muted);
  font-size: var(--kt-fs-caption);
}
/* One line: what does not fit goes to a second one, which is not seen. */
.pearl-tile-words .pearl-tile-facts {
  display: flex;
  flex-wrap: wrap;
  height: 1lh;
}
.pearl-tile-facts > * {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
}
.pearl-tile-words .pearl-tile-project {
  cursor: pointer;
}
.pearl-tile-project:hover {
  color: var(--kg-ink-iolite);
}
/* A finger that means the card must not meet it; the filter above has it too. */
@media (pointer: coarse) {
  .pearl-tile-project {
    pointer-events: none;
  }
}
.pearl-tile-facts > :not(:first-child)::before {
  content: "\a0· ";
  white-space: pre;
}
.pearl-tile-maker {
  display: none;
}
@container (max-width: 11rem) {
  .pearl-tile-by {
    display: none;
  }
  .pearl-tile-maker {
    display: inline;
  }
}
</style>
