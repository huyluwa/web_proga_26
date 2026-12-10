# Лабораторная работа №4. Слои и SQLite

Запустите `python main.py` или `docker compose up --build` из этой папки.

| Слой | Файл | Ответственность |
|---|---|---|
| Handler | `handler.py` | Маршруты, разбор запросов, JSON и HTTP-статусы |
| Service | `service.py` | Валидация и бизнес-правила |
| Repository | `repository.py` | Подключение к SQLite и запросы с параметрами |

`main.py` создаёт репозиторий, передаёт его сервису и передаёт сервис HTTP-обработчику. Настройки читаются из `APP_HOST`, `APP_PORT`, `DB_PATH` и `LOG_LEVEL`.

## Демонстрация

```powershell
$url = 'http://127.0.0.1:8080/users'
$body = @{name='Anna'; email='anna@example.com'; age=20} | ConvertTo-Json
Invoke-RestMethod $url -Method Post -ContentType 'application/json' -Body $body
```

Перезапустите сервер и выполните `Invoke-RestMethod $url`. Запись останется в SQLite. При локальном запуске путь по умолчанию — `data/users.sqlite3`, в Docker используется том `users-data`. Протокол локальной проверки 31 запроса находится в `verification.txt`.

## Вопросы к защите

- **Зачем внедрять зависимости?** Можно заменить репозиторий заглушкой, а сервис тестировать отдельно от SQLite и HTTP.
- **Где гарантируется уникальность email?** Ограничением `UNIQUE` в SQLite. Сервис преобразует конфликт в ошибку, а обработчик возвращает 409.
