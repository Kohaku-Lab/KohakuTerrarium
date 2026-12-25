<template>
  <li class="kt-v2-b rounded-xl border flex items-stretch overflow-hidden" :class="active ? 'border-iolite/60 bg-iolite/8' : 'kt-v2-edge bg-[var(--v2-card)] hover:border-iolite/40'" :data-test="`host-${host.id || 'page'}`">
    <button type="button" class="flex-1 min-w-0 min-h-16 flex items-center gap-3 pl-4 pr-2 py-2.5 bg-transparent border-none text-left" :aria-current="active" data-test="host-use" @click="$emit('use')">
      <span class="w-2 h-2 rounded-full shrink-0" :class="status.dot" />
      <span class="flex-1 min-w-0 flex flex-col gap-0.5">
        <span class="truncate kt-text-emphasis sm:kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ hostName(host) }}</span>
        <span v-if="where" class="truncate kt-text-caption text-warm-500">{{ where }}</span>
        <span class="truncate kt-text-caption text-warm-600 dark:text-warm-300" data-test="host-status">{{ user ? `${status.text} · ${user}` : status.text }}</span>
      </span>
      <span v-if="active" class="i-carbon-checkmark-filled kt-text-title shrink-0 text-iolite dark:text-iolite-light" role="img" :aria-label="t('hosts.active')" />
    </button>
    <button v-if="!host.answer" type="button" class="w-12 shrink-0 flex items-center justify-center bg-transparent border-none text-warm-500 hover:text-iolite dark:hover:text-iolite-light" :title="t('hosts.edit')" :aria-label="`${t('hosts.edit')}: ${hostName(host)}`" data-test="host-edit" @click="$emit('edit')"><span class="i-carbon-settings-adjust kt-text-title" /></button>
  </li>
</template>

<script setup>
import { computed } from "vue"

import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { isPhone } from "@/features/accounts/hosts/places/phoneHost"
import { shownAddress } from "@/platform/hosts/address"
import { useI18n } from "@/platform/i18n/i18n"

/** One server: its name, its address, how it answers and who is logged in. A tap uses it. One that brings its own `answer` has no settings here. */
const props = defineProps({
  host: { type: Object, required: true },
  answer: { type: Object, default: null },
  active: { type: Boolean, default: false },
})
defineEmits(["use", "edit"])

const { t } = useI18n()
const { hostName, hostStatus } = useHostWords()
const status = computed(() => hostStatus(props.answer))
const user = computed(() => props.answer?.user?.username || "")
const where = computed(() => {
  if (isPhone(props.host)) return ""
  const address = shownAddress(props.host.url)
  return props.host.id === null && props.answer?.name && props.answer.name !== hostName(props.host) ? `${props.answer.name} · ${address}` : address
})
</script>
