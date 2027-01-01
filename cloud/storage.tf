# firmware: update files, downloaded by bulbs through CloudFront
# ops: bulb lists waiting to be imported. Deleted after 7 days

resource "aws_s3_bucket" "main" {
  for_each      = toset(["firmware", "ops"])
  bucket        = "${var.name}-${each.key}-${local.account}"
  force_destroy = !var.deletion_protection
}

resource "aws_s3_bucket_public_access_block" "main" {
  for_each                = aws_s3_bucket.main
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "ops" {
  bucket = aws_s3_bucket.main["ops"].id
  rule {
    id     = "expire"
    status = "Enabled"
    filter {}
    expiration {
      days = 7
    }
  }
}

resource "aws_cloudfront_origin_access_control" "firmware" {
  name                              = "${var.name}-firmware"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

data "aws_cloudfront_cache_policy" "optimized" {
  name = "Managed-CachingOptimized"
}

resource "aws_cloudfront_distribution" "firmware" {
  enabled = true
  comment = "${var.name} firmware"

  origin {
    origin_id                = "firmware"
    domain_name              = aws_s3_bucket.main["firmware"].bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.firmware.id
  }

  default_cache_behavior {
    target_origin_id       = "firmware"
    viewer_protocol_policy = "https-only"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = data.aws_cloudfront_cache_policy.optimized.id
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }
}

resource "aws_s3_bucket_policy" "firmware" {
  bucket = aws_s3_bucket.main["firmware"].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "cloudfront.amazonaws.com" }
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.main["firmware"].arn}/*"
      Condition = { StringEquals = { "AWS:SourceArn" = aws_cloudfront_distribution.firmware.arn } }
    }]
  })
  depends_on = [aws_s3_bucket_public_access_block.main]
}
