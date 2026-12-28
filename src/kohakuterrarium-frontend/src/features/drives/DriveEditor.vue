<template>
  <el-dialog :model-value="modelValue" :title="dialogTitle" width="min(560px, 92%)" @update:model-value="$emit('update:modelValue', $event)" @closed="onClosed">
    <!-- Stale-edit conflict banner (revision-aware compare) -->
    <div v-if="conflict" class="mb-3 border-l-2 border-l-amber bg-amber/6 px-3 py-2 kt-text-caption">
      <div class="flex items-center gap-2 text-amber-shadow dark:text-amber-light font-medium"><span class="i-carbon-warning" /> {{ t("edit.changed") }}</div>
      <p class="text-warm-500 mt-1">{{ t("edit.changedHint", { server: conflict.server?.revision ?? "?", base: baseRevision ?? "?" }) }}</p>
      <el-button size="small" class="mt-1" @click="loadServer">{{ t("edit.loadServer") }}</el-button>
    </div>

    <div class="flex flex-col gap-3">
      <div v-if="mode === 'create'" class="flex flex-col gap-1">
        <label class="kt-text-body text-warm-500">{{ t("field.kind") }}</label>
        <el-select :aria-label="t('field.kind')" v-model="form.kind" size="small" :placeholder="t('edit.pickKind')" class="w-full">
          <el-option v-for="k in kinds" :key="k" :value="k" :label="words.kind(k)" />
        </el-select>
        <p v-if="!kinds.length" class="kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("edit.noKinds") }}</p>
      </div>

      <!-- Goal kind: a form over the goal spec instead of raw JSON. -->
      <template v-if="isGoal">
        <div class="flex flex-col gap-1">
          <label class="kt-text-body text-warm-500">{{ t("edit.objective") }}</label>
          <el-input :aria-label="t('edit.objective')" v-model="goal.objective" type="textarea" :rows="2" size="small" :placeholder="t('edit.objectiveHint')" data-testid="goal-objective" />
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div class="flex flex-col gap-1">
            <label class="kt-text-body text-warm-500">{{ t("edit.autonomy") }}</label>
            <el-select :aria-label="t('edit.autonomy')" v-model="goal.autonomy" size="small" class="w-full" data-testid="goal-autonomy">
              <el-option value="continue_when_ready" :label="t('edit.autonomy.continue_when_ready')" />
              <el-option value="manual" :label="t('edit.autonomy.manual')" />
            </el-select>
          </div>
          <div class="flex flex-col gap-1">
            <label class="kt-text-body text-warm-500">{{ t("edit.completion") }}</label>
            <el-select :aria-label="t('edit.completion')" v-model="goal.completion_policy" size="small" class="w-full" data-testid="goal-policy">
              <el-option value="self_propose" :label="t('edit.policy.self_propose')" />
              <el-option value="user_confirm" :label="t('edit.policy.user_confirm')" />
              <el-option value="verifier" :label="t('edit.policy.verifier')" />
            </el-select>
          </div>
        </div>
        <div class="flex flex-col gap-1">
          <label class="kt-text-body text-warm-500">{{ t("edit.criteria") }}</label>
          <el-input :aria-label="t('edit.criteria')" v-model="goal.criteriaText" type="textarea" :rows="2" size="small" data-testid="goal-criteria" />
        </div>
        <div class="flex flex-col gap-1">
          <label class="kt-text-body text-warm-500">{{ t("edit.constraints") }}</label>
          <el-input :aria-label="t('edit.constraints')" v-model="goal.constraintsText" type="textarea" :rows="2" size="small" data-testid="goal-constraints" />
        </div>
        <div class="grid grid-cols-3 gap-3">
          <div class="flex flex-col gap-1">
            <label class="kt-text-body text-warm-500">{{ t("edit.maxTurns") }}</label>
            <NumberInput :aria-label="t('edit.maxTurns')" v-model="goal.max_turns" size="small" :min="1" controls-position="right" class="!w-full" data-testid="goal-max-turns" />
          </div>
          <div class="flex flex-col gap-1">
            <label class="kt-text-body text-warm-500">{{ t("edit.maxToolCalls") }}</label>
            <NumberInput :aria-label="t('edit.maxToolCalls')" v-model="goal.max_tool_calls" size="small" :min="1" controls-position="right" class="!w-full" />
          </div>
          <div class="flex flex-col gap-1">
            <label class="kt-text-body text-warm-500">{{ t("edit.maxWalltime") }}</label>
            <NumberInput :aria-label="t('edit.maxWalltime')" v-model="goal.max_walltime_s" size="small" :min="1" controls-position="right" class="!w-full" />
          </div>
        </div>
        <p class="kt-text-caption text-warm-500">{{ t("edit.budgetHint") }}</p>
      </template>

      <div class="flex flex-col gap-1">
        <label class="kt-text-body text-warm-500">{{ t("field.title") }}</label>
        <el-input :aria-label="t('field.title')" v-model="form.title" size="small" :placeholder="isGoal ? t('edit.titleFromObjective') : t('edit.titleHint')" />
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div class="flex flex-col gap-1">
          <label class="kt-text-body text-warm-500">{{ t("field.priority") }}</label>
          <NumberInput :aria-label="t('field.priority')" v-model="form.priority" size="small" controls-position="right" class="!w-full" />
        </div>
        <div v-if="mode === 'create'" class="flex flex-col gap-1">
          <label class="kt-text-body text-warm-500">{{ t("field.scope") }}</label>
          <el-select :aria-label="t('field.scope')" v-model="form.scope_type" size="small" class="w-full">
            <el-option value="graph" :label="t('scope.graph')" />
            <el-option value="creature" :label="t('scope.creature')" />
          </el-select>
        </div>
      </div>

      <!-- Creature picker — required for a creature-scoped Drive so scope_id is
           a real member, not the graph id (R1-38). A graph-scoped goal still
           needs an assignee to pursue it. -->
      <div v-if="mode === 'create' && (form.scope_type === 'creature' || isGoal)" class="flex flex-col gap-1">
        <label class="kt-text-body text-warm-500">{{ form.scope_type === "creature" ? t("edit.creature") : t("edit.assignTo") }}</label>
        <el-select :aria-label="form.scope_type === 'creature' ? t('edit.creature') : t('edit.assignTo')" v-model="form.scope_id" size="small" :placeholder="t('edit.pickCreature')" class="w-full" data-testid="creature-picker">
          <el-option v-for="c in creatures" :key="c.creature_id" :value="c.creature_id" :label="c.name || c.creature_id" />
        </el-select>
        <p v-if="!creatures.length" class="kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("edit.noCreatures") }}</p>
      </div>

      <DriveJsonField v-model="form.presentationText" :label="t('edit.presentation')" collapsed-by-default @error="presentationErr = $event" />
      <DriveJsonField v-if="!isGoal" v-model="form.specText" :label="t('edit.spec')" @error="specErr = $event" />
      <DriveJsonField v-model="form.metadataText" :label="t('edit.metadata')" collapsed-by-default @error="metadataErr = $event" />
    </div>

    <template #footer>
      <div class="flex items-center gap-2">
        <span v-if="anyError" class="kt-text-caption text-coral flex-1 text-left">{{ anyError }}</span>
        <el-button size="small" @click="$emit('update:modelValue', false)">{{ t("edit.cancel") }}</el-button>
        <el-button size="small" type="primary" :loading="saving" :disabled="!canSubmit" @click="submit">
          {{ mode === "create" ? t("edit.create") : t("edit.save") }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"

import NumberInput from "@/design/form/NumberInput.vue"
import DriveJsonField from "@/features/drives/DriveJsonField.vue"
import { useDriveText } from "@/features/drives/store/useDriveText"

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  mode: { type: String, default: "create" },
  record: { type: Object, default: null },
  kinds: { type: Array, default: () => [] },
  /** Session members, for the creature-scope picker: [{creature_id, name}]. */
  creatures: { type: Array, default: () => [] },
  /** Creature preselected as scope / assignee on a fresh create form. */
  defaultCreatureId: { type: String, default: "" },
  conflict: { type: Object, default: null },
  saving: { type: Boolean, default: false },
})

