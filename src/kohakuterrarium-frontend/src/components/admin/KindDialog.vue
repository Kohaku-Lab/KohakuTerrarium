<template>
  <el-dialog :model-value="!!account" :title="t('kinds.edit', { username: account?.username || '' })" width="460px" align-center @update:model-value="emit('close')">
    <div class="flex flex-col gap-2 text-[13px]">
      <KindChoice v-model="form" />
      <p v-if="changed" class="text-[12px] text-amber" data-test="kind-effect">{{ t(form.kind === LIMITED ? "kinds.stops" : "kinds.opens") }}</p>
      <p v-if="error" class="text-[12px] text-coral" role="alert">{{ error }}</p>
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

import KindChoice from "@/components/admin/KindChoice.vue"
import { kindForm, kindRequest, LIMITED } from "@/components/admin/accountKind"
import { useAdminStore } from "@/stores/admin"
import { apiErrorDetail } from "@/utils/apiErrors"
import { useI18n } from "@/utils/i18n"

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
    error.value = apiErrorDetail(err)
  } finally {
    busy.value = false
  }
}
</script>
