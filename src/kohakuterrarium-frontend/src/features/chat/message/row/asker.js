/** The text that says who sent a message of the user: they themselves, or the keeper of a creature in its trial. */
export const askerKey = (message) => (message.way === "keeper" ? "chat.byKeeper" : "chat.you")
