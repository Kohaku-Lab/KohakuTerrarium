<template>
  <div v-if="view" class="kt-tap w-full max-w-[36rem] mx-auto flex flex-col gap-5 text-left" data-test="setup-screen">
    <PlaceQuestion v-if="stage === 'place'" @pick="choosePlace" />
    <template v-else-if="stage === 'computer'">
      <h2 :class="TITLE">{{ t("appPlace.computer") }}</h2>
      <ToComputer @link="openLink" />
      <button type="button" :class="LINK" class="self-start" data-test="setup-place-back" @click="choosePlace('')">{{ t("common.back") }}</button>
    </template>
    <template v-else-if="stage === 'way'">
      <ChoiceList :question="view.way" :busy="busy" test-id="setup-way" @pick="choose" />
      <div class="flex flex-wrap items-center gap-x-4">
        <button v-if="onThisPhone()" type="button" :class="LINK" :disabled="!!busy" data-test="setup-way-place" @click="choosePlace('')">{{ t("common.back") }}</button>
        <button type="button" :class="LINK" :disabled="!!busy" data-test="setup-later" @click="later">{{ t("setup.later") }}</button>
      </div>
    </template>
    <GuestCard v-else-if="guest" :view="view" @entered="open" />

    <template v-else-if="attempt.request.value">
      <h2 v-if="!again" :class="TITLE">{{ view.texts.title.text }}</h2>
      <AttemptCard :state="attempt.state" :request="attempt.request.value" :apis="apis" :closable="!again" @act="act" @code="sendCode" @by-code="byCode" @cancel="attemptOver" />
    </template>

    <template v-else-if="stage === 'model'">
      <header>
        <h2 v-if="!again" :class="TITLE">{{ view.texts.title.text }}</h2>
        <p v-if="!again" class="m-0 mt-1 kt-text-body leading-6 text-warm-600 dark:text-warm-300">{{ view.texts.intro.text }}</p>
        <p v-if="remote" class="m-0 mt-1 kt-text-caption leading-5 text-warm-500" data-test="setup-host">{{ view.texts.host.text }}</p>
        <button type="button" :class="LINK" class="-ml-1 flex items-center gap-1.5" :aria-expanded="showing" data-test="setup-show" @click="showing = !showing"><span class="i-carbon-idea" aria-hidden="true" />{{ t("connect.show") }}<span :class="showing ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" /></button>
      </header>
      <LessonList v-if="showing" :sources="[...ways.found, ...ways.other]" @pick="lead" />
      <SourceList v-if="view.searched" :view="ways" :searching="searching" @pick="pick" @search="search">
        <template #first><StarterCard v-if="view.starter && !again" :offer="view.starter" /></template>
        <template #others><slot name="others" /></template>
        <template v-if="!again" #subscriptions>
          <button type="button" class="w-full min-h-14 px-4 py-3 flex items-start gap-3 border-none bg-transparent text-left hover:bg-warm-200/60 dark:hover:bg-warm-800/60" data-test="setup-programs" @click="openConnect()">
            <span class="i-carbon-partnership mt-0.5 shrink-0 kt-text-title text-iolite" aria-hidden="true" />
            <span class="flex-1 min-w-0">
              <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("programs.title") }}</span>
              <span class="block kt-text-caption leading-5 text-warm-500">{{ t("setup.programs.about") }}</span>
            </span>
            <span class="i-carbon-chevron-right mt-1 shrink-0 text-warm-400" aria-hidden="true" />
          </button>
        </template>
        <LessonsCard v-if="!again && !view.lessons_over && !toGem" v-bind="lessons" @begin="tutorial({ demo: !view.connected })" />
      </SourceList>
      <template v-else>
        <p v-if="searching" class="m-0 flex items-center gap-2 kt-text-body text-warm-500"><span class="i-carbon-circle-dash animate-spin" />{{ t("setup.searching") }}</p>
        <LessonsCard v-if="!again && !view.lessons_over && !toGem" v-bind="lessons" @begin="tutorial({ demo: !view.connected })" />
      </template>
      <div class="flex flex-wrap items-center gap-x-4">
        <button v-if="kept.way && kept.isNew && !again" type="button" :class="LINK" :disabled="!!busy" data-test="setup-way-back" @click="choose('')">{{ t("common.back") }}</button>
        <button type="button" :class="LINK" :disabled="searching" data-test="setup-search" @click="search">{{ t("setup.search") }}</button>
        <button v-if="view.needed" type="button" :class="LINK" :disabled="!!busy" data-test="setup-later" @click="later">{{ t("setup.later") }}</button>
      </div>
    </template>

    <template v-else>
      <p v-if="connected" role="status" class="m-0 flex items-start gap-2 kt-text-body text-warm-700 dark:text-warm-200" data-control="setup.done" data-test="setup-connected"><span class="i-carbon-checkmark-filled text-sage mt-0.5 shrink-0" />{{ connected }}</p>
      <ChoiceList v-if="stage === 'approvals'" :question="view.approvals" :busy="busy" test-id="setup-approvals" @pick="answer" />
      <ChoiceList v-else-if="stage === 'start'" :question="beginning" :busy="busy" test-id="setup-start" @pick="start" />
      <div v-else class="flex flex-wrap items-center gap-3" data-test="setup-done">
        <button type="button" :class="PRIMARY" :disabled="!!busy" data-test="setup-begin" @click="start('')"><span v-if="busy" class="i-carbon-circle-dash animate-spin" />{{ t(ownFolder ? "setup.chooseFolder" : "setup.begin") }}</button>
        <button v-if="view.fresh" type="button" :class="LINK" :disabled="!!busy" data-test="setup-close" @click="later">{{ t("common.close") }}</button>
      </div>
    </template>

    <FolderChoice v-model="choosing" @pick="inFolder" />
    <p v-if="error" :class="ERROR" role="alert" data-test="setup-failed">{{ error }}</p>
  </div>
  <p v-else-if="error" :class="ERROR" role="alert">{{ error }}</p>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, watch } from "vue"

