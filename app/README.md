# Legal Chat Interface

## Cấu trúc

```
app/                    # Backend FastAPI
├── __init__.py
├── api.py             # API endpoints + SSE streaming
└── database.py        # SQLite cho chat history

frontend/              # Frontend React + Vite
├── package.json
├── vite.config.js
├── tailwind.config.js
├── index.html
└── src/
    ├── main.jsx
    ├── App.jsx
    ├── api.js         # API client functions
    ├── index.css      # Tailwind + custom styles
    └── components/
        ├── Sidebar.jsx        # Danh sách conversations
        ├── ChatArea.jsx       # Main chat area
        ├── MessageBubble.jsx  # Message với citations, thinking
        └── ReasoningSteps.jsx # Hiển thị từng bước reasoning
```

## Cách chạy

### Windows
```bash
# Cách 1: Dùng script
start_chat.bat

# Cách 2: Chạy thủ công
# Terminal 1 - Backend
python -m uvicorn app.api:app --host 0.0.0.0 --port 8030

# Terminal 2 - Frontend
cd frontend
npm install  # Lần đầu
npm run dev
```

### Mac/Linux
```bash
chmod +x start_chat.sh
./start_chat.sh
```

## URLs

- **Frontend**: http://localhost:3030
- **Backend API**: http://localhost:8030
- **API Docs**: http://localhost:8030/docs

## Tính năng

1. **Chat Interface** giống ChatGPT
   - Giao diện trắng, sạch sẽ
   - Sidebar với danh sách conversations
   - New Chat, Clear All

2. **Mode Selector** (Local/Hybrid/Global)
   - Local: Tìm kiếm entity-focused
   - Hybrid: Kết hợp (default)
   - Global: Tìm kiếm relationship-focused

3. **Reasoning Steps Display**
   - Hiển thị từng bước khi đang xử lý
   - Icons và progress indicators
   - Duration cho mỗi step

4. **Thinking Section**
   - Hiển thị quá trình suy luận của model
   - Expandable/collapsible

5. **Citations**
   - Hiển thị trích dẫn điều luật
   - Có article number, title, law name

6. **History**
   - Lưu vào SQLite (`data/chat_history.db`)
   - Persist qua sessions
   - Delete individual hoặc clear all

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/conversations` | List all conversations |
| POST | `/api/conversations` | Create new conversation |
| GET | `/api/conversations/{id}` | Get conversation |
| PUT | `/api/conversations/{id}` | Update conversation |
| DELETE | `/api/conversations/{id}` | Delete conversation |
| DELETE | `/api/conversations` | Clear all conversations |
| GET | `/api/conversations/{id}/messages` | Get messages |
| POST | `/api/query/stream` | Query with SSE streaming |
| POST | `/api/query` | Query synchronous |

## SSE Events

Khi gọi `/api/query/stream`, server sẽ gửi các events:

```
event: conversation    # Conversation mới được tạo
event: user_message    # User message đã lưu
event: step            # Reasoning step update
event: thinking        # Model thinking content
event: result          # Final answer
event: error           # Error occurred
event: done            # Stream complete
```

## Database Schema

### conversations
| Column | Type | Description |
|--------|------|-------------|
| id | TEXT | Primary key (UUID) |
| title | TEXT | Conversation title |
| strategy | TEXT | local/hybrid/global |
| created_at | TEXT | ISO datetime |
| updated_at | TEXT | ISO datetime |

### messages
| Column | Type | Description |
|--------|------|-------------|
| id | TEXT | Primary key (UUID) |
| conversation_id | TEXT | Foreign key |
| role | TEXT | user/assistant |
| content | TEXT | Message content |
| thinking | TEXT | Model thinking |
| citations | TEXT | JSON array |
| reasoning_steps | TEXT | JSON array |
| confidence | REAL | 0.0-1.0 |
| metadata | TEXT | JSON object |
| created_at | TEXT | ISO datetime |
