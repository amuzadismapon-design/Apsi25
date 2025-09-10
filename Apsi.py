"""
Sistem Informasi Perusahaan (Streamlit)
File: company_info_system.py

Cara pakai:
1. Install dependencies: pip install streamlit pandas altair sqlite3
2. Jalankan: streamlit run company_info_system.py

Deskripsi singkat:
Aplikasi ini menyediakan CRUD untuk departemen dan karyawan,
serta analisis sederhana per-departemen menggunakan prinsip Teknik Industri
(seperti productivitas, takt time, utilisasi, throughput per pekerja, dan Pareto analysis).
Database: sqlite (file company.db di folder yang sama)

"""

import streamlit as st
import sqlite3
import pandas as pd
import altair as alt
import math
from datetime import datetime

DB_PATH = "company.db"

# ---------- Database helpers ----------

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            description TEXT,
            daily_demand REAL DEFAULT 0,
            avg_cycle_time REAL DEFAULT 0,
            available_minutes_per_day REAL DEFAULT 480,
            num_workers INTEGER DEFAULT 1
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            department_id INTEGER,
            role TEXT,
            FOREIGN KEY(department_id) REFERENCES departments(id)
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS pareto_issues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department_id INTEGER,
            issue TEXT,
            frequency INTEGER,
            FOREIGN KEY(department_id) REFERENCES departments(id)
        )
    ''')
    conn.commit()
    conn.close()


def run_query(query, params=()):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(query, params)
    rows = c.fetchall()
    conn.commit()
    conn.close()
    return rows

# ---------- Business logic / analysis ----------

def compute_productivity(output_per_day, workforce_hours_per_day):
    # Productivity: output per labor hour
    if workforce_hours_per_day <= 0:
        return 0
    return output_per_day / workforce_hours_per_day


def compute_takt_time(available_minutes, customer_demand_per_day):
    # Takt time in minutes per piece
    if customer_demand_per_day <= 0:
        return float('inf')
    return available_minutes / customer_demand_per_day


def compute_utilization(cycle_time_min, takt_time_min):
    # Utilization = takt_time / cycle_time (if cycle_time > 0)
    if cycle_time_min <= 0:
        return 0
    return min(1.0, takt_time_min / cycle_time_min)


def throughput_per_worker(output_per_day, num_workers):
    if num_workers <= 0:
        return 0
    return output_per_day / num_workers


def manpower_suggestion(cycle_time_min, available_minutes_per_day, desired_output):
    # Estimasi tenaga kerja minimal: total required process minutes / available minutes
    if cycle_time_min <= 0 or available_minutes_per_day <= 0:
        return 0
    total_minutes_needed = cycle_time_min * desired_output
    req_workers = math.ceil(total_minutes_needed / available_minutes_per_day)
    return max(1, req_workers)


def pareto_dataframe(department_id):
    rows = run_query("SELECT issue, frequency FROM pareto_issues WHERE department_id=?", (department_id,))
    if not rows:
        return pd.DataFrame(columns=["issue", "frequency"])
    df = pd.DataFrame(rows, columns=["issue", "frequency"]).sort_values(by="frequency", ascending=False)
    df["cum_freq"] = df["frequency"].cumsum()
    df["cum_pct"] = 100 * df["cum_freq"] / df["frequency"].sum()
    return df

# ---------- Seed sample data (if empty) ----------

def seed_data():
    rows = run_query("SELECT COUNT(*) FROM departments")
    if rows and rows[0][0] == 0:
        # Add sample departments
        run_query("INSERT INTO departments (name, description, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers) VALUES (?,?,?,?,?,?)",
                  ("Produksi", "Departemen produksi (mengolah bahan menjadi produk jadi)", 500, 0.5, 480, 12))
        run_query("INSERT INTO departments (name, description, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers) VALUES (?,?,?,?,?,?)",
                  ("QC", "Quality Control: pemeriksaan mutu produk", 500, 0.2, 480, 3))
        run_query("INSERT INTO departments (name, description, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers) VALUES (?,?,?,?,?,?)",
                  ("Warehouse", "Manajemen gudang dan distribusi", 500, 1.2, 480, 4))
        # Sample Pareto issues for Produksi (id likely 1)
        run_query("INSERT INTO pareto_issues (department_id, issue, frequency) VALUES (?,?,?)", (1, "Cacat bahan baku", 60))
        run_query("INSERT INTO pareto_issues (department_id, issue, frequency) VALUES (?,?,?)", (1, "Keterlambatan mesin", 40))
        run_query("INSERT INTO pareto_issues (department_id, issue, frequency) VALUES (?,?,?)", (1, "Prosedur kerja tidak standar", 30))

# ---------- Streamlit UI ----------

init_db()
seed_data()

st.set_page_config(page_title="Sistem Informasi Perusahaan", layout="wide")

st.title("Sistem Informasi Perusahaan — Analisis per Departemen (Teknik Industri)")

menu = st.sidebar.selectbox("Menu", ["Dashboard", "Daftar Departemen", "Tambah / Edit Departemen", "Karyawan", "Laporan & Analisis"]) 

if menu == "Dashboard":
    st.header("Dashboard Ringkas")
    depts = run_query("SELECT id, name, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers FROM departments")
    if not depts:
        st.info("Belum ada data departemen. Tambahkan departemen di menu 'Tambah / Edit Departemen'.")
    else:
        df = pd.DataFrame(depts, columns=["id", "name", "daily_demand", "avg_cycle_time", "available_minutes_per_day", "num_workers"]) 
        df_display = df.copy()
        df_display["productivity_per_hr"] = df_display.apply(lambda r: compute_productivity(r["daily_demand"], r["available_minutes_per_day"]/60 * r["num_workers"]), axis=1)
        df_display["takt_time_min"] = df_display.apply(lambda r: compute_takt_time(r["available_minutes_per_day"], r["daily_demand"]), axis=1)
        st.dataframe(df_display.set_index("name")[['daily_demand','num_workers','takt_time_min','productivity_per_hr']])

        st.markdown("---")
        st.subheader("Grafik Produktivitas per Departemen")
        chart = alt.Chart(df_display).mark_bar().encode(
            x='name',
            y='productivity_per_hr'
        ).properties(width=700, height=300)
        st.altair_chart(chart, use_container_width=True)

elif menu == "Daftar Departemen":
    st.header("Daftar Departemen")
    rows = run_query("SELECT id, name, description, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers FROM departments")
    if not rows:
        st.info("Belum ada departemen.")
    else:
        df = pd.DataFrame(rows, columns=["id","name","description","daily_demand","avg_cycle_time","available_minutes_per_day","num_workers"])
        for _, r in df.iterrows():
            with st.expander(f"{r['name']} (ID: {r['id']})"):
                st.write(r['description'])
                st.write(f"Permintaan harian (demand): {r['daily_demand']}")
                st.write(f"Rata-rata cycle time (menit): {r['avg_cycle_time']}")
                st.write(f"Jumlah pekerja: {r['num_workers']}")
                if st.button(f"Lihat Analisis: {r['name']}", key=f"anal_{r['id']}"):
                    st.session_state['selected_dept'] = int(r['id'])

        if 'selected_dept' in st.session_state:
            dept_id = st.session_state['selected_dept']
            dept_row = run_query("SELECT id, name, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers FROM departments WHERE id=?", (dept_id,))[0]
            st.markdown("---")
            st.subheader(f"Analisis Departemen: {dept_row[1]}")
            daily_demand, cycle_time, avail_min, workers = dept_row[2], dept_row[3], dept_row[4], dept_row[5]

            takt = compute_takt_time(avail_min, daily_demand)
            util = compute_utilization(cycle_time, takt)
            prod = compute_productivity(daily_demand, (avail_min/60) * workers)
            thp = throughput_per_worker(daily_demand, workers)
            suggested_workers = manpower_suggestion(cycle_time, avail_min, daily_demand)

            st.metric("Takt Time (menit per unit)", f"{takt:.2f}")
            st.metric("Utilisasi (estimasi)", f"{util*100:.1f}%")
            st.metric("Produktivitas (unit per pekerja per hari)", f"{thp:.2f}")
            st.metric("Saran Jumlah Pekerja (minimal)", f"{suggested_workers}")

            st.markdown("#### Rekomendasi Teknik Industri")
            st.write("- Jika utilisasi mendekati 100% => perhatikan kemungkinan bottleneck, lakukan balancing line atau tambah kapasitas.")
            st.write("- Jika takt time < cycle time => proses lebih lambat dari permintaan; identifikasi dan kurangi waktu tunggu atau optimalkan setup.")
            st.write("- Pertimbangkan penerapan 5S, SMED, standard operating procedures, dan preventive maintenance pada departemen produksi.")

            st.markdown("#### Analisis Pareto (Masalah)")
            df_p = pareto_dataframe(dept_id)
            if df_p.empty:
                st.info("Belum ada data masalah/issue untuk analisis Pareto. Tambahkan di menu 'Laporan & Analisis'.")
            else:
                st.dataframe(df_p)
                bars = alt.Chart(df_p.reset_index()).mark_bar().encode(
                    x='issue',
                    y='frequency'
                ).properties(width=700, height=300)
                line = alt.Chart(df_p.reset_index()).mark_line(color='red').encode(
                    x='issue',
                    y='cum_pct'
                )
                st.altair_chart(bars + line, use_container_width=True)

elif menu == "Tambah / Edit Departemen":
    st.header("Tambah atau Edit Departemen")
    with st.form(key='dept_form'):
        name = st.text_input("Nama Departemen")
        desc = st.text_area("Deskripsi")
        daily_demand = st.number_input("Permintaan harian (unit)", min_value=0.0, value=100.0)
        avg_cycle = st.number_input("Rata-rata cycle time (menit per unit)", min_value=0.0, value=1.0)
        avail_min = st.number_input("Available minutes per day (mis. 480)", min_value=0.0, value=480.0)
        num_workers = st.number_input("Jumlah pekerja", min_value=1, value=1)
        submit = st.form_submit_button("Simpan Departemen")
        if submit:
            try:
                run_query("INSERT INTO departments (name, description, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers) VALUES (?,?,?,?,?,?)",
                          (name, desc, daily_demand, avg_cycle, avail_min, int(num_workers)))
                st.success("Departemen berhasil ditambahkan.")
            except Exception as e:
                st.error(f"Gagal menyimpan departemen: {e}")

    st.markdown("---")
    st.subheader("Edit atau Hapus")
    rows = run_query("SELECT id, name FROM departments")
    if rows:
        df = pd.DataFrame(rows, columns=["id","name"] )
        sel = st.selectbox("Pilih departemen", options=df['name'])
        if sel:
            row = run_query("SELECT id, name, description, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers FROM departments WHERE name=?", (sel,))[0]
            if st.button("Hapus Departemen"):
                run_query("DELETE FROM departments WHERE id=?", (row[0],))
                st.success("Departemen dihapus.")

elif menu == "Karyawan":
    st.header("Manajemen Karyawan")
    st.subheader("Tambah Karyawan")
    depts = run_query("SELECT id, name FROM departments")
    if not depts:
        st.info("Tambahkan departemen terlebih dahulu.")
    else:
        df_depts = pd.DataFrame(depts, columns=["id","name"]) 
        with st.form(key='emp_form'):
            emp_name = st.text_input("Nama Karyawan")
            dept_choice = st.selectbox("Departemen", df_depts['name'])
            role = st.text_input("Jabatan / Peran")
            submit_emp = st.form_submit_button("Tambah Karyawan")
            if submit_emp:
                dept_id = int(df_depts[df_depts['name'] == dept_choice]['id'].iloc[0])
                run_query("INSERT INTO employees (name, department_id, role) VALUES (?,?,?)", (emp_name, dept_id, role))
                st.success("Karyawan ditambahkan.")

    st.markdown("---")
    st.subheader("Daftar Karyawan")
    rows = run_query("SELECT e.id, e.name, d.name, e.role FROM employees e LEFT JOIN departments d ON e.department_id=d.id ORDER BY d.name")
    if rows:
        df_emp = pd.DataFrame(rows, columns=["id","name","department","role"]) 
        st.dataframe(df_emp)

elif menu == "Laporan & Analisis":
    st.header("Laporan & Analisis")
    st.markdown("Gunakan bagian ini untuk memasukkan data masalah (untuk Pareto), dan menjalankan analisis lebih lanjut per departemen.")

    depts = run_query("SELECT id, name FROM departments")
    if not depts:
        st.info("Tambahkan departemen terlebih dahulu.")
    else:
        df_depts = pd.DataFrame(depts, columns=["id","name"]) 
        sel = st.selectbox("Pilih departemen untuk analisis", df_depts['name'])
        dept_id = int(df_depts[df_depts['name'] == sel]['id'].iloc[0])

        st.subheader("Tambah Issue (untuk Analisis Pareto)")
        with st.form(key='pareto_form'):
            issue = st.text_input("Issue / Masalah")
            freq = st.number_input("Frekuensi (berapa kali terjadi)", min_value=1, value=1)
            submit_issue = st.form_submit_button("Tambahkan Issue")
            if submit_issue:
                run_query("INSERT INTO pareto_issues (department_id, issue, frequency) VALUES (?,?,?)", (dept_id, issue, int(freq)))
                st.success("Issue ditambahkan.")

        st.markdown("---")
        st.subheader("Run Analisis Lengkap")
        dept = run_query("SELECT id, name, daily_demand, avg_cycle_time, available_minutes_per_day, num_workers FROM departments WHERE id=?", (dept_id,))[0]
        daily_demand, cycle_time, avail_min, workers = dept[2], dept[3], dept[4], dept[5]

        if st.button("Jalankan Analisis Teknik Industri"):
            takt = compute_takt_time(avail_min, daily_demand)
            util = compute_utilization(cycle_time, takt)
            prod = compute_productivity(daily_demand, (avail_min/60) * workers)
            thp = throughput_per_worker(daily_demand, workers)
            suggested_workers = manpower_suggestion(cycle_time, avail_min, daily_demand)

            st.write(f"**Takt Time**: {takt:.2f} menit per unit")
            st.write(f"**Utilisasi**: {util*100:.1f}%")
            st.write(f"**Produktivitas**: {prod:.2f} unit per jam (gabungan pekerja)")
            st.write(f"**Throughput per pekerja**: {thp:.2f} unit / hari")
            st.write(f"**Saran jumlah pekerja minimal**: {suggested_workers}")

            st.markdown("#### Rekomendasi per Prinsip Teknik Industri")
            st.write("1. Work Study & Time Study: lakukan pengukuran cycle time lebih rinci (observasi, stopwatch) untuk mencari potensi pengurangan waktu.")
            st.write("2. Line Balancing: jika produksi berupa lini, lakukan balancing untuk mengurangi idle time pada stasiun.")
            st.write("3. 5S & Kaizen: perbaikan lingkungan kerja untuk mengurangi waste (waktu dan gerakan).")
            st.write("4. Preventive Maintenance: gantikan breakdown-related downtime dengan jadwal perawatan.")
            st.write("5. SOP & Training: standardisasi kerja dan pelatihan untuk menurunkan variasi proses.")

            st.markdown("#### Output Analisis Singkat (Checklist)")
            checklist = {
                'Apakah cycle time terukur dengan baik?': cycle_time > 0,
                'Utilisasi > 0.9 (potensi bottleneck)': util > 0.9,
                'Productivity rendah dibanding benchmark (user-defined)': prod < 1.0,
                'Pareto issues tersedia': not pareto_dataframe(dept_id).empty
            }
            for k,v in checklist.items():
                st.write(("✅" if v else "❌") + " " + k)

            st.success("Analisis selesai. Simpan screenshot Laporan jika diperlukan.")

# Footer
st.markdown("---")
st.caption(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

# End of file
