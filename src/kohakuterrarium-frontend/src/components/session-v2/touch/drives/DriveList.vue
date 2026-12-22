<template>
  <div class="overflow-y-auto overscroll-contain pb-4" data-test="drive-list">
    <p v-if="store.error && !store.order.length" class="px-4 py-3 text-sm text-coral-shadow dark:text-coral-light" role="alert">{{ store.error }}</p>
    <p v-else-if="!store.order.length" class="px-4 py-6 text-sm text-warm-600 dark:text-warm-400">{{ t("touch.drive.none") }}</p>
    <button v-for="record in store.list" :key="record.drive_id" type="button" class="kt-v2-line w-full min-h-[60px] flex items-start gap-3 px-4 py-2.5 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`drive-${record.drive_id}`" @click="ctx.openSide('drive', { driveId: record.drive_id })">
      <span class="w-5 mt-0.5 shrink-0 text-base" :class="[statusLook(record.status).icon, TONE_TEXT[statusLook(record.status).tone]]" />
      <span class="flex-1 min-w-0">
        <span class="kt-drive-title text-[15px] leading-[21px] text-warm-800 dark:text-warm-100">{{ record.title || record.drive_id }}</span>
        <span class="block truncate text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">{{ line(record) }}</span>
        <span v-if="troubles(record)" class="block text-[13px] leading-[19px] text-amber-shadow dark:text-amber-light">{{ troubles(record) }}</span>
      </span>
    </button>
  </div>
</template>

<script setup>
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { useSessionDrives } from "@/components/session-v2/model/useSessionDrives"
import { assigneeName, driveTroubles, statusLook } from "@/components/session-v2/touch/drives/driveModel"
import { useDriveText } from "@/composables/useDriveText"
import { TONE_TEXT } from "@/utils/driveStatus"
import { useI18n } from "@/utils/i18n"

/** The session's drives: how each stands and who has it; a row opens it. */
const ctx = useSessionV2()
const { t } = useI18n()
const { status } = useDriveText()
const { store } = useSessionDrives(ctx)

function line(record) {
  const who = assigneeName(record, ctx.instance.value?.creatures)
  return [status(record.status), who || t("touch.drive.nobody"), record.kind].filter(Boolean).join(" · ")
}

const troubles = (record) =>
  driveTroubles(record, store.deliveryFlags[record.drive_id])
    .map((key) => t(key))
    .join(" · ")
</script>

<style scoped>
.kt-drive-title {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
}
</style>
