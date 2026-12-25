<template>
  <section class="min-w-0 min-h-0 flex flex-col" :aria-label="label" :data-test="`raise-compare-${place}`">
    <div class="kt-v2-line shrink-0 px-3 py-2 flex items-center gap-2 border-b">
      <KSelect class="flex-1 min-w-0" :model-value="side.generation" :options="options" :disabled="busy" :title="label" :label="t('raise.compare.which')" :data-test="`raise-compare-which-${place}`" @update:model-value="$emit('choose', $event)" />
      <KButton class="shrink-0" variant="secondary" icon="i-carbon-checkmark" :disabled="busy" :data-test="`raise-compare-keep-${place}`" @click="$emit('keep')">{{ t("raise.compare.keep") }}</KButton>
    </div>
    <!-- Files go to nobody here: the one box below writes to both. -->
    <div class="flex-1 min-h-0" @dragenter.capture.stop @dragover.capture.stop.prevent @drop.capture.stop.prevent>
      <component :is="loadedChat" v-if="side.session_id" :key="side.session_id" :session-id="side.session_id" listening>
        <template #silent
          ><p class="m-0 px-6 text-center kt-text-body text-warm-500">{{ t("raise.compare.silent") }}</p></template
        >
      </component>
      <div v-else class="h-full flex flex-col items-center justify-center gap-2 px-6">
        <p class="m-0 kt-text-body text-warm-500">{{ t("raise.compare.ended") }}</p>
        <KButton variant="secondary" :disabled="busy" @click="$emit('again')">{{ t("raise.compare.again") }}</KButton>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/features/studio/common/KButton.vue"
import KSelect from "@/features/studio/common/KSelect.vue"
import { generationText } from "@/features/studio/raise/compare/generationText"
import { loadedChat } from "@/features/studio/raise/talk/loadedChat"
import { useI18n } from "@/platform/i18n/i18n"

/** One of two generations that are compared: which one it is, its answers, and the button that keeps it. */
const props = defineProps({
  /** "left" or "right". */
  place: { type: String, required: true },
  /** `{generation, session_id, busy, asks}`. */
  side: { type: Object, required: true },
  /** Those there are, the newest first. */
  generations: { type: Array, required: true },
  /** The generation on the other side. */
  other: { type: String, required: true },
  busy: { type: Boolean, default: false },
})
defineEmits(["choose", "keep", "again"])

const { t, locale } = useI18n()
const options = computed(() => props.generations.map((one) => ({ value: one.id, label: generationText(one, t, locale.value), disabled: one.id === props.other })))
const label = computed(() => options.value.find((one) => one.value === props.side.generation)?.label || "")
</script>
