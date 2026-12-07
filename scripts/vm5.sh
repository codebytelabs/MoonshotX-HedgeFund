#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
#  MoonshotX  —  VM5 Remote Control
#  Usage:  ./scripts/vm5.sh <command>
#
#  VM5: root@212.147.232.52
# ─────────────────────────────────────────────────────────────

set -euo pipefail

VM_IP="212.147.232.52"
VM_USER="root"
SSH_KEY="/Users/vishnuvardhanmedara/ssh-key-2026-01-31.key"
BOT_DIR="/root/MoonshotX"
SERVICE_BOT="moonshotx-backend.service"
SERVICE_BOT_ACCOUNT3="moonshotx-backend-account3.service"
SERVICE_FRONT="moonshotx-frontend.service"
API_PORT="8001"
API_PORT_ACCOUNT3="8003"
FRONTEND_PORT="3000"
NGINX_PORT="8889"
NGINX_PORT_ACCOUNT3="8891"

SSH_CMD="ssh -i $SSH_KEY -o StrictHostKeyChecking=no $VM_USER@$VM_IP"

red()    { printf "\033[0;31m%s\033[0m\n" "$*"; }
green()  { printf "\033[0;32m%s\033[0m\n" "$*"; }
cyan()   { printf "\033[0;36m%s\033[0m\n" "$*"; }
bold()   { printf "\033[1m%s\033[0m\n" "$*"; }

remote() { $SSH_CMD "$@"; }

cmd_status() {
  bold "═══ MoonshotX VM5 Status ═══"
  $SSH_CMD 'bash -s' <<REMOTE_EOF
echo "── Services ──"
printf "  Backend (account2): "; systemctl is-active moonshotx-backend.service 2>/dev/null || echo "not found"
printf "  Backend (account3): "; systemctl is-active moonshotx-backend-account3.service 2>/dev/null || echo "not found"
printf "  Frontend:           "; systemctl is-active moonshotx-frontend.service 2>/dev/null || echo "not found"
printf "  Nginx:              "; systemctl is-active nginx 2>/dev/null || echo "not found"
printf "  MongoDB:            "; systemctl is-active mongod 2>/dev/null || systemctl is-active mongodb 2>/dev/null || echo "not found"
echo ""
echo "── Ports ──"
ss -tlnp 2>/dev/null | grep -E ':(8001|8003|3000|8889|8891|27017) ' | awk '{print "  " \$4}' || echo "  (none)"
REMOTE_EOF
  echo ""
  echo "── API health ──"
  curl -s --max-time 8 "http://${VM_IP}:${NGINX_PORT}/api/" || echo "  account2 (:${NGINX_PORT}): unreachable"
  echo ""
  curl -s --max-time 8 "http://${VM_IP}:${NGINX_PORT}/api-account3/" || echo "  account3 path: unreachable"
}

cmd_start() {
  bold "Starting MoonshotX on VM5..."
  remote "
    systemctl start mongod 2>/dev/null || systemctl start mongodb 2>/dev/null || true
    systemctl start moonshotx-backend.service
    systemctl start moonshotx-backend-account3.service
    systemctl start moonshotx-frontend.service
    systemctl start nginx
    sleep 3
    printf 'Backend account2: '; systemctl is-active moonshotx-backend.service
    printf 'Backend account3: '; systemctl is-active moonshotx-backend-account3.service
    printf 'Frontend:         '; systemctl is-active moonshotx-frontend.service
    printf 'Nginx:            '; systemctl is-active nginx
  "
  green "✅ Started"
}

cmd_stop() {
  bold "Stopping MoonshotX on VM5..."
  remote "
    systemctl stop moonshotx-backend.service || true
    systemctl stop moonshotx-backend-account3.service || true
    systemctl stop moonshotx-frontend.service || true
  "
  green "✅ Stopped (nginx/mongo still running)"
}

cmd_restart() {
  bold "Restarting MoonshotX on VM5..."
  remote "
    systemctl restart moonshotx-backend.service
    systemctl restart moonshotx-backend-account3.service
    systemctl restart moonshotx-frontend.service
    systemctl restart nginx
  "
  green "✅ Restarted"
}

cmd_health() {
  bold "MoonshotX VM5 health"
  echo ""
  cyan "account2 (port $NGINX_PORT)"
  curl -s --max-time 8 "http://${VM_IP}:${NGINX_PORT}/api/system/status" | python3 -m json.tool 2>/dev/null || echo "unreachable"
  curl -s --max-time 8 "http://${VM_IP}:${NGINX_PORT}/api/account" | python3 -m json.tool 2>/dev/null | head -25 || true
  echo ""
  cyan "account3 (/api-account3)"
  curl -s --max-time 8 "http://${VM_IP}:${NGINX_PORT}/api-account3/system/status" | python3 -m json.tool 2>/dev/null || echo "unreachable"
  curl -s --max-time 8 "http://${VM_IP}:${NGINX_PORT}/api-account3/account" | python3 -m json.tool 2>/dev/null | head -25 || true
}

