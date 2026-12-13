#!/bin/bash
# Run the flatpak KiCad's kicad-cli directly under bubblewrap, without `flatpak run`.
#
# Use it where `flatpak run --command=kicad-cli org.kicad.KiCad` fails, for example
# in a sandbox without the flatpak session helper ("bwrap: Can't find source path
# /run/user/1000/.flatpak-helper/monitor"):
#
#   KICAD_CLI=tools/kicad-cli-bwrap.sh tools/validate.sh
#   tools/kicad-cli-bwrap.sh version
#
# Environment:
#   FLATPAK_DIR       flatpak install root (default ~/.local/share/flatpak)
#   KICAD_CLI_HOME    writable HOME for KiCad's config (default <project>/build/kicad-home)
#   KICAD_CLI_BINDS   extra host directories to expose, space separated (the project
#                     folder and the current directory are always exposed)
set -euo pipefail
PROJ=$(cd "$(dirname "$0")/.." && pwd)
FP=${FLATPAK_DIR:-$HOME/.local/share/flatpak}
APP=$FP/app/org.kicad.KiCad/x86_64/stable/active
RUNTIME_REF=$(sed -n 's/^runtime=//p' "$APP/metadata")        # e.g. org.gnome.Sdk/x86_64/51
RT=$FP/runtime/${RUNTIME_REF%%/*}/x86_64/${RUNTIME_REF##*/}/active/files
KHOME=${KICAD_CLI_HOME:-$PROJ/build/kicad-home}
mkdir -p "$KHOME"

binds=()
for d in "$PROJ" "$PWD" ${KICAD_CLI_BINDS:-}; do
  binds+=(--bind "$d" "$d")
done

exec bwrap \
  --ro-bind "$RT" /usr --ro-bind "$APP/files" /app \
  --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin --symlink usr/sbin /sbin \
  --ro-bind /etc/passwd /etc/passwd \
  --proc /proc --dev /dev --tmpfs /tmp \
  "${binds[@]}" --bind "$KHOME" "$KHOME" \
  --setenv HOME "$KHOME" --setenv PATH /app/bin:/usr/bin --setenv LD_LIBRARY_PATH /app/lib \
  --chdir "$PWD" \
  /app/bin/kicad-cli "$@"
