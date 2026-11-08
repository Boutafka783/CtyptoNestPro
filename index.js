#!/usr/bin/env node
// ══════════════════════════════════════════════════════════════════════════════
// Zevorix AI & Gradiometer — Backend v10.1 (Complete + Magic Key)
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

console.log('🔐 Ed25519 loaded');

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
        console.warn('⚠️ Play API not configured');
    }
} catch (e) { console.warn('⚠️ Play API error:', e.message); }

process.on('uncaughtException', (err) => console.error('❌ CRITICAL:', err.message));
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
    } else { console.warn('⚠️ Firebase key missing.'); }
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
function safeEqual(a, b) {
    const x = Buffer.from(String(a || '')); const y = Buffer.from(String(b || ''));
    return x.length === y.length && crypto.timingSafeEqual(x, y);
}
function normalizeRole(role) { return (role === 'assistant' || role === 'model') ? 'assistant' : 'user'; }
function toGeminiRole(role) { return normalizeRole(role) === 'assistant' ? 'model' : 'user'; }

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
        return { allowed: bucket.count <= this.maxPerWindow, remaining: Math.max(0, this.maxPerWindow - bucket.count), resetAt: bucket.resetAt };
    }
    cleanup() { const now = Date.now(); for (const [key, bucket] of this.buckets) { if (now > bucket.resetAt) this.buckets.delete(key); } }
}

const aiChatLimiter = new RateLimiter(30, 60_000, 'ai');
const ttsLimiter    = new RateLimiter(20, 60_000, 'tts');
const saveLimiter   = new RateLimiter(20, 60_000, 'save');
const playLimiter   = new RateLimiter(10, 60_000, 'play');
const reportLimiter = new RateLimiter(10, 60_000, 'report');

// ============================================================================
// 5. SSRF Guard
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
        if (host === 'localhost' || host.endsWith('.local') || host.endsWith('.internal')) return { ok: false, reason: 'local host' };
        const dnsCheck = async () => {
            try { const v4 = await dns.resolve4(host); for (const a of v4) if (isPrivateIP(a)) throw new Error('private DNS'); } catch (e) { if (/private DNS/.test(e.message)) throw e; }
            try { const v6 = await dns.resolve6(host); for (const a of v6) if (isPrivateIP(a)) throw new Error('private DNS v6'); } catch (e) { if (/private DNS v6/.test(e.message)) throw e; }
        };
        await Promise.race([dnsCheck(), new Promise((_, rej) => setTimeout(() => rej(new Error('dns timeout')), 3000))]).catch(e => { if (/private DNS/.test(e.message)) throw e; });
        return { ok: true };
    } catch (e) { return { ok: false, reason: e.message || 'invalid' }; }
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
    try { return await fetch(url, { ...options, signal: controller.signal }); }
    finally { clearTimeout(timer); }
}

// ============================================================================
// 6. Credits
// ============================================================================
async function deductCredits(licenseKey, deviceId, cost, type, prompt) {
    if (!firebaseReady) throw new Error('DB_NOT_READY');
    const ref = db.collection('licenses').doc(licenseKey);
    const jobRef = db.collection('jobs').doc();
    const remaining = await db.runTransaction(async (tx) => {
        const doc = await tx.get(ref);
        if (!doc.exists) throw new Error('INVALID_LICENSE');
        const data = doc.data();
        if (data.deviceId && data.deviceId !== deviceId) throw new Error('LICENSE_BOUND_TO_OTHER_DEVICE');
        const cur = data.credits || 0;
        if (cur < cost) throw new Error('INSUFFICIENT_CREDITS');
        tx.update(ref, { deviceId, credits: admin.firestore.FieldValue.increment(-cost), lastUsedAt: admin.firestore.FieldValue.serverTimestamp() });
        tx.set(jobRef, { licenseKey, deviceId, type, cost, prompt: String(prompt || '').slice(0, 200), status: 'pending', refunded: false, createdAt: admin.firestore.FieldValue.serverTimestamp() });
        return cur - cost;
    });
    return { remaining, jobId: jobRef.id };
}

