data "aws_rds_engine_version" "postgres" {
  engine  = "postgres"
  version = "16"
  latest  = true
}

resource "aws_db_subnet_group" "app" {
  name       = "${local.name}-db"
  subnet_ids = [for subnet in aws_subnet.private : subnet.id]
}

resource "aws_db_instance" "app" {
  snapshot_identifier             = var.restore_snapshot
  identifier                      = "abuelito-academic-db"
  engine                          = "postgres"
  engine_version                  = data.aws_rds_engine_version.postgres.version
  engine_lifecycle_support        = "open-source-rds-extended-support-disabled"
  instance_class                  = "db.t4g.micro"
  allocated_storage               = 20
  storage_type                    = "gp3"
  storage_encrypted               = true
  db_name                         = "abuelito"
  username                        = "abuelito_admin"
  manage_master_user_password     = true
  db_subnet_group_name            = aws_db_subnet_group.app.name
  vpc_security_group_ids          = [aws_security_group.database.id]
  publicly_accessible             = false
  multi_az                        = false
  backup_retention_period         = 7
  backup_window                   = "08:00-09:00"
  maintenance_window              = "sun:09:00-sun:10:00"
  auto_minor_version_upgrade      = true
  copy_tags_to_snapshot           = true
  deletion_protection             = false
  skip_final_snapshot             = false
  final_snapshot_identifier       = var.db_final_snapshot_identifier
  enabled_cloudwatch_logs_exports = ["postgresql"]
  performance_insights_enabled    = false
  depends_on                      = [aws_vpc_security_group_ingress_rule.postgres_from_app]
}

resource "aws_secretsmanager_secret" "application_database" {
  name                    = "abuelito/academic/database"
  description             = "Credencial PostgreSQL de aplicacion; generada en el primer arranque EC2."
  recovery_window_in_days = 0
}
