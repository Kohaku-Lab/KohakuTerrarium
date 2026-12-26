<template>
  <AppSheet full :depth="ctx.sheetDepth.value" :title="item ? t('touch.graph.linksOf', { name: item.name }) : ''" test-id="links-sheet" @close="ctx.closeSheet()" @back="ctx.backSheet()">
    <p v-if="!item" :class="NOTE">{{ t("touch.graph.gone") }}</p>
    <template v-else>
      <ReturnFailed v-if="item.notBack" touch class="kt-v2-line px-4 py-2.5 border-b" :failed="item.notBack">
        <p class="m-0 text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100">{{ t("machine.notBackOn", { name: item.name, machine: machineName(item.hostId, t) }) }}</p>
      </ReturnFailed>
      <h3 :class="CAP">{{ t(isCreature ? "touch.session.channels" : "touch.session.creatures") }}</h3>
      <p v-if="waits && members.length" :class="NOTE" data-test="links-wait">{{ waits }}</p>
      <p v-if="!members.length" :class="NOTE">{{ t("touch.graph.noChannels") }}</p>
      <div v-for="row in members" :key="row.key" class="kt-v2-line min-h-14 flex items-center gap-2 pl-4 pr-3 py-1.5 border-b">
        <span class="flex-1 min-w-0 break-words text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100"
          >{{ row.label }}<span v-if="!waits && row.waits" class="block text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">{{ row.waits }}</span></span
        >
        <button v-for="way in ['send', 'listen']" :key="way" type="button" class="kt-choice" :aria-pressed="row[way]" :disabled="!!working || !!row.waits" :data-test="`links-${way}-${row.label}`" @click="setMember(row, way)"><span :class="[row[way] ? 'i-carbon-checkbox-checked' : 'i-carbon-checkbox', working === `${row.key}:${way}` ? 'animate-pulse' : '']" />{{ t(`touch.graph.${way}s`) }}</button>
      </div>
      <template v-if="isCreature && others.length">
        <h3 :class="CAP" class="!pt-4">{{ t("touch.graph.wire") }}</h3>
        <p :class="NOTE" class="!pt-0 !pb-1">{{ t("touch.graph.wireMeans") }}</p>
        <div v-for="other in others" :key="other.id" class="kt-v2-line min-h-14 flex items-center gap-2 pl-4 pr-3 py-1.5 border-b">
          <span class="flex-1 min-w-0 break-words text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100"
            >→ {{ other.name }}<span v-if="!waits && wireWaits(other)" class="block text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">{{ wireWaits(other) }}</span></span
          >
          <button type="button" class="kt-choice" :aria-pressed="!!wireTo(other)" :disabled="!!working || !!wireWaits(other)" :data-test="`links-wire-${other.name}`" :data-control="wireTo(other) ? null : `graph.gets:${other.name}`" @click="setWire(other)"><span :class="[wireTo(other) ? 'i-carbon-checkbox-checked' : 'i-carbon-checkbox', working === `wire:${other.id}` ? 'animate-pulse' : '']" />{{ t("touch.graph.gets") }}</button>
        </div>
      </template>
      <template v-if="isCreature">
        <h3 :class="CAP" class="!pt-4">{{ t("graph.section.lineage") }}</h3>
        <p :class="NOTE" class="!pt-0" data-test="links-maker">{{ maker ? t("graph.team.madeBy", { name: maker.name }) : t("graph.team.addedByUser") }}</p>
        <p v-if="item.budOf" :class="NOTE" class="!pt-0">{{ t("budding.cameOutOf", { name: item.budOf.name }) }}</p>
        <SpawnLimits touch :actions="actions" :creature="item" />
      </template>
      <template v-else>
        <p v-if="maker" :class="NOTE" data-test="links-maker">{{ t("graph.team.madeBy", { name: maker.name }) }}</p>
        <button type="button" class="kt-v2-line w-full min-h-14 px-4 py-2 flex items-center gap-3 border-x-0 border-t-0 border-b text-left text-[15.5px] text-warm-800 dark:text-warm-100" :disabled="!!working" data-test="links-rename" @click="rename">
          <span class="flex-1 min-w-0">{{ t("lab.history.rename") }}</span
          ><span class="i-carbon-chevron-right text-warm-400 shrink-0" />
        </button>
        <button type="button" class="kt-v2-line w-full min-h-14 px-4 py-2 flex items-center gap-3 border-x-0 border-t-0 border-b text-left text-[15.5px] text-warm-800 dark:text-warm-100" role="switch" :aria-checked="item.closed" :disabled="!!working" data-test="links-closed" @click="work('closed', () => actions.updateChannel(item, { closed: !item.closed }))">
          <span class="flex-1 min-w-0">{{ t("graph.team.closed") }}</span>
          <span class="text-lg shrink-0" :class="item.closed ? 'i-carbon-checkbox-checked text-iolite dark:text-iolite-light' : 'i-carbon-checkbox text-warm-400'" />
        </button>
        <AttentionRule class="px-4 pt-2" :rule="ruleOf(item)" :above="all" :change="(attention) => actions.updateChannel(item, { attention })" touch />
      </template>
      <template v-if="removable && sure && choices.length">
        <p :class="NOTE" class="!pt-4" data-test="links-remove-note">{{ t("touch.graph.removeCreatureMeans") }}</p>
        <button v-for="choice in choices" :key="choice.id" type="button" class="kt-v2-line w-full min-h-[52px] px-4 py-2 flex items-center gap-3 border-x-0 border-t-0 border-b text-left text-[15.5px] text-coral-shadow dark:text-coral-light active:bg-warm-200/60 dark:active:bg-warm-800 disabled:opacity-40" :disabled="!!working" :data-test="`links-remove-${choice.id}`" @click="take(choice.run)">
          <span class="i-carbon-trash-can w-5 text-lg shrink-0" />
          <span class="flex-1 min-w-0"
            >{{ choice.label }}<span v-for="(line, i) in choice.lines" :key="i" class="block text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">{{ line }}</span></span
          >
        </button>
      </template>
      <template v-else-if="removable">
        <p v-if="sure" class="m-0 px-4 pt-4 text-sm leading-5 text-warm-700 dark:text-warm-300" data-test="links-remove-note">{{ [t(isCreature ? "touch.graph.removeCreatureMeans" : "touch.graph.removeChannelMeans"), falls > 1 ? t("touch.graph.splits", { n: falls }) : ""].filter(Boolean).join(" ") }}</p>
        <button type="button" class="kt-v2-line w-full min-h-[52px] mt-4 px-4 flex items-center gap-3 border-x-0 border-y text-left text-[15.5px] text-coral-shadow dark:text-coral-light active:bg-warm-200/60 dark:active:bg-warm-800 disabled:opacity-40" :disabled="!!working" data-test="links-remove" @click="remove"><span class="i-carbon-trash-can w-5 text-lg shrink-0" />{{ t(sure ? "touch.graph.sure" : isCreature ? "touch.graph.removeCreature" : "touch.graph.removeChannel", { name: item.name }) }}</button>
      </template>
      <div class="h-4" />
    </template>
  </AppSheet>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { machineName } from "@/state/machines/machineName"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { removalChoices } from "@/features/graph/details/deleteRequests"
