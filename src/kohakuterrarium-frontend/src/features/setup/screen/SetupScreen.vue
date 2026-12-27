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
      <ProgramSignIn v-if="signing" :program="signing.id" :name="signing.name" @close="endSignIn" @done="signedIn" />
    </template>

    <template v-else-if="stage === 'model'">
      <header v-if="!again">
        <h2 :class="TITLE">{{ view.texts.title.text }}</h2>
        <p class="m-0 mt-1 kt-text-body leading-6 text-warm-600 dark:text-warm-300">{{ view.texts.intro.text }}</p>
        <p v-if="remote" class="m-0 mt-1 kt-text-caption leading-5 text-warm-500" data-test="setup-host">{{ view.texts.host.text }}</p>
        <button v-if="offersDemo" type="button" :class="LINK" class="-ml-1 text-left" :disabled="!!busy" data-test="setup-no-account" @click="tutorial({ demo: true })">{{ t("setup.noAccount") }}</button>
        <ShowMe />
      </header>
      <p v-else-if="remote" class="m-0 kt-text-caption leading-5 text-warm-500" data-test="setup-host">{{ view.texts.host.text }}</p>
      <LessonList v-if="showing && !again" :sources="[...ways.found, ...ways.other]" @pick="lead" />
      <InstallRows v-if="!again" @connect="connectProgram" />
      <SourceList v-if="ways.other.length" :view="ways" :searching="searching" :wanted="wanted" :covered="covered" :places="again" @pick="pick" @search="search">
        <template #key><slot name="key" /></template>
        <template #address><slot name="address" /></template>
      </SourceList>
      <p v-else-if="searching" class="m-0 flex items-center gap-2 kt-text-body text-warm-500"><span class="i-carbon-circle-dash animate-spin" />{{ t("setup.searching") }}</p>
      <StarterCard v-if="offersStarter" :offer="view.starter" />
      <button v-if="!again && ways.other.length" type="button" class="kt-v2-card w-full min-h-14 px-4 py-3 flex items-start gap-3 text-left hover:bg-warm-200/60 dark:hover:bg-warm-800/60" data-test="setup-programs" @click="openConnect()">
        <span class="i-carbon-partnership mt-0.5 shrink-0 kt-text-title text-iolite" aria-hidden="true" />
        <span class="flex-1 min-w-0">
          <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("programs.title") }}</span>
          <span class="block kt-text-caption leading-5 text-warm-500">{{ t("setup.programs.about") }}</span>
        </span>
        <span class="i-carbon-chevron-right mt-1 shrink-0 text-warm-400" aria-hidden="true" />
      </button>
      <LessonsCard v-if="offersLessons" v-bind="lessons" @begin="tutorial({ demo: !view.connected })" />
      <div class="flex flex-wrap items-center gap-x-4">
        <button v-if="kept.way && kept.isNew && !again" type="button" :class="LINK" :disabled="!!busy" data-test="setup-way-back" @click="choose('')">{{ t("common.back") }}</button>
        <button type="button" :class="LINK" :disabled="searching" data-test="setup-search" @click="search"><span v-if="searching" class="i-carbon-circle-dash animate-spin mr-1 inline-block align-[-0.125em]" aria-hidden="true" />{{ t(searching ? "setup.searching" : "setup.search") }}</button>
        <ShowMe v-if="again" />
        <button v-if="view.needed && !again" type="button" :class="LINK" :disabled="!!busy" data-test="setup-later" @click="later">{{ t("setup.later") }}</button>
      </div>
      <LessonList v-if="showing && again" :sources="[...ways.found, ...ways.other]" @pick="lead" />
    </template>

    <template v-else>
      <p v-if="connected" role="status" class="m-0 flex items-start gap-2 kt-text-body text-warm-700 dark:text-warm-200" data-control="setup.done" data-test="setup-connected"><span class="i-carbon-checkmark-filled text-sage mt-0.5 shrink-0" />{{ connected }}</p>
      <template v-if="stage === 'rest'">
        <InstallRows @connect="connectProgram" />
        <div class="flex flex-wrap items-center gap-3">
          <button type="button" :class="PRIMARY" data-test="setup-finish" @click="afterRest">{{ t("setup.finish") }}</button>
          <button type="button" :class="LINK" data-test="setup-more" @click="otherWays">{{ t("setup.more") }}</button>
          <span v-if="installing" class="kt-text-caption text-warm-500">{{ t("setup.goesOn") }}</span>
        </div>
      </template>
      <template v-else-if="stage === 'approvals'">
        <ChoiceList :question="view.approvals" :busy="busy" test-id="setup-approvals" @pick="answer" />
        <button type="button" :class="LINK" class="self-start -ml-1" :disabled="!!busy" data-test="setup-later" @click="later">{{ t("setup.later") }}</button>
      </template>
      <div v-else class="flex flex-wrap items-center gap-3" data-test="setup-done">
        <button type="button" :class="PRIMARY" :disabled="!!busy" data-test="setup-begin" @click="start()"><span v-if="busy" class="i-carbon-circle-dash animate-spin" />{{ t("setup.begin") }}</button>
      </div>
    </template>

    <NewSession v-if="opening" :initial-config="opening.configPath" :begin="opening.begin" @close="opening = null" />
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
import ShowMe from "@/features/setup/lessons/ShowMe.vue"
import SourceList from "@/features/setup/screen/sources/SourceList.vue"
import PlaceQuestion from "@/features/setup/screen/PlaceQuestion.vue"
import StarterCard from "@/features/setup/screen/StarterCard.vue"
import { useSetupFlow } from "@/features/setup/screen/useSetupFlow"
import { kept } from "@/features/pointing/lessons/kept"
import { onThisPhone } from "@/platform/device/phoneApp"
import { showing, wantedRow } from "@/state/setup/state"
import InstallRows from "@/features/setup/installs/InstallRows.vue"
import NewSession from "@/features/newSession/NewSession.vue"
import { useInstalls } from "@/state/setup/installs"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Setup in a page, from no model to the lab or the first Gems: in the app of a
 * phone where KT runs, then which of the two, both asked of somebody new, the ways to a model,
 * one attempt, what else is not finished, and whether creatures ask. `again` shows only the ways
 * to a provider and the attempt, as a part of a page that has a title and a Back of its own:
 * `hides(source)` leaves a way out, also a company `{kind: "company", provider}`; `wanted`, `covered` and the slots `key` and `address` are those of `SourceList`. It emits `added` with the end of the attempt that added a provider.
 */
