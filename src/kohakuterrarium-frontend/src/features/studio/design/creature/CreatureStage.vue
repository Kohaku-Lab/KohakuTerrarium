<template>
  <LifeStage :label="t('design.stage')" :ins-title="t('design.wakes.title')" :outs-title="t('design.gives.title')" :of="of" :near="false">
    <template #ins-more>
      <PartTag v-if="units.changed.value.has('wakes')" :ids="['wakes']" />
      <WakeAdd @add="addTrigger" />
    </template>
    <template #ins>
      <li><StagePort still icon="i-carbon-chat" :name="t('raise.wakes.written')" :about="t('design.wakes.always')" :on="busy && !byClock" /></li>
      <li v-for="(one, at) in inherited" :key="`base-${at}`"><StagePort still :icon="iconOf(one)" :name="whenOf(one)" :about="one.prompt" /></li>
      <li v-for="(one, at) in own" :key="`own-${at}`">
        <ListPopover v-if="isKnown(one)" :visible="editing === at" :width="340" placement="bottom-start" popper-class="kt-tap" @update:visible="(on) => (on ? (editing = at) : leave(at))">
          <template #reference><StagePort v-bind="controls(at)" :icon="iconOf(one)" :name="whenOf(one)" :about="one.prompt || ''" :title="t('design.wakes.change')" :on="busy && byClock" :data-test="`design-wake-${at}`" /></template>
          <WakeEditor v-if="editing === at" :trigger="one" @update="setTrigger(at, $event)" @remove="setTrigger(at, null)" @done="editing = -1" />
        </ListPopover>
        <StagePort v-else still :icon="iconOf(one)" :name="whenOf(one)" :about="one.prompt || ''" />
      </li>
      <li v-for="one in hears" :key="one.name"><StagePort still :icon="one.icon" :name="one.name" :about="one.about" :on="busy" /></li>
      <li v-for="name in effective.wakers || []" :key="name"><StagePort still icon="i-carbon-alarm" :name="setsItself(name)" :about="t('design.wakes.itself')" /></li>
    </template>

    <div class="st-fig">
      <button v-if="look && looksShown" type="button" class="st-look" :title="t('looks.change')" :aria-label="t('looks.change')" data-test="creature-look" @click="choosing = true">
        <ActingFigure :look="look" :situation="busy ? 'busy' : 'idle'" :size="FIGURE" />
      </button>
      <LookDialog v-if="choosing" random :look="stated?.id || ''" :name="title" @pick="pick" @close="choosing = false" />
      <div v-else-if="!look || !looksShown" class="st-tile !my-0"><span :class="CREATURE_ICON" aria-hidden="true" /></div>
    </div>
    <h2 class="kt-text-h2 font-semibold [overflow-wrap:anywhere]" data-test="design-name">{{ title }}</h2>
    <ForWhat />
    <ModelField :config="creature.config" @patch="creature.patch">
      <button type="button" class="st-mind kt-text-caption" :title="t('design.mind.change')" data-test="creature-model">
        <span class="i-carbon-chip shrink-0" aria-hidden="true" /><span class="truncate">{{ mind }}</span>
      </button>
      <template #more><EngineSection :config="creature.config" @patch="creature.patch" /></template>
    </ModelField>
    <div v-if="units.changed.value.has('model')" class="mt-2 flex justify-center"><PartTag :ids="['model']" /></div>

    <template #outs-more>
      <PartTag v-if="units.changed.value.has('gives')" :ids="['gives']" />
      <button type="button" class="st-plus" :title="t('design.gives.add')" :aria-label="t('design.gives.add')" data-test="design-gives-add" @click="tell(t('design.gives.tell'))"><span class="i-carbon-add" /></button>
    </template>
    <template #outs>
      <li><StagePort still icon="i-carbon-user" :name="t('design.gives.you')" :about="t('design.gives.here')" :on="answered" /></li>
      <li v-for="one in outs" :key="one.name"><StagePort still :icon="one.icon" :name="one.name" :about="one.about" :on="answered && one.always" /></li>
    </template>
  </LifeStage>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"

import ListPopover from "@/design/menu/ListPopover.vue"
import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import { lookOf } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"
import { CREATURE_ICON } from "@/features/studio/app/studioKinds"
import EngineSection from "@/features/studio/creature/main/EngineSection.vue"
import ModelField from "@/features/studio/creature/main/ModelField.vue"
import PartTag from "@/features/studio/design/changes/PartTag.vue"
import ForWhat from "@/features/studio/design/creature/ForWhat.vue"
import { modelText } from "@/features/studio/design/creature/modelText"
import { outsOf } from "@/features/studio/design/creature/outs"
import LifeStage from "@/features/studio/design/stage/LifeStage.vue"
import StagePort from "@/features/studio/design/stage/StagePort.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import WakeAdd from "@/features/studio/design/waking/WakeAdd.vue"
import WakeEditor from "@/features/studio/design/waking/WakeEditor.vue"
import { timeText } from "@/features/triggers/timeText"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"

