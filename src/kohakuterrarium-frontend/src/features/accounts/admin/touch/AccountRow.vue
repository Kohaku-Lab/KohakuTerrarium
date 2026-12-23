<template>
  <div class="min-h-14 flex items-start gap-1 py-2.5 border-0 border-b border-solid border-warm-200 dark:border-warm-700">
    <div class="flex-1 min-w-0 flex flex-col gap-0.5">
      <div class="flex flex-wrap items-center gap-x-2 text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]"><slot name="name" /></div>
      <KindLabel :account="account" brief />
      <div class="text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ under }}</div>
    </div>
    <div class="shrink-0 h-11 flex items-center"><slot /></div>
    <button type="button" class="shrink-0 w-11 h-11 flex items-center justify-center border-0 bg-transparent text-warm-500 active:text-iolite" :aria-label="t('history.actionsOf', { name })" aria-haspopup="dialog" :data-test="`account-more-${name}`" @click="$emit('more')"><span class="i-carbon-overflow-menu-horizontal text-lg" /></button>
  </div>
</template>

<script setup>
import KindLabel from "@/features/accounts/admin/KindLabel.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A user or an invitation on a touch screen: who, what it may do, a line under it, and everything else as `more`. */
defineProps({
  account: { type: Object, required: true },
  name: { type: String, required: true },
  under: { type: String, default: "" },
})
defineEmits(["more"])
const { t } = useI18n()
</script>
