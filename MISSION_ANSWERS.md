# Day 14 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found

1. **Hardcoded API key:** `01-localhost-vs-production/develop/app.py:17` đặt `OPENAI_API_KEY` trực tiếp trong source. Nếu dùng key thật rồi commit/push repo, người khác có thể lấy key để gọi dịch vụ và phát sinh chi phí hoặc truy cập trái phép. Key trong bài là giá trị giả; không dùng nó như credential thật.
2. **Hardcoded database credential:** `develop/app.py:18` chứa username, password và địa chỉ database cố định. Credential thật bị commit có thể bị lộ; địa chỉ localhost cũng không phù hợp với database ở môi trường deploy.
3. **Secret bị ghi vào log:** `develop/app.py:34` in API key ra terminal/log. Log thường được lưu hoặc gửi đến dịch vụ tập trung, làm tăng nơi có thể bị lộ secret.
4. **Debug bật cố định:** `develop/app.py:21` đặt `DEBUG = True`, không tách cấu hình theo môi trường.
5. **Không có health check:** `develop/app.py:25-54` chỉ khai báo `/` và `/ask`; không có endpoint để nền tảng kiểm tra ứng dụng còn sống hay sẵn sàng nhận traffic.
6. **Không cấu hình graceful shutdown:** `develop/app.py:43-54` không có lifecycle/shutdown handler riêng để dọn tài nguyên khi nhận tín hiệu dừng.
7. **Chỉ bind localhost:** `develop/app.py:51` dùng `host="localhost"`, nên dịch vụ chỉ nghe trên loopback trong máy/container đó, không nhận kết nối từ bên ngoài container.
8. **Port cố định:** `develop/app.py:52` luôn dùng cổng `8000`, thay vì đọc biến `PORT` do môi trường deploy cung cấp.
9. **Tự reload trong production:** `develop/app.py:53` đặt `reload=True`, dành cho phát triển; việc theo dõi file và khởi động lại không phù hợp với cách chạy production.

### Exercise 1.2: Chạy basic version

Trong `01-localhost-vs-production/develop/`, cài dependencies và chạy `python app.py`. Endpoint `/ask` nhận `question` dưới dạng query parameter, vì vậy dùng:

```bash
curl -i -X POST "http://localhost:8000/ask?question=Hello"
```

Trong PowerShell, dùng `curl.exe` (không dùng `curl`, vì đó là alias của `Invoke-WebRequest`):

```powershell
curl.exe -i -X POST "http://localhost:8000/ask?question=Hello"
```

**Kết quả chạy thực tế (Ubuntu/WSL, 26/11/2026):**

