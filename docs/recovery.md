# Recovery

## Preserve a fallback

Keep the original vendor package, your keymap export and the basic `vial` build separately. Neither firmware image is a full flash backup. An OTA rewrite targets the firmware banks and can leave existing assignments in place. Remove dual-role assignments before reverting to the basic image when possible.

If you already have two independent full flash reads, compare them offline. Supply the measured flash capacity in bytes as `CAPACITY` and paths to separate reads.

```sh
python tools/check_flash_dump.py --capacity "$CAPACITY" "$FIRST" "$SECOND"
```

The checker rejects conflicting, uniform and incorrectly sized reads and reports bank markers, lengths and CRCs when available. Identical reads do not prove restorability. Dumps may contain individual device information.

## If a transfer stops

- Before START, resolve access errors by closing Vial and other HID applications. On macOS check Input Monitoring permissions. Reconnection changes the attachment and invalidates the plan.
- After START, preserve the journal and inspect the last acknowledged index and final attempt. Do not resend blocks, force a bank switch or assume a disconnect means success.
- After FINISH, wait for re-enumeration and reopen Vial to discard stale HID handles. Verify identity and operation independently.
- If the keypad boots normally and the exact wired OTA interface remains available, the [installation procedure](installation.md) with `vial` and fresh filenames is an unverified way to try returning to the basic Vial variant. This still contains the patch. For factory firmware contact EPOMAKER for the correct revision and procedure.
- If USB no longer enumerates or the board identity is uncertain, stop. No verified hardware recovery or SWS flashing procedure is provided. Seek manufacturer or qualified repair support.

## Limits of rollback

Returning to `vial` removes dual-role processing. It still reports VIA 9 and includes the Vial hooks. The live CLI accepts only the two reference patch hashes. It offers no stock restore operation. Neither the original Windows updater nor a repair procedure for a different Telink board establishes recovery for this revision. No complete backup or guaranteed route back to factory state is available from this project.
