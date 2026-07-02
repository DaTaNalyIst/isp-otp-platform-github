# Deployment Guide — ISP OTP Platform

## Prerequisites

| Tool | Minimum Version | Purpose |
|---|---|---|
| Docker | 24.x | Container runtime |
| Docker Compose | 2.20.x | Multi-container orchestration |
| Git | 2.x | Version control |
| make | 3.x | Build automation (optional) |
| certbot / ACM | latest | TLS certificate management |

---

## Initial Server Setup (Ubuntu 22.04 LTS)

```bash
# 1. Update system
sudo apt update && sudo apt upgrade -y

# 2. Install Docker
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker

# 3. Install Docker Compose plugin
sudo apt install -y docker-compose-plugin

# 4. Create deployment user
sudo useradd -m -s /bin/bash deploy
sudo usermod -aG docker deploy

# 5. Configure firewall
sudo ufw allow ssh
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

# 6. Clone repository
sudo mkdir -p /opt/isp-otp-platform
sudo chown deploy:deploy /opt/isp-otp-platform
su - deploy
git clone https://github.com/your-org/isp-otp-platform.git /opt/isp-otp-platform
cd /opt/isp-otp-platform
```

---

## TLS Certificate Setup (Let's Encrypt)

```bash
# Install Certbot
sudo apt install -y certbot

# Obtain certificates (standalone mode, before starting NGINX)
sudo certbot certonly --standalone \
  -d portal.yourdomain.com \
  -d admin.yourdomain.com \
  --email admin@yourdomain.com \
  --agree-tos \
  --no-eff-email

# Create cert directories for NGINX volume
mkdir -p nginx/certs/portal.yourdomain.com
mkdir -p nginx/certs/admin.yourdomain.com

# Copy certificates
sudo cp /etc/letsencrypt/live/portal.yourdomain.com/fullchain.pem nginx/certs/portal.yourdomain.com/
sudo cp /etc/letsencrypt/live/portal.yourdomain.com/privkey.pem nginx/certs/portal.yourdomain.com/
sudo cp /etc/letsencrypt/live/admin.yourdomain.com/fullchain.pem nginx/certs/admin.yourdomain.com/
sudo cp /etc/letsencrypt/live/admin.yourdomain.com/privkey.pem nginx/certs/admin.yourdomain.com/
sudo chown -R deploy:deploy nginx/certs/

# Auto-renewal cron
echo "0 3 * * * certbot renew --quiet && docker compose exec nginx nginx -s reload" | crontab -
```

---

## Environment Configuration

```bash
# Copy and edit environment variables
cp .env.example .env
nano .env

# Generate strong secrets
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(64))"
python3 -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(64))"
python3 -c "import secrets; print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(32))"
python3 -c "import secrets; print('REDIS_PASSWORD=' + secrets.token_urlsafe(32))"
```

---

## First Deployment

```bash
cd /opt/isp-otp-platform

# 1. Build images
docker compose build --no-cache

# 2. Start database and Redis first
docker compose up -d postgres redis

# 3. Wait for health checks
docker compose ps
# Wait until postgres and redis show "healthy"

# 4. Run database migrations
docker compose run --rm migrations

# 5. Seed default roles and admin user
docker compose run --rm api python scripts/migration/seed_roles.py

# 6. Start all remaining services
docker compose up -d

# 7. Verify all services are running
docker compose ps

# 8. Test health endpoint
curl https://portal.yourdomain.com/health

# 9. CRITICAL: Change default admin password immediately
# Login at https://portal.yourdomain.com/login
# Email: admin@ispotp.com  Password: ChangeMe@12345!
# Go to Profile → Change Password
```

---

## Service Management

```bash
# View logs (all services)
docker compose logs -f

# View logs (specific service)
docker compose logs -f api

# Restart a service
docker compose restart api

# Scale API workers
docker compose up -d --scale api=5

# Stop all services
docker compose down

# Stop and remove volumes (WARNING: deletes all data)
docker compose down -v
```

