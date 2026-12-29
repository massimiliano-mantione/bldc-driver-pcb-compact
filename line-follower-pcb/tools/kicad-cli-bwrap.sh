#!/bin/bash
# Run the flatpak KiCad's kicad-cli directly under bubblewrap, without `flatpak run`.
#
# Use it where `flatpak run --command=kicad-cli org.kicad.KiCad` fails, for example
# in a sandbox without the flatpak session helper ("bwrap: Can't find source path
# /run/user/1000/.flatpak-helper/monitor"):
#
#   KICAD_CLI=tools/kicad-cli-bwrap.sh tools/validate.sh
#   tools/kicad-cli-bwrap.sh version
#   tools/kicad-cli-bwrap.sh --python script.py ...   # KiCad's Python, with the pcbnew module
#
# Environment:
#   FLATPAK_DIR       flatpak install root (default ~/.local/share/flatpak)
#   KICAD_CLI_HOME    writable HOME for KiCad's config (default <project>/build/kicad-home)
#   KICAD_CLI_BINDS   extra host directories to expose, space separated (the project
#                     folder and the current directory are always exposed)
#   KICAD_3D_DIR      KiCad's 3D model library (default: the flatpak Packages3D
#                     extension); mounted as ${KICAD10_3DMODEL_DIR} for `pcb render`
set -euo pipefail
PROJ=$(cd "$(dirname "$0")/../.." && pwd)   # repository root: the libraries of the sibling projects are used too
FP=${FLATPAK_DIR:-$HOME/.local/share/flatpak}
APP=$FP/app/org.kicad.KiCad/x86_64/stable/active
RUNTIME_REF=$(sed -n 's/^runtime=//p' "$APP/metadata")        # e.g. org.gnome.Sdk/x86_64/51
RT=$FP/runtime/${RUNTIME_REF%%/*}/x86_64/${RUNTIME_REF##*/}/active/files
KHOME=${KICAD_CLI_HOME:-$PROJ/line-follower-pcb/build/kicad-home}
mkdir -p "$KHOME"
M3D=${KICAD_3D_DIR:-$FP/runtime/org.kicad.KiCad.Library.Packages3D/x86_64/stable/active/files/3dmodels}

binds=()
for d in "$PROJ" "$PWD" ${KICAD_CLI_BINDS:-}; do
  binds+=(--bind "$d" "$d")
done
PYVER=$(cd "$APP/files/lib" && ls -d python3* 2>/dev/null | head -1)   # KiCad's pcbnew module
cmd=(/app/bin/kicad-cli)
if [[ ${1:-} == --python ]]; then
  shift
  cmd=(/usr/bin/python3)
fi
m3d=()
[[ -d $M3D ]] && m3d=(--ro-bind "$M3D" /kicad3d --setenv KICAD10_3DMODEL_DIR /kicad3d)

exec bwrap \
  --ro-bind "$RT" /usr --ro-bind "$APP/files" /app \
  --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin --symlink usr/sbin /sbin \
  --ro-bind /etc/passwd /etc/passwd \
  --proc /proc --dev /dev --tmpfs /tmp \
  "${binds[@]}" --bind "$KHOME" "$KHOME" \
  "${m3d[@]}" \
  --setenv HOME "$KHOME" --setenv PATH /app/bin:/usr/bin --setenv LD_LIBRARY_PATH /app/lib \
  --chdir "$PWD" \
  --setenv PYTHONPATH "/app/lib/$PYVER/site-packages" \
  "${cmd[@]}" "$@"
