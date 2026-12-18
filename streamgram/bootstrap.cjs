'use strict';
// No installer, subprocess, code download, or process.exit in this embedded host.
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { createRequire } = require('node:module');
const { check } = require('./check.cjs');
const bootTime = performance.now();

const resources = __dirname;
const home = process.env.NUVIO_SG_DATA;
if (!home || !path.isAbsolute(home)) throw new Error('NUVIO_SG_DATA must be an absolute writable directory');
fs.mkdirSync(home, { recursive: true, mode: 0o700 });
const port = Number(process.env.NUVIO_SG_PORT || 8770);
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('Invalid StreamGram port');
const stateFile = path.join(home, 'state.json');
const commandFile = path.join(home, 'command.json');
const addonFile = path.join(home, 'addon.json');
const versions = require('./versions.json');
let app, startStreamGram, lastCommand = '', busy = false;
let state = { status: 'stopped', version: versions.streamgram.version, node: process.version, pid: process.pid };
let phase = 'initialize';
let lastLoggedStatus = '';
function publish(patch = {}) {
  state = { ...state, ...patch, updatedAt: Date.now(), rssMiB: Math.round(process.memoryUsage().rss / 1048576) };
  fs.writeFileSync(`${stateFile}.tmp`, JSON.stringify(state), { mode: 0o600 });
  fs.renameSync(`${stateFile}.tmp`, stateFile);
  if (state.status !== lastLoggedStatus || patch.error) {
    lastLoggedStatus = state.status;
    const logFile = path.join(home, 'events.log');
    let lines = [];
    try { lines = fs.readFileSync(logFile, 'utf8').trim().split('\n'); } catch {}
    lines.push(`${new Date().toISOString()} ${state.status}${patch.error ? `: ${patch.error}` : ''}`);
    fs.writeFileSync(logFile, lines.slice(-80).join('\n') + '\n', { mode: 0o600 });
  }
}
function errorMessage(error) {
  // Never surface Nest/Telegram errors containing session/account tokens to host logs.
  if (error?.code === 'EADDRINUSE' || String(error?.message).includes('EADDRINUSE')) return `Port ${port} is in use. Stop the other local server and restart.`;
  if (error?.code === 'EACCES' || error?.code === 'EPERM') return 'Access denied. Check app storage and Local Network permission.';
  const code = /^E[A-Z0-9_]{2,40}$/.test(error?.code || '') ? error.code : 'error';
  return `StreamGram failed during ${phase} (${code}). Restart the app; check the bundled runtime and available memory.`;
}
function readAddon() {
  try {
    const addon = JSON.parse(fs.readFileSync(addonFile, 'utf8'));
    // This private file may contain an account token; never log it or put it in diagnostics.
    return { addonStatus: addon.status, manifestAvailable: Boolean(addon.manifestUrl) };
  } catch { return { addonStatus: 'no-account', manifestAvailable: false }; }
}
function probe() {
  return new Promise(resolve => {
    // Never reuse a socket from the Nest instance that was just closed.
    const request = http.get(`http://127.0.0.1:${port}/health`, { timeout: 2000, agent: false }, response => {
      let body = '';
      response.on('data', chunk => { if (body.length < 8192) body += chunk; });
      response.on('end', () => {
        try { resolve(response.statusCode === 200 && JSON.parse(body).status === 'healthy'); }
        catch { resolve(false); }
      });
    });
    request.on('timeout', () => request.destroy());
    request.on('error', () => resolve(false));
  });
}
async function stop() {
  publish({ status: 'stopping', manifestAvailable: false });
  if (app) { const previous = app; app = undefined; await previous.close(); }
  fs.rmSync(addonFile, { force: true });
  publish({ status: 'stopped', addonStatus: 'no-account', manifestAvailable: false });
}
async function start(began = performance.now()) {
  if (app) return;
  publish({ status: 'starting', error: null, manifestAvailable: false });
  app = await startStreamGram({ embedded: true });
  if (!await probe()) { await stop(); throw new Error('Health check failed'); }
  publish({ status: 'running', startupSeconds: Math.round((performance.now() - began) / 10) / 100,
    listeningHost: app.getHttpServer().address()?.address, ...readAddon() });
}
async function command(action, options = {}) {
  if (action === 'stop') await stop();
  else if (action === 'start') await start();
  else if (action === 'wake') {
    if (app && (!app.getHttpServer().listening || !await probe())) await stop();
    await start();
  } else if (action === 'setLan') {
    await stop();
    process.env.HOST = options.lan === true ? '0.0.0.0' : '127.0.0.1';
    await start();
  } else if (action === 'setAccount') {
    if (typeof options.account !== 'string' || !/^[A-Za-z0-9_-]+$/.test(options.account)) throw new Error('Invalid account selection');
    await stop();
    process.env.STREAMGRAM_ADDON_ACCOUNT_TOKEN = options.account;
    await start();
  }
}

async function initialize() {
  require('./build-environment.cjs').applyBuildEnvironment(resources);
  // Prevent the dependency graph from terminating the containing iOS process.
  process.exit = () => { throw new Error('Embedded StreamGram cannot exit the host'); };
  Object.assign(process.env, {
    NODE_ENV: 'production', STREAMGRAM_EMBEDDED: '1',
    DATA_DIR: path.join(home, 'data'), STREAMGRAM_ADDON_EXPORT_FILE: addonFile,
    HOST: process.env.NUVIO_SG_LAN === '1' ? '0.0.0.0' : '127.0.0.1',
    PORT: String(port), PUBLIC_URL: `http://127.0.0.1:${port}`,
  });
  phase = 'crypto-link';
  const binding = process._linkedBinding('nuvio_cifrante');
  phase = 'crypto-check';
  const cryptoResult = check(binding);
  phase = 'cifrante-load';
  const load = createRequire(path.join(resources, 'server/package.json'));
  const cifrante = load('cifrante');
  // Verify cifrante actually selected our bridge, not merely that the bridge works.
  const key = Buffer.alloc(32, 7), iv = Buffer.alloc(32, 9), input = Buffer.alloc(32, 11);
  const expected = Buffer.alloc(32);
  binding.igeEncrypt(key, iv, input, expected);
  phase = 'cifrante-check';
  const cipher = cifrante.aes.ige(key);
  if (cipher.backend !== 'native') throw new Error('cifrante did not select the linked native bridge');
  const encrypted = cipher.encryptSync(input, { iv });
  if (!Buffer.from(encrypted).equals(expected)) throw new Error('cifrante bridge integration failed');
  cipher.dispose();
  phase = 'server-load';
  ({ startStreamGram } = load('./dist/bootstrap.js'));
  publish({ crypto: cryptoResult });
  phase = 'server-start';
  await start(bootTime);
  setInterval(async () => {
    if (busy) return;
    busy = true;
    try {
      let next;
      try { next = JSON.parse(fs.readFileSync(commandFile, 'utf8')); } catch {}
      if (next?.id && next.id !== lastCommand) {
        lastCommand = next.id;
        await command(next.action, next);
        publish({ commandId: lastCommand });
      }
      publish(app ? readAddon() : {});
    } catch (error) {
      try { await stop(); } catch {}
      publish({ status: 'failed', error: errorMessage(error) });
    } finally { busy = false; }
  }, 500);
}
initialize().catch(error => {
  publish({ status: 'failed', error: errorMessage(error) });
  // Keep Node alive so Swift never tries to initialize Node a second time.
  setInterval(() => {}, 60000);
});
