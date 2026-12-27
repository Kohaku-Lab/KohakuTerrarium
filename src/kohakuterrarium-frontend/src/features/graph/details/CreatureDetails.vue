<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-1.5">
      <button class="kt-graph-action kt-graph-action--primary" @click="$emit('open-chat')"><span class="i-carbon-chat" />{{ t("graph.action.chat") }}</button>
      <button v-if="creature.status === 'busy'" class="kt-graph-action" @click="actions.interrupt(creature)"><span class="i-carbon-stop-outline" />{{ t("graph.action.interrupt") }}</button>
      <template v-if="action">
        <button v-if="action === 'start'" class="kt-graph-action" @click="actions.start(creature)"><span class="i-carbon-play" />{{ t("graph.action.start") }}</button>
        <button v-else class="kt-graph-action" @click="actions.stop(creature)"><span class="i-carbon-pause" />{{ t("graph.action.stop") }}</button>
      </template>
      <button class="kt-graph-action" @click="actions.openChatTab(creature.sessionId, tabKey)"><span class="i-carbon-launch" />{{ t("graph.action.openTab") }}</button>
      <button class="kt-graph-action" @click="actions.openInspector(creature.sessionId)"><span class="i-carbon-search-locate" />{{ t("graph.action.inspect") }}</button>
      <SiteChip class="ml-auto" :node-id="creature.workNode || creature.hostId" />
    </div>

    <ReturnFailed v-if="creature.notBack" :failed="creature.notBack">
      <p class="m-0 kt-text-caption font-medium text-warm-800 dark:text-warm-100">{{ t("machine.notBackOn", { name: creature.name, machine: machineName(creature.hostId, t) }) }}</p>
    </ReturnFailed>

    <p v-if="creature.guest" class="kt-text-caption text-warm-700 dark:text-warm-300">{{ t("guests.markHint") }}</p>
    <dl v-if="creature.guest" class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 kt-text-caption" data-test="creature-guest">
      <dt class="text-warm-500">{{ t("guests.state") }}</dt>
      <dd class="text-warm-700 dark:text-warm-300">{{ presenceText({ here: true, ...creature.guest }, t, locale) }}</dd>
    </dl>
    <dl v-else class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 kt-text-caption">
      <dt class="text-warm-500">{{ t("graph.field.model") }}</dt>
      <dd class="min-w-0 text-warm-700 dark:text-warm-300">
        <CreatureModelPicker v-if="!isAway" :key="`${runtimeGeneration}:${creature.sessionId}:${creature.id}`" :creature="creature" :view="view" /> <span v-else class="font-mono text-warm-700 dark:text-warm-300">{{ creature.model }}</span>
      </dd>
      <dt class="text-warm-500">{{ t("graph.field.config") }}</dt>
      <dd class="font-mono text-warm-700 dark:text-warm-300 truncate">{{ creature.configName || "—" }}</dd>
      <dt class="text-warm-500">{{ t("graph.field.session") }}</dt>
      <dd class="text-warm-700 dark:text-warm-300 truncate">{{ sessionName }}</dd>
      <template v-if="!isAway">
        <dt class="text-warm-500">{{ t("graph.field.tools") }}</dt>
        <dd class="font-mono text-warm-700 dark:text-warm-300">{{ creature.tools }}</dd>
      </template>
      <dt class="text-warm-500">{{ t("graph.field.tokens") }}</dt>
      <dd class="font-mono text-warm-700 dark:text-warm-300" data-test="creature-tokens">{{ formatTokens(creature.tokens) }}</dd>
      <dt class="text-warm-500">{{ t("graph.field.context") }}</dt>
      <dd class="font-mono text-warm-700 dark:text-warm-300" data-test="creature-context">{{ contextLabel }}</dd>
      <template v-if="creature.subagents.length">
        <dt class="text-warm-500">{{ t("graph.field.subagents") }}</dt>
        <dd class="flex flex-wrap gap-1">
          <span v-for="s in creature.subagents" :key="s" class="px-1.5 rounded bg-taaffeite/12 text-taaffeite-shadow dark:text-taaffeite-light font-mono">{{ s }}</span>
        </dd>
      </template>
    </dl>

    <section class="flex flex-col gap-1.5">
      <h4 class="kt-graph-section">{{ t("graph.section.channels") }}</h4>
      <p v-if="waits && channelRows.length" class="m-0 kt-text-caption text-warm-500" data-test="channels-wait">{{ waits }}</p>
      <div v-for="row in channelRows" :key="row.name" class="flex items-center gap-2 kt-text-caption">
        <button class="font-mono text-aquamarine-shadow dark:text-aquamarine-light hover:underline truncate text-left flex-1" @click="selectChannel(row.name)">≋ {{ row.name }}</button>
        <button class="kt-graph-toggle" :class="row.send ? 'kt-graph-toggle--on' : ''" :aria-pressed="row.send" :disabled="!!waits" :title="waits || t('graph.edge.mode.send')" @click="actions.setChannelMembership(creature, row.name, 'send', !row.send)">{{ t("graph.edge.sendShort") }}</button>
        <button class="kt-graph-toggle" :class="row.listen ? 'kt-graph-toggle--on' : ''" :aria-pressed="row.listen" :disabled="!!waits" :title="waits || t('graph.edge.mode.listen')" @click="actions.setChannelMembership(creature, row.name, 'listen', !row.listen)">{{ t("graph.edge.listenShort") }}</button>
      </div>
      <div v-if="!channelRows.length" class="kt-text-caption text-warm-400">{{ t("graph.empty.noChannels") }}</div>
    </section>

    <section v-if="!isAway || wiresIn.length" class="flex flex-col gap-1.5">
      <h4 class="kt-graph-section" :title="t('graph.legend.wire')">{{ t("graph.section.wires") }}</h4>
      <div v-for="w in wiresOut" :key="w.id" class="flex items-center gap-2 kt-text-caption">
        <span class="text-sapphire dark:text-sapphire-light">◆→</span>
        <button class="truncate text-left flex-1 hover:underline" @click="view.select('edge', w.id)">
          {{ nameOf(w.target) }}<span v-if="w.withContent === false" class="text-warm-400"> · {{ t("graph.edge.ping") }}</span>
        </button>
        <button class="i-carbon-close text-warm-400 hover:text-coral" :title="t('graph.action.remove')" @click="actions.removeEdge(w)" />
      </div>
      <div v-for="w in wiresIn" :key="w.id" class="flex items-center gap-2 kt-text-caption">
        <span class="text-sapphire dark:text-sapphire-light">→◆</span>
        <button class="truncate text-left flex-1 hover:underline" @click="view.select('edge', w.id)">{{ t("graph.edge.from", { name: nameOf(w.source) }) }}</button>
      </div>
      <div v-if="!wiresOut.length && !wiresIn.length" class="kt-text-caption text-warm-400">{{ t("graph.empty.noWires") }}</div>
    </section>

    <section class="flex flex-col gap-1.5" data-test="creature-team">
      <h4 class="kt-graph-section">{{ t("graph.section.lineage") }}</h4>
      <button v-if="parent" class="kt-text-caption text-left hover:underline" @click="view.select('creature', parent.id)">↑ {{ t("graph.team.madeBy", { name: parent.name }) }}</button>
      <div v-else class="kt-text-caption text-warm-500">{{ t("graph.team.addedByUser") }}</div>
      <button v-if="creature.budOf" class="kt-text-caption text-left hover:underline" data-test="creature-bud-of" @click="view.select('creature', creature.budOf.creature_id)">↑ {{ t("budding.cameOutOf", { name: creature.budOf.name }) }}</button>
      <SpawnLimits :actions="actions" :creature="creature" />
      <button v-for="c in children" :key="c.id" class="kt-text-caption text-left hover:underline" @click="view.select('creature', c.id)">↓ {{ c.name }}</button>
    </section>

    <section v-if="!creature.notBack" class="pt-2 border-t border-warm-200 dark:border-warm-700">
      <button class="kt-graph-action kt-graph-action--danger" @click="$emit('confirm', creatureDeleteRequest(view, actions, t, creature))"><span class="i-carbon-trash-can" />{{ t("graph.action.removeCreature") }}</button>
    </section>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { offeredAction } from "@/state/machines/absent"
