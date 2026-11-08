#!/usr/bin/env node
// ══════════════════════════════════════════════════════════════════════════════
// Zevorix AI & Gradiometer — Backend v10.0 (The Absolute Complete Version)
// Features: Google Play (Multi-App) · NOWPayments · HF Router · Agnes · Replicate
// ══════════════════════════════════════════════════════════════════════════════

'use strict';

const express = require('express');
const crypto = require('crypto');
const admin = require('firebase-admin');
const multer = require('multer');
const fs = require('fs');
const nacl = require('tweetnacl');
const dns = require('dns').promises;
const net = require('net');

// ============================================================================
// 1. Environment & Initialization
// ============================================================================
const LICENSE_SECRET           = process.env.LICENSE_SECRET;
const ED25519_PRIVATE_KEY_RAW  = (process.env.ED25519_PRIVATE_KEY || '').trim();
const FIREBASE_SERVICE_ACCOUNT = process.env.FIREBASE_SERVICE_ACCOUNT;
const FIREBASE_STORAGE_BUCKET  = process.env.FIREBASE_STORAGE_BUCKET;
const REPLICATE_TOKEN          = process.env.REPLICATE_TOKEN;
const BASE_URL                 = (process.env.BASE_URL || '').replace(/\/+$/, '');

const REPLICATE_VIDEO_VERSION      = process.env.REPLICATE_VIDEO_VERSION;
const REPLICATE_MUSIC_VERSION      = process.env.REPLICATE_MUSIC_VERSION;
const REPLICATE_EDIT_VIDEO_VERSION = process.env.REPLICATE_EDIT_VIDEO_VERSION;

// NOWPayments
const NOWPAYMENTS_API_KEY      = process.env.NOWPAYMENTS_API_KEY;
const NOWPAYMENTS_IPN_SECRET   = process.env.NOWPAYMENTS_IPN_SECRET;

const GEMINI_API_KEYS = (process.env.GEMINI_API_KEY || '').split(',').map(k => k.trim()).filter(Boolean);
let currentGeminiKeyIndex = 0;
const deadGeminiKeys = new Set();

function getNextGeminiKey() {
    if (GEMINI_API_KEYS.length === 0) return null;
    for (let i = 0; i < GEMINI_API_KEYS.length; i++) {
        const key = GEMINI_API_KEYS[currentGeminiKeyIndex];
        currentGeminiKeyIndex = (currentGeminiKeyIndex + 1) % GEMINI_API_KEYS.length;
        if (!deadGeminiKeys.has(key)) return key;
    }
    deadGeminiKeys.clear();
    return GEMINI_API_KEYS[0];
}

const OPENAI_API_KEY = (process.env.OPENAI_API_KEY || '').trim();
const CLAUDE_API_KEY = (process.env.CLAUDE_API_KEY || '').trim();

if (!LICENSE_SECRET) { console.error('FATAL: LICENSE_SECRET is missing!'); process.exit(1); }

const ED25519_PRIVATE_KEY = (() => {
    if (!ED25519_PRIVATE_KEY_RAW) { console.error('FATAL: ED25519_PRIVATE_KEY missing!'); process.exit(1); }
    let bytes;
    try {
        bytes = /^[0-9a-fA-F]{128}$/.test(ED25519_PRIVATE_KEY_RAW)
            ? Buffer.from(ED25519_PRIVATE_KEY_RAW, 'hex')
            : Buffer.from(ED25519_PRIVATE_KEY_RAW, 'base64');
    } catch (e) { console.error('FATAL: ED25519_PRIVATE_KEY decode failed:', e.message); process.exit(1); }
    if (!bytes || bytes.length !== 64) { console.error('FATAL: ED25519_PRIVATE_KEY must be 64 bytes'); process.exit(1); }
    return bytes;
})();
const ED25519_PUBLIC_KEY = nacl.sign.keyPair.fromSecretKey(ED25519_PRIVATE_KEY).publicKey;

console.log('🔐 Ed25519 loaded (pub: ' + Buffer.from(ED25519_PUBLIC_KEY).toString('hex').substring(0, 16) + '…)');

// Google Play Developer API
let androidPublisher = null;
try {
    const { google } = require('googleapis');
    const playCreds = JSON.parse(process.env.PLAY_SERVICE_ACCOUNT || '{}');
    if (playCreds.client_email && playCreds.private_key) {
        const auth = new google.auth.GoogleAuth({
            credentials: playCreds,
            scopes: ['https://www.googleapis.com/auth/androidpublisher']
        });
        androidPublisher = google.androidpublisher({ version: 'v3', auth });
        console.log('✅ Google Play Developer API ready');
    } else {
        console.warn('⚠️ Play API not configured: PLAY_SERVICE_ACCOUNT missing');
    }
} catch (e) {
    console.warn('⚠️ Play API not configured:', e.message);
}

process.on('uncaughtException', (err) => console.error('❌ CRITICAL:', err.message, err.stack));
process.on('unhandledRejection', (reason) => console.error('❌ UNHANDLED:', reason));

const app = express();
app.set('trust proxy', 1);
app.use(express.json({ limit: '25mb' }));

const upload = multer({
    storage: multer.memoryStorage(),
    limits: { fileSize: 100 * 1024 * 1024 }
});

// ============================================================================
// 2. Firebase Admin
// ============================================================================
let firebaseReady = false;
let db = null, bucket = null;

try {
    let sa = null;
    if (process.env.FIREBASE_KEY_BASE64) {
        sa = JSON.parse(Buffer.from(process.env.FIREBASE_KEY_BASE64, 'base64').toString('utf8'));
    } else if (fs.existsSync('/etc/secrets/firebase-key.json')) {
        sa = JSON.parse(fs.readFileSync('/etc/secrets/firebase-key.json', 'utf8'));
    } else if (FIREBASE_SERVICE_ACCOUNT) {
        sa = JSON.parse(FIREBASE_SERVICE_ACCOUNT);
        if (sa.private_key) sa.private_key = sa.private_key.replace(/\\n/g, '\n');
    }
    if (sa) {
        admin.initializeApp({
            credential: admin.credential.cert(sa),
            storageBucket: FIREBASE_STORAGE_BUCKET || `${sa.project_id}.appspot.com`
        });
        db = admin.firestore();
        bucket = admin.storage().bucket();
        firebaseReady = true;
        console.log('🔥 Firebase ready.');
    } else { console.warn('⚠️ Firebase key missing — DB features disabled.'); }
} catch (e) { console.error('❌ Firebase init failed:', e.message); }

let gradDb = null;
try {
    const gradKeyB64 = process.env.GRADIOMETER_FIREBASE_KEY_BASE64;
    if (gradKeyB64) {
        const gradSA = JSON.parse(Buffer.from(gradKeyB64, 'base64').toString('utf8'));
        if (gradSA.private_key) gradSA.private_key = gradSA.private_key.replace(/\\n/g, '\n');
        const gradApp = admin.initializeApp({ credential: admin.credential.cert(gradSA) }, 'gradiometer');
        gradDb = admin.firestore(gradApp);
        console.log('🔥 Gradiometer Firebase ready.');
    }
} catch (e) { console.error('❌ Gradiometer Firebase failed:', e.message); }

// ============================================================================
// 3. Helpers
// ============================================================================
function deepSort(obj) {
    if (Array.isArray(obj)) return obj.map(deepSort);
    if (obj !== null && typeof obj === 'object') {
        return Object.keys(obj).sort().reduce((r, k) => { r[k] = deepSort(obj[k]); return r; }, {});
    }
    return obj;
}
function safeEqual(a, b) {
    const x = Buffer.from(String(a || '')); const y = Buffer.from(String(b || ''));
    return x.length === y.length && crypto.timingSafeEqual(x, y);
}
function normalizeRole(role) {
    return (role === 'assistant' || role === 'model') ? 'assistant' : 'user';
}
function toGeminiRole(role) {
    return normalizeRole(role) === 'assistant' ? 'model' : 'user';
}

const BASE58_ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
const NONCE_ALPHABET  = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
const NONCE_LEN = 8, SIGNATURE_BYTES = 64, MAX_CODE_LENGTH = 160;

function base58Encode(bytes) {
    let n = 0n; for (const b of bytes) n = n * 256n + BigInt(b);
    let out = ''; while (n > 0n) { const r = Number(n % 58n); out = BASE58_ALPHABET[r] + out; n /= 58n; }
    for (const b of bytes) { if (b === 0) out = '1' + out; else break; }
    return out;
}
function base58Decode(str) {
    if (!str || str.length === 0 || str.length > 100) return null;
    let n = 0n; for (const ch of str) { const i = BASE58_ALPHABET.indexOf(ch); if (i < 0) return null; n = n * 58n + BigInt(i); }
    const bytes = []; while (n > 0n) { bytes.unshift(Number(n % 256n)); n /= 256n; }
    let lead = 0; for (const ch of str) { if (ch === '1') lead++; else break; }
    const r = Buffer.alloc(lead + bytes.length);
    for (let i = 0; i < bytes.length; i++) r[lead + i] = bytes[i];
    return r;
}
function generateLicenseKey() {
    let nonce = ''; const bytes = crypto.randomBytes(NONCE_LEN);
    for (let i = 0; i < NONCE_LEN; i++) nonce += NONCE_ALPHABET.charAt(bytes[i] % NONCE_ALPHABET.length);
    const sig = nacl.sign.detached(Buffer.from(nonce, 'utf-8'), ED25519_PRIVATE_KEY);
    return `ZEV-${nonce}-${base58Encode(sig)}`;
}
function isValidLicenseKey(key) {
    if (!key || typeof key !== 'string') return false;
    const t = key.trim();
    if (t.length > MAX_CODE_LENGTH) return false;
    const p = t.split('-'); if (p.length !== 3 || p[0].toUpperCase() !== 'ZEV') return false;
    const nonce = p[1].toUpperCase(), sig = p[2];
    if (nonce.length !== NONCE_LEN || !/^[A-Z2-7]+$/.test(nonce)) return false;
    if (sig.length < 80 || sig.length > 90) return false;
    const sb = base58Decode(sig);
    if (!sb || sb.length !== SIGNATURE_BYTES) return false;
    try { return nacl.sign.detached.verify(Buffer.from(nonce, 'utf-8'), sb, ED25519_PUBLIC_KEY); }
    catch { return false; }
}
const isValidDeviceId = (id) => typeof id === 'string' && /^[A-Za-z0-9_-]{6,64}$/.test(id);
const isValidJobId = (id) => typeof id === 'string' && /^[A-Za-z0-9]{10,40}$/.test(id);
const webhookToken = (d, t, j) => crypto.createHmac('sha256', LICENSE_SECRET).update(`WH|${d}|${t}|${j || ''}`).digest('hex').substring(0, 32);

// ============================================================================
// 4. Rate Limiter
// ============================================================================
class RateLimiter {
    constructor(maxPerWindow, windowMs, label) {
        this.maxPerWindow = maxPerWindow;
        this.windowMs = windowMs;
        this.label = label || 'rl';
        this.buckets = new Map();
        setInterval(() => this.cleanup(), 3_600_000).unref();
    }
    check(key) {
        const now = Date.now();
        let bucket = this.buckets.get(key);
        if (!bucket || now > bucket.resetAt) {
            bucket = { count: 0, resetAt: now + this.windowMs };
            this.buckets.set(key, bucket);
        }
        bucket.count++;
        return {
            allowed: bucket.count <= this.maxPerWindow,
            remaining: Math.max(0, this.maxPerWindow - bucket.count),
            resetAt: bucket.resetAt
        };
    }
    cleanup() {
        const now = Date.now();
        for (const [key, bucket] of this.buckets) {
            if (now > bucket.resetAt) this.buckets.delete(key);
        }
    }
}

