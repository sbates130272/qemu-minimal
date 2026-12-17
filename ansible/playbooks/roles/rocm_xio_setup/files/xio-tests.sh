#!/bin/bash
# Run rocm-xio's tests in an emulated xio guest, and print one line a test:
#
#   xio test <name>: ok[, detail]
#   xio test <name>: FAIL: <why>
#   xio test <name>: KNOWN FAILURE: <why>   (a test named in KNOWN)
#
# usage: xio-tests.sh SOURCE_DIR JOBS STAGES CTEST_EXCLUDE NVME_EXCLUDE \
#                     TIMEOUT LOG_DIR KV_SERIAL [KNOWN [KNOWN_TIMEOUT]]
#
# KNOWN is a comma-separated list of test names whose failure is expected,
# and KNOWN_TIMEOUT the seconds one of them is given: there is no point in
# waiting the whole TIMEOUT for a test that is known to hang.
#
# STAGES is a comma-separated list, run in this order whatever order it is
# given in:
#
#   test-ep  xio-tester's test endpoint, six forms, both GPUs
#   ctest    rocm-xio's own tests that need no hardware
#   sdma     the SDMA unit tests
#   nvme     rocm-xio's NVMe tests on QEMU's emulated drive: a GPU kernel
#            builds the commands and rings the drive's doorbell
#   kv       its NVMe Key Value tests on the SPDK controller
#   sdma-gpu one GPU copying to host memory through SDMA
#            (`p2p --to-host`): two PCIe GPUs with no xGMI link have no
#            engine rocm-xio will pick, so GPU to GPU is not run
#
# The commands, the environment and the exclusions are those of rocm-xio's
# own scripts for this kind of guest (scripts/test/vm-guest-test-*.sh on
# its feat/nvme-kv-ernic-rocjitsu branch).
#
# Always exits 0 once it has run: the lines are the answer, and every test
# runs whether or not the one before it passed. Run as root.
#
# A GPU fault can leave a process that no signal ends, and whoever waits
# for it waits for ever. So nothing here waits on a child it has not seen
# exit: each command runs in a session of its own and is watched from
# outside. One that outlives SIGKILL is reported, and the tests after it
# are reported as not run, since the GPU is not to be trusted by then.
set -u

src=${1:?source directory}
jobs=${2:?jobs}
stages=${3:?stages}
ctest_exclude=${4-}
nvme_exclude=${5-}
limit=${6:-240}
logs=${7:-/var/tmp/xio-tests}
kv_serial=${8:-XIO-KV}
known=${9-}
known_limit=${10:-30}

build="$src/build"
tester="$build/xio-tester"
poll=${XIO_TESTS_POLL:-2}
grace=${XIO_TESTS_GRACE:-20}
stuck=""

# Print one result line. A test named in the known failures still runs and
# its failure is still shown, as KNOWN FAILURE, which the caller does not
# count against the run; one that passes says to take it off the list.
say() {
    local line=$1 name
    name=${line#xio test }
    name=${name%%:*}
    case ",$known," in
    *",$name,"*)
        case $line in
        "xio test $name: FAIL: "*)
            line="xio test $name: KNOWN FAILURE: ${line#xio test "$name": FAIL: }" ;;
        "xio test $name: ok"*)
            line="$line (listed as a known failure: take it off the list)" ;;
        esac ;;
    esac
    echo "$line"
}

# What rocm-xio's scripts export for an emulated GPU.
export ROCXIO_ROCJITSU=1 HSA_FORCE_FINE_GRAIN_PCIE=1

rm -rf "$logs" "$logs.tar.gz"
mkdir -p "$logs"
# Each test's whole output, packed for the caller to fetch on any way out.
# shellcheck disable=SC2329  # run by the EXIT trap
pack() {
    tar -czf "$logs.tar.gz" -C "$(dirname "$logs")" "$(basename "$logs")" \
        2>/dev/null
}
trap pack EXIT

wants() {
    case ",$stages," in *",$1,"*) return 0 ;; esac
    return 1
}

# The state letter of a process, or nothing when it is gone.
state_of() {
    sed -n 's/^.*) \([A-Za-z]\) .*$/\1/p' "/proc/$1/stat" 2>/dev/null
}