async function failJob(jobId, reason) {
    if (!firebaseReady || !jobId) return { refunded: false };
    const jobRef = db.collection('jobs').doc(jobId);
    return await db.runTransaction(async (tx) => {
        const jd = await tx.get(jobRef);
        if (!jd.exists) return { refunded: false };
        const job = jd.data();
        if (job.status === 'failed') return { refunded: !!job.refunded };
        if (job.licenseKey && job.cost > 0) tx.update(db.collection('licenses').doc(job.licenseKey), { credits: admin.firestore.FieldValue.increment(job.cost) });
        tx.update(jobRef, { status: 'failed', refunded: true, failReason: String(reason).slice(0, 500), failedAt: admin.firestore.FieldValue.serverTimestamp() });
        return { refunded: true };
    });
}

// ============================================================================
// 7. AI Providers (Full Logic)
// ============================================================================
const GEMINI_MODELS = ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.7-flash', 'gemini-3.6-flash', 'gemini-3.5-flash', 'gemini-3.8-flash', 'gemini-3.8-live', 'gemini-3.8-live-extended-thinking'];
const OPENAI_MODELS = ['gpt-6-luna', 'gpt-6.1-terra', 'gpt-6.1-sol', 'gpt-6-astra'];
const CLAUDE_MODELS = ['claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5', 'claude-fable-5-1'];

function pickModel(provider, requested) {
    const list = provider === 'gemini' ? GEMINI_MODELS : provider === 'openai' ? OPENAI_MODELS : provider === 'claude' ? CLAUDE_MODELS : [];
    const m = requested && typeof requested === 'object' ? requested[provider] : null;
    return (typeof m === 'string' && list.includes(m)) ? m : null;
}

const PROVIDER_MODELS = { gemini: GEMINI_MODELS, openai: OPENAI_MODELS, claude: CLAUDE_MODELS };
const MAX_MODELS_PER_PROVIDER = 3;
const modelCooldown = new Map();

function providerHasKey(p) {
    if (p === 'gemini') return GEMINI_API_KEYS.length > 0;
    if (p === 'openai') return !!OPENAI_API_KEY;
    if (p === 'claude') return !!CLAUDE_API_KEY;
    return false;
}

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
    return chain;
}

