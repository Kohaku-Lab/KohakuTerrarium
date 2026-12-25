<template>
  <div>
    <LifeStage :label="row.name" :ins-title="t('design.tool.gets')" :outs-title="t('design.tool.gives')" :of="of">
      <template #ins>
        <li v-for="one in params" :key="one.name"><StagePort still code icon="i-carbon-parameter" :name="one.name" :about="one.description" :on="running" /></li>
        <li v-if="told && !params.length"><StagePort still icon="i-carbon-subtract" :name="t('design.tool.nothing')" :on="running" /></li>
      </template>
      <PartTile icon="i-carbon-tools" :name="row.name" :about="row.about" />
      <template #outs>
        <li><StagePort still :icon="back.icon" :name="back.name" :about="back.about" :on="!!result && result.ok" :wrong="!!result && !result.ok" /></li>
      </template>
    </LifeStage>
    <div class="st-body">
      <p v-if="fault" class="kt-text-caption text-coral pt-4 [overflow-wrap:anywhere]" role="alert" data-test="design-tool-fault">{{ fault }}</p>
      <div class="st-pair">
        <section class="st-part" data-test="design-tool-when">
          <PartHead icon="i-carbon-idea" :title="t('design.tool.when')" />
          <PlaceText :model-value="when" :label="t('design.tool.when')" :readonly="!mayWrite" data-test="design-tool-when-text" @update:model-value="typed = $event" @leave="writeWhen" />
        </section>
        <section class="st-part" data-test="design-tool-once">
          <PartHead icon="i-carbon-play" :title="t('design.tool.once')" />
          <TryOnce :name="row.name" :params="params" :ready="!!told" :code="code?.source ?? null" @running="running = $event" @result="result = $event" />
        </section>
      </div>
      <PartSettings kind="tool" :row="row" />
      <PartCode ref="code" :row="row" @saved="look"
        ><template #changed><slot name="changed" /></template
      ></PartCode>
      <slot name="users" />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, shallowRef, watch } from "vue"

import { saidInCode } from "@/features/studio/design/part/code/saidInCode"
import PartCode from "@/features/studio/design/part/code/PartCode.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import PartSettings from "@/features/studio/design/part/PartSettings.vue"
import TryOnce from "@/features/studio/design/part/TryOnce.vue"
import LifeStage from "@/features/studio/design/stage/LifeStage.vue"
import PartTile from "@/features/studio/design/stage/PartTile.vue"
import StagePort from "@/features/studio/design/stage/StagePort.vue"
import PlaceText from "@/features/studio/design/text/PlaceText.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { raiseAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"

/** A tool: what it gets and gives back, when it is used, one call of it, and its code. */
const props = defineProps({ row: { type: Object, required: true } })

const { t } = useI18n()
const { find, name, raised } = useDesign()

/** `{description, params, fault}`, null until the creature on trial has answered. */
const told = shallowRef(null)
const failed = ref("")
const running = ref(false)
const result = shallowRef(null)
const code = ref(null)

async function look() {
  failed.value = ""
  try {
    told.value = await raiseAPI.tool(name(), props.row.name)
  } catch (err) {
    failed.value = err?.message || String(err)
  }
}
onMounted(look)
// The trial has taken other files.
watch(() => raised.state.value?.trial?.revision, look)

const params = computed(() => told.value?.params || [])
const fault = computed(() => failed.value || told.value?.fault || "")

const typed = ref(null)
const written = computed(() => (props.row.own ? told.value?.description : find("tools", props.row.name)?.description) || told.value?.description || "")
const when = computed(() => typed.value ?? written.value)
/** It stands in the code once, so that it can be written there. */
const mayWrite = computed(() => !!saidInCode(code.value?.source || "", written.value, ""))
async function writeWhen() {
  const said = typed.value
  if (said === null || said === written.value) return void (typed.value = null)
  const next = saidInCode(code.value.source, written.value, said.trim())
  if (next && (await code.value.write(next))) await look()
  typed.value = null
}

const back = computed(() => {
  const text = result.value && (result.value.error || result.value.output || "").trim()
  if (!text) return { icon: "i-carbon-checkmark-outline", name: t("design.tool.result"), about: t("design.tool.resultAbout") }
  const [first, second = ""] = text.split("\n")
  return { icon: result.value.ok ? "i-carbon-checkmark-outline" : "i-carbon-warning", name: first, about: second }
})
const of = computed(() => JSON.stringify([params.value.length, running.value, !!result.value, props.row.about]))
</script>