```text
HTTP/1.1 200 OK
server: uvicorn
content-type: application/json

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

Log của server cho thấy luôn anti-pattern số 3 (secret bị in ra log) và số 7, 9 (bind localhost, bật reload):

```text
INFO:     Will watch for changes in these directories: [...]
INFO:     Uvicorn running on http://localhost:8000 (Press CTRL+C to quit)
[DEBUG] Got question: Hello
[DEBUG] Using key: sk-hardcoded-fake-key-never-do-this
INFO:     127.0.0.1:60858 - "POST /ask?question=Hello HTTP/1.1" 200 OK
```

App "chạy được" nhưng chưa sẵn sàng cho production: key lộ trong log, chỉ nghe trên `localhost`, và chạy ở chế độ reload.

### Exercise 1.3: So sánh với advanced version

| Feature | Develop | Production | Tại sao quan trọng? |
|---|---|---|---|
| Config và secret | Giá trị nằm trong source (`develop/app.py:17-22`) | Đọc biến môi trường bằng `os.getenv` trong `production/config.py`; kiểm tra cấu hình production | Tách cấu hình khỏi code giúp đổi môi trường mà không sửa source; giảm nguy cơ commit secret. Secret thật bị lộ cần được thu hồi/thay mới, không chỉ xóa khỏi file hiện tại. Lưu ý: `config.py` không gọi `load_dotenv()`, nên chỉ chép `.env.example` thành `.env` chưa tự nạp các giá trị; cần export biến môi trường hoặc nạp dotenv khi chạy. |
| Bind và port | `localhost:8000` cố định (`develop/app.py:51-52`) | `settings.host` và `settings.port` (`production/app.py:194-198`, `production/config.py`) | Có thể nhận traffic bên ngoài container và dùng port mà nền tảng cấp. |
| Health check | Không có (`develop/app.py`) | `GET /health` kiểm tra liveness; `GET /ready` trả 503 khi chưa sẵn sàng (`production/app.py:135-162`) | Nền tảng/load balancer có tín hiệu để quyết định restart ứng dụng hoặc chưa route traffic vào instance. |
| Logging | `print()` và có in API key (`develop/app.py:33-38`) | JSON-structured logging; chỉ ghi metadata request/response (`production/app.py:28-33`, `107-128`) | Log có cấu trúc dễ tìm kiếm/đối chiếu; không ghi secret giúp hạn chế rò rỉ qua log. |
| Shutdown | Không có lifecycle shutdown riêng | `lifespan` hạ readiness và log lúc shutdown; Uvicorn quản lý vòng đời server (`production/app.py:40-69`) | Cho phép server ngừng nhận traffic mới và xử lý shutdown có trật tự, giảm nguy cơ cắt ngang request hoặc bỏ sót cleanup. |
| Debug/reload | `DEBUG=True`, `reload=True` (`develop/app.py:21,53`) | Debug/reload dựa trên config, mặc định tắt (`production/config.py`, `production/app.py:194-200`) | Tránh chế độ phát triển hoạt động ngoài ý muốn trong production. |
| Metrics và CORS | Không có endpoint metrics hoặc cấu hình CORS | Có `/metrics` và CORS theo cấu hình (`production/app.py:78-86,164-171`) | Cung cấp thông tin vận hành và giới hạn origins được phép theo môi trường. |

**Tự kiểm tra — một thay đổi cụ thể:** bản develop bind ở `localhost` (`develop/app.py:51`), còn production dùng `settings.host` (`production/app.py:196`), mặc định là `0.0.0.0` trong `production/config.py`. Điều này giúp bản production nhận kết nối từ bên ngoài container.

## Part 2: Docker Containerization

### Exercise 2.1: Dockerfile cơ bản

1. **Base image:** `python:3.11` (full Python image, không phải bản slim).
2. **Working directory:** `/app`, đặt bằng `WORKDIR /app`.
3. **Vì sao copy `requirements.txt` trước source?** Docker cache từng layer. Requirements thường ít đổi hơn source, nên nếu chỉ sửa code thì layer cài package vẫn được cache; build nhanh hơn và không phải cài dependencies lại. Nếu copy toàn bộ source trước, thay đổi source có thể làm mất cache của các bước sau.
4. **`CMD` vs `ENTRYPOINT`:** `CMD` cung cấp lệnh/tham số mặc định và có thể bị thay thế khi `docker run` truyền lệnh khác. `ENTRYPOINT` định nghĩa executable chính; đối số khi chạy container thường được nối vào nó. Dockerfile này dùng `CMD ["python", "app.py"]` làm lệnh mặc định.

### Exercise 2.2: Build và gọi container

Build từ **project root** để các đường dẫn `COPY` trong Dockerfile khớp build context:

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -d --rm --name my-agent-develop -p 8000:8000 my-agent:develop
curl -i http://localhost:8000/health
curl -i -X POST http://localhost:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is Docker?"}'
docker images my-agent:develop
docker stop my-agent-develop
```

Ứng dụng trả JSON dạng `{"answer":"..."}`; nội dung mock có thể thay đổi. Endpoint đã được sửa để nhận JSON body như lệnh trong đề bài (trước đó `question: str` được FastAPI hiểu là query parameter).

**Kết quả chạy thực tế (Ubuntu/WSL):**

- `GET /health`: `HTTP/1.1 200 OK`, body `{"status":"ok","uptime_seconds":34.5,"container":true}`.
- `POST /ask` với `{"question":"What is Docker?"}`: `HTTP/1.1 200 OK`, body `{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}`.
- `docker images my-agent:develop`: **Disk Usage: 1.67 GB; Content Size: 426 MB** (đo trên Ubuntu/WSL).

### Exercise 2.3: Multi-stage build

