<template>
  <el-dialog :model-value="!!account" :title="t('kinds.edit', { username: account?.username || '' })" width="460px" align-center @update:model-value="emit('close')">
    <div class="flex flex-col gap-2 kt-text-body">
      <KindChoice v-model="form" />
      <p v-if="changed" class="kt-text-caption text-amber" data-test="kind-effect">{{ t(form.kind === LIMITED ? "kinds.stops" : "kinds.opens") }}</p>
      <p v-if="error" class="kt-text-caption text-coral" role="alert">{{ error }}</p>
    </div>
    <template #footer>
      <el-button size="small" @click="emit('close')">{{ t("common.cancel") }}</el-button>
      <el-button size="small" type="primary" :loading="busy" data-test="kind-save" @click="save">{{ t("common.save") }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElButton, ElDialog, ElMessage } from "element-plus"

import KindChoice from "@/features/accounts/admin/KindChoice.vue"
import { kindForm, kindRequest, LIMITED } from "@/features/accounts/admin/accountKind"
import { useAdminStore } from "@/features/accounts/store/admin"
import { refusalText } from "@/features/accounts/refusal"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"

/** Changes what ``account`` may do and says what that does to its creatures. */
const props = defineProps({ account: { type: Object, default: null } })
const emit = defineEmits(["close"])
const admin = useAdminStore()
const { t } = useI18n()
const form = ref(kindForm())
const error = ref("")
const busy = ref(false)
const changed = computed(() => !!props.account && form.value.kind !== kindForm(props.account).kind)

watch(
  () => props.account,
  (account) => {
    form.value = kindForm(account || {})
    error.value = ""
  },
  { immediate: true },
)

async function save() {
  busy.value = true
  error.value = ""
  try {
    await admin.patchUser(props.account.id, kindRequest(form.value))
    ElMessage.success(t("kinds.saved"))
    emit("close")
  } catch (err) {
    error.value = refusalText(err, t)
  } finally {
    busy.value = false
  }
}
</script>
