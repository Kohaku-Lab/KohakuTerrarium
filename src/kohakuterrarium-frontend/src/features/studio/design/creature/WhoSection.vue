<template>
  <section class="st-part" :class="{ 'is-changed': changed }" data-control="studio.who" data-test="design-who">
    <header>
      <span class="i-carbon-user-avatar st-mute" aria-hidden="true" />
      <h3 class="kt-text-emphasis font-semibold">{{ t("raise.part.who") }}</h3>
      <PartTag v-if="changed" class="ml-auto" :ids="['who']" />
    </header>
    <PlaceText :model-value="text" :before="changed ? before : null" :its="its" :label="t('design.who.label')" :placeholder="t('design.who.empty')" data-test="design-who-text" @update:model-value="write" />
    <p v-if="base" class="st-mute kt-text-caption mt-1">{{ t("raise.descends", { name: base }) }}</p>
  </section>
</template>

<script setup>
import { computed } from "vue"

import PartTag from "@/features/studio/design/changes/PartTag.vue"
import PlaceText from "@/features/studio/design/text/PlaceText.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { baseName } from "@/features/studio/raise/anatomy/baseName"
import { useI18n } from "@/platform/i18n/i18n"

/** What the creature is told of itself, written where it stands. */
const { t } = useI18n()
const { creature, units } = useDesign()

/** What a new creature starts with stands there as if nothing was written yet. */
const starts = computed(() => creature.effective?.unwritten_prompt || null)
const written = (said) => (starts.value !== null && said.trim() === starts.value.trim() ? "" : said)
const promptOf = ({ config, prompts }) => written(prompts?.[config.system_prompt_file] ?? config.system_prompt ?? "")
const text = computed(() => written(creature.systemPromptText))
const changed = computed(() => units.changed.value.has("who"))
const before = computed(() => (units.before.value ? promptOf(units.before.value) : null))
const its = computed(() => (units.its.value ? promptOf(units.its.value) : null))
const base = computed(() => baseName(creature.config.base_config))

function write(said) {
  const file = creature.config.system_prompt_file
  if (file) creature.setPromptFile(file, said)
  else creature.patch("system_prompt", said)
}
</script>
