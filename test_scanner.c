// SPDX-License-Identifier: MIT
// Exercise the production scanner code above the SPI/UART/timer boundary.
// No device libraries, radio or serial port. Stdout contains synthetic RF lines.
#include <assert.h>
#include <stdio.h>
#include <setjmp.h>
#include <string.h>
#define SCANNER_TEST 1
#include "scanner.c"

static jmp_buf abort_test;
static uint8_t regs[128], fault, reason_seen;
static uint32_t t, last_event, reads, writes, rx_entries;
static uint16_t sample, expected_bin, row_bytes;
static bool active;

static void stop(uint8_t reason)
{
    reason_seen = reason;
    longjmp(abort_test, 1);
}

static void wait_ticks(uint16_t ticks)
{
    assert(ticks > 0 && ticks < 50000);
    t += ticks;
}

static void uart(uint8_t byte)
{
    assert(!active && sample == samples[mode]);
    if (++row_bytes == 12+(last_bin-first_bin+1)*(mode<2 ? 2 : 1)) row_bytes = 0;
    putchar(byte);
}

static uint8_t transaction(uint8_t command, uint8_t value)
{
    uint8_t reg = command & 127;
    assert(reg != 0x7f);
    if (!(command & 128)) {
        assert(value == 0);
        if (reg == 0x26) {
            assert(active && sample < samples[mode]);
            assert(t - last_event == (sample == 0 ? settle[mode] : 1022u));
            last_event = t;
            ++reads;
            ++sample;
            if (expected_bin == 0) return 0;
            if (expected_bin == 104) return 255;
            return (uint8_t)(expected_bin + 3u * (sample - 1u));
        }
        if (reg == 2 && sample == samples[mode] && fault == 1) return 0; // dropped RX
        if (reg == 2 && fault == 2) return 9; // frequency error
        if (reg == 0x76 && fault == 3) return regs[reg] ^ 1; // bad tuning readback
        if (reg == 0x08 && active && fault == 4) return 8;
        return regs[reg];
    }
    ++writes;
    if (reg == 7) {
        assert(value == 1 || value == 5 || value == 0x81);
        if (value == 0x81) {
            assert(!active && t >= 102084u);
            regs[4] = 2;
            return 0;
        }
        if (active && value==1) expected_bin=expected_bin==last_bin ? first_bin : expected_bin+1;
        active = value == 5;
        regs[2] = active ? 0x21 : 0x20;
        if (active) {
            assert(regs[7] == 1);
            assert(regs[5] == 0 && regs[6] == 0 && regs[8] == 0 && regs[0x30] == 0);
            assert(regs[0x1c] == 0x83 && regs[0x1d] == 4 && regs[0x71] == 2);
            assert(regs[0x73] == 0 && regs[0x74] == 0 && regs[0x79] == 0 && regs[0x7a] == 0);
            assert((regs[0x75] & 0xe0) == 0x60);
            uint32_t fc = 256u * regs[0x76] + regs[0x77];
            uint32_t mhz_base = 20u * (24u + (regs[0x75] & 31));
            // Compare twice the frequency in Hz to keep half-Hz units exact.
            assert(fc < 64000 && mhz_base*2000000u + 625u*fc ==
                   1804000000u + expected_bin*500000u);
            ++rx_entries;
            last_event = t;
            sample = 0;
        }
    } else {
        assert(!active);
        assert(reg == 5 || reg == 6 || reg == 8 || reg == 9 ||
               reg == 11 || reg == 12 || reg == 28 || reg == 29 ||
               (reg >= 31 && reg <= 37) || reg == 48 || reg == 113 ||
               (reg >= 115 && reg <= 119) || reg == 121 || reg == 122);
    }
    regs[reg] = value;
    return 0;
}

static void reset_mock(void)
{
    memset(regs, 0, sizeof regs);
    regs[0] = 8;
    regs[1] = 7;
    regs[6] = 3;
    regs[0x30] = 0x8d;
    regs[0x1d] = 0x44;
    IRQ = 0;
    t = 0;
    reads = writes = rx_entries = 0;
    active = false;
    expected_bin = sample = row_bytes = fault = reason_seen = 0;
}

#define EXPECT_STOP(n, call) do { \
    if (!setjmp(abort_test)) { call; assert(!"expected scanner to stop"); } \
    assert(reason_seen == (n)); \
} while (0)

static void negative_tests(void)
{
    reset_mock();
    EXPECT_STOP(3, start_radio(0x86));
    regs[1] = 0xff;
    EXPECT_STOP(4, start_radio(0x91));
    assert(writes == 0);
    regs[1] = 6;
    IRQ = 1;
    EXPECT_STOP(5, start_radio(0x91));
    reset_mock();
    start_radio(0x91);
    EXPECT_STOP(6, tune(105));
    EXPECT_STOP(1, set_reg(7, 9));
    EXPECT_STOP(1, set_reg(8, 8));
    EXPECT_STOP(1, set_reg(0x30, 8));
    EXPECT_STOP(1, set_reg(0x7f, 42));
    EXPECT_STOP(1, read_reg(0x87));
    for (volatile unsigned int f = 1; f <= 4; ++f) {
        reset_mock();
        start_radio(0x91);
        fault = f;
        EXPECT_STOP(f == 3 ? 2 : 7, measure(0));
        assert(row_bytes == 0 && !active);
    }
    // All possible register / value pairs, including aliased write addresses.
    for (unsigned int reg = 0; reg < 256; ++reg) {
        for (unsigned int val = 0; val < 256; ++val) {
            if (!permitted(reg, val)) continue;
            assert(reg < 0x7b && (reg < 0x26 || reg == 0x30 || reg >= 0x71));
            if (reg == 7) assert(val == 1 || val == 5 || val == 0x81);
            if (reg == 8 || reg == 0x30 || reg == 5 || reg == 6) assert(val == 0);
        }
    }
}

int main(void)
{
    first_bin=255; last_bin=255; remaining=9; mode=3;
    reset_modes();
    assert(!first_bin && last_bin==104 && !remaining && !mode);
    negative_tests();
    reset_mock();
    if (setjmp(abort_test)) return 1;
    start_radio(0x91);
    uint16_t sweep=65534;
    select_mode(1);
    select_mode(4);
    for (unsigned int pass=0; pass<37; pass++) {
        unsigned int m=pass==36 ? 1 : pass/9;
        const uint32_t delays[]={8168+7*1022,2043+1022,1022,614};
        uint32_t start=t;
        assert(mode==m && remaining==(pass==36 ? 0 : 9-pass%9));
        sweep=scan_sweep(sweep);
        assert(t-start==105*delays[m] && !active && !row_bytes);
    }
    assert(sweep==35 && rx_entries==3885 && reads==11550);
    select_mode(4);
    advance_mode();
    select_mode(3);
    assert(mode==3 && !remaining);
    const uint8_t ranges[][2]={{0,0},{71,73},{52,72},{104,104}};
    for (unsigned int r=0;r<4;++r) {
        select_range(ranges[r][0],ranges[r][1]);
        expected_bin=ranges[r][0];
        for (unsigned int m=0;m<4;++m) {
            select_mode(m);
            uint32_t before=rx_entries;
            sweep=scan_sweep(sweep);
            assert(rx_entries-before==1u+ranges[r][1]-ranges[r][0]);
            assert(expected_bin==ranges[r][0] && !active && !row_bytes);
        }
    }
    return 0;
}
