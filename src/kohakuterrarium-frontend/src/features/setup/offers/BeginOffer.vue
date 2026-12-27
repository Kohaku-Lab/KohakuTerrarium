<template>
  <section class="kt-tap relative w-full max-w-[36rem] text-left" data-test="begin-offer">
    <button type="button" class="absolute -top-2 right-0 w-11 h-11 sm:w-8 sm:h-8 flex items-center justify-center rounded-lg border-none bg-transparent text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('common.close')" :disabled="!!busy" data-test="begin-close" @click="run('close', close)"><span class="i-carbon-close kt-text-title" /></button>
    <ChoiceList class="[&_h3]:pr-12" :question="beginning" :busy="busy" test-id="setup-start" @pick="pick" />
    <p v-if="error" :class="ERROR" class="mt-2" role="alert">{{ error }}</p>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import { ERROR } from "@/features/accounts/hosts/fields/styles"
import ChoiceList from "@/features/setup/screen/ChoiceList.vue"
import { beginWith, errorOf, openTutorial } from "@/features/setup/sessions"
import { loadSetup, setup } from "@/state/setup/state"
import { setupAPI } from "@/state/setup/setupApi"
import { useI18n } from "@/platform/i18n/i18n"

/** The question how to begin, on the start page until it is closed or there was a conversation. `new` opens the window for a new one with a creature chosen. */
const emit = defineEmits(["new"])

const LESSONS = "tutorial"
const { t } = useI18n()
const busy = ref("")
const error = ref("")

/** The five lessons are a third answer for who has not been through them. */
const beginning = computed(() => {
  const { start: question, texts, lessons_over: over } = setup.view
  if (over) return question
  const lessons = { id: LESSONS, title: texts.tutorial_title, detail: texts.tutorial }
  return { ...question, options: [...question.options, lessons] }
})

async function run(name, work) {
  if (busy.value) return
  busy.value = name
  error.value = ""
  try {
    await work()
  } catch (err) {
    error.value = errorOf(err)
  } finally {
    busy.value = ""
  }
}

const pick = (id) => run(id, async () => (id === LESSONS ? openTutorial() : emit("new", await beginWith(id))))

async function close() {
  await setupAPI.quiet("begin")
  await loadSetup()
}
</script>
