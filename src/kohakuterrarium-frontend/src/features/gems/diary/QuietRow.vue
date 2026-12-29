<template>
  <div class="min-w-0" data-test="diary-quiet">
    <button type="button" class="kt-tap-around max-w-full flex items-start gap-1.5 text-left kt-text-caption leading-[1.1875rem] text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200" :aria-expanded="open" data-test="diary-quiet-more" @click="open = !open">
      <time v-if="!many" class="shrink-0 tabular-nums">{{ clockTime(row.quiet[0].started) }}</time>
      <span class="min-w-0 break-words" :class="open && !many ? 'whitespace-pre-line' : 'line-clamp-2'">{{ many ? quietText(row, t) : open ? plainText(words(row.quiet[0])) : plainLine(words(row.quiet[0])) }}</span>
      <span :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="mt-[0.2em] shrink-0" />
    </button>
    <template v-if="open && !many">
      <p class="m-0 kt-text-caption text-warm-600 dark:text-warm-400">{{ reasons(row.quiet[0]) }}</p>
      <WakeCost :entry="row.quiet[0]" />
    </template>
    <ol v-else-if="open" class="m-0 mt-1.5 p-0 list-none flex flex-col gap-1.5">
      <li v-for="one in [...row.quiet].reverse()" :key="one.seq" class="grid grid-cols-[auto_1fr] gap-x-3 kt-text-caption leading-[1.1875rem] text-warm-600 dark:text-warm-400">
        <time class="font-mono kt-text-caption tabular-nums whitespace-nowrap">{{ row.days ? whenNext(one.started, t, locale.locale) : clockTime(one.started) }}</time>
        <span class="min-w-0 break-words whitespace-pre-line">{{ plainText(words(one)) }}</span>
      </li>
    </ol>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { plainLine, plainText } from "@/state/message/plainText"
import WakeCost from "@/features/gems/diary/WakeCost.vue"
import { quietText } from "@/features/gems/model/diary"
import { whyText } from "@/state/gems/why"
import { whenNext } from "@/state/gems/times"
import { clockTime } from "@/platform/time/clockTime"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"

/** Wakes that found nothing: one in the Gem's own words, several as one line that opens to each. */
const props = defineProps({
  // `{quiet: [entries], days}` of the diary.
  row: { type: Object, required: true },
})

const { t } = useI18n()
const locale = useLocaleStore()
const open = ref(false)
const many = computed(() => props.row.quiet.length > 1)
const words = (entry) => (entry.said || "").trim() || t("gems.diary.quiet")
const reasons = (entry) => entry.why.map((one) => whyText(one, t)).join(t("gems.diary.and"))
</script>
