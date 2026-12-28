<template>
  <el-dialog v-model="visible" :title="modalTitle" width="480px" :close-on-click-modal="!running" :close-on-press-escape="!running" :show-close="!running" @close="onClose">
    <div class="space-y-3 kt-text-body">
      <div>
        <div class="font-medium mb-1">{{ t("indexBuild.embedderLabel") }}</div>
        <el-radio-group v-model="form.embedder" :disabled="running" class="flex flex-col gap-1">
          <el-radio value="auto">{{ t("indexBuild.embedderAuto") }}</el-radio>
          <el-radio value="model2vec">{{ t("indexBuild.embedderModel2vec") }}</el-radio>
          <el-radio value="sentence-transformer">{{ t("indexBuild.embedderSentenceTransformer") }}</el-radio>
        </el-radio-group>
      </div>

      <div class="flex gap-2">
        <el-input v-model="form.model" :placeholder="t('indexBuild.modelPlaceholder')" size="small" :disabled="running" />
        <NumberInput v-model="form.dimensions" :placeholder="t('indexBuild.dimensionsPlaceholder')" size="small" :disabled="running" :min="1" :controls="false" />
      </div>

      <div v-if="rebuild" class="rounded border border-amber/40 bg-amber/10 dark:bg-amber/15 p-2 kt-text-caption">
        {{ t("indexBuild.rebuildWarning") }}
      </div>

      <div v-if="running || terminal" class="space-y-2 pt-2 border-t border-warm-200 dark:border-warm-700">
        <div class="flex items-center justify-between kt-text-caption text-secondary">
          <span class="font-mono">{{ progress.phase || "—" }}</span>
          <span class="font-mono">{{ progress.blocks_indexed || 0 }} / {{ progress.blocks_total || 0 }} {{ t("indexBuild.events") }}</span>
        </div>
        <el-progress :percentage="Math.min(100, Math.max(0, progress.percent || 0))" :status="progressStatus" />
        <p v-if="progress.agent" class="kt-text-caption text-warm-400 font-mono">{{ t("indexBuild.workingOn") }} {{ progress.agent }}</p>
      </div>

      <p v-if="error" class="kt-text-caption text-coral-shadow dark:text-coral-light whitespace-pre-line">{{ saidOfService(t, error) || error }}</p>
      <p v-if="terminal === 'ok'" class="kt-text-caption text-iolite">
        {{ t("indexBuild.successMsg", { blocks: indexedBlocks }) }}
      </p>
      <p v-if="terminal === 'cancelled'" class="kt-text-caption text-warm-500">{{ t("indexBuild.cancelled") }}</p>
    </div>

    <template #footer>
      <el-button v-if="!running && !terminal" @click="visible = false">{{ t("common.cancel") }}</el-button>
      <el-button v-if="!running && !terminal" type="primary" @click="start">{{ rebuild ? t("indexBuild.rebuild") : t("indexBuild.build") }}</el-button>
      <el-button v-if="running" type="danger" plain @click="cancel">{{ t("indexBuild.cancelRunning") }}</el-button>
      <el-button v-if="terminal" type="primary" @click="visible = false">{{ t("common.close") }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"

import NumberInput from "@/design/form/NumberInput.vue"
import { saidOfService } from "@/features/chat/message/refused/refusedTool.js"
import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  sessionName: { type: String, required: true },
  rebuild: { type: Boolean, default: false },
})
const emit = defineEmits(["update:modelValue", "completed"])

const { t } = useI18n()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit("update:modelValue", v),
})

const form = reactive({
  embedder: "auto",
  model: null,
  dimensions: null,
})

const progress = reactive({
  phase: "",
  percent: 0,
  blocks_indexed: 0,
  blocks_total: 0,
  agent: "",
})

const running = ref(false)
const terminal = ref(null) // null | "ok" | "failed" | "cancelled"
const error = ref("")
const indexedBlocks = ref(0)
let ws = null

const modalTitle = computed(() => (props.rebuild ? t("indexBuild.titleRebuild", { name: props.sessionName }) : t("indexBuild.titleBuild", { name: props.sessionName })))

const progressStatus = computed(() => {
  if (terminal.value === "ok") return "success"
  if (terminal.value === "failed") return "exception"
  if (terminal.value === "cancelled") return "warning"
  return null
})

function resetState() {
  progress.phase = ""
  progress.percent = 0
  progress.blocks_indexed = 0
  progress.blocks_total = 0
  progress.agent = ""
  running.value = false
  terminal.value = null
  error.value = ""
  indexedBlocks.value = 0
}

watch(visible, (v) => {
  if (v) resetState()
})

async function start() {
  resetState()
  running.value = true
  let build
  try {
    build = await sessionAPI.buildIndex(props.sessionName, {
      embedder: form.embedder,
      model: form.model || null,
      dimensions: form.dimensions || null,
      force: props.rebuild,
    })
  } catch (e) {
    running.value = false
    terminal.value = "failed"
    error.value = e?.response?.data?.detail || e.message || "build request failed"
    return
  }
  ws = sessionAPI.openIndexBuildStream(build.websocket, {
    embedder: form.embedder,
    model: form.model || null,
    dimensions: form.dimensions || null,
    force: props.rebuild,
    onFrame: (frame) => {
      if (frame.status) {
        terminal.value = frame.status
        running.value = false
        if (frame.status === "failed") {
          error.value = frame.error || "build failed"
        } else if (frame.status === "ok") {
          progress.percent = 100
          // Sum blocks across agents for the success message.
          const stats = frame.stats || {}
          indexedBlocks.value = Number(stats.vec_blocks || 0)
          emit("completed", frame)
        }
        return
      }
      progress.phase = frame.phase || progress.phase
      progress.percent = frame.percent ?? progress.percent
      progress.blocks_indexed = frame.blocks_indexed ?? progress.blocks_indexed
      progress.blocks_total = frame.blocks_total ?? progress.blocks_total
      progress.agent = frame.agent ?? progress.agent
    },
    onClose: () => {
      ws = null
      // If the socket closed without a terminal frame, assume failure.
      if (running.value) {
        running.value = false
        terminal.value = "failed"
        if (!error.value) error.value = t("indexBuild.disconnected")
      }
    },
    onError: () => {
      // Surfaced by onClose terminal path.
    },
  })
}

function cancel() {
  if (ws) {
    try {
      ws.close()
    } catch {
      // already closed
    }
    ws = null
  }
  terminal.value = "cancelled"
  running.value = false
}

function onClose() {
  if (ws) {
    try {
      ws.close()
    } catch {
      // already closed
    }
    ws = null
  }
}
</script>
