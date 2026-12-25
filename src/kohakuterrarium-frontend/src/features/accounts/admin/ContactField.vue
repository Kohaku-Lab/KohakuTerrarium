<template>
  <form class="card p-4 flex flex-col gap-2" data-test="contact" @submit.prevent="save">
    <label :for="fieldId" class="font-medium text-warm-700 dark:text-warm-200">{{ t("contact.title") }}</label>
    <p :id="hintId" class="kt-text-caption text-warm-400">{{ t("contact.hint") }}</p>
    <div class="flex items-center gap-2 max-w-xl">
      <input :id="fieldId" v-model="contact" type="text" maxlength="200" autocomplete="off" class="input-field min-w-0" :aria-describedby="hintId" :placeholder="t('contact.placeholder')" data-test="contact-text" />
      <el-button class="shrink-0 !h-auto self-stretch" size="small" native-type="submit" :loading="busy" :disabled="contact.trim() === auth.contact" data-test="contact-save">{{ t("common.save") }}</el-button>
    </div>
  </form>
</template>

<script setup>
import { ref, useId, watch } from "vue"
import { ElButton, ElMessage } from "element-plus"

import { refusalText } from "@/features/accounts/refusal"
import { authApi } from "@/features/accounts/store/authApi"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"

/** The line that tells everybody else whom to ask. */
const auth = useAuthStore()
const { t } = useI18n()
const fieldId = useId()
const hintId = useId()
const contact = ref("")
const busy = ref(false)

watch(
  () => auth.contact,
  (now) => (contact.value = now),
  { immediate: true },
)

async function save() {
  if (busy.value) return
  busy.value = true
  try {
    await authApi.setContact(contact.value)
    await auth.check()
    ElMessage.success(t("contact.saved"))
  } catch (err) {
    ElMessage.error(refusalText(err, t))
  } finally {
    busy.value = false
  }
}
</script>
