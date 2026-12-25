<template>
  <AppSheet v-if="isCompact" :title="t('give.to')" test-id="give-dialog" body-class="px-4 py-3" @close="close" @back="close">
    <GiveChoice v-model="to" :what="what" :outside="outside" :fault="fault" touch />
    <template #footer
      ><button type="button" class="w-full min-h-12 px-4 rounded-xl border-0 bg-iolite text-white active:bg-iolite-shadow kt-text-emphasis font-semibold flex items-center justify-center gap-2 disabled:opacity-50" :disabled="!to || busy || !outside" data-test="give-now" @click="give"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-share'" />{{ label }}</button></template
    >
  </AppSheet>
  <Teleport v-else to="body">
    <ModalShell class="kt-v2" :title="t('give.to')" data-test="give-dialog" @close="close">
      <GiveChoice v-model="to" :what="what" :outside="outside" :fault="fault" />
      <template #footer>
        <div class="flex justify-end gap-2">
          <button type="button" class="btn-secondary" @click="close">{{ t("common.cancel") }}</button>
          <button type="button" class="btn-primary flex items-center gap-1.5 disabled:opacity-50" :disabled="!to || busy || !outside" data-test="give-now" @click="give"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-share'" />{{ label }}</button>
        </div>
      </template>
    </ModalShell>
  </Teleport>
</template>

<script setup>
import { computed, ref } from "vue"

import ModalShell from "@/design/ModalShell.vue"
import AppSheet from "@/design/sheet/AppSheet.vue"
import { useNotificationsStore } from "@/features/attention/store/notifications"
import GiveChoice from "@/features/accounts/giving/GiveChoice.vue"
import { useGivenStore } from "@/features/accounts/giving/given"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks who gets a copy of `what` of the store's `asking`, and gives it. */
const { t } = useI18n()
const { isCompact } = useDensity()
const store = useGivenStore()
const notifications = useNotificationsStore()

const what = store.asking
const to = ref(store.people.length === 1 ? store.people[0] : "")
const busy = ref(false)
// What comes from outside the folder; null until that is known.
const outside = ref(null)
const fault = ref("")
const label = computed(() => t(busy.value ? "give.copying" : "give.send"))

store.loadPeople().catch(() => {})
what.look().then(
  (names) => (outside.value = names),
  () => {
    outside.value = []
    fault.value = t("give.unknown")
  },
)

function close() {
  if (store.asking === what) store.ask(null)
}

async function give() {
  busy.value = true
  fault.value = ""
  try {
    const { to: name, left, pictures, away } = await what.give(to.value)
    const without = [left.length && t("give.left", { parts: left.join(", ") }), pictures.length && t("give.pictures", { names: pictures.join(", ") }), away && t("give.away", { machine: away })].filter(Boolean)
    notifications.push({ level: "ok", title: t("give.done", { name }), body: [what.title, ...without].join("\n"), ...(without.length ? { timeoutMs: 0 } : {}) })
    close()
  } catch (error) {
    fault.value = t("give.failed", { error: apiErrorDetail(error) })
  } finally {
    busy.value = false
  }
}
</script>
