/** What can be done with one member of a channel, as rows of its menu or sheet. */

import { modeOf } from "@/features/room/model/useRoomMembers"

const MODES = ["both", "listen", "send"]

export function memberActions({ people, name, t, open }) {
  const member = people.members.value.find((m) => m.name === name)
  if (!member) return []
  const mode = modeOf(member)
  return [
    ...MODES.map((id) => ({
      id,
      label: t(`room.mode.${id}`),
      on: id === mode,
      run: () => people.setMode(name, id),
    })),
    { id: "open", label: t("room.openChat", { name }), line: true, run: open },
    { id: "leave", label: t("room.leave"), danger: true, run: () => people.leave(name) },
  ]
}
