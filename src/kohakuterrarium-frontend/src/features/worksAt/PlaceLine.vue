<template>
  <div v-if="place && (isGone || !onlyLost)" class="flex flex-wrap items-center gap-x-2 gap-y-1 px-4 py-1.5 kt-text-caption" :class="isGone ? 'bg-coral/10 text-coral-shadow dark:text-coral-light' : 'text-warm-500'" :role="isLost ? 'alert' : isGone ? 'status' : undefined" data-test="place-line">
    <span class="shrink-0" :class="isLost ? 'i-carbon-cloud-offline' : isComing ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-bare-metal-server'" />
    <span class="min-w-0 break-words" :title="signsShown(place.text)"
      >{{ t("worksAt.at", { place: signsShown(place.label) }) }}<span class="font-mono"> · {{ signsShown(place.folder) }}</span
      ><template v-if="lives"> · {{ t("worksAt.lives", { machine: lives }) }}</template></span
    >
    <template v-if="isGone">
      <template v-if="place.reason?.code === 'host_unknown'">
        <span class="basis-full min-w-0 break-words">{{ t("worksAt.lost") }}</span>
        <HostQuestion class="basis-full" :place="place.base" :node="creature.home_node" @known="again" />
      </template>
      <WhyNot v-else class="basis-full" :reason="place.reason" :label="place.label"> {{ t(isLost ? "worksAt.lost" : "worksAt.comesBack") }}</WhyNot>
      <button type="button" class="h-7 [@media(pointer:coarse)]:h-10 px-3 rounded-lg kt-text-body disabled:opacity-50" :class="isLost ? 'bg-iolite text-white' : 'kt-v2-edge kt-v2-panel border text-warm-700 dark:text-warm-200 hover:border-iolite/50'" :disabled="trying" data-test="place-again" @click="again">{{ t(trying ? "worksAt.connecting" : isLost ? "worksAt.again" : "worksAt.now") }}</button>
      <button v-if="isLost" type="button" class="h-7 [@media(pointer:coarse)]:h-10 px-3 rounded-lg kt-text-body kt-v2-edge kt-v2-panel border text-warm-700 dark:text-warm-200 hover:border-iolite/50" data-test="place-other" @click="$emit('choose')">{{ t("worksAt.other") }}</button>
      <button v-if="needsLine" type="button" class="h-7 [@media(pointer:coarse)]:h-10 px-3 rounded-lg kt-text-body kt-v2-edge kt-v2-panel border text-warm-700 dark:text-warm-200 hover:border-iolite/50" data-test="place-new-line" @click="adding = true">{{ t("worksAt.calls.again") }}</button>
      <CommandLine v-if="place.reason?.do && place.reason.code !== 'host_unknown'" class="basis-full" :command="place.reason.do" />
      <AddPlace v-if="adding" first="calls" @close="adding = false" @left="adding = false" />
    </template>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { signsShown } from "@/design/format/signs"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import AddPlace from "@/features/worksAt/AddPlace.vue"
import HostQuestion from "@/features/worksAt/HostQuestion.vue"
import WhyNot from "@/features/worksAt/WhyNot.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { machineName } from "@/state/machines/machineName"
import { placesAPI } from "@/state/places/placesApi"

/** Where the open creature works, always in sight; with what to do when the line is lost. */
const props = defineProps({
  creature: { type: Object, default: null },
  sessionId: { type: String, default: "" },
  /** Where the page says elsewhere on what it works. */
  onlyLost: { type: Boolean, default: false },
})
/** `choose` asks for the setting of where the creature works. */
const emit = defineEmits(["changed", "choose"])

const { t } = useI18n()
const trying = ref(false)
const adding = ref(false)
const place = computed(() => props.creature?.works_at || null)
const lives = computed(() => (props.creature?.home_node && props.creature.home_node !== "_host" ? machineName(props.creature.home_node, t) : ""))
const isLost = computed(() => place.value?.state === "lost")
/** There is no line; KT connects again by itself unless it is lost. */
const isGone = computed(() => isLost.value || place.value?.state === "again")
const isComing = computed(() => place.value?.state === "connecting")
/** The machine has to call, for which it may need another line; it calls the server only. */
const needsLine = computed(() => place.value?.reason?.code === "not_calling" && !lives.value)

async function again() {
  trying.value = true
  try {
    const { works_at: now } = await placesAPI.again(props.sessionId, props.creature.creature_id)
    emit("changed", now)
  } catch {
    /* the line keeps saying why */
  } finally {
    trying.value = false
  }
}
</script>
