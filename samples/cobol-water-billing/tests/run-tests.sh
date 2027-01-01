#!/usr/bin/env bash
# Runs the cases in tests/cases and compares return codes, console output and
# files with the expected ones, byte for byte.
#
# Usage: tests/run-tests.sh [case ...]
# BIN_DIR names the directory with lwbill, lwsumm and lwdatx (default: build/bin).
set -euo pipefail

tests="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bin="$(cd "${BIN_DIR:-${tests}/../build/bin}" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

run_case() {
  local case_dir="${tests}/cases/$1" dir="${work}/$1" failed=0
  local program want got file name

  mkdir "${dir}"
  cp "${case_dir}"/input/* "${dir}/"

  while read -r program want; do
    got=0
    (
      cd "${dir}"
      export DD_PARMIN=PARMIN.txt DD_TARIFF=TARIFF.txt DD_TRANIN=TRANIN.txt
      export DD_CUSTIN=CUSTIN.dat DD_CUSTOUT=CUSTOUT.dat
      export DD_BILLS=BILLS.txt DD_EXCEPT=EXCEPT.txt DD_REPORT=REPORT.txt
      export DD_DATEREQ=DATEREQ.txt DD_DATERES=DATERES.txt
      "${bin}/${program}" >"${program}.out"
    ) </dev/null || got=$?
    if [[ "${got}" != "${want}" ]]; then
      echo "  ${program}: return code ${got}, expected ${want}"
      failed=1
    fi
  done <"${case_dir}/steps"

  for file in "${case_dir}"/expected/*; do
    name="$(basename "${file}")"
    if [[ ! -f "${dir}/${name}" ]]; then
      echo "  ${name}: not written"
      failed=1
    elif ! cmp -s "${file}" "${dir}/${name}"; then
      echo "  ${name}: differs"
      if [[ "${name}" == *.dat ]]; then
        diff <(od -A d -t x1z -w16 "${file}") <(od -A d -t x1z -w16 "${dir}/${name}") | sed 's/^/    /' || true
      else
        diff "${file}" "${dir}/${name}" | sed 's/^/    /' || true
      fi
      failed=1
    fi
  done

  return "${failed}"
}

if [[ $# -eq 0 ]]; then
  for path in "${tests}"/cases/*/; do
    set -- "$@" "$(basename "${path}")"
  done
fi

failures=0
for name in "$@"; do
  if output="$(run_case "${name}")"; then
    echo "ok    ${name}"
  else
    echo "FAIL  ${name}"
    echo "${output}"
    failures=$((failures + 1))
  fi
done

echo "$# tests, ${failures} failed"
[[ "${failures}" -eq 0 ]]