const aiChatLimiter = new RateLimiter(30, 60_000, 'ai');
const ttsLimiter    = new RateLimiter(20, 60_000, 'tts');
const saveLimiter   = new RateLimiter(20, 60_000, 'save');
const playLimiter   = new RateLimiter(10, 60_000, 'play');
const reportLimiter = new RateLimiter(10, 60_000, 'report');

// ============================================================================
// 5. SSRF Guard & Fetch
// ============================================================================
function isPrivateIP(ip) {
    if (net.isIPv4(ip)) {
        const p = ip.split('.').map(Number);
        if (p[0] === 10 || p[0] === 127 || p[0] === 0) return true;
        if (p[0] === 169 && p[1] === 254) return true;
        if (p[0] === 192 && p[1] === 168) return true;
        if (p[0] === 172 && p[1] >= 16 && p[1] <= 31) return true;
        if (p[0] === 100 && p[1] >= 64 && p[1] <= 127) return true;
        return false;
    }
    if (net.isIPv6(ip)) {
        const lower = ip.toLowerCase();
        if (lower === '::1' || lower === '::') return true;
        if (/^f[cd][0-9a-f]{2}:/.test(lower)) return true;
        if (/^fe[89ab][0-9a-f]:/.test(lower)) return true;
        const m = lower.match(/^::ffff:(\d+\.\d+\.\d+\.\d+)$/);
        if (m) return isPrivateIP(m[1]);
        return false;
    }
    return false;
}

async function isSafeRemoteUrl(urlStr) {
    try {
        const u = new URL(urlStr);
        if (u.protocol !== 'https:') return { ok: false, reason: 'not https' };
        const host = u.hostname.toLowerCase();
        if (isPrivateIP(host)) return { ok: false, reason: 'private ip' };
        if (host === 'localhost' || host.endsWith('.local') || host.endsWith('.internal')) {
            return { ok: false, reason: 'local host' };
        }
        const dnsCheck = async () => {
            try { const v4 = await dns.resolve4(host); for (const a of v4) if (isPrivateIP(a)) throw new Error('private DNS'); } catch (e) { if (/private DNS/.test(e.message)) throw e; }
            try { const v6 = await dns.resolve6(host); for (const a of v6) if (isPrivateIP(a)) throw new Error('private DNS v6'); } catch (e) { if (/private DNS v6/.test(e.message)) throw e; }
        };
        await Promise.race([
            dnsCheck(),
            new Promise((_, rej) => setTimeout(() => rej(new Error('dns timeout')), 3000))
        ]).catch(e => { if (/private DNS/.test(e.message)) throw e; });
        return { ok: true };
    } catch (e) {
        return { ok: false, reason: e.message || 'invalid' };
    }
}

const DEFAULT_TIMEOUT_MS = parseInt(process.env.AI_TIMEOUT_MS) || 300_000;
async function fetchWithTimeout(url, options = {}, timeoutMs = DEFAULT_TIMEOUT_MS) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const outer = options.signal;
    if (outer) {
        if (outer.aborted) controller.abort();
        else outer.addEventListener('abort', () => controller.abort(), { once: true });
    }
    try {
        return await fetch(url, { ...options, signal: controller.signal });
    } finally { clearTimeout(timer); }
}

// ============================================================================
// 6. Credits
// ============================================================================
async function deductCredits(licenseKey, deviceId, cost, type, prompt) {
    if (!firebaseReady) throw new Error('DB_NOT_READY');
    if (!Number.isInteger(cost) || cost < 1 || cost > 200) throw new Error('INVALID_COST');
    const ref = db.collection('licenses').doc(licenseKey);
    const jobRef = db.collection('jobs').doc();
    const remaining = await db.runTransaction(async (tx) => {
        const doc = await tx.get(ref);
        if (!doc.exists) throw new Error('INVALID_LICENSE');
        const data = doc.data();
        if (data.deviceId && data.deviceId !== deviceId) throw new Error('LICENSE_BOUND_TO_OTHER_DEVICE');
        const cur = data.credits || 0;
        if (cur < cost) throw new Error('INSUFFICIENT_CREDITS');
        tx.update(ref, {
            deviceId,
            credits: admin.firestore.FieldValue.increment(-cost),
            lastUsedAt: admin.firestore.FieldValue.serverTimestamp()
        });
        tx.set(jobRef, {
            licenseKey, deviceId, type, cost,
            prompt: String(prompt || '').slice(0, 200),
            status: 'pending', refunded: false,
            createdAt: admin.firestore.FieldValue.serverTimestamp()
        });
        return cur - cost;
    });
    return { remaining, jobId: jobRef.id };
}

async function failJob(jobId, reason) {
    if (!firebaseReady || !jobId) return { refunded: false };
    const jobRef = db.collection('jobs').doc(jobId);
    const failureRef = db.collection('failures').doc();
    return await db.runTransaction(async (tx) => {
        const jd = await tx.get(jobRef);
        if (!jd.exists) return { refunded: false };
        const job = jd.data();
        if (job.status === 'failed') return { refunded: !!job.refunded };
        let licRef = null;
        if (job.licenseKey && job.cost > 0) licRef = db.collection('licenses').doc(job.licenseKey);
        if (licRef) tx.update(licRef, { credits: admin.firestore.FieldValue.increment(job.cost) });
        tx.update(jobRef, {
            status: 'failed', refunded: !!licRef,
            failReason: String(reason).slice(0, 500),
            failedAt: admin.firestore.FieldValue.serverTimestamp()
        });
        tx.set(failureRef, {
            jobId, deviceId: job.deviceId, licenseKey: job.licenseKey || null,
            type: job.type, cost: job.cost, prompt: job.prompt || '',
            reason: String(reason).slice(0, 500), refunded: !!licRef,
            createdAt: admin.firestore.FieldValue.serverTimestamp()
        });
        return { refunded: !!licRef };
    });
}

async function refundPartial(jobId, ratio = 0.5) {
    if (!firebaseReady || !jobId) return;
    try {
        await db.runTransaction(async (tx) => {
            const jobRef = db.collection('jobs').doc(jobId);
            const jd = await tx.get(jobRef);
            if (!jd.exists) return;
            const job = jd.data();
            if (job.refunded) return;
            const refund = Math.floor((job.cost || 1) * ratio);
            if (refund <= 0) return;
            if (job.licenseKey) {
                tx.update(db.collection('licenses').doc(job.licenseKey), {
                    credits: admin.firestore.FieldValue.increment(refund)
                });
            }
            tx.update(jobRef, {
                status: 'completed_partial',
                refunded: true,
                partialRefund: refund,
                completedAt: admin.firestore.FieldValue.serverTimestamp()
            });
        });
    } catch (e) { console.error('refundPartial failed:', e.message); }
}

// ============================================================================
// 7. AI Providers (Full Code)
// ============================================================================
const GEMINI_MODELS = ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.7-flash', 'gemini-3.6-flash', 'gemini-3.5-flash', 'gemini-3.8-flash', 'gemini-3.8-live', 'gemini-3.8-live-extended-thinking'];
const OPENAI_MODELS = ['gpt-6-luna', 'gpt-6.1-terra', 'gpt-6.1-sol', 'gpt-6-astra'];
const CLAUDE_MODELS = ['claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5', 'claude-fable-5-1'];
const OPENAI_MODEL = OPENAI_MODELS[0];
const CLAUDE_MODEL = CLAUDE_MODELS[0];

function pickModel(provider, requested) {
    const list = provider === 'gemini' ? GEMINI_MODELS : provider === 'openai' ? OPENAI_MODELS : provider === 'claude' ? CLAUDE_MODELS : [];
    const m = requested && typeof requested === 'object' ? requested[provider] : null;
    return (typeof m === 'string' && list.includes(m)) ? m : null;
}

const PROVIDER_MODELS = { gemini: GEMINI_MODELS, openai: OPENAI_MODELS, claude: CLAUDE_MODELS };
const MAX_MODELS_PER_PROVIDER = parseInt(process.env.MAX_MODELS_PER_PROVIDER) || 3;
const MODEL_COOLDOWN_MS = parseInt(process.env.MODEL_COOLDOWN_MS) || 60_000;
const FIRST_CHUNK_TIMEOUT_MS = parseInt(process.env.AI_FIRST_CHUNK_TIMEOUT_MS) || 30_000;
const STREAM_START_DEADLINE_MS = parseInt(process.env.AI_STREAM_START_DEADLINE_MS) || 90_000;
const ATTEMPT_TIMEOUT_MS = parseInt(process.env.AI_ATTEMPT_TIMEOUT_MS) || 120_000;
const modelCooldown = new Map();

function providerHasKey(p) {
    if (p === 'gemini') return GEMINI_API_KEYS.length > 0;
    if (p === 'openai') return !!OPENAI_API_KEY;
    if (p === 'claude') return !!CLAUDE_API_KEY;
    return false;
}

function markModelFailed(provider, model, err) {
    const msg = String((err && err.message) || '');
    if (/: no key/.test(msg)) return;
    const m = msg.match(/^(?:gemini|openai|claude) (\d{3}):/);
    const status = m ? parseInt(m[1], 10) : 0;
    let ms = 0;
    if (status === 404) ms = 10 * 60_000;
    else if (status === 429 || status >= 500) ms = MODEL_COOLDOWN_MS;
    else if (!status) ms = Math.min(MODEL_COOLDOWN_MS, 30_000);
    if (ms) modelCooldown.set(`${provider}:${model}`, Date.now() + ms);
}
function markModelOk(provider, model) { modelCooldown.delete(`${provider}:${model}`); }

function buildModelChain(order, models, fallback) {
    const chain = [];
    const seen = new Set();
    for (const p of order) {
        const list = PROVIDER_MODELS[p];
        if (!list || seen.has(p) || !providerHasKey(p)) continue;
        seen.add(p);
        const chosen = pickModel(p, models) || list[0];
        const rest = list.filter(m => m !== chosen);
        const ordered = fallback === false ? [chosen] : [chosen, ...rest].slice(0, MAX_MODELS_PER_PROVIDER);
        for (const model of ordered) chain.push({ provider: p, model });
    }
    const now = Date.now();
    const cooling = e => (modelCooldown.get(`${e.provider}:${e.model}`) || 0) > now;
    return [...chain.filter(e => !cooling(e)), ...chain.filter(cooling)];
}

async function* guardFirstChunk(stream, ms, abortController) {
    const it = stream[Symbol.asyncIterator]();
    let first = true;
    try {
        while (true) {
            let r;
            if (first) {
                let timer;
                const nextP = it.next(); nextP.catch(() => {});
                const timeout = new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('first chunk timeout')), ms); });
                try { r = await Promise.race([nextP, timeout]); } finally { clearTimeout(timer); }
                first = false;
            } else { r = await it.next(); }
            if (r.done) return;
            yield r.value;
        }
    } finally {
        if (abortController) abortController.abort();
        try { Promise.resolve(it.return && it.return()).catch(() => {}); } catch (_) {}
    }
}

function toGeminiParts(messages, attachments) {
    const parts = [];
    if (attachments) {
        for (const a of attachments) {
            if (a.mime && a.mime.startsWith('image/')) parts.push({ inline_data: { mime_type: a.mime, data: a.data } });
            else if (a.mime === 'application/pdf') parts.push({ inline_data: { mime_type: 'application/pdf', data: a.data } });
            else {
                try { const text = Buffer.from(a.data, 'base64').toString('utf8'); parts.push({ text: `\n--- FILE: ${a.name} ---\n${text}\n--- END FILE ---\n` }); } catch (_) {}
            }
        }
    }
    parts.push({ text: messages[messages.length - 1].content });
    return parts;
}

