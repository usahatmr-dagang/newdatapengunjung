import time
import re
import json
import os
import sys
import base64
import smtplib
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from datetime import datetime, timedelta
import firebase_admin
from firebase_admin import credentials
from firebase_admin import firestore


# Force UTF-8 output to support emojis in console print statements
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# ==========================================
# 1. KONFIGURASI
# ==========================================
CHROME_PROFILE_PATH = r"C:\SeleniumChromeProfile"

# Inisialisasi Firebase
try:
    if not firebase_admin._apps:
        cred = credentials.Certificate("serviceAccountKey.json")
        firebase_admin.initialize_app(cred)
    db = firestore.client()
    print("🔥 [FIREBASE] Berhasil terhubung ke Firestore!")
except Exception as e:
    print(f"⚠️ [FIREBASE] Gagal inisialisasi: {e}")
    db = None

# URL Portal
A3_LOGIN_URL = "https://3a-cms.ainosi.id/login"
A3_TRANS_URL = "https://3a-cms.ainosi.id/pwa-order-v2"
IWM_LOGIN_URL = "https://202.129.187.146:6997/ragunan_iwm/index.php"
IWM_DETAIL_POS_URL = "https://202.129.187.146:6997/ragunan_iwm/index.php?mod=laporan.detail.pos&sub=detailPos&act=view&typ=html"
IWM_NIGHT_CUTOFF = "16:45:00"

# Kredensial
A3_EMAIL, A3_PASS = "yaninfotmr@gmail.com", "Y4nInfo_TMR2024!"
IWM_USER, IWM_PASS = "admintmriwm", "tmriwm2015"

def clean_number(text: str) -> int:
    text = (text or "").strip()
    return int(re.sub(r"[^\d]", "", text)) if re.search(r"\d", text) else 0

# ==========================================
# DETEKSI KOLOM DINAMIS & PEMETAAN STSU (UPDATE V1.6)
# ==========================================
def cari_indeks_kolom_tiket(thead):
    """
    Mendeteksi posisi kolom 'Ticket', 'Total Ticket' (Qty), dan 'Total Nominal' secara dinamis.
    Semua kolom di sebelah kiri 'Ticket' dianggap sebagai kolom informasi/sumber (Merchant, Location, dll).
    """
    idx_ticket = None
    idx_qty = None
    idx_nominal = None

    for i, h in enumerate(thead):
        h_clean = h.strip().upper()
        if h_clean in ["TICKET", "TICKET NAME", "NAMA TIKET", "TIKET"]:
            idx_ticket = i
        elif ("TOTAL" in h_clean and "TICKET" in h_clean) or "QTY" in h_clean or "JUMLAH TIKET" in h_clean:
            idx_qty = i
        elif "NOMINAL" in h_clean or "AMOUNT" in h_clean or h_clean == "TOTAL":
            idx_nominal = i

    if idx_ticket is None or idx_qty is None or idx_nominal is None:
        print(f"⚠️ [PERINGATAN 3A] Ada perubahan nama header tabel: {thead}")
        if len(thead) >= 3:
            if idx_nominal is None: idx_nominal = len(thead) - 1
            if idx_qty is None: idx_qty = len(thead) - 2
            if idx_ticket is None: idx_ticket = len(thead) - 3
            print(f"   -> Menggunakan deteksi posisi otomatis: Kolom Ticket={idx_ticket}, Qty={idx_qty}, Nominal={idx_nominal}")
        else:
            return [], 0, 1, 2

    left_indices = [i for i in range(len(thead)) if i < idx_ticket and i not in (idx_qty, idx_nominal)]
    return left_indices, idx_ticket, idx_qty, idx_nominal


def petakan_ke_stsu(data_tiket, tanggal_rekon_str):
    stsu = {str(i): {"qty": 0, "nominal": 0} for i in range(1, 22)}
    try:
        tgl = datetime.strptime(tanggal_rekon_str, "%Y-%m-%d")
        is_weekend = tgl.weekday() >= 5
    except:
        is_weekend = False

    for item in data_tiket:
        info_kiri = str(item.get('left_info', '')).upper()
        tiket = str(item.get('ticket_name', '')).upper()
        qty = int(item.get('qty', 0))
        nominal = int(item.get('nominal', 0))
        gabungan = info_kiri + " " + tiket

        # 1. KENDARAAN / PARKIR
        if "KENDARAAN" in gabungan or "PARKIR" in gabungan or "MOTOR" in tiket or "MOBIL" in tiket or "BUS" in tiket or "SEPEDA" in tiket:
            idx = 0
            if re.search(r'\bGOL(?:ONGAN)?\s*III\b', tiket):
                idx = 19
            elif re.search(r'\bGOL(?:ONGAN)?\s*II\b', tiket):
                idx = 18
            elif re.search(r'\bGOL(?:ONGAN)?\s*I\b', tiket):
                idx = 17
            elif "BUS BESAR" in tiket or "TRUK BESAR" in tiket or "TRUCK BESAR" in tiket:
                idx = 17
            elif "BUS KECIL" in tiket or "TRUK KECIL" in tiket or "TRUCK KECIL" in tiket or "PICK UP BESAR" in tiket:
                idx = 18
            elif "MOBIL" in tiket or "MINIBUS" in tiket or "MINI BUS" in tiket or "SEDAN" in tiket or "PICK UP KECIL" in tiket:
                idx = 19
            elif "MOTOR" in tiket or "RODA TIGA" in tiket:
                idx = 20
            elif "SEPEDA" in tiket and "MOTOR" not in tiket:
                idx = 21
            
            if idx > 0:
                stsu[str(idx)]["qty"] += qty
                stsu[str(idx)]["nominal"] += nominal
            continue 

        # 2. WAHANA (Kuda, Unta, Gajah, TSA)
        idx = 0
        if "KUDA" in gabungan: idx = 5
        elif "UNTA" in gabungan: idx = 6
        elif "GAJAH" in gabungan: idx = 7
        elif "TAMAN SATWA ANAK" in gabungan or "TSA" in gabungan: idx = 8
        
        if idx > 0:
            stsu[str(idx)]["qty"] += qty
            stsu[str(idx)]["nominal"] += nominal
            continue

        # 3. PUSAT PRIMATA SCHMUTZER
        if "PRIMATA" in gabungan or "SCHMUTZER" in gabungan:
            is_holiday = any(k in tiket for k in ["WEEKEND", "HOLIDAY", "LIBUR"])
            is_weekday = "WEEKDAY" in tiket

            if is_holiday:
                libur = True
            elif is_weekday:
                libur = False
            else:
                libur = is_weekend
                
            idx = 0
            if "ROMBONGAN" in tiket or "REDUKSI" in tiket:
                if "DEWASA" in tiket: 
                    idx = 16 if libur else 11
                elif "ANAK" in tiket: 
                    idx = 15 if libur else 12
            else:
                if "DEWASA" in tiket: 
                    idx = 13 if libur else 9
                elif "ANAK" in tiket: 
                    idx = 14 if libur else 10
            
            if idx > 0:
                stsu[str(idx)]["qty"] += qty
                stsu[str(idx)]["nominal"] += nominal
            continue

        # 4. TIKET MASUK TMR PENGUNJUNG REGULER
        idx = 0
        if "ROMBONGAN" in tiket or "REDUKSI" in tiket:
            if "DEWASA" in tiket: idx = 3
            elif "ANAK" in tiket: idx = 4
        else:
            if "DEWASA" in tiket: idx = 1
            elif "ANAK" in tiket: idx = 2
            
        if idx > 0:
            stsu[str(idx)]["qty"] += qty
            stsu[str(idx)]["nominal"] += nominal

    return stsu

# ==========================================
# 2. FUNGSI EKSTRAK DATA
# ==========================================
def gabungkan_data_3a_channels(channels_a, channels_b):
    """
    Menggabungkan dua dict hasil_channels 3A (misal Siang <= 16:44:59 + Malam >= 16:45:00)
    menjadi satu struktur kumulatif harian yang utuh.
    """
    merged_channels = {}
    all_ch_keys = list(dict.fromkeys(list(channels_a.keys()) + list(channels_b.keys())))
    for ch in all_ch_keys:
        by_key = {}
        for src in (channels_a.get(ch, []), channels_b.get(ch, [])):
            for r in src:
                if len(r) < 5:
                    continue
                k = (r[1], r[2])
                if k not in by_key:
                    by_key[k] = {
                        "timestamp": r[0],
                        "qty": 0,
                        "total": 0,
                        "lokasi": set()
                    }
                by_key[k]["qty"] += clean_number(str(r[3]))
                by_key[k]["total"] += clean_number(str(r[4]))
                if len(r) > 5 and r[5]:
                    for lp in str(r[5]).split(","):
                        lc = lp.strip()
                        if lc:
                            by_key[k]["lokasi"].add(lc)
        ch_rows = []
        for (m_str, t_str), v in by_key.items():
            loc_s = ", ".join(sorted(v["lokasi"]))
            ch_rows.append([v["timestamp"], m_str, t_str, v["qty"], v["total"], loc_s])
        merged_channels[ch] = ch_rows

    # Buat juga list agregasi seluruh channel
    aggregated = {}
    for ch, items in merged_channels.items():
        for r in items:
            key = (r[1], r[2])
            if key not in aggregated:
                aggregated[key] = {"qty": 0, "total": 0, "timestamp": r[0], "lokasi": set()}
            aggregated[key]["qty"] += r[3]
            aggregated[key]["total"] += r[4]
            if len(r) > 5 and r[5]:
                for loc_part in r[5].split(','):
                    loc_clean = loc_part.strip()
                    if loc_clean:
                        aggregated[key]["lokasi"].add(loc_clean)

    header = ["Timestamp", "Item", "Kategori", "Qty", "Total", "Lokasi"]
    data_3a_aggregated = [header]
    for (item_name, kategori), val in aggregated.items():
        lokasi_str = ", ".join(sorted(val["lokasi"]))
        data_3a_aggregated.append([val["timestamp"], item_name, kategori, val["qty"], val["total"], lokasi_str])

    return data_3a_aggregated, merged_channels


def tarik_data_3a(driver, wait, target_date_str, query_by='paid', mode='full', time_range_mode='all', skip_nav=False):
    print(f"\n🚀 [3A] Menarik data 3A (Query by: {query_by.upper()}, Rentang Waktu: {time_range_mode.upper()})...")
    if not skip_nav:
        driver.get(A3_LOGIN_URL)
        
        try:
            email_input = WebDriverWait(driver, 5).until(EC.presence_of_element_located((By.NAME, "email")))
            print("🔑 [3A] Form login ditemukan, mengisi kredensial...")
            email_input.send_keys(A3_EMAIL)
            driver.find_element(By.NAME, "password").send_keys(A3_PASS)
            driver.find_element(By.XPATH, "//button[@type='submit']").click()
            wait.until(EC.presence_of_element_located((By.XPATH, "//h1[contains(text(), 'Welcome')]")))
        except:
            print("✅ [3A] Sesi sudah tersimpan (sudah login), lanjut!")
        
        print("🧭 [3A] Menuju halaman Transaction...")
        driver.get(A3_TRANS_URL)
        wait.until(EC.presence_of_element_located((By.ID, "filter-form")))
    
    target_visit = datetime.strptime(target_date_str, "%Y-%m-%d")
    str_visit = target_visit.strftime("%Y-%m-%d")
    h_min_7 = (target_visit - timedelta(days=7)).strftime("%Y-%m-%d")
    h_plus_1 = (target_visit + timedelta(days=1)).strftime("%Y-%m-%d")

    if time_range_mode == "siang":
        # Murni transaksi yang diorder/tap sampai pukul 16:44:59 WIB
        val_order = f"{h_min_7} 00:00:00 to {str_visit} 16:44:59"
    elif time_range_mode == "malam":
        # Murni transaksi yang diorder/tap mulai pukul 16:45:00 s/d 23:59:59 WIB
        val_order = f"{str_visit} 16:45:00 to {str_visit} 23:59:59"
    else:
        val_order = f"{h_min_7} 00:00:00 to {h_plus_1} 23:59:59"
    print(f"⏱️ [3A] Filter Tanggal Order: {val_order} | Tanggal Visit: {str_visit}")
    
    if mode == "pendapatan_online_saja":
        channels = ["MERCHANT_PAGE"]
    else:
        channels = ["GATE", "TVM", "MERCHANT_PAGE", "MPOS"]
    hasil_channels = {}
    hasil_stsu_channels = {}
    
    def datatable_done(_drv):
        try:
            el = _drv.find_elements(By.ID, "orders-table_processing")
            if not el: return True
            return "none" in el[0].value_of_css_property("display").lower()
        except: return False
        
    for channel in channels:
        print(f"🔄 [3A] Memproses Channel: {channel}...")
        try:
            if query_by == 'paid':
                js_query = f"""
                    document.getElementById('tanggal_order').value = '{val_order}';
                    document.getElementById('tanggal_paid').value = '{str_visit}';
                    document.getElementById('tanggal_visit').value = '';
                """
            else: # query_by == 'visit'
                js_query = f"""
                    document.getElementById('tanggal_order').value = '{val_order}';
                    document.getElementById('tanggal_paid').value = '';
                    document.getElementById('tanggal_visit').value = '{str_visit}';
                """
                
            driver.execute_script(js_query + f"""
                $('#status').val('paid').trigger('change');
                $('#channel_type').val('{channel}').trigger('change');
                $('#merchant').val('').trigger('change');
                $('#partner').val('').trigger('change');
                $('#filter-form').submit();
            """)
            
            WebDriverWait(driver, 60).until(datatable_done)
            time.sleep(2.5)
            
            driver.execute_script("let t = document.getElementById('toggleZero'); if(t && !t.checked) t.click();")
            time.sleep(1.5)
            
            raw_table_data = driver.execute_script("""
                let table = document.querySelector('#summary-ticket-table');
                if (!table) return { 'thead': [], 'tbody': [] };
                
                let thead = Array.from(table.querySelectorAll('thead th')).map(th => th.textContent.trim());
                let tbody = Array.from(table.querySelectorAll('tbody tr'))
                    .filter(tr => window.getComputedStyle(tr).display !== 'none')
                    .map(tr => Array.from(tr.querySelectorAll('td')).map(td => td.textContent.trim()));
                return { 'thead': thead, 'tbody': tbody };
            """)
            
            thead_list = raw_table_data.get('thead', [])
            tbody_list = raw_table_data.get('tbody', [])
            
            left_indices, idx_ticket, idx_qty, idx_nominal = cari_indeks_kolom_tiket(thead_list)
            min_cols_needed = max([idx_ticket, idx_qty, idx_nominal] + left_indices) + 1 if thead_list else 4
            
            now = target_visit.strftime("%Y-%m-%d %H:%M:%S")
            channel_data = []
            raw_items_for_stsu = []
            
            for cols in tbody_list:
                if len(cols) >= min_cols_needed:
                    first_col_text = cols[0] if cols else ""
                    if not first_col_text or "tidak ada data" in first_col_text.lower() or "total" in first_col_text.lower():
                        continue
                    
                    left_info_str = " | ".join([cols[i] for i in left_indices if i < len(cols)])
                    merchant_str = cols[0] if len(cols) > 0 else ""
                    # Jika ada kolom lokasi (index 1 di antara left_indices)
                    location_str = cols[1] if len(left_indices) > 1 and len(cols) > 1 else ""
                    ticket_name_str = cols[idx_ticket]
                    qty_val = clean_number(cols[idx_qty])
                    nominal_val = clean_number(cols[idx_nominal])
                    
                    if qty_val > 0 or nominal_val > 0:
                        channel_data.append([now, merchant_str, ticket_name_str, qty_val, nominal_val, location_str])
                        raw_items_for_stsu.append({
                            "left_info": left_info_str,
                            "ticket_name": ticket_name_str,
                            "qty": qty_val,
                            "nominal": nominal_val
                        })
                        
            hasil_channels[channel] = channel_data
            hasil_stsu_channels[channel] = petakan_ke_stsu(raw_items_for_stsu, target_date_str)
            print(f"✅ [3A] Channel {channel}: Berhasil tarik {len(channel_data)} data.")
        except Exception as e_ch:
            print(f"⚠️ [3A] Kendala saat menarik Channel {channel} (Error: {e_ch}). Channel ini akan menggunakan fallback data sebelumnya.")
            hasil_channels[channel] = []
    
    # Agregasikan data dari seluruh channel
    aggregated = {}
    for ch, items in hasil_channels.items():
        for r in items:
            key = (r[1], r[2]) # (Item/Merchant, Kategori/TicketName)
            if key not in aggregated:
                aggregated[key] = {"qty": 0, "total": 0, "timestamp": r[0], "lokasi": set()}
            aggregated[key]["qty"] += r[3]
            aggregated[key]["total"] += r[4]
            if len(r) > 5 and r[5]:
                for loc_part in r[5].split(','):
                    loc_clean = loc_part.strip()
                    if loc_clean:
                        aggregated[key]["lokasi"].add(loc_clean)
            
    header = ["Timestamp", "Item", "Kategori", "Qty", "Total", "Lokasi"]
    data_3a_aggregated = [header]
    
    for (item_name, kategori), val in aggregated.items():
        lokasi_str = ", ".join(sorted(val["lokasi"]))
        data_3a_aggregated.append([val["timestamp"], item_name, kategori, val["qty"], val["total"], lokasi_str])
        
    print(f"✅ [3A] Agregasi Selesai. Total {len(data_3a_aggregated)-1} jenis tiket teragregasi.")
    return data_3a_aggregated, hasil_channels, hasil_stsu_channels

