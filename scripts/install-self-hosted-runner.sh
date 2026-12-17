#!/usr/bin/env bash
#
# One-time setup: register this machine as the self-hosted GitHub Actions
# runner that publishes data changes to Heroku (.github/workflows/publish-data.yml).
#
# The canonical database lives only here, so the publish job must execute
# here. The runner installs as a systemd service in WSL and starts on boot;
# GitHub jobs queued while it is offline run when it comes back.
#
# Before running, create a registration token at:
#   https://github.com/marrrkkk/philfacilities/settings/actions/runners/new
# (tokens expire after about an hour). The script prompts for it privately;
# it is passed to config.sh and never printed or committed.
#
# Re-running after a successful registration is a no-op status report.
# To remove the runner later:
#   cd "$HOME/actions-runner-philfacilities" && sudo ./svc.sh uninstall
#   ./config.sh remove --token <a fresh removal token from the same page>
set -euo pipefail

RUNNER_DIR="${PHILFACILITIES_RUNNER_DIR:-$HOME/actions-runner-philfacilities}"
REPO_URL="${PHILFACILITIES_REPO_URL:-}"

if [[ -f "${RUNNER_DIR}/.runner" ]]; then
  echo "Runner already configured in ${RUNNER_DIR}."
  echo "Service status:"
  (cd "${RUNNER_DIR}" && ./svc.sh status) || true
  exit 0
fi

case "$(uname -m)" in
  x86_64) RUNNER_ARCH="x64" ;;
  aarch64 | arm64) RUNNER_ARCH="arm64" ;;
  *) echo "unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

if [[ -z "${RUNNER_VERSION:-}" ]]; then
  RUNNER_VERSION="$(
    curl -fsSL https://api.github.com/repos/actions/runner/releases/latest \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"].lstrip("v"))'
  )"
fi
ARCHIVE="actions-runner-linux-${RUNNER_ARCH}-${RUNNER_VERSION}.tar.gz"
URL="https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/${ARCHIVE}"

if [[ -z "${REPO_URL}" ]]; then
  REPO_URL="$(git remote get-url origin 2>/dev/null | sed -E 's#\.git$##; s#^git@github\.com:#https://github.com/#' || true)"
fi
if [[ -z "${REPO_URL}" ]]; then
  REPO_URL="https://github.com/marrrkkk/philfacilities"
fi

mkdir -p "${RUNNER_DIR}"
echo "Downloading runner ${RUNNER_VERSION} (${RUNNER_ARCH})…"
curl -fsSL -o "${RUNNER_DIR}/${ARCHIVE}" "${URL}"
tar xzf "${RUNNER_DIR}/${ARCHIVE}" -C "${RUNNER_DIR}"
rm -f "${RUNNER_DIR}/${ARCHIVE}"

TOKEN="${PHILFACILITIES_RUNNER_TOKEN:-}"
if [[ -z "${TOKEN}" ]]; then
  read -rsp "Paste the self-hosted runner registration token: " TOKEN
  echo
fi
cd "${RUNNER_DIR}"
./config.sh --unattended \
  --url "${REPO_URL}" \
  --token "${TOKEN}" \
  --name "$(hostname)-philfacilities" \
  --labels philfacilities \
  --work _work
unset TOKEN

if sudo -n true 2>/dev/null; then
  sudo ./svc.sh install
  sudo ./svc.sh start
  ./svc.sh status
else
  echo "sudo requires a password here; skipping the systemd service."
  echo "Start the runner under the Windows scheduler instead:"
  echo "  powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install-auto-publish.ps1 -Runner"
  echo "(that registers a task running: cd ${RUNNER_DIR} && ./run.sh)"
fi

echo
echo "Runner installed. The next push to main touching data/ingestion paths"
echo "queues the 'Publish data to Heroku' workflow on this machine."
echo "Watch it at ${REPO_URL}/actions."
