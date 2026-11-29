// Reads text from a photo of an SMS, entirely inside the browser.
// The image is never uploaded, and all OCR files come from this app (no CDN).
// Tesseract.js is loaded only when someone picks an image, so the main screen starts fast.

// Replace long digit runs (possible OTPs, card or account numbers) before the text is shown.
export function maskLongNumbers(text) {
  return text
    .replace(/\b\d{4}[\s-]\d{4}[\s-]\d{4}(?:[\s-]\d{4})?\b/g, 'XXXXXX') // card or Aadhaar style
    .replace(/\d{6,}/g, 'XXXXXX')
}

export async function readTextFromImage(file, onProgress) {
  const { createWorker } = await import('tesseract.js')
  const base = `${window.location.origin}/tesseract`

  const worker = await createWorker('eng+hin', 1, {
    workerPath: `${base}/worker.min.js`,
    corePath: base,
    langPath: `${base}/lang`,
    cacheMethod: 'none', // do not keep language data or results in the browser
    logger: (message) => onProgress && onProgress(message),
  })

  try {
    const result = await worker.recognize(file)
    return maskLongNumbers(result.data.text.trim())
  } finally {
    await worker.terminate()
  }
}