import { machineName } from "@/state/machines/machineName"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { creatureDeleteRequest } from "@/features/graph/details/deleteRequests"
import CreatureModelPicker from "@/features/graph/details/CreatureModelPicker.vue"
import SpawnLimits from "@/features/graph/details/SpawnLimits.vue"
import { formatTokens, percentOf } from "@/platform/cost/usage"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { channelNodeId, childrenOf } from "@/features/graph/model/data/model"
import { useI18n } from "@/platform/i18n/i18n"
import { presenceText } from "@/features/symbionts/model/presence"

const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  creature: { type: Object, required: true },
})
defineEmits(["open-chat", "confirm"])

const { t, locale } = useI18n()
const runtimeGeneration = ref(0)
watch(getRuntimeScope, () => runtimeGeneration.value++, { flush: "sync" })

const { changeWaits } = useMachineTexts()
const waits = computed(() => changeWaits(props.creature))
const action = computed(() => offeredAction(props.creature))
// What tools and output wires it has is not known while its machine is away.
const isAway = computed(() => props.creature.status === "away")
const sessionName = computed(() => props.view.model.sessions.find((s) => s.id === props.creature.sessionId)?.name || props.creature.sessionId)
const tabKey = computed(() => (props.creature.root ? "root" : props.creature.name))
const contextLabel = computed(() => {
  const { contextTokens, contextLimit } = props.creature
  if (!contextLimit) return formatTokens(contextTokens)
  return `${formatTokens(contextTokens)} / ${formatTokens(contextLimit)} · ${percentOf(contextTokens, contextLimit)}%`
})

const channelRows = computed(() => {
  const names = new Set([...props.creature.send, ...props.creature.listen])
  for (const ch of props.view.model.channels) if (ch.sessionId === props.creature.sessionId) names.add(ch.name)
  return [...names].sort().map((name) => ({
    name,
    send: props.creature.send.includes(name),
    listen: props.creature.listen.includes(name),
  }))
})

const wiresOut = computed(() => props.view.model.edges.filter((e) => e.kind === "wire" && e.source === props.creature.id))
const wiresIn = computed(() => props.view.model.edges.filter((e) => e.kind === "wire" && e.target === props.creature.id))
const parent = computed(() => props.view.model.creatures.find((c) => c.id === props.creature.parentId) || null)
const children = computed(() => childrenOf(props.view.model, props.creature.id))

function nameOf(id) {
  return props.view.model.creatures.find((c) => c.id === id)?.name || id
}

function selectChannel(name) {
  props.view.select("channel", channelNodeId(props.creature.sessionId, name))
}
</script>
