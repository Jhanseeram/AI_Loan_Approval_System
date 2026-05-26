#!/usr/bin/env bash
# Start / stop the full Visa Case Study stack.
#
#   ./run.sh start    # start all 6 services (default)
#   ./run.sh stop     # stop everything
#   ./run.sh status   # health-check all ports
#   ./run.sh logs     # tail all logs

set -euo pipefail
cd "$(dirname "$0")"

PY=".venv/bin/python"
SL=".venv/bin/streamlit"
LOG_DIR="/tmp/visa_case_study"
PID_DIR="$LOG_DIR/pids"
mkdir -p "$LOG_DIR" "$PID_DIR"

# name | command | port
SERVICES=(
  "profile_agent    | $PY agents/applicant_profile_agent.py     | 8001"
  "risk_agent       | $PY agents/financial_risk_agaent.py       | 8002"
  "decision_agent   | $PY agents/loan_decision_agent.py         | 8003"
  "compliance_agent | $PY agents/compliance_action_agent.py     | 8004"
  "microservice     | $PY microservice/api.py                   | 8000"
  "streamlit_ui     | $SL run ui/app.py --server.port 8501 --server.headless true --server.address 0.0.0.0 | 8501"
)

start_one() {
  local name="$1" cmd="$2" port="$3"
  if [[ -f "$PID_DIR/$name.pid" ]] && kill -0 "$(cat "$PID_DIR/$name.pid")" 2>/dev/null; then
    echo "  $name already running (pid $(cat "$PID_DIR/$name.pid")), skipping"
    return
  fi
  nohup bash -c "$cmd" > "$LOG_DIR/$name.log" 2>&1 &
  echo $! > "$PID_DIR/$name.pid"
  echo "  $name started (pid $!) -> log: $LOG_DIR/$name.log, port: $port"
}

wait_for_port() {
  local port="$1" tries=30
  while (( tries-- > 0 )); do
    curl -sf -m 1 "http://localhost:$port/health" >/dev/null 2>&1 && return 0
    sleep 0.5
  done
  return 1
}

cmd_start() {
  echo ">> Starting agents..."
  for svc in "${SERVICES[@]:0:4}"; do
    IFS='|' read -r name cmd port <<<"$svc"
    start_one "$(echo "$name" | xargs)" "$(echo "$cmd" | xargs)" "$(echo "$port" | xargs)"
  done
  echo ">> Waiting for agents to be healthy..."
  for port in 8001 8002 8003 8004; do
    wait_for_port "$port" && echo "  port $port OK" || echo "  port $port FAILED"
  done
  echo ">> Starting microservice + UI..."
  for svc in "${SERVICES[@]:4:2}"; do
    IFS='|' read -r name cmd port <<<"$svc"
    start_one "$(echo "$name" | xargs)" "$(echo "$cmd" | xargs)" "$(echo "$port" | xargs)"
  done
  sleep 3
  echo
  echo "All services launched. UI: http://localhost:8501"
  echo "Microservice API: http://localhost:8000/docs"
}

cmd_stop() {
  echo ">> Stopping all services..."
  for svc in "${SERVICES[@]}"; do
    IFS='|' read -r name _ _ <<<"$svc"
    name="$(echo "$name" | xargs)"
    if [[ -f "$PID_DIR/$name.pid" ]]; then
      pid="$(cat "$PID_DIR/$name.pid")"
      if kill -0 "$pid" 2>/dev/null; then
        kill "$pid" && echo "  $name (pid $pid) stopped"
      fi
      rm -f "$PID_DIR/$name.pid"
    fi
  done
  # Belt-and-braces: kill any uvicorn/streamlit listening on our ports
  for port in 8000 8001 8002 8003 8004 8501; do
    pid="$(ss -tlnp 2>/dev/null | awk -v p=":$port" '$4 ~ p {print $NF}' | sed 's/.*pid=\([0-9]*\).*/\1/' | head -1)"
    [[ -n "${pid:-}" ]] && kill "$pid" 2>/dev/null && echo "  killed leftover pid $pid on port $port" || true
  done
}

cmd_status() {
  for svc in "${SERVICES[@]}"; do
    IFS='|' read -r name _ port <<<"$svc"
    name="$(echo "$name" | xargs)"
    port="$(echo "$port" | xargs)"
    if [[ "$port" == "8501" ]]; then
      url="http://localhost:$port/_stcore/health"
    else
      url="http://localhost:$port/health"
    fi
    if curl -sf -m 2 "$url" >/dev/null 2>&1; then
      printf "  %-18s UP   (port %s)\n" "$name" "$port"
    else
      printf "  %-18s DOWN (port %s)\n" "$name" "$port"
    fi
  done
}

cmd_logs() {
  tail -F "$LOG_DIR"/*.log
}

case "${1:-start}" in
  start)  cmd_start ;;
  stop)   cmd_stop ;;
  status) cmd_status ;;
  logs)   cmd_logs ;;
  restart) cmd_stop; sleep 2; cmd_start ;;
  *) echo "Usage: $0 {start|stop|status|logs|restart}"; exit 1 ;;
esac