async function callGemini(apiKey, model, messages, systemPrompt, attachments, signal) {
    const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`;
    const body = { system_instruction: { parts: [{ text: systemPrompt }] }, contents: [...messages.slice(0, -1).map(m => ({ role: toGeminiRole(m.role), parts: [{ text: m.content }] })), { role: 'user', parts: toGeminiParts(messages, attachments) }], generationConfig: { maxOutputTokens: 16384 } };
    const res = await fetchWithTimeout(url, { method: 'POST', headers: { 'x-goog-api-key': apiKey, 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
    const raw = await res.text();
    if (!res.ok) throw new Error(`gemini ${res.status}: ${raw.slice(0, 200)}`);
    const json = JSON.parse(raw);
    const text = (json.candidates?.[0]?.content?.parts || []).map(p => p.text || '').join('').trim();
    if (!text) throw new Error('gemini: empty');
    return { text, provider: 'gemini', model };
}

async function callOpenAI(apiKey, model, messages, systemPrompt, signal) {
    const url = 'https://api.openai.com/v1/chat/completions';
    const normalized = messages.map(m => ({ role: normalizeRole(m.role), content: m.content }));
    const body = { model, messages: [{ role: 'system', content: systemPrompt }, ...normalized], max_tokens: 8192 };
    const res = await fetchWithTimeout(url, { method: 'POST', headers: { 'Authorization': `Bearer ${apiKey}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
    const raw = await res.text();
    if (!res.ok) throw new Error(`openai ${res.status}: ${raw.slice(0, 200)}`);
    const json = JSON.parse(raw);
    const text = json.choices?.[0]?.message?.content?.trim();
    if (!text) throw new Error('openai: empty');
    return { text, provider: 'openai', model };
}

