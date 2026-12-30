#!/usr/bin/env bash
# Signs xIRC.app (hardened runtime) or a .dmg, and notarizes the .dmg with Apple (release.yml runs it).
#   sign-macos.sh app PATH/xIRC.app
#   sign-macos.sh dmg PATH/xIRC-VERSION.dmg
# Credentials come only from environment variables (GitHub secrets), never from the repository:
#   MACOS_CERT_P12_BASE64, MACOS_CERT_PASSWORD   "Developer ID Application" certificate (.p12) in base64
#   MACOS_SIGN_IDENTITY                           e.g. "Developer ID Application: Name (TEAMID)"
#   APPLE_ID, APPLE_TEAM_ID, APPLE_APP_PASSWORD   for notarization (app-specific password)
# Without a certificate it signs nothing and says so. With one, any error stops the release.
set -euo pipefail
what="$1" target="$2"
here="$(cd "$(dirname "$0")" && pwd)"

if [[ -z "${MACOS_CERT_P12_BASE64:-}" ]]; then
  echo "::notice::No macOS signing certificate (secret MACOS_CERT_P12_BASE64): $target is not signed or notarized."
  exit 0
fi
for v in MACOS_CERT_PASSWORD MACOS_SIGN_IDENTITY; do
  [[ -n "${!v:-}" ]] || { echo "::error::MACOS_CERT_P12_BASE64 is set but $v is missing"; exit 1; }
done

keychain="${RUNNER_TEMP:-/tmp}/xirc-signing.keychain-db"
if [[ ! -f "$keychain" ]]; then        # a temporary keychain only for this build, deleted by the runner
  kc_pass="$(openssl rand -hex 24)"
  p12="${RUNNER_TEMP:-/tmp}/xirc-signing.p12"
  trap 'rm -f "$p12"' EXIT
  printf '%s' "$MACOS_CERT_P12_BASE64" | base64 --decode > "$p12"
  security create-keychain -p "$kc_pass" "$keychain"
  security set-keychain-settings -lut 3600 "$keychain"
  security unlock-keychain -p "$kc_pass" "$keychain"
  security import "$p12" -k "$keychain" -P "$MACOS_CERT_PASSWORD" -T /usr/bin/codesign
  security set-key-partition-list -S apple-tool:,apple: -s -k "$kc_pass" "$keychain" >/dev/null
  security list-keychains -d user -s "$keychain" $(security list-keychains -d user | tr -d '"')
  rm -f "$p12"
fi

case "$what" in
  app)
    # inside out: every library and the Python runtime first, then the bundle itself
    find "$target/Contents" -type f \( -name "*.dylib" -o -name "*.so" -o -perm -u+x \) -print0 |
      while IFS= read -r -d '' f; do
        if file "$f" | grep -q "Mach-O"; then
          codesign --force --timestamp --options runtime --entitlements "$here/../macos/entitlements.plist" \
            --keychain "$keychain" --sign "$MACOS_SIGN_IDENTITY" "$f"
        fi
      done
    codesign --force --timestamp --options runtime --entitlements "$here/../macos/entitlements.plist" \
      --keychain "$keychain" --sign "$MACOS_SIGN_IDENTITY" "$target"
    codesign --verify --deep --strict --verbose=2 "$target"
    echo "Signed and verified: $target"
    ;;
  dmg)
    codesign --force --timestamp --keychain "$keychain" --sign "$MACOS_SIGN_IDENTITY" "$target"
    codesign --verify --verbose=2 "$target"
    for v in APPLE_ID APPLE_TEAM_ID APPLE_APP_PASSWORD; do
      [[ -n "${!v:-}" ]] || { echo "::error::the .dmg is signed but $v is missing, so it cannot be notarized"; exit 1; }
    done
    xcrun notarytool submit "$target" --apple-id "$APPLE_ID" --team-id "$APPLE_TEAM_ID" \
      --password "$APPLE_APP_PASSWORD" --wait --timeout 30m
    xcrun stapler staple "$target"
    xcrun stapler validate "$target"
    spctl --assess --type open --context context:primary-signature --verbose=2 "$target"
    echo "Signed, notarized and stapled: $target"
    ;;
  *) echo "usage: sign-macos.sh app|dmg PATH" >&2; exit 2 ;;
esac
