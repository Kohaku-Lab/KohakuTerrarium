<template>
  <div class="pearl-library kt-v2" data-test="pearl-library">
    <div class="flex flex-wrap gap-1">
      <button v-for="k in ['', ...KINDS]" :key="k" type="button" class="chip" :class="kind === k ? 'chip-iolite' : 'chip-warm hover:bg-warm-200 dark:hover:bg-warm-700'" :aria-pressed="kind === k" :data-test="`pearl-kind-${k || 'all'}`" @click="kind = k">{{ k ? t(`pearl.kind.${k}`) : t("library.allKinds") }}</button>
    </div>

    <div v-if="error" class="rounded border border-coral/40 px-3 py-2 text-[12px] text-coral" role="alert">{{ error }}</div>
    <div v-else-if="!pearls.length && busy" class="pearl-library-note">{{ t("common.loading") }}</div>
    <div v-else-if="!pearls.length" class="pearl-library-note" data-test="pearl-library-empty">
      <b>{{ filtered ? t("pearl.library.noMatch") : t("pearl.empty") }}</b>
      <span v-if="!filtered">{{ t("pearl.emptyHint") }}</span>
    </div>

    <ul v-if="pearls.length" class="pearl-grid">
      <li v-for="pearl in pearls" :key="`${pearl.session}/${pearl.creature}/${pearl.pearl_id}`">
        <button type="button" class="pearl-tile" :disabled="!!opening" :aria-busy="opening === pearl" :data-test="`pearl-tile-${pearl.pearl_id}`" @click="open(pearl)">
          <span class="pearl-tile-look" aria-hidden="true">
            <img v-if="pearl.kind === 'image' && !broken.has(pearl.artifact)" :src="pictureOf(pearl)" loading="lazy" alt="" @error="broken.add(pearl.artifact)" />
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
      </li>
    </ul>

    <div v-if="unread" class="pearl-library-note" role="status" data-test="pearl-library-unread">{{ t("pearl.library.unread", { n: unread }) }}</div>
    <button v-if="pearls.length < total" type="button" class="btn-secondary self-center" data-test="pearl-library-more" :disabled="busy" @click="more">{{ t("pearl.library.more", { n: total - pearls.length }) }}</button>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { pearlIcon } from "@/features/canvas/cards/pearlText"
import { openPearl } from "@/features/canvas/library/openPearl"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { plainLine } from "@/features/chat/message/plainText"
import { historyRow } from "@/features/history/list/historyRows"
import { useI18n } from "@/platform/i18n/i18n"
import { relativeTime } from "@/platform/time/relativeTime"

/**
 * What the creatures of every session made, running or not, changed last first.
 * `query` searches titles, creatures, sessions and projects; a click opens the pearl
 * in its session. `load(true)` looks for new sessions too. Emits how many there are.
 */
const props = defineProps({ query: { type: String, default: "" } })
const emit = defineEmits(["count"])

const PAGE = 60
const KINDS = ["page", "doc", "code", "image"]

const { t, locale } = useI18n()
const pearls = ref([])
const sessions = ref({})
const total = ref(0)
const unread = ref(0)
const kind = ref("")
const busy = ref(false)
const error = ref("")
const opening = ref(null)
const broken = reactive(new Set())
let shown = PAGE
let request = 0
let timer = null

const filtered = computed(() => !!props.query.trim() || !!kind.value)

const sessionOf = (pearl) => historyRow(sessions.value[pearl.session]).label
const projectOf = (pearl) => sessions.value[pearl.session].project?.name || ""
const whenOf = (pearl) => relativeTime((pearl.made_at || NaN) * 1000, locale.value)
const pictureOf = ({ session, artifact }) => `/api/sessions/${encodeURIComponent(session)}/artifacts/${artifact.split("/").map(encodeURIComponent).join("/")}`

async function load(refresh = false) {
  clearTimeout(timer)
  const mine = ++request
  busy.value = true
  try {
    const search = props.query.trim()
    // Each answer reads some more session files; what running sessions add meanwhile can wait.
    let left = Infinity
    let before
    do {
      before = left
      const found = await pearlsAPI.everywhere({ search, kind: kind.value || undefined, limit: shown, refresh })
      if (mine !== request) return
      refresh = false
      error.value = ""
      pearls.value = found.pearls
      sessions.value = found.sessions
      total.value = found.total
      unread.value = left = found.unread
      if (!filtered.value) emit("count", found.total)
    } while (left && left < before)
    unread.value = 0
  } catch (err) {
    if (mine !== request) return
    unread.value = 0
    error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (mine === request) busy.value = false
  }
}

function more() {
  shown += PAGE
  return load()
}

async function open(pearl) {
  if (opening.value) return
  opening.value = pearl
  try {
    await openPearl(pearl, sessions.value[pearl.session])
  } catch (err) {
    ElMessage.error(t("sessions.resumeFailed", { message: err?.response?.data?.detail || err?.message || String(err) }))
  } finally {
    opening.value = null
  }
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
onMounted(load)
onBeforeUnmount(() => {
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
.pearl-library-note {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding: 1.5rem 1rem;
  color: var(--color-text-muted);
  font-size: 0.8125rem;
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
  font-size: 0.6875rem;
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
  font-size: 0.875rem;
  font-weight: 600;
}
.pearl-tile-words small {
  color: var(--color-text-muted);
  font-size: 0.75rem;
}
</style>
