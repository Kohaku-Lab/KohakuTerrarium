<template>
  <AppSheet v-if="isCompact" :title="title" test-id="bud-dialog" body-class="px-4 py-3" @close="close" @back="close">
    <BudForm v-model="form" :before="before" :asked="asked" :fault="fault" touch />
    <template v-if="ready" #footer>
      <button type="button" class="w-full min-h-12 px-4 rounded-xl border-0 bg-iolite text-white active:bg-iolite-shadow kt-text-emphasis font-semibold flex items-center justify-center gap-2 disabled:opacity-50" :disabled="busy" data-test="bud-make" @click="make"><span :class="busy ? WORKING : SPROUT" />{{ t("budding.make") }}</button>
    </template>
  </AppSheet>
  <Teleport v-else to="body">
    <ModalShell class="kt-v2" :title="title" data-test="bud-dialog" @close="close">
      <BudForm v-model="form" :before="before" :asked="asked" :fault="fault" />
      <template #footer>
        <div class="flex justify-end gap-2">
          <button type="button" class="btn-secondary" @click="close">{{ t(ready ? "common.cancel" : "common.close") }}</button>
          <button v-if="ready" type="button" class="btn-primary flex items-center gap-1.5 disabled:opacity-50" :disabled="busy" data-test="bud-make" @click="make"><span :class="busy ? WORKING : SPROUT" />{{ t("budding.make") }}</button>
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
import BudForm from "@/features/budding/BudForm.vue"
import { buddingAPI } from "@/features/budding/api"
import { budAsked } from "@/features/budding/asked"
import { useInstancesStore } from "@/features/shell/store/instances"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks how the creature of `budAsked` shall become two, and does it. */
const WORKING = "i-carbon-circle-dash animate-spin"
const SPROUT = "i-carbon-sprout"

const { t } = useI18n()
const { isCompact } = useDensity()
const notify = useNotificationsStore()

const asked = budAsked.value
const title = t("budding.title", { name: asked.name })
const form = ref({ name: "", folder: "own", task: "", word: "" })
// What the server says of it: null until it answers.
const before = ref(null)
const busy = ref(false)
const fault = ref("")
const ready = computed(() => !!before.value && !before.value.cannot)

buddingAPI.before(asked.sessionId, asked.id).then(
  (said) => {
    before.value = said
    form.value = { ...form.value, name: said.name || "", folder: said.same_folder ? "same" : "own" }
  },
  (error) => (fault.value = apiErrorDetail(error)),
)

function close() {
  if (budAsked.value === asked) budAsked.value = null
}

async function make() {
  if (busy.value) return
  busy.value = true
  fault.value = ""
  try {
    const { turn = null, branch = null } = asked
    const made = await buddingAPI.make(asked.sessionId, asked.id, { ...form.value, turn, branch })
    const where = made.branch && t("budding.worksIn", { name: made.name, branch: made.branch })
    const left = made.left && t("budding.left", { count: made.left })
    notify.push({ level: left ? "warn" : "ok", title: t("budding.made", { name: made.name }), body: [where, left].filter(Boolean).join("\n"), ...(left ? { timeoutMs: 0 } : {}) })
    close()
    void useInstancesStore().fetchOne(asked.sessionId)
    await asked.then?.(made)
  } catch (error) {
    fault.value = apiErrorDetail(error)
  } finally {
    busy.value = false
  }
}
</script>
