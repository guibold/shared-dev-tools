# Changelog

## [2.0.2](https://github.com/guibold/shared-dev-tools/compare/v2.0.1...v2.0.2) (2026-12-06)


### Bug Fixes

* **ci-runner:** register again a runner GitHub still lists as offline ([0c6656d](https://github.com/guibold/shared-dev-tools/commit/0c6656dd3de880d7fec0e70635cee559732983d8)), closes [#16](https://github.com/guibold/shared-dev-tools/issues/16)

## [2.0.1](https://github.com/guibold/shared-dev-tools/compare/v2.0.0...v2.0.1) (2026-12-04)


### Bug Fixes

* **ci-runner:** register again a runner whose registration GitHub deleted ([0ab372d](https://github.com/guibold/shared-dev-tools/commit/0ab372df6398f30ae5b88a6b6faaca99bc7f7c20))

## [2.0.0](https://github.com/guibold/shared-dev-tools/compare/v1.3.0...v2.0.0) (2026-11-30)


### ⚠ BREAKING CHANGES

* **ci:** the reusable release-please workflow (.github/workflows/release-please.yml as a workflow_call) and the setup-mise composite action (.github/actions/setup-mise) are removed.

### Code Refactoring

* **ci:** drop the shared GitHub Actions pieces ([c000f5d](https://github.com/guibold/shared-dev-tools/commit/c000f5da31eb1a6a216aa3566cd07ea6e2543d22))

## [1.3.0](https://github.com/guibold/shared-dev-tools/compare/v1.2.0...v1.3.0) (2026-11-30)


### Features

* **ci:** reusable release-please workflow ([c935984](https://github.com/guibold/shared-dev-tools/commit/c935984930819cc5536bd4b8ae464ffdefe61b5d))
* **ci:** shared setup-mise composite action ([62e5fb7](https://github.com/guibold/shared-dev-tools/commit/62e5fb735d1f0c27911455811139d3541ccf1ac8))

## [1.2.0](https://github.com/guibold/shared-dev-tools/compare/v1.1.0...v1.2.0) (2026-11-30)


### Features

* **ci-runner:** configurable machine sizes ([da9c79a](https://github.com/guibold/shared-dev-tools/commit/da9c79a92c029fab685ee8140432024e595cbbf8))


### Bug Fixes

* **repo-hooks:** find format-staged in mise monorepos ([977451d](https://github.com/guibold/shared-dev-tools/commit/977451dcdb18eb2f9d6e25872714622fda140c5d))

## [1.1.0](https://github.com/guibold/shared-dev-tools/compare/v1.0.0...v1.1.0) (2026-11-30)


### Features

* **ci-runner:** set up the machines with mise bootstrap ([ae748d0](https://github.com/guibold/shared-dev-tools/commit/ae748d0bec2812e805297e4ee38c479c3920f84e))


### Bug Fixes

* **ci-runner:** impersonal wording for the github action's help ([759dfe2](https://github.com/guibold/shared-dev-tools/commit/759dfe2e6699c66e4251d8e12db14ac8611ca5bc))

## 1.0.0 (2026-11-30)


### Features

* **mise-tasks:** the common file tasks, configurable through [env]
* **repo-hooks:** the Claude Code hooks plugin and marketplace
