# Веб-тесты производительности (Locust)

Нагрузочные тесты веб-UI **BLE Passive Identifier** (`http://localhost:5000`).

## Сценарий работы с сайтом (`locustfile.py`)

Моделирует два типа пользователей фронтенда `web/static/index.html`:

- **BleObserver** (вес 9) — типичный просмотрщик:
  1. `GET /` — главная страница (index.html);
  2. `GET /api/stats` — сводка захвата;
  3. `GET /api/devices` — список устройств;
  4. `GET /api/devices/{mac}/packets?with_iq=true` — экран устройства с
     графиками I/Q (самый тяжёлый эндпоинт).
- **BleOperator** (вес 1) — управление захватом:
  1. `POST /api/control/pause` / `POST /api/control/resume`;
  2. `POST /api/export` — выгрузка ZIP-датасета для 1–2 устройств.

## Параметры нагрузки

Заданы классом `BleLoadShape` (ступенчатый профиль, всего ~170 с):

| Этап      | Длительность | Пользователи | Spawn rate |
|-----------|--------------|--------------|------------|
| Разогрев  | 20 с         | 5            | 1/с        |
| Набор     | 60 с         | 30           | 2/с        |
| Пик       | 60 с         | 60           | 5/с        |
| Сброс     | 30 с         | 0            | 5/с        |

Плюс время «мышления» между запросами (`wait_time`): 1–3 с у Observer,
5–15 с у Operator. Любой параметр переопределяется флагами CLI
(например, `--users`, `--spawn-rate`, `--run-time` отключают LoadShape).

## Запуск

1. Поднять тестируемое приложение (без SDR-железа — синтетический источник):

   ```bash
   venv/bin/python main.py --source synthetic --hop
   ```

2. Выполнить тест (headless-режим, результаты в CSV):

   ```bash
   venv/bin/locust -f perf/locustfile.py --headless \
       --host http://localhost:5000 --csv perf/results/run1
   ```

   Интерактивный режим с веб-дашбордом: убрать `--headless --csv ...`,
   открыть http://localhost:8089.

3. Результаты:

   - консоль — сводная таблица (RPS, latency percentiles, fails);
   - `perf/results/run1_stats.csv` — агрегированная статистика по запросам;
   - `perf/results/run1_failures.csv` — ошибки;
   - веб-дашборд Locust (Charts) — графики RPS/latency в реальном времени.

## Результаты прогона (2026-11-14, 60 пользователей на пике, ~170 с)

Прогон `run1` (поднято приложение: `main.py --source synthetic --hop`):

| Метрика | Значение |
|---|---|
| Всего запросов | 5756 |
| Ошибки | 3 (0.06%) — 404 на `/packets`, устройство выбыло из capped-store между списком и деталями; в `locustfile.py` такие случаи помечаются как ожидаемые |
| Пиковый RPS | ~60 |
| Median latency (aggregated) | ~60 мс |
| Самый тяжёлый эндпоинт | `GET /api/devices` (агрегация по store), avg ~123 мс |
| Самый лёгкий | `GET /api/stats`, avg ~74 мс, median ~30 мс |

Вывод: при 60 одновременных пользователях FastAPI-часть держит нагрузку
без деградации; latency растёт плавно, ошибок сервера нет.