cmd_logs() {
  bold "Tailing backend logs (Ctrl+C to exit)..."
  $SSH_CMD "tail -f /tmp/moonshotx_backend.log /tmp/moonshotx_backend_account3.log"
}

cmd_errors() {
  bold "Last 80 backend log lines:"
  remote "tail -80 /tmp/moonshotx_backend.log /tmp/moonshotx_backend_account3.log 2>/dev/null || echo 'No log'"
}

cmd_sync_env() {
  bold "Syncing local .env → VM5 dual-account configs..."
  SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
  REPO_ROOT="$(dirname "$SCRIPT_DIR")"
  LOCAL_ENV="$REPO_ROOT/.env"
  if [ ! -f "$LOCAL_ENV" ]; then
    red "Missing $LOCAL_ENV"
    exit 1
  fi

  # Build account2 + account3 env locally then scp
  python3 - <<PY
from pathlib import Path
src = Path("$LOCAL_ENV").read_text()
vals = {}
for line in src.splitlines():
    s = line.strip()
    if not s or s.startswith("#") or "=" not in s:
        continue
    k, v = s.split("=", 1)
    vals[k] = v

host = "http://$VM_IP"
cors = f"{host}:8889,{host}:8891,http://localhost:3000"

def write(path, overrides):
    out = []
    for line in src.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            out.append(line)
            continue
        k = s.split("=", 1)[0]
        if k in overrides:
            continue
        out.append(line)
    for k, v in overrides.items():
        out.append(f"{k}={v}")
    Path(path).write_text("\\n".join(out) + "\\n")

acc2_key = vals.get("ALPACA_ACCOUNT2_API_KEY") or vals.get("ALPACA_API_KEY")
acc2_sec = vals.get("ALPACA_ACCOUNT2_SECRET_KEY") or vals.get("ALPACA_SECRET_KEY")
acc3_key = vals.get("ALPACA_ACCOUNT3_API_KEY")
acc3_sec = vals.get("ALPACA_ACCOUNT3_SECRET_KEY")
if not all([acc2_key, acc2_sec, acc3_key, acc3_sec]):
    raise SystemExit("Missing Alpaca account2/account3 keys in .env")

write("/tmp/moonshotx_env_account2", {
    "MONGO_URL": "mongodb://127.0.0.1:27017",
    "DB_NAME": "moonshotx",
    "ACCOUNT_LABEL": "account2",
    "ALPACA_API_KEY": acc2_key,
    "ALPACA_SECRET_KEY": acc2_sec,
    "ALPACA_BASE_URL": vals.get("ALPACA_BASE_URL", "https://paper-api.alpaca.markets"),
    "BRAIN_MODE": "leader",
    "SHARED_DB_NAME": "moonshotx_shared",
    "CORS_ORIGINS": cors,
    "FUND_MODE": "true",
    "DISABLE_INTRADAY": "true",
    "FUND_AUTONOMY": "true",
    "REBALANCE_APPROVAL_REQUIRED": "false",
    "ENABLE_SWING_BOOK": "true",
    "SWING_MAX_PORTFOLIO_PCT": "0.95",
    "SWING_REBALANCE_DAYS": "7",
    "FUND_REBALANCE_DAYS": "30",
    "FUND_DRIFT_BAND": "0.25",
    "DISCOVERY_ENABLED": "false",
})
write("/tmp/moonshotx_env_account3", {
    "MONGO_URL": "mongodb://127.0.0.1:27017",
    "DB_NAME": "moonshotx_account3",
    "ACCOUNT_LABEL": "account3",
    "ALPACA_API_KEY": acc3_key,
    "ALPACA_SECRET_KEY": acc3_sec,
    "ALPACA_BASE_URL": vals.get("ALPACA_BASE_URL", "https://paper-api.alpaca.markets"),
    "BRAIN_MODE": "consumer",
    "SHARED_DB_NAME": "moonshotx_shared",
    "CORS_ORIGINS": cors,
    "FUND_MODE": "true",
    "DISABLE_INTRADAY": "true",
    "FUND_AUTONOMY": "true",
    "REBALANCE_APPROVAL_REQUIRED": "false",
    "ENABLE_SWING_BOOK": "true",
    "SWING_MAX_PORTFOLIO_PCT": "0.95",
    "SWING_REBALANCE_DAYS": "7",
    "FUND_REBALANCE_DAYS": "30",
    "FUND_DRIFT_BAND": "0.25",
    "DISCOVERY_ENABLED": "false",
})
print("Wrote /tmp/moonshotx_env_account2 and account3")
PY

  remote "mkdir -p $BOT_DIR/backend"
  scp -i "$SSH_KEY" -o StrictHostKeyChecking=no /tmp/moonshotx_env_account2 "$VM_USER@$VM_IP:$BOT_DIR/backend/.env"
  scp -i "$SSH_KEY" -o StrictHostKeyChecking=no /tmp/moonshotx_env_account3 "$VM_USER@$VM_IP:$BOT_DIR/backend/.env.account3"
  remote "chmod 600 $BOT_DIR/backend/.env $BOT_DIR/backend/.env.account3"
  rm -f /tmp/moonshotx_env_account2 /tmp/moonshotx_env_account3
  green "✅ Env synced (leader=account2, consumer=account3)"
}

