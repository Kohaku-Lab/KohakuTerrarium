<template>
  <div class="px-3 py-2.5 flex flex-col gap-2" :data-test="`gem-chat-place-${place.address}`">
    <div class="flex items-center gap-2">
      <span class="flex-1 min-w-0 truncate kt-text-body font-medium text-warm-800 dark:text-warm-100"
        >{{ place.address }}<span v-if="place.where && place.where !== place.address" class="ml-1.5 font-normal" :class="HINT">{{ place.where }}</span></span
      >
      <button type="button" class="kt-tap-around w-7 h-7 shrink-0 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('gems.chat.forget', { place: place.address })" :title="t('gems.chat.forget', { place: place.address })" data-test="gem-chat-forget" @click="$emit('forget')"><span class="i-carbon-close" /></button>
    </div>
    <p v-if="place.problem" class="m-0 kt-text-body text-coral-shadow dark:text-coral-light break-words"><MarkedText :text="problemText(place.problem, app, locale)" /></p>
    <p v-if="place.waits" class="m-0 kt-text-body text-warm-700 dark:text-warm-200 break-words" data-test="gem-chat-waits">{{ t("gems.chat.waits", { count: place.waits.count }) }} <MarkedText v-if="!place.problem" :text="problemText(place.waits.why, app, locale)" /></p>
    <div class="flex flex-col gap-1.5" role="radiogroup" :aria-label="place.address">
      <ChoiceRow v-for="kind in ['mine', 'group']" :key="kind" :picked="place.kind === kind" :title="t(`gems.chat.${kind}`)" :data-test="`gem-chat-${kind}`" @pick="place.kind === kind || $emit('change', { kind })" />
    </div>
    <template v-if="place.kind === 'group'">
      <label class="flex items-center gap-2 cursor-pointer"
        ><span class="flex-1 kt-text-body text-warm-800 dark:text-warm-100">{{ t("gems.chat.everybody") }}</span
        ><el-switch :model-value="place.everybody" data-test="gem-chat-everybody" @change="$emit('change', { everybody: $event })"
      /></label>
      <div v-if="!place.everybody" class="flex flex-wrap items-center gap-1.5">
        <span :class="HINT">{{ t("gems.chat.heard") }}</span>
        <span v-for="(name, id) in place.people" :key="id" class="kt-v2-b kt-v2-edge h-7 pl-2.5 pr-1 rounded-full border flex items-center gap-0.5 kt-text-caption text-warm-800 dark:text-warm-100"
          >{{ name }}<button type="button" class="kt-tap-around w-5 h-5 flex items-center justify-center rounded-full text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('gems.chat.unhear', { name })" :data-test="`gem-chat-unhear-${id}`" @click="unhear(id)"><span class="i-carbon-close" /></button
        ></span>
      </div>
      <div v-if="!place.everybody && Object.keys(place.passers_by).length" class="flex flex-wrap items-center gap-1.5" data-test="gem-chat-unheard">
        <span class="w-full" :class="HINT">{{ t("gems.chat.unheard") }}</span>
        <button v-for="(name, id) in place.passers_by" :key="id" type="button" class="kt-tap-around kt-v2-b kt-v2-edge h-7 px-2.5 rounded-full border !border-dashed flex items-center gap-1 kt-text-caption text-iolite hover:border-iolite/50" :title="t('gems.chat.hear', { name })" :data-test="`gem-chat-hear-${id}`" @click="$emit('change', { people: { ...place.people, [id]: name } })"><span class="i-carbon-add" />{{ name }}</button>
      </div>
      <span v-if="!place.everybody" :class="HINT">{{ t("gems.chat.heardHint") }}</span>
    </template>
    <div class="flex flex-wrap items-center gap-x-5 gap-y-1.5" :class="HINT">
      <label class="flex items-center gap-1.5">{{ t("gems.chat.collect") }}<input type="number" min="0" step="1" class="kt-v2-card kt-v2-b w-16 h-7 px-2 border font-mono kt-text-body text-warm-800 dark:text-warm-100 dark:[color-scheme:dark]" :value="place.collect_seconds" data-test="gem-chat-collect" @change="collect($event.target)" />{{ t("gems.chat.seconds") }}</label>
      <label class="flex items-center gap-1.5 cursor-pointer"><el-switch size="small" :model-value="place.shows_typing" data-test="gem-chat-typing" @change="$emit('change', { shows_typing: $event })" />{{ t("gems.chat.typing") }}</label>
    </div>
  </div>
</template>

<script setup>
import ChoiceRow from "@/features/gems/setup/ChoiceRow.vue"
import { HINT } from "@/design/settings/formText"
import MarkedText from "@/features/gems/tell/chat/MarkedText.vue"
import { problemText } from "@/features/gems/tell/chat/problem"
import { useI18n } from "@/platform/i18n/i18n"

/** One place in a chat app: how much of the conversation is there, who is heard, and how it answers. */
const props = defineProps({ place: { type: Object, required: true }, app: { type: Object, default: null } })
const emit = defineEmits(["change", "forget"])
const { t, locale } = useI18n()

function unhear(id) {
  emit("change", { people: Object.fromEntries(Object.entries(props.place.people).filter(([one]) => one !== id)) })
}

/** An emptied field brings back the usual time of the place. */
function collect(input) {
  const seconds = input.value === "" ? null : Number(input.value)
  if (seconds === null) input.value = props.place.collect_seconds
  emit("change", { collect_seconds: seconds })
}
</script>
