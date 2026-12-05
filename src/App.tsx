import { useState, useEffect } from 'react';
import { collection, getDocs, query, orderBy } from 'firebase/firestore';
import { db } from './lib/firebase';

import type { DailyRecord } from './types';
import { subscribeAdjustments, type DataAdjustment } from './lib/adjustments';
import { DashboardPengunjung } from './components/DashboardPengunjung';
import { HourlyHistory } from './components/HourlyHistory';
import { ScraperStatus } from './components/ScraperStatus';
import { MonthlyReport } from './components/MonthlyReport';
import { YearlyReport } from './components/YearlyReport';
import { LaporanWA } from './components/LaporanWA';
import { LoginPage, verifyStoredSession, clearStoredSession } from './components/LoginPage';
import { 
  Settings, 
  Zap,
  Users,
  Clock,
  Calendar,
  BarChart2,
  Send,
  LogOut
} from 'lucide-react';

function App() {
  const [activeTab, setActiveTab] = useState<'dashboard' | 'riwayat_jam' | 'laporan_wa' | 'status' | 'bulanan' | 'tahunan'>('dashboard');
  const [records, setRecords] = useState<DailyRecord[]>([]);
  const [adjustments, setAdjustments] = useState<DataAdjustment[]>([]);
  const [loading, setLoading] = useState(true);
  const [authChecking, setAuthChecking] = useState(true);
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  useEffect(() => {
    let mounted = true;
    verifyStoredSession().then(valid => {
      if (mounted) {
        setIsAuthenticated(valid);
        setAuthChecking(false);
      }
    });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!isAuthenticated) return;

    const fetchData = async () => {
      try {
        setLoading(true);
        const q = query(collection(db, 'daily_records'), orderBy('date', 'desc'));
        const snapshot = await getDocs(q);
        
        const fetchedDocs: DailyRecord[] = [];
        snapshot.forEach(doc => {
          fetchedDocs.push(doc.data() as DailyRecord);
        });

        if (fetchedDocs && fetchedDocs.length > 0) {
          setRecords(fetchedDocs);
        }
      } catch (error) {
        console.warn('Firebase fetch failed:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchData();
    const unsubAdjustments = subscribeAdjustments(setAdjustments);
    return () => {
      unsubAdjustments();
    };
  }, [isAuthenticated]);

  const handleLogout = () => {
    clearStoredSession();
    setIsAuthenticated(false);
    setRecords([]);
    setAdjustments([]);
  };

  if (authChecking) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh', background: '#090d16' }}>
        <div style={{
          width: '40px',
          height: '40px',
          border: '3px solid rgba(16, 185, 129, 0.2)',
          borderTopColor: '#10b981',
          borderRadius: '50%',
          animation: 'spin 1s linear infinite'
        }} />
        <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LoginPage onSuccess={() => setIsAuthenticated(true)} />;
  }

  return (
    <div className="app-container">
      <header>
        <div className="logo-section">
          <div className="logo-icon">
            <Zap size={22} style={{ color: '#ffffff' }} />
          </div>
          <div>
            <h2 style={{ fontSize: '1.4rem', fontWeight: 700, margin: 0, padding: 0, lineHeight: 1.2 }}>
              TMR SCRAPER
            </h2>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', letterSpacing: '0.05em' }}>
              DATA PENGUNJUNG
            </p>
          </div>
        </div>

        <div className="navigation-tabs">
          <button 
            className={`nav-tab ${activeTab === 'dashboard' ? 'active' : ''}`}
            onClick={() => setActiveTab('dashboard')}
          >
            <Users size={16} />
            Dashboard Pengunjung
          </button>
          <button 
            className={`nav-tab ${activeTab === 'riwayat_jam' ? 'active' : ''}`}
            onClick={() => setActiveTab('riwayat_jam')}
          >
            <Clock size={16} />
            Riwayat Jam (15 Menit)
          </button>
          <button 
            className={`nav-tab ${activeTab === 'laporan_wa' ? 'active' : ''}`}
            onClick={() => setActiveTab('laporan_wa')}
          >
            <Send size={16} />
            Laporan WA
          </button>
          <button 
            className={`nav-tab ${activeTab === 'bulanan' ? 'active' : ''}`}
            onClick={() => setActiveTab('bulanan')}
          >
            <Calendar size={16} />
            Laporan Bulanan
          </button>
          <button 
            className={`nav-tab ${activeTab === 'tahunan' ? 'active' : ''}`}
            onClick={() => setActiveTab('tahunan')}
          >
            <BarChart2 size={16} />
            Laporan Tahunan
          </button>
          <button 
            className={`nav-tab ${activeTab === 'status' ? 'active' : ''}`}
            onClick={() => setActiveTab('status')}
          >
            <Settings size={16} />
            Scraper Otomatis
          </button>
          <button
            className="nav-tab"
            onClick={handleLogout}
            title="Keluar & Kunci Dashboard"
            style={{ color: '#f87171', borderColor: 'rgba(248, 113, 113, 0.25)' }}
          >
            <LogOut size={16} />
            Keluar
          </button>
        </div>
      </header>

      <main style={{ minHeight: 'calc(100vh - 200px)', padding: '8px 0' }}>
        {loading ? (
          <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '200px' }}>
            <div style={{
              width: '40px',
              height: '40px',
              border: '3px solid rgba(99, 102, 241, 0.2)',
              borderTopColor: '#6366f1',
              borderRadius: '50%',
              animation: 'spin 1s linear infinite'
            }} />
            <style>{`
              @keyframes spin {
                to { transform: rotate(360deg); }
              }
            `}</style>
          </div>
        ) : (
          <>
            {activeTab === 'dashboard' && <DashboardPengunjung data={records} adjustments={adjustments} />}
            {activeTab === 'riwayat_jam' && <HourlyHistory data={records} adjustments={adjustments} />}
            {activeTab === 'laporan_wa' && <LaporanWA data={records} adjustments={adjustments} />}
            {activeTab === 'status' && (
              <ScraperStatus data={records} />
            )}
            {activeTab === 'bulanan' && <MonthlyReport adjustments={adjustments} />}
            {activeTab === 'tahunan' && <YearlyReport adjustments={adjustments} />}
          </>
        )}
      </main>

      <footer style={{ 
        marginTop: 'auto', 
        paddingTop: '24px', 
        borderTop: '1px solid var(--panel-border)', 
        display: 'flex', 
        justifyContent: 'space-between',
        alignItems: 'center',
        color: 'var(--text-muted)',
        fontSize: '0.85rem'
      }}>
        <span>Taman Margasatwa Ragunan © 2026. All rights reserved.</span>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{
            display: 'inline-block',
            width: '8px',
            height: '8px',
            borderRadius: '50%',
            backgroundColor: '#10b981',
            boxShadow: '0 0 8px #10b981'
          }} />
          <span>Live Data (Firebase: tmr-scraper-db)</span>
        </div>
      </footer>
    </div>
  );
}

export default App;
