/**
 * What agents outside KT write to the user. Their conversations (`guestTabs`, set by the
 * session) count as unread while another one is on screen, like a channel.
 */

// A guest's own chat also shows what it told others, with the name in front.
const TO_OTHERS = /^\s*[@#]\S/

export const guestWordsActions = {
  /** The turn that ended in `tab` said `text`. */
  noteGuestWords(tab, text) {
    if (!this.guestTabs.includes(tab) || this.visibleTabs.includes(tab)) return
    if (!text?.trim() || TO_OTHERS.test(text)) return
    this.unreadCounts[tab] = (this.unreadCounts[tab] || 0) + 1
  },
}
