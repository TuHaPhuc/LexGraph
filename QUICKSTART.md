# 🚀 Hướng dẫn chạy Legal Graph Chat

## Yêu cầu hệ thống

- Python 3.10+
- Node.js 18+
- Docker (cho Neo4j)
- ChromaDB Cloud (đã cấu hình sẵn)

## Cấu trúc port

| Service  | Port  | Mô tả             |
|----------|-------|--------------------|
| Backend  | 8032  | FastAPI (uvicorn)  |
| Frontend | 3032  | Vite dev server    |
| Ollama   | 11435 | Local LLM server   |
| Neo4j Browser | 7474 | Graph visualization |
| Neo4j Bolt | 7687 | Database connection |

## Domain

| Domain                      | Proxy tới      |
|-----------------------------|----------------|
| chatailuat.hcm.it.com      | localhost:3032 |
| aichatbot.hcm.it.com       | localhost:3000 |

---

## 1. Cấu hình lần đầu

```bash
cd /home/anhcuong/legal-graph

# Tạo file .env từ template (nếu chưa có)
cp .env.example .env
# Sửa .env điền API keys thực tế:
#   GEMINI_API_KEY=...
#   CHROMA_API_KEY=...
#   CHROMA_TENANT=...
#   NEO4J_URI=bolt://localhost:7687
#   NEO4J_USERNAME=neo4j
#   NEO4J_PASSWORD=legal_graph_2026!
#   OLLAMA_HOST=http://localhost:11435
```

### Cài đặt dependencies

```bash
# Backend - kích hoạt virtualenv và cài packages
source /home/anhcuong/legal-graph/legal-graph/bin/activate
pip install -r requirements.txt

# Frontend
cd frontend
npm install
cd ..
```

---

## 2. Khởi động Neo4j Docker

```bash
cd /home/anhcuong/legal-graph

# Khởi động Neo4j (chạy nền)
docker compose -f docker-compose.neo4j.yml up -d

# Kiểm tra Neo4j đã sẵn sàng
curl -s http://localhost:7474 | head -1
# Phải trả về HTML → Neo4j Browser sẵn sàng

# Truy cập Neo4j Browser
# URL: http://localhost:7474
# Connect URL: bolt://localhost:7687
# Username: neo4j
# Password: legal_graph_2026!
```

### Quản lý Neo4j Docker

```bash
# Xem logs
docker compose -f docker-compose.neo4j.yml logs -f --tail=50

# Restart
docker compose -f docker-compose.neo4j.yml restart

# Dừng (giữ data)
docker compose -f docker-compose.neo4j.yml down

# Dừng + xóa data (CẢNH BÁO: mất toàn bộ graph)
docker compose -f docker-compose.neo4j.yml down -v

# Kiểm tra thống kê
source legal-graph/bin/activate
python scripts/diagnostics/check_neo4j_stats.py
```

### Cấu hình Neo4j

| Tham số | Giá trị | File |
|---------|---------|------|
| Version | neo4j:5.26.0 Community | docker-compose.neo4j.yml |
| Network | host mode | docker-compose.neo4j.yml |
| Page Cache | 4GB | docker-compose.neo4j.yml |
| Heap | 2-4GB | docker-compose.neo4j.yml |
| Data | ~/neo4j-legal/data | docker-compose.neo4j.yml |
| Logs | ~/neo4j-legal/logs | docker-compose.neo4j.yml |

### Neo4j Browser Styling

Để cấu hình màu sắc node theo loại entity:
1. Mở Neo4j Browser: http://localhost:7474
2. Gõ `:style` → Click "Reset" → Paste nội dung từ `config/neo4j_browser_style.grass` → Click "Update"
3. Xem hướng dẫn chi tiết: `docs/NEO4J_BROWSER_STYLING.md`

---

## 2.5. Cài đặt Ollama (Local LLM - không cần root)

Ollama cho phép chạy LLM local (qwen3, qwen3.5, llama, ...) với GPU NVIDIA. Server hiện có **2x NVIDIA RTX A6000 (49GB VRAM)**.

### Cài đặt không cần root

