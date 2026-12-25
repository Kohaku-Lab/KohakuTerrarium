<template>
  <section class="st-part" data-test="design-both">
    <PartHead icon="i-carbon-compare" :title="t('design.both.title')">
      <button v-if="compared" type="button" class="ml-auto st-link kt-text-caption kt-tap-around" :disabled="busy" data-test="design-both-end" @click="raised.endComparison()">{{ t("design.done") }}</button>
    </PartHead>
    <template v-if="!compared">
      <p class="st-mute kt-text-body mb-3">{{ t("design.both.about") }}</p>
      <form class="flex flex-wrap items-center gap-2.5" @submit.prevent="ask">
        <KInput v-model="text" class="!w-auto flex-[1_1_240px]" :placeholder="t('design.both.what')" data-test="design-both-text" />
        <button type="submit" class="st-do kt-text-body" :disabled="busy || !text.trim()" data-test="design-both-ask"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-play'" aria-hidden="true" />{{ t("design.both.ask") }}</button>
      </form>
    </template>
    <div v-else class="st-both">
      <div v-for="(side, at) in compared.sides" :key="side.session_id || at" class="kt-v2-card overflow-hidden flex flex-col" :data-test="`design-both-${at ? 'with' : 'without'}`">
        <p class="kt-v2-line border-b px-4 py-2 kt-text-caption font-semibold">{{ t(at ? "design.both.with" : "design.both.without") }}</p>
        <div class="st-answer"><CompareAnswers v-if="side.session_id" :session-id="side.session_id" :column="1" /></div>
      </div>
    </div>
    <p v-if="raised.errors.trial" class="kt-text-caption text-coral mt-2 [overflow-wrap:anywhere]" role="alert">{{ raised.errors.trial }}</p>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import KInput from "@/design/form/KInput.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import CompareAnswers from "@/features/studio/raise/compare/CompareAnswers.vue"
import { useBoth } from "@/features/studio/raise/compare/useBoth"
import { raiseAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks the creature, by itself also when it is in a team, the same once without the plugin and once with it, and shows both answers beside each other. */
const props = defineProps({
  name: { type: String, required: true },
  /** Writes what was changed on the page; whether that worked. */
  settled: { type: Function, required: true },
})

const { t } = useI18n()
const { creature, name: folder, raised: whole } = useDesign()
const raised = useBoth({ raised: whole, member: () => (folder().member ? creature.name : "") })

const busy = computed(() => raised.busy.value)
/** Only a comparison about this plugin belongs here. */
const compared = computed(() => {
  const found = raised.state.value?.compared
  return found?.without === props.name ? found : null
})

const text = ref("")
onMounted(async () => {
  const past = await raiseAPI.generations(folder()).catch(() => null)
  // What it was asked last is what one wants to know of it.
  text.value ||= past?.said?.at(-1) || ""
})

async function ask() {
  const said = text.value.trim()
  if (!(await props.settled())) return
  await raised.compare("", "", props.name)
  if (!raised.errors.trial) await raised.sayToBoth([said])
}
</script>

<style scoped>
.st-answer {
  min-height: 5rem;
  max-height: 26rem;
  overflow-y: auto;
}
</style>
