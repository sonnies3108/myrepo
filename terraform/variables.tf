variable "aws_region" {
  description = "Регіон AWS (той самий, що в лабораторній 1)"
  type        = string
  default     = "eu-central-1"
}

variable "project" {
  description = "Префікс імен ресурсів"
  type        = string
  default     = "iot-pipeline"
}

variable "api_key" {
  description = "Ключ доступу до API (заголовок x-api-key). Задається в terraform.tfvars, який у .gitignore"
  type        = string
  sensitive   = true
  validation {
    condition     = length(var.api_key) >= 16
    error_message = "api_key має бути щонайменше 16 символів."
  }
}

variable "lambda_timeout_seconds" {
  description = "Тайм-аут функції-обробника; visibility timeout черги = 6 × це значення"
  type        = number
  default     = 15
}

variable "processor_max_concurrency" {
  description = "Максимум одночасних викликів обробника з черги = верхня межа з'єднань з базою"
  type        = number
  default     = 5
  validation {
    condition     = var.processor_max_concurrency >= 2
    error_message = "SQS maximum_concurrency не може бути меншим за 2."
  }
}

variable "dlq_max_receive_count" {
  description = "Скільки разів повідомлення пробують обробити, перш ніж воно потрапить у DLQ"
  type        = number
  default     = 3
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "log_retention_days" {
  type    = number
  default = 7
}

variable "api_throttle_rate" {
  description = "Ліміт запитів на секунду для всього API (захист безкоштовних лімітів)"
  type        = number
  default     = 300
}

variable "api_throttle_burst" {
  type    = number
  default = 600
}
