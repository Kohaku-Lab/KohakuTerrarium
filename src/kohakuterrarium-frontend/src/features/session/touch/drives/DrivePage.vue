<template>
  <TouchPage :title="t('touch.session.drives')" test-id="drive-page" @back="$emit('back')">
    <p v-if="!record" class="px-4 py-6 text-sm text-warm-600 dark:text-warm-400">{{ t(store.loading ? "touch.drive.loading" : "touch.drive.missing") }}</p>
    <div v-else class="pb-[max(1.5rem,env(safe-area-inset-bottom))]">
      <h2 class="px-4 pt-4 text-[17px] leading-6 font-semibold text-warm-800 dark:text-warm-100 break-words" data-test="drive-title">{{ record.title || record.drive_id }}</h2>
      <p class="px-4 pt-1 flex items-center gap-1.5 text-sm" :class="TONE_TEXT[look.tone]">
        <span :class="look.icon" class="shrink-0" /><span class="min-w-0 break-words" data-test="drive-standing">{{ words.standing(record) }}</span>
      </p>
      <p v-if="change" class="px-4 pt-1 text-sm text-warm-600 dark:text-warm-400" data-test="drive-change">{{ change }}</p>
      <StoppedDrive v-if="stop" class="mx-4 mt-3" :session-id="ctx.sessionId.value" :drive="stop" :readonly="!decides" @decided="store.reconcile()" />
      <p v-else-if="record.status_reason && record.status_change?.what !== 'interrupted'" class="px-4 pt-1 text-sm text-warm-600 dark:text-warm-400 break-words">{{ words.cause(record.status_reason) }}</p>
      <p v-if="goesOn" class="px-4 pt-1 text-sm text-warm-600 dark:text-warm-400" data-test="drive-goes-on">{{ goesOn }}</p>
      <p v-for="key in troubles" :key="key" class="mx-4 mt-3 px-3 py-2 rounded-xl bg-amber/12 flex items-center gap-2 text-sm text-warm-800 dark:text-warm-100"><span class="i-carbon-warning-alt text-amber shrink-0" />{{ t(key) }}</p>
      <p v-if="proposal" class="mx-4 mt-3 px-3 py-2 rounded-xl bg-iolite/10 text-sm text-warm-800 dark:text-warm-100" data-test="drive-proposal">{{ t("touch.drive.proposed") }}</p>

      <dl class="px-4 pt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        <template v-for="[key, value] in facts" :key="key">
          <dt class="text-warm-600 dark:text-warm-400">{{ words.t(`field.${key}`) }}</dt>
          <dd class="min-w-0 break-words text-warm-800 dark:text-warm-100">{{ value }}</dd>
        </template>
      </dl>

      <template v-if="progress.length">
        <h3 :class="HEAD">{{ words.t("section.progress") }}</h3>
        <p v-for="step in progress" :key="step.progress_id || step.created_at" class="px-4 py-1.5 text-sm leading-5 text-warm-800 dark:text-warm-100 break-words">
          {{ step.summary }} <span class="text-[13px] text-warm-600 dark:text-warm-400">{{ words.who(step.actor, names) }}</span>
        </p>
      </template>
      <form v-if="may('report_progress')" class="flex items-center gap-2 px-4 pt-3" @submit.prevent="report">
        <input v-model="note" type="text" class="kt-v2-canvas kt-v2-edge flex-1 min-w-0 h-11 px-3 border rounded-xl text-base text-warm-800 dark:text-warm-100" :placeholder="t('touch.drive.report')" :aria-label="t('touch.drive.report')" data-test="drive-note" />
        <button type="submit" class="h-11 px-4 shrink-0 rounded-xl bg-iolite text-white text-[15px] font-medium whitespace-nowrap disabled:opacity-40" :disabled="!note.trim()" data-test="drive-report">{{ t("touch.drive.send") }}</button>
      </form>

      <h3 v-if="steps.length" :class="HEAD">{{ t("touch.drive.steps") }}</h3>
      <template v-for="step in steps" :key="step.id">
        <button type="button" :class="[ROW, step.danger ? '!text-coral-shadow dark:!text-coral-light' : '']" :aria-expanded="step.id === 'assign' ? choosing : undefined" :data-test="`drive-step-${step.id}`" @click="RUN[step.id]()">
          <span :class="step.icon" class="w-5 text-[17px] shrink-0" /><span class="flex-1 min-w-0">{{ t(`touch.drive.do.${step.id}`) }}</span>
          <span v-if="step.id === 'assign'" class="i-carbon-chevron-down shrink-0 text-warm-500 transition-transform" :class="{ 'rotate-180': choosing }" />
        </button>
        <template v-if="step.id === 'assign' && choosing">
          <button v-for="creature in creatures" :key="creature.creature_id" type="button" :class="[ROW, 'pl-12']" :data-test="`drive-assign-${creature.name}`" @click="assign(creature)">
            <span class="flex-1 min-w-0 truncate">{{ creature.name }}</span
            ><span v-if="creature.creature_id === record.assignee_creature_id" class="i-carbon-checkmark shrink-0 text-iolite dark:text-iolite-light" />
          </button>
        </template>
      </template>

      <button type="button" :class="[ROW, 'mt-4 !text-warm-600 dark:!text-warm-400']" :aria-expanded="detailed" data-test="drive-details" @click="detailed = !detailed"><span class="i-carbon-chevron-right w-5 shrink-0 transition-transform" :class="{ 'rotate-90': detailed }" />{{ t("touch.ask.details") }}</button>
      <DriveDetail v-if="detailed" readonly :names="names" class="kt-drive-raw !h-auto" :record="record" :detail="detail" :deliveries="store.deliveries[driveId] || []" :flags="store.deliveryFlags[driveId]" :allowed-actions="record.allowed_actions || []" :replaying="actions.replaying.value" @replay="actions.onReplay" />
    </div>
  </TouchPage>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import DriveDetail from "@/features/drives/DriveDetail.vue"
