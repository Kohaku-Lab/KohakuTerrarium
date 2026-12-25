<template>
  <section class="st-part" data-test="design-member-place">
    <header>
      <span :class="TERRARIUM_ICON" class="st-mute" aria-hidden="true" />
      <h3 class="kt-text-emphasis font-semibold">{{ t("design.team.in", { name: team.facts.value?.name || name().name }) }}</h3>
    </header>
    <ul v-if="told && ways.length" class="st-ways mb-3.5">
      <li v-for="one in ways" :key="one" class="kt-text-body [overflow-wrap:anywhere]">{{ one }}</li>
    </ul>
    <button v-if="team.members.value.length > 1" type="button" class="st-do kt-text-body" :disabled="resting" data-test="design-member-leave" @click="leave"><span class="i-carbon-subtract" aria-hidden="true" />{{ t("design.team.leave", { name: name().member }) }}</button>
  </section>
</template>

<script setup>
import { computed } from "vue"

import { TERRARIUM_ICON } from "@/features/studio/app/studioKinds"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** The place of a creature in its team: whom it hears and hands on to, and the button with which it leaves. */
defineProps({
  /** Whether to say how it talks, where no stage shows it. */
  told: { type: Boolean, default: false },
})

const { t } = useI18n()
const { name, raised, team } = useDesign()

const ways = computed(() => {
  const { channels = [], wires = [] } = team.facts.value || {}
  const me = name().member
  return [...channels.filter((one) => one.listens.includes(me)).map((one) => t("design.team.hears", { name: one.name })), ...channels.filter((one) => one.sends.includes(me) && !one.listens.includes(me)).map((one) => t("design.team.sends", { name: one.name })), ...wires.filter((one) => one.from === me).map((one) => t("design.team.hands", { name: one.to })), ...wires.filter((one) => one.to === me).map((one) => t("design.team.gets", { name: one.from }))]
})
const resting = computed(() => raised.busy.value || !!raised.state.value?.keeper?.busy)
const leave = () => team.remove(name().member)
</script>
