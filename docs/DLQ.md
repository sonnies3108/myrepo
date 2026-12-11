# Черга недоставлених повідомлень (бонус 5)

## Налаштування

Terraform (`terraform/sqs.tf`):

- `aws_sqs_queue.dlq` — окрема черга, зберігання 14 діб.
- `aws_sqs_queue.main` має `redrive_policy = { deadLetterTargetArn = <dlq>, maxReceiveCount = 3 }`:
  якщо повідомлення було отримано 3 рази і жодного разу не видалене, SQS переносить його в DLQ.
- `visibility_timeout_seconds = 6 × lambda_timeout_seconds` = 90 с.
- Підписка Lambda на чергу має `function_response_types = ["ReportBatchItemFailures"]`:
  функція повертає список id невдалих повідомлень, решта пачки видаляється з черги.

Параметри змінюються змінними `dlq_max_receive_count` і `lambda_timeout_seconds`. Примітка: AWS радить для
Lambda-джерел `maxReceiveCount` не менше 5, бо спроби, що не відбулись через тротлінг функції, теж рахуються;
у завданні наведено приклад 3, тому за замовчуванням 3.

## Демонстрація

Потрібно покласти в чергу повідомлення **у обхід приймача** (приймач відхилив би його кодом 400).

```powershell
$q   = terraform -chdir=terraform output -raw queue_url
$dlq = terraform -chdir=terraform output -raw dlq_url

# 1. (окремий термінал) логи обробника в реальному часі
aws logs tail /aws/lambda/iot-pipeline-processor --follow --format short

# 2. запустити емулятор — «здорові» повідомлення йдуть паралельно
# 3. відправити «отруєне» повідомлення (невідомий sensor_type і value — не число)
aws sqs send-message --queue-url $q --message-body file://docs/examples/bad_message.json

# 4. через ~3–5 хвилин (3 спроби × visibility timeout) — повідомлення в DLQ
aws sqs get-queue-attributes --queue-url $dlq --attribute-names ApproximateNumberOfMessages
aws sqs receive-message --queue-url $dlq --attribute-names All --max-number-of-messages 1
```

У журналі обробника для цього повідомлення тричі з'являється рядок на кшталт
`{"event": "failed", "sqs_message_id": "…", "receive_count": "2", "error": "ValueError: invalid message: …"}`,
а рядки `processed` для решти повідомлень не припиняються — це і є доказ, що збій одного не зупиняє інші.
`aws sqs get-queue-attributes` покаже `ApproximateNumberOfMessages: 1` у DLQ.

(Якщо потрібно швидше: `terraform apply -var lambda_timeout_seconds=5` дає visibility timeout 30 с.)

## Хто і як розбирає DLQ

DLQ — це не смітник, а черга **завдань для людини**:

1. **Помітити**: алерт на метрику `ApproximateNumberOfMessagesVisible > 0` для DLQ (CloudWatch Alarm → SNS/email).
   У цій роботі алерт не створено — лише ручна перевірка; у продакшені він обов'язковий.
2. **Розібратися**: отримати повідомлення (`receive-message`), знайти в журналі обробника причину (`failed` + `error`).
3. **Виправити причину**:
   - помилка в даних (поганий датчик/емулятор) — виправити джерело, повідомлення можна видалити;
   - помилка в коді або недоступна залежність (база) — виправити й повернути повідомлення в основну чергу.
4. **Повернути (redrive)**: `aws sqs start-message-move-task --source-arn <dlq-arn> --destination-arn <queue-arn>`
   (або кнопка *Start DLQ redrive* в консолі SQS) — завдяки ідемпотентності повторна обробка безпечна.

Власник DLQ — команда, що підтримує обробник (тут — автор), а не споживач даних.
