# aierol — Proje Takip, Geliştirme ve İzleme Platformu

Bu doküman projenin **planlama fazının** çıktısıdır: kapsam, teknoloji seçimleri, mimari,
veri modeli, API yüzeyi ve yol haritası. Uygulama bu plana göre kurulmuştur.

- Sürüm: 0.1.0 (MVP iskeleti)
- Durum: Faz 1 tamamlandı, Faz 2 için hazır

---

## 1. Vizyon

Küçük ve orta ölçekli yazılım ekiplerinin **aynı yerden** proje, görev, ekip ve servis sağlığını
yönetebildiği hafif bir platform. Jira/Linear'ın karmaşıklığı ile "sadece bir todo listesi"
arasındaki boşluğu doldurur: görev panosu + aktivite akışı + servis izleme tek arayüzde.

Tasarım ilkeleri:

1. **Tek komutla ayağa kalkar** — harici altyapı zorunluluğu yok (SQLite varsayılan).
2. **API-first** — tüm işlevler REST üzerinden erişilebilir, OpenAPI şeması otomatik üretilir.
3. **Okunabilir kod** — katmanlar net, iş mantığı router içinde dağılmaz.
4. **Gerçek ürüne evrilebilir** — PostgreSQL, Docker ve CI için hazır kapılar.

---

## 2. MVP Kapsamı

| Modül | Kapsam | Faz |
|---|---|---|
| Kimlik doğrulama | Kayıt, giriş, JWT (Bearer), profil, oturum koruması | 1 ✅ |
| Projeler | CRUD, proje anahtarı (ör. `DEVT`), durum (aktif/arşiv), üye yönetimi, roller | 1 ✅ |
| Görevler | CRUD, 5 durumlu akış, öncelik, atama, etiket, teslim tarihi, tahmin, sıralama | 1 ✅ |
| Pano | Sürükle-bırak Kanban, liste görünümü, filtreleme/arama | 1 ✅ |
| İş birliği | Görev yorumları, proje aktivite akışı (denetim izi) | 1 ✅ |
| İzleme | Servis kaydı/düzenleme, manuel + zamanlanmış kontroller, uptime/gecikme geçmişi, arıza bildirimleri | 1 ✅ |
| Panel | Metrik kartları, durum/öncelik dağılımı, 7 günlük tamamlama grafiği, yaklaşan teslimler | 1 ✅ |
| Arama | Proje içi görev araması (başlık/açıklama), `⌘K` komut paleti | 1 ✅ |
| Bildirim | Uygulama içi bildirim: bahsetme, atama, yorum; okundu durumu | 2 ✅ |
| Telegram | Hesap bağlama, bildirim teslimi, görev/servis komutları, pano okuma (`/pano`) | 2 ✅ |
| Proje bağlamı | Genel bakış özeti, bağlantılar (depo/ortam/doküman), Markdown notlar | 1 ✅ |
| Yol haritası | Teslim tarihli milestone, otomatik ilerleme, burndown | 1 ✅ (ek) |
| Sürüm kaydı | Ortam, durum, commit/tag, notlar | 1 ✅ (ek) |
| Bağımlılık | Görev engelleri, panoda kilit, döngü koruması | 1 ✅ (ek) |
| Checklist & süre | Görev alt adımları, tahmini/gerçekleşen saat, zaman kayıtları | 1 ✅ (ek) |
| Karar kayıtları (ADR) | Numaralı mimari kararlar, durum akışı, yerine geçme zinciri, kabul bildirimi | 2 ✅ |
| Bildirim | E-posta/in-app bildirim, mention | 2 |
| Sprint | Sprint/milestone, burndown, kapasite | 2 |
| Zaman takibi | Süre kaydı, Timesheet | 2 |
| Dosya eki | Görev ekleri, S3 uyumlu depolama | 2 |
| İzleme+ | Uptime SLA, çoklu bölge, alarm kuralları, webhook | 3 |
| Raporlama | Dışa aktarma (CSV/PDF), ekip performansı | 3 |

