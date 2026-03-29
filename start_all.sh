#!/bin/bash
# start_all.sh - Starts both the BlueWhale frontend and backend

echo "======================================"
echo "🐋 Starting BlueWhale Security..."
echo "======================================"

# Setup traps to kill spawned processes when this script exits
trap 'kill 0' EXIT

# Start backend
echo "🚀 Starting backend (FastAPI)..."
cd backend || exit 1
if command -v uv &> /dev/null; then
    uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
else
    python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
fi
cd ..

# Start frontend
echo "🌐 Starting frontend (Next.js/Bun)..."
cd bluewhale-ui || exit 1
bun run dev &
cd ..

echo "======================================"
echo "✅ Backend running on http://localhost:8000"
echo "✅ Frontend running on http://localhost:3000"
echo "Press Ctrl+C to stop both applications."
echo "======================================"

# Wait for all background jobs to finish
wait
