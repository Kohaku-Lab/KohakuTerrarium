<template>
  <div>
    <LifeStage :label="row.name" :ins-title="t('design.subagent.gets')" :outs-title="t('design.subagent.gives')" :of="row.about">
      <template #ins>
        <li><StagePort still icon="i-carbon-chat" :name="t('design.subagent.task')" :about="t('design.subagent.taskAbout')" /></li>
      </template>
      <PartTile icon="i-carbon-bee-bat" :name="row.name" :about="row.about || firstSaid(part?.description)" :write="write" />
      <template #outs>
        <li><StagePort still icon="i-carbon-checkmark-outline" :name="t('design.subagent.result')" :about="t('design.subagent.resultAbout')" /></li>
      </template>
    </LifeStage>
    <div v-if="part" class="st-body">
      <div class="st-pair">
        <section class="st-part" data-test="design-subagent-who">
          <PartHead icon="i-carbon-user-avatar" :title="t('raise.part.who')"><slot v-if="!part.module" name="changed" /></PartHead>
          <div :class="{ 'is-folded': folded }" @focusin="open = true">
            <WrittenText v-if="inFile" :model-value="part.prompt" :label="t('raise.part.who')" :placeholder="t('design.who.empty')" :write="writePrompt" />
            <PlaceText v-else :model-value="prompt" :readonly="inCode" :label="t('raise.part.who')" :placeholder="t('design.who.empty')" @update:model-value="at.say({ system_prompt: $event })" @leave="unsay('system_prompt')" />
          </div>
          <button v-if="folded" type="button" class="st-link kt-tap-around kt-text-caption mt-1" data-test="design-subagent-whole" @click="open = true">{{ t("part.whole") }}</button>
        </section>
        <div>
          <section ref="field" class="st-part" data-test="design-subagent-when">
            <PartHead icon="i-carbon-idea" :title="t('part.subagent.when')" />
            <WrittenText v-if="simple" :model-value="part.description" :label="t('part.subagent.when')" :placeholder="t('part.unsaid')" :write="(description) => at.write({ form: { description } })" />
            <PlaceText v-else :model-value="when" :readonly="inCode" :label="t('part.subagent.when')" :placeholder="t('part.unsaid')" @update:model-value="at.say({ description: $event })" @leave="unsay('description')" />
          </section>
          <section class="st-part" data-test="design-subagent-tools">
            <PartHead icon="i-carbon-tools" :title="t('design.subagent.tools')">
              <button v-if="!inCode" type="button" class="st-plus" :title="t('design.tools.add')" :aria-label="t('design.tools.add')" :aria-expanded="adding" data-test="design-subagent-add" @click="adding = !adding"><span :class="adding ? 'i-carbon-close' : 'i-carbon-add'" class="kt-text-emphasis" /></button>
            </PartHead>
            <ToolPick v-if="adding" class="mb-3" :taken="tools" @pick="sayTools([...tools, $event])" />
            <p v-if="!tools.length" class="st-mute kt-text-body">{{ t("design.subagent.noTools") }}</p>
            <ul v-else class="flex flex-wrap gap-1.5">
              <li v-for="name in tools" :key="name" class="kt-v2-line h-8 pl-2.5 flex items-center border rounded-lg bg-[var(--v2-card)] kt-text-code font-mono" :class="{ 'pr-2.5': inCode }" :data-test="`design-subagent-tool-${name}`">
                {{ name }}
                <button v-if="!inCode" type="button" class="kt-tap-around w-7 h-full grid place-items-center st-mute hover:text-coral" :title="t('design.users.remove', { name: row.name })" :aria-label="`${name}: ${t('design.users.remove', { name: row.name })}`" @click="sayTools(tools.filter((one) => one !== name))"><span class="i-carbon-close" aria-hidden="true" /></button>
              </li>
            </ul>
          </section>
          <section class="st-part" data-test="design-subagent-mind">
            <PartHead icon="i-carbon-chip" :title="t('design.subagent.mind')" />
            <ModelField :config="{ model: model }" :standard="standard" @patch="patchModel" />
          </section>
        </div>
      </div>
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
import ModelField from "@/features/studio/creature/main/ModelField.vue"
import PartCode from "@/features/studio/design/part/written/PartCode.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import ToolPick from "@/features/studio/design/part/ToolPick.vue"
import { useSaying } from "@/features/studio/design/part/written/useSaying"
import WrittenText from "@/features/studio/design/part/written/WrittenText.vue"
import LifeStage from "@/features/studio/design/stage/LifeStage.vue"
import PartTile from "@/features/studio/design/stage/PartTile.vue"
import StagePort from "@/features/studio/design/stage/StagePort.vue"
import PlaceText from "@/features/studio/design/text/PlaceText.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** A sub-agent: what it is asked and brings back, who it is, when it is sent, its tools and its model. */
const props = defineProps({
  row: { type: Object, required: true },
  /** Of `usePart`. */
  at: { type: Object, required: true },
})

/** The model that Settings gives to all sub-agents. */
const USUAL = "subagent-default"
const LONG = 900
const LINES = 16

const { t } = useI18n()
const { find } = useDesign()
const adding = ref(false)
const open = ref(false)

const part = computed(() => props.at.part.value)
const entry = computed(() => props.row.entry || {})
/** Its code is of this project and has a form, so what it says is written there. */
const simple = computed(() => part.value.module?.mode === "simple")
/** It says all of itself in code that only a person can change. */
const inCode = computed(() => part.value?.module?.mode === "raw")
const inFile = computed(() => simple.value || !!part.value.prompt_file)

const prompt = computed(() => (inFile.value || inCode.value ? null : entry.value.system_prompt) ?? part.value.prompt)
/** A long one shows its beginning, so that the rest of the page is near. */
const folded = computed(() => !open.value && (prompt.value.length > LONG || prompt.value.split("\n").length > LINES))
const when = computed(() => entry.value.description ?? find("subagents", props.row.name)?.description ?? part.value.description)
const tools = computed(() => (part.value.module ? part.value.tools : entry.value.tools || part.value.tools) || [])
const chosen = computed(() => (part.value.module ? part.value.model : entry.value.model || part.value.model) || "")
const model = computed(() => (chosen.value === USUAL ? "" : chosen.value))
const standard = computed(() => t(chosen.value === USUAL || part.value.model === USUAL ? "part.subagent.usual" : "design.subagent.sameMind"))

const { field, write } = useSaying({ name: props.row.name, mayWrite: () => !!part.value && !inCode.value, inCode: () => inCode.value })

/** One that was emptied is said by the sub-agent itself again. */
const unsay = (key) => entry.value[key] === "" && props.at.say({ [key]: undefined })
const writePrompt = (text) => props.at.write(part.value.prompt_file ? { prompt: text } : { form: { system_prompt: text } })
const sayTools = (names) => (simple.value ? props.at.write({ form: { tools: names } }) : props.at.say({ tools: names }))

/** The picker writes the model of a creature; a sub-agent has only its name. */
function patchModel(path, value) {
  if (path !== "controller.llm") return
  if (simple.value) void props.at.write({ form: { model: value || "" } })
  else props.at.say({ model: value })
}
</script>

<style scoped>
.is-folded {
  max-height: 24rem;
  overflow: hidden;
  mask-image: linear-gradient(#000 75%, transparent);
}
</style>
