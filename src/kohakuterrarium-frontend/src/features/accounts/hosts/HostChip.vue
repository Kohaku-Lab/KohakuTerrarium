<template>
  <button type="button" class="min-w-0 max-w-full h-7 px-1.5 -mx-1.5 rounded-md border-none flex items-center gap-2 text-xs" :class="hosts.isSameOrigin ? 'bg-transparent text-warm-500 dark:text-warm-400 hover:text-warm-700 dark:hover:text-warm-300 hover:bg-warm-300/50 dark:hover:bg-warm-700/50' : 'bg-iolite/12 text-iolite dark:text-iolite-light font-medium hover:bg-iolite/20'" :title="t('hosts.chip', { name })" data-test="host-chip" @click="$emit('open')">
    <span class="shrink-0" :class="hosts.isSameOrigin ? 'i-carbon-laptop' : 'i-carbon-bare-metal-server'" />
    <span class="truncate">{{ name }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/** Which server the page works with; it stands out only when that is another one than the page's own. */
defineEmits(["open"])

const { t } = useI18n()
const { hostName } = useHostWords()
const hosts = useHostsStore()
const name = computed(() => hostName(hosts.loginHost))
</script>
