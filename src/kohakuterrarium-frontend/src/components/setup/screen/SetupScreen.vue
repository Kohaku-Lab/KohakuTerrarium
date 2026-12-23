<template>
  <div v-if="view" class="kt-tap w-full max-w-[36rem] mx-auto flex flex-col gap-5 text-left" data-test="setup-screen">
    <GuestCard v-if="guest" :view="view" @entered="open" />

    <template v-else-if="attempt.request.value">
      <h2 :class="TITLE">{{ view.texts.title.text }}</h2>
      <AttemptCard :state="attempt.state" :request="attempt.request.value" @act="act" @code="sendCode" @by-code="byCode" @cancel="attemptOver" />
    </template>

    <template v-else-if="stage === 'model'">
      <header>
        <h2 :class="TITLE">{{ view.texts.title.text }}</h2>
        <p class="m-0 mt-1 text-sm leading-6 text-warm-600 dark:text-warm-300">{{ view.texts.intro.text }}</p>
        <p v-if="remote" class="m-0 mt-1 text-[13px] leading-5 text-warm-500" data-test="setup-host">{{ view.texts.host.text }}</p>
      </header>
      <SourceList v-if="view.searched" :view="view" @pick="pick" />
      <p v-else-if="searching" class="m-0 flex items-center gap-2 text-sm text-warm-500"><span class="i-carbon-circle-dash animate-spin" />{{ t("setup.searching") }}</p>
      <button v-if="canStart" type="button" class="kt-v2-card w-full min-h-14 px-4 py-3 flex items-start gap-3 text-left enabled:hover:bg-warm-100 dark:enabled:hover:bg-warm-800/60" :disabled="!!busy" data-test="setup-demo" @click="tutorial({ demo: !view.connected })">
        <span :class="busy === 'tutorial' ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-education'" class="mt-0.5 shrink-0 text-lg text-iolite" aria-hidden="true" />
        <span class="flex-1 min-w-0"
          ><span class="block text-sm font-medium text-warm-800 dark:text-warm-100">{{ view.texts[view.connected ? "tutorial_title" : "demo_title"].text }}</span
          ><span class="block text-[13px] leading-5 text-warm-500">{{ view.texts[view.connected ? "tutorial" : "demo"].text }}</span></span
        >
      </button>
      <div class="flex flex-wrap items-center gap-x-4">
        <button type="button" :class="LINK" :disabled="searching" data-test="setup-search" @click="search">{{ t("setup.search") }}</button>
        <button v-if="view.needed" type="button" :class="LINK" :disabled="!!busy" data-test="setup-later" @click="later">{{ t("setup.later") }}</button>
      </div>
    </template>

    <template v-else>
      <p v-if="connected" class="m-0 flex items-start gap-2 text-sm text-warm-700 dark:text-warm-200" data-test="setup-connected"><span class="i-carbon-checkmark-filled text-sage mt-0.5 shrink-0" />{{ connected }}</p>
      <ChoiceList v-if="stage === 'approvals'" :question="view.approvals" :busy="busy" test-id="setup-approvals" @pick="answer" />
      <ChoiceList v-else-if="stage === 'start'" :question="beginning" :busy="busy" test-id="setup-start" @pick="start" />
      <div v-else class="flex flex-wrap items-center gap-3" data-test="setup-done">
        <button v-if="canStart" type="button" :class="PRIMARY" :disabled="!!busy" data-test="setup-begin" @click="start('')"><span v-if="busy" class="i-carbon-circle-dash animate-spin" />{{ t("setup.begin") }}</button>
        <button v-if="view.fresh" type="button" :class="LINK" :disabled="!!busy" data-test="setup-close" @click="later">{{ t("common.close") }}</button>
      </div>
    </template>

    <p v-if="error" :class="ERROR" role="alert" data-test="setup-failed">{{ error }}</p>
  </div>
  <p v-else-if="error" :class="ERROR" role="alert">{{ error }}</p>
</template>

<script setup>
import { ERROR, LINK, PRIMARY } from "@/components/hosts/fields/styles"
import AttemptCard from "@/components/setup/screen/AttemptCard.vue"
import ChoiceList from "@/components/setup/screen/ChoiceList.vue"
import GuestCard from "@/components/setup/screen/GuestCard.vue"
import SourceList from "@/components/setup/screen/SourceList.vue"
import { useSetupFlow } from "@/components/setup/screen/useSetupFlow"
import { useI18n } from "@/utils/i18n"

/**
 * Setup in a page, from no model to the first session: the ways to a model,
 * one attempt, whether creatures ask, and how to begin. `again` starts over
 * with the model.
 */
const props = defineProps({ again: { type: Boolean, default: false } })

const TITLE = "m-0 text-lg font-semibold text-warm-800 dark:text-warm-100"

const { t } = useI18n()
const { view, guest, stage, connected, busy, error, searching, remote, attempt, beginning, canStart, open, search, pick, act, attemptOver, byCode, sendCode, answer, start, tutorial, later } = useSetupFlow({ again: props.again })
</script>
