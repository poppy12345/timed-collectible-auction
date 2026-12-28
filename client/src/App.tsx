import { useEffect, useRef, useState } from 'react'
import { ChevronDown, Clock3, Gem, History, Maximize2, Store, Trophy, X, Zap } from 'lucide-react'
import { formatIDR, type Auction, type Snapshot, type User } from './auction'
import { BidForm } from './BidForm'
import { useAuction } from './useAuction'
import '@fontsource-variable/plus-jakarta-sans'
import './style.css'

function Avatar({ user }: { user: User }) {
  const initials = user.username.split('_').slice(0, 2).map(part => part[0]).join('')
  return <span aria-hidden className={'avatar ' + user.id}>{initials}</span>
}

function Gallery({ item }: { item: Auction }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [broken, setBroken] = useState(false)
  return <section className="gallery" aria-label="Card preview">
    <div className="art-light" aria-hidden />
    {broken
      ? <p>Image unavailable<br />{item.title}</p>
      : <button className="zoom" onClick={() => dialog.current?.showModal()} aria-label="Enlarge card">
        <img className="card" src={item.image_url} alt={item.title} onError={() => setBroken(true)} />
        <span><Maximize2 size={18} /></span>
      </button>}
    <dialog ref={dialog} aria-label="Enlarged card" onClick={e => {
      if (e.target === dialog.current) dialog.current.close()
    }}>
      <button aria-label="Close preview" onClick={() => dialog.current?.close()}><X /></button>
      <img src={item.image_url} alt={item.title} />
    </dialog>
  </section>
}

function BidHistory({ data, userId }: { data: Snapshot; userId: string }) {
  const users = new Map(data.users.map(user => [user.id, user]))
  return <section className="history" aria-label="Bid history">
    <h2><History size={21} />Bid history <span>{data.bids.length}</span></h2>
    {!data.bids.length && <div className="empty">
      <strong>No bids yet</strong>
      <span>{data.auction.status === 'ACTIVE' ? 'Be the first to place a bid.' : 'The auction closed without a bid.'}</span>
    </div>}
    <ol>
      {data.bids.map((bid, index) => {
        const user = users.get(bid.user_id)!
        return <li key={bid.id}>
          <Avatar user={user} />
          <div>{user.username} {user.id === userId && <small>(you)</small>}
            <time dateTime={bid.accepted_at}>{new Date(bid.accepted_at).toLocaleTimeString('en-GB')}</time>
          </div>
          {index === 0 && <Trophy aria-label="Highest bid" size={16} />}
          <strong>{formatIDR(bid.amount)}</strong>
        </li>
      })}
    </ol>
  </section>
}

function useAnnouncements(view: Snapshot | undefined, userId: string, urgent: boolean) {
  const previous = useRef<Snapshot>()
  const lastWarning = useRef('')
  const [notice, setNotice] = useState('')
  const [message, setMessage] = useState('')
  useEffect(() => {
    setNotice('')
    setMessage('')
  }, [userId])
  useEffect(() => {
    if (!view) return
    const old = previous.current
    previous.current = view
    const item = view.auction
    const updates: string[] = []
    if (old && old.bids[0]?.id !== view.bids[0]?.id) {
      if (view.bids[0]?.user_id === userId) updates.push('Bid accepted. You are leading.')
      else if (old.bids[0]?.user_id === userId) updates.push('You have been outbid.')
    }
    if (old && old.bids[0]?.id !== view.bids[0]?.id && item.ends_at > old.auction.ends_at) updates.push('Auction extended by 30 seconds.')
    if (updates.length) setNotice(updates.join(' '))
    if (urgent && lastWarning.current !== item.ends_at) {
      updates.push('Five seconds or less remaining.')
      lastWarning.current = item.ends_at
    }
    if (item.status === 'ENDED' && old?.auction.status === 'ACTIVE') {
      updates.push(item.winner ? 'Auction won by ' + item.winner.username : 'Auction closed without bids.')
    }
    if (updates.length) setMessage(updates.join(' '))
  }, [view, userId, urgent])
  useEffect(() => {
    if (!notice) return
    const clear = window.setTimeout(() => setNotice(''), 3000)
    return () => clearTimeout(clear)
  }, [notice])
  return {message, notice}
}

export default function App() {
  const { view, timer, connected, failed, refresh } = useAuction()
  const [userId, setUser] = useState('user_1')
  const [pending, setPending] = useState(false)
  const {message, notice} = useAnnouncements(view, userId, !!timer?.urgent)
  const activeUser = view?.users.find(user => user.id === userId)
  const item = view?.auction
  const ended = item?.status === 'ENDED'
  const leading = view?.bids[0]?.user_id === userId

  return <>
    <header>
      <div className="bar wrap">
        <div className="brand"><img src="/lime.svg" alt="" />LimeStash</div>
        {activeUser && <div className="account">
          <span className="xp"><Zap size={15} fill="currentColor" />{activeUser.xp} XP</span>
          <div className="switch">
            <Avatar user={activeUser} /><span>{activeUser.username}</span><ChevronDown size={16} />
            <select value={userId} onChange={event => setUser(event.target.value)}
              disabled={pending} aria-label="Switch demo bidder">
              {view?.users.map(user => <option value={user.id} key={user.id}>{user.username}</option>)}
            </select>
          </div>
        </div>}
      </div>
    </header>
    <div className="sr" aria-live="polite" aria-atomic="true">{message}</div>
    {notice && <span aria-hidden="true" className="notice">{notice}</span>}
    <main className="wrap">
      {failed && <div className="offline" role="alert">Unable to refresh the auction.
        <button onClick={refresh}>Retry</button></div>}
      {(!item || !view || !timer) ? (!failed && <p role="status">Loading auction…</p>) :
        <>
          <div className="lot">
            <Gallery item={item} />
            <section className="details" aria-label="Auction details">
              <div className="eyebrow">
                <span className={'live' + (ended || !connected || failed ? ' muted' : '')}>
                  <i />{ended ? 'Ended' : failed || !connected ? 'Reconnecting' : 'Live auction'}
                </span>
                <span>Lot #{item.id.split('_').pop()}</span>
              </div>
              <h1>{item.title.replace('Pokemon', 'Pokémon')}</h1>
              <div className="seller">
                <span className="grade"><Gem size={15} />{item.grade}</span>
                <span><Store size={16} />{item.seller_name}</span>
              </div>
              <div className="stats">
                <div><span>{item.current_bid === null ? 'Starting price' : ended ? 'Winning bid' : 'Current bid'}</span>
                  <strong>{formatIDR(item.current_bid ?? item.starting_price)}</strong>
                </div>
                <div className={'timer' + (timer.urgent ? ' urgent' : '')}>
                  <span><Clock3 size={15}/>{ended ? 'Status' : 'Time left'}</span>
                  <strong role="timer">{ended ? 'Ended' : timer.text}</strong>
                </div>
              </div>
              {ended ? <div className="result"><Trophy />
                <h2>{item.winner ? leading ? 'You won the auction!' : item.winner.username + ' won' : 'No winning bid'}</h2>
                <p>This auction has ended.</p>
              </div> :
                <BidForm key={userId} userId={userId} minimum={item.minimum_next_bid} leading={leading}
                  xpPerBid={view.xp_per_bid} pending={pending} setPending={setPending}
                  expired={timer.expired} refresh={refresh} />}
            </section>
          </div>
          <BidHistory data={view} userId={userId} />
        </>}
    </main>
  </>
}
