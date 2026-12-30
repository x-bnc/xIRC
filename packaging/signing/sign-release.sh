#!/usr/bin/env sh
# Signs release artifacts. Every step runs only if its credentials are present, so the same
# script works locally and in CI.  Secrets come from environment variables (never from the repo):
#   GPG_KEY                       -> detached .asc signatures + signed SHA256SUMS (all platforms)
#   Windows (Authenticode) and macOS (codesign + notarization) are signed while they are built, before the
#   installer and the .dmg are made: see sign-windows.ps1 and sign-macos.sh, which release.yml runs.
#   DEB_GPG_KEY                   -> debsigs signature of .deb ; RPM_GPG_NAME -> rpmsign
#   XIRC_UPDATE_SIGNING_KEY       -> Ed25519 SHA256SUMS.sig checked by the in-app updater
# Binaries are signed first: Authenticode/codesign change the files, so the checksums come after.
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "${1:-dist}"
if [ -n "${DEB_GPG_KEY:-}" ] && command -v debsigs >/dev/null 2>&1; then
  for f in *.deb; do debsigs --sign=origin -k "$DEB_GPG_KEY" "$f"; done
fi
if [ -n "${RPM_GPG_NAME:-}" ] && command -v rpmsign >/dev/null 2>&1; then
  for f in *.rpm; do rpmsign --define "_gpg_name $RPM_GPG_NAME" --addsign "$f"; done
fi
sha256sum $(ls | grep -v -e '^SHA256SUMS' -e '\.asc$') > SHA256SUMS
if [ -n "${GPG_KEY:-}" ]; then
  gpg --batch --yes --local-user "$GPG_KEY" --armor --detach-sign SHA256SUMS
  for f in $(ls | grep -v -e '\.asc$' -e '^SHA256SUMS'); do gpg --batch --yes --local-user "$GPG_KEY" --armor --detach-sign "$f"; done
fi
if [ -n "${XIRC_UPDATE_SIGNING_KEY:-}" ]; then
  python3 "$HERE/../../scripts/release_sign.py" sign SHA256SUMS
fi
echo "Firmado lo que tenía credenciales disponibles; SHA256SUMS generado."