---

## 3. Teknoloji Seçimleri

### Backend

| Katman | Seçim | Gerekçe |
|---|---|---|
| Dil | Python 3.12 | Ekosistem, tip ipuçları, `uv` ile hızlı kurulum |
| Framework | FastAPI | Async, Pydantic v2 doğrulaması, otomatik OpenAPI/Swagger |
| ORM | SQLModel (SQLAlchemy 2 + Pydantic) | Tek model tanımı, tip güvenli sorgular |
| Veritabanı | SQLite (varsayılan) / PostgreSQL (üretim) | Sıfır kurulumla başlangıç, tek `DATABASE_URL` ile geçiş |
| Kimlik | JWT (PyJWT) + Argon2 (`pwdlib`) | Standart, stateless, parola için modern hash |
| HTTP istemci | httpx | İzleme kontrolleri ve testler için tek araç |
| Ayarlar | pydantic-settings + `.env` | Ortam bazlı yapılandırma |
| Test | pytest + FastAPI TestClient | Hızlı, ek servis gerektirmez |
| Lint | Ruff | Tek araç, hızlı |

### Frontend

| Katman | Seçim | Gerekçe |
|---|---|---|
| Build | Vite 7 | Anında HMR, sade yapılandırma |
| UI | React 19 + TypeScript | Bileşen modeli, tip güvenliği |
| Stil | Tailwind CSS v4 | Tasarım token'ları CSS'te, ayrı config gerekmez |
| Yönlendirme | React Router 7 | Standart, iç içe layout desteği |
| Veri | TanStack Query 5 | Cache, yeniden deneme, invalidasyon |
| Form | react-hook-form + Zod | Doğrulama ve hata yönetimi |
| Grafik | Recharts | Dashboard metrikleri |
| İkon | lucide-react | Tutarlı, hafif |
| Bildirim | sonner | Toast deneyimi |

### Altyapı

- **uv** (Python bağımlılık/venv), **npm** (frontend), **concurrently** (tek komutla dev).
- Docker Compose: yalnızca PostgreSQL için opsiyonel profil (üretim konteynerleştirmesi Faz 3).
- CI: GitHub Actions (`.github/workflows/ci.yml`) — her PR ve `master` push'unda iki paralel iş:
  backend (`ruff check` + `ruff format --check` + `pytest`, `uv sync --locked`) ve
  frontend (`npm ci` + `tsc --noEmit` + `vite build`). Üçüncü iş PostgreSQL 16 servisiyle
  migration'ları doğrular (`alembic upgrade head` → `check` → `downgrade base` → `upgrade head`
  ve `tests/test_migrations.py`).
- Şema: Alembic (`backend/migrations/`); uygulama açılışta `upgrade head` çalıştırır.

---

## 4. Mimari

```
┌────────────────────────┐        HTTP/JSON        ┌───────────────────────────┐
│  React SPA (Vite)      │ ──────────────────────► │  FastAPI                  │
│  - TanStack Query      │  /api/* (Bearer JWT)    │  - routers (HTTP)         │
│  - Auth context        │ ◄────────────────────── │  - services (iş kuralı)   │
│  - Tailwind UI         │                         │  - models (SQLModel)      │
└────────────────────────┘                         └────────────┬──────────────┘
                                                                │
                                                   ┌────────────▼────────────┐
                                                   │ SQLite / PostgreSQL     │
                                                   └─────────────────────────┘
                                                                ▲
                                              ┌─────────────────┴──────────────┐
                                              │ Zamanlayıcı (asyncio)          │
                                              │ servis sağlık kontrolleri      │
                                              └────────────────────────────────┘
```

Katmanlar:

- `app/api/routes/*` — yalnızca HTTP: doğrulama, yetki, yanıt şeması.
- `app/services/*` — aktivite kaydı, izleme döngüsü, seed.
- `app/models/*` — tablolar; `app/schemas/*` — API sözleşmesi.
- Yetkilendirme tek noktada: `get_project_for_user(..., min_role)`.