```bash
# Tải binary từ GitHub releases
mkdir -p ~/ollama-install && cd ~/ollama-install
curl -fsSL -o ollama-linux-amd64.tar.zst \
  "https://github.com/ollama/ollama/releases/download/v0.17.7/ollama-linux-amd64.tar.zst"

# Giải nén
tar --zstd -xf ollama-linux-amd64.tar.zst

# Cài vào ~/.local (user space)
mkdir -p ~/.local/bin
cp bin/ollama ~/.local/bin/ollama
cp -r lib ~/.local/

# Thêm vào PATH (chỉ cần chạy 1 lần)
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc

# Kiểm tra
ollama --version
```

### Khởi động Ollama server

> **Lưu ý:** Nếu hệ thống đã có Ollama chạy bởi root (systemd) trên port `11434`, dùng port khác (vd: `11435`).

```bash
# Kiểm tra port 11434 đã bị chiếm chưa
ss -tlnp | grep 11434

# Nếu port 11434 trống:
nohup ollama serve > ~/legal-graph/logs/ollama.log 2>&1 &

# Nếu port 11434 đã bị chiếm (chạy trên port 11435):
OLLAMA_HOST=0.0.0.0:11435 nohup ~/.local/bin/ollama serve \
  > ~/legal-graph/logs/ollama.log 2>&1 &

# Kiểm tra
curl -s http://localhost:11435/
# Phải trả về: "Ollama is running"
```

### Pull models

```bash
# Set biến host (nếu dùng port khác)
export OLLAMA_HOST=http://localhost:11435

# qwen3:8b - model chính, hỗ trợ thinking
ollama pull qwen3:8b

# qwen3.5:9b - mới nhất, thinking mạnh hơn
ollama pull qwen3.5:9b

# Kiểm tra danh sách models
ollama list
```

### Kiểm tra thinking + streaming

```bash
cd /home/anhcuong/legal-graph
source legal-graph/bin/activate
OLLAMA_HOST=http://localhost:11435 python3 scripts/test_ollama.py
```

Kết quả mong đợi: **6/6 tests passed**.

### Quản lý Ollama

```bash
# Xem logs
tail -f ~/legal-graph/logs/ollama.log

# Kiểm tra GPU usage
nvidia-smi

# Dừng Ollama
pkill -f "ollama serve"

# Kiểm tra models đã pull
OLLAMA_HOST=http://localhost:11435 ollama list
```

### Cấu hình Ollama cho hệ thống

| Tham số | Giá trị | Mô tả |
|---------|---------|-------|
| Port | 11435 (hoặc 11434) | Tránh conflict với root Ollama |
| Models | qwen3:8b, qwen3.5:9b | Hỗ trợ thinking mode |
| GPU | 2x RTX A6000 (49GB) | Đủ chạy model 8-9B với full context |
| VRAM usage | ~5-7GB per model | Tự quản lý bởi Ollama |

### Sử dụng trong Admin Panel

Sau khi Ollama chạy, vào **Admin Panel** (đăng nhập admin) → chọn **Ollama Local** cho từng bước pipeline → chọn model (qwen3:8b, qwen3.5:9b, ...).

---

## 3. Chạy thủ công (development)

Mở 2 terminal riêng:

**Terminal 1 - Backend:**
```bash
cd /home/anhcuong/legal-graph
source legal-graph/bin/activate
uvicorn app.api:app --host 0.0.0.0 --port 8032
```

**Terminal 2 - Frontend:**
```bash
cd /home/anhcuong/legal-graph/frontend
npm run dev
```

---

## 4. Chạy nền (production - nohup)

```bash
cd /home/anhcuong/legal-graph

# Tạo thư mục logs nếu chưa có
mkdir -p logs

# Kích hoạt virtualenv
source legal-graph/bin/activate

# Chạy Ollama (nền) - nếu chưa chạy
OLLAMA_HOST=0.0.0.0:11435 nohup ~/.local/bin/ollama serve > logs/ollama.log 2>&1 &
echo $! > logs/ollama.pid

# Chạy Backend (nền)
nohup uvicorn app.api:app --host 0.0.0.0 --port 8032 > logs/backend.log 2>&1 &
echo $! > logs/backend.pid

# Chạy Frontend (nền)
cd frontend
nohup npm run dev > ../logs/frontend.log 2>&1 &
echo $! > ../logs/frontend.pid
cd ..
```

---

