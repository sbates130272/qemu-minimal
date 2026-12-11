#!/bin/sh
# Run the rocm-xio tests that pass on an emulated xio guest, and print one
# line a test:
#
#   xio test <name>: ok[, detail]
#   xio test <name>: FAIL: <why>
#
# usage: xio-tests.sh SOURCE_DIR JOBS CTEST(yes|no) CTEST_EXCLUDE TIMEOUT
#
# Always exits 0 once it has run: the lines are the answer, and every test
# runs whether or not the one before it passed. Run as root, as the tests
# were when they were first run by hand.
#
# What is NOT here, on purpose: anything that has the GPU drive a real NVMe
# queue (nvme-ep I/O, and rocm-xio's ctest tests labelled "hardware"). On
# the emulated gfx1250 those end in a GPU page fault and a process that
# never exits, which takes the rest of the run with it. Every case is under
# `timeout -k`, which ends a process that can still be killed; one stuck in
# the kernel is ended by nothing here, which is why those tests stay out.
set -u

src=${1:?source directory}
jobs=${2:?jobs}
ctest=${3:?yes or no}
exclude=${4-}
limit=${5:-240}

tester="$src/build/xio-tester"
if [ ! -x "$tester" ]; then
    echo "xio test setup: FAIL: no $tester; build rocm-xio first"
    exit 0
fi

# One xio-tester case. It passed when it exited 0 and said so.
case_() {
    name=$1
    shift
    out=$(timeout -k 10 "$limit" "$@" 2>&1)
    rc=$?
    if [ "$rc" -eq 0 ] &&
            printf '%s\n' "$out" | grep -q 'Test completed successfully'; then
        echo "xio test $name: ok"
        return
    fi
    why=$(printf '%s\n' "$out" | grep -v '^[[:space:]]*$' | tail -1 |
          cut -c1-160)
    case $rc in 124|137) why="timed out after ${limit} s; $why" ;; esac
    echo "xio test $name: FAIL: exit status $rc: $why"
}

case_ test-ep                 "$tester" test-ep -n 128
case_ test-ep-verify          "$tester" test-ep -n 128 --verify
case_ test-ep-doorbell        "$tester" test-ep -n 128 --doorbell 64
case_ test-ep-doorbell-verify "$tester" test-ep -n 128 --doorbell 64 --verify
case_ test-ep-threads         "$tester" -t 4 test-ep -n 128 --verify
case_ test-ep-second-gpu      env HIP_VISIBLE_DEVICES=1 \
                              "$tester" test-ep -n 128 --verify

[ "$ctest" = yes ] || exit 0

# rocm-xio's own tests that need no hardware. The role builds xio-tester
# alone, so the test programs are built here.
log=$(mktemp)
trap 'rm -f "$log"' EXIT
if ! timeout -k 10 3600 cmake --build "$src/build" "-j$jobs" >"$log" 2>&1; then
    echo "xio test ctest: FAIL: the test programs did not build: $(
        grep -v '^[[:space:]]*$' "$log" | tail -1 | cut -c1-160)"
    exit 0
fi
set -- -LE hardware --timeout "$limit"
[ -n "$exclude" ] && set -- "$@" -E "$exclude"
(cd "$src/build" && ctest "$@") >"$log" 2>&1
rc=$?
summary=$(grep -E '^[0-9]+% tests passed, [0-9]+ tests failed out of [0-9]+' \
          "$log" | tail -1)
total=${summary##* out of }
failed=$(printf '%s\n' "$summary" |
         sed -n 's/.* passed, \([0-9]*\) tests failed.*/\1/p')
left=${exclude:+, left out: $exclude}
if [ "$rc" -eq 0 ] && [ -n "$summary" ] && [ "$failed" = 0 ] &&
        [ "${total:-0}" -gt 0 ]; then
    echo "xio test ctest: ok, $total of $total tests that need no hardware passed$left"
else
    names=$(sed -n 's/^[[:space:]]*[0-9]* - \([^ ]*\) (.*/\1/p' "$log" |
            tr '\n' ' ' | cut -c1-200)
    echo "xio test ctest: FAIL: exit status $rc: ${summary:-no summary from ctest}${names:+; failed: $names}"
fi
exit 0