const props = defineProps({ again: { type: Boolean, default: false }, hides: { type: Function, default: null }, wanted: { type: String, default: "" }, covered: { type: Boolean, default: false } })
const emit = defineEmits(["added"])

const TITLE = "m-0 kt-text-title font-semibold text-warm-800 dark:text-warm-100"

const ProgramSignIn = lazyView(() => import("@/features/setup/screen/sources/ProgramSignIn.vue"), { prefetch: false })

const { t } = useI18n()
const { busy: installing } = useInstalls()
const { choosePlace, toGem, choose, view, guest, stage, connected, busy, error, searching, remote, attempt, open, search, pick, apis, act, attemptOver, byCode, sendCode, answer, afterRest, otherWays, connectProgram, signing, signedIn, endSignIn, opening, start, tutorial, later } = useSetupFlow({ again: props.again })
defineExpose({
  /** Whether an attempt, or what follows it, stands in place of the ways, which `back` shows again. */
  trying: computed(() => Boolean(attempt.request.value) || stage.value !== "model"),
  back: () => (attempt.request.value ? attemptOver() : otherWays()),
  /** Connect the program `id`, which is installed and signed in. */
  connect: connectProgram,
})
const ways = computed(() => {
  const isLeft = (source) => !props.hides?.(source)
  const left = (source) => (source.pages ? { ...source, pages: source.pages.filter(({ id }) => isLeft({ kind: "company", provider: id })) } : source)
  const shown = (sources) => sources.filter(isLeft).map(left)
  return { ...view.value, found: shown(view.value.found), other: shown(view.value.other) }
})
const added = computed(() => (props.again && stage.value === "done" && !attempt.request.value ? attempt.state.done : null))
watch(added, (done) => {
  if (!done) return
  attempt.cancel()
  otherWays()
  emit("added", done)
})

// Settings has the lessons, and the creatures of a package, on pages of their own.
const offersLessons = computed(() => !view.value.lessons_over && !toGem.value && !props.again)
const offersStarter = computed(() => {
  const { starter, installs } = view.value
  return starter && !props.again && !installs?.some((row) => row.id === starter.package)
})
const offersDemo = computed(() => offersLessons.value && !view.value.connected)
const lessons = computed(() => ({ view: view.value, busy: busy.value }))

/** A link meant for a page of its own goes the way of the list of servers, which takes it from the address. */
function openLink(link) {
  window.location.hash = `connect=${encodeURIComponent(link)}`
}

/** Bring the row that was asked for into sight, once the ways are there. */
watch(
  () => wantedRow.value && stage.value === "model" && view.value?.searched && !attempt.request.value,
  async (there) => {
    if (!there) return
    const id = wantedRow.value
    wantedRow.value = ""
    await nextTick()
    document.querySelector(`[data-control="setup.way:program:${id}"]`)?.scrollIntoView({ block: "center" })
  },
  { immediate: true },
)

async function lead(id) {
  showing.value = false
  // The ways move up once the list has gone.
  await nextTick()
  showLesson(id, t, view.value.other)
}
onBeforeUnmount(() => (showing.value = false))
</script>
