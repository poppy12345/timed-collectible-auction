export type ClockSync = { remaining: number; received: number }

export function countdown(sync: ClockSync, now: number) {
  const ms = Math.max(0, sync.remaining - (now - sync.received))
  const seconds = Math.ceil(ms / 1000)
  const pad = (value: number) => String(value).padStart(2, '0')
  return {
    text: pad(Math.floor(seconds / 60)) + ':' + pad(seconds % 60),
    urgent: ms > 0 && ms <= 5000,
    expired: ms === 0,
  }
}

export const MAX_BID = 1_000_000_000_000
const idr = new Intl.NumberFormat('id-ID')
export const digits = (amount: number) => idr.format(amount)
export const formatIDR = (amount: number) => 'Rp ' + digits(amount)

export function parseBid(input: string) {
  if (!/^(?:\d+|\d{1,3}(?:\.\d{3})+)$/.test(input)) return null
  const amount = Number(input.replaceAll('.', ''))
  return amount > 0 && amount <= MAX_BID ? amount : null
}

export type User = { id: string; username: string; xp: number }
export type Bid = { id: number; user_id: string; amount: number; accepted_at: string }
export type Auction = {
  id: string
  title: string
  image_url: string
  grade: string
  seller_name: string
  starting_price: number
  min_increment: number
  current_bid: number | null
  minimum_next_bid: number | null
  ends_at: string
  status: 'ACTIVE' | 'ENDED'
  outcome: 'SOLD' | 'UNSOLD' | null
  winner: { user_id: string; username: string } | null
}
export type Snapshot = { server_time: string; auction: Auction; bids: Bid[]; users: User[]; xp_per_bid: number }
export const endpoint = '/api/auctions/auc_001'