const emit = defineEmits(["update:modelValue", "create", "save", "load-server"])

const words = useDriveText()
const { t } = words

const form = reactive({
  kind: "",
  title: "",
  priority: 0,
  scope_type: "graph",
  scope_id: "",
  presentationText: "{}",
  specText: "{}",
  metadataText: "{}",
})

// Goal-kind fields; folded into ``spec`` on submit.
const goal = reactive({
  objective: "",
  criteriaText: "",
  constraintsText: "",
  autonomy: "continue_when_ready",
  completion_policy: "self_propose",
  max_turns: null,
  max_tool_calls: null,
  max_walltime_s: null,
})

const specErr = ref("")
const presentationErr = ref("")
const metadataErr = ref("")
const baseRevision = ref(null)

const isGoal = computed(() => (props.mode === "create" ? form.kind : props.record?.kind) === "goal")
const dialogTitle = computed(() => {
  return props.mode === "create" ? t("edit.createDrive") : t("edit.editDrive")
})

const anyError = computed(() => specErr.value || presentationErr.value || metadataErr.value || "")
const canSubmit = computed(() => {
  if (anyError.value) return false
  if (isGoal.value) {
    if (!goal.objective.trim()) return false
  } else if (!form.title.trim()) {
    return false
  }
  if (props.mode === "create" && !form.kind) return false
  // A creature-scoped Drive must name a real creature (R1-38); a goal always
  // needs someone to pursue it.
  if (props.mode === "create" && (form.scope_type === "creature" || isGoal.value) && !form.scope_id) return false
  return true
})

