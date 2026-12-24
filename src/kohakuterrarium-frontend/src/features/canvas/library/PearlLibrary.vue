<template>
  <div ref="root" class="pearl-library kt-v2" data-test="pearl-library">
    <div class="pearl-kinds bg-warm-50 dark:bg-warm-950">
      <button v-for="k in ['', ...KINDS]" :key="k" type="button" class="chip" :class="kind === k ? 'chip-iolite' : 'chip-warm hover:bg-warm-200 dark:hover:bg-warm-700'" :aria-pressed="kind === k" :data-test="`pearl-kind-${k || 'all'}`" @click="kind = k">{{ k ? t(`pearl.kind.${k}`) : t("library.allKinds") }}</button>
    </div>

    <div v-if="error" class="rounded border border-coral/40 px-3 py-2 kt-text-caption text-coral" role="alert">{{ error }}</div>
    <div v-else-if="!pearls.length && busy" class="pearl-library-note">{{ t("common.loading") }}</div>
    <div v-else-if="!pearls.length" class="pearl-library-note" data-test="pearl-library-empty">
      <b>{{ filtered ? t("pearl.library.noMatch") : t("pearl.empty") }}</b>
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
            <small>{{ [projectOf(pearl), t(`pearl.kind.${pearl.kind}`), t("pearl.version", { n: pearl.latest })].filter(Boolean).join(" · ") }}</small>
            <small>{{ opening === pearl ? t("pearl.library.opening") : [whenOf(pearl), t("pearl.library.by", { name: pearl.creature })].filter(Boolean).join(" · ") }}</small>
            <small :title="sessionOf(pearl)">{{ sessionOf(pearl) }}</small>
          </span>
        </button>
        <button type="button" class="pearl-tile-delete" :title="t('common.delete')" :aria-label="`${t('common.delete')}: ${pearl.title || t('pearl.name')}`" :data-test="`pearl-delete-${pearl.pearl_id}`" @click="remove(pearl)"><span class="i-carbon-trash-can" /></button>
      </li>
    </ul>

    <div v-if="unread" class="pearl-library-note" role="status" data-test="pearl-library-unread">{{ t("pearl.library.unread", { n: unread }) }}</div>
    <button v-if="pearls.length < total" type="button" class="btn-secondary self-center" data-test="pearl-library-more" :disabled="busy" @click="more">{{ t("pearl.library.more", { n: total - pearls.length }) }}</button>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { pearlIcon } from "@/features/canvas/cards/pearlText"
import { useLibraryPlaceStore } from "@/features/canvas/library/libraryPlace"
import { openPearl } from "@/features/canvas/library/openPearl"
import { pearlsAPI, savedPicture } from "@/features/canvas/store/pearlsApi"
import { plainLine } from "@/features/chat/message/plainText"
import { historyRow, knownBy } from "@/features/history/list/historyRows"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/**
 * What the creatures of every session made, running or not, changed last first.
 * `query` searches titles, creatures, sessions and projects; a click opens the pearl
 * in its session, and one can be deleted. `load(true)` looks for new sessions too. Emits how many there are.
 * Leaving keeps the place for the next time with the same `query`.
 */
const props = defineProps({ query: { type: String, default: "" } })
const emit = defineEmits(["count"])

const PAGE = 60
const KINDS = ["page", "doc", "code", "image"]

const { t, locale } = useI18n()
const places = useLibraryPlaceStore()
const kept = places.returnTo()
const place = kept?.query === props.query ? kept : null
const root = ref(null)
const pearls = ref(place?.found.pearls || [])
const sessions = ref(place?.found.sessions || {})
const total = ref(place?.found.total || 0)
const unread = ref(0)
const kind = ref(place?.kind || "")
const busy = ref(false)
const error = ref("")
const opening = ref(null)
const broken = reactive(new Set())
let everything = kept?.everything ?? null
let shown = Math.max(PAGE, pearls.value.length)
let request = 0
let timer = null

const filtered = computed(() => !!props.query.trim() || !!kind.value)

const sessionOf = (pearl) => knownBy(historyRow(sessions.value[pearl.session]))
const idOf = ({ session, creature, pearl_id: id }) => `${session}/${creature}/${id}`
const projectOf = (pearl) => sessions.value[pearl.session].project?.name || ""
const whenOf = (pearl) => relativeTime((pearl.made_at || NaN) * 1000, locale.value)

/** The first `shown` pearls, or those after `before`: one answer may hold fewer than asked. */
async function read(refresh, before = []) {
  const known = new Set(before.map(idOf))
  const found = { pearls: [...before], sessions: before.length ? { ...sessions.value } : {} }
  for (let offset = before.length; offset < shown; ) {
    const answer = await pearlsAPI.everywhere({ search: props.query.trim(), kind: kind.value || undefined, limit: shown - offset, offset, refresh })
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
      if (!filtered.value) emit("count", (everything = found.total))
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
    if (!error.value && !sessions.value[pearl.session]) ElMessage.warning(t("pearl.library.gone"))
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

watch(
  () => props.query,
  () => {
    shown = PAGE
    clearTimeout(timer)
    timer = setTimeout(load, 250)
  },
)
watch(kind, () => {
  shown = PAGE
  load()
})
onMounted(async () => {
  if (everything !== null) emit("count", everything)
  void load()
  await nextTick()
  if (place && root.value) root.value.parentElement.scrollTop = place.top
})
onBeforeUnmount(() => {
  const found = { pearls: pearls.value, sessions: sessions.value, total: total.value }
  places.leave({ query: props.query, kind: kind.value, everything, found, top: root.value.parentElement?.scrollTop || 0 })
  request++
  clearTimeout(timer)
})
defineExpose({ load })
</script>

<style scoped>
.pearl-library {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
/* Stays above the pearls: the frame this scrolls in has a padding of 0.75rem. */
.pearl-kinds {
  position: sticky;
  z-index: 2;
  top: -0.75rem;
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  margin: -0.75rem -0.75rem -0.5rem;
  padding: 0.75rem 0.75rem 0.5rem;
}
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
.pearl-library-note {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding: 1.5rem 1rem;
  color: var(--color-text-muted);
  font-size: var(--kt-fs-body);
  text-align: center;
}
.pearl-library-note b {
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
  height: 6.5rem;
  overflow: hidden;
  border-bottom: 1px solid var(--color-border);
  background: var(--kg-wash-iolite);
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
  -webkit-line-clamp: 5;
  overflow-wrap: anywhere;
  color: var(--color-text-muted);
  font-size: var(--kt-fs-caption);
  line-height: 1.5;
}
.pearl-tile-code {
  font-family: var(--font-mono, monospace);
  white-space: pre-wrap;
}
.pearl-tile-icon {
  color: var(--kg-ink-iolite);
  font-size: 1.75rem;
}
.pearl-tile-words {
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
</style>
