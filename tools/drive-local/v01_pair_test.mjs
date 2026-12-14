// Offline wire-format checks only. No device enrollment, services, files or keys retained.
import { strict as assert } from 'node:assert'
import { generateKeyPairSync, randomBytes, sign, verify } from 'node:crypto'
import { test } from 'node:test'

const pack = (...fields) => Buffer.concat(fields.map(f => Buffer.from(f)))
const i32 = v => { const b = Buffer.alloc(4); b.writeInt32BE(v); return b }
const i64 = v => { const b = Buffer.alloc(8); b.writeBigInt64BE(BigInt(v)); return b }
const make = () => generateKeyPairSync('ed25519')
const a = make(), b = make(), plan = randomBytes(32), digest = randomBytes(32)
const pub = pack('TD460/published/v1', plan, i32(8), i64(9))
const completed = pack('TD460/reader/v1:live-full:completed:persisted:saved:reconciled',
    plan, i32(8), i64(9), i64(41), digest)
const publication = sign(null, pub, a.privateKey)
const receipt = sign(null, completed, b.privateKey)

test('two distinct device verification keys and exact publication required', () => {
    assert(verify(null, pub, a.publicKey, publication))
    assert(!verify(null, pub, b.publicKey, publication))
    assert(!verify(null, pub, a.publicKey, receipt))
    assert(!verify(null, completed, a.publicKey, receipt))
    assert(!verify(null, completed, b.publicKey, publication))
})
test('tampering with any byte of either transcript fails', () => {
    for (const [body, key, sig] of [[pub,a.publicKey,publication],[completed,b.publicKey,receipt]]) {
        assert(verify(null,body,key,sig))
        for(let i=0;i<body.length;i++) {
            const bad = Buffer.from(body)
            bad[i] ^= 1
            assert(!verify(null,bad,key,sig))
        }
    }
})
test('reader requires both fresh readiness signatures bound to publication', () => {
    const start=100000, end=start+60000
    const ready = pack('TD460/ready/v1',plan,i64(start),i64(end),[1],publication)
    const left=sign(null, ready, a.privateKey), right=sign(null,ready,b.privateKey)
    const accepts=(when,r,l=left,t=right) => when>=start && when<end &&
        verify(null,r,a.publicKey,l) && verify(null,r,b.publicKey,t)
    assert(accepts(end-1,ready))
    assert(!accepts(end,ready))
    assert(!accepts(start-1,ready))
    assert(!accepts(start,ready,right,left))
    assert(!accepts(start,ready.subarray(0,ready.length-64)))
    assert(!accepts(start,pack('TD460/ready/v1',plan,i64(start),i64(end),[0])))
})
