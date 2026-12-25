<template>
  <div class="h-full min-h-0 flex flex-col kt-text-caption" data-test="creature-memory">
    <div v-if="!creature" class="px-3 py-6 text-center text-warm-400">{{ t("memory.noCreature") }}</div>
    <template v-else>
      <div v-if="away" class="shrink-0 px-3 py-1.5 kt-text-caption leading-relaxed text-warm-500" role="status" data-test="memory-away">{{ t("memory.away", { machine: away }) }}</div>
      <div v-if="error" class="shrink-0 px-3 py-1 kt-text-caption text-coral" role="alert">{{ error }}</div>
      <div v-if="notes.length > MANY" class="shrink-0 px-3 pt-2">
        <input v-model="words" type="search" :placeholder="t('memory.find')" :aria-label="t('memory.find')" class="kt-memory-field" data-test="memory-find" @keydown.esc.stop.prevent="words = ''" />
      </div>
      <div class="flex-1 min-h-0 overflow-y-auto px-3 py-2 flex flex-col gap-1.5">
        <div v-if="notes.length && !found.length" class="py-4 px-2 text-center text-warm-400" role="status">{{ t("memory.notFound") }}</div>
        <div v-for="one in keptFor?.former || []" :key="one.folder" class="rounded-md kt-v2-line border px-2 py-1.5 kt-text-caption leading-relaxed text-warm-600 dark:text-warm-300" data-test="memory-former">
          {{ t("memory.former", { name: one.name, count: one.notes }) }}
          <button class="text-iolite dark:text-iolite-light hover:underline" :title="one.folder" data-test="memory-take-over" @click="takeOver(one.folder)">{{ t("memory.former.take") }}</button>
        </div>
        <div v-if="!notes.length && !loading && !adding && !keptFor?.former?.length" class="py-4 px-2 text-center text-warm-400">
          <div class="text-warm-500">{{ t("memory.empty") }}</div>
          <div class="mt-1 kt-text-caption leading-relaxed">{{ t("memory.emptyHint", { name: creature }) }}</div>
        </div>
        <MemoryNote v-for="note in own" :key="`${creature}:${note.name}`" :ref="(row) => keep(note, row)" :note="note" :write="write" :read-earlier="readEarlier" :can-share="hasTeam" :can-keep="!!keptFor" />
        <template v-if="team.length">
          <div class="mt-1.5 kt-text-micro text-warm-500" :title="t('memory.team.hint')" data-test="memory-team">{{ t("memory.team.title") }}</div>
          <MemoryNote v-for="note in team" :key="`team:${creature}:${note.name}`" :ref="(row) => keep(note, row)" :note="note" :write="write" :read-earlier="readEarlier" :can-keep="!!keptFor" :can-leave="!hasOwn(note)" />
        </template>
        <template v-if="kept.length">
          <div class="mt-1.5 kt-text-micro text-warm-500" :title="t('memory.kept.hint')" data-test="memory-kept">{{ keptTitle }}</div>
          <MemoryNote v-for="note in kept" :key="`kept:${creature}:${note.name}`" :ref="(row) => keep(note, row)" :note="note" :write="write" :read-earlier="readEarlier" :can-share="hasTeam" :can-leave="!hasOwn(note)" />
          <div v-if="keptFor?.path" class="kt-text-micro leading-relaxed text-warm-500" data-test="memory-files">
            {{ t("memory.kept.files") }} <span class="font-mono break-all select-all">{{ keptFor.path }}</span>
          </div>
        </template>
        <div v-if="keptFor?.unread?.length" class="kt-text-micro leading-relaxed text-amber-shadow dark:text-amber-light" role="status" data-test="memory-unread">{{ t("memory.unread", { files: keptFor.unread.join(", ") }) }}</div>
        <template v-if="gone.length">
          <button class="mt-1.5 self-start flex items-center gap-1 kt-text-micro text-warm-500 hover:text-iolite" :aria-expanded="showGone" data-test="memory-gone" @click="showGone = !showGone"><span :class="showGone ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" />{{ t("memory.gone", { count: gone.length }) }}</button>
          <div v-for="note in showGone ? gone : []" :key="`gone:${note.where}:${note.name}`" class="rounded-md kt-v2-line border px-2 py-1.5" :data-gone-note="note.name">
            <div class="flex items-center gap-1.5">
              <span class="min-w-0 flex-1 font-mono kt-text-body text-warm-500 truncate" :title="note.name">{{ note.name }}</span>
              <button class="kt-tap-around shrink-0 kt-text-micro text-iolite dark:text-iolite-light hover:underline" :aria-expanded="opened === note.name" data-test="memory-gone-show" @click="opened = opened === note.name ? '' : note.name">{{ t(opened === note.name ? "memory.less" : "memory.gone.show") }}</button>
            </div>
            <div class="kt-text-micro text-warm-400 break-words">{{ deletedBy(note) }}</div>
            <EarlierTexts v-if="opened === note.name" :read="() => readEarlier(note)" @take="putBack(note, $event)" />
          </div>
        </template>
      </div>
      <div v-if="stale.length" class="shrink-0 px-3 py-1.5 kt-text-caption leading-relaxed text-amber-shadow dark:text-amber-light" role="status" data-test="memory-stale">
        <div v-for="[said, there] in stale" :key="said">
          {{ t("memory.stale", { words: said }) }}
          <button v-for="one in there" :key="`${one.where}:${one.name}`" class="mr-2 font-mono text-iolite dark:text-iolite-light hover:underline" @click="correct(one)">{{ one.name }}</button>
        </div>
      </div>
      <div v-if="deleted" class="shrink-0 flex items-center gap-2 px-3 py-1.5 kt-text-caption text-warm-500" role="status" data-test="memory-deleted">
        <span class="truncate">{{ t("memory.deleted", { name: deleted.name }) }}</span>
        <button class="shrink-0 text-iolite dark:text-iolite-light hover:underline" @click="undo">{{ t("memory.undo") }}</button>
      </div>
      <div v-else-if="moved" class="shrink-0 flex items-center gap-2 px-3 py-1.5 kt-text-caption text-warm-500" role="status" data-test="memory-moved">
        <span class="min-w-0 flex"
          ><span class="truncate font-mono">{{ moved.name }}</span
          ><span class="shrink-0">: {{ t(`memory.for.${moved.where}`) }}</span></span
        >
        <button class="shrink-0 text-iolite dark:text-iolite-light hover:underline" @click="moveBack">{{ t("memory.undo") }}</button>
      </div>
      <form v-if="adding" class="shrink-0 kt-v2-line border-t px-3 py-2 flex flex-col gap-1.5" data-test="memory-new" @submit.prevent="add" @keydown.esc.stop.prevent="stopAdding">
        <input ref="nameInput" v-model="name" :placeholder="t('memory.name')" :aria-label="t('memory.name')" class="kt-memory-field font-mono" maxlength="200" />
        <textarea v-model="text" rows="3" :placeholder="t('memory.text')" :aria-label="t('memory.text')" class="kt-memory-field" @keydown.ctrl.enter.prevent="add" @keydown.meta.enter.prevent="add" />
        <div v-if="places.length > 1" class="flex flex-wrap gap-x-3 gap-y-1 kt-text-caption text-warm-600 dark:text-warm-300" role="radiogroup" :aria-label="t('memory.for')">
          <label v-for="one in places" :key="one" class="flex items-center gap-1 [@media(pointer:coarse)]:min-h-11"><input v-model="place" type="radio" class="accent-iolite" :value="one" :data-test="`memory-for-${one}`" />{{ t(`memory.for.${one}`) }}</label>
        </div>
        <MemoryConflict v-if="taken" :note="taken" exists @mine="add(taken)" @theirs="stopAdding" />
        <div v-else class="flex justify-end gap-1">
          <button type="button" class="h-6 px-2 rounded kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="stopAdding">{{ t("memory.cancel") }}</button>
          <button type="submit" class="h-6 px-2 rounded kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10 disabled:opacity-40" :disabled="!name.trim() || !text.trim()">{{ t("memory.save") }}</button>
        </div>
      </form>
      <button v-else class="shrink-0 kt-v2-line border-t px-3 py-2 flex items-center gap-1.5 kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/5" data-test="memory-add" @click="startAdding"><span class="i-carbon-add" />{{ t("memory.add") }}</button>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"

