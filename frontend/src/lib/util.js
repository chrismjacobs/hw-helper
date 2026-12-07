export function uuid() {
  if (crypto.randomUUID) return crypto.randomUUID()
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}

// Verify the parent PIN offline against the cached PBKDF2 hash (format from app/security.py).
export async function checkPin(stored, pin) {
  if (!stored || !crypto.subtle) return false
  const [, iters, saltHex, hashHex] = stored.split('$')
  const salt = new Uint8Array(saltHex.match(/../g).map((h) => parseInt(h, 16)))
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(pin), 'PBKDF2', false, ['deriveBits'])
  const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: +iters }, key, 256)
  const hex = [...new Uint8Array(bits)].map((x) => x.toString(16).padStart(2, '0')).join('')
  return hex === hashHex
}

// Blend two hex colours (t = 0 → a, 1 → b). Used for the faint outline in 寫 mode.
export function mix(a, b, t) {
  const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16))
  const [x, y] = [p(a), p(b)]
  return '#' + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join('')
}

export const LENIENCY = { gentle: 1.3, normal: 1.0, test: 0.75 }

// Stars for a finished attempt (CLAUDE.md §7). Trace earns 1; 寫 from memory earns up to 3.
export function starsFor(mode, mistakes, nChars, settings) {
  if (mode === 'watch') return 0
  if (mode === 'trace') return 1
  const s = settings.stars || { three: 0, two_max_slips_per_char: 3 }
  if (mistakes <= s.three * nChars) return 3
  if (mistakes <= s.two_max_slips_per_char * nChars) return 2
  return 1
}

// Picture PIN keypad for children (index = value sent to the server).
export const PIN_PICTURES = ['🍎', '🚗', '🌙', '🐟', '⭐', '🌸', '⚽', '🎈', '🍦']
