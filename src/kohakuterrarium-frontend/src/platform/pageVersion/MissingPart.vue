<template>
  <div class="kt-tap h-full min-h-24 w-full flex flex-col items-center justify-center gap-3 p-4 text-center kt-text-body text-warm-600 dark:text-warm-300" role="alert" data-test="missing-part">
    <p>{{ losing ? t("update.unsaved", { what: losing }) : pageIsOld ? t("update.partOld") : t("update.partFailed") }}</p>
    <div class="flex items-center gap-2">
      <button class="btn-primary" data-test="missing-part-reload" @click="reload">{{ losing ? t("update.reloadAnyway") : t("update.reload") }}</button>
      <button v-if="losing" class="btn-ghost" @click="stay">{{ t("update.stay") }}</button>
    </div>
  </div>
</template>

<script setup>
import { useReload } from "@/platform/pageVersion/useReload"
import { pageIsOld } from "@/platform/pageVersion/pageVersion"
import { useSharedT } from "@/platform/i18n/sharedT"

defineOptions({ inheritAttrs: false })

const t = useSharedT()
const { losing, reload, stay } = useReload()
</script>
