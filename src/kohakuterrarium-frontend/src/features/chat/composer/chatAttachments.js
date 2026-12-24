import { snapshotContent } from "../message/contentSnapshot.js"
import { fitPicture } from "../message/pictureFit.js"

// What one message carries itself; files beyond it are saved in the working folder.
const MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
const MAX_IMAGE_BYTES = 5 * 1024 * 1024
// What every model that sees pictures takes.
const PICTURE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"]

function clonePart(part) {
  return snapshotContent(part || {})
}

function cloneContent(content) {
  if (typeof content === "string") return content
  if (!Array.isArray(content)) return content
  return snapshotContent(content)
}

function partName(part) {
  if (part?.type === "image_url") {
    return part.meta?.source_name || part.meta?.revised_prompt || "image"
  }
  if (part?.type === "file") {
    return part.file?.name || part.file?.path || "file"
  }
  return "attachment"
}

export function formatBytes(bytes) {
  if (bytes >= 1024 ** 3) return (bytes / 1024 ** 3).toFixed(1) + " GB"
  if (bytes >= 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + " MB"
  if (bytes >= 1024) return (bytes / 1024).toFixed(1) + " KB"
  return bytes + " B"
}

/** What to tell the user about a file that was not taken. */
export function attachmentErrorText(error, t) {
  if (error.code === "too-large")
    return t("chat.attachmentTooLarge", {
      name: error.name,
      size: formatBytes(error.size),
      limit: formatBytes(error.limit),
    })
  if (error.code === "folder") return t("chat.given.folder", { name: error.name })
  if (error.code === "no-room") return t("chat.given.noRoom", { name: error.name })
  if (error.code === "not-saved") return t("chat.given.notSaved", { name: error.name })
  if (error.code === "not-image") return t("chat.attachmentNotImage", { name: error.name })
  return error.error?.message || String(error.error || error.code)
}

/** Why `buildMessageParts` could not put a file into the message, or "" for any other error. */
export function unsentFileText(error, t) {
  return ["no-room", "not-saved"].includes(error?.code) ? attachmentErrorText(error, t) : ""
}

/** Pasted clipboard blobs arrive as "image.png" / "blob"; give them a timestamped name. */
export function namePastedFile(file, kind, source) {
  if (source !== "paste" || (file.name && file.name !== "image.png" && file.name !== "blob"))
    return file
  const k = kind || ((file.type || "").startsWith("image/") ? "image" : "file")
  const ts = new Date().toISOString().replace(/[:.]/g, "-").replace(/T/, "_").replace(/Z$/, "")
  const ext = (file.type.split("/")[1] || (k === "image" ? "png" : "bin")).split("+")[0]
  try {
    return new File([file], `${k === "image" ? "pasted-image" : "pasted-file"}-${ts}.${ext}`, {
      type: file.type,
      lastModified: file.lastModified,
    })
  } catch {
    return file
  }
}

const FILE_PLACEHOLDER_RE = /\[\[file:([^\]]+)\]\]/g
export function parseFilePlaceholderOrdinal(ref, fileCount) {
  if (!/^\p{Decimal_Number}+$/u.test(ref)) return null
  let value = 0
  for (const ch of ref) {
    const code = ch.codePointAt(0)
    let zero = code
    while (/\p{Decimal_Number}/u.test(String.fromCodePoint(zero - 1))) zero--
    value = value * 10 + ((code - zero) % 10)
    if (value >= fileCount) return null
  }
  return value
}

function placeholderRefsInTexts(texts) {
  const refs = []
  for (const text of texts) {
    if (typeof text !== "string" || !text) continue
    FILE_PLACEHOLDER_RE.lastIndex = 0
    let match
    while ((match = FILE_PLACEHOLDER_RE.exec(text))) refs.push(match[1])
  }
  return refs
}

function assertNumericPlaceholderBindings(oldTexts, newTexts, oldFiles, newFiles) {
  const oldRefs = new Set(placeholderRefsInTexts(oldTexts))
  const newRefs = new Set(placeholderRefsInTexts(newTexts))
  const shared = [...oldRefs].filter((ref) => newRefs.has(ref))
  const resolve = (ref, files) => {
    const idx = parseFilePlaceholderOrdinal(ref, files.length)
    return idx == null ? null : files[idx]
  }
  for (const ref of shared) {
    if (resolve(ref, oldFiles) !== resolve(ref, newFiles)) {
      throw new Error("Attachment changes would rebind an existing numeric file reference")
    }
  }
}

