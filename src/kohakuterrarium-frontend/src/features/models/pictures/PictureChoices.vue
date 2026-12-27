<template>
  <div class="flex flex-col min-w-0" data-test="picture-choices">
    <div class="mb-2 pb-3 px-2 border-0 border-b border-solid border-warm-200 dark:border-warm-700 flex flex-wrap items-center gap-x-3 gap-y-2">
      <div class="flex-1 basis-48 min-w-0">
        <div :id="lastId" class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("pictureModel.last") }}</div>
        <div class="kt-text-caption text-warm-600 dark:text-warm-400">{{ t("pictureModel.lastHint") }}</div>
      </div>
      <el-select :model-value="last ?? FOLLOW" size="small" class="!w-72 max-w-full max-md:!w-full" :disabled="busy" :aria-labelledby="lastId" data-test="picture-last" @change="$emit('choose', { last_pictures: $event === FOLLOW ? null : $event })">
        <el-option v-if="followLast" :value="FOLLOW" :label="followLast" />
        <el-option v-for="count in counts" :key="count" :value="count" :label="lastWords(count, t)" />
      </el-select>
    </div>

    <p v-if="error || all.error.value" class="m-0 px-2 pb-2 kt-text-caption text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="picture-error">{{ t("pictureModel.failed", { error: error || all.error.value }) }}</p>

    <div role="group" :aria-label="t('pictureModel.title')" class="flex flex-col">
      <button type="button" :class="ROW" :aria-pressed="!model" :disabled="busy" data-test="picture-follow" @click="$emit('choose', { model: null })">
        <span class="flex-1 min-w-0">
          <span class="block kt-text-body" :class="tone(!model)">{{ follow }}</span>
          <span v-if="followDetail" class="block kt-text-caption text-warm-600 dark:text-warm-400 break-words">{{ followDetail }}</span>
        </span>
        <span v-if="!model" class="i-carbon-checkmark shrink-0 text-iolite dark:text-iolite-light" aria-hidden="true" />
      </button>
      <template v-for="group in shown" :key="group.provider">
        <h3 class="m-0 px-2 pt-3 pb-1 kt-text-caption font-medium text-warm-500">{{ group.title }}</h3>
        <div v-for="one in group.models" :key="one.selector" class="flex items-center">
          <button type="button" :class="ROW" :aria-pressed="one.selector === model" :disabled="busy" :data-test="`picture-${one.selector}`" @click="use(one)">
            <span class="flex-1 min-w-0 flex flex-wrap items-baseline gap-x-2">
              <span class="kt-text-body break-words" :class="tone(one.selector === model)">{{ one.name }}</span>
              <span v-if="about(one)" class="kt-text-caption text-warm-500 break-all">{{ about(one) }}</span>
            </span>
            <span v-if="one.selector === model" class="i-carbon-checkmark shrink-0 text-iolite dark:text-iolite-light" aria-hidden="true" />
          </button>
          <button v-if="one.own && mayChange" type="button" class="shrink-0 w-9 h-9 max-md:w-11 max-md:h-11 flex items-center justify-center rounded-md text-warm-500 hover:bg-warm-200/60 dark:hover:bg-warm-800" :aria-label="t('pictureModel.remove', { model: one.name })" :title="t('pictureModel.remove', { model: one.name })" @click="all.remove(one)"><span class="i-carbon-trash-can" aria-hidden="true" /></button>
        </div>
      </template>
      <button v-if="locked && !unfolded" type="button" :class="[ROW, 'text-warm-600 dark:text-warm-300 kt-text-body']" data-test="picture-locked" @click="unfolded = true"><span class="i-carbon-chevron-down text-warm-500" aria-hidden="true" />{{ t("pictureModel.more", { count: locked }) }}</button>
    </div>

    <AddPictureModel v-if="mayChange && all.settings.value" class="mt-2 pt-2 border-0 border-t border-solid border-warm-200 dark:border-warm-700" :providers="all.settings.value.providers" :busy="all.busy.value" :add="all.add" />
  </div>
</template>

<script setup>
import { computed, ref, useId } from "vue"
import { ElOption, ElSelect } from "element-plus"

import AddPictureModel from "@/features/models/pictures/AddPictureModel.vue"
import { CREATURE_DECIDES, lastWords } from "@/features/models/pictures/usePictures"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The picture models to choose from, those one can use first, and how many of the last pictures
 * go along. `model` is the chosen one, empty while `follow` holds; `last` is null while
 * `followLast` holds. `all` is of `usePictureSettings`.
 */
const props = defineProps({
  all: { type: Object, required: true },
  model: { type: String, default: "" },
  follow: { type: String, required: true },
  followDetail: { type: String, default: "" },
  last: { type: Number, default: null },
  followLast: { type: String, default: "" },
  references: { type: Number, default: 0 }, // how many the model in use takes, 0 when unknown
  busy: { type: Boolean, default: false },
  error: { type: String, default: "" },
})
const emit = defineEmits(["choose"])

const FOLLOW = "follow"
const ROW = "w-full min-h-9 max-md:min-h-11 px-2 py-1 flex items-center gap-2 rounded-md text-left hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-60"

const { t } = useI18n()
const auth = useAuthStore()
const mayChange = computed(() => auth.mayChangeHost)
const lastId = useId()
const unfolded = ref(false)

const models = computed(() => props.all.settings.value?.models || [])
const usable = (one) => one.available || one.selector === props.model
const locked = computed(() => models.value.filter((one) => !usable(one)).length)
const shown = computed(() => {
  const groups = new Map()
  for (const one of models.value.filter((each) => unfolded.value || usable(each))) {
    if (!groups.has(one.provider)) groups.set(one.provider, { provider: one.provider, title: one.provider_title, models: [] })
    groups.get(one.provider).models.push(one)
  }
  return [...groups.values()]
})
const counts = computed(() => {
  const most = props.references || 16
  const few = [1, 2, 3, 4, 5, 8, 10, 14, 16].filter((count) => count <= most)
  const all = new Set([0, ...few, props.last ?? 0])
  all.delete(CREATURE_DECIDES)
  return [CREATURE_DECIDES, ...[...all].sort((a, b) => a - b)]
})
const about = (one) => [one.name !== one.model && one.model, !one.available && t("pictureModel.needsKey")].filter(Boolean).join(" · ")
const tone = (chosen) => (chosen ? "font-medium text-iolite dark:text-iolite-light" : "text-warm-800 dark:text-warm-100")

function use(one) {
  if (!one.available && mayChange.value) return openSettingsSection("providers", { anchor: `provider:${one.provider}` })
  emit("choose", { model: one.selector })
}
</script>
