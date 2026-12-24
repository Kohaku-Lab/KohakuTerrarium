/** The program of another company that a way in needs, and what fetching it means. */

export const megabytes = (bytes) => Math.round(bytes / 1e6)

/** What the button downloads, from where, how large, and whose terms apply. */
export const aboutDownload = ({ name, source, size }, t) =>
  t("remote.download.about", { name, source, size: megabytes(size) })
