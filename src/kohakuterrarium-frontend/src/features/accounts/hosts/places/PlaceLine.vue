<template>
  <button type="button" class="kt-v2-line w-full min-h-11 px-4 flex items-center gap-2 border-x-0 border-t-0 border-b bg-transparent text-left kt-text-caption text-warm-500 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="place-line" data-control="place.choose" @click="choose">
    <span :class="phone ? 'i-carbon-mobile' : 'i-carbon-laptop'" class="shrink-0" aria-hidden="true" />
    <span class="flex-1 min-w-0 truncate">{{ several ? `${whereRuns()} · ${several}` : whereRuns() }}</span>
    <span class="i-carbon-chevron-right shrink-0 text-warm-400" aria-hidden="true" />
  </button>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from "vue"

import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { computersOfApp, onHand, onThisPhone } from "@/platform/device/phoneApp"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/** On the first page of a phone: where the KT on it runs, and whether there are several computers; a tap leads to the other places. */
const { t } = useI18n()
const { whereRuns } = useHostWords()
const computers = ref(computersOfApp())
onBeforeUnmount(onHand("computers", () => (computers.value = computersOfApp())))
const several = computed(() => (computers.value > 1 ? t("appPlace.several", { count: computers.value }) : ""))
const phone = useHostsStore().isSameOrigin && onThisPhone()
const choose = () => window.dispatchEvent(new Event("kt-open-host-picker"))
</script>
