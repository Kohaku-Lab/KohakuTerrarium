<template>
  <div class="h-full min-h-0 flex flex-col" :aria-busy="loading" data-test="commit-diff">
    <div v-if="notes.length" class="shrink-0 flex flex-wrap gap-x-4 gap-y-0.5 px-3 py-1.5 kt-text-caption text-warm-600 dark:text-warm-300" :class="shown.texts ? 'border-b kt-v2-line' : ''" role="status" data-test="commit-diff-notes">
      <span v-for="note in notes" :key="note.key">{{ it(`touch.files.${note.key}`, note.params) }}</span>
    </div>
    <DiffView v-if="shown?.texts" class="flex-1 min-h-0" :original="shown.texts.old" :modified="shown.texts.new" :language="language" :text-size="textSize" :beside-from="400" :overview="false" wrap fold keep-place @ask="$emit('ask', $event)">
      <template #mark="{ mark }"><slot name="mark" :mark="mark" /></template>
    </DiffView>
    <div v-else-if="problem" class="flex-1 flex flex-col items-center justify-center gap-2 px-6 text-center kt-text-body" role="alert">
      <span class="text-coral break-words">{{ t("ws.changesFailed", { error: problem }) }}</span>
      <button class="text-iolite dark:text-iolite-light hover:underline" @click="again">{{ t("ws.retry") }}</button>
    </div>
    <div v-else-if="!shown" class="flex-1 flex items-center justify-center kt-text-body text-warm-500">{{ t("loading") }}</div>
  </div>
</template>

<script setup>
import { computed, ref, shallowRef, watch } from "vue"

import { fullPath, pathKey } from "@/features/files/paths"
import { diffNotes } from "@/features/session/model/changes/diffNotes"
import { wholeDiff } from "@/features/session/model/changes/wholeDiff"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useChanges } from "@/features/session/touch/files/useChanges"
import DiffView from "@/features/session/workspace/DiffView.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"

/**
 * One file beside what it was in the last commit, read again whenever the list of
 * changes is. The slot `mark` and `ask` are those of `DiffView`.
 */
const props = defineProps({
  // `{path, node, creature}`: an absolute path, and the creature through which it is read.
  file: { type: Object, required: true },
  language: { type: String, default: "plaintext" },
  textSize: { type: Number, default: 1 },
})
defineEmits(["ask"])

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const changes = useChanges(ctx)

const known = computed(() => changes.at(props.file.creature))
// `{notes, texts}` of the last answer.
const shown = shallowRef(null)
const loading = ref(false)
const failed = ref("")
const problem = computed(() => failed.value || known.value.error)
const notes = computed(() => shown.value?.notes || [])
let request = 0

async function load(list) {
  const mine = ++request
  const { path, creature, node } = props.file
  const row = list.files.find((one) => one.readable !== false && pathKey(fullPath(list.root, one.path)) === pathKey(fullPath("", path)))
  loading.value = true
  failed.value = ""
  try {
    const answer = row && (await wholeDiff({ session: ctx.sessionId.value, creature, node, list, row }))
    if (mine !== request) return
    const differs = answer?.status || answer?.reason
    shown.value = differs ? { notes: diffNotes(answer, row), texts: answer.texts } : { notes: [{ key: "noDiff" }], texts: null }
  } catch (err) {
    if (mine !== request) return
    failed.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (mine === request) loading.value = false
  }
}

const again = () => (known.value.data ? load(known.value.data) : changes.load(props.file.creature))
watch(
  () => known.value.data,
  (list) => list && void load(list),
  { immediate: true },
)
</script>
