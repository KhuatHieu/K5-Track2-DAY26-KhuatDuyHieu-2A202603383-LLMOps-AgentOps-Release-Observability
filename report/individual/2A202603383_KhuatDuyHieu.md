# Báo cáo cá nhân · Day26 Release gate — KhuatDuyHieu-2A202603383

> Mọi nhận định dẫn bằng chứng từ lần chạy của chính tôi: trace id, version/digest, metric trong report, dòng audit. Các chỗ `⟨…⟩` là phần chỉ điền được sau khi chạy có trace / thao tác trên GitHub, Langfuse.

## 1. Thông tin

- Họ tên: Khuất Duy Hiếu
- MSSV (trùng `student.yaml`): 2A202603383
- Email:26ai.hieukd@vinuni.edu.vn
- Link repository: https://github.com/KhuatHieu/K5-Track2-DAY26-KhuatDuyHieu-2A202603383-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-1c5c47760c` (20 ticket); dữ liệu cao điểm `ds-ae6c9581bf`
- Hệ điều hành / Python: Linux (Fedora, kernel 7.3) / Python 3.15.2

## 2. CP1 — Trace agent ADK

Code: `src/part1_adk_tracing.py` (TODO 2–7). Bản tóm tắt cách làm:

- TODO 2: `GoogleADKInstrumentor().instrument()` để OpenInference sinh span OTel cho agent, LLM call và tool call; Langfuse client đã đăng ký làm OTel exporter nên span đi thẳng lên Langfuse.
- TODO 3: `hello_agent` có `tools=[say_hello]` và instruction bắt buộc gọi `say_hello` trước khi trả lời.
- TODO 4: `propagate_attributes(trace_name="hello-agent-request", tags=["google-adk","cookbook"], metadata={"example":"named-trace"})`.
- TODO 5: `researcher.output_key="research_notes"`, `writer.instruction` chứa `{research_notes}` (ADK thay placeholder bằng giá trị trong session state), `Workflow(edges=[("START", researcher, writer)])`.
- TODO 6–7: `Langfuse.create_trace_id()` tạo trace id trước, truyền vào `trace_context` của span `adk-request`, rồi `create_score(name="user-feedback", value=1, data_type="NUMERIC", comment="The answer was helpful.", trace_id=...)`.

| Example | Trace id | Bằng chứng |
|---|---|---|
| 1 — tool span `say_hello` | `240abb1d491df46d1d9d4d3dfc100ee2` | `submission/evidence/cp1-trace-example1.png` |
| 2 — `hello-agent-request` (tag + metadata) | `e447ec5bb4420a9ead05f55d0d37d592` | `submission/evidence/cp1-trace-named.png` |
| 3 — `research-pipeline` (span `researcher`, `writer`, token) | `b0214d3956d6d96c09b7070d1bfba7c8` | `submission/evidence/cp1-trace-pipeline.png` |
| 4 — `adk-request` + score `user-feedback` = 1 | `d18472c7cc3a5d0c268321b325248407` (dòng `Scored trace_id` in ra) | `submission/evidence/cp1-trace-score.png` |

- Vì sao Example 2 phải dùng `run_async()`: `propagate_attributes` đặt tên/tag/metadata vào OTel context, mà context này lưu trong `contextvars` của luồng thực thi hiện tại; mọi span con chỉ nhận thuộc tính nếu được tạo **trong cùng context**. `runner.run()` là wrapper đồng bộ: nó tạo một **thread nền** với `asyncio.run(...)` riêng để chạy `run_async`, rồi chuyển event qua `queue.Queue`. Ở các bản ADK cũ (bản cookbook dùng), thread này khởi động với context rỗng nên span agent/LLM/tool không thấy tên trace, tag, metadata → trace mất thuộc tính hoặc tách thành trace rời. `async for ... in runner.run_async(...)` chạy ngay trong coroutine đang nằm trong `with propagate_attributes(...)`, nên mọi span con kế thừa thuộc tính chắc chắn.
  - Ghi chú khi đọc mã nguồn bản tôi cài (google-adk 2.16.1, `Runner.run`): bản này đã sửa bằng `create_thread(contextvars.copy_context().run, ...)` với comment "so the invocation joins the caller's OpenTelemetry trace". Tức là với bản mới, `run()` cũng mang được context, nhưng đó là chi tiết cài đặt của một API mà docstring ghi rõ "chỉ cho local testing… dùng `run_async` cho production". `run_async` là cách không phụ thuộc phiên bản. Trên Langfuse, trace Example 2 `e447ec5bb4420a9ead05f55d0d37d592` mang tên `hello-agent-request`, 2 tag `google-adk`, `cookbook` và metadata `example=named-trace`; cây span gồm `invocation [hello_app]` → `agent_run [hello_agent]` → `call_llm` / `say_hello`.

