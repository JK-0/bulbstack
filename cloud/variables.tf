variable "name" {
  description = "Prefix for every resource, such as bulb-in"
  type        = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,18}[a-z0-9]$", var.name))
    error_message = "Use 3 to 20 lowercase letters, digits and hyphens."
  }
}

variable "region" {
  description = "AWS region, such as ap-south-1 (Mumbai)"
  type        = string
}

variable "zone" {
  description = "Domain that already has a public hosted zone in Route 53"
  type        = string
}

variable "app_host" {
  description = "Name of the API and web app, inside the zone"
  type        = string
}

variable "mqtt_host" {
  description = "Name the bulbs connect to, inside the zone. Written into every bulb, so never change it"
  type        = string
}

variable "alarm_email" {
  description = "Who gets alarm emails"
  type        = string
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "api_cpu" {
  description = "CPU units per API task. 1024 is one vCPU"
  type        = number
  default     = 256
}

variable "api_memory" {
  description = "MB of memory per API task"
  type        = number
  default     = 512
}

variable "api_min_tasks" {
  description = "Two or more keeps the API up when a data centre fails"
  type        = number
  default     = 2
}

variable "api_max_tasks" {
  type    = number
  default = 6
}

variable "db_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "db_multi_az" {
  description = "Keeps a standby database in another data centre. Roughly doubles the database cost"
  type        = bool
  default     = true
}

variable "db_password_version" {
  description = "Raise by one to change the database password"
  type        = number
  default     = 1
}

variable "deletion_protection" {
  description = "Set to false only to tear down a test environment"
  type        = bool
  default     = true
}

# The values below are set by deploy.sh

variable "image_tag" {
  type = string
}

variable "bulb_ca_pem" {
  description = "Certificate (not the key) of the authority made by factory.py"
  type        = string
}

variable "api_cert_pem" {
  description = "Certificate (not the key) the API uses to connect to AWS IoT"
  type        = string
}
