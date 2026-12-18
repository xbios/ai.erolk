# aierol

[![CI](https://github.com/xbios/ai.erolk/actions/workflows/ci.yml/badge.svg)](https://github.com/xbios/ai.erolk/actions/workflows/ci.yml)

Proje takip, geliştirme ve **servis izleme** platformu için tam çalışan bir başlangıç iskeleti.
React + TypeScript arayüz, FastAPI + SQLModel API, tek komutla ayağa kalkan bir geliştirme ortamı.

![Panel](docs/screenshots/dashboard.png)

## Öne çıkanlar

- **Kanban panosu** — sürükle-bırak ile 5 durumlu akış (`backlog → todo → in_progress → in_review → done`),
  öncelik, etiket, atama, teslim tarihi ve tahmini süre.
- **Liste görünümü** — sunucu tarafı arama, durum ve öncelik filtreleri.
- **Görev detayı** — yorumlar, satır içi durum/öncelik/atama düzenleme, aktivite akışı.
- **Proje yönetimi** — proje anahtarı, ekip üyeleri ve roller (`owner / admin / member / viewer`).
- **Proje genel bakışı** — "benim işlerim", gecikenler, yaklaşan teslimler, servis sağlığı ve son
  hareketler tek ekranda; proje açıldığında varsayılan sekme.
- **Bağlantılar ve notlar** — depo/staging/doküman bağlantıları tek tıkla; yerel depo klasörleri
  proje bağlantısı olarak seçilebilir (tarayıcı güvenliği nedeniyle yalnızca klasör adı kaydedilir);
  Markdown destekli proje notları (kurulum, mimari kararlar) proje hafızası olarak saklanır.
- **Yol haritası** — teslim tarihli milestone'lar, otomatik ilerleme ve burndown grafiği.
- **Mimari karar kayıtları (ADR)** — proje başına numaralı kararlar (`ADR-001`…) bağlam, karar ve
  sonuçlar bölümleriyle; önerildi → kabul/red → kullanımdan kalktı / yerine yenisi geçti akışı,
  "yerine yeni karar" ile karar zinciri; kabul edilen kararlar ekibe bildirilir.
- **Sürüm kaydı** — ortam (development/staging/production), durum, commit ve notlarla deploy geçmişi.
  Deploy'lar servis grafiğinde dikey çizgi olarak görünür; bir production deploy'undan sonraki 30 dakika
  içinde servis düşerse bildirime ve olay görevine o sürüm yazılır, sürüm "geri alma adayı" olur
  (geri alınınca veya elle kaldırılınca temizlenir). Görevler bir sürüme bağlanır (görev başına tek
  sürüm); "Tamamlananları ekle" önceki sürümden beri biten görevleri toplar, changelog bu görevlerden
  Markdown olarak üretilir (olay ve `hata`/`bug` etiketli görevler "Düzeltmeler" altında).
- **Bağımlılıklar** — görevler arası "engel" zinciri, panoda kilit göstergesi ve döngü koruması.
- **Checklist ve süre takibi** — görev içi alt adımlar, tahmini/gerçekleşen saat ve zaman kayıtları.
- **Komut paleti** — `Ctrl/⌘ K` ile proje, görev ve sayfa araması; görevden doğrudan detaya gitme.
- **Bildirimler** — bahsetme (`@Ad Soyad`), görev ataması ve yorum bildirimleri; okundu işaretleme.
- **Telegram botu** — hesap Ayarlar'dan tek kullanımlık kodla bağlanır; bildirimler Telegram'a
  da gönderilir, `/gorevler`, `/yeni`, `/durum`, `/tamam`, `/servisler` gibi komutlarla görevler
  sohbetten yönetilir; `/pano PROJE [durum]` Kanban panosunu kolon kolon okur (long-polling:
  webhook/public URL gerekmez).
- **Servis izleme** — düzenlenebilir/duraklatılabilir HTTP kontrolleri, 24s uptime, 24s/7g/30g
  gecikme grafiği, art arda başarısız kontrol ve iyileşme bildirimleri.
- **Olay görevi** — servis art arda başarısız olunca servise bağlı, acil öncelikli bir görev
  otomatik açılır; açık olay varken yenisi açılmaz, servis düzelince kesinti süresi göreve yorum
  olarak eklenir. Proje ayarlarından kapatılabilir (varsayılan açık).
- **Postmortem** — olay görevi kapanınca önerilen (zorunlu değil) Markdown not taslağı: özet, kontrol
  kayıtlarından doldurulan zaman çizelgesi ve etki, kök neden ve aksiyonlar; not olay görevine bağlıdır.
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

- Arayüz: <http://localhost:3000>
- API dokümanı (Swagger): <http://localhost:8000/api/docs>
- Sağlık kontrolü: <http://localhost:8000/api/health>

### Demo hesabı

```
demo@aierol.dev / demo1234
```

`SEED_DEMO_DATA=true` iken veritabanı boşsa örnek projeler (DEVT, MOB), 13 görev, yorumlar ve
3 izlenen servis oluşturulur. Kapatmak için `.env` içinde `SEED_DEMO_DATA=false`.

## Komutlar

| Komut | Açıklama |
| --- | --- |
| `npm run dev` | API (`:8000`) + Vite (`:3000`) birlikte |
| `npm run dev:api` | Yalnızca FastAPI (auto-reload) |
| `npm run dev:web` | Yalnızca Vite |
| `npm run build` | Üretim derlemesi (`frontend/dist`) |
| `npm test` | Backend testleri (pytest) |
| `npm run lint` | Ruff + TypeScript tip kontrolü |
| `npm run format` | Python kodunu biçimlendirir |
| `npm run db:upgrade` | Veritabanını son migration'a getirir (açılışta da otomatik çalışır) |
| `npm run db:revision -- "açıklama" --rev-id 0003` | Model değişikliğinden yeni Alembic revizyonu üretir (sıradaki numarayla) |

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
│  │  ├─ telegram/       # bot: komutlar, bildirim teslimi, long-polling döngüsü
│  │  └─ main.py
│  ├─ tests/             # 30 API testi
│  └─ pyproject.toml
├─ frontend/
│  └─ src/
│     ├─ api/            # fetch istemcisi ve uç noktalar (lib/api.ts)
│     ├─ components/     # tasarım sistemi + alan bileşenleri
│     ├─ features/       # proje sekmeleri (genel bakış, pano, liste, notlar, izleme...)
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
| Görevler | `GET/POST /projects/{id}/tasks` (sayfalı; `status`, `priority`, `assignee_id`, `milestone_id`, `label_id`, `q`), `GET/PATCH/DELETE /tasks/{id}`, `PATCH /tasks/{id}/move`, `POST /tasks/{id}/postmortem` |
| Bağımlılık | `POST /tasks/{id}/dependencies`, `DELETE /tasks/{id}/dependencies/{blocker_id}` |
| Checklist | `POST /tasks/{id}/checklist`, `PATCH/DELETE /tasks/{id}/checklist/{item_id}` |
| Süre | `GET/POST /tasks/{id}/time`, `DELETE /tasks/{id}/time/{entry_id}` |
| Bildirimler | `GET /notifications` (sayfalı), `GET /notifications/unread-count`, `PATCH /notifications/{id}/read`, `POST /notifications/read-all` |
| Yol haritası | `GET/POST /projects/{id}/milestones`, `PATCH/DELETE /projects/{id}/milestones/{milestone_id}` |
| Sürümler | `GET/POST /projects/{id}/releases`, `PATCH/DELETE /projects/{id}/releases/{release_id}`, `POST /projects/{id}/releases/{release_id}/collect`, `GET /projects/{id}/releases/{release_id}/changelog` |
| Kararlar (ADR) | `GET/POST /projects/{id}/decisions`, `GET/PATCH/DELETE /projects/{id}/decisions/{decision_id}` |
| Yorumlar | `GET/POST /tasks/{id}/comments`, `DELETE /comments/{id}` |
| Aktivite | `GET /projects/{id}/activity` (sayfalı) |
| Bağlantılar | `GET/POST /projects/{id}/links`, `PATCH/DELETE /projects/{id}/links/{link_id}` |
| Notlar | `GET/POST /projects/{id}/notes`, `PATCH/DELETE /projects/{id}/notes/{note_id}` |
| İzleme | `GET/POST /projects/{id}/services`, `PATCH/DELETE /services/{id}`, `POST /services/{id}/check`, `GET /services/{id}/checks` (sayfalı), `GET /services/{id}/history?hours=24` |
| Panel | `GET /dashboard/overview?project_id=` |
| Telegram | `GET/PATCH/DELETE /telegram`, `POST /telegram/link-code` |

Liste uç noktaları (görevler, aktivite, bildirimler, servis kontrolleri) sayfalıdır: yanıt `{items, next_cursor, total}`; sonraki sayfa için `?cursor=<next_cursor>` gönderilir, `limit` en fazla 200. `total` yalnızca ilk sayfada döner. Görev listesinde `status` birden çok kez verilebilir; `q` başlık ve açıklamada arar, `12` / `#12` / `PROJE-12` biçimleri görev numarasıyla da eşleşir.

Kimlik doğrulama: `Authorization: Bearer <token>` (12 saat geçerli).

## Ortam değişkenleri

`backend/.env.example` dosyasını kopyalayıp düzenleyin:

| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `SECRET_KEY` | geliştirme anahtarı | **Üretimde değiştirin** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `720` | Token ömrü |
| `DATABASE_URL` | `sqlite:///./aierol.db` | PostgreSQL için `postgresql+psycopg://...` |
| `CORS_ORIGINS` | `http://localhost:3000,...` | Virgülle ayrılmış liste |
| `SEED_DEMO_DATA` | `true` | Demo veri |
| `MONITORING_ENABLED` | `true` | Arka plan sağlık kontrolleri |
| `MONITORING_TICK_SECONDS` | `30` | Kontrol döngüsü aralığı |
| `TELEGRAM_BOT_TOKEN` | boş | BotFather token'ı; boşsa bot kapalı |
| `TELEGRAM_DELIVERY_SECONDS` | `5` | Bildirimlerin Telegram'a gönderim aralığı |
| `TELEGRAM_LINK_CODE_MINUTES` | `10` | Bağlantı kodunun geçerlilik süresi |

PostgreSQL ile çalıştırmak için:

```powershell
docker compose up -d
cd backend
uv sync --extra postgres
# .env: DATABASE_URL=postgresql+psycopg://aierol:aierol@localhost:5432/aierol
```

## Testler

```powershell
npm test
```

Kapsam: kayıt/giriş, yetki kontrolü (izleyici/üye olmayan), proje ve üye yönetimi,
görev yaşam döngüsü, pano sıralaması, yorumlar, etiketler, servis kontrolü, panel metrikleri,
proje bağlantıları ve notları (yazar/yönetici düzenleme yetkileri), milestone ilerlemesi,
sürüm kayıtları, görev bağımlılığı (döngü koruması dahil), checklist ve zaman kaydı,
bildirimler (bahsetme/atama) ve okundu akışı.
Testler ayrı bir SQLite dosyası (`.test-artifacts/`) kullanır; `seed` ve izleme döngüsü kapalıdır.

### CI

Her PR'da ve `master`'a her push'ta GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml))
üç işi paralel çalıştırır:

| İş | Adımlar |
| --- | --- |
| Backend | `uv sync --locked` → `ruff check` → `ruff format --check` → `pytest` |
| Migration'lar (PostgreSQL) | PostgreSQL 16 servisi → `alembic upgrade head` → `check` → `downgrade base` → `upgrade head` → `pytest tests/test_migrations.py` |
| Frontend | `npm ci` → `tsc --noEmit` → `vite build` |

PR açmadan önce aynı kontrolleri yerelde çalıştırmak için: `npm run lint`, `npm test`,
`cd backend && uv run ruff format --check .` ve `npm run build`.

## Notlar

- Zaman damgaları UTC'dir; arayüz `lib/utils.ts` içindeki `parseApiDate` ile yerel saate çevirir.
- Şema Alembic ile yönetilir (`backend/migrations/`); uygulama açılışta `upgrade head` çalıştırır.
  Alembic öncesi (`create_all` ile kurulmuş) veritabanları ilk açılışta veri kaybı olmadan
  sürüme bağlanır. Model değiştirince `npm run db:revision -- "açıklama"` ile revizyon üretip
  dosyayı gözden geçirin; unutulan revizyonu `tests/test_migrations.py` yakalar.
- JWT `localStorage`'da tutulur; üretim öncesi httpOnly cookie + refresh token önerilir.
- Zamanlanmış izleme döngüsü uygulama süreci içinde çalışır (tek instance varsayımı).
- Telegram botu da API süreci içinde long-polling yapar: aynı token ile yalnızca tek bir API
  süreci çalışmalı, botta webhook tanımlı olmamalıdır (aksi halde Telegram 409 döner).
- Servis izleme yalnızca genel IP adreslerine çözülmüş hedeflere istek atar; IP'ye sabitlenmiş
  bağlantı kullanır, yönlendirmeleri yeniden doğrular ve ortam proxy'lerini devre dışı bırakır.

Yol haritası ve ödünleşimler: [PLAN.md](PLAN.md).
