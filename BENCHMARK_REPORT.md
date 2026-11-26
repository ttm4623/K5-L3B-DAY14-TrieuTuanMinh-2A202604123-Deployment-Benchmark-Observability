# Benchmark & Observability Report — Day 14

> Mọi con số lấy từ JSON trong `06-lab-complete/benchmark-observability/develop/reports/` và CSV trong `06-lab-complete/benchmark-observability/production/benchmark-results/`. Theo cấu trúc nộp bài, cần copy các file này vào `reports/` và `benchmark-results/` ở gốc repo.

**Họ tên:** Triệu Tuấn Minh — 2A202604123
**Ngày chạy:** 26/11/2026
**Môi trường:** Dell Latitude 7490, Intel Core i7-8650U (4 nhân / 8 luồng), WSL2 Ubuntu (~7 GB RAM cấp cho WSL), Python 3.14, Docker 29.1.3. Agent develop chạy 1 process uvicorn mỗi phiên bản (v1 cổng 8001, v2 cổng 8002).

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Ở benchmark concurrency=1, p50 khoảng 194 ms. 500 ms cho phép xếp hàng và retrieval mà người dùng chat vẫn thấy nhanh. Đặt theo p95 để bắt được tail latency mà average che mất (xem 2.2) |
| Error rate `/ask` | < 2 % | Mock LLM cố ý lỗi khoảng 1% request (`MOCK_ERROR_RATE=0.01`). Ngưỡng 2% chừa gấp đôi mức nền; vượt mức này cần điều tra lỗi thật hay quá tải |
| Accuracy trên golden dataset | ≥ 80 % | Trùng với quality gate mặc định của `run_eval.py`. Ngoài ra không được có regression so với bản trước (một câu đang đúng mà thành sai thì chặn release, dù accuracy vẫn ≥ 80%) |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

300 request mỗi mức, `MOCK_SLOW_RATE` mặc định (0.03). Nguồn: `reports/load_v2_c{1,10,50,100}.json`.

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.19 | 194.1 | 230.4 | 1708.0 | 0.67% (2× 503) | ✅ PASS |
| 10 | 35.87 | 200.1 | 320.6 | 1702.7 | 1.00% (3× 503) | ✅ PASS |
| 50 | 36.65 | 704.0 | 4802.8 | 5796.9 | 1.33% (4× 503) | ❌ FAIL (p95) |
| 100 | 38.34 | 1437.9 | 5981.2 | 6764.9 | 1.00% (3× 503) | ❌ FAIL (p95) |

**Nhận xét:** RPS chỉ tăng gần tuyến tính từ concurrency 1 lên 10 (4.19 → 35.87, gấp khoảng 8,6 lần), vì lúc đó agent còn rảnh và các request chờ LLM được xử lý song song nhờ async. Từ 10 trở lên RPS **đứng yên quanh 36–38 req/s**: agent (1 process) đã bão hoà, nên thêm client chỉ làm hàng đợi dài ra. Theo Little's law (số request đang xử lý = RPS × latency), khi RPS không tăng thì latency phải tăng theo concurrency: p50 tăng từ 200 ms lên 1438 ms, p95 từ 321 ms lên 5981 ms. Error rate giữ quanh 1% ở mọi mức vì lỗi đến từ mock LLM (503), không phải do quá tải. Kết luận: một instance giữ được SLO đến khoảng 10 user đồng thời; muốn phục vụ nhiều hơn phải scale ngang (phần 5) chứ không thể chỉ chờ lâu hơn.

### 2.2 Tail latency

`--requests 300 --concurrency 20`, khởi động lại v2 với từng giá trị `MOCK_SLOW_RATE`. Nguồn: `reports/load_v2_slow_{0,0.03,0.1}.json`.

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 352.0 | 743.4 | 937.7 |
| 0.03 (mặc định) | 309.8 | 644.8 | 1724.1 |
| 0.1 | 382.7 | 1702.8 | 1739.3 |

(p90 tương ứng: 633.4 / 520.5 / 1684.1 ms.)