## 3. CP2 — Release unit và baseline

- Digest của v1: `sha256:417e8368e80dc27a` (`release/registry.json`, `status` → `production -> v1 sha256:417e8368e80dc27a`).
- Trường trong digest: `model`, `params`, `prompt`, `tools` (`PINNED_FIELDS`). Đây là mọi thứ quyết định output: đổi temperature, đổi một dòng prompt hay đổi tên tham số tool đều làm hành vi khác, nên phải ra digest khác. Trường mô tả (`name`, `description`, `commit_message`) không đổi hành vi nên không được làm đổi digest, nếu không thì sửa chính tả mô tả cũng tạo "version mới" giả. `compute_digest` lấy riêng các trường pinned, `json.dumps(sort_keys=True, separators=(",",":"))` để không phụ thuộc thứ tự key (cả key lồng trong `params`), rồi SHA-256 và cắt 16 hex.
- Metric baseline v1 (`submission/reports/eval-v1-417e8368.json`):

| score | category | priority | escalate | json_valid | tool_error | p95 | cost/item |
|---|---|---|---|---|---|---|---|
| 78.3% | 100.0% | **65.0%** | 70.0% | 100.0% | 0.0% | 1056 ms | $0.000064 |

- Field yếu nhất: **`priority` (65%, sai 7/20 ticket)**. Prompt v1 chỉ nói "priority là P1, P2 hoặc P3" mà không có luật nào để phân biệt. Field yếu thứ hai là `escalate` (70%): prompt không nói khi nào escalate, nên model escalate cả ticket P2 thông thường.
  - **T027** — trace `5f38b8ea4ac4841419f384392ac0b871`: "Làm sao để đổi số điện thoại trên tài khoản…" (gold P3, câu hỏi chung) → output `"priority": "P1"`. Câu hỏi tài khoản bị đẩy lên mức khẩn nhất.
  - **T007** — trace `da77cf11787810d347eaa0730f72e1fd`: ghế văn phòng giao tới bị nứt, đã trả 11.500.000 đồng (gold P1, escalate) → output `"priority": "P2"`. Hàng hỏng giá trị lớn bị hạ mức.
  - (thêm) T002 gold P2 → P3, T053 trễ 8 ngày gold P1 → P2 (trace `4baef7e5f8bbeac465de54c5b19184ad`).
  - Ảnh lọc Langfuse theo version `v1-417e8368`: `submission/evidence/cp2-langfuse-filter-v1.png`.
- Sửa `v1.yaml` sau khi đăng ký: khi thử đổi temperature trong `v1.yaml` rồi chạy `eval --label production`, CLI dừng với lỗi "File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest … khác sha256:417e8368e80dc27a trong registry. Version là bất biến…" (đã hoàn tác). Như vậy là đúng: version v1 phải luôn trỏ tới đúng thứ đã chạy production, nếu cho sửa tại chỗ thì rollback về "v1" sẽ khôi phục một thứ khác với cái đã từng được gate duyệt. Thay đổi phải thành bundle mới, digest mới, version mới; chỉ nhãn `production` là di động.

## 4. CP3 — Eval gate

Log: `submission/evidence/cp3-gate-inconclusive.txt`, `submission/evidence/cp3-gate-scratch.txt`.

