/** Who sent a message of the user: another person who gave the session, they themselves, or the keeper of a creature in its trial. */
export const askerOf = (message, t) =>
  message.saidBy || t(message.way === "keeper" ? "chat.byKeeper" : "chat.you")

/** That a turn was stopped, and by whom. */
export const stopperOf = (message, t) =>
  message.saidBy ? t("chat.row.stoppedBy", { name: message.saidBy }) : t("chat.row.stoppedByYou")
