# DevTrack

Proje takip, geliştirme ve **servis izleme** platformu için tam çalışan bir başlangıç iskeleti.
React + TypeScript arayüz, FastAPI + SQLModel API, tek komutla ayağa kalkan bir geliştirme ortamı.

![Panel](docs/screenshots/dashboard.png)

## Öne çıkanlar

- **Kanban panosu** — sürükle-bırak ile 5 durumlu akış (`backlog → todo → in_progress → in_review → done`),
  öncelik, etiket, atama, teslim tarihi ve tahmini süre.
- **Liste görünümü** — sunucu tarafı arama, durum ve öncelik filtreleri.
- **Görev detayı** — yorumlar, satır içi durum/öncelik/atama düzenleme, aktivite akışı.
- **Proje yönetimi** — proje anahtarı, ekip üyeleri ve roller (`owner / admin / member / viewer`).
- **Servis izleme** — HTTP sağlık kontrolleri, gecikme, 24 saatlik uptime, manuel + zamanlanmış kontrol.
- **Panel** — açık görevler, tamamlanma oranı, geciken işler, haftalık akış grafiği, durum dağılımı.
- **Kimlik doğrulama** — JWT (Bearer) + Argon2 parola hash'leme, korumalı rotalar.
- **Demo veri** — ilk açılışta örnek projeler, görevler, yorumlar ve servisler.

| Pano | İzleme |
| --- | --- |
| ![Pano](docs/screenshots/board.png) | ![İzleme](docs/screenshots/monitoring.png) |

## Teknoloji

| Katman | Seçim |
| --- | --- |
| Arayüz | React 19, TypeScript, Vite 7, Tailwind CSS 4 |
| Veri katmanı | TanStack Query 5, React Router 7, react-hook-form + Zod |
| Grafik / ikon | Recharts, lucide-react, sonner (toast) |
| API | FastAPI, SQLModel (SQLAlchemy 2), Pydantic v2 |
| Kimlik | PyJWT + pwdlib (Argon2) |
| Veritabanı | SQLite (varsayılan) · PostgreSQL (opsiyonel) |
| Test / lint | pytest, Ruff, `tsc --noEmit` |
| Araçlar | uv (Python), npm, concurrently |

Mimari kararlar ve gerekçeleri: [PLAN.md](PLAN.md).

## Hızlı başlangıç

Gereksinimler: **Node.js 20+**, **Python 3.12+**, **uv** (`pip install uv` veya `winget install astral-sh.uv`).

```powershell
# 1) Bağımlılıklar
npm install                    # kök: concurrently
npm run install:all            # frontend + backend (uv sync)

# 2) Ortam dosyası (opsiyonel, varsayılanlar çalışır)
Copy-Item backend/.env.example backend/.env

# 3) Geliştirme sunucuları
npm run dev
```

- Arayüz: <http://localhost:5173>
- API dokümanı (Swagger): <http://localhost:8000/api/docs>
- Sağlık kontrolü: <http://localhost:8000/api/health>

### Demo hesabı

```
demo@devtrack.dev / demo1234
```

`SEED_DEMO_DATA=true` iken veritabanı boşsa örnek projeler (DEVT, MOB), 13 görev, yorumlar ve
3 izlenen servis oluşturulur. Kapatmak için `.env` içinde `SEED_DEMO_DATA=false`.

## Komutlar

| Komut | Açıklama |
| --- | --- |
| `npm run dev` | API (`:8000`) + Vite (`:5173`) birlikte |
| `npm run dev:api` | Yalnızca FastAPI (auto-reload) |
| `npm run dev:web` | Yalnızca Vite |
| `npm run build` | Üretim derlemesi (`frontend/dist`) |
| `npm test` | Backend testleri (pytest) |
| `npm run lint` | Ruff + TypeScript tip kontrolü |
| `npm run format` | Python kodunu biçimlendirir |

Backend'e özel komutlar `backend/` içinde `uv run ...` ile çalıştırılır.

## Proje yapısı

