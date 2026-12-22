import { expect, it } from 'vitest'
import { countdown, parseBid, formatIDR } from './auction'

it('uses the server deadline, then elapsed browser time, even on a late tick', () => {
  const sync = { remaining: 10_000, received: 800 }
  expect(countdown(sync, 5799)).toEqual({ text: '00:06', urgent: false, expired: false })
  expect(countdown(sync, 5800)).toEqual({ text: '00:05', urgent: true, expired: false })
  expect(countdown(sync, 10799).text).toBe('00:01')
  expect(countdown(sync, 10900)).toEqual({ text: '00:00', urgent: false, expired: true })
})


it('accepts whole rupiah, including grouped input, without silently changing decimals', () => {
  expect(parseBid('1.050.000')).toBe(1050000)
  expect(formatIDR(1050000)).toBe('Rp 1.050.000')
  for (const input of ['1e6', '-1000000', '950000.50', '0', '1000000000001', '']) {
    expect(parseBid(input)).toBeNull()
  }
})