Geliştirmede iki süreç:

- `:8000` FastAPI (Swagger: `/api/docs`)
- `:3000` Vite ( `/api` isteklerini 8000'e proxy'ler — CORS derdi yok)

---

## 5. Veri Modeli

```
User ──< ProjectMember >── Project ──< Task ──< Comment
                              │         │
                              │         ├──< TaskLabel >── Label
                              │         ├──< TaskDependency >── Task (engel)
                              │         ├──< TaskChecklistItem
                              │         └──< TimeEntry >── User
                              ├──< Activity
                              ├──< ProjectLink
                              ├──< ProjectNote
                              ├──< Milestone ──< Task
                              ├──< Release
                              ├──< Decision ──○ Decision (superseded_by)
                              ├──< Notification >── User
                              └──< MonitoredService ──< ServiceCheck
```

| Tablo | Alanlar (özet) |
|---|---|
| `user` | email (unique), full_name, hashed_password, is_active |
| `project` | key (unique, 2-10 karakter), name, description, status, owner_id, last_decision_number, last_task_number, incident_tasks_enabled (varsayılan açık) |
| `projectmember` | project_id + user_id (unique), role: owner/admin/member/viewer |
| `task` | number (proje içi, `(project_id, number)` unique), title, description, status, priority, assignee_id, milestone_id, created_by_id, due_date, estimate_hours, position, completed_at, release_id (çıktığı sürüm; görev başına tek), incident_service_id (olay görevinin servisi; servis silinince NULL), suspected_release_id (şüpheli sürüm; sürüm silinince NULL) |
| `label` / `tasklabel` | proje bazlı etiket, görev-etiket bağlantısı |
| `milestone` | title, description, due_date, completed_at |
| `release` | version, environment, status, commit_ref, notes, deployed_at, rollback_candidate, created_by_id |
| `decision` | project_id + number (unique), title, status, context, decision, consequences (Markdown), superseded_by_id, author_id, decided_at |
| `taskdependency` | task_id + blocked_by_task_id (unique) |
| `taskchecklistitem` | task_id, title, is_done, position |
| `timeentry` | task_id, user_id, hours (0-24), note, spent_on |
| `notification` | user_id (alıcı), actor_id, project_id, task_id, type (mention/assigned/comment/service_down/service_recovered/decision), message, is_read |
| `comment` | task_id, author_id, body |
| `activity` | project_id, actor_id, action (`task.created`…), message, entity |
| `projectlink` | label, url, kind (repo/deploy/docs/design/ci/other) |
| `projectnote` | title, body (Markdown), author_id, updated_at, incident_task_id (postmortem ise olay görevi; unique, görev silinince NULL) |
| `monitoredservice` | name, url, method, expected_status, interval_seconds, last_status, last_latency_ms, consecutive_failures, alert_active, down_since (süren kesintinin başlangıcı) |
| `servicecheck` | service_id, status_code, latency_ms, ok, error, checked_at |
| `telegramlink` | user_id (unique), chat_id (unique, BigInteger), link_code + code_expires_at, notifications_enabled, last_notification_id (teslim imleci) |

Durumlar:

- Görev: `backlog → todo → in_progress → in_review → done`
- Öncelik: `low | medium | high | urgent`
- Servis: `up | down | degraded | unknown`
- Sürüm ortamı: `development | staging | production | other`
- Sürüm durumu: `planned | deployed | failed | rolled_back`
- Karar (ADR): `proposed → accepted | rejected`; `accepted → deprecated | superseded`
- Rol hiyerarşisi: `viewer < member < admin < owner`

---

## 6. API Yüzeyi

Tümü `/api` altında; şema `/api/openapi.json`, doküman `/api/docs`.