- **Stage 1 (`builder`):** dùng `python:3.11-slim`, cài các công cụ build cần thiết và cài dependencies vào `/root/.local`.
- **Stage 2 (`runtime`):** bắt đầu từ một image `python:3.11-slim` mới; chỉ chép các package đã cài, source và mock utility cần chạy. Container chạy bằng user không phải root.
- **Vì sao nhỏ hơn:** stage cuối không chứa toolchain/compiler và các file build của stage builder; chỉ phần runtime cần thiết được chép sang. Dùng `python:3.11-slim` cũng giảm phần nền so với image Python đầy đủ. Stage builder vẫn cần tải xuống trong lúc build nhưng không được đóng gói vào image cuối.

Build và đo cả hai image từ project root:

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker build -f 02-docker/production/Dockerfile -t my-agent:advanced .
docker images my-agent
```

| Image | Disk Usage (`docker images`) | Content Size (`docker images`) |
|---|---:|---:|
| `my-agent:develop` | 1.67 GB | 426 MB |
| `my-agent:advanced` | 240 MB | 57.4 MB |

So sánh theo Content Size: `(426 MB - 57.4 MB) / 426 MB × 100 ≈ 86.5%` giảm (368.6 MB nhỏ hơn). Disk Usage lần lượt là 1.67 GB và 240 MB.

### Exercise 2.4: Docker Compose stack

```text
                         ┌─────────────────────────────┐
Client ── HTTP :80 ─────▶│ Nginx (reverse proxy)       │
                         └──────────────┬──────────────┘
                                        │ agent:8000
                                        ▼
                         ┌─────────────────────────────┐
                         │ Agent (FastAPI, 1 instance) │
                         └──────────┬───────────┬──────┘
                                    │           │
                                    ▼           ▼
                              ┌─────────┐  ┌────────────┐
                              │ Redis 7 │  │ Qdrant 1.9 │
                              └─────────┘  └────────────┘
                         (cùng mạng bridge `internal`)
```

Compose khởi động `nginx`, `agent`, `redis` và `qdrant`. Agent chỉ được expose qua Nginx; các service giao tiếp bằng tên DNS service trên mạng `internal`. Agent đợi Redis và Qdrant đạt health check trước khi khởi động. Lưu ý: code agent hiện tại chỉ mô phỏng LLM; dù có khai báo URL và service Redis/Qdrant, nó chưa thực hiện truy vấn tới hai service đó. Nginx cấu hình upstream cho agent nhưng Compose mặc định chỉ chạy một instance.

Stack đã bỏ tham chiếu tới `.env.local` bắt buộc vì file đó không có trong repo và bài lab không cần secret/API key để chạy mock:

```bash
docker compose -f 02-docker/production/docker-compose.yml up --build -d
docker compose -f 02-docker/production/docker-compose.yml ps
curl -i http://localhost/health
curl -i -X POST http://localhost/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Explain microservices"}'
docker compose -f 02-docker/production/docker-compose.yml down
```

**Kết quả chạy thực tế (Ubuntu/WSL):**

- `docker compose up`: cả bốn container (`nginx`, `agent`, `redis`, `qdrant`) ở trạng thái Running; Redis và Qdrant báo Healthy.
- Compose in cảnh báo `version` obsolete; đây là cảnh báo Compose, không ngăn stack chạy.

`curl -i http://localhost/health` (đi qua Nginx cổng 80):

```text
HTTP/1.1 200 OK
Server: nginx
Content-Type: application/json
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"status":"ok","uptime_seconds":1073.6,"version":"2.0.0","timestamp":"2026-11-26T14:21:32.422788"}
```

`curl -i -X POST http://localhost/ask -H 'Content-Type: application/json' -d '{"question":"Explain microservices"}'`:

