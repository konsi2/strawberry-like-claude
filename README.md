# Клубника как у Claude — Procedural Fruit Studio

Полностью процедурная анатомическая студия фруктов: **клубника** и **арбуз** с кожицей, мякотью, семенами, сосудистым скелетом, сердцевиной, полостью, разрезом, клеточным LOD, созреванием и подповерхностным рассеиванием.

Проект состоит из двух частей:

- **Веб-сайт** (`web/`) — основной интерфейс: интерактивный WebGL-движок на Three.js, панель параметров, разрез, режимы слоёв, граф нод, экспорт, вход через GitHub и сохранение проектов в Gist.
- **Blender-аддон** (`addon/strawberry_gen/`, `scripts/`) — генерация той же клубники в Blender 5.x: живая Geometry Nodes-ягода, шейдеры, запечённый разрез и Cycles-рендеры.

## Сайт

- **Онлайн:** https://konsi2.github.io/strawberry-like-claude/
- **Локально:**

```bash
cd web
npm install
npm run dev      # http://localhost:5173
npm run build    # production-сборка в web/dist
```

Сайт полностью работает в браузере: никакого сервера для генерации не требуется. Публикация — GitHub Actions → GitHub Pages (`.github/workflows/deploy.yml`).

### Что умеет сайт

- **Два фрукта:** клубника (агрегатный плод) и арбуз (тыквина) на общем движке `FruitSpec`.
- **Параметры формы:** высота, ширина, глубина, плечики, конусность, асимметрия, изгиб, рёбра, seed вариации.
- **Слои анатомии:** кожица, мякоть, семена/семянки, сосудистый скелет из волокон, сердцевина, полость, чашечка; для арбуза — корка с полосами, белая кора, красная мякоть, семенные дольки.
- **Режимы просмотра:** Целый, Разрез, Рентген, Слои, Клетки, Граф.
- **Интерактивный разрез:** положение плоскости, крышка разреза строится из того же анатомического поля (кожица, мякоть, сердцевина, лучи, полость с семенами, клетки, SSS).
- **Созревание:** ползунок 0…100% меняет цвет кожицы/мякоти/семян/чашечки, сочность, SSS и «переспелость».
- **Клеточный LOD:** Off / Shader / Cut cells / Close-up — клеточные мембраны на плоскости разреза и процедурный клеточный шейдер.
- **Граф геометрии:** Balanced (компактный) и Deep graph (1000+ связанных нод: семянки, ветви волокон, клеточные кластеры). Отображается статистика нод и подсистем.
- **Подповерхностное рассеивание:** SSS-параметры материалов + просвечивание/сочность в шейдере разреза.
- **Экспорт:** PNG, GLB, JSON, ссылка на конфигурацию (`#p=...`).
- **Аккаунт GitHub:** вход через OAuth Device Flow (если задан `VITE_GITHUB_CLIENT_ID`) или Personal Access Token; сохранение/загрузка проектов в приватные GitHub Gist. Токен хранится только в браузере.
- **Опциональный Cycles-бэкенд:** локальный FastAPI-сервис на `127.0.0.1:8787`, который по кнопке рендерит текущий фрукт в Blender Cycles.

### GitHub OAuth

Создайте OAuth App: https://github.com/settings/applications/new

- Homepage URL: `https://konsi2.github.io/strawberry-like-claude/`
- Authorization callback URL: `https://konsi2.github.io/strawberry-like-claude/`
- Device Flow не требует client secret.

Полученный Client ID пропишите в `web/.env.production`:

```
VITE_GITHUB_CLIENT_ID=...
```

Без Client ID на сайте доступен вход по Personal Access Token с правами `gist` и `read:user`.

### Структура

```
strawberry/
├── web/                         # сайт (Vite + React + TypeScript + Three.js)
│   ├── src/engine/
│   │   ├── types.ts             # FruitSpec, пресеты, сериализация
│   │   ├── geometry.ts          # поверхность, семена, волокна, разрез, ядро
│   │   ├── materials.ts         # SSS-материалы и шейдер крышки разреза
│   │   ├── scene.ts             # Three.js сцена, свет, клиппинг, экспорт
│   │   ├── nodes.ts             # программный граф Balanced / Deep
│   │   └── rng.ts
│   ├── src/lib/github.ts        # OAuth Device Flow + Gist API
│   ├── src/App.tsx, styles.css
│   └── .env.example
├── shared/fruit_spec.schema.json  # общая схема параметров
├── server/                      # опциональный FastAPI + Blender Cycles
├── addon/strawberry_gen/        # Blender-аддон
├── scripts/berrygen.py          # Python-генератор для Blender
├── scripts/preview.py           # превью-рендеры Blender
├── scripts/build_scene.py       # финальная сцена + рендер
├── renders/hero_final.png       # Cycles-рендер
├── strawberry_scene.blend       # сцена Blender
├── dist/strawberry_gen-1.0.0.zip
└── .github/workflows/deploy.yml
```

## Blender-аддон и скрипты

Сборка и установка аддона:

```bash
blender --command extension build \
  --source-dir strawberry/addon/strawberry_gen \
  --output-dir strawberry/dist
blender --command extension install-file -r user_default -e strawberry/dist/strawberry_gen-1.0.0.zip
```

Рендеры Blender:

```bash
blender -b --factory-startup -P strawberry/scripts/preview.py
blender -b --factory-startup -P strawberry/scripts/build_scene.py -- --final
```

## Опциональный Blender-бэкенд

```bash
cd strawberry
pip install -r server/requirements.txt
uvicorn server.main:app --host 127.0.0.1 --port 8787
```

После запуска на сайте в разделе «Проект» активируется кнопка **Cycles-рендер**.
