<template>
  <section class="st-part" :class="{ 'is-changed': fresh }" data-test="design-members">
    <header>
      <span class="i-carbon-group st-mute" aria-hidden="true" />
      <h3 class="kt-text-emphasis font-semibold">{{ t("design.team.members") }}</h3>
      <span v-if="fresh" class="ml-auto shrink-0 flex items-center gap-2 kt-text-caption st-mute" data-test="design-grown">
        {{ team.added.value ? t("design.team.one") : t("design.team.left", { name: team.left.value }) }}
        <button type="button" class="st-link kt-tap-around disabled:opacity-40" :disabled="resting" :title="team.added.value ? t('design.team.back.hint') : undefined" data-control="studio.back" data-test="design-ungrow" @click="team.added.value ? team.takeBackAdded() : team.takeBackLeft()">{{ t(alone ? "design.team.back.one" : "raise.change.back") }}</button>
      </span>
      <button v-else type="button" class="ml-auto st-link kt-text-caption kt-tap-around" data-test="design-member-add" @click="tell(t('design.team.more.tell'))">{{ t("design.team.more") }}</button>
    </header>
    <ul class="st-rows">
      <li v-for="one in team.members.value" :key="one.name">
        <button type="button" :data-test="`design-member-${one.name}`" @click="$emit('open', one.name)">
          <LookFace :id="one.look" :size="32" class="shrink-0"><span :class="CREATURE_ICON" class="st-mute" /></LookFace>
          <span class="flex-1">
            <b class="block kt-text-body font-semibold truncate">{{ one.name }}<SideMark :mark="one.asks ? 'asks' : one.busy ? 'busy' : ''" /></b>
            <span class="st-mute kt-text-caption line-clamp-2 [overflow-wrap:anywhere]">{{ one.description || t("raise.start.undescribed") }}</span>
          </span>
          <span class="shrink-0 st-mute kt-text-caption">{{ one.change === "changed" ? t("design.team.changed") : !one.parts ? "" : t("design.team.parts", { n: one.parts }) }}</span>
          <span class="i-carbon-chevron-right st-mute shrink-0" aria-hidden="true" />
        </button>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { computed } from "vue"

import LookFace from "@/features/looks/figure/LookFace.vue"
import { CREATURE_ICON } from "@/features/studio/app/studioKinds"
import SideMark from "@/features/studio/design/frame/SideMark.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** Who is in the team; at its head who came last with the way back, or the way to one more. */
defineEmits(["open"])

const { t } = useI18n()
const { raised, team, tell } = useDesign()

const fresh = computed(() => !!team.added.value || !!team.left.value)
const alone = computed(() => !!raised.state.value?.fresh && team.members.value.length === 2)
const resting = computed(() => raised.busy.value || !!raised.state.value?.keeper?.busy)
</script>
