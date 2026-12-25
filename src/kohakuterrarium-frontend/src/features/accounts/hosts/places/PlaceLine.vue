<template>
  <button type="button" class="kt-v2-line w-full min-h-11 px-4 flex items-center gap-2 border-x-0 border-t-0 border-b bg-transparent text-left kt-text-caption text-warm-500 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="place-line" data-control="place.choose" @click="choose">
    <span :class="phone ? 'i-carbon-mobile' : 'i-carbon-laptop'" class="shrink-0" aria-hidden="true" />
    <span class="flex-1 min-w-0 truncate">{{ whereRuns() }}</span>
    <span class="i-carbon-chevron-right shrink-0 text-warm-400" aria-hidden="true" />
  </button>
</template>

<script setup>
import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { onThisPhone } from "@/platform/device/phoneApp"
import { useHostsStore } from "@/platform/hosts/hosts"

/** On the first page of a phone: where the KT on it runs; a tap leads to the other places. */
const { whereRuns } = useHostWords()
const phone = useHostsStore().isSameOrigin && onThisPhone()
const choose = () => window.dispatchEvent(new Event("kt-open-host-picker"))
</script>