function isAttachmentPart(part) {
  return part?.type === "image_url" || part?.type === "file"
}

function mergedTextFromContent(content) {
  return content
    .filter((part) => part?.type === "text")
    .map((part) => part.text || "")
    .join("\n")
}

export function contentToEditableDraft(content) {
  if (typeof content === "string") {
    return {
      text: content,
      attachments: [],
      sourceContent: content,
      textRestricted: false,
    }
  }
  if (!Array.isArray(content)) {
    return { text: "", attachments: [], sourceContent: content, textRestricted: false }
  }

  const sourceContent = cloneContent(content)
  const textParts = sourceContent.filter((part) => part?.type === "text")
  const attachments = []
  sourceContent.forEach((part, originalIndex) => {
    if (!isAttachmentPart(part)) return
    attachments.push({
      id: `existing_${originalIndex}_${partName(part)}`,
      name: partName(part),
      kind: part.type === "image_url" ? "image" : "file",
      originalIndex,
      existingPart: clonePart(part),
    })
  })

  return {
    text: mergedTextFromContent(sourceContent),
    attachments,
    sourceContent,
    textRestricted: textParts.length > 1,
  }
}

/** `options` as for `buildMessageParts`. */
export async function buildEditedMessageParts(
  sourceContent,
  draftText,
  attachments = [],
  options = {},
) {
  if (typeof sourceContent === "string" || !Array.isArray(sourceContent)) {
    return buildMessageParts(draftText, attachments, options)
  }
  const toPart = partBuilder(options)

  const textParts = []
  sourceContent.forEach((part, originalIndex) => {
    if (part?.type === "text") textParts.push({ part, originalIndex })
  })
  const merged = mergedTextFromContent(sourceContent)
  const textRestricted = textParts.length > 1
  if (textRestricted && draftText !== merged) {
    throw new Error("Merged text editing is disabled for multi-text messages")
  }

  const keptByOriginal = new Map()
  const appended = []
  for (const attachment of attachments) {
    if (Number.isInteger(attachment?.originalIndex) && attachment.originalIndex >= 0) {
      keptByOriginal.set(attachment.originalIndex, attachment)
    } else {
      appended.push(attachment)
    }
  }

  const parts = []
  const newFiles = []
  for (let originalIndex = 0; originalIndex < sourceContent.length; originalIndex++) {
    const part = sourceContent[originalIndex]
    if (part?.type === "text") {
      if (textRestricted) {
        parts.push(clonePart(part))
        continue
      }
      const next = clonePart(part)
      next.text = typeof draftText === "string" ? draftText : part.text || ""
      parts.push(next)
      continue
    }
    if (isAttachmentPart(part)) {
      const replacement = keptByOriginal.get(originalIndex)
      if (!replacement) continue
      let nextPart
      if (replacement.existingPart && !replacement.file) {
        nextPart = clonePart(replacement.existingPart)
      } else {
        nextPart = await toPart(replacement)
      }
      if (nextPart?.type === "file") newFiles.push(originalIndex)
      parts.push(nextPart)
      continue
    }
    parts.push(clonePart(part))
  }
  for (const attachment of appended) {
    const part = await toPart(attachment)
    if (part?.type === "file") newFiles.push(Symbol("new file"))
    parts.push(part)
  }
  if (
    !textRestricted &&
    textParts.length === 0 &&
    typeof draftText === "string" &&
    draftText.trim()
  ) {
    parts.push({ type: "text", text: draftText })
  }
  const oldFiles = []
  sourceContent.forEach((part, originalIndex) => {
    if (part?.type === "file") oldFiles.push(originalIndex)
  })
  const oldTexts = sourceContent
    .filter((part) => part?.type === "text")
    .map((part) => part.text || "")
  const newTexts = parts.filter((part) => part?.type === "text").map((part) => part.text || "")
  assertNumericPlaceholderBindings(oldTexts, newTexts, oldFiles, newFiles)
  return parts
}

