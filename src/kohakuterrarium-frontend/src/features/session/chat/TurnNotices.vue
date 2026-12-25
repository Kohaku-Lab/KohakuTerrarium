<template>
  <p v-if="holdUp" class="m-0 mb-1.5 flex items-center gap-2 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="node-hold-up"><span class="shrink-0" :class="holdUp === 'busy' ? 'i-carbon-time' : 'i-carbon-renew animate-spin'" />{{ t(`node.${holdUp}`) }}</p>
  <ReturnFailed v-else-if="creature?.notBack" class="kt-tap mb-1.5 px-2.5 py-1.5 kt-v2-b rounded-lg bg-amber/10 border border-amber/30" :failed="creature.notBack" role="status">
    <p class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light">{{ t("machine.notBackOn", { name: creature.name, machine: creature.home_node }) }}</p>
  </ReturnFailed>
  <p v-else-if="keptLine" class="m-0 mb-1.5 flex items-center gap-2 kt-text-caption text-warm-500" role="status" data-test="kept-as-of"><span class="shrink-0 i-carbon-cloud-offline" />{{ keptLine }}</p>
  <div v-else-if="cutOff" class="kt-tap mb-1.5 flex items-center gap-2 px-2.5 py-1.5 kt-v2-b rounded-lg bg-amber/10 border border-amber/30 kt-text-caption" role="status" data-test="turn-cut-off">
    <span class="shrink-0" :class="ASKS_SIGN" />
    <span class="min-w-0 text-amber-shadow dark:text-amber-light">{{ t("node.goOnAsk") }}</span>
    <button type="button" class="ml-auto shrink-0 px-2.5 py-0.5 rounded-md bg-iolite text-white font-medium hover:bg-iolite-shadow disabled:opacity-60" :disabled="asking" data-test="turn-go-on" @click="goOn">{{ t("node.goOn") }}</button>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { ASKS_SIGN } from "@/design/signs"
import { creatureOfTab } from "@/features/session/model/phone/phoneModel"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { momentLabel } from "@/features/cluster/away/useMachineTexts"
import { useNodeProcessStore } from "@/features/cluster/store/nodeProcess"
import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Over the composer: why the creature does not answer for now, up to when its messages
 * reach while its machine is away, why it did not come back, or that its last turn was
 * cut off, with a button that has it go on. Writing to it does too.
 */
const props = defineProps({
  instance: { type: Object, default: null },
  tabKey: { type: String, default: null },
  rootName: { type: String, default: "" },
  processing: { type: Boolean, default: false },
  /** Whether messages are shown and nothing else says that the machine is away. */
  kept: { type: Boolean, default: false },
})

const { t, locale } = useI18n()
const node = useNodeProcessStore()
const asking = ref(false)
/** The end of the turn that was told to go on; the session details follow later. */
const told = ref(false)

const creature = computed(() => {
  const name = creatureOfTab(props.instance, props.tabKey, props.rootName)
  return (props.instance?.creatures || []).find((one) => one.name === name && name) || null
})
const holdUp = computed(() => (creature.value?.home_node === "_host" ? node.holdUp : ""))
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