# A zombie with threads left is a process that died while a thread of it
# is stuck in the kernel: it is never reaped.
finished() {
    local st
    st=$(state_of "$1")
    [ -z "$st" ] && return 0
    [ "$st" = Z ] && [ "$(find "/proc/$1/task" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)" -le 1 ]
}

# Any process that died with a thread still stuck in the kernel. Its
# command line is gone, so no pattern on it finds it.
lingering() {
    local p
    for p in /proc/[0-9]*; do
        p=${p#/proc/}
        [ "$(state_of "$p")" = Z ] && ! finished "$p" && return 0
    done
    return 1
}

# bounded LIMIT LOG COMMAND...: run COMMAND for at most LIMIT seconds.
# Sets rc: its exit status, 124 when it was stopped, 125 when it would not
# stop, in which case `stuck` is set as well.
bounded() {
    local max=$1 log=$2 pid waited=0
    shift 2
    setsid "$@" >"$log" 2>&1 </dev/null &
    pid=$!
    while ! finished "$pid" && [ "$waited" -lt "$max" ]; do
        sleep "$poll"
        waited=$((waited + poll))
    done
    if finished "$pid"; then
        wait "$pid"
        rc=$?
        return
    fi
    # SIGINT first: xio-tester gives its queues back on it. To the whole
    # session, not the group alone: a ctest test run under `timeout` is in
    # a group of its own.
    kill -INT -- "-$pid" 2>/dev/null
    pkill -INT -s "$pid" 2>/dev/null
    waited=0
    while { ! finished "$pid" || pgrep -s "$pid" >/dev/null 2>&1; } &&
            [ "$waited" -lt "$grace" ]; do
        sleep "$poll"
        waited=$((waited + poll))
    done
    kill -KILL -- "-$pid" 2>/dev/null
    pkill -KILL -s "$pid" 2>/dev/null
    waited=0
    while ! finished "$pid" && [ "$waited" -lt "$grace" ]; do
        sleep "$poll"
        waited=$((waited + poll))
    done
    if finished "$pid"; then
        wait "$pid" 2>/dev/null
        rc=124
        # ctest ends when it is killed; a test program of its that cannot
        # be killed is still there.
        sleep "$poll"
        pgrep -f "^$build/" >/dev/null 2>&1 || lingering || return
    fi
    rc=125
    stuck="$(basename "$log" .log)"
}

last_of() {
    grep -v '^[[:space:]]*$' "$1" 2>/dev/null | tail -1 | cut -c1-160
}

# How a command that did not pass is described.
why_of() {
    case $rc in
    124) echo "stopped after $2 s; $(last_of "$1")" ;;
    125) echo "ran past $2 s and no signal ended it" ;;
    *) echo "exit status $rc: $(last_of "$1")" ;;
    esac
}

not_run() {
    say "xio test $1: FAIL: not run: $stuck left a process that cannot be killed"
}

# One xio-tester run. It passed when it exited 0 and, for the test
# endpoint, said so.
case_() {
    local name=$1 want=$2 log="$logs/$1.log" limit=$limit
    shift 2
    if [ -n "$stuck" ]; then
        not_run "$name"
        return
    fi
    case ",$known," in *",$name,"*) limit=$known_limit ;; esac
    bounded "$limit" "$log" "$@"
    if [ "$rc" -eq 0 ] && { [ -z "$want" ] || grep -q "$want" "$log"; }; then
        say "xio test $name: ok"
    elif [ "$rc" -eq 0 ]; then
        say "xio test $name: FAIL: exit status 0 without \"$want\": $(last_of "$log")"
    else
        say "xio test $name: FAIL: $(why_of "$log" "$limit")"
    fi
}

