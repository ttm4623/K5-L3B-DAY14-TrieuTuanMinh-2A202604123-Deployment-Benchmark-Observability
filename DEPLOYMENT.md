# Deployment Information

## Public URL

https://day14-production-e30cf2e9.up.railway.app

## Platform

**Railway.** Nội dung deploy là agent Part 6 trong thư mục `06-lab-complete/`, build bằng `Dockerfile` (multi-stage, `python:3.11-slim`) theo `06-lab-complete/railway.toml`.

| Service | Loại | Vai trò |
|---|---|---|
| `Day14` | Web service (Docker) | FastAPI agent: `/health`, `/ready`, `/ask` |
| `Redis` | Railway Redis database | Lưu state của rate limiter và cost guard |

Deploy bằng CLI, chạy trong `06-lab-complete/`:

```bash
railway link            # chọn project Day14, service Day14
railway add --database redis
railway variables --service Day14 --set 'REDIS_URL=${{Redis.REDIS_URL}}' --set ENVIRONMENT=production
railway up --service Day14
```

## Test Commands

Đặt `BASE` là URL public, `AGENT_API_KEY` là key đã đặt trên Railway (không ghi vào repo). Mỗi lệnh chỉ in mã HTTP để chụp ảnh mà không lộ key.

```bash
BASE=https://day14-production-e30cf2e9.up.railway.app

curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"     # 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"      # 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'   # 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'   # 200
```

**Kết quả thực tế (26/11/2026):**

```text
200
200
401
200
```

Body trả về:

```text
GET  /health → {"status":"ok"}
GET  /ready  → {"status":"ready","redis":"available"}
POST /ask (có key) → {"question":"What is deployment?","answer":"Deployment là quá trình đưa code từ máy bạn lên server để người khác dùng được."}
```

Log trên Railway là JSON có cấu trúc:

```text
ts="2026-11-26T14:27:17.841553+00:00" event="http_request" method="POST" path="/ask" status=401 duration_ms=13.43
ts="2026-11-26T14:27:19.316915+00:00" event="http_request" method="POST" path="/ask" status=200 duration_ms=167.69
```

## Environment Variables Set

Đặt trên Railway (tab Variables của service `Day14`), **không** ghi trong code hay repo:

| Biến | Giá trị |
|---|---|
| `AGENT_API_KEY` | secret ngẫu nhiên (ẩn) |
| `REDIS_URL` | `${{Redis.REDIS_URL}}`, tham chiếu tới Redis service trong cùng project |
| `PORT` | `8000` |
| `ENVIRONMENT` | `production` |
| `RATE_LIMIT_PER_MINUTE` | `10` |
| `DAILY_BUDGET_USD` | `1.0` |

## Screenshots

- [Railway dashboard with service and Redis online](screenshots/dashboard.png)
- [Successful Railway deployment](screenshots/running.png)

The current [test.png](screenshots/test.png) is not a screenshot of the four HTTP
checks; it shows an unrelated VS Code/PowerShell screen. The HTTP status codes
and response bodies above are recorded from the terminal checks, but replace
`test.png` with a screenshot showing those four checks before submission.
