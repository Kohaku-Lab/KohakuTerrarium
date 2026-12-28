<template>
  <p v-if="unsaved" class="m-0 mb-1.5 flex items-start gap-2 px-2.5 py-1.5 kt-v2-b rounded-lg bg-amber/10 border border-amber/30 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="not-saved">
    <span class="mt-0.5 shrink-0 i-carbon-warning-alt text-amber" /><span class="min-w-0 break-words">{{ fileNoteText(t, unsaved, machine) }}</span>
  </p>
  <p v-if="silent" class="m-0 mb-1.5 flex items-center gap-2 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="machine-silent"><span class="shrink-0 i-carbon-pending" />{{ t("machine.silent", { machine }) }}</p>
  <p v-else-if="holdUp" class="m-0 mb-1.5 flex items-center gap-2 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="node-hold-up"><span class="shrink-0" :class="holdUp === 'busy' ? 'i-carbon-time' : 'i-carbon-renew animate-spin'" />{{ t(`node.${holdUp}`) }}</p>
  <ReturnFailed v-else-if="creature?.notBack" class="kt-tap mb-1.5 px-2.5 py-1.5 kt-v2-b rounded-lg bg-amber/10 border border-amber/30" :failed="creature.notBack" role="status">
    <p class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("machine.notBackOn", { name: creature.name, machine: machineName(creature.home_node, t) }) }}</p>
  </ReturnFailed>
  <p v-else-if="keptLine" class="m-0 mb-1.5 flex items-center gap-2 kt-text-caption text-warm-500" role="status" data-test="kept-as-of"><span class="shrink-0 i-carbon-cloud-offline" />{{ keptLine }}</p>
  <div v-else-if="cutOff" class="kt-tap mb-1.5 flex items-center gap-2 px-2.5 py-1.5 kt-v2-b rounded-lg bg-amber/10 border border-amber/30 kt-text-caption" role="status" data-test="turn-cut-off">
    <span class="shrink-0" :class="ASKS_SIGN" />
    <button type="button" class="min-w-0 border-0 bg-transparent p-0 text-left text-amber-shadow dark:text-amber-light underline decoration-dotted underline-offset-3 hover:decoration-solid" :title="t('node.toCutOff')" :aria-label="`${t('node.goOnAsk')} ${t('node.toCutOff')}`" data-test="turn-show-break" @click="emit('showBreak')">{{ t("node.goOnAsk") }}</button>
    <button type="button" class="ml-auto shrink-0 px-2.5 py-0.5 rounded-md bg-iolite text-white font-medium hover:bg-iolite-shadow disabled:opacity-60" :disabled="asking" data-test="turn-go-on" @click="goOn">{{ t("node.goOn") }}</button>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { ASKS_SIGN } from "@/design/signs"
import { creatureOfTab } from "@/features/session/model/phone/phoneModel"
import { fileNoteText } from "@/features/chat/message/refused/fileNoteText"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { machineName } from "@/state/machines/machineName"
import { momentLabel } from "@/state/machines/useMachineTexts"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Over the composer: that the session is not saved for now, why a creature that is at work or was written to does not answer, up to when its messages
 * reach while its machine is away, why it did not come back, or that its last turn was
 * cut off, with a button that has it go on. Writing to it does too. The question itself
 * leads to where the turn broke off (`showBreak`).
 */
const props = defineProps({
  instance: { type: Object, default: null },
  tabKey: { type: String, default: null },
  rootName: { type: String, default: "" },
  processing: { type: Boolean, default: false },
  /** Whether messages are shown and nothing else says that the machine is away. */
  kept: { type: Boolean, default: false },
  /** The note that says why the session is not saved, while that holds. */
  unsaved: { type: Object, default: null },
  /** The other machine that the creature is on, "" for this server's own. */
  machine: { type: String, default: "" },
  /** Whether `machine` does not answer and nothing else says so. */
  silent: { type: Boolean, default: false },
})
const emit = defineEmits(["showBreak"])

const { t, locale } = useI18n()
const node = useNodeProcessStore()
const asking = ref(false)
/** The end of the turn that was told to go on; the session details follow later. */
const told = ref(false)

const creature = computed(() => {
  const name = creatureOfTab(props.instance, props.tabKey, props.rootName)
  return (props.instance?.creatures || []).find((one) => one.name === name && name) || null
})
/** One long step of any creature holds up all; it is told where somebody waits for it. */
const holdUp = computed(() => {
  if (creature.value?.home_node !== "_host") return ""
  return node.holdUp === "busy" && !props.processing ? "" : node.holdUp
})
const keptLine = computed(() => {
  const { status, home_node: machine, awaySince } = creature.value || {}
  if (!props.kept || status !== "away") return ""
  if (!awaySince) return t("machine.away", { machine })
  return t("machine.keptAsOf", { machine, time: momentLabel(awaySince, locale.value) })
})
const cutOff = computed(() => !!creature.value?.turn_cut_off && !props.processing && !told.value)
watch([() => creature.value?.creature_id, () => creature.value?.turn_cut_off], () => (told.value = false))

async function goOn() {
  asking.value = true
  try {
    await terrariumAPI.goOn(props.instance.session_id, creature.value.creature_id)
    told.value = true
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    asking.value = false
  }
}
</script>
