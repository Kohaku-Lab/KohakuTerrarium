<template>
  <button type="button" class="min-w-0 max-w-full h-7 px-1.5 -mx-1.5 rounded-md border-none flex items-center gap-2 kt-text-body" :class="hosts.isSameOrigin ? 'bg-transparent text-warm-500 hover:text-warm-700 dark:hover:text-warm-300 hover:bg-warm-300/50 dark:hover:bg-warm-700/50' : 'bg-iolite/12 text-iolite dark:text-iolite-light font-medium hover:bg-iolite/20'" :title="t('hosts.chip', { name })" data-test="host-chip" @click="$emit('open')">
    <span class="shrink-0" :class="icon" />
    <span class="truncate">{{ name }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { onThisPhone } from "@/platform/device/phoneApp"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/** Which server the page works with; it stands out only when that is another one than the page's own. */
defineEmits(["open"])

const { t } = useI18n()
const { hostName } = useHostWords()
const hosts = useHostsStore()
const icon = computed(() => (!hosts.isSameOrigin ? "i-carbon-bare-metal-server" : onThisPhone() ? "i-carbon-mobile" : "i-carbon-laptop"))
const name = computed(() => hostName(hosts.loginHost))
</script>
