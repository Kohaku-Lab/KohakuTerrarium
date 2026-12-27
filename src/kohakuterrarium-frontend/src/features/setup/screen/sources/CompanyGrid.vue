<template>
  <div class="grid gap-2 [grid-auto-flow:dense] [grid-template-columns:repeat(auto-fill,minmax(min(8rem,calc(50%-0.25rem)),1fr))]" data-test="companies">
    <template v-for="company in companies" :key="company.id">
      <button type="button" class="kt-v2-card min-h-11 px-3 py-2 kt-text-body font-medium text-left text-warm-800 dark:text-warm-100 hover:bg-warm-200/60 dark:hover:bg-warm-800/60 [word-break:keep-all] [overflow-wrap:anywhere]" :class="open === company.id && '!border-iolite'" :aria-expanded="open === company.id" :data-place="places ? `provider:${company.id}` : null" :data-control="`setup.way:key:${company.id}`" :data-control-as="`key.edit:${company.id}`" :data-test="`company-${company.id}`" @click="$emit('update:open', open === company.id ? '' : company.id)">
        {{ company.name }}
      </button>
      <div v-if="open === company.id" class="kt-v2-card col-span-full p-4">
        <CompanyKey :company="company" :sign-in="signIns[company.id]" @send="$emit('send', company, $event)" @sign-in="$emit('sign-in', $event)"><slot /></CompanyKey>
      </div>
    </template>
  </div>
</template>

<script setup>
import CompanyKey from "@/features/setup/screen/sources/CompanyKey.vue"

/**
 * Companies whose models one uses with a key, each by its name. The one that is `open` shows the
 * place for its key below its row. `signIns` are the ways to sign in instead, by company. Emits
 * `send` with a company and its key. With `places` a link finds each under `provider:ID`.
 */
defineProps({
  companies: { type: Array, required: true },
  open: { type: String, default: "" },
  signIns: { type: Object, default: () => ({}) },
  places: Boolean,
})
defineEmits(["update:open", "send", "sign-in"])
</script>
