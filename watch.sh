#!/bin/bash
# watch.sh <run-id> [max-minutes]  - exit as soon as the run finishes, any job fails,
# a job sits queued > 20 min, or max-minutes pass. Prints a one-line reason plus job states.
export PATH="$PATH:/c/Program Files/GitHub CLI"
R=DeadElliot22/cyberkit-build; RUN=$1; MAX=${2:-360}; start=$(date +%s)
while :; do
  j=$(gh run view "$RUN" -R $R --json status,conclusion,jobs --jq '[.status, (.conclusion//""), (.jobs|map(.name+"="+.status+"/"+(.conclusion//""))|join(" "))]|join(" | ")' 2>/dev/null)
  el=$(( ($(date +%s) - start) / 60 ))
  case "$j" in
    completed*) echo "DONE after ${el}m: $j"; exit 0;;
    *failure*|*cancelled*|*timed_out*) echo "JOB FAILED after ${el}m: $j"; exit 1;;
  esac
  if [ $el -ge 20 ] && echo "$j" | grep -q "^queued"; then echo "STUCK IN QUEUE ${el}m: $j"; exit 2; fi
  if [ $el -ge $MAX ]; then echo "CHECK-IN after ${el}m: $j"; exit 3; fi
  sleep 60
done
