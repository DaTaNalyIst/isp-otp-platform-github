# ──────────────────────────────────────────────────────────────
# Required input variables — supply via terraform.tfvars or
# -var flags. Never commit terraform.tfvars with real values.
# ──────────────────────────────────────────────────────────────

variable "private_subnet_ids" {
  description = "Private subnet IDs for ECS tasks and RDS/ElastiCache"
  type        = list(string)
}

variable "public_subnet_ids" {
  description = "Public subnet IDs for the ALB"
  type        = list(string)
}

variable "vpc_id" {
  description = "VPC ID to deploy into"
  type        = string
}

variable "domain_name" {
  description = "Primary domain for the customer portal"
  type        = string
  default     = "portal.yourdomain.com"
}

variable "admin_domain_name" {
  description = "Domain for the admin portal"
  type        = string
  default     = "admin.yourdomain.com"
}

variable "alert_email" {
  description = "Email address for CloudWatch alarm notifications"
  type        = string
}
