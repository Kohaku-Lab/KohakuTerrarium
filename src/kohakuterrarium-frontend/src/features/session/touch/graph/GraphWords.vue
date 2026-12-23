<template>
  <div class="overflow-y-auto overscroll-contain pb-6" data-test="graph-words">
    <h3 :class="CAP">{{ t("touch.session.channels") }} {{ channels.length }}</h3>
    <p v-if="!channels.length" :class="NOTE">{{ t("touch.graph.noChannels") }}</p>
    <button v-for="row in channels" :key="row.id" type="button" :class="LINE" :data-test="`graph-word-${row.channel.name}`" @click="$emit('open', row.id)">
      <span class="w-5 shrink-0 text-center font-semibold text-aquamarine-shadow dark:text-aquamarine-light">#</span>
      <span class="flex-1 min-w-0">
        <span class="block break-words text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100">{{ row.channel.name }}</span>
        <span class="block text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">{{ said(row, "send") }}</span>
        <span class="block text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">{{ said(row, "listen") }}</span>
      </span>
      <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
    </button>
    <template v-for="kind in ['direct', 'wire']" :key="kind">
      <template v-if="links(kind).length">
        <h3 :class="CAP">{{ t(`touch.graph.${kind}`) }}</h3>
        <p :class="NOTE" class="!pt-0 !pb-1">{{ t(`touch.graph.${kind}Means`) }}</p>
        <button v-for="row in links(kind)" :key="row.id" type="button" :class="LINE" @click="$emit('open', graph.columns[row.source].id)">
          <span class="i-carbon-arrow-right w-5 shrink-0" :class="kind === 'wire' ? 'text-sapphire dark:text-sapphire-light' : 'text-sage'" />
          <span class="flex-1 min-w-0 break-words text-[15px] leading-[21px] text-warm-800 dark:text-warm-100">{{ nameAt(row.source) }} → {{ row.cells.map((cell) => nameAt(cell.col)).join(", ") }}</span>
        </button>
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { CAP, NOTE } from "@/features/session/touch/files/look"
import { useI18n } from "@/platform/i18n/i18n"

/** The phone's graph in words; `open` gives the id of the tapped channel, or of the creature a link starts from. */
const props = defineProps({ graph: { type: Object, required: true } })
defineEmits(["open"])

const LINE = "kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2.5 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800"

const { t } = useI18n()
const channels = computed(() => props.graph.rows.filter((row) => row.kind === "channel"))
const links = (kind) => props.graph.rows.filter((row) => row.kind === kind)
const nameAt = (col) => props.graph.columns[col].creature.name

function said(row, way) {
  const names = row.cells.filter((cell) => cell[way]).map((cell) => nameAt(cell.col))
  if (!names.length) return t(way === "send" ? "touch.graph.nobodySends" : "touch.graph.nobodyListens")
  return t(way === "send" ? "touch.graph.whoSends" : "touch.graph.whoListens", { names: names.join(", ") })
}
</script>
