//! Thread-safe RFC 9562 UUIDv7 generator.
//!
//! The high 48 bits carry the Unix millisecond timestamp, the next 12 bits a
//! monotonic sub-millisecond counter, and the remaining 62 bits a fast
//! non-cryptographic random tail. Keys therefore append to the rightmost
//! primary-key B-tree leaf pages instead of scattering like UUIDv4.

use std::sync::{Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

struct State {
    last_millis: u64,
    sequence: u16,
}

static STATE: Mutex<State> = Mutex::new(State {
    last_millis: 0,
    sequence: 0,
});

struct Rng {
    state: u64,
}

impl Rng {
    fn next_u64(&mut self) -> u64 {
        // xorshift64*: fast, dependency-free, and adequate for an identifier
        // tail that is explicitly not a secret.
        let mut x = self.state;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.state = x;
        x.wrapping_mul(0x2545_F491_4F6C_DD1D)
    }
}

static RNG: OnceLock<Mutex<Rng>> = OnceLock::new();

fn rng() -> &'static Mutex<Rng> {
    RNG.get_or_init(|| {
        let mut seed = [0u8; 8];
        let seeded = std::fs::File::open("/dev/urandom")
            .and_then(|mut file| std::io::Read::read_exact(&mut file, &mut seed))
            .is_ok();
        let state = if seeded {
            u64::from_le_bytes(seed) | 1
        } else {
            0x9E37_79B9_7F4A_7C15
        };
        Mutex::new(Rng { state })
    })
}

fn now_millis() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|duration| duration.as_millis() as u64)
        .unwrap_or(0)
}

/// Return the 16 bytes of a monotonically increasing UUIDv7.
pub fn uuid7_bytes() -> [u8; 16] {
    let mut state = STATE.lock().expect("uuid7 state poisoned");
    let millis = now_millis();
    if millis > state.last_millis {
        state.last_millis = millis;
        state.sequence = 0;
    } else {
        state.sequence = state.sequence.wrapping_add(1);
        if state.sequence > 0x0FFF {
            // Borrow from the next millisecond rather than wrapping ordering.
            state.last_millis += 1;
            state.sequence = 0;
        }
    }
    let timestamp = state.last_millis & ((1u64 << 48) - 1);
    let sequence = state.sequence;
    drop(state);

    let mut random = rng().lock().expect("uuid7 rng poisoned");
    let tail = random.next_u64();
    let head = random.next_u64();
    drop(random);

    let mut bytes = [0u8; 16];
    for (index, byte) in bytes.iter_mut().enumerate().take(6) {
        *byte = (timestamp >> (8 * (5 - index))) as u8;
    }
    // 4-bit version 7, then the 12-bit monotonic counter in rand_a.
    bytes[6] = 0x70 | ((sequence >> 8) as u8 & 0x0F);
    bytes[7] = sequence as u8;
    // RFC 4122 variant '10' followed by 62 random bits.
    bytes[8] = 0x80 | ((head >> 56) as u8 & 0x3F);
    // bytes[9..16] is seven bytes; the high byte of the tail was folded into
    // the six random bits of bytes[8] above.
    bytes[9..16].copy_from_slice(&tail.to_be_bytes()[1..]);
    bytes
}

/// Return the canonical hyphenated lowercase representation of a new UUIDv7.
pub fn uuid7_string() -> String {
    let bytes = uuid7_bytes();
    let mut text = String::with_capacity(36);
    for (index, byte) in bytes.iter().enumerate() {
        if matches!(index, 4 | 6 | 8 | 10) {
            text.push('-');
        }
        text.push(char::from_digit((byte >> 4) as u32, 16).expect("hex nibble"));
        text.push(char::from_digit((byte & 0x0F) as u32, 16).expect("hex nibble"));
    }
    text
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_and_variant_are_rfc9562() {
        let bytes = uuid7_bytes();
        assert_eq!(bytes[6] >> 4, 0x7);
        assert_eq!(bytes[8] >> 6, 0b10);
        let millis = u64::from_be_bytes([
            0, 0, bytes[0], bytes[1], bytes[2], bytes[3], bytes[4], bytes[5],
        ]);
        assert!(millis > 1_700_000_000_000);
    }

    #[test]
    fn values_are_unique_and_monotonic() {
        let values: Vec<[u8; 16]> = (0..5000).map(|_| uuid7_bytes()).collect();
        let mut sorted = values.clone();
        sorted.sort_unstable();
        assert_eq!(values, sorted);
        let unique: std::collections::HashSet<_> = values.iter().collect();
        assert_eq!(unique.len(), values.len());
    }

    #[test]
    fn string_form_is_canonical() {
        let text = uuid7_string();
        assert_eq!(text.len(), 36);
        assert_eq!(text.as_bytes()[8], b'-');
        assert_eq!(text.as_bytes()[13], b'-');
        // Third group starts with byte 6: the RFC 9562 version nibble.
        assert_eq!(&text[14..15], "7");
        assert_eq!(text.as_bytes()[18], b'-');
        assert_eq!(text.as_bytes()[23], b'-');
    }
}
