import { collection, deleteDoc, doc, onSnapshot, setDoc } from 'firebase/firestore';
import { db } from './firebase';

export type AdjustmentCategory =
  | 'dewasa'
  | 'anak'
  | 'sepeda'
  | 'motor'
  | 'mobil'
  | 'bus'
  | 'tsa'
  | 'pps';

export interface DataAdjustment {
  id: string;
  date: string; // YYYY-MM-DD
  shift: 'siang' | 'malam';
  mode: 'transfer' | 'manual';
  fromCategory?: AdjustmentCategory;
  toCategory?: AdjustmentCategory;
  category?: AdjustmentCategory;
  quantity: number; // positive for transfer; signed (+/-) for manual
  effectiveFrom?: string; // HH:MM (e.g. '00:00' for entire shift)
  note: string;
  affectRevenue: boolean; // false = hanya koreksi fisik/jumlah; pendapatan tetap ikut tiket asli
  createdAt: string;
}

export const ADJUSTMENT_CATEGORIES: { key: AdjustmentCategory; label: string; group: 'Kendaraan' | 'Pengunjung' | 'Wahana' }[] = [
  { key: 'bus', label: 'Bus', group: 'Kendaraan' },
  { key: 'mobil', label: 'Mobil', group: 'Kendaraan' },
  { key: 'motor', label: 'Motor', group: 'Kendaraan' },
  { key: 'sepeda', label: 'Sepeda', group: 'Kendaraan' },
  { key: 'dewasa', label: 'Dewasa', group: 'Pengunjung' },
  { key: 'anak', label: 'Anak', group: 'Pengunjung' },
  { key: 'tsa', label: 'TSA (Taman Satwa Anak)', group: 'Wahana' },
  { key: 'pps', label: 'PPS (Pusat Primata)', group: 'Wahana' },
];

export const getCategoryLabel = (cat?: AdjustmentCategory): string => {
  if (!cat) return '-';
  const found = ADJUSTMENT_CATEGORIES.find(c => c.key === cat);
  return found ? found.label : cat;
};

export interface AdjustableMetrics {
  dewasa: number;
  anak: number;
  total_pengunjung: number;
  sepeda: number;
  motor: number;
  mobil: number;
  bus: number;
  tsa: number;
  pps: number;
}

export const emptyAdjustmentDeltas = (): Record<AdjustmentCategory, number> => ({
  dewasa: 0,
  anak: 0,
  sepeda: 0,
  motor: 0,
  mobil: 0,
  bus: 0,
  tsa: 0,
  pps: 0,
});

export const filterMatchingAdjustments = (
  adjustments: DataAdjustment[],
  date: string,
  shift: 'siang' | 'malam',
  cutoffJam?: string
): DataAdjustment[] => {
  if (!adjustments || adjustments.length === 0 || !date) return [];
  return adjustments.filter(adj => {
    if (adj.date !== date || adj.shift !== shift) return false;
    if (cutoffJam && adj.effectiveFrom && adj.effectiveFrom > '00:00') {
      return adj.effectiveFrom <= cutoffJam;
    }
    return true;
  });
};

export const computeDeltas = (matching: DataAdjustment[]): Record<AdjustmentCategory, number> => {
  const deltas = emptyAdjustmentDeltas();
  for (const adj of matching) {
    const qty = Number(adj.quantity) || 0;
    if (qty === 0) continue;
    if (adj.mode === 'transfer') {
      const absQty = Math.abs(qty);
      if (adj.fromCategory && adj.fromCategory in deltas) {
        deltas[adj.fromCategory] -= absQty;
      }
      if (adj.toCategory && adj.toCategory in deltas) {
        deltas[adj.toCategory] += absQty;
      }
    } else if (adj.mode === 'manual') {
      if (adj.category && adj.category in deltas) {
        deltas[adj.category] += qty;
      }
    }
  }
  return deltas;
};