- Lần INCONCLUSIVE: `eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json` rồi `gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json` → **INCONCLUSIVE** (exit 2), lý do `candidate: n=10 < min_samples=15`. Gate không chạy 5 check nào. Đáng chú ý: score của 10 ticket đầu là 73.3%, tức score_drop = 5 điểm, nếu gate bỏ qua luật bằng chứng thì sẽ ra FAIL; còn với một mẫu 10 ticket "may mắn" thì có thể ra PASS. Cả hai đều là kết luận trên dữ liệu không đủ.
- Lần thử với `scratch/v1-temp.yaml` (v1, temperature 0.2 → 0.9, digest `sha256:a20cae0b039ee835`): `eval --bundle scratch/v1-temp.yaml` rồi `gate --baseline …eval-v1-417e8368.json --candidate …eval-v1-temp-a20cae0b.json` → **FAIL** (exit 1).
  - Hỏng: `score_drop` = 0.1667 > 0.02 (score 78.3% → 61.7%; category 100% → 85%, priority 65% → 50%, escalate 70% → 50%).
  - Đạt: `json_valid_rate` 1.0, `tool_error_rate` 0.0, `p95_latency_ratio` 1.00, `cost_ratio` 1.00. Temperature không đổi số token nên latency/cost y hệt; 0.9 chưa vượt 1.0 nên JSON chưa hỏng. Lỗi chỉ lộ ra ở chất lượng.
- INCONCLUSIVE khác FAIL: FAIL là "có đủ bằng chứng và bằng chứng nói bản này tệ hơn"; INCONCLUSIVE là "không đủ bằng chứng để nói gì cả" (mẫu quá nhỏ, judge chưa chấm đủ, thiếu metric). Hành động khác nhau: FAIL thì sửa bundle; INCONCLUSIVE thì thu thêm bằng chứng (chạy đủ mẫu, chờ judge) rồi gate lại, nên `release` ghi `paused` chứ không `blocked`. Không được coi là PASS vì "không thấy lỗi" ≠ "không có lỗi": với n=10 một ticket chiếm 10 điểm %, nhiễu lớn hơn ngưỡng `score_drop_max` = 2 điểm cả 5 lần. Coi INCONCLUSIVE là PASS chính là cách bản lỗi lọt qua lúc 23h ở slide §1.
- Vì sao `score_drop` so với baseline: ngưỡng tuyệt đối (ví dụ score ≥ 60%) không bắt được bản tụt nhưng vẫn trên ngưỡng. `v1-temp` có score 61.7%, vẫn qua một ngưỡng 60%, nhưng thực ra tệ hơn production 16.7 điểm. Baseline là "thứ khách đang nhận"; câu hỏi đúng là "bản mới có làm khách tệ đi không", nên phải so tương đối trên cùng bộ ticket, cùng mock, cùng dataset version.

## 5. CP4 — Candidate và phát hành

- Sửa trong `release/bundles/v2.yaml` (digest `sha256:c1004c2daa31c56b`), nhắm vào `priority` (65%) và `escalate` (70%) tìm thấy ở CP2:
  - Thêm 3 luật `P1:`, `P2:`, `P3:` có tiêu chí cụ thể: VIP/doanh nghiệp, hàng hỏng ≥ 5.000.000 đồng, trễ ≥ 5 ngày → P1; sự cố đơn hàng cần xử lý trong ngày → P2; câu hỏi chung, đổi thông tin tài khoản, trễ < 2 ngày → P3. Nhắm vào các ca sai ở T027 (câu hỏi tài khoản thành P1) và T007/T053 (hỏng giá trị lớn, trễ 8 ngày thành P2). Kết quả: T027 đã đúng, nhưng T007, T053 **vẫn sai** ở v2 (trace `b33e92965f0643ff8b5dbef5227c128e`, `3e1b711d04d9ed9c807acbfeed8f8ad9`): luật P1 mới chỉ là mô tả, mock vẫn có xác suất sai ~10%; priority còn 3/20 ticket sai, là việc cho v3 (thêm ví dụ few-shot, đổi lại +cost).
  - Thêm luật `escalate = true khi priority là P1 hoặc khi khách dọa hủy hợp đồng/khiếu nại pháp lý; ngược lại escalate = false`. Sửa các ca escalate thừa ở T004, T006, T008, T036, T044 (đều gold P2/P3, escalate false).
  - Giữ `logix-mini`, temperature 0.2, max_tokens 256, tool schema `order_id`. Không thêm few-shot ví dụ để giữ chi phí prompt.
- Metric v1 → v2 (`release` promote, `submission/reports/rel-8b2fece733-baseline.json` / `-candidate.json`):