## 5. Kiểm tra trạng thái

```bash
# Kiểm tra process đang chạy
ps aux | grep -E "uvicorn|vite|ollama" | grep -v grep

# Kiểm tra port
ss -tlnp | grep -E "8032|3032|11435|7474|7687"

# Test backend API
curl -s http://localhost:8032/api/health | head

# Test frontend
curl -s -o /dev/null -w "%{http_code}" http://localhost:3032

# Test Ollama
curl -s http://localhost:11435/
# → "Ollama is running"

# Test Neo4j
curl -s -o /dev/null -w "%{http_code}" http://localhost:7474
docker compose -f docker-compose.neo4j.yml ps
```

---

## 6. Xem logs

```bash
# Backend log (realtime)
tail -f logs/backend.log

# Frontend log (realtime)
tail -f logs/frontend.log
```

---

## 7. Dừng services

```bash
# Cách 1: Dừng theo PID file
kill $(cat logs/backend.pid) 2>/dev/null
kill $(cat logs/frontend.pid) 2>/dev/null
kill $(cat logs/ollama.pid) 2>/dev/null

# Cách 2: Dừng theo port
kill $(lsof -t -i:8032) 2>/dev/null
kill $(lsof -t -i:3032) 2>/dev/null
kill $(lsof -t -i:11435) 2>/dev/null

# Cách 3: Dừng tất cả
pkill -f "uvicorn app.api:app"
pkill -f "vite"
pkill -f "ollama serve"
```

---

## 8. Restart nhanh

```bash
cd /home/anhcuong/legal-graph

# Dừng cũ
kill $(lsof -t -i:8032) 2>/dev/null
kill $(lsof -t -i:3032) 2>/dev/null
kill $(lsof -t -i:11435) 2>/dev/null
sleep 2

# Chạy lại
source legal-graph/bin/activate

# Ollama
OLLAMA_HOST=0.0.0.0:11435 nohup ~/.local/bin/ollama serve > logs/ollama.log 2>&1 &
echo $! > logs/ollama.pid

# Backend
nohup uvicorn app.api:app --host 0.0.0.0 --port 8032 > logs/backend.log 2>&1 &
echo $! > logs/backend.pid

# Frontend
cd frontend
nohup npm run dev > ../logs/frontend.log 2>&1 &
echo $! > ../logs/frontend.pid
cd ..

echo "✅ Đã restart xong. Kiểm tra:"
ps aux | grep -E "uvicorn|vite|ollama" | grep -v grep
```

---

## 9. Cấu hình Nginx (cần quyền root)

> **Phần này gửi cho Admin chạy**

```bash
# Tạo config Nginx
cat > /etc/nginx/sites-available/chatailuat.hcm.it.com << 'EOF'
server {
    listen 80;
    server_name chatailuat.hcm.it.com;

    location / {
        proxy_pass http://127.0.0.1:3032;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }
}
EOF

# Kích hoạt site
ln -sf /etc/nginx/sites-available/chatailuat.hcm.it.com /etc/nginx/sites-enabled/

# Test & reload
nginx -t && systemctl reload nginx

# Cài SSL
certbot --nginx -d chatailuat.hcm.it.com
```

---

## 10. File cấu hình quan trọng

| File | Mô tả |
|------|--------|
| `.env` | API keys (Gemini, ChromaDB, Neo4j) |
| `config/settings.yaml` | Cấu hình models, retrieval, agentic |
| `docker-compose.neo4j.yml` | Neo4j Docker config |
| `config/neo4j_browser_style.grass` | Neo4j Browser color styling |
| `frontend/vite.config.js` | Port frontend, proxy, allowedHosts |
| `outputs/traces/` | Lịch sử trace các câu hỏi |
| `logs/` | Log backend & frontend |

---

## 11. Cấu trúc thư mục scripts/

