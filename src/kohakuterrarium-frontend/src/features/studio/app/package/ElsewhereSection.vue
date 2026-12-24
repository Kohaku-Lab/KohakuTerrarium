<template>
  <section v-if="linked || canMake" data-test="studio-elsewhere">
    <h2 class="kt-text-body font-semibold text-warm-800 dark:text-warm-100">{{ t("studioApp.away.title") }}</h2>
    <PackageAway v-if="linked" class="mt-3 max-w-2xl" :root="ws.root" />
    <template v-else>
      <p class="kt-text-caption text-warm-500 mt-0.5 mb-3 max-w-2xl">{{ t("studioApp.away.hint") }}</p>
      <button type="button" class="kt-v2-edge kt-v2-panel h-8 px-3 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center gap-1.5" data-test="studio-make-package" @click="making = true"><span class="i-carbon-box" />{{ t("studioApp.away.make") }}</button>
    </template>
    <MakePackageDialog v-if="making" @close="making = false" />
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import MakePackageDialog from "@/features/studio/app/package/MakePackageDialog.vue"
import PackageAway from "@/features/studio/app/package/PackageAway.vue"
import { packageParts } from "@/features/studio/app/package/packageParts"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * How what is made in this workspace gets to another computer: the local project and a
 * plain folder can become a package, and a package linked to its folder is one already.
 */
const { t } = useI18n()
const ws = useStudioWorkspaceStore()
const auth = useAuthStore()
const making = ref(false)

const linked = computed(() => !!ws.summary?.package?.linked)
const canMake = computed(() => auth.mayChangeHost && !ws.summary?.package && packageParts(ws.summary).length > 0)
</script>
