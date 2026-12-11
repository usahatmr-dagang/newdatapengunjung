import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Download, Upload, Trash2, Copy, Image as ImageIcon, Mail, CheckCircle, Sliders, RotateCcw, Pencil, Moon, Sun } from 'lucide-react';
import { arrayUnion, collection, deleteDoc, deleteField, doc, onSnapshot, setDoc } from 'firebase/firestore';
import { db } from '../lib/firebase';
import type { DailyRecord } from '../types';
import {
  applyAdjustmentsToMetrics,
  filterMatchingAdjustments,
  formatAdjustmentSummary,
  type DataAdjustment,
} from '../lib/adjustments';
import { DataAdjustmentModal } from './DataAdjustmentModal';

interface LaporanWAProps {
  data: DailyRecord[];
  adjustments?: DataAdjustment[];
}

type Slot = '10:00' | '12:00' | 'penutupan' | 'malam' | 'terkini';

interface Metrics {
  dewasa: number;
  anak: number;
  total: number;
  sepeda: number;
  motor: number;
  mobil: number;
  bus: number;
  tsa: number;
  pps: number;
  jamData: string;
}

interface Photo {
  id: string;
  name: string;
  latin?: string;
  category?: 'nokturnal' | 'reptilia' | 'mamalia' | 'upload';
  src: string;
  wikiTitle?: string;
  builtin?: boolean;
}

const BUILTIN_PHOTOS: Photo[] = [
  { id: 'b-simpanse', name: 'Simpanse Ragunan', latin: 'Pan troglodytes', category: 'mamalia', src: '/chimpanzee_sidebar.png', builtin: true },
  { id: 'b-harimau', name: 'Harimau Sumatera', latin: 'Panthera tigris sumatrae', category: 'mamalia', src: '/harimau.jpg', builtin: true },
  { id: 'b-gajah', name: 'Gajah Sumatera', latin: 'Elephas maximus sumatranus', category: 'mamalia', src: '/gajah.jpg', builtin: true },
  { id: 'b-jerapah', name: 'Jerapah', latin: 'Giraffa camelopardalis', category: 'mamalia', src: '/jerapah.jpg', builtin: true },
];

// 20 Stok Foto Satwa Nokturnal Taman Margasatwa Ragunan (Night at the Ragunan Zoo)
const NOKTURNAL_PHOTOS: Photo[] = [
  { id: 'noc-macan-tutul', name: 'Macan Tutul Jawa', latin: 'Panthera pardus melas', category: 'nokturnal', src: '/nokturnal/macan-tutul-jawa.jpg', builtin: true },
  { id: 'noc-harimau', name: 'Harimau Sumatera (Malam)', latin: 'Panthera tigris sumatrae', category: 'nokturnal', src: '/harimau.jpg', builtin: true },
  { id: 'noc-macan-dahan', name: 'Macan Dahan', latin: 'Neofelis diardi', category: 'nokturnal', src: '/nokturnal/macan-dahan.jpg', builtin: true },
  { id: 'noc-binturong', name: 'Binturong', latin: 'Arctictis binturong', category: 'nokturnal', src: '/nokturnal/binturong.jpg', builtin: true },
  { id: 'noc-kukang', name: 'Kukang Jawa', latin: 'Nycticebus javanicus', category: 'nokturnal', src: '/nokturnal/kukang-jawa.jpg', builtin: true },
  { id: 'noc-landak', name: 'Landak Jawa', latin: 'Hystrix javanica', category: 'nokturnal', src: '/nokturnal/landak-jawa.jpg', builtin: true },
  { id: 'noc-musang-bulan', name: 'Musang Bulan', latin: 'Paguma larvata', category: 'nokturnal', src: '/nokturnal/musang-bulan.jpg', builtin: true },
  { id: 'noc-musang-luwak', name: 'Musang Luwak', latin: 'Paradoxurus hermaphroditus', category: 'nokturnal', src: '/nokturnal/musang-luwak.jpg', builtin: true },
  { id: 'noc-kucing-hutan', name: 'Kucing Hutan (Meong Congkok)', latin: 'Prionailurus bengalensis', category: 'nokturnal', src: '/nokturnal/kucing-hutan.jpg', builtin: true },
  { id: 'noc-kucing-bakau', name: 'Kucing Bakau', latin: 'Prionailurus viverrinus', category: 'nokturnal', src: '/nokturnal/kucing-bakau.jpg', builtin: true },
  { id: 'noc-berang', name: 'Berang-berang Cakar Kecil', latin: 'Aonyx cinereus', category: 'nokturnal', src: '/nokturnal/berang-berang.jpg', builtin: true },
  { id: 'noc-trenggiling', name: 'Trenggiling Sunda', latin: 'Manis javanica', category: 'nokturnal', src: '/nokturnal/trenggiling.jpg', builtin: true },
  { id: 'noc-pygmy-hippo', name: 'Kuda Nil Kerdil (Pygmy Hippo)', latin: 'Choeropsis liberiensis', category: 'nokturnal', src: '/nokturnal/kuda-nil-kerdil.jpg', builtin: true },
  { id: 'noc-tapir', name: 'Tapir Asia', latin: 'Tapirus indicus', category: 'nokturnal', src: '/nokturnal/tapir-asia.jpg', builtin: true },
  { id: 'noc-serak-jawa', name: 'Burung Hantu Serak Jawa', latin: 'Tyto alba', category: 'nokturnal', src: '/nokturnal/burung-hantu-serak.jpg', builtin: true },
  { id: 'noc-ketupa', name: 'Burung Hantu Beluk Ketupa', latin: 'Ketupa ketupu', category: 'nokturnal', src: '/nokturnal/burung-hantu-ketupa.jpg', builtin: true },
  { id: 'noc-celepuk', name: 'Burung Hantu Celepuk', latin: 'Otus lempiji', category: 'nokturnal', src: '/nokturnal/burung-hantu-celepuk.jpg', builtin: true },
  { id: 'noc-beluk-watu', name: 'Burung Hantu Beluk Watu', latin: 'Strix seloputo', category: 'nokturnal', src: '/nokturnal/burung-hantu-watu.jpg', builtin: true },
  { id: 'noc-kalong', name: 'Kalong Kapauk (Kelelawar)', latin: 'Pteropus vampyrus', category: 'nokturnal', src: '/nokturnal/kalong-kapauk.jpg', builtin: true },
  { id: 'noc-kancil', name: 'Kancil / Pelanduk Jawa', latin: 'Tragulus javanicus', category: 'nokturnal', src: '/nokturnal/kancil.jpg', builtin: true },
];

// 28 Satwa dari daftar II. KELAS : REPTILIA Taman Margasatwa Ragunan
const REPTILIA_LIST: { id: string; no: number; name: string; latin: string; wikiTitle: string }[] = [
  { id: 'rep-1', no: 1, name: 'Biawak Salvator', latin: 'Varanus salvator', wikiTitle: 'Varanus_salvator' },
  { id: 'rep-2', no: 2, name: 'Biawak Komodo', latin: 'Varanus komodoensis', wikiTitle: 'Komodo_dragon' },
  { id: 'rep-3', no: 3, name: 'Buaya Air Tawar Irian', latin: 'Crocodylus novaeguineae', wikiTitle: 'New_Guinea_crocodile' },
  { id: 'rep-4', no: 4, name: 'Buaya Muara', latin: 'Crocodylus porosus', wikiTitle: 'Saltwater_crocodile' },
  { id: 'rep-5', no: 5, name: 'Buaya Siam', latin: 'Crocodylus siamensis', wikiTitle: 'Siamese_crocodile' },
  { id: 'rep-6', no: 6, name: 'Buaya Sinyulong', latin: 'Tomistoma schlegelii', wikiTitle: 'False_gharial' },
  { id: 'rep-7', no: 7, name: 'Bulus', latin: 'Trionyx cartilagineus', wikiTitle: 'Asiatic_softshell_turtle' },
  { id: 'rep-8', no: 8, name: 'Cincin Mas', latin: 'Boiga d. dendrophila', wikiTitle: 'Boiga_dendrophila' },
  { id: 'rep-9', no: 9, name: 'Iguana Hijau', latin: 'Iguana iguana', wikiTitle: 'Green_iguana' },
  { id: 'rep-10', no: 10, name: 'Iguana Merah', latin: 'Iguana iguana (Red)', wikiTitle: 'Iguana_iguana' },
  { id: 'rep-11', no: 11, name: 'Kadal Panana', latin: 'Tiliqua gigas', wikiTitle: 'Indonesian_blue-tongued_skink' },
  { id: 'rep-12', no: 12, name: 'Koros', latin: 'Ptyas koros', wikiTitle: 'Ptyas_koros' },
  { id: 'rep-13', no: 13, name: 'Kura-kura Aldabra', latin: 'Aldabrachelys gigantea', wikiTitle: 'Aldabra_giant_tortoise' },
  { id: 'rep-14', no: 14, name: 'Kura-kura Kaki Gajah/Darat', latin: 'Testudo emys', wikiTitle: 'Asian_forest_tortoise' },
  { id: 'rep-15', no: 15, name: 'Kura-kura Kalimantan', latin: 'Orlitia borneensis', wikiTitle: 'Malaysian_giant_turtle' },
  { id: 'rep-16', no: 16, name: 'Kura-kura Leher Panjang', latin: 'Chelodina novaeguineae', wikiTitle: 'New_Guinea_snake-necked_turtle' },
  { id: 'rep-17', no: 17, name: 'Kura-kura Moncong Babi', latin: 'Carettochelys insculpta', wikiTitle: 'Pig-nosed_turtle' },
  { id: 'rep-18', no: 18, name: 'Kura-kura Pipi Merah', latin: 'Pseudemys scripta elegans', wikiTitle: 'Red-eared_slider' },
  { id: 'rep-19', no: 19, name: 'Kura-kura Sawah', latin: 'Cuora amboinensis', wikiTitle: 'Southeast_Asian_box_turtle' },
  { id: 'rep-20', no: 20, name: 'Kura-kura Snaping/Purba', latin: 'Macrochelys temminckii', wikiTitle: 'Alligator_snapping_turtle' },
  { id: 'rep-21', no: 21, name: 'Kura-kura Spinosa', latin: 'Heosemys spinosa', wikiTitle: 'Spiny_turtle' },
  { id: 'rep-22', no: 22, name: 'Kura-kura Sulcata', latin: 'Centrochelys sulcata', wikiTitle: 'African_spurred_tortoise' },
  { id: 'rep-23', no: 23, name: 'Labi-Labi', latin: 'Chitra indica', wikiTitle: 'Indian_narrow-headed_softshell_turtle' },
  { id: 'rep-24', no: 24, name: 'Sanca Kembang', latin: 'Python reticulatus', wikiTitle: 'Reticulated_python' },
  { id: 'rep-25', no: 25, name: 'Sanca Sawah Putih', latin: 'Python molurus albino', wikiTitle: 'Burmese_python' },
  { id: 'rep-26', no: 26, name: 'Sendok Raja (King Cobra)', latin: 'Ophiophagus hannah', wikiTitle: 'King_cobra' },
  { id: 'rep-27', no: 27, name: 'Soa-Soa Amboinensis', latin: 'Hydrosaurus amboinensis', wikiTitle: 'Amboina_sailfin_lizard' },
  { id: 'rep-28', no: 28, name: 'Ular Tikus/Ular Sapi', latin: 'Elaphe radiata', wikiTitle: 'Radiated_ratsnake' },
];

