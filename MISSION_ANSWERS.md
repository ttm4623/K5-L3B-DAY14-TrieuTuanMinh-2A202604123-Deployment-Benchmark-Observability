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

Khi chạy thành công, mong đợi HTTP 200 với JSON có trường `answer`; nội dung câu trả lời mock có thể thay đổi. **Chưa chạy được ứng dụng trong môi trường thực thi của phiên này, nên chưa có output thực tế để dán.** Hãy chạy lệnh trên trong máy của bạn và bổ sung status/body thực nhận ở đây.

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
- `curl http://localhost/health`: lệnh không hiển thị response trong output được gửi. Log agent có các request `/health` trả 200, nhưng chưa xác nhận được body/status của chính lệnh curl qua Nginx.
- `POST http://localhost/ask` qua cổng 80 của Nginx trả body `{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}`. HTTP status không được in vì lệnh chưa dùng `-i`.
- Compose in cảnh báo `version` obsolete; đây là cảnh báo Compose, không ngăn stack chạy.

Để lấy status/body rõ ràng cho cả hai endpoint (từ thư mục `02-docker/production`, khi stack đang chạy):

```bash
docker compose up -d
docker compose ps
curl -i http://localhost/health
curl -i -X POST http://localhost/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Explain microservices"}'
docker compose down
```

Gửi kết quả hai lệnh `curl -i` để bổ sung status/body xác nhận vào đây.

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment attempt

**Kết quả chạy thực tế (Ubuntu/WSL):**

- `railway init` created a Railway project. The first `railway variables set` attempts failed because the project had no services. `railway add` created and linked an Empty Service; setting `PORT` and `AGENT_API_KEY` then succeeded.
- `railway up` uploaded the app and completed the build, including installing FastAPI and Uvicorn. The service did not start: runtime logs repeatedly reported `Error loading ASGI app. Could not import module "main"`.
- Railpack's detected default command was `uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}`, but this app's module is `app.py`. Configure the service to start `uvicorn app:app --host 0.0.0.0 --port $PORT`, then redeploy.
- `railway domain` created a domain, but the health request to that real domain still returned Railway's `404 Application not found`. Requests using the example hostnames failed DNS resolution; they do not verify the deployment.
- **Kết luận:** `/health` and `/ask` have not yet returned successful app responses. This attempt deployed `03-cloud-deployment/railway`; it does not complete CP6, which requires deploying `06-lab-complete/` (see [CHECKPOINTS.md](CHECKPOINTS.md)).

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

**Kết quả thử hiện tại chưa hợp lệ cho bài:** lần đầu app không khởi động vì `ModuleNotFoundError: No module named 'fastapi'`. Lần sau, cả request không có key lẫn request có key trả `{"answer":"..."}`; app Exercise 4.1 phải trả 401 khi thiếu key và body thành công có cả `question` lẫn `answer`. Hai lệnh cũng thiếu `-i`, nên không có status HTTP. Kết quả này cho thấy request đang vào service khác đang chiếm cổng 8000, không phải bằng chứng auth hoạt động.

Kiểm tra container đang publish cổng 8000 bằng `docker ps --format 'table {{.ID}}\t{{.Names}}\t{{.Ports}}'`; dừng đúng container cũ bằng `docker stop <container-id>`, hoặc nhấn Ctrl+C trong terminal của server cũ. Sau đó khởi động `AGENT_API_KEY=secret-key-123 python app.py` trong thư mục này, xác nhận log Uvicorn đang chạy, rồi chạy lại hai lệnh `curl -i`. Output 401/200 hợp lệ vẫn cần được bổ sung.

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

**Output `curl -i` thực tế:** chưa được gửi; dán một response 200 và response 429 (bao gồm `Retry-After`, nếu có) tại đây. Vòng lặp dùng cùng user/token; request thứ 11 trở đi trong cửa sổ 60 giây bị rate limit.

### Exercise 4.4: Cost guard

`production/cost_guard.py` ước tính chi phí token trước khi gọi model, dùng giá input/output theo 1.000 token; `MAX_OUTPUT_TOKENS` mặc định 500 và input hiện ước lượng bằng `2 × số từ` của câu hỏi. Dự kiến vượt ngân sách user sẽ nhận 402; vượt ngân sách toàn hệ thống sẽ nhận 503. Sau khi gọi model, usage thực tế được ghi lại và cảnh báo phát ra từ mức 80%. Bộ đếm hiện là in-memory theo process, reset theo ngày UTC; để chạy nhiều worker hoặc giữ ngân sách qua restart, production nên dùng Redis/DB với phép tăng nguyên tử và TTL hết hạn.

Ngân sách hiện cấu hình **$1/user/ngày** và **$10 toàn hệ thống/ngày**. Đây là ước tính theo giá trong lab, không thay thế số liệu billing thực tế của nhà cung cấp. Cost guard bảo vệ tổng tiền, trong khi rate limiter giới hạn tần suất; một request rate thấp nhưng prompt/response dài vẫn có thể tốn nhiều tiền.

Test logic budget (trong thư mục `04-api-gateway/production`):

```bash
python3 -m unittest test_cost_guard.py
```

## Part 5: Scaling & Reliability

### Exercise 5.1: Health checks

Theo implementation trong `05-scaling-reliability/develop/app.py`:

- `GET /health` là liveness endpoint, trả HTTP 200 cùng uptime, version, environment và kiểm tra memory; trường `status` có thể là `degraded` nếu memory usage cao.
- `GET /ready` là readiness endpoint: trả HTTP 200 khi `_is_ready` là `True`, và 503 trong startup/shutdown khi agent chưa sẵn sàng nhận traffic.

**Chưa có output `curl` thực tế được lưu cho Exercise 5.1**; mô tả trên dựa trên code hiện tại.

### Exercise 5.2: Graceful shutdown

Theo `05-scaling-reliability/develop/app.py`, middleware đếm request đang xử lý; khi Uvicorn shutdown, lifespan đặt readiness thành `False`, chờ request đang chạy tối đa 30 giây rồi hoàn tất shutdown. Handler SIGTERM ghi log, còn Uvicorn quản lý graceful shutdown.

**Chưa có log runtime thực tế được lưu để xác nhận request đang chạy hoàn tất sau SIGTERM**; đây là kết quả đọc implementation, không phải kết quả kiểm thử.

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

- Docker built `k5-day14-scaling-agent:latest`; Redis reported Healthy, all three agent containers (`agent-1`, `agent-2`, `agent-3`) and Nginx started. The Compose warning that `version` is obsolete did not prevent startup.
- `python` was not installed as a command in this WSL environment; `python3 test_stateless.py` succeeded.
- The test sent five requests for one session and received responses from all three agent instances, demonstrating load balancing.
- Conversation history contained all 10 messages (five user messages and five assistant responses) across requests handled by different instances, confirming that shared session history was preserved through Redis.
- The captured output does not show an instance being killed, so it does not verify failover after instance failure.

The test demonstrates stateless multi-instance handling and shared Redis history; it does not by itself prove graceful shutdown or failover.

## Part 6: Final Project (CP5)

Ran the production-readiness checker from `06-lab-complete/` with `python3 check_production_ready.py`.

**Kết quả hiện tại:** đạt **12/12 tiêu chí**.
