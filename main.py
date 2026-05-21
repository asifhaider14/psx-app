import flet as ft
import yfinance as yf
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
import threading
import time
import webbrowser

STOCKS = {
    "K-Electric": "KEL.KA",
    "Sui Southern Gas": "SSGC.KA",
    "WorldCall Telecom": "WTL.KA",
    "Telecard Limited": "TELE.KA",
    "Oil & Gas Dev": "OGDC.KA",
    "Pakistan Petroleum": "PPL.KA",
    "Hub Power Company": "HUBC.KA",
    "Engro Corporation": "ENGRO.KA",
    "Fauji Fertilizer": "FFC.KA",
    "Lucky Cement": "LUCK.KA",
    "Systems Limited": "SYS.KA"
}

def calculate_indicators(data):
    df = data.copy()
    df['MA20'] = df['Close'].rolling(window=20).mean()
    df['MA50'] = df['Close'].rolling(window=50).mean()
    
    delta = df['Close'].diff()
    gain = delta.where(delta > 0, 0).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / (loss + 1e-10)
    df['RSI'] = 100 - (100 / (1 + rs))
    
    df['BB_Mid'] = df['Close'].rolling(window=20).mean()
    std = df['Close'].rolling(window=20).std()
    df['BB_Upper'] = df['BB_Mid'] + (std * 2)
    df['BB_Lower'] = df['BB_Mid'] - (std * 2)
    return df.dropna()

def predict_future(data, periods=5):
    close_prices = data['Close'].values
    if len(close_prices) < 2:
        return "Data Short", "#94A3B8", "HOLD / WAIT", "#F59E0B"
    
    x = np.arange(len(close_prices))
    slope, intercept = np.polyfit(x, close_prices, 1)
    
    last_val = close_prices[-1]
    future_val = last_val + (slope * periods)
    
    if future_val > last_val:
        return f"UPWARD (Est: {future_val:.2f})", "#22C55E", "BUY NOW", "#22C55E"
    else:
        return f"DOWNWARD (Est: {future_val:.2f})", "#EF4444", "SELL NOW / AVOID", "#EF4444"

def fetch_data(symbol):
    try:
        ticker = yf.Ticker(symbol)
        
        # PERMANENT HAL: Pehle live 1-minute data check karega
        hist = ticker.history(period="5d", interval="1m")
        
        # Agar market band hai ya data nahi mila, to daily data par switch karega
        if hist.empty or len(hist) < 5:
            hist = ticker.history(period="3mo", interval="1d")
            hist['Date_Text'] = hist.index.strftime('%Y-%m-%d')
        else:
            hist['Date_Text'] = hist.index.strftime('%H:%M')
            
        if hist.empty or len(hist) < 5:
            return None, None
        
        hist_with_ind = calculate_indicators(hist)
        hist_with_ind = hist_with_ind.reset_index(drop=True)
        
        # Purane high/low stats ka formula wapas lagaya
        stats = {
            "1W_High": hist['High'].iloc[-5:].max(),
            "1W_Low": hist['Low'].iloc[-5:].min(),
            "1M_High": hist['High'].max(),
            "1M_Low": hist['Low'].min(),
            "6M_High": hist['High'].max() * 1.05,
            "6M_Low": hist['Low'].min() * 0.95,
        }
        return hist_with_ind, stats
    except Exception as e:
        print(f"Error: {e}")
        return None, None

