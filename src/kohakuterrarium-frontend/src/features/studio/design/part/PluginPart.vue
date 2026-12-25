<template>
  <div>
    <section ref="stage" class="st-stage" :aria-label="row.name">
      <StageLines :stage="stage" :measure="measure" :of="JSON.stringify(stops)" />
      <div class="st-course st-in">
        <div class="st-it"><PartTile icon="i-carbon-plug" :name="row.name" :about="row.about" /></div>
        <ol class="st-stops">
          <li v-for="one in stops" :key="one.id" class="st-stop kt-text-caption" :class="{ 'is-here': one.here }" :data-stop="one.id">{{ t(`design.stop.${one.id}`) }}</li>
        </ol>
      </div>
    </section>
    <div class="st-body">
      <div class="st-pair">
        <section class="st-part">
          <PartHead icon="i-carbon-plug" :title="t('design.plugin.does')" />
          <PlaceText :model-value="about" readonly :label="t('design.plugin.does')" />
        </section>
        <PartSettings kind="plugin" :row="row" />
      </div>
      <WithWithout :name="row.name" />
      <PartCode ref="code" :row="row"
        ><template #changed><slot name="changed" /></template
      ></PartCode>
      <slot name="users" />
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import PartCode from "@/features/studio/design/part/code/PartCode.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import PartSettings from "@/features/studio/design/part/PartSettings.vue"
import { hooksIn, stopsOf } from "@/features/studio/design/part/stops"
import WithWithout from "@/features/studio/design/part/WithWithout.vue"
import PartTile from "@/features/studio/design/stage/PartTile.vue"
import StageLines from "@/features/studio/design/stage/StageLines.vue"
import { courseLines } from "@/features/studio/design/stage/ways"
import PlaceText from "@/features/studio/design/text/PlaceText.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** A plugin: where in a turn it steps in, what it does, its settings, and the same question with and without it. */
const props = defineProps({ row: { type: Object, required: true } })

/** As in design.css, where the stops come to stand under each other. */
const STACKED = 700

const { t } = useI18n()
const { find } = useDesign()
const stage = ref(null)
const code = ref(null)

const known = computed(() => find("plugins", props.row.name))
const about = computed(() => known.value?.description || props.row.about || docOf(code.value?.source) || t("design.plugin.unsaid"))
const stops = computed(() => stopsOf(known.value?.hooks || hooksIn(code.value?.source)))
const docOf = (source) => /^\s*class\s[^\n]*:\s*\n\s+"""([\s\S]*?)"""/m.exec(source || "")?.[1].trim() || ""

function measure(boxOf, el) {
  const found = [...el.querySelectorAll("[data-stop]")].map((one) => boxOf(one, { id: one.dataset.stop, here: one.classList.contains("is-here") }))
  return courseLines({ it: boxOf(el.querySelector(".st-it")), stops: found, stacked: el.clientWidth <= STACKED })
}
</script>
