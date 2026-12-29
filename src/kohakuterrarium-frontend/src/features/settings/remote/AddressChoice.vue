<template>
  <div v-if="ways.length > 1" class="flex flex-col items-start gap-1 max-w-full" data-test="address-choice">
    <p class="m-0 kt-text-caption text-warm-500">{{ t("remote.which") }}</p>
    <div class="flex max-md:flex-col max-md:self-stretch rounded-lg bg-warm-200/60 dark:bg-warm-800/70 p-0.5 max-w-full" role="tablist" :aria-label="t('remote.which')">
      <button v-for="way in ways" :key="way" type="button" role="tab" :aria-selected="way === chosen" class="min-h-7 max-md:min-h-11 px-3 rounded-md border-none cursor-pointer kt-text-caption" :class="way === chosen ? 'bg-white dark:bg-warm-950 text-warm-800 dark:text-warm-100 shadow-sm' : 'bg-transparent text-warm-500 hover:text-warm-800 dark:hover:text-warm-200'" :data-address-way="way" @click="wanted = way">{{ t(`remote.way.${way}`) }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** Which of several open addresses a code or the steps for an agent are for; the one opened last until somebody chooses. */
const props = defineProps({ ways: { type: Array, required: true } })
/** The chosen way. */
const model = defineModel({ type: String, default: "" })

const { t } = useI18n()
const wanted = ref("")
const chosen = computed(() => (props.ways.includes(wanted.value) ? wanted.value : props.ways[0] || ""))
watch(chosen, (way) => (model.value = way), { immediate: true })
// One that has just opened is what the user wants next.
watch(
  () => props.ways,
  (now, before) => {
    if (now[0] !== before[0] && !before.includes(now[0])) wanted.value = ""
  },
)
</script>
