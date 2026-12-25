import { computed } from "vue"
import { ElMessage } from "element-plus"

import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"

const NEWS = ["user", "assistant", "error", "trigger"]

/** Which ended turn of a conversation can go on beyond its limit (its row's id), and what has it go on. */
export function useMoreAllowed({ messages, processing, sessionId, creature }) {
  const last = computed(() => {
    if (processing.value || !creature.value) return null
    const row = messages.value?.findLast((one) => NEWS.includes(one.role))
    return row?.stopParts?.more ? row.id : null
  })
  async function goOn() {
    try {
      await terrariumAPI.goOn(sessionId(), creature.value.creature_id, { more: true })
    } catch (err) {
      ElMessage.error(apiErrorDetail(err))
    }
  }
  return { last, goOn }
}
