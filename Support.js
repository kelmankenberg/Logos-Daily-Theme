.pragma library

var repositoryUrl = "https://github.com/kelmankenberg/Logos-Daily-Theme"

function manifestVersion(text) {
  var manifest = JSON.parse(text)
  if (typeof manifest.version !== "string"
      || !/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/.test(manifest.version))
    throw new Error("Missing or invalid plugin version in manifest.json")
  return manifest.version
}

function issueUrl(kind, version) {
  if (kind !== "bug" && kind !== "feature")
    throw new Error("Unknown issue type")
  manifestVersion(JSON.stringify({version: version}))
  var template = kind === "bug" ? "bug_report.yml" : "feature_request.yml"
  return repositoryUrl + "/issues/new?template=" + template
    + "&plugin_version=" + encodeURIComponent(version)
}