| Metric | v1 | v2 | Thay đổi |
|---|---|---|---|
| score | 78.3% | **93.3%** | +15.0 điểm |
| category / priority / escalate | 100% / 65% / 70% | 100% / **85%** / **95%** | 0 / +20 / +25 |
| json_valid / tool_error | 100% / 0% | 100% / 0% | — |
| p95 latency | 1056.1 ms | 1105.7 ms | ×1.047 |
| cost / item | $0.000064 | $0.000083 | ×1.297 |

- Đánh đổi: prompt dài hơn (thêm ~4 dòng luật) nên token input tăng; cost/item tăng 29.7% (ratio 1.297, giới hạn policy 2.0, còn dư nhiều) và p95 tăng 4.7% (ratio 1.047, giới hạn 1.3). Đổi lại +15 điểm score. Tôi không đổi sang `logix-pro`: đề cấm, và theo bảng giá mock, model đó đắt ~16 lần ($2.50 vs $0.15 / 1M token input) và chậm hơn (base 950 ms vs 350 ms), chắc chắn vượt `cost_ratio_max` 2.0.
- Release `paused` (`--judge-timeout 0.3`): release `rel-1c3ad69e24`, gate INCONCLUSIVE vì `judge_coverage=0.75 < 0.9` → production giữ v1. Release `promoted`: release `rel-8b2fece733`, gate PASS 5/5 check → production v2. Evidence: `submission/evidence/cp4-release-paused.txt`, `cp4-release-promoted.txt`, report `submission/reports/rel-8b2fece733-{baseline,candidate,gate}.json` (paused: `rel-1c3ad69e24-*.json`).
- PR có check `eval-gate` xanh: https://github.com/KhuatHieu/K5-Track2-DAY26-KhuatDuyHieu-2A202603383-LLMOps-AgentOps-Release-Observability/pull/3 (run https://github.com/KhuatHieu/K5-Track2-DAY26-KhuatDuyHieu-2A202603383-LLMOps-AgentOps-Release-Observability/actions/runs/48981297306: 13 test pass, gate PASS 5/5) — ảnh `submission/evidence/cp4-pr-green.png`. (PR #1 là PR v2 ban đầu đã merge vào `main`; lúc đó Actions của fork chưa bật nên không có check, xem mục 8.)
- So sánh trace v1 và v2 trên cùng ticket **T027**: v1 `5f38b8ea4ac4841419f384392ac0b871` trả `P1` (sai), v2 `ca5ffbd0b53c4377492fd3bcb8118f54` trả `P3` (đúng) — ảnh `submission/evidence/cp4-trace-v1-vs-v2.png`.

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline** (giờ theo audit log, UTC):

| Giờ | Sự kiện | Release id |
|---|---|---|
| 13:43 (20:43 GMT+7) | Đồng nghiệp đẩy `v3-hotfix.yaml` ("Tăng độ sáng tạo cho phần summary gửi khách"), PR #4 → `eval-gate` **fail** | — |
| 13:43:04 | `release --candidate v3-hotfix.yaml` → **BLOCKED**, production giữ v2 | `rel-387c264d6a` |
| 13:43:08 | Sales ép lên: override `emergency-promotion-v1`, ticket `INC-2612` → **OVERRIDE-PROMOTED**, production v3 | `rel-0ae4095171` |
| 13:43 | `eval --label production` quan sát production v3: score 63.3%, json_valid 85% (`submission/reports/eval-v3-hotfix-b6a78dff.json`, version `v3-b6a78dff` trên Langfuse) → regression | — |
| 13:43:11 | `rollback --to-version 2` → **ROLLED-BACK**, production v2 | `rel-93316d35cb` |

(Giờ UTC theo `release/audit_log.jsonl`. Các bước chạy liền nhau trong vài giây; trong sự cố thật, khoảng giữa override và rollback là thời gian khách chịu regression.)