import { ERROR, LINK, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import { openConnect } from "@/state/connect/openConnect"
import AttemptCard from "@/features/setup/screen/attempt/AttemptCard.vue"
import ToComputer from "@/features/accounts/hosts/places/ToComputer.vue"
import ChoiceList from "@/features/setup/screen/ChoiceList.vue"
import GuestCard from "@/features/setup/screen/GuestCard.vue"
import LessonsCard from "@/features/setup/lessons/LessonsCard.vue"
import LessonList from "@/features/setup/lessons/LessonList.vue"
import { showLesson } from "@/features/setup/lessons/connectLessons"
import SourceList from "@/features/setup/screen/sources/SourceList.vue"
import PlaceQuestion from "@/features/setup/screen/PlaceQuestion.vue"
import StarterCard from "@/features/setup/screen/StarterCard.vue"
import { useSetupFlow } from "@/features/setup/screen/useSetupFlow"
import { kept } from "@/features/pointing/lessons/kept"
import { onThisPhone } from "@/platform/device/phoneApp"
import { ownFolder, showing } from "@/state/setup/state"
import FolderChoice from "@/features/files/choosing/FolderChoice.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Setup in a page, from no model to the first session or the first Gems: in the app of a
 * phone where KT runs, then which of the two, both asked of somebody new, the ways to a model,
 * one attempt, whether creatures ask, and how to begin. `again` shows only the ways to a
 * provider and the attempt, on a page that has a title and a Back of its own; `hides(source)`
 * leaves one out, and the slot `others` adds rows to the last ones. It emits `added` with the end of the
 * attempt once a provider was added to what is there.
 */
const props = defineProps({ again: { type: Boolean, default: false }, hides: { type: Function, default: null } })
const emit = defineEmits(["added"])

const TITLE = "m-0 kt-text-title font-semibold text-warm-800 dark:text-warm-100"

const { t } = useI18n()
const { choosePlace, toGem, choose, view, guest, stage, connected, busy, error, searching, remote, attempt, beginning, open, search, pick, apis, act, attemptOver, byCode, sendCode, answer, start, choosing, inFolder, tutorial, later } = useSetupFlow({ again: props.again })
defineExpose({
  /** Whether an attempt is shown, which `back` leaves. */
  trying: computed(() => Boolean(attempt.request.value)),
  back: attemptOver,
})
const ways = computed(() => {
  const shown = (sources) => (props.hides ? sources.filter((source) => !props.hides(source)) : sources)
  return { ...view.value, found: shown(view.value.found), other: shown(view.value.other) }
})

// One more provider, or the first one of somebody who began before: there is nothing to begin.
const added = computed(() => {
  const { done } = attempt.state
  if (!props.again || !done || attempt.request.value || ownFolder.value) return null
  return stage.value === "done" || (stage.value === "start" && done.stays) ? done : null
})
watch(added, (done) => done && emit("added", done))

const lessons = computed(() => ({ view: view.value, busy: busy.value }))

/** A link meant for a page of its own goes the way of the list of servers, which takes it from the address. */
function openLink(link) {
  window.location.hash = `connect=${encodeURIComponent(link)}`
}

async function lead(id) {
  showing.value = false
  // The ways move up once the list has gone.
  await nextTick()
  showLesson(id, t, view.value.other)
}
onBeforeUnmount(() => (showing.value = false))
</script>