import { authorName } from "@/features/memory/author"
import EarlierTexts from "@/features/memory/EarlierTexts.vue"
import MemoryConflict from "@/features/memory/MemoryConflict.vue"
import MemoryNote from "@/features/memory/MemoryNote.vue"
import { useMemoryStore } from "@/features/memory/store/memory"
import { memoryAPI } from "@/features/memory/store/memoryApi"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useLocaleStore } from "@/platform/i18n/locale"
import { relativeTime } from "@/platform/time/relativeTime"
import { memoryKind } from "@/platform/ws/serverChanges/poller"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * The notes of one creature, to read, edit, add and delete; `revision` changes when they
 * may have. `away` names its machine while that is not connected.
 */
const props = defineProps({
  session: { type: String, default: "" },
  creature: { type: String, default: "" },
  revision: { type: [String, Number], default: 0 },
  away: { type: String, default: "" },
})

const t = useV2T()
const locale = useLocaleStore()
const memory = useMemoryStore()

const entry = computed(() => memory.getFor(props.session, props.creature))
const notes = computed(() => entry.value?.notes || [])
// Above this many notes there is a field to find one.
const MANY = 6
const words = ref("")
/** The notes that have every word in their name or text. */
const found = computed(() => {
  const wanted = notes.value.length > MANY ? words.value.toLowerCase().split(/\s+/).filter(Boolean) : []
  if (!wanted.length) return notes.value
  return notes.value.filter((note) => {
    const text = `${note.name}\n${note.text}`.toLowerCase()
    return wanted.every((word) => text.includes(word))
  })
})
const own = computed(() => found.value.filter((note) => note.where === "session"))
const hasOwn = ({ name }) => notes.value.some((note) => note.where === "session" && note.name === name)
const team = computed(() => found.value.filter((note) => note.where === "team"))
const kept = computed(() => found.value.filter((note) => note.where === "kept"))
// Whether others are in the graph, who would see a team note.
const hasTeam = computed(() => !!entry.value?.team)
// Whom kept notes are shared with; null where notes cannot be kept.
const keptFor = computed(() => entry.value?.kept || null)
const keptTitle = computed(() => (keptFor.value ? t(`memory.kept.${keptFor.value.kind}`, { name: keptFor.value.name }) : ""))
const loading = computed(() => !!entry.value?.loading)
const failed = ref("")
// The note deleted last, until the next change.
const deleted = ref(null)
// The note moved last, with where it was, until the next change.
const moved = ref(null)
// [words, notes that still have them], after the user replaced these words in another note.
const stale = ref([])
// The notes that were deleted, and which one shows what it said.
const gone = computed(() => entry.value?.gone || [])
const showGone = ref(false)
const opened = ref("")
const error = computed(() => failed.value || entry.value?.error || "")

