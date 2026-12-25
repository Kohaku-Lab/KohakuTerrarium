<template>
  <div class="kt-text-body" data-test="question-end">
    <p v-if="words" class="m-0 whitespace-pre-wrap break-words">→ {{ words }}</p>
    <ol v-if="remarks.length" class="m-0 mt-1 pl-5 kt-text-caption">
      <li v-for="(one, i) in remarks" :key="i" class="break-words">
        <span v-if="one.place" class="font-mono text-warm-500">{{ one.place }}</span> {{ one.text }}
      </li>
    </ol>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { endOf } from "@/features/questions/model"
import { useI18n } from "@/platform/i18n/i18n"

/** What was said to a question, whole, with each remark; or how else it ended. */
const props = defineProps({ spec: { type: Object, required: true }, resolution: { type: Object, required: true } })
const { t } = useI18n()
const remarks = computed(() => props.resolution.repliedValues?.remarks || [])
const words = computed(() => {
  const values = { ...props.resolution.repliedValues, remarks: [] }
  return endOf(props.spec, { ...props.resolution, repliedValues: values }, t)
})
</script>
