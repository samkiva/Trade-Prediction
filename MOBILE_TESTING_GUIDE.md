# Testing the Trading System from Your Phone

This guide shows you how to control the backtest engine from any device (phone, tablet, remote PC) via a simple REST API.

---

## 🚀 Step 1: Start the API Server (on your Desktop)

Open PowerShell and run:

```powershell
cd "C:\Users\Admin\Desktop\Trade Prediction"
python -m pip install fastapi uvicorn --quietly
python web_api.py
```

You should see:
```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Application startup complete
```

✅ Server is now listening on **port 8000**.

---

## 📌 Step 2: Find Your Desktop's Network IP

From PowerShell:

```powershell
ipconfig
```

Look for **IPv4 Address** under "Ethernet adapter" or "Wireless LAN adapter". Example: `192.168.1.50`

Let's call this `<your-pc-ip>`.

> 🔧 Firewall Check: Make sure Windows Firewall allows Python to listen on port 8000. If the API doesn't respond from your phone, add an exception.

---

## 📱 Step 3: Test from Your Phone

### Option A: Simple Curl (Terminal App)

Install a terminal app on your phone (e.g., **Termius**, **JuiceSSH**).

SSH into your desktop:

```bash
ssh Admin@<your-pc-ip>
cd "Trade Prediction"
python test_execution.py    # or any command
```

You'll see the terminal output on your phone.

---

### Option B: HTTP POST (Postman or Web Browser)

Install **Postman** on your phone (free app).

**Create a new POST request:**

- **URL:** `http://<your-pc-ip>:8000/run_backtest`
- **Body → form-data:**
  - `file` → select your CSV file (e.g., `xauusd_sample.csv`)
  - `initial_balance` → `10000`
  - `use_risk_controls` → `true`
  - `gap_slippage_pips` → `0`
  - `spread_model` → `0`

**Send the request.** You'll get back:

```json
{
  "summary": [
    {
      "metric": "Total Return %",
      "without_controls": 36.0,
      "with_controls": 180.0
    },
    ...
  ],
  "trades": [
    {
      "entry_idx": 5,
      "exit_idx": 8,
      "entry_price": 2000.50,
      "exit_price": 2001.20,
      ...
    }
  ]
}
```

---

### Option C: Quick Test Endpoint (No File Upload)

From your phone's browser or curl:

```
http://<your-pc-ip>:8000/sample
```

This runs the built-in sample and returns backtest results instantly.

**Example Postman:**
- **URL:** `http://<your-pc-ip>:8000/sample`
- **Method:** GET
- **Send** → you get the same JSON response

---

## 🎯 Common Use Cases

### Run backtest with different gap slippage

```bash
curl -F "file=@data.csv" \
     -F "gap_slippage_pips=5" \
     -F "spread_model=0.5" \
     http://<your-pc-ip>:8000/run_backtest
```

### Run WITHOUT risk controls

In Postman, set `use_risk_controls=false` in the form data.

### Test the sample instantly

```bash
curl http://<your-pc-ip>:8000/sample | python -m json.tool
```

(This pretty-prints the JSON response.)

---

## 🛠️ Troubleshooting

| Problem | Solution |
|---------|----------|
| "Connection refused" | Check if server is running; verify port 8000 is not blocked by firewall |
| "Timeout" | Use your desktop's LAN IP, not `127.0.0.1`; check WiFi connection |
| "CSV not found" | Ensure the file is in the working directory on desktop |
| "Module not found" | Run `pip install fastapi uvicorn pandas numpy` on desktop |

---

## 🌐 Next Level: Custom HTML UI

Create a simple HTML form and host it on your desktop to make it phone-friendly.

Save as `ui.html`:

```html
<!DOCTYPE html>
<html>
<head>
  <title>Backtest Control Panel</title>
  <style>
    body { font-family: Arial; max-width: 600px; margin: 40px auto; }
    input { margin: 10px 0; display: block; width: 100%; }
    button { background: #007bff; color: white; padding: 10px; cursor: pointer; }
    #result { margin-top: 20px; background: #f5f5f5; padding: 10px; }
  </style>
</head>
<body>
  <h1>Unified Backtest</h1>
  
  <form id="btForm">
    <label>Choose CSV:</label>
    <input type="file" id="csvFile" accept=".csv" required>
    
    <label>Initial Balance:</label>
    <input type="number" id="balance" value="10000" step="100">
    
    <label>Use Risk Controls:</label>
    <input type="checkbox" id="riskCtrl" checked>
    
    <label>Gap Slippage (pips):</label>
    <input type="number" id="gapSlip" value="0" step="0.5">
    
    <label>Spread Model (pips):</label>
    <input type="number" id="spreadMod" value="0" step="0.1">
    
    <button type="submit">Run Backtest</button>
  </form>
  
  <div id="result"></div>
  
  <script>
    document.getElementById('btForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const formData = new FormData();
      formData.append('file', document.getElementById('csvFile').files[0]);
      formData.append('initial_balance', document.getElementById('balance').value);
      formData.append('use_risk_controls', document.getElementById('riskCtrl').checked);
      formData.append('gap_slippage_pips', document.getElementById('gapSlip').value);
      formData.append('spread_model', document.getElementById('spreadMod').value);
      
      const res = await fetch('http://<YOUR-IP>:8000/run_backtest', {
        method: 'POST',
        body: formData
      });
      const data = await res.json();
      document.getElementById('result').innerHTML = 
        '<pre>' + JSON.stringify(data, null, 2) + '</pre>';
    });
  </script>
</body>
</html>
```

Open this in your phone's browser (on the same WiFi), and you have a full control panel!

---

## 🔒 Security Note

The API in `web_api.py` is designed for **local testing only**. For production deployment:

- Use HTTPS instead of HTTP
- Require authentication (API key, OAuth2, etc.)
- Restrict allowed file types and sizes
- Run behind a reverse proxy (nginx, etc.)
- Validate all inputs

For now, assume it's only accessbile from your local network.

---

## 🎓 Example Flow

1. **On Desktop:** `python web_api.py` (server starts)
2. **On Phone:** Open Postman
3. **Upload** `xauusd_sample.csv` with `initial_balance=5000`
4. **Receive** backtest results in real-time
5. **Adjust** parameters and re-test instantly
6. **Compare** results across different risk/execution settings

---

Enjoy testing from your phone! 📱✨