async function callClaude(apiKey, model, messages, systemPrompt, attachments, signal) {
    const url = 'https://api.anthropic.com/v1/messages';
    const claudeMessages = messages.map(m => ({ role: normalizeRole(m.role), content: m.content }));
    if (attachments && attachments.length > 0) {
        const lastMsg = claudeMessages[claudeMessages.length - 1];
        const contentParts = [];
        for (const a of attachments) { if (a.mime && (a.mime.startsWith('image/') || a.mime === 'application/pdf')) contentParts.push({ type: a.mime === 'application/pdf' ? 'document' : 'image', source: { type: 'base64', media_type: a.mime, data: a.data } }); }
        contentParts.push({ type: 'text', text: lastMsg.content }); lastMsg.content = contentParts;
    }
    const body = { model, max_tokens: 8192, system: systemPrompt, messages: claudeMessages };
    const res = await fetchWithTimeout(url, { method: 'POST', headers: { 'x-api-key': apiKey, 'anthropic-version': '2023-06-01', 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
    const raw = await res.text();
    if (!res.ok) throw new Error(`claude ${res.status}: ${raw.slice(0, 200)}`);
    const json = JSON.parse(raw);
    const text = (json.content || []).filter(b => b.type === 'text').map(b => b.text).join('').trim();
    if (!text) throw new Error('claude: empty');
    return { text, provider: 'claude', model };
}

async function tryProvider(provider, messages, systemPrompt, attachments, models) {
    if (provider === 'gemini') {
        let lastErr;
        const maxAttempts = Math.max(3, Math.min(GEMINI_API_KEYS.length * 2, 6));
        for (let attempt = 0; attempt < maxAttempts; attempt++) {
            const apiKey = getNextGeminiKey();
            if (!apiKey) throw new Error('gemini: no key');
            const chosen = pickModel('gemini', models);
            const chain = chosen ? [chosen, ...GEMINI_MODELS.filter(m => m !== chosen)] : GEMINI_MODELS;
            const model = chain[attempt % chain.length];
            try { return await callGemini(apiKey, model, messages, systemPrompt, attachments); }
            catch (e) { lastErr = e; if (/\b40[13]\b/.test(e.message) && /api key|invalid/i.test(e.message)) deadGeminiKeys.add(apiKey); }
        }
        throw lastErr;
    }
    if (provider === 'openai') {
        if (!OPENAI_API_KEY) throw new Error('openai: no key');
        return await callOpenAI(OPENAI_API_KEY, pickModel('openai', models) || OPENAI_MODEL, messages, systemPrompt);
    }
    if (provider === 'claude') {
        if (!CLAUDE_API_KEY) throw new Error('claude: no key');
        return await callClaude(CLAUDE_API_KEY, pickModel('claude', models) || CLAUDE_MODEL, messages, systemPrompt, attachments);
    }
    throw new Error('unknown provider: ' + provider);
}

async function* streamGemini(apiKey, model, messages, systemPrompt, attachments, signal) {
    const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:streamGenerateContent?alt=sse`;
    const body = { system_instruction: { parts: [{ text: systemPrompt }] }, contents: [...messages.slice(0, -1).map(m => ({ role: toGeminiRole(m.role), parts: [{ text: m.content }] })), { role: 'user', parts: toGeminiParts(messages, attachments) }], generationConfig: { maxOutputTokens: 16384 } };
    const res = await fetchWithTimeout(url, { method: 'POST', headers: { 'x-goog-api-key': apiKey, 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
    if (!res.ok) throw new Error(`gemini ${res.status}: ${await res.text()}`);
    const reader = res.body.getReader(); const decoder = new TextDecoder('utf-8'); let buffer = '';
    while (true) {
        const { done, value } = await reader.read(); if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n'); buffer = lines.pop();
        for (const line of lines) {
            if (!line.startsWith('data: ')) continue;
            const data = line.slice(6); if (data === '[DONE]') continue;
            try { const json = JSON.parse(data); const text = (json.candidates?.[0]?.content?.parts || []).map(p => p.text || '').join(''); if (text) yield text; } catch (_) {}
        }
    }
}

async function* streamOpenAI(apiKey, model, messages, systemPrompt, signal) {
    const url = 'https://api.openai.com/v1/chat/completions';
    const normalized = messages.map(m => ({ role: normalizeRole(m.role), content: m.content }));
    const body = { model, messages: [{ role: 'system', content: systemPrompt }, ...normalized], stream: true, max_tokens: 8192 };
    const res = await fetchWithTimeout(url, { method: 'POST', headers: { 'Authorization': `Bearer ${apiKey}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
    if (!res.ok) throw new Error(`openai ${res.status}: ${await res.text()}`);
    const reader = res.body.getReader(); const decoder = new TextDecoder('utf-8'); let buffer = '';
    while (true) {
        const { done, value } = await reader.read(); if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n'); buffer = lines.pop();
        for (const line of lines) {
            if (!line.startsWith('data: ')) continue;
            const data = line.slice(6); if (data === '[DONE]') continue;
            try { const json = JSON.parse(data); const text = json.choices?.[0]?.delta?.content; if (text) yield text; } catch (_) {}
        }
    }
}

async function* streamClaude(apiKey, model, messages, systemPrompt, attachments, signal) {
    const url = 'https://api.anthropic.com/v1/messages';
    const claudeMessages = messages.map(m => ({ role: normalizeRole(m.role), content: m.content }));
    if (attachments && attachments.length > 0) {
        const lastMsg = claudeMessages[claudeMessages.length - 1]; const contentParts = [];
        for (const a of attachments) { if (a.mime && (a.mime.startsWith('image/') || a.mime === 'application/pdf')) contentParts.push({ type: a.mime === 'application/pdf' ? 'document' : 'image', source: { type: 'base64', media_type: a.mime, data: a.data } }); }
        contentParts.push({ type: 'text', text: lastMsg.content }); lastMsg.content = contentParts;
    }
    const body = { model, max_tokens: 8192, system: systemPrompt, messages: claudeMessages, stream: true };
    const res = await fetchWithTimeout(url, { method: 'POST', headers: { 'x-api-key': apiKey, 'anthropic-version': '2023-06-01', 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
    if (!res.ok) throw new Error(`claude ${res.status}: ${await res.text()}`);
    const reader = res.body.getReader(); const decoder = new TextDecoder('utf-8'); let buffer = '';
    while (true) {
        const { done, value } = await reader.read(); if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n'); buffer = lines.pop();
        for (const line of lines) {
            if (!line.startsWith('data: ')) continue;
            try { const json = JSON.parse(line.slice(6)); if (json.type === 'content_block_delta' && json.delta?.text) yield json.delta.text; } catch (_) {}
        }
    }
}

// ============================================================================
// 8. Public Routes & AI Endpoints (Base)
// ============================================================================
app.get('/', (req, res) => {
    res.json({
        status: 'ok',
        version: 'v10.0-absolute',
        features: {
            firebase: firebaseReady,
            gradiometer: !!gradDb,
            replicate: !!REPLICATE_TOKEN,
            ai: { gemini: GEMINI_API_KEYS.length > 0, openai: !!OPENAI_API_KEY, claude: !!CLAUDE_API_KEY },
            license: 'ed25519',
            streaming: true,
            tts: !!OPENAI_API_KEY,
            play_billing: !!androidPublisher,
            nowpayments: !!NOWPAYMENTS_API_KEY,
            hf_router: !!process.env.HF_TOKEN
        }
    });
});

app.post('/api/balance', async (req, res) => {
    if (!firebaseReady) return res.status(503).json({ error: 'Service not ready' });
    const { licenseKey, deviceId } = req.body || {};
    if (!isValidLicenseKey(licenseKey) || !isValidDeviceId(deviceId)) return res.status(400).json({ error: 'Invalid request' });
    try {
        const doc = await db.collection('licenses').doc(licenseKey).get();
        if (!doc.exists) return res.status(404).json({ error: 'License not found' });
        const data = doc.data();
        if (data.deviceId && data.deviceId !== deviceId) return res.status(403).json({ error: 'License used on another device' });
        res.json({ credits: data.credits || 0 });
    } catch (e) { res.status(500).json({ error: 'Internal error' }); }
});

app.post('/api/ai/chat/stream', async (req, res) => {
    const body = req.body || {};
    const { licenseKey, deviceId, messages, systemPrompt, provider, providers, attachments, models, fallback } = body;
    const cost = typeof body.cost === 'number' ? Math.max(1, Math.min(10, Math.floor(body.cost))) : 1;
    if (!isValidDeviceId(deviceId) || !isValidLicenseKey(licenseKey) || !Array.isArray(messages) || messages.length === 0) return res.status(400).json({ error: 'Invalid request' });
    if (!firebaseReady) return res.status(503).json({ error: 'Service not ready' });
    const rl = aiChatLimiter.check(licenseKey); if (!rl.allowed) return res.status(429).json({ error: 'RATE_LIMIT' });

    let jobId = null;
    try { const d = await deductCredits(licenseKey, deviceId, cost, 'chat', String(messages[messages.length - 1].content || '').slice(0, 200)); jobId = d.jobId; }
    catch (e) { if (e.message === 'INSUFFICIENT_CREDITS') return res.status(402).json({ error: 'INSUFFICIENT_CREDITS' }); return res.status(401).json({ error: 'INVALID_LICENSE' }); }

    res.setHeader('Content-Type', 'text/event-stream; charset=utf-8');
    res.setHeader('Cache-Control', 'no-cache, no-transform');
    res.setHeader('Connection', 'keep-alive');
    res.setHeader('X-Accel-Buffering', 'no');
    if (res.socket) res.socket.setNoDelay(true);
    res.flushHeaders();

    let clientDisconnected = false; res.on('close', () => { if (!res.writableEnded) clientDisconnected = true; });
    const sendChunk = (text) => { if (!clientDisconnected) { res.write(`data: ${JSON.stringify({ text })}\n\n`); if (typeof res.flush === 'function') res.flush(); } };
    const endStream = () => { if (!clientDisconnected) { res.write('data: [DONE]\n\n'); res.end(); } };
    const sendError = (msg) => { if (!clientDisconnected) { res.write(`data: ${JSON.stringify({ error: msg })}\n\n`); res.end(); } };

    const order = Array.isArray(providers) && providers.length > 0 ? providers : (provider ? [provider] : ['gemini', 'openai', 'claude']);
    const chain = buildModelChain(order, models, fallback);
    const startedAt = Date.now(); let sentAnyChunk = false; let success = false;

    for (const { provider: p, model } of chain) {
        if (clientDisconnected || sentAnyChunk) break;
        if (Date.now() - startedAt > STREAM_START_DEADLINE_MS) break;
        const ac = new AbortController();
        try {
            let stream;
            if (p === 'gemini') { const apiKey = getNextGeminiKey(); if (!apiKey) continue; stream = streamGemini(apiKey, model, messages, systemPrompt || '', attachments || [], ac.signal); }
            else if (p === 'openai' && OPENAI_API_KEY) stream = streamOpenAI(OPENAI_API_KEY, model, messages, systemPrompt || '', ac.signal);
            else if (p === 'claude' && CLAUDE_API_KEY) stream = streamClaude(CLAUDE_API_KEY, model, messages, systemPrompt || '', attachments || [], ac.signal);
            else continue;
            let thisModelSent = false;
            for await (const chunk of guardFirstChunk(stream, FIRST_CHUNK_TIMEOUT_MS, ac)) {
                if (clientDisconnected) break;
                if (!thisModelSent) res.write(`data: ${JSON.stringify({ meta: { provider: p, model } })}\n\n`);
                sendChunk(chunk); sentAnyChunk = true; thisModelSent = true;
            }
            if (thisModelSent) { success = true; markModelOk(p, model); break; }
            markModelFailed(p, model, new Error('empty'));
        } catch (e) { console.warn(`Stream ${p}/${model} failed:`, String(e.message).slice(0, 200)); ac.abort(); if (sentAnyChunk) break; markModelFailed(p, model, e); }
    }
    if (success) { if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed', completedAt: admin.firestore.FieldValue.serverTimestamp() }).catch(() => {}); endStream(); }
    else if (sentAnyChunk) endStream();
    else { try { await failJob(jobId, 'all stream providers failed'); } catch (_) {} sendError('AI_FAILED'); }
});

async function handleChatCore({ licenseKey, deviceId, messages, systemPrompt, provider, providers, attachments, cost, models, fallback }) {
    if (!isValidDeviceId(deviceId)) return { ok: false, status: 400, body: { error: 'Invalid device' } };
    if (!Array.isArray(messages) || messages.length === 0) return { ok: false, status: 400, body: { error: 'Invalid messages' } };
    if (!isValidLicenseKey(licenseKey)) return { ok: false, status: 401, body: { error: 'INVALID_LICENSE' } };
    if (!firebaseReady) return { ok: false, status: 503, body: { error: 'Service not ready' } };
    const rl = aiChatLimiter.check(licenseKey); if (!rl.allowed) return { ok: false, status: 429, body: { error: 'RATE_LIMIT' } };

    let jobId = null;
    try { const d = await deductCredits(licenseKey, deviceId, cost, 'chat', String(messages[messages.length - 1].content || '').slice(0, 200)); jobId = d.jobId; }
    catch (e) { if (e.message === 'INSUFFICIENT_CREDITS') return { ok: false, status: 402, body: { error: 'INSUFFICIENT_CREDITS' } }; return { ok: false, status: 401, body: { error: 'INVALID_LICENSE' } }; }

    const order = Array.isArray(providers) && providers.length > 0 ? providers : (provider ? [provider] : ['gemini', 'openai', 'claude']);
    let lastError = null; const started = Date.now();

    for (const { provider: p, model } of buildModelChain(order, models, fallback)) {
        try {
            let result;
            if (p === 'gemini') {
                let lastErr; const tries = Math.min(Math.max(GEMINI_API_KEYS.length, 1), 2);
                for (let i = 0; i < tries; i++) {
                    const apiKey = getNextGeminiKey(); if (!apiKey) throw new Error('gemini: no key');
                    try { result = await callGemini(apiKey, model, messages, systemPrompt || '', attachments || []); break; }
                    catch (e) { lastErr = e; if (/\b40[13]\b/.test(e.message) && /api key|invalid/i.test(e.message)) deadGeminiKeys.add(apiKey); else if (!/^gemini 429:/.test(e.message)) break; }
                }
                if (!result) throw lastErr;
            } else if (p === 'openai') {
                if (!OPENAI_API_KEY) throw new Error('openai: no key');
                result = await callOpenAI(OPENAI_API_KEY, model, messages, systemPrompt || '');
            } else if (p === 'claude') {
                if (!CLAUDE_API_KEY) throw new Error('claude: no key');
                result = await callClaude(CLAUDE_API_KEY, model, messages, systemPrompt || '', attachments || []);
            } else throw new Error('unknown provider');

            markModelOk(p, model);
            if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed', completedAt: admin.firestore.FieldValue.serverTimestamp() }).catch(() => {});
            return { ok: true, status: 200, body: { text: result.text, provider: result.provider, model: result.model } };
        } catch (e) { lastError = e; markModelFailed(p, model, e); }
    }
    try { await failJob(jobId, `all providers failed: ${lastError?.message}`); } catch (_) {}
    return { ok: false, status: 502, body: { error: 'AI_FAILED', message: String(lastError?.message || '') } };
}

app.post('/api/ai/chat', async (req, res) => {
    const body = req.body || {};
    const cost = typeof body.cost === 'number' ? Math.max(1, Math.min(10, Math.floor(body.cost))) : 1;
    const result = await handleChatCore({ licenseKey: body.licenseKey, deviceId: body.deviceId, messages: body.messages, systemPrompt: body.systemPrompt, provider: body.provider, providers: body.providers, attachments: body.attachments, cost, models: body.models, fallback: body.fallback });
    res.status(result.status).json(result.body);
});

app.post('/api/ai/image', async (req, res) => {
    const body = req.body || {};
    const { licenseKey, deviceId, prompt } = body;
    const cost = 2;
    if (!isValidDeviceId(deviceId) || typeof prompt !== 'string' || prompt.length < 3 || prompt.length > 1000 || !isValidLicenseKey(licenseKey)) return res.status(400).json({ error: 'Invalid request' });
    if (GEMINI_API_KEYS.length === 0 || !firebaseReady) return res.status(503).json({ error: 'Service not ready' });

    let jobId = null;
    try { const r = await deductCredits(licenseKey, deviceId, cost, 'image', prompt); jobId = r.jobId; }
    catch (e) { if (e.message === 'INSUFFICIENT_CREDITS') return res.status(402).json({ error: 'INSUFFICIENT_CREDITS' }); return res.status(401).json({ error: 'INVALID_LICENSE' }); }

    try {
        const wanted = typeof body.model === 'string' && IMAGE_MODELS.includes(body.model) ? body.model : null;
        const chain = wanted ? [wanted, ...IMAGE_MODELS.filter(m => m !== wanted)] : IMAGE_MODELS;
        let b64 = null, mime = 'image/png', lastErr = null;
        for (const model of chain) {
            try {
                const apiKey = getNextGeminiKey();
                const base = `https://generativelanguage.googleapis.com/v1beta/models/${model}`;
                const isImagen = model.startsWith('imagen');
                const url = base + (isImagen ? ':predict' : ':generateContent');
                const payload = isImagen
                    ? { instances: [{ prompt }], parameters: { sampleCount: 1 } }
                    : { contents: [{ role: 'user', parts: [{ text: prompt }] }], generationConfig: { responseModalities: ['TEXT', 'IMAGE'] } };
                const r = await fetchWithTimeout(url, { method: 'POST', headers: { 'x-goog-api-key': apiKey, 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }, 90_000);
                const raw = await r.text();
                if (!r.ok) throw new Error(`${model} ${r.status}: ${raw.slice(0, 200)}`);
                const json = JSON.parse(raw);
                if (isImagen) b64 = json.predictions?.[0]?.bytesBase64Encoded || null;
                else {
                    const parts = json.candidates?.[0]?.content?.parts || [];
                    const img = parts.find(p => (p.inlineData || p.inline_data)?.data);
                    const d = img && (img.inlineData || img.inline_data);
                    if (d) { b64 = d.data; mime = d.mimeType || d.mime_type || 'image/png'; }
                }
                if (!b64) throw new Error(`${model}: no image in response`);
                break;
            } catch (err) { lastErr = err; }
        }
        if (!b64) throw lastErr || new Error('image: all models failed');
        if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed', completedAt: admin.firestore.FieldValue.serverTimestamp() }).catch(() => {});
        res.json({ image: b64, mime });
    } catch (e) {
        try { await failJob(jobId, `image failed: ${e.message}`); } catch (_) {}
        return res.status(502).json({ error: 'AI_FAILED', message: String(e.message || '').slice(0, 300) });
    }
});

app.post('/api/ai/image-edit', async (req, res) => {
    const body = req.body || {};
    const { licenseKey, deviceId, prompt, image } = body;
    const mime = typeof body.mime === 'string' ? body.mime : '';
    const cost = 2;
    if (!isValidDeviceId(deviceId) || typeof prompt !== 'string' || prompt.length < 3 || typeof image !== 'string' || image.length < 100 || !isValidLicenseKey(licenseKey)) return res.status(400).json({ error: 'Invalid request' });
    if (!/^image\/(png|jpeg|webp|heic|heif)$/.test(mime)) return res.status(400).json({ error: 'Unsupported image type' });
    if (GEMINI_API_KEYS.length === 0 || !firebaseReady) return res.status(503).json({ error: 'Service not ready' });

    let jobId = null;
    try { const r = await deductCredits(licenseKey, deviceId, cost, 'image', prompt); jobId = r.jobId; }
    catch (e) { if (e.message === 'INSUFFICIENT_CREDITS') return res.status(402).json({ error: 'INSUFFICIENT_CREDITS' }); return res.status(401).json({ error: 'INVALID_LICENSE' }); }

    try {
        const chain = IMAGE_MODELS.filter(m => !m.startsWith('imagen'));
        let b64 = null, outMime = 'image/png', lastErr = null, refusal = '';
        for (const model of chain) {
            try {
                const apiKey = getNextGeminiKey();
                const r = await fetchWithTimeout(
                    `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`,
                    { method: 'POST', headers: { 'x-goog-api-key': apiKey, 'Content-Type': 'application/json' }, body: JSON.stringify({ contents: [{ role: 'user', parts: [{ text: prompt }, { inline_data: { mime_type: mime, data: image } }] }], generationConfig: { responseModalities: ['TEXT', 'IMAGE'] } }) }, 90_000);
                const raw = await r.text();
                if (!r.ok) throw new Error(`${model} ${r.status}: ${raw.slice(0, 200)}`);
                const json = JSON.parse(raw);
                const parts = json.candidates?.[0]?.content?.parts || [];
                const img = parts.find(p => (p.inlineData || p.inline_data)?.data);
                const d = img && (img.inlineData || img.inline_data);
                if (d) { b64 = d.data; outMime = d.mimeType || d.mime_type || 'image/png'; break; }
                refusal = parts.map(p => p.text).filter(Boolean).join(' ').slice(0, 200);
                throw new Error(`${model}: no image in response`);
            } catch (err) { lastErr = err; if (refusal) break; }
        }
        if (!b64) {
            try { await failJob(jobId, `image-edit failed: ${(lastErr && lastErr.message) || 'no image'}`); } catch (_) {}
            if (refusal) return res.status(422).json({ error: refusal });
            return res.status(502).json({ error: 'AI_FAILED', message: String((lastErr && lastErr.message) || '').slice(0, 300) });
        }
        if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed', completedAt: admin.firestore.FieldValue.serverTimestamp() }).catch(() => {});
        return res.json({ image: b64, mime: outMime });
    } catch (e) {
        try { await failJob(jobId, `image-edit failed: ${e.message}`); } catch (_) {}
        return res.status(502).json({ error: 'AI_FAILED', message: String(e.message || '').slice(0, 300) });
    }
});

const OPENAI_VOICE_MAP = { 'Kore': 'nova', 'Aoede': 'shimmer', 'Leda': 'nova', 'Zephyr': 'shimmer', 'Sulafat': 'nova', 'Charon': 'onyx', 'Puck': 'echo', 'Orus': 'onyx', 'Fenrir': 'echo', 'Achird': 'alloy' };
const OPENAI_VOICES = new Set(['alloy', 'echo', 'fable', 'onyx', 'nova', 'shimmer']);

app.post('/api/ai/tts', async (req, res) => {
    const body = req.body || {};
    const { licenseKey, deviceId, text, voiceId } = body;
    const cleanText = typeof text === 'string' ? text.trim() : '';
    if (!isValidDeviceId(deviceId) || !cleanText || cleanText.length > 5000 || !isValidLicenseKey(licenseKey) || !firebaseReady) return res.status(400).json({ error: 'Invalid request' });
    if (!OPENAI_API_KEY) return res.status(503).json({ error: 'TTS_NOT_CONFIGURED' });

    const rl = ttsLimiter.check(licenseKey); if (!rl.allowed) return res.status(429).json({ error: 'RATE_LIMIT' });

    let jobId = null;
    try { const r = await deductCredits(licenseKey, deviceId, 1, 'tts', cleanText.slice(0, 100)); jobId = r.jobId; }
    catch (e) { if (e.message === 'INSUFFICIENT_CREDITS') return res.status(402).json({ error: 'INSUFFICIENT_CREDITS' }); return res.status(401).json({ error: 'INVALID_LICENSE' }); }

    try {
        const voice = OPENAI_VOICES.has(String(voiceId || '').toLowerCase()) ? String(voiceId).toLowerCase() : (OPENAI_VOICE_MAP[voiceId] || 'nova');
        const r = await fetchWithTimeout('https://api.openai.com/v1/audio/speech', { method: 'POST', headers: { 'Authorization': `Bearer ${OPENAI_API_KEY}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ model: 'tts-1', voice, input: cleanText, response_format: 'pcm', speed: 1.0 }) }, 60_000);
        if (!r.ok) throw new Error(`openai tts ${r.status}: ${await r.text()}`);
        const pcmBuffer = Buffer.from(await r.arrayBuffer());
        if (pcmBuffer.length === 0 || pcmBuffer.length % 2 !== 0) throw new Error('tts: invalid audio');
        if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed', completedAt: admin.firestore.FieldValue.serverTimestamp() }).catch(() => {});
        res.set('Content-Type', 'application/octet-stream');
        res.set('X-Sample-Rate', '24000');
        res.set('X-Channels', '1');
        res.send(pcmBuffer);
    } catch (e) {
        try { await failJob(jobId, `tts failed: ${e.message}`); } catch (_) {}
        return res.status(502).json({ error: 'TTS_FAILED', message: String(e.message || '').slice(0, 200) });
    }
});

// ============================================================================
// 9. Video Generation (Agnes -> HF Router -> Replicate -> Omni)
// ============================================================================
const HF_TOKEN = (process.env.HF_TOKEN || '').trim();
const HF_ROUTER_URL = (process.env.HF_ROUTER_URL || 'https://router.huggingface.co/fal-ai/tencent/HunyuanVideo').trim();
const AGNES_API_KEYS = (process.env.AGNES_API_KEY || '').split(',').map(k => k.trim()).filter(Boolean);
const AGNES_ROOT = (process.env.AGNES_API_BASE || 'https://apihub.agnes-ai.com').trim().replace(/\/+$/, '').replace(/\/v1$/, '');
const AGNES_VIDEO_MODEL = (process.env.AGNES_VIDEO_MODEL || 'agnes-video-2.5-flash').trim();
const AGNES_TIMEOUT_MS = parseInt(process.env.AGNES_TIMEOUT_MS) || 600_000;
const AGNES_DAILY_LIMIT = process.env.AGNES_DAILY_LIMIT === undefined ? 5 : (parseInt(process.env.AGNES_DAILY_LIMIT) || 0);
let agnesKeyIndex = 0;
const agnesUsage = new Map();

function useAgnes(m) { return AGNES_API_KEYS.length > 0 && (!m || m === AGNES_VIDEO_MODEL); }
function useHfRouter(m) { return !!HF_TOKEN && (!m || m === 'hf' || m === 'hf_router'); }
function useFreeVideo(m) { return useAgnes(m) || useHfRouter(m); }
function useOmni(m) { return GEMINI_API_KEYS.length > 0 && (!m || m === 'gemini-omni-1.1-flash'); }

const omniSleep = (ms) => new Promise(resolve => setTimeout(resolve, ms));

async function omniSaveAndNotify(buffer, deviceId, jobId, prompt) {
    if (!firebaseReady || !bucket) throw new Error('Firebase Storage not ready');
    const bucketFile = bucket.file(`videos/${deviceId}/${Date.now()}.mp4`);
    await bucketFile.save(buffer, { contentType: 'video/mp4' });
    const [signedUrl] = await bucketFile.getSignedUrl({ version: 'v4', action: 'read', expires: Date.now() + 7 * 24 * 3_600_000 - 5 * 60_000 });
    await db.collection('videos').doc(deviceId).collection('items').add({ url: signedUrl, prompt: prompt || '', createdAt: admin.firestore.FieldValue.serverTimestamp() });
    if (jobId) await db.collection('jobs').doc(jobId).update({ status: 'completed', completedAt: admin.firestore.FieldValue.serverTimestamp() }).catch(() => {});
    await sendNotification(deviceId, 'video_ready', { url: signedUrl, prompt: String(prompt || '') });
}

// --- Agnes ---
function agnesQuotaTake(deviceId) {
    if (!AGNES_DAILY_LIMIT) return true;
    const day = new Date().toISOString().slice(0, 10);
    const u = agnesUsage.get(deviceId);
    if (!u || u.day !== day) { agnesUsage.set(deviceId, { day, count: 1 }); return true; }
    if (u.count >= AGNES_DAILY_LIMIT) return false;
    u.count++;
    return true;
}
function agnesQuotaGiveBack(deviceId) { const u = agnesUsage.get(deviceId); if (u && u.count > 0) u.count--; }
function agnesNextKey() { const k = AGNES_API_KEYS[agnesKeyIndex % AGNES_API_KEYS.length]; agnesKeyIndex++; return k; }
function agnesDeepFind(obj, names, test, depth = 0) {
    if (!obj || typeof obj !== 'object' || depth > 6) return null;
    for (const n of names) { const v = obj[n]; if (v !== undefined && v !== null && (!test || test(v))) return v; }
    for (const k of Object.keys(obj)) { const r = agnesDeepFind(obj[k], names, test, depth + 1); if (r !== null) return r; }
    return null;
}
const agnesIsHttp = (v) => typeof v === 'string' && /^https?:\/\//i.test(v);
function agnesParse(json) {
    const id = agnesDeepFind(json, ['video_id', 'task_id', 'id'], v => typeof v === 'string' || typeof v === 'number');
    const url = agnesDeepFind(json, ['video_url', 'videoUrl', 'download_url', 'url'], agnesIsHttp);
    const status = String(agnesDeepFind(json, ['status', 'state'], v => typeof v === 'string') || '').toLowerCase();
    const err = agnesDeepFind(json, ['error', 'message', 'fail_reason'], v => typeof v === 'string' || (v && typeof v === 'object'));
    return { id: id === null ? null : String(id), url, status, err };
}
const AGNES_DONE = ['completed', 'complete', 'succeeded', 'success', 'done', 'finished'];
const AGNES_FAILED = ['failed', 'failure', 'error', 'cancelled', 'canceled', 'rejected', 'expired'];
async function agnesJson(res, what) {
    const text = await res.text();
    if (!res.ok) throw new Error(`agnes ${what} HTTP ${res.status}: ${text.slice(0, 200)}`);
    try { return JSON.parse(text); } catch (_) { throw new Error(`agnes ${what}: not JSON`); }
}
async function agnesCreate(key, prompt) {
    let extra = {}; try { extra = JSON.parse(process.env.AGNES_VIDEO_EXTRA || '{}'); } catch (_) {}
    const res = await fetchWithTimeout(`${AGNES_ROOT}/v1/videos`, { method: 'POST', headers: { 'Authorization': `Bearer ${key}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ model: AGNES_VIDEO_MODEL, prompt, ...extra }) }, 60_000);
    return agnesParse(await agnesJson(res, 'create'));
}
async function agnesPoll(key, videoId) {
    const q = `video_id=${encodeURIComponent(videoId)}&model_name=${encodeURIComponent(AGNES_VIDEO_MODEL)}`;
    const urls = [`${AGNES_ROOT}/agnesapi?${q}`, `${AGNES_ROOT}/v1/agnesapi?${q}`, `${AGNES_ROOT}/v1/videos/${encodeURIComponent(videoId)}`];
    let lastErr = null;
    for (const u of urls) {
        try { const res = await fetchWithTimeout(u, { headers: { 'Authorization': `Bearer ${key}` } }, 30_000); if (res.status === 404) { lastErr = new Error('agnes poll 404'); continue; } return agnesParse(await agnesJson(res, 'poll')); } catch (e) { lastErr = e; }
    }
    throw lastErr || new Error('agnes poll failed');
}
async function generateVideoWithAgnes(prompt, deviceId, jobId) {
    const key = agnesNextKey();
    const created = await agnesCreate(key, prompt);
    let result = created; const started = Date.now();
    const looksLikeVideo = (u) => /\.(mp4|webm|mov)(\?|$)/i.test(String(u || ''));
    while (!(result.url && (AGNES_DONE.includes(result.status) || (result.status === '' && looksLikeVideo(result.url))))) {
        if (AGNES_FAILED.includes(result.status)) throw new Error(`agnes failed`);
        if (result.url && AGNES_DONE.includes(result.status)) break;
        if (Date.now() - started > AGNES_TIMEOUT_MS) throw new Error('agnes timeout');
        const id = (result.id || created.id); if (!id) throw new Error('agnes: no id');
        await omniSleep(6000); result = await agnesPoll(key, id); if (!result.id) result.id = id;
    }
    const safe = await isSafeRemoteUrl(result.url); if (!safe.ok) throw new Error(`agnes unsafe url`);
    const dl = await fetchWithTimeout(result.url, {}, 180_000); if (!dl.ok) throw new Error(`agnes dl failed`);
    const buffer = Buffer.from(await dl.arrayBuffer()); if (buffer.length < 1024) throw new Error('agnes small file');
    await omniSaveAndNotify(buffer, deviceId, jobId, prompt);
    console.log(`🚀 Agnes video ready for ${deviceId}`);
}

// --- HF Router ---
function hfRouterExtractVideoUrl(data) {
    if (!data || typeof data !== 'object') return null;
    if (data.video && typeof data.video.url === 'string') return data.video.url;
    if (typeof data.video_url === 'string') return data.video_url;
    if (data.output) {
        if (data.output.video && typeof data.output.video.url === 'string') return data.output.video.url;
        if (typeof data.output.video_url === 'string') return data.output.video_url;
    }
    if (Array.isArray(data.videos) && data.videos[0]?.url) return data.videos[0].url;
    if (Array.isArray(data.output?.videos) && data.output.videos[0]?.url) return data.output.videos[0].url;
    return null;
}
function hfRouterExtractRequestId(data) {
    if (!data || typeof data !== 'object') return null;
    return data.request_id || data.requestId || data.id || null;
}
async function generateVideoWithHfRouter(prompt, deviceId, jobId) {
    if (!HF_TOKEN) throw new Error('HF_TOKEN not configured');
    const startRes = await fetchWithTimeout(HF_ROUTER_URL, { method: 'POST', headers: { 'Authorization': `Bearer ${HF_TOKEN}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt }) }, 60_000);
    if (!startRes.ok) throw new Error(`hf-router ${startRes.status}: ${(await startRes.text()).slice(0, 200)}`);
    let data; try { data = await startRes.json(); } catch (_) { throw new Error('hf-router: not json'); }
    let videoUrl = hfRouterExtractVideoUrl(data);
    if (!videoUrl) {
        const requestId = hfRouterExtractRequestId(data);
        if (!requestId) throw new Error('hf-router: no url/request_id');
        const base = HF_ROUTER_URL.replace(/\/+$/, '');
        const statusUrl = data.status_url || data.statusUrl || `${base}/requests/${encodeURIComponent(requestId)}/status`;
        const resultUrl = data.response_url || data.responseUrl || `${base}/requests/${encodeURIComponent(requestId)}`;
        const deadline = Date.now() + (parseInt(process.env.HF_ROUTER_TIMEOUT_MS) || 600_000);
        let lastStatus = '';
        while (Date.now() < deadline) {
            await omniSleep(5000);
            const stRes = await fetchWithTimeout(statusUrl, { headers: { 'Authorization': `Bearer ${HF_TOKEN}` } }, 30_000);
            if (!stRes.ok) continue;
            let st; try { st = await stRes.json(); } catch (_) { continue; }
            lastStatus = String(st.status || '').toUpperCase();
            if (['COMPLETED', 'SUCCEEDED', 'SUCCESS', 'DONE'].includes(lastStatus)) {
                const rRes = await fetchWithTimeout(resultUrl, { headers: { 'Authorization': `Bearer ${HF_TOKEN}` } }, 60_000);
                if (!rRes.ok) throw new Error(`hf-router result ${rRes.status}`);
                const result = await rRes.json();
                videoUrl = hfRouterExtractVideoUrl(result);
                if (videoUrl) break;
                throw new Error('hf-router: no url in result');
            }
            if (['FAILED', 'ERROR', 'CANCELLED'].includes(lastStatus)) throw new Error(`hf-router failed: ${JSON.stringify(st).slice(0, 200)}`);
        }
        if (!videoUrl) throw new Error(`hf-router timeout`);
    }
    const safe = await isSafeRemoteUrl(videoUrl); if (!safe.ok) throw new Error(`hf-router unsafe url`);
    const dl = await fetchWithTimeout(videoUrl, {}, 180_000); if (!dl.ok) throw new Error(`hf-router dl failed`);
    const buffer = Buffer.from(await dl.arrayBuffer()); if (buffer.length < 1024) throw new Error('hf-router small file');
    await omniSaveAndNotify(buffer, deviceId, jobId, prompt);
    console.log(`🚀 HF Router video ready for ${deviceId}`);
}

// --- Omni / Replicate ---
const GEMINI_VIDEO_MODEL = 'gemini-omni-1.1-flash';
const GEMINI_API_BASE = 'https://generativelanguage.googleapis.com';
const OMNI_TIMEOUT_MS = parseInt(process.env.OMNI_TIMEOUT_MS) || 600_000;
const OMNI_VIDEO_MIMES = ['video/mp4', 'video/mpeg', 'video/quicktime', 'video/webm', 'video/3gpp'];

function assertGoogleFilesUri(uri) { let host = ''; try { host = new URL(String(uri)).hostname; } catch (_) {} if (host !== 'generativelanguage.googleapis.com') throw new Error('gemini-omni: bad host'); }
async function omniCreate(apiKey, input) {
    const response = await fetchWithTimeout(`${GEMINI_API_BASE}/v1beta/interactions`, { method: 'POST', headers: { 'x-goog-api-key': apiKey, 'Content-Type': 'application/json' }, body: JSON.stringify({ model: GEMINI_VIDEO_MODEL, input, response_format: { type: 'video', delivery: 'uri' } }) }, OMNI_TIMEOUT_MS);
    if (!response.ok) throw new Error(`gemini-omni ${response.status}`);
    return await response.json();
}
function omniExtractVideo(json) {
    if (json && json.output_video && (json.output_video.data || json.output_video.uri)) return json.output_video;
    for (const step of ((json && json.steps) || [])) { if (step.type !== 'model_output') continue; for (const part of (step.content || [])) { if (part.type === 'video' && (part.data || part.uri)) return part; } }
    return null;
}
async function waitGeminiFileActive(fileUri, apiKey) {
    assertGoogleFilesUri(fileUri);
    const m = String(fileUri).match(/files\/([A-Za-z0-9_-]+)/); if (!m) return;
    const url = `${GEMINI_API_BASE}/v1beta/files/${m[1]}`; const deadline = Date.now() + 180_000;
    while (Date.now() < deadline) {
        const r = await fetchWithTimeout(url, { headers: { 'x-goog-api-key': apiKey } }, 30_000);
        if (r.ok) { const info = await r.json(); const state = String(info.state || '').toUpperCase(); if (state === 'ACTIVE') return; if (state === 'FAILED') throw new Error('gemini-omni: file failed'); }
        await omniSleep(4000);
    }
    throw new Error('gemini-omni: file timeout');
}
async function omniUploadVideo(apiKey, buffer, mimeType) {
    const start = await fetchWithTimeout(`${GEMINI_API_BASE}/upload/v1beta/files`, { method: 'POST', headers: { 'x-goog-api-key': apiKey, 'X-Goog-Upload-Protocol': 'resumable', 'X-Goog-Upload-Command': 'start', 'X-Goog-Upload-Header-Content-Length': String(buffer.length), 'X-Goog-Upload-Header-Content-Type': mimeType, 'Content-Type': 'application/json' }, body: JSON.stringify({ file: { display_name: 'video-edit-input' } }) }, 60_000);
    if (!start.ok) throw new Error(`gemini-omni start ${start.status}`);
    const uploadUrl = start.headers.get('x-goog-upload-url'); if (!uploadUrl) throw new Error('gemini-omni: no upload url');
    assertGoogleFilesUri(uploadUrl);
    const up = await fetchWithTimeout(uploadUrl, { method: 'POST', headers: { 'X-Goog-Upload-Offset': '0', 'X-Goog-Upload-Command': 'upload, finalize' }, body: buffer }, 300_000);
    if (!up.ok) throw new Error(`gemini-omni up ${up.status}`);
    const info = await up.json(); const file = info.file || info;
    if (!file.uri) throw new Error('gemini-omni: no uri'); return file;
}
async function omniVideoBuffer(apiKey, part) {
    if (part.data) return Buffer.from(part.data, 'base64');
    await waitGeminiFileActive(part.uri, apiKey);
    const dl = await fetchWithTimeout(part.uri, { headers: { 'x-goog-api-key': apiKey } }, 180_000);
    if (!dl.ok) throw new Error(`gemini-omni dl ${dl.status}`);
    return Buffer.from(await dl.arrayBuffer());
}
async function generateVideoWithOmni(prompt, deviceId, jobId) {
    let json = null, key = null, lastErr = null; const tries = Math.min(GEMINI_API_KEYS.length, 3);
    for (let i = 0; i < tries; i++) { key = getNextGeminiKey(); try { json = await omniCreate(key, prompt); lastErr = null; break; } catch (e) { lastErr = e; if (!/^gemini-omni (429|500|503)/.test(e.message)) break; } }
    if (lastErr) throw lastErr;
    const part = omniExtractVideo(json); if (!part) throw new Error(`gemini-omni no video`);
    await omniSaveAndNotify(await omniVideoBuffer(key, part), deviceId, jobId, prompt);
    console.log(`🚀 Omni video ready for ${deviceId}`);
}
async function editVideoWithOmni(file, prompt, deviceId, jobId) {
    const key = getNextGeminiKey(); const mime = OMNI_VIDEO_MIMES.includes(file.mimetype) ? file.mimetype : 'video/mp4';
    const uploaded = await omniUploadVideo(key, file.buffer, mime); await waitGeminiFileActive(uploaded.uri, key);
    const json = await omniCreate(key, [{ type: 'video', uri: uploaded.uri }, { type: 'text', text: prompt }]);
    const part = omniExtractVideo(json); if (!part) throw new Error(`gemini-omni no video`);
    await omniSaveAndNotify(await omniVideoBuffer(key, part), deviceId, jobId, prompt);
    console.log(`🚀 Omni edit ready for ${deviceId}`);
}

function buildWebhookUrl(deviceId, type, jobId, prompt) {
    return `${BASE_URL}/webhook/replicate?deviceId=${encodeURIComponent(deviceId)}&type=${type}&jobId=${encodeURIComponent(jobId || '')}&token=${webhookToken(deviceId, type, jobId)}&prompt=${encodeURIComponent(prompt)}`;
}
async function triggerReplicateAsync(prompt, deviceId, type, jobId) {
    if (!REPLICATE_TOKEN || !BASE_URL) throw new Error('Missing env vars');
    const configured = type === 'video' ? REPLICATE_VIDEO_VERSION : REPLICATE_MUSIC_VERSION;
    if (!configured) throw new Error(`REPLICATE_${type.toUpperCase()}_VERSION missing`);
    const version = configured.includes(':') ? configured.split(':').pop() : configured;
    const response = await fetch('https://api.replicate.com/v1/predictions', {
        method: 'POST', headers: { 'Authorization': `Token ${REPLICATE_TOKEN}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ version, input: { prompt }, webhook: buildWebhookUrl(deviceId, type, jobId, prompt), webhook_events_filter: ['completed'] })
    });
    if (!response.ok) throw new Error(await response.text());
    console.log(`🚀 ${type} started for ${deviceId}`);
}
async function processVideoEdit(file, prompt, deviceId, jobId) {
    if (!REPLICATE_TOKEN || !BASE_URL || !REPLICATE_EDIT_VIDEO_VERSION) throw new Error('Missing env vars');
    if (!bucket) throw new Error('Firebase Storage not ready');
    const originalFileName = `originals/${deviceId}/${Date.now()}.mp4`;
    const bucketFile = bucket.file(originalFileName);
    await bucketFile.save(file.buffer, { contentType: file.mimetype || 'video/mp4' });
    const [publicUrl] = await bucketFile.getSignedUrl({ version: 'v4', action: 'read', expires: Date.now() + 3_600_000 });
    const version = REPLICATE_EDIT_VIDEO_VERSION.includes(':') ? REPLICATE_EDIT_VIDEO_VERSION.split(':').pop() : REPLICATE_EDIT_VIDEO_VERSION;
    const response = await fetch('https://api.replicate.com/v1/predictions', {
        method: 'POST', headers: { 'Authorization': `Token ${REPLICATE_TOKEN}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ version, input: { prompt, video: publicUrl }, webhook: buildWebhookUrl(deviceId, 'video', jobId, prompt), webhook_events_filter: ['completed'] })
    });
    if (!response.ok) throw new Error(await response.text());
    console.log(`🚀 Edit video started for ${deviceId}`);
}

console.log(`🎬 Video: Agnes=${AGNES_API_KEYS.length ? '✓' : '✗'} HF=${HF_TOKEN ? '✓' : '✗'} Replicate=${REPLICATE_TOKEN ? '✓' : '✗'}`);

async function runAgnesThenPaid({ prompt, deviceId, licenseKey, cost, model }) {
    if (useAgnes(model)) {
        try { await generateVideoWithAgnes(prompt, deviceId, ''); return; }
        catch (e) { console.error('Agnes failed:', e.message); agnesQuotaGiveBack(deviceId); }
    }
    if (useHfRouter(model)) {
        try { await generateVideoWithHfRouter(prompt, deviceId, ''); return; }
        catch (e) { console.error('HF failed:', e.message); }
    }
    let jobId = '';
    try { ({ jobId } = await deductCredits(licenseKey, deviceId, cost, 'video', prompt)); }
    catch (e) { return handleFailure('', deviceId, 'video', `Fallback failed: ${e.message}`, 'Failed'); }
    try {
        if (useOmni(model)) await generateVideoWithOmni(prompt, deviceId, jobId);
        else await triggerReplicateAsync(prompt, deviceId, 'video', jobId);
    } catch (err) { handleFailure(jobId, deviceId, 'video', `Start failed: ${err.message}`, 'Failed'); }
}

// --- Endpoints Video/Music/Edit ---
app.post(['/api/generate-video', '/api/generate-music'], async (req, res) => {
    const body = req.body || {};
    const prompt = typeof body.prompt === 'string' ? body.prompt.trim() : '';
    const { deviceId, licenseKey } = body;
    const type = req.path.endsWith('-video') ? 'video' : 'music';
    if (prompt.length < 3 || prompt.length > 500 || !isValidDeviceId(deviceId) || !isValidLicenseKey(licenseKey)) return res.status(400).json({ error: 'Invalid' });
    const cost = type === 'video' ? 60 : 5;
    try {
        if (type === 'video' && useFreeVideo(body.model) && agnesQuotaTake(deviceId)) {
            let credits;
            try { credits = await peekLicenseCredits(licenseKey, deviceId); } catch (e) { agnesQuotaGiveBack(deviceId); throw e; }
            res.status(200).json({ status: 'started', remaining: credits, free: true });
            runAgnesThenPaid({ prompt, deviceId, licenseKey, cost, model: body.model });
            return;
        }
        const { remaining, jobId } = await deductCredits(licenseKey, deviceId, cost, type, prompt);
        res.status(200).json({ status: 'started', remaining });
        (type === 'video' && useOmni(body.model) ? generateVideoWithOmni(prompt, deviceId, jobId) : triggerReplicateAsync(prompt, deviceId, type, jobId)).catch(err => handleFailure(jobId, deviceId, type, `Start failed: ${err.message}`, 'Failed'));
    } catch (e) { res.status(500).json({ error: e.message }); }
});

app.post('/api/edit-video', upload.single('video'), async (req, res) => {
    const body = req.body || {};
    const { deviceId, licenseKey } = body;
    const prompt = typeof body.prompt === 'string' ? body.prompt.trim() : '';
    const file = req.file;
    if (!isValidDeviceId(deviceId) || !file || prompt.length < 3 || !isValidLicenseKey(licenseKey)) return res.status(400).json({ error: 'Invalid' });
    const cost = 60;
    try {
        const { remaining, jobId } = await deductCredits(licenseKey, deviceId, cost, 'video', prompt);
        res.status(200).json({ status: 'started', remaining });
        (useOmni(body.model) ? editVideoWithOmni(file, prompt, deviceId, jobId) : processVideoEdit(file, prompt, deviceId, jobId)).catch(err => handleFailure(jobId, deviceId, 'video', `Edit failed: ${err.message}`, 'Failed'));
    } catch (e) { res.status(500).json({ error: e.message }); }
});

app.post('/webhook/replicate', async (req, res) => {
    const { deviceId, type, prompt, token } = req.query; const jobId = typeof req.query.jobId === 'string' ? req.query.jobId : '';
    if (!isValidDeviceId(deviceId) || !['video', 'music'].includes(type) || !safeEqual(token, webhookToken(deviceId, type, jobId))) return res.status(401).send('Unauthorized');
    const { output, status, error } = req.body || {}; res.status(200).send('OK');
    if (status !== 'succeeded' || !output) return handleFailure(jobId, deviceId, type, `Replicate ${status}`, 'Failed');
    const remoteUrl = Array.isArray(output) ? output[0] : output;
    const safeCheck = await isSafeRemoteUrl(remoteUrl); if (!safeCheck.ok) return handleFailure(jobId, deviceId, type, `Unsafe`, 'Failed');
    if (!firebaseReady || !bucket) return;
    try {
        const buffer = Buffer.from(await (await fetch(remoteUrl)).arrayBuffer());
        const bucketFile = bucket.file(`${type}s/${deviceId}/${Date.now()}.${type === 'video' ? 'mp4' : 'mp3'}`);
        await bucketFile.save(buffer, { contentType: type === 'video' ? 'video/mp4' : 'audio/mpeg' });
        const [signedUrl] = await bucketFile.getSignedUrl({ version: 'v4', action: 'read', expires: Date.now() + 7 * 24 * 3_600_000 - 5 * 60_000 });
        await db.collection(`${type}s`).doc(deviceId).collection('items').add({ url: signedUrl, prompt: prompt || '', createdAt: admin.firestore.FieldValue.serverTimestamp() });
        if (jobId) await db.collection('jobs').doc(jobId).update({ status: 'completed', completedAt: admin.firestore.FieldValue.serverTimestamp() }).catch(() => {});
        await sendNotification(deviceId, `${type}_ready`, { url: signedUrl, prompt: String(prompt || '') });
    } catch (err) { handleFailure(jobId, deviceId, type, `Save failed`, 'Failed'); }
});

// ============================================================================
// 10. FCM & Failures
// ============================================================================
async function sendNotification(deviceId, type, data) {
    if (!firebaseReady) return;
    try { await admin.messaging().send({ data: { type, ...data }, topic: `device_${deviceId}`, android: { priority: 'high', ttl: 24 * 60 * 60 * 1000 } }); }
    catch (e) { console.error('FCM error:', e.message); }
}
async function handleFailure(jobId, deviceId, type, reason, publicMessage) {
    let refunded = false; try { refunded = (await failJob(jobId, reason)).refunded; } catch (_) {}
    await sendNotification(deviceId, `${type}_error`, { error: publicMessage, refunded: String(refunded) });
}

// ============================================================================
// 11. Google Play Billing (Multi-App) + NOWPayments + Reports + Circuit
// ============================================================================
const CREDITS_PRODUCTS = { 'credits_100': 100, 'credits_350': 350, 'credits_800': 800, 'credits_1800': 1800 };
const PLAY_PACKAGE_NAMES = (process.env.PLAY_PACKAGE_NAME || 'com.zevorix.assistant').split(',').map(p => p.trim()).filter(Boolean);

async function consumePlayPurchase(packageName, productId, purchaseToken) {
    try { await androidPublisher.purchases.products.consume({ packageName, productId, token: purchaseToken }); return true; }
    catch (e) { console.warn('[play] consume skipped:', e.message); return false; }
}

app.post('/api/play/credits', async (req, res) => {
    if (!firebaseReady || !androidPublisher) return res.status(503).json({ error: 'Service not ready' });
    const { packageName, purchaseToken, productId, deviceId, licenseKey } = req.body || {};
    if (!PLAY_PACKAGE_NAMES.includes(packageName) || typeof purchaseToken !== 'string' || !CREDITS_PRODUCTS[productId] || !isValidDeviceId(deviceId)) return res.status(400).json({ error: 'Invalid' });
    if (!playLimiter.check(deviceId).allowed) return res.status(429).json({ error: 'Too many' });

    const tokenRef = db.collection('play_tokens').doc(crypto.createHash('sha256').update(purchaseToken).digest('hex'));
    try {
        const existing = await tokenRef.get();
        if (existing.exists) return res.json({ status: 'ok', duplicate: true, licenseKey: existing.data().licenseKey, credits: 0 });

        const purchase = await androidPublisher.purchases.products.get({ packageName, productId, token: purchaseToken });
        if (purchase.data.purchaseState !== 0) return res.status(400).json({ error: 'Not completed' });

        const credits = CREDITS_PRODUCTS[productId];
        let grantedKey = null;
        await db.runTransaction(async (tx) => {
            let licRef = null, cur = 0;
            if (isValidLicenseKey(licenseKey)) {
                const snap = await tx.get(db.collection('licenses').doc(licenseKey));
                if (snap.exists && (!snap.data().deviceId || snap.data().deviceId === deviceId)) { licRef = snap.ref; cur = snap.data().credits || 0; }
            }
            if (!licRef) {
                const snap = await tx.get(db.collection('licenses').where('deviceId', '==', deviceId).limit(1));
                if (!snap.empty) { licRef = snap.docs[0].ref; cur = snap.docs[0].data().credits || 0; }
            }
            if (licRef) { tx.update(licRef, { deviceId, credits: admin.firestore.FieldValue.increment(credits) }); grantedKey = licRef.id; }
            else { grantedKey = generateLicenseKey(); tx.create(db.collection('licenses').doc(grantedKey), { deviceId, credits, createdAt: admin.firestore.FieldValue.serverTimestamp() }); }
            tx.create(tokenRef, { deviceId, productId, credits, licenseKey: grantedKey, packageName });
        });
        await consumePlayPurchase(packageName, productId, purchaseToken);
        return res.json({ status: 'ok', licenseKey: grantedKey, credits });
    } catch (e) { return res.status(502).json({ error: 'Verification failed' }); }
});

// NOWPayments Integration (For Alternative Stores like APKPure)
app.post('/api/nowpayments/create-invoice', async (req, res) => {
    if (!NOWPAYMENTS_API_KEY) return res.status(503).json({ error: 'NOWPayments not configured' });
    const { licenseKey, deviceId, amount, credits } = req.body;
    if (!isValidLicenseKey(licenseKey) || !isValidDeviceId(deviceId)) return res.status(400).json({ error: 'Invalid request' });
    try {
        const response = await fetch('https://api.nowpayments.io/v1/invoice', {
            method: 'POST', headers: { 'x-api-key': NOWPAYMENTS_API_KEY, 'Content-Type': 'application/json' },
            body: JSON.stringify({
                price_amount: amount, price_currency: 'usd', order_id: `${licenseKey}|${deviceId}|${credits}`,
                order_description: `Purchase ${credits} credits`, ipn_callback_url: `${BASE_URL}/api/nowpayments/webhook`
            })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Error');
        res.json({ invoice_url: data.invoice_url, invoice_id: data.id });
    } catch (e) { res.status(500).json({ error: 'Failed to create invoice' }); }
});

app.post('/api/nowpayments/webhook', express.json(), async (req, res) => {
    const hmac = req.headers['x-nowpayments-sig']; if (!hmac || !NOWPAYMENTS_IPN_SECRET) return res.status(401).send('Unauthorized');
    const hmacCheck = crypto.createHmac('sha512', NOWPAYMENTS_IPN_SECRET).update(JSON.stringify(req.body, Object.keys(req.body).sort())).digest('hex');
    if (hmac !== hmacCheck) return res.status(401).send('Invalid signature');
    const { payment_status, order_id } = req.body;
    if (payment_status === 'finished' || payment_status === 'confirmed') {
        const [licenseKey, deviceId, creditsStr] = order_id.split('|'); const credits = parseInt(creditsStr, 10);
        if (isValidLicenseKey(licenseKey) && isValidDeviceId(deviceId) && credits > 0 && firebaseReady) {
            try {
                await db.runTransaction(async (tx) => {
                    const doc = await tx.get(db.collection('licenses').doc(licenseKey));
                    if (doc.exists) tx.update(doc.ref, { deviceId, credits: admin.firestore.FieldValue.increment(credits) });
                });
                console.log(`💳 NOWPayments: +${credits} credits for ${deviceId}`);
            } catch (e) { console.error('NOWPayments Webhook DB error', e.message); }
        }
    }
    res.status(200).send('OK');
});

app.post('/api/report', async (req, res) => {
    try {
        const { licenseKey, deviceId, messageId, reason, details } = req.body || {};
        if (!isValidLicenseKey(licenseKey) || !isValidDeviceId(deviceId) || !firebaseReady) return res.status(400).json({ error: 'Invalid' });
        if (!reportLimiter.check(licenseKey).allowed) return res.status(429).json({ error: 'Too many' });
        const reportRef = await db.collection('content_reports').add({ licenseKey, deviceId, messageId: String(messageId || '').slice(0, 64), reason: String(reason || '').slice(0, 64), details: String(details || '').slice(0, 2000), status: 'pending', createdAt: admin.firestore.FieldValue.serverTimestamp() });
        return res.json({ status: 'received', reportId: reportRef.id });
    } catch (e) { return res.status(500).json({ error: 'Failed' }); }
});

const APP_NAME = (process.env.APP_NAME || 'Zevorix').trim();
const SUPPORT_EMAIL = (process.env.SUPPORT_EMAIL || '').trim();
const deleteLimiter = new RateLimiter(3, 60_000, 'delete');
function escHtml(t) { return String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function legalPage(title, bodyHtml) { return '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>' + escHtml(title) + '</title><style>body{font-family:system-ui,sans-serif;max-width:760px;margin:0 auto;padding:20px;line-height:1.7;color:#1b1b1f}h1{font-size:1.6rem}h2{font-size:1.15rem;margin-top:1.6rem}section.en{direction:ltr;text-align:left;border-top:1px solid #ccc;margin-top:2rem;padding-top:1rem}</style></head><body>' + bodyHtml + '</body></html>'; }
function sendLegal(res, html) { res.set({ 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'public, max-age=3600' }); res.send(html); }
const CONTACT_AR = SUPPORT_EMAIL ? ('للتواصل: <a href="mailto:' + escHtml(SUPPORT_EMAIL) + '">' + escHtml(SUPPORT_EMAIL) + '</a>') : 'للتواصل: عبر صفحة التطبيق.';
const CONTACT_EN = SUPPORT_EMAIL ? ('Contact: <a href="mailto:' + escHtml(SUPPORT_EMAIL) + '">' + escHtml(SUPPORT_EMAIL) + '</a>') : 'Contact: via app listing.';

app.get('/privacy', (req, res) => { const n = escHtml(APP_NAME); sendLegal(res, legalPage(n + ' — Privacy', '<h1>' + n + '</h1><p>' + CONTACT_AR + ' / ' + CONTACT_EN + '</p>')); });
app.get('/delete-data', (req, res) => { const n = escHtml(APP_NAME); sendLegal(res, legalPage(n + ' — Delete Data', '<h1>' + n + '</h1><p>' + CONTACT_AR + ' / ' + CONTACT_EN + '</p>')); });

async function deleteQueryDocs(query) { let total = 0; for (;;) { const snap = await query.limit(400).get(); if (snap.empty) break; const batch = db.batch(); snap.docs.forEach(d => batch.delete(d.ref)); await batch.commit(); total += snap.size; if (snap.size < 400) break; } return total; }
app.post('/api/delete-data', async (req, res) => {
    if (!firebaseReady) return res.status(503).json({ error: 'Service not ready' });
    const { licenseKey, deviceId, deleteLicense, confirm } = req.body || {};
    if (!isValidLicenseKey(licenseKey) || !isValidDeviceId(deviceId) || !deleteLimiter.check(deviceId).allowed) return res.status(400).json({ error: 'Invalid' });
    try {
        const licRef = db.collection('licenses').doc(licenseKey); const lic = await licRef.get();
        if (!lic.exists || (lic.data().deviceId && lic.data().deviceId !== deviceId)) return res.status(403).json({ error: 'Forbidden' });
        const deleted = {};
        for (const col of ['videos', 'musics']) deleted[col] = await deleteQueryDocs(db.collection(col).doc(deviceId).collection('items'));
        deleted.jobs = await deleteQueryDocs(db.collection('jobs').where('deviceId', '==', deviceId));
        deleted.failures = await deleteQueryDocs(db.collection('failures').where('deviceId', '==', deviceId));
        deleted.reports = await deleteQueryDocs(db.collection('content_reports').where('deviceId', '==', deviceId));
        deleted.circuits = await deleteQueryDocs(db.collection('circuits').where('deviceId', '==', deviceId));
        if (bucket) for (const prefix of ['videos', 'musics']) await bucket.deleteFiles({ prefix: prefix + '/' + deviceId + '/' }).catch(() => {});
        let licenseDeleted = false;
        if (deleteLicense === true && confirm === 'DELETE_MY_LICENSE') { await licRef.delete(); licenseDeleted = true; }
        return res.json({ status: 'ok', deleted, licenseDeleted });
    } catch (e) { return res.status(500).json({ error: 'Deletion failed' }); }
});

const CIRCUIT_MODES = new Set(['generate', 'explain', 'fix', 'arduino_code', 'generate_mechanical', 'explain_mechanical']);
function circuitSystemPrompt(mode, lang) {
    const language = lang === 'en' ? 'English' : 'Arabic';
    if (mode === 'generate_mechanical') return 'You are a mechanical engineer designing 2D mechanical systems. Reply with ONE JSON object and nothing else. Schema: {"bodies":[{"type":"motor|gear|pulley|spring|ball|pendulum","x":100,"y":100,"size":30,"rpm":30,"k":60,"len":120}],"note":"short explanation in ' + language + '"}';
    if (mode === 'explain_mechanical') return 'You are a physics teacher. Explain the given mechanical design in ' + language + ', max 5 sentences.';
    if (mode === 'generate') return 'You design simple DC circuits. Reply with ONE JSON object. Schema: {"comps":[{"id":"B1","type":"battery","val":9},{"id":"R1","type":"resistor","val":330},{"id":"D1","type":"led","val":"red"}],"wires":[["B1.a","R1.a"],["R1.b","D1.a"],["D1.b","B1.b"]]}';
    if (mode === 'fix') return 'Fix the circuit JSON. Ensure all LEDs have series resistors. Return ONLY the fixed JSON.';
    if (mode === 'arduino_code') return 'Write Arduino C++ code for this circuit. Comments in ' + language + '. Return ONLY the code.';
    return 'Explain the given circuit in ' + language + ', max 8 sentences.';
}
function extractCircuitJson(text) { const a = text.indexOf('{'), b = text.lastIndexOf('}'); if (a < 0 || b <= a) return null; try { const obj = JSON.parse(text.slice(a, b + 1)); if (!Array.isArray(obj.comps) || obj.comps.length === 0 || !Array.isArray(obj.wires)) return null; return obj; } catch (_) { return null; } }
app.post('/api/ai/circuit', async (req, res) => {
    try {
        const b = req.body || {}; const mode = typeof b.mode === 'string' ? b.mode : ''; const prompt = typeof b.prompt === 'string' ? b.prompt.trim() : '';
        if (!CIRCUIT_MODES.has(mode) || !prompt || prompt.length > 20000 || !isValidLicenseKey(b.licenseKey) || !isValidDeviceId(b.deviceId)) return res.status(400).json({ error: 'Bad request' });
        const result = await handleChatCore({ licenseKey: b.licenseKey, deviceId: b.deviceId, messages: [{ role: 'user', content: prompt }], systemPrompt: circuitSystemPrompt(mode, b.lang === 'en' ? 'en' : 'ar'), provider: b.provider, providers: b.providers, attachments: [], cost: 1 });
        if (!result.ok) return res.status(result.status).json(result.body);
        let text = String(result.body.text || '').trim(); if (!text) return res.status(502).json({ error: 'empty' });
        if (mode === 'generate' || mode === 'fix') { const obj = extractCircuitJson(text); if (!obj) return res.status(422).json({ error: 'invalid json' }); text = JSON.stringify(obj); }
        return res.json({ text, provider: result.body.provider });
    } catch (e) { return res.status(500).json({ error: 'failed' }); }
});

const CIRCUIT_CODE_RE = /^[A-Z2-9]{6}$/; const CIRCUIT_CODE_CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
function newCircuitCode() { let code = ''; for (let i = 0; i < 6; i++) code += CIRCUIT_CODE_CHARS.charAt(crypto.randomInt(CIRCUIT_CODE_CHARS.length)); return code; }
app.post('/api/circuit/save', async (req, res) => {
    if (!firebaseReady) return res.status(503).json({ error: 'DB not ready' });
    const { licenseKey, deviceId, circuit } = req.body || {};
    if (!isValidLicenseKey(licenseKey) || !isValidDeviceId(deviceId) || typeof circuit !== 'string' || circuit.length === 0 || circuit.length > 200000) return res.status(400).json({ error: 'Invalid' });
    if (!saveLimiter.check(licenseKey).allowed) return res.status(429).json({ error: 'Too many' });
    try { const lic = await db.collection('licenses').doc(licenseKey).get(); if (!lic.exists || (lic.data().deviceId && lic.data().deviceId !== deviceId)) return res.status(403).json({ error: 'Forbidden' }); } catch (_) { return res.status(500).json({ error: 'save failed' }); }
    for (let attempt = 0; attempt < 5; attempt++) {
        const code = newCircuitCode();
        try { await db.collection('circuits').doc(code).create({ licenseKey, deviceId, circuit, createdAt: admin.firestore.FieldValue.serverTimestamp() }); return res.json({ status: 'ok', code }); }
        catch (e) { if (e && (e.code === 6 || /already exists/i.test(e.message || ''))) continue; return res.status(500).json({ error: 'save failed' }); }
    }
    return res.status(500).json({ error: 'save failed' });
});
app.get('/api/circuit/load/:code', async (req, res) => {
    if (!firebaseReady) return res.status(503).json({ error: 'DB not ready' });
    const code = String(req.params.code || '').toUpperCase(); if (!CIRCUIT_CODE_RE.test(code)) return res.status(400).json({ error: 'bad code' });
    try { const doc = await db.collection('circuits').doc(code).get(); if (!doc.exists) return res.status(404).json({ error: 'Not found' }); res.json({ status: 'ok', circuit: doc.data().circuit }); } catch (e) { return res.status(500).json({ error: 'load failed' }); }
});

// ============================================================================
// 19. Start
// ============================================================================
const PORT = process.env.PORT || 10000;
app.listen(PORT, '0.0.0.0', () => {
    console.log(`🚀 Server on port ${PORT} (v10.0-Absolute)`);
    console.log(`💳 Play packages: ${PLAY_PACKAGE_NAMES.join(', ')}`);
    console.log(`💳 NOWPayments: ${NOWPAYMENTS_API_KEY ? '✓' : '✗'}`);
});