"""Independent clocking peripheral and pin trace for the PS/2 host demo."""

from cocotb.triggers import FallingEdge, Timer
from cocotb.utils import get_sim_time


class Peer:
    def __init__(self, dut, trace):
        self.dut = dut
        self.trace = trace
        self.drive = 0

    def observe(self, event):
        dut = self.dut
        host = int(dut.uio_oe.value)
        assert int(dut.uio_out.value) == 0 and host & ~3 == 0
        bus = ~(host | self.drive) & 3
        dut.uio_in.value = bus
        if event:
            self.trace.append([int(get_sim_time(unit="ns")), event, bus, host, self.drive])
        return bus, host

    async def wait_host(self, mask, event):
        while True:
            await FallingEdge(self.dut.clk)
            _, host = self.observe(None)
            if host == mask:
                self.observe(event)
                return int(get_sim_time(unit="ns"))

    async def phase(self, drive, duration, event):
        self.drive = drive
        self.observe(event)
        await Timer(duration, unit="us")
        return self.observe(None)

    async def exchange(self, command, response, fault=None):
        dut = self.dut
        begin = await self.wait_host(2, "host inhibits clock")
        await self.wait_host(3, "host pulls data low")
        end = await self.wait_host(1, "request to send")
        assert end - begin >= 100_000
        await Timer(40, unit="us")

        incoming = []
        for bit in range(10):
            bus, _ = await self.phase(2, 34 + bit % 3, "peer clock low")
            incoming.append(bus & 1)
            _, host = await self.phase(0, 32 + bit % 2, "peer rising edge, command bit")
            assert not host & 2 and (not host & 1) == bool(incoming[-1])
        assert incoming[:8] == [(command // (2 ** bit)) % 2 for bit in range(8)]
        assert sum(incoming[:9]) % 2 == 1 and incoming[9] == 1

        ack_drive = int(fault != "ack")
        _, host = await self.phase(ack_drive, 9, "peer ACK setup")
        assert host == 0
        await self.phase(2 | ack_drive, 34, "peer ACK clock low")
        await self.phase(ack_drive, 32, "peer ACK clock high")
        await self.phase(0, 85, "peer releases ACK")
        if fault == "ack":
            assert not int(dut.running.value)
            return

        data = [(response >> index) & 1 for index in range(8)]
        parity = int(sum(data) % 2 == 0) ^ int(fault == "parity")
        for index, bit in enumerate([int(fault == "start"), *data, parity, 1]):
            data_drive = int(not bit)
            _, host = await self.phase(data_drive, 15, "peer sets reply data")
            assert host == 0, "Host must release bus during response"
            await self.phase(data_drive | 2, 33 + index % 4, "reply falling edge")
            await self.phase(data_drive, 18, "reply rising edge")
            if fault == "start":
                assert not int(dut.running.value)
                break
        await self.phase(0, 5, "bus idle")
