<template>
  <SettingsGroup v-if="shows" data-place="phone-permits" data-test="phone-permits">
    <SettingsRow :title="t('phone.permits')" :hint="t('phone.permits.hint')">
      <template #detail>
        <ul class="list-none m-0 mt-2 p-0 flex flex-col gap-1.5">
          <li v-for="one in WHAT" :key="one" class="flex items-center gap-2 kt-text-caption" :data-test="`phone-permit-${one}`" :data-granted="!!granted[one]">
            <span class="shrink-0" :class="granted[one] ? 'i-carbon-checkmark text-aquamarine-shadow dark:text-aquamarine-light' : 'i-carbon-subtract text-warm-500'" aria-hidden="true" />
            <span :class="granted[one] ? 'text-warm-800 dark:text-warm-100' : 'text-warm-500'">{{ t(granted[one] ? "phone.permits.yes" : "phone.permits.no", { what: t(`phone.permits.${one}`) }) }}</span>
          </li>
        </ul>
      </template>
      <KButton size="sm" data-test="phone-permits-change" @click="hand('permitSettings')">{{ t("phone.permits.change") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { onThisPhone } from "@/platform/device/phoneApp"
import { hand } from "@/platform/device/phoneHands"
import { useI18n } from "@/platform/i18n/i18n"

/** On the page of the KT on this phone: what Android lets the app use, and so the code of its creatures. */
const { t } = useI18n()
const WHAT = ["notifications", "camera", "microphone", "location"]

const granted = ref(onThisPhone() ? hand("permits") : {})
// An app from before knows nothing of it.
const shows = "microphone" in granted.value

// The user comes back from the settings of Android, or from its question.
const look = () => document.visibilityState === "visible" && (granted.value = hand("permits"))
onMounted(() => {
  if (!shows) return
  document.addEventListener("visibilitychange", look)
  window.addEventListener("focus", look)
})
onBeforeUnmount(() => {
  document.removeEventListener("visibilitychange", look)
  window.removeEventListener("focus", look)
})
</script>
