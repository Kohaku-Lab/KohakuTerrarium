/** What an account may do, as the forms of the administrators' page hold it. */

export const TRUSTED = "trusted"
export const LIMITED = "limited"

/** The form of a new account, or of ``account`` (a user or an invitation). */
export function kindForm(account = {}) {
  return { kind: account.kind || TRUSTED, folders: (account.folders || []).join("\n") }
}

/** The form as the host takes it: one folder per line that is not empty. */
export function kindRequest({ kind, folders }) {
  const lines = folders.split("\n").map((line) => line.trim())
  return { kind, folders: lines.filter(Boolean) }
}

export const isLimited = (account) => account.role !== "admin" && account.kind === LIMITED
