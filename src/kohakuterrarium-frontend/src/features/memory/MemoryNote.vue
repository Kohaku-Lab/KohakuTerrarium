<template>
  <div ref="box" class="rounded-md kt-v2-line border px-2 py-1.5" :data-note="note.name" :data-where="note.where">
    <div class="flex items-center gap-1.5">
      <span class="min-w-0 font-mono kt-text-body text-iolite dark:text-iolite-light truncate" :title="note.name">{{ note.name }}</span>
      <span v-if="note.secret" class="shrink-0 i-carbon-warning-alt kt-text-body text-amber-shadow dark:text-amber-light" :title="t(`memory.secret.${note.secret}`)" :aria-label="t(`memory.secret.${note.secret}`)" role="img" data-test="memory-secret" />
      <span v-if="note.after_web" class="shrink-0 i-carbon-link kt-text-body text-warm-400" :title="t('memory.afterWeb')" :aria-label="t('memory.afterWeb')" role="img" data-test="memory-web" />
      <span class="flex-1" />
      <template v-if="!editing">
        <button v-if="canShare" class="shrink-0 p-0.5 text-warm-400 hover:text-iolite" :title="t('memory.share')" :aria-label="t('memory.share')" data-test="memory-share" @click="move('team', note)"><span class="block i-carbon-user-multiple" /></button>
        <button v-if="canKeep" class="shrink-0 p-0.5 text-warm-400 hover:text-iolite" :title="t('memory.keep')" :aria-label="t('memory.keep')" data-test="memory-keep" @click="move('kept', note)"><span class="block i-carbon-bookmark" /></button>
        <button v-if="canLeave" class="shrink-0 p-0.5 text-warm-400 hover:text-iolite" :title="t('memory.here')" :aria-label="t('memory.here')" data-test="memory-here" @click="move('session', note)"><span class="block i-carbon-chat" /></button>
        <button class="shrink-0 p-0.5 text-warm-400 hover:text-iolite" :title="t('memory.edit')" :aria-label="t('memory.edit')" data-test="memory-edit" @click="edit"><span class="block i-carbon-edit" /></button>
        <button class="shrink-0 p-0.5 text-warm-400 hover:text-coral" :title="t('memory.delete')" :aria-label="t('memory.delete')" data-test="memory-delete" @click="remove(note)"><span class="block i-carbon-trash-can" /></button>
      </template>
    </div>
    <div v-if="facts || note.earlier" class="kt-text-micro text-warm-400 break-words">
      <span data-test="memory-facts">{{ facts }}</span>
      <button v-if="note.earlier && !editing" class="ml-2 text-iolite dark:text-iolite-light hover:underline" :class="before && 'underline'" :aria-expanded="before" data-test="memory-earlier" @click="before = !before">{{ t("memory.earlier") }}</button>
    </div>
    <template v-if="editing">
      <textarea ref="field" v-model="draft" :rows="rows" :aria-label="note.name" class="kt-memory-field mt-1" @keydown.ctrl.enter.prevent="save()" @keydown.meta.enter.prevent="save()" @keydown.esc.stop.prevent="stop" />
      <MemoryConflict v-if="newer" :note="newer" @mine="save(newer)" @theirs="stop" />
      <div v-else class="mt-1 flex justify-end gap-1">
        <button class="h-6 px-2 rounded kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="stop">{{ t("memory.cancel") }}</button>
        <button class="h-6 px-2 rounded kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10 disabled:opacity-40" :disabled="!draft.trim()" data-test="memory-save" @click="save()">{{ t("memory.save") }}</button>
      </div>
    </template>
    <template v-else>
      <div class="mt-0.5 kt-text-body text-warm-600 dark:text-warm-300 whitespace-pre-wrap break-words" :class="long && !all ? 'line-clamp-6' : ''">{{ note.text }}</div>
      <button v-if="long" class="mt-0.5 kt-text-micro text-iolite dark:text-iolite-light hover:underline" @click="all = !all">{{ all ? t("memory.less") : t("memory.more") }}</button>
      <MemoryConflict v-if="newer" :note="newer" :exists="newer.where !== note.where" @mine="again(newer)" @theirs="newer = null" />
      <EarlierTexts v-if="before" :key="note.change_id" :now="note.text" :read="() => readEarlier(note)" @take="takeBack($event, note)" />
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from "vue"

import { authorName } from "@/features/memory/author"
import EarlierTexts from "@/features/memory/EarlierTexts.vue"
import MemoryConflict from "@/features/memory/MemoryConflict.vue"
import { useV2T } from "@/features/session/model/v2Strings"
import { useLocaleStore } from "@/platform/i18n/locale"
import { relativeTime } from "@/platform/time/relativeTime"

/** One note; `write` saves it and answers with the newer note that stopped it, `readEarlier` has what it said before. `canShare` with the team, `canKeep` for later sessions, `canLeave` these for this session alone. */
const props = defineProps({
  note: { type: Object, required: true },
  write: { type: Function, required: true },
  readEarlier: { type: Function, required: true },
  canShare: { type: Boolean, default: false },
  canKeep: { type: Boolean, default: false },
  canLeave: { type: Boolean, default: false },
})

const LONG_LINES = 6
const LONG_CHARS = 420

const t = useV2T()
const locale = useLocaleStore()

const lines = computed(() => props.note.text.split("\n").length)
const long = computed(() => lines.value > LONG_LINES || props.note.text.length > LONG_CHARS)
const all = ref(false)
const facts = computed(() => [authorName(props.note.by, t), relativeTime(props.note.at * 1000, locale.locale)].filter(Boolean).join(" · "))

const editing = ref(false)
const draft = ref("")
const base = ref("")
const rows = ref(3)
const newer = ref(null)
const field = ref(null)
const box = ref(null)
// Whether what it said before is shown.
const before = ref(false)

async function edit() {
  draft.value = props.note.text
  base.value = props.note.change_id
  rows.value = Math.min(12, Math.max(3, lines.value + 1))
  newer.value = null
  editing.value = true
  await nextTick()
  box.value?.scrollIntoView?.({ block: "nearest" })
  field.value?.focus()
}
defineExpose({ edit })

function stop() {
  editing.value = false
  newer.value = null
}

async function save(over = null) {
  if (!draft.value.trim()) return
  const answer = await props.write({
    name: props.note.name,
    text: draft.value,
    base: over?.change_id || base.value,
    where: props.note.where,
  })
  if (answer) newer.value = answer
  else if (answer === null) stop()
}

// What a newer note stopped, to do over it when the user says so.
let again = () => {}

async function remove(seen) {
  again = remove
  const { name, change_id: base, where } = seen
  newer.value = (await props.write({ name, text: null, base, where })) || null
}

async function takeBack(old, seen) {
  again = (over) => takeBack(old, over)
  const { name, where } = props.note
  newer.value = (await props.write({ name, text: old.text, base: seen.change_id, where })) || null
}

async function move(where, seen) {
  again = (over) => move(where, over)
  const { name, text } = props.note
  newer.value = (await props.write({ name, text, base: seen.change_id, where })) || null
}
</script>
