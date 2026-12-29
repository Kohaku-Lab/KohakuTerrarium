<template>
  <div class="kt-v2-card px-4 py-3 flex flex-col items-start gap-2" role="alert" data-test="knows-code">
    <p class="m-0 kt-text-body text-amber-shadow dark:text-amber-light">{{ t("afar.paired.knows", { name: machine.name }) }}</p>
    <KButton size="sm" variant="primary" :disabled="joining.busy" data-control="afar.new-code" data-action="new-code" @click="renew">{{ t("joining.code.renew") }}</KButton>
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import { useI18n } from "@/platform/i18n/i18n"

/** After a paired computer was removed that can still come in with the pass code: the way to end that. */
const props = defineProps({ machine: { type: Object, required: true } })
const emit = defineEmits(["done"])

const { t } = useI18n()
const joining = useJoiningStore()

async function renew() {
  if (!(await joining.renewFor(props.machine.account ?? undefined))) return ElMessage.error(t("joining.failed", { message: joining.refused.message }))
  emit("done")
  ElMessage.success(t("joining.code.renewed"))
}
</script>