watch(
  () => [props.modelValue, props.record?.drive_id],
  () => {
    if (props.modelValue) resetForm(props.record)
  },
  { immediate: true },
)

function resetForm(record) {
  if (record) {
    form.kind = record.kind || ""
    form.title = record.title || ""
    form.priority = record.priority || 0
    form.scope_type = record.scope_type || "graph"
    form.scope_id = record.scope_id || ""
    form.presentationText = pretty(record.presentation)
    form.specText = pretty(record.spec)
    form.metadataText = pretty(record.metadata)
    baseRevision.value = record.revision
    loadGoal(record.kind === "goal" ? record.spec : null)
  } else {
    form.kind = props.kinds[0] || ""
    form.title = ""
    form.priority = 0
    form.scope_type = "graph"
    form.scope_id = props.defaultCreatureId || ""
    form.presentationText = "{}"
    form.specText = "{}"
    form.metadataText = "{}"
    baseRevision.value = null
    loadGoal(null)
  }
  specErr.value = presentationErr.value = metadataErr.value = ""
}

function loadGoal(spec) {
  const s = spec && typeof spec === "object" ? spec : {}
  const budgets = s.budgets && typeof s.budgets === "object" ? s.budgets : {}
  goal.objective = s.objective || ""
  goal.criteriaText = (s.success_criteria || []).join("\n")
  goal.constraintsText = (s.constraints || []).join("\n")
  goal.autonomy = s.autonomy || (spec ? "manual" : "continue_when_ready")
  goal.completion_policy = s.completion_policy || "self_propose"
  goal.max_turns = budgets.max_turns ?? null
  goal.max_tool_calls = budgets.max_tool_calls ?? null
  goal.max_walltime_s = budgets.max_walltime_s ?? null
}

function goalSpec() {
  const lines = (text) =>
    text
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean)
  const budget = (v) => (Number.isInteger(v) && v > 0 ? v : null)
  return {
    objective: goal.objective.trim(),
    success_criteria: lines(goal.criteriaText),
    constraints: lines(goal.constraintsText),
    autonomy: goal.autonomy,
    completion_policy: goal.completion_policy,
    budgets: {
      max_turns: budget(goal.max_turns),
      max_tool_calls: budget(goal.max_tool_calls),
      max_walltime_s: budget(goal.max_walltime_s),
    },
  }
}

function loadServer() {
  if (props.conflict?.server) {
    resetForm(props.conflict.server)
    emit("load-server")
  }
}

function onClosed() {
  emit("update:modelValue", false)
}

function submit() {
  if (!canSubmit.value) return
  const presentation = parse(form.presentationText)
  const spec = isGoal.value ? goalSpec() : parse(form.specText)
  const metadata = parse(form.metadataText)
  const title = form.title.trim() || (isGoal.value ? goal.objective.trim().slice(0, 120) : "")
  if (props.mode === "create") {
    const payload = {
      kind: form.kind,
      title,
      priority: form.priority,
      scope_type: form.scope_type,
      presentation,
      spec,
      metadata,
    }
    // Only a creature scope carries an explicit scope_id (the chosen member);
    // a graph-scoped Drive lets the panel default it to the graph (R1-38).
    if (form.scope_type === "creature") payload.scope_id = form.scope_id
    // A graph-scoped goal still names the creature that pursues it.
    if (isGoal.value && form.scope_id) payload.assignee_creature_id = form.scope_id
    emit("create", payload)
  } else {
    emit("save", {
      patch: { title, priority: form.priority, presentation, spec, metadata },
      expectedRevision: baseRevision.value,
    })
  }
}

function pretty(obj) {
  try {
    return JSON.stringify(obj || {}, null, 2)
  } catch {
    return "{}"
  }
}
function parse(text) {
  try {
    return text.trim() === "" ? {} : JSON.parse(text)
  } catch {
    return {}
  }
}
</script>