function toGeminiParts(messages, attachments) {
    const parts = [];
    if (attachments) {
        for (const a of attachments) {
            if (a.mime && a.mime.startsWith('image/')) parts.push({ inline_data: { mime_type: a.mime, data: a.data } });
            else if (a.mime === 'application/pdf') parts.push({ inline_data: { mime_type: 'application/pdf', data: a.data } });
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
    const body = { model, messages: [{ role: 'system', content: systemPrompt }, ...messages.map(m => ({ role: normalizeRole(m.role), content: m.content }))], max_tokens: 8192 };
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
    const body = { model, messages: [{ role: 'system', content: systemPrompt }, ...messages.map(m => ({ role: normalizeRole(m.role), content: m.content }))], stream: true, max_tokens: 8192 };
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
    res.json({ status: 'ok', version: 'v10.1-magic', features: { firebase: firebaseReady, play_billing: !!androidPublisher, nowpayments: !!NOWPAYMENTS_API_KEY, hf_router: !!process.env.HF_TOKEN } });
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
        const ac = new AbortController();
        try {
            let stream;
            if (p === 'gemini') { const apiKey = getNextGeminiKey(); if (!apiKey) continue; stream = streamGemini(apiKey, model, messages, systemPrompt || '', attachments || [], ac.signal); }
            else if (p === 'openai' && OPENAI_API_KEY) stream = streamOpenAI(OPENAI_API_KEY, model, messages, systemPrompt || '', ac.signal);
            else if (p === 'claude' && CLAUDE_API_KEY) stream = streamClaude(CLAUDE_API_KEY, model, messages, systemPrompt || '', attachments || [], ac.signal);
            else continue;
            let thisModelSent = false;
            for await (const chunk of stream) {
                if (clientDisconnected) break;
                if (!thisModelSent) res.write(`data: ${JSON.stringify({ meta: { provider: p, model } })}\n\n`);
                sendChunk(chunk); sentAnyChunk = true; thisModelSent = true;
            }
            if (thisModelSent) { success = true; break; }
        } catch (e) { ac.abort(); if (sentAnyChunk) break; }
    }
    if (success) { if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed' }).catch(() => {}); endStream(); }
    else if (sentAnyChunk) endStream();
    else { try { await failJob(jobId, 'all failed'); } catch (_) {} sendError('AI_FAILED'); }
});

async function handleChatCore({ licenseKey, deviceId, messages, systemPrompt, provider, providers, attachments, cost, models, fallback }) {
    if (!isValidDeviceId(deviceId) || !isValidLicenseKey(licenseKey)) return { ok: false, status: 401, body: { error: 'INVALID_LICENSE' } };
    if (!firebaseReady) return { ok: false, status: 503, body: { error: 'Service not ready' } };
    let jobId = null;
    try { const d = await deductCredits(licenseKey, deviceId, cost, 'chat', String(messages[messages.length - 1].content || '')); jobId = d.jobId; }
    catch (e) { return { ok: false, status: 402, body: { error: e.message } }; }

    const order = Array.isArray(providers) && providers.length > 0 ? providers : (provider ? [provider] : ['gemini', 'openai', 'claude']);
    let lastError = null;
    for (const { provider: p, model } of buildModelChain(order, models, fallback)) {
        try {
            let result;
            if (p === 'gemini') { const apiKey = getNextGeminiKey(); result = await callGemini(apiKey, model, messages, systemPrompt || '', attachments || []); }
            else if (p === 'openai') result = await callOpenAI(OPENAI_API_KEY, model, messages, systemPrompt || '');
            else if (p === 'claude') result = await callClaude(CLAUDE_API_KEY, model, messages, systemPrompt || '', attachments || []);
            else throw new Error('unknown provider');
            if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed' }).catch(() => {});
            return { ok: true, status: 200, body: { text: result.text, provider: result.provider, model: result.model } };
        } catch (e) { lastError = e; }
    }
    try { await failJob(jobId, `failed`); } catch (_) {}
    return { ok: false, status: 502, body: { error: 'AI_FAILED', message: String(lastError?.message || '') } };
}

app.post('/api/ai/chat', async (req, res) => {
    const body = req.body || {};
    const result = await handleChatCore({ licenseKey: body.licenseKey, deviceId: body.deviceId, messages: body.messages, systemPrompt: body.systemPrompt, provider: body.provider, providers: body.providers, attachments: body.attachments, cost: body.cost || 1, models: body.models, fallback: body.fallback });
    res.status(result.status).json(result.body);
});

app.post('/api/ai/image', async (req, res) => {
    const body = req.body || {};
    const { licenseKey, deviceId, prompt } = body;
    if (!isValidDeviceId(deviceId) || typeof prompt !== 'string' || !isValidLicenseKey(licenseKey)) return res.status(400).json({ error: 'Invalid request' });
    let jobId = null;
    try { const r = await deductCredits(licenseKey, deviceId, 2, 'image', prompt); jobId = r.jobId; }
    catch (e) { return res.status(402).json({ error: e.message }); }
    try {
        const apiKey = getNextGeminiKey();
        const r = await fetchWithTimeout(`https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent`, { method: 'POST', headers: { 'x-goog-api-key': apiKey, 'Content-Type': 'application/json' }, body: JSON.stringify({ contents: [{ role: 'user', parts: [{ text: prompt }] }], generationConfig: { responseModalities: ['TEXT', 'IMAGE'] } }) }, 90_000);
        const json = await r.json();
        const img = json.candidates?.[0]?.content?.parts?.find(p => (p.inlineData || p.inline_data)?.data);
        const d = img && (img.inlineData || img.inline_data);
        if (!d) throw new Error('no image');
        if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed' }).catch(() => {});
        res.json({ image: d.data, mime: d.mimeType || 'image/png' });
    } catch (e) { await failJob(jobId, e.message); res.status(502).json({ error: 'AI_FAILED' }); }
});

app.post('/api/ai/tts', async (req, res) => {
    const body = req.body || {};
    const { licenseKey, deviceId, text } = body;
    if (!OPENAI_API_KEY || !isValidDeviceId(deviceId) || !isValidLicenseKey(licenseKey)) return res.status(400).json({ error: 'Invalid' });
    let jobId = null;
    try { const r = await deductCredits(licenseKey, deviceId, 1, 'tts', text); jobId = r.jobId; } catch (e) { return res.status(402).json({ error: e.message }); }
    try {
        const r = await fetchWithTimeout('https://api.openai.com/v1/audio/speech', { method: 'POST', headers: { 'Authorization': `Bearer ${OPENAI_API_KEY}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ model: 'tts-1', voice: 'nova', input: text, response_format: 'pcm' }) }, 60_000);
        if (!r.ok) throw new Error('tts failed');
        const pcmBuffer = Buffer.from(await r.arrayBuffer());
        if (jobId) db.collection('jobs').doc(jobId).update({ status: 'completed' }).catch(() => {});
        res.set('Content-Type', 'application/octet-stream').send(pcmBuffer);
    } catch (e) { await failJob(jobId, e.message); res.status(502).json({ error: 'TTS_FAILED' }); }
});

// ============================================================================
// 9. Video Generation (Agnes -> HF Router -> Replicate)
// ============================================================================
const HF_TOKEN = (process.env.HF_TOKEN || '').trim();
const HF_ROUTER_URL = (process.env.HF_ROUTER_URL || 'https://router.huggingface.co/fal-ai/tencent/HunyuanVideo').trim();
const AGNES_API_KEYS = (process.env.AGNES_API_KEY || '').split(',').map(k => k.trim()).filter(Boolean);
const AGNES_ROOT = (process.env.AGNES_API_BASE || 'https://apihub.agnes-ai.com').trim().replace(/\/+$/, '').replace(/\/v1$/, '');
const AGNES_VIDEO_MODEL = (process.env.AGNES_VIDEO_MODEL || 'agnes-video-2.5-flash').trim();
const omniSleep = (ms) => new Promise(resolve => setTimeout(resolve, ms));

async function omniSaveAndNotify(buffer, deviceId, jobId, prompt) {
    if (!firebaseReady || !bucket) throw new Error('Firebase Storage not ready');
    const bucketFile = bucket.file(`videos/${deviceId}/${Date.now()}.mp4`);
    await bucketFile.save(buffer, { contentType: 'video/mp4' });
    const [signedUrl] = await bucketFile.getSignedUrl({ version: 'v4', action: 'read', expires: Date.now() + 7 * 24 * 3_600_000 - 5 * 60_000 });
    await db.collection('videos').doc(deviceId).collection('items').add({ url: signedUrl, prompt: prompt || '', createdAt: admin.firestore.FieldValue.serverTimestamp() });
    if (jobId) await db.collection('jobs').doc(jobId).update({ status: 'completed' }).catch(() => {});
    await sendNotification(deviceId, 'video_ready', { url: signedUrl, prompt: String(prompt || '') });
}

async function generateVideoWithAgnes(prompt, deviceId, jobId) {
    const key = AGNES_API_KEYS[0];
    const res = await fetchWithTimeout(`${AGNES_ROOT}/v1/videos`, { method: 'POST', headers: { 'Authorization': `Bearer ${key}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ model: AGNES_VIDEO_MODEL, prompt }) }, 60_000);
    const data = await res.json();
    let url = data.video_url || data.url;
    if (!url) throw new Error('agnes no url');
    const buffer = Buffer.from(await (await fetch(url)).arrayBuffer());
    await omniSaveAndNotify(buffer, deviceId, jobId, prompt);
}

async function generateVideoWithHfRouter(prompt, deviceId, jobId) {
    const startRes = await fetchWithTimeout(HF_ROUTER_URL, { method: 'POST', headers: { 'Authorization': `Bearer ${HF_TOKEN}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt }) }, 60_000);
    const data = await startRes.json();
    let url = data.video?.url || data.video_url;
    if (!url) throw new Error('hf no url');
    const buffer = Buffer.from(await (await fetch(url)).arrayBuffer());
    await omniSaveAndNotify(buffer, deviceId, jobId, prompt);
}

async function triggerReplicateAsync(prompt, deviceId, type, jobId) {
    const response = await fetch('https://api.replicate.com/v1/predictions', { method: 'POST', headers: { 'Authorization': `Token ${REPLICATE_TOKEN}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ version: type === 'video' ? REPLICATE_VIDEO_VERSION.split(':').pop() : REPLICATE_MUSIC_VERSION.split(':').pop(), input: { prompt }, webhook: `${BASE_URL}/webhook/replicate?deviceId=${deviceId}&type=${type}&jobId=${jobId}&token=${webhookToken(deviceId, type, jobId)}`, webhook_events_filter: ['completed'] }) });
    if (!response.ok) throw new Error('replicate failed');
}

app.post(['/api/generate-video', '/api/generate-music'], async (req, res) => {
    const body = req.body || {};
    const prompt = typeof body.prompt === 'string' ? body.prompt.trim() : '';
    const { deviceId, licenseKey } = body;
    const type = req.path.endsWith('-video') ? 'video' : 'music';
    if (prompt.length < 3 || !isValidDeviceId(deviceId) || !isValidLicenseKey(licenseKey)) return res.status(400).json({ error: 'Invalid' });
    const cost = type === 'video' ? 60 : 5;
    try {
        if (type === 'video' && AGNES_API_KEYS.length > 0) {
            res.status(200).json({ status: 'started', free: true });
            generateVideoWithAgnes(prompt, deviceId, '').catch(() => {});
            return;
        }
        if (type === 'video' && HF_TOKEN) {
            res.status(200).json({ status: 'started', free: true });
            generateVideoWithHfRouter(prompt, deviceId, '').catch(() => {});
            return;
        }
        const { jobId } = await deductCredits(licenseKey, deviceId, cost, type, prompt);
        res.status(200).json({ status: 'started' });
        triggerReplicateAsync(prompt, deviceId, type, jobId).catch(() => {});
    } catch (e) { res.status(500).json({ error: e.message }); }
});

// ============================================================================
// 10. Google Play Billing & NOWPayments
// ============================================================================
const CREDITS_PRODUCTS = { 'credits_100': 100, 'credits_350': 350, 'credits_800': 800, 'credits_1800': 1800 };
const PLAY_PACKAGE_NAMES = (process.env.PLAY_PACKAGE_NAME || 'com.zevorix.assistant').split(',').map(p => p.trim()).filter(Boolean);

app.post('/api/play/credits', async (req, res) => {
    if (!firebaseReady || !androidPublisher) return res.status(503).json({ error: 'Service not ready' });
    const { packageName, purchaseToken, productId, deviceId, licenseKey } = req.body || {};
    if (!PLAY_PACKAGE_NAMES.includes(packageName) || !CREDITS_PRODUCTS[productId]) return res.status(400).json({ error: 'Invalid' });
    try {
        const purchase = await androidPublisher.purchases.products.get({ packageName, productId, token: purchaseToken });
        if (purchase.data.purchaseState !== 0) return res.status(400).json({ error: 'Not completed' });
        const credits = CREDITS_PRODUCTS[productId];
        let grantedKey = licenseKey;
        await db.runTransaction(async (tx) => {
            const ref = db.collection('licenses').doc(grantedKey);
            const snap = await tx.get(ref);
            if (snap.exists) tx.update(ref, { deviceId, credits: admin.firestore.FieldValue.increment(credits) });
            else tx.create(ref, { deviceId, credits });
        });
        await androidPublisher.purchases.products.consume({ packageName, productId, token: purchaseToken }).catch(() => {});
        return res.json({ status: 'ok', licenseKey: grantedKey, credits });
    } catch (e) { return res.status(502).json({ error: 'Verification failed' }); }
});

app.post('/api/nowpayments/create-invoice', async (req, res) => {
    if (!NOWPAYMENTS_API_KEY) return res.status(503).json({ error: 'NOWPayments not configured' });
    const { licenseKey, deviceId, amount, credits } = req.body;
    try {
        const response = await fetch('https://api.nowpayments.io/v1/invoice', { method: 'POST', headers: { 'x-api-key': NOWPAYMENTS_API_KEY, 'Content-Type': 'application/json' }, body: JSON.stringify({ price_amount: amount, price_currency: 'usd', order_id: `${licenseKey}|${deviceId}|${credits}`, ipn_callback_url: `${BASE_URL}/api/nowpayments/webhook` }) });
        const data = await response.json();
        res.json({ invoice_url: data.invoice_url });
    } catch (e) { res.status(500).json({ error: 'Failed' }); }
});

app.post('/api/nowpayments/webhook', async (req, res) => {
    const { payment_status, order_id } = req.body;
    if (payment_status === 'finished' || payment_status === 'confirmed') {
        const [licenseKey, deviceId, creditsStr] = order_id.split('|');
        const credits = parseInt(creditsStr, 10);
        if (credits > 0 && firebaseReady) {
            await db.collection('licenses').doc(licenseKey).set({ deviceId, credits: admin.firestore.FieldValue.increment(credits) }, { merge: true });
        }
    }
    res.status(200).send('OK');
});

// ============================================================================
// 11. FCM & Failure
// ============================================================================
async function sendNotification(deviceId, type, data) {
    if (!firebaseReady) return;
    try { await admin.messaging().send({ data: { type, ...data }, topic: `device_${deviceId}` }); } catch (e) {}
}
async function handleFailure(jobId, deviceId, type, reason, publicMessage) {
    await failJob(jobId, reason);
    await sendNotification(deviceId, `${type}_error`, { error: publicMessage });
}

// ============================================================================
// 12. START & MAGIC LINK
// ============================================================================
const PORT = process.env.PORT || 10000;

// 🪄 الرابط السحري لتوليد مفتاح ترخيص صالح (للتجربة)
app.get('/api/magic-key/:secret', async (req, res) => {
    if (req.params.secret !== LICENSE_SECRET) return res.status(403).send('Access Denied');
    const newKey = generateLicenseKey();
    let msg = '';
    if (firebaseReady) {
        try {
            await db.collection('licenses').doc(newKey).set({
                credits: 1000,
                createdAt: admin.firestore.FieldValue.serverTimestamp()
            });
            msg = '✅ Key created in Firebase successfully with 1000 credits.';
        } catch (e) { msg = '❌ Firebase error: ' + e.message; }
    } else { msg = '❌ Firebase not ready!'; }
    
    res.send(`<html><body style="font-family:sans-serif;text-align:center;padding:50px;">
        <h2>${msg}</h2>
        <p>Copy this key and paste it into the app:</p>
        <h1 style="color:blue;background:#eee;padding:20px;display:inline-block;border-radius:10px;">${newKey}</h1>
        </body></html>`);
});

app.listen(PORT, '0.0.0.0', () => {
    console.log(`🚀 Server on port ${PORT} (v10.1-Magic)`);
});