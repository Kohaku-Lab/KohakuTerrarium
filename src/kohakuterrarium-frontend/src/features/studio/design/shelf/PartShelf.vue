<template>
  <div ref="shelf" class="st-shelf" data-test="design-shelf">
    <div class="flex flex-wrap items-center gap-x-3.5 gap-y-2.5 mb-2">
      <label class="st-find"><span class="i-carbon-search shrink-0" aria-hidden="true" /><input v-model="search" class="kt-text-body" type="text" autocomplete="off" :placeholder="t(`design.${kind.id}.find`)" data-test="design-shelf-search" /></label>
      <div v-if="sources.length > 1" class="flex flex-wrap gap-1" role="group" :aria-label="t('design.shelf.from')">
        <button v-for="one in ['', ...sources]" :key="one" type="button" class="st-from kt-text-caption" :aria-pressed="from === one" @click="from = one">{{ one || t("design.shelf.all") }}</button>
      </div>
    </div>
    <ul class="st-picks">
      <li v-for="row in shown" :key="`${row.from}:${row.name}`">
        <button type="button" class="st-pick" :aria-pressed="row.on" :disabled="row.fixed || busy === row.name" :title="row.why || (row.fixed ? t('design.shelf.inherited') : '')" :data-control="`studio.put:${row.name}`" :data-test="`design-put-${row.name}`" @click="row.toggle">
          <span class="kt-text-body font-medium font-mono [overflow-wrap:anywhere]">{{ row.name }}</span>
          <span class="st-mute kt-text-caption line-clamp-2">{{ row.about || t("part.unsaid") }}</span>
          <span class="st-source st-mute kt-text-caption truncate">{{ row.from }}</span>
          <span class="st-cost st-mute kt-text-caption text-right">{{ row.tokens === null ? "" : t("design.shelf.cost", { size: thousands(row.tokens) }) }}</span>
          <span class="st-put kt-text-caption" :class="{ 'is-on': row.on }"><span v-if="row.on" class="i-carbon-checkmark" aria-hidden="true" />{{ t(row.on ? "design.shelf.in" : "design.shelf.put") }}</span>
        </button>
      </li>
      <li v-if="!shown.length" class="st-mute kt-text-body py-3">{{ t(`design.${kind.id}.none`) }}</li>
    </ul>

    <WriteOwn v-if="making === 'write'" class="mt-3" :kind="kind" @close="making = ''" @made="$emit('open', $event)" />
    <AddServer v-else-if="making === 'server'" class="mt-3" @close="making = ''" @made="$emit('open', $event)" />
    <div v-else class="flex flex-wrap items-center gap-2.5 mt-3">
      <span class="st-mute kt-text-caption">{{ t("design.shelf.else") }}</span>
      <button type="button" class="st-do kt-text-caption" data-test="design-ask-keeper" @click="tell(t(`design.${kind.id}.tell`))"><span class="i-carbon-chat" aria-hidden="true" />{{ t("design.shelf.ask") }}</button>
      <button type="button" class="st-do kt-text-caption" data-test="design-write-own" @click="making = 'write'"><span class="i-carbon-code" aria-hidden="true" />{{ t("design.shelf.write") }}</button>
      <button v-if="kind.id === 'tools'" type="button" class="st-do kt-text-caption" data-test="design-add-server" @click="making = 'server'"><span class="i-carbon-network-4" aria-hidden="true" />{{ t("design.shelf.server") }}</button>
      <button v-else type="button" class="st-do kt-text-caption" data-test="design-library" @click="openLibrary"><span class="i-carbon-catalog" aria-hidden="true" />{{ t("design.shelf.library") }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import AddServer from "@/features/studio/design/shelf/AddServer.vue"
import { useShelf } from "@/features/studio/design/shelf/useShelf"
import WriteOwn from "@/features/studio/design/shelf/WriteOwn.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"
import { setAppMode } from "@/state/tabs/useAppMode"
import { useTabsStore } from "@/state/tabs/tabs"

/** What there is already of one kind, each with a button that gives it to the creature or takes it away, and the ways to something new. */
const props = defineProps({
  /** One of `KINDS`. */
  kind: { type: Object, required: true },
})
defineEmits(["open"])

const { t } = useI18n()
const { tell } = useDesign()
const tabs = useTabsStore()
const { rows, busy } = useShelf(props.kind)

const shelf = ref(null)
onMounted(() => shelf.value.scrollIntoView?.({ block: "nearest", behavior: "smooth" }))

const search = ref("")
const from = ref("")
/** "write", "server" or "". */
const making = ref("")
watch(making, (what) => what && shelf.value.lastElementChild.scrollIntoView?.({ block: "nearest", behavior: "smooth" }), { flush: "post" })

const sources = computed(() => [...new Set(rows.value.map((one) => one.from))])
const shown = computed(() => {
  const wanted = search.value.trim().toLowerCase()
  const fits = (one) => !wanted || `${one.name} ${one.about}`.toLowerCase().includes(wanted)
  return rows.value.filter((one) => (!from.value || one.from === from.value) && fits(one))
})

const thousands = (tokens) => `${Math.max(tokens / 1000, 0.1).toFixed(1)}K`

function openLibrary() {
  setAppMode("terrarium")
  tabs.openTab({ kind: "catalog", id: "catalog" })
}
</script>
