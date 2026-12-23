#!/bin/bash
# Commit script for qemu-minimal review changes
# Branch: hermes-qemu-minimal-review
# DO NOT use GPG signing. Use: git commit -F commit-message.txt
# Commit messages follow conventional-commit format.

REPO="/home/batesste/.hermes/profiles/coder/cache/scratch/qemu-minimal"
cd "$REPO"

echo "=== Staging all changes ==="
git add -A

echo ""
echo "=== Commit 1: CI Security - Add permissions blocks to workflows ==="
echo "ci(workflows): add contents: read permissions to 7 workflows"
echo "" > commit-message.txt
cat >> commit-message.txt << 'EOF'
ci(workflows): add contents: read permissions to 7 workflows

Add explicit permissions: contents: read to 7 workflows that were missing
permissions blocks:
- qemu-minimal-ansible-playbook-test-vm-rocm-golden.yml
- qemu-minimal-dry-run-qemu-tool.yml
- qemu-minimal-image-tag-consistency.yml
- qemu-minimal-shell-check.yml
- qemu-minimal-smoke-test-qemu-tool.yml
- qemu-minimal-smoke-test-vm-rocm-golden.yml
- qemu-minimal-spell-check.yml

These workflows run on pull_request and push events. Default permissions
for pull_request is contents: read, but explicit is better than implicit.
All 7 are read-only workflows that only check code, so contents: read is
appropriate.

Review: https://github.com/sbates130272/qemu-minimal
EOF
git commit -F commit-message.txt

echo ""
echo "=== Commit 2: Testing - Add pytest configuration ==="
echo "test(ci): add pytest.ini configuration"
echo "" > commit-message.txt
cat >> commit-message.txt << 'EOF'
test(ci): add pytest.ini configuration

Add pytest.ini with standard test configuration:
- testpaths: tests
- python_files: test_*.py
- python_classes: Test*
- python_functions: test_*
- addopts: -v --tb=short

This ensures consistent test runner behavior across environments and
makes it easy to run tests locally with just: pytest

Review: https://github.com/sbates130272/qemu-minimal
EOF
git commit -F commit-message.txt

echo ""
echo "=== Commit 3: Testing - Add test workflow ==="
echo "ci(test): add pytest test workflow"
echo "" > commit-message.txt
cat >> commit-message.txt << 'EOF'
ci(test): add pytest test workflow

Add qemu-minimal-test.yml workflow that runs the pytest test suite on:
- push to main
- pull_request to main

The workflow:
- Checks out code
- Sets up Python 3.12
- Installs dependencies (ansible/requirements.yml, pytest, pytest-cov, pyright)
- Runs pytest with coverage
- Runs pyright type checking

This fills the gap where no test workflow existed - the main workflow only
ran the Ansible playbook but did not run Python unit tests.

Review: https://github.com/sbates130272/qemu-minimal
EOF
git commit -F commit-message.txt

echo ""
echo "=== Commit 4: CI Security - Update dependabot.yml ==="
echo "ci(deps): add qemu/stacks and ansible directories to dependabot"
echo "" > commit-message.txt
cat >> commit-message.txt << 'EOF'
ci(deps): add qemu/stacks and ansible directories to dependabot

Update .github/dependabot.yml to include:
- /qemu/stacks (container image stamps in stack XML files)
- /ansible (pins in ansible/requirements.yml and vm-rocm-golden.yml)

Previously dependabot only covered github-actions and /.github/actions/*.
Container image stamps and ansible pins were not being checked for updates.

Review: https://github.com/sbates130272/qemu-minimal
EOF
git commit -F commit-message.txt

echo ""
echo "=== Commit 5: CI Security - Add cache hit/miss metrics ==="
echo "ci(ccache): add cache hit/miss metrics to bake-ccache-save"
echo "" > commit-message.txt
cat >> commit-message.txt << 'EOF'
ci(ccache): add cache hit/miss metrics to bake-ccache-save

Add cache hit/miss metrics reporting to the bake-ccache-save action's
step summary. The action now reports:
- Total compiler invocations
- Missed invocations
- Hit rate (percentage)

These metrics help track compiler cache effectiveness and identify when
the cache is not being used effectively (low hit rate means recompilation
is happening more often than necessary).

Review: https://github.com/sbates130272/qemu-minimal
EOF
git commit -F commit-message.txt

echo ""
echo "=== All commits created ==="
echo "Run: git log --oneline -5 to verify"
echo "Run: git push origin hermes-qemu-minimal-review to push (after you review)"
