<template>
  <div class="flex flex-col gap-3">
    <p class="m-0 kt-text-body font-medium text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]" data-test="give-title">{{ what.title }}</p>
    <label v-if="store.people.length > MANY" class="kt-v2-edge kt-v2-card flex items-center gap-2 px-3 focus-within:!border-iolite" :class="touch ? '!rounded-xl h-11' : '!rounded-lg h-9'">
      <span class="i-carbon-search shrink-0 text-warm-400" />
      <input v-model="query" type="text" autocomplete="off" spellcheck="false" class="flex-1 min-w-0 h-full bg-transparent border-none outline-none text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :class="touch ? 'kt-text-emphasis' : 'kt-text-body'" :placeholder="t('give.search')" :aria-label="t('give.search')" data-test="give-search" />
    </label>
    <div role="radiogroup" :aria-label="t('give.to')" class="kt-v2-edge rounded-xl border overflow-y-auto max-h-[min(20rem,45vh)]" data-test="give-people">
      <label v-for="one in found" :key="one" class="kt-v2-line flex items-center gap-3 px-3 border-b last:border-b-0 cursor-pointer text-warm-800 dark:text-warm-100 hover:bg-warm-200/60 dark:hover:bg-warm-800/40 has-[:focus-visible]:bg-warm-200/60 dark:has-[:focus-visible]:bg-warm-800/40" :class="[touch ? 'min-h-12 kt-text-emphasis' : 'min-h-10 kt-text-body', one === modelValue ? 'bg-iolite/10 dark:bg-iolite/20' : '']" :data-test="`give-to-${one}`">
        <input type="radio" name="give-to" class="shrink-0 w-4 h-4 accent-iolite" :checked="one === modelValue" @change="$emit('update:modelValue', one)" />
        <span class="min-w-0 truncate" :title="one">{{ one }}</span>
      </label>
      <p v-if="!found.length" class="m-0 px-3 py-3 kt-text-body text-warm-500">{{ t("give.nobody") }}</p>
    </div>
    <p class="m-0 text-warm-600 dark:text-warm-300" :class="touch ? 'kt-text-body' : 'kt-text-caption'" data-test="give-stays">{{ t(`give.stays.${what.kind}`) }}</p>
    <p v-if="!outside" class="m-0 text-warm-500" :class="touch ? 'kt-text-body' : 'kt-text-caption'" data-test="give-looking">{{ t("give.looking") }}</p>
    <p v-else-if="outside.length" class="m-0 max-h-32 overflow-y-auto font-medium text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]" :class="touch ? 'kt-text-body' : 'kt-text-caption'" data-test="give-outside">{{ t("give.outside", { names: outside.join(", ") }) }}</p>
    <p v-if="fault" class="m-0 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="give-fault">{{ fault }}</p>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { useGivenStore } from "@/features/accounts/giving/given"
import { useI18n } from "@/platform/i18n/i18n"

/** The accounts to choose one from, by name, and what comes along with the copy of `what`: `outside` names
 *  that from outside the folder, null while it is looked for. */
defineProps({
  modelValue: { type: String, default: "" },
  what: { type: Object, required: true },
  outside: { type: Array, default: null },
  fault: { type: String, default: "" },
  touch: { type: Boolean, default: false },
})
defineEmits(["update:modelValue"])

// So many are seen at a glance.
const MANY = 8

const { t } = useI18n()
const store = useGivenStore()
const query = ref("")
const found = computed(() => {
  const wanted = query.value.trim().toLowerCase()
  return store.people.filter((one) => one.toLowerCase().includes(wanted))
})
</script>
