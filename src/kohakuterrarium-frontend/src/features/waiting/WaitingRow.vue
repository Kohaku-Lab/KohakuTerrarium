<template>
  <button type="button" class="kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`waiting-row-${item.key}`">
    <span class="kt-text-title shrink-0" :class="item.drive ? 'i-carbon-stop-outline text-warm-500' : isPatient(item) ? OPEN_SIGN : ASKS_SIGN" />
    <span class="flex-1 min-w-0">
      <span class="block kt-text-emphasis leading-[1.3125rem] text-warm-800 dark:text-warm-100" :class="narrow ? 'flex items-baseline gap-2' : beside ? 'max-sm:flex max-sm:items-baseline max-sm:gap-2' : ''"
        ><PromptTitle :item="item" wrap :class="narrow ? 'flex-1' : beside ? 'max-sm:flex-1' : ''" /><span v-if="(narrow || beside) && since" class="shrink-0 font-normal kt-text-caption text-warm-500" :class="narrow ? '' : 'sm:hidden'">{{ since }}</span></span
      >
      <PathText v-if="isPath" class="font-mono kt-text-body leading-[1.125rem] text-warm-600 dark:text-warm-400" :path="line" />
      <span v-if="item.drive" class="block truncate kt-text-caption text-warm-500">{{ stoppedLine(item.drive) }}</span>
      <span v-else-if="line && !isPath" class="kt-text-body leading-[1.125rem] text-warm-600 dark:text-warm-400" :class="ask?.tool ? 'block truncate font-mono !kt-text-body' : 'line-clamp-2'">{{ line }}</span>
      <span v-if="item.awayAt" class="block kt-text-caption text-warm-500" data-test="waiting-later">{{ t("interaction.getsLater", { machine: item.awayAt }) }}</span>
      <SinceAsked v-if="now" :now="now" />
    </span>
    <span v-if="more" class="shrink-0 kt-text-body font-semibold text-amber-shadow dark:text-amber-light" :aria-label="t('touch.waiting.open', { n: more + 1 })" data-test="waiting-more">+{{ more }}</span>
    <span v-if="since && !narrow" class="shrink-0 kt-text-caption text-warm-500" :class="beside ? 'max-sm:hidden' : ''" data-test="waiting-since">{{ since }}</span>
    <span v-if="!beside" class="i-carbon-chevron-right text-warm-400 shrink-0" />
  </button>
</template>

<script setup>
import { computed } from "vue"

import { ASKS_SIGN, OPEN_SIGN } from "@/design/signs"
import PathText from "@/design/PathText.vue"
import { baseName } from "@/design/format/paths"
import { parseLocalPath } from "@/features/markdown/localPaths"
import { whenLabel } from "@/state/sessions/saved/historyRows"
import { stopWords } from "@/features/drives/store/stopWords"
import PromptTitle from "@/features/waiting/PromptTitle.vue"
import SinceAsked from "@/features/waiting/SinceAsked.vue"
import { askOf, deedOf } from "@/state/waiting/approval"
import { isPatient } from "@/features/questions/model"
import { askedAt, openCount } from "@/features/waiting/model"
import { shownWho } from "@/state/waiting/shownWho"
import { useI18n } from "@/platform/i18n/i18n"

/** One waiting question as a row: who asks for what, since when, and the start of it, or its session when only who waits is known; "+2" says how many more the same creature asks. `now` is what became of its work, see `useSinceAsked`. `narrow` is for a column beside something, where the time stands behind the title. With `beside` a control stands next to it, in the place of the arrow. */
const props = defineProps({ item: { type: Object, required: true }, session: { type: String, default: "" }, now: { type: Object, default: null }, beside: Boolean, narrow: Boolean })
const { t } = useI18n()
const { stoppedLine } = stopWords(t)
const since = computed(() => whenLabel(askedAt(props.item), t))
const more = computed(() => openCount([props.item]) - 1)
const ask = computed(() => askOf(props.item))
// The title names the file already.
const named = computed(() => ask.value?.tool && baseName(ask.value.text) === ask.value.text && deedOf(ask.value, t).includes(ask.value.text))
const line = computed(() => (!named.value && ask.value?.text) || (props.session === shownWho(props.item) ? "" : props.session))
// A command is never taken for one: its beginning is what counts.
const isPath = computed(() => Boolean(ask.value?.tool && !/\s/.test(line.value) && parseLocalPath(line.value)))
</script>
