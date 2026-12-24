import { computed } from "vue"

/** The names of the machines of the session in `chat` that are away, for one line; "" when none is. */
export const machinesAway = (chat) =>
  computed(() => {
    const away = chat.awayMachine ? [chat.awayMachine] : Object.values(chat.awayByTab || {})
    return [...new Set(away)].join(", ")
  })