**Nhận xét:** Average nằm trong khoảng 310–383 ms dù tỉ lệ request chậm tăng từ 0 lên 10%, nên chỉ nhìn average có thể tưởng hệ thống vẫn ổn. Chỉ số nhạy nhất là **tail percentile**:
- Với 3% request chậm (thêm khoảng 1500 ms), p99 nhảy từ 938 ms lên 1724 ms, vì hơn 1% request rơi vào nhóm chậm.
- Với 10%, cả p95 lẫn p90 cũng vọt lên khoảng 1700 ms, vì hơn 5% (rồi hơn 10%) request là request chậm.

Ở concurrency 20, p95 của lần chạy `MOCK_SLOW_RATE=0` (743.4 ms) cao hơn lần 0.03 (644.8 ms), dù không có slow injection. Đây là biến thiên giữa các lần chạy trên một agent đơn; không nên kết luận chỉ từ một percentile/một lượt đo.

SLO không nên đặt theo average vì average bị các request nhanh "pha loãng": 3–10% người dùng phải chờ gần 2 giây mà average chỉ tăng vài chục ms. SLO theo p95/p99 cam kết trải nghiệm cho gần như mọi người dùng và lộ ngay khi tail xấu đi.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

Golden dataset 23 câu, pass khi ≥ 60% keyword mong đợi có trong câu trả lời. Nguồn: `reports/eval_v1.json`, `reports/eval_v2.json`, `reports/eval_v2_fixed.json`.

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 57.7 | 108.8 | 121.2 |
| Tổng cost (USD) | 0.000412 | 0.000758 | 0.000855 |
| Cost / câu đúng (USD) | 0.00041175 | 0.00003607 | 0.00003719 |
| Quality gate | FAIL (accuracy < 80%) | PASS (≥ 80%, 0 regression so với v1) | PASS (`--min-accuracy 1.0`, 0 regression so với v2) |

**Những câu v2 trả lời sai ban đầu và cách sửa:**

| ID | Keyword bị thiếu | Đã sửa gì |
|---|---|---|
| `security-02` ("JWT khác gì API key trong xác thực?") | `token`, `hết hạn`, `chữ ký` | KB không có tài liệu nào về JWT nên retrieval trả rỗng và v2 trả câu chung chung. Mình thêm entry vào `KNOWLEDGE_BASE` (`develop/utils/mock_llm.py`) với trigger `jwt`, `json web token`, `api key`, `xác thực`, nội dung so sánh API key (chuỗi cố định, không hết hạn) với JWT (token tự chứa thông tin, có chữ ký số, có thời điểm hết hạn `exp`) |
| `scaling-03` ("Kubernetes HPA scale dựa trên những chỉ số nào?") | `cpu`, `memory`, `custom metrics` | Thêm entry với trigger `hpa`, `kubernetes`, `autoscal`, `horizontal pod`, nội dung: HPA scale số pod theo CPU, memory hoặc custom metrics qua metrics adapter |

Trước khi thêm, mình kiểm tra các trigger mới chỉ xuất hiện trong đúng 2 câu hỏi này (`grep` trên golden dataset), để retrieval không lấy nhầm tài liệu mới cho câu khác và gây regression. Kết quả eval cuối: "Câu được cải thiện: 2, Câu bị regression: 0". Golden dataset giữ nguyên, không sửa.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**
- **Chất lượng:** v2 có retrieval nên accuracy tăng từ 4.3% lên 91.3%.
- **Chi phí:** prompt của v2 dài hơn vì nhét thêm context (avg tokens từ 57.7 lên 108.8), nên tổng cost tăng khoảng 84% (0.000412 → 0.000758 USD).
- **Latency:** p95 của eval tăng 36.6 ms (185.5 → 222.1 ms) do thêm bước retrieval và nhiều token hơn.

Tính theo **cost / câu đúng** thì v2 rẻ hơn v1 khoảng 11 lần (0.0000361 so với 0.000412 USD), vì v1 tốn tiền mà gần như không trả lời đúng câu nào. Vì thế "cost / câu đúng" là thước đo đúng khi so hai phiên bản: rẻ trên mỗi câu mà sai thì vẫn là lãng phí. Bản sửa KB tăng cost thêm khoảng 13% (thêm 12.4 token/câu) để đạt 100%, cost / câu đúng gần như không đổi.

### 3.1 Quality gate trong CI (chặn merge bằng exit code)

