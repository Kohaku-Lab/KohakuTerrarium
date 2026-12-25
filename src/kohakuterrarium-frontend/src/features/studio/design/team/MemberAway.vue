<template>
  <div data-test="design-member-away">
    <section class="st-stage">
      <div class="st-course !max-w-xl">
        <div class="st-fig">
          <ActingFigure v-if="looksShown && lookOf(member.look)" :look="lookOf(member.look)" :situation="member.busy ? 'busy' : 'idle'" :size="168" /><span v-else class="st-tile !my-0"><span :class="CREATURE_ICON" aria-hidden="true" /></span>
        </div>
        <h2 class="kt-text-h2 font-semibold [overflow-wrap:anywhere]">{{ member.name }}</h2>
        <p class="st-mute kt-text-body mt-1 [overflow-wrap:anywhere]">{{ member.description }}</p>
      </div>
    </section>
    <div class="st-body">
      <section class="st-part">
        <p class="kt-text-body mb-3 [overflow-wrap:anywhere]">{{ member.ref ? t("design.team.away", { ref: member.ref }) : t("design.team.inline") }}</p>
        <button type="button" class="st-do kt-text-body" data-test="design-member-own" @click="tell(t('design.team.own.tell', { name: member.name }))"><span class="i-carbon-copy" aria-hidden="true" />{{ t("design.team.own") }}</button>
      </section>
      <MemberPlace told />
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import { lookOf } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"
import { CREATURE_ICON } from "@/features/studio/app/studioKinds"
import MemberPlace from "@/features/studio/design/team/MemberPlace.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** A member whose files are not in the open project, such as one of a package: what it is, and the way to one of its own. */
const { t } = useI18n()
const { name, team, tell } = useDesign()
const member = computed(() => team.members.value.find((one) => one.name === name().member) || { name: name().member })
</script>
