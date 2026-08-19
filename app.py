import streamlit as st
import pandas as pd
import requests
import time
import os
from datetime import datetime

st.set_page_config(page_title="智能选股助手", layout="centered")
st.title("📈 智能选股助手 (云端全市场)")

# 缓存文件路径（在Streamlit Cloud上会保存在临时目录）
CACHE_DIR = "/tmp" if os.name != 'nt' else "."
CACHE_FILE = os.path.join(CACHE_DIR, "all_stocks.csv")
CACHE_TIME_FILE = os.path.join(CACHE_DIR, "last_update.txt")

def get_all_codes():
    """从东方财富获取全市场代码（只调用一次）"""
    url = "http://push2.eastmoney.com/api/qt/clist/get"
    params = {
        "pn": 1,
        "pz": 6000,
        "po": 1,
        "np": 1,
        "ut": "bd1d9ddb04089788cf9c27a6c1e9bc65",
        "fltt": 2,
        "invt": 2,
        "fid": "f3",
        "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",
        "fields": "f12"
    }
    resp = requests.get(url, params=params, timeout=15)
    data = resp.json()
    items = data.get("data", {}).get("diff", [])
    codes = []
    for item in items:
        code = item.get("f12", "")
        if code:
            if code.startswith('6') or code.startswith('5'):
                codes.append(f"sh{code}")
            elif code.startswith('0') or code.startswith('3'):
                codes.append(f"sz{code}")
    return codes

def fetch_sina_batch(batch):
    """批量请求新浪"""
    code_str = ",".join(batch)
    url = f"https://hq.sinajs.cn/list={code_str}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://finance.sina.com.cn/"
    }
    resp = requests.get(url, headers=headers, timeout=10)
    resp.encoding = 'gbk'
    lines = resp.text.strip().split('\n')
    batch_data = []
    for line in lines:
        if '=' not in line:
            continue
        try:
            var_name, content = line.split('=', 1)
            content = content.strip().strip('";')
            parts = content.split(',')
            if len(parts) < 15:
                continue
            name = parts[0]
            price = parts[3] if parts[3] else None
            pe = parts[13] if len(parts) > 13 and parts[13] else None
            pb = parts[14] if len(parts) > 14 and parts[14] else None
            code = var_name.replace('var hq_str_', '').replace('_', '.')
            batch_data.append([code, name, price, pe, pb])
        except:
            continue
    return batch_data

def refresh_cache():
    """抓取全市场并保存缓存"""
    # 1. 获取代码列表
    codes = get_all_codes()
    if not codes:
        raise RuntimeError("获取股票代码失败")
    st.success(f"获取到 {len(codes)} 只股票代码")

    # 2. 分批抓取行情（每批50只，间隔0.5秒）
    batch_size = 50
    all_data = []
    progress = st.progress(0)
    status = st.empty()
    total = len(codes)
    for i in range(0, total, batch_size):
        batch = codes[i:i+batch_size]
        status.text(f"进度 {i+1}-{min(i+batch_size, total)}/{total}")
        try:
            batch_data = fetch_sina_batch(batch)
            all_data.extend(batch_data)
        except Exception as e:
            st.warning(f"批次 {i//batch_size+1} 异常：{e}")
        progress.progress((i + batch_size) / total)
        time.sleep(0.5)  # 云端IP不易封，但依然保留适度间隔

    progress.empty()
    status.empty()
    if not all_data:
        raise RuntimeError("未获取到任何行情数据")

    df = pd.DataFrame(all_data, columns=['code', 'name', 'price', 'pe', 'pb'])
    df.to_csv(CACHE_FILE, index=False, encoding='utf-8-sig')
    # 记录更新时间
    with open(CACHE_TIME_FILE, 'w') as f:
        f.write(datetime.now().isoformat())
    return df

def load_data():
    """加载数据：若缓存存在且是当天的，直接读取；否则重新抓取"""
    today = datetime.now().date()
    need_refresh = True
    if os.path.exists(CACHE_FILE) and os.path.exists(CACHE_TIME_FILE):
        with open(CACHE_TIME_FILE, 'r') as f:
            last_time_str = f.read().strip()
        if last_time_str:
            last_time = datetime.fromisoformat(last_time_str)
            if last_time.date() == today:
                need_refresh = False

    if need_refresh:
        st.info("🔄 正在更新数据（首次或已过期）...")
        df = refresh_cache()
        st.success("✅ 数据更新完成")
    else:
        df = pd.read_csv(CACHE_FILE)
        st.info(f"📂 使用缓存数据（{datetime.now().strftime('%Y-%m-%d %H:%M')}）")
    return df

# --- 界面 ---
st.markdown("---")
st.caption("输入条件，例如：pe<20 and pb<2（支持 price、pe、pb）")
st.caption("📌 数据来源：新浪财经，全市场真实数据，每日自动更新")

condition = st.text_input("请输入选股条件", placeholder="例如: pe<20 and pb<2")

if st.button("🔍 开始选股", type="primary"):
    if not condition:
        st.warning("请输入条件")
    else:
        with st.spinner("正在加载数据..."):
            try:
                df = load_data()
                if df.empty:
                    st.warning("数据为空")
                else:
                    st.success(f"✅ 当前共 {len(df)} 只股票（含停牌、无数据）")
                    try:
                        query_str = condition.replace("and", "&").replace(" ", "")
                        result = df.query(query_str)
                        st.success(f"🎯 共找到 {len(result)} 只符合条件的股票")
                        st.dataframe(result.fillna('-'), use_container_width=True)
                    except Exception as e:
                        st.error(f"条件错误：{e}")
            except Exception as e:
                st.error(f"❌ 失败：{e}")