import { creatureNames } from "@/features/session/model/creatureNames"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { assigneeName, driveSteps, driveTroubles, statusLook } from "@/features/session/touch/drives/driveModel"
import TouchPage from "@/features/phone/TouchPage.vue"
import { useDriveActions } from "@/features/drives/store/useDriveActions"
import StoppedDrive from "@/features/drives/StoppedDrive.vue"
import { useStopOf } from "@/features/drives/store/useStopOf"
import { useDriveText } from "@/features/drives/store/useDriveText"
import { useNow } from "@/platform/time/useNow"
import { TONE_TEXT } from "@/features/drives/store/driveStatus"
import { useI18n } from "@/platform/i18n/i18n"

/** One drive (`payload.driveId`): how it stands, who has it, its progress, and what the user may do with it; the raw record is under Details. */
const props = defineProps({ payload: { type: Object, required: true } })
defineEmits(["back"])

const HEAD = "min-h-11 pt-3 flex items-center px-4 text-[13px] font-semibold text-warm-600 dark:text-warm-400"
const ROW = "kt-v2-line w-full min-h-[52px] flex items-center gap-3 px-4 py-2 border-x-0 border-b-0 border-t text-left text-[15.5px] text-warm-800 dark:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800"

const ctx = useSessionV2()
const { t } = useI18n()
const words = useDriveText()
const { store, ensureLoaded } = useSessionDrives(ctx)
const actions = useDriveActions(store, { sessionId: ctx.sessionId })
const note = ref("")
const choosing = ref(false)
const detailed = ref(false)
const now = useNow(30000)

const driveId = computed(() => props.payload.driveId)
const record = computed(() => store.records[driveId.value] || null)
const detail = computed(() => (store.selectedId === driveId.value ? store.detail : null))
const proposal = computed(() => store.pendingProposals[driveId.value] || null)
const creatures = computed(() => ctx.instance.value?.creatures || [])
const names = computed(() => creatureNames(ctx.instance.value))
const change = computed(() => words.change(record.value, names.value, now.value))
const goesOn = computed(() => words.goesOn(record.value, now.value))
const look = computed(() => statusLook(record.value))
const { stop, decides } = useStopOf(
  () => record.value,
  () => true,
)
const troubles = computed(() => driveTroubles(record.value, store.deliveryFlags[driveId.value]))
const progress = computed(() => detail.value?.progress || [])
const steps = computed(() => driveSteps(record.value, proposal.value, decides.value))
const facts = computed(() => [["assignee", assigneeName(record.value, names.value) || t("touch.drive.nobody")], ["owner", words.who(record.value.owner, names.value)], ["kind", words.kind(record.value.kind)], ...(record.value.priority ? [["priority", record.value.priority]] : [])])

const RUN = {
  approve: () => actions.onVerifyTerminal(true),
  reject: () => actions.onVerifyTerminal(false),
  wake: () => actions.onWake(),
  resume: () => actions.onTransition("active"),
  restart: () => actions.onTransition("active"),
  pause: () => actions.onTransition("paused"),
  finish: () => actions.onProposeTerminal(),
  assign: () => (choosing.value = !choosing.value),
  unassign: () => actions.onUnassign(),
  owner: () => actions.onTransferOwner(),
  block: () => actions.onTransition("blocked"),
  cancel: () => actions.onTransition("cancelled"),
}

const may = (action) => (record.value.allowed_actions || []).includes(action)

async function assign(creature) {
  choosing.value = false
  await actions.assignTo(creature.creature_id)
}

async function report() {
  const text = note.value.trim()
  if (text && (await actions.onProgress(text))) note.value = ""
}

// The actions work on the store's selection; loading clears it, so select after that.
watch(
  driveId,
  async (id) => {
    await ensureLoaded()
    if (id && store.selectedId !== id) store.select(id)
  },
  { immediate: true },
)

// Its history and deliveries follow every change of the drive.
watch(
  () => record.value?.revision,
  (now, before) => {
    if (before !== undefined && now !== undefined && store.selectedId === driveId.value) store.loadDetail(driveId.value)
  },
)
</script>

<style scoped>
.kt-drive-raw :deep(*) {
  font-size: 13px;
  line-height: 19px;
}
</style>
