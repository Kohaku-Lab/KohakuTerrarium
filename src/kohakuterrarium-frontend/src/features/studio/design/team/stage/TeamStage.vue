<template>
  <section ref="stage" class="st-stage st-team" :aria-label="t('design.team.stage')" data-test="design-jar">
    <StageLines :stage="stage" :measure="measure" :of="of" />
    <div class="st-out st-team-in">
      <div class="st-you" data-box="you">
        <span class="i-carbon-user kt-text-h2" aria-hidden="true" /><span class="kt-text-caption">{{ t("design.gives.you") }}</span>
      </div>
      <div class="st-jar">
        <ul v-if="facts?.channels.length" class="st-chans">
          <li v-for="one in facts.channels" :key="one.name">
            <span class="st-chan kt-text-body" :data-box="`#${one.name}`" :title="one.description || undefined"># {{ one.name }}</span>
          </li>
        </ul>
        <ul v-for="(column, at) in columns" :key="at" class="st-crowd" :class="{ 'is-many': column.length > MANY }">
          <li v-for="one in column" :key="one.name">
            <button type="button" class="st-node" :class="{ 'is-new': one.name === team.added.value }" :data-box="one.name" :title="one.name" :data-test="`design-node-${one.name}`" @click="$emit('open', one.name)">
              <span class="st-node-fig">
                <ActingFigure v-if="looksShown && lookOf(one.look)" :look="lookOf(one.look)" :situation="one.busy && !one.asks ? 'busy' : 'idle'" :size="column.length > MANY ? 60 : 104" />
                <span v-else class="st-tile !m-0 !w-14 !h-14 !rounded-2xl"><span :class="CREATURE_ICON" class="!w-6 !h-6" aria-hidden="true" /></span>
              </span>
              <span class="st-node-said">
                <b class="kt-text-body font-semibold line-clamp-2 [overflow-wrap:anywhere]">{{ one.name }}<SideMark :mark="one.asks ? 'asks' : one.busy ? 'busy' : ''" /></b>
                <span v-if="one.description" class="st-mute kt-text-caption line-clamp-2 [overflow-wrap:anywhere]">{{ one.description }}</span>
              </span>
            </button>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import { lookOf } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"
import { CREATURE_ICON } from "@/features/studio/app/studioKinds"
import SideMark from "@/features/studio/design/frame/SideMark.vue"
import StageLines from "@/features/studio/design/stage/StageLines.vue"
import { columnsOf, waysOf } from "@/features/studio/design/team/stage/places"
import { route } from "@/features/studio/design/team/stage/routes"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** The team in its jar: the user beside it, its channels, its creatures, and the lines by which they talk. */
defineEmits(["open"])

/** As in design.css, where the columns come to stand under each other. */
const STACKED = 700
/** More than these in a column are drawn small. */
const MANY = 3

const { t } = useI18n()
const { team } = useDesign()
const facts = team.facts

const stage = ref(null)
const names = computed(() => team.members.value.map((one) => one.name))
const columns = computed(() => {
  const by = new Map(team.members.value.map((one) => [one.name, one]))
  return columnsOf(names.value, facts.value || {}).map((column) => column.map((one) => by.get(one)))
})
const lines = computed(() => waysOf(names.value, facts.value || {}, new Set(team.members.value.filter((one) => one.busy && !one.asks).map((one) => one.name))))

function measure(boxOf, el) {
  const boxes = new Map([...el.querySelectorAll("[data-box]")].map((one) => [one.dataset.box, boxOf(one)]))
  const stacked = el.clientWidth <= STACKED
  const middle = Math.round(el.clientWidth / 2)
  return lines.value.filter(({ from, to }) => boxes.has(from) && boxes.has(to)).map(({ id, on, from, to }) => route({ id, on, a: boxes.get(from), b: boxes.get(to), stacked, middle, back: to.startsWith("#") && from !== "you" }))
}
const of = computed(() => JSON.stringify([lines.value, columns.value]))
</script>
