# access-control

[![CI](https://github.com/Tynab/access-control/actions/workflows/ci.yml/badge.svg)](https://github.com/Tynab/access-control/actions/workflows/ci.yml)

Demo **kiểm soát quyền truy cập cho RAG** (Retrieval-Augmented Generation): trước khi một tài liệu được đưa vào ngữ cảnh trả lời, backend kiểm tra tenant, phòng ban, mức mật và vai trò của người hỏi. Giao diện **Access Control Lens** cho thấy tài liệu nào được phép, tài liệu nào bị chặn và vì sao, và mỗi lần hỏi đều được ghi vào audit log.

- **Backend** (`access-control-be/`): FastAPI, SQLAlchemy (SQLite hoặc PostgreSQL), JWT.
- **Frontend** (`access-control-fe/`): Next.js 16, React 19, Tailwind CSS 4.

> Đây là bản demo. Đăng nhập demo cấp token cho bất kỳ user nào trong danh sách mà không cần mật khẩu, và phần "trả lời" chỉ ghép đoạn trích từ tài liệu được phép, chưa gọi mô hình ngôn ngữ.

## Cách hoạt động

```
Câu hỏi + token ─▶ xác thực JWT ─▶ chỉ lấy tài liệu cùng tenant ─▶ xếp hạng theo từ khoá
                                                                       │
             audit log ◀── trả lời từ tài liệu được phép ◀── policy: allow / deny từng tài liệu
```

Quy tắc trong `app/policy.py`, xét theo thứ tự:

| Thứ tự | Điều kiện | Kết quả | Mã lý do |
|---|---|---|---|
| 1 | Tài liệu thuộc tenant khác | Chặn | `TENANT_MISMATCH` |
| 2 | Người hỏi có vai trò `tenant_admin` | Cho phép | `TENANT_ADMIN` |
| 3 | `classification = public` | Cho phép | `PUBLIC_SAME_TENANT` |
| 4 | `classification = internal` | Cho phép nếu cùng phòng ban | `SAME_DEPARTMENT` / `DEPARTMENT_MISMATCH` |
| 5 | Người hỏi có tên trong `allowed_users` | Cho phép | `EXPLICIT_USER_GRANT` |
| 6 | Người hỏi có vai trò trong `allowed_roles` | Cho phép | `ROLE_MATCH` |
| 7 | Còn lại (`confidential`, `restricted`) | Chặn | `INSUFFICIENT_ROLE` |

Tài liệu của tenant khác bị loại **trước** khi xếp hạng, nên không bao giờ xuất hiện trong kết quả. Với tài liệu bị chặn trong cùng tenant, API chỉ trả tên và lý do, không trả điểm hay đoạn trích, để người dùng không dò được nội dung.

Đặt `SHOW_DENIED_DOCUMENTS=false` để ẩn luôn tên tài liệu bị chặn: người thường chỉ thấy **số** tài liệu bị chặn (`denied_count`), còn `tenant_admin` vẫn thấy đủ. Audit log luôn ghi đủ danh sách bị chặn, nhưng chỉ `tenant_admin` đọc được danh sách đó khi công tắc này tắt.

## Chạy nhanh

Cần Python 3.12 trở lên và Node.js 20.9 trở lên.

### 1. Backend

```bash
cd access-control-be
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # tuỳ chọn, xem phần Cấu hình
uvicorn app.main:app --reload --port 8000
```

Không đặt `DATABASE_URL` thì backend dùng SQLite tại `access-control-be/data/local.db`. Tài liệu API: http://localhost:8000/docs

### 2. Frontend

```bash
cd access-control-fe
cp .env.example .env.local         # NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
npm ci
npm run dev
```

Mở http://localhost:3000, chọn một demo user, bấm **Sign in demo**, rồi **Retrieve safely**.

### Chạy với PostgreSQL bằng Docker

```bash
docker compose up --build          # PostgreSQL ở cổng 5433, API ở cổng 8000
```

Sau đó chạy frontend như bước 2. Muốn chạy backend ngoài Docker mà dùng PostgreSQL này, đặt `DATABASE_URL=postgresql+psycopg://rag:rag_local_only@localhost:5433/rag_security`.

## Cấu hình backend

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DATABASE_URL` | SQLite `data/local.db` | Chuỗi kết nối SQLAlchemy |
| `JWT_SECRET` | khoá ngẫu nhiên mỗi lần khởi động | Khoá ký token. Đặt giá trị dài và ngẫu nhiên khi triển khai |
| `TOKEN_TTL_MINUTES` | `120` | Thời hạn token |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Origin được gọi API từ trình duyệt |
| `DEMO_LOGIN_ENABLED` | `true` | Tắt `/users` và `/auth/demo-login` khi đặt `false` |
| `SHOW_DENIED_DOCUMENTS` | `true` | Đặt `false` để người không phải `tenant_admin` chỉ thấy số tài liệu bị chặn |
| `CHUNKS_PATH` | `access-control-be/data/chunks.jsonl` | File trang PDF do `scripts/ingest_pdfs.py` tạo. Có file thì API tìm theo trang |
| `DATASET_DIR` | `access-control-be/sample_data` | Thư mục chứa dữ liệu |

Tạo `JWT_SECRET`: `python -c "import secrets; print(secrets.token_urlsafe(48))"`

## API

| Method | Đường dẫn | Xác thực | Mô tả |
|---|---|---|---|
| GET | `/health` | Không | Trạng thái, số tài liệu, số user, loại database |
| GET | `/users` | Không (chỉ khi bật demo login) | Danh sách demo user |
| POST | `/auth/demo-login` | Không (chỉ khi bật demo login) | `{"user_id": "an.finance"}` → token |
| POST | `/ask` | `Authorization: Bearer <token>` | `{"question": "..."}` → câu trả lời, tài liệu được phép/bị chặn, audit event |
| GET | `/audit?limit=30` | `Authorization: Bearer <token>` | Audit log: `tenant_admin` xem cả tenant, người khác chỉ xem của mình |

Phản hồi của `/ask` có `denied_count` (số tài liệu bị chặn) và, với tài liệu đọc từ PDF, `page` trên từng tài liệu được phép.

`/ask` vẫn nhận `token` trong body để tương thích client cũ, nhưng nên dùng header.

## Dữ liệu mẫu

`access-control-be/sample_data/` gồm hai công ty giả lập, Nova và Orion:

- `users.json`: 6 demo user.
- `document_manifest.json`: 7 tài liệu với `tenant_id`, `department`, `classification`, `allowed_roles`, `allowed_users`.
- `documents/*.md`: nội dung tài liệu.

| User | Tenant | Phòng ban | Vai trò | Thử gì |
|---|---|---|---|---|
| `an.finance` | nova | finance | employee | Bị chặn khỏi kế hoạch thưởng mật |
| `mai.finance.manager` | nova | finance | finance_manager | Xem được kế hoạch thưởng và khung lương (cấp quyền riêng) |
| `lan.hr` | nova | hr | employee | Bị chặn khỏi khung lương |
| `binh.hr.manager` | nova | hr | hr_manager | Xem được khung lương |
| `tuan.nova.admin` | nova | it | tenant_admin | Xem mọi tài liệu của Nova và toàn bộ audit của Nova |
| `hoa.orion.finance` | orion | finance | finance_manager | Không bao giờ thấy tài liệu của Nova |

Dùng dữ liệu của riêng bạn: tạo thư mục cùng cấu trúc và đặt `DATASET_DIR`.

### Dùng tài liệu PDF

```bash
cd access-control-be
python scripts/ingest_pdfs.py --pdf-dir /duong/dan/toi/pdf   # file đặt tên <document_id>.pdf
```

Script tách mỗi trang PDF thành một dòng trong `data/chunks.jsonl`. Khởi động lại API, khi đó:

- API tìm theo từng trang, lấy đoạn trích từ trang khớp nhất và hiện số trang trên thẻ tài liệu.
- Tài liệu không có PDF vẫn dùng file `.md` như cũ, nên có thể chuyển dần từng tài liệu.
- Quyền truy cập (tenant, phòng ban, mức mật, vai trò) **luôn lấy từ manifest**, không lấy từ file chunk, nên một file chunk cũ không thể mở rộng quyền của ai.

Với Docker, gắn file vào container và đặt `CHUNKS_PATH`, ví dụ `-v ./data/chunks.jsonl:/app/data/chunks.jsonl:ro`.

## Kiểm thử

```bash
cd access-control-be && python -m pytest -q
cd access-control-fe && npm run build && npm run typecheck
```

GitHub Actions chạy test backend trên SQLite và PostgreSQL, build frontend, kiểm tra lỗ hổng npm và build Docker image cho mỗi push và pull request.

## Cấu trúc

```
access-control-be/
  app/
    main.py          khởi tạo FastAPI, CORS, đồng bộ catalog vào database
    api.py           các endpoint
    auth.py          tạo và kiểm tra JWT
    policy.py        quy tắc allow/deny
    retrieval.py     xếp hạng theo từ khoá, theo trang khi có PDF
    services.py      ghép tenant filter, xếp hạng, policy, câu trả lời, audit
    catalog.py       đọc users, manifest và trang PDF
    repositories.py  database: catalog và audit log
  sample_data/       dữ liệu demo
  scripts/           công cụ phụ
  tests/             pytest
access-control-fe/
  app/               trang Next.js
  lib/api.ts         client gọi API
docker-compose.yml   PostgreSQL + API
```
