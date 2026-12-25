<template>
  <div class="flex flex-col gap-4 kt-text-body text-warm-700 dark:text-warm-200" data-test="connect-panel">
    <fieldset class="flex flex-col gap-1.5 border-none p-0 m-0 min-w-0">
      <legend class="pb-1 font-medium text-warm-600 dark:text-warm-300">{{ t("programs.ask") }}</legend>
      <label v-for="one in answers" :key="one" class="flex items-start gap-2.5 px-3 py-2 rounded-lg border border-solid cursor-pointer" :class="answer === one ? 'border-iolite/60 bg-iolite/8' : 'border-warm-200 dark:border-warm-700'">
        <input v-model="answer" type="radio" :name="radioName" :value="one" class="mt-0.5 accent-iolite" :data-control="`agent.connect:${one}`" :data-test="`connect-${one}`" />
        <span class="min-w-0">
          <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t(`programs.${one}`) }}</span>
          <span class="block kt-text-caption text-warm-500 leading-snug">{{ t(`programs.${one}.hint`) }}</span>
        </span>
      </label>
    </fieldset>

    <label v-if="picksSession" class="flex flex-col gap-1">
      <span class="font-medium text-warm-600 dark:text-warm-300">{{ t("programs.where") }}</span>
      <select v-model="chosen" :class="INPUT" data-test="connect-session-choice">
        <option v-if="answer === 'creature'" value="">{{ t("programs.where.new") }}</option>
        <option v-for="one in sessions" :key="one.id" :value="one.id">{{ one.config_name || one.id }}</option>
      </select>
    </label>

    <AsCreature v-if="answer === 'creature'" :session-id="session" :program="program" @added="added" @opened="$emit('opened')" @itself="answer = 'session'" />
    <p v-else-if="answer === 'session' && !session" class="m-0 text-warm-500" data-test="connect-no-session">{{ t("programs.where.none") }}</p>
    <InvitePanel v-else-if="answer" :key="answer" :session-id="answer === 'session' ? session : null" @changed="$emit('changed')" @opened="$emit('opened')" @talk="talk" @removed="$emit('removed', $event)" />

    <a :href="guideUrl('connect-agents', locale)" target="_blank" rel="noopener" class="self-start kt-text-caption text-iolite dark:text-iolite-light hover:underline">{{ t("programs.guide") }}</a>
  </div>
</template>

<script setup>
import { computed, ref, useId, watch } from "vue"

import { INPUT } from "@/features/accounts/hosts/fields/styles"
import AsCreature from "@/features/connect/AsCreature.vue"
import { ANSWERS } from "@/state/connect/openConnect"
import InvitePanel from "@/features/symbionts/guests/InvitePanel.vue"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { useI18n } from "@/platform/i18n/i18n"
import { guideUrl } from "@/platform/links/guide"

/**
 * The one way to connect Claude Code, Codex, agy and other agents. It asks what the agent shall
 * do: work as a creature that KT starts, come into a session from its own window, or manage the
 * whole KT. `start` is the answer chosen beforehand, `program` the one unfolded. With `sessionId` it is about that session;
 * without one a session is chosen here, `prefer` first, and shown once somebody is in it.
 *
 * Emits `added` with the creature `{name}` that joined, `opened` when another page is shown, and
 * `changed`, `talk` and `removed` as `InvitePanel` does.
 */
const props = defineProps({
  sessionId: { type: String, default: null },
  prefer: { type: String, default: "" },
  start: { type: String, default: "" },
  program: { type: String, default: "" },
})
const emit = defineEmits(["added", "changed", "opened", "talk", "removed"])

const { t, locale } = useI18n()
const instances = useInstancesStore()
const symbionts = useSymbiontsStore()
const radioName = useId()

const answers = computed(() => ANSWERS.filter((one) => one !== "manage" || !symbionts.missing))
const answer = ref(props.start)
watch(
  () => props.start,
  (start) => start && (answer.value = start),
)

const sessions = computed(() => instances.running)
const chosen = ref(props.prefer)
const picksSession = computed(() => !props.sessionId && sessions.value.length > 0 && ["creature", "session"].includes(answer.value))
const session = computed(() => props.sessionId || chosen.value)
watch(
  [answer, sessions],
  () => {
    const there = sessions.value.some((one) => one.id === chosen.value)
    if (!there) chosen.value = ""
    if (!chosen.value && answer.value === "session") chosen.value = sessions.value[0]?.id || ""
  },
  { immediate: true },
)
if (!props.sessionId) instances.fetchAll()

/** Opens the conversation with the creature `name` in the chosen session. */
function show(name) {
  useTabsStore().openSurface(session.value, "chat", { initialTab: name })
  emit("opened")
}

function added(creature) {
  if (props.sessionId) emit("added", creature)
  else show(creature.name)
}

function talk(guest) {
  if (props.sessionId) emit("talk", guest)
  else show(guest.name)
}
</script>
