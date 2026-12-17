variable "app_domain" {
  description = "Dominio publico de la tienda; DNS debe apuntar a la Elastic IP resultante."
  type        = string
  default     = "dev.miguelinfra.com"
  validation {
    condition     = can(regex("^[a-z0-9.-]+$", var.app_domain))
    error_message = "Usa un nombre DNS publico en minusculas."
  }
}

variable "db_final_snapshot_identifier" {
  description = "Nombre unico para el snapshot si se destruye RDS."
  type        = string
  default     = "abuelito-academic-final-20261215"
  validation {
    condition     = can(regex("^[A-Za-z][A-Za-z0-9-]{0,254}$", var.db_final_snapshot_identifier))
    error_message = "El nombre del snapshot debe iniciar con letra y usar letras, numeros o guiones."
  }
}

variable "restore_snapshot" {
  type    = string
  default = null
}
