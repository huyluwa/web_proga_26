# Лабораторная работа №7. Транзакции и оптимизация запросов

Запустите `python main.py` или `docker compose up --build` из этой папки.

| Маршрут | Результат |
|---|---|
| GET `/wallet` | Текущий баланс. Начальное значение — 1000 |
| POST `/transfers` | Перевод по полям `recipient_id` и `amount` |
| GET `/transfers` | Последние 50 переводов текущего пользователя |

```powershell
$base = 'http://127.0.0.1:8080'
$password = 'example-test-password'
$anna = @{name='Anna'; email='anna@example.com'; age=20; password=$password} | ConvertTo-Json
$boris = @{name='Boris'; email='boris@example.com'; age=21; password=$password} | ConvertTo-Json
Invoke-RestMethod "$base/auth/register" -Method Post -ContentType 'application/json' -Body $anna
$recipient = Invoke-RestMethod "$base/auth/register" -Method Post -ContentType 'application/json' -Body $boris
$login = @{email='anna@example.com'; password=$password} | ConvertTo-Json
Invoke-RestMethod "$base/auth/login" -Method Post -ContentType 'application/json' -Body $login -SessionVariable labSession

$body = @{recipient_id=$recipient.id; amount=700} | ConvertTo-Json
Invoke-RestMethod "$base/transfers" -Method Post -WebSession $labSession -ContentType 'application/json' -Body $body
Invoke-RestMethod "$base/wallet" -WebSession $labSession
Invoke-RestMethod "$base/transfers" -WebSession $labSession
```

При нехватке средств API возвращает 409. Профиль, связанный с историей переводов, также возвращает 409 при удалении.

## Воспроизводимая проверка

```powershell
python -B -m unittest -v
python -B query_demo.py
```

Миграция версии 2 добавляет баланс, журнал и индексы по отправителю и получателю. В тесте два параллельных перевода по 700 с баланса 1000 дают один 201 и один 409. Итоговые балансы — 300 и 1700. При принудительной ошибке записи в журнал откатываются оба изменения баланса.

Скрипт на 20 000 записей сравнивает `SCAN transfers` с поиском по `transfers_recipient_idx`. Время зависит от компьютера. Для 50 строк по одному запросу на перевод и двум отдельным запросам на имена потребовался бы 101 SQL-запрос. API получает данные одним `SELECT` с двумя `JOIN`.

## Вопросы к защите

- **Как предотвращается двойное списание?** `BEGIN IMMEDIATE` сериализует записи, а условие `balance >= ?` проверяется в самом `UPDATE`.
- **Что показывает EXPLAIN QUERY PLAN?** Как SQLite получает строки, например полным перебором или поиском по индексу.
