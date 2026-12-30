# L'archive des preuves : un bucket S3 privé, et un rôle qui peut seulement y déposer.

terraform {
  required_version = ">= 1.17"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  description = "La région AWS du compte"
  type        = string
  default     = "eu-north-1" # Stockholm
}

variable "identite_github" {
  description = "Le workflow autorisé : repo:PROPRIETAIRE@ID/DEPOT@ID:ref:refs/heads/main"
  type        = string
}

# ---------- 1. Le bucket ----------

resource "aws_s3_bucket" "preuves" {
  bucket_prefix = "devis-preuves-" # AWS ajoute une fin unique
}

# Personne sur Internet ne peut lire les preuves.
resource "aws_s3_bucket_public_access_block" "preuves" {
  bucket                  = aws_s3_bucket.preuves.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Si un fichier est remplacé, l'ancienne version est gardée.
resource "aws_s3_bucket_versioning" "preuves" {
  bucket = aws_s3_bucket.preuves.id
  versioning_configuration {
    status = "Enabled"
  }
}

# Les fichiers sont chiffrés sur les disques d'AWS.
resource "aws_s3_bucket_server_side_encryption_configuration" "preuves" {
  bucket = aws_s3_bucket.preuves.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Les preuves sont supprimées après un an : on ne paie pas pour toujours.
resource "aws_s3_bucket_lifecycle_configuration" "preuves" {
  bucket = aws_s3_bucket.preuves.id
  rule {
    id     = "supprimer-apres-un-an"
    status = "Enabled"
    filter {}
    expiration {
      days = 365
    }
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

# ---------- 2. Le rôle pour GitHub Actions ----------

# AWS accepte les cartes d'identité (jetons OIDC) données par GitHub.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

# QUI peut prendre le rôle ? Seulement ce dépôt, sur la branche main.
data "aws_iam_policy_document" "qui" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [var.identite_github]
    }
  }
}

# QUOI ? Seulement déposer. Ni lire, ni lister, ni supprimer.
data "aws_iam_policy_document" "quoi" {
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.preuves.arn}/preuves/*"]
  }
}

resource "aws_iam_role" "archive" {
  name               = "github-archive-preuves"
  assume_role_policy = data.aws_iam_policy_document.qui.json
}

resource "aws_iam_role_policy" "archive" {
  name   = "deposer-les-preuves"
  role   = aws_iam_role.archive.id
  policy = data.aws_iam_policy_document.quoi.json
}

# ---------- 3. Les valeurs à donner à GitHub ----------

output "bucket" {
  value = aws_s3_bucket.preuves.id
}

output "role" {
  value = aws_iam_role.archive.arn
}
