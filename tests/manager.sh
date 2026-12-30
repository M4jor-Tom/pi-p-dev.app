#!/usr/bin/env bash
set -euo pipefail

HOME=$(mktemp -d)
export HOME
export XDG_CONFIG_HOME="$HOME/config" XDG_DATA_HOME="$HOME/data"
sm=$1
target="$HOME/.agents-power-dev/skills"
mkdir -p "$HOME/src/probe" "$target"
printf '%s\n' '---' 'name: probe' 'description: fixture' '---' 'Probe' \
  > "$HOME/src/probe/SKILL.md"

"$sm" --json agents add-custom pi-power-dev --path "$target"
"$sm" --json skills install --local "$HOME/src/probe"
"$sm" --json skills list | jq -e '
  map(select(.name=="probe")) | length==1 and .[0].deployed_to==[]'
"$sm" --json skills deploy probe --agent pi-power-dev
test -L "$target/probe"
test "$target/probe" -ef "$HOME/.skills-manager/skills/probe"
"$sm" --json skills undeploy probe --agent pi-power-dev
test ! -L "$target/probe"
test -f "$HOME/.skills-manager/skills/probe/SKILL.md"
for path in "$HOME"/{.agent,.agents,.pi,.claude,.cursor}; do
  test ! -e "$path"
  test ! -L "$path"
done
