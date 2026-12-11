# Архітектура

Конвеєр обробки даних IoT-датчиків на serverless-сервісах AWS. Єдиний компонент, що працює
як звичайний процес, — емулятор датчиків (локально або в контейнері).

```mermaid
flowchart LR
    EM["Емулятор датчиків<br/>(Python, Docker)"] -- "POST /ingest<br/>x-api-key" --> APIGW["API Gateway<br/>HTTP API"]
    EM -- "POST /upload-url" --> APIGW
    EM -. "presigned POST<br/>(зображення ≤ 1 МБ)" .-> S3[("S3<br/>знімки камер")]

    APIGW --> ING["Lambda ingest<br/>перевірка ключа + валідація"]
    APIGW --> UPL["Lambda upload-url"]
    ING -- "SendMessage" --> SQS[["SQS<br/>measurements"]]
    UPL -. "підписує" .-> S3
    SQS -- "після 3 невдач" --> DLQ[["SQS DLQ"]]

    SQS -- "event source mapping<br/>пачки до 10" --> PROC["Lambda processor<br/>(у VPC)"]
    PROC -- "PutItem (сирі)" --> DDB[("DynamoDB<br/>sensor_id + measured_at")]
    PROC -- "INSERT ... ON CONFLICT<br/>DO NOTHING" --> RDS[("RDS PostgreSQL<br/>приватна підмережа")]
    PROC -- "HeadObject" --> S3

    APIGW -- "GET /sensors/{id}/history<br/>GET /stats" --> HIST["Lambda history<br/>(у VPC)"]
    HIST --> RDS
    HIST --> DDB
    HIST -. "presigned GET" .-> S3
```

## Компоненти

| Компонент | Сервіс | Призначення |
|---|---|---|
| Емулятор | процес / Docker | Три датчики (температура, вологість, освітленість) + камера; кожен зі своєю частотою |
| Шлюз | API Gateway HTTP API | Єдина публічна точка входу, ліміти запитів (throttling), маршрутизація на функції |
| `ingest` | Lambda | Перевіряє `x-api-key`, валідує повідомлення, кладе в чергу, відповідає `202`/`400`. Нічого не обробляє |
| Черга `measurements` | SQS (стандартна) | Буфер між приймачем і обробкою; згладжує піки, ізолює приймач від збоїв бази |
| DLQ | SQS | Повідомлення, які не вдалося обробити за 3 спроби |
| `processor` | Lambda (VPC) | Тригер — SQS. Нормалізація одиниць, перевірка діапазону, відхилення, аномалії; запис у PostgreSQL і DynamoDB |
| Реляційна БД | RDS PostgreSQL 16 | Оброблені вимірювання для запитів історії |
| Нереляційна БД | DynamoDB | Сирі вимірювання (бонус 6) |
| `history` | Lambda (VPC) | `GET /sensors/{id}/history` (SQL або DynamoDB) і `GET /stats` |
| `upload-url` | Lambda | Видає камері підписану форму для завантаження прямо в S3 (бонус 7) |
| Сховище знімків | S3 | Бінарні дані; доступ лише через IAM і підписані URL |
| Мережа | VPC без NAT | Приватні підмережі для бази і функцій; S3 і DynamoDB — через безкоштовні gateway endpoints |

## Ключові рішення

- **Приймач не обробляє дані.** Йому достатньо покласти повідомлення в чергу — докладніше в [INGEST.md](INGEST.md).
- **Одна функція-диспетчер** замість трьох окремих — обґрунтування в [PROCESSING.md](PROCESSING.md).
- **Верхня межа паралелізму обробника** (`maximum_concurrency = 5`) = верхня межа з'єднань до бази — [DATA.md](DATA.md).
- **Мінімальні права**: кожна функція має власну IAM-роль лише з потрібними діями.
- **Секрети** не в репозиторії: `api_key` — у `terraform.tfvars` (в `.gitignore`), пароль бази генерує Terraform і передає функціям змінною середовища.

## Структура репозиторію

```
emulator/    емулятор датчиків, Dockerfile, конфіг, тести
functions/   код serverless-функцій (src) і тести
terraform/   вся інфраструктура
scripts/     збірка пакета Lambda (build.ps1 / build.sh)
sql/         схема бази (для довідки; функції створюють її самі)
docs/        документація
```
