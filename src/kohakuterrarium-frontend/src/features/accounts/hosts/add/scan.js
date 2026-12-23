/** Whether and how this device reads a QR code. */

/** The scanner of the phone app: resolves to the text of a code, or "" when it is left. Null in a browser. */
export const scanWithApp =
  typeof window.KohakuBridge?.scanQr === "function"
    ? async () => window.KohakuBridge.scanQr()
    : null

/** A browser needs a camera, a secure page and its own reader of codes. */
const scanWithCamera =
  typeof window.BarcodeDetector === "function" && Boolean(navigator.mediaDevices?.getUserMedia)

export const canScan = Boolean(scanWithApp) || scanWithCamera