import SpawnLimits from "@/features/graph/details/SpawnLimits.vue"
import AttentionRule from "@/features/room/attention/AttentionRule.vue"
import { ruleOf, useAttentionOfAll } from "@/features/room/attention/attention"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { CAP, NOTE } from "@/features/session/touch/files/look"
import { useGraphActions } from "@/features/graph/live/useGraphActions"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { predictChannelRemoval, predictRemoval } from "@/features/graph/model/data/model"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The connections of one creature or channel (`kind`, `id` as in the graph):
 * who sends and listens where, whom a creature's results go to, who made it and
 * how far its team may grow, the name of a channel and whether it is closed, and taking it out of
 * the session, which needs a second tap.
 */
const props = defineProps({
  kind: { type: String, required: true },
  id: { type: String, required: true },
})

const ctx = useSessionV2()
const { t } = useI18n()
const { changeWaits } = useMachineTexts()
const live = useGraphLiveStore()
const all = useAttentionOfAll()
const model = computed(() => live.model)
const actions = useGraphActions({
  isSample: false,
  get model() {
    return live.model
  },
})

const working = ref("")
const sure = ref(false)

const isCreature = computed(() => props.kind === "creature")
const item = computed(() => model.value[isCreature.value ? "creatures" : "channels"].find((entry) => entry.id === props.id) || null)
const waits = computed(() => (isCreature.value ? changeWaits(item.value) : ""))
const creatures = computed(() => model.value.creatures.filter((c) => c.sessionId === item.value?.sessionId))
const others = computed(() => creatures.value.filter((c) => c.id !== props.id))
const members = computed(() => {
  if (!item.value) return []
  const row = (creature, channel, label, key) => ({ key, label, creature, channel, waits: changeWaits(creature), send: channel.senders.includes(creature.id), listen: channel.listeners.includes(creature.id) })
  if (!isCreature.value) return creatures.value.map((c) => row(c, item.value, c.name, c.id))
  return model.value.channels.filter((ch) => ch.sessionId === item.value.sessionId).map((ch) => row(item.value, ch, ch.name, ch.id))
})
const wireTo = (other) => model.value.edges.find((edge) => edge.kind === "wire" && edge.source === props.id && edge.target === other.id)
// Removing a wire needs only the machine of the creature it comes from.
const wireWaits = (other) => waits.value || (wireTo(other) ? "" : changeWaits(other))
// The last creature goes with its session, which is stopped elsewhere.
const removable = computed(() => !isCreature.value || (others.value.length > 0 && !item.value?.notBack))
const maker = computed(() => creatures.value.find((c) => c.id === (item.value?.parentId || item.value?.creatorId)) || null)
const choices = computed(() => (isCreature.value && item.value ? removalChoices(model.value, actions, t, item.value) : []))
const falls = computed(() => (isCreature.value ? predictRemoval : predictChannelRemoval)(model.value, props.id).length)

async function work(key, action) {
  if (working.value) return null
  working.value = key
  sure.value = false
  try {
    return await action()
  } finally {
    working.value = ""
    void ctx.refresh()
  }
}

const setMember = (row, way) => work(`${row.key}:${way}`, () => actions.setChannelMembership(row.creature, row.channel.name, way, !row[way]))

function setWire(other) {
  const wire = wireTo(other)
  return work(`wire:${other.id}`, () => (wire ? actions.removeEdge(wire) : actions.connect("wire", { creature: item.value }, { creature: other })))
}

// The sheet is that of the former name.
const rename = async () => void ((await work("rename", () => actions.renameChannel(item.value))) && ctx.backSheet())

async function remove() {
  if (!sure.value) return void (sure.value = true)
  const target = item.value
  await take(() => (isCreature.value ? actions.removeCreature(target) : actions.removeChannel(target)))
}

async function take(action) {
  if (await work("remove", action)) ctx.backSheet()
}

onMounted(() => live.acquire())
onBeforeUnmount(() => live.release())
</script>
