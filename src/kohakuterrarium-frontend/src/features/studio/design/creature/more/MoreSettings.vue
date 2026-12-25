<template>
  <details class="st-part" data-test="design-more" @toggle="opened = $event.target.open">
    <FoldSummary class="!items-start [&>.fold-mark]:mt-1" data-control="studio.more">
      <span class="kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100">{{ t("more.title") }}</span>
      <span v-show="!opened" class="ml-3 tight:ml-0 tight:block tight:mt-1 st-mute kt-text-caption [overflow-wrap:anywhere]" data-test="design-more-said">{{ different || t("more.usual") }}</span>
    </FoldSummary>
    <div v-if="opened" class="pt-5 flex flex-col gap-8">
      <section v-for="group in groups" :key="group.id" :data-test="`design-more-${group.id}`">
        <h4 class="kt-text-body font-semibold mb-4">{{ t(`more.${group.id}`) }}</h4>
        <div class="st-more-grid">
          <OptionField v-for="one in group.specs" :key="one.key" :class="{ 'is-whole': one.kind === 'model' }" :spec="one" :model-value="valueOf(config, one)" @change="put(one, $event)">
            <ModelChoice v-if="one.kind === 'model'" :value="valueOf(config, one) || ''" :options="models" :save="(model) => (put(one, model || undefined), model)" :label="one.label" />
          </OptionField>
        </div>
      </section>
    </div>
  </details>
</template>

<script setup>
import { computed, ref, shallowRef, watch } from "vue"

import FoldSummary from "@/design/FoldSummary.vue"
import ModelChoice from "@/features/models/choice/ModelChoice.vue"
import OptionField from "@/features/studio/common/options/OptionField.vue"
import { differs, moreSpecs, putValue, valueOf } from "@/features/studio/design/creature/more/moreSpecs"
import { useDesign } from "@/features/studio/design/useDesign"
import { catalogAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"

/** What is seldom changed of a creature, behind one line that says what of it is not as usual. */
const { t } = useI18n()
const { creature, effective } = useDesign()

const opened = ref(false)
const presets = shallowRef(null)
watch(opened, async (now) => {
  // Without them the name of a model is typed.
  if (now && !presets.value) presets.value = await catalogAPI.embeddingPresets().catch(() => null)
})

const config = computed(() => creature.config)
const groups = computed(() => moreSpecs({ config: config.value, compacts: effective.value.compacts, presets: presets.value, t }))
const models = computed(() => [
  { value: "", label: t("compactModel.asInSettings") },
  { value: "inherit", label: t("compactModel.own") },
])
const put = (spec, value) => putValue(config.value, spec, value, creature.patch)

function saidOf(spec) {
  const value = valueOf(config.value, spec)
  if (spec.kind === "switch") return t(value ? "more.enabled.on" : "more.enabled.off")
  const named = [...(spec.choices || []), ...(spec.kind === "model" ? models.value : [])].find((one) => one.value === value)
  return t("more.one", { what: spec.short, value: named?.label ?? value })
}
const different = computed(() =>
  groups.value
    .flatMap((group) => group.specs)
    .filter((spec) => differs(config.value, spec))
    .map(saidOf)
    .join(" · "),
)
</script>

<style scoped>
.st-more-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr));
  gap: 22px 32px;
}
.is-whole {
  grid-column: 1 / -1;
}
</style>