export async function imageFileToPart(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      resolve({
        type: "image_url",
        image_url: { url: reader.result, detail: "low" },
        meta: { source_type: "attachment", source_name: file.name },
      })
    }
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}

async function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = typeof reader.result === "string" ? reader.result : ""
      resolve(result.includes(",") ? result.split(",", 2)[1] : result)
    }
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}

/** A file with its bytes as they are: whoever reads it finds out what they are. */
export async function genericFileToPart(file) {
  return {
    type: "file",
    file: {
      name: file.name,
      mime: file.type || "application/octet-stream",
      size: file.size,
      data_base64: await fileToBase64(file),
      encoding: "base64",
      is_inline: true,
    },
  }
}

export function detectAttachmentKind(file) {
  return (file?.type || "").startsWith("image/") ? "image" : "file"
}

export function validateAttachment(file, kind = detectAttachmentKind(file), options = {}) {
  const maxAttachmentBytes = options.maxAttachmentBytes ?? Infinity
  const maxImageBytes = options.maxImageBytes ?? Infinity
  const limit = kind === "image" ? maxImageBytes : maxAttachmentBytes
  if (file.size > limit) {
    return { code: "too-large", name: file.name, size: file.size, limit, kind }
  }
  if (kind === "image" && file.type && !file.type.startsWith("image/")) {
    return { code: "not-image", name: file.name, kind, type: file.type }
  }
  return null
}

export function validateAttachments(files, options = {}) {
  const attachments = []
  const errors = []
  for (const file of Array.from(files || [])) {
    const kind = options.kind || detectAttachmentKind(file)
    const error = validateAttachment(file, kind, options)
    if (error) errors.push(error)
    else attachments.push({ file, name: file.name, kind })
  }
  return { attachments, errors }
}

export async function attachmentToPart(attachment) {
  if (attachment?.existingPart) return clonePart(attachment.existingPart)
  if (attachment?.kind === "image") return imageFileToPart(attachment.file)
  return genericFileToPart(attachment.file)
}

function savedFilePart(file, path) {
  const mime = file.type || "application/octet-stream"
  return { type: "file", file: { name: file.name, mime, path, size: file.size } }
}

/** `file` as a picture a model can be shown, of at most `limit` bytes; null when it is none. */
export async function asPicture(file, limit = MAX_IMAGE_BYTES) {
  const isShown = (one) => PICTURE_TYPES.includes(one.type) && one.size <= limit
  if (isShown(file)) return file
  // The source of an SVG says more than its pixels.
  if (file.type === "image/svg+xml") return null
  const fitted = await fitPicture(file, limit)
  return isShown(fitted) ? fitted : null
}

/** What one message still carries itself: `take(size)` tells whether that much fits, and keeps it. */
export function messageRoom() {
  let left = MAX_ATTACHMENT_BYTES
  return {
    left: () => left,
    take(size) {
      if (size > left) return false
      left -= size
      return true
    },
  }
}

/** Turns the attachments of one message into parts, counting what it carries itself. */
function partBuilder({ saveFile = null } = {}) {
  const room = messageRoom()
  return async (attachment) => {
    let { file, kind } = attachment
    if (attachment.existingPart || !file) return attachmentToPart(attachment)
    if (kind === "image") {
      const picture = await asPicture(file, Math.min(room.left(), MAX_IMAGE_BYTES))
      if (picture) file = picture
      else kind = "file"
    }
    if (room.take(file.size)) return attachmentToPart({ ...attachment, file, kind })
    if (saveFile) return savedFilePart(file, await saveFile(file))
    throw Object.assign(new Error(`${file.name} is too large for one message`), {
      code: "no-room",
      name: file.name,
    })
  }
}

/**
 * The parts of a message. Images over 5 MB are made smaller. `saveFile(file)` stores a
 * file the message cannot carry and resolves to its path; without it such a file is an
 * error with the code `no-room`.
 */
export async function buildMessageParts(text, attachments = [], options = {}) {
  const toPart = partBuilder(options)
  const parts = []
  if (typeof text === "string" && text.trim()) {
    parts.push({ type: "text", text })
  }
  for (const attachment of attachments) {
    parts.push(await toPart(attachment))
  }
  return parts
}

export { MAX_ATTACHMENT_BYTES, MAX_IMAGE_BYTES, PICTURE_TYPES }
