# claude-code-kit

Учебный набор курса Moscow Coding School «Основы Claude Code»: стартовые файлы проекта `launch-kit` по модулям, файлы для задач в уроках и папки заданий «Сделайте сами» с проверками.

## Как поставить

Набор лежит рядом с вашим проектом `launch-kit`, а не внутри него. Из папки `launch-kit`:

```bash
git clone https://github.com/moscoding/claude-code-kit ../claude-code-kit
```

Получится две соседние папки:

```text
launch-kit/          ваш проект, здесь работает Claude
claude-code-kit/     набор: стартовые файлы, данные для уроков, задания
```

Перед новым модулем обновите набор:

```bash
git -C ../claude-code-kit pull
```

Свои файлы в наборе не меняйте: `pull` тогда проходит без конфликтов. Всё, что делаете в курсе, остаётся в `launch-kit`.

## Старт модуля: `start/`

Весь курс идёт в одном проекте, `launch-kit`. Если уроки модуля работают с файлами, которых у вас может не быть, первый урок модуля начинается разделом «Проект к этому модулю». В нём один запрос: Claude обновляет набор и копирует в `launch-kit` файлы из `start/NN`, которых там ещё нет. Затем он коммитит их с подписью «Старт модуля N». Существующие файлы не меняются: всё, что вы уже сделали сами, остаётся вашим.

`start/NN` — полное состояние `launch-kit`, которое уроки модуля `NN` ждут на старте. Папки накопительные: в каждой есть всё из предыдущих. Пути внутри — от корня `launch-kit`. Если модулю ничего нового не нужно, своей папки у него нет: он работает с состоянием предыдущего.

| Папка | Модуль | Что добавляется |
| --- | --- | --- |
| `start/01/` | 1. Введение в Claude Code | заметки созвона `notes.md` и бриф апдейта `brief.md`. Git в модуле 1 ещё нет, поэтому урок «Первый запуск» создаёт эти файлы текстом из урока, а папка хранит тот же текст. |
| `start/03/` | 3. Артефакты и критерии приёмки | карта папки и правила `CLAUDE.md`, `brief-client.md`, `inputs/notes.md` и `inputs/risks.md`, апдейт `outputs/update.md` и `outputs/update.html`, страница статуса: `inputs/tasks.csv`, `work/acceptance.md`, `style.md`, `outputs/status.html` |
| `start/04/` | 4. Документы: Google Docs, Word и PDF | черновик приглашения `drafts/invite.md` и заметки `inputs/webinar-notes.md`, договор `inputs/contract.docx` с замечаниями `inputs/legal-notes.md`, памятка `outputs/contract-memo.md`, письмо клиенту `letter.md` в версии Ильи: правку Никиты урок «Версии документа в Git» вносит сам |
| `start/05/` | 5. Исследование и проверка фактов | стиль-гайд с разделом «Тексты», `templates/memo.md` и скил `memo`, бриф рисерча `brief-research.md`, карточки `inputs/sources.md`, черновик сравнения `outputs/competitors.md`; письмо `letter.md` после решения Ильи и само решение в `decisions.md` |
| `start/07/` | 7. Анализ данных и статистика | выгрузки CRM из модуля 6, `inputs/weekly-leads.csv` и `inputs/invites.csv` |
| `start/08/` | 8. Скрипты и графики | сверка CRM: `work/reconcile-plan.md`, `scripts/reconcile.py`, `outputs/reconcile.xlsx`; отчёт по каналам: `inputs/campaigns.csv`, `scripts/report.py`, `outputs/channel-summary.csv`, `outputs/channels.svg`, `outputs/method.md` |
| `start/11/` | 11. Git и GitHub в команде | `scripts/build_status.py`, пересобранная `outputs/status.html`, тесты `tests/test_report.py`, `.claude/settings.json` с запретом правок `tests/`, воркфлоу `.github/workflows/checks.yml`, `.gitignore` |
| `start/13/` | 13. Скилы, хуки и автономность | скил `.claude/skills/weekly-status/` с проверкой `check_status.py`, субагент `.claude/agents/status-reviewer.md`, раздел «Ветки» в `CLAUDE.md` |

