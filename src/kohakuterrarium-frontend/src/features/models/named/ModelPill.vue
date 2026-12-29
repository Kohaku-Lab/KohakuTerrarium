<template>
  <button type="button" class="model-pill" :class="{ 'is-disabled': disabled }" :disabled="disabled" :title="selector" :aria-label="heardAs" aria-haspopup="dialog" :aria-expanded="open">
    <span v-if="loading" class="text-warm-400 kt-text-caption">{{ t("switcher.loadingModels") }}</span>
    <template v-else>
      <span class="flex items-center gap-x-2 min-w-0" :class="wraps && 'flex-wrap'">
        <ModelName v-if="label" class="kt-text-caption" :name="label" data-test="model-pill-name" />
        <span v-else class="kt-text-body truncate">{{ empty || t("switcher.noModel") }}</span>
        <template v-if="options.length">
          <span class="model-pill-options kt-text-micro text-warm-500" :class="!wraps && 'min-w-0 shrink-[9999] truncate'">{{ optionLine(options) }}</span>
          <span class="model-pill-options-short hidden kt-text-micro text-warm-500 whitespace-nowrap" aria-hidden="true">{{ optionLine(options, true) }}</span>
        </template>
      </span>
      <el-icon class="shrink-0 ml-auto text-warm-400"><ArrowDown /></el-icon>
    </template>
  </button>
</template>

<script setup>
import { computed } from "vue"
import { ElIcon } from "element-plus"
import { ArrowDown } from "@element-plus/icons-vue"

import { modelName } from "@/features/models/inventory/modelName"
import ModelName from "@/features/models/named/ModelName.vue"
import { optionLine, optionWords } from "@/features/models/named/optionWords"
import { exactEntry, parseSelector } from "@/features/models/named/selector"
import { useSharedT } from "@/platform/i18n/sharedT"

/** The button that shows a model with its options and opens the model panel. */
const props = defineProps({
  selector: { type: String, default: "" },
  models: { type: Array, default: () => [] }, // the rows of the inventory
  empty: { type: String, default: "" }, // what is shown without a model
  whose: { type: String, default: "" }, // the creature, said aloud where several pills stand in a list
  open: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  wraps: { type: Boolean, default: false }, // the options may take a line of their own
})

const t = useSharedT()
const parsed = computed(() => parseSelector(props.selector))
const label = computed(() => {
  const { provider, name } = parsed.value
  return provider && name ? modelName(`${provider}/${name}`, props.models) : name
})
const options = computed(() => optionWords(parsed.value.selections, exactEntry(props.models, props.selector), t))
const heardAs = computed(() => {
  const model = `${t("graph.field.model")}: ${label.value || props.empty || t("switcher.noModel")}`
  return [props.whose, model, optionLine(options.value)].filter(Boolean).join(", ")
})
</script>

<style>
.model-pill {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.25rem 0.6rem;
  min-height: 32px;
  border-radius: 0.5rem;
  border: 1px solid color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 25%, transparent);
  background: transparent;
  color: inherit;
  cursor: pointer;
  transition:
    border-color 0.1s ease,
    background 0.1s ease;
  min-width: 7rem;
  max-width: 24rem;
}
@media (min-width: 768px) {
  .model-pill {
    min-width: 12rem;
  }
}
.model-pill:hover:not(.is-disabled) {
  border-color: color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 50%, transparent);
  background: color-mix(in srgb, var(--kt-color-warm-500, #8a8480) 6%, transparent);
}
.model-pill.is-disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