```
scripts/
├── pipeline/          # Workflow chính (step1→step5, xem WORKFLOW.md)
│   ├── step1_extract_metadata.py
│   ├── step2_pdf_to_json.py
│   ├── step3_create_batch.py
│   ├── step3a_prepare_batch.py
│   ├── step3b_submit_batch.py
│   ├── step4_download_parse.py
│   └── step5_load_neo4j.py
├── tools/             # Script hỗ trợ
│   ├── backup_neo4j.py
│   ├── build_pdf_page_index.py
│   ├── convert_docx_to_json.py
│   ├── import_to_neo4j.py
│   ├── load_batch_to_neo4j.py
│   ├── load_existing_graph.py
│   ├── parse_pdfs_with_landingai.py
│   ├── process_uploads.py
│   ├── reparse_all_docx.py
│   ├── semantic_search_demo.py
│   ├── verify_pipeline.py
│   └── visualize_graph.py
├── diagnostics/       # Kiểm tra nhanh
│   ├── check_neo4j_stats.py
│   ├── check_neo4j_structure.py
│   └── test_neo4j_structure.py
├── deploy/            # Service & deployment
│   ├── service.sh
│   └── legal-graph.service
└── docx_parser/       # DOCX parser module
    ├── parser.py
    ├── extractors.py
    ├── patterns.py
    └── README.md
```

---

## 12. Systemd Service (tùy chọn)

Nếu muốn backend tự khởi động khi server reboot, gửi admin chạy:

```bash
# Copy service file
sudo cp /home/anhcuong/legal-graph/scripts/deploy/legal-graph.service /etc/systemd/system/

# Enable & start
sudo systemctl daemon-reload
sudo systemctl enable legal-graph
sudo systemctl start legal-graph

# Kiểm tra
sudo systemctl status legal-graph
```

---

## Troubleshooting

| Lỗi | Nguyên nhân | Cách sửa |
|-----|-------------|----------|
| `EADDRINUSE :8032` | Port đang bị chiếm | `kill $(lsof -t -i:8032)` |
| `EADDRINUSE :3032` | Port đang bị chiếm | `kill $(lsof -t -i:3032)` |
| `Blocked request host` | Domain chưa có trong allowedHosts | Thêm vào `frontend/vite.config.js` → `server.allowedHosts` |
| `ModuleNotFoundError` | Chưa kích hoạt virtualenv | `source legal-graph/bin/activate` |
| `502 Bad Gateway` | Backend chưa chạy | Kiểm tra `ps aux \| grep uvicorn` |
| `Neo4j connection refused` | Docker chưa chạy | `docker compose -f docker-compose.neo4j.yml up -d` |
| `Neo4j bolt handshake error` | Driver version không tương thích | Dùng `neo4j>=5.25,<6` (không dùng 6.x) |
| `ServiceUnavailable` | Neo4j đang khởi động | Đợi 30s, kiểm tra `curl localhost:7474` |

---

## Lưu ý quan trọng (hay bị sai/nhầm)

1. **Quên activate virtualenv** — Chạy `uvicorn` hay `python scripts/...` mà không `source legal-graph/bin/activate` trước → `ModuleNotFoundError`. Luôn activate trước mọi lệnh Python.

2. **Port mismatch** — `run_chat.py` đã fix về port 8032. Nếu dùng `uvicorn` trực tiếp, nhớ thêm `--port 8032`.

3. **Domain chưa thêm trong allowedHosts** — Khi thêm domain mới, phải sửa `frontend/vite.config.js` → `server.allowedHosts`, nếu không Vite sẽ block request với lỗi "This host is not allowed".

4. **Frontend chạy nhưng trả 502** — Backend (`port 8032`) chưa chạy hoặc bị crash. Kiểm tra: `curl http://localhost:8032/api/health`. Xem log: `tail -f logs/backend.log`.

5. **Cấu hình GCP credentials** — File `config/application_default_credentials.json` cần có mặt để Vertex AI batch API hoạt động. Đặt biến: `export GOOGLE_APPLICATION_CREDENTIALS=config/application_default_credentials.json`.

6. **Pipeline script paths đã thay đổi** — Các script pipeline giờ nằm trong `scripts/pipeline/`. Ví dụ: `python scripts/pipeline/step1_extract_metadata.py` (không phải `scripts/step1_...`).

7. **Nginx SSL** — Sau khi cấu hình domain mới trong Nginx, phải chạy `certbot --nginx -d <domain>` để cài SSL, nếu không chỉ có HTTP.

8. **Neo4j Docker Local** — Dùng Neo4j Docker local (không phải AuraDB cloud). Quản lý bằng `docker compose`. Xem mục Neo4j bên dưới.
