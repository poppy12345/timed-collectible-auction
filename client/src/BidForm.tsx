import { useState, type FormEvent } from 'react'
import { Check, Gavel, LoaderCircle, Zap } from 'lucide-react'
import { digits, endpoint, formatIDR, MAX_BID, parseBid } from './auction'

type Props = {
  userId: string
  minimum: number | null
  leading: boolean
  xpPerBid: number
  expired: boolean
  pending: boolean
  setPending: (pending: boolean) => void
  refresh: () => Promise<void>
}

export function BidForm({userId, minimum, leading, xpPerBid, expired, pending, setPending, refresh}: Props) {
  const [draft, setDraft] = useState<string | null>(null)
  const [error, setError] = useState('')
  const value = draft ?? (minimum === null ? '' : digits(minimum))
  const amount = parseBid(value)
  const disabled = pending || leading || expired || minimum === null
  const invalid = !amount || (minimum !== null && amount < minimum)
  const message = error || (invalid && !disabled
    ? amount ? 'Your bid is below the current minimum.' : 'Enter a whole amount from Rp 1 to ' + formatIDR(MAX_BID) + '.'
    : '')

  function edit(text: string | null) {
    setDraft(text)
    setError('')
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (disabled || invalid || !amount) return
    setPending(true)
    setError('')
    // Freeze the submitted amount while receiving price updates.
    setDraft(value)
    try {
      const response = await fetch(endpoint + '/bids', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, amount }),
        signal: AbortSignal.timeout(10000),
      })
      if (response.ok) {
        setDraft(null)
      } else {
        const body = await response.json()
        setError(body.error.message)
      }
    } catch {
      setError('Could not confirm your bid. Check the history before trying again.')
    } finally {
      await refresh()
      setPending(false)
    }
  }

  const label = pending ? 'Placing bid…' : expired ? 'Checking result…' : leading
    ? 'You’re leading' : minimum === null ? 'Bid limit reached' : 'Place bid'
  const Icon = pending ? LoaderCircle : leading ? Check : Gavel

  return <form onSubmit={submit}>
    <div className="field-heading">
      <label htmlFor="bid">Your bid</label>
      {minimum !== null && <button type="button" className="min" disabled={disabled}
        onClick={() => edit(null)} title="Use minimum bid">Min. {formatIDR(minimum)}</button>}
    </div>
    <div className={'input' + (message ? ' invalid' : '')}>
      <span>Rp</span>
      <input id="bid" inputMode="numeric" autoComplete="off" value={value} disabled={disabled}
        aria-invalid={!!message} aria-describedby={message ? 'error' : undefined}
        onFocus={e => e.target.select()}
        onChange={e => edit(e.target.value)}
        onBlur={() => { if (draft !== null && amount) setDraft(digits(amount)) }} />
      <span>IDR</span>
    </div>
    {message && <p role="alert" id="error">{message}</p>}
    <div className="increments">
      {[50, 100, 250, 500].map(k => {
        const next = (amount ?? minimum ?? 0) + k * 1000
        return <button key={k} type="button" disabled={disabled || next > MAX_BID}
          onClick={() => edit(digits(next))}>+{k}K</button>
      })}
    </div>
    <button type="submit" disabled={disabled || invalid} className="place">
      <Icon size={20} strokeWidth={2.4} aria-hidden />{label}
    </button>
    <div className="reward"><Zap size={15} fill="currentColor" aria-hidden />
      {leading ? 'Bid accepted. You’re the highest bidder.' : xpPerBid
        ? <>Earn <b>+{xpPerBid} XP</b> per successful bid</> : 'Bids currently earn no XP'}
    </div>
  </form>
}
