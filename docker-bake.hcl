# docker buildx bake — every image of the product, multi-arch, with SBOM and provenance.
# Native CI exports each Next image by digest before assigning the joint version tag.
variable "NATIVE_BY_DIGEST" { default = "false" }
variable "TAG" { default = "dev" }
variable "REGISTRY" { default = "ghcr.io/resana-ai/shafaf" }
variable "MIRROR" { default = "docker.io" }

group "default" { targets = ["api", "ingest", "analytics", "web"] }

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

# shafaf-api: REST, MCP, the outbox relay, the event consumer and the scheduled jobs (python -m shafaf_api ...)
target "api" {
  inherits = ["_python"]
  args     = { APP = "api" }
  tags     = ["${REGISTRY}/api:${TAG}"]
}

# shafaf-ingest: salary validation, advertised-salary extraction and the moderation pipeline (python -m shafaf_ingest worker)
target "ingest" {
  inherits = ["_python"]
  args     = { APP = "ingest" }
  tags     = ["${REGISTRY}/ingest:${TAG}"]
}

# shafaf-analytics: aggregation with k-anonymity, CPI and FX (CronJobs: python -m shafaf_analytics nightly|hourly|fx)
target "analytics" {
  inherits = ["_python"]
  args     = { APP = "analytics" }
  tags     = ["${REGISTRY}/analytics:${TAG}"]
}

# shafaf-web: the public SEO site and the signed-in pages (Next.js standalone)
target "web" {
  inherits = ["_next"]
  args     = { APP = "web" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/web:${TAG}"]
}
