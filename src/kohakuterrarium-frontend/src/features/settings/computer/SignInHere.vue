<template>
  <div class="h-[min(40rem,75vh)] rounded-lg border border-warm-200 dark:border-warm-700 kt-v2-b overflow-hidden" data-test="sign-in-here">
    <LiveScreen :stream="stream" place="browser">
      <template #head
        ><span class="min-w-0 truncate font-medium text-warm-700 dark:text-warm-200">{{ t("browser.logins.here") }}</span></template
      >
    </LiveScreen>
  </div>
</template>

<script setup>
import { ref } from "vue"

import LiveScreen from "@/features/session/side/screen/LiveScreen.vue"
import { signInPath, useScreenStream } from "@/features/session/side/screen/useScreenStream"
import { useI18n } from "@/platform/i18n/i18n"

/** The browser that keeps the logins on `node`, live, to sign in to websites on this page. */
const props = defineProps({ node: { type: String, required: true } })

const { t } = useI18n()
const stream = useScreenStream(ref(signInPath(props.node)))
</script>
