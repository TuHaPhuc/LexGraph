#!/bin/bash
# Legal Graph Backend Service Manager
# ====================================
# Usage:
#   ./scripts/service.sh start   - Start backend
#   ./scripts/service.sh stop    - Stop backend
#   ./scripts/service.sh restart - Restart backend
#   ./scripts/service.sh status  - Check status
#   ./scripts/service.sh logs    - View logs

PROJECT_DIR="/home/tuphuc/legal-graph"
LOG_FILE="$PROJECT_DIR/logs/backend.log"
PID_FILE="$PROJECT_DIR/logs/backend.pid"
FRONTEND_LOG="$PROJECT_DIR/logs/frontend.log"
FRONTEND_PID="$PROJECT_DIR/logs/frontend.pid"

# Create logs directory if not exists
mkdir -p "$PROJECT_DIR/logs"

start() {
    if [ -f "$PID_FILE" ] && kill -0 $(cat "$PID_FILE") 2>/dev/null; then
        echo "⚠️  Backend already running (PID: $(cat $PID_FILE))"
        return 1
    fi
    
    echo "🚀 Starting Legal Graph Backend..."
    cd "$PROJECT_DIR"
    
    # Try to find and activate conda environment
    CONDA_SH=""
    if [ -f "/root/anaconda3/etc/profile.d/conda.sh" ]; then
        CONDA_SH="/root/anaconda3/etc/profile.d/conda.sh"
    elif [ -f "$HOME/anaconda3/etc/profile.d/conda.sh" ]; then
        CONDA_SH="$HOME/anaconda3/etc/profile.d/conda.sh"
    elif [ -f "$HOME/miniconda3/etc/profile.d/conda.sh" ]; then
        CONDA_SH="$HOME/miniconda3/etc/profile.d/conda.sh"
    fi
    
    if [ -n "$CONDA_SH" ]; then
        echo "   Using conda: $CONDA_SH"
        nohup bash -c "source $CONDA_SH && conda activate legal-graph && cd $PROJECT_DIR && python run_chat.py --no-browser" > "$LOG_FILE" 2>&1 &
    else
        echo "   Using system python"
        nohup python3 run_chat.py --no-browser > "$LOG_FILE" 2>&1 &
    fi
    
    PID=$!
    echo $PID > "$PID_FILE"
    
    # Wait and check if started
    sleep 3
    if kill -0 $PID 2>/dev/null; then
        echo "✅ Backend started successfully!"
        echo "   PID: $PID"
        echo "   Log: $LOG_FILE"
        echo ""
        echo "📱 Access URLs:"
        echo "   Local:    http://localhost:8030"
        echo "   Network:  http://$(hostname -I | awk '{print $1}'):8030"
    else
        echo "❌ Failed to start backend. Check logs:"
        tail -20 "$LOG_FILE"
        rm -f "$PID_FILE"
        return 1
    fi
}

stop() {
    if [ ! -f "$PID_FILE" ]; then
        echo "⚠️  No PID file found. Trying to kill by name..."
        pkill -f "python run_chat.py" && echo "✅ Stopped" || echo "❌ No process found"
        return
    fi
    
    PID=$(cat "$PID_FILE")
    if kill -0 $PID 2>/dev/null; then
        echo "🛑 Stopping backend (PID: $PID)..."
        kill $PID
        sleep 2
        
        # Force kill if still running
        if kill -0 $PID 2>/dev/null; then
            kill -9 $PID
        fi
        
        rm -f "$PID_FILE"
        echo "✅ Backend stopped"
    else
        echo "⚠️  Process not running"
        rm -f "$PID_FILE"
    fi
}

restart() {
    echo "🔄 Restarting backend..."
    stop
    sleep 2
    start
}

status() {
    if [ -f "$PID_FILE" ] && kill -0 $(cat "$PID_FILE") 2>/dev/null; then
        PID=$(cat "$PID_FILE")
        echo "✅ Backend is RUNNING"
        echo "   PID: $PID"
        echo "   Uptime: $(ps -o etime= -p $PID | xargs)"
        echo ""
        echo "📱 Access URLs:"
        echo "   Local:    http://localhost:8030"
        echo "   Network:  http://$(hostname -I | awk '{print $1}'):8030"
    else
        echo "❌ Backend is NOT running"
        rm -f "$PID_FILE" 2>/dev/null
    fi
}

logs() {
    if [ -f "$LOG_FILE" ]; then
        tail -f "$LOG_FILE"
    else
        echo "❌ No log file found"
    fi
}

# ==================== FRONTEND FUNCTIONS ====================

start_frontend() {
    if [ -f "$FRONTEND_PID" ] && kill -0 $(cat "$FRONTEND_PID") 2>/dev/null; then
        echo "⚠️  Frontend already running (PID: $(cat $FRONTEND_PID))"
        return 1
    fi
    
    echo "🚀 Starting Frontend Dev Server..."
    cd "$PROJECT_DIR/frontend"
    
    nohup npm run dev > "$FRONTEND_LOG" 2>&1 &
    
    PID=$!
    echo $PID > "$FRONTEND_PID"
    
    sleep 3
    if kill -0 $PID 2>/dev/null; then
        echo "✅ Frontend started successfully!"
        echo "   PID: $PID"
        echo "   Log: $FRONTEND_LOG"
        echo ""
        echo "📱 Access URL:"
        echo "   http://$(hostname -I | awk '{print $1}'):3030"
    else
        echo "❌ Failed to start frontend. Check logs:"
        tail -20 "$FRONTEND_LOG"
        rm -f "$FRONTEND_PID"
        return 1
    fi
}

stop_frontend() {
    if [ ! -f "$FRONTEND_PID" ]; then
        echo "⚠️  No frontend PID file. Trying to kill by name..."
        pkill -f "npm run dev" && echo "✅ Stopped" || echo "❌ No process found"
        return
    fi
    
    PID=$(cat "$FRONTEND_PID")
    if kill -0 $PID 2>/dev/null; then
        echo "🛑 Stopping frontend (PID: $PID)..."
        kill $PID
        pkill -f "vite" 2>/dev/null
        sleep 2
        rm -f "$FRONTEND_PID"
        echo "✅ Frontend stopped"
    else
        echo "⚠️  Process not running"
        rm -f "$FRONTEND_PID"
    fi
}

start_all() {
    start
    echo ""
    start_frontend
}

stop_all() {
    stop_frontend
    echo ""
    stop
}

status_all() {
    status
    echo ""
    echo "--- Frontend ---"
    if [ -f "$FRONTEND_PID" ] && kill -0 $(cat "$FRONTEND_PID") 2>/dev/null; then
        echo "✅ Frontend is RUNNING (PID: $(cat $FRONTEND_PID))"
        echo "   URL: http://$(hostname -I | awk '{print $1}'):3030"
    else
        echo "❌ Frontend is NOT running"
    fi
}

case "$1" in
    start)
        start
        ;;
    stop)
        stop
        ;;
    restart)
        restart
        ;;
    status)
        status
        ;;
    logs)
        logs
        ;;
    start-frontend)
        start_frontend
        ;;
    stop-frontend)
        stop_frontend
        ;;
    start-all)
        start_all
        ;;
    stop-all)
        stop_all
        ;;
    status-all)
        status_all
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|status|logs|start-frontend|stop-frontend|start-all|stop-all|status-all}"
        exit 1
        ;;
esac
