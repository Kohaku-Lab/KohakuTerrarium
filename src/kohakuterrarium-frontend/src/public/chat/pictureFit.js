/**
 * Pictures too large to send, such as a photo straight from a camera, are drawn
 * again at the size the models get anyway.
 */

const LONG_EDGE = 2000
const QUALITY = 0.9

/** A still picture of `kind` "image" with more than `limit` bytes. A GIF may move, so it is left alone. */
export function isPictureOver(file, kind, limit) {
  const picture = kind ? kind === "image" : file.type?.startsWith("image/")
  return Boolean(picture) && file.size > limit && file.type !== "image/gif"
}

async function draw(file) {
  const url = URL.createObjectURL(file)
  try {
    const image = new Image()
    image.src = url
    await image.decode()
    const { naturalWidth: width, naturalHeight: height } = image
    const scale = Math.min(1, LONG_EDGE / Math.max(width, height))
    const canvas = document.createElement("canvas")
    canvas.width = Math.max(1, Math.round(width * scale))
    canvas.height = Math.max(1, Math.round(height * scale))
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height)
    return canvas
  } finally {
    URL.revokeObjectURL(url)
  }
}

const encode = (canvas, type) => new Promise((resolve) => canvas.toBlob(resolve, type, QUALITY))

function onWhite(canvas) {
  const context = canvas.getContext("2d")
  context.globalCompositeOperation = "destination-over"
  context.fillStyle = "#fff"
  context.fillRect(0, 0, canvas.width, canvas.height)
}

/** `file` within `limit` bytes: a PNG stays one where it fits, anything else becomes a JPEG. The file itself when that fails. */
export async function fitPicture(file, limit) {
  try {
    const canvas = await draw(file)
    let blob = file.type === "image/png" ? await encode(canvas, "image/png") : null
    if (!blob || blob.size > limit) {
      onWhite(canvas)
      blob = await encode(canvas, "image/jpeg")
    }
    if (!blob || blob.size > limit) return file
    const name = blob.type === file.type ? file.name : file.name.replace(/(\.\w+)?$/, ".jpg")
    return new File([blob], name, { type: blob.type, lastModified: file.lastModified })
  } catch {
    return file
  }
}
