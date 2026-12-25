<template>
  <div data-test="symbiont-rows">
    <button v-for="one in store.here" :key="one.id" type="button" class="w-full flex items-center text-left transition-colors" :class="[touch ? TOUCH : RAIL, !touch && tabs.activeId === `symbiont:${one.id}` ? '!text-warm-800 dark:!text-warm-200 bg-warm-300/50 dark:bg-warm-700/50 font-medium' : '']" :aria-current="tabs.activeId === `symbiont:${one.id}` ? 'page' : undefined" :data-test="`symbiont-row-${one.name}`" @click="tabs.openTab({ kind: 'symbiont', id: `symbiont:${one.id}`, name: one.name })">
      <GuestMark :class="touch ? 'kt-text-h2 mx-[5px]' : 'kt-text-emphasis'" />
      <span class="min-w-0" :class="touch ? 'flex-1' : 'shrink-0 max-w-[60%]'">
        <span class="block truncate" :class="touch ? 'kt-text-emphasis leading-[1.3125rem] text-warm-800 dark:text-warm-100' : ''">{{ one.name }}</span>
        <span v-if="touch" class="block truncate kt-text-body leading-[1.125rem]" :class="tone(one)">{{ says(one) }}</span>
      </span>
      <span v-if="!touch" class="ml-auto pl-2 min-w-0 truncate kt-text-caption font-normal" :class="tone(one)">{{ says(one) }}</span>
      <span v-else class="i-carbon-chevron-right text-warm-400 shrink-0" />
    </button>
  </div>
</template>

<script setup>
import { onBeforeUnmount } from "vue"

import GuestMark from "@/design/GuestMark.vue"
import { presenceText } from "@/features/symbionts/model/presence"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** The line of each outside agent that manages KT and was heard of lately; nothing when there is none. */
defineProps({ touch: { type: Boolean, default: false } })

const RAIL = "gap-2 px-3 py-1.5 kt-text-body text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 hover:text-warm-800 dark:hover:text-warm-200"
const TOUCH = "kt-v2-line min-h-14 gap-3 px-4 py-2 border-x-0 border-t-0 border-b active:bg-warm-200/60 dark:active:bg-warm-800"

const store = useSymbiontsStore()
const tabs = useTabsStore()
const { t, locale } = useI18n()

const says = (one) => {
  if (one.questions?.length) return t("touch.ask.asksYou")
  return one.unread ? t("symbionts.unread", { n: one.unread }) : presenceText(one, t, locale.value)
}
const tone = (one) => (one.unread || one.questions?.length ? "text-sage-ink" : "text-warm-600 dark:text-warm-400")

onBeforeUnmount(store.watch())
</script>
