<template>
  <template v-if="ask?.tool">
    <b class="font-semibold">{{ item.who }}</b
    ><template v-if="ask.subagent"> ({{ ask.subagent }})</template> {{ t("touch.ask.wantsToRun") }} <b class="font-semibold">{{ ask.tool }}</b>
  </template>
  <template v-else
    ><b class="font-semibold">{{ item.who }}</b> {{ t(ask ? "touch.ask.asksYou" : "touch.ask.waits") }}</template
  >
</template>

<script setup>
import { computed } from "vue"

import { askOf } from "@/components/shell/touch/waiting/approval"
import { useI18n } from "@/utils/i18n"

/** Who waits and for what, as one line of text. */
const props = defineProps({ item: { type: Object, required: true } })
const { t } = useI18n()
const ask = computed(() => askOf(props.item))
</script>
