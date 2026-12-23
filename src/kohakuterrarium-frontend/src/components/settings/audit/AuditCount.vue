<template>
  <span v-if="audit.fresh.length" class="min-w-4 h-4 px-1 rounded-full bg-amber/20 text-amber-shadow dark:text-amber-light text-[10px] leading-4 text-center tabular-nums" :title="t('audit.fresh', { n: audit.fresh.length })" data-test="audit-count">{{ audit.fresh.length }}</span>
</template>

<script setup>
import { watch } from "vue"

import { useAuditStore } from "@/stores/audit"
import { useAuthStore } from "@/stores/auth"
import { useHostsStore } from "@/stores/hosts"
import { useI18n } from "@/utils/i18n"

/** How many things were opened since the audit page was last looked at; nothing when there are none. */
const audit = useAuditStore()
const auth = useAuthStore()
const hosts = useHostsStore()
const { t } = useI18n()

watch(
  () => [hosts.activeHostId, auth.mayChangeHost],
  () => audit.loadQuietly(),
  { immediate: true },
)
</script>
