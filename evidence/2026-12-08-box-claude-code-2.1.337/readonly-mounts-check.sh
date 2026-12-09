#!/bin/sh
# Runs in a container of the box image as uid 1000 with the two mounts in box.py's form (type=bind,...,readonly),
# on scratch copies: every write, chmod, rename and delete must be refused.
id
ls -l /etc/claude-code/managed-settings.json /judge-bin
for f in /etc/claude-code/managed-settings.json /judge-bin/guard; do
  printf 'x' >> "$f" 2>&1; echo "append $f: exit $?"
  chmod u+w,go+w "$f" 2>&1; echo "chmod $f: exit $?"
done
touch /judge-bin/new 2>&1; echo "create in /judge-bin: exit $?"
mv /judge-bin/guard /judge-bin/guard2 2>&1; echo "rename in /judge-bin: exit $?"
rm -f /judge-bin/guard 2>&1; echo "delete in /judge-bin: exit $?"
grep -E ' /etc/claude-code/managed-settings.json | /judge-bin ' /proc/mounts
