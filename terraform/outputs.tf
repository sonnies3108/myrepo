output "api_url" {
  description = "Публічна адреса API (BASE_URL для емулятора)"
  value       = aws_apigatewayv2_api.http.api_endpoint
}

output "ingest_url" {
  value = "${aws_apigatewayv2_api.http.api_endpoint}/ingest"
}

output "history_url_example" {
  value = "${aws_apigatewayv2_api.http.api_endpoint}/sensors/temp-01/history?limit=10"
}

output "queue_url" {
  value = aws_sqs_queue.main.id
}

output "dlq_url" {
  value = aws_sqs_queue.dlq.id
}

output "processor_log_group" {
  value = aws_cloudwatch_log_group.processor.name
}

output "images_bucket" {
  value = aws_s3_bucket.images.bucket
}

output "dynamodb_table" {
  value = aws_dynamodb_table.raw.name
}

output "db_endpoint" {
  description = "Адреса бази (доступна лише зсередини VPC)"
  value       = aws_db_instance.main.address
}

output "stats_url" {
  value = "${aws_apigatewayv2_api.http.api_endpoint}/stats"
}
