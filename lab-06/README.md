# Лабораторная работа №6. Аутентификация и SQLite

Запустите `python main.py` или `docker compose up --build`. Тесты запускаются командой `python -B -m unittest -v`.

| Маршрут | Результат |
|---|---|
| POST `/auth/register` или `/users` | Создание профиля и учётных данных, 201 |
| POST `/auth/login` | Выдача cookie сессии, 204 |
| GET `/profile` | Профиль вошедшего пользователя |
| GET `/users` | Массив с собственным профилем |
| GET, PUT, DELETE `/users/{id}` | Просмотр, замена и удаление собственного профиля |
| POST `/auth/logout` | Завершение сессии, 204 |

## Демонстрация в PowerShell

```powershell
$base = 'http://127.0.0.1:8080'
$account = @{name='Anna'; email='anna@example.com'; age=20; password='example-test-password'} | ConvertTo-Json
Invoke-RestMethod "$base/auth/register" -Method Post -ContentType 'application/json' -Body $account
$login = @{email='anna@example.com'; password='example-test-password'} | ConvertTo-Json
Invoke-RestMethod "$base/auth/login" -Method Post -ContentType 'application/json' -Body $login -SessionVariable labSession
Invoke-RestMethod "$base/profile" -WebSession $labSession
Invoke-RestMethod "$base/auth/logout" -Method Post -WebSession $labSession
```

При запуске миграция версии 1 создаёт таблицы `accounts` и `sessions`, индексы и сохраняет версию в `PRAGMA user_version`. Существующие записи из №4 сохраняются. Они были созданы до появления паролей, поэтому демонстрация входа начинается с регистрации нового профиля.

Сервер хранит хеш пароля PBKDF2-HMAC-SHA256 с отдельной случайной солью и хеш токена сессии. Срок сессии — один час. Cookie выставляется с `HttpOnly` и `SameSite=Strict`. Для HTTPS можно включить `SECURE_COOKIES=1`. При переданном `Origin` изменения разрешаются только для источников из `ALLOWED_ORIGINS`.

## Вопросы к защите

- **Как сервер отличает пользователя в следующем запросе?** Браузер повторно отправляет cookie. Сервер сопоставляет хеш токена с действующей записью сессии.
- **В чём разница между 401 и 403?** Для 401 требуется войти. Код 403 означает, что запросу запрещён доступ, например к чужому профилю.
