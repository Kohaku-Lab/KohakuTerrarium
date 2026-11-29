<template>
  <!-- The owning window's one-line note that the creature proposed a view change. -->
  <div class="flex items-center gap-1.5 px-1 text-[11px] text-warm-400" data-test="view-stub">
    <span class="i-carbon-magic-wand" />
    <span>{{ title ? t("viewProposal.stub", { title }) : t("viewProposal.stubUnknown") }}</span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { proposalTitle } from "./viewController.js"
import { useI18n } from "@/utils/i18n"

const props = defineProps({ widget: { type: Object, required: true }, host: { type: Object, default: null } })

const { t } = useI18n()

const title = computed(() => proposalTitle(props.widget))
</script>