- **Thay đổi trong hotfix** (`diff --a v2.yaml --b v3-hotfix.yaml`, `submission/evidence/cp5-diff.txt`): chỉ một trường pinned khác là `params`: `temperature 0.2 → 1.3`. Prompt, model, tools giữ nguyên. Digest `sha256:c1004c2daa31c56b` → `sha256:b6a78dff3bf36319`, đăng ký thành v3.
- **Nguyên nhân gốc**: temperature 1.3 làm decoding quá ngẫu nhiên. Mục đích của commit là summary "sáng tạo" hơn, nhưng summary và các trường phân loại sinh ra cùng một lượt với cùng một temperature, nên cả JSON lẫn nhãn đều hỏng theo. Chuỗi bằng chứng:
  1. `diff`: chỉ đổi temperature 0.2 → 1.3.
  2. Trace (lọc version `cand-b6a78dff` trên Langfuse):
     - **T002** `bbf1cfc9fb07c807bd5213be3ae48b8b` (lần release bị chặn; lần quan sát production sau override: `ba179fd603f9df6d123f3832d4e8e3ff`): output `{"category": "sai_dia_chi", "priority": P3", …}` — thiếu dấu `"` mở trước `P3`, JSON không parse được, generation có level WARNING "JSON không hợp lệ (finish_reason=stop)". `finish_reason=stop` cho thấy không phải bị cắt do max_tokens mà là sinh sai token.
     - **T042** `626c2dd9c4eac63d412c62ce6e9343da` (sau override: `f38ad8577e6d2f6e038e83ee7e93b72d`): `"priority": P3"` — cùng kiểu hỏng; T008 `414d117ffec8616fdfd16756dfd1e3cc` cũng vậy (3/20 ticket JSON hỏng).
     - **T036** `79d2326d947608a686b5465767b636f5`: JSON hợp lệ nhưng `category` "hoan_tien" bị đổi thành "giao_tre" — nhãn bị xáo dù prompt có định nghĩa đầy đủ (v2 đúng 100% category).
  3. Gate (`submission/reports/rel-387c264d6a-gate.json`): 2/5 check hỏng — `json_valid_rate` = 0.85 < 0.95 và `score_drop` = 0.30 > 0.02 (score 93.3% → 63.3%; category 100% → 65%, priority 85% → 60%, escalate 95% → 65%). `tool_error_rate` 0, `p95_latency_ratio` 1.00, `cost_ratio` 1.00 đều đạt, nên cost/latency không tiết lộ được lỗi.
- **Nếu policy chỉ có ngưỡng tuyệt đối** (`json_valid_rate ≥ 0.95`, `tool_error_rate ≤ 0.05`): hotfix của tôi **vẫn bị bắt**, nhưng chỉ nhờ JSON hỏng (3/20 ticket, 85% < 95%). Với 20 ticket, mỗi ticket là 5 điểm %, nên chỉ cần 2 ticket hỏng ít hơn (95%) là lọt. Phần lớn thiệt hại (−30 điểm score) không có check tuyệt đối nào nhìn thấy. Để kiểm chứng, tôi chạy `scratch/v2-temp1.yaml` (v2, temperature 1.0): json_valid **100%**, tool_error 0% → qua hết ngưỡng tuyệt đối, nhưng score 81.7% (−11.6 điểm so với v2; category 85%, priority 75%, escalate 85%). Policy chỉ tuyệt đối sẽ **PASS** bản này; check `score_drop` mới chặn được (`submission/evidence/cp5-absolute-only-v2-temp1.txt`).
- **Override**: reason "Sales yêu cầu phát hành summary 'sáng tạo' ngay trong tối; chấp nhận rủi ro tạm thời, theo dõi và sẵn sàng rollback", ticket `INC-2612`. Audit ghi đủ `decision=FAIL`, `action=override-promoted`, `override={name, reason, ticket}`, actor, digest — người sau biết ai ép lên, vì sao, gate đã nói gì. Override nên được kiểm soát:
  - Chỉ cho các tên override có trong `allowed_overrides` của policy (đã cài: tên lạ → ValueError, không ghi audit, không promote), bắt buộc reason + ticket không rỗng.
  - Cần người thứ hai phê duyệt (không phải người đẩy hotfix), giới hạn người được dùng (CODEOWNERS / GitHub environment protection).
  - Override có thời hạn: tự động mở incident, bắt buộc chạy `eval --label production` ngay sau và rollback nếu metric dưới baseline; báo cáo số lần override định kỳ.
  - Override không bao giờ được dùng cho FAIL do `json_valid_rate`/`tool_error_rate` (hỏng hệ thống cứng), chỉ cho trường hợp đánh đổi chất lượng có chủ đích.
