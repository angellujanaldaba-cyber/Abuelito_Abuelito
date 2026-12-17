resource "aws_ecr_repository" "app" {
  name                 = "abuelito-academic-web"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false
  image_scanning_configuration {
    scan_on_push = true
  }
  encryption_configuration {
    encryption_type = "AES256"
  }
}

resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Conservar los 10 releases etiquetados mas recientes"
      selection = {
        tagStatus     = "tagged"
        tagPrefixList = ["web-", "migrator-"]
        countType     = "imageCountMoreThan"
        countNumber   = 10
      }
      action = { type = "expire" }
    }]
  })
}

resource "aws_iam_role" "instance" {
  permissions_boundary = "arn:aws:iam::455982475279:policy/abuelito-academic-limit"
  name                 = "abuelito-academic-ec2"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "runtime" {
  name = "abuelito-academic-runtime"
  role = aws_iam_role.instance.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"]
        Resource = aws_ecr_repository.app.arn
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:DescribeSecret", "secretsmanager:GetSecretValue"]
        Resource = [aws_secretsmanager_secret.application_database.arn, aws_db_instance.app.master_user_secret[0].secret_arn]
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:PutSecretValue"]
        Resource = aws_secretsmanager_secret.application_database.arn
      },
      {
        Effect   = "Allow"
        Action   = ["rds:DescribeDBInstances"]
        Resource = "*"
      }
    ]
  })
}

resource "aws_iam_instance_profile" "app" {
  name = "abuelito-academic-ec2"
  role = aws_iam_role.instance.name
}

resource "aws_instance" "app" {
  ami                         = data.aws_ssm_parameter.amazon_linux_2023_arm64.value
  instance_type               = "t4g.medium"
  subnet_id                   = aws_subnet.public.id
  vpc_security_group_ids      = [aws_security_group.app.id]
  iam_instance_profile        = aws_iam_instance_profile.app.name
  associate_public_ip_address = true
  lifecycle {
    # El bootstrap solo se ejecuta al crear la instancia.
    ignore_changes = [user_data]
  }
  user_data = templatefile("${path.module}/bootstrap.sh.tftpl", {
    app_domain          = var.app_domain
    aws_region          = "us-east-1"
    ecr_repository_url  = aws_ecr_repository.app.repository_url
    database_host       = aws_db_instance.app.address
    database_name       = aws_db_instance.app.db_name
    database_master_arn = aws_db_instance.app.master_user_secret[0].secret_arn
    database_app_arn    = aws_secretsmanager_secret.application_database.arn
  })
  root_block_device {
    volume_type           = "gp3"
    volume_size           = 30
    encrypted             = true
    delete_on_termination = true
  }
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
    instance_metadata_tags      = "disabled"
  }
  depends_on = [aws_db_instance.app, aws_iam_role_policy.runtime, aws_iam_role_policy_attachment.ssm]
}

resource "aws_eip" "app" {
  domain   = "vpc"
  instance = aws_instance.app.id
}

# El secreto existe fuera de este ciclo. No leer su contenido en Terraform.
resource "aws_iam_role_policy" "payments" {
  name = "abuelito-academic-mp-read"
  role = aws_iam_role.instance.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = "arn:aws:secretsmanager:us-east-1:455982475279:secret:abuelito/academic/mercadopago-??????"
    }]
  })
}
