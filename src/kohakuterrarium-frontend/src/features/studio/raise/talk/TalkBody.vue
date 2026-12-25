<template>
  <section class="h-full min-h-0 flex flex-col" :data-test="`raise-talk-${kind}`">
    <div v-if="kind === 'trial' && here?.fault" class="shrink-0 px-4 py-2 flex items-start gap-2 bg-coral/10 kt-text-caption" role="alert" data-test="raise-fault">
      <span class="i-carbon-warning text-coral shrink-0 mt-0.5" />
      <span class="flex-1 min-w-0 [overflow-wrap:anywhere] text-warm-700 dark:text-warm-200">{{ t("raise.talk.fault") }} {{ here.fault }}</span>
      <button type="button" class="kt-tap-around shrink-0 text-iolite dark:text-iolite-light hover:underline" data-test="raise-mend" @click="raised.askKeeper(t('raise.talk.mendText', { fault: here.fault }))">{{ t("raise.talk.mend") }}</button>
    </div>
    <NeedsBand :needs="raised.state.value?.needs" :give="raised.give" />
    <p v-if="error && here?.session_id" class="shrink-0 px-4 py-2 kt-text-caption text-coral [overflow-wrap:anywhere]" role="alert">{{ error }}</p>
    <div class="flex-1 min-h-0" @focusin="kind === 'trial' && raised.beforeTrying()">
      <RaiseChat v-if="here?.session_id" :key="here.session_id" :session-id="here.session_id" :revision="here.revision || ''" :mendable="kind === 'trial'" @mend="(notes) => raised.askKeeper(t('raise.talk.mendNotes', { notes }))" />
      <RaiseStart v-else-if="here" :title="text('title')" :hint="(kind === 'trial' && creature.config.description) || text('hint')" :placeholder="text('placeholder')" :busy="busy" :earlier="here.exists" :error="error" @send="begin" />
    </div>
  </section>
</template>

<script setup>
import { computed, watch } from "vue"

import NeedsBand from "@/features/studio/raise/needs/NeedsBand.vue"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useI18n } from "@/platform/i18n/i18n"

import RaiseChat from "./RaiseChat.vue"
import RaiseStart from "./RaiseStart.vue"

/** One of the two conversations of a creature: the box that begins it, or the chat. */
const props = defineProps({
  /** "trial" (with the creature) or "keeper" (with the one that builds it). */
  kind: { type: String, required: true },
  /** Of `useRaised`. */
  raised: { type: Object, required: true },
})

const { t } = useI18n()
const creature = useStudioCreatureStore()

const here = computed(() => props.raised.state.value?.[props.kind])
const busy = computed(() => props.raised.busy.value)
const error = computed(() => props.raised.errors[props.kind])
const text = (part) => t(`raise.talk.${props.kind}.${part}`, { name: props.raised.title.value })

const begin = (said) => props.raised.open(props.kind, said.trim())

// A conversation there is comes back by itself.
watch(
  () => here.value?.exists && !here.value.session_id,
  (asleep) => void (asleep && !busy.value && !error.value && begin("")),
  { immediate: true, flush: "post" },
)
</script>
