import React, { useEffect, useMemo, useState } from 'react';
import { X, ArrowRightLeft, PlusCircle, Trash2, CheckCircle, AlertTriangle, History } from 'lucide-react';
import type { DailyRecord } from '../types';
import {
  ADJUSTMENT_CATEGORIES,
  applyAdjustmentsToMetrics,
  deleteAdjustmentFromCloud,
  formatAdjustmentSummary,
  getCategoryLabel,
  saveAdjustmentToCloud,
  type AdjustmentCategory,
  type DataAdjustment,
} from '../lib/adjustments';

interface DataAdjustmentModalProps {
  isOpen: boolean;
  onClose: () => void;
  records: DailyRecord[];
  adjustments: DataAdjustment[];
  initialDate: string;
  initialShift?: 'siang' | 'malam';
}

const QUICK_NOTES = [
  'Pengunjung salah beli/tap tiket Bus (kendaraan sebenarnya Mobil)',
  'Pengunjung salah beli tiket kendaraan di loket',
  'Koreksi kategori pengunjung Dewasa / Anak',
];

export const DataAdjustmentModal: React.FC<DataAdjustmentModalProps> = ({
  isOpen,
  onClose,
  records,
  adjustments,
  initialDate,
  initialShift = 'malam',
}) => {
  const [date, setDate] = useState<string>(initialDate || records[0]?.date || '');
  const [shift, setShift] = useState<'siang' | 'malam'>(initialShift);
  const [mode, setMode] = useState<'transfer' | 'manual'>('transfer');
  const [fromCategory, setFromCategory] = useState<AdjustmentCategory>('bus');
  const [toCategory, setToCategory] = useState<AdjustmentCategory>('mobil');
  const [manualCategory, setManualCategory] = useState<AdjustmentCategory>('mobil');
  const [manualSign, setManualSign] = useState<1 | -1>(1);
  const [quantity, setQuantity] = useState<number>(1);
  const [effectiveFrom, setEffectiveFrom] = useState<string>('00:00');
  const [note, setNote] = useState<string>('');
  const [affectRevenue, setAffectRevenue] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  useEffect(() => {
    if (isOpen) {
      if (initialDate) setDate(initialDate);
      setShift(initialShift);
      setEffectiveFrom('00:00');
      setStatusMsg(null);
    }
  }, [isOpen, initialDate, initialShift]);

  const activeRecord = useMemo(() => records.find(r => r.date === date), [records, date]);

  const rawRekap = useMemo(() => {
    const src = shift === 'malam' ? activeRecord?.malam?.rekap : activeRecord?.siang?.rekap;
    return {
      dewasa: Number(src?.dewasa) || 0,
      anak: Number(src?.anak) || 0,
      total_pengunjung: Number(src?.total_pengunjung) || 0,
      sepeda: Number(src?.sepeda) || 0,
      motor: Number(src?.motor) || 0,
      mobil: Number(src?.mobil) || 0,
      bus: Number(src?.bus) || 0,
      tsa: Number(src?.tsa) || 0,
      pps: Number(src?.pps) || 0,
    };
  }, [activeRecord, shift]);

  const adjustedRekap = useMemo(
    () => applyAdjustmentsToMetrics(rawRekap, adjustments, date, shift),
    [rawRekap, adjustments, date, shift]
  );

  // Pratinjau angka jika form saat ini disimpan
  const previewDraftRekap = useMemo(() => {
    const qty = Math.max(0, Math.floor(Number(quantity) || 0));
    if (qty <= 0) return adjustedRekap;
    if (mode === 'transfer' && fromCategory === toCategory) return adjustedRekap;
    const draftAdj: DataAdjustment = {
      id: 'preview',
      date,
      shift,
      mode,
      fromCategory: mode === 'transfer' ? fromCategory : undefined,
      toCategory: mode === 'transfer' ? toCategory : undefined,
      category: mode === 'manual' ? manualCategory : undefined,
      quantity: mode === 'transfer' ? qty : qty * manualSign,
      effectiveFrom,
      note: note || 'preview',
      affectRevenue,
      createdAt: '',
    };
    return applyAdjustmentsToMetrics(rawRekap, [...adjustments, draftAdj], date, shift);
  }, [rawRekap, adjustedRekap, adjustments, date, shift, mode, fromCategory, toCategory, manualCategory, manualSign, quantity, effectiveFrom, note, affectRevenue]);

  const dateAdjustments = useMemo(
    () => adjustments.filter(a => a.date === date),
    [adjustments, date]
  );

  if (!isOpen) return null;

  const availableFromCount = mode === 'transfer' ? (adjustedRekap[fromCategory] || 0) : 0;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    const qty = Math.floor(Number(quantity) || 0);
    if (!date) {
      setStatusMsg({ type: 'err', text: 'Pilih tanggal terlebih dahulu.' });
      return;
    }
    if (qty <= 0) {
      setStatusMsg({ type: 'err', text: 'Jumlah koreksi harus lebih dari 0.' });
      return;
    }
    if (mode === 'transfer' && fromCategory === toCategory) {
      setStatusMsg({ type: 'err', text: 'Kategori asal dan tujuan tidak boleh sama.' });
      return;
    }
    if (mode === 'transfer' && qty > availableFromCount) {
      setStatusMsg({
        type: 'err',
        text: `Jumlah ${getCategoryLabel(fromCategory)} pada shift ${shift} saat ini hanya ${availableFromCount}. Tidak bisa mengalihkan ${qty}.`,
      });
      return;
    }
    if (!note.trim()) {
      setStatusMsg({ type: 'err', text: 'Isi alasan/catatan koreksi agar tercatat jelas untuk audit.' });
      return;
    }

    try {
      setSaving(true);
      await saveAdjustmentToCloud({
        date,
        shift,
        mode,
        fromCategory: mode === 'transfer' ? fromCategory : undefined,
        toCategory: mode === 'transfer' ? toCategory : undefined,
        category: mode === 'manual' ? manualCategory : undefined,
        quantity: mode === 'transfer' ? qty : qty * manualSign,
        effectiveFrom: effectiveFrom || '00:00',
        note: note.trim(),
        affectRevenue,
      });
      setNote('');
      setQuantity(1);
      setStatusMsg({
        type: 'ok',
        text: 'Koreksi berhasil disimpan ke Cloud! Dashboard, Laporan WA, Email Otomatis, serta Laporan Bulanan/Tahunan langsung menyesuaikan.',
      });
    } catch {
      setStatusMsg({ type: 'err', text: 'Gagal menyimpan koreksi ke Cloud. Periksa koneksi internet Anda.' });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      setDeletingId(id);
      await deleteAdjustmentFromCloud(id);
      setStatusMsg({ type: 'ok', text: 'Koreksi dibatalkan. Data kembali mengikuti angka asli.' });
    } catch {
      setStatusMsg({ type: 'err', text: 'Gagal menghapus koreksi.' });
    } finally {
      setDeletingId(null);
    }
  };

  const hasShiftData = shift === 'malam' ? Boolean(activeRecord?.malam?.rekap) : Boolean(activeRecord?.siang?.rekap);

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 1000,
        background: 'rgba(2, 6, 23, 0.78)',
        backdropFilter: 'blur(6px)',
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        padding: '16px',
      }}
      onClick={onClose}
    >
      <div
        className="glass-panel"
        style={{
          width: '100%',
          maxWidth: '720px',
          maxHeight: '92vh',
          overflowY: 'auto',
          background: '#0f172a',
          border: '1px solid rgba(99, 102, 241, 0.35)',
          boxShadow: '0 24px 60px rgba(0,0,0,0.65)',
          padding: '24px',
          display: 'flex',
          flexDirection: 'column',
          gap: '18px',
        }}
        onClick={e => e.stopPropagation()}
      >
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '12px', borderBottom: '1px solid rgba(255,255,255,0.1)', paddingBottom: '14px' }}>
          <div>
            <h3 style={{ margin: 0, fontSize: '1.15rem', color: '#fff', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <ArrowRightLeft size={20} style={{ color: '#60a5fa' }} />
              Koreksi / Edit Data Pengunjung &amp; Kendaraan
            </h3>
            <p style={{ margin: '4px 0 0', fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
              Aman dari timpaan bot 15 menit &amp; tidak merusak data asli 3A/IWM. Langsung berlaku di Dashboard, Laporan WA, Email Otomatis, Bulanan &amp; Tahunan.
            </p>
          </div>
          <button
            onClick={onClose}
            style={{ background: 'rgba(255,255,255,0.08)', border: 'none', color: '#cbd5e1', borderRadius: '8px', padding: '6px', cursor: 'pointer' }}
            title="Tutup"
          >
            <X size={18} />
          </button>
        </div>

        {/* Pilih Tanggal & Shift */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <label style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontWeight: 600 }}>Tanggal</label>
            <select
              className="input-select"
              value={date}
              onChange={e => setDate(e.target.value)}
              style={{ width: '100%' }}
            >
              {records.map(r => (
                <option key={r.date} value={r.date}>
                  {new Date(r.date + 'T00:00:00').toLocaleDateString('id-ID', {
                    weekday: 'long',
                    day: '2-digit',
                    month: 'long',
                    year: 'numeric',
                  })}
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <label style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontWeight: 600 }}>Shift yang Dikoreksi</label>
            <div style={{ display: 'flex', gap: '6px', background: 'rgba(255,255,255,0.05)', padding: '4px', borderRadius: '8px' }}>
              <button
                type="button"
                className={`btn btn-sm ${shift === 'malam' ? 'btn-primary' : ''}`}
                style={{ flex: 1 }}
                onClick={() => setShift('malam')}
              >
                Shift Malam
              </button>
              <button
                type="button"
                className={`btn btn-sm ${shift === 'siang' ? 'btn-primary' : ''}`}
                style={{ flex: 1 }}
                onClick={() => setShift('siang')}
              >
                Shift Siang
              </button>
            </div>
          </div>
        </div>

        {!hasShiftData && (
          <div style={{ padding: '10px 14px', borderRadius: '10px', background: 'rgba(245, 158, 11, 0.12)', border: '1px solid rgba(245, 158, 11, 0.35)', color: '#fcd34d', fontSize: '0.82rem', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <AlertTriangle size={16} />
            Data Shift {shift === 'malam' ? 'Malam' : 'Siang'} belum tercatat pada tanggal ini.
          </div>
        )}

        {/* Ringkasan Perbandingan Angka Asli vs Setelah Koreksi */}
        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: '12px', padding: '12px 14px', border: '1px solid rgba(255,255,255,0.08)' }}>
          <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#94a3b8', marginBottom: '8px', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            Pratinjau Angka Shift {shift === 'malam' ? 'Malam' : 'Siang'} (Asli → Hasil Setelah Koreksi Baru)
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(110px, 1fr))', gap: '8px' }}>
            {ADJUSTMENT_CATEGORIES.map(c => {
              const rawV = rawRekap[c.key];
              const nextV = previewDraftRekap[c.key];
              const changed = rawV !== nextV;
              return (
                <div
                  key={c.key}
                  style={{
                    background: changed ? 'rgba(16, 185, 129, 0.12)' : 'rgba(0,0,0,0.25)',
                    border: changed ? '1px solid rgba(16, 185, 129, 0.45)' : '1px solid rgba(255,255,255,0.06)',
                    borderRadius: '8px',
                    padding: '6px 8px',
                  }}
                >
                  <div style={{ fontSize: '0.72rem', color: '#94a3b8' }}>{c.label.split(' ')[0]}</div>
                  <div style={{ fontSize: '0.9rem', fontWeight: 700, color: changed ? '#34d399' : '#e2e8f0' }}>
                    {changed ? `${rawV} → ${nextV}` : rawV}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Form Tambah Koreksi */}
        <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              className={`btn btn-sm ${mode === 'transfer' ? 'btn-primary' : ''}`}
              onClick={() => setMode('transfer')}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <ArrowRightLeft size={14} /> Alihkan Kategori (Transfer)
            </button>
            <button
              type="button"
              className={`btn btn-sm ${mode === 'manual' ? 'btn-primary' : ''}`}
              onClick={() => setMode('manual')}
              style={{ display: 'flex', alignItems: 'center', gap: '6px' }}
            >
              <PlusCircle size={14} /> Penyesuaian Manual (+/-)
            </button>
          </div>

          {mode === 'transfer' ? (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 110px', gap: '10px' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Dari Kategori (-)</label>
                <select
                  className="input-select"
                  value={fromCategory}
                  onChange={e => setFromCategory(e.target.value as AdjustmentCategory)}
                >
                  {ADJUSTMENT_CATEGORIES.map(c => (
                    <option key={c.key} value={c.key}>
                      {c.label} (saat ini: {adjustedRekap[c.key]})
                    </option>
                  ))}
                </select>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Ke Kategori (+)</label>
                <select
                  className="input-select"
                  value={toCategory}
                  onChange={e => setToCategory(e.target.value as AdjustmentCategory)}
                >
                  {ADJUSTMENT_CATEGORIES.map(c => (
                    <option key={c.key} value={c.key}>
                      {c.label} (saat ini: {adjustedRekap[c.key]})
                    </option>
                  ))}
                </select>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Jumlah</label>
                <input
                  type="number"
                  min={1}
                  value={quantity}
                  onChange={e => setQuantity(Math.max(1, parseInt(e.target.value, 10) || 1))}
                  style={{ background: 'rgba(0,0,0,0.35)', border: '1px solid var(--panel-border)', borderRadius: '8px', padding: '8px 10px', color: '#fff', fontWeight: 700 }}
                />
              </div>
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr 110px', gap: '10px' }}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Kategori</label>
                <select
                  className="input-select"
                  value={manualCategory}
                  onChange={e => setManualCategory(e.target.value as AdjustmentCategory)}
                >
                  {ADJUSTMENT_CATEGORIES.map(c => (
                    <option key={c.key} value={c.key}>
                      {c.label} (saat ini: {adjustedRekap[c.key]})
                    </option>
                  ))}
                </select>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Aksi</label>
                <select
                  className="input-select"
                  value={manualSign}
                  onChange={e => setManualSign(Number(e.target.value) as 1 | -1)}
                >
                  <option value={1}>Tambah (+)</option>
                  <option value={-1}>Kurangi (-)</option>
                </select>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
                <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Jumlah</label>
                <input
                  type="number"
                  min={1}
                  value={quantity}
                  onChange={e => setQuantity(Math.max(1, parseInt(e.target.value, 10) || 1))}
                  style={{ background: 'rgba(0,0,0,0.35)', border: '1px solid var(--panel-border)', borderRadius: '8px', padding: '8px 10px', color: '#fff', fontWeight: 700 }}
                />
              </div>
            </div>
          )}

          {/* Berlaku Mulai Jam (opsional untuk shift siang) */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '8px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '5px' }}>
              <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                Berlaku Mulai Jam (untuk Laporan WA 10:00 / 12:00 / 17:00 / Malam)
              </label>
              <select
                className="input-select"
                value={effectiveFrom}
                onChange={e => setEffectiveFrom(e.target.value)}
              >
                <option value="00:00">Sepanjang Shift (Direkomendasikan — berlaku di semua slot shift ini)</option>
                {shift === 'siang' && <option value="10:01">Setelah Pukul 10:00 (hanya koreksi 12:00 &amp; 17:00)</option>}
                {shift === 'siang' && <option value="12:01">Setelah Pukul 12:00 (hanya koreksi Penutupan 17:00)</option>}
              </select>
            </div>
          </div>

          {/* Alasan / Catatan */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Alasan / Catatan Koreksi (Wajib untuk Audit)</label>
            <input
              type="text"
              placeholder="Contoh: Pengunjung salah beli tiket Bus, kendaraan sebenarnya Mobil"
              value={note}
              onChange={e => setNote(e.target.value)}
              style={{ background: 'rgba(0,0,0,0.35)', border: '1px solid var(--panel-border)', borderRadius: '8px', padding: '9px 12px', color: '#fff', fontSize: '0.88rem' }}
            />
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {QUICK_NOTES.map(qn => (
                <button
                  key={qn}
                  type="button"
                  onClick={() => setNote(qn)}
                  style={{
                    fontSize: '0.72rem',
                    background: 'rgba(99, 102, 241, 0.14)',
                    border: '1px solid rgba(99, 102, 241, 0.3)',
                    color: '#c7d2fe',
                    borderRadius: '999px',
                    padding: '3px 10px',
                    cursor: 'pointer',
                  }}
                >
                  + {qn}
                </button>
              ))}
            </div>
          </div>

          {/* Opsi Pengaruh ke Estimasi Pendapatan */}
          <label
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: '10px',
              background: 'rgba(59, 130, 246, 0.08)',
              border: '1px solid rgba(59, 130, 246, 0.25)',
              borderRadius: '10px',
              padding: '10px 12px',
              cursor: 'pointer',
              fontSize: '0.8rem',
              color: '#cbd5e1',
            }}
          >
            <input
              type="checkbox"
              checked={affectRevenue}
              onChange={e => setAffectRevenue(e.target.checked)}
              style={{ marginTop: '3px' }}
            />
            <span>
              <strong style={{ color: '#fff' }}>Ikut ubah perhitungan Estimasi Pendapatan</strong>
              <br />
              <span style={{ color: '#94a3b8', fontSize: '0.76rem' }}>
                Biarkan <strong>tidak dicentang</strong> jika uang tidak di-refund (estimasi pendapatan tetap dihitung dari tiket asli yang dibayar pengunjung, sementara laporan jumlah kendaraan &amp; WA menggunakan hasil koreksi).
              </span>
            </span>
          </label>

          {statusMsg && (
            <div
              style={{
                padding: '10px 14px',
                borderRadius: '8px',
                fontSize: '0.84rem',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                background: statusMsg.type === 'ok' ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                border: statusMsg.type === 'ok' ? '1px solid rgba(16, 185, 129, 0.4)' : '1px solid rgba(239, 68, 68, 0.4)',
                color: statusMsg.type === 'ok' ? '#6ee7b7' : '#fca5a5',
              }}
            >
              {statusMsg.type === 'ok' ? <CheckCircle size={16} /> : <AlertTriangle size={16} />}
              {statusMsg.text}
            </div>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
            <button type="button" className="btn" onClick={onClose}>
              Tutup
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? 'Menyimpan ke Cloud...' : 'Simpan Koreksi Data'}
            </button>
          </div>
        </form>

        {/* Daftar Koreksi Aktif untuk Tanggal Ini */}
        <div style={{ borderTop: '1px solid rgba(255,255,255,0.1)', paddingTop: '14px' }}>
          <div style={{ fontSize: '0.85rem', fontWeight: 700, color: '#e2e8f0', marginBottom: '10px', display: 'flex', alignItems: 'center', gap: '6px' }}>
            <History size={15} style={{ color: '#fbbf24' }} />
            Riwayat Koreksi Aktif Tanggal {date} ({dateAdjustments.length})
          </div>

          {dateAdjustments.length === 0 ? (
            <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)', padding: '10px 0' }}>
              Belum ada koreksi data pada tanggal ini (100% menampilkan data asli 3A &amp; IWM).
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {dateAdjustments.map(adj => (
                <div
                  key={adj.id}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: '12px',
                    background: 'rgba(255,255,255,0.04)',
                    border: '1px solid rgba(255,255,255,0.08)',
                    borderRadius: '10px',
                    padding: '10px 12px',
                  }}
                >
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                      <span
                        style={{
                          fontSize: '0.72rem',
                          fontWeight: 700,
                          padding: '2px 8px',
                          borderRadius: '999px',
                          background: adj.shift === 'malam' ? 'rgba(139, 92, 246, 0.25)' : 'rgba(245, 158, 11, 0.22)',
                          color: adj.shift === 'malam' ? '#c4b5fd' : '#fcd34d',
                          textTransform: 'uppercase',
                        }}
                      >
                        Shift {adj.shift}
                      </span>
                      <strong style={{ color: '#34d399', fontSize: '0.88rem' }}>{formatAdjustmentSummary(adj)}</strong>
                      <span style={{ fontSize: '0.72rem', color: '#94a3b8' }}>
                        • {adj.affectRevenue ? 'Ubah estimasi pendapatan' : 'Pendapatan ikut tiket asli'}
                      </span>
                    </div>
                    <div style={{ fontSize: '0.8rem', color: '#cbd5e1' }}>Catatan: {adj.note}</div>
                    <div style={{ fontSize: '0.72rem', color: '#64748b' }}>
                      Dibuat: {adj.createdAt ? new Date(adj.createdAt).toLocaleString('id-ID') : '-'}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDelete(adj.id)}
                    disabled={deletingId === adj.id}
                    style={{
                      background: 'rgba(239, 68, 68, 0.14)',
                      border: '1px solid rgba(239, 68, 68, 0.35)',
                      color: '#f87171',
                      borderRadius: '8px',
                      padding: '6px 10px',
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '5px',
                      fontSize: '0.78rem',
                      fontWeight: 600,
                      whiteSpace: 'nowrap',
                    }}
                    title="Batalkan koreksi ini"
                  >
                    <Trash2 size={14} />
                    {deletingId === adj.id ? 'Menghapus...' : 'Batalkan'}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