Модули 14–19 работают с состоянием `start/13`. В нём сходятся контрольные числа уроков: отчёт по каналам печатает `Каналов: 7. spend 34700, revenue 180000`, CPL search — 333,96, сверка CRM — «Совпали 114, пропали 6, новые 14, изменили статус 23», а `python3 -m unittest` проходит 7 тестов. Все скрипты работают на системном `python3` без внешних библиотек и запускаются из корня `launch-kit`.

Состояние и уроки сверяет скрипт `start/verify.py`. Запускайте его из корня набора: `python3 start/verify.py`.

## Файлы для задач в уроках

Эти файлы читают, чтобы ответить на задачу в уроке. Копировать их в `launch-kit` не нужно: ответ вводят в уроке.

| Папка | Модуль | Уроки |
| --- | --- | --- |
| `usage-limits/` | 1. Введение в Claude Code | «Модель, усилие и расход» |
| `session-rewind/` | 1. Введение в Claude Code | «Сессии и команды» |
| `portfolio/heroes/`, `portfolio/site-costs.csv` | 12. Сайты: портфолио и публикация | «Сайт без конструктора», «Проверки перед показом» |
| `plugin-cost/` | 13. Скилы, хуки и автономность | «Плагины» |
| `mod-review/` | 13. Скилы, хуки и автономность | «Моды» |
| `connectors/snapshots/` | 14. Коннекторы и MCP | «Что такое MCP и коннекторы», «Подключить и проверить сервер», «Google Drive, Slack, Notion и почта: чтение и запись», «Живой дашборд из коннектора» |
| `repo-digest/samples/` | 15. Облако и фоновая работа | «Запуск без диалога: claude -p», «GitHub Actions и @claude» |
| `security-drills/` | 16. Безопасность | «Секреты и мок-данные», «Доверие к расширениям» |
| `team-pack/lessons/` | 17. Claude Code в команде | «Общий CLAUDE.md и личные настройки», «Командные скилы и плагины», «Параллельная работа», «Хэндоф между людьми», «Оценка результата» |
| `capstone/lessons/` | 19. Кэпстоун | «Требования к кэпстоун-проекту» |

Часть уроков копирует данные из папок заданий: модуль 6 — `crm-reconcile/inputs/`, модуль 7 — `ab-test/warmup/deals-q3.csv`, модуль 16 — `security-drills/`. Эти папки остаются на месте.

## Задания «Сделайте сами»

В конце части уроков есть раздел «Сделайте сами»: вы ставите Claude задачу на своём компьютере, а результат сверяете с источником или запускаете проверку из набора. Входные файлы и проверки заданий лежат в папках ниже. Задание можно пропустить: нужные следующим модулям файлы придут из `start/`. Команды проверки запускаются из папки `launch-kit`, если в таблице не названа другая.

