<template>
  <article v-if="hosts.always.length" class="kt-v2-card px-4 py-3" data-test="page-hosts">
    <h3 class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("app.hosts") }}</h3>
    <p class="kt-text-caption mt-0.5 text-warm-500">{{ t("app.hostsHint") }}</p>
    <ul class="mt-2 flex flex-col gap-1">
      <li v-for="host in hosts.always" :key="host" class="flex items-center gap-2 min-h-7 kt-text-caption text-warm-700 dark:text-warm-200">
        <span class="min-w-0 font-mono [overflow-wrap:anywhere]">{{ host }}</span>
        <KButton class="ml-auto shrink-0" size="sm" variant="ghost" :aria-label="`${t('app.hostRemove')}: ${host}`" @click="remove(host)">{{ t("app.hostRemove") }}</KButton>
      </li>
    </ul>
  </article>
</template>

<script setup>
import { onMounted } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import { usePageHostsStore } from "@/features/chat/widgets/app/page/pageHosts"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** The hosts that the user allowed for every page a creature makes, each to be removed; nothing without any. */
const hosts = usePageHostsStore()
const { t } = useI18n()

const remove = (host) => hosts.forget(host).catch((error) => ElMessage.error(apiErrorDetail(error, t("audit.failed"))))
onMounted(() => hosts.read().catch(() => {}))
</script>
