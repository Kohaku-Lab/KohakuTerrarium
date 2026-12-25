<template>
  <div>
    <CreatureStage />
    <div class="st-body">
      <WhoSection />
      <MadeSection />
      <MemberPlace v-if="name().member" />
      <NeedsPart class="!border-t-0 !px-0 mt-6" :needs="raised.state.value?.needs" :give="raised.give" />
      <MoreSettings />
    </div>
  </div>
</template>

<script setup>
import CreatureStage from "@/features/studio/design/creature/CreatureStage.vue"
import MadeSection from "@/features/studio/design/creature/MadeSection.vue"
import MoreSettings from "@/features/studio/design/creature/more/MoreSettings.vue"
import WhoSection from "@/features/studio/design/creature/WhoSection.vue"
import MemberPlace from "@/features/studio/design/team/MemberPlace.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import NeedsPart from "@/features/studio/raise/needs/NeedsPart.vue"

/** One creature: its turn on the stage, who it is, what it is made of, and what is seldom changed; in a team also its place there. */
const { name, raised } = useDesign()
</script>
