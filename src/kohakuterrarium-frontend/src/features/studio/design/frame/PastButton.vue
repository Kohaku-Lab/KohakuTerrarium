<template>
  <el-popover v-model:visible="open" :width="400" placement="bottom-end" trigger="click" popper-class="kt-tap studio-past" :hide-after="0" @show="load">
    <template #reference>
      <button type="button" class="h-9 px-3 rounded-lg flex items-center gap-1.5 kt-text-body text-warm-600 dark:text-warm-300 hover:bg-iolite/10" :title="t('design.past.title')" :aria-label="t('design.past.title')" :aria-expanded="open" data-control="studio.past" data-test="design-past">
        <span class="i-carbon-recently-viewed" aria-hidden="true" /><span v-if="!small">{{ t("design.past.title") }}</span>
      </button>
    </template>
    <p v-if="error" class="m-0 px-2 py-2 kt-text-caption text-coral" role="alert">{{ error }}</p>
    <p v-else-if="rows && rows.length < 2" class="m-0 px-2 py-3 kt-text-body text-warm-500">{{ t("design.past.none") }}</p>
    <ul v-else-if="rows" class="m-0 p-0 list-none max-h-[60vh] overflow-y-auto" data-test="design-past-list">
      <li v-for="(one, at) in rows" :key="one.id" class="grid grid-cols-[4.5rem_minmax(0,1fr)_auto] gap-3 items-baseline px-2 py-2" :class="at ? 'kt-v2-line border-t' : ''">
        <time class="kt-text-caption text-warm-500">{{ one.when }}</time>
        <span class="kt-text-body text-warm-800 dark:text-warm-100 line-clamp-3 [overflow-wrap:anywhere]">{{ one.why }}</span>
        <span v-if="one.now" class="kt-text-caption text-warm-500">{{ t("raise.compare.now") }}</span>
        <span v-else class="flex flex-col items-end gap-1 kt-text-caption">
          <button type="button" :class="LINK" :disabled="resting" :data-test="`design-back-to-${at}`" @click="act(() => raised.goBack(one.id))">{{ t("design.past.back") }}</button>
          <button type="button" :class="LINK" :disabled="resting" :title="t('raise.compare.hint')" :data-test="`design-compare-${at}`" @click="act(() => raised.compare(one.id))">{{ t("design.past.compare") }}</button>
        </span>
      </li>
    </ul>
  </el-popover>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElPopover } from "element-plus"

import { useDesign } from "@/features/studio/design/useDesign"
import { raiseAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"
import { generationParts } from "@/state/waiting/generationText"

/** How the creature came to be what it is, in a list, with the way back to each state. */
defineProps({ small: { type: Boolean, default: false } })

const LINK = "kt-tap-around whitespace-nowrap text-iolite dark:text-iolite-light hover:underline disabled:opacity-40"

const { t } = useI18n()
const { name, raised } = useDesign()
const open = ref(false)
const found = ref(null)
const error = ref("")
const rows = computed(() => found.value?.map((one) => ({ ...one, ...generationParts(one, t) })))
const resting = computed(() => raised.busy.value || !!raised.state.value?.keeper?.busy)

async function load() {
  error.value = ""
  try {
    const { generations } = await raiseAPI.generations(name())
    // After going back the older one is the present one too; it stands there once.
    const present = generations.find((one) => one.now)
    found.value = generations.filter((one) => one === present || !one.now)
  } catch (err) {
    error.value = err?.message || String(err)
  }
}
watch(
  () => raised.state.value?.files,
  () => open.value && load(),
)

function act(work) {
  open.value = false
  void work()
}
</script>
