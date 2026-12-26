const escape = (text) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;')

/** Words as HTML: `code`, **bold** and [text](address); an address that starts with `/` gets the language `code` in front. */
export const markup = (text, code) =>
  escape(text)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, words, address) => `<a href="${address.startsWith('/') ? `/${code}${address.replace(/^\/(?=#|$)/, '')}` : address}">${words}</a>`)
