<template>
  <section class="flex flex-col gap-3" :data-test="`setup-guest-${view.reason}`">
    <div>
      <h2 class="m-0 kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ view.texts.title.text }}</h2>
      <p class="m-0 mt-1 kt-text-body leading-6 text-warm-600 dark:text-warm-300 break-words whitespace-pre-line select-text">{{ view.texts.detail.text }}</p>
    </div>
    <button v-if="ENTER[view.reason]" type="button" :class="PRIMARY" class="self-start" data-test="setup-enter" @click="enter">{{ t(ENTER[view.reason].label) }}</button>
  </section>
</template>

<script setup>
import { PRIMARY } from "@/features/accounts/hosts/fields/styles"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** For somebody who may not set up this host: who has to act, and the way in for whoever runs it. */
const props = defineProps({ view: { type: Object, required: true } })
const emit = defineEmits(["entered"])

const { t } = useI18n()
const auth = useAuthStore()
const ENTER = {
  admin_token: { label: "setup.guest.token", ask: () => auth.requestAdminToken() },
  sign_in: { label: "setup.guest.signIn", ask: () => auth.requestLogin() },
}

async function enter() {
  try {
    await ENTER[props.view.reason].ask()
  } catch {
    // The user closed the question.
    return
  }
  emit("entered")
}
</script>
