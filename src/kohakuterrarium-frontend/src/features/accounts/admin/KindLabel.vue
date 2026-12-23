<template>
  <span class="inline-flex flex-col min-w-0 text-left">
    <span class="text-[12px]" :class="limited ? 'text-warm-600 dark:text-warm-300' : 'text-amber'">{{ word }}</span>
    <span v-if="limited" class="text-[11px] text-warm-400 break-all">{{ [t("kinds.ownFolder"), ...account.folders].join(", ") }}</span>
  </span>
</template>

<script setup>
import { computed } from "vue"

import { isLimited } from "@/features/accounts/admin/accountKind"
import { useI18n } from "@/platform/i18n/i18n"

/** What a user or an invitation may do, in a word, with the folders of a limited one. */
const props = defineProps({ account: { type: Object, required: true } })
const { t } = useI18n()
const limited = computed(() => isLimited(props.account))
const word = computed(() => t(props.account.role === "admin" ? "kinds.admin" : limited.value ? "kinds.limited" : "kinds.trusted"))
</script>