`run_eval.py` trả **exit code 0** khi quality gate PASS và **exit code 1** khi FAIL (accuracy dưới `--min-accuracy` hoặc có regression so với `--baseline`). Đã kiểm chứng: eval v1 trả `exit=1`, eval v2 và v2 sau khi sửa trả `exit=0`. CI coi exit code khác 0 là step thất bại, nên chỉ cần chạy eval như một step bắt buộc và bật **branch protection** "Require status checks to pass" cho nhánh `main`: PR làm giảm chất lượng sẽ có check đỏ và không merge được.

Ví dụ job GitHub Actions (`.github/workflows/eval.yml`):

```yaml
name: eval-quality-gate
on: [pull_request]
jobs:
  eval:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: 06-lab-complete/benchmark-observability/develop
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.11" }
      - run: pip install -r requirements.txt
      - name: Start agent v2
        run: |
          AGENT_VERSION=v2 PORT=8002 python app.py &
          for i in $(seq 1 30); do curl -sf localhost:8002/health && break; sleep 1; done
      - name: Quality gate (exit 1 → job fail → chặn merge)
        run: |
          python eval/run_eval.py --url http://localhost:8002 \
            --min-accuracy 0.8 --baseline reports/eval_v2_fixed.json \
            --out reports/eval_ci.json
```

`load_test.py` dùng được theo cùng cách để chặn khi vi phạm SLO latency (exit 1 khi p95 > `--slo-p95-ms` hoặc error rate > `--slo-error-rate`).

---

## 4. Observability stack (production)

**Tình trạng:** đã có ảnh dashboard, Jaeger và Prometheus, nhưng bằng chứng trace chi tiết và alert firing còn thiếu; xem ghi chú từng ảnh dưới đây.

### 4.1 Screenshot

- [x] [Grafana dashboard](screenshots/grafana-dashboard.png): ảnh hiển thị Golden Signals cho `POST /ask` (traffic 18.7 req/s, error rate 1.17%, p95 294.16 ms, in-flight 4, 3 instances).
- [ ] [Jaeger slow-trace screenshot](screenshots/jaeger-slow-trace.png): có danh sách 20 trace của `observable-agent`, nhưng chưa mở trace cụ thể để xác nhận trace ID và span chiếm thời gian; cần chụp lại màn hình chi tiết.
- [ ] [Jaeger error-trace screenshot](screenshots/jaeger-error-trace.png): ảnh hiện có Service (0) và ba trace của service Jaeger (`jaeger/`), không thấy trace lỗi của `observable-agent` hoặc event `exception`; cần tìm và chụp lại trace lỗi ứng dụng.
- [ ] [Prometheus alert screenshot](screenshots/prometheus-alert-firing.png): các rule `LLMCostBurnRateHigh`, `AgentHighErrorRate`, `AgentHighLatencyP95` và `AgentInstanceDown` đều đang **INACTIVE** trong ảnh; chưa chứng minh được yêu cầu alert firing.

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | Chưa có kết quả được xác nhận | Chưa đo | Error rate / requests theo status |
| B | `MOCK_SLOW_RATE=0.3` | Chưa có kết quả được xác nhận | Chưa đo | Latency p95/p99 |
| C | `LLM_MODEL=mock-llm-large` | Chưa có kết quả được xác nhận | Chưa đo | LLM cost / tokens theo model |
| D | `docker pause` 1 instance | Chưa có kết quả được xác nhận | Chưa đo | Instance up / error rate |
| E | `AGENT_VERSION=v1` | Không có alert firing theo đề bài | Không áp dụng | Version/accuracy cần kiểm tra ngoài alert runtime |

Ảnh Prometheus hiện có chỉ xác nhận các rule đang inactive, không cho biết A–D đã chạy hay thời gian firing. Không suy diễn kết quả của các thí nghiệm này từ trạng thái hiện tại.

Thí nghiệm E là regression chất lượng chứ không nhất thiết làm latency/error metric xấu đi. Phát hiện bằng quality evaluation trên golden dataset trong CI trước khi deploy, so accuracy với ngưỡng và baseline; cho job trả exit code khác 0 khi fail và đặt branch protection yêu cầu CI xanh trước khi merge.

### 4.3 Debug bằng trace

