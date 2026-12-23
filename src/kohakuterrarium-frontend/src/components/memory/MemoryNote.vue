<template>
  <div class="rounded-md border border-warm-200 dark:border-warm-700 px-2 py-1.5" :data-note="note.name">
    <div class="flex items-center gap-1.5">
      <span class="font-mono text-[11px] text-iolite dark:text-iolite-light truncate" :title="note.name">{{ note.name }}</span>
      <span v-if="note.secret" class="shrink-0 i-carbon-warning-alt text-xs text-amber-shadow dark:text-amber-light" :title="t(`memory.secret.${note.secret}`)" :aria-label="t(`memory.secret.${note.secret}`)" role="img" data-test="memory-secret" />
      <span v-if="note.after_web" class="shrink-0 i-carbon-earth text-xs text-warm-400" :title="t('memory.afterWeb')" :aria-label="t('memory.afterWeb')" role="img" data-test="memory-web" />
      <span class="flex-1" />
      <span class="shrink-0 text-[10px] text-warm-400">{{ facts }}</span>
      <template v-if="!editing">
        <button class="shrink-0 p-0.5 text-warm-400 hover:text-iolite" :title="t('memory.edit')" :aria-label="t('memory.edit')" data-test="memory-edit" @click="edit"><span class="block i-carbon-edit" /></button>
        <button class="shrink-0 p-0.5 text-warm-400 hover:text-coral" :title="t('memory.delete')" :aria-label="t('memory.delete')" data-test="memory-delete" @click="remove(note)"><span class="block i-carbon-trash-can" /></button>
      </template>
    </div>
    <template v-if="editing">
      <textarea ref="field" v-model="draft" :rows="rows" :aria-label="note.name" class="kt-memory-field mt-1" @keydown.ctrl.enter.prevent="save()" @keydown.meta.enter.prevent="save()" @keydown.esc.stop.prevent="stop" />
      <MemoryConflict v-if="newer" :note="newer" @mine="save(newer)" @theirs="stop" />
      <div v-else class="mt-1 flex justify-end gap-1">
        <button class="h-6 px-2 rounded text-[11px] text-warm-600 dark:text-warm-300 hover:bg-warm-100 dark:hover:bg-warm-800" @click="stop">{{ t("memory.cancel") }}</button>
        <button class="h-6 px-2 rounded text-[11px] text-iolite dark:text-iolite-light hover:bg-iolite/10 disabled:opacity-40" :disabled="!draft.trim()" data-test="memory-save" @click="save()">{{ t("memory.save") }}</button>
      </div>
    </template>
    <template v-else>
      <div class="mt-0.5 text-[11px] leading-relaxed text-warm-600 dark:text-warm-300 whitespace-pre-wrap break-words" :class="long && !all ? 'line-clamp-6' : ''">{{ note.text }}</div>
      <button v-if="long" class="mt-0.5 text-[10px] text-iolite dark:text-iolite-light hover:underline" @click="all = !all">{{ all ? t("memory.less") : t("memory.more") }}</button>
      <MemoryConflict v-if="newer" :note="newer" @mine="remove(newer)" @theirs="newer = null" />
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from "vue"

import { authorName } from "@/components/memory/author"
import MemoryConflict from "@/components/memory/MemoryConflict.vue"
import { useI18n } from "@/utils/i18n"
import { useLocaleStore } from "@/stores/locale"
import { relativeTime } from "@/utils/relativeTime"

/** One note; `write` saves it and answers with the newer note that stopped it. */
const props = defineProps({
  note: { type: Object, required: true },
  write: { type: Function, required: true },
})

const LONG_LINES = 6
const LONG_CHARS = 420

const { t } = useI18n()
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

async function edit() {
  draft.value = props.note.text
  base.value = props.note.change_id
  rows.value = Math.min(12, Math.max(3, lines.value + 1))
  newer.value = null
  editing.value = true
  await nextTick()
  field.value?.focus()
}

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
  })
  if (answer) newer.value = answer
  else if (answer === null) stop()
}

async function remove(seen) {
  const answer = await props.write({ name: seen.name, text: null, base: seen.change_id })
  if (answer) newer.value = answer
}
</script>
