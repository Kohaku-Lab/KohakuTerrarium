<template>
  <div class="drive-detail h-full flex flex-col min-h-0">
    <!-- Header -->
    <div class="px-3 py-2 border-b border-warm-200 dark:border-warm-700 shrink-0">
      <div class="flex items-center gap-2">
        <span :class="[status.icon, TONE_TEXT[status.tone], 'kt-text-emphasis shrink-0']" />
        <span class="font-semibold kt-text-body text-warm-800 dark:text-warm-100 truncate flex-1">{{ record.title || record.drive_id }}</span>
        <el-tag size="small" effect="plain">{{ words.kind(record.kind) }}</el-tag>
        <button v-if="closable" type="button" class="text-warm-400 hover:text-coral" :title="t('close')" @click="$emit('close')">
          <span class="i-carbon-close" />
        </button>
      </div>
      <div class="flex flex-wrap items-center gap-x-2 mt-1 kt-text-caption text-warm-500">
        <span class="min-w-0 break-words" :class="TONE_TEXT[status.tone]" data-test="drive-standing">{{ words.standing(record) }}</span>
        <span class="font-mono text-warm-400">{{ record.drive_id }}</span>
        <span class="text-warm-400">· {{ t("rev", { n: record.revision }) }}</span>
      </div>
      <div v-if="change" class="mt-1 kt-text-caption text-warm-600 dark:text-warm-300" data-test="drive-change">{{ change }}</div>
    </div>

    <div class="flex-1 min-h-0 overflow-y-auto px-3 py-2 flex flex-col gap-3 kt-text-caption">
      <StoppedDrive v-if="stop" class="shrink-0" :session-id="sessionId" :drive="stop" :readonly="!decides" @decided="$emit('decided')" />

      <!-- Attention banner — blocked / failed / orphaned / dead-letter / unavailable -->
      <div v-if="attention" class="rounded border-l-3 border-l-coral bg-coral/10 px-2 py-1.5 flex items-start gap-1.5">
        <span class="i-carbon-warning-alt text-coral mt-0.5 shrink-0" />
        <div class="kt-text-caption text-warm-700 dark:text-warm-300">
          <div v-if="record.status === 'blocked' && !stop">{{ record.status_reason ? t("why.blockedBy", { reason: words.cause(record.status_reason) }) : t("why.blocked") }}</div>
          <div v-else-if="record.status === 'failed'">{{ record.status_reason ? t("why.failedBy", { reason: words.cause(record.status_reason) }) : t("why.failed") }}</div>
          <div v-if="record.assignment_state === 'orphaned'">{{ t("why.orphaned") }}</div>
          <div v-if="availability">{{ t("why.unavailable", { label: words.availability(record.availability) }) }}</div>
          <div v-if="flags?.deadLetter">{{ t("why.deadLetter") }}</div>
        </div>
      </div>

      <!-- Pending terminal proposal awaiting verification (off-record state) -->
      <div v-if="pendingProposal" class="rounded border-l-3 border-l-sapphire bg-sapphire/10 px-2 py-1.5 flex items-start gap-1.5">
        <span class="i-carbon-task-view text-sapphire dark:text-sapphire-light mt-0.5 shrink-0" />
        <div class="kt-text-caption text-warm-700 dark:text-warm-300">
          {{ t("proposed") }}<span v-if="has('verify_terminal')"> {{ t("proposedAct") }}</span>
        </div>
      </div>

      <div v-if="goesOn" class="kt-text-caption text-warm-600 dark:text-warm-300" data-test="drive-goes-on">{{ goesOn }}</div>

      <!-- Identity / readiness -->
      <section>
        <div class="drive-section-title">{{ t("section.identity") }}</div>
        <dl class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          <dt class="text-warm-400">{{ t("field.owner") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">
            {{ words.who(record.owner, names) }} <span class="text-warm-400">({{ words.word("scope", record.owner_scope) }})</span>
          </dd>
          <dt class="text-warm-400">{{ t("field.assignee") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">
            {{ names.get(record.assignee_creature_id) || record.assignee_creature_id || t("unassigned") }} <span v-if="record.assignment_state && record.assignment_state !== 'unassigned'" class="text-warm-400">· {{ words.word("assignment", record.assignment_state) }}</span>
          </dd>
          <dt class="text-warm-400">{{ t("field.scope") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">
            {{ words.word("scope", record.scope_type) }}<template v-if="scoped"> / {{ scoped }}</template>
          </dd>
          <dt class="text-warm-400">{{ t("field.priority") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">{{ record.priority }}</dd>
          <dt class="text-warm-400">{{ t("field.durability") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">{{ words.word("durability", record.durability) }}</dd>
          <dt class="text-warm-400">{{ t("field.availability") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">{{ availability ? words.availability(record.availability) : t("available") }}</dd>
          <template v-if="record.not_before">
            <dt class="text-warm-400">{{ t("field.notBefore") }}</dt>
            <dd class="text-warm-700 dark:text-warm-300">{{ ago(record.not_before) }}</dd>
          </template>
          <template v-if="record.expires_at">
            <dt class="text-warm-400">{{ t("field.expires") }}</dt>
            <dd class="text-warm-700 dark:text-warm-300">{{ ago(record.expires_at) }}</dd>
          </template>
          <dt class="text-warm-400">{{ t("field.created") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">{{ words.who(record.created_by, names) }} · {{ ago(record.created_at) }}</dd>
          <dt class="text-warm-400">{{ t("field.updated") }}</dt>
          <dd class="text-warm-700 dark:text-warm-300">{{ ago(record.updated_at) }}</dd>
          <template v-if="record.dependency_ids?.length">
            <dt class="text-warm-400">{{ t("field.dependsOn") }}</dt>
            <dd class="text-warm-700 dark:text-warm-300 font-mono">{{ record.dependency_ids.join(", ") }}</dd>
          </template>
        </dl>
      </section>

      <!-- Presentation (bounded, user-facing) -->
      <section v-if="hasContent(record.presentation)">
        <div class="drive-section-title">{{ t("section.presentation") }}</div>
        <DriveRaw :value="record.presentation" :of="t('section.presentation')"><DriveFacts :value="record.presentation" /></DriveRaw>
      </section>

      <!-- Spec -->
      <section>
        <div class="drive-section-title">
          {{ t("section.spec") }}
          <button type="button" class="ml-2 kt-text-micro text-warm-500 hover:text-iolite normal-case" @click="showSpec = !showSpec">
            {{ showSpec ? t("spec.hide") : t("spec.reveal") }}
          </button>
        </div>
        <div v-if="!showSpec" class="kt-text-caption text-warm-400 italic">{{ t("spec.collapsed") }}</div>
        <DriveRaw v-else-if="hasContent(record.spec)" :value="record.spec" :of="t('section.spec')"><DriveFacts :value="record.spec" /></DriveRaw>
        <div v-else class="kt-text-caption text-warm-400 italic">{{ t("spec.none") }}</div>
      </section>

      <!-- Terminal proposal / verification -->
      <section v-if="hasContent(record.terminal_evidence)">
        <div class="drive-section-title">{{ t("section.evidence") }}</div>
        <DriveRaw :value="record.terminal_evidence" :of="t('section.evidence')"><DriveFacts :value="record.terminal_evidence" /></DriveRaw>
      </section>

      <!-- Progress timeline -->
      <section v-if="progress.length">
        <div class="drive-section-title">{{ t("section.progress") }}</div>
        <ol class="flex flex-col gap-1.5">
          <li v-for="p in progress" :key="p.progress_id || p.created_at" class="flex gap-2">
            <span class="i-carbon-dot-mark text-iolite mt-0.5 shrink-0" />
            <div>
              <div class="text-warm-700 dark:text-warm-300">{{ p.summary }}</div>
              <div class="kt-text-micro text-warm-400">{{ words.who(p.actor, names) }} · {{ ago(p.created_at) }}</div>
            </div>
          </li>
        </ol>
      </section>

      <!-- Delivery history -->
      <section>
        <div class="drive-section-title">{{ t("section.deliveries") }}</div>
        <DriveDeliveryList :deliveries="deliveries" :can-replay="has('replay')" :replaying="replaying" @replay="$emit('replay', $event)" />
      </section>

      <!-- Audit summary -->
      <section v-if="audit.length">
        <div class="drive-section-title">{{ t("section.audit") }}</div>
        <DriveRaw :value="audit" :of="t('section.audit')"
          ><ul class="flex flex-col gap-1 kt-text-caption">
            <li v-for="a in audit" :key="a.audit_id || a.created_at" class="flex items-center gap-2">
              <span class="text-warm-600 dark:text-warm-300" data-test="drive-operation">{{ words.word("op", a.operation) }}</span>
              <span v-if="a.before_status || a.after_status" class="text-warm-400">{{ words.status(a.before_status) }} → {{ words.status(a.after_status) }}</span>
              <span class="flex-1" />
              <span class="text-warm-400">{{ words.who(a.actor, names) }} · {{ ago(a.created_at) }}</span>
            </li>
          </ul></DriveRaw
        >
      </section>
    </div>

    <!-- Capability-filtered actions -->
    <div v-if="!readonly" class="shrink-0 border-t border-warm-200 dark:border-warm-700 px-3 py-2 flex flex-col gap-2">
      <!-- Progress input -->
      <div v-if="has('report_progress')" class="flex items-center gap-2">
        <el-input v-model="progressText" size="small" :placeholder="t('do.report')" @keydown.enter="submitProgress" />
        <el-button size="small" :disabled="!progressText.trim()" @click="submitProgress">{{ t("do.add") }}</el-button>
      </div>
      <div class="flex flex-wrap gap-1.5">
        <el-button v-if="has('update')" size="small" @click="$emit('edit')">{{ t("do.edit") }}</el-button>
        <template v-if="has('transition')">
          <!-- A WAITING Drive re-arms through the dedicated wake op, not a
               transition to ``waiting`` (which just parks it) — R1-38. -->
          <el-button v-if="record.status === 'waiting'" size="small" type="primary" plain @click="$emit('wake')">{{ t("do.wake") }}</el-button>
          <el-button v-if="canGo('active') && record.status !== 'waiting' && !decides" size="small" data-test="drive-resume" @click="$emit('transition', 'active')">{{ t(record.status === "cancelled" ? "do.restart" : "do.resume") }}</el-button>
          <el-button v-if="canGo('paused')" size="small" @click="$emit('transition', 'paused')">{{ t("do.pause") }}</el-button>
          <el-button v-if="canGo('blocked')" size="small" @click="$emit('transition', 'blocked')">{{ t("do.block") }}</el-button>
        </template>
        <!-- Completion requires an active Drive; the server refuses other states. -->
        <el-button v-if="has('propose_terminal') && !pendingProposal && record.status === 'active' && !decides" size="small" type="primary" plain @click="$emit('propose-terminal')">{{ t("do.propose") }}</el-button>
        <!-- Approve/reject only when there is a proposal to verify (its id
             arrives via the propose response or drive_proposal_pending event). -->
        <template v-if="has('verify_terminal') && pendingProposal">
          <el-button size="small" type="success" plain @click="$emit('verify-terminal', true)">{{ t("do.approve") }}</el-button>
          <el-button size="small" type="danger" plain @click="$emit('verify-terminal', false)">{{ t("do.reject") }}</el-button>
        </template>
        <el-button v-if="has('assign') || has('reassign')" size="small" @click="$emit('assign')">{{ t("do.assign") }}</el-button>
        <el-button v-if="has('unassign')" size="small" @click="$emit('unassign')">{{ t("do.unassign") }}</el-button>
        <el-button v-if="has('transfer_owner')" size="small" @click="$emit('transfer-owner')">{{ t("do.transfer") }}</el-button>
        <el-button v-if="has('transition') && canGo('cancelled')" size="small" type="danger" plain @click="$emit('transition', 'cancelled')">{{ t("do.cancel") }}</el-button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import DriveDeliveryList from "@/features/drives/DriveDeliveryList.vue"
import DriveFacts from "@/features/drives/DriveFacts.vue"
import DriveRaw from "@/features/drives/DriveRaw.vue"
import StoppedDrive from "@/features/drives/StoppedDrive.vue"
import { useStopOf } from "@/features/drives/store/useStopOf"
import { useDriveText } from "@/features/drives/store/useDriveText"
import { useNow } from "@/platform/time/useNow"
import { availabilityDisplay, canMove, isAttention, standingOf, statusDisplay, TONE_TEXT } from "@/features/drives/store/driveStatus"

const props = defineProps({
  record: { type: Object, required: true },
  detail: { type: Object, default: null },
  deliveries: { type: Array, default: () => [] },
  flags: { type: Object, default: () => ({}) },
  allowedActions: { type: Array, default: () => [] },
  replaying: { type: String, default: null },
  /** proposal_id when a terminal completion awaits verification, else null. */
  pendingProposal: { type: String, default: null },
  readonly: { type: Boolean, default: false },
  /** The running session it belongs to; without one nothing is decided here. */
  sessionId: { type: String, default: "" },
  closable: { type: Boolean, default: false },
  // Creature names by id, where the page knows them.
  names: { type: Map, default: () => new Map() },
})

const emit = defineEmits(["transition", "wake", "assign", "unassign", "transfer-owner", "report-progress", "propose-terminal", "verify-terminal", "edit", "replay", "decided", "close"])

const words = useDriveText()
const { t } = words
const now = useNow(10000)
const ago = (time) => words.ago(time, now.value)
const goesOn = computed(() => words.goesOn(props.record, now.value))
/** The spec of a goal is its objective and terms; that of another kind may hold anything. */
const opensSpec = () => props.record?.kind === "goal"
const showSpec = ref(opensSpec())
const progressText = ref("")

watch(
  () => props.record?.drive_id,
  () => {
    showSpec.value = opensSpec()
    progressText.value = ""
  },
)

const status = computed(() => statusDisplay(standingOf(props.record)))
const availability = computed(() => availabilityDisplay(props.record.availability))
const { stop, decides } = useStopOf(
  () => props.record,
  () => !props.readonly && !!props.sessionId,
)
const attention = computed(() => isAttention(stop.value ? { ...props.record, status: "" } : props.record, props.flags))
const progress = computed(() => props.detail?.progress || [])
/** What the scope is called; the graph of a session needs no name. */
const scoped = computed(() => props.names.get(props.record.scope_id) || (props.record.scope_type === "graph" ? "" : props.record.scope_id))
const change = computed(() => words.change(props.record, props.names, now.value))
const audit = computed(() => props.detail?.audit || [])

function has(action) {
  return props.allowedActions.includes(action)
}

const canGo = (target) => canMove(props.record.status, target)

function hasContent(obj) {
  return obj && typeof obj === "object" && Object.keys(obj).length > 0
}

function submitProgress() {
  const text = progressText.value.trim()
  if (!text) return
  emit("report-progress", text)
  progressText.value = ""
}
</script>

<style scoped>
.drive-section-title {
  font-size: var(--kt-fs-micro);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--kg-faint);
  margin-bottom: 0.25rem;
}
</style>