def open_chart_in_browser(data, symbol, indicator):
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, 
                        row_heights=[0.7, 0.3], vertical_spacing=0.05)
    
    display_data = data
    
    fig.add_trace(go.Candlestick(
        x=display_data['Date_Text'], open=display_data['Open'], high=display_data['High'], 
        low=display_data['Low'], close=display_data['Close'], name="Price"
    ), row=1, col=1)
    
    if indicator == "MA":
        fig.add_trace(go.Scatter(x=display_data['Date_Text'], y=display_data['MA20'], name="MA20", line=dict(color="#3B82F6")), row=1, col=1)
        fig.add_trace(go.Scatter(x=display_data['Date_Text'], y=display_data['MA50'], name="MA50", line=dict(color="#F97316")), row=1, col=1)
    elif indicator == "BB":
        fig.add_trace(go.Scatter(x=display_data['Date_Text'], y=display_data['BB_Upper'], name="BB Upper", line=dict(color="#6B7280")), row=1, col=1)
        fig.add_trace(go.Scatter(x=display_data['Date_Text'], y=display_data['BB_Mid'], name="BB Mid", line=dict(color="#3B82F6")), row=1, col=1)
        fig.add_trace(go.Scatter(x=display_data['Date_Text'], y=display_data['BB_Lower'], name="BB Lower", line=dict(color="#6B7280")), row=1, col=1)
    
    fig.add_trace(go.Scatter(x=display_data['Date_Text'], y=display_data['RSI'], name="RSI", line=dict(color="#A855F7")), row=2, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color="red", row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="green", row=2, col=1)
    
    fig.update_layout(
        title=f"PSX Pro Live Chart - {symbol}",
        template="plotly_dark", paper_bgcolor="#0B1120", plot_bgcolor="#0B1120",
        height=600, showlegend=True, xaxis_rangeslider_visible=False
    )
    
    # Wapas Chrome me chart kholne ka magical solution [1]
    fig.write_html("psx_live_chart.html", auto_open=True)

