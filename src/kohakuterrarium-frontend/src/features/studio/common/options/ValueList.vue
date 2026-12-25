<template>
  <div class="flex flex-wrap items-center gap-1.5">
    <ul v-if="values.length" class="contents">
      <li v-for="(one, at) in values" :key="`${at}:${one}`" class="kt-v2-line h-8 pl-2.5 max-w-full flex items-center border rounded-lg bg-[var(--v2-card)] kt-text-body">
        <span class="truncate">{{ one }}</span>
        <button type="button" class="kt-tap-around w-7 h-full shrink-0 grid place-items-center st-mute hover:text-coral" :aria-label="t('option.remove', { value: one })" :title="t('option.remove', { value: one })" data-test="value-remove" @click="$emit('change', values.toSpliced(at, 1))"><span class="i-carbon-close" aria-hidden="true" /></button>
      </li>
    </ul>
    <span class="kt-v2-edge h-8 flex items-center border !border-dashed rounded-lg focus-within:border-iolite" :class="numbers ? 'w-36' : 'flex-1 min-w-36 max-w-64'">
      <input v-model="text" :type="numbers ? 'number' : 'text'" step="any" class="min-w-0 flex-1 h-full px-2.5 border-0 bg-transparent kt-text-body outline-none" :placeholder="placeholder || t('option.add')" :aria-label="`${label}: ${t('option.add')}`" data-test="value-new" @keydown.enter.prevent="$event.isComposing || add()" @blur="add" />
      <button type="button" class="kt-tap-around w-7 h-full shrink-0 grid place-items-center st-mute hover:text-[var(--kg-ink-iolite)]" :aria-label="t('option.add')" :title="t('option.add')" data-test="value-add" @click="add"><span class="i-carbon-add" aria-hidden="true" /></button>
    </span>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** A list of words or numbers: each is taken away by its button, a new one is typed at the end. */
const props = defineProps({
  values: { type: Array, required: true },
  numbers: { type: Boolean, default: false },
  label: { type: String, required: true },
  placeholder: { type: String, default: "" },
})
const emit = defineEmits(["change"])

const { t } = useI18n()
const text = ref("")

function add() {
  const said = String(text.value).trim()
  text.value = ""
  if (!said) return
  const value = props.numbers ? Number(said) : said
  if (Number.isNaN(value) || props.values.includes(value)) return
  emit("change", [...props.values, value])
}
</script>
