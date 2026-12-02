import { useEffect, useRef, useState } from 'react'
import { Html5Qrcode } from 'html5-qrcode'
import api, { errorMessage } from '../../api'
import { Alert, Button, Card, PageHeader } from '../../components/ui'

function locate(options) {
  return new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition((p) => resolve(p.coords), reject, options))
}

// GPS first; if that is slow or unavailable indoors, fall back to Wi-Fi/network location.
async function getPosition() {
  if (!navigator.geolocation) throw new Error('This browser has no location support.')
  try {
    return await locate({ enableHighAccuracy: true, timeout: 20000, maximumAge: 30000 })
  } catch (e) {
    if (e.code === 1) throw new Error('Location permission is blocked. Tap the icon left of the address bar → Permissions → allow Location, then try again.')
    try {
      return await locate({ enableHighAccuracy: false, timeout: 15000, maximumAge: 120000 })
    } catch (e2) {
      if (e2.code === 1) throw new Error('Location permission is blocked. Tap the icon left of the address bar → Permissions → allow Location, then try again.')
      if (e2.code === 2) throw new Error("Your phone's location is turned off. Turn on Location (GPS) in quick settings and try again.")
      throw new Error('Getting your location took too long. Make sure Location is on, move near a window, and try again.')
    }
  }
}

export default function Scan() {
  const [state, setState] = useState('idle') // idle | scanning | sending | done
  const [msg, setMsg] = useState({})
  const scanner = useRef(null)
  const coordsPromise = useRef(null)
  const handled = useRef(false)

  const stop = async () => {
    try {
      if (scanner.current?.isScanning) await scanner.current.stop()
    } catch { /* already stopped */ }
  }
  useEffect(() => () => { stop() }, [])

  const onCode = async (token) => {
    if (handled.current) return
    handled.current = true
    await stop()
    setState('sending')
    try {
      const c = await coordsPromise.current
      const { data } = await api.post('/attendance/check-in/', { token, latitude: c.latitude, longitude: c.longitude })
      setMsg({ kind: 'success', text: `✔ ${data.detail}` })
      setState('done')
    } catch (e) {
      setMsg({ kind: 'error', text: e.response ? errorMessage(e) : e.message })
      setState('idle')
    }
  }

  const start = async () => {
    setMsg({})
    handled.current = false
    if (!window.isSecureContext) {
      setMsg({ kind: 'error', text: 'Camera and location need a secure (https) connection. Ask your admin to serve the portal over HTTPS.' })
      return
    }
    // Ask for location in parallel with the camera so check-in is fast.
    coordsPromise.current = getPosition()
    coordsPromise.current.catch((e) => {
      setMsg({ kind: 'error', text: e.message })
      stop()
      setState('idle')
    })
    setState('scanning')
    try {
      scanner.current = new Html5Qrcode('qr-reader', { verbose: false })
      await scanner.current.start({ facingMode: 'environment' }, { fps: 10, qrbox: { width: 240, height: 240 } }, onCode, () => {})
    } catch {
      setMsg({ kind: 'error', text: 'Could not open the camera. Allow camera access and try again.' })
      setState('idle')
    }
  }

  return (
    <>
      <PageHeader title="Mark attendance" subtitle="Scan the QR code on your teacher's screen. Your location is checked once, only to confirm you are in the classroom." />
      <div className="mx-auto max-w-md">
        <Alert kind={msg.kind} onClose={() => setMsg({})}>{msg.text}</Alert>
        <Card>
          <div id="qr-reader" className={state === 'scanning' ? 'overflow-hidden rounded-lg' : 'hidden'} />
          {state === 'sending' && <p className="py-10 text-center text-sm text-slate-600">Checking you in…</p>}
          {state === 'done' && (
            <div className="py-8 text-center">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-emerald-100 text-3xl text-emerald-600">✔</div>
              <p className="mt-3 font-medium">You're marked present</p>
            </div>
          )}
          {state === 'idle' && (
            <div className="py-8 text-center">
              <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-indigo-50 text-3xl">📷</div>
              <p className="mb-4 text-sm text-slate-600">You'll be asked to allow camera and location access. Keep your phone's Location (GPS) turned on.</p>
            </div>
          )}
          <div className="mt-4 flex justify-center gap-2">
            {state === 'scanning' ? (
              <Button variant="secondary" onClick={() => { stop(); setState('idle') }}>Cancel</Button>
            ) : state !== 'sending' && (
              <Button onClick={start}>{state === 'done' ? 'Scan another' : 'Start scanning'}</Button>
            )}
          </div>
        </Card>
      </div>
    </>
  )
}