def tarik_data_iwm_full(driver, wait, tanggal_target, mode='full'):
    print("\n🚀 [IWM] Membuka IWM...")
    driver.get(IWM_LOGIN_URL)
    
    try:
        user_input = WebDriverWait(driver, 5).until(EC.presence_of_element_located((By.NAME, "username")))
        print("🔑 [IWM] Form login ditemukan, mengisi kredensial...")
        user_input.clear()
        user_input.send_keys(IWM_USER)
        driver.find_element(By.ID, "regularInput").send_keys(IWM_PASS)
        driver.find_element(By.XPATH, "//button[@type='submit']").click()
        time.sleep(3)
    except:
         print("✅ [IWM] Sesi sudah tersimpan (sudah login), lanjut!")
         
    # -------------------------------------------------------------------------
    # TAHAP 1: REKAP PENDAPATAN PERLOKASI (MODE JUMLAH/KUANTITAS)
    # -------------------------------------------------------------------------
    print("🧭 [IWM] Melompat langsung ke URL Laporan -> Rekap Pendapatan Perlokasi (Mode Kuantitas)...")
    driver.get("https://202.129.187.146:6997/ragunan_iwm/index.php?mod=laporan.rekap.perlokasi&sub=rekapPerlokasi&act=view&typ=html")
    time.sleep(3)
    
    print(f"📅 [IWM] Mengubah 'Tampilan' menjadi Jumlah and Mengisi Tanggal ke: {tanggal_target}")
    driver.execute_script(f"""
        let formSearch = document.getElementById('form_search');
        let container = formSearch ? formSearch : document;
        
        // 1. Ubah Dropdown 'Tampilan' menjadi 'Jumlah'
        let selects = container.querySelectorAll('select');
        for(let s of selects) {{
            for(let opt of s.options) {{
                if(opt.text.toLowerCase().includes('jumlah')) {{
                    s.value = opt.value;
                    s.dispatchEvent(new Event('change'));
                    break;
                }}
            }}
        }}
        
        // 2. Isi parameter tanggal pencarian
        let inputs = container.querySelectorAll('input[type="text"], input[type="date"]');
        for(let inp of inputs) {{
            let attr = (inp.name + ' ' + inp.id + ' ' + inp.className).toLowerCase();
            let isDate = attr.includes('tgl') || attr.includes('tanggal') || attr.includes('date') || /^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(inp.value);
            if(isDate) {{
                inp.value = '{tanggal_target}';
            }}
        }}
        
        // 3. Submit data untuk merefresh tabel
        if(formSearch) formSearch.submit();
        else {{
           let cariBtn = Array.from(document.querySelectorAll('button, input[type="button"], input[type="submit"]'))
              .find(el => el.value.toLowerCase().includes('cari') || el.innerText.toLowerCase().includes('cari'));
           if(cariBtn) cariBtn.click();
        }}
    """)
    
    print("⏳ [IWM] Menunggu data Perlokasi dimuat (Mode Kuantitas)...")
    # Wait until the target table is actually loaded
    matrix_qty = []
    for _ in range(30): # Wait up to 30 seconds
        time.sleep(1)
        matrix_qty = driver.execute_script("""
            const tables = document.querySelectorAll('table');
            let targetTable = null;
            for (let t of tables) {
                if (t.textContent.includes('Lokasi') && t.textContent.includes('Karcis Masuk')) {
                    targetTable = t;
                    break;
                }
            }
            if (!targetTable) return [];
            
            const rows = Array.from(targetTable.querySelectorAll('tbody tr, tfoot tr'));
            return rows.map(r => Array.from(r.querySelectorAll('td')).map(td => {
                const i = td.querySelector('input'); return (i ? i.value : td.textContent).trim();
            }));
        """)
        if len(matrix_qty) > 0:
            break
            
    if len(matrix_qty) == 0:
        print("⚠️ [IWM] Tabel Karcis Masuk tidak ditemukan setelah 30 detik!")
    
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    header = ["Timestamp", "Lokasi", "Karcis Anak", "Karcis Dewasa", "Parkir Gol I", "Parkir Gol II", "Parkir Gol III", "Parkir Motor", "Parkir Sepeda", "Total"]
    hasil_qty = [header]
    
    for raw_row in matrix_qty:
        cells = [c.strip() for c in raw_row]
        if not cells: continue
        if len(cells) >= 10 and re.fullmatch(r"\d+", cells[0]): cells = cells[1:]
        if len(cells) >= 2 and re.fullmatch(r"\d+", cells[0]) and not re.fullmatch(r"\d+", cells[1]): cells = cells[1:]
        if len(cells) > 9: cells = cells[:9]
        if len(cells) == 9 and cells[0].strip() != "":
            hasil_qty.append([now, cells[0]] + [clean_number(x) for x in cells[1:9]])
            
    print(f"✅ [IWM] Berhasil tarik {len(hasil_qty)-1} data kuantitas.")
    
    print(f"✅ [IWM] Berhasil tarik {len(hasil_qty)-1} data pengunjung dari IWM.")
    return {"qty": hasil_qty}


