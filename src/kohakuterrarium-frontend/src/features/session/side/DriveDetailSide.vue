<template>
  <div class="h-full flex flex-col min-h-0" data-test="v2-side-drive">
    <div v-if="!record" class="flex-1 flex items-center justify-center kt-text-caption text-warm-400">{{ store.loading ? t("side.drive.loading") : t("side.drive.missing") }}</div>
    <DriveDetail v-else :record="record" :session-id="ctx.sessionId.value" :names="names" :detail="store.selectedId === driveId ? store.detail : null" :deliveries="store.deliveries[driveId] || []" :flags="store.deliveryFlags[driveId]" :allowed-actions="record.allowed_actions || []" :replaying="actions.replaying.value" :pending-proposal="store.pendingProposals[driveId] || null" @transition="actions.onTransition" @wake="actions.onWake" @assign="actions.onAssign" @unassign="actions.onUnassign" @transfer-owner="actions.onTransferOwner" @report-progress="actions.onProgress" @propose-terminal="actions.onProposeTerminal" @verify-terminal="actions.onVerifyTerminal" @replay="actions.onReplay" @edit="edit" @decided="store.reconcile()" />
    <DriveEditor v-model="editing" mode="edit" :record="record" :conflict="store.conflict" :saving="actions.saving.value" @save="save" @load-server="store.dismissConflict()" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import DriveDetail from "@/features/drives/DriveDetail.vue"
import DriveEditor from "@/features/drives/DriveEditor.vue"
import { creatureNames } from "@/features/session/model/creatureNames"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { useShownDrive } from "@/features/session/model/useShownDrive"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useDriveActions } from "@/features/drives/store/useDriveActions"

/** One drive's detail beside the chat (`payload.driveId`): readiness, progress, deliveries, and its actions. The dock keeps the record live. */
const props = defineProps({ payload: { type: Object, default: () => ({}) } })

const ctx = useSessionV2()
const t = useV2T()
const drives = useSessionDrives(ctx)
const { store } = drives
const actions = useDriveActions(store, { sessionId: ctx.sessionId })

const driveId = computed(() => props.payload.driveId || null)
useShownDrive(drives, driveId)
const record = computed(() => (driveId.value ? store.records[driveId.value] || null : null))

const names = computed(() => creatureNames(ctx.instance.value))

const editing = ref(false)

function edit() {
  store.dismissConflict()
  editing.value = true
}

async function save(change) {
  if (await actions.onSave(change)) editing.value = false
}
</script>
