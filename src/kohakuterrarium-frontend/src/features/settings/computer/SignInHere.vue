<template>
  <div ref="rootEl" class="h-[min(40rem,75vh)] rounded-lg border border-warm-200 dark:border-warm-700 kt-v2-b overflow-hidden" data-test="sign-in-here">
    <LiveScreen :stream="stream" place="browser" address-first>
      <template #head
        ><span class="min-w-0 truncate font-medium text-warm-700 dark:text-warm-200">{{ t("browser.logins.here") }}</span
        ><KButton class="order-last" size="sm" variant="primary" data-action="signed-in-here" @click="$emit('done')">{{ t("browser.logins.hereDone") }}</KButton></template
      >
    </LiveScreen>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import LiveScreen from "@/features/session/side/screen/LiveScreen.vue"
import { signInPath, useScreenStream } from "@/features/session/side/screen/useScreenStream"
import { useI18n } from "@/platform/i18n/i18n"
import { smoothScroll } from "@/platform/device/motion"

/** The browser that keeps the logins on `node`, live, to sign in to websites on this page; `done` when the user is. */
const props = defineProps({ node: { type: String, required: true } })
defineEmits(["done"])

const { t } = useI18n()
const rootEl = ref(null)
const stream = useScreenStream(ref(signInPath(props.node)))
// It opens below its button, mostly beyond the edge of the window.
onMounted(() => rootEl.value.scrollIntoView?.({ block: "nearest", behavior: smoothScroll() }))
</script>
