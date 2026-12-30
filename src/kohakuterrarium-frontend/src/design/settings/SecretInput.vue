<template>
  <el-input v-if="small" ref="field" v-bind="HIDDEN" :model-value="modelValue" size="small" type="text" :input-style="shown ? undefined : DOTS" @update:model-value="$emit('update:modelValue', $event)">
    <template v-if="revealable" #suffix>
      <button v-if="modelValue" type="button" class="bg-transparent border-none p-0 flex items-center justify-center text-warm-500 hover:text-warm-700 dark:hover:text-warm-200" :aria-label="t('common.showTyped')" :title="t('common.showTyped')" :aria-pressed="shown" @mousedown.prevent @click="shown = !shown"><span :class="shown ? 'i-carbon-view' : 'i-carbon-view-off'" /></button>
    </template>
  </el-input>
  <input v-else ref="field" v-bind="HIDDEN" :value="modelValue" type="text" :style="DOTS" @input="$emit('update:modelValue', $event.target.value)" />
</template>

<script setup>
import { ref } from "vue"
import { ElInput } from "element-plus"

import { useI18n } from "@/platform/i18n/i18n"

/**
 * The field for a key, a token or the login of a creature: dots, and no browser offers to
 * save it as the password of KT, as it does for the type `password`. Passwords of people
 * who sign in to KT are of that type. Its look is the class it is given, or `small` for
 * the one of the settings.
 */
defineProps({
  modelValue: { type: String, default: "" },
  small: Boolean,
  /** Offers to show what is typed; for `small`. */
  revealable: Boolean,
})
defineEmits(["update:modelValue"])

const DOTS = { "-webkit-text-security": "disc" }
// What browsers, keyboards and password managers read before they keep or send a text.
const HIDDEN = { autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false", "data-1p-ignore": "", "data-bwignore": "", "data-lpignore": "true" }

const { t } = useI18n()
const field = ref(null)
const shown = ref(false)

defineExpose({ focus: () => field.value?.focus() })
</script>
