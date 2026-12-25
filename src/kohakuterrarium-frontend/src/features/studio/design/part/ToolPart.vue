<template>
  <div>
    <LifeStage :label="row.name" :ins-title="t('design.tool.gets')" :outs-title="t('design.tool.gives')" :of="of">
      <template v-if="part?.module" #ins-more>
        <button type="button" class="st-plus" :title="t('part.tool.add')" :aria-label="t('part.tool.add')" data-test="design-tool-add" @click="tell(t('part.tool.tell', { name: row.name }))"><span class="i-carbon-add kt-text-emphasis" /></button>
      </template>
      <template #ins>
        <li v-for="one in shown" :key="one.name"><StagePort code icon="i-carbon-parameter" :name="one.name" :about="aboutOf(one)" :on="running" :data-test="`design-arg-${one.name}`" @click="once?.focus(one.name)" /></li>
        <li v-if="rest">
          <button type="button" class="st-more kt-text-caption justify-center" data-test="design-args-all" @click="all = true">{{ t("part.tool.more", { n: rest }) }}</button>
        </li>
        <li v-if="part && !params.length"><StagePort still icon="i-carbon-subtract" :name="t(part.gets ? 'design.tool.nothing' : 'part.tool.unknown')" :on="running" /></li>
      </template>
      <PartTile icon="i-carbon-tools" :name="row.name" :about="row.about || firstSaid(when)" :write="write" />
      <template #outs>
        <li><StagePort still :icon="back.icon" :name="back.name" :about="back.about" :on="!!result && result.ok" :wrong="!!result && !result.ok" /></li>
      </template>
    </LifeStage>
    <div class="st-body">
      <div class="st-pair">
        <section ref="field" class="st-part" data-test="design-tool-when">
          <PartHead icon="i-carbon-idea" :title="t('design.tool.when')" />
          <WrittenText :model-value="when" :label="t('design.tool.when')" :placeholder="t('part.unsaid')" :readonly="!mayWrite" :write="(description) => at.write({ form: { description } })" data-test="design-tool-when-text" />
        </section>
        <section class="st-part" data-test="design-tool-once">
          <PartHead icon="i-carbon-play" :title="t('design.tool.once')" />
          <TryOnce v-if="part" ref="once" :name="row.name" :params="part.gets" :code="at.source.value" :settled="at.settled" @running="running = $event" @result="result = $event" />
        </section>
      </div>
      <PartSettings kind="tool" :row="row" />
      <PartCode :row="row" :at="at"
        ><template #changed><slot name="changed" /></template
      ></PartCode>
      <slot name="users" />
    </div>
  </div>
</template>

<script setup>
import { computed, ref, shallowRef } from "vue"

import { firstSaid } from "@/features/studio/common/firstSaid"
import PartCode from "@/features/studio/design/part/written/PartCode.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import PartSettings from "@/features/studio/design/part/PartSettings.vue"
import TryOnce from "@/features/studio/design/part/TryOnce.vue"
import { useSaying } from "@/features/studio/design/part/written/useSaying"
import WrittenText from "@/features/studio/design/part/written/WrittenText.vue"
import LifeStage from "@/features/studio/design/stage/LifeStage.vue"
import PartTile from "@/features/studio/design/stage/PartTile.vue"
import StagePort from "@/features/studio/design/stage/StagePort.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** A tool: what it gets and gives back, when it is used, one call of it, and its code. */
const props = defineProps({
  row: { type: Object, required: true },
  /** Of `usePart`. */
  at: { type: Object, required: true },
})

/** So many of what it gets are shown at first. */
const FEW = 5

const { t } = useI18n()
const { find, tell } = useDesign()

const running = ref(false)
const result = shallowRef(null)
const once = ref(null)
const all = ref(false)

const part = computed(() => props.at.part.value)
const params = computed(() => part.value?.gets || [])
const shown = computed(() => (all.value || params.value.length <= FEW + 1 ? params.value : params.value.slice(0, FEW)))
const rest = computed(() => params.value.length - shown.value.length)
const aboutOf = (one) => one.description || (one.required ? "" : t("part.tool.may"))

const mayWrite = computed(() => part.value?.module?.mode === "simple")
/** What is not of this project is told in the language of the page. */
const when = computed(() => (part.value?.module ? part.value.description : find("tools", props.row.name)?.description || part.value?.description) || "")

const { field, write } = useSaying({ name: props.row.name, mayWrite: () => mayWrite.value, inCode: () => !!part.value?.module })

const back = computed(() => {
  const text = result.value && (result.value.error || result.value.output || "").trim()
  if (!text) return { icon: "i-carbon-checkmark-outline", name: t("design.tool.result"), about: t("design.tool.resultAbout") }
  const [first, second = ""] = text.split("\n")
  return { icon: result.value.ok ? "i-carbon-checkmark-outline" : "i-carbon-warning", name: first, about: second }
})
const of = computed(() => JSON.stringify([shown.value, running.value, back.value, props.row.about]))
</script>