def tarik_data_iwm_detail_pos(driver, wait, tanggal_target, cutoff_time=IWM_NIGHT_CUTOFF):
    """
    Menarik data pembanding dari Laporan -> Detail Transaksi Pos (JakCard & New JakCard)
    saat Shift Malam untuk:
    1. Menghitung transaksi Malam Murni (Tanggal Transaksi >= 16:45:00)
    2. Mendeteksi transaksi Siang Susulan / Late Sync (Tanggal Transaksi < 16:45:00 tetapi Tanggal Masuk >= 16:45:00)
    """
    print(f"\n🔍 [IWM DETAIL POS] Membuka Detail Transaksi Pos (Cut-Off Malam: >= {cutoff_time})...")
    driver.get(IWM_DETAIL_POS_URL)
    time.sleep(2.5)

    # Pastikan modul Detail Transaksi Pos sudah termuat di #subcontent-element
    for _ in range(15):
        has_card_select = driver.execute_script("""
            let selects = document.querySelectorAll('select');
            for (let s of selects) {
                for (let opt of s.options) {
                    if (opt.text.trim().toLowerCase() === 'new jakcard') return true;
                }
            }
            return false;
        """)
        if has_card_select:
            break
        driver.execute_script("""
            let link = document.querySelector('a[href*="laporan.detail.pos"]');
            if (link) link.click();
            else if (window.jQuery) {
                window.jQuery('#subcontent-element').load('/ragunan_iwm/index.php?mod=laporan.detail.pos&sub=detailPos&act=view&typ=html&ascomponent=1');
            }
        """)
        time.sleep(1.5)

    def wait_iwm_busy_done(timeout_sec=25):
        for _ in range(int(timeout_sec * 2)):
            time.sleep(0.5)
            done = driver.execute_script("""
                let busy = document.querySelector('.busy-indicator');
                if (busy && window.getComputedStyle(busy).display !== 'none') return false;
                return true;
            """)
            if done:
                return True
        return False

    js_parse_detail_table = """
        const cutoffTime = arguments[0];
        const tables = document.querySelectorAll('table');
        let targetTable = null;
        for (let t of tables) {
            let txt = t.textContent || '';
            if (txt.includes('Tanggal Transaksi') && txt.includes('Trace Number')) {
                targetTable = t;
                break;
            }
        }
        if (!targetTable) return { found: false, rowsCount: 0, items: [] };

        let headers = Array.from(targetTable.querySelectorAll('thead th')).map(th => th.textContent.trim().toUpperCase());
        let idxTglTrx = 2, idxTglMasuk = 3, idxTrace = 7, idxAnak = 8, idxDewasa = 9, idxKend = 10, idxNomKend = 13, idxGate = 18, idxLokasi = 19;
        headers.forEach((h, i) => {
            if (h.includes('TANGGAL TRANSAKSI')) idxTglTrx = i;
            else if (h.includes('TANGGAL MASUK')) idxTglMasuk = i;
            else if (h.includes('TRACE NUMBER')) idxTrace = i;
            else if (h.includes('TRANSAKSI ANAK')) idxAnak = i;
            else if (h.includes('TRANSAKSI DEWASA')) idxDewasa = i;
            else if (h.includes('TRANSAKSI KENDARAAN')) idxKend = i;
            else if (h.includes('NOMINAL KENDARAAN')) idxNomKend = i;
            else if (h === 'GATE') idxGate = i;
            else if (h === 'LOKASI') idxLokasi = i;
        });

        const cleanNum = (s) => {
            let d = String(s || '').replace(/[^\\d]/g, '');
            return d ? parseInt(d, 10) : 0;
        };

        const rows = Array.from(targetTable.querySelectorAll('tbody tr'));
        const items = [];
        for (let r of rows) {
            const tds = Array.from(r.querySelectorAll('td')).map(td => td.textContent.trim());
            if (tds.length < 15) continue;
            const mTrx = (tds[idxTglTrx] || '').match(/(\\d{2}:\\d{2}:\\d{2})/);
            if (!mTrx) continue;
            const mMasuk = (tds[idxTglMasuk] || '').match(/(\\d{2}:\\d{2}:\\d{2})/);
            const jamTrx = mTrx[1];
            const jamMasuk = mMasuk ? mMasuk[1] : jamTrx;
            const trace = tds[idxTrace] || `${jamTrx}_${tds[idxLokasi]}_${tds[0]}`;
            const anak = cleanNum(tds[idxAnak]);
            const dewasa = cleanNum(tds[idxDewasa]);
            const kend = cleanNum(tds[idxKend]);
            const nomKend = cleanNum(tds[idxNomKend]);
            const gate = tds[idxGate] || '';
            const lokasi = tds[idxLokasi] || 'Lainnya';

            // Hanya kirim baris yang merupakan transaksi Malam (>= cutoff) ATAU transaksi Siang yang baru masuk Malam (Late Sync)
            if (jamTrx >= cutoffTime || jamMasuk >= cutoffTime) {
                items.push({
                    trace,
                    jamTrx,
                    jamMasuk,
                    anak,
                    dewasa,
                    kend,
                    nomKend,
                    gate,
                    lokasi
                });
            }
        }
        return { found: true, rowsCount: rows.length, items };
    """

    target_cards = ["JakCard", "New JakCard"]
    collected_items = {}
    any_table_verified = False

    for card_name in target_cards:
        print(f"💳 [IWM DETAIL POS] Memproses Kartu: {card_name} (Tanggal: {tanggal_target})...")
        driver.execute_script("""
            const targetCard = arguments[0];
            const tanggalTarget = arguments[1];
            let formSearch = document.getElementById('form_search');
            let container = formSearch ? formSearch : document;

            // 1. Pilih jenis Kartu
            let selects = container.querySelectorAll('select');
            for (let s of selects) {
                let opts = Array.from(s.options);
                if (opts.some(o => o.text.trim().toLowerCase() === 'new jakcard')) {
                    let match = opts.find(o => o.text.trim().toLowerCase() === targetCard.toLowerCase());
                    if (match) {
                        if (window.jQuery) window.jQuery(s).val(match.value).trigger('change');
                        else {
                            s.value = match.value;
                            s.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    }
                    break;
                }
            }

            // 2. Isi kedua input Tanggal Transaksi (s/d)
            let inputs = container.querySelectorAll('input[type="text"], input[type="date"]');
            for (let inp of inputs) {
                let attr = (inp.name + ' ' + inp.id + ' ' + inp.className).toLowerCase();
                let isDate = attr.includes('tgl') || attr.includes('tanggal') || attr.includes('date') || /^\\d{4}-\\d{2}-\\d{2}$/.test(inp.value);
                if (isDate) {
                    inp.value = tanggalTarget;
                }
            }

            // 3. Klik tombol Cari
            let cariBtn = Array.from(container.querySelectorAll('button, input[type="button"], input[type="submit"]'))
                .find(el => ((el.value || '') + ' ' + (el.innerText || '')).toLowerCase().includes('cari'));
            if (cariBtn) cariBtn.click();
            else if (formSearch) formSearch.submit();
        """, card_name, tanggal_target)

        time.sleep(1.5)
        wait_iwm_busy_done(25)
        time.sleep(1.0)

        # Parse halaman 1 terlebih dahulu sebagai cadangan cepat (karena urutan terbaru ada di halaman 1)
        page1_res = driver.execute_script(js_parse_detail_table, cutoff_time) or {}
        if page1_res.get("found"):
            any_table_verified = True
            for it in page1_res.get("items", []):
                collected_items[it["trace"]] = it

        # Ubah dropdown jumlah data per halaman ke 'Semua' agar semua data (termasuk late sync jam siang) tertangkap sekaligus
        switched_all = driver.execute_script("""
            let selects = document.querySelectorAll('select');
            for (let s of selects) {
                let opts = Array.from(s.options);
                if (opts.some(o => o.text.toLowerCase().includes('data per halaman'))) {
                    let semuaOpt = opts.find(o => o.text.trim().toLowerCase() === 'semua') ||
                                   opts.find(o => o.text.toLowerCase().includes('200'));
                    if (semuaOpt && s.value !== semuaOpt.value) {
                        if (window.jQuery) window.jQuery(s).val(semuaOpt.value).trigger('change');
                        else {
                            s.value = semuaOpt.value;
                            s.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                        if (typeof s.onchange === 'function') s.onchange();
                        return true;
                    }
                }
            }
            return false;
        """)

        if switched_all:
            time.sleep(1.5)
            wait_iwm_busy_done(25)
            time.sleep(1.0)
            full_res = driver.execute_script(js_parse_detail_table, cutoff_time) or {}
            if full_res.get("found"):
                any_table_verified = True
                for it in full_res.get("items", []):
                    collected_items[it["trace"]] = it
                print(f"   -> [{card_name}] Mode 'Semua' aktif: {full_res.get('rowsCount', 0)} baris diperiksa.")
        else:
            print(f"   -> [{card_name}] {page1_res.get('rowsCount', 0)} baris diperiksa.")

    # Klasifikasikan semua transaksi yang terkumpul
    def empty_bucket():
        return {
            "total_pengunjung": 0, "dewasa": 0, "anak": 0,
            "pps": 0, "tsa": 0,
            "motor": 0, "mobil": 0, "bus": 0,
            "bus_gol_1": 0, "bus_gol_2": 0, "sepeda": 0
        }

    def add_row_to_bucket(b, lok_str, anak, dewasa, g1, g2, g3, motor, sepeda):
        lok_l = lok_str.lower()
        if "primata" in lok_l or "schmutzer" in lok_l:
            b["pps"] += (anak + dewasa)
        elif "satwa anak" in lok_l or "children zoo" in lok_l:
            b["tsa"] += (anak + dewasa)
        else:
            b["anak"] += anak
            b["dewasa"] += dewasa
            b["total_pengunjung"] += (anak + dewasa)
        b["bus_gol_1"] += g1
        b["bus_gol_2"] += g2
        b["bus"] += (g1 + g2)
        b["mobil"] += g3
        b["motor"] += motor
        b["sepeda"] += sepeda

    malam_by_lokasi = {}
    late_sync_totals = empty_bucket()
    late_sync_by_hour = {}
    late_sync_by_lokasi = {}
    late_sync_by_slot_masuk = {}

    for trace, it in collected_items.items():
        lok = (it.get("lokasi") or "Lainnya").strip()
        gate = (it.get("gate") or "").upper()
        anak = int(it.get("anak", 0))
        dewasa = int(it.get("dewasa", 0))
        kend = int(it.get("kend", 0))
        nom_kend = int(it.get("nomKend", 0))
        jam_trx = it.get("jamTrx", "00:00:00")
        jam_masuk = it.get("jamMasuk", jam_trx)

        g1 = g2 = g3 = motor = sepeda = 0
        if kend > 0:
            tarif = nom_kend / kend if nom_kend > 0 else 0
            if 0 < tarif <= 1500:
                sepeda = kend
            elif 1500 < tarif <= 4500 or "MOTOR" in gate or "MOTOR" in lok.upper():
                motor = kend
            elif 4500 < tarif <= 9500:
                g3 = kend
            elif 9500 < tarif <= 13500:
                g2 = kend
            elif tarif > 13500:
                g1 = kend
            else:
                if "MOTOR" in (gate + " " + lok.upper()):
                    motor = kend
                else:
                    g3 = kend

        if jam_trx >= cutoff_time:
            # Transaksi Malam Murni (>= 16:45:00)
            if lok not in malam_by_lokasi:
                malam_by_lokasi[lok] = {
                    "lokasi": lok,
                    "karcis_anak": 0, "karcis_dewasa": 0,
                    "parkir_gol_1": 0, "parkir_gol_2": 0, "parkir_gol_3": 0,
                    "parkir_motor": 0, "parkir_sepeda": 0, "total": 0
                }
            ml = malam_by_lokasi[lok]
            ml["karcis_anak"] += anak
            ml["karcis_dewasa"] += dewasa
            ml["parkir_gol_1"] += g1
            ml["parkir_gol_2"] += g2
            ml["parkir_gol_3"] += g3
            ml["parkir_motor"] += motor
            ml["parkir_sepeda"] += sepeda
            ml["total"] += (anak + dewasa + g1 + g2 + g3 + motor + sepeda)
        elif jam_masuk >= cutoff_time:
            # Transaksi Siang (< 16:45:00) yang baru tersinkronisasi saat Shift Malam (>= 16:45:00)
            add_row_to_bucket(late_sync_totals, lok, anak, dewasa, g1, g2, g3, motor, sepeda)

            hour_key = jam_trx[:2] + ":00"
            if hour_key not in late_sync_by_hour:
                late_sync_by_hour[hour_key] = empty_bucket()
            add_row_to_bucket(late_sync_by_hour[hour_key], lok, anak, dewasa, g1, g2, g3, motor, sepeda)

            if lok not in late_sync_by_lokasi:
                late_sync_by_lokasi[lok] = empty_bucket()
            add_row_to_bucket(late_sync_by_lokasi[lok], lok, anak, dewasa, g1, g2, g3, motor, sepeda)

            # Hitung slot 15 menit dari jam_masuk (misal 18:04 -> 18:00)
            try:
                hh = int(jam_masuk[:2])
                mm = (int(jam_masuk[3:5]) // 15) * 15
                slot_key = f"{hh:02d}:{mm:02d}"
            except Exception:
                slot_key = jam_masuk[:5]
            if slot_key not in late_sync_by_slot_masuk:
                late_sync_by_slot_masuk[slot_key] = empty_bucket()
            add_row_to_bucket(late_sync_by_slot_masuk[slot_key], lok, anak, dewasa, g1, g2, g3, motor, sepeda)

    print(
        f"✅ [IWM DETAIL POS] Verifikasi selesai! "
        f"Lokasi Malam (>={cutoff_time}): {len(malam_by_lokasi)} lokasi | "
        f"Data Siang Susulan (Late Sync): {late_sync_totals['total_pengunjung']} pengunjung."
    )
    return {
        "verified": any_table_verified,
        "cutoff_time": cutoff_time,
        "malam_by_lokasi": malam_by_lokasi,
        "late_sync": {
            **late_sync_totals,
            "cutoff_time": cutoff_time,
            "by_hour": late_sync_by_hour,
            "by_lokasi": late_sync_by_lokasi,
            "by_slot_masuk": late_sync_by_slot_masuk
        }
    }

# ==========================================
# 3. LOGIKA REKAP OFFLINE
# ==========================================
def hitung_rekap_siang(data_3a_channels, data_iwm, target_date_str=None):
    online_dewasa = 0
    online_anak = 0
    online_motor = 0
    online_mobil = 0
    online_bus_gol_1 = 0
    online_bus_gol_2 = 0
    online_sepeda = 0
    
    # 3A PPS and TSA attraction ticket counts
    online_pps = 0
    online_tsa = 0
    
    for ch, items in data_3a_channels.items():
        for r in items:
            kategori = (str(r[1]) + " " + str(r[2]) + " " + (str(r[5]) if len(r) > 5 else "")).upper()
            tiket = str(r[2]).upper()
            qty = r[3]
            
            # Accumulate PPS (Pusat Primata Schmutzer) tickets from 3A
            if "PUSAT PRIMATA" in kategori or "SCHMUTZER" in kategori:
                online_pps += qty
                continue
            
            # Accumulate TSA (Taman Satwa Anak) tickets from 3A
            if "TAMAN SATWA" in kategori or ("TSA" in kategori and "KENDARAAN" not in kategori):
                online_tsa += qty
                continue
                
            # Kendaraan 3A (Cek III -> II -> I agar tidak tumpang tindih)
            if "KENDARAAN" in kategori or "PARKIR" in kategori or "MOTOR" in tiket or "MOBIL" in tiket or "BUS" in tiket or "SEPEDA" in tiket:
                if re.search(r'\bGOL(?:ONGAN)?\s*III\b', tiket):
                    online_mobil += qty
                elif re.search(r'\bGOL(?:ONGAN)?\s*II\b', tiket):
                    online_bus_gol_2 += qty
                elif re.search(r'\bGOL(?:ONGAN)?\s*I\b', tiket):
                    online_bus_gol_1 += qty
                elif "BUS BESAR" in tiket or "TRUK BESAR" in tiket or "TRUCK BESAR" in tiket:
                    online_bus_gol_1 += qty
                elif "BUS KECIL" in tiket or "TRUK KECIL" in tiket or "TRUCK KECIL" in tiket or "PICK UP BESAR" in tiket:
                    online_bus_gol_2 += qty
                elif "MOBIL" in tiket or "MINIBUS" in tiket or "MINI BUS" in tiket or "SEDAN" in tiket or "PICK UP KECIL" in tiket:
                    online_mobil += qty
                elif "MOTOR" in tiket or "RODA TIGA" in tiket:
                    online_motor += qty
                elif "SEPEDA" in tiket and "MOTOR" not in tiket:
                    online_sepeda += qty
                continue

            if "DEWASA" in kategori:
                online_dewasa += qty
            elif "ANAK" in kategori:
                online_anak += qty
                
    iwm_anak = 0
    iwm_dewasa = 0
    iwm_motor = 0
    iwm_mobil = 0
    iwm_bus_gol_1 = 0
    iwm_bus_gol_2 = 0
    iwm_sepeda = 0
    
    iwm_pps_anak = 0
    iwm_pps_dewasa = 0
    iwm_tsa_anak = 0
    iwm_tsa_dewasa = 0
    
    for r in data_iwm[1:]:
        lokasi = str(r[1])
        if lokasi.lower().strip() == "total":
            continue
        k_anak = clean_number(str(r[2]))
        k_dewasa = clean_number(str(r[3]))
        p_gol_1 = clean_number(str(r[4]))
        p_gol_2 = clean_number(str(r[5]))
        p_gol_3 = clean_number(str(r[6]))
        p_motor = clean_number(str(r[7]))
        p_sepeda = clean_number(str(r[8]))
        
        lokasi_lower = lokasi.lower()
        if "primata" in lokasi_lower or "schmutzer" in lokasi_lower:
            iwm_pps_anak += k_anak
            iwm_pps_dewasa += k_dewasa
        elif "satwa anak" in lokasi_lower or "children zoo" in lokasi_lower:
            iwm_tsa_anak += k_anak
            iwm_tsa_dewasa += k_dewasa
        else:
            iwm_anak += k_anak
            iwm_dewasa += k_dewasa
            
        iwm_motor += p_motor
        iwm_mobil += p_gol_3
        iwm_bus_gol_1 += p_gol_1
        iwm_bus_gol_2 += p_gol_2
        iwm_sepeda += p_sepeda
        
    net_anak = iwm_anak + online_anak
    net_dewasa = iwm_dewasa + online_dewasa
    total_visitors = net_anak + net_dewasa
    
    # PPS = IWM_PPS + 3A_PPS
    total_pps = iwm_pps_anak + iwm_pps_dewasa + online_pps
    # TSA = IWM_TSA + 3A_TSA
    total_tsa = iwm_tsa_anak + iwm_tsa_dewasa + online_tsa
    
    now = datetime.now()
    # Round down to the nearest 15-minute interval
    minute_rounded = (now.minute // 15) * 15
    now = now.replace(minute=minute_rounded, second=0, microsecond=0)
    
    try:
        tgl_obj = datetime.strptime(target_date_str, "%Y-%m-%d") if target_date_str else now
    except:
        tgl_obj = now
        
    hari_dict = {0: 'Senin', 1: 'Selasa', 2: 'Rabu', 3: 'Kamis', 4: 'Jumat', 5: 'Sabtu', 6: 'Minggu'}
    bulan_dict = {1: 'Januari', 2: 'Februari', 3: 'Maret', 4: 'April', 5: 'Mei', 6: 'Juni', 7: 'Juli', 8: 'Agustus', 9: 'September', 10: 'Oktober', 11: 'November', 12: 'Desember'}
    
    update_str = f"{hari_dict[tgl_obj.weekday()]}, {tgl_obj.strftime('%d')} {bulan_dict[tgl_obj.month]} {tgl_obj.strftime('%Y')} pukul {now.strftime('%H:%M')} WIB"
    tanggal_str = f"{hari_dict[tgl_obj.weekday()]}, {bulan_dict[tgl_obj.month]} {tgl_obj.strftime('%d')}, {tgl_obj.strftime('%Y')}"
    
    return {
        "total_pengunjung": total_visitors,
        "motor": iwm_motor + online_motor,
        "mobil": iwm_mobil + online_mobil,
        "bus": iwm_bus_gol_1 + iwm_bus_gol_2 + online_bus_gol_1 + online_bus_gol_2,
        "sepeda": iwm_sepeda + online_sepeda,
        "pps": total_pps,
        "tsa": total_tsa,
        "update_str": update_str,
        "tanggal_str": tanggal_str,
        "jam_str": now.strftime("%H:%M:%S"),
        "anak": net_anak,
        "dewasa": net_dewasa,
        "bus_gol_1": iwm_bus_gol_1 + online_bus_gol_1,
        "bus_gol_2": iwm_bus_gol_2 + online_bus_gol_2
    }

def hitung_rekap_malam(data_3a_channels, data_iwm, rekap_siang=None, target_date_str=None):
    # Hitung total kumulatif malam (total seharian)
    cum = hitung_rekap_siang(data_3a_channels, data_iwm, target_date_str)
    
    if not rekap_siang:
        print("⚠️ [REKAP] Data siang tidak ditemukan di JSON lokal. Menggunakan data kumulatif sebagai net malam.")
        rekap_siang = {}

    net_anak = max(0, cum["anak"] - rekap_siang.get("anak", 0))
    net_dewasa = max(0, cum["dewasa"] - rekap_siang.get("dewasa", 0))
    total_visitors = net_anak + net_dewasa
    
    now = datetime.now()
    # Round down to the nearest 15-minute interval
    minute_rounded = (now.minute // 15) * 15
    now = now.replace(minute=minute_rounded, second=0, microsecond=0)
    
    try:
        tgl_obj = datetime.strptime(target_date_str, "%Y-%m-%d") if target_date_str else now
    except:
        tgl_obj = now
        
    hari_dict = {0: 'Senin', 1: 'Selasa', 2: 'Rabu', 3: 'Kamis', 4: 'Jumat', 5: 'Sabtu', 6: 'Minggu'}
    bulan_dict = {1: 'Januari', 2: 'Februari', 3: 'Maret', 4: 'April', 5: 'Mei', 6: 'Juni', 7: 'Juli', 8: 'Agustus', 9: 'September', 10: 'Oktober', 11: 'November', 12: 'Desember'}
    
    update_str = f"{hari_dict[tgl_obj.weekday()]}, {tgl_obj.strftime('%d')} {bulan_dict[tgl_obj.month]} {tgl_obj.strftime('%Y')} pukul {now.strftime('%H:%M')} WIB"
    tanggal_str = f"{hari_dict[tgl_obj.weekday()]}, {bulan_dict[tgl_obj.month]} {tgl_obj.strftime('%d')}, {tgl_obj.strftime('%Y')}"
    
    return {
        "total_pengunjung": total_visitors,
        "motor": max(0, cum["motor"] - rekap_siang.get("motor", 0)),
        "mobil": max(0, cum["mobil"] - rekap_siang.get("mobil", 0)),
        "bus": max(0, cum["bus"] - rekap_siang.get("bus", 0)),
        "sepeda": max(0, cum["sepeda"] - rekap_siang.get("sepeda", 0)),
        "pps": max(0, cum["pps"] - rekap_siang.get("pps", 0)),
        "tsa": max(0, cum["tsa"] - rekap_siang.get("tsa", 0)),
        "update_str": update_str,
        "tanggal_str": tanggal_str,
        "jam_str": now.strftime("%H:%M:%S"),
        "anak": net_anak,
        "dewasa": net_dewasa,
        "bus_gol_1": max(0, cum.get("bus_gol_1", 0) - rekap_siang.get("bus_gol_1", 0)),
        "bus_gol_2": max(0, cum.get("bus_gol_2", 0) - rekap_siang.get("bus_gol_2", 0))
    }


# ==========================================
# 3B. GENERATE GAMBAR INFOGRAFIS & KIRIM EMAIL OTOMATIS (10:00, 12:00, 16:30 -> 17:00)
# ==========================================
DEFAULT_EMAIL_RECIPIENTS = ["alfaditmr@gmail.com", "lilopambudi1300@gmail.com"]


def file_to_data_url(rel_path: str, mime: str = "image/png") -> str:
    if not os.path.exists(rel_path):
        return ""
    try:
        with open(rel_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        return f"data:{mime};base64,{b64}"
    except Exception:
        return ""


def ambil_cuaca_ragunan():
    try:
        url = "https://api.open-meteo.com/v1/forecast?latitude=-6.3122&longitude=106.8206&current_weather=true"
        req = urllib.request.Request(url, headers={"User-Agent": "TMR-Scraper/2.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        cw = d.get("current_weather", {})
        temp = round(float(cw.get("temperature", 29)))
        code = int(cw.get("weathercode", 2))
        desc = "Sunny / Cerah"
        icon = "☀️"
        if 1 <= code <= 3:
            desc, icon = "Cloudy / Berawan", "⛅"
        elif 45 <= code <= 48:
            desc, icon = "Fog / Kabut", "🌫️"
        elif 51 <= code <= 67:
            desc, icon = "Light Rain / Hujan Ringan", "🌦️"
        elif 80 <= code <= 82:
            desc, icon = "Heavy Rain / Hujan Deras", "🌧️"
        elif code >= 95:
            desc, icon = "Thunderstorm / Badai Petir", "⛈️"
        return {"temp": temp, "desc": desc, "icon": icon}
    except Exception:
        return {"temp": 29, "desc": "Cloudy / Berawan", "icon": "⛅"}


def render_dan_kirim_email_laporan(driver, db_client, target_date_str, snap_time, rekap_siang_data, existing, force_send=False):
    """
    Membuat gambar laporan infografis (format identik menu Laporan WA) dan mengirimkannya
    ke alfaditmr@gmail.com & lilopambudi1300@gmail.com pada jadwal:
    - Pukul 10:00 WIB (tertulis pukul 10:00 WIB)
    - Pukul 12:00 WIB (tertulis pukul 12:00 WIB)
    - Pukul 16:45 WIB (data siang akhir pukul 16:45, tertulis pukul 17:00 WIB di laporan)
    - Laporan Data Malam:
      * Selasa - Jumat pukul 22:00 WIB (tertulis pukul 22:00 WIB, murni data Shift Malam)
      * Sabtu pukul 21:00 WIB (tertulis pukul 21:00 WIB, murni data Shift Malam)
    """
    sent_list = existing.get("email_reports_sent", [])
    if not isinstance(sent_list, list):
        sent_list = []

    try:
        tgl_obj_chk = datetime.strptime(target_date_str, "%Y-%m-%d")
    except Exception:
        tgl_obj_chk = datetime.now()
    wday = tgl_obj_chk.weekday()  # 0=Senin, 1=Selasa..4=Jumat, 5=Sabtu, 6=Minggu
    malam_target_hm = "21:00" if wday == 5 else ("22:00" if 1 <= wday <= 4 else None)
    malam_slot_key = f"malam_{malam_target_hm}" if malam_target_hm else None

    slot_id = None
    display_jam = None
    is_malam_report = False

    if "10:00" <= snap_time < "12:00" and "10:00" not in sent_list:
        slot_id = "10:00"
        display_jam = "10:00"
    elif "12:00" <= snap_time < "16:45" and "12:00" not in sent_list:
        slot_id = "12:00"
        display_jam = "12:00"
    elif snap_time >= "16:45" and "16:45" not in sent_list and "17:00" not in sent_list:
        slot_id = "16:45"
        display_jam = "17:00"  # Data siang akhir 16:45 ditampilkan sebagai pukul 17:00 WIB sesuai permintaan
    elif malam_target_hm and malam_slot_key and snap_time >= malam_target_hm and malam_slot_key not in sent_list and isinstance(existing.get("malam"), dict):
        slot_id = malam_slot_key
        display_jam = malam_target_hm
        is_malam_report = True
    elif force_send:
        if malam_target_hm and snap_time >= malam_target_hm and isinstance(existing.get("malam"), dict):
            slot_id = malam_slot_key or snap_time
            display_jam = malam_target_hm
            is_malam_report = True
        else:
            slot_id = snap_time
            display_jam = "17:00" if snap_time >= "16:45" else snap_time

    if not slot_id or not display_jam:
        return False

    # Pilih sumber data sesuai jenis laporan (Shift Malam untuk laporan malam, Shift Siang untuk 10:00/12:00/16:45)
    if is_malam_report:
        malam_obj = existing.get("malam", {}) if isinstance(existing.get("malam"), dict) else {}
        metrics_source = dict(malam_obj.get("rekap") or {})
        malam_hist = malam_obj.get("history", [])
        if isinstance(malam_hist, list) and len(malam_hist) > 0:
            candidates_m = [h for h in malam_hist if isinstance(h, dict) and str(h.get("jam", "")) <= display_jam]
            if candidates_m:
                candidates_m.sort(key=lambda x: str(x.get("jam", "")))
                chosen_m = candidates_m[-1]
                if display_jam == "22:00" and int(metrics_source.get("total_pengunjung", 0)) >= int(chosen_m.get("total_pengunjung", 0)):
                    pass
                else:
                    metrics_source = chosen_m
    else:
        metrics_source = dict(rekap_siang_data or {})
        siang_hist = existing.get("siang", {}).get("history", []) if isinstance(existing.get("siang"), dict) else []
        if isinstance(siang_hist, list) and len(siang_hist) > 0:
            cut_hm = "10:15" if slot_id == "10:00" else ("12:15" if slot_id == "12:00" else "16:45")
            candidates = [h for h in siang_hist if isinstance(h, dict) and str(h.get("jam", "")) <= cut_hm]
            if candidates:
                candidates.sort(key=lambda x: str(x.get("jam", "")))
                chosen_snap = candidates[-1]
                # Untuk 16:45, gunakan yang nilai pengunjungnya tertinggi antara rekap siang akhir dan snapshot 16:45
                if slot_id == "16:45" and int(metrics_source.get("total_pengunjung", 0)) >= int(chosen_snap.get("total_pengunjung", 0)):
                    pass
                else:
                    metrics_source = chosen_snap

    # Salin metrics_source agar data mentah/asli di existing tidak pernah termodifikasi
    metrics_source = dict(metrics_source or {})

    # Terapkan koreksi/edit data aktif dari Firestore (report_settings/adj_*) khusus untuk tampilan laporan
    if db_client:
        try:
            adj_shift = "malam" if is_malam_report else "siang"
            adj_cutoff = display_jam if is_malam_report else ("10:00" if slot_id == "10:00" else ("12:00" if slot_id == "12:00" else "16:45"))
            deltas = {
                "dewasa": 0, "anak": 0, "sepeda": 0, "motor": 0,
                "mobil": 0, "bus": 0, "tsa": 0, "pps": 0
            }
            applied_adj_count = 0
            for adj_doc in db_client.collection("report_settings").stream():
                if not str(adj_doc.id).startswith("adj_"):
                    continue
                adj = adj_doc.to_dict() or {}
                if adj.get("date") != target_date_str or adj.get("shift") != adj_shift:
                    continue
                eff_from = str(adj.get("effectiveFrom") or "00:00")
                if eff_from > "00:00" and eff_from > adj_cutoff:
                    continue
                qty = int(adj.get("quantity") or 0)
                if qty == 0:
                    continue
                mode = adj.get("mode")
                if mode == "transfer":
                    from_cat = adj.get("fromCategory")
                    to_cat = adj.get("toCategory")
                    if from_cat in deltas:
                        deltas[from_cat] -= abs(qty)
                    if to_cat in deltas:
                        deltas[to_cat] += abs(qty)
                    applied_adj_count += 1
                elif mode == "manual":
                    cat = adj.get("category")
                    if cat in deltas:
                        deltas[cat] += qty
                        applied_adj_count += 1

            if applied_adj_count > 0:
                base_dewasa = int(metrics_source.get("dewasa", 0) or 0)
                base_anak = int(metrics_source.get("anak", 0) or 0)
                base_total = int(metrics_source.get("total_pengunjung", 0) or 0)
                new_dewasa = max(0, base_dewasa + deltas["dewasa"])
                new_anak = max(0, base_anak + deltas["anak"])
                diff_people = (new_dewasa - base_dewasa) + (new_anak - base_anak)
                metrics_source["dewasa"] = new_dewasa
                metrics_source["anak"] = new_anak
                metrics_source["total_pengunjung"] = max(0, base_total + diff_people)
                for k in ("sepeda", "motor", "mobil", "bus", "tsa", "pps"):
                    metrics_source[k] = max(0, int(metrics_source.get(k, 0) or 0) + deltas[k])
                print(f"✏️ [EMAIL REPORT] {applied_adj_count} koreksi data aktif diterapkan pada laporan {adj_shift} ({target_date_str}).")
        except Exception as e_adj:
            print(f"⚠️ [EMAIL REPORT] Gagal membaca koreksi data dari Firestore: {e_adj}")

    print(f"\n📧 [EMAIL REPORT] Menyiapkan laporan infografis untuk slot data {slot_id} (Tampil di laporan: pukul {display_jam} WIB)...")

    # 1. Ambil pengaturan foto satwa pilihan (siang & nokturnal malam), tema, posisi kanan, & penerima dari Firestore
    photo_data_url = ""
    photo_offset_x = 0
    photo_offset_y = 0
    photo_zoom = 1.0
    photo_fit_mode = "contain_right"
    report_theme = "auto"
    recipients = list(DEFAULT_EMAIL_RECIPIENTS)

    def _resolve_photo_src(src_str):
        if not src_str:
            return ""
        if src_str.startswith("data:image/"):
            return src_str
        if src_str.startswith("http://") or src_str.startswith("https://"):
            try:
                req_img = urllib.request.Request(src_str, headers={"User-Agent": "TMR-Scraper/2.0"})
                with urllib.request.urlopen(req_img, timeout=10) as r_img:
                    b64_img = base64.b64encode(r_img.read()).decode("ascii")
                    return f"data:image/jpeg;base64,{b64_img}"
            except Exception:
                return ""
        if src_str.startswith("/"):
            local_p = os.path.join("public", *src_str.lstrip("/").split("/"))
            mime = "image/png" if local_p.endswith(".png") else "image/jpeg"
            return file_to_data_url(local_p, mime)
        return ""

    if db_client:
        try:
            doc_snap = db_client.collection("report_settings").document("config").get()
            if doc_snap.exists:
                cfg = doc_snap.to_dict() or {}
                report_theme = cfg.get("report_theme") or "auto"
                if is_malam_report:
                    src = cfg.get("selected_night_photo_src", "")
                    photo_data_url = _resolve_photo_src(src)
                else:
                    src = cfg.get("selected_photo_src", "")
                    photo_data_url = _resolve_photo_src(src)
                photo_offset_x = float(cfg.get("photo_offset_x", 0) or 0)
                photo_offset_y = float(cfg.get("photo_offset_y", 0) or 0)
                photo_zoom = float(cfg.get("photo_zoom", 1.0) or 1.0)
                photo_fit_mode = cfg.get("photo_fit_mode") or "contain_right"
                extra_rec = cfg.get("email_recipients")
                if isinstance(extra_rec, list):
                    for r_email in extra_rec:
                        if r_email and "@" in str(r_email) and r_email not in recipients:
                            recipients.append(str(r_email).strip())
        except Exception as e_cfg:
            print(f"⚠️ [EMAIL REPORT] Gagal membaca report_settings dari Firestore: {e_cfg}")

    if not photo_data_url:
        if is_malam_report:
            photo_data_url = (
                file_to_data_url(os.path.join("public", "nokturnal", "macan-tutul-jawa.jpg"), "image/jpeg")
                or file_to_data_url(os.path.join("public", "harimau.jpg"), "image/jpeg")
            )
        else:
            photo_data_url = (
                file_to_data_url(os.path.join("public", "chimpanzee_sidebar.png"), "image/png")
                or file_to_data_url(os.path.join("public", "harimau.jpg"), "image/jpeg")
            )

    is_dark_theme = (report_theme == "dark") or (report_theme == "auto" and bool(is_malam_report))

    logo_dki_url = file_to_data_url(os.path.join("public", "logo-dki.png"), "image/png")
    logo_ragunan_url = (
        file_to_data_url(os.path.join("public", "logo-ragunan.png"), "image/png")
        or file_to_data_url(os.path.join("public", "logo-tmr.png"), "image/png")
        or file_to_data_url(os.path.join("public", "logotmr.png"), "image/png")
        or file_to_data_url("logo-tmr.png", "image/png")
    )
    weather = ambil_cuaca_ragunan()

    # Format baris tanggal & jam laporan
    try:
        tgl_obj = datetime.strptime(target_date_str, "%Y-%m-%d")
    except Exception:
        tgl_obj = datetime.now()
    hari_dict = {0: 'Senin', 1: 'Selasa', 2: 'Rabu', 3: 'Kamis', 4: 'Jumat', 5: 'Sabtu', 6: 'Minggu'}
    bulan_dict = {1: 'Januari', 2: 'Februari', 3: 'Maret', 4: 'April', 5: 'Mei', 6: 'Juni', 7: 'Juli', 8: 'Agustus', 9: 'September', 10: 'Oktober', 11: 'November', 12: 'Desember'}
    title_line = f"{hari_dict[tgl_obj.weekday()]}, {tgl_obj.strftime('%d')} {bulan_dict[tgl_obj.month]} {tgl_obj.strftime('%Y')} pukul {display_jam} WIB"

    # 2. Render gambar PNG berukuran 1000x600 menggunakan Canvas di Headless Chrome
    driver.set_script_timeout(25)
    driver.get("about:blank")
    render_payload = {
        "titleLine": title_line,
        "isMalam": bool(is_malam_report),
        "isDarkTheme": bool(is_dark_theme),
        "headingText": "DATA PENGUNJUNG RAGUNAN MALAM" if is_malam_report else "DATA PENGUNJUNG",
        "dewasa": int(metrics_source.get("dewasa", 0)),
        "anak": int(metrics_source.get("anak", 0)),
        "total": int(metrics_source.get("total_pengunjung", 0)),
        "sepeda": int(metrics_source.get("sepeda", 0)),
        "motor": int(metrics_source.get("motor", 0)),
        "mobil": int(metrics_source.get("mobil", 0)),
        "bus": int(metrics_source.get("bus", 0)),
        "tsa": int(metrics_source.get("tsa", 0)),
        "pps": int(metrics_source.get("pps", 0)),
        "weatherText": f"{weather['temp']}° C - {weather['desc']}",
        "weatherIcon": weather["icon"],
        "photoSrc": photo_data_url,
        "photoOffsetX": photo_offset_x,
        "photoOffsetY": photo_offset_y,
        "photoZoom": photo_zoom,
        "photoFitMode": photo_fit_mode,
        "logoDki": logo_dki_url,
        "logoRagunan": logo_ragunan_url
    }

    data_url_png = driver.execute_async_script("""
        const cfg = arguments[0];
        const done = arguments[1];

        try {
            const canvas = document.createElement('canvas');
            const W = 1000, H = 600;
            canvas.width = W;
            canvas.height = H;
            const ctx = canvas.getContext('2d');

            const fmt = (n) => new Intl.NumberFormat('en-US').format(n || 0);
            const loadImg = (src) => new Promise((res) => {
                if (!src) return res(null);
                let settled = false;
                const finish = (val) => {
                    if (!settled) {
                        settled = true;
                        res(val);
                    }
                };
                const timer = setTimeout(() => finish(null), 5000);
                const i = new Image();
                i.onload = () => { clearTimeout(timer); finish(i); };
                i.onerror = () => { clearTimeout(timer); finish(null); };
                i.src = src;
            });

            const roundRect = (x, y, w, h, r) => {
                ctx.beginPath();
                ctx.moveTo(x + r, y);
                ctx.arcTo(x + w, y, x + w, y + h, r);
                ctx.arcTo(x + w, y + h, x, y + h, r);
                ctx.arcTo(x, y + h, x, y, r);
                ctx.arcTo(x, y, x + w, y, r);
                ctx.closePath();
            };

            const drawPill = (cx, y, w, h, color, text, fontSize = 26) => {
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
                ctx.font = `800 ${fontSize}px Arial, sans-serif`;
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText(text, cx, y + h / 2 + 1);
            };

            const drawEmoji = (emoji, cx, cy, size) => {
                ctx.font = `${size}px "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", Arial, sans-serif`;
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillStyle = '#000';
                ctx.fillText(emoji, cx, cy);
            };

            const drawLabel = (text, cx, y, color = '#4a3a22') => {
                ctx.font = '800 25px Arial, sans-serif';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillStyle = color;
                ctx.fillText(text, cx, y);
            };

            Promise.all([loadImg(cfg.photoSrc), loadImg(cfg.logoDki), loadImg(cfg.logoRagunan)]).then(([bgImg, dkiImg, ragunanImg]) => {
                try {
                    const isDark = !!cfg.isDarkTheme;
                    if (isDark) {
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

                    // Gambar satwa khusus di area sebelah kanan (x: 470..1000) agar tidak terpotong
                    if (bgImg && bgImg.width > 0 && bgImg.height > 0) {
                        const rightZoneX = 470;
                        const rightZoneW = W - rightZoneX;
                        const rightZoneH = H;

                        ctx.save();
                        const bgScale = Math.max(rightZoneW / bgImg.width, rightZoneH / bgImg.height) * 1.15;
                        const bgW = bgImg.width * bgScale;
                        const bgH = bgImg.height * bgScale;
                        ctx.filter = isDark ? 'blur(18px) brightness(0.62)' : 'blur(18px) brightness(0.92)';
                        ctx.drawImage(bgImg, rightZoneX + (rightZoneW - bgW) / 2, (rightZoneH - bgH) / 2, bgW, bgH);
                        ctx.restore();

                        ctx.save();
                        let baseScale;
                        if (cfg.photoFitMode === 'contain_right') {
                            baseScale = Math.min(rightZoneW / bgImg.width, rightZoneH / bgImg.height);
                            if (bgImg.width / bgImg.height > 1.25) {
                                baseScale = Math.min((rightZoneW * 1.18) / bgImg.width, rightZoneH / bgImg.height);
                            } else {
                                baseScale = Math.max(baseScale, Math.min(rightZoneW / bgImg.width, rightZoneH / bgImg.height) * 1.04);
                            }
                        } else {
                            baseScale = Math.max(rightZoneW / bgImg.width, rightZoneH / bgImg.height);
                        }
                        const finalScale = baseScale * (cfg.photoZoom || 1.0);
                        const dw = bgImg.width * finalScale;
                        const dh = bgImg.height * finalScale;
                        const rightCenterX = rightZoneX + rightZoneW / 2 + 10;
                        let dx = rightCenterX - dw / 2 + (cfg.photoOffsetX || 0);
                        if (dx + dw < W && dw >= rightZoneW) {
                            dx = W - dw + (cfg.photoOffsetX || 0);
                        }
                        const dy = (H - dh) / 2 + (cfg.photoOffsetY || 0);
                        ctx.drawImage(bgImg, dx, dy, dw, dh);
                        ctx.restore();
                    }

                    const grad = ctx.createLinearGradient(0, 0, W, 0);
                    if (isDark) {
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

                    if (isDark) {
                        ctx.save();
                        const moonGlow = ctx.createRadialGradient(260, 75, 10, 260, 75, 290);
                        moonGlow.addColorStop(0, 'rgba(56, 189, 248, 0.12)');
                        moonGlow.addColorStop(0.55, 'rgba(250, 204, 21, 0.05)');
                        moonGlow.addColorStop(1, 'rgba(8, 14, 31, 0)');
                        ctx.fillStyle = moonGlow;
                        ctx.fillRect(0, 0, 560, 360);

                        const stars = [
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

                    // Panji DKI
                    ctx.fillStyle = '#f5b400';
                    ctx.beginPath();
                    ctx.moveTo(42, 0); ctx.lineTo(138, 0); ctx.lineTo(138, 110); ctx.lineTo(90, 132); ctx.lineTo(42, 110);
                    ctx.closePath(); ctx.fill();

                    ctx.fillStyle = isDark ? '#0f172a' : '#1e293b';
                    ctx.beginPath();
                    ctx.moveTo(47, 0); ctx.lineTo(133, 0); ctx.lineTo(133, 105); ctx.lineTo(90, 125); ctx.lineTo(47, 105);
                    ctx.closePath(); ctx.fill();

                    if (dkiImg && dkiImg.width > 0 && dkiImg.height > 0) {
                        const lh = 76;
                        const lw = (dkiImg.width / dkiImg.height) * lh;
                        ctx.drawImage(dkiImg, 90 - lw / 2, 18, lw, lh);
                    }

                    // Judul (khusus Laporan Data Malam: DATA PENGUNJUNG RAGUNAN MALAM)
                    const isMalam = !!cfg.isMalam;
                    const headingText = cfg.headingText || (isMalam ? 'DATA PENGUNJUNG RAGUNAN MALAM' : 'DATA PENGUNJUNG');
                    ctx.textAlign = 'left';
                    ctx.textBaseline = 'alphabetic';
                    let headingSize = isMalam ? 22 : 33;
                    ctx.font = `900 ${headingSize}px Arial, sans-serif`;
                    if (isMalam) {
                        while (ctx.measureText(headingText).width > (isDark ? 356 : 382) && headingSize > 15.5) {
                            headingSize -= 0.5;
                            ctx.font = `900 ${headingSize}px Arial, sans-serif`;
                        }
                    }
                    ctx.save();
                    if (isDark) {
                        ctx.shadowColor = 'rgba(74, 222, 128, 0.35)';
                        ctx.shadowBlur = 10;
                        ctx.lineWidth = isMalam ? 5 : 6;
                        ctx.strokeStyle = '#071124';
                        ctx.strokeText(headingText, 172, 56);
                        ctx.fillStyle = '#4ade80';
                        ctx.fillText(headingText, 172, 56);
                        const titleW = ctx.measureText(headingText).width;
                        ctx.shadowBlur = 0;
                        drawEmoji('🌙', Math.min(542, 172 + titleW + 16), 47, 21);
                    } else {
                        ctx.lineWidth = isMalam ? 5.5 : 7;
                        ctx.strokeStyle = '#ffffff';
                        ctx.strokeText(headingText, 172, 56);
                        ctx.fillStyle = '#3b8728';
                        ctx.fillText(headingText, 172, 56);
                    }
                    ctx.restore();

                    // Badge tanggal
                    roundRect(172, 72, 376, 40, 8);
                    if (isDark) {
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
                    ctx.strokeStyle = isDark ? '#fde68a' : '#4a3520';
                    ctx.stroke();
                    ctx.setLineDash([]);
                    ctx.fillStyle = '#ffffff';
                    ctx.font = '700 16.5px Arial, sans-serif';
                    ctx.textAlign = 'center';
                    ctx.textBaseline = 'middle';
                    ctx.fillText(cfg.titleLine, 360, 93);

                    const labelColor = isDark ? '#f1f5f9' : '#4a3a22';

                    // Dewasa & Anak
                    drawEmoji('🐅', 96, 182, 66);
                    drawLabel('Dewasa', 96, 238, labelColor);
                    drawPill(96, 258, 118, 36, isDark ? '#9333ea' : '#883997', fmt(cfg.dewasa), 25);

                    drawEmoji('🐯', 228, 182, 66);
                    drawLabel('Anak', 228, 238, labelColor);
                    drawPill(228, 258, 110, 36, isDark ? '#9333ea' : '#883997', fmt(cfg.anak), 25);

                    // TOTAL
                    roundRect(338, 164, 130, 36, 4);
                    ctx.fillStyle = isDark ? '#b45309' : '#754c24';
                    ctx.fill();
                    ctx.fillStyle = '#ffffff';
                    ctx.font = '900 27px Arial, sans-serif';
                    ctx.textAlign = 'center';
                    ctx.textBaseline = 'middle';
                    ctx.fillText('TOTAL', 403, 183);

                    ctx.save();
                    if (isDark) {
                        ctx.shadowColor = 'rgba(132, 204, 22, 0.32)';
                        ctx.shadowBlur = 14;
                    }
                    roundRect(306, 200, 194, 58, 4);
                    ctx.fillStyle = isDark ? '#65a30d' : '#7ab81d';
                    ctx.fill();
                    ctx.restore();
                    ctx.fillStyle = '#ffffff';
                    ctx.font = '900 45px Arial, sans-serif';
                    ctx.textAlign = 'center';
                    ctx.textBaseline = 'middle';
                    ctx.fillText(fmt(cfg.total), 403, 231);

                    // Kendaraan
                    drawEmoji('🚲', 88, 334, 52);
                    drawLabel('Sepeda', 88, 388, labelColor);
                    drawPill(88, 406, 98, 34, isDark ? '#dc2626' : '#c9403e', fmt(cfg.sepeda), 23);

                    drawEmoji('🏍️', 208, 334, 52);
                    drawLabel('Motor', 208, 388, labelColor);
                    drawPill(208, 406, 108, 34, isDark ? '#ea580c' : '#ec654f', fmt(cfg.motor), 23);

                    drawEmoji('🚗', 330, 334, 52);
                    drawLabel('Mobil', 330, 388, labelColor);
                    drawPill(330, 406, 108, 34, isDark ? '#d97706' : '#f2b622', fmt(cfg.mobil), 23);

                    drawEmoji('🚌', 448, 334, 52);
                    drawLabel('Bus', 448, 388, labelColor);
                    drawPill(448, 406, 96, 34, isDark ? '#65a30d' : '#8cc63f', fmt(cfg.bus), 23);

                    // Garis pemisah
                    ctx.save();
                    ctx.setLineDash([4, 4]);
                    ctx.lineWidth = 2;
                    ctx.strokeStyle = isDark ? '#4ade80' : '#8cc63f';
                    ctx.beginPath();
                    for (let x = 36; x <= 465; x += 4) {
                        const y = 464 + Math.sin((x - 36) / 8) * 2.5;
                        if (x === 36) ctx.moveTo(x, y);
                        else ctx.lineTo(x, y);
                    }
                    ctx.stroke();
                    ctx.restore();

                    // TSA & PPS
                    roundRect(74, 480, 140, 34, 17);
                    ctx.fillStyle = isDark ? '#d97706' : '#f5a028';
                    ctx.fill();
                    drawEmoji('🐊', 94, 497, 18);
                    ctx.fillStyle = '#ffffff';
                    ctx.font = '800 19px Arial, sans-serif';
                    ctx.textAlign = 'center';
                    ctx.textBaseline = 'middle';
                    ctx.fillText(fmt(cfg.tsa), 144, 498);
                    ctx.beginPath(); ctx.arc(196, 497, 13, 0, Math.PI * 2); ctx.fillStyle = '#ffffff'; ctx.fill();
                    ctx.fillStyle = '#4a3a22'; ctx.font = '900 10px Arial, sans-serif'; ctx.fillText('TSA', 196, 498);

                    roundRect(260, 480, 140, 34, 17);
                    ctx.fillStyle = isDark ? '#d97706' : '#f5a028';
                    ctx.fill();
                    ctx.beginPath(); ctx.arc(278, 497, 13, 0, Math.PI * 2); ctx.fillStyle = '#ffffff'; ctx.fill();
                    ctx.fillStyle = '#4a3a22'; ctx.font = '900 10px Arial, sans-serif'; ctx.textAlign = 'center'; ctx.fillText('PPS', 278, 498);
                    ctx.fillStyle = '#ffffff'; ctx.font = '800 19px Arial, sans-serif'; ctx.fillText(fmt(cfg.pps), 330, 498);
                    drawEmoji('🦍', 380, 497, 18);

                    // Kotak Keterangan Cuaca (Rapi & rata tengah dinamis)
                    ctx.font = '800 15.5px Arial, sans-serif';
                    const textW = ctx.measureText(cfg.weatherText).width;
                    const wBoxW = Math.max(326, Math.min(430, Math.round(textW + 88)));
                    const wBoxH = 48;
                    const wBoxX = Math.max(38, Math.round(237 - wBoxW / 2));
                    const wBoxY = 532;

                    roundRect(wBoxX, wBoxY, wBoxW, wBoxH, 12);
                    ctx.fillStyle = isDark ? 'rgba(15, 23, 42, 0.92)' : '#ffffff';
                    ctx.fill();
                    ctx.lineWidth = isDark ? 2.5 : 3;
                    ctx.strokeStyle = isDark ? '#4ade80' : '#99c24d';
                    ctx.stroke();

                    const iconCx = wBoxX + 32;
                    const iconCy = wBoxY + wBoxH / 2;
                    ctx.beginPath();
                    ctx.arc(iconCx, iconCy, 17, 0, Math.PI * 2);
                    ctx.fillStyle = isDark ? 'rgba(56, 189, 248, 0.16)' : '#f0f9ff';
                    ctx.fill();
                    const wIconDisp = (isDark && (!cfg.weatherIcon || cfg.weatherIcon === '☀️')) ? '🌙' : cfg.weatherIcon;
                    drawEmoji(wIconDisp, iconCx, iconCy + 1, 21);

                    ctx.fillStyle = isDark ? '#f8fafc' : '#1f2937';
                    ctx.font = '800 15.5px Arial, sans-serif';
                    ctx.textAlign = 'center';
                    ctx.textBaseline = 'middle';
                    const textAreaCenterX = wBoxX + 56 + (wBoxW - 66) / 2;
                    ctx.fillText(cfg.weatherText, textAreaCenterX, iconCy + 1);

                    // Lengkungan putih kanan bawah + Logo Resmi Ragunan (public/logo-ragunan.png)
                    ctx.save();
                    if (isDark) {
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

                    if (ragunanImg && ragunanImg.width > 0 && ragunanImg.height > 0) {
                        const lw = 166;
                        const lh = (ragunanImg.height / ragunanImg.width) * lw;
                        ctx.drawImage(ragunanImg, 826, 594 - lh, lw, lh);
                    } else {
                        const lx = 856, ly = 568;
                        ctx.beginPath();
                        ctx.arc(lx, ly, 16, 0, Math.PI * 2);
                        ctx.fillStyle = '#8cc63f';
                        ctx.fill();
                        drawEmoji('🌿', lx, ly, 15);

                        ctx.textAlign = 'left';
                        ctx.fillStyle = '#6b7280';
                        ctx.font = '700 8.5px Arial, sans-serif';
                        ctx.fillText('TAMAN MARGASATWA', 878, 555);
                        ctx.fillStyle = '#4a3520';
                        ctx.font = '900 20px Arial, sans-serif';
                        ctx.fillText('RAGUNAN', 878, 571);
                        ctx.fillStyle = '#8cc63f';
                        ctx.font = '700 7.5px Arial, sans-serif';
                        ctx.fillText('JAKARTA - INDONESIA', 878, 584);
                    }

                    done(canvas.toDataURL('image/png'));
                } catch (innerErr) {
                    done('ERROR:' + (innerErr && innerErr.message ? innerErr.message : String(innerErr)));
                }
            }).catch((pErr) => {
                done('ERROR:' + String(pErr));
            });
        } catch (outerErr) {
            done('ERROR:' + String(outerErr));
        }
    """, render_payload)

    if not data_url_png or not str(data_url_png).startswith("data:image/png;base64,"):
        print(f"⚠️ [EMAIL REPORT] Gagal merender gambar canvas: {data_url_png}")
        return False

    png_bytes = base64.b64decode(str(data_url_png).split(",", 1)[1])

    # 3. Kirim Email melalui Gmail SMTP
    gmail_user = (os.environ.get("GMAIL_USER") or "usahatmr@gmail.com").strip()
    gmail_app_password = re.sub(r"\s+", "", os.environ.get("GMAIL_APP_PASSWORD") or "")

    if not gmail_app_password:
        print("⚠️ [EMAIL REPORT] Secret GMAIL_APP_PASSWORD belum diatur di GitHub Secrets. Gambar berhasil dibuat namun pengiriman email dilewati.")
        return False

    try:
        msg = MIMEMultipart("related")
        email_title_prefix = "Laporan Data Pengunjung Ragunan Malam" if is_malam_report else "Laporan Data Pengunjung TMR"
        email_h2_title = "Laporan Data Pengunjung Ragunan Malam" if is_malam_report else "Laporan Data Pengunjung Taman Margasatwa Ragunan"
        msg["Subject"] = f"{email_title_prefix} - {title_line}"
        msg["From"] = f"TMR Scraper Dashboard <{gmail_user}>"
        msg["To"] = ", ".join(recipients)

        html_body = f"""
        <div style="font-family: Arial, sans-serif; color: #1f2937; max-width: 720px;">
            <h2 style="color: #15803d; margin-bottom: 4px;">{email_h2_title}</h2>
            <p style="margin-top: 0; color: #4b5563;"><strong>{title_line}</strong></p>
            <div style="margin: 16px 0;">
                <img src="cid:laporan_infografis" alt="Laporan Pengunjung TMR" style="max-width: 100%; border-radius: 10px; border: 1px solid #d1d5db;" />
            </div>
            <table style="border-collapse: collapse; width: 100%; max-width: 480px; font-size: 14px;">
                <tr style="background: #15803d; color: #ffffff;">
                    <th style="padding: 8px 12px; text-align: left;">Kategori</th>
                    <th style="padding: 8px 12px; text-align: right;">Jumlah</th>
                </tr>
                <tr style="border-bottom: 1px solid #e5e7eb;"><td style="padding: 6px 12px;">Dewasa</td><td style="padding: 6px 12px; text-align: right; font-weight: bold;">{render_payload['dewasa']:,}</td></tr>
                <tr style="border-bottom: 1px solid #e5e7eb;"><td style="padding: 6px 12px;">Anak</td><td style="padding: 6px 12px; text-align: right; font-weight: bold;">{render_payload['anak']:,}</td></tr>
                <tr style="border-bottom: 2px solid #15803d; background: #f0fdf4;"><td style="padding: 8px 12px; font-weight: bold;">TOTAL PENGUNJUNG</td><td style="padding: 8px 12px; text-align: right; font-weight: bold; color: #15803d;">{render_payload['total']:,}</td></tr>
                <tr style="border-bottom: 1px solid #e5e7eb;"><td style="padding: 6px 12px;">Sepeda</td><td style="padding: 6px 12px; text-align: right;">{render_payload['sepeda']:,}</td></tr>
                <tr style="border-bottom: 1px solid #e5e7eb;"><td style="padding: 6px 12px;">Motor</td><td style="padding: 6px 12px; text-align: right;">{render_payload['motor']:,}</td></tr>
                <tr style="border-bottom: 1px solid #e5e7eb;"><td style="padding: 6px 12px;">Mobil</td><td style="padding: 6px 12px; text-align: right;">{render_payload['mobil']:,}</td></tr>
                <tr style="border-bottom: 1px solid #e5e7eb;"><td style="padding: 6px 12px;">Bus</td><td style="padding: 6px 12px; text-align: right;">{render_payload['bus']:,}</td></tr>
                <tr style="border-bottom: 1px solid #e5e7eb;"><td style="padding: 6px 12px;">Taman Satwa Anak (TSA)</td><td style="padding: 6px 12px; text-align: right;">{render_payload['tsa']:,}</td></tr>
                <tr style="border-bottom: 1px solid #e5e7eb;"><td style="padding: 6px 12px;">Pusat Primata Schmutzer (PPS)</td><td style="padding: 6px 12px; text-align: right;">{render_payload['pps']:,}</td></tr>
            </table>
            <p style="font-size: 12px; color: #6b7280; margin-top: 16px;">
                Dikirim otomatis oleh sistem TMR Scraper Dashboard (<a href="https://tmr-scraper-db.web.app/">tmr-scraper-db.web.app</a>).
            </p>
        </div>
        """
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        filename = f"laporan-pengunjung-{target_date_str}-{display_jam.replace(':', '')}.png"
        img_inline = MIMEImage(png_bytes, _subtype="png")
        img_inline.add_header("Content-ID", "<laporan_infografis>")
        img_inline.add_header("Content-Disposition", "inline", filename=filename)
        msg.attach(img_inline)

        img_attach = MIMEImage(png_bytes, _subtype="png")
        img_attach.add_header("Content-Disposition", "attachment", filename=filename)
        msg.attach(img_attach)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
            server.login(gmail_user, gmail_app_password)
            server.sendmail(gmail_user, recipients, msg.as_string())

        sent_list.append(slot_id)
        existing["email_reports_sent"] = sent_list
        print(f"✅ [EMAIL REPORT] Laporan pukul {display_jam} WIB berhasil dikirim ke: {', '.join(recipients)}!")
        return True
    except Exception as e_mail:
        print(f"❌ [EMAIL REPORT] Gagal mengirim email: {e_mail}")
        return False

# ==========================================
# 4. PROGRAM UTAMA (MAIN)
# ==========================================
def sinkronkan_riwayat_malam_ke_firestore(db_client, current_dt, days_back=7):
    """
    Memastikan jika file lokal data/YYYY-MM-DD.json pada 7 hari terakhir memiliki data 'malam'
    namun dokumen Firestore daily_records/YYYY-MM-DD kehilangan 'malam', maka otomatis dipulihkan ke Firestore.
    """
    if not db_client:
        return
    for d_off in range(1, days_back + 1):
        d_str = (current_dt - timedelta(days=d_off)).strftime("%Y-%m-%d")
        p_json = f"data/{d_str}.json"
        if not os.path.exists(p_json):
            continue
        try:
            with open(p_json, "r", encoding="utf-8") as f_hist:
                loc_doc = json.load(f_hist)
            loc_malam = loc_doc.get("malam")
            if not isinstance(loc_malam, dict):
                continue
            loc_malam_tot = int(loc_malam.get("rekap", {}).get("total_pengunjung", 0))
            fs_snap = db_client.collection("daily_records").document(d_str).get()
            fs_doc = fs_snap.to_dict() if fs_snap.exists else {}
            fs_malam = fs_doc.get("malam") if isinstance(fs_doc, dict) else None
            fs_malam_tot = int(fs_malam.get("rekap", {}).get("total_pengunjung", 0)) if isinstance(fs_malam, dict) else -1
            if not isinstance(fs_malam, dict) or fs_malam_tot < loc_malam_tot:
                print(f"♻️ [RESTORE FIREBASE] Memulihkan data Shift Malam tanggal {d_str} (Malam={loc_malam_tot}) ke Cloud Firestore...")
                db_client.collection("daily_records").document(d_str).set(loc_doc)
                print(f"✅ [RESTORE FIREBASE] Data tanggal {d_str} berhasil dipulihkan di Cloud Firestore!")
        except Exception as e_sync:
            print(f"⚠️ [RESTORE FIREBASE] Gagal memeriksa/memulihkan {d_str}: {e_sync}")


def main():
    # 1. PARSE ARGUMENTS & WAKTU OPERASIONAL
    shift = "siang"
    target_date_str = None
    mode = "pengunjung"
    explicit_shift = False

    for arg in sys.argv[1:]:
        val = arg.lower().strip()
        if val in ["siang", "malam"]:
            shift = val
            explicit_shift = True
        elif val in ["pengunjung", "pendapatan", "full"]:
            mode = val
        elif re.match(r"^\d{4}-\d{2}-\d{2}$", val):
            target_date_str = val

    current_dt = datetime.now()
    if not target_date_str:
        target_date_str = current_dt.strftime("%Y-%m-%d")

    # Baca data hari ini terlebih dahulu untuk mengecek apakah snapshot penutupan Siang (16:45)
    # dan email laporan penutupan (16:45 -> tampil 17:00 WIB) sudah diproses
    os.makedirs("data", exist_ok=True)
    file_path = f"data/{target_date_str}.json"
    existing_early = {}
    if os.path.exists(file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                existing_early = json.load(f)
        except Exception:
            existing_early = {}

    if db:
        try:
            fs_doc = db.collection("daily_records").document(target_date_str).get()
            if fs_doc.exists:
                fs_data = fs_doc.to_dict() or {}
                fs_sent = fs_data.get("email_reports_sent")
                if isinstance(fs_sent, list):
                    local_sent = existing_early.get("email_reports_sent")
                    if not isinstance(local_sent, list):
                        local_sent = []
                    for s_item in fs_sent:
                        if s_item not in local_sent:
                            local_sent.append(s_item)
                    existing_early["email_reports_sent"] = local_sent
                fs_siang_hist = fs_data.get("siang", {}).get("history", []) if isinstance(fs_data.get("siang"), dict) else []
                if isinstance(fs_siang_hist, list) and fs_siang_hist:
                    if "siang" not in existing_early or not isinstance(existing_early["siang"], dict):
                        existing_early["siang"] = {}
                    local_hist = existing_early["siang"].get("history", [])
                    if not isinstance(local_hist, list):
                        local_hist = []
                    local_jams = {str(h.get("jam", "")) for h in local_hist if isinstance(h, dict)}
                    for fh in fs_siang_hist:
                        if isinstance(fh, dict) and str(fh.get("jam", "")) not in local_jams:
                            local_hist.append(fh)
                    existing_early["siang"]["history"] = local_hist
        except Exception:
            pass

    siang_hist_early = existing_early.get("siang", {}).get("history", []) if isinstance(existing_early.get("siang"), dict) else []
    siang_slots_early = {str(h.get("jam", "")) for h in siang_hist_early if isinstance(h, dict) and h.get("jam")}
    has_siang_1645 = any(s >= "16:45" for s in siang_slots_early)
    sent_early = existing_early.get("email_reports_sent", []) if isinstance(existing_early.get("email_reports_sent"), list) else []
    has_closing_email = ("16:45" in sent_early or "17:00" in sent_early)
    force_run_manual = (os.environ.get("FORCE_RUN") or "").strip().lower() == "true"

    # Sinkronkan/pulihkan data malam 7 hari terakhir ke Firestore jika sempat terhapus sebelumnya
    sinkronkan_riwayat_malam_ke_firestore(db, current_dt, days_back=7)

    # Tentukan Shift dan apakah sedang dalam jam aktif berdasarkan hari dan jam
    # Hari: 0=Senin, 1=Selasa, ..., 4=Jumat, 5=Sabtu, 6=Minggu
    weekday = current_dt.weekday()
    hour = current_dt.hour
    minute = current_dt.minute
    time_val = hour + (minute / 60.0)

    is_active = False
    forced_siang_slot = None
    is_sunday_late_sync_check = False
    start_siang = 7.0 if weekday <= 4 else 6.5
    end_malam = 22.0 if weekday == 5 else 22.25

    if not explicit_shift:
        if start_siang <= time_val < 17.0:
            # Shift Siang aktif Senin - Minggu sampai akhir slot pukul 16:45 (16:45:00 s/d 16:59:59 WIB)
            shift = "siang"
            is_active = True
        elif time_val >= 17.0:
            # KHUSUS HARI MINGGU (weekday == 6): Tidak ada Ragunan Malam.
            # Setelah tutup pukul 16:45, dilakukan pengecekan data susulan 1 jam sekali mulai 18:00 s/d 23:00 WIB.
            if weekday == 6:
                if not has_siang_1645 or not has_closing_email:
                    shift = "siang"
                    is_active = True
                    forced_siang_slot = "16:45"
                    print("⏰ [CATCH-UP 16:45] Menjalankan penarikan data penutupan Shift Siang (pukul 16:45 WIB) & pengiriman email laporan pukul 17:00 WIB...")
                elif 18 <= hour <= 23:
                    target_hourly_slot = f"{hour:02d}:00"
                    if target_hourly_slot not in siang_slots_early or force_run_manual:
                        shift = "siang"
                        is_active = True
                        forced_siang_slot = target_hourly_slot
                        is_sunday_late_sync_check = True
                        print(f"🔎 [MINGGU CEK SUSULAN {target_hourly_slot}] Menjalankan pengambilan data 1 jam sekali (18:00–23:00 WIB) untuk cek data susulan...")
                    else:
                        next_hr = f"{hour + 1:02d}:00 WIB" if hour < 23 else "besok pagi"
                        print(f"🛑 [AUTO-STOP] Pengecekan data susulan Hari Minggu slot {target_hourly_slot} WIB sudah selesai. Menunggu jadwal berikutnya ({next_hr}).")
                        sys.exit(0)
                elif force_run_manual:
                    shift = "siang"
                    is_active = True
                    forced_siang_slot = "16:45"
            # Jika pada hari Selasa-Sabtu sudah masuk jam Malam (>= 17:00) dan snapshot 16:45 sudah ada
            elif 1 <= weekday <= 5 and 17.0 <= time_val <= end_malam and has_siang_1645:
                shift = "malam"
                is_active = True
            # Jika snapshot penutupan Siang pukul 16:45 atau email penutupan (17:00 WIB) belum terkirim hari ini
            elif 17.0 <= time_val <= 23.0 and (not has_siang_1645 or not has_closing_email):
                shift = "siang"
                is_active = True
                forced_siang_slot = "16:45"
                print("⏰ [CATCH-UP 16:45] Menjalankan penarikan data penutupan Shift Siang (pukul 16:45 WIB) & pengiriman email laporan pukul 17:00 WIB...")
            elif force_run_manual:
                if 1 <= weekday <= 5 and 17.0 <= time_val <= end_malam:
                    shift = "malam"
                elif 1 <= weekday <= 5 and time_val > end_malam:
                    shift = "malam"
                else:
                    shift = "siang"
                    forced_siang_slot = "16:45"
                is_active = True
    else:
        is_active = True
        if shift == "siang" and time_val >= 17.0:
            if weekday == 6 and 18 <= hour <= 23:
                forced_siang_slot = f"{hour:02d}:00"
                is_sunday_late_sync_check = True
            else:
                forced_siang_slot = "16:45"

    # Jika dijalankan otomatis (tanpa argumen tambahan) dan di luar jam operasional, berhentikan program
    if not is_active and len(sys.argv) == 1:
        if weekday == 6 and 17 <= hour < 18:
            print(f"🛑 [AUTO-STOP] Khusus Hari Minggu ({current_dt.strftime('%H:%M WIB')}): penutupan 16:45 sudah selesai. Cek data susulan 1 jam sekali dimulai pukul 18:00 WIB.")
        else:
            print(f"🛑 [AUTO-STOP] Waktu saat ini ({current_dt.strftime('%H:%M WIB')}) berada di luar sesi operasional (Siang/Malam) dan laporan penutupan 16:45/17:00 sudah selesai. Bot beristirahat.")
        sys.exit(0)

    print(f"🤖 MEMULAI AUTOMATION LAYANAN TERPADU TMR (Shift: {shift.upper()}, Mode: {mode.upper()}, Tanggal: {target_date_str})")

    if existing_early.get("stop_for_today") == True and has_siang_1645 and has_closing_email and not is_sunday_late_sync_check:
        print(f"💤 [AUTO-STOP] Pengunjung tutup hari ini. Hanya menarik data pendapatan online (STSU)...")
        mode = "pendapatan_online_saja"
    
    options = Options()
    options.page_load_strategy = 'eager'
    options.add_argument("--headless=new") 
    options.add_argument("--window-size=1920,1080")
    options.add_argument(f"--user-data-dir={CHROME_PROFILE_PATH}")
    options.add_argument("--ignore-certificate-errors")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.set_capability("acceptInsecureCerts", True)
    
    # Catatan: Jangan memblokir gambar (images: 2) agar Headless Chrome Canvas dapat merender foto satwa & logo laporan email tanpa timeout
    
    # Anti-detection options from malam script
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)

    driver = webdriver.Chrome(options=options)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    })
    
    wait = WebDriverWait(driver, 30)

    try:
        str_v = target_date_str

        # READ EXISTING DATA (Moved up for fallback logic)
        os.makedirs("data", exist_ok=True)
        file_path = f"data/{str_v}.json"
        existing = {}
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            except Exception:
                existing = {}

        existing_shift_payload = existing.get(shift, {})

        # EKSTRAKSI
        # 1. Query by visit date (Data Pengunjung 3A berbasis jam transaksi real)
        data_3a_malam_real = None
        data_3a_channels_malam_real = None
        stsu_channels_malam_real = None
        data_3a_siang_real = None
        data_3a_channels_siang_real = None
        stsu_channels_siang_real = None
        verified_3a_night_by_time = False

        def rebuild_3a_from_fallback(fb_payload, use_malam_real=False):
            ch_key = "tickets_3a_by_channel_malam_real" if use_malam_real and fb_payload.get("tickets_3a_by_channel_malam_real") else "tickets_3a_by_channel_visit"
            fb_ch = fb_payload.get(ch_key) or {}
            raw_ch = {}
            agg_rows = [["Timestamp", "Item", "Kategori", "Qty", "Total", "Lokasi"]]
            for ck, citems in fb_ch.items():
                rows = []
                for it in (citems or []):
                    row = [
                        "",
                        it.get("item", ""),
                        it.get("kategori", ""),
                        clean_number(str(it.get("qty", 0))),
                        clean_number(str(it.get("total", 0))),
                        it.get("lokasi", "")
                    ]
                    rows.append(row)
                    agg_rows.append(row)
                raw_ch[ck] = rows
            return agg_rows, raw_ch, (fb_payload.get("stsu") or {})

        if shift == "malam":
            try:
                # Tarik data 3A Siang Real (<= 16:44:59) dan Malam Real (>= 16:45:00) secara terpisah berdasarkan jam transaksi
                data_3a_siang_real, data_3a_channels_siang_real, stsu_channels_siang_real = tarik_data_3a(
                    driver, wait, str_v, query_by='visit', mode=mode, time_range_mode='siang', skip_nav=False
                )
                data_3a_malam_real, data_3a_channels_malam_real, stsu_channels_malam_real = tarik_data_3a(
                    driver, wait, str_v, query_by='visit', mode=mode, time_range_mode='malam', skip_nav=True
                )
                # Fallback per-channel jika salah satu channel 3A gagal ditarik sementara channel lain berhasil
                prev_siang_ch_raw = rebuild_3a_from_fallback(existing.get("siang", {}), use_malam_real=False)[1]
                prev_malam_ch_raw = rebuild_3a_from_fallback(existing_shift_payload, use_malam_real=True)[1]
                for ch_k, prev_rows in prev_siang_ch_raw.items():
                    if not data_3a_channels_siang_real.get(ch_k) and prev_rows:
                        print(f"⚠️ [FALLBACK 3A SIANG] Mempertahankan data channel {ch_k} dari snapshot sebelumnya.")
                        data_3a_channels_siang_real[ch_k] = prev_rows
                for ch_k, prev_rows in prev_malam_ch_raw.items():
                    if not data_3a_channels_malam_real.get(ch_k) and prev_rows:
                        print(f"⚠️ [FALLBACK 3A MALAM] Mempertahankan data channel {ch_k} dari snapshot sebelumnya.")
                        data_3a_channels_malam_real[ch_k] = prev_rows

                # Gabungkan Siang Real + Malam Real untuk kompatibilitas kumulatif
                data_3a_visit, data_3a_channels_visit = gabungkan_data_3a_channels(
                    data_3a_channels_siang_real, data_3a_channels_malam_real
                )
                stsu_channels_visit = stsu_channels_malam_real or existing_shift_payload.get("stsu") or {}
                verified_3a_night_by_time = True
            except Exception as e_3a_malam:
                print(f"❌ [3A MALAM] Gagal menarik data dari portal 3A (Error: {e_3a_malam})")
                print("⚠️ [FALLBACK 3A] Mempertahankan data 3A terakhir dari snapshot sebelumnya dan tetap melanjutkan penarikan IWM!")
                data_3a_siang_real, data_3a_channels_siang_real, stsu_channels_siang_real = rebuild_3a_from_fallback(existing.get("siang", {}), use_malam_real=False)
                data_3a_malam_real, data_3a_channels_malam_real, stsu_channels_malam_real = rebuild_3a_from_fallback(existing_shift_payload, use_malam_real=True)
                data_3a_visit, data_3a_channels_visit = gabungkan_data_3a_channels(
                    data_3a_channels_siang_real, data_3a_channels_malam_real
                )
                stsu_channels_visit = stsu_channels_malam_real
                verified_3a_night_by_time = True
        else:
            # Shift Siang: tarik murni rentang Siang (<= 16:44:59),
            # khusus cek data susulan Hari Minggu (18:00-23:00, tidak ada Ragunan Malam) tarik rentang penuh ('all')
            # agar seluruh transaksi susulan tanggal visit Hari Minggu tertangkap.
            tr_mode_siang = 'all' if is_sunday_late_sync_check else 'siang'
            try:
                data_3a_visit, data_3a_channels_visit, stsu_channels_visit = tarik_data_3a(
                    driver, wait, str_v, query_by='visit', mode=mode, time_range_mode=tr_mode_siang, skip_nav=False
                )
                # Fallback per-channel jika ada 1 channel 3A yang timeout namun channel lainnya berhasil
                prev_ch_raw = rebuild_3a_from_fallback(existing_shift_payload, use_malam_real=False)[1]
                rebuilt_any_ch = False
                for ch_k, prev_rows in prev_ch_raw.items():
                    if not data_3a_channels_visit.get(ch_k) and prev_rows:
                        print(f"⚠️ [FALLBACK 3A] Channel {ch_k} kosong/timeout, mempertahankan data channel {ch_k} dari jam sebelumnya!")
                        data_3a_channels_visit[ch_k] = prev_rows
                        rebuilt_any_ch = True
                if rebuilt_any_ch:
                    data_3a_visit, data_3a_channels_visit = gabungkan_data_3a_channels(data_3a_channels_visit, {})
            except Exception as e_3a_siang:
                print(f"❌ [3A] Gagal menarik data dari portal 3A (Error: {e_3a_siang})")
                print("⚠️ [FALLBACK 3A] Mempertahankan data 3A terakhir dari jam sebelumnya agar sistem tetap berjalan melanjutkan penarikan IWM!")
                data_3a_visit, data_3a_channels_visit, stsu_channels_visit = rebuild_3a_from_fallback(existing_shift_payload, use_malam_real=False)
            
        # 2. Pull IWM Quantity
        try:
            data_iwm_full = tarik_data_iwm_full(driver, wait, str_v, mode=mode)
            data_iwm = data_iwm_full["qty"]
            if not data_iwm or len(data_iwm) <= 1:
                raise Exception("Data IWM kosong dari website")
        except Exception as e:
            print(f"❌ [IWM] Gagal menarik data IWM dari website (Error: {e})")
            data_iwm = []
            
            # FALLBACK LOGIC
            fallback_iwm = existing_shift_payload.get("iwm")
            if fallback_iwm and len(fallback_iwm) > 0:
                print("⚠️ [FALLBACK IWM] Mempertahankan data IWM terakhir dari jam sebelumnya agar sistem tetap berjalan!")
                data_iwm = [["", "Lokasi", "Anak", "Dewasa", "Gol1", "Gol2", "Gol3", "Motor", "Sepeda", "Total"]]
                for item in fallback_iwm:
                    data_iwm.append([
                        "", 
                        item.get("lokasi", ""),
                        clean_number(str(item.get("karcis_anak", 0))),
                        clean_number(str(item.get("karcis_dewasa", 0))),
                        clean_number(str(item.get("parkir_gol_1", 0))),
                        clean_number(str(item.get("parkir_gol_2", 0))),
                        clean_number(str(item.get("parkir_gol_3", 0))),
                        clean_number(str(item.get("parkir_motor", 0))),
                        clean_number(str(item.get("parkir_sepeda", 0))),
                        clean_number(str(item.get("total", 0)))
                    ])

        def format_3a_list(raw_agg):
            res = []
            if raw_agg:
                for r in raw_agg:
                    if len(r) >= 5 and str(r[0]).upper() != "TIMESTAMP" and str(r[1]).upper() != "ITEM":
                        res.append({
                            "item": r[1],
                            "kategori": r[2],
                            "qty": clean_number(str(r[3])),
                            "total": clean_number(str(r[4])),
                            "lokasi": r[5] if len(r) > 5 else ""
                        })
            return res

        def format_3a_by_channel(raw_ch):
            res = {}
            if raw_ch:
                for ch, rows in raw_ch.items():
                    ch_list = []
                    for r in rows:
                        if len(r) >= 5:
                            ch_list.append({
                                "item": r[1],
                                "kategori": r[2],
                                "qty": clean_number(str(r[3])),
                                "total": clean_number(str(r[4])),
                                "lokasi": r[5] if len(r) > 5 else ""
                            })
                    res[ch] = ch_list
            return res

        # PREPARE FORMATTED LISTS FOR STORAGE
        tickets_3a_list_visit = format_3a_list(data_3a_visit)
        tickets_3a_by_channel_visit = format_3a_by_channel(data_3a_channels_visit)
        tickets_3a_by_channel_malam_real = format_3a_by_channel(data_3a_channels_malam_real) if data_3a_channels_malam_real is not None else None

        iwm_list = []
        if data_iwm:
            for r in data_iwm[1:]:
                if len(r) >= 10:
                    iwm_list.append({
                        "lokasi": r[1],
                        "karcis_anak": clean_number(str(r[2])),
                        "karcis_dewasa": clean_number(str(r[3])),
                        "parkir_gol_1": clean_number(str(r[4])),
                        "parkir_gol_2": clean_number(str(r[5])),
                        "parkir_gol_3": clean_number(str(r[6])),
                        "parkir_motor": clean_number(str(r[7])),
                        "parkir_sepeda": clean_number(str(r[8])),
                        "total": clean_number(str(r[9]))
                    })

        # Calculate totals based on shift
        late_sync_iwm_payload = None
        late_sync_3a_payload = None
        iwm_malam_real_list = None
        iwm_malam_real_rows = [["Header"]]
        iwm_siang_corrected_rows = data_iwm if data_iwm else [["Header"]]
        verified_iwm_night = False

        now_ts_slot = datetime.now()
        if shift == "siang" and forced_siang_slot:
            fh, fm = [int(x) for x in forced_siang_slot.split(":")[:2]]
            now_ts_slot = now_ts_slot.replace(hour=fh, minute=fm, second=0, microsecond=0)
        else:
            now_ts_slot = now_ts_slot.replace(minute=(now_ts_slot.minute // 15) * 15, second=0, microsecond=0)
        current_slot_str = now_ts_slot.strftime("%H:%M")

        if existing_early.get("email_reports_sent") and not existing.get("email_reports_sent"):
            existing["email_reports_sent"] = existing_early["email_reports_sent"]

        if shift == "malam":
            # ------------------------------------------------------------------
            # A. DETEKSI LATE-SYNC 3A & UPDATE SIANG 3A BERBASIS JAM (<= 16:44:59)
            # ------------------------------------------------------------------
            if verified_3a_night_by_time and data_3a_channels_siang_real is not None:
                new_siang_rekap_3a = hitung_rekap_siang(data_3a_channels_siang_real, [["Header"]], str_v)
                if "siang" not in existing or not isinstance(existing["siang"], dict):
                    existing["siang"] = {}

                # Rekonstruksi rekap_3a siang sebelumnya jika belum ada
                old_siang_rekap_3a = existing["siang"].get("rekap_3a")
                if not old_siang_rekap_3a:
                    prev_ch_dict = existing["siang"].get("tickets_3a_by_channel_visit") or {}
                    prev_ch_rows = {
                        ck: [["", it.get("item", ""), it.get("kategori", ""), it.get("qty", 0), it.get("total", 0), it.get("lokasi", "")] for it in citems]
                        for ck, citems in prev_ch_dict.items()
                    }
                    old_siang_rekap_3a = hitung_rekap_siang(prev_ch_rows, [["Header"]], str_v) if prev_ch_rows else new_siang_rekap_3a

                # Kunci baseline cutoff awal (pukul 16:30) agar total kumulatif late-sync 3A selalu terlacak
                if "rekap_3a_initial_cutoff" not in existing["siang"]:
                    existing["siang"]["rekap_3a_initial_cutoff"] = old_siang_rekap_3a
                if "channels_3a_initial_cutoff" not in existing["siang"]:
                    existing["siang"]["channels_3a_initial_cutoff"] = existing["siang"].get("tickets_3a_by_channel_visit") or format_3a_by_channel(data_3a_channels_siang_real)

                init_3a = existing["siang"]["rekap_3a_initial_cutoff"]
                init_ch_3a = existing["siang"]["channels_3a_initial_cutoff"]

                delta_3a_pengunjung = max(0, new_siang_rekap_3a.get("total_pengunjung", 0) - old_siang_rekap_3a.get("total_pengunjung", 0))
                cum_late_3a_pengunjung = max(0, new_siang_rekap_3a.get("total_pengunjung", 0) - init_3a.get("total_pengunjung", 0))

                # Hitung rincian late-sync 3A per channel dibanding baseline cutoff 16:30
                by_channel_late_3a = {}
                for ch_k, ch_rows_now in data_3a_channels_siang_real.items():
                    now_ch_rekap = hitung_rekap_siang({ch_k: ch_rows_now}, [["Header"]], str_v)
                    init_ch_items = init_ch_3a.get(ch_k, [])
                    init_ch_rows = [["", it.get("item", ""), it.get("kategori", ""), it.get("qty", 0), it.get("total", 0), it.get("lokasi", "")] for it in init_ch_items]
                    init_ch_rekap = hitung_rekap_siang({ch_k: init_ch_rows}, [["Header"]], str_v)
                    diff_p = max(0, now_ch_rekap.get("total_pengunjung", 0) - init_ch_rekap.get("total_pengunjung", 0))
                    if diff_p > 0:
                        by_channel_late_3a[ch_k] = {
                            "total_pengunjung": diff_p,
                            "dewasa": max(0, now_ch_rekap.get("dewasa", 0) - init_ch_rekap.get("dewasa", 0)),
                            "anak": max(0, now_ch_rekap.get("anak", 0) - init_ch_rekap.get("anak", 0)),
                            "pps": max(0, now_ch_rekap.get("pps", 0) - init_ch_rekap.get("pps", 0)),
                            "tsa": max(0, now_ch_rekap.get("tsa", 0) - init_ch_rekap.get("tsa", 0)),
                            "motor": max(0, now_ch_rekap.get("motor", 0) - init_ch_rekap.get("motor", 0)),
                            "mobil": max(0, now_ch_rekap.get("mobil", 0) - init_ch_rekap.get("mobil", 0)),
                            "bus": max(0, now_ch_rekap.get("bus", 0) - init_ch_rekap.get("bus", 0)),
                            "bus_gol_1": max(0, now_ch_rekap.get("bus_gol_1", 0) - init_ch_rekap.get("bus_gol_1", 0)),
                            "bus_gol_2": max(0, now_ch_rekap.get("bus_gol_2", 0) - init_ch_rekap.get("bus_gol_2", 0)),
                            "sepeda": max(0, now_ch_rekap.get("sepeda", 0) - init_ch_rekap.get("sepeda", 0))
                        }

                prev_late_3a = existing_shift_payload.get("late_sync_3a", {})
                by_slot_3a = dict(prev_late_3a.get("by_slot_masuk") or {})
                if delta_3a_pengunjung > 0:
                    prev_slot_b = by_slot_3a.get(current_slot_str, {})
                    by_slot_3a[current_slot_str] = {
                        "total_pengunjung": prev_slot_b.get("total_pengunjung", 0) + delta_3a_pengunjung,
                        "dewasa": prev_slot_b.get("dewasa", 0) + max(0, new_siang_rekap_3a.get("dewasa", 0) - old_siang_rekap_3a.get("dewasa", 0)),
                        "anak": prev_slot_b.get("anak", 0) + max(0, new_siang_rekap_3a.get("anak", 0) - old_siang_rekap_3a.get("anak", 0)),
                        "pps": prev_slot_b.get("pps", 0) + max(0, new_siang_rekap_3a.get("pps", 0) - old_siang_rekap_3a.get("pps", 0)),
                        "tsa": prev_slot_b.get("tsa", 0) + max(0, new_siang_rekap_3a.get("tsa", 0) - old_siang_rekap_3a.get("tsa", 0)),
                        "motor": prev_slot_b.get("motor", 0) + max(0, new_siang_rekap_3a.get("motor", 0) - old_siang_rekap_3a.get("motor", 0)),
                        "mobil": prev_slot_b.get("mobil", 0) + max(0, new_siang_rekap_3a.get("mobil", 0) - old_siang_rekap_3a.get("mobil", 0)),
                        "bus": prev_slot_b.get("bus", 0) + max(0, new_siang_rekap_3a.get("bus", 0) - old_siang_rekap_3a.get("bus", 0)),
                        "bus_gol_1": 0,
                        "bus_gol_2": 0,
                        "sepeda": prev_slot_b.get("sepeda", 0) + max(0, new_siang_rekap_3a.get("sepeda", 0) - old_siang_rekap_3a.get("sepeda", 0))
                    }
                    print(f"🔄 [LATE-SYNC 3A] Mengoreksi Rekap Siang 3A +{delta_3a_pengunjung} pengunjung dari transaksi siang (<= 16:44:59) yang baru sync.")

                late_sync_3a_payload = {
                    "total_pengunjung": cum_late_3a_pengunjung,
                    "dewasa": max(0, new_siang_rekap_3a.get("dewasa", 0) - init_3a.get("dewasa", 0)),
                    "anak": max(0, new_siang_rekap_3a.get("anak", 0) - init_3a.get("anak", 0)),
                    "pps": max(0, new_siang_rekap_3a.get("pps", 0) - init_3a.get("pps", 0)),
                    "tsa": max(0, new_siang_rekap_3a.get("tsa", 0) - init_3a.get("tsa", 0)),
                    "motor": max(0, new_siang_rekap_3a.get("motor", 0) - init_3a.get("motor", 0)),
                    "mobil": max(0, new_siang_rekap_3a.get("mobil", 0) - init_3a.get("mobil", 0)),
                    "bus": max(0, new_siang_rekap_3a.get("bus", 0) - init_3a.get("bus", 0)),
                    "bus_gol_1": max(0, new_siang_rekap_3a.get("bus_gol_1", 0) - init_3a.get("bus_gol_1", 0)),
                    "bus_gol_2": max(0, new_siang_rekap_3a.get("bus_gol_2", 0) - init_3a.get("bus_gol_2", 0)),
                    "sepeda": max(0, new_siang_rekap_3a.get("sepeda", 0) - init_3a.get("sepeda", 0)),
                    "delta_pengunjung": delta_3a_pengunjung,
                    "delta_dewasa": max(0, new_siang_rekap_3a.get("dewasa", 0) - old_siang_rekap_3a.get("dewasa", 0)),
                    "delta_anak": max(0, new_siang_rekap_3a.get("anak", 0) - old_siang_rekap_3a.get("anak", 0)),
                    "delta_pps": max(0, new_siang_rekap_3a.get("pps", 0) - old_siang_rekap_3a.get("pps", 0)),
                    "delta_tsa": max(0, new_siang_rekap_3a.get("tsa", 0) - old_siang_rekap_3a.get("tsa", 0)),
                    "delta_motor": max(0, new_siang_rekap_3a.get("motor", 0) - old_siang_rekap_3a.get("motor", 0)),
                    "delta_mobil": max(0, new_siang_rekap_3a.get("mobil", 0) - old_siang_rekap_3a.get("mobil", 0)),
                    "delta_bus": max(0, new_siang_rekap_3a.get("bus", 0) - old_siang_rekap_3a.get("bus", 0)),
                    "delta_sepeda": max(0, new_siang_rekap_3a.get("sepeda", 0) - old_siang_rekap_3a.get("sepeda", 0)),
                    "cutoff_time": IWM_NIGHT_CUTOFF,
                    "by_lokasi": by_channel_late_3a,
                    "by_slot_masuk": by_slot_3a
                }

                # Update data 3A pada shift siang dengan hasil query Siang Real (<= 16:44:59)
                if new_siang_rekap_3a.get("total_pengunjung", 0) >= old_siang_rekap_3a.get("total_pengunjung", 0):
                    existing["siang"]["rekap_3a"] = new_siang_rekap_3a
                    existing["siang"]["tickets_3a_visit"] = format_3a_list(data_3a_siang_real)
                    existing["siang"]["tickets_3a_by_channel_visit"] = format_3a_by_channel(data_3a_channels_siang_real)
                    if stsu_channels_siang_real:
                        existing["siang"]["stsu"] = stsu_channels_siang_real

            # ------------------------------------------------------------------
            # B. DETEKSI LATE-SYNC IWM & UPDATE SIANG IWM VIA DETAIL TRANSAKSI POS
            # ------------------------------------------------------------------
            try:
                if data_iwm and len(data_iwm) > 1:
                    detail_pos_res = tarik_data_iwm_detail_pos(driver, wait, str_v, cutoff_time=IWM_NIGHT_CUTOFF)
                    if detail_pos_res and detail_pos_res.get("verified"):
                        verified_iwm_night = True
                        malam_by_lok = detail_pos_res.get("malam_by_lokasi", {})
                        late_sync_iwm_payload = detail_pos_res.get("late_sync", {})

                        # Susun iwm_malam_real_list (murni transaksi >= 16:45:00) dan iwm_siang_corrected_rows (Total Perlokasi - Malam Real)
                        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        header_iwm = ["Timestamp", "Lokasi", "Karcis Anak", "Karcis Dewasa", "Parkir Gol I", "Parkir Gol II", "Parkir Gol III", "Parkir Motor", "Parkir Sepeda", "Total"]
                        iwm_siang_corrected_rows = [header_iwm]
                        iwm_malam_real_rows = [header_iwm]
                        iwm_malam_real_list = []
                        iwm_siang_corrected_list = []

                        for item in iwm_list:
                            lok_name = item.get("lokasi", "")
                            if lok_name.lower().strip() == "total":
                                continue
                            m_lok = malam_by_lok.get(lok_name, {})

                            m_anak = min(item.get("karcis_anak", 0), int(m_lok.get("karcis_anak", 0)))
                            m_dewasa = min(item.get("karcis_dewasa", 0), int(m_lok.get("karcis_dewasa", 0)))
                            m_g1 = min(item.get("parkir_gol_1", 0), int(m_lok.get("parkir_gol_1", 0)))
                            m_g2 = min(item.get("parkir_gol_2", 0), int(m_lok.get("parkir_gol_2", 0)))
                            m_g3 = min(item.get("parkir_gol_3", 0), int(m_lok.get("parkir_gol_3", 0)))
                            m_motor = min(item.get("parkir_motor", 0), int(m_lok.get("parkir_motor", 0)))
                            m_sepeda = min(item.get("parkir_sepeda", 0), int(m_lok.get("parkir_sepeda", 0)))
                            m_tot = m_anak + m_dewasa + m_g1 + m_g2 + m_g3 + m_motor + m_sepeda

                            s_anak = max(0, item.get("karcis_anak", 0) - m_anak)
                            s_dewasa = max(0, item.get("karcis_dewasa", 0) - m_dewasa)
                            s_g1 = max(0, item.get("parkir_gol_1", 0) - m_g1)
                            s_g2 = max(0, item.get("parkir_gol_2", 0) - m_g2)
                            s_g3 = max(0, item.get("parkir_gol_3", 0) - m_g3)
                            s_motor = max(0, item.get("parkir_motor", 0) - m_motor)
                            s_sepeda = max(0, item.get("parkir_sepeda", 0) - m_sepeda)
                            s_tot = s_anak + s_dewasa + s_g1 + s_g2 + s_g3 + s_motor + s_sepeda

                            iwm_malam_real_rows.append([now_str, lok_name, m_anak, m_dewasa, m_g1, m_g2, m_g3, m_motor, m_sepeda, m_tot])
                            iwm_siang_corrected_rows.append([now_str, lok_name, s_anak, s_dewasa, s_g1, s_g2, s_g3, s_motor, s_sepeda, s_tot])

                            iwm_malam_real_list.append({
                                "lokasi": lok_name,
                                "karcis_anak": m_anak, "karcis_dewasa": m_dewasa,
                                "parkir_gol_1": m_g1, "parkir_gol_2": m_g2, "parkir_gol_3": m_g3,
                                "parkir_motor": m_motor, "parkir_sepeda": m_sepeda, "total": m_tot
                            })
                            iwm_siang_corrected_list.append({
                                "lokasi": lok_name,
                                "karcis_anak": s_anak, "karcis_dewasa": s_dewasa,
                                "parkir_gol_1": s_g1, "parkir_gol_2": s_g2, "parkir_gol_3": s_g3,
                                "parkir_motor": s_motor, "parkir_sepeda": s_sepeda, "total": s_tot
                            })

                        # Koreksi otomatis data Shift Siang jika ada data IWM Siang yang baru tersinkronisasi (Late Sync)
                        if "siang" in existing and isinstance(existing["siang"], dict):
                            old_siang_rekap_iwm = existing["siang"].get("rekap_iwm") or {}
                            new_siang_rekap_iwm = hitung_rekap_siang({}, iwm_siang_corrected_rows, str_v)

                            prev_prev_siang_pengunjung = old_siang_rekap_iwm.get("total_pengunjung", 0)
                            delta_late_pengunjung = max(0, new_siang_rekap_iwm.get("total_pengunjung", 0) - prev_prev_siang_pengunjung)

                            if late_sync_iwm_payload is not None:
                                late_sync_iwm_payload["delta_pengunjung"] = delta_late_pengunjung
                                late_sync_iwm_payload["delta_dewasa"] = max(0, new_siang_rekap_iwm.get("dewasa", 0) - old_siang_rekap_iwm.get("dewasa", 0))
                                late_sync_iwm_payload["delta_anak"] = max(0, new_siang_rekap_iwm.get("anak", 0) - old_siang_rekap_iwm.get("anak", 0))
                                late_sync_iwm_payload["delta_pps"] = max(0, new_siang_rekap_iwm.get("pps", 0) - old_siang_rekap_iwm.get("pps", 0))
                                late_sync_iwm_payload["delta_tsa"] = max(0, new_siang_rekap_iwm.get("tsa", 0) - old_siang_rekap_iwm.get("tsa", 0))
                                late_sync_iwm_payload["delta_motor"] = max(0, new_siang_rekap_iwm.get("motor", 0) - old_siang_rekap_iwm.get("motor", 0))
                                late_sync_iwm_payload["delta_mobil"] = max(0, new_siang_rekap_iwm.get("mobil", 0) - old_siang_rekap_iwm.get("mobil", 0))
                                late_sync_iwm_payload["delta_bus"] = max(0, new_siang_rekap_iwm.get("bus", 0) - old_siang_rekap_iwm.get("bus", 0))
                                late_sync_iwm_payload["delta_sepeda"] = max(0, new_siang_rekap_iwm.get("sepeda", 0) - old_siang_rekap_iwm.get("sepeda", 0))

                            if new_siang_rekap_iwm.get("total_pengunjung", 0) >= prev_prev_siang_pengunjung:
                                existing["siang"]["iwm"] = iwm_siang_corrected_list
                                existing["siang"]["rekap_iwm"] = new_siang_rekap_iwm
                                if delta_late_pengunjung > 0:
                                    print(f"🔄 [LATE-SYNC IWM] Mengoreksi Rekap Siang IWM +{delta_late_pengunjung} pengunjung dari transaksi siang (< {IWM_NIGHT_CUTOFF}) yang baru sync.")
            except Exception as e_pos:
                print(f"⚠️ [IWM DETAIL POS] Gagal menarik Detail Transaksi Pos (Error: {e_pos}).")
                prev_iwm_malam_real = existing_shift_payload.get("iwm_malam_real")
                if isinstance(prev_iwm_malam_real, list) and len(prev_iwm_malam_real) > 0:
                    print("⚠️ [FALLBACK IWM MALAM] Mempertahankan data IWM Malam Real (>= 16:45:00) dari jam sebelumnya agar pemisahan jam transaksi tetap terjaga!")
                    verified_iwm_night = True
                    iwm_malam_real_list = prev_iwm_malam_real
                    header_iwm = ["Timestamp", "Lokasi", "Karcis Anak", "Karcis Dewasa", "Parkir Gol I", "Parkir Gol II", "Parkir Gol III", "Parkir Motor", "Parkir Sepeda", "Total"]
                    iwm_malam_real_rows = [header_iwm] + [
                        ["", it.get("lokasi", ""), clean_number(str(it.get("karcis_anak", 0))), clean_number(str(it.get("karcis_dewasa", 0))),
                         clean_number(str(it.get("parkir_gol_1", 0))), clean_number(str(it.get("parkir_gol_2", 0))), clean_number(str(it.get("parkir_gol_3", 0))),
                         clean_number(str(it.get("parkir_motor", 0))), clean_number(str(it.get("parkir_sepeda", 0))), clean_number(str(it.get("total", 0)))]
                        for it in prev_iwm_malam_real
                    ]
                    late_sync_iwm_payload = existing_shift_payload.get("late_sync_iwm")
                    siang_iwm_prev = existing.get("siang", {}).get("iwm") or []
                    iwm_siang_corrected_rows = [header_iwm] + [
                        ["", it.get("lokasi", ""), clean_number(str(it.get("karcis_anak", 0))), clean_number(str(it.get("karcis_dewasa", 0))),
                         clean_number(str(it.get("parkir_gol_1", 0))), clean_number(str(it.get("parkir_gol_2", 0))), clean_number(str(it.get("parkir_gol_3", 0))),
                         clean_number(str(it.get("parkir_motor", 0))), clean_number(str(it.get("parkir_sepeda", 0))), clean_number(str(it.get("total", 0)))]
                        for it in siang_iwm_prev
                    ]

            # ------------------------------------------------------------------
            # C. REKALKULASI REKAP GABUNGAN SIANG & MALAM BERBASIS JAM TRANSAKSI REAL
            # ------------------------------------------------------------------
            if "siang" in existing and isinstance(existing["siang"], dict):
                siang_3a_for_rekap = data_3a_channels_siang_real
                if siang_3a_for_rekap is None:
                    siang_3a_ch = existing["siang"].get("tickets_3a_by_channel_visit") or {}
                    siang_3a_for_rekap = {
                        ch_k: [["", it.get("item", ""), it.get("kategori", ""), it.get("qty", 0), it.get("total", 0), it.get("lokasi", "")] for it in ch_items]
                        for ch_k, ch_items in siang_3a_ch.items()
                    }
                siang_iwm_for_rekap = iwm_siang_corrected_rows
                if not verified_iwm_night:
                    siang_iwm_items = existing["siang"].get("iwm") or []
                    siang_iwm_for_rekap = [["Header"]] + [
                        ["", it.get("lokasi", ""), it.get("karcis_anak", 0), it.get("karcis_dewasa", 0), it.get("parkir_gol_1", 0), it.get("parkir_gol_2", 0), it.get("parkir_gol_3", 0), it.get("parkir_motor", 0), it.get("parkir_sepeda", 0), it.get("total", 0)]
                        for it in siang_iwm_items
                    ]
                updated_siang_rekap = hitung_rekap_siang(siang_3a_for_rekap, siang_iwm_for_rekap, str_v)
                orig_siang_rekap = existing["siang"].get("rekap", {})
                if orig_siang_rekap.get("jam_str"):
                    updated_siang_rekap["jam_str"] = orig_siang_rekap["jam_str"]
                if orig_siang_rekap.get("update_str"):
                    updated_siang_rekap["update_str"] = orig_siang_rekap["update_str"]
                existing["siang"]["rekap"] = updated_siang_rekap

            # Hitung Rekap Malam 3A dan IWM secara langsung berdasarkan jam transaksi >= 16:45:00 (tanpa pengurangan buta)
            if verified_3a_night_by_time and data_3a_channels_malam_real is not None:
                rekap_3a_visit = hitung_rekap_siang(data_3a_channels_malam_real, [["Header"]], str_v)
            else:
                rekap_siang_3a = existing.get("siang", {}).get("rekap_3a", {})
                rekap_3a_visit = hitung_rekap_malam(data_3a_channels_visit, [["Header"]], rekap_siang_3a, str_v)

            if verified_iwm_night:
                rekap_iwm_visit = hitung_rekap_siang({}, iwm_malam_real_rows, str_v)
            else:
                rekap_siang_iwm = existing.get("siang", {}).get("rekap_iwm", {})
                rekap_iwm_visit = hitung_rekap_malam({}, data_iwm, rekap_siang_iwm, str_v)

            # Proteksi monotonik terpisah untuk Malam 3A dan Malam IWM
            old_malam_3a = existing_shift_payload.get("rekap_3a", {})
            old_malam_iwm = existing_shift_payload.get("rekap_iwm", {})
            if old_malam_3a and rekap_3a_visit.get("total_pengunjung", 0) < old_malam_3a.get("total_pengunjung", 0):
                print(f"⚠️ [MONOTONIC 3A MALAM] Mempertahankan rekap 3A Malam sebelumnya ({old_malam_3a.get('total_pengunjung')}).")
                rekap_3a_visit = old_malam_3a.copy()
                if existing_shift_payload.get("tickets_3a_by_channel_malam_real"):
                    tickets_3a_by_channel_malam_real = existing_shift_payload.get("tickets_3a_by_channel_malam_real")
            if old_malam_iwm and rekap_iwm_visit.get("total_pengunjung", 0) < old_malam_iwm.get("total_pengunjung", 0):
                print(f"⚠️ [MONOTONIC IWM MALAM] Mempertahankan rekap IWM Malam sebelumnya ({old_malam_iwm.get('total_pengunjung')}).")
                rekap_iwm_visit = old_malam_iwm.copy()
                if existing_shift_payload.get("iwm_malam_real"):
                    iwm_malam_real_list = existing_shift_payload.get("iwm_malam_real")

            # Gabungkan Rekap Malam dari 3A Malam Real + IWM Malam Real secara independen
            rekap_visit = rekap_3a_visit.copy()
            for k_field in ("total_pengunjung", "anak", "dewasa", "pps", "tsa", "motor", "mobil", "bus", "bus_gol_1", "bus_gol_2", "sepeda"):
                rekap_visit[k_field] = int(rekap_3a_visit.get(k_field, 0)) + int(rekap_iwm_visit.get(k_field, 0))
        else:
            rekap_visit = hitung_rekap_siang(data_3a_channels_visit, data_iwm, str_v)
            rekap_3a_visit = hitung_rekap_siang(data_3a_channels_visit, [["Header"]], str_v)
            rekap_iwm_visit = hitung_rekap_siang({}, data_iwm, str_v)

            # Proteksi monotonik per sumber (3A & IWM terpisah) agar reset/gangguan salah satu portal
            # pada pengecekan data susulan (18:00-23:00 Minggu) tidak menurunkan data valid sebelumnya
            old_rekap_3a = existing_shift_payload.get("rekap_3a", {})
            old_rekap_iwm = existing_shift_payload.get("rekap_iwm", {})
            restored_any = False
            if old_rekap_3a and rekap_3a_visit.get("total_pengunjung", 0) < old_rekap_3a.get("total_pengunjung", 0):
                print(f"⚠️ [MONOTONIC 3A] Data 3A turun dari {old_rekap_3a.get('total_pengunjung')} menjadi {rekap_3a_visit.get('total_pengunjung')}. Mempertahankan data 3A lama.")
                rekap_3a_visit = old_rekap_3a.copy()
                tickets_3a_list_visit = existing_shift_payload.get("tickets_3a_visit", tickets_3a_list_visit)
                tickets_3a_by_channel_visit = existing_shift_payload.get("tickets_3a_by_channel_visit", tickets_3a_by_channel_visit)
                if existing_shift_payload.get("stsu"):
                    stsu_channels_visit = existing_shift_payload.get("stsu")
                restored_any = True
            if old_rekap_iwm and rekap_iwm_visit.get("total_pengunjung", 0) < old_rekap_iwm.get("total_pengunjung", 0):
                print(f"⚠️ [MONOTONIC IWM] Data IWM turun dari {old_rekap_iwm.get('total_pengunjung')} menjadi {rekap_iwm_visit.get('total_pengunjung')}. Mempertahankan data IWM lama.")
                rekap_iwm_visit = old_rekap_iwm.copy()
                iwm_list = existing_shift_payload.get("iwm", iwm_list)
                restored_any = True
            if restored_any:
                for k_field in ("total_pengunjung", "anak", "dewasa", "pps", "tsa", "motor", "mobil", "bus", "bus_gol_1", "bus_gol_2", "sepeda"):
                    rekap_visit[k_field] = int(rekap_3a_visit.get(k_field, 0)) + int(rekap_iwm_visit.get(k_field, 0))

            if forced_siang_slot:
                try:
                    t_obj = datetime.strptime(str_v, "%Y-%m-%d")
                except Exception:
                    t_obj = datetime.now()
                h_d = {0: 'Senin', 1: 'Selasa', 2: 'Rabu', 3: 'Kamis', 4: 'Jumat', 5: 'Sabtu', 6: 'Minggu'}
                b_d = {1: 'Januari', 2: 'Februari', 3: 'Maret', 4: 'April', 5: 'Mei', 6: 'Juni', 7: 'Juli', 8: 'Agustus', 9: 'September', 10: 'Oktober', 11: 'November', 12: 'Desember'}
                upd_forced = f"{h_d[t_obj.weekday()]}, {t_obj.strftime('%d')} {b_d[t_obj.month]} {t_obj.strftime('%Y')} pukul {forced_siang_slot} WIB"
                for rk in (rekap_visit, rekap_3a_visit, rekap_iwm_visit):
                    if isinstance(rk, dict):
                        rk["jam_str"] = f"{forced_siang_slot}:00"
                        rk["update_str"] = upd_forced

            if is_sunday_late_sync_check:
                prev_tot = existing_shift_payload.get("rekap", {}).get("total_pengunjung", 0)
                prev_3a_tot = old_rekap_3a.get("total_pengunjung", 0)
                prev_iwm_tot = old_rekap_iwm.get("total_pengunjung", 0)
                d_tot = max(0, rekap_visit.get("total_pengunjung", 0) - prev_tot)
                d_3a = max(0, rekap_3a_visit.get("total_pengunjung", 0) - prev_3a_tot)
                d_iwm = max(0, rekap_iwm_visit.get("total_pengunjung", 0) - prev_iwm_tot)
                if d_tot > 0:
                    print(f"🔄 [DATA SUSULAN MINGGU {forced_siang_slot}] Terdeteksi tambahan +{d_tot} pengunjung (3A: +{d_3a}, IWM: +{d_iwm})!")
                else:
                    print(f"✅ [DATA SUSULAN MINGGU {forced_siang_slot}] Tidak ada penambahan data susulan (Total tetap {rekap_visit.get('total_pengunjung', 0)}).")

        # --- MONOTONIC FIX: Prevent data from dropping (e.g. portal resets at 18:00) ---
        old_rekap_visit = existing_shift_payload.get("rekap", {})
        if not (verified_iwm_night or verified_3a_night_by_time) and rekap_visit.get("total_pengunjung", 0) < old_rekap_visit.get("total_pengunjung", 0):
            print(f"⚠️ [MONOTONIC] Data pengunjung turun dari {old_rekap_visit.get('total_pengunjung')} menjadi {rekap_visit.get('total_pengunjung')}. Mempertahankan data lama.")
            jam_str = rekap_visit.get("jam_str")
            update_str = rekap_visit.get("update_str")
            rekap_visit = old_rekap_visit.copy()
            if jam_str: rekap_visit["jam_str"] = jam_str
            if update_str: rekap_visit["update_str"] = update_str
        # ---------------------------------------------------------------------------------
        
        # Build a history snapshot for this run
        new_rekap_for_history = rekap_visit
        existing_history = existing_shift_payload.get("history", [])
        
        if new_rekap_for_history:
            now_ts = datetime.now()
            if shift == "siang" and forced_siang_slot:
                fh, fm = [int(x) for x in forced_siang_slot.split(":")[:2]]
                now_ts = now_ts.replace(hour=fh, minute=fm, second=0, microsecond=0)
            else:
                minute_rounded = (now_ts.minute // 15) * 15
                now_ts = now_ts.replace(minute=minute_rounded, second=0, microsecond=0)
            snap_time = now_ts.strftime("%H:%M")
            snap_ts = now_ts.isoformat()
            
            # Cek apakah sudah ada snapshot untuk slot waktu ini (hindari duplikat)
            existing_slots = {h.get("jam") for h in existing_history}
            if snap_time not in existing_slots:
                snapshot = {
                    "timestamp": snap_ts,
                    "jam": snap_time,
                    "total_pengunjung": new_rekap_for_history.get("total_pengunjung", 0),
                    "anak": new_rekap_for_history.get("anak", 0),
                    "dewasa": new_rekap_for_history.get("dewasa", 0),
                    "pps": new_rekap_for_history.get("pps", 0),
                    "tsa": new_rekap_for_history.get("tsa", 0),
                    "motor": new_rekap_for_history.get("motor", 0),
                    "mobil": new_rekap_for_history.get("mobil", 0),
                    "bus": new_rekap_for_history.get("bus", 0),
                    "sepeda": new_rekap_for_history.get("sepeda", 0),
                    "rekap_3a": rekap_3a_visit,
                    "rekap_iwm": rekap_iwm_visit,
                    "tickets_3a_by_channel_visit": tickets_3a_by_channel_visit,
                    "iwm": iwm_list
                }
                if is_sunday_late_sync_check:
                    snapshot["sunday_late_sync_check"] = True
                if tickets_3a_by_channel_malam_real is not None:
                    snapshot["tickets_3a_by_channel_malam_real"] = tickets_3a_by_channel_malam_real
                if late_sync_3a_payload is not None:
                    snapshot["late_sync_3a"] = late_sync_3a_payload
                if iwm_malam_real_list is not None:
                    snapshot["iwm_malam_real"] = iwm_malam_real_list
                if late_sync_iwm_payload is not None:
                    snapshot["late_sync_iwm"] = late_sync_iwm_payload
                existing_history.append(snapshot)
                existing_history.sort(key=lambda x: x.get("jam", "00:00"))
                print(f"📸 [HISTORY] Snapshot pukul {snap_time} ditambahkan. Total snapshot hari ini: {len(existing_history)}")
            else:
                for h in existing_history:
                    if h.get("jam") == snap_time:
                        update_dict = {
                            "timestamp": snap_ts,
                            "total_pengunjung": new_rekap_for_history.get("total_pengunjung", 0),
                            "anak": new_rekap_for_history.get("anak", 0),
                            "dewasa": new_rekap_for_history.get("dewasa", 0),
                            "pps": new_rekap_for_history.get("pps", 0),
                            "tsa": new_rekap_for_history.get("tsa", 0),
                            "motor": new_rekap_for_history.get("motor", 0),
                            "mobil": new_rekap_for_history.get("mobil", 0),
                            "bus": new_rekap_for_history.get("bus", 0),
                            "sepeda": new_rekap_for_history.get("sepeda", 0),
                            "rekap_3a": rekap_3a_visit,
                            "rekap_iwm": rekap_iwm_visit,
                            "tickets_3a_by_channel_visit": tickets_3a_by_channel_visit,
                            "iwm": iwm_list
                        }
                        if is_sunday_late_sync_check:
                            update_dict["sunday_late_sync_check"] = True
                        if tickets_3a_by_channel_malam_real is not None:
                            update_dict["tickets_3a_by_channel_malam_real"] = tickets_3a_by_channel_malam_real
                        if late_sync_3a_payload is not None:
                            update_dict["late_sync_3a"] = late_sync_3a_payload
                        if iwm_malam_real_list is not None:
                            update_dict["iwm_malam_real"] = iwm_malam_real_list
                        if late_sync_iwm_payload is not None:
                            update_dict["late_sync_iwm"] = late_sync_iwm_payload
                        h.update(update_dict)
                        break
                print(f"🔄 [HISTORY] Snapshot pukul {snap_time} diperbarui.")

        # Prepare payload merging existing data based on mode
        payload = {
            "last_run": datetime.now().isoformat(),
            "rekap": rekap_visit,
            "rekap_3a": rekap_3a_visit,
            "rekap_iwm": rekap_iwm_visit,
            "stsu": stsu_channels_visit,
            "tickets_3a_visit": tickets_3a_list_visit,
            "tickets_3a_by_channel_visit": tickets_3a_by_channel_visit,
            "iwm": iwm_list,
            "history": existing_history
        }
        if tickets_3a_by_channel_malam_real is not None:
            payload["tickets_3a_by_channel_malam_real"] = tickets_3a_by_channel_malam_real
        if late_sync_3a_payload is not None:
            payload["late_sync_3a"] = late_sync_3a_payload
        if iwm_malam_real_list is not None:
            payload["iwm_malam_real"] = iwm_malam_real_list
        if late_sync_iwm_payload is not None:
            payload["late_sync_iwm"] = late_sync_iwm_payload
        
        existing["date"] = str_v
        if shift == "malam":
            existing["malam"] = payload
        else:
            existing["siang"] = payload
            # JANGAN PERNAH menghapus existing["malam"] apabila data malam sudah ada pada tanggal tersebut!
                
        print(f"✅ [LOKAL] Rekap Shift {shift.upper()} berhasil diproses. Pengunjung: {payload['rekap'].get('total_pengunjung', 0)}")

        # KIRIM LAPORAN INFOGRAFIS KE EMAIL PADA JAM 10:00, 12:00, DAN 16:30 (DITULIS 17:00 WIB)
        try:
            force_email = any(a.lower().strip() in ("email", "test_email") for a in sys.argv[1:])
            rekap_siang_for_email = existing.get("siang", {}).get("rekap") or rekap_visit
            render_dan_kirim_email_laporan(
                driver, db, str_v, current_slot_str, rekap_siang_for_email, existing, force_send=force_email
            )
        except Exception as e_rep:
            print(f"⚠️ [EMAIL REPORT] Error saat memproses laporan email: {e_rep}")

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2, ensure_ascii=False)
            
        print(f"✅ [LOKAL] Data Shift {shift.upper()} berhasil disimpan di {file_path}!")
        
        # CEK APAKAH DATA TETAP 0 SELAMA 2 JAM (8 SNAPSHOT TERAKHIR)
        if len(existing_history) >= 8:
            last_8 = existing_history[-8:]
            totals = [h.get("total_pengunjung", 0) for h in last_8]
            if all(t == 0 for t in totals):
                existing["stop_for_today"] = True
                print("🛑 [AUTO-STOP] Ragunan tutup (Data tetap 0 selama 2 jam). Scraper dihentikan untuk hari ini!")
            # Juga cek apakah data stabil (tidak berubah) di malam hari
            elif shift == "malam" and all(t == totals[0] for t in totals):
                existing["stop_for_today"] = True
                print("🛑 [AUTO-STOP] Data stabil (tidak berubah) selama 2 jam terakhir di malam hari. Scraper dihentikan untuk hari ini!")

        # PUSH TO FIREBASE
        if db:
            try:
                print("☁️ [FIREBASE] Mengunggah data ke Cloud Firestore...")
                # We save the entire 'existing' dict which contains both 'siang', 'malam' and 'date'
                db.collection("daily_records").document(str_v).set(existing)
                print(f"✅ [FIREBASE] Data tanggal {str_v} berhasil diunggah ke Cloud!")
            except Exception as e:
                print(f"❌ [FIREBASE] Gagal mengunggah data: {e}")

        print("\n🎉 SEMUA PROSES BERHASIL!")
        
    except Exception as e:
        print(f"\n❌ ERROR KRITIS: {e}")
    finally:
        driver.quit()

if __name__ == "__main__":
    main()
