<template>
  <section class="st-part" :class="{ 'is-changed': units.parts.value.length }" data-control="studio.made" data-test="design-made">
    <header>
      <span class="i-carbon-tools st-mute" aria-hidden="true" />
      <h3 class="kt-text-emphasis font-semibold">{{ t("design.made.title") }}</h3>
      <PartTag v-if="units.parts.value.length" class="ml-auto" :ids="units.parts.value" />
      <span v-else class="st-mute kt-text-caption truncate">{{ t("design.made.hint") }}</span>
    </header>
    <div class="st-kinds">
      <template v-for="kind in KINDS" :key="kind.id">
        <KindCard :kind="kind" :rows="made[kind.id]" :shelf="shelf === kind.id" @open="open" @shelf="shelf = shelf === kind.id ? '' : kind.id" />
        <PartShelf v-if="shelf === kind.id" :key="`shelf-${kind.id}`" :kind="kind" @open="open" />
      </template>
    </div>
  </section>
</template>

<script setup>
import { ref } from "vue"

import PartTag from "@/features/studio/design/changes/PartTag.vue"
import KindCard from "@/features/studio/design/creature/KindCard.vue"
import { KINDS } from "@/features/studio/design/kinds"
import PartShelf from "@/features/studio/design/shelf/PartShelf.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** What the creature is made of, by kind, and the shelf of one kind with what there is already. */
const { t } = useI18n()
const { made, open, units } = useDesign()
const shelf = ref("")
</script>