const STORAGE_PHOTOS = 'laporan_wa_photos_v1';
const STORAGE_SELECTED = 'laporan_wa_selected_v1';
const STORAGE_SELECTED_NIGHT = 'laporan_wa_selected_night_v1';
const STORAGE_WIKI_CACHE = 'laporan_wa_reptilia_wiki_v1';
const EMAIL_RECIPIENTS = ['alfaditmr@gmail.com', 'lilopambudi1300@gmail.com'];

const SLOT_CFG: Record<Slot, { cut: string; label: string | null; title: string }> = {
  '10:00': { cut: '10:00', label: '10:00', title: 'Laporan Pukul 10:00 WIB' },
  '12:00': { cut: '12:00', label: '12:00', title: 'Laporan Pukul 12:00 WIB' },
  penutupan: { cut: '16:45', label: '17:00', title: 'Laporan Penutupan (Data 16:45, Tampil 17:00 WIB)' },
  malam: { cut: '22:00', label: '22:00', title: 'Laporan Data Malam (Selasa–Jumat 22:00 / Sabtu 21:00 WIB)' },
  terkini: { cut: '23:59', label: null, title: 'Data Terkini' },
};

const getMalamTargetJam = (dateStr?: string): string => {
  if (!dateStr) return '22:00';
  const d = new Date(dateStr + 'T00:00:00');
  // Sabtu (getDay() === 6) pukul 21:00 WIB, Selasa–Jumat pukul 22:00 WIB
  return d.getDay() === 6 ? '21:00' : '22:00';
};

const HARI = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
const BULAN = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];

const num = (v: any) => Number(v) || 0;

const fromSnapshot = (h: any): Metrics => ({
  dewasa: num(h.dewasa),
  anak: num(h.anak),
  total: num(h.total_pengunjung),
  sepeda: num(h.sepeda),
  motor: num(h.motor),
  mobil: num(h.mobil),
  bus: num(h.bus),
  tsa: num(h.tsa),
  pps: num(h.pps),
  jamData: String(h.jam || ''),
});

const sumMetrics = (a: Metrics, b: Metrics): Metrics => ({
  dewasa: a.dewasa + b.dewasa,
  anak: a.anak + b.anak,
  total: a.total + b.total,
  sepeda: a.sepeda + b.sepeda,
  motor: a.motor + b.motor,
  mobil: a.mobil + b.mobil,
  bus: a.bus + b.bus,
  tsa: a.tsa + b.tsa,
  pps: a.pps + b.pps,
  jamData: b.jamData || a.jamData,
});

const applyAdjToWaMetrics = (
  m: Metrics,
  adjustments: DataAdjustment[],
  date: string,
  shift: 'siang' | 'malam',
  cutoffJam?: string
): Metrics => {
  const adjusted = applyAdjustmentsToMetrics(
    {
      dewasa: m.dewasa,
      anak: m.anak,
      total_pengunjung: m.total,
      sepeda: m.sepeda,
      motor: m.motor,
      mobil: m.mobil,
      bus: m.bus,
      tsa: m.tsa,
      pps: m.pps,
    },
    adjustments,
    date,
    shift,
    cutoffJam
  );
  return {
    dewasa: adjusted.dewasa,
    anak: adjusted.anak,
    total: adjusted.total_pengunjung,
    sepeda: adjusted.sepeda,
    motor: adjusted.motor,
    mobil: adjusted.mobil,
    bus: adjusted.bus,
    tsa: adjusted.tsa,
    pps: adjusted.pps,
    jamData: m.jamData,
  };
};

const getMetrics = (
  record: DailyRecord | undefined,
  slot: Slot,
  adjustments: DataAdjustment[] = []
): Metrics | null => {
  if (!record) return null;
  const cut = SLOT_CFG[slot].cut;
  const siangHist: any[] = (record.siang?.history || []).slice().sort((a: any, b: any) => String(a.jam).localeCompare(String(b.jam)));
  const malamHist: any[] = (record.malam?.history || []).slice().sort((a: any, b: any) => String(a.jam).localeCompare(String(b.jam)));

  const siangRekap = record.siang?.rekap as any;
  const malamRekap = record.malam?.rekap as any;

  if (slot === 'terkini') {
    const sRaw: Metrics | null = siangRekap
      ? fromSnapshot({ ...siangRekap, total_pengunjung: siangRekap.total_pengunjung, jam: String(siangRekap.jam_str || '').slice(0, 5) })
      : null;
    const mRaw: Metrics | null = malamRekap
      ? fromSnapshot({ ...malamRekap, total_pengunjung: malamRekap.total_pengunjung, jam: String(malamRekap.jam_str || '').slice(0, 5) })
      : null;
    const s = sRaw ? applyAdjToWaMetrics(sRaw, adjustments, record.date, 'siang') : null;
    const m = mRaw ? applyAdjToWaMetrics(mRaw, adjustments, record.date, 'malam') : null;
    if (s && m) return sumMetrics(s, m);
    return s || m;
  }

  if (slot === 'penutupan') {
    const candidates1645 = siangHist.filter(h => String(h.jam) <= '16:45');
    if (candidates1645.length > 0) {
      return applyAdjToWaMetrics(fromSnapshot(candidates1645[candidates1645.length - 1]), adjustments, record.date, 'siang', '16:45');
    }
    if (siangRekap) {
      return applyAdjToWaMetrics(fromSnapshot({ ...siangRekap, jam: String(siangRekap.jam_str || '16:45').slice(0, 5) }), adjustments, record.date, 'siang', '16:45');
    }
  }

  if (slot === 'malam') {
    if (!record.malam) return null;
    const targetMalamJam = getMalamTargetJam(record.date);
    const candidatesMalam = malamHist.filter(h => String(h.jam) <= targetMalamJam);
    let baseMalam: Metrics | null = null;
    if (candidatesMalam.length > 0) {
      const snapM = fromSnapshot(candidatesMalam[candidatesMalam.length - 1]);
      // Jika target 22:00 dan rekap malam akhir lebih tinggi/sama, gunakan nilai tertinggi
      if (targetMalamJam === '22:00' && malamRekap && num(malamRekap.total_pengunjung) >= snapM.total) {
        baseMalam = fromSnapshot({ ...malamRekap, jam: targetMalamJam });
      } else {
        baseMalam = { ...snapM, jamData: targetMalamJam };
      }
    } else if (malamRekap) {
      baseMalam = fromSnapshot({ ...malamRekap, jam: targetMalamJam });
    }
    return baseMalam ? applyAdjToWaMetrics(baseMalam, adjustments, record.date, 'malam', targetMalamJam) : null;
  }

  const candidates = siangHist.filter(h => String(h.jam) <= cut);
  if (candidates.length > 0) {
    return applyAdjToWaMetrics(fromSnapshot(candidates[candidates.length - 1]), adjustments, record.date, 'siang', cut);
  }

  if (siangRekap && String(siangRekap.jam_str || '').slice(0, 5) <= cut) {
    return applyAdjToWaMetrics(fromSnapshot({ ...siangRekap, jam: String(siangRekap.jam_str || '').slice(0, 5) }), adjustments, record.date, 'siang', cut);
  }
  if (candidates.length === 0 && malamHist.length > 0 && cut >= '16:30') {
    return applyAdjToWaMetrics(fromSnapshot(malamHist[malamHist.length - 1]), adjustments, record.date, 'malam', cut);
  }
  return null;
};

const fmt = (n: number) => new Intl.NumberFormat('en-US').format(n || 0);

const loadImage = (src: string): Promise<HTMLImageElement> =>
  new Promise((resolve, reject) => {
    const img = new window.Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('Gagal memuat gambar'));
    img.src = src;
  });

const roundRect = (ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) => {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
};

const drawPill = (
  ctx: CanvasRenderingContext2D,
  cx: number,
  y: number,
  w: number,
  h: number,
  color: string,
  text: string,
  fontSize = 28
) => {
  const x = cx - w / 2;
  ctx.beginPath();
  ctx.moveTo(x + 14, y);
  ctx.lineTo(x + w - 14, y);
  ctx.lineTo(x + w, y + h / 2);
  ctx.lineTo(x + w - 14, y + h);
  ctx.lineTo(x + 14, y + h);
  ctx.lineTo(x, y + h / 2);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.fillStyle = '#ffffff';
  ctx.font = `800 ${fontSize}px Outfit, Arial, sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, cx, y + h / 2 + 1);
};

const drawEmoji = (ctx: CanvasRenderingContext2D, emoji: string, cx: number, cy: number, size: number) => {
  ctx.font = `${size}px "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = '#000';
  ctx.fillText(emoji, cx, cy);
};

