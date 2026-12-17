terraform {
  backend "s3" {
    bucket       = "abuelito-eks-tfstate-455982475279-us-east-1"
    key          = "abuelito/academic/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
