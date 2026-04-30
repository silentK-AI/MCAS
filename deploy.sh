#!/bin/bash
# =============================================================
#  MME 中学数学评估系统 — 腾讯云 OpenCloudOS 一键部署脚本
#  用法: bash deploy.sh
# =============================================================

set -e

APP_NAME="mme"
APP_DIR="/opt/mme"
APP_USER="mme"
PYTHON_BIN="python3"
VENV_DIR="$APP_DIR/.venv"
REPO_URL="https://github.com/silentK-AI/MCAS.git"
PORT=5001

echo "========================================="
echo "  MME 部署脚本 — OpenCloudOS / CentOS 8+"
echo "========================================="

# ---------- 1. 系统依赖 ----------
echo "[1/7] 安装系统依赖..."
dnf install -y python3 python3-pip python3-devel git nginx || \
yum install -y python3 python3-pip python3-devel git nginx

# ---------- 2. 创建应用用户 ----------
echo "[2/7] 创建应用用户..."
if ! id "$APP_USER" &>/dev/null; then
    useradd -r -m -d "$APP_DIR" -s /bin/bash "$APP_USER"
    echo "  → 用户 $APP_USER 已创建"
else
    echo "  → 用户 $APP_USER 已存在"
fi

# ---------- 3. 拉取代码 ----------
echo "[3/7] 拉取代码..."
if [ -d "$APP_DIR/.git" ]; then
    cd "$APP_DIR"
    sudo -u "$APP_USER" git pull origin main || sudo -u "$APP_USER" git pull origin master
else
    rm -rf "$APP_DIR"
    git clone "$REPO_URL" "$APP_DIR"
    chown -R "$APP_USER":"$APP_USER" "$APP_DIR"
fi
cd "$APP_DIR"

# ---------- 4. Python 虚拟环境 ----------
echo "[4/7] 配置 Python 虚拟环境..."
if [ ! -d "$VENV_DIR" ]; then
    sudo -u "$APP_USER" $PYTHON_BIN -m venv "$VENV_DIR"
fi
sudo -u "$APP_USER" "$VENV_DIR/bin/pip" install --upgrade pip
sudo -u "$APP_USER" "$VENV_DIR/bin/pip" install -r requirements.txt
sudo -u "$APP_USER" "$VENV_DIR/bin/pip" install gunicorn

# ---------- 5. 构建题库 ----------
echo "[5/7] 构建题库..."
sudo -u "$APP_USER" "$VENV_DIR/bin/python" build_question_bank_from_csv.py
mkdir -p "$APP_DIR/output"
chown -R "$APP_USER":"$APP_USER" "$APP_DIR/output"

# ---------- 6. Systemd 服务 ----------
echo "[6/7] 配置 systemd 服务..."
cat > /etc/systemd/system/mme.service <<EOF
[Unit]
Description=MME Math Assessment System
After=network.target

[Service]
Type=notify
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$APP_DIR
Environment="PATH=$VENV_DIR/bin:/usr/local/bin:/usr/bin"
Environment="MME_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
ExecStart=$VENV_DIR/bin/gunicorn \
    --workers 4 \
    --bind 127.0.0.1:$PORT \
    --timeout 120 \
    --access-logfile $APP_DIR/output/access.log \
    --error-logfile $APP_DIR/output/error.log \
    "mme:create_app()"
ExecReload=/bin/kill -s HUP \$MAINPID
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable mme
systemctl restart mme
echo "  → mme.service 已启动"

# ---------- 7. Nginx 反向代理 ----------
echo "[7/7] 配置 Nginx..."
cat > /etc/nginx/conf.d/mme.conf <<'NGINX'
server {
    listen 80;
    server_name _;   # ← 替换为你的域名或公网 IP

    client_max_body_size 10M;

    location / {
        proxy_pass http://127.0.0.1:5001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 30s;
        proxy_read_timeout 120s;
    }

    location /static/ {
        alias /opt/mme/static/;
        expires 7d;
        access_log off;
    }
}
NGINX

nginx -t && systemctl enable nginx && systemctl restart nginx
echo "  → Nginx 已配置"

echo ""
echo "========================================="
echo "  ✅ 部署完成！"
echo "  访问: http://<你的公网IP>"
echo "  服务状态: systemctl status mme"
echo "  查看日志: journalctl -u mme -f"
echo "========================================="
