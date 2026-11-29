import React, { useState, useEffect } from 'react';
import { Lock, Eye, EyeOff, ShieldCheck, AlertTriangle, LogIn } from 'lucide-react';

// Parameter kriptografi PBKDF2-HMAC-SHA256 (210.000 iterasi sesuai standar OWASP)
// Password asli TIDAK PERNAH disimpan di kode sumber maupun bundle aplikasi.
// Hanya verifier SHA-256(K) yang disimpan, sehingga session token tidak dapat dipalsukan lewat DevTools.
const AUTH_SALT = '8f4b2e91c7a36d05e1f9402b7c8d3a6e';
const AUTH_ITERATIONS = 210000;
const EXPECTED_VERIFIER_HEX = '296fc815a98deeec7d72140ea09b3b5ffadae249b94fd94ba3ec66894ba22545';

const SESSION_STORAGE_KEY = 'tmr_auth_session_v1';
const LOCKOUT_STORAGE_KEY = 'tmr_auth_lockout_v1';
const SESSION_DURATION_MS = 12 * 60 * 60 * 1000; // 12 jam
const MAX_FAILED_ATTEMPTS = 5;
const BASE_LOCKOUT_MS = 60 * 1000; // 60 detik

const toHex = (buf: ArrayBuffer): string => {
  const bytes = new Uint8Array(buf);
  let out = '';
  for (let i = 0; i < bytes.length; i++) {
    out += bytes[i].toString(16).padStart(2, '0');
  }
  return out;
};