---

## Database Backup Strategy

```bash
# Create backup script
cat > /opt/backup-db.sh << 'EOF'
#!/bin/bash
set -euo pipefail
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/opt/backups/postgres"
mkdir -p "$BACKUP_DIR"

# Backup
docker compose exec -T postgres pg_dump \
  -U "$POSTGRES_USER" \
  -d "$POSTGRES_DB" \
  --format=custom \
  --compress=9 \
  > "$BACKUP_DIR/isp_otp_$TIMESTAMP.dump"

# Upload to S3 (optional)
# aws s3 cp "$BACKUP_DIR/isp_otp_$TIMESTAMP.dump" \
#   "s3://your-backup-bucket/postgres/isp_otp_$TIMESTAMP.dump"

# Retain last 30 daily backups
find "$BACKUP_DIR" -name "*.dump" -mtime +30 -delete

echo "Backup completed: isp_otp_$TIMESTAMP.dump"
EOF
chmod +x /opt/backup-db.sh

# Schedule daily backups at 2 AM
echo "0 2 * * * /opt/backup-db.sh >> /var/log/backup.log 2>&1" | crontab -
```

---

## Database Restore

```bash
# Restore from backup
docker compose exec -T postgres pg_restore \
  -U "$POSTGRES_USER" \
  -d "$POSTGRES_DB" \
  --clean \
  --if-exists \
  < /opt/backups/postgres/isp_otp_TIMESTAMP.dump
```

---

## Rolling Update (Zero Downtime)

```bash
# Pull latest images
docker compose pull

# Rolling update of API workers (NGINX handles routing during transition)
docker compose up -d --no-deps --scale api=6 api
# Wait for new containers to be healthy
sleep 15
docker compose up -d --no-deps --scale api=3 api

# Update frontend and NGINX
docker compose up -d --no-deps frontend nginx

# Remove old containers
docker container prune -f
docker image prune -f
```

---

## Monitoring Access

| Service | URL | Notes |
|---|---|---|
| Grafana | http://server-ip:3000 | Bind to VPN/private network in prod |
| Prometheus | http://server-ip:9090 | Same |
| API Docs | https://portal.yourdomain.com/api/docs | Disabled in production |
| Health Check | https://portal.yourdomain.com/health | Public |

---

## Scaling to AWS ECS

```bash
# 1. Push images to ECR
aws ecr get-login-password --region us-east-1 | \
  docker login --username AWS --password-stdin \
  123456789.dkr.ecr.us-east-1.amazonaws.com

docker tag isp-otp-platform-api:latest \
  123456789.dkr.ecr.us-east-1.amazonaws.com/isp-otp-api:latest
docker push 123456789.dkr.ecr.us-east-1.amazonaws.com/isp-otp-api:latest

# 2. Use provided terraform/ for ECS task definitions
cd infrastructure/terraform
terraform init
terraform plan
terraform apply
```

---

## Troubleshooting

### API not responding
```bash
docker compose logs api --tail=50
docker compose exec api curl http://localhost:8000/health/live
```

### Database connection refused
```bash
docker compose exec postgres pg_isready -U $POSTGRES_USER
docker compose logs postgres --tail=20
```

### Redis connection failed
```bash
docker compose exec redis redis-cli -a $REDIS_PASSWORD ping
```

### OTP not being delivered
```bash
# Check SMS logs
curl -H "Authorization: Bearer $ADMIN_TOKEN" \
  https://portal.yourdomain.com/api/v1/admin/sms-logs?status=failed

# Check provider credentials
docker compose exec api python -c "
from app.providers.sms.sms_service import SMSProviderFactory
import asyncio
p = SMSProviderFactory.get_provider()
print(asyncio.run(p.health_check()))
"
```

### High memory usage
```bash
# Check container stats
docker stats --no-stream

# Scale down if needed
docker compose up -d --scale api=2
```