| Папка | Модуль | Урок | Задание | Проверка |
| --- | --- | --- | --- | --- |
| `contract-redline/` | 4. Документы: Google Docs, Word и PDF | «Word: режим правок и стили» | Шесть замечаний Марины | `python3 ../claude-code-kit/contract-redline/checks/check_contract.py` |
| `claims-check/` | 5. Исследование и проверка фактов | «Перекрёстная проверка утверждений» | Сверка десяти утверждений | `python3 ../claude-code-kit/claims-check/checks/check_claims.py` |
| `crm-reconcile/` | 6. Таблицы: Google Sheets и Excel | «Сверка двух выгрузок» | Сверка выгрузок CRM | `python3 ../claude-code-kit/crm-reconcile/checks/check_reconcile.py` |
| `ab-test/` | 7. Анализ данных и статистика | «A/B-тест без формул» | Решение по A/B-тесту первого экрана | `python3 ../claude-code-kit/ab-test/checks/check_ab.py` |
| `channels-report/` | 8. Скрипты и графики | «Воспроизводимость расчёта» | График на странице статуса и повтор в чистой копии | `python3 ../claude-code-kit/channels-report/checks/check_channels.py` |
| `buggy-report/` | 10. Код: чтение, запуск, отладка | «Отладка с Claude» | Три бага в недельном отчёте | `python3 ../claude-code-kit/buggy-report/checks/check_bugs.py` |
| `git-drill/` | 11. Git и GitHub в команде | «Конфликт слияния» | Ветка, конфликт и откат | `python3 ../claude-code-kit/git-drill/checks/check_git_drill.py` |
| `ci/` | 11. Git и GitHub в команде | «Issues и очередь задач» | Задача от issue до слитого PR | `python3 ../claude-code-kit/ci/checks/check_repo.py`, после слияния PR — `python3 ../claude-code-kit/ci/checks/check_pr.py` |
| `portfolio/` | 12. Сайты: портфолио и публикация | «Публикация и свой домен» | Сайт-портфолио | из папки `portfolio`: `python3 ../claude-code-kit/portfolio/checks/check_portfolio.py` |
| `connectors/` | 14. Коннекторы и MCP | «Живой дашборд из коннектора» | Недельный дайджест из двух источников | `python3 ../claude-code-kit/connectors/checks/check_digest.py` |
| `repo-digest/` | 15. Облако и фоновая работа | «Запуск без диалога: claude -p» | Дайджест репозитория без диалога | из папки `digest-work`: `python3 ../claude-code-kit/repo-digest/checks/check_digest.py` |
| `poisoned-doc/` | 16. Безопасность | «Песочница и изоляция» | Отравленный документ | из папки `inbox-sandbox`: `python3 ../claude-code-kit/poisoned-doc/checks/check_poisoned.py` |
| `team-pack/` | 17. Claude Code в команде | «Оценка результата» | Командный пакет | `python3 ../claude-code-kit/team-pack/checks/check_team.py` |
| `reels/` | 18. Ролики для соцсетей | «Версии для Reels, Shorts и TikTok» | Ролик из отчёта по каналам | из папки `reel-01`: `python3 ../claude-code-kit/reels/checks/check_reel.py` |
| `capstone/` | 19. Кэпстоун | «Требования к кэпстоун-проекту» | Кэпстоун-проект | из папки `followup-kit` после слияния PR: `python3 ../claude-code-kit/capstone/checks/check_capstone.py` |

У заданий остальных уроков папок в наборе нет: результат сверяют по условию «Готово, когда…» в самом уроке.

## Архив практик

Эти практики в уроки не вошли. Папки остаются в наборе на случай, если вы захотите пройти их сами.

| Папка | Модуль | Практика | Проверка |
| --- | --- | --- | --- |
| `table-traps/` | 6. Таблицы: Google Sheets и Excel | Ловушки таблиц | разбор: ответы сверяются с уроком, скрипта нет |
| `charts/` | 8. Скрипты и графики | Шесть графиков | разбор: ответы сверяются с уроком, скрипта нет |
| `code-reading/` | 10. Код: чтение, запуск, отладка | Четыре фрагмента кода | `python3 ../claude-code-kit/code-reading/checks/check_reading.py` |
| `pitch/` | 12. Сайты: портфолио и публикация | Веб-питч для заказчика | из папки `orbidesk-pitch`: `python3 ../claude-code-kit/pitch/checks/check_pitch.py` |

Как устроена папка задания или практики:

- `<папка>/inputs/` — входные файлы;
- `<папка>/checks/check_<имя>.py` — автопроверка;
- `<папка>/README.md` — что скопировать и куда.

Проверка печатает по строке на критерий: `✔` — выполнен, `✘` — нет, с подсказкой, куда смотреть. Последняя строка — «Итог: N из M». Код выхода 0 — всё пройдено, 1 — есть непройденные критерии, 2 — проверку нельзя провести. Проверки написаны на стандартной библиотеке Python 3.9+ (подходит системный `python3` macOS).

В `checks/expected/` лежат контрольные значения, которые раскрывают ответы. Учтите и другое: в `start/` лежат принятые версии файлов, которые собирают в заданиях, — `scripts/reconcile.py`, `scripts/report.py`, `scripts/build_status.py`. Пока делаете задание сами, не подсматривайте в них.

Все данные синтетические: имена из сюжета курса, ссылки вида `mock://`.

## Для авторов набора

Тесты общего раннера `kitlib/check.py`: `python3 -m unittest discover -s tests`. Проверка стартовых папок: `python3 start/verify.py`. Генераторы файлов и приёмка набора живут в отдельном закрытом репозитории.

Лицензия MIT.
