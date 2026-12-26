/** Whether this device reads a QR code, and what does it: its browser and a reader that comes with the page. */

import { hand, handAndHear } from "@/platform/device/phoneHands"

/** Whether the phone has a screen that scans, which leaves the camera to nobody else. */
export const phoneScans = () => hand("can").scan === true

/** A browser gives its camera only to a page it holds for secure, which that of the phone app is. */
export const canScan = Boolean(navigator.mediaDevices?.getUserMedia) || phoneScans()

/** The text of the QR code that the screen of the phone read, "" when the user left it, null when it does not work. */
export async function phoneScan() {
  const { text = "", failed } = await handAndHear("scan", {}, "scanned")
  return failed ? null : text
}

// Enough for a code that fills a third of the picture.
const WIDEST = 720

async function browserReader() {
  if (typeof window.BarcodeDetector !== "function") return async () => ""
  const detector = new window.BarcodeDetector({ formats: ["qr_code"] })
  return async (video) => (await detector.detect(video).catch(() => []))[0]?.rawValue || ""
}

async function ownReader() {
  const { default: jsQR } = await import("jsqr")
  const canvas = document.createElement("canvas")
  const context = canvas.getContext("2d", { willReadFrequently: true })
  return async (video) => {
    if (!video.videoWidth) return ""
    const scale = Math.min(1, WIDEST / Math.max(video.videoWidth, video.videoHeight))
    canvas.width = Math.round(video.videoWidth * scale)
    canvas.height = Math.round(video.videoHeight * scale)
    context.drawImage(video, 0, 0, canvas.width, canvas.height)
    const { data, width, height } = context.getImageData(0, 0, canvas.width, canvas.height)
    return jsQR(data, width, height)?.data || ""
  }
}

/**
 * A function that takes a playing video and gives the text of the QR code in it, or "".
 * Both look: the reader of a WebView may say that it knows the format and find nothing.
 */
export async function qrReader() {
  const [browser, own] = await Promise.all([browserReader(), ownReader()])
  return async (video) => (await browser(video)) || own(video)
}
