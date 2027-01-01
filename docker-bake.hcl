# docker buildx bake — every image of the product, multi-arch, with SBOM and provenance.
# Native CI exports each Next image by digest before assigning the joint version tag.
variable "NATIVE_BY_DIGEST" { default = "false" }
variable "TAG" { default = "dev" }
variable "REGISTRY" { default = "ghcr.io/resana-ai/tavan" }
variable "MIRROR" { default = "docker.io" }

group "default" { targets = ["api", "grader", "sandbox", "web", "player"] }

target "_python" {
  dockerfile = "deploy/docker/python.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
  args       = { MIRROR = MIRROR }
}

target "_next" {
  dockerfile = "deploy/docker/next.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
  args       = { MIRROR = MIRROR }
}

# tavan-api: REST /v1, the MCP server (/mcp), badges, the outbox relay, event consumers and the scheduler (python -m tavan_api)
target "api" {
  inherits = ["_python"]
  args     = { APP = "api" }
  tags     = ["${REGISTRY}/api:${TAG}"]
}

# tavan-grader: scoring, IRT calibration and the integrity module (python -m tavan_grader)
target "grader" {
  inherits = ["_python"]
  args     = { APP = "grader" }
  tags     = ["${REGISTRY}/grader:${TAG}"]
}

# tavan-sandbox: runs candidates' code under gVisor; language runtimes included (python -m tavan_sandbox)
target "sandbox" {
  inherits   = ["_python"]
  dockerfile = "deploy/docker/sandbox.Dockerfile"
  tags       = ["${REGISTRY}/sandbox:${TAG}"]
}

# tavan-web: dashboards, the catalogue and the public badge page (tavan.resana.ai)
target "web" {
  inherits = ["_next"]
  args     = { APP = "web" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/web:${TAG}"]
}

# tavan-player: the exam player, a separate minimal app (play.tavan.resana.ai)
target "player" {
  inherits = ["_next"]
  args     = { APP = "player" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/player:${TAG}"]
}
