import { useEffect, useRef, useState } from 'react'
import { readTextFromImage } from './ocr'

// Local Vite proxies /api to FastAPI; Docker's Nginx does the same.
const API_URL = import.meta.env.VITE_API_BASE_URL || ''
// The browser always listens as English (India). It writes Hindi and Hinglish in readable
// Roman letters, and the backend detects the real language from the text.
const LISTEN_LANGUAGE = 'en-IN'
// Steps of the mock complaint flow where the app is waiting for the user's answer.
const FLOW_STEPS_IN_PROGRESS = ['awaiting_description', 'awaiting_day', 'awaiting_confirm']

// Colors and labels for the SMS explainer result card.
const RISK_STYLES = {
  high: { box: 'border-red-300 bg-red-50', label: 'text-red-900', name: 'High risk' },
  caution: { box: 'border-amber-300 bg-amber-50', label: 'text-amber-900', name: 'Be careful' },
  info: { box: 'border-emerald-200 bg-emerald-50', label: 'text-emerald-900', name: 'Common message type' },
  unknown: { box: 'border-slate-300 bg-slate-50', label: 'text-slate-700', name: 'Cannot identify' },
}
function makeSessionId() {
  // A random ID that only lives in this browser tab. It is not stored anywhere.
  return window.crypto?.randomUUID ? window.crypto.randomUUID() : `s-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export default function App() {
  const [replyLang, setReplyLang] = useState('en') // language of the latest reply: "hi" or "en"
  const [status, setStatus] = useState('Ready when you are')
  const [transcript, setTranscript] = useState('')
  const [reply, setReply] = useState('')
  const [error, setError] = useState('')
  const [sessionId] = useState(makeSessionId)
  const [flowStep, setFlowStep] = useState('')
  const [sampleReference, setSampleReference] = useState('')
  const [smsText, setSmsText] = useState('')
  const [smsResult, setSmsResult] = useState(null)
  const [smsError, setSmsError] = useState('')
  const [smsLoading, setSmsLoading] = useState(false)
  const [showSms, setShowSms] = useState(false) // the SMS card only appears when the person asks for it
  const [ocrBusy, setOcrBusy] = useState(false)
  const [ocrStatus, setOcrStatus] = useState('')
  const recognitionRef = useRef(null)

  const inComplaintFlow = FLOW_STEPS_IN_PROGRESS.includes(flowStep)
  // Shown as a warning if the pasted text contains a long number (maybe an OTP or account number).
  const smsHasLongNumber = /\d{6,}/.test(smsText)

  async function explainSms() {
    const text = smsText.trim()
    if (!text) {
      setSmsError('Please paste a message first.')
      return
    }
    setSmsError('')
    setSmsResult(null)
    setSmsLoading(true)
    try {
      const response = await fetch(`${API_URL}/api/sms/explain`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, lang: replyLang }),
      })
      if (!response.ok) throw new Error('The demo service returned an error.')
      const data = await response.json()
      setSmsResult(data)
      speak(data.spoken_text, data.reply_language || 'en')
    } catch {
      setSmsError('Could not get an explanation. Please make sure the backend is running.')
    } finally {
      setSmsLoading(false)
    }
  }
  async function handleImage(event) {
    const file = event.target.files && event.target.files[0]
    event.target.value = '' // lets the person choose the same picture again
    if (!file) return
    if (!file.type.startsWith('image/')) {
      setSmsError('Please choose a picture (an image file).')
      return
    }
    setSmsError('')
    setSmsResult(null)
    setOcrBusy(true)
    setOcrStatus('Reading the image… the first time can take a few seconds.')
    try {
      const text = await readTextFromImage(file, (message) => {
        if (message.status === 'recognizing text') {
          setOcrStatus(`Reading the image… ${Math.round(message.progress * 100)}%`)
        }
      })
      if (!text) {
        setOcrStatus('')
        setSmsError('I could not find any text in that picture. Try a clearer, closer photo, or paste the text.')
      } else {
        setSmsText(text.slice(0, 1000))
        setOcrStatus('Text read from the picture. Please check it, fix any mistakes, then press "Explain this message".')
      }
    } catch {
      setOcrStatus('')
      setSmsError('Could not read the picture. Please try again, or paste the text instead.')
    } finally {
      setOcrBusy(false)
    }
  }

  function clearSms() {
    setSmsText('')
    setOcrStatus('')
    setSmsResult(null)
    setSmsError('')
  }
  useEffect(() => () => recognitionRef.current?.stop(), [])

  function speak(text, lang = replyLang) {
    if (!('speechSynthesis' in window)) return
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = lang === 'hi' ? 'hi-IN' : 'en-IN'
    window.speechSynthesis.speak(utterance)
  }

  async function handleTranscript(text) {
    setTranscript(text)
    setStatus('Preparing a demo response…')
    try {
      const response = await fetch(`${API_URL}/api/voice/respond`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, language: LISTEN_LANGUAGE, session_id: sessionId }),
      })
      if (!response.ok) throw new Error('The demo service returned an error.')
      const data = await response.json()
      setReply(data.response)
      setReplyLang(data.reply_language || 'en')
      setFlowStep(data.flow_step || '')
      if (data.flow_step === 'sms_help') setShowSms(true)
      setSampleReference(data.sample_reference || '')
      setStatus(FLOW_STEPS_IN_PROGRESS.includes(data.flow_step) ? 'Tap the microphone to answer' : 'Response ready')
      speak(data.response, data.reply_language || 'en')
    } catch {
      const fallback = 'I could not reach the demo service. Please make sure the backend is running. / डेमो सर्वर से संपर्क नहीं हो पाया। कृपया सुनिश्चित करें कि बैकएंड चालू है।'
      setError(fallback)
      setStatus('Could not reach the demo service')
    }
  }

  function startListening() {
    // Stop any reply that is still being spoken, so it does not overlap the next recording.
    if ('speechSynthesis' in window) window.speechSynthesis.cancel()
    setError('')
    setReply('')
    setSampleReference('')
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!Recognition) {
      setError('Speech recognition is unavailable in this browser. Please try Chrome or Edge.')
      return
    }
    const recognition = new Recognition()
    recognition.lang = LISTEN_LANGUAGE
    recognition.interimResults = false
    recognition.maxAlternatives = 1
    recognition.onstart = () => setStatus('Listening… speak now')
    recognition.onerror = (event) => {
      setStatus('Microphone stopped')
      setError(event.error === 'not-allowed'
        ? 'Microphone permission was blocked. Allow it in your browser address bar and try again.'
        : `Speech recognition stopped (${event.error}). Please try again.`)
    }
    recognition.onend = () => setStatus((current) => current === 'Listening… speak now' ? 'Ready when you are' : current)
    recognition.onresult = (event) => handleTranscript(event.results[0][0].transcript)
    recognitionRef.current = recognition
    recognition.start()
  }

  return (
    <main className="min-h-screen px-4 py-8 sm:px-8 sm:py-12">
      <div className="mx-auto max-w-3xl">
        <header className="mb-10 flex items-center gap-3">
          <div className="grid h-12 w-12 place-items-center rounded-2xl bg-emerald-700 text-2xl text-white" aria-hidden="true">₹</div>
          <div>
            <p className="text-sm font-semibold uppercase tracking-[0.18em] text-emerald-800">PaisaSaathi</p>
            <p className="text-sm text-slate-600">Banking help, in your language</p>
          </div>
        </header>

        <section className="rounded-3xl border border-emerald-100 bg-white p-6 shadow-xl shadow-emerald-950/5 sm:p-10">
          <p className="mb-2 text-sm font-semibold text-emerald-800">VOICE DEMO · MOCK MODE</p>
          <h1 className="mb-3 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">How can I help you today?</h1>
          <p className="mb-8 max-w-xl leading-7 text-slate-600">Tap the microphone and speak naturally. This prototype listens in your browser and reads a sample response aloud.</p>


          <button type="button" onClick={startListening} className="flex min-h-24 w-full items-center justify-center gap-4 rounded-2xl bg-emerald-700 px-6 py-5 text-xl font-semibold text-white shadow-lg shadow-emerald-900/15 transition hover:bg-emerald-800 focus:outline-none focus:ring-4 focus:ring-emerald-200">
            <span className="text-3xl" aria-hidden="true">🎙</span><span>{inComplaintFlow ? 'Tap to answer' : 'Tap to speak'}</span>
          </button>
          <p className="mt-4 text-center text-sm font-medium text-slate-600" role="status" aria-live="polite">{status}</p>

          {inComplaintFlow && <p className="mt-3 text-center text-xs font-semibold uppercase tracking-wider text-emerald-800">Demo complaint in progress · say “cancel” to stop</p>}

          {transcript && <div className="mt-8 rounded-2xl bg-slate-50 p-5"><p className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">You said</p><p className="text-lg text-slate-900">{transcript}</p></div>}
          {reply && <div className="mt-4 rounded-2xl border border-emerald-100 bg-emerald-50 p-5"><p className="mb-2 text-xs font-bold uppercase tracking-wider text-emerald-800">PaisaSaathi demo reply</p><p className="leading-7 text-slate-900">{reply}</p><button type="button" onClick={() => speak(reply)} className="mt-4 rounded-lg px-3 py-2 text-sm font-semibold text-emerald-800 underline underline-offset-4">Play response again</button></div>}
          {sampleReference && <div className="mt-4 rounded-2xl border-2 border-dashed border-amber-400 bg-amber-50 p-5"><p className="mb-2 text-xs font-bold uppercase tracking-wider text-amber-900">SAMPLE reference number · demo only</p><p className="text-2xl font-bold tracking-wider text-slate-900">{sampleReference}</p><p className="mt-2 text-sm leading-6 text-amber-950">This is not a real complaint. Nothing was sent to any bank. For a real complaint, contact your bank’s official helpline or branch.</p></div>}
          {error && <p className="mt-5 rounded-xl bg-amber-50 p-4 text-sm leading-6 text-amber-950" role="alert">{error}</p>}

          <div className="mt-8 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm leading-6 text-amber-950"><strong>Demo safety:</strong> No real bank, payment, pension or account data is accessed. Never speak account numbers, PINs, passwords or OTPs here.</div>
        </section>

        {showSms && (
        <section className="mt-8 rounded-3xl border border-slate-200 bg-white p-6 shadow-xl shadow-emerald-950/5 sm:p-10">
          <p className="mb-2 text-sm font-semibold text-emerald-800">SMS EXPLAINER · DEMO</p>
          <h2 className="mb-3 text-2xl font-bold tracking-tight text-slate-900">Not sure about a message?</h2>
          <p className="mb-5 max-w-xl leading-7 text-slate-600">
            Paste a bank or government SMS below and get a plain-language explanation. This demo uses simple rules, cannot verify whether a message is genuine, and does not save what you paste.
          </p>

          <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm leading-6 text-amber-950">
            <strong>Before you paste:</strong> replace any OTP, PIN, or account digits with X (for example, XXXXXX). Never type your PIN or password here.
          </div>
          <div className="mb-5">
            <div className="flex flex-wrap gap-3">
              <label className={`cursor-pointer rounded-xl border-2 border-emerald-700 px-5 py-3 font-semibold text-emerald-800 transition hover:bg-emerald-50 focus-within:ring-4 focus-within:ring-emerald-200 ${ocrBusy ? 'pointer-events-none opacity-60' : ''}`}>
                📷 Take photo
                <input type="file" accept="image/*" capture="environment" onChange={handleImage} disabled={ocrBusy} className="sr-only" />
              </label>
              <label className={`cursor-pointer rounded-xl border-2 border-emerald-700 px-5 py-3 font-semibold text-emerald-800 transition hover:bg-emerald-50 focus-within:ring-4 focus-within:ring-emerald-200 ${ocrBusy ? 'pointer-events-none opacity-60' : ''}`}>
                🖼 Upload image
                <input type="file" accept="image/*" onChange={handleImage} disabled={ocrBusy} className="sr-only" />
              </label>
            </div>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              The picture is read on your device and is not uploaded or saved. Do not photograph anything except the message itself.
            </p>
            {ocrStatus && <p className="mt-2 text-sm font-medium text-emerald-900" role="status" aria-live="polite">{ocrStatus}</p>}
          </div>

          <label htmlFor="sms-text" className="mb-2 block font-medium text-slate-700">Message text</label>
          <textarea
            id="sms-text"
            value={smsText}
            onChange={(event) => setSmsText(event.target.value)}
            maxLength={1000}
            rows={5}
            placeholder="Paste the SMS here"
            className="w-full rounded-xl border border-slate-300 p-4 text-slate-900 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />

          {smsHasLongNumber && (
            <p className="mt-2 rounded-lg bg-amber-50 p-3 text-sm leading-6 text-amber-950" role="alert">
              This message contains a long number. If it is an OTP or account number, replace the digits with X before pressing the button.
            </p>
          )}

          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={explainSms}
              disabled={smsLoading}
              className="rounded-xl bg-emerald-700 px-6 py-3 font-semibold text-white transition hover:bg-emerald-800 focus:outline-none focus:ring-4 focus:ring-emerald-200 disabled:opacity-60"
            >
              {smsLoading ? 'Checking…' : 'Explain this message'}
            </button>
            <button
              type="button"
              onClick={clearSms}
              className="rounded-xl border border-slate-300 px-6 py-3 font-semibold text-slate-700 transition hover:bg-slate-50 focus:outline-none focus:ring-4 focus:ring-slate-200"
            >
              Clear
            </button>
            <button
              type="button"
              onClick={() => { clearSms(); setShowSms(false) }}
              className="rounded-xl px-6 py-3 font-semibold text-slate-600 underline underline-offset-4 focus:outline-none focus:ring-4 focus:ring-slate-200"
            >
              Close
            </button>
          </div>

          {smsError && <p className="mt-4 rounded-xl bg-amber-50 p-4 text-sm leading-6 text-amber-950" role="alert">{smsError}</p>}

          {smsResult && (
            <div className={`mt-6 rounded-2xl border-2 p-5 ${(RISK_STYLES[smsResult.risk] || RISK_STYLES.unknown).box}`} role="status">
              <p className={`mb-1 text-xs font-bold uppercase tracking-wider ${(RISK_STYLES[smsResult.risk] || RISK_STYLES.unknown).label}`}>
                {(RISK_STYLES[smsResult.risk] || RISK_STYLES.unknown).name} · Demo
              </p>
              <h3 className="mb-2 text-xl font-bold text-slate-900">{smsResult.title}</h3>
              <p className="mb-4 leading-7 text-slate-800">{smsResult.explanation}</p>
              <p className="mb-2 text-sm font-semibold text-slate-900">What you can do</p>
              <ul className="mb-4 list-disc space-y-2 pl-5 leading-6 text-slate-800">
                {smsResult.advice.map((item) => <li key={item}>{item}</li>)}
              </ul>
              <p className="text-sm leading-6 text-slate-700">{smsResult.disclaimer}</p>
            </div>
          )}
        </section>
        )}
        <p className="mt-6 text-center text-xs leading-5 text-slate-500">Speech recognition and spoken playback are provided by your browser. Depending on the browser, audio may be processed by its speech service. Recognition support also varies by browser and internet connection.</p>
      </div>
    </main>
  )
}