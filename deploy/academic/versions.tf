terraform {
  required_version = ">= 1.10.0, < 2.0.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region              = "us-east-1"
  allowed_account_ids = ["455982475279"]
  default_tags {
    tags = {
      Project   = "abuelito-academic"
      ManagedBy = "Terraform"
      Purpose   = "learning"
    }
  }
}

data "aws_caller_identity" "current" {}

data "aws_ssm_parameter" "amazon_linux_2023_arm64" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}