```
.
├─ backend/
│  ├─ app/
│  │  ├─ api/routes/     # auth, projects, tasks, comments, services, dashboard
│  │  ├─ core/           # ayarlar, güvenlik (JWT/parola)
│  │  ├─ db/             # engine, session, demo seed
│  │  ├─ models/         # SQLModel tabloları
│  │  ├─ schemas/        # API sözleşmeleri
│  │  ├─ services/       # aktivite, izleme döngüsü, serileştirme
│  │  └─ main.py
│  ├─ tests/             # 16 API testi
│  └─ pyproject.toml
├─ frontend/
│  └─ src/
│     ├─ api/            # fetch istemcisi ve uç noktalar (lib/api.ts)
│     ├─ components/     # tasarım sistemi + alan bileşenleri
│     ├─ features/       # proje sekmeleri (pano, liste, izleme, ekip...)
│     ├─ lib/            # auth, query, tipler, yardımcılar
│     └─ pages/          # giriş, panel, projeler, proje, izleme, ayarlar
├─ docs/screenshots/
├─ PLAN.md               # kapsam, mimari, veri modeli, yol haritası
└─ docker-compose.yml    # opsiyonel PostgreSQL
```

## API özeti

Tüm uç noktalar `/api` altında; şema `/api/openapi.json`.

| Grup | Uç noktalar |
| --- | --- |
| Kimlik | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| Projeler | `GET/POST /projects`, `GET/PATCH/DELETE /projects/{id}` |
| Üyeler | `GET/POST /projects/{id}/members`, `PATCH/DELETE /projects/{id}/members/{user_id}` |
| Görevler | `GET/POST /projects/{id}/tasks`, `GET/PATCH/DELETE /tasks/{id}`, `PATCH /tasks/{id}/move` |
| Yorumlar | `GET/POST /tasks/{id}/comments`, `DELETE /comments/{id}` |
| Aktivite | `GET /projects/{id}/activity` |
| İzleme | `GET/POST /projects/{id}/services`, `PATCH/DELETE /services/{id}`, `POST /services/{id}/check` |
| Panel | `GET /dashboard/overview?project_id=` |

Kimlik doğrulama: `Authorization: Bearer <token>` (12 saat geçerli).

## Ortam değişkenleri

`backend/.env.example` dosyasını kopyalayıp düzenleyin:

| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `SECRET_KEY` | geliştirme anahtarı | **Üretimde değiştirin** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `720` | Token ömrü |
| `DATABASE_URL` | `sqlite:///./devtrack.db` | PostgreSQL için `postgresql+psycopg://...` |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Virgülle ayrılmış liste |
| `SEED_DEMO_DATA` | `true` | Demo veri |
| `MONITORING_ENABLED` | `true` | Arka plan sağlık kontrolleri |
| `MONITORING_TICK_SECONDS` | `30` | Kontrol döngüsü aralığı |

PostgreSQL ile çalıştırmak için:

```powershell
docker compose up -d
cd backend
uv sync --extra postgres
# .env: DATABASE_URL=postgresql+psycopg://devtrack:devtrack@localhost:5432/devtrack
```

## Testler

```powershell
npm test
```

Kapsam: kayıt/giriş, yetki kontrolü (izleyici/üye olmayan), proje ve üye yönetimi,
görev yaşam döngüsü, pano sıralaması, yorumlar, etiketler, servis kontrolü ve panel metrikleri.
Testler ayrı bir SQLite dosyası (`.test-artifacts/`) kullanır; `seed` ve izleme döngüsü kapalıdır.

## Notlar

- Zaman damgaları UTC'dir; arayüz `lib/utils.ts` içindeki `parseApiDate` ile yerel saate çevirir.
- Şema oluşturma `SQLModel.metadata.create_all` ile yapılır. Faz 2'de Alembic'e geçilecek.
- JWT `localStorage`'da tutulur; üretim öncesi httpOnly cookie + refresh token önerilir.
- Zamanlanmış izleme döngüsü uygulama süreci içinde çalışır (tek instance varsayımı).
- Servis izleme kullanıcı tarafından girilen adreslere istek atar; üretimde SSRF koruması eklenmeli.

Yol haritası ve ödünleşimler: [PLAN.md](PLAN.md).