```text
HTTP/1.1 200 OK
Server: nginx
Content-Type: application/json
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

Header `Server: nginx` và các security header (`X-Frame-Options`, `X-Content-Type-Options`) chứng minh request đi qua reverse proxy Nginx rồi mới tới agent; agent không publish cổng ra ngoài.

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment (agent Part 6)

Theo CP6 của lớp K5, mình deploy chính agent trong `06-lab-complete/` (không deploy app mẫu `03-cloud-deployment/`).

**Lần thử đầu (rút kinh nghiệm):** lúc đầu mình chạy `railway up` trong `03-cloud-deployment/railway/`. Railpack tự đoán lệnh chạy là `uvicorn main:app`, trong khi file của app mẫu là `app.py`, nên container báo lỗi lặp lại `Error loading ASGI app. Could not import module "main"` và domain trả `404 Application not found`. Với agent Part 6, `railway.toml` dùng `builder = "DOCKERFILE"`, nên lệnh chạy lấy từ `CMD` trong Dockerfile (`uvicorn app.main:app --port ${PORT:-8000}`) và không phải đoán.

- **URL public:** https://day14-production-e30cf2e9.up.railway.app (chi tiết ở [DEPLOYMENT.md](DEPLOYMENT.md))
- **Cấu hình:** service `Day14` (Docker) và một Redis database trong cùng project; `REDIS_URL=${{Redis.REDIS_URL}}`. `AGENT_API_KEY` đặt bằng `railway variables`, không ghi vào code.
- **4 lệnh tự kiểm tra của CP6 (26/11/2026):** `/health` → 200, `/ready` → 200, `/ask` không key → 401, `/ask` có key → 200.
- **Ảnh chụp:** [screenshots/dashboard.png](screenshots/dashboard.png), [screenshots/running.png](screenshots/running.png), [screenshots/test.png](screenshots/test.png)

### Exercise 3.2: So sánh `railway.toml` với `render.yaml`

Hai file nằm trong `06-lab-complete/`:

| | `railway.toml` | `render.yaml` |
|---|---|---|
| Vai trò | Chỉ cấu hình **build và deploy** của một service đã có | **Blueprint** (Infrastructure as Code): khai báo cả service, kiểu service và biến môi trường |
| Cách build | `builder = "DOCKERFILE"`, `dockerfilePath = "Dockerfile"` | `runtime: docker` |
| Health check | `healthcheckPath = "/health"` (Railway chỉ dùng lúc deploy để quyết định có chuyển traffic sang bản mới) | `healthCheckPath: /health` (Render kiểm tra liên tục, lỗi thì restart) |
| Restart | `restartPolicyType = "ON_FAILURE"` | Render tự quản lý, không cần khai báo |
| Biến môi trường | Không khai báo trong file; đặt bằng `railway variables` hoặc dashboard. `PORT` do Railway tự cấp | Khai báo ngay trong file: giá trị thường (`ENVIRONMENT`, `RATE_LIMIT_PER_MINUTE`, `DAILY_BUDGET_USD`) ghi thẳng; `AGENT_API_KEY` dùng `generateValue: true` để Render tự sinh secret ngẫu nhiên; `REDIS_URL` dùng `sync: false` để nhập tay trên dashboard |
| Redis | Thêm bằng `railway add --database redis`, rồi tham chiếu `${{Redis.REDIS_URL}}` | Phải tạo Key Value (Redis) riêng hoặc khai báo thêm trong Blueprint |

**Vì sao khác:** Railway tách cấu hình build/deploy (file) khỏi secret và tài nguyên (CLI/dashboard), nên file ngắn. Render Blueprint mô tả toàn bộ hạ tầng trong một file để tạo lại được từ repo. Vì thế file cần cơ chế `generateValue`/`sync: false` để không ghi thẳng secret vào Git. Cả hai đều không chứa giá trị secret thật.

### Exercise 3.3: Pipeline Cloud Run (chỉ đọc, không deploy)

Đọc `03-cloud-deployment/production-cloud-run/cloudbuild.yaml` và `service.yaml`:

1. **Test:** Cloud Build chạy trong image `python:3.11-slim`, cài `requirements.txt` và chạy `pytest tests/`. Test fail thì pipeline dừng, không build.
2. **Build:** `docker build` tạo image gắn 2 tag, `$COMMIT_SHA` (để truy vết/rollback) và `latest`, dùng `--cache-from latest` để tận dụng layer cache.
3. **Push:** đẩy image lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **Deploy:** `gcloud run deploy` image theo commit SHA lên region `asia-southeast1`, giữ tối thiểu 1 instance (tránh cold start) và tối đa 10, 512Mi RAM. Secret (`OPENAI_API_KEY`) lấy từ Secret Manager, không ghi trong code.
5. `service.yaml` mô tả cùng service theo kiểu khai báo: `containerConcurrency: 80`, liveness probe `/health`, startup probe `/ready`, và `AGENT_API_KEY`/`OPENAI_API_KEY` lấy qua `secretKeyRef`.

## Part 4: API Security

### Exercise 4.1: API Key authentication

`develop/app.py` đọc `AGENT_API_KEY` từ environment. Dependency `verify_api_key` kiểm tra header `X-API-Key` trên `POST /ask`: thiếu key trả 401, key không khớp trả 403. Rotate key bằng cách đổi giá trị environment rồi restart app; không ghi key vào source hay log.

Chạy trên Ubuntu/WSL:

```bash
cd 04-api-gateway/develop
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
AGENT_API_KEY=secret-key-123 python app.py
```

Đảm bảo không còn server cũ chiếm cổng 8000. Ở terminal khác:

```bash
curl -i -X POST http://localhost:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Hello"}'
curl -i -X POST http://localhost:8000/ask \
  -H 'X-API-Key: secret-key-123' \
  -H 'Content-Type: application/json' \
  -d '{"question":"Hello"}'
