<template>
  <div class="rounded-lg border border-coral/40 bg-coral/8 p-3 flex flex-col gap-2 [overflow-wrap:anywhere]" role="alertdialog" :aria-label="request.title">
    <div class="kt-text-body font-semibold text-coral">{{ request.title }}</div>
    <div class="flex flex-col gap-0.5 kt-text-caption text-warm-600 dark:text-warm-300">
      <div v-for="(line, i) in request.lines" :key="i" :class="line.startsWith('·') ? 'font-mono pl-2' : ''">{{ line }}</div>
    </div>
    <div v-if="request.choices" class="flex flex-col gap-1 kt-text-caption text-warm-700 dark:text-warm-200" role="radiogroup" :aria-label="request.title">
      <template v-for="choice in request.choices" :key="choice.id">
        <label class="flex items-start gap-2 cursor-pointer">
          <input v-model="picked" type="radio" name="graph-confirm-choice" class="mt-0.5 accent-coral" :value="choice.id" :data-test="`confirm-choice-${choice.id}`" />
          <span>{{ choice.label }}</span>
        </label>
        <div v-if="picked === choice.id && choice.lines.length" class="flex flex-col gap-0.5 pl-6 text-warm-600 dark:text-warm-300">
          <div v-for="(line, i) in choice.lines" :key="i" :class="line.startsWith('·') ? 'font-mono' : ''">{{ line }}</div>
        </div>
      </template>
    </div>
    <div class="flex justify-end gap-2 pt-1">
      <button class="btn-secondary kt-text-caption px-3 py-1" @click="$emit('cancel')">{{ t("graph.action.cancel") }}</button>
      <button ref="confirmBtn" class="kt-text-caption px-3 py-1 rounded bg-[var(--kg-solid-coral)] text-white hover:bg-coral-shadow disabled:opacity-50" :disabled="busy" data-test="confirm-run" @click="onConfirm">{{ request.confirmLabel }}</button>
    </div>
  </div>
</template>

<script setup>
import { nextTick, onMounted, ref } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({ request: { type: Object, required: true } })
const emit = defineEmits(["cancel", "done"])

const { t } = useI18n()
const busy = ref(false)
const confirmBtn = ref(null)
const picked = ref(props.request.choices?.[0].id)

onMounted(() => nextTick(() => confirmBtn.value?.focus()))

async function onConfirm() {
  busy.value = true
  try {
    const choice = props.request.choices?.find((entry) => entry.id === picked.value)
    await (choice || props.request).run()
  } finally {
    busy.value = false
    emit("done")
  }
}
</script>