export const applyAdjustmentsToMetrics = <T extends Partial<AdjustableMetrics>>(
  base: T,
  adjustments: DataAdjustment[],
  date: string,
  shift: 'siang' | 'malam',
  cutoffJam?: string
): T & AdjustableMetrics & { _adjustedCount: number; _deltas: Record<AdjustmentCategory, number> } => {
  const matching = filterMatchingAdjustments(adjustments, date, shift, cutoffJam);
  const deltas = computeDeltas(matching);

  const baseDewasa = Number(base.dewasa) || 0;
  const baseAnak = Number(base.anak) || 0;
  const baseTotal = Number(base.total_pengunjung) || 0;
  const baseSepeda = Number(base.sepeda) || 0;
  const baseMotor = Number(base.motor) || 0;
  const baseMobil = Number(base.mobil) || 0;
  const baseBus = Number(base.bus) || 0;
  const baseTsa = Number(base.tsa) || 0;
  const basePps = Number(base.pps) || 0;

  const dewasa = Math.max(0, baseDewasa + deltas.dewasa);
  const anak = Math.max(0, baseAnak + deltas.anak);
  const diffPeople = (dewasa - baseDewasa) + (anak - baseAnak);
  const total_pengunjung = Math.max(0, baseTotal + diffPeople);

  return {
    ...base,
    dewasa,
    anak,
    total_pengunjung,
    sepeda: Math.max(0, baseSepeda + deltas.sepeda),
    motor: Math.max(0, baseMotor + deltas.motor),
    mobil: Math.max(0, baseMobil + deltas.mobil),
    bus: Math.max(0, baseBus + deltas.bus),
    tsa: Math.max(0, baseTsa + deltas.tsa),
    pps: Math.max(0, basePps + deltas.pps),
    _adjustedCount: matching.length,
    _deltas: deltas,
  };
};

export const formatAdjustmentSummary = (adj: DataAdjustment): string => {
  if (adj.mode === 'transfer') {
    return `Alihkan ${Math.abs(adj.quantity)} ${getCategoryLabel(adj.fromCategory)} → ${getCategoryLabel(adj.toCategory)}`;
  }
  const sign = adj.quantity > 0 ? '+' : '';
  return `${sign}${adj.quantity} ${getCategoryLabel(adj.category)}`;
};

export const subscribeAdjustments = (
  onChange: (adjustments: DataAdjustment[]) => void
): (() => void) => {
  return onSnapshot(
    collection(db, 'report_settings'),
    snapshot => {
      const list: DataAdjustment[] = [];
      snapshot.forEach(docSnap => {
        if (docSnap.id.startsWith('adj_')) {
          const d = docSnap.data() as DataAdjustment;
          if (d && d.id && d.date && (d.shift === 'siang' || d.shift === 'malam')) {
            list.push(d);
          }
        }
      });
      list.sort((a, b) => (b.createdAt || '').localeCompare(a.createdAt || ''));
      onChange(list);
    },
    err => {
      console.warn('Gagal berlangganan data koreksi dari Firestore:', err);
    }
  );
};

export const saveAdjustmentToCloud = async (
  input: Omit<DataAdjustment, 'id' | 'createdAt'>
): Promise<DataAdjustment> => {
  const id = `${input.date}-${input.shift}-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
  const item: DataAdjustment = {
    ...input,
    id,
    createdAt: new Date().toISOString(),
  };
  // Hapus properti undefined agar Firestore setDoc tidak menolak
  const cleanPayload: Record<string, any> = {};
  Object.entries(item).forEach(([k, v]) => {
    if (v !== undefined) cleanPayload[k] = v;
  });
  await setDoc(doc(db, 'report_settings', `adj_${id}`), cleanPayload);
  return item;
};

export const deleteAdjustmentFromCloud = async (id: string): Promise<void> => {
  await deleteDoc(doc(db, 'report_settings', `adj_${id}`));
};
