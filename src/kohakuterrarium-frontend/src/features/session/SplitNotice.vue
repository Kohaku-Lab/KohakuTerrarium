<template>
  <div class="shrink-0">
    <div v-for="split in splits" :key="split.id" class="kt-v2 kt-v2-line kt-v2-panel border-b px-4 py-2 flex items-start gap-3 kt-text-body leading-5" role="status" data-test="split-notice">
      <span class="i-carbon-branch shrink-0 mt-0.5 text-warm-500" />
      <p class="m-0 min-w-0 flex-1 break-words text-warm-700 dark:text-warm-200">{{ sentence(split) }}</p>
      <button type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 font-medium kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="split-open" @click="open(split)">{{ t("split.open") }}</button>
      <button type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 mt-0.5 text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" :title="t('split.close')" :aria-label="t('split.close')" data-test="split-close" @click="drop(split.id)"><span class="i-carbon-close block kt-text-emphasis" /></button>
    </div>
  </div>
</template>

<script setup>
import { openSessionScope } from "@/features/attention/attentionNavigation"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useSplits } from "@/features/session/model/useSplits"
import { useV2T } from "@/features/session/model/v2Strings"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"

/** Tells that creatures of this session live in one of their own now, and leads there. */
const NAMES = 4

const t = useV2T()
const { locale } = useI18n()
const { splits, drop } = useSplits(useSessionV2())

function sentence({ creatures, channels }) {
  const names = [...creatures.map(({ name }) => name), ...channels.map((name) => `#${name}`)]
  const more = names.length - NAMES
  const shown = more > 0 ? [...names.slice(0, NAMES), t("split.more", { n: more })] : names
  return t(names.length === 1 ? "split.one" : "split.some", { names: listText(shown, locale.value) })
}

function open(split) {
  drop(split.id)
  openSessionScope(split.id)
}
</script>
