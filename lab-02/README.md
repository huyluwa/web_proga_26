# Лабораторная работа №2. REST API

Запустите `python main.py` или `docker compose up --build` из этой папки. Спецификация доступна на [http://127.0.0.1:8080/openapi.json](http://127.0.0.1:8080/openapi.json).

| Метод | Путь | Успешный код |
|---|---|---|
| GET | `/users` | 200 |
| POST | `/users` | 201, заголовок `Location` |
| GET | `/users/{id}` | 200 |
| PUT | `/users/{id}` | 200 |
| DELETE | `/users/{id}` | 204 |

```powershell
$base = 'http://127.0.0.1:8080/users'
$body = @{name='Anna'; email='anna@example.com'; age=20} | ConvertTo-Json
$user = Invoke-RestMethod $base -Method Post -ContentType 'application/json' -Body $body
$url = "$base/$($user.id)"
Invoke-RestMethod $base
Invoke-RestMethod $url
$body = @{name='Anna Petrova'; email='anna@example.com'; age=21} | ConvertTo-Json
Invoke-RestMethod $url -Method Put -ContentType 'application/json' -Body $body
(Invoke-WebRequest $url -Method Delete -UseBasicParsing).StatusCode
```

Данные находятся в памяти процесса. Тело POST и PUT содержит три поля с типами из OpenAPI. При неверной структуре обработчик возвращает 400.

## Вопросы к защите

- **Что делает PUT?** Заменяет целиком представление пользователя по указанному ID. Повтор с такими же данными приводит к тому же состоянию ресурса.
- **Зачем возвращать Location при создании?** Клиент получает адрес созданного ресурса.
