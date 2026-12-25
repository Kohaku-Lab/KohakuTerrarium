/** What can be done with one member of a channel, as rows of its menu or sheet. */

import { isCreatureBusy } from "@/features/session/model/creatures"
import { modeOf } from "@/features/room/model/useRoomMembers"

const MODES = ["both", "listen", "send"]

/** `chat` is the chat store: a member at work can be stopped there. `say` has the texts of the whole page. */
export function memberActions({ people, name, t, say, chat, open }) {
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
    ...(member.listens
      ? [
          {
            id: "reading",
            label: say("attention.whenItReads"),
            line: true,
            on: people.reading.value === name,
            run: () => (people.reading.value = people.reading.value === name ? "" : name),
          },
        ]
      : []),
    { id: "open", label: t("room.openChat", { name }), line: !member.listens, run: open },
    { id: "leave", label: t("room.leave"), danger: true, run: () => people.leave(name) },
  ]
}
