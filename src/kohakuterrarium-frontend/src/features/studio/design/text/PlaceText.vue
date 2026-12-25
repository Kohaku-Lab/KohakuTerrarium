<template>
  <div class="st-text kt-text-emphasis" :class="{ 'is-open': !readonly }">
    <div aria-hidden="true">
      <template v-for="(one, at) in pieces" :key="at"
        ><ins v-if="one.fresh">{{ one.text }}</ins
        ><template v-else>{{ one.text }}</template></template
      >{{ "\u200b" }}
    </div>
    <textarea :value="modelValue" class="kt-text-emphasis" rows="1" spellcheck="false" :readonly="readonly" :placeholder="placeholder" :aria-label="label" @input="$emit('update:modelValue', $event.target.value)" @blur="$emit('leave')" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import { freshPieces } from "@/features/studio/design/text/freshPieces"

/** A text one writes where it stands, as high as it is long. What `before` did not have is marked, where `its` has it. */
const props = defineProps({
  modelValue: { type: String, default: "" },
  before: { type: String, default: null },
  its: { type: String, default: null },
  label: { type: String, required: true },
  placeholder: { type: String, default: "" },
  readonly: { type: Boolean, default: false },
})
defineEmits(["update:modelValue", "leave"])

const pieces = computed(() => freshPieces(props.before, props.modelValue, props.its))
</script>