| Grup | Endpoint'ler |
|---|---|
| Sağlık | `GET /health` |
| Kimlik | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| Kullanıcılar | `GET /users` |
| Projeler | `GET/POST /projects`, `GET/PATCH/DELETE /projects/{id}` |
| Üyeler | `GET /projects/{id}/members`, `POST /projects/{id}/members`, `PATCH/DELETE /projects/{id}/members/{user_id}` |
| Etiketler | `GET/POST /projects/{id}/labels` |
| Görevler | `GET/POST /projects/{id}/tasks` (sayfalı), `GET/PATCH/DELETE /tasks/{id}`, `PATCH /tasks/{id}/move`, `POST /tasks/{id}/postmortem` |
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
| İzleme | `GET/POST /projects/{id}/services`, `PATCH/DELETE /services/{id}`, `POST /services/{id}/check`, `GET /services/{id}/checks` (sayfalı), `GET /services/{id}/history`, `GET /services` |
| Panel | `GET /dashboard/overview?project_id=` |
| Telegram | `GET/PATCH/DELETE /telegram`, `POST /telegram/link-code` |

Liste uç noktaları (görevler, aktivite, bildirimler, servis kontrolleri) sayfalıdır: yanıt `{items, next_cursor, total}`; sonraki sayfa için `?cursor=<next_cursor>` gönderilir, `limit` en fazla 200. `total` yalnızca ilk sayfada döner. Görev listesinde `status` birden çok kez verilebilir; `q` başlık ve açıklamada arar, `12` / `#12` / `PROJE-12` biçimleri görev numarasıyla da eşleşir.

Kimlik doğrulama: `Authorization: Bearer <token>` (12 saat).

---

## 7. Klasör Yapısı

```
ai.erolk/
├─ backend/
│  ├─ app/
│  │  ├─ api/routes/      # auth, projects, tasks, comments, services, dashboard…
│  │  ├─ core/            # config, security
│  │  ├─ db/              # engine, session, seed
│  │  ├─ models/          # SQLModel tabloları
│  │  ├─ schemas/         # Pydantic sözleşmeleri
│  │  ├─ services/        # activity, monitoring
│  │  └─ main.py
│  ├─ tests/
│  └─ pyproject.toml
├─ frontend/
│  └─ src/
│     ├─ api/             # fetch istemcisi + uç nokta fonksiyonları
│     ├─ components/      # ui/ (primitifler) + alan bileşenleri
│     ├─ pages/
│     └─ lib/             # auth, query, utils, tipler
├─ PLAN.md
└─ README.md
```

---

## 8. Yol Haritası

**Faz 0 — Planlama (bu doküman).** Kapsam, teknoloji, veri modeli.

**Faz 1 — MVP iskeleti (tamamlandı).**
Auth + proje/görev/yorum/etiket, Kanban + liste, aktivite akışı, servis izleme,
metrik paneli, seed demo veri, API testleri, üretim build'i.
Ek olarak: proje genel bakışı, bağlantı/not yönetimi, milestone + burndown,
sürüm kaydı, görev bağımlılığı, checklist ve süre takibi.

**Faz 2 — Ürünleşme (devam ediyor).**
Tamamlanan: `⌘K` komut paleti · uygulama içi bildirimler (bahsetme/atama/yorum) · milestone +
burndown · sürüm kaydı · görev bağımlılığı · checklist ve süre takibi · Telegram botu ·
mimari karar kayıtları (ADR) · CI (GitHub Actions) · Alembic migration'ları ·
imleçli sayfalama (pano kolon başına 50 görev) · görev listesinde N+1 sorgu giderildi ·
olay görevi (servis düşünce otomatik `urgent` görev, kesinti süresi yorumu) ·
postmortem taslağı (olay görevine bağlı not) · sürüm–izleme ilişkisi (grafikte deploy
işaretleri, şüpheli sürüm, geri alma adayı) · sürüm–görev bağı ve changelog.
Kalan: dosya eki · sprint kapasitesi/velocity · rol bazlı ince yetkiler.

