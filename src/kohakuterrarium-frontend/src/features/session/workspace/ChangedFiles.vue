<template>
  <div class="h-full overflow-y-auto pb-2 kt-text-body" :aria-busy="state.loading" data-test="ws-changes">
    <div v-if="state.error" class="px-3 py-4 flex flex-col items-center gap-2 text-center" role="alert">
      <span class="text-coral break-words">{{ t("ws.changesFailed", { error: state.error }) }}</span>
      <button class="text-iolite dark:text-iolite-light hover:underline" @click="$emit('retry')">{{ t("ws.retry") }}</button>
    </div>
    <div v-else-if="!state.data" class="px-3 py-4 text-warm-500 text-center">{{ t("loading") }}</div>
    <template v-else>
      <p v-if="state.data.base" class="m-0 px-3 pt-2 pb-1 kt-text-caption text-warm-500" data-test="ws-changes-base">{{ state.data.base.branch ? t("ws.since", { branch: state.data.base.branch }) : t("ws.sinceLast") }}</p>
      <p v-else class="m-0 px-3 py-4 text-warm-500 text-center">{{ it(`touch.files.${reasonKey(state.data.reason)}`) }}</p>
      <p v-if="state.data.base && !rows.length" class="m-0 px-3 py-4 text-warm-500 text-center">{{ t("ws.noChanges") }}</p>
      <button v-for="row in rows" :key="row.key" type="button" class="w-full h-7 flex items-center gap-2 px-3 text-left transition-colors disabled:opacity-60" :class="row.key === current ? 'bg-iolite/10 text-iolite dark:text-iolite-light' : 'text-warm-700 dark:text-warm-200 enabled:hover:bg-warm-200/60 dark:enabled:hover:bg-warm-800'" :aria-current="row.key === current || null" :disabled="!row.readable" :title="signsShown(`${it(`touch.files.${row.status}`)}: ${row.path}`)" :draggable="row.status !== 'deleted'" :data-test="`ws-change-${row.name}`" @click="$emit('open', row)" @dragstart="dragFile($event, { path: row.path, machine: node })">
        <span class="w-4 h-4 shrink-0 rounded flex items-center justify-center font-mono kt-text-micro font-semibold" :class="statusMark(row.status).tone" :aria-label="it(`touch.files.${row.status}`)">{{ statusMark(row.status).letter }}</span>
        <span class="shrink-0 max-w-[70%] truncate" :class="row.status === 'deleted' ? 'line-through' : ''">{{ signsShown(row.name) }}</span>
        <PathText class="flex-1 kt-text-caption text-warm-500" :path="row.folder" :title="row.path" />
        <span v-if="row.added || row.removed" class="shrink-0 flex gap-1 font-mono kt-text-caption"
          ><span v-if="row.added" class="text-sage-ink">+{{ row.added }}</span
          ><span v-if="row.removed" class="text-coral-shadow dark:text-coral-light">−{{ row.removed }}</span></span
        >
      </button>
      <p v-if="state.data.truncated" class="m-0 px-3 py-2 kt-text-caption text-warm-500">{{ it("touch.files.listCut") }}</p>
    </template>
  </div>
</template>

<script setup>
import PathText from "@/design/PathText.vue"
import { signsShown } from "@/design/format/signs"
import { dragFile } from "@/features/files/reference/fileDrag"
import { reasonKey } from "@/features/session/model/changes/diffNotes"
import { statusMark } from "@/features/session/model/changes/statusMarks"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** The files of a folder's repository that differ from the last commit: how, their names and places, and by how many lines. */
defineProps({
  // `state` and `rows` of `useCommitChanges`.
  state: { type: Object, required: true },
  rows: { type: Array, required: true },
  // The key of the row whose difference is shown.
  current: { type: String, default: "" },
  // The machine that holds the files.
  node: { type: String, required: true },
})
defineEmits(["open", "retry"])

const t = useV2T()
const { t: it } = useI18n()
</script>
