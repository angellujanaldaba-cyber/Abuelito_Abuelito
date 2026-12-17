output "app_url" {
  value = "https://${var.app_domain}"
}

output "app_ipv4" {
  value = aws_eip.app.public_ip
}

output "instance_id" {
  value = aws_instance.app.id
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "database_endpoint" {
  value = aws_db_instance.app.address
}

output "database_application_secret_arn" {
  value = aws_secretsmanager_secret.application_database.arn
}
