<template>
  <AppSheet :title="name" test-id="invitation-sheet" @close="$emit('close')">
    <div class="px-4 pt-2.5 pb-3 flex flex-col gap-1 text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">
      <KindLabel :account="invitation" />
      <p v-for="line in about" :key="line" class="m-0">{{ line }}</p>
    </div>
    <button type="button" :class="SHEET_ROW" class="!text-coral-shadow dark:!text-coral-light" data-test="invitation-revoke" @click="$emit('revoke')"><span :class="SHEET_ICON" class="i-carbon-trash-can !text-coral" />{{ t("admin.invitations.revoke") }}</button>
  </AppSheet>
</template>

<script setup>
import AppSheet from "@/design/sheet/AppSheet.vue"
import KindLabel from "@/features/accounts/admin/KindLabel.vue"
import { SHEET_ICON, SHEET_ROW } from "@/features/history/list/touch/look"
import { useI18n } from "@/platform/i18n/i18n"

/** One invitation opened from its row on a touch screen: all of it, and revoking it. */
defineProps({
  invitation: { type: Object, required: true },
  name: { type: String, required: true },
  about: { type: Array, default: () => [] },
})
defineEmits(["close", "revoke"])
const { t } = useI18n()
</script>
