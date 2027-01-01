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

variable "customer_host" {
  description = "Name of the customer app, inside the zone"
  type        = string
}

variable "factory_host" {
  description = "Name of the factory app, inside the zone"
  type        = string
}

variable "factory_allowed_cidrs" {
  description = "Networks that may open the factory app, such as your factory's fixed address as 203.0.113.7/32. At most 4"
  type        = list(string)
  default     = ["0.0.0.0/0"]
  validation {
    condition     = length(var.factory_allowed_cidrs) >= 1 && length(var.factory_allowed_cidrs) <= 4
    error_message = "Give 1 to 4 networks."
  }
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

variable "app_cpu" {
  description = "CPU units per copy of each app. 1024 is one vCPU"
  type        = number
  default     = 256
}

variable "app_memory" {
  description = "MB of memory per copy of each app"
  type        = number
  default     = 512
}

variable "customer_min_tasks" {
  description = "Two or more keeps the customer app up when a data centre fails"
  type        = number
  default     = 2
}

variable "customer_max_tasks" {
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
  description = "Certificate (not the key) of the authority that signs bulbs"
  type        = string
}

variable "api_csr_pem" {
  description = "Certificate request for the customer app's connection to AWS IoT"
  type        = string
}
