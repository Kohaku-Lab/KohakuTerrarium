<template>
  <KeptProgram v-if="source.kept" :source="source" @search="$emit('search')" />
  <ol v-else class="m-0 p-0 list-none flex flex-col gap-3" data-test="setup-program-steps">
    <li v-for="(step, i) in steps" :key="step" class="flex items-start gap-3">
      <span class="w-5 shrink-0 kt-text-caption leading-5 text-warm-500" aria-hidden="true">{{ i + 1 }}.</span>
      <div class="flex-1 min-w-0 flex flex-col items-start gap-1.5">
        <template v-if="step === 'install'">
          <p :class="HINT">{{ t("connect.install", { program: source.provider_name }) }}</p>
          <button type="button" :class="PRIMARY" data-control="setup.install" data-test="setup-install" @click="openExternal(source.page)"><span class="i-carbon-launch" aria-hidden="true" />{{ t("connect.install.open") }}</button>
        </template>
        <template v-else-if="step === 'command'">
          <p :class="HINT">{{ t("connect.signIn") }}</p>
          <div class="flex flex-wrap items-center gap-2">
            <code class="font-mono kt-text-code text-warm-800 dark:text-warm-100 select-all break-all">{{ source.command }}</code>
            <button type="button" :class="SECONDARY" data-control="setup.command" data-test="setup-command" @click="copy(source.command)">{{ t(copied ? "setup.copied" : "setup.copy") }}</button>
          </div>
        </template>
        <template v-else>
          <p :class="HINT">{{ t("connect.look") }}</p>
          <button type="button" :class="SECONDARY" :disabled="searching" data-control="setup.search" data-test="setup-look" @click="$emit('search')"><span v-if="searching" class="i-carbon-circle-dash animate-spin" aria-hidden="true" />{{ t("setup.search") }}</button>
        </template>
      </div>
    </li>
  </ol>
</template>

<script setup>
import { computed } from "vue"

import { HINT, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import KeptProgram from "@/features/setup/screen/sources/KeptProgram.vue"
import { useCopy } from "@/platform/clipboard/useCopy"
import { openExternal } from "@/platform/links/openLinks"
import { useI18n } from "@/platform/i18n/i18n"

/** What has to be done before the program of `source` can be used: outside KT, or here where KT keeps it itself. */
const props = defineProps({
  source: { type: Object, required: true },
  searching: { type: Boolean, default: false },
})
defineEmits(["search"])

const { t } = useI18n()
const { copied, copy } = useCopy()
const steps = computed(() => [...(props.source.here === false ? ["install"] : []), "command", "search"])
</script>
