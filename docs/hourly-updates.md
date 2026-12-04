# Надёжное обновление онлайн-версии раз в час

Сайт на GitHub Pages обновляет workflow «Сайт на GitHub Pages» (`.github/workflows/pages.yml`).
Запуски по расписанию (`schedule`) GitHub **не гарантирует**: в загруженные часы он их
откладывает или просто выбрасывает. У «Волны» в ноябре 2026 так проходило 2–3 сборки в сутки
вместо 24 — отсюда «обновлено 11 ч назад».

Кнопка «Обновить» на онлайн-версии сборку не запускает: сервера нет, она только заново
скачивает уже опубликованный выпуск.

Надёжно — внешний будильник, который раз в час просит GitHub запустить сборку
(событие `workflow_dispatch` такие запуски не теряет). Бесплатно, настраивается за 5 минут.

## 1. Токен GitHub (только на запуск сборки)

1. https://github.com/settings/personal-access-tokens/new (Fine-grained token).
2. Token name: `volna-cron`; Expiration: 1 год (потом продлить).
3. Repository access → **Only select repositories** → `my-news`.
4. Permissions → Repository permissions → **Actions: Read and write**. Больше ничего не нужно.
5. Generate token, скопировать (`github_pat_…`). Никуда, кроме cron-job.org, его не вставлять.

## 2. Будильник на cron-job.org

1. Зарегистрироваться на https://cron-job.org → Create cronjob.
2. Title: `Волна`; URL:
   `https://api.github.com/repos/AlibekS/my-news/actions/workflows/pages.yml/dispatches`
3. Execution schedule: Every hour (например, в :05).
4. Вкладка **Advanced**:
   - Request method: `POST`
   - Headers:
     - `Accept: application/vnd.github+json`
     - `Authorization: Bearer github_pat_…` (токен из шага 1)
     - `X-GitHub-Api-Version: 2022-11-28`
     - `User-Agent: volna-cron`
   - Request body: `{"ref":"claude/trusting-babbage-xfso9y"}`
     (имя ветки по умолчанию репозитория; если основную ветку поменяете — поменять и здесь).
5. Save → «Test run». Ответ `204 No Content` — всё работает: во вкладке Actions появится
   запуск с событием `workflow_dispatch`, через ~2 минуты сайт обновится.

Расписание внутри GitHub остаётся запасным вариантом: лишние запуски сами пропускаются,
если выпуск моложе 40 минут, поэтому вместе с будильником сборок больше не станет.
