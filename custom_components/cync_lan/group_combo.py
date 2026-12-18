"""Experimental local group control using the pycync combined command."""

from __future__ import annotations

from typing import Any

from homeassistant.exceptions import HomeAssistantError


async def send_group_combo(
    server: Any,
    group_id: int,
    member_ids: set[int],
    state: bool,
    brightness: int,
    color_temp: int | None = None,
    rgb: tuple[int, int, int] | None = None,
) -> None:
    """Write once via one identified group member. Success means TCP drain only."""
    from cync_lan.packet.builder import PacketBuilder

    # The service resolves the configured group. Never truncate a bad address
    # into a device ID or use the mesh-wide broadcast address here.
    if not 0x8000 <= group_id < 0xFFFF:
        raise HomeAssistantError("Expected a Cync mesh group address")

    # The server's device pool already excludes closed sessions and app clients.
    # During startup a session may be ready before identifying its mesh node.
    pool = await server.get_dev_tcp_pool()
    bridge = next(
        (
            session
            for session in pool
            if session.ready_to_control
            and not session.mitm_mode
            and not session.observe_only
            and session.node is not None
            and session.node.id in member_ids
            and len(session.queue_id) == 4
        ),
        None,
    )
    if bridge is None:
        raise HomeAssistantError("No local Cync connection is ready for this group")

    # A delayed ACK can consume another command's pending callback on wrap.
    # Skip occupied IDs. Do not register an optimistic update for a group ACK.
    for _ in range(256):
        msg_id = bridge.get_ctrl_msg_id_bytes()[0]
        if msg_id not in bridge.messages.control:
            break
    else:
        raise HomeAssistantError("All Cync control message IDs are in use")

    # pycync 0.6.1 build_combo_inner_packet uses 0xFE for RGB and 0xFF
    # to retain the current color. Brightness is present even when turning off.
    mode = color_temp if color_temp is not None else (0xFE if rgb else 0xFF)
    inner = PacketBuilder.build_control_packet(
        msg_id=msg_id,
        target_id=group_id & 0xFF,
        sub_id=group_id >> 8,
        op_code=0xF0,
        cmd_code=0x10,
        command_payload=bytes(
            (0x11, 0x02, int(state), brightness, mode, *(rgb or (0, 0, 0)))
        ),
    )
    # Escape after calculating the checksum and before setting the outer
    # length. Leave the two frame delimiters and the local queue ID alone.
    body = inner[1:-1].replace(b"\x7e", b"\x7d\x5e")
    packet = PacketBuilder.build_outer_packet(
        packet_type=0x73,
        queue_id=bridge.queue_id,
        inner_packet=b"\x7e" + body + b"\x7e",
    )

    # A timeout can occur after the socket accepted the data. Never replay.
    try:
        written = await bridge.write(packet)
    except (OSError, RuntimeError) as exc:
        raise HomeAssistantError("Cync group command delivery is uncertain") from exc
    if written is not True:
        raise HomeAssistantError("Cync did not confirm the group command write")
