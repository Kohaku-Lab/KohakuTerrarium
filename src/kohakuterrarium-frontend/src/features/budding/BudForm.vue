<template>
  <p v-if="fault" class="m-0 mb-3 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert">{{ fault }}</p>
  <p v-if="!before" class="m-0 kt-text-body text-warm-500">{{ fault ? "" : t("common.loading") }}</p>
  <p v-else-if="before.cannot" class="m-0 kt-text-body text-warm-700 dark:text-warm-200 break-words" data-test="bud-cannot">{{ t(`budding.cannot.${before.cannot}`, { name: asked.name }) }}</p>
  <div v-else class="flex flex-col gap-4">
    <label class="flex flex-col gap-1">
      <span :class="LABEL">{{ t("budding.name") }}</span>
      <input v-model="form.name" class="input-field" :class="touch ? '!min-h-11' : ''" data-test="bud-name" />
    </label>
    <div class="flex flex-col gap-1">
      <span :class="LABEL">{{ t("budding.knows") }}</span>
      <span class="kt-text-body text-warm-800 dark:text-warm-100 break-words line-clamp-3" data-test="bud-knows">{{ knows }}</span>
    </div>
    <div class="flex flex-col gap-1">
      <span :class="LABEL">{{ t("budding.folder") }}</span>
      <Segments v-if="!before.same_folder" v-model="form.folder" :options="folders" :label="t('budding.folder')" test-id="bud-folder" />
      <span class="kt-text-caption text-warm-500" data-test="bud-folder-means">{{ folderMeans }}</span>
    </div>
    <label class="flex flex-col gap-1">
      <span :class="LABEL">{{ t("budding.task") }}</span>
      <textarea v-model="form.task" rows="2" class="input-field resize-y" :placeholder="t('budding.optional')" data-test="bud-task" />
    </label>
    <label class="flex flex-col gap-1">
      <span :class="LABEL">{{ t("budding.word", { name: asked.name }) }}</span>
      <textarea v-model="form.word" rows="2" class="input-field resize-y" :placeholder="t('budding.optional')" data-test="bud-word" />
    </label>
    <p class="m-0 kt-text-caption text-warm-500">{{ t("budding.wires", { name: asked.name }) }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import Segments from "@/design/choice/Segments.vue"
import { lineOf } from "@/features/chat/room/rows"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useI18n } from "@/platform/i18n/i18n"

/** How a creature shall become two. `before` is what the server says of it, `asked` as in `asked.js`. */
const props = defineProps({
  before: { type: Object, default: null },
  asked: { type: Object, required: true },
  fault: { type: String, default: "" },
  touch: { type: Boolean, default: false },
})
/** `{name, folder, task, word}` */
const form = defineModel({ type: Object, required: true })

const LABEL = "kt-text-body font-medium text-warm-600 dark:text-warm-300"
const { t } = useI18n()
const inRoom = useV2T()
const knows = computed(() => {
  if (!props.asked.turn) return t("budding.everything")
  const answer = lineOf(props.asked.answer, inRoom)
  return answer ? t("budding.upTo", { answer }) : t("budding.upToHere")
})
const folders = computed(() => ["own", "same"].map((id) => ({ id, label: t(`budding.folder.${id}`) })))
const folderMeans = computed(() => {
  const why = props.before.same_folder
  return why ? t(`budding.why.${why}`) : t(`budding.folder.${form.value.folder}Means`)
})
</script>
