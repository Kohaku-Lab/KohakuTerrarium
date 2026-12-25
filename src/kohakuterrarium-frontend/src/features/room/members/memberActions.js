/** What can be done with one member of a channel, as rows of its menu or sheet. */

import { isCreatureBusy } from "@/features/session/model/creatures"
import { modeOf } from "@/features/room/model/useRoomMembers"

const MODES = ["both", "listen", "send"]

/** `chat` is the chat store: a member at work can be stopped there. */
export function memberActions({ people, name, t, chat, open }) {
  const member = people.members.value.find((m) => m.name === name)
  if (!member) return []
  const mode = modeOf(member)
  const works = isCreatureBusy(chat, member.key)
  return [
    ...(works
      ? [{ id: "stop", label: t("room.stop", { name }), run: () => chat.interrupt(member.key) }]
      : []),
    ...MODES.map((id, at) => ({
      id,
      line: works && !at,
      label: t(`room.mode.${id}`),
      on: id === mode,
      run: () => people.setMode(name, id),
    })),
    { id: "open", label: t("room.openChat", { name }), line: true, run: open },
    { id: "leave", label: t("room.leave"), danger: true, run: () => people.leave(name) },
  ]
}