const LookDialog = lazyView(() => import("@/features/looks/choose/LookDialog.vue"), { prefetch: false, quiet: true })

/** A turn of the creature: what wakes it, itself with its model, and where its result goes. */
const { t } = useI18n()
const { creature, effective, name: raisedAs, raised, team, tell, title, units } = useDesign()
const catalog = useStudioCatalogStore()

/** The height of its place in design.css. */
const FIGURE = 168
/** Its name in the team, "" for one by itself. */
const member = computed(() => raisedAs()?.member || "")
const look = computed(() => lookOf(raised.state.value?.looks?.[member.value] || ""))
/** The look its config names; without one it was given any. */
const stated = computed(() => lookOf(String(creature.config.look || "").toLowerCase()))
const choosing = ref(false)
function pick(id) {
  choosing.value = false
  creature.patch("look", id || undefined)
}
const mind = computed(() => modelText({ config: creature.config, effective: effective.value, models: catalog.loaded ? catalog.models : null, t }))
const outs = computed(() => (member.value ? [...goesTo.value, ...outsOf({ output: creature.config.output }, t)] : outsOf(creature.config, t)))

// ── how it talks in a team ──

const facts = computed(() => (member.value && team?.facts.value) || { channels: [], wires: [] })
const hears = computed(() => [...facts.value.channels.filter((one) => one.listens.includes(member.value)).map((one) => ({ icon: "i-carbon-hashtag", name: `# ${one.name}`, about: t("design.team.port.hears") })), ...facts.value.wires.filter((one) => one.to === member.value).map((one) => ({ icon: "i-carbon-bee", name: one.from, about: t("design.team.port.gets") }))])
const goesTo = computed(() => [...facts.value.wires.filter((one) => one.from === member.value).map((one) => ({ icon: "i-carbon-bee", name: one.to, about: t("design.gives.wired"), always: true })), ...facts.value.channels.filter((one) => one.sends.includes(member.value)).map((one) => ({ icon: "i-carbon-hashtag", name: `# ${one.name}`, about: t("design.gives.named"), always: false }))])

// ── what wakes it ──

const own = computed(() => creature.config.triggers || [])
/** Those of what it is built on, which come first. */
const inherited = computed(() => {
  const all = effective.value?.triggers || []
  return all.slice(0, Math.max(0, all.length - own.value.length))
})
const isKnown = (one) => ["timer", "schedule", "happening"].includes(one.type)
const iconOf = (one) => (one.type === "happening" ? "i-carbon-mobile" : isKnown(one) ? "i-carbon-time" : one.type === "channel" ? "i-carbon-hashtag" : "i-carbon-flash")
function whenOf(one) {
  const given = { ...one, ...(one.options || {}) }
  if (isKnown(one)) return timeText(given, t)
  return one.type === "channel" ? t("raise.wakes.channel", { name: given.channel }) : one.name || one.type
}
const ITSELF = { add_timer: "raise.wakes.setsTimer", add_schedule: "raise.wakes.setsSchedule", add_happening: "raise.wakes.setsHappening", watch_channel: "raise.wakes.watches" }
const setsItself = (name) => (ITSELF[name] ? t(ITSELF[name]).replace(/[.。]$/, "") : name)

const editing = ref(-1)
/** Another one may be open by then. */
const leave = (at) => editing.value === at && (editing.value = -1)
const controls = (at) => ({ "aria-expanded": editing.value === at })

function setTrigger(at, trigger) {
  const list = trigger ? own.value.toSpliced(at, 1, trigger) : own.value.toSpliced(at, 1)
  if (!trigger) editing.value = -1
  creature.patch("triggers", list.length ? list : undefined)
}
function addTrigger(trigger) {
  creature.patch("triggers", [...own.value, trigger])
  editing.value = own.value.length - 1
}

// ── what runs ──

const trial = computed(() => (member.value ? team.members.value.find((one) => one.name === member.value) : raised.state.value?.trial))
const busy = computed(() => !!trial.value?.busy && !trial.value.asks)
const byClock = computed(() => raised.woken.value)
const answered = ref(false)
const SHOWN_MS = 1800
let timer = 0
watch(busy, (now, before) => {
  clearTimeout(timer)
  answered.value = before && !now
  if (answered.value) timer = setTimeout(() => (answered.value = false), SHOWN_MS)
})
onBeforeUnmount(() => clearTimeout(timer))

const of = computed(() => JSON.stringify([busy.value, byClock.value, answered.value, inherited.value, own.value, hears.value, outs.value.length, title.value, creature.config.description, mind.value, !!look.value]))
</script>
