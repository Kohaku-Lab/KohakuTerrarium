<template>
  <div class="mt-1 kt-v2-line border-t pt-1 flex flex-col gap-1.5" data-test="memory-earlier-texts">
    <div v-if="failed" class="kt-text-caption text-coral" role="alert">{{ failed }}</div>
    <div v-else-if="texts && !texts.length" class="kt-text-caption text-warm-500">{{ t("memory.earlier.none") }}</div>
    <div v-for="one in shown" :key="one.change_id">
      <div class="flex items-baseline gap-2 kt-text-micro text-warm-500">
        <span class="min-w-0 flex-1 break-words">{{ one.facts }}</span>
        <button class="shrink-0 text-iolite dark:text-iolite-light hover:underline" data-test="memory-take-back" @click="$emit('take', one)">{{ t("memory.earlier.take") }}</button>
      </div>
      <div class="max-h-64 overflow-y-auto kt-text-caption text-warm-600 dark:text-warm-300 break-words">
        <div v-for="(line, i) in one.lines" :key="i" class="whitespace-pre-wrap min-h-[1em] px-1 rounded-sm" :class="line.gone ? 'bg-amber/15' : ''" :data-gone="line.gone || null">{{ line.text }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { authorName } from "@/features/memory/author"
import { useV2T } from "@/features/session/model/v2Strings"
import { useLocaleStore } from "@/platform/i18n/locale"
import { relativeTime } from "@/platform/time/relativeTime"

/** What a note said before, the newest first; lines that `now` no longer has are marked. */
const props = defineProps({
  now: { type: String, default: "" },
  read: { type: Function, required: true },
})
defineEmits(["take"])

const t = useV2T()
const locale = useLocaleStore()
const texts = ref(null)
const failed = ref("")

const shown = computed(() => {
  const left = new Set(props.now.split("\n"))
  return (texts.value || []).map((one) => ({
    ...one,
    facts: [authorName(one.by, t), one.at ? relativeTime(one.at * 1000, locale.locale) : ""].filter(Boolean).join(" · "),
    lines: one.text.split("\n").map((text) => ({ text, gone: !!text.trim() && !left.has(text) })),
  }))
})

onMounted(async () => {
  try {
    texts.value = await props.read()
  } catch (err) {
    failed.value = err?.response?.data?.detail || err?.message || String(err)
  }
})
</script>
