/** Who last changed a note, for people; "" for the creature whose memory it is. */
export function authorName(by, t) {
  const [kind, name] = String(by || "").split(":")
  if (kind === "subagent") return t("memory.by.subagent", { name })
  return ["user", "code", "earlier"].includes(kind) ? t(`memory.by.${kind}`) : ""
}
