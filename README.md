# copado-hx

`copado-hx` is an open source, terminal-first Python CLI for Salesforce developers
who use Copado and want to run their Copado Source Format lifecycle without
working from a browser.

It wraps the tools teams already rely on:

- Salesforce CLI (`sf`)
- Copado CLI Salesforce CLI plugin (`sf copado ...`)
- Git

The only browser step intentionally left in the workflow is Copado user story
creation. After a user story exists, `copado-hx` can keep the active story,
retrieve and deploy metadata, run Apex tests, convert source format, call Copado
CLI actions, and run a repeatable terminal pipeline.

## Status

This repository contains a working alpha CLI. It uses conservative defaults and
project-local JSON configuration so teams can adapt Copado CLI command templates
to the plugin version and Copado org conventions they use.

## Install

From a clone:

```bash
python3 -m pip install -e .
copado-hx --version
```

With `pipx` from a published package:

```bash
pipx install copado-hx
```

## Prerequisites

Install and authenticate the upstream CLIs first:

```bash
npm install --global @salesforce/cli
sf plugins install @copado/copado-cli
```

Non-browser authentication commands are available:

```bash
copado-hx auth jwt \
  --username dev@example.com \
  --jwt-key-file server.key \
  --client-id "$SF_CLIENT_ID" \
  --alias dev \
  --set-default

copado-hx auth sfdx-url \
  --sfdx-url-file ./dev.sfdx-url \
  --alias dev \
  --set-default
```

Link the Salesforce org to Copado CLI:

```bash
copado-hx auth link --username dev@example.com
```

## Project setup

Create `.copado-hx.json` at the root of a Salesforce DX project:

```bash
copado-hx init \
  --name my-salesforce-app \
  --source-dir force-app \
  --manifest manifest/package.xml \
  --default-org dev \
  --integration-org int \
  --copado-username dev@example.com \
  --story-url-template 'https://your-domain.lightning.force.com/lightning/r/copado__User_Story__c/{story}/view' \
  --create-story-url 'https://your-domain.lightning.force.com/lightning/o/copado__User_Story__c/new'
```

Set the current Copado story after creating it:

```bash
copado-hx story set a0123456789ABCDE
copado-hx story show
```

Open the configured story creation page only when needed:

```bash
copado-hx story create --browser
```

## Daily lifecycle commands

Retrieve metadata from the configured development org:

```bash
copado-hx retrieve
copado-hx retrieve --metadata ApexClass:AccountService
copado-hx retrieve --manifest manifest/package.xml
```

Validate or deploy to the configured integration org:

```bash
copado-hx validate
copado-hx validate --test-level RunSpecifiedTests --tests AccountServiceTest
copado-hx deploy --test-level RunLocalTests
```

Run Apex tests:

```bash
copado-hx test --suite Regression
copado-hx test --class AccountServiceTest --code-coverage
```

Convert Salesforce source format to Metadata API format:

```bash
copado-hx convert --source-dir force-app --output-dir mdapi
```

Run Copado CLI actions through configured templates:

```bash
copado-hx copado templates
copado-hx copado run story-status
copado-hx copado run story-commit
copado-hx copado raw env list
```

Use Git helpers for story branches:

```bash
copado-hx git start --story US-123 --base main --prefix story
copado-hx git commit -m "US-123 implement account automation" force-app
```

## Pipelines

The default pipeline stages are:

```json
["retrieve", "validate", "test", "convert", "copado:story-commit"]
```

Run the configured pipeline:

```bash
copado-hx pipeline run
```

Run explicit stages:

```bash
copado-hx pipeline run \
  --stage retrieve \
  --stage validate \
  --stage copado:story-commit \
  --story a0123456789ABCDE
```

Preview without executing:

```bash
copado-hx --dry-run pipeline run --stage validate --stage copado:story-commit
```

## Configuration

Show or update config:

```bash
copado-hx config show
copado-hx config get salesforce.default_org
copado-hx config set salesforce.default_org dev
copado-hx config set pipeline.stages '["retrieve", "validate", "copado:story-commit"]'
```

Copado actions are command templates. The defaults target the canonical Copado
Salesforce CLI plugin topic names:

```json
{
  "auth-set": ["sf", "copado", "auth", "set", "-u", "{username}"],
  "story-commit": ["sf", "copado", "story", "commit", "--story", "{story}"],
  "story-status": ["sf", "copado", "story", "status", "--story", "{story}"],
  "story-promote": ["sf", "copado", "story", "promote", "--story", "{story}"]
}
```

If your Copado CLI version uses different flags, override a template:

```bash
copado-hx config set copado.command_templates.story-commit \
  '["sf", "copado", "story", "commit", "--user-story", "{story}", "--source-dir", "{source_dir}"]'
```

Templates are arrays, not shell strings. Each item becomes exactly one process
argument, which avoids shell quoting problems and command injection risk.

## Health check

```bash
copado-hx doctor
```

The doctor verifies:

- `git` exists
- `sf` exists
- `sf --version` runs
- `sf copado --help` runs
- required project context such as active story and org aliases is configured

## Development

Run tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

Run the CLI from source:

```bash
PYTHONPATH=src python3 -m copado_hx --dry-run retrieve
```

## License

MIT