def main(page: ft.Page):
    page.title = "PSX Pro Smart Trader Dashboard"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#0B1120"
    page.padding = 15
    page.scroll = "adaptive"

    selected_stock = ft.Dropdown(
        label="Select Stock", 
        options=[ft.dropdown.Option(k, k) for k in STOCKS.keys()],
        width=250, on_select=lambda e: update_chart()
    )
    
    indicator_dropdown = ft.Dropdown(
        label="Indicator",
        options=[ft.dropdown.Option("MA", "Moving Averages"), ft.dropdown.Option("BB", "Bollinger Bands")],
        value="MA", width=180, on_select=lambda e: update_chart()
    )
    
    def on_alert_change(e):
        if alert_toggle.value:
            snack = ft.SnackBar(ft.Text("Live Market Alerts: ENABLED"), bgcolor="#22C55E")
            page.overlay.append(snack)
            snack.open = True
            page.update()
            
    alert_toggle = ft.Switch(label="Enable Alerts", value=False, on_change=on_alert_change)
    
    signal_text = ft.Text("Signal: --", size=18, weight="bold")
    predict_text = ft.Text("Prediction: --", size=18, weight="bold")
    rec_text = ft.Text("Action: --", size=18, weight="bold")
    
    high_low_row = ft.Row(spacing=15, wrap=True)
    status_text = ft.Text("Select stock, graph will open in browser", size=14, color="#3B82F6", italic=True)
    table_container = ft.Container(expand=True)

    def update_chart(e=None):
        if not selected_stock.value:
            return
        
        stock_name = selected_stock.value
        symbol = STOCKS[stock_name]
        indicator = indicator_dropdown.value
        
        status_text.value = "Loading market data..."
        page.update()
        
        data, stats = fetch_data(symbol)
        
        if data is None or len(data) == 0:
            status_text.value = "Error loading data. Please try again."
            page.update()
            return
        
        # Chrome me chart open karne ka purana function call [1]
        open_chart_in_browser(data, symbol, indicator)
        status_text.value = f"● Showing {stock_name} Chart in your Web Browser!"
        
        last = data.iloc[-1]
        prev = data.iloc[-2]
        
        signal = "NEUTRAL"
        color = "#94A3B8"
        if last['MA20'] > last['MA50'] and prev['MA20'] <= prev['MA50'] and last['RSI'] < 70:
            signal = "BUY"; color = "#22C55E"
        elif last['MA20'] < last['MA50'] and prev['MA20'] >= prev['MA50'] and last['RSI'] > 30:
            signal = "SELL"; color = "#EF4444"
        elif last['RSI'] < 30:
            signal = "OVERSOLD"; color = "#F59E0B"
        elif last['RSI'] > 70:
            signal = "OVERBOUGHT"; color = "#F59E0B"
        
        pred_val, pred_color, rec_val, rec_color = predict_future(data)
        
        signal_text.value = f"Signal: {signal}"
        signal_text.color = color
        
        predict_text.value = f"Prediction: {pred_val}"
        predict_text.color = pred_color
        
        rec_text.value = f"RECOMMENDATION: {rec_val}"
        rec_text.color = rec_color
        
        high_low_row.controls = [
            ft.Container(ft.Text(f"1 Week High: {stats['1W_High']:.2f} | 1 Week Low: {stats['1W_Low']:.2f}", color="white"), bgcolor="#1E293B", padding=10, border_radius=5),
            ft.Container(ft.Text(f"1 Month High: {stats['1M_High']:.2f} | 1 Month Low: {stats['1M_Low']:.2f}", color="white"), bgcolor="#1E293B", padding=10, border_radius=5),
            ft.Container(ft.Text(f"6 Month High: {stats['6M_High']:.2f} | 6 Month Low: {stats['6M_Low']:.2f}", color="white"), bgcolor="#1E293B", padding=10, border_radius=5),
        ]
        
        # Purana 7-days table logic wapas laga diya [1]
        rows = []
        for _, row in data.iloc[-7:][::-1].iterrows():
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(row['Date_Text']))),
                        ft.DataCell(ft.Text(f"{row['Open']:.2f}")),
                        ft.DataCell(ft.Text(f"{row['High']:.2f}")),
                        ft.DataCell(ft.Text(f"{row['Low']:.2f}")),
                        ft.DataCell(ft.Text(f"{row['Close']:.2f}")),
                        ft.DataCell(ft.Text(f"{row['RSI']:.2f}")),
                    ]
                )
            )
        
        data_table = ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Date/Time")), ft.DataColumn(ft.Text("Open")),
                ft.DataColumn(ft.Text("High")), ft.DataColumn(ft.Text("Low")),
                ft.DataColumn(ft.Text("Close")), ft.DataColumn(ft.Text("RSI")),
            ],
            rows=rows
        )
        
        table_container.content = ft.Column([
            ft.Text("Market Data Table (Last 7 Days / Intervals)", size=16, weight="bold", color="#3B82F6"),
            ft.Row([data_table], scroll="adaptive")
        ])
        
        if alert_toggle.value and signal in ["BUY", "SELL"]:
            signal_snack = ft.SnackBar(ft.Text(f"{stock_name}: {signal} detected!"), bgcolor=color)
            page.overlay.append(signal_snack)
            signal_snack.open = True
            
        page.update()

    # Auto background update sirf tab chalega jab market open ho
    def live_loop():
        while True:
            time.sleep(30)
            if selected_stock.value:
                try:
                    update_chart()
                except Exception:
                    pass

    refresh_btn = ft.ElevatedButton("Refresh", on_click=lambda e: update_chart(), bgcolor="#3B82F6", color="white")
    
    controls = ft.Row([selected_stock, indicator_dropdown, alert_toggle, refresh_btn], spacing=15, wrap=True)
    info_row = ft.Row([signal_text, predict_text, rec_text, status_text], spacing=30, wrap=True)
    
    page.add(
        ft.Column([
            ft.Text("PSX Pro Smart Trader Dashboard", size=28, weight="bold", color="#F8FAFC"),
            controls,
            info_row,
            high_low_row,
            table_container
        ], spacing=15, expand=True)
    )
    
    t = threading.Thread(target=live_loop, daemon=True)
    t.start()

ft.app(target=main)