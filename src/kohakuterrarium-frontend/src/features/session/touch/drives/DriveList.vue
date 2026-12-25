<template>
  <div class="overflow-y-auto overscroll-contain pb-4" data-test="drive-list">
    <DrivesAway />
    <p v-if="store.error && !store.order.length" class="px-4 py-3 text-sm text-coral-shadow dark:text-coral-light" role="alert">{{ store.error }}</p>
    <p v-else-if="!store.loaded" class="px-4 py-6 text-sm text-warm-600 dark:text-warm-400" role="status" data-test="drives-loading">{{ t("touch.session.loading") }}</p>
    <p v-else-if="!store.order.length && !away" class="px-4 py-6 text-sm text-warm-600 dark:text-warm-400">{{ t("touch.drive.none") }} {{ t("touch.drive.about") }}</p>
    <div v-if="kinds" class="px-4 py-3">
      <button v-if="kinds.length" type="button" class="w-full min-h-12 kt-v2-b rounded-xl border border-iolite/50 flex items-center justify-center gap-2 text-base font-medium text-iolite dark:text-iolite-light active:bg-iolite/10" data-test="drive-new" @click="ctx.openSide('newDrive', { kinds })"><span class="i-carbon-add shrink-0" />{{ t("touch.drive.new") }}</button>
      <p v-else class="text-sm text-warm-600 dark:text-warm-400" data-test="drives-off">{{ t("touch.drive.off") }}</p>
    </div>
    <button v-for="record in store.list" :key="record.drive_id" type="button" class="kt-v2-line w-full min-h-[60px] flex items-start gap-3 px-4 py-2.5 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`drive-${record.drive_id}`" @click="ctx.openSide('drive', { driveId: record.drive_id })">
      <span class="w-5 mt-0.5 shrink-0 text-base" :class="[statusLook(record).icon, TONE_TEXT[statusLook(record).tone]]" />
      <span class="flex-1 min-w-0">
        <span class="kt-drive-title text-[15px] leading-[21px] text-warm-800 dark:text-warm-100">{{ record.title || record.drive_id }}</span>
        <span class="block truncate text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">{{ line(record) }}</span>
        <StoppedLines :record="record" />
        <span v-if="changed(record)" class="block truncate text-[13px] leading-[19px] text-warm-600 dark:text-warm-400" data-test="drive-change">{{ changed(record) }}</span>
        <span v-if="troubles(record)" class="block text-[13px] leading-[19px] text-amber-shadow dark:text-amber-light">{{ troubles(record) }}</span>
      </span>
    </button>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import StoppedLines from "@/features/drives/StoppedLines.vue"
import DrivesAway from "@/features/session/drives/DrivesAway.vue"
import { machinesAway } from "@/features/session/model/widgets/machinesAway"
import { creatureNames } from "@/features/session/model/creatureNames"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { assigneeName, driveTroubles, statusLook } from "@/features/session/touch/drives/driveModel"
import { creatableKinds } from "@/features/session/touch/drives/newDrive"
import { useDriveText } from "@/features/drives/store/useDriveText"
import { useNow } from "@/platform/time/useNow"
import { TONE_TEXT } from "@/features/drives/store/driveStatus"
import { useI18n } from "@/platform/i18n/i18n"

/** The session's drives: how each stands and who has it; a row opens it, and a button creates one when this machine runs any kind. */
const ctx = useSessionV2()
const { t } = useI18n()
const { standing, change, kind } = useDriveText()
const now = useNow(30000)
const { store } = useSessionDrives(ctx)
// An empty list may only mean that the machine with the drives is not here.
const away = machinesAway(ctx.chat)
const kinds = ref(null)

onMounted(async () => (kinds.value = await creatableKinds(ctx.instance.value?.home_node)))

function line(record) {
  const who = assigneeName(record, names.value)
  return [standing(record), who || t("touch.drive.nobody"), kind(record.kind)].filter(Boolean).join(" · ")
}

const names = computed(() => creatureNames(ctx.instance.value))
const changed = (record) => change(record, names.value, now.value)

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
  overflow-wrap: anywhere;
}
</style>