cmd_setup_services() {
  bold "Writing systemd services on VM5..."
  $SSH_CMD 'bash -s' <<REMOTE_EOF
cat > /etc/systemd/system/moonshotx-backend.service << 'EOF'
[Unit]
Description=MoonshotX Backend (Alpaca account2 leader)
After=network.target mongod.service mongodb.service

[Service]
Type=simple
User=root
WorkingDirectory=/root/MoonshotX/backend
EnvironmentFile=/root/MoonshotX/backend/.env
ExecStart=/root/MoonshotX/backend/venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8001 --workers 1
Restart=always
RestartSec=10
StandardOutput=append:/tmp/moonshotx_backend.log
StandardError=append:/tmp/moonshotx_backend.log

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/moonshotx-backend-account3.service << 'EOF'
[Unit]
Description=MoonshotX Backend (Alpaca account3 consumer)
After=network.target mongod.service mongodb.service

[Service]
Type=simple
User=root
WorkingDirectory=/root/MoonshotX/backend
EnvironmentFile=/root/MoonshotX/backend/.env.account3
ExecStart=/root/MoonshotX/backend/venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8003 --workers 1
Restart=always
RestartSec=10
StandardOutput=append:/tmp/moonshotx_backend_account3.log
StandardError=append:/tmp/moonshotx_backend_account3.log

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/moonshotx-frontend.service << 'EOF'
[Unit]
Description=MoonshotX Frontend
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/MoonshotX/frontend
Environment=NODE_ENV=production
Environment=PORT=3000
ExecStart=/usr/bin/npx --yes serve -s build -l 3000
Restart=always
RestartSec=10
StandardOutput=append:/tmp/moonshotx_frontend.log
StandardError=append:/tmp/moonshotx_frontend.log

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable moonshotx-backend.service moonshotx-backend-account3.service moonshotx-frontend.service
echo "Service files written + enabled."
REMOTE_EOF
  green "✅ Systemd services configured on VM5"
}

cmd_setup_nginx() {
  bold "Configuring nginx on VM5..."
  $SSH_CMD 'bash -s' <<REMOTE_EOF
cat > /etc/nginx/sites-available/moonshotx << 'EOF'
server {
    listen 8889;

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host \$host;
        proxy_cache_bypass \$http_upgrade;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
    }

    location /api-account3/ {
        rewrite ^/api-account3/(.*) /api/\$1 break;
        proxy_pass http://127.0.0.1:8003;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
    }

    location /ws {
        proxy_pass http://127.0.0.1:8001/ws;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host \$host;
    }

    location /ws-account3 {
        proxy_pass http://127.0.0.1:8003/ws;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host \$host;
    }
}

server {
    listen 8891;

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host \$host;
        proxy_cache_bypass \$http_upgrade;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8003;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
    }

    location /ws {
        proxy_pass http://127.0.0.1:8003/ws;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host \$host;
    }
}
EOF

rm -f /etc/nginx/sites-enabled/default
ln -sf /etc/nginx/sites-available/moonshotx /etc/nginx/sites-enabled/moonshotx
nginx -t && systemctl restart nginx
echo "Nginx configured."
REMOTE_EOF
  green "✅ Nginx configured on VM5 (:8889)"
}

