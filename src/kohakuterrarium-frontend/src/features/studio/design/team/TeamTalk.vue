<template>
  <section class="st-part" :class="{ 'is-changed': changed }" data-test="design-talk">
    <header>
      <span class="i-carbon-chat st-mute" aria-hidden="true" />
      <h3 class="kt-text-emphasis font-semibold">{{ t("design.team.talk") }}</h3>
      <span v-if="changed" class="ml-auto shrink-0 flex items-center gap-2 kt-text-caption st-mute">
        {{ t("design.changed") }}
        <button type="button" class="st-link kt-tap-around disabled:opacity-40" :disabled="resting" data-control="studio.back" data-test="design-talk-back" @click="team.takeBackTalk()">{{ t("raise.change.back") }}</button>
      </span>
      <button v-else type="button" class="ml-auto st-link kt-text-caption kt-tap-around" data-test="design-talk-add" @click="tell(t('design.team.way.tell'))">{{ t("design.team.way") }}</button>
    </header>
    <ul class="st-ways">
      <li v-for="one in facts?.channels || []" :key="`#${one.name}`">
        <p class="kt-text-body font-semibold [overflow-wrap:anywhere]"># {{ one.name }}</p>
        <p class="st-mute kt-text-caption [overflow-wrap:anywhere]">{{ one.description || t("design.team.channel", { names: listText(one.listens) }) }}</p>
      </li>
      <li v-for="one in facts?.wires || []" :key="`${one.from}>${one.to}`">
        <p class="kt-text-body font-semibold flex flex-wrap items-center gap-x-1.5 [overflow-wrap:anywhere]">{{ one.from }}<span class="i-carbon-arrow-right st-mute shrink-0" aria-hidden="true" />{{ one.to }}</p>
        <p class="st-mute kt-text-caption">{{ t("design.team.wire", one) }}</p>
      </li>
      <li v-if="facts && !facts.channels.length && !facts.wires.length" class="st-mute kt-text-body">{{ t("design.team.silent") }}</li>
    </ul>
  </section>
</template>

<script setup>
import { computed } from "vue"

import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"
import { listText } from "@/platform/i18n/listText"

/** How the creatures of the team reach each other: the channels, and whose answer goes on to whom. */
const { t } = useI18n()
const { raised, team, tell } = useDesign()
const facts = team.facts

const changed = team.rewired
const resting = computed(() => raised.busy.value || !!raised.state.value?.keeper?.busy)
</script>
