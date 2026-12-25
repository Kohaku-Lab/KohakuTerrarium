import { provide } from "vue"

import { BECOME_TWO } from "@/features/chat/message/messageActions"
import { askForBud } from "@/features/budding/asked"

/** Lets the creatures of session `ctx` become two from one of their answers in the chat below. */
export function provideBecomeTwo(ctx) {
  const named = (name) => ctx.instance.value?.creatures?.find((one) => one.name === name)
  provide(BECOME_TWO, {
    offered: (name) => ctx.canBecomeTwo(named(name)),
    from: ({ agent, ...place }) => ctx.becomeTwo(named(agent), place),
  })
}

/** Lets a creature of session `ctx` become two and opens the chat with the new one. */
export function becomeTwoIn(ctx, creature, place = {}) {
  askForBud(ctx.sessionId.value, creature, {
    ...place,
    then: async (made) => {
      await ctx.refresh()
      ctx.showConversation(made.name)
      if (ctx.phone.value) ctx.setTab("chat")
    },
  })
}
