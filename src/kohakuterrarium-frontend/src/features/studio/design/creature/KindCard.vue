<template>
  <div class="st-kind" :data-test="`design-kind-${kind.id}`">
    <h4 class="flex items-center gap-2 kt-text-body font-semibold"><span :class="kind.icon" class="st-mute shrink-0" aria-hidden="true" />{{ t(`design.${kind.id}.title`) }}</h4>
    <p class="st-mute kt-text-caption">{{ t(`design.${kind.id}.why`) }}</p>
    <ul>
      <li v-for="row in rows" :key="`${row.kind}:${row.name}`" :class="{ 'is-fresh': units.changed.value.has(`${row.kind}:${row.name}`) }">
        <button type="button" :data-test="`design-part-${row.name}`" @click="$emit('open', row)">
          <span class="block kt-text-body font-medium font-mono [overflow-wrap:anywhere]">{{ row.name }}</span>
          <span v-if="row.gone" class="flex items-center gap-1 kt-text-caption text-coral" :data-test="`design-gone-${row.name}`"><span class="i-carbon-warning shrink-0" aria-hidden="true" />{{ t("part.gone") }}</span>
          <span v-else class="block st-mute kt-text-caption line-clamp-2 [overflow-wrap:anywhere]"
            ><em v-if="row.own" class="not-italic text-[var(--kg-ink-taaffeite)]">{{ t("raise.does.own") }}・</em>{{ row.about || t("part.unsaid") }}<span v-if="!row.about && maySay(row)" class="st-link">{{ t("part.unsaid.write") }}</span></span
          >
        </button>
      </li>
    </ul>
    <button type="button" class="st-more kt-text-body" :aria-expanded="shelf" :data-control="`studio.add:${kind.id}`" :data-test="`design-add-${kind.id}`" @click="$emit('shelf')"><span :class="shelf ? 'i-carbon-close' : 'i-carbon-add'" class="shrink-0" aria-hidden="true" />{{ t(shelf ? "design.done" : `design.${kind.id}.add`) }}</button>
  </div>
</template>

<script setup>
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** The parts of one kind, each a button that opens it. */
defineProps({
  /** One of `KINDS`. */
  kind: { type: Object, required: true },
  /** As `madeOf` gives them. */
  rows: { type: Array, required: true },
  /** Whether the shelf of this kind is open. */
  shelf: { type: Boolean, default: false },
})
defineEmits(["open", "shelf"])

const { t } = useI18n()
const { units } = useDesign()

/** The words of what a package brings are not changed here. */
const maySay = (row) => row.own || (row.kind === "subagents" && !!row.entry)
</script>