cmd_bootstrap() {
  bold "Bootstrapping packages on VM5 (apt + docker mongo + node)..."
  $SSH_CMD 'bash -s' <<'REMOTE_EOF'
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y nginx curl gnupg ca-certificates software-properties-common \
  build-essential python3-venv python3-pip python3-dev git ufw docker.io

# Node 20
if ! command -v node >/dev/null 2>&1 || [ "$(node -v | cut -d. -f1 | tr -d v)" -lt 18 ]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y nodejs
fi

systemctl enable --now docker
systemctl enable --now nginx

# Native mongod fails on kernel >=6.19 — use Docker mongo:8.0.4 on host network
systemctl disable --now mongod 2>/dev/null || true
docker rm -f moonshot-mongo 2>/dev/null || true
mkdir -p /root/mongo-data
docker pull mongo:8.0.4
docker run -d --name moonshot-mongo --restart unless-stopped \
  --network host \
  -v /root/mongo-data:/data/db \
  -e GLIBC_TUNABLES=glibc.pthread.rseq=1 \
  mongo:8.0.4 --bind_ip 127.0.0.1 --port 27017

cat > /etc/systemd/system/moonshotx-mongo.service << 'EOF'
[Unit]
Description=MoonshotX MongoDB (Docker)
Requires=docker.service
After=docker.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/docker start moonshot-mongo
ExecStop=/usr/bin/docker stop moonshot-mongo
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable moonshotx-mongo.service

# Firewall
ufw allow 22/tcp || true
ufw allow 8889/tcp || true
ufw allow 8891/tcp || true
ufw --force enable || true

mkdir -p /root/MoonshotX/{backend,frontend,data,logs}
echo "=== versions ==="
python3 --version
node --version
npm --version
nginx -v 2>&1 || true
docker exec moonshot-mongo mongod --version 2>&1 | head -2 || true
systemctl is-active nginx
ss -tlnp | grep -E ':(27017|8889) ' || true
REMOTE_EOF
  green "✅ Bootstrap complete"
}

cmd_deploy() {
  bold "Deploying MoonshotX to VM5..."
  SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
  REPO_ROOT="$(dirname "$SCRIPT_DIR")"

  cyan "1/5  Syncing code..."
  remote "mkdir -p $BOT_DIR"
  rsync -avz --delete \
    --exclude '.git' --exclude 'node_modules' --exclude 'venv' --exclude 'backend/venv' \
    --exclude '.env' --exclude '.env.*' --exclude '__pycache__' --exclude 'graphify-out' \
    --exclude 'backend/graphify-out' --exclude '*.pyc' --exclude '.DS_Store' \
    -e "ssh -i $SSH_KEY -o StrictHostKeyChecking=no" \
    "$REPO_ROOT/" "$VM_USER@$VM_IP:$BOT_DIR/"

  cyan "2/5  Sync env..."
  cmd_sync_env

  cyan "3/5  Python venv + deps..."
  remote "
    cd $BOT_DIR/backend
    python3 -m venv venv
    source venv/bin/activate
    pip install -U pip wheel setuptools
    pip install -r requirements.txt 2>&1 | tail -20
  "

  cyan "4/5  Frontend build..."
  remote "
    cat > $BOT_DIR/frontend/.env.production << 'FEEOF'
REACT_APP_API_ACCOUNT2=
REACT_APP_API_ACCOUNT3=
FEEOF
    cd $BOT_DIR/frontend
    npm install --legacy-peer-deps 2>&1 | tail -5
    npm run build 2>&1 | tail -15
  "

  cyan "5/5  Services + nginx + restart..."
  cmd_setup_services
  cmd_setup_nginx
  remote "
    systemctl daemon-reload
    systemctl restart moonshotx-backend.service
    systemctl restart moonshotx-backend-account3.service
    systemctl restart moonshotx-frontend.service
    systemctl restart nginx
    sleep 4
    systemctl is-active moonshotx-backend.service
    systemctl is-active moonshotx-backend-account3.service
    systemctl is-active moonshotx-frontend.service
    systemctl is-active nginx
  "
  green "✅ Deployed to VM5"
  cmd_health
}

case "${1:-}" in
  status)         cmd_status ;;
  start)          cmd_start ;;
  stop)           cmd_stop ;;
  restart)        cmd_restart ;;
  logs)           cmd_logs ;;
  errors)         cmd_errors ;;
  deploy)         cmd_deploy ;;
  sync-env)       cmd_sync_env ;;
  setup-services) cmd_setup_services ;;
  setup-nginx)    cmd_setup_nginx ;;
  bootstrap)      cmd_bootstrap ;;
  health)         cmd_health ;;
  *)
    bold "MoonshotX VM5 Remote Control"
    echo "Usage: $0 <bootstrap|deploy|status|health|start|stop|restart|logs|errors|sync-env>"
    ;;
esac
