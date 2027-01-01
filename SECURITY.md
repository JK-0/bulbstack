# Security

## Report a problem

Please **don't open a public issue**. Use
[Report a vulnerability](https://github.com/JK-0/esp32-smart-bulb/security/advisories/new); only the
maintainer can read it. Say which part is affected, how to reproduce it, and what an attacker gains.

This is a small project, so there is no guaranteed response time and no reward. Please
give us a fair chance to fix the problem before you publish it.

## Supported versions

Only the latest version on the `main` branch gets fixes.

## What is known already

- The project is unfinished: see [what is done, and what is not](README.md#what-is-done-and-what-is-not).
- Development firmware doesn't protect the chip. Bulbs for sale need
  [production security](firmware/README.md#production-security), which hasn't been tried on a real chip.
- The [limits of the AWS setup](aws-cloud/README.md#limits) and of
  [chip security](firmware/README.md#what-it-cant-do) are written down in those guides.
