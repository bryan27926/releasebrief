# Release draft

> Demo with fictional commit data.

Commits reviewed: 6

## Breaking changes

- require a warehouse ID in import settings (`903f4de33333`)

## Features

- export low-stock items as CSV (`4c8a02111111`)

## Fixes

- preserve unsent inventory edits when a connection drops (`5167fc222222`)

## Documentation

- document the warehouse migration (`7fc53b444444`)

## Dependency and CI updates

- update the CSV parser to 2.1 (`db5f70a66666`)

## Unclassified changes to review

- Update validation for old inventory files (`b286f6c55555`)

## Commit evidence

- `4c8a021111111111111111111111111111111111` feat(export): export low-stock items as CSV
- `5167fc2222222222222222222222222222222222` fix(sync): preserve unsent inventory edits when a connection drops
- `903f4de333333333333333333333333333333333` feat(config)\!: require a warehouse ID in import settings
- `7fc53b4444444444444444444444444444444444` docs: document the warehouse migration
- `b286f6c555555555555555555555555555555555` Update validation for old inventory files
- `db5f70a666666666666666666666666666666666` chore(deps): update the CSV parser to 2.1
