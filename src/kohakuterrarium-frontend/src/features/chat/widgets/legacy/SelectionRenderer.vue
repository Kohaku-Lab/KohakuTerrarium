<template>
  <div class="ui-event-card" :class="isResolved ? 'ui-event-done' : 'ui-event-open'">
    <div class="ui-event-header">
      <span class="i-carbon-list-checked text-iolite kt-text-body" />
      <span class="kt-text-body font-medium text-iolite">{{ spec.multi ? t("chat.widget.pickMany") : t("chat.widget.pickOne") }}</span>
      <span v-if="isResolved" class="kt-text-micro text-warm-400 ml-auto">{{ resolvedLabel }}</span>
    </div>
    <div v-if="spec.prompt" class="ui-event-prompt kt-text-body py-2 px-1">{{ spec.prompt }}</div>
    <div v-if="!isResolved" class="ui-event-shrinks gap-2">
      <template v-if="spec.multi">
        <el-checkbox-group v-model="multiSelectedValues" class="ui-event-options">
          <div v-for="opt in spec.options || []" :key="opt.id" class="flex flex-col py-1">
            <el-checkbox :label="opt.id" :value="opt.id">{{ opt.label || opt.id }}</el-checkbox>
            <span v-if="opt.description" class="kt-text-caption text-warm-400 ml-7">{{ opt.description }}</span>
          </div>
        </el-checkbox-group>
      </template>
      <template v-else>
        <el-radio-group v-model="singleSelectedValue" class="ui-event-options">
          <div v-for="opt in spec.options || []" :key="opt.id" class="flex flex-col py-1">
            <el-radio :label="opt.id" :value="opt.id">{{ opt.label || opt.id }}</el-radio>
            <span v-if="opt.description" class="kt-text-caption text-warm-400 ml-6">{{ opt.description }}</span>
          </div>
        </el-radio-group>
      </template>
      <!-- The Submit/Cancel pair wraps below the options at a narrow width
           instead of overflowing the card, like the confirm row. -->
      <div class="shrink-0 flex gap-2 flex-wrap mt-2">
        <el-button type="primary" :disabled="!hasSelection" @click="onSubmit">{{ t("chat.widget.submit") }}</el-button>
        <el-button @click="host.send('cancel', {})">{{ t("common.cancel") }}</el-button>
      </div>
    </div>
    <div v-else-if="repliedSelectionLabel" class="kt-text-body text-warm-500 italic px-1" data-test="ui-event-answer">→ {{ repliedSelectionLabel }}</div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElButton, ElCheckbox, ElCheckboxGroup, ElRadio, ElRadioGroup } from "element-plus"

import { optionLabel, useResolution } from "./legacyShared.js"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  widget: { type: Object, required: true },
  host: { type: Object, required: true },
})

const { t } = useI18n()
const spec = computed(() => props.widget.spec || {})
const { isResolved, resolvedLabel, repliedValues } = useResolution(props)
const singleSelectedValue = ref(spec.value.default || "")
const multiSelectedValues = ref(Array.isArray(spec.value.default) ? [...spec.value.default] : [])

const hasSelection = computed(() => (spec.value.multi ? multiSelectedValues.value.length > 0 : Boolean(singleSelectedValue.value)))

const repliedSelectionLabel = computed(() => {
  const sel = repliedValues.value?.selected
  if (!sel) return ""
  return [sel]
    .flat()
    .map((id) => optionLabel(spec.value.options, id))
    .join(", ")
})

function onSubmit() {
  const selected = spec.value.multi ? multiSelectedValues.value : singleSelectedValue.value
  props.host.send("submit", { selected })
}
</script>
