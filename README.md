# access-control

[![CI](https://github.com/Tynab/access-control/actions/workflows/ci.yml/badge.svg)](https://github.com/Tynab/access-control/actions/workflows/ci.yml)

Demo **kiểm soát quyền truy cập cho RAG** (Retrieval-Augmented Generation): trước khi một tài liệu được đưa vào ngữ cảnh trả lời, backend kiểm tra tenant, phòng ban, mức mật và vai trò của người hỏi. Giao diện **Access Control Lens** cho thấy tài liệu nào được phép, tài liệu nào bị chặn và vì sao, và mỗi lần hỏi đều được ghi vào audit log.

- **Backend** (`access-control-be/`): FastAPI, SQLAlchemy (SQLite hoặc PostgreSQL), JWT.
- **Frontend** (`access-control-fe/`): Next.js 16, React 19, Tailwind CSS 4.

> Đây là bản demo. Mặc định bật **đăng nhập demo**: ai gọi được API cũng đăng nhập được thành bất kỳ user nào, kể cả `tenant_admin`, mà không cần mật khẩu. Khi đưa lên máy chủ, hãy tắt demo login và đặt mật khẩu cho user (xem [Đăng nhập bằng mật khẩu](#đăng-nhập-bằng-mật-khẩu)). Phần "trả lời" chỉ ghép đoạn trích từ tài liệu được phép, chưa gọi mô hình ngôn ngữ.

## Cách hoạt động

```
Câu hỏi + token ─▶ xác thực JWT ─▶ chỉ lấy tài liệu cùng tenant ─▶ policy: allow / deny từng tài liệu
                                                                       │
     audit log ◀── trả lời từ tài liệu được phép ◀── xếp hạng nội dung (chỉ tài liệu được phép)
```

Quy tắc trong `app/policy.py`, xét theo thứ tự:

| Thứ tự | Điều kiện | Kết quả | Mã lý do |
|---|---|---|---|
| 1 | Tài liệu thuộc tenant khác | Chặn | `TENANT_MISMATCH` |
| 2 | `classification` không thuộc `public`, `internal`, `confidential`, `restricted` | Chặn | `UNKNOWN_CLASSIFICATION` |
| 3 | `classification = public` | Cho phép | `PUBLIC_SAME_TENANT` |
| 4 | Người hỏi có tên trong `allowed_users` | Cho phép | `EXPLICIT_USER_GRANT` |
| 5 | Người hỏi có vai trò trong `allowed_roles` | Cho phép | `ROLE_MATCH` |
| 6 | `classification = restricted` (chỉ người được cấp riêng) | Chặn, kể cả `tenant_admin` | `NEED_TO_KNOW` |
| 7 | Người hỏi có vai trò `tenant_admin` | Cho phép | `TENANT_ADMIN` |
| 8 | `classification = internal` | Cho phép nếu cùng phòng ban | `SAME_DEPARTMENT` / `DEPARTMENT_MISMATCH` |
| 9 | Còn lại (`confidential`) | Chặn | `INSUFFICIENT_ROLE` |

Tóm lại: `internal` mở cho cả phòng ban và cho người hoặc vai trò được cấp thêm; `confidential` chỉ người hoặc vai trò được cấp, cộng `tenant_admin`; `restricted` chỉ người hoặc vai trò được cấp, **không** tự động mở cho `tenant_admin`.

### Vì sao không dò được nội dung tài liệu bị chặn

- Tài liệu của tenant khác bị loại **trước** mọi bước khác, nên không bao giờ xuất hiện hay được đếm.
- Quyền được quyết định **trước** khi đọc nội dung: chỉ tài liệu được phép mới được xếp hạng theo nội dung.
- Tài liệu bị chặn chỉ hiện khi câu hỏi nhắc tới **tên** của nó (tên vốn là thông tin được hiển thị), kèm lý do, không có điểm hay đoạn trích. Vì vậy hỏi một từ chỉ có trong nội dung tài liệu mật không làm thay đổi kết quả.
- `/ask` giới hạn số lần hỏi mỗi phút cho từng user (`ASK_RATE_LIMIT_PER_MINUTE`).

Đặt `SHOW_DENIED_DOCUMENTS=false` để ẩn luôn tên tài liệu bị chặn: người thường chỉ thấy số tài liệu trong công ty mà họ không được đọc (`denied_count`, như nhau với mọi câu hỏi), còn `tenant_admin` vẫn thấy đủ. Audit log luôn ghi đủ danh sách bị chặn, nhưng chỉ `tenant_admin` đọc được danh sách đó khi công tắc này tắt.

Tìm kiếm chuẩn hoá tiếng Việt về dạng NFC (chữ gõ hoặc chép từ macOS, PDF ở dạng tổ hợp vẫn khớp) và khớp theo nguyên từ.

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
P=$(openssl rand -hex 16); printf 'POSTGRES_PASSWORD=%s\nPGPASSWORD=%s\n' "$P" "$P" > .env   # chỉ cần lần đầu
docker compose up --build          # PostgreSQL ở 127.0.0.1:5433, API ở 127.0.0.1:8000
```

Sau đó chạy frontend như bước 2. Hai cổng chỉ mở trên máy của bạn. Compose không có mật khẩu database mặc định, nên dòng đầu tạo file `.env` (đã nằm trong `.gitignore`) chứa một mật khẩu ngẫu nhiên, dùng cho cả database (`POSTGRES_PASSWORD`) lẫn API (`PGPASSWORD`). Nếu bạn đã chạy compose trước bản này, database cũ vẫn giữ mật khẩu cũ: ghi mật khẩu đó vào cả hai dòng của `.env`, hoặc xoá dữ liệu cũ bằng `docker compose down -v`. Muốn chạy backend ngoài Docker mà dùng PostgreSQL này, đặt `DATABASE_URL=postgresql+psycopg://rag:<mật khẩu trong .env>@localhost:5433/rag_security`.

## Cấu hình backend

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DATABASE_URL` | SQLite `data/local.db` | Chuỗi kết nối SQLAlchemy |
| `JWT_SECRET` | khoá ngẫu nhiên mỗi lần khởi động | Khoá ký token. Đặt giá trị dài và ngẫu nhiên khi triển khai |
| `TOKEN_TTL_MINUTES` | `120` | Thời hạn token |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Origin được gọi API từ trình duyệt |
| `DEMO_LOGIN_ENABLED` | `true` | Tắt `/users` và `/auth/demo-login` khi đặt `false` |
| `SHOW_DENIED_DOCUMENTS` | `true` | Đặt `false` để người không phải `tenant_admin` chỉ thấy số tài liệu họ không được đọc |
| `ASK_RATE_LIMIT_PER_MINUTE` | `30` | Số lần `/ask` mỗi phút cho một user (`0` là không giới hạn) |
| `LOGIN_RATE_LIMIT_PER_MINUTE` | `10` | Số lần đăng nhập mỗi phút cho một địa chỉ IP và cho một tài khoản |
| `AUDIT_RETENTION_DAYS` | `90` | Xoá audit cũ hơn số ngày này (`0` là giữ mãi) |
| `AUDIT_STORE_QUESTIONS` | `true` | Đặt `false` để audit chỉ lưu quyết định, không lưu nội dung câu hỏi |
| `CATALOG_CHECK_SECONDS` | `2` | Bao lâu kiểm tra một lần xem file dữ liệu có đổi không để nạp lại |
| `CHUNKS_PATH` | `access-control-be/data/chunks.jsonl` | File trang PDF do `scripts/ingest_pdfs.py` tạo. Có file thì API tìm theo trang |
| `DATASET_DIR` | `access-control-be/sample_data` | Thư mục chứa dữ liệu |

Tạo `JWT_SECRET`: `python -c "import secrets; print(secrets.token_urlsafe(48))"`

Giới hạn tần suất được đếm trong bộ nhớ của từng tiến trình API. Nếu chạy nhiều tiến trình hoặc nhiều máy, hãy đặt thêm giới hạn ở reverse proxy.

### Đăng nhập bằng mật khẩu

1. Tạo hash: `python scripts/hash_password.py` (nhập mật khẩu ít nhất 12 ký tự, không hiện trên màn hình).
2. Thêm `"password_hash": "pbkdf2_sha256$..."` vào user đó trong `users.json`. API tự nạp lại, không cần khởi động lại.
3. Đặt `DEMO_LOGIN_ENABLED=false`. Giao diện tự chuyển sang ô tài khoản và mật khẩu.

User đã có mật khẩu thì không đăng nhập demo được nữa, kể cả khi demo login còn bật. Hash không bao giờ xuất hiện trong phản hồi API. Với hệ thống thật nhiều người dùng, nên thay phần này bằng đăng nhập SSO (OIDC) của công ty.

## API

| Method | Đường dẫn | Xác thực | Mô tả |
|---|---|---|---|
| GET | `/health` | Không | Trạng thái, số tài liệu, số user, loại database |
| GET | `/auth/options` | Không | Cách đăng nhập đang bật: `{"demo_login": true, "password_login": false}` |
| GET | `/users` | Không (chỉ khi bật demo login) | Danh sách demo user (không gồm user có mật khẩu) |
| POST | `/auth/demo-login` | Không (chỉ khi bật demo login) | `{"user_id": "an.finance"}` → token |
| POST | `/auth/login` | Không | `{"user_id": "...", "password": "..."}` → token. Sai thì trả 401 |
| POST | `/ask` | `Authorization: Bearer <token>` | `{"question": "..."}` → câu trả lời, tài liệu được phép/bị chặn, audit event |
| GET | `/audit?limit=30` | `Authorization: Bearer <token>` | Audit log: `tenant_admin` xem cả tenant, người khác chỉ xem của mình |

Phản hồi của `/ask` có `denied_count` và, với tài liệu đọc từ PDF, `page` trên từng tài liệu được phép. Vượt giới hạn tần suất thì API trả 429 kèm header `Retry-After`.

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
| `tuan.nova.admin` | nova | it | tenant_admin | Xem mọi tài liệu của Nova trừ khung lương (`restricted`), và toàn bộ audit của Nova |
| `hoa.orion.finance` | orion | finance | finance_manager | Không bao giờ thấy tài liệu của Nova |

Dùng dữ liệu của riêng bạn: tạo thư mục cùng cấu trúc và đặt `DATASET_DIR`. Sửa `users.json`, manifest, tài liệu hoặc file chunk thì API tự nạp lại sau vài giây. Nếu file mới bị lỗi (JSON hỏng, thiếu trường, `classification` sai), API giữ dữ liệu cũ và ghi lỗi vào log.

### Dùng tài liệu PDF

```bash
cd access-control-be
python scripts/ingest_pdfs.py --pdf-dir /duong/dan/toi/pdf   # file đặt tên <document_id>.pdf
```

Script tách mỗi trang PDF thành một dòng trong `data/chunks.jsonl`. API tự nạp file này, khi đó:

- API tìm theo từng trang, lấy đoạn trích từ trang khớp nhất và hiện số trang trên thẻ tài liệu.
- Tài liệu không có PDF vẫn dùng file `.md` như cũ, nên có thể chuyển dần từng tài liệu.
- Quyền truy cập (tenant, phòng ban, mức mật, vai trò) **luôn lấy từ manifest**, không lấy từ file chunk, nên một file chunk cũ không thể mở rộng quyền của ai.

Với Docker, gắn file vào container và đặt `CHUNKS_PATH`, ví dụ `-v ./data/chunks.jsonl:/app/data/chunks.jsonl:ro`.

## Kiểm thử

```bash
cd access-control-be && ruff check . && python -m pytest -q
cd access-control-fe && npm run lint && npm run typecheck && npm test && npm run build
```

GitHub Actions chạy ruff và test backend trên SQLite và PostgreSQL, lint, test và build frontend, kiểm tra lỗ hổng của thư viện Python và npm, và build Docker image cho mỗi push và pull request. Các action được ghim theo commit SHA.

## Cấu trúc

```
access-control-be/
  app/
    main.py          khởi tạo FastAPI, CORS, đồng bộ catalog vào database
    api.py           các endpoint
    auth.py          tạo và kiểm tra JWT
    passwords.py     hash và kiểm tra mật khẩu (PBKDF2)
    ratelimit.py     giới hạn số yêu cầu mỗi phút
    policy.py        quy tắc allow/deny
    retrieval.py     xếp hạng theo từ khoá, theo trang khi có PDF
    services.py      ghép tenant filter, xếp hạng, policy, câu trả lời, audit
    catalog.py       đọc users, manifest và trang PDF, tự nạp lại khi file đổi
    repositories.py  database: catalog và audit log
  sample_data/       dữ liệu demo
  scripts/           công cụ phụ
  tests/             pytest
access-control-fe/
  app/               trang Next.js
  lib/api.ts         client gọi API
  tests/             vitest
docker-compose.yml   PostgreSQL + API
```