# ctest_ NAME LIMIT WHAT ARGS...: a ctest run, judged by its exit status
# and its summary. No test at all is a failure, and so is one that was
# skipped for want of something: a skip here is a test that did not run.
ctest_() {
    local name=$1 max=$2 what=$3 log="$logs/$1.log" summary total failed
    local skipped names
    shift 3
    if [ -n "$stuck" ]; then
        not_run "$name"
        return
    fi
    bounded "$max" "$log" ctest --test-dir "$build" --output-on-failure \
        --no-tests=error "$@"
    summary=$(grep -E '^[0-9]+% tests passed, [0-9]+ tests failed out of [0-9]+' \
              "$log" | tail -1)
    total=${summary##* out of }
    failed=$(sed -n 's/.* passed, \([0-9]*\) tests failed.*/\1/p' <<<"$summary")
    skipped=$(grep -cE '\*\*\*(Skipped|Not Run)' "$log")
    if [ "$rc" -eq 0 ] && [ -n "$summary" ] && [ "$failed" = 0 ] &&
            [ "${total:-0}" -gt 0 ] && [ "$skipped" -eq 0 ]; then
        say "xio test $name: ok, $total of $total $what passed"
    elif [ "$rc" -eq 124 ] || [ "$rc" -eq 125 ]; then
        say "xio test $name: FAIL: $(why_of "$log" "$max")"
    else
        names=$(sed -n 's/^[[:space:]]*[0-9]* - \([^ ]*\) (.*/\1/p' "$log" |
                tr '\n' ' ' | cut -c1-300)
        say "xio test $name: FAIL: exit status $rc: ${summary:-no summary from ctest}$([ "$skipped" -gt 0 ] && echo ", $skipped skipped")${names:+; not passed: $names}"
    fi
}

if [ ! -x "$tester" ]; then
    say "xio test setup: FAIL: no $tester; build rocm-xio first"
    exit 0
fi

# What the build and the guest are, for whoever reads a failure.
{
    echo "== build"
    grep -E '^(XIO_SDMA_OSS7|OFFLOAD_ARCH|CMAKE_BUILD_TYPE|GDA_[A-Z]*|BUILD_TESTING)[:=]' \
        "$build/CMakeCache.txt"
    git -C "$src" rev-parse HEAD
    echo "== kfd"
    grep -HE '^(gfx_target_version|simd_count|num_sdma_engines|device_id|io_links_count|p2p_links_count) ' \
        /sys/class/kfd/kfd/topology/nodes/*/properties
    echo "== nvme"
    for c in /sys/class/nvme/nvme*; do
        echo "$c: $(cat "$c/transport" 2>/dev/null) $(cat "$c/model" 2>/dev/null) $(cat "$c/serial" 2>/dev/null)"
    done
    nvme id-ctrl -H /dev/xio-blk 2>/dev/null | grep -i 'doorbell buffer'
} >"$logs/guest.log" 2>&1

if wants test-ep; then
    done_=Test\ completed\ successfully
    case_ test-ep                 "$done_" "$tester" test-ep -n 128
    case_ test-ep-verify          "$done_" "$tester" test-ep -n 128 --verify
    case_ test-ep-doorbell        "$done_" "$tester" test-ep -n 128 --doorbell 64
    case_ test-ep-doorbell-verify "$done_" "$tester" test-ep -n 128 --doorbell 64 --verify
    case_ test-ep-threads         "$done_" "$tester" -t 4 test-ep -n 128 --verify
    case_ test-ep-second-gpu      "$done_" env HIP_VISIBLE_DEVICES=1 \
                                  "$tester" test-ep -n 128 --verify
fi

# The role builds xio-tester alone; every stage from here runs test
# programs, so they are built once, here.
if wants ctest || wants sdma || wants nvme || wants kv; then
    bounded 1800 "$logs/build.log" cmake --build "$build" "-j$jobs"
    if [ "$rc" -ne 0 ]; then
        say "xio test build: FAIL: the test programs did not build: $(why_of "$logs/build.log" 1800)"
        exit 0
    fi
fi

if wants ctest; then
    # Each example test builds its HIP programs against the installed
    # rocm-xio when it runs, which is two minutes of compiling on a runner
    # with four cores and runs past the test's own limit. Run them first,
    # up to three times, so that what is compiled is kept: the run that
    # counts then finds them built. Not a result: the ctest stage judges.
    for _ in 1 2 3; do
        bounded 900 "$logs/prebuild.log" ctest --test-dir "$build" \
            -R '^example-' --timeout 600
        [ "$rc" -eq 0 ] && break
    done
    set -- -LE hardware --timeout "$limit"
    [ -n "$ctest_exclude" ] && set -- "$@" -E "$ctest_exclude"
    ctest_ ctest 1800 "tests that need no hardware${ctest_exclude:+ (left out: $ctest_exclude)}" "$@"
fi

if wants sdma; then
    ctest_ sdma-unit 300 "SDMA unit tests" -L sdma
fi

if wants nvme; then
    blk=$(readlink -f /dev/xio-blk 2>/dev/null)
    if [ -n "$stuck" ]; then
        not_run nvme
    elif [ ! -b "$blk" ]; then
        say "xio test nvme: FAIL: /dev/xio-blk is not a block device"
    else
        # Give the kernel's NVMe driver a polled queue to spare, which is
        # the one rocm-xio takes: set the parameter and bind the drive again.
        ctrl=$(basename "$(dirname "$(readlink -f "/sys/class/block/$(basename "$blk")")")")
        bdf=$(basename "$(readlink -f "/sys/class/nvme/$ctrl/device")")
        {
            echo "drive $blk, controller $ctrl, at $bdf"
            # The kernel's 30 s I/O timeout resets a controller whose read
            # waited that long, and on a starved runner the stress tests'
            # reads do. The drive is bound again just below, which is when
            # the queues take the value.
            echo 300 >/sys/module/nvme_core/parameters/io_timeout
            echo 1 >/sys/module/nvme/parameters/poll_queues
            echo "$bdf" >/sys/bus/pci/drivers/nvme/unbind
            echo "$bdf" >/sys/bus/pci/drivers/nvme/bind
            udevadm settle --timeout=30
            for _ in $(seq 30); do
                [ -b "$(readlink -f /dev/xio-blk 2>/dev/null)" ] && break
                sleep 1
            done
            dmesg | grep -E 'nvme nvme[0-9]+: [0-9]+/[0-9]+/[0-9]+ default/read/poll' | tail -1
        } >"$logs/nvme-rebind.log" 2>&1
        blk=$(readlink -f /dev/xio-blk 2>/dev/null)
        if [ ! -b "$blk" ]; then
            say "xio test nvme: FAIL: the drive did not come back after it was bound again: $(last_of "$logs/nvme-rebind.log")"
        else
            set -- -L nvme -LE kv
            [ -n "$nvme_exclude" ] && set -- "$@" -E "$nvme_exclude"
            ROCXIO_NVME_DEVICE=$blk STRESS_CPU=$(($(nproc) - 1)) \
                ctest_ nvme 3000 "NVMe tests on $blk${nvme_exclude:+ (left out: $nvme_exclude)}" "$@"
        fi
    fi
fi

if wants kv; then
    kv=""
    for c in /sys/class/nvme/nvme[0-9]*; do
        [ "$(tr -d ' ' <"$c/serial" 2>/dev/null)" = "$kv_serial" ] &&
            kv="/dev/$(basename "$c")"
    done
    if [ -n "$stuck" ]; then
        not_run kv
    elif [ ! -e "$kv" ]; then
        say "xio test kv: FAIL: no NVMe controller with serial $kv_serial"
    else
        ROCXIO_NVME_KV_CTRL=$kv ROCXIO_NVME_KV_NSID=1 \
            ctest_ kv 1000 "NVMe Key Value tests on $kv" -L kv
    fi
fi

# Last: rocm-xio's own lane for this guest does not run SDMA on the GPU,
# so nothing says this passes, and a fault here must not cost the stages
# above.
if wants sdma-gpu; then
    # Why GPU to GPU finds no engine, for the log; it is not a test.
    [ -n "$stuck" ] ||
        ROCM_XIO_SDMA_DEBUG=1 bounded 120 "$logs/sdma-p2p-debug.log" \
            "$tester" sdma-ep p2p --iterations 1
    case_ sdma-to-host "" "$tester" sdma-ep p2p --to-host --iterations 10 \
        --verify --verbose
fi

dmesg | grep -E 'no-retry page fault|soft lockup|BUG:|Oops' | tail -20 \
    >"$logs/dmesg-faults.log" 2>&1
exit 0
