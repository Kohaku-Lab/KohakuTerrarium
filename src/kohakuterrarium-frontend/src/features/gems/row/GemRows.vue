<template>
  <div v-if="(gems.loaded || node.nextTry) && !gems.missing" data-test="gem-rows">
    <button v-for="row in shown" :key="row.key" type="button" class="w-full flex items-center text-left transition-colors" :class="[touch ? TOUCH : RAIL, !touch && row.tab && tabs.activeId === row.tab.id ? '!text-warm-800 dark:!text-warm-200 bg-warm-300/50 dark:bg-warm-700/50 font-medium' : '']" :aria-current="row.tab && tabs.activeId === row.tab.id ? 'page' : undefined" :disabled="!row.tab" :data-test="`gem-row-${row.key}`" @click="tabs.openTab(row.tab)">
      <GemFace v-if="touch" :look="row.look" :state="row.state" :size="34" :class="pictured(row) ? 'round-left' : ''" />
      <!-- As wide as the icons of the rows below, whatever the size of the text. -->
      <span v-else class="w-[1.2em] h-5 shrink-0 flex items-center">
        <GemFace v-if="pictured(row)" class="round-left" :look="row.look" :state="row.state" :size="20" />
        <span v-else class="i-carbon-gem shrink-0" :class="row.state === 'working' ? 'text-aquamarine' : ''" data-test="gem-sign" />
      </span>
      <span class="min-w-0" :class="touch ? 'flex-1' : 'truncate'">
        <span class="block truncate" :class="touch ? 'kt-text-emphasis leading-[1.3125rem] text-warm-800 dark:text-warm-100' : ''">{{ row.name }}</span>
        <span v-if="touch" class="block truncate kt-text-body leading-[1.125rem]" :class="row.tone">{{ row.says }}</span>
      </span>
      <span v-if="!touch" class="ml-auto pl-2 shrink-0 kt-text-caption font-normal" :class="row.tone">{{ row.says }}</span>
      <span v-else-if="row.tab" class="i-carbon-chevron-right text-warm-400 shrink-0" />
    </button>
    <button v-if="folded || unfolded" type="button" class="w-full flex items-center text-left transition-colors" :class="RAIL" :aria-expanded="unfolded" data-test="gem-rows-more" @click="unfolded = !unfolded">
      <span class="w-[1.2em] flex shrink-0"><span :class="unfolded ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" /></span>{{ unfolded ? t("gems.row.fewer") : t("gems.row.more", { n: folded }) }}<span v-if="foldedNews" class="ml-auto pl-2 shrink-0 kt-text-caption font-normal text-sage-ink">{{ t("gems.row.results") }}</span>
    </button>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from "vue"

import GemFace from "@/features/gems/face/GemFace.vue"
import { lookOf } from "@/features/looks/store/catalog"
import { facesShown } from "@/features/looks/store/shown"
import { whenNext } from "@/features/gems/model/times"
import { shownGems } from "@/features/gems/row/shownGems"
import { useNodeProcessStore } from "@/features/cluster/store/nodeProcess"
import { useGemsStore } from "@/features/gems/store/gems"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/gemsTexts"

/** The line of each Gem: what it does now or when it wakes next. Without one, the way to set one up. In the sidebar a long list is folded: of the rest only those that work, wait for the user or failed are shown, and the line that unfolds it says when there are results. */
const props = defineProps({ touch: { type: Boolean, default: false } })

const RAIL = "gap-2 px-3 py-1.5 kt-text-body text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 hover:text-warm-800 dark:hover:text-warm-200"
const TOUCH = "kt-v2-line min-h-14 gap-3 px-4 py-2 border-x-0 border-t-0 border-b active:bg-warm-200/60 dark:active:bg-warm-800"
const PLAIN = "text-warm-600 dark:text-warm-400"

const gems = useGemsStore()
const node = useNodeProcessStore()
const tabs = useTabsStore()
const locale = useLocaleStore()
const { t } = useI18n()

const pictured = (row) => facesShown.value && !!lookOf(row.look)
const stopped = computed(() => ({ says: t("gems.row.stopped", { time: node.nextTry }), tone: "text-coral-shadow dark:text-coral-light" }))

const rows = computed(() => {
  // The process of the creatures knows which Gems there are.
  if (!gems.loaded) return [{ key: "stopped", name: "Gems", state: "waiting", ...stopped.value }]
  if (!gems.gems.length) return [{ key: "new", name: "Gems", state: "waiting", says: t("gems.row.setUp"), tone: PLAIN, tab: { kind: "gem", id: "gem" } }]
  return gems.gems.map((gem) => ({ key: gem.id, name: gem.name, look: gem.look, state: gem.state, matters: gem.state === "working" || !!gem.questions?.length || !!gem.failures, news: !!gem.unopened_results, ...saying(gem), tab: { kind: "gem", id: `gem:${gem.id}`, name: gem.name } }))
})

const unfolded = ref(false)
const shown = computed(() => (props.touch || unfolded.value ? rows.value : shownGems(rows.value, (row) => row.matters || tabs.activeId === row.tab?.id)))
const folded = computed(() => rows.value.length - shown.value.length)
const foldedNews = computed(() => rows.value.some((row) => row.news && !shown.value.includes(row)))

function saying(gem) {
  if (gem.state === "elsewhere") return { says: t("gems.row.elsewhere"), tone: PLAIN }
  if (node.nextTry) return stopped.value
  if (gem.questions?.length) return { says: t("touch.ask.waits"), tone: "text-amber-shadow dark:text-amber-light font-medium" }
  if (gem.state === "working") return { says: t("gems.row.working"), tone: "text-aquamarine-shadow dark:text-aquamarine-light" }
  if (gem.unopened_results) return { says: t("gems.row.results"), tone: "text-sage-ink" }
  const when = whenNext(gem.next_wake.at, t, locale.locale)
  if (gem.failures) return { says: props.touch ? t("gems.row.again", { when }) : when, tone: "text-coral-shadow dark:text-coral-light" }
  return { says: props.touch ? t("gems.row.next", { when }) : when, tone: PLAIN }
}

onBeforeUnmount(gems.watch())
</script>