/** Go on with the kept notes of a project whose folder was renamed. */
async function takeOver(folder) {
  failed.value = ""
  const { session, creature } = props
  try {
    await memory.takeOver(session, creature, folder)
  } catch (err) {
    if (props.session === session && props.creature === creature) failed.value = err?.response?.data?.detail || err?.message || String(err)
  }
}

/** Save or delete a note: the newer one that stopped it, null when done, undefined on an error. */
async function write(note) {
  failed.value = ""
  const { session, creature } = props
  const isShown = () => props.session === session && props.creature === creature
  const before = notes.value.find((known) => known.name === note.name && known.where === note.where)
  const from = note.base && notes.value.find((known) => known.change_id === note.base && known.where !== note.where)
  try {
    const { conflict: newer, stale: left } = await memory.write(session, creature, note)
    if (!isShown()) return undefined
    if (!newer) {
      deleted.value = note.text === null ? before : null
      moved.value = from ? { name: note.name, where: note.where, from: from.where } : null
      stale.value = byWords(left)
    }
    return newer
  } catch (err) {
    if (isShown()) failed.value = props.away ? t("memory.notSaved", { machine: props.away }) : err?.response?.data?.detail || err?.message || String(err)
    return undefined
  }
}

function byWords(left) {
  const found = new Map()
  for (const one of left) found.set(one.words, [...(found.get(one.words) || []), one])
  return [...found]
}

const rows = new Map()
const placeOf = ({ where, name }) => `${where}:${name}`
function keep(note, row) {
  if (row) rows.set(placeOf(note), row)
  else rows.delete(placeOf(note))
}

/** Open the note that still says what was replaced. */
async function correct(one) {
  words.value = ""
  await nextTick()
  rows.get(placeOf(one))?.edit()
}

const readEarlier = ({ name, where }) => memoryAPI.earlier(props.session, props.creature, name, where)

function deletedBy({ by, at }) {
  const who = authorName(by, t) || t("memory.by.creature")
  return t("memory.gone.by", { who, when: relativeTime(at * 1000, locale.locale) })
}

async function putBack({ name, where }, { text }) {
  if ((await write({ name, text, base: "", where })) === null) opened.value = ""
}

function undo() {
  const { name, text, where } = deleted.value
  deleted.value = null
  return write({ name, text, base: "", where })
}

function moveBack() {
  const { name, where, from } = moved.value
  const now = notes.value.find((known) => known.name === name && known.where === where)
  if (now) return write({ name, text: now.text, base: now.change_id, where: from })
  moved.value = null
}

const adding = ref(false)
const name = ref("")
const text = ref("")
const place = ref("session")
const places = computed(() => ["session", ...(hasTeam.value ? ["team"] : []), ...(keptFor.value ? ["kept"] : [])])
const taken = ref(null)
const nameInput = ref(null)

async function startAdding() {
  adding.value = true
  await nextTick()
  nameInput.value?.focus()
}

function stopAdding() {
  adding.value = false
  name.value = text.value = ""
  place.value = "session"
  taken.value = null
}

async function add(over = null) {
  if (!name.value.trim() || !text.value.trim()) return
  const newer = await write({
    name: name.value.trim(),
    text: text.value,
    base: over?.change_id || "",
    where: places.value.includes(place.value) ? place.value : "session",
  })
  if (newer) taken.value = newer
  else if (newer === null) stopAdding()
}

watch([name, place], () => (taken.value = null))
watch(
  () => [props.session, props.creature],
  () => {
    failed.value = ""
    words.value = ""
    deleted.value = moved.value = null
    stale.value = []
    showGone.value = false
    opened.value = ""
    stopAdding()
  },
)
watch(
  () => [props.session, props.creature, props.revision, props.away],
  () => memory.load(props.session, props.creature),
  { immediate: true },
)
useServerChanged(
  () => [memoryKind(props.session, props.creature)],
  () => memory.load(props.session, props.creature),
)
</script>

<style>
.kt-memory-field {
  @apply w-full min-w-0 rounded border border-solid border-warm-300 dark:border-warm-700 bg-transparent px-1.5 py-1 text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite;
  font-size: var(--kt-fs-body);
}
</style>
