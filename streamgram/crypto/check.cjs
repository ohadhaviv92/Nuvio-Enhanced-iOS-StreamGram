'use strict';
const crypto = require('node:crypto');

function referenceIge(key, iv, data, decrypt) {
  const aes = (decrypt ? crypto.createDecipheriv : crypto.createCipheriv)(`aes-${key.length * 8}-ecb`, key, null);
  aes.setAutoPadding(false);
  const output = Buffer.alloc(data.length);
  let cipher = Buffer.from(iv.subarray(0, 16));
  let plain = Buffer.from(iv.subarray(16, 32));
  for (let offset = 0; offset < data.length; offset += 16) {
    const input = Buffer.from(data.subarray(offset, offset + 16));
    const before = decrypt ? plain : cipher;
    const after = decrypt ? cipher : plain;
    const mixed = Buffer.from(input.map((byte, i) => byte ^ before[i]));
    const block = aes.update(mixed).map((byte, i) => byte ^ after[i]);
    block.copy(output, offset);
    if (decrypt) { cipher = input; plain = block; }
    else { cipher = block; plain = input; }
  }
  return output;
}

function check(binding) {
  for (const length of [16, 24, 32]) {
    const key = crypto.randomBytes(length);
    const iv = crypto.randomBytes(32);
    const data = crypto.randomBytes(4096);
    for (const decrypt of [false, true]) {
      const expected = referenceIge(key, iv, data, decrypt);
      for (const inPlace of [false, true]) {
        const input = Buffer.from(data);
        const output = inPlace ? input : Buffer.alloc(input.length);
        (decrypt ? binding.igeDecrypt : binding.igeEncrypt)(key, iv, input, output);
        if (!output.equals(expected)) throw new Error(`AES-IGE ${length * 8} mismatch`);
      }
    }
    const keys = new Uint8Array(241);
    const state = new Uint8Array(33);
    binding.ctrExpand(key, keys);
    state.set(iv.subarray(0, 16));
    state[32] = 16;
    const stream = Buffer.alloc(3001);
    for (const [from, to] of [[0, 7], [7, 1000], [1000, 1001], [1001, 3001]]) {
      binding.ctr(keys, state, data.subarray(from, to), stream.subarray(from, to));
    }
    const expected = crypto.createCipheriv(`aes-${length * 8}-ctr`, key, iv.subarray(0, 16)).update(data.subarray(0, 3001));
    if (!stream.equals(expected)) throw new Error(`AES-CTR ${length * 8} mismatch`);
  }
  const key = crypto.randomBytes(32), iv = crypto.randomBytes(32), data = crypto.randomBytes(1024 * 1024);
  const output = Buffer.alloc(data.length);
  const start = performance.now();
  binding.igeDecrypt(key, iv, data, output);
  return { status: 'passed', igeMiBPerSecond: Math.round(1000 / (performance.now() - start)) };
}

module.exports = { check, referenceIge };
