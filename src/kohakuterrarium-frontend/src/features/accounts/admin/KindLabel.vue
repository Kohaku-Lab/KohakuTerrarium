<template>
  <span class="inline-flex flex-col min-w-0 text-left">
    <span class="kt-text-caption" :class="limited ? 'text-warm-600 dark:text-warm-300' : 'text-amber'">{{ word }}</span>
    <span v-if="limited && brief" class="kt-text-caption leading-[1.125rem] text-warm-600 dark:text-warm-400 line-clamp-2 [overflow-wrap:anywhere]">{{ folders.join(" · ") }}</span>
    <template v-else-if="limited">
      <span v-for="folder in folders" :key="folder" class="kt-text-caption leading-snug text-warm-400 [overflow-wrap:anywhere]">{{ folder }}</span>
    </template>
  </span>
</template>

<script setup>
import { computed } from "vue"

import { isLimited } from "@/features/accounts/admin/accountKind"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"

/** What a user or an invitation may do, in a word, with the folders of a limited one, on two lines at most with `brief`. */
const props = defineProps({ account: { type: Object, required: true }, brief: { type: Boolean, default: false } })
const { t } = useI18n()
const limited = computed(() => isLimited(props.account))
const folders = computed(() => [t("kinds.ownFolder"), ...(props.account.folders || [])])
const word = computed(() => t(props.account.role === "admin" ? "kinds.admin" : limited.value ? "kinds.limited" : "kinds.trusted"))
</script>
