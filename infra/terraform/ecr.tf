resource "aws_ecr_repository" "familyos" {
  name                 = var.ecr_repository_name
  image_tag_mutability = "MUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }

  tags = {
    Name = var.ecr_repository_name
  }
}

resource "aws_ecr_lifecycle_policy" "familyos" {
  repository = aws_ecr_repository.familyos.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep last 10 images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 10
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

# Build and push Docker image
resource "docker_image" "familyos" {
  name = "${aws_ecr_repository.familyos.repository_url}:latest"

  build {
    context    = "${path.module}/../../"
    dockerfile = "Dockerfile"
    tag        = ["${aws_ecr_repository.familyos.repository_url}:latest"]
  }

  triggers = {
    dir_sha1 = sha1(join("", [
      filesha1("${path.module}/../../main.py"),
      filesha1("${path.module}/../../requirements.txt"),
      filesha1("${path.module}/../../Dockerfile"),
    ]))
  }
}

resource "docker_registry_image" "familyos" {
  name          = docker_image.familyos.name
  keep_remotely = true
}
