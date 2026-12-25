<template>
  <div>
    <section ref="stage" class="st-stage" :aria-label="row.name">
      <StageLines :stage="stage" :measure="measure" :of="JSON.stringify([stops, more])" />
      <div class="st-course st-in">
        <div class="st-it"><PartTile icon="i-carbon-plug" :name="row.name" :about="row.about || firstSaid(about)" :write="write" /></div>
        <ol class="st-stops">
          <li v-for="one in stops" :key="one.id" class="st-stop kt-text-caption" :class="{ 'is-here': one.here }" :data-stop="one.id" :data-here="one.here || undefined">{{ t(`design.stop.${one.id}`) }}</li>
        </ol>
        <p v-if="more" class="st-mute kt-text-caption mt-4" data-test="design-plugin-brings">{{ more }}</p>
      </div>
    </section>
    <div class="st-body">
      <div class="st-pair">
        <section ref="field" class="st-part" data-test="design-plugin-does">
          <PartHead icon="i-carbon-plug" :title="t('design.plugin.does')" />
          <WrittenText :model-value="about" :readonly="!mayWrite" :label="t('design.plugin.does')" :placeholder="t('part.unsaid')" :write="(description) => at.write({ form: { description } })" />
        </section>
        <PartSettings kind="plugin" :row="row" :options="part?.options" />
      </div>
      <WithWithout :name="row.name" :settled="at.settled" />
      <PartCode :row="row" :at="at"
        ><template #changed><slot name="changed" /></template
      ></PartCode>
      <slot name="users" />
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { firstSaid } from "@/features/studio/common/firstSaid"
import PartCode from "@/features/studio/design/part/written/PartCode.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import PartSettings from "@/features/studio/design/part/PartSettings.vue"
import { besides, stopsOf } from "@/features/studio/design/part/stops"
import { useSaying } from "@/features/studio/design/part/written/useSaying"
import WithWithout from "@/features/studio/design/part/WithWithout.vue"
import WrittenText from "@/features/studio/design/part/written/WrittenText.vue"
import PartTile from "@/features/studio/design/stage/PartTile.vue"
import StageLines from "@/features/studio/design/stage/StageLines.vue"
import { courseLines } from "@/features/studio/design/stage/ways"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"

/** A plugin: where in a turn it steps in, what it does, its settings, and the same question with and without it. */
const props = defineProps({
  row: { type: Object, required: true },
  /** Of `usePart`. */
  at: { type: Object, required: true },
})

/** As in design.css, where the stops come to stand under each other. */
const STACKED = 700

const { t } = useI18n()
const { find } = useDesign()
const stage = ref(null)

const part = computed(() => props.at.part.value)
const mayWrite = computed(() => part.value?.module?.mode === "simple")
/** What is not of this project is told in the language of the page. */
const about = computed(() => (part.value?.module ? part.value.description : find("plugins", props.row.name)?.description || part.value?.description || props.row.about) || "")
const { field, write } = useSaying({ name: props.row.name, mayWrite: () => mayWrite.value, inCode: () => !!part.value?.module })
const stops = computed(() => stopsOf(part.value || {}))
/** What it gives the creature beside its turns. */
const more = computed(() => {
  const brings = besides(part.value?.brings).map((one) => t(`part.brings.${one}`))
  return brings.length ? t("part.plugin.brings", { what: listText(brings) }) : ""
})

function measure(boxOf, el) {
  const found = [...el.querySelectorAll("[data-stop]")].map((one) => boxOf(one, { id: one.dataset.stop, here: one.classList.contains("is-here") }))
  return courseLines({ it: boxOf(el.querySelector(".st-it")), stops: found, stacked: el.clientWidth <= STACKED })
}
</script>
