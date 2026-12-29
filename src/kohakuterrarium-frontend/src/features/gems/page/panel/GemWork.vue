<template>
  <section data-test="gem-work">
    <h2 class="m-0 mb-2 kt-text-caption font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">{{ t("gems.work.title") }}</h2>
    <form class="mb-1 flex items-center gap-1" @submit.prevent="add">
      <input v-model="what" type="text" class="kt-v2-card kt-v2-b flex-1 min-w-0 h-9 px-3 !rounded-lg border outline-none focus:!border-iolite kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :placeholder="t('gems.work.add')" :aria-label="t('gems.work.add')" data-test="gem-work-new" />
      <button type="submit" class="w-9 h-9 shrink-0 flex items-center justify-center rounded-lg text-iolite hover:bg-iolite/10 disabled:text-warm-400" :disabled="!what.trim()" :aria-label="t('gems.work.add')"><span class="i-carbon-add" /></button>
    </form>
    <ul class="m-0 p-0 list-none">
      <li v-for="item in open" :key="item.id" class="kt-v2-line group border-b last:border-b-0 py-2 flex items-start gap-2" :data-test="`gem-work-${item.id}`">
        <button type="button" class="kt-tap-around mt-[2px] w-[18px] h-[18px] shrink-0 rounded-full border border-solid border-warm-400 dark:border-warm-500 flex items-center justify-center text-transparent hover:text-sage-ink hover:border-sage" :aria-label="t('gems.work.finish', { what: item.what })" @click="$emit('change', item.id, { state: 'done' })"><span class="i-carbon-checkmark kt-text-caption" /></button>
        <span class="flex-1 min-w-0">
          <span class="block kt-text-body leading-[1.1875rem] text-warm-800 dark:text-warm-100 break-words">{{ item.what }}</span>
          <span class="block kt-text-caption text-warm-600 dark:text-warm-400">{{ about(item) }}</span>
        </span>
        <button type="button" class="kt-tap-around w-6 h-6 shrink-0 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-100 md:opacity-0 [@media(pointer:coarse)]:!opacity-100 group-hover:opacity-100 focus-visible:opacity-100" :aria-label="t('gems.work.remove', { what: item.what })" @click="$emit('remove', item.id)"><span class="i-carbon-close" /></button>
      </li>
    </ul>
    <p v-if="!open.length" class="m-0 py-3 kt-text-body text-warm-600 dark:text-warm-400">{{ t(soon ? "gems.work.emptySoon" : "gems.work.empty") }}</p>
    <details v-if="done.length" class="mt-2 kt-text-caption text-warm-600 dark:text-warm-400">
      <FoldSummary class="py-1">{{ t("gems.work.done", { n: done.length }) }}</FoldSummary>
      <ul class="m-0 p-0 list-none">
        <li v-for="item in done" :key="item.id" class="py-1 flex items-start gap-2">
          <span class="mt-[2px] shrink-0" :class="item.state === 'done' ? 'i-carbon-checkmark text-sage-ink' : 'i-carbon-close text-warm-500'" /><span class="min-w-0 break-words">{{ item.what }}</span>
        </li>
      </ul>
    </details>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import FoldSummary from "@/design/FoldSummary.vue"
import { timeText } from "@/features/triggers/timeText"
import { ruleText } from "@/state/gems/times"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useI18n } from "@/platform/i18n/i18n"

/** The list of a Gem, which the user edits as it does itself. */
const props = defineProps({
  items: { type: Array, required: true },
  // Whether a new entry of the user wakes it.
  soon: { type: Boolean, default: false },
})
// `add` comes with a function to call with whether it was taken.
const emit = defineEmits(["add", "change", "remove"])

const OPEN = ["waiting", "open", "idea"]

const { t } = useI18n()
const locale = useLocaleStore()
const what = ref("")
const open = computed(() => props.items.filter((item) => OPEN.includes(item.state)).sort((a, b) => OPEN.indexOf(a.state) - OPEN.indexOf(b.state)))
const done = computed(() => props.items.filter((item) => !OPEN.includes(item.state)).sort((a, b) => b.changed - a.changed))

/** Whether it comes back by itself, so that it is never begun or finished. */
const comesBack = ({ state, wake }) => state === "open" && !!wake && wake.kind !== "once"
const whenOf = ({ wake }) => (wake?.kind === "happening" ? timeText(wake, t) : ruleText(wake, t, locale.locale))
const about = (item) => [comesBack(item) ? "" : t(`gems.work.${item.state}`), whenOf(item), item.source === "user" ? t("gems.work.yours") : "", item.note].filter(Boolean).join(" · ")

const adding = ref(false)
function add() {
  const said = what.value
  if (!said.trim() || adding.value) return
  adding.value = true
  emit("add", said.trim(), (taken) => {
    adding.value = false
    if (taken && what.value === said) what.value = ""
  })
}
</script>
