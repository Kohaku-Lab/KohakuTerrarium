<template>
  <LaterDialog v-model="open" :title="t('deepLink.install.title')" width="440px" align-center :close-on-click-modal="!busy" data-test="deep-link-install">
    <div class="flex flex-col gap-2 kt-text-body text-warm-700 dark:text-warm-300">
      <div>{{ t("deepLink.install.body") }}</div>
      <code class="px-2 py-1 rounded bg-warm-100 dark:bg-warm-800 font-mono kt-text-code" data-test="deep-link-spec">{{ spec }}</code>
      <div class="kt-text-caption text-warm-500">{{ t("deepLink.install.warning") }}</div>
      <div v-if="state === 'done'" class="text-sage-ink kt-text-caption" data-test="deep-link-done">{{ t("deepLink.install.done") }}</div>
      <InstallNotes v-if="notes.length" :notes="notes" />
      <div v-if="state === 'failed'" class="text-coral kt-text-caption" data-test="deep-link-failed">{{ message || t("deepLink.install.failed") }}</div>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <el-button data-test="deep-link-cancel" :disabled="busy" @click="open = false">{{ state === "done" ? t("deepLink.install.close") : t("deepLink.install.cancel") }}</el-button>
        <el-button v-if="state !== 'done'" type="primary" data-test="deep-link-confirm" :loading="busy" @click="confirm">{{ t("deepLink.install.confirm") }}</el-button>
      </div>
    </template>
  </LaterDialog>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import InstallNotes from "@/features/catalog/InstallNotes.vue"
import LaterDialog from "@/design/dialog/LaterDialog.vue"
import { useMarketplaceStore } from "@/features/catalog/store/marketplace"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks before the package of a `kt://install` link is installed; `asked` is `{ spec }` of the newest link. */
const props = defineProps({ asked: { type: Object, required: true } })
// Only what stands in for this window while it loads is closed by the page.
defineEmits(["close"])

const { t } = useI18n()
const marketplace = useMarketplaceStore()
const open = ref(false)
const spec = ref("")
const state = ref("idle")
const message = ref("")
const notes = ref([])
const busy = computed(() => state.value === "installing")

function ask({ spec: next }) {
  if (busy.value) return
  spec.value = next
  state.value = "idle"
  message.value = ""
  notes.value = []
  open.value = true
}

watch(() => props.asked, ask, { immediate: true })

async function confirm() {
  state.value = "installing"
  message.value = ""
  try {
    notes.value = (await marketplace.install(spec.value)).notes || []
    state.value = "done"
  } catch (error) {
    state.value = "failed"
    message.value = error?.response?.data?.detail || ""
  }
}
</script>
