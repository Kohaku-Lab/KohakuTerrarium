<template>
  <div class="kt-v2 kt-tap" :class="strip ? 'machine-strip kt-v2-line kt-v2-panel shrink-0 border-b px-4 py-2' : 'h-full overflow-y-auto flex flex-col px-5 py-6'" :data-test="strip ? 'machine-strip' : 'machine-notice'">
    <div class="flex gap-3" :class="strip ? 'items-start' : 'm-auto w-full max-w-2xl flex-col items-center text-center'">
      <span v-if="!strip" class="w-12 h-12 rounded-full bg-warm-500/10 flex items-center justify-center"><span class="kt-text-h2 text-warm-500" :class="icon" /></span>
      <span v-else class="shrink-0 mt-0.5 text-warm-500" :class="icon" />

      <div class="min-w-0 flex-1 flex" :class="strip ? 'machine-strip__body flex-wrap items-start gap-x-4 gap-y-1.5' : 'flex-col items-center gap-3 w-full'">
        <div class="min-w-0" :class="strip ? 'flex-1 basis-60' : ''">
          <p class="m-0 text-warm-800 dark:text-warm-100" :class="strip ? 'kt-text-body leading-5 font-medium' : 'kt-text-emphasis font-semibold'" data-test="machine-sentence">{{ sentence }}</p>
          <p v-if="hint" class="m-0 text-warm-600 dark:text-warm-300" :class="strip ? 'kt-text-caption leading-[1.125rem]' : 'mt-1 kt-text-body'" data-test="machine-hint">{{ hint }}</p>
        </div>

        <p v-if="stopping" class="m-0 flex flex-wrap items-center gap-x-2 gap-y-1 kt-text-body text-warm-700 dark:text-warm-200" :class="strip ? 'basis-60' : 'justify-center'" data-test="machine-stops">
          {{ ending }}
          <button type="button" class="kt-tap-around border-none bg-transparent kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="machine-keep" @click="keep">{{ t("machine.keep") }}</button>
        </p>

        <div v-if="!machine.silent && !machine.returning && targets.length" class="min-w-0" :class="strip ? 'flex-1 basis-72 flex flex-wrap items-center gap-x-3 gap-y-1' : 'w-full flex flex-wrap items-center justify-center gap-x-4 gap-y-2'">
          <div class="min-w-0 max-w-full flex items-center gap-2">
            <select v-if="targets.length > 1" v-model="target" class="shrink-0 h-8 max-w-40 px-2 rounded-lg border kt-v2-edge kt-v2-panel kt-text-body text-warm-700 dark:text-warm-200 focus:outline-none focus:border-iolite" :disabled="busy" :aria-label="t('machine.takeover.choose')" data-test="machine-target">
              <option v-for="nodeId in targets" :key="nodeId" :value="nodeId">{{ nodeId }}</option>
            </select>
            <button type="button" class="min-w-0 h-8 px-3 rounded-lg kt-text-body whitespace-nowrap bg-iolite text-white enabled:hover:bg-iolite-shadow flex items-center gap-1.5" :disabled="busy" data-test="machine-resume" @click="resume">
              <span class="shrink-0" :class="busy ? 'i-carbon-renew animate-spin' : 'i-carbon-play'" /><span class="min-w-0 truncate" :title="target">{{ busy ? resumeLabel(t, sessionName) : t("machine.takeover.resumeOn", { machine: target }) }}</span>
            </button>
          </div>
          <p class="m-0 kt-text-caption leading-[1.125rem] text-warm-500" :class="strip ? 'min-w-0 flex-1 basis-64' : 'max-w-72 text-center sm:text-left'" data-test="machine-on-return">{{ onReturn(machine) }}</p>
        </div>

        <WaitingMessages v-if="!strip && sessionId" :session-id="sessionId" />

        <button v-if="!strip && sessionName" type="button" class="kt-tap-around mt-1 border-none bg-transparent kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="machine-read" @click="read">{{ t("machine.readSaved") }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, onActivated, onDeactivated, watch } from "vue"

import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { useTakeover } from "@/features/cluster/away/useTakeover"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import WaitingMessages from "@/features/cluster/away/WaitingMessages.vue"
import { useClusterStore } from "@/state/machines/cluster"
import { useTabsStore } from "@/state/tabs/tabs"
import { say } from "@/platform/device/say"
import { useI18n } from "@/platform/i18n/i18n"
import { sentences } from "@/platform/i18n/sentences"
import { sessionAPI } from "@/platform/api/api"
import { resumeLabel } from "@/platform/api/resumeProgress"

/**
 * An open session whose machine is away or does not answer: which machine it
 * is, and what one can do. A whole page while there is nothing of the session
 * to show, a `strip` over the session otherwise. The conversation as saved can be read.
 * A screen reader is told the whole of it when it appears, comes back to the screen or changes.
 */
const props = defineProps({
  machine: { type: Object, required: true }, // {nodeId, since, silent, returning}
  sessionId: { type: String, default: "" },
  sessionName: { type: String, default: "" },
  title: { type: String, default: "" },
  strip: { type: Boolean, default: false },
})

const { t } = useI18n()
const { awaySentence, onReturn } = useMachineTexts()
const { targets, target, busy, resume } = useTakeover(
  () => props.sessionName,
  () => props.machine,
)

const icon = computed(() => (props.machine.silent || props.machine.returning ? "i-carbon-pending" : "i-carbon-cloud-offline"))
const sentence = computed(() => (props.machine.silent ? t("machine.silent", { machine: props.machine.nodeId }) : awaySentence(props.machine)))
const hint = computed(() => {
  if (props.machine.silent) return t("machine.silentHint")
  if (props.machine.returning) return ""
  if (props.machine.disconnectedAt) return t("machine.partedHint")
  return t(targets.value.length ? "machine.wait" : "machine.waitOnly")
})

const cluster = useClusterStore()
const stopping = computed(() => cluster.stoppingOf(props.sessionId || props.sessionName))

const ending = computed(() => stopping.value && t(stopping.value === "end_session" ? "machine.sessionEnds" : "machine.sessionStops", { machine: props.machine.nodeId }))

let onScreen = true
const words = computed(() => sentences(sentence.value, hint.value, ending.value))
const tell = () => onScreen && say(words.value)
watch(words, tell, { immediate: true })
onDeactivated(() => (onScreen = false))
onActivated(() => {
  if (onScreen) return
  onScreen = true
  tell()
})

async function keep() {
  try {
    await sessionAPI.keepActive(props.sessionId || props.sessionName)
    await cluster.refreshAway()
  } catch (err) {
    ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
  }
}

function read() {
  useSessionDetailStore(props.sessionName).setTab("conv")
  useTabsStore().openTab({ kind: "session-viewer", id: `session:${props.sessionName}`, name: props.sessionName, config_name: props.title || props.sessionName })
}
</script>
