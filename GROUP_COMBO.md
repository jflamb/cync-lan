# Combined group command

This private fork starts from [Cync LAN v2.15.1](https://github.com/Proxy-alt/cync-lan/tree/983fec4eeeca42fab15cf0cf8b07c8355bb744f2). The import shortens one synthetic diagnostic test value. The transport was tested with cync-lan 0.16.2.

Use the experimental action for a supervised test. Existing group entities and automations keep their current behavior. Leave native group entities disabled if the installation serializes individual light updates.

1. Record power, brightness and color on all members. Preserve the cloud entry and record the original network settings. Check the exported group address and its complete membership against the intended lights.
2. With the local bridge connected, enable experimental commands on that entry. Select the **Cync LAN Bridge** in the action. The following example uses a synthetic address. Replace both identifiers before use.

```yaml
action: cync_lan.experimental_set_group_combo
data:
  device_id: REPLACE_WITH_BRIDGE_DEVICE_ID
  group_id: 33059
  state: true
  brightness: 80
  cct: 24
```

3. For off, send only the two identifiers and `state: false`. The command includes mean reported brightness across online members. Missing reports prevent off. For on, set brightness explicitly to avoid the 100% fallback when no lit members report a usable level. Use native white values from 1 to 100 or one RGB triplet. Omit both to retain color.
4. Watch the physical lights and check individual reports and independent power readings after each command. A socket write does not prove that the mesh acted. Stop on partial or uncertain results. Do not automatically resend.
5. Restore the previous experimental setting, local entry state, routing and cloud connectivity. Verify all members and restore the original scene unless someone changed it during the test.

## Installation scope

For an existing patched v2.15.1 deployment, compare against the base before applying only the changes under `custom_components/cync_lan`. Keep local changes to other files. Restart Core after installation. Reverting the same component diff and restarting removes the action.

## Evidence

The inner command matches pycync 0.6.1 with aligned sequence IDs, including delimiter escaping. It targets the exported group address through one identified local member connection. The outer frame uses the live session queue. Acceptance and visible timing on real hardware still need verification.