**Faz 3 — Ölçek ve operasyon.**
PostgreSQL + Redis · arka plan iş kuyruğu (Celery/ARQ) · uptime SLA + webhook ·
denetim dışa aktarma · çok kiracılı yapı · gözlemlenebilirlik (OpenTelemetry).

---

## 9. Kararlar ve Ödünleşimler

| Karar | Ödünleşim | Faz 2 notu |
|---|---|---|
| JWT `localStorage`'da | Basit; XSS'e karşı httpOnly cookie kadar güçlü değil | Refresh token + httpOnly cookie |
| Alembic, açılışta `upgrade head` | Ayrı bir deploy adımı gerekmez; tek instance varsayımıyla uyumlu. Çok instance'ta migration ayrı adım olmalı | 0001 başlangıç revizyonu Alembic öncesi (`create_all`) veritabanlarını da aynı şemaya getirir; yeni şema değişikliği = yeni revizyon (`test_migrations_match_models` unutulanı yakalar) |
| Başlangıç revizyonu donduruldu | Eski `ensure_legacy_columns` mantığı 0001'in içine taşındı; uygulama kodu değişse de eski veritabanı geçişi bozulmaz | — |
| Senkron SQLModel | Yeterli trafik için basit; async I/O yok | Gerekirse `AsyncSession` |
| İmleçli (keyset) sayfalama | Sayfa derinliğinden bağımsız hız; araya eklenen/silinen kayıt sayfaları kaydırmaz. Belirli bir sayfaya atlanamaz, yalnızca "daha fazla yükle" | İmleç opak (base64 JSON); sıralama görevlerde `(position, id)`, akışlarda `(created_at, id)` azalan |
| `total` yalnızca ilk sayfada | Sonraki sayfalarda `COUNT` maliyeti yok; istemci ilk sayfadaki sayıyı tutar | — |
| Pano kolon başına sayfalı | Her durum kolonu kendi 50'lik sayfasını yükler; eski 300 görev sınırı sessizce görev gizliyordu | Kolon içi sürükle-bırak sıralaması |
| Görev okumada toplu yükleme (`tasks_to_read`) | Sayfa boyutundan bağımsız sabit sorgu sayısı (≈9); kod tek görev yolundan biraz daha uzun | — |
| Zamanlayıcı uygulama içinde | Ek servis yok; tek instance varsayımı | ARQ/Celery worker |
| Olay görevi varsayılan açık | Özellik kurulumsuz çalışır; gürültü servis başına tek açık olay ve proje ayarıyla sınırlanır | Bakım penceresinde olay açılmaz |
| Tek açık olay sorguyla sağlanır | "Servise bağlı, `done` olmayan görev" sorgusu; tek instance varsayımıyla yeterli, iki instance'ta çift görev açılabilir | Ölçekte kısmi unique index veya kilit |
| Otomatik görev ve yorumlar proje sahibi adına | Sistem kullanıcısı yok; yorumlar `İzleme:` önekiyle ayırt edilir | Sistem/bot aktörü |
| Olay görevi servis düzelince kapanmaz | Kök neden ve postmortem ekibin işi; yalnızca kesinti süresi yorum olarak eklenir | — |
| Postmortem önerilir, zorunlu değil | Küçük kesintilerde görev kapatmayı engellemez; kapanmış ama postmortem'siz olaylarda görev detayında hatırlatma, panoda kapanışta öneri | Hedef: 30 dk'dan uzun kesintilerin %80'i |
| Şüpheli sürüm yalnızca production, 30 dk pencere | Servislerin ortam bilgisi yok; staging/development deploy'ları production kesintisine yanlışlıkla bağlanmasın diye eşleşmez (grafikte soluk görünür). Pencere sabit | Servis ortamı veya proje ayarlı pencere |
| Görev başına tek sürüm (`task.release_id`) | "Fix version" modeli; changelog'da tekrar yok. Staging → production akışında görev production sürümüne bağlanır | Gerekirse çoktan çoğa |
| "Tamamlananları ekle" aynı ortamdaki önceki sürümden beri | Pencere: önceki sürümün deploy anı → bu sürümün deploy anı (yoksa şimdi); yalnızca `done` ve sürümsüz görevler | — |
| Changelog gruplaması etiketten | Görev türü alanı yok: olay görevleri ve `hata`/`bug` etiketliler "Düzeltmeler", gerisi "Yeni özellikler ve iyileştirmeler" | Görev türü alanı |
| Geri alma adaylığı olay ayarından bağımsız | Olay görevi kapalı projede de bildirime sürüm yazılır ve sürüm işaretlenir; `rolled_back` veya elle kaldırınca temizlenir | — |
| Postmortem zaman çizelgesi kontrol kayıtlarından | Kesinti dönemleri `servicecheck`'ten hesaplanır (yorum metnine bağlı değil); servis silinmişse yalnızca görev olayları yazılır | ADR bağı Faz C'deki karar–görev bağıyla |
| Telegram long-polling (uygulama içinde) | Public URL/webhook gerekmez; tek instance, bildirimler ≤5 sn gecikmeli | Ölçekte webhook + kuyruk |
| Telegram teslimi imleçle | `notification` tablosuna dokunmaz, yeniden başlatmada kayıp yok | — |
| Demo seed varsayılan açık | İlk deneyim hızlı | `SEED_DEMO_DATA=false` |
| Etiketler proje bazlı | Basit ve yeterli | Global etiket havuzu |
| ADR numarası proje sayacından (`last_decision_number`) | Silinen kararın numarası tekrar verilmez; projeye bir kolon eklendi | — |
| Görev numarası proje sayacından (`last_task_number`) | Pano/liste ve Telegram `PROJE-12` gösterir; silinen numara tekrar verilmez; eski görevler migration'da oluşturulma sırasına göre numaralanır. Bot eski `/gorev 57` (kayıt kimliği) biçimini de kabul eder | — |
| ADR'de `superseded` yalnızca bağlantıyla | Yerine geçen karar kabul edilmiş olmalı → zincirde döngü oluşamaz; bağlanmış karar silinemez (409) | Karar ↔ görev bağlantısı |
| ADR kabul bildirimi tüm üyelere | Nadir ve önemli olay; Telegram'a da düşer | Bildirim tercihleri |

