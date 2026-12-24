<template>
  <section class="card p-4 flex flex-col gap-3" data-test="account-reach">
    <h3 class="font-medium text-warm-700 dark:text-warm-200">{{ t("kinds.audit") }}</h3>
    <p v-if="error" class="kt-text-caption text-coral" role="alert">{{ error }}</p>
    <div v-for="group in groups" :key="group.title">
      <div class="kt-text-caption text-warm-500">{{ t(group.title) }}</div>
      <ul v-if="group.users.length" class="flex flex-col gap-1 mt-1">
        <li v-for="user in group.users" :key="user.id" class="flex items-start gap-2 kt-text-body" :data-test="`reach-${user.username}`">
          <span class="font-mono">{{ user.username }}</span>
          <KindLabel :account="user" />
        </li>
      </ul>
      <p v-else class="kt-text-caption text-warm-400 italic mt-1">{{ t("kinds.nobody") }}</p>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import KindLabel from "@/features/accounts/admin/KindLabel.vue"
import { isLimited } from "@/features/accounts/admin/accountKind"
import { useAdminStore } from "@/features/accounts/store/admin"
import { refusalText } from "@/features/accounts/refusal"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/accountsTexts"

/** Which accounts can in effect read everything on the host, and which are limited. */
const admin = useAdminStore()
const { t } = useI18n()
const error = ref("")
const active = computed(() => admin.users.filter((user) => user.is_active))
const groups = computed(() => [
  { title: "kinds.auditTrusted", users: active.value.filter((user) => !isLimited(user)) },
  { title: "kinds.auditLimited", users: active.value.filter(isLimited) },
])

admin.fetchUsers().catch((err) => (error.value = refusalText(err, t)))
</script>