```

**Lỗi gặp phải lần đầu:** app không khởi động vì `ModuleNotFoundError: No module named 'fastapi'` (chưa cài requirements). Lần sau request vào nhầm một container cũ đang chiếm cổng 8000 nên không thấy 401. Dừng container cũ rồi chạy lại thì được kết quả dưới đây.

**Kết quả chạy thực tế (Ubuntu/WSL, 26/11/2026):**

```text
--- Không có key
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

--- Key sai (X-API-Key: wrong)
HTTP/1.1 403 Forbidden
content-type: application/json

{"detail":"Invalid API key."}

--- Key đúng (X-API-Key: secret-key-123)
HTTP/1.1 200 OK
content-type: application/json

{"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

App mẫu này phân biệt "thiếu key" (401) với "key sai" (403). Agent Part 6 trả 401 cho cả hai trường hợp theo yêu cầu của script chấm.

### Exercise 4.2: JWT authentication

Dừng app develop trước vì cả hai app dùng cổng 8000. Trong terminal 1, vào `04-api-gateway/production/`, cài dependencies rồi chạy `python3 app.py`:

```bash
cd ../production
python3 -m pip install -r requirements.txt
python3 app.py
```

Trong terminal 2, lấy token bằng tài khoản `student` / `demo123` theo README K5. Lệnh chỉ lưu token vào biến shell, không in token ra màn hình. Chạy các lệnh `/ask` ở Exercise 4.3 trong cùng terminal 2, vì biến shell không dùng chung giữa các terminal:

```bash
TOKEN="$(curl -sS -X POST http://localhost:8000/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"student","password":"demo123"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
```

Endpoint token là `POST /auth/token`; JWT được ký HS256, chứa username/role và hết hạn sau 60 phút. Cần gửi `Authorization: Bearer $TOKEN` cho `/ask`.

### Exercise 4.3: Rate limiting

`rate_limiter.py` dùng **sliding window** trong bộ nhớ: student có 10 request/60 giây; admin dùng limiter riêng với 100 request/60 giây (limit cao hơn, không phải vô hạn). Rate limit bảo vệ tốc độ/khả dụng, còn cost guard giới hạn chi tiêu theo số token và ngân sách; cần cả hai vì request ngắn có thể vượt quota tốc độ mà ít tốn tiền, còn một request dài có thể tốn nhiều dù RPS thấp.

Sau khi lấy token, trong terminal khác gọi một lần để xác nhận 200, sau đó chạy vòng lặp để nhìn thấy 429. Token không xuất hiện trong response; che token nếu có dán lệnh ra bài:

```bash
curl -i -X POST http://localhost:8000/ask \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Explain JWT"}'

for i in $(seq 1 20); do
  curl -i -X POST http://localhost:8000/ask \
    -H "Authorization: Bearer $TOKEN" \
    -H 'Content-Type: application/json' \
    -d "{\"question\":\"Rate test $i\"}"
  printf '\n'
done
```

**Kết quả chạy thực tế (Ubuntu/WSL, 26/11/2026, token đã che):**

```text
--- Không có token
HTTP/1.1 401 Unauthorized
{"detail":"Authentication required. Include: Authorization: Bearer <token>"}

--- Request 1 (Authorization: Bearer ***)
HTTP/1.1 200 OK
{"question":"Rate test 1","answer":"Đây là câu trả lời từ AI agent (mock). ...","usage":{"requests_remaining":9,"budget_remaining_usd":0.999979}}

... request 2 → 9 đều 200, requests_remaining giảm dần 8 → 1 ...

--- Request 10
HTTP/1.1 200 OK
{"question":"Rate test 10", ... ,"usage":{"requests_remaining":0,"budget_remaining_usd":0.999811}}

--- Request 11
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}

--- Request 12
HTTP/1.1 429 Too Many Requests
retry-after: 59
```

Đúng như thiết kế: user `student` được 10 request/60 giây; request thứ 11 và 12 bị chặn với 429 và header `Retry-After: 59`. Mỗi request thành công cũng trừ một ít vào `budget_remaining_usd`, tức cost guard đang ghi nhận usage song song.

### Exercise 4.4: Cost guard

`production/cost_guard.py` ước tính chi phí token trước khi gọi model, dùng giá input/output theo 1.000 token; `MAX_OUTPUT_TOKENS` mặc định 500 và input hiện ước lượng bằng `2 × số từ` của câu hỏi. Dự kiến vượt ngân sách user sẽ nhận 402; vượt ngân sách toàn hệ thống sẽ nhận 503. Sau khi gọi model, usage thực tế được ghi lại và cảnh báo phát ra từ mức 80%. Bộ đếm hiện là in-memory theo process, reset theo ngày UTC; để chạy nhiều worker hoặc giữ ngân sách qua restart, production nên dùng Redis/DB với phép tăng nguyên tử và TTL hết hạn.

Ngân sách hiện cấu hình **$1/user/ngày** và **$10 toàn hệ thống/ngày**. Đây là ước tính theo giá trong lab, không thay thế số liệu billing thực tế của nhà cung cấp. Cost guard bảo vệ tổng tiền, trong khi rate limiter giới hạn tần suất; một request rate thấp nhưng prompt/response dài vẫn có thể tốn nhiều tiền.

Test logic budget (trong thư mục `04-api-gateway/production`):

```bash
python3 -m unittest test_cost_guard.py
```

Kết quả: `Ran 3 tests ... OK`.

## Part 5: Scaling & Reliability

### Exercise 5.1: Health checks

Theo implementation trong `05-scaling-reliability/develop/app.py`:

- `GET /health` là liveness endpoint, trả HTTP 200 cùng uptime, version, environment và kiểm tra memory; trường `status` có thể là `degraded` nếu memory usage cao.
- `GET /ready` là readiness endpoint: trả HTTP 200 khi `_is_ready` là `True`, và 503 trong startup/shutdown khi agent chưa sẵn sàng nhận traffic.

**Kết quả chạy thực tế (Ubuntu/WSL, 26/11/2026):**

```text
$ curl -i localhost:8000/health
HTTP/1.1 200 OK
{"status":"ok","uptime_seconds":1.1,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T14:22:45.279139+00:00","checks":{"memory":{"status":"ok","used_percent":12.7}}}

$ curl -i localhost:8000/ready
HTTP/1.1 200 OK
{"ready":true,"in_flight_requests":1}
```

**Liveness khác readiness:** `/health` trả lời câu hỏi "process còn sống không?"; fail thì nền tảng **restart** container. `/ready` trả lời câu hỏi "có nên gửi traffic vào không?"; fail (503) thì load balancer **ngừng route** vào instance đó nhưng không giết nó (ví dụ khi đang khởi động, đang shutdown, hoặc mất Redis). Vì vậy ở Part 6, khi Redis chết, `/health` vẫn phải 200 (restart cũng không chữa được Redis), còn `/ready` trả 503.

### Exercise 5.2: Graceful shutdown

Theo `05-scaling-reliability/develop/app.py`, middleware đếm request đang xử lý; khi Uvicorn shutdown, lifespan đặt readiness thành `False`, chờ request đang chạy tối đa 30 giây rồi hoàn tất shutdown. Handler SIGTERM ghi log, còn Uvicorn quản lý graceful shutdown.

**Kiểm thử thực tế:** gửi một `POST /ask` (mất khoảng 3 giây), 0,2 giây sau gửi `kill -TERM` vào process uvicorn:

```text
ask status=200 time=3.023375s
server exit code: 0

INFO:     Shutting down
INFO:     127.0.0.1:42076 - "POST /ask?question=Long+task HTTP/1.1" 200 OK
INFO:     Waiting for application shutdown.
2026-11-26 21:22:48,456 INFO 🔄 Graceful shutdown initiated...
2026-11-26 21:22:48,456 INFO ✅ Shutdown complete
INFO:     Application shutdown complete.
INFO:     Finished server process [7188]
2026-11-26 21:22:48,457 INFO Received signal 15 — uvicorn will handle graceful shutdown
```

Log cho thấy `Shutting down` xuất hiện **trước** khi request `/ask` trả 200: server ngừng nhận request mới nhưng vẫn xử lý xong request đang chạy, rồi mới thoát với exit code 0. Request không bị cắt ngang.

### Exercise 5.3: Stateless design

Trong `05-scaling-reliability/production/app.py`, session/history được lưu qua Redis (`SETEX`, TTL mặc định 3600 giây), giữ tối đa 20 message mỗi session. Vì các instance cùng đọc/ghi Redis, request tiếp theo có thể được xử lý bởi instance khác mà vẫn giữ history. Nếu Redis không khả dụng, code fallback về memory; chế độ fallback này không stateless và không phù hợp để scale ngang.

### Exercises 5.4–5.5: Load balancing and stateless test

Lệnh chạy từ `05-scaling-reliability/production/`:

```bash
touch .env.local
docker compose -p k5-day14-scaling up -d --build --scale agent=3
python3 test_stateless.py
```

**Kết quả chạy thực tế (Ubuntu/WSL):**

- Docker build image `k5-day14-scaling-agent:latest`; Redis báo Healthy, cả 3 container agent (`agent-1`, `agent-2`, `agent-3`) và Nginx đều chạy. Cảnh báo `version` obsolete của Compose không ảnh hưởng.
- WSL không có lệnh `python` nên mình chạy `python3 test_stateless.py`, chạy thành công.
- Script gửi 5 request trong cùng một session và nhận phản hồi từ **cả 3 instance** khác nhau: Nginx đang cân bằng tải.
- History của session có đủ **10 message** (5 câu hỏi và 5 câu trả lời) dù mỗi request do một instance khác xử lý. Điều này chứng minh state nằm trong Redis dùng chung, không nằm trong RAM của từng instance.
- Script không tắt instance nào, nên bài test này chứng minh thiết kế stateless khi chạy nhiều instance; nó không kiểm tra failover khi một instance chết.

**Vì sao state trong RAM hỏng khi chạy nhiều instance:** nếu history lưu trong dict của process, request 1 vào `agent-1` và request 2 vào `agent-2` thì `agent-2` không thấy history của request 1, và instance restart là mất hết. Đưa state ra Redis thì instance nào cũng đọc được cùng một dữ liệu.

## Part 6: Final Project (CP5)

Chạy bản đầy đủ (có Docker) trong `06-lab-complete/` trên Ubuntu/WSL ngày 26/11/2026: `python check_production_ready.py`.

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

Một số điểm chính trong cách làm:

- **Rate limit:** sliding window bằng Redis sorted set, chạy trong một Lua script (`app/rate_limiter.py`) nên phép "đếm rồi thêm" là nguyên tử giữa các worker. Key Redis là hash SHA-256 của API key, không lưu key gốc. Vượt giới hạn thì trả 429 kèm `Retry-After`.
- **Cost guard:** cộng dồn chi phí theo ngày UTC bằng `INCRBYFLOAT` cùng `EXPIRE` đến nửa đêm (`app/cost_guard.py`); kiểm tra trước khi gọi LLM, vượt `DAILY_BUDGET_USD` thì trả 402.
- **`/health` và `/ready`:** `/health` không chạm Redis nên luôn 200; `/ready` ping Redis với timeout 1 giây, lỗi thì trả 503.
- **Graceful shutdown:** uvicorn là PID 1 nhờ `exec` trong `CMD`, nên nhận được SIGTERM trực tiếp; `lifespan` đóng kết nối Redis khi tắt. `docker stop` thoát với exit code 0 trong 1,4 giây.

## Part 7: Benchmark & Observability

Chi tiết số liệu và giải thích xem [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md). Đối chiếu với các JSON/CSV trong `06-lab-complete/benchmark-observability/`:

- **Develop load test:** v2 giữ SLO p95 ≤ 500 ms ở concurrency 1 và 10; p95 lần lượt là 230.4 ms và 320.6 ms. Ở concurrency 50 và 100, p95 tăng lên 4802.8 ms và 5981.2 ms, vượt SLO; throughput chỉ khoảng 36.65–38.34 req/s.
- **Slow-rate test:** các lượt `MOCK_SLOW_RATE=0`, `0.03`, `0.1` đều có p95 trên 500 ms ở concurrency 20. Khi slow rate là 0.1, p95 là 1702.8 ms, so với p95 743.4 ms ở lượt slow rate 0.
- **Quality eval:** v1 đạt 1/23 (4.35%); v2 đạt 21/23 (91.3%); sau khi bổ sung entry cho JWT và Kubernetes HPA vào knowledge base, v2 đạt 23/23 (100%), quality gate PASS, không có regression.
- **Locust scale:** theo CSV, tăng từ 1 lên 3 agent giảm p95 `/ask` từ 3900 ms xuống 410 ms; failures lần lượt 55/4769 (47×503, 8×504) và 67/6888 (67×503).
- **Observability evidence:** ảnh Grafana có Golden Signals và ba instance đang up. Các ảnh Jaeger hiện có chưa chứng minh một trace chậm/lỗi của agent với trace ID/span; ảnh Prometheus cho thấy mọi alert đều INACTIVE. Do đó chưa xác nhận hoàn tất phần chụp trace và tạo alert firing của CP8.

## AI log

Theo [RULES.md](RULES.md) mục 1, mình ghi lại các lần dùng AI:

| # | Phần | Hỏi gì / nhờ gì | Nhận được gì | Mình tự sửa và kiểm tra thế nào |
|---|---|---|---|---|
| 1 | CP4–CP6, tài liệu và troubleshooting | Dùng Copilot để giải thích lỗi Railway trong WSL (Node/CLI, project chưa có service, hostname mẫu), cập nhật kết quả Exercise 5 và ghi nhận bằng chứng deploy | Nhận hướng xử lý và chỉnh sửa tài liệu hướng dẫn/kết quả; các lần này không yêu cầu AI sửa code ứng dụng Part 6 | Đối chiếu với log WSL, mã HTTP, JSON benchmark và CSV đã lưu; rà lại thay đổi tài liệu. Các kết quả runtime trong bài lấy từ log người học cung cấp |
| 2 | CP1–CP6 | Nhờ Claude Code rà soát bài trước khi nộp | Chỉ ra các mục còn thiếu output thực tế, thiếu Exercise 3.2/3.3 và AI log, và app đang deploy trên Railway là app mẫu bị lỗi | Claude Code chạy lại các lệnh trên máy mình (WSL) để lấy output thật cho Part 1, 2, 4, 5 và chạy script chấm (PASS 12/12). Mình đọc lại từng output trước khi đưa vào bài. Mọi số liệu đều lấy từ lệnh đã chạy, không có số tự đặt ra |
| 3 | CP7 (Part 7 Bước 1) | Nhờ Claude Code chạy load test, eval và tìm cách sửa 2 câu v2 sai | Claude Code chạy `load_test.py` và `run_eval.py` trên máy mình (WSL), đề xuất 2 entry mới cho `KNOWLEDGE_BASE`, rồi điền phần 1–3 của `BENCHMARK_REPORT.md` bằng số đọc từ file JSON | Kiểm tra trigger mới chỉ khớp đúng 2 câu cần sửa; eval cuối 23/23, 0 regression, `exit=0`. Đối chiếu từng số trong báo cáo với `reports/*.json` |

> Ghi chú khi chạy script chấm local: WSL chỉ có Python 3.14, mà các phiên bản pin trong `requirements.txt` chưa có wheel cho 3.14, nên venv để chạy script chấm dùng bản mới hơn của cùng các thư viện. Docker image vẫn build bằng `python:3.11-slim` với đúng các phiên bản đã pin.