const drawLabel = (ctx: CanvasRenderingContext2D, text: string, cx: number, y: number, color = '#4a3a22') => {
  ctx.font = '800 25px Outfit, Arial, sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = color;
  ctx.fillText(text, cx, y);
};

export const LaporanWA: React.FC<LaporanWAProps> = ({ data, adjustments = [] }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const [selectedDate, setSelectedDate] = useState<string>(data[0]?.date || '');
  const [slot, setSlot] = useState<Slot>('12:00');
  const [themeMode, setThemeMode] = useState<'auto' | 'dark' | 'light'>('auto');
  const [showAdjustModal, setShowAdjustModal] = useState<boolean>(false);
  const [uploaded, setUploaded] = useState<Photo[]>([]);
  const [reptiliaPhotos, setReptiliaPhotos] = useState<Photo[]>([]);
  const [galleryTab, setGalleryTab] = useState<'all' | 'nokturnal' | 'reptilia' | 'mamalia'>('all');
  const [selectedPhotoId, setSelectedPhotoId] = useState<string>('b-simpanse');
  const [selectedNightPhotoId, setSelectedNightPhotoId] = useState<string>('noc-macan-tutul');
  const [weather, setWeather] = useState<{ temp: number; desc: string; icon: string } | null>(null);
  const [message, setMessage] = useState<string>('');
  const [syncingCloud, setSyncingCloud] = useState<boolean>(false);

  // Pengaturan posisi satwa di sebelah kanan agar tidak pernah terpotong
  const [photoOffsetX, setPhotoOffsetX] = useState<number>(0);
  const [photoOffsetY, setPhotoOffsetY] = useState<number>(0);
  const [photoZoom, setPhotoZoom] = useState<number>(1.0);
  const [photoFitMode, setPhotoFitMode] = useState<'contain_right' | 'cover_right'>('contain_right');

  // Ambil gambar satwa Kelas Reptilia dari Wikipedia REST API secara otomatis
  useEffect(() => {
    let active = true;
    const loadReptiliaFromWiki = async () => {
      let cachedMap: Record<string, string> = {};
      try {
        const rawCache = localStorage.getItem(STORAGE_WIKI_CACHE);
        if (rawCache) cachedMap = JSON.parse(rawCache);
      } catch {
        /* abaikan */
      }

      // Set daftar awal dari cache yang sudah ada
      const initialList: Photo[] = REPTILIA_LIST.map(item => ({
        id: item.id,
        name: `${item.no}. ${item.name}`,
        latin: item.latin,
        category: 'reptilia' as const,
        src: cachedMap[item.id] || '',
        wikiTitle: item.wikiTitle,
        builtin: true,
      }));
      if (active) setReptiliaPhotos(initialList.filter(p => !!p.src));

      // Fetch yang belum ada di cache secara paralel
      const missing = REPTILIA_LIST.filter(item => !cachedMap[item.id]);
      if (missing.length > 0) {
        await Promise.all(
          missing.map(async item => {
            try {
              const res = await fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(item.wikiTitle)}`);
              if (!res.ok) return;
              const d = await res.json();
              const thumbUrl: string = d?.thumbnail?.source || d?.originalimage?.source || '';
              if (thumbUrl) {
                // Ubah ukuran thumbnail Wikipedia ke 960px agar tajam namun cepat dimuat
                const highRes = thumbUrl.replace(/\/\d+px-/, '/960px-');
                cachedMap[item.id] = highRes;
              }
            } catch {
              /* abaikan jika gagal */
            }
          })
        );
        try {
          localStorage.setItem(STORAGE_WIKI_CACHE, JSON.stringify(cachedMap));
        } catch {
          /* abaikan */
        }
      }

      if (active) {
        const loaded: Photo[] = REPTILIA_LIST.map(item => ({
          id: item.id,
          name: `${item.no}. ${item.name}`,
          latin: item.latin,
          category: 'reptilia' as const,
          src: cachedMap[item.id] || '',
          wikiTitle: item.wikiTitle,
          builtin: true,
        })).filter(p => !!p.src);
        setReptiliaPhotos(loaded);
      }
    };

    loadReptiliaFromWiki();
    return () => {
      active = false;
    };
  }, []);

  // Kompresi gambar ke JPEG Base64 yang tajam namun dijamin aman di bawah batas 1 MB per dokumen Firestore
  const compressImageToDataUrl = (img: HTMLImageElement, maxDim = 960): string => {
    const scale = Math.min(1, maxDim / img.width, maxDim / img.height);
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(img.width * scale));
    c.height = Math.max(1, Math.round(img.height * scale));
    c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height);
    let quality = 0.80;
    let dataUrl = c.toDataURL('image/jpeg', quality);
    while (dataUrl.length > 550000 && quality > 0.45) {
      quality -= 0.12;
      dataUrl = c.toDataURL('image/jpeg', quality);
    }
    return dataUrl;
  };

  // Sinkronisasi real-time multi-device dari koleksi Firestore 'report_settings'
  // Setiap foto upload disimpan sebagai dokumen terpisah 'report_settings/photo_<id>' agar tidak pernah terkena batas 1 MB dokumen tunggal
  useEffect(() => {
    let localCachePhotos: Photo[] = [];
    try {
      const raw = localStorage.getItem(STORAGE_PHOTOS);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) localCachePhotos = parsed;
      }
      const sel = localStorage.getItem(STORAGE_SELECTED);
      if (sel) setSelectedPhotoId(sel);
      const selNight = localStorage.getItem(STORAGE_SELECTED_NIGHT);
      if (selNight) setSelectedNightPhotoId(selNight);
    } catch {
      /* abaikan */
    }

    const migratedIds = new Set<string>();

    const unsubscribe = onSnapshot(
      collection(db, 'report_settings'),
      async colSnap => {
        const cloudPhotosMap = new Map<string, Photo & { created_at?: string }>();
        const cfgDoc = colSnap.docs.find(d => d.id === 'config');
        const cfgData: Record<string, any> | null = cfgDoc ? (cfgDoc.data() as Record<string, any>) : null;

        colSnap.forEach(docSnap => {
          if (docSnap.id.startsWith('photo_')) {
            const p = docSnap.data() as Photo & { created_at?: string };
            if (p && p.id && p.src) {
              cloudPhotosMap.set(p.id, {
                id: p.id,
                name: p.name || 'Satwa Ragunan',
                latin: p.latin,
                category: 'upload',
                src: p.src,
                created_at: p.created_at,
              });
            }
          }
        });

        const deletedIds = new Set<string>(
          Array.isArray(cfgData?.deleted_photo_ids) ? cfgData!.deleted_photo_ids : []
        );

        // 1. Migrasi otomatis foto legacy dari field config.uploaded_photos ke dokumen photo_<id> terpisah
        if (cfgData && Array.isArray(cfgData.uploaded_photos) && cfgData.uploaded_photos.length > 0) {
          for (const leg of cfgData.uploaded_photos as Photo[]) {
            if (leg && leg.id && leg.src && !deletedIds.has(leg.id)) {
              if (!cloudPhotosMap.has(leg.id)) {
                cloudPhotosMap.set(leg.id, { ...leg, category: 'upload' });
              }
              if (!migratedIds.has(leg.id)) {
                migratedIds.add(leg.id);
                try {
                  await setDoc(doc(db, 'report_settings', `photo_${leg.id}`), {
                    id: leg.id,
                    name: leg.name || 'Satwa Ragunan',
                    category: 'upload',
                    src: leg.src,
                    created_at: new Date().toISOString(),
                  });
                } catch {
                  /* abaikan jika gagal migrasi */
                }
              }
            }
          }
          // Bersihkan array uploaded_photos dari dokumen config agar ukuran config tetap ringan
          try {
            await setDoc(doc(db, 'report_settings', 'config'), { uploaded_photos: deleteField() }, { merge: true });
          } catch {
            /* abaikan */
          }
        }

        // 2. Jika di browser perangkat ini ada foto di localStorage yang belum tersimpan ke Cloud (misal akibat limit 1 MB sebelumnya),
        // otomatis unggah ke dokumen report_settings/photo_<id> agar langsung muncul di semua perangkat lain
        for (const locPhoto of localCachePhotos) {
          if (locPhoto && locPhoto.id && locPhoto.src && !deletedIds.has(locPhoto.id) && !cloudPhotosMap.has(locPhoto.id)) {
            cloudPhotosMap.set(locPhoto.id, { ...locPhoto, category: 'upload' });
            if (!migratedIds.has(locPhoto.id)) {
              migratedIds.add(locPhoto.id);
              try {
                let safeSrc = locPhoto.src;
                if (safeSrc.length > 550000) {
                  const img = await loadImage(safeSrc);
                  safeSrc = compressImageToDataUrl(img, 960);
                }
                await setDoc(doc(db, 'report_settings', `photo_${locPhoto.id}`), {
                  id: locPhoto.id,
                  name: locPhoto.name || 'Satwa Ragunan',
                  category: 'upload',
                  src: safeSrc,
                  created_at: new Date().toISOString(),
                });
              } catch {
                /* abaikan */
              }
            }
          }
        }

        const mergedList: Photo[] = Array.from(cloudPhotosMap.values())
          .filter(p => !deletedIds.has(p.id))
          .sort((a, b) => String(a.id).localeCompare(String(b.id)))
          .map(({ id, name, latin, src }) => ({ id, name, latin, category: 'upload', src }));

        setUploaded(mergedList);
        localCachePhotos = mergedList;
        try {
          localStorage.setItem(STORAGE_PHOTOS, JSON.stringify(mergedList));
        } catch {
          /* abaikan jika kuota localStorage browser penuh, karena data utama sudah aman di Cloud Firestore */
        }

        if (cfgData) {
          if (cfgData.selected_photo_id) {
            setSelectedPhotoId(cfgData.selected_photo_id);
            try {
              localStorage.setItem(STORAGE_SELECTED, cfgData.selected_photo_id);
            } catch {
              /* abaikan */
            }
          }
          if (cfgData.selected_night_photo_id) {
            setSelectedNightPhotoId(cfgData.selected_night_photo_id);
            try {
              localStorage.setItem(STORAGE_SELECTED_NIGHT, cfgData.selected_night_photo_id);
            } catch {
              /* abaikan */
            }
          }
          if (cfgData.report_theme === 'auto' || cfgData.report_theme === 'dark' || cfgData.report_theme === 'light') {
            setThemeMode(cfgData.report_theme);
          }
          if (typeof cfgData.photo_offset_x === 'number') setPhotoOffsetX(cfgData.photo_offset_x);
          if (typeof cfgData.photo_offset_y === 'number') setPhotoOffsetY(cfgData.photo_offset_y);
          if (typeof cfgData.photo_zoom === 'number') setPhotoZoom(cfgData.photo_zoom);
          if (cfgData.photo_fit_mode === 'contain_right' || cfgData.photo_fit_mode === 'cover_right') {
            setPhotoFitMode(cfgData.photo_fit_mode);
          }
        }
      },
      () => {
        /* fallback ke localStorage jika sedang offline */
      }
    );

    return () => unsubscribe();
  }, []);

  const allPhotos = useMemo(
    () => [...NOKTURNAL_PHOTOS, ...BUILTIN_PHOTOS, ...reptiliaPhotos, ...uploaded],
    [reptiliaPhotos, uploaded]
  );
  const isNightModeSlot = slot === 'malam';
  const isDarkTheme = themeMode === 'dark' || (themeMode === 'auto' && isNightModeSlot);
  const activePhotoId = isNightModeSlot ? selectedNightPhotoId : selectedPhotoId;
  const selectedDayPhoto = allPhotos.find(p => p.id === selectedPhotoId) || BUILTIN_PHOTOS[0];
  const selectedNightPhoto = allPhotos.find(p => p.id === selectedNightPhotoId) || NOKTURNAL_PHOTOS[0];
  const selectedPhoto = isNightModeSlot ? selectedNightPhoto : selectedDayPhoto;

  // Konversi gambar satwa yang dipilih ke Base64 Data URL agar bot GitHub Actions bisa langsung menggunakannya tanpa masalah CORS
  const toBase64DataUrl = async (srcUrl: string): Promise<string> => {
    if (!srcUrl || srcUrl.startsWith('/')) return srcUrl;
    if (srcUrl.startsWith('data:image/') && srcUrl.length <= 550000) return srcUrl;
    try {
      const img = await loadImage(srcUrl);
      return compressImageToDataUrl(img, 960);
    } catch {
      return srcUrl;
    }
  };

  const syncSettingsToCloud = async (
    nextPhotos: Photo[],
    nextSelectedId: string,
    opts?: {
      offsetX?: number;
      offsetY?: number;
      zoom?: number;
      fitMode?: 'contain_right' | 'cover_right';
      nightPhotoId?: string;
      reportTheme?: 'auto' | 'dark' | 'light';
    }
  ) => {
    try {
      setSyncingCloud(true);
      const all = [...NOKTURNAL_PHOTOS, ...BUILTIN_PHOTOS, ...reptiliaPhotos, ...nextPhotos];
      const activeDay = all.find(p => p.id === nextSelectedId) || BUILTIN_PHOTOS[0];
      const targetNightId = opts?.nightPhotoId ?? selectedNightPhotoId;
      const activeNight = all.find(p => p.id === targetNightId) || NOKTURNAL_PHOTOS[0];
      const portableSrc = await toBase64DataUrl(activeDay?.src || '/chimpanzee_sidebar.png');
      const portableNightSrc = await toBase64DataUrl(activeNight?.src || '/nokturnal/macan-tutul-jawa.jpg');
      await setDoc(doc(db, 'report_settings', 'config'), {
        selected_photo_id: nextSelectedId,
        selected_photo_name: activeDay?.name || 'Simpanse Ragunan',
        selected_photo_src: portableSrc,
        selected_night_photo_id: targetNightId,
        selected_night_photo_name: activeNight?.name || 'Macan Tutul Jawa',
        selected_night_photo_src: portableNightSrc,
        report_theme: opts?.reportTheme ?? themeMode,
        photo_offset_x: opts?.offsetX ?? photoOffsetX,
        photo_offset_y: opts?.offsetY ?? photoOffsetY,
        photo_zoom: opts?.zoom ?? photoZoom,
        photo_fit_mode: opts?.fitMode ?? photoFitMode,
        uploaded_photos: deleteField(),
        email_recipients: EMAIL_RECIPIENTS,
        updated_at: new Date().toISOString(),
      }, { merge: true });
    } catch {
      /* tetap jalan dengan localStorage */
    } finally {
      setSyncingCloud(false);
    }
  };

  useEffect(() => {
    if (!selectedDate && data[0]?.date) setSelectedDate(data[0].date);
  }, [data, selectedDate]);

  // Cuaca Ragunan
  useEffect(() => {
    const fetchWeather = async () => {
      try {
        const res = await fetch('https://api.open-meteo.com/v1/forecast?latitude=-6.3122&longitude=106.8206&current_weather=true');
        const d = await res.json();
        if (d.current_weather) {
          const c = d.current_weather.weathercode;
          let desc = 'Sunny / Cerah';
          let icon = '☀️';
          if (c >= 1 && c <= 3) { desc = 'Cloudy / Berawan'; icon = '⛅'; }
          else if (c >= 45 && c <= 48) { desc = 'Fog / Kabut'; icon = '🌫️'; }
          else if (c >= 51 && c <= 67) { desc = 'Light Rain / Hujan Ringan'; icon = '🌦️'; }
          else if (c >= 80 && c <= 82) { desc = 'Heavy Rain / Hujan Deras'; icon = '🌧️'; }
          else if (c >= 95) { desc = 'Thunderstorm / Badai Petir'; icon = '⛈️'; }
          setWeather({ temp: Math.round(d.current_weather.temperature), desc, icon });
        }
      } catch {
        setWeather(null);
      }
    };
    fetchWeather();
  }, []);

  const record = useMemo(() => data.find(r => r.date === selectedDate), [data, selectedDate]);
  const metrics = useMemo(() => getMetrics(record, slot, adjustments), [record, slot, adjustments]);
  const slotAdjustments = useMemo(() => {
    if (!selectedDate) return [];
    if (slot === 'malam') {
      return filterMatchingAdjustments(adjustments, selectedDate, 'malam', getMalamTargetJam(selectedDate));
    }
    if (slot === 'terkini') {
      return adjustments.filter(a => a.date === selectedDate);
    }
    return filterMatchingAdjustments(adjustments, selectedDate, 'siang', SLOT_CFG[slot].cut);
  }, [adjustments, selectedDate, slot]);

  const titleLine = useMemo(() => {
    if (!selectedDate) return '';
    const d = new Date(selectedDate + 'T00:00:00');
    const cfg = SLOT_CFG[slot];
    const jam = slot === 'malam'
      ? getMalamTargetJam(selectedDate)
      : (cfg.label || (metrics?.jamData ? metrics.jamData : '--:--'));
    return `${HARI[d.getDay()]}, ${String(d.getDate()).padStart(2, '0')} ${BULAN[d.getMonth()]} ${d.getFullYear()} pukul ${jam} WIB`;
  }, [selectedDate, slot, metrics]);

  // Gambar infografis ke canvas
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    let cancelled = false;

    const W = 1000;
    const H = 600;
    canvas.width = W;
    canvas.height = H;

    const render = async () => {
      // 1. Latar dasar: Tema Dark / Malam (biru malam elegan) atau Tema Siang (krem hangat)
      if (isDarkTheme) {
        const bgGrad = ctx.createLinearGradient(0, 0, W, H);
        bgGrad.addColorStop(0, '#070d1d');
        bgGrad.addColorStop(0.5, '#0c1631');
        bgGrad.addColorStop(1, '#111f3f');
        ctx.fillStyle = bgGrad;
        ctx.fillRect(0, 0, W, H);
      } else {
        ctx.fillStyle = '#efebde';
        ctx.fillRect(0, 0, W, H);
      }

      // 2. Gambar Satwa khusus di area SEBELAH KANAN (x: 470..1000) agar satwa utuh dan TIDAK TERPOTONG
      if (selectedPhoto) {
        try {
          const img = await loadImage(selectedPhoto.src);
          if (cancelled) return;

          const rightZoneX = 470;
          const rightZoneW = W - rightZoneX; // 530px
          const rightZoneH = H;              // 600px

          // Latar blur/ambient lembut di belakang area kanan agar tidak pernah ada ruang kosong meski foto lanskap lebar
          ctx.save();
          const bgScale = Math.max(rightZoneW / img.width, rightZoneH / img.height) * 1.15;
          const bgW = img.width * bgScale;
          const bgH = img.height * bgScale;
          const bgX = rightZoneX + (rightZoneW - bgW) / 2;
          const bgY = (rightZoneH - bgH) / 2;
          ctx.filter = isDarkTheme ? 'blur(18px) brightness(0.62)' : 'blur(18px) brightness(0.92)';
          ctx.drawImage(img, bgX, bgY, bgW, bgH);
          ctx.restore();

          // Gambar satwa utama ditempatkan di sebelah kanan (pusat di x ~ 745)
          ctx.save();
          let baseScale: number;
          if (photoFitMode === 'contain_right') {
            // Mode anti-terpotong: pastikan tinggi/lebar utama satwa muat penuh di sisi kanan
            baseScale = Math.min(rightZoneW / img.width, rightZoneH / img.height);
            // Jika gambar lanskap sangat melebar, beri sedikit ekstra tinggi agar proporsional di kanan
            if (img.width / img.height > 1.25) {
              baseScale = Math.min((rightZoneW * 1.18) / img.width, rightZoneH / img.height);
            } else {
              baseScale = Math.max(baseScale, Math.min(rightZoneW / img.width, rightZoneH / img.height) * 1.04);
            }
          } else {
            baseScale = Math.max(rightZoneW / img.width, rightZoneH / img.height);
          }

          const finalScale = baseScale * photoZoom;
          const dw = img.width * finalScale;
          const dh = img.height * finalScale;

          // Posisikan tengah foto tepat di area kanan (x = 745) + offset manual pengguna
          const rightCenterX = rightZoneX + rightZoneW / 2 + 10; // ~745
          let dx = rightCenterX - dw / 2 + photoOffsetX;
          // Jika lebar gambar menutup sisi kanan, jaga agar tepi kanan tidak kosong
          if (dx + dw < W && dw >= rightZoneW) {
            dx = W - dw + photoOffsetX;
          }
          const dy = (H - dh) / 2 + photoOffsetY;

          ctx.drawImage(img, dx, dy, dw, dh);
          ctx.restore();
        } catch {
          /* tetap pakai latar dasar */
        }
      }

      // 3. Gradien halus HANYA di sisi kiri s/d tengah (x: 0..570) agar satwa di kanan (x: 570..1000) 100% JERNIH & TIDAK TERTUTUP
      const grad = ctx.createLinearGradient(0, 0, W, 0);
      if (isDarkTheme) {
        grad.addColorStop(0, 'rgba(8,14,31,1)');
        grad.addColorStop(0.45, 'rgba(11,20,42,0.98)');
        grad.addColorStop(0.51, 'rgba(11,20,42,0.78)');
        grad.addColorStop(0.58, 'rgba(11,20,42,0)');
      } else {
        grad.addColorStop(0, 'rgba(239,235,222,1)');
        grad.addColorStop(0.45, 'rgba(239,235,222,0.98)');
        grad.addColorStop(0.51, 'rgba(239,235,222,0.72)');
        grad.addColorStop(0.57, 'rgba(239,235,222,0)');
      }
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, H);

      // Aksen langit malam (bintang lembut & pendar cahaya bulan) khusus Tema Dark / Malam
      if (isDarkTheme) {
        ctx.save();
        const moonGlow = ctx.createRadialGradient(260, 75, 10, 260, 75, 290);
        moonGlow.addColorStop(0, 'rgba(56, 189, 248, 0.12)');
        moonGlow.addColorStop(0.55, 'rgba(250, 204, 21, 0.05)');
        moonGlow.addColorStop(1, 'rgba(8, 14, 31, 0)');
        ctx.fillStyle = moonGlow;
        ctx.fillRect(0, 0, 560, 360);

        const stars: [number, number, number, number][] = [
          [24, 34, 1.4, 0.45], [154, 20, 1.2, 0.5], [312, 16, 1.5, 0.4], [430, 22, 1.1, 0.35],
          [515, 28, 1.6, 0.55], [22, 148, 1.2, 0.35], [168, 134, 1.3, 0.4], [295, 142, 1.1, 0.3],
          [488, 138, 1.4, 0.45], [34, 292, 1.3, 0.3], [492, 298, 1.2, 0.35], [28, 438, 1.1, 0.3],
          [462, 512, 1.4, 0.4], [388, 16, 1.0, 0.35], [218, 12, 1.3, 0.45],
        ];
        for (const [sx, sy, sr, sa] of stars) {
          ctx.beginPath();
          ctx.arc(sx, sy, sr, 0, Math.PI * 2);
          ctx.fillStyle = `rgba(254, 243, 199, ${sa})`;
          ctx.fill();
        }
        ctx.restore();
      }

      // 4. Panji biru-emas + Logo DKI (kiri atas)
      ctx.fillStyle = '#f5b400';
      ctx.beginPath();
      ctx.moveTo(42, 0);
      ctx.lineTo(138, 0);
      ctx.lineTo(138, 110);
      ctx.lineTo(90, 132);
      ctx.lineTo(42, 110);
      ctx.closePath();
      ctx.fill();

      ctx.fillStyle = isDarkTheme ? '#0f172a' : '#1e293b';
      ctx.beginPath();
      ctx.moveTo(47, 0);
      ctx.lineTo(133, 0);
      ctx.lineTo(133, 105);
      ctx.lineTo(90, 125);
      ctx.lineTo(47, 105);
      ctx.closePath();
      ctx.fill();

      try {
        const logoDki = await loadImage('/logo-dki.png');
        if (cancelled) return;
        const lh = 76;
        const lw = (logoDki.width / logoDki.height) * lh;
        ctx.drawImage(logoDki, 90 - lw / 2, 18, lw, lh);
      } catch {
        drawEmoji(ctx, '🏛️', 90, 58, 40);
      }

      // 5. Judul DATA PENGUNJUNG (khusus Laporan Data Malam: DATA PENGUNJUNG RAGUNAN MALAM)
      const isMalamSlot = slot === 'malam';
      const headingText = isMalamSlot ? 'DATA PENGUNJUNG RAGUNAN MALAM' : 'DATA PENGUNJUNG';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'alphabetic';
      let headingSize = isMalamSlot ? 22 : 33;
      ctx.font = `900 ${headingSize}px Outfit, Arial, sans-serif`;
      if (isMalamSlot) {
        while (ctx.measureText(headingText).width > (isDarkTheme ? 356 : 382) && headingSize > 15.5) {
          headingSize -= 0.5;
          ctx.font = `900 ${headingSize}px Outfit, Arial, sans-serif`;
        }
      }
      ctx.save();
      if (isDarkTheme) {
        ctx.shadowColor = 'rgba(74, 222, 128, 0.35)';
        ctx.shadowBlur = 10;
        ctx.lineWidth = isMalamSlot ? 5 : 6;
        ctx.strokeStyle = '#071124';
        ctx.strokeText(headingText, 172, 56);
        ctx.fillStyle = '#4ade80';
        ctx.fillText(headingText, 172, 56);
        // Ikon bulan sabit kecil di ujung kanan judul
        const titleW = ctx.measureText(headingText).width;
        ctx.shadowBlur = 0;
        drawEmoji(ctx, '🌙', Math.min(542, 172 + titleW + 16), 47, 21);
      } else {
        ctx.lineWidth = isMalamSlot ? 5.5 : 7;
        ctx.strokeStyle = '#ffffff';
        ctx.strokeText(headingText, 172, 56);
        ctx.fillStyle = '#3b8728';
        ctx.fillText(headingText, 172, 56);
      }
      ctx.restore();

      // 6. Badge tanggal (oranye/emas dengan garis putus-putus, ukuran kompak di sisi kiri)
      roundRect(ctx, 172, 72, 376, 40, 8);
      if (isDarkTheme) {
        const badgeGrad = ctx.createLinearGradient(172, 72, 548, 112);
        badgeGrad.addColorStop(0, '#d97706');
        badgeGrad.addColorStop(1, '#f59e0b');
        ctx.fillStyle = badgeGrad;
      } else {
        ctx.fillStyle = '#f7931e';
      }
      ctx.fill();
      ctx.setLineDash([6, 4]);
      ctx.lineWidth = 2.2;
      ctx.strokeStyle = isDarkTheme ? '#fde68a' : '#4a3520';
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#ffffff';
      ctx.font = '700 16.5px Outfit, Arial, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(titleLine || '-', 360, 93);

      const m = metrics;
      const labelColor = isDarkTheme ? '#f1f5f9' : '#4a3a22';

      // 7. Dewasa & Anak
      drawEmoji(ctx, '🐅', 96, 182, 68);
      drawLabel(ctx, 'Dewasa', 96, 238, labelColor);
      drawPill(ctx, 96, 258, 118, 36, isDarkTheme ? '#9333ea' : '#883997', fmt(m?.dewasa || 0), 26);

      drawEmoji(ctx, '🐯', 228, 182, 68);
      drawLabel(ctx, 'Anak', 228, 238, labelColor);
      drawPill(ctx, 228, 258, 110, 36, isDarkTheme ? '#9333ea' : '#883997', fmt(m?.anak || 0), 26);

      // 8. TOTAL (dikompakkan di area kiri x: 305..495 agar tidak menyentuh satwa di kanan)
      roundRect(ctx, 338, 164, 130, 36, 4);
      ctx.fillStyle = isDarkTheme ? '#b45309' : '#754c24';
      ctx.fill();
      ctx.fillStyle = '#ffffff';
      ctx.font = '900 28px Outfit, Arial, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('TOTAL', 403, 183);

      ctx.save();
      if (isDarkTheme) {
        ctx.shadowColor = 'rgba(132, 204, 22, 0.32)';
        ctx.shadowBlur = 14;
      }
      roundRect(ctx, 306, 200, 194, 58, 4);
      ctx.fillStyle = isDarkTheme ? '#65a30d' : '#7ab81d';
      ctx.fill();
      ctx.restore();
      ctx.fillStyle = '#ffffff';
      ctx.font = '900 46px Outfit, Arial, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(fmt(m?.total || 0), 403, 231);

      // 9. Kendaraan (Sepeda, Motor, Mobil, Bus di x: 88..454)
      drawEmoji(ctx, '🚲', 88, 334, 54);
      drawLabel(ctx, 'Sepeda', 88, 388, labelColor);
      drawPill(ctx, 88, 406, 98, 34, isDarkTheme ? '#dc2626' : '#c9403e', fmt(m?.sepeda || 0), 24);

      drawEmoji(ctx, '🏍️', 208, 334, 54);
      drawLabel(ctx, 'Motor', 208, 388, labelColor);
      drawPill(ctx, 208, 406, 108, 34, isDarkTheme ? '#ea580c' : '#ec654f', fmt(m?.motor || 0), 24);

      drawEmoji(ctx, '🚗', 330, 334, 54);
      drawLabel(ctx, 'Mobil', 330, 388, labelColor);
      drawPill(ctx, 330, 406, 108, 34, isDarkTheme ? '#d97706' : '#f2b622', fmt(m?.mobil || 0), 24);

      drawEmoji(ctx, '🚌', 448, 334, 54);
      drawLabel(ctx, 'Bus', 448, 388, labelColor);
      drawPill(ctx, 448, 406, 96, 34, isDarkTheme ? '#65a30d' : '#8cc63f', fmt(m?.bus || 0), 24);

      // 10. Garis bergelombang putus-putus hijau
      ctx.save();
      ctx.setLineDash([4, 4]);
      ctx.lineWidth = 2;
      ctx.strokeStyle = isDarkTheme ? '#4ade80' : '#8cc63f';
      ctx.beginPath();
      for (let x = 36; x <= 465; x += 4) {
        const y = 464 + Math.sin((x - 36) / 8) * 2.5;
        if (x === 36) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
      ctx.restore();

      // 11. TSA & PPS
      roundRect(ctx, 74, 480, 140, 34, 17);
      ctx.fillStyle = isDarkTheme ? '#d97706' : '#f5a028';
      ctx.fill();
      drawEmoji(ctx, '🐊', 94, 497, 19);
      ctx.fillStyle = '#ffffff';
      ctx.font = '800 20px Outfit, Arial, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(fmt(m?.tsa || 0), 144, 498);
      ctx.beginPath();
      ctx.arc(196, 497, 13, 0, Math.PI * 2);
      ctx.fillStyle = '#ffffff';
      ctx.fill();
      ctx.fillStyle = '#4a3a22';
      ctx.font = '900 10px Outfit, Arial, sans-serif';
      ctx.fillText('TSA', 196, 498);

      roundRect(ctx, 260, 480, 140, 34, 17);
      ctx.fillStyle = isDarkTheme ? '#d97706' : '#f5a028';
      ctx.fill();
      ctx.beginPath();
      ctx.arc(278, 497, 13, 0, Math.PI * 2);
      ctx.fillStyle = '#ffffff';
      ctx.fill();
      ctx.fillStyle = '#4a3a22';
      ctx.font = '900 10px Outfit, Arial, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('PPS', 278, 498);
      ctx.fillStyle = '#ffffff';
      ctx.font = '800 20px Outfit, Arial, sans-serif';
      ctx.fillText(fmt(m?.pps || 0), 330, 498);
      drawEmoji(ctx, '🦍', 380, 497, 19);

      // 12. Kotak Keterangan Cuaca (Dirapikan: lebar dinamis mengikuti panjang teks, ikon & teks rata tengah sempurna)
      const weatherStr = weather ? `${weather.temp}° C - ${weather.desc}` : '29° C - Cloudy / Berawan';
      ctx.font = '800 16px Outfit, Arial, sans-serif';
      const textW = ctx.measureText(weatherStr).width;
      const wBoxW = Math.max(326, Math.min(430, Math.round(textW + 88)));
      const wBoxH = 48;
      const wBoxX = Math.max(38, Math.round(237 - wBoxW / 2));
      const wBoxY = 532;

      // Bayangan halus & bingkai luar hijau
      ctx.save();
      ctx.shadowColor = isDarkTheme ? 'rgba(0,0,0,0.45)' : 'rgba(0,0,0,0.14)';
      ctx.shadowBlur = isDarkTheme ? 12 : 8;
      ctx.shadowOffsetY = 2;
      roundRect(ctx, wBoxX, wBoxY, wBoxW, wBoxH, 12);
      ctx.fillStyle = isDarkTheme ? 'rgba(15, 23, 42, 0.92)' : '#ffffff';
      ctx.fill();
      ctx.restore();

      roundRect(ctx, wBoxX, wBoxY, wBoxW, wBoxH, 12);
      ctx.lineWidth = isDarkTheme ? 2.5 : 3;
      ctx.strokeStyle = isDarkTheme ? '#4ade80' : '#99c24d';
      ctx.stroke();

      // Lingkaran latar ikon cuaca di sisi kiri kotak
      const iconCx = wBoxX + 32;
      const iconCy = wBoxY + wBoxH / 2;
      ctx.beginPath();
      ctx.arc(iconCx, iconCy, 17, 0, Math.PI * 2);
      ctx.fillStyle = isDarkTheme ? 'rgba(56, 189, 248, 0.16)' : '#f0f9ff';
      ctx.fill();
      const weatherIconDisplay =
        isDarkTheme && (weather?.icon === '☀️' || !weather?.icon) ? '🌙' : (weather?.icon || '⛅');
      drawEmoji(ctx, weatherIconDisplay, iconCx, iconCy + 1, 22);

      // Teks cuaca rata tengah di sisa ruang sebelah kanan ikon
      ctx.fillStyle = isDarkTheme ? '#f8fafc' : '#1f2937';
      ctx.font = '800 16px Outfit, Arial, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      const textAreaCenterX = wBoxX + 56 + (wBoxW - 66) / 2;
      ctx.fillText(weatherStr, textAreaCenterX, iconCy + 1);

      // 13. Lengkungan putih kanan bawah + Logo Resmi Taman Margasatwa Ragunan (/logo-ragunan.png di folder public)
      ctx.save();
      if (isDarkTheme) {
        ctx.shadowColor = 'rgba(0,0,0,0.45)';
        ctx.shadowBlur = 14;
      }
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.moveTo(765, 600);
      ctx.quadraticCurveTo(812, 482, 1000, 452);
      ctx.lineTo(1000, 600);
      ctx.closePath();
      ctx.fill();
      ctx.restore();

      try {
        let logoRagunan: HTMLImageElement;
        try {
          logoRagunan = await loadImage('/logo-ragunan.png');
        } catch {
          logoRagunan = await loadImage('/logo-tmr.png');
        }
        if (cancelled) return;
        const lw = 166;
        const lh = (logoRagunan.height / logoRagunan.width) * lw;
        ctx.drawImage(logoRagunan, 826, 594 - lh, lw, lh);
      } catch {
        // Fallback jika gagal memuat gambar
        const lx = 856;
        const ly = 568;
        ctx.beginPath();
        ctx.arc(lx, ly, 16, 0, Math.PI * 2);
        ctx.fillStyle = '#8cc63f';
        ctx.fill();
        ctx.fillStyle = '#ffffff';
        ctx.font = '900 16px Outfit, Arial, sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('🌿', lx, ly);

        ctx.textAlign = 'left';
        ctx.fillStyle = '#6b7280';
        ctx.font = '700 8.5px Outfit, Arial, sans-serif';
        ctx.fillText('TAMAN MARGASATWA', 878, 555);
        ctx.fillStyle = '#4a3520';
        ctx.font = '900 20px Outfit, Arial, sans-serif';
        ctx.fillText('RAGUNAN', 878, 571);
        ctx.fillStyle = '#8cc63f';
        ctx.font = '700 7.5px Outfit, Arial, sans-serif';
        ctx.fillText('JAKARTA - INDONESIA', 878, 584);
      }
    };

    render();
    return () => {
      cancelled = true;
    };
  }, [metrics, titleLine, slot, isDarkTheme, selectedPhoto, weather, photoOffsetX, photoOffsetY, photoZoom, photoFitMode]);

  const choosePhoto = (id: string) => {
    const chosen = allPhotos.find(p => p.id === id);
    if (isNightModeSlot) {
      setSelectedNightPhotoId(id);
      try {
        localStorage.setItem(STORAGE_SELECTED_NIGHT, id);
      } catch {
        /* abaikan */
      }
      syncSettingsToCloud(uploaded, selectedPhotoId, { nightPhotoId: id });
      if (chosen) {
        setMessage(`Satwa Nokturnal "${chosen.name}" dipilih & disinkronkan khusus untuk Laporan Data Malam.`);
      }
    } else {
      setSelectedPhotoId(id);
      try {
        localStorage.setItem(STORAGE_SELECTED, id);
      } catch {
        /* abaikan */
      }
      syncSettingsToCloud(uploaded, id);
      if (chosen) {
        setMessage(`Satwa "${chosen.name}" dipilih & disinkronkan untuk laporan email otomatis.`);
      }
    }
  };

  const handleUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;
    files.forEach(file => {
      const reader = new FileReader();
      reader.onload = async () => {
        try {
          setSyncingCloud(true);
          setMessage(`Sedang mengupload & menyimpan foto satwa "${file.name}" ke Cloud...`);
          const img = await loadImage(String(reader.result));
          const src = compressImageToDataUrl(img, 960);
          const photo: Photo = {
            id: `u-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
            name: file.name.replace(/\.[^.]+$/, ''),
            category: 'upload',
            src,
          };

          // 1. Simpan sebagai dokumen tersendiri di Cloud Firestore agar langsung muncul di semua perangkat
          await setDoc(doc(db, 'report_settings', `photo_${photo.id}`), {
            id: photo.id,
            name: photo.name,
            category: 'upload',
            src: photo.src,
            created_at: new Date().toISOString(),
          });

          // 2. Perbarui state lokal & cache localStorage (tanpa menggagalkan proses jika kuota localStorage penuh)
          let nextList: Photo[] = [];
          setUploaded(prev => {
            const exists = prev.some(p => p.id === photo.id);
            nextList = exists ? prev : [...prev, photo];
            try {
              localStorage.setItem(STORAGE_PHOTOS, JSON.stringify(nextList));
            } catch {
              /* abaikan jika kuota localStorage penuh karena foto sudah tersimpan di Cloud Firestore */
            }
            return nextList;
          });

          if (isNightModeSlot) {
            setSelectedNightPhotoId(photo.id);
            try {
              localStorage.setItem(STORAGE_SELECTED_NIGHT, photo.id);
            } catch {
              /* abaikan */
            }
          } else {
            setSelectedPhotoId(photo.id);
            try {
              localStorage.setItem(STORAGE_SELECTED, photo.id);
            } catch {
              /* abaikan */
            }
          }

          // 3. Sinkronkan satwa terpilih ke dokumen config untuk laporan email otomatis & perangkat lain
          const listForSync = nextList.length > 0 ? nextList : [...uploaded, photo];
          if (isNightModeSlot) {
            await syncSettingsToCloud(listForSync, selectedPhotoId, { nightPhotoId: photo.id });
          } else {
            await syncSettingsToCloud(listForSync, photo.id);
          }
          setMessage(`Foto satwa "${photo.name}" berhasil disimpan ke Cloud & dapat diakses dari semua perangkat.`);
        } catch {
          setMessage('Gagal menyimpan foto satwa ke Cloud. Periksa koneksi internet Anda.');
        } finally {
          setSyncingCloud(false);
        }
      };
      reader.readAsDataURL(file);
    });
    e.target.value = '';
  };

  const deletePhoto = async (id: string) => {
    const next = uploaded.filter(p => p.id !== id);
    const nextSel = selectedPhotoId === id ? 'b-simpanse' : selectedPhotoId;
    const nextNightSel = selectedNightPhotoId === id ? 'noc-macan-tutul' : selectedNightPhotoId;
    setUploaded(next);
    setSelectedPhotoId(nextSel);
    setSelectedNightPhotoId(nextNightSel);
    try {
      localStorage.setItem(STORAGE_PHOTOS, JSON.stringify(next));
      localStorage.setItem(STORAGE_SELECTED, nextSel);
      localStorage.setItem(STORAGE_SELECTED_NIGHT, nextNightSel);
    } catch {
      /* abaikan */
    }
    try {
      setSyncingCloud(true);
      await deleteDoc(doc(db, 'report_settings', `photo_${id}`));
      await setDoc(doc(db, 'report_settings', 'config'), {
        deleted_photo_ids: arrayUnion(id),
      }, { merge: true });
    } catch {
      /* abaikan */
    } finally {
      setSyncingCloud(false);
    }
    await syncSettingsToCloud(next, nextSel, { nightPhotoId: nextNightSel });
    setMessage('Foto satwa berhasil dihapus dari Cloud & semua perangkat.');
  };

  const getBlob = (): Promise<Blob | null> =>
    new Promise(resolve => {
      const canvas = canvasRef.current;
      if (!canvas) return resolve(null);
      canvas.toBlob(b => resolve(b), 'image/png');
    });

  const downloadPng = async () => {
    const blob = await getBlob();
    if (!blob) return;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const jamLabel = slot === 'malam'
      ? `malam-${getMalamTargetJam(selectedDate)}`
      : (SLOT_CFG[slot].label || metrics?.jamData || 'terkini');
    const jamName = jamLabel.replace(':', '');
    a.href = url;
    a.download = `laporan-pengunjung-${selectedDate}-${jamName}.png`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copyImage = async () => {
    try {
      const blob = await getBlob();
      if (!blob) return;
      // @ts-ignore ClipboardItem tersedia di browser modern
      await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
      setMessage('Gambar disalin ke clipboard. Tinggal paste (Ctrl+V) di WhatsApp atau Email.');
    } catch {
      setMessage('Browser tidak mengizinkan salin gambar. Gunakan tombol Download PNG.');
    }
  };

  const filteredGallery = useMemo(() => {
    if (galleryTab === 'nokturnal') return NOKTURNAL_PHOTOS;
    if (galleryTab === 'reptilia') return reptiliaPhotos;
    if (galleryTab === 'mamalia') return [...BUILTIN_PHOTOS, ...uploaded];
    return allPhotos;
  }, [galleryTab, reptiliaPhotos, uploaded, allPhotos]);

  return (
    <div className="fade-in" style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Banner Jadwal Email Otomatis */}
      <div className="glass-panel" style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        flexWrap: 'wrap',
        gap: '12px',
        background: 'linear-gradient(90deg, rgba(16,185,129,0.1) 0%, rgba(59,130,246,0.1) 100%)',
        border: '1px solid rgba(16,185,129,0.3)'
      }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 700, color: '#34d399', fontSize: '0.95rem' }}>
            <Mail size={18} />
            Pengiriman Laporan Otomatis via Email (Aktif di Server Bot)
          </div>
          <div style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
            Tujuan: <strong style={{ color: '#fff' }}>alfaditmr@gmail.com</strong> &amp; <strong style={{ color: '#fff' }}>lilopambudi1300@gmail.com</strong>
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            Jadwal Kirim: <strong>Pukul 10:00 WIB</strong>, <strong>Pukul 12:00 WIB</strong>, <strong>Penutupan Siang Pukul 16:45 WIB (tertulis Pukul 17:00 WIB)</strong>, serta <strong>Laporan Data Malam (Selasa–Jumat Pukul 22:00 WIB / Sabtu Pukul 21:00 WIB)</strong>. Foto satwa &amp; posisi yang Anda atur di bawah otomatis dipakai oleh bot saat mengirim email.
          </div>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '4px', fontSize: '0.8rem', color: syncingCloud ? '#fbbf24' : '#34d399', fontWeight: 600 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <CheckCircle size={15} />
            {syncingCloud ? 'Menyimpan pengaturan ke Cloud...' : `Satwa Siang: ${selectedDayPhoto?.name || 'Simpanse'}`}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: '#a78bfa' }}>
            <Moon size={14} />
            {`Satwa Malam (Nokturnal): ${selectedNightPhoto?.name || 'Macan Tutul Jawa'}`}
          </div>
        </div>
      </div>

      <div className="glass-panel" style={{ display: 'flex', flexWrap: 'wrap', gap: '16px', alignItems: 'center' }}>
        <span style={{ fontWeight: 500, color: 'var(--text-secondary)' }}>Tanggal:</span>
        <select className="input-select" value={selectedDate} onChange={e => setSelectedDate(e.target.value)}>
          {data.map(d => (
            <option key={d.date} value={d.date}>
              {new Date(d.date + 'T00:00:00').toLocaleDateString('id-ID', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
            </option>
          ))}
        </select>

        <div style={{ display: 'flex', gap: '4px', background: 'rgba(255,255,255,0.05)', padding: '4px', borderRadius: '10px', border: '1px solid rgba(255,255,255,0.08)', flexWrap: 'wrap' }}>
          {(Object.keys(SLOT_CFG) as Slot[]).map(s => (
            <button
              key={s}
              className={`btn btn-sm ${slot === s ? 'btn-primary' : ''}`}
              onClick={() => {
                setSlot(s);
                if (s === 'malam') setGalleryTab('nokturnal');
              }}
              style={{ fontSize: '0.82rem' }}
            >
              {s === 'penutupan'
                ? 'Penutupan (Data 16:45 → 17:00)'
                : s === 'malam'
                ? `🌙 Data Malam (${getMalamTargetJam(selectedDate)} WIB)`
                : s === 'terkini'
                ? 'Data Terkini'
                : `Pukul ${s}`}
            </button>
          ))}
        </div>

        <div style={{ display: 'flex', gap: '4px', background: 'rgba(15,23,42,0.55)', padding: '4px', borderRadius: '10px', border: '1px solid rgba(148,163,184,0.2)', alignItems: 'center' }}>
          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', padding: '0 6px', fontWeight: 600 }}>Tema:</span>
          <button
            className={`btn btn-sm ${themeMode === 'auto' ? 'btn-primary' : ''}`}
            onClick={() => {
              setThemeMode('auto');
              syncSettingsToCloud(uploaded, selectedPhotoId, { reportTheme: 'auto' });
            }}
            style={{ fontSize: '0.75rem', padding: '4px 8px' }}
            title="Otomatis: Siang Terang, Data Malam Tema Dark"
          >
            Otomatis
          </button>
          <button
            className={`btn btn-sm ${themeMode === 'dark' ? 'btn-primary' : ''}`}
            onClick={() => {
              setThemeMode('dark');
              syncSettingsToCloud(uploaded, selectedPhotoId, { reportTheme: 'dark' });
            }}
            style={{ fontSize: '0.75rem', padding: '4px 8px', display: 'flex', alignItems: 'center', gap: '4px' }}
          >
            <Moon size={12} /> Dark / Malam
          </button>
          <button
            className={`btn btn-sm ${themeMode === 'light' ? 'btn-primary' : ''}`}
            onClick={() => {
              setThemeMode('light');
              syncSettingsToCloud(uploaded, selectedPhotoId, { reportTheme: 'light' });
            }}
            style={{ fontSize: '0.75rem', padding: '4px 8px', display: 'flex', alignItems: 'center', gap: '4px' }}
          >
            <Sun size={12} /> Siang
          </button>
        </div>

        <div style={{ marginLeft: 'auto', display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <button
            className="btn"
            onClick={() => setShowAdjustModal(true)}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              background: slotAdjustments.length > 0 ? 'rgba(16, 185, 129, 0.16)' : 'rgba(99, 102, 241, 0.16)',
              border: slotAdjustments.length > 0 ? '1px solid rgba(16, 185, 129, 0.45)' : '1px solid rgba(99, 102, 241, 0.4)',
              color: slotAdjustments.length > 0 ? '#6ee7b7' : '#c7d2fe',
            }}
          >
            <Pencil size={15} /> Koreksi Data
            {slotAdjustments.length > 0 && (
              <span style={{ background: '#10b981', color: '#052e16', borderRadius: '999px', padding: '0 6px', fontSize: '0.72rem', fontWeight: 800 }}>
                {slotAdjustments.length}
              </span>
            )}
          </button>
          <button className="btn" onClick={copyImage} style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <Copy size={15} /> Salin Gambar
          </button>
          <button className="btn btn-primary" onClick={downloadPng} style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <Download size={15} /> Download PNG
          </button>
        </div>
      </div>

      {slotAdjustments.length > 0 && (
        <div
          className="glass-panel"
          style={{
            borderLeft: '4px solid #10b981',
            background: 'rgba(16, 185, 129, 0.08)',
            padding: '10px 16px',
            fontSize: '0.84rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '8px',
          }}
        >
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px' }}>
            <strong style={{ color: '#34d399' }}>✏️ Koreksi Aktif Diterapkan di Gambar Laporan:</strong>
            {slotAdjustments.map(adj => (
              <span key={adj.id} style={{ background: 'rgba(0,0,0,0.28)', padding: '2px 8px', borderRadius: '6px', fontSize: '0.78rem', color: '#e2e8f0' }}>
                {formatAdjustmentSummary(adj)} ({adj.note})
              </span>
            ))}
          </div>
          <button className="btn btn-sm" onClick={() => setShowAdjustModal(true)} style={{ fontSize: '0.76rem' }}>
            Ubah / Batalkan
          </button>
        </div>
      )}

      {!metrics && (
        <div className="glass-panel" style={{ borderLeft: '4px solid #f59e0b', color: '#fcd34d' }}>
          Belum ada data untuk {SLOT_CFG[slot].title} pada tanggal ini. Coba pilih jam/tanggal lain.
        </div>
      )}

      {message && (
        <div className="glass-panel" style={{ borderLeft: '4px solid #6366f1', padding: '10px 16px', fontSize: '0.9rem' }}>
          {message}
        </div>
      )}

      <div className="glass-panel" style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <h3 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
            <ImageIcon size={18} style={{ color: '#10b981' }} /> Pratinjau Gambar Laporan
          </h3>

          {/* Kontrol Posisi & Ukuran Satwa agar selalu pas di kanan & tidak terpotong */}
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '12px',
            flexWrap: 'wrap',
            background: 'rgba(0,0,0,0.25)',
            padding: '6px 12px',
            borderRadius: '10px',
            border: '1px solid rgba(255,255,255,0.08)',
            fontSize: '0.8rem'
          }}>
            <span style={{ display: 'flex', alignItems: 'center', gap: '4px', color: '#60a5fa', fontWeight: 600 }}>
              <Sliders size={14} /> Posisi Satwa (Kanan):
            </span>
            <div style={{ display: 'flex', gap: '4px' }}>
              <button
                className={`btn btn-sm ${photoFitMode === 'contain_right' ? 'btn-primary' : ''}`}
                onClick={() => {
                  setPhotoFitMode('contain_right');
                  syncSettingsToCloud(uploaded, selectedPhotoId, { fitMode: 'contain_right' });
                }}
                style={{ fontSize: '0.75rem', padding: '3px 8px' }}
              >
                Utuh (Anti-Terpotong)
              </button>
              <button
                className={`btn btn-sm ${photoFitMode === 'cover_right' ? 'btn-primary' : ''}`}
                onClick={() => {
                  setPhotoFitMode('cover_right');
                  syncSettingsToCloud(uploaded, selectedPhotoId, { fitMode: 'cover_right' });
                }}
                style={{ fontSize: '0.75rem', padding: '3px 8px' }}
              >
                Penuh Kanan
              </button>
            </div>
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', color: 'var(--text-secondary)' }}>
              Geser Kiri/Kanan:
              <input
                type="range"
                min={-180}
                max={180}
                value={photoOffsetX}
                onChange={e => setPhotoOffsetX(Number(e.target.value))}
                onMouseUp={() => syncSettingsToCloud(uploaded, selectedPhotoId, { offsetX: photoOffsetX })}
                onTouchEnd={() => syncSettingsToCloud(uploaded, selectedPhotoId, { offsetX: photoOffsetX })}
                style={{ width: '85px' }}
              />
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', color: 'var(--text-secondary)' }}>
              Geser Atas/Bawah:
              <input
                type="range"
                min={-150}
                max={150}
                value={photoOffsetY}
                onChange={e => setPhotoOffsetY(Number(e.target.value))}
                onMouseUp={() => syncSettingsToCloud(uploaded, selectedPhotoId, { offsetY: photoOffsetY })}
                onTouchEnd={() => syncSettingsToCloud(uploaded, selectedPhotoId, { offsetY: photoOffsetY })}
                style={{ width: '75px' }}
              />
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', color: 'var(--text-secondary)' }}>
              Zoom:
              <input
                type="range"
                min={0.75}
                max={1.6}
                step={0.05}
                value={photoZoom}
                onChange={e => setPhotoZoom(Number(e.target.value))}
                onMouseUp={() => syncSettingsToCloud(uploaded, selectedPhotoId, { zoom: photoZoom })}
                onTouchEnd={() => syncSettingsToCloud(uploaded, selectedPhotoId, { zoom: photoZoom })}
                style={{ width: '75px' }}
              />
            </label>
            <button
              className="btn btn-sm"
              onClick={() => {
                setPhotoOffsetX(0);
                setPhotoOffsetY(0);
                setPhotoZoom(1.0);
                setPhotoFitMode('contain_right');
                syncSettingsToCloud(uploaded, selectedPhotoId, { offsetX: 0, offsetY: 0, zoom: 1.0, fitMode: 'contain_right' });
              }}
              style={{ fontSize: '0.75rem', padding: '3px 8px', display: 'flex', alignItems: 'center', gap: '4px' }}
              title="Reset posisi satwa"
            >
              <RotateCcw size={13} /> Reset
            </button>
          </div>
        </div>

        <canvas
          ref={canvasRef}
          style={{ width: '100%', maxWidth: '1000px', borderRadius: '12px', border: '1px solid var(--panel-border)', alignSelf: 'center' }}
        />
        <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
          Gambar satwa otomatis ditempatkan di area sebelah kanan sehingga tidak tertutup kotak angka TOTAL dan tidak terpotong. Anda juga dapat menggeser posisi atau zoom satwa menggunakan pengatur di atas.
        </span>
      </div>

      <div className="glass-panel" style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <h3 style={{ margin: 0 }}>
              Galeri Satwa Ragunan ({NOKTURNAL_PHOTOS.length} Satwa Nokturnal &amp; {reptiliaPhotos.length} Reptilia)
            </h3>
            <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              {isNightModeSlot
                ? 'Mode Data Malam aktif: klik satwa nokturnal di bawah untuk mengubah foto khusus Laporan Ragunan Malam (Tema Dark).'
                : 'Klik salah satu satwa di bawah untuk mengaktifkannya pada laporan siang, atau upload foto satwa sendiri.'}
            </span>
          </div>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
            <div style={{ display: 'flex', gap: '4px', background: 'rgba(0,0,0,0.25)', padding: '4px', borderRadius: '8px', flexWrap: 'wrap' }}>
              <button
                className={`btn btn-sm ${galleryTab === 'nokturnal' ? 'btn-primary' : ''}`}
                onClick={() => setGalleryTab('nokturnal')}
                style={{ fontSize: '0.78rem' }}
              >
                🌙 Satwa Nokturnal ({NOKTURNAL_PHOTOS.length})
              </button>
              <button
                className={`btn btn-sm ${galleryTab === 'all' ? 'btn-primary' : ''}`}
                onClick={() => setGalleryTab('all')}
                style={{ fontSize: '0.78rem' }}
              >
                Semua ({allPhotos.length})
              </button>
              <button
                className={`btn btn-sm ${galleryTab === 'reptilia' ? 'btn-primary' : ''}`}
                onClick={() => setGalleryTab('reptilia')}
                style={{ fontSize: '0.78rem' }}
              >
                II. Kelas Reptilia ({reptiliaPhotos.length})
              </button>
              <button
                className={`btn btn-sm ${galleryTab === 'mamalia' ? 'btn-primary' : ''}`}
                onClick={() => setGalleryTab('mamalia')}
                style={{ fontSize: '0.78rem' }}
              >
                Mamalia &amp; Upload ({BUILTIN_PHOTOS.length + uploaded.length})
              </button>
            </div>
            <input ref={fileRef} type="file" accept="image/*" multiple onChange={handleUpload} style={{ display: 'none' }} />
            <button className="btn btn-primary" onClick={() => fileRef.current?.click()} style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Upload size={15} /> Upload Foto Satwa
            </button>
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(165px, 1fr))', gap: '12px' }}>
          {filteredGallery.map(p => (
            <div
              key={p.id}
              onClick={() => choosePhoto(p.id)}
              style={{
                position: 'relative',
                cursor: 'pointer',
                borderRadius: '10px',
                overflow: 'hidden',
                border: activePhotoId === p.id ? '3px solid #10b981' : '3px solid transparent',
                background: 'rgba(0,0,0,0.25)',
                boxShadow: activePhotoId === p.id ? '0 0 12px rgba(16,185,129,0.35)' : 'none',
              }}
            >
              {p.category === 'nokturnal' && (
                <span
                  style={{
                    position: 'absolute',
                    top: '6px',
                    left: '6px',
                    background: 'rgba(15, 23, 42, 0.82)',
                    border: '1px solid rgba(167, 139, 250, 0.45)',
                    color: '#ddd6fe',
                    fontSize: '0.65rem',
                    fontWeight: 700,
                    padding: '2px 6px',
                    borderRadius: '999px',
                  }}
                >
                  🌙 Nokturnal
                </span>
              )}
              <img src={p.src} alt={p.name} style={{ width: '100%', height: '115px', objectFit: 'cover', display: 'block' }} />
              <div style={{ padding: '6px 8px', fontSize: '0.8rem', color: 'var(--text-secondary)', display: 'flex', flexDirection: 'column', gap: '2px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: activePhotoId === p.id ? 700 : 600, color: activePhotoId === p.id ? '#34d399' : '#e2e8f0' }}>
                    {p.name}
                  </span>
                  {!p.builtin && (
                    <button
                      onClick={e => { e.stopPropagation(); deletePhoto(p.id); }}
                      style={{ background: 'transparent', border: 'none', color: '#f87171', cursor: 'pointer', padding: 0 }}
                      title="Hapus foto"
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
                {p.latin && (
                  <span style={{ fontSize: '0.72rem', fontStyle: 'italic', color: 'var(--text-muted)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {p.latin}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      <DataAdjustmentModal
        isOpen={showAdjustModal}
        onClose={() => setShowAdjustModal(false)}
        records={data}
        adjustments={adjustments}
        initialDate={selectedDate || data[0]?.date || ''}
        initialShift={slot === 'malam' ? 'malam' : 'siang'}
      />
    </div>
  );
};
