<template>
  <div v-if="names.length" class="kt-text-caption text-warm-500">
    <button type="button" class="p-0 bg-transparent border-none text-left kt-text-caption text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" :aria-expanded="open" data-test="tools-off" @click="open = !open"><span class="i-carbon-chevron-right align-[-2px] mr-1 transition-transform" :class="open && 'rotate-90'" />{{ t("worksAt.off", { what }) }}</button>
    <p v-if="open" class="m-0 mt-1 pl-5 font-mono kt-text-code break-words" data-test="tools-off-names">{{ names.join(", ") }}</p>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** What a creature cannot use at its place, by what it is about; the tools themselves on a press. */
const props = defineProps({ names: { type: Array, default: () => [] } })
const { t } = useI18n()
const open = ref(false)

const what = computed(() => {
  const has = (start) => props.names.some((name) => name.startsWith(start))
  const others = props.names.filter((name) => !/^(browser|computer)_/.test(name))
  const kind = { 1: "browser", 2: "screen", 3: "both" }[(has("browser_") ? 1 : 0) + (has("computer_") ? 2 : 0)]
  return [...(kind ? [t(`worksAt.off.${kind}`)] : []), ...others].join(", ")
})
</script>