- **Rollback**: `python src/run.py rollback --to-version 2 --reason "Regression sau override: json_valid 85%, score 63.3% (v2: 93.3%); quay về v2" --ticket INC-2612` (release `rel-93316d35cb`). Thời gian chạy **0.63 s** (đo bằng `date` quanh lệnh, gồm cả việc dời nhãn trên Langfuse Prompt Management) (`submission/evidence/cp5-rollback.txt`). Cần: số version đích (v2, đã biết từ registry/audit), reason, ticket. Nhanh hơn rollback code vì chỉ dời nhãn `production` trong registry sang một version bất biến đã từng PASS gate: không build, không chạy lại eval, không deploy, không revert commit; v2 có digest `sha256:c1004c2daa31c56b` nên chắc chắn khôi phục đúng thứ đã chạy. Rollback code phải revert → CI → build → deploy, mất hàng chục phút, và nếu ai đó đã sửa file bundle thì "bản cũ" chưa chắc giống bản đã chạy.
- **Phòng ngừa**:
  - Bật branch protection: check `eval-gate` là required, PR bundle phải có reviewer thứ hai; không ai merge/release được bundle FAIL.
  - Tách temperature theo nhiệm vụ: nếu cần summary "sáng tạo", sinh summary ở một lượt riêng thay vì tăng temperature cho cả lượt phân loại. Có thể thêm check tuyệt đối `params.temperature ≤ 0.7` cho bundle phân loại.
  - Tăng cỡ mẫu eval (20 ticket thì 1 ticket = 5 điểm) để `score_drop_max` 2 điểm có ý nghĩa thống kê.
  - Sau mọi override: tự động chạy eval production + cảnh báo trên Langfuse theo version, rollback tự động nếu `score` < baseline − 2 điểm.
- PR có check `eval-gate` đỏ: https://github.com/KhuatHieu/K5-Track2-DAY26-KhuatDuyHieu-2A202603383-LLMOps-AgentOps-Release-Observability/pull/4 (không merge; run https://github.com/KhuatHieu/K5-Track2-DAY26-KhuatDuyHieu-2A202603383-LLMOps-AgentOps-Release-Observability/actions/runs/48981305582: test pass, gate FAIL `json_valid_rate` 0.85, `score_drop` 0.30) — ảnh `submission/evidence/cp5-pr-red.png`.

## 7. Bonus

- **B1 — Canary** (`src/lab/canary.py`, `tests/test_my_canary.py`, 4 test):
  - `test_ramp_up_does_not_move_open_sessions`: mở 400 session ở 5%, tăng lên 25% rồi 50%; mọi session giữ nguyên cohort. Test tự kiểm có session ở bucket 5–49 (sẽ bị chuyển nếu bốc lại).
  - `test_new_sessions_follow_current_percent`: session mới chia theo tỉ lệ hiện tại.
  - `test_abort_drains_canary_and_routes_new_sessions_to_stable`: `abort()` trả đúng danh sách session canary (đã sort) để drain, session canary đang mở không bị đổi giữa chừng, mọi session mới (kể cả bucket thấp) đi stable, set lại percent sau abort cũng không mở lại canary.
  - `test_end_session_releases_assignment`.
  - Đã thử đột biến: bỏ phần "session đã gán thì trả cohort cũ" (bốc lại mỗi lượt theo bucket < percent hiện tại) → 2 test fail.
  - Vì sao hash ổn định theo `session_id` vẫn chưa đủ: hash chỉ cố định **bucket** (ví dụ 17), còn quyết định là `bucket < percent`. Khi tăng 5% → 25%, session có bucket 17 đang ở stable sẽ thành canary ở lượt kế tiếp, ticket đổi bundle giữa hội thoại (prompt/tool khác, câu trả lời mâu thuẫn, trace lẫn hai version nên không quy được lỗi cho bundle nào). Phải lưu cohort lúc mở session và dùng lại tới khi đóng; tỉ lệ mới chỉ áp cho session mới. Tương tự khi abort: không ép session canary sang stable giữa chừng mà drain có kiểm soát.
