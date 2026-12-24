<template>
  <div ref="root" class="kt-tap kt-v2 kt-v2-canvas h-full overflow-y-auto" data-test="pearls">
    <div class="max-w-5xl mx-auto px-3 sm:px-6 pb-5 flex flex-col gap-3">
      <div class="kt-v2-canvas sticky top-0 z-2 [@media(max-height:480px)]:static flex flex-col gap-3 pb-2" :class="isCompact ? 'pt-2.5' : 'pt-5'">
        <header v-if="!isCompact" class="flex items-center gap-3">
          <h1 class="kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ t("pearl.list.title") }}</h1>
          <span v-if="everything" class="kt-text-caption font-mono text-warm-500" data-test="pearls-count">{{ everything }}</span>
          <span class="flex-1" />
          <button type="button" :class="AGAIN" :disabled="busy" :title="t('common.refresh')" :aria-label="t('common.refresh')" data-test="pearls-refresh" @click="load(true)"><span class="i-carbon-renew" :class="busy ? 'animate-spin' : ''" /></button>
        </header>
        <div class="flex items-center gap-2" role="search">
          <label class="kt-v2-edge kt-v2-card flex-1 min-w-0 flex items-center gap-2 px-3" :class="isCompact ? '!rounded-xl h-11' : '!rounded-lg h-9'">
            <span class="i-carbon-search shrink-0 text-warm-400" />
            <input v-model="query" type="search" enterkeyhint="search" autocomplete="off" spellcheck="false" class="flex-1 min-w-0 h-full text-ellipsis bg-transparent border-none outline-none text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :class="isCompact ? 'kt-text-emphasis' : 'kt-text-body'" :placeholder="t('pearl.list.search')" :aria-label="t('pearl.list.search')" data-test="pearls-search" @keydown.escape="query = ''" />
          </label>
          <button v-if="isCompact" type="button" :class="AGAIN" :disabled="busy" :aria-label="t('common.refresh')" data-test="pearls-refresh" @click="load(true)"><span class="i-carbon-renew" :class="busy ? 'animate-spin' : ''" /></button>
        </div>
        <div class="flex flex-wrap gap-1">
          <button v-for="k in ['', ...KINDS]" :key="k" type="button" class="chip" :class="kind === k ? 'chip-iolite' : 'chip-warm hover:bg-warm-200 dark:hover:bg-warm-700'" :aria-pressed="kind === k" :data-test="`pearl-kind-${k || 'all'}`" @click="kind = k">{{ t(`pearl.kind.${k || "all"}`) }}</button>
        </div>
      </div>

      <div v-if="error" class="rounded border border-coral/40 px-3 py-2 kt-text-caption text-coral" role="alert">{{ error }}</div>
      <div v-else-if="!pearls.length && busy" class="pearls-note">{{ t("common.loading") }}</div>
      <div v-else-if="!pearls.length" class="pearls-note" data-test="pearls-empty">
        <b>{{ filtered ? t("pearl.list.noMatch") : t("pearl.empty") }}</b>
        <span v-if="!filtered">{{ t("pearl.emptyHint") }}</span>
      </div>

      <ul v-if="pearls.length" class="pearl-grid">
        <li v-for="pearl in pearls" :key="idOf(pearl)" class="pearl-place">
          <button type="button" class="pearl-tile" :disabled="!!opening" :aria-busy="opening === pearl" :data-test="`pearl-tile-${pearl.pearl_id}`" @click="open(pearl)">
            <span class="pearl-tile-look" aria-hidden="true">
              <img v-if="pearl.kind === 'image' && !broken.has(pearl.artifact)" :src="savedPicture(pearl)" loading="lazy" alt="" @error="broken.add(pearl.artifact)" />
              <span v-else-if="pearl.excerpt" class="pearl-tile-text" :class="{ 'pearl-tile-code': pearl.kind === 'code' }">{{ pearl.kind === "doc" ? plainLine(pearl.excerpt) : pearl.excerpt }}</span>
              <span v-else class="pearl-tile-icon" :class="pearlIcon(pearl.kind)" />
            </span>
            <span class="pearl-tile-words">
              <b>{{ pearl.title || t("pearl.name") }}</b>
              <small class="pearl-tile-facts"
                ><span v-for="(fact, i) in factsOf(pearl)" :key="i">{{ fact }}</span></small
              >
              <small v-if="opening === pearl">{{ t("pearl.list.opening") }}</small>
              <small v-else
                >{{ whenOf(pearl) }}{{ whenOf(pearl) && " · " }}<span class="pearl-tile-by">{{ t("pearl.list.by", { name: pearl.creature }) }}</span
                ><span class="pearl-tile-maker">{{ pearl.creature }}</span></small
              >
              <small :title="sessionOf(pearl)">{{ sessionOf(pearl) }}</small>
            </span>
          </button>
          <button type="button" class="pearl-tile-delete" :title="t('common.delete')" :aria-label="`${t('common.delete')}: ${pearl.title || t('pearl.name')}`" :data-test="`pearl-delete-${pearl.pearl_id}`" @click="remove(pearl)"><span class="i-carbon-trash-can" /></button>
        </li>
      </ul>

      <div v-if="unread" class="pearls-note" role="status" data-test="pearls-unread">{{ t("pearl.list.unread", { n: unread }) }}</div>
      <button v-if="pearls.length < total" type="button" class="btn-secondary self-center" data-test="pearls-more" :disabled="busy" @click="more">{{ t("pearl.list.more", { n: total - pearls.length }) }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { pearlIcon } from "@/features/canvas/cards/pearlText"
import { usePearlsPlaceStore } from "@/features/canvas/everywhere/pearlsPlace"
import { openPearl } from "@/features/canvas/everywhere/openPearl"
import { pearlsAPI, savedPicture } from "@/features/canvas/store/pearlsApi"
import { plainLine } from "@/features/chat/message/plainText"
import { historyRow, knownBy } from "@/features/history/list/historyRows"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/**
 * The page of the pearls: what the creatures of every session made, running or not, changed
 * last first. The search finds titles, creatures, sessions and projects; a click opens the
 * pearl in its session, and one can be deleted. Coming back goes on where the user left.
 */
defineProps({ tab: { type: Object, default: null } })

const PAGE = 60
const KINDS = ["page", "doc", "code", "image"]
const AGAIN = "kt-v2-edge kt-v2-panel shrink-0 h-8 px-2.5 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center justify-center disabled:opacity-50"

const { t, locale } = useI18n()
const { isCompact } = useDensity()
const places = usePearlsPlaceStore()
const place = places.returnTo()
const root = ref(null)
const query = ref(place?.query || "")
const pearls = ref(place?.found.pearls || [])
const sessions = ref(place?.found.sessions || {})
const total = ref(place?.found.total || 0)
const unread = ref(0)
// How many there are without a search or a kind.
const everything = ref(place?.everything || 0)
const kind = ref(place?.kind || "")
const busy = ref(false)
const error = ref("")
const opening = ref(null)
const broken = reactive(new Set())
let shown = Math.max(PAGE, pearls.value.length)
let request = 0
let timer = null

const filtered = computed(() => !!query.value.trim() || !!kind.value)

const sessionOf = (pearl) => knownBy(historyRow(sessions.value[pearl.session]))
const idOf = ({ session, creature, pearl_id: id }) => `${session}/${creature}/${id}`
const projectOf = (pearl) => sessions.value[pearl.session].project?.name || ""
/** What it is, the most telling first: a narrow tile leaves out the last. */
const factsOf = (pearl) => [projectOf(pearl), t(`pearl.kind.${pearl.kind}`), t("pearl.version", { n: pearl.latest })].filter(Boolean)
const whenOf = (pearl) => relativeTime((pearl.made_at || NaN) * 1000, locale.value)

/** The first `shown` pearls, or those after `before`: one answer may hold fewer than asked. */
async function read(refresh, before = []) {
  const known = new Set(before.map(idOf))
  const found = { pearls: [...before], sessions: before.length ? { ...sessions.value } : {} }
  for (let offset = before.length; offset < shown; ) {
    const answer = await pearlsAPI.everywhere({ search: query.value.trim(), kind: kind.value || undefined, limit: shown - offset, offset, refresh })
    refresh = false
    // What was made meanwhile moves the others on: one may come twice.
    found.pearls.push(...answer.pearls.filter((pearl) => !known.has(idOf(pearl))))
    answer.pearls.forEach((pearl) => known.add(idOf(pearl)))
    Object.assign(found.sessions, answer.sessions)
    found.total = answer.total
    found.unread = answer.unread
    offset += answer.pearls.length
    if (!answer.pearls.length || offset >= answer.total) break
  }
  return found
}

function show(found) {
  error.value = ""
  pearls.value = found.pearls
  sessions.value = found.sessions
  total.value = found.total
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

async function open(pearl) {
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

/** Delete it after asking; the list goes on without it. */
async function remove(pearl) {
  const { deletePearl } = await import("@/features/canvas/deletion/deletePearl")
  const done = await deletePearl(t, pearl, { session: sessionOf(pearl), remove: () => pearlsAPI.removeSaved(pearl) })
  if (done) await load()
}

watch(query, () => {
  shown = PAGE
  clearTimeout(timer)
  timer = setTimeout(load, 250)
})
watch(kind, () => {
  shown = PAGE
  load()
})
onMounted(async () => {
  void load()
  await nextTick()
  if (place && root.value) root.value.scrollTop = place.top
})
onBeforeUnmount(() => {
  const found = { pearls: pearls.value, sessions: sessions.value, total: total.value }
  places.leave({ query: query.value, kind: kind.value, everything: everything.value, found, top: root.value.scrollTop })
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
.pearl-tile:hover:not(:disabled) {
  border-color: var(--kg-edge-iolite);
}
.pearl-tile:disabled {
  cursor: default;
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
  white-space: nowrap;
}
.pearl-tile-words b {
  display: -webkit-box;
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
.pearl-tile-facts > span {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pearl-tile-facts > span:not(:first-child)::before {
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
