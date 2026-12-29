<template>
  <div class="flex flex-col gap-7" data-test="gem-panel">
    <section v-if="asks.length" data-test="gem-panel-asks">
      <h2 :class="TITLE">{{ t("question.list") }}</h2>
      <WaitingAnswers class="-mx-4 -mb-3" :items="asks" :open="openAsked" narrow />
    </section>
    <section v-if="teams.length" data-test="gem-panel-teams">
      <h2 :class="TITLE">{{ t("gems.team.title") }}</h2>
      <div class="flex flex-col gap-2"><TeamLine v-for="team in teams" :key="team.id" class="w-full" :team="team" @click="$emit('team', team)" /></div>
    </section>
    <GemWork :items="work" :soon="soon" v-on="onWork" />
    <GemBook :home="home" @open="$emit('open', $event)" />
  </div>
</template>

<script setup>
import GemBook from "@/features/gems/page/panel/GemBook.vue"
import GemWork from "@/features/gems/page/panel/GemWork.vue"
import TeamLine from "@/features/gems/page/team/TeamLine.vue"
import WaitingAnswers from "@/features/waiting/WaitingAnswers.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What a Gems and its user share: what waits for the user in any session, the teams at work, the list, and what it knows of the user. */
defineProps({
  // Items of `useWaiting`.
  asks: { type: Array, required: true },
  teams: { type: Array, required: true },
  work: { type: Array, required: true },
  // The saved name of its session.
  home: { type: String, default: "" },
  soon: { type: Boolean, default: false },
  // What the list asks for: `add`, `change`, `remove`.
  onWork: { type: Object, required: true },
  // Shows a question inside the page and says whether it did.
  openAsked: { type: Function, required: true },
})
defineEmits(["team", "open"])

const TITLE = "m-0 mb-2 kt-text-caption font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400"

const { t } = useI18n()
</script>
