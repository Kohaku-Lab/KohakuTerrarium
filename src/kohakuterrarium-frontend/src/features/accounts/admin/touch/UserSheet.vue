<template>
  <AppSheet :title="user.username" test-id="user-sheet" @close="$emit('close')">
    <div class="px-4 pt-2.5 pb-3 flex flex-col gap-1 text-[13px] leading-[19px] text-warm-600 dark:text-warm-400">
      <KindLabel :account="user" />
      <p v-for="line in about" :key="line" class="m-0">{{ line }}</p>
    </div>
    <h3 id="user-role" :class="CAPTION" class="kt-v2-line border-t">{{ t("admin.users.role") }}</h3>
    <div class="kt-v2-edge mx-4 mb-3 flex rounded-xl border overflow-hidden" role="radiogroup" aria-labelledby="user-role">
      <button v-for="role in ['user', 'admin']" :key="role" type="button" role="radio" :aria-checked="user.role === role" class="flex-1 min-h-11 px-2 text-[14.5px]" :class="user.role === role ? 'bg-iolite text-white' : 'text-warm-700 dark:text-warm-200'" :data-test="`user-role-${role}`" @click="$emit('role', role)">{{ t(`kinds.${role}`) }}</button>
    </div>
    <button v-if="user.role !== 'admin'" type="button" :class="SHEET_ROW" data-test="user-access" @click="$emit('access')"><span :class="SHEET_ICON" class="i-carbon-edit" />{{ t("kinds.title") }}</button>
    <button v-if="!own" type="button" :class="SHEET_ROW" data-test="user-password" @click="$emit('password')"><span :class="SHEET_ICON" class="i-carbon-password" />{{ t("admin.users.newPassword") }}</button>
    <button type="button" :class="SHEET_ROW" class="!text-coral-shadow dark:!text-coral-light" data-test="user-delete" @click="$emit('delete')"><span :class="SHEET_ICON" class="i-carbon-trash-can !text-coral" />{{ t("admin.users.delete") }}</button>
  </AppSheet>
</template>

<script setup>
import AppSheet from "@/design/sheet/AppSheet.vue"
import KindLabel from "@/features/accounts/admin/KindLabel.vue"
import { CAPTION, SHEET_ICON, SHEET_ROW } from "@/features/history/list/touch/look"
import { useI18n } from "@/platform/i18n/i18n"

/** One account opened from its row on a touch screen: all of it, its role, what it may do, and deleting it. */
defineProps({
  user: { type: Object, required: true },
  about: { type: Array, default: () => [] },
  /** Whether it is the account of whoever looks. */
  own: { type: Boolean, default: false },
})
defineEmits(["close", "role", "access", "password", "delete"])
const { t } = useI18n()
</script>
