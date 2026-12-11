# Лабораторна робота 3 — обробка даних IoT-сенсорів serverless-технологіями (AWS)

Конвеєр: **емулятор датчиків → API Gateway → Lambda `ingest` → SQS → Lambda `processor` → PostgreSQL (RDS) + DynamoDB →
Lambda `history` → `GET /sensors/{id}/history`**. Камера передає знімки напряму в S3 за підписаним URL.
Уся інфраструктура описана в Terraform. Схема й обґрунтування — у [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Публічна адреса приймача:** `https://ms0ostm386.execute-api.eu-north-1.amazonaws.com` — вставте значення з
`terraform output api_url` після розгортання (`POST /ingest`, `POST /upload-url`, `GET /sensors/{id}/history`, `GET /stats`).

## Що реалізовано

| № | Завдання | Бали | Де |
|---|---|---|---|
| 1 | Емулятор датчиків (3 типи + камера) | 3 | [emulator/](emulator/) |
| 2 | Приймання в чергу (`202`/`400`, `x-api-key`) | 2 | [docs/INGEST.md](docs/INGEST.md), `functions/src/ingest.py` |
| 3 | Обробка функціями, ідемпотентність | 3 | [docs/PROCESSING.md](docs/PROCESSING.md), `functions/src/processor.py` |
| 4 | Збереження і читання історії | 2 | [docs/DATA.md](docs/DATA.md), `functions/src/history.py` |
| 5 | Черга недоставлених повідомлень (бонус) | 1 | [docs/DLQ.md](docs/DLQ.md) |
| 6 | DynamoDB для сирих даних (бонус) | 2 | [docs/NOSQL.md](docs/NOSQL.md) |
| 7 | Знімки камери через S3 (бонус) | 2 | [docs/BLOB.md](docs/BLOB.md) |

Підготовка до захисту (сценарій демонстрації, вартість, відповіді на 21 питання): [docs/DEFENSE.md](docs/DEFENSE.md).

## Структура

```
emulator/    емулятор (emulator.py, Dockerfile, config.example.yaml, tools/local_receiver.py, tests/)
functions/   src/ — ingest, upload_url, processor, history, common/ ; tests/
terraform/   VPC, RDS, SQS+DLQ, Lambda, API Gateway, DynamoDB, S3, IAM
scripts/     build.ps1 / build.sh — збирають пакет Lambda
sql/         schema.sql
docs/        ARCHITECTURE, INGEST, PROCESSING, DATA, DLQ, NOSQL, BLOB, DEFENSE
```

## Розгортання (PowerShell)

Потрібні: AWS CLI з налаштованим профілем (окремий IAM-користувач, як у лабораторній 1), Terraform ≥ 1.5, Python 3.12+.

```powershell
# 1. зібрати пакет функцій (код + залежності) у build\package
.\scripts\build.ps1

# 2. інфраструктура
cd terraform
copy terraform.tfvars.example terraform.tfvars     # вписати свій api_key (≥ 16 символів); файл у .gitignore
terraform init
terraform apply                                     # ≈ 8–12 хвилин, більшість часу — створення RDS
terraform output api_url

# 3. емулятор
cd ..\emulator
$env:BASE_URL = terraform -chdir=..\terraform output -raw api_url
$env:API_KEY  = "<той самий ключ>"
$env:RUN_SECONDS = 300
python emulator.py          # або docker, див. emulator/README.md

# 4. перевірка
$api = $env:BASE_URL
curl.exe -s "$api/stats" -H "x-api-key: $env:API_KEY"
curl.exe -s "$api/sensors/temp-01/history?limit=5" -H "x-api-key: $env:API_KEY"
```

Видалення після захисту (обов'язково — RDS коштує постійно):

```powershell
cd terraform
terraform destroy
```

Видалення VPC може тривати кілька хвилин через мережеві інтерфейси функцій. Після `destroy` перевірте в консолі AWS, що RDS немає.

## Тести

```powershell
pip install pytest aiohttp pyyaml pillow pg8000
python -m pytest emulator\tests functions\tests         # юніт-тести; інтеграційні пропускаються без TEST_DB_HOST
```

Інтеграційні тести (`functions/tests/test_integration.py`) працюють із реальним PostgreSQL і моками SQS/S3/DynamoDB (`moto`):

```bash
pip install "moto[sqs,s3,dynamodb]" boto3
TEST_DB_HOST=localhost TEST_DB_PORT=5432 python -m pytest functions/tests   # база lab3, користувач postgres, без SSL
```

Щоб перевірити саме той пакет, що піде в Lambda: `LAMBDA_SRC=build/package` (після `scripts/build.*`).

## Безпека й секрети

- `api_key` — лише в `terraform/terraform.tfvars` (у `.gitignore`); пароль бази генерує Terraform і передає функціям змінними середовища.
- Стан Terraform (`terraform.tfstate`) містить ці значення, тому він теж у `.gitignore`; не комітьте його.
- База без публічної адреси, у приватних підмережах; доступ лише з security group функцій.
- Бакет зі знімками закритий (`block_public_access`), доступ — лише через IAM і підписані URL.
- Кожна функція має власну IAM-роль із мінімальними правами.