**Chưa đủ bằng chứng để điền trace ID/span:** ảnh hiện có chỉ là danh sách kết quả, không mở chi tiết trace; cần mở trace chậm nhất của `observable-agent`, ghi lại trace ID và duration từng span, rồi đối chiếu log JSON cùng `trace_id`.

Không điền giá trị ước lượng vì screenshot không hiển thị các trường đó.

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Locust headless, `-u 100 -r 10 -t 2m`, đi qua Nginx (`http://nginx`), `wait_time = between(0.5, 2)`. Số liệu của endpoint `POST /ask`. Nguồn: `benchmark-results/scale_1_stats.csv`, `benchmark-results/scale_3_stats.csv`.

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 40.03 | 460 | 3900 | 7300 | 55 / 4769 (1.15%): 47× 503, 8× 504 |
| 3 | 58.86 | 200 | 410 | 1700 | 67 / 6888 (0.97%): 67× 503 |

(Dòng Aggregated, gồm cả `GET /health`: 1 instance 43.85 RPS, p95 3800 ms; 3 instance 64.95 RPS, p95 380 ms.)

**Cách chạy:** Locust chạy bằng `docker compose -p k5-day14-observability run --rm --no-deps locust ...`. Lệnh trong CHECKPOINTS không có `--no-deps`, nên `compose run` tự khởi động lại các service phụ thuộc với `deploy.replicas: 2` trong `docker-compose.yml`. Lần chạy đầu (không có `--no-deps`) vì vậy đều chạy với 2 agent, không đúng 1 và 3 như yêu cầu. Mình đã bỏ kết quả đó và chạy lại; kiểm tra `docker compose ps agent` trước và sau mỗi lần chạy thấy đúng 1 rồi 3 agent.

**Giải thích kết quả:** Scale lên 3 instance cải thiện p95 rất rõ, **từ 3900 ms xuống 410 ms** (giảm khoảng 9,5 lần), và đưa p95 về dưới SLO 500 ms; p50 cũng giảm từ 460 xuống 200 ms. Với 1 instance, 100 user tạo ra nhiều request hơn mức một process uvicorn xử lý kịp, nên request xếp hàng trong agent: latency tăng, có cả 8 lỗi **504** do Nginx chờ quá `proxy_read_timeout 10s`. Nút thắt là **agent** (một process, mỗi container chỉ 1 worker để metric Prometheus không bị chia nhỏ), không phải Nginx. Thêm container thì Nginx chia đều tải và hàng đợi biến mất. Lỗi 503 còn lại khoảng 1% ở cả hai lần là lỗi upstream giả lập của mock LLM (`MOCK_ERROR_RATE=0.01`), scale không giảm được loại lỗi này.

RPS chỉ tăng khoảng 1,5 lần (40 → 59) chứ không gấp 3, vì **máy tạo tải đã là giới hạn**: mỗi user chờ trung bình 1,25 s giữa hai request, nên 100 user tạo được tối đa khoảng `100 / (1,25 s + latency)`. Với latency trung bình khoảng 0,24 s ở 3 instance, trần này là khoảng 67 req/s, khớp với 64,95 req/s Aggregated đo được. Như vậy 3 instance chưa bão hoà; muốn đo trần thật của hệ thống phải tăng số user Locust.

---

## 6. Kết luận

- 3 điều mình học được về benchmark & observability:
  1. Average không thể hiện trải nghiệm nhóm request chậm; p95/p99 cho thấy tải đuôi và giúp đặt SLO có ý nghĩa.
  2. Tăng concurrency không đảm bảo throughput tăng tương ứng: trong benchmark develop, RPS gần như chững lại ở 50–100 concurrency trong khi p95 tăng lên nhiều giây.
  3. Golden-dataset eval bắt regression chất lượng mà metrics latency/error không phát hiện; CI nên chặn release nếu accuracy giảm hoặc có regression.
- Nếu đưa agent này lên production thật, mình sẽ theo dõi p95/p99 và error-budget burn theo route, Redis availability/latency, queue/in-flight requests, token và chi phí theo model/user; đặt alert theo SLO và budget. Giữ label cardinality thấp, không đưa user ID, request ID hay nội dung prompt vào metric labels.
