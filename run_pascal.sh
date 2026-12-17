#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[ "$(node -p 'process.version')" = 'v22.23.5' ] || { echo 'BLOCKED: use Node.js 22.23.5'; exit 2; }
export npm_config_registry=https://registry.npmjs.org
export npm_config_fund=false
export PASCAL_DATA_DIR="$PWD/.pascal-qa-data"
unset PASCAL_SERVER_SCRIPT_COMPILE PASCAL_BLENDER PASCAL_MCP_HTTP_TOKEN
mkdir -p evidence
base64 -d control_IFC4.ifc.gz.b64 | gzip -d > control_IFC4.ifc
echo '311d1e526a9e48ddbf027a5b7190ef80189630e5a6fdb9840652de4eda5c6499  control_IFC4.ifc' | sha256sum -c
if [ ! -f package-lock.json ]; then npm install --package-lock-only --ignore-scripts --no-audit; fi
npm audit --omit=dev --audit-level=high --json > evidence/npm-audit.json || { echo 'BLOCKED: audit not clean or unavailable'; exit 3; }
npm ci --ignore-scripts --no-audit
npm ls --all --json > evidence/npm-tree.json
node_modules/.bin/pascal --version > evidence/pascal-cli-version.txt
node_modules/.bin/pascal-mcp --help > evidence/pascal-mcp-help.txt
node --import ./pascal-esm-compat.mjs smoke.mjs
