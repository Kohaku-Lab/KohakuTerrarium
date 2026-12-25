<template>
  <label class="flex flex-col gap-1">
    <span class="kt-text-caption text-warm-500">{{ t("settings.models.takes.label") }}</span>
    <el-select :model-value="chosen" size="small" class="w-full" :aria-label="t('settings.models.takes.label')" data-field="takes" @update:model-value="emit('update:modelValue', listOf($event))">
      <el-option v-for="one in options" :key="one" :value="one" :label="labelOf(one)" />
    </el-select>
  </label>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** What a model takes beside text: a list of `image`, `audio` and `video`, or null when KT finds out. */
const props = defineProps({ modelValue: { type: Array, default: null } })
const emit = defineEmits(["update:modelValue"])
const { t } = useI18n()

const FOUND_OUT = "auto"
const TEXT = "text"
const CHOICES = [FOUND_OUT, TEXT, "image", "image+audio", "image+video", "image+audio+video", "audio"]

const chosen = computed(() => (props.modelValue ? props.modelValue.join("+") || TEXT : FOUND_OUT))
const options = computed(() => [...new Set([...CHOICES, chosen.value])])

function listOf(choice) {
  if (choice === FOUND_OUT) return null
  return choice === TEXT ? [] : choice.split("+")
}

function labelOf(choice) {
  if (choice === FOUND_OUT || choice === TEXT) return t(`settings.models.takes.${choice}`)
  return choice
    .split("+")
    .map((kind) => t(`settings.models.takes.${kind}`))
    .join(" + ")
}
</script>
