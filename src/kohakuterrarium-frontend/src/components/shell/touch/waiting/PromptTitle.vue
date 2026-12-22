<template>
  <template v-if="approval">
    <b class="font-semibold">{{ item.who }}</b
    ><template v-if="approval.subagent"> ({{ approval.subagent }})</template> {{ t("touch.ask.wantsToRun") }} <b class="font-semibold">{{ approval.tool }}</b>
  </template>
  <template v-else
    ><b class="font-semibold">{{ item.who }}</b> {{ t(item.message ? "touch.ask.asksYou" : "touch.ask.waits") }}</template
  >
</template>

<script setup>
import { computed } from "vue"

import { approvalOf } from "@/components/shell/touch/waiting/approval"
import { useI18n } from "@/utils/i18n"

/** Who waits and for what, as one line of text. */
const props = defineProps({ item: { type: Object, required: true } })
const { t } = useI18n()
const approval = computed(() => approvalOf(props.item.message))
</script>