---

## 10. Çalıştırma ve Doğrulama

```powershell
# Bağımlılıklar
npm install
npm run install:all

# Geliştirme (API + web birlikte)
npm run dev
#   API  : http://localhost:8000/api/docs
#   Web  : http://localhost:3000

# Test ve build
npm test
npm run build
```

Kabul kriterleri (Faz 1):

- [x] Demo kullanıcı ile giriş yapılabiliyor, korumalı sayfalar yetkisiz erişimde login'e atıyor.
- [x] Proje oluşturuluyor; üye ekleniyor; görev oluşturulup panoda taşınabiliyor.
- [x] Görev detayında yorum yazılabiliyor, aktivite akışına düşüyor.
- [x] Servis ekleniyor, "şimdi kontrol et" sağlık sonucu üretiyor, panelde özetleniyor.
- [x] Proje açılışında genel bakış görünüyor; bağlantı ve Markdown not eklenebiliyor.
- [x] Milestone oluşturuluyor, görev bağlanıyor, ilerleme ve burndown hesaplanıyor.
- [x] Sürüm kaydı ortam/durum ile ekleniyor; görevler arasında engel kurulup kaldırılabiliyor.
- [x] Görev checklist'i tamamlanıyor; süre kaydı eklenince gerçekleşen saat toplanıyor.
- [x] `⌘K` ile proje/görev aranıyor; seçilen görev detayı açılıyor.
- [x] Bahsetme ve atama bildirimleri üretiliyor, okundu işaretlenebiliyor.
- [x] `pytest` yeşil, `vite build` hatasız.
