<template>
  <div v-if="place && (isLost || !onlyLost)" class="flex flex-wrap items-center gap-x-2 gap-y-1 px-4 py-1.5 kt-text-caption" :class="isLost ? 'bg-coral/10 text-coral-shadow dark:text-coral-light' : 'text-warm-500'" :role="isLost ? 'alert' : undefined" data-test="place-line">
    <span class="shrink-0" :class="isLost ? 'i-carbon-cloud-offline' : isComing ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-bare-metal-server'" />
    <span class="min-w-0 break-words"
      >{{ t("worksAt.at", { place: place.label }) }}<span class="font-mono"> · {{ place.folder }}</span
      ><template v-if="lives"> · {{ t("worksAt.lives", { machine: lives }) }}</template></span
    >
    <template v-if="isLost">
      <template v-if="place.reason?.code === 'host_unknown'">
        <span class="basis-full min-w-0 break-words">{{ t("worksAt.lost") }}</span>
        <HostQuestion class="basis-full" :place="place.base" :node="creature.home_node" @known="again" />
      </template>
      <span v-else class="basis-full min-w-0 break-words">{{ reasonText(place.reason, t, place.label) }} {{ t("worksAt.lost") }}</span>
      <button type="button" class="h-7 [@media(pointer:coarse)]:h-10 px-3 rounded-lg kt-text-body bg-iolite text-white disabled:opacity-50" :disabled="trying" data-test="place-again" @click="again">{{ t(trying ? "worksAt.connecting" : "worksAt.again") }}</button>
      <CommandLine v-if="place.reason?.do && place.reason.code !== 'host_unknown'" class="basis-full" :command="place.reason.do" />
    </template>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import HostQuestion from "@/features/worksAt/HostQuestion.vue"
import { reasonText } from "@/features/worksAt/reasons"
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
const emit = defineEmits(["changed"])

const { t } = useI18n()
const trying = ref(false)
const place = computed(() => props.creature?.works_at || null)
const lives = computed(() => (props.creature?.home_node && props.creature.home_node !== "_host" ? machineName(props.creature.home_node, t) : ""))
const isLost = computed(() => place.value?.state === "lost")
const isComing = computed(() => place.value?.state === "connecting")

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
