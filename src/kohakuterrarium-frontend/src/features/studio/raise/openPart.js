/** Which part of a creature is open on its page; it stays while the user is elsewhere. */

const open = new Map()

export function leavePart(name, id) {
  if (id) open.set(name, id)
  else open.delete(name)
}

export const takePart = (name) => open.get(name) || ""