- **B2 — Drift** (`src/lab/drift.py`, `submission/evidence/b2-drift.txt`):
  - PSI = **1.2788 → drift** (ngưỡng > 0.2). Lệch chủ yếu do `giao_tre` 20% → 57.5% và `hang_hong` 45% → 5% (mùa cao điểm: giao trễ tăng vọt).
  - Production v2 trên dữ liệu cao điểm (`submission/reports/eval-v2-peak.json`): score 93.3% → **88.3%**, category 100% → 85%; priority 85%, escalate 95% không đổi; p95 1106 → 1134 ms. Bundle không đổi (cùng digest `sha256:c1004c2daa31c56b`) nhưng metric giảm 5 điểm: drift đầu vào đủ làm chất lượng đổi, nên regression không phải lúc nào cũng do release.
  - Ngưỡng cảnh báo đề xuất: PSI tính trên cửa sổ đủ lớn (≥ 200 ticket/ngày, không dùng 20 ticket vì 1 ticket = 5% dễ báo động giả); `watch` khi PSI 0.1–0.2 ở 2 cửa sổ liên tiếp, `alert` khi PSI > 0.2 **và** metric online (json_valid, tỉ lệ escalate, feedback) lệch khỏi baseline; mùa cao điểm đã biết trước thì dùng baseline theo mùa (so với peak năm trước) để không báo động giả. Drift chỉ là tín hiệu để chạy lại eval trên dữ liệu mới, không phải lý do tự rollback.

## 8. Khó khăn và cách xử lý

- ⟨Bổ sung lỗi bạn tự gặp khi cài Langfuse/Gemini nếu có.⟩
- GitHub Actions lúc đầu không chạy sự kiện `pull_request` trên repo (repo là fork, workflow chưa được bật trong tab Actions): PR #1 (v2) và #2 (hotfix) không hiện check dù đã reopen, push thêm commit. Tôi chạy gate bằng `workflow_dispatch` trên đúng nhánh (v2 success, v3 failure), rồi sau khi bật Actions cho fork, mở lại 2 PR bằng chứng #3 (nền: production v1, thêm v2 → xanh) và #4 (nền: production v2, thêm v3-hotfix → đỏ).
- Lần chạy CP2–CP5 đầu tiên không có trace (chưa có key Langfuse). Sau khi có key, tôi xóa `registry.json`, `audit_log.jsonl`, `submission/reports/*` và chạy lại toàn bộ bằng lệnh CLI (không sửa tay), nên mọi report hiện tại có `traced: true`.
- Langfuse Cloud đã bỏ API v3 `GET /api/public/traces` (từ 16/11/2026, trả 410). Để lấy trace id của CP1 tôi dùng `GET /api/public/v2/observations` rồi nhóm theo `traceId`.
- Máy không có Python 3.11, chỉ có 3.15.2; `pip install -r requirements.txt` vẫn cài được google-adk 2.16.1, langfuse 4.18.0, test chạy bình thường.
- API ADK 2.x dùng `Workflow(edges=...)` thay cho `SequentialAgent` của cookbook cũ: đọc `google/adk/workflow/_graph.py` thấy một edge có thể là tuple chuỗi `("START", researcher, writer)`.
- Để không làm bẩn `registry.json`/`audit_log.jsonl` (append-only, không được sửa tay) khi thử thiết kế v2, tôi chạy thử toàn bộ quy trình bằng `--no-trace` trên một bản sao repo, rồi mới chạy thật có trace trên repo.

## 9. Tự đánh giá

- Điểm tự chấm theo `RUBRIC.md`: ⟨C1 …/10, C2 …/15, C3 …/25, C4 …/20, C5 …/20, C6 …/10, bonus …/10⟩
- Điều học được nhiều nhất: ⟨điền⟩

## 10. Tài liệu tham khảo

- Langfuse Cookbook "Observability for Google ADK"; tài liệu Langfuse Python SDK v4 (`propagate_attributes`, `create_trace_id`, `create_score`); mã nguồn google-adk 2.16 (`google.adk.workflow`).
- Slide Day26 §1–§5.
- Công cụ AI: Claude Code (Claude), dùng để ⟨điền: đọc đề, cài `compute_digest`/`decide`/`decide_and_record`/bonus, chạy lệnh, soạn nháp báo cáo⟩. Tôi đã đọc lại và chạy kiểm chứng mọi số liệu trong báo cáo.
