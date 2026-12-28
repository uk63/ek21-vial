# Change log

Project versions follow [Semantic Versioning](https://semver.org/). The development version in [VERSION](VERSION) is independent of stock V0102, Vial 6 and VIA 9.

## Unreleased

- Build either USB Vial v6 image from local vendor inputs. The optional dual-role variant adds 165 ms Mod-Tap and Layer-Tap.
- Read keymaps across layer boundaries and edit encoder directions and wireless shortcuts.
- Validate both reference images offline and simulate updates without a HID driver.
- Record the actual dual-role state address and timing in the build manifest. This correction leaves firmware bytes unchanged.
- Bind live USB transfers to a short-lived local plan and checked device connection.

## Release policy

The working version remains `0.1.0-dev.1`. The proposed first experimental source release is `0.1.0-alpha.1`. No release is implied by this proposal.

Before tagging, review rights and the exact file list, update VERSION and this log, run the clean source tests and both local builds, and record hashes, skips and hardware limitations. Publish only reviewed project sources, tests, documentation, notices and configuration. Provide the source archive checksum. Never attach vendor assets or combined firmware to a release.
