<template>
  <div v-if="team.fault.value" class="px-6 py-16 flex flex-col items-center gap-3 text-center" data-test="design-unreadable">
    <span class="i-carbon-warning kt-text-h2 text-coral" aria-hidden="true" />
    <p class="max-w-xl kt-text-body text-coral whitespace-pre-line [overflow-wrap:anywhere]">{{ team.fault.value }}</p>
    <div class="flex flex-wrap justify-center gap-2">
      <KButton variant="primary" data-test="parts-mend" @click="raised.askKeeper(t('raise.talk.mendText', { fault: team.fault.value }))">{{ t("raise.talk.mend") }}</KButton>
      <KButton variant="ghost" @click="team.load()">{{ t("common.retry") }}</KButton>
    </div>
  </div>
  <LoadingLine v-else-if="!team.facts.value || !raised.state.value?.members" class="p-6" />
  <div v-else data-test="design-team">
    <NeedsBand :needs="raised.state.value.needs" :give="raised.give" />
    <PackageNote v-if="ws.summary?.package" :pkg="ws.summary.package" class="kt-v2-line border-b px-7 tight:px-4 py-2" />
    <TeamStage @open="$emit('open', $event)" />
    <div class="st-body">
      <section class="st-part">
        <header>
          <span :class="TERRARIUM_ICON" class="st-mute" aria-hidden="true" />
          <h3 class="kt-text-emphasis font-semibold">{{ t("design.team.for") }}</h3>
        </header>
        <OneLine class="kt-text-body !text-left !text-[var(--st-ink)] !-mx-2 !px-2 !w-[calc(100%+1rem)]" :value="team.facts.value.description" :empty="t('design.team.for.empty')" :label="t('design.unsaid.write')" clamp="" test-id="design-team-about" @change="team.describe" />
      </section>
      <div class="st-pair">
        <TeamMembers @open="$emit('open', $event)" />
        <TeamTalk />
      </div>
      <NeedsPart class="!border-t-0 !px-0 mt-6" :needs="raised.state.value.needs" :give="raised.give" />
    </div>
  </div>
</template>

<script setup>
import LoadingLine from "@/design/LoadingLine.vue"
import PackageNote from "@/features/catalog/PackageNote.vue"
import { TERRARIUM_ICON } from "@/features/studio/app/studioKinds"
import KButton from "@/features/studio/common/KButton.vue"
import TeamStage from "@/features/studio/design/team/stage/TeamStage.vue"
import TeamMembers from "@/features/studio/design/team/TeamMembers.vue"
import TeamTalk from "@/features/studio/design/team/TeamTalk.vue"
import OneLine from "@/features/studio/design/text/OneLine.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import NeedsBand from "@/features/studio/raise/needs/NeedsBand.vue"
import NeedsPart from "@/features/studio/raise/needs/NeedsPart.vue"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"

/** Several creatures that work together: their jar, what the team is for, who is in it, and how they talk. */
defineEmits(["open"])

const { t } = useI18n()
const ws = useStudioWorkspaceStore()
const { raised, team } = useDesign()
</script>