const fromHex = (hex: string): Uint8Array | null => {
  if (!hex || hex.length % 2 !== 0 || !/^[0-9a-fA-F]+$/.test(hex)) return null;
  const arr = new Uint8Array(hex.length / 2);
  for (let i = 0; i < arr.length; i++) {
    arr[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return arr;
};

// Perbandingan waktu konstan (Constant-Time Comparison) untuk mencegah Timing Side-Channel Attack
const constantTimeEqualHex = (a: string, b: string): boolean => {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
};

const sha256Hex = async (data: Uint8Array): Promise<string> => {
  const digest = await window.crypto.subtle.digest('SHA-256', data as unknown as BufferSource);
  return toHex(digest);
};

const deriveKeyHex = async (password: string): Promise<string> => {
  const enc = new TextEncoder();
  const baseKey = await window.crypto.subtle.importKey(
    'raw',
    enc.encode(password),
    { name: 'PBKDF2' },
    false,
    ['deriveBits']
  );
  const derivedBits = await window.crypto.subtle.deriveBits(
    {
      name: 'PBKDF2',
      salt: enc.encode(AUTH_SALT),
      iterations: AUTH_ITERATIONS,
      hash: 'SHA-256',
    },
    baseKey,
    256
  );
  return toHex(derivedBits);
};

export const verifyStoredSession = async (): Promise<boolean> => {
  try {
    const raw = localStorage.getItem(SESSION_STORAGE_KEY) || sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return false;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed.k !== 'string' || typeof parsed.exp !== 'number') {
      return false;
    }
    if (Date.now() > parsed.exp) {
      clearStoredSession();
      return false;
    }
    const keyBytes = fromHex(parsed.k);
    if (!keyBytes || keyBytes.length !== 32) return false;
    const verifierHex = await sha256Hex(keyBytes);
    return constantTimeEqualHex(verifierHex, EXPECTED_VERIFIER_HEX);
  } catch {
    return false;
  }
};

export const clearStoredSession = (): void => {
  try {
    localStorage.removeItem(SESSION_STORAGE_KEY);
    sessionStorage.removeItem(SESSION_STORAGE_KEY);
  } catch {
    /* abaikan */
  }
};

interface LoginPageProps {
  onSuccess: () => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({ onSuccess }) => {
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberSession, setRememberSession] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [failedCount, setFailedCount] = useState(0);
  const [lockoutUntil, setLockoutUntil] = useState<number>(0);
  const [remainingLockSec, setRemainingLockSec] = useState<number>(0);

  // Muat status proteksi brute-force
  useEffect(() => {
    try {
      const raw = localStorage.getItem(LOCKOUT_STORAGE_KEY);
      if (raw) {
        const d = JSON.parse(raw);
        if (typeof d.failedCount === 'number') setFailedCount(d.failedCount);
        if (typeof d.lockoutUntil === 'number' && d.lockoutUntil > Date.now()) {
          setLockoutUntil(d.lockoutUntil);
        }
      }
    } catch {
      /* abaikan */
    }
  }, []);

  // Countdown timer saat terkunci akibat percobaan gagal berulang
  useEffect(() => {
    if (lockoutUntil <= Date.now()) {
      setRemainingLockSec(0);
      return;
    }
    const updateTimer = () => {
      const rem = Math.max(0, Math.ceil((lockoutUntil - Date.now()) / 1000));
      setRemainingLockSec(rem);
      if (rem <= 0) {
        setLockoutUntil(0);
      }
    };
    updateTimer();
    const timer = setInterval(updateTimer, 500);
    return () => clearInterval(timer);
  }, [lockoutUntil]);

  const saveLockoutState = (nextFailed: number, nextLockUntil: number) => {
    setFailedCount(nextFailed);
    setLockoutUntil(nextLockUntil);
    try {
      localStorage.setItem(
        LOCKOUT_STORAGE_KEY,
        JSON.stringify({ failedCount: nextFailed, lockoutUntil: nextLockUntil })
      );
    } catch {
      /* abaikan */
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (lockoutUntil > Date.now()) return;

    const trimmed = password;
    if (!trimmed) {
      setErrorMsg('Silakan masukkan kata sandi terlebih dahulu.');
      return;
    }

    setSubmitting(true);
    setErrorMsg('');

    try {
      // Derivasi kunci PBKDF2-HMAC-SHA256 210.000 iterasi
      const derivedKeyHex = await deriveKeyHex(trimmed);
      const keyBytes = fromHex(derivedKeyHex);
      const verifierHex = keyBytes ? await sha256Hex(keyBytes) : '';
      const isValid = constantTimeEqualHex(verifierHex, EXPECTED_VERIFIER_HEX);

      if (!isValid) {
        // Tambah jeda anti-brute-force
        await new Promise(r => setTimeout(r, 650));
        const nextFailed = failedCount + 1;
        if (nextFailed >= MAX_FAILED_ATTEMPTS) {
          const multiplier = Math.pow(2, Math.floor((nextFailed - MAX_FAILED_ATTEMPTS) / 2));
          const lockDuration = BASE_LOCKOUT_MS * multiplier;
          const until = Date.now() + lockDuration;
          saveLockoutState(nextFailed, until);
          setErrorMsg(`Terlalu banyak percobaan gagal. Akses dikunci sementara selama ${Math.round(lockDuration / 1000)} detik.`);
        } else {
          saveLockoutState(nextFailed, 0);
          setErrorMsg(`Kata sandi salah. Sisa percobaan sebelum dikunci: ${MAX_FAILED_ATTEMPTS - nextFailed}x.`);
        }
        setPassword('');
        return;
      }

      // Login berhasil: reset penghitung gagal & simpan token sesi kriptografis
      saveLockoutState(0, 0);
      try {
        localStorage.removeItem(LOCKOUT_STORAGE_KEY);
      } catch {
        /* abaikan */
      }

      const tokenPayload = JSON.stringify({
        k: derivedKeyHex,
        exp: Date.now() + SESSION_DURATION_MS,
      });

      try {
        if (rememberSession) {
          localStorage.setItem(SESSION_STORAGE_KEY, tokenPayload);
        } else {
          sessionStorage.setItem(SESSION_STORAGE_KEY, tokenPayload);
        }
      } catch {
        sessionStorage.setItem(SESSION_STORAGE_KEY, tokenPayload);
      }

      setPassword('');
      onSuccess();
    } catch {
      setErrorMsg('Gagal memproses enkripsi keamanan browser. Pastikan browser mendukung Web Crypto API.');
    } finally {
      setSubmitting(false);
    }
  };

  const isLocked = remainingLockSec > 0;

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '20px',
      background: 'radial-gradient(circle at 20% 20%, rgba(16, 185, 129, 0.14) 0%, rgba(15, 23, 42, 0.96) 55%, #090d16 100%)',
    }}>
      <div className="glass-panel fade-in" style={{
        width: '100%',
        maxWidth: '430px',
        padding: '32px 28px',
        borderRadius: '20px',
        border: '1px solid rgba(255, 255, 255, 0.12)',
        boxShadow: '0 20px 50px rgba(0, 0, 0, 0.5)',
        display: 'flex',
        flexDirection: 'column',
        gap: '22px',
      }}>
        {/* Header & Logo */}
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center', gap: '12px' }}>
          <div style={{
            background: '#ffffff',
            padding: '12px 22px',
            borderRadius: '14px',
            boxShadow: '0 6px 20px rgba(0, 0, 0, 0.25)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}>
            <img
              src="/logo-tmr.png"
              alt="Logo Taman Margasatwa Ragunan"
              style={{ height: '64px', width: 'auto', objectFit: 'contain', display: 'block' }}
            />
          </div>

          <div style={{ marginTop: '4px' }}>
            <h2 style={{ margin: 0, fontSize: '1.35rem', fontWeight: 800, color: '#ffffff', letterSpacing: '0.02em' }}>
              DASHBOARD DATA PENGUNJUNG
            </h2>
            <p style={{ margin: '4px 0 0', fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
              Taman Margasatwa Ragunan — Portal Internal Terproteksi
            </p>
          </div>
        </div>

        {/* Form Login */}
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <label htmlFor="tmr-password-input" style={{ fontSize: '0.84rem', fontWeight: 600, color: '#cbd5e1', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Lock size={15} style={{ color: '#10b981' }} />
              Kata Sandi Akses
            </label>
            <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
              <input
                id="tmr-password-input"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={e => setPassword(e.target.value)}
                disabled={submitting || isLocked}
                placeholder="Masukkan kata sandi..."
                autoFocus
                autoComplete="current-password"
                style={{
                  width: '100%',
                  padding: '12px 44px 12px 14px',
                  borderRadius: '10px',
                  background: 'rgba(15, 23, 42, 0.75)',
                  border: errorMsg ? '1px solid rgba(239, 68, 68, 0.6)' : '1px solid rgba(255, 255, 255, 0.15)',
                  color: '#ffffff',
                  fontSize: '0.95rem',
                  outline: 'none',
                  transition: 'border-color 0.2s',
                }}
              />
              <button
                type="button"
                onClick={() => setShowPassword(prev => !prev)}
                disabled={submitting || isLocked}
                title={showPassword ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi'}
                style={{
                  position: 'absolute',
                  right: '10px',
                  background: 'transparent',
                  border: 'none',
                  color: 'var(--text-muted)',
                  cursor: 'pointer',
                  padding: '4px',
                  display: 'flex',
                  alignItems: 'center',
                }}
              >
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>

          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.82rem', color: 'var(--text-secondary)', cursor: 'pointer', userSelect: 'none' }}>
            <input
              type="checkbox"
              checked={rememberSession}
              onChange={e => setRememberSession(e.target.checked)}
              disabled={submitting || isLocked}
              style={{ accentColor: '#10b981', width: '15px', height: '15px' }}
            />
            Ingat sesi login di perangkat ini (12 jam)
          </label>

          {errorMsg && (
            <div style={{
              background: 'rgba(239, 68, 68, 0.12)',
              border: '1px solid rgba(239, 68, 68, 0.35)',
              borderRadius: '10px',
              padding: '10px 12px',
              fontSize: '0.82rem',
              color: '#fca5a5',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
            }}>
              <AlertTriangle size={16} style={{ color: '#f87171', flexShrink: 0 }} />
              <span>{errorMsg}</span>
            </div>
          )}

          {isLocked && (
            <div style={{
              background: 'rgba(245, 158, 11, 0.12)',
              border: '1px solid rgba(245, 158, 11, 0.35)',
              borderRadius: '10px',
              padding: '10px 12px',
              fontSize: '0.82rem',
              color: '#fcd34d',
              textAlign: 'center',
              fontWeight: 600,
            }}>
              🔒 Proteksi Brute-Force Aktif — Coba lagi dalam {remainingLockSec} detik
            </div>
          )}

          <button
            type="submit"
            disabled={submitting || isLocked}
            className="btn btn-primary"
            style={{
              width: '100%',
              padding: '12px',
              borderRadius: '10px',
              fontWeight: 700,
              fontSize: '0.95rem',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '8px',
              cursor: submitting || isLocked ? 'not-allowed' : 'pointer',
              opacity: submitting || isLocked ? 0.65 : 1,
              background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)',
              border: 'none',
              color: '#ffffff',
              boxShadow: '0 4px 14px rgba(16, 185, 129, 0.35)',
            }}
          >
            <LogIn size={18} />
            {submitting ? 'Memverifikasi Enkripsi...' : 'Masuk ke Dashboard'}
          </button>
        </form>

        {/* Footer Keamanan */}
        <div style={{
          borderTop: '1px solid rgba(255, 255, 255, 0.08)',
          paddingTop: '14px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: '6px',
          fontSize: '0.75rem',
          color: 'var(--text-muted)',
          textAlign: 'center',
        }}>
          <ShieldCheck size={15} style={{ color: '#10b981', flexShrink: 0 }} />
          <span>Dilindungi enkripsi PBKDF2-SHA256 (210.000 iterasi) &amp; Anti-Brute-Force</span>
        </div>
      </div>
    </div>
  );
